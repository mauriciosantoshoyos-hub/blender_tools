<!-- Keyframes and handles: drag them and watch the ball follow the curve. -->
<script>
	import Choice from './Choice.svelte';
	import { frames } from './frame.js';
	let mode = $state('Bezier');
	let keys = $state([{ t: 0, v: 0, h: 0.28, s: 0 }, { t: 0.5, v: 1, h: 0.18, s: 0 }, { t: 1, v: 0.35, h: 0.25, s: 0 }]);
	let now = $state(0), playing = $state(true);
	/** @type {{ i: number, part: string } | null} */
	let drag = null;
	/** @type {SVGSVGElement | undefined} */
	let svg = $state();
	const X = (/** @type {number} */ t) => 70 + t * 480, Y = (/** @type {number} */ v) => 200 - v * 150;
	const handle = (/** @type {typeof keys[0]} */ k, /** @type {number} */ side) => ({ t: k.t + side * k.h, v: k.v + side * k.h * k.s });
	const at = (/** @type {number} */ t) => {
		const i = t >= keys[1].t ? 1 : 0, a = keys[i], b = keys[i + 1], u = (t - a.t) / (b.t - a.t || 1);
		if (mode === 'Constant') return t >= 1 ? b.v : a.v;
		if (mode === 'Linear') return a.v + (b.v - a.v) * u;
		const p = handle(a, 1), q = handle(b, -1);
		// Time also follows the handles, so find the spot on the curve that has this time.
		let lo = 0, hi = 1;
		const mix = (/** @type {number} */ s, /** @type {number[]} */ c) => (1 - s) ** 3 * c[0] + 3 * (1 - s) ** 2 * s * c[1] + 3 * (1 - s) * s * s * c[2] + s ** 3 * c[3];
		for (let n = 0; n < 24; n++) { const m = (lo + hi) / 2; if (mix(m, [a.t, Math.min(p.t, b.t), Math.max(q.t, a.t), b.t]) < t) lo = m; else hi = m; }
		return mix(lo, [a.v, p.v, q.v, b.v]);
	};
	let line = $derived(Array.from({ length: 121 }, (_, i) => `${X(i / 120).toFixed(1)},${Y(at(i / 120)).toFixed(1)}`).join(' '));
	const move = (/** @type {PointerEvent} */ e) => {
		if (!drag || !svg) return;
		const r = svg.getBoundingClientRect(), t = (((e.clientX - r.left) / r.width) * 600 - 70) / 480, v = (200 - ((e.clientY - r.top) / r.height) * 240) / 150, k = keys[drag.i];
		if (drag.part === 'key') { k.v = Math.min(1.15, Math.max(-0.1, v)); if (drag.i === 1) k.t = Math.min(0.85, Math.max(0.15, t)); return; }
		const side = drag.part === 'right' ? 1 : -1, dt = Math.max(0.03, side * (t - k.t));
		k.h = Math.min(0.5, dt); k.s = (side * (v - k.v)) / dt;
	};
	const ghosts = Array.from({ length: 25 }, (_, i) => i / 24);
</script>

<div class="viz-body" use:frames={(dt) => { if (playing) now = (now + dt / 2.4) % 1.12; }}>
	<svg bind:this={svg} class="viz-svg" viewBox="0 0 600 240" role="group" aria-label="An animation curve" onpointermove={move} onpointerup={() => (drag = null)} onpointerleave={() => (drag = null)}>
		{#each [0, 0.25, 0.5, 0.75, 1] as t (t)}<line x1={X(t)} y1="30" x2={X(t)} y2="210" stroke="var(--grid)" /><text class="svg-muted" x={X(t)} y="228" text-anchor="middle">{Math.round(t * 48)}</text>{/each}
		{#each ghosts as t (t)}<circle cx="28" cy={Y(at(t))} r="9" fill="none" stroke="var(--c2)" opacity="0.3" />{/each}
		<circle cx="28" cy={Y(at(Math.min(1, now)))} r="10" fill="var(--c2)" />
		<polyline points={line} fill="none" stroke="var(--accent)" stroke-width="3" />
		<line x1={X(Math.min(1, now))} y1="26" x2={X(Math.min(1, now))} y2="210" stroke="var(--c1)" opacity="0.6" /><circle cx={X(Math.min(1, now))} cy={Y(at(Math.min(1, now)))} r="5" fill="var(--c2)" />
		{#each keys as k, i (i)}
			{#if mode === 'Bezier'}
				{#each i === 0 ? ['right'] : i === 2 ? ['left'] : ['left', 'right'] as part (part)}
					{@const h = handle(k, part === 'right' ? 1 : -1)}
					<line x1={X(k.t)} y1={Y(k.v)} x2={X(h.t)} y2={Y(h.v)} stroke="var(--c5)" stroke-width="2" /><circle cx={X(h.t)} cy={Y(h.v)} r="7" fill="var(--c5)" stroke="#222" style="cursor: grab; touch-action: none" role="presentation" onpointerdown={(e) => { e.preventDefault(); drag = { i, part }; }} />
				{/each}
			{/if}
			<rect x={X(k.t) - 7} y={Y(k.v) - 7} width="14" height="14" transform="rotate(45 {X(k.t)} {Y(k.v)})" fill="#fff" stroke="var(--accent)" stroke-width="3" style="cursor: grab; touch-action: none" role="presentation" onpointerdown={(e) => { e.preventDefault(); drag = { i, part: 'key' }; }} />
		{/each}
	</svg>
	<div class="viz-controls">
		<Choice options={['Bezier', 'Linear', 'Constant']} bind:value={mode} />
		<button class="viz-btn" onclick={() => (playing = !playing)}>{playing ? 'Pause' : 'Play'}</button>
		<button class="viz-btn" onclick={() => keys.forEach((k) => (k.s = 0))}>Flat handles</button>
		<button class="viz-btn" onclick={() => { keys[1].s = 0.7; keys[1].h = 0.2; }}>Overshoot</button>
	</div>
</div>
