package features

import (
	"slices"
	"strings"
	"testing"
	"testing/fstest"

	"app/content"
)

// fixtureSeed loads the testdata subjects.
func fixtureSeed(t *testing.T) Seed {
	t.Helper()
	d := fixtureDeps(t, nil, nil)
	s := LoadSeed(d.Subjects, testCatalog(t), d.Visuals)
	if s.Err != nil || len(s.Held) > 0 {
		t.Fatalf("fixture seed: %v %v", s.Err, s.Problems)
	}
	return s
}

// stateOf returns the content state of a database holding exactly seed.
func stateOf(seed []SeedSubject) ContentState {
	var st ContentState
	for _, s := range seed {
		st.Subjects = append(st.Subjects, s.Subject)
		st.Units = append(st.Units, s.Units...)
		st.Lessons = append(st.Lessons, s.Lessons...)
	}
	st.Deleted = map[string]bool{}
	return st
}

func TestPlanSeedEmptyDatabase(t *testing.T) {
	s := fixtureSeed(t)
	plan := PlanSeed(s.Subjects, nil, ContentState{Deleted: map[string]bool{}})
	if len(plan.PutSubjects) != 2 || len(plan.PutUnits) != 3 || len(plan.PutLessons) != 4 {
		t.Fatalf("plan: %+v", plan)
	}
	if len(plan.DeleteLessons)+len(plan.DeleteUnits)+len(plan.DeleteSubjects) != 0 {
		t.Fatal("nothing to delete in an empty database")
	}
}

func TestPlanSeedUnchangedIsEmpty(t *testing.T) {
	s := fixtureSeed(t)
	plan := PlanSeed(s.Subjects, nil, stateOf(s.Subjects))
	if len(plan.PutSubjects)+len(plan.PutUnits)+len(plan.PutLessons)+len(plan.DeleteLessons)+len(plan.DeleteUnits)+len(plan.DeleteSubjects) != 0 {
		t.Fatalf("plan should be empty: %+v", plan)
	}
}

func TestPlanSeedUpdatesOnlyUnedited(t *testing.T) {
	s := fixtureSeed(t)
	cur := stateOf(s.Subjects)
	cur.Lessons = slices.Clone(cur.Lessons)
	cur.Lessons[0].Title = "Old title"                         // unedited: brought back to the seed
	cur.Lessons[1].Title, cur.Lessons[1].Edited = "Mine", true // edited: kept
	cur.Units = slices.Clone(cur.Units)
	cur.Units[0].Position = 7 // seed moves it back
	plan := PlanSeed(s.Subjects, nil, cur)
	if len(plan.PutLessons) != 1 || plan.PutLessons[0].ID != cur.Lessons[0].ID || plan.PutLessons[0].Title != "Place value" {
		t.Fatalf("lessons to put: %+v", plan.PutLessons)
	}
	if len(plan.PutUnits) != 1 || plan.PutUnits[0].Position != 0 {
		t.Fatalf("units to put: %+v", plan.PutUnits)
	}
}

func TestPlanSeedReleasesExportedEdits(t *testing.T) {
	s := fixtureSeed(t)
	cur := stateOf(s.Subjects)
	cur.Lessons = slices.Clone(cur.Lessons)
	cur.Lessons[0].Edited = true // edited, but the seed now has the same content
	plan := PlanSeed(s.Subjects, nil, cur)
	if len(plan.PutLessons) != 1 || plan.PutLessons[0].Edited || plan.PutLessons[0].ID != cur.Lessons[0].ID {
		t.Fatalf("an exported edit should rejoin the seed: %+v", plan.PutLessons)
	}
}

func TestPlanSeedRespectsTombstones(t *testing.T) {
	s := fixtureSeed(t)
	empty := ContentState{Deleted: map[string]bool{
		tombstone("subject", "phys"):                  true,
		tombstone("unit", "demo/waves"):               true,
		tombstone("lesson", "demo/counting/rounding"): true,
	}}
	plan := PlanSeed(s.Subjects, nil, empty)
	for _, p := range plan.PutSubjects {
		if p.ID == "phys" {
			t.Fatal("deleted subject came back")
		}
	}
	for _, u := range plan.PutUnits {
		if u.ID == "waves" || u.Subject == "phys" {
			t.Fatalf("deleted unit came back: %v", u)
		}
	}
	if len(plan.PutLessons) != 1 || plan.PutLessons[0].ID != "place-value" {
		t.Fatalf("lessons: %+v", plan.PutLessons)
	}
}

func TestPlanSeedDeletesRemovedRows(t *testing.T) {
	s := fixtureSeed(t)
	cur := stateOf(s.Subjects)
	gone := UnitRow{Subject: "demo", ID: "old-unit", Title: "Old", Track: "main", Summary: "x"}
	keep := UnitRow{Subject: "demo", ID: "kept-unit", Title: "Kept", Track: "main", Summary: "x"}
	cur.Units = append(slices.Clone(cur.Units), gone, keep)
	cur.Lessons = append(slices.Clone(cur.Lessons),
		LessonRow{Subject: "demo", Unit: "old-unit", ID: "a", Title: "A"},
		LessonRow{Subject: "demo", Unit: "kept-unit", ID: "b", Title: "B", Edited: true}, // API-made: holds its unit
		LessonRow{Subject: "demo", Unit: "kept-unit", ID: "c", Title: "C"},
	)
	cur.Subjects = append(slices.Clone(cur.Subjects), SubjectRow{ID: "old", Title: "Old"}, SubjectRow{ID: "api", Title: "API", Edited: true})
	plan := PlanSeed(s.Subjects, nil, cur)
	if !slices.Equal(plan.DeleteLessons, []LessonKey{{"demo", "old-unit", "a"}, {"demo", "kept-unit", "c"}}) {
		t.Fatalf("lessons to delete: %v", plan.DeleteLessons)
	}
	if !slices.Equal(plan.DeleteUnits, []UnitKey{{"demo", "old-unit"}}) {
		t.Fatalf("units to delete: %v", plan.DeleteUnits)
	}
	if !slices.Equal(plan.DeleteSubjects, []string{"old"}) {
		t.Fatalf("subjects to delete: %v", plan.DeleteSubjects)
	}
}

func TestPlanSeedLeavesHeldSubjects(t *testing.T) {
	s := fixtureSeed(t)
	cur := stateOf(s.Subjects)
	onlyDemo := slices.DeleteFunc(slices.Clone(s.Subjects), func(x SeedSubject) bool { return x.Subject.ID == "phys" })
	plan := PlanSeed(onlyDemo, []string{"phys"}, cur)
	if len(plan.DeleteSubjects)+len(plan.DeleteUnits)+len(plan.DeleteLessons) != 0 {
		t.Fatalf("a held subject must not be deleted: %+v", plan)
	}
	plan = PlanSeed(onlyDemo, nil, cur)
	if !slices.Equal(plan.DeleteSubjects, []string{"phys"}) {
		t.Fatalf("without the hold, phys goes: %+v", plan)
	}
}

func TestLoadSeed(t *testing.T) {
	cat := testCatalog(t)
	good := fstest.MapFS{"a.json": {Data: []byte(`{"id":"aa","title":"A","icon":"a","hue":1,"summary":"s","tracks":[{"id":"main","title":"M"}],"units":[]}`)}}
	s := LoadSeed(good, cat, nil)
	if s.Err != nil || len(s.Subjects) != 1 || s.Hash == "" {
		t.Fatalf("good seed: %+v", s)
	}
	if again := LoadSeed(good, cat, nil); again.Hash != s.Hash {
		t.Fatal("the hash must not change for the same files")
	}
	held := LoadSeed(fstest.MapFS{"a.json": {Data: []byte(`{"id":"aa","hue":900}`)}}, cat, nil)
	if held.Err != nil || !slices.Equal(held.Held, []string{"aa"}) || len(held.Problems) == 0 {
		t.Fatalf("invalid file should be held: %+v", held)
	}
	broken := LoadSeed(fstest.MapFS{"a.json": {Data: []byte(`{"id":`)}}, cat, nil)
	if broken.Err == nil {
		t.Fatal("a file that is not JSON makes the seed unusable")
	}
	dup := LoadSeed(fstest.MapFS{"a.json": good["a.json"], "b.json": good["a.json"]}, cat, nil)
	if dup.Err == nil {
		t.Fatal("two files with one id make the seed unusable")
	}
}

func TestLessonBody(t *testing.T) {
	body := lessonBody(`[{"t":"p","text":"**Bold** idea"},{"t":"terms","items":[["atom","small part"]]},{"t":"visual","v":"X","caption":"Drag *a*"}]`,
		`[{"q":"Why?","choices":["a","b"],"answer":0,"why":"Because."}]`)
	for _, want := range []string{"Bold idea", "atom: small part", "Drag a", "Why?", "Because."} {
		if !strings.Contains(body, want) {
			t.Errorf("body %q lacks %q", body, want)
		}
	}
}

// TestEmbeddedSeed reports on the real content files. Other work writes
// them, so problems are logged rather than failed; a Go/JS rule mismatch
// shows up here.
func TestEmbeddedSeed(t *testing.T) {
	s := LoadSeed(content.Subjects(), testCatalog(t), content.Visuals())
	if s.Err != nil {
		t.Logf("embedded seed unusable: %v", s.Err)
		return
	}
	n := 0
	for _, sub := range s.Subjects {
		n += len(sub.Lessons)
	}
	t.Logf("embedded seed: %d valid subjects, %d lessons, %d held", len(s.Subjects), n, len(s.Held))
	for _, p := range s.Problems {
		t.Log(p)
	}
}
