<!-- Color grading a small picture: lift, gamma and gain, with a histogram. -->
<script>
	import Slider from './Slider.svelte';
	import { paint } from './frame.js';
	import { perlin } from './shape.js';
	let lift = $state(0), gamma = $state(1), gain = $state(1), warm = $state(0), sat = $state(1);
	/** @type {HTMLCanvasElement | undefined} */
	let canvas = $state();
	const W = 300, H = 160;
	/** A sunset over hills. @param {number} x @param {number} y */
	const scene = (x, y) => {
		const far = 92 + perlin(x / 40, 1) * 16, close = 122 + perlin(x / 55, 7) * 20, sun = Math.hypot(x - 205, y - 74);
		if (y > close) return [0.12, 0.17, 0.13].map((c) => c + (y - close) * 0.001);
		if (y > far) return [0.3, 0.32, 0.42].map((c) => c + (y - far) * 0.002);
		if (sun < 14) return [0.98, 0.9, 0.7];
		const t = y / 110, glow = Math.max(0, 1 - sun / 110) * 0.28;
		return [0.35 + 0.38 * t + glow, 0.45 + 0.1 * t + glow * 0.7, 0.68 - 0.2 * t + glow * 0.2];
	};
	const grade = (/** @type {number[]} */ c) => {
		const w = [1 + warm * 0.22, 1, 1 - warm * 0.22], g = c.map((v, i) => Math.max(0, v * gain * w[i] + lift * (1 - v)) ** (1 / gamma)), l = g[0] * 0.3 + g[1] * 0.59 + g[2] * 0.11;
		return g.map((v) => Math.min(1, Math.max(0, l + (v - l) * sat)));
	};
	const samples = Array.from({ length: 2000 }, (_, i) => scene((i * 7) % W, Math.floor((i * 7) / W) * 3.4 % H));
	let bars = $derived.by(() => { const n = [0, 1, 2].map(() => new Array(40).fill(0)); for (const s of samples) grade(s).forEach((v, k) => n[k][Math.min(39, Math.floor(v * 40))]++); return n; });
	$effect(() => paint(canvas, (x, y) => grade(scene(x, y))));
	const graph = (/** @type {number[]} */ b) => `M0,60${b.map((v, i) => `L${i * 7.7},${60 - Math.min(56, v / 5)}`).join('')}L300,60z`;
</script>

<div class="viz-body">
	<div class="two">
		<canvas bind:this={canvas} width={W} height={H} aria-label="A sunset"></canvas>
		<svg class="viz-svg" viewBox="0 0 300 78" role="img" aria-label="Histogram">{#each ['#e5484d', '#3fae5a', '#4a7df0'] as c, i (c)}<path d={graph(bars[i])} fill={c} opacity="0.45" />{/each}<line x1="0" y1="60" x2="300" y2="60" stroke="var(--axis)" /><text class="svg-muted" x="0" y="74">dark</text><text class="svg-muted" x="300" y="74" text-anchor="end">bright</text></svg>
	</div>
	<div class="viz-controls">
		<Slider label="Lift (shadows)" min={-0.3} max={0.3} bind:value={lift} digits={2} /><Slider label="Gamma (middle)" min={0.4} max={2} bind:value={gamma} digits={2} /><Slider label="Gain (highlights)" min={0.4} max={1.8} bind:value={gain} digits={2} /><Slider label="Cool to warm" min={-1} max={1} bind:value={warm} digits={2} /><Slider label="Saturation" min={0} max={2} bind:value={sat} digits={2} />
		<button class="viz-btn" onclick={() => { lift = 0; gamma = gain = sat = 1; warm = 0; }}>Reset</button>
	</div>
</div>

<style>.two { display: grid; grid-template-columns: 1.3fr 1fr; gap: 0.8rem; align-items: center; } canvas { width: 100%; border-radius: 8px; display: block; } @media (max-width: 34rem) { .two { grid-template-columns: 1fr; } }</style>
