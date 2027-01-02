import assert from 'node:assert/strict'
import { existsSync, mkdirSync, mkdtempSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { IoError, createProjectIo } from '../../packages/io/src/index.ts'
import type { ProjectIo, ProjectIoConfig } from '../../packages/io/src/index.ts'

export const mixstudioRoot = fileURLToPath(new URL('../..', import.meta.url))
export const repoRoot = resolve(mixstudioRoot, '..')
export const workerEntry = join(mixstudioRoot, 'workers', 'audio', 'worker.py')

export function venvPython(): string {
  const candidate =
    process.platform === 'win32'
      ? join(repoRoot, '.venv', 'Scripts', 'python.exe')
      : join(repoRoot, '.venv', 'bin', 'python')
  if (!existsSync(candidate)) throw new Error(`B05_VENV_PYTHON_MISSING ${candidate}`)
  return candidate
}

export interface ProjectContext {
  readonly dir: string
  readonly projectsRoot: string
  readonly projectId: string
  readonly projectRoot: string
  readonly io: ProjectIo
}

export interface ContextOptions {
  readonly ffmpegPath?: string
  readonly ffprobePath?: string
}

export async function withProjectContext<T>(
  prefix: string,
  action: (context: ProjectContext) => Promise<T>,
  options: ContextOptions = {},
): Promise<T> {
  const dir = mkdtempSync(join(tmpdir(), `mixstudio-b05-${prefix}-`))
  const projectsRoot = join(dir, 'projects')
  const projectId = 'proj-a'
  const projectRoot = join(projectsRoot, projectId)
  try {
    mkdirSync(join(projectsRoot, 'proj-a', 'media'), { recursive: true })
    mkdirSync(join(projectsRoot, 'proj-b', 'media'), { recursive: true })
    const config: ProjectIoConfig = {
      projectsRoot,
      pythonPath: venvPython(),
      workerEntry,
      ...(options.ffmpegPath !== undefined ? { ffmpegPath: options.ffmpegPath } : {}),
      ...(options.ffprobePath !== undefined ? { ffprobePath: options.ffprobePath } : {}),
    }
    const io = createProjectIo(config)
    io.bindProject(projectId)
    io.bindProject('proj-b')
    writeFileSync(join(projectsRoot, 'proj-b', 'media', 'secret.txt'), 'project-b-secret')
    return await action({ dir, projectsRoot, projectId, projectRoot, io })
  } finally {
    rmSync(dir, { recursive: true, force: true })
  }
}

export function toneSamples(
  options: { sampleRate?: number; seconds?: number; frequency?: number; amplitude?: number } = {},
): number[] {
  const sampleRate = options.sampleRate ?? 16000
  const seconds = options.seconds ?? 0.25
  const frequency = options.frequency ?? 440
  const amplitude = options.amplitude ?? 0.5
  const frames = Math.round(sampleRate * seconds)
  const samples: number[] = []
  for (let index = 0; index < frames; index += 1) {
    samples.push(amplitude * Math.sin((2 * Math.PI * frequency * index) / sampleRate))
  }
  return samples
}

export async function expectIoError(
  action: () => Promise<unknown>,
  code: string,
): Promise<IoError> {
  try {
    await action()
  } catch (error) {
    assert.ok(error instanceof IoError, `expected IoError, got ${String(error)}`)
    assert.equal(error.code, code, `expected ${code}, got ${error.code}: ${error.message}`)
    return error
  }
  assert.fail(`expected IoError ${code}`)
}

export function asNumber(payload: Record<string, unknown>, key: string): number {
  const value = payload[key]
  assert.equal(typeof value, 'number', `expected numeric payload.${key}, got ${String(value)}`)
  return value as number
}

export function asString(payload: Record<string, unknown>, key: string): string {
  const value = payload[key]
  assert.equal(typeof value, 'string', `expected string payload.${key}, got ${String(value)}`)
  return value as string
}

export function asRecord(value: unknown, label: string): Record<string, unknown> {
  assert.ok(typeof value === 'object' && value !== null && !Array.isArray(value), label)
  return value as Record<string, unknown>
}
