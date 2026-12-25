import { test } from 'node:test';
import assert from 'node:assert/strict';
import * as p from './progress.js';

const subject = {
	id: 's', title: 'S', icon: 'S', hue: 1, summary: '',
	tracks: [{ id: 'main', title: 'Main' }, { id: 'b', title: 'Branch', from: 'u1' }],
	units: [
		{ id: 'u1', title: 'U1', track: 'main', stage: 'A', summary: '', lessons: [{ id: 'l1', title: '' }, { id: 'l2', title: '' }] },
		{ id: 'u3', title: 'U3', track: 'b', stage: 'B', summary: '', lessons: [{ id: 'l1', title: '' }] },
		{ id: 'u2', title: 'U2', track: 'main', stage: 'A', summary: '', lessons: [{ id: 'l1', title: '' }] }
	]
};

test('marking, counting and next lesson', () => {
	let s = p.setDone(p.EMPTY, 's/u1/l1', true, 5);
	assert.deepEqual(p.subjectCount(subject, s.done), { done: 1, total: 4 });
	assert.equal(p.nextLesson(subject, s.done)?.lesson.id, 'l2');
	s = p.setDone(s, 's/u1/l2', true, 6);
	s = p.setDone(s, 's/u2/l1', true, 7);
	assert.equal(p.nextLesson(subject, s.done)?.unit.id, 'u3', 'main track first, then branches');
	assert.equal(p.percent(p.subjectCount(subject, s.done, 'main')), 100);
	assert.equal(p.setDone(s, 's/u1/l1', false, 9).done['s/u1/l1'], undefined);
	assert.equal(p.EMPTY.done['s/u1/l1'], undefined, 'inputs are not changed');
});

test('saved progress is read defensively and reset per subject', () => {
	assert.deepEqual(p.parseProgress('not json'), p.EMPTY);
	const s = p.parseProgress(JSON.stringify({ done: { 's/u/l': 1, 't/u/l': 2, bad: 'x' }, last: 's/u/l' }));
	assert.deepEqual(Object.keys(s.done), ['s/u/l', 't/u/l']);
	const r = p.resetProgress(s, 's');
	assert.deepEqual(Object.keys(r.done), ['t/u/l']);
	assert.equal(r.last, '');
});

test('stages group consecutive units', () => {
	const g = p.groupStages(subject.units.filter((u) => u.track === 'main'));
	assert.equal(g.length, 1);
	assert.equal(g[0].units.length, 2);
});

test('inline runs', () => {
	assert.deepEqual(p.inlineRuns('a **b** *c* `d`').map((r) => r.kind), ['text', 'b', 'text', 'i', 'text', 'code']);
	assert.deepEqual(p.inlineRuns('2 * 3 * 4'), [{ kind: 'text', text: '2 * 3 * 4' }]);
});
