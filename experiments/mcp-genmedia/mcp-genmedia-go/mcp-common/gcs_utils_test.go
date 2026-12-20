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
	"io"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"strings"
	"testing"
)

func TestParseGCSPath(t *testing.T) {
	testCases := []struct {
		gcsURI         string
		expectedBucket string
		expectedObject string
		expectError    bool
	}{
		{"gs://bucket/object", "bucket", "object", false},
		{"gs://bucket/object/with/slashes", "bucket", "object/with/slashes", false},
		{"invalid-uri", "", "", true},
		{"gs://", "", "", true},
		{"gs://bucket", "", "", true},
	}

	for _, tc := range testCases {
		t.Run(tc.gcsURI, func(t *testing.T) {
			bucket, object, err := ParseGCSPath(tc.gcsURI)
			if (err != nil) != tc.expectError {
				t.Errorf("expected error: %v, but got: %v", tc.expectError, err)
			}
			if bucket != tc.expectedBucket {
				t.Errorf("expected bucket '%s', but got '%s'", tc.expectedBucket, bucket)
			}
			if object != tc.expectedObject {
				t.Errorf("expected object '%s', but got '%s'", tc.expectedObject, object)
			}
		})
	}
}

func TestParseGCSPrefix(t *testing.T) {
	testCases := []struct {
		gcsURI         string
		expectedBucket string
		expectedPrefix string
		expectError    bool
	}{
		{"gs://bucket", "bucket", "", false},
		{"gs://bucket/outputs", "bucket", "outputs", false},
		{"gs://bucket/outputs/nested/", "bucket", "outputs/nested", false},
		{"bucket/outputs", "bucket", "outputs", false},
		{"", "", "", true},
		{"gs://", "", "", true},
		{"gs:///outputs", "", "", true},
	}

	for _, tc := range testCases {
		t.Run(tc.gcsURI, func(t *testing.T) {
			bucket, prefix, err := ParseGCSPrefix(tc.gcsURI)
			if (err != nil) != tc.expectError {
				t.Errorf("expected error: %v, but got: %v", tc.expectError, err)
			}
			if bucket != tc.expectedBucket {
				t.Errorf("expected bucket '%s', but got '%s'", tc.expectedBucket, bucket)
			}
			if prefix != tc.expectedPrefix {
				t.Errorf("expected prefix '%s', but got '%s'", tc.expectedPrefix, prefix)
			}
		})
	}
}

func TestJoinGCSObjectName(t *testing.T) {
	testCases := []struct {
		prefix   string
		filename string
		expected string
	}{
		{"", "image.png", "image.png"},
		{"outputs", "image.png", "outputs/image.png"},
		{"/outputs/nested/", "image.png", "outputs/nested/image.png"},
	}

	for _, tc := range testCases {
		t.Run(tc.prefix, func(t *testing.T) {
			actual := JoinGCSObjectName(tc.prefix, tc.filename)
			if actual != tc.expected {
				t.Errorf("expected '%s', but got '%s'", tc.expected, actual)
			}
		})
	}
}

func TestDownloadFromGCS(t *testing.T) {
	// This is a basic integration test that requires a running GCS emulator.
	// You can start one with: gcloud beta emulators gcs start --project=test-project
	if os.Getenv("GCS_EMULATOR_HOST") == "" {
		t.Skip("Skipping GCS integration tests, GCS_EMULATOR_HOST not set")
	}

	// Create a temporary file to upload
	tempFile, err := os.CreateTemp("", "gcs_test_*")
	if err != nil {
		t.Fatal(err)
	}
	defer func() { _ = os.Remove(tempFile.Name()) }()

	// Write some content to the file
	content := []byte("hello world")
	if _, err := tempFile.Write(content); err != nil {
		t.Fatal(err)
	}
	_ = tempFile.Close()

	// Upload the file to the emulator
	bucket := "test-bucket"
	object := "test-object"
	gcsURI := fmt.Sprintf("gs://%s/%s", bucket, object)

	ctx := context.Background()
	if err := UploadToGCS(ctx, bucket, object, "text/plain", content); err != nil {
		t.Fatalf("failed to upload to GCS: %v", err)
	}

	// Download the file
	tempDir, err := os.MkdirTemp("", "gcs_test_download_*")
	if err != nil {
		t.Fatal(err)
	}
	defer func() { _ = os.RemoveAll(tempDir) }()

	localPath := filepath.Join(tempDir, "downloaded_file")
	if err := DownloadFromGCS(ctx, gcsURI, localPath); err != nil {
		t.Fatalf("failed to download from GCS: %v", err)
	}

	// Verify the content
	downloadedContent, err := os.ReadFile(localPath)
	if err != nil {
		t.Fatal(err)
	}

	if string(downloadedContent) != string(content) {
		t.Errorf("expected downloaded content to be '%s', but got '%s'", string(content), string(downloadedContent))
	}
}

func TestUploadToGCSPrefixSafety(t *testing.T) {
	var requests []string
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		_, _ = io.Copy(io.Discard, r.Body)
		requests = append(requests, r.URL.EscapedPath()+" name="+r.URL.Query().Get("name"))
		w.Header().Set("Content-Type", "application/json")
		_, _ = w.Write([]byte(`{}`))
	}))
	defer srv.Close()
	t.Setenv("STORAGE_EMULATOR_HOST", strings.TrimPrefix(srv.URL, "http://"))

	validCases := []struct {
		name       string
		bucket     string
		object     string
		wantBucket string
		wantObject string
	}{
		{"bare bucket", "my-bucket", "out.mp3", "my-bucket", "out.mp3"},
		{"bare bucket with prefixed object", "my-bucket", "renders/out.mp3", "my-bucket", "renders/out.mp3"},
		{"bucket with prefix", "my-bucket/renders", "out.mp3", "my-bucket", "renders/out.mp3"},
		{"gs URI with nested prefix", "gs://my-bucket/renders/audio/", "out.mp3", "my-bucket", "renders/audio/out.mp3"},
		{"leading slash on object trimmed", "my-bucket/renders", "/out.mp3", "my-bucket", "renders/out.mp3"},
	}
	for _, tc := range validCases {
		t.Run(tc.name, func(t *testing.T) {
			requests = nil
			if err := UploadToGCS(context.Background(), tc.bucket, tc.object, "", []byte("data")); err != nil {
				t.Fatalf("UploadToGCS(%q, %q) unexpected error: %v", tc.bucket, tc.object, err)
			}
			want := []string{"/upload/storage/v1/b/" + tc.wantBucket + "/o name=" + tc.wantObject}
			if strings.Join(requests, ",") != strings.Join(want, ",") {
				t.Errorf("upload requests = %q, want %q", requests, want)
			}
		})
	}

	invalidCases := []struct {
		name   string
		bucket string
		object string
	}{
		{"empty bucket", "", "out.mp3"},
		{"scheme-only bucket", "gs://", "out.mp3"},
		{"empty object with bare bucket", "my-bucket", ""},
		{"empty object with prefixed bucket", "my-bucket/renders", ""},
		{"slash-only object", "my-bucket/renders", "/"},
	}
	for _, tc := range invalidCases {
		t.Run(tc.name, func(t *testing.T) {
			requests = nil
			if err := UploadToGCS(context.Background(), tc.bucket, tc.object, "", []byte("data")); err == nil {
				t.Fatalf("UploadToGCS(%q, %q) = nil, want error", tc.bucket, tc.object)
			}
			if len(requests) != 0 {
				t.Errorf("unexpected GCS requests on invalid input: %q", requests)
			}
		})
	}
}
