<!-- Parenting: a child lives in its parent's space. -->
<script>
	import Stage3D from './Stage3D.svelte';
	import Slider from './Slider.svelte';
	import { box, mapVerts, add, turn } from './solid.js';
	let base = $state(20), arm = $state(-30), hand = $state(40), slide = $state(0);
	const face = (/** @type {import('./solid.js').Mesh} */ m, /** @type {string} */ color) => m.faces.map((f) => ({ p: f.map((i) => m.verts[i]), color }));
	/** @typedef {(p: import('./solid.js').V3) => import('./solid.js').V3} Move */
	let parts = $derived.by(() => {
		/** @type {Move} */ const inBase = (p) => add(turn(p, 'z', base), [slide, 0, 0]);
		/** @type {Move} */ const inArm = (p) => inBase(add(turn(p, 'y', arm), [0, 0, 0.5]));
		/** @type {Move} */ const inHand = (p) => inArm(add(turn(p, 'y', hand), [0, 0, 1.7]));
		return {
			faces: [
				...face(mapVerts(box(1.4, 1.4, 0.5), (p) => inBase(add(p, [0, 0, 0.25]))), '#4f86e0'),
				...face(mapVerts(box(0.4, 0.4, 1.7), (p) => inArm(add(p, [0, 0, 0.85]))), '#e07a3f'),
				...face(mapVerts(box(1.1, 0.34, 0.34), (p) => inHand(add(p, [0.45, 0, 0]))), '#4fae72')
			],
			dots: [{ p: inBase([0, 0, 0.5]), top: true, color: '#ffb02e' }, { p: inArm([0, 0, 1.7]), top: true, color: '#ffb02e' }],
		};
	});
</script>

<div class="viz-body">
	<Stage3D {...parts} floor={4} axes zoom={80} target={[0, 0, 1]} yaw={-25} pitch={18} />
	<div class="viz-controls">
		<Slider label="Blue base, slide" min={-2} max={2} bind:value={slide} digits={2} />
		<Slider label="Blue base, turn" min={-180} max={180} step={1} bind:value={base} unit="°" />
		<Slider label="Orange arm, lean" min={-80} max={80} step={1} bind:value={arm} unit="°" />
		<Slider label="Green hand, tilt" min={-120} max={120} step={1} bind:value={hand} unit="°" />
	</div>
</div>
