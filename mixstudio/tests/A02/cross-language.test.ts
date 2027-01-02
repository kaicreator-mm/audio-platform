import assert from 'node:assert/strict'
import { spawnSync } from 'node:child_process'
import { createHash } from 'node:crypto'
import { readFileSync } from 'node:fs'
import { delimiter, join } from 'node:path'
import test from 'node:test'
import { fileURLToPath } from 'node:url'
import {
  canonicalJson,
  computeInputHash,
  computePlanDigest,
  computeTimebase,
  decideIdempotency,
  frameRangeToSpan,
  parseContractJson,
  validateChatRequest,
  validateClip,
  validateCommand,
  validateCommandResult,
  validateCommandSubmission,
  validateEvent,
  validateEventForCommand,
  validateIpcRequest,
  validateIpcResponse,
  validateLink,
  validatePlan,
  validateProjectProjection,
  validateProjectSpec,
  validateProposal,
  validateRawJson,
  validateRef,
  validateSpan,
  validateSseFrame,
  validateTask,
} from '../../packages/ports/src/index.ts'
import type {
  Clip,
  Command,
  CommandContext,
  IpcRequest,
  IpcResponse,
  Link,
  Plan,
  ProjectEvent,
  Proposal,
  Ref,
  ScopeContext,
  SseFrame,
  Task,
} from '../../packages/ports/src/index.ts'

const root = fileURLToPath(new URL('../..', import.meta.url))
const worktreeRoot = join(root, '..')
const fixturesDir = join(root, 'tests', 'A02', 'fixtures')
const portsPythonSrc = join(root, 'packages', 'ports', 'python', 'src')

const sha256 = (text: string): string => createHash('sha256').update(text, 'utf8').digest('hex')
const UNSAFE_INT = Number.MAX_SAFE_INTEGER + 1
const clone = <T>(value: T): T => JSON.parse(JSON.stringify(value)) as T

interface FixtureCommand {
  name: string
  command: Command
  context: CommandContext
}

interface Fixture {
  meta: { kind: string }
  project: { spec: unknown; [key: string]: unknown }
  plan: Plan
  commands: FixtureCommand[]
  events: ProjectEvent[]
  tick: {
    fps?: { numerator: number; denominator: number }
    sampleRate: number
    startFrame?: number
    endFrame?: number
    totalFrames?: number
  }
  ipc: {
    requests: IpcRequest[]
    responses: IpcResponse[]
    chatContext: ScopeContext
  }
}

function loadFixture(name: string): Fixture {
  return JSON.parse(readFileSync(join(fixturesDir, name), 'utf8')) as Fixture
}

type FnName =
  | 'validateSpan'
  | 'validateRef'
  | 'validateClip'
  | 'validateLink'
  | 'validateTask'
  | 'validatePlan'
  | 'validateProjectSpec'
  | 'validateProjectProjection'
  | 'validateCommandResult'
  | 'validateCommand'
  | 'validateEvent'
  | 'validateProposal'
  | 'validateIpcRequest'
  | 'validateIpcResponse'
  | 'validateSseFrame'
  | 'validateCommandSubmission'
  | 'validateEventForCommand'
  | 'validateChatRequest'
  | 'parseContractJson'
  | 'validateRawJson'
  | 'computeTimebase'
  | 'frameRangeToSpan'
  | 'computeInputHash'
  | 'computePlanDigest'
  | 'canonicalJson'
  | 'decideIdempotency'

interface CrossCase {
  id: string
  fn: FnName
  input: unknown
  context?: unknown
}

const cases: CrossCase[] = []
let caseCounter = 0

function addCase(id: string, fn: FnName, input: unknown, context?: unknown): void {
  caseCounter += 1
  const entry: CrossCase = { id: `${String(caseCounter).padStart(3, '0')}:${id}`, fn, input }
  if (context !== undefined) entry.context = context
  cases.push(entry)
}

function cmdItem(fixture: Fixture, type: string): FixtureCommand {
  const found = fixture.commands.find((item) => item.command.type === type)
  assert.ok(found, `fixture missing command ${type}`)
  return found
}

function eventFor(fixture: Fixture, commandId: string): ProjectEvent {
  const found = fixture.events.find((event) => event.commandId === commandId)
  assert.ok(found, `fixture missing event for ${commandId}`)
  return found
}

function addFixtureCases(fixture: Fixture, label: string): void {
  addCase(`${label}:spec`, 'validateProjectSpec', fixture.project.spec)
  addCase(`${label}:projection`, 'validateProjectProjection', fixture.project)
  addCase(`${label}:plan`, 'validatePlan', fixture.plan)
  addCase(`${label}:planDigest`, 'computePlanDigest', fixture.plan)
  for (const item of fixture.commands) {
    addCase(`${label}:command:${item.command.id}`, 'validateCommand', item.command)
    addCase(
      `${label}:submit:${item.command.id}`,
      'validateCommandSubmission',
      item.command,
      item.context,
    )
    addCase(`${label}:inputHash:${item.command.id}`, 'computeInputHash', item.command)
    const hash = computeInputHash(item.command)
    addCase(`${label}:idem-new:${item.command.id}`, 'decideIdempotency', {
      existingInputHash: null,
      command: item.command,
    })
    addCase(`${label}:idem-replay:${item.command.id}`, 'decideIdempotency', {
      existingInputHash: hash,
      command: item.command,
    })
    addCase(`${label}:idem-conflict:${item.command.id}`, 'decideIdempotency', {
      existingInputHash: sha256('other-command-input'),
      command: item.command,
    })
  }
  for (const event of fixture.events) {
    addCase(`${label}:event:${event.commandId}`, 'validateEvent', event)
    const item = fixture.commands.find((entry) => entry.command.id === event.commandId)
    assert.ok(item)
    addCase(`${label}:eventBind:${event.commandId}`, 'validateEventForCommand', {
      command: item.command,
      event,
    })
  }
  for (const [index, request] of fixture.ipc.requests.entries()) {
    addCase(`${label}:ipcReq:${index}:${request.op}`, 'validateIpcRequest', request)
  }
  for (const [index, response] of fixture.ipc.responses.entries()) {
    addCase(
      `${label}:ipcRes:${index}:${response.op}:${response.status}`,
      'validateIpcResponse',
      response,
    )
    if (response.status === 'ok' && response.op === 'SubmitCommand') {
      addCase(`${label}:commandResult:${index}`, 'validateCommandResult', response.result)
    }
    if (response.status === 'ok' && response.op === 'Chat') {
      for (const [propIndex, proposal] of response.result.proposals.entries()) {
        addCase(`${label}:proposal:${index}:${propIndex}`, 'validateProposal', proposal)
      }
    }
    if (response.status === 'ok' && response.op === 'StreamEvents') {
      for (const [frameIndex, frame] of response.result.frames.entries()) {
        addCase(`${label}:sse:${index}:${frameIndex}`, 'validateSseFrame', frame)
      }
    }
  }
  const chat = fixture.ipc.requests.find((request) => request.op === 'Chat')
  if (chat) {
    addCase(`${label}:chatAuth`, 'validateChatRequest', chat, fixture.ipc.chatContext)
  }
  if (fixture.tick.fps) {
    addCase(`${label}:timebase`, 'computeTimebase', {
      fps: fixture.tick.fps,
      sampleRate: fixture.tick.sampleRate,
    })
    if (fixture.tick.startFrame !== undefined && fixture.tick.endFrame !== undefined) {
      addCase(`${label}:frameSpan`, 'frameRangeToSpan', {
        startFrame: fixture.tick.startFrame,
        endFrame: fixture.tick.endFrame,
        fps: fixture.tick.fps,
        sampleRate: fixture.tick.sampleRate,
      })
    }
    if (fixture.tick.totalFrames !== undefined) {
      addCase(`${label}:totalFrames`, 'frameRangeToSpan', {
        startFrame: 0,
        endFrame: fixture.tick.totalFrames,
        fps: fixture.tick.fps,
        sampleRate: fixture.tick.sampleRate,
      })
    }
  }
}

function addAdversarialCases(): void {
  const ad = loadFixture('ad-umbrella-12s.json')
  const baseClip = clone(ad.plan.clips.find((clip) => clip.id === 'clip-shot-3') as Clip)
  const baseRef = clone(baseClip.references[0] as Ref)
  const baseLink = clone(ad.plan.links[0] as Link)
  const baseTask = clone(ad.plan.tasks[0] as Task)
  const basePlan = clone(ad.plan)
  const confirm = cmdItem(ad, 'Confirm')
  const editItem = cmdItem(ad, 'EditClip')
  const setFact = cmdItem(ad, 'SetFact')
  const planItem = cmdItem(ad, 'Plan')
  const exportItem = cmdItem(ad, 'Export')
  const acceptItem = cmdItem(ad, 'Accept')
  const rejectItem = cmdItem(ad, 'Reject')
  const audio = loadFixture('audio-only-17s.json')
  const cancelItem = cmdItem(audio, 'Cancel')
  const retryItem = cmdItem(audio, 'Retry')
  const confirmEvent = eventFor(ad, confirm.command.id)
  const confirmContext = confirm.context
  const editContext = editItem.context
  const chatRequest = ad.ipc.requests.find((request) => request.op === 'Chat') as IpcRequest
  const chatContext = ad.ipc.chatContext
  const okSubmit = ad.ipc.responses.find(
    (response) => response.status === 'ok' && response.op === 'SubmitCommand',
  ) as Extract<IpcResponse, { status: 'ok'; op: 'SubmitCommand' }>
  const errorSubmit = ad.ipc.responses.find((response) => response.status === 'error') as Extract<
    IpcResponse,
    { status: 'error' }
  >
  const sseFrame = ad.ipc.responses
    .filter(
      (response): response is Extract<IpcResponse, { status: 'ok'; op: 'StreamEvents' }> =>
        response.status === 'ok' && response.op === 'StreamEvents',
    )
    .flatMap((response) => response.result.frames)[0] as SseFrame
  const proposal = ad.ipc.responses
    .filter(
      (response): response is Extract<IpcResponse, { status: 'ok'; op: 'Chat' }> =>
        response.status === 'ok' && response.op === 'Chat',
    )
    .flatMap((response) => response.result.proposals)[0] as Proposal

  // Span and tick adversarial vectors.
  for (const [id, value] of [
    ['span-valid-min', { start: 0, end: 1 }],
    ['span-max-safe', { start: 9007199254740990, end: 9007199254740991 }],
    ['span-float-start', { start: 150.5, end: 225 }],
    ['span-float-end', { start: 150, end: 225.25 }],
    ['span-empty', { start: 100, end: 100 }],
    ['span-reversed', { start: 100, end: 99 }],
    ['span-negative', { start: -1, end: 10 }],
    ['span-unsafe', { start: 0, end: 9007199254740992 }],
    ['span-string', { start: '0', end: 10 }],
    ['span-bool', { start: true, end: 10 }],
    ['span-unknown-field', { start: 0, end: 10, extra: true }],
    ['span-missing-end', { start: 0 }],
    ['span-nan', { start: 0, end: Number.NaN }],
    ['span-infinity', { start: 0, end: Number.POSITIVE_INFINITY }],
  ] as Array<[string, unknown]>) {
    addCase(`adv:${id}`, 'validateSpan', value)
  }

  // Ref/Clip/Link/Task strictness.
  addCase('adv:ref-empty-resource', 'validateRef', { ...baseRef, resourceId: '' })
  addCase('adv:ref-empty-version', 'validateRef', { ...baseRef, versionId: '' })
  addCase('adv:ref-bad-digest', 'validateRef', { ...baseRef, digest: 'deadbeef' })
  addCase('adv:ref-upper-digest', 'validateRef', { ...baseRef, digest: baseRef.digest.toUpperCase() })
  addCase('adv:ref-extra', 'validateRef', { ...baseRef, extra: 1 })
  addCase('adv:ref-missing', 'validateRef', { resourceId: baseRef.resourceId })

  addCase('adv:clip-empty-id', 'validateClip', { ...baseClip, id: '' })
  addCase('adv:clip-empty-track', 'validateClip', { ...baseClip, trackId: '' })
  addCase('adv:clip-float-span', 'validateClip', { ...baseClip, span: { start: 0.5, end: 10 } })
  addCase('adv:clip-unknown', 'validateClip', { ...baseClip, extra: true })
  addCase('adv:clip-transforms-array', 'validateClip', { ...baseClip, transforms: [] })
  addCase('adv:clip-locked-string', 'validateClip', { ...baseClip, locked: 'no' })
  addCase('adv:clip-accepted-bad', 'validateClip', { ...baseClip, accepted: { ...baseRef, digest: 'x' } })
  addCase('adv:clip-sourcein-negative', 'validateClip', { ...baseClip, sourceIn: -1 })
  addCase('adv:clip-role-unknown', 'validateClip', { ...baseClip, role: 'broll' })
  addCase('adv:clip-constraint-empty', 'validateClip', { ...baseClip, constraints: [''] })
  const { locked: _locked, ...clipWithoutLocked } = baseClip
  addCase('adv:clip-missing-locked', 'validateClip', clipWithoutLocked)

  addCase('adv:link-self', 'validateLink', { ...baseLink, to: baseLink.from })
  addCase('adv:link-kind', 'validateLink', { ...baseLink, kind: 'flows' })
  addCase('adv:link-empty-source', 'validateLink', { ...baseLink, from: '' })
  addCase('adv:link-empty-to', 'validateLink', { ...baseLink, to: '' })
  addCase('adv:link-float-span', 'validateLink', { ...baseLink, span: { start: 1.5, end: 2 } })
  addCase('adv:link-extra', 'validateLink', { ...baseLink, extra: true })
  addCase('adv:link-missing-hard', 'validateLink', { from: 'a', to: 'b', kind: 'uses' })

  addCase('adv:task-empty-id', 'validateTask', { ...baseTask, id: '' })
  addCase('adv:task-float-planrev', 'validateTask', { ...baseTask, planRev: 1.5 })
  addCase('adv:task-bool-planrev', 'validateTask', { ...baseTask, planRev: true })
  addCase('adv:task-self-dep', 'validateTask', { ...baseTask, dependsOn: [baseTask.id] })
  addCase('adv:task-effect', 'validateTask', { ...baseTask, effect: 'magic' })
  addCase('adv:task-extra', 'validateTask', { ...baseTask, extra: true })
  addCase('adv:task-duplicate-targets', 'validateTask', {
    ...baseTask,
    targets: ['clip-shot-1', 'clip-shot-1'],
  })

  // Plan graph invariants.
  addCase('adv:plan-dangling-link', 'validatePlan', {
    ...basePlan,
    links: [...basePlan.links, { from: 'task-shots', to: 'missing-node', kind: 'uses', hard: true }],
  })
  addCase('adv:plan-self-link', 'validatePlan', {
    ...basePlan,
    links: [...basePlan.links, { from: 'clip-shot-3', to: 'clip-shot-3', kind: 'references', hard: false }],
  })
  addCase('adv:plan-duplicate-link', 'validatePlan', {
    ...basePlan,
    links: [...basePlan.links, clone(basePlan.links[0] as Link)],
  })
  addCase('adv:plan-dangling-depend', 'validatePlan', {
    ...basePlan,
    tasks: [{ ...basePlan.tasks[0], dependsOn: ['missing-task'] } as Task, ...basePlan.tasks.slice(1)],
  })
  addCase('adv:plan-cycle', 'validatePlan', {
    ...basePlan,
    tasks: [
      { ...basePlan.tasks[0], dependsOn: ['task-mix'] } as Task,
      ...basePlan.tasks.map((task) => (task.id === 'task-mix' ? { ...task, dependsOn: ['task-shots'] } : task)),
    ],
  })
  addCase('adv:plan-duplicate-task-id', 'validatePlan', {
    ...basePlan,
    tasks: [basePlan.tasks[0], clone(basePlan.tasks[0]) as Task, ...basePlan.tasks.slice(1)],
  })
  addCase('adv:plan-duplicate-clip-id', 'validatePlan', {
    ...basePlan,
    clips: [basePlan.clips[0], clone(basePlan.clips[0]) as Clip, ...basePlan.clips.slice(1)],
  })
  addCase('adv:plan-cross-id', 'validatePlan', {
    ...basePlan,
    clips: [{ ...basePlan.clips[0], id: basePlan.tasks[0]?.id } as Clip, ...basePlan.clips.slice(1)],
  })
  addCase('adv:plan-dangling-target', 'validatePlan', {
    ...basePlan,
    tasks: [{ ...basePlan.tasks[0], targets: ['missing-clip'] } as Task, ...basePlan.tasks.slice(1)],
  })
  addCase('adv:plan-rev-zero', 'validatePlan', { ...basePlan, planRev: 0 })
  addCase('adv:plan-empty-tasks', 'validatePlan', { ...basePlan, tasks: [] })
  addCase('adv:plan-extra', 'validatePlan', { ...basePlan, extra: true })
  addCase('adv:plan-schema-version', 'validatePlan', { ...basePlan, schemaVersion: '2' })

  // Command discriminants and payload strictness.
  addCase('adv:cmd-plan', 'validateCommand', planItem.command)
  addCase('adv:cmd-unknown-type', 'validateCommand', { ...confirm.command, type: 'DeleteProject' })
  addCase('adv:cmd-extra', 'validateCommand', { ...confirm.command, extra: true })
  addCase('adv:cmd-empty-id', 'validateCommand', { ...confirm.command, id: '' })
  addCase('adv:cmd-empty-project', 'validateCommand', { ...confirm.command, projectId: '' })
  addCase('adv:cmd-float-rev', 'validateCommand', { ...confirm.command, expectedRev: 1.5 })
  addCase('adv:cmd-bool-rev', 'validateCommand', { ...confirm.command, expectedRev: true })
  addCase('adv:cmd-empty-scope', 'validateCommand', { ...confirm.command, scope: [] })
  addCase('adv:cmd-wildcard-scope', 'validateCommand', { ...confirm.command, scope: ['*'] })
  addCase('adv:cmd-bad-plan-digest', 'validateCommand', { ...confirm.command, planDigest: 'zz' })
  addCase('adv:cmd-missing-plan-digest', 'validateCommand', (() => {
    const copy = clone(confirm.command) as Record<string, unknown>
    delete copy.planDigest
    return copy
  })())
  addCase('adv:cmd-confirm-planrev-string', 'validateCommand', {
    ...confirm.command,
    payload: { planRev: '1' },
  })
  addCase('adv:cmd-confirm-planrev-zero', 'validateCommand', {
    ...confirm.command,
    payload: { planRev: 0 },
  })
  addCase('adv:cmd-plan-invalid-graph', 'validateCommand', {
    ...planItem.command,
    payload: {
      plan: {
        ...basePlan,
        tasks: [{ ...basePlan.tasks[0], dependsOn: ['missing'] } as Task, ...basePlan.tasks.slice(1)],
      },
    },
  })
  addCase('adv:cmd-setfact-currency', 'validateCommand', {
    ...setFact.command,
    payload: {
      field: 'product.price',
      value: { kind: 'price', currency: 'cny', minorUnits: 1 },
    },
  })
  addCase('adv:cmd-setfact-float-minor', 'validateCommand', {
    ...setFact.command,
    payload: {
      field: 'product.price',
      value: { kind: 'price', currency: 'CNY', minorUnits: 9.5 },
    },
  })
  addCase('adv:cmd-setfact-unknown-kind', 'validateCommand', {
    ...setFact.command,
    payload: { field: 'product.price', value: { kind: 'ratio', value: 1 } },
  })
  addCase('adv:cmd-edit-empty-patch', 'validateCommand', {
    ...editItem.command,
    payload: { clipId: 'clip-price-tag', patch: {} },
  })
  addCase('adv:cmd-edit-empty-clip', 'validateCommand', {
    ...editItem.command,
    payload: { clipId: '', patch: { locked: true } },
  })
  addCase('adv:cmd-edit-patch-unknown', 'validateCommand', {
    ...editItem.command,
    payload: { clipId: 'clip-price-tag', patch: { color: 'red' } },
  })
  addCase('adv:cmd-export-format', 'validateCommand', { ...exportItem.command, payload: { format: 'gif' } })
  addCase('adv:cmd-export-channels', 'validateCommand', {
    ...exportItem.command,
    payload: { format: 'wav', sampleRate: 48000, channels: 3, bitDepth: 16 },
  })
  addCase('adv:cmd-accept-empty-candidate', 'validateCommand', {
    ...acceptItem.command,
    payload: { candidateId: '', taskId: 'task-shots' },
  })
  addCase('adv:cmd-reject-extra-payload', 'validateCommand', {
    ...rejectItem.command,
    payload: { ...(rejectItem.command.payload as object), extra: true },
  })
  addCase('adv:cmd-cancel-empty-tasks', 'validateCommand', {
    ...cancelItem.command,
    payload: { taskIds: [] },
  })
  addCase('adv:cmd-retry-float-attempt', 'validateCommand', {
    ...retryItem.command,
    payload: { taskId: 'task-shots', attemptIntent: 'attempt-2' },
    expectedRev: 2.5,
  })
  addCase('adv:cmd-missing-payload', 'validateCommand', (() => {
    const copy = clone(confirm.command) as Record<string, unknown>
    delete copy.payload
    return copy
  })())

  // Command submission semantics.
  addCase('adv:submit-project-mismatch', 'validateCommandSubmission', confirm.command, {
    ...confirmContext,
    projectId: 'proj-other',
  })
  addCase('adv:submit-not-granted', 'validateCommandSubmission', editItem.command, {
    ...editContext,
    authorizedScope: [editContext.authorizedScope[0]],
  })
  addCase(
    'adv:submit-missing-required-scope',
    'validateCommandSubmission',
    { ...editItem.command, scope: [editContext.authorizedScope[0]] },
    editContext,
  )
  addCase(
    'adv:submit-wildcard-scope',
    'validateCommandSubmission',
    { ...editItem.command, scope: [editItem.command.scope[0], '*'] },
    editContext,
  )
  addCase(
    'adv:submit-project-scope-mismatch',
    'validateCommandSubmission',
    {
      ...editItem.command,
      scope: [...editItem.command.scope, 'project:proj-other'],
    },
    editContext,
  )
  addCase('adv:submit-stale', 'validateCommandSubmission', confirm.command, {
    ...confirmContext,
    currentRev: 7,
  })
  addCase('adv:submit-locked', 'validateCommandSubmission', editItem.command, {
    ...editContext,
    lockedScopes: [editItem.command.scope[1]],
  })
  addCase('adv:submit-plan-mismatch', 'validateCommandSubmission', confirm.command, {
    ...confirmContext,
    currentPlanDigest: sha256('other-plan'),
  })
  addCase('adv:submit-plan-absent', 'validateCommandSubmission', confirm.command, (() => {
    const copy = clone(confirmContext) as Record<string, unknown>
    delete copy.currentPlanDigest
    return copy
  })())
  addCase('adv:submit-context-extra', 'validateCommandSubmission', confirm.command, {
    ...confirmContext,
    extra: true,
  })
  addCase('adv:submit-context-bad-scope', 'validateCommandSubmission', confirm.command, {
    ...confirmContext,
    authorizedScope: ['*'],
  })
  addCase('adv:submit-context-bad-digest', 'validateCommandSubmission', confirm.command, {
    ...confirmContext,
    currentPlanDigest: 'short',
  })
  addCase('adv:submit-float-rev', 'validateCommandSubmission', {
    ...confirm.command,
    expectedRev: 3.5,
  }, confirmContext)
  addCase('adv:submit-unknown-field', 'validateCommandSubmission', {
    ...confirm.command,
    extra: true,
  }, confirmContext)

  // Event contract and binding.
  addCase('adv:event-unknown-type', 'validateEvent', { ...confirmEvent, type: 'UnknownEvent' })
  addCase('adv:event-extra', 'validateEvent', { ...confirmEvent, extra: true })
  addCase('adv:event-seq-zero', 'validateEvent', { ...confirmEvent, seq: 0 })
  addCase('adv:event-bad-input-hash', 'validateEvent', { ...confirmEvent, inputHash: 'nope' })
  addCase('adv:event-missing-digest', 'validateEvent', (() => {
    const copy = clone(confirmEvent) as Record<string, unknown>
    delete copy.planDigest
    return copy
  })())
  addCase('adv:event-unknown-body-field', 'validateEvent', {
    ...confirmEvent,
    body: { planRev: 1, extra: true },
  })
  addCase('adv:event-bind-project', 'validateEventForCommand', {
    command: confirm.command,
    event: { ...confirmEvent, projectId: 'proj-other' },
  })
  addCase('adv:event-bind-command', 'validateEventForCommand', {
    command: confirm.command,
    event: { ...confirmEvent, commandId: 'cmd-other' },
  })
  addCase('adv:event-bind-type', 'validateEventForCommand', {
    command: confirm.command,
    event: { ...confirmEvent, type: 'PlanRevised' },
  })
  addCase('adv:event-bind-hash', 'validateEventForCommand', {
    command: confirm.command,
    event: { ...confirmEvent, inputHash: sha256('wrong') },
  })
  addCase('adv:event-bind-digest', 'validateEventForCommand', {
    command: confirm.command,
    event: { ...confirmEvent, planDigest: sha256('other-plan') },
  })
  addCase('adv:event-bind-body', 'validateEventForCommand', {
    command: confirm.command,
    event: { ...confirmEvent, body: rejectItem.command.payload },
  })
  addCase('adv:event-bind-extra', 'validateEventForCommand', {
    command: confirm.command,
    event: { ...confirmEvent, extra: true },
  })

  // IPC requests/responses/SSE/proposals.
  addCase('adv:ipc-unknown-op', 'validateIpcRequest', {
    schemaVersion: '1',
    op: 'DeleteProject',
  })
  addCase('adv:ipc-extra-field', 'validateIpcRequest', {
    ...(ad.ipc.requests[0] as object),
    extra: true,
  })
  addCase('adv:ipc-mode-mismatch', 'validateIpcRequest', {
    ...(ad.ipc.requests[0] as Record<string, unknown>),
    mode: 'audio',
  })
  addCase('adv:ipc-submit-mismatch', 'validateIpcRequest', {
    schemaVersion: '1',
    op: 'SubmitCommand',
    projectId: 'proj-other',
    command: confirm.command,
  })
  addCase('adv:ipc-getmedia-range', 'validateIpcRequest', {
    schemaVersion: '1',
    op: 'GetMedia',
    projectId: ad.project.id,
    versionId: 'ver-sku-1',
    range: { start: 10, end: 10 },
  })
  addCase('adv:ipc-stream-float', 'validateIpcRequest', {
    schemaVersion: '1',
    op: 'StreamEvents',
    projectId: ad.project.id,
    afterSeq: 1.5,
  })
  addCase('adv:ipc-chat-empty-scope', 'validateIpcRequest', {
    ...(chatRequest as Record<string, unknown>),
    scope: [],
  })
  addCase('adv:ipc-chat-auth-not-granted', 'validateChatRequest', {
    ...(chatRequest as Record<string, unknown>),
    scope: [chatContext.authorizedScope[0], 'clip:other'],
  }, chatContext)
  addCase('adv:ipc-chat-auth-missing-project', 'validateChatRequest', {
    ...(chatRequest as Record<string, unknown>),
    scope: [chatContext.authorizedScope[1]],
  }, chatContext)
  addCase('adv:ipc-chat-auth-project-mismatch', 'validateChatRequest', {
    ...(chatRequest as Record<string, unknown>),
    scope: [chatContext.authorizedScope[0], 'project:proj-other'],
  }, chatContext)
  addCase('adv:ipc-res-unknown-status', 'validateIpcResponse', {
    schemaVersion: '1',
    status: 'maybe',
    op: 'GetProject',
  })
  addCase('adv:ipc-res-unknown-op', 'validateIpcResponse', {
    schemaVersion: '1',
    status: 'ok',
    op: 'DeleteProject',
    result: {},
  })
  addCase('adv:ipc-res-extra', 'validateIpcResponse', {
    ...(okSubmit as unknown as Record<string, unknown>),
    extra: true,
  })
  addCase('adv:ipc-res-status-mismatch', 'validateIpcResponse', {
    ...(errorSubmit as unknown as Record<string, unknown>),
    error: { ...(errorSubmit as Extract<IpcResponse, { status: 'error' }>).error, status: 422 },
  })
  addCase('adv:ipc-res-bad-code', 'validateIpcResponse', {
    ...(errorSubmit as unknown as Record<string, unknown>),
    error: { ...(errorSubmit as Extract<IpcResponse, { status: 'error' }>).error, code: 'MAGIC' },
  })
  addCase('adv:ipc-res-empty-eventids', 'validateIpcResponse', {
    ...(okSubmit as unknown as Record<string, unknown>),
    result: { ...okSubmit.result, eventIds: [] },
  })
  addCase('adv:ipc-res-unknown-result-field', 'validateIpcResponse', {
    ...(okSubmit as unknown as Record<string, unknown>),
    result: { ...okSubmit.result, extra: true },
  })
  addCase('adv:ipc-res-error-missing-recovery', 'validateIpcResponse', {
    ...(errorSubmit as unknown as Record<string, unknown>),
    error: (() => {
      const copy = clone((errorSubmit as Extract<IpcResponse, { status: 'error' }>).error) as Record<
        string,
        unknown
      >
      delete copy.recovery
      return copy
    })(),
  })
  addCase('adv:ipc-res-frame-id', 'validateSseFrame', { ...sseFrame, id: '999' })
  addCase('adv:ipc-res-frame-seq-zero', 'validateSseFrame', {
    ...sseFrame,
    data: { ...sseFrame.data, seq: 0 },
  })
  addCase('adv:ipc-res-frame-event', 'validateSseFrame', { ...sseFrame, event: 'other-event' })
  addCase('adv:ipc-res-frame-extra', 'validateSseFrame', { ...sseFrame, extra: true })
  addCase('adv:proposal-unknown-type', 'validateProposal', { ...proposal, type: 'DeleteProject' })
  addCase('adv:proposal-wrong-payload', 'validateProposal', {
    ...proposal,
    type: 'EditClip',
    payload: { field: 'product.price', value: { kind: 'price', currency: 'CNY', minorUnits: 1 } },
  })
  addCase('adv:proposal-empty-id', 'validateProposal', { ...proposal, id: '' })
  addCase('adv:proposal-extra', 'validateProposal', { ...proposal, extra: true })

  // Timebase and conversion boundaries.
  addCase('adv:tb-ntsc', 'computeTimebase', {
    fps: { numerator: 30000, denominator: 1001 },
    sampleRate: 48000,
  })
  addCase('adv:tb-zero-denominator', 'computeTimebase', {
    fps: { numerator: 25, denominator: 0 },
    sampleRate: 48000,
  })
  addCase('adv:tb-zero-numerator', 'computeTimebase', {
    fps: { numerator: 0, denominator: 1 },
    sampleRate: 48000,
  })
  addCase('adv:tb-negative', 'computeTimebase', {
    fps: { numerator: -25, denominator: 1 },
    sampleRate: 48000,
  })
  addCase('adv:tb-float-numerator', 'computeTimebase', {
    fps: { numerator: 25.5, denominator: 1 },
    sampleRate: 48000,
  })
  addCase('adv:tb-float-rate', 'computeTimebase', {
    fps: { numerator: 25, denominator: 1 },
    sampleRate: 48000.5,
  })
  addCase('adv:tb-unsafe-rate', 'computeTimebase', {
    fps: { numerator: 25, denominator: 1 },
    sampleRate: 9007199254740992,
  })
  addCase('adv:tb-overflow', 'computeTimebase', {
    fps: { numerator: 9007199254740991, denominator: 1 },
    sampleRate: 9007199254740991,
  })
  addCase('adv:frames-float-start', 'frameRangeToSpan', {
    startFrame: 150.5,
    endFrame: 225,
    fps: { numerator: 25, denominator: 1 },
    sampleRate: 48000,
  })
  addCase('adv:frames-empty', 'frameRangeToSpan', {
    startFrame: 150,
    endFrame: 150,
    fps: { numerator: 25, denominator: 1 },
    sampleRate: 48000,
  })
  addCase('adv:frames-reversed', 'frameRangeToSpan', {
    startFrame: 225,
    endFrame: 150,
    fps: { numerator: 25, denominator: 1 },
    sampleRate: 48000,
  })
  addCase('adv:frames-negative', 'frameRangeToSpan', {
    startFrame: -1,
    endFrame: 10,
    fps: { numerator: 25, denominator: 1 },
    sampleRate: 48000,
  })
  addCase('adv:frames-overflow', 'frameRangeToSpan', {
    startFrame: 0,
    endFrame: 9007199254740991,
    fps: { numerator: 25, denominator: 1 },
    sampleRate: 48000,
  })
  addCase('adv:frames-bad-fps', 'frameRangeToSpan', {
    startFrame: 0,
    endFrame: 10,
    fps: { numerator: 25, denominator: 0 },
    sampleRate: 48000,
  })

  // Canonical JSON and hash parity over safe integers only.
  for (const [id, value] of [
    ['object-sorted', { b: 1, a: [true, null, 'x'] }],
    ['nested', { z: { y: -6, x: [0, 1, 2] }, a: '值' }],
    ['zero', 0],
    ['negative', -6],
    ['max-safe', 9007199254740991],
    ['min-safe', -9007199254740991],
    ['string-escapes', 'line\n"quote"\\tab\t'],
    ['empty', {}],
  ] as Array<[string, unknown]>) {
    addCase(`adv:canonical:${id}`, 'canonicalJson', value)
  }

  // Strict raw JSON text must reject float ticks and unsafe numbers identically.
  const rawClip = JSON.stringify(baseClip)
  const rawTask = JSON.stringify(baseTask)
  const rawPlanSpec = JSON.stringify(ad.project.spec)
  const rawConfirm = JSON.stringify(confirm.command)
  for (const [id, raw] of [
    ['span-float-start', '{"start":150.0,"end":225}'],
    ['span-float-end', '{"start":0,"end":225.0}'],
    ['span-exponent', '{"start":1.5e2,"end":225}'],
    ['span-unsafe-int', '{"start":0,"end":9007199254740993}'],
    ['span-valid-raw', '{"start":288000,"end":432000}'],
    ['span-negative-valid', '{"start":0,"end":1}'],
    ['span-malformed', '{"start":01,"end":2}'],
  ] as Array<[string, string]>) {
    addCase(`raw:span:${id}`, 'validateSpan', raw)
  }
  addCase(
    'raw:clip-sourcein-float',
    'validateClip',
    rawClip.replace('"sourceIn":0', '"sourceIn":0.0'),
  )
  addCase(
    'raw:clip-transforms-float',
    'validateClip',
    rawClip.replace('"transforms":{', '"transforms":{"opacity":0.5,'),
  )
  addCase(
    'raw:clip-transforms-unsafe',
    'validateClip',
    rawClip.replace('"transforms":{', '"transforms":{"gain":9007199254740993,'),
  )
  addCase('raw:clip-valid', 'validateClip', rawClip)
  addCase(
    'raw:task-planrev-float',
    'validateTask',
    rawTask.replace('"planRev":1', '"planRev":1.0'),
  )
  addCase(
    'raw:command-rev-float',
    'validateCommand',
    rawConfirm.replace('"expectedRev":6', '"expectedRev":6.0'),
  )
  addCase(
    'raw:spec-samplerate-float',
    'validateProjectSpec',
    rawPlanSpec.replace('"sampleRate":48000', '"sampleRate":48000.0'),
  )
  addCase(
    'raw:plan-sourcein-float',
    'validatePlan',
    JSON.stringify(basePlan).replace('"sourceIn":0', '"sourceIn":0.0'),
  )
  addCase(
    'raw:plan-transforms-unsafe',
    'validatePlan',
    JSON.stringify(basePlan).replace('"transforms":{', '"transforms":{"gain":9007199254740993,'),
  )
  addCase(
    'raw:ipc-stream-after-seq-float',
    'validateIpcRequest',
    '{"schemaVersion":"1","op":"StreamEvents","projectId":"proj-ad-umbrella-j1","afterSeq":0.0}',
  )
  const streamRequest = ad.ipc.requests.find((request) => request.op === 'StreamEvents')
  assert.ok(streamRequest)
  addCase('raw:ipc-stream-valid', 'validateIpcRequest', JSON.stringify(streamRequest))
  const rawContext = JSON.stringify(confirmContext)
  addCase(
    'raw:context-current-rev-float',
    'validateCommandSubmission',
    confirm.command,
    rawContext.replace('"currentRev":6', '"currentRev":6.0'),
  )
  addCase('raw:context-valid', 'validateCommandSubmission', confirm.command, rawContext)
  addCase(
    'raw:chat-request-string',
    'validateChatRequest',
    JSON.stringify(chatRequest),
    chatContext,
  )

  for (const [id, value] of [
    ['transforms-unsafe', { ...baseClip, transforms: { opacity: UNSAFE_INT } }],
    ['transforms-unsafe-nested', { ...baseClip, transforms: { nested: { values: [1, UNSAFE_INT] } } }],
    ['transforms-float', { ...baseClip, transforms: { opacity: 0.5 } }],
    ['transforms-safe-negative', { ...baseClip, transforms: { gainDb: -6, fadeMs: 1000 } }],
  ] as Array<[string, unknown]>) {
    addCase(`obj:clip:${id}`, 'validateClip', value)
  }
  addCase('obj:plan:transforms-unsafe', 'validatePlan', {
    ...basePlan,
    clips: basePlan.clips.map((clip) =>
      clip.id === baseClip.id
        ? { ...clip, transforms: { opacity: UNSAFE_INT } }
        : clip,
    ),
  })

  for (const [id, raw] of [
    ['parse-valid', '{"a":1,"b":[-6,0,9007199254740991],"c":"x","d":true,"e":null}'],
    ['parse-float', '{"a":150.0}'],
    ['parse-exponent', '{"a":1e2}'],
    ['parse-unsafe', '{"a":9007199254740993}'],
    ['parse-nested-float', '{"a":{"b":[1,2.0]}}'],
    ['parse-nested-unsafe', '{"a":{"b":[1,9007199254740993]}}'],
    ['parse-leading-zero', '{"a":01}'],
    ['parse-trailing-comma', '{"a":1,}'],
    ['parse-trailing-garbage', '{"a":1} x'],
    ['parse-empty', ''],
    ['parse-float-in-string', '{"a":"150.0"}'],
    ['parse-escaped-string', '{"a":"line\\n\\u4e2d\\""}'],
    ['parse-negative-unsafe', '{"a":-9007199254740993}'],
    ['parse-max-safe-negative', '{"a":-9007199254740991}'],
    ['parse-negative-zero', '{"a":-0}'],
    ['parse-dot-leading', '.5'],
    ['parse-plus', '+1'],
    ['parse-nan', 'NaN'],
    ['parse-array-trailing', '[1,2,]'],
    ['parse-two-values', '{"a":1}{"b":2}'],
    ['parse-unterminated-string', '{"a":"x}'],
    ['parse-invalid-escape', '{"a":"\\x"}'],
    ['parse-duplicate-key', '{"a":1,"a":2}'],
    ['parse-dotted-key', '{"a.b":1}'],
    ['parse-unicode-key', '{"中":1}'],
    ['parse-float-bound-high', '{"a":9007199254740991.0}'],
    ['parse-float-over-high', '{"a":9007199254740992.0}'],
    ['parse-exponent-over', '{"a":1e16}'],
    ['parse-exponent-infinite', '{"a":1e309}'],
    ['parse-underflow', '{"a":1e-400}'],
    ['parse-min-subnormal', '{"a":5e-324}'],
    ['parse-zero-exponent', '{"a":0e100}'],
    ['parse-neg-zero-float', '{"a":-0.0}'],
    ['parse-negative-max-float', '{"a":-9007199254740991.0}'],
    ['parse-float-scalar', '1.0'],
    ['parse-scientific-scalar', '1.5e2'],
    ['parse-lone-surrogate-string', '{"a":"\ud800"}'],
  ] as Array<[string, string]>) {
    addCase(`raw:${id}`, 'parseContractJson', raw)
  }

  for (const [id, typeName, text] of [
    ['span-float', 'Span', '{"start":150.0,"end":225}'],
    ['span-valid', 'Span', '{"start":0,"end":1}'],
    ['clip-float', 'Clip', rawClip.replace('"sourceIn":0', '"sourceIn":0.0')],
    ['task-float', 'Task', rawTask.replace('"planRev":1', '"planRev":1.0')],
    ['command-float', 'Command', rawConfirm.replace('"expectedRev":6', '"expectedRev":6.0')],
    ['spec-float', 'ProjectSpec', rawPlanSpec.replace('"sampleRate":48000', '"sampleRate":48000.0')],
    ['plan-unsafe', 'Plan', JSON.stringify(basePlan).replace('"transforms":{', '"transforms":{"gain":9007199254740993,')],
    ['unknown-type', 'NoSuchType', '{"start":0,"end":1}'],
    ['non-string', 'Span', 150],
  ] as Array<[string, string, unknown]>) {
    addCase(`raw:validateRaw:${id}`, 'validateRawJson', { typeName, text })
  }

  addCase('adv:error-event-mismatch-ok', 'validateIpcResponse', {
    schemaVersion: '1',
    status: 'error',
    op: 'SubmitCommand',
    error: {
      code: 'EVENT_CONTRACT_MISMATCH',
      status: 422,
      message: 'event does not match command',
      object: confirm.command.id,
      recovery: 'rebuild the event from the submitted command and replay',
    },
  })
  addCase('adv:error-event-mismatch-status', 'validateIpcResponse', {
    schemaVersion: '1',
    status: 'error',
    op: 'SubmitCommand',
    error: {
      code: 'EVENT_CONTRACT_MISMATCH',
      status: 409,
      message: 'event does not match command',
      object: confirm.command.id,
      recovery: 'rebuild the event from the submitted command and replay',
    },
  })

  // Depth limits, raw/object parity and safe finite floats.
  const nestedArray = (depth: number): unknown => {
    let value: unknown = 1
    for (let index = 0; index < depth; index += 1) value = [value]
    return value
  }
  for (const depth of [255, 256, 257, 5000]) {
    addCase(
      `raw:depth:${depth}`,
      'parseContractJson',
      `${'['.repeat(depth)}1${']'.repeat(depth)}`,
    )
  }
  for (const totalDepth of [256, 257]) {
    const deepClip = {
      ...baseClip,
      transforms: { nested: nestedArray(totalDepth - 2) },
    }
    addCase(`obj:clip:depth:${totalDepth}`, 'validateClip', deepClip)
    addCase(`raw:clip:depth:${totalDepth}`, 'validateClip', JSON.stringify(deepClip))
  }
  const exactBytes = 1_000_000
  addCase('raw:bytes:exact', 'parseContractJson', `{"a":"${'x'.repeat(exactBytes - 8)}"}`)
  addCase('raw:bytes:over', 'parseContractJson', `{"a":"${'x'.repeat(exactBytes - 7)}"}`)
  const bytesBase = { ...baseClip, transforms: { pad: '' } }
  const bytesBaseLength = Buffer.byteLength(JSON.stringify(bytesBase), 'utf8')
  const clipBytesExact = {
    ...baseClip,
    transforms: { pad: 'x'.repeat(exactBytes - bytesBaseLength) },
  }
  const clipBytesOver = {
    ...baseClip,
    transforms: { pad: 'x'.repeat(exactBytes + 1 - bytesBaseLength) },
  }
  addCase('obj:clip:bytes:exact', 'validateClip', clipBytesExact)
  addCase('obj:clip:bytes:over', 'validateClip', clipBytesOver)
  addCase('raw:clip:bytes:exact', 'validateClip', JSON.stringify(clipBytesExact))
  addCase('raw:clip:bytes:over', 'validateClip', JSON.stringify(clipBytesOver))

  const floatTransforms = {
    opacity: 0.5,
    gain: 1.0,
    fade: 1e-7,
    mix: 1.5e2,
    neg: -0.5,
    nested: [0.1, 1e-6, 1.2e-7],
  }
  const floatClip = { ...baseClip, transforms: floatTransforms }
  addCase('obj:clip:floats', 'validateClip', floatClip)
  addCase(
    'raw:clip:floats',
    'validateClip',
    JSON.stringify(baseClip).replace(
      /"transforms":\{[^}]*\}/u,
      `"transforms":${JSON.stringify(floatTransforms)}`,
    ),
  )
  addCase(
    'raw:floats:parse',
    'parseContractJson',
    '{"a":1.5e2,"b":0.5,"c":1e-7,"d":-0.0,"e":1.0}',
  )
  addCase(
    'planDigest:floats',
    'computePlanDigest',
    {
      ...basePlan,
      clips: basePlan.clips.map((clip) =>
        clip.id === baseClip.id ? { ...clip, transforms: floatTransforms } : clip,
      ),
    },
  )

  // Unknown lone-surrogate keys must report unknown-field, never UnicodeEncodeError.
  const loneKey = '\ud800'
  const rawSpanLone = '{"start":0,"end":1,"\\ud800":1}'
  addCase('adv:span-object-lone-key', 'validateSpan', { start: 0, end: 1, [loneKey]: 1 })
  addCase('adv:span-object-lone-key-order', 'validateSpan', {
    start: 0,
    end: 1,
    [loneKey]: 1,
    a: 2,
  })
  addCase('adv:span-raw-lone-key', 'validateSpan', rawSpanLone)
  addCase('adv:validateRaw-span-lone-key', 'validateRawJson', {
    typeName: 'Span',
    text: rawSpanLone,
  })
  addCase(
    'adv:submit-object-lone-key',
    'validateCommandSubmission',
    { ...confirm.command, [loneKey]: 1 },
    confirmContext,
  )
  addCase(
    'adv:submit-raw-lone-key',
    'validateCommandSubmission',
    `${JSON.stringify(confirm.command).slice(0, -1)},"\\ud800":1}`,
    confirmContext,
  )
  addCase(
    'adv:submit-context-lone-key',
    'validateCommandSubmission',
    confirm.command,
    { ...confirmContext, [loneKey]: 1 },
  )
}

test('TypeScript and Python validators return identical verdicts on the same inputs', () => {
  const fixtures = [
    ['ad', loadFixture('ad-umbrella-12s.json')],
    ['audio', loadFixture('audio-only-17s.json')],
    ['media', loadFixture('media-adaptation.json')],
  ] as Array<[string, Fixture]>
  for (const [label, fixture] of fixtures) addFixtureCases(fixture, label)
  addAdversarialCases()
  assert.ok(cases.length > 150, `expected broad shared vector set, got ${cases.length}`)

  const tsVerdicts = cases.map((entry) => {
    let result: unknown
    switch (entry.fn) {
      case 'validateSpan':
        result = validateSpan(entry.input)
        break
      case 'validateRef':
        result = validateRef(entry.input)
        break
      case 'validateClip':
        result = validateClip(entry.input)
        break
      case 'validateLink':
        result = validateLink(entry.input)
        break
      case 'validateTask':
        result = validateTask(entry.input)
        break
      case 'validatePlan':
        result = validatePlan(entry.input)
        break
      case 'validateProjectSpec':
        result = validateProjectSpec(entry.input)
        break
      case 'validateProjectProjection':
        result = validateProjectProjection(entry.input)
        break
      case 'validateCommandResult':
        result = validateCommandResult(entry.input)
        break
      case 'validateCommand':
        result = validateCommand(entry.input)
        break
      case 'validateEvent':
        result = validateEvent(entry.input)
        break
      case 'validateProposal':
        result = validateProposal(entry.input)
        break
      case 'validateIpcRequest':
        result = validateIpcRequest(entry.input)
        break
      case 'validateIpcResponse':
        result = validateIpcResponse(entry.input)
        break
      case 'validateSseFrame':
        result = validateSseFrame(entry.input)
        break
      case 'validateCommandSubmission':
        result = validateCommandSubmission(entry.input, entry.context)
        break
      case 'validateEventForCommand': {
        const pair = entry.input as { command: unknown; event: unknown }
        result = validateEventForCommand(pair.command, pair.event)
        break
      }
      case 'validateChatRequest':
        result = validateChatRequest(entry.input, entry.context)
        break
      case 'parseContractJson':
        result = parseContractJson(entry.input)
        break
      case 'validateRawJson': {
        const input = entry.input as { typeName: unknown; text: unknown }
        result = validateRawJson(input.typeName, input.text)
        break
      }
      case 'computeTimebase': {
        const input = entry.input as {
          fps: unknown
          sampleRate: unknown
        }
        result = computeTimebase(input.fps, input.sampleRate)
        break
      }
      case 'frameRangeToSpan': {
        const input = entry.input as {
          startFrame: unknown
          endFrame: unknown
          fps: unknown
          sampleRate: unknown
        }
        result = frameRangeToSpan(input.startFrame, input.endFrame, input.fps, input.sampleRate)
        break
      }
      case 'computeInputHash':
        result = computeInputHash(entry.input)
        break
      case 'computePlanDigest':
        result = computePlanDigest(entry.input)
        break
      case 'canonicalJson':
        result = canonicalJson(entry.input)
        break
      case 'decideIdempotency': {
        const input = entry.input as { existingInputHash: string | null; command: unknown }
        result = decideIdempotency(input.existingInputHash, input.command)
        break
      }
    }
    return normalizeForJson(asVerdict(result))
  })

  const pythonPath = [portsPythonSrc, process.env.PYTHONPATH].filter(Boolean).join(delimiter)
  const python = spawnSync('uv', ['run', '--locked', '--group', 'dev', 'python', '-m', 'mixstudio_ports'], {
    cwd: worktreeRoot,
    input: JSON.stringify({ cases }),
    encoding: 'utf8',
    timeout: 180_000,
    maxBuffer: 32 * 1024 * 1024,
    windowsHide: true,
    env: { ...process.env, PYTHONPATH: pythonPath, PYTHONUTF8: '1' },
  })
  assert.equal(python.error, undefined, String(python.error))
  assert.equal(python.status, 0, `python exited ${String(python.status)}: ${python.stderr}`)
  const parsed = JSON.parse(python.stdout) as {
    results: Array<{ id: string; verdict: unknown }>
  }
  assert.equal(parsed.results.length, cases.length, 'python result count')
  for (let index = 0; index < cases.length; index += 1) {
    const entry = cases[index] as CrossCase
    const pyResult = parsed.results[index]
    assert.ok(pyResult, `missing python result ${entry.id}`)
    assert.equal(pyResult.id, entry.id, `python result order at ${entry.id}`)
    assert.deepEqual(pyVerdict(pyResult.verdict), tsVerdicts[index], `verdict mismatch for ${entry.id}`)
  }
})

function normalizeForJson(value: unknown): unknown {
  return JSON.parse(JSON.stringify(value)) as unknown
}

function asVerdict(result: unknown): unknown {
  if (
    typeof result === 'object' &&
    result !== null &&
    typeof (result as { ok?: unknown }).ok === 'boolean'
  ) {
    return result
  }
  return { ok: true, value: result }
}

function pyVerdict(value: unknown): unknown {
  return value
}
