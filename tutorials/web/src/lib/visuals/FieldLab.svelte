<!-- Fields: one formula, answered separately at every point of a grid. -->
<script>
	import Stage3D from './Stage3D.svelte';
	import Slider from './Slider.svelte';
	import Choice from './Choice.svelte';
	import { grid, mapVerts } from './solid.js';
	import { layered } from './shape.js';
	let kind = $state('Wave'), a = $state(0.5), b = $state(3), points = $state(false);
	const FIELD = /** @type {Record<string, { f: (x: number, y: number, a: number, b: number) => number, say: string }>} */ ({
		Constant: { f: (_x, _y, a) => a, say: 'Offset Z = amount. No field: every point gets the same number.' },
		Slope: { f: (x, _y, a) => x * a, say: 'Offset Z = Position X × amount. Each point asks for its own X.' },
		Wave: { f: (x, _y, a, b) => Math.sin(x * b) * a, say: 'Offset Z = sin(Position X × detail) × amount.' },
		Ripple: { f: (x, y, a, b) => Math.sin(Math.hypot(x, y) * b) * a, say: 'Offset Z = sin(distance from the middle × detail) × amount.' },
		Noise: { f: (x, y, a, b) => (layered(x * b * 0.3 + 9, y * b * 0.3 + 4, 2, 0.5) - 0.5) * a * 4, say: 'Offset Z = Noise Texture × amount. The noise is asked at each point’s position.' },
		Edge: { f: (x, y, a) => (Math.max(Math.abs(x), Math.abs(y)) > 2.3 ? a : 0), say: 'Offset Z = amount only where a test is true. A selection is a field too: yes or no for each point.' }
	});
	let mesh = $derived(mapVerts(grid(5, 24), ([x, y]) => [x, y, FIELD[kind].f(x, y, a, b)]));
	let faces = $derived(mesh.faces.map((f) => { const p = f.map((i) => mesh.verts[i]); return { p, color: `hsl(${200 + Math.max(-1, Math.min(1, p[0][2])) * 130} 60% 58%)`, alpha: points ? 0.35 : 1 }; }));
	let dots = $derived(points ? mesh.verts.map((p) => ({ p, size: 2.4, color: `hsl(${200 + Math.max(-1, Math.min(1, p[2])) * 130} 80% 60%)` })) : []);
</script>

<div class="viz-body">
	<Stage3D {faces} {dots} zoom={74} pitch={30} yaw={24} />
	<div class="viz-controls">
		<Choice options={Object.keys(FIELD)} bind:value={kind} />
		<Slider label="Amount" min={-1} max={1} bind:value={a} digits={2} /><Slider label="Detail" min={0.5} max={8} bind:value={b} digits={2} />
		<label><span><input type="checkbox" bind:checked={points} /> Show points</span></label>
	</div>
	<p class="small" style="margin: 0">{FIELD[kind].say}</p>
</div>
