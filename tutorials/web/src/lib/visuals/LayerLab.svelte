<!-- Animation layers: a walk with a wave added on top, like NLA strips. -->
<script>
	import Slider from './Slider.svelte';
	import Choice from './Choice.svelte';
	import { frames } from './frame.js';
	let walk = $state(1), wave = $state(1), way = $state('Replace arm'), t = $state(0);
	let u = $derived(t % 6), on = $derived(Math.max(0, Math.min(1, Math.min((u - 1.8) / 0.5, (4.8 - u) / 0.5))) * wave);
	let s = $derived(Math.sin(t * 5) * walk), arm = $derived.by(() => { const swing = s * 28, hi = -140 + Math.sin(t * 9) * 18; return way === 'Replace arm' ? swing + (hi - swing) * on : swing + hi * on; });
	const limb = (/** @type {number} */ x, /** @type {number} */ y, /** @type {number} */ a, /** @type {number} */ l) => { const r = (a * Math.PI) / 180; return [x, y, x + Math.sin(r) * l, y + Math.cos(r) * l]; };
	let y = $derived(62 + Math.abs(s) * 5);
	const X = (/** @type {number} */ q) => 240 + q * 57;
</script>

<div class="viz-body" use:frames={(dt) => (t += dt)}>
	<svg class="viz-svg" viewBox="0 0 600 210" role="img" aria-label="A walking figure and its strips">
		<line x1="10" y1="186" x2="215" y2="186" stroke="var(--axis)" stroke-width="2" />
		<g stroke="var(--c1)" stroke-width="11" stroke-linecap="round"><line x1="112" y1={y + 12} x2="112" y2={y + 62} />{#each [limb(112, y + 62, s * 30, 58), limb(112, y + 62, -s * 30, 58), limb(112, y + 18, -s * 28, 46)] as [a, b, c, d], i (i)}<line x1={a} y1={b} x2={c} y2={d} opacity={i === 1 ? 0.6 : 1} />{/each}</g>
		{#each [limb(112, y + 18, arm, 46)] as [a, b, c, d] (0)}<line x1={a} y1={b} x2={c} y2={d} stroke="var(--c2)" stroke-width="11" stroke-linecap="round" />{/each}<circle cx="112" cy={y - 8} r="17" fill="var(--c1)" />
		<text class="svg-muted" x="240" y="44">Track 2</text><rect x={X(1.8)} y="52" width={X(4.8) - X(1.8)} height="34" rx="5" fill="var(--c2)" opacity={0.25 + 0.75 * wave} /><text x={X(1.8) + 10} y="74" font-size="13" fill="#fff" font-weight="700">Wave</text>
		<text class="svg-muted" x="240" y="112">Track 1</text><rect x={X(0)} y="120" width={X(6) - X(0)} height="34" rx="5" fill="var(--c1)" opacity={0.25 + 0.75 * walk} />{#each [1, 2, 3, 4] as i (i)}<line x1={X(i * 1.256)} y1="120" x2={X(i * 1.256)} y2="154" stroke="#fff" opacity="0.6" />{/each}<text x={X(0) + 10} y="142" font-size="13" fill="#fff" font-weight="700">Walk, repeated</text>
		<line x1={X(u)} y1="46" x2={X(u)} y2="166" stroke="var(--accent)" stroke-width="3" />
	</svg>
	<div class="viz-controls"><Slider label="Walk influence" min={0} max={1} bind:value={walk} digits={2} /><Slider label="Wave influence" min={0} max={1} bind:value={wave} digits={2} /><Choice options={['Replace arm', 'Add to arm']} bind:value={way} /></div>
</div>
