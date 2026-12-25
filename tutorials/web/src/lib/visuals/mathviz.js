// Pure maths behind the maths and statistics visuals. Components are the thin
// stateful shell: they hold slider values and randomness and pass them in here.
// Nothing in this file mutates its inputs or touches the DOM.

/** @typedef {readonly [number, number]} Pt */

// ---------------------------------------------------------------- curves

/**
 * Sample F across [X0, X1] and split the samples into drawable pieces.
 * A piece ends where F is NaN or infinite, and where the curve jumps from
 * above the window to below it (or back) between two samples, as at an
 * asymptote of tan x, so no false vertical line is drawn.
 * @param {(x: number) => number} f the function to draw
 * @param {number} x0 left end of the sampled interval
 * @param {number} x1 right end of the sampled interval
 * @param {number} n how many intervals to sample (n + 1 points)
 * @param {number} yLo bottom of the visible window, for jump detection
 * @param {number} yHi top of the visible window
 * @returns {Pt[][]} pieces of [x, y] points; y is limited to a few window
 *   heights beyond the window so SVG coordinates stay sane
 */
export function sampleSegments(f, x0, x1, n, yLo, yHi) {
	const h = yHi - yLo || 1;
	const lo = yLo - 4 * h;
	const hi = yHi + 4 * h;
	/** @type {Pt[][]} */
	const out = [];
	/** @type {Pt[]} */
	let cur = [];
	let prev = NaN;
	for (let i = 0; i <= n; i++) {
		const x = x0 + ((x1 - x0) * i) / n;
		const y = f(x);
		if (!Number.isFinite(y)) {
			if (cur.length > 1) out.push(cur);
			cur = [];
			prev = NaN;
			continue;
		}
		const jump = Number.isFinite(prev) && ((prev > yHi && y < yLo) || (prev < yLo && y > yHi));
		if (jump) {
			if (cur.length > 1) out.push(cur);
			cur = [];
		}
		cur.push([x, Math.min(hi, Math.max(lo, y))]); // local array, built once
		prev = y;
	}
	if (cur.length > 1) out.push(cur);
	return out;
}

/**
 * Build an SVG path "d" string from pieces of data points.
 * @param {readonly (readonly Pt[])[]} pieces each piece becomes one M…L… run
 * @param {(x: number) => number} sx maps data x to SVG x
 * @param {(y: number) => number} sy maps data y to SVG y
 * @returns {string}
 */
export function pathD(pieces, sx, sy) {
	return pieces
		.map((p) => p.map(([x, y], i) => `${i ? 'L' : 'M'}${sx(x).toFixed(1)} ${sy(y).toFixed(1)}`).join(''))
		.join('');
}

/**
 * Riemann rectangles for F on [A, B].
 * @param {(x: number) => number} f the function
 * @param {number} a start of the interval
 * @param {number} b end of the interval (may be below A; widths are then negative)
 * @param {number} n how many rectangles (rounded, at least 1)
 * @param {'left' | 'mid' | 'right'} rule where in each slice the height is taken
 * @returns {{ rects: { x0: number, x1: number, h: number }[], sum: number }}
 *   each rectangle's edges and height, and the signed sum of h × width
 *   (NaN heights count as 0 and are left out)
 */
export function riemann(f, a, b, n, rule) {
	const m = Math.max(1, Math.round(n));
	const w = (b - a) / m;
	const at = rule === 'left' ? 0 : rule === 'right' ? 1 : 0.5;
	const rects = Array.from({ length: m }, (_, i) => {
		const x0 = a + i * w;
		return { x0, x1: x0 + w, h: f(x0 + at * w) };
	}).filter((r) => Number.isFinite(r.h));
	return { rects, sum: rects.reduce((s, r) => s + r.h * w, 0) };
}

/**
 * Pick a padded y range that shows F over [X0, X1].
 * @param {(x: number) => number} f the function
 * @param {number} x0 left end
 * @param {number} x1 right end
 * @returns {[number, number]} [min, max]; [-1, 1] when F has no finite values
 */
export function autoRange(f, x0, x1) {
	const ys = Array.from({ length: 201 }, (_, i) => f(x0 + ((x1 - x0) * i) / 200)).filter(Number.isFinite);
	if (!ys.length) return [-1, 1];
	const lo = Math.min(...ys);
	const hi = Math.max(...ys);
	const pad = (hi - lo || Math.abs(hi) || 1) * 0.1;
	return [lo - pad, hi + pad];
}

// ---------------------------------------------------------------- fractions

/**
 * Greatest common divisor of two integers.
 * @param {number} a first integer (sign ignored)
 * @param {number} b second integer (sign ignored)
 * @returns {number} the gcd; gcd(0, 0) is 0
 */
export function gcd(a, b) {
	let x = Math.abs(Math.round(a));
	let y = Math.abs(Math.round(b));
	while (y) [x, y] = [y, x % y];
	return x;
}

/**
 * Least common multiple of two integers.
 * @param {number} a first integer
 * @param {number} b second integer
 * @returns {number} the lcm; 0 if either is 0
 */
export function lcm(a, b) {
	return a && b ? Math.abs(Math.round(a) * Math.round(b)) / gcd(a, b) : 0;
}

/**
 * Write N/D in lowest terms with a positive denominator.
 * @param {number} n numerator
 * @param {number} d denominator (not 0)
 * @returns {{ n: number, d: number }}
 */
export function simplify(n, d) {
	const g = gcd(n, d) || 1;
	const s = d < 0 ? -1 : 1;
	return { n: (s * n) / g, d: (s * d) / g };
}

/**
 * Combine a/b and c/d with OP, keeping the working a learner would write.
 * @param {number} a numerator 1
 * @param {number} b denominator 1
 * @param {number} c numerator 2
 * @param {number} d denominator 2
 * @param {'+' | '-' | '×' | '÷'} op the operation
 * @returns {{ ok: true, common: number, a2: number, c2: number, raw: { n: number, d: number }, result: { n: number, d: number } }
 *   | { ok: false, error: string }}
 *   common is the shared denominator (lcm of b and d); a2 and c2 are the
 *   numerators over it; raw is the unsimplified answer, result the simplified one
 */
export function fractionOp(a, b, c, d, op) {
	if (b === 0 || d === 0) return { ok: false, error: 'a denominator is 0' };
	const common = lcm(b, d);
	const a2 = (a * common) / b;
	const c2 = (c * common) / d;
	/** @type {{ n: number, d: number }} */
	let raw;
	if (op === '+') raw = { n: a2 + c2, d: common };
	else if (op === '-') raw = { n: a2 - c2, d: common };
	else if (op === '×') raw = { n: a * c, d: b * d };
	else {
		if (c === 0) return { ok: false, error: 'dividing by 0' };
		raw = { n: a2, d: c2 };
	}
	return { ok: true, common, a2, c2, raw, result: simplify(raw.n, raw.d) };
}

// ---------------------------------------------------------------- number line

/**
 * The hops that show A op B on a number line.
 * "+" starts at A and hops B; "-" starts at A and hops −B (adding the
 * opposite); "×" starts at 0 and makes |B| hops of A (of −A when B < 0).
 * @param {number} a the first number
 * @param {number} b the second number (rounded for "×")
 * @param {'+' | '-' | '×'} op the operation
 * @param {number} [maxHops] cap on the number of "×" hops drawn
 * @returns {{ start: number, end: number, hops: { from: number, to: number }[] }}
 */
export function numberLineHops(a, b, op, maxHops = 20) {
	if (op === '×') {
		const k = Math.round(b);
		const size = k < 0 ? -a : a;
		const count = Math.min(Math.abs(k), maxHops);
		const hops = Array.from({ length: count }, (_, i) => ({ from: i * size, to: (i + 1) * size }));
		return { start: 0, end: a * k, hops };
	}
	const step = op === '-' ? -b : b;
	return { start: a, end: a + step, hops: step === 0 ? [] : [{ from: a, to: a + step }] };
}

// ---------------------------------------------------------------- ODEs

/**
 * One classical Runge–Kutta (RK4) step of dy/dx = F(x, y).
 * @param {(x: number, y: number) => number} f the slope function
 * @param {number} x current x
 * @param {number} y current y
 * @param {number} h step size (negative to go left)
 * @returns {Pt} the next [x, y]
 */
export function rk4Step(f, x, y, h) {
	const k1 = f(x, y);
	const k2 = f(x + h / 2, y + (h / 2) * k1);
	const k3 = f(x + h / 2, y + (h / 2) * k2);
	const k4 = f(x + h, y + h * k3);
	return [x + h, y + (h / 6) * (k1 + 2 * k2 + 2 * k3 + k4)];
}

/**
 * Solve dy/dx = F(x, y) through (X0, Y0) in both directions until the curve
 * leaves the box (with a small margin), stops being finite, or MAX steps pass.
 * @param {(x: number, y: number) => number} f the slope function
 * @param {Pt} start the point [x0, y0] the solution passes through
 * @param {{ x: [number, number], y: [number, number] }} box the visible window
 * @param {number} [steps] steps across the window's width; more is smoother
 * @param {number} [max] safety cap on steps in each direction
 * @returns {Pt[]} the points from left to right
 */
export function solveOde(f, start, box, steps = 300, max = 2000) {
	const h = (box.x[1] - box.x[0]) / steps;
	const ySpan = box.y[1] - box.y[0];
	/** @param {Pt} p */
	const inside = ([x, y]) =>
		Number.isFinite(y) &&
		x >= box.x[0] - h && x <= box.x[1] + h &&
		y >= box.y[0] - ySpan && y <= box.y[1] + ySpan;
	/** @param {number} dir @returns {Pt[]} */
	const run = (dir) => {
		/** @type {Pt[]} */
		const pts = [];
		let p = start;
		for (let i = 0; i < max; i++) {
			const q = rk4Step(f, p[0], p[1], dir * h);
			if (!inside(q)) {
				if (Number.isFinite(q[1])) pts.push(q);
				break;
			}
			pts.push(q);
			p = q;
		}
		return pts;
	};
	return [...run(-1).reverse(), start, ...run(1)];
}

// ---------------------------------------------------------------- matrices

/** @typedef {readonly [readonly [number, number], readonly [number, number]]} Mat2 */

/**
 * Apply the 2×2 matrix M to the vector V.
 * @param {Mat2} m the matrix [[a, b], [c, d]]
 * @param {Pt} v the vector [x, y]
 * @returns {Pt} [a x + b y, c x + d y]
 */
export function apply2(m, v) {
	return [m[0][0] * v[0] + m[0][1] * v[1], m[1][0] * v[0] + m[1][1] * v[1]];
}

/**
 * Determinant of a 2×2 matrix: the factor by which it scales areas
 * (negative when it flips orientation).
 * @param {Mat2} m the matrix [[a, b], [c, d]]
 * @returns {number} ad − bc
 */
export function det2(m) {
	return m[0][0] * m[1][1] - m[0][1] * m[1][0];
}

/**
 * Real eigenvalues and unit eigenvectors of a 2×2 matrix.
 * @param {Mat2} m the matrix [[a, b], [c, d]]
 * @returns {{ value: number, vector: Pt }[]} none when the eigenvalues are
 *   complex (a rotation); one or two otherwise. For a multiple of the
 *   identity every direction works, and the two axes are returned.
 */
export function eigen2(m) {
	const [[a, b], [c, d]] = m;
	const tr = a + d;
	const disc = (tr * tr) / 4 - det2(m);
	const eps = 1e-12 * Math.max(1, tr * tr);
	if (disc < -eps) return [];
	const r = Math.sqrt(Math.max(0, disc));
	const values = r <= Math.sqrt(eps) ? [tr / 2] : [tr / 2 + r, tr / 2 - r];
	/** @param {Pt} v @returns {Pt} */
	const unit = ([x, y]) => {
		const len = Math.hypot(x, y);
		return [x / len, y / len];
	};
	const tiny = 1e-12;
	if (Math.abs(b) < tiny && Math.abs(c) < tiny) {
		if (Math.abs(a - d) < tiny) return [{ value: a, vector: [1, 0] }, { value: a, vector: [0, 1] }];
		return [{ value: a, vector: [1, 0] }, { value: d, vector: [0, 1] }];
	}
	return values.map((l) => ({
		value: l,
		vector: unit(Math.abs(b) >= Math.abs(c) ? [b, l - a] : [l - d, c])
	}));
}

// ---------------------------------------------------------------- descent

/**
 * The x positions visited by gradient descent on F.
 * @param {(x: number) => number} f the function to minimise
 * @param {number} x0 the starting x
 * @param {number} rate the learning rate: each step moves −rate × slope
 * @param {number} steps how many steps to take
 * @param {number} [limit] stop early once |x| passes this (divergence)
 * @returns {number[]} x0 and every later x, at most STEPS + 1 values; it
 *   stops early when the slope is not finite or x passes LIMIT
 */
export function descentPath(f, x0, rate, steps, limit = 1e6) {
	const h = 1e-5 * Math.max(1, Math.abs(x0));
	const xs = [x0];
	let x = x0;
	for (let i = 0; i < steps; i++) {
		const g = (f(x + h) - f(x - h)) / (2 * h);
		if (!Number.isFinite(g)) break;
		x = x - rate * g;
		xs.push(x);
		if (!Number.isFinite(x) || Math.abs(x) > limit) break;
	}
	return xs;
}

// ---------------------------------------------------------------- regression

/**
 * A repeatable list of pseudo-random numbers in [0, 1) (mulberry32).
 * @param {number} seed any integer; the same seed gives the same list
 * @param {number} count how many numbers
 * @returns {number[]}
 */
export function randomSequence(seed, count) {
	let s = seed >>> 0;
	return Array.from({ length: count }, () => {
		s = (s + 0x6d2b79f5) >>> 0;
		let t = s;
		t = Math.imul(t ^ (t >>> 15), t | 1);
		t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
		return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
	});
}

/**
 * A standard normal number from two uniform numbers (Box–Muller).
 * @param {number} u1 uniform in (0, 1]; 0 is nudged up
 * @param {number} u2 uniform in [0, 1)
 * @returns {number}
 */
export function normalFrom(u1, u2) {
	return Math.sqrt(-2 * Math.log(Math.max(u1, 1e-12))) * Math.cos(2 * Math.PI * u2);
}

/**
 * Noisy points around the line y = slope·x + intercept, x in [0.5, 9.5]
 * (kept off the edges of a 0–10 axis).
 * @param {{ slope: number, intercept: number, noise: number, n: number }} spec
 *   the hidden line, the noise's standard deviation and the point count
 * @param {readonly number[]} uniforms at least 3·n uniform numbers in [0, 1)
 * @returns {Pt[]}
 */
export function noisyLine(spec, uniforms) {
	return Array.from({ length: spec.n }, (_, i) => {
		const x = 0.5 + 9 * uniforms[3 * i];
		const e = normalFrom(1 - uniforms[3 * i + 1], uniforms[3 * i + 2]);
		return /** @type {Pt} */ ([x, spec.slope * x + spec.intercept + spec.noise * e]);
	});
}

/**
 * Least-squares line through POINTS, with the correlation.
 * @param {readonly Pt[]} points the data
 * @returns {{ slope: number, intercept: number, r: number, r2: number }}
 *   NaN fields when there are fewer than 2 points or all x are equal
 */
export function leastSquares(points) {
	const n = points.length;
	const mx = points.reduce((s, p) => s + p[0], 0) / n;
	const my = points.reduce((s, p) => s + p[1], 0) / n;
	const sxx = points.reduce((s, p) => s + (p[0] - mx) ** 2, 0);
	const syy = points.reduce((s, p) => s + (p[1] - my) ** 2, 0);
	const sxy = points.reduce((s, p) => s + (p[0] - mx) * (p[1] - my), 0);
	if (n < 2 || sxx === 0) return { slope: NaN, intercept: NaN, r: NaN, r2: NaN };
	const slope = sxy / sxx;
	const r = syy === 0 ? 1 : sxy / Math.sqrt(sxx * syy);
	return { slope, intercept: my - slope * mx, r, r2: r * r };
}

/**
 * Sum of squared vertical distances from POINTS to y = m·x + b.
 * @param {readonly Pt[]} points the data
 * @param {number} m the line's slope
 * @param {number} b the line's intercept
 * @returns {number}
 */
export function sse(points, m, b) {
	return points.reduce((s, [x, y]) => s + (y - (m * x + b)) ** 2, 0);
}

// ---------------------------------------------------------------- sampling

/** @typedef {'coin' | 'die' | 'means'} SampleMode */

/**
 * How many uniforms one sample needs.
 * @param {SampleMode} mode what is sampled
 * @param {number} n dice per sample for "means"
 * @returns {number}
 */
export function uniformsPerSample(mode, n) {
	return mode === 'means' ? Math.max(1, Math.round(n)) : 1;
}

/**
 * The bins of the histogram for MODE: their labels and values.
 * @param {SampleMode} mode what is sampled
 * @param {number} n dice per sample for "means"
 * @returns {{ value: number, label: string }[]} coin: tails 0 / heads 1;
 *   die: 1–6; means: every possible mean k/n from 1 to 6
 */
export function sampleBins(mode, n) {
	if (mode === 'coin') return [{ value: 1, label: 'H' }, { value: 0, label: 'T' }];
	if (mode === 'die') return [1, 2, 3, 4, 5, 6].map((v) => ({ value: v, label: String(v) }));
	const m = Math.max(1, Math.round(n));
	return Array.from({ length: 5 * m + 1 }, (_, k) => {
		const v = (m + k) / m;
		return { value: v, label: Number.isInteger(v) ? String(v) : '' };
	});
}

/**
 * One sample: its value and its bin index in sampleBins.
 * @param {SampleMode} mode what is sampled
 * @param {number} n dice per sample for "means"
 * @param {readonly number[]} u uniforms in [0, 1), uniformsPerSample(mode, n) of them
 * @returns {{ value: number, bin: number, faces: number[] }} faces are the
 *   dice rolled (one entry for a die, none for a coin)
 */
export function drawSample(mode, n, u) {
	if (mode === 'coin') {
		const heads = u[0] < 0.5;
		return { value: heads ? 1 : 0, bin: heads ? 0 : 1, faces: [] };
	}
	const m = uniformsPerSample(mode, n);
	const faces = u.slice(0, m).map((x) => Math.min(6, Math.floor(x * 6) + 1));
	const total = faces.reduce((s, f) => s + f, 0);
	if (mode === 'die') return { value: total, bin: total - 1, faces };
	return { value: total / m, bin: total - m, faces };
}

/**
 * The exact probability of each bin in sampleBins(mode, n).
 * @param {SampleMode} mode what is sampled
 * @param {number} n dice per sample for "means"
 * @returns {number[]} probabilities in bin order, summing to 1
 */
export function expectedProbs(mode, n) {
	if (mode === 'coin') return [0.5, 0.5];
	if (mode === 'die') return Array(6).fill(1 / 6);
	// Distribution of the sum of m dice, by repeated convolution with one die.
	const m = uniformsPerSample(mode, n);
	/** @type {number[]} */
	let dist = [1];
	for (let i = 0; i < m; i++) {
		const prev = dist;
		dist = Array.from({ length: prev.length + 5 }, (_, k) => {
			let s = 0;
			for (let f = 0; f < 6; f++) if (k - f >= 0 && k - f < prev.length) s += prev[k - f] / 6;
			return s;
		});
	}
	return dist;
}

/**
 * Add the bins in BINS to COUNTS.
 * @param {readonly number[]} counts the current count per bin
 * @param {readonly number[]} bins bin indices to add one to each
 * @returns {number[]} a new array of counts
 */
export function tally(counts, bins) {
	const out = [...counts];
	for (const b of bins) out[b] = (out[b] ?? 0) + 1;
	return out;
}

/**
 * Mean and standard deviation of the samples in a histogram.
 * @param {readonly number[]} counts the count per bin
 * @param {readonly number[]} values the value of each bin
 * @returns {{ n: number, mean: number, sd: number }} NaN mean/sd when empty
 */
export function histStats(counts, values) {
	const n = counts.reduce((s, c) => s + c, 0);
	if (!n) return { n, mean: NaN, sd: NaN };
	const mean = counts.reduce((s, c, i) => s + c * values[i], 0) / n;
	const v = counts.reduce((s, c, i) => s + c * (values[i] - mean) ** 2, 0) / n;
	return { n, mean, sd: Math.sqrt(v) };
}

/**
 * The theoretical mean and standard deviation of one sample.
 * @param {SampleMode} mode what is sampled
 * @param {number} n dice per sample for "means"
 * @returns {{ mean: number, sd: number }}
 */
export function expectedStats(mode, n) {
	if (mode === 'coin') return { mean: 0.5, sd: 0.5 };
	const die = Math.sqrt(35 / 12);
	return mode === 'die' ? { mean: 3.5, sd: die } : { mean: 3.5, sd: die / Math.sqrt(uniformsPerSample(mode, n)) };
}

// ---------------------------------------------------------------- Bayes

/**
 * Split TOTAL people by condition and test result.
 * @param {number} total how many people
 * @param {number} prevalence fraction who have the condition
 * @param {number} sensitivity fraction of those who test positive
 * @param {number} falsePositive fraction of healthy people who test positive
 * @returns {{ sick: number, tp: number, fn: number, fp: number, tn: number, posterior: number, exact: number }}
 *   whole-person counts (rounded), the posterior P(condition | positive)
 *   from those counts, and the exact posterior from the fractions
 */
export function bayesCounts(total, prevalence, sensitivity, falsePositive) {
	const sick = Math.round(total * prevalence);
	const tp = Math.round(sick * sensitivity);
	const fp = Math.round((total - sick) * falsePositive);
	const pPos = prevalence * sensitivity + (1 - prevalence) * falsePositive;
	return {
		sick,
		tp,
		fn: sick - tp,
		fp,
		tn: total - sick - fp,
		posterior: tp + fp ? tp / (tp + fp) : NaN,
		exact: pPos ? (prevalence * sensitivity) / pPos : NaN
	};
}

// ---------------------------------------------------------------- formulas

/**
 * The size range of a formula's result over the corners and centre of its
 * input box, used to scale the result bar.
 * @param {(env: Record<string, number>) => number} fn the compiled formula
 * @param {readonly { name: string, min: number, max: number, value: number }[]} inputs
 *   the sliders; only the first 10 vary, the rest stay at their value
 * @returns {{ maxAbs: number, minAbs: number }} largest |result| and smallest
 *   non-zero |result| seen; maxAbs 0 when nothing finite was seen
 */
export function outputRange(fn, inputs) {
	const vary = inputs.slice(0, 10);
	const fixed = Object.fromEntries(inputs.map((i) => [i.name, i.value]));
	const corners = Array.from({ length: 2 ** vary.length }, (_, mask) => ({
		...fixed,
		...Object.fromEntries(vary.map((inp, j) => [inp.name, mask & (1 << j) ? inp.max : inp.min]))
	}));
	const centre = { ...fixed, ...Object.fromEntries(vary.map((i) => [i.name, (i.min + i.max) / 2])) };
	const mags = [...corners, centre].map((env) => Math.abs(fn(env))).filter(Number.isFinite);
	const nonzero = mags.filter((m) => m > 0);
	return { maxAbs: mags.length ? Math.max(...mags) : 0, minAbs: nonzero.length ? Math.min(...nonzero) : 0 };
}

/**
 * How full a result bar should be, from 0 to 1.
 * @param {number} v the result
 * @param {number | undefined} max the author's full-bar value, if any (linear)
 * @param {{ maxAbs: number, minAbs: number }} range from outputRange, used
 *   when MAX is absent: linear if the range spans under 100×, else log
 * @returns {number}
 */
export function barFraction(v, max, range) {
	const a = Math.abs(v);
	if (!Number.isFinite(a)) return 0;
	const clamp01 = (/** @type {number} */ x) => Math.min(1, Math.max(0, x));
	if (max !== undefined && max > 0) return clamp01(a / max);
	if (!(range.maxAbs > 0)) return 0;
	if (!(range.minAbs > 0) || range.maxAbs / range.minAbs < 100) return clamp01(a / range.maxAbs);
	if (a <= 0) return 0;
	// Log scale, keeping a sliver for the smallest value so it stays visible.
	const lo = Math.log10(range.minAbs);
	const hi = Math.log10(range.maxAbs);
	return clamp01(0.04 + (0.96 * (Math.log10(a) - lo)) / (hi - lo));
}

// ---------------------------------------------------------------- pointer

/**
 * Convert a pointer position to viewBox coordinates of an SVG drawn with a
 * fixed viewBox and preserved aspect ratio (the default "xMidYMid meet").
 * @param {number} clientX pointer x in the page
 * @param {number} clientY pointer y in the page
 * @param {{ left: number, top: number, width: number, height: number }} rect the SVG's bounding box
 * @param {number} w viewBox width
 * @param {number} h viewBox height
 * @returns {Pt} [x, y] in viewBox units
 */
export function toViewBox(clientX, clientY, rect, w, h) {
	const k = Math.min(rect.width / w, rect.height / h) || 1;
	const ox = (rect.width - w * k) / 2;
	const oy = (rect.height - h * k) / 2;
	return [(clientX - rect.left - ox) / k, (clientY - rect.top - oy) / k];
}
