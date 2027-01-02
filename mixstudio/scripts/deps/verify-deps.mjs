/** A01 dependency lock, installed-package integrity and public-import verification. */
import { createHash } from 'node:crypto'
import { existsSync, readdirSync, readFileSync, realpathSync } from 'node:fs'
import { builtinModules } from 'node:module'
import { dirname, isAbsolute, join, relative, resolve, sep } from 'node:path'
import { fileURLToPath } from 'node:url'

export class DepsError extends Error {
  constructor(code, message) {
    super(`${code}: ${message}`)
    this.name = 'DepsError'
    this.code = code
  }
}

const fail = (code, message) => {
  throw new DepsError(code, message)
}

const sha256 = (bytes) => createHash('sha256').update(bytes).digest('hex')
const integrityOf = (bytes) => `sha512-${createHash('sha512').update(bytes).digest('base64')}`

export function readLock(mixstudioRoot) {
  const lockPath = join(mixstudioRoot, 'scripts', 'deps', 'deps.lock.json')
  if (!existsSync(lockPath)) fail('DEPS_LOCK_MISSING', lockPath)
  try {
    return JSON.parse(readFileSync(lockPath, 'utf8'))
  } catch (error) {
    fail('DEPS_LOCK_INVALID', `unreadable lock: ${String(error)}`)
  }
}

export function validateLockShape(lock, sources) {
  if (!lock || typeof lock !== 'object') fail('DEPS_LOCK_INVALID', 'lock is not an object')
  if (lock.schema !== 'mixstudio-r3/deps-lock/v1') fail('DEPS_LOCK_INVALID', 'schema')
  if (lock.task !== 'MSR3-A01') fail('DEPS_LOCK_INVALID', 'task')
  if (!lock.sources || typeof lock.sources !== 'object') fail('DEPS_LOCK_INVALID', 'sources')
  const sourceNames = Object.keys(lock.sources)
  if (sourceNames.length !== 6) fail('DEPS_LOCK_INVALID', 'six sources required')
  for (const [name, entry] of Object.entries(lock.sources)) {
    if (!entry || typeof entry.repo !== 'string' || typeof entry.sha !== 'string') {
      fail('DEPS_LOCK_INVALID', `source ${name}`)
    }
    if (!/^[a-f0-9]{40}$/u.test(entry.sha)) fail('DEPS_LOCK_INVALID', `source sha ${name}`)
    if (entry.repo !== `kaicreator-mm/${name}`) fail('DEPS_LOCK_INVALID', `source repo ${name}`)
  }
  if (sources !== undefined) {
    if (JSON.stringify(Object.keys(lock.sources).sort()) !== JSON.stringify(Object.keys(sources).sort())) {
      fail('DEPS_LOCK_INVALID', 'source set differs from sources.json')
    }
    for (const [name, sha] of Object.entries(sources)) {
      if (lock.sources[name]?.sha !== sha) fail('DEPS_LOCK_INVALID', `source sha differs for ${name}`)
    }
  }
  if (!lock.packages || typeof lock.packages !== 'object') fail('DEPS_LOCK_INVALID', 'packages')
  if (!lock.packages['@kaicreator/domain-harness']) fail('DEPS_LOCK_INVALID', 'missing SDK entry')
  for (const [name, entry] of Object.entries(lock.packages)) {
    if (!entry || typeof entry !== 'object') fail('DEPS_LOCK_INVALID', `package ${name}`)
    if (typeof entry.version !== 'string' || !entry.version) fail('DEPS_LOCK_INVALID', `${name} version`)
    if (typeof entry.source !== 'string' || !lock.sources[entry.source]) fail('DEPS_LOCK_INVALID', `${name} source`)
    if (entry.sourceSha !== lock.sources[entry.source].sha) fail('DEPS_LOCK_INVALID', `${name} sourceSha`)
    if (typeof entry.artifact !== 'string' || !entry.artifact.endsWith('.tgz')) fail('DEPS_LOCK_INVALID', `${name} artifact`)
    if (!/^[a-f0-9]{64}$/u.test(entry.sha256 ?? '')) fail('DEPS_LOCK_INVALID', `${name} sha256`)
    if (!/^sha512-[A-Za-z0-9+/]+=*$/u.test(entry.integrity ?? '')) fail('DEPS_LOCK_INVALID', `${name} integrity`)
    if (!/^[a-f0-9]{64}$/u.test(entry.contentSha256 ?? '')) fail('DEPS_LOCK_INVALID', `${name} contentSha256`)
    if (typeof entry.license !== 'string' || !entry.license) fail('DEPS_LOCK_INVALID', `${name} license`)
    if (!Array.isArray(entry.allowedImports) || !entry.allowedImports.includes('.')) {
      fail('DEPS_LOCK_INVALID', `${name} allowedImports`)
    }
  }
  if (!lock.allowedDeImports || typeof lock.allowedDeImports !== 'object') {
    fail('DEPS_LOCK_INVALID', 'allowedDeImports')
  }
  if (JSON.stringify(Object.keys(lock.allowedDeImports).sort()) !== JSON.stringify(Object.keys(lock.packages).sort())) {
    fail('DEPS_LOCK_INVALID', 'allowedDeImports does not cover packages')
  }
  for (const [name, entry] of Object.entries(lock.packages)) {
    if (JSON.stringify(lock.allowedDeImports[name]) !== JSON.stringify(entry.allowedImports)) {
      fail('DEPS_LOCK_INVALID', `allowedDeImports mismatch ${name}`)
    }
  }
  if (!Array.isArray(lock.consumerImports) || !lock.consumerImports.includes('@kaicreator/domain-harness')) {
    fail('DEPS_LOCK_INVALID', 'consumerImports')
  }
  if (lock.toolchain?.nodeRange !== '>=24' || lock.toolchain.npmRange !== '>=11') {
    fail('DEPS_LOCK_INVALID', 'toolchain ranges')
  }
  if (
    typeof lock.toolchain.observed?.node !== 'string' ||
    typeof lock.toolchain.observed?.npm !== 'string'
  ) {
    fail('DEPS_LOCK_INVALID', 'toolchain observed versions')
  }
  if (!Array.isArray(lock.rebuild) || lock.rebuild.length < 6) fail('DEPS_LOCK_INVALID', 'rebuild commands')
}

export function sha256File(path) {
  if (!existsSync(path)) fail('DEPS_MISSING_ARTIFACT', path)
  return sha256(readFileSync(path))
}

export function treeDigest(dir) {
  if (!existsSync(dir)) fail('DEPS_MISSING_PACKAGE', dir)
  const entries = []
  function walk(current) {
    for (const entry of readdirSync(current, { withFileTypes: true }).sort((a, b) => a.name.localeCompare(b.name, 'en'))) {
      const next = join(current, entry.name)
      if (entry.isSymbolicLink()) fail('DEPS_FAKE_PACKAGE', `unexpected symlink ${next}`)
      if (entry.isDirectory()) {
        walk(next)
      } else if (entry.isFile()) {
        const rel = relative(dir, next).split(sep).join('/')
        entries.push(`${rel}\0${sha256(readFileSync(next))}\n`)
      } else {
        fail('DEPS_FAKE_PACKAGE', `unexpected file type ${next}`)
      }
    }
  }
  walk(dir)
  if (entries.length === 0) fail('DEPS_FAKE_PACKAGE', `empty package ${dir}`)
  entries.sort()
  return createHash('sha256').update(entries.join('')).digest('hex')
}

export function verifyArtifactDigest(entry, artifactPath) {
  if (!existsSync(artifactPath)) fail('DEPS_MISSING_ARTIFACT', artifactPath)
  const bytes = readFileSync(artifactPath)
  const actualSha = sha256(bytes)
  if (actualSha !== entry.sha256) {
    fail('DEPS_DIGEST_MISMATCH', `sha256 ${actualSha} != ${entry.sha256} (${entry.artifact})`)
  }
  const actualIntegrity = integrityOf(bytes)
  if (actualIntegrity !== entry.integrity) {
    fail('DEPS_DIGEST_MISMATCH', `integrity mismatch (${entry.artifact})`)
  }
  return { sha256: actualSha, integrity: actualIntegrity }
}

export function verifyPackageTree(entry, packageDir) {
  if (!existsSync(packageDir)) fail('DEPS_MISSING_PACKAGE', packageDir)
  const manifestPath = join(packageDir, 'package.json')
  if (!existsSync(manifestPath)) fail('DEPS_FAKE_PACKAGE', `missing package.json in ${packageDir}`)
  let manifest
  try {
    manifest = JSON.parse(readFileSync(manifestPath, 'utf8'))
  } catch {
    fail('DEPS_FAKE_PACKAGE', `invalid package.json in ${packageDir}`)
  }
  if (manifest.name !== entry.artifactName || manifest.version !== entry.version) {
    fail('DEPS_FAKE_PACKAGE', `identity ${manifest.name}@${manifest.version} != ${entry.artifactName}@${entry.version}`)
  }
  const digest = treeDigest(packageDir)
  if (digest !== entry.contentSha256) {
    fail('DEPS_FAKE_PACKAGE', `content digest ${digest} != ${entry.contentSha256} (${entry.artifactName})`)
  }
  return digest
}

export function verifyInstalledDeps(options) {
  const { mixstudioRoot } = options
  const lock = options.lock ?? readLock(mixstudioRoot)
  const nodeModulesRoot = options.nodeModulesRoot ?? join(mixstudioRoot, 'node_modules')
  const packageNames = options.packageNames ?? Object.keys(lock.packages)
  const verifyArtifacts = options.verifyArtifacts ?? true
  const realNodeModules = existsSync(nodeModulesRoot) ? realpathSync(nodeModulesRoot) : undefined
  const verified = []
  for (const name of packageNames) {
    const entry = lock.packages[name]
    if (!entry) fail('DEPS_LOCK_INVALID', `unknown locked package ${name}`)
    const packageDir = join(nodeModulesRoot, name)
    if (!existsSync(packageDir)) fail('DEPS_MISSING_PACKAGE', `${name} is not installed`)
    if (!realNodeModules) fail('DEPS_MISSING_PACKAGE', nodeModulesRoot)
    const realPackage = realpathSync(packageDir)
    if (!realPackage.startsWith(realNodeModules + sep)) {
      fail('DEPS_FAKE_PACKAGE', `${name} resolves outside node_modules (${realPackage})`)
    }
    verifyPackageTree(entry, packageDir)
    if (verifyArtifacts) {
      verifyArtifactDigest(entry, join(mixstudioRoot, 'scripts', 'deps', 'artifacts', entry.artifact))
    }
    verified.push(name)
  }
  return { verified }
}

function workspaceNames(mixstudioRoot) {
  const names = []
  for (const dir of Object.keys(WORKSPACE_DIRS)) {
    const manifestPath = join(mixstudioRoot, dir, 'package.json')
    if (existsSync(manifestPath)) {
      const manifest = JSON.parse(readFileSync(manifestPath, 'utf8'))
      if (typeof manifest.name === 'string') names.push(manifest.name)
    }
  }
  return names
}

const WORKSPACE_DIRS = {
  'packages/ports': true,
  'packages/composition': true,
  'packages/elements': true,
  'packages/knowledge': true,
  'packages/io': true,
  'packages/providers': true,
  'packages/domain': true,
  'packages/impact': true,
  'packages/quality': true,
  'apps/host': true,
  'apps/web': true,
}

export function readImportPolicy(options) {
  const { mixstudioRoot } = options
  const lock = options.lock ?? readLock(mixstudioRoot)
  const manifest = JSON.parse(readFileSync(join(mixstudioRoot, 'package.json'), 'utf8'))
  const declared = new Set([
    ...Object.keys(manifest.dependencies ?? {}),
    ...Object.keys(manifest.devDependencies ?? {}),
    ...workspaceNames(mixstudioRoot),
  ])
  return {
    rootDir: mixstudioRoot,
    allowed: lock.allowedDeImports,
    declared,
  }
}

const SPECIFIER_PATTERNS = [
  /\bfrom\s*['"]([^'"]+)['"]/gu,
  /\bimport\s*\(\s*['"]([^'"]+)['"]\s*\)/gu,
  /\bimport\s+['"]([^'"]+)['"]/gu,
  /\brequire\s*\(\s*['"]([^'"]+)['"]\s*\)/gu,
]

function extractSpecifiers(source) {
  const found = new Set()
  for (const pattern of SPECIFIER_PATTERNS) {
    for (const match of source.matchAll(pattern)) {
      if (match[1]) found.add(match[1])
    }
  }
  return [...found]
}

function splitBareSpecifier(specifier) {
  if (specifier.startsWith('@')) {
    const parts = specifier.split('/')
    if (parts.length < 2 || !parts[1]) return null
    const name = `${parts[0]}/${parts[1]}`
    const rest = parts.slice(2).join('/')
    return { name, subpath: rest ? `./${rest}` : '.' }
  }
  const [name, ...rest] = specifier.split('/')
  if (!name) return null
  return { name, subpath: rest.length > 0 ? `./${rest.join('/')}` : '.' }
}

const BUILTINS = new Set(builtinModules)
const DRIVE_PATH = /^[A-Za-z]:[\\/]/u

function classifySpecifier(specifier, file, policy) {
  if (specifier.startsWith('node:') || BUILTINS.has(specifier)) return null
  if (
    specifier.startsWith('file:') ||
    specifier.startsWith('/') ||
    specifier.startsWith('\\') ||
    DRIVE_PATH.test(specifier) ||
    /^[a-z][a-z0-9+.-]*:/iu.test(specifier)
  ) {
    return { code: 'PUBLIC_IMPORT_BYPASS', reason: 'absolute or scheme specifier' }
  }
  if (specifier.includes('node_modules') || specifier.includes('_mirror') || specifier.includes('_tmp')) {
    return { code: 'PUBLIC_IMPORT_BYPASS', reason: 'specifier references upstream or installed internals' }
  }
  if (specifier.startsWith('./') || specifier.startsWith('../')) {
    const baseDir = join(policy.rootDir, dirname(file))
    const target = resolve(baseDir, specifier)
    const rel = relative(policy.rootDir, target)
    if (rel.startsWith('..') || isAbsolute(rel)) {
      return { code: 'PUBLIC_IMPORT_BYPASS', reason: 'relative import escapes mixstudio root' }
    }
    const segments = rel.split(/[\\/]/u)
    if (segments.includes('node_modules') || segments.includes('_mirror') || segments.includes('_tmp')) {
      return { code: 'PUBLIC_IMPORT_BYPASS', reason: 'relative import enters ignored internals' }
    }
    return null
  }
  const bare = splitBareSpecifier(specifier)
  if (!bare) return { code: 'PUBLIC_IMPORT_BYPASS', reason: 'invalid bare specifier' }
  if (bare.name.startsWith('@kaicreator/')) {
    const allowed = policy.allowed[bare.name]
    if (!allowed) {
      return { code: 'PUBLIC_IMPORT_BYPASS', reason: `unlocked @kaicreator package ${bare.name}` }
    }
    if (!allowed.includes(bare.subpath)) {
      return {
        code: 'PUBLIC_IMPORT_BYPASS',
        reason: `subpath ${bare.subpath} is not a public export of ${bare.name}`,
      }
    }
    return null
  }
  if (!policy.declared.has(bare.name)) {
    return { code: 'PUBLIC_IMPORT_UNDECLARED', reason: `package ${bare.name} is not declared in mixstudio` }
  }
  return null
}

export function scanSources(entries, policy) {
  const violations = []
  for (const entry of entries) {
    for (const specifier of extractSpecifiers(entry.source)) {
      const problem = classifySpecifier(specifier, entry.file, policy)
      if (problem) {
        violations.push({
          file: entry.file,
          specifier,
          code: problem.code,
          reason: problem.reason,
        })
      }
    }
  }
  return violations
}

export function assertPublicImports(entries, policy) {
  const violations = scanSources(entries, policy)
  if (violations.length > 0) {
    const first = violations[0]
    fail(first.code, `${first.file}: ${first.specifier} (${first.reason})`)
  }
}

function walkCode(dir, rootDir, out = []) {
  if (!existsSync(dir)) return out
  for (const entry of readdirSync(dir, { withFileTypes: true })) {
    const next = join(dir, entry.name)
    if (entry.isDirectory()) {
      if (['node_modules', 'artifacts', 'fixtures'].includes(entry.name)) continue
      walkCode(next, rootDir, out)
    } else if (/\.(?:ts|mts|js|mjs)$/u.test(entry.name)) {
      out.push(relative(rootDir, next).split(sep).join('/'))
    }
  }
  return out
}

export function workspaceCodeFiles(mixstudioRoot) {
  const files = []
  for (const base of ['tests', 'scripts', 'packages', 'apps']) {
    walkCode(join(mixstudioRoot, base), mixstudioRoot, files)
  }
  return files.sort()
}

async function main() {
  const root = resolve(dirname(fileURLToPath(import.meta.url)), '..', '..')
  const lockPath = join(root, 'scripts', 'deps', 'deps.lock.json')
  const sourcesPath = join(root, '..', 'docs', 'implementation', 'mixstudio-r3', 'sources.json')
  const sources = JSON.parse(readFileSync(sourcesPath, 'utf8'))
  const lock = readLock(root)
  validateLockShape(lock, sources)
  const { verified } = verifyInstalledDeps({ mixstudioRoot: root, lock })
  const policy = readImportPolicy({ mixstudioRoot: root, lock })
  const files = workspaceCodeFiles(root)
  const entries = files.map((file) => ({
    file,
    source: readFileSync(join(root, file), 'utf8'),
  }))
  assertPublicImports(entries, policy)
  console.log(
    JSON.stringify({
      status: 'PASS',
      lock: lockPath,
      packagesVerified: verified.length,
      sdk: `${lock.packages['@kaicreator/domain-harness'].artifactName}@${lock.packages['@kaicreator/domain-harness'].version}`,
      filesScanned: files.length,
    }),
  )
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  main().catch((error) => {
    console.error(
      JSON.stringify({
        status: 'FAIL',
        code: error?.code ?? 'DEPS_VERIFY_FAILED',
        message: error?.message ?? String(error),
      }),
    )
    process.exitCode = 1
  })
}
