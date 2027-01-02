/** Build gate: verify locked SDK/DE consumption and compile workspace sources when they exist. */
import { spawnSync } from 'node:child_process'
import { existsSync, readFileSync, readdirSync } from 'node:fs'
import { dirname, join, resolve } from 'node:path'
import { fileURLToPath, pathToFileURL } from 'node:url'
import {
  assertPublicImports,
  readImportPolicy,
  readLock,
  validateLockShape,
  verifyInstalledDeps,
  workspaceCodeFiles,
} from './verify-deps.mjs'

const root = resolve(dirname(fileURLToPath(import.meta.url)), '..', '..')

function collectTsSources(dir, out = []) {
  if (!existsSync(dir)) return out
  for (const entry of readdirSync(dir, { withFileTypes: true })) {
    const next = join(dir, entry.name)
    if (entry.isDirectory()) {
      if (entry.name === 'node_modules' || entry.name === 'tests') continue
      collectTsSources(next, out)
    } else if (entry.name.endsWith('.ts')) {
      out.push(next)
    }
  }
  return out
}

async function main() {
  const sources = JSON.parse(
    readFileSync(join(root, '..', 'docs', 'implementation', 'mixstudio-r3', 'sources.json'), 'utf8'),
  )
  const lock = readLock(root)
  validateLockShape(lock, sources)
  verifyInstalledDeps({ mixstudioRoot: root, lock })
  const policy = readImportPolicy({ mixstudioRoot: root, lock })
  const codeFiles = workspaceCodeFiles(root)
  const entries = codeFiles.map((file) => ({
    file,
    source: readFileSync(join(root, file), 'utf8'),
  }))
  assertPublicImports(entries, policy)

  const sdk = lock.packages['@kaicreator/domain-harness']
  const sdkEntry = fileURLToPath(import.meta.resolve('@kaicreator/domain-harness'))
  const expectedSdkDir = join(root, 'node_modules', '@kaicreator', 'domain-harness')
  if (!sdkEntry.toLowerCase().startsWith(expectedSdkDir.toLowerCase())) {
    throw new Error(`SDK_RESOLUTION_UNEXPECTED ${sdkEntry}`)
  }

  const loaded = []
  for (const specifier of lock.consumerImports) {
    const module = await import(specifier)
    if (Object.keys(module).length === 0) {
      throw new Error(`PUBLIC_ENTRY_HAS_NO_EXPORTS ${specifier}`)
    }
    loaded.push(specifier)
  }

  const workspaceSources = [
    ...collectTsSources(join(root, 'packages')),
    ...collectTsSources(join(root, 'apps')),
  ]
  let compiled = 0
  if (workspaceSources.length > 0) {
    const tsc = join(root, 'node_modules', 'typescript', 'bin', 'tsc')
    const result = spawnSync(process.execPath, [tsc, '-p', join(root, 'tsconfig.build.json')], {
      cwd: root,
      encoding: 'utf8',
      timeout: 240_000,
      windowsHide: true,
    })
    if (result.status !== 0) {
      throw new Error(`TSC_BUILD_FAILED ${result.stdout ?? ''} ${result.stderr ?? ''}`.trim())
    }
    compiled = workspaceSources.length
  }
  console.log(
    JSON.stringify({
      status: 'PASS',
      sdk: `${sdk.artifactName}@${sdk.version}`,
      sdkSha256: sdk.sha256,
      publicEntries: loaded.length,
      workspaceSources: workspaceSources.length,
      compiled,
      artifacts: Object.keys(lock.packages).length,
      lock: pathToFileURL(join(root, 'scripts', 'deps', 'deps.lock.json')).href,
    }),
  )
}

main().catch((error) => {
  console.error(
    JSON.stringify({
      status: 'FAIL',
      code: error?.code ?? 'BUILD_FAILED',
      message: error?.message ?? String(error),
    }),
  )
  process.exitCode = 1
})
