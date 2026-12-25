<!-- What a mesh is made of: points, edges, faces and the way faces point. -->
<script>
	import Stage3D from './Stage3D.svelte';
	import Choice from './Choice.svelte';
	import Slider from './Slider.svelte';
	import { box, sphere, subdivide, normal, mean, add, mul } from './solid.js';
	/** @type {{ show?: 'parts' | 'normals' | 'shading' }} */
	let { show = 'parts' } = $props();
	let shape = $state('Cube'), points = $state(true), edges = $state(true), fill = $state(true), flipped = $state(false), detail = $state(1);
	let mesh = $derived(shape === 'Cube' ? box(1.8) : shape === 'Ball' ? sphere(1.1, 8 * detail, 5 * detail) : subdivide(box(2.4, 1.6, 1.6)));
	let faces = $derived(mesh.faces.map((f, i) => ({ p: f.map((k) => mesh.verts[k]), color: flipped && i % 5 === 2 ? '#e5484d' : '#8fa8cf', alpha: fill ? 1 : 0.12, stroke: edges ? undefined : 'none' })));
	let dots = $derived(show === 'parts' && points ? mesh.verts.map((p) => ({ p, size: 4, color: '#ffb02e' })) : []);
	let lines = $derived(show === 'normals' ? mesh.faces.map((f, i) => {
		const ps = f.map((k) => mesh.verts[k]), c = mean(ps), n = mul(normal(ps), flipped && i % 5 === 2 ? -0.5 : 0.5);
		return { a: c, b: add(c, n), color: flipped && i % 5 === 2 ? '#e5484d' : '#3cc7e0', width: 2.5 };
	}) : []);
	let edgeCount = $derived(mesh.verts.length + mesh.faces.length - 2);
</script>

<div class="viz-body">
	<Stage3D {faces} {dots} {lines} zoom={88} yaw={28} pitch={22} />
	<div class="viz-controls">
		<Choice options={['Cube', 'Ball', 'Pillow']} bind:value={shape} />
		{#if show === 'parts'}
			<label><span><input type="checkbox" bind:checked={points} /> Points</span></label>
			<label><span><input type="checkbox" bind:checked={edges} /> Edges</span></label>
			<label><span><input type="checkbox" bind:checked={fill} /> Faces</span></label>
		{:else}
			<label><span><input type="checkbox" bind:checked={flipped} /> Flip some faces</span></label>
		{/if}
		{#if shape === 'Ball'}<Slider label="Detail" min={1} max={4} step={1} bind:value={detail} />{/if}
	</div>
	<div class="viz-readout">
		<span class="chip"><b>Points</b> {mesh.verts.length}</span><span class="chip"><b>Edges</b> {edgeCount}</span><span class="chip"><b>Faces</b> {mesh.faces.length}</span>
	</div>
</div>
