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

// Local input-file boundary enforcement for MCP tools.
//
// When a server runs over a network transport (http or sse), allowing arbitrary
// caller-supplied local file paths would let remote clients read server files
// (CWE-22 / local file disclosure). By default, local file inputs are disabled
// over http/sse unless the operator explicitly confines them via MCP_INPUT_ROOT;
// in stdio mode local files remain allowed (or confined to MCP_INPUT_ROOT when
// set). All inline local file reads also enforce a strict regular-file check and
// a hard byte limit via io.LimitReader.

package common

import (
	"fmt"
	"io"
	"os"
	"path/filepath"
	"strings"
	"sync"
)

const (
	// InputRootEnvVar configures an optional directory boundary for caller-
	// supplied local input file paths. Required to enable local file inputs on
	// network transports (http, sse); also enforced on stdio when set.
	InputRootEnvVar = "MCP_INPUT_ROOT"

	// DefaultMaxInlineInputBytes caps inline local media reads (20 MiB). Larger
	// media should be uploaded to GCS and passed as a gs:// URI.
	DefaultMaxInlineInputBytes int64 = 20 * 1024 * 1024
)

var (
	activeTransportMu sync.RWMutex
	activeTransport   = "stdio"
)

// SetActiveTransport records the server's active MCP transport ("stdio",
// "http", or "sse") so input-boundary guards can reject unconfined local paths
// on network transports.
func SetActiveTransport(transport string) {
	t := strings.ToLower(strings.TrimSpace(transport))
	if t == "" {
		t = "stdio"
	}
	activeTransportMu.Lock()
	activeTransport = t
	activeTransportMu.Unlock()
}

// ActiveTransport returns the currently recorded MCP transport (default "stdio").
func ActiveTransport() string {
	activeTransportMu.RLock()
	t := activeTransport
	activeTransportMu.RUnlock()
	return t
}

// IsNetworkTransport reports whether the server is serving over a network
// transport ("http" or "sse").
func IsNetworkTransport() bool {
	t := ActiveTransport()
	return t == "http" || t == "sse"
}

// ValidateLocalInputPath validates a caller-supplied local input file path
// against transport policy, optional MCP_INPUT_ROOT symlink-safe confinement,
// control-character/flag guards, and regular-file checks. It returns the safe
// path to open/pass to local processors.
func ValidateLocalInputPath(userPath string) (string, error) {
	if strings.TrimSpace(userPath) == "" {
		return "", fmt.Errorf("local input file path is empty")
	}
	if strings.ContainsAny(userPath, "\r\n\x00") {
		return "", fmt.Errorf("local input file path %q contains invalid control characters", userPath)
	}
	if strings.HasPrefix(userPath, "-") {
		return "", fmt.Errorf("local input file path %q must not start with '-'", userPath)
	}

	inputRoot := strings.TrimSpace(os.Getenv(InputRootEnvVar))
	if inputRoot == "" && IsNetworkTransport() {
		return "", fmt.Errorf("local file inputs are disabled over %s transport; pass a gs:// URI or configure %s", ActiveTransport(), InputRootEnvVar)
	}

	candidate := userPath
	if inputRoot != "" {
		absRoot, err := filepath.Abs(inputRoot)
		if err != nil {
			return "", fmt.Errorf("cannot resolve %s %q: %w", InputRootEnvVar, inputRoot, err)
		}
		resolvedRoot, err := filepath.EvalSymlinks(absRoot)
		if err != nil {
			return "", fmt.Errorf("%s %q is not accessible: %w", InputRootEnvVar, inputRoot, err)
		}
		rootInfo, err := os.Stat(resolvedRoot)
		if err != nil || !rootInfo.IsDir() {
			return "", fmt.Errorf("%s %q must be an existing directory", InputRootEnvVar, inputRoot)
		}

		if filepath.IsAbs(userPath) {
			candidate = filepath.Clean(userPath)
		} else {
			normalized := strings.ReplaceAll(userPath, "\\", "/")
			cleaned := filepath.Clean(normalized)
			if hasDotDotSegment(cleaned) {
				return "", fmt.Errorf("local input path %q must not contain '..' segments under %s", userPath, InputRootEnvVar)
			}
			candidate = filepath.Join(resolvedRoot, cleaned)
		}

		resolvedCandidate, err := filepath.EvalSymlinks(candidate)
		if err != nil {
			if os.IsNotExist(err) {
				return "", fmt.Errorf("local input file %q does not exist", userPath)
			}
			return "", fmt.Errorf("cannot resolve local input file %q: %w", userPath, err)
		}

		rel, err := filepath.Rel(resolvedRoot, resolvedCandidate)
		if err != nil || rel == ".." || strings.HasPrefix(rel, ".."+string(filepath.Separator)) {
			return "", fmt.Errorf("local input path %q escapes %s %q", userPath, InputRootEnvVar, resolvedRoot)
		}
		candidate = resolvedCandidate
	}

	info, err := os.Stat(candidate)
	if err != nil {
		if os.IsNotExist(err) {
			return "", fmt.Errorf("local input file %q does not exist", userPath)
		}
		return "", fmt.Errorf("cannot access local input file %q: %w", userPath, err)
	}
	if info.IsDir() {
		return "", fmt.Errorf("local input path %q is a directory, not a regular file", userPath)
	}
	if !info.Mode().IsRegular() {
		return "", fmt.Errorf("local input path %q is not a regular file", userPath)
	}

	return candidate, nil
}

// ReadLocalInputFile validates userPath via ValidateLocalInputPath and reads up
// to maxBytes bytes using an io.LimitReader guard. If maxBytes <= 0,
// DefaultMaxInlineInputBytes is used.
func ReadLocalInputFile(userPath string, maxBytes int64) ([]byte, error) {
	if maxBytes <= 0 {
		maxBytes = DefaultMaxInlineInputBytes
	}
	resolved, err := ValidateLocalInputPath(userPath)
	if err != nil {
		return nil, err
	}

	f, err := os.Open(resolved)
	if err != nil {
		return nil, fmt.Errorf("failed to open local input file %q: %w", userPath, err)
	}
	defer func() { _ = f.Close() }()

	info, err := f.Stat()
	if err != nil {
		return nil, fmt.Errorf("failed to stat local input file %q: %w", userPath, err)
	}
	if info.IsDir() {
		return nil, fmt.Errorf("local input path %q is a directory, not a regular file", userPath)
	}
	if !info.Mode().IsRegular() {
		return nil, fmt.Errorf("local input path %q is not a regular file", userPath)
	}
	if info.Size() > maxBytes {
		return nil, fmt.Errorf("local input file %q is %d bytes, exceeding the %d-byte inline limit; upload it to GCS and pass a gs:// URI instead", userPath, info.Size(), maxBytes)
	}

	data, err := io.ReadAll(io.LimitReader(f, maxBytes+1))
	if err != nil {
		return nil, fmt.Errorf("failed to read local input file %q: %w", userPath, err)
	}
	if int64(len(data)) > maxBytes {
		return nil, fmt.Errorf("local input file %q exceeds the %d-byte inline limit; upload it to GCS and pass a gs:// URI instead", userPath, maxBytes)
	}
	return data, nil
}
