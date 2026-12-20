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

// Package main implements an MCP server for audio and video processing.

package main

import (
	"flag"
	"log"

	"github.com/GoogleCloudPlatform/genmedia-creative-studio/experiments/mcp-genmedia/mcp-genmedia-go/mcp-common"
	"github.com/mark3labs/mcp-go/server"
)

const (
	serviceName = "mcp-avtool-go"
)

// version is overridden at build time via -ldflags "-X main.version=...".
// The single source of truth for the version is the VERSION file at the root
// of the mcp-genmedia-go tree (injected by the Makefile locally and by the git
// tag through goreleaser for releases). Defaults to "dev" for un-injected builds.
var version = "dev"

var (
	transport string
	port      int
)

// init handles command-line flags and initial logging setup.
// It configures the log package to include standard flags and the short file name
// of the caller in log messages, which is useful for debugging.
func init() {
	log.SetFlags(log.LstdFlags | log.Lshortfile)
	flag.StringVar(&transport, "t", "stdio", "Transport type (stdio, sse, or http)")
	flag.StringVar(&transport, "transport", "stdio", "Transport type (stdio, sse, or http)")
	flag.IntVar(&port, "p", 0, "Port for SSE/HTTP server (defaults to PORT env var or 8080/8081)")
	flag.IntVar(&port, "port", 0, "Port for SSE/HTTP server (defaults to PORT env var or 8080/8081)")
}

// main is the entry point of the application. It initializes the configuration,
// sets up OpenTelemetry for tracing, creates a new MCP server, registers all the
// available AV (Audio/Video) tools, and starts the server based on the specified
// transport mechanism (stdio, sse, or http).
func main() {
	flag.Parse() // Ensure flags are parsed before use

	// Initialize OpenTelemetry
	var cleanup func()
	cfg, cleanup := common.Init(serviceName, version)
	defer cleanup()

	s := server.NewMCPServer(
		"AV Compositing Tool", // More general name
		version,
	)

	// Register tools - these functions are now in mcp_handlers.go
	// and now require the config to be passed.
	addConvertAudioTool(s, cfg)
	addCombineAudioVideoTool(s, cfg)
	addOverlayImageOnVideoTool(s, cfg)
	addConcatenateMediaTool(s, cfg)
	addAdjustVolumeTool(s, cfg)
	addLayerAudioTool(s, cfg)
	addCreateGifTool(s, cfg)
	addGetMediaInfoTool(s, cfg)
	addTrimMediaTool(s, cfg)
	addExtractFrameTool(s, cfg)
	addNormalizeLoudnessTool(s, cfg)
	addResizeReframeTool(s, cfg)

	if err := common.ServeMCP(s, common.ServeOptions{
		ServiceName: serviceName,
		Version:     version,
		Transport:   transport,
		Port:        port,
	}); err != nil {
		log.Fatalf("%v", err)
	}
	log.Println("AV Compositing Tool (avtool) Server has stopped.")
}
