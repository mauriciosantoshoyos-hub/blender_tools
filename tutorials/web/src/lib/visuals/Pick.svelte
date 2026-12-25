<!-- Several versions of one thing: pick one to see it and read what makes it different. -->
<script>
	import { figure } from '#lib/figure.js';
	/** @type {{ items: { src?: string, label: string, text: string }[] }} */
	let { items } = $props();
	let k = $state(0);
	let item = $derived(items[Math.min(k, items.length - 1)]);
</script>

<div class="viz-body">
	{#if item.src}<img src={figure(item.src)} alt={item.label} />{/if}
	<div class="tabs" role="group">
		{#each items as it, i (i)}
			<button class:on={i === k} aria-pressed={i === k} onclick={() => (k = i)}>
				{#if it.src}<img src={figure(it.src)} alt="" loading="lazy" />{/if}<span>{it.label}</span>
			</button>
		{/each}
	</div>
	<p class="say" aria-live="polite"><b>{item.label}.</b> {item.text}</p>
</div>

<style>
	img { width: 100%; height: auto; display: block; border-radius: 8px; }
	.tabs { display: grid; grid-template-columns: repeat(auto-fit, minmax(6.2rem, 1fr)); gap: 0.4rem; }
	.tabs button { padding: 0.25rem; display: grid; gap: 0.25rem; font-size: 0.82rem; align-content: end; }
	.tabs span { padding: 0.1rem 0.2rem; }
	.on { border-color: var(--accent); box-shadow: 0 0 0 1px var(--accent); background: var(--panel-2); }
	.say { margin: 0; min-height: 3.2em; }
</style>
