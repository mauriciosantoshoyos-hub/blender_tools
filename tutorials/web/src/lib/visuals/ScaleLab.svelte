<!-- Scaling the object or its mesh gives the same size, but not the same result. -->
<script>
	import Stage3D from './Stage3D.svelte';
	import Slider from './Slider.svelte';
	let object = $state(2.4), mesh = $state(1);
	const bevel = 0.18;
	/** A box with cut corners, seen from the front and pushed back. @param {number} w @param {number} cx @param {number} cz the width and height of one corner cut */
	const slab = (w, cx, cz) => {
		const h = 0.6, y = 0.5, outline = [[-w + cx, 0], [w - cx, 0], [w, cz], [w, 2 * h - cz], [w - cx, 2 * h], [-w + cx, 2 * h], [-w, 2 * h - cz], [-w, cz]];
		const at = (/** @type {number[]} */ p, /** @type {number} */ d) => /** @type {[number, number, number]} */ ([p[0], d, p[1]]);
		return [
			{ p: outline.map((p) => at(p, -y)), color: '#e07a3f' }, { p: outline.map((p) => at(p, y)).reverse(), color: '#e07a3f' },
			...outline.map((p, i) => { const q = outline[(i + 1) % 8]; return { p: [at(p, -y), at(p, y), at(q, y), at(q, -y)], color: i % 2 ? '#ffd08a' : '#e07a3f' }; })
		];
	};
	let faces = $derived(slab((mesh * object) / 2, bevel * object, bevel));
</script>

<div class="viz-body">
	<Stage3D {faces} floor={3} zoom={105} target={[0, 0, 0.6]} yaw={18} pitch={14} />
	<div class="viz-controls">
		<Slider label="Object scale X" min={0.5} max={3} bind:value={object} digits={2} />
		<Slider label="Mesh width (Edit Mode)" min={0.6} max={3} bind:value={mesh} digits={2} unit="m" />
		<button class="viz-btn" onclick={() => { mesh = Math.min(3, mesh * object); object = 1; }}>Apply scale</button>
	</div>
	<div class="viz-readout">
		<span class="chip"><b>Size you see</b> {(mesh * object).toFixed(2)} m</span>
		<span class="chip"><b>Bevel asked for</b> {bevel} m</span>
		<span class="chip"><b>Bevel you get, sideways</b> {(bevel * object).toFixed(2)} m</span>
	</div>
</div>
