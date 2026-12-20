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
	"io"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"strings"
	"testing"
)

// TestProcessOutputAfterFFmpegGCSPrefix checks that a "bucket/prefix" GCS
// destination uploads into the bucket with the prefix on the object name. A local
// server stands in for GCS through STORAGE_EMULATOR_HOST.
func TestProcessOutputAfterFFmpegGCSPrefix(t *testing.T) {
	var requests []string
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		_, _ = io.Copy(io.Discard, r.Body)
		requests = append(requests, r.URL.EscapedPath()+" name="+r.URL.Query().Get("name"))
		w.Header().Set("Content-Type", "application/json")
		_, _ = w.Write([]byte(`{}`))
	}))
	defer srv.Close()
	t.Setenv("STORAGE_EMULATOR_HOST", strings.TrimPrefix(srv.URL, "http://"))

	cases := []struct {
		name, destination, wantObject string
	}{
		{"bare bucket", "my-bucket", "out.mp3"},
		{"bucket with prefix", "my-bucket/renders", "renders/out.mp3"},
		{"gs URI with nested prefix", "gs://my-bucket/renders/audio/", "renders/audio/out.mp3"},
	}
	for _, tc := range cases {
		t.Run(tc.name, func(t *testing.T) {
			requests = nil
			src := filepath.Join(t.TempDir(), "out.mp3")
			if err := os.WriteFile(src, []byte("data"), 0o644); err != nil {
				t.Fatal(err)
			}

			_, gcsPath, err := ProcessOutputAfterFFmpeg(context.Background(), src, "out.mp3", "", tc.destination, "my-project")
			if err != nil {
				t.Fatalf("ProcessOutputAfterFFmpeg: %v", err)
			}

			want := []string{"/upload/storage/v1/b/my-bucket/o name=" + tc.wantObject}
			if strings.Join(requests, ",") != strings.Join(want, ",") {
				t.Errorf("upload requests = %q, want %q", requests, want)
			}
			if wantPath := "gs://my-bucket/" + tc.wantObject; gcsPath != wantPath {
				t.Errorf("GCS path = %q, want %q", gcsPath, wantPath)
			}
		})
	}
}
