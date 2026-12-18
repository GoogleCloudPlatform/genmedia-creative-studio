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
	"os"
	"path/filepath"
	"strings"
	"testing"

	"github.com/GoogleCloudPlatform/genmedia-creative-studio/experiments/mcp-genmedia/mcp-genmedia-go/mcp-common"
	"github.com/mark3labs/mcp-go/mcp"
)

// TestSaveLyriaLocalFileRejectsDirTraversal is the per-server directory-traversal
// regression test for the lyria sink (saveLyriaLocalFile, CWE-22). It pins the
// OUTPUT_DIRECTORY half of the fix — distinct from the existing lyria "traversal"
// case which only exercises the FILENAME half. A caller-supplied local directory
// that is absolute or contains ".." must be rejected with NO write and NO
// out-of-root file, while a confined relative dir still writes under the root.
//
// The write seam (writeFileFn) is a recorder that also performs the real write, so
// a regression (deletion of the ResolveConfinedOutputDir guard) would both record a
// call and leave a file outside the root — either assertion would then fail.
func TestSaveLyriaLocalFileRejectsDirTraversal(t *testing.T) {
	root := t.TempDir()
	t.Setenv("MCP_OUTPUT_ROOT", root)
	resolvedRoot, err := filepath.EvalSymlinks(root)
	if err != nil {
		resolvedRoot = root
	}

	origWrite := writeFileFn
	t.Cleanup(func() { writeFileFn = origWrite })
	var writes []string
	writeFileFn = func(path string, data []byte, perm os.FileMode) error {
		writes = append(writes, path)
		return os.WriteFile(path, data, perm)
	}

	const baseFilename = "track.wav"
	outsideAbs := t.TempDir() // absolute, outside root

	t.Run("absolute directory rejected", func(t *testing.T) {
		writes = nil
		full, saveErr := saveLyriaLocalFile(outsideAbs, baseFilename, []byte("audio"))
		if saveErr == nil {
			t.Fatalf("expected error for absolute local dir, got nil (path=%q)", full)
		}
		if len(writes) != 0 {
			t.Fatalf("traversal triggered a write: %v", writes)
		}
		if _, statErr := os.Stat(filepath.Join(outsideAbs, baseFilename)); statErr == nil {
			t.Fatalf("file written outside root via absolute dir — traversal not blocked")
		}
	})

	t.Run("dot-dot directory rejected", func(t *testing.T) {
		writes = nil
		full, saveErr := saveLyriaLocalFile("../../escape", baseFilename, []byte("audio"))
		if saveErr == nil {
			t.Fatalf("expected error for '..' local dir, got nil (path=%q)", full)
		}
		if len(writes) != 0 {
			t.Fatalf("traversal triggered a write: %v", writes)
		}
		if _, statErr := os.Stat(filepath.Join(root, "..", "escape", baseFilename)); statErr == nil {
			t.Fatalf("file written outside root via '..' dir — traversal not blocked")
		}
	})

	t.Run("confined relative directory succeeds under root", func(t *testing.T) {
		writes = nil
		full, saveErr := saveLyriaLocalFile("sub", baseFilename, []byte("audio"))
		if saveErr != nil {
			t.Fatalf("unexpected error for confined dir: %v", saveErr)
		}
		if !strings.HasPrefix(full, resolvedRoot+string(os.PathSeparator)) {
			t.Fatalf("confined save path %q escaped root %q", full, resolvedRoot)
		}
		if _, statErr := os.Stat(full); statErr != nil {
			t.Fatalf("expected confined file at %q: %v", full, statErr)
		}
	})
}

// TestLyriaHandlerLocalSaveFailureIsError pins that an out-of-root directory is
// rejected before invoking Lyria, and that a post-generation local write failure
// is reported as a tool error (issue #2272) rather than as a success carrying a
// prose failure message.
func TestLyriaHandlerLocalSaveFailureIsError(t *testing.T) {
	t.Run("out-of-root directory rejected before invoking Lyria", func(t *testing.T) {
		ts, captured := newInteractionsTestServer(t, flatAudioResponse("audio/wav", []byte("audio")), "")
		ctx := fakeADCContext(t, ts, &common.Config{ProjectID: testProjectID})
		t.Setenv("MCP_OUTPUT_ROOT", t.TempDir())

		res, err := lyriaGenerateMusicHandler(ctx, mcp.CallToolRequest{
			Params: mcp.CallToolParams{
				Arguments: map[string]interface{}{
					"prompt":           "a bright melody",
					"model_id":         "lyria-3-clip-preview",
					"output_directory": t.TempDir(), // outside MCP_OUTPUT_ROOT
				},
			},
		})
		if err != nil {
			t.Fatalf("handler returned error: %v", err)
		}
		if !res.IsError {
			t.Fatalf("IsError = false for out-of-root output_directory: %+v", res.Content)
		}
		if captured.method != "" {
			t.Fatalf("Lyria backend was invoked (%s %s) despite invalid output_directory", captured.method, captured.path)
		}
		text, ok := res.Content[0].(mcp.TextContent)
		if !ok || !strings.Contains(text.Text, "invalid output_directory") {
			t.Fatalf("content[0] = %+v, want invalid output_directory message", res.Content[0])
		}
	})

	t.Run("post-generation local write failure returns IsError", func(t *testing.T) {
		ts, _ := newInteractionsTestServer(t, flatAudioResponse("audio/wav", []byte("audio")), "")
		ctx := fakeADCContext(t, ts, &common.Config{ProjectID: testProjectID})
		root := t.TempDir()
		t.Setenv("MCP_OUTPUT_ROOT", root)

		// Place a regular file at the target directory path so pre-flight
		// confinement passes but MkdirAll/write fails after generation.
		blockingFile := filepath.Join(root, "not-a-dir")
		if err := os.WriteFile(blockingFile, []byte("x"), 0o644); err != nil {
			t.Fatalf("setup blocking file: %v", err)
		}

		res, err := lyriaGenerateMusicHandler(ctx, mcp.CallToolRequest{
			Params: mcp.CallToolParams{
				Arguments: map[string]interface{}{
					"prompt":           "a bright melody",
					"model_id":         "lyria-3-clip-preview",
					"output_directory": "not-a-dir",
				},
			},
		})
		if err != nil {
			t.Fatalf("handler returned error: %v", err)
		}
		if !res.IsError {
			t.Fatalf("IsError = false after a failed local save: %+v", res.Content)
		}
		text, ok := res.Content[0].(mcp.TextContent)
		if !ok || !strings.Contains(text.Text, "Failed to save audio locally") {
			t.Fatalf("content[0] = %+v, want the local save failure message", res.Content[0])
		}
	})
}
