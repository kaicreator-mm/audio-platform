import assert from 'node:assert/strict'
import { mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import test from 'node:test'
import { fileURLToPath } from 'node:url'
import {
  assertPublicImports,
  readImportPolicy,
  readLock,
  scanSources,
  verifyArtifactDigest,
  verifyInstalledDeps,
} from '../../scripts/deps/verify-deps.mjs'

const root = fileURLToPath(new URL('../..', import.meta.url))

function withTempDir<T>(prefix: string, action: (dir: string) => T): T {
  const dir = mkdtempSync(join(tmpdir(), `mixstudio-a01-${prefix}-`))
  try {
    return action(dir)
  } finally {
    rmSync(dir, { recursive: true, force: true })
  }
}

function captureError(action: () => unknown): { code: string | undefined; message: string } {
  try {
    action()
  } catch (error) {
    const typed = error as { code?: string; message?: string }
    assert.equal(typeof typed.code, 'string', `expected coded error, got ${String(error)}`)
    return { code: typed.code, message: typed.message ?? '' }
  }
  assert.fail('expected an error')
}

function must<T>(value: T | undefined, label: string): T {
  assert.ok(value, `expected ${label}`)
  return value
}

test('missing installed package fails closed', () => {
  const lock = readLock(root)
  withTempDir('missing', (emptyNodeModules) => {
    const error = captureError(() =>
      verifyInstalledDeps({
        mixstudioRoot: root,
        lock,
        nodeModulesRoot: emptyNodeModules,
      }),
    )
    assert.equal(error.code, 'DEPS_MISSING_PACKAGE')
  })
})

test('wrong artifact digest and missing artifact fail closed', () => {
  const lock = readLock(root)
  const entry = must(lock.packages['@kaicreator/domain-harness'], 'sdk lock entry')
  withTempDir('digest', (dir) => {
    const missing = captureError(() => verifyArtifactDigest(entry, join(dir, 'absent.tgz')))
    assert.equal(missing.code, 'DEPS_MISSING_ARTIFACT')
    const tampered = join(dir, 'tampered.tgz')
    writeFileSync(tampered, Buffer.from('not the pinned sdk tarball'))
    const wrong = captureError(() => verifyArtifactDigest(entry, tampered))
    assert.equal(wrong.code, 'DEPS_DIGEST_MISMATCH')
  })
})

test('fake package claiming the SDK identity fails closed', () => {
  const lock = readLock(root)
  const fixture = JSON.parse(
    readFileSync(join(root, 'tests', 'A01', 'fixtures', 'fake-package.json'), 'utf8'),
  ) as { name: string; files: Record<string, string> }
  withTempDir('fake', (dir) => {
    const packageDir = join(dir, fixture.name)
    for (const [relative, content] of Object.entries(fixture.files)) {
      const target = join(packageDir, relative)
      mkdirSync(join(target, '..'), { recursive: true })
      writeFileSync(target, content)
    }
    const error = captureError(() =>
      verifyInstalledDeps({
        mixstudioRoot: root,
        lock,
        nodeModulesRoot: dir,
        packageNames: ['@kaicreator/domain-harness'],
      }),
    )
    assert.equal(error.code, 'DEPS_FAKE_PACKAGE')
  })
})

test('side-channel public imports and undeclared packages fail closed', () => {
  const lock = readLock(root)
  const policy = readImportPolicy({ mixstudioRoot: root, lock })
  const fixtures = JSON.parse(
    readFileSync(join(root, 'tests', 'A01', 'fixtures', 'negative-imports.json'), 'utf8'),
  ) as {
    cases: Array<{ name: string; expectedCode: string; file: string; source: string }>
  }
  assert.equal(fixtures.cases.length >= 6, true)
  for (const item of fixtures.cases) {
    const violations = scanSources([{ file: item.file, source: item.source }], policy)
    assert.equal(violations.length, 1, item.name)
    assert.equal(violations[0]?.code, item.expectedCode, item.name)
    const error = captureError(() =>
      assertPublicImports([{ file: item.file, source: item.source }], policy),
    )
    assert.equal(error.code, item.expectedCode, item.name)
  }

  // Positive controls: real public entrypoints stay allowed.
  const allowed = [
    "import { StandardWorkflowSession } from '@kaicreator/domain-harness'\nvoid StandardWorkflowSession\n",
    "import { mountMessages } from '@kaicreator/de-ui/messages'\nvoid mountMessages\n",
    "import { planRoutes } from '@kaicreator/de-core/router'\nvoid planRoutes\n",
    "import { JSDOM } from 'jsdom'\nvoid JSDOM\n",
    "import test from 'node:test'\nvoid test\n",
    "import { readLock } from './scripts/deps/verify-deps.mjs'\nvoid readLock\n",
  ]
  for (const [index, source] of allowed.entries()) {
    assert.deepEqual(
      scanSources([{ file: `allowed-${index}.ts`, source }], policy),
      [],
      `allowed case ${index}`,
    )
  }
})
