// Ways through the courses: the picture and group of each course, and paths
// that pick lessons from several courses to reach one goal.
import { lessonKey } from './progress.js';

/** The picture on each course's card (a name in content/figures). @type {Readonly<Record<string, string>>} */
export const COVERS = Object.freeze({
	start: 'hero-studio', projects: 'proj-robot', scenes: 'recipe-day', modeling: 'way-box', modifiers: 'array-stairs',
	'geometry-nodes': 'fence', sculpting: 'way-sculpt', materials: 'rust', lighting: 'gobo-on', rendering: 'eng-cycles',
	rigging: 'rig-controls', animation: 'walk-poses', physics: 'rigid-tower', 'grease-pencil': 'gp-front',
	compositing: 'comp-final', 'video-editing': 'title-good', pipeline: 'ui-assets'
});

/** How the home page groups the courses. @type {readonly { title: string, says: string, ids: readonly string[] }[]} */
export const GROUPS = Object.freeze([
	{ title: 'Begin here', says: 'The ideas everything else rests on, and small things to build.', ids: ['start', 'projects', 'scenes'] },
	{ title: 'Make shapes', says: 'By hand, by rules, by nodes, or like clay.', ids: ['modeling', 'modifiers', 'geometry-nodes', 'sculpting'] },
	{ title: 'Make pictures', says: 'Surface, light, camera, and the engines that put them together.', ids: ['materials', 'lighting', 'rendering'] },
	{ title: 'Make it move', says: 'Skeletons, keys and physics.', ids: ['rigging', 'animation', 'physics'] },
	{ title: 'Draw, finish, share', says: '2D drawing, effects, editing, and getting it out of Blender.', ids: ['grease-pencil', 'compositing', 'video-editing', 'pipeline'] }
]);

/**
 * @typedef {{ id: string, icon: string, title: string, says: string, picture: string, lessons: readonly string[] }} Path
 * @typedef {{ key: string, title: string, course: string, hue: number }} Step
 */

/** Each path lists lessons as "subject/unit/lesson", in order. @type {readonly Path[]} */
export const PATHS = Object.freeze([
	{ id: 'first-week', icon: '🌱', title: 'My first week', says: 'Never opened Blender? One or two lessons a day, ending in your own picture.', picture: 'proj-mug',
		lessons: ['start/big-picture/what-it-is', 'start/interface/editors', 'start/interface/anatomy', 'start/space/moving-around', 'start/space/location-rotation-scale', 'start/data/modes', 'modeling/mesh/parts', 'modeling/editing/core-moves', 'materials/surfaces/principled', 'lighting/light/soft-hard', 'lighting/camera/lens', 'projects/first/mug'] },
	{ id: 'character', icon: '🧍', title: 'Character animator', says: 'From clay to a figure that walks and talks.', picture: 'anim-anticipation',
		lessons: ['sculpting/feel/brushes', 'sculpting/feel/detail', 'sculpting/feel/symmetry-and-forms', 'modeling/good-meshes/topology', 'modeling/good-meshes/retopology', 'rigging/bones/what-a-rig-is', 'rigging/bones/armature', 'rigging/bones/skinning', 'rigging/bones/deform-problems', 'rigging/controls/ik-fk', 'rigging/controls/shape-keys', 'rigging/real-rigs/rigify', 'animation/keys/keyframes', 'animation/keys/curves', 'animation/craft/timing-spacing', 'animation/craft/principles', 'animation/craft/workflow', 'animation/craft/walk', 'animation/faces/talking', 'animation/faces/expressions'] },
	{ id: 'product', icon: '🧴', title: 'Product pictures', says: 'Clean shapes, honest materials, flattering light.', picture: 'proj-product',
		lessons: ['modeling/editing/curves', 'modeling/good-meshes/subdivision', 'modifiers/build/thickness-and-edges', 'materials/surfaces/two-things', 'materials/surfaces/principled', 'materials/surfaces/principled-more', 'lighting/light/soft-hard', 'lighting/light/three-point', 'lighting/camera/lens', 'lighting/camera/focus', 'rendering/engines/cycles', 'rendering/engines/noise', 'rendering/picture/color-management', 'projects/next/product'] },
	{ id: 'games', icon: '🎮', title: 'Game assets', says: 'Light, clean models with detail baked in, ready for an engine.', picture: 'bake-low',
		lessons: ['modeling/mesh/normals', 'modeling/good-meshes/topology', 'modeling/good-meshes/fixing', 'modifiers/build/combine', 'modifiers/data-physics/surface-data', 'materials/uv/what-is-uv', 'materials/uv/unwrap', 'materials/uv/images-tiling', 'materials/uv/baking', 'animation/clips/actions', 'pipeline/exchange/formats', 'pipeline/exchange/games'] },
	{ id: 'motion', icon: '✨', title: 'Motion graphics', says: 'Shapes by rules and movement with snap.', picture: 'nodes-greeble',
		lessons: ['geometry-nodes/basics/a-factory', 'geometry-nodes/basics/fields', 'geometry-nodes/basics/math-you-need', 'geometry-nodes/building/scatter', 'geometry-nodes/building/instances-realize', 'geometry-nodes/building/curves-in-nodes', 'animation/keys/easing', 'animation/keys/curve-modifiers', 'geometry-nodes/power/simulation', 'compositing/picture/filters', 'video-editing/finishing/titles'] },
	{ id: 'cartoon', icon: '✏️', title: '2D animator', says: 'Draw in 3D space, frame by frame or with puppets.', picture: 'gp-puppet',
		lessons: ['grease-pencil/drawing/strokes-in-space', 'grease-pencil/drawing/where-ink-goes', 'grease-pencil/drawing/materials-layers', 'grease-pencil/drawing/brushes-and-editing', 'grease-pencil/animating/frame-by-frame', 'grease-pencil/animating/puppets', 'animation/craft/timing-spacing', 'grease-pencil/animating/effects-and-3d', 'grease-pencil/animating/storyboard', 'video-editing/cutting/the-cut', 'projects/next/cartoon'] },
	{ id: 'effects', icon: '🎬', title: 'Visual effects', says: 'Put things into real footage that were never there.', picture: 'proj-shot',
		lessons: ['compositing/picture/what-is-compositing', 'compositing/picture/alpha', 'compositing/footage/tracking', 'compositing/footage/keying', 'compositing/footage/match', 'physics/how/how-simulation-works', 'physics/fluids/gas', 'physics/solids/rigid-bodies', 'rendering/picture/passes', 'compositing/picture/passes', 'compositing/picture/color-grading', 'projects/next/shot'] },
	{ id: 'worlds', icon: '🏔️', title: 'Landscapes and sets', says: 'Big places from small rules, and the light that sells them.', picture: 'proj-forest',
		lessons: ['start/space/units-and-size', 'scenes/together/collections', 'scenes/together/instances', 'modifiers/deform/bend-by-math', 'geometry-nodes/building/scatter', 'materials/nodes/procedural', 'materials/nodes/layering', 'lighting/light/world', 'lighting/camera/composition', 'rendering/picture/faster', 'projects/next/forest'] }
]);

/**
 * Return PATH's lessons with their titles, skipping any that aren't in LIST.
 * @param {Path} path the path to read
 * @param {readonly import('./progress.js').SubjectOutline[]} list the loaded course outline
 * @returns {Step[]}
 */
export function pathSteps(path, list) {
	const all = new Map(list.flatMap((s) => s.units.flatMap((u) => u.lessons.map((l) => [lessonKey(s.id, u.id, l.id), { title: l.title, course: s.title, hue: s.hue }]))));
	return path.lessons.flatMap((key) => {
		const found = all.get(key);
		return found ? [{ key, ...found }] : [];
	});
}

/**
 * Return the step after lesson KEY in STEPS, or null when it's the last or isn't there.
 * @param {readonly Step[]} steps the path's lessons
 * @param {string} key the lesson being read
 * @returns {Step | null}
 */
export function stepAfter(steps, key) {
	const i = steps.findIndex((s) => s.key === key);
	return i < 0 ? null : (steps[i + 1] ?? null);
}
