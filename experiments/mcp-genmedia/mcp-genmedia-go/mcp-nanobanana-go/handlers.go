// Copyright 2025 Google LLC
//
// Licensed under the Apache License, Version 2.0 (the "License");
// you may not use this file except in compliance with the License.
// You may obtain a copy of the License at
//
//     http://www.apache.org/licenses/LICENSE-2.0
//
// Unless required by applicable law or agreed to in writing, software
// distributed under the License is distributed on an "AS IS" BASIS,
// WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
// See the License for the specific language governing permissions and
// limitations under the License.

// Package main implements an MCP server for Google's Gemini models.

package main

import (
	"context"
	"encoding/base64"
	"fmt"
	"log"
	"strings"
	"time"

	"github.com/mark3labs/mcp-go/mcp"
	"go.opentelemetry.io/otel"
	"go.opentelemetry.io/otel/attribute"
	"google.golang.org/genai"

	common "github.com/GoogleCloudPlatform/genmedia-creative-studio/experiments/mcp-genmedia/mcp-genmedia-go/mcp-common"
)

// validateGeminiImageParams delegates to common.ValidateGeminiImageParams so
// mcp-nanobanana-go and mcp-gemini-go enforce identical aspect_ratio / image_size
// (including custom WIDTHxHEIGHT) validation.
func validateGeminiImageParams(info common.GeminiImageModelInfo, model, aspectRatio, imageSize string) (string, string) {
	return common.ValidateGeminiImageParams(info, model, aspectRatio, imageSize)
}

// modelsRejectingSeed lists the canonical Gemini image models that return an API
// error when a seed is supplied. Both Nano Banana 2.1 and Nano Banana 3 reject
// seed, temperature, topP, topK, and logprobs; of these, seed is the only one
// this handler ever sends, so it is the only one that needs gating here.
var modelsRejectingSeed = map[string]bool{
	"gemini-nano-banana-2.1": true,
	"gemini-nano-banana-3":   true,
}

// seedForModel returns the seed to forward to the API for the given canonical
// model name. For models that reject seed it returns nil (dropping any
// caller-supplied value); for all others it returns seed unchanged.
func seedForModel(model string, seed *int32) *int32 {
	if seed != nil && modelsRejectingSeed[model] {
		log.Printf("Warning: seed is not supported by model %s and will be ignored.", model)
		return nil
	}
	return seed
}

func nanobananaGenerateContentHandler(client *genai.Client, ctx context.Context, request mcp.CallToolRequest) (*mcp.CallToolResult, error) {
	tr := otel.Tracer(serviceName)
	ctx, span := tr.Start(ctx, "nanobanana_generate_content")
	defer span.End()

	// --- Parameter Parsing ---
	parsed, err := common.ParseGeminiImageArgs(request.GetArguments(), appConfig)
	if err != nil {
		return mcp.NewToolResultError(err.Error()), nil
	}

	seed, err := common.ParseOptionalNonNegativeInt32(request.GetArguments(), "seed")
	if err != nil {
		return mcp.NewToolResultError(err.Error()), nil
	}
	// Drop the seed for models that reject it (gemini-nano-banana-3, gemini-nano-banana-2.1)
	// before it is forwarded to the API.
	seed = seedForModel(parsed.Model, seed)

	outputDir := common.ResolveOutputDirectory(request.GetArguments(), "output_local_dir", "local_path")

	// gcsBucketURI: explicit "gcs_bucket_uri" (or legacy "bucket" / "output_gcs_bucket")
	// takes precedence. If not provided, fall back to the server-wide GENMEDIA_BUCKET default.
	gcsBucketURI := common.ResolveGCSBucketURI(request.GetArguments(), "bucket", "output_gcs_bucket")
	if gcsBucketURI == "" && appConfig != nil && appConfig.GenmediaBucket != "" {
		gcsBucketURI = appConfig.GenmediaBucket + "/nanobanana_outputs/"
	}

	span.SetAttributes(
		attribute.String("prompt", parsed.Prompt),
		attribute.String("model", parsed.Model),
		attribute.String("aspect_ratio", parsed.AspectRatio),
		attribute.String("image_size", parsed.ImageSize),
		attribute.String("thinking_level", parsed.ThinkingLevel),
		attribute.String("task", parsed.Task),
		attribute.String("background", parsed.Background),
		attribute.String("output_directory", outputDir),
		attribute.String("gcs_bucket_uri", gcsBucketURI),
	)
	if seed != nil {
		span.SetAttributes(attribute.Int("seed", int(*seed)))
	}

	// --- Interactions API Path (NB3 transparency, upscale, svg_layering, binary masks, multi-turn) ---
	if parsed.UseInteractions() {
		log.Printf("Calling GenerateGeminiImageInteraction with Model: %s, Task: %q, Background: %q", parsed.Model, parsed.Task, parsed.Background)
		startTime := time.Now()
		res, err := common.GenerateGeminiImageInteraction(ctx, appConfig, parsed)
		apiCallDuration := time.Since(startTime)
		log.Printf("GenerateGeminiImageInteraction call took: %v", apiCallDuration)
		span.SetAttributes(attribute.Float64("duration_ms", float64(apiCallDuration.Milliseconds())))
		if err != nil {
			span.RecordError(err)
			return mcp.NewToolResultError(fmt.Sprintf("error calling Gemini Interactions API: %v", err)), nil
		}
		return processInteractionImageResponse(ctx, res, request.GetArguments(), outputDir, gcsBucketURI)
	}

	// --- Construct Gemini GenerateContent Request ---
	var parts []*genai.Part
	parts = append(parts, genai.NewPartFromText(parsed.Prompt))

	for _, imgPath := range parsed.Images {
		if strings.HasPrefix(imgPath, "gs://") {
			parts = append(parts, genai.NewPartFromURI(imgPath, inferMimeType(imgPath)))
		} else {
			imgData, err := common.ReadLocalInputFile(imgPath, common.DefaultMaxInlineInputBytes)
			if err != nil {
				return mcp.NewToolResultError(fmt.Sprintf("failed to read image file %s: %v", imgPath, err)), nil
			}
			parts = append(parts, genai.NewPartFromBytes(imgData, inferMimeType(imgPath)))
		}
	}

	// --- API Call ---
	log.Printf("Calling GenerateContent with Model: %s, Prompt: \"%s\"", parsed.Model, parsed.Prompt)
	startTime := time.Now()

	config := common.BuildGeminiImageGenerateContentConfig(parsed, seed)
	contents := &genai.Content{Parts: parts, Role: "USER"}

	resp, err := client.Models.GenerateContent(ctx, parsed.Model, []*genai.Content{contents}, config)

	apiCallDuration := time.Since(startTime)
	log.Printf("GenerateContent call took: %v", apiCallDuration)
	span.SetAttributes(attribute.Float64("duration_ms", float64(apiCallDuration.Milliseconds())))

	if err != nil {
		span.RecordError(err)
		return mcp.NewToolResultError(fmt.Sprintf("error calling Gemini API: %v", err)), nil
	}

	// --- Process Response ---
	return processImageResponse(ctx, resp, request.GetArguments(), outputDir, gcsBucketURI)
}

// processInteractionImageResponse persists artifacts returned by the Nano Banana 3
// Interactions API (including mixed MIME outputs like image/svg+xml + image/png
// from task="svg_layering") and surfaces any stored Interaction ID for multi-turn chaining.
func processInteractionImageResponse(ctx context.Context, res *common.GeminiImageInteractionResult, args map[string]any, outputDir, gcsBucketURI string) (*mcp.CallToolResult, error) {
	var responseText strings.Builder
	var savedFiles []string
	var mediaResults []common.MediaResult
	// Decided by the requested destinations, not by what was persisted, so a
	// failed GCS upload is reported as a warning instead of returning
	// unexpected base64 data.
	returnImageDataInResponse := outputDir == "" && gcsBucketURI == ""
	var responseImages []mcp.Content
	var omittedInlineSVGSizes []int64

	if res.SherlogLink != "" {
		fmt.Fprintf(&responseText, "Optional header capture: %s\n\n", res.SherlogLink)
	}
	if res.Text != "" {
		responseText.WriteString(res.Text)
	}

	gentime := time.Now().Format("20060102150405")
	expiry := common.SignedURLExpiryFromEnv("NANOBANANA_SIGNED_URL_EXPIRY_HOURS")

	mimeTypes := make([]string, len(res.Artifacts))
	for i, a := range res.Artifacts {
		mimeTypes[i] = a.MimeType
	}
	base := common.ResolveOutputFilename(args)
	names, err := common.BuildMixedOutputFilenames(base, mimeTypes)
	if err != nil {
		return mcp.NewToolResultError(err.Error()), nil
	}

	artifactCount := len(res.Artifacts)
	for i, artifact := range res.Artifacts {
		var fileName string
		if names != nil {
			fileName = names[i]
		} else {
			fileName = defaultImageFilename(gentime, i, artifact.MimeType)
		}

		persisted, err := persistMediaOutputs(ctx, common.MediaArtifact{
			Data:     artifact.Data,
			MimeType: artifact.MimeType,
			FileName: fileName,
		}, outputDir, gcsBucketURI, expiry)
		if err != nil {
			return mcp.NewToolResultError(err.Error()), nil
		}

		if persisted.LocalPath != "" {
			savedFiles = append(savedFiles, persisted.LocalPath)
		}
		if persisted.GCSError != nil {
			log.Printf("failed to upload image to gs://%s/%s: %v", persisted.GCSBucket, persisted.GCSObject, persisted.GCSError)
			fmt.Fprintf(&responseText, "\n\n[Warning: failed to upload generated image to GCS: %v]", persisted.GCSError)
		}
		if persisted.GCSURI != "" {
			savedFiles = append(savedFiles, persisted.GCSURI)
			mediaResults = append(mediaResults, common.MediaResultFromPersisted(
				persisted, artifact.MimeType,
				fmt.Sprintf("nanobanana output %d of %d", i+1, artifactCount),
			))
		}
		if persisted.SignedURL != "" {
			fmt.Fprintf(&responseText, "\n\nSigned URL for %s (valid %s):\n%s", persisted.GCSObject, expiry, persisted.SignedURL)
		}
		if returnImageDataInResponse {
			mimeType := common.NormalizeImageMIMEType(artifact.MimeType)
			if common.IsInlineMCPImageMIMEType(mimeType) {
				responseImages = append(responseImages, mcp.ImageContent{
					Type:     "image",
					Data:     base64.StdEncoding.EncodeToString(artifact.Data),
					MIMEType: mimeType,
				})
			} else {
				omittedInlineSVGSizes = append(omittedInlineSVGSizes, int64(len(artifact.Data)))
			}
		}
	}

	finalMessage := responseText.String()
	if len(savedFiles) > 0 {
		finalMessage += fmt.Sprintf("\n\nGenerated and saved %d image(s): %s", len(savedFiles), strings.Join(savedFiles, ", "))
	}
	if len(responseImages) > 0 {
		finalMessage += "\n\nImage(s) are included in this MCP response as base64 data."
	}
	if svgNote := common.FormatOmittedInlineSVGNote(omittedInlineSVGSizes, true); svgNote != "" {
		finalMessage += "\n\n" + svgNote
	}
	if res.InteractionID != "" {
		finalMessage += fmt.Sprintf("\n\nInteraction ID: %s", res.InteractionID)
	}

	content := []mcp.Content{mcp.TextContent{Type: "text", Text: strings.TrimSpace(finalMessage)}}
	content = append(content, responseImages...)
	content = common.AppendMediaContent(content, mediaResults)
	return &mcp.CallToolResult{Content: content}, nil
}

// persistMediaOutputs is the persistence seam. It is a package-level variable so
// tests can inject a fake and exercise the response-processing wiring (naming,
// two-pass assignment, MediaArtifact.FileName -> seam, collision branch) without
// a live genai client or cloud access.
var persistMediaOutputs = common.PersistMediaOutputs

// processImageResponse builds the human-readable summary and persists each image
// artifact from resp, honoring output_filename-derived names when provided and
// preserving the legacy per-part scheme otherwise. Extracted from the handler so
// the naming + seam wiring is unit-testable (design #842 Phase-1 review nit 4.1).
func processImageResponse(ctx context.Context, resp *genai.GenerateContentResponse, args map[string]any, outputDir, gcsBucketURI string) (*mcp.CallToolResult, error) {
	var responseText strings.Builder
	var savedFiles []string
	// mediaResults collects one entry per image persisted to GCS so the result
	// can carry a resource_link per artifact in addition to the text summary
	// (design #483 Phase 1).
	var mediaResults []common.MediaResult
	// Decided by the requested destinations, not by what was persisted, so a
	// failed GCS upload is reported as a warning instead of returning
	// unexpected base64 data.
	returnImageDataInResponse := outputDir == "" && gcsBucketURI == ""
	var responseImages []mcp.Content
	var omittedInlineSVGSizes []int64

	// Check for optional Sherlog header
	if resp.SDKHTTPResponse != nil && resp.SDKHTTPResponse.Headers != nil {
		if link := resp.SDKHTTPResponse.Headers.Get("x-goog-sherlog-link"); link != "" {
			fmt.Fprintf(&responseText, "Optional header capture: %s\n\n", link)
		}
	}
	gentime := time.Now().Format("20060102150405")
	expiry := common.SignedURLExpiryFromEnv("NANOBANANA_SIGNED_URL_EXPIRY_HOURS")

	// First pass: count the generated image artifacts (and capture the MIME type
	// of the first one) so the total count is known before naming — required for
	// deterministic _1..n suffixing when output_filename is set.
	imageCount := 0
	firstImageMime := ""
	for _, candidate := range resp.Candidates {
		if candidate == nil || candidate.Content == nil {
			continue
		}
		for _, part := range candidate.Content.Parts {
			if part == nil || part.Thought {
				continue
			}
			if part.InlineData != nil {
				if imageCount == 0 {
					firstImageMime = part.InlineData.MIMEType
				}
				imageCount++
			}
		}
	}

	// When output_filename is set, precompute client-predictable names via the
	// shared helper (extension forced to the true MIME, deterministic suffixing).
	// When unset, names is nil and each image keeps the default per-part scheme —
	// byte-for-byte unchanged legacy behavior. The precedence contract lives in
	// common.ResolveOutputFilename (nanobanana has no legacy alias of its own).
	base := common.ResolveOutputFilename(args)
	names, err := buildImageFilenames(base, imageCount, firstImageMime)
	if err != nil {
		return mcp.NewToolResultError(err.Error()), nil
	}

	// Second pass: preserve the original text/image interleaving exactly and
	// persist each image through the shared seam.
	imgIdx := 0
	for _, candidate := range resp.Candidates {
		if candidate == nil || candidate.Content == nil {
			continue
		}
		for n, part := range candidate.Content.Parts {
			if part == nil || part.Thought {
				continue
			}
			if part.Text != "" {
				responseText.WriteString(part.Text)
			}
			if part.InlineData != nil {
				log.Printf("part %d mime-type: %s", n, part.InlineData.MIMEType)

				var fileName string
				if names != nil {
					fileName = names[imgIdx]
				} else {
					fileName = defaultImageFilename(gentime, n, part.InlineData.MIMEType)
				}
				imgIdx++

				persisted, err := persistMediaOutputs(ctx, common.MediaArtifact{
					Data:     part.InlineData.Data,
					MimeType: part.InlineData.MIMEType,
					FileName: fileName,
				}, outputDir, gcsBucketURI, expiry)
				if err != nil {
					return mcp.NewToolResultError(err.Error()), nil
				}

				if persisted.LocalPath != "" {
					savedFiles = append(savedFiles, persisted.LocalPath)
				}
				if persisted.GCSError != nil {
					log.Printf("failed to upload image to gs://%s/%s: %v", persisted.GCSBucket, persisted.GCSObject, persisted.GCSError)
					fmt.Fprintf(&responseText, "\n\n[Warning: failed to upload generated image to GCS: %v]", persisted.GCSError)
				}
				if persisted.GCSURI != "" {
					savedFiles = append(savedFiles, persisted.GCSURI)
					// Collect a resource_link per GCS artifact (1-based description).
					mediaResults = append(mediaResults, common.MediaResultFromPersisted(
						persisted, part.InlineData.MIMEType,
						fmt.Sprintf("nanobanana output %d of %d", imgIdx, imageCount),
					))
				}
				// Best-effort V4 signed HTTPS URL so clients (e.g. Claude) can
				// fetch/display the image without the bucket being public.
				if persisted.SignedURL != "" {
					fmt.Fprintf(&responseText, "\n\nSigned URL for %s (valid %s):\n%s", persisted.GCSObject, expiry, persisted.SignedURL)
				}

				if returnImageDataInResponse {
					mimeType := common.NormalizeImageMIMEType(part.InlineData.MIMEType)
					if common.IsInlineMCPImageMIMEType(mimeType) {
						responseImages = append(responseImages, mcp.ImageContent{
							Type:     "image",
							Data:     base64.StdEncoding.EncodeToString(part.InlineData.Data),
							MIMEType: mimeType,
						})
					} else {
						omittedInlineSVGSizes = append(omittedInlineSVGSizes, int64(len(part.InlineData.Data)))
					}
				}
			}
		}
	}

	// --- Format Final Result ---
	finalMessage := responseText.String()
	if len(savedFiles) > 0 {
		finalMessage += fmt.Sprintf("\n\nGenerated and saved %d image(s): %s", len(savedFiles), strings.Join(savedFiles, ", "))
	}
	if len(responseImages) > 0 {
		finalMessage += "\n\nImage(s) are included in this MCP response as base64 data."
	}
	if svgNote := common.FormatOmittedInlineSVGNote(omittedInlineSVGSizes, true); svgNote != "" {
		finalMessage += "\n\n" + svgNote
	}

	// Append one resource_link per GCS artifact.
	content := []mcp.Content{mcp.TextContent{Type: "text", Text: strings.TrimSpace(finalMessage)}}
	content = append(content, responseImages...)
	content = common.AppendMediaContent(content, mediaResults)
	return &mcp.CallToolResult{Content: content}, nil
}

func inferMimeType(path string) string {
	return common.InferGeminiInputMIMEType(path)
}

// buildImageFilenames returns the persisted file names for `count` image
// artifacts of the given MIME type. When the client supplied output_filename
// (base != ""), names are client-predictable and deterministically suffixed via
// the shared common helper. Otherwise it returns nil so the caller falls back to
// its default per-part scheme (byte-for-byte unchanged legacy behavior).
func buildImageFilenames(base string, count int, mimeType string) ([]string, error) {
	if strings.TrimSpace(base) == "" || count < 1 {
		return nil, nil
	}
	return common.BuildOutputFilenames(base, count, mimeType)
}

// defaultImageFilename is nanobanana's legacy naming scheme, used when
// output_filename is unset. Preserved verbatim to guarantee zero regression.
func defaultImageFilename(gentime string, partIndex int, mimeType string) string {
	return fmt.Sprintf("gemini_%s_%d%s", gentime, partIndex, extForMimeType(mimeType))
}

// extForMimeType returns a reasonable file extension for a given image MIME type.
func extForMimeType(mimeType string) string {
	switch mimeType {
	case "image/jpeg":
		return ".jpg"
	case "image/webp":
		return ".webp"
	case "image/gif":
		return ".gif"
	case "image/svg+xml":
		return ".svg"
	case "image/png":
		return ".png"
	default:
		return ".png"
	}
}
