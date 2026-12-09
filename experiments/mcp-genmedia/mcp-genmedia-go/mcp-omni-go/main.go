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

// Package main implements an MCP server for Google's Gemini Omni video model.
//
// Omni (gemini-omni-1.2-flash) is reachable only through the Vertex
// Interactions API, so this server calls the shared common.GenerateOmniVideo
// helper (which owns the Interactions client) rather than the shared genai.Client.

package main

import (
	"context"
	"flag"
	"log"
	"os"

	common "github.com/GoogleCloudPlatform/genmedia-creative-studio/experiments/mcp-genmedia/mcp-genmedia-go/mcp-common"
	"github.com/mark3labs/mcp-go/mcp"
	"github.com/mark3labs/mcp-go/server"
)

var (
	appConfig *common.Config
	transport string
	port      int
)

const (
	serviceName = "mcp-omni-go"
)

// version is overridden at build time via -ldflags "-X main.version=...".
// The single source of truth for the version is the VERSION file at the root
// of the mcp-genmedia-go tree (injected by the Makefile locally and by the git
// tag through goreleaser for releases). Defaults to "dev" for un-injected builds.
var version = "dev"

func init() {
	log.SetFlags(log.LstdFlags | log.Lshortfile)
	flag.StringVar(&transport, "t", "stdio", "Transport type (stdio, sse, or http)")
	flag.StringVar(&transport, "transport", "stdio", "Transport type (stdio, sse, or http)")
	flag.IntVar(&port, "p", 0, "Port for SSE/HTTP server (defaults to PORT env var or 8080/8081)")
	flag.IntVar(&port, "port", 0, "Port for SSE/HTTP server (defaults to PORT env var or 8080/8081)")
}

func main() {
	flag.Parse()

	var cleanup func()
	appConfig, cleanup = common.Init(serviceName, version)
	defer cleanup()

	// Omni is global-only via the Interactions API. Default the location to
	// "global" if not explicitly set (mirrors nanobanana/gemini main.go). The
	// interactions call hard-pins "global" regardless; this keeps config coherent.
	if os.Getenv("LOCATION") == "" && os.Getenv("OMNI_LOCATION") == "" && os.Getenv("GOOGLE_CLOUD_LOCATION") == "" {
		log.Printf("LOCATION not set. Defaulting to 'global' for %s.", serviceName)
		appConfig.Location = "global"
	}

	s := server.NewMCPServer("Gemini Omni", version, server.WithResourceCapabilities(true, true))

	s.AddResource(mcp.NewResource(
		"omni://models",
		"Supported Gemini Omni Models",
		mcp.WithResourceDescription("A machine-readable capability matrix of supported Gemini Omni video models, aliases, resolutions, aspect ratios, duration bounds, and input limits."),
		mcp.WithMIMEType("application/json"),
	), func(ctx context.Context, request mcp.ReadResourceRequest) ([]mcp.ResourceContents, error) {
		return common.MarshalModelsResource("omni://models", common.SupportedOmniModels)
	})

	tool := mcp.NewTool("omni_video_generation", common.OmniVideoToolOptions()...)
	s.AddTool(tool, omniVideoGenerationHandler)

	if err := common.ServeMCP(s, common.ServeOptions{
		ServiceName: serviceName,
		Version:     version,
		Transport:   transport,
		Port:        port,
	}); err != nil {
		log.Fatalf("%v", err)
	}
}
