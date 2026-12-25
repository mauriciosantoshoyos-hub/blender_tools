<!-- A driver works out one value from another, so nobody has to animate it. -->
<script>
	import Slider from './Slider.svelte';
	let x = $state(0.5), r = $state(0.4), on = $state(true);
	let turns = $derived(on ? x / r : 0), px = $derived(90 + x * 62);
</script>

<div class="viz-body">
	<svg class="viz-svg" viewBox="0 0 600 180" role="img" aria-label="A cart whose wheels are driven">
		<line x1="20" y1="150" x2="580" y2="150" stroke="var(--axis)" stroke-width="3" />
		{#each Array.from({ length: 9 }, (_, i) => i) as i (i)}<line x1={90 + i * 62} y1="150" x2={90 + i * 62} y2="158" stroke="var(--axis)" /><text class="svg-muted" x={90 + i * 62} y="172" text-anchor="middle">{i} m</text>{/each}
		<rect x={px - 62} y={150 - r * 125 - 34} width="124" height="34" rx="8" fill="var(--c2)" />
		{#each [-38, 38] as w (w)}
			<g transform="translate({px + w} {150 - r * 62}) rotate({(turns * 180) / Math.PI})"><circle r={r * 62} fill="var(--panel-2)" stroke="var(--c1)" stroke-width="5" /><line x1="0" y1="0" x2="0" y2={-r * 62} stroke="var(--c1)" stroke-width="4" /><line x1="0" y1="0" x2={r * 40} y2={r * 40} stroke="var(--c1)" stroke-width="2" /></g>
		{/each}
	</svg>
	<div class="viz-controls">
		<Slider label="Cart X (you move this)" min={0} max={7} bind:value={x} digits={2} unit="m" />
		<Slider label="Wheel radius" min={0.2} max={0.7} bind:value={r} digits={2} unit="m" />
		<label><span><input type="checkbox" bind:checked={on} /> Driver on</span></label>
	</div>
	<div class="viz-readout"><span class="chip"><b>Driver</b> <code>x / radius</code></span><span class="chip"><b>Wheel turn</b> {((turns * 180) / Math.PI).toFixed(0)}°</span></div>
</div>
