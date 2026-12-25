// Package core is the part that is identical in every app made with go-skill:
// config, database, sessions, login, admin, mail and static files.
// Do not edit it inside an app. Change it in the skill and run update_app.sh.
package core

import (
	"context"
	"database/sql"
	"fmt"
	"io/fs"
	"log"
	"net"
	"net/http"
	"strings"
	"time"

	"github.com/alexedwards/scs/sqlite3store"
	"github.com/alexedwards/scs/v2"
)

type App struct {
	DB      *sql.DB
	Config  Config
	Version string
	Routes  []Route // core and feature routes together

	sessions *scs.SessionManager
	store    *sqlite3store.SQLite3Store
	limit    *limiter
	hashSlot chan struct{}
	sendMail func(to, subject, body string) error
	handler  http.Handler
}

// New opens the database, applies migrations (the core and app tables, as
// NNNN_name.sql files) and builds the handler.
func New(cfg Config, version string, migrations, ui fs.FS, features []Route) (*App, error) {
	db, err := openDB(cfg.DataDir)
	if err != nil {
		return nil, fmt.Errorf("database: %w", err)
	}
	if err := migrate(db, migrations); err != nil {
		db.Close()
		return nil, err
	}
	a := &App{DB: db, Config: cfg, Version: version, limit: newLimiter(), hashSlot: make(chan struct{}, 4)}
	a.sendMail = a.smtpSend
	a.store = sqlite3store.New(db)
	s := scs.New()
	s.Store = a.store
	s.Lifetime = 30 * 24 * time.Hour
	s.IdleTimeout = 7 * 24 * time.Hour
	s.HashTokenInStore = true
	s.Cookie.Name = "session"
	s.Cookie.HttpOnly = true
	s.Cookie.SameSite = http.SameSiteLaxMode
	s.Cookie.Secure = cfg.Secure()
	if cfg.Secure() {
		s.Cookie.Name = "__Host-session"
	}
	a.sessions = s

	a.Routes = append(append(authRoutes(), adminRoutes()...), features...)
	api := http.NewServeMux()
	for _, rt := range a.Routes {
		if !strings.HasPrefix(rt.Path, "/api/") {
			a.Close()
			return nil, fmt.Errorf("route %s must start with /api/", rt.Path)
		}
		api.Handle(rt.Method+" "+rt.Path, a.wrap(rt))
	}
	api.HandleFunc("/api/", func(w http.ResponseWriter, r *http.Request) {
		writeError(w, r, Fail(http.StatusNotFound, "Not found"))
	})

	static, csp, err := staticHandler(ui)
	if err != nil {
		a.Close()
		return nil, err
	}
	root := http.NewServeMux()
	health := healthBody(cfg.Build, time.Now().UTC().Format(time.RFC3339))
	root.HandleFunc("GET /healthz", func(w http.ResponseWriter, r *http.Request) {
		if err := a.DB.PingContext(r.Context()); err != nil {
			http.Error(w, "database", http.StatusServiceUnavailable)
			return
		}
		JSON(w, health)
	})
	root.Handle("/api/", http.NewCrossOriginProtection().Handler(s.LoadAndSave(api)))
	root.Handle("/", static)
	a.handler = securityHeaders(csp, cfg.Secure(), root)
	return a, nil
}

// healthBody is the /healthz reply: exactly the four keys AppManager checks.
// started is when the server started, in RFC 3339.
func healthBody(b Build, started string) map[string]string {
	commit := b.Commit
	if commit == "" {
		commit = "unknown"
	}
	return map[string]string{"status": "ok", "commit": commit, "version": b.Release, "started": started}
}

func (a *App) Handler() http.Handler { return a.handler }

func (a *App) Close() {
	a.store.StopCleanup()
	a.DB.Close()
}

// SetMailer replaces mail delivery. Used by tests.
func (a *App) SetMailer(f func(to, subject, body string) error) { a.sendMail = f }

func securityHeaders(csp string, secure bool, next http.Handler) http.Handler {
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		h := w.Header()
		h.Set("Content-Security-Policy", csp)
		h.Set("X-Content-Type-Options", "nosniff")
		h.Set("Referrer-Policy", "same-origin")
		if secure {
			h.Set("Strict-Transport-Security", "max-age=31536000")
		}
		next.ServeHTTP(w, r)
	})
}

// Serve runs until ctx ends, then lets open requests finish.
func (a *App) Serve(ctx context.Context) error {
	srv := &http.Server{Addr: a.Config.Listen, Handler: a.handler,
		ReadHeaderTimeout: 5 * time.Second, ReadTimeout: 30 * time.Second,
		WriteTimeout: 60 * time.Second, IdleTimeout: 2 * time.Minute}
	failed := make(chan error, 1)
	go func() { failed <- srv.ListenAndServe() }()
	log.Printf("version %s listening on %s for %s", a.Version, a.Config.Listen, a.Config.URL)
	select {
	case err := <-failed:
		return err
	case <-ctx.Done():
	}
	stop, cancel := context.WithTimeout(context.Background(), 8*time.Second)
	defer cancel()
	return srv.Shutdown(stop)
}

// dialHost returns the address to reach a server that listens on host. A server
// on every interface (an empty host, 0.0.0.0 or ::) answers on 127.0.0.1; one
// on a single address, such as 127.0.0.2, answers only there.
func dialHost(host string) string {
	if ip := net.ParseIP(host); host == "" || ip != nil && ip.IsUnspecified() {
		return "127.0.0.1"
	}
	return host
}

// CheckHealth asks the server listening on listen (host:port) whether it is healthy.
func CheckHealth(listen string) error {
	if listen == "" {
		listen = "127.0.0.1:8080"
	}
	host, port, err := net.SplitHostPort(listen)
	if err != nil {
		return err
	}
	c := http.Client{Timeout: 3 * time.Second}
	res, err := c.Get("http://" + net.JoinHostPort(dialHost(host), port) + "/healthz")
	if err != nil {
		return err
	}
	defer res.Body.Close()
	if res.StatusCode != http.StatusOK {
		return fmt.Errorf("unhealthy: %s", res.Status)
	}
	return nil
}
