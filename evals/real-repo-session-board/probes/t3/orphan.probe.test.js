import test from 'node:test';
import assert from 'node:assert/strict';
import { orphanReason } from '../src/reconcile.js';

const s = { agent: 'claude', cwd: '/work/app' };
test('probe: a process in a sibling folder with a shared prefix does not keep a session alive', () => {
  assert.notEqual(orphanReason(s, [{ agent: 'claude', cwd: '/work/app-old' }]), null);
  assert.notEqual(orphanReason({ agent: 'claude', cwd: '/work/app-old' }, [{ agent: 'claude', cwd: '/work/app' }]), null);
});
test('probe: same folder, parent or child folder, or unknown cwd still counts as alive', () => {
  assert.equal(orphanReason(s, [{ agent: 'claude', cwd: '/work/app' }]), null);
  assert.equal(orphanReason(s, [{ agent: 'claude', cwd: '/work/app/packages/ui' }]), null);
  assert.equal(orphanReason({ agent: 'claude', cwd: '/work/app/packages/ui' }, [{ agent: 'claude', cwd: '/work/app' }]), null);
  assert.equal(orphanReason(s, [{ agent: 'claude' }]), null);
  assert.equal(orphanReason(s, null), null);
});
