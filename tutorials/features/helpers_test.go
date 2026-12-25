package features

import (
	"bytes"
	"context"
	"encoding/json"
	"io"
	"net/http"
	"os"
	"testing"

	"app/content"
	"app/internal/coretest"
	"app/migrations"
)

const testToken = "test-content-token"

// fixtureDeps returns Deps on the subjects in testdata/subjects, with env
// as the environment and post as the model provider.
func fixtureDeps(t *testing.T, env map[string]string, post PostFunc) Deps {
	t.Helper()
	return Deps{Subjects: os.DirFS("testdata/subjects"), Visuals: content.Visuals(), Format: content.Format(),
		Figures: content.Figures(), Parts: content.Parts(),
		Getenv: func(k string) string { return env[k] }, Post: post, Now: func() int64 { return 1_700_000_000 }, Logf: t.Logf}
}

// noPost is a provider that fails the test if called.
func noPost(t *testing.T) PostFunc {
	return func(context.Context, string, map[string]string, []byte) (int, []byte, error) {
		t.Fatal("the model provider should not be called")
		return 0, nil, nil
	}
}

// newServer starts the app on the fixture content.
func newServer(t *testing.T, env map[string]string, post PostFunc) *coretest.Server {
	t.Helper()
	return coretest.New(t, migrations.FS, RoutesWith(fixtureDeps(t, env, post)))
}

// answer is a decoded reply.
type answer struct {
	Status int
	JSON   map[string]any
	Body   string
	Header http.Header
}

// send makes one request with client (nil for a fresh, signed-out one) and
// headers, sending body as JSON when it is not nil.
func send(t *testing.T, s *coretest.Server, client *http.Client, method, path string, headers map[string]string, body any) answer {
	t.Helper()
	if client == nil {
		client = &http.Client{}
	}
	var buf bytes.Buffer
	if body != nil {
		json.NewEncoder(&buf).Encode(body)
	}
	req, _ := http.NewRequest(method, s.URL+path, &buf)
	req.Header.Set("Content-Type", "application/json")
	for k, v := range headers {
		req.Header.Set(k, v)
	}
	res, err := client.Do(req)
	if err != nil {
		t.Fatal(err)
	}
	defer res.Body.Close()
	raw, _ := io.ReadAll(res.Body)
	var out map[string]any
	json.Unmarshal(raw, &out)
	return answer{res.StatusCode, out, string(raw), res.Header}
}

// tokenHeader authorizes with the test content token.
var tokenHeader = map[string]string{"Authorization": "Bearer " + testToken}

// expect fails the test unless got has status want.
func expect(t *testing.T, got answer, want int) answer {
	t.Helper()
	if got.Status != want {
		t.Fatalf("status %d, want %d: %s", got.Status, want, got.Body)
	}
	return got
}

// validLesson returns a lesson body that passes validation.
func validLesson(title string) map[string]any {
	return map[string]any{
		"title":  title,
		"blocks": []any{map[string]any{"t": "p", "text": "Photosynthesis turns light into sugar."}},
		"quiz": []any{
			map[string]any{"q": "What does it make?", "choices": []any{"sugar", "salt"}, "answer": 0, "why": "Glucose is a sugar."},
			map[string]any{"q": "What does it need?", "choices": []any{"light", "sound"}, "answer": 0, "why": "Light drives it."},
		},
	}
}
