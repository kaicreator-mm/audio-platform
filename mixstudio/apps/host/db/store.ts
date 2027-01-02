import { randomUUID } from 'node:crypto'
import { existsSync, mkdirSync, rmSync } from 'node:fs'
import { join } from 'node:path'
import { DatabaseSync } from 'node:sqlite'
import {
  COMMAND_EVENTS,
  canonicalJson,
  computeInputHash,
  computePlanDigest,
  validateCommand,
  validateCommandResult,
  validateCommandSubmission,
  validateEvent,
  validateEventForCommand,
  validateIpcRequest,
  validatePlan,
  validateProjectProjection,
} from '../../../packages/ports/src/index.ts'
import type {
  ClipPatch,
  Command,
  CommandContext,
  CommandResult,
  FactValue,
  JsonObject,
  JsonValue,
  Plan,
  ProjectEvent,
  ProjectProjection,
  Ref,
  Span,
} from '../../../packages/ports/src/index.ts'
import { HostDbError, storageFull } from './errors.ts'
import type { HostDbErrorCode } from './errors.ts'
import {
  DIGEST_PATTERN,
  ID_PATTERN,
  MediaStore,
  assertProjectId,
  sha256Hex,
} from './media.ts'
import { migrate } from './migrations.ts'
import type * as T from './types.ts'

export interface OpenHostDbOptions {
  dbPath: string
  mediaRoot: string
  now?: () => number
  migrate?: boolean
  busyTimeoutMs?: number
  /** Optional SQLite page cap used for quota enforcement and disk-full testing. */
  maxPageCount?: number
}

export interface Applied {
  affected: string[]
  kept: string[]
  conflicts: string[]
  runIds: string[]
  inverse: JsonValue | null
}

export interface RenewLeaseResult {
  effectKey: string
  leaseOwner: string
  leaseExpiresAt: number
}

interface RawProject {
  id: string
  rev: number
  head: number
  name: string
  mode: 'audio-visual' | 'audio'
  spec: string
  brief: string
  source_refs: string
  plan_rev: number | null
  plan_digest: string | null
  created_at: string
  updated_at: string
}

interface RawCommandRow {
  project_id: string
  id: string
  input_hash: string
  type: string
  result: string
  command_json: string
  inverse_json: string | null
}

interface RawClip {
  project_id: string
  id: string
  track_id: string
  role: 'shot' | 'overlay' | 'audio'
  span_start: number
  span_end: number
  source_in: number
  intent: string
  constraints: string
  transforms: string
  locked: number
  references_json: string
  accepted_resource_id: string | null
  accepted_version_id: string | null
  accepted_digest: string | null
  updated_rev: number
  accepted_rev: number | null
}

interface RawTask {
  project_id: string
  id: string
  plan_rev: number
  dag_index: number
  definition_id: string
  version: string
  depends_on: string
  targets: string
  capability_id: string
  inputs: string
  checks: string
  effect: 'pure' | 'local' | 'provider' | 'manual'
  status: T.TaskStatus
  attempt_intent: string | null
  updated_seq: number
}

interface RawRun {
  project_id: string
  id: string
  task_id: string | null
  attempt: number
  attempt_intent: string
  effect_key: string
  plan_rev: number | null
  plan_digest: string | null
  dag_index: number | null
  base_rev: number
  input_digest: string
  session_id: string
  status: T.RunStatus
  lease_owner: string | null
  lease_expires_at: number | null
  provider_request_id: string | null
  result: string | null
  error: string | null
  billed_units: number
  cost_minor: number | null
  currency: string | null
  created_seq: number
  created_at: string
  started_at: string | null
  finished_at: string | null
}

interface RawOutbox {
  effect_key: string
  project_id: string
  task_id: string | null
  run_id: string
  kind: 'task' | 'export'
  status: T.OutboxStatus
  payload: string
  lease_owner: string | null
  lease_expires_at: number | null
  attempt_count: number
  dispatched_at: number | null
  provider_request_id: string | null
  result: string | null
  error: string | null
  created_seq: number
  created_at: string
  updated_at: string
}

interface RawJoinedOutbox extends RawOutbox {
  attempt: number
  attempt_intent: string
  session_id: string
  base_rev: number
  plan_digest: string | null
  input_digest: string
  run_status: T.RunStatus
  run_result: string | null
  run_error: string | null
}

interface RawCandidate {
  project_id: string
  id: string
  task_id: string
  run_id: string
  base_rev: number
  input_digest: string
  plan_digest: string
  target_ids: string
  resource_id: string
  version_id: string
  digest: string
  status: T.CandidateStatus
  reject_reason: string | null
  created_seq: number
  accepted_seq: number | null
  created_at: string
}

interface RawVersion {
  project_id: string
  resource_id: string
  id: string
  digest: string
  content_type: string
  byte_length: number
  source_kind: string
  source_ref: string | null
  created_seq: number
  created_at: string
}

interface RawResource {
  project_id: string
  id: string
  kind: string
  created_seq: number
  created_at: string
}

interface RawFact {
  project_id: string
  field: string
  value_json: string
  updated_seq: number
}

interface RawLink {
  project_id: string
  from_id: string
  to_id: string
  kind: 'produces' | 'uses' | 'references' | 'checks' | 'places'
  field: string | null
  span_start: number | null
  span_end: number | null
  hard: number
}

interface RawPlan {
  project_id: string
  plan_rev: number
  digest: string
  body: string
  status: T.PlanStatus
  created_seq: number
  confirmed_seq: number | null
}

interface RawCheck {
  project_id: string
  id: string
  candidate_id: string | null
  target_kind: string
  target_id: string
  rule_id: string
  rule_version: string
  status: T.CheckStatus
  metrics: string
  evidence: string
  created_seq: number
  created_at: string
}

interface RawConversation {
  project_id: string
  id: string
  title: string
  predecessor_id: string | null
  readonly: number
  created_seq: number
  created_at: string
  closed_at: string | null
}

interface RawMessage {
  project_id: string
  conversation_id: string
  id: string
  role: 'user' | 'assistant'
  text: string
  client_id: string | null
  created_seq: number
  created_at: string
}

interface RawDraft {
  project_id: string
  id: string
  kind: string
  scope: string
  payload: string
  created_seq: number
  updated_at: string
}

interface RawExperience {
  project_id: string
  id: string
  scene: string
  candidate_id: string
  check_id: string
  recipe_digest: string | null
  approved: number
  evidence: string
  created_seq: number
  created_at: string
  approved_at: string | null
}

interface RawUsage {
  project_id: string
  effect_key: string
  run_id: string
  units: number
  cost_minor: number | null
  currency: string | null
  outcome: string
  recorded_at: string
}

interface InverseClipEdit {
  kind: 'clip'
  clip: RawClip
}

interface InverseFactSet {
  kind: 'fact'
  field: string
  existed: boolean
  value: JsonValue | null
}

interface InverseAccept {
  kind: 'accept'
  candidateId: string
  previousStatus: T.CandidateStatus
  clips: Array<{
    id: string
    accepted_resource_id: string | null
    accepted_version_id: string | null
    accepted_digest: string | null
    accepted_rev: number | null
  }>
  supersededCandidateIds: string[]
}

type InverseRecord = InverseClipEdit | InverseFactSet | InverseAccept

interface RefCandidate {
  resourceId?: unknown
  versionId?: unknown
  digest?: unknown
}

function parseJson<T>(text: string): T {
  return JSON.parse(text) as T
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value)
}

function collectRefs(value: unknown, out: Ref[], seen: Set<object>, depth = 0): void {
  if (depth > 64) return
  if (Array.isArray(value)) {
    for (const item of value) collectRefs(item, out, seen, depth + 1)
    return
  }
  if (!isRecord(value)) return
  if (seen.has(value)) return
  const candidate: RefCandidate = value
  if (
    typeof candidate.resourceId === 'string' &&
    typeof candidate.versionId === 'string' &&
    typeof candidate.digest === 'string' &&
    DIGEST_PATTERN.test(candidate.digest) &&
    ID_PATTERN.test(candidate.resourceId) &&
    ID_PATTERN.test(candidate.versionId)
  ) {
    out.push({
      resourceId: candidate.resourceId,
      versionId: candidate.versionId,
      digest: candidate.digest,
    })
    return
  }
  seen.add(value)
  for (const child of Object.values(value)) {
    collectRefs(child, out, seen, depth + 1)
  }
}

function refsEqual(left: Ref | null, right: Ref | null): boolean {
  if (left === null || right === null) return left === right
  return (
    left.resourceId === right.resourceId &&
    left.versionId === right.versionId &&
    left.digest === right.digest
  )
}

function uniqueStrings(values: string[]): string[] {
  return [...new Set(values)]
}

function verdictToError(
  errors: ReadonlyArray<{ code: string; path: string; detail: string }>,
  fallbackObject: string,
): HostDbError {
  const first = errors[0]
  const rawCode = first?.code ?? 'INVALID_SCHEMA'
  const code = normalizeErrorCode(rawCode)
  return new HostDbError(code, `${first?.path ?? '$'}: ${first?.detail ?? 'invalid'}`, {
    object: `${fallbackObject}${first?.path ?? ''}`,
  })
}

function normalizeErrorCode(code: string): HostDbErrorCode {
  switch (code) {
    case 'BAD_REQUEST':
    case 'DENIED':
    case 'NOT_FOUND':
    case 'IDEMPOTENCY_CONFLICT':
    case 'STALE_REV':
    case 'LOCKED':
    case 'INVALID_SCHEMA':
    case 'INVALID_PLAN':
    case 'EVENT_CONTRACT_MISMATCH':
    case 'UNKNOWN_CAPABILITY':
    case 'PROVIDER_UNAVAILABLE':
      return code
    default:
      return 'INVALID_SCHEMA'
  }
}

function assertId(value: unknown, object: string): string {
  if (typeof value !== 'string' || !ID_PATTERN.test(value)) {
    throw new HostDbError('INVALID_SCHEMA', `invalid id for ${object}`, { object })
  }
  return value
}

function assertNonEmpty(value: unknown, object: string): string {
  if (typeof value !== 'string' || value.length === 0) {
    throw new HostDbError('INVALID_SCHEMA', `expected non-empty string for ${object}`, { object })
  }
  return value
}

function usageToColumns(usage: T.UsageInput | undefined): {
  units: number
  costMinor: number | null
  currency: string | null
} {
  if (!usage) return { units: 0, costMinor: null, currency: null }
  if (
    typeof usage.units !== 'number' ||
    !Number.isInteger(usage.units) ||
    usage.units < 0 ||
    !Number.isSafeInteger(usage.units)
  ) {
    throw new HostDbError('INVALID_SCHEMA', 'invalid usage units', { object: 'usage' })
  }
  const costMinor = usage.costMinor ?? null
  if (
    costMinor !== null &&
    (typeof costMinor !== 'number' || !Number.isInteger(costMinor) || costMinor < 0)
  ) {
    throw new HostDbError('INVALID_SCHEMA', 'invalid usage cost', { object: 'usage' })
  }
  const currency = usage.currency ?? null
  if (currency !== null && (typeof currency !== 'string' || currency.length === 0)) {
    throw new HostDbError('INVALID_SCHEMA', 'invalid usage currency', { object: 'usage' })
  }
  return { units: usage.units, costMinor, currency }
}

export function computeEffectKey(input: {
  projectId: string
  taskId: string
  canonicalInputs: unknown
  toolVersion: string
  attemptIntent: string
}): string {
  return sha256Hex(
    canonicalJson({
      projectId: input.projectId,
      taskId: input.taskId,
      inputs: input.canonicalInputs,
      toolVersion: input.toolVersion,
      attemptIntent: input.attemptIntent,
    }),
  )
}

export class HostDb {
  readonly dbPath: string
  readonly mediaRoot: string
  readonly mediaStore: MediaStore
  private readonly db: DatabaseSync
  private readonly nowFn: () => number
  private closed = false

  constructor(options: OpenHostDbOptions) {
    this.dbPath = options.dbPath
    this.mediaRoot = options.mediaRoot
    this.mediaStore = new MediaStore(options.mediaRoot)
    this.nowFn = options.now ?? Date.now
    this.db = new DatabaseSync(options.dbPath)
    this.db.exec(`PRAGMA busy_timeout = ${options.busyTimeoutMs ?? 5000}`)
    this.db.exec('PRAGMA foreign_keys = ON')
    this.db.exec('PRAGMA synchronous = FULL')
    try {
      this.db.exec('PRAGMA journal_mode = WAL')
    } catch {
      // in-memory databases keep their journal mode
    }
    if (options.migrate !== false) migrate(this.db)
    if (options.maxPageCount !== undefined) {
      if (!Number.isInteger(options.maxPageCount) || options.maxPageCount < 1) {
        throw new HostDbError('INVALID_SCHEMA', 'maxPageCount must be a positive integer', {
          object: 'maxPageCount',
        })
      }
      this.db.exec(`PRAGMA max_page_count = ${options.maxPageCount}`)
    }
  }

  close(): void {
    if (this.closed) return
    this.closed = true
    this.db.close()
  }

  now(): number {
    return this.nowFn()
  }

  private nowIso(at = this.now()): string {
    return new Date(at).toISOString()
  }

  private tx<T>(fn: () => T): T {
    this.db.exec('BEGIN IMMEDIATE')
    try {
      const result = fn()
      this.db.exec('COMMIT')
      return result
    } catch (error) {
      try {
        this.db.exec('ROLLBACK')
      } catch {
        // SQLite may already have rolled the transaction back on fatal errors
      }
      throw error
    }
  }

  private mapStorageError(error: unknown): unknown {
    if (error instanceof HostDbError) return error
    if (error instanceof Error) {
      const detail = error as Error & { errcode?: number; code?: string }
      const message = error.message ?? String(error)
      if (detail.errcode === 13 || /database or disk is full|SQLITE_FULL/iu.test(message)) {
        return storageFull('database', message)
      }
      if (
        detail.errcode === 5 ||
        detail.errcode === 6 ||
        /database is locked|SQLITE_BUSY|SQLITE_LOCKED/iu.test(message)
      ) {
        return new HostDbError('INVALID_STATE', message, { object: 'database', recovery: 'retry' })
      }
    }
    return error
  }

  private mapStorageErrorOrThrow(error: unknown): never {
    throw this.mapStorageError(error)
  }

  private nextCounter(name: string): number {
    const row = this.db.prepare('SELECT value FROM counters WHERE name = ?').get(name) as
      | { value: number }
      | undefined
    if (!row) {
      this.db.prepare('INSERT INTO counters (name, value) VALUES (?, 1)').run(name)
      return 1
    }
    const next = row.value + 1
    this.db.prepare('UPDATE counters SET value = ? WHERE name = ?').run(next, name)
    return next
  }

  // ---------------------------------------------------------------- projects

  createProject(input: T.CreateProjectInput): { id: string; rev: number } {
    const sourceRefs = input.sourceRefs ?? []
    const verdict = validateIpcRequest({
      schemaVersion: '1',
      op: 'CreateProject',
      name: input.name,
      mode: input.mode,
      spec: input.spec,
      brief: input.brief,
      sourceRefs,
    })
    if (!verdict.ok) throw verdictToError(verdict.errors, '$.project')
    const id =
      input.id ??
      `prj-${randomUUID().replaceAll('-', '').slice(0, 12)}`
    assertId(id, 'project')
    try {
      return this.tx(() => {
        const existing = this.db.prepare('SELECT id FROM projects WHERE id = ?').get(id)
        if (existing) {
          throw new HostDbError('BAD_REQUEST', `project ${id} already exists`, {
            object: `project:${id}`,
          })
        }
        const timestamp = this.nowIso()
        this.db
          .prepare(
            `INSERT INTO projects (id, rev, head, name, mode, spec, brief, source_refs, created_at, updated_at)
             VALUES (?, 0, 0, ?, ?, ?, ?, ?, ?, ?)`,
          )
          .run(
            id,
            input.name,
            input.mode,
            canonicalJson(input.spec),
            input.brief,
            canonicalJson(sourceRefs),
            timestamp,
            timestamp,
          )
        this.recordHistoryRefs(id, 0, 'project', this.scanValueRefs(sourceRefs))
        return { id, rev: 0 }
      })
    } catch (error) {
      this.mapStorageErrorOrThrow(error)
    }
  }

  private projectRow(projectId: string): RawProject | undefined {
    return this.db.prepare('SELECT * FROM projects WHERE id = ?').get(projectId) as
      | RawProject
      | undefined
  }

  private requireProject(projectId: string): RawProject {
    assertProjectId(projectId)
    const row = this.projectRow(projectId)
    if (!row) {
      throw new HostDbError('NOT_FOUND', `project ${projectId} not found`, {
        object: `project:${projectId}`,
      })
    }
    return row
  }

  private mapProjectRecord(row: RawProject): T.ProjectRecord {
    return {
      id: row.id,
      rev: row.rev,
      head: row.head,
      name: row.name,
      mode: row.mode,
      spec: parseJson<T.ProjectRecord['spec']>(row.spec),
      brief: row.brief,
      sourceRefs: parseJson<Ref[]>(row.source_refs),
      planRev: row.plan_rev,
      planDigest: row.plan_digest,
      createdAt: row.created_at,
      updatedAt: row.updated_at,
    }
  }

  getProjectRecord(projectId: string): T.ProjectRecord {
    return this.mapProjectRecord(this.requireProject(projectId))
  }

  getProject(projectId: string): ProjectProjection {
    const record = this.getProjectRecord(projectId)
    const projection: ProjectProjection = {
      id: record.id,
      rev: record.rev,
      name: record.name,
      mode: record.mode,
      spec: record.spec,
      brief: record.brief,
      sourceRefs: record.sourceRefs,
      ...(record.planDigest ? { planDigest: record.planDigest } : {}),
    }
    const verdict = validateProjectProjection(projection)
    if (!verdict.ok) throw verdictToError(verdict.errors, '$.project')
    return projection
  }

  listEvents(projectId: string, afterSeq = 0): ProjectEvent[] {
    this.requireProject(projectId)
    const rows = this.db
      .prepare(
        'SELECT event_json FROM events WHERE project_id = ? AND seq > ? ORDER BY seq ASC',
      )
      .all(projectId, afterSeq) as Array<{ event_json: string }>
    return rows.map((row) => parseJson<ProjectEvent>(row.event_json))
  }

  // --------------------------------------------------------------- idempotency

  private commandRow(projectId: string, commandId: string): RawCommandRow | undefined {
    return this.db
      .prepare(
        `SELECT project_id, id, input_hash, type, result, command_json, inverse_json
         FROM commands WHERE project_id = ? AND id = ?`,
      )
      .get(projectId, commandId) as RawCommandRow | undefined
  }

  // --------------------------------------------------------------- commands

  submitCommand(
    projectId: string,
    commandInput: unknown,
    options: T.SubmitCommandOptions = {},
  ): CommandResult {
    assertProjectId(projectId)
    if (!isRecord(commandInput)) {
      throw new HostDbError('INVALID_SCHEMA', 'command must be an object', { object: 'command' })
    }
    const structural = validateCommand(commandInput)
    if (!structural.ok) throw verdictToError(structural.errors, '$.command')
    const command = commandInput as Command
    if (command.projectId !== projectId) {
      throw new HostDbError('DENIED', 'command project mismatch', {
        object: 'command.projectId',
      })
    }
    const inputHash = computeInputHash(command)
    try {
      return this.tx(() => {
        const existing = this.commandRow(projectId, command.id)
        if (existing) {
          if (existing.input_hash === inputHash) {
            return parseJson<CommandResult>(existing.result)
          }
          throw new HostDbError(
            'IDEMPOTENCY_CONFLICT',
            `command ${command.id} already exists with a different digest`,
            { object: `command:${command.id}` },
          )
        }
        const projectRow = this.requireProject(projectId)
        const project = this.mapProjectRecord(projectRow)
        const context: CommandContext = {
          projectId,
          currentRev: project.rev,
          authorizedScope: options.authorizedScope ?? command.scope,
          lockedScopes: this.lockedScopes(projectId),
          ...(project.planDigest !== null ? { currentPlanDigest: project.planDigest } : {}),
        }
        const submission = validateCommandSubmission(command, context)
        if (!submission.ok) throw verdictToError(submission.errors, '$.command')

        const seq = project.rev + 1
        const timestamp = this.nowIso()
        const event = this.buildEvent(command, seq, inputHash)
        const eventCheck = validateEventForCommand(command, event)
        if (!eventCheck.ok) throw verdictToError(eventCheck.errors, '$.event')
        const eventSchema = validateEvent(event)
        if (!eventSchema.ok) throw verdictToError(eventSchema.errors, '$.event')

        const cas = this.db
          .prepare(
            `UPDATE projects SET rev = ?, head = ?, updated_at = ? WHERE id = ? AND rev = ?`,
          )
          .run(seq, seq, timestamp, projectId, project.rev)
        if (cas.changes !== 1) {
          throw new HostDbError('STALE_REV', 'project revision changed concurrently', {
            object: 'project',
          })
        }

        const applied = this.applyCommand(project, command, seq, timestamp, options)
        const result: CommandResult = {
          rev: seq,
          eventIds: [`evt-${seq}`],
          affected: uniqueStrings(applied.affected),
          kept: uniqueStrings(applied.kept),
          conflicts: uniqueStrings(applied.conflicts),
          runIds: uniqueStrings(applied.runIds),
        }
        const resultVerdict = validateCommandResult(result)
        if (!resultVerdict.ok) throw verdictToError(resultVerdict.errors, '$.result')

        this.db
          .prepare(
            `INSERT INTO commands (project_id, id, input_hash, type, result, command_json, inverse_json, created_at)
             VALUES (?, ?, ?, ?, ?, ?, ?, ?)`,
          )
          .run(
            projectId,
            command.id,
            inputHash,
            command.type,
            JSON.stringify(result),
            canonicalJson(command),
            applied.inverse === null ? null : JSON.stringify(applied.inverse),
            timestamp,
          )
        const planDigest =
          'planDigest' in command && typeof command.planDigest === 'string'
            ? command.planDigest
            : null
        this.db
          .prepare(
            `INSERT INTO events (project_id, seq, command_id, type, input_hash, plan_digest, body, event_json, created_at)
             VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)`,
          )
          .run(
            projectId,
            seq,
            command.id,
            event.type,
            inputHash,
            planDigest,
            canonicalJson(command.payload),
            canonicalJson(event),
            timestamp,
          )
        if (options.faults?.failAfterEventInsert) {
          throw storageFull('events', 'injected failure after event insert')
        }
        this.recordHistoryRefs(
          projectId,
          seq,
          `event:${command.id}`,
          this.scanValueRefs(command.payload).concat(this.projectCurrentRefs(projectId)),
        )
        if (options.faults?.failBeforeCommit) {
          throw storageFull('database', 'injected failure before commit')
        }
        return result
      })
    } catch (error) {
      this.mapStorageErrorOrThrow(error)
    }
  }

  private buildEvent(command: Command, seq: number, inputHash: string): ProjectEvent {
    const base = {
      schemaVersion: '1',
      projectId: command.projectId,
      seq,
      commandId: command.id,
      type: COMMAND_EVENTS[command.type],
      inputHash,
      ...('planDigest' in command && typeof command.planDigest === 'string'
        ? { planDigest: command.planDigest }
        : {}),
      body: command.payload,
    }
    return base as unknown as ProjectEvent
  }

  private lockedScopes(projectId: string): string[] {
    const rows = this.db
      .prepare('SELECT id FROM clips WHERE project_id = ? AND locked = 1')
      .all(projectId) as Array<{ id: string }>
    return rows.map((row) => `clip:${row.id}`)
  }

  private applyCommand(
    project: T.ProjectRecord,
    command: Command,
    seq: number,
    timestamp: string,
    options: T.SubmitCommandOptions,
  ): Applied {
    switch (command.type) {
      case 'Plan':
        return this.applyPlan(project, command.payload.plan, seq, timestamp, false)
      case 'RevisePlan':
        return this.applyPlan(project, command.payload.plan, seq, timestamp, true)
      case 'Confirm':
        return this.applyConfirm(project, command.payload.planRev, seq, timestamp, options)
      case 'Cancel':
        return this.applyCancel(project, command.payload.taskIds, seq, timestamp)
      case 'Retry':
        return this.applyRetry(
          project,
          command.payload.taskId,
          command.payload.attemptIntent,
          seq,
          timestamp,
          options,
        )
      case 'Accept':
        return this.applyAccept(
          project,
          command.payload.candidateId,
          command.payload.taskId,
          seq,
        )
      case 'Reject':
        return this.applyReject(
          project,
          command.payload.candidateId,
          command.payload.taskId,
          command.payload.reason ?? null,
        )
      case 'EditClip':
        return this.applyEditClip(project, command.payload.clipId, command.payload.patch, seq)
      case 'SetFact':
        return this.applySetFact(project, command.payload.field, command.payload.value, seq)
      case 'Undo':
        return this.applyUndo(project, command.payload.targetCommandId, seq)
      case 'Redo':
        return this.applyRedo(project, command.payload.targetCommandId, seq)
      case 'Export':
        return this.applyExport(project, command.payload, seq, timestamp, options)
      default:
        throw new HostDbError('INVALID_SCHEMA', 'unsupported command type', { object: 'command' })
    }
  }

  private applyPlan(
    project: T.ProjectRecord,
    plan: Plan,
    seq: number,
    timestamp: string,
    revise: boolean,
  ): Applied {
    const planVerdict = validatePlan(plan)
    if (!planVerdict.ok) throw verdictToError(planVerdict.errors, '$.plan')
    const digest = computePlanDigest(plan)
    if (!revise) {
      if (project.planDigest !== null) {
        throw new HostDbError('INVALID_PLAN', 'project already has a plan; use RevisePlan', {
          object: 'plan',
        })
      }
    } else if (project.planRev === null || plan.planRev <= project.planRev) {
      throw new HostDbError('INVALID_PLAN', 'revised planRev must increase', {
        object: 'plan.planRev',
      })
    }
    const acceptedRefs = plan.clips
      .map((clip) => clip.accepted)
      .filter((ref): ref is Ref => ref !== undefined)
    for (const ref of acceptedRefs) {
      if (!this.versionRow(project.id, ref.resourceId, ref.versionId)) {
        throw new HostDbError('INVALID_PLAN', 'accepted ref is not in the project library', {
          object: 'plan.clips.accepted',
        })
      }
    }
    this.db
      .prepare(
        `UPDATE plans SET status = 'superseded'
         WHERE project_id = ? AND status IN ('draft', 'validated', 'confirmed')`,
      )
      .run(project.id)
    this.db
      .prepare(
        `INSERT INTO plans (project_id, plan_rev, digest, body, status, created_seq)
         VALUES (?, ?, ?, ?, 'draft', ?)`,
      )
      .run(project.id, plan.planRev, digest, canonicalJson(plan), seq)
    this.db
      .prepare('UPDATE projects SET plan_rev = ?, plan_digest = ? WHERE id = ?')
      .run(plan.planRev, digest, project.id)

    this.db.prepare('DELETE FROM links WHERE project_id = ?').run(project.id)
    const insertLink = this.db.prepare(
      `INSERT INTO links (project_id, from_id, to_id, kind, field, span_start, span_end, hard)
       VALUES (?, ?, ?, ?, ?, ?, ?, ?)`,
    )
    for (const link of plan.links) {
      insertLink.run(
        project.id,
        link.from,
        link.to,
        link.kind,
        link.field ?? null,
        link.span?.start ?? null,
        link.span?.end ?? null,
        link.hard ? 1 : 0,
      )
    }

    const existingClips = new Map(this.listClips(project.id).map((clip) => [clip.id, clip]))
    const existingRawClips = new Map<string, RawClip>()
    for (const row of this.db
      .prepare('SELECT * FROM clips WHERE project_id = ?')
      .all(project.id) as unknown as RawClip[]) {
      existingRawClips.set(row.id, row)
    }
    const planClipIds = new Set<string>()
    for (const clip of plan.clips) {
      planClipIds.add(clip.id)
      this.db
        .prepare(
          `INSERT OR IGNORE INTO tracks (project_id, id, role, created_seq, created_at)
           VALUES (?, ?, ?, ?, ?)`,
        )
        .run(project.id, clip.trackId, clip.role, seq, timestamp)
      const existing = existingClips.get(clip.id)
      const existingRaw = existingRawClips.get(clip.id)
      const nextAccepted: Ref | null = clip.accepted ?? existing?.accepted ?? null
      const acceptedChanged = !refsEqual(nextAccepted, existing?.accepted ?? null)
      let acceptedRev: number | null = existing?.acceptedRev ?? null
      if (nextAccepted === null) acceptedRev = null
      else if (acceptedChanged || acceptedRev === null) acceptedRev = seq
      if (existingRaw) {
        this.db
          .prepare(
            `UPDATE clips SET track_id = ?, role = ?, span_start = ?, span_end = ?, source_in = ?,
               intent = ?, constraints = ?, transforms = ?, locked = ?, references_json = ?,
               accepted_resource_id = ?, accepted_version_id = ?, accepted_digest = ?,
               updated_rev = ?, accepted_rev = ?
             WHERE project_id = ? AND id = ?`,
          )
          .run(
            clip.trackId,
            clip.role,
            clip.span.start,
            clip.span.end,
            clip.sourceIn,
            clip.intent,
            canonicalJson(clip.constraints),
            canonicalJson(clip.transforms),
            clip.locked ? 1 : 0,
            canonicalJson(clip.references),
            nextAccepted?.resourceId ?? null,
            nextAccepted?.versionId ?? null,
            nextAccepted?.digest ?? null,
            seq,
            acceptedRev,
            project.id,
            clip.id,
          )
      } else {
        this.db
          .prepare(
            `INSERT INTO clips (project_id, id, track_id, role, span_start, span_end, source_in, intent,
               constraints, transforms, locked, references_json, accepted_resource_id,
               accepted_version_id, accepted_digest, updated_rev, accepted_rev)
             VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)`,
          )
          .run(
            project.id,
            clip.id,
            clip.trackId,
            clip.role,
            clip.span.start,
            clip.span.end,
            clip.sourceIn,
            clip.intent,
            canonicalJson(clip.constraints),
            canonicalJson(clip.transforms),
            clip.locked ? 1 : 0,
            canonicalJson(clip.references),
            nextAccepted?.resourceId ?? null,
            nextAccepted?.versionId ?? null,
            nextAccepted?.digest ?? null,
            seq,
            acceptedRev,
          )
      }
    }
    const removedClipIds: string[] = []
    for (const existing of existingClips.values()) {
      if (planClipIds.has(existing.id)) continue
      this.recordHistoryRefs(project.id, seq, `delete:${existing.id}`, this.clipRefs(existing))
      this.db.prepare('DELETE FROM clips WHERE project_id = ? AND id = ?').run(project.id, existing.id)
      removedClipIds.push(existing.id)
    }

    const upsertTask = this.db.prepare(
      `INSERT INTO tasks (project_id, id, plan_rev, dag_index, definition_id, version, depends_on,
         targets, capability_id, inputs, checks, effect, status, attempt_intent, updated_seq)
       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'planned', NULL, ?)
       ON CONFLICT(project_id, id) DO UPDATE SET
         plan_rev = excluded.plan_rev,
         dag_index = excluded.dag_index,
         definition_id = excluded.definition_id,
         version = excluded.version,
         depends_on = excluded.depends_on,
         targets = excluded.targets,
         capability_id = excluded.capability_id,
         inputs = excluded.inputs,
         checks = excluded.checks,
         effect = excluded.effect,
         status = 'planned',
         attempt_intent = NULL,
         updated_seq = excluded.updated_seq`,
    )
    for (const [index, task] of plan.tasks.entries()) {
      upsertTask.run(
        project.id,
        task.id,
        plan.planRev,
        index,
        task.definitionId,
        task.version,
        canonicalJson(task.dependsOn),
        canonicalJson(task.targets),
        task.capabilityId,
        canonicalJson(task.inputs),
        canonicalJson(task.checks),
        task.effect,
        seq,
      )
    }
    const newTaskIds = new Set(plan.tasks.map((task) => task.id))
    const kept: string[] = []
    if (revise) {
      for (const oldTask of this.listTasks(project.id)) {
        if (oldTask.planRev === plan.planRev || newTaskIds.has(oldTask.id)) continue
        if (oldTask.status !== 'succeeded' && oldTask.status !== 'cancelled') {
          this.db
            .prepare(`UPDATE tasks SET status = 'cancelled', updated_seq = ? WHERE project_id = ? AND id = ?`)
            .run(seq, project.id, oldTask.id)
          this.cancelTaskWork(project.id, oldTask.id, timestamp)
        }
        kept.push(oldTask.id)
      }
    }
    return {
      affected: [
        ...plan.tasks.map((task) => task.id),
        ...plan.clips.map((clip) => clip.id),
        ...removedClipIds,
      ],
      kept,
      conflicts: [],
      runIds: [],
      inverse: null,
    }
  }

  private applyConfirm(
    project: T.ProjectRecord,
    payloadPlanRev: number,
    seq: number,
    timestamp: string,
    options: T.SubmitCommandOptions,
  ): Applied {
    if (project.planRev === null || project.planDigest === null) {
      throw new HostDbError('INVALID_PLAN', 'project has no plan to confirm', { object: 'plan' })
    }
    if (payloadPlanRev !== project.planRev) {
      throw new HostDbError('INVALID_PLAN', 'planRev does not match the current plan', {
        object: 'payload.planRev',
      })
    }
    const planRow = this.planRow(project.id, payloadPlanRev)
    if (!planRow || planRow.digest !== project.planDigest) {
      throw new HostDbError('INVALID_PLAN', 'current plan digest mismatch', { object: 'plan' })
    }
    if (planRow.status === 'confirmed') {
      throw new HostDbError('INVALID_PLAN', 'plan is already confirmed', { object: 'plan' })
    }
    if (planRow.status === 'superseded' || planRow.status === 'cancelled') {
      throw new HostDbError('INVALID_PLAN', 'plan is not confirmable', { object: 'plan' })
    }
    this.db
      .prepare(
        `UPDATE plans SET status = 'confirmed', confirmed_seq = ? WHERE project_id = ? AND plan_rev = ?`,
      )
      .run(seq, project.id, payloadPlanRev)

    const tasks = this.listTasks(project.id)
      .filter((task) => task.planRev === payloadPlanRev)
      .sort((left, right) => left.dagIndex - right.dagIndex)
    const statusById = new Map(tasks.map((task) => [task.id, task.status]))
    const attemptIntent = `plan-${payloadPlanRev}`
    const ready: T.TaskRow[] = []
    const blocked: string[] = []
    for (const task of tasks) {
      if (task.status !== 'planned') continue
      const depsDone = task.dependsOn.every((dep) => statusById.get(dep) === 'succeeded')
      if (depsDone) ready.push(task)
      else blocked.push(task.id)
    }
    const runIds: string[] = []
    for (const task of ready) {
      const created = this.createRunAndOutbox(project.id, task, {
        attemptIntent,
        seq,
        timestamp,
        planDigest: project.planDigest,
        baseRev: seq,
        options,
      })
      runIds.push(created.runId)
      const status = created.created ? 'ready' : this.taskStatusForRun(created.status)
      this.db
        .prepare(`UPDATE tasks SET status = ?, attempt_intent = ?, updated_seq = ? WHERE project_id = ? AND id = ?`)
        .run(status, attemptIntent, seq, project.id, task.id)
    }
    return {
      affected: ready.map((task) => task.id),
      kept: blocked,
      conflicts: [],
      runIds,
      inverse: null,
    }
  }

  private taskStatusForRun(status: T.RunStatus): T.TaskStatus {
    switch (status) {
      case 'succeeded':
        return 'succeeded'
      case 'failed':
        return 'failed'
      case 'cancelled':
        return 'cancelled'
      default:
        return 'ready'
    }
  }

  private applyCancel(
    project: T.ProjectRecord,
    taskIds: string[],
    seq: number,
    timestamp: string,
  ): Applied {
    const affected: string[] = []
    const kept: string[] = []
    const conflicts: string[] = []
    for (const taskId of taskIds) {
      const task = this.getTask(project.id, taskId)
      if (!task) {
        throw new HostDbError('NOT_FOUND', `task ${taskId} not found`, {
          object: `task:${taskId}`,
        })
      }
      if (task.status === 'succeeded') {
        kept.push(taskId)
        conflicts.push(`${taskId}:completed`)
        continue
      }
      this.db
        .prepare(`UPDATE tasks SET status = 'cancelled', updated_seq = ? WHERE project_id = ? AND id = ?`)
        .run(seq, project.id, taskId)
      this.cancelTaskWork(project.id, taskId, timestamp)
      affected.push(taskId)
    }
    return { affected, kept, conflicts, runIds: [], inverse: null }
  }

  private cancelTaskWork(projectId: string, taskId: string, timestamp: string): void {
    this.db
      .prepare(
        `UPDATE outbox SET status = 'cancelled', lease_owner = NULL, lease_expires_at = NULL, updated_at = ?
         WHERE project_id = ? AND task_id = ? AND status IN ('pending', 'leased')`,
      )
      .run(timestamp, projectId, taskId)
    this.db
      .prepare(
        `UPDATE runs SET status = 'cancelled', lease_owner = NULL, lease_expires_at = NULL, finished_at = ?
         WHERE project_id = ? AND task_id = ? AND status IN ('queued', 'running')`,
      )
      .run(timestamp, projectId, taskId)
  }

  private applyRetry(
    project: T.ProjectRecord,
    taskId: string,
    attemptIntent: string,
    seq: number,
    timestamp: string,
    options: T.SubmitCommandOptions,
  ): Applied {
    assertId(attemptIntent, 'attemptIntent')
    const task = this.getTask(project.id, taskId)
    if (!task) {
      throw new HostDbError('NOT_FOUND', `task ${taskId} not found`, { object: `task:${taskId}` })
    }
    if (task.planRev !== project.planRev) {
      throw new HostDbError('INVALID_PLAN', 'task does not belong to the current plan', {
        object: `task:${taskId}`,
      })
    }
    if (project.planDigest === null) {
      throw new HostDbError('INVALID_PLAN', 'project has no plan', { object: 'plan' })
    }
    if (task.status === 'succeeded') {
      throw new HostDbError('INVALID_PLAN', 'task already succeeded', {
        object: `task:${taskId}`,
      })
    }
    if (task.status !== 'failed' && task.status !== 'cancelled' && task.status !== 'stale') {
      throw new HostDbError('INVALID_PLAN', 'task is not retryable in its current state', {
        object: `task:${taskId}`,
      })
    }
    const toolVersion = `${task.capabilityId}@${task.version}`
    const effectKey = computeEffectKey({
      projectId: project.id,
      taskId,
      canonicalInputs: task.inputs,
      toolVersion,
      attemptIntent,
    })
    const existing = this.runByEffectKey(project.id, effectKey)
    if (existing) {
      return { affected: [], kept: [taskId], conflicts: [], runIds: [existing.id], inverse: null }
    }
    this.db
      .prepare(
        `UPDATE tasks SET status = 'ready', attempt_intent = ?, updated_seq = ? WHERE project_id = ? AND id = ?`,
      )
      .run(attemptIntent, seq, project.id, taskId)
    const created = this.createRunAndOutbox(project.id, task, {
      attemptIntent,
      seq,
      timestamp,
      planDigest: project.planDigest,
      baseRev: seq,
      options,
      forceIntent: attemptIntent,
    })
    return {
      affected: [taskId],
      kept: [],
      conflicts: [],
      runIds: [created.runId],
      inverse: null,
    }
  }

  private applyAccept(
    project: T.ProjectRecord,
    candidateId: string,
    taskId: string,
    seq: number,
  ): Applied {
    if (project.planDigest === null) {
      throw new HostDbError('INVALID_PLAN', 'project has no plan', { object: 'plan' })
    }
    const candidate = this.candidateRow(project.id, candidateId)
    if (!candidate) {
      throw new HostDbError('NOT_FOUND', `candidate ${candidateId} not found`, {
        object: `candidate:${candidateId}`,
      })
    }
    if (candidate.task_id !== taskId) {
      throw new HostDbError('BAD_REQUEST', 'candidate does not belong to task', {
        object: `candidate:${candidateId}`,
      })
    }
    if (candidate.status === 'rejected') {
      throw new HostDbError('BAD_REQUEST', 'candidate was rejected', {
        object: `candidate:${candidateId}`,
      })
    }
    if (candidate.status === 'stale') {
      throw new HostDbError('STALE_REV', 'candidate output is stale', {
        object: `candidate:${candidateId}`,
      })
    }
    if (candidate.plan_digest !== project.planDigest) {
      throw new HostDbError('STALE_REV', 'candidate was produced for a different plan', {
        object: `candidate:${candidateId}`,
      })
    }
    const task = this.getTask(project.id, taskId)
    if (!task) {
      throw new HostDbError('NOT_FOUND', `task ${taskId} not found`, { object: `task:${taskId}` })
    }
    if (task.status === 'cancelled') {
      throw new HostDbError('STALE_REV', 'task was cancelled', { object: `task:${taskId}` })
    }
    const targetIds = parseJson<string[]>(candidate.target_ids)
    const clipRows: RawClip[] = []
    for (const clipId of targetIds) {
      const clip = this.clipRow(project.id, clipId)
      if (!clip) {
        throw new HostDbError('STALE_REV', `target clip ${clipId} no longer exists`, {
          object: `clip:${clipId}`,
        })
      }
      if (clip.updated_rev > candidate.base_rev) {
        throw new HostDbError('STALE_REV', `target clip ${clipId} changed since candidate base`, {
          object: `clip:${clipId}`,
        })
      }
      if (clip.locked === 1) {
        throw new HostDbError('LOCKED', `target clip ${clipId} is locked`, {
          object: `clip:${clipId}`,
        })
      }
      clipRows.push(clip)
    }
    const acceptedRows = this.db
      .prepare(
        `SELECT * FROM candidates WHERE project_id = ? AND status = 'accepted' AND id <> ?`,
      )
      .all(project.id, candidateId) as unknown as RawCandidate[]
    const targetSet = new Set(targetIds)
    const supersededRows = acceptedRows.filter((row) => {
      if (targetIds.length === 0) return row.task_id === taskId
      const rowTargets = parseJson<string[]>(row.target_ids)
      return row.task_id === taskId || rowTargets.some((targetId) => targetSet.has(targetId))
    })
    const supersededCandidateIds = supersededRows.map((row) => row.id)
    for (const supersededId of supersededCandidateIds) {
      this.db
        .prepare(`UPDATE candidates SET status = 'superseded' WHERE project_id = ? AND id = ?`)
        .run(project.id, supersededId)
    }
    this.db
      .prepare(`UPDATE candidates SET status = 'accepted', accepted_seq = ? WHERE project_id = ? AND id = ?`)
      .run(seq, project.id, candidateId)
    for (const clip of clipRows) {
      this.db
        .prepare(
          `UPDATE clips SET accepted_resource_id = ?, accepted_version_id = ?, accepted_digest = ?, accepted_rev = ?
           WHERE project_id = ? AND id = ?`,
        )
        .run(
          candidate.resource_id,
          candidate.version_id,
          candidate.digest,
          seq,
          project.id,
          clip.id,
        )
    }
    const inverse: InverseAccept = {
      kind: 'accept',
      candidateId,
      previousStatus: candidate.status,
      clips: clipRows.map((clip) => ({
        id: clip.id,
        accepted_resource_id: clip.accepted_resource_id,
        accepted_version_id: clip.accepted_version_id,
        accepted_digest: clip.accepted_digest,
        accepted_rev: clip.accepted_rev,
      })),
      supersededCandidateIds,
    }
    return {
      affected: [...targetIds, candidateId],
      kept: [],
      conflicts: [],
      runIds: [],
      inverse: inverse as unknown as JsonValue,
    }
  }

  private applyReject(
    project: T.ProjectRecord,
    candidateId: string,
    taskId: string,
    reason: string | null,
  ): Applied {
    const candidate = this.candidateRow(project.id, candidateId)
    if (!candidate) {
      throw new HostDbError('NOT_FOUND', `candidate ${candidateId} not found`, {
        object: `candidate:${candidateId}`,
      })
    }
    if (candidate.task_id !== taskId) {
      throw new HostDbError('BAD_REQUEST', 'candidate does not belong to task', {
        object: `candidate:${candidateId}`,
      })
    }
    if (candidate.status === 'accepted') {
      throw new HostDbError('LOCKED', 'accepted candidate is in use; roll back first', {
        object: `candidate:${candidateId}`,
      })
    }
    this.db
      .prepare(
        `UPDATE candidates SET status = 'rejected', reject_reason = ? WHERE project_id = ? AND id = ?`,
      )
      .run(reason, project.id, candidateId)
    return {
      affected: [candidateId],
      kept: parseJson<string[]>(candidate.target_ids),
      conflicts: [],
      runIds: [],
      inverse: null,
    }
  }

  private applyEditClip(
    project: T.ProjectRecord,
    clipId: string,
    patch: ClipPatch,
    seq: number,
  ): Applied {
    const clip = this.clipRow(project.id, clipId)
    if (!clip) {
      throw new HostDbError('NOT_FOUND', `clip ${clipId} not found`, { object: `clip:${clipId}` })
    }
    if (clip.locked === 1) {
      throw new HostDbError('LOCKED', `clip ${clipId} is locked`, { object: `clip:${clipId}` })
    }
    const inverse: InverseClipEdit = { kind: 'clip', clip }
    const trackId = patch.trackId ?? clip.track_id
    const role = patch.role ?? clip.role
    if (patch.trackId !== undefined && patch.trackId !== clip.track_id) {
      this.db
        .prepare(
          `INSERT OR IGNORE INTO tracks (project_id, id, role, created_seq, created_at)
           VALUES (?, ?, ?, ?, ?)`,
        )
        .run(project.id, patch.trackId, role, seq, this.nowIso())
    }
    const span = patch.span ?? { start: clip.span_start, end: clip.span_end }
    const constraints = patch.constraints ?? parseJson<string[]>(clip.constraints)
    const transforms = patch.transforms ?? parseJson<JsonObject>(clip.transforms)
    const locked = patch.locked ?? clip.locked === 1
    this.db
      .prepare(
        `UPDATE clips SET track_id = ?, role = ?, span_start = ?, span_end = ?, source_in = ?,
           intent = ?, constraints = ?, transforms = ?, locked = ?, updated_rev = ?
         WHERE project_id = ? AND id = ?`,
      )
      .run(
        trackId,
        role,
        span.start,
        span.end,
        patch.sourceIn ?? clip.source_in,
        patch.intent ?? clip.intent,
        canonicalJson(constraints),
        canonicalJson(transforms),
        locked ? 1 : 0,
        seq,
        project.id,
        clipId,
      )
    return {
      affected: [clipId],
      kept: [],
      conflicts: [],
      runIds: [],
      inverse: inverse as unknown as JsonValue,
    }
  }

  private applySetFact(
    project: T.ProjectRecord,
    field: string,
    value: FactValue,
    seq: number,
  ): Applied {
    const existing = this.factRow(project.id, field)
    const inverse: InverseFactSet = {
      kind: 'fact',
      field,
      existed: existing !== undefined,
      value: existing ? parseJson<JsonValue>(existing.value_json) : null,
    }
    this.db
      .prepare(
        `INSERT INTO facts (project_id, field, value_json, updated_seq)
         VALUES (?, ?, ?, ?)
         ON CONFLICT(project_id, field) DO UPDATE SET
           value_json = excluded.value_json,
           updated_seq = excluded.updated_seq`,
      )
      .run(project.id, field, canonicalJson(value), seq)
    return {
      affected: [field],
      kept: [],
      conflicts: [],
      runIds: [],
      inverse: inverse as unknown as JsonValue,
    }
  }

  private applyUndo(project: T.ProjectRecord, targetCommandId: string, seq: number): Applied {
    const target = this.commandRow(project.id, targetCommandId)
    if (!target) {
      throw new HostDbError('NOT_FOUND', `target command ${targetCommandId} not found`, {
        object: `command:${targetCommandId}`,
      })
    }
    if (!target.inverse_json) {
      throw new HostDbError('BAD_REQUEST', 'target command is not undoable', {
        object: `command:${targetCommandId}`,
      })
    }
    const inverse = parseJson<InverseRecord>(target.inverse_json)
    switch (inverse.kind) {
      case 'clip': {
        const clip = inverse.clip
        const existing = this.clipRow(project.id, clip.id)
        if (!existing) {
          throw new HostDbError('NOT_FOUND', `clip ${clip.id} no longer exists`, {
            object: `clip:${clip.id}`,
          })
        }
        this.db
          .prepare(
            `UPDATE clips SET track_id = ?, role = ?, span_start = ?, span_end = ?, source_in = ?,
               intent = ?, constraints = ?, transforms = ?, locked = ?, references_json = ?,
               accepted_resource_id = ?, accepted_version_id = ?, accepted_digest = ?,
               updated_rev = ?, accepted_rev = ?
             WHERE project_id = ? AND id = ?`,
          )
          .run(
            clip.track_id,
            clip.role,
            clip.span_start,
            clip.span_end,
            clip.source_in,
            clip.intent,
            clip.constraints,
            clip.transforms,
            clip.locked,
            clip.references_json,
            clip.accepted_resource_id,
            clip.accepted_version_id,
            clip.accepted_digest,
            seq,
            clip.accepted_rev,
            project.id,
            clip.id,
          )
        return { affected: [clip.id], kept: [], conflicts: [], runIds: [], inverse: null }
      }
      case 'fact': {
        if (inverse.existed && inverse.value !== null) {
          this.db
            .prepare(
              `INSERT INTO facts (project_id, field, value_json, updated_seq)
               VALUES (?, ?, ?, ?)
               ON CONFLICT(project_id, field) DO UPDATE SET
                 value_json = excluded.value_json,
                 updated_seq = excluded.updated_seq`,
            )
            .run(project.id, inverse.field, canonicalJson(inverse.value), seq)
        } else {
          this.db
            .prepare('DELETE FROM facts WHERE project_id = ? AND field = ?')
            .run(project.id, inverse.field)
        }
        return { affected: [inverse.field], kept: [], conflicts: [], runIds: [], inverse: null }
      }
      case 'accept': {
        for (const clip of inverse.clips) {
          this.db
            .prepare(
              `UPDATE clips SET accepted_resource_id = ?, accepted_version_id = ?, accepted_digest = ?, accepted_rev = ?
               WHERE project_id = ? AND id = ?`,
            )
            .run(
              clip.accepted_resource_id,
              clip.accepted_version_id,
              clip.accepted_digest,
              clip.accepted_rev,
              project.id,
              clip.id,
            )
        }
        this.db
          .prepare(
            `UPDATE candidates SET status = ?, accepted_seq = NULL WHERE project_id = ? AND id = ?`,
          )
          .run(inverse.previousStatus, project.id, inverse.candidateId)
        for (const supersededId of inverse.supersededCandidateIds) {
          this.db
            .prepare(`UPDATE candidates SET status = 'accepted' WHERE project_id = ? AND id = ?`)
            .run(project.id, supersededId)
        }
        return {
          affected: [...inverse.clips.map((clip) => clip.id), inverse.candidateId],
          kept: [],
          conflicts: [],
          runIds: [],
          inverse: null,
        }
      }
      default:
        throw new HostDbError('BAD_REQUEST', 'unsupported inverse record', {
          object: `command:${targetCommandId}`,
        })
    }
  }

  private applyRedo(project: T.ProjectRecord, targetCommandId: string, seq: number): Applied {
    const target = this.commandRow(project.id, targetCommandId)
    if (!target) {
      throw new HostDbError('NOT_FOUND', `target command ${targetCommandId} not found`, {
        object: `command:${targetCommandId}`,
      })
    }
    const original = parseJson<Command>(target.command_json)
    switch (original.type) {
      case 'EditClip':
        return this.applyEditClip(project, original.payload.clipId, original.payload.patch, seq)
      case 'SetFact':
        return this.applySetFact(project, original.payload.field, original.payload.value, seq)
      case 'Accept':
        return this.applyAccept(
          project,
          original.payload.candidateId,
          original.payload.taskId,
          seq,
        )
      default:
        throw new HostDbError('BAD_REQUEST', 'target command is not redoable', {
          object: `command:${targetCommandId}`,
        })
    }
  }

  private applyExport(
    project: T.ProjectRecord,
    payload: JsonValue,
    seq: number,
    timestamp: string,
    options: T.SubmitCommandOptions,
  ): Applied {
    if (project.planDigest === null) {
      throw new HostDbError('INVALID_PLAN', 'project has no plan', { object: 'plan' })
    }
    const effectKey = sha256Hex(
      canonicalJson({
        projectId: project.id,
        kind: 'export',
        payload,
        planDigest: project.planDigest,
        attemptIntent: 'export',
      }),
    )
    const existing = this.runByEffectKey(project.id, effectKey)
    if (existing) {
      return { affected: [], kept: [existing.id], conflicts: [], runIds: [existing.id], inverse: null }
    }
    if (options.faults?.failBeforeOutboxInsert) {
      throw storageFull('outbox', 'injected failure before outbox insert')
    }
    const runId = `run-${this.nextCounter('run')}`
    const sessionId = `sess-${this.nextCounter('session')}`
    const exportId = `exp-${this.nextCounter('export')}`
    const attempt = this.nextAttempt(project.id, null)
    const inputDigest = sha256Hex(canonicalJson(payload))
    this.db
      .prepare(
        `INSERT INTO runs (project_id, id, task_id, attempt, attempt_intent, effect_key, plan_rev,
           plan_digest, dag_index, base_rev, input_digest, session_id, status, created_seq, created_at)
         VALUES (?, ?, NULL, ?, 'export', ?, ?, ?, NULL, ?, ?, ?, 'queued', ?, ?)`,
      )
      .run(
        project.id,
        runId,
        attempt,
        effectKey,
        project.planRev,
        project.planDigest,
        seq,
        inputDigest,
        sessionId,
        seq,
        timestamp,
      )
    this.db
      .prepare(
        `INSERT INTO outbox (effect_key, project_id, task_id, run_id, kind, status, payload, created_seq, created_at, updated_at)
         VALUES (?, ?, NULL, ?, 'export', 'pending', ?, ?, ?, ?)`,
      )
      .run(
        effectKey,
        project.id,
        runId,
        canonicalJson({ exportId, spec: payload }),
        seq,
        timestamp,
        timestamp,
      )
    return { affected: [exportId], kept: [], conflicts: [], runIds: [runId], inverse: null }
  }

  // ----------------------------------------------------------- run and outbox

  private nextAttempt(projectId: string, taskId: string | null): number {
    if (taskId === null) {
      const row = this.db
        .prepare('SELECT COALESCE(MAX(attempt), 0) AS attempt FROM runs WHERE project_id = ? AND task_id IS NULL')
        .get(projectId) as { attempt: number }
      return row.attempt + 1
    }
    const row = this.db
      .prepare('SELECT COALESCE(MAX(attempt), 0) AS attempt FROM runs WHERE project_id = ? AND task_id = ?')
      .get(projectId, taskId) as { attempt: number }
    return row.attempt + 1
  }

  private runByEffectKey(projectId: string, effectKey: string): RawRun | undefined {
    return this.db
      .prepare('SELECT * FROM runs WHERE project_id = ? AND effect_key = ?')
      .get(projectId, effectKey) as RawRun | undefined
  }

  private createRunAndOutbox(
    projectId: string,
    task: T.TaskRow,
    params: {
      attemptIntent: string
      seq: number
      timestamp: string
      planDigest: string
      baseRev: number
      options: T.SubmitCommandOptions
      forceIntent?: string
    },
  ): { runId: string; created: boolean; status: T.RunStatus } {
    const attemptIntent = params.forceIntent ?? params.attemptIntent
    const toolVersion = `${task.capabilityId}@${task.version}`
    const effectKey = computeEffectKey({
      projectId,
      taskId: task.id,
      canonicalInputs: task.inputs,
      toolVersion,
      attemptIntent,
    })
    const existing = this.runByEffectKey(projectId, effectKey)
    if (existing) {
      return { runId: existing.id, created: false, status: existing.status }
    }
    if (params.options.faults?.failBeforeOutboxInsert) {
      throw storageFull('outbox', 'injected failure before outbox insert')
    }
    const runId = `run-${this.nextCounter('run')}`
    const sessionId = `sess-${this.nextCounter('session')}`
    const attempt = this.nextAttempt(projectId, task.id)
    const inputDigest = sha256Hex(canonicalJson(task.inputs))
    const payload: JsonObject = {
      taskId: task.id,
      definitionId: task.definitionId,
      version: task.version,
      capabilityId: task.capabilityId,
      inputs: task.inputs as unknown as JsonValue,
      checks: task.checks as unknown as JsonValue,
      effect: task.effect,
      planRev: task.planRev,
      dagIndex: task.dagIndex,
    }
    this.db
      .prepare(
        `INSERT INTO runs (project_id, id, task_id, attempt, attempt_intent, effect_key, plan_rev,
           plan_digest, dag_index, base_rev, input_digest, session_id, status, created_seq, created_at)
         VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'queued', ?, ?)`,
      )
      .run(
        projectId,
        runId,
        task.id,
        attempt,
        attemptIntent,
        effectKey,
        task.planRev,
        params.planDigest,
        task.dagIndex,
        params.baseRev,
        inputDigest,
        sessionId,
        params.seq,
        params.timestamp,
      )
    this.db
      .prepare(
        `INSERT INTO outbox (effect_key, project_id, task_id, run_id, kind, status, payload, created_seq, created_at, updated_at)
         VALUES (?, ?, ?, ?, 'task', 'pending', ?, ?, ?, ?)`,
      )
      .run(
        effectKey,
        projectId,
        task.id,
        runId,
        canonicalJson(payload),
        params.seq,
        params.timestamp,
        params.timestamp,
      )
    return { runId, created: true, status: 'queued' }
  }

  private joinedOutbox(effectKey: string): RawJoinedOutbox | undefined {
    return this.db
      .prepare(
        `SELECT o.effect_key, o.project_id, o.task_id, o.run_id, o.kind, o.status, o.payload,
           o.lease_owner, o.lease_expires_at, o.attempt_count, o.dispatched_at,
           o.provider_request_id, o.result, o.error, o.created_seq, o.created_at, o.updated_at,
           r.attempt, r.attempt_intent, r.session_id, r.base_rev, r.plan_digest, r.input_digest,
           r.status AS run_status, r.result AS run_result, r.error AS run_error
         FROM outbox o
         JOIN runs r ON r.project_id = o.project_id AND r.id = o.run_id
         WHERE o.effect_key = ?`,
      )
      .get(effectKey) as RawJoinedOutbox | undefined
  }

  claimNextOutbox(options: T.ClaimOptions): T.ClaimedOutbox | null {
    assertNonEmpty(options.workerId, 'workerId')
    if (!Number.isFinite(options.leaseMs) || options.leaseMs <= 0) {
      throw new HostDbError('INVALID_SCHEMA', 'leaseMs must be positive', { object: 'leaseMs' })
    }
    const now = options.now ?? this.now()
    return this.tx(() => {
      const row = this.db
        .prepare(
          `SELECT o.effect_key, o.project_id, o.task_id, o.run_id, o.kind, o.payload, o.attempt_count,
             o.provider_request_id, o.dispatched_at, r.attempt, r.attempt_intent, r.session_id,
             r.base_rev, r.plan_digest
           FROM outbox o
           JOIN runs r ON r.project_id = o.project_id AND r.id = o.run_id
           WHERE o.status = 'pending'
           ORDER BY o.created_seq ASC, o.rowid ASC
           LIMIT 1`,
        )
        .get() as
        | {
            effect_key: string
            project_id: string
            task_id: string | null
            run_id: string
            kind: 'task' | 'export'
            payload: string
            attempt_count: number
            provider_request_id: string | null
            dispatched_at: number | null
            attempt: number
            attempt_intent: string
            session_id: string
            base_rev: number
            plan_digest: string | null
          }
        | undefined
      if (!row) return null
      const leaseExpiresAt = now + options.leaseMs
      const timestamp = this.nowIso(now)
      const update = this.db
        .prepare(
          `UPDATE outbox SET status = 'leased', lease_owner = ?, lease_expires_at = ?,
             attempt_count = attempt_count + 1, updated_at = ?
           WHERE effect_key = ? AND status = 'pending'`,
        )
        .run(options.workerId, leaseExpiresAt, timestamp, row.effect_key)
      if (update.changes !== 1) return null
      this.db
        .prepare(
          `UPDATE runs SET status = 'running', lease_owner = ?, lease_expires_at = ?,
             started_at = COALESCE(started_at, ?)
           WHERE project_id = ? AND id = ?`,
        )
        .run(options.workerId, leaseExpiresAt, timestamp, row.project_id, row.run_id)
      if (row.task_id !== null) {
        this.db
          .prepare(
            `UPDATE tasks SET status = 'running', updated_seq = (SELECT rev FROM projects WHERE id = ?)
             WHERE project_id = ? AND id = ?`,
          )
          .run(row.project_id, row.project_id, row.task_id)
      }
      return {
        effectKey: row.effect_key,
        projectId: row.project_id,
        taskId: row.task_id,
        runId: row.run_id,
        kind: row.kind,
        payload: parseJson<JsonValue>(row.payload),
        attemptCount: row.attempt_count + 1,
        attempt: row.attempt,
        attemptIntent: row.attempt_intent,
        sessionId: row.session_id,
        baseRev: row.base_rev,
        planDigest: row.plan_digest,
        leaseExpiresAt,
        providerRequestId: row.provider_request_id,
        dispatchedAt: row.dispatched_at,
      }
    })
  }

  renewLease(input: T.RenewLeaseInput): RenewLeaseResult {
    assertNonEmpty(input.workerId, 'workerId')
    if (!Number.isFinite(input.leaseMs) || input.leaseMs <= 0) {
      throw new HostDbError('INVALID_SCHEMA', 'leaseMs must be positive', { object: 'leaseMs' })
    }
    const now = input.now ?? this.now()
    return this.tx(() => {
      const row = this.db
        .prepare('SELECT * FROM outbox WHERE effect_key = ?')
        .get(input.effectKey) as RawOutbox | undefined
      if (!row) {
        throw new HostDbError('NOT_FOUND', `outbox ${input.effectKey} not found`, {
          object: 'outbox',
        })
      }
      if (
        row.status !== 'leased' ||
        row.lease_owner !== input.workerId ||
        row.lease_expires_at === null ||
        row.lease_expires_at <= now
      ) {
        throw new HostDbError('LEASE_LOST', 'lease is no longer held by this worker', {
          object: `outbox:${input.effectKey}`,
        })
      }
      const leaseExpiresAt = now + input.leaseMs
      this.db
        .prepare(
          `UPDATE outbox SET lease_expires_at = ?, updated_at = ?
           WHERE effect_key = ? AND status = 'leased' AND lease_owner = ?`,
        )
        .run(leaseExpiresAt, this.nowIso(now), input.effectKey, input.workerId)
      this.db
        .prepare('UPDATE runs SET lease_expires_at = ? WHERE project_id = ? AND id = ?')
        .run(leaseExpiresAt, row.project_id, row.run_id)
      return { effectKey: input.effectKey, leaseOwner: input.workerId, leaseExpiresAt }
    })
  }

  markDispatched(input: T.MarkDispatchedInput): T.DispatchedInfo {
    assertNonEmpty(input.workerId, 'workerId')
    assertNonEmpty(input.providerRequestId, 'providerRequestId')
    const now = input.now ?? this.now()
    return this.tx(() => {
      const row = this.db
        .prepare('SELECT * FROM outbox WHERE effect_key = ?')
        .get(input.effectKey) as RawOutbox | undefined
      if (!row) {
        throw new HostDbError('NOT_FOUND', `outbox ${input.effectKey} not found`, {
          object: 'outbox',
        })
      }
      if (
        row.status !== 'leased' ||
        row.lease_owner !== input.workerId ||
        row.lease_expires_at === null ||
        row.lease_expires_at <= now
      ) {
        throw new HostDbError('LEASE_LOST', 'lease is no longer held by this worker', {
          object: `outbox:${input.effectKey}`,
        })
      }
      if (row.dispatched_at !== null) {
        if (row.provider_request_id === input.providerRequestId) {
          return {
            effectKey: input.effectKey,
            dispatchedAt: row.dispatched_at,
            providerRequestId: input.providerRequestId,
          }
        }
        throw new HostDbError('IDEMPOTENCY_CONFLICT', 'effect already dispatched with another request', {
          object: `outbox:${input.effectKey}`,
        })
      }
      const update = this.db
        .prepare(
          `UPDATE outbox SET dispatched_at = ?, provider_request_id = ?, updated_at = ?
           WHERE effect_key = ? AND status = 'leased' AND lease_owner = ? AND dispatched_at IS NULL`,
        )
        .run(now, input.providerRequestId, this.nowIso(now), input.effectKey, input.workerId)
      if (update.changes !== 1) {
        throw new HostDbError('LEASE_LOST', 'lease lost while marking dispatch', {
          object: `outbox:${input.effectKey}`,
        })
      }
      this.db
        .prepare('UPDATE runs SET provider_request_id = ? WHERE project_id = ? AND id = ?')
        .run(input.providerRequestId, row.project_id, row.run_id)
      return {
        effectKey: input.effectKey,
        dispatchedAt: now,
        providerRequestId: input.providerRequestId,
      }
    })
  }

  completeOutbox(input: T.CompleteOutboxInput): T.CompletionResult {
    assertNonEmpty(input.workerId, 'workerId')
    const now = input.now ?? this.now()
    try {
      return this.tx(() => {
        const row = this.joinedOutbox(input.effectKey)
        if (!row) {
          throw new HostDbError('NOT_FOUND', `outbox ${input.effectKey} not found`, {
            object: 'outbox',
          })
        }
        if (row.status === 'done' || row.status === 'failed') {
          return this.storedCompletion(row)
        }
        if (row.status === 'uncertain') {
          throw new HostDbError('UNCERTAIN', 'outbox is uncertain; resolve before completing', {
            object: `outbox:${input.effectKey}`,
          })
        }
        if (row.status === 'cancelled') {
          throw new HostDbError('TASK_CANCELLED', 'outbox was cancelled', {
            object: `outbox:${input.effectKey}`,
          })
        }
        if (row.status !== 'leased') {
          throw new HostDbError('LEASE_LOST', 'outbox is not leased', {
            object: `outbox:${input.effectKey}`,
          })
        }
        if (row.lease_owner !== input.workerId) {
          throw new HostDbError('LEASE_LOST', 'lease is held by another worker', {
            object: `outbox:${input.effectKey}`,
          })
        }
        if (row.lease_expires_at === null || row.lease_expires_at <= now) {
          throw new HostDbError('LEASE_LOST', 'lease expired before completion', {
            object: `outbox:${input.effectKey}`,
          })
        }
        return this.finalizeEffect(row, now, {
          outcome: input.outcome,
          ...(input.result !== undefined ? { result: input.result } : {}),
          ...(input.error !== undefined ? { error: input.error } : {}),
          ...(input.candidate !== undefined ? { candidate: input.candidate } : {}),
          ...(input.usage !== undefined ? { usage: input.usage } : {}),
        })
      })
    } catch (error) {
      this.mapStorageErrorOrThrow(error)
    }
  }

  resolveUncertain(input: T.ResolveUncertainInput): T.CompletionResult {
    const now = input.now ?? this.now()
    try {
      return this.tx(() => {
        const row = this.joinedOutbox(input.effectKey)
        if (!row) {
          throw new HostDbError('NOT_FOUND', `outbox ${input.effectKey} not found`, {
            object: 'outbox',
          })
        }
        if (row.status !== 'uncertain') {
          throw new HostDbError('INVALID_STATE', 'outbox is not uncertain', {
            object: `outbox:${input.effectKey}`,
          })
        }
        if (input.outcome === 'cancelled') {
          const timestamp = this.nowIso(now)
          this.db
            .prepare(
              `UPDATE outbox SET status = 'cancelled', lease_owner = NULL, lease_expires_at = NULL,
                 error = ?, updated_at = ? WHERE effect_key = ?`,
            )
            .run(input.error ?? 'resolved-uncertain-cancelled', timestamp, input.effectKey)
          this.db
            .prepare(
              `UPDATE runs SET status = 'cancelled', lease_owner = NULL, lease_expires_at = NULL,
                 finished_at = ? WHERE project_id = ? AND id = ?`,
            )
            .run(timestamp, row.project_id, row.run_id)
          if (row.task_id !== null) {
            this.db
              .prepare(
                `UPDATE tasks SET status = 'cancelled', updated_seq = (SELECT rev FROM projects WHERE id = ?)
                 WHERE project_id = ? AND id = ? AND status <> 'succeeded'`,
              )
              .run(row.project_id, row.project_id, row.task_id)
          }
          return {
            effectKey: input.effectKey,
            status: 'cancelled',
            runId: row.run_id,
            taskId: row.task_id,
            candidateId: null,
            stale: false,
            billedUnits: 0,
            costMinor: null,
            idempotent: false,
          }
        }
        return this.finalizeEffect(row, now, {
          outcome: input.outcome,
          ...(input.result !== undefined ? { result: input.result } : {}),
          ...(input.error !== undefined ? { error: input.error } : {}),
          ...(input.candidate !== undefined ? { candidate: input.candidate } : {}),
          ...(input.usage !== undefined ? { usage: input.usage } : {}),
        })
      })
    } catch (error) {
      this.mapStorageErrorOrThrow(error)
    }
  }

  private storedCompletion(row: RawJoinedOutbox): T.CompletionResult {
    if (row.result) {
      try {
        const stored = parseJson<T.CompletionResult>(row.result)
        return { ...stored, idempotent: true }
      } catch {
        // fall through to reconstructed completion
      }
    }
    const status = row.status === 'done' ? 'done' : row.status === 'failed' ? 'failed' : 'cancelled'
    return {
      effectKey: row.effect_key,
      status,
      runId: row.run_id,
      taskId: row.task_id,
      candidateId: null,
      stale: false,
      billedUnits: 0,
      costMinor: null,
      idempotent: true,
    }
  }

  private finalizeEffect(
    row: RawJoinedOutbox,
    now: number,
    submission: {
      outcome: 'succeeded' | 'failed'
      result?: JsonValue
      error?: string
      candidate?: T.CandidateInput
      usage?: T.UsageInput
    },
  ): T.CompletionResult {
    const timestamp = this.nowIso(now)
    const projectRow = this.requireProject(row.project_id)
    const project = this.mapProjectRecord(projectRow)
    const usage = usageToColumns(submission.usage)
    let candidateId: string | null = null
    let stale = false
    const result = submission.result ?? null

    if (submission.outcome === 'succeeded' && submission.candidate) {
      if (row.task_id === null) {
        throw new HostDbError('BAD_REQUEST', 'export effects cannot produce a candidate', {
          object: `outbox:${row.effect_key}`,
        })
      }
      const task = this.getTask(row.project_id, row.task_id)
      if (!task) {
        throw new HostDbError('NOT_FOUND', `task ${row.task_id} not found`, {
          object: `task:${row.task_id}`,
        })
      }
      const ref = submission.candidate.ref
      const version = this.versionRow(row.project_id, ref.resourceId, ref.versionId)
      if (!version || version.digest !== ref.digest) {
        throw new HostDbError('BAD_REQUEST', 'candidate ref is not a version of this project', {
          object: 'candidate.ref',
        })
      }
      const targetIds = submission.candidate.targetIds ?? task.targets
      if (project.planDigest !== row.plan_digest) stale = true
      if (!stale) {
        for (const targetId of targetIds) {
          const clip = this.clipRow(row.project_id, targetId)
          if (!clip || clip.updated_rev > row.base_rev) {
            stale = true
            break
          }
        }
      }
      candidateId = `cand-${this.nextCounter('candidate')}`
      this.db
        .prepare(
          `INSERT INTO candidates (project_id, id, task_id, run_id, base_rev, input_digest,
             plan_digest, target_ids, resource_id, version_id, digest, status, created_seq, created_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)`,
        )
        .run(
          row.project_id,
          candidateId,
          row.task_id,
          row.run_id,
          row.base_rev,
          row.input_digest,
          row.plan_digest ?? '',
          canonicalJson(targetIds),
          ref.resourceId,
          ref.versionId,
          ref.digest,
          stale ? 'stale' : 'candidate',
          project.rev,
          timestamp,
        )
    }

    const outboxStatus = submission.outcome === 'succeeded' ? 'done' : 'failed'
    const completion: T.CompletionResult = {
      effectKey: row.effect_key,
      status: outboxStatus,
      runId: row.run_id,
      taskId: row.task_id,
      candidateId,
      stale,
      billedUnits: usage.units,
      costMinor: usage.costMinor,
      idempotent: false,
    }
    this.db
      .prepare(
        `UPDATE outbox SET status = ?, lease_owner = NULL, lease_expires_at = NULL,
           result = ?, error = ?, updated_at = ? WHERE effect_key = ?`,
      )
      .run(
        outboxStatus,
        JSON.stringify(completion),
        submission.error ?? null,
        timestamp,
        row.effect_key,
      )
    this.db
      .prepare(
        `UPDATE runs SET status = ?, lease_owner = NULL, lease_expires_at = NULL,
           result = ?, error = ?, billed_units = ?, cost_minor = ?, currency = ?, finished_at = ?
         WHERE project_id = ? AND id = ?`,
      )
      .run(
        submission.outcome === 'succeeded' ? 'succeeded' : 'failed',
        JSON.stringify(
          submission.candidate && candidateId
            ? { candidateId, stale, result }
            : { result },
        ),
        submission.error ?? null,
        usage.units,
        usage.costMinor,
        usage.currency,
        timestamp,
        row.project_id,
        row.run_id,
      )
    this.db
      .prepare(
        `INSERT OR IGNORE INTO usage_ledger (project_id, effect_key, run_id, units, cost_minor, currency, outcome, recorded_at)
         VALUES (?, ?, ?, ?, ?, ?, ?, ?)`,
      )
      .run(
        row.project_id,
        row.effect_key,
        row.run_id,
        usage.units,
        usage.costMinor,
        usage.currency,
        submission.outcome,
        timestamp,
      )

    if (row.task_id !== null) {
      if (submission.outcome === 'failed') {
        this.db
          .prepare(
            `UPDATE tasks SET status = 'failed', updated_seq = ? WHERE project_id = ? AND id = ? AND status <> 'cancelled'`,
          )
          .run(project.rev, row.project_id, row.task_id)
      } else if (stale) {
        this.db
          .prepare(
            `UPDATE tasks SET status = 'stale', updated_seq = ? WHERE project_id = ? AND id = ? AND status <> 'cancelled'`,
          )
          .run(project.rev, row.project_id, row.task_id)
      } else {
        this.db
          .prepare(
            `UPDATE tasks SET status = 'succeeded', updated_seq = ? WHERE project_id = ? AND id = ? AND status <> 'cancelled'`,
          )
          .run(project.rev, row.project_id, row.task_id)
        const task = this.getTask(row.project_id, row.task_id)
        if (task) {
          this.advanceDependents(
            row.project_id,
            task.planRev,
            row.plan_digest ?? '',
            project.rev,
            timestamp,
          )
        }
      }
    }

    this.recordHistoryRefs(
      row.project_id,
      project.rev,
      `completion:${row.effect_key}`,
      this.projectCurrentRefs(row.project_id),
    )
    return completion
  }

  private advanceDependents(
    projectId: string,
    planRev: number,
    planDigest: string,
    baseRev: number,
    timestamp: string,
  ): void {
    const tasks = this.listTasks(projectId).filter((task) => task.planRev === planRev)
    const byId = new Map(tasks.map((task) => [task.id, task]))
    const ready: T.TaskRow[] = []
    for (const task of tasks) {
      if (task.status !== 'planned') continue
      const depsDone = task.dependsOn.every((dep) => byId.get(dep)?.status === 'succeeded')
      if (depsDone) ready.push(task)
    }
    for (const task of ready) {
      const attemptIntent = `plan-${planRev}`
      const created = this.createRunAndOutbox(projectId, task, {
        attemptIntent,
        seq: baseRev,
        timestamp,
        planDigest,
        baseRev,
        options: {},
      })
      const status = created.created ? 'ready' : this.taskStatusForRun(created.status)
      this.db
        .prepare(
          `UPDATE tasks SET status = ?, attempt_intent = ?, updated_seq = ? WHERE project_id = ? AND id = ?`,
        )
        .run(status, attemptIntent, baseRev, projectId, task.id)
    }
  }

  recoverExpiredLeases(nowArg?: number): T.RecoveryResult {
    const now = nowArg ?? this.now()
    const timestamp = this.nowIso(now)
    return this.tx(() => {
      const rows = this.db
        .prepare(
          `SELECT effect_key, project_id, task_id, run_id, dispatched_at
           FROM outbox
           WHERE status = 'leased' AND lease_expires_at IS NOT NULL AND lease_expires_at <= ?
           ORDER BY created_seq ASC, rowid ASC`,
        )
        .all(now) as Array<{
        effect_key: string
        project_id: string
        task_id: string | null
        run_id: string
        dispatched_at: number | null
      }>
      const reclaimed: string[] = []
      const uncertain: string[] = []
      for (const row of rows) {
        if (row.dispatched_at === null) {
          this.db
            .prepare(
              `UPDATE outbox SET status = 'pending', lease_owner = NULL, lease_expires_at = NULL, updated_at = ?
               WHERE effect_key = ? AND status = 'leased'`,
            )
            .run(timestamp, row.effect_key)
          this.db
            .prepare(
              `UPDATE runs SET status = 'queued', lease_owner = NULL, lease_expires_at = NULL
               WHERE project_id = ? AND id = ? AND status = 'running'`,
            )
            .run(row.project_id, row.run_id)
          if (row.task_id !== null) {
            this.db
              .prepare(
                `UPDATE tasks SET status = 'ready', updated_seq = (SELECT rev FROM projects WHERE id = ?)
                 WHERE project_id = ? AND id = ? AND status = 'running'`,
              )
              .run(row.project_id, row.project_id, row.task_id)
          }
          reclaimed.push(row.effect_key)
        } else {
          this.db
            .prepare(
              `UPDATE outbox SET status = 'uncertain', lease_owner = NULL, lease_expires_at = NULL, updated_at = ?
               WHERE effect_key = ? AND status = 'leased'`,
            )
            .run(timestamp, row.effect_key)
          this.db
            .prepare(
              `UPDATE runs SET status = 'uncertain', lease_owner = NULL, lease_expires_at = NULL
               WHERE project_id = ? AND id = ? AND status = 'running'`,
            )
            .run(row.project_id, row.run_id)
          uncertain.push(row.effect_key)
        }
      }
      return { reclaimed, uncertain }
    })
  }

  // ----------------------------------------------------------------- media

  ingestMedia(
    projectId: string,
    input: T.IngestMediaInput,
    options: T.IngestOptions = {},
  ): T.IngestResult {
    assertProjectId(projectId)
    this.requireProject(projectId)
    if (!(input.bytes instanceof Uint8Array)) {
      throw new HostDbError('INVALID_SCHEMA', 'media bytes must be a Uint8Array', {
        object: 'media.bytes',
      })
    }
    assertNonEmpty(input.contentType, 'contentType')
    const digest = sha256Hex(input.bytes)
    const resourceId = input.resourceId ?? `res-${digest.slice(0, 16)}`
    const versionId = input.versionId ?? `ver-${digest.slice(0, 16)}`
    assertId(resourceId, 'resourceId')
    assertId(versionId, 'versionId')
    const kind = input.kind ?? 'media'
    assertNonEmpty(kind, 'kind')
    const existing = this.versionRow(projectId, resourceId, versionId)
    if (existing && existing.digest !== digest) {
      throw new HostDbError('IDEMPOTENCY_CONFLICT', 'version id already holds different content', {
        object: `version:${versionId}`,
      })
    }
    let created = false
    try {
      const write = this.mediaStore.writeBlob(projectId, input.bytes, options.faults ? { faults: options.faults } : {})
      created = write.created
    } catch (error) {
      throw this.mapStorageError(error)
    }
    try {
      return this.tx(() => {
        const currentProject = this.mapProjectRecord(this.requireProject(projectId))
        const inTx = this.versionRow(projectId, resourceId, versionId)
        if (inTx) {
          if (inTx.digest !== digest) {
            throw new HostDbError('IDEMPOTENCY_CONFLICT', 'version id already holds different content', {
              object: `version:${versionId}`,
            })
          }
          return {
            ref: { resourceId, versionId, digest },
            byteLength: inTx.byte_length,
            contentType: inTx.content_type,
            deduped: true,
            kind,
          }
        }
        const timestamp = this.nowIso()
        this.db
          .prepare(
            `INSERT OR IGNORE INTO resources (project_id, id, kind, created_seq, created_at)
             VALUES (?, ?, ?, ?, ?)`,
          )
          .run(projectId, resourceId, kind, currentProject.rev, timestamp)
        this.db
          .prepare(
            `INSERT INTO versions (project_id, resource_id, id, digest, content_type, byte_length,
               source_kind, source_ref, created_seq, created_at)
             VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)`,
          )
          .run(
            projectId,
            resourceId,
            versionId,
            digest,
            input.contentType,
            input.bytes.byteLength,
            input.sourceKind ?? 'import',
            input.sourceRef ?? null,
            currentProject.rev,
            timestamp,
          )
        this.db
          .prepare(
            `INSERT OR IGNORE INTO history_refs (project_id, seq, source, resource_id, version_id, digest)
             VALUES (?, ?, 'ingest', ?, ?, ?)`,
          )
          .run(projectId, currentProject.rev, resourceId, versionId, digest)
        if (options.faults?.failBeforeDbCommit) {
          throw storageFull('media', 'injected failure before media commit')
        }
        return {
          ref: { resourceId, versionId, digest },
          byteLength: input.bytes.byteLength,
          contentType: input.contentType,
          deduped: !created,
          kind,
        }
      })
    } catch (error) {
      if (created && !this.digestHasVersion(projectId, digest)) {
        try {
          this.mediaStore.removeBlob(projectId, digest)
        } catch {
          // best-effort cleanup of an unreferenced blob
        }
      }
      throw this.mapStorageError(error)
    }
  }

  private digestHasVersion(projectId: string, digest: string): boolean {
    const row = this.db
      .prepare('SELECT 1 AS present FROM versions WHERE project_id = ? AND digest = ? LIMIT 1')
      .get(projectId, digest) as { present: number } | undefined
    return row !== undefined
  }

  private versionRow(projectId: string, resourceId: string, versionId: string): RawVersion | undefined {
    return this.db
      .prepare('SELECT * FROM versions WHERE project_id = ? AND resource_id = ? AND id = ?')
      .get(projectId, resourceId, versionId) as RawVersion | undefined
  }

  private resolveVersion(
    projectId: string,
    ref: Ref | { resourceId: string; versionId: string } | string,
  ): { row: RawVersion; ref: Ref } {
    this.requireProject(projectId)
    let row: RawVersion | undefined
    if (typeof ref === 'string') {
      const rows = this.db
        .prepare('SELECT * FROM versions WHERE project_id = ? AND id = ?')
        .all(projectId, ref) as unknown as RawVersion[]
      if (rows.length === 0) {
        throw new HostDbError('MEDIA_NOT_FOUND', `media version ${ref} not found`, {
          object: `version:${ref}`,
        })
      }
      if (rows.length > 1) {
        throw new HostDbError('INVALID_STATE', `media version ${ref} is ambiguous`, {
          object: `version:${ref}`,
        })
      }
      row = rows[0]
    } else {
      if (!isRecord(ref) || typeof ref.resourceId !== 'string' || typeof ref.versionId !== 'string') {
        throw new HostDbError('INVALID_SCHEMA', 'invalid media ref', { object: 'ref' })
      }
      row = this.versionRow(projectId, ref.resourceId, ref.versionId)
      if (!row) {
        throw new HostDbError(
          'MEDIA_NOT_FOUND',
          `media version ${ref.resourceId}/${ref.versionId} not found`,
          { object: `version:${ref.versionId}` },
        )
      }
      if ('digest' in ref && typeof ref.digest === 'string' && ref.digest !== row.digest) {
        throw new HostDbError('MEDIA_NOT_FOUND', 'media ref digest does not match version', {
          object: `version:${ref.versionId}`,
        })
      }
    }
    if (!row) {
      throw new HostDbError('MEDIA_NOT_FOUND', 'media version not found', { object: 'version' })
    }
    return {
      row,
      ref: { resourceId: row.resource_id, versionId: row.id, digest: row.digest },
    }
  }

  readMedia(
    projectId: string,
    ref: Ref | { resourceId: string; versionId: string } | string,
  ): T.MediaReadResult {
    const { row, ref: resolved } = this.resolveVersion(projectId, ref)
    if (!this.mediaStore.blobExists(projectId, row.digest)) {
      throw new HostDbError('MEDIA_CORRUPT', `media blob missing for ${row.digest}`, {
        object: `version:${row.id}`,
      })
    }
    if (this.mediaStore.blobSize(projectId, row.digest) !== row.byte_length) {
      throw new HostDbError('MEDIA_CORRUPT', `media blob size mismatch for ${row.digest}`, {
        object: `version:${row.id}`,
      })
    }
    const bytes = this.mediaStore.readBlob(projectId, row.digest)
    return {
      ref: resolved,
      contentType: row.content_type,
      byteLength: row.byte_length,
      bytes,
    }
  }

  readMediaRange(
    projectId: string,
    ref: Ref | { resourceId: string; versionId: string } | string,
    range: Span,
  ): T.MediaRangeResult {
    const { row, ref: resolved } = this.resolveVersion(projectId, ref)
    if (
      !isRecord(range) ||
      typeof range.start !== 'number' ||
      typeof range.end !== 'number' ||
      !Number.isInteger(range.start) ||
      !Number.isInteger(range.end) ||
      range.start < 0 ||
      range.end <= range.start ||
      range.end > row.byte_length
    ) {
      throw new HostDbError('INVALID_SCHEMA', 'invalid media byte range', { object: 'range' })
    }
    const bytes = this.mediaStore.readRange(projectId, row.digest, range.start, range.end)
    return {
      ref: resolved,
      contentType: row.content_type,
      byteLength: row.byte_length,
      range: { start: range.start, end: range.end },
      bytes,
    }
  }

  private scanValueRefs(value: unknown): Ref[] {
    const refs: Ref[] = []
    collectRefs(value, refs, new Set<object>())
    return refs
  }

  private clipRefs(clip: T.ClipRow): Ref[] {
    const refs: Ref[] = []
    if (clip.accepted) refs.push(clip.accepted)
    for (const ref of clip.references) refs.push(ref)
    return refs
  }

  private projectCurrentRefs(projectId: string): Ref[] {
    const refs: Ref[] = []
    const seen = new Set<object>()
    for (const clip of this.listClips(projectId)) {
      for (const ref of this.clipRefs(clip)) refs.push(ref)
    }
    for (const task of this.listTasks(projectId)) {
      for (const ref of task.inputs) refs.push(ref)
    }
    for (const candidate of this.listCandidates(projectId)) {
      refs.push(candidate.ref)
    }
    for (const version of this.listVersions(projectId)) {
      refs.push({ resourceId: version.resourceId, versionId: version.id, digest: version.digest })
    }
    const planRows = this.db
      .prepare('SELECT body FROM plans WHERE project_id = ?')
      .all(projectId) as Array<{ body: string }>
    for (const row of planRows) collectRefs(parseJson<unknown>(row.body), refs, seen)
    const eventRows = this.db
      .prepare('SELECT event_json FROM events WHERE project_id = ?')
      .all(projectId) as Array<{ event_json: string }>
    for (const row of eventRows) collectRefs(parseJson<unknown>(row.event_json), refs, seen)
    return refs
  }

  private recordHistoryRefs(projectId: string, seq: number, source: string, refs: Ref[]): void {
    if (refs.length === 0) return
    const statement = this.db.prepare(
      `INSERT OR IGNORE INTO history_refs (project_id, seq, source, resource_id, version_id, digest)
       VALUES (?, ?, ?, ?, ?, ?)`,
    )
    for (const ref of refs) {
      statement.run(projectId, seq, source, ref.resourceId, ref.versionId, ref.digest)
    }
  }

  listHistoryRefs(projectId: string): Array<{ seq: number; source: string; ref: Ref }> {
    this.requireProject(projectId)
    const rows = this.db
      .prepare(
        'SELECT seq, source, resource_id, version_id, digest FROM history_refs WHERE project_id = ? ORDER BY seq, source',
      )
      .all(projectId) as Array<{
      seq: number
      source: string
      resource_id: string
      version_id: string
      digest: string
    }>
    return rows.map((row) => ({
      seq: row.seq,
      source: row.source,
      ref: { resourceId: row.resource_id, versionId: row.version_id, digest: row.digest },
    }))
  }

  private collectProtectedDigests(projectId: string): Set<string> {
    const protectedDigests = new Set<string>()
    for (const ref of this.projectCurrentRefs(projectId)) {
      protectedDigests.add(ref.digest)
    }
    const historyRows = this.db
      .prepare('SELECT digest FROM history_refs WHERE project_id = ?')
      .all(projectId) as Array<{ digest: string }>
    for (const row of historyRows) protectedDigests.add(row.digest)
    return protectedDigests
  }

  gcMedia(options: { projectId?: string; deleteOrphans?: boolean } = {}): T.GcResult {
    const deleteOrphans = options.deleteOrphans ?? true
    const projectIds = options.projectId
      ? [assertProjectId(options.projectId)]
      : (this.db.prepare('SELECT id FROM projects ORDER BY id').all() as Array<{ id: string }>).map(
          (row) => row.id,
        )
    let scanned = 0
    const protectedDigests = new Set<string>()
    const orphans = new Set<string>()
    const deleted = new Set<string>()
    const tmpRemoved: string[] = []
    for (const projectId of projectIds) {
      this.requireProject(projectId)
      const protectedForProject = this.collectProtectedDigests(projectId)
      for (const digest of protectedForProject) protectedDigests.add(digest)
      for (const blob of this.mediaStore.listBlobs(projectId)) {
        scanned += 1
        if (protectedForProject.has(blob.digest)) continue
        orphans.add(blob.digest)
        if (deleteOrphans) {
          this.mediaStore.removeBlob(projectId, blob.digest)
          deleted.add(blob.digest)
        }
      }
      tmpRemoved.push(...this.mediaStore.cleanTmp(projectId))
    }
    return {
      scanned,
      protected: [...protectedDigests].sort(),
      orphans: [...orphans].sort(),
      deleted: [...deleted].sort(),
      tmpRemoved,
    }
  }

  verifyMediaIntegrity(projectId?: string): T.MediaIntegrityResult {
    const projectIds = projectId
      ? [assertProjectId(projectId)]
      : (this.db.prepare('SELECT id FROM projects ORDER BY id').all() as Array<{ id: string }>).map(
          (row) => row.id,
        )
    const missingBlobs: T.MediaIntegrityIssue[] = []
    const danglingRefs: T.MediaIntegrityIssue[] = []
    const orphanBlobs: Array<{ projectId: string; digest: string }> = []
    for (const pid of projectIds) {
      this.requireProject(pid)
      const versions = this.listVersions(pid)
      const versionMap = new Map(
        versions.map((version) => [`${version.resourceId}\u0000${version.id}`, version]),
      )
      for (const version of versions) {
        if (!this.mediaStore.blobExists(pid, version.digest)) {
          missingBlobs.push({
            projectId: pid,
            digest: version.digest,
            resourceId: version.resourceId,
            versionId: version.id,
            reason: 'blob-missing',
          })
        } else if (this.mediaStore.blobSize(pid, version.digest) !== version.byteLength) {
          missingBlobs.push({
            projectId: pid,
            digest: version.digest,
            resourceId: version.resourceId,
            versionId: version.id,
            reason: 'size-mismatch',
          })
        }
      }
      for (const clip of this.listClips(pid)) {
        if (clip.accepted) {
          const version = versionMap.get(`${clip.accepted.resourceId}\u0000${clip.accepted.versionId}`)
          if (!version) {
            danglingRefs.push({
              projectId: pid,
              digest: clip.accepted.digest,
              resourceId: clip.accepted.resourceId,
              versionId: clip.accepted.versionId,
              kind: 'clip.accepted',
              reason: 'version-missing',
            })
          } else if (version.digest !== clip.accepted.digest) {
            danglingRefs.push({
              projectId: pid,
              digest: clip.accepted.digest,
              resourceId: clip.accepted.resourceId,
              versionId: clip.accepted.versionId,
              kind: 'clip.accepted',
              reason: 'digest-mismatch',
            })
          } else if (!this.mediaStore.blobExists(pid, version.digest)) {
            danglingRefs.push({
              projectId: pid,
              digest: version.digest,
              resourceId: version.resourceId,
              versionId: version.id,
              kind: 'clip.accepted',
              reason: 'blob-missing',
            })
          }
        }
        for (const ref of clip.references) {
          const version = versionMap.get(`${ref.resourceId}\u0000${ref.versionId}`)
          if (!version) continue
          if (version.digest !== ref.digest) {
            danglingRefs.push({
              projectId: pid,
              digest: ref.digest,
              resourceId: ref.resourceId,
              versionId: ref.versionId,
              kind: 'clip.reference',
              reason: 'digest-mismatch',
            })
          } else if (!this.mediaStore.blobExists(pid, version.digest)) {
            danglingRefs.push({
              projectId: pid,
              digest: version.digest,
              resourceId: version.resourceId,
              versionId: version.id,
              kind: 'clip.reference',
              reason: 'blob-missing',
            })
          }
        }
      }
      for (const candidate of this.listCandidates(pid)) {
        const version = versionMap.get(`${candidate.ref.resourceId}\u0000${candidate.ref.versionId}`)
        if (!version || version.digest !== candidate.ref.digest) {
          danglingRefs.push({
            projectId: pid,
            digest: candidate.ref.digest,
            resourceId: candidate.ref.resourceId,
            versionId: candidate.ref.versionId,
            kind: 'candidate.ref',
            reason: 'version-mismatch',
          })
        } else if (!this.mediaStore.blobExists(pid, version.digest)) {
          danglingRefs.push({
            projectId: pid,
            digest: version.digest,
            resourceId: version.resourceId,
            versionId: version.id,
            kind: 'candidate.ref',
            reason: 'blob-missing',
          })
        }
      }
      const protectedForProject = this.collectProtectedDigests(pid)
      for (const blob of this.mediaStore.listBlobs(pid)) {
        if (!protectedForProject.has(blob.digest)) {
          orphanBlobs.push({ projectId: pid, digest: blob.digest })
        }
      }
    }
    return {
      ok: missingBlobs.length === 0 && danglingRefs.length === 0,
      missingBlobs,
      danglingRefs,
      orphanBlobs,
    }
  }

  createRollbackCopy(destDir: string): T.RollbackCopyResult {
    const dbPath = join(destDir, 'host.db')
    const mediaRoot = join(destDir, 'media')
    mkdirSync(destDir, { recursive: true })
    if (existsSync(dbPath)) rmSync(dbPath, { force: true })
    const escaped = dbPath.replaceAll("'", "''")
    this.db.exec(`VACUUM INTO '${escaped}'`)
    this.mediaStore.copyAll(mediaRoot)
    return { dbPath, mediaRoot }
  }

  // ------------------------------------------------------------- conversations

  private conversationRow(projectId: string, id: string): RawConversation | undefined {
    return this.db
      .prepare('SELECT * FROM conversations WHERE project_id = ? AND id = ?')
      .get(projectId, id) as RawConversation | undefined
  }

  private mapConversation(row: RawConversation): T.ConversationRow {
    return {
      projectId: row.project_id,
      id: row.id,
      title: row.title,
      predecessorId: row.predecessor_id,
      readonly: row.readonly === 1,
      createdSeq: row.created_seq,
      createdAt: row.created_at,
      closedAt: row.closed_at,
    }
  }

  private nextConversationId(projectId: string): string {
    for (;;) {
      const candidate = `conv-${this.nextCounter('conversation')}`
      if (!this.conversationRow(projectId, candidate)) return candidate
    }
  }

  createConversation(projectId: string, input: T.CreateConversationInput = {}): T.ConversationRow {
    const project = this.mapProjectRecord(this.requireProject(projectId))
    if (input.id !== undefined) assertId(input.id, 'conversation')
    return this.tx(() => {
      const id = input.id ?? this.nextConversationId(projectId)
      if (this.conversationRow(projectId, id)) {
        throw new HostDbError('BAD_REQUEST', `conversation ${id} already exists`, {
          object: `conversation:${id}`,
        })
      }
      const timestamp = this.nowIso()
      this.db
        .prepare(
          `INSERT INTO conversations (project_id, id, title, predecessor_id, readonly, created_seq, created_at)
           VALUES (?, ?, ?, NULL, 0, ?, ?)`,
        )
        .run(projectId, id, input.title ?? '', project.rev, timestamp)
      const row = this.conversationRow(projectId, id)
      if (!row) throw new HostDbError('INVALID_STATE', 'conversation insert failed', { object: 'conversation' })
      return this.mapConversation(row)
    })
  }

  getConversation(projectId: string, id: string): T.ConversationRow | null {
    const row = this.conversationRow(projectId, id)
    return row ? this.mapConversation(row) : null
  }

  listConversations(projectId: string): T.ConversationRow[] {
    this.requireProject(projectId)
    const rows = this.db
      .prepare('SELECT * FROM conversations WHERE project_id = ? ORDER BY created_seq ASC, rowid ASC')
      .all(projectId) as unknown as RawConversation[]
    return rows.map((row) => this.mapConversation(row))
  }

  appendMessage(
    projectId: string,
    conversationId: string,
    input: T.AppendMessageInput,
  ): T.MessageRow {
    const project = this.mapProjectRecord(this.requireProject(projectId))
    if (input.role !== 'user' && input.role !== 'assistant') {
      throw new HostDbError('INVALID_SCHEMA', 'invalid message role', { object: 'message.role' })
    }
    if (typeof input.text !== 'string') {
      throw new HostDbError('INVALID_SCHEMA', 'message text must be a string', {
        object: 'message.text',
      })
    }
    return this.tx(() => {
      const conversation = this.conversationRow(projectId, conversationId)
      if (!conversation) {
        throw new HostDbError('NOT_FOUND', `conversation ${conversationId} not found`, {
          object: `conversation:${conversationId}`,
        })
      }
      if (conversation.readonly === 1) {
        throw new HostDbError('LOCKED', 'conversation is read-only; create a successor', {
          object: `conversation:${conversationId}`,
          recovery: 'create-successor-conversation',
        })
      }
      if (input.clientId !== undefined) {
        assertNonEmpty(input.clientId, 'clientId')
        const existing = this.db
          .prepare(
            `SELECT * FROM messages WHERE project_id = ? AND conversation_id = ? AND client_id = ?`,
          )
          .get(projectId, conversationId, input.clientId) as RawMessage | undefined
        if (existing) return this.mapMessage(existing)
      }
      const id = input.id ?? `msg-${this.nextCounter('message')}`
      assertId(id, 'message')
      const timestamp = this.nowIso()
      this.db
        .prepare(
          `INSERT INTO messages (project_id, conversation_id, id, role, text, client_id, created_seq, created_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?)`,
        )
        .run(
          projectId,
          conversationId,
          id,
          input.role,
          input.text,
          input.clientId ?? null,
          project.rev,
          timestamp,
        )
      const row = this.db
        .prepare('SELECT * FROM messages WHERE project_id = ? AND conversation_id = ? AND id = ?')
        .get(projectId, conversationId, id) as RawMessage | undefined
      if (!row) throw new HostDbError('INVALID_STATE', 'message insert failed', { object: 'message' })
      return this.mapMessage(row)
    })
  }

  private mapMessage(row: RawMessage): T.MessageRow {
    return {
      projectId: row.project_id,
      conversationId: row.conversation_id,
      id: row.id,
      role: row.role,
      text: row.text,
      clientId: row.client_id,
      createdSeq: row.created_seq,
      createdAt: row.created_at,
    }
  }

  listMessages(projectId: string, conversationId: string): T.MessageRow[] {
    this.requireProject(projectId)
    if (!this.conversationRow(projectId, conversationId)) {
      throw new HostDbError('NOT_FOUND', `conversation ${conversationId} not found`, {
        object: `conversation:${conversationId}`,
      })
    }
    const rows = this.db
      .prepare(
        'SELECT * FROM messages WHERE project_id = ? AND conversation_id = ? ORDER BY rowid ASC',
      )
      .all(projectId, conversationId) as unknown as RawMessage[]
    return rows.map((row) => this.mapMessage(row))
  }

  closeConversation(projectId: string, conversationId: string): T.ConversationRow {
    this.requireProject(projectId)
    return this.tx(() => {
      const conversation = this.conversationRow(projectId, conversationId)
      if (!conversation) {
        throw new HostDbError('NOT_FOUND', `conversation ${conversationId} not found`, {
          object: `conversation:${conversationId}`,
        })
      }
      if (conversation.readonly !== 1) {
        this.db
          .prepare(
            `UPDATE conversations SET readonly = 1, closed_at = ? WHERE project_id = ? AND id = ?`,
          )
          .run(this.nowIso(), projectId, conversationId)
      }
      const updated = this.conversationRow(projectId, conversationId)
      if (!updated) {
        throw new HostDbError('INVALID_STATE', 'conversation update failed', { object: 'conversation' })
      }
      return this.mapConversation(updated)
    })
  }

  createSuccessorConversation(projectId: string, conversationId: string): T.ConversationRow {
    const project = this.mapProjectRecord(this.requireProject(projectId))
    return this.tx(() => {
      const predecessor = this.conversationRow(projectId, conversationId)
      if (!predecessor) {
        throw new HostDbError('NOT_FOUND', `conversation ${conversationId} not found`, {
          object: `conversation:${conversationId}`,
        })
      }
      const id = this.nextConversationId(projectId)
      const timestamp = this.nowIso()
      this.db
        .prepare(
          `INSERT INTO conversations (project_id, id, title, predecessor_id, readonly, created_seq, created_at)
           VALUES (?, ?, '', ?, 0, ?, ?)`,
        )
        .run(projectId, id, conversationId, project.rev, timestamp)
      const row = this.conversationRow(projectId, id)
      if (!row) throw new HostDbError('INVALID_STATE', 'conversation insert failed', { object: 'conversation' })
      return this.mapConversation(row)
    })
  }

  // ----------------------------------------------------------------- drafts

  saveDraft(projectId: string, input: T.SaveDraftInput): T.DraftRow {
    const project = this.mapProjectRecord(this.requireProject(projectId))
    assertNonEmpty(input.kind, 'kind')
    if (!Array.isArray(input.scope) || input.scope.some((item) => typeof item !== 'string')) {
      throw new HostDbError('INVALID_SCHEMA', 'draft scope must be a string array', {
        object: 'draft.scope',
      })
    }
    const id = input.id ?? `draft-${this.nextCounter('draft')}`
    assertId(id, 'draft')
    const payload = canonicalJson(input.payload)
    return this.tx(() => {
      const timestamp = this.nowIso()
      this.db
        .prepare(
          `INSERT INTO drafts (project_id, id, kind, scope, payload, created_seq, updated_at)
           VALUES (?, ?, ?, ?, ?, ?, ?)
           ON CONFLICT(project_id, id) DO UPDATE SET
             kind = excluded.kind,
             scope = excluded.scope,
             payload = excluded.payload,
             updated_at = excluded.updated_at`,
        )
        .run(projectId, id, input.kind, canonicalJson(input.scope), payload, project.rev, timestamp)
      const row = this.draftRow(projectId, id)
      if (!row) throw new HostDbError('INVALID_STATE', 'draft insert failed', { object: 'draft' })
      return this.mapDraft(row)
    })
  }

  private draftRow(projectId: string, id: string): RawDraft | undefined {
    return this.db
      .prepare('SELECT * FROM drafts WHERE project_id = ? AND id = ?')
      .get(projectId, id) as RawDraft | undefined
  }

  private mapDraft(row: RawDraft): T.DraftRow {
    return {
      projectId: row.project_id,
      id: row.id,
      kind: row.kind,
      scope: parseJson<string[]>(row.scope),
      payload: parseJson<JsonValue>(row.payload),
      createdSeq: row.created_seq,
      updatedAt: row.updated_at,
    }
  }

  getDraft(projectId: string, id: string): T.DraftRow | null {
    const row = this.draftRow(projectId, id)
    return row ? this.mapDraft(row) : null
  }

  deleteDraft(projectId: string, id: string): boolean {
    const result = this.db
      .prepare('DELETE FROM drafts WHERE project_id = ? AND id = ?')
      .run(projectId, id)
    return result.changes > 0
  }

  // ----------------------------------------------------------- checks / experiences

  recordCheck(projectId: string, input: T.RecordCheckInput): T.CheckRow {
    const project = this.mapProjectRecord(this.requireProject(projectId))
    assertNonEmpty(input.targetKind, 'targetKind')
    assertNonEmpty(input.targetId, 'targetId')
    assertNonEmpty(input.ruleId, 'ruleId')
    assertNonEmpty(input.ruleVersion, 'ruleVersion')
    if (input.status !== 'pass' && input.status !== 'fail' && input.status !== 'unknown') {
      throw new HostDbError('INVALID_SCHEMA', 'invalid check status', { object: 'check.status' })
    }
    if (input.candidateId !== undefined) {
      const candidate = this.candidateRow(projectId, input.candidateId)
      if (!candidate) {
        throw new HostDbError('NOT_FOUND', `candidate ${input.candidateId} not found`, {
          object: `candidate:${input.candidateId}`,
        })
      }
    }
    const id = input.id ?? `check-${this.nextCounter('check')}`
    assertId(id, 'check')
    return this.tx(() => {
      const timestamp = this.nowIso()
      this.db
        .prepare(
          `INSERT INTO checks (project_id, id, candidate_id, target_kind, target_id, rule_id,
             rule_version, status, metrics, evidence, created_seq, created_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)`,
        )
        .run(
          projectId,
          id,
          input.candidateId ?? null,
          input.targetKind,
          input.targetId,
          input.ruleId,
          input.ruleVersion,
          input.status,
          canonicalJson(input.metrics ?? {}),
          canonicalJson(input.evidence ?? {}),
          project.rev,
          timestamp,
        )
      const row = this.checkRow(projectId, id)
      if (!row) throw new HostDbError('INVALID_STATE', 'check insert failed', { object: 'check' })
      return this.mapCheck(row)
    })
  }

  private checkRow(projectId: string, id: string): RawCheck | undefined {
    return this.db
      .prepare('SELECT * FROM checks WHERE project_id = ? AND id = ?')
      .get(projectId, id) as RawCheck | undefined
  }

  private mapCheck(row: RawCheck): T.CheckRow {
    return {
      projectId: row.project_id,
      id: row.id,
      candidateId: row.candidate_id,
      targetKind: row.target_kind,
      targetId: row.target_id,
      ruleId: row.rule_id,
      ruleVersion: row.rule_version,
      status: row.status,
      metrics: parseJson<JsonValue>(row.metrics),
      evidence: parseJson<JsonValue>(row.evidence),
      createdSeq: row.created_seq,
      createdAt: row.created_at,
    }
  }

  getCheck(projectId: string, id: string): T.CheckRow | null {
    const row = this.checkRow(projectId, id)
    return row ? this.mapCheck(row) : null
  }

  listChecks(projectId: string): T.CheckRow[] {
    this.requireProject(projectId)
    const rows = this.db
      .prepare('SELECT * FROM checks WHERE project_id = ? ORDER BY created_seq ASC, rowid ASC')
      .all(projectId) as unknown as RawCheck[]
    return rows.map((row) => this.mapCheck(row))
  }

  recordExperience(projectId: string, input: T.RecordExperienceInput): T.ExperienceRow {
    const project = this.mapProjectRecord(this.requireProject(projectId))
    assertNonEmpty(input.scene, 'scene')
    assertNonEmpty(input.candidateId, 'candidateId')
    assertNonEmpty(input.checkId, 'checkId')
    const candidate = this.candidateRow(projectId, input.candidateId)
    if (!candidate) {
      throw new HostDbError('NOT_FOUND', `candidate ${input.candidateId} not found`, {
        object: `candidate:${input.candidateId}`,
      })
    }
    if (candidate.status !== 'accepted') {
      throw new HostDbError('BAD_REQUEST', 'experience requires an accepted candidate', {
        object: `candidate:${input.candidateId}`,
      })
    }
    const check = this.checkRow(projectId, input.checkId)
    if (!check) {
      throw new HostDbError('NOT_FOUND', `check ${input.checkId} not found`, {
        object: `check:${input.checkId}`,
      })
    }
    if (check.status !== 'pass') {
      throw new HostDbError('BAD_REQUEST', 'experience requires a passing check', {
        object: `check:${input.checkId}`,
      })
    }
    if (check.candidate_id !== null && check.candidate_id !== input.candidateId) {
      throw new HostDbError('BAD_REQUEST', 'check belongs to a different candidate', {
        object: `check:${input.checkId}`,
      })
    }
    const id = input.id ?? `exp-${this.nextCounter('experience')}`
    assertId(id, 'experience')
    return this.tx(() => {
      const timestamp = this.nowIso()
      this.db
        .prepare(
          `INSERT INTO experiences (project_id, id, scene, candidate_id, check_id, recipe_digest,
             approved, evidence, created_seq, created_at)
           VALUES (?, ?, ?, ?, ?, ?, 0, ?, ?, ?)`,
        )
        .run(
          projectId,
          id,
          input.scene,
          input.candidateId,
          input.checkId,
          input.recipeDigest ?? null,
          canonicalJson(input.evidence ?? {}),
          project.rev,
          timestamp,
        )
      const row = this.experienceRow(projectId, id)
      if (!row) throw new HostDbError('INVALID_STATE', 'experience insert failed', { object: 'experience' })
      return this.mapExperience(row)
    })
  }

  activateExperience(projectId: string, id: string): T.ExperienceRow {
    this.requireProject(projectId)
    return this.tx(() => {
      const row = this.experienceRow(projectId, id)
      if (!row) {
        throw new HostDbError('NOT_FOUND', `experience ${id} not found`, {
          object: `experience:${id}`,
        })
      }
      const candidate = this.candidateRow(projectId, row.candidate_id)
      const check = this.checkRow(projectId, row.check_id)
      if (!candidate || candidate.status !== 'accepted') {
        throw new HostDbError('BAD_REQUEST', 'experience candidate is not accepted', {
          object: `experience:${id}`,
        })
      }
      if (!check || check.status !== 'pass') {
        throw new HostDbError('BAD_REQUEST', 'experience check is not passing', {
          object: `experience:${id}`,
        })
      }
      this.db
        .prepare('UPDATE experiences SET approved = 1, approved_at = ? WHERE project_id = ? AND id = ?')
        .run(this.nowIso(), projectId, id)
      const updated = this.experienceRow(projectId, id)
      if (!updated) {
        throw new HostDbError('INVALID_STATE', 'experience update failed', { object: 'experience' })
      }
      return this.mapExperience(updated)
    })
  }

  private experienceRow(projectId: string, id: string): RawExperience | undefined {
    return this.db
      .prepare('SELECT * FROM experiences WHERE project_id = ? AND id = ?')
      .get(projectId, id) as RawExperience | undefined
  }

  private mapExperience(row: RawExperience): T.ExperienceRow {
    return {
      projectId: row.project_id,
      id: row.id,
      scene: row.scene,
      candidateId: row.candidate_id,
      checkId: row.check_id,
      recipeDigest: row.recipe_digest,
      approved: row.approved === 1,
      evidence: parseJson<JsonValue>(row.evidence),
      createdSeq: row.created_seq,
      createdAt: row.created_at,
      approvedAt: row.approved_at,
    }
  }

  listExperiences(projectId: string, options: T.ListExperiencesOptions = {}): T.ExperienceRow[] {
    this.requireProject(projectId)
    const rows = options.activeOnly
      ? (this.db
          .prepare(
            'SELECT * FROM experiences WHERE project_id = ? AND approved = 1 ORDER BY created_seq ASC, rowid ASC',
          )
          .all(projectId) as unknown as RawExperience[])
      : (this.db
          .prepare('SELECT * FROM experiences WHERE project_id = ? ORDER BY created_seq ASC, rowid ASC')
          .all(projectId) as unknown as RawExperience[])
    return rows.map((row) => this.mapExperience(row))
  }

  // ------------------------------------------------------------------ getters

  private clipRow(projectId: string, id: string): RawClip | undefined {
    return this.db
      .prepare('SELECT * FROM clips WHERE project_id = ? AND id = ?')
      .get(projectId, id) as RawClip | undefined
  }

  private mapClip(row: RawClip): T.ClipRow {
    const accepted =
      row.accepted_resource_id !== null &&
      row.accepted_version_id !== null &&
      row.accepted_digest !== null
        ? {
            resourceId: row.accepted_resource_id,
            versionId: row.accepted_version_id,
            digest: row.accepted_digest,
          }
        : null
    return {
      projectId: row.project_id,
      id: row.id,
      trackId: row.track_id,
      role: row.role,
      span: { start: row.span_start, end: row.span_end },
      sourceIn: row.source_in,
      intent: row.intent,
      constraints: parseJson<string[]>(row.constraints),
      transforms: parseJson<JsonObject>(row.transforms),
      locked: row.locked === 1,
      references: parseJson<Ref[]>(row.references_json),
      accepted,
      updatedRev: row.updated_rev,
      acceptedRev: row.accepted_rev,
    }
  }

  getClip(projectId: string, id: string): T.ClipRow | null {
    const row = this.clipRow(projectId, id)
    return row ? this.mapClip(row) : null
  }

  listClips(projectId: string): T.ClipRow[] {
    const rows = this.db
      .prepare('SELECT * FROM clips WHERE project_id = ? ORDER BY rowid ASC')
      .all(projectId) as unknown as RawClip[]
    return rows.map((row) => this.mapClip(row))
  }

  listTracks(projectId: string): T.TrackRow[] {
    const rows = this.db
      .prepare('SELECT * FROM tracks WHERE project_id = ? ORDER BY rowid ASC')
      .all(projectId) as Array<{
      project_id: string
      id: string
      role: T.TrackRow['role']
      created_seq: number
    }>
    return rows.map((row) => ({
      projectId: row.project_id,
      id: row.id,
      role: row.role,
      createdSeq: row.created_seq,
    }))
  }

  private taskRow(projectId: string, id: string): RawTask | undefined {
    return this.db
      .prepare('SELECT * FROM tasks WHERE project_id = ? AND id = ?')
      .get(projectId, id) as RawTask | undefined
  }

  private mapTask(row: RawTask): T.TaskRow {
    return {
      projectId: row.project_id,
      id: row.id,
      planRev: row.plan_rev,
      dagIndex: row.dag_index,
      definitionId: row.definition_id,
      version: row.version,
      dependsOn: parseJson<string[]>(row.depends_on),
      targets: parseJson<string[]>(row.targets),
      capabilityId: row.capability_id,
      inputs: parseJson<Ref[]>(row.inputs),
      checks: parseJson<string[]>(row.checks),
      effect: row.effect,
      status: row.status,
      attemptIntent: row.attempt_intent,
      updatedSeq: row.updated_seq,
    }
  }

  getTask(projectId: string, id: string): T.TaskRow | null {
    const row = this.taskRow(projectId, id)
    return row ? this.mapTask(row) : null
  }

  listTasks(projectId: string): T.TaskRow[] {
    const rows = this.db
      .prepare('SELECT * FROM tasks WHERE project_id = ? ORDER BY plan_rev ASC, dag_index ASC')
      .all(projectId) as unknown as RawTask[]
    return rows.map((row) => this.mapTask(row))
  }

  private planRow(projectId: string, planRev: number): RawPlan | undefined {
    return this.db
      .prepare('SELECT * FROM plans WHERE project_id = ? AND plan_rev = ?')
      .get(projectId, planRev) as RawPlan | undefined
  }

  private mapPlan(row: RawPlan): T.PlanRow {
    return {
      projectId: row.project_id,
      planRev: row.plan_rev,
      digest: row.digest,
      plan: parseJson<Plan>(row.body),
      status: row.status,
      createdSeq: row.created_seq,
      confirmedSeq: row.confirmed_seq,
    }
  }

  getPlan(projectId: string, planRev: number): T.PlanRow | null {
    const row = this.planRow(projectId, planRev)
    return row ? this.mapPlan(row) : null
  }

  listPlans(projectId: string): T.PlanRow[] {
    const rows = this.db
      .prepare('SELECT * FROM plans WHERE project_id = ? ORDER BY plan_rev ASC')
      .all(projectId) as unknown as RawPlan[]
    return rows.map((row) => this.mapPlan(row))
  }

  private factRow(projectId: string, field: string): RawFact | undefined {
    return this.db
      .prepare('SELECT * FROM facts WHERE project_id = ? AND field = ?')
      .get(projectId, field) as RawFact | undefined
  }

  getFact(projectId: string, field: string): T.FactRow | null {
    const row = this.factRow(projectId, field)
    if (!row) return null
    return {
      projectId: row.project_id,
      field: row.field,
      value: parseJson<FactValue>(row.value_json),
      updatedSeq: row.updated_seq,
    }
  }

  listFacts(projectId: string): T.FactRow[] {
    const rows = this.db
      .prepare('SELECT * FROM facts WHERE project_id = ? ORDER BY field ASC')
      .all(projectId) as unknown as RawFact[]
    return rows.map((row) => ({
      projectId: row.project_id,
      field: row.field,
      value: parseJson<FactValue>(row.value_json),
      updatedSeq: row.updated_seq,
    }))
  }

  listLinks(projectId: string): T.LinkRow[] {
    const rows = this.db
      .prepare('SELECT * FROM links WHERE project_id = ? ORDER BY from_id, to_id, kind')
      .all(projectId) as unknown as RawLink[]
    return rows.map((row) => ({
      projectId: row.project_id,
      from: row.from_id,
      to: row.to_id,
      kind: row.kind,
      field: row.field,
      span:
        row.span_start !== null && row.span_end !== null
          ? { start: row.span_start, end: row.span_end }
          : null,
      hard: row.hard === 1,
    }))
  }

  private candidateRow(projectId: string, id: string): RawCandidate | undefined {
    return this.db
      .prepare('SELECT * FROM candidates WHERE project_id = ? AND id = ?')
      .get(projectId, id) as RawCandidate | undefined
  }

  private mapCandidate(row: RawCandidate): T.CandidateRow {
    return {
      projectId: row.project_id,
      id: row.id,
      taskId: row.task_id,
      runId: row.run_id,
      baseRev: row.base_rev,
      inputDigest: row.input_digest,
      planDigest: row.plan_digest,
      targetIds: parseJson<string[]>(row.target_ids),
      ref: { resourceId: row.resource_id, versionId: row.version_id, digest: row.digest },
      status: row.status,
      rejectReason: row.reject_reason,
      createdSeq: row.created_seq,
      acceptedSeq: row.accepted_seq,
      createdAt: row.created_at,
    }
  }

  getCandidate(projectId: string, id: string): T.CandidateRow | null {
    const row = this.candidateRow(projectId, id)
    return row ? this.mapCandidate(row) : null
  }

  listCandidates(projectId: string): T.CandidateRow[] {
    const rows = this.db
      .prepare('SELECT * FROM candidates WHERE project_id = ? ORDER BY created_seq ASC, rowid ASC')
      .all(projectId) as unknown as RawCandidate[]
    return rows.map((row) => this.mapCandidate(row))
  }

  private mapRun(row: RawRun): T.RunRow {
    return {
      projectId: row.project_id,
      id: row.id,
      taskId: row.task_id,
      attempt: row.attempt,
      attemptIntent: row.attempt_intent,
      effectKey: row.effect_key,
      planRev: row.plan_rev,
      planDigest: row.plan_digest,
      dagIndex: row.dag_index,
      baseRev: row.base_rev,
      inputDigest: row.input_digest,
      sessionId: row.session_id,
      status: row.status,
      leaseOwner: row.lease_owner,
      leaseExpiresAt: row.lease_expires_at,
      providerRequestId: row.provider_request_id,
      result: row.result === null ? null : parseJson<JsonValue>(row.result),
      error: row.error,
      billedUnits: row.billed_units,
      costMinor: row.cost_minor,
      currency: row.currency,
      createdSeq: row.created_seq,
      createdAt: row.created_at,
      startedAt: row.started_at,
      finishedAt: row.finished_at,
    }
  }

  getRun(projectId: string, id: string): T.RunRow | null {
    const row = this.db
      .prepare('SELECT * FROM runs WHERE project_id = ? AND id = ?')
      .get(projectId, id) as RawRun | undefined
    return row ? this.mapRun(row) : null
  }

  listRuns(projectId: string): T.RunRow[] {
    const rows = this.db
      .prepare('SELECT * FROM runs WHERE project_id = ? ORDER BY created_seq ASC, rowid ASC')
      .all(projectId) as unknown as RawRun[]
    return rows.map((row) => this.mapRun(row))
  }

  private mapOutbox(row: RawOutbox): T.OutboxRow {
    return {
      effectKey: row.effect_key,
      projectId: row.project_id,
      taskId: row.task_id,
      runId: row.run_id,
      kind: row.kind,
      status: row.status,
      payload: parseJson<JsonValue>(row.payload),
      leaseOwner: row.lease_owner,
      leaseExpiresAt: row.lease_expires_at,
      attemptCount: row.attempt_count,
      dispatchedAt: row.dispatched_at,
      providerRequestId: row.provider_request_id,
      result: row.result === null ? null : parseJson<JsonValue>(row.result),
      error: row.error,
      createdSeq: row.created_seq,
      createdAt: row.created_at,
      updatedAt: row.updated_at,
    }
  }

  getOutbox(projectId: string, effectKey: string): T.OutboxRow | null {
    const row = this.db
      .prepare('SELECT * FROM outbox WHERE project_id = ? AND effect_key = ?')
      .get(projectId, effectKey) as RawOutbox | undefined
    return row ? this.mapOutbox(row) : null
  }

  listOutbox(projectId: string): T.OutboxRow[] {
    const rows = this.db
      .prepare('SELECT * FROM outbox WHERE project_id = ? ORDER BY created_seq ASC, rowid ASC')
      .all(projectId) as unknown as RawOutbox[]
    return rows.map((row) => this.mapOutbox(row))
  }

  private mapVersion(row: RawVersion): T.VersionRow {
    return {
      projectId: row.project_id,
      resourceId: row.resource_id,
      id: row.id,
      digest: row.digest,
      contentType: row.content_type,
      byteLength: row.byte_length,
      sourceKind: row.source_kind,
      sourceRef: row.source_ref,
      createdSeq: row.created_seq,
      createdAt: row.created_at,
    }
  }

  listVersions(projectId: string): T.VersionRow[] {
    const rows = this.db
      .prepare('SELECT * FROM versions WHERE project_id = ? ORDER BY rowid ASC')
      .all(projectId) as unknown as RawVersion[]
    return rows.map((row) => this.mapVersion(row))
  }

  listResources(projectId: string): T.ResourceRow[] {
    const rows = this.db
      .prepare('SELECT * FROM resources WHERE project_id = ? ORDER BY rowid ASC')
      .all(projectId) as unknown as RawResource[]
    return rows.map((row) => ({
      projectId: row.project_id,
      id: row.id,
      kind: row.kind,
      createdSeq: row.created_seq,
      createdAt: row.created_at,
    }))
  }

  listUsage(projectId: string): T.UsageRow[] {
    const rows = this.db
      .prepare('SELECT * FROM usage_ledger WHERE project_id = ? ORDER BY recorded_at ASC, rowid ASC')
      .all(projectId) as unknown as RawUsage[]
    return rows.map((row) => ({
      projectId: row.project_id,
      effectKey: row.effect_key,
      runId: row.run_id,
      units: row.units,
      costMinor: row.cost_minor,
      currency: row.currency,
      outcome: row.outcome,
      recordedAt: row.recorded_at,
    }))
  }

  totalBilled(projectId: string): T.BillingTotal {
    const row = this.db
      .prepare(
        `SELECT COALESCE(SUM(units), 0) AS units, COALESCE(SUM(cost_minor), 0) AS cost_minor,
           COUNT(*) AS entries FROM usage_ledger WHERE project_id = ?`,
      )
      .get(projectId) as { units: number; cost_minor: number; entries: number }
    return { units: row.units, costMinor: row.cost_minor, entries: row.entries }
  }
}

export function openHostDb(options: OpenHostDbOptions): HostDb {
  return new HostDb(options)
}
