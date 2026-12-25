<!-- Graph of up to four y = f(x) curves with parameter sliders, and optional animation, tangent line, shaded area with Riemann rectangles, and marked points. -->
<script>
	import { compile, slope, integrate, formatNumber } from '#lib/expr.js';
	import Slider from './Slider.svelte';
	import { linear, ticks, seriesColor } from './scale.js';
	import { sampleSegments, pathD, riemann } from './mathviz.js';

	/**
	 * @typedef {{ name: string, label?: string, min?: number, max?: number, step?: number, value?: number, unit?: string }} Param
	 * @typedef {number | string} Ref a number, or the name of a param whose value is used
	 */
	/** @type {{
	 *   x?: [number, number], y?: [number, number], xLabel?: string, yLabel?: string,
	 *   fns: { expr: string, label?: string }[], params?: Param[],
	 *   animate?: { speed?: number }, tangent?: { fn?: number, at: Ref },
	 *   area?: { fn?: number, from: Ref, to: Ref, rects?: Ref, rule?: 'left' | 'mid' | 'right' },
	 *   points?: { x: number, y: number, label?: string }[]
	 * }} */
	let {
		x = [-10, 10],
		y = [-10, 10],
		xLabel = '',
		yLabel = '',
		fns,
		params = [],
		animate,
		tangent,
		area,
		points = []
	} = $props();

	const uid = $props.id();
	const W = 600;
	const H = 360;
	const SAMPLES = 800;

	let left = $derived(yLabel ? 62 : 48);
	let right = W - 14;
	let top = 12;
	let bottom = $derived(H - (xLabel ? 44 : 28));
	let sx = $derived(linear(x, [left, right]));
	let sy = $derived(linear(y, [bottom, top]));
	let xTicks = $derived(ticks(x[0], x[1], 10));
	let yTicks = $derived(ticks(y[0], y[1], 6));

	/** Slider settings for each param, with defaults filled in. */
	let sliders = $derived(
		params.map((p) => {
			const min = p.min ?? 0;
			const max = p.max ?? 10;
			return { name: p.name, label: p.label ?? p.name, min, max, step: p.step ?? (max - min) / 100, unit: p.unit ?? '' };
		})
	);

	/** @param {Param[]} ps @returns {Record<string, number>} */
	const startValues = (ps) => Object.fromEntries(ps.map((p) => [p.name, p.value ?? p.min ?? 0]));
	// Lesson props are fixed, so the sliders start from them once.
	// svelte-ignore state_referenced_locally
	let vals = $state(startValues(params));

	let t = $state(0);
	let playing = $state(false);

	$effect(() => {
		if (!playing) return;
		const speed = animate?.speed ?? 1;
		// Time each frame from the previous one; the first frame only sets the clock.
		let last = -1;
		let id = requestAnimationFrame(function frame(now) {
			if (last >= 0) t += (Math.min(100, now - last) / 1000) * speed;
			last = now;
			id = requestAnimationFrame(frame);
		});
		return () => cancelAnimationFrame(id);
	});

	let compiled = $derived(fns.slice(0, 4).map((f) => compile(f.expr)));
	let errors = $derived(
		compiled.flatMap((c, i) => (c.ok ? [] : [`${fns[i].label ?? fns[i].expr}: ${c.error}`]))
	);
	let env = $derived({ ...vals, t });

	/** The curves as plain functions of x (NaN for one that failed to compile). */
	let funcs = $derived(
		compiled.map((c) => {
			if (!c.ok) return (/** @type {number} */ _x) => NaN;
			const e = env;
			return (/** @type {number} */ xv) => c.fn({ ...e, x: xv });
		})
	);
	let curves = $derived(
		funcs.map((f, i) => ({
			d: pathD(sampleSegments(f, x[0], x[1], SAMPLES, y[0], y[1]), sx, sy),
			color: seriesColor(i),
			label: fns[i].label ?? ''
		}))
	);
	let hasLegend = $derived(curves.some((c) => c.label));

	/** @param {Ref | undefined} r @param {number} fallback @returns {number} */
	const resolve = (r, fallback) =>
		typeof r === 'number' ? r : r === undefined ? fallback : r in vals ? vals[r] : Number(r) || fallback;

	let tan = $derived.by(() => {
		if (!tangent) return null;
		const i = Math.min(tangent.fn ?? 0, funcs.length - 1);
		const f = funcs[i];
		const x0 = resolve(tangent.at, (x[0] + x[1]) / 2);
		const y0 = f(x0);
		const m = slope(f, x0, (x[1] - x[0]) * 1e-5);
		const ok = Number.isFinite(y0) && Number.isFinite(m);
		const line = (/** @type {number} */ xv) => y0 + m * (xv - x0);
		return { x0, y0, m, ok, d: ok ? pathD(sampleSegments(line, x[0], x[1], 200, y[0], y[1]), sx, sy) : '' };
	});

	// svelte-ignore state_referenced_locally
	let rule = $state(/** @type {'left' | 'mid' | 'right'} */ (area?.rule ?? 'mid'));

	let shade = $derived.by(() => {
		if (!area) return null;
		const i = Math.min(area.fn ?? 0, funcs.length - 1);
		const f = funcs[i];
		const a = resolve(area.from, x[0]);
		const b = resolve(area.to, x[1]);
		const lo = Math.min(a, b);
		const hi = Math.max(a, b);
		const zero = sy(0);
		const pieces = hi > lo ? sampleSegments(f, lo, hi, 300, y[0], y[1]) : [];
		const fill = pieces
			.map((p) => {
				const line = pathD([p], sx, sy).slice(1);
				return `M${sx(p[0][0]).toFixed(1)} ${zero.toFixed(1)}L${line}L${sx(p[p.length - 1][0]).toFixed(1)} ${zero.toFixed(1)}Z`;
			})
			.join('');
		const value = integrate(f, a, b);
		const n = area.rects === undefined ? 0 : Math.round(resolve(area.rects, 0));
		const r = n > 0 ? riemann(f, a, b, n, rule) : null;
		const yCap = (/** @type {number} */ v) => Math.min(y[1] + (y[1] - y[0]), Math.max(y[0] - (y[1] - y[0]), v));
		const rects = r
			? r.rects.map((q) => {
					const xa = sx(Math.min(q.x0, q.x1));
					const xb = sx(Math.max(q.x0, q.x1));
					const ya = sy(Math.max(0, yCap(q.h)));
					const yb = sy(Math.min(0, yCap(q.h)));
					return { x: xa, y: ya, w: xb - xa, h: yb - ya };
				})
			: [];
		return { a, b, fill, value, n, sum: r?.sum ?? NaN, rects, color: seriesColor(i) };
	});

	/** @param {number} v */
	const fmt = (v) => formatNumber(v, 4);
	/** @param {number} v */
	const inX = (v) => v >= x[0] && v <= x[1];
	/** @param {number} v */
	const inY = (v) => v >= y[0] && v <= y[1];
</script>

<div class="viz-body">
	{#if hasLegend}
		<div class="fp-legend">
			{#each curves as c, i (i)}
				{#if c.label}
					<span class="fp-key"><svg viewBox="0 0 20 8" aria-hidden="true"><line x1="0" y1="4" x2="20" y2="4" stroke={c.color} stroke-width="3" /></svg>{c.label}</span>
				{/if}
			{/each}
		</div>
	{/if}

	<svg class="viz-svg" viewBox="0 0 {W} {H}" role="img" aria-label="Graph of {fns.map((f) => f.label ?? 'y = ' + f.expr).join(', ')}">
		<defs>
			<clipPath id="{uid}-clip">
				<rect x={left} y={top} width={right - left} height={bottom - top} />
			</clipPath>
		</defs>

		<!-- grid -->
		{#each xTicks as v (v)}
			<line x1={sx(v)} x2={sx(v)} y1={top} y2={bottom} stroke="var(--grid)" stroke-width="1" />
		{/each}
		{#each yTicks as v (v)}
			<line x1={left} x2={right} y1={sy(v)} y2={sy(v)} stroke="var(--grid)" stroke-width="1" />
		{/each}
		<rect x={left} y={top} width={right - left} height={bottom - top} fill="none" stroke="var(--grid)" />

		<!-- axes through zero -->
		{#if inX(0)}
			<line x1={sx(0)} x2={sx(0)} y1={top} y2={bottom} stroke="var(--axis)" stroke-width="1.5" />
		{/if}
		{#if inY(0)}
			<line x1={left} x2={right} y1={sy(0)} y2={sy(0)} stroke="var(--axis)" stroke-width="1.5" />
		{/if}

		<!-- tick labels on the frame's edges, so they never sit on a curve -->
		{#each xTicks as v (v)}
			<text class="svg-muted" font-size="12" x={sx(v)} y={bottom + 16} text-anchor="middle" fill="var(--muted)">{fmt(v)}</text>
		{/each}
		{#each yTicks as v (v)}
			<text class="svg-muted" font-size="12" x={left - 6} y={sy(v) + 4} text-anchor="end" fill="var(--muted)">{fmt(v)}</text>
		{/each}
		{#if xLabel}
			<text class="svg-label" font-size="13" x={(left + right) / 2} y={H - 8} text-anchor="middle" fill="var(--text)">{xLabel}</text>
		{/if}
		{#if yLabel}
			<text class="svg-label" font-size="13" transform="translate(14 {(top + bottom) / 2}) rotate(-90)" text-anchor="middle" fill="var(--text)">{yLabel}</text>
		{/if}

		<g clip-path="url(#{uid}-clip)">
			{#if shade}
				<path d={shade.fill} fill={shade.color} fill-opacity="0.2" stroke="none" />
				{#each shade.rects as r, i (i)}
					<rect x={r.x} y={r.y} width={r.w} height={r.h} fill="var(--accent)" fill-opacity="0.15" stroke="var(--accent)" stroke-width="1" />
				{/each}
				{#each [shade.a, shade.b] as v, i (i)}
					{#if inX(v)}
						<line x1={sx(v)} x2={sx(v)} y1={top} y2={bottom} stroke={shade.color} stroke-dasharray="4 4" stroke-width="1" />
					{/if}
				{/each}
			{/if}

			{#each curves as c, i (i)}
				<path d={c.d} fill="none" stroke={c.color} stroke-width="2.5" stroke-linejoin="round" stroke-linecap="round" />
			{/each}

			{#if tan?.ok}
				<path d={tan.d} fill="none" stroke="var(--text)" stroke-width="1.5" stroke-dasharray="7 5" />
				<circle cx={sx(tan.x0)} cy={sy(tan.y0)} r="5" fill="var(--text)" stroke="var(--bg)" stroke-width="2" />
			{/if}

			{#each points as p, i (i)}
				<circle cx={sx(p.x)} cy={sy(p.y)} r="4.5" fill="var(--text)" stroke="var(--bg)" stroke-width="1.5" />
				{#if p.label}
					<text class="svg-label" font-size="12" x={sx(p.x) + 8} y={sy(p.y) - 8} fill="var(--text)">{p.label}</text>
				{/if}
			{/each}
		</g>
	</svg>

	{#if errors.length}
		{#each errors as e (e)}
			<p class="fp-error">Can't draw {e}</p>
		{/each}
	{/if}

	{#if sliders.length || animate || shade?.n}
		<div class="viz-controls">
			{#each sliders as s (s.name)}
				<Slider label={s.label} min={s.min} max={s.max} step={s.step} unit={s.unit} bind:value={vals[s.name]} />
			{/each}
			{#if animate}
				<button class="viz-btn" type="button" onclick={() => (playing = !playing)}>{playing ? '❚❚ Pause' : '▶ Play'}</button>
				<button class="viz-btn" type="button" onclick={() => (t = 0)} disabled={t === 0}>↺ Reset</button>
			{/if}
			{#if shade?.n}
				<select class="viz-select" bind:value={rule} aria-label="Rectangle height taken at">
					<option value="left">left sums</option>
					<option value="mid">midpoint sums</option>
					<option value="right">right sums</option>
				</select>
			{/if}
		</div>
	{/if}

	{#if animate || tan || shade}
		<div class="viz-readout">
			{#if animate}
				<span class="chip"><b>t</b> {formatNumber(t, 3)}</span>
			{/if}
			{#if tan}
				<span class="chip"><b>at x =</b> {fmt(tan.x0)}</span>
				<span class="chip"><b>y =</b> {fmt(tan.y0)}</span>
				<span class="chip"><b>slope</b> {tan.ok ? fmt(tan.m) : '—'}</span>
			{/if}
			{#if shade}
				<span class="chip"><b>area from {fmt(shade.a)} to {fmt(shade.b)}</b> {fmt(shade.value)}</span>
				{#if shade.n}
					<span class="chip"><b>{shade.n} rectangles</b> {fmt(shade.sum)}</span>
				{/if}
			{/if}
		</div>
	{/if}
</div>

<style>
	.fp-legend {
		display: flex;
		flex-wrap: wrap;
		gap: 0.4rem 1rem;
		font-size: 0.9rem;
		color: var(--text);
	}
	.fp-key {
		display: inline-flex;
		align-items: center;
		gap: 0.35rem;
	}
	.fp-key svg {
		width: 1.4rem;
		height: 0.6rem;
	}
	.fp-error {
		color: var(--bad);
		margin: 0.25rem 0;
		font-size: 0.9rem;
	}
</style>
