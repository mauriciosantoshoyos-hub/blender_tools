<!-- Booleans and metaballs: shapes as sets of space. -->
<script>
	import Choice from './Choice.svelte';
	import Slider from './Slider.svelte';
	import { paint } from './frame.js';
	/** @type {{ blobs?: boolean }} */
	let { blobs = false } = $props();
	let mode = $state('Difference'), x = $state(0.15), soft = $state(0), stick = $state(0.6);
	/** @type {HTMLCanvasElement | undefined} */
	let canvas = $state();
	const boxAt = (/** @type {number} */ u, /** @type {number} */ v) => { const a = Math.abs(u + 0.35) - 0.55, b = Math.abs(v) - 0.42; return Math.hypot(Math.max(a, 0), Math.max(b, 0)) + Math.min(Math.max(a, b), 0); };
	/** A softened "smaller of the two", which is what joins shapes smoothly. */
	const near = (/** @type {number} */ a, /** @type {number} */ b, /** @type {number} */ k) => { if (k < 0.001) return Math.min(a, b); const h = Math.max(k - Math.abs(a - b), 0) / k; return Math.min(a, b) - h * h * k * 0.25; };
	$effect(() => {
		const m = mode, k = soft, at = x, s = stick;
		paint(canvas, (px, py, w, h) => {
			const u = ((px / w) * 2 - 1) * (w / h), v = (py / h) * 2 - 1;
			let d, own = 0;
			if (blobs) { const f = (/** @type {number} */ cx, /** @type {number} */ r) => (r * r) / ((u - cx) ** 2 + v * v + 1e-4); const total = f(-at - 0.35, 0.5) + f(at + 0.35, 0.42); d = (s + 0.4 - total) * 0.4; own = f(-at - 0.35, 0.5) / total; }
			else { const a = boxAt(u, v), b = Math.hypot(u - at, v) - 0.5; own = a < b ? 1 : 0; d = m === 'Union' ? near(a, b, k) : m === 'Intersect' ? -near(-a, -b, k) : -near(-a, b, k); if (m === 'Difference') own = 1; }
			if (Math.abs(d) < 0.022) return [0.1, 0.12, 0.18];
			if (d < 0) return own > 0.5 ? [0.88, 0.5, 0.27] : [0.32, 0.54, 0.9];
			if (!blobs) { const a = boxAt(u, v), b = Math.hypot(u - at, v) - 0.5; if (Math.abs(a) < 0.008 || Math.abs(b) < 0.008) return [0.6, 0.65, 0.72]; }
			return [0.93, 0.94, 0.96];
		});
	});
</script>

<div class="viz-body">
	<canvas bind:this={canvas} width="560" height="240" aria-label="Two shapes combined"></canvas>
	<div class="viz-controls">
		{#if blobs}<Slider label="Distance" min={0} max={0.9} bind:value={x} digits={2} /><Slider label="Threshold" min={0.2} max={1.4} bind:value={stick} digits={2} />
		{:else}<Choice options={['Union', 'Difference', 'Intersect']} bind:value={mode} /><Slider label="Move the ball" min={-1.2} max={1.2} bind:value={x} digits={2} /><Slider label="Soften the join (SDF)" min={0} max={0.7} bind:value={soft} digits={2} />{/if}
	</div>
</div>

<style>canvas { width: 100%; border-radius: 8px; display: block; }</style>
