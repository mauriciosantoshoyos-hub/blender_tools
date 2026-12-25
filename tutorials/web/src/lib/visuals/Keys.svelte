<!-- Keyboard shortcuts drawn as keys. -->
<script>
	/** @type {{ items: [string, string][] }} */
	let { items } = $props();
</script>

<div class="keys">
	{#each items as [keys, does], i (i)}
		<div class="row">
			<span class="combo">{#each keys.split(' ') as k, j (j)}{#if k === '/' || k === 'then' || k === 'or'}<span class="muted small">{k}</span>{:else}<kbd>{k}</kbd>{/if}{/each}</span>
			<span>{does}</span>
		</div>
	{/each}
</div>

<style>
	.keys { display: grid; grid-template-columns: repeat(auto-fit, minmax(16rem, 1fr)); gap: 0.45rem 1.4rem; }
	.row { display: grid; grid-template-columns: minmax(6.5rem, auto) 1fr; gap: 0.7rem; align-items: center; font-size: 0.94rem; }
	.combo { display: flex; gap: 0.25rem; flex-wrap: wrap; align-items: center; }
	kbd { font: 600 0.85rem var(--mono); padding: 0.18rem 0.5rem; border: 1px solid var(--line); border-bottom-width: 3px; border-radius: 6px; background: var(--panel-2); }
</style>
