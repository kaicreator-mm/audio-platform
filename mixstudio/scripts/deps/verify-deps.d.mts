export declare class DepsError extends Error {
  code: string
  constructor(code: string, message: string)
}

export interface DepsSource {
  repo: string
  sha: string
}

export interface DepsLockPackage {
  artifactName: string
  version: string
  source: string
  sourceSha: string
  artifact: string
  sha256: string
  integrity: string
  contentSha256: string
  license: string
  licenseEvidence: string
  allowedImports: string[]
  dependencies: Record<string, string>
  bundled?: string[]
}

export interface DepsLock {
  schema: string
  task: string
  sources: Record<string, DepsSource>
  toolchain: {
    nodeRange: string
    npmRange: string
    observed: { node: string; npm: string }
  }
  rebuild: string[]
  packages: Record<string, DepsLockPackage>
  allowedDeImports: Record<string, string[]>
  consumerImports: string[]
}

export interface ImportPolicy {
  rootDir: string
  allowed: Record<string, string[]>
  declared: Set<string>
}

export interface ImportViolation {
  file: string
  specifier: string
  code: string
  reason: string
}

export declare function readLock(mixstudioRoot: string): DepsLock
export declare function validateLockShape(
  lock: DepsLock,
  sources?: Record<string, string>,
): void
export declare function sha256File(path: string): string
export declare function treeDigest(dir: string): string
export declare function verifyArtifactDigest(
  entry: DepsLockPackage,
  artifactPath: string,
): { sha256: string; integrity: string }
export declare function verifyPackageTree(entry: DepsLockPackage, packageDir: string): string
export declare function verifyInstalledDeps(options: {
  mixstudioRoot: string
  lock?: DepsLock
  nodeModulesRoot?: string
  packageNames?: string[]
  verifyArtifacts?: boolean
}): { verified: string[] }
export declare function readImportPolicy(options: {
  mixstudioRoot: string
  lock?: DepsLock
}): ImportPolicy
export declare function scanSources(
  entries: Array<{ file: string; source: string }>,
  policy: ImportPolicy,
): ImportViolation[]
export declare function assertPublicImports(
  entries: Array<{ file: string; source: string }>,
  policy: ImportPolicy,
): void
export declare function workspaceCodeFiles(mixstudioRoot: string): string[]
