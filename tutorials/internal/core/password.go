package core

import (
	"crypto/pbkdf2"
	"crypto/rand"
	"crypto/sha256"
	"crypto/subtle"
	"encoding/base64"
	"fmt"
	"net/http"
	"strconv"
	"strings"
	"sync"
	"time"
	"unicode/utf8"
)

const (
	hashRounds  = 600_000 // OWASP figure for PBKDF2-HMAC-SHA256
	minPassword = 12
	maxPassword = 256
)

func checkPasswordRules(pw string) error {
	if n := utf8.RuneCountInString(pw); n < minPassword || len(pw) > maxPassword {
		return Fail(http.StatusBadRequest, "Use %d to %d characters for the password", minPassword, maxPassword)
	}
	return nil
}

// derive is slow on purpose, so only a few may run at the same time.
func (a *App) derive(pw string, salt []byte, rounds int) ([]byte, error) {
	a.hashSlot <- struct{}{}
	defer func() { <-a.hashSlot }()
	return pbkdf2.Key(sha256.New, pw, salt, rounds, 32)
}

func (a *App) hashPassword(pw string) (string, error) {
	salt := make([]byte, 16)
	rand.Read(salt) // never fails since Go 1.24
	key, err := a.derive(pw, salt, hashRounds)
	if err != nil {
		return "", err
	}
	enc := base64.RawStdEncoding
	return fmt.Sprintf("pbkdf2-sha256$%d$%s$%s", hashRounds, enc.EncodeToString(salt), enc.EncodeToString(key)), nil
}

// verifyPassword does the same work for an empty or broken hash, so response
// time does not reveal whether an account exists.
func (a *App) verifyPassword(stored, pw string) bool {
	salt, want, rounds := make([]byte, 16), []byte(nil), hashRounds
	if p := strings.Split(stored, "$"); len(p) == 4 && p[0] == "pbkdf2-sha256" {
		n, err1 := strconv.Atoi(p[1])
		s, err2 := base64.RawStdEncoding.DecodeString(p[2])
		k, err3 := base64.RawStdEncoding.DecodeString(p[3])
		if err1 == nil && err2 == nil && err3 == nil && n > 0 {
			salt, want, rounds = s, k, n
		}
	}
	got, err := a.derive(pw, salt, rounds)
	return err == nil && len(want) == 32 && subtle.ConstantTimeCompare(got, want) == 1
}

// limiter counts attempts per key in fixed windows. It lives in memory.
type limiter struct {
	mu   sync.Mutex
	hits map[string]window
}

type window struct {
	count int
	ends  time.Time
}

const limitWindow = 15 * time.Minute

func newLimiter() *limiter { return &limiter{hits: map[string]window{}} }

func (l *limiter) allow(key string, max int) bool {
	l.mu.Lock()
	defer l.mu.Unlock()
	now := time.Now()
	if len(l.hits) > 10_000 {
		for k, w := range l.hits {
			if now.After(w.ends) {
				delete(l.hits, k)
			}
		}
	}
	w := l.hits[key]
	if now.After(w.ends) {
		w = window{ends: now.Add(limitWindow)}
	}
	w.count++
	l.hits[key] = w
	return w.count <= max
}

func (l *limiter) reset(key string) {
	l.mu.Lock()
	defer l.mu.Unlock()
	delete(l.hits, key)
}
