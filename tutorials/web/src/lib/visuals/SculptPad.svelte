<!-- A small sculpting pad: brushes push the surface, and can only be as fine as the mesh. -->
<script>
	import Stage3D from './Stage3D.svelte';
	import Slider from './Slider.svelte';
	import Choice from './Choice.svelte';
	import { grid, project } from './solid.js';
	import { falloff } from './shape.js';
	let n = $state(30), brush = $state('Draw'), radius = $state(0.6), strength = $state(0.5);
	let base = $derived(grid(4, n));
	let z = $state.raw(/** @type {number[]} */ ([]));
	// Start with a hill and a dent, so every brush has something to work on.
	$effect(() => { z = base.verts.map(([x, y]) => 0.55 * falloff('Smooth', Math.hypot(x + 0.7, y - 0.2) / 1.1) - 0.3 * falloff('Smooth', Math.hypot(x - 0.8, y + 0.4) / 0.8)); });
	let verts = $derived(base.verts.map((p, i) => /** @type {import('./solid.js').V3} */ ([p[0], p[1], z[i] ?? 0])));
	let faces = $derived(base.faces.map((f) => ({ p: f.map((i) => verts[i]), color: '#c98f6a', stroke: n > 40 ? 'none' : undefined })));
	/** @param {number} px @param {number} py @param {import('./solid.js').View} view @param {string} kind */
	const stroke = (px, py, view, kind) => {
		if (kind === 'up') return true;
		let best = 26, at = -1;
		verts.forEach((p, i) => { const q = project(p, view), d = Math.hypot(q.x - px, q.y - py); if (d < best) { best = d; at = i; } });
		if (at < 0) return kind === 'move';
		const c = verts[at], near = verts.map((p) => falloff('Smooth', Math.hypot(p[0] - c[0], p[1] - c[1]) / radius));
		const all = near.reduce((a, b) => a + b, 0) || 1, level = near.reduce((a, w, i) => a + w * z[i], 0) / all;
		z = z.map((h, i) => {
			const w = near[i] * strength;
			if (!w) return h;
			if (brush === 'Draw') return h + w * 0.16;
			if (brush === 'Dig') return h - w * 0.16;
			if (brush === 'Flatten') return h + (level - h) * w * 0.8;
			const r = i % (n + 1), around = [r ? z[i - 1] : h, r < n ? z[i + 1] : h, z[i - n - 1] ?? h, z[i + n + 1] ?? h];
			return h + (around.reduce((a, b) => a + b, 0) / 4 - h) * w;
		});
		return true;
	};
</script>

<div class="viz-body">
	<Stage3D {faces} onpoint={stroke} zoom={112} pitch={38} yaw={20} target={[0, 0, 0.1]} label="Sculpting pad" />
	<div class="viz-controls">
		<Choice options={['Draw', 'Dig', 'Smooth', 'Flatten']} bind:value={brush} />
		<Slider label="Radius" min={0.2} max={1.4} bind:value={radius} digits={2} />
		<Slider label="Strength" min={0.1} max={1} bind:value={strength} digits={2} />
		<Slider label="Mesh detail" min={8} max={56} step={2} bind:value={n} format={(v) => `${v * v} faces`} />
		<button class="viz-btn" onclick={() => (z = z.map(() => 0))}>Clear</button>
	</div>
</div>
