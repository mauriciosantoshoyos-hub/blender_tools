package core_test

import (
	"bytes"
	"encoding/json"
	"net"
	"net/http"
	"strings"
	"testing"
	"testing/fstest"
	"time"

	"app/internal/core"
	. "app/internal/coretest"
	"app/migrations"
)

type m = map[string]any

func start(t *testing.T) *Server {
	t.Parallel()
	return New(t, migrations.FS, nil)
}

func signedIn(c *Client) bool { return c.Do("GET", "/api/me", nil, 200)["user"] != nil }

func TestAccess(t *testing.T) { start(t).CheckAccess() }

func TestLoginAndLogout(t *testing.T) {
	s := start(t)
	c := s.SignUp("ann", true)
	if !signedIn(c) || signedIn(s.Client()) {
		t.Fatal("wrong session state")
	}
	c.Do("POST", "/api/logout", nil, 200)
	if signedIn(c) {
		t.Fatal("still signed in after logout")
	}
	c.Do("POST", "/api/login", m{"login": "ANN@example.com", "password": Password}, 200)
	c.Do("POST", "/api/login", m{"login": "ann", "password": "wrong"}, 401)
	c.Do("POST", "/api/login", m{"login": "nobody", "password": Password}, 401)
}

func TestLoginLimit(t *testing.T) {
	s := start(t)
	c := s.Client()
	for range 10 {
		c.Do("POST", "/api/login", m{"login": "x", "password": strings.Repeat("x", 12)}, 401)
	}
	c.Do("POST", "/api/login", m{"login": "x", "password": "x"}, 429)
}

func TestPasswordReset(t *testing.T) {
	s := start(t)
	old := s.SignUp("ann", true)
	c := s.Client()
	c.Do("POST", "/api/password/forgot", m{"email": "nobody@example.com"}, 200)
	c.Do("POST", "/api/password/forgot", m{"email": "ann@example.com"}, 200)
	var token string
	select {
	case body := <-s.Mail:
		token = Token(body)
	case <-time.After(5 * time.Second):
		t.Fatal("no mail")
	}
	c.Do("POST", "/api/password/reset", m{"token": token, "password": "short"}, 400)
	c.Do("POST", "/api/password/reset", m{"token": token, "password": "a brand new one"}, 200)
	c.Do("POST", "/api/password/reset", m{"token": token, "password": "a brand new one"}, 400)
	if signedIn(old) {
		t.Fatal("old session survived the reset")
	}
	c.Do("POST", "/api/login", m{"login": "ann", "password": Password}, 401)
	c.Do("POST", "/api/login", m{"login": "ann", "password": "a brand new one"}, 200)
	if len(s.Mail) != 0 {
		t.Fatal("mail was sent for an unknown address")
	}
}

func TestExpiredReset(t *testing.T) {
	s := start(t)
	link, err := s.App.CreateAdmin("ann", "ann@example.com")
	if err != nil {
		t.Fatal(err)
	}
	if _, err := s.App.DB.Exec("UPDATE password_resets SET expires_at = unixepoch() - 1"); err != nil {
		t.Fatal(err)
	}
	s.Client().Do("POST", "/api/password/reset", m{"token": Token(link), "password": Password}, 400)
}

func TestChangePassword(t *testing.T) {
	s := start(t)
	here := s.SignUp("ann", true)
	there := s.Client()
	there.Do("POST", "/api/login", m{"login": "ann", "password": Password}, 200)
	here.Do("POST", "/api/password/change", m{"current": "wrong", "password": "a brand new one"}, 400)
	here.Do("POST", "/api/password/change", m{"current": Password, "password": "a brand new one"}, 200)
	if !signedIn(here) || signedIn(there) {
		t.Fatal("only the other session should end")
	}
}

func TestAdmin(t *testing.T) {
	s := start(t)
	ann := s.SignUp("ann", true) // id 1
	ann.Do("PATCH", "/api/admin/users/1", m{"disabled": true}, 409)
	ann.Do("PATCH", "/api/admin/users/1", m{"is_admin": false}, 409)
	ann.Do("DELETE", "/api/admin/users/1", nil, 409)
	ann.Do("POST", "/api/admin/users", m{"username": "bob", "email": "bob@example.com\r\nBcc: x@y.z"}, 400)
	ann.Do("POST", "/api/admin/users", m{"username": "bob", "email": "bob@example.com"}, 200)
	ann.Do("POST", "/api/admin/users", m{"username": "BOB", "email": "other@example.com"}, 409)
	bob := s.Client()
	bob.Do("POST", "/api/password/reset", m{"token": Token(<-s.Mail), "password": Password}, 200)
	bob.Do("POST", "/api/login", m{"login": "bob", "password": Password}, 200)
	ann.Do("PATCH", "/api/admin/users/2", m{"disabled": true}, 200)
	if signedIn(bob) {
		t.Fatal("disabled user is still signed in")
	}
	bob.Do("POST", "/api/login", m{"login": "bob", "password": Password}, 401)
	ann.Do("PATCH", "/api/admin/users/2", m{"disabled": false}, 200)
	if signedIn(bob) {
		t.Fatal("enabling a user must not revive old sessions")
	}
	ann.Do("DELETE", "/api/admin/users/2", nil, 200)
	ann.Do("DELETE", "/api/admin/users/2", nil, 404)
}

func TestCrossOriginBlocked(t *testing.T) {
	s := start(t)
	req, _ := http.NewRequest("POST", s.URL+"/api/logout", nil)
	req.Header.Set("Sec-Fetch-Site", "cross-site")
	res, err := http.DefaultClient.Do(req)
	if err != nil {
		t.Fatal(err)
	}
	res.Body.Close()
	if res.StatusCode != http.StatusForbidden {
		t.Fatalf("status %d", res.StatusCode)
	}
}

func TestStatic(t *testing.T) {
	s := start(t)
	for path, want := range map[string]int{"/": 200, "/admin": 200, "/a.js": 200, "/gone.js": 404, "/api/nope": 404, "/healthz": 200} {
		res, err := http.Get(s.URL + path)
		if err != nil {
			t.Fatal(err)
		}
		res.Body.Close()
		if res.StatusCode != want {
			t.Errorf("%s: %d, want %d", path, res.StatusCode, want)
		}
		if !strings.Contains(res.Header.Get("Content-Security-Policy"), "'sha256-") {
			t.Errorf("%s: no CSP hash", path)
		}
	}
}

func TestRestartAndRestore(t *testing.T) {
	t.Parallel()
	dir := t.TempDir()
	open := func() *core.App {
		a, err := core.New(core.Config{URL: "http://localhost", DataDir: dir}, "",
			migrations.FS, fstest.MapFS{"index.html": {}}, nil)
		if err != nil {
			t.Fatal(err)
		}
		return a
	}
	add := func(a *core.App, name string) error {
		_, err := a.CreateAdmin(name, name+"@example.com")
		return err
	}
	open().Close()
	a := open() // the second start must not run migrations again
	if err := add(a, "ann"); err != nil {
		t.Fatal(err)
	}
	name, err := a.Backup()
	if err != nil {
		t.Fatal(err)
	}
	var stream bytes.Buffer
	if err := a.BackupTo(&stream); err != nil {
		t.Fatal(err)
	}
	if err := add(a, "bob"); err != nil {
		t.Fatal(err)
	}
	a.Close()
	if err := core.Restore(dir, "-", strings.NewReader("junk")); err == nil {
		t.Fatal("junk was accepted as a backup")
	}
	for _, from := range []string{name, "-"} {
		if err := core.Restore(dir, from, &stream); err != nil {
			t.Fatal(err)
		}
		a = open()
		if err := add(a, "ann"); err == nil {
			t.Fatal("ann is missing from the backup")
		}
		if err := add(a, "bob"); err != nil {
			t.Fatal("bob should be gone after the restore:", err)
		}
		a.Close()
	}
}

func TestHealthBody(t *testing.T) {
	s := start(t)
	res, err := http.Get(s.URL + "/healthz")
	if err != nil {
		t.Fatal(err)
	}
	defer res.Body.Close()
	var body map[string]any
	if err := json.NewDecoder(res.Body).Decode(&body); err != nil {
		t.Fatal(err)
	}
	if len(body) != 4 || body["status"] != "ok" || body["commit"] != "unknown" || body["version"] != "" {
		t.Fatalf("wrong health body %v", body)
	}
	if _, err := time.Parse(time.RFC3339, body["started"].(string)); err != nil {
		t.Fatalf("started is not RFC 3339: %v", err)
	}
}

func TestFirstAdmin(t *testing.T) {
	s := start(t)
	if err := s.App.EnsureFirstAdmin(core.FirstAdmin{Username: "boss", Email: "boss@example.com", Password: "short"}); err == nil {
		t.Fatal("a short ADMIN_PASSWORD was accepted")
	}
	if err := s.App.EnsureFirstAdmin(core.FirstAdmin{Username: "boss", Email: "boss@example.com", Password: Password}); err != nil {
		t.Fatal(err)
	}
	if err := s.App.EnsureFirstAdmin(core.FirstAdmin{Username: "other", Email: "other@example.com", Password: Password}); err != nil {
		t.Fatal(err)
	}
	c := s.Client()
	c.Do("POST", "/api/login", m{"login": "other", "password": Password}, 401)
	c.Do("POST", "/api/login", m{"login": "boss", "password": Password}, 200)
	if c.Do("GET", "/api/me", nil, 200)["user"].(map[string]any)["is_admin"] != true {
		t.Fatal("first admin is not an admin")
	}
}

// The check must ask the address the server listens on, not always 127.0.0.1.
func TestCheckHealth(t *testing.T) {
	s := start(t)
	for _, host := range []string{"127.0.0.1", "127.0.0.2", "localhost", "", "0.0.0.0"} {
		l, err := net.Listen("tcp", net.JoinHostPort(host, "0"))
		if err != nil {
			t.Logf("skipping %q: %v", host, err) // some systems have only 127.0.0.1
			continue
		}
		_, port, _ := net.SplitHostPort(l.Addr().String())
		listen := net.JoinHostPort(host, port)
		srv := &http.Server{Handler: s.App.Handler()}
		go srv.Serve(l)
		if err := core.CheckHealth(listen); err != nil {
			t.Errorf("%s is up: %v", listen, err)
		}
		srv.Close()
		if core.CheckHealth(listen) == nil {
			t.Errorf("%s is down but reported healthy", listen)
		}
	}
}
