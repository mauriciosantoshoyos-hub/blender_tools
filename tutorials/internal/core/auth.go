package core

import (
	"context"
	"crypto/rand"
	"crypto/sha256"
	"database/sql"
	"encoding/hex"
	"errors"
	"fmt"
	"log"
	"net"
	"net/http"
	"strings"
	"time"
)

type Account struct {
	ID       int64  `json:"id"`
	Username string `json:"username"`
	Email    string `json:"email"`
	IsAdmin  bool   `json:"is_admin"`
	Disabled bool   `json:"disabled"`
	hash     string
	epoch    int64
}

const accountCols = "id, username, email, is_admin, disabled, password_hash, session_epoch"

func scanAccount(row interface{ Scan(...any) error }) (*Account, error) {
	var u Account
	err := row.Scan(&u.ID, &u.Username, &u.Email, &u.IsAdmin, &u.Disabled, &u.hash, &u.epoch)
	if errors.Is(err, sql.ErrNoRows) {
		return nil, nil
	}
	if err != nil {
		return nil, err
	}
	return &u, nil
}

type userKey struct{}

func withUser(r *http.Request, u *Account) *http.Request {
	return r.WithContext(context.WithValue(r.Context(), userKey{}, u))
}

// CurrentUser returns the signed-in user. It is never nil in User and Admin routes.
func CurrentUser(r *http.Request) *Account {
	u, _ := r.Context().Value(userKey{}).(*Account)
	return u
}

// sessionUser reads the account on every request, so disabling a user or
// changing a password takes effect at once.
func (a *App) sessionUser(r *http.Request) (*Account, error) {
	id := a.sessions.GetInt64(r.Context(), "uid")
	if id == 0 {
		return nil, nil
	}
	u, err := scanAccount(a.DB.QueryRowContext(r.Context(), "SELECT "+accountCols+" FROM users WHERE id = ?", id))
	if err != nil || u == nil || u.Disabled || u.epoch != a.sessions.GetInt64(r.Context(), "epoch") {
		return nil, err
	}
	return u, nil
}

func (a *App) signIn(r *http.Request, u *Account) error {
	if err := a.sessions.RenewToken(r.Context()); err != nil {
		return err
	}
	a.sessions.Put(r.Context(), "uid", u.ID)
	a.sessions.Put(r.Context(), "epoch", u.epoch)
	return nil
}

// clientIP trusts X-Forwarded-For only behind a proxy, and then only its last entry.
func (a *App) clientIP(r *http.Request) string {
	if a.Config.TrustProxy {
		if v := r.Header.Values("X-Forwarded-For"); len(v) > 0 {
			parts := strings.Split(v[len(v)-1], ",")
			return strings.TrimSpace(parts[len(parts)-1])
		}
	}
	host, _, _ := net.SplitHostPort(r.RemoteAddr)
	return host
}

func authRoutes() []Route {
	return []Route{
		{"GET", "/api/me", Public, me},
		{"POST", "/api/login", Public, login},
		{"POST", "/api/logout", Public, logout},
		{"POST", "/api/password/forgot", Public, forgotPassword},
		{"POST", "/api/password/reset", Public, resetPassword},
		{"POST", "/api/password/change", User, changePassword},
	}
}

// me answers 200 with a null user when signed out, so the UI needs no error path.
func me(a *App, w http.ResponseWriter, r *http.Request) error {
	u, err := a.sessionUser(r)
	if err != nil {
		return err
	}
	return JSON(w, map[string]any{"user": u, "version": a.Version})
}

func login(a *App, w http.ResponseWriter, r *http.Request) error {
	var in struct{ Login, Password string }
	if err := Decode(w, r, &in); err != nil {
		return err
	}
	name := strings.ToLower(strings.TrimSpace(in.Login))
	if len(name) > 254 || len(in.Password) > maxPassword {
		return Fail(http.StatusUnauthorized, "Wrong username or password")
	}
	byIP, byName := "login|"+a.clientIP(r)+"|"+name, "login|"+name
	if !a.limit.allow(byIP, 10) || !a.limit.allow(byName, 50) {
		return Fail(http.StatusTooManyRequests, "Too many attempts. Try again in 15 minutes")
	}
	u, err := scanAccount(a.DB.QueryRowContext(r.Context(),
		"SELECT "+accountCols+" FROM users WHERE username = ?1 OR email = ?1", name))
	if err != nil {
		return err
	}
	stored := ""
	if u != nil {
		stored = u.hash
	}
	if !a.verifyPassword(stored, in.Password) || u.Disabled {
		return Fail(http.StatusUnauthorized, "Wrong username or password")
	}
	a.limit.reset(byIP)
	a.limit.reset(byName)
	if err := a.signIn(r, u); err != nil {
		return err
	}
	return JSON(w, map[string]any{"user": u})
}

func logout(a *App, w http.ResponseWriter, r *http.Request) error {
	if err := a.sessions.Destroy(r.Context()); err != nil {
		return err
	}
	return JSON(w, map[string]bool{"ok": true})
}

func tokenHash(token string) string {
	sum := sha256.Sum256([]byte(token))
	return hex.EncodeToString(sum[:])
}

// newResetLink stores only a hash of the token. The token sits after # so that
// it never reaches server logs or Referer headers.
func (a *App) newResetLink(userID int64, valid time.Duration) (string, error) {
	token := rand.Text()
	tx, err := a.DB.Begin()
	if err != nil {
		return "", err
	}
	defer tx.Rollback()
	if _, err := tx.Exec("DELETE FROM password_resets WHERE user_id = ? OR expires_at < unixepoch()", userID); err != nil {
		return "", err
	}
	if _, err := tx.Exec("INSERT INTO password_resets(token_hash, user_id, expires_at) VALUES (?, ?, ?)",
		tokenHash(token), userID, time.Now().Add(valid).Unix()); err != nil {
		return "", err
	}
	return a.Config.URL + "/reset#" + token, tx.Commit()
}

func (a *App) mailResetLink(u *Account, subject string, valid time.Duration) error {
	link, err := a.newResetLink(u.ID, valid)
	if err != nil {
		return err
	}
	return a.sendMail(u.Email, subject, fmt.Sprintf(
		"Hello %s,\n\nSet your password here:\n%s\n\nThe link works once and expires in %d hours. If you did not expect this, ignore it.\n",
		u.Username, link, int(valid.Hours())))
}

// forgotPassword gives the same answer, equally fast, whether or not the account exists.
func forgotPassword(a *App, w http.ResponseWriter, r *http.Request) error {
	var in struct{ Email string }
	if err := Decode(w, r, &in); err != nil {
		return err
	}
	email := strings.ToLower(strings.TrimSpace(in.Email))
	if len(email) > 254 {
		return Fail(http.StatusBadRequest, "That email address is not valid")
	}
	if !a.limit.allow("forgot|"+a.clientIP(r), 20) {
		return Fail(http.StatusTooManyRequests, "Too many attempts. Try again in 15 minutes")
	}
	if a.limit.allow("forgot|"+email, 3) {
		go func() {
			u, err := scanAccount(a.DB.QueryRow("SELECT "+accountCols+" FROM users WHERE email = ?", email))
			if err == nil && u != nil && !u.Disabled {
				err = a.mailResetLink(u, "Reset your password", time.Hour*2)
			}
			if err != nil {
				log.Printf("password reset mail: %v", err)
			}
		}()
	}
	return JSON(w, map[string]bool{"ok": true})
}

func resetPassword(a *App, w http.ResponseWriter, r *http.Request) error {
	var in struct{ Token, Password string }
	if err := Decode(w, r, &in); err != nil {
		return err
	}
	if !a.limit.allow("reset|"+a.clientIP(r), 20) {
		return Fail(http.StatusTooManyRequests, "Too many attempts. Try again in 15 minutes")
	}
	if err := checkPasswordRules(in.Password); err != nil {
		return err
	}
	hash, err := a.hashPassword(in.Password)
	if err != nil {
		return err
	}
	tx, err := a.DB.Begin()
	if err != nil {
		return err
	}
	defer tx.Rollback()
	var id int64
	err = tx.QueryRow("DELETE FROM password_resets WHERE token_hash = ? AND expires_at >= unixepoch() RETURNING user_id",
		tokenHash(in.Token)).Scan(&id)
	if errors.Is(err, sql.ErrNoRows) {
		return Fail(http.StatusBadRequest, "This link has expired or was already used")
	}
	if err != nil {
		return err
	}
	if _, err := tx.Exec("UPDATE users SET password_hash = ?, session_epoch = session_epoch + 1 WHERE id = ?", hash, id); err != nil {
		return err
	}
	if err := tx.Commit(); err != nil {
		return err
	}
	return JSON(w, map[string]bool{"ok": true})
}

// changePassword signs out every other session and keeps this one.
func changePassword(a *App, w http.ResponseWriter, r *http.Request) error {
	var in struct{ Current, Password string }
	if err := Decode(w, r, &in); err != nil {
		return err
	}
	u := CurrentUser(r)
	if !a.limit.allow(fmt.Sprintf("change|%d", u.ID), 10) {
		return Fail(http.StatusTooManyRequests, "Too many attempts. Try again in 15 minutes")
	}
	if len(in.Current) > maxPassword || !a.verifyPassword(u.hash, in.Current) {
		return Fail(http.StatusBadRequest, "The current password is wrong")
	}
	if err := checkPasswordRules(in.Password); err != nil {
		return err
	}
	hash, err := a.hashPassword(in.Password)
	if err != nil {
		return err
	}
	if err := a.DB.QueryRow(`UPDATE users SET password_hash = ?, session_epoch = session_epoch + 1
		WHERE id = ? RETURNING session_epoch`, hash, u.ID).Scan(&u.epoch); err != nil {
		return err
	}
	if err := a.signIn(r, u); err != nil {
		return err
	}
	return JSON(w, map[string]bool{"ok": true})
}
