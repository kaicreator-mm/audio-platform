/** Policy lint: public imports only, exact dependency specs, no machine paths in data artifacts. */
import { existsSync, readFileSync } from 'node:fs'
import { dirname, join, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import {
  assertPublicImports,
  readImportPolicy,
  readLock,
  validateLockShape,
  workspaceCodeFiles,
} from './verify-deps.mjs'

const root = resolve(dirname(fileURLToPath(import.meta.url)), '..', '..')

const WORKSPACE_MANIFESTS = [
  'packages/ports/package.json',
  'packages/composition/package.json',
  'packages/elements/package.json',
  'packages/knowledge/package.json',
  'packages/io/package.json',
  'packages/providers/package.json',
  'packages/domain/package.json',
  'packages/impact/package.json',
  'packages/quality/package.json',
  'apps/host/package.json',
  'apps/web/package.json',
]

function fail(code, message) {
  const error = new Error(`${code}: ${message}`)
  error.code = code
  throw error
}

function main() {
  const sources = JSON.parse(
    readFileSync(join(root, '..', 'docs', 'implementation', 'mixstudio-r3', 'sources.json'), 'utf8'),
  )
  const lock = readLock(root)
  validateLockShape(lock, sources)
  const policy = readImportPolicy({ mixstudioRoot: root, lock })
  const codeFiles = workspaceCodeFiles(root)
  const entries = codeFiles.map((file) => ({
    file,
    source: readFileSync(join(root, file), 'utf8'),
  }))
  assertPublicImports(entries, policy)

  const manifestFiles = ['package.json', ...WORKSPACE_MANIFESTS]
  const exactSpec = /^(?:\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?|file:scripts\/deps\/artifacts\/[0-9A-Za-z@._-]+\.tgz)$/u
  for (const file of manifestFiles) {
    const manifest = JSON.parse(readFileSync(join(root, file), 'utf8'))
    for (const section of ['dependencies', 'devDependencies', 'optionalDependencies']) {
      for (const [name, spec] of Object.entries(manifest[section] ?? {})) {
        if (!exactSpec.test(spec)) fail('DEPENDENCY_SPEC_NOT_EXACT', `${file} ${name}=${spec}`)
      }
    }
  }

  const dataFiles = [
    'package.json',
    ...WORKSPACE_MANIFESTS,
    'tsconfig.json',
    'tsconfig.build.json',
    'scripts/deps/deps.lock.json',
    'tests/A01/evidence/provenance-report.json',
  ]
  const machinePath = /(?:[A-Za-z]:[\\/]|\/d\/xDev|\/c\/Users)/u
  for (const file of dataFiles) {
    const path = join(root, file)
    if (!existsSync(path)) fail('POLICY_FILE_MISSING', file)
    if (machinePath.test(readFileSync(path, 'utf8'))) {
      fail('MACHINE_ABSOLUTE_PATH', file)
    }
  }
  console.log(
    JSON.stringify({
      status: 'PASS',
      codeFiles: codeFiles.length,
      manifests: manifestFiles.length,
      dataFiles: dataFiles.length,
      publicImports: 'public-only',
    }),
  )
}

try {
  main()
} catch (error) {
  console.error(
    JSON.stringify({
      status: 'FAIL',
      code: error?.code ?? 'POLICY_CHECK_FAILED',
      message: error?.message ?? String(error),
    }),
  )
  process.exitCode = 1
}
