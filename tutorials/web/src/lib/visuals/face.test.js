import { test } from 'node:test';
import assert from 'node:assert/strict';
import { FEELINGS, MOUTHS, REST, WORDS, mix, mouthAt, mouthPaths } from './face.js';

test('mixing adds up and leaves rest alone', () => {
	assert.deepEqual(mix([]), { ...REST });
	assert.equal(mix([[MOUTHS.Ah, 1], [FEELINGS.Happy, 0.5]]).lift, 0.24);
});

test('every mouth can be drawn', () => {
	for (const shape of [...Object.values(MOUTHS), ...Object.values(FEELINGS)]) {
		for (const path of Object.values(mouthPaths(mix([[shape, 1]]), 100, 100, 40))) assert.ok(!/NaN|Infinity/.test(path));
	}
});

test('words use shapes that exist, and an M closes the mouth', () => {
	for (const word of Object.values(WORDS)) for (const [name] of word) assert.ok(name in MOUTHS, name);
	const { face, now } = mouthAt(/** @type {any} */ (WORDS.family), 1 + 1.6 + 0.3);
	assert.equal(now, 2);
	assert.equal(face.drop, 0);
});
