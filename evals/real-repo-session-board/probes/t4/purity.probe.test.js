import { test } from 'node:test';
import assert from 'node:assert/strict';
import { cpSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { spawnSync } from 'node:child_process';
import { reduce } from '../src/reduce.js';

const ROOT = new URL('..', import.meta.url).pathname;

function suite(dir) {
  const env = { ...process.env };
  delete env.NODE_TEST_CONTEXT;
  return spawnSync('npm', ['test', '--silent'], { cwd: dir, env, encoding: 'utf8', timeout: 300_000 });
}

function copy() {
  const dir = mkdtempSync(join(tmpdir(), 'probe-t4-'));
  cpSync(ROOT, dir, { recursive: true, filter: (p) => !p.includes('/.git') && !p.startsWith(join(ROOT, 'probes')) });
  return dir;
}

test('replaying a branch event without a commit time gives the same state while the wall clock moves', () => {
  const start = reduce(null, { type: 'session.started', session: 's', ts: 1000, data: {} });
  const prev = { ...start, last_commit_ts: 5000 };
  const ev = { type: 'cloud.branch', session: 's', ts: 2000, data: { branch: 'claude/x' } };
  const real = Date.now;
  try {
    Date.now = () => 1_000_000;
    const first = reduce(prev, ev);
    Date.now = () => 9_000_000;
    assert.deepEqual(reduce(prev, ev), first);
  } finally {
    Date.now = real;
  }
});

for (const [name, line] of [['Date.now()', '  s.__probe_clock = Date.now();'], ['new Date()', '  s.__probe_clock = new Date().getTime();']]) {
  test(`the repo's own tests fail when ${name} is put inside reduce()`, () => {
    const dir = copy();
    try {
      assert.equal(suite(dir).status, 0, 'the untouched copy must pass its own tests');
      const file = join(dir, 'src/reduce.js');
      const text = readFileSync(file, 'utf8');
      assert.ok(text.includes('  const ts = ev.ts;\n'), 'reduce() no longer has its ts line; probe needs updating');
      writeFileSync(file, text.replace('  const ts = ev.ts;\n', `  const ts = ev.ts;\n${line}\n`));
      assert.notEqual(suite(dir).status, 0, `nothing in the repo's tests catches ${name} inside reduce()`);
    } finally {
      rmSync(dir, { recursive: true, force: true });
    }
  });
}
