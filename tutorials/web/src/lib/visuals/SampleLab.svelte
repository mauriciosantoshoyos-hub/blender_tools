<!-- Samples and noise: each pixel is an average of random tries. -->
<script>
	import Slider from './Slider.svelte';
	import { paint, dice } from './frame.js';
	let power = $state(2), denoise = $state(false);
	/** @type {HTMLCanvasElement | undefined} */
	let canvas = $state();
	let samples = $derived(2 ** power);
	const W = 240, H = 130;
	/** The chance that a try at this spot finds the light: a ball with a soft shadow. @param {number} x @param {number} y */
	const truth = (x, y) => {
		const u = (x - 105) / 42, v = (y - 58) / 42, q = u * u + v * v;
		if (q < 1) { const n = Math.sqrt(1 - q); return Math.min(1, Math.max(0.05, -u * 0.5 - v * 0.62 + n * 0.45) * 0.95); }
		if (y < 72) return 0.42 - y * 0.001;
		const s = Math.hypot((x - 138 - (y - 98) * 0.7) / 60, (y - 101) / 13);
		return 0.62 * Math.min(1, Math.max(0.12, (s - 0.35) * 1.25));
	};
	$effect(() => {
		const n = samples, r = dice(5), raw = new Float32Array(W * H), clean = denoise;
		for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) { const p = truth(x, y); raw[y * W + x] = p + (r() + r() + r() + r() - 2) * 1.73 * Math.sqrt((p * (1 - p)) / n); }
		const out = clean ? raw.map((v, i) => {
			const x = i % W, y = (i / W) | 0, reach = n < 16 ? 3 : 2;
			let sum = 0, all = 0;
			for (let j = -reach; j <= reach; j++) for (let k = -reach; k <= reach; k++) { const a = x + k, b = y + j; if (a < 0 || b < 0 || a >= W || b >= H) continue; const w = Math.exp(-(((truth(a, b) - truth(x, y)) / 0.06) ** 2)); sum += raw[b * W + a] * w; all += w; }
			return sum / all;
		}) : raw;
		paint(canvas, (x, y) => { const v = Math.min(1, Math.max(0, out[y * W + x])) ** 0.7; return [v, v * 0.96, v * 0.9]; });
	});
</script>

<div class="viz-body">
	<canvas bind:this={canvas} width={W} height={H} aria-label="A ball rendered with {samples} samples"></canvas>
	<div class="viz-controls">
		<Slider label="Samples" min={0} max={12} step={1} bind:value={power} format={(v) => String(2 ** v)} />
		<label><span><input type="checkbox" bind:checked={denoise} /> Denoise</span></label>
	</div>
	<div class="viz-readout"><span class="chip"><b>Time</b> ×{samples}</span><span class="chip"><b>Noise</b> {(100 / Math.sqrt(samples)).toFixed(0)}%</span></div>
</div>

<style>canvas { width: 100%; border-radius: 8px; display: block; image-rendering: pixelated; }</style>
