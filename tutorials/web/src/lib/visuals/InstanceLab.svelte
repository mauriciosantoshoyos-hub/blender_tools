<!-- Copies or instances: what each costs in memory. -->
<script>
	import Slider from './Slider.svelte';
	let n = $state(400), faces = $state(20000);
	const bytes = (/** @type {number} */ b) => (b > 1e9 ? `${(b / 1e9).toFixed(1)} GB` : b > 1e6 ? `${(b / 1e6).toFixed(0)} MB` : `${Math.max(1, b / 1e3).toFixed(0)} KB`);
	// About 100 bytes for each face with its points and corners; 200 for one placement.
	let copies = $derived(n * faces * 100), links = $derived(faces * 100 + n * 200);
	const wide = (/** @type {number} */ b) => Math.max(3, Math.min(400, ((Math.log10(b) - 3) / 8) * 400));
</script>

<div class="viz-body">
	<svg class="viz-svg" viewBox="0 0 600 146" role="img" aria-label="Memory used">
		{#each [['Real copies', copies, 'var(--c2)'], ['Instances', links, 'var(--c3)']] as [name, b, c], i (name)}
			<text x="96" y={44 + i * 56} text-anchor="end" font-size="13" font-weight="700">{name}</text><rect x="106" y={24 + i * 56} width={wide(+b)} height="32" rx="6" fill={String(c)} /><text x={114 + wide(+b)} y={45 + i * 56} font-size="14">{bytes(+b)}</text>
		{/each}
		<text class="svg-muted" x="106" y="138">Each step along the bar is ten times more.</text>
	</svg>
	<div class="viz-controls"><Slider label="Trees" min={1} max={20000} step={1} bind:value={n} format={(v) => v.toLocaleString()} /><Slider label="Faces in one tree" min={500} max={200000} step={500} bind:value={faces} format={(v) => v.toLocaleString()} /></div>
</div>
