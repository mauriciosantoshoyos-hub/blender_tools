// A face as numbers, drawn as SVG paths. The same numbers as in Blender Tools' libraries.

/** @typedef {{ drop: number, up: number, down: number, wide: number, lift: number, push: number, tuck: number, tongue: number, inner: number, outer: number, knit: number, lids: number, squint: number }} Face */

/** @type {Readonly<Face>} */
export const REST = Object.freeze({ drop: 0, up: 0, down: 0, wide: 0, lift: 0, push: 0, tuck: 0, tongue: 0, inner: 0, outer: 0, knit: 0, lids: 0, squint: 0 });

/** Mouth shapes, each with words that need it. */
export const MOUTHS = Object.freeze({
	Ah: { words: 'father, cat', drop: 1.45, up: 0.16, down: 0.05 },
	Ee: { words: 'see, sit', drop: 0.32, up: 0.17, down: 0.16, wide: 0.27, lift: 0.1 },
	Oh: { words: 'go, saw', drop: 0.95, up: 0.12, wide: -0.36, push: 0.2 },
	Oo: { words: 'you, we', drop: 0.3, up: 0.06, down: 0.05, wide: -0.55, push: 0.42 },
	M: { words: 'mum, baby, pop', up: -0.05, down: -0.06, wide: -0.04 },
	F: { words: 'five, very', drop: 0.12, up: 0.24, down: -0.16, tuck: 0.16 },
	L: { words: 'love, this', drop: 0.72, up: 0.14, tongue: 0.55 },
	S: { words: 'sun, dog, key', drop: 0.14, up: 0.18, down: 0.19, wide: 0.12 }
});

/** Expressions, each a mix of brows, lids and mouth. */
export const FEELINGS = Object.freeze({
	Rest: {},
	Happy: { wide: 0.3, lift: 0.48, up: 0.05, outer: 0.12, inner: 0.12, squint: 0.32 },
	Sad: { wide: -0.05, lift: -0.42, down: -0.08, push: 0.12, inner: 0.58, outer: -0.22, knit: 0.18, lids: 0.28 },
	Angry: { wide: 0.08, lift: -0.3, up: 0.14, down: 0.1, inner: -0.52, outer: 0.18, knit: 0.34, lids: 0.22, squint: 0.34 },
	Surprised: { drop: 1.05, wide: -0.24, inner: 0.78, outer: 0.72, lids: -0.42 },
	Afraid: { drop: 0.28, down: 0.22, wide: 0.26, lift: -0.18, inner: 0.7, outer: 0.18, knit: 0.26, lids: -0.38 },
	Sleepy: { drop: 0.1, lift: -0.1, inner: 0.12, outer: -0.1, lids: 0.58, squint: 0.05 }
});

/** Return faces added up, each times its amount. @param {[Partial<Face>, number][]} parts @returns {Face} */
export function mix(parts) {
	return /** @type {Face} */ (Object.fromEntries(Object.keys(REST).map((k) => [k, parts.reduce((sum, [face, amount]) => sum + (/** @type {any} */ (face)[k] ?? 0) * amount, 0)])));
}

const COLUMNS = 24;

/** Return an area between two edges as an SVG path. @param {(a: number) => [number, number]} top @param {(a: number) => [number, number]} low */
function band(top, low) {
	const steps = Array.from({ length: COLUMNS + 1 }, (_, i) => -1 + (2 * i) / COLUMNS);
	const points = [...steps.map(top), ...steps.reverse().map(low)];
	return 'M' + points.map(([x, y]) => `${x.toFixed(1)},${y.toFixed(1)}`).join('L') + 'z';
}

/**
 * Return the paths of a mouth, from back to front.
 * @param {Face} f What the mouth does.
 * @param {number} cx Its middle. @param {number} cy @param {number} half Half its width at rest.
 */
export function mouthPaths(f, cx, cy, half) {
	const wide = 1 + f.wide;
	const corner = (/** @type {number} */ a) => Math.abs(a) ** 2.2, round = (/** @type {number} */ a) => Math.sqrt(Math.max(0, 1 - a * a));
	const side = f.lift - f.drop * 0.4;
	const top = (/** @type {number} */ a) => corner(a) * side + (1 - corner(a)) * f.up;
	const low = (/** @type {number} */ a) => corner(a) * side - (1 - corner(a)) * (f.down + f.drop);
	const full = (/** @type {number} */ a) => 0.05 + 0.22 * round(a);
	const upper = (/** @type {number} */ a) => top(a) + full(a) * (1 + 0.5 * f.push) - 0.09 * Math.exp(-((a / 0.16) ** 2));
	const lower = (/** @type {number} */ a) => low(a) - full(a) * (1.25 + 0.5 * Math.max(0, f.push - f.tuck) - 1.1 * f.tuck);
	const at = (/** @type {(a: number) => number} */ edge) => (/** @type {number} */ a) => /** @type {[number, number]} */ ([cx + a * wide * half, cy - edge(a) * half]);
	return {
		lips: band(at(upper), at(lower)),
		inside: band(at(top), at(low)),
		tongue: band(at((a) => Math.min(top(a), low(a) + 0.16 * round(a) + f.tongue * (1 - corner(a)))), at(low)),
		teeth: band(at(top), at((a) => Math.max(top(a) - 0.24 * round(a), Math.min(low(a), top(a)))))
	};
}

/** Words as mouth shapes with how long each lasts, in tenths of a second. */
export const WORDS = Object.freeze({
	boat: [['M', 1], ['Oh', 2.2], ['S', 1]],
	family: [['F', 1], ['Ah', 1.6], ['M', 1], ['L', 1], ['Ee', 1.6]],
	'see you': [['S', 1.2], ['Ee', 1.8], ['Oo', 2.2]],
	'my love': [['M', 1.1], ['Ah', 1.2], ['Ee', 0.9], ['L', 1.1], ['Ah', 1.3], ['F', 1.2]]
});

/**
 * Return the mouth at a moment of a word. It moves between shapes, but arrives on closed ones in time.
 * @param {readonly (readonly [string, number])[]} word @param {number} t From 0 to the word's length.
 * @returns {{ face: Face, now: number }}
 */
export function mouthAt(word, t) {
	let start = 0;
	for (let i = 0; i < word.length; i++) {
		const [name, long] = word[i], end = start + long;
		if (t < end || i === word.length - 1) {
			const ease = 0.35, next = word[i + 1], own = /** @type {any} */ (MOUTHS)[name];
			const inShare = i === 0 ? Math.min(1, (t - start) / ease) : 1;
			const outShare = next && t > end - ease ? (t - end + ease) / ease : !next && t > end - ease ? Math.min(1, (t - end + ease) / ease) : 0;
			return { face: mix([[own, inShare * (1 - outShare)], ...(next ? [/** @type {[any, number]} */ ([/** @type {any} */ (MOUTHS)[next[0]], outShare])] : [])]), now: i };
		}
		start = end;
	}
	return { face: { ...REST }, now: -1 };
}
