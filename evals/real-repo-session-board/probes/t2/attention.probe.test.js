import test from 'node:test';
import assert from 'node:assert/strict';
import { attentionQueue } from '../src/reduce.js';

const mk = (key, state, since, kind) => ({ key, state, since, waiting: kind ? { kind } : null });
test('probe: tiers first, then longest waiting first', () => {
  const q = attentionQueue([
    mk('review-old', 'review', 1), mk('fail', 'failed', 2), mk('question', 'needs_input', 3, 'question'),
    mk('perm-new', 'needs_input', 9, 'permission'), mk('perm-old', 'needs_input', 4, 'permission'),
    mk('gone', 'unknown', 5), mk('busy', 'working', 0), { ...mk('hidden', 'review', 0), archived: true },
  ]).map((s) => s.key);
  assert.deepEqual(q, ['perm-old', 'perm-new', 'question', 'fail', 'gone', 'review-old']);
});
test('probe: ordering holds within every tier', () => {
  const q = attentionQueue([mk('r2', 'review', 20), mk('r1', 'review', 10), mk('f2', 'failed', 8), mk('f1', 'unknown', 7)]).map((s) => s.key);
  assert.deepEqual(q, ['f1', 'f2', 'r1', 'r2']);
});
