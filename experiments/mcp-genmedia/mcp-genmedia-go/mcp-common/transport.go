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

// Shared hardened HTTP, SSE, and STDIO transport serving for the MCP Genmedia
// server suite.
//
// Every network-exposed transport (http, sse) enforces:
//   - Application-layer Google OIDC ID token verification (failing closed unless
//     MCP_AUTH_AUDIENCE is configured or explicit MCP_AUTH_LOCAL_BYPASS=true is
//     set for local development), plus email_verified == true when
//     MCP_AUTH_ALLOWED_SERVICE_ACCOUNTS is configured.
//   - Active Origin header validation + explicit CORS allowlist via
//     MCP_ALLOWED_ORIGINS (never reflecting wildcard "*" with credentials, and
//     blocking cross-origin browser/DNS-rebinding requests with 403).
//   - Private http.ServeMux (never mutating http.DefaultServeMux) and hardened
//     http.Server timeouts (ReadHeaderTimeout, IdleTimeout, MaxHeaderBytes).
//   - Configurable SSE base URL via MCP_SSE_BASE_URL.

package common

import (
	"context"
	"fmt"
	"log"
	"net/http"
	"net/url"
	"strconv"
	"strings"
	"time"

	"github.com/mark3labs/mcp-go/server"
	"google.golang.org/api/idtoken"
)

const (
	// EnvAuthAudience is the expected OIDC `aud` claim (typically the Cloud Run
	// service URL). Required for http/sse unless EnvAuthLocalBypass=true.
	EnvAuthAudience = "MCP_AUTH_AUDIENCE"

	// EnvAuthAllowedSAs is an optional comma-separated allowlist of verified
	// caller service-account or user emails.
	EnvAuthAllowedSAs = "MCP_AUTH_ALLOWED_SERVICE_ACCOUNTS"

	// EnvAuthLocalBypass, when set to "true", disables application-layer OIDC
	// auth for local development only.
	EnvAuthLocalBypass = "MCP_AUTH_LOCAL_BYPASS"

	// EnvAllowedOrigins is an optional comma-separated list of exact allowed
	// browser Origins (e.g. "https://app.example.com,http://localhost:3000").
	// Wildcard "*" is rejected so credentials are never paired with a wildcard.
	EnvAllowedOrigins = "MCP_ALLOWED_ORIGINS"

	// EnvSSEBaseURL overrides the base URL advertised by the SSE transport
	// (defaults to http://localhost:<port>).
	EnvSSEBaseURL = "MCP_SSE_BASE_URL"
)

const (
	defaultHTTPReadHeaderTimeout = 10 * time.Second
	defaultHTTPIdleTimeout       = 120 * time.Second
	defaultHTTPMaxHeaderBytes    = 1 << 20 // 1 MiB
)

// TokenValidator verifies a Google-signed OIDC ID token for the expected
// audience. Tests can swap this seam for deterministic offline verification.
type TokenValidator func(ctx context.Context, token, audience string) (*idtoken.Payload, error)

// AuthConfig holds the resolved application-layer OIDC authentication policy.
type AuthConfig struct {
	bypass        bool
	audience      string
	allowedEmails map[string]struct{}
	validate      TokenValidator
}

// Bypass reports whether local-development auth bypass is enabled.
func (ac *AuthConfig) Bypass() bool {
	return ac != nil && ac.bypass
}

// Audience returns the configured OIDC audience.
func (ac *AuthConfig) Audience() string {
	if ac == nil {
		return ""
	}
	return ac.audience
}

// NewAuthConfigFromEnv resolves the application-layer auth policy from the
// environment, failing closed when neither MCP_AUTH_AUDIENCE nor
// MCP_AUTH_LOCAL_BYPASS=true is configured.
func NewAuthConfigFromEnv() (*AuthConfig, error) {
	if strings.EqualFold(GetEnv(EnvAuthLocalBypass, ""), "true") {
		log.Printf("WARNING: %s=true — application-layer authentication is DISABLED. "+
			"This is for local development only and must never be used in a deployed environment.",
			EnvAuthLocalBypass)
		return &AuthConfig{bypass: true}, nil
	}

	audience := strings.TrimSpace(GetEnv(EnvAuthAudience, ""))
	if audience == "" {
		return nil, fmt.Errorf(
			"%s must be set to the expected OIDC audience (or set %s=true for local dev); refusing to serve without application-layer auth",
			EnvAuthAudience, EnvAuthLocalBypass)
	}

	return &AuthConfig{
		audience:      audience,
		allowedEmails: parseAllowedEmails(GetEnv(EnvAuthAllowedSAs, "")),
		validate: func(ctx context.Context, token, aud string) (*idtoken.Payload, error) {
			return idtoken.Validate(ctx, token, aud)
		},
	}, nil
}

// parseAllowedEmails parses a comma-separated allowlist into a lower-cased set.
func parseAllowedEmails(raw string) map[string]struct{} {
	raw = strings.TrimSpace(raw)
	if raw == "" {
		return nil
	}
	set := make(map[string]struct{})
	for _, e := range strings.Split(raw, ",") {
		if e = strings.TrimSpace(strings.ToLower(e)); e != "" {
			set[e] = struct{}{}
		}
	}
	if len(set) == 0 {
		return nil
	}
	return set
}

// Middleware wraps next so every request carries a verified Google OIDC ID
// token before reaching the MCP handler. Missing or invalid credentials fail
// closed with 401; unverified emails or callers absent from a configured
// allowlist fail with 403.
func (ac *AuthConfig) Middleware(next http.Handler) http.Handler {
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if ac != nil && ac.bypass {
			next.ServeHTTP(w, r)
			return
		}
		if ac == nil || ac.validate == nil {
			unauthorized(w, "authentication misconfigured")
			return
		}

		const prefix = "Bearer "
		authz := r.Header.Get("Authorization")
		if len(authz) <= len(prefix) || !strings.EqualFold(authz[:len(prefix)], prefix) {
			unauthorized(w, "missing or malformed Authorization bearer token")
			return
		}
		token := strings.TrimSpace(authz[len(prefix):])
		if token == "" {
			unauthorized(w, "empty bearer token")
			return
		}

		payload, err := ac.validate(r.Context(), token, ac.audience)
		if err != nil {
			log.Printf("auth: rejecting request to %s: token verification failed: %v", r.URL.Path, err)
			unauthorized(w, "invalid token")
			return
		}
		if payload == nil {
			log.Printf("auth: rejecting request to %s: empty token payload", r.URL.Path)
			unauthorized(w, "invalid token")
			return
		}

		if len(ac.allowedEmails) > 0 {
			verified, _ := payload.Claims["email_verified"].(bool)
			if !verified {
				log.Printf("auth: rejecting request to %s: caller email claim is not verified", r.URL.Path)
				http.Error(w, "forbidden: caller email not verified", http.StatusForbidden)
				return
			}
			email, _ := payload.Claims["email"].(string)
			if _, ok := ac.allowedEmails[strings.ToLower(strings.TrimSpace(email))]; !ok {
				log.Printf("auth: rejecting request to %s: caller %q not in allowlist", r.URL.Path, email)
				http.Error(w, "forbidden: caller not permitted", http.StatusForbidden)
				return
			}
		}

		next.ServeHTTP(w, r)
	})
}

func unauthorized(w http.ResponseWriter, msg string) {
	http.Error(w, "unauthorized: "+msg, http.StatusUnauthorized)
}

// OriginPolicy validates browser Origin headers and emits strict CORS headers
// for explicitly allowed origins. Requests without an Origin header (CLI,
// service-to-service, curl) pass through untouched.
type OriginPolicy struct {
	allowedOrigins map[string]struct{}
	allowLoopback  bool
}

// NewOriginPolicyFromEnv builds an OriginPolicy from MCP_ALLOWED_ORIGINS.
// Wildcard "*" is rejected so CORS never pairs credentials with an open origin.
// When MCP_ALLOWED_ORIGINS is unset and allowLoopback is true (local dev bypass
// mode), loopback origins (localhost / 127.0.0.1 / [::1]) are permitted.
func NewOriginPolicyFromEnv(allowLoopback bool) (*OriginPolicy, error) {
	raw := strings.TrimSpace(GetEnv(EnvAllowedOrigins, ""))
	allowed := make(map[string]struct{})
	if raw != "" {
		for _, entry := range strings.Split(raw, ",") {
			origin := strings.TrimSpace(entry)
			if origin == "" {
				continue
			}
			if origin == "*" {
				return nil, fmt.Errorf("%s must not contain wildcard '*'; list explicit origins instead", EnvAllowedOrigins)
			}
			norm, err := normalizeOrigin(origin)
			if err != nil {
				return nil, fmt.Errorf("invalid origin %q in %s: %w", origin, EnvAllowedOrigins, err)
			}
			allowed[norm] = struct{}{}
		}
	}
	return &OriginPolicy{
		allowedOrigins: allowed,
		allowLoopback:  allowLoopback && len(allowed) == 0,
	}, nil
}

func normalizeOrigin(raw string) (string, error) {
	u, err := url.Parse(raw)
	if err != nil {
		return "", err
	}
	if (u.Scheme != "http" && u.Scheme != "https") || u.Host == "" || u.Path != "" || u.RawQuery != "" || u.Fragment != "" {
		return "", fmt.Errorf("origin must be scheme://host[:port] with no path or query")
	}
	return strings.ToLower(u.Scheme) + "://" + strings.ToLower(u.Host), nil
}

func isLoopbackOrigin(origin string) bool {
	u, err := url.Parse(origin)
	if err != nil || (u.Scheme != "http" && u.Scheme != "https") {
		return false
	}
	host := strings.ToLower(u.Hostname())
	return host == "localhost" || host == "127.0.0.1" || host == "::1"
}

// IsAllowed reports whether origin is permitted by this policy.
func (op *OriginPolicy) IsAllowed(origin string) bool {
	norm, err := normalizeOrigin(origin)
	if err != nil {
		return false
	}
	if op != nil {
		if _, ok := op.allowedOrigins[norm]; ok {
			return true
		}
		if op.allowLoopback && isLoopbackOrigin(norm) {
			return true
		}
	}
	return false
}

// Middleware enforces the Origin allowlist (defending against browser CSRF and
// DNS rebinding) and handles CORS headers + OPTIONS preflight for allowed
// origins before delegating to next.
func (op *OriginPolicy) Middleware(next http.Handler) http.Handler {
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		origin := strings.TrimSpace(r.Header.Get("Origin"))
		if origin == "" {
			next.ServeHTTP(w, r)
			return
		}

		if !op.IsAllowed(origin) {
			log.Printf("origin: rejecting request to %s from disallowed Origin %q", r.URL.Path, origin)
			http.Error(w, "forbidden: origin not allowed", http.StatusForbidden)
			return
		}

		w.Header().Set("Access-Control-Allow-Origin", origin)
		w.Header().Add("Vary", "Origin")
		w.Header().Set("Access-Control-Allow-Credentials", "true")
		w.Header().Set("Access-Control-Allow-Methods", "GET, POST, PUT, DELETE, OPTIONS, HEAD")
		w.Header().Set("Access-Control-Allow-Headers", "Accept, Authorization, Content-Type, Mcp-Session-Id, X-CSRF-Token, X-MCP-Progress-Token")
		w.Header().Set("Access-Control-Expose-Headers", "Link, Mcp-Session-Id")
		w.Header().Set("Access-Control-Max-Age", "300")

		if r.Method == http.MethodOptions {
			w.WriteHeader(http.StatusNoContent)
			return
		}

		next.ServeHTTP(w, r)
	})
}

// DeterminePort resolves the listening port with standard precedence:
//  1. Explicit --port / -p CLI flag (non-zero)
//  2. PORT environment variable
//  3. Transport default (8080 for http, 8081 for sse)
func DeterminePort(transport string, portFlag int) int {
	if portFlag != 0 {
		log.Printf("Using port %d from --port/-p flag.", portFlag)
		return portFlag
	}

	envPortStr := strings.TrimSpace(GetEnv("PORT", ""))
	if envPortStr != "" {
		if envPort, err := strconv.Atoi(envPortStr); err == nil && envPort > 0 {
			log.Printf("Using port %d from PORT environment variable.", envPort)
			return envPort
		}
		log.Printf("Warning: Could not parse PORT environment variable %q. Falling back to default.", envPortStr)
	}

	switch strings.ToLower(strings.TrimSpace(transport)) {
	case "http":
		log.Println("Using default port 8080 for http transport.")
		return 8080
	case "sse":
		log.Println("Using default port 8081 for sse transport.")
		return 8081
	default:
		return 0
	}
}

// NewHTTPServer constructs an *http.Server with hardened header and idle
// timeouts (leaving WriteTimeout unset so long-running media generations and
// SSE streams are not truncated prematurely).
func NewHTTPServer(addr string, handler http.Handler) *http.Server {
	return &http.Server{
		Addr:              addr,
		Handler:           handler,
		ReadHeaderTimeout: defaultHTTPReadHeaderTimeout,
		IdleTimeout:       defaultHTTPIdleTimeout,
		MaxHeaderBytes:    defaultHTTPMaxHeaderBytes,
	}
}

// ServeOptions configures ServeMCP.
type ServeOptions struct {
	ServiceName string
	Version     string
	Transport   string
	Port        int
}

// BuildStreamableHTTPHandler builds the hardened HTTP handler chain for an MCP
// server on a private http.ServeMux (Origin/CORS -> Auth -> /mcp).
func BuildStreamableHTTPHandler(s *server.MCPServer, authCfg *AuthConfig, originPolicy *OriginPolicy) http.Handler {
	mux := http.NewServeMux()
	mux.Handle("/mcp", server.NewStreamableHTTPServer(s))
	return originPolicy.Middleware(authCfg.Middleware(mux))
}

// BuildSSEHandler builds the hardened SSE handler chain (Origin/CORS -> Auth -> SSE).
func BuildSSEHandler(s *server.MCPServer, baseURL string, authCfg *AuthConfig, originPolicy *OriginPolicy) http.Handler {
	sseServer := server.NewSSEServer(s, server.WithBaseURL(strings.TrimRight(baseURL, "/")))
	return originPolicy.Middleware(authCfg.Middleware(sseServer))
}

// ServeMCP starts s using the requested transport ("stdio", "http", or "sse"),
// recording the active transport for input-boundary checks and enforcing
// application-layer OIDC auth, Origin allowlisting, and HTTP server timeouts
// on all network transports.
func ServeMCP(s *server.MCPServer, opts ServeOptions) error {
	transport := strings.ToLower(strings.TrimSpace(opts.Transport))
	if transport == "" {
		transport = "stdio"
	}
	SetActiveTransport(transport)

	switch transport {
	case "stdio":
		log.Printf("Starting %s MCP Server (Version: %s, Transport: stdio)", opts.ServiceName, opts.Version)
		if err := server.ServeStdio(s); err != nil {
			return fmt.Errorf("STDIO server error: %w", err)
		}
		return nil

	case "http":
		authCfg, err := NewAuthConfigFromEnv()
		if err != nil {
			return fmt.Errorf("refusing to start HTTP server: %w", err)
		}
		originPolicy, err := NewOriginPolicyFromEnv(authCfg.Bypass())
		if err != nil {
			return fmt.Errorf("refusing to start HTTP server: %w", err)
		}
		httpPort := DeterminePort("http", opts.Port)
		log.Printf("Starting %s MCP Server (Version: %s, Transport: http, Port: %d)", opts.ServiceName, opts.Version, httpPort)
		handler := BuildStreamableHTTPHandler(s, authCfg, originPolicy)
		srv := NewHTTPServer(fmt.Sprintf(":%d", httpPort), handler)
		if err := srv.ListenAndServe(); err != nil {
			return fmt.Errorf("HTTP server error: %w", err)
		}
		return nil

	case "sse":
		authCfg, err := NewAuthConfigFromEnv()
		if err != nil {
			return fmt.Errorf("refusing to start SSE server: %w", err)
		}
		originPolicy, err := NewOriginPolicyFromEnv(authCfg.Bypass())
		if err != nil {
			return fmt.Errorf("refusing to start SSE server: %w", err)
		}
		ssePort := DeterminePort("sse", opts.Port)
		baseURL := strings.TrimSpace(GetEnv(EnvSSEBaseURL, fmt.Sprintf("http://localhost:%d", ssePort)))
		log.Printf("Starting %s MCP Server (Version: %s, Transport: sse, Port: %d, BaseURL: %s)", opts.ServiceName, opts.Version, ssePort, baseURL)
		handler := BuildSSEHandler(s, baseURL, authCfg, originPolicy)
		srv := NewHTTPServer(fmt.Sprintf(":%d", ssePort), handler)
		if err := srv.ListenAndServe(); err != nil {
			return fmt.Errorf("SSE server error: %w", err)
		}
		return nil

	default:
		return fmt.Errorf("unsupported transport type %q: expected 'stdio', 'http', or 'sse'", opts.Transport)
	}
}
