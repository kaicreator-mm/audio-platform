/** Deterministic A01 provenance report: sources, tgz digests, dependency tree, licenses, tool versions and rebuild commands. */
import { spawnSync } from 'node:child_process'
import { existsSync, lstatSync, readFileSync, readdirSync, writeFileSync } from 'node:fs'
import { dirname, join, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { readLock, validateLockShape } from './verify-deps.mjs'

const root = resolve(dirname(fileURLToPath(import.meta.url)), '..', '..')

function findNpmCli() {
  const candidates = [
    process.env.npm_execpath,
    join(dirname(process.execPath), 'node_modules', 'npm', 'bin', 'npm-cli.js'),
    join(dirname(process.execPath), '..', 'lib', 'node_modules', 'npm', 'bin', 'npm-cli.js'),
    join(dirname(process.execPath), '..', 'node_modules', 'npm', 'bin', 'npm-cli.js'),
  ].filter((value) => typeof value === 'string' && value.length > 0)
  const found = candidates.find((candidate) => existsSync(candidate))
  if (!found) throw new Error('NPM_CLI_NOT_FOUND')
  return found
}

function npmLsTree() {
  const result = spawnSync(process.execPath, [findNpmCli(), 'ls', '--all', '--json'], {
    cwd: root,
    encoding: 'utf8',
    timeout: 120_000,
    maxBuffer: 32 * 1024 * 1024,
    windowsHide: true,
  })
  if (result.status !== 0) throw new Error(`NPM_LS_FAILED ${result.stderr ?? result.stdout ?? ''}`)
  const parsed = JSON.parse(result.stdout)
  const compact = (node) => {
    if (!node || typeof node !== 'object') return undefined
    const dependencies = {}
    for (const [name, child] of Object.entries(node.dependencies ?? {})) {
      const entry = compact(child)
      if (entry) dependencies[name] = entry
    }
    const item = {}
    if (typeof node.version === 'string') item.version = node.version
    if (Object.keys(dependencies).length > 0) item.dependencies = dependencies
    return item
  }
  const tree = {}
  for (const [name, child] of Object.entries(parsed.dependencies ?? {})) {
    tree[name] = compact(child)
  }
  return tree
}

function collectLicenses() {
  const licenses = new Map()
  function walkNodeModules(nodeModulesDir, owner) {
    if (!existsSync(nodeModulesDir)) return
    for (const entry of readdirSync(nodeModulesDir, { withFileTypes: true })) {
      if (entry.name.startsWith('.')) continue
      const full = join(nodeModulesDir, entry.name)
      if (entry.name.startsWith('@')) {
        if (entry.isDirectory() && !entry.isSymbolicLink()) {
          for (const scoped of readdirSync(full, { withFileTypes: true })) {
            walkPackage(join(full, scoped.name), owner)
          }
        }
        continue
      }
      walkPackage(full, owner)
    }
  }
  function walkPackage(packageDir, owner) {
    let stat
    try {
      stat = lstatSync(packageDir)
    } catch {
      return
    }
    if (stat.isSymbolicLink() || !stat.isDirectory()) return
    const manifestPath = join(packageDir, 'package.json')
    if (!existsSync(manifestPath)) return
    let manifest
    try {
      manifest = JSON.parse(readFileSync(manifestPath, 'utf8'))
    } catch {
      return
    }
    if (typeof manifest.name === 'string' && typeof manifest.version === 'string') {
      const declared =
        typeof manifest.license === 'string'
          ? manifest.license
          : typeof manifest.licenses?.[0]?.type === 'string'
            ? manifest.licenses[0].type
            : 'UNKNOWN'
      const key = `${manifest.name}@${manifest.version}`
      if (!licenses.has(key)) {
        licenses.set(key, {
          name: manifest.name,
          version: manifest.version,
          license: declared,
          owner,
          licenseFile: ['LICENSE', 'LICENSE.md', 'LICENSE.txt', 'COPYING'].some((file) =>
            existsSync(join(packageDir, file)),
          ),
        })
      }
    }
    walkNodeModules(join(packageDir, 'node_modules'), `${manifest.name ?? 'unknown'}@${manifest.version ?? 'unknown'}`)
  }
  walkNodeModules(join(root, 'node_modules'), 'mixstudio')
  return [...licenses.values()].sort((left, right) =>
    `${left.name}@${left.version}`.localeCompare(`${right.name}@${right.version}`, 'en'),
  )
}

function main() {
  const write = process.argv.includes('--write')
  const sources = JSON.parse(
    readFileSync(join(root, '..', 'docs', 'implementation', 'mixstudio-r3', 'sources.json'), 'utf8'),
  )
  const lock = readLock(root)
  validateLockShape(lock, sources)
  const fixtureDir = join(root, 'tests', 'A01', 'fixtures')
  const fixtureFiles = readdirSync(fixtureDir).sort()
  const report = {
    schema: 'mixstudio-r3/a01-provenance/v1',
    task: 'MSR3-A01',
    sources: lock.sources,
    tools: {
      node: lock.toolchain.observed.node,
      npm: lock.toolchain.observed.npm,
      nodeRange: lock.toolchain.nodeRange,
      npmRange: lock.toolchain.npmRange,
      platform: process.platform,
      arch: process.arch,
    },
    rebuild: lock.rebuild,
    packages: Object.fromEntries(
      Object.entries(lock.packages).map(([name, entry]) => [
        name,
        {
          artifactName: entry.artifactName,
          version: entry.version,
          source: entry.source,
          sourceSha: entry.sourceSha,
          artifact: entry.artifact,
          sha256: entry.sha256,
          integrity: entry.integrity,
          contentSha256: entry.contentSha256,
          license: entry.license,
          licenseEvidence: entry.licenseEvidence,
          allowedImports: entry.allowedImports,
          dependencies: entry.dependencies,
          ...(entry.bundled ? { bundled: entry.bundled } : {}),
        },
      ]),
    ),
    dependencyTree: npmLsTree(),
    licenses: collectLicenses(),
    consumption: {
      realSdkImport: '@kaicreator/domain-harness',
      realDeImport: '@kaicreator/de-ui/messages',
      consumerImports: lock.consumerImports,
      evidence: [
        'tests/A01/sdk-root-session.test.ts',
        'tests/A01/de-ui-messages.test.ts',
        'tests/A01/deps-lock-and-workspaces.test.ts',
      ],
    },
    fixtures: {
      dir: 'tests/A01/fixtures',
      files: fixtureFiles,
      executed: false,
      note: 'Negative fixtures are data for failure-mode assertions and are separated from real consumption evidence under tests/A01/evidence/.',
    },
    artifacts: {
      committed: false,
      directory: 'scripts/deps/artifacts',
      note: 'Private tgz artifacts are rebuilt by scripts/deps/prepare-deps.mjs and verified against sha256 in deps.lock.json; they are gitignored.',
    },
  }
  const text = `${JSON.stringify(report, null, 2)}\n`
  if (write) {
    const target = join(root, 'tests', 'A01', 'evidence', 'provenance-report.json')
    writeFileSync(target, text)
    console.log(JSON.stringify({ status: 'WRITTEN', target, packages: Object.keys(report.packages).length, licenses: report.licenses.length }))
  } else {
    process.stdout.write(text)
  }
}

try {
  main()
} catch (error) {
  console.error(JSON.stringify({ status: 'FAIL', message: error?.message ?? String(error) }))
  process.exitCode = 1
}
