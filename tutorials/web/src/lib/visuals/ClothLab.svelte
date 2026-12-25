<!-- Cloth: points joined by springs. Drag it, unpin it, blow on it. -->
<script>
	import Slider from './Slider.svelte';
	import Choice from './Choice.svelte';
	import { frames } from './frame.js';
	let stiff = $state(6), bend = $state(0.1), wind = $state(0.6), air = $state(0.012), pin = $state('Two corners');
	const NX = 20, NY = 13, GAP = 13;
	const start = () => Array.from({ length: NX * NY }, (_, i) => { const x = 175 + (i % NX) * GAP, y = 24 + Math.floor(i / NX) * GAP; return { x, y, px: x, py: y }; });
	let pts = start(), shown = $state.raw(pts.map((p) => [p.x, p.y]));
	/** @type {{ i: number, x: number, y: number } | null} */
	let hold = null;
	let time = 0;
	/** @type {SVGSVGElement | undefined} */
	let svg = $state();
	const fixed = (/** @type {number} */ i) => i < NX && (pin === 'Top edge' || (pin === 'Two corners' && (i === 0 || i === NX - 1)) || (pin === 'One corner' && i === 0));
	/** Pull two points towards their proper distance. @param {number} a @param {number} b @param {number} want @param {number} k */
	const spring = (a, b, want, k) => {
		const p = pts[a], q = pts[b], dx = q.x - p.x, dy = q.y - p.y, d = Math.hypot(dx, dy) || 1, m = ((d - want) / d) * 0.5 * k, fa = fixed(a), fb = fixed(b);
		if (!fa) { p.x += dx * m * (fb ? 2 : 1); p.y += dy * m * (fb ? 2 : 1); }
		if (!fb) { q.x -= dx * m * (fa ? 2 : 1); q.y -= dy * m * (fa ? 2 : 1); }
	};
	// The points change in place: this runs 60 times a second for hundreds of them.
	const step = (/** @type {number} */ dt) => {
		time += dt;
		const gust = wind * (0.6 + 0.6 * Math.sin(time * 1.7) + 0.3 * Math.sin(time * 5.1));
		pts.forEach((p, i) => { if (fixed(i)) return; const vx = (p.x - p.px) * (1 - air), vy = (p.y - p.py) * (1 - air); p.px = p.x; p.py = p.y; p.x += vx + gust * 0.12 * (1 + 0.5 * Math.sin(p.y * 0.05 + time * 4)); p.y += vy + 0.22; });
		for (let n = 0; n < stiff; n++) for (let j = 0; j < NY; j++) for (let i = 0; i < NX; i++) {
			const k = j * NX + i;
			if (i < NX - 1) spring(k, k + 1, GAP, 1);
			if (j < NY - 1) spring(k, k + NX, GAP, 1);
			if (bend > 0.02 && n === 0) { if (i < NX - 2) spring(k, k + 2, GAP * 2, bend); if (j < NY - 2) spring(k, k + NX * 2, GAP * 2, bend); }
		}
		if (hold) { const p = pts[hold.i]; p.x = p.px = hold.x; p.y = p.py = hold.y; }
		for (const p of pts) if (p.y > 262) { p.y = 262; p.px = p.x; }
		shown = pts.map((p) => [p.x, p.y]);
	};
	const spot = (/** @type {PointerEvent} */ e) => { const r = /** @type {SVGSVGElement} */ (svg).getBoundingClientRect(); return [((e.clientX - r.left) / r.width) * 600, ((e.clientY - r.top) / r.height) * 270]; };
	const grab = (/** @type {PointerEvent} */ e) => { const [x, y] = spot(e); let best = 40, i = -1; pts.forEach((p, k) => { const d = Math.hypot(p.x - x, p.y - y); if (d < best) { best = d; i = k; } }); if (i >= 0) { e.preventDefault(); hold = { i, x, y }; } };
	const cells = Array.from({ length: (NX - 1) * (NY - 1) }, (_, k) => { const i = k % (NX - 1), j = Math.floor(k / (NX - 1)), a = j * NX + i; return [a, a + 1, a + NX + 1, a + NX]; });
</script>

<div class="viz-body" use:frames={step}>
	<svg bind:this={svg} class="viz-svg" viewBox="0 0 600 270" style="touch-action: none; cursor: grab" role="img" aria-label="A piece of cloth" onpointerdown={grab} onpointermove={(e) => { if (hold) { const [x, y] = spot(e); hold = { ...hold, x, y }; } }} onpointerup={() => (hold = null)} onpointerleave={() => (hold = null)}>
		<line x1="20" y1="264" x2="580" y2="264" stroke="var(--axis)" stroke-width="2" />
		{#each cells as c, k (k)}{@const w = shown[c[1]][0] - shown[c[0]][0]}<polygon points={c.map((i) => shown[i].map((v) => v.toFixed(1)).join(',')).join(' ')} fill="hsl({(k + Math.floor(k / (NX - 1))) % 2 ? 12 : 20} 68% {Math.min(66, Math.max(30, 36 + w * 1.5))}%)" stroke="rgb(0 0 0 / 0.15)" stroke-width="0.6" />{/each}
		{#each Array.from({ length: NX }, (_, i) => i).filter(fixed) as i (i)}<circle cx={shown[i][0]} cy={shown[i][1]} r="4" fill="#ffc94a" stroke="#222" />{/each}
	</svg>
	<div class="viz-controls">
		<Choice options={['Top edge', 'Two corners', 'One corner', 'None']} bind:value={pin} label="Pin" />
		<Slider label="Quality steps" min={1} max={14} step={1} bind:value={stiff} /><Slider label="Bending stiffness" min={0} max={1} bind:value={bend} digits={2} /><Slider label="Wind" min={0} max={4} bind:value={wind} digits={2} /><Slider label="Air" min={0} max={0.1} step={0.001} bind:value={air} digits={2} />
		<button class="viz-btn" onclick={() => (pts = start())}>Reset</button>
	</div>
</div>
