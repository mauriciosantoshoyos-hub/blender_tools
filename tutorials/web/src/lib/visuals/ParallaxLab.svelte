<!-- Camera tracking: near things slide more than far ones, and that reveals the camera's path. -->
<script>
	import Slider from './Slider.svelte';
	let cam = $state(0), turn = $state(0);
	const MARKS = [{ x: -2.2, d: 3, h: 0.5, c: '#e0663a' }, { x: 0.4, d: 4, h: -0.4, c: '#d0a53a' }, { x: 2.6, d: 6, h: 0.9, c: '#3f9b62' }, { x: -1.4, d: 9, h: 1.5, c: '#4f86e0' }, { x: 3.4, d: 14, h: 2.4, c: '#a34fd1' }];
	const see = (/** @type {typeof MARKS[0]} */ m, /** @type {number} */ c, /** @type {number} */ a) => { const t = (a * Math.PI) / 180, dx = m.x - c, x = dx * Math.cos(t) - m.d * Math.sin(t), d = dx * Math.sin(t) + m.d * Math.cos(t); return { x: 440 + (x / d) * 190, y: 110 - (m.h / d) * 190 }; };
	const top = (/** @type {number} */ x, /** @type {number} */ d) => ({ x: 125 + x * 20, y: 196 - d * 11.5 });
</script>

<div class="viz-body">
	<svg class="viz-svg" viewBox="0 0 600 226" role="img" aria-label="Markers from above and through the camera">
		<defs><clipPath id="plx"><rect x="262" y="20" width="330" height="184" /></clipPath></defs>
		<rect x="4" y="20" width="244" height="184" fill="var(--panel-2)" rx="6" /><rect x="262" y="20" width="330" height="184" fill="#cfe2f2" rx="6" />
		<text class="svg-muted" x="8" y="14">From above</text><text class="svg-muted" x="262" y="14">In the shot, with each marker's trail</text>
		{#each MARKS as m (m.d)}{@const p = top(m.x, m.d)}<line x1={top(cam, 0).x} y1={top(cam, 0).y} x2={p.x} y2={p.y} stroke={m.c} opacity="0.45" /><circle cx={p.x} cy={p.y} r="7" fill={m.c} />{/each}
		<g transform="translate({top(cam, 0).x} {top(cam, 0).y}) rotate({turn})"><rect x="-8" y="-5" width="16" height="12" rx="2" fill="var(--text)" /><path d="M-5,-5l-4,-8h18l-4,8z" fill="var(--text)" /></g>
		<g clip-path="url(#plx)">{#each MARKS as m (m.d)}{@const a = see(m, 0, 0)}{@const b = see(m, cam, turn)}<line x1={a.x} y1={a.y} x2={b.x} y2={b.y} stroke={m.c} stroke-width="3" /><circle cx={a.x} cy={a.y} r="4" fill="none" stroke={m.c} /><rect x={b.x - 9} y={b.y - 9} width="18" height="18" fill="none" stroke={m.c} stroke-width="3" /><circle cx={b.x} cy={b.y} r="3" fill={m.c} />{/each}</g>
	</svg>
	<div class="viz-controls"><Slider label="Slide the camera" min={-2} max={2} bind:value={cam} digits={2} unit="m" /><Slider label="Turn the camera" min={-20} max={20} bind:value={turn} digits={2} unit="°" /></div>
	<p class="small" style="margin: 0">{Math.abs(turn) > 0.5 && Math.abs(cam) < 0.1 ? 'Only turning: every trail is about the same length, so nothing says how far away things are.' : Math.abs(cam) >= 0.1 ? 'Sliding: near markers have long trails, far ones short. That difference is depth.' : 'Slide it first, then try only turning.'}</p>
</div>
