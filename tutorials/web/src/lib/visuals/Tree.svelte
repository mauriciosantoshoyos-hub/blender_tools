<!-- Things inside things. Click one to read what it is. -->
<script>
	/** @typedef {{ label: string, text?: string, icon?: string, children?: Node[] }} Node */
	/** @type {{ root: Node }} */
	let { root } = $props();
	let picked = $state.raw(/** @type {Node | null} */ (null));
	let shown = $derived(picked ?? root);
</script>

{#snippet branch(/** @type {Node} */ n)}
	<li>
		<button class:on={n === shown} onclick={() => (picked = n)}>{#if n.icon}{n.icon} {/if}{n.label}</button>
		{#if n.children}<ul>{#each n.children as c, i (i)}{@render branch(c)}{/each}</ul>{/if}
	</li>
{/snippet}

<div class="tree">
	<ul class="top">{@render branch(root)}</ul>
	<p aria-live="polite"><b>{shown.label}.</b> {shown.text ?? ''}</p>
</div>

<style>
	.tree { display: grid; grid-template-columns: minmax(12rem, 1fr) minmax(12rem, 1fr); gap: 1rem; align-items: center; }
	ul { list-style: none; margin: 0; padding: 0 0 0 1rem; border-left: 2px solid var(--line); }
	.top { border: 0; padding: 0; }
	li { margin: 0.25rem 0; }
	button { padding: 0.2rem 0.6rem; font-size: 0.92rem; }
	.on { background: var(--accent); border-color: var(--accent); color: #fff; }
	p { margin: 0; }
	@media (max-width: 40rem) { .tree { grid-template-columns: 1fr; } }
</style>
