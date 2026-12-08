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
	"bytes"
	"context"
	"encoding/json"
	"fmt"
	"io"
	"log"
	"net/http"
	"strconv"
	"strings"
	"time"

	interactions "github.com/ghchinoy/cloud-interactions-go"
	"golang.org/x/oauth2"
	"golang.org/x/oauth2/google"
)

// DefaultInteractionsAPIRevision is the Vertex Interactions API revision pinned by
// the suite. It localizes Pre-GA wire drift to a single constant (design §4/§7,
// Open Question Q4) and is sent via the "Api-Revision" header. It intentionally
// matches interactions.DefaultAPIRevision in the adopted client library; we set it
// explicitly so a future library default change cannot silently move our wire.
const DefaultInteractionsAPIRevision = "2026-05-20"

// interactionsScope is the OAuth scope required for Vertex AI calls.
const interactionsScope = "https://www.googleapis.com/auth/cloud-platform"

// interactionsRequestTimeout bounds a single synchronous interaction call. Omni
// video generation is observed at ~20-30s; the ceiling mirrors the library's own
// default and guards against a hung Pre-GA backend.
const interactionsRequestTimeout = 10 * time.Minute

// InteractionsClient is the small seam behind which the concrete Interactions API
// transport lives. Servers and GenerateOmniVideo depend on this interface and on
// the suite's own request/response types (below), never on the transport package,
// so the concrete implementation can be swapped later — from the currently adopted
// github.com/ghchinoy/cloud-interactions-go to the future official Go GenAI SDK
// Interactions surface — without touching callers (design §3 hybrid / §7.1).
type InteractionsClient interface {
	// Create performs a synchronous interaction POST to
	// .../locations/global/interactions and returns the decoded response.
	Create(ctx context.Context, req *InteractionRequest) (*InteractionResponse, error)
}

// InteractionRequest models the Vertex Interactions request envelope.
type InteractionRequest struct {
	Model                 string `json:"model"`
	PreviousInteractionID string `json:"previous_interaction_id,omitempty"`
	// ResponseModalities MUST be lowercase on the live wire, e.g. ["text","video"]
	// (findings §3). Callers are responsible for lowercasing.
	ResponseModalities []string    `json:"response_modalities,omitempty"`
	ResponseFormat     any         `json:"response_format,omitempty"`
	Input              []InputItem `json:"input"`
	Store              bool        `json:"store"`
	// GenerationConfig carries sampling controls (temperature/top_p), thinking
	// controls, and explicit video/image task configs.
	GenerationConfig *GenerationConfig `json:"generation_config,omitempty"`
	// Tools lists enabled model tools (e.g. google_search with web_search/image_search).
	Tools []InteractionTool `json:"tools,omitempty"`
}

// InteractionTool models an entry in InteractionRequest.Tools (e.g. google_search).
type InteractionTool struct {
	Type        string   `json:"type"`
	SearchTypes []string `json:"search_types,omitempty"`
}

// TextResponseFormat requests companion text output in response_format.
type TextResponseFormat struct {
	Type string `json:"type"`
}

// ImageResponseFormat models an entry in the Interactions API response_format
// array for image output (e.g. Nano Banana 3).
type ImageResponseFormat struct {
	Type        string `json:"type"`
	MimeType    string `json:"mime_type,omitempty"`
	AspectRatio string `json:"aspect_ratio,omitempty"`
	ImageSize   string `json:"image_size,omitempty"`
	Background  string `json:"background,omitempty"`
	Delivery    string `json:"delivery,omitempty"`
	GCSURI      string `json:"gcs_uri,omitempty"`
}

// OmniVideoResponseFormat models an entry in the Interactions API response_format
// array for Omni video output (e.g. [{"type":"video","resolution":"720p"}]).
type OmniVideoResponseFormat struct {
	Type        string `json:"type"`
	Resolution  string `json:"resolution,omitempty"`
	AspectRatio string `json:"aspect_ratio,omitempty"`
	Duration    string `json:"duration,omitempty"`
}

// GenerationConfig models the subset of generation_config the suite sends. Fields
// are pointers so an unset value is omitted from the wire entirely (the endpoint
// rejects unknown fields, so we only send what it accepts — e.g. candidate_count
// is deliberately NOT modeled because the endpoint rejects it, findings/p2a).
type GenerationConfig struct {
	Temperature       *float32 `json:"temperature,omitempty"`
	TopP              *float32 `json:"top_p,omitempty"`
	ThinkingLevel     string   `json:"thinking_level,omitempty"`
	ThinkingSummaries string   `json:"thinking_summaries,omitempty"`
	// VideoConfig selects an explicit Omni video task (extend/upscale). The
	// adopted client library has no video_config field, so requests carrying it
	// take the raw transport path (see libInteractionsClient.Create).
	VideoConfig *VideoConfig `json:"video_config,omitempty"`
	// ImageConfig carries image-specific Interactions API controls (task,
	// custom WIDTHxHEIGHT image_size, person_generation, prominent_people).
	ImageConfig *InteractionImageConfig `json:"image_config,omitempty"`
}

// InteractionImageConfig models generation_config.image_config on the
// Interactions API (e.g. task="upscale" or "svg_layering", custom image_size).
type InteractionImageConfig struct {
	Task             string `json:"task,omitempty"`
	AspectRatio      string `json:"aspect_ratio,omitempty"`
	ImageSize        string `json:"image_size,omitempty"`
	PersonGeneration string `json:"person_generation,omitempty"`
	ProminentPeople  string `json:"prominent_people,omitempty"`
}

// VideoConfig models generation_config.video_config. Task is optional for the
// inferred modes (text/image/reference/edit) and is sent only for extend/upscale.
type VideoConfig struct {
	Task string `json:"task,omitempty"`
}

// InputItem is one entry in an interaction's input array. For Omni the shape is
// {type:"user_input", content:[Part...]}. Flat text inputs (type/text) are also
// supported for the Lyria-style input shape.
type InputItem struct {
	Type    string `json:"type"`
	Content []Part `json:"content,omitempty"`
	Text    string `json:"text,omitempty"`
}

// PartAnnotation models an entry in Part.Annotations (e.g. binary mask editing:
// {"type": "image_metadata", "reference_type": "base_image" | "mask"}).
type PartAnnotation struct {
	Type          string `json:"type"`
	ReferenceType string `json:"reference_type,omitempty"`
}

// Part is a single content part in an input or output. It carries either text or
// media (base64 data or a gs:// URI), plus optional annotations (e.g. mask metadata).
type Part struct {
	Type        string           `json:"type"`
	Text        string           `json:"text,omitempty"`
	MimeType    string           `json:"mime_type,omitempty"`
	Data        string           `json:"data,omitempty"`
	URI         string           `json:"uri,omitempty"`
	Annotations []PartAnnotation `json:"annotations,omitempty"`
}

// InteractionResponse models the Vertex Interactions response in the suite's own
// vocabulary. It is populated by translating the adopted library's response type
// (fromLibResponse) and is tolerant of the observed live drift (findings §3):
// results may arrive in steps[] (Omni) or outputs[] (Lyria).
type InteractionResponse struct {
	ID      string            `json:"id"`
	Object  string            `json:"object"`
	Status  string            `json:"status"`
	Role    string            `json:"role"`
	Steps   []Step            `json:"steps"`
	Outputs []Step            `json:"outputs"`
	Usage   *InteractionUsage `json:"usage,omitempty"`
	Error   *InteractionError `json:"error,omitempty"`
	// Errors is the plural diagnostics list the API attaches to a failed
	// interaction (status "failed"), e.g. [{"message":"...","code":"invalid_request"}].
	// The adopted library does not model it, so the transport captures it from the
	// raw body (see failureCapturingTransport).
	Errors []InteractionError `json:"errors,omitempty"`

	// SherlogLink is populated from the x-goog-sherlog-link response header. It is
	// not part of the JSON body. Since cloud-interactions-go v0.2.0 the adopted
	// library surfaces this header on the non-streaming Create path
	// (interactions.InteractionResponse.SherlogLink), and fromLibResponse copies it
	// through, so it is populated on Create.
	SherlogLink string `json:"-"`
}

// Step is one entry in steps[]/outputs[]. For Omni it wraps nested content parts
// (type:"model_output", content:[Part...]) or a thought (type:"thought"). It also
// carries flat media fields so a Lyria-style flat outputs[] part
// ({type:"audio", mime_type, data}) is not silently dropped.
type Step struct {
	Type    string `json:"type"`
	Content []Part `json:"content,omitempty"`
	Text    string `json:"text,omitempty"`

	// Flat media fields (Lyria-style outputs[]).
	MimeType string `json:"mime_type,omitempty"`
	Data     string `json:"data,omitempty"`
}

// InteractionUsage models token usage; extra fields on the wire are ignored.
type InteractionUsage struct {
	TotalTokens        int `json:"total_tokens,omitempty"`
	InputTokens        int `json:"total_input_tokens,omitempty"`
	OutputTokens       int `json:"total_output_tokens,omitempty"`
	TotalThoughtTokens int `json:"total_thought_tokens,omitempty"`
}

// InteractionError models a structured error object if the API returns one. The
// wire "code" is a string on failed interactions (e.g. "invalid_request") but a
// number in some error bodies, so UnmarshalJSON accepts either.
type InteractionError struct {
	Code    string `json:"code,omitempty"`
	Status  string `json:"status,omitempty"`
	Message string `json:"message,omitempty"`
}

// UnmarshalJSON decodes an error object whose "code" may be a string or a number.
func (e *InteractionError) UnmarshalJSON(data []byte) error {
	var raw struct {
		Code    json.RawMessage `json:"code"`
		Status  string          `json:"status"`
		Message string          `json:"message"`
	}
	if err := json.Unmarshal(data, &raw); err != nil {
		return err
	}
	e.Status, e.Message, e.Code = raw.Status, raw.Message, ""
	if len(raw.Code) > 0 && string(raw.Code) != "null" {
		var s string
		if err := json.Unmarshal(raw.Code, &s); err == nil {
			e.Code = s
		} else {
			e.Code = strings.TrimSpace(string(raw.Code))
		}
	}
	return nil
}

// failureDetail joins the messages of the singular Error and the plural Errors
// into one human-readable string ("" when the response carries none).
func (r *InteractionResponse) failureDetail() string {
	var parts []string
	add := func(e InteractionError) {
		if e.Message == "" {
			return
		}
		s := e.Message
		if e.Code != "" {
			s += " (code: " + e.Code + ")"
		}
		parts = append(parts, s)
	}
	if r.Error != nil {
		add(*r.Error)
	}
	for _, e := range r.Errors {
		add(e)
	}
	return strings.Join(parts, "; ")
}

// failureSinkKey carries a *failureSink in a request context so the
// failureCapturingTransport can hand the raw body's "errors" back to Create.
type failureSinkKey struct{}

// failureSink receives the plural "errors" list observed on a response body.
type failureSink struct {
	errs []InteractionError
}

// failureCapturingTransport wraps an http.RoundTripper and, for requests whose
// context carries a failureSink, records the plural "errors" array from a
// successful (2xx) response body. The adopted cloud-interactions-go library drops
// that field when it decodes the body, which turned failed interactions into a
// misleading "no video output found". The body is buffered and restored, so the
// library still sees it unchanged. Remove together with the library transport.
type failureCapturingTransport struct {
	base http.RoundTripper
}

func (t *failureCapturingTransport) RoundTrip(req *http.Request) (*http.Response, error) {
	resp, err := t.base.RoundTrip(req)
	if err != nil || resp == nil || resp.StatusCode >= 400 {
		return resp, err
	}
	sink, _ := req.Context().Value(failureSinkKey{}).(*failureSink)
	if sink == nil {
		return resp, nil
	}
	body, readErr := io.ReadAll(resp.Body)
	_ = resp.Body.Close()
	if readErr != nil {
		return nil, readErr
	}
	resp.Body = io.NopCloser(bytes.NewReader(body))
	// Cheap pre-check so large base64 video bodies are not parsed twice.
	if bytes.Contains(body, []byte(`"errors"`)) {
		var probe struct {
			Errors []InteractionError `json:"errors"`
		}
		if json.Unmarshal(body, &probe) == nil {
			sink.errs = probe.Errors
		}
	}
	return resp, nil
}

// newLibInteractionsClient wraps the library client's HTTP transport with the
// failure-capturing transport. A nil HTTPClient falls back to the default client.
func newLibInteractionsClient(inner *interactions.Client) *libInteractionsClient {
	hc := inner.HTTPClient
	if hc == nil {
		hc = &http.Client{Timeout: interactionsRequestTimeout}
	}
	base := hc.Transport
	if base == nil {
		base = http.DefaultTransport
	}
	wrapped := *hc
	wrapped.Transport = &failureCapturingTransport{base: base}
	inner.HTTPClient = &wrapped
	return &libInteractionsClient{inner: inner}
}

// libInteractionsClient is the concrete transport, backed by the adopted
// github.com/ghchinoy/cloud-interactions-go client. It lives entirely behind the
// InteractionsClient seam: it translates the suite's request/response types to and
// from the library's types so callers never import the library directly.
type libInteractionsClient struct {
	inner *interactions.Client
}

// NewInteractionsClient builds an Interactions client from the suite Config,
// backed by the adopted client library. Auth is ADC (google.FindDefaultCredentials)
// wrapped in an auto-refreshing oauth2 *http.Client that is injected as the
// library's HTTPClient — the library then sets x-goog-user-project and the pinned
// Api-Revision header on every request. The location is hard-pinned to "global"
// because the Interactions models are global-only (design §4).
func NewInteractionsClient(ctx context.Context, cfg *Config) (InteractionsClient, error) {
	if cfg == nil {
		return nil, fmt.Errorf("interactions: nil config")
	}
	if cfg.ProjectID == "" {
		return nil, fmt.Errorf("interactions: ProjectID is required")
	}

	creds, err := google.FindDefaultCredentials(ctx, interactionsScope)
	if err != nil {
		return nil, fmt.Errorf("interactions: failed to get default credentials (is ADC configured?): %w", err)
	}

	endpoint := "aiplatform.googleapis.com"
	if cfg.ApiEndpoint != "" {
		endpoint = cfg.ApiEndpoint
	}
	baseURL := fmt.Sprintf("https://%s/v1beta1/projects/%s/locations/global/interactions", endpoint, cfg.ProjectID)

	// ADC -> oauth2 auto-refreshing http.Client, injected as the library transport.
	httpClient := oauth2.NewClient(ctx, creds.TokenSource)
	httpClient.Timeout = interactionsRequestTimeout

	client := interactions.NewClient(baseURL)
	client.HTTPClient = httpClient
	client.WithUserProject(cfg.ProjectID)
	// The library already defaults Api-Revision to 2026-05-20; pin it explicitly so
	// the load-bearing header is guaranteed regardless of a future library default.
	client.WithAPIRevision(DefaultInteractionsAPIRevision)

	return newLibInteractionsClient(client), nil
}

// Create translates the request into the library's type, performs a synchronous
// interaction POST via the library, and translates the response back. Any 4xx/5xx
// body is surfaced verbatim by the library so preview-access / quota errors remain
// legible (design §4).
func (c *libInteractionsClient) Create(ctx context.Context, req *InteractionRequest) (*InteractionResponse, error) {
	// The sink lets failureCapturingTransport return the plural "errors" array the
	// library drops while decoding (a no-op if the transport is not installed).
	sink := &failureSink{}
	ctx = context.WithValue(ctx, failureSinkKey{}, sink)

	var resp *InteractionResponse
	if needsRawCreate(req) {
		// The adopted cloud-interactions-go v0.2.1 library does not serialize
		// video_config, image_config, thinking_level, previous_interaction_id,
		// tools, or part annotations; those requests use the raw HTTP path below.
		raw, err := c.createRaw(ctx, req)
		if err != nil {
			return nil, fmt.Errorf("interactions: create failed: %w", err)
		}
		resp = raw
	} else {
		libResp, err := c.inner.Create(ctx, toLibRequest(req))
		if err != nil {
			return nil, fmt.Errorf("interactions: create failed: %w", err)
		}
		resp = fromLibResponse(libResp)
	}
	if len(resp.Errors) == 0 {
		resp.Errors = sink.errs
	}

	// A singular error is always fatal. The plural errors list is diagnostic on a
	// completed interaction (the video may still be present), so it only fails the
	// call when the interaction did not complete.
	detail := resp.failureDetail()
	singular := resp.Error != nil && resp.Error.Message != ""
	notCompleted := resp.Status != "" && resp.Status != "completed"
	if detail != "" && (singular || notCompleted) {
		if notCompleted {
			detail += fmt.Sprintf(" (interaction status: %s)", resp.Status)
		}
		return resp, fmt.Errorf("interactions API returned error: %s", detail)
	}
	switch resp.Status {
	case "failed", "cancelled", "incomplete", "budget_exceeded":
		return resp, fmt.Errorf("interactions API returned error: interaction ended with status %q and no error details", resp.Status)
	}
	log.Printf("Interactions API call completed: status=%q steps=%d outputs=%d", resp.Status, len(resp.Steps), len(resp.Outputs))
	return resp, nil
}

// needsRawCreate reports whether req carries fields that cloud-interactions-go
// v0.2.1 cannot serialize via toLibRequest and therefore must use createRaw.
func needsRawCreate(req *InteractionRequest) bool {
	if req == nil {
		return false
	}
	if req.PreviousInteractionID != "" || len(req.Tools) > 0 {
		return true
	}
	if req.GenerationConfig != nil {
		gc := req.GenerationConfig
		if gc.VideoConfig != nil || gc.ImageConfig != nil || gc.ThinkingLevel != "" || gc.ThinkingSummaries != "" {
			return true
		}
	}
	for _, in := range req.Input {
		for _, p := range in.Content {
			if len(p.Annotations) > 0 {
				return true
			}
		}
	}
	return false
}

// createRaw POSTs the suite's own request JSON (which, unlike the library's
// request type, carries generation_config.video_config) using the library
// client's endpoint, authenticated HTTP client, and load-bearing headers
// (x-goog-user-project, Api-Revision). Error bodies are surfaced verbatim in the
// same "API error (status N): body" form as the library path.
func (c *libInteractionsClient) createRaw(ctx context.Context, req *InteractionRequest) (*InteractionResponse, error) {
	data, err := json.Marshal(req)
	if err != nil {
		return nil, fmt.Errorf("failed to marshal request: %w", err)
	}
	httpReq, err := http.NewRequestWithContext(ctx, http.MethodPost, c.inner.BaseURL, bytes.NewReader(data))
	if err != nil {
		return nil, fmt.Errorf("failed to create request: %w", err)
	}
	httpReq.Header.Set("Content-Type", "application/json")
	if c.inner.UserProject != "" {
		httpReq.Header.Set("x-goog-user-project", c.inner.UserProject)
	}
	if c.inner.APIRevision != "" {
		httpReq.Header.Set("Api-Revision", c.inner.APIRevision)
	}

	httpResp, err := c.inner.HTTPClient.Do(httpReq)
	if err != nil {
		return nil, fmt.Errorf("request failed: %w", err)
	}
	defer func() { _ = httpResp.Body.Close() }()
	body, err := io.ReadAll(httpResp.Body)
	if err != nil {
		return nil, fmt.Errorf("failed to read response: %w", err)
	}
	if httpResp.StatusCode >= 400 {
		return nil, fmt.Errorf("API error (status %d): %s", httpResp.StatusCode, string(body))
	}
	resp, err := decodeInteractionResponse(body)
	if err != nil {
		return nil, err
	}
	resp.SherlogLink = httpResp.Header.Get("X-Goog-Sherlog-Link")
	return resp, nil
}

// toLibRequest translates the suite's InteractionRequest into the library's type.
// The Input is rendered as []interactions.Content (the shape the API expects for
// structured multi-part input), and Store is sent explicitly (including false).
func toLibRequest(req *InteractionRequest) *interactions.InteractionRequest {
	contents := make([]interactions.Content, 0, len(req.Input))
	for _, in := range req.Input {
		c := interactions.Content{Type: in.Type, Text: in.Text}
		for _, p := range in.Content {
			c.Content = append(c.Content, interactions.Part{
				Type:     p.Type,
				Text:     p.Text,
				MimeType: p.MimeType,
				Data:     p.Data,
				URI:      p.URI,
			})
		}
		contents = append(contents, c)
	}

	store := req.Store
	libReq := &interactions.InteractionRequest{
		Model:              req.Model,
		ResponseModalities: req.ResponseModalities,
		ResponseFormat:     req.ResponseFormat,
		Input:              contents,
		Store:              &store,
	}
	if req.GenerationConfig != nil {
		libReq.GenerationConfig = &interactions.GenerationConfig{
			Temperature: req.GenerationConfig.Temperature,
			TopP:        req.GenerationConfig.TopP,
		}
	}
	return libReq
}

// fromLibResponse translates the library's response type into the suite's own
// InteractionResponse. It tolerates the observed live drift: results may arrive in
// steps[] or outputs[]. The library drops the wire's created/updated timestamps
// (it expects create_time/update_time) — a v0.2.0 lib gap we do not depend on.
func fromLibResponse(resp *interactions.InteractionResponse) *InteractionResponse {
	if resp == nil {
		return &InteractionResponse{}
	}

	out := &InteractionResponse{
		ID:          resp.ID,
		Object:      resp.Object,
		Status:      resp.Status,
		Steps:       fromLibContents(resp.Steps),
		Outputs:     fromLibContents(resp.Outputs),
		SherlogLink: resp.SherlogLink,
	}
	if resp.Usage != nil {
		out.Usage = &InteractionUsage{
			TotalTokens:        resp.Usage.TotalTokens,
			InputTokens:        resp.Usage.TotalInputTokens,
			OutputTokens:       resp.Usage.TotalOutputTokens,
			TotalThoughtTokens: resp.Usage.TotalThoughtTokens,
		}
	}
	if resp.Error != nil {
		out.Error = &InteractionError{
			Status:  resp.Error.Status,
			Message: resp.Error.Message,
		}
		if resp.Error.Code != 0 {
			out.Error.Code = strconv.Itoa(resp.Error.Code)
		}
	}
	return out
}

// fromLibContents maps a slice of library Content (a step/output entry) into the
// suite's Step slice, copying nested content parts as well as the flat media
// fields (MimeType/Data) the library exposes since v0.2.0 for Lyria-style flat
// outputs[]/steps[]. Thought steps carry no parts; they are preserved by Type so
// GenerateOmniVideo can count them.
func fromLibContents(in []interactions.Content) []Step {
	if in == nil {
		return nil
	}
	steps := make([]Step, 0, len(in))
	for _, c := range in {
		s := Step{Type: c.Type, Text: c.Text, MimeType: c.MimeType, Data: c.Data}
		for _, p := range c.Content {
			s.Content = append(s.Content, Part{
				Type:     p.Type,
				Text:     p.Text,
				MimeType: p.MimeType,
				Data:     p.Data,
				URI:      p.URI,
			})
		}
		steps = append(steps, s)
	}
	return steps
}

// decodeInteractionResponse unmarshals a raw Interactions response body into the
// suite's InteractionResponse, ignoring unknown fields (the default encoding/json
// behavior) so Pre-GA wire drift is non-fatal. The production Create path decodes
// via the adopted library and translates with fromLibResponse; this helper exists
// for tests that exercise the suite's own mapping directly against captured wire.
func decodeInteractionResponse(body []byte) (*InteractionResponse, error) {
	var interaction InteractionResponse
	if err := json.Unmarshal(body, &interaction); err != nil {
		return nil, fmt.Errorf("interactions: failed to parse JSON response: %w", err)
	}
	return &interaction, nil
}
