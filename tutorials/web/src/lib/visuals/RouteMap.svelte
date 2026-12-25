<!-- The whole craft on one map: how a film or a game asset gets made in Blender. -->
<script>
	/** @typedef {{ id: string, x: number, y: number, name: string, says: string, to: string, hue: number }} Stop */
	/** @type {Stop[]} */
	const STOPS = [
		{ id: 'idea', x: 70, y: 60, name: 'Idea', says: 'Sketch it and time it with Grease Pencil and the video editor.', to: 'grease-pencil', hue: 330 },
		{ id: 'model', x: 220, y: 60, name: 'Model', says: 'Give things a shape: by hand, by modifiers, by sculpting or by nodes.', to: 'modeling', hue: 25 },
		{ id: 'surface', x: 370, y: 60, name: 'Surface', says: 'Unwrap it, then decide how it meets light: materials and textures.', to: 'materials', hue: 280 },
		{ id: 'rig', x: 520, y: 60, name: 'Rig', says: 'Put a skeleton and handles inside, so it can be posed.', to: 'rigging', hue: 200 },
		{ id: 'animate', x: 520, y: 170, name: 'Animate', says: 'Set keys over time and shape what happens in between.', to: 'animation', hue: 150 },
		{ id: 'simulate', x: 370, y: 170, name: 'Simulate', says: 'Let physics move cloth, smoke, water, hair and rubble.', to: 'physics', hue: 185 },
		{ id: 'light', x: 220, y: 170, name: 'Light and film', says: 'Place lamps and a camera. This is where it becomes a picture.', to: 'lighting', hue: 45 },
		{ id: 'render', x: 70, y: 170, name: 'Render', says: 'Work out every pixel with EEVEE or Cycles.', to: 'rendering', hue: 10 },
		{ id: 'composite', x: 70, y: 280, name: 'Composite', says: 'Mix render passes, footage and glow into the final frames.', to: 'compositing', hue: 260 },
		{ id: 'edit', x: 220, y: 280, name: 'Edit', says: 'Put shots and sound in order, and write the movie file.', to: 'video-editing', hue: 100 },
		{ id: 'share', x: 370, y: 280, name: 'Send out', says: 'Export to a game, a printer or another program.', to: 'pipeline', hue: 225 }
	];
	let k = $state(1);
	const line = STOPS.map((s, i) => `${i ? 'L' : 'M'}${s.x},${s.y}`).join('');
</script>

<div class="viz-body">
	<svg class="viz-svg" viewBox="0 0 590 330" role="group" aria-label="The steps of making something in Blender">
		<path d={line} fill="none" stroke="var(--line)" stroke-width="14" stroke-linejoin="round" /><path d={line} fill="none" stroke="var(--accent)" stroke-width="2" stroke-dasharray="3 7" />
		{#each STOPS as s, i (s.id)}
			<g role="button" tabindex="0" aria-label={s.name} aria-pressed={i === k} style="cursor: pointer" onclick={() => (k = i)} onkeydown={(e) => e.key === 'Enter' && (k = i)}>
				<circle cx={s.x} cy={s.y} r={i === k ? 23 : 18} fill="hsl({s.hue} 62% 50%)" stroke={i === k ? 'var(--text)' : 'var(--panel)'} stroke-width="3" /><text x={s.x} y={s.y + 5} text-anchor="middle" fill="#fff" font-weight="800" font-size="14">{i + 1}</text>
				<text x={s.x} y={s.y + 40} text-anchor="middle" font-weight="700" font-size="14" stroke="var(--panel)" stroke-width="5" paint-order="stroke">{s.name}</text>
			</g>
		{/each}
	</svg>
	<p aria-live="polite"><b>{STOPS[k].name}.</b> {STOPS[k].says} <a href="/learn/{STOPS[k].to}">Open this course →</a></p>
</div>

<style>p { margin: 0; min-height: 2.8em; }</style>
