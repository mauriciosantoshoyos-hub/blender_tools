package features

import (
	"encoding/json"
	"fmt"
	"regexp"
	"slices"
	"strings"
)

// The rules here match web/scripts/check-content.js and content/FORMAT.md, so
// content that passes the script passes the API, and the other way round.

// Problem is one thing wrong with submitted content. Path says where, in the
// style units[2].lessons[0].quiz[1].answer; Message says what.
type Problem struct {
	Path    string `json:"path"`
	Message string `json:"message"`
}

// Visual is one entry of content/visuals.json: the props it takes (name to
// description; a description starting "required" marks a required prop) and
// which props hold expressions ("expr", or "fns[].expr" for a field of each
// item of a list prop).
type Visual struct {
	Props     map[string]string `json:"props"`
	ExprProps []string          `json:"exprProps"`
}

// Catalog maps each visual's name to its entry.
type Catalog map[string]Visual

// ParseCatalog reads visuals.json.
func ParseCatalog(raw []byte) (Catalog, error) {
	var c Catalog
	if err := json.Unmarshal(raw, &c); err != nil {
		return nil, fmt.Errorf("visuals.json: %w", err)
	}
	return c, nil
}

var idPattern = regexp.MustCompile(`^[a-z0-9](?:[a-z0-9-]{0,38}[a-z0-9])$`)

// validID reports whether id is lowercase kebab-case, 2 to 40 characters.
func validID(id string) bool { return idPattern.MatchString(id) }

// blockFields lists, for each block type, the fields it may have besides t.
var blockFields = map[string][]string{
	"p": {"text"}, "math": {"text", "note"}, "list": {"items"}, "steps": {"items"},
	"terms": {"items"}, "note": {"text"}, "visual": {"v", "props", "caption"},
	"see": {"subject", "unit", "lesson", "text"},
}

// at returns a Problem.
func at(path, format string, args ...any) Problem {
	return Problem{Path: path, Message: fmt.Sprintf(format, args...)}
}

// under returns ps with prefix put in front of each path.
func under(prefix string, ps []Problem) []Problem {
	out := make([]Problem, len(ps))
	for i, p := range ps {
		switch {
		case p.Path == "":
			out[i] = Problem{prefix, p.Message}
		case strings.HasPrefix(p.Path, "["):
			out[i] = Problem{prefix + p.Path, p.Message}
		default:
			out[i] = Problem{prefix + "." + p.Path, p.Message}
		}
	}
	return out
}

// SubjectFields is what a subject holds besides its units.
type SubjectFields struct {
	ID      string
	Title   string
	Icon    string
	Hue     int
	Summary string
	Tracks  []Track
}

// validateSubjectFields checks a subject's own fields. unitIDs are the units
// the subject has, which branch tracks must start from.
func validateSubjectFields(s SubjectFields, unitIDs []string) []Problem {
	var out []Problem
	if !validID(s.ID) {
		out = append(out, at("id", "must be lowercase kebab-case, 2 to 40 characters"))
	}
	for _, f := range []struct{ name, v string }{{"title", s.Title}, {"icon", s.Icon}, {"summary", s.Summary}} {
		if strings.TrimSpace(f.v) == "" {
			out = append(out, at(f.name, "is required"))
		}
	}
	if s.Hue < 0 || s.Hue > 359 {
		out = append(out, at("hue", "must be 0 to 359"))
	}
	return append(out, validateTracks(s.Tracks, unitIDs)...)
}

// validateTracks checks that the first track is the main line (no from) and
// that each branch starts from one of unitIDs.
func validateTracks(tracks []Track, unitIDs []string) []Problem {
	if len(tracks) == 0 {
		return []Problem{at("tracks", "needs at least the main track")}
	}
	var out []Problem
	if tracks[0].From != "" {
		out = append(out, at("tracks[0].from", "the first track is the main line and has no from"))
	}
	seen := map[string]bool{}
	for i, t := range tracks {
		p := fmt.Sprintf("tracks[%d]", i)
		if t.ID == "" || seen[t.ID] {
			out = append(out, at(p+".id", "is missing or repeated"))
		}
		seen[t.ID] = true
		if t.From != "" && !slices.Contains(unitIDs, t.From) {
			out = append(out, at(p+".from", "names unknown unit %s", t.From))
		}
	}
	return out
}

// trackIDs returns the ids of tracks.
func trackIDs(tracks []Track) []string {
	ids := make([]string, len(tracks))
	for i, t := range tracks {
		ids[i] = t.ID
	}
	return ids
}

// UnitFields is what a unit holds besides its lessons.
type UnitFields struct {
	ID      string
	Title   string
	Track   string
	Summary string
}

// validateUnitFields checks a unit's own fields; tracks are its subject's
// track ids.
func validateUnitFields(u UnitFields, tracks []string) []Problem {
	var out []Problem
	if !validID(u.ID) {
		out = append(out, at("id", "must be lowercase kebab-case, 2 to 40 characters"))
	}
	if !slices.Contains(tracks, u.Track) {
		out = append(out, at("track", "unknown track %s", u.Track))
	}
	if strings.TrimSpace(u.Title) == "" || strings.TrimSpace(u.Summary) == "" {
		out = append(out, at("", "missing title or summary"))
	}
	return out
}

// validateLesson checks a lesson: its id, title, blocks (against the visual
// catalog cat) and quiz.
func validateLesson(l LessonDoc, cat Catalog) []Problem {
	var out []Problem
	if !validID(l.ID) {
		out = append(out, at("id", "must be lowercase kebab-case, 2 to 40 characters"))
	}
	if strings.TrimSpace(l.Title) == "" {
		out = append(out, at("title", "is required"))
	}
	if len(l.Blocks) == 0 {
		out = append(out, at("blocks", "a lesson needs at least one block"))
	}
	for i, b := range l.Blocks {
		out = append(out, under(fmt.Sprintf("blocks[%d]", i), validateBlock(b, cat))...)
	}
	return append(out, under("quiz", validateQuiz(l.Quiz))...)
}

// validateQuiz checks 2 to 5 questions, each with q, why, 2 to 5 unique
// choices and an answer that is one of them.
func validateQuiz(quiz []Question) []Problem {
	var out []Problem
	if len(quiz) < 2 || len(quiz) > 5 {
		out = append(out, at("", "a quiz needs 2 to 5 questions"))
	}
	for i, q := range quiz {
		p := fmt.Sprintf("[%d]", i)
		if strings.TrimSpace(q.Q) == "" || strings.TrimSpace(q.Why) == "" {
			out = append(out, at(p, "missing q or why"))
		}
		switch {
		case len(q.Choices) < 2 || len(q.Choices) > 5:
			out = append(out, at(p+".choices", "needs 2 to 5 choices"))
		case q.Answer == nil || *q.Answer < 0 || *q.Answer >= len(q.Choices):
			out = append(out, at(p+".answer", "must be the index of a choice, from 0"))
		case len(slices.Compact(slices.Sorted(slices.Values(q.Choices)))) != len(q.Choices):
			out = append(out, at(p+".choices", "has duplicate choices"))
		}
	}
	return out
}

// validateSubjectDoc checks a whole subject file.
func validateSubjectDoc(d SubjectDoc, cat Catalog) []Problem {
	unitIDs := make([]string, len(d.Units))
	for i, u := range d.Units {
		unitIDs[i] = u.ID
	}
	out := validateSubjectFields(SubjectFields{d.ID, d.Title, d.Icon, d.Hue, d.Summary, d.Tracks}, unitIDs)
	tracks := trackIDs(d.Tracks)
	seenUnit := map[string]bool{}
	for ui, u := range d.Units {
		up := fmt.Sprintf("units[%d]", ui)
		if seenUnit[u.ID] {
			out = append(out, at(up+".id", "duplicate id %s", u.ID))
		}
		seenUnit[u.ID] = true
		out = append(out, under(up, validateUnitFields(UnitFields{u.ID, u.Title, u.Track, u.Summary}, tracks))...)
		if len(u.Lessons) == 0 {
			out = append(out, at(up+".lessons", "a unit needs at least one lesson"))
		}
		seenLesson := map[string]bool{}
		for li, l := range u.Lessons {
			lp := fmt.Sprintf("%s.lessons[%d]", up, li)
			if seenLesson[l.ID] {
				out = append(out, at(lp+".id", "duplicate id %s", l.ID))
			}
			seenLesson[l.ID] = true
			out = append(out, under(lp, validateLesson(l, cat))...)
		}
	}
	return out
}

// Block is a parsed block, with the fields that carry text. Only the fields
// of its type T are set.
type Block struct {
	T       string
	Text    string
	Note    string
	Caption string
	Items   []string
	Terms   [][2]string
}

// parseBlock reads the text-carrying fields of a block. It returns false
// when raw is not a JSON object with a string t.
func parseBlock(raw json.RawMessage) (Block, bool) {
	var b struct {
		T       string            `json:"t"`
		Text    string            `json:"text"`
		Note    string            `json:"note"`
		Caption string            `json:"caption"`
		Items   []json.RawMessage `json:"items"`
	}
	if err := json.Unmarshal(raw, &b); err != nil || b.T == "" {
		return Block{}, false
	}
	out := Block{T: b.T, Text: b.Text, Note: b.Note, Caption: b.Caption}
	for _, it := range b.Items {
		var s string
		var pair [2]string
		switch {
		case json.Unmarshal(it, &s) == nil:
			out.Items = append(out.Items, s)
		case json.Unmarshal(it, &pair) == nil:
			out.Terms = append(out.Terms, pair)
		}
	}
	return out, true
}

// validateBlock checks one block's type, fields and, for a visual, its
// name, props and expressions against cat.
func validateBlock(raw json.RawMessage, cat Catalog) []Problem {
	var fields map[string]json.RawMessage
	if err := json.Unmarshal(raw, &fields); err != nil {
		return []Problem{at("", "a block must be a JSON object")}
	}
	var t string
	json.Unmarshal(fields["t"], &t) // a missing or non-string t reads as "" and is reported below
	allowed, ok := blockFields[t]
	if !ok {
		return []Problem{at("t", "unknown block type %q", t)}
	}
	var out []Problem
	for _, k := range slices.Sorted(mapKeys(fields)) {
		if k != "t" && !slices.Contains(allowed, k) {
			out = append(out, at(k, "unknown field for a %s block", t))
		}
	}
	out = append(out, checkStringFields(fields, allowed)...)
	switch t {
	case "list", "steps":
		out = append(out, checkItems(fields["items"], false)...)
	case "terms":
		out = append(out, checkItems(fields["items"], true)...)
	case "visual":
		out = append(out, checkVisual(fields, cat)...)
	}
	return out
}

// mapKeys returns an iterator over m's keys.
func mapKeys[V any](m map[string]V) func(yield func(string) bool) {
	return func(yield func(string) bool) {
		for k := range m {
			if !yield(k) {
				return
			}
		}
	}
}

// checkStringFields reports fields among allowed that are present but not
// strings. items and props have their own checks.
func checkStringFields(fields map[string]json.RawMessage, allowed []string) []Problem {
	var out []Problem
	for _, k := range allowed {
		raw, present := fields[k]
		if !present || k == "items" || k == "props" {
			continue
		}
		var s string
		if json.Unmarshal(raw, &s) != nil {
			out = append(out, at(k, "must be text"))
		}
	}
	return out
}

// checkItems checks a list, steps or terms block's items: a non-empty list
// of strings, or of [term, meaning] pairs when pairs is set.
func checkItems(raw json.RawMessage, pairs bool) []Problem {
	if pairs {
		var items [][]string
		if json.Unmarshal(raw, &items) != nil || len(items) == 0 {
			return []Problem{at("items", "needs a list of [term, meaning] pairs")}
		}
		for i, p := range items {
			if len(p) != 2 {
				return []Problem{at(fmt.Sprintf("items[%d]", i), "terms are [term, meaning] pairs")}
			}
		}
		return nil
	}
	var items []string
	if json.Unmarshal(raw, &items) != nil || len(items) == 0 {
		return []Problem{at("items", "needs a non-empty list of text items")}
	}
	return nil
}

// checkVisual checks a visual block's name, props and expressions.
func checkVisual(fields map[string]json.RawMessage, cat Catalog) []Problem {
	var name string
	json.Unmarshal(fields["v"], &name) // non-text v is reported by checkStringFields
	meta, ok := cat[name]
	if !ok {
		return []Problem{at("v", "unknown visual %q (see /api/visuals)", name)}
	}
	props := map[string]json.RawMessage{}
	if raw, present := fields["props"]; present && json.Unmarshal(raw, &props) != nil {
		return []Problem{at("props", "must be an object")}
	}
	var out []Problem
	for _, k := range slices.Sorted(mapKeys(props)) {
		if _, known := meta.Props[k]; !known {
			out = append(out, at("props."+k, "%s has no prop %s", name, k))
		}
	}
	for _, k := range slices.Sorted(mapKeys(meta.Props)) {
		if _, given := props[k]; strings.HasPrefix(meta.Props[k], "required") && !given {
			out = append(out, at("props."+k, "%s needs %s", name, k))
		}
	}
	for _, e := range exprsOf(props, meta.ExprProps) {
		if _, err := ParseExpr(e.source); err != nil {
			out = append(out, at("props."+e.path, "expression %q: %s", e.source, err.Error()))
		}
	}
	return out
}

// exprAt is one expression found in a visual's props and where it is.
type exprAt struct{ path, source string }

// exprsOf returns the expressions in props named by paths: "expr" for a
// prop, "fns[].expr" for the expr field of each item of the list prop fns.
// Values that are empty or not text are skipped, as the script does.
func exprsOf(props map[string]json.RawMessage, paths []string) []exprAt {
	var out []exprAt
	for _, p := range paths {
		list, field, isList := strings.Cut(p, "[].")
		if !isList {
			var s string
			if json.Unmarshal(props[p], &s) == nil && s != "" {
				out = append(out, exprAt{p, s})
			}
			continue
		}
		var items []map[string]json.RawMessage
		json.Unmarshal(props[list], &items) // a missing or odd list has no expressions to check
		for i, it := range items {
			var s string
			if json.Unmarshal(it[field], &s) == nil && s != "" {
				out = append(out, exprAt{fmt.Sprintf("%s[%d].%s", list, i, field), s})
			}
		}
	}
	return out
}
