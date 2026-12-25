<!-- A picture made in Blender, with numbered spots that explain its parts. -->
<script>
	import { figure } from '#lib/figure.js';
	/** @type {{ src: string, alt?: string, spots?: { x: number, y: number, label: string, text: string }[] }} */
	let { src, alt = '', spots = [] } = $props();
	let open = $state(-1);
</script>

<div class="viz-body">
	<div class="frame">
		<img src={figure(src)} {alt} loading="lazy" />
		{#each spots as s, i (i)}
			<button class="spot" class:on={open === i} style="left: {s.x}%; top: {s.y}%" aria-label={s.label} aria-expanded={open === i} onclick={() => (open = open === i ? -1 : i)}>{i + 1}</button>
		{/each}
	</div>
	{#if spots.length}
		<div class="names">
			{#each spots as s, i (i)}<button class="pill" class:on={open === i} onclick={() => (open = open === i ? -1 : i)}><b>{i + 1}</b> {s.label}</button>{/each}
		</div>
		<p class="say small" aria-live="polite">{open >= 0 ? spots[open].text : 'Click a number to see what it is.'}</p>
	{/if}
</div>

<style>
	.frame { position: relative; }
	img { width: 100%; height: auto; display: block; border-radius: 8px; background: var(--panel-2); }
	.spot { position: absolute; transform: translate(-50%, -50%); width: 1.7rem; height: 1.7rem; padding: 0; border-radius: 50%; border: 2px solid #fff; background: var(--accent); color: #fff; font-weight: 700; font-size: 0.85rem; box-shadow: 0 1px 6px rgb(0 0 0 / 0.5); }
	.spot.on { background: #e8590c; transform: translate(-50%, -50%) scale(1.2); }
	.names { display: flex; flex-wrap: wrap; gap: 0.3rem; }
	.names .on { border-color: #e8590c; }
	.say { margin: 0; min-height: 2.6em; }
</style>
