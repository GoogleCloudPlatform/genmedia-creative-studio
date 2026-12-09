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
	"os"
	"path/filepath"
	"strings"
	"testing"
)

func TestValidateLocalInputPathTransportBoundary(t *testing.T) {
	dir := t.TempDir()
	sample := filepath.Join(dir, "clip.png")
	if err := os.WriteFile(sample, []byte("PNG"), 0o600); err != nil {
		t.Fatalf("WriteFile: %v", err)
	}
	outside := filepath.Join(t.TempDir(), "secret.txt")
	if err := os.WriteFile(outside, []byte("SECRET"), 0o600); err != nil {
		t.Fatalf("WriteFile outside: %v", err)
	}

	t.Cleanup(func() { SetActiveTransport("stdio") })

	t.Run("stdio allows local file when MCP_INPUT_ROOT unset", func(t *testing.T) {
		SetActiveTransport("stdio")
		t.Setenv(InputRootEnvVar, "")
		got, err := ValidateLocalInputPath(sample)
		if err != nil {
			t.Fatalf("unexpected error in stdio mode: %v", err)
		}
		if got != sample {
			t.Errorf("got %q, want %q", got, sample)
		}
	})

	t.Run("http and sse reject local files when MCP_INPUT_ROOT unset", func(t *testing.T) {
		t.Setenv(InputRootEnvVar, "")
		for _, tr := range []string{"http", "sse"} {
			SetActiveTransport(tr)
			_, err := ValidateLocalInputPath(sample)
			if err == nil {
				t.Fatalf("transport %s: expected error for local file without %s, got nil", tr, InputRootEnvVar)
			}
			if !strings.Contains(err.Error(), "disabled over "+tr) {
				t.Errorf("transport %s: unexpected error %q", tr, err)
			}
		}
	})

	t.Run("http confines local files to MCP_INPUT_ROOT and blocks symlink escape", func(t *testing.T) {
		SetActiveTransport("http")
		t.Setenv(InputRootEnvVar, dir)

		// Relative path inside root succeeds.
		got, err := ValidateLocalInputPath("clip.png")
		if err != nil {
			t.Fatalf("confined relative input failed: %v", err)
		}
		resolvedSample, _ := filepath.EvalSymlinks(sample)
		if got != resolvedSample {
			t.Errorf("got %q, want %q", got, resolvedSample)
		}

		// Outside absolute path fails.
		if _, err := ValidateLocalInputPath(outside); err == nil {
			t.Fatal("expected outside absolute path to be rejected")
		}

		// Dot-dot traversal fails.
		if _, err := ValidateLocalInputPath("../secret.txt"); err == nil {
			t.Fatal("expected dot-dot traversal to be rejected")
		}

		// Symlink inside root pointing outside fails.
		link := filepath.Join(dir, "escape.png")
		if err := os.Symlink(outside, link); err != nil {
			t.Fatalf("Symlink: %v", err)
		}
		if _, err := ValidateLocalInputPath("escape.png"); err == nil {
			t.Fatal("expected symlink escaping MCP_INPUT_ROOT to be rejected")
		}
	})
}

func TestReadLocalInputFileByteCapAndDirectory(t *testing.T) {
	SetActiveTransport("stdio")
	t.Setenv(InputRootEnvVar, "")

	dir := t.TempDir()
	small := filepath.Join(dir, "small.bin")
	if err := os.WriteFile(small, []byte("hello"), 0o600); err != nil {
		t.Fatalf("WriteFile: %v", err)
	}

	got, err := ReadLocalInputFile(small, 16)
	if err != nil {
		t.Fatalf("ReadLocalInputFile small: %v", err)
	}
	if string(got) != "hello" {
		t.Errorf("got %q, want hello", got)
	}

	if _, err := ReadLocalInputFile(small, 4); err == nil || !strings.Contains(err.Error(), "inline limit") {
		t.Fatalf("expected inline limit error, got: %v", err)
	}

	if _, err := ReadLocalInputFile(dir, 16); err == nil || !strings.Contains(err.Error(), "is a directory") {
		t.Fatalf("expected directory error, got: %v", err)
	}
}
