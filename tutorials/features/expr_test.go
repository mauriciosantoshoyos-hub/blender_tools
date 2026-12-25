package features

import (
	"math"
	"slices"
	"testing"
)

func TestParseExprValues(t *testing.T) {
	cases := []struct {
		src  string
		env  map[string]float64
		want float64
	}{
		{"1 + 2 * 3", nil, 7},
		{"(1 + 2) * 3", nil, 9},
		{"2^3^2", nil, 512},
		{"-x^2", map[string]float64{"x": 3}, -9},
		{"--2", nil, 2},
		{"+2", nil, 2},
		{"a*sin(pi/2)", map[string]float64{"a": 4}, 4},
		{"max(1, 2) + min(3, 4)", nil, 5},
		{"mod(-1, 3)", nil, 2},
		{"step(0) + step(-1)", nil, 1},
		{"round(-2.5)", nil, -2},
		{".5e1 + 1.", nil, 6},
		{"1e-1", nil, 0.1},
		{"ln(e)", nil, 1},
		{"  2  ", nil, 2},
	}
	for _, c := range cases {
		n, err := ParseExpr(c.src)
		if err != nil {
			t.Fatalf("%q: %v", c.src, err)
		}
		if got := EvalExpr(n, c.env); math.Abs(got-c.want) > 1e-9 {
			t.Errorf("%q = %v, want %v", c.src, got, c.want)
		}
	}
	n, _ := ParseExpr("y")
	if !math.IsNaN(EvalExpr(n, nil)) {
		t.Error("a missing variable should give NaN")
	}
}

func TestParseExprErrors(t *testing.T) {
	cases := map[string]string{
		"":          "the expression ends too early",
		"2x":        `unexpected "x"`,
		"(1 + 2":    `a ")" is missing`,
		"foo(1)":    `unknown function "foo"`,
		"sin(1, 2)": "sin takes 1 argument",
		"max(1)":    "max takes 2 arguments",
		"max(1, 2":  `a ")" is missing after max(...`,
		"1 # 2":     `unexpected "#"`,
		"1 +":       "the expression ends too early",
		")":         `unexpected ")"`,
	}
	for src, want := range cases {
		_, err := ParseExpr(src)
		if err == nil || err.Error() != want {
			t.Errorf("%q: got %v, want %q", src, err, want)
		}
		if e, ok := err.(ExprError); !ok || e.Kind != "syntax" {
			t.Errorf("%q: error kind should be syntax", src)
		}
	}
}

func TestExprVariables(t *testing.T) {
	n, err := ParseExpr("a*sin(b*x) + pi + a + e")
	if err != nil {
		t.Fatal(err)
	}
	if got := ExprVariables(n); !slices.Equal(got, []string{"a", "b", "x"}) {
		t.Fatalf("variables: %v", got)
	}
}
