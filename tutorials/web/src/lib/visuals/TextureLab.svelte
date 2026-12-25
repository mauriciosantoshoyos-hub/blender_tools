<!-- Procedural textures: numbers in, pattern out, then a ramp turns it into color. -->
<script>
	import Slider from './Slider.svelte';
	import Choice from './Choice.svelte';
	import { paint } from './frame.js';
	import { layered, voronoi, perlin } from './shape.js';
	/** @type {{ kind?: string, ramp?: boolean }} */
	let { kind = 'Noise', ramp = false } = $props();
	let type = $derived(kind);
	let picked = $state('');
	let current = $derived(picked || type);
	let scale = $state(5), detail = $state(2), rough = $state(0.5), distort = $state(0), lo = $state(0.35), hi = $state(0.65), look = $state('Gray');
	/** @type {HTMLCanvasElement | undefined} */
	let canvas = $state();
	const RAMPS = /** @type {Record<string, (t: number) => number[]>} */ ({
		Gray: (t) => [t, t, t],
		Rust: (t) => [0.25 + 0.55 * t, 0.16 + 0.2 * t, 0.12 + 0.06 * t].map((v, i) => (t < 0.02 ? [0.32, 0.38, 0.42][i] : v)),
		Lava: (t) => [Math.min(1, t * 2.2), Math.max(0, t * 1.6 - 0.5), Math.max(0, t * 2 - 1.6)],
		Land: (t) => (t < 0.4 ? [0.08, 0.25 + t * 0.5, 0.5 + t * 0.5] : t < 0.48 ? [0.85, 0.78, 0.55] : [0.25 + (t - 0.5) * 0.6, 0.5 - (t - 0.5) * 0.3, 0.22])
	});
	const value = (/** @type {number} */ x, /** @type {number} */ y) => {
		const dx = distort ? perlin(x + 13.5, y) * distort : 0, dy = distort ? perlin(x, y + 7.2) * distort : 0;
		x += dx; y += dy;
		if (current === 'Voronoi') return voronoi(x, y).d;
		if (current === 'Cells') return voronoi(x, y).id / 255;
		if (current === 'Wave') return 0.5 + 0.5 * Math.sin((x + (layered(x, y, detail, rough) - 0.5) * 2) * 3);
		if (current === 'Checker') return (Math.floor(x) + Math.floor(y)) % 2 ? 0.2 : 0.85;
		if (current === 'Gradient') return x / scale;
		return layered(x, y, detail, rough);
	};
	$effect(() => {
		const clean = !ramp, a = lo, b = Math.max(lo + 0.001, hi), paintBy = RAMPS[look];
		paint(canvas, (px, py, w, h) => {
			const v = value((px / w) * scale * (w / h), (py / h) * scale);
			return paintBy(clean ? v : Math.min(1, Math.max(0, (v - a) / (b - a))));
		});
	});
</script>

<div class="viz-body">
	<canvas bind:this={canvas} width="420" height="210" aria-label="The pattern"></canvas>
	<div class="viz-controls">
		<Choice options={['Noise', 'Voronoi', 'Cells', 'Wave', 'Checker', 'Gradient']} bind:value={() => current, (v) => (picked = v)} />
		<Slider label="Scale" min={1} max={20} step={0.1} bind:value={scale} digits={2} />
		<Slider label="Detail" min={0} max={8} step={0.5} bind:value={detail} digits={2} />
		<Slider label="Roughness" min={0} max={1} bind:value={rough} digits={2} />
		<Slider label="Distortion" min={0} max={3} bind:value={distort} digits={2} />
	</div>
	{#if ramp}
		<div class="viz-controls">
			<Slider label="Ramp: dark stop" min={0} max={1} bind:value={lo} digits={2} />
			<Slider label="Ramp: light stop" min={0} max={1} bind:value={hi} digits={2} />
			<Choice options={['Gray', 'Rust', 'Lava', 'Land']} bind:value={look} />
		</div>
	{/if}
</div>

<style>canvas { width: 100%; border-radius: 8px; display: block; }</style>
