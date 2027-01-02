import assert from 'node:assert/strict'
import { spawnSync } from 'node:child_process'
import { existsSync, readFileSync, readdirSync } from 'node:fs'
import { dirname, join, relative } from 'node:path'
import test from 'node:test'
import { fileURLToPath } from 'node:url'
import {
  readImportPolicy,
  readLock,
  scanSources,
  validateLockShape,
  verifyInstalledDeps,
} from '../../scripts/deps/verify-deps.mjs'
import type { DepsLockPackage } from '../../scripts/deps/verify-deps.mjs'

const root = fileURLToPath(new URL('../..', import.meta.url))

const WORKSPACES: Record<string, string> = {
  'packages/ports': '@mixstudio/ports',
  'packages/composition': '@mixstudio/composition',
  'packages/elements': '@mixstudio/elements',
  'packages/knowledge': '@mixstudio/knowledge',
  'packages/io': '@mixstudio/io',
  'packages/providers': '@mixstudio/providers',
  'packages/domain': '@mixstudio/domain',
  'packages/impact': '@mixstudio/impact',
  'packages/quality': '@mixstudio/quality',
  'apps/host': '@mixstudio/host',
  'apps/web': '@mixstudio/web',
}

interface RootManifest {
  private?: boolean
  type?: string
  workspaces?: string[]
  dependencies?: Record<string, string>
  devDependencies?: Record<string, string>
  optionalDependencies?: Record<string, string>
}

interface WorkspaceManifest {
  name?: string
  version?: string
  private?: boolean
  type?: string
  exports?: unknown
  dependencies?: Record<string, string>
  devDependencies?: Record<string, string>
}

interface LockEntry {
  name?: string
  version?: string
  resolved?: string
  link?: boolean
  integrity?: string
}

interface PackageLock {
  lockfileVersion?: number
  packages?: Record<string, LockEntry>
}

interface NpmNode {
  version?: string
  resolved?: string
  missing?: boolean
  invalid?: boolean
  dependencies?: Record<string, NpmNode>
}

function readJson<T>(path: string): T {
  return JSON.parse(readFileSync(path, 'utf8')) as T
}

function must<T>(value: T | undefined, label: string): T {
  assert.ok(value, `expected ${label}`)
  return value
}

function findNpmCli(): string | undefined {
  const candidates = [
    process.env.npm_execpath,
    join(dirname(process.execPath), 'node_modules', 'npm', 'bin', 'npm-cli.js'),
    join(dirname(process.execPath), '..', 'lib', 'node_modules', 'npm', 'bin', 'npm-cli.js'),
    join(dirname(process.execPath), '..', 'node_modules', 'npm', 'bin', 'npm-cli.js'),
  ].filter((value): value is string => typeof value === 'string' && value.length > 0)
  return candidates.find((candidate) => existsSync(candidate))
}

function walkSourceFiles(dir: string, out: string[] = []): string[] {
  for (const entry of readdirSync(dir, { withFileTypes: true })) {
    const next = join(dir, entry.name)
    if (entry.isDirectory()) {
      if (entry.name === 'node_modules' || entry.name === 'artifacts' || entry.name === 'fixtures') {
        continue
      }
      walkSourceFiles(next, out)
    } else if (/\.(?:ts|mts|js|mjs)$/u.test(entry.name)) {
      out.push(next)
    }
  }
  return out
}

const EXACT_SPEC = /^(?:\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?|file:scripts\/deps\/artifacts\/[0-9A-Za-z@._-]+\.tgz)$/u

test('all 11 downstream npm workspace manifests are pre-built and exact', () => {
  const rootPkg = readJson<RootManifest>(join(root, 'package.json'))
  assert.equal(rootPkg.private, true)
  assert.equal(rootPkg.type, 'module')
  assert.deepEqual(rootPkg.workspaces, ['packages/*', 'apps/host', 'apps/web'])

  assert.equal(Object.keys(WORKSPACES).length, 11)
  const names = new Set<string>()
  for (const [dir, expectedName] of Object.entries(WORKSPACES)) {
    const manifestPath = join(root, dir, 'package.json')
    assert.equal(existsSync(manifestPath), true, `missing manifest ${dir}`)
    const manifest = readJson<WorkspaceManifest>(manifestPath)
    assert.equal(manifest.name, expectedName)
    assert.equal(manifest.private, true)
    assert.equal(manifest.type, 'module')
    assert.equal(manifest.version, '0.0.0')
    assert.equal(names.has(manifest.name ?? ''), false)
    names.add(manifest.name ?? '')
    assert.equal(typeof manifest.exports, 'object')
  }
  assert.equal(names.size, 11)
  assert.equal(existsSync(join(root, 'workers', 'package.json')), false)

  for (const section of ['dependencies', 'devDependencies', 'optionalDependencies'] as const) {
    for (const [name, spec] of Object.entries(rootPkg[section] ?? {})) {
      assert.match(spec, EXACT_SPEC, `${name} spec ${spec}`)
      assert.equal(/latest|\^|~|\*/u.test(spec), false, `${name} must be exact`)
    }
  }
  for (const dir of Object.keys(WORKSPACES)) {
    const manifest = readJson<WorkspaceManifest>(join(root, dir, 'package.json'))
    for (const section of ['dependencies', 'devDependencies'] as const) {
      for (const [name, spec] of Object.entries(manifest[section] ?? {})) {
        assert.match(spec, EXACT_SPEC, `${dir} ${name} spec ${spec}`)
        assert.equal(/latest|\^|~|\*/u.test(spec), false, `${dir} ${name} must be exact`)
      }
    }
  }
})

test('dependency lock pins exact sources, digests and public import surface', () => {
  const lock = readLock(root)
  const sources = readJson<Record<string, string>>(
    join(root, '..', 'docs', 'implementation', 'mixstudio-r3', 'sources.json'),
  )
  validateLockShape(lock, sources)
  assert.equal(lock.task, 'MSR3-A01')
  assert.equal(Object.keys(lock.sources).length, 6)
  for (const [name, sha] of Object.entries(sources)) {
    assert.deepEqual(lock.sources[name], { repo: `kaicreator-mm/${name}`, sha }, name)
  }
  const harnessSource = must(lock.sources['domain-harness'], 'domain-harness source')
  const elementsSource = must(lock.sources['domain-elements'], 'domain-elements source')
  assert.equal(harnessSource.sha, '7775242a0f7fd9ddcd3a7f6b0b88f94b22b7ccd5')
  assert.equal(elementsSource.sha, '652f0e118288c279724df4b3f07f2af2b3fa4a23')
  const sdkEntry = must(lock.packages['@kaicreator/domain-harness'], 'sdk lock entry')
  const coreEntry = must(lock.packages['@kaicreator/de-core'], 'de-core lock entry')
  assert.equal(sdkEntry.sourceSha, harnessSource.sha)
  assert.equal(coreEntry.sourceSha, elementsSource.sha)
  assert.equal(Object.keys(lock.packages).length, 14)
  for (const [name, entry] of Object.entries(lock.packages) as Array<[string, DepsLockPackage]>) {
    assert.match(entry.sha256, /^[a-f0-9]{64}$/u, name)
    assert.match(entry.integrity, /^sha512-[A-Za-z0-9+/]+=*$/u, name)
    assert.match(entry.contentSha256, /^[a-f0-9]{64}$/u, name)
    assert.equal(entry.artifact, `${name.slice(1).replace('/', '-')}-${entry.version}.tgz`, name)
    assert.equal(entry.artifactName, name)
    assert.equal(typeof entry.license, 'string')
    assert.equal(entry.license.length > 0, true, name)
    assert.equal(existsSync(join(root, 'scripts', 'deps', 'artifacts', entry.artifact)), true, name)
  }
  assert.deepEqual(lock.allowedDeImports['@kaicreator/domain-harness'], ['.'])
  assert.ok(must(lock.allowedDeImports['@kaicreator/de-ui'], 'de-ui imports').includes('./messages'))
  assert.ok(must(lock.allowedDeImports['@kaicreator/de-core'], 'de-core imports').includes('./task'))
  assert.equal(lock.toolchain.nodeRange, '>=24')
  assert.equal(lock.toolchain.npmRange, '>=11')
  assert.equal(typeof lock.toolchain.observed.node, 'string')
  assert.equal(typeof lock.toolchain.observed.npm, 'string')
  const rebuild = lock.rebuild.join('\n')
  for (const command of [
    'node scripts/deps/prepare-deps.mjs',
    'npm ci --ignore-scripts',
    'npm run lint',
    'npm run typecheck',
    'npm run test:task -- A01',
    'npm run build',
  ]) {
    assert.match(rebuild, new RegExp(command.replace(/[.*+?^${}()|[\]\\]/gu, '\\$&'), 'u'))
  }
})

test('package-lock is locked offline, links all workspaces and has a single SDK', () => {
  const lockfile = readJson<PackageLock>(join(root, 'package-lock.json'))
  assert.equal(lockfile.lockfileVersion, 3)
  const packages = lockfile.packages ?? {}
  assert.ok(packages[''])
  const depsLock = readLock(root)
  for (const [dir, name] of Object.entries(WORKSPACES)) {
    const key = `node_modules/${name}`
    const entry = must(packages[key], `workspace link ${key}`)
    assert.equal(entry.link, true)
    assert.equal(entry.resolved, dir)
  }
  const sdkKeys = Object.keys(packages).filter(
    (key) =>
      packages[key]?.name === '@kaicreator/domain-harness' ||
      key.endsWith('node_modules/@kaicreator/domain-harness'),
  )
  assert.deepEqual(sdkKeys, ['node_modules/@kaicreator/domain-harness'])
  const installedSdk = must(packages['node_modules/@kaicreator/domain-harness'], 'installed sdk lock')
  assert.equal(installedSdk.version, '0.11.11')
  for (const [name, entry] of Object.entries(depsLock.packages) as Array<[string, DepsLockPackage]>) {
    const installed = must(packages[`node_modules/${name}`], `package-lock entry ${name}`)
    assert.equal(installed.version, entry.version)
    assert.equal(installed.resolved, `file:scripts/deps/artifacts/${entry.artifact}`)
    assert.equal(installed.integrity, entry.integrity)
  }
  for (const key of Object.keys(packages)) {
    if (!/^node_modules\/@kaicreator\/[^/]+$/u.test(key)) continue
    const entry = must(packages[key], key)
    if (entry.link) continue
    assert.match(String(entry.resolved), /^file:scripts\/deps\/artifacts\//u, key)
    assert.ok(key in Object.fromEntries(
      Object.entries(depsLock.packages).map(([name]) => [`node_modules/${name}`, true]),
    ), key)
  }
  const lockText = JSON.stringify(lockfile)
  assert.equal(lockText.includes('registry.npmjs.org/@kaicreator'), false)
})

test('clean install verifies through npm ls for every workspace with one SDK', () => {
  const lock = readLock(root)
  verifyInstalledDeps({ mixstudioRoot: root, lock })
  const npmCli = findNpmCli()
  assert.ok(npmCli, 'npm cli not found')
  const result = spawnSync(process.execPath, [npmCli, 'ls', '--all', '--json'], {
    cwd: root,
    encoding: 'utf8',
    timeout: 120_000,
    maxBuffer: 16 * 1024 * 1024,
    windowsHide: true,
  })
  assert.equal(result.error, undefined, String(result.error))
  assert.equal(result.status, 0, result.stderr || result.stdout)
  const tree = JSON.parse(result.stdout) as { dependencies?: Record<string, NpmNode> }
  const seen: string[] = []
  const problems: string[] = []
  const sdkInstances: Array<{ version: string | undefined; path: string }> = []
  const resolvedInstances = new Map<string, string[]>()
  function visit(name: string, node: NpmNode, trail: string, isRoot: boolean): void {
    const pathLabel = isRoot ? name : `${trail}>${name}`
    if (node.missing) problems.push(`missing:${pathLabel}`)
    if (node.invalid) problems.push(`invalid:${pathLabel}`)
    if (!isRoot) {
      seen.push(name)
      if (typeof node.resolved === 'string') {
        const list = resolvedInstances.get(name) ?? []
        list.push(pathLabel)
        resolvedInstances.set(name, list)
      }
      if (name === '@kaicreator/domain-harness' && typeof node.resolved === 'string') {
        sdkInstances.push({ version: node.version, path: pathLabel })
      }
    }
    for (const [childName, child] of Object.entries(node.dependencies ?? {})) {
      visit(childName, child, pathLabel, false)
    }
  }
  visit('root', tree, '', true)
  assert.deepEqual(problems, [])
  for (const name of Object.values(WORKSPACES)) {
    assert.ok(seen.includes(name), `workspace missing from npm ls: ${name}`)
  }
  assert.equal(sdkInstances.length, 1)
  assert.equal(sdkInstances[0]?.path, 'root>@kaicreator/domain-harness')
  assert.equal(sdkInstances[0]?.version, '0.11.11')
  for (const [name, entry] of Object.entries(lock.packages) as Array<[string, DepsLockPackage]>) {
    assert.ok(seen.includes(name), `locked package missing from npm ls: ${name}@${entry.version}`)
    const resolved = resolvedInstances.get(name) ?? []
    assert.deepEqual(resolved, [`root>${name}`], `expected a single installed instance of ${name}`)
  }
})

test('committed workspace code imports only public roots/subpaths and declared deps', () => {
  const lock = readLock(root)
  const policy = readImportPolicy({ mixstudioRoot: root, lock })
  const files = [...walkSourceFiles(join(root, 'tests')), ...walkSourceFiles(join(root, 'scripts'))]
  assert.equal(files.length >= 3, true)
  const entries = files.map((file) => ({
    file: relative(root, file),
    source: readFileSync(file, 'utf8'),
  }))
  assert.deepEqual(scanSources(entries, policy), [])
})

test('provenance report records sources, digests, tree, licenses, tools and rebuild commands', () => {
  const lock = readLock(root)
  const reportPath = join(root, 'tests', 'A01', 'evidence', 'provenance-report.json')
  assert.equal(existsSync(reportPath), true, 'missing provenance report')
  const reportText = readFileSync(reportPath, 'utf8')
  interface ReportPackage {
    version: string
    sourceSha: string
    sha256: string
    integrity: string
    contentSha256: string
    license: string
  }
  interface ProvenanceReport {
    schema: string
    task: string
    sources: Record<string, { repo: string; sha: string }>
    tools: { node: string; npm: string }
    rebuild: string[]
    packages: Record<string, ReportPackage>
    dependencyTree: Record<string, unknown>
    licenses: Array<{ name: string; version: string; license: string }>
    consumption: {
      realSdkImport: string
      realDeImport: string
      consumerImports: string[]
      evidence: string[]
    }
  }
  const report = JSON.parse(reportText) as ProvenanceReport
  assert.equal(report.schema, 'mixstudio-r3/a01-provenance/v1')
  assert.equal(report.task, 'MSR3-A01')
  assert.deepEqual(report.sources, lock.sources)
  assert.equal(report.tools.node, lock.toolchain.observed.node)
  assert.equal(report.tools.npm, lock.toolchain.observed.npm)
  assert.deepEqual(report.rebuild, lock.rebuild)
  for (const [name, entry] of Object.entries(lock.packages) as Array<[string, DepsLockPackage]>) {
    const item = must(report.packages[name], `report package ${name}`)
    assert.equal(item.version, entry.version)
    assert.equal(item.sourceSha, entry.sourceSha)
    assert.equal(item.sha256, entry.sha256)
    assert.equal(item.integrity, entry.integrity)
    assert.equal(item.contentSha256, entry.contentSha256)
    assert.equal(item.license, entry.license)
  }
  assert.equal(typeof report.dependencyTree, 'object')
  assert.equal(report.licenses.length > 0, true)
  assert.equal(report.consumption.realSdkImport, '@kaicreator/domain-harness')
  assert.equal(report.consumption.realDeImport, '@kaicreator/de-ui/messages')
  assert.deepEqual(report.consumption.consumerImports, lock.consumerImports)
  const absolutePathPattern = /(?:[A-Za-z]:[\\/]|\/d\/xDev|\/c\/Users)/u
  assert.equal(absolutePathPattern.test(reportText), false, 'report must not contain machine absolute paths')
  assert.equal(reportText.includes('_tmp'), false)
  assert.equal(reportText.includes('_mirror'), false)
  assert.equal(existsSync(join(root, 'tests', 'A01', 'fixtures')), true)
})

test('test:task fails when the requested task has no tests', () => {
  const result = spawnSync(
    process.execPath,
    [join(root, 'scripts', 'deps', 'test-task.mjs'), 'NO_SUCH_TASK'],
    { cwd: root, encoding: 'utf8', timeout: 30_000, windowsHide: true },
  )
  assert.notEqual(result.status, 0)
  assert.match(`${result.stdout}${result.stderr}`, /NO_TESTS_FOR_TASK/u)
})
