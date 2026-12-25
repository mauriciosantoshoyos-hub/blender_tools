package features

import (
	"slices"
	"strings"
	"testing"
)

func TestQueryTerms(t *testing.T) {
	got := queryTerms(`  Sine "wave" OR sine; DROP TABLE x--*  `)
	want := []string{"sine", "wave", "or", "drop", "table", "x"}
	if !slices.Equal(got, want) {
		t.Fatalf("terms %v, want %v", got, want)
	}
	if len(queryTerms(strings.Repeat("a b c ", 10))) != 3 {
		t.Fatal("repeats must go")
	}
	if n := len(queryTerms("a1 b2 c3 d4 e5 f6 g7 h8 i9 j10")); n != maxQueryTerms {
		t.Fatalf("at most %d terms, got %d", maxQueryTerms, n)
	}
	if len(queryTerms(`"*()-`)) != 0 {
		t.Fatal("punctuation alone gives no terms")
	}
}

func TestMatchExpr(t *testing.T) {
	if got := matchExpr([]string{"sine", "wave"}, false); got != `"sine*" "wave*"` {
		t.Fatal(got)
	}
	if got := matchExpr([]string{"sine", "wave"}, true); got != `"sine*" OR "wave*"` {
		t.Fatal(got)
	}
}

func TestScoreDocRanking(t *testing.T) {
	terms := []string{"wave"}
	inTitle := searchDoc{Title: "Waves", Body: "Something else."}
	inBody := searchDoc{Title: "Speed", Body: "A wave moves. The wave carries energy."}
	inUnit := searchDoc{Title: "Speed", Body: "A wave moves.", UnitTitle: "Waves"}
	if !(scoreDoc(terms, inTitle) > scoreDoc(terms, inBody)) {
		t.Fatal("a title hit should outrank two body hits")
	}
	if !(scoreDoc(terms, inUnit) > scoreDoc(terms, searchDoc{Body: "A wave moves."})) {
		t.Fatal("the unit title should add a bonus")
	}
	if scoreDoc(terms, searchDoc{Title: "Atoms", Body: "No match here"}) != 0 {
		t.Fatal("no match scores 0")
	}
	both := searchDoc{Body: "sine wave"}
	one := searchDoc{Body: "sine sine sine"}
	if !(scoreDoc([]string{"sine", "wave"}, both) > scoreDoc([]string{"sine", "wave"}, one)) {
		t.Fatal("matching every term should beat repeating one")
	}
}

func TestRankDocsOrderAndLimit(t *testing.T) {
	docs := []searchDoc{
		{Subject: "s", Unit: "u", Lesson: "b", Title: "Other", Body: "wave"},
		{Subject: "s", Unit: "u", Lesson: "a", Title: "Waves", Body: "wave"},
		{Subject: "s", Unit: "u", Lesson: "c", Title: "None", Body: "nothing"},
	}
	hits := rankDocs([]string{"wave"}, docs, 5)
	if len(hits) != 2 || hits[0].Lesson != "a" || hits[1].Lesson != "b" {
		t.Fatalf("hits: %+v", hits)
	}
	if len(rankDocs([]string{"wave"}, docs, 1)) != 1 {
		t.Fatal("limit not applied")
	}
}

func TestSnippet(t *testing.T) {
	body := strings.Repeat("filler words here ", 30) + "the photosynthesis step " + strings.Repeat("more text after ", 30)
	s := snippet(body, []string{"photo"})
	if !strings.Contains(s, "photosynthesis") || !strings.HasPrefix(s, "…") || !strings.HasSuffix(s, "…") {
		t.Fatalf("snippet: %q", s)
	}
	if n := len([]rune(s)); n > snippetRunes+2 {
		t.Fatalf("snippet too long: %d", n)
	}
	if got := snippet("Short body.", []string{"zzz"}); got != "Short body." {
		t.Fatalf("short: %q", got)
	}
}
