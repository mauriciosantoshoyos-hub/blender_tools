package features

import (
	"bytes"
	"crypto/sha256"
	"crypto/subtle"
	"encoding/json"
	"net/http"
	"strings"

	"app/internal/core"
)

// Content writes and Ask are core.Public routes, because a script holding
// CONTENT_API_TOKEN has no session. Each such handler starts by calling
// allowWrite or allowAsk, which apply the rules below.

// Caller is who is calling, as far as access goes.
type Caller struct {
	// Bearer is the token from "Authorization: Bearer <token>", "" if none.
	Bearer string
	// HasAuth is set when the request had an Authorization header at all.
	HasAuth bool
	// SignedIn and Admin describe the session user.
	SignedIn, Admin bool
}

// Need says what a route requires.
type Need int

const (
	NeedAdmin Need = iota // the content token or an admin session
	NeedUser              // the content token or any signed-in user
)

// decideAccess returns nil when c may call a route that needs need, given
// the configured content token (empty means no token is accepted), or the
// error to answer with. A wrong token is refused even when a session would
// be enough, so a script with a stale token finds out.
func decideAccess(c Caller, token string, need Need) error {
	if c.HasAuth {
		if token != "" && tokensEqual(c.Bearer, token) {
			return nil
		}
		return core.Fail(http.StatusUnauthorized, "Invalid content API token")
	}
	switch {
	case !c.SignedIn:
		return core.Fail(http.StatusUnauthorized, "Please sign in")
	case need == NeedAdmin && !c.Admin:
		return core.Fail(http.StatusForbidden, "Admins only")
	}
	return nil
}

// tokensEqual compares two tokens in constant time. Hashing first makes the
// lengths equal, so the time does not depend on where they differ or on
// how long the real token is.
func tokensEqual(a, b string) bool {
	ha, hb := sha256.Sum256([]byte(a)), sha256.Sum256([]byte(b))
	return subtle.ConstantTimeCompare(ha[:], hb[:]) == 1
}

// bearer returns the token of an "Authorization: Bearer <token>" header.
func bearer(header string) string {
	scheme, token, ok := strings.Cut(strings.TrimSpace(header), " ")
	if !ok || !strings.EqualFold(scheme, "Bearer") {
		return ""
	}
	return strings.TrimSpace(token)
}

// callerOf works out who sent r. The core only puts the session user on
// User and Admin routes, so for these Public routes it asks the core's own
// GET /api/me handler, which reads the session the same way.
func callerOf(a *core.App, r *http.Request) (Caller, error) {
	c := Caller{HasAuth: r.Header.Get("Authorization") != "", Bearer: bearer(r.Header.Get("Authorization"))}
	if c.HasAuth {
		return c, nil
	}
	u, err := sessionAccount(a, r)
	if err != nil || u == nil {
		return c, err
	}
	return Caller{SignedIn: !u.Disabled, Admin: u.IsAdmin && !u.Disabled}, nil
}

// sessionAccount returns the signed-in account, nil when signed out.
func sessionAccount(a *core.App, r *http.Request) (*core.Account, error) {
	for _, rt := range a.Routes {
		if rt.Method != "GET" || rt.Path != "/api/me" {
			continue
		}
		var w captureWriter
		if err := rt.Handler(a, &w, r); err != nil {
			return nil, err
		}
		var out struct {
			User *core.Account `json:"user"`
		}
		if err := json.Unmarshal(w.body.Bytes(), &out); err != nil {
			return nil, err
		}
		return out.User, nil
	}
	return nil, nil // no /api/me: nobody counts as signed in
}

// captureWriter keeps what a handler writes, for sessionAccount.
type captureWriter struct {
	header http.Header
	body   bytes.Buffer
}

func (w *captureWriter) Header() http.Header {
	if w.header == nil {
		w.header = http.Header{}
	}
	return w.header
}
func (w *captureWriter) Write(b []byte) (int, error) { return w.body.Write(b) }
func (w *captureWriter) WriteHeader(int)             {}

// allow checks r against need, reading the token from the environment.
func (e env) allow(a *core.App, r *http.Request, need Need) error {
	c, err := callerOf(a, r)
	if err != nil {
		return err
	}
	return decideAccess(c, e.Getenv("CONTENT_API_TOKEN"), need)
}
