/** Rebuild the exact pinned SDK and DE tarballs from source snapshots and verify every digest against the lock. */
import { spawnSync } from 'node:child_process'
import { copyFileSync, existsSync, mkdirSync, readFileSync, readdirSync, rmSync, writeFileSync } from 'node:fs'
import { dirname, join, relative, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { readLock, validateLockShape, verifyArtifactDigest } from './verify-deps.mjs'

const root = resolve(dirname(fileURLToPath(import.meta.url)), '..', '..')

const DE_WORKSPACES = [
  'agent',
  'artifact',
  'core',
  'data',
  'engineering',
  'exchange',
  'executor',
  'file',
  'git',
  'job',
  'net',
  'ui',
  'cli',
]

function parseArgs(argv) {
  const options = {}
  for (let index = 0; index < argv.length; index += 1) {
    const arg = argv[index]
    if (arg === '--work-dir') options.workDir = resolve(argv[++index])
    else if (arg === '--mirror-dir') options.mirrorDir = resolve(argv[++index])
    else throw new Error(`UNKNOWN_ARG ${arg}`)
  }
  return options
}

function firstExisting(candidates, fallback) {
  return candidates.find((candidate) => existsSync(candidate)) ?? fallback
}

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

function runNpm(args, cwd, timeout = 300_000) {
  const result = spawnSync(process.execPath, [findNpmCli(), ...args], {
    cwd,
    encoding: 'utf8',
    timeout,
    maxBuffer: 32 * 1024 * 1024,
    windowsHide: true,
  })
  if (result.error || result.status !== 0) {
    throw new Error(
      `NPM_COMMAND_FAILED npm ${args.join(' ')} exit=${String(result.status)} ${result.stderr ?? ''}`.trim(),
    )
  }
  return result.stdout
}

function parsePackManifest(stdout) {
  const start = stdout.indexOf('[')
  const end = stdout.lastIndexOf(']')
  if (start === -1 || end === -1) throw new Error('NPM_PACK_OUTPUT_INVALID')
  return JSON.parse(stdout.slice(start, end + 1))
}

function materializeSource(workDir, mirrorDir, repo, sha, srcDir) {
  const mirrorGit = join(mirrorDir, `${repo}.git`)
  const marker = join(srcDir, '.pinned-source.json')
  if (existsSync(mirrorGit)) {
    const type = spawnSync('git', ['--git-dir', mirrorGit, 'cat-file', '-t', sha], {
      encoding: 'utf8',
      windowsHide: true,
    })
    if (type.status !== 0 || type.stdout.trim() !== 'commit') {
      throw new Error(`DEPS_SOURCE_UNAVAILABLE ${repo}@${sha} missing in mirror`)
    }
    const archive = spawnSync('git', ['--git-dir', mirrorGit, 'archive', '--format=tar', sha], {
      maxBuffer: 512 * 1024 * 1024,
      windowsHide: true,
    })
    if (archive.status !== 0 || !archive.stdout) {
      throw new Error(`DEPS_SOURCE_ARCHIVE_FAILED ${repo}@${sha}`)
    }
    rmSync(srcDir, { recursive: true, force: true })
    mkdirSync(srcDir, { recursive: true })
    const tarFile = join(workDir, `${repo}.tar`)
    writeFileSync(tarFile, archive.stdout)
    try {
      const extracted = spawnSync('tar', ['-xf', `${repo}.tar`, '-C', relative(workDir, srcDir)], {
        cwd: workDir,
        encoding: 'utf8',
        windowsHide: true,
      })
      if (extracted.status !== 0) {
        throw new Error(`DEPS_SOURCE_EXTRACT_FAILED ${repo} ${extracted.stderr ?? ''}`)
      }
    } finally {
      rmSync(tarFile, { force: true })
    }
    writeFileSync(marker, `${JSON.stringify({ repo, sha })}\n`)
    return 'mirror-archive'
  }
  if (existsSync(marker) && JSON.parse(readFileSync(marker, 'utf8')).sha === sha) {
    return 'prepared-source'
  }
  throw new Error(`DEPS_SOURCE_UNAVAILABLE ${repo}@${sha}: no mirror and no prepared source`)
}

function ensureInstalled(dependenciesDir) {
  const nodeModules = join(dependenciesDir, 'node_modules')
  if (!existsSync(nodeModules)) {
    runNpm(['ci', '--ignore-scripts', '--no-audit', '--no-fund'], dependenciesDir)
  }
}

async function main() {
  const args = parseArgs(process.argv.slice(2))
  const workDir =
    args.workDir ??
    firstExisting(
      [
        resolve(root, '..', '..', '..', '_tmp', 'mixstudio-r3-a01'),
        resolve(root, '..', '..', '_tmp', 'mixstudio-r3-a01'),
      ],
      resolve(root, '..', '..', '..', '_tmp', 'mixstudio-r3-a01'),
    )
  const mirrorDir =
    args.mirrorDir ??
    firstExisting(
      [
        resolve(root, '..', '..', '..', '_mirror'),
        resolve(root, '..', '..', '_mirror'),
      ],
      resolve(root, '..', '..', '..', '_mirror'),
    )
  const sources = JSON.parse(
    readFileSync(join(root, '..', 'docs', 'implementation', 'mixstudio-r3', 'sources.json'), 'utf8'),
  )
  const lock = readLock(root)
  validateLockShape(lock, sources)

  mkdirSync(workDir, { recursive: true })
  const srcHarness = join(workDir, 'src', 'domain-harness')
  const srcElements = join(workDir, 'src', 'domain-elements')
  const packDir = join(workDir, 'packs')

  materializeSource(
    workDir,
    mirrorDir,
    'domain-harness',
    sources['domain-harness'],
    srcHarness,
  )
  materializeSource(
    workDir,
    mirrorDir,
    'domain-elements',
    sources['domain-elements'],
    srcElements,
  )

  ensureInstalled(srcHarness)
  runNpm(['run', 'build'], srcHarness)

  ensureInstalled(srcElements)

  rmSync(packDir, { recursive: true, force: true })
  mkdirSync(packDir, { recursive: true })

  const packed = []
  const sdkPacks = parsePackManifest(
    runNpm(
      ['pack', './packages/domain-harness', '--json', '--ignore-scripts', '--pack-destination', packDir],
      srcHarness,
    ),
  )
  packed.push(...sdkPacks.map((item) => item.filename))
  for (const workspace of DE_WORKSPACES) {
    const output = runNpm(
      ['pack', `./packages/${workspace}`, '--json', '--ignore-scripts', '--pack-destination', packDir],
      srcElements,
    )
    packed.push(...parsePackManifest(output).map((item) => item.filename))
  }

  const artifactsDir = join(root, 'scripts', 'deps', 'artifacts')
  mkdirSync(artifactsDir, { recursive: true })
  for (const existing of readdirSync(artifactsDir)) {
    if (existing.endsWith('.tgz')) rmSync(join(artifactsDir, existing), { force: true })
  }

  const expected = Object.entries(lock.packages)
  const summary = []
  for (const [name, entry] of expected) {
    if (!packed.includes(entry.artifact)) {
      throw new Error(`DEPS_PACK_MISSING ${name} expected ${entry.artifact}`)
    }
    const sourceTgz = join(packDir, entry.artifact)
    const digest = verifyArtifactDigest(entry, sourceTgz)
    copyFileSync(sourceTgz, join(artifactsDir, entry.artifact))
    verifyArtifactDigest(entry, join(artifactsDir, entry.artifact))
    summary.push({ name, version: entry.version, artifact: entry.artifact, sha256: digest.sha256 })
  }
  console.log(
    JSON.stringify({
      status: 'PASS',
      workDir,
      mirror: mirrorDir,
      packed: packed.length,
      verified: summary.length,
      sdk: summary.find((item) => item.name === '@kaicreator/domain-harness'),
      artifacts: artifactsDir,
    }),
  )
}

main().catch((error) => {
  console.error(error?.message ?? String(error))
  process.exitCode = 1
})
