package features

import (
	"io/fs"
	"net/http"
	"regexp"

	"app/internal/core"
)

// figureRoutes lists the lesson pictures and the list of everything in
// Blender. Both are Public, like the lessons.
func figureRoutes(e env) []core.Route {
	return []core.Route{
		{Method: "GET", Path: "/api/figures/{name}", Access: core.Public, Handler: e.bind(figureLoad)},
		{Method: "GET", Path: "/api/parts", Access: core.Public, Handler: e.raw("application/json", e.Parts)},
	}
}

var figureName = regexp.MustCompile(`^[a-z0-9][a-z0-9-]*\.webp$`)

// figureLoad answers with one picture. Browsers may keep it for a day.
func figureLoad(e env, a *core.App, w http.ResponseWriter, r *http.Request) error {
	name := r.PathValue("name")
	if !figureName.MatchString(name) {
		return core.Fail(http.StatusNotFound, "Picture not found")
	}
	body, err := fs.ReadFile(e.Figures, name)
	if err != nil {
		return core.Fail(http.StatusNotFound, "Picture not found")
	}
	w.Header().Set("Content-Type", "image/webp")
	w.Header().Set("Cache-Control", "public, max-age=86400")
	_, err = w.Write(body)
	return err
}
