// Copyright 2026 Google LLC
//
// Licensed under the Apache License, Version 2.0 (the "License");
// you may not use this file except in compliance with the License.
// You may obtain a copy of the License at
//
//     https://www.apache.org/licenses/LICENSE-2.0
//
// Unless required by applicable law or agreed to in writing, software
// distributed under the License is distributed on an "AS IS" BASIS,
// WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
// See the License for the specific language governing permissions and
// limitations under the License.

package main

import (
	"encoding/json"
	"io"
	"mime"
	"mime/multipart"
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"

	"github.com/GoogleCloudPlatform/genmedia-creative-studio/experiments/mcp-genmedia/mcp-genmedia-go/mcp-common"
	"github.com/mark3labs/mcp-go/mcp"
)

// TestLyriaHandlerGCSBucketURIWithPrefix checks that a gcs_bucket_uri carrying a
// folder uploads to the bucket alone, with the folder as part of the object name,
// and that the reported gs:// URI points at that same object.
func TestLyriaHandlerGCSBucketURIWithPrefix(t *testing.T) {
	var uploadPath, objectName string
	gcs := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		uploadPath = r.URL.Path
		_, params, err := mime.ParseMediaType(r.Header.Get("Content-Type"))
		if err != nil {
			http.Error(w, err.Error(), http.StatusBadRequest)
			return
		}
		part, err := multipart.NewReader(r.Body, params["boundary"]).NextPart()
		if err != nil {
			http.Error(w, err.Error(), http.StatusBadRequest)
			return
		}
		var meta struct {
			Name string `json:"name"`
		}
		_ = json.NewDecoder(part).Decode(&meta)
		objectName = meta.Name
		_, _ = io.Copy(io.Discard, r.Body)
		w.Header().Set("Content-Type", "application/json")
		_, _ = w.Write([]byte(`{}`))
	}))
	t.Cleanup(gcs.Close)
	t.Setenv("STORAGE_EMULATOR_HOST", gcs.URL)

	ts, _ := newInteractionsTestServer(t, flatAudioResponse("audio/wav", []byte("audio")), "")
	ctx := fakeADCContext(t, ts, &common.Config{ProjectID: testProjectID})

	res, err := lyriaGenerateMusicHandler(ctx, mcp.CallToolRequest{
		Params: mcp.CallToolParams{
			Arguments: map[string]interface{}{
				"prompt":         "a bright melody",
				"model_id":       "lyria-3-clip-preview",
				"file_name":      "track",
				"gcs_bucket_uri": "gs://my-bucket/music/demo/",
			},
		},
	})
	if err != nil {
		t.Fatalf("handler returned error: %v", err)
	}
	if res.IsError {
		t.Fatalf("handler result IsError=true: %+v", res.Content)
	}
	if want := "/upload/storage/v1/b/my-bucket/o"; uploadPath != want {
		t.Errorf("upload path = %q, want %q", uploadPath, want)
	}
	if want := "music/demo/track.mp3"; objectName != want {
		t.Errorf("object name = %q, want %q", objectName, want)
	}
	const wantURI = "gs://my-bucket/music/demo/track.mp3"
	text, ok := res.Content[0].(mcp.TextContent)
	if !ok || !strings.Contains(text.Text, wantURI) {
		t.Errorf("result text = %+v, want it to contain %q", res.Content[0], wantURI)
	}
	if len(res.Content) != 2 {
		t.Fatalf("content parts = %d, want 2", len(res.Content))
	}
	link, ok := res.Content[1].(mcp.ResourceLink)
	if !ok || link.URI != wantURI {
		t.Errorf("resource link = %+v, want URI %q", res.Content[1], wantURI)
	}
}
