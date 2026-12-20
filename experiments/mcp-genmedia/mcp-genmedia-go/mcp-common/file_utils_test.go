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
	"fmt"
	"os"
	"path/filepath"
	"strings"
	"testing"
)

func TestFormatBytes(t *testing.T) {
	testCases := []struct {
		bytes    int64
		expected string
	}{
		{1023, "1023 B"},
		{1024, "1.0 KB"},
		{1536, "1.5 KB"},
		{1048576, "1.0 MB"},
		{1073741824, "1.0 GB"},
	}

	for _, tc := range testCases {
		t.Run(fmt.Sprintf("%d bytes", tc.bytes), func(t *testing.T) {
			actual := FormatBytes(tc.bytes)
			if actual != tc.expected {
				t.Errorf("expected '%s', but got '%s'", tc.expected, actual)
			}
		})
	}
}

func TestGetTail(t *testing.T) {
	testCases := []struct {
		s        string
		n        int
		expected string
	}{
		{"a\nb\nc", 2, "b\nc"},
		{"a\nb\nc", 3, "a\nb\nc"},
		{"a\nb\nc", 4, "a\nb\nc"},
		{"a", 1, "a"},
		{"", 1, ""},
	}

	for _, tc := range testCases {
		t.Run(fmt.Sprintf("n=%d", tc.n), func(t *testing.T) {
			actual := GetTail(tc.s, tc.n)
			if actual != tc.expected {
				t.Errorf("expected '%s', but got '%s'", tc.expected, actual)
			}
		})
	}
}

func TestNormalizeImageMIMEType(t *testing.T) {
	testCases := []struct {
		mimeType string
		expected string
	}{
		{"", "image/png"},
		{" IMAGE/WEBP ", "image/webp"},
		{"image/jpeg", "image/jpeg"},
	}

	for _, tc := range testCases {
		t.Run(tc.mimeType, func(t *testing.T) {
			actual := NormalizeImageMIMEType(tc.mimeType)
			if actual != tc.expected {
				t.Errorf("expected '%s', but got '%s'", tc.expected, actual)
			}
		})
	}
}

func TestImageExtensionForMIMEType(t *testing.T) {
	testCases := []struct {
		mimeType string
		expected string
	}{
		{"", ".png"},
		{"image/png", ".png"},
		{"image/jpeg", ".jpg"},
		{"image/webp", ".webp"},
		{"image/gif", ".gif"},
		{"application/octet-stream", ".png"},
	}

	for _, tc := range testCases {
		t.Run(tc.mimeType, func(t *testing.T) {
			actual := ImageExtensionForMIMEType(tc.mimeType)
			if actual != tc.expected {
				t.Errorf("expected '%s', but got '%s'", tc.expected, actual)
			}
		})
	}
}

func TestShortID(t *testing.T) {
	seen := make(map[string]struct{}, 100)
	for range 100 {
		id := ShortID()
		if len(id) != 10 {
			t.Fatalf("ShortID() length = %d, want 10 (%q)", len(id), id)
		}
		for _, r := range id {
			if (r < 'a' || r > 'z') && (r < '2' || r > '7') {
				t.Fatalf("ShortID() = %q contains unexpected rune %q", id, r)
			}
		}
		if _, dup := seen[id]; dup {
			t.Fatalf("ShortID() produced duplicate %q within 100 calls", id)
		}
		seen[id] = struct{}{}
	}
}

func TestSafeGCSDownloadFilename(t *testing.T) {
	tests := []struct {
		name      string
		uri       string
		purpose   string
		wantExt   string
		forbidSub []string
	}{
		{
			name:    "preserves lowercase alphanumeric extension",
			uri:     "gs://bucket/path/clip.MP4",
			purpose: "concat_input_0",
			wantExt: ".mp4",
		},
		{
			name:      "strips quotes newlines and traversal from object name",
			uri:       "gs://bucket/bad'file\nfile '/etc/passwd.wav",
			purpose:   "concat_input_1",
			wantExt:   ".wav",
			forbidSub: []string{"'", "\n", "passwd"},
		},
		{
			name:      "drops unsafe extension containing quotes",
			uri:       "gs://bucket/clip.wav'injected",
			purpose:   "input_audio",
			wantExt:   "",
			forbidSub: []string{"'", "injected"},
		},
		{
			name:      "sanitizes leading dash in purpose",
			uri:       "gs://bucket/-flag.mp3",
			purpose:   "-purpose",
			wantExt:   ".mp3",
			forbidSub: []string{"-flag"},
		},
	}

	for _, tc := range tests {
		t.Run(tc.name, func(t *testing.T) {
			got := safeGCSDownloadFilename(tc.uri, tc.purpose)
			if strings.HasPrefix(got, "-") {
				t.Fatalf("filename %q must not start with '-'", got)
			}
			if !strings.HasSuffix(got, tc.wantExt) {
				t.Errorf("filename %q does not end with %q", got, tc.wantExt)
			}
			for _, bad := range tc.forbidSub {
				if strings.Contains(got, bad) {
					t.Errorf("filename %q contains forbidden substring %q", got, bad)
				}
			}
		})
	}
}

func TestPrepareInputFileLocalValidation(t *testing.T) {
	ctx := context.Background()
	dir := t.TempDir()
	validFile := filepath.Join(dir, "sample.wav")
	if err := os.WriteFile(validFile, []byte("data"), 0o600); err != nil {
		t.Fatalf("WriteFile: %v", err)
	}

	got, cleanup, err := PrepareInputFile(ctx, validFile, "test", "")
	if err != nil {
		t.Fatalf("PrepareInputFile(validFile) unexpected error: %v", err)
	}
	cleanup()
	if got != validFile {
		t.Errorf("got %q, want %q", got, validFile)
	}

	rejectCases := []struct {
		name string
		path string
	}{
		{"empty path", "   "},
		{"leading dash", "-version"},
		{"newline injection", validFile + "\nfile '/etc/passwd'"},
		{"nul byte", validFile + "\x00"},
		{"directory instead of regular file", dir},
		{"nonexistent file", filepath.Join(dir, "missing.wav")},
	}
	for _, tc := range rejectCases {
		t.Run(tc.name, func(t *testing.T) {
			_, _, err := PrepareInputFile(ctx, tc.path, "test", "")
			if err == nil {
				t.Errorf("PrepareInputFile(%q) expected error, got nil", tc.path)
			}
		})
	}
}

func TestIsInlineMCPImageMIMEType(t *testing.T) {
	testCases := []struct {
		mimeType string
		want     bool
	}{
		{"", true},
		{"image/png", true},
		{"IMAGE/JPEG", true},
		{"image/webp", true},
		{"image/gif", true},
		{"image/heic", true},
		{"image/svg+xml", false},
		{" IMAGE/SVG+XML ", false},
		{"image/svg+xml; charset=utf-8", false},
	}

	for _, tc := range testCases {
		t.Run(tc.mimeType, func(t *testing.T) {
			if got := IsInlineMCPImageMIMEType(tc.mimeType); got != tc.want {
				t.Errorf("IsInlineMCPImageMIMEType(%q) = %v, want %v", tc.mimeType, got, tc.want)
			}
		})
	}
}

func TestFormatOmittedInlineSVGNote(t *testing.T) {
	if got := FormatOmittedInlineSVGNote(nil, true); got != "" {
		t.Errorf("FormatOmittedInlineSVGNote(nil, true) = %q, want empty", got)
	}

	t.Run("single SVG with GENMEDIA_BUCKET hint", func(t *testing.T) {
		got := FormatOmittedInlineSVGNote([]int64{2 * 1024 * 1024}, true)
		for _, want := range []string{"2.0 MB", "image/svg+xml", "output_directory", "gcs_bucket_uri", "GENMEDIA_BUCKET"} {
			if !strings.Contains(got, want) {
				t.Errorf("note missing %q: %q", want, got)
			}
		}
	})

	t.Run("single SVG without GENMEDIA_BUCKET hint", func(t *testing.T) {
		got := FormatOmittedInlineSVGNote([]int64{1536}, false)
		if !strings.Contains(got, "1.5 KB") || !strings.Contains(got, "output_directory or gcs_bucket_uri") {
			t.Errorf("unexpected note: %q", got)
		}
		if strings.Contains(got, "GENMEDIA_BUCKET") {
			t.Errorf("note unexpectedly mentioned GENMEDIA_BUCKET: %q", got)
		}
	})

	t.Run("multiple SVGs sum total size", func(t *testing.T) {
		got := FormatOmittedInlineSVGNote([]int64{1024 * 1024, 2 * 1024 * 1024}, false)
		if !strings.Contains(got, "2 editable SVG artifacts (3.0 MB total)") {
			t.Errorf("unexpected multi-SVG note: %q", got)
		}
	})
}
