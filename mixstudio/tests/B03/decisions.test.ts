import assert from 'node:assert/strict'
import test from 'node:test'
import { guardTransition } from '@kaicreator/de-core/task-policy'
import {
  applyTaskProposal,
  assessTaskData,
  createDerivedTaskProposal,
  createTaskScope,
  digestTaskTemplate,
  guardTaskTransition,
  planTaskMemory,
  planTaskRoutes,
  prefillTaskProposal,
  validateTaskTemplate,
} from '../../packages/elements/src/index.ts'
import type { TaskSnapshot } from '../../packages/elements/src/index.ts'
import {
  ALL_TASKS,
  DAY,
  DEFINITIONS,
  HOUR,
  PRICE_BINDINGS,
  PRICE_CATALOG,
  PRICE_FIXTURES,
  T0,
  UM_ACTIVE_PLAN,
  UM_COMPLETED_PRICE,
  UM_WAITING_AUDIO,
  memoryRecord,
  priceFact,
  priceProposal,
  priceProposalPolicy,
  priceRequirement,
  priceSchema,
  productPriceContract,
  signedPriceTemplate,
  umbrellaScope,
} from './fixtures.ts'

function must<T>(value: T | undefined, label: string): T {
  assert.ok(value !== undefined, `expected ${label}`)
  return value
}

function expectCode(action: () => unknown, code: string): void {
  let thrown: unknown
  try {
    action()
  } catch (error) {
    thrown = error
  }
  assert.ok(thrown, `expected coded error ${code}`)
  assert.equal((thrown as { code?: string }).code, code, String(thrown))
}

function reasonFor(
  result: { reasons: Array<{ id: string; code: string }> },
  id: string,
): string | undefined {
  return result.reasons.find((entry) => entry.id === id)?.code
}

test('route: real task IDs drive current pass-through, updates, new tasks and terminal read-only', () => {
  const scope = umbrellaScope()
  const before = scope.listTasks().length

  const current = planTaskRoutes(scope, {
    messageId: 'msg-route-1',
    origin: 'task-chat:task-ad-plan-1',
    text: '继续当前任务',
    currentTaskId: 'task-ad-plan-1',
    segments: [
      {
        key: 'seg-0',
        op: 'continue',
        start: 0,
        end: 6,
        targetTaskIds: [],
        resolution: 'EXPLICIT_CURRENT',
      },
    ],
  })
  assert.equal(current.projectId, 'proj-umbrella')
  assert.equal(current.plan.kind, 'PASS_THROUGH')
  const continued = must(current.plan.rows[0], 'continue row')
  assert.equal(continued.decision, 'PASS_THROUGH')
  assert.equal(continued.reason, 'current_continue')
  assert.equal(continued.target, 'task-ad-plan-1')
  assert.equal(continued.expectedRevision, 3)

  const update = planTaskRoutes(scope, {
    messageId: 'msg-route-2',
    origin: 'task-chat:task-ad-plan-1',
    text: '把第三镜改为雨景',
    currentTaskId: 'task-ad-plan-1',
    segments: [
      {
        key: 'seg-0',
        op: 'update',
        start: 0,
        end: 8,
        targetTaskIds: ['task-ad-shot-3'],
        resolution: 'EXPLICIT_TARGET',
        patchRef: 'patch-shot-3',
      },
    ],
  })
  const updated = must(update.plan.rows[0], 'update row')
  assert.equal(updated.decision, 'UPDATE_EXISTING')
  assert.equal(updated.target, 'task-ad-shot-3')
  assert.equal(updated.expectedRevision, 2)
  assert.equal(updated.patchRef, 'patch-shot-3')

  const created = planTaskRoutes(scope, {
    messageId: 'msg-route-3',
    origin: 'router:proj-umbrella',
    text: '再建一个价签任务',
    segments: [
      {
        key: 'seg-0',
        op: 'new',
        start: 0,
        end: 8,
        targetTaskIds: [],
        resolution: 'NONE',
        definitionId: 'price-label',
      },
    ],
  })
  assert.equal(created.plan.kind, 'NEW_TASK')
  assert.equal(must(created.plan.rows[0], 'new row').definitionRef, 'price-label')

  // A foreign-project task ID is not visible: the router hides it and cannot target it.
  const foreign = planTaskRoutes(scope, {
    messageId: 'msg-route-4',
    origin: 'router:proj-umbrella',
    text: '改这个音频任务',
    segments: [
      {
        key: 'seg-0',
        op: 'update',
        start: 0,
        end: 7,
        targetTaskIds: ['task-audio-plan-1'],
        resolution: 'EXPLICIT_TARGET',
      },
    ],
  })
  assert.equal(foreign.plan.kind, 'CLARIFY')
  const hidden = must(foreign.plan.rows[0], 'hidden row')
  assert.equal(hidden.reason, 'hidden_target')
  assert.equal(hidden.target, undefined)
  assert.equal(JSON.stringify(foreign.plan).includes('task-audio-plan-1'), false)

  // Completed tasks are read-only for writes, and explicit reads are marked read-only.
  const terminalUpdate = planTaskRoutes(scope, {
    messageId: 'msg-route-5',
    origin: 'task-chat:task-ad-plan-1',
    text: '改价签',
    segments: [
      {
        key: 'seg-0',
        op: 'update',
        start: 0,
        end: 3,
        targetTaskIds: ['task-ad-price-tag'],
        resolution: 'EXPLICIT_TARGET',
      },
    ],
  })
  const closed = must(terminalUpdate.plan.rows[0], 'terminal update row')
  assert.equal(closed.decision, 'READ_ONLY')
  assert.equal(closed.reason, 'terminated_task')
  assert.equal(closed.target, 'task-ad-price-tag')
  assert.equal(closed.expectedRevision, 5)

  const terminalRead = planTaskRoutes(scope, {
    messageId: 'msg-route-6',
    origin: 'router:proj-umbrella',
    text: '查看价签结果',
    segments: [
      {
        key: 'seg-0',
        op: 'read',
        start: 0,
        end: 6,
        targetTaskIds: ['task-ad-price-tag'],
        resolution: 'EXPLICIT_TARGET',
      },
    ],
  })
  const readOnly = must(terminalRead.plan.rows[0], 'terminal read row')
  assert.equal(readOnly.decision, 'READ_ONLY')
  assert.equal(readOnly.reason, 'read_only')

  // Routing a foreign current task fails closed before any DE call.
  expectCode(
    () =>
      planTaskRoutes(scope, {
        messageId: 'msg-route-7',
        origin: 'router:proj-umbrella',
        text: '继续当前任务',
        currentTaskId: 'task-audio-plan-1',
        segments: [
          {
            key: 'seg-0',
            op: 'continue',
            start: 0,
            end: 6,
            resolution: 'EXPLICIT_CURRENT',
          },
        ],
      }),
    'DENIED',
  )
  expectCode(
    () =>
      planTaskRoutes(scope, {
        messageId: 'msg-route-8',
        origin: 'router:proj-umbrella',
        text: '继续当前任务',
        currentTaskId: 'task-missing',
        segments: [{ key: 'seg-0', op: 'continue', start: 0, end: 6 }],
      }),
    'NOT_FOUND',
  )

  // Planning a route never creates or mutates tasks.
  assert.equal(scope.listTasks().length, before)
  assert.deepEqual(
    scope.listTasks().map((task) => task.taskId),
    ['task-ad-plan-1', 'task-ad-shot-3', 'task-ad-price-tag', 'task-ad-audio-mix'],
  )
})

test('transition: task-policy guards real task instances and closes terminal writes', () => {
  const scope = umbrellaScope()
  const template = signedPriceTemplate()

  const ask = guardTaskTransition(scope, {
    taskId: 'task-ad-plan-1',
    event: { kind: 'ask', expectedRevision: 3 },
    template,
    now: T0,
  })
  assert.equal(ask.allowed, true)
  assert.equal(ask.reason, 'WAITING_USER')
  assert.equal(ask.nextPhase, 'waitingUser')
  assert.equal(ask.expectedRevision, 3)

  const finishWithoutEvidence = guardTaskTransition(scope, {
    taskId: 'task-ad-plan-1',
    event: { kind: 'finish', expectedRevision: 3 },
    template,
    now: T0,
  })
  assert.equal(finishWithoutEvidence.allowed, false)
  assert.equal(finishWithoutEvidence.reason, 'EVIDENCE_MISSING')

  const finish = guardTaskTransition(scope, {
    taskId: 'task-ad-plan-1',
    event: {
      kind: 'finish',
      expectedRevision: 3,
      evidenceRefs: ['price-review-receipt'],
    },
    template,
    now: T0,
  })
  assert.equal(finish.allowed, true)
  assert.equal(finish.reason, 'COMPLETED')
  assert.equal(finish.nextPhase, 'completed')

  // Terminal phases close every write, even when the revision is stale or retry/cancel is requested.
  for (const kind of ['edit', 'retry', 'cancel', 'finish']) {
    const closed = guardTaskTransition(scope, {
      taskId: 'task-ad-price-tag',
      event: { kind, expectedRevision: 5 },
      template,
      now: T0,
    })
    assert.equal(closed.allowed, false, kind)
    assert.equal(closed.reason, 'CLOSED', kind)
    assert.equal(closed.expectedRevision, 5)
  }
  const staleClosed = guardTaskTransition(scope, {
    taskId: 'task-ad-price-tag',
    event: { kind: 'edit', expectedRevision: 4 },
    template,
    now: T0,
  })
  assert.equal(staleClosed.reason, 'CLOSED')

  const stale = guardTaskTransition(scope, {
    taskId: 'task-ad-plan-1',
    event: { kind: 'ask', expectedRevision: 2 },
    template,
    now: T0,
  })
  assert.equal(stale.allowed, false)
  assert.equal(stale.reason, 'STALE')

  const timeout = guardTaskTransition(scope, {
    taskId: 'task-ad-audio-mix',
    event: { kind: 'timeout', expectedRevision: 1 },
    template,
    now: T0,
  })
  assert.equal(timeout.allowed, true)
  assert.equal(timeout.reason, 'TIMED_OUT')
  assert.equal(timeout.nextPhase, 'failedRecoverable')

  // Retry budgets, run references and timeout deadlines match direct guardTransition.
  const retryTemplate = template
  const retryBase: TaskSnapshot = {
    ...UM_ACTIVE_PLAN,
    taskId: 'task-ad-retry-1',
    revision: 7,
    phase: 'failedRecoverable',
    state: 'failedRecoverable',
    allowedOps: ['continue', 'read', 'follow', 'cancel'],
    attempts: 1,
    runRef: 'run-prev-1',
  }
  const timeoutWait: TaskSnapshot = {
    ...UM_WAITING_AUDIO,
    taskId: 'task-ad-wait-deadline',
    revision: 2,
    deadlineAt: T0 + 5000,
  }
  const untilWait: TaskSnapshot = {
    ...UM_WAITING_AUDIO,
    taskId: 'task-ad-wait-until',
    revision: 2,
    waitingUntil: T0 + 6000,
  }
  const sinceWait: TaskSnapshot = {
    ...UM_WAITING_AUDIO,
    taskId: 'task-ad-wait-since',
    revision: 2,
    waitingSince: T0 - 500,
  }
  const retryVariant = (taskId: string, extra: Partial<TaskSnapshot>): TaskSnapshot => ({
    ...UM_ACTIVE_PLAN,
    taskId,
    revision: 7,
    phase: 'failedRecoverable',
    state: 'failedRecoverable',
    allowedOps: ['continue', 'read', 'follow', 'cancel'],
    ...extra,
  })
  const retryAttemptTask = retryVariant('task-ad-retry-attempt', { attempt: 2 })
  const retryCountTask = retryVariant('task-ad-retry-count', { retryCount: 1 })
  const retryLastTask = retryVariant('task-ad-retry-last', { lastRunRef: 'run-prev-2' })
  const extraScope = createTaskScope({
    projectId: 'proj-umbrella',
    tasks: [
      retryBase,
      retryAttemptTask,
      retryCountTask,
      retryLastTask,
      timeoutWait,
      untilWait,
      sinceWait,
    ],
    definitions: DEFINITIONS,
  })
  const directTransition = (
    task: TaskSnapshot,
    event: { kind: string; expectedRevision: number; runRef?: string },
    now: number,
    transitionTemplate: Record<string, unknown>,
  ) =>
    guardTransition({
      instance: {
        taskId: task.taskId,
        revision: task.revision,
        phase: task.phase,
        state: task.state ?? task.phase,
        ...(task.attempts !== undefined ? { attempts: task.attempts } : {}),
        ...(task.attempt !== undefined ? { attempt: task.attempt } : {}),
        ...(task.retryCount !== undefined ? { retryCount: task.retryCount } : {}),
        ...(task.runRef !== undefined ? { runRef: task.runRef } : {}),
        ...(task.lastRunRef !== undefined ? { lastRunRef: task.lastRunRef } : {}),
        ...(task.deadlineAt !== undefined ? { deadlineAt: task.deadlineAt } : {}),
        ...(task.waitingUntil !== undefined ? { waitingUntil: task.waitingUntil } : {}),
        ...(task.waitingSince !== undefined ? { waitingSince: task.waitingSince } : {}),
      },
      event: {
        kind: event.kind,
        taskId: task.taskId,
        expectedRevision: event.expectedRevision,
        ...(event.runRef !== undefined ? { runRef: event.runRef } : {}),
      },
      template: transitionTemplate,
      now,
    })
  const parityTransition = (
    task: TaskSnapshot,
    event: { kind: string; expectedRevision: number; runRef?: string },
    now = T0,
    transitionTemplate: Record<string, unknown> = retryTemplate,
  ) => {
    const got = guardTaskTransition(extraScope, {
      taskId: task.taskId,
      event,
      template: transitionTemplate,
      now,
    })
    assert.deepEqual(got, directTransition(task, event, now, transitionTemplate))
    return got
  }

  const retryAllowed = parityTransition(retryBase, {
    kind: 'retry',
    expectedRevision: 7,
    runRef: 'run-next-1',
  })
  assert.equal(retryAllowed.allowed, true)
  assert.equal(retryAllowed.nextPhase, 'active')

  const retryLimit = parityTransition(retryAttemptTask, {
    kind: 'retry',
    expectedRevision: 7,
    runRef: 'run-next-2',
  })
  assert.equal(retryLimit.allowed, false)
  assert.equal(retryLimit.reason, 'RETRY_LIMIT')

  const retryCountLimit = parityTransition(retryCountTask, {
    kind: 'retry',
    expectedRevision: 7,
    runRef: 'run-next-3',
  })
  assert.equal(retryCountLimit.allowed, false)
  assert.equal(retryCountLimit.reason, 'RETRY_LIMIT')

  const retryReused = parityTransition(retryBase, {
    kind: 'retry',
    expectedRevision: 7,
    runRef: 'run-prev-1',
  })
  assert.equal(retryReused.allowed, false)
  assert.equal(retryReused.reason, 'RUN_REUSED')

  const lastRunReused = parityTransition(retryLastTask, {
    kind: 'retry',
    expectedRevision: 7,
    runRef: 'run-prev-2',
  })
  assert.equal(lastRunReused.allowed, false)
  assert.equal(lastRunReused.reason, 'RUN_REUSED')

  const earlyDeadline = parityTransition(
    timeoutWait,
    { kind: 'timeout', expectedRevision: 2 },
    T0 + 4999,
  )
  assert.equal(earlyDeadline.allowed, false)
  assert.equal(earlyDeadline.reason, 'TIMEOUT_NOT_DUE')
  const dueDeadline = parityTransition(
    timeoutWait,
    { kind: 'timeout', expectedRevision: 2 },
    T0 + 5000,
  )
  assert.equal(dueDeadline.allowed, true)
  assert.equal(dueDeadline.reason, 'TIMED_OUT')

  const earlyUntil = parityTransition(untilWait, { kind: 'timeout', expectedRevision: 2 }, T0 + 5999)
  assert.equal(earlyUntil.reason, 'TIMEOUT_NOT_DUE')
  const dueUntil = parityTransition(untilWait, { kind: 'timeout', expectedRevision: 2 }, T0 + 6000)
  assert.equal(dueUntil.reason, 'TIMED_OUT')

  const sinceTemplate = signedPriceTemplate()
  const sinceTransitions = must(
    sinceTemplate.transitions as Array<Record<string, unknown>> | undefined,
    'template transitions',
  )
  sinceTemplate.transitions = sinceTransitions.map((entry) =>
    entry.from === 'waitingUser' && entry.kind === 'timeout'
      ? { ...entry, timeoutMs: 1000 }
      : entry,
  )
  const earlySince = parityTransition(
    sinceWait,
    { kind: 'timeout', expectedRevision: 2 },
    T0 + 499,
    sinceTemplate,
  )
  assert.equal(earlySince.reason, 'TIMEOUT_NOT_DUE')
  const dueSince = parityTransition(
    sinceWait,
    { kind: 'timeout', expectedRevision: 2 },
    T0 + 500,
    sinceTemplate,
  )
  assert.equal(dueSince.reason, 'TIMED_OUT')

  expectCode(
    () =>
      guardTaskTransition(scope, {
        taskId: 'task-audio-plan-1',
        event: { kind: 'ask', expectedRevision: 4 },
        template,
        now: T0,
      }),
    'DENIED',
  )
  expectCode(
    () =>
      guardTaskTransition(scope, {
        taskId: 'task-missing',
        event: { kind: 'ask', expectedRevision: 0 },
        template,
        now: T0,
      }),
    'NOT_FOUND',
  )
})

test('proposal: edit/preview/confirm yields a createIntent without creating tasks', () => {
  const scope = umbrellaScope()
  const policy = priceProposalPolicy()
  const before = scope.listTasks().length

  const edited = applyTaskProposal({
    proposal: priceProposal(),
    event: {
      kind: 'edit',
      expectedRevision: 0,
      requestId: 'req-edit-1',
      patch: { priceMinor: 9900 },
    },
    now: T0,
    policy,
  })
  assert.deepEqual(edited.issues, [])
  assert.equal(edited.next.status, 'draft')
  assert.equal(edited.next.revision, 1)
  assert.deepEqual(edited.next.values, { priceMinor: 9900, currency: 'CNY' })
  assert.equal(edited.createIntent, undefined)

  const earlyConfirm = applyTaskProposal({
    proposal: edited.next,
    event: { kind: 'confirm', expectedRevision: 1, requestId: 'req-confirm-early' },
    now: T0,
    policy,
  })
  assert.equal(must(earlyConfirm.issues[0], 'early confirm issue').code, 'PREVIEW_REQUIRED')
  assert.equal(earlyConfirm.createIntent, undefined)
  assert.equal(earlyConfirm.next.status, 'draft')

  const previewed = applyTaskProposal({
    proposal: edited.next,
    event: {
      kind: 'preview',
      expectedRevision: 1,
      requestId: 'req-preview-1',
      reviewRef: 'review-price-1',
    },
    now: T0,
    policy,
  })
  assert.deepEqual(previewed.issues, [])
  assert.equal(previewed.next.status, 'previewed')
  assert.equal(previewed.next.revision, 2)
  assert.equal(must(previewed.next.review as { ref?: string } | undefined, 'review').ref, 'review-price-1')

  const confirmed = applyTaskProposal({
    proposal: previewed.next,
    event: {
      kind: 'confirm',
      expectedRevision: 2,
      requestId: 'req-confirm-1',
      reviewRef: 'review-price-1',
    },
    now: T0,
    policy,
  })
  assert.deepEqual(confirmed.issues, [])
  assert.equal(confirmed.next.status, 'consumed')
  assert.equal(confirmed.next.revision, 3)
  const intent = must(confirmed.createIntent, 'createIntent')
  assert.equal(intent.proposalId, 'proposal-price-1')
  assert.equal(intent.proposalRevision, 2)
  assert.deepEqual(intent.values, { priceMinor: 9900, currency: 'CNY' })
  assert.equal(intent.idempotencyKey, 'proposal:proposal-price-1:r2')
  assert.equal(intent.reviewRef, 'review-price-1')
  const serialized = JSON.stringify(intent)
  for (const forbidden of ['token', 'execute', 'authorization', 'approval', 'capabilities', 'pendingAction']) {
    assert.equal(serialized.includes(forbidden), false, forbidden)
  }

  // Replaying the same request returns the original receipt, not a second intent.
  const replay = applyTaskProposal({
    proposal: confirmed.next,
    event: {
      kind: 'confirm',
      expectedRevision: 2,
      requestId: 'req-confirm-1',
      reviewRef: 'review-price-1',
    },
    now: T0,
    policy,
  })
  assert.deepEqual(replay.createIntent, intent)
  assert.equal(replay.next.status, 'consumed')

  const afterConsumed = applyTaskProposal({
    proposal: confirmed.next,
    event: {
      kind: 'edit',
      expectedRevision: 3,
      requestId: 'req-edit-after',
      patch: { priceMinor: 100 },
    },
    now: T0,
    policy,
  })
  assert.equal(must(afterConsumed.issues[0], 'consumed issue').code, 'ALREADY_CONSUMED')
  assert.equal(afterConsumed.createIntent, undefined)

  // Confirm emits an intent for the host transaction; this adapter never creates the task itself.
  assert.equal(scope.listTasks().length, before)

  const cancelled = applyTaskProposal({
    proposal: priceProposal(),
    event: { kind: 'cancel', expectedRevision: 0, requestId: 'req-cancel-1' },
    now: T0,
    policy,
  })
  assert.equal(cancelled.next.status, 'cancelled')
  const editCancelled = applyTaskProposal({
    proposal: cancelled.next,
    event: {
      kind: 'edit',
      expectedRevision: 1,
      requestId: 'req-edit-cancelled',
      patch: { priceMinor: 100 },
    },
    now: T0,
    policy,
  })
  assert.equal(must(editCancelled.issues[0], 'cancelled issue').code, 'CANCELLED')

  const expired = applyTaskProposal({
    proposal: priceProposal({ expiresAt: T0 - 1 }),
    event: { kind: 'preview', expectedRevision: 0, requestId: 'req-expired' },
    now: T0,
    policy,
  })
  assert.equal(expired.next.status, 'expired')
  assert.equal(must(expired.issues[0], 'expired issue').code, 'EXPIRED')

  // Enum values are enforced by the schema; JPY is rejected at edit, preview and confirm.
  const jpyEdit = applyTaskProposal({
    proposal: priceProposal(),
    event: {
      kind: 'edit',
      expectedRevision: 0,
      requestId: 'req-edit-jpy',
      patch: { currency: 'JPY' },
    },
    now: T0,
    policy,
  })
  assert.ok(
    jpyEdit.issues.some((issue) => issue.path === 'currency' && issue.code === 'ENUM'),
  )
  const jpyPreview = applyTaskProposal({
    proposal: jpyEdit.next,
    event: {
      kind: 'preview',
      expectedRevision: jpyEdit.next.revision,
      requestId: 'req-preview-jpy',
    },
    now: T0,
    policy,
  })
  assert.ok(
    jpyPreview.issues.some((issue) => issue.path === 'currency' && issue.code === 'ENUM'),
  )
  const jpyReviewRef = must(jpyPreview.next.review, 'jpy review').ref as string
  const jpyConfirm = applyTaskProposal({
    proposal: jpyPreview.next,
    event: {
      kind: 'confirm',
      expectedRevision: jpyPreview.next.revision,
      requestId: 'req-confirm-jpy',
      reviewRef: jpyReviewRef,
    },
    now: T0,
    policy,
  })
  assert.equal(jpyConfirm.createIntent, undefined)
  assert.ok(jpyConfirm.issues.some((issue) => issue.code === 'INVALID_FIELDS'))
  assert.ok(
    jpyConfirm.issues.some((issue) => issue.path === 'currency' && issue.code === 'ENUM'),
  )
})

test('proposal: history continuation inherits whitelisted values only and rejects authorization inheritance', () => {
  const scope = umbrellaScope()
  const broad = [
    'priceMinor',
    'currency',
    'token',
    'execute',
    'authorization',
  ]
  const derived = createDerivedTaskProposal(scope, {
    id: 'proposal-derived-1',
    definitionRef: { definitionId: 'price-label', version: '1.0.0' },
    schemaVersion: '1',
    source: { messageId: 'msg-follow-1', key: 'msg-follow-1:seg:0' },
    sourceTaskId: 'task-ad-price-tag',
    contextVersion: 'ctx-price-v2',
    expiresAt: T0 + HOUR,
    schema: priceSchema(),
    policy: priceProposalPolicy(broad),
    defaults: { priceMinor: 12900, currency: 'CNY' },
  })

  const forbidden = derived.issues.filter((issue) => issue.code === 'INHERIT_FORBIDDEN')
  assert.deepEqual(
    forbidden.map((issue) => issue.path).sort(),
    ['authorization', 'execute', 'token'],
  )
  assert.deepEqual(derived.proposal.values, { priceMinor: 12900, currency: 'CNY' })
  assert.deepEqual(derived.proposal.fieldSources, {
    priceMinor: 'inherited',
    currency: 'inherited',
  })
  const derivedFrom = must(
    derived.proposal.derivedFrom as
      | { taskId?: string; revision?: number; fields?: string[] }
      | undefined,
    'derivedFrom',
  )
  assert.equal(derivedFrom.taskId, 'task-ad-price-tag')
  assert.equal(derivedFrom.revision, 5)
  assert.deepEqual(derivedFrom.fields, ['priceMinor', 'currency'])
  const proposalText = JSON.stringify(derived.proposal)
  assert.equal(proposalText.includes('history-secret-token'), false)
  assert.equal(proposalText.includes('grant-history-1'), false)

  const policy = priceProposalPolicy()
  const previewed = applyTaskProposal({
    proposal: derived.proposal,
    event: {
      kind: 'preview',
      expectedRevision: 0,
      requestId: 'req-derived-preview',
      reviewRef: 'review-derived-1',
    },
    now: T0,
    policy,
  })
  assert.deepEqual(previewed.issues, [])
  assert.equal(previewed.next.status, 'previewed')

  const confirmed = applyTaskProposal({
    proposal: previewed.next,
    event: {
      kind: 'confirm',
      expectedRevision: 1,
      requestId: 'req-derived-confirm',
      reviewRef: 'review-derived-1',
    },
    now: T0,
    policy,
  })
  const intent = must(confirmed.createIntent, 'derived createIntent')
  assert.deepEqual(intent.values, { priceMinor: 12900, currency: 'CNY' })
  assert.equal(
    JSON.stringify(intent).includes('history-secret-token'),
    false,
  )
  assert.equal(JSON.stringify(intent).includes('grant-history-1'), false)

  // A forbidden key only present in the whitelist is rejected too, even if the source task lacks it.
  const whitelistOnly = createDerivedTaskProposal(scope, {
    id: 'proposal-derived-2',
    definitionRef: 'price-label',
    schemaVersion: '1',
    source: { messageId: 'msg-follow-2', key: 'msg-follow-2:seg:0' },
    sourceTaskId: 'task-ad-price-tag',
    contextVersion: 'ctx-price-v2',
    expiresAt: T0 + HOUR,
    schema: priceSchema(),
    policy: priceProposalPolicy(['priceMinor', 'secret']),
    defaults: { priceMinor: 1, currency: 'CNY' },
  })
  assert.ok(
    whitelistOnly.issues.some(
      (issue) => issue.code === 'INHERIT_FORBIDDEN' && issue.path === 'secret',
    ),
  )
  assert.deepEqual(must(whitelistOnly.proposal.derivedFrom, 'derivedFrom').fields, ['priceMinor'])
  assert.equal(Object.hasOwn(whitelistOnly.proposal.values, 'secret'), false)

  // derivedFrom records only fields that were actually inherited from the source task.
  const actualOnly = createDerivedTaskProposal(scope, {
    id: 'proposal-derived-3',
    definitionRef: 'price-label',
    schemaVersion: '1',
    source: { messageId: 'msg-follow-3', key: 'msg-follow-3:seg:0' },
    sourceTaskId: 'task-ad-price-tag',
    contextVersion: 'ctx-price-v3',
    expiresAt: T0 + HOUR,
    schema: priceSchema(),
    policy: priceProposalPolicy(['priceMinor', 'note']),
    defaults: { priceMinor: 1, currency: 'CNY', note: 'default-note' },
  })
  const actualDerived = must(actualOnly.proposal.derivedFrom, 'actual derivedFrom')
  assert.deepEqual(actualDerived.fields, ['priceMinor'])
  assert.deepEqual(actualDerived.values, { priceMinor: 12900 })
  assert.equal(actualOnly.proposal.fieldSources.note, 'default')
  assert.equal(actualOnly.proposal.values.note, 'default-note')

  // Any explicit attempt to mark an authorization key as inherited fails closed.
  const badFieldSource = priceProposal({
    fieldSources: { priceMinor: 'user', currency: 'user', token: 'inherited' },
    values: { priceMinor: 12900, currency: 'CNY' },
    derivedFrom: {
      taskId: 'task-ad-price-tag',
      revision: 5,
      fields: ['priceMinor'],
      values: { priceMinor: 12900 },
    },
  })
  const rejectedFieldSource = applyTaskProposal({
    proposal: badFieldSource,
    event: {
      kind: 'preview',
      expectedRevision: 0,
      requestId: 'req-bad-source',
    },
    now: T0,
    policy,
  })
  assert.ok(
    rejectedFieldSource.issues.some(
      (issue) => issue.code === 'INHERIT_FORBIDDEN' && issue.path === 'fieldSources.token',
    ),
  )
  assert.equal(rejectedFieldSource.next.status, 'draft')
  assert.equal(rejectedFieldSource.createIntent, undefined)

  const badDerivedFields = priceProposal({
    derivedFrom: {
      taskId: 'task-ad-price-tag',
      revision: 5,
      fields: ['token'],
      values: { priceMinor: 12900, currency: 'CNY' },
    },
  })
  const rejectedFields = applyTaskProposal({
    proposal: badDerivedFields,
    event: { kind: 'preview', expectedRevision: 0, requestId: 'req-bad-fields' },
    now: T0,
    policy,
  })
  assert.ok(
    rejectedFields.issues.some(
      (issue) => issue.code === 'INHERIT_FORBIDDEN' && issue.path === 'derivedFrom.fields',
    ),
  )
  assert.equal(rejectedFields.createIntent, undefined)

  const badDerivedValues = priceProposal({
    derivedFrom: {
      taskId: 'task-ad-price-tag',
      revision: 5,
      fields: ['priceMinor'],
      values: { priceMinor: 12900, execute: true },
    },
  })
  const rejectedValues = applyTaskProposal({
    proposal: badDerivedValues,
    event: { kind: 'preview', expectedRevision: 0, requestId: 'req-bad-values' },
    now: T0,
    policy,
  })
  assert.ok(
    rejectedValues.issues.some(
      (issue) => issue.code === 'INHERIT_FORBIDDEN' && issue.path === 'derivedFrom.values.execute',
    ),
  )
  assert.equal(rejectedValues.createIntent, undefined)

  // prefill exposes the same whitelist semantics and keeps falsy distinctions.
  const prefilled = prefillTaskProposal({
    schema: priceSchema(),
    user: { priceMinor: 0 },
    inherited: { priceMinor: 12900, currency: 'CNY', token: 'nope' },
    defaults: { priceMinor: 12900, currency: 'USD' },
    policy: priceProposalPolicy(),
  })
  assert.deepEqual(prefilled.values, { priceMinor: 0, currency: 'CNY' })
  assert.deepEqual(prefilled.fieldSources, { priceMinor: 'user', currency: 'inherited' })
  assert.deepEqual(prefilled.issues, [{ path: 'token', code: 'INHERIT_FORBIDDEN' }])
})

test('template: validateTemplate accepts the signed price-label template and fails closed on bad variants', () => {
  const template = signedPriceTemplate()
  assert.equal(template.digest, digestTaskTemplate(template))
  const valid = validateTaskTemplate({
    template,
    catalog: PRICE_CATALOG,
    bindings: PRICE_BINDINGS,
    fixtures: PRICE_FIXTURES,
  })
  assert.equal(valid.valid, true, JSON.stringify(valid.issues))
  assert.deepEqual(valid.issues, [])
  assert.deepEqual(valid.requiredRefs, [
    { kind: 'data', id: 'product-price', version: '1', optional: false },
    { kind: 'element', id: 'ui.form', version: 1, optional: false },
    { kind: 'knowledge', id: 'pricing-rules', version: '1', optional: false },
    { kind: 'tool', id: 'price-formatter', version: '1', optional: false },
  ])

  const rehash = (templateOverrides: Record<string, unknown>): Record<string, unknown> => {
    const next = { ...validTemplateBase(), ...templateOverrides }
    next.digest = digestTaskTemplate(next)
    return next
  }

  const cyclic = validateTaskTemplate({
    template: rehash({
      graph: {
        nodes: [
          { id: 'a', dependsOn: ['b'] },
          { id: 'b', dependsOn: ['a'] },
        ],
      },
    }),
    catalog: PRICE_CATALOG,
    bindings: PRICE_BINDINGS,
  })
  assert.equal(cyclic.valid, false)
  assert.ok(cyclic.issues.some((issue) => issue.code === 'GRAPH_CYCLE'))

  const missing = validateTaskTemplate({
    template: rehash({ elements: [{ id: 'ui.missing', version: 1 }] }),
    catalog: PRICE_CATALOG,
    bindings: PRICE_BINDINGS,
  })
  assert.equal(missing.valid, false)
  assert.ok(missing.issues.some((issue) => issue.code === 'MISSING_COMPONENT'))

  const forbidden = validateTaskTemplate({
    template: rehash({ inherit: { allowed: ['priceMinor', 'token'] } }),
    catalog: PRICE_CATALOG,
    bindings: PRICE_BINDINGS,
  })
  assert.equal(forbidden.valid, false)
  assert.ok(forbidden.issues.some((issue) => issue.code === 'INHERIT_FORBIDDEN'))

  const sameAuthor = validateTaskTemplate({
    template: rehash({ reviewer: 'builder-b03' }),
    catalog: PRICE_CATALOG,
    bindings: PRICE_BINDINGS,
  })
  assert.equal(sameAuthor.valid, false)
  assert.ok(sameAuthor.issues.some((issue) => issue.code === 'REVIEWER'))

  const tampered = { ...validTemplateBase(), author: 'someone-else', digest: template.digest }
  const digest = validateTaskTemplate({
    template: tampered,
    catalog: PRICE_CATALOG,
    bindings: PRICE_BINDINGS,
  })
  assert.equal(digest.valid, false)
  assert.ok(digest.issues.some((issue) => issue.code === 'DIGEST'))

  // Enum prefill values are rejected by validateTemplate.
  const enumPrefill = validateTaskTemplate({
    template: rehash({ prefill: { defaults: { priceMinor: 1, currency: 'JPY' } } }),
    catalog: PRICE_CATALOG,
    bindings: PRICE_BINDINGS,
  })
  assert.equal(enumPrefill.valid, false)
  assert.ok(
    enumPrefill.issues.some(
      (issue) => issue.path === 'prefill.currency' && issue.code === 'PREFILL',
    ),
  )

  // Functions are never executable template payloads; validation reports them without running them.
  let executed = false
  const executable = {
    ...validTemplateBase(),
    author: () => {
      executed = true
      return 'bad'
    },
    digest: template.digest,
  }
  const rejected = validateTaskTemplate({
    template: executable as unknown as Record<string, unknown>,
    catalog: PRICE_CATALOG,
    bindings: PRICE_BINDINGS,
  })
  assert.equal(rejected.valid, false)
  assert.ok(rejected.issues.some((issue) => issue.code === 'EXECUTABLE'))
  assert.equal(executed, false)
})

function validTemplateBase(): Record<string, unknown> {
  return signedPriceTemplate()
}

test('memory: planMemory keeps project scope, live task state and history authorization boundaries', () => {
  const scope = umbrellaScope()
  const records = [
    memoryRecord('r-plan', {
      layer: 'task',
      subject: 'task-ad-plan-1',
      key: 'plan',
      taskId: 'task-ad-plan-1',
      taskRevision: 3,
      phase: 'active',
      valueRef: 'value:plan-12s',
      sourceRefs: [{ id: 'source:conv-plan', version: 1 }],
      observedAt: T0 - 100,
    }),
    memoryRecord('r-pref', {
      layer: 'user',
      kind: 'explicitPreference',
      subject: 'user',
      key: 'theme',
      valueRef: 'dark',
      sourceRefs: [{ id: 'source:pref', version: 1 }],
      observedAt: T0 - 200,
    }),
    memoryRecord('r-stale', {
      layer: 'task',
      subject: 'task-ad-plan-1',
      key: 'old-plan',
      taskId: 'task-ad-plan-1',
      taskRevision: 1,
      phase: 'active',
      sourceRefs: [{ id: 'source:old', version: 1 }],
    }),
    memoryRecord('r-foreign', {
      scope: 'proj-audio-only',
      layer: 'task',
      subject: 'task-audio-plan-1',
      key: 'audio-plan',
      taskId: 'task-audio-plan-1',
      taskRevision: 4,
      phase: 'active',
      sourceRefs: [{ id: 'source:audio', version: 1 }],
    }),
    memoryRecord('r-revoked', {
      sourceRefs: [{ id: 'source:revoked', version: 1 }],
    }),
    memoryRecord('r-conflict-a', {
      subject: 'sku-umbrella',
      key: 'price',
      valueRef: '12900',
      sourceRefs: [{ id: 'source:sku-a', version: 1 }],
    }),
    memoryRecord('r-conflict-b', {
      subject: 'sku-umbrella',
      key: 'price',
      valueRef: '9900',
      sourceRefs: [{ id: 'source:sku-b', version: 1 }],
    }),
    memoryRecord('r-hint', {
      layer: 'daily',
      kind: 'candidate',
      subject: 'shot-3',
      key: 'rain-idea',
      valueRef: 'rain',
      sourceRefs: [{ id: 'source:hint', version: 1 }],
      observedAt: T0 - 50,
    }),
  ]
  const frozen = structuredClone(records)
  const result = planTaskMemory(scope, {
    records,
    revokedRefs: [{ id: 'source:revoked', version: 1 }],
    query: { text: '', taskId: 'task-ad-plan-1' },
    now: T0,
    budget: 1000,
    reserved: 0,
  })
  assert.deepEqual(result.selectedRefs, ['r-plan', 'r-pref', 'r-hint'])
  assert.equal(result.used, 30)
  assert.equal(result.omitted, 0)
  assert.equal(reasonFor(result, 'r-plan'), 'SELECTED')
  assert.equal(reasonFor(result, 'r-pref'), 'SELECTED')
  assert.equal(reasonFor(result, 'r-hint'), 'SELECTED_HINT_CANDIDATE')
  assert.equal(reasonFor(result, 'r-stale'), 'STALE_TASK_STATE')
  assert.equal(reasonFor(result, 'r-foreign'), 'OUT_OF_SCOPE')
  assert.equal(reasonFor(result, 'r-revoked'), 'SOURCE_REVOKED')
  assert.equal(reasonFor(result, 'r-conflict-a'), 'CONFLICT')
  assert.equal(reasonFor(result, 'r-conflict-b'), 'CONFLICT')
  assert.ok(result.invalidRefs.includes('r-foreign'))
  assert.ok(result.invalidRefs.includes('r-stale'))
  assert.deepEqual(records, frozen)

  // Revoking a source invalidates dependent memory even when the record itself is intact.
  const revoked = planTaskMemory(scope, {
    records: [must(records[0], 'plan record')],
    revokedRefs: [{ id: 'source:conv-plan', version: 1 }],
    query: { text: '', taskId: 'task-ad-plan-1' },
    now: T0,
    budget: 1000,
  })
  assert.deepEqual(revoked.selectedRefs, [])
  assert.equal(reasonFor(revoked, 'r-plan'), 'SOURCE_REVOKED')

  // Inference cannot override an explicit user preference.
  const shadowed = planTaskMemory(scope, {
    records: [
      memoryRecord('p-theme', {
        layer: 'user',
        kind: 'explicitPreference',
        subject: 'user',
        key: 'theme',
        valueRef: 'dark',
        sourceRefs: [{ id: 'source:pref', version: 1 }],
      }),
      memoryRecord('i-theme', {
        layer: 'semantic',
        kind: 'inference',
        subject: 'user',
        key: 'theme',
        valueRef: 'light',
        sourceRefs: [{ id: 'source:inf', version: 1 }],
      }),
    ],
    query: {},
    now: T0,
    budget: 1000,
  })
  assert.deepEqual(shadowed.selectedRefs, ['p-theme'])
  assert.equal(reasonFor(shadowed, 'i-theme'), 'SHADOWED_BY_PREFERENCE')

  const budgeted = planTaskMemory(scope, {
    records: [
      memoryRecord('r-cost-1', { observedAt: T0 - 100, cost: 60 }),
      memoryRecord('r-cost-2', { observedAt: T0 - 200, cost: 50 }),
      memoryRecord('r-cost-3', { observedAt: T0 - 300, cost: 40 }),
    ],
    query: {},
    now: T0,
    budget: 100,
    reserved: 10,
  })
  assert.deepEqual(budgeted.selectedRefs, ['r-cost-1'])
  assert.equal(budgeted.omitted, 2)
  assert.equal(reasonFor(budgeted, 'r-cost-2'), 'BUDGET')
  assert.equal(reasonFor(budgeted, 'r-cost-3'), 'BUDGET')

  // A caller cannot widen memory scope through query.readableScopes or explicit refs.
  const bypass = planTaskMemory(scope, {
    records: [must(records[3], 'foreign record')],
    query: {
      text: '',
      scope: 'proj-audio-only',
      readableScopes: ['proj-umbrella', 'proj-audio-only'],
      refs: ['r-foreign'],
    },
    now: T0,
    budget: 1000,
  })
  assert.deepEqual(bypass.selectedRefs, [])
  assert.equal(reasonFor(bypass, 'r-foreign'), 'OUT_OF_SCOPE')

  // Caller liveTasks cannot empty or forge the authoritative live snapshot.
  const staleRecord = must(records[2], 'stale record')
  const forgedEmptyRequest = {
    records: [staleRecord],
    liveTasks: [],
    query: { text: '', taskId: 'task-ad-plan-1' },
    now: T0,
    budget: 1000,
  }
  const forgedEmpty = planTaskMemory(scope, forgedEmptyRequest)
  assert.deepEqual(forgedEmpty.selectedRefs, [])
  assert.equal(reasonFor(forgedEmpty, 'r-stale'), 'STALE_TASK_STATE')

  const forgedRevisionRequest = {
    records: [staleRecord],
    liveTasks: [{ taskId: 'task-ad-plan-1', revision: 1, phase: 'active' }],
    query: { text: '', taskId: 'task-ad-plan-1' },
    now: T0,
    budget: 1000,
  }
  const forgedRevision = planTaskMemory(scope, forgedRevisionRequest)
  assert.deepEqual(forgedRevision.selectedRefs, [])
  assert.equal(reasonFor(forgedRevision, 'r-stale'), 'STALE_TASK_STATE')

  const phaseStaleRecord = memoryRecord('r-phase-stale', {
    layer: 'task',
    subject: 'task-ad-plan-1',
    key: 'phase-old',
    taskId: 'task-ad-plan-1',
    taskRevision: 3,
    phase: 'waitingUser',
    sourceRefs: [{ id: 'source:phase', version: 1 }],
  })
  const forgedPhaseRequest = {
    records: [phaseStaleRecord],
    liveTasks: [{ taskId: 'task-ad-plan-1', revision: 3, phase: 'waitingUser' }],
    query: { text: '', taskId: 'task-ad-plan-1' },
    now: T0,
    budget: 1000,
  }
  const forgedPhase = planTaskMemory(scope, forgedPhaseRequest)
  assert.deepEqual(forgedPhase.selectedRefs, [])
  assert.equal(reasonFor(forgedPhase, 'r-phase-stale'), 'STALE_TASK_STATE')

  expectCode(
    () =>
      planTaskMemory(scope, {
        records: [],
        query: { taskId: 'task-audio-plan-1' },
        now: T0,
        budget: 100,
      }),
    'DENIED',
  )
})

test('data: assessData projects the scoped task view and blocks on cross-project or invalid facts', () => {
  const scope = umbrellaScope()
  const foreignFact = priceFact({
    id: 'fact-price-foreign',
    scope: 'proj-audio-only',
    sourceRefs: [{ id: 'pos:audio-only', version: 1 }],
  })
  const ready = assessTaskData(scope, {
    taskId: 'task-ad-price-tag',
    requirements: [priceRequirement()],
    contracts: [productPriceContract()],
    facts: [priceFact(), foreignFact],
    invalidRefs: [],
    now: T0,
  })
  assert.equal(ready.availability, 'ready')
  assert.deepEqual(ready.gaps, [])
  assert.equal(ready.view.taskId, 'task-ad-price-tag')
  assert.equal(ready.view.revision, 5)
  assert.equal(ready.view.requirements.length, 1)
  const selected = must(ready.view.requirements[0], 'selected requirement')
  assert.equal(selected.requirementId, 'req-price')
  assert.equal(selected.requirementVersion, 1)
  assert.deepEqual(selected.contractRef, { id: 'product-price', version: 1 })
  assert.deepEqual(selected.fields, { priceMinor: 12900, currency: 'CNY' })
  assert.deepEqual(selected.factRef, { id: 'fact-price-1', version: 2 })
  assert.deepEqual(selected.sourceVersions, [{ id: 'pos:umbrella', version: 3 }])

  // Only a foreign-project fact matches the selectors: it is unreadable and yields a blocking gap.
  const foreignOnly = assessTaskData(scope, {
    taskId: 'task-ad-price-tag',
    requirements: [priceRequirement()],
    contracts: [productPriceContract()],
    facts: [foreignFact],
    invalidRefs: [],
    now: T0,
  })
  assert.equal(foreignOnly.availability, 'blocked')
  assert.deepEqual(foreignOnly.view.requirements, [])
  const missingGap = must(foreignOnly.gaps[0], 'missing gap')
  assert.equal(missingGap.requirementId, 'req-price')
  assert.equal(missingGap.reason, 'missing')
  assert.equal(missingGap.blocking, true)
  assert.equal(missingGap.next, 'collect')
  const proposal = must(foreignOnly.proposals[0], 'gap proposal')
  assert.equal(proposal.requiresConfirmation, true)
  assert.equal(proposal.execution, 'proposal_only')
  assert.equal(proposal.action, 'collect')
  assert.equal(proposal.templateRef, 'price-label')
  assert.deepEqual(proposal.requirementIds, ['req-price'])
  assert.deepEqual(proposal.contractRef, { id: 'product-price', version: 1 })
  assert.equal(proposal.blocking, true)

  // Currency enum is enforced in the data path: JPY is blocked, valid CNY stays ready.
  const jpyOnly = assessTaskData(scope, {
    taskId: 'task-ad-price-tag',
    requirements: [priceRequirement()],
    contracts: [productPriceContract()],
    facts: [
      priceFact({
        id: 'fact-price-jpy',
        value: { priceMinor: 9900, currency: 'JPY' },
        sourceRefs: [{ id: 'pos:jpy', version: 1 }],
      }),
    ],
    invalidRefs: [],
    now: T0,
  })
  assert.equal(jpyOnly.availability, 'blocked')
  assert.deepEqual(jpyOnly.view.requirements, [])
  const jpyGap = must(jpyOnly.gaps[0], 'jpy gap')
  assert.equal(jpyGap.reason, 'invalid')
  assert.equal(jpyGap.blocking, true)

  // Enum constraints also protect facts that omit contractRef when a visible contract declares them.
  const noRefFact = priceFact({
    id: 'fact-price-jpy-noref',
    value: { priceMinor: 9900, currency: 'JPY' },
    sourceRefs: [{ id: 'pos:jpy-noref', version: 1 }],
  })
  delete noRefFact.contractRef
  const jpyNoRef = assessTaskData(scope, {
    taskId: 'task-ad-price-tag',
    requirements: [priceRequirement()],
    contracts: [productPriceContract()],
    facts: [noRefFact],
    invalidRefs: [],
    now: T0,
  })
  assert.equal(jpyNoRef.availability, 'blocked')
  assert.deepEqual(jpyNoRef.view.requirements, [])
  assert.equal(must(jpyNoRef.gaps[0], 'jpy noref gap').reason, 'invalid')

  const mixedCurrency = assessTaskData(scope, {
    taskId: 'task-ad-price-tag',
    requirements: [priceRequirement()],
    contracts: [productPriceContract()],
    facts: [
      priceFact(),
      priceFact({
        id: 'fact-price-jpy',
        value: { priceMinor: 9900, currency: 'JPY' },
        sourceRefs: [{ id: 'pos:jpy', version: 1 }],
      }),
    ],
    invalidRefs: [],
    now: T0,
  })
  assert.equal(mixedCurrency.availability, 'ready')
  assert.deepEqual(must(mixedCurrency.view.requirements[0], 'mixed selected').fields, {
    priceMinor: 12900,
    currency: 'CNY',
  })

  // Caller-readable scopes are never forwarded: foreign facts and contracts stay blocked.
  const bypassFactRequest = {
    taskId: 'task-ad-price-tag',
    requirements: [priceRequirement()],
    contracts: [productPriceContract()],
    facts: [foreignFact],
    invalidRefs: [],
    now: T0,
    readableScopes: ['proj-umbrella', 'proj-audio-only'],
  }
  const bypassFact = assessTaskData(scope, bypassFactRequest)
  assert.equal(bypassFact.availability, 'blocked')
  assert.deepEqual(bypassFact.view.requirements, [])
  assert.equal(must(bypassFact.gaps[0], 'bypass fact gap').reason, 'missing')

  const bypassContractRequest = {
    taskId: 'task-ad-price-tag',
    requirements: [priceRequirement()],
    contracts: [productPriceContract('proj-audio-only')],
    facts: [priceFact()],
    invalidRefs: [],
    now: T0,
    readableScopes: ['proj-umbrella', 'proj-audio-only'],
  }
  const bypassContract = assessTaskData(scope, bypassContractRequest)
  assert.equal(bypassContract.availability, 'blocked')
  assert.equal(must(bypassContract.gaps[0], 'bypass contract gap').next, 'manual')
  assert.deepEqual(bypassContract.proposals, [])

  // Conflicting record.scope/scope.id follows DE's OR visibility for enum enforcement.
  const conflictScopes = [
    { scope: 'proj-audio-only', id: 'proj-umbrella' },
    { scope: 'proj-umbrella', id: 'proj-audio-only' },
  ]
  for (const [index, conflictScope] of conflictScopes.entries()) {
    const conflictFact = assessTaskData(scope, {
      taskId: 'task-ad-price-tag',
      requirements: [priceRequirement()],
      contracts: [productPriceContract()],
      facts: [
        priceFact({
          id: `fact-price-jpy-conflict-${index}`,
          scope: conflictScope,
          value: { priceMinor: 9900, currency: 'JPY' },
          sourceRefs: [{ id: `pos:jpy-conflict-${index}`, version: 1 }],
        }),
      ],
      invalidRefs: [],
      now: T0,
    })
    assert.equal(conflictFact.availability, 'blocked')
    assert.deepEqual(conflictFact.view.requirements, [])
    assert.equal(must(conflictFact.gaps[0], 'conflict fact gap').reason, 'invalid')
  }
  for (const [index, conflictScope] of conflictScopes.entries()) {
    const conflictContract = productPriceContract()
    conflictContract.scope = conflictScope
    const conflictResult = assessTaskData(scope, {
      taskId: 'task-ad-price-tag',
      requirements: [priceRequirement()],
      contracts: [conflictContract],
      facts: [
        priceFact({
          id: `fact-price-jpy-contract-${index}`,
          value: { priceMinor: 9900, currency: 'JPY' },
          sourceRefs: [{ id: `pos:jpy-contract-${index}`, version: 1 }],
        }),
      ],
      invalidRefs: [],
      now: T0,
    })
    assert.equal(conflictResult.availability, 'blocked')
    assert.deepEqual(conflictResult.view.requirements, [])
    assert.equal(must(conflictResult.gaps[0], 'conflict contract gap').reason, 'invalid')
  }

  // Non-string / malformed scopes fail closed instead of becoming visible without enum checks.
  const nonStringScopes: unknown[] = [123, null, ['proj-umbrella'], true]
  for (const [index, badScope] of nonStringScopes.entries()) {
    const badFact = priceFact({
      id: `fact-price-bad-scope-${index}`,
      scope: badScope,
      value: { priceMinor: 9900, currency: 'JPY' },
      sourceRefs: [{ id: `pos:bad-scope-${index}`, version: 1 }],
    })
    expectCode(
      () =>
        assessTaskData(scope, {
          taskId: 'task-ad-price-tag',
          requirements: [priceRequirement()],
          contracts: [productPriceContract()],
          facts: [badFact],
          invalidRefs: [],
          now: T0,
        }),
      'SHAPE',
    )
  }
  const badContractScope = productPriceContract()
  badContractScope.scope = 123
  expectCode(
    () =>
      assessTaskData(scope, {
        taskId: 'task-ad-price-tag',
        requirements: [priceRequirement()],
        contracts: [badContractScope],
        facts: [priceFact()],
        invalidRefs: [],
        now: T0,
      }),
    'SHAPE',
  )

  // Non-array enum values are not sanitized into a valid schema; JPY cannot become ready.
  for (const badEnum of ['CNY', null, { value: 'CNY' }]) {
    const badEnumContract = productPriceContract()
    const badEnumSchema = badEnumContract.schema as {
      properties: Record<string, Record<string, unknown>>
    }
    must(badEnumSchema.properties.currency, 'currency schema').enum = badEnum
    expectCode(
      () =>
        assessTaskData(scope, {
          taskId: 'task-ad-price-tag',
          requirements: [priceRequirement()],
          contracts: [badEnumContract],
          facts: [
            priceFact({
              id: 'fact-price-jpy-badenum',
              value: { priceMinor: 9900, currency: 'JPY' },
              sourceRefs: [{ id: 'pos:jpy-badenum', version: 1 }],
            }),
          ],
          invalidRefs: [],
          now: T0,
        }),
      'SHAPE',
    )
  }

  // Revoked source invalidates the only fact.
  const revoked = assessTaskData(scope, {
    taskId: 'task-ad-price-tag',
    requirements: [priceRequirement()],
    contracts: [productPriceContract()],
    facts: [priceFact()],
    invalidRefs: [{ id: 'pos:umbrella', version: 3 }],
    now: T0,
  })
  assert.equal(revoked.availability, 'blocked')
  assert.equal(must(revoked.gaps[0], 'revoked gap').reason, 'invalid')
  assert.equal(must(revoked.gaps[0], 'revoked gap').next, 'collect')
  assert.equal(revoked.proposals.length, 1)

  // Stale past maxAgeMs and unverified facts produce explicit gaps.
  const stale = assessTaskData(scope, {
    taskId: 'task-ad-price-tag',
    requirements: [priceRequirement()],
    contracts: [productPriceContract()],
    facts: [
      priceFact({
        observedAt: T0 - 8 * DAY,
        verifiedAt: T0 - 500,
      }),
    ],
    invalidRefs: [],
    now: T0,
  })
  assert.equal(stale.availability, 'blocked')
  assert.equal(must(stale.gaps[0], 'stale gap').reason, 'stale')

  const unverified = assessTaskData(scope, {
    taskId: 'task-ad-price-tag',
    requirements: [priceRequirement()],
    contracts: [productPriceContract()],
    facts: [
      priceFact({
        verification: {
          status: 'unverified',
          method: 'domain-check',
          ruleRef: 'price-rule-v1',
          verifiedAt: T0 - 500,
          factVersion: 2,
        },
        approved: false,
      }),
    ],
    invalidRefs: [],
    now: T0,
  })
  assert.equal(unverified.availability, 'blocked')
  assert.equal(must(unverified.gaps[0], 'unverified gap').reason, 'unverified')

  // A contract scoped to another project is invisible: the gap needs manual resolution.
  const foreignContract = assessTaskData(scope, {
    taskId: 'task-ad-price-tag',
    requirements: [priceRequirement()],
    contracts: [productPriceContract('proj-audio-only')],
    facts: [priceFact()],
    invalidRefs: [],
    now: T0,
  })
  assert.equal(foreignContract.availability, 'blocked')
  assert.equal(must(foreignContract.gaps[0], 'contract gap').next, 'manual')
  assert.deepEqual(foreignContract.proposals, [])

  expectCode(
    () =>
      assessTaskData(scope, {
        taskId: 'task-audio-plan-1',
        requirements: [priceRequirement()],
        contracts: [productPriceContract()],
        facts: [priceFact()],
        now: T0,
      }),
    'DENIED',
  )

  // Read-only snapshot: the source task snapshot is untouched and no side effects occur.
  const priceTask = must(
    ALL_TASKS.find((task) => task.taskId === 'task-ad-price-tag') as TaskSnapshot | undefined,
    'price task',
  )
  assert.deepEqual(priceTask, UM_COMPLETED_PRICE)
  assert.equal(Object.keys(priceTask.values).includes('token'), true)
})
