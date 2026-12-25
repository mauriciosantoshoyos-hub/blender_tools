<!-- Two pictures of the same thing, with a line to drag between them. -->
<script>
	import { figure } from '#lib/figure.js';
	/** @type {{ a: string, b: string, la?: string, lb?: string }} */
	let { a, b, la = 'Before', lb = 'After' } = $props();
	let at = $state(50);
</script>

<div class="viz-body">
	<div class="frame" style="--at: {at}%">
		<img src={figure(b)} alt={lb} loading="lazy" />
		<img class="over" src={figure(a)} alt={la} loading="lazy" />
		<span class="tag left">{la}</span><span class="tag right">{lb}</span>
		<span class="line"></span>
		<input type="range" min="0" max="100" step="0.5" bind:value={at} aria-label="Compare {la} and {lb}" />
	</div>
</div>

<style>
	.frame { position: relative; overflow: hidden; border-radius: 8px; }
	img { width: 100%; height: auto; display: block; }
	.over { position: absolute; inset: 0; height: 100%; clip-path: inset(0 calc(100% - var(--at)) 0 0); }
	.line { position: absolute; top: 0; bottom: 0; left: var(--at); width: 3px; margin-left: -1.5px; background: #fff; box-shadow: 0 0 6px rgb(0 0 0 / 0.6); pointer-events: none; }
	.line::after { content: '⇔'; position: absolute; top: 50%; left: 50%; transform: translate(-50%, -50%); background: #fff; color: #222; border-radius: 99px; padding: 0.1rem 0.45rem; font-weight: 700; }
	.tag { position: absolute; bottom: 0.5rem; padding: 0.1rem 0.55rem; border-radius: 99px; background: rgb(0 0 0 / 0.65); color: #fff; font-size: 0.8rem; pointer-events: none; }
	.left { left: 0.5rem; } .right { right: 0.5rem; }
	input { position: absolute; inset: 0; width: 100%; height: 100%; opacity: 0; cursor: ew-resize; margin: 0; }
	.frame:focus-within .line { background: var(--accent); }
</style>
