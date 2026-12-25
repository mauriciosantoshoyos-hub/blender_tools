<!-- A row of buttons to pick one from. Not in the catalog: other visuals use it. -->
<script>
	/** @type {{ options: (string | [any, string])[], value: any, label?: string }} */
	let { options, value = $bindable(), label = '' } = $props();
	let pairs = $derived(options.map((o) => (Array.isArray(o) ? o : [o, o])));
</script>

<span class="choice-row" role="group" aria-label={label || undefined}>
	{#if label}<span class="slider-label small">{label}</span>{/if}
	{#each pairs as [v, text] (v)}<button class="viz-btn" class:on={v === value} aria-pressed={v === value} onclick={() => (value = v)}>{text}</button>{/each}
</span>

<style>
	.choice-row { display: inline-flex; flex-wrap: wrap; gap: 0.3rem; align-items: center; }
	.on { background: var(--accent); border-color: var(--accent); color: #fff; }
</style>
