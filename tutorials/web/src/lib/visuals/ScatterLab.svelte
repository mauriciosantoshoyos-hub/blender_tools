<!-- Scatter: points on a surface, then a thing on every point, each with its own turn and size. -->
<script>
	import Stage3D from './Stage3D.svelte';
	import Slider from './Slider.svelte';
	import Choice from './Choice.svelte';
	import { grid, mapVerts, add, mul, turn } from './solid.js';
	import { dice } from './frame.js';
	let step = $state(2), density = $state(60), vary = $state(0.5), seed = $state(1), way = $state('Random'), mask = $state(false);
	const hill = (/** @type {number} */ x, /** @type {number} */ y) => 0.45 * Math.sin(x * 1.1) * Math.cos(y * 0.9) + 0.15 * Math.sin(x * 2 + y);
	const ground = mapVerts(grid(5, 14), ([x, y]) => [x, y, hill(x, y)]);
	let points = $derived.by(() => {
		const r = dice(seed);
		/** @type {{ p: import('./solid.js').V3, s: number, a: number }[]} */ const out = [];
		for (let i = 0; i < density * 6 && out.length < density; i++) {
			const x = (r() - 0.5) * 4.8, y = (r() - 0.5) * 4.8, s = 1 + (r() - 0.5) * 1.5 * vary, a = r() * 360 * vary;
			if (mask && hill(x, y) < 0.05) continue;
			if (way === 'Evenly spaced' && out.some((q) => Math.hypot(q.p[0] - x, q.p[1] - y) < 3.4 / Math.sqrt(density))) continue;
			out.push({ p: [x, y, hill(x, y)], s, a });
		}
		return out;
	});
	const cone = (/** @type {number} */ base, /** @type {number} */ r, /** @type {number} */ h, /** @type {string} */ color) => Array.from({ length: 5 }, (_, i) => { const a = (i / 5) * 2 * Math.PI, b = ((i + 1) / 5) * 2 * Math.PI; return { p: /** @type {import('./solid.js').V3[]} */ ([[r * Math.cos(a), r * Math.sin(a), base], [r * Math.cos(b), r * Math.sin(b), base], [0, 0, base + h]]), color }; });
	const tree = [...cone(0, 0.045, 0.3, '#8a6238'), ...cone(0.14, 0.19, 0.36, '#2f8a55'), ...cone(0.32, 0.14, 0.32, '#3aa568')];
	let faces = $derived([
		...ground.faces.map((f) => ({ p: f.map((i) => ground.verts[i]), color: mask && step > 0 ? (hill(ground.verts[f[0]][0], ground.verts[f[0]][1]) > 0.05 ? '#cfe3a0' : '#9aa58c') : '#b9c98a' })),
		...(step === 2 ? points.flatMap((q) => tree.map((t) => ({ color: t.color, p: t.p.map((v) => add(mul(turn(v, 'z', q.a), q.s), q.p)) }))) : [])
	]);
	let dots = $derived(step === 1 ? points.map((q) => ({ p: add(q.p, [0, 0, 0.03]), size: 3.5, color: '#ffb02e', top: true })) : []);
</script>

<div class="viz-body">
	<div class="viz-controls"><Choice options={[['0', '1 Surface'], ['1', '2 Points on it'], ['2', '3 Tree on each point']]} bind:value={() => String(step), (v) => (step = Number(v))} /></div>
	<Stage3D {faces} {dots} zoom={82} pitch={30} yaw={22} target={[0, 0, 0.1]} />
	<div class="viz-controls">
		<Choice options={['Random', 'Evenly spaced']} bind:value={way} />
		<Slider label="How many" min={5} max={140} step={1} bind:value={density} /><Slider label="Variation" min={0} max={1} bind:value={vary} digits={2} /><Slider label="Seed" min={1} max={20} step={1} bind:value={seed} />
		<label><span><input type="checkbox" bind:checked={mask} /> Only on high ground</span></label>
	</div>
</div>
