package features

import (
	"context"
	"database/sql"
	"encoding/json"
	"errors"
	"net/http"
	"slices"
	"strings"
	"time"

	"app/internal/core"
)

// The content write API, for an assistant (with CONTENT_API_TOKEN) or an
// admin to change lessons. Every write is checked first and answers 400 with
// the problems list; it runs in one transaction, marks what it wrote
// edited = 1 so the seed leaves it alone, keeps search in sync, and a
// delete leaves a tombstone so the seed does not bring the item back.

func writeRoutes(e env) []core.Route {
	return []core.Route{
		{Method: "PUT", Path: "/api/subjects/{subject}", Access: core.Public, Handler: e.writer(putSubject)},
		{Method: "DELETE", Path: "/api/subjects/{subject}", Access: core.Public, Handler: e.writer(deleteSubject)},
		{Method: "PUT", Path: "/api/units/{subject}/{unit}", Access: core.Public, Handler: e.writer(putUnit)},
		{Method: "DELETE", Path: "/api/units/{subject}/{unit}", Access: core.Public, Handler: e.writer(deleteUnit)},
		{Method: "PUT", Path: "/api/lessons/{subject}/{unit}/{lesson}", Access: core.Public, Handler: e.writer(putLesson)},
		{Method: "PUT", Path: "/api/lessons/{subject}/{unit}/{lesson}/quiz", Access: core.Public, Handler: e.writer(putQuiz)},
		{Method: "DELETE", Path: "/api/lessons/{subject}/{unit}/{lesson}", Access: core.Public, Handler: e.writer(deleteLesson)},
	}
}

func unixNow() int64 { return time.Now().Unix() }

// writeHandler does one write in tx and returns the answer to send once it
// is committed. It reads its body from r; w is only for writeProblems.
type writeHandler func(e env, tx *sql.Tx, w http.ResponseWriter, r *http.Request) (any, error)

// writer returns h as a core.Handler that checks access, applies the seed
// (so a write never races a pending seed) and runs h in a transaction.
func (e env) writer(h writeHandler) core.Handler {
	return func(a *core.App, w http.ResponseWriter, r *http.Request) error {
		if err := e.allow(a, r, NeedAdmin); err != nil {
			return err
		}
		if err := ensureSeed(r.Context(), a.DB, e.seed); err != nil {
			return err
		}
		tx, err := a.DB.BeginTx(r.Context(), nil)
		if err != nil {
			return err
		}
		defer tx.Rollback()
		out, err := h(e, tx, w, r)
		if errors.Is(err, errAnswered) {
			return nil
		}
		if err != nil {
			return err
		}
		if err := tx.Commit(); err != nil {
			return err
		}
		return core.JSON(w, out)
	}
}

// errAnswered means the handler has already written its answer (a 400 with
// the problems list): the writer rolls back and adds nothing.
var errAnswered = errors.New("answered")

// writeProblems answers 400 with problems; the error message names the first
// one, for clients that only show the message.
func writeProblems(w http.ResponseWriter, problems []Problem) error {
	w.Header().Set("Content-Type", "application/json")
	w.WriteHeader(http.StatusBadRequest)
	// An encode error here means the client has gone; there is no one to tell.
	json.NewEncoder(w).Encode(map[string]any{"error": "The content has problems: " + problemSummary(problems), "problems": problems})
	return errAnswered
}

// problemSummary returns the first problem as one line, for clients that
// only show the error message.
func problemSummary(problems []Problem) string {
	if len(problems) == 0 {
		return ""
	}
	p := problems[0]
	s := strings.TrimSpace(p.Path + " " + p.Message)
	if len(problems) > 1 {
		s += " (and more)"
	}
	return s
}

// orderPos returns where a written item goes: pos when given, else its
// current place when it exists, else last (after the highest position).
func orderPos(pos *int, current sql.NullInt64, highest sql.NullInt64) int {
	switch {
	case pos != nil:
		return *pos
	case current.Valid:
		return int(current.Int64)
	case highest.Valid:
		return int(highest.Int64) + 1
	}
	return 0
}

// clearTombstone forgets that kind key was deleted, as it now exists again.
func clearTombstone(ctx context.Context, tx *sql.Tx, kind, key string) error {
	_, err := tx.ExecContext(ctx, "DELETE FROM deleted WHERE kind = ? AND key = ?", kind, key)
	return err
}

// addTombstone records that kind key was deleted.
func addTombstone(ctx context.Context, tx *sql.Tx, kind, key string) error {
	_, err := tx.ExecContext(ctx, "INSERT OR IGNORE INTO deleted(kind, key) VALUES (?, ?)", kind, key)
	return err
}

// nullInt reads one nullable integer.
func nullInt(ctx context.Context, tx *sql.Tx, query string, args ...any) (sql.NullInt64, error) {
	var v sql.NullInt64
	err := tx.QueryRowContext(ctx, query, args...).Scan(&v)
	if errors.Is(err, sql.ErrNoRows) {
		return sql.NullInt64{}, nil
	}
	return v, err
}

// subjectInput is the body of PUT /api/subjects/{subject}.
type subjectInput struct {
	Title    string  `json:"title"`
	Icon     string  `json:"icon"`
	Hue      int     `json:"hue"`
	Summary  string  `json:"summary"`
	Position *int    `json:"position"`
	Tracks   []Track `json:"tracks"`
}

// subjectUnits returns the subject's units as (id, track) pairs.
func subjectUnits(ctx context.Context, q querier, subject string) ([]UnitRow, error) {
	var out []UnitRow
	err := scanEach(ctx, q, "SELECT id, track FROM units WHERE subject_id = ?", func(r *sql.Rows) error {
		u := UnitRow{Subject: subject}
		err := r.Scan(&u.ID, &u.Track)
		out = append(out, u)
		return err
	}, subject)
	return out, err
}

// subjectWriteProblems checks a subject write against the units the subject
// already has: branches must start from one of them, and every unit's track
// must still exist.
func subjectWriteProblems(id string, in subjectInput, units []UnitRow) []Problem {
	ids := make([]string, len(units))
	for i, u := range units {
		ids[i] = u.ID
	}
	out := validateSubjectFields(SubjectFields{id, in.Title, in.Icon, in.Hue, in.Summary, in.Tracks}, ids)
	if in.Position != nil && *in.Position < 0 {
		out = append(out, at("position", "must be 0 or more"))
	}
	tracks := trackIDs(in.Tracks)
	for _, u := range units {
		if !slices.Contains(tracks, u.Track) {
			out = append(out, at("tracks", "unit %s uses track %s; keep it or move the unit first", u.ID, u.Track))
		}
	}
	return out
}

func putSubject(e env, tx *sql.Tx, w http.ResponseWriter, r *http.Request) (any, error) {
	var in subjectInput
	if err := core.Decode(w, r, &in); err != nil {
		return nil, err
	}
	ctx, id := r.Context(), r.PathValue("subject")
	units, err := subjectUnits(ctx, tx, id)
	if err != nil {
		return nil, err
	}
	if problems := subjectWriteProblems(id, in, units); len(problems) > 0 {
		return nil, writeProblems(w, problems)
	}
	cur, err := nullInt(ctx, tx, "SELECT position FROM subjects WHERE id = ?", id)
	if err != nil {
		return nil, err
	}
	top, err := nullInt(ctx, tx, "SELECT max(position) FROM subjects")
	if err != nil {
		return nil, err
	}
	tracks, err := canonicalTracks(in.Tracks)
	if err != nil {
		return nil, err
	}
	row := SubjectRow{ID: id, Position: orderPos(in.Position, cur, top), Title: in.Title, Icon: in.Icon, Hue: in.Hue,
		Summary: in.Summary, Tracks: tracks, Edited: true}
	if err := putSubjectRow(ctx, tx, row); err != nil {
		return nil, err
	}
	if err := clearTombstone(ctx, tx, "subject", id); err != nil {
		return nil, err
	}
	v, err := readSubject(ctx, tx, id)
	if err != nil {
		return nil, err
	}
	return v, nil
}

func deleteSubject(e env, tx *sql.Tx, w http.ResponseWriter, r *http.Request) (any, error) {
	ctx, id := r.Context(), r.PathValue("subject")
	res, err := tx.ExecContext(ctx, "DELETE FROM subjects WHERE id = ?", id)
	if err != nil {
		return nil, err
	}
	if n, _ := res.RowsAffected(); n == 0 {
		return nil, core.Fail(http.StatusNotFound, "Subject not found")
	}
	if err := addTombstone(ctx, tx, "subject", id); err != nil {
		return nil, err
	}
	return map[string]any{"deleted": "subject", "subject": id}, nil
}

// unitInput is the body of PUT /api/units/{subject}/{unit}.
type unitInput struct {
	Title    string `json:"title"`
	Track    string `json:"track"`
	Stage    string `json:"stage"`
	Summary  string `json:"summary"`
	Position *int   `json:"position"`
}

// subjectTracks returns the subject's tracks, or a 404 error.
func subjectTracks(ctx context.Context, q querier, subject string) ([]Track, error) {
	var raw string
	err := q.QueryRowContext(ctx, "SELECT tracks FROM subjects WHERE id = ?", subject).Scan(&raw)
	if errors.Is(err, sql.ErrNoRows) {
		return nil, core.Fail(http.StatusNotFound, "Subject not found")
	}
	if err != nil {
		return nil, err
	}
	var tracks []Track
	return tracks, json.Unmarshal([]byte(raw), &tracks)
}

func putUnit(e env, tx *sql.Tx, w http.ResponseWriter, r *http.Request) (any, error) {
	var in unitInput
	if err := core.Decode(w, r, &in); err != nil {
		return nil, err
	}
	ctx, key := r.Context(), UnitKey{r.PathValue("subject"), r.PathValue("unit")}
	tracks, err := subjectTracks(ctx, tx, key.Subject)
	if err != nil {
		return nil, err
	}
	problems := validateUnitFields(UnitFields{key.Unit, in.Title, in.Track, in.Summary}, trackIDs(tracks))
	if in.Position != nil && *in.Position < 0 {
		problems = append(problems, at("position", "must be 0 or more"))
	}
	if len(problems) > 0 {
		return nil, writeProblems(w, problems)
	}
	cur, err := nullInt(ctx, tx, "SELECT position FROM units WHERE subject_id = ? AND id = ?", key.Subject, key.Unit)
	if err != nil {
		return nil, err
	}
	top, err := nullInt(ctx, tx, "SELECT max(position) FROM units WHERE subject_id = ?", key.Subject)
	if err != nil {
		return nil, err
	}
	row := UnitRow{Subject: key.Subject, ID: key.Unit, Position: orderPos(in.Position, cur, top), Title: in.Title,
		Track: in.Track, Stage: in.Stage, Summary: in.Summary, Edited: true}
	if err := putUnitRow(ctx, tx, row); err != nil {
		return nil, err
	}
	if err := clearTombstone(ctx, tx, "unit", key.String()); err != nil {
		return nil, err
	}
	v, err := readSubject(ctx, tx, key.Subject)
	if err != nil {
		return nil, err
	}
	for _, u := range v.Units {
		if u.ID == key.Unit {
			return u, nil
		}
	}
	return nil, errors.New("unit vanished after write") // impossible inside the transaction
}

// branchesFrom returns the tracks that branch off after unit.
func branchesFrom(tracks []Track, unit string) []string {
	var out []string
	for _, t := range tracks {
		if t.From == unit {
			out = append(out, t.ID)
		}
	}
	return out
}

func deleteUnit(e env, tx *sql.Tx, w http.ResponseWriter, r *http.Request) (any, error) {
	ctx, key := r.Context(), UnitKey{r.PathValue("subject"), r.PathValue("unit")}
	tracks, err := subjectTracks(ctx, tx, key.Subject)
	if err != nil {
		return nil, err
	}
	if b := branchesFrom(tracks, key.Unit); len(b) > 0 {
		return nil, writeProblems(w, []Problem{at("tracks", "track %s branches from this unit; change the subject's tracks first", strings.Join(b, ", "))})
	}
	res, err := tx.ExecContext(ctx, "DELETE FROM units WHERE subject_id = ? AND id = ?", key.Subject, key.Unit)
	if err != nil {
		return nil, err
	}
	if n, _ := res.RowsAffected(); n == 0 {
		return nil, core.Fail(http.StatusNotFound, "Unit not found")
	}
	if err := addTombstone(ctx, tx, "unit", key.String()); err != nil {
		return nil, err
	}
	return map[string]any{"deleted": "unit", "subject": key.Subject, "unit": key.Unit}, nil
}

// lessonInput is the body of PUT /api/lessons/{subject}/{unit}/{lesson}.
type lessonInput struct {
	Title    string            `json:"title"`
	Blocks   []json.RawMessage `json:"blocks"`
	Quiz     []Question        `json:"quiz"`
	Position *int              `json:"position"`
}

// unitExists returns a 404 error unless the unit exists.
func unitExists(ctx context.Context, q querier, key UnitKey) error {
	var one int
	err := q.QueryRowContext(ctx, "SELECT 1 FROM units WHERE subject_id = ? AND id = ?", key.Subject, key.Unit).Scan(&one)
	if errors.Is(err, sql.ErrNoRows) {
		return core.Fail(http.StatusNotFound, "Unit not found")
	}
	return err
}

func putLesson(e env, tx *sql.Tx, w http.ResponseWriter, r *http.Request) (any, error) {
	var in lessonInput
	if err := core.Decode(w, r, &in); err != nil {
		return nil, err
	}
	ctx, key := r.Context(), lessonKeyOf(r)
	if err := unitExists(ctx, tx, UnitKey{key.Subject, key.Unit}); err != nil {
		return nil, err
	}
	problems := validateLesson(LessonDoc{ID: key.Lesson, Title: in.Title, Blocks: in.Blocks, Quiz: in.Quiz}, e.catalog)
	if in.Position != nil && *in.Position < 0 {
		problems = append(problems, at("position", "must be 0 or more"))
	}
	if len(problems) > 0 {
		return nil, writeProblems(w, problems)
	}
	cur, err := nullInt(ctx, tx, "SELECT position FROM lessons WHERE subject_id = ? AND unit_id = ? AND id = ?", key.Subject, key.Unit, key.Lesson)
	if err != nil {
		return nil, err
	}
	top, err := nullInt(ctx, tx, "SELECT max(position) FROM lessons WHERE subject_id = ? AND unit_id = ?", key.Subject, key.Unit)
	if err != nil {
		return nil, err
	}
	row, err := lessonRow(key.Subject, key.Unit, LessonDoc{ID: key.Lesson, Title: in.Title, Blocks: in.Blocks, Quiz: in.Quiz}, orderPos(in.Position, cur, top))
	if err != nil {
		return nil, err
	}
	return saveLesson(e, tx, w, r, key, LessonRow{Subject: row.Subject, Unit: row.Unit, ID: row.ID, Position: row.Position,
		Title: row.Title, Blocks: row.Blocks, Quiz: row.Quiz, Edited: true})
}

// saveLesson writes row, clears its tombstone and answers with the lesson.
func saveLesson(e env, tx *sql.Tx, w http.ResponseWriter, r *http.Request, key LessonKey, row LessonRow) (any, error) {
	ctx := r.Context()
	if err := putLessonRow(ctx, tx, row, e.Now()); err != nil {
		return nil, err
	}
	if err := clearTombstone(ctx, tx, "lesson", key.String()); err != nil {
		return nil, err
	}
	v, err := readLesson(ctx, tx, key)
	if err != nil {
		return nil, err
	}
	return v, nil
}

func putQuiz(e env, tx *sql.Tx, w http.ResponseWriter, r *http.Request) (any, error) {
	var quiz []Question
	if err := core.Decode(w, r, &quiz); err != nil {
		return nil, err
	}
	ctx, key := r.Context(), lessonKeyOf(r)
	var row LessonRow
	err := tx.QueryRowContext(ctx, "SELECT position, title, blocks FROM lessons WHERE subject_id = ? AND unit_id = ? AND id = ?",
		key.Subject, key.Unit, key.Lesson).Scan(&row.Position, &row.Title, &row.Blocks)
	if errors.Is(err, sql.ErrNoRows) {
		return nil, core.Fail(http.StatusNotFound, "Lesson not found")
	}
	if err != nil {
		return nil, err
	}
	if problems := under("quiz", validateQuiz(quiz)); len(problems) > 0 {
		return nil, writeProblems(w, problems)
	}
	q, err := canonicalQuiz(quiz)
	if err != nil {
		return nil, err
	}
	return saveLesson(e, tx, w, r, key, LessonRow{Subject: key.Subject, Unit: key.Unit, ID: key.Lesson, Position: row.Position,
		Title: row.Title, Blocks: row.Blocks, Quiz: q, Edited: true})
}

func deleteLesson(e env, tx *sql.Tx, w http.ResponseWriter, r *http.Request) (any, error) {
	ctx, key := r.Context(), lessonKeyOf(r)
	res, err := tx.ExecContext(ctx, "DELETE FROM lessons WHERE subject_id = ? AND unit_id = ? AND id = ?", key.Subject, key.Unit, key.Lesson)
	if err != nil {
		return nil, err
	}
	if n, _ := res.RowsAffected(); n == 0 {
		return nil, core.Fail(http.StatusNotFound, "Lesson not found")
	}
	if err := addTombstone(ctx, tx, "lesson", key.String()); err != nil {
		return nil, err
	}
	return map[string]any{"deleted": "lesson", "subject": key.Subject, "unit": key.Unit, "lesson": key.Lesson}, nil
}
