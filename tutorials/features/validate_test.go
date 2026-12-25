package features

import (
	"encoding/json"
	"os"
	"strings"
	"testing"

	"app/content"
)

func testCatalog(t *testing.T) Catalog {
	t.Helper()
	cat, err := ParseCatalog(content.Visuals())
	if err != nil {
		t.Fatal(err)
	}
	return cat
}

func fixtureDoc(t *testing.T) SubjectDoc {
	t.Helper()
	raw, err := os.ReadFile("testdata/subjects/demo.json")
	if err != nil {
		t.Fatal(err)
	}
	var d SubjectDoc
	if err := json.Unmarshal(raw, &d); err != nil {
		t.Fatal(err)
	}
	return d
}

func TestFixtureIsValid(t *testing.T) {
	if ps := validateSubjectDoc(fixtureDoc(t), testCatalog(t)); len(ps) > 0 {
		t.Fatalf("fixture has problems: %v", ps)
	}
}

// hasProblem reports whether ps has one at path whose message contains msg.
func hasProblem(ps []Problem, path, msg string) bool {
	for _, p := range ps {
		if p.Path == path && strings.Contains(p.Message, msg) {
			return true
		}
	}
	return false
}

func TestValidateBlock(t *testing.T) {
	cat := testCatalog(t)
	cases := []struct{ block, path, msg string }{
		{`{"t":"x"}`, "t", "unknown block type"},
		{`{"t":"p","text":"a","extra":1}`, "extra", "unknown field"},
		{`{"t":"p","text":5}`, "text", "must be text"},
		{`{"t":"list","items":[]}`, "items", "non-empty"},
		{`{"t":"terms","items":[["a"]]}`, "items[0]", "pairs"},
		{`{"t":"visual","v":"Nope"}`, "v", "unknown visual"},
		{`{"t":"visual","v":"FunctionPlot","props":{"fns":[],"zzz":1}}`, "props.zzz", "has no prop"},
		{`{"t":"visual","v":"FunctionPlot","props":{}}`, "props.fns", "needs fns"},
		{`{"t":"visual","v":"FunctionPlot","props":{"fns":[{"expr":"2x"}]}}`, "props.fns[0].expr", `unexpected "x"`},
		{`{"t":"visual","v":"FunctionPlot","props":{"fns":[{"expr":"foo(x)"}]}}`, "props.fns[0].expr", "unknown function"},
		{`[1]`, "", "JSON object"},
	}
	for _, c := range cases {
		ps := validateBlock(json.RawMessage(c.block), cat)
		if !hasProblem(ps, c.path, c.msg) {
			t.Errorf("%s: want %s %q, got %v", c.block, c.path, c.msg, ps)
		}
	}
	if ps := validateBlock(json.RawMessage(`{"t":"see","subject":"math","text":"See maths"}`), cat); len(ps) > 0 {
		t.Errorf("see block: %v", ps)
	}
}

func TestValidateQuiz(t *testing.T) {
	one, five := 1, 5
	q := func(choices []string, answer *int) Question {
		return Question{Q: "q?", Choices: choices, Answer: answer, Why: "because"}
	}
	ok := q([]string{"a", "b"}, &one)
	if ps := validateQuiz([]Question{ok, ok}); len(ps) > 0 {
		t.Fatalf("valid quiz: %v", ps)
	}
	cases := []struct {
		quiz      []Question
		path, msg string
	}{
		{[]Question{ok}, "", "2 to 5 questions"},
		{[]Question{ok, ok, ok, ok, ok, ok}, "", "2 to 5 questions"},
		{[]Question{ok, q([]string{"a"}, &one)}, "[1].choices", "2 to 5 choices"},
		{[]Question{ok, q([]string{"a", "b"}, &five)}, "[1].answer", "index"},
		{[]Question{ok, q([]string{"a", "b"}, nil)}, "[1].answer", "index"},
		{[]Question{ok, q([]string{"a", "a"}, &one)}, "[1].choices", "duplicate"},
		{[]Question{ok, {Choices: []string{"a", "b"}, Answer: &one}}, "[1]", "missing q or why"},
	}
	for i, c := range cases {
		if ps := validateQuiz(c.quiz); !hasProblem(ps, c.path, c.msg) {
			t.Errorf("case %d: want %s %q, got %v", i, c.path, c.msg, ps)
		}
	}
}

func TestValidateSubjectDoc(t *testing.T) {
	d := fixtureDoc(t)
	d.ID, d.Hue = "Bad ID", 400
	d.Tracks = []Track{{ID: "main", Title: "Main", From: "x"}, {ID: "b", Title: "B", From: "missing"}}
	d.Units = append(d.Units, d.Units[0])
	ps := validateSubjectDoc(d, testCatalog(t))
	for _, want := range []struct{ path, msg string }{
		{"id", "kebab-case"},
		{"hue", "0 to 359"},
		{"tracks[0].from", "main line"},
		{"tracks[1].from", "unknown unit missing"},
		{"units[2].id", "duplicate"},
		{"units[1].track", "unknown track side"},
	} {
		if !hasProblem(ps, want.path, want.msg) {
			t.Errorf("want %s %q in %v", want.path, want.msg, ps)
		}
	}
}

func TestUnderJoinsPaths(t *testing.T) {
	got := under("quiz", []Problem{{"", "a"}, {"[1].answer", "b"}, {"x", "c"}})
	want := []string{"quiz", "quiz[1].answer", "quiz.x"}
	for i, p := range got {
		if p.Path != want[i] {
			t.Errorf("%d: %s, want %s", i, p.Path, want[i])
		}
	}
}
