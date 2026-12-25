package features

import (
	"context"
	"database/sql"
	"math"
	"slices"
	"strings"
	"unicode"
)

// Search: SQLite FTS4 finds candidate lessons, and Go ranks them with
// scoreDoc, since FTS4 (unlike FTS5) has no built-in ranking.

const (
	maxQueryTerms = 8
	maxTermRunes  = 40
	maxCandidates = 500 // FTS rows ranked per query; plenty for a few thousand lessons
	snippetRunes  = 200
)

// SearchHit is one result of /api/search.
type SearchHit struct {
	Subject      string  `json:"subject"`
	Unit         string  `json:"unit"`
	Lesson       string  `json:"lesson"`
	Title        string  `json:"title"`
	UnitTitle    string  `json:"unit_title"`
	SubjectTitle string  `json:"subject_title"`
	Snippet      string  `json:"snippet"`
	Score        float64 `json:"score"`
}

// searchDoc is one candidate lesson with the text scoreDoc needs.
type searchDoc struct {
	Subject, Unit, Lesson   string
	Title, Body             string
	UnitTitle, SubjectTitle string
}

// words splits s into lowercase runs of letters and digits.
func words(s string) []string {
	return strings.FieldsFunc(strings.ToLower(s), func(r rune) bool {
		return !unicode.IsLetter(r) && !unicode.IsDigit(r)
	})
}

// queryTerms turns what a user typed into safe search terms: letters and
// digits only, lowercase, no repeats, at most maxQueryTerms, each cut to
// maxTermRunes. Lowercase also keeps FTS operators (AND, OR, NOT, NEAR) from
// being read as operators.
func queryTerms(q string) []string {
	var out []string
	for _, w := range words(q) {
		if r := []rune(w); len(r) > maxTermRunes {
			w = string(r[:maxTermRunes])
		}
		if !slices.Contains(out, w) {
			out = append(out, w)
		}
		if len(out) == maxQueryTerms {
			break
		}
	}
	return out
}

// matchExpr returns the FTS4 MATCH string for terms: each a quoted prefix
// query ("term*"), all required, or any one of them when anyTerm is set.
func matchExpr(terms []string, anyTerm bool) string {
	quoted := make([]string, len(terms))
	for i, t := range terms {
		quoted[i] = `"` + t + `*"`
	}
	sep := " "
	if anyTerm {
		sep = " OR "
	}
	return strings.Join(quoted, sep)
}

// prefixCount returns how many of ws start with term.
func prefixCount(ws []string, term string) int {
	n := 0
	for _, w := range ws {
		if strings.HasPrefix(w, term) {
			n++
		}
	}
	return n
}

// scoreDoc ranks d for terms. Each term adds 1 + ln(count) for its matches
// in the body (more mentions count, with diminishing returns, so a long
// lesson does not win on length alone), 3 per match in the lesson title, 2 if
// the unit title has it and 1 if the subject title has it. The total is
// scaled by the share of terms that matched at all, so in an any-term search
// a lesson with every term ranks above one with a single term.
func scoreDoc(terms []string, d searchDoc) float64 {
	body, title := words(d.Body), words(d.Title)
	unit, subject := words(d.UnitTitle), words(d.SubjectTitle)
	total, matched := 0.0, 0
	for _, t := range terms {
		s := 0.0
		if n := prefixCount(body, t); n > 0 {
			s += 1 + math.Log(float64(n))
		}
		s += 3 * float64(prefixCount(title, t))
		if prefixCount(unit, t) > 0 {
			s += 2
		}
		if prefixCount(subject, t) > 0 {
			s += 1
		}
		if s > 0 {
			matched++
		}
		total += s
	}
	if len(terms) == 0 {
		return 0
	}
	return math.Round(total*float64(matched)/float64(len(terms))*100) / 100
}

// snippet returns about snippetRunes characters of body around the first
// word that starts with one of terms, with … where it was cut. With no hit
// it returns the start of the body.
func snippet(body string, terms []string) string {
	text := []rune(strings.Join(strings.Fields(body), " "))
	hit := firstHit(text, terms)
	start := max(0, hit-snippetRunes/4)
	for start > 0 && start < hit && !unicode.IsSpace(text[start-1]) {
		start++ // begin on a word
	}
	end := min(len(text), start+snippetRunes)
	for end < len(text) && end > start+snippetRunes/2 && !unicode.IsSpace(text[end]) {
		end-- // end on a word
	}
	out := strings.TrimSpace(string(text[start:end]))
	if start > 0 {
		out = "…" + out
	}
	if end < len(text) {
		out += "…"
	}
	return out
}

// firstHit returns the index in text of the first word starting with one of
// terms (case-insensitive), or 0.
func firstHit(text []rune, terms []string) int {
	lower := []rune(strings.ToLower(string(text)))
	if len(lower) != len(text) {
		return 0 // lowercasing changed the length; no safe index to map back
	}
	for i := range lower {
		if i > 0 && (unicode.IsLetter(lower[i-1]) || unicode.IsDigit(lower[i-1])) {
			continue
		}
		for _, t := range terms {
			if strings.HasPrefix(string(lower[i:]), t) {
				return i
			}
		}
	}
	return 0
}

// rankDocs scores docs, drops those that score 0, sorts best first (ties by
// subject, unit and lesson id, for a stable order) and keeps limit.
func rankDocs(terms []string, docs []searchDoc, limit int) []SearchHit {
	hits := make([]SearchHit, 0, len(docs))
	for _, d := range docs {
		score := scoreDoc(terms, d)
		if score <= 0 {
			continue
		}
		hits = append(hits, SearchHit{Subject: d.Subject, Unit: d.Unit, Lesson: d.Lesson, Title: d.Title,
			UnitTitle: d.UnitTitle, SubjectTitle: d.SubjectTitle, Snippet: snippet(d.Body, terms), Score: score})
	}
	slices.SortStableFunc(hits, func(a, b SearchHit) int {
		switch {
		case a.Score != b.Score:
			if a.Score > b.Score {
				return -1
			}
			return 1
		case a.Subject != b.Subject:
			return strings.Compare(a.Subject, b.Subject)
		case a.Unit != b.Unit:
			return strings.Compare(a.Unit, b.Unit)
		}
		return strings.Compare(a.Lesson, b.Lesson)
	})
	return hits[:min(limit, len(hits))]
}

// searchLessons returns the best limit lessons for terms, only in subject
// when it is not "". It asks for lessons with every term first and, when
// there are none, for lessons with any term.
func searchLessons(ctx context.Context, db querier, terms []string, subject string, limit int) ([]SearchHit, error) {
	if len(terms) == 0 {
		return []SearchHit{}, nil
	}
	for _, anyTerm := range []bool{false, true} {
		docs, err := ftsCandidates(ctx, db, matchExpr(terms, anyTerm), subject)
		if err != nil {
			return nil, err
		}
		if hits := rankDocs(terms, docs, limit); len(hits) > 0 || len(terms) == 1 {
			return hits, nil
		}
	}
	return []SearchHit{}, nil
}

// ftsCandidates returns the lessons whose search row matches match.
func ftsCandidates(ctx context.Context, db querier, match, subject string) ([]searchDoc, error) {
	var docs []searchDoc
	err := scanEach(ctx, db, `SELECT l.subject_id, l.unit_id, l.id, f.title, f.body, u.title, s.title
		FROM lesson_fts f
		JOIN lessons l ON l.n = f.docid
		JOIN units u ON u.subject_id = l.subject_id AND u.id = l.unit_id
		JOIN subjects s ON s.id = l.subject_id
		WHERE lesson_fts MATCH ? AND (? = '' OR l.subject_id = ?)
		LIMIT ?`, func(r *sql.Rows) error {
		var d searchDoc
		err := r.Scan(&d.Subject, &d.Unit, &d.Lesson, &d.Title, &d.Body, &d.UnitTitle, &d.SubjectTitle)
		docs = append(docs, d)
		return err
	}, match, subject, subject, maxCandidates)
	return docs, err
}
