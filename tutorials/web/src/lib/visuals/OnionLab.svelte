<!-- Onion skins: faint copies of the drawings before and after. -->
<script>
	import Slider from './Slider.svelte';
	let k = $state(4), before = $state(2), after = $state(2);
	const N = 12, all = Array.from({ length: N }, (_, i) => i);
	/** A little figure hopping along. @param {number} i */
	const pose = (i) => { const u = i / (N - 1), hop = Math.abs(Math.sin(u * Math.PI * 2)), x = 50 + u * 500, y = 178 - hop * 66, s = Math.sin(u * Math.PI * 4) * 16; return { head: [x, y - 72], hip: [x - 4, y - 26], neck: [x, y - 56], l: [x - 12 - s, y + (hop < 0.2 ? 6 : 2)], r: [x + 12 + s, y + (hop < 0.2 ? 6 : 0)], al: [x - 22, y - 44 - hop * 28], ar: [x + 22, y - 44 - hop * 28] }; };
	const color = (/** @type {number} */ i) => (i === k ? 'var(--text)' : i < k ? '#3fae5a' : '#4a7df0');
</script>

{#snippet figure(/** @type {number} */ i, /** @type {number} */ alpha)}
	{@const p = pose(i)}
	<g stroke={color(i)} stroke-width="5" stroke-linecap="round" fill="none" opacity={alpha}><circle cx={p.head[0]} cy={p.head[1]} r="13" />{#each [[p.neck, p.hip], [p.hip, p.l], [p.hip, p.r], [p.neck, p.al], [p.neck, p.ar]] as [a, b], j (j)}<line x1={a[0]} y1={a[1]} x2={b[0]} y2={b[1]} />{/each}</g>
{/snippet}

<div class="viz-body">
	<svg class="viz-svg" viewBox="0 0 600 206" role="img" aria-label="Drawing {k + 1} with its neighbours">
		<line x1="20" y1="190" x2="580" y2="190" stroke="var(--axis)" />
		{#each all as i (i)}{#if i !== k && i >= k - before && i <= k + after}{@render figure(i, 0.55 / Math.abs(i - k))}{/if}{/each}{@render figure(k, 1)}
	</svg>
	<div class="viz-controls"><Slider label="Drawing" min={0} max={N - 1} step={1} bind:value={k} format={(v) => String(v + 1)} /><Slider label="Before (green)" min={0} max={4} step={1} bind:value={before} /><Slider label="After (blue)" min={0} max={4} step={1} bind:value={after} /></div>
</div>
