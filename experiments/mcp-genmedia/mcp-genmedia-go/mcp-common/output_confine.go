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

// Package common provides shared utilities for the MCP Genmedia servers.

package common

import (
	"fmt"
	"os"
	"path/filepath"
	"strings"
)

// OutputRootEnvVar is the environment variable that configures the allowed base
// root for all caller-supplied output directories. When unset, the confinement
// root defaults to the process working directory (see ResolveConfinedOutputDir).
const OutputRootEnvVar = "MCP_OUTPUT_ROOT"

// OutputRoot returns the absolute, symlink-resolved confinement root for local
// output writes. It is read from the MCP_OUTPUT_ROOT environment variable and
// defaults to the process working directory when that variable is unset or empty.
//
// The returned root is the boundary every caller-supplied output directory is
// confined to by ResolveConfinedOutputDir. filepath.EvalSymlinks is applied when
// the root exists on disk so that a symlinked root cannot be used to escape
// confinement; if the root does not yet exist, the cleaned absolute path is used.
func OutputRoot() (string, error) {
	root := strings.TrimSpace(os.Getenv(OutputRootEnvVar))
	if root == "" {
		wd, err := os.Getwd()
		if err != nil {
			return "", fmt.Errorf("cannot determine working directory for output root: %w", err)
		}
		root = wd
	}

	abs, err := filepath.Abs(root)
	if err != nil {
		return "", fmt.Errorf("cannot resolve absolute output root for %q: %w", root, err)
	}

	// Resolve symlinks through the deepest existing ancestor so a symlinked base
	// cannot escape confinement and non-existent output roots still match
	// canonical ancestor resolution (e.g. macOS /var -> /private/var).
	resolved, err := resolveExistingAncestorSymlinks(abs)
	if err != nil {
		return "", fmt.Errorf("cannot resolve symlinks for output root %q: %w", root, err)
	}
	return resolved, nil
}

// ResolveConfinedOutputDir validates a caller-supplied output directory against
// the configured confinement root (see OutputRoot) and returns the safe absolute
// directory the caller must actually write into.
//
// The caller-supplied value is UNTRUSTED (it arrives directly from an MCP tool
// argument such as output_local_dir / output_directory). This helper is the single
// place that closes the directory half of the path-traversal / arbitrary-file-write
// vulnerability (CWE-22); the filename half is handled separately by
// SanitizeBaseFilename / BuildOutputFilenames, which are intentionally left as-is.
//
// It enforces, in order:
//   - the caller path must NOT contain NUL bytes or any ".." path segment
//     (checked before cleaning on both relative and absolute paths);
//   - relative paths are joined under OutputRoot(); canonical absolute paths are
//     canonicalized via symlink resolution and accepted ONLY when they resolve
//     strictly within OutputRoot() (including matching OutputRoot() itself, or
//     non-existent subdirectories inside it);
//   - existing ancestor symlinks are resolved via os.Lstat + filepath.EvalSymlinks
//     so escaping symlinks and broken symlinks fail closed, while platform root
//     aliases (e.g. macOS /var -> /private/var) canonicalize consistently;
//   - final prefix containment is verified via filepath.Rel against OutputRoot().
//
// An empty (or whitespace-only) userDir resolves to the root itself; callers that
// treat "no directory" as "do not write locally" should guard on that before
// calling this helper (all current callers do).
func ResolveConfinedOutputDir(userDir string) (string, error) {
	base, err := OutputRoot()
	if err != nil {
		return "", err
	}

	trimmed := strings.TrimSpace(userDir)
	if trimmed == "" {
		return base, nil
	}
	if strings.ContainsRune(trimmed, 0) {
		return "", fmt.Errorf("output directory %q contains invalid NUL byte", userDir)
	}

	// Normalize Windows separators so the ".." segment check is reliable on all
	// hosts, then reject any parent-directory traversal up front (including in
	// absolute paths such as "/root/a/../b").
	normalized := strings.ReplaceAll(trimmed, "\\", "/")
	if hasDotDotSegment(normalized) {
		return "", fmt.Errorf("output directory %q must not contain a %q path segment", userDir, "..")
	}

	var candidate string
	if filepath.IsAbs(trimmed) {
		candidate = filepath.Clean(normalized)
	} else {
		cleaned := filepath.Clean(normalized)
		if hasDotDotSegment(cleaned) {
			return "", fmt.Errorf("output directory %q must not contain a %q path segment", userDir, "..")
		}
		candidate = filepath.Join(base, cleaned)
	}

	// Walk up to the deepest existing path component (using Lstat so broken
	// symlinks are caught rather than skipped) and resolve symlinks so an
	// existing symlink inside base cannot redirect writes outside base. This also
	// canonicalizes platform aliases (such as macOS /var -> /private/var) so an
	// absolute path inside the root matches OutputRoot().
	resolvedTarget, err := resolveExistingAncestorSymlinks(candidate)
	if err != nil {
		return "", fmt.Errorf("output directory %q failed symlink validation under %q: %w", userDir, base, err)
	}

	// Defense in depth: verify prefix containment after symlink resolution.
	rel, err := filepath.Rel(base, resolvedTarget)
	if err != nil {
		return "", fmt.Errorf("output directory %q could not be resolved under the output root %q: %w", userDir, base, err)
	}
	if rel == ".." || strings.HasPrefix(rel, ".."+string(filepath.Separator)) {
		return "", fmt.Errorf("output directory %q escapes the output root %q", userDir, base)
	}

	return resolvedTarget, nil
}

// resolveExistingAncestorSymlinks walks up from target until finding the
// deepest component that exists according to os.Lstat, resolves symlinks on that
// ancestor via filepath.EvalSymlinks, and re-joins the non-existent tail
// segments. Broken symlinks fail closed because os.Lstat succeeds on the link
// itself while filepath.EvalSymlinks returns an error.
func resolveExistingAncestorSymlinks(target string) (string, error) {
	cur := filepath.Clean(target)
	var tail []string

	for {
		_, err := os.Lstat(cur)
		if err == nil {
			resolved, evalErr := filepath.EvalSymlinks(cur)
			if evalErr != nil {
				return "", evalErr
			}
			for i := len(tail) - 1; i >= 0; i-- {
				resolved = filepath.Join(resolved, tail[i])
			}
			return resolved, nil
		}
		if !os.IsNotExist(err) {
			return "", err
		}
		parent := filepath.Dir(cur)
		if parent == cur {
			return target, nil
		}
		tail = append(tail, filepath.Base(cur))
		cur = parent
	}
}

// hasDotDotSegment reports whether the (already forward-slash-normalized) path
// contains a ".." component. It matches whole path segments, so legitimate names
// such as "foo..bar" are not rejected.
func hasDotDotSegment(p string) bool {
	for _, seg := range strings.Split(filepath.ToSlash(p), "/") {
		if seg == ".." {
			return true
		}
	}
	return false
}
