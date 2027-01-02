/**
 * @mixstudio/composition — L3 pure composition model (MSR3-B01).
 *
 * Pure, deterministic timeline model: tracks, placeholders, move/trim/split/
 * duplicate/delete, snapping, explicit shot transitions, locks, mute/solo/
 * collapse/hide, rational fps timebase, integer ticks and unified undo/redo
 * via inverse edit operations. No I/O, clocks, randomness or external state.
 *
 * Invariants:
 * - All timeline positions are non-negative safe-integer ticks in [0, durationTicks).
 * - Spans are half-open [start, end). Clips stay inside the project duration.
 * - Audio-visual timebase is rational: timebase = lcm(fps.numerator, sampleRate),
 *   ticksPerFrame = timebase * fps.denominator / fps.numerator (via @mixstudio/ports).
 * - Clip.transforms.rate is an optional positive rational {numerator, denominator};
 *   absent or 1/1 means 1x. Splits and start-trims multiply timeline deltas by
 *   rate and reject non-integer source ticks instead of rounding.
 * - Shot clips overlapping on the same track require an explicit ShotTransition;
 *   audio and overlay overlaps are legal. Overlap pairs are exactly covered.
 * - Hidden/muted flags retain every clip and reference. Solo is monitor-only and
 *   never changes the export projection. Pure audio projects hide visual groups
 *   by default while still keeping any visual clips and references in state.
 * - Locked clips/tracks reject writes with LOCKED; only an explicit unlock
 *   (patch/flags containing exactly locked: false) is accepted.
 * - Content digest (sha256 of canonical content) excludes revision and history,
 *   so undo restores the exact pre-command digest. Undo/redo apply ordinary
 *   inverse edit operations through the same mutation pipeline.
 */
import { createHash } from 'node:crypto'
import {
  canonicalJson,
  computeTimebase,
  frameRangeToSpan,
  validateClip,
  validateProjectSpec,
  validateSpan,
} from '@mixstudio/ports'
import type {
  Clip,
  ClipRole,
  JsonObject,
  ProjectMode,
  ProjectSpec,
  Rational,
  Ref,
  Span,
  VerdictError,
} from '@mixstudio/ports'

export type {
  Clip,
  ClipRole,
  JsonObject,
  ProjectMode,
  ProjectSpec,
  Rational,
  Ref,
  Span,
} from '@mixstudio/ports'

export const SCHEMA_VERSION = '1' as const
export const DEFAULT_TRACK_IDS = {
  shot: 'track-shot',
  overlay: 'track-overlay',
  audio: 'track-audio',
} as const
export const MIN_ZOOM_PERCENT = 25
export const MAX_ZOOM_PERCENT = 800
export const DEFAULT_ZOOM_PERCENT = 100

const ID_PATTERN = /^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$/u
const MAX_SAFE = Number.MAX_SAFE_INTEGER

export type CompositionErrorCode =
  | 'LOCKED'
  | 'STALE_REV'
  | 'NOT_FOUND'
  | 'INVALID_COMMAND'
  | 'INVALID_SCHEMA'
  | 'SHOT_OVERLAP'
  | 'TRANSITION_CONFLICT'
  | 'CLIP_OUT_OF_BOUNDS'
  | 'CLIP_ROLE_MISMATCH'
  | 'DUPLICATE_ID'
  | 'SOURCE_RANGE'
  | 'NON_INTEGER_SOURCE_TICK'
  | 'FRAME_ALIGNMENT'
  | 'FRAMES_NOT_APPLICABLE'
  | 'UNDO_EMPTY'
  | 'REDO_EMPTY'
  | 'UNDO_TARGET_MISMATCH'
  | 'REDO_TARGET_MISMATCH'
  | 'TRACK_NOT_EMPTY'

export interface CompositionError {
  code: CompositionErrorCode
  path: string
  detail: string
  object?: string
  recovery?: string
}

export type CompositionResult<T> =
  | { ok: true; value: T }
  | { ok: false; error: CompositionError }

export type TrackRole = ClipRole

export interface Track {
  id: string
  role: ClipRole
  name: string
  locked: boolean
  collapsed: boolean
  muted: boolean
  solo: boolean
  hidden: boolean
}

export interface ShotTransition {
  id: string
  trackId: string
  fromClipId: string
  toClipId: string
  kind: 'crossfade'
}

export interface ShotTransitionSpec {
  id: string
  kind: 'crossfade'
  withClipId: string
}

export interface TrackFlagsPatch {
  name?: string
  locked?: boolean
  collapsed?: boolean
  muted?: boolean
  solo?: boolean
  hidden?: boolean
}

export interface CompositionClipPatch {
  intent?: string
  constraints?: string[]
  accepted?: Ref | null
  references?: Ref[]
  transforms?: JsonObject
  locked?: boolean
}

export type EditOperation =
  | { type: 'AddTrack'; track: Track; index?: number }
  | { type: 'RemoveTrack'; trackId: string }
  | { type: 'SetTrackFlags'; trackId: string; flags: TrackFlagsPatch }
  | {
      type: 'AddClip'
      clip: Clip
      index?: number
      transitions?: ShotTransitionSpec[]
    }
  | {
      type: 'MoveClip'
      clipId: string
      startTick: number
      trackId?: string
      transitions?: ShotTransitionSpec[]
    }
  | {
      type: 'TrimClip'
      clipId: string
      edge: 'start' | 'end'
      toTick: number
      transitions?: ShotTransitionSpec[]
    }
  | { type: 'SplitClip'; clipId: string; atTick: number; rightClipId: string }
  | {
      type: 'DuplicateClip'
      clipId: string
      newClipId: string
      offsetTicks: number
      trackId?: string
      transitions?: ShotTransitionSpec[]
    }
  | { type: 'DeleteClip'; clipId: string }
  | { type: 'EditClip'; clipId: string; patch: CompositionClipPatch }
  | { type: 'SetClipRate'; clipId: string; rate: Rational }

export type EditCommand = EditOperation & { id: string; expectedRev: number }

export type UndoCommand = {
  id: string
  expectedRev: number
  type: 'Undo'
  targetCommandId: string
}

export type RedoCommand = {
  id: string
  expectedRev: number
  type: 'Redo'
  targetCommandId: string
}

export type CompositionCommand = EditCommand | UndoCommand | RedoCommand

export interface HistoryEntry {
  commandId: string
  original: EditOperation
  inverse: EditOperation[]
}

export interface HistoryState {
  undo: HistoryEntry[]
  redo: HistoryEntry[]
}

export interface CompositionContent {
  schemaVersion: '1'
  projectId: string
  spec: ProjectSpec
  tracks: Track[]
  clips: Clip[]
  transitions: ShotTransition[]
}

export interface CompositionState extends CompositionContent {
  revision: number
  history: HistoryState
}

export interface CreateCompositionInput {
  projectId: string
  spec: ProjectSpec
  tracks?: Track[]
}

export interface CompositionTimebase {
  timebase: number
  ticksPerFrame: number | null
  fps: Rational | null
  sampleRate: number
}

export type SnapTargetKind = 'project' | 'clip' | 'grid'

export interface SnapOptions {
  enabled?: boolean
  thresholdTicks: number
  gridTicks?: number | null
  includeClipEdges?: boolean
  excludeClipIds?: string[]
  includeProjectBounds?: boolean
}

export interface SnapResult {
  tick: number
  snapped: boolean
  target: SnapTargetKind | null
  distance: number
}

export interface SnapMoveResult {
  startTick: number
  snapped: boolean
  target: SnapTargetKind | null
  distance: number
}

export interface TimelineViewState {
  zoomPercent: number
  snapEnabled: boolean
}

export interface ExportTrack {
  id: string
  role: ClipRole
  name: string
}

export interface ExportProjection {
  projectId: string
  mode: ProjectMode
  spec: ProjectSpec
  timebase: CompositionTimebase
  durationTicks: number
  frameCount: number | null
  tracks: ExportTrack[]
  clips: Clip[]
  transitions: ShotTransition[]
}

const COMMAND_KEYS: Record<string, ReadonlySet<string>> = {
  AddTrack: new Set(['id', 'expectedRev', 'type', 'track', 'index']),
  RemoveTrack: new Set(['id', 'expectedRev', 'type', 'trackId']),
  SetTrackFlags: new Set(['id', 'expectedRev', 'type', 'trackId', 'flags']),
  AddClip: new Set(['id', 'expectedRev', 'type', 'clip', 'index', 'transitions']),
  MoveClip: new Set([
    'id',
    'expectedRev',
    'type',
    'clipId',
    'startTick',
    'trackId',
    'transitions',
  ]),
  TrimClip: new Set([
    'id',
    'expectedRev',
    'type',
    'clipId',
    'edge',
    'toTick',
    'transitions',
  ]),
  SplitClip: new Set(['id', 'expectedRev', 'type', 'clipId', 'atTick', 'rightClipId']),
  DuplicateClip: new Set([
    'id',
    'expectedRev',
    'type',
    'clipId',
    'newClipId',
    'offsetTicks',
    'trackId',
    'transitions',
  ]),
  DeleteClip: new Set(['id', 'expectedRev', 'type', 'clipId']),
  EditClip: new Set(['id', 'expectedRev', 'type', 'clipId', 'patch']),
  SetClipRate: new Set(['id', 'expectedRev', 'type', 'clipId', 'rate']),
  Undo: new Set(['id', 'expectedRev', 'type', 'targetCommandId']),
  Redo: new Set(['id', 'expectedRev', 'type', 'targetCommandId']),
}

const TRACK_KEYS = new Set([
  'id',
  'role',
  'name',
  'locked',
  'collapsed',
  'muted',
  'solo',
  'hidden',
])
const TRACK_FLAG_KEYS = new Set(['name', 'locked', 'collapsed', 'muted', 'solo', 'hidden'])
const CLIP_PATCH_KEYS = new Set([
  'intent',
  'constraints',
  'accepted',
  'references',
  'transforms',
  'locked',
])
const TRANSITION_KEYS = new Set([
  'id',
  'trackId',
  'fromClipId',
  'toClipId',
  'kind',
])
const TRANSITION_SPEC_KEYS = new Set(['id', 'kind', 'withClipId'])
const SNAP_OPTION_KEYS = new Set([
  'enabled',
  'thresholdTicks',
  'gridTicks',
  'includeClipEdges',
  'excludeClipIds',
  'includeProjectBounds',
])

function sha256Hex(text: string): string {
  return createHash('sha256').update(text, 'utf8').digest('hex')
}

function ok<T>(value: T): CompositionResult<T> {
  return { ok: true, value }
}

function fail<T>(
  code: CompositionErrorCode,
  path: string,
  detail: string,
  object?: string,
  recovery?: string,
): CompositionResult<T> {
  const error: CompositionError = { code, path, detail }
  if (object !== undefined) error.object = object
  if (recovery !== undefined) error.recovery = recovery
  return { ok: false, error }
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value)
}

function isSafeInt(value: unknown): value is number {
  return typeof value === 'number' && Number.isSafeInteger(value)
}

function isPositiveSafeInt(value: unknown): value is number {
  return isSafeInt(value) && value >= 1
}

function isNonNegativeSafeInt(value: unknown): value is number {
  return isSafeInt(value) && value >= 0
}

function isBoolean(value: unknown): value is boolean {
  return typeof value === 'boolean'
}

function isNonEmptyString(value: unknown): value is string {
  return typeof value === 'string' && value.length > 0
}

function isClipRole(value: unknown): value is ClipRole {
  return value === 'shot' || value === 'overlay' || value === 'audio'
}

function unknownKey(
  value: Record<string, unknown>,
  allowed: ReadonlySet<string>,
  path: string,
): CompositionResult<never> | null {
  for (const key of Object.keys(value)) {
    if (!allowed.has(key)) {
      return fail('INVALID_SCHEMA', `${path}.${key}`, 'unknown-field')
    }
  }
  return null
}

function schemaFailure<T>(
  errors: readonly VerdictError[],
  fallbackPath: string,
): CompositionResult<T> {
  const first = errors[0]
  return fail(
    'INVALID_SCHEMA',
    first?.path ?? fallbackPath,
    first?.detail ?? 'invalid-schema',
  )
}

function gcd(a: number, b: number): number {
  let x = a
  let y = b
  while (y !== 0) {
    const next = x % y
    x = y
    y = next
  }
  return x
}

function normalizeRational(raw: unknown, path: string): CompositionResult<Rational> {
  if (!isRecord(raw)) return fail('INVALID_SCHEMA', path, 'invalid-rate')
  const keys = Object.keys(raw)
  if (keys.length !== 2 || !('numerator' in raw) || !('denominator' in raw)) {
    return fail('INVALID_SCHEMA', path, 'invalid-rate')
  }
  const numerator = raw['numerator']
  const denominator = raw['denominator']
  if (!isPositiveSafeInt(numerator) || !isPositiveSafeInt(denominator)) {
    return fail('INVALID_SCHEMA', path, 'invalid-rate')
  }
  const divisor = gcd(numerator, denominator)
  return ok({ numerator: numerator / divisor, denominator: denominator / divisor })
}

function normalizeTransforms(
  transforms: JsonObject,
  path: string,
): CompositionResult<JsonObject> {
  if (!isRecord(transforms)) return fail('INVALID_SCHEMA', path, 'not-object')
  const next: JsonObject = structuredClone(transforms)
  if (!('rate' in next)) return ok(next)
  const rate = normalizeRational(next['rate'], `${path}.rate`)
  if (!rate.ok) return rate
  if (rate.value.numerator === 1 && rate.value.denominator === 1) {
    delete next['rate']
  } else {
    next['rate'] = { numerator: rate.value.numerator, denominator: rate.value.denominator }
  }
  return ok(next)
}

export function getClipRate(clip: Clip): Rational {
  const raw = clip.transforms['rate']
  if (raw === undefined) return { numerator: 1, denominator: 1 }
  if (!isRecord(raw)) throw new Error('INVALID_CLIP_RATE')
  const numerator = raw['numerator']
  const denominator = raw['denominator']
  if (!isPositiveSafeInt(numerator) || !isPositiveSafeInt(denominator)) {
    throw new Error('INVALID_CLIP_RATE')
  }
  const divisor = gcd(numerator, denominator)
  return { numerator: numerator / divisor, denominator: denominator / divisor }
}

type ExactTick =
  | { ok: true; value: number }
  | { ok: false; reason: 'non-integer' | 'overflow' }

function mulDivExact(value: number, numerator: number, denominator: number): ExactTick {
  const product = BigInt(value) * BigInt(numerator)
  const divisor = BigInt(denominator)
  if (product % divisor !== 0n) return { ok: false, reason: 'non-integer' }
  const quotient = product / divisor
  const limit = BigInt(MAX_SAFE)
  if (quotient > limit || quotient < -limit) return { ok: false, reason: 'overflow' }
  return { ok: true, value: Number(quotient) }
}

function validateTrackObject(raw: unknown, path: string): CompositionResult<Track> {
  if (!isRecord(raw)) return fail('INVALID_SCHEMA', path, 'not-object')
  const unknown = unknownKey(raw, TRACK_KEYS, path)
  if (unknown) return unknown
  for (const key of TRACK_KEYS) {
    if (!(key in raw)) return fail('INVALID_SCHEMA', `${path}.${key}`, 'missing-field')
  }
  const id = raw['id']
  const role = raw['role']
  const name = raw['name']
  const locked = raw['locked']
  const collapsed = raw['collapsed']
  const muted = raw['muted']
  const solo = raw['solo']
  const hidden = raw['hidden']
  if (!isNonEmptyString(id) || !ID_PATTERN.test(id)) {
    return fail('INVALID_SCHEMA', `${path}.id`, 'pattern-mismatch')
  }
  if (!isClipRole(role)) return fail('INVALID_SCHEMA', `${path}.role`, 'enum-mismatch')
  if (!isNonEmptyString(name)) return fail('INVALID_SCHEMA', `${path}.name`, 'empty-string')
  if (!isBoolean(locked)) return fail('INVALID_SCHEMA', `${path}.locked`, 'not-boolean')
  if (!isBoolean(collapsed)) {
    return fail('INVALID_SCHEMA', `${path}.collapsed`, 'not-boolean')
  }
  if (!isBoolean(muted)) return fail('INVALID_SCHEMA', `${path}.muted`, 'not-boolean')
  if (!isBoolean(solo)) return fail('INVALID_SCHEMA', `${path}.solo`, 'not-boolean')
  if (!isBoolean(hidden)) return fail('INVALID_SCHEMA', `${path}.hidden`, 'not-boolean')
  return ok({ id, role, name, locked, collapsed, muted, solo, hidden })
}

function overlapSpan(a: Span, b: Span): Span | null {
  const start = Math.max(a.start, b.start)
  const end = Math.min(a.end, b.end)
  return start < end ? { start, end } : null
}

function orderPair(a: Clip, b: Clip): { fromClipId: string; toClipId: string } {
  if (a.span.start < b.span.start) return { fromClipId: a.id, toClipId: b.id }
  if (b.span.start < a.span.start) return { fromClipId: b.id, toClipId: a.id }
  return a.id < b.id
    ? { fromClipId: a.id, toClipId: b.id }
    : { fromClipId: b.id, toClipId: a.id }
}

function transitionKey(fromClipId: string, toClipId: string): string {
  return `${fromClipId}\u0000${toClipId}`
}

function transitionUnorderedIdentity(transition: ShotTransition): string {
  const first =
    transition.fromClipId < transition.toClipId
      ? transition.fromClipId
      : transition.toClipId
  const second =
    transition.fromClipId < transition.toClipId
      ? transition.toClipId
      : transition.fromClipId
  return `${transition.id}\u0000${first}\u0000${second}`
}

function sortTransitions(transitions: ShotTransition[]): void {
  transitions.sort((left, right) => {
    if (left.id < right.id) return -1
    if (left.id > right.id) return 1
    return 0
  })
}

function validateTransitionShape(raw: unknown, path: string): CompositionResult<ShotTransition> {
  if (!isRecord(raw)) return fail('INVALID_SCHEMA', path, 'not-object')
  const unknown = unknownKey(raw, TRANSITION_KEYS, path)
  if (unknown) return unknown
  for (const key of TRANSITION_KEYS) {
    if (!(key in raw)) return fail('INVALID_SCHEMA', `${path}.${key}`, 'missing-field')
  }
  const id = raw['id']
  const trackId = raw['trackId']
  const fromClipId = raw['fromClipId']
  const toClipId = raw['toClipId']
  const kind = raw['kind']
  if (!isNonEmptyString(id) || !ID_PATTERN.test(id)) {
    return fail('INVALID_SCHEMA', `${path}.id`, 'pattern-mismatch')
  }
  if (!isNonEmptyString(trackId) || !ID_PATTERN.test(trackId)) {
    return fail('INVALID_SCHEMA', `${path}.trackId`, 'pattern-mismatch')
  }
  if (!isNonEmptyString(fromClipId) || !ID_PATTERN.test(fromClipId)) {
    return fail('INVALID_SCHEMA', `${path}.fromClipId`, 'pattern-mismatch')
  }
  if (!isNonEmptyString(toClipId) || !ID_PATTERN.test(toClipId)) {
    return fail('INVALID_SCHEMA', `${path}.toClipId`, 'pattern-mismatch')
  }
  if (kind !== 'crossfade') return fail('INVALID_SCHEMA', `${path}.kind`, 'enum-mismatch')
  return ok({ id, trackId, fromClipId, toClipId, kind })
}

function validateContent(content: CompositionContent): CompositionResult<void> {
  if (!isNonEmptyString(content.projectId) || !ID_PATTERN.test(content.projectId)) {
    return fail('INVALID_SCHEMA', '$.projectId', 'pattern-mismatch')
  }
  const specVerdict = validateProjectSpec(content.spec)
  if (!specVerdict.ok) return schemaFailure(specVerdict.errors, '$.spec')

  const trackIds = new Set<string>()
  for (let index = 0; index < content.tracks.length; index += 1) {
    const track = content.tracks[index]
    if (track === undefined) {
      return fail('INVALID_SCHEMA', `$.tracks[${index}]`, 'missing-track')
    }
    const checked = validateTrackObject(track, `$.tracks[${index}]`)
    if (!checked.ok) return checked
    if (trackIds.has(track.id)) {
      return fail('DUPLICATE_ID', `$.tracks[${index}].id`, 'duplicate-id')
    }
    trackIds.add(track.id)
  }

  const clipIds = new Set<string>()
  for (let index = 0; index < content.clips.length; index += 1) {
    const clip = content.clips[index]
    if (clip === undefined) {
      return fail('INVALID_SCHEMA', `$.clips[${index}]`, 'missing-clip')
    }
    const verdict = validateClip(clip)
    if (!verdict.ok) return schemaFailure(verdict.errors, `$.clips[${index}]`)
    if (clipIds.has(clip.id)) {
      return fail('DUPLICATE_ID', `$.clips[${index}].id`, 'duplicate-id')
    }
    clipIds.add(clip.id)
    const track = content.tracks.find((candidate) => candidate.id === clip.trackId)
    if (track === undefined) {
      return fail('NOT_FOUND', `$.clips[${index}].trackId`, 'unknown-track')
    }
    if (clip.role !== track.role) {
      return fail('CLIP_ROLE_MISMATCH', `$.clips[${index}].role`, 'role-track-mismatch')
    }
    if (clip.span.end > content.spec.durationTicks) {
      return fail(
        'CLIP_OUT_OF_BOUNDS',
        `$.clips[${index}].span`,
        'outside-project-duration',
      )
    }
    const transforms = normalizeTransforms(clip.transforms, `$.clips[${index}].transforms`)
    if (!transforms.ok) return transforms
    if (canonicalJson(transforms.value) !== canonicalJson(clip.transforms)) {
      return fail('INVALID_SCHEMA', `$.clips[${index}].transforms`, 'rate-not-canonical')
    }
  }

  const transitionIds = new Set<string>()
  const transitionPairs = new Map<string, ShotTransition>()
  let previousId: string | undefined
  for (let index = 0; index < content.transitions.length; index += 1) {
    const raw = content.transitions[index]
    if (raw === undefined) {
      return fail('INVALID_SCHEMA', `$.transitions[${index}]`, 'missing-transition')
    }
    const checked = validateTransitionShape(raw, `$.transitions[${index}]`)
    if (!checked.ok) return checked
    const transition = checked.value
    if (transitionIds.has(transition.id)) {
      return fail('TRANSITION_CONFLICT', `$.transitions[${index}].id`, 'duplicate-transition-id')
    }
    transitionIds.add(transition.id)
    if (previousId !== undefined && previousId >= transition.id) {
      return fail('TRANSITION_CONFLICT', `$.transitions[${index}].id`, 'transition-not-sorted')
    }
    previousId = transition.id
    const from = content.clips.find((clip) => clip.id === transition.fromClipId)
    const to = content.clips.find((clip) => clip.id === transition.toClipId)
    if (from === undefined || to === undefined) {
      return fail(
        'TRANSITION_CONFLICT',
        `$.transitions[${index}]`,
        'transition-missing-clip',
      )
    }
    if (
      from.role !== 'shot' ||
      to.role !== 'shot' ||
      from.trackId !== to.trackId ||
      transition.trackId !== from.trackId
    ) {
      return fail(
        'TRANSITION_CONFLICT',
        `$.transitions[${index}]`,
        'transition-requires-shot-same-track',
      )
    }
    if (overlapSpan(from.span, to.span) === null) {
      return fail('TRANSITION_CONFLICT', `$.transitions[${index}]`, 'stale-transition')
    }
    const ordered = orderPair(from, to)
    if (
      ordered.fromClipId !== transition.fromClipId ||
      ordered.toClipId !== transition.toClipId
    ) {
      return fail('TRANSITION_CONFLICT', `$.transitions[${index}]`, 'transition-order')
    }
    const key = transitionKey(transition.fromClipId, transition.toClipId)
    if (transitionPairs.has(key)) {
      return fail(
        'TRANSITION_CONFLICT',
        `$.transitions[${index}]`,
        'duplicate-transition-pair',
      )
    }
    transitionPairs.set(key, transition)
  }

  for (let left = 0; left < content.clips.length; left += 1) {
    const first = content.clips[left]
    if (first === undefined) continue
    if (first.role !== 'shot') continue
    for (let right = left + 1; right < content.clips.length; right += 1) {
      const second = content.clips[right]
      if (second === undefined || second.role !== 'shot') continue
      if (first.trackId !== second.trackId) continue
      if (overlapSpan(first.span, second.span) === null) continue
      const ordered = orderPair(first, second)
      const key = transitionKey(ordered.fromClipId, ordered.toClipId)
      if (!transitionPairs.has(key)) {
        return fail(
          'SHOT_OVERLAP',
          '$.transitions',
          'uncovered-shot-overlap',
          `${ordered.fromClipId}>${ordered.toClipId}`,
          'declare-transition-or-separate-track',
        )
      }
    }
  }
  return ok(undefined)
}

export function createDefaultTracks(mode: ProjectMode): Track[] {
  const hiddenVisual = mode === 'audio'
  return [
    {
      id: DEFAULT_TRACK_IDS.shot,
      role: 'shot',
      name: 'Shots',
      locked: false,
      collapsed: false,
      muted: false,
      solo: false,
      hidden: hiddenVisual,
    },
    {
      id: DEFAULT_TRACK_IDS.overlay,
      role: 'overlay',
      name: 'Layers',
      locked: false,
      collapsed: false,
      muted: false,
      solo: false,
      hidden: hiddenVisual,
    },
    {
      id: DEFAULT_TRACK_IDS.audio,
      role: 'audio',
      name: 'Audio',
      locked: false,
      collapsed: false,
      muted: false,
      solo: false,
      hidden: false,
    },
  ]
}

export function timebaseForSpec(spec: ProjectSpec): CompositionResult<CompositionTimebase> {
  const specVerdict = validateProjectSpec(spec)
  if (!specVerdict.ok) return schemaFailure(specVerdict.errors, '$.spec')
  if (spec.mode === 'audio') {
    return ok({
      timebase: spec.sampleRate,
      ticksPerFrame: null,
      fps: null,
      sampleRate: spec.sampleRate,
    })
  }
  const timebase = computeTimebase(spec.fps, spec.sampleRate)
  if (!timebase.ok) return schemaFailure(timebase.errors, '$.spec')
  return ok({
    timebase: timebase.value.timebase,
    ticksPerFrame: timebase.value.ticksPerFrame,
    fps: { numerator: spec.fps.numerator, denominator: spec.fps.denominator },
    sampleRate: spec.sampleRate,
  })
}

function mustTimebase(spec: ProjectSpec): CompositionTimebase {
  const result = timebaseForSpec(spec)
  if (!result.ok) throw new Error(`INVALID_SPEC_TIMEBASE ${result.error.detail}`)
  return result.value
}

export function durationFrames(spec: ProjectSpec): CompositionResult<number> {
  const timebase = timebaseForSpec(spec)
  if (!timebase.ok) return timebase
  if (spec.mode === 'audio' || timebase.value.ticksPerFrame === null) {
    return fail('FRAMES_NOT_APPLICABLE', '$.spec.mode', 'audio-project')
  }
  const ticksPerFrame = timebase.value.ticksPerFrame
  if (spec.durationTicks % ticksPerFrame !== 0) {
    return fail('FRAME_ALIGNMENT', '$.spec.durationTicks', 'frame-alignment')
  }
  return ok(spec.durationTicks / ticksPerFrame)
}

export function spanToFrameRange(
  span: Span,
  spec: ProjectSpec,
): CompositionResult<{ startFrame: number; endFrame: number }> {
  const spanVerdict = validateSpan(span)
  if (!spanVerdict.ok) return schemaFailure(spanVerdict.errors, '$.span')
  const timebase = timebaseForSpec(spec)
  if (!timebase.ok) return timebase
  if (spec.mode === 'audio' || timebase.value.ticksPerFrame === null) {
    return fail('FRAMES_NOT_APPLICABLE', '$.spec.mode', 'audio-project')
  }
  const ticksPerFrame = timebase.value.ticksPerFrame
  const start = span.start
  const end = span.end
  if (start % ticksPerFrame !== 0) {
    return fail('FRAME_ALIGNMENT', '$.span.start', 'frame-alignment')
  }
  if (end % ticksPerFrame !== 0) {
    return fail('FRAME_ALIGNMENT', '$.span.end', 'frame-alignment')
  }
  return ok({ startFrame: start / ticksPerFrame, endFrame: end / ticksPerFrame })
}

export function frameSpan(
  spec: ProjectSpec,
  startFrame: number,
  endFrame: number,
): CompositionResult<Span> {
  const specVerdict = validateProjectSpec(spec)
  if (!specVerdict.ok) return schemaFailure(specVerdict.errors, '$.spec')
  if (spec.mode === 'audio') {
    return fail('FRAMES_NOT_APPLICABLE', '$.spec.mode', 'audio-project')
  }
  const span = frameRangeToSpan(startFrame, endFrame, spec.fps, spec.sampleRate)
  if (!span.ok) return schemaFailure(span.errors, '$.span')
  return ok(span.value)
}

export function createComposition(
  input: CreateCompositionInput,
): CompositionResult<CompositionState> {
  if (!isRecord(input)) return fail('INVALID_SCHEMA', '$', 'not-object')
  const unknown = unknownKey(
    input as unknown as Record<string, unknown>,
    new Set(['projectId', 'spec', 'tracks']),
    '$',
  )
  if (unknown) return unknown
  const projectId = input.projectId
  if (!isNonEmptyString(projectId) || !ID_PATTERN.test(projectId)) {
    return fail('INVALID_SCHEMA', '$.projectId', 'pattern-mismatch')
  }
  const specVerdict = validateProjectSpec(input.spec)
  if (!specVerdict.ok) return schemaFailure(specVerdict.errors, '$.spec')
  const timebase = timebaseForSpec(input.spec)
  if (!timebase.ok) return timebase

  let tracks: Track[]
  if (input.tracks === undefined) {
    tracks = createDefaultTracks(input.spec.mode)
  } else {
    if (!Array.isArray(input.tracks)) {
      return fail('INVALID_SCHEMA', '$.tracks', 'not-array')
    }
    tracks = []
    for (let index = 0; index < input.tracks.length; index += 1) {
      const track = validateTrackObject(input.tracks[index], `$.tracks[${index}]`)
      if (!track.ok) return track
      tracks.push(track.value)
    }
  }
  const content: CompositionContent = {
    schemaVersion: SCHEMA_VERSION,
    projectId,
    spec: structuredClone(input.spec),
    tracks: structuredClone(tracks),
    clips: [],
    transitions: [],
  }
  const valid = validateContent(content)
  if (!valid.ok) return valid
  return ok({
    ...content,
    revision: 0,
    history: { undo: [], redo: [] },
  })
}

function contentOf(state: CompositionState): CompositionContent {
  return {
    schemaVersion: state.schemaVersion,
    projectId: state.projectId,
    spec: state.spec,
    tracks: state.tracks,
    clips: state.clips,
    transitions: state.transitions,
  }
}

export function compositionDigest(state: CompositionState): string {
  return sha256Hex(
    canonicalJson({
      schemaVersion: state.schemaVersion,
      projectId: state.projectId,
      spec: state.spec,
      tracks: state.tracks,
      clips: state.clips,
      transitions: state.transitions,
    }),
  )
}

function findClipIndex(content: CompositionContent, clipId: string): number {
  return content.clips.findIndex((clip) => clip.id === clipId)
}

function collectTransitionsForClip(
  content: CompositionContent,
  clipId: string,
): ShotTransition[] {
  return content.transitions
    .filter(
      (transition) =>
        transition.fromClipId === clipId || transition.toClipId === clipId,
    )
    .map((transition) => structuredClone(transition))
}

function normalizeInvolvingTransitions(
  content: CompositionContent,
  clipId: string,
): ShotTransition[] {
  const kept: ShotTransition[] = []
  for (const transition of content.transitions) {
    if (transition.fromClipId !== clipId && transition.toClipId !== clipId) {
      kept.push(transition)
      continue
    }
    const first = content.clips.find((clip) => clip.id === transition.fromClipId)
    const second = content.clips.find((clip) => clip.id === transition.toClipId)
    if (first === undefined || second === undefined) continue
    if (
      first.role !== 'shot' ||
      second.role !== 'shot' ||
      first.trackId !== second.trackId ||
      transition.trackId !== first.trackId
    ) {
      continue
    }
    if (overlapSpan(first.span, second.span) === null) continue
    const ordered = orderPair(first, second)
    kept.push({
      id: transition.id,
      trackId: first.trackId,
      fromClipId: ordered.fromClipId,
      toClipId: ordered.toClipId,
      kind: transition.kind,
    })
  }
  content.transitions = kept
  return kept
}

function transitionSpecsFor(
  transitions: readonly ShotTransition[],
  clipId: string,
): ShotTransitionSpec[] {
  return transitions.map((transition) => ({
    id: transition.id,
    kind: transition.kind,
    withClipId:
      transition.fromClipId === clipId
        ? transition.toClipId
        : transition.fromClipId,
  }))
}

function applyTransitionSpecs(
  content: CompositionContent,
  targetClipId: string,
  rawSpecs: unknown,
): CompositionResult<ShotTransition[]> {
  if (rawSpecs === undefined) return ok([])
  if (!Array.isArray(rawSpecs)) {
    return fail('INVALID_SCHEMA', '$.transitions', 'not-array')
  }
  const target = content.clips.find((clip) => clip.id === targetClipId)
  if (target === undefined) {
    return fail('NOT_FOUND', '$.clipId', 'unknown-clip', targetClipId)
  }
  const existingPairs = new Set(
    content.transitions.map((transition) =>
      transitionKey(transition.fromClipId, transition.toClipId),
    ),
  )
  const existingIds = new Set(content.transitions.map((transition) => transition.id))
  const added: ShotTransition[] = []
  for (let index = 0; index < rawSpecs.length; index += 1) {
    const raw = rawSpecs[index]
    const path = `$.transitions[${index}]`
    if (!isRecord(raw)) return fail('INVALID_SCHEMA', path, 'not-object')
    const unknown = unknownKey(raw, TRANSITION_SPEC_KEYS, path)
    if (unknown) return unknown
    for (const key of TRANSITION_SPEC_KEYS) {
      if (!(key in raw)) return fail('INVALID_SCHEMA', `${path}.${key}`, 'missing-field')
    }
    const id = raw['id']
    const kind = raw['kind']
    const withClipId = raw['withClipId']
    if (!isNonEmptyString(id) || !ID_PATTERN.test(id)) {
      return fail('INVALID_SCHEMA', `${path}.id`, 'pattern-mismatch')
    }
    if (kind !== 'crossfade') {
      return fail('INVALID_SCHEMA', `${path}.kind`, 'enum-mismatch')
    }
    if (!isNonEmptyString(withClipId) || !ID_PATTERN.test(withClipId)) {
      return fail('INVALID_SCHEMA', `${path}.withClipId`, 'pattern-mismatch')
    }
    if (withClipId === targetClipId) {
      return fail('TRANSITION_CONFLICT', `${path}.withClipId`, 'transition-self-pair')
    }
    const other = content.clips.find((clip) => clip.id === withClipId)
    if (other === undefined) {
      return fail('NOT_FOUND', `${path}.withClipId`, 'unknown-clip', withClipId)
    }
    const targetLock = checkClipWritable(content, target, path)
    if (targetLock !== null) return { ok: false, error: targetLock }
    const otherLock = checkClipWritable(content, other, path)
    if (otherLock !== null) return { ok: false, error: otherLock }
    if (existingIds.has(id) || added.some((entry) => entry.id === id)) {
      return fail('TRANSITION_CONFLICT', `${path}.id`, 'duplicate-transition-id')
    }
    if (
      target.role !== 'shot' ||
      other.role !== 'shot' ||
      target.trackId !== other.trackId
    ) {
      return fail(
        'TRANSITION_CONFLICT',
        path,
        'transition-requires-shot-same-track',
      )
    }
    if (overlapSpan(target.span, other.span) === null) {
      return fail('TRANSITION_CONFLICT', path, 'transition-without-overlap')
    }
    const ordered = orderPair(target, other)
    const key = transitionKey(ordered.fromClipId, ordered.toClipId)
    if (existingPairs.has(key) || added.some((entry) => {
      return transitionKey(entry.fromClipId, entry.toClipId) === key
    })) {
      return fail('TRANSITION_CONFLICT', path, 'duplicate-transition-pair')
    }
    existingPairs.add(key)
    existingIds.add(id)
    added.push({
      id,
      trackId: target.trackId,
      fromClipId: ordered.fromClipId,
      toClipId: ordered.toClipId,
      kind,
    })
  }
  content.transitions.push(...added)
  return ok(added)
}

function checkClipWritable(
  content: CompositionContent,
  clip: Clip,
  path: string,
): CompositionError | null {
  const track = content.tracks.find((candidate) => candidate.id === clip.trackId)
  if (clip.locked) {
    return {
      code: 'LOCKED',
      path,
      detail: 'clip-locked',
      object: `clip:${clip.id}`,
      recovery: 'unlock-clip-first',
    }
  }
  if (track?.locked === true) {
    return {
      code: 'LOCKED',
      path,
      detail: 'track-locked',
      object: `track:${track.id}`,
      recovery: 'unlock-track-first',
    }
  }
  return null
}

function lockedFailure(
  content: CompositionContent,
  clip: Clip,
  path: string,
): CompositionError | null {
  return checkClipWritable(content, clip, path)
}

function lockedTransitionFailure(
  content: CompositionContent,
  clipId: string,
  path: string,
): CompositionError | null {
  for (const transition of content.transitions) {
    if (transition.fromClipId !== clipId && transition.toClipId !== clipId) {
      continue
    }
    const otherId =
      transition.fromClipId === clipId ? transition.toClipId : transition.fromClipId
    const other = content.clips.find((clip) => clip.id === otherId)
    if (other === undefined) continue
    const error = checkClipWritable(content, other, path)
    if (error !== null) return error
  }
  return null
}

function applyOperation(
  content: CompositionContent,
  op: EditOperation,
): CompositionResult<{ inverse: EditOperation[] }> {
  switch (op.type) {
    case 'AddTrack': {
      const trackResult = validateTrackObject(op.track, '$.track')
      if (!trackResult.ok) return trackResult
      const track = trackResult.value
      if (content.tracks.some((candidate) => candidate.id === track.id)) {
        return fail('DUPLICATE_ID', '$.track.id', 'duplicate-id', track.id)
      }
      let index = content.tracks.length
      if (op.index !== undefined) {
        if (!isNonNegativeSafeInt(op.index) || op.index > content.tracks.length) {
          return fail('INVALID_COMMAND', '$.index', 'index-out-of-range')
        }
        index = op.index
      }
      content.tracks.splice(index, 0, structuredClone(track))
      const inverse: EditOperation[] = []
      if (track.locked) {
        inverse.push({
          type: 'SetTrackFlags',
          trackId: track.id,
          flags: { locked: false },
        })
      }
      inverse.push({ type: 'RemoveTrack', trackId: track.id })
      return ok({ inverse })
    }

    case 'RemoveTrack': {
      const trackId = op.trackId
      if (!isNonEmptyString(trackId) || !ID_PATTERN.test(trackId)) {
        return fail('INVALID_SCHEMA', '$.trackId', 'pattern-mismatch')
      }
      const index = content.tracks.findIndex((track) => track.id === trackId)
      if (index === -1) return fail('NOT_FOUND', '$.trackId', 'unknown-track', trackId)
      const track = content.tracks[index]
      if (track === undefined) return fail('NOT_FOUND', '$.trackId', 'unknown-track', trackId)
      if (track.locked) {
        return fail('LOCKED', '$.trackId', 'track-locked', `track:${trackId}`, 'unlock-track-first')
      }
      if (content.clips.some((clip) => clip.trackId === trackId)) {
        return fail('TRACK_NOT_EMPTY', '$.trackId', 'track-has-clips', `track:${trackId}`)
      }
      content.tracks.splice(index, 1)
      return ok({
        inverse: [{ type: 'AddTrack', track: structuredClone(track), index }],
      })
    }

    case 'SetTrackFlags': {
      const trackId = op.trackId
      if (!isNonEmptyString(trackId) || !ID_PATTERN.test(trackId)) {
        return fail('INVALID_SCHEMA', '$.trackId', 'pattern-mismatch')
      }
      const track = content.tracks.find((candidate) => candidate.id === trackId)
      if (track === undefined) {
        return fail('NOT_FOUND', '$.trackId', 'unknown-track', trackId)
      }
      const rawFlags = op.flags
      if (!isRecord(rawFlags)) return fail('INVALID_SCHEMA', '$.flags', 'not-object')
      const unknown = unknownKey(rawFlags, TRACK_FLAG_KEYS, '$.flags')
      if (unknown) return unknown
      const keys = Object.keys(rawFlags)
      if (keys.length === 0) return fail('INVALID_COMMAND', '$.flags', 'empty-flags')
      const patch: TrackFlagsPatch = {}
      for (const key of keys) {
        const value = rawFlags[key]
        if (key === 'name') {
          if (!isNonEmptyString(value)) {
            return fail('INVALID_SCHEMA', '$.flags.name', 'empty-string')
          }
          patch.name = value
        } else {
          if (!isBoolean(value)) {
            return fail('INVALID_SCHEMA', `$.flags.${key}`, 'not-boolean')
          }
          if (key === 'locked') patch.locked = value
          else if (key === 'collapsed') patch.collapsed = value
          else if (key === 'muted') patch.muted = value
          else if (key === 'solo') patch.solo = value
          else patch.hidden = value
        }
      }
      const onlyUnlock = keys.length === 1 && patch.locked === false
      if (track.locked && !onlyUnlock) {
        return fail(
          'LOCKED',
          '$.trackId',
          'track-locked',
          `track:${trackId}`,
          'unlock-track-first',
        )
      }
      const oldTrack = structuredClone(track)
      if (patch.name !== undefined) track.name = patch.name
      if (patch.locked !== undefined) track.locked = patch.locked
      if (patch.collapsed !== undefined) track.collapsed = patch.collapsed
      if (patch.muted !== undefined) track.muted = patch.muted
      if (patch.solo !== undefined) track.solo = patch.solo
      if (patch.hidden !== undefined) track.hidden = patch.hidden

      const oldOther: TrackFlagsPatch = {}
      if (track.name !== oldTrack.name) oldOther.name = oldTrack.name
      if (track.collapsed !== oldTrack.collapsed) oldOther.collapsed = oldTrack.collapsed
      if (track.muted !== oldTrack.muted) oldOther.muted = oldTrack.muted
      if (track.solo !== oldTrack.solo) oldOther.solo = oldTrack.solo
      if (track.hidden !== oldTrack.hidden) oldOther.hidden = oldTrack.hidden
      const inverse: EditOperation[] = []
      if (oldTrack.locked === false && track.locked === true) {
        inverse.push({
          type: 'SetTrackFlags',
          trackId,
          flags: { locked: false },
        })
        if (Object.keys(oldOther).length > 0) {
          inverse.push({ type: 'SetTrackFlags', trackId, flags: oldOther })
        }
      } else if (oldTrack.locked === true && track.locked === false) {
        inverse.push({ type: 'SetTrackFlags', trackId, flags: { locked: true } })
      } else if (oldTrack.locked === false && track.locked === false) {
        if (Object.keys(oldOther).length > 0) {
          inverse.push({ type: 'SetTrackFlags', trackId, flags: oldOther })
        }
      }
      return ok({ inverse })
    }

    case 'AddClip': {
      const clipVerdict = validateClip(op.clip)
      if (!clipVerdict.ok) return schemaFailure(clipVerdict.errors, '$.clip')
      const transforms = normalizeTransforms(op.clip.transforms, '$.clip.transforms')
      if (!transforms.ok) return transforms
      const clip: Clip = structuredClone(op.clip)
      clip.transforms = transforms.value
      if (content.clips.some((candidate) => candidate.id === clip.id)) {
        return fail('DUPLICATE_ID', '$.clip.id', 'duplicate-id', clip.id)
      }
      const track = content.tracks.find((candidate) => candidate.id === clip.trackId)
      if (track === undefined) {
        return fail('NOT_FOUND', '$.clip.trackId', 'unknown-track', clip.trackId)
      }
      if (track.locked) {
        return fail('LOCKED', '$.clip.trackId', 'track-locked', `track:${track.id}`, 'unlock-track-first')
      }
      if (clip.role !== track.role) {
        return fail('CLIP_ROLE_MISMATCH', '$.clip.role', 'role-track-mismatch')
      }
      if (clip.span.end > content.spec.durationTicks) {
        return fail('CLIP_OUT_OF_BOUNDS', '$.clip.span', 'outside-project-duration')
      }
      let index = content.clips.length
      if (op.index !== undefined) {
        if (!isNonNegativeSafeInt(op.index) || op.index > content.clips.length) {
          return fail('INVALID_COMMAND', '$.index', 'index-out-of-range')
        }
        index = op.index
      }
      content.clips.splice(index, 0, clip)
      const specs = op.transitions
      const addedTransitions = applyTransitionSpecs(content, clip.id, specs)
      if (!addedTransitions.ok) return addedTransitions
      const inverse: EditOperation[] = []
      if (clip.locked) {
        inverse.push({
          type: 'EditClip',
          clipId: clip.id,
          patch: { locked: false },
        })
      }
      inverse.push({ type: 'DeleteClip', clipId: clip.id })
      return ok({ inverse })
    }

    case 'MoveClip': {
      const clipId = op.clipId
      if (!isNonEmptyString(clipId) || !ID_PATTERN.test(clipId)) {
        return fail('INVALID_SCHEMA', '$.clipId', 'pattern-mismatch')
      }
      const clipIndex = findClipIndex(content, clipId)
      if (clipIndex === -1) {
        return fail('NOT_FOUND', '$.clipId', 'unknown-clip', clipId)
      }
      const clip = content.clips[clipIndex]
      if (clip === undefined) {
        return fail('NOT_FOUND', '$.clipId', 'unknown-clip', clipId)
      }
      const locked = lockedFailure(content, clip, '$.clipId')
      if (locked !== null) return { ok: false, error: locked }
      const transitionLock = lockedTransitionFailure(content, clipId, '$.clipId')
      if (transitionLock !== null) return { ok: false, error: transitionLock }
      const startTick = op.startTick
      if (!isNonNegativeSafeInt(startTick)) {
        return fail('INVALID_SCHEMA', '$.startTick', 'not-safe-integer')
      }
      const destTrackId = op.trackId ?? clip.trackId
      if (!isNonEmptyString(destTrackId) || !ID_PATTERN.test(destTrackId)) {
        return fail('INVALID_SCHEMA', '$.trackId', 'pattern-mismatch')
      }
      const destTrack = content.tracks.find((track) => track.id === destTrackId)
      if (destTrack === undefined) {
        return fail('NOT_FOUND', '$.trackId', 'unknown-track', destTrackId)
      }
      if (destTrack.locked) {
        return fail('LOCKED', '$.trackId', 'track-locked', `track:${destTrackId}`, 'unlock-track-first')
      }
      if (clip.role !== destTrack.role) {
        return fail('CLIP_ROLE_MISMATCH', '$.trackId', 'role-track-mismatch')
      }
      const duration = clip.span.end - clip.span.start
      if (startTick > MAX_SAFE - duration) {
        return fail('INVALID_SCHEMA', '$.startTick', 'tick-overflow')
      }
      const endTick = startTick + duration
      if (endTick > content.spec.durationTicks) {
        return fail('CLIP_OUT_OF_BOUNDS', '$.startTick', 'outside-project-duration')
      }
      const beforeTransitions = collectTransitionsForClip(content, clipId)
      const oldStart = clip.span.start
      const oldTrackId = clip.trackId
      clip.span = { start: startTick, end: endTick }
      clip.trackId = destTrackId
      normalizeInvolvingTransitions(content, clipId)
      const specs = applyTransitionSpecs(content, clipId, op.transitions)
      if (!specs.ok) return specs
      const afterIdentities = new Set(
        content.transitions.map(transitionUnorderedIdentity),
      )
      const removed = beforeTransitions.filter(
        (transition) => !afterIdentities.has(transitionUnorderedIdentity(transition)),
      )
      const inverse: EditOperation = {
        type: 'MoveClip',
        clipId,
        startTick: oldStart,
        trackId: oldTrackId,
      }
      if (removed.length > 0) {
        inverse.transitions = transitionSpecsFor(removed, clipId)
      }
      return ok({ inverse: [inverse] })
    }

    case 'TrimClip': {
      const clipId = op.clipId
      if (!isNonEmptyString(clipId) || !ID_PATTERN.test(clipId)) {
        return fail('INVALID_SCHEMA', '$.clipId', 'pattern-mismatch')
      }
      const clipIndex = findClipIndex(content, clipId)
      if (clipIndex === -1) {
        return fail('NOT_FOUND', '$.clipId', 'unknown-clip', clipId)
      }
      const clip = content.clips[clipIndex]
      if (clip === undefined) {
        return fail('NOT_FOUND', '$.clipId', 'unknown-clip', clipId)
      }
      const locked = lockedFailure(content, clip, '$.clipId')
      if (locked !== null) return { ok: false, error: locked }
      const transitionLock = lockedTransitionFailure(content, clipId, '$.clipId')
      if (transitionLock !== null) return { ok: false, error: transitionLock }
      const edge = op.edge
      if (edge !== 'start' && edge !== 'end') {
        return fail('INVALID_COMMAND', '$.edge', 'invalid-edge')
      }
      const toTick = op.toTick
      if (!isNonNegativeSafeInt(toTick)) {
        return fail('INVALID_SCHEMA', '$.toTick', 'not-safe-integer')
      }
      if (toTick > content.spec.durationTicks) {
        return fail('CLIP_OUT_OF_BOUNDS', '$.toTick', 'outside-project-duration')
      }
      const oldSpan: Span = { start: clip.span.start, end: clip.span.end }
      const rate = getClipRate(clip)
      if (edge === 'start') {
        if (toTick >= clip.span.end) {
          return fail('INVALID_SCHEMA', '$.toTick', 'span-order')
        }
        const delta = toTick - clip.span.start
        const sourceDelta = mulDivExact(delta, rate.numerator, rate.denominator)
        if (!sourceDelta.ok) {
          if (sourceDelta.reason === 'non-integer') {
            return fail('NON_INTEGER_SOURCE_TICK', '$.toTick', 'non-integer-source-tick')
          }
          return fail('INVALID_SCHEMA', '$.toTick', 'tick-overflow')
        }
        const nextSourceIn = clip.sourceIn + sourceDelta.value
        if (!Number.isSafeInteger(nextSourceIn)) {
          return fail('INVALID_SCHEMA', '$.toTick', 'tick-overflow')
        }
        if (nextSourceIn < 0) {
          return fail('SOURCE_RANGE', '$.toTick', 'source-in-below-zero')
        }
        clip.span.start = toTick
        clip.sourceIn = nextSourceIn
      } else {
        if (toTick <= clip.span.start) {
          return fail('INVALID_SCHEMA', '$.toTick', 'span-order')
        }
        clip.span.end = toTick
      }
      const beforeTransitions = collectTransitionsForClip(content, clipId)
      normalizeInvolvingTransitions(content, clipId)
      const specs = applyTransitionSpecs(content, clipId, op.transitions)
      if (!specs.ok) return specs
      const afterIdentities = new Set(
        content.transitions.map(transitionUnorderedIdentity),
      )
      const removed = beforeTransitions.filter(
        (transition) => !afterIdentities.has(transitionUnorderedIdentity(transition)),
      )
      const inverse: EditOperation = {
        type: 'TrimClip',
        clipId,
        edge,
        toTick: edge === 'start' ? oldSpan.start : oldSpan.end,
      }
      if (removed.length > 0) {
        inverse.transitions = transitionSpecsFor(removed, clipId)
      }
      return ok({ inverse: [inverse] })
    }

    case 'SplitClip': {
      const clipId = op.clipId
      if (!isNonEmptyString(clipId) || !ID_PATTERN.test(clipId)) {
        return fail('INVALID_SCHEMA', '$.clipId', 'pattern-mismatch')
      }
      const rightClipId = op.rightClipId
      if (!isNonEmptyString(rightClipId) || !ID_PATTERN.test(rightClipId)) {
        return fail('INVALID_SCHEMA', '$.rightClipId', 'pattern-mismatch')
      }
      const clipIndex = findClipIndex(content, clipId)
      if (clipIndex === -1) {
        return fail('NOT_FOUND', '$.clipId', 'unknown-clip', clipId)
      }
      const clip = content.clips[clipIndex]
      if (clip === undefined) {
        return fail('NOT_FOUND', '$.clipId', 'unknown-clip', clipId)
      }
      if (rightClipId === clipId) {
        return fail('INVALID_COMMAND', '$.rightClipId', 'same-clip-id')
      }
      if (content.clips.some((candidate) => candidate.id === rightClipId)) {
        return fail('DUPLICATE_ID', '$.rightClipId', 'duplicate-id', rightClipId)
      }
      const locked = lockedFailure(content, clip, '$.clipId')
      if (locked !== null) return { ok: false, error: locked }
      const transitionLock = lockedTransitionFailure(content, clipId, '$.clipId')
      if (transitionLock !== null) return { ok: false, error: transitionLock }
      const atTick = op.atTick
      if (!isNonNegativeSafeInt(atTick)) {
        return fail('INVALID_SCHEMA', '$.atTick', 'not-safe-integer')
      }
      if (atTick <= clip.span.start || atTick >= clip.span.end) {
        return fail('INVALID_COMMAND', '$.atTick', 'split-outside-span')
      }
      if (
        content.transitions.some(
          (transition) =>
            transition.fromClipId === clipId || transition.toClipId === clipId,
        )
      ) {
        return fail(
          'TRANSITION_CONFLICT',
          '$.clipId',
          'split-transition-involved',
          `clip:${clipId}`,
        )
      }
      const rate = getClipRate(clip)
      const leftLength = atTick - clip.span.start
      const sourceDelta = mulDivExact(leftLength, rate.numerator, rate.denominator)
      if (!sourceDelta.ok) {
        if (sourceDelta.reason === 'non-integer') {
          return fail('NON_INTEGER_SOURCE_TICK', '$.atTick', 'non-integer-source-tick')
        }
        return fail('INVALID_SCHEMA', '$.atTick', 'tick-overflow')
      }
      const rightSourceIn = clip.sourceIn + sourceDelta.value
      if (!Number.isSafeInteger(rightSourceIn) || rightSourceIn < 0) {
        return fail('INVALID_SCHEMA', '$.atTick', 'tick-overflow')
      }
      const oldEnd = clip.span.end
      const right: Clip = structuredClone(clip)
      right.id = rightClipId
      right.span = { start: atTick, end: oldEnd }
      right.sourceIn = rightSourceIn
      clip.span.end = atTick
      content.clips.splice(clipIndex + 1, 0, right)
      return ok({
        inverse: [
          { type: 'DeleteClip', clipId: rightClipId },
          { type: 'TrimClip', clipId, edge: 'end', toTick: oldEnd },
        ],
      })
    }

    case 'DuplicateClip': {
      const clipId = op.clipId
      if (!isNonEmptyString(clipId) || !ID_PATTERN.test(clipId)) {
        return fail('INVALID_SCHEMA', '$.clipId', 'pattern-mismatch')
      }
      const newClipId = op.newClipId
      if (!isNonEmptyString(newClipId) || !ID_PATTERN.test(newClipId)) {
        return fail('INVALID_SCHEMA', '$.newClipId', 'pattern-mismatch')
      }
      if (newClipId === clipId) {
        return fail('INVALID_COMMAND', '$.newClipId', 'same-clip-id')
      }
      const source = content.clips.find((clip) => clip.id === clipId)
      if (source === undefined) {
        return fail('NOT_FOUND', '$.clipId', 'unknown-clip', clipId)
      }
      const locked = lockedFailure(content, source, '$.clipId')
      if (locked !== null) return { ok: false, error: locked }
      if (content.clips.some((clip) => clip.id === newClipId)) {
        return fail('DUPLICATE_ID', '$.newClipId', 'duplicate-id', newClipId)
      }
      const offsetTicks = op.offsetTicks
      if (!isSafeInt(offsetTicks)) {
        return fail('INVALID_SCHEMA', '$.offsetTicks', 'not-safe-integer')
      }
      const destTrackId = op.trackId ?? source.trackId
      if (!isNonEmptyString(destTrackId) || !ID_PATTERN.test(destTrackId)) {
        return fail('INVALID_SCHEMA', '$.trackId', 'pattern-mismatch')
      }
      const destTrack = content.tracks.find((track) => track.id === destTrackId)
      if (destTrack === undefined) {
        return fail('NOT_FOUND', '$.trackId', 'unknown-track', destTrackId)
      }
      if (destTrack.locked) {
        return fail('LOCKED', '$.trackId', 'track-locked', `track:${destTrackId}`, 'unlock-track-first')
      }
      if (source.role !== destTrack.role) {
        return fail('CLIP_ROLE_MISMATCH', '$.trackId', 'role-track-mismatch')
      }
      const duration = source.span.end - source.span.start
      const newStart = source.span.start + offsetTicks
      if (!Number.isSafeInteger(newStart)) {
        return fail('INVALID_SCHEMA', '$.offsetTicks', 'tick-overflow')
      }
      if (newStart < 0 || newStart > MAX_SAFE - duration) {
        return fail('CLIP_OUT_OF_BOUNDS', '$.offsetTicks', 'outside-project-duration')
      }
      const newEnd = newStart + duration
      if (newEnd > content.spec.durationTicks) {
        return fail('CLIP_OUT_OF_BOUNDS', '$.offsetTicks', 'outside-project-duration')
      }
      const copy: Clip = structuredClone(source)
      copy.id = newClipId
      copy.trackId = destTrackId
      copy.span = { start: newStart, end: newEnd }
      content.clips.push(copy)
      const specs = applyTransitionSpecs(content, newClipId, op.transitions)
      if (!specs.ok) return specs
      return ok({ inverse: [{ type: 'DeleteClip', clipId: newClipId }] })
    }

    case 'DeleteClip': {
      const clipId = op.clipId
      if (!isNonEmptyString(clipId) || !ID_PATTERN.test(clipId)) {
        return fail('INVALID_SCHEMA', '$.clipId', 'pattern-mismatch')
      }
      const clipIndex = findClipIndex(content, clipId)
      if (clipIndex === -1) {
        return fail('NOT_FOUND', '$.clipId', 'unknown-clip', clipId)
      }
      const clip = content.clips[clipIndex]
      if (clip === undefined) {
        return fail('NOT_FOUND', '$.clipId', 'unknown-clip', clipId)
      }
      const locked = lockedFailure(content, clip, '$.clipId')
      if (locked !== null) return { ok: false, error: locked }
      const transitionLock = lockedTransitionFailure(content, clipId, '$.clipId')
      if (transitionLock !== null) return { ok: false, error: transitionLock }
      const removedTransitions = collectTransitionsForClip(content, clipId)
      content.clips.splice(clipIndex, 1)
      content.transitions = content.transitions.filter(
        (transition) =>
          transition.fromClipId !== clipId && transition.toClipId !== clipId,
      )
      const inverse: EditOperation = {
        type: 'AddClip',
        clip: structuredClone(clip),
        index: clipIndex,
      }
      if (removedTransitions.length > 0) {
        inverse.transitions = transitionSpecsFor(removedTransitions, clipId)
      }
      return ok({ inverse: [inverse] })
    }

    case 'EditClip': {
      const clipId = op.clipId
      if (!isNonEmptyString(clipId) || !ID_PATTERN.test(clipId)) {
        return fail('INVALID_SCHEMA', '$.clipId', 'pattern-mismatch')
      }
      const clipIndex = findClipIndex(content, clipId)
      if (clipIndex === -1) {
        return fail('NOT_FOUND', '$.clipId', 'unknown-clip', clipId)
      }
      const clip = content.clips[clipIndex]
      if (clip === undefined) {
        return fail('NOT_FOUND', '$.clipId', 'unknown-clip', clipId)
      }
      const rawPatch = op.patch
      if (!isRecord(rawPatch)) return fail('INVALID_SCHEMA', '$.patch', 'not-object')
      const unknown = unknownKey(rawPatch, CLIP_PATCH_KEYS, '$.patch')
      if (unknown) return unknown
      const keys = Object.keys(rawPatch)
      if (keys.length === 0) return fail('INVALID_COMMAND', '$.patch', 'empty-patch')
      const track = content.tracks.find((candidate) => candidate.id === clip.trackId)
      const onlyUnlock = keys.length === 1 && rawPatch['locked'] === false
      if (clip.locked && !onlyUnlock) {
        return fail(
          'LOCKED',
          '$.clipId',
          'clip-locked',
          `clip:${clipId}`,
          'unlock-clip-first',
        )
      }
      if (track?.locked === true) {
        return fail(
          'LOCKED',
          '$.clipId',
          'track-locked',
          `track:${track.id}`,
          'unlock-track-first',
        )
      }
      const oldClip = structuredClone(clip)
      const next: Clip = structuredClone(clip)
      const patch: CompositionClipPatch = {}
      for (const key of keys) {
        const value = rawPatch[key]
        if (key === 'intent') {
          if (typeof value !== 'string') {
            return fail('INVALID_SCHEMA', '$.patch.intent', 'not-string')
          }
          patch.intent = value
          next.intent = value
        } else if (key === 'constraints') {
          if (!Array.isArray(value)) {
            return fail('INVALID_SCHEMA', '$.patch.constraints', 'not-array')
          }
          patch.constraints = structuredClone(value) as string[]
          next.constraints = structuredClone(value) as string[]
        } else if (key === 'accepted') {
          if (value === null) {
            patch.accepted = null
            delete next.accepted
          } else {
            patch.accepted = structuredClone(value) as Ref
            next.accepted = structuredClone(value) as Ref
          }
        } else if (key === 'references') {
          if (!Array.isArray(value)) {
            return fail('INVALID_SCHEMA', '$.patch.references', 'not-array')
          }
          patch.references = structuredClone(value) as Ref[]
          next.references = structuredClone(value) as Ref[]
        } else if (key === 'transforms') {
          if (!isRecord(value)) {
            return fail('INVALID_SCHEMA', '$.patch.transforms', 'not-object')
          }
          const normalized = normalizeTransforms(value as JsonObject, '$.patch.transforms')
          if (!normalized.ok) return normalized
          patch.transforms = normalized.value
          next.transforms = structuredClone(normalized.value)
        } else if (key === 'locked') {
          if (!isBoolean(value)) {
            return fail('INVALID_SCHEMA', '$.patch.locked', 'not-boolean')
          }
          patch.locked = value
          next.locked = value
        }
      }
      const verdict = validateClip(next)
      if (!verdict.ok) return schemaFailure(verdict.errors, '$.patch')
      content.clips[clipIndex] = next

      const changedOther: CompositionClipPatch = {}
      if (next.intent !== oldClip.intent) changedOther.intent = oldClip.intent
      if (canonicalJson(next.constraints) !== canonicalJson(oldClip.constraints)) {
        changedOther.constraints = structuredClone(oldClip.constraints)
      }
      const oldHadAccepted = 'accepted' in oldClip && oldClip.accepted !== undefined
      const newHasAccepted = 'accepted' in next && next.accepted !== undefined
      if (
        oldHadAccepted !== newHasAccepted ||
        (oldHadAccepted &&
          newHasAccepted &&
          canonicalJson(oldClip.accepted) !== canonicalJson(next.accepted))
      ) {
        changedOther.accepted =
          oldHadAccepted && oldClip.accepted !== undefined
            ? structuredClone(oldClip.accepted)
            : null
      }
      if (canonicalJson(next.references) !== canonicalJson(oldClip.references)) {
        changedOther.references = structuredClone(oldClip.references)
      }
      if (canonicalJson(next.transforms) !== canonicalJson(oldClip.transforms)) {
        changedOther.transforms = structuredClone(oldClip.transforms)
      }

      const inverse: EditOperation[] = []
      const oldLocked = oldClip.locked
      const newLocked = next.locked
      const hasOtherChanges = Object.keys(changedOther).length > 0
      if (!oldLocked && newLocked) {
        inverse.push({
          type: 'EditClip',
          clipId,
          patch: { locked: false },
        })
        if (hasOtherChanges) {
          inverse.push({ type: 'EditClip', clipId, patch: changedOther })
        }
      } else if (oldLocked && !newLocked) {
        inverse.push({ type: 'EditClip', clipId, patch: { locked: true } })
      } else if (!oldLocked && !newLocked && hasOtherChanges) {
        inverse.push({ type: 'EditClip', clipId, patch: changedOther })
      }
      return ok({ inverse })
    }

    case 'SetClipRate': {
      const clipId = op.clipId
      if (!isNonEmptyString(clipId) || !ID_PATTERN.test(clipId)) {
        return fail('INVALID_SCHEMA', '$.clipId', 'pattern-mismatch')
      }
      const clipIndex = findClipIndex(content, clipId)
      if (clipIndex === -1) {
        return fail('NOT_FOUND', '$.clipId', 'unknown-clip', clipId)
      }
      const clip = content.clips[clipIndex]
      if (clip === undefined) {
        return fail('NOT_FOUND', '$.clipId', 'unknown-clip', clipId)
      }
      const locked = lockedFailure(content, clip, '$.clipId')
      if (locked !== null) return { ok: false, error: locked }
      const rate = normalizeRational(op.rate, '$.rate')
      if (!rate.ok) return rate
      const oldRate = getClipRate(clip)
      const transforms: JsonObject = structuredClone(clip.transforms)
      if (rate.value.numerator === 1 && rate.value.denominator === 1) {
        delete transforms['rate']
      } else {
        transforms['rate'] = {
          numerator: rate.value.numerator,
          denominator: rate.value.denominator,
        }
      }
      const next: Clip = structuredClone(clip)
      next.transforms = transforms
      const verdict = validateClip(next)
      if (!verdict.ok) return schemaFailure(verdict.errors, '$.rate')
      content.clips[clipIndex] = next
      return ok({
        inverse: [{ type: 'SetClipRate', clipId, rate: oldRate }],
      })
    }

    default:
      return fail('INVALID_COMMAND', '$.type', 'unknown-command-type')
  }
}

function mutateContent(
  content: CompositionContent,
  op: EditOperation,
): CompositionResult<{ content: CompositionContent; inverse: EditOperation[] }> {
  const draft = structuredClone(content)
  const outcome = applyOperation(draft, op)
  if (!outcome.ok) return outcome
  sortTransitions(draft.transitions)
  const valid = validateContent(draft)
  if (!valid.ok) return valid
  return ok({ content: draft, inverse: outcome.value.inverse })
}

function validateBaseCommand(
  state: CompositionState,
  command: unknown,
): CompositionResult<{ id: string; type: string }> {
  if (!isRecord(command)) return fail('INVALID_SCHEMA', '$', 'not-object')
  const type = command['type']
  if (typeof type !== 'string') return fail('INVALID_SCHEMA', '$.type', 'not-string')
  const allowed = COMMAND_KEYS[type]
  if (allowed === undefined) {
    return fail('INVALID_COMMAND', '$.type', 'unknown-command-type')
  }
  const unknown = unknownKey(command, allowed, '$')
  if (unknown) return unknown
  const id = command['id']
  if (!isNonEmptyString(id) || !ID_PATTERN.test(id)) {
    return fail('INVALID_SCHEMA', '$.id', 'pattern-mismatch')
  }
  const expectedRev = command['expectedRev']
  if (!isNonNegativeSafeInt(expectedRev)) {
    return fail('INVALID_SCHEMA', '$.expectedRev', 'not-safe-integer')
  }
  if (expectedRev !== state.revision) {
    return fail(
      'STALE_REV',
      '$.expectedRev',
      'rev-mismatch',
      `project:${state.projectId}`,
      'refresh-projection',
    )
  }
  return ok({ id, type })
}

export function applyCompositionCommand(
  state: CompositionState,
  command: CompositionCommand,
): CompositionResult<CompositionState> {
  const base = validateBaseCommand(state, command)
  if (!base.ok) return base
  if (base.value.type === 'Undo' || base.value.type === 'Redo') {
    const raw = command as unknown as Record<string, unknown>
    const target = raw['targetCommandId']
    if (!isNonEmptyString(target) || !ID_PATTERN.test(target)) {
      return fail('INVALID_SCHEMA', '$.targetCommandId', 'pattern-mismatch')
    }
    if (base.value.type === 'Undo') {
      const stack = state.history.undo
      const entry = stack[stack.length - 1]
      if (entry === undefined) {
        return fail('UNDO_EMPTY', '$', 'undo-stack-empty')
      }
      if (entry.commandId !== target) {
        return fail(
          'UNDO_TARGET_MISMATCH',
          '$.targetCommandId',
          'target-is-not-undo-top',
          `command:${target}`,
        )
      }
      let content = contentOf(state)
      for (const inverseOp of entry.inverse) {
        const step = mutateContent(content, inverseOp)
        if (!step.ok) return step
        content = step.value.content
      }
      return ok({
        ...content,
        revision: state.revision + 1,
        history: {
          undo: stack.slice(0, -1),
          redo: [...state.history.redo, entry],
        },
      })
    }
    const redoStack = state.history.redo
    const entry = redoStack[redoStack.length - 1]
    if (entry === undefined) {
      return fail('REDO_EMPTY', '$', 'redo-stack-empty')
    }
    if (entry.commandId !== target) {
      return fail(
        'REDO_TARGET_MISMATCH',
        '$.targetCommandId',
        'target-is-not-redo-top',
        `command:${target}`,
      )
    }
    const step = mutateContent(contentOf(state), entry.original)
    if (!step.ok) return step
    return ok({
      ...step.value.content,
      revision: state.revision + 1,
      history: {
        undo: [...state.history.undo, entry],
        redo: redoStack.slice(0, -1),
      },
    })
  }

  const raw = command as unknown as Record<string, unknown>
  const op = { ...raw } as Record<string, unknown>
  delete op['id']
  delete op['expectedRev']
  const outcome = mutateContent(contentOf(state), op as unknown as EditOperation)
  if (!outcome.ok) return outcome
  const entry: HistoryEntry = {
    commandId: base.value.id,
    original: structuredClone(op as unknown as EditOperation),
    inverse: outcome.value.inverse,
  }
  return ok({
    ...outcome.value.content,
    revision: state.revision + 1,
    history: {
      undo: [...state.history.undo, entry],
      redo: [],
    },
  })
}

export function isPlaceholderClip(clip: Clip): boolean {
  return clip.references.length === 0 && clip.accepted === undefined
}

export function listPlaceholders(state: CompositionState): Clip[] {
  return state.clips.filter(isPlaceholderClip)
}

export function transitionOverlapSpan(
  state: CompositionState,
  transitionId: string,
): CompositionResult<Span> {
  if (!isNonEmptyString(transitionId) || !ID_PATTERN.test(transitionId)) {
    return fail('INVALID_SCHEMA', '$.transitionId', 'pattern-mismatch')
  }
  const transition = state.transitions.find((candidate) => candidate.id === transitionId)
  if (transition === undefined) {
    return fail('NOT_FOUND', '$.transitionId', 'unknown-transition', transitionId)
  }
  const from = state.clips.find((clip) => clip.id === transition.fromClipId)
  const to = state.clips.find((clip) => clip.id === transition.toClipId)
  if (from === undefined || to === undefined) {
    return fail('TRANSITION_CONFLICT', '$.transitionId', 'transition-missing-clip')
  }
  const span = overlapSpan(from.span, to.span)
  if (span === null) {
    return fail('TRANSITION_CONFLICT', '$.transitionId', 'stale-transition')
  }
  return ok(span)
}

export function buildExportProjection(state: CompositionState): ExportProjection {
  const timebase = mustTimebase(state.spec)
  const frameCount =
    state.spec.mode === 'audio' || timebase.ticksPerFrame === null
      ? null
      : state.spec.durationTicks / timebase.ticksPerFrame
  const included = (track: Track): boolean => {
    if (state.spec.mode === 'audio') {
      return track.role === 'audio' && !track.muted
    }
    if (track.role === 'audio') return !track.muted
    return !track.hidden
  }
  const includedTracks = state.tracks.filter(included)
  const includedTrackIds = new Set(includedTracks.map((track) => track.id))
  const clips = state.clips
    .filter((clip) => includedTrackIds.has(clip.trackId))
    .map((clip) => structuredClone(clip))
  const includedClipIds = new Set(clips.map((clip) => clip.id))
  const transitions = state.transitions
    .filter(
      (transition) =>
        includedTrackIds.has(transition.trackId) &&
        includedClipIds.has(transition.fromClipId) &&
        includedClipIds.has(transition.toClipId),
    )
    .map((transition) => structuredClone(transition))
  return {
    projectId: state.projectId,
    mode: state.spec.mode,
    spec: structuredClone(state.spec),
    timebase,
    durationTicks: state.spec.durationTicks,
    frameCount,
    tracks: includedTracks.map((track) => ({
      id: track.id,
      role: track.role,
      name: track.name,
    })),
    clips,
    transitions,
  }
}

export function exportDigest(state: CompositionState): string {
  return sha256Hex(canonicalJson(buildExportProjection(state)))
}

export function monitorAudibleTrackIds(state: CompositionState): string[] {
  const audioTracks = state.tracks.filter((track) => track.role === 'audio')
  const soloed = audioTracks.filter((track) => track.solo)
  const selected = soloed.length > 0 ? soloed : audioTracks
  return selected.filter((track) => !track.muted).map((track) => track.id)
}

interface SnapCandidate {
  tick: number
  kind: SnapTargetKind
}

interface ParsedSnapOptions {
  enabled: boolean
  thresholdTicks: number
  gridTicks: number | null | undefined
  includeClipEdges: boolean
  excludeClipIds: Set<string>
  includeProjectBounds: boolean
}

function parseSnapOptions(
  options: SnapOptions,
): CompositionResult<ParsedSnapOptions> {
  if (!isRecord(options)) return fail('INVALID_SCHEMA', '$.options', 'not-object')
  const unknown = unknownKey(
    options as unknown as Record<string, unknown>,
    SNAP_OPTION_KEYS,
    '$.options',
  )
  if (unknown) return unknown
  const thresholdTicks = options.thresholdTicks
  if (!isNonNegativeSafeInt(thresholdTicks)) {
    return fail('INVALID_SCHEMA', '$.options.thresholdTicks', 'not-safe-integer')
  }
  const enabled = options.enabled ?? true
  if (!isBoolean(enabled)) {
    return fail('INVALID_SCHEMA', '$.options.enabled', 'not-boolean')
  }
  const grid = options.gridTicks
  if (grid !== undefined && grid !== null && !isPositiveSafeInt(grid)) {
    return fail('INVALID_SCHEMA', '$.options.gridTicks', 'not-safe-integer')
  }
  const includeClipEdges = options.includeClipEdges ?? true
  if (!isBoolean(includeClipEdges)) {
    return fail('INVALID_SCHEMA', '$.options.includeClipEdges', 'not-boolean')
  }
  const includeProjectBounds = options.includeProjectBounds ?? true
  if (!isBoolean(includeProjectBounds)) {
    return fail('INVALID_SCHEMA', '$.options.includeProjectBounds', 'not-boolean')
  }
  const excludeRaw = options.excludeClipIds ?? []
  if (!Array.isArray(excludeRaw)) {
    return fail('INVALID_SCHEMA', '$.options.excludeClipIds', 'not-array')
  }
  const excludeClipIds = new Set<string>()
  for (const entry of excludeRaw) {
    if (typeof entry !== 'string') {
      return fail('INVALID_SCHEMA', '$.options.excludeClipIds', 'not-string')
    }
    excludeClipIds.add(entry)
  }
  return ok({
    enabled,
    thresholdTicks,
    gridTicks: grid,
    includeClipEdges,
    excludeClipIds,
    includeProjectBounds,
  })
}

function gridCandidates(rawTick: number, grid: number): number[] {
  const bigRaw = BigInt(rawTick)
  const bigGrid = BigInt(grid)
  const remainder = bigRaw % bigGrid
  const floorBig = (bigRaw - remainder) / bigGrid
  const floor = remainder < 0n ? (floorBig - 1n) * bigGrid : floorBig * bigGrid
  const ceil = floor + bigGrid
  const limit = BigInt(MAX_SAFE)
  const values: number[] = []
  for (const value of [floor, ceil]) {
    if (value >= 0n && value <= limit) values.push(Number(value))
  }
  return values
}

const SNAP_PRIORITY: Record<SnapTargetKind, number> = {
  project: 0,
  clip: 1,
  grid: 2,
}

export function snapTick(
  state: CompositionState,
  rawTick: number,
  options: SnapOptions,
): CompositionResult<SnapResult> {
  if (!isSafeInt(rawTick)) {
    return fail('INVALID_SCHEMA', '$.rawTick', 'not-safe-integer')
  }
  const parsed = parseSnapOptions(options)
  if (!parsed.ok) return parsed
  const config = parsed.value
  if (!config.enabled) {
    return ok({ tick: rawTick, snapped: false, target: null, distance: 0 })
  }

  let grid: number | null
  if (config.gridTicks === null) {
    grid = null
  } else if (config.gridTicks !== undefined) {
    grid = config.gridTicks
  } else if (state.spec.mode === 'audio-visual') {
    const timebase = mustTimebase(state.spec)
    grid = timebase.ticksPerFrame
  } else {
    grid = null
  }

  const candidates: SnapCandidate[] = []
  if (config.includeProjectBounds) {
    candidates.push({ tick: 0, kind: 'project' })
    candidates.push({ tick: state.spec.durationTicks, kind: 'project' })
  }
  if (config.includeClipEdges) {
    const excludedTracks = new Set(
      state.tracks.filter((track) => track.hidden || track.collapsed).map((track) => track.id),
    )
    for (const clip of state.clips) {
      if (config.excludeClipIds.has(clip.id)) continue
      if (excludedTracks.has(clip.trackId)) continue
      candidates.push({ tick: clip.span.start, kind: 'clip' })
      candidates.push({ tick: clip.span.end, kind: 'clip' })
    }
  }
  if (grid !== null) {
    for (const tick of gridCandidates(rawTick, grid)) {
      candidates.push({ tick, kind: 'grid' })
    }
  }

  let best: SnapResult | null = null
  for (const candidate of candidates) {
    if (candidate.tick < 0 || candidate.tick > state.spec.durationTicks) continue
    const distance = Math.abs(candidate.tick - rawTick)
    if (distance > config.thresholdTicks) continue
    if (best === null || distance < best.distance) {
      best = {
        tick: candidate.tick,
        snapped: true,
        target: candidate.kind,
        distance,
      }
      continue
    }
    if (distance === best.distance && best.target !== null) {
      if (candidate.tick < best.tick) {
        best = {
          tick: candidate.tick,
          snapped: true,
          target: candidate.kind,
          distance,
        }
      } else if (candidate.tick === best.tick) {
        if (SNAP_PRIORITY[candidate.kind] < SNAP_PRIORITY[best.target]) {
          best = {
            tick: candidate.tick,
            snapped: true,
            target: candidate.kind,
            distance,
          }
        }
      }
    }
  }
  if (best === null) {
    return ok({ tick: rawTick, snapped: false, target: null, distance: 0 })
  }
  return ok(best)
}

export function snapMoveStart(
  state: CompositionState,
  clipId: string,
  proposedStart: number,
  options: SnapOptions,
): CompositionResult<SnapMoveResult> {
  if (!isNonEmptyString(clipId) || !ID_PATTERN.test(clipId)) {
    return fail('INVALID_SCHEMA', '$.clipId', 'pattern-mismatch')
  }
  if (!isSafeInt(proposedStart)) {
    return fail('INVALID_SCHEMA', '$.proposedStart', 'not-safe-integer')
  }
  const parsed = parseSnapOptions(options)
  if (!parsed.ok) return parsed
  const clip = state.clips.find((candidate) => candidate.id === clipId)
  if (clip === undefined) {
    return fail('NOT_FOUND', '$.clipId', 'unknown-clip', clipId)
  }
  const exclude = [...parsed.value.excludeClipIds, clipId]
  const snapOptions: SnapOptions = { ...options, excludeClipIds: exclude }
  const startSnap = snapTick(state, proposedStart, snapOptions)
  if (!startSnap.ok) return startSnap
  const duration = clip.span.end - clip.span.start
  if (proposedStart > MAX_SAFE - duration) {
    return fail('INVALID_SCHEMA', '$.proposedStart', 'tick-overflow')
  }
  const proposedEnd = proposedStart + duration
  const endSnap = snapTick(state, proposedEnd, snapOptions)
  if (!endSnap.ok) return endSnap

  const candidates: SnapMoveResult[] = []
  const validStart = (candidate: number): boolean =>
    candidate >= 0 &&
    candidate <= MAX_SAFE - duration &&
    candidate + duration <= state.spec.durationTicks
  if (startSnap.value.snapped && validStart(startSnap.value.tick)) {
    candidates.push({
      startTick: startSnap.value.tick,
      snapped: true,
      target: startSnap.value.target,
      distance: Math.abs(startSnap.value.tick - proposedStart),
    })
  }
  if (endSnap.value.snapped) {
    const candidateStart = endSnap.value.tick - duration
    if (validStart(candidateStart)) {
      candidates.push({
        startTick: candidateStart,
        snapped: true,
        target: endSnap.value.target,
        distance: Math.abs(candidateStart - proposedStart),
      })
    }
  }
  let best = candidates[0]
  for (const candidate of candidates) {
    if (best === undefined || candidate.distance < best.distance) best = candidate
  }
  if (best === undefined) {
    return ok({ startTick: proposedStart, snapped: false, target: null, distance: 0 })
  }
  return ok(best)
}

export function createTimelineView(): TimelineViewState {
  return { zoomPercent: DEFAULT_ZOOM_PERCENT, snapEnabled: true }
}

function validateView(view: TimelineViewState): CompositionResult<TimelineViewState> {
  if (!isRecord(view)) return fail('INVALID_SCHEMA', '$.view', 'not-object')
  const zoomPercent = view.zoomPercent
  if (
    !isSafeInt(zoomPercent) ||
    zoomPercent < MIN_ZOOM_PERCENT ||
    zoomPercent > MAX_ZOOM_PERCENT
  ) {
    return fail('INVALID_SCHEMA', '$.view.zoomPercent', 'invalid-zoom')
  }
  if (!isBoolean(view.snapEnabled)) {
    return fail('INVALID_SCHEMA', '$.view.snapEnabled', 'not-boolean')
  }
  return ok({ zoomPercent, snapEnabled: view.snapEnabled })
}

export function zoomTimeline(
  view: TimelineViewState,
  deltaPercent: number,
): CompositionResult<TimelineViewState> {
  const checked = validateView(view)
  if (!checked.ok) return checked
  if (!isSafeInt(deltaPercent)) {
    return fail('INVALID_SCHEMA', '$.deltaPercent', 'not-safe-integer')
  }
  const value = checked.value.zoomPercent + deltaPercent
  const clamped = Math.min(MAX_ZOOM_PERCENT, Math.max(MIN_ZOOM_PERCENT, value))
  return ok({ zoomPercent: clamped, snapEnabled: checked.value.snapEnabled })
}

export function setTimelineZoom(
  view: TimelineViewState,
  zoomPercent: number,
): CompositionResult<TimelineViewState> {
  const checked = validateView(view)
  if (!checked.ok) return checked
  if (!isSafeInt(zoomPercent)) {
    return fail('INVALID_SCHEMA', '$.zoomPercent', 'not-safe-integer')
  }
  if (zoomPercent < MIN_ZOOM_PERCENT || zoomPercent > MAX_ZOOM_PERCENT) {
    return fail('INVALID_COMMAND', '$.zoomPercent', 'zoom-out-of-range')
  }
  return ok({ zoomPercent, snapEnabled: checked.value.snapEnabled })
}

export function setSnapEnabled(
  view: TimelineViewState,
  snapEnabled: boolean,
): TimelineViewState {
  return { zoomPercent: view.zoomPercent, snapEnabled }
}
