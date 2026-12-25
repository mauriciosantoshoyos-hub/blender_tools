package features

import (
	"context"
	"encoding/json"
	"net/http"
	"strings"
	"testing"
)

func TestCoreAccessRules(t *testing.T) {
	newServer(t, nil, noPost(t)).CheckAccess()
}

func TestReadOverview(t *testing.T) {
	s := newServer(t, nil, noPost(t))
	all := expect(t, send(t, s, nil, "GET", "/api/subjects", nil, nil), 200).JSON["subjects"].([]any)
	if len(all) != 2 || all[0].(map[string]any)["id"] != "demo" || all[1].(map[string]any)["id"] != "phys" {
		t.Fatalf("subjects in position order: %v", all)
	}
	demo := expect(t, send(t, s, nil, "GET", "/api/subjects/demo", nil, nil), 200).JSON
	units := demo["units"].([]any)
	first := units[0].(map[string]any)
	if first["id"] != "counting" || first["stage"] != "Foundations" || len(first["lessons"].([]any)) != 2 {
		t.Fatalf("first unit: %v", first)
	}
	if tr := demo["tracks"].([]any)[1].(map[string]any); tr["from"] != "counting" {
		t.Fatalf("branch track: %v", tr)
	}
	expect(t, send(t, s, nil, "GET", "/api/subjects/nope", nil, nil), 404)
}

func TestLessonPrevNext(t *testing.T) {
	s := newServer(t, nil, noPost(t))
	l := expect(t, send(t, s, nil, "GET", "/api/lessons/demo/counting/rounding", nil, nil), 200).JSON
	if l["prev"].(map[string]any)["lesson"] != "place-value" {
		t.Fatalf("prev: %v", l["prev"])
	}
	if n := l["next"].(map[string]any); n["unit"] != "waves" || n["lesson"] != "sine" || n["title"] != "The sine wave" {
		t.Fatalf("next crosses units: %v", n)
	}
	if l["unit_title"] != "Counting" || len(l["blocks"].([]any)) != 1 || len(l["quiz"].([]any)) != 2 {
		t.Fatalf("lesson: %v", l)
	}
	first := expect(t, send(t, s, nil, "GET", "/api/lessons/demo/counting/place-value", nil, nil), 200).JSON
	if first["prev"] != nil {
		t.Fatal("the first lesson has no prev")
	}
	last := expect(t, send(t, s, nil, "GET", "/api/lessons/demo/waves/sine", nil, nil), 200).JSON
	if last["next"] != nil {
		t.Fatal("the last lesson has no next, even with another subject after")
	}
	expect(t, send(t, s, nil, "GET", "/api/lessons/demo/counting/nope", nil, nil), 404)
}

func TestSearchAPI(t *testing.T) {
	s := newServer(t, nil, noPost(t))
	res := expect(t, send(t, s, nil, "GET", "/api/search?q=wave", nil, nil), 200).JSON["results"].([]any)
	if len(res) < 2 {
		t.Fatalf("results: %v", res)
	}
	top := res[0].(map[string]any)
	if top["lesson"] != "sine" || top["subject_title"] != "Demo Maths" || !strings.Contains(top["snippet"].(string), "wave") {
		t.Fatalf("top hit should be the sine wave lesson: %v", top)
	}
	only := expect(t, send(t, s, nil, "GET", "/api/search?q=wave&subject=phys", nil, nil), 200).JSON["results"].([]any)
	if len(only) != 1 || only[0].(map[string]any)["subject"] != "phys" {
		t.Fatalf("subject filter: %v", only)
	}
	// No lesson has both words, so the search falls back to any word.
	or := expect(t, send(t, s, nil, "GET", "/api/search?q=rounding+amplitude", nil, nil), 200).JSON["results"].([]any)
	if len(or) != 2 {
		t.Fatalf("any-word fallback: %v", or)
	}
	weird := expect(t, send(t, s, nil, "GET", `/api/search?q=%22%29%28*+OR`, nil, nil), 200).JSON["results"].([]any)
	if len(weird) != 0 {
		t.Fatalf("odd input: %v", weird)
	}
	lim := expect(t, send(t, s, nil, "GET", "/api/search?q=wave&limit=1", nil, nil), 200).JSON["results"].([]any)
	if len(lim) != 1 {
		t.Fatal("limit")
	}
}

func TestVisualsAndFormat(t *testing.T) {
	s := newServer(t, nil, noPost(t))
	v := expect(t, send(t, s, nil, "GET", "/api/visuals", nil, nil), 200)
	if _, ok := v.JSON["FunctionPlot"]; !ok {
		t.Fatal("catalog")
	}
	f := expect(t, send(t, s, nil, "GET", "/api/format", nil, nil), 200)
	if !strings.HasPrefix(f.Header.Get("Content-Type"), "text/markdown") || !strings.Contains(f.Body, "# Writing lesson content") {
		t.Fatalf("format: %s", f.Header.Get("Content-Type"))
	}
}

func TestWriteAccess(t *testing.T) {
	s := newServer(t, map[string]string{"CONTENT_API_TOKEN": testToken}, noPost(t))
	path := "/api/lessons/demo/counting/new-one"
	body := validLesson("New one")
	expect(t, send(t, s, nil, "PUT", path, nil, body), 401)
	expect(t, send(t, s, nil, "PUT", path, map[string]string{"Authorization": "Bearer wrong"}, body), 401)
	user := s.SignUp("ann", false)
	expect(t, send(t, s, &user.Client, "PUT", path, nil, body), 403)
	expect(t, send(t, s, &user.Client, "DELETE", "/api/subjects/demo", nil, nil), 403)
	expect(t, send(t, s, nil, "PUT", path, tokenHeader, body), 200)
	admin := s.SignUp("boss", true)
	expect(t, send(t, s, &admin.Client, "PUT", path, nil, validLesson("Renamed")), 200)
}

func TestWriteRefusedWithoutConfiguredToken(t *testing.T) {
	s := newServer(t, nil, noPost(t))
	expect(t, send(t, s, nil, "DELETE", "/api/subjects/demo", map[string]string{"Authorization": "Bearer "}, nil), 401)
	expect(t, send(t, s, nil, "DELETE", "/api/subjects/demo", tokenHeader, nil), 401)
}

func TestWriteValidation(t *testing.T) {
	s := newServer(t, map[string]string{"CONTENT_API_TOKEN": testToken}, noPost(t))
	bad := validLesson("")
	bad["blocks"] = []any{map[string]any{"t": "visual", "v": "FunctionPlot", "props": map[string]any{"fns": []any{map[string]any{"expr": "2x"}}}}}
	bad["quiz"] = []any{}
	got := expect(t, send(t, s, nil, "PUT", "/api/lessons/demo/counting/Bad_Id", tokenHeader, bad), 400)
	probs := got.JSON["problems"].([]any)
	paths := map[string]bool{}
	for _, p := range probs {
		paths[p.(map[string]any)["path"].(string)] = true
	}
	for _, want := range []string{"id", "title", "blocks[0].props.fns[0].expr", "quiz"} {
		if !paths[want] {
			t.Errorf("no problem at %s: %v", want, probs)
		}
	}
	if !strings.Contains(got.JSON["error"].(string), "problems") {
		t.Fatalf("error message: %v", got.JSON["error"])
	}
	extra := validLesson("x")
	extra["colour"] = "red"
	expect(t, send(t, s, nil, "PUT", "/api/lessons/demo/counting/x1", tokenHeader, extra), 400)
	expect(t, send(t, s, nil, "PUT", "/api/lessons/demo/nope/x1", tokenHeader, validLesson("x")), 404)
	expect(t, send(t, s, nil, "PUT", "/api/units/demo/u2", tokenHeader, map[string]any{"title": "U", "track": "nope", "summary": "s"}), 400)
	expect(t, send(t, s, nil, "PUT", "/api/units/nope/u2", tokenHeader, map[string]any{"title": "U", "track": "main", "summary": "s"}), 404)
	expect(t, send(t, s, nil, "PUT", "/api/lessons/demo/counting/rounding/quiz", tokenHeader, []any{}), 400)
	// The branch track starts after counting, so counting can't go first.
	expect(t, send(t, s, nil, "DELETE", "/api/units/demo/counting", tokenHeader, nil), 400)
	noMain := map[string]any{"title": "Demo", "icon": "∑", "hue": 1, "summary": "s", "tracks": []any{map[string]any{"id": "main", "title": "M"}}}
	expect(t, send(t, s, nil, "PUT", "/api/subjects/demo", tokenHeader, noMain), 400) // waves uses track side
}

func TestWritesSearchAndOrder(t *testing.T) {
	s := newServer(t, map[string]string{"CONTENT_API_TOKEN": testToken}, noPost(t))
	expect(t, send(t, s, nil, "PUT", "/api/subjects/bio", tokenHeader, map[string]any{
		"title": "Biology", "icon": "🧬", "hue": 120, "summary": "Life.", "tracks": []any{map[string]any{"id": "main", "title": "Core"}}}), 200)
	unit := expect(t, send(t, s, nil, "PUT", "/api/units/bio/cells", tokenHeader, map[string]any{
		"title": "Cells", "track": "main", "summary": "The unit of life."}), 200).JSON
	if unit["position"] != 0.0 {
		t.Fatalf("unit: %v", unit)
	}
	expect(t, send(t, s, nil, "PUT", "/api/lessons/bio/cells/plants", tokenHeader, validLesson("Plants")), 200)
	second := expect(t, send(t, s, nil, "PUT", "/api/lessons/bio/cells/second", tokenHeader, validLesson("Second")), 200).JSON
	if second["prev"].(map[string]any)["lesson"] != "plants" {
		t.Fatal("a new lesson goes last")
	}
	all := expect(t, send(t, s, nil, "GET", "/api/subjects", nil, nil), 200).JSON["subjects"].([]any)
	if all[2].(map[string]any)["id"] != "bio" {
		t.Fatal("a new subject goes last")
	}
	hits := expect(t, send(t, s, nil, "GET", "/api/search?q=photosynth", nil, nil), 200).JSON["results"].([]any)
	if len(hits) != 2 {
		t.Fatalf("new lessons are searchable: %v", hits)
	}
	// Moving plants after second keeps search in step and changes the order.
	moved := validLesson("Plants")
	moved["position"] = 5
	expect(t, send(t, s, nil, "PUT", "/api/lessons/bio/cells/plants", tokenHeader, moved), 200)
	p := expect(t, send(t, s, nil, "GET", "/api/lessons/bio/cells/plants", nil, nil), 200).JSON
	if p["prev"].(map[string]any)["lesson"] != "second" {
		t.Fatal("position not applied")
	}
	quiz := []any{
		map[string]any{"q": "New q?", "choices": []any{"a", "b", "c"}, "answer": 2, "why": "Zebrafish reasons."},
		map[string]any{"q": "Another?", "choices": []any{"a", "b"}, "answer": 0, "why": "Because."},
	}
	q := expect(t, send(t, s, nil, "PUT", "/api/lessons/bio/cells/plants/quiz", tokenHeader, quiz), 200).JSON
	if len(q["quiz"].([]any)) != 2 || len(q["blocks"].([]any)) != 1 {
		t.Fatalf("quiz replace: %v", q)
	}
	if h := expect(t, send(t, s, nil, "GET", "/api/search?q=zebrafish", nil, nil), 200).JSON["results"].([]any); len(h) != 1 {
		t.Fatal("quiz text is searchable after a quiz write")
	}
	expect(t, send(t, s, nil, "DELETE", "/api/subjects/bio", tokenHeader, nil), 200)
	if h := expect(t, send(t, s, nil, "GET", "/api/search?q=photosynth", nil, nil), 200).JSON["results"].([]any); len(h) != 0 {
		t.Fatal("deleting a subject removes its lessons from search")
	}
	expect(t, send(t, s, nil, "DELETE", "/api/subjects/bio", tokenHeader, nil), 404)
}

// TestSeedMergeOverHTTP checks the seed rules against a real database: an
// edited lesson survives a new seed, a deleted one stays deleted, and a
// seed without a subject removes it.
func TestSeedMergeOverHTTP(t *testing.T) {
	s := newServer(t, map[string]string{"CONTENT_API_TOKEN": testToken}, noPost(t))
	expect(t, send(t, s, nil, "PUT", "/api/lessons/demo/counting/rounding", tokenHeader, validLesson("My rounding")), 200)
	expect(t, send(t, s, nil, "DELETE", "/api/lessons/demo/waves/sine", tokenHeader, nil), 200)
	// A new build: the seed changes (phys is gone), so it is applied again.
	deps := fixtureDeps(t, nil, nil)
	cat := testCatalog(t)
	full := LoadSeed(deps.Subjects, cat, deps.Visuals)
	newer := Seed{Subjects: full.Subjects[:1], Hash: "next-build"}
	if err := ensureSeed(context.Background(), s.App.DB, newer); err != nil {
		t.Fatal(err)
	}
	if err := ensureSeed(context.Background(), s.App.DB, newer); err != nil { // second call: nothing to do
		t.Fatal(err)
	}
	// Read the database directly: an HTTP request would apply the server's
	// own (older) seed again.
	ctx, db := context.Background(), s.App.DB
	if l, err := readLesson(ctx, db, LessonKey{"demo", "counting", "rounding"}); err != nil || l.Title != "My rounding" {
		t.Fatalf("edited lesson was overwritten: %v %v", l.Title, err)
	}
	if _, err := readLesson(ctx, db, LessonKey{"demo", "waves", "sine"}); err == nil {
		t.Fatal("a deleted lesson came back")
	}
	if _, err := readSubject(ctx, db, "phys"); err == nil {
		t.Fatal("a subject the seed dropped should be gone")
	}
	if h, err := searchLessons(ctx, db, queryTerms("velocity speed"), "", 10); err != nil || len(h) != 0 {
		t.Fatalf("removed seed lessons leave search: %v %v", h, err)
	}
	// Writing the lesson again brings it back and clears its tombstone.
	expect(t, send(t, s, nil, "PUT", "/api/lessons/demo/waves/sine", tokenHeader, validLesson("Sine again")), 200)
	var n int
	s.App.DB.QueryRow("SELECT count(*) FROM deleted WHERE kind = 'lesson'").Scan(&n)
	if n != 0 {
		t.Fatal("tombstone should be cleared")
	}
}

func TestExportRoundTrip(t *testing.T) {
	s := newServer(t, map[string]string{"CONTENT_API_TOKEN": testToken}, noPost(t))
	expect(t, send(t, s, nil, "PUT", "/api/lessons/demo/waves/extra", tokenHeader, validLesson("Extra <b> & more")), 200)
	got := expect(t, send(t, s, nil, "GET", "/api/export/demo", nil, nil), 200)
	if cd := got.Header.Get("Content-Disposition"); !strings.Contains(cd, `filename="demo.json"`) {
		t.Fatalf("disposition: %s", cd)
	}
	if !strings.Contains(got.Body, "Extra <b> & more") || !strings.Contains(got.Body, "\n\t\"units\"") {
		t.Fatal("export should be tab-indented and unescaped")
	}
	var d SubjectDoc
	if err := json.Unmarshal([]byte(got.Body), &d); err != nil {
		t.Fatal(err)
	}
	if ps := validateSubjectDoc(d, testCatalog(t)); len(ps) > 0 {
		t.Fatalf("export must pass validation: %v", ps)
	}
	if len(d.Units[1].Lessons) != 2 || d.Units[0].Stage != "Foundations" {
		t.Fatalf("export content: %+v", d.Units)
	}
	expect(t, send(t, s, nil, "GET", "/api/export/nope", nil, nil), 404)
}

// fakeProvider records the last request and answers with status and body.
type fakeProvider struct {
	url     string
	headers map[string]string
	body    map[string]any
	status  int
	answer  string
}

func (f *fakeProvider) post() PostFunc {
	return func(_ context.Context, u string, h map[string]string, b []byte) (int, []byte, error) {
		f.url, f.headers = u, h
		json.Unmarshal(b, &f.body)
		return f.status, []byte(f.answer), nil
	}
}

func TestAskAnthropic(t *testing.T) {
	fake := &fakeProvider{status: 200, answer: `{"stop_reason":"end_turn","content":[{"type":"thinking","thinking":""},{"type":"text","text":"A sine wave repeats every 2π [1]."}]}`}
	s := newServer(t, map[string]string{"CONTENT_API_TOKEN": testToken, "ASK_API_KEY": "sk-secret"}, fake.post())
	expect(t, send(t, s, nil, "POST", "/api/ask", nil, map[string]any{"question": "sine wave"}), 401)
	user := s.SignUp("ann", false)
	got := expect(t, send(t, s, &user.Client, "POST", "/api/ask", nil, map[string]any{"question": "What is a sine wave?", "subject": "demo"}), 200).JSON
	if got["answer"] != "A sine wave repeats every 2π [1]." {
		t.Fatalf("answer: %v", got)
	}
	src := got["sources"].([]any)[0].(map[string]any)
	if src["n"] != 1.0 || src["lesson"] != "sine" || src["unit"] != "waves" {
		t.Fatalf("sources: %v", got["sources"])
	}
	if fake.url != "https://api.anthropic.com/v1/messages" || fake.headers["x-api-key"] != "sk-secret" || fake.headers["anthropic-version"] != anthropicVersion {
		t.Fatalf("request: %s %v", fake.url, fake.headers)
	}
	if fake.body["model"] != DefaultAnthropicModel || !strings.Contains(fake.body["system"].(string), "[n]") {
		t.Fatalf("body: %v", fake.body)
	}
	msg := fake.body["messages"].([]any)[0].(map[string]any)["content"].(string)
	if !strings.Contains(msg, `<lesson n="1">`) || !strings.Contains(msg, "repeats every 2π") || !strings.Contains(msg, "Question: What is a sine wave?") {
		t.Fatalf("prompt: %s", msg)
	}
	// The token works too, and a provider error never shows the key.
	fake.status, fake.answer = 401, `{"error":{"message":"bad key sk-secret"}}`
	bad := expect(t, send(t, s, nil, "POST", "/api/ask", tokenHeader, map[string]any{"question": "sine"}), 502)
	if strings.Contains(bad.Body, "sk-secret") || !strings.Contains(bad.Body, "API key") {
		t.Fatalf("provider error: %s", bad.Body)
	}
	fake.status, fake.answer = 200, `{"stop_reason":"refusal","content":[]}`
	expect(t, send(t, s, nil, "POST", "/api/ask", tokenHeader, map[string]any{"question": "sine"}), 502)
	nothing := expect(t, send(t, s, nil, "POST", "/api/ask", tokenHeader, map[string]any{"question": "xylophone"}), 200).JSON
	if nothing["answer"] != noCoverage || len(nothing["sources"].([]any)) != 0 {
		t.Fatalf("no lessons: %v", nothing)
	}
	expect(t, send(t, s, nil, "POST", "/api/ask", tokenHeader, map[string]any{"question": "  "}), 400)
}

func TestAskOpenAICompatible(t *testing.T) {
	fake := &fakeProvider{status: 200, answer: `{"choices":[{"message":{"content":"<think>hmm</think>Speed is distance over time [1]."}}]}`}
	s := newServer(t, map[string]string{"CONTENT_API_TOKEN": testToken}, fake.post())
	admin := s.SignUp("boss", true)
	expect(t, send(t, s, &admin.Client, "PUT", "/api/settings/ask", nil, map[string]any{
		"provider": "openai", "model": "llama3", "base_url": "http://localhost:11434/v1/"}), 200)
	got := expect(t, send(t, s, nil, "POST", "/api/ask", tokenHeader, map[string]any{"question": "speed"}), 200).JSON
	if got["answer"] != "Speed is distance over time [1]." {
		t.Fatalf("answer: %v", got)
	}
	if fake.url != "http://localhost:11434/v1/chat/completions" || fake.headers["Authorization"] != "" {
		t.Fatalf("request: %s %v", fake.url, fake.headers)
	}
	if fake.body["model"] != "llama3" || fake.body["messages"].([]any)[0].(map[string]any)["role"] != "system" {
		t.Fatalf("body: %v", fake.body)
	}
}

func TestAskNotConfigured(t *testing.T) {
	s := newServer(t, map[string]string{"CONTENT_API_TOKEN": testToken}, noPost(t))
	got := expect(t, send(t, s, nil, "POST", "/api/ask", tokenHeader, map[string]any{"question": "sine"}), 400)
	if got.JSON["error"] != "Ask isn't set up: add an API key and model in Settings" {
		t.Fatalf("error: %v", got.JSON)
	}
}

func TestAskSettingsNeverReturnKey(t *testing.T) {
	s := newServer(t, nil, noPost(t))
	admin := s.SignUp("boss", true)
	c := &admin.Client
	got := expect(t, send(t, s, c, "GET", "/api/settings/ask", nil, nil), 200).JSON
	if got["provider"] != "anthropic" || got["model"] != DefaultAnthropicModel || got["key_set"] != false || got["from_env"] != false {
		t.Fatalf("defaults: %v", got)
	}
	put := send(t, s, c, "PUT", "/api/settings/ask", nil, map[string]any{"provider": "anthropic", "model": "", "base_url": "", "api_key": "sk-very-secret"})
	expect(t, put, 200)
	if strings.Contains(put.Body, "sk-very-secret") || put.JSON["key_set"] != true {
		t.Fatalf("put: %s", put.Body)
	}
	// Leaving api_key out keeps it; "" clears it.
	kept := expect(t, send(t, s, c, "PUT", "/api/settings/ask", nil, map[string]any{"provider": "anthropic", "model": "claude-sonnet-5-6", "base_url": ""}), 200)
	if kept.JSON["key_set"] != true || kept.JSON["model"] != "claude-sonnet-5-6" {
		t.Fatalf("kept: %v", kept.JSON)
	}
	get := expect(t, send(t, s, c, "GET", "/api/settings/ask", nil, nil), 200)
	if strings.Contains(get.Body, "sk-very-secret") {
		t.Fatal("GET must never show the key")
	}
	cleared := expect(t, send(t, s, c, "PUT", "/api/settings/ask", nil, map[string]any{"provider": "anthropic", "model": "", "base_url": "", "api_key": ""}), 200)
	if cleared.JSON["key_set"] != false {
		t.Fatal("empty api_key clears it")
	}
	expect(t, send(t, s, c, "PUT", "/api/settings/ask", nil, map[string]any{"provider": "gemini", "model": "", "base_url": ""}), 400)
	expect(t, send(t, s, c, "PUT", "/api/settings/ask", nil, map[string]any{"provider": "openai", "model": "m", "base_url": "ftp://x"}), 400)
	user := s.SignUp("ann", false)
	expect(t, send(t, s, &user.Client, "GET", "/api/settings/ask", nil, nil), http.StatusForbidden)
}

func TestResolveAskConfigEnvWins(t *testing.T) {
	stored := map[string]string{keyProvider: "openai", keyModel: "m1", keyBaseURL: "http://a/v1", keyAPIKey: "k1"}
	env := map[string]string{"ASK_MODEL": "m2"}
	c := resolveAskConfig(stored, func(k string) string { return env[k] })
	if c.Model != "m2" || c.Provider != ProviderOpenAI || c.APIKey != "k1" || !c.FromEnv {
		t.Fatalf("config: %+v", c)
	}
	if v := settingsView(c); v.KeySet != true {
		t.Fatal("key_set")
	}
	d := resolveAskConfig(map[string]string{}, func(string) string { return "" })
	if d.Provider != ProviderAnthropic || d.Model != DefaultAnthropicModel || askReady(d) || d.FromEnv {
		t.Fatalf("defaults: %+v", d)
	}
}

func TestDecideAccess(t *testing.T) {
	cases := []struct {
		c      Caller
		token  string
		need   Need
		status int // 0 means allowed
	}{
		{Caller{}, "t", NeedAdmin, 401},
		{Caller{HasAuth: true, Bearer: "t"}, "t", NeedAdmin, 0},
		{Caller{HasAuth: true, Bearer: "x"}, "t", NeedAdmin, 401},
		{Caller{HasAuth: true, Bearer: ""}, "", NeedAdmin, 401},
		{Caller{HasAuth: true, Bearer: "t", SignedIn: true, Admin: true}, "other", NeedAdmin, 401},
		{Caller{SignedIn: true}, "", NeedAdmin, 403},
		{Caller{SignedIn: true}, "", NeedUser, 0},
		{Caller{SignedIn: true, Admin: true}, "", NeedAdmin, 0},
	}
	for i, c := range cases {
		err := decideAccess(c.c, c.token, c.need)
		if (err == nil) != (c.status == 0) {
			t.Errorf("case %d: %v", i, err)
		}
	}
	if bearer("bearer  abc ") != "abc" || bearer("Basic abc") != "" {
		t.Fatal("bearer parsing")
	}
}
