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

// Package common provides shared utilities for the MCP Genmedia servers.

package common

import (
	"context"
	"errors"
	"fmt"
	"io"
	"log"
	"os"
	"path"
	"path/filepath"
	"strings"
	"time"

	"cloud.google.com/go/storage"
)

// DownloadFromGCS downloads a file from a GCS bucket to a local path.
// It parses the GCS URI, creates a GCS client, and then reads the object's contents,
// writing them to a new local file. It also creates the destination directory if it doesn't exist.
func DownloadFromGCS(ctx context.Context, gcsURI, localDestPath string) error {
	bucketName, objectName, err := ParseGCSPath(gcsURI)
	if err != nil {
		return err
	}

	client, err := storage.NewClient(ctx)
	if err != nil {
		return fmt.Errorf("storage.NewClient: %w", err)
	}
	defer func() { _ = client.Close() }()

	gcsOpCtx, cancel := context.WithTimeout(ctx, 2*time.Minute)
	defer cancel()
	rc, err := client.Bucket(bucketName).Object(objectName).NewReader(gcsOpCtx)
	if err != nil {
		return fmt.Errorf("Object(%q).NewReader: %w", objectName, err)
	}
	defer func() { _ = rc.Close() }()

	destDir := filepath.Dir(localDestPath)
	if err := os.MkdirAll(destDir, 0755); err != nil {
		return fmt.Errorf("os.MkdirAll for directory %s: %w", destDir, err)
	}

	f, err := os.Create(localDestPath)
	if err != nil {
		return fmt.Errorf("os.Create: %w", err)
	}
	defer func() { _ = f.Close() }()

	if _, err := io.Copy(f, rc); err != nil {
		return fmt.Errorf("io.Copy: %w", err)
	}
	log.Printf("Successfully downloaded %s to %s", gcsURI, localDestPath)
	return nil
}

func DownloadFromGCSAsBytes(ctx context.Context, gcsURI string) ([]byte, error) {
	bucketName, objectName, err := ParseGCSPath(gcsURI)
	if err != nil {
		return nil, err
	}

	client, err := storage.NewClient(ctx)
	if err != nil {
		return nil, fmt.Errorf("storage.NewClient: %w", err)
	}
	defer func() { _ = client.Close() }()

	var rc *storage.Reader
	var lastErr error
	var cancel context.CancelFunc
	timeout := GetGCSDownloadTimeout()
	// Retry loop to handle eventual consistency of GCS.
	for i := 0; i < 5; i++ {
		var gcsOpCtx context.Context
		var loopCancel context.CancelFunc
		gcsOpCtx, loopCancel = context.WithTimeout(ctx, timeout)
		rc, lastErr = client.Bucket(bucketName).Object(objectName).NewReader(gcsOpCtx)
		if lastErr == nil {
			cancel = loopCancel
			break // Success — don't cancel yet, rc needs the context to stream data
		}
		loopCancel()
		if !errors.Is(lastErr, storage.ErrObjectNotExist) {
			return nil, fmt.Errorf("Object(%q).NewReader: %w", objectName, lastErr) // Return non-transient errors immediately
		}
		log.Printf("Object %s not found, retrying in 3 seconds... (attempt %d/5)", gcsURI, i+1)
		time.Sleep(3 * time.Second)
	}

	if lastErr != nil {
		return nil, fmt.Errorf("Object(%q).NewReader timed out after retries: %w", objectName, lastErr)
	}
	defer cancel()
	defer func() { _ = rc.Close() }()

	data, err := io.ReadAll(rc)
	if err != nil {
		return nil, fmt.Errorf("io.ReadAll: %w", err)
	}
	return data, nil
}

// UploadToGCS uploads data to a specified GCS bucket and object.
// It takes the data as a byte slice and infers the content type from the object name's extension
// if it's not explicitly provided. This is useful for ensuring that GCS objects have the correct
// metadata, which is important for serving them correctly.
//
// As defense in depth, bucketName is normalized through ParseGCSBucketAndPrefix so a
// "bucket/prefix" or "gs://bucket/prefix/" destination is safely split into the bucket
// name and an object-name prefix rather than being passed verbatim as an invalid bucket.
func UploadToGCS(ctx context.Context, bucketName, objectName, contentType string, data []byte) error {
	parsedBucket, objectPrefix := ParseGCSBucketAndPrefix(strings.TrimSpace(bucketName))
	if parsedBucket == "" {
		return fmt.Errorf("invalid GCS bucket name %q: bucket name cannot be empty", bucketName)
	}
	trimmedObject := strings.TrimLeft(strings.TrimSpace(objectName), "/")
	if trimmedObject == "" {
		return fmt.Errorf("invalid GCS object name %q: object name cannot be empty", objectName)
	}
	fullObjectName := JoinGCSObjectName(objectPrefix, trimmedObject)

	client, err := storage.NewClient(ctx)
	if err != nil {
		return fmt.Errorf("storage.NewClient: %w", err)
	}
	defer func() { _ = client.Close() }()

	obj := client.Bucket(parsedBucket).Object(fullObjectName)
	wc := obj.NewWriter(ctx)

	finalContentType := contentType
	if finalContentType == "" {
		ext := strings.ToLower(filepath.Ext(fullObjectName))
		switch ext {
		case ".mp3":
			finalContentType = "audio/mpeg"
		case ".wav":
			finalContentType = "audio/wav"
		case ".mp4":
			finalContentType = "video/mp4"
		case ".mov":
			finalContentType = "video/quicktime"
		case ".mkv":
			finalContentType = "video/x-matroska"
		case ".webm":
			finalContentType = "video/webm"
		case ".png":
			finalContentType = "image/png"
		case ".jpg", ".jpeg":
			finalContentType = "image/jpeg"
		case ".gif":
			finalContentType = "image/gif"
		default:
			log.Printf("uploadToGCS: Could not infer ContentType for extension '%s' of object '%s'. Uploading without explicit ContentType.", ext, fullObjectName)
		}
	}

	if finalContentType != "" {
		wc.ContentType = finalContentType
		log.Printf("uploadToGCS: Setting ContentType to '%s' for object '%s'", finalContentType, fullObjectName)
	}

	if _, err := wc.Write(data); err != nil {
		_ = wc.Close()
		return fmt.Errorf("Writer.Write: %w", err)
	}
	if err := wc.Close(); err != nil {
		return fmt.Errorf("Writer.Close: %w", err)
	}
	return nil
}

// ParseGCSPath extracts the bucket and object names from a GCS URI.
// It validates that the URI has the correct format (gs://bucket/object)
// and returns the two components. This is a helper function to make working
// with GCS paths easier and more reliable.
func ParseGCSPath(gcsURI string) (bucketName, objectName string, err error) {
	if !strings.HasPrefix(gcsURI, "gs://") {
		return "", "", fmt.Errorf("invalid GCS URI: must start with 'gs://', got %s", gcsURI)
	}
	trimmedURI := strings.TrimPrefix(gcsURI, "gs://")
	parts := strings.SplitN(trimmedURI, "/", 2)
	if len(parts) < 2 || parts[0] == "" || parts[1] == "" {
		return "", "", fmt.Errorf("invalid GCS URI format: %s. Expected gs://bucket/object", gcsURI)
	}
	return parts[0], parts[1], nil
}

// ParseGCSPrefix extracts the bucket name and optional object prefix from a
// user-provided GCS output prefix. Unlike ParseGCSPath, bucket-only paths such
// as gs://bucket are valid because callers append generated filenames later.
func ParseGCSPrefix(gcsURI string) (bucketName, objectPrefix string, err error) {
	normalizedURI := EnsureGCSPathPrefix(strings.TrimSpace(gcsURI))
	if normalizedURI == "gs://" {
		return "", "", fmt.Errorf("invalid GCS URI format: %s. Expected gs://bucket[/prefix]", gcsURI)
	}

	trimmedURI := strings.TrimPrefix(normalizedURI, "gs://")
	parts := strings.SplitN(trimmedURI, "/", 2)
	if parts[0] == "" {
		return "", "", fmt.Errorf("invalid GCS URI format: %s. Expected gs://bucket[/prefix]", gcsURI)
	}
	if len(parts) == 2 {
		objectPrefix = strings.Trim(parts[1], "/")
	}
	return parts[0], objectPrefix, nil
}

// JoinGCSObjectName joins an optional object prefix and filename with URL path
// semantics so GCS object names always use forward slashes.
func JoinGCSObjectName(objectPrefix, filename string) string {
	objectPrefix = strings.Trim(objectPrefix, "/")
	if objectPrefix == "" {
		return filename
	}
	return path.Join(objectPrefix, filename)
}

// BuildGCSURI returns a gs:// URI for an object.
func BuildGCSURI(bucketName, objectName string) string {
	return fmt.Sprintf("gs://%s/%s", bucketName, objectName)
}

// EnsureGCSPathPrefix ensures that a given path starts with "gs://".
// If the path does not start with "gs://", it prepends it.
// This is useful for normalizing GCS paths provided by users.
func EnsureGCSPathPrefix(path string) string {
	if !strings.HasPrefix(path, "gs://") {
		return "gs://" + path
	}
	return path
}
