<!-- From light to screen: exposure, then a view transform that decides what happens to very bright colors. -->
<script>
	import Slider from './Slider.svelte';
	import Choice from './Choice.svelte';
	import { paint } from './frame.js';
	import { hsv, toSrgb } from './shape.js';
	let exposure = $state(0), view = $state('Standard');
	/** @type {HTMLCanvasElement | undefined} */
	let canvas = $state();
	const curve = (/** @type {number} */ v) => { const t = Math.min(1, Math.max(0, (Math.log2(Math.max(v, 1e-5) / 0.18) + 10) / 16.5)); const s = 1 / (1 + Math.exp(-9.5 * (t - 0.62))); return Math.min(1, Math.max(0, (s - 0.003) / 0.965)); };
	/** @param {number[]} c */
	const soft = (c) => { const top = Math.max(...c), wash = Math.min(1, Math.max(0, Math.log2(top + 1e-5) / 6 + 0.35)); return c.map((v) => curve(v + (top - v) * wash * 0.85)); };
	$effect(() => {
		const k = 2 ** exposure, plain = view === 'Standard';
		paint(canvas, (x, y, w, h) => { const c = (y < h * 0.16 ? [1, 1, 1] : hsv(((y / h - 0.16) / 0.84) * 0.999, 0.92, 1)).map((v) => (v ** 2.2 + 0.004) * 2 ** ((x / w) * 13 - 7) * k); return plain ? c.map(toSrgb) : soft(c); });
	});
	const px = (/** @type {number} */ i) => ({ stop: -7 + (i / 80) * 13 });
	let line = $derived(Array.from({ length: 81 }, (_, i) => { const v = 2 ** (px(i).stop + exposure), o = view === 'Standard' ? toSrgb(v) : curve(v); return `${40 + i * 6.75},${130 - o * 115}`; }).join(' '));
</script>

<div class="viz-body">
	<canvas bind:this={canvas} width="400" height="120" aria-label="Every hue, from dark on the left to very bright on the right"></canvas>
	<svg class="viz-svg" viewBox="0 0 600 160" role="img" aria-label="Screen brightness for each amount of light">
		<line x1="40" y1="130" x2="580" y2="130" stroke="var(--axis)" /><line x1="40" y1="15" x2="580" y2="15" stroke="var(--grid)" stroke-dasharray="4 4" /><polyline points={line} fill="none" stroke="var(--accent)" stroke-width="3" />
		<text class="svg-muted" x="44" y="28">screen white</text><text class="svg-muted" x="40" y="150">very dark</text><text class="svg-muted" x="580" y="150" text-anchor="end">64 times brighter than white paper</text>
	</svg>
	<div class="viz-controls"><Choice options={['Standard', 'AgX']} bind:value={view} label="View" /><Slider label="Exposure" min={-5} max={5} step={0.1} bind:value={exposure} digits={2} unit="stops" /></div>
</div>

<style>canvas { width: 100%; border-radius: 8px; display: block; }</style>
