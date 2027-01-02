/** Controlled MixStudio IO: de-file endpoints, de-executor tools and audio worker bridge. */
import { lstatSync, realpathSync, statSync } from 'node:fs'
import { isAbsolute, join, relative, resolve } from 'node:path'
import { probeMedia as deProbeMedia } from '@kaicreator/de-core/media'
import type { MediaMetadata, MediaStream } from '@kaicreator/de-core/media'
import {
  check as executorCheck,
  local as localExecutor,
  run as executorRun,
} from '@kaicreator/de-executor'
import type { ExecutorReceipt, ExecutorTarget } from '@kaicreator/de-executor'
import {
  list as fileList,
  local as localFile,
  read as fileRead,
  stat as fileStat,
} from '@kaicreator/de-file'
import type { FileEndpoint, FileMetadata } from '@kaicreator/de-file'

export type { ExecutorReceipt, FileMetadata, MediaMetadata, MediaStream }

export const WORKER_SCHEMA = 'mixstudio/audio-worker/v1'
export const AUDIO_CAPABILITY_IDS = [
  'media.probe',
  'audio.effect.gain.ffmpeg',
  'audio.waveform.read',
  'audio.waveform.write',
] as const
export type AudioCapabilityId = (typeof AUDIO_CAPABILITY_IDS)[number]

const KNOWN_CAPABILITIES = new Set<string>(AUDIO_CAPABILITY_IDS)
const PROJECT_ID = /^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$/u
const TOOL_NAME = /^[A-Za-z0-9_.-]+$/u
const RESERVED_SEGMENT =
  /^(?:con|prn|aux|nul|clock\$|conin\$|conout\$|com[1-9]|lpt[1-9])(?:\.|$)/iu
const INVALID_SEGMENT = /[\\:\x00-\x1f\x7f-\x9f<>?"|*\u2028\u2029]/u
const DEFAULT_PROBE_TIMEOUT_MS = 15_000
const DEFAULT_WORKER_TIMEOUT_MS = 30_000
const MAX_TIMEOUT_MS = 120_000
const DEFAULT_MAX_READ_BYTES = 64 * 1024 * 1024
const MAX_READ_BYTES_LIMIT = 1024 * 1024 * 1024
const MAX_SAMPLES = 480_000
const WORKER_ENV = {
  PYTHONDONTWRITEBYTECODE: '1',
  PYTHONIOENCODING: 'utf-8',
  PYTHONUTF8: '1',
}

export class IoError extends Error {
  readonly code: string

  constructor(code: string, message: string = code) {
    super(`${code}: ${message}`)
    this.name = 'IoError'
    this.code = code
  }
}

export interface ProjectIoConfig {
  readonly projectsRoot: string
  readonly pythonPath: string
  readonly workerEntry: string
  readonly ffmpegPath?: string
  readonly ffprobePath?: string
  readonly probeTimeoutMs?: number
  readonly workerTimeoutMs?: number
  readonly maxReadBytes?: number
  readonly executorTarget?: string
}

export interface BoundProject {
  readonly projectId: string
  readonly root: string
}

export interface OperationOptions {
  readonly timeoutMs?: number
  readonly signal?: AbortSignal
}

export type ProbeOptions = OperationOptions
export type WorkerOperationOptions = OperationOptions

export interface RunCapabilityRequest {
  readonly capabilityId: string
  readonly source?: string
  readonly parameters?: Record<string, unknown>
}

export interface AudioCapabilityResult {
  readonly capabilityId: string
  readonly payload: Record<string, unknown>
  readonly artifactUris: string[]
  readonly measurements: Record<string, unknown>
}

export interface WaveformWriteInput {
  readonly output: string
  readonly sampleRate: number
  readonly channels: number
  readonly samples: readonly number[]
}

export interface WaveformReadInput {
  readonly source: string
  readonly points?: number
}

export interface GainInput {
  readonly source: string
  readonly output: string
  readonly gainDb: number
}

interface WorkerSuccess {
  readonly ok: true
  readonly capabilityId: string
  readonly result: {
    readonly payload: Record<string, unknown>
    readonly artifactUris: string[]
    readonly measurements: Record<string, unknown>
  }
}

interface WorkerFailure {
  readonly ok: false
  readonly error: { readonly code: string; readonly message: string }
}

type WorkerResponse = WorkerSuccess | WorkerFailure

function fail(code: string, message: string = code): never {
  throw new IoError(code, message)
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value)
}

function codeOf(error: unknown): string | undefined {
  if (error instanceof IoError) return error.code
  if (isRecord(error) && typeof error.code === 'string') return error.code
  return undefined
}

function toIoError(error: unknown, fallback: string): IoError {
  if (error instanceof IoError) return error
  const rawCode = codeOf(error)
  const code = rawCode === 'OUT_OF_SCOPE' ? 'PATH_OUT_OF_SCOPE' : (rawCode ?? fallback)
  const message = error instanceof Error ? error.message : String(error)
  return new IoError(code, message)
}

function requireAbsoluteDirectory(value: unknown, label: string): string {
  if (typeof value !== 'string' || value.length === 0 || value.includes('\0')) {
    fail('INVALID_CONFIG', `${label} must be an absolute directory path`)
  }
  if (!isAbsolute(value)) fail('INVALID_CONFIG', `${label} must be absolute`)
  let info: ReturnType<typeof statSync>
  try {
    info = statSync(value)
  } catch {
    fail('INVALID_CONFIG', `${label} does not exist`)
  }
  if (!info.isDirectory()) fail('INVALID_CONFIG', `${label} must be a directory`)
  return realpathSync(value)
}

function requireAbsoluteFile(value: unknown, label: string): string {
  if (typeof value !== 'string' || value.length === 0 || value.includes('\0')) {
    fail('INVALID_CONFIG', `${label} must be an absolute file path`)
  }
  if (!isAbsolute(value)) fail('INVALID_CONFIG', `${label} must be absolute`)
  let info: ReturnType<typeof statSync>
  try {
    info = statSync(value)
  } catch {
    fail('INVALID_CONFIG', `${label} does not exist`)
  }
  if (!info.isFile()) fail('INVALID_CONFIG', `${label} must be a file`)
  return resolve(value)
}

function validateBoundTool(value: unknown, label: string): string {
  if (typeof value !== 'string' || value.length === 0 || value.length > 4096) {
    fail('INVALID_CONFIG', `${label} must be a bounded tool path`)
  }
  for (const char of value) {
    const code = char.charCodeAt(0)
    if (code < 32 || code === 127) fail('INVALID_CONFIG', `${label} contains control characters`)
  }
  if (value.startsWith('-')) fail('INVALID_CONFIG', `${label} must not start with '-'`)
  if (value.includes('/') || value.includes('\\') || value.includes(':')) {
    if (!isAbsolute(value)) {
      fail('INVALID_CONFIG', `${label} must be absolute when it contains a path`)
    }
    return value
  }
  if (!TOOL_NAME.test(value)) fail('INVALID_CONFIG', `${label} is not a valid executable name`)
  return value
}

function validateConfigTimeout(
  value: number | undefined,
  fallback: number,
  label: string,
): number {
  const timeout = value === undefined ? fallback : value
  if (
    typeof timeout !== 'number' ||
    !Number.isSafeInteger(timeout) ||
    timeout < 1 ||
    timeout > MAX_TIMEOUT_MS
  ) {
    fail('INVALID_CONFIG', `${label} must be an integer between 1 and ${MAX_TIMEOUT_MS}`)
  }
  return timeout
}

function validateProjectId(value: unknown): string {
  if (typeof value !== 'string' || !PROJECT_ID.test(value) || RESERVED_SEGMENT.test(value)) {
    fail('INVALID_PROJECT', 'projectId must match [A-Za-z0-9][A-Za-z0-9._-]{0,63}')
  }
  return value
}

function validateRelativePath(value: unknown, label: string, allowRoot = false): string {
  if (typeof value !== 'string') fail('PATH_OUT_OF_SCOPE', `${label} must be a relative path`)
  if (value.length > 1024) fail('PATH_OUT_OF_SCOPE', `${label} is too long`)
  if (allowRoot && value === '') return ''
  if (value.length === 0) fail('PATH_OUT_OF_SCOPE', `${label} must not be empty`)
  if (value.includes('\0') || value.includes('\\')) {
    fail('PATH_OUT_OF_SCOPE', `${label} contains forbidden characters`)
  }
  if (value.startsWith('/') || /^[A-Za-z]:/u.test(value)) {
    fail('PATH_OUT_OF_SCOPE', `${label} must be a relative path`)
  }
  for (const segment of value.split('/')) {
    if (segment.length === 0 || segment.length > 255) {
      fail('PATH_OUT_OF_SCOPE', `${label} has an invalid path segment`)
    }
    if (segment === '.' || segment === '..') {
      fail('PATH_OUT_OF_SCOPE', `${label} must not contain traversal segments`)
    }
    if (
      /[. ]$/u.test(segment) ||
      INVALID_SEGMENT.test(segment) ||
      RESERVED_SEGMENT.test(segment)
    ) {
      fail('PATH_OUT_OF_SCOPE', `${label} has an invalid path segment`)
    }
  }
  return value
}

function parseWorkerResponse(raw: string): WorkerResponse {
  let data: unknown
  try {
    data = JSON.parse(raw)
  } catch {
    throw new IoError('WORKER_PROTOCOL', 'audio worker returned invalid JSON')
  }
  if (!isRecord(data) || data.schema !== WORKER_SCHEMA || typeof data.ok !== 'boolean') {
    throw new IoError('WORKER_PROTOCOL', 'audio worker response envelope is invalid')
  }
  if (data.ok === false) {
    const error = data.error
    if (
      !isRecord(error) ||
      typeof error.code !== 'string' ||
      error.code.length === 0 ||
      typeof error.message !== 'string'
    ) {
      throw new IoError('WORKER_PROTOCOL', 'audio worker error payload is invalid')
    }
    return { ok: false, error: { code: error.code, message: error.message } }
  }
  const capabilityId = data.capabilityId
  const result = data.result
  if (typeof capabilityId !== 'string' || !isRecord(result)) {
    throw new IoError('WORKER_PROTOCOL', 'audio worker result envelope is invalid')
  }
  if (!isRecord(result.payload) || !isRecord(result.measurements)) {
    throw new IoError('WORKER_PROTOCOL', 'audio worker result objects are invalid')
  }
  if (!Array.isArray(result.artifactUris)) {
    throw new IoError('WORKER_PROTOCOL', 'audio worker artifact list is invalid')
  }
  const artifactUris: string[] = []
  for (const uri of result.artifactUris) {
    if (typeof uri !== 'string') {
      throw new IoError('WORKER_PROTOCOL', 'audio worker artifact path is invalid')
    }
    artifactUris.push(uri)
  }
  return {
    ok: true,
    capabilityId,
    result: {
      payload: result.payload,
      artifactUris,
      measurements: result.measurements,
    },
  }
}

const RIFF_MAGIC = Buffer.from('RIFF', 'ascii')
const WAVE_MAGIC = Buffer.from('WAVE', 'ascii')

async function validateWavStream(
  chunks: AsyncIterable<Uint8Array>,
  maxBytes: number,
): Promise<void> {
  let total = 0
  let pending = Buffer.alloc(0)
  let state: 'header' | 'chunks' | 'done' = 'header'
  let offset = 0
  let declaredEnd = 0
  let skip = 0
  let foundFmt = false
  let foundData = false

  const process = (bytes: Buffer): void => {
    let index = 0
    while (index < bytes.byteLength) {
      if (state === 'done') return
      if (skip > 0) {
        const take = Math.min(skip, bytes.byteLength - index)
        index += take
        skip -= take
        offset += take
        continue
      }
      if (state === 'header') {
        const need = 12 - pending.byteLength
        const take = Math.min(need, bytes.byteLength - index)
        pending = Buffer.concat([pending, bytes.subarray(index, index + take)])
        index += take
        offset += take
        if (pending.byteLength === 12) {
          if (
            !pending.subarray(0, 4).equals(RIFF_MAGIC) ||
            !pending.subarray(8, 12).equals(WAVE_MAGIC)
          ) {
            fail('INVALID_MEDIA', 'not a RIFF/WAVE file')
          }
          const riffSize = pending.readUInt32LE(4)
          if (riffSize === 0xffffffff) {
            fail('INVALID_MEDIA', 'wav streaming size sentinel is unsupported')
          }
          if (riffSize < 4) fail('INVALID_MEDIA', 'wav RIFF size is invalid')
          declaredEnd = 8 + riffSize
          pending = Buffer.alloc(0)
          state = 'chunks'
        }
        continue
      }
      if (pending.byteLength === 0 && offset >= declaredEnd) {
        state = 'done'
        continue
      }
      const need = 8 - pending.byteLength
      const take = Math.min(need, bytes.byteLength - index)
      pending = Buffer.concat([pending, bytes.subarray(index, index + take)])
      index += take
      offset += take
      if (pending.byteLength === 8) {
        const id = pending.subarray(0, 4).toString('ascii')
        const size = pending.readUInt32LE(4)
        if (size === 0xffffffff) {
          fail('INVALID_MEDIA', `streaming size sentinel on chunk ${id}`)
        }
        const dataStart = offset
        if (dataStart + size > declaredEnd) {
          fail('INVALID_MEDIA', 'wav chunk exceeds declared RIFF size')
        }
        if (id === 'fmt ') {
          if (foundFmt) fail('INVALID_MEDIA', 'duplicate fmt chunk')
          if (size < 16) fail('INVALID_MEDIA', 'fmt chunk is too short')
          foundFmt = true
        } else if (id === 'data') {
          if (foundData) fail('INVALID_MEDIA', 'duplicate data chunk')
          if (size === 0) fail('INVALID_MEDIA', 'wav data chunk is empty')
          foundData = true
        }
        skip = size + (size % 2)
        pending = Buffer.alloc(0)
      }
    }
  }

  for await (const chunk of chunks) {
    if (!(chunk instanceof Uint8Array)) fail('IO_FAILED', 'de-file stream returned a non-byte chunk')
    total += chunk.byteLength
    if (total > maxBytes) fail('LIMIT', `media file exceeds ${maxBytes} bytes`)
    process(Buffer.isBuffer(chunk) ? chunk : Buffer.from(chunk))
  }
  if (state === 'header') {
    if (pending.byteLength > 0 && pending.subarray(0, 4).equals(RIFF_MAGIC)) {
      fail('TRUNCATED', 'wav header is truncated')
    }
    fail('INVALID_MEDIA', 'wav header is incomplete')
  }
  if (state === 'chunks' && pending.byteLength > 0 && offset - pending.byteLength + 8 <= declaredEnd) {
    fail('TRUNCATED', 'wav chunk header is truncated')
  }
  if (total < declaredEnd) {
    fail('TRUNCATED', `wav RIFF declares ${declaredEnd} bytes, file has ${total}`)
  }
  if (!foundFmt || !foundData) fail('INVALID_MEDIA', 'wav is missing fmt or data chunk')
}

export class ProjectIo {
  readonly #projectsRoot: string
  readonly #pythonPath: string
  readonly #workerEntry: string
  readonly #ffmpegPath: string
  readonly #ffprobePath: string
  readonly #probeTimeoutMs: number
  readonly #workerTimeoutMs: number
  readonly #maxReadBytes: number
  readonly #executorTarget: string
  readonly #endpoints = new Map<string, FileEndpoint>()
  readonly #roots = new Map<string, string>()
  readonly #targets = new Map<string, ExecutorTarget>()

  constructor(config: ProjectIoConfig) {
    if (!isRecord(config)) fail('INVALID_CONFIG', 'config must be an object')
    this.#projectsRoot = requireAbsoluteDirectory(config.projectsRoot, 'projectsRoot')
    this.#pythonPath = requireAbsoluteFile(config.pythonPath, 'pythonPath')
    this.#workerEntry = requireAbsoluteFile(config.workerEntry, 'workerEntry')
    this.#ffmpegPath = validateBoundTool(config.ffmpegPath ?? 'ffmpeg', 'ffmpegPath')
    this.#ffprobePath = validateBoundTool(config.ffprobePath ?? 'ffprobe', 'ffprobePath')
    this.#probeTimeoutMs = validateConfigTimeout(
      config.probeTimeoutMs,
      DEFAULT_PROBE_TIMEOUT_MS,
      'probeTimeoutMs',
    )
    this.#workerTimeoutMs = validateConfigTimeout(
      config.workerTimeoutMs,
      DEFAULT_WORKER_TIMEOUT_MS,
      'workerTimeoutMs',
    )
    const maxReadBytes = config.maxReadBytes ?? DEFAULT_MAX_READ_BYTES
    if (
      typeof maxReadBytes !== 'number' ||
      !Number.isSafeInteger(maxReadBytes) ||
      maxReadBytes < 1 ||
      maxReadBytes > MAX_READ_BYTES_LIMIT
    ) {
      fail('INVALID_CONFIG', `maxReadBytes must be an integer between 1 and ${MAX_READ_BYTES_LIMIT}`)
    }
    this.#maxReadBytes = maxReadBytes
    const target = config.executorTarget ?? 'local'
    if (target !== 'local') fail('UNKNOWN_EXECUTOR', `unsupported executor target: ${target}`)
    this.#executorTarget = target
    this.#targets.set(target, localExecutor())
  }

  bindProject(projectId: string): BoundProject {
    validateProjectId(projectId)
    const known = this.#roots.get(projectId)
    if (known !== undefined) return { projectId, root: known }
    const rootPath = join(this.#projectsRoot, projectId)
    let info: ReturnType<typeof lstatSync>
    try {
      info = lstatSync(rootPath)
    } catch {
      fail('NOT_FOUND', `project directory does not exist: ${projectId}`)
    }
    if (info.isSymbolicLink() || !info.isDirectory()) {
      fail('PATH_OUT_OF_SCOPE', `project root must be a real directory: ${projectId}`)
    }
    const canonical = realpathSync(rootPath)
    const rel = relative(this.#projectsRoot, canonical)
    if (rel !== projectId && rel.toLowerCase() !== projectId.toLowerCase()) {
      fail('PATH_OUT_OF_SCOPE', `project root escapes projectsRoot: ${projectId}`)
    }
    this.#roots.set(projectId, canonical)
    this.#endpoints.set(projectId, localFile(canonical, { readOnly: true }))
    return { projectId, root: canonical }
  }

  #requireBound(projectId: string): string {
    validateProjectId(projectId)
    const root = this.#roots.get(projectId)
    if (root === undefined || !this.#endpoints.has(projectId)) {
      fail('UNKNOWN_PROJECT', `project is not bound: ${projectId}`)
    }
    return root
  }

  async stat(projectId: string, path: string): Promise<FileMetadata | null> {
    this.#requireBound(projectId)
    const relativePath = validateRelativePath(path, 'path')
    try {
      return await fileStat(this.#endpoints, { endpoint: projectId, path: relativePath })
    } catch (error) {
      throw toIoError(error, 'IO_FAILED')
    }
  }

  async list(projectId: string, path: string = ''): Promise<FileMetadata[]> {
    this.#requireBound(projectId)
    const relativePath = validateRelativePath(path, 'path', true)
    try {
      const entries = await fileList(this.#endpoints, {
        endpoint: projectId,
        path: relativePath,
      })
      return [...entries].sort((left, right) => left.name.localeCompare(right.name, 'en'))
    } catch (error) {
      throw toIoError(error, 'IO_FAILED')
    }
  }

  async read(projectId: string, path: string): Promise<Uint8Array> {
    this.#requireBound(projectId)
    const relativePath = validateRelativePath(path, 'path')
    const chunks: Uint8Array[] = []
    let total = 0
    try {
      for await (const chunk of fileRead(this.#endpoints, {
        endpoint: projectId,
        path: relativePath,
      })) {
        if (!(chunk instanceof Uint8Array)) {
          fail('IO_FAILED', 'de-file stream returned a non-byte chunk')
        }
        total += chunk.byteLength
        if (total > this.#maxReadBytes) {
          fail('LIMIT', `read exceeds ${this.#maxReadBytes} bytes`)
        }
        chunks.push(chunk)
      }
    } catch (error) {
      throw toIoError(error, 'IO_FAILED')
    }
    const output = new Uint8Array(total)
    let offset = 0
    for (const chunk of chunks) {
      output.set(chunk, offset)
      offset += chunk.byteLength
    }
    return output
  }

  async #requireFile(
    projectId: string,
    path: string,
    label: string,
  ): Promise<{ root: string; relative: string; absolute: string }> {
    const root = this.#requireBound(projectId)
    const relativePath = validateRelativePath(path, label)
    const info = await this.stat(projectId, relativePath)
    if (info === null) fail('NOT_FOUND', `${label} not found: ${relativePath}`)
    if (info.type !== 'file') fail('NOT_FILE', `${label} is not a file: ${relativePath}`)
    const absolute = join(root, ...relativePath.split('/'))
    let linkInfo: ReturnType<typeof lstatSync>
    try {
      linkInfo = lstatSync(absolute)
    } catch {
      fail('NOT_FOUND', `${label} not found: ${relativePath}`)
    }
    if (linkInfo.isSymbolicLink() || !linkInfo.isFile()) {
      fail('PATH_OUT_OF_SCOPE', `${label} must be a regular file: ${relativePath}`)
    }
    return { root, relative: relativePath, absolute }
  }

  #receiptError(receipt: ExecutorReceipt, fallback: string): IoError {
    if (receipt.status === 'timeout' || receipt.code === 'TIMEOUT') {
      return new IoError('TIMEOUT', receipt.stderr || 'executor timed out')
    }
    if (receipt.status === 'cancelled' || receipt.code === 'CANCELLED') {
      return new IoError('CANCELLED', receipt.stderr || 'executor cancelled')
    }
    if (receipt.status === 'limit' || receipt.code === 'LIMIT') {
      return new IoError('LIMIT', receipt.stderr || 'executor output limit exceeded')
    }
    if (receipt.code !== undefined) return new IoError(receipt.code, receipt.stderr || receipt.code)
    return new IoError(
      fallback,
      receipt.stderr || `executor exit ${String(receipt.exitCode)}`,
    )
  }

  #operationTimeout(value: number | undefined, fallback: number, label: string): number {
    const timeout = value === undefined ? fallback : value
    if (
      typeof timeout !== 'number' ||
      !Number.isSafeInteger(timeout) ||
      timeout < 1 ||
      timeout > MAX_TIMEOUT_MS
    ) {
      fail('INVALID_REQUEST', `${label} must be an integer between 1 and ${MAX_TIMEOUT_MS}`)
    }
    return timeout
  }

  async checkExecutor(signal?: AbortSignal): Promise<ExecutorReceipt> {
    if (signal?.aborted) fail('CANCELLED', 'executor check cancelled')
    let receipt: ExecutorReceipt
    try {
      receipt = await executorCheck(this.#targets, { target: this.#executorTarget }, signal)
    } catch (error) {
      throw toIoError(error, 'EXECUTOR_CHECK_FAILED')
    }
    if (signal?.aborted) fail('CANCELLED', 'executor check cancelled')
    if (receipt.status !== 'completed' || receipt.exitCode !== 0) {
      throw this.#receiptError(receipt, 'EXECUTOR_CHECK_FAILED')
    }
    return receipt
  }

  async probeMedia(
    projectId: string,
    path: string,
    options: ProbeOptions = {},
  ): Promise<MediaMetadata> {
    const timeoutMs = this.#operationTimeout(
      options.timeoutMs,
      this.#probeTimeoutMs,
      'probeTimeoutMs',
    )
    const signal = options.signal
    if (signal?.aborted) fail('CANCELLED', 'media probe cancelled')
    const file = await this.#requireFile(projectId, path, 'media path')
    if (signal?.aborted) fail('CANCELLED', 'media probe cancelled')
    const executor = this.#targets.get(this.#executorTarget)
    if (executor === undefined) {
      fail('UNKNOWN_EXECUTOR', `executor target is not bound: ${this.#executorTarget}`)
    }
    let metadata: MediaMetadata
    try {
      metadata = await deProbeMedia(
        { executor, program: this.#ffprobePath, timeoutMs },
        file.absolute,
        signal,
      )
    } catch (error) {
      throw toIoError(error, 'PROBE_FAILED')
    }
    if (signal?.aborted) fail('CANCELLED', 'media probe cancelled')
    if (metadata.format.split(',').includes('wav')) {
      try {
        await validateWavStream(
          fileRead(this.#endpoints, { endpoint: projectId, path: file.relative }),
          this.#maxReadBytes,
        )
      } catch (error) {
        throw toIoError(error, 'IO_FAILED')
      }
    }
    return metadata
  }

  async probeWithWorker(
    projectId: string,
    source: string,
    options: WorkerOperationOptions = {},
  ): Promise<AudioCapabilityResult> {
    return this.runCapability(projectId, { capabilityId: 'media.probe', source }, options)
  }

  async writeWaveform(
    projectId: string,
    input: WaveformWriteInput,
    options: WorkerOperationOptions = {},
  ): Promise<AudioCapabilityResult> {
    return this.runCapability(
      projectId,
      {
        capabilityId: 'audio.waveform.write',
        parameters: {
          output_uri: input.output,
          sample_rate: input.sampleRate,
          channels: input.channels,
          samples: [...input.samples],
        },
      },
      options,
    )
  }

  async readWaveform(
    projectId: string,
    input: WaveformReadInput,
    options: WorkerOperationOptions = {},
  ): Promise<AudioCapabilityResult> {
    if (input.points !== undefined) {
      return this.runCapability(
        projectId,
        {
          capabilityId: 'audio.waveform.read',
          source: input.source,
          parameters: { points: input.points },
        },
        options,
      )
    }
    return this.runCapability(
      projectId,
      { capabilityId: 'audio.waveform.read', source: input.source },
      options,
    )
  }

  async applyGain(
    projectId: string,
    input: GainInput,
    options: WorkerOperationOptions = {},
  ): Promise<AudioCapabilityResult> {
    return this.runCapability(
      projectId,
      {
        capabilityId: 'audio.effect.gain.ffmpeg',
        source: input.source,
        parameters: { output_uri: input.output, gain_db: input.gainDb },
      },
      options,
    )
  }

  async runCapability(
    projectId: string,
    request: RunCapabilityRequest,
    options: WorkerOperationOptions = {},
  ): Promise<AudioCapabilityResult> {
    if (!isRecord(request)) fail('INVALID_REQUEST', 'capability request must be an object')
    const capabilityId = request.capabilityId
    if (typeof capabilityId !== 'string' || !KNOWN_CAPABILITIES.has(capabilityId)) {
      fail('UNKNOWN_CAPABILITY', `unknown audio capability: ${String(capabilityId)}`)
    }
    const timeoutMs = this.#operationTimeout(
      options.timeoutMs,
      this.#workerTimeoutMs,
      'workerTimeoutMs',
    )
    const signal = options.signal
    if (signal?.aborted) fail('CANCELLED', 'audio operation cancelled')
    const root = this.#requireBound(projectId)
    const hasSource = request.source !== undefined
    const sourceRelative = hasSource ? validateRelativePath(request.source, 'source') : undefined
    if (capabilityId === 'audio.waveform.write') {
      if (hasSource) fail('INVALID_REQUEST', 'audio.waveform.write does not take a source')
    } else if (sourceRelative === undefined) {
      fail('INVALID_REQUEST', `${capabilityId} requires a source path`)
    }
    const parameters = request.parameters ?? {}
    if (!isRecord(parameters)) fail('INVALID_REQUEST', 'parameters must be an object')
    let expectedOutput: string | undefined
    if (capabilityId === 'audio.effect.gain.ffmpeg' || capabilityId === 'audio.waveform.write') {
      const outputRaw = parameters.output_uri
      if (typeof outputRaw !== 'string' || outputRaw.length === 0) {
        fail('INVALID_REQUEST', 'output_uri must be a non-empty relative path')
      }
      expectedOutput = validateRelativePath(outputRaw, 'output_uri')
      const existing = await this.stat(projectId, expectedOutput)
      if (existing !== null) fail('CONFLICT', `output already exists: ${expectedOutput}`)
    }
    if (capabilityId === 'audio.waveform.write') {
      const samples = parameters.samples
      if (!Array.isArray(samples) || samples.length === 0 || samples.length > MAX_SAMPLES) {
        fail('INVALID_REQUEST', `samples must contain between 1 and ${MAX_SAMPLES} numbers`)
      }
    }
    if (sourceRelative !== undefined) {
      await this.#requireFile(projectId, sourceRelative, 'source')
    }
    if (signal?.aborted) fail('CANCELLED', 'audio operation cancelled')
    const envelope: Record<string, unknown> = {
      schema: WORKER_SCHEMA,
      root,
      capabilityId,
      tools: { ffmpeg: this.#ffmpegPath, ffprobe: this.#ffprobePath },
      timeoutMs: Math.max(1, timeoutMs - 250),
    }
    if (sourceRelative !== undefined) envelope.source = sourceRelative
    if (request.parameters !== undefined) envelope.parameters = parameters
    let receipt: ExecutorReceipt
    try {
      receipt = await executorRun(
        this.#targets,
        {
          target: this.#executorTarget,
          program: this.#pythonPath,
          args: [this.#workerEntry],
          cwd: root,
          stdin: JSON.stringify(envelope),
          timeoutMs,
          env: WORKER_ENV,
        },
        signal,
      )
    } catch (error) {
      throw toIoError(error, 'WORKER_FAILED')
    }
    return this.#parseWorkerReceipt(projectId, receipt, capabilityId, expectedOutput)
  }

  async #parseWorkerReceipt(
    projectId: string,
    receipt: ExecutorReceipt,
    capabilityId: string,
    expectedOutput: string | undefined,
  ): Promise<AudioCapabilityResult> {
    if (receipt.status === 'timeout') {
      throw new IoError('TIMEOUT', receipt.stderr || 'audio worker timed out')
    }
    if (receipt.status === 'cancelled') {
      throw new IoError('CANCELLED', receipt.stderr || 'audio worker cancelled')
    }
    if (receipt.status === 'limit') {
      throw new IoError('LIMIT', receipt.stderr || 'audio worker output limit exceeded')
    }
    let parsed: WorkerResponse | undefined
    if (receipt.stdout.trim().length > 0) {
      try {
        parsed = parseWorkerResponse(receipt.stdout)
      } catch (error) {
        if (receipt.status === 'completed' && receipt.exitCode === 0) throw error
      }
    }
    if (parsed !== undefined && !parsed.ok) {
      throw new IoError(parsed.error.code, parsed.error.message)
    }
    if (receipt.status !== 'completed' || receipt.exitCode !== 0) {
      throw this.#receiptError(receipt, 'WORKER_FAILED')
    }
    if (parsed === undefined) {
      throw new IoError('WORKER_PROTOCOL', 'audio worker returned no response')
    }
    if (parsed.capabilityId !== capabilityId) {
      throw new IoError(
        'WORKER_PROTOCOL',
        `audio worker capability mismatch: ${parsed.capabilityId}`,
      )
    }
    if (expectedOutput !== undefined && !parsed.result.artifactUris.includes(expectedOutput)) {
      throw new IoError('WORKER_PROTOCOL', `audio worker omitted artifact: ${expectedOutput}`)
    }
    for (const artifact of parsed.result.artifactUris) {
      const relativePath = validateRelativePath(artifact, 'artifactUri')
      const info = await this.stat(projectId, relativePath)
      if (info === null || info.type !== 'file' || info.size === null || info.size === 0) {
        throw new IoError('ARTIFACT_MISSING', `audio worker artifact is missing: ${relativePath}`)
      }
    }
    return {
      capabilityId: parsed.capabilityId,
      payload: parsed.result.payload,
      artifactUris: [...parsed.result.artifactUris],
      measurements: parsed.result.measurements,
    }
  }
}

export function createProjectIo(config: ProjectIoConfig): ProjectIo {
  return new ProjectIo(config)
}
