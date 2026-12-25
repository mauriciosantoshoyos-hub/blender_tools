package features

import (
	"bytes"
	"encoding/json"
	"fmt"
)

// The lesson content model, in the shape of content/FORMAT.md. The same
// types read the seed files, take API bodies and write /api/export files.

// Track is one line on a subject's map: the main line, or a branch drawn off
// it after the unit named in From.
type Track struct {
	ID    string `json:"id"`
	Title string `json:"title"`
	From  string `json:"from,omitempty"`
}

// Question is one quiz question. Answer is the index (from 0) of the correct
// choice; nil means the sender left it out.
type Question struct {
	Q       string   `json:"q"`
	Choices []string `json:"choices"`
	Answer  *int     `json:"answer"`
	Why     string   `json:"why"`
}

// SubjectDoc is one subject file: content/subjects/<id>.json.
type SubjectDoc struct {
	ID       string    `json:"id"`
	Title    string    `json:"title"`
	Icon     string    `json:"icon"`
	Hue      int       `json:"hue"`
	Position int       `json:"position"`
	Summary  string    `json:"summary"`
	Tracks   []Track   `json:"tracks"`
	Units    []UnitDoc `json:"units"`
}

// UnitDoc is one unit inside a subject file, its lessons in learning order.
type UnitDoc struct {
	ID      string      `json:"id"`
	Title   string      `json:"title"`
	Track   string      `json:"track"`
	Stage   string      `json:"stage,omitempty"`
	Summary string      `json:"summary"`
	Lessons []LessonDoc `json:"lessons"`
}

// LessonDoc is one lesson. Blocks stay raw JSON: each block type has its own
// fields, checked by validateBlock, and they are stored as written.
type LessonDoc struct {
	ID     string            `json:"id"`
	Title  string            `json:"title"`
	Blocks []json.RawMessage `json:"blocks"`
	Quiz   []Question        `json:"quiz"`
}

// SubjectRow, UnitRow and LessonRow are the stored rows. Tracks, Blocks and
// Quiz hold canonical JSON (see canonical*), so equal content compares equal.
type SubjectRow struct {
	ID       string
	Position int
	Title    string
	Icon     string
	Hue      int
	Summary  string
	Tracks   string
	Edited   bool
}

// UnitRow is one stored unit; see SubjectRow.
type UnitRow struct {
	Subject  string
	ID       string
	Position int
	Title    string
	Track    string
	Stage    string
	Summary  string
	Edited   bool
}

// LessonRow is one stored lesson; see SubjectRow.
type LessonRow struct {
	Subject  string
	Unit     string
	ID       string
	Position int
	Title    string
	Blocks   string
	Quiz     string
	Edited   bool
}

// UnitKey names a unit; LessonKey names a lesson.
type UnitKey struct{ Subject, Unit string }

// LessonKey names a lesson within its unit and subject.
type LessonKey struct{ Subject, Unit, Lesson string }

func (r UnitRow) key() UnitKey { return UnitKey{r.Subject, r.ID} }

// plain returns a copy of r with Edited cleared, to compare content only.
func (r SubjectRow) plain() SubjectRow { r.Edited = false; return r }

// plain returns a copy of r with Edited cleared, to compare content only.
func (r UnitRow) plain() UnitRow { r.Edited = false; return r }

// plain returns a copy of r with Edited cleared, to compare content only.
func (r LessonRow) plain() LessonRow { r.Edited = false; return r }
func (r LessonRow) key() LessonKey   { return LessonKey{r.Subject, r.Unit, r.ID} }

// String returns the tombstone key: "subject/unit".
func (k UnitKey) String() string { return k.Subject + "/" + k.Unit }

// String returns the tombstone key: "subject/unit/lesson".
func (k LessonKey) String() string { return k.Subject + "/" + k.Unit + "/" + k.Lesson }

// marshalPlain encodes v as compact JSON without escaping <, > and &, so
// stored text reads as written.
func marshalPlain(v any) (string, error) {
	var buf bytes.Buffer
	enc := json.NewEncoder(&buf)
	enc.SetEscapeHTML(false)
	if err := enc.Encode(v); err != nil {
		return "", err
	}
	return string(bytes.TrimRight(buf.Bytes(), "\n")), nil
}

// canonicalTracks returns tracks as stored JSON.
func canonicalTracks(tracks []Track) (string, error) {
	return marshalPlain(nonNil(tracks))
}

// canonicalQuiz returns quiz as stored JSON.
func canonicalQuiz(quiz []Question) (string, error) {
	return marshalPlain(nonNil(quiz))
}

// canonicalBlocks returns blocks as stored JSON: each block compacted, key
// order kept as written.
func canonicalBlocks(blocks []json.RawMessage) (string, error) {
	var buf bytes.Buffer
	buf.WriteByte('[')
	for i, b := range blocks {
		if i > 0 {
			buf.WriteByte(',')
		}
		if err := json.Compact(&buf, b); err != nil {
			return "", fmt.Errorf("block %d: %w", i, err)
		}
	}
	buf.WriteByte(']')
	return buf.String(), nil
}

// nonNil returns s, or an empty slice for nil, so JSON shows [] not null.
func nonNil[T any](s []T) []T {
	if s == nil {
		return []T{}
	}
	return s
}

// docRows turns a subject file into the rows the seed stores: positions come
// from the order of units and lessons in the file. Every row has Edited false.
func docRows(d SubjectDoc) (SubjectRow, []UnitRow, []LessonRow, error) {
	tracks, err := canonicalTracks(d.Tracks)
	if err != nil {
		return SubjectRow{}, nil, nil, err
	}
	s := SubjectRow{ID: d.ID, Position: d.Position, Title: d.Title, Icon: d.Icon, Hue: d.Hue, Summary: d.Summary, Tracks: tracks}
	var units []UnitRow
	var lessons []LessonRow
	for ui, u := range d.Units {
		units = append(units, UnitRow{Subject: d.ID, ID: u.ID, Position: ui, Title: u.Title, Track: u.Track, Stage: u.Stage, Summary: u.Summary})
		for li, l := range u.Lessons {
			row, err := lessonRow(d.ID, u.ID, l, li)
			if err != nil {
				return SubjectRow{}, nil, nil, err
			}
			lessons = append(lessons, row)
		}
	}
	return s, units, lessons, nil
}

// lessonRow returns the stored form of lesson l at position pos in its unit.
func lessonRow(subject, unit string, l LessonDoc, pos int) (LessonRow, error) {
	blocks, err := canonicalBlocks(l.Blocks)
	if err != nil {
		return LessonRow{}, err
	}
	quiz, err := canonicalQuiz(l.Quiz)
	if err != nil {
		return LessonRow{}, err
	}
	return LessonRow{Subject: subject, Unit: unit, ID: l.ID, Position: pos, Title: l.Title, Blocks: blocks, Quiz: quiz}, nil
}
