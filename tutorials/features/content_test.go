package features

import (
	"encoding/json"
	"io/fs"
	"net/http"
	"slices"
	"strings"
	"testing"

	"app/content"
)

// lessonsOf returns every lesson of the shipped subjects by its key
// "subject/unit/lesson".
func lessonsOf(t *testing.T) map[string]LessonDoc {
	t.Helper()
	files, err := fs.Glob(content.Subjects(), "*.json")
	if err != nil || len(files) == 0 {
		t.Fatalf("subjects: %v %v", files, err)
	}
	out := map[string]LessonDoc{}
	for _, name := range files {
		raw, err := fs.ReadFile(content.Subjects(), name)
		if err != nil {
			t.Fatal(err)
		}
		var d SubjectDoc
		if err := json.Unmarshal(raw, &d); err != nil {
			t.Fatalf("%s: %v", name, err)
		}
		for _, u := range d.Units {
			for _, l := range u.Lessons {
				out[d.ID+"/"+u.ID+"/"+l.ID] = l
			}
		}
	}
	return out
}

// TestLinksLeadSomewhere checks every "see" link in the shipped lessons.
func TestLinksLeadSomewhere(t *testing.T) {
	lessons := lessonsOf(t)
	known := map[string]bool{}
	for key := range lessons {
		subject, rest, _ := strings.Cut(key, "/")
		unit, _, _ := strings.Cut(rest, "/")
		known[subject], known[subject+"/"+unit], known[key] = true, true, true
	}
	for key, l := range lessons {
		for _, raw := range l.Blocks {
			var b struct{ T, Subject, Unit, Lesson string }
			if json.Unmarshal(raw, &b) != nil || b.T != "see" {
				continue
			}
			parts := slices.DeleteFunc([]string{b.Subject, b.Unit, b.Lesson}, func(s string) bool { return s == "" })
			if to := strings.Join(parts, "/"); !known[to] {
				t.Errorf("%s links to %s, which doesn't exist", key, to)
			}
		}
	}
}

// parts mirrors content/parts.json.
type parts struct {
	Version string
	Groups  []struct {
		ID, Title, Note string
		Items           [][3]string
	}
}

// TestEverythingIsExplained checks that each part of Blender in parts.json has
// a text and a lesson, and that every lesson can be found from there (guided
// projects are reached from the home page).
func TestEverythingIsExplained(t *testing.T) {
	var p parts
	if err := json.Unmarshal(content.Parts(), &p); err != nil {
		t.Fatal(err)
	}
	lessons := lessonsOf(t)
	reached, count := map[string]bool{}, 0
	for _, g := range p.Groups {
		seen := map[string]bool{}
		for _, it := range g.Items {
			count++
			if it[0] == "" || it[1] == "" || seen[it[0]] {
				t.Errorf("%s: %q is repeated or has no text", g.ID, it[0])
			}
			seen[it[0]], reached[it[2]] = true, true
			if _, ok := lessons[it[2]]; !ok {
				t.Errorf("%s: %s points to %s, which doesn't exist", g.ID, it[0], it[2])
			}
		}
	}
	if count < 1400 {
		t.Errorf("only %d parts: the list lost some", count)
	}
	for key := range lessons {
		if !reached[key] && !strings.HasPrefix(key, "projects/") {
			t.Errorf("%s isn't reached from parts.json", key)
		}
	}
}

// TestFigures checks the picture route: a real picture, a missing one, and
// names that try to leave the folder.
func TestFigures(t *testing.T) {
	s := newServer(t, nil, noPost(t))
	names, err := fs.Glob(content.Figures(), "*.webp")
	if err != nil || len(names) == 0 {
		t.Fatalf("no figures: %v", err)
	}
	for path, want := range map[string]int{
		"/api/figures/" + names[0]:            http.StatusOK,
		"/api/figures/nope.webp":              http.StatusNotFound,
		"/api/figures/..%2Fparts.json":        http.StatusNotFound,
		"/api/figures/" + names[0] + ".extra": http.StatusNotFound,
	} {
		if got := send(t, s, nil, "GET", path, nil, nil).Status; got != want {
			t.Errorf("GET %s: %d, want %d", path, got, want)
		}
	}
}
