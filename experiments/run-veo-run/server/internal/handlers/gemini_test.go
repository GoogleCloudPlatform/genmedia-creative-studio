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

package handlers

import (
	"testing"

	"google.golang.org/genai"
)

func TestExtractResponseTextSkipsThoughtParts(t *testing.T) {
	parts := []*genai.Part{
		nil,
		{Text: "internal reasoning...", Thought: true},
		{Text: `{"context": "neon night street"}`},
	}

	got := extractResponseText(parts)
	want := `{"context": "neon night street"}`
	if got != want {
		t.Errorf("extractResponseText() = %q, want %q", got, want)
	}
}

func TestNormalizeVeoModel(t *testing.T) {
	cases := map[string]string{
		"veo-3.1-fast-generate-preview": "veo-3.1-fast-generate-001",
		"veo-3.1-generate-preview":      "veo-3.1-generate-001",
		"veo-3.1-fast-generate-001":     "veo-3.1-fast-generate-001",
	}
	for in, want := range cases {
		if got := normalizeVeoModel(in); got != want {
			t.Errorf("normalizeVeoModel(%q) = %q, want %q", in, got, want)
		}
	}
}
