import assert from 'node:assert/strict'
import { createHash } from 'node:crypto'
import {
  applyCompositionCommand,
  createComposition,
  type Clip,
  type ClipRole,
  type CompositionCommand,
  type CompositionResult,
  type CompositionState,
  type EditCommand,
  type EditOperation,
  type JsonObject,
  type ProjectSpec,
  type Rational,
  type Ref,
  type Span,
  type Track,
} from '../../packages/composition/src/index.ts'
import type { CompositionError } from '../../packages/composition/src/index.ts'

export const sha256 = (value: string): string =>
  createHash('sha256').update(value, 'utf8').digest('hex')

export const FPS_25 = { numerator: 25, denominator: 1 } as const
export const FPS_NTSC = { numerator: 30000, denominator: 1001 } as const

export const SPEC_AV_12S: ProjectSpec = {
  mode: 'audio-visual',
  fps: { numerator: 25, denominator: 1 },
  sampleRate: 48000,
  durationTicks: 576000,
  width: 1920,
  height: 1080,
}

export const SPEC_NTSC_300F: ProjectSpec = {
  mode: 'audio-visual',
  fps: { numerator: 30000, denominator: 1001 },
  sampleRate: 48000,
  durationTicks: 2402400,
  width: 1920,
  height: 1080,
}

export const SPEC_AUDIO_17S: ProjectSpec = {
  mode: 'audio',
  sampleRate: 48000,
  durationTicks: 816000,
  channels: 2,
}

export const REF_A: Ref = {
  resourceId: 'res-umbrella-product',
  versionId: 'ver-001',
  digest: sha256('resource-a'),
}

export const REF_B: Ref = {
  resourceId: 'res-rain-bed',
  versionId: 'ver-002',
  digest: sha256('resource-b'),
}

export const REF_C: Ref = {
  resourceId: 'res-voice-over',
  versionId: 'ver-003',
  digest: sha256('resource-c'),
}

let commandSeq = 0

export function nextCommandId(prefix = 'cmd'): string {
  commandSeq += 1
  return `${prefix}-${commandSeq}`
}

export function unwrap<T>(result: CompositionResult<T>): T {
  if (!result.ok) throw new Error(`unexpected failure ${JSON.stringify(result.error)}`)
  return result.value
}

export function expectFail<T>(
  result: CompositionResult<T>,
  code: CompositionError['code'],
  detail?: string,
): CompositionError {
  if (result.ok) throw new Error(`expected failure ${code}, got success`)
  assert.equal(result.error.code, code, JSON.stringify(result.error))
  if (detail !== undefined) assert.equal(result.error.detail, detail, JSON.stringify(result.error))
  return result.error
}

export function baseAV(tracks?: Track[]): CompositionState {
  return unwrap(
    createComposition({
      projectId: 'proj-umbrella',
      spec: SPEC_AV_12S,
      ...(tracks === undefined ? {} : { tracks }),
    }),
  )
}

export function baseNTSC(): CompositionState {
  return unwrap(createComposition({ projectId: 'proj-ntsc', spec: SPEC_NTSC_300F }))
}

export function baseAudio(): CompositionState {
  return unwrap(createComposition({ projectId: 'proj-rain', spec: SPEC_AUDIO_17S }))
}

export function makeTrack(id: string, role: ClipRole, overrides: Partial<Track> = {}): Track {
  return {
    id,
    role,
    name: overrides.name ?? id,
    locked: overrides.locked ?? false,
    collapsed: overrides.collapsed ?? false,
    muted: overrides.muted ?? false,
    solo: overrides.solo ?? false,
    hidden: overrides.hidden ?? false,
  }
}

export interface ClipOverrides {
  span?: Span
  sourceIn?: number
  intent?: string
  constraints?: string[]
  accepted?: Ref
  references?: Ref[]
  transforms?: JsonObject
  locked?: boolean
}

export function makeClip(
  id: string,
  trackId: string,
  role: ClipRole,
  overrides: ClipOverrides = {},
): Clip {
  const clip: Clip = {
    id,
    trackId,
    role,
    span: overrides.span ?? { start: 0, end: 192000 },
    sourceIn: overrides.sourceIn ?? 0,
    intent: overrides.intent ?? '',
    constraints: overrides.constraints ?? [],
    references: overrides.references ?? [],
    transforms: overrides.transforms ?? {},
    locked: overrides.locked ?? false,
  }
  if (overrides.accepted !== undefined) clip.accepted = overrides.accepted
  return clip
}

export function rateOf(numerator: number, denominator: number): Rational {
  return { numerator, denominator }
}

export function editCommand(
  state: CompositionState,
  op: EditOperation,
  id: string = nextCommandId(),
): EditCommand {
  return { ...op, id, expectedRev: state.revision } as EditCommand
}

export function applyEdit(
  state: CompositionState,
  op: EditOperation,
  id: string = nextCommandId(),
): CompositionState {
  return unwrap(applyCompositionCommand(state, editCommand(state, op, id)))
}

export function tryEdit(
  state: CompositionState,
  op: EditOperation,
  id: string = nextCommandId(),
): CompositionResult<CompositionState> {
  return applyCompositionCommand(state, editCommand(state, op, id))
}

export function applyUndo(
  state: CompositionState,
  targetCommandId: string,
  id: string = nextCommandId('undo'),
): CompositionState {
  return unwrap(
    applyCompositionCommand(state, {
      id,
      expectedRev: state.revision,
      type: 'Undo',
      targetCommandId,
    }),
  )
}

export function applyRedo(
  state: CompositionState,
  targetCommandId: string,
  id: string = nextCommandId('redo'),
): CompositionState {
  return unwrap(
    applyCompositionCommand(state, {
      id,
      expectedRev: state.revision,
      type: 'Redo',
      targetCommandId,
    }),
  )
}

export function tryCommand(
  state: CompositionState,
  command: Record<string, unknown> & { expectedRev?: number },
): CompositionResult<CompositionState> {
  const full = {
    ...command,
    id: typeof command.id === 'string' ? command.id : nextCommandId(),
    expectedRev:
      typeof command.expectedRev === 'number' ? command.expectedRev : state.revision,
  } as CompositionCommand
  return applyCompositionCommand(state, full)
}

export function at<T>(values: readonly T[], index: number): T {
  const value = values[index]
  if (value === undefined) throw new Error(`missing index ${index}`)
  return value
}

export function clipById(state: CompositionState, id: string): Clip {
  const found = state.clips.find((clip) => clip.id === id)
  if (found === undefined) throw new Error(`missing clip ${id}`)
  return found
}

export function trackById(state: CompositionState, id: string): Track {
  const found = state.tracks.find((track) => track.id === id)
  if (found === undefined) throw new Error(`missing track ${id}`)
  return found
}

export function contentSnapshot(state: CompositionState): string {
  return JSON.stringify({
    schemaVersion: state.schemaVersion,
    projectId: state.projectId,
    spec: state.spec,
    tracks: state.tracks,
    clips: state.clips,
    transitions: state.transitions,
  })
}
