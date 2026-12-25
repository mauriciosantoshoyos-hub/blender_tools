package core

import (
	"database/sql"
	"errors"
	"fmt"
	"log"
	"net/http"
	"regexp"
	"strconv"
	"strings"
	"time"
)

const inviteValid = 24 * time.Hour

var usernameOK = regexp.MustCompile(`^[a-zA-Z0-9][a-zA-Z0-9._-]{1,31}$`)

func adminRoutes() []Route {
	return []Route{
		{"GET", "/api/admin/users", Admin, listUsers},
		{"POST", "/api/admin/users", Admin, createUser},
		{"PATCH", "/api/admin/users/{id}", Admin, updateUser},
		{"DELETE", "/api/admin/users/{id}", Admin, deleteUser},
		{"POST", "/api/admin/users/{id}/reset", Admin, sendReset},
	}
}

func (a *App) addUser(username, email string, admin bool) (*Account, error) {
	username = strings.TrimSpace(username)
	if !usernameOK.MatchString(username) {
		return nil, Fail(http.StatusBadRequest, "Usernames need 2 to 32 letters, digits, dots, dashes or underscores")
	}
	email, ok := cleanEmail(email)
	if !ok {
		return nil, Fail(http.StatusBadRequest, "That email address is not valid")
	}
	u, err := scanAccount(a.DB.QueryRow(`INSERT INTO users(username, email, is_admin) VALUES (?, ?, ?)
		ON CONFLICT DO NOTHING RETURNING `+accountCols, username, email, admin))
	if err == nil && u == nil {
		return nil, Fail(http.StatusConflict, "That username or email is already in use")
	}
	return u, err
}

// CreateAdmin makes the first admin from the command line.
func (a *App) CreateAdmin(username, email string) (string, error) {
	u, err := a.addUser(username, email, true)
	if err != nil {
		return "", err
	}
	return a.newResetLink(u.ID, inviteValid)
}

// EnsureFirstAdmin creates ad as an admin with its password when the
// database has no users yet, so a host can deploy the app and sign in without
// a mail link. It does nothing when ad.Password is empty or any user exists.
func (a *App) EnsureFirstAdmin(ad FirstAdmin) error {
	if ad.Password == "" {
		return nil
	}
	var users int
	if err := a.DB.QueryRow("SELECT count(*) FROM users").Scan(&users); err != nil || users > 0 {
		return err
	}
	if err := checkPasswordRules(ad.Password); err != nil {
		return fmt.Errorf("ADMIN_PASSWORD: %w", err)
	}
	if !usernameOK.MatchString(ad.Username) {
		return fmt.Errorf("ADMIN_USERNAME %q: use 2 to 32 letters, digits, dots, dashes or underscores", ad.Username)
	}
	email, ok := cleanEmail(ad.Email)
	if !ok {
		return fmt.Errorf("ADMIN_EMAIL %q is not a valid address", ad.Email)
	}
	hash, err := a.hashPassword(ad.Password)
	if err != nil {
		return err
	}
	// The NOT EXISTS keeps this to one admin even if two processes start at once.
	res, err := a.DB.Exec(`INSERT INTO users(username, email, is_admin, password_hash)
		SELECT ?, ?, 1, ? WHERE NOT EXISTS (SELECT 1 FROM users)`, ad.Username, email, hash)
	if err != nil {
		return err
	}
	if n, _ := res.RowsAffected(); n == 1 {
		log.Printf("created admin %s from ADMIN_PASSWORD", ad.Username)
	}
	return nil
}

func listUsers(a *App, w http.ResponseWriter, r *http.Request) error {
	rows, err := a.DB.QueryContext(r.Context(), "SELECT "+accountCols+" FROM users ORDER BY username")
	if err != nil {
		return err
	}
	defer rows.Close()
	users := []*Account{}
	for rows.Next() {
		u, err := scanAccount(rows)
		if err != nil {
			return err
		}
		users = append(users, u)
	}
	if err := rows.Err(); err != nil {
		return err
	}
	return JSON(w, map[string]any{"users": users})
}

func createUser(a *App, w http.ResponseWriter, r *http.Request) error {
	var in struct {
		Username, Email string
		IsAdmin         bool `json:"is_admin"`
	}
	if err := Decode(w, r, &in); err != nil {
		return err
	}
	u, err := a.addUser(in.Username, in.Email, in.IsAdmin)
	if err != nil {
		return err
	}
	sent := true
	if err := a.mailResetLink(u, "Your new account", inviteValid); err != nil {
		log.Printf("invite mail: %v", err)
		sent = false
	}
	return JSON(w, map[string]any{"user": u, "mail_sent": sent})
}

func pathUser(r *http.Request) (int64, error) {
	id, err := strconv.ParseInt(r.PathValue("id"), 10, 64)
	if err != nil {
		return 0, Fail(http.StatusNotFound, "No such user")
	}
	return id, nil
}

// changeUser runs one change and undoes it if no active admin would be left.
func (a *App) changeUser(query string, args ...any) error {
	tx, err := a.DB.Begin()
	if err != nil {
		return err
	}
	defer tx.Rollback()
	res, err := tx.Exec(query, args...)
	if err != nil {
		return err
	}
	if n, _ := res.RowsAffected(); n == 0 {
		return Fail(http.StatusNotFound, "No such user")
	}
	var one int
	err = tx.QueryRow("SELECT 1 FROM users WHERE is_admin = 1 AND disabled = 0 LIMIT 1").Scan(&one)
	if errors.Is(err, sql.ErrNoRows) {
		return Fail(http.StatusConflict, "At least one active admin is needed")
	}
	if err != nil {
		return err
	}
	return tx.Commit()
}

func updateUser(a *App, w http.ResponseWriter, r *http.Request) error {
	id, err := pathUser(r)
	if err != nil {
		return err
	}
	var in struct {
		IsAdmin  *bool `json:"is_admin"`
		Disabled *bool `json:"disabled"`
	}
	if err := Decode(w, r, &in); err != nil {
		return err
	}
	if err := a.changeUser(`UPDATE users SET is_admin = COALESCE(?, is_admin), disabled = COALESCE(?, disabled),
		session_epoch = session_epoch + COALESCE(?, 0) WHERE id = ?`, in.IsAdmin, in.Disabled, in.Disabled, id); err != nil {
		return err
	}
	return JSON(w, map[string]bool{"ok": true})
}

func deleteUser(a *App, w http.ResponseWriter, r *http.Request) error {
	id, err := pathUser(r)
	if err != nil {
		return err
	}
	if err := a.changeUser("DELETE FROM users WHERE id = ?", id); err != nil {
		return err
	}
	return JSON(w, map[string]bool{"ok": true})
}

func sendReset(a *App, w http.ResponseWriter, r *http.Request) error {
	id, err := pathUser(r)
	if err != nil {
		return err
	}
	u, err := scanAccount(a.DB.QueryRow("SELECT "+accountCols+" FROM users WHERE id = ?", id))
	if err != nil {
		return err
	}
	if u == nil {
		return Fail(http.StatusNotFound, "No such user")
	}
	if err := a.mailResetLink(u, "Set your password", inviteValid); err != nil {
		log.Printf("reset mail: %v", err)
		return Fail(http.StatusBadGateway, "The mail could not be sent")
	}
	return JSON(w, map[string]bool{"ok": true})
}
