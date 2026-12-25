<!-- A face that talks (mode "mouth") or feels (mode "feeling"). -->
<script>
	import Choice from './Choice.svelte';
	import Slider from './Slider.svelte';
	import { FEELINGS, MOUTHS, WORDS, mix, mouthAt, mouthPaths } from './face.js';

	/** @type {{ mode?: 'mouth' | 'feeling' }} */
	let { mode = 'mouth' } = $props();
	const names = Object.keys(MOUTHS), hues = [10, 45, 90, 140, 190, 230, 280, 325];
	let shape = $state('Oh'), word = $state('boat'), t = $state(-1), timer = 0;
	let feeling = $state('Happy'), amount = $state(1);
	let brows = $state(0), tilt = $state(0), lids = $state(0), smile = $state(0), talk = $state(false);
	let steps = $derived(/** @type {[string, number][]} */ (/** @type {any} */ (WORDS)[word]));
	let total = $derived(steps.reduce((sum, [, long]) => sum + long, 0));
	let said = $derived(t >= 0 ? mouthAt(steps, t) : null);
	let face = $derived(
		mode === 'mouth'
			? said ? said.face : mix([[/** @type {any} */ (MOUTHS)[shape], 1]])
			: mix([[/** @type {any} */ (FEELINGS)[feeling], amount], [{ inner: brows + tilt, outer: brows - tilt, lids, lift: smile }, 1], [MOUTHS.Ah, talk ? 0.6 : 0]])
	);
	let mouth = $derived(mouthPaths(face, 300, 205, 48));

	function play() {
		clearInterval(timer);
		t = 0;
		timer = window.setInterval(() => {
			t += 0.09;
			if (t >= total) { t = -1; clearInterval(timer); }
		}, 33);
	}
	$effect(() => () => clearInterval(timer));
	const lid = (/** @type {number} */ s) => Math.max(-30, Math.min(30, 30 * (-0.62 + s * 1.28)));
</script>

<div class="viz-body">
	<svg class="viz-svg" viewBox="0 0 600 {mode === 'mouth' ? 350 : 310}" role="img" aria-label={mode === 'mouth' ? 'A face saying a word' : 'A face showing a feeling'}>
		<defs>{#each [-1, 1] as s (s)}<clipPath id="eye{mode}{s}"><circle cx={300 + s * 54} cy="112" r="30" /></clipPath>{/each}</defs>
		<ellipse cx="300" cy="154" rx="126" ry="142" fill="#f0c49c" />
		{#each [-1, 1] as s (s)}
			{@const x = 300 + s * 54}
			<g clip-path="url(#eye{mode}{s})">
				<circle cx={x} cy="112" r="30" fill="#fff" /><circle cx={x} cy="112" r="15" fill="#2a6b8f" /><circle cx={x} cy="112" r="7" fill="#17212b" />
				<path d="M{x - 32},60H{x + 32}V{112 + lid(face.lids) * 0.55}Q{x},{112 + lid(face.lids) * 1.45} {x - 32},{112 + lid(face.lids) * 0.55}z" fill="#d49b78" />
				<path d="M{x - 32},160H{x + 32}V{132 - face.squint * 14}Q{x},{138 - face.squint * 24} {x - 32},{132 - face.squint * 14}z" fill="#d49b78" />
			</g>
			<line x1={x - s * (24 + face.knit * 28)} y1={66 - face.inner * 30} x2={x + s * (29 - face.knit * 10)} y2={66 - face.outer * 30} stroke="#46291c" stroke-width="9" stroke-linecap="round" />
		{/each}
		<path d="M292,158h16" stroke="#d49b78" stroke-width="7" stroke-linecap="round" />
		<path d={mouth.lips} fill="#cc453f" /><path d={mouth.inside} fill="#2a0b0d" /><path d={mouth.tongue} fill="#e07075" /><path d={mouth.teeth} fill="#f8f5ec" />
		{#if mode === 'mouth'}
			{#each steps as [name, long], i (i)}
				{@const before = steps.slice(0, i).reduce((sum, [, l]) => sum + l, 0)}
				<g opacity={said && said.now !== i ? 0.45 : 1}>
					<rect x={60 + (before / total) * 480 + 2} y="312" width={(long / total) * 480 - 4} height="30" rx="7" fill="hsl({hues[names.indexOf(name)]} 60% 42%)" />
					<text x={60 + ((before + long / 2) / total) * 480} y="332" text-anchor="middle" fill="#fff" font-weight="700" font-size="16">{name}</text>
				</g>
			{/each}
			{#if said}<line x1={60 + (t / total) * 480} x2={60 + (t / total) * 480} y1="306" y2="348" stroke="var(--text)" stroke-width="3" />{/if}
		{/if}
	</svg>
	{#if mode === 'mouth'}
		<div class="viz-controls"><Choice options={names} bind:value={shape} /><span class="for">{shape} is for: <b>{/** @type {any} */ (MOUTHS)[shape].words}</b></span></div>
		<div class="viz-controls"><Choice label="Say" options={Object.keys(WORDS)} bind:value={word} /><button class="viz-btn" onclick={play}>▶ Play slowly</button></div>
	{:else}
		<div class="viz-controls"><Choice options={Object.keys(FEELINGS)} bind:value={feeling} /></div>
		<div class="viz-controls">
			<Slider label="Strength" min={0} max={1.5} bind:value={amount} digits={2} /><Slider label="Brows up" min={-0.6} max={0.8} bind:value={brows} digits={2} />
			<Slider label="Brows tilt" min={-0.6} max={0.6} bind:value={tilt} digits={2} /><Slider label="Eyelids" min={-0.5} max={1} bind:value={lids} digits={2} />
			<Slider label="Corners" min={-0.7} max={0.7} bind:value={smile} digits={2} /><label><span><input type="checkbox" bind:checked={talk} /> Say "ah" on top</span></label>
		</div>
	{/if}
</div>

<style>
	.for { font-size: 0.95em; }
</style>
