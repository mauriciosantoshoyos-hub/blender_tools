package features

import (
	"fmt"
	"math"
	"slices"
	"strconv"
	"strings"
	"unicode"
)

// This file is the Go port of web/src/lib/expr.js: the same grammar,
// functions, constants and error messages, so the server refuses exactly the
// expressions the visuals would fail to draw.

// NodeKind names the kind of an expression tree node.
type NodeKind int

const (
	NodeNum NodeKind = iota
	NodeVar
	NodeNeg
	NodeBin
	NodeCall
)

// Node is one node of a parsed expression. Which fields mean something
// depends on Kind: Num for NodeNum, Name for NodeVar, A for NodeNeg, Op with
// A and B for NodeBin, Fn with Args for NodeCall.
type Node struct {
	Kind NodeKind
	Num  float64
	Name string
	Op   byte // one of + - * / ^
	Fn   string
	A, B *Node
	Args []Node
}

// ExprError is a syntax error in an expression. Kind is always "syntax".
type ExprError struct {
	Kind string
	Msg  string
}

func (e ExprError) Error() string { return e.Msg }

func syntaxErr(format string, args ...any) error {
	return ExprError{Kind: "syntax", Msg: fmt.Sprintf(format, args...)}
}

// exprFunc is one function an expression may call: its argument count and
// what it computes.
type exprFunc struct {
	arity int
	fn    func(args []float64) float64
}

func one(f func(float64) float64) exprFunc {
	return exprFunc{1, func(a []float64) float64 { return f(a[0]) }}
}

func two(f func(float64, float64) float64) exprFunc {
	return exprFunc{2, func(a []float64) float64 { return f(a[0], a[1]) }}
}

// jsRound rounds like JavaScript's Math.round: halves go up, also below 0.
func jsRound(x float64) float64 { return math.Floor(x + 0.5) }

func jsSign(x float64) float64 {
	switch {
	case x > 0:
		return 1
	case x < 0:
		return -1
	}
	return x // keeps 0, -0 and NaN as they are
}

// exprFunctions returns the functions an expression may call. It builds a
// new map each time so no caller can change another's table.
func exprFunctions() map[string]exprFunc {
	return map[string]exprFunc{
		"sin": one(math.Sin), "cos": one(math.Cos), "tan": one(math.Tan),
		"asin": one(math.Asin), "acos": one(math.Acos), "atan": one(math.Atan),
		"sinh": one(math.Sinh), "cosh": one(math.Cosh), "tanh": one(math.Tanh),
		"sqrt": one(math.Sqrt), "abs": one(math.Abs), "exp": one(math.Exp),
		"ln": one(math.Log), "log10": one(math.Log10), "log2": one(math.Log2),
		"floor": one(math.Floor), "ceil": one(math.Ceil), "round": one(jsRound),
		"sign": one(jsSign),
		"step": one(func(x float64) float64 {
			if x >= 0 {
				return 1
			}
			return 0
		}),
		"min": two(math.Min), "max": two(math.Max), "atan2": two(math.Atan2),
		"mod": two(func(a, b float64) float64 { return a - b*math.Floor(a/b) }),
	}
}

// exprConstant returns the value of a named constant and whether name is one.
func exprConstant(name string) (float64, bool) {
	switch name {
	case "pi":
		return math.Pi, true
	case "e":
		return math.E, true
	}
	return 0, false
}

func isDigit(r rune) bool { return r >= '0' && r <= '9' }

func isIdentStart(r rune) bool { return r == '_' || r < 128 && unicode.IsLetter(r) }

func isIdentPart(r rune) bool { return isIdentStart(r) || isDigit(r) }

// isJSSpace matches JavaScript's \s: Unicode white space plus the BOM.
func isJSSpace(r rune) bool { return unicode.IsSpace(r) || r == '\uFEFF' }

// scanDigits returns the index after the run of digits in src from i.
func scanDigits(src []rune, i int) int {
	for i < len(src) && isDigit(src[i]) {
		i++
	}
	return i
}

// scanExponent returns the index after an exponent (e, sign, digits) at i,
// or i when there is no complete exponent there.
func scanExponent(src []rune, i int) int {
	if i >= len(src) || (src[i] != 'e' && src[i] != 'E') {
		return i
	}
	j := i + 1
	if j < len(src) && (src[j] == '+' || src[j] == '-') {
		j++
	}
	if end := scanDigits(src, j); end > j {
		return end
	}
	return i
}

// scanNumber returns the index after a number starting at i, or i when no
// number starts there. Numbers are 12, 12., 12.5 or .5, each with an
// optional exponent.
func scanNumber(src []rune, i int) int {
	if i < len(src) && isDigit(src[i]) {
		j := scanDigits(src, i)
		if j < len(src) && src[j] == '.' {
			j = scanDigits(src, j+1)
		}
		return scanExponent(src, j)
	}
	if i+1 < len(src) && src[i] == '.' && isDigit(src[i+1]) {
		return scanExponent(src, scanDigits(src, i+1))
	}
	return i
}

// tokenize splits source into number, name and operator tokens.
// It returns a syntax error for any character outside the language.
func tokenize(source string) ([]string, error) {
	src := []rune(source)
	var toks []string
	i := 0
	for {
		for i < len(src) && isJSSpace(src[i]) {
			i++
		}
		if i >= len(src) {
			return toks, nil
		}
		if end := scanNumber(src, i); end > i {
			toks, i = append(toks, string(src[i:end])), end
			continue
		}
		if isIdentStart(src[i]) {
			end := i + 1
			for end < len(src) && isIdentPart(src[end]) {
				end++
			}
			toks, i = append(toks, string(src[i:end])), end
			continue
		}
		if !strings.ContainsRune("+-*/^(),", src[i]) {
			return nil, syntaxErr("unexpected %q", string(src[i]))
		}
		toks, i = append(toks, string(src[i])), i+1
	}
}

// ParseExpr parses source (such as "a*sin(b*x)") into an expression tree.
// Precedence, lowest first: + and -, then * and /, then unary minus, then ^
// (right-associative, so 2^3^2 = 2^9 and -x^2 = -(x^2)). It returns an
// ExprError when the text is not a valid expression.
func ParseExpr(source string) (Node, error) {
	toks, err := tokenize(source)
	if err != nil {
		return Node{}, err
	}
	n, i, err := parseSum(toks, 0)
	if err != nil {
		return Node{}, err
	}
	if i < len(toks) {
		return Node{}, syntaxErr("unexpected %q", toks[i])
	}
	return n, nil
}

// tokAt returns the token at i, or "" past the end.
func tokAt(toks []string, i int) string {
	if i < len(toks) {
		return toks[i]
	}
	return ""
}

// Each parse function below reads toks from i and returns the node and the
// index of the first token it did not use.

func parseSum(toks []string, i int) (Node, int, error) {
	a, i, err := parseProduct(toks, i)
	for err == nil && (tokAt(toks, i) == "+" || tokAt(toks, i) == "-") {
		op := toks[i][0]
		var b Node
		b, i, err = parseProduct(toks, i+1)
		left := a
		a = Node{Kind: NodeBin, Op: op, A: &left, B: &b}
	}
	return a, i, err
}

func parseProduct(toks []string, i int) (Node, int, error) {
	a, i, err := parseUnary(toks, i)
	for err == nil && (tokAt(toks, i) == "*" || tokAt(toks, i) == "/") {
		op := toks[i][0]
		var b Node
		b, i, err = parseUnary(toks, i+1)
		left := a
		a = Node{Kind: NodeBin, Op: op, A: &left, B: &b}
	}
	return a, i, err
}

func parseUnary(toks []string, i int) (Node, int, error) {
	switch tokAt(toks, i) {
	case "-":
		a, j, err := parseUnary(toks, i+1)
		return Node{Kind: NodeNeg, A: &a}, j, err
	case "+":
		return parseUnary(toks, i+1)
	}
	return parsePower(toks, i)
}

func parsePower(toks []string, i int) (Node, int, error) {
	base, i, err := parseAtom(toks, i)
	if err != nil || tokAt(toks, i) != "^" {
		return base, i, err
	}
	exp, i, err := parseUnary(toks, i+1)
	return Node{Kind: NodeBin, Op: '^', A: &base, B: &exp}, i, err
}

func parseAtom(toks []string, i int) (Node, int, error) {
	if i >= len(toks) {
		return Node{}, i, syntaxErr("the expression ends too early")
	}
	tok := toks[i]
	first := []rune(tok)[0]
	switch {
	case tok == "(":
		inner, j, err := parseSum(toks, i+1)
		if err != nil {
			return Node{}, j, err
		}
		if tokAt(toks, j) != ")" {
			return Node{}, j, syntaxErr(`a ")" is missing`)
		}
		return inner, j + 1, nil
	case isDigit(first) || first == '.':
		v, err := strconv.ParseFloat(tok, 64)
		if err != nil {
			return Node{}, i, syntaxErr("unexpected %q", tok)
		}
		return Node{Kind: NodeNum, Num: v}, i + 1, nil
	case isIdentStart(first):
		if tokAt(toks, i+1) != "(" {
			return Node{Kind: NodeVar, Name: tok}, i + 1, nil
		}
		return parseCall(toks, i)
	}
	return Node{}, i, syntaxErr("unexpected %q", tok)
}

// parseCall parses name(arg, ...) with toks[i] the name and toks[i+1] "(".
func parseCall(toks []string, i int) (Node, int, error) {
	name := toks[i]
	f, ok := exprFunctions()[name]
	if !ok {
		return Node{}, i, syntaxErr("unknown function %q", name)
	}
	arg, j, err := parseSum(toks, i+2)
	args := []Node{arg}
	for err == nil && tokAt(toks, j) == "," {
		arg, j, err = parseSum(toks, j+1)
		args = append(args, arg)
	}
	if err != nil {
		return Node{}, j, err
	}
	if tokAt(toks, j) != ")" {
		return Node{}, j, syntaxErr(`a ")" is missing after %s(...`, name)
	}
	if len(args) != f.arity {
		plural := "s"
		if f.arity == 1 {
			plural = ""
		}
		return Node{}, j, syntaxErr("%s takes %d argument%s", name, f.arity, plural)
	}
	return Node{Kind: NodeCall, Fn: name, Args: args}, j + 1, nil
}

// ExprVariables returns the names of the variables n uses, constants left
// out, sorted and without repeats.
func ExprVariables(n Node) []string {
	var walk func(n Node) []string
	walk = func(n Node) []string {
		switch n.Kind {
		case NodeVar:
			if _, isConst := exprConstant(n.Name); isConst {
				return nil
			}
			return []string{n.Name}
		case NodeNeg:
			return walk(*n.A)
		case NodeBin:
			return append(walk(*n.A), walk(*n.B)...)
		case NodeCall:
			var out []string
			for _, a := range n.Args {
				out = append(out, walk(a)...)
			}
			return out
		}
		return nil
	}
	names := walk(n)
	slices.Sort(names)
	return slices.Compact(names)
}

// EvalExpr returns the value of n with env giving each variable's value.
// A missing variable, like undefined maths, gives NaN.
func EvalExpr(n Node, env map[string]float64) float64 {
	switch n.Kind {
	case NodeNum:
		return n.Num
	case NodeVar:
		if v, ok := exprConstant(n.Name); ok {
			return v
		}
		if v, ok := env[n.Name]; ok {
			return v
		}
		return math.NaN()
	case NodeNeg:
		return -EvalExpr(*n.A, env)
	case NodeBin:
		return evalBin(n.Op, EvalExpr(*n.A, env), EvalExpr(*n.B, env))
	case NodeCall:
		args := make([]float64, len(n.Args))
		for i, a := range n.Args {
			args[i] = EvalExpr(a, env)
		}
		return exprFunctions()[n.Fn].fn(args)
	}
	return math.NaN()
}

func evalBin(op byte, a, b float64) float64 {
	switch op {
	case '+':
		return a + b
	case '-':
		return a - b
	case '*':
		return a * b
	case '/':
		return a / b
	case '^':
		return math.Pow(a, b)
	}
	return math.NaN()
}
