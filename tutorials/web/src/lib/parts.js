// The list of everything in Blender (content/parts.json), and searching it.

/**
 * @typedef {[name: string, text: string, lesson: string]} Part
 * @typedef {{ id: string, title: string, note: string, items: Part[] }} PartGroup
 */

/**
 * Return GROUPS with only the parts that contain every word of QUERY. Parts
 * whose name matches come before parts where only the text does.
 * @param {readonly PartGroup[]} groups all groups
 * @param {string} query what was typed; empty returns everything
 * @returns {PartGroup[]}
 */
export function findParts(groups, query) {
	const words = query.toLowerCase().split(/\s+/).filter(Boolean);
	if (!words.length) return [...groups];
	const has = (/** @type {string} */ text) => { const t = text.toLowerCase(); return words.every((w) => t.includes(w)); };
	return groups
		.map((g) => ({ ...g, items: [...g.items.filter((i) => has(i[0])), ...g.items.filter((i) => !has(i[0]) && has(i[0] + ' ' + i[1]))] }))
		.filter((g) => g.items.length);
}
