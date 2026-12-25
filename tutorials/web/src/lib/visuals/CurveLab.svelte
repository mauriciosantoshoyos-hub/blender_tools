<!-- Curves: a few control points steer a smooth line. -->
<script>
	import Choice from './Choice.svelte';
	import Slider from './Slider.svelte';
	let type = $state('Bezier'), res = $state(12), thick = $state(6);
	let pts = $state([[70, 180], [150, 50], [260, 60], [340, 190], [440, 215], [530, 70]]);
	let drag = -1;
	/** @type {SVGSVGElement | undefined} */
	let svg = $state();
	const B = (/** @type {number[][]} */ p, /** @type {number} */ t) => [0, 1].map((k) => (1 - t) ** 3 * p[0][k] + 3 * (1 - t) ** 2 * t * p[1][k] + 3 * (1 - t) * t * t * p[2][k] + t ** 3 * p[3][k]);
	let mid = $derived([(pts[2][0] + pts[3][0]) / 2, (pts[2][1] + pts[3][1]) / 2]);
	let line = $derived.by(() => {
		if (type === 'Poly') return pts;
		const ts = Array.from({ length: res + 1 }, (_, i) => i / res);
		if (type === 'Bezier') return [...ts.map((t) => B([pts[0], pts[1], pts[2], mid], t)), ...ts.map((t) => B([mid, pts[3], pts[4], pts[5]], t))];
		// NURBS: a cubic B-spline, held to the first and last points.
		const p = [pts[0], pts[0], ...pts, pts[5], pts[5]];
		return p.slice(0, -3).flatMap((_, i) => ts.map((t) => [0, 1].map((k) => ((1 - t) ** 3 * p[i][k] + (3 * t ** 3 - 6 * t * t + 4) * p[i + 1][k] + (-3 * t ** 3 + 3 * t * t + 3 * t + 1) * p[i + 2][k] + t ** 3 * p[i + 3][k]) / 6)));
	});
	const SAY = { Bezier: 'The line passes through its points. Handles set the direction it leaves and arrives.', NURBS: 'The points pull on the line like magnets. It rarely touches them, and it is always smooth.', Poly: 'Straight lines from point to point. No smoothing.' };
	const move = (/** @type {PointerEvent} */ e) => { if (drag < 0 || !svg) return; const r = svg.getBoundingClientRect(); pts[drag] = [((e.clientX - r.left) / r.width) * 600, ((e.clientY - r.top) / r.height) * 260]; };
</script>

<div class="viz-body">
	<svg bind:this={svg} class="viz-svg" viewBox="0 0 600 260" role="group" aria-label="A curve and its points" onpointermove={move} onpointerup={() => (drag = -1)} onpointerleave={() => (drag = -1)}>
		<polyline points={line.map((p) => p.map((v) => v.toFixed(1)).join(',')).join(' ')} fill="none" stroke="var(--c1)" stroke-width={thick} stroke-linejoin="round" stroke-linecap="round" />
		{#if type === 'Bezier'}{#each [[pts[0], pts[1]], [pts[2], pts[3]], [pts[4], pts[5]]] as [a, b], i (i)}<line x1={a[0]} y1={a[1]} x2={b[0]} y2={b[1]} stroke="var(--c5)" stroke-width="1.5" />{/each}<rect x={mid[0] - 6} y={mid[1] - 6} width="12" height="12" fill="#fff" stroke="var(--c1)" stroke-width="2" />{:else}<polyline points={pts.map((p) => p.join(',')).join(' ')} fill="none" stroke="var(--c5)" stroke-dasharray="4 4" />{/if}
		{#each pts as p, i (i)}<circle cx={p[0]} cy={p[1]} r="8" fill={type === 'Bezier' && i > 0 && i < 5 ? 'var(--c5)' : '#fff'} stroke="#222" stroke-width="1.5" style="cursor: grab; touch-action: none" role="presentation" onpointerdown={(e) => { e.preventDefault(); drag = i; }} />{/each}
	</svg>
	<div class="viz-controls"><Choice options={['Bezier', 'NURBS', 'Poly']} bind:value={type} /><Slider label="Resolution" min={1} max={24} step={1} bind:value={res} /><Slider label="Bevel depth" min={1} max={30} step={1} bind:value={thick} /></div>
	<p class="small" style="margin: 0">{SAY[/** @type {'Bezier'} */ (type)]}</p>
</div>
