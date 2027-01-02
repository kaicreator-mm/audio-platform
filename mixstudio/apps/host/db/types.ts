import type {
  ClipRole,
  FactValue,
  JsonObject,
  JsonValue,
  LinkKind,
  Plan,
  ProjectMode,
  ProjectSpec,
  Ref,
  Span,
  TaskEffect,
} from '../../../packages/ports/src/index.ts'
import type { MediaFaults } from './media.ts'

export type TaskStatus =
  | 'planned'
  | 'ready'
  | 'running'
  | 'succeeded'
  | 'failed'
  | 'cancelled'
  | 'stale'
  | 'blocked'

export type RunStatus = 'queued' | 'running' | 'succeeded' | 'failed' | 'cancelled' | 'uncertain'
export type OutboxStatus = 'pending' | 'leased' | 'uncertain' | 'done' | 'failed' | 'cancelled'
export type CandidateStatus = 'candidate' | 'accepted' | 'rejected' | 'stale' | 'superseded'
export type PlanStatus = 'draft' | 'validated' | 'confirmed' | 'superseded' | 'cancelled'
export type CheckStatus = 'pass' | 'fail' | 'unknown'

export interface CreateProjectInput {
  id?: string
  name: string
  mode: ProjectMode
  spec: ProjectSpec
  brief: string
  sourceRefs?: Ref[]
}

export interface ProjectRecord {
  id: string
  rev: number
  head: number
  name: string
  mode: ProjectMode
  spec: ProjectSpec
  brief: string
  sourceRefs: Ref[]
  planRev: number | null
  planDigest: string | null
  createdAt: string
  updatedAt: string
}

export interface CommandFaults {
  failAfterEventInsert?: boolean
  failBeforeOutboxInsert?: boolean
  failBeforeCommit?: boolean
}

export interface SubmitCommandOptions {
  authorizedScope?: string[]
  faults?: CommandFaults
}

export interface IngestMediaInput {
  bytes: Uint8Array
  contentType: string
  resourceId?: string
  versionId?: string
  kind?: string
  sourceKind?: string
  sourceRef?: string
}

export interface IngestOptions {
  faults?: MediaFaults
}

export interface IngestResult {
  ref: Ref
  byteLength: number
  contentType: string
  deduped: boolean
  kind: string
}

export interface MediaReadResult {
  ref: Ref
  contentType: string
  byteLength: number
  bytes: Uint8Array
}

export interface MediaRangeResult {
  ref: Ref
  contentType: string
  byteLength: number
  range: Span
  bytes: Uint8Array
}

export interface TrackRow {
  projectId: string
  id: string
  role: ClipRole
  createdSeq: number
}

export interface ClipRow {
  projectId: string
  id: string
  trackId: string
  role: ClipRole
  span: Span
  sourceIn: number
  intent: string
  constraints: string[]
  transforms: JsonObject
  locked: boolean
  references: Ref[]
  accepted: Ref | null
  updatedRev: number
  acceptedRev: number | null
}

export interface FactRow {
  projectId: string
  field: string
  value: FactValue
  updatedSeq: number
}

export interface LinkRow {
  projectId: string
  from: string
  to: string
  kind: LinkKind
  field: string | null
  span: Span | null
  hard: boolean
}

export interface PlanRow {
  projectId: string
  planRev: number
  digest: string
  plan: Plan
  status: PlanStatus
  createdSeq: number
  confirmedSeq: number | null
}

export interface TaskRow {
  projectId: string
  id: string
  planRev: number
  dagIndex: number
  definitionId: string
  version: string
  dependsOn: string[]
  targets: string[]
  capabilityId: string
  inputs: Ref[]
  checks: string[]
  effect: TaskEffect
  status: TaskStatus
  attemptIntent: string | null
  updatedSeq: number
}

export interface RunRow {
  projectId: string
  id: string
  taskId: string | null
  attempt: number
  attemptIntent: string
  effectKey: string
  planRev: number | null
  planDigest: string | null
  dagIndex: number | null
  baseRev: number
  inputDigest: string
  sessionId: string
  status: RunStatus
  leaseOwner: string | null
  leaseExpiresAt: number | null
  providerRequestId: string | null
  result: JsonValue | null
  error: string | null
  billedUnits: number
  costMinor: number | null
  currency: string | null
  createdSeq: number
  createdAt: string
  startedAt: string | null
  finishedAt: string | null
}

export interface OutboxRow {
  effectKey: string
  projectId: string
  taskId: string | null
  runId: string
  kind: 'task' | 'export'
  status: OutboxStatus
  payload: JsonValue
  leaseOwner: string | null
  leaseExpiresAt: number | null
  attemptCount: number
  dispatchedAt: number | null
  providerRequestId: string | null
  result: JsonValue | null
  error: string | null
  createdSeq: number
  createdAt: string
  updatedAt: string
}

export interface CandidateRow {
  projectId: string
  id: string
  taskId: string
  runId: string
  baseRev: number
  inputDigest: string
  planDigest: string
  targetIds: string[]
  ref: Ref
  status: CandidateStatus
  rejectReason: string | null
  createdSeq: number
  acceptedSeq: number | null
  createdAt: string
}

export interface CheckRow {
  projectId: string
  id: string
  candidateId: string | null
  targetKind: string
  targetId: string
  ruleId: string
  ruleVersion: string
  status: CheckStatus
  metrics: JsonValue
  evidence: JsonValue
  createdSeq: number
  createdAt: string
}

export interface ConversationRow {
  projectId: string
  id: string
  title: string
  predecessorId: string | null
  readonly: boolean
  createdSeq: number
  createdAt: string
  closedAt: string | null
}

export interface MessageRow {
  projectId: string
  conversationId: string
  id: string
  role: 'user' | 'assistant'
  text: string
  clientId: string | null
  createdSeq: number
  createdAt: string
}

export interface DraftRow {
  projectId: string
  id: string
  kind: string
  scope: string[]
  payload: JsonValue
  createdSeq: number
  updatedAt: string
}

export interface ExperienceRow {
  projectId: string
  id: string
  scene: string
  candidateId: string
  checkId: string
  recipeDigest: string | null
  approved: boolean
  evidence: JsonValue
  createdSeq: number
  createdAt: string
  approvedAt: string | null
}

export interface ResourceRow {
  projectId: string
  id: string
  kind: string
  createdSeq: number
  createdAt: string
}

export interface VersionRow {
  projectId: string
  resourceId: string
  id: string
  digest: string
  contentType: string
  byteLength: number
  sourceKind: string
  sourceRef: string | null
  createdSeq: number
  createdAt: string
}

export interface UsageRow {
  projectId: string
  effectKey: string
  runId: string
  units: number
  costMinor: number | null
  currency: string | null
  outcome: string
  recordedAt: string
}

export interface BillingTotal {
  units: number
  costMinor: number
  entries: number
}

export interface ClaimOptions {
  workerId: string
  leaseMs: number
  now?: number
}

export interface ClaimedOutbox {
  effectKey: string
  projectId: string
  taskId: string | null
  runId: string
  kind: 'task' | 'export'
  payload: JsonValue
  attemptCount: number
  attempt: number
  attemptIntent: string
  sessionId: string
  baseRev: number
  planDigest: string | null
  leaseExpiresAt: number
  providerRequestId: string | null
  dispatchedAt: number | null
}

export interface RenewLeaseInput {
  effectKey: string
  workerId: string
  leaseMs: number
  now?: number
}

export interface MarkDispatchedInput {
  effectKey: string
  workerId: string
  providerRequestId: string
  now?: number
}

export interface DispatchedInfo {
  effectKey: string
  dispatchedAt: number
  providerRequestId: string
}

export interface UsageInput {
  units: number
  costMinor?: number
  currency?: string
}

export interface CandidateInput {
  ref: Ref
  targetIds?: string[]
}

export interface CompleteOutboxInput {
  effectKey: string
  workerId: string
  outcome: 'succeeded' | 'failed'
  result?: JsonValue
  error?: string
  candidate?: CandidateInput
  usage?: UsageInput
  now?: number
}

export interface ResolveUncertainInput {
  effectKey: string
  outcome: 'succeeded' | 'failed' | 'cancelled'
  result?: JsonValue
  error?: string
  candidate?: CandidateInput
  usage?: UsageInput
  now?: number
}

export interface CompletionResult {
  effectKey: string
  status: 'done' | 'failed' | 'cancelled'
  runId: string
  taskId: string | null
  candidateId: string | null
  stale: boolean
  billedUnits: number
  costMinor: number | null
  idempotent: boolean
}

export interface RecoveryResult {
  reclaimed: string[]
  uncertain: string[]
}

export interface MediaIntegrityIssue {
  projectId: string
  digest: string
  resourceId?: string
  versionId?: string
  kind?: string
  reason: string
}

export interface MediaIntegrityResult {
  ok: boolean
  missingBlobs: MediaIntegrityIssue[]
  danglingRefs: MediaIntegrityIssue[]
  orphanBlobs: Array<{ projectId: string; digest: string }>
}

export interface GcResult {
  scanned: number
  protected: string[]
  orphans: string[]
  deleted: string[]
  tmpRemoved: string[]
}

export interface RollbackCopyResult {
  dbPath: string
  mediaRoot: string
}

export interface CreateConversationInput {
  id?: string
  title?: string
}

export interface AppendMessageInput {
  id?: string
  role: 'user' | 'assistant'
  text: string
  clientId?: string
}

export interface SaveDraftInput {
  id?: string
  kind: string
  scope: string[]
  payload: JsonValue
}

export interface RecordCheckInput {
  id?: string
  candidateId?: string
  targetKind: string
  targetId: string
  ruleId: string
  ruleVersion: string
  status: CheckStatus
  metrics?: JsonValue
  evidence?: JsonValue
}

export interface RecordExperienceInput {
  id?: string
  scene: string
  candidateId: string
  checkId: string
  recipeDigest?: string
  evidence?: JsonValue
}

export interface ListExperiencesOptions {
  activeOnly?: boolean
}

export interface PlanProjectionInput {
  planRev?: number
}

export type { MediaFaults }
