package features

import (
	"bytes"
	"context"
	"database/sql"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net/http"
	"net/url"
	"regexp"
	"strings"
	"time"

	"app/internal/core"
)

// Ask answers a question from the lessons: search finds the best few, and a
// language model answers from them alone, citing them as [n]. Two kinds of
// provider work: Anthropic's Messages API, and any OpenAI-compatible chat
// completions server (OpenAI itself, or a local llama.cpp, Ollama or vLLM).

const (
	askTimeout       = 60 * time.Second
	askMaxResponse   = 1 << 20 // bytes read from the provider at most
	askSources       = 5
	askLessonChars   = 6000 // per lesson sent to the model, so the prompt stays small
	askMaxQuestion   = 2000
	askMaxTokens     = 4096
	anthropicURL     = "https://api.anthropic.com"
	anthropicVersion = "2026-10-21"
	// DefaultAnthropicModel is the model used when none is set: the current
	// default Claude model.
	DefaultAnthropicModel = "claude-opus-5-6"
)

// Provider names a kind of model API.
type Provider string

const (
	ProviderAnthropic Provider = "anthropic"
	ProviderOpenAI    Provider = "openai"
)

// AskConfig is the Ask settings in force: stored ones with the ASK_*
// environment variables laid over them.
type AskConfig struct {
	Provider Provider
	Model    string
	BaseURL  string
	APIKey   string
	FromEnv  bool // at least one ASK_* variable is set
}

// AskSettingsView is what GET and PUT /api/settings/ask answer. The key is
// never sent back, only whether one is set.
type AskSettingsView struct {
	Provider string `json:"provider"`
	Model    string `json:"model"`
	BaseURL  string `json:"base_url"`
	KeySet   bool   `json:"key_set"`
	FromEnv  bool   `json:"from_env"`
}

// The settings table keys for each Ask setting.
const (
	keyProvider = "ask_provider"
	keyModel    = "ask_model"
	keyBaseURL  = "ask_base_url"
	keyAPIKey   = "ask_api_key"
)

// resolveAskConfig lays the environment (getenv) over the stored settings.
// An empty provider means anthropic; an empty anthropic model means
// DefaultAnthropicModel.
func resolveAskConfig(stored map[string]string, getenv func(string) string) AskConfig {
	pick := func(envKey, storedKey string) (string, bool) {
		if v := getenv(envKey); v != "" {
			return v, true
		}
		return stored[storedKey], false
	}
	p, e1 := pick("ASK_PROVIDER", keyProvider)
	m, e2 := pick("ASK_MODEL", keyModel)
	b, e3 := pick("ASK_BASE_URL", keyBaseURL)
	k, e4 := pick("ASK_API_KEY", keyAPIKey)
	c := AskConfig{Provider: Provider(strings.ToLower(strings.TrimSpace(p))), Model: strings.TrimSpace(m),
		BaseURL: strings.TrimRight(strings.TrimSpace(b), "/"), APIKey: strings.TrimSpace(k), FromEnv: e1 || e2 || e3 || e4}
	if c.Provider == "" {
		c.Provider = ProviderAnthropic
	}
	if c.Provider == ProviderAnthropic && c.Model == "" {
		c.Model = DefaultAnthropicModel
	}
	return c
}

// askReady reports whether c is enough to ask: anthropic needs a key;
// openai needs a base URL and a model (a local server may need no key).
func askReady(c AskConfig) bool {
	switch c.Provider {
	case ProviderAnthropic:
		return c.APIKey != "" && c.Model != ""
	case ProviderOpenAI:
		return c.BaseURL != "" && c.Model != ""
	}
	return false
}

// settingsView returns c as the settings answer.
func settingsView(c AskConfig) AskSettingsView {
	return AskSettingsView{Provider: string(c.Provider), Model: c.Model, BaseURL: c.BaseURL, KeySet: c.APIKey != "", FromEnv: c.FromEnv}
}

// PostFunc sends body as a JSON POST to url with headers and returns the
// status and at most askMaxResponse bytes of the answer. Tests pass a fake.
type PostFunc func(ctx context.Context, url string, headers map[string]string, body []byte) (int, []byte, error)

// httpPost returns a PostFunc that uses client.
func httpPost(client *http.Client) PostFunc {
	return func(ctx context.Context, u string, headers map[string]string, body []byte) (int, []byte, error) {
		req, err := http.NewRequestWithContext(ctx, http.MethodPost, u, bytes.NewReader(body))
		if err != nil {
			return 0, nil, err
		}
		req.Header.Set("Content-Type", "application/json")
		for k, v := range headers {
			req.Header.Set(k, v)
		}
		res, err := client.Do(req)
		if err != nil {
			return 0, nil, err
		}
		defer res.Body.Close()
		out, err := io.ReadAll(io.LimitReader(res.Body, askMaxResponse+1))
		if err == nil && len(out) > askMaxResponse {
			err = errors.New("answer too large")
		}
		return res.StatusCode, out, err
	}
}

// AskError is a failed Ask. Kind is not_configured, provider or refused.
type AskError struct {
	Kind string
	Msg  string
}

func (e AskError) Error() string { return e.Msg }

// httpError returns e as the answer to send.
func (e AskError) httpError() error {
	if e.Kind == "not_configured" {
		return core.Fail(http.StatusBadRequest, "%s", e.Msg)
	}
	return core.Fail(http.StatusBadGateway, "%s", e.Msg)
}

var errNotConfigured = AskError{"not_configured", "Ask isn't set up: add an API key and model in Settings"}

// askSystemPrompt tells the model how to answer.
const askSystemPrompt = `You answer questions for a learner using a set of lessons from their tutorial app.
Answer concisely: a few sentences or a short list, in plain language.
Use only the lessons provided. Cite each lesson you use as [n], where n is the lesson's number.
If the lessons don't cover the question, say so in one sentence and suggest which lesson comes closest, if any. Don't answer from outside knowledge.`

// AskSource is a lesson an answer may cite; N is its citation number.
type AskSource struct {
	N       int    `json:"n"`
	Subject string `json:"subject"`
	Unit    string `json:"unit"`
	Lesson  string `json:"lesson"`
	Title   string `json:"title"`
}

// askLesson is a source with its text, for the prompt.
type askLesson struct {
	Source       AskSource
	SubjectTitle string
	UnitTitle    string
	Text         string
}

// askPrompt returns the user message: the numbered lessons, then the question.
func askPrompt(question string, lessons []askLesson) string {
	var b strings.Builder
	b.WriteString("<lessons>\n")
	for _, l := range lessons {
		text := []rune(l.Text)
		if len(text) > askLessonChars {
			text = append(text[:askLessonChars], '…')
		}
		fmt.Fprintf(&b, "<lesson n=\"%d\">\n%s › %s › %s\n\n%s\n</lesson>\n", l.Source.N, l.SubjectTitle, l.UnitTitle, l.Source.Title, string(text))
	}
	b.WriteString("</lessons>\n\nQuestion: ")
	b.WriteString(question)
	return b.String()
}

// modelSupportsFallbacks reports whether model takes server-side refusal
// fallbacks and the effort setting: the Claude 5.5 and later families.
func modelSupportsFallbacks(model string) bool {
	for _, p := range []string{"claude-fable-5-2", "claude-fable-5-1", "claude-opus-5-6", "claude-opus-5-5", "claude-opus-5", "claude-sonnet-5-6", "claude-sonnet-5-5"} {
		if model == p {
			return true
		}
	}
	return false
}

// providerRequest is one HTTP request to a provider.
type providerRequest struct {
	URL     string
	Headers map[string]string
	Body    []byte
}

// anthropicRequest builds a Messages API request. Effort is low because
// answers should be quick and short; models that refuse may fall back to
// another model on the server side.
func anthropicRequest(c AskConfig, system, prompt string) (providerRequest, error) {
	base := c.BaseURL
	if base == "" {
		base = anthropicURL
	}
	body := map[string]any{
		"model": c.Model, "max_tokens": askMaxTokens, "system": system,
		"messages": []map[string]any{{"role": "user", "content": prompt}},
	}
	headers := map[string]string{"x-api-key": c.APIKey, "anthropic-version": anthropicVersion}
	if modelSupportsFallbacks(c.Model) {
		body["output_config"] = map[string]any{"effort": "low"}
		body["fallbacks"] = "default"
		headers["anthropic-beta"] = "server-side-fallback-2026-07-01"
	}
	raw, err := json.Marshal(body)
	return providerRequest{URL: base + "/v1/messages", Headers: headers, Body: raw}, err
}

// openAIRequest builds a chat completions request.
func openAIRequest(c AskConfig, system, prompt string) (providerRequest, error) {
	body := map[string]any{"model": c.Model, "messages": []map[string]string{
		{"role": "system", "content": system}, {"role": "user", "content": prompt}}}
	headers := map[string]string{}
	if c.APIKey != "" {
		headers["Authorization"] = "Bearer " + c.APIKey
	}
	raw, err := json.Marshal(body)
	return providerRequest{URL: c.BaseURL + "/chat/completions", Headers: headers, Body: raw}, err
}

// statusMessage returns the short message for a provider's error status.
// The provider's own message is never passed on: some repeat the key.
func statusMessage(status int) string {
	switch {
	case status == 401 || status == 403:
		return fmt.Sprintf("The model provider refused the API key (HTTP %d). Check it in Settings", status)
	case status == 404:
		return "The model provider doesn't know this model or address (HTTP 404). Check them in Settings"
	case status == 429:
		return "The model provider is busy or the limit is reached (HTTP 429). Try again later"
	case status >= 500:
		return fmt.Sprintf("The model provider is having trouble (HTTP %d). Try again later", status)
	}
	return fmt.Sprintf("The model provider refused the request (HTTP %d)", status)
}

// parseAnthropic reads a Messages API answer: the text blocks joined.
// Thinking blocks are skipped.
func parseAnthropic(status int, body []byte) (string, error) {
	if status != http.StatusOK {
		return "", AskError{"provider", statusMessage(status)}
	}
	var res struct {
		StopReason string `json:"stop_reason"`
		Content    []struct {
			Type string `json:"type"`
			Text string `json:"text"`
		} `json:"content"`
	}
	if err := json.Unmarshal(body, &res); err != nil {
		return "", AskError{"provider", "The model provider sent an answer that couldn't be read"}
	}
	if res.StopReason == "refusal" {
		return "", AskError{"refused", "The model declined to answer this question"}
	}
	var parts []string
	for _, c := range res.Content {
		if c.Type == "text" && strings.TrimSpace(c.Text) != "" {
			parts = append(parts, strings.TrimSpace(c.Text))
		}
	}
	if len(parts) == 0 {
		return "", AskError{"provider", "The model sent an empty answer"}
	}
	return strings.Join(parts, "\n\n"), nil
}

// thinkTags matches the <think>…</think> reasoning some local models put
// before their answer.
var thinkTags = regexp.MustCompile(`(?s)<think>.*?</think>`)

// parseOpenAI reads a chat completions answer: the first choice's message,
// with any <think> section removed.
func parseOpenAI(status int, body []byte) (string, error) {
	if status != http.StatusOK {
		return "", AskError{"provider", statusMessage(status)}
	}
	var res struct {
		Choices []struct {
			Message struct {
				Content *string `json:"content"`
				Refusal *string `json:"refusal"`
			} `json:"message"`
		} `json:"choices"`
	}
	if err := json.Unmarshal(body, &res); err != nil || len(res.Choices) == 0 {
		return "", AskError{"provider", "The model provider sent an answer that couldn't be read"}
	}
	m := res.Choices[0].Message
	if m.Refusal != nil && *m.Refusal != "" {
		return "", AskError{"refused", "The model declined to answer this question"}
	}
	if m.Content == nil || strings.TrimSpace(thinkTags.ReplaceAllString(*m.Content, "")) == "" {
		return "", AskError{"provider", "The model sent an empty answer"}
	}
	return strings.TrimSpace(thinkTags.ReplaceAllString(*m.Content, "")), nil
}

// askModel asks the configured provider and returns its answer.
func askModel(ctx context.Context, post PostFunc, c AskConfig, prompt string) (string, error) {
	build, parse := anthropicRequest, parseAnthropic
	if c.Provider == ProviderOpenAI {
		build, parse = openAIRequest, parseOpenAI
	}
	req, err := build(c, askSystemPrompt, prompt)
	if err != nil {
		return "", err
	}
	ctx, cancel := context.WithTimeout(ctx, askTimeout)
	defer cancel()
	status, body, err := post(ctx, req.URL, req.Headers, req.Body)
	if err != nil {
		return "", AskError{"provider", "Couldn't reach the model provider. Check the address in Settings, or try again"}
	}
	return parse(status, body)
}

// AskAnswer is what POST /api/ask answers.
type AskAnswer struct {
	Answer  string      `json:"answer"`
	Sources []AskSource `json:"sources"`
}

// noCoverage is the answer when search finds no lessons at all, so the
// model isn't asked.
const noCoverage = "The lessons don't cover this yet."

func askRoutes(e env) []core.Route {
	return []core.Route{
		{Method: "POST", Path: "/api/ask", Access: core.Public, Handler: e.withSeed(askHandler)},
		{Method: "GET", Path: "/api/settings/ask", Access: core.Admin, Handler: e.bind(askSettingsGet)},
		{Method: "PUT", Path: "/api/settings/ask", Access: core.Admin, Handler: e.bind(askSettingsPut)},
	}
}

// askInput is the body of POST /api/ask.
type askInput struct {
	Question string `json:"question"`
	Subject  string `json:"subject"`
}

func askHandler(e env, a *core.App, w http.ResponseWriter, r *http.Request) error {
	if err := e.allow(a, r, NeedUser); err != nil {
		return err
	}
	var in askInput
	if err := core.Decode(w, r, &in); err != nil {
		return err
	}
	q := strings.TrimSpace(in.Question)
	if q == "" || len([]rune(q)) > askMaxQuestion {
		return core.Fail(http.StatusBadRequest, "Ask a question of up to %d characters", askMaxQuestion)
	}
	ctx := r.Context()
	stored, err := readSettings(ctx, a.DB)
	if err != nil {
		return err
	}
	cfg := resolveAskConfig(stored, e.Getenv)
	if !askReady(cfg) {
		return errNotConfigured.httpError()
	}
	lessons, err := askLessons(ctx, a.DB, q, in.Subject)
	if err != nil {
		return err
	}
	if len(lessons) == 0 {
		return core.JSON(w, AskAnswer{Answer: noCoverage, Sources: []AskSource{}})
	}
	answer, err := askModel(ctx, e.Post, cfg, askPrompt(q, lessons))
	var ae AskError
	if errors.As(err, &ae) {
		e.Logf("ask: %s: %s", ae.Kind, ae.Msg)
		return ae.httpError()
	}
	if err != nil {
		return err
	}
	sources := make([]AskSource, len(lessons))
	for i, l := range lessons {
		sources[i] = l.Source
	}
	return core.JSON(w, AskAnswer{Answer: answer, Sources: sources})
}

// askLessons returns the best askSources lessons for question, numbered
// from 1, with their text.
func askLessons(ctx context.Context, db querier, question, subject string) ([]askLesson, error) {
	hits, err := searchLessons(ctx, db, queryTerms(question), subject, askSources)
	if err != nil {
		return nil, err
	}
	out := make([]askLesson, 0, len(hits))
	for i, h := range hits {
		var blocks, quiz string
		err := db.QueryRowContext(ctx, "SELECT blocks, quiz FROM lessons WHERE subject_id = ? AND unit_id = ? AND id = ?",
			h.Subject, h.Unit, h.Lesson).Scan(&blocks, &quiz)
		if err != nil {
			return nil, err
		}
		out = append(out, askLesson{Source: AskSource{N: i + 1, Subject: h.Subject, Unit: h.Unit, Lesson: h.Lesson, Title: h.Title},
			SubjectTitle: h.SubjectTitle, UnitTitle: h.UnitTitle, Text: lessonBody(blocks, quiz)})
	}
	return out, nil
}

// readSettings returns the settings table as a map.
func readSettings(ctx context.Context, q querier) (map[string]string, error) {
	out := map[string]string{}
	err := scanEach(ctx, q, "SELECT key, value FROM settings", func(r *sql.Rows) error {
		var k, v string
		err := r.Scan(&k, &v)
		out[k] = v
		return err
	})
	return out, err
}

func askSettingsGet(e env, a *core.App, w http.ResponseWriter, r *http.Request) error {
	stored, err := readSettings(r.Context(), a.DB)
	if err != nil {
		return err
	}
	return core.JSON(w, settingsView(resolveAskConfig(stored, e.Getenv)))
}

// askSettingsInput is the body of PUT /api/settings/ask. APIKey nil keeps
// the stored key; "" removes it.
type askSettingsInput struct {
	Provider string  `json:"provider"`
	Model    string  `json:"model"`
	BaseURL  string  `json:"base_url"`
	APIKey   *string `json:"api_key"`
}

// settingsProblems checks a settings write.
func settingsProblems(in askSettingsInput) []Problem {
	var out []Problem
	switch Provider(in.Provider) {
	case ProviderAnthropic, ProviderOpenAI:
	default:
		out = append(out, at("provider", "must be anthropic or openai"))
	}
	if len(in.Model) > 200 {
		out = append(out, at("model", "is too long"))
	}
	if in.BaseURL != "" {
		u, err := url.Parse(in.BaseURL)
		if err != nil || (u.Scheme != "http" && u.Scheme != "https") || u.Host == "" {
			out = append(out, at("base_url", "must be an http:// or https:// address"))
		}
	}
	if Provider(in.Provider) == ProviderOpenAI && in.BaseURL == "" {
		out = append(out, at("base_url", "is required for openai, e.g. https://api.openai.com/v1 or http://localhost:11434/v1"))
	}
	if in.APIKey != nil && len(*in.APIKey) > 500 {
		out = append(out, at("api_key", "is too long"))
	}
	return out
}

// settingsWrites returns the settings rows to set (value) or remove (nil).
func settingsWrites(in askSettingsInput) map[string]*string {
	val := func(s string) *string {
		if s = strings.TrimSpace(s); s == "" {
			return nil
		}
		return &s
	}
	out := map[string]*string{
		keyProvider: val(in.Provider), keyModel: val(in.Model),
		keyBaseURL: val(strings.TrimRight(in.BaseURL, "/")),
	}
	if in.APIKey != nil {
		out[keyAPIKey] = val(*in.APIKey)
	}
	return out
}

func askSettingsPut(e env, a *core.App, w http.ResponseWriter, r *http.Request) error {
	var in askSettingsInput
	if err := core.Decode(w, r, &in); err != nil {
		return err
	}
	in.Provider = strings.ToLower(strings.TrimSpace(in.Provider))
	if problems := settingsProblems(in); len(problems) > 0 {
		writeProblems(w, problems) // answers 400; its sentinel only matters to writer
		return nil
	}
	ctx := r.Context()
	tx, err := a.DB.BeginTx(ctx, nil)
	if err != nil {
		return err
	}
	defer tx.Rollback()
	for k, v := range settingsWrites(in) {
		if v == nil {
			_, err = tx.ExecContext(ctx, "DELETE FROM settings WHERE key = ?", k)
		} else {
			_, err = tx.ExecContext(ctx, `INSERT INTO settings(key, value) VALUES (?, ?)
				ON CONFLICT(key) DO UPDATE SET value = excluded.value`, k, *v)
		}
		if err != nil {
			return err
		}
	}
	if err := tx.Commit(); err != nil {
		return err
	}
	stored, err := readSettings(ctx, a.DB)
	if err != nil {
		return err
	}
	return core.JSON(w, settingsView(resolveAskConfig(stored, e.Getenv)))
}
