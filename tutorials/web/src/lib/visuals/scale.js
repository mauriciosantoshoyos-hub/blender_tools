// Small pure helpers every visual shares: mapping data to SVG coordinates
// and choosing axis ticks.

/**
 * Return a function mapping [d0, d1] linearly onto [r0, r1].
 * @param {[number, number]} domain the data range
 * @param {[number, number]} range the pixel range (may be reversed, as for y)
 * @returns {(v: number) => number}
 */
export function linear([d0, d1], [r0, r1]) {
	const k = d1 === d0 ? 0 : (r1 - r0) / (d1 - d0);
	return (v) => r0 + (v - d0) * k;
}

/**
 * Return about COUNT round tick values covering [min, max].
 * @param {number} min the lowest value shown
 * @param {number} max the highest value shown
 * @param {number} [count] the rough number of ticks wanted
 * @returns {number[]}
 */
export function ticks(min, max, count = 6) {
	if (!(max > min)) return [min];
	const raw = (max - min) / count;
	const mag = 10 ** Math.floor(Math.log10(raw));
	const step = [1, 2, 5, 10].map((m) => m * mag).find((s) => s >= raw) ?? 10 * mag;
	const first = Math.ceil(min / step) * step;
	const out = [];
	for (let v = first; v <= max + step * 1e-9; v += step) out.push(Math.abs(v) < step * 1e-9 ? 0 : Number(v.toPrecision(12)));
	return out;
}

/**
 * Clamp V into [lo, hi].
 * @param {number} v
 * @param {number} lo
 * @param {number} hi
 * @returns {number}
 */
export function clamp(v, lo, hi) {
	return Math.min(hi, Math.max(lo, v));
}

/**
 * Return a CSS color for series number I (0 to 5), from the theme.
 * @param {number} i the series index; wraps after 6
 * @returns {string}
 */
export function seriesColor(i) {
	return `var(--c${(i % 6) + 1})`;
}
