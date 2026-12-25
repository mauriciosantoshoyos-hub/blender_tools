<!-- Steps joined by arrows. Click one to read what happens there. -->
<script>
	/** @type {{ steps: { label: string, text: string, icon?: string }[], loop?: boolean }} */
	let { steps, loop = false } = $props();
	let k = $state(0);
</script>

<div class="viz-body">
	<ol>
		{#each steps as s, i (i)}
			<li><button class:on={i === k} aria-pressed={i === k} onclick={() => (k = i)}>{#if s.icon}<span class="icon">{s.icon}</span>{/if}{s.label}</button>{#if i < steps.length - 1 || loop}<span class="arrow" aria-hidden="true">{i < steps.length - 1 ? '→' : '↺'}</span>{/if}</li>
		{/each}
	</ol>
	<p aria-live="polite"><b>{steps[k].label}.</b> {steps[k].text}</p>
</div>

<style>
	ol { list-style: none; margin: 0; padding: 0; display: flex; flex-wrap: wrap; gap: 0.35rem; }
	li { display: flex; align-items: center; gap: 0.35rem; margin: 0; }
	button { display: flex; align-items: center; gap: 0.4rem; font-weight: 600; font-size: 0.92rem; }
	.icon { font-size: 1.15rem; }
	.arrow { color: var(--muted); font-weight: 700; }
	.on { background: var(--accent); border-color: var(--accent); color: #fff; }
	p { margin: 0; min-height: 3.2em; }
</style>
