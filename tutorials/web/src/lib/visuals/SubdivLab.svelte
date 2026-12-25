<!-- Subdivision: a rough cage controls a smooth surface. -->
<script>
	import Stage3D from './Stage3D.svelte';
	import Slider from './Slider.svelte';
	import Choice from './Choice.svelte';
	import { subdivide } from './solid.js';
	let level = $state(1), crease = $state(0), loops = $state(0), cage = $state(true), shape = $state('Block');
	/** An L made of three joined blocks, so the inner corner is real geometry. */
	const corner = () => {
		const xs = [-1.4, 0, 1.4], zs = [0, 1, 2];
		/** @type {[number, number, number][]} */ const verts = [];
		for (const y of [-0.55, 0.55]) for (const z of zs) for (const x of xs) verts.push([x, y, z - 0.9]);
		const at = (/** @type {number} */ s, /** @type {number} */ i, /** @type {number} */ j) => s * 9 + j * 3 + i;
		const cells = [[0, 0], [1, 0], [0, 1]], faces = [];
		for (const [i, j] of cells) faces.push([at(0, i, j), at(0, i + 1, j), at(0, i + 1, j + 1), at(0, i, j + 1)], [at(1, i, j + 1), at(1, i + 1, j + 1), at(1, i + 1, j), at(1, i, j)]);
		const rim = [[0, 0], [1, 0], [2, 0], [2, 1], [1, 1], [1, 2], [0, 2], [0, 1]];
		rim.forEach(([i, j], k) => { const [a, b] = rim[(k + 1) % 8]; faces.push([at(0, a, b), at(0, i, j), at(1, i, j), at(1, a, b)]); });
		const used = [...new Set(faces.flat())], where = new Map(used.map((v, k) => [v, k]));
		return { verts: used.map((v) => verts[v]), faces: faces.map((f) => f.map((v) => /** @type {number} */ (where.get(v)))) };
	};
	/** A box with extra loops held close to its ends, which is how edges are kept tight by hand. */
	const block = (/** @type {number} */ t) => {
		const xs = t ? [-1.3, -1.3 + 0.5 * (1 - t) + 0.04, 1.3 - 0.5 * (1 - t) - 0.04, 1.3] : [-1.3, 1.3];
		/** @type {[number, number, number][]} */ const verts = [];
		for (const x of xs) for (const [y, z] of [[-0.8, -0.8], [0.8, -0.8], [0.8, 0.8], [-0.8, 0.8]]) verts.push([x, y, z]);
		const faces = [[3, 2, 1, 0], [0, 1, 2, 3].map((k) => k + (xs.length - 1) * 4)];
		for (let i = 0; i < xs.length - 1; i++) for (let k = 0; k < 4; k++) faces.push([i * 4 + k, i * 4 + ((k + 1) % 4), (i + 1) * 4 + ((k + 1) % 4), (i + 1) * 4 + k]);
		return { verts, faces };
	};
	let base = $derived(shape === 'Corner' ? corner() : block(loops));
	let mesh = $derived.by(() => { let m = /** @type {import('./solid.js').Mesh} */ (base); for (let i = 0; i < level; i++) m = subdivide(m, crease); return m; });
	let faces = $derived(mesh.faces.map((f) => ({ p: f.map((i) => mesh.verts[i]), color: '#8fa8cf' })));
	let lines = $derived(cage && level ? base.faces.flatMap((f) => f.map((a, k) => ({ a: base.verts[a], b: base.verts[f[(k + 1) % f.length]], color: '#ffb02e', width: 1.6 }))) : []);
</script>

<div class="viz-body">
	<Stage3D {faces} {lines} zoom={92} yaw={30} pitch={24} />
	<div class="viz-controls">
		<Choice options={['Block', 'Corner']} bind:value={shape} />
		<Slider label="Levels" min={0} max={4} step={1} bind:value={level} />
		<Slider label="Crease" min={0} max={1} bind:value={crease} digits={2} />
		{#if shape === 'Block'}<Slider label="Holding loops" min={0} max={1} bind:value={loops} digits={2} />{/if}
		<label><span><input type="checkbox" bind:checked={cage} /> Show the cage</span></label>
	</div>
	<div class="viz-readout"><span class="chip"><b>Faces you edit</b> {base.faces.length}</span><span class="chip"><b>Faces you get</b> {mesh.faces.length}</span></div>
</div>
