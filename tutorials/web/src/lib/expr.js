// A tiny, safe maths expression language for the visuals (see spec.md,
// "Expressions"). The page's CSP forbids eval and new Function, and lesson
// content should never run code, so expressions are parsed into a frozen tree
// and evaluated by walking it.

/**
 * @typedef {{ k: 'num', v: number }
 *   | { k: 'var', name: string }
 *   | { k: 'neg', a: Node }
 *   | { k: 'bin', op: '+' | '-' | '*' | '/' | '^', a: Node, b: Node }
 *   | { k: 'call', fn: string, args: Node[] }} Node
 * @typedef {{ ok: true, node: Node } | { ok: false, kind: 'syntax', error: string }} ParseResult
 * @typedef {Readonly<Record<string, number>>} Env
 */

/** Functions an expression may call, with how many arguments each takes. */
export const FUNCTIONS = Object.freeze({
	sin: [1, Math.sin], cos: [1, Math.cos], tan: [1, Math.tan],
	asin: [1, Math.asin], acos: [1, Math.acos], atan: [1, Math.atan],
	sinh: [1, Math.sinh], cosh: [1, Math.cosh], tanh: [1, Math.tanh],
	sqrt: [1, Math.sqrt], abs: [1, Math.abs], exp: [1, Math.exp],
	ln: [1, Math.log], log10: [1, Math.log10], log2: [1, Math.log2],
	floor: [1, Math.floor], ceil: [1, Math.ceil], round: [1, Math.round],
	sign: [1, Math.sign],
	// step(x) is 1 for x >= 0 and 0 below; it builds piecewise curves.
	step: [1, (/** @type {number} */ x) => (x >= 0 ? 1 : 0)],
	min: [2, Math.min], max: [2, Math.max], atan2: [2, Math.atan2],
	mod: [2, (/** @type {number} */ a, /** @type {number} */ b) => a - b * Math.floor(a / b)]
});

/** Named constants. They can't be used as parameter names. */
export const CONSTANTS = Object.freeze({ pi: Math.PI, e: Math.E });

/**
 * Split SOURCE into tokens.
 * @param {string} source the expression text
 * @returns {{ ok: true, tokens: string[] } | { ok: false, kind: 'syntax', error: string }}
 */
export function tokenize(source) {
	const re = /\s*(?:(\d+\.?\d*(?:[eE][+-]?\d+)?|\.\d+(?:[eE][+-]?\d+)?)|([A-Za-z_][A-Za-z_0-9]*)|(.))/gy;
	const tokens = [];
	let m;
	while (re.lastIndex < source.length && (m = re.exec(source)) !== null) {
		const tok = m[1] ?? m[2] ?? m[3];
		if (tok === undefined) break; // only trailing spaces were left
		if (m[3] !== undefined && !'+-*/^(),'.includes(tok)) {
			return { ok: false, kind: 'syntax', error: `unexpected "${tok}"` };
		}
		tokens.push(tok);
	}
	return { ok: true, tokens };
}

/**
 * Parse SOURCE into an expression tree.
 * Precedence, lowest first: + and -, then * and /, then unary minus, then ^
 * (right-associative, so 2^3^2 = 2^9 and -x^2 = -(x^2), as in maths).
 * @param {string} source the expression text, e.g. "a*sin(b*x)"
 * @returns {ParseResult} the tree, or a syntax error
 */
export function parse(source) {
	const t = tokenize(source);
	if (!t.ok) return t;
	const toks = t.tokens;
	let i = 0;
	/** @param {string} msg */
	const fail = (msg) => {
		throw new SyntaxError(msg);
	};
	/** @returns {Node} */
	const sum = () => {
		let a = product();
		while (toks[i] === '+' || toks[i] === '-') {
			const op = /** @type {'+'|'-'} */ (toks[i++]);
			a = { k: 'bin', op, a, b: product() };
		}
		return a;
	};
	/** @returns {Node} */
	const product = () => {
		let a = unary();
		while (toks[i] === '*' || toks[i] === '/') {
			const op = /** @type {'*'|'/'} */ (toks[i++]);
			a = { k: 'bin', op, a, b: unary() };
		}
		return a;
	};
	/** @returns {Node} */
	const unary = () => {
		if (toks[i] === '-') {
			i++;
			return { k: 'neg', a: unary() };
		}
		if (toks[i] === '+') {
			i++;
			return unary();
		}
		return power();
	};
	/** @returns {Node} */
	const power = () => {
		const base = atom();
		if (toks[i] === '^') {
			i++;
			return { k: 'bin', op: '^', a: base, b: unary() };
		}
		return base;
	};
	/** @returns {Node} */
	const atom = () => {
		const tok = toks[i++];
		if (tok === undefined) return fail('the expression ends too early');
		if (tok === '(') {
			const inner = sum();
			if (toks[i++] !== ')') fail('a ")" is missing');
			return inner;
		}
		if (/^[\d.]/.test(tok)) return { k: 'num', v: Number(tok) };
		if (/^[A-Za-z_]/.test(tok)) {
			if (toks[i] !== '(') return { k: 'var', name: tok };
			if (!(tok in FUNCTIONS)) fail(`unknown function "${tok}"`);
			i++;
			const args = [sum()];
			while (toks[i] === ',') {
				i++;
				args.push(sum());
			}
			if (toks[i++] !== ')') fail(`a ")" is missing after ${tok}(...`);
			const want = FUNCTIONS[/** @type {keyof typeof FUNCTIONS} */ (tok)][0];
			if (args.length !== want) fail(`${tok} takes ${want} argument${want === 1 ? '' : 's'}`);
			return { k: 'call', fn: tok, args };
		}
		return fail(`unexpected "${tok}"`);
	};
	try {
		const node = sum();
		if (i < toks.length) fail(`unexpected "${toks[i]}"`);
		return { ok: true, node: deepFreeze(node) };
	} catch (err) {
		return { ok: false, kind: 'syntax', error: /** @type {Error} */ (err).message };
	}
}

/**
 * Freeze NODE and everything under it, so a parsed tree can be shared safely.
 * @template T
 * @param {T} node
 * @returns {T}
 */
function deepFreeze(node) {
	if (node && typeof node === 'object') {
		Object.values(node).forEach(deepFreeze);
		Object.freeze(node);
	}
	return node;
}

/**
 * Return the names of the variables NODE uses (constants excluded).
 * @param {Node} node a parsed expression
 * @returns {string[]} sorted, without repeats
 */
export function variables(node) {
	/** @param {Node} n @returns {string[]} */
	const walk = (n) => {
		switch (n.k) {
			case 'num': return [];
			case 'var': return n.name in CONSTANTS ? [] : [n.name];
			case 'neg': return walk(n.a);
			case 'bin': return [...walk(n.a), ...walk(n.b)];
			case 'call': return n.args.flatMap(walk);
		}
	};
	return [...new Set(walk(node))].sort();
}

/**
 * Evaluate NODE with the variable values in ENV.
 * @param {Node} node a parsed expression
 * @param {Env} env the value of each variable
 * @returns {number} the result; NaN when a variable is missing or the maths is undefined
 */
export function evaluate(node, env) {
	switch (node.k) {
		case 'num': return node.v;
		case 'var':
			if (node.name in CONSTANTS) return CONSTANTS[/** @type {keyof typeof CONSTANTS} */ (node.name)];
			return node.name in env ? env[node.name] : NaN;
		case 'neg': return -evaluate(node.a, env);
		case 'bin': {
			const a = evaluate(node.a, env);
			const b = evaluate(node.b, env);
			switch (node.op) {
				case '+': return a + b;
				case '-': return a - b;
				case '*': return a * b;
				case '/': return a / b;
				case '^': return a ** b;
			}
			return NaN;
		}
		case 'call': {
			const fn = /** @type {(...a: number[]) => number} */ (
				FUNCTIONS[/** @type {keyof typeof FUNCTIONS} */ (node.fn)][1]
			);
			return fn(...node.args.map((a) => evaluate(a, env)));
		}
	}
}

/**
 * Parse SOURCE once and return a function of the variables.
 * @param {string} source the expression text
 * @returns {{ ok: true, fn: (env: Env) => number, vars: string[] } | { ok: false, kind: 'syntax', error: string }}
 */
export function compile(source) {
	const p = parse(source);
	if (!p.ok) return p;
	const node = p.node;
	return { ok: true, fn: (env) => evaluate(node, env), vars: variables(node) };
}

/**
 * Return the slope of F at X by a central difference.
 * @param {(x: number) => number} f the function
 * @param {number} x where to measure
 * @param {number} [h] the step; small against the plot's scale
 * @returns {number}
 */
export function slope(f, x, h = 1e-5) {
	return (f(x + h) - f(x - h)) / (2 * h);
}

/**
 * Return the integral of F from A to B by Simpson's rule.
 * @param {(x: number) => number} f the function
 * @param {number} a the lower limit
 * @param {number} b the upper limit (may be below A, giving a negative result)
 * @param {number} [n] how many slices; rounded up to an even number
 * @returns {number}
 */
export function integrate(f, a, b, n = 400) {
	const m = n % 2 === 0 ? n : n + 1;
	const h = (b - a) / m;
	let s = f(a) + f(b);
	for (let i = 1; i < m; i++) s += f(a + i * h) * (i % 2 === 0 ? 2 : 4);
	return (s * h) / 3;
}

/**
 * Format N for display with DIGITS significant figures, switching to
 * scientific notation (with ×10ⁿ) for very large or small numbers.
 * @param {number} n the value
 * @param {number} [digits] significant figures; 0 means round to a whole number
 * @returns {string}
 */
export function formatNumber(n, digits = 3) {
	if (!Number.isFinite(n)) return Number.isNaN(n) ? '—' : n > 0 ? '∞' : '−∞';
	if (n === 0) return '0';
	const abs = Math.abs(n);
	// 0 (or less) means a whole number, as lesson authors use it for counts.
	if (!(digits >= 1)) return abs < 1e15 ? Math.round(n).toString().replace('-', '−') : formatNumber(n, 3);
	digits = Math.min(15, Math.round(digits));
	if (abs >= 1e-3 && abs < 1e6) {
		const s = Number(n.toPrecision(digits)).toString();
		return s.replace('-', '−');
	}
	const [mant, exp] = n.toExponential(digits - 1).split('e');
	return `${Number(mant).toString().replace('-', '−')}×10${superscript(Number(exp))}`;
}

/**
 * Write the integer N with superscript digits.
 * @param {number} n
 * @returns {string}
 */
export function superscript(n) {
	const map = /** @type {Record<string, string>} */ ({
		'-': '⁻', 0: '⁰', 1: '¹', 2: '²', 3: '³', 4: '⁴', 5: '⁵', 6: '⁶', 7: '⁷', 8: '⁸', 9: '⁹'
	});
	return String(n).split('').map((c) => map[c] ?? c).join('');
}
