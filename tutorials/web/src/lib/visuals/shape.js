// Pure maths shared by the 2D visuals: falloffs, noise, easing, blending, color.
import { dice } from './frame.js';

/** How much of an effect is left at distance D of the radius. @param {string} kind @param {number} d 0 at the middle, 1 at the rim @returns {number} */
export function falloff(kind, d) {
	if (d >= 1) return 0;
	const k = 1 - d;
	if (kind === 'Sphere') return Math.sqrt(1 - d * d);
	if (kind === 'Root') return Math.sqrt(k);
	if (kind === 'Sharp') return k * k;
	if (kind === 'Linear') return k;
	if (kind === 'Constant') return 1;
	return 3 * k * k - 2 * k * k * k;
}

const TABLE = (() => { const r = dice(7), p = Array.from({ length: 256 }, (_, i) => i); for (let i = 255; i; i--) { const j = Math.floor(r() * (i + 1)); [p[i], p[j]] = [p[j], p[i]]; } return [...p, ...p]; })();
const spin = (/** @type {number} */ h, /** @type {number} */ x, /** @type {number} */ y) => { const a = (h / 256) * 2 * Math.PI; return Math.cos(a) * x + Math.sin(a) * y; };
const soft = (/** @type {number} */ t) => t * t * t * (t * (t * 6 - 15) + 10);
const wrap = (/** @type {number} */ v) => ((Math.floor(v) % 256) + 256) % 256;

/** Smooth random hills, about -1 to 1. @param {number} x @param {number} y @returns {number} */
export function perlin(x, y) {
	const X = wrap(x), Y = wrap(y), fx = x - Math.floor(x), fy = y - Math.floor(y), u = soft(fx), v = soft(fy);
	const a = TABLE[X] + Y, b = TABLE[X + 1] + Y;
	const lo = spin(TABLE[a], fx, fy) * (1 - u) + spin(TABLE[b], fx - 1, fy) * u;
	const hi = spin(TABLE[a + 1], fx, fy - 1) * (1 - u) + spin(TABLE[b + 1], fx - 1, fy - 1) * u;
	return (lo * (1 - v) + hi * v) * 1.5;
}

/**
 * Layers of noise, each finer and weaker, as the Noise Texture makes them.
 * @param {number} x @param {number} y
 * @param {number} detail how many finer layers are added
 * @param {number} rough how strong each finer layer is, next to the one before
 * @returns {number} 0 to 1, with 0.5 in the middle
 */
export function layered(x, y, detail, rough) {
	let sum = 0, amp = 1, total = 0;
	for (let i = 0; i <= detail; i++) { const w = Math.min(1, detail - i + 1); sum += perlin(x * 2 ** i, y * 2 ** i) * amp * w; total += amp * w; amp *= rough; }
	return 0.5 + (0.5 * sum) / (total || 1);
}

/** Distance to the nearest of a set of scattered points, and which one. @param {number} x @param {number} y @param {number} [loose] @returns {{ d: number, id: number }} */
export function voronoi(x, y, loose = 1) {
	let d = 9, id = 0;
	for (let j = -1; j <= 1; j++) for (let i = -1; i <= 1; i++) {
		const cx = Math.floor(x) + i, cy = Math.floor(y) + j, h = TABLE[TABLE[wrap(cx)] + wrap(cy)], k = TABLE[h];
		const q = Math.hypot(cx + 0.5 + (h / 255 - 0.5) * loose - x, cy + 0.5 + (k / 255 - 0.5) * loose - y);
		if (q < d) { d = q; id = h; }
	}
	return { d, id };
}

/** @param {number} h 0 to 1 @param {number} s @param {number} v @returns {number[]} */
export function hsv(h, s, v) {
	const f = (/** @type {number} */ n) => { const k = (n + h * 6) % 6; return v - v * s * Math.max(0, Math.min(k, 4 - k, 1)); };
	return [f(5), f(3), f(1)];
}

/** Light to screen numbers. @param {number} v @returns {number} */
export const toSrgb = (v) => (v <= 0.0031308 ? 12.92 * Math.max(0, v) : 1.055 * Math.min(1, v) ** (1 / 2.4) - 0.055);
/** Screen to light numbers. @param {number} v @returns {number} */
export const toLinear = (v) => (v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4);

/** Blend B over A, one channel. @param {string} mode @param {number} a @param {number} b @returns {number} */
export function blend(mode, a, b) {
	switch (mode) {
		case 'Multiply': return a * b;
		case 'Screen': return 1 - (1 - a) * (1 - b);
		case 'Overlay': return a < 0.5 ? 2 * a * b : 1 - 2 * (1 - a) * (1 - b);
		case 'Add': return a + b;
		case 'Subtract': return a - b;
		case 'Difference': return Math.abs(a - b);
		case 'Darken': return Math.min(a, b);
		case 'Lighten': return Math.max(a, b);
		case 'Divide': return b ? a / b : 1;
		default: return b;
	}
}

/** Progress of an eased move. @param {string} kind @param {string} side where it's gentle: 'in', 'out' or 'in-out' @param {number} t 0 to 1 @returns {number} */
export function ease(kind, side, t) {
	if (kind === 'Constant') return t < 1 ? 0 : 1;
	if (kind === 'Linear') return t;
	if (side === 'out') return 1 - ease(kind, 'in', 1 - t);
	if (side === 'in-out') return t < 0.5 ? ease(kind, 'in', 2 * t) / 2 : 1 - ease(kind, 'in', 2 - 2 * t) / 2;
	const p = { Quadratic: 2, Cubic: 3, Quartic: 4, Quintic: 5 }[kind];
	if (p) return t ** p;
	if (kind === 'Sinusoidal') return 1 - Math.cos((t * Math.PI) / 2);
	if (kind === 'Exponential') return t ? 2 ** (10 * (t - 1)) : 0;
	if (kind === 'Circular') return 1 - Math.sqrt(1 - t * t);
	if (kind === 'Back') return t * t * (2.70158 * t - 1.70158);
	if (kind === 'Elastic') return t && t < 1 ? -(2 ** (10 * (t - 1))) * Math.sin(((t - 1.075) * 2 * Math.PI) / 0.3) : t;
	if (kind === 'Bounce') {
		let u = 1 - t;
		if (u < 1 / 2.75) return 1 - 7.5625 * u * u;
		if (u < 2 / 2.75) return 1 - (7.5625 * (u -= 1.5 / 2.75) * u + 0.75);
		if (u < 2.5 / 2.75) return 1 - (7.5625 * (u -= 2.25 / 2.75) * u + 0.9375);
		return 1 - (7.5625 * (u -= 2.625 / 2.75) * u + 0.984375);
	}
	return t * t * (3 - 2 * t);
}
