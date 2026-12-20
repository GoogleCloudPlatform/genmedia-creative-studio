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
	"encoding/binary"
	"os"
	"path/filepath"
	"reflect"
	"testing"
)

func TestBuildFFprobeMediaInfoArgsUsesExplicitInputFlag(t *testing.T) {
	got := buildFFprobeMediaInfoArgs("-version")
	want := []string{
		"-v", "quiet",
		"-print_format", "json",
		"-show_format",
		"-show_streams",
		"-i", "-version",
	}
	if !reflect.DeepEqual(got, want) {
		t.Fatalf("buildFFprobeMediaInfoArgs = %v, want %v", got, want)
	}
}

func TestExecuteGetMediaInfo(t *testing.T) {
	// Passing a flag-like path such as "-version" must be treated as an input
	// filename (via "-i") rather than executed as an ffprobe CLI flag.
	if _, err := executeGetMediaInfo(context.Background(), "-version"); err == nil {
		t.Fatal("expected error when passing flag-like nonexistent input '-version', got nil")
	}

	// Verify executeGetMediaInfo succeeds on a real minimal PCM WAV file.
	wavPath := filepath.Join(t.TempDir(), "tone.wav")
	if err := os.WriteFile(wavPath, minimalTestWAV(), 0o600); err != nil {
		t.Fatalf("WriteFile: %v", err)
	}
	out, err := executeGetMediaInfo(context.Background(), wavPath)
	if err != nil {
		t.Fatalf("executeGetMediaInfo(valid wav) unexpected error: %v", err)
	}
	if out == "" {
		t.Fatal("expected non-empty ffprobe JSON output")
	}
}

// minimalTestWAV returns a valid 48-byte 16-bit mono PCM WAV header + 2 samples.
func minimalTestWAV() []byte {
	const dataLen = 4
	buf := make([]byte, 44+dataLen)
	copy(buf[0:4], "RIFF")
	binary.LittleEndian.PutUint32(buf[4:8], uint32(36+dataLen))
	copy(buf[8:12], "WAVE")
	copy(buf[12:16], "fmt ")
	binary.LittleEndian.PutUint32(buf[16:20], 16)    // PCM fmt chunk size
	binary.LittleEndian.PutUint16(buf[20:22], 1)     // PCM format
	binary.LittleEndian.PutUint16(buf[22:24], 1)     // 1 channel
	binary.LittleEndian.PutUint32(buf[24:28], 16000) // sample rate
	binary.LittleEndian.PutUint32(buf[28:32], 32000) // byte rate
	binary.LittleEndian.PutUint16(buf[32:34], 2)     // block align
	binary.LittleEndian.PutUint16(buf[34:36], 16)    // bits per sample
	copy(buf[36:40], "data")
	binary.LittleEndian.PutUint32(buf[40:44], dataLen)
	return buf
}
