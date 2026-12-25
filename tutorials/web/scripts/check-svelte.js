// Compile Svelte files to catch syntax and rune mistakes without a full build.
// Usage: node scripts/check-svelte.js FILE.svelte ...  (exits 1 on any error)
import { readFileSync } from 'node:fs';
import { compile } from 'svelte/compiler';

let bad = 0;
for (const f of process.argv.slice(2)) {
	try {
		const r = compile(readFileSync(f, 'utf8'), { filename: f, generate: 'client' });
		for (const w of r.warnings) console.warn(`${f}: warning: ${w.message}`);
	} catch (err) {
		bad++;
		console.error(`${f}: ${/** @type {Error} */ (err).message}`);
	}
}
console.log(`${process.argv.length - 2} file(s), ${bad} error(s)`);
process.exit(bad ? 1 : 0);
