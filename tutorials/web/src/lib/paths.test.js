import { test } from 'node:test';
import assert from 'node:assert/strict';
import { existsSync, readFileSync, readdirSync } from 'node:fs';
import { COVERS, GROUPS, PATHS, pathSteps, stepAfter } from './paths.js';

const content = new URL('../../../content/', import.meta.url);
const list = readdirSync(new URL('subjects/', content)).filter((f) => f.endsWith('.json')).map((f) => JSON.parse(readFileSync(new URL('subjects/' + f, content), 'utf8')));

test('every path leads through lessons that exist', () => {
	for (const p of PATHS) assert.deepEqual(pathSteps(p, list).map((s) => s.key), [...p.lessons], p.id);
});
test('every course has a group and a picture', () => {
	assert.deepEqual(GROUPS.flatMap((g) => g.ids).toSorted(), list.map((s) => s.id).toSorted());
	for (const name of [...list.map((s) => COVERS[s.id]), ...PATHS.map((p) => p.picture)]) assert.ok(existsSync(new URL(`figures/${name}.webp`, content)), name);
});
test('stepAfter walks the path and stops at its end', () => {
	const steps = pathSteps(PATHS[0], list);
	assert.equal(stepAfter(steps, steps[0].key), steps[1]);
	assert.equal(stepAfter(steps, steps[steps.length - 1].key), null);
	assert.equal(stepAfter(steps, 'no/such/lesson'), null);
});
