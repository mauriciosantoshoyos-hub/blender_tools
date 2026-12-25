<!-- Editing: strips on channels, higher ones win, and a cut you can roll. -->
<script>
	import Slider from './Slider.svelte';
	let play = $state(30), cut = $state(48), slip = $state(0), cross = $state(0), title = $state(true);
	const X = (/** @type {number} */ f) => 60 + f * 4.4;
	let a = $derived({ from: 0, to: cut + cross / 2 }), b = $derived({ from: cut - cross / 2, to: 110 });
	let mix = $derived(play < b.from ? 0 : play >= a.to ? 1 : cross ? (play - b.from) / cross : play >= cut ? 1 : 0);
	let shotA = $derived(play / 110), shotB = $derived((play - cut + slip + 40) / 120);
</script>

<div class="viz-body">
	<svg class="viz-svg" viewBox="0 0 600 270" role="img" aria-label="A timeline and the picture at the playhead">
		<defs><clipPath id="strip"><rect x="190" y="6" width="220" height="122" rx="6" /></clipPath></defs>
		<g clip-path="url(#strip)">
			<g><rect x="190" y="6" width="220" height="122" fill="#a9d0f0" /><rect x="190" y="92" width="220" height="40" fill="#8fb56a" /><circle cx={205 + shotA * 190} cy={78 - Math.abs(Math.sin(shotA * 14)) * 38} r="14" fill="#e0663a" /></g>
			<g opacity={mix}><rect x="190" y="6" width="220" height="122" fill="#2b3350" /><circle cx="370" cy="32" r="13" fill="#f4eecb" /><rect x="190" y="100" width="220" height="30" fill="#1b2136" /><path d="M{200 + shotB * 170},100l14,-52l14,52z" fill="#d6457f" /></g>
			{#if title && play > 12 && play < 40}<rect x="190" y="98" width="220" height="24" fill="#000" opacity="0.5" /><text x="300" y="115" text-anchor="middle" fill="#fff" font-size="14" font-weight="700">A small story</text>{/if}
		</g>
		{#each [0, 1, 2] as c (c)}<rect x="60" y={218 - c * 34} width="530" height="30" fill="var(--panel-2)" /><text class="svg-muted" x="52" y={238 - c * 34} text-anchor="end">{c + 1}</text>{/each}
		<rect x={X(a.from)} y="218" width={X(a.to) - X(a.from)} height="30" rx="4" fill="var(--c1)" /><text x={X(2)} y="238" font-size="12" fill="#fff" font-weight="700">Shot A</text>
		<rect x={X(b.from)} y="184" width={X(b.to) - X(b.from)} height="30" rx="4" fill="var(--c4)" /><text x={X(b.from) + 8} y="204" font-size="12" fill="#fff" font-weight="700">Shot B</text>
		{#if cross}<rect x={X(b.from)} y="184" width={X(a.to) - X(b.from)} height="64" fill="var(--c5)" opacity="0.45" />{/if}
		{#if title}<rect x={X(12)} y="150" width={X(40) - X(12)} height="30" rx="4" fill="var(--c2)" /><text x={X(14)} y="170" font-size="12" fill="#fff" font-weight="700">Title</text>{/if}
		<line x1={X(play)} y1="140" x2={X(play)} y2="254" stroke="var(--accent)" stroke-width="3" /><text x={X(play)} y="267" text-anchor="middle" font-size="12" font-weight="700">{play}</text>
	</svg>
	<div class="viz-controls"><Slider label="Playhead" min={0} max={109} step={1} bind:value={play} /><Slider label="Cut at" min={20} max={90} step={1} bind:value={cut} /><Slider label="Slip shot B" min={-30} max={30} step={1} bind:value={slip} /><Slider label="Crossfade" min={0} max={30} step={2} bind:value={cross} /><label><span><input type="checkbox" bind:checked={title} /> Title on top</span></label></div>
</div>
