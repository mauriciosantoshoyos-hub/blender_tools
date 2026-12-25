<!-- Remeshing: throw away the old faces and rebuild the same shape from even ones. -->
<script>
	import Slider from './Slider.svelte';
	import Choice from './Choice.svelte';
	let way = $state('Voxel remesh'), size = $state(24);
	/** The outline of the shape: a head with an ear, as a signed distance. */
	const shape = (/** @type {number} */ x, /** @type {number} */ y) => Math.min(Math.hypot(x - 300, (y - 140) * 0.95) - 92, Math.hypot(x - 384, y - 70) - 30, Math.hypot(x - 216, y - 70) - 30, Math.max(Math.abs(x - 300) - 34, Math.abs(y - 236) - 30));
	let cells = $derived.by(() => {
		const out = [];
		if (way === 'Voxel remesh') {
			// Each corner slides onto the outline when it's close to it, which is how even quads still follow the shape.
			const snap = (/** @type {number} */ x, /** @type {number} */ y) => { const d = shape(x, y); if (Math.abs(d) > size * 0.75) return [x, y]; const e = 1, gx = shape(x + e, y) - shape(x - e, y), gy = shape(x, y + e) - shape(x, y - e), l = Math.hypot(gx, gy) || 1; return [x - (gx / l) * d, y - (gy / l) * d]; };
			for (let y = 12; y < 280; y += size) for (let x = 156; x < 440; x += size) if (shape(x + size / 2, y + size / 2) < 0) out.push([[x, y], [x + size, y], [x + size, y + size], [x, y + size]].map(([a, b]) => snap(a, b)));
		} else {
			// Before: long thin triangles fanned from a few points.
			const ring = []; for (let i = 0; i < 90; i++) { const a = (i / 90) * 2 * Math.PI; let lo = 0, hi = 190; for (let n = 0; n < 18; n++) { const m = (lo + hi) / 2; if (shape(300 + Math.cos(a) * m, 145 + Math.sin(a) * m) < 0) lo = m; else hi = m; } ring.push([300 + Math.cos(a) * lo, 145 + Math.sin(a) * lo]); }
			const hubs = [[300, 145], [350, 100], [250, 100], [300, 220]];
			ring.forEach((p, i) => { const q = ring[(i + 1) % 90], h = hubs[i > 10 && i < 35 ? 3 : i > 45 && i < 62 ? 2 : i > 70 ? 1 : 0]; out.push([p, q, h]); });
		}
		return out;
	});
</script>

<div class="viz-body">
	<svg class="viz-svg" viewBox="0 0 600 282" role="img" aria-label="A shape cut into faces">{#each cells as c, i (i)}<polygon points={c.map((p) => p.map((v) => v.toFixed(1)).join(',')).join(' ')} fill="var(--c1)" fill-opacity="0.28" stroke="var(--c1)" stroke-width="1.1" />{/each}</svg>
	<div class="viz-controls"><Choice options={['Before', 'Voxel remesh']} bind:value={way} /><Slider label="Voxel size" min={7} max={44} step={1} bind:value={size} /><span class="chip"><b>Faces</b> {cells.length}</span></div>
</div>
