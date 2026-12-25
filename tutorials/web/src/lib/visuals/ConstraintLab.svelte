<!-- Constraints: the blue shape takes something from the orange one, by as much as Influence says. -->
<script>
	import Choice from './Choice.svelte';
	import Slider from './Slider.svelte';
	import { frames } from './frame.js';
	let kind = $state('Copy Location'), influence = $state(1), t = $state(0), going = $state(true);
	const HOME = { x: 420, y: 175, a: 0, s: 1 };
	let target = $derived({ x: 300 + 200 * Math.sin(t * 0.8), y: 115 + 60 * Math.sin(t * 1.6), a: Math.sin(t) * 80, s: 1 + 0.5 * Math.sin(t * 1.2) });
	let full = $derived.by(() => {
		const to = Math.atan2(target.y - HOME.y, target.x - HOME.x), deg = (to * 180) / Math.PI, d = Math.hypot(target.x - HOME.x, target.y - HOME.y);
		switch (kind) {
			case 'Copy Location': return { ...HOME, x: target.x, y: target.y };
			case 'Copy Rotation': return { ...HOME, a: target.a };
			case 'Copy Scale': return { ...HOME, s: target.s };
			case 'Track To': return { ...HOME, a: deg > 90 ? deg - 360 : deg };
			case 'Limit Distance': { const k = Math.max(0, d - 90); return { ...HOME, x: HOME.x + Math.cos(to) * k, y: HOME.y + Math.sin(to) * k }; }
			case 'Stretch To': return { ...HOME, a: deg > 90 ? deg - 360 : deg, s: d / 60 };
			default: return { x: target.x + 90 * Math.cos((target.a * Math.PI) / 180), y: target.y + 90 * Math.sin((target.a * Math.PI) / 180), a: target.a, s: target.s };
		}
	});
	let me = $derived({ x: HOME.x + (full.x - HOME.x) * influence, y: HOME.y + (full.y - HOME.y) * influence, a: HOME.a + (full.a - HOME.a) * influence, s: HOME.s + (full.s - HOME.s) * influence });
	const SAY = /** @type {Record<string, string>} */ ({ 'Copy Location': 'Goes where the target goes, keeping its own turn.', 'Copy Rotation': 'Stays put, but turns with the target.', 'Copy Scale': 'Grows and shrinks with the target.', 'Track To': 'Stays put and points at the target. Used for eyes and cameras.', 'Limit Distance': 'A leash: free inside the circle, dragged at its edge.', 'Stretch To': 'Points at the target and reaches it, like a piston.', 'Child Of': 'Behaves like a child, and can be switched on and off. Used for picking things up.' });
</script>

<div class="viz-body" use:frames={(dt) => { if (going) t += dt; }}>
	<svg class="viz-svg" viewBox="0 0 600 260" role="img" aria-label={kind}>
		<path d={Array.from({ length: 101 }, (_, i) => { const q = (i / 100) * 2.5 * Math.PI; return `${i ? 'L' : 'M'}${300 + 200 * Math.sin(q * 0.8)},${115 + 60 * Math.sin(q * 1.6)}`; }).join('')} fill="none" stroke="var(--grid)" stroke-width="2" />
		{#if kind === 'Limit Distance'}<circle cx={me.x} cy={me.y} r="90" fill="none" stroke="var(--c1)" stroke-dasharray="5 5" />{/if}
		<g transform="translate({HOME.x} {HOME.y})" opacity="0.25"><path d="M-26,-20h34l22,20l-22,20h-34z" fill="none" stroke="var(--c1)" stroke-width="2" /></g>
		<g transform="translate({me.x} {me.y}) rotate({me.a}) scale({me.s} {kind === 'Stretch To' ? 1 / Math.sqrt(Math.max(0.3, me.s)) : me.s})"><path d="M-26,-20h34l22,20l-22,20h-34z" fill="var(--c1)" /></g>
		<g transform="translate({target.x} {target.y}) rotate({target.a}) scale({target.s})"><rect x="-17" y="-17" width="34" height="34" rx="6" fill="var(--c2)" /><line x1="0" y1="0" x2="17" y2="0" stroke="#fff" stroke-width="3" /></g>
	</svg>
	<div class="viz-controls"><Choice options={Object.keys(SAY)} bind:value={kind} /><Slider label="Influence" min={0} max={1} bind:value={influence} digits={2} /><button class="viz-btn" onclick={() => (going = !going)}>{going ? 'Pause' : 'Play'}</button></div>
	<p class="small" style="margin: 0">{SAY[kind]}</p>
</div>
