package core

import (
	"encoding/json"
	"errors"
	"fmt"
	"log"
	"mime"
	"net/http"
)

// Access says who may call a route. The zero value is the strictest useful one,
// so a route that forgets to set it still needs a login.
type Access int

const (
	User Access = iota // any signed-in user
	Admin
	Public
)

// Handler returns an error instead of writing one. Use Fail for expected errors.
type Handler func(a *App, w http.ResponseWriter, r *http.Request) error

// Route is the only way to add an endpoint. Path must start with /api/.
type Route struct {
	Method, Path string
	Access       Access
	Handler      Handler
}

type httpError struct {
	status int
	msg    string
}

func (e httpError) Error() string { return e.msg }

// Fail returns an error whose message is shown to the user.
func Fail(status int, format string, args ...any) error {
	return httpError{status, fmt.Sprintf(format, args...)}
}

// JSON writes v with status 200.
func JSON(w http.ResponseWriter, v any) error {
	w.Header().Set("Content-Type", "application/json")
	return json.NewEncoder(w).Encode(v)
}

// Decode reads a JSON body of at most 1 MB into v and rejects unknown fields.
func Decode(w http.ResponseWriter, r *http.Request, v any) error {
	if ct, _, _ := mime.ParseMediaType(r.Header.Get("Content-Type")); ct != "application/json" {
		return Fail(http.StatusUnsupportedMediaType, "Send JSON")
	}
	d := json.NewDecoder(http.MaxBytesReader(w, r.Body, 1<<20))
	d.DisallowUnknownFields()
	if err := d.Decode(v); err != nil {
		return Fail(http.StatusBadRequest, "Invalid request")
	}
	return nil
}

func writeError(w http.ResponseWriter, r *http.Request, err error) {
	var he httpError
	if !errors.As(err, &he) {
		log.Printf("error %s %s: %v", r.Method, r.URL.Path, err)
		he = httpError{http.StatusInternalServerError, "Something went wrong"}
	}
	w.Header().Set("Content-Type", "application/json")
	w.WriteHeader(he.status)
	json.NewEncoder(w).Encode(map[string]string{"error": he.msg})
}

func (a *App) wrap(rt Route) http.Handler {
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Cache-Control", "no-store")
		if rt.Access != Public {
			u, err := a.sessionUser(r)
			switch {
			case err != nil:
				writeError(w, r, err)
				return
			case u == nil:
				writeError(w, r, Fail(http.StatusUnauthorized, "Please sign in"))
				return
			case rt.Access == Admin && !u.IsAdmin:
				writeError(w, r, Fail(http.StatusForbidden, "Admins only"))
				return
			}
			r = withUser(r, u)
		}
		if err := rt.Handler(a, w, r); err != nil {
			writeError(w, r, err)
		}
	})
}
