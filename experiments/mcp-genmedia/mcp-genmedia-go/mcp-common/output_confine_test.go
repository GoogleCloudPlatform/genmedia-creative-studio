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

package common

import (
	"os"
	"path/filepath"
	"runtime"
	"strings"
	"testing"
)

// TestResolveConfinedOutputDir is the prove-it test for the directory half of the
// CWE-22 path-traversal fix. Before the fix there was no confinement helper at all;
// after it, out-of-root absolute paths, ".." traversal, escaping symlinks, and
// broken symlinks are rejected while confined relative paths and canonical
// absolute paths strictly contained inside MCP_OUTPUT_ROOT resolve under the root.
func TestResolveConfinedOutputDir(t *testing.T) {
	base := t.TempDir()
	t.Setenv(OutputRootEnvVar, base)
	// EvalSymlinks the base for comparison (macOS /var -> /private/var, etc.).
	resolvedBase, err := filepath.EvalSymlinks(base)
	if err != nil {
		resolvedBase = base
	}

	t.Run("rejects absolute path outside output root", func(t *testing.T) {
		abs := filepath.Join(t.TempDir(), "escape") // absolute, outside base
		if _, err := ResolveConfinedOutputDir(abs); err == nil {
			t.Fatalf("expected error for absolute output dir %q, got nil", abs)
		}
	})

	t.Run("rejects sibling prefix-collision absolute path", func(t *testing.T) {
		sibling := base + "-evil"
		if _, err := ResolveConfinedOutputDir(sibling); err == nil {
			t.Fatalf("expected error for sibling prefix collision %q, got nil", sibling)
		}
	})

	t.Run("accepts canonical absolute path equal to output root", func(t *testing.T) {
		// Pass raw base (which on macOS may start with /var while OutputRoot resolves /private/var).
		got, err := ResolveConfinedOutputDir(base)
		if err != nil {
			t.Fatalf("unexpected error for output root path %q: %v", base, err)
		}
		if got != resolvedBase {
			t.Fatalf("got %q, want %q", got, resolvedBase)
		}
	})

	t.Run("accepts canonical absolute path strictly inside output root", func(t *testing.T) {
		inRoot := filepath.Join(base, "Tracks", "Session1") // non-existent nested dir under base
		got, err := ResolveConfinedOutputDir(inRoot)
		if err != nil {
			t.Fatalf("unexpected error for confined absolute dir %q: %v", inRoot, err)
		}
		want := filepath.Join(resolvedBase, "Tracks", "Session1")
		if got != want {
			t.Fatalf("got %q, want %q", got, want)
		}
	})

	t.Run("rejects absolute path containing dot-dot segment", func(t *testing.T) {
		for _, in := range []string{
			filepath.Join(base, "..", "escape"),
			base + "/sub/../other",
			base + "/sub/../../escape",
		} {
			if _, err := ResolveConfinedOutputDir(in); err == nil {
				t.Fatalf("expected error for non-canonical absolute dir %q, got nil", in)
			}
		}
	})

	t.Run("rejects absolute path through escaping symlink inside root", func(t *testing.T) {
		outside := t.TempDir()
		escapeLink := filepath.Join(base, "abs_escape_link")
		if err := os.Symlink(outside, escapeLink); err != nil {
			t.Fatalf("Symlink: %v", err)
		}
		if _, err := ResolveConfinedOutputDir(escapeLink); err == nil {
			t.Fatal("expected absolute path via escaping symlink to be rejected")
		}
		if _, err := ResolveConfinedOutputDir(filepath.Join(escapeLink, "child")); err == nil {
			t.Fatal("expected non-existent child via absolute escaping symlink to be rejected")
		}
	})

	t.Run("rejects NUL byte in output directory", func(t *testing.T) {
		if _, err := ResolveConfinedOutputDir("sub\x00evil"); err == nil {
			t.Fatal("expected NUL byte in output dir to be rejected")
		}
	})

	t.Run("rejects dot-dot traversal", func(t *testing.T) {
		for _, in := range []string{"..", "../escape", "a/../../escape", "sub/../../.."} {
			if _, err := ResolveConfinedOutputDir(in); err == nil {
				t.Fatalf("expected error for traversal output dir %q, got nil", in)
			}
		}
	})

	t.Run("accepts confined relative path", func(t *testing.T) {
		got, err := ResolveConfinedOutputDir("nested/out")
		if err != nil {
			t.Fatalf("unexpected error for confined relative dir: %v", err)
		}
		want := filepath.Join(resolvedBase, "nested", "out")
		if got != want {
			t.Fatalf("got %q, want %q", got, want)
		}
		// The resolved path must stay under the base.
		rel, relErr := filepath.Rel(resolvedBase, got)
		if relErr != nil || rel == ".." || strings.HasPrefix(rel, ".."+string(filepath.Separator)) {
			t.Fatalf("resolved dir %q escapes base %q (rel=%q, err=%v)", got, resolvedBase, rel, relErr)
		}
	})

	t.Run("empty resolves to base", func(t *testing.T) {
		got, err := ResolveConfinedOutputDir("   ")
		if err != nil {
			t.Fatalf("unexpected error: %v", err)
		}
		if got != resolvedBase {
			t.Fatalf("got %q, want base %q", got, resolvedBase)
		}
	})

	t.Run("rejects backslash traversal", func(t *testing.T) {
		if runtime.GOOS != "windows" {
			// On non-Windows hosts backslashes are normalized so the ".." segment
			// check still catches Windows-style traversal.
			if _, err := ResolveConfinedOutputDir("..\\escape"); err == nil {
				t.Fatalf("expected error for backslash traversal, got nil")
			}
		}
	})

	t.Run("rejects symlink escaping output root", func(t *testing.T) {
		outside := t.TempDir()
		escapeLink := filepath.Join(base, "escape_link")
		if err := os.Symlink(outside, escapeLink); err != nil {
			t.Fatalf("Symlink: %v", err)
		}
		if _, err := ResolveConfinedOutputDir("escape_link"); err == nil {
			t.Fatal("expected symlink pointing outside root to be rejected")
		}
		if _, err := ResolveConfinedOutputDir("escape_link/new_child"); err == nil {
			t.Fatal("expected non-existent child under escaping symlink to be rejected")
		}
	})

	t.Run("rejects broken symlink inside output root", func(t *testing.T) {
		dangling := filepath.Join(base, "dangling_link")
		if err := os.Symlink(filepath.Join(t.TempDir(), "does_not_exist"), dangling); err != nil {
			t.Fatalf("Symlink: %v", err)
		}
		if _, err := ResolveConfinedOutputDir("dangling_link/out"); err == nil {
			t.Fatal("expected broken symlink to fail closed")
		}
	})

	t.Run("allows symlink staying inside output root", func(t *testing.T) {
		realSub := filepath.Join(base, "real_sub")
		if err := os.MkdirAll(realSub, 0o755); err != nil {
			t.Fatalf("MkdirAll: %v", err)
		}
		internalLink := filepath.Join(base, "alias_sub")
		if err := os.Symlink(realSub, internalLink); err != nil {
			t.Fatalf("Symlink: %v", err)
		}
		got, err := ResolveConfinedOutputDir("alias_sub/nested")
		if err != nil {
			t.Fatalf("unexpected error for in-root symlink: %v", err)
		}
		want := filepath.Join(resolvedBase, "real_sub", "nested")
		if got != want {
			t.Errorf("got %q, want %q", got, want)
		}
	})
}

// TestOutputRootDefaultsToWorkingDir confirms the root defaults to the process
// working directory when MCP_OUTPUT_ROOT is unset.
func TestOutputRootDefaultsToWorkingDir(t *testing.T) {
	t.Setenv(OutputRootEnvVar, "")
	os.Unsetenv(OutputRootEnvVar)

	root, err := OutputRoot()
	if err != nil {
		t.Fatalf("OutputRoot: %v", err)
	}
	wd, err := os.Getwd()
	if err != nil {
		t.Fatalf("Getwd: %v", err)
	}
	if resolved, err := filepath.EvalSymlinks(wd); err == nil {
		wd = resolved
	}
	if root != wd {
		t.Fatalf("default output root = %q, want working dir %q", root, wd)
	}
}
