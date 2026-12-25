<!-- Alpha: how much of each pixel is covered, and how a layer goes over another. -->
<script>
	import Slider from './Slider.svelte';
	import Choice from './Choice.svelte';
	import { paint } from './frame.js';
	let soft = $state(0.35), opacity = $state(1), see = $state('Result'), edge = $state(false);
	/** @type {HTMLCanvasElement | undefined} */
	let canvas = $state();
	$effect(() => {
		const s = soft, o = opacity, view = see, wrong = edge;
		paint(canvas, (px, py, w, h) => {
			const u = (px / w - 0.5) * (w / h), v = py / h - 0.5, d = Math.hypot(u, v) - 0.3, a = Math.min(1, Math.max(0, 0.5 - d / Math.max(0.006, s * 0.4))) * o;
			const top = [0.95, 0.52, 0.2], back = v > 0.15 ? [0.35, 0.62, 0.38] : [0.45 + v * 0.4, 0.68 + v * 0.3, 0.92];
			const check = (Math.floor(px / 12) + Math.floor(py / 12)) % 2 ? 0.72 : 0.9;
			if (view === 'Color') return a > 0 ? top.map((c) => c * a) : [0, 0, 0];
			if (view === 'Alpha') return [a, a, a];
			// Mixing the darkened color a second time by alpha gives the well-known dark rim.
			const lay = top.map((c) => c * a * (wrong ? a : 1));
			return lay.map((c, i) => c + (view === 'Layer' ? check : back[i]) * (1 - a));
		});
	});
</script>

<div class="viz-body">
	<canvas bind:this={canvas} width="480" height="220" aria-label={see}></canvas>
	<div class="viz-controls"><Choice options={['Color', 'Alpha', 'Layer', 'Result']} bind:value={see} /><Slider label="Edge softness" min={0} max={1} bind:value={soft} digits={2} /><Slider label="Opacity" min={0} max={1} bind:value={opacity} digits={2} /><label><span><input type="checkbox" bind:checked={edge} /> Wrong alpha type</span></label></div>
</div>

<style>canvas { width: 100%; border-radius: 8px; display: block; }</style>
