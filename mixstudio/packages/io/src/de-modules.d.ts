/** Minimum ambient declarations for the pinned DE public subpaths consumed by @mixstudio/io. */

declare module '@kaicreator/de-file' {
  export interface FileMetadata {
    name: string
    type: 'dir' | 'file'
    size: number | null
  }

  export interface FileEndpoint {
    stat(path: string): Promise<FileMetadata | null>
    list(path?: string): Promise<FileMetadata[]>
    read(path: string): AsyncIterable<Uint8Array>
    write(path: string, data: Uint8Array | AsyncIterable<Uint8Array>): Promise<void>
  }

  export function local(root: string, options?: { readOnly?: boolean }): FileEndpoint
  export function stat(
    endpoints: ReadonlyMap<string, FileEndpoint>,
    ref: { endpoint: string; path: string },
  ): Promise<FileMetadata | null>
  export function list(
    endpoints: ReadonlyMap<string, FileEndpoint>,
    ref: { endpoint: string; path: string },
  ): Promise<FileMetadata[]>
  export function read(
    endpoints: ReadonlyMap<string, FileEndpoint>,
    ref: { endpoint: string; path: string },
  ): AsyncIterable<Uint8Array>
}

declare module '@kaicreator/de-executor' {
  export interface ExecutorReceipt {
    status: 'completed' | 'failed' | 'timeout' | 'cancelled' | 'limit' | 'unknown'
    exitCode: number | null
    code?: string
    stdout: string
    stderr: string
    durationMs: number
  }

  export interface ExecutorRunRequest {
    program: string
    args?: readonly string[]
    env?: Record<string, string>
    cwd?: string
    stdin?: string | Uint8Array
    timeoutMs?: number
  }

  export interface ExecutorTarget {
    run(request: ExecutorRunRequest, signal?: AbortSignal): Promise<ExecutorReceipt>
    check(signal?: AbortSignal): Promise<ExecutorReceipt>
  }

  export function local(options?: { maxOutput?: number }): ExecutorTarget
  export function check(
    targets: ReadonlyMap<string, ExecutorTarget>,
    input: { target: string },
    signal?: AbortSignal,
  ): Promise<ExecutorReceipt>
  export function run(
    targets: ReadonlyMap<string, ExecutorTarget>,
    input: { target: string } & ExecutorRunRequest,
    signal?: AbortSignal,
  ): Promise<ExecutorReceipt>
}

declare module '@kaicreator/de-core/media' {
  export interface MediaStream {
    index: number
    type: 'audio' | 'video'
    codec: string
    sampleRate?: number
    channels?: number
    width?: number
    height?: number
  }

  export interface MediaMetadata {
    format: string
    durationSeconds: number | null
    streams: MediaStream[]
  }

  export interface MediaProbeExecutor {
    run(
      request: {
        program: string
        args?: readonly string[]
        env?: Record<string, string>
        cwd?: string
        stdin?: string | Uint8Array
        timeoutMs?: number
      },
      signal?: AbortSignal,
    ): Promise<{
      status: 'completed' | 'failed' | 'timeout' | 'cancelled' | 'limit' | 'unknown'
      exitCode: number | null
      code?: string
      stdout: string
      stderr: string
      durationMs: number
    }>
  }

  export function probeMedia(
    options: { executor: MediaProbeExecutor; program?: string; timeoutMs?: number },
    path: string,
    signal?: AbortSignal,
  ): Promise<MediaMetadata>
}
