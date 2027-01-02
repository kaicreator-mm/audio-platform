import assert from 'node:assert/strict'
import { createHash } from 'node:crypto'
import test from 'node:test'
import {
  canonicalJson,
  computeInputHash,
  computePlanDigest,
  computeTimebase,
  decideIdempotency,
  frameRangeToSpan,
  validateChatRequest,
  validateClip,
  validateCommand,
  validateCommandSubmission,
  validateEvent,
  validateEventForCommand,
  validateIpcRequest,
  validateIpcResponse,
  validateLink,
  validatePlan,
  validateProjectSpec,
  validateRef,
  validateSpan,
  validateSseFrame,
  validateTask,
} from '../../packages/ports/src/index.ts'
import type {
  Clip,
  Command,
  CommandContext,
  CommandType,
  Plan,
  ProjectEvent,
  ScopeContext,
  Span,
  Task,
  Verdict,
} from '../../packages/ports/src/index.ts'

const sha256 = (value: string): string => createHash('sha256').update(value).digest('hex')

function assertOk(verdict: Verdict): void {
  assert.equal(verdict.ok, true, JSON.stringify(verdict))
}

function assertFail(verdict: Verdict, code?: string, path?: string, detail?: string): void {
  assert.equal(verdict.ok, false, `expected failure, got ${JSON.stringify(verdict)}`)
  if (verdict.ok) return
  const first = verdict.errors[0]
  assert.ok(first, 'expected at least one error')
  if (code !== undefined) assert.equal(first.code, code, JSON.stringify(verdict))
  if (path !== undefined) assert.equal(first.path, path, JSON.stringify(verdict))
  if (detail !== undefined) assert.equal(first.detail, detail, JSON.stringify(verdict))
}

const fps25 = { numerator: 25, denominator: 1 }
const digestA = sha256('fixture-resource-a')
const digestB = sha256('fixture-resource-b')

const refA = { resourceId: 'res-umbrella-sku', versionId: 'ver-sku-1', digest: digestA }
const refB = { resourceId: 'res-rain-bed', versionId: 'ver-rain-1', digest: digestB }

const spanShot3: Span = { start: 288000, end: 432000 }

const clipShot: Clip = {
  id: 'clip-shot-3',
  trackId: 'track-main',
  span: spanShot3,
  sourceIn: 0,
  role: 'shot',
  intent: 'third shot holds the umbrella and price tag',
  constraints: ['keep-product-visible'],
  accepted: refA,
  references: [refA],
  transforms: { opacity: 1, fit: 'contain' },
  locked: false,
}

const clipAudio: Clip = {
  id: 'clip-rain',
  trackId: 'track-rain',
  span: { start: 0, end: 576000 },
  sourceIn: 4800,
  role: 'audio',
  intent: 'rain ambience under the whole spot',
  constraints: [],
  references: [refB],
  transforms: { gainDb: -6, fadeMs: 1000 },
  locked: true,
}

const taskProduce: Task = {
  id: 'task-shots',
  definitionId: 'def-shot-gen',
  version: '1.0.0',
  planRev: 1,
  dependsOn: [],
  targets: ['clip-shot-3'],
  capabilityId: 'video.shot',
  inputs: [refA],
  checks: ['frame-count', 'product-visible'],
  effect: 'provider',
}

const taskMix: Task = {
  id: 'task-mix',
  definitionId: 'def-audio-mix',
  version: '1.0.0',
  planRev: 1,
  dependsOn: ['task-shots'],
  targets: ['clip-rain'],
  capabilityId: 'audio.mix',
  inputs: [refB],
  checks: ['peak-level'],
  effect: 'local',
}

const plan: Plan = {
  schemaVersion: '1',
  planRev: 1,
  tasks: [taskProduce, taskMix],
  clips: [clipShot, clipAudio],
  links: [
    { from: 'task-shots', to: 'clip-shot-3', kind: 'produces', hard: true },
    { from: 'task-mix', to: 'clip-rain', kind: 'produces', hard: true },
    { from: 'task-shots', to: 'res-umbrella-sku', kind: 'uses', hard: false },
    {
      from: 'clip-shot-3',
      to: 'res-umbrella-sku',
      kind: 'references',
      field: 'product.price',
      span: spanShot3,
      hard: true,
    },
  ],
  assumptions: ['synthetic-contract-fixture'],
  alternatives: [],
}

const planDigest = computePlanDigest(plan)

const projectId = 'proj-umbrella-1'
const scopes = {
  project: `project:${projectId}`,
  clip: 'clip:clip-shot-3',
  fact: 'fact:product.price',
  task: 'task:task-shots',
  export: `export:${projectId}`,
}

function commandBase<T extends CommandType>(
  type: T,
  payload: Extract<Command, { type: T }>['payload'],
  scope: string[],
  planDigestValue?: string,
): Extract<Command, { type: T }> {
  const base = {
    id: `cmd-${type.toLowerCase()}`,
    projectId,
    expectedRev: 3,
    type,
    payload,
    scope,
  }
  return (
    planDigestValue === undefined
      ? base
      : { ...base, planDigest: planDigestValue }
  ) as unknown as Extract<Command, { type: T }>
}

const commands: Record<CommandType, Command> = {
  EditClip: commandBase(
    'EditClip',
    { clipId: 'clip-shot-3', patch: { span: spanShot3, intent: 'trim shot three' } },
    [scopes.project, scopes.clip],
  ),
  SetFact: commandBase(
    'SetFact',
    { field: 'product.price', value: { kind: 'price', currency: 'CNY', minorUnits: 9900 } },
    [scopes.project, scopes.fact],
  ),
  Plan: commandBase('Plan', { plan }, [scopes.project]),
  RevisePlan: commandBase(
    'RevisePlan',
    { plan: { ...plan, planRev: 2 }, reason: 'tighten third shot constraints' },
    [scopes.project],
    planDigest,
  ),
  Confirm: commandBase('Confirm', { planRev: 1 }, [scopes.project], planDigest),
  Cancel: commandBase(
    'Cancel',
    { taskIds: ['task-shots'] },
    [scopes.project, scopes.task],
  ),
  Retry: commandBase(
    'Retry',
    { taskId: 'task-shots', attemptIntent: 'attempt-2' },
    [scopes.project, scopes.task],
  ),
  Accept: commandBase(
    'Accept',
    { candidateId: 'cand-shot-3-a', taskId: 'task-shots' },
    [scopes.project, scopes.task],
    planDigest,
  ),
  Reject: commandBase(
    'Reject',
    { candidateId: 'cand-shot-3-b', taskId: 'task-shots', reason: 'blurred logo' },
    [scopes.project, scopes.task],
  ),
  Undo: commandBase(
    'Undo',
    { targetCommandId: 'cmd-editclip' },
    [scopes.project],
  ),
  Redo: commandBase(
    'Redo',
    { targetCommandId: 'cmd-editclip' },
    [scopes.project],
  ),
  Export: commandBase(
    'Export',
    {
      format: 'mp4',
      width: 1920,
      height: 1080,
      fps: fps25,
      sampleRate: 48000,
    },
    [scopes.project, scopes.export],
    planDigest,
  ),
}

const authorizedScopes = [
  scopes.project,
  scopes.clip,
  scopes.fact,
  scopes.task,
  scopes.export,
]

const context: CommandContext = {
  projectId,
  currentRev: 3,
  authorizedScope: authorizedScopes,
  currentPlanDigest: planDigest,
  lockedScopes: [],
}

test('schema v1 ticks: exact rational timebase and L3 12s/25fps/48k shot span', () => {
  const timebase = computeTimebase(fps25, 48000)
  assert.equal(timebase.ok, true, JSON.stringify(timebase))
  if (timebase.ok) {
    assert.deepEqual(timebase.value, { timebase: 48000, ticksPerFrame: 1920 })
  }
  const span = frameRangeToSpan(150, 225, fps25, 48000)
  assert.equal(span.ok, true, JSON.stringify(span))
  if (span.ok) assert.deepEqual(span.value, { start: 288000, end: 432000 })
  const full = frameRangeToSpan(0, 300, fps25, 48000)
  assert.equal(full.ok, true, JSON.stringify(full))
  if (full.ok) assert.deepEqual(full.value, { start: 0, end: 576000 })

  const ntsc = computeTimebase({ numerator: 30000, denominator: 1001 }, 48000)
  assert.equal(ntsc.ok, true, JSON.stringify(ntsc))
  if (ntsc.ok) {
    assert.deepEqual(ntsc.value, { timebase: 240000, ticksPerFrame: 8008 })
  }

  assertFail(frameRangeToSpan(150.5, 225, fps25, 48000), 'INVALID_SCHEMA')
  assertFail(frameRangeToSpan(0, 0, fps25, 48000), 'INVALID_SCHEMA')
  assertFail(computeTimebase({ numerator: 25, denominator: 0 }, 48000), 'INVALID_SCHEMA')
  assertFail(computeTimebase(fps25, 9007199254740992), 'INVALID_SCHEMA')
})

test('Span is safe-integer [start,end) and rejects floats, empty, reversed and unsafe ticks', () => {
  assertOk(validateSpan({ start: 0, end: 1 }))
  assertOk(validateSpan({ start: 288000, end: 432000 }))
  assertFail(validateSpan({ start: 150.5, end: 225 }), 'INVALID_SCHEMA', '$.start', 'not-safe-integer')
  assertFail(validateSpan({ start: 150, end: 225.25 }), 'INVALID_SCHEMA', '$.end', 'not-safe-integer')
  assertFail(validateSpan({ start: 100, end: 100 }), 'INVALID_SCHEMA', '$.end', 'span-order')
  assertFail(validateSpan({ start: 100, end: 99 }), 'INVALID_SCHEMA', '$.end', 'span-order')
  assertFail(validateSpan({ start: -1, end: 10 }), 'INVALID_SCHEMA', '$.start', 'below-min')
  assertFail(validateSpan({ start: 0, end: 9007199254740992 }), 'INVALID_SCHEMA', '$.end', 'not-safe-integer')
  assertFail(validateSpan({ start: 0, end: 10, extra: true }), 'INVALID_SCHEMA', '$.extra', 'unknown-field')
})

test('core L3 types reject empty IDs, unknown fields and malformed digests', () => {
  assertOk(validateRef(refA))
  assertOk(validateClip(clipShot))
  assertOk(validateClip(clipAudio))
  assertOk(validateLink({ from: 'task-shots', to: 'clip-shot-3', kind: 'produces', hard: true }))
  assertOk(validateTask(taskProduce))
  assertOk(validatePlan(plan))

  assertFail(validateRef({ ...refA, resourceId: '' }), 'INVALID_SCHEMA', '$.resourceId', 'empty-string')
  assertFail(validateRef({ ...refA, versionId: '' }), 'INVALID_SCHEMA', '$.versionId', 'empty-string')
  assertFail(validateRef({ ...refA, digest: 'deadbeef' }), 'INVALID_SCHEMA', '$.digest', 'pattern-mismatch')
  assertFail(validateRef({ ...refA, digest: digestA.toUpperCase() }), 'INVALID_SCHEMA', '$.digest', 'pattern-mismatch')

  assertFail(validateClip({ ...clipShot, id: '' }), 'INVALID_SCHEMA', '$.id', 'empty-string')
  assertFail(validateClip({ ...clipShot, trackId: '' }), 'INVALID_SCHEMA', '$.trackId', 'empty-string')
  assertFail(validateClip({ ...clipShot, spans: [] }), 'INVALID_SCHEMA', '$.spans', 'unknown-field')
  assertFail(validateClip({ ...clipShot, sourceIn: -1 }), 'INVALID_SCHEMA', '$.sourceIn', 'below-min')
  assertFail(validateClip({ ...clipShot, span: { start: 0, end: 0 } }), 'INVALID_SCHEMA', '$.span.end', 'span-order')
  assertFail(validateClip({ ...clipShot, accepted: { ...refA, digest: 'x' } }), 'INVALID_SCHEMA')
  assertFail(validateClip({ ...clipShot, transforms: [] }), 'INVALID_SCHEMA', '$.transforms', 'expected-object')
  assertFail(validateClip({ ...clipShot, locked: 'no' }), 'INVALID_SCHEMA', '$.locked', 'expected-boolean')

  assertFail(validateLink({ from: '', to: 'clip-shot-3', kind: 'produces', hard: true }), 'INVALID_SCHEMA', `$.from`, 'empty-string')
  assertFail(validateLink({ from: 'task-shots', to: '', kind: 'produces', hard: true }), 'INVALID_SCHEMA', '$.to', 'empty-string')
  assertFail(validateLink({ from: 'task-shots', to: 'task-shots', kind: 'produces', hard: true }), 'INVALID_SCHEMA', '$.to', 'self-link')
  assertFail(validateLink({ from: 'task-shots', to: 'clip-shot-3', kind: 'flows', hard: true }), 'INVALID_SCHEMA', '$.kind', 'not-enum')

  assertFail(validateTask({ ...taskProduce, id: '' }), 'INVALID_SCHEMA', '$.id', 'empty-string')
  assertFail(validateTask({ ...taskProduce, planRev: 1.5 }), 'INVALID_SCHEMA', '$.planRev', 'not-safe-integer')
  assertFail(validateTask({ ...taskProduce, effect: 'magic' }), 'INVALID_SCHEMA', '$.effect', 'not-enum')
  assertFail(validateTask({ ...taskProduce, dependsOn: ['task-shots'] }), 'INVALID_SCHEMA', '$.dependsOn[0]', 'self-dependency')
  assertFail(validateTask({ ...taskProduce, outputs: [] }), 'INVALID_SCHEMA', '$.outputs', 'unknown-field')
})

test('Plan rejects dangling references, illegal edges, duplicates and cycles fail closed', () => {
  assertFail(
    validatePlan({
      ...plan,
      links: [...plan.links, { from: 'task-shots', to: 'missing-node', kind: 'uses', hard: true }],
    }),
    'INVALID_PLAN',
    '$.links[4].to',
    'dangling-reference',
  )
  assertFail(
    validatePlan({
      ...plan,
      links: [...plan.links, { from: 'clip-shot-3', to: 'clip-shot-3', kind: 'references', hard: false }],
    }),
    'INVALID_SCHEMA',
    '$.links[4].to',
    'self-link',
  )
  assertFail(
    validatePlan({ ...plan, links: [...plan.links, { ...plan.links[0] }] }),
    'INVALID_PLAN',
    '$.links[4]',
    'duplicate-link',
  )
  assertFail(
    validatePlan({
      ...plan,
      tasks: [
        { ...taskProduce, dependsOn: ['missing-task'] },
        taskMix,
      ],
    }),
    'INVALID_PLAN',
    '$.tasks[0].dependsOn[0]',
    'dangling-reference',
  )
  assertFail(
    validatePlan({
      ...plan,
      tasks: [
        { ...taskProduce, dependsOn: ['task-mix'] },
        taskMix,
      ],
    }),
    'INVALID_PLAN',
    '$.tasks',
    'dependency-cycle',
  )
  assertFail(
    validatePlan({
      ...plan,
      tasks: [taskProduce, { ...taskProduce }],
    }),
    'INVALID_PLAN',
    '$.tasks[1].id',
    'duplicate-id',
  )
  assertFail(
    validatePlan({
      ...plan,
      tasks: [{ ...taskProduce, targets: ['missing-clip'] }, taskMix],
    }),
    'INVALID_PLAN',
    '$.tasks[0].targets[0]',
    'dangling-reference',
  )
})

test('all 12 command discriminants validate strictly and reject unknown types/fields/payloads', () => {
  for (const [type, command] of Object.entries(commands)) {
    assertOk(validateCommand(command))
    assert.equal(command.type, type)
  }
  assertFail(
    validateCommand({ ...commands.Confirm, type: 'DeleteProject' }),
    'INVALID_SCHEMA',
    '$.type',
    'unknown-variant',
  )
  assertFail(
    validateCommand({ ...commands.EditClip, extra: true }),
    'INVALID_SCHEMA',
    '$.extra',
    'unknown-field',
  )
  assertFail(
    validateCommand({ ...commands.EditClip, payload: { clipId: 'clip-shot-3', patch: {} } }),
    'INVALID_SCHEMA',
    '$.payload.patch',
    'empty-patch',
  )
  assertFail(
    validateCommand({ ...commands.EditClip, payload: { clipId: '', patch: { locked: true } } }),
    'INVALID_SCHEMA',
    '$.payload.clipId',
    'empty-string',
  )
  assertFail(
    validateCommand({ ...commands.Confirm, id: '' }),
    'INVALID_SCHEMA',
    '$.id',
    'empty-string',
  )
  assertFail(
    validateCommand({ ...commands.Confirm, projectId: '' }),
    'INVALID_SCHEMA',
    '$.projectId',
    'empty-string',
  )
  assertFail(
    validateCommand({ ...commands.Confirm, expectedRev: 1.5 }),
    'INVALID_SCHEMA',
    '$.expectedRev',
    'not-safe-integer',
  )
  assertFail(
    validateCommand({ ...commands.SetFact, payload: { field: 'product.price', value: { kind: 'price', currency: 'CNY', minorUnits: 9.5 } } }),
    'INVALID_SCHEMA',
    '$.payload.value.minorUnits',
    'not-safe-integer',
  )
  assertFail(
    validateCommand({ ...commands.SetFact, payload: { field: 'product.price', value: { kind: 'price', currency: 'cny', minorUnits: 1 } } }),
    'INVALID_SCHEMA',
    '$.payload.value.currency',
    'pattern-mismatch',
  )

  const confirm = commands.Confirm
  const { planDigest: _removed, ...withoutDigest } = confirm
  assertFail(validateCommand(withoutDigest), 'INVALID_SCHEMA', '$.planDigest', 'missing-field')
  assertFail(
    validateCommand({ ...confirm, planDigest: 'not-a-digest' }),
    'INVALID_SCHEMA',
    '$.planDigest',
    'pattern-mismatch',
  )
  for (const type of ['RevisePlan', 'Accept', 'Export'] as const) {
    const { planDigest: _omitted, ...missing } = commands[type]
    assertFail(validateCommand(missing), 'INVALID_SCHEMA', '$.planDigest', 'missing-field')
  }
  assertFail(
    validateCommand({
      ...commands.Plan,
      payload: { plan: { ...plan, tasks: [{ ...taskProduce, dependsOn: ['missing'] }, taskMix] } },
    }),
    'INVALID_PLAN',
    '$.payload.plan.tasks[0].dependsOn[0]',
    'dangling-reference',
  )
})

test('command submission enforces project, scope authorization, expectedRev, locks and plan binding', () => {
  for (const command of Object.values(commands)) {
    assertOk(validateCommandSubmission(command, context))
  }

  const deniedProject = validateCommandSubmission(commands.Confirm, {
    ...context,
    projectId: 'proj-other',
  })
  assertFail(deniedProject, 'DENIED', '$.projectId', 'project-mismatch')

  const notGranted = validateCommandSubmission(commands.EditClip, {
    ...context,
    authorizedScope: [scopes.project],
  })
  assertFail(notGranted, 'DENIED', '$.scope[1]', 'scope-not-granted')

  const wildcard = validateCommandSubmission(
    { ...commands.EditClip, scope: [scopes.project, '*'] },
    context,
  )
  assertFail(wildcard, 'INVALID_SCHEMA', '$.scope[1]', 'pattern-mismatch')

  const missingRequired = validateCommandSubmission(
    { ...commands.EditClip, scope: [scopes.project] },
    context,
  )
  assertFail(missingRequired, 'DENIED', '$.scope', 'missing-required-scope')

  const wrongProjectScope = validateCommandSubmission(
    { ...commands.EditClip, scope: [scopes.project, scopes.clip, 'project:proj-other'] },
    context,
  )
  assertFail(wrongProjectScope, 'DENIED', '$.scope[2]', 'project-scope-mismatch')

  const stale = validateCommandSubmission(commands.Confirm, { ...context, currentRev: 4 })
  assertFail(stale, 'STALE_REV', '$.expectedRev', 'stale-rev')

  const locked = validateCommandSubmission(commands.EditClip, {
    ...context,
    lockedScopes: [scopes.clip],
  })
  assertFail(locked, 'LOCKED', '$.scope[1]', 'locked-scope')

  const planMismatch = validateCommandSubmission(commands.Confirm, {
    ...context,
    currentPlanDigest: sha256('other-plan'),
  })
  assertFail(planMismatch, 'INVALID_PLAN', '$.planDigest', 'plan-digest-mismatch')

  const { currentPlanDigest: _noPlan, ...noPlanContext } = context
  assertFail(validateCommandSubmission(commands.Confirm, noPlanContext), 'INVALID_PLAN', '$.planDigest', 'plan-digest-mismatch')

  const floatRev = validateCommandSubmission(
    { ...commands.Confirm, expectedRev: 3.5 },
    context,
  )
  assertFail(floatRev, 'INVALID_SCHEMA', '$.expectedRev', 'not-safe-integer')

  const exportMissingExportScope = validateCommandSubmission(
    { ...commands.Export, scope: [scopes.project] },
    context,
  )
  assertFail(exportMissingExportScope, 'DENIED', '$.scope', 'missing-required-scope')
})

test('inputHash, planDigest and idempotency are canonical and deterministic', () => {
  const hash = computeInputHash(commands.Confirm)
  assert.match(hash, /^[a-f0-9]{64}$/u)
  assert.equal(computeInputHash(commands.Confirm), hash)
  assert.equal(computeInputHash({ ...commands.Confirm, id: 'cmd-different-id' }), hash)
  assert.notEqual(computeInputHash({ ...commands.Confirm, planDigest: sha256('different') }), hash)
  assert.notEqual(computeInputHash({ ...commands.Confirm, expectedRev: 4 }), hash)
  assert.notEqual(
    computeInputHash({ ...commands.SetFact, payload: { field: 'product.price', value: { kind: 'price', currency: 'CNY', minorUnits: 12900 } } }),
    computeInputHash(commands.SetFact),
  )
  assert.match(planDigest, /^[a-f0-9]{64}$/u)
  const reordered = {
    alternatives: plan.alternatives,
    assumptions: plan.assumptions,
    links: plan.links,
    clips: plan.clips,
    tasks: plan.tasks,
    planRev: plan.planRev,
    schemaVersion: plan.schemaVersion,
  }
  assert.equal(computePlanDigest(reordered), planDigest)
  assert.equal(canonicalJson({ b: 1, a: [true, null, 'x'] }), '{"a":[true,null,"x"],"b":1}')

  assert.deepEqual(decideIdempotency(null, commands.Confirm), {
    decision: 'NEW',
    inputHash: hash,
  })
  assert.deepEqual(decideIdempotency(hash, commands.Confirm), {
    decision: 'REPLAY',
    inputHash: hash,
  })
  assert.deepEqual(decideIdempotency(sha256('old-input'), commands.Confirm), {
    decision: 'CONFLICT',
    code: 'IDEMPOTENCY_CONFLICT',
    inputHash: hash,
  })
})

test('events follow the strict discriminated contract and bind command/inputHash/planDigest', () => {
  const confirm = commands.Confirm as Extract<Command, { type: 'Confirm' }>
  const event: ProjectEvent = {
    schemaVersion: '1',
    projectId,
    seq: 1,
    commandId: confirm.id,
    type: 'PlanConfirmed',
    inputHash: computeInputHash(confirm),
    planDigest,
    body: confirm.payload,
  }
  assertOk(validateEvent(event))
  assertOk(validateEventForCommand(confirm, event))

  const edit = commands.EditClip as Extract<Command, { type: 'EditClip' }>
  const editEvent: ProjectEvent = {
    schemaVersion: '1',
    projectId,
    seq: 2,
    commandId: edit.id,
    type: 'ClipEdited',
    inputHash: computeInputHash(edit),
    body: edit.payload,
  }
  assertOk(validateEvent(editEvent))
  assertOk(validateEventForCommand(edit, editEvent))

  assertFail(
    validateEvent({ ...event, type: 'UnknownEvent' }),
    'INVALID_SCHEMA',
    '$.type',
    'unknown-variant',
  )
  assertFail(
    validateEvent({ ...event, extra: true }),
    'INVALID_SCHEMA',
    '$.extra',
    'unknown-field',
  )
  assertFail(
    validateEvent({ ...event, seq: 0 }),
    'INVALID_SCHEMA',
    '$.seq',
    'below-min',
  )
  assertFail(
    validateEventForCommand(confirm, { ...event, inputHash: sha256('wrong') }),
    'EVENT_CONTRACT_MISMATCH',
    '$.inputHash',
    'input-hash-mismatch',
  )
  assertFail(
    validateEventForCommand(confirm, { ...event, commandId: 'cmd-other' }),
    'EVENT_CONTRACT_MISMATCH',
    '$.commandId',
    'command-id-mismatch',
  )
  assertFail(
    validateEventForCommand(confirm, { ...event, projectId: 'proj-other' }),
    'EVENT_CONTRACT_MISMATCH',
    '$.projectId',
    'project-id-mismatch',
  )
  assertFail(
    validateEventForCommand(confirm, { ...event, type: 'PlanRevised' }),
    'EVENT_CONTRACT_MISMATCH',
    '$.type',
    'event-type-mismatch',
  )
  assertFail(
    validateEventForCommand(confirm, { ...event, body: commands.Reject.payload }),
    'EVENT_CONTRACT_MISMATCH',
    '$.body',
    'body-mismatch',
  )
  assertFail(
    validateEventForCommand(confirm, { ...event, planDigest: sha256('other-plan') }),
    'EVENT_CONTRACT_MISMATCH',
    '$.planDigest',
    'plan-digest-mismatch',
  )
  const { planDigest: _eventDigest, ...eventWithoutDigest } = event
  assertFail(validateEvent(eventWithoutDigest), 'INVALID_SCHEMA', '$.planDigest', 'missing-field')
})

test('IPC requests/responses, SSE frames and chat are strict and fail closed', () => {
  const spec = {
    mode: 'audio-visual' as const,
    fps: fps25,
    sampleRate: 48000,
    durationTicks: 576000,
    width: 1920,
    height: 1080,
  }
  assertOk(validateProjectSpec(spec))
  assertFail(
    validateProjectSpec({ ...spec, durationTicks: 576001 }),
    'INVALID_SCHEMA',
    '$.durationTicks',
    'frame-alignment',
  )

  const create = {
    schemaVersion: '1',
    op: 'CreateProject',
    name: 'Umbrella spot',
    mode: 'audio-visual',
    spec,
    brief: '12 second umbrella advertisement',
    sourceRefs: [refA],
  }
  assertOk(validateIpcRequest(create))
  assertFail(
    validateIpcRequest({ ...create, mode: 'audio' }),
    'INVALID_SCHEMA',
    '$.spec.mode',
    'mode-mismatch',
  )
  assertFail(
    validateIpcRequest({ ...create, op: 'DeleteProject' }),
    'INVALID_SCHEMA',
    '$.op',
    'unknown-variant',
  )
  assertFail(
    validateIpcRequest({ ...create, extra: 1 }),
    'INVALID_SCHEMA',
    '$.extra',
    'unknown-field',
  )

  const submit = {
    schemaVersion: '1',
    op: 'SubmitCommand',
    projectId,
    command: commands.Confirm,
  }
  assertOk(validateIpcRequest(submit))
  assertFail(
    validateIpcRequest({ ...submit, projectId: 'proj-other' }),
    'INVALID_SCHEMA',
    '$.command.projectId',
    'project-mismatch',
  )

  const getProject = { schemaVersion: '1', op: 'GetProject', projectId }
  const importMedia = {
    schemaVersion: '1',
    op: 'ImportMedia',
    projectId,
    ticket: 'ticket-local-001',
  }
  const getMedia = {
    schemaVersion: '1',
    op: 'GetMedia',
    projectId,
    versionId: 'ver-sku-1',
    range: { start: 0, end: 1024 },
  }
  const streamEvents = {
    schemaVersion: '1',
    op: 'StreamEvents',
    projectId,
    afterSeq: 0,
  }
  const chat = {
    schemaVersion: '1',
    op: 'Chat',
    projectId,
    conversationId: 'conv-1',
    scope: [scopes.project, scopes.clip],
    text: 'trim the third shot',
    clientId: 'client-web-1',
  }
  for (const request of [getProject, importMedia, getMedia, streamEvents, chat]) {
    assertOk(validateIpcRequest(request))
  }
  const scopeContext: ScopeContext = {
    projectId,
    authorizedScope: [scopes.project, scopes.clip],
  }
  assertOk(validateChatRequest(chat, scopeContext))
  assertFail(
    validateChatRequest({ ...chat, scope: [scopes.project, 'clip:other'] }, scopeContext),
    'DENIED',
    '$.scope[1]',
    'scope-not-granted',
  )
  assertFail(
    validateChatRequest({ ...chat, scope: [scopes.clip] }, scopeContext),
    'DENIED',
    '$.scope',
    'missing-required-scope',
  )

  const okCreate = {
    schemaVersion: '1',
    status: 'ok',
    op: 'CreateProject',
    result: { id: 'proj-umbrella-1', rev: 0 },
  }
  assertOk(validateIpcResponse(okCreate))
  const okSubmit = {
    schemaVersion: '1',
    status: 'ok',
    op: 'SubmitCommand',
    result: {
      rev: 4,
      eventIds: ['evt-1'],
      affected: ['clip-shot-3'],
      kept: [],
      conflicts: [],
      runIds: [],
    },
  }
  assertOk(validateIpcResponse(okSubmit))
  const errResponse = {
    schemaVersion: '1',
    status: 'error',
    op: 'SubmitCommand',
    error: {
      code: 'STALE_REV',
      status: 409,
      message: 'expectedRev 3 does not match current rev 4',
      object: projectId,
      recovery: 'reload projection and retry',
    },
  }
  assertOk(validateIpcResponse(errResponse))
  assertFail(
    validateIpcResponse({ ...errResponse, error: { ...errResponse.error, status: 422 } }),
    'INVALID_SCHEMA',
    '$.error.status',
    'status-mismatch',
  )
  assertFail(
    validateIpcResponse({ ...errResponse, error: { ...errResponse.error, code: 'MAGIC' } }),
    'INVALID_SCHEMA',
    '$.error.code',
    'not-enum',
  )
  assertFail(
    validateIpcResponse({ ...okSubmit, result: { ...okSubmit.result, eventIds: [] } }),
    'INVALID_SCHEMA',
    '$.result.eventIds',
    'too-few-items',
  )
  assertFail(
    validateIpcResponse({ ...okCreate, op: 'UnknownOp' }),
    'INVALID_SCHEMA',
    '$.op',
    'unknown-variant',
  )
  assertFail(
    validateIpcResponse({ ...errResponse, extra: true }),
    'INVALID_SCHEMA',
    '$.extra',
    'unknown-field',
  )

  const frame = {
    id: '1',
    event: 'project-event',
    data: {
      schemaVersion: '1',
      projectId,
      seq: 1,
      commandId: commands.Confirm.id,
      type: 'PlanConfirmed',
      inputHash: computeInputHash(commands.Confirm),
      planDigest,
      body: commands.Confirm.payload,
    },
  }
  assertOk(validateSseFrame(frame))
  assertFail(validateSseFrame({ ...frame, id: '2' }), 'INVALID_SCHEMA', '$.id', 'seq-mismatch')
})
