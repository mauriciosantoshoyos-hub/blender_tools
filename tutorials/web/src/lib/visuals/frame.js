// Animation for visuals: runs only while the element can be seen, so a page
// full of moving pictures doesn't keep the computer busy.

/**
 * Call STEP on every frame while NODE is on screen.
 * @param {HTMLElement | SVGElement} node
 * @param {(seconds: number) => void} step gets the time since the last frame, at most 1/20 s
 */
export function frames(node, step) {
	let id = 0, last = 0;
	const tick = (/** @type {number} */ now) => {
		step(Math.min(0.05, (now - last) / 1000));
		last = now;
		id = requestAnimationFrame(tick);
	};
	const seen = new IntersectionObserver(([e]) => {
		cancelAnimationFrame(id);
		if (e.isIntersecting) { last = performance.now(); id = requestAnimationFrame(tick); }
	});
	seen.observe(node);
	return { update: (/** @type {typeof step} */ next) => (step = next), destroy: () => { seen.disconnect(); cancelAnimationFrame(id); } };
}

/**
 * Fill a canvas pixel by pixel.
 * @param {HTMLCanvasElement | undefined} canvas
 * @param {(x: number, y: number, w: number, h: number) => number[]} color gets a pixel, returns red, green and blue from 0 to 1
 */
export function paint(canvas, color) {
	const g = canvas?.getContext('2d');
	if (!canvas || !g) return;
	const { width: w, height: h } = canvas, img = g.createImageData(w, h);
	for (let y = 0, i = 0; y < h; y++) for (let x = 0; x < w; x++, i += 4) {
		const c = color(x, y, w, h);
		img.data[i] = c[0] * 255; img.data[i + 1] = c[1] * 255; img.data[i + 2] = c[2] * 255; img.data[i + 3] = 255;
	}
	g.putImageData(img, 0, 0);
}

/** Repeatable random numbers. @param {number} seed @returns {() => number} each call gives the next, 0 to 1 */
export function dice(seed) {
	let s = (seed * 2654435761) >>> 0 || 1;
	return () => { s ^= s << 13; s >>>= 0; s ^= s >>> 17; s ^= s << 5; s >>>= 0; return s / 4294967296; };
}
