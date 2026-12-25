package features

import (
	"context"
	"crypto/sha256"
	"database/sql"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"io/fs"
	"slices"
	"strings"
)

// Seeding: content/subjects/*.json is copied into the database, which is the
// source of truth after that. The seed is applied again whenever its hash
// changes (a new build), following these rules:
//   - a row the seed has and the database lacks is added, unless a tombstone
//     says the API deleted it;
//   - a row with edited = 0 is brought up to the seed's version, position too;
//   - a row with edited = 1 (written by the API) is never touched, except
//     that once the seed holds exactly the same content (the edit was
//     exported into the repo) it goes back to edited = 0, so later seed
//     changes reach it again;
//   - a row with edited = 0 that the seed no longer has is deleted, unless
//     edited rows still hang under it.

// seedFormat changes when the way the seed is stored or indexed changes, so
// a new build re-applies the seed even if the files are the same.
const seedFormat = "tutorials-seed-1"

// Seed is the embedded content, loaded once at startup.
type Seed struct {
	Subjects []SeedSubject
	// Held lists subjects whose file is there but has problems. Their rows are
	// left exactly as they are until the file is fixed.
	Held []string
	// Problems are what is wrong with the held files, for the log.
	Problems []string
	// Hash identifies this seed; the database keeps the hash last applied.
	Hash string
	// Err is set when the seed can't be used at all (a file that isn't JSON).
	// Then the database is left as it is.
	Err error
}

// SeedSubject is one valid subject file as rows.
type SeedSubject struct {
	Subject SubjectRow
	Units   []UnitRow
	Lessons []LessonRow
	Doc     SubjectDoc
}

// LoadSeed reads every *.json file at the top of files, checks each against
// cat and returns the seed. visuals is hashed in too, since it decides which
// files are valid. A file that is not JSON, or two files with the same
// subject id, make the whole seed unusable (Seed.Err).
func LoadSeed(files fs.FS, cat Catalog, visuals []byte) Seed {
	names, err := fs.Glob(files, "*.json")
	if err != nil {
		return Seed{Err: err}
	}
	slices.Sort(names)
	h := sha256.New()
	h.Write([]byte(seedFormat + "\x00"))
	h.Write(visuals)
	var s Seed
	seen := map[string]string{}
	for _, name := range names {
		raw, err := fs.ReadFile(files, name)
		if err != nil {
			return Seed{Err: err}
		}
		fmt.Fprintf(h, "\x00%s\x00%d\x00", name, len(raw))
		h.Write(raw)
		sub, problems, err := parseSeedFile(raw, cat)
		if err != nil {
			return Seed{Err: fmt.Errorf("%s: %w", name, err)}
		}
		if other, dup := seen[sub.Doc.ID]; dup {
			return Seed{Err: fmt.Errorf("%s and %s both have subject id %q", other, name, sub.Doc.ID)}
		}
		seen[sub.Doc.ID] = name
		if len(problems) > 0 {
			s.Held = append(s.Held, sub.Doc.ID)
			for _, p := range problems {
				s.Problems = append(s.Problems, fmt.Sprintf("%s: %s: %s", name, p.Path, p.Message))
			}
			continue
		}
		s.Subjects = append(s.Subjects, sub)
	}
	s.Hash = hex.EncodeToString(h.Sum(nil))
	return s
}

// parseSeedFile reads one subject file. It returns an error only when the
// file is not JSON or has no id; anything else is a list of problems.
// Unknown fields outside blocks are ignored, as check-content.js ignores them.
func parseSeedFile(raw []byte, cat Catalog) (SeedSubject, []Problem, error) {
	var head struct {
		ID string `json:"id"`
	}
	if err := json.Unmarshal(raw, &head); err != nil {
		return SeedSubject{}, nil, err
	}
	if head.ID == "" {
		return SeedSubject{}, nil, errors.New("no subject id")
	}
	var doc SubjectDoc
	if err := json.Unmarshal(raw, &doc); err != nil {
		return SeedSubject{Doc: SubjectDoc{ID: head.ID}}, []Problem{at("", "%s", err.Error())}, nil
	}
	if problems := validateSubjectDoc(doc, cat); len(problems) > 0 {
		return SeedSubject{Doc: doc}, problems, nil
	}
	subject, units, lessons, err := docRows(doc)
	if err != nil {
		return SeedSubject{Doc: doc}, []Problem{at("", "%s", err.Error())}, nil
	}
	return SeedSubject{Subject: subject, Units: units, Lessons: lessons, Doc: doc}, nil, nil
}

// ContentState is what the database holds, as the seed planner sees it.
type ContentState struct {
	Subjects []SubjectRow
	Units    []UnitRow
	Lessons  []LessonRow
	// Deleted holds tombstones as "kind:key", such as "unit:math/algebra".
	Deleted map[string]bool
}

// SeedPlan is the set of changes that brings a database in line with a seed.
type SeedPlan struct {
	DeleteLessons  []LessonKey
	DeleteUnits    []UnitKey
	DeleteSubjects []string
	PutSubjects    []SubjectRow // insert or update
	PutUnits       []UnitRow
	PutLessons     []LessonRow
}

// tombstone returns the ContentState.Deleted key for kind and key.
func tombstone(kind, key string) string { return kind + ":" + key }

// PlanSeed returns the changes that apply seed to cur, following the rules
// at the top of this file. held are subjects whose seed file is broken: none
// of their rows change.
func PlanSeed(seed []SeedSubject, held []string, cur ContentState) SeedPlan {
	curS := indexBy(cur.Subjects, func(r SubjectRow) string { return r.ID })
	curU := indexBy(cur.Units, UnitRow.key)
	curL := indexBy(cur.Lessons, LessonRow.key)
	var plan SeedPlan
	inSeedS, inSeedU, inSeedL := map[string]bool{}, map[UnitKey]bool{}, map[LessonKey]bool{}
	for _, s := range seed {
		if cur.Deleted[tombstone("subject", s.Subject.ID)] {
			continue
		}
		inSeedS[s.Subject.ID] = true
		if c, ok := curS[s.Subject.ID]; needsPut(ok, c.Edited, c.plain(), s.Subject) {
			plan.PutSubjects = append(plan.PutSubjects, s.Subject)
		}
		for _, u := range s.Units {
			if cur.Deleted[tombstone("unit", u.key().String())] {
				continue
			}
			inSeedU[u.key()] = true
			if c, ok := curU[u.key()]; needsPut(ok, c.Edited, c.plain(), u) {
				plan.PutUnits = append(plan.PutUnits, u)
			}
		}
		for _, l := range s.Lessons {
			if !inSeedU[UnitKey{l.Subject, l.Unit}] || cur.Deleted[tombstone("lesson", l.key().String())] {
				continue
			}
			inSeedL[l.key()] = true
			if c, ok := curL[l.key()]; needsPut(ok, c.Edited, c.plain(), l) {
				plan.PutLessons = append(plan.PutLessons, l)
			}
		}
	}
	return withDeletes(plan, held, cur, inSeedS, inSeedU, inSeedL)
}

// needsPut reports whether the seed row should be written: the row is
// missing (exists false), or unedited and different, or edited but now the
// same as the seed. plain is the current row with Edited cleared.
func needsPut[R comparable](exists, edited bool, plain, seed R) bool {
	return !exists || !edited && plain != seed || edited && plain == seed
}

// withDeletes returns plan with the deletes added: rows with edited = 0 that
// the seed (inSeed*) no longer has, kept when an edited row survives under
// them, and never in a held subject.
func withDeletes(plan SeedPlan, held []string, cur ContentState, inSeedS map[string]bool, inSeedU map[UnitKey]bool, inSeedL map[LessonKey]bool) SeedPlan {
	keepUnit, keepSubject := map[UnitKey]bool{}, map[string]bool{}
	for _, l := range cur.Lessons {
		switch {
		case slices.Contains(held, l.Subject):
		case !l.Edited && !inSeedL[l.key()]:
			plan.DeleteLessons = append(plan.DeleteLessons, l.key())
			continue
		}
		keepUnit[UnitKey{l.Subject, l.Unit}] = true
	}
	for _, u := range cur.Units {
		switch {
		case slices.Contains(held, u.Subject), u.Edited, inSeedU[u.key()], keepUnit[u.key()]:
			keepSubject[u.Subject] = true
		default:
			plan.DeleteUnits = append(plan.DeleteUnits, u.key())
		}
	}
	for _, s := range cur.Subjects {
		if !slices.Contains(held, s.ID) && !s.Edited && !inSeedS[s.ID] && !keepSubject[s.ID] {
			plan.DeleteSubjects = append(plan.DeleteSubjects, s.ID)
		}
	}
	return plan
}

// indexBy returns rows keyed by key.
func indexBy[R any, K comparable](rows []R, key func(R) K) map[K]R {
	m := make(map[K]R, len(rows))
	for _, r := range rows {
		m[key(r)] = r
	}
	return m
}

// lessonBody returns the searchable text of a lesson: every paragraph,
// formula, list item, term, note, caption and link text, then the quiz
// questions and their why lines. Inline markers (* and `) are dropped.
func lessonBody(blocksJSON, quizJSON string) string {
	var blocks []json.RawMessage
	var quiz []Question
	json.Unmarshal([]byte(blocksJSON), &blocks) // stored JSON was valid when written; bad JSON just has no text
	json.Unmarshal([]byte(quizJSON), &quiz)     // same
	var parts []string
	for _, raw := range blocks {
		b, ok := parseBlock(raw)
		if !ok {
			continue
		}
		parts = append(parts, b.Text, b.Note, b.Caption)
		parts = append(parts, b.Items...)
		for _, t := range b.Terms {
			parts = append(parts, t[0]+": "+t[1])
		}
	}
	for _, q := range quiz {
		parts = append(parts, q.Q, q.Why)
	}
	nonEmpty := slices.DeleteFunc(parts, func(s string) bool { return strings.TrimSpace(s) == "" })
	return strings.NewReplacer("**", "", "*", "", "`", "").Replace(strings.Join(nonEmpty, "\n"))
}

// ensureSeed applies seed to db if the database has not yet seen this seed.
// It costs one small query when nothing changed. Concurrent callers are
// safe: the transaction starts with BEGIN IMMEDIATE (the core opens the
// database with _txlock=immediate) and checks the hash again inside it.
func ensureSeed(ctx context.Context, db *sql.DB, seed Seed) error {
	if seed.Err != nil {
		return nil // logged at startup; the database keeps what it has
	}
	if h, err := storedSeedHash(ctx, db); err != nil || h == seed.Hash {
		return err
	}
	tx, err := db.BeginTx(ctx, nil)
	if err != nil {
		return err
	}
	defer tx.Rollback()
	if h, err := storedSeedHash(ctx, tx); err != nil || h == seed.Hash {
		return err
	}
	cur, err := readContentState(ctx, tx)
	if err != nil {
		return err
	}
	if err := applySeedPlan(ctx, tx, PlanSeed(seed.Subjects, seed.Held, cur)); err != nil {
		return err
	}
	if _, err := tx.ExecContext(ctx, `INSERT INTO content_meta(key, value) VALUES ('seed_hash', ?)
		ON CONFLICT(key) DO UPDATE SET value = excluded.value`, seed.Hash); err != nil {
		return err
	}
	return tx.Commit()
}

// querier is what both *sql.DB and *sql.Tx offer for reads.
type querier interface {
	QueryRowContext(ctx context.Context, query string, args ...any) *sql.Row
	QueryContext(ctx context.Context, query string, args ...any) (*sql.Rows, error)
}

// storedSeedHash returns the hash of the seed last applied, "" if none.
func storedSeedHash(ctx context.Context, q querier) (string, error) {
	var h string
	err := q.QueryRowContext(ctx, "SELECT value FROM content_meta WHERE key = 'seed_hash'").Scan(&h)
	if errors.Is(err, sql.ErrNoRows) {
		return "", nil
	}
	return h, err
}

// readContentState reads every content row and tombstone.
func readContentState(ctx context.Context, q querier) (ContentState, error) {
	var st ContentState
	err := scanEach(ctx, q, "SELECT id, position, title, icon, hue, summary, tracks, edited FROM subjects", func(r *sql.Rows) error {
		var s SubjectRow
		err := r.Scan(&s.ID, &s.Position, &s.Title, &s.Icon, &s.Hue, &s.Summary, &s.Tracks, &s.Edited)
		st.Subjects = append(st.Subjects, s)
		return err
	})
	if err == nil {
		err = scanEach(ctx, q, "SELECT subject_id, id, position, title, track, stage, summary, edited FROM units", func(r *sql.Rows) error {
			var u UnitRow
			err := r.Scan(&u.Subject, &u.ID, &u.Position, &u.Title, &u.Track, &u.Stage, &u.Summary, &u.Edited)
			st.Units = append(st.Units, u)
			return err
		})
	}
	if err == nil {
		err = scanEach(ctx, q, "SELECT subject_id, unit_id, id, position, title, blocks, quiz, edited FROM lessons", func(r *sql.Rows) error {
			var l LessonRow
			err := r.Scan(&l.Subject, &l.Unit, &l.ID, &l.Position, &l.Title, &l.Blocks, &l.Quiz, &l.Edited)
			st.Lessons = append(st.Lessons, l)
			return err
		})
	}
	st.Deleted = map[string]bool{}
	if err == nil {
		err = scanEach(ctx, q, "SELECT kind, key FROM deleted", func(r *sql.Rows) error {
			var kind, key string
			err := r.Scan(&kind, &key)
			st.Deleted[tombstone(kind, key)] = true
			return err
		})
	}
	return st, err
}

// scanEach runs query and calls each for every row.
func scanEach(ctx context.Context, q querier, query string, each func(*sql.Rows) error, args ...any) error {
	rows, err := q.QueryContext(ctx, query, args...)
	if err != nil {
		return err
	}
	defer rows.Close()
	for rows.Next() {
		if err := each(rows); err != nil {
			return err
		}
	}
	return rows.Err()
}

// applySeedPlan writes plan in tx: deletes first, then parents before
// children. Seed rows are written with edited = 0.
func applySeedPlan(ctx context.Context, tx *sql.Tx, plan SeedPlan) error {
	for _, k := range plan.DeleteLessons {
		if _, err := tx.ExecContext(ctx, "DELETE FROM lessons WHERE subject_id = ? AND unit_id = ? AND id = ?", k.Subject, k.Unit, k.Lesson); err != nil {
			return err
		}
	}
	for _, k := range plan.DeleteUnits {
		if _, err := tx.ExecContext(ctx, "DELETE FROM units WHERE subject_id = ? AND id = ?", k.Subject, k.Unit); err != nil {
			return err
		}
	}
	for _, id := range plan.DeleteSubjects {
		if _, err := tx.ExecContext(ctx, "DELETE FROM subjects WHERE id = ?", id); err != nil {
			return err
		}
	}
	for _, s := range plan.PutSubjects {
		if err := putSubjectRow(ctx, tx, s); err != nil {
			return err
		}
	}
	for _, u := range plan.PutUnits {
		if err := putUnitRow(ctx, tx, u); err != nil {
			return err
		}
	}
	for _, l := range plan.PutLessons {
		if err := putLessonRow(ctx, tx, l, 0); err != nil {
			return err
		}
	}
	return nil
}

// putSubjectRow inserts s or replaces the row with its id, units kept.
func putSubjectRow(ctx context.Context, tx *sql.Tx, s SubjectRow) error {
	_, err := tx.ExecContext(ctx, `INSERT INTO subjects(id, position, title, icon, hue, summary, tracks, edited)
		VALUES (?, ?, ?, ?, ?, ?, ?, ?)
		ON CONFLICT(id) DO UPDATE SET position = excluded.position, title = excluded.title, icon = excluded.icon,
			hue = excluded.hue, summary = excluded.summary, tracks = excluded.tracks, edited = excluded.edited`,
		s.ID, s.Position, s.Title, s.Icon, s.Hue, s.Summary, s.Tracks, s.Edited)
	return err
}

// putUnitRow inserts u or replaces the row with its key, lessons kept.
func putUnitRow(ctx context.Context, tx *sql.Tx, u UnitRow) error {
	_, err := tx.ExecContext(ctx, `INSERT INTO units(subject_id, id, position, title, track, stage, summary, edited)
		VALUES (?, ?, ?, ?, ?, ?, ?, ?)
		ON CONFLICT(subject_id, id) DO UPDATE SET position = excluded.position, title = excluded.title,
			track = excluded.track, stage = excluded.stage, summary = excluded.summary, edited = excluded.edited`,
		u.Subject, u.ID, u.Position, u.Title, u.Track, u.Stage, u.Summary, u.Edited)
	return err
}

// putLessonRow inserts l or replaces the row with its key, keeping its
// number n, and rewrites its search row. now is the Unix time to record;
// 0 keeps the database's own clock.
func putLessonRow(ctx context.Context, tx *sql.Tx, l LessonRow, now int64) error {
	var n int64
	err := tx.QueryRowContext(ctx, `INSERT INTO lessons(subject_id, unit_id, id, position, title, blocks, quiz, edited, updated_at)
		VALUES (?, ?, ?, ?, ?, ?, ?, ?, CASE WHEN ? = 0 THEN unixepoch() ELSE ? END)
		ON CONFLICT(subject_id, unit_id, id) DO UPDATE SET position = excluded.position, title = excluded.title,
			blocks = excluded.blocks, quiz = excluded.quiz, edited = excluded.edited, updated_at = excluded.updated_at
		RETURNING n`,
		l.Subject, l.Unit, l.ID, l.Position, l.Title, l.Blocks, l.Quiz, l.Edited, now, now).Scan(&n)
	if err != nil {
		return err
	}
	if _, err := tx.ExecContext(ctx, "DELETE FROM lesson_fts WHERE docid = ?", n); err != nil {
		return err
	}
	_, err = tx.ExecContext(ctx, "INSERT INTO lesson_fts(docid, title, body) VALUES (?, ?, ?)", n, l.Title, lessonBody(l.Blocks, l.Quiz))
	return err
}
