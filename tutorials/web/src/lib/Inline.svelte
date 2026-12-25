<!-- Inline text with **bold**, *italic* and `code` (FORMAT.md). Builds real
     elements, never HTML from the content, so lesson text can't inject markup. -->
<script>
	import { inlineRuns } from './progress.js';
	/** @type {{ text: string }} */
	let { text } = $props();
	let runs = $derived(inlineRuns(text ?? ''));
</script>

{#each runs as r, i (i)}{#if r.kind === 'b'}<strong>{r.text}</strong>{:else if r.kind === 'i'}<em>{r.text}</em>{:else if r.kind === 'code'}<code>{r.text}</code>{:else}{r.text}{/if}{/each}
