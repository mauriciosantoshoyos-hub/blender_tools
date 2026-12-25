// Package coretest runs a real app on a temporary database for tests. Core file.
package coretest

import (
	"bytes"
	"encoding/json"
	"io/fs"
	"net/http"
	"net/http/cookiejar"
	"net/http/httptest"
	"strings"
	"testing"
	"testing/fstest"

	"app/internal/core"
)

const Password = "correct horse battery"

type Server struct {
	T    *testing.T
	App  *core.App
	URL  string
	Mail chan string // bodies of sent mail
}

func New(t *testing.T, sql fs.FS, routes []core.Route) *Server {
	t.Helper()
	ui := fstest.MapFS{"index.html": {Data: []byte("<script>1</script>")}, "a.js": {Data: []byte("1")}}
	app, err := core.New(core.Config{URL: "http://localhost", DataDir: t.TempDir()}, "test", sql, ui, routes)
	if err != nil {
		t.Fatal(err)
	}
	s := &Server{T: t, App: app, Mail: make(chan string, 20)}
	app.SetMailer(func(to, subject, body string) error { s.Mail <- body; return nil })
	srv := httptest.NewServer(app.Handler())
	s.URL = srv.URL
	t.Cleanup(func() { srv.Close(); app.Close() })
	return s
}

// Client is one browser with its own cookies.
type Client struct {
	s *Server
	http.Client
}

func (s *Server) Client() *Client {
	jar, _ := cookiejar.New(nil)
	return &Client{s, http.Client{Jar: jar}}
}

// Do sends body as JSON, checks the status and returns the decoded answer.
func (c *Client) Do(method, path string, body any, want int) map[string]any {
	c.s.T.Helper()
	var buf bytes.Buffer
	if body != nil {
		json.NewEncoder(&buf).Encode(body)
	}
	req, _ := http.NewRequest(method, c.s.URL+path, &buf)
	req.Header.Set("Content-Type", "application/json")
	res, err := c.Client.Do(req)
	if err != nil {
		c.s.T.Fatal(err)
	}
	defer res.Body.Close()
	var out map[string]any
	json.NewDecoder(res.Body).Decode(&out)
	if res.StatusCode != want {
		c.s.T.Fatalf("%s %s: status %d, want %d: %v", method, path, res.StatusCode, want, out)
	}
	return out
}

// SignUp creates a user with Password set and returns a signed-in client.
func (s *Server) SignUp(username string, admin bool) *Client {
	s.T.Helper()
	link, err := s.App.CreateAdmin(username, username+"@example.com")
	if err != nil {
		s.T.Fatal(err)
	}
	if !admin {
		if _, err := s.App.DB.Exec("UPDATE users SET is_admin = 0 WHERE username = ?", username); err != nil {
			s.T.Fatal(err)
		}
	}
	c := s.Client()
	c.Do("POST", "/api/password/reset", map[string]any{"token": Token(link), "password": Password}, 200)
	c.Do("POST", "/api/login", map[string]any{"login": username, "password": Password}, 200)
	return c
}

// Token takes the reset token out of a link or a mail body.
func Token(text string) string {
	_, rest, _ := strings.Cut(text, "/reset#")
	return strings.Fields(rest)[0]
}

// CheckAccess proves that every route which is not Public refuses signed-out
// visitors, and that Admin routes refuse ordinary users.
func (s *Server) CheckAccess() {
	s.T.Helper()
	user := s.SignUp("plain-user", false)
	for _, rt := range s.App.Routes {
		path := strings.NewReplacer("{id}", "1").Replace(rt.Path)
		if rt.Access != core.Public {
			s.Client().Do(rt.Method, path, nil, 401)
		}
		if rt.Access == core.Admin {
			user.Do(rt.Method, path, nil, 403)
		}
	}
}
