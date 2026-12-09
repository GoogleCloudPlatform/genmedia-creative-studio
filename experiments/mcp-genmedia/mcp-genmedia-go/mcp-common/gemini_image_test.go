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

package common

import (
	"context"
	"encoding/base64"
	"encoding/json"
	"os"
	"path/filepath"
	"reflect"
	"strings"
	"testing"

	"google.golang.org/genai"
)

func TestParseCustomImageDimensions(t *testing.T) {
	valid := []struct {
		in     string
		w, h   int
	}{
		{"1536x768", 1536, 768},
		{"512x512", 512, 512},
		{"2048x2048", 2048, 2048},
		{"1024X512", 1024, 512},
	}
	for _, tc := range valid {
		w, h, ok := ParseCustomImageDimensions(tc.in)
		if !ok || w != tc.w || h != tc.h {
			t.Errorf("ParseCustomImageDimensions(%q) = (%d,%d,%v), want (%d,%d,true)", tc.in, w, h, ok, tc.w, tc.h)
		}
	}

	invalid := []string{"", "1K", "4K", "256x256", "4096x4096", "4000x400", "abcxdef", "1024x0", "-512x512"}
	for _, in := range invalid {
		if _, _, ok := ParseCustomImageDimensions(in); ok {
			t.Errorf("ParseCustomImageDimensions(%q) = ok, want false", in)
		}
	}
}

func TestValidateGeminiImageParamsNanoBanana3(t *testing.T) {
	nb3 := SupportedGeminiImageModels["gemini-nano-banana-3"]
	nb21 := SupportedGeminiImageModels["gemini-nano-banana-2.1"]

	// 8K is valid on NB3, dropped on NB2.1.
	ar, sz := ValidateGeminiImageParams(nb3, nb3.CanonicalName, "16:9", "8K")
	if ar != "16:9" || sz != "8K" {
		t.Errorf("NB3 8K = (%q, %q), want (16:9, 8K)", ar, sz)
	}
	ar, sz = ValidateGeminiImageParams(nb21, nb21.CanonicalName, "16:9", "8K")
	if ar != "16:9" || sz != "" {
		t.Errorf("NB2.1 8K = (%q, %q), want (16:9, '')", ar, sz)
	}

	// Custom WIDTHxHEIGHT clears aspect_ratio on NB3, dropped on NB2.1.
	ar, sz = ValidateGeminiImageParams(nb3, nb3.CanonicalName, "16:9", "1536X768")
	if ar != "" || sz != "1536x768" {
		t.Errorf("NB3 custom WxH = (%q, %q), want ('', 1536x768)", ar, sz)
	}
	ar, sz = ValidateGeminiImageParams(nb21, nb21.CanonicalName, "16:9", "1536x768")
	if ar != "16:9" || sz != "" {
		t.Errorf("NB2.1 custom WxH = (%q, %q), want (16:9, '')", ar, sz)
	}

	// 9:21 is NOT supported on NB3 (falls back to 1:1), supported on NB2.1.
	ar, _ = ValidateGeminiImageParams(nb3, nb3.CanonicalName, "9:21", "1K")
	if ar != "1:1" {
		t.Errorf("NB3 9:21 aspect_ratio = %q, want fallback 1:1", ar)
	}
	ar, _ = ValidateGeminiImageParams(nb21, nb21.CanonicalName, "9:21", "1K")
	if ar != "9:21" {
		t.Errorf("NB2.1 9:21 aspect_ratio = %q, want 9:21", ar)
	}
}

func TestParseGeminiImageArgs(t *testing.T) {
	t.Run("defaults to gemini-nano-banana-3", func(t *testing.T) {
		req, err := ParseGeminiImageArgs(map[string]any{"prompt": "a red apple"}, &Config{})
		if err != nil {
			t.Fatalf("unexpected error: %v", err)
		}
		if req.Model != DefaultGeminiImageModel {
			t.Errorf("Model = %q, want %q", req.Model, DefaultGeminiImageModel)
		}
		if req.AspectRatio != "1:1" {
			t.Errorf("AspectRatio = %q, want 1:1", req.AspectRatio)
		}
		if req.UseInteractions() {
			t.Error("plain text-to-image should not require Interactions API")
		}
	})

	t.Run("custom dimensions omit default aspect_ratio", func(t *testing.T) {
		req, err := ParseGeminiImageArgs(map[string]any{
			"prompt":     "wide editorial banner",
			"image_size": "1536x768",
		}, &Config{})
		if err != nil {
			t.Fatalf("unexpected error: %v", err)
		}
		if req.AspectRatio != "" || req.ImageSize != "1536x768" || !req.IsCustomSize {
			t.Errorf("got (%q, %q, custom=%v), want ('', 1536x768, true)", req.AspectRatio, req.ImageSize, req.IsCustomSize)
		}
	})

	t.Run("transparent background forces image/png and uses Interactions", func(t *testing.T) {
		req, err := ParseGeminiImageArgs(map[string]any{
			"prompt":     "die-cut rocket sticker",
			"background": "transparent",
		}, &Config{})
		if err != nil {
			t.Fatalf("unexpected error: %v", err)
		}
		if req.OutputMIMEType != "image/png" {
			t.Errorf("OutputMIMEType = %q, want image/png", req.OutputMIMEType)
		}
		if !req.UseInteractions() {
			t.Error("background=transparent should route via Interactions API")
		}
	})

	t.Run("upscale allows empty prompt when image provided", func(t *testing.T) {
		req, err := ParseGeminiImageArgs(map[string]any{
			"task":       "upscale",
			"image_size": "2K",
			"images":     []any{"gs://bucket/input.png"},
		}, &Config{})
		if err != nil {
			t.Fatalf("unexpected error: %v", err)
		}
		if req.Task != GeminiImageTaskUpscale || !req.UseInteractions() {
			t.Errorf("unexpected upscale req: %+v", req)
		}
		if req.AspectRatio != "" {
			t.Errorf("upscale should not force aspect_ratio=1:1, got %q", req.AspectRatio)
		}
	})

	t.Run("previous_interaction_id implies store_interaction=true", func(t *testing.T) {
		req, err := ParseGeminiImageArgs(map[string]any{
			"prompt":                  "make it green",
			"previous_interaction_id": "v1_abc",
		}, &Config{})
		if err != nil {
			t.Fatalf("unexpected error: %v", err)
		}
		if !req.StoreInteraction || !req.UseInteractions() {
			t.Errorf("expected StoreInteraction=true and UseInteractions=true, got %+v", req)
		}
	})

	t.Run("validation errors", func(t *testing.T) {
		cases := []struct {
			name    string
			args    map[string]any
			wantSub string
		}{
			{"missing prompt", map[string]any{}, "prompt must be a non-empty string"},
			{"low thinking_level rejected", map[string]any{"prompt": "hi", "thinking_level": "low"}, "unsupported thinking_level"},
			{"transparent + jpeg rejected", map[string]any{"prompt": "hi", "background": "transparent", "output_mime_type": "image/jpeg"}, "requires PNG"},
			{"unpaired mask_image", map[string]any{"prompt": "hi", "mask_image": "m.png"}, "must both be provided"},
			{"non-png mask_image", map[string]any{"prompt": "hi", "base_image": "a.jpg", "mask_image": "m.jpg"}, "lossless PNG"},
			{"upscale without image", map[string]any{"task": "upscale"}, "requires at least one input image"},
			{"invalid grounding", map[string]any{"prompt": "hi", "grounding": []any{"maps"}}, "unsupported grounding"},
			{"task on legacy model", map[string]any{"prompt": "hi", "model": "gemini-nano-banana-2.1", "task": "svg_layering"}, "not supported by model"},
		}
		for _, tc := range cases {
			t.Run(tc.name, func(t *testing.T) {
				_, err := ParseGeminiImageArgs(tc.args, &Config{})
				if err == nil || !strings.Contains(err.Error(), tc.wantSub) {
					t.Errorf("ParseGeminiImageArgs(%s) err = %v, want substring %q", tc.name, err, tc.wantSub)
				}
			})
		}
	})
}

func TestBuildGeminiImageGenerateContentConfig(t *testing.T) {
	req, err := ParseGeminiImageArgs(map[string]any{
		"prompt":           "skyline poster",
		"image_size":       "1536x768",
		"output_mime_type": "image/jpeg",
		"thinking_level":   "high",
		"grounding":        []any{"web_search", "image_search"},
	}, &Config{})
	if err != nil {
		t.Fatalf("ParseGeminiImageArgs: %v", err)
	}
	cfg := BuildGeminiImageGenerateContentConfig(req, nil)
	if cfg.ImageConfig.ImageSize != "1536x768" || cfg.ImageConfig.AspectRatio != "" {
		t.Errorf("ImageConfig = %+v", cfg.ImageConfig)
	}
	if cfg.ImageConfig.OutputMIMEType != "image/jpeg" {
		t.Errorf("OutputMIMEType = %q, want image/jpeg", cfg.ImageConfig.OutputMIMEType)
	}
	if cfg.ThinkingConfig == nil || cfg.ThinkingConfig.ThinkingLevel != genai.ThinkingLevelHigh {
		t.Errorf("ThinkingConfig = %+v, want HIGH", cfg.ThinkingConfig)
	}
	if len(cfg.Tools) != 1 || cfg.Tools[0].GoogleSearch == nil || cfg.Tools[0].GoogleSearch.SearchTypes == nil {
		t.Fatalf("Tools = %+v, want GoogleSearch with SearchTypes", cfg.Tools)
	}
	st := cfg.Tools[0].GoogleSearch.SearchTypes
	if st.WebSearch == nil || st.ImageSearch == nil {
		t.Errorf("SearchTypes = %+v, want both WebSearch and ImageSearch", st)
	}
}

func TestBuildGeminiImageInteractionRequestMaskAndSVG(t *testing.T) {
	dir := t.TempDir()
	basePath := filepath.Join(dir, "base.png")
	maskPath := filepath.Join(dir, "mask.png")
	_ = os.WriteFile(basePath, []byte("BASEPNG"), 0o600)
	_ = os.WriteFile(maskPath, []byte("MASKPNG"), 0o600)

	req, err := ParseGeminiImageArgs(map[string]any{
		"prompt":                  "replace masked region",
		"base_image":              basePath,
		"mask_image":              maskPath,
		"background":              "opaque",
		"thinking_level":          "minimal",
		"previous_interaction_id": "v1_prev",
		"grounding":               []any{"web_search"},
	}, &Config{})
	if err != nil {
		t.Fatalf("ParseGeminiImageArgs: %v", err)
	}

	wire, err := buildGeminiImageInteractionRequest(req)
	if err != nil {
		t.Fatalf("buildGeminiImageInteractionRequest: %v", err)
	}
	if !needsRawCreate(wire) {
		t.Error("expected needsRawCreate=true for masked/chaining NB3 interaction")
	}
	if wire.PreviousInteractionID != "v1_prev" || !wire.Store {
		t.Errorf("PreviousInteractionID=%q Store=%v", wire.PreviousInteractionID, wire.Store)
	}
	if len(wire.Tools) != 1 || wire.Tools[0].Type != "google_search" {
		t.Errorf("Tools = %+v", wire.Tools)
	}

	// Verify exact JSON wire structure includes mandatory annotation type="image_metadata".
	raw, err := json.Marshal(wire)
	if err != nil {
		t.Fatalf("json.Marshal: %v", err)
	}
	s := string(raw)
	if !strings.Contains(s, `"type":"image_metadata"`) || !strings.Contains(s, `"reference_type":"base_image"`) || !strings.Contains(s, `"reference_type":"mask"`) {
		t.Errorf("marshaled wire missing required mask annotations: %s", s)
	}
}

func TestMapGeminiImageInteractionResponseSVGLayering(t *testing.T) {
	svgB64 := base64.StdEncoding.EncodeToString([]byte(`<svg xmlns="http://www.w3.org/2000/svg"></svg>`))
	pngB64 := base64.StdEncoding.EncodeToString([]byte("PNGDATA"))

	// Mirrors the exact Spike 2 svg_layering wire response with processing_call,
	// processing_result, thought, and TWO separate model_output steps.
	respJSON := `{
		"id": "v1_svg_123",
		"object": "interaction",
		"status": "completed",
		"steps": [
			{"type": "processing_call", "id": "call_1"},
			{"type": "processing_result", "call_id": "call_1"},
			{"type": "model_output", "content": [{"type": "image", "mime_type": "image/svg+xml", "data": "` + svgB64 + `"}]},
			{"type": "thought", "signature": "AAAA"},
			{"type": "model_output", "content": [{"type": "image", "mime_type": "image/png", "data": "` + pngB64 + `"}]}
		]
	}`

	resp, err := decodeInteractionResponse([]byte(respJSON))
	if err != nil {
		t.Fatalf("decodeInteractionResponse: %v", err)
	}
	fake := &fakeInteractionsClient{resp: resp}

	req, err := ParseGeminiImageArgs(map[string]any{
		"prompt": "poster",
		"task":   "svg_layering",
	}, &Config{})
	if err != nil {
		t.Fatalf("ParseGeminiImageArgs: %v", err)
	}

	res, err := generateGeminiImageWithClient(context.Background(), fake, req)
	if err != nil {
		t.Fatalf("generateGeminiImageWithClient: %v", err)
	}
	if res.InteractionID != "v1_svg_123" {
		t.Errorf("InteractionID = %q, want v1_svg_123", res.InteractionID)
	}
	if res.ThoughtSteps != 1 {
		t.Errorf("ThoughtSteps = %d, want 1", res.ThoughtSteps)
	}
	if len(res.Artifacts) != 2 {
		t.Fatalf("len(Artifacts) = %d, want 2 (svg + png)", len(res.Artifacts))
	}
	if res.Artifacts[0].MimeType != "image/svg+xml" || res.Artifacts[1].MimeType != "image/png" {
		t.Errorf("Artifact MIME types = [%s, %s], want [image/svg+xml, image/png]", res.Artifacts[0].MimeType, res.Artifacts[1].MimeType)
	}
}

func TestMapGeminiImageInteractionResponseSkipsThoughtPartInContent(t *testing.T) {
	pngB64 := base64.StdEncoding.EncodeToString([]byte("PNGDATA"))
	resp := &InteractionResponse{
		ID:     "v1_thought_part",
		Status: "completed",
		Steps: []Step{
			{
				Type: "model_output",
				Content: []Part{
					{Type: "thought", Text: "secret internal reasoning"},
					{Type: "text", Text: "Here is your image."},
					{Type: "image", MimeType: "image/png", Data: pngB64},
				},
			},
		},
	}
	res, err := mapGeminiImageInteractionResponse(resp)
	if err != nil {
		t.Fatalf("mapGeminiImageInteractionResponse: %v", err)
	}
	if res.Text != "Here is your image." {
		t.Errorf("Text = %q, want %q", res.Text, "Here is your image.")
	}
	if len(res.Artifacts) != 1 {
		t.Fatalf("len(Artifacts) = %d, want 1", len(res.Artifacts))
	}
}

func TestBuildMixedOutputFilenames(t *testing.T) {
	// Same extension -> delegates to BuildOutputFilenames (_1, _2).
	got, err := BuildMixedOutputFilenames("hero.png", []string{"image/png", "image/png"})
	if err != nil {
		t.Fatalf("unexpected error: %v", err)
	}
	if want := []string{"hero_1.png", "hero_2.png"}; !reflect.DeepEqual(got, want) {
		t.Errorf("same ext = %v, want %v", got, want)
	}

	// Mixed extensions (svg_layering) -> poster.svg and poster.png.
	got, err = BuildMixedOutputFilenames("poster.png", []string{"image/svg+xml", "image/png"})
	if err != nil {
		t.Fatalf("unexpected error: %v", err)
	}
	if want := []string{"poster.svg", "poster.png"}; !reflect.DeepEqual(got, want) {
		t.Errorf("mixed ext = %v, want %v", got, want)
	}
}

func TestBuildGeminiImageInteractionRequestBlocksLocalInputsOverHTTP(t *testing.T) {
	dir := t.TempDir()
	basePath := filepath.Join(dir, "base.png")
	maskPath := filepath.Join(dir, "mask.png")
	_ = os.WriteFile(basePath, []byte("BASEPNG"), 0o600)
	_ = os.WriteFile(maskPath, []byte("MASKPNG"), 0o600)

	SetActiveTransport("http")
	t.Cleanup(func() { SetActiveTransport("stdio") })
	t.Setenv(InputRootEnvVar, "")

	req, err := ParseGeminiImageArgs(map[string]any{
		"prompt":     "edit mask",
		"base_image": basePath,
		"mask_image": maskPath,
	}, &Config{})
	if err != nil {
		t.Fatalf("ParseGeminiImageArgs: %v", err)
	}
	if _, err := buildGeminiImageInteractionRequest(req); err == nil || !strings.Contains(err.Error(), "disabled over http") {
		t.Fatalf("expected HTTP local-input rejection for base_image/mask_image, got: %v", err)
	}

	// gs:// URIs remain allowed over HTTP transport.
	gcsReq, err := ParseGeminiImageArgs(map[string]any{
		"prompt":     "edit mask",
		"base_image": "gs://bucket/base.png",
		"mask_image": "gs://bucket/mask.png",
	}, &Config{})
	if err != nil {
		t.Fatalf("ParseGeminiImageArgs(gcs): %v", err)
	}
	if _, err := buildGeminiImageInteractionRequest(gcsReq); err != nil {
		t.Fatalf("expected gs:// mask inputs to succeed over HTTP, got: %v", err)
	}
}
