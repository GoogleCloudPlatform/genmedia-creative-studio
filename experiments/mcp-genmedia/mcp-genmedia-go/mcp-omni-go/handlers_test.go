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
	"bytes"
	"context"
	"errors"
	"os"
	"path/filepath"
	"strings"
	"testing"

	"github.com/mark3labs/mcp-go/mcp"

	common "github.com/GoogleCloudPlatform/genmedia-creative-studio/experiments/mcp-genmedia/mcp-genmedia-go/mcp-common"
)

func newOmniCallRequest(args map[string]any) mcp.CallToolRequest {
	return mcp.CallToolRequest{
		Params: mcp.CallToolParams{
			Name:      "omni_video_generation",
			Arguments: args,
		},
	}
}

func firstTextContent(t *testing.T, res *mcp.CallToolResult) string {
	t.Helper()
	if res == nil {
		t.Fatal("expected non-nil CallToolResult")
	}
	if len(res.Content) == 0 {
		t.Fatal("expected at least one content item in CallToolResult")
	}
	tc, ok := res.Content[0].(mcp.TextContent)
	if !ok {
		t.Fatalf("expected mcp.TextContent, got %T", res.Content[0])
	}
	return tc.Text
}

func stubOmniDeps(t *testing.T, cfg *common.Config) {
	t.Helper()
	origCfg := appConfig
	origGen := generateOmniVideoFn
	origRender := renderOmniResultFn
	appConfig = cfg
	t.Cleanup(func() {
		appConfig = origCfg
		generateOmniVideoFn = origGen
		renderOmniResultFn = origRender
	})
}

func TestOmniVideoGenerationHandler_InvalidArgs(t *testing.T) {
	tests := []struct {
		name        string
		args        map[string]any
		wantErrPart string
	}{
		{
			name:        "missing prompt",
			args:        map[string]any{},
			wantErrPart: "prompt must be a non-empty string",
		},
		{
			name: "unsupported model",
			args: map[string]any{
				"prompt": "a sunrise over alpine peaks",
				"model":  "nonexistent-omni-model",
			},
			wantErrPart: "unsupported model",
		},
		{
			name: "invalid duration below minimum",
			args: map[string]any{
				"prompt":           "a sunrise over alpine peaks",
				"duration_seconds": float64(1),
			},
			wantErrPart: "duration_seconds",
		},
		{
			name: "unsupported task",
			args: map[string]any{
				"prompt": "a sunrise over alpine peaks",
				"task":   "not_a_real_task",
			},
			wantErrPart: "unsupported task",
		},
	}

	for _, tc := range tests {
		t.Run(tc.name, func(t *testing.T) {
			stubOmniDeps(t, &common.Config{ProjectID: "test-project", Location: "global"})

			generateCalled := false
			generateOmniVideoFn = func(context.Context, *common.Config, common.OmniParams) (*common.OmniResult, error) {
				generateCalled = true
				return nil, errors.New("unexpected call")
			}

			res, err := omniVideoGenerationHandler(context.Background(), newOmniCallRequest(tc.args))
			if err != nil {
				t.Fatalf("expected nil Go error (tool errors belong in CallToolResult), got %v", err)
			}
			if !res.IsError {
				t.Fatalf("expected IsError=true, got false (content: %+v)", res.Content)
			}
			if generateCalled {
				t.Fatal("generateOmniVideoFn must not be called when argument validation fails")
			}
			if got := firstTextContent(t, res); !strings.Contains(got, tc.wantErrPart) {
				t.Errorf("error text = %q, want substring %q", got, tc.wantErrPart)
			}
		})
	}
}

func TestOmniVideoGenerationHandler_SuccessAndBucketFallback(t *testing.T) {
	cfg := &common.Config{
		ProjectID:      "test-project",
		Location:       "global",
		GenmediaBucket: "test-genmedia-bucket",
	}
	stubOmniDeps(t, cfg)

	fakeResult := &common.OmniResult{
		Videos:         [][]byte{[]byte("fake-mp4-bytes")},
		VideoMimeTypes: []string{"video/mp4"},
		Text:           "Generated clip.",
		Status:         "completed",
	}

	var gotCfg *common.Config
	var gotParams common.OmniParams
	generateOmniVideoFn = func(_ context.Context, c *common.Config, p common.OmniParams) (*common.OmniResult, error) {
		gotCfg = c
		gotParams = p
		return fakeResult, nil
	}

	var gotRenderRes *common.OmniResult
	var gotOutDir, gotGCS, gotFilename string
	wantContent := []mcp.Content{mcp.NewTextContent("Rendered Omni output")}
	renderOmniResultFn = func(_ context.Context, r *common.OmniResult, outDir, gcsURI, filename string) ([]mcp.Content, error) {
		gotRenderRes = r
		gotOutDir = outDir
		gotGCS = gcsURI
		gotFilename = filename
		return wantContent, nil
	}

	req := newOmniCallRequest(map[string]any{
		"prompt":           "a red train crossing a snowy viaduct",
		"resolution":       "720p",
		"aspect_ratio":     "16:9",
		"duration_seconds": float64(5),
		"output_directory": "/tmp/omni-out",
		"output_filename":  "viaduct_clip",
	})

	res, err := omniVideoGenerationHandler(context.Background(), req)
	if err != nil {
		t.Fatalf("unexpected Go error: %v", err)
	}
	if res.IsError {
		t.Fatalf("expected IsError=false, got error: %s", firstTextContent(t, res))
	}

	if gotCfg != cfg {
		t.Errorf("generateOmniVideoFn received config %p, want %p", gotCfg, cfg)
	}
	if gotParams.Prompt != "a red train crossing a snowy viaduct" {
		t.Errorf("Params.Prompt = %q", gotParams.Prompt)
	}
	if gotParams.Model != common.DefaultOmniModel {
		t.Errorf("Params.Model = %q, want %q", gotParams.Model, common.DefaultOmniModel)
	}
	if gotParams.Resolution != "720p" || gotParams.AspectRatio != "16:9" || gotParams.DurationSeconds != 5 {
		t.Errorf("unexpected video params: %+v", gotParams)
	}

	if gotRenderRes != fakeResult {
		t.Errorf("renderOmniResultFn received result %p, want %p", gotRenderRes, fakeResult)
	}
	if gotOutDir != "/tmp/omni-out" {
		t.Errorf("outputDir = %q, want %q", gotOutDir, "/tmp/omni-out")
	}
	if gotGCS != "test-genmedia-bucket/omni_outputs/" {
		t.Errorf("gcsBucketURI = %q, want %q", gotGCS, "test-genmedia-bucket/omni_outputs/")
	}
	if gotFilename != "viaduct_clip" {
		t.Errorf("outputFilename = %q, want %q", gotFilename, "viaduct_clip")
	}

	if got := firstTextContent(t, res); got != "Rendered Omni output" {
		t.Errorf("result text = %q, want %q", got, "Rendered Omni output")
	}
}

func TestOmniVideoGenerationHandler_GenerateError(t *testing.T) {
	stubOmniDeps(t, &common.Config{ProjectID: "test-project", Location: "global"})

	generateOmniVideoFn = func(context.Context, *common.Config, common.OmniParams) (*common.OmniResult, error) {
		return nil, errors.New("interactions endpoint unavailable")
	}

	renderCalled := false
	renderOmniResultFn = func(context.Context, *common.OmniResult, string, string, string) ([]mcp.Content, error) {
		renderCalled = true
		return nil, nil
	}

	res, err := omniVideoGenerationHandler(context.Background(), newOmniCallRequest(map[string]any{
		"prompt": "ocean waves at dusk",
	}))
	if err != nil {
		t.Fatalf("unexpected Go error: %v", err)
	}
	if !res.IsError {
		t.Fatal("expected IsError=true on generate failure")
	}
	if renderCalled {
		t.Fatal("renderOmniResultFn must not be called when generation fails")
	}
	got := firstTextContent(t, res)
	if !strings.Contains(got, "error generating Omni video") || !strings.Contains(got, "interactions endpoint unavailable") {
		t.Errorf("error text = %q, want wrapped generate error", got)
	}
}

func TestOmniVideoGenerationHandler_EmptyResultGuard(t *testing.T) {
	stubOmniDeps(t, &common.Config{ProjectID: "test-project", Location: "global"})

	generateOmniVideoFn = func(context.Context, *common.Config, common.OmniParams) (*common.OmniResult, error) {
		return nil, nil
	}

	res, err := omniVideoGenerationHandler(context.Background(), newOmniCallRequest(map[string]any{
		"prompt": "ocean waves at dusk",
	}))
	if err != nil {
		t.Fatalf("unexpected Go error: %v", err)
	}
	if !res.IsError {
		t.Fatal("expected IsError=true on nil OmniResult")
	}
	if got := firstTextContent(t, res); !strings.Contains(got, "empty result") {
		t.Errorf("error text = %q, want empty result error", got)
	}
}

func TestOmniVideoGenerationHandler_RenderError(t *testing.T) {
	stubOmniDeps(t, &common.Config{ProjectID: "test-project", Location: "global"})

	generateOmniVideoFn = func(context.Context, *common.Config, common.OmniParams) (*common.OmniResult, error) {
		return &common.OmniResult{
			Videos:         [][]byte{[]byte("video")},
			VideoMimeTypes: []string{"video/mp4"},
		}, nil
	}
	renderOmniResultFn = func(context.Context, *common.OmniResult, string, string, string) ([]mcp.Content, error) {
		return nil, errors.New("output path escapes MCP_OUTPUT_ROOT")
	}

	res, err := omniVideoGenerationHandler(context.Background(), newOmniCallRequest(map[string]any{
		"prompt": "ocean waves at dusk",
	}))
	if err != nil {
		t.Fatalf("unexpected Go error: %v", err)
	}
	if !res.IsError {
		t.Fatal("expected IsError=true on render failure")
	}
	if got := firstTextContent(t, res); !strings.Contains(got, "output path escapes MCP_OUTPUT_ROOT") {
		t.Errorf("error text = %q, want render error", got)
	}
}

func TestOmniVideoGenerationHandler_PersistsLocalVideo(t *testing.T) {
	stubOmniDeps(t, &common.Config{ProjectID: "test-project", Location: "global"})

	outDir, err := filepath.EvalSymlinks(t.TempDir())
	if err != nil {
		t.Fatalf("EvalSymlinks(TempDir): %v", err)
	}
	t.Setenv("MCP_OUTPUT_ROOT", outDir)

	videoBytes := []byte("ftypisom-mock-video-payload")
	generateOmniVideoFn = func(context.Context, *common.Config, common.OmniParams) (*common.OmniResult, error) {
		return &common.OmniResult{
			Videos:         [][]byte{videoBytes},
			VideoMimeTypes: []string{"video/mp4"},
			Text:           "Clip complete.",
			Status:         "completed",
		}, nil
	}

	res, err := omniVideoGenerationHandler(context.Background(), newOmniCallRequest(map[string]any{
		"prompt":           "a lighthouse beam in fog",
		"output_directory": "clips",
		"output_filename":  "lighthouse.avi",
	}))
	if err != nil {
		t.Fatalf("unexpected Go error: %v", err)
	}
	if res.IsError {
		t.Fatalf("expected IsError=false, got error: %s", firstTextContent(t, res))
	}

	// RenderOmniResult confines relative output_directory under MCP_OUTPUT_ROOT
	// and forces the extension to match the true MIME type (.mp4).
	savedPath := filepath.Join(outDir, "clips", "lighthouse.mp4")
	gotBytes, err := os.ReadFile(savedPath)
	if err != nil {
		t.Fatalf("expected saved video at %s: %v", savedPath, err)
	}
	if !bytes.Equal(gotBytes, videoBytes) {
		t.Errorf("saved video bytes mismatch: got %q, want %q", gotBytes, videoBytes)
	}
	if got := firstTextContent(t, res); !strings.Contains(got, "lighthouse.mp4") {
		t.Errorf("response text %q missing saved filename", got)
	}
}
