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
	"os"
	"path/filepath"
	"strings"
	"time"

	"github.com/mark3labs/mcp-go/mcp"
	"go.opentelemetry.io/otel"
	"go.opentelemetry.io/otel/attribute"
	"google.golang.org/genai"

	common "github.com/GoogleCloudPlatform/genmedia-creative-studio/experiments/mcp-genmedia/mcp-genmedia-go/mcp-common"
)

// validateGeminiImageParams delegates to common.ValidateGeminiImageParams so
// mcp-gemini-go and mcp-nanobanana-go enforce identical aspect_ratio / image_size
// (including custom WIDTHxHEIGHT) validation.
func validateGeminiImageParams(info common.GeminiImageModelInfo, model, aspectRatio, imageSize string) (string, string) {
	return common.ValidateGeminiImageParams(info, model, aspectRatio, imageSize)
}

// resolveGeminiImageGCSDestination resolves the GCS upload destination from
// explicit gcs_bucket_uri (or legacy aliases bucket/output_gcs_bucket), falling
// back to "<GENMEDIA_BUCKET>/gemini_outputs/" when configured.
func resolveGeminiImageGCSDestination(args map[string]any, cfg *common.Config) (gcsOutputURI, gcsBucketName, gcsObjectPrefix string, err error) {
	gcsURI := common.ResolveGCSBucketURI(args, "bucket", "output_gcs_bucket")
	if gcsURI == "" && cfg != nil && strings.TrimSpace(cfg.GenmediaBucket) != "" {
		gcsURI = strings.TrimSuffix(strings.TrimSpace(cfg.GenmediaBucket), "/") + "/gemini_outputs/"
	}
	if gcsURI == "" {
		return "", "", "", nil
	}
	gcsOutputURI = common.EnsureGCSPathPrefix(gcsURI)
	gcsBucketName, gcsObjectPrefix, err = common.ParseGCSPrefix(gcsOutputURI)
	if err != nil {
		return "", "", "", fmt.Errorf("invalid gcs_bucket_uri: %w", err)
	}
	return gcsOutputURI, gcsBucketName, gcsObjectPrefix, nil
}

func geminiGenerateContentHandler(client *genai.Client, ctx context.Context, request mcp.CallToolRequest) (*mcp.CallToolResult, error) {
	tr := otel.Tracer(serviceName)
	ctx, span := tr.Start(ctx, "gemini_generate_content")
	defer span.End()

	// --- Parameter Parsing ---
	parsed, err := common.ParseGeminiImageArgs(request.GetArguments(), appConfig)
	if err != nil {
		return mcp.NewToolResultError(err.Error()), nil
	}

	outputDir := common.ResolveOutputDirectory(request.GetArguments(), "output_local_dir", "local_path")

	gcsOutputURI, gcsBucketName, gcsObjectPrefix, err := resolveGeminiImageGCSDestination(request.GetArguments(), appConfig)
	if err != nil {
		return mcp.NewToolResultError(err.Error()), nil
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
		attribute.String("gcs_bucket_uri", gcsOutputURI),
	)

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
		return processGeminiInteractionImageResponse(ctx, res, request.GetArguments(), outputDir, gcsOutputURI, gcsBucketName, gcsObjectPrefix)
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

	config := common.BuildGeminiImageGenerateContentConfig(parsed, nil)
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
	return processGeminiImageResponse(ctx, resp, request.GetArguments(), outputDir, gcsOutputURI, gcsBucketName, gcsObjectPrefix)
}

// processGeminiInteractionImageResponse persists artifacts returned by the
// Nano Banana 3 Interactions API (matching processGeminiImageResponse's local,
// GCS + resource_link, and inline base64 behavior, plus Interaction ID output).
func processGeminiInteractionImageResponse(ctx context.Context, res *common.GeminiImageInteractionResult, args map[string]any, outputDir, gcsOutputURI, gcsBucketName, gcsObjectPrefix string) (*mcp.CallToolResult, error) {
	var responseText strings.Builder
	var savedFiles []string
	var gcsSavedURIs []string
	var gcsSavedMimes []string
	var responseImages []mcp.Content
	var omittedInlineSVGSizes []int64
	returnImageDataInResponse := outputDir == "" && gcsOutputURI == ""

	if outputDir != "" {
		confinedDir, confErr := common.ResolveConfinedOutputDir(outputDir)
		if confErr != nil {
			return mcp.NewToolResultError(fmt.Sprintf("invalid output_directory: %v", confErr)), nil
		}
		outputDir = confinedDir
	}

	if res.SherlogLink != "" {
		fmt.Fprintf(&responseText, "Optional header capture: %s\n\n", res.SherlogLink)
	}
	if res.Text != "" {
		responseText.WriteString(res.Text)
	}

	gentime := time.Now().Format("20060102150405")
	mimeTypes := make([]string, len(res.Artifacts))
	for i, a := range res.Artifacts {
		mimeTypes[i] = a.MimeType
	}
	var names []string
	if base := common.ResolveOutputFilename(args); base != "" && len(res.Artifacts) > 0 {
		var err error
		names, err = common.BuildMixedOutputFilenames(base, mimeTypes)
		if err != nil {
			return mcp.NewToolResultError(err.Error()), nil
		}
	}

	for i, artifact := range res.Artifacts {
		mimeType := common.NormalizeImageMIMEType(artifact.MimeType)
		var fileName string
		if names != nil {
			fileName = names[i]
		} else {
			fileName = fmt.Sprintf("gemini_%s_%d%s", gentime, i, common.ImageExtensionForMIMEType(mimeType))
		}

		if outputDir != "" {
			if err := os.MkdirAll(outputDir, 0755); err != nil {
				return mcp.NewToolResultError(fmt.Sprintf("failed to create output directory: %v", err)), nil
			}
			filePath := filepath.Join(outputDir, fileName)
			if _, statErr := os.Stat(filePath); statErr == nil {
				log.Printf("Warning: output file %q already exists in %s; overwriting (collision policy).", fileName, outputDir)
			}
			if err := writeFileFn(filePath, artifact.Data, 0644); err != nil {
				return mcp.NewToolResultError(fmt.Sprintf("failed to write image file: %v", err)), nil
			}
			savedFiles = append(savedFiles, filePath)
		}

		if gcsOutputURI != "" {
			objectName := common.JoinGCSObjectName(gcsObjectPrefix, fileName)
			if err := uploadToGCSFn(ctx, gcsBucketName, objectName, mimeType, artifact.Data); err != nil {
				return mcp.NewToolResultError(fmt.Sprintf("failed to upload image to GCS: %v", err)), nil
			}
			gcsSavedURIs = append(gcsSavedURIs, common.BuildGCSURI(gcsBucketName, objectName))
			gcsSavedMimes = append(gcsSavedMimes, mimeType)
		}

		if returnImageDataInResponse {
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

	finalMessage := strings.TrimSpace(responseText.String())
	if finalMessage == "" && len(res.Artifacts) > 0 {
		finalMessage = fmt.Sprintf("Generated %d image(s).", len(res.Artifacts))
	}
	if len(savedFiles) > 0 {
		finalMessage += fmt.Sprintf("\n\nGenerated and saved %d image(s): %s", len(savedFiles), strings.Join(savedFiles, ", "))
	}
	if len(gcsSavedURIs) > 0 {
		finalMessage += fmt.Sprintf("\n\nGenerated and uploaded %d image(s) to GCS: %s", len(gcsSavedURIs), strings.Join(gcsSavedURIs, ", "))
	}
	if returnImageDataInResponse && len(responseImages) > 0 {
		finalMessage += "\n\nImage(s) are included in this MCP response as base64 data."
	}
	if svgNote := common.FormatOmittedInlineSVGNote(omittedInlineSVGSizes, false); svgNote != "" {
		finalMessage += "\n\n" + svgNote
	}
	if res.InteractionID != "" {
		finalMessage += fmt.Sprintf("\n\nInteraction ID: %s", res.InteractionID)
	}

	contentItems := []mcp.Content{mcp.TextContent{Type: "text", Text: strings.TrimSpace(finalMessage)}}
	if returnImageDataInResponse {
		contentItems = append(contentItems, responseImages...)
	}

	var mediaResults []common.MediaResult
	for i, uri := range gcsSavedURIs {
		mediaResults = append(mediaResults, common.MediaResult{
			GCSURI:      uri,
			MimeType:    gcsSavedMimes[i],
			Description: fmt.Sprintf("gemini output %d of %d", i+1, len(gcsSavedURIs)),
		})
	}
	contentItems = common.AppendMediaContent(contentItems, mediaResults)

	return &mcp.CallToolResult{Content: contentItems}, nil
}

// writeFileFn / uploadToGCSFn are the local-write and GCS-upload seams. They are
// package-level variables so tests can inject fakes and exercise the
// response-processing wiring (naming, two-pass assignment, write/upload targets)
// without a live genai client or cloud access.
var (
	writeFileFn   = os.WriteFile
	uploadToGCSFn = common.UploadToGCS
)

// processGeminiImageResponse writes/uploads each generated image and builds the
// user-facing summary, honoring output_filename-derived names when provided and
// preserving the legacy gemini_<ts>_<n> per-part scheme otherwise. Extracted from
// the handler so the naming + write/upload wiring is unit-testable (design #842).
func processGeminiImageResponse(ctx context.Context, resp *genai.GenerateContentResponse, args map[string]any, outputDir, gcsOutputURI, gcsBucketName, gcsObjectPrefix string) (*mcp.CallToolResult, error) {
	var responseText strings.Builder
	var savedFiles []string
	var gcsSavedURIs []string
	// gcsSavedMimes stays 1:1 with gcsSavedURIs so a resource_link per GCS
	// artifact carries the right MIME type (design #483).
	var gcsSavedMimes []string
	var responseImages []mcp.Content
	var omittedInlineSVGSizes []int64
	generatedImages := 0
	returnImageDataInResponse := outputDir == "" && gcsOutputURI == ""

	// Confine the caller-supplied output directory to the configured output root
	// before any filesystem operation (CWE-22 directory traversal). Resolved once
	// here so the per-image loop below writes only under the confined path.
	if outputDir != "" {
		confinedDir, confErr := common.ResolveConfinedOutputDir(outputDir)
		if confErr != nil {
			return mcp.NewToolResultError(fmt.Sprintf("invalid output_directory: %v", confErr)), nil
		}
		outputDir = confinedDir
	}

	// Check for optional Sherlog header
	if resp.SDKHTTPResponse != nil && resp.SDKHTTPResponse.Headers != nil {
		if link := resp.SDKHTTPResponse.Headers.Get("x-goog-sherlog-link"); link != "" {
			fmt.Fprintf(&responseText, "Optional header capture: %s\n\n", link)
		}
	}
	gentime := time.Now().Format("20060102150405")

	// First pass: count image artifacts (and capture the first MIME type) so the
	// total is known before naming — required for deterministic _1..n suffixing
	// when output_filename is set.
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
					firstImageMime = common.NormalizeImageMIMEType(part.InlineData.MIMEType)
				}
				imageCount++
			}
		}
	}

	// When output_filename is set, precompute client-predictable names via the
	// shared helper (extension forced to the true MIME, deterministic suffixing).
	// When unset, names is nil and each image keeps the legacy per-part scheme —
	// byte-for-byte unchanged behavior. gemini image carries no legacy alias.
	var names []string
	if base := common.ResolveOutputFilename(args); base != "" && imageCount > 0 {
		var err error
		names, err = common.BuildOutputFilenames(base, imageCount, firstImageMime)
		if err != nil {
			return mcp.NewToolResultError(err.Error()), nil
		}
	}

	// Second pass: preserve the original text/image interleaving and persist each
	// image via the injectable write/upload seams.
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
				generatedImages++
				mimeType := common.NormalizeImageMIMEType(part.InlineData.MIMEType)
				var fileName string
				if names != nil {
					fileName = names[imgIdx]
				} else {
					fileName = fmt.Sprintf("gemini_%s_%d%s", gentime, n, common.ImageExtensionForMIMEType(mimeType))
				}
				imgIdx++
				log.Printf("part %d mime-type: %s", n, mimeType)

				if outputDir != "" {
					if err := os.MkdirAll(outputDir, 0755); err != nil {
						return mcp.NewToolResultError(fmt.Sprintf("failed to create output directory: %v", err)), nil
					}
					filePath := filepath.Join(outputDir, fileName)
					// Collision policy: overwrite with a warning (design §4e).
					if _, statErr := os.Stat(filePath); statErr == nil {
						log.Printf("Warning: output file %q already exists in %s; overwriting (collision policy).", fileName, outputDir)
					}
					if err := writeFileFn(filePath, part.InlineData.Data, 0644); err != nil {
						return mcp.NewToolResultError(fmt.Sprintf("failed to write image file: %v", err)), nil
					}
					savedFiles = append(savedFiles, filePath)
				}

				if gcsOutputURI != "" {
					objectName := common.JoinGCSObjectName(gcsObjectPrefix, fileName)
					if err := uploadToGCSFn(ctx, gcsBucketName, objectName, mimeType, part.InlineData.Data); err != nil {
						return mcp.NewToolResultError(fmt.Sprintf("failed to upload image to GCS: %v", err)), nil
					}
					gcsSavedURIs = append(gcsSavedURIs, common.BuildGCSURI(gcsBucketName, objectName))
					gcsSavedMimes = append(gcsSavedMimes, mimeType)
				}

				if returnImageDataInResponse {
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
	finalMessage := strings.TrimSpace(responseText.String())
	if finalMessage == "" && generatedImages > 0 {
		finalMessage = fmt.Sprintf("Generated %d image(s).", generatedImages)
	}
	if len(savedFiles) > 0 {
		finalMessage += fmt.Sprintf("\n\nGenerated and saved %d image(s): %s", len(savedFiles), strings.Join(savedFiles, ", "))
	}
	if len(gcsSavedURIs) > 0 {
		finalMessage += fmt.Sprintf("\n\nGenerated and uploaded %d image(s) to GCS: %s", len(gcsSavedURIs), strings.Join(gcsSavedURIs, ", "))
	}
	if returnImageDataInResponse && len(responseImages) > 0 {
		finalMessage += "\n\nImage(s) are included in this MCP response as base64 data."
	}
	if svgNote := common.FormatOmittedInlineSVGNote(omittedInlineSVGSizes, false); svgNote != "" {
		finalMessage += "\n\n" + svgNote
	}

	contentItems := []mcp.Content{mcp.TextContent{Type: "text", Text: strings.TrimSpace(finalMessage)}}
	if returnImageDataInResponse {
		contentItems = append(contentItems, responseImages...)
	}

	// Text output is unchanged; append one resource_link per GCS artifact
	// (design #483). content[1..n] = resource_link in generation order.
	var mediaResults []common.MediaResult
	for i, uri := range gcsSavedURIs {
		mediaResults = append(mediaResults, common.MediaResult{
			GCSURI:      uri,
			MimeType:    gcsSavedMimes[i],
			Description: fmt.Sprintf("gemini output %d of %d", i+1, len(gcsSavedURIs)),
		})
	}
	contentItems = common.AppendMediaContent(contentItems, mediaResults)

	return &mcp.CallToolResult{Content: contentItems}, nil
}

func inferMimeType(path string) string {
	return common.InferGeminiInputMIMEType(path)
}
