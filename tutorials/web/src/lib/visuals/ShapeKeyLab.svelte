<!-- Shape keys: each stores how far points move from the Basis, and the moves add up. -->
<script>
	import Slider from './Slider.svelte';
	let smile = $state(0.6), openm = $state(0), blink = $state(0), brow = $state(0), show = $state(false);
	let mouth = $derived({ w: 46 + smile * 16 - openm * 8, lift: smile * 26, gap: openm * 34 });
	const eye = (/** @type {number} */ s) => 16 * (1 - s) + 1.5;
</script>

<div class="viz-body">
	<svg class="viz-svg" viewBox="0 0 600 270" role="img" aria-label="A face made of shape keys">
		<ellipse cx="300" cy="135" rx={104 + smile * 6} ry={118 + openm * 9} fill="#f0c49c" stroke="#a7734a" stroke-width="3" />
		{#each [-1, 1] as s (s)}
			<ellipse cx={300 + s * 42} cy="108" rx="17" ry={eye(blink)} fill="#fff" stroke="#7a5236" stroke-width="2" />{#if blink < 0.85}<circle cx={300 + s * 42} cy="109" r={Math.min(8, eye(blink))} fill="#3a4a66" />{/if}
			<path d="M{300 + s * 20},{82 - brow * 5 + (brow < 0 ? -brow * 12 : 0)}Q{300 + s * 42},{70 - brow * 20} {300 + s * 66},{84 - brow * 16}" fill="none" stroke="#6b4325" stroke-width="7" stroke-linecap="round" />
			<circle cx={300 + s * 66} cy={150 - smile * 6} r={10 + smile * 9} fill="#e88f7a" opacity={0.25 + smile * 0.3} />
		{/each}
		<path d="M300,122q10,22 -4,26" fill="none" stroke="#a7734a" stroke-width="4" stroke-linecap="round" />
		<path d="M{300 - mouth.w},{188 - mouth.lift}Q300,{188 + mouth.lift * 0.5 - mouth.gap * 0.15} {300 + mouth.w},{188 - mouth.lift}Q300,{190 + mouth.lift * 0.75 + mouth.gap * 1.7} {300 - mouth.w},{188 - mouth.lift}z" fill="#8c2f39" stroke="#7a2a30" stroke-width="4" stroke-linejoin="round" />
		{#if show}{#each [[-46, 188, -16 * smile + 8 * openm, -26 * smile], [46, 188, 16 * smile - 8 * openm, -26 * smile], [0, 190, 0, 14 * smile + 26 * openm], [-42, 70, 0, -20 * brow * 0.8], [42, 70, 0, -20 * brow * 0.8]] as [x, y, dx, dy], i (i)}<circle cx={300 + x} cy={y} r="4" fill="var(--c1)" /><line x1={300 + x} y1={y} x2={300 + x + dx} y2={y + dy} stroke="var(--c1)" stroke-width="3" />{/each}{/if}
	</svg>
	<div class="viz-controls">
		<Slider label="Smile" min={0} max={1} bind:value={smile} digits={2} /><Slider label="Open" min={0} max={1} bind:value={openm} digits={2} /><Slider label="Blink" min={0} max={1} bind:value={blink} digits={2} /><Slider label="Brows" min={-1} max={1} bind:value={brow} digits={2} />
		<label><span><input type="checkbox" bind:checked={show} /> Show the stored moves</span></label>
	</div>
</div>
