<!-- Focal length and distance: the view from above, and what the camera sees. -->
<script>
	import Slider from './Slider.svelte';
	import Choice from './Choice.svelte';
	let mm = $state(50), dist = $state(5), hold = $state('Move freely');
	// With the size held, a longer lens has to stand further back.
	let d = $derived(hold === 'Keep her size' ? mm / 10 : dist);
	let fov = $derived((2 * Math.atan(18 / mm) * 180) / Math.PI);
	const TREES = [{ x: -3.4, z: 5 }, { x: 2.6, z: 7 }, { x: -1.2, z: 13 }, { x: 4.6, z: 14 }, { x: -6.6, z: 17 }];
	const VW = 330, VH = 186, X0 = 262;
	let k = $derived((VW * mm) / 36);
	const see = (/** @type {number} */ x, /** @type {number} */ z, /** @type {number} */ h) => { const q = k / (d + z); return { x: X0 + VW / 2 + x * q, y: 16 + VH * 0.62 + 1.1 * q, h: h * q, s: q }; };
	let her = $derived(see(0, 0, 1.7));
	const top = (/** @type {number} */ x, /** @type {number} */ z) => ({ x: 120 + x * 8.5, y: 128 - z * 6.4 });
	let cam = $derived(top(0, -d));
	const spread = $derived(Math.tan((fov / 2) * (Math.PI / 180)));
</script>

<div class="viz-body">
	<svg class="viz-svg" viewBox="0 0 600 216" role="img" aria-label="A camera seen from above and its picture">
		<defs><clipPath id="lens-shot"><rect x={X0} y="16" width={VW} height={VH} /></clipPath><clipPath id="lens-top"><rect x="6" y="6" width="240" height="204" /></clipPath></defs>
		<g clip-path="url(#lens-top)">
			<rect x="6" y="6" width="240" height="204" fill="var(--panel-2)" />
			<polygon points="{cam.x},{cam.y} {cam.x - 260 * spread},{cam.y - 260} {cam.x + 260 * spread},{cam.y - 260}" fill="var(--c5)" opacity="0.25" />
			{#each TREES as t, i (i)}{@const p = top(t.x, t.z)}<circle cx={p.x} cy={p.y} r="7" fill="#3f9b62" />{/each}
			<circle cx={top(0, 0).x} cy={top(0, 0).y} r="6" fill="#e0663a" /><rect x={cam.x - 6} y={cam.y - 4} width="12" height="11" rx="2" fill="var(--text)" />
		</g>
		<g clip-path="url(#lens-shot)">
			<rect x={X0} y="16" width={VW} height={VH} fill="#a9d0f0" /><rect x={X0} y={16 + VH * 0.62} width={VW} height={VH} fill="#b9c98a" />
			{#each [...TREES].sort((a, b) => b.z - a.z) as t (t.x)}{@const p = see(t.x, t.z, 5)}<rect x={p.x - p.s * 0.16} y={p.y - p.h * 0.45} width={p.s * 0.32} height={p.h * 0.45} fill="#7a5a3c" /><ellipse cx={p.x} cy={p.y - p.h * 0.66} rx={p.s * 1.15} ry={p.h * 0.36} fill="#3f9b62" />{/each}
			<rect x={her.x - her.s * 0.22} y={her.y - her.h * 0.82} width={her.s * 0.44} height={her.h * 0.82} rx={her.s * 0.14} fill="#e0663a" /><circle cx={her.x} cy={her.y - her.h * 0.92} r={her.s * 0.16} fill="#f0c8a0" />
		</g>
		<rect x={X0} y="16" width={VW} height={VH} fill="none" stroke="var(--text)" stroke-width="2" />
	</svg>
	<div class="viz-controls">
		<Choice options={['Move freely', 'Keep her size']} bind:value={hold} />
		<Slider label="Focal length" min={16} max={120} step={1} bind:value={mm} unit="mm" />
		{#if hold === 'Move freely'}<Slider label="Distance" min={2} max={12} bind:value={dist} digits={2} unit="m" />{/if}
	</div>
	<div class="viz-readout"><span class="chip"><b>Angle of view</b> {fov.toFixed(0)}°</span><span class="chip"><b>Distance</b> {d.toFixed(1)} m</span></div>
</div>
