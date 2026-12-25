// Tests for the pure maths behind the visuals. Run: node --test src/lib/visuals/mathviz.test.js
import { test } from 'node:test';
import assert from 'node:assert/strict';
import {
	sampleSegments, pathD, riemann, autoRange, gcd, lcm, simplify, fractionOp, numberLineHops,
	rk4Step, solveOde, apply2, det2, eigen2, descentPath, randomSequence, normalFrom, noisyLine,
	leastSquares, sse, sampleBins, drawSample, tally, histStats, expectedStats, uniformsPerSample,
	bayesCounts, expectedProbs, outputRange, barFraction, toViewBox
} from './mathviz.js';

const near = (/** @type {number} */ a, /** @type {number} */ b, eps = 1e-6) =>
	assert.ok(Math.abs(a - b) < eps, `${a} is not near ${b}`);

test('sampleSegments breaks at NaN and at asymptote jumps', () => {
	const sqrt = sampleSegments(Math.sqrt, -1, 1, 20, -2, 2);
	assert.equal(sqrt.length, 1);
	assert.ok(sqrt[0][0][0] >= 0);
	const tan = sampleSegments(Math.tan, -3, 3, 600, -5, 5);
	assert.equal(tan.length, 3);
	const flat = sampleSegments(() => 1e300, 0, 1, 4, -1, 1);
	assert.ok(flat[0].every(([, y]) => y <= 9));
});

test('pathD writes one M per piece', () => {
	const d = pathD([[[0, 0], [1, 1]], [[2, 2], [3, 3]]], (x) => x, (y) => y);
	assert.equal(d, 'M0.0 0.0L1.0 1.0M2.0 2.0L3.0 3.0');
});

test('riemann sums approach the integral', () => {
	const sq = (/** @type {number} */ x) => x * x;
	near(riemann(sq, 0, 1, 1000, 'mid').sum, 1 / 3, 1e-6);
	near(riemann(sq, 0, 1, 1, 'left').sum, 0);
	near(riemann(sq, 0, 1, 1, 'right').sum, 1);
	near(riemann(sq, 1, 0, 1000, 'mid').sum, -1 / 3, 1e-6);
	assert.equal(riemann(sq, 0, 1, 4, 'left').rects.length, 4);
});

test('autoRange pads and survives no finite values', () => {
	const [lo, hi] = autoRange((x) => x, 0, 10);
	assert.ok(lo < 0 && hi > 10);
	assert.deepEqual(autoRange(() => NaN, 0, 1), [-1, 1]);
});

test('fraction arithmetic', () => {
	assert.equal(gcd(12, -18), 6);
	assert.equal(lcm(4, 6), 12);
	assert.deepEqual(simplify(6, -8), { n: -3, d: 4 });
	const add = fractionOp(1, 2, 1, 3, '+');
	assert.ok(add.ok);
	if (add.ok) {
		assert.equal(add.common, 6);
		assert.deepEqual([add.a2, add.c2], [3, 2]);
		assert.deepEqual(add.result, { n: 5, d: 6 });
	}
	const sub = fractionOp(1, 4, 1, 2, '-');
	assert.ok(sub.ok && sub.result.n === -1 && sub.result.d === 4);
	const mul = fractionOp(2, 3, 3, 4, '×');
	assert.ok(mul.ok && mul.result.n === 1 && mul.result.d === 2);
	const div = fractionOp(1, 2, 1, 4, '÷');
	assert.ok(div.ok && div.result.n === 2 && div.result.d === 1);
	assert.equal(fractionOp(1, 2, 0, 3, '÷').ok, false);
	assert.equal(fractionOp(1, 0, 1, 3, '+').ok, false);
});

test('number line hops', () => {
	assert.deepEqual(numberLineHops(3, -5, '+'), { start: 3, end: -2, hops: [{ from: 3, to: -2 }] });
	assert.equal(numberLineHops(3, -5, '-').end, 8);
	const m = numberLineHops(2, -3, '×');
	assert.equal(m.end, -6);
	assert.equal(m.hops.length, 3);
	assert.equal(m.hops[2].to, -6);
});

test('rk4 solves dy/dx = y', () => {
	const f = (/** @type {number} */ _x, /** @type {number} */ y) => y;
	const [, y] = rk4Step(f, 0, 1, 0.1);
	near(y, Math.exp(0.1), 1e-6);
	const pts = solveOde(f, [0, 1], { x: [-2, 2], y: [-10, 10] });
	assert.ok(pts[0][0] < -1.9);
	const right = pts[pts.length - 1];
	assert.ok(right[0] >= 2);
	near(right[1], Math.exp(right[0]), 1e-4);
	assert.ok(pts.every(([x], i) => i === 0 || x > pts[i - 1][0]));
});

test('matrices: apply, det, eigen', () => {
	assert.deepEqual(apply2([[1, 2], [3, 4]], [1, 1]), [3, 7]);
	assert.equal(det2([[1, 2], [3, 4]]), -2);
	assert.deepEqual(eigen2([[0, -1], [1, 0]]), []);
	const e = eigen2([[2, 1], [1, 2]]);
	assert.equal(e.length, 2);
	near(e[0].value, 3);
	near(Math.abs(e[0].vector[0]), Math.SQRT1_2);
	const diag = eigen2([[2, 0], [0, 5]]);
	assert.deepEqual(diag.map((d) => d.value), [2, 5]);
	const shear = eigen2([[1, 1], [0, 1]]);
	assert.equal(shear.length, 1);
	near(shear[0].vector[1], 0);
	for (const { value, vector } of eigen2([[1, 2], [3, -1]])) {
		const mv = apply2([[1, 2], [3, -1]], vector);
		near(mv[0], value * vector[0]);
		near(mv[1], value * vector[1]);
	}
});

test('gradient descent converges and diverges', () => {
	const xs = descentPath((x) => x * x, 4, 0.1, 100);
	assert.equal(xs.length, 101);
	near(xs[100], 0, 1e-6);
	const wild = descentPath((x) => x * x, 1, 1.5, 100);
	assert.ok(wild.length < 101);
});

test('random sequence is repeatable and in range', () => {
	const a = randomSequence(7, 50);
	assert.deepEqual(a, randomSequence(7, 50));
	assert.ok(a.every((u) => u >= 0 && u < 1));
	assert.notDeepEqual(a, randomSequence(8, 50));
	assert.ok(Number.isFinite(normalFrom(0, 0.3)));
});

test('least squares recovers a clean line', () => {
	const pts = noisyLine({ slope: 2, intercept: 1, noise: 0, n: 10 }, randomSequence(3, 30));
	const fit = leastSquares(pts);
	near(fit.slope, 2);
	near(fit.intercept, 1);
	near(fit.r2, 1);
	near(sse(pts, 2, 1), 0);
	assert.ok(Number.isNaN(leastSquares([[1, 1]]).slope));
});

test('sampling bins, draws and stats', () => {
	assert.equal(sampleBins('means', 2).length, 11);
	assert.equal(sampleBins('die', 1).length, 6);
	assert.equal(drawSample('coin', 1, [0.2]).bin, 0);
	assert.equal(drawSample('die', 1, [0.999]).value, 6);
	const m = drawSample('means', 3, [0, 0.5, 0.99]);
	assert.deepEqual(m.faces, [1, 4, 6]);
	assert.equal(m.bin, 11 - 3);
	near(m.value, 11 / 3);
	assert.equal(sampleBins('means', 3)[m.bin].value, m.value);
	const c = [0, 0, 0];
	assert.deepEqual(tally(c, [0, 2, 2]), [1, 0, 2]);
	assert.deepEqual(c, [0, 0, 0]);
	const s = histStats([1, 0, 1], [1, 2, 3]);
	assert.deepEqual([s.n, s.mean, s.sd], [2, 2, 1]);
	near(expectedStats('means', 4).sd, Math.sqrt(35 / 12) / 2);
	assert.equal(uniformsPerSample('die', 9), 1);
	const two = expectedProbs('means', 2);
	assert.equal(two.length, sampleBins('means', 2).length);
	near(two[5], 6 / 36);
	near(two.reduce((a, b) => a + b, 0), 1);
	assert.equal(expectedProbs('coin', 1).length, 2);
});

test('bayes counts for the classic test', () => {
	const b = bayesCounts(1000, 0.01, 0.9, 0.09);
	assert.deepEqual([b.sick, b.tp, b.fn, b.fp, b.tn], [10, 9, 1, 89, 901]);
	near(b.posterior, 9 / 98);
	near(b.exact, 0.009 / (0.009 + 0.99 * 0.09));
});

test('formula bars', () => {
	const r = outputRange((e) => e.m * e.a, [
		{ name: 'm', min: 1, max: 10, value: 2 },
		{ name: 'a', min: 0, max: 5, value: 1 }
	]);
	assert.equal(r.maxAbs, 50);
	near(barFraction(25, undefined, r), 0.5);
	near(barFraction(5, 10, r), 0.5);
	assert.equal(barFraction(50, 10, r), 1);
	const wide = { maxAbs: 1e6, minAbs: 1 };
	near(barFraction(1e6, undefined, wide), 1);
	near(barFraction(1e3, undefined, wide), 0.52);
	assert.equal(barFraction(NaN, undefined, wide), 0);
});

test('toViewBox maps pointer to viewBox units', () => {
	assert.deepEqual(toViewBox(150, 90, { left: 0, top: 0, width: 300, height: 180 }, 600, 360), [300, 180]);
});
