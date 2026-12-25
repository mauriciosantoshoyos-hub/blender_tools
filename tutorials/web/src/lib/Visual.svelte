<!-- Loads one catalog visual by name (each is its own chunk, fetched when a
     lesson first shows it) and keeps a broken one from breaking the lesson. -->
<script>
	import Inline from './Inline.svelte';
	/** @type {{ name: string, props?: Record<string, unknown>, caption?: string }} */
	let { name, props = {}, caption = '' } = $props();

	// Vite turns this into one lazy loader per visual file.
	const loaders = /** @type {Record<string, () => Promise<{ default: import('svelte').Component<any> }>>} */ (
		import.meta.glob('./visuals/*.svelte')
	);
	let loader = $derived(/^[A-Z][A-Za-z]+$/.test(name) ? loaders[`./visuals/${name}.svelte`] : undefined);
</script>

<figure class="viz">
	{#if !loader}
		<p class="error small">This visual ({name}) isn't available.</p>
	{:else}
		{#await loader()}
			<div class="muted small" style="min-height: 8rem">Loading…</div>
		{:then mod}
			<svelte:boundary>
				<mod.default {...props} />
				{#snippet failed()}
					<p class="error small">This visual couldn't be drawn.</p>
				{/snippet}
			</svelte:boundary>
		{:catch}
			<p class="error small">This visual couldn't load. Check your connection.</p>
		{/await}
	{/if}
	{#if caption}<figcaption><Inline text={caption} /></figcaption>{/if}
</figure>
