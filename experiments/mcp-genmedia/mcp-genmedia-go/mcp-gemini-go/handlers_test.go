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

package main

import (
	"context"
	"encoding/base64"
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"reflect"
	"strings"
	"testing"

	"github.com/mark3labs/mcp-go/mcp"
	"google.golang.org/genai"

	common "github.com/GoogleCloudPlatform/genmedia-creative-studio/experiments/mcp-genmedia/mcp-genmedia-go/mcp-common"
)

func TestGeminiGenerateContentGCSInputs(t *testing.T) {
	original := appConfig
	appConfig = &common.Config{}
	t.Cleanup(func() { appConfig = original })

	requests := make(chan []genai.Content, 1)
	vertex := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		var got struct{ Contents []genai.Content }
		if err := json.NewDecoder(r.Body).Decode(&got); err != nil {
			t.Errorf("decode generateContent request: %v", err)
		}
		requests <- got.Contents
		w.Header().Set("Content-Type", "application/json")
		_, _ = w.Write([]byte(`{"candidates":[{"content":{"parts":[{"text":"ok"}]}}]}`))
	}))
	defer vertex.Close()

	client, err := genai.NewClient(t.Context(), &genai.ClientConfig{
		Backend:    genai.BackendVertexAI,
		Project:    "test",
		Location:   "global",
		HTTPClient: vertex.Client(),
		HTTPOptions: genai.HTTPOptions{
			BaseURL: vertex.URL,
		},
	})
	if err != nil {
		t.Fatal(err)
	}

	inputs := []any{
		"gs://test-bucket/a.jpg",
		"gs://test-bucket/b.png",
		"gs://test-bucket/c.webp",
		"gs://test-bucket/d.mp4",
		"gs://test-bucket/e.pdf",
	}
	wantMimes := []string{
		"image/jpeg",
		"image/png",
		"image/webp",
		"video/mp4",
		"application/pdf",
	}

	req := mcp.CallToolRequest{
		Params: mcp.CallToolParams{
			Arguments: map[string]any{
				"prompt": "describe",
				"images": inputs,
			},
		},
	}
	res, err := geminiGenerateContentHandler(client, t.Context(), req)
	if err != nil || res == nil || res.IsError {
		t.Fatalf("geminiGenerateContentHandler: result=%v err=%v", res, err)
	}

	contents := <-requests
	if len(contents) != 1 || len(contents[0].Parts) != 1+len(inputs) {
		t.Fatalf("unexpected request contents: %+v", contents)
	}
	for i, wantMime := range wantMimes {
		file := contents[0].Parts[i+1].FileData
		if file == nil || file.FileURI != inputs[i] || file.MIMEType != wantMime {
			t.Errorf("fileData for %s = %+v, want URI %s and MIME %s", inputs[i], file, inputs[i], wantMime)
		}
	}
}

func imageResponse(parts ...*genai.Part) *genai.GenerateContentResponse {
	return &genai.GenerateContentResponse{
		Candidates: []*genai.Candidate{{Content: &genai.Content{Parts: parts}}},
	}
}

func textPart(s string) *genai.Part { return &genai.Part{Text: s} }

func imagePart(mime string, data []byte) *genai.Part {
	return &genai.Part{InlineData: &genai.Blob{MIMEType: mime, Data: data}}
}

// TestProcessGeminiImageResponseNaming exercises the actual handler response path
// (two-pass count/assign, imgIdx, output_filename -> local write target) with an
// injected write seam, so the naming wiring is validated without a live client.
func TestProcessGeminiImageResponseNaming(t *testing.T) {
	orig := writeFileFn
	t.Cleanup(func() { writeFileFn = orig })

	capture := func() *[]string {
		var got []string
		writeFileFn = func(path string, _ []byte, _ os.FileMode) error {
			got = append(got, filepath.Base(path))
			return nil
		}
		return &got
	}

	t.Run("output_filename single, extension forced", func(t *testing.T) {
		got := capture()
		// output_directory is confined to MCP_OUTPUT_ROOT (CWE-22): pass a relative
		// dir under a configured root instead of an absolute temp dir.
		dir := t.TempDir()
		t.Setenv("MCP_OUTPUT_ROOT", filepath.Dir(dir))
		resp := imageResponse(textPart("hi"), imagePart("image/png", []byte("a")))
		// Wrong client extension (.jpeg) must be forced to the true MIME (.png).
		if _, err := processGeminiImageResponse(context.Background(), resp, map[string]any{"output_filename": "hero.jpeg"}, filepath.Base(dir), "", "", ""); err != nil {
			t.Fatalf("error: %v", err)
		}
		if want := []string{"hero.png"}; !reflect.DeepEqual(*got, want) {
			t.Errorf("written names = %v, want %v", *got, want)
		}
	})

	t.Run("output_filename multiple, 1-based suffix", func(t *testing.T) {
		got := capture()
		dir := t.TempDir()
		t.Setenv("MCP_OUTPUT_ROOT", filepath.Dir(dir))
		resp := imageResponse(
			imagePart("image/png", []byte("a")),
			imagePart("image/png", []byte("b")),
			imagePart("image/png", []byte("c")),
		)
		if _, err := processGeminiImageResponse(context.Background(), resp, map[string]any{"output_filename": "hero"}, filepath.Base(dir), "", "", ""); err != nil {
			t.Fatalf("error: %v", err)
		}
		want := []string{"hero_1.png", "hero_2.png", "hero_3.png"}
		if !reflect.DeepEqual(*got, want) {
			t.Errorf("written names = %v, want %v", *got, want)
		}
	})

	t.Run("unset output_filename keeps legacy gemini_* scheme", func(t *testing.T) {
		got := capture()
		dir := t.TempDir()
		t.Setenv("MCP_OUTPUT_ROOT", filepath.Dir(dir))
		resp := imageResponse(imagePart("image/jpeg", []byte("a")))
		if _, err := processGeminiImageResponse(context.Background(), resp, map[string]any{}, filepath.Base(dir), "", "", ""); err != nil {
			t.Fatalf("error: %v", err)
		}
		if len(*got) != 1 || filepath.Ext((*got)[0]) != ".jpg" || (*got)[0][:7] != "gemini_" {
			t.Errorf("expected legacy gemini_*.jpg name, got %v", *got)
		}
	})

	t.Run("skips thought text and draft inline images when writing files", func(t *testing.T) {
		var gotNames []string
		var gotData [][]byte
		writeFileFn = func(path string, data []byte, _ os.FileMode) error {
			gotNames = append(gotNames, filepath.Base(path))
			gotData = append(gotData, data)
			return nil
		}
		dir := t.TempDir()
		t.Setenv("MCP_OUTPUT_ROOT", filepath.Dir(dir))
		resp := imageResponse(
			&genai.Part{Thought: true, Text: "internal planning"},
			&genai.Part{Thought: true, InlineData: &genai.Blob{MIMEType: "image/jpeg", Data: []byte("draft-1k")}},
			textPart("final caption"),
			imagePart("image/png", []byte("final-4k")),
		)
		res, err := processGeminiImageResponse(context.Background(), resp, map[string]any{"output_filename": "hero"}, filepath.Base(dir), "", "", "")
		if err != nil {
			t.Fatalf("error: %v", err)
		}
		if want := []string{"hero.png"}; !reflect.DeepEqual(gotNames, want) {
			t.Fatalf("written names = %v, want %v", gotNames, want)
		}
		if string(gotData[0]) != "final-4k" {
			t.Errorf("written data = %q, want final-4k", gotData[0])
		}
		text := res.Content[0].(mcp.TextContent).Text
		if strings.Contains(text, "internal planning") {
			t.Errorf("summary leaked thought text: %q", text)
		}
		if !strings.Contains(text, "final caption") || !strings.Contains(text, "Generated and saved 1 image(s)") {
			t.Errorf("unexpected summary text: %q", text)
		}
	})

	t.Run("skips thought draft images in inline base64 MCP response", func(t *testing.T) {
		resp := imageResponse(
			&genai.Part{Thought: true, Text: "internal planning"},
			&genai.Part{Thought: true, InlineData: &genai.Blob{MIMEType: "image/jpeg", Data: []byte("draft-1k")}},
			imagePart("image/png", []byte("final-4k")),
		)
		res, err := processGeminiImageResponse(context.Background(), resp, map[string]any{}, "", "", "", "")
		if err != nil {
			t.Fatalf("error: %v", err)
		}
		if len(res.Content) != 2 {
			t.Fatalf("content items = %d, want 2 (1 text + 1 image)", len(res.Content))
		}
		text := res.Content[0].(mcp.TextContent).Text
		if strings.Contains(text, "internal planning") {
			t.Errorf("summary leaked thought text: %q", text)
		}
		img, ok := res.Content[1].(mcp.ImageContent)
		if !ok {
			t.Fatalf("content[1] has type %T, want mcp.ImageContent", res.Content[1])
		}
		wantB64 := base64.StdEncoding.EncodeToString([]byte("final-4k"))
		if img.MIMEType != "image/png" || img.Data != wantB64 {
			t.Errorf("inline image = (%q, %q), want (image/png, %q)", img.MIMEType, img.Data, wantB64)
		}
	})

	t.Run("omits image/svg+xml inline with note on GenerateContent path", func(t *testing.T) {
		resp := imageResponse(
			imagePart("image/svg+xml", []byte("<svg></svg>")),
			imagePart("image/png", []byte("raster")),
		)
		res, err := processGeminiImageResponse(context.Background(), resp, map[string]any{}, "", "", "", "")
		if err != nil {
			t.Fatalf("error: %v", err)
		}
		if len(res.Content) != 2 {
			t.Fatalf("content items = %d, want 2 (1 text + 1 PNG image)", len(res.Content))
		}
		img, ok := res.Content[1].(mcp.ImageContent)
		if !ok || img.MIMEType != "image/png" {
			t.Fatalf("content[1] = %#v, want image/png ImageContent", res.Content[1])
		}
		text := res.Content[0].(mcp.TextContent).Text
		if !strings.Contains(text, "omitted from the inline MCP response") {
			t.Errorf("summary missing omitted SVG note: %q", text)
		}
		if strings.Contains(text, "GENMEDIA_BUCKET") {
			t.Errorf("mcp-gemini-go summary unexpectedly mentioned GENMEDIA_BUCKET: %q", text)
		}
	})
}

func TestProcessGeminiInteractionImageResponseInlineSVG(t *testing.T) {
	origWrite := writeFileFn
	origUpload := uploadToGCSFn
	t.Cleanup(func() {
		writeFileFn = origWrite
		uploadToGCSFn = origUpload
	})

	t.Run("omits image/svg+xml inline with note while returning companion PNG preview", func(t *testing.T) {
		in := &common.GeminiImageInteractionResult{
			InteractionID: "v1_gemini_svg",
			Artifacts: []common.GeminiImageArtifact{
				{Data: []byte("<svg xmlns=\"http://www.w3.org/2000/svg\"></svg>"), MimeType: "image/svg+xml"},
				{Data: []byte("preview-png"), MimeType: "image/png"},
			},
		}
		res, err := processGeminiInteractionImageResponse(context.Background(), in, map[string]any{}, "", "", "", "")
		if err != nil {
			t.Fatalf("processGeminiInteractionImageResponse error: %v", err)
		}
		if len(res.Content) != 2 {
			t.Fatalf("content items = %d, want 2 (1 text + 1 PNG image)", len(res.Content))
		}
		img, ok := res.Content[1].(mcp.ImageContent)
		if !ok {
			t.Fatalf("content[1] has type %T, want mcp.ImageContent", res.Content[1])
		}
		wantPNG := base64.StdEncoding.EncodeToString([]byte("preview-png"))
		if img.MIMEType != "image/png" || img.Data != wantPNG {
			t.Errorf("inline image = (%q, %q), want (image/png, %q)", img.MIMEType, img.Data, wantPNG)
		}
		text := res.Content[0].(mcp.TextContent).Text
		for _, want := range []string{
			"included in this MCP response as base64 data",
			"image/svg+xml",
			"output_directory or gcs_bucket_uri",
			"Interaction ID: v1_gemini_svg",
		} {
			if !strings.Contains(text, want) {
				t.Errorf("summary missing %q; got %q", want, text)
			}
		}
		if strings.Contains(text, "GENMEDIA_BUCKET") {
			t.Errorf("mcp-gemini-go summary unexpectedly mentioned GENMEDIA_BUCKET: %q", text)
		}
	})

	t.Run("omits image/svg+xml inline without base64 notice when SVG is the only artifact", func(t *testing.T) {
		in := &common.GeminiImageInteractionResult{
			Artifacts: []common.GeminiImageArtifact{
				{Data: []byte("<svg></svg>"), MimeType: "image/svg+xml"},
			},
		}
		res, err := processGeminiInteractionImageResponse(context.Background(), in, map[string]any{}, "", "", "", "")
		if err != nil {
			t.Fatalf("processGeminiInteractionImageResponse error: %v", err)
		}
		if len(res.Content) != 1 {
			t.Fatalf("content items = %d, want 1 (text only)", len(res.Content))
		}
		text := res.Content[0].(mcp.TextContent).Text
		if strings.Contains(text, "included in this MCP response as base64 data") {
			t.Errorf("summary falsely claimed base64 image data was included: %q", text)
		}
		if !strings.Contains(text, "omitted from the inline MCP response") {
			t.Errorf("summary missing omitted SVG note: %q", text)
		}
	})

	t.Run("persists both SVG and PNG without omission note when output_directory is set", func(t *testing.T) {
		var written []string
		writeFileFn = func(path string, _ []byte, _ os.FileMode) error {
			written = append(written, filepath.Base(path))
			return nil
		}
		dir := t.TempDir()
		t.Setenv("MCP_OUTPUT_ROOT", filepath.Dir(dir))
		in := &common.GeminiImageInteractionResult{
			Artifacts: []common.GeminiImageArtifact{
				{Data: []byte("<svg></svg>"), MimeType: "image/svg+xml"},
				{Data: []byte("preview-png"), MimeType: "image/png"},
			},
		}
		res, err := processGeminiInteractionImageResponse(context.Background(), in, map[string]any{"output_filename": "poster"}, filepath.Base(dir), "", "", "")
		if err != nil {
			t.Fatalf("processGeminiInteractionImageResponse error: %v", err)
		}
		if want := []string{"poster.svg", "poster.png"}; !reflect.DeepEqual(written, want) {
			t.Errorf("written files = %v, want %v", written, want)
		}
		if len(res.Content) != 1 {
			t.Fatalf("content items = %d, want 1 (no inline images when persisted)", len(res.Content))
		}
		text := res.Content[0].(mcp.TextContent).Text
		if strings.Contains(text, "omitted from the inline MCP response") {
			t.Errorf("persisted response unexpectedly included omission note: %q", text)
		}
	})
}
