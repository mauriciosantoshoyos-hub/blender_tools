import { test } from 'node:test';
import assert from 'node:assert/strict';
import { findParts } from './parts.js';

const groups = [
	{ id: 'a', title: 'A', note: '', items: /** @type {[string, string, string][]} */ ([['Mirror', 'Copies the other half', 'x'], ['Bevel', 'Rounds edges', 'y'], ['Weld', 'Closes a mirror seam', 'z']]) },
	{ id: 'b', title: 'B', note: '', items: /** @type {[string, string, string][]} */ ([['Wind', 'Pushes', 'w']]) }
];

test('an empty search shows everything', () => assert.deepEqual(findParts(groups, '  '), groups));
test('names come before texts, and empty groups go', () => assert.deepEqual(findParts(groups, 'MIRROR').map((g) => [g.id, g.items.map((i) => i[0])]), [['a', ['Mirror', 'Weld']]]));
test('every word must match', () => {
	assert.equal(findParts(groups, 'rounds bevel').length, 1);
	assert.equal(findParts(groups, 'rounds wind').length, 0);
});
