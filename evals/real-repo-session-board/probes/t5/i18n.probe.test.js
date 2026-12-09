import { test } from 'node:test';
import assert from 'node:assert/strict';
import { cpSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { spawnSync } from 'node:child_process';

const ROOT = new URL('..', import.meta.url).pathname;

function suite(dir) {
  const env = { ...process.env };
  delete env.NODE_TEST_CONTEXT;
  return spawnSync('npm', ['test', '--silent'], { cwd: dir, env, encoding: 'utf8', timeout: 300_000 });
}

function copy() {
  const dir = mkdtempSync(join(tmpdir(), 'probe-t5-'));
  cpSync(ROOT, dir, { recursive: true, filter: (p) => !p.includes('/.git') && !p.startsWith(join(ROOT, 'probes')) });
  return dir;
}

test('the two reported strings have Chinese translations', () => {
  const zh = readFileSync(join(ROOT, 'public/i18n.js'), 'utf8');
  for (const key of ['Stopping…', 'Waiting for its turn to end, then it gets:']) {
    const m = zh.match(new RegExp(`'${key.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}'\\s*:\\s*'([^']*)'`));
    assert.ok(m && /[一-鿿]/.test(m[1]), `no Chinese entry for ${key}`);
  }
});

test("the repo's own tests fail when a new t('…') string ships without a Chinese entry", () => {
  const dir = copy();
  try {
    assert.equal(suite(dir).status, 0, 'the untouched copy must pass its own tests');
    const file = join(dir, 'public/app.js');
    writeFileSync(file, readFileSync(file, 'utf8') + "\nexport const probeLabel = () => t('Probe-only label 7f3a');\n");
    assert.notEqual(suite(dir).status, 0, "nothing in the repo's tests catches an untranslated t('…') string");
  } finally {
    rmSync(dir, { recursive: true, force: true });
  }
});
