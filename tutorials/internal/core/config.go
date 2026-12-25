package core

import (
	"errors"
	"fmt"
	"net/url"
	"os"
	"strings"
)

// Config comes only from environment variables (see app.env.example).
type Config struct {
	URL        string // public address, no trailing slash
	Listen     string
	DataDir    string
	TrustProxy bool
	SMTP       SMTP
	Admin      FirstAdmin // first admin, made from ADMIN_PASSWORD while there are no users
	Build      Build      // set by main from build flags, not from the environment
}

type SMTP struct{ Host, Port, User, Pass, From string }

// FirstAdmin is the account EnsureFirstAdmin creates. An empty Password means none.
type FirstAdmin struct{ Username, Email, Password string }

// Build identifies the running code for /healthz. Release is vX.Y.Z or empty.
type Build struct{ Commit, Release string }

func (c Config) Secure() bool { return strings.HasPrefix(c.URL, "https://") }

func env(key, fallback string) string {
	if v := os.Getenv(key); v != "" {
		return v
	}
	return fallback
}

func LoadConfig() (Config, error) {
	c := Config{
		URL:        strings.TrimRight(env("APP_URL", "http://localhost:8080"), "/"),
		Listen:     ListenAddr(),
		DataDir:    env("DATA_DIR", "data"),
		TrustProxy: os.Getenv("TRUST_PROXY") == "true",
		SMTP: SMTP{Host: os.Getenv("SMTP_HOST"), Port: env("SMTP_PORT", "587"),
			User: os.Getenv("SMTP_USER"), Pass: os.Getenv("SMTP_PASS"), From: os.Getenv("SMTP_FROM")},
	}
	u, err := url.Parse(c.URL)
	if err != nil || u.Host == "" || (u.Scheme != "http" && u.Scheme != "https") {
		return c, fmt.Errorf("APP_URL %q must look like https://app.example.com", c.URL)
	}
	c.Admin = FirstAdmin{Username: env("ADMIN_USERNAME", "admin"),
		Email: env("ADMIN_EMAIL", "admin@"+u.Hostname()), Password: os.Getenv("ADMIN_PASSWORD")}
	if c.Secure() && c.SMTP.Host == "" {
		return c, errors.New("SMTP_HOST is required when APP_URL is https://")
	}
	if c.SMTP.Host != "" && c.SMTP.From == "" {
		return c, errors.New("SMTP_FROM is required when SMTP_HOST is set")
	}
	return c, nil
}

// ListenAddr is LISTEN if set, else every interface on PORT (what a host such
// as AppManager sets), else 127.0.0.1:8080.
func ListenAddr() string {
	if v := os.Getenv("LISTEN"); v != "" {
		return v
	}
	if p := os.Getenv("PORT"); p != "" {
		return ":" + p
	}
	return "127.0.0.1:8080"
}
