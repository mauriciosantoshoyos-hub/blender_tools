package features

import (
	"bytes"
	"context"
	"database/sql"
	"encoding/json"
	"errors"
	"net/http"
	"strconv"
	"strings"

	"app/internal/core"
)

// readRoutes lists the content read API. Every route is Public: lessons are
// open to everyone, signed in or not.
func readRoutes(e env) []core.Route {
	return []core.Route{
		{Method: "GET", Path: "/api/subjects", Access: core.Public, Handler: e.withSeed(subjectsList)},
		{Method: "GET", Path: "/api/subjects/{subject}", Access: core.Public, Handler: e.withSeed(subjectLoad)},
		{Method: "GET", Path: "/api/lessons/{subject}/{unit}/{lesson}", Access: core.Public, Handler: e.withSeed(lessonLoad)},
		{Method: "GET", Path: "/api/search", Access: core.Public, Handler: e.withSeed(searchHandler)},
		{Method: "GET", Path: "/api/export/{subject}", Access: core.Public, Handler: e.withSeed(exportSubject)},
		{Method: "GET", Path: "/api/visuals", Access: core.Public, Handler: e.raw("application/json", e.Visuals)},
		{Method: "GET", Path: "/api/format", Access: core.Public, Handler: e.raw("text/markdown; charset=utf-8", e.Format)},
	}
}

// envHandler is a handler that also gets the env.
type envHandler func(e env, a *core.App, w http.ResponseWriter, r *http.Request) error

// withSeed returns h as a core.Handler that first makes sure the database
// has the current seed.
func (e env) withSeed(h envHandler) core.Handler {
	return func(a *core.App, w http.ResponseWriter, r *http.Request) error {
		if err := ensureSeed(r.Context(), a.DB, e.seed); err != nil {
			return err
		}
		return h(e, a, w, r)
	}
}

// bind returns h as a core.Handler.
func (e env) bind(h envHandler) core.Handler {
	return func(a *core.App, w http.ResponseWriter, r *http.Request) error { return h(e, a, w, r) }
}

// raw returns a handler that answers with body as contentType.
func (e env) raw(contentType string, body []byte) core.Handler {
	return func(a *core.App, w http.ResponseWriter, r *http.Request) error {
		w.Header().Set("Content-Type", contentType)
		_, err := w.Write(body)
		return err
	}
}

// SubjectView is a subject with its units and their lessons' titles: the
// overview of /api/subjects and /api/subjects/{subject}.
type SubjectView struct {
	ID       string     `json:"id"`
	Title    string     `json:"title"`
	Icon     string     `json:"icon"`
	Hue      int        `json:"hue"`
	Summary  string     `json:"summary"`
	Position int        `json:"position"`
	Edited   bool       `json:"edited"`
	Tracks   []Track    `json:"tracks"`
	Units    []UnitView `json:"units"`
}

// UnitView is one unit in a SubjectView.
type UnitView struct {
	ID       string        `json:"id"`
	Title    string        `json:"title"`
	Track    string        `json:"track"`
	Stage    string        `json:"stage"`
	Summary  string        `json:"summary"`
	Position int           `json:"position"`
	Lessons  []LessonBrief `json:"lessons"`
}

// LessonBrief names a lesson in a UnitView.
type LessonBrief struct {
	ID    string `json:"id"`
	Title string `json:"title"`
}

// LessonLink points at a neighbouring lesson.
type LessonLink struct {
	Subject string `json:"subject"`
	Unit    string `json:"unit"`
	Lesson  string `json:"lesson"`
	Title   string `json:"title"`
}

// LessonView is a whole lesson, as GET /api/lessons/... answers.
type LessonView struct {
	Subject      string          `json:"subject"`
	Unit         string          `json:"unit"`
	ID           string          `json:"id"`
	Title        string          `json:"title"`
	SubjectTitle string          `json:"subject_title"`
	UnitTitle    string          `json:"unit_title"`
	Blocks       json.RawMessage `json:"blocks"`
	Quiz         json.RawMessage `json:"quiz"`
	Prev         *LessonLink     `json:"prev"`
	Next         *LessonLink     `json:"next"`
}

// lessonBriefRow is a lesson's place and title, without its content.
type lessonBriefRow struct {
	Subject, Unit, ID, Title string
}

// assembleSubjects nests units under their subjects and lessons under their
// units. All three lists come in display order.
func assembleSubjects(subjects []SubjectRow, units []UnitRow, lessons []lessonBriefRow) []SubjectView {
	byUnit := map[UnitKey][]LessonBrief{}
	for _, l := range lessons {
		k := UnitKey{l.Subject, l.Unit}
		byUnit[k] = append(byUnit[k], LessonBrief{l.ID, l.Title})
	}
	bySubject := map[string][]UnitView{}
	for _, u := range units {
		bySubject[u.Subject] = append(bySubject[u.Subject], UnitView{ID: u.ID, Title: u.Title, Track: u.Track,
			Stage: u.Stage, Summary: u.Summary, Position: u.Position, Lessons: nonNil(byUnit[u.key()])})
	}
	out := make([]SubjectView, 0, len(subjects))
	for _, s := range subjects {
		var tracks []Track
		json.Unmarshal([]byte(s.Tracks), &tracks) // written by canonicalTracks; bad JSON shows as no tracks
		out = append(out, SubjectView{ID: s.ID, Title: s.Title, Icon: s.Icon, Hue: s.Hue, Summary: s.Summary,
			Position: s.Position, Edited: s.Edited, Tracks: nonNil(tracks), Units: nonNil(bySubject[s.ID])})
	}
	return out
}

// readSubjects returns every subject, or only the one with id only when it
// is not "", in display order.
func readSubjects(ctx context.Context, q querier, only string) ([]SubjectView, error) {
	var subjects []SubjectRow
	var units []UnitRow
	var lessons []lessonBriefRow
	err := scanEach(ctx, q, `SELECT id, position, title, icon, hue, summary, tracks, edited FROM subjects
		WHERE ? = '' OR id = ? ORDER BY position, id`, func(r *sql.Rows) error {
		var s SubjectRow
		err := r.Scan(&s.ID, &s.Position, &s.Title, &s.Icon, &s.Hue, &s.Summary, &s.Tracks, &s.Edited)
		subjects = append(subjects, s)
		return err
	}, only, only)
	if err == nil {
		err = scanEach(ctx, q, `SELECT subject_id, id, position, title, track, stage, summary, edited FROM units
			WHERE ? = '' OR subject_id = ? ORDER BY subject_id, position, id`, func(r *sql.Rows) error {
			var u UnitRow
			err := r.Scan(&u.Subject, &u.ID, &u.Position, &u.Title, &u.Track, &u.Stage, &u.Summary, &u.Edited)
			units = append(units, u)
			return err
		}, only, only)
	}
	if err == nil {
		err = scanEach(ctx, q, `SELECT subject_id, unit_id, id, title FROM lessons
			WHERE ? = '' OR subject_id = ? ORDER BY subject_id, unit_id, position, id`, func(r *sql.Rows) error {
			var l lessonBriefRow
			err := r.Scan(&l.Subject, &l.Unit, &l.ID, &l.Title)
			lessons = append(lessons, l)
			return err
		}, only, only)
	}
	return assembleSubjects(subjects, units, lessons), err
}

// readSubject returns one subject, or a 404 error.
func readSubject(ctx context.Context, q querier, id string) (SubjectView, error) {
	views, err := readSubjects(ctx, q, id)
	if err != nil {
		return SubjectView{}, err
	}
	if len(views) == 0 {
		return SubjectView{}, core.Fail(http.StatusNotFound, "Subject not found")
	}
	return views[0], nil
}

func subjectsList(e env, a *core.App, w http.ResponseWriter, r *http.Request) error {
	views, err := readSubjects(r.Context(), a.DB, "")
	if err != nil {
		return err
	}
	return core.JSON(w, map[string]any{"subjects": views})
}

func subjectLoad(e env, a *core.App, w http.ResponseWriter, r *http.Request) error {
	v, err := readSubject(r.Context(), a.DB, r.PathValue("subject"))
	if err != nil {
		return err
	}
	return core.JSON(w, v)
}

// neighbours returns the lessons before and after key in order, the
// subject's lessons in learning order (units in order, then lessons).
func neighbours(order []lessonBriefRow, key LessonKey) (prev, next *LessonLink) {
	for i, l := range order {
		if (LessonKey{l.Subject, l.Unit, l.ID}) != key {
			continue
		}
		if i > 0 {
			p := order[i-1]
			prev = &LessonLink{p.Subject, p.Unit, p.ID, p.Title}
		}
		if i+1 < len(order) {
			n := order[i+1]
			next = &LessonLink{n.Subject, n.Unit, n.ID, n.Title}
		}
		break
	}
	return prev, next
}

// readLesson returns the whole lesson named by key, or a 404 error.
func readLesson(ctx context.Context, q querier, key LessonKey) (LessonView, error) {
	var v LessonView
	var blocks, quiz string
	err := q.QueryRowContext(ctx, `SELECT l.title, l.blocks, l.quiz, u.title, s.title FROM lessons l
		JOIN units u ON u.subject_id = l.subject_id AND u.id = l.unit_id
		JOIN subjects s ON s.id = l.subject_id
		WHERE l.subject_id = ? AND l.unit_id = ? AND l.id = ?`, key.Subject, key.Unit, key.Lesson).
		Scan(&v.Title, &blocks, &quiz, &v.UnitTitle, &v.SubjectTitle)
	if errors.Is(err, sql.ErrNoRows) {
		return v, core.Fail(http.StatusNotFound, "Lesson not found")
	}
	if err != nil {
		return v, err
	}
	var order []lessonBriefRow
	err = scanEach(ctx, q, `SELECT l.subject_id, l.unit_id, l.id, l.title FROM lessons l
		JOIN units u ON u.subject_id = l.subject_id AND u.id = l.unit_id
		WHERE l.subject_id = ? ORDER BY u.position, u.id, l.position, l.id`, func(r *sql.Rows) error {
		var l lessonBriefRow
		err := r.Scan(&l.Subject, &l.Unit, &l.ID, &l.Title)
		order = append(order, l)
		return err
	}, key.Subject)
	v.Subject, v.Unit, v.ID = key.Subject, key.Unit, key.Lesson
	v.Blocks, v.Quiz = json.RawMessage(blocks), json.RawMessage(quiz)
	v.Prev, v.Next = neighbours(order, key)
	return v, err
}

// lessonKeyOf reads the lesson named by r's path.
func lessonKeyOf(r *http.Request) LessonKey {
	return LessonKey{r.PathValue("subject"), r.PathValue("unit"), r.PathValue("lesson")}
}

func lessonLoad(e env, a *core.App, w http.ResponseWriter, r *http.Request) error {
	v, err := readLesson(r.Context(), a.DB, lessonKeyOf(r))
	if err != nil {
		return err
	}
	return core.JSON(w, v)
}

// searchLimit reads the limit parameter: 10 by default, 1 to 50.
func searchLimit(s string) int {
	n, err := strconv.Atoi(s)
	if err != nil {
		return 10
	}
	return max(1, min(50, n))
}

func searchHandler(e env, a *core.App, w http.ResponseWriter, r *http.Request) error {
	q := r.URL.Query()
	hits, err := searchLessons(r.Context(), a.DB, queryTerms(q.Get("q")), q.Get("subject"), searchLimit(q.Get("limit")))
	if err != nil {
		return err
	}
	return core.JSON(w, map[string]any{"results": hits})
}

// exportDoc rebuilds a subject file from the database, in the seed format.
func exportDoc(ctx context.Context, q querier, id string) (SubjectDoc, error) {
	v, err := readSubject(ctx, q, id)
	if err != nil {
		return SubjectDoc{}, err
	}
	content := map[LessonKey]LessonDoc{}
	err = scanEach(ctx, q, "SELECT unit_id, id, title, blocks, quiz FROM lessons WHERE subject_id = ?", func(r *sql.Rows) error {
		var unit, blocks, quiz string
		var l LessonDoc
		if err := r.Scan(&unit, &l.ID, &l.Title, &blocks, &quiz); err != nil {
			return err
		}
		if err := json.Unmarshal([]byte(blocks), &l.Blocks); err != nil {
			return err
		}
		if err := json.Unmarshal([]byte(quiz), &l.Quiz); err != nil {
			return err
		}
		content[LessonKey{id, unit, l.ID}] = l
		return nil
	}, id)
	return docFromView(v, content), err
}

// docFromView returns the subject file for v, taking each lesson's content
// from lessons.
func docFromView(v SubjectView, lessons map[LessonKey]LessonDoc) SubjectDoc {
	d := SubjectDoc{ID: v.ID, Title: v.Title, Icon: v.Icon, Hue: v.Hue, Position: v.Position, Summary: v.Summary,
		Tracks: v.Tracks, Units: []UnitDoc{}}
	for _, u := range v.Units {
		ud := UnitDoc{ID: u.ID, Title: u.Title, Track: u.Track, Stage: u.Stage, Summary: u.Summary, Lessons: []LessonDoc{}}
		for _, l := range u.Lessons {
			ud.Lessons = append(ud.Lessons, lessons[LessonKey{v.ID, u.ID, l.ID}])
		}
		d.Units = append(d.Units, ud)
	}
	return d
}

// encodeDoc writes d as a subject file: tab-indented like the repo's JSON,
// without escaping <, > and &.
func encodeDoc(d SubjectDoc) ([]byte, error) {
	var buf bytes.Buffer
	enc := json.NewEncoder(&buf)
	enc.SetEscapeHTML(false)
	enc.SetIndent("", "\t")
	err := enc.Encode(d)
	return buf.Bytes(), err
}

func exportSubject(e env, a *core.App, w http.ResponseWriter, r *http.Request) error {
	d, err := exportDoc(r.Context(), a.DB, r.PathValue("subject"))
	if err != nil {
		return err
	}
	body, err := encodeDoc(d)
	if err != nil {
		return err
	}
	w.Header().Set("Content-Type", "application/json")
	// The name is the subject's seed file, so the download drops straight
	// into content/subjects/.
	w.Header().Set("Content-Disposition", `attachment; filename="`+strings.ReplaceAll(d.ID, `"`, "")+`.json"`)
	_, err = w.Write(body)
	return err
}
