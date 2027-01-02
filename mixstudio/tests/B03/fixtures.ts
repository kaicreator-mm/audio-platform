import { createTaskScope, digestTaskTemplate } from '../../packages/elements/src/index.ts'
import type { ChatMessage, TaskSnapshot } from '../../packages/elements/src/index.ts'

export const T0 = Date.UTC(2027, 0, 2, 12, 0, 0)
export const MINUTE = 60_000
export const HOUR = 60 * MINUTE
export const DAY = 24 * HOUR

export const UM_ACTIVE_PLAN: TaskSnapshot = {
  taskId: 'task-ad-plan-1',
  projectId: 'proj-umbrella',
  definitionId: 'ad-plan',
  definitionVersion: '1.0.0',
  revision: 3,
  phase: 'active',
  state: 'active',
  allowedOps: ['continue', 'update', 'read', 'follow', 'cancel'],
  contextVersion: 'ctx-ad-plan-v3',
  values: { durationSeconds: 12, fps: 25, shots: 4 },
  title: '雨伞广告计划',
  nodeId: 'node-plan',
  dependsOn: [],
  resultRef: null,
}

export const UM_ACTIVE_SHOT: TaskSnapshot = {
  taskId: 'task-ad-shot-3',
  projectId: 'proj-umbrella',
  definitionId: 'shot-generate',
  definitionVersion: '1.0.0',
  revision: 2,
  phase: 'active',
  state: 'active',
  allowedOps: ['continue', 'update', 'read', 'follow', 'cancel'],
  contextVersion: 'ctx-ad-shot-v2',
  values: { shotId: 'shot-3', startFrame: 150, endFrame: 225, priceMinor: 12900 },
  title: '第三镜生成',
  nodeId: 'node-shot-3',
  dependsOn: ['task-ad-plan-1'],
  resultRef: null,
}

export const UM_COMPLETED_PRICE: TaskSnapshot = {
  taskId: 'task-ad-price-tag',
  projectId: 'proj-umbrella',
  definitionId: 'price-label',
  definitionVersion: '1.0.0',
  revision: 5,
  phase: 'completed',
  state: 'completed',
  allowedOps: ['read', 'follow'],
  contextVersion: 'ctx-price-v5',
  values: {
    priceMinor: 12900,
    currency: 'CNY',
    token: 'history-secret-token',
    execute: true,
    authorization: 'grant-history-1',
  },
  title: '价签改价',
  nodeId: 'node-price-tag',
  dependsOn: ['task-ad-shot-3'],
  resultRef: 'result-price-tag-v5',
}

export const UM_WAITING_AUDIO: TaskSnapshot = {
  taskId: 'task-ad-audio-mix',
  projectId: 'proj-umbrella',
  definitionId: 'audio-mix',
  definitionVersion: '1.0.0',
  revision: 1,
  phase: 'waitingUser',
  state: 'waitingUser',
  allowedOps: ['continue', 'update', 'read', 'follow', 'cancel'],
  contextVersion: 'ctx-audio-v1',
  values: { gainDb: -6, fadeMs: 1000 },
  title: '混音增益确认',
  nodeId: 'node-audio-mix',
  dependsOn: ['task-ad-shot-3'],
  resultRef: null,
}

export const AUDIO_ONLY_PLAN: TaskSnapshot = {
  taskId: 'task-audio-plan-1',
  projectId: 'proj-audio-only',
  definitionId: 'audio-plan',
  definitionVersion: '1.0.0',
  revision: 4,
  phase: 'active',
  state: 'active',
  allowedOps: ['continue', 'update', 'read', 'follow', 'cancel'],
  contextVersion: 'ctx-audio-plan-v4',
  values: { durationSeconds: 17, sampleRate: 48000 },
  title: '17 秒纯音频计划',
  nodeId: 'node-audio-plan',
  dependsOn: [],
  resultRef: null,
}

export const ALL_TASKS: readonly TaskSnapshot[] = [
  UM_ACTIVE_PLAN,
  UM_ACTIVE_SHOT,
  UM_COMPLETED_PRICE,
  UM_WAITING_AUDIO,
  AUDIO_ONLY_PLAN,
]

export const DEFINITIONS: readonly string[] = [
  'ad-plan',
  'shot-generate',
  'price-label',
  'audio-mix',
  'audio-plan',
]

export function umbrellaScope(tasks: readonly TaskSnapshot[] = ALL_TASKS) {
  return createTaskScope({ projectId: 'proj-umbrella', tasks, definitions: DEFINITIONS })
}

export function audioOnlyScope(tasks: readonly TaskSnapshot[] = ALL_TASKS) {
  return createTaskScope({ projectId: 'proj-audio-only', tasks, definitions: DEFINITIONS })
}

export function priceSchema(): Record<string, unknown> {
  return {
    type: 'object',
    properties: {
      priceMinor: { type: 'integer', required: true, min: 0, max: 100000000 },
      currency: { type: 'string', required: true, enum: ['CNY', 'USD'] },
      note: { type: 'string', maxLength: 80 },
    },
  }
}

export function priceTemplateBody(): Record<string, unknown> {
  return {
    definitionId: 'price-label',
    version: '1.0.0',
    intent: { terms: ['价签', '改价', '价格'], negativeTerms: ['不要改价', '价格查询'] },
    examples: {
      positive: ['把价签价格改为99元。', '把价签改价到129元。'],
      negative: ['不要改价。', '价格查询在哪？'],
      repeat: ['把价签改价到99元。'],
    },
    reuseRule: { mode: 'follow', allowedFields: ['priceMinor', 'currency'], requireConfirm: true },
    ambiguity: 'clarify',
    schema: priceSchema(),
    card: {
      title: '修改价签',
      version: '1.0.0',
      fields: [
        { name: 'priceMinor', type: 'integer', label: '价格（分）' },
        { name: 'currency', type: 'string', label: '币种' },
      ],
    },
    prefill: { defaults: { priceMinor: 12900, currency: 'CNY' } },
    inherit: { allowed: ['priceMinor', 'currency'] },
    actor: { kind: 'virtual', id: 'price-label-bot' },
    participants: [{ participantId: 'creator', channelId: 'im', visibility: 'private' }],
    initial: 'active',
    states: {
      active: 'active',
      waitingUser: 'waitingUser',
      waitingExternal: 'waitingExternal',
      waitingPrerequisite: 'waitingPrerequisite',
      failedRecoverable: 'failedRecoverable',
      completed: 'completed',
      cancelled: 'cancelled',
    },
    transitions: [
      { from: 'active', kind: 'ask', to: 'waitingUser' },
      { from: 'waitingUser', kind: 'userConfirmed', to: 'active' },
      { from: 'waitingUser', kind: 'timeout', to: 'failedRecoverable' },
      { from: 'active', kind: 'dispatchAcknowledged', to: 'waitingExternal' },
      { from: 'waitingExternal', kind: 'externalReceipt', to: 'active' },
      { from: 'waitingExternal', kind: 'timeout', to: 'failedRecoverable' },
      { from: 'active', kind: 'blocked', to: 'waitingPrerequisite' },
      { from: 'waitingPrerequisite', kind: 'prerequisitesSatisfied', to: 'active' },
      { from: 'waitingPrerequisite', kind: 'timeout', to: 'failedRecoverable' },
      { from: 'active', kind: 'finish', to: 'completed' },
      { from: 'active', kind: 'recoverableError', to: 'failedRecoverable' },
      { from: 'failedRecoverable', kind: 'retry', to: 'active' },
      { from: 'active', kind: 'edit', to: 'active' },
      { from: '*', kind: 'cancel', to: 'cancelled' },
    ],
    editablePhases: ['active'],
    guards: { receipt: { type: 'requiresEvidence', refs: ['price-review-receipt'] } },
    completion: { requiredEvidence: ['price-review-receipt'] },
    recovery: { retry: { maxAttempts: 2 } },
    graph: {
      nodes: [
        { id: 'prepare', dependsOn: [] },
        { id: 'apply', dependsOn: ['prepare'] },
        { id: 'verify', dependsOn: ['apply'] },
      ],
    },
    knowledgeRefs: [{ id: 'pricing-rules', version: '1' }],
    tools: [
      {
        id: 'price-formatter',
        version: '1',
        inputContract: 'price-job-v1',
        outputContract: 'price-result-v1',
        effects: ['local'],
      },
    ],
    elements: [{ id: 'ui.form', version: 1 }],
    memoryPolicy: { layers: ['task', 'daily'], budget: 2048 },
    dataRequirements: [
      {
        id: 'price-fact',
        contractRef: 'product-price@1',
        selectors: { sku: 'umbrella-001' },
        fields: ['priceMinor', 'currency'],
        required: true,
        onGap: { action: 'collect', templateRef: 'price-label' },
      },
    ],
    author: 'builder-b03',
    reviewer: 'reviewer-b03',
    simulationRef: 'sim-price-1',
    releaseScope: 'proj-umbrella',
  }
}

export function signedPriceTemplate(): Record<string, unknown> {
  const template = priceTemplateBody()
  template.digest = digestTaskTemplate(template)
  return template
}

export const PRICE_CATALOG: readonly Record<string, unknown>[] = [
  { id: 'ui.form', version: 1, kind: 'ui', effects: [] },
  {
    id: 'price-formatter',
    version: '1',
    kind: 'tool',
    effects: ['local'],
    inputContract: 'price-job-v1',
    outputContract: 'price-result-v1',
  },
  { id: 'pricing-rules', version: '1', kind: 'knowledge' },
  { id: 'product-price', version: '1', kind: 'dataContract' },
  { id: 'sim-price-1', version: '1', kind: 'simulation' },
]

export const PRICE_BINDINGS: readonly Record<string, unknown>[] = [
  {
    id: 'price-formatter',
    purpose: '排列价签',
    inputContract: 'price-job-v1',
    outputContract: 'price-result-v1',
    environment: 'local',
  },
]

export const PRICE_FIXTURES: Record<string, unknown> = {
  siblings: [],
  compound: [
    {
      text: '把价签价格改为99元。同时继续当前任务。',
      segments: [
        { text: '把价签价格改为99元。', definitionRef: 'price-label' },
        { text: '同时继续当前任务。', definitionRef: 'ad-plan' },
      ],
    },
  ],
  repeat: ['把价签改价到99元。'],
}

export function priceProposalPolicy(allowed: readonly string[] = ['priceMinor', 'currency']) {
  return { schema: priceSchema(), inherit: { allowed: [...allowed] } }
}

export function priceProposal(overrides: Record<string, unknown> = {}): Record<string, unknown> {
  return {
    id: 'proposal-price-1',
    revision: 0,
    definitionRef: { definitionId: 'price-label', version: '1.0.0' },
    schemaVersion: '1',
    source: { messageId: 'msg-price-1', key: 'msg-price-1:seg:0' },
    values: { priceMinor: 12900, currency: 'CNY' },
    fieldSources: { priceMinor: 'user', currency: 'user' },
    expiresAt: T0 + HOUR,
    status: 'draft',
    contextVersion: 'ctx-price-v1',
    ...overrides,
  }
}

export function textMessage(
  conversationId: string,
  id: string,
  sequence: number,
  senderId: string,
  text: string,
): ChatMessage {
  return {
    v: 1,
    conversationId,
    id,
    sequence,
    senderId,
    type: 'text',
    payload: { text },
  }
}

export function formCardMessage(
  conversationId: string,
  id: string,
  sequence: number,
  payload: Record<string, unknown>,
): ChatMessage {
  return {
    v: 1,
    conversationId,
    id,
    sequence,
    senderId: 'host',
    type: 'element',
    payload: {
      element: 'ui.form',
      version: 1,
      action: 'submit_fields',
      interactionId: 'ix-price-1',
      token: 'tok-price-1',
      summary: '价格表单',
      ...payload,
    },
  }
}

export function productPriceContract(scope = 'proj-umbrella'): Record<string, unknown> {
  return {
    id: 'product-price',
    version: 1,
    scope,
    schema: {
      type: 'object',
      properties: {
        priceMinor: { type: 'integer', required: true, min: 0 },
        currency: { type: 'string', required: true, minLength: 3, maxLength: 3 },
      },
    },
    units: { priceMinor: 'minorUnits', currency: 'currency' },
    allowedSources: ['*'],
    verificationRule: { id: 'price-rule-v1', requireVerifiedAt: true },
  }
}

export function priceRequirement(overrides: Record<string, unknown> = {}): Record<string, unknown> {
  return {
    id: 'req-price',
    contractRef: 'product-price@1',
    selectors: { sku: 'umbrella-001' },
    fields: ['priceMinor', 'currency'],
    required: true,
    maxAgeMs: 7 * DAY,
    verificationPolicy: { required: true, ruleRef: 'price-rule-v1', requireVerifiedAt: true },
    onGap: { action: 'collect', templateRef: 'price-label' },
    ...overrides,
  }
}

export function priceFact(overrides: Record<string, unknown> = {}): Record<string, unknown> {
  return {
    id: 'fact-price-1',
    version: 2,
    scope: 'proj-umbrella',
    contractRef: { id: 'product-price', version: 1 },
    value: { priceMinor: 12900, currency: 'CNY' },
    selectors: { sku: 'umbrella-001' },
    observedAt: T0 - 1000,
    verifiedAt: T0 - 500,
    validUntil: T0 + DAY,
    sourceRefs: [{ id: 'pos:umbrella', version: 3 }],
    verification: {
      status: 'verified',
      method: 'domain-check',
      ruleRef: 'price-rule-v1',
      verifiedAt: T0 - 500,
      factVersion: 2,
    },
    approved: true,
    ...overrides,
  }
}

export function memoryRecord(id: string, overrides: Record<string, unknown> = {}): Record<string, unknown> {
  return {
    id,
    version: '1',
    scope: 'proj-umbrella',
    layer: 'daily',
    subject: 'umbrella',
    key: id,
    kind: 'fact',
    valueRef: `value:${id}`,
    sourceRefs: [{ id: `source:${id}`, version: 1 }],
    parentRefs: [],
    observedAt: T0 - 1000,
    validUntil: T0 + DAY,
    confidence: 0.9,
    status: 'active',
    cost: 10,
    ...overrides,
  }
}
