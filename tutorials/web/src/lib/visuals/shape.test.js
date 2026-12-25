import { test } from 'node:test';
import assert from 'node:assert/strict';
import { falloff, ease, blend, layered, voronoi, hsv, toSrgb, toLinear } from './shape.js';
import { box, subdivide, mirror, array, turn, normal, dot, mean } from './solid.js';

const near = (/** @type {number} */ a, /** @type {number} */ b, e = 1e-9) => assert.ok(Math.abs(a - b) < e, `${a} is not ${b}`);

test('every falloff is full in the middle and gone at the rim', () => {
	for (const k of ['Smooth', 'Sphere', 'Root', 'Sharp', 'Linear', 'Constant']) { near(falloff(k, 0), 1); assert.equal(falloff(k, 1), 0); }
});
test('every easing starts at 0 and ends at 1, whichever side is gentle', () => {
	for (const k of ['Constant', 'Linear', 'Sinusoidal', 'Quadratic', 'Cubic', 'Quintic', 'Exponential', 'Circular', 'Back', 'Elastic', 'Bounce'])
		for (const side of ['in', 'out', 'in-out']) { near(ease(k, side, 0), 0, 2e-3); near(ease(k, side, 1), 1, 2e-3); }
});
test('blend modes leave the picture alone at their neutral value', () => {
	near(blend('Multiply', 0.4, 1), 0.4); near(blend('Screen', 0.4, 0), 0.4); near(blend('Add', 0.4, 0), 0.4); near(blend('Difference', 0.4, 0.4), 0);
});
test('noise stays in range and repeats itself exactly', () => {
	for (let i = 0; i < 200; i++) { const v = layered(i * 0.37, i * 0.71, 4, 0.5); assert.ok(v > -0.3 && v < 1.3); assert.equal(v, layered(i * 0.37, i * 0.71, 4, 0.5)); assert.ok(voronoi(i * 0.3, i * 0.2).d < 1.5); }
});
test('screen and light numbers convert both ways', () => {
	for (const v of [0, 0.02, 0.2, 0.5, 1]) near(toLinear(toSrgb(v)), v, 1e-6);
	assert.deepEqual(hsv(0, 1, 1), [1, 0, 0]);
});
test('subdividing turns each quad into four and pulls corners in', () => {
	const cube = box(2), once = subdivide(cube), sharp = subdivide(cube, 1);
	assert.equal(once.faces.length, 24); assert.equal(once.verts.length, 26);
	assert.ok(Math.max(...once.verts.map((p) => Math.hypot(...p))) < Math.hypot(1, 1, 1));
	near(Math.max(...sharp.verts.map((p) => Math.hypot(...p))), Math.hypot(1, 1, 1), 1e-6);
});
test('all faces of a box, its mirror image and its copies point outward', () => {
	for (const m of [box(1, 2, 3), subdivide(box(1)), mirror(box(1))]) for (const f of m.faces) { const ps = f.map((i) => m.verts[i]); assert.ok(dot(normal(ps), mean(ps)) > 0); }
	assert.equal(array(box(1), 3, [2, 0, 0]).verts.length, 24);
});
test('a quarter turn around Z takes X to Y', () => { const p = turn([1, 0, 0], 'z', 90); near(p[0], 0); near(p[1], 1); });
