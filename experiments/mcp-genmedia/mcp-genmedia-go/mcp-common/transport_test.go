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
	"context"
	"errors"
	"net/http"
	"net/http/httptest"
	"testing"
	"time"

	"github.com/mark3labs/mcp-go/server"
	"google.golang.org/api/idtoken"
)

const testAuthAudience = "https://mcp-genmedia-xyz.a.run.app"

func reachHandler(reached *bool) http.Handler {
	return http.HandlerFunc(func(w http.ResponseWriter, _ *http.Request) {
		*reached = true
		w.WriteHeader(http.StatusOK)
		_, _ = w.Write([]byte("reached"))
	})
}

func fakeTokenValidator(email string, emailVerified bool) TokenValidator {
	return func(_ context.Context, token, audience string) (*idtoken.Payload, error) {
		if audience != testAuthAudience {
			return nil, errors.New("unexpected audience")
		}
		if token != "good-token" {
			return nil, errors.New("invalid signature")
		}
		return &idtoken.Payload{
			Audience: audience,
			Claims: map[string]any{
				"email":          email,
				"email_verified": emailVerified,
			},
		}, nil
	}
}

func TestAuthMiddlewareFailsClosed(t *testing.T) {
	ac := &AuthConfig{
		audience: testAuthAudience,
		validate: fakeTokenValidator("caller@project.iam.gserviceaccount.com", true),
	}

	cases := []struct {
		name        string
		header      string
		wantStatus  int
		wantReached bool
	}{
		{"no_authorization_header", "", http.StatusUnauthorized, false},
		{"malformed_header", "token good-token", http.StatusUnauthorized, false},
		{"empty_bearer", "Bearer ", http.StatusUnauthorized, false},
		{"invalid_token", "Bearer forged-token", http.StatusUnauthorized, false},
		{"valid_token", "Bearer good-token", http.StatusOK, true},
	}

	for _, tc := range cases {
		t.Run(tc.name, func(t *testing.T) {
			var reached bool
			h := ac.Middleware(reachHandler(&reached))

			req := httptest.NewRequest(http.MethodPost, "/mcp", nil)
			if tc.header != "" {
				req.Header.Set("Authorization", tc.header)
			}
			rr := httptest.NewRecorder()
			h.ServeHTTP(rr, req)

			if rr.Code != tc.wantStatus {
				t.Errorf("status = %d, want %d (body: %q)", rr.Code, tc.wantStatus, rr.Body.String())
			}
			if reached != tc.wantReached {
				t.Errorf("handler reached = %v, want %v", reached, tc.wantReached)
			}
		})
	}
}

func TestAuthMiddlewareAllowlistAndEmailVerified(t *testing.T) {
	allowed := parseAllowedEmails("allowed@project.iam.gserviceaccount.com")

	t.Run("verified allowed caller passes", func(t *testing.T) {
		ac := &AuthConfig{
			audience:      testAuthAudience,
			allowedEmails: allowed,
			validate:      fakeTokenValidator("allowed@project.iam.gserviceaccount.com", true),
		}
		var reached bool
		req := httptest.NewRequest(http.MethodPost, "/mcp", nil)
		req.Header.Set("Authorization", "Bearer good-token")
		rr := httptest.NewRecorder()
		ac.Middleware(reachHandler(&reached)).ServeHTTP(rr, req)
		if rr.Code != http.StatusOK || !reached {
			t.Fatalf("status=%d reached=%v, want 200/true", rr.Code, reached)
		}
	})

	t.Run("unverified email rejected even when email matches allowlist", func(t *testing.T) {
		ac := &AuthConfig{
			audience:      testAuthAudience,
			allowedEmails: allowed,
			validate:      fakeTokenValidator("allowed@project.iam.gserviceaccount.com", false),
		}
		var reached bool
		req := httptest.NewRequest(http.MethodPost, "/mcp", nil)
		req.Header.Set("Authorization", "Bearer good-token")
		rr := httptest.NewRecorder()
		ac.Middleware(reachHandler(&reached)).ServeHTTP(rr, req)
		if rr.Code != http.StatusForbidden || reached {
			t.Fatalf("status=%d reached=%v, want 403/false", rr.Code, reached)
		}
	})

	t.Run("verified disallowed caller rejected", func(t *testing.T) {
		ac := &AuthConfig{
			audience:      testAuthAudience,
			allowedEmails: allowed,
			validate:      fakeTokenValidator("stranger@evil.example.com", true),
		}
		var reached bool
		req := httptest.NewRequest(http.MethodPost, "/mcp", nil)
		req.Header.Set("Authorization", "Bearer good-token")
		rr := httptest.NewRecorder()
		ac.Middleware(reachHandler(&reached)).ServeHTTP(rr, req)
		if rr.Code != http.StatusForbidden || reached {
			t.Fatalf("status=%d reached=%v, want 403/false", rr.Code, reached)
		}
	})
}

func TestNewAuthConfigFromEnv(t *testing.T) {
	t.Run("fails closed when unset", func(t *testing.T) {
		t.Setenv(EnvAuthLocalBypass, "")
		t.Setenv(EnvAuthAudience, "")
		t.Setenv(EnvAuthAllowedSAs, "")
		if _, err := NewAuthConfigFromEnv(); err == nil {
			t.Fatal("expected error when neither audience nor bypass is set")
		}
	})

	t.Run("local bypass", func(t *testing.T) {
		t.Setenv(EnvAuthLocalBypass, "true")
		t.Setenv(EnvAuthAudience, "")
		ac, err := NewAuthConfigFromEnv()
		if err != nil {
			t.Fatalf("unexpected error: %v", err)
		}
		if !ac.Bypass() {
			t.Fatal("expected bypass=true")
		}
	})

	t.Run("configured audience", func(t *testing.T) {
		t.Setenv(EnvAuthLocalBypass, "")
		t.Setenv(EnvAuthAudience, testAuthAudience)
		ac, err := NewAuthConfigFromEnv()
		if err != nil {
			t.Fatalf("unexpected error: %v", err)
		}
		if ac.Bypass() || ac.Audience() != testAuthAudience {
			t.Fatalf("bypass=%v audience=%q", ac.Bypass(), ac.Audience())
		}
	})
}

func TestOriginPolicy(t *testing.T) {
	t.Run("rejects wildcard in env", func(t *testing.T) {
		t.Setenv(EnvAllowedOrigins, "*")
		if _, err := NewOriginPolicyFromEnv(false); err == nil {
			t.Fatal("expected wildcard '*' to be rejected")
		}
	})

	t.Run("rejects cross-origin when unset and not local bypass", func(t *testing.T) {
		t.Setenv(EnvAllowedOrigins, "")
		op, err := NewOriginPolicyFromEnv(false)
		if err != nil {
			t.Fatalf("NewOriginPolicyFromEnv: %v", err)
		}
		var reached bool
		req := httptest.NewRequest(http.MethodPost, "/mcp", nil)
		req.Header.Set("Origin", "https://evil.example.com")
		rr := httptest.NewRecorder()
		op.Middleware(reachHandler(&reached)).ServeHTTP(rr, req)
		if rr.Code != http.StatusForbidden || reached {
			t.Fatalf("status=%d reached=%v, want 403/false", rr.Code, reached)
		}
	})

	t.Run("allows requests with no Origin header", func(t *testing.T) {
		t.Setenv(EnvAllowedOrigins, "")
		op, err := NewOriginPolicyFromEnv(false)
		if err != nil {
			t.Fatalf("NewOriginPolicyFromEnv: %v", err)
		}
		var reached bool
		req := httptest.NewRequest(http.MethodPost, "/mcp", nil)
		rr := httptest.NewRecorder()
		op.Middleware(reachHandler(&reached)).ServeHTTP(rr, req)
		if rr.Code != http.StatusOK || !reached {
			t.Fatalf("status=%d reached=%v, want 200/true", rr.Code, reached)
		}
	})

	t.Run("explicit allowlist sets CORS headers and handles OPTIONS preflight", func(t *testing.T) {
		t.Setenv(EnvAllowedOrigins, "https://app.example.com")
		op, err := NewOriginPolicyFromEnv(false)
		if err != nil {
			t.Fatalf("NewOriginPolicyFromEnv: %v", err)
		}
		var reached bool
		req := httptest.NewRequest(http.MethodOptions, "/mcp", nil)
		req.Header.Set("Origin", "https://app.example.com")
		rr := httptest.NewRecorder()
		op.Middleware(reachHandler(&reached)).ServeHTTP(rr, req)
		if rr.Code != http.StatusNoContent || reached {
			t.Fatalf("OPTIONS status=%d reached=%v, want 204/false", rr.Code, reached)
		}
		if got := rr.Header().Get("Access-Control-Allow-Origin"); got != "https://app.example.com" {
			t.Errorf("ACAO = %q, want https://app.example.com", got)
		}
		if got := rr.Header().Get("Access-Control-Allow-Credentials"); got != "true" {
			t.Errorf("ACAC = %q, want true", got)
		}
	})

	t.Run("local bypass allows loopback origins but rejects external origins", func(t *testing.T) {
		t.Setenv(EnvAllowedOrigins, "")
		op, err := NewOriginPolicyFromEnv(true)
		if err != nil {
			t.Fatalf("NewOriginPolicyFromEnv: %v", err)
		}
		if !op.IsAllowed("http://localhost:5173") {
			t.Error("expected http://localhost:5173 to be allowed in local bypass mode")
		}
		if !op.IsAllowed("http://127.0.0.1:8080") {
			t.Error("expected http://127.0.0.1:8080 to be allowed in local bypass mode")
		}
		if op.IsAllowed("https://attacker.example.com") {
			t.Error("expected external origin to be rejected even in local bypass mode")
		}
	})
}

func TestNewHTTPServerTimeouts(t *testing.T) {
	srv := NewHTTPServer(":8080", http.NotFoundHandler())
	if srv.ReadHeaderTimeout <= 0 || srv.ReadHeaderTimeout > 30*time.Second {
		t.Errorf("ReadHeaderTimeout = %v, want bounded positive duration", srv.ReadHeaderTimeout)
	}
	if srv.IdleTimeout <= 0 {
		t.Errorf("IdleTimeout = %v, want positive duration", srv.IdleTimeout)
	}
	if srv.MaxHeaderBytes <= 0 {
		t.Errorf("MaxHeaderBytes = %d, want positive limit", srv.MaxHeaderBytes)
	}
}

func TestBuildStreamableHTTPHandlerIsolationAndAuth(t *testing.T) {
	mcpSrv := server.NewMCPServer("test", "0.0.1")
	ac := &AuthConfig{
		audience: testAuthAudience,
		validate: fakeTokenValidator("caller@project.iam.gserviceaccount.com", true),
	}
	t.Setenv(EnvAllowedOrigins, "https://trusted.example.com")
	op, err := NewOriginPolicyFromEnv(false)
	if err != nil {
		t.Fatalf("NewOriginPolicyFromEnv: %v", err)
	}

	h := BuildStreamableHTTPHandler(mcpSrv, ac, op)

	// Unauthenticated POST /mcp must fail with 401.
	rr := httptest.NewRecorder()
	h.ServeHTTP(rr, httptest.NewRequest(http.MethodPost, "/mcp", nil))
	if rr.Code != http.StatusUnauthorized {
		t.Errorf("unauthenticated /mcp status = %d, want 401", rr.Code)
	}

	// Disallowed Origin must fail with 403 before auth.
	req := httptest.NewRequest(http.MethodPost, "/mcp", nil)
	req.Header.Set("Origin", "https://evil.example.com")
	rr2 := httptest.NewRecorder()
	h.ServeHTTP(rr2, req)
	if rr2.Code != http.StatusForbidden {
		t.Errorf("disallowed origin status = %d, want 403", rr2.Code)
	}
}

func TestServeMCPFailsClosedWithoutAuthOnNetworkTransports(t *testing.T) {
	t.Setenv(EnvAuthLocalBypass, "")
	t.Setenv(EnvAuthAudience, "")
	t.Cleanup(func() { SetActiveTransport("stdio") })

	mcpSrv := server.NewMCPServer("test", "0.0.1")
	for _, tr := range []string{"http", "sse"} {
		if err := ServeMCP(mcpSrv, ServeOptions{ServiceName: "test", Version: "0.0.1", Transport: tr}); err == nil {
			t.Errorf("ServeMCP(%q) without auth expected error, got nil", tr)
		}
	}
}
