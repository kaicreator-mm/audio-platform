/// <reference path="../../../scripts/deps/de-ui.d.ts" />
/**
 * MixStudio Elements adapters.
 *
 * This package maps MixStudio's task/elements projections onto the locked
 * @kaicreator/de-* public entries. Decisions stay inside DE; this module only
 * adapts field names, enforces project/task scope, read-only phases and event
 * round-trips, and never persists or creates tasks on its own.
 */
import { analyzeDag } from '@kaicreator/de-core/dag'
import { draftController, draftJournal } from '@kaicreator/de-core/draft'
import { canonical, graphIndex } from '@kaicreator/de-core/graph'
import { isForbiddenInheritKey, prefillValues, reduceProposal } from '@kaicreator/de-core/proposal'
import { planRoutes } from '@kaicreator/de-core/router'
import { bindTask, selectionIndex } from '@kaicreator/de-core/task-dag'
import { planMemory } from '@kaicreator/de-core/task-memory'
import { guardTransition } from '@kaicreator/de-core/task-policy'
import { templateDigest, validateTemplate } from '@kaicreator/de-core/task-template'
import { assessData } from '@kaicreator/de-data/task-view'
import { mountForm } from '@kaicreator/de-ui/form'
import { mountMessages, messageStore } from '@kaicreator/de-ui/messages'
import { mountProgress } from '@kaicreator/de-ui/progress'
import { mountReview, mountTaskDag } from '@kaicreator/de-ui/task-dag'

import type { DagAnalysis } from '@kaicreator/de-core/dag'
import type {
  DraftController,
  DraftControllerState,
  DraftJournal,
  DraftSlotState,
} from '@kaicreator/de-core/draft'
import type { GraphReference, GraphV1 } from '@kaicreator/de-core/graph'
import type { ProposalIssue, ProposalReduction } from '@kaicreator/de-core/proposal'
import type { RoutePlan } from '@kaicreator/de-core/router'
import type { MemoryPlan } from '@kaicreator/de-core/task-memory'
import type {
  TransitionEvent,
  TransitionInstance,
} from '@kaicreator/de-core/task-policy'
import type { RequiredRef, TemplateValidation } from '@kaicreator/de-core/task-template'
import type { DataAssessment, DataGap, DataProposal } from '@kaicreator/de-data/task-view'
import type { FormHandle } from '@kaicreator/de-ui/form'
import type {
  ChatMessage,
  MessagesChannel,
  MessagesOptions,
  MessagesView,
  OutgoingMessage,
} from '@kaicreator/de-ui/messages'
import type { ProgressHandle } from '@kaicreator/de-ui/progress'
import type { TaskDagHandle } from '@kaicreator/de-ui/task-dag'

export type { ChatMessage, OutgoingMessage }

export class ElementsError extends Error {
  readonly code: string

  constructor(code: string, message: string) {
    super(message)
    this.name = 'ElementsError'
    this.code = code
  }
}

export type TaskPhase =
  | 'active'
  | 'waitingUser'
  | 'waitingExternal'
  | 'waitingPrerequisite'
  | 'failedRecoverable'
  | 'completed'
  | 'cancelled'

export const TERMINAL_PHASES: readonly TaskPhase[] = ['completed', 'cancelled']

export function isTerminalPhase(phase: string): boolean {
  return phase === 'completed' || phase === 'cancelled'
}

function clone<T>(value: T): T {
  return structuredClone(value)
}

function isId(value: unknown): value is string {
  return (
    typeof value === 'string' &&
    value.trim().length > 0 &&
    value.length <= 256 &&
    value !== '__proto__' &&
    value !== 'prototype' &&
    value !== 'constructor'
  )
}

function requireId(value: unknown, label: string): string {
  if (!isId(value)) throw new ElementsError('SHAPE', `invalid ${label}`)
  return value
}

export interface TaskSnapshot {
  taskId: string
  projectId: string
  definitionId: string
  definitionVersion: string
  revision: number
  phase: TaskPhase
  state?: string
  attempts?: number
  attempt?: number
  retryCount?: number
  runRef?: string
  lastRunRef?: string
  deadlineAt?: number
  waitingUntil?: number
  waitingSince?: number
  allowedOps: readonly string[]
  contextVersion: string
  values: Record<string, unknown>
  title?: string
  nodeId?: string
  dependsOn?: readonly string[]
  derivedFrom?: {
    taskId: string
    revision: number
    fields?: readonly string[]
    values?: Record<string, unknown>
  }
  resultRef?: string | null
}

export interface TaskScopeInput {
  projectId: string
  tasks: readonly TaskSnapshot[]
  definitions?: readonly string[]
}

export interface TaskScope {
  readonly projectId: string
  readonly definitions: readonly string[]
  listTasks(): TaskSnapshot[]
  readTask(taskId: string): TaskSnapshot
  hasTask(taskId: string): boolean
}

/**
 * A host-supplied, project-scoped view of task snapshots. A mixed snapshot may
 * be passed in, but reads outside the authenticated project fail closed.
 */
export function createTaskScope(input: TaskScopeInput): TaskScope {
  const projectId = requireId(input.projectId, 'projectId')
  const all = new Map<string, TaskSnapshot>()
  for (const raw of input.tasks) {
    const task = clone(raw)
    if (!isId(task.taskId)) throw new ElementsError('SHAPE', 'invalid taskId')
    if (!isId(task.projectId)) throw new ElementsError('SHAPE', 'invalid task projectId')
    if (all.has(task.taskId)) throw new ElementsError('SHAPE', `duplicate task ${task.taskId}`)
    all.set(task.taskId, task)
  }
  const current = [...all.values()].filter((task) => task.projectId === projectId)
  const definitions = [...new Set(input.definitions ?? current.map((task) => task.definitionId))]
  for (const definition of definitions) requireId(definition, 'definitionId')
  return {
    projectId,
    definitions: Object.freeze(definitions),
    listTasks() {
      return [...all.values()]
        .filter((task) => task.projectId === projectId)
        .map((task) => clone(task))
    },
    readTask(taskId: string) {
      if (typeof taskId !== 'string' || !all.has(taskId)) {
        throw new ElementsError('NOT_FOUND', `unknown task ${String(taskId)}`)
      }
      const task = all.get(taskId)
      if (task === undefined || task.projectId !== projectId) {
        throw new ElementsError('DENIED', `task ${taskId} is outside project ${projectId}`)
      }
      return clone(task)
    },
    hasTask(taskId: string) {
      if (typeof taskId !== 'string') return false
      const task = all.get(taskId)
      return task !== undefined && task.projectId === projectId
    },
  }
}

/* ------------------------------------------------------------------ */
/* de-core/router · planRoutes                                         */
/* ------------------------------------------------------------------ */

export type TaskRouteOp =
  | 'answer'
  | 'continue'
  | 'resume'
  | 'update'
  | 'new'
  | 'follow'
  | 'read'
  | 'relation'
  | 'replan'
  | 'unknown'

export type TargetResolution =
  | 'EXPLICIT_CURRENT'
  | 'EXPLICIT_TARGET'
  | 'MATCHED_TARGET'
  | 'NO_MATCH'
  | 'AMBIGUOUS'
  | 'UNKNOWN'
  | 'INCOMPATIBLE'
  | 'NONE'

export interface TaskRouteSegment {
  key: string
  op: TaskRouteOp
  start?: number
  end?: number
  actionRef?: string
  targetTaskIds?: readonly string[]
  resolution?: TargetResolution
  definitionId?: string
  patchRef?: string
  evidenceRefs?: readonly string[]
}

export interface TaskRouteRequest {
  messageId: string
  origin: string
  text: string
  currentTaskId?: string
  segments: readonly TaskRouteSegment[]
}

export interface TaskRouteResult {
  projectId: string
  plan: RoutePlan
}

/** Maps MixStudio route segments onto de-core/router planRoutes for the scoped project only. */
export function planTaskRoutes(scope: TaskScope, request: TaskRouteRequest): TaskRouteResult {
  const tasks = scope.listTasks()
  let currentId: string | undefined
  if (request.currentTaskId !== undefined) {
    currentId = scope.readTask(request.currentTaskId).taskId
  }
  const parts = request.segments.map((segment) => {
    const part: Record<string, unknown> = {
      key: segment.key,
      op: segment.op,
      ids: segment.targetTaskIds !== undefined ? [...segment.targetTaskIds] : [],
      evidenceRefs: segment.evidenceRefs !== undefined ? [...segment.evidenceRefs] : [],
    }
    if (segment.start !== undefined && segment.end !== undefined) {
      part.span = [segment.start, segment.end]
    }
    if (segment.actionRef !== undefined) part.actionRef = segment.actionRef
    if (segment.resolution !== undefined) part.targetResolution = segment.resolution
    if (segment.definitionId !== undefined) part.definitionRef = segment.definitionId
    if (segment.patchRef !== undefined) part.patchRef = segment.patchRef
    return part
  })
  const input: Record<string, unknown> = {
    v: 1,
    messageId: request.messageId,
    origin: request.origin,
    text: request.text,
    visible: tasks.map((task) => ({
      id: task.taskId,
      revision: task.revision,
      phase: task.phase,
      allowedOps: [...task.allowedOps],
    })),
    definitions: [...scope.definitions],
    parts,
  }
  if (currentId !== undefined) input.currentId = currentId
  return { projectId: scope.projectId, plan: clone(planRoutes(input)) }
}

/* ------------------------------------------------------------------ */
/* de-core/task-policy · guardTransition                               */
/* ------------------------------------------------------------------ */

export interface TaskTransitionEvent {
  kind: string
  expectedRevision: number
  runRef?: string
  evidenceRefs?: readonly string[]
}

export interface TaskTransitionRequest {
  taskId: string
  event: TaskTransitionEvent
  template: Record<string, unknown>
  evidence?: unknown
  now: number
}

export type TaskTransitionDecision = {
  allowed: boolean
  reason: string
  nextPhase?: TaskPhase
  expectedRevision: number
}

/** Guards a business transition for a real task ID; terminal phases fail CLOSED. */
export function guardTaskTransition(
  scope: TaskScope,
  request: TaskTransitionRequest,
): TaskTransitionDecision {
  const task = scope.readTask(request.taskId)
  const instance: TransitionInstance = {
    taskId: task.taskId,
    revision: task.revision,
    phase: task.phase,
    state: task.state ?? task.phase,
  }
  if (task.attempts !== undefined) instance.attempts = task.attempts
  if (task.attempt !== undefined) instance.attempt = task.attempt
  if (task.retryCount !== undefined) instance.retryCount = task.retryCount
  if (task.runRef !== undefined) instance.runRef = task.runRef
  if (task.lastRunRef !== undefined) instance.lastRunRef = task.lastRunRef
  if (task.deadlineAt !== undefined) instance.deadlineAt = task.deadlineAt
  if (task.waitingUntil !== undefined) instance.waitingUntil = task.waitingUntil
  if (task.waitingSince !== undefined) instance.waitingSince = task.waitingSince
  const event: TransitionEvent = {
    kind: request.event.kind,
    taskId: task.taskId,
    expectedRevision: request.event.expectedRevision,
  }
  if (request.event.runRef !== undefined) event.runRef = request.event.runRef
  if (request.event.evidenceRefs !== undefined) {
    event.evidenceRefs = [...request.event.evidenceRefs]
  }
  return guardTransition({
    instance,
    event,
    template: request.template,
    now: request.now,
    ...(request.evidence !== undefined ? { evidence: request.evidence } : {}),
  }) as unknown as TaskTransitionDecision
}

/* ------------------------------------------------------------------ */
/* de-core/task-template · validateTemplate                            */
/* ------------------------------------------------------------------ */

export interface TaskTemplateRequest {
  template: Record<string, unknown>
  catalog?: unknown
  bindings?: unknown
  fixtures?: unknown
}

export interface TaskTemplateValidation {
  valid: boolean
  issues: TemplateValidation['issues']
  requiredRefs: RequiredRef[]
}

export function digestTaskTemplate(template: Record<string, unknown>): string {
  return templateDigest(template)
}

export function validateTaskTemplate(request: TaskTemplateRequest): TaskTemplateValidation {
  const args: Record<string, unknown> = { template: request.template }
  if (request.catalog !== undefined) args.catalog = request.catalog
  if (request.bindings !== undefined) args.bindings = request.bindings
  if (request.fixtures !== undefined) args.fixtures = request.fixtures
  return clone(validateTemplate(args))
}

/* ------------------------------------------------------------------ */
/* de-core/proposal · reduceProposal / prefillValues                   */
/* ------------------------------------------------------------------ */

export interface TaskProposal {
  id: string
  revision: number
  definitionRef: unknown
  schemaVersion: string
  source: { messageId: string; key: string }
  values: Record<string, unknown>
  fieldSources: Record<string, string>
  expiresAt: number
  status: string
  contextVersion: string
  derivedFrom?: {
    taskId: string
    revision: number
    fields?: string[]
    values?: Record<string, unknown>
  }
  review?: Record<string, unknown>
  receipts?: unknown[]
  confirmation?: Record<string, unknown>
  [key: string]: unknown
}

export interface TaskProposalEvent {
  kind: 'edit' | 'defer' | 'resume' | 'preview' | 'confirm' | 'cancel'
  expectedRevision: number
  requestId: string
  patch?: Record<string, unknown>
  reviewRef?: string
  fieldSources?: Record<string, string>
}

export interface TaskProposalPolicy {
  schema?: unknown
  template?: unknown
  fields?: unknown
  inherit?: {
    allowed?: readonly string[]
    fields?: readonly string[]
    whitelist?: readonly string[]
  }
}

export interface TaskProposalResult {
  next: TaskProposal
  issues: ProposalIssue[]
  createIntent?: Record<string, unknown>
}

export interface TaskProposalInput {
  proposal: TaskProposal | Record<string, unknown>
  event: TaskProposalEvent | Record<string, unknown>
  now: number
  policy: TaskProposalPolicy | Record<string, unknown>
}

/**
 * Applies one proposal event through de-core/proposal. Confirmation only emits
 * a createIntent; persistent task creation remains a host transaction.
 */
export function applyTaskProposal(input: TaskProposalInput): TaskProposalResult {
  const reduced: ProposalReduction = reduceProposal({
    proposal: input.proposal,
    event: input.event,
    now: input.now,
    policy: input.policy,
  })
  const result: TaskProposalResult = {
    next: clone(reduced.next) as TaskProposal,
    issues: clone(reduced.issues),
  }
  if (reduced.createIntent !== undefined) result.createIntent = clone(reduced.createIntent)
  return result
}

export interface TaskPrefillInput {
  schema?: unknown
  policy?: TaskProposalPolicy | Record<string, unknown>
  user?: Record<string, unknown>
  inherited?: Record<string, unknown>
  defaults?: Record<string, unknown>
}

export interface TaskPrefillResult {
  values: Record<string, unknown>
  fieldSources: Record<string, string>
  issues: ProposalIssue[]
}

export function prefillTaskProposal(input: TaskPrefillInput): TaskPrefillResult {
  const args: Record<string, unknown> = {}
  if (input.schema !== undefined) args.schema = input.schema
  if (input.policy !== undefined) args.policy = input.policy
  if (input.user !== undefined) args.user = input.user
  if (input.inherited !== undefined) args.inherited = input.inherited
  if (input.defaults !== undefined) args.defaults = input.defaults
  return clone(prefillValues(args))
}

export interface DerivedTaskProposalRequest {
  id: string
  revision?: number
  definitionRef: { definitionId: string; version: string } | string
  schemaVersion: string
  source: { messageId: string; key: string }
  sourceTaskId: string
  contextVersion: string
  expiresAt: number
  schema?: unknown
  policy: TaskProposalPolicy
  user?: Record<string, unknown>
  defaults?: Record<string, unknown>
}

export interface DerivedTaskProposalResult {
  proposal: TaskProposal
  issues: ProposalIssue[]
}

/**
 * Builds a continuation proposal from a historical task. Only explicitly
 * whitelisted, non-authorization fields are inherited; inherited secrets,
 * execution flags or grants are reported as INHERIT_FORBIDDEN and dropped.
 */
export function createDerivedTaskProposal(
  scope: TaskScope,
  request: DerivedTaskProposalRequest,
): DerivedTaskProposalResult {
  const sourceTask = scope.readTask(request.sourceTaskId)
  const allowed =
    request.policy.inherit?.allowed ??
    request.policy.inherit?.fields ??
    request.policy.inherit?.whitelist ??
    []
  const prefill = prefillTaskProposal({
    ...(request.schema !== undefined ? { schema: request.schema } : {}),
    policy: request.policy,
    ...(request.user !== undefined ? { user: request.user } : {}),
    inherited: sourceTask.values,
    ...(request.defaults !== undefined ? { defaults: request.defaults } : {}),
  })
  const issues = [...prefill.issues]
  const forbiddenPaths = new Set(
    issues.filter((issue) => issue.code === 'INHERIT_FORBIDDEN').map((issue) => issue.path),
  )
  for (const field of allowed) {
    if (isForbiddenInheritKey(field) && !forbiddenPaths.has(field)) {
      forbiddenPaths.add(field)
      issues.push({ path: field, code: 'INHERIT_FORBIDDEN' })
    }
  }
  const safeFields = allowed.filter((field) => !forbiddenPaths.has(field))
  const inheritedFields = safeFields.filter(
    (field) =>
      Object.hasOwn(prefill.values, field) && prefill.fieldSources[field] === 'inherited',
  )
  const inheritedValues: Record<string, unknown> = {}
  for (const field of inheritedFields) inheritedValues[field] = prefill.values[field]
  const proposal: TaskProposal = {
    id: request.id,
    revision: request.revision ?? 0,
    definitionRef: clone(request.definitionRef),
    schemaVersion: request.schemaVersion,
    source: clone(request.source),
    values: prefill.values,
    fieldSources: prefill.fieldSources,
    expiresAt: request.expiresAt,
    status: 'draft',
    contextVersion: request.contextVersion,
    derivedFrom: {
      taskId: sourceTask.taskId,
      revision: sourceTask.revision,
      fields: inheritedFields,
      values: inheritedValues,
    },
  }
  return { proposal, issues }
}

/* ------------------------------------------------------------------ */
/* de-core/task-memory · planMemory                                    */
/* ------------------------------------------------------------------ */

export interface TaskMemoryRequest {
  records: readonly Record<string, unknown>[]
  revokedRefs?: readonly unknown[]
  query?: string | Record<string, unknown>
  now: number
  budget: number
  reserved?: number
  turns?: readonly { user: string; assistant: string; cost: number }[]
}

/** Plans router memory within the current project scope and live task set. */
export function planTaskMemory(scope: TaskScope, request: TaskMemoryRequest): MemoryPlan {
  // Live task snapshots always come from the authoritative project scope; caller-supplied
  // liveTasks values are never trusted or merged.
  const liveTasks = scope.listTasks().map((task) => ({
    taskId: task.taskId,
    revision: task.revision,
    phase: task.phase,
  }))
  let query: Record<string, unknown>
  if (typeof request.query === 'string') {
    query = { text: request.query, scope: scope.projectId }
  } else if (request.query === undefined) {
    query = { text: '', scope: scope.projectId }
  } else {
    const requested = clone(request.query)
    delete requested.readableScopes
    query = { ...requested, scope: scope.projectId }
  }
  if (typeof query.taskId === 'string') {
    scope.readTask(query.taskId)
  }
  const args: Record<string, unknown> = {
    records: request.records,
    revokedRefs: request.revokedRefs !== undefined ? [...request.revokedRefs] : [],
    query,
    liveTasks,
    now: request.now,
    budget: request.budget,
    reserved: request.reserved ?? 0,
    turns: request.turns !== undefined ? [...request.turns] : [],
  }
  return clone(planMemory(args))
}

/* ------------------------------------------------------------------ */
/* de-data/task-view · assessData                                      */
/* ------------------------------------------------------------------ */

export interface TaskDataRequest {
  taskId: string
  requirements: readonly Record<string, unknown>[]
  contracts?: readonly Record<string, unknown>[] | Record<string, Record<string, unknown>>
  facts: readonly Record<string, unknown>[]
  invalidRefs?: readonly unknown[]
  now: number
  existingProposals?: readonly unknown[]
  existingWork?: readonly unknown[]
}

interface EnumConstraint {
  field: string
  allowed: readonly unknown[]
}

interface ContractEnumEntry {
  id: string
  version: unknown
  constraints: EnumConstraint[]
}

function isPlainRecord(value: unknown): value is Record<string, unknown> {
  return (
    value !== null &&
    typeof value === 'object' &&
    !Array.isArray(value) &&
    Object.getPrototypeOf(value) === Object.prototype
  )
}

function scopeMatchesProject(scopeValue: unknown, projectId: string): boolean {
  if (scopeValue === undefined) return true
  if (typeof scopeValue === 'string') return scopeValue === projectId
  if (isPlainRecord(scopeValue)) {
    // Mirrors de-data contractVisible/factVisible: record scopes are visible when either
    // scope.scope or scope.id equals the project scope; conflicting fields still follow OR.
    return scopeValue.scope === projectId || scopeValue.id === projectId
  }
  throw new ElementsError('SHAPE', 'record scope must be a string or a plain scope object')
}

function factContractRef(rawFact: Record<string, unknown>): { id: string; version?: unknown } | null {
  const raw = rawFact.contractRef ?? rawFact.contract ?? rawFact.contractId
  if (typeof raw === 'string') {
    const at = raw.lastIndexOf('@')
    if (at > 0 && at < raw.length - 1) return { id: raw.slice(0, at), version: raw.slice(at + 1) }
    return { id: raw }
  }
  if (isPlainRecord(raw)) {
    const id = raw.id ?? raw.contractId
    if (typeof id !== 'string') return null
    const version = raw.version ?? raw.contractVersion
    return version === undefined ? { id } : { id, version }
  }
  return null
}

function sanitizeContract(
  raw: unknown,
  projectId: string,
): { contract: unknown; constraints: EnumConstraint[] } {
  if (!isPlainRecord(raw)) return { contract: clone(raw), constraints: [] }
  const contract = clone(raw)
  const constraints: EnumConstraint[] = []
  const schema = contract.schema
  const enforce = scopeMatchesProject(contract.scope, projectId)
  if (isPlainRecord(schema) && isPlainRecord(schema.properties)) {
    for (const [field, property] of Object.entries(schema.properties)) {
      if (!isPlainRecord(property) || !Object.hasOwn(property, 'enum')) continue
      const allowed = property.enum
      if (
        !Array.isArray(allowed) ||
        allowed.length === 0 ||
        allowed.length > 256 ||
        new Set(allowed).size !== allowed.length
      ) {
        throw new ElementsError('SHAPE', `contract enum for ${field} is invalid`)
      }
      if (enforce) constraints.push({ field, allowed: [...allowed] })
      delete property.enum
    }
  }
  return { contract, constraints }
}

export type TaskDataGap = DataGap
export type TaskDataProposal = DataProposal
export type TaskDataAssessment = DataAssessment

/**
 * Projects the task data view for a real task revision, filtered to its project.
 * Caller-readable scopes are never forwarded. Because the locked de-data package
 * rejects enum schemas (undefined check in checkSchemaStructure), the adapter
 * extracts top-level enum constraints from visible contracts, marks violating
 * facts invalid through DE invalidRefs, and sends DE an enum-free schema clone.
 */
export function assessTaskData(scope: TaskScope, request: TaskDataRequest): TaskDataAssessment {
  const task = scope.readTask(request.taskId)
  const scopeRecord: Record<string, unknown> = {
    scope: scope.projectId,
    taskId: task.taskId,
    revision: task.revision,
  }
  if (request.existingProposals !== undefined) {
    scopeRecord.existingProposals = [...request.existingProposals]
  }
  if (request.existingWork !== undefined) {
    scopeRecord.existingWork = [...request.existingWork]
  }
  const contractEntries: ContractEnumEntry[] = []
  let contracts: unknown
  if (request.contracts !== undefined) {
    if (Array.isArray(request.contracts)) {
      contracts = request.contracts.map((raw) => {
        const sanitized = sanitizeContract(raw, scope.projectId)
        if (
          isPlainRecord(sanitized.contract) &&
          typeof sanitized.contract.id === 'string' &&
          sanitized.constraints.length > 0
        ) {
          contractEntries.push({
            id: sanitized.contract.id,
            version: sanitized.contract.version,
            constraints: sanitized.constraints,
          })
        }
        return sanitized.contract
      })
    } else {
      const entries: Array<[string, unknown]> = []
      for (const [key, raw] of Object.entries(request.contracts)) {
        const sanitized = sanitizeContract(raw, scope.projectId)
        if (
          isPlainRecord(sanitized.contract) &&
          typeof sanitized.contract.id === 'string' &&
          sanitized.constraints.length > 0
        ) {
          contractEntries.push({
            id: sanitized.contract.id,
            version: sanitized.contract.version,
            constraints: sanitized.constraints,
          })
        }
        entries.push([key, sanitized.contract])
      }
      contracts = Object.fromEntries(entries)
    }
  }
  const invalidRefs: unknown[] =
    request.invalidRefs !== undefined ? [...request.invalidRefs] : []
  const seenEnumInvalid = new Set<string>()
  for (const rawFact of request.facts) {
    if (!isPlainRecord(rawFact)) continue
    if (!scopeMatchesProject(rawFact.scope, scope.projectId)) continue
    if (typeof rawFact.id !== 'string') continue
    const ref = factContractRef(rawFact)
    const value = rawFact.value
    if (!isPlainRecord(value)) continue
    const candidateEntries =
      ref === null
        ? contractEntries
        : contractEntries.filter(
            (entry) =>
              entry.id === ref.id &&
              (ref.version === undefined ||
                entry.version === undefined ||
                String(entry.version) === String(ref.version)),
          )
    for (const entry of candidateEntries) {
      for (const constraint of entry.constraints) {
        if (!Object.hasOwn(value, constraint.field)) continue
        if (constraint.allowed.some((candidate) => candidate === value[constraint.field])) {
          continue
        }
        const key = `${rawFact.id}@${String(rawFact.version)}`
        if (seenEnumInvalid.has(key)) continue
        seenEnumInvalid.add(key)
        invalidRefs.push({ id: rawFact.id, version: rawFact.version })
      }
    }
  }
  const args: Record<string, unknown> = {
    requirements: request.requirements,
    facts: request.facts,
    invalidRefs,
    now: request.now,
    scope: scopeRecord,
  }
  if (contracts !== undefined) args.contracts = contracts
  return clone(assessData(args))
}

/* ------------------------------------------------------------------ */
/* de-ui/history (messageStore)                                        */
/* ------------------------------------------------------------------ */

export interface TaskHistoryOptions {
  after?: number
}

export interface TaskHistory {
  readonly taskId: string
  readonly projectId: string
  readonly readOnly: boolean
  merge(batch: readonly ChatMessage[]): ChatMessage[]
  cursor(): number
  messages(): ChatMessage[]
}

/** Message history window keyed by the real task ID (task conversation). */
export function createTaskHistory(
  scope: TaskScope,
  taskId: string,
  options: TaskHistoryOptions = {},
): TaskHistory {
  const task = scope.readTask(taskId)
  const store = messageStore(
    task.taskId,
    options.after !== undefined ? { after: options.after } : {},
  )
  return {
    taskId: task.taskId,
    projectId: scope.projectId,
    readOnly: isTerminalPhase(task.phase),
    merge(batch) {
      return store.merge(clone([...batch]))
    },
    cursor: () => store.cursor(),
    messages: () => store.messages(),
  }
}

/* ------------------------------------------------------------------ */
/* de-ui/messages · mountMessages                                      */
/* ------------------------------------------------------------------ */

export interface TaskSendContext {
  projectId: string
  taskId: string
  taskRevision: number
}

export type TaskSend = (message: OutgoingMessage, context: TaskSendContext) => void | Promise<void>

export interface TaskChatOptions {
  scope: TaskScope
  taskId: string
  selfId: string
  title?: string
  messages?: readonly ChatMessage[]
  after?: number
  send?: TaskSend
  subscribe?: (listener: (batch: ChatMessage[]) => unknown) => () => void
}

export interface TaskChatHandle {
  readonly taskId: string
  readonly projectId: string
  readonly readOnly: boolean
  update(batch: ChatMessage[]): boolean
  isDirty(): boolean
  hasText(): boolean
  cursor(): number
  send(message: OutgoingMessage): Promise<void>
  destroy(): void
}

/**
 * Mounts the real de-ui/messages component for one task conversation. Completed
 * and cancelled tasks mount read-only: no composer, locked cards, no transport.
 */
export function mountTaskChat(host: HTMLElement, options: TaskChatOptions): TaskChatHandle {
  const task = options.scope.readTask(options.taskId)
  const readOnly = isTerminalPhase(task.phase)
  const context: TaskSendContext = {
    projectId: options.scope.projectId,
    taskId: task.taskId,
    taskRevision: task.revision,
  }
  const hostSend = options.send
  const hostSubscribe = options.subscribe
  let channel: MessagesChannel | undefined
  if (!readOnly && (hostSend !== undefined || hostSubscribe !== undefined)) {
    const bridge: {
      send?: (message: OutgoingMessage) => Promise<void>
      subscribe?: (listener: (batch: ChatMessage[]) => unknown) => () => void
    } = {}
    if (hostSend !== undefined) {
      bridge.send = async (message: OutgoingMessage): Promise<void> => {
        if (message.conversationId !== task.taskId) {
          throw new ElementsError('SCOPE', 'outgoing message does not belong to this task')
        }
        await hostSend(message, context)
      }
    }
    if (hostSubscribe !== undefined) {
      bridge.subscribe = (listener) => hostSubscribe(listener)
    }
    // A subscribe-only channel has no send: mountMessages renders no composer and locks cards.
    channel = bridge as unknown as MessagesChannel
  }
  const messagesOptions: MessagesOptions = {
    conversationId: task.taskId,
    selfId: options.selfId,
    messages: [...(options.messages ?? [])],
    ...(options.title !== undefined ? { title: options.title } : {}),
    ...(options.after !== undefined ? { after: options.after } : {}),
    ...(channel !== undefined ? { channel } : {}),
  }
  const view: MessagesView = mountMessages(host, messagesOptions)
  return {
    taskId: task.taskId,
    projectId: options.scope.projectId,
    readOnly,
    update: (batch) => view.update(batch),
    isDirty: () => view.isDirty(),
    hasText: () => view.hasText(),
    cursor: () => view.cursor(),
    async send(message) {
      if (readOnly) throw new ElementsError('READ_ONLY', `task ${task.taskId} is terminal`)
      const sendMessage = channel?.send
      if (sendMessage === undefined) {
        throw new ElementsError('NO_TRANSPORT', 'chat has no writable transport')
      }
      await sendMessage.call(channel, message)
    },
    destroy: () => view.destroy(),
  }
}

/* ------------------------------------------------------------------ */
/* de-ui/form · mountForm                                              */
/* ------------------------------------------------------------------ */

export interface TaskFormField {
  name: string
  label?: string
  type: 'integer' | 'number' | 'string' | 'boolean'
  required?: boolean
  nullable?: boolean
  min?: number
  max?: number
  enum?: readonly (string | number | boolean)[]
  value?: string | number | boolean | null
}

export interface TaskFormSubmitContext {
  projectId: string
  taskId: string
  taskRevision: number
}

export interface TaskFormOptions {
  scope: TaskScope
  taskId: string
  title?: string
  fields: readonly TaskFormField[]
  onSubmit?: (
    values: Record<string, unknown>,
    context: TaskFormSubmitContext,
  ) => void | Promise<void>
}

export interface TaskFormHandle {
  readonly taskId: string
  readonly projectId: string
  readonly readOnly: boolean
  readValues(): Record<string, unknown>
  isDirty(): boolean
  lock(): void
  destroy(): void
}

/** Mounts a real de-ui/form form for a task; terminal tasks mount locked. */
export function mountTaskForm(host: HTMLElement, options: TaskFormOptions): TaskFormHandle {
  const task = options.scope.readTask(options.taskId)
  const readOnly = isTerminalPhase(task.phase)
  const hostSubmit = options.onSubmit
  const submit =
    readOnly || hostSubmit === undefined
      ? undefined
      : async (values: Record<string, unknown>): Promise<void> => {
          await hostSubmit(values, {
            projectId: options.scope.projectId,
            taskId: task.taskId,
            taskRevision: task.revision,
          })
        }
  const formOptions: Record<string, unknown> = {
    fields: options.fields.map((field) => clone(field)),
  }
  if (options.title !== undefined) formOptions.title = options.title
  if (submit !== undefined) formOptions.onSubmit = submit
  const handle: FormHandle = mountForm(host, formOptions)
  return {
    taskId: task.taskId,
    projectId: options.scope.projectId,
    readOnly,
    readValues: () => handle.readValues(),
    isDirty: () => handle.isDirty(),
    lock: () => handle.lock(),
    destroy: () => handle.destroy(),
  }
}

/* ------------------------------------------------------------------ */
/* de-ui/progress · mountProgress                                      */
/* ------------------------------------------------------------------ */

export interface TaskProgressSnapshot {
  label: string
  status: 'running' | 'completed' | 'failed' | 'cancelled'
  value?: number
}

export interface TaskProgressOptions {
  scope: TaskScope
  taskId: string
  runId: string
  subscribe?: (id: string, emit: (snapshot: TaskProgressSnapshot) => void) => () => void
  cancel?: (id: string) => void | Promise<void>
  onFailure?: (id: string) => void
}

export interface TaskProgressHandle {
  readonly taskId: string
  readonly projectId: string
  readonly readOnly: boolean
  update(id: string, snapshot: TaskProgressSnapshot): void
  cancel(id: string): Promise<void>
  destroy(): void
}

/** Mounts real de-ui/progress for one run bound to a task. */
export function mountTaskProgress(
  host: HTMLElement,
  options: TaskProgressOptions,
): TaskProgressHandle {
  const task = options.scope.readTask(options.taskId)
  const readOnly = isTerminalPhase(task.phase)
  const hostSubscribe = options.subscribe
  const hostCancel = options.cancel
  const progressOptions: Record<string, unknown> = {}
  if (options.onFailure !== undefined) progressOptions.onFailure = options.onFailure
  if (hostSubscribe !== undefined) {
    progressOptions.subscribe = (
      id: string,
      emit: (snapshot: TaskProgressSnapshot) => void,
    ): (() => void) => hostSubscribe(id, (snapshot) => emit(snapshot))
  }
  if (!readOnly && hostCancel !== undefined) {
    progressOptions.cancel = async (id: string): Promise<void> => {
      const current = options.scope.readTask(task.taskId)
      if (isTerminalPhase(current.phase)) {
        throw new ElementsError('READ_ONLY', `task ${task.taskId} is terminal`)
      }
      await hostCancel(id)
    }
  }
  const control: ProgressHandle = mountProgress(host, progressOptions)
  const requireRun = (id: string): void => {
    if (id !== options.runId) throw new ElementsError('RUN', `unknown run ${id}`)
  }
  return {
    taskId: task.taskId,
    projectId: options.scope.projectId,
    readOnly,
    update(id, snapshot) {
      requireRun(id)
      if (readOnly && snapshot.status === 'running') {
        throw new ElementsError('READ_ONLY', `task ${task.taskId} is terminal`)
      }
      control.update(id, snapshot as unknown as Record<string, unknown>)
    },
    async cancel(id) {
      requireRun(id)
      if (readOnly) throw new ElementsError('READ_ONLY', `task ${task.taskId} is terminal`)
      if (hostCancel === undefined) {
        throw new ElementsError('NO_TRANSPORT', 'no cancel handler configured')
      }
      const current = options.scope.readTask(task.taskId)
      if (isTerminalPhase(current.phase)) {
        throw new ElementsError('READ_ONLY', `task ${task.taskId} is terminal`)
      }
      await hostCancel(id)
    },
    destroy: () => control.destroy(),
  }
}

/* ------------------------------------------------------------------ */
/* de-core/graph + dag + task-dag · task graph binding/selection       */
/* ------------------------------------------------------------------ */

export interface TaskGraphOptions {
  graphId?: string
  revision?: string
  host?: string
  title?: string
  mode?: string
  taskIds?: readonly string[]
  online?: boolean
  current?: boolean
  selection?: unknown
}

export type TaskSelection = TaskSelectionShape

interface TaskSelectionShape {
  ref: GraphReference
  nodeId: string
  projection: string
  portId?: string
  [key: string]: unknown
}

export interface BuiltTaskGraph {
  graph: GraphV1
  analysis: DagAnalysis
  model: Record<string, unknown>
  bindings: Map<string, Record<string, unknown>>
  locators: Map<string, TaskSelection>
  taskByNode: Map<string, string>
  nodeByTask: Map<string, string>
  decodeSelection(value: unknown): TaskSelection
  selection: TaskSelection | null
}

// Deterministic browser-safe 64-bit FNV-1a content digest over DE canonical JSON.
function fnv1a64Hex(text: string): string {
  let hash = 0xcbf29ce484222325n
  for (let index = 0; index < text.length; index += 1) {
    hash ^= BigInt(text.charCodeAt(index))
    hash = BigInt.asUintN(64, hash * 0x100000001b3n)
  }
  return hash.toString(16).padStart(16, '0')
}

function taskGraphContentDigest(
  ref: GraphReference,
  tasks: readonly TaskSnapshot[],
  nodeByTask: Map<string, string>,
): string {
  const content = {
    ref: {
      host: ref.host,
      scope: ref.scope,
      graphId: ref.graphId,
      revision: ref.revision,
    },
    tasks: tasks.map((task) => ({
      taskId: task.taskId,
      projectId: task.projectId,
      definitionId: task.definitionId,
      definitionVersion: task.definitionVersion,
      revision: task.revision,
      phase: task.phase,
      state: task.state ?? null,
      allowedOps: [...task.allowedOps],
      contextVersion: task.contextVersion,
      values: task.values,
      title: task.title ?? null,
      nodeId: nodeByTask.get(task.taskId) ?? null,
      dependsOn: [...(task.dependsOn ?? [])],
      derivedFrom: task.derivedFrom ?? null,
      resultRef: task.resultRef ?? null,
      attempts: task.attempts ?? null,
      attempt: task.attempt ?? null,
      retryCount: task.retryCount ?? null,
      runRef: task.runRef ?? null,
      lastRunRef: task.lastRunRef ?? null,
      deadlineAt: task.deadlineAt ?? null,
      waitingUntil: task.waitingUntil ?? null,
      waitingSince: task.waitingSince ?? null,
    })),
  }
  return `tasks:${fnv1a64Hex(canonical(content))}`
}

/**
 * Builds a graph.v1 from real tasks, validates it through de-core/graph and
 * de-core/dag, binds every DAG node through bindTask, and creates the strict
 * selection decoder from selectionIndex.
 */
export function createTaskGraph(scope: TaskScope, options: TaskGraphOptions = {}): BuiltTaskGraph {
  const projectId = scope.projectId
  const ref: GraphReference = {
    host: options.host ?? 'mixstudio',
    scope: projectId,
    graphId: options.graphId ?? 'task-dag',
    revision: options.revision ?? '1',
  }
  const tasks =
    options.taskIds !== undefined
      ? options.taskIds.map((taskId) => scope.readTask(taskId))
      : scope.listTasks()
  const nodeByTask = new Map<string, string>()
  const taskByNode = new Map<string, string>()
  const taskSnapshots = new Map<string, TaskSnapshot>()
  const nodes: GraphV1['nodes'] = []
  for (const task of tasks) {
    const nodeId = task.nodeId ?? `node:${task.taskId}`
    if (nodeByTask.has(task.taskId) || taskByNode.has(nodeId)) {
      throw new ElementsError('SHAPE', `duplicate task node ${nodeId}`)
    }
    nodeByTask.set(task.taskId, nodeId)
    taskByNode.set(nodeId, task.taskId)
    taskSnapshots.set(nodeId, task)
    nodes.push({
      id: nodeId,
      label: task.title ?? task.taskId,
      ports: [
        { id: 'in', direction: 'in', typeRef: 'task', many: true },
        { id: 'out', direction: 'out', typeRef: 'task', many: true },
      ],
    })
  }
  const edges: GraphV1['edges'] = []
  const edgeIds = new Set<string>()
  for (const task of tasks) {
    const nodeId = nodeByTask.get(task.taskId)
    if (nodeId === undefined) throw new ElementsError('SHAPE', `missing node for ${task.taskId}`)
    const seenDependencies = new Set<string>()
    for (const dependency of task.dependsOn ?? []) {
      if (seenDependencies.has(dependency)) {
        throw new ElementsError('SHAPE', `duplicate dependency ${dependency}`)
      }
      seenDependencies.add(dependency)
      // dependsOn references task IDs only; DAG node positions are never accepted.
      const fromNode = nodeByTask.get(dependency)
      if (fromNode === undefined) {
        scope.readTask(dependency)
        throw new ElementsError(
          'DEPENDENCY',
          `dependency ${dependency} is not part of the task graph`,
        )
      }
      const edgeId = `edge:${fromNode}->${nodeId}`
      if (edgeIds.has(edgeId)) throw new ElementsError('SHAPE', `duplicate edge ${edgeId}`)
      edgeIds.add(edgeId)
      edges.push({
        id: edgeId,
        kind: 'control',
        from: { node: fromNode },
        to: { node: nodeId },
      })
    }
  }
  const graphInput: GraphV1 = {
    schema: 'graph.v1',
    ref,
    sourceDigest: taskGraphContentDigest(ref, tasks, nodeByTask),
    nodes,
    edges,
  }
  const indexed = graphIndex(graphInput)
  const graph = indexed.graph
  const analysis = analyzeDag(graph)
  const bindings = new Map<string, Record<string, unknown>>()
  for (const [nodeId, taskId] of taskByNode) {
    const task = taskSnapshots.get(nodeId)
    if (task === undefined) throw new ElementsError('SHAPE', `missing task snapshot ${taskId}`)
    const binding = {
      ref: graph.ref,
      nodeId,
      externalTaskRef: task.taskId,
      contextVersion: task.contextVersion,
      definition: { id: task.definitionId, version: task.definitionVersion },
      instanceId: task.taskId,
    }
    const state = {
      id: task.taskId,
      definitionId: task.definitionId,
      version: task.definitionVersion,
      contextVersion: task.contextVersion,
      nodeId,
    }
    const validated = bindTask(graph, binding, state, clone(binding))
    bindings.set(nodeId, validated)
  }
  const locators = new Map<string, TaskSelection>()
  for (const nodeId of taskByNode.keys()) {
    locators.set(nodeId, { ref: graph.ref, nodeId, projection: 'source' })
  }
  const decodeSelection = selectionIndex(graph, [...locators.values()]) as unknown as (value: unknown) => TaskSelection
  const selected =
    options.selection !== undefined && options.selection !== null
      ? decodeSelection(options.selection)
      : null
  const model: Record<string, unknown> = {
    graph,
    ...analysis,
    complete: true,
    current: options.current ?? true,
    online: options.online ?? true,
    mode: options.mode ?? '设计',
    title: options.title ?? '任务依赖',
    selection: selected,
    locators,
    status: new Map(),
  }
  return {
    graph,
    analysis,
    model,
    bindings,
    locators,
    taskByNode,
    nodeByTask,
    decodeSelection,
    selection: selected,
  }
}

/* ------------------------------------------------------------------ */
/* de-ui/task-dag · mountTaskDag                                       */
/* ------------------------------------------------------------------ */

export interface TaskBoardIntent {
  kind: string
  taskId: string
  selection: TaskSelection
}

export interface TaskBoardOptions extends TaskGraphOptions {
  scope: TaskScope
  chat?: boolean
  onSelect?: (
    selection: TaskSelection,
    context: { projectId: string; taskId: string },
  ) => void
  onIntent?: (intent: TaskBoardIntent, context: { projectId: string }) => void
  onDeselect?: (context: { projectId: string; taskId: string }) => void
}

export interface TaskBoardHandle {
  readonly built: BuiltTaskGraph
  readonly model: Record<string, unknown>
  update(patch: Record<string, unknown>): void
  updateSelection(value: unknown): void
  destroy(): void
}

/** Mounts the real de-ui/task-dag board; selection and intents are events only. */
export function mountTaskBoard(host: HTMLElement, options: TaskBoardOptions): TaskBoardHandle {
  const built = createTaskGraph(options.scope, options)
  const model: Record<string, unknown> = { ...built.model, chat: options.chat === true }
  let refresh: (() => void) | undefined
  const resolveTaskId = (selection: TaskSelection): string => {
    const taskId = built.taskByNode.get(selection.nodeId)
    if (taskId === undefined) throw new ElementsError('TARGET', 'selection has no bound task')
    return taskId
  }
  const deselect = (): void => {
    const previous = model.selection as TaskSelection | null
    const previousTaskId =
      previous !== null && typeof previous === 'object' && typeof previous.nodeId === 'string'
        ? built.taskByNode.get(previous.nodeId)
        : undefined
    model.selection = null
    built.selection = null
    refresh?.()
    if (previousTaskId !== undefined) {
      options.onDeselect?.({ projectId: options.scope.projectId, taskId: previousTaskId })
    }
  }
  const events: Record<string, unknown> = {
    select(selection: unknown) {
      if (selection === null || selection === undefined) {
        deselect()
        return
      }
      const validated = built.decodeSelection(selection)
      const taskId = resolveTaskId(validated)
      model.selection = validated
      built.selection = validated
      refresh?.()
      options.onSelect?.(validated, { projectId: options.scope.projectId, taskId })
    },
    leave() {
      return true
    },
    intent(intent: unknown) {
      if (intent === null || typeof intent !== 'object') {
        throw new ElementsError('SHAPE', 'invalid board intent')
      }
      const record = intent as { kind?: unknown; selection?: unknown }
      if (typeof record.kind !== 'string') {
        throw new ElementsError('SHAPE', 'invalid board intent kind')
      }
      const selection = built.decodeSelection(record.selection)
      const taskId = resolveTaskId(selection)
      options.onIntent?.(
        { kind: record.kind, taskId, selection },
        { projectId: options.scope.projectId },
      )
    },
  }
  const dag: TaskDagHandle = mountTaskDag(host, model, events)
  refresh = () => dag.update(model)
  return {
    built,
    model,
    update(patch) {
      Object.assign(model, patch)
      dag.update(model)
    },
    updateSelection(value) {
      if (value === null) {
        deselect()
        return
      }
      const validated = built.decodeSelection(value)
      model.selection = validated
      built.selection = validated
      dag.update(model)
    },
    destroy() {
      dag.destroy()
    },
  }
}

/* ------------------------------------------------------------------ */
/* de-ui/task-dag · mountReview                                        */
/* ------------------------------------------------------------------ */

export interface TaskReviewIntent {
  kind: 'confirm' | 'preview' | 'reject'
  reviewId: string
  indices: number[]
}

export interface TaskReviewDiff {
  changes: ReadonlyArray<Record<string, unknown>>
  potential: readonly string[]
  recheck: readonly string[]
}

export interface TaskReviewRecord {
  reviewId: string
  proposalId: string
  candidateDigest: string
  impactDigest: string
  basisRef: string
  expiresAt: number
}

export interface TaskReviewOptions {
  scope: TaskScope
  taskId: string
  graphId?: string
  revision?: string
  host?: string
  taskIds?: readonly string[]
  diff: TaskReviewDiff
  review: TaskReviewRecord
  canConfirm?: boolean
  authorizeReview?: (
    review: Record<string, unknown>,
    diff: Record<string, unknown>,
    ref: GraphReference,
  ) => boolean
  onIntent?: (
    intent: TaskReviewIntent,
    context: { projectId: string; taskId: string },
  ) => void
}

export interface TaskReviewHandle {
  readonly taskId: string
  readonly projectId: string
  readonly reviewId: string
  destroy(): void
}

/**
 * Mounts the real de-ui/task-dag review surface. Host authorization is required
 * via authorizeReview; terminal tasks can never confirm a review.
 */
export function mountTaskReview(
  host: HTMLElement,
  options: TaskReviewOptions,
): TaskReviewHandle {
  const task = options.scope.readTask(options.taskId)
  const readOnly = isTerminalPhase(task.phase)
  const built = createTaskGraph(options.scope, {
    ...(options.graphId !== undefined ? { graphId: options.graphId } : {}),
    ...(options.revision !== undefined ? { revision: options.revision } : {}),
    ...(options.host !== undefined ? { host: options.host } : {}),
    ...(options.taskIds !== undefined ? { taskIds: options.taskIds } : {}),
  })
  const authorize = options.authorizeReview
  const diff = clone(options.diff)
  const review = clone(options.review)
  const model: Record<string, unknown> = {
    graph: built.graph,
    ...built.analysis,
    complete: true,
    current: true,
    online: true,
    mode: 'review',
    selection: null,
    base: built.graph.ref,
    diff,
    review,
    canConfirm: !readOnly && options.canConfirm === true,
    authorizedReview: (
      currentReview: unknown,
      currentDiff: unknown,
      ref: unknown,
    ): boolean =>
      authorize !== undefined &&
      authorize(
        currentReview as Record<string, unknown>,
        currentDiff as Record<string, unknown>,
        ref as GraphReference,
      ) === true,
  }
  const intent = (value: unknown): void => {
    if (value === null || typeof value !== 'object') {
      throw new ElementsError('SHAPE', 'invalid review intent')
    }
    const record = value as { kind?: unknown; reviewId?: unknown; indices?: unknown }
    if (
      (record.kind !== 'confirm' && record.kind !== 'preview' && record.kind !== 'reject') ||
      typeof record.reviewId !== 'string' ||
      !Array.isArray(record.indices) ||
      record.indices.some((index) => !Number.isSafeInteger(index))
    ) {
      throw new ElementsError('SHAPE', 'invalid review intent')
    }
    options.onIntent?.(
      {
        kind: record.kind,
        reviewId: record.reviewId,
        indices: [...(record.indices as number[])],
      },
      { projectId: options.scope.projectId, taskId: task.taskId },
    )
  }
  const reviewHandle = mountReview(host, model, intent)
  return {
    taskId: task.taskId,
    projectId: options.scope.projectId,
    reviewId: options.review.reviewId,
    destroy: () => reviewHandle.destroy(),
  }
}

/* ------------------------------------------------------------------ */
/* de-core/draft · draftJournal + draftController                      */
/* ------------------------------------------------------------------ */

export interface TaskDraftSlotRequest {
  actor: string
  taskId: string
  selection: unknown
  conversationId?: string
  decodeSelection?: (value: unknown) => unknown
}

export interface TaskDraftState {
  value: unknown
  epoch: number
  pending: string[]
}

export interface TaskDraftSlot {
  readonly binding: unknown
  read(): TaskDraftState
  edit(value: unknown): TaskDraftState
  undo(): TaskDraftState
  redo(): TaskDraftState
  begin(request: string): TaskDraftState
  settle(request: string, state: string): boolean
}

export interface TaskDraftJournal {
  slot(request: TaskDraftSlotRequest): TaskDraftSlot
}

/** Wraps de-core/draft draftJournal with real-task scope and terminal read-only guards. */
export function createTaskDraftJournal(
  scope: TaskScope,
  options: { limit?: number } = {},
): TaskDraftJournal {
  const journal: DraftJournal = draftJournal(options.limit)
  return {
    slot(request) {
      const task = scope.readTask(request.taskId)
      const readOnly = isTerminalPhase(task.phase)
      const selection =
        request.decodeSelection !== undefined
          ? request.decodeSelection(request.selection)
          : request.selection
      const conversationId = request.conversationId ?? task.taskId
      const inner = journal.slot(request.actor, selection, conversationId)
      const ensureWritable = (): void => {
        if (readOnly) throw new ElementsError('READ_ONLY', `task ${task.taskId} is terminal`)
      }
      const state = (value: DraftSlotState): TaskDraftState => clone(value)
      return {
        binding: inner.binding,
        read: () => state(inner.read()),
        edit(value) {
          ensureWritable()
          return state(inner.edit(value))
        },
        undo() {
          ensureWritable()
          return state(inner.undo())
        },
        redo() {
          ensureWritable()
          return state(inner.redo())
        },
        begin(requestId) {
          ensureWritable()
          return state(inner.begin(requestId))
        },
        settle: (requestId, value) => inner.settle(requestId, value),
      }
    },
  }
}

export interface TaskDocumentDraftOptions {
  taskId: string
  identity: Record<string, unknown>
  initial: string
  parse?: (raw: string) => unknown
  validate?: (value: unknown) => boolean
}

export type TaskDocumentDraftState = DraftControllerState

export interface TaskDocumentDraft {
  readonly taskId: string
  readonly projectId: string
  readonly readOnly: boolean
  read(): TaskDocumentDraftState
  edit(value: string): TaskDocumentDraftState
  matches(current: unknown, version: number): boolean
  begin(request: string, current: unknown, version: number): unknown
  settle(request: string, current: unknown, state: string): boolean
  destroy(): void
}

/** Wraps de-core/draft draftController for a single task form/document binding. */
export function createTaskDocumentDraft(
  scope: TaskScope,
  options: TaskDocumentDraftOptions,
): TaskDocumentDraft {
  const task = scope.readTask(options.taskId)
  const readOnly = isTerminalPhase(task.phase)
  const controllerOptions: Record<string, unknown> = {}
  if (options.parse !== undefined) controllerOptions.parse = options.parse
  if (options.validate !== undefined) controllerOptions.validate = options.validate
  const controller: DraftController = draftController(
    options.identity,
    options.initial,
    controllerOptions,
  )
  const ensureWritable = (): void => {
    if (readOnly) throw new ElementsError('READ_ONLY', `task ${task.taskId} is terminal`)
  }
  return {
    taskId: task.taskId,
    projectId: scope.projectId,
    readOnly,
    read: () => clone(controller.read()),
    edit(value) {
      ensureWritable()
      return clone(controller.edit(value))
    },
    matches: (current, version) => controller.matches(current, version),
    begin(request, current, version) {
      ensureWritable()
      return clone(controller.begin(request, current, version))
    },
    settle: (request, current, state) => controller.settle(request, current, state),
    destroy: () => controller.destroy(),
  }
}
