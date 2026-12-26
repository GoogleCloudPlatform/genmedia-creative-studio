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
	"strings"
	"testing"

	common "github.com/GoogleCloudPlatform/genmedia-creative-studio/experiments/mcp-genmedia/mcp-genmedia-go/mcp-common"
)

func TestResolveChirpGCSDestination(t *testing.T) {
	t.Run("no arg and no GENMEDIA_BUCKET leaves GCS disabled", func(t *testing.T) {
		uri, bucket, prefix, err := resolveChirpGCSDestination(map[string]any{}, &common.Config{})
		if err != nil {
			t.Fatalf("unexpected error: %v", err)
		}
		if uri != "" || bucket != "" || prefix != "" {
			t.Errorf("got (%q, %q, %q), want all empty", uri, bucket, prefix)
		}
	})

	t.Run("falls back to GENMEDIA_BUCKET/chirp3_outputs/", func(t *testing.T) {
		uri, bucket, prefix, err := resolveChirpGCSDestination(
			map[string]any{},
			&common.Config{GenmediaBucket: "gs://my-bucket/"},
		)
		if err != nil {
			t.Fatalf("unexpected error: %v", err)
		}
		if uri != "gs://my-bucket/chirp3_outputs/" {
			t.Errorf("uri = %q, want %q", uri, "gs://my-bucket/chirp3_outputs/")
		}
		if bucket != "my-bucket" || prefix != "chirp3_outputs" {
			t.Errorf("bucket=%q prefix=%q, want my-bucket / chirp3_outputs", bucket, prefix)
		}
	})

	t.Run("explicit gcs_bucket_uri overrides GENMEDIA_BUCKET", func(t *testing.T) {
		uri, bucket, prefix, err := resolveChirpGCSDestination(
			map[string]any{"gcs_bucket_uri": "custom-bucket/voiceover"},
			&common.Config{GenmediaBucket: "fallback-bucket"},
		)
		if err != nil {
			t.Fatalf("unexpected error: %v", err)
		}
		if uri != "gs://custom-bucket/voiceover" {
			t.Errorf("uri = %q, want %q", uri, "gs://custom-bucket/voiceover")
		}
		if bucket != "custom-bucket" || prefix != "voiceover" {
			t.Errorf("bucket=%q prefix=%q, want custom-bucket / voiceover", bucket, prefix)
		}
	})
}

func TestUploadChirpAudioToGCS(t *testing.T) {
	orig := uploadToGCSFn
	t.Cleanup(func() { uploadToGCSFn = orig })

	t.Run("uploads with output_filename and audio/wav MIME", func(t *testing.T) {
		var gotBucket, gotObject, gotMIME string
		var gotBytes []byte
		uploadToGCSFn = func(_ context.Context, bucketName, objectName, contentType string, data []byte) error {
			gotBucket, gotObject, gotMIME, gotBytes = bucketName, objectName, contentType, data
			return nil
		}

		uri, nameErr, uploadErr := uploadChirpAudioToGCS(
			context.Background(),
			map[string]any{"output_filename": "greeting.mp3"},
			[]byte("RIFFfakewav"),
			"en-US-Chirp3-HD-Zephyr",
			"my-bucket",
			"chirp3_outputs/",
		)
		if nameErr != nil || uploadErr != nil {
			t.Fatalf("unexpected errors: nameErr=%v uploadErr=%v", nameErr, uploadErr)
		}
		if uri != "gs://my-bucket/chirp3_outputs/greeting.wav" {
			t.Errorf("uri = %q, want %q", uri, "gs://my-bucket/chirp3_outputs/greeting.wav")
		}
		if gotBucket != "my-bucket" || gotObject != "chirp3_outputs/greeting.wav" || gotMIME != "audio/wav" {
			t.Errorf("upload call = (%q, %q, %q)", gotBucket, gotObject, gotMIME)
		}
		if string(gotBytes) != "RIFFfakewav" {
			t.Errorf("uploaded bytes = %q", string(gotBytes))
		}
	})

	t.Run("upload failure returned as uploadErr", func(t *testing.T) {
		uploadToGCSFn = func(_ context.Context, _, _, _ string, _ []byte) error {
			return errors.New("permission denied")
		}
		uri, nameErr, uploadErr := uploadChirpAudioToGCS(
			context.Background(),
			map[string]any{},
			[]byte("RIFFfakewav"),
			"en-US-Chirp3-HD-Zephyr",
			"my-bucket",
			"chirp3_outputs/",
		)
		if uri != "" || nameErr != nil {
			t.Fatalf("expected empty uri and nil nameErr, got (%q, %v)", uri, nameErr)
		}
		if uploadErr == nil || !strings.Contains(uploadErr.Error(), "permission denied") {
			t.Fatalf("expected permission denied uploadErr, got %v", uploadErr)
		}
	})
}
