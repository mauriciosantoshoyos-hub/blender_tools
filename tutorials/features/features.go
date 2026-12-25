// Package features holds everything specific to this app, one file per feature:
// the lesson content (seed, read, search, write API) and Ask.
package features

import (
	"io/fs"
	"log"
	"net/http"
	"os"

	"app/content"
	"app/internal/core"
)

// Deps is what the features need from the outside world. Routes uses the
// real ones; tests pass their own.
type Deps struct {
	Subjects fs.FS               // the subject files (content/subjects)
	Visuals  []byte              // content/visuals.json
	Format   []byte              // content/FORMAT.md
	Figures  fs.FS               // the lesson pictures (content/figures)
	Parts    []byte              // content/parts.json
	Getenv   func(string) string // reads CONTENT_API_TOKEN and the ASK_* variables
	Post     PostFunc            // sends Ask's request to the model provider
	Now      func() int64        // the time in Unix seconds, for updated_at
	Logf     func(format string, args ...any)
}

// DefaultDeps returns the embedded content, the process environment and a
// real HTTP client.
func DefaultDeps() Deps {
	return Deps{Subjects: content.Subjects(), Visuals: content.Visuals(), Format: content.Format(),
		Figures: content.Figures(), Parts: content.Parts(),
		Getenv: os.Getenv, Post: httpPost(&http.Client{Timeout: askTimeout}), Now: unixNow, Logf: log.Printf}
}

// Routes lists every feature's routes. new_feature.sh adds lines at the marker.
func Routes() []core.Route { return RoutesWith(DefaultDeps()) }

// RoutesWith lists every feature's routes, built on d.
func RoutesWith(d Deps) []core.Route {
	e := newEnv(d)
	var all []core.Route
	all = append(all, readRoutes(e)...)
	all = append(all, writeRoutes(e)...)
	all = append(all, askRoutes(e)...)
	all = append(all, figureRoutes(e)...)
	// feature-routes
	return all
}

// env is Deps plus what is worked out from it once at startup. It never
// changes after newEnv returns.
type env struct {
	Deps
	seed    Seed
	catalog Catalog
}

// newEnv loads the catalog and the seed, and logs what is wrong with them.
func newEnv(d Deps) env {
	cat, err := ParseCatalog(d.Visuals)
	if err != nil {
		d.Logf("content: %v", err)
	}
	seed := LoadSeed(d.Subjects, cat, d.Visuals)
	if seed.Err != nil {
		d.Logf("content: seed not applied: %v", seed.Err)
	}
	for _, p := range seed.Problems {
		d.Logf("content: subject kept as it is until fixed: %s", p)
	}
	return env{Deps: d, seed: seed, catalog: cat}
}
