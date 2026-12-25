<!-- Resolution, color depth and compression on one small picture. -->
<script>
	import Slider from './Slider.svelte';
	import { paint } from './frame.js';
	let res = $state(100), bits = $state(8), squeeze = $state(0);
	/** @type {HTMLCanvasElement | undefined} */
	let canvas = $state();
	const pic = (/** @type {number} */ u, /** @type {number} */ v) => { const d = Math.hypot((u - 0.62) * 1.9, v - 0.45); if (d < 0.23) { const l = 0.55 + (0.62 - u) * 1.4 + (0.45 - v) * 0.9; return [0.95 * l, 0.5 * l, 0.25 * l]; } if (Math.abs(v - 0.75 + (u - 0.5) * 0.3) < 0.02) return [0.98, 0.98, 0.98]; return [0.16 + v * 0.35, 0.28 + v * 0.38, 0.5 + v * 0.35]; };
	$effect(() => {
		const n = Math.round(3.6 * res), m = Math.round(n / 2), step = 2 ** bits - 1, q = squeeze;
		if (canvas) { canvas.width = n; canvas.height = m; }
		paint(canvas, (x, y) => {
			const c = pic((x + 0.5) / n, (y + 0.5) / m);
			// Blocks of 8 pixels keep less of their own detail as compression goes up.
			const bx = Math.floor(x / 8) * 8 + 4, by = Math.floor(y / 8) * 8 + 4, block = pic(bx / n, by / m);
			return c.map((v, i) => Math.round(Math.min(1, Math.max(0, v + (block[i] - v) * q * 0.85)) * step) / step);
		});
	});
	let size = $derived((3.6 * res) * (1.8 * res) * 3 * bits / 8 * (1 - squeeze * 0.96));
</script>

<div class="viz-body">
	<canvas bind:this={canvas} width="360" height="180" aria-label="The picture"></canvas>
	<div class="viz-controls"><Slider label="Resolution" min={6} max={150} step={1} bind:value={res} unit="%" /><Slider label="Bits per channel" min={1} max={8} step={1} bind:value={bits} /><Slider label="Compression" min={0} max={1} bind:value={squeeze} digits={2} /></div>
	<div class="viz-readout"><span class="chip"><b>Size</b> {(size / 1000).toFixed(0)} KB</span><span class="chip"><b>Colors</b> {(2 ** (bits * 3)).toLocaleString()}</span></div>
</div>

<style>canvas { width: 100%; aspect-ratio: 2; border-radius: 8px; display: block; image-rendering: pixelated; }</style>
