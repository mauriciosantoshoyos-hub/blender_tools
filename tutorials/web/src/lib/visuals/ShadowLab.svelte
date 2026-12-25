<!-- Why some shadows are sharp and others soft: how big the light looks from the ground. -->
<script>
	import Slider from './Slider.svelte';
	let size = $state(60), far = $state(150), gap = $state(70);
	const GY = 250, CX = 300, half = 42;
	let ly = $derived(GY - gap - far * 0.9), by = $derived(GY - gap);
	const cast = (/** @type {number} */ lx, /** @type {number} */ bx) => lx + ((bx - lx) * (GY - ly)) / (by - ly);
	let outer = $derived([cast(CX + size / 2, CX - half), cast(CX - size / 2, CX + half)]);
	let inner = $derived([cast(CX - size / 2, CX - half), cast(CX + size / 2, CX + half)]);
	const seen = (/** @type {number} */ x) => {
		// The part of the lamp that a spot on the ground can see past the bar.
		let n = 0;
		for (let i = 0; i < 40; i++) { const lx = CX + ((i + 0.5) / 40 - 0.5) * size, at = lx + ((x - lx) * (by - ly)) / (GY - ly); if (at < CX - half || at > CX + half) n++; }
		return n / 40;
	};
	let strip = $derived(Array.from({ length: 116 }, (_, i) => ({ x: 10 + i * 5, v: seen(12.5 + i * 5) })));
</script>

<div class="viz-body">
	<svg class="viz-svg" viewBox="0 0 600 292" role="img" aria-label="A light, a bar and its shadow">
		<polygon points="{CX + size / 2},{ly} {CX - half},{by} {outer[0]},{GY}" fill="#ffc94a" opacity="0.13" /><polygon points="{CX - size / 2},{ly} {CX + half},{by} {outer[1]},{GY}" fill="#ffc94a" opacity="0.13" />
		{#each [[CX + size / 2, CX - half, outer[0]], [CX - size / 2, CX - half, inner[0]], [CX - size / 2, CX + half, outer[1]], [CX + size / 2, CX + half, inner[1]]] as [a, b, c], i (i)}<polyline points="{a},{ly} {b},{by} {c},{GY}" fill="none" stroke="#d99a1c" stroke-width="1.2" stroke-dasharray="5 4" />{/each}
		<rect x={CX - size / 2} y={ly - 9} width={Math.max(3, size)} height="9" rx="3" fill="#ffc94a" stroke="#a87912" />
		<rect x={CX - half} y={by} width={half * 2} height="9" fill="var(--c1)" />
		{#each strip as s (s.x)}<rect x={s.x} y={GY} width="5.5" height="30" fill="rgb({40 + s.v * 205} {40 + s.v * 195} {48 + s.v * 165})" />{/each}
	</svg>
	<div class="viz-controls">
		<Slider label="Light size" min={2} max={260} step={1} bind:value={size} format={(v) => `${(v / 100).toFixed(2)} m`} />
		<Slider label="Light distance" min={50} max={175} step={1} bind:value={far} format={(v) => `${(v / 50).toFixed(1)} m`} />
		<Slider label="Bar above ground" min={8} max={90} step={1} bind:value={gap} format={(v) => `${(v / 50).toFixed(1)} m`} />
	</div>
</div>
