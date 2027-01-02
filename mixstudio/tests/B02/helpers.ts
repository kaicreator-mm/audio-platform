import assert from 'node:assert/strict'
import { createHash } from 'node:crypto'
import { mkdtempSync, rmSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { openHostDb } from '../../apps/host/db/index.ts'
import type { HostDb, HostDbError } from '../../apps/host/db/index.ts'
import type {
  Clip,
  ClipPatch,
  Command,
  FactValue,
  Plan,
  ProjectSpec,
  Ref,
  Task,
} from '../../packages/ports/src/index.ts'

export const sha256Hex = (value: string | Uint8Array): string =>
  createHash('sha256').update(value).digest('hex')

export const SPEC_AV: ProjectSpec = {
  mode: 'audio-visual',
  fps: { numerator: 25, denominator: 1 },
  sampleRate: 48000,
  durationTicks: 576000,
  width: 1920,
  height: 1080,
}

export const SPEC_AUDIO: ProjectSpec = {
  mode: 'audio',
  sampleRate: 48000,
  durationTicks: 816000,
  channels: 2,
}

export interface TestWorkspace {
  root: string
  dbPath: string
  mediaRoot: string
  rollbackDir: string
  open(options?: { now?: () => number }): HostDb
  cleanup(): void
}

const WORKSPACE_OPEN_STORES = new Map<string, HostDb[]>()

export function createWorkspace(prefix = 'mixstudio-b02-'): TestWorkspace {
  const root = mkdtempSync(join(tmpdir(), prefix))
  const dbPath = join(root, 'host.db')
  const mediaRoot = join(root, 'media')
  const rollbackDir = join(root, 'rollback')
  return {
    root,
    dbPath,
    mediaRoot,
    rollbackDir,
    open(options) {
      const store = options?.now
        ? openHostDb({ dbPath, mediaRoot, now: options.now })
        : openHostDb({ dbPath, mediaRoot })
      const list = WORKSPACE_OPEN_STORES.get(root) ?? []
      list.push(store)
      WORKSPACE_OPEN_STORES.set(root, list)
      return store
    },
    cleanup() {
      const opened = WORKSPACE_OPEN_STORES.get(root) ?? []
      WORKSPACE_OPEN_STORES.delete(root)
      for (const store of opened) {
        try {
          store.close()
        } catch {
          // already closed
        }
      }
      rmSync(root, { recursive: true, force: true, maxRetries: 10, retryDelay: 50 })
    },
  }
}

export function createProject(
  store: HostDb,
  id = 'proj-a',
  options: { name?: string; mode?: 'audio-visual' | 'audio'; spec?: ProjectSpec } = {},
): { id: string; rev: number } {
  const spec = options.spec ?? (options.mode === 'audio' ? SPEC_AUDIO : SPEC_AV)
  return store.createProject({
    id,
    name: options.name ?? `Project ${id}`,
    mode: options.mode ?? spec.mode,
    spec,
    brief: 'brief',
    sourceRefs: [],
  })
}

export interface IngestOverrides {
  resourceId?: string
  versionId?: string
  contentType?: string
  kind?: string
}

export function ingestText(
  store: HostDb,
  projectId: string,
  text: string,
  overrides: IngestOverrides = {},
): Ref {
  const bytes = new TextEncoder().encode(text)
  const input = {
    bytes,
    contentType: overrides.contentType ?? 'audio/wav',
    ...(overrides.resourceId ? { resourceId: overrides.resourceId } : {}),
    ...(overrides.versionId ? { versionId: overrides.versionId } : {}),
    ...(overrides.kind ? { kind: overrides.kind } : {}),
  }
  return store.ingestMedia(projectId, input).ref
}

export interface PlanOptions {
  planRev?: number
  clipId?: string
  clipTrackId?: string
  clipRefs?: Ref[]
  clipLocked?: boolean
  intent?: string
  taskId?: string
  dependsOn?: string[]
  targets?: string[]
  inputs?: Ref[]
  extraTasks?: Array<{ id: string; dependsOn?: string[]; targets?: string[] }>
  includeClip?: boolean
}

export function makePlan(options: PlanOptions = {}): Plan {
  const planRev = options.planRev ?? 1
  const clipId = options.clipId ?? 'clip-1'
  const refs = options.clipRefs ?? []
  const includeClip = options.includeClip ?? true
  const tasks: Task[] = [
    {
      id: options.taskId ?? 'task-1',
      definitionId: 'def-generate',
      version: '1',
      planRev,
      dependsOn: options.dependsOn ?? [],
      targets: options.targets ?? (includeClip ? [clipId] : []),
      capabilityId: 'cap.generate',
      inputs: options.inputs ?? refs,
      checks: [],
      effect: 'provider',
    },
  ]
  for (const extra of options.extraTasks ?? []) {
    tasks.push({
      id: extra.id,
      definitionId: 'def-generate',
      version: '1',
      planRev,
      dependsOn: extra.dependsOn ?? [],
      targets: extra.targets ?? (includeClip ? [clipId] : []),
      capabilityId: 'cap.generate',
      inputs: [],
      checks: [],
      effect: 'provider',
    })
  }
  const clips: Clip[] = includeClip
    ? [
        {
          id: clipId,
          trackId: options.clipTrackId ?? 'track-1',
          span: { start: 0, end: 48000 },
          sourceIn: 0,
          role: 'shot',
          intent: options.intent ?? 'original shot',
          constraints: [],
          references: refs,
          transforms: {},
          locked: options.clipLocked ?? false,
        },
      ]
    : []
  return {
    schemaVersion: '1',
    planRev,
    tasks,
    clips,
    links: [],
    assumptions: [],
    alternatives: [],
  }
}

let commandCounter = 0

export function nextCommandId(prefix = 'cmd'): string {
  commandCounter += 1
  return `${prefix}-${commandCounter}`
}

export function planCmd(
  projectId: string,
  expectedRev: number,
  plan: Plan,
  id = nextCommandId('plan'),
): Command {
  return { id, projectId, expectedRev, type: 'Plan', payload: { plan }, scope: [`project:${projectId}`] }
}

export function revisePlanCmd(
  projectId: string,
  expectedRev: number,
  plan: Plan,
  planDigest: string,
  reason = 'revise',
  id = nextCommandId('revise'),
): Command {
  return {
    id,
    projectId,
    expectedRev,
    type: 'RevisePlan',
    payload: { plan, reason },
    scope: [`project:${projectId}`],
    planDigest,
  }
}

export function confirmCmd(
  projectId: string,
  expectedRev: number,
  planRev: number,
  planDigest: string,
  id = nextCommandId('confirm'),
): Command {
  return {
    id,
    projectId,
    expectedRev,
    type: 'Confirm',
    payload: { planRev },
    scope: [`project:${projectId}`],
    planDigest,
  }
}

export function editClipCmd(
  projectId: string,
  expectedRev: number,
  clipId: string,
  patch: ClipPatch,
  id = nextCommandId('edit'),
): Command {
  return {
    id,
    projectId,
    expectedRev,
    type: 'EditClip',
    payload: { clipId, patch },
    scope: [`project:${projectId}`, `clip:${clipId}`],
  }
}

export function setFactCmd(
  projectId: string,
  expectedRev: number,
  field: string,
  value: FactValue,
  id = nextCommandId('fact'),
): Command {
  return {
    id,
    projectId,
    expectedRev,
    type: 'SetFact',
    payload: { field, value },
    scope: [`project:${projectId}`, `fact:${field}`],
  }
}

export function cancelCmd(
  projectId: string,
  expectedRev: number,
  taskIds: string[],
  id = nextCommandId('cancel'),
): Command {
  return {
    id,
    projectId,
    expectedRev,
    type: 'Cancel',
    payload: { taskIds },
    scope: [`project:${projectId}`, ...taskIds.map((taskId) => `task:${taskId}`)],
  }
}

export function retryCmd(
  projectId: string,
  expectedRev: number,
  taskId: string,
  attemptIntent: string,
  id = nextCommandId('retry'),
): Command {
  return {
    id,
    projectId,
    expectedRev,
    type: 'Retry',
    payload: { taskId, attemptIntent },
    scope: [`project:${projectId}`, `task:${taskId}`],
  }
}

export function acceptCmd(
  projectId: string,
  expectedRev: number,
  candidateId: string,
  taskId: string,
  planDigest: string,
  id = nextCommandId('accept'),
): Command {
  return {
    id,
    projectId,
    expectedRev,
    type: 'Accept',
    payload: { candidateId, taskId },
    scope: [`project:${projectId}`, `task:${taskId}`],
    planDigest,
  }
}

export function rejectCmd(
  projectId: string,
  expectedRev: number,
  candidateId: string,
  taskId: string,
  reason?: string,
  id = nextCommandId('reject'),
): Command {
  return {
    id,
    projectId,
    expectedRev,
    type: 'Reject',
    payload: reason === undefined ? { candidateId, taskId } : { candidateId, taskId, reason },
    scope: [`project:${projectId}`, `task:${taskId}`],
  }
}

export function undoCmd(
  projectId: string,
  expectedRev: number,
  targetCommandId: string,
  id = nextCommandId('undo'),
): Command {
  return {
    id,
    projectId,
    expectedRev,
    type: 'Undo',
    payload: { targetCommandId },
    scope: [`project:${projectId}`],
  }
}

export function redoCmd(
  projectId: string,
  expectedRev: number,
  targetCommandId: string,
  id = nextCommandId('redo'),
): Command {
  return {
    id,
    projectId,
    expectedRev,
    type: 'Redo',
    payload: { targetCommandId },
    scope: [`project:${projectId}`],
  }
}

export function exportCmd(
  projectId: string,
  expectedRev: number,
  planDigest: string,
  id = nextCommandId('export'),
): Command {
  return {
    id,
    projectId,
    expectedRev,
    type: 'Export',
    payload: { format: 'wav', sampleRate: 48000, channels: 2, bitDepth: 16 },
    scope: [`project:${projectId}`, `export:${projectId}`],
    planDigest,
  }
}

export function expectHostError(fn: () => unknown, code: string): HostDbError {
  try {
    fn()
  } catch (error) {
    assert.ok(error instanceof Error, 'expected an Error instance')
    const candidate = error as { code?: unknown }
    assert.equal(candidate.code, code, `unexpected error: ${error.stack ?? error.message}`)
    return error as HostDbError
  }
  throw new Error(`expected HostDbError with code ${code}, but call succeeded`)
}
