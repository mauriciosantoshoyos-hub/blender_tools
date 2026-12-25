// A small pure 3D toolkit for the visuals: vectors, meshes as {verts, faces},
// the operations Blender's modifiers do, and projection to the page.
// Blender's axes are used throughout: X right, Y away, Z up.

/** @typedef {[number, number, number]} V3 */
/** @typedef {{ verts: V3[], faces: number[][] }} Mesh */

export const add = (/** @type {V3} */ a, /** @type {V3} */ b) => /** @type {V3} */ ([a[0] + b[0], a[1] + b[1], a[2] + b[2]]);
export const sub = (/** @type {V3} */ a, /** @type {V3} */ b) => /** @type {V3} */ ([a[0] - b[0], a[1] - b[1], a[2] - b[2]]);
export const mul = (/** @type {V3} */ a, /** @type {number} */ k) => /** @type {V3} */ ([a[0] * k, a[1] * k, a[2] * k]);
export const dot = (/** @type {V3} */ a, /** @type {V3} */ b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
export const cross = (/** @type {V3} */ a, /** @type {V3} */ b) => /** @type {V3} */ ([a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]);
export const len = (/** @type {V3} */ a) => Math.hypot(...a);
export const unit = (/** @type {V3} */ a) => mul(a, 1 / (len(a) || 1));
export const lerp3 = (/** @type {V3} */ a, /** @type {V3} */ b, /** @type {number} */ t) => add(a, mul(sub(b, a), t));
export const mean = (/** @type {V3[]} */ ps) => mul(ps.reduce(add, /** @type {V3} */ ([0, 0, 0])), 1 / ps.length);

/**
 * Turn a point about one of the axes.
 * @param {V3} p
 * @param {'x'|'y'|'z'} axis
 * @param {number} deg degrees, anticlockwise looking down the axis
 * @returns {V3}
 */
export function turn(p, axis, deg) {
	const a = (deg * Math.PI) / 180, c = Math.cos(a), s = Math.sin(a), [x, y, z] = p;
	if (axis === 'x') return [x, y * c - z * s, y * s + z * c];
	if (axis === 'y') return [x * c + z * s, y, -x * s + z * c];
	return [x * c - y * s, x * s + y * c, z];
}

/** Turn by X, then Y, then Z, as Blender's XYZ Euler does. @param {V3} p @param {V3} r @returns {V3} */
export const euler = (p, r) => turn(turn(turn(p, 'x', r[0]), 'y', r[1]), 'z', r[2]);

/** @param {Mesh} m @param {(p: V3, i: number) => V3} f @returns {Mesh} */
export const mapVerts = (m, f) => ({ verts: m.verts.map(f), faces: m.faces });

/** Put meshes together as one. @param {Mesh[]} ms @returns {Mesh} */
export function join(ms) {
	/** @type {Mesh} */
	const out = { verts: [], faces: [] };
	for (const m of ms) {
		const k = out.verts.length;
		out.verts.push(...m.verts);
		out.faces.push(...m.faces.map((f) => f.map((i) => i + k)));
	}
	return out;
}

/** A box centred on the origin. @param {number} x @param {number} [y] @param {number} [z] @returns {Mesh} */
export function box(x, y = x, z = x) {
	const h = [x / 2, y / 2, z / 2];
	/** @type {V3[]} */
	const verts = [];
	for (const sz of [-1, 1]) for (const [sx, sy] of [[-1, -1], [1, -1], [1, 1], [-1, 1]]) verts.push([sx * h[0], sy * h[1], sz * h[2]]);
	return { verts, faces: [[3, 2, 1, 0], [4, 5, 6, 7], [0, 1, 5, 4], [1, 2, 6, 5], [2, 3, 7, 6], [3, 0, 4, 7]] };
}

/** A box cut into slices along X, so it can bend. @param {V3} size @param {number} cuts @returns {Mesh} */
export function bar(size, cuts) {
	/** @type {V3[]} */
	const verts = [];
	const faces = [];
	for (let i = 0; i <= cuts; i++) {
		const x = (i / cuts - 0.5) * size[0];
		for (const [sy, sz] of [[-1, -1], [1, -1], [1, 1], [-1, 1]]) verts.push([x, (sy * size[1]) / 2, (sz * size[2]) / 2]);
		if (i) for (let k = 0; k < 4; k++) faces.push([(i - 1) * 4 + k, (i - 1) * 4 + ((k + 1) % 4), i * 4 + ((k + 1) % 4), i * 4 + k].reverse());
	}
	const e = cuts * 4;
	faces.push([0, 1, 2, 3].reverse(), [e, e + 1, e + 2, e + 3]);
	return { verts, faces };
}

/** A flat grid facing up. @param {number} size @param {number} n faces along each side @returns {Mesh} */
export function grid(size, n) {
	/** @type {V3[]} */
	const verts = [];
	const faces = [];
	for (let j = 0; j <= n; j++) for (let i = 0; i <= n; i++) verts.push([(i / n - 0.5) * size, (j / n - 0.5) * size, 0]);
	for (let j = 0; j < n; j++) for (let i = 0; i < n; i++) faces.push([j * (n + 1) + i, j * (n + 1) + i + 1, (j + 1) * (n + 1) + i + 1, (j + 1) * (n + 1) + i]);
	return { verts, faces };
}

/** A tube of rings along Z, closed at both ends. @param {number} r @param {number} h @param {number} sides @param {number} rings @returns {Mesh} */
export function tube(r, h, sides, rings) {
	/** @type {V3[]} */
	const verts = [];
	const faces = [];
	for (let j = 0; j <= rings; j++) for (let i = 0; i < sides; i++) {
		const a = (i / sides) * 2 * Math.PI;
		verts.push([r * Math.cos(a), r * Math.sin(a), (j / rings) * h]);
	}
	for (let j = 0; j < rings; j++) for (let i = 0; i < sides; i++) {
		const k = (i + 1) % sides;
		faces.push([j * sides + i, j * sides + k, (j + 1) * sides + k, (j + 1) * sides + i]);
	}
	faces.push(Array.from({ length: sides }, (_, i) => sides - 1 - i), Array.from({ length: sides }, (_, i) => rings * sides + i));
	return { verts, faces };
}

/** A UV sphere. @param {number} r @param {number} seg @param {number} rings @returns {Mesh} */
export function sphere(r, seg, rings) {
	/** @type {V3[]} */
	const verts = [[0, 0, -r]];
	const faces = [];
	for (let j = 1; j < rings; j++) for (let i = 0; i < seg; i++) {
		const b = (j / rings) * Math.PI - Math.PI / 2, a = (i / seg) * 2 * Math.PI;
		verts.push([r * Math.cos(b) * Math.cos(a), r * Math.cos(b) * Math.sin(a), r * Math.sin(b)]);
	}
	verts.push([0, 0, r]);
	const at = (/** @type {number} */ j, /** @type {number} */ i) => 1 + (j - 1) * seg + (i % seg);
	for (let i = 0; i < seg; i++) {
		faces.push([0, at(1, i + 1), at(1, i)], [verts.length - 1, at(rings - 1, i), at(rings - 1, i + 1)]);
		for (let j = 1; j < rings - 1; j++) faces.push([at(j, i), at(j, i + 1), at(j + 1, i + 1), at(j + 1, i)]);
	}
	return { verts, faces };
}

/** @param {V3[]} p a face's corners @returns {V3} the way it faces */
export function normal(p) {
	/** @type {V3} */
	let n = [0, 0, 0];
	for (let i = 0; i < p.length; i++) n = add(n, cross(p[i], p[(i + 1) % p.length]));
	return unit(n);
}

const edgeKey = (/** @type {number} */ a, /** @type {number} */ b) => (a < b ? `${a},${b}` : `${b},${a}`);

/**
 * One round of Catmull-Clark subdivision, what the Subdivision Surface modifier does.
 * @param {Mesh} m
 * @param {number} [crease] 0 to 1: how much every edge resists being rounded
 * @returns {Mesh}
 */
export function subdivide(m, crease = 0) {
	const fp = m.faces.map((f) => mean(f.map((i) => m.verts[i])));
	/** @type {Map<string, { a: number, b: number, faces: number[], id: number }>} */
	const edges = new Map();
	m.faces.forEach((f, fi) => f.forEach((a, k) => {
		const b = f[(k + 1) % f.length], key = edgeKey(a, b);
		const e = edges.get(key) ?? { a, b, faces: [], id: 0 };
		e.faces.push(fi);
		edges.set(key, e);
	}));
	const nv = m.verts.length, nf = m.faces.length;
	/** @type {V3[]} */
	const ep = [];
	for (const e of edges.values()) {
		const mid = lerp3(m.verts[e.a], m.verts[e.b], 0.5);
		const soft = e.faces.length === 2 ? mean([m.verts[e.a], m.verts[e.b], fp[e.faces[0]], fp[e.faces[1]]]) : mid;
		e.id = nv + nf + ep.length;
		ep.push(lerp3(soft, mid, crease));
	}
	/** @type {{ faces: number[], mids: V3[], rim: V3[] }[]} */
	const near = m.verts.map(() => ({ faces: [], mids: [], rim: [] }));
	m.faces.forEach((f, fi) => f.forEach((i) => near[i].faces.push(fi)));
	for (const e of edges.values()) for (const i of [e.a, e.b]) {
		const mid = lerp3(m.verts[e.a], m.verts[e.b], 0.5);
		near[i].mids.push(mid);
		if (e.faces.length === 1) near[i].rim.push(mid);
	}
	const vp = m.verts.map((p, i) => {
		const n = near[i];
		if (n.rim.length === 2) return lerp3(mean([mean(n.rim), p]), p, crease);
		const k = n.faces.length;
		if (!k) return p;
		const soft = mul(add(add(mean(n.faces.map((f) => fp[f])), mul(mean(n.mids), 2)), mul(p, k - 3)), 1 / k);
		return lerp3(soft, p, crease);
	});
	const faces = m.faces.flatMap((f, fi) => f.map((v, k) => [
		v, edges.get(edgeKey(v, f[(k + 1) % f.length]))?.id ?? v, nv + fi, edges.get(edgeKey(f[(k + f.length - 1) % f.length], v))?.id ?? v
	]));
	return { verts: [...vp, ...fp, ...ep], faces };
}

/** Repeat side by side. @param {Mesh} m @param {number} count @param {V3} step @returns {Mesh} */
export const array = (m, count, step) => join(Array.from({ length: count }, (_, i) => mapVerts(m, (p) => add(p, mul(step, i)))));

/** Add the mirror image across X = 0. @param {Mesh} m @returns {Mesh} */
export const mirror = (m) => join([m, { verts: m.verts.map(([x, y, z]) => /** @type {V3} */ ([-x, y, z])), faces: m.faces.map((f) => [...f].reverse()) }]);

/** Twist about X. @param {Mesh} m @param {number} deg over the whole length @returns {Mesh} */
export function twist(m, deg) {
	const xs = m.verts.map((p) => p[0]), lo = Math.min(...xs), size = Math.max(...xs) - lo || 1;
	return mapVerts(m, (p) => turn(p, 'x', deg * ((p[0] - lo) / size - 0.5)));
}

/** Bend about Y. @param {Mesh} m @param {number} deg over the whole length @returns {Mesh} */
export function bend(m, deg) {
	const xs = m.verts.map((p) => p[0]), lo = Math.min(...xs), hi = Math.max(...xs), a = (deg * Math.PI) / 180;
	if (Math.abs(a) < 1e-3) return m;
	const mid = (lo + hi) / 2, r = (hi - lo) / a;
	return mapVerts(m, ([x, y, z]) => {
		const t = (x - mid) / r;
		return [mid + (r - z) * Math.sin(t), y, r - (r - z) * Math.cos(t)];
	});
}

/** @typedef {{ yaw: number, pitch: number, zoom: number, target?: V3, w: number, h: number, ortho?: boolean }} View */

/**
 * Project a point for a view that orbits its target.
 * @param {V3} p
 * @param {View} v
 * @returns {{ x: number, y: number, depth: number }} place on the page, and distance (bigger is further)
 */
export function project(p, v) {
	// Turned by the yaw, Y points away from the viewer; the pitch then tips Z up the page.
	const c = Math.cos((v.pitch * Math.PI) / 180), s = Math.sin((v.pitch * Math.PI) / 180);
	const r = turn(sub(p, v.target ?? [0, 0, 0]), 'z', -v.yaw);
	const depth = r[1] * c - r[2] * s, up = r[1] * s + r[2] * c;
	const k = v.ortho ? v.zoom : (v.zoom * 9) / (9 + depth);
	return { x: v.w / 2 + r[0] * k, y: v.h / 2 - up * k, depth };
}
