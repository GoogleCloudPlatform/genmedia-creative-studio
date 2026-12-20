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

package config

import "testing"

func TestLoadDefaults(t *testing.T) {
	t.Setenv("GEMINI_MODEL", "")
	t.Setenv("VEO_MODEL", "")
	t.Setenv("GEMINI_MODEL_LOCATION", "")

	cfg := Load()

	if cfg.GeminiModel != "gemini-3.8-flash" {
		t.Errorf("GeminiModel = %q, want %q", cfg.GeminiModel, "gemini-3.8-flash")
	}
	if cfg.VeoModel != "veo-3.1-fast-generate-001" {
		t.Errorf("VeoModel = %q, want %q", cfg.VeoModel, "veo-3.1-fast-generate-001")
	}
	if cfg.GeminiLocation != "global" {
		t.Errorf("GeminiLocation = %q, want %q", cfg.GeminiLocation, "global")
	}
}
