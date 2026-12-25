<!-- A real fluid solver on a grid: finer voxels show finer swirls and cost much more. -->
<script>
	import Slider from './Slider.svelte';
	import { frames } from './frame.js';
	let res = $state(48), heat = $state(1), swirl = $state(0.4), fade = $state(0.25), block = $state(true), cost = $state(0);
	/** @type {HTMLCanvasElement | undefined} */
	let canvas = $state();
	const make = (/** @type {number} */ n) => ({ n, u: new Float32Array(n * n), v: new Float32Array(n * n), d: new Float32Array(n * n) });
	let g = make(48);
	/** Carry a value along with the flow. @param {Float32Array} f @param {number} dt */
	const carry = (f, dt) => {
		const { n, u, v } = g, out = new Float32Array(n * n);
		for (let y = 1; y < n - 1; y++) for (let x = 1; x < n - 1; x++) {
			const i = y * n + x, a = Math.min(n - 1.5, Math.max(0.5, x - u[i] * dt * n)), b = Math.min(n - 1.5, Math.max(0.5, y - v[i] * dt * n)), p = a | 0, q = b | 0, s = a - p, t = b - q, k = q * n + p;
			out[i] = (f[k] * (1 - s) + f[k + 1] * s) * (1 - t) + (f[k + n] * (1 - s) + f[k + n + 1] * s) * t;
		}
		return out;
	};
	const solid = (/** @type {number} */ x, /** @type {number} */ y) => block && Math.hypot(x / g.n - 0.52, y / g.n - 0.46) < 0.11;
	const step = () => {
		if (g.n !== res) g = make(res);
		const began = performance.now(), n = g.n, dt = 0.022;
		for (let y = Math.floor(n * 0.86); y < n * 0.93; y++) for (let x = Math.floor(n * 0.42); x < n * 0.58; x++) g.d[y * n + x] = 1;
		for (let i = 0; i < n * n; i++) g.v[i] -= g.d[i] * heat * dt * 3;
		if (swirl > 0) {
			const w = new Float32Array(n * n);
			for (let y = 1; y < n - 1; y++) for (let x = 1; x < n - 1; x++) { const i = y * n + x; w[i] = (g.v[i + 1] - g.v[i - 1] - g.u[i + n] + g.u[i - n]) / 2; }
			for (let y = 2; y < n - 2; y++) for (let x = 2; x < n - 2; x++) { const i = y * n + x, a = Math.abs(w[i + 1]) - Math.abs(w[i - 1]), b = Math.abs(w[i + n]) - Math.abs(w[i - n]), l = Math.hypot(a, b) + 1e-5; g.u[i] += (b / l) * w[i] * swirl * 0.45; g.v[i] -= (a / l) * w[i] * swirl * 0.45; }
		}
		[g.u, g.v] = [carry(g.u, dt), carry(g.v, dt)];
		// Make the flow keep its volume: what goes in must come out.
		const div = new Float32Array(n * n), p = new Float32Array(n * n);
		for (let y = 1; y < n - 1; y++) for (let x = 1; x < n - 1; x++) { const i = y * n + x; if (solid(x, y)) { g.u[i] = g.v[i] = 0; } div[i] = -0.5 * (g.u[i + 1] - g.u[i - 1] + g.v[i + n] - g.v[i - n]); }
		for (let k = 0; k < 22; k++) for (let y = 1; y < n - 1; y++) for (let x = 1; x < n - 1; x++) { const i = y * n + x; p[i] = (div[i] + p[i - 1] + p[i + 1] + p[i - n] + p[i + n]) / 4; }
		for (let y = 1; y < n - 1; y++) for (let x = 1; x < n - 1; x++) { const i = y * n + x; g.u[i] -= 0.5 * (p[i + 1] - p[i - 1]); g.v[i] -= 0.5 * (p[i + n] - p[i - n]); }
		g.d = carry(g.d, dt).map((v) => v * (1 - fade * 0.03));
		cost = cost * 0.9 + (performance.now() - began) * 0.1;
		const c = canvas?.getContext('2d');
		if (!c || !canvas) return;
		canvas.width = canvas.height = n;
		const img = c.createImageData(n, n);
		for (let i = 0; i < n * n; i++) { const v = Math.min(1, g.d[i]), wall = solid(i % n, (i / n) | 0); img.data[i * 4] = wall ? 79 : 18 + v * 225; img.data[i * 4 + 1] = wall ? 134 : 22 + v * 215; img.data[i * 4 + 2] = wall ? 224 : 34 + v * 200; img.data[i * 4 + 3] = 255; }
		c.putImageData(img, 0, 0);
	};
</script>

<div class="viz-body" use:frames={step}>
	<div class="two">
		<canvas bind:this={canvas} width="48" height="48" aria-label="Rising smoke"></canvas>
		<div class="viz-controls">
			<Slider label="Resolution" min={16} max={112} step={8} bind:value={res} /><Slider label="Heat" min={0} max={2.5} bind:value={heat} digits={2} /><Slider label="Vorticity" min={0} max={1} bind:value={swirl} digits={2} /><Slider label="Dissolve" min={0} max={1} bind:value={fade} digits={2} />
			<label><span><input type="checkbox" bind:checked={block} /> Ball in the way</span></label>
			<div class="viz-readout"><span class="chip"><b>Cells here</b> {(res * res).toLocaleString()}</span><span class="chip"><b>Cells in 3D</b> {(res ** 3).toLocaleString()}</span><span class="chip"><b>Work per frame</b> {cost.toFixed(1)} ms</span></div>
		</div>
	</div>
</div>

<style>
	.two { display: grid; grid-template-columns: minmax(12rem, 20rem) 1fr; gap: 1rem; align-items: center; }
	canvas { width: 100%; aspect-ratio: 1; border-radius: 8px; }
	@media (max-width: 40rem) { .two { grid-template-columns: 1fr; } }
</style>
