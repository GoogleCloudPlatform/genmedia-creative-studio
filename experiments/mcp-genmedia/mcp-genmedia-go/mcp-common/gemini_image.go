// Copyright 2026 Google LLC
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

// Package common provides shared utilities for the MCP Genmedia servers.
//
// This file centralizes Gemini Image (Nano Banana) tool definitions, argument
// parsing/validation, and Nano Banana 3 Interactions API plumbing so
// mcp-nanobanana-go and mcp-gemini-go stay in lockstep and cannot drift.

package common

import (
	"context"
	"encoding/base64"
	"fmt"
	"log"
	"os"
	"path"
	"path/filepath"
	"slices"
	"strconv"
	"strings"

	"github.com/mark3labs/mcp-go/mcp"
	"google.golang.org/genai"
)

// Nano Banana 3 explicit image_config.task values.
const (
	GeminiImageTaskUpscale     = "upscale"
	GeminiImageTaskSVGLayering = "svg_layering"
)

// Custom WIDTHxHEIGHT dimension bounds documented for gemini-nano-banana-3.
const (
	minCustomImageArea  = 512 * 512   // ~0.26 MP
	maxCustomImageArea  = 2048 * 2048 // ~4.2 MP
	maxCustomAspectSpan = 8.0         // aspect ratio 1:8 to 8:1
)

// GeminiImageToolOptions returns the shared MCP tool options for
// nanobanana_image_generation and gemini_image_generation. includeSeed adds the
// legacy seed parameter used only on mcp-nanobanana-go.
func GeminiImageToolOptions(includeSeed bool) []mcp.ToolOption {
	opts := []mcp.ToolOption{
		mcp.WithDescription("Generates or edits images (and optional companion text or editable layered SVGs) based on a multimodal prompt using Google's Gemini Image (Nano Banana) models. Defaults to gemini-nano-banana-3 (GA, global endpoint), supporting up to 8K resolution, custom WIDTHxHEIGHT dimensions, thinking_level, Google Search/Image Search grounding, transparent RGBA backgrounds, direct upsampling (task=upscale), layered SVGs (task=svg_layering), binary PNG mask editing, and stateful multi-turn Interactions."),
		mcp.WithString("prompt", mcp.Description("The text prompt for image generation or editing. Required for all modes except task='upscale' (where an input image alone is sufficient).")),
		mcp.WithString("model", mcp.DefaultString(DefaultGeminiImageModel), mcp.Description(BuildGeminiImageModelDescription())),
		mcp.WithString("aspect_ratio", mcp.Description("Optional. Aspect ratio of the generated image(s) (defaults to '1:1' unless image_size uses custom WIDTHxHEIGHT dimensions, which are mutually exclusive with aspect_ratio). Supported presets are model-dependent (gemini-nano-banana-3 supports 14 presets: 1:1, 3:2, 2:3, 3:4, 1:4, 4:1, 4:3, 4:5, 5:4, 1:8, 8:1, 9:16, 16:9, 21:9).")),
		mcp.WithString("image_size", mcp.Description("Optional. Output resolution tier: '1K' (default), '2K', '4K', or '8K' (gemini-nano-banana-3), or custom 'WIDTHxHEIGHT' pixel dimensions (~512x512 to ~2048x2048, ratio 1:8 to 8:1, gemini-nano-banana-3 only; omit aspect_ratio when using WIDTHxHEIGHT).")),
		mcp.WithArray("images", mcp.Description("Optional. List of local file paths or gs:// URIs for input media (up to 14 reference images recommended on Nano Banana 3, plus videos or PDFs)."), mcp.Items(map[string]any{"type": "string"})),
		mcp.WithString("output_mime_type", mcp.Description("Optional. Desired output image MIME type: 'image/png' or 'image/jpeg'. Automatically forced to 'image/png' when background='transparent'.")),
		mcp.WithString("thinking_level", mcp.Description("Optional. Controls internal reasoning depth on Nano Banana 3 / 2.1: 'minimal' (fast drafts), 'medium' (default), or 'high' (dense text, complex layouts, aligned layer decomposition).")),
		mcp.WithArray("grounding", mcp.Description("Optional. Enable live Google Search grounding: array containing 'web_search', 'image_search', or both."), mcp.Items(map[string]any{"type": "string", "enum": []string{"web_search", "image_search"}})),
		mcp.WithString("background", mcp.Description("Optional (gemini-nano-banana-3 via Interactions API). Background transparency control: 'auto', 'opaque', or 'transparent' (guarantees RGBA PNG output).")),
		mcp.WithString("task", mcp.Description("Optional (gemini-nano-banana-3 via Interactions API). Specialized image task: 'upscale' (direct 2K/4K/8K upsampling of an input image) or 'svg_layering' (generates an editable layered .svg plus composite preview .png).")),
		mcp.WithString("base_image", mcp.Description("Optional (gemini-nano-banana-3 binary mask edit via Interactions API). Local file path or gs:// URI of the opaque base image to edit. Must be paired with mask_image.")),
		mcp.WithString("mask_image", mcp.Description("Optional (gemini-nano-banana-3 binary mask edit via Interactions API). Local file path or gs:// URI of the lossless PNG binary mask matching base_image dimensions (white=edit, black=keep). Must be paired with base_image.")),
		mcp.WithBoolean("store_interaction", mcp.Description("Optional (gemini-nano-banana-3 via Interactions API). Persist the interaction server-side (7 days) and return an Interaction ID for follow-up multi-turn edits via previous_interaction_id.")),
		mcp.WithString("previous_interaction_id", mcp.Description("Optional (gemini-nano-banana-3 via Interactions API). Continue editing from a prior stored interaction ID without resending prior image bytes (implies store_interaction=true).")),
		mcp.WithString("output_directory", mcp.Description("Optional. Local directory to save generated image(s) to.")),
		mcp.WithString("gcs_bucket_uri", mcp.Description("Optional. GCS URI prefix to store generated images (e.g., your-bucket/outputs/).")),
		mcp.WithString("output_filename", mcp.Description("Optional. Client-predictable base name for the generated file(s). Extensions are forced to each artifact's true media type (e.g. .png, .jpg, .svg). When multiple files share an extension they are suffixed '_1', '_2', ... before the extension. An existing file/object of the same name is overwritten.")),
	}
	if includeSeed {
		opts = append(opts, mcp.WithNumber("seed", mcp.Description("Optional. Non-negative integer seed for best-effort reproducible image generation. Not supported by gemini-nano-banana-3 or gemini-nano-banana-2.1 (ignored for those models).")))
	}
	return opts
}

// GeminiImageRequest holds the parsed and validated inputs for a Gemini Image
// (Nano Banana) generation/editing call across both generateContent and
// Interactions API paths.
type GeminiImageRequest struct {
	Prompt                string
	Model                 string
	ModelInfo             GeminiImageModelInfo
	AspectRatio           string
	AspectRatioExplicit   bool
	ImageSize             string
	IsCustomSize          bool
	Images                []string
	OutputMIMEType        string
	ThinkingLevel         string // lowercase canonical: "", "minimal", "medium", "high"
	Grounding             []string
	Background            string // "", "auto", "opaque", "transparent"
	Task                  string // "", "upscale", "svg_layering"
	BaseImage             string
	MaskImage             string
	StoreInteraction      bool
	PreviousInteractionID string
}

// UseInteractions reports whether this request requires the Vertex Interactions
// API (stateful multi-turn, background transparency, upscale/svg_layering tasks,
// or binary mask editing).
func (r GeminiImageRequest) UseInteractions() bool {
	return r.PreviousInteractionID != "" ||
		r.StoreInteraction ||
		r.Background != "" ||
		r.Task != "" ||
		r.BaseImage != "" ||
		r.MaskImage != ""
}

// ParseCustomImageDimensions parses a "WIDTHxHEIGHT" image_size string and
// validates it against Nano Banana 3's documented custom-dimension bounds
// (~512x512 to ~2048x2048, aspect ratio 1:8 to 8:1).
func ParseCustomImageDimensions(size string) (width, height int, ok bool) {
	s := strings.TrimSpace(strings.ToLower(size))
	parts := strings.Split(s, "x")
	if len(parts) != 2 {
		return 0, 0, false
	}
	w, errW := strconv.Atoi(parts[0])
	h, errH := strconv.Atoi(parts[1])
	if errW != nil || errH != nil || w <= 0 || h <= 0 {
		return 0, 0, false
	}
	area := w * h
	if area < minCustomImageArea || area > maxCustomImageArea {
		return 0, 0, false
	}
	ratio := float64(w) / float64(h)
	if ratio < 1.0/maxCustomAspectSpan || ratio > maxCustomAspectSpan {
		return 0, 0, false
	}
	return w, h, true
}

// ValidateGeminiImageParams checks aspect_ratio and image_size against a
// resolved model's declared capabilities.
//   - If image_size is a valid custom WIDTHxHEIGHT and the model supports custom
//     dimensions, image_size is normalized to lowercase "<W>x<H>" and aspect_ratio
//     is cleared (mutually exclusive with custom dimensions).
//   - Otherwise, an unsupported non-empty aspect_ratio falls back to "1:1"
//     (matching the existing mcp-imagen-go / mcp-nanobanana-go fallback pattern),
//     and an unsupported image_size is dropped so the API applies its default.
func ValidateGeminiImageParams(info GeminiImageModelInfo, model, aspectRatio, imageSize string) (string, string) {
	if imageSize != "" {
		if w, h, isCustom := ParseCustomImageDimensions(imageSize); isCustom {
			if info.SupportsCustomDimensions {
				if aspectRatio != "" {
					log.Printf("Warning: custom image_size '%dx%d' is mutually exclusive with aspect_ratio ('%s') on %s; omitting aspect_ratio.", w, h, aspectRatio, model)
				}
				return "", fmt.Sprintf("%dx%d", w, h)
			}
			log.Printf("Warning: custom image_size '%s' is not supported by model %s. The parameter will be ignored.", imageSize, model)
			imageSize = ""
		} else {
			if len(info.SupportedImageSizes) == 0 {
				log.Printf("Warning: image_size parameter ('%s') provided, but model %s does not support it. The parameter will be ignored.", imageSize, model)
				imageSize = ""
			} else {
				matched := ""
				for _, allowed := range info.SupportedImageSizes {
					if strings.EqualFold(imageSize, allowed) {
						matched = allowed
						break
					}
				}
				if matched == "" {
					log.Printf("Warning: Requested image size '%s' is not supported by model %s. Supported sizes are: %v. The parameter will be ignored.", imageSize, model, info.SupportedImageSizes)
					imageSize = ""
				} else {
					imageSize = matched
				}
			}
		}
	}

	if aspectRatio != "" && !slices.Contains(info.SupportedAspectRatios, aspectRatio) {
		log.Printf("Warning: Requested aspect ratio '%s' is not supported by model %s. Supported ratios are: %v. Falling back to '1:1'.", aspectRatio, model, info.SupportedAspectRatios)
		aspectRatio = "1:1"
	}
	return aspectRatio, imageSize
}

// ParseGeminiImageArgs parses and validates all Phase 1 + Phase 2 arguments for
// nanobanana_image_generation and gemini_image_generation.
func ParseGeminiImageArgs(args map[string]any, cfg *Config) (GeminiImageRequest, error) {
	var req GeminiImageRequest

	if p, ok := args["prompt"].(string); ok {
		req.Prompt = strings.TrimSpace(p)
	}

	// Model resolution (defaults to DefaultGeminiImageModel = gemini-nano-banana-3).
	modelArg := ResolveModel(args, "model_id", "model_name")
	model := DefaultGeminiImageModel
	if modelArg != "" {
		model = modelArg
	}
	allowUnsafe := cfg != nil && cfg.AllowUnsafeModels
	if resolvedInfo, found := ResolveGeminiImageModel(model, allowUnsafe); found {
		req.Model = resolvedInfo.CanonicalName
		req.ModelInfo = resolvedInfo
	} else {
		req.Model = model
	}

	// Parse aspect_ratio and image_size.
	if ar, ok := args["aspect_ratio"].(string); ok && strings.TrimSpace(ar) != "" {
		req.AspectRatio = strings.TrimSpace(ar)
		req.AspectRatioExplicit = true
	}
	if is, ok := args["image_size"].(string); ok && strings.TrimSpace(is) != "" {
		req.ImageSize = strings.TrimSpace(is)
	}

	// Parse task ("upscale" or "svg_layering").
	if rawTask, ok := args["task"].(string); ok && strings.TrimSpace(rawTask) != "" {
		task := strings.ToLower(strings.TrimSpace(rawTask))
		if task != GeminiImageTaskUpscale && task != GeminiImageTaskSVGLayering {
			return req, fmt.Errorf("unsupported task %q: must be %q or %q", rawTask, GeminiImageTaskUpscale, GeminiImageTaskSVGLayering)
		}
		if req.ModelInfo.CanonicalName != "" && !slices.Contains(req.ModelInfo.SupportedTasks, task) {
			return req, fmt.Errorf("task %q is not supported by model %q (supported tasks: %v)", task, req.Model, req.ModelInfo.SupportedTasks)
		}
		req.Task = task
	}

	// Parse background ("auto", "opaque", "transparent").
	if rawBG, ok := args["background"].(string); ok && strings.TrimSpace(rawBG) != "" {
		bg := strings.ToLower(strings.TrimSpace(rawBG))
		if bg != "auto" && bg != "opaque" && bg != "transparent" {
			return req, fmt.Errorf("unsupported background %q: must be 'auto', 'opaque', or 'transparent'", rawBG)
		}
		if req.ModelInfo.CanonicalName != "" && !req.ModelInfo.SupportsInteractionsFeatures {
			return req, fmt.Errorf("background %q is only supported on models with transparent background support (e.g. %s)", bg, DefaultGeminiImageModel)
		}
		req.Background = bg
	}

	// Parse output_mime_type ("image/png" or "image/jpeg").
	if rawMIME, ok := args["output_mime_type"].(string); ok && strings.TrimSpace(rawMIME) != "" {
		m := strings.ToLower(strings.TrimSpace(rawMIME))
		if m != "image/png" && m != "image/jpeg" {
			return req, fmt.Errorf("unsupported output_mime_type %q: must be 'image/png' or 'image/jpeg'", rawMIME)
		}
		req.OutputMIMEType = m
	}
	if req.Background == "transparent" {
		if req.OutputMIMEType == "image/jpeg" {
			return req, fmt.Errorf("background='transparent' requires PNG output; output_mime_type='image/jpeg' is incompatible")
		}
		req.OutputMIMEType = "image/png"
	}

	// Parse thinking_level ("minimal", "medium", "high").
	if rawTL, ok := args["thinking_level"].(string); ok && strings.TrimSpace(rawTL) != "" {
		tl := strings.ToLower(strings.TrimSpace(rawTL))
		if tl != "minimal" && tl != "medium" && tl != "high" {
			return req, fmt.Errorf("unsupported thinking_level %q: must be 'minimal', 'medium', or 'high'", rawTL)
		}
		if len(req.ModelInfo.SupportedThinkingLevels) > 0 && !slices.Contains(req.ModelInfo.SupportedThinkingLevels, tl) {
			return req, fmt.Errorf("thinking_level %q is not supported by model %q (supported: %v)", tl, req.Model, req.ModelInfo.SupportedThinkingLevels)
		}
		req.ThinkingLevel = tl
	}

	// Parse grounding (["web_search"], ["image_search"], or both).
	if rawGrounding, present := args["grounding"]; present && rawGrounding != nil {
		list, ok := rawGrounding.([]interface{})
		if !ok {
			return req, fmt.Errorf("grounding must be an array of strings ('web_search', 'image_search')")
		}
		seen := make(map[string]bool)
		for _, item := range list {
			s, ok := item.(string)
			if !ok {
				return req, fmt.Errorf("each grounding entry must be a string ('web_search' or 'image_search')")
			}
			s = strings.ToLower(strings.TrimSpace(s))
			if s != "web_search" && s != "image_search" {
				return req, fmt.Errorf("unsupported grounding type %q: must be 'web_search' or 'image_search'", s)
			}
			if !seen[s] {
				seen[s] = true
				req.Grounding = append(req.Grounding, s)
			}
		}
	}

	// Parse images list.
	if rawImgs, present := args["images"]; present && rawImgs != nil {
		list, ok := rawImgs.([]interface{})
		if !ok {
			return req, fmt.Errorf("images must be an array of strings")
		}
		for _, item := range list {
			s, ok := item.(string)
			if !ok || strings.TrimSpace(s) == "" {
				return req, fmt.Errorf("each images entry must be a non-empty string (local path or gs:// URI)")
			}
			req.Images = append(req.Images, strings.TrimSpace(s))
		}
	}

	// Parse base_image & mask_image (binary PNG mask editing — must be paired).
	if bi, ok := args["base_image"].(string); ok {
		req.BaseImage = strings.TrimSpace(bi)
	}
	if mi, ok := args["mask_image"].(string); ok {
		req.MaskImage = strings.TrimSpace(mi)
	}
	if (req.BaseImage != "") != (req.MaskImage != "") {
		return req, fmt.Errorf("base_image and mask_image must both be provided together for binary mask editing")
	}
	if req.MaskImage != "" {
		if req.ModelInfo.CanonicalName != "" && !req.ModelInfo.SupportsInteractionsFeatures {
			return req, fmt.Errorf("binary mask editing is only supported on models with mask support (e.g. %s)", DefaultGeminiImageModel)
		}
		if InferGeminiInputMIMEType(req.MaskImage) != "image/png" {
			return req, fmt.Errorf("mask_image %q must be a lossless PNG (.png)", req.MaskImage)
		}
	}

	// Parse store_interaction & previous_interaction_id.
	if b, ok := args["store_interaction"].(bool); ok {
		req.StoreInteraction = b
	}
	if prev, ok := args["previous_interaction_id"].(string); ok && strings.TrimSpace(prev) != "" {
		req.PreviousInteractionID = strings.TrimSpace(prev)
		req.StoreInteraction = true
	}
	if (req.StoreInteraction || req.PreviousInteractionID != "") && req.ModelInfo.CanonicalName != "" && !req.ModelInfo.SupportsInteractionsFeatures {
		return req, fmt.Errorf("stateful Interactions (store_interaction / previous_interaction_id) require a model supporting Interactions API (e.g. %s)", DefaultGeminiImageModel)
	}

	// Prompt requirement: required unless task == "upscale" with at least one input image.
	if req.Task == GeminiImageTaskUpscale && len(req.Images) == 0 && req.BaseImage == "" {
		return req, fmt.Errorf("task='upscale' requires at least one input image in 'images'")
	}
	if req.Prompt == "" && req.Task != GeminiImageTaskUpscale {
		return req, fmt.Errorf("prompt must be a non-empty string and is required")
	}

	// Default aspect_ratio to "1:1" for non-upscale, non-custom-size, non-multi-turn
	// calls to preserve backwards compatibility when aspect_ratio is omitted.
	_, _, customSize := ParseCustomImageDimensions(req.ImageSize)
	req.IsCustomSize = customSize
	if !req.AspectRatioExplicit && !customSize && req.Task != GeminiImageTaskUpscale && req.PreviousInteractionID == "" && req.MaskImage == "" {
		req.AspectRatio = "1:1"
	}

	if req.ModelInfo.CanonicalName != "" {
		req.AspectRatio, req.ImageSize = ValidateGeminiImageParams(req.ModelInfo, req.Model, req.AspectRatio, req.ImageSize)
		_, _, req.IsCustomSize = ParseCustomImageDimensions(req.ImageSize)
	}

	return req, nil
}

// GeminiImageArtifact is one decoded image or SVG output returned by the
// Interactions API for a Gemini Image model.
type GeminiImageArtifact struct {
	Data     []byte
	MimeType string
}

// GeminiImageInteractionResult is the mapped result of a Nano Banana 3
// Interactions API call.
type GeminiImageInteractionResult struct {
	InteractionID string
	Artifacts     []GeminiImageArtifact
	Text          string
	ThoughtSteps  int
	SherlogLink   string
	Status        string
}

// GenerateGeminiImageInteraction executes a Gemini Image (Nano Banana 3) call
// through the Vertex Interactions API seam in mcp-common.
func GenerateGeminiImageInteraction(ctx context.Context, cfg *Config, req GeminiImageRequest) (*GeminiImageInteractionResult, error) {
	client, err := NewInteractionsClient(ctx, cfg)
	if err != nil {
		return nil, err
	}
	return generateGeminiImageWithClient(ctx, client, req)
}

func generateGeminiImageWithClient(ctx context.Context, client InteractionsClient, req GeminiImageRequest) (*GeminiImageInteractionResult, error) {
	wireReq, err := buildGeminiImageInteractionRequest(req)
	if err != nil {
		return nil, err
	}
	resp, err := client.Create(ctx, wireReq)
	if err != nil {
		return nil, err
	}
	return mapGeminiImageInteractionResponse(resp)
}

func buildGeminiImageInteractionRequest(req GeminiImageRequest) (*InteractionRequest, error) {
	var parts []Part

	// Binary mask edit parts (base_image + mask_image) with mandatory
	// {"type": "image_metadata", "reference_type": "..."} annotations.
	if req.BaseImage != "" {
		basePart, err := buildMediaInteractionPart(req.BaseImage, "image", []PartAnnotation{
			{Type: "image_metadata", ReferenceType: "base_image"},
		})
		if err != nil {
			return nil, fmt.Errorf("base_image: %w", err)
		}
		parts = append(parts, basePart)
	}
	if req.MaskImage != "" {
		maskPart, err := buildMediaInteractionPart(req.MaskImage, "image", []PartAnnotation{
			{Type: "image_metadata", ReferenceType: "mask"},
		})
		if err != nil {
			return nil, fmt.Errorf("mask_image: %w", err)
		}
		parts = append(parts, maskPart)
	}

	// Additional reference images / videos / PDFs.
	for _, mediaPath := range req.Images {
		mimeType := InferGeminiInputMIMEType(mediaPath)
		partType := "image"
		switch {
		case strings.HasPrefix(mimeType, "video/"):
			partType = "video"
		case mimeType == "application/pdf":
			partType = "document"
		}
		p, err := buildMediaInteractionPart(mediaPath, partType, nil)
		if err != nil {
			return nil, err
		}
		parts = append(parts, p)
	}

	if req.Prompt != "" {
		parts = append(parts, Part{Type: "text", Text: req.Prompt})
	}

	imgFormat := ImageResponseFormat{
		Type:       "image",
		MimeType:   req.OutputMIMEType,
		Background: req.Background,
	}
	var imgCfg *InteractionImageConfig
	if req.Task != "" {
		imgCfg = &InteractionImageConfig{Task: req.Task}
	}
	if req.IsCustomSize {
		// Per NB3 docs: custom WIDTHxHEIGHT belongs in generation_config.image_config.image_size,
		// and aspect_ratio must be omitted.
		if imgCfg == nil {
			imgCfg = &InteractionImageConfig{}
		}
		imgCfg.ImageSize = req.ImageSize
	} else {
		imgFormat.AspectRatio = req.AspectRatio
		imgFormat.ImageSize = req.ImageSize
	}

	wire := &InteractionRequest{
		Model:                 req.Model,
		PreviousInteractionID: req.PreviousInteractionID,
		Store:                 req.StoreInteraction,
		Input: []InputItem{
			{Type: "user_input", Content: parts},
		},
		ResponseFormat: []any{
			TextResponseFormat{Type: "text"},
			imgFormat,
		},
	}

	if req.ThinkingLevel != "" || imgCfg != nil {
		wire.GenerationConfig = &GenerationConfig{
			ThinkingLevel: req.ThinkingLevel,
			ImageConfig:   imgCfg,
		}
	}

	if len(req.Grounding) > 0 {
		wire.Tools = []InteractionTool{
			{Type: "google_search", SearchTypes: req.Grounding},
		}
	}

	return wire, nil
}

func buildMediaInteractionPart(mediaPath, partType string, annotations []PartAnnotation) (Part, error) {
	mimeType := InferGeminiInputMIMEType(mediaPath)
	if strings.HasPrefix(mediaPath, "gs://") || strings.HasPrefix(mediaPath, "http://") || strings.HasPrefix(mediaPath, "https://") {
		return Part{
			Type:        partType,
			MimeType:    mimeType,
			URI:         mediaPath,
			Annotations: annotations,
		}, nil
	}
	info, err := os.Stat(mediaPath)
	if err != nil {
		return Part{}, fmt.Errorf("failed to read %s file %q: %w", partType, mediaPath, err)
	}
	if info.IsDir() {
		return Part{}, fmt.Errorf("%s path %q is a directory, not a file", partType, mediaPath)
	}
	data, err := os.ReadFile(mediaPath)
	if err != nil {
		return Part{}, fmt.Errorf("failed to read %s file %q: %w", partType, mediaPath, err)
	}
	return Part{
		Type:        partType,
		MimeType:    mimeType,
		Data:        base64.StdEncoding.EncodeToString(data),
		Annotations: annotations,
	}, nil
}

// mapGeminiImageInteractionResponse walks ALL steps[] (falling back to outputs[])
// and collects every image/* artifact (including both image/svg+xml and image/png
// across multiple model_output steps for task="svg_layering").
func mapGeminiImageInteractionResponse(resp *InteractionResponse) (*GeminiImageInteractionResult, error) {
	if resp == nil {
		return nil, fmt.Errorf("gemini image interaction: nil response")
	}

	out := &GeminiImageInteractionResult{
		InteractionID: resp.ID,
		SherlogLink:   resp.SherlogLink,
		Status:        resp.Status,
	}

	steps := resp.Steps
	if len(steps) == 0 {
		steps = resp.Outputs
	}

	var textBuilder strings.Builder
	for _, step := range steps {
		if step.Type == "thought" {
			out.ThoughtSteps++
			continue
		}
		if step.Type != "" && step.Type != "model_output" && len(step.Content) == 0 && !strings.HasPrefix(step.MimeType, "image/") && step.Type != "image" && step.Type != "text" {
			// Skip non-output steps such as processing_call, processing_result,
			// google_search_call, and google_search_result.
			continue
		}

		for _, part := range step.Content {
			if part.Type == "thought" {
				continue
			}
			switch {
			case part.Type == "text" || part.Text != "":
				textBuilder.WriteString(part.Text)
			case strings.HasPrefix(strings.ToLower(part.MimeType), "image/") || part.Type == "image":
				if part.Data == "" {
					continue
				}
				decoded, err := base64.StdEncoding.DecodeString(part.Data)
				if err != nil {
					return nil, fmt.Errorf("gemini image interaction: failed to decode base64 image data: %w", err)
				}
				out.Artifacts = append(out.Artifacts, GeminiImageArtifact{
					Data:     decoded,
					MimeType: NormalizeImageMIMEType(part.MimeType),
				})
			}
		}

		if len(step.Content) == 0 {
			switch {
			case step.Type == "text" || step.Text != "":
				textBuilder.WriteString(step.Text)
			case (strings.HasPrefix(strings.ToLower(step.MimeType), "image/") || step.Type == "image") && step.Data != "":
				decoded, err := base64.StdEncoding.DecodeString(step.Data)
				if err != nil {
					return nil, fmt.Errorf("gemini image interaction: failed to decode base64 image data: %w", err)
				}
				out.Artifacts = append(out.Artifacts, GeminiImageArtifact{
					Data:     decoded,
					MimeType: NormalizeImageMIMEType(step.MimeType),
				})
			}
		}
	}

	out.Text = strings.TrimSpace(textBuilder.String())
	if len(out.Artifacts) == 0 && out.Text == "" {
		return out, fmt.Errorf("gemini image interaction: no image or text output returned (status=%q)", resp.Status)
	}
	return out, nil
}

// BuildMixedOutputFilenames derives deterministic filenames for one or more
// output artifacts that may have different MIME types (for example, svg_layering
// returning image/svg+xml alongside an image/png preview).
//   - If all artifacts share the same extension, this delegates directly to
//     BuildOutputFilenames (preserving exact existing behavior: stem.ext for 1,
//     stem_1.ext .. stem_N.ext for >1).
//   - If extensions differ (e.g. .svg and .png), each artifact gets its own true
//     extension; extensions that appear once use stem.ext (e.g. poster.svg and
//     poster.png), while repeated extensions get 1-based suffixes (poster_1.png,
//     poster_2.png).
func BuildMixedOutputFilenames(base string, mimeTypes []string) ([]string, error) {
	if strings.TrimSpace(base) == "" || len(mimeTypes) == 0 {
		return nil, nil
	}
	exts := make([]string, len(mimeTypes))
	extCounts := make(map[string]int, len(mimeTypes))
	for i, mt := range mimeTypes {
		ext := ExtensionForMIMEType(mt)
		exts[i] = ext
		extCounts[ext]++
	}
	if len(extCounts) == 1 {
		return BuildOutputFilenames(base, len(mimeTypes), mimeTypes[0])
	}

	stem := SanitizeBaseFilename(base)
	stem = strings.TrimSuffix(stem, path.Ext(stem))
	stem = strings.TrimSpace(stem)
	if stem == "" {
		return nil, fmt.Errorf("output filename %q sanitizes to an empty base name", base)
	}

	extSeen := make(map[string]int, len(extCounts))
	names := make([]string, len(mimeTypes))
	for i, ext := range exts {
		if extCounts[ext] == 1 {
			names[i] = stem + ext
		} else {
			extSeen[ext]++
			names[i] = fmt.Sprintf("%s_%d%s", stem, extSeen[ext], ext)
		}
	}
	return names, nil
}

// InferGeminiInputMIMEType infers the MIME type for a local path or URI passed
// to Gemini Image / Nano Banana tools, covering all documented image, PDF, and
// video input types.
func InferGeminiInputMIMEType(mediaPath string) string {
	switch strings.ToLower(filepath.Ext(mediaPath)) {
	case ".jpg", ".jpeg":
		return "image/jpeg"
	case ".png":
		return "image/png"
	case ".gif":
		return "image/gif"
	case ".webp":
		return "image/webp"
	case ".heic":
		return "image/heic"
	case ".heif":
		return "image/heif"
	case ".pdf":
		return "application/pdf"
	case ".mp4":
		return "video/mp4"
	case ".mov":
		return "video/quicktime"
	case ".webm":
		return "video/webm"
	case ".mpeg", ".mpg", ".mpegs":
		return "video/mpeg"
	case ".flv":
		return "video/x-flv"
	case ".wmv":
		return "video/wmv"
	case ".3gp", ".3gpp":
		return "video/3gpp"
	case ".avi":
		return "video/x-msvideo"
	case ".mkv":
		return "video/x-matroska"
	default:
		return "image/png"
	}
}

// BuildGeminiImageGenerateContentConfig constructs the genai.GenerateContentConfig
// for the non-Interactions GenerateContent path (shared by mcp-nanobanana-go and
// mcp-gemini-go). It wires ResponseModalities, ImageConfig (AspectRatio,
// ImageSize including custom WIDTHxHEIGHT, OutputMIMEType), ThinkingConfig
// (ThinkingLevel), GoogleSearch grounding (WebSearch / ImageSearch), and Seed.
func BuildGeminiImageGenerateContentConfig(req GeminiImageRequest, seed *int32) *genai.GenerateContentConfig {
	cfg := &genai.GenerateContentConfig{
		ResponseModalities: []string{"IMAGE", "TEXT"},
		ImageConfig: &genai.ImageConfig{
			AspectRatio:    req.AspectRatio,
			ImageSize:      req.ImageSize,
			OutputMIMEType: req.OutputMIMEType,
		},
		Seed: seed,
	}

	if req.ThinkingLevel != "" {
		cfg.ThinkingConfig = &genai.ThinkingConfig{
			ThinkingLevel: genai.ThinkingLevel(strings.ToUpper(req.ThinkingLevel)),
		}
	}

	if len(req.Grounding) > 0 {
		st := &genai.SearchTypes{}
		for _, g := range req.Grounding {
			switch g {
			case "web_search":
				st.WebSearch = &genai.WebSearch{}
			case "image_search":
				st.ImageSearch = &genai.ImageSearch{}
			}
		}
		cfg.Tools = []*genai.Tool{
			{GoogleSearch: &genai.GoogleSearch{SearchTypes: st}},
		}
	}

	return cfg
}
