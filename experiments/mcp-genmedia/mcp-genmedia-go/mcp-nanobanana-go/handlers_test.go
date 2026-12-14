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
	"errors"
	"fmt"
	"net/http"
	"net/http/httptest"
	"reflect"
	"strings"
	"testing"
	"time"

	"github.com/mark3labs/mcp-go/mcp"
	"google.golang.org/genai"

	common "github.com/GoogleCloudPlatform/genmedia-creative-studio/experiments/mcp-genmedia/mcp-genmedia-go/mcp-common"
)

func TestGenerateContentGCSImageInputs(t *testing.T) {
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
		Backend: genai.BackendVertexAI, Project: "test", Location: "global",
		HTTPClient: vertex.Client(), HTTPOptions: genai.HTTPOptions{BaseURL: vertex.URL},
	})
	if err != nil {
		t.Fatal(err)
	}
	images := []any{"gs://test-bucket/a.jpg", "gs://test-bucket/b.png", "gs://test-bucket/c.webp"}
	req := mcp.CallToolRequest{Params: mcp.CallToolParams{Arguments: map[string]any{"prompt": "edit", "images": images}}}
	res, err := nanobananaGenerateContentHandler(client, t.Context(), req)
	if err != nil || res == nil || res.IsError {
		t.Fatalf("generate content: result=%v err=%v", res, err)
	}
	contents := <-requests
	if len(contents) != 1 || len(contents[0].Parts) != 1+len(images) {
		t.Fatalf("unexpected request contents: %+v", contents)
	}
	for i, mime := range []string{"image/jpeg", "image/png", "image/webp"} {
		file := contents[0].Parts[i+1].FileData // first part is the prompt
		if file == nil || file.FileURI != images[i] || file.MIMEType != mime {
			t.Errorf("fileData for %s = %+v, want original URI and %s", images[i], file, mime)
		}
	}
}

func TestExtForMimeType(t *testing.T) {
	tests := []struct {
		mimeType string
		want     string
	}{
		{"image/jpeg", ".jpg"},
		{"image/webp", ".webp"},
		{"image/gif", ".gif"},
		{"image/svg+xml", ".svg"},
		{"image/png", ".png"},
		{"application/octet-stream", ".png"}, // unknown -> default png
		{"", ".png"},                         // empty -> default png
		{"image/JPEG", ".png"},               // case-sensitive: not matched -> default png
	}
	for _, tc := range tests {
		t.Run(tc.mimeType, func(t *testing.T) {
			if got := extForMimeType(tc.mimeType); got != tc.want {
				t.Errorf("extForMimeType(%q) = %q, want %q", tc.mimeType, got, tc.want)
			}
		})
	}
}

// TestBuildImageFilenames covers the nanobanana naming decision: unset -> nil
// (default scheme), n==1 -> foo.png, n>1 -> foo_1.png..foo_n.png, extension
// forced to the real MIME type.
func TestBuildImageFilenames(t *testing.T) {
	tests := []struct {
		name     string
		base     string
		count    int
		mimeType string
		want     []string
		wantErr  bool
	}{
		{
			name:     "unset base returns nil (default scheme / back-compat)",
			base:     "",
			count:    2,
			mimeType: "image/png",
			want:     nil,
		},
		{
			name:     "blank base returns nil",
			base:     "   ",
			count:    1,
			mimeType: "image/png",
			want:     nil,
		},
		{
			name:     "single image no suffix",
			base:     "foo.png",
			count:    1,
			mimeType: "image/png",
			want:     []string{"foo.png"},
		},
		{
			name:     "multiple images suffixed",
			base:     "foo.png",
			count:    3,
			mimeType: "image/png",
			want:     []string{"foo_1.png", "foo_2.png", "foo_3.png"},
		},
		{
			name:     "extension forced to real MIME (single)",
			base:     "foo.jpeg",
			count:    1,
			mimeType: "image/png",
			want:     []string{"foo.png"},
		},
		{
			name:     "extension forced to real MIME (multiple)",
			base:     "foo.jpeg",
			count:    2,
			mimeType: "image/png",
			want:     []string{"foo_1.png", "foo_2.png"},
		},
		{
			name:     "missing extension gets forced",
			base:     "foo",
			count:    1,
			mimeType: "image/jpeg",
			want:     []string{"foo.jpg"},
		},
		{
			name:     "traversal base sanitized",
			base:     "../../hero.png",
			count:    1,
			mimeType: "image/png",
			want:     []string{"hero.png"},
		},
	}
	for _, tc := range tests {
		t.Run(tc.name, func(t *testing.T) {
			got, err := buildImageFilenames(tc.base, tc.count, tc.mimeType)
			if tc.wantErr {
				if err == nil {
					t.Fatalf("buildImageFilenames(%q, %d, %q) = %v, want error", tc.base, tc.count, tc.mimeType, got)
				}
				return
			}
			if err != nil {
				t.Fatalf("buildImageFilenames(%q, %d, %q) unexpected error: %v", tc.base, tc.count, tc.mimeType, err)
			}
			if !reflect.DeepEqual(got, tc.want) {
				t.Errorf("buildImageFilenames(%q, %d, %q) = %v, want %v", tc.base, tc.count, tc.mimeType, got, tc.want)
			}
		})
	}
}

// TestDefaultImageFilename locks the legacy default naming scheme byte-for-byte,
// so the unset-output_filename path is guaranteed to be a zero regression.
func TestDefaultImageFilename(t *testing.T) {
	tests := []struct {
		gentime   string
		partIndex int
		mimeType  string
		want      string
	}{
		{"20260811120000", 0, "image/png", "gemini_20260811120000_0.png"},
		{"20260811120000", 1, "image/jpeg", "gemini_20260811120000_1.jpg"},
		{"20260811120000", 2, "", "gemini_20260811120000_2.png"},
	}
	for _, tc := range tests {
		t.Run(tc.want, func(t *testing.T) {
			if got := defaultImageFilename(tc.gentime, tc.partIndex, tc.mimeType); got != tc.want {
				t.Errorf("defaultImageFilename(%q, %d, %q) = %q, want %q", tc.gentime, tc.partIndex, tc.mimeType, got, tc.want)
			}
		})
	}
}

// imageResponse builds a fake genai response with the given text/image parts so
// the handler-level wiring can be exercised without a live genai client.
func imageResponse(parts ...*genai.Part) *genai.GenerateContentResponse {
	return &genai.GenerateContentResponse{
		Candidates: []*genai.Candidate{{Content: &genai.Content{Parts: parts}}},
	}
}

func textPart(s string) *genai.Part { return &genai.Part{Text: s} }

func imagePart(mime string, data []byte) *genai.Part {
	return &genai.Part{InlineData: &genai.Blob{MIMEType: mime, Data: data}}
}

func imageContents(res *mcp.CallToolResult) []mcp.ImageContent {
	var images []mcp.ImageContent
	for _, c := range res.Content {
		if img, ok := c.(mcp.ImageContent); ok {
			images = append(images, img)
		}
	}
	return images
}

// TestProcessImageResponseWiring exercises the actual handler response path
// (two-pass count/assign, imgIdx, MediaArtifact.FileName -> seam, text
// interleaving) with an injected persistence seam — the Phase-1 review nit 4.1.
// Downstream Path-A servers inherit this wiring-test pattern.
func TestProcessImageResponseWiring(t *testing.T) {
	// Swap in a fake seam that records the FileName it was asked to persist.
	orig := persistMediaOutputs
	t.Cleanup(func() { persistMediaOutputs = orig })

	t.Run("output_filename sets deterministic suffixed names via seam", func(t *testing.T) {
		var gotNames []string
		persistMediaOutputs = func(_ context.Context, art common.MediaArtifact, _, _ string, _ time.Duration) (common.PersistedMedia, error) {
			gotNames = append(gotNames, art.FileName)
			return common.PersistedMedia{LocalPath: "/out/" + art.FileName}, nil
		}

		resp := imageResponse(
			textPart("here you go"),
			imagePart("image/png", []byte("a")),
			imagePart("image/png", []byte("b")),
		)
		res, err := processImageResponse(context.Background(), resp, map[string]any{"output_filename": "hero.jpeg"}, "/out", "")
		if err != nil {
			t.Fatalf("processImageResponse error: %v", err)
		}
		// Extension forced to real MIME (png), 1-based suffix because n>1.
		want := []string{"hero_1.png", "hero_2.png"}
		if !reflect.DeepEqual(gotNames, want) {
			t.Errorf("persisted FileNames = %v, want %v", gotNames, want)
		}
		text := res.Content[0].(mcp.TextContent).Text
		if !strings.Contains(text, "here you go") {
			t.Errorf("summary missing model text; got %q", text)
		}
		if !strings.Contains(text, "Generated and saved 2 image(s)") {
			t.Errorf("summary missing saved-count line; got %q", text)
		}
	})

	t.Run("single image no suffix", func(t *testing.T) {
		var gotNames []string
		persistMediaOutputs = func(_ context.Context, art common.MediaArtifact, _, _ string, _ time.Duration) (common.PersistedMedia, error) {
			gotNames = append(gotNames, art.FileName)
			return common.PersistedMedia{LocalPath: "/out/" + art.FileName}, nil
		}
		resp := imageResponse(imagePart("image/png", []byte("a")))
		if _, err := processImageResponse(context.Background(), resp, map[string]any{"output_filename": "hero"}, "/out", ""); err != nil {
			t.Fatalf("processImageResponse error: %v", err)
		}
		if want := []string{"hero.png"}; !reflect.DeepEqual(gotNames, want) {
			t.Errorf("persisted FileNames = %v, want %v", gotNames, want)
		}
	})

	t.Run("unset output_filename falls back to legacy default scheme", func(t *testing.T) {
		var gotNames []string
		persistMediaOutputs = func(_ context.Context, art common.MediaArtifact, _, _ string, _ time.Duration) (common.PersistedMedia, error) {
			gotNames = append(gotNames, art.FileName)
			return common.PersistedMedia{LocalPath: "/out/" + art.FileName}, nil
		}
		resp := imageResponse(imagePart("image/jpeg", []byte("a")))
		if _, err := processImageResponse(context.Background(), resp, map[string]any{}, "/out", ""); err != nil {
			t.Fatalf("processImageResponse error: %v", err)
		}
		if len(gotNames) != 1 || !strings.HasPrefix(gotNames[0], "gemini_") || !strings.HasSuffix(gotNames[0], ".jpg") {
			t.Errorf("expected legacy gemini_*.jpg default name, got %v", gotNames)
		}
	})

	t.Run("skips thought text and draft inline images in both passes", func(t *testing.T) {
		var got []common.MediaArtifact
		persistMediaOutputs = func(_ context.Context, art common.MediaArtifact, _, _ string, _ time.Duration) (common.PersistedMedia, error) {
			got = append(got, art)
			return common.PersistedMedia{LocalPath: "/out/" + art.FileName}, nil
		}
		resp := imageResponse(
			&genai.Part{Thought: true, Text: "internal planning"},
			&genai.Part{Thought: true, InlineData: &genai.Blob{MIMEType: "image/jpeg", Data: []byte("draft-1k")}},
			textPart("final caption"),
			imagePart("image/png", []byte("final-4k")),
		)
		res, err := processImageResponse(context.Background(), resp, map[string]any{"output_filename": "hero"}, "/out", "")
		if err != nil {
			t.Fatalf("processImageResponse error: %v", err)
		}
		if len(got) != 1 {
			t.Fatalf("persisted %d artifacts, want 1 (%+v)", len(got), got)
		}
		if got[0].FileName != "hero.png" || string(got[0].Data) != "final-4k" {
			t.Errorf("persisted = {FileName:%q Data:%q}, want hero.png / final-4k", got[0].FileName, got[0].Data)
		}
		text := res.Content[0].(mcp.TextContent).Text
		if strings.Contains(text, "internal planning") {
			t.Errorf("summary leaked thought text: %q", text)
		}
		if !strings.Contains(text, "final caption") || !strings.Contains(text, "Generated and saved 1 image(s)") {
			t.Errorf("unexpected summary text: %q", text)
		}
	})

	t.Run("thought-only draft image persists nothing", func(t *testing.T) {
		called := false
		persistMediaOutputs = func(_ context.Context, _ common.MediaArtifact, _, _ string, _ time.Duration) (common.PersistedMedia, error) {
			called = true
			return common.PersistedMedia{}, nil
		}
		resp := imageResponse(
			&genai.Part{Thought: true, Text: "abandoned draft", InlineData: &genai.Blob{MIMEType: "image/png", Data: []byte("draft-1k")}},
		)
		if _, err := processImageResponse(context.Background(), resp, map[string]any{"output_filename": "hero"}, "/out", ""); err != nil {
			t.Fatalf("processImageResponse error: %v", err)
		}
		if called {
			t.Error("expected thought-only response not to persist any artifact")
		}
	})
}

// TestSignedURLExpiryWiring guards the nanobanana-specific env var name that is
// read through the shared common.SignedURLExpiryFromEnv helper. The exhaustive
// clamp/default/disable behavior is covered by common's own tests; this only
// asserts the wiring (correct env var, values honored) after the extraction.
func TestSignedURLExpiryWiring(t *testing.T) {
	const envVar = "NANOBANANA_SIGNED_URL_EXPIRY_HOURS"

	t.Run("default when unset", func(t *testing.T) {
		t.Setenv(envVar, "")
		if got := common.SignedURLExpiryFromEnv(envVar); got != 24*time.Hour {
			t.Errorf("got %v, want 24h", got)
		}
	})
	t.Run("explicit value honored", func(t *testing.T) {
		t.Setenv(envVar, "6")
		if got := common.SignedURLExpiryFromEnv(envVar); got != 6*time.Hour {
			t.Errorf("got %v, want 6h", got)
		}
	})
	t.Run("zero disables", func(t *testing.T) {
		t.Setenv(envVar, "0")
		if got := common.SignedURLExpiryFromEnv(envVar); got != 0 {
			t.Errorf("got %v, want 0", got)
		}
	})
}

func TestProcessInteractionImageResponseSVGLayeringAndID(t *testing.T) {
	orig := persistMediaOutputs
	t.Cleanup(func() { persistMediaOutputs = orig })

	var gotNames []string
	persistMediaOutputs = func(_ context.Context, art common.MediaArtifact, _, _ string, _ time.Duration) (common.PersistedMedia, error) {
		gotNames = append(gotNames, art.FileName)
		return common.PersistedMedia{LocalPath: "/out/" + art.FileName}, nil
	}

	res := &common.GeminiImageInteractionResult{
		InteractionID: "v1_test_chain_id",
		Text:          "Layered poster ready.",
		Artifacts: []common.GeminiImageArtifact{
			{Data: []byte("<svg></svg>"), MimeType: "image/svg+xml"},
			{Data: []byte("PNG"), MimeType: "image/png"},
		},
	}

	toolRes, err := processInteractionImageResponse(context.Background(), res, map[string]any{"output_filename": "poster.png"}, "/out", "")
	if err != nil {
		t.Fatalf("processInteractionImageResponse error: %v", err)
	}
	wantNames := []string{"poster.svg", "poster.png"}
	if !reflect.DeepEqual(gotNames, wantNames) {
		t.Errorf("persisted FileNames = %v, want %v", gotNames, wantNames)
	}
	text := toolRes.Content[0].(mcp.TextContent).Text
	if !strings.Contains(text, "Interaction ID: v1_test_chain_id") {
		t.Errorf("summary missing Interaction ID; got %q", text)
	}
}

// TestGenerateContentInlineImage calls the tool handler against a fake Vertex
// endpoint, so the GENMEDIA_BUCKET fallback the handler resolves is covered
// along with the response.
func TestGenerateContentInlineImage(t *testing.T) {
	vertex := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, _ *http.Request) {
		w.Header().Set("Content-Type", "application/json")
		_, _ = fmt.Fprintf(w, `{"candidates":[{"content":{"parts":[`+
			`{"thought":true,"inlineData":{"mimeType":"image/jpeg","data":%q}},`+
			`{"inlineData":{"data":%q}}]}}]}`,
			base64.StdEncoding.EncodeToString([]byte("draft")),
			base64.StdEncoding.EncodeToString([]byte("final")))
	}))
	defer vertex.Close()
	client, err := genai.NewClient(t.Context(), &genai.ClientConfig{
		Backend: genai.BackendVertexAI, Project: "test", Location: "global",
		HTTPClient: vertex.Client(), HTTPOptions: genai.HTTPOptions{BaseURL: vertex.URL},
	})
	if err != nil {
		t.Fatal(err)
	}
	req := mcp.CallToolRequest{Params: mcp.CallToolParams{Arguments: map[string]any{"prompt": "a cat"}}}

	original := appConfig
	t.Cleanup(func() { appConfig = original })

	t.Run("returns only the final image inline, as image/png when the MIME type is missing, without a destination", func(t *testing.T) {
		appConfig = &common.Config{}
		res, err := nanobananaGenerateContentHandler(client, t.Context(), req)
		if err != nil || res == nil || res.IsError {
			t.Fatalf("generate content: result=%v err=%v", res, err)
		}
		images := imageContents(res)
		if len(images) != 1 {
			t.Fatalf("got %d image content item(s), want 1", len(images))
		}
		if want := base64.StdEncoding.EncodeToString([]byte("final")); images[0].Data != want || images[0].MIMEType != "image/png" {
			t.Errorf("inline image = (%q, %q), want (%q, image/png)", images[0].Data, images[0].MIMEType, want)
		}
	})

	t.Run("saves to GENMEDIA_BUCKET instead of returning the image inline", func(t *testing.T) {
		appConfig = &common.Config{GenmediaBucket: "bkt"}
		orig := persistMediaOutputs
		t.Cleanup(func() { persistMediaOutputs = orig })
		persistMediaOutputs = func(_ context.Context, art common.MediaArtifact, _, gcsBucketURI string, _ time.Duration) (common.PersistedMedia, error) {
			return common.PersistedMedia{GCSURI: "gs://" + gcsBucketURI + art.FileName}, nil
		}

		res, err := nanobananaGenerateContentHandler(client, t.Context(), req)
		if err != nil || res == nil || res.IsError {
			t.Fatalf("generate content: result=%v err=%v", res, err)
		}
		if images := imageContents(res); len(images) != 0 {
			t.Errorf("got %d image content item(s), want 0", len(images))
		}
		var links []mcp.ResourceLink
		for _, c := range res.Content {
			if rl, ok := c.(mcp.ResourceLink); ok {
				links = append(links, rl)
			}
		}
		if len(links) != 1 || !strings.HasPrefix(links[0].URI, "gs://bkt/nanobanana_outputs/") {
			t.Errorf("resource_links = %+v, want one under gs://bkt/nanobanana_outputs/", links)
		}
	})
}

func TestInteractionsInlineImage(t *testing.T) {
	orig := persistMediaOutputs
	t.Cleanup(func() { persistMediaOutputs = orig })
	persistMediaOutputs = func(_ context.Context, art common.MediaArtifact, outputDir, gcsBucketURI string, _ time.Duration) (common.PersistedMedia, error) {
		var p common.PersistedMedia
		if outputDir != "" {
			p.LocalPath = outputDir + "/" + art.FileName
		}
		if gcsBucketURI != "" {
			p.GCSURI = strings.TrimSuffix(gcsBucketURI, "/") + "/" + art.FileName
		}
		return p, nil
	}

	t.Run("returns every artifact inline without a destination", func(t *testing.T) {
		in := &common.GeminiImageInteractionResult{
			InteractionID: "v1_inline_test",
			Artifacts: []common.GeminiImageArtifact{
				{Data: []byte("png"), MimeType: "image/png"},
				{Data: []byte("jpeg"), MimeType: "image/jpeg"},
			},
		}
		res, err := processInteractionImageResponse(context.Background(), in, map[string]any{}, "", "")
		if err != nil {
			t.Fatalf("processInteractionImageResponse error: %v", err)
		}
		images := imageContents(res)
		if len(images) != len(in.Artifacts) {
			t.Fatalf("got %d image content item(s), want %d", len(images), len(in.Artifacts))
		}
		for i, a := range in.Artifacts {
			if want := base64.StdEncoding.EncodeToString(a.Data); images[i].Data != want || images[i].MIMEType != a.MimeType {
				t.Errorf("image %d = (%q, %q), want (%q, %q)", i, images[i].Data, images[i].MIMEType, want, a.MimeType)
			}
		}
		if text := res.Content[0].(mcp.TextContent).Text; !strings.Contains(text, "Interaction ID: v1_inline_test") {
			t.Errorf("summary missing Interaction ID; got %q", text)
		}
	})

	for _, tc := range []struct {
		name                    string
		outputDir, gcsBucketURI string
	}{
		{"omits inline images when output_directory is set", "/out", ""},
		{"omits inline images when a GCS bucket is set", "", "gs://bkt/pfx"},
	} {
		t.Run(tc.name, func(t *testing.T) {
			in := &common.GeminiImageInteractionResult{
				Artifacts: []common.GeminiImageArtifact{{Data: []byte("png"), MimeType: "image/png"}},
			}
			res, err := processInteractionImageResponse(context.Background(), in, map[string]any{}, tc.outputDir, tc.gcsBucketURI)
			if err != nil {
				t.Fatalf("processInteractionImageResponse error: %v", err)
			}
			if images := imageContents(res); len(images) != 0 {
				t.Errorf("got %d image content item(s), want 0", len(images))
			}
		})
	}

	t.Run("omits inline images when the GCS upload fails", func(t *testing.T) {
		persistMediaOutputs = func(_ context.Context, _ common.MediaArtifact, _, _ string, _ time.Duration) (common.PersistedMedia, error) {
			return common.PersistedMedia{GCSError: errors.New("permission denied")}, nil
		}
		in := &common.GeminiImageInteractionResult{
			Artifacts: []common.GeminiImageArtifact{{Data: []byte("png"), MimeType: "image/png"}},
		}
		res, err := processInteractionImageResponse(context.Background(), in, map[string]any{}, "", "gs://bkt/pfx")
		if err != nil {
			t.Fatalf("processInteractionImageResponse error: %v", err)
		}
		if images := imageContents(res); len(images) != 0 {
			t.Errorf("got %d image content item(s), want 0", len(images))
		}
		if text := res.Content[0].(mcp.TextContent).Text; !strings.Contains(text, "failed to upload generated image to GCS") {
			t.Errorf("text missing GCS upload warning; got %q", text)
		}
	})

	t.Run("omits image/svg+xml inline with note while keeping companion PNG preview", func(t *testing.T) {
		persistMediaOutputs = func(_ context.Context, _ common.MediaArtifact, _, _ string, _ time.Duration) (common.PersistedMedia, error) {
			return common.PersistedMedia{}, nil
		}
		svgBytes := []byte("<svg xmlns=\"http://www.w3.org/2000/svg\"></svg>")
		pngBytes := []byte("preview-png")
		in := &common.GeminiImageInteractionResult{
			InteractionID: "v1_svg_inline",
			Artifacts: []common.GeminiImageArtifact{
				{Data: svgBytes, MimeType: "image/svg+xml"},
				{Data: pngBytes, MimeType: "image/png"},
			},
		}
		res, err := processInteractionImageResponse(context.Background(), in, map[string]any{}, "", "")
		if err != nil {
			t.Fatalf("processInteractionImageResponse error: %v", err)
		}
		images := imageContents(res)
		if len(images) != 1 {
			t.Fatalf("got %d image content item(s), want 1 (PNG preview only)", len(images))
		}
		wantPNG := base64.StdEncoding.EncodeToString(pngBytes)
		if images[0].MIMEType != "image/png" || images[0].Data != wantPNG {
			t.Errorf("inline image = (%q, %q), want (image/png, %q)", images[0].MIMEType, images[0].Data, wantPNG)
		}
		text := res.Content[0].(mcp.TextContent).Text
		for _, want := range []string{
			"included in this MCP response as base64 data",
			"image/svg+xml",
			"output_directory",
			"gcs_bucket_uri",
			"GENMEDIA_BUCKET",
			"Interaction ID: v1_svg_inline",
		} {
			if !strings.Contains(text, want) {
				t.Errorf("summary missing %q; got %q", want, text)
			}
		}
	})

	t.Run("omits image/svg+xml inline without base64 notice when SVG is the only artifact", func(t *testing.T) {
		persistMediaOutputs = func(_ context.Context, _ common.MediaArtifact, _, _ string, _ time.Duration) (common.PersistedMedia, error) {
			return common.PersistedMedia{}, nil
		}
		in := &common.GeminiImageInteractionResult{
			Artifacts: []common.GeminiImageArtifact{
				{Data: []byte("<svg></svg>"), MimeType: "image/svg+xml"},
			},
		}
		res, err := processInteractionImageResponse(context.Background(), in, map[string]any{}, "", "")
		if err != nil {
			t.Fatalf("processInteractionImageResponse error: %v", err)
		}
		if images := imageContents(res); len(images) != 0 {
			t.Errorf("got %d image content item(s), want 0", len(images))
		}
		text := res.Content[0].(mcp.TextContent).Text
		if strings.Contains(text, "included in this MCP response as base64 data") {
			t.Errorf("summary falsely claimed base64 image data was included: %q", text)
		}
		if !strings.Contains(text, "omitted from the inline MCP response") {
			t.Errorf("summary missing omitted SVG note: %q", text)
		}
	})

	t.Run("GenerateContent omits image/svg+xml inline with note", func(t *testing.T) {
		persistMediaOutputs = func(_ context.Context, _ common.MediaArtifact, _, _ string, _ time.Duration) (common.PersistedMedia, error) {
			return common.PersistedMedia{}, nil
		}
		resp := imageResponse(
			imagePart("image/svg+xml", []byte("<svg></svg>")),
			imagePart("image/png", []byte("raster")),
		)
		res, err := processImageResponse(context.Background(), resp, map[string]any{}, "", "")
		if err != nil {
			t.Fatalf("processImageResponse error: %v", err)
		}
		images := imageContents(res)
		if len(images) != 1 || images[0].MIMEType != "image/png" {
			t.Fatalf("inline images = %+v, want single image/png", images)
		}
		text := res.Content[0].(mcp.TextContent).Text
		if !strings.Contains(text, "omitted from the inline MCP response") {
			t.Errorf("summary missing omitted SVG note: %q", text)
		}
	})
}
