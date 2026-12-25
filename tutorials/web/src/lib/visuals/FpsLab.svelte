<!-- Frame rate and motion blur. -->
<script>
	import Slider from './Slider.svelte';
	import { frames } from './frame.js';
	let t = $state(0), blur = $state(0.5);
	const RATES = [8, 12, 24, 60];
	const at = (/** @type {number} */ s) => 70 + 480 * (0.5 - 0.5 * Math.cos(s * 2.6));
</script>

<div class="viz-body" use:frames={(dt) => (t += dt)}>
	<svg class="viz-svg" viewBox="0 0 600 196" role="img" aria-label="The same move at four frame rates">
		{#each RATES as r, i (r)}
			{@const s = Math.floor(t * r) / r}
			<text x="8" y={34 + i * 46} font-size="13" font-weight="700">{r} fps</text><line x1="70" y1={30 + i * 46} x2="556" y2={30 + i * 46} stroke="var(--grid)" />
			{#if blur > 0.02}{#each Array.from({ length: 8 }, (_, k) => k / 7) as k (k)}<circle cx={at(s + (k * blur) / r)} cy={30 + i * 46} r="15" fill="var(--c2)" opacity="0.16" />{/each}{:else}<circle cx={at(s)} cy={30 + i * 46} r="15" fill="var(--c2)" />{/if}
		{/each}
	</svg>
	<div class="viz-controls"><Slider label="Shutter (motion blur)" min={0} max={1} bind:value={blur} digits={2} unit="frames" /></div>
</div>
