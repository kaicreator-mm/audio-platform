/** Ambient declarations for the locked DE public subpaths consumed by packages/elements. */

declare module '@kaicreator/de-core/router' {
  export interface RouteRow {
    key: string
    decision: string
    reason: string
    target?: string
    expectedRevision?: number
    definitionRef?: string
    patchRef?: string
  }

  export interface RoutePlan {
    v: 1
    messageId: string
    kind: string
    rows: RouteRow[]
  }

  export function planRoutes(input: Record<string, unknown>): RoutePlan
}

declare module '@kaicreator/de-core/task-policy' {
  export interface TransitionInstance {
    taskId: string
    revision: number
    phase: string
    state?: string
    attempts?: number
    attempt?: number
    retryCount?: number
    runRef?: string
    lastRunRef?: string
    deadlineAt?: number
    waitingUntil?: number
    waitingSince?: number
  }

  export interface TransitionEvent {
    kind: string
    taskId: string
    expectedRevision: number
    runRef?: string
    evidenceRefs?: readonly string[]
  }

  export interface TransitionInput {
    instance: TransitionInstance
    event: TransitionEvent
    template: Record<string, unknown>
    evidence?: unknown
    now: number
  }

  export interface TransitionDecision {
    allowed: boolean
    reason: string
    nextPhase?: string
    expectedRevision: number
  }

  export function guardTransition(input: TransitionInput): TransitionDecision
}

declare module '@kaicreator/de-core/proposal' {
  export interface ProposalIssue {
    path: string
    code: string
  }

  export interface ProposalReduction {
    next: Record<string, unknown>
    issues: ProposalIssue[]
    createIntent?: Record<string, unknown>
  }

  export interface PrefillResult {
    values: Record<string, unknown>
    fieldSources: Record<string, string>
    issues: ProposalIssue[]
  }

  export function reduceProposal(input: Record<string, unknown>): ProposalReduction
  export function prefillValues(input: Record<string, unknown>): PrefillResult
  export function isForbiddenInheritKey(key: string): boolean
}

declare module '@kaicreator/de-core/task-template' {
  export interface TemplateIssue {
    path: string
    code: string
  }

  export interface RequiredRef {
    kind: string
    id: string
    version: string | number | null
    optional: boolean
  }

  export interface TemplateValidation {
    valid: boolean
    issues: TemplateIssue[]
    requiredRefs: RequiredRef[]
  }

  export function validateTemplate(input: Record<string, unknown>): TemplateValidation
  export function templateDigest(template: Record<string, unknown>): string
}

declare module '@kaicreator/de-core/task-memory' {
  export interface MemoryReason {
    id: string
    code: string
    mergedInto?: string
  }

  export interface MemoryPlan {
    selectedRefs: string[]
    invalidRefs: string[]
    turns: Array<{ user: string; assistant: string; cost: number }>
    used: number
    omitted: number
    reasons: MemoryReason[]
  }

  export function planMemory(input: Record<string, unknown>): MemoryPlan
}

declare module '@kaicreator/de-data/task-view' {
  export interface DataGap {
    requirementId: string
    reason: string
    sourceRefs: unknown[]
    blocking: boolean
    next: string
  }

  export interface DataProposal {
    dedupeKey: string
    requirementIds: string[]
    action: string
    templateRef: string
    contractRef: { id: string; version: unknown }
    selectors: Record<string, unknown>
    reason: string
    blocking: boolean
    requiresConfirmation: boolean
    execution: string
  }

  export interface DataAssessmentRequirement {
    requirementId: string
    requirementVersion: unknown
    contractRef: { id: string; version: unknown }
    fields: Record<string, unknown>
    factRef: { id: string; version: unknown }
    sourceVersions: Array<Record<string, unknown>>
    [key: string]: unknown
  }

  export interface DataAssessment {
    availability: string
    view: {
      taskId: string | null
      revision: number | null
      requirements: DataAssessmentRequirement[]
      sourceVersions: Array<Record<string, unknown>>
    }
    gaps: DataGap[]
    proposals: DataProposal[]
  }

  export function assessData(input: Record<string, unknown>): DataAssessment
}

declare module '@kaicreator/de-core/draft' {
  export interface DraftSlotState {
    value: unknown
    epoch: number
    pending: string[]
  }

  export interface DraftJournalSlot {
    binding: unknown
    read(): DraftSlotState
    edit(value: unknown): DraftSlotState
    undo(): DraftSlotState
    redo(): DraftSlotState
    begin(request: string): DraftSlotState
    settle(request: string, state: string): boolean
  }

  export interface DraftJournal {
    slot(actor: string, selection: unknown, conversation: string): DraftJournalSlot
  }

  export interface DraftControllerState {
    raw: string
    parsed: unknown
    validated: unknown
    applied: unknown
    error: string | null
    dirty: boolean
    rebase: boolean
    epoch: number
    pending: string[]
  }

  export interface DraftController {
    read(): DraftControllerState
    edit(value: string): DraftControllerState
    matches(current: unknown, version: number): boolean
    begin(request: string, current: unknown, version: number): unknown
    settle(request: string, current: unknown, state: string): boolean
    destroy(): void
  }

  export function draftJournal(limit?: number): DraftJournal
  export function draftController(
    identity: Record<string, unknown>,
    initial: string,
    options?: Record<string, unknown>,
  ): DraftController
}

declare module '@kaicreator/de-core/graph' {
  export interface GraphReference {
    host: string
    scope: string
    graphId: string
    revision: string
  }

  export interface GraphNode {
    id: string
    label: string
    ports: Array<Record<string, unknown>>
  }

  export interface GraphEdge {
    id: string
    kind: string
    from: { node: string; port?: string }
    to: { node: string; port?: string }
    ruleRef?: string
  }

  export interface GraphV1 {
    schema: string
    ref: GraphReference
    sourceDigest: string
    nodes: GraphNode[]
    edges: GraphEdge[]
  }

  export interface GraphIndexResult {
    graph: GraphV1
    nodes: Map<string, GraphNode>
    edges: Map<string, GraphEdge>
  }

  export function graphIndex(input: unknown): GraphIndexResult
  export function canonical(value: unknown): string
  export function equal(a: unknown, b: unknown): boolean
}

declare module '@kaicreator/de-core/dag' {
  export interface DagAnalysis {
    valid: boolean
    layers: string[][]
    cycles: Array<{ members: string[]; path: string[] }>
    blocked: string[]
  }

  export function analyzeDag(input: unknown): DagAnalysis
}

declare module '@kaicreator/de-core/task-dag' {
  export interface TaskSelection {
    ref: { host: string; scope: string; graphId: string; revision: string }
    nodeId: string
    projection: string
    portId?: string
    [key: string]: unknown
  }

  export function decodeSelection(value: unknown): TaskSelection
  export function selectionIndex(
    graph: unknown,
    locators?: readonly unknown[],
  ): (value: unknown) => TaskSelection
  export function bindTask(
    graph: unknown,
    binding: unknown,
    taskState?: unknown,
    registered?: unknown,
  ): Record<string, unknown>
}

declare module '@kaicreator/de-ui/form' {
  export interface FormFieldSpec {
    name: string
    label?: string
    type: 'integer' | 'number' | 'string' | 'boolean'
    required?: boolean
    nullable?: boolean
    min?: number
    max?: number
    enum?: readonly unknown[]
    value?: unknown
  }

  export interface FormHandle {
    readValues(): Record<string, unknown>
    isDirty(): boolean
    lock(): void
    destroy(): void
  }

  export function mountForm(host: HTMLElement, options: Record<string, unknown>): FormHandle
}

declare module '@kaicreator/de-ui/progress' {
  export interface ProgressHandle {
    update(id: string, state: Record<string, unknown>): unknown
    destroy(): void
  }

  export function mountProgress(host: HTMLElement, options?: Record<string, unknown>): ProgressHandle
}

declare module '@kaicreator/de-ui/task-dag' {
  export interface TaskDagHandle {
    update(model: unknown): void
    focus(nodeId: string): unknown
    fitView(): unknown
    destroy(): void
  }

  export interface ReviewHandle {
    destroy(): void
  }

  export function mountTaskDag(
    host: HTMLElement,
    initial: Record<string, unknown>,
    events?: Record<string, unknown>,
  ): TaskDagHandle
  export function mountReview(
    host: HTMLElement,
    model: Record<string, unknown>,
    intent: (value: unknown) => void,
  ): ReviewHandle
  export function registerDagCard(registry: unknown, handlers: Record<string, unknown>): unknown
}
