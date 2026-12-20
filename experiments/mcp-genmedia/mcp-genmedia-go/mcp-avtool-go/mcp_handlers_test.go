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

package main

import (
	"context"
	"errors"
	"path/filepath"
	"strings"
	"testing"

	"github.com/GoogleCloudPlatform/genmedia-creative-studio/experiments/mcp-genmedia/mcp-genmedia-go/mcp-common"
	"github.com/mark3labs/mcp-go/mcp"
)

func TestFfmpegGetMediaInfoHandler(t *testing.T) {
	// Create a dummy request
	args := map[string]interface{}{
		"input_media_uri": "test.mp3",
	}
	req := mcp.CallToolRequest{
		Params: mcp.CallToolParams{
			Arguments: args,
		},
	}

	// Create a dummy config
	cfg := &common.Config{}

	// Call the handler
	_, err := ffmpegGetMediaInfoHandler(context.Background(), req, cfg)
	if err != nil {
		t.Errorf("expected no error, but got: %v", err)
	}
}

func TestShouldRetrySingleInputCopy(t *testing.T) {
	tests := []struct {
		name       string
		inputCount int
		err        error
		want       bool
	}{
		{
			name:       "single input missing codec tag retries",
			inputCount: 1,
			err:        errors.New("ffmpeg failed: could not find tag for codec pcm_s16le"),
			want:       true,
		},
		{
			name:       "single input stream copy unsupported retries",
			inputCount: 1,
			err:        errors.New("ffmpeg failed: output format does not support stream copying"),
			want:       true,
		},
		{
			name:       "multi input stream copy error must NOT retry and drop tracks",
			inputCount: 2,
			err:        errors.New("ffmpeg failed: output format does not support stream copying"),
			want:       false,
		},
		{
			name:       "multi input missing codec tag must NOT retry",
			inputCount: 3,
			err:        errors.New("ffmpeg failed: could not find tag for codec"),
			want:       false,
		},
		{
			name:       "single input unrelated error does not retry",
			inputCount: 1,
			err:        errors.New("permission denied"),
			want:       false,
		},
		{
			name:       "nil error does not retry",
			inputCount: 1,
			err:        nil,
			want:       false,
		},
	}

	for _, tc := range tests {
		t.Run(tc.name, func(t *testing.T) {
			if got := shouldRetrySingleInputCopy(tc.inputCount, tc.err); got != tc.want {
				t.Errorf("shouldRetrySingleInputCopy(%d, %v) = %v, want %v", tc.inputCount, tc.err, got, tc.want)
			}
		})
	}
}

func TestFormatFFmpegConcatFileList(t *testing.T) {
	dir := t.TempDir()
	quoted := filepath.Join(dir, "it's a clip.wav")
	plain := filepath.Join(dir, "clip2.wav")

	got, err := formatFFmpegConcatFileList([]string{quoted, plain})
	if err != nil {
		t.Fatalf("formatFFmpegConcatFileList unexpected error: %v", err)
	}
	wantEscaped := strings.ReplaceAll(quoted, "'", `'\''`)
	want := "file '" + wantEscaped + "'\nfile '" + plain + "'\n"
	if got != want {
		t.Errorf("formatFFmpegConcatFileList =\n%s\nwant:\n%s", got, want)
	}

	for _, bad := range []string{
		filepath.Join(dir, "bad\nfile '/etc/passwd'"),
		filepath.Join(dir, "bad\rclip.wav"),
		filepath.Join(dir, "bad\x00clip.wav"),
	} {
		if _, err := formatFFmpegConcatFileList([]string{bad}); err == nil {
			t.Errorf("expected control-character rejection for %q, got nil", bad)
		}
	}
}
