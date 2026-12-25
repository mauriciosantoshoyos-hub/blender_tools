import { test } from 'node:test';
import assert from 'node:assert/strict';
import { compile, parse, formatNumber, integrate, slope, variables } from './expr.js';

const val = (/** @type {string} */ s, env = {}) => {
	const c = compile(s);
	assert.ok(c.ok, s);
	return c.fn(env);
};

test('precedence follows maths', () => {
	assert.equal(val('1+2*3'), 7);
	assert.equal(val('2^3^2'), 512);
	assert.equal(val('-x^2', { x: 3 }), -9);
	assert.equal(val('(1+2)*3'), 9);
	assert.equal(val('2*-3'), -6);
	assert.equal(val('10/2/5'), 1);
});

test('functions, constants and variables', () => {
	assert.ok(Math.abs(val('sin(pi/2)') - 1) < 1e-12);
	assert.equal(val('max(a, b)', { a: 2, b: 5 }), 5);
	assert.equal(val('step(x)', { x: 0 }), 1);
	assert.equal(val('1.5e3'), 1500);
	assert.ok(Number.isNaN(val('y')));
	const p = parse('a*sin(b*x)+pi');
	assert.ok(p.ok);
	if (p.ok) assert.deepEqual(variables(p.node), ['a', 'b', 'x']);
});

test('bad input is an error value, never a throw', () => {
	for (const s of ['1+', 'sin(1,2)', 'foo(1)', '2 $ 3', '(1', '1)', '']) {
		const p = parse(s);
		assert.equal(p.ok, false, s);
	}
});

test('calculus helpers', () => {
	assert.ok(Math.abs(integrate((x) => x * x, 0, 3) - 9) < 1e-9);
	assert.ok(Math.abs(slope((x) => x * x, 2) - 4) < 1e-6);
});

test('number formatting', () => {
	assert.equal(formatNumber(1234.5, 3), '1230');
	assert.equal(formatNumber(6.02e23, 3), '6.02×10²³');
	assert.equal(formatNumber(-0.5), '−0.5');
	assert.equal(formatNumber(1.6e-19, 2), '1.6×10⁻¹⁹');
});

test('digits 0 means a whole number', () => {
	assert.equal(formatNumber(1234.6, 0), '1235');
	assert.equal(formatNumber(-2.4, 0), '−2');
});
