<!-- Falloff: how much of a move reaches the points nearby. -->
<script>
	import Stage3D from './Stage3D.svelte';
	import Slider from './Slider.svelte';
	import Choice from './Choice.svelte';
	import { grid, mapVerts } from './solid.js';
	import { falloff } from './shape.js';
	let kind = $state('Smooth'), radius = $state(1.6), lift = $state(1.2);
	const base = grid(5, 26);
	let mesh = $derived(mapVerts(base, ([x, y]) => [x, y, lift * falloff(kind, Math.hypot(x, y) / radius)]));
	let faces = $derived(mesh.faces.map((f) => { const p = f.map((i) => mesh.verts[i]), k = Math.min(1, Math.abs(p[0][2] / (lift || 1))); return { p, color: `hsl(${215 - 190 * k} 65% 58%)` }; }));
	let ring = $derived(Array.from({ length: 48 }, (_, i) => { const a = (i / 48) * 2 * Math.PI, b = ((i + 1) / 48) * 2 * Math.PI; return { a: /** @type {any} */ ([radius * Math.cos(a), radius * Math.sin(a), 0.02]), b: /** @type {any} */ ([radius * Math.cos(b), radius * Math.sin(b), 0.02]), color: '#ffffff', width: 1.5, top: true }; }));
</script>

<div class="viz-body">
	<Stage3D {faces} lines={ring} zoom={74} pitch={30} target={[0, 0, 0.3]} />
	<div class="viz-controls">
		<Choice options={['Smooth', 'Sphere', 'Root', 'Sharp', 'Linear', 'Constant']} bind:value={kind} />
		<Slider label="Radius" min={0.4} max={3} bind:value={radius} digits={2} />
		<Slider label="Pull up" min={-1.5} max={1.8} bind:value={lift} digits={2} />
	</div>
</div>
