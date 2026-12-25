<!-- Bump fakes detail with light; displacement really moves the surface. Look at the outline. -->
<script>
	import Slider from './Slider.svelte';
	import Choice from './Choice.svelte';
	import { perlin } from './shape.js';
	let way = $state('Bump'), height = $state(0.6), sun = $state(35), detail = $state(60);
	const X0 = 40, W = 520, GY = 190;
	const bumps = (/** @type {number} */ x) => (Math.sin(x * 22) * 0.55 + perlin(x * 9, 3.3) * 0.6) * height;
	let pts = $derived.by(() => {
		const n = way === 'Displacement' ? detail : 60, out = [];
		for (let i = 0; i <= n; i++) {
			const x = i / n, base = Math.sin(x * Math.PI) * 95, h = bumps(x) * 13;
			out.push({ x: X0 + x * W, y: GY - base - (way === 'Displacement' ? h : 0) });
		}
		return out;
	});
	let bands = $derived.by(() => {
		const a = (sun * Math.PI) / 180, L = [Math.cos(a), Math.sin(a)], out = [], n = 130;
		for (let i = 0; i < n; i++) {
			const x = (i + 0.5) / n, slope = Math.cos(x * Math.PI) * Math.PI * 95 / W;
			const q = way === 'Flat' ? 0 : ((bumps(x + 0.002) - bumps(x - 0.002)) / 0.004) * (13 / W);
			const t = slope + q, len = Math.hypot(1, t), light = Math.max(0.06, (-t * L[0] + L[1]) / len);
			out.push({ x: X0 + (i / n) * W, y: 0, v: light });
		}
		return out;
	});
	const path = (/** @type {{ x: number, y: number }[]} */ p) => 'M' + p.map((q) => `${q.x.toFixed(1)},${q.y.toFixed(1)}`).join('L');
</script>

<div class="viz-body">
	<svg class="viz-svg" viewBox="0 0 600 262" role="img" aria-label="A surface from the side, and how it's shaded">
		<circle cx={300 + Math.cos((sun * Math.PI) / 180) * 285} cy={118 - Math.sin((sun * Math.PI) / 180) * 100} r="13" fill="#ffc94a" />
		<path d="{path(pts)}L{X0 + W},{GY + 14}L{X0},{GY + 14}z" fill="var(--panel-2)" stroke="none" />
		<path d={path(pts)} fill="none" stroke="var(--c2)" stroke-width="3" stroke-linejoin="round" />
		<text class="svg-muted" x={X0} y="20">The surface, from the side</text>
		{#each bands as b, i (i)}<rect x={b.x} y="222" width={W / 130 + 0.6} height="32" fill="rgb({b.v * 225} {b.v * 190} {b.v * 160})" />{/each}
		<text class="svg-muted" x={X0} y="216">What you see from above</text>
	</svg>
	<div class="viz-controls">
		<Choice options={['Flat', 'Bump', 'Displacement']} bind:value={way} />
		<Slider label="Height" min={0} max={1} bind:value={height} digits={2} />
		<Slider label="Light angle" min={8} max={172} step={1} bind:value={sun} unit="°" />
		{#if way === 'Displacement'}<Slider label="Mesh detail" min={6} max={140} step={1} bind:value={detail} />{/if}
	</div>
</div>
