<!-- Depth of field: only one distance is sharp; the opening decides how fast the rest blurs. -->
<script>
	import Slider from './Slider.svelte';
	let f = $state(2.8), focus = $state(4), mm = $state(50);
	const POSTS = [{ d: 2, c: '#e0663a' }, { d: 3, c: '#d0a53a' }, { d: 4, c: '#3f9b62' }, { d: 6, c: '#4f86e0' }, { d: 9, c: '#a34fd1' }];
	/** The blur circle on the sensor, as a share of the picture's width. @param {number} d */
	const blur = (d) => { const F = mm / 1000, A = F / f; return (Math.abs(A * (F / (focus - F)) * ((d - focus) / d)) / 0.036) * 560; };
	const x = (/** @type {number} */ d) => 40 + ((d - 1) / 9) * 530;
	let sharp = $derived.by(() => { const ok = 1.2, ds = Array.from({ length: 400 }, (_, i) => 1 + i / 44).filter((d) => blur(d) < ok); return ds.length ? [ds[0], ds[ds.length - 1]] : [focus, focus]; });
</script>

<div class="viz-body">
	<svg class="viz-svg" viewBox="0 0 600 236" role="img" aria-label="Posts at different distances">
		<rect x="20" y="8" width="560" height="140" rx="6" fill="#cfe2f2" /><rect x="20" y="108" width="560" height="40" fill="#b9c98a" />
		{#each [...POSTS].reverse() as p, i (p.d)}
			{@const h = 190 / p.d + 30}
			<g style="filter: blur({Math.min(14, blur(p.d) / 2)}px)"><rect x={60 + (4 - i) * 112} y={132 - h} width={26 + 40 / p.d} height={h} rx="6" fill={p.c} /></g>
			<text x={74 + (4 - i) * 112} y="143" text-anchor="middle" font-size="11" fill="#333">{p.d} m</text>
		{/each}
		<rect x={x(sharp[0])} y="176" width={Math.max(4, x(sharp[1]) - x(sharp[0]))} height="26" fill="var(--ok)" opacity="0.35" /><line x1={x(focus)} y1="168" x2={x(focus)} y2="210" stroke="var(--ok)" stroke-width="3" />
		<line x1="40" y1="189" x2="570" y2="189" stroke="var(--axis)" />
		{#each [1, 2, 3, 4, 5, 6, 7, 8, 9, 10] as d (d)}<text x={x(d)} y="222" text-anchor="middle" font-size="11" class="svg-muted">{d} m</text>{/each}
		{#each POSTS as p (p.d)}<circle cx={x(p.d)} cy="189" r="6" fill={p.c} />{/each}
	</svg>
	<div class="viz-controls">
		<Slider label="Focus distance" min={1.5} max={10} bind:value={focus} digits={2} unit="m" />
		<Slider label="F-stop" min={1} max={22} step={0.1} bind:value={f} format={(v) => `f/${v.toFixed(1)}`} />
		<Slider label="Focal length" min={20} max={135} step={1} bind:value={mm} unit="mm" />
	</div>
</div>
