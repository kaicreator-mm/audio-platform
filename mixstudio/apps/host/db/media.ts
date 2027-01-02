import { createHash, randomUUID } from 'node:crypto'
import {
  closeSync,
  cpSync,
  existsSync,
  fsyncSync,
  mkdirSync,
  openSync,
  readFileSync,
  readSync,
  readdirSync,
  renameSync,
  rmSync,
  statSync,
  writeSync,
} from 'node:fs'
import { dirname, join } from 'node:path'
import { HostDbError, storageFull } from './errors.ts'

export const ID_PATTERN = /^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$/u
export const DIGEST_PATTERN = /^[a-f0-9]{64}$/u

export interface MediaFaults {
  /** Write only this many bytes and fail with STORAGE_FULL, simulating a partial disk-full write. */
  failWriteAfterBytes?: number
  /** Fail with STORAGE_FULL after the content blob has been renamed into place. */
  failAfterBlobWrite?: boolean
  /** Fail with STORAGE_FULL just before the database transaction commits. */
  failBeforeDbCommit?: boolean
}

export interface MediaWriteOptions {
  faults?: MediaFaults
}

export interface MediaWriteResult {
  digest: string
  created: boolean
  path: string
}

export interface MediaBlobInfo {
  digest: string
  path: string
  size: number
}

export function sha256Hex(value: string | Uint8Array): string {
  return createHash('sha256').update(value).digest('hex')
}

export function assertProjectId(projectId: unknown): string {
  if (typeof projectId !== 'string' || !ID_PATTERN.test(projectId)) {
    throw new HostDbError('INVALID_SCHEMA', 'invalid project id', { object: 'project' })
  }
  return projectId
}

export function assertDigest(digest: unknown): string {
  if (typeof digest !== 'string' || !DIGEST_PATTERN.test(digest)) {
    throw new HostDbError('INVALID_SCHEMA', 'invalid media digest', { object: 'media' })
  }
  return digest
}

function writeAll(fd: number, bytes: Uint8Array): void {
  let offset = 0
  while (offset < bytes.byteLength) {
    const written = writeSync(fd, bytes, offset, bytes.byteLength - offset)
    if (written <= 0) throw new Error('MEDIA_SHORT_WRITE')
    offset += written
  }
}

function readRangeFromFile(path: string, start: number, end: number): Uint8Array {
  const fd = openSync(path, 'r')
  try {
    const buffer = new Uint8Array(end - start)
    let offset = 0
    while (offset < buffer.byteLength) {
      const read = readSync(fd, buffer, offset, buffer.byteLength - offset, start + offset)
      if (read <= 0) throw new HostDbError('MEDIA_CORRUPT', 'short media read', { object: path })
      offset += read
    }
    return buffer
  } finally {
    closeSync(fd)
  }
}

export class MediaStore {
  readonly root: string

  constructor(root: string) {
    this.root = root
  }

  projectDir(projectId: string): string {
    return join(this.root, assertProjectId(projectId))
  }

  objectsDir(projectId: string): string {
    return join(this.projectDir(projectId), 'objects')
  }

  tmpDir(projectId: string): string {
    return join(this.projectDir(projectId), 'tmp')
  }

  objectPath(projectId: string, digest: string): string {
    const safeDigest = assertDigest(digest)
    return join(this.objectsDir(projectId), safeDigest.slice(0, 2), safeDigest)
  }

  blobExists(projectId: string, digest: string): boolean {
    return existsSync(this.objectPath(projectId, digest))
  }

  blobSize(projectId: string, digest: string): number | null {
    const path = this.objectPath(projectId, digest)
    if (!existsSync(path)) return null
    return statSync(path).size
  }

  writeBlob(
    projectId: string,
    bytes: Uint8Array,
    options: MediaWriteOptions = {},
  ): MediaWriteResult {
    const digest = sha256Hex(bytes)
    const path = this.objectPath(projectId, digest)
    if (existsSync(path)) {
      if (statSync(path).size !== bytes.byteLength) {
        throw new HostDbError('MEDIA_CORRUPT', `stored blob size mismatch for ${digest}`, {
          object: digest,
        })
      }
      return { digest, created: false, path }
    }
    const faults = options.faults ?? {}
    const tmpDir = this.tmpDir(projectId)
    const tmpPath = join(tmpDir, `${randomUUID()}.part`)
    mkdirSync(tmpDir, { recursive: true })
    let fd: number | null = null
    let renamed = false
    try {
      fd = openSync(tmpPath, 'wx')
      const limit = faults.failWriteAfterBytes
      if (typeof limit === 'number') {
        const partial = Math.max(0, Math.min(bytes.byteLength, Math.floor(limit)))
        if (partial > 0) writeAll(fd, bytes.subarray(0, partial))
        if (partial < bytes.byteLength) throw storageFull('media', 'simulated disk full during write')
      } else if (bytes.byteLength > 0) {
        writeAll(fd, bytes)
      }
      fsyncSync(fd)
      closeSync(fd)
      fd = null
      mkdirSync(dirname(path), { recursive: true })
      try {
        renameSync(tmpPath, path)
        renamed = true
      } catch (error) {
        if (existsSync(path)) {
          rmSync(tmpPath, { force: true })
          if (statSync(path).size !== bytes.byteLength) {
            throw new HostDbError('MEDIA_CORRUPT', `stored blob size mismatch for ${digest}`, {
              object: digest,
            })
          }
          return { digest, created: false, path }
        }
        throw error
      }
      try {
        const dirFd = openSync(dirname(path), 'r')
        try {
          fsyncSync(dirFd)
        } finally {
          closeSync(dirFd)
        }
      } catch {
        // directory fsync is best-effort on Windows
      }
      if (faults.failAfterBlobWrite) {
        throw storageFull('media', 'simulated failure after blob rename')
      }
      return { digest, created: true, path }
    } catch (error) {
      if (fd !== null) {
        try {
          closeSync(fd)
        } catch {
          // ignore close failure while unwinding
        }
      }
      try {
        rmSync(tmpPath, { force: true })
      } catch {
        // ignore temp cleanup failure
      }
      if (renamed) {
        try {
          rmSync(path, { force: true })
        } catch {
          // best-effort cleanup of a blob whose write did not complete
        }
      }
      if (error instanceof HostDbError) throw error
      const code = (error as NodeJS.ErrnoException).code
      if (code === 'ENOSPC' || code === 'EDQUOT') throw storageFull('media', String(error))
      throw new HostDbError('INVALID_STATE', `media write failed: ${String(error)}`, {
        object: 'media',
      })
    }
  }

  readBlob(projectId: string, digest: string): Uint8Array {
    const path = this.objectPath(projectId, digest)
    if (!existsSync(path)) {
      throw new HostDbError('MEDIA_CORRUPT', `media blob missing for ${digest}`, { object: digest })
    }
    return new Uint8Array(readFileSync(path))
  }

  readRange(projectId: string, digest: string, start: number, end: number): Uint8Array {
    const path = this.objectPath(projectId, digest)
    if (!existsSync(path)) {
      throw new HostDbError('MEDIA_CORRUPT', `media blob missing for ${digest}`, { object: digest })
    }
    const size = statSync(path).size
    if (start < 0 || end <= start || end > size) {
      throw new HostDbError('INVALID_SCHEMA', 'invalid media byte range', { object: 'range' })
    }
    return readRangeFromFile(path, start, end)
  }

  removeBlob(projectId: string, digest: string): boolean {
    const path = this.objectPath(projectId, digest)
    if (!existsSync(path)) return false
    rmSync(path, { force: true })
    return true
  }

  listBlobs(projectId: string): MediaBlobInfo[] {
    const dir = this.objectsDir(projectId)
    if (!existsSync(dir)) return []
    const blobs: MediaBlobInfo[] = []
    for (const prefix of readdirSync(dir, { withFileTypes: true })) {
      if (!prefix.isDirectory()) continue
      const prefixDir = join(dir, prefix.name)
      for (const entry of readdirSync(prefixDir, { withFileTypes: true })) {
        if (!entry.isFile()) continue
        if (!DIGEST_PATTERN.test(entry.name)) continue
        const path = join(prefixDir, entry.name)
        blobs.push({ digest: entry.name, path, size: statSync(path).size })
      }
    }
    blobs.sort((left, right) => left.digest.localeCompare(right.digest))
    return blobs
  }

  cleanTmp(projectId: string): string[] {
    const dir = this.tmpDir(projectId)
    if (!existsSync(dir)) return []
    const removed: string[] = []
    for (const entry of readdirSync(dir, { withFileTypes: true })) {
      if (!entry.isFile()) continue
      rmSync(join(dir, entry.name), { force: true })
      removed.push(entry.name)
    }
    return removed.sort()
  }

  copyAll(destRoot: string): void {
    if (!existsSync(this.root)) {
      mkdirSync(destRoot, { recursive: true })
      return
    }
    cpSync(this.root, destRoot, { recursive: true, force: true })
  }
}
