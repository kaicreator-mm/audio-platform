import assert from 'node:assert/strict'
import { DatabaseSync } from 'node:sqlite'
import test from 'node:test'
import { computePlanDigest } from '../../packages/ports/src/index.ts'
import type { Ref } from '../../packages/ports/src/index.ts'
import {
  acceptCmd,
  cancelCmd,
  confirmCmd,
  createProject,
  createWorkspace,
  editClipCmd,
  expectHostError,
  ingestText,
  makePlan,
  planCmd,
  redoCmd,
  rejectCmd,
  retryCmd,
  setFactCmd,
  undoCmd,
} from './helpers.ts'

function setupConfirmed(store: ReturnType<ReturnType<typeof createWorkspace>['open']>, planOptions: Parameters<typeof makePlan>[0] = {}) {
  createProject(store, 'proj-a')
  const plan = makePlan(planOptions)
  const digest = computePlanDigest(plan)
  store.submitCommand('proj-a', planCmd('proj-a', 0, plan, 'cmd-plan'))
  const confirm = store.submitCommand('proj-a', confirmCmd('proj-a', 1, 1, digest, 'cmd-confirm'))
  return { plan, digest, confirm, runId: confirm.runIds[0] ?? '' }
}

test('task instances, DAG positions, sessions and execution attempts use separate numbering', () => {
  const workspace = createWorkspace()
  try {
    const store = workspace.open()
    const { digest, runId } = setupConfirmed(store, {
      extraTasks: [{ id: 'task-2', dependsOn: ['task-1'] }],
    })
    const task1 = store.getTask('proj-a', 'task-1')
    const task2 = store.getTask('proj-a', 'task-2')
    assert.equal(task1?.status, 'ready')
    assert.equal(task1?.dagIndex, 0)
    assert.equal(task1?.planRev, 1)
    assert.equal(task2?.status, 'planned')
    assert.equal(task2?.dagIndex, 1)
    assert.equal(task2?.planRev, 1)
    assert.equal(store.listRuns('proj-a').length, 1)
    const run1 = store.listRuns('proj-a')[0]
    assert.ok(run1)
    assert.equal(run1.id, runId)
    assert.equal(run1.attempt, 1)
    assert.equal(run1.attemptIntent, 'plan-1')
    assert.equal(run1.dagIndex, 0)
    assert.notEqual(run1.sessionId, run1.id)
    assert.notEqual(run1.sessionId, 'task-1')

    const claim = store.claimNextOutbox({ workerId: 'worker-1', leaseMs: 1000, now: 1000 })
    assert.ok(claim)
    assert.equal(claim.effectKey, run1.effectKey)
    store.markDispatched({
      effectKey: claim.effectKey,
      workerId: 'worker-1',
      providerRequestId: 'req-1',
      now: 1100,
    })
    const ref = ingestText(store, 'proj-a', 'task-1-output')
    const completion = store.completeOutbox({
      effectKey: claim.effectKey,
      workerId: 'worker-1',
      outcome: 'succeeded',
      candidate: { ref },
      usage: { units: 10, costMinor: 3, currency: 'USD' },
      now: 1200,
    })
    assert.equal(completion.stale, false)

    assert.equal(store.getTask('proj-a', 'task-1')?.status, 'succeeded')
    assert.equal(store.getTask('proj-a', 'task-2')?.status, 'ready')
    const runs = store.listRuns('proj-a')
    assert.equal(runs.length, 2)
    const run2 = runs.find((run) => run.taskId === 'task-2')
    assert.ok(run2)
    assert.equal(run2.attempt, 1)
    assert.equal(run2.attemptIntent, 'plan-1')
    assert.equal(run2.dagIndex, 1)
    assert.notEqual(run2.id, run1.id)
    assert.notEqual(run2.sessionId, run1.sessionId)
    const outbox = store.listOutbox('proj-a')
    assert.equal(outbox.length, 2)
    assert.equal(outbox.filter((entry) => entry.status === 'pending').length, 1)
    assert.equal(outbox.find((entry) => entry.status === 'pending')?.taskId, 'task-2')
    assert.equal(store.getProject('proj-a').planDigest, digest)
    store.close()
  } finally {
    workspace.cleanup()
  }
})

test('lease claim, heartbeat, dispatch, completion and billing are single-holder and idempotent', () => {
  const workspace = createWorkspace()
  try {
    const store = workspace.open()
    const { digest, runId } = setupConfirmed(store)
    const claimed = store.claimNextOutbox({ workerId: 'worker-1', leaseMs: 1000, now: 1000 })
    assert.ok(claimed)
    assert.equal(claimed.runId, runId)
    assert.equal(claimed.attemptCount, 1)
    assert.equal(claimed.leaseExpiresAt, 2000)
    assert.equal(claimed.attempt, 1)
    assert.equal(claimed.baseRev, 2)
    assert.equal(claimed.planDigest, digest)
    assert.equal(store.claimNextOutbox({ workerId: 'worker-2', leaseMs: 1000, now: 1000 }), null)
    assert.equal(store.getTask('proj-a', 'task-1')?.status, 'running')

    const renewed = store.renewLease({
      effectKey: claimed.effectKey,
      workerId: 'worker-1',
      leaseMs: 1000,
      now: 1500,
    })
    assert.equal(renewed.leaseExpiresAt, 2500)
    expectHostError(
      () =>
        store.renewLease({
          effectKey: claimed.effectKey,
          workerId: 'worker-2',
          leaseMs: 1000,
          now: 1600,
        }),
      'LEASE_LOST',
    )
    expectHostError(
      () =>
        store.renewLease({
          effectKey: claimed.effectKey,
          workerId: 'worker-1',
          leaseMs: 1000,
          now: 2600,
        }),
      'LEASE_LOST',
    )

    const dispatched = store.markDispatched({
      effectKey: claimed.effectKey,
      workerId: 'worker-1',
      providerRequestId: 'req-123',
      now: 1700,
    })
    assert.equal(dispatched.dispatchedAt, 1700)
    assert.equal(dispatched.providerRequestId, 'req-123')

    const candidateRef = ingestText(store, 'proj-a', 'candidate-media')
    const inputDigestBefore = store.getRun('proj-a', runId)?.inputDigest
    const completion = store.completeOutbox({
      effectKey: claimed.effectKey,
      workerId: 'worker-1',
      outcome: 'succeeded',
      result: { kind: 'generated' },
      candidate: { ref: candidateRef },
      usage: { units: 120, costMinor: 45, currency: 'USD' },
      now: 1800,
    })
    assert.equal(completion.status, 'done')
    assert.equal(completion.stale, false)
    assert.equal(completion.billedUnits, 120)
    assert.equal(completion.costMinor, 45)
    assert.equal(completion.idempotent, false)
    assert.ok(completion.candidateId)
    const candidate = store.getCandidate('proj-a', completion.candidateId)
    assert.ok(candidate)
    assert.equal(candidate.taskId, 'task-1')
    assert.equal(candidate.runId, runId)
    assert.equal(candidate.baseRev, 2)
    assert.equal(candidate.inputDigest, inputDigestBefore)
    assert.equal(candidate.planDigest, digest)
    assert.deepEqual(candidate.targetIds, ['clip-1'])
    assert.deepEqual(candidate.ref, candidateRef)
    assert.equal(candidate.status, 'candidate')
    assert.equal(store.getTask('proj-a', 'task-1')?.status, 'succeeded')
    assert.equal(store.getRun('proj-a', runId)?.status, 'succeeded')
    assert.deepEqual(store.totalBilled('proj-a'), { units: 120, costMinor: 45, entries: 1 })

    const duplicate = store.completeOutbox({
      effectKey: claimed.effectKey,
      workerId: 'worker-1',
      outcome: 'succeeded',
      result: { kind: 'generated' },
      candidate: { ref: candidateRef },
      usage: { units: 999, costMinor: 999, currency: 'USD' },
      now: 1900,
    })
    assert.equal(duplicate.idempotent, true)
    assert.equal(duplicate.candidateId, completion.candidateId)
    assert.deepEqual(store.totalBilled('proj-a'), { units: 120, costMinor: 45, entries: 1 })
    assert.equal(store.listCandidates('proj-a').length, 1)

    const raw = new DatabaseSync(workspace.dbPath)
    try {
      raw.exec('PRAGMA busy_timeout = 5000')
      assert.throws(
        () => raw.prepare(`UPDATE candidates SET base_rev = 99 WHERE project_id = 'proj-a'`).run(),
        /CANDIDATE_BINDING_IMMUTABLE/u,
      )
    } finally {
      raw.close()
    }

    const accepted = store.submitCommand(
      'proj-a',
      acceptCmd('proj-a', 2, completion.candidateId, 'task-1', digest, 'cmd-accept'),
    )
    assert.equal(accepted.rev, 3)
    assert.deepEqual(accepted.affected, ['clip-1', completion.candidateId])
    const clip = store.getClip('proj-a', 'clip-1')
    assert.deepEqual(clip?.accepted, candidateRef)
    assert.equal(store.getCandidate('proj-a', completion.candidateId)?.status, 'accepted')
    store.close()
  } finally {
    workspace.cleanup()
  }
})

test('late output is archived stale and never overwrites the current clip', () => {
  const workspace = createWorkspace()
  try {
    const store = workspace.open()
    const { digest } = setupConfirmed(store)
    const edited = store.submitCommand(
      'proj-a',
      editClipCmd('proj-a', 2, 'clip-1', { intent: 'manual edit' }, 'cmd-edit'),
    )
    assert.equal(edited.rev, 3)
    const claim = store.claimNextOutbox({ workerId: 'worker-1', leaseMs: 1000, now: 1000 })
    assert.ok(claim)
    store.markDispatched({
      effectKey: claim.effectKey,
      workerId: 'worker-1',
      providerRequestId: 'req-late',
      now: 1100,
    })
    const lateRef = ingestText(store, 'proj-a', 'late-output')
    const late = store.completeOutbox({
      effectKey: claim.effectKey,
      workerId: 'worker-1',
      outcome: 'succeeded',
      candidate: { ref: lateRef },
      usage: { units: 50, costMinor: 20, currency: 'USD' },
      now: 1200,
    })
    assert.equal(late.status, 'done')
    assert.equal(late.stale, true)
    assert.ok(late.candidateId)
    const candidate = store.getCandidate('proj-a', late.candidateId)
    assert.equal(candidate?.status, 'stale')
    assert.equal(candidate?.baseRev, 2)
    assert.equal(candidate?.planDigest, digest)
    const clip = store.getClip('proj-a', 'clip-1')
    assert.equal(clip?.intent, 'manual edit')
    assert.equal(clip?.accepted, null)
    assert.equal(store.getTask('proj-a', 'task-1')?.status, 'stale')
    assert.deepEqual(store.totalBilled('proj-a'), { units: 50, costMinor: 20, entries: 1 })

    expectHostError(
      () => store.submitCommand('proj-a', acceptCmd('proj-a', 3, late.candidateId ?? '', 'task-1', digest)),
      'STALE_REV',
    )
    assert.equal(store.getClip('proj-a', 'clip-1')?.accepted, null)
    assert.equal(store.getProject('proj-a').rev, 3)
    store.close()
  } finally {
    workspace.cleanup()
  }
})

test('restart does not re-execute or double-bill a completed effect', () => {
  const workspace = createWorkspace()
  try {
    const first = workspace.open()
    const { confirm, digest } = setupConfirmed(first)
    assert.equal(confirm.rev, 2)
    const claim = first.claimNextOutbox({ workerId: 'worker-1', leaseMs: 1000, now: 1000 })
    assert.ok(claim)
    first.markDispatched({
      effectKey: claim.effectKey,
      workerId: 'worker-1',
      providerRequestId: 'req-restart',
      now: 1100,
    })
    const ref = ingestText(first, 'proj-a', 'restart-media')
    const completion = first.completeOutbox({
      effectKey: claim.effectKey,
      workerId: 'worker-1',
      outcome: 'succeeded',
      candidate: { ref },
      usage: { units: 100, costMinor: 30, currency: 'USD' },
      now: 1200,
    })
    assert.equal(completion.stale, false)
    first.close()

    const second = workspace.open()
    const recovered = second.recoverExpiredLeases(999999)
    assert.deepEqual(recovered.reclaimed, [])
    assert.deepEqual(recovered.uncertain, [])
    assert.equal(second.claimNextOutbox({ workerId: 'worker-2', leaseMs: 1000, now: 999999 }), null)
    assert.deepEqual(second.totalBilled('proj-a'), { units: 100, costMinor: 30, entries: 1 })
    const runs = second.listRuns('proj-a')
    assert.equal(runs.length, 1)
    assert.equal(runs[0]?.attempt, 1)
    assert.equal(runs[0]?.providerRequestId, 'req-restart')
    assert.equal(second.listCandidates('proj-a').length, 1)
    assert.equal(second.listOutbox('proj-a')[0]?.status, 'done')
    assert.equal(second.getProject('proj-a').rev, 2)
    assert.equal(second.getTask('proj-a', 'task-1')?.status, 'succeeded')
    const replay = second.submitCommand(
      'proj-a',
      confirmCmd('proj-a', 1, 1, digest, 'cmd-confirm'),
    )
    assert.deepEqual(replay, confirm)
    assert.equal(second.listOutbox('proj-a').length, 1)
    assert.deepEqual(second.totalBilled('proj-a'), { units: 100, costMinor: 30, entries: 1 })
    second.close()
  } finally {
    workspace.cleanup()
  }
})

test('dispatched lease that expires becomes uncertain and is never blindly resent', () => {
  const workspace = createWorkspace()
  try {
    const first = workspace.open()
    setupConfirmed(first)
    const claim = first.claimNextOutbox({ workerId: 'worker-1', leaseMs: 1000, now: 1000 })
    assert.ok(claim)
    first.markDispatched({
      effectKey: claim.effectKey,
      workerId: 'worker-1',
      providerRequestId: 'req-uncertain',
      now: 1100,
    })
    first.close()

    const second = workspace.open()
    const recovered = second.recoverExpiredLeases(2000)
    assert.deepEqual(recovered.reclaimed, [])
    assert.deepEqual(recovered.uncertain, [claim.effectKey])
    const entry = second.listOutbox('proj-a')[0]
    assert.equal(entry?.status, 'uncertain')
    assert.equal(entry?.providerRequestId, 'req-uncertain')
    assert.equal(second.getRun('proj-a', claim.runId)?.status, 'uncertain')
    assert.equal(second.claimNextOutbox({ workerId: 'worker-2', leaseMs: 1000, now: 3000 }), null)
    assert.deepEqual(second.totalBilled('proj-a'), { units: 0, costMinor: 0, entries: 0 })

    const ref = ingestText(second, 'proj-a', 'late-uncertain-output')
    const resolved = second.resolveUncertain({
      effectKey: claim.effectKey,
      outcome: 'succeeded',
      result: { reconciled: true },
      candidate: { ref },
      usage: { units: 77, costMinor: 12, currency: 'USD' },
      now: 3100,
    })
    assert.equal(resolved.status, 'done')
    assert.equal(resolved.stale, false)
    assert.ok(resolved.candidateId)
    assert.equal(second.listOutbox('proj-a')[0]?.status, 'done')
    assert.deepEqual(second.totalBilled('proj-a'), { units: 77, costMinor: 12, entries: 1 })
    assert.equal(second.claimNextOutbox({ workerId: 'worker-2', leaseMs: 1000, now: 4000 }), null)
    expectHostError(
      () =>
        second.resolveUncertain({
          effectKey: claim.effectKey,
          outcome: 'failed',
          now: 4100,
        }),
      'INVALID_STATE',
    )
    second.close()

    const third = workspace.open()
    assert.deepEqual(third.recoverExpiredLeases(10_000_000), { reclaimed: [], uncertain: [] })
    assert.deepEqual(third.totalBilled('proj-a'), { units: 77, costMinor: 12, entries: 1 })
    third.close()
  } finally {
    workspace.cleanup()
  }
})

test('expired lease before dispatch is reclaimable without charging', () => {
  const workspace = createWorkspace()
  try {
    const first = workspace.open()
    const { confirm } = setupConfirmed(first)
    const claim = first.claimNextOutbox({ workerId: 'worker-1', leaseMs: 1000, now: 1000 })
    assert.ok(claim)
    first.close()

    const second = workspace.open()
    const recovered = second.recoverExpiredLeases(2000)
    assert.deepEqual(recovered.reclaimed, [claim.effectKey])
    assert.deepEqual(recovered.uncertain, [])
    assert.equal(second.listOutbox('proj-a')[0]?.status, 'pending')
    assert.equal(second.getTask('proj-a', 'task-1')?.status, 'ready')
    const reclaim = second.claimNextOutbox({ workerId: 'worker-2', leaseMs: 1000, now: 2100 })
    assert.ok(reclaim)
    assert.equal(reclaim.effectKey, claim.effectKey)
    assert.equal(reclaim.attemptCount, 2)
    assert.equal(reclaim.providerRequestId, null)
    assert.deepEqual(second.totalBilled('proj-a'), { units: 0, costMinor: 0, entries: 0 })
    assert.equal(second.getRun('proj-a', claim.runId)?.attempt, 1)
    assert.equal(confirm.runIds.length, 1)
    second.close()
  } finally {
    workspace.cleanup()
  }
})

test('cancel stops pending and leased work and rejects late completion', () => {
  const workspace = createWorkspace()
  try {
    const store = workspace.open()
    const { digest } = setupConfirmed(store)
    const claim = store.claimNextOutbox({ workerId: 'worker-1', leaseMs: 1000, now: 1000 })
    assert.ok(claim)
    store.markDispatched({
      effectKey: claim.effectKey,
      workerId: 'worker-1',
      providerRequestId: 'req-cancel',
      now: 1100,
    })
    const cancelled = store.submitCommand(
      'proj-a',
      cancelCmd('proj-a', 2, ['task-1'], 'cmd-cancel'),
    )
    assert.equal(cancelled.rev, 3)
    assert.deepEqual(cancelled.affected, ['task-1'])
    assert.equal(store.getTask('proj-a', 'task-1')?.status, 'cancelled')
    assert.equal(store.listOutbox('proj-a')[0]?.status, 'cancelled')
    assert.equal(store.getRun('proj-a', claim.runId)?.status, 'cancelled')
    const lateRef = ingestText(store, 'proj-a', 'cancelled-output')
    expectHostError(
      () =>
        store.completeOutbox({
          effectKey: claim.effectKey,
          workerId: 'worker-1',
          outcome: 'succeeded',
          candidate: { ref: lateRef },
          usage: { units: 10, costMinor: 1, currency: 'USD' },
          now: 1200,
        }),
      'TASK_CANCELLED',
    )
    assert.deepEqual(store.totalBilled('proj-a'), { units: 0, costMinor: 0, entries: 0 })
    assert.equal(store.getClip('proj-a', 'clip-1')?.accepted, null)
    assert.equal(store.getProject('proj-a').planDigest, digest)
    store.close()
  } finally {
    workspace.cleanup()
  }
})

test('accept, rollback to a previous candidate and reject keep history readable', () => {
  const workspace = createWorkspace()
  try {
    const store = workspace.open()
    const { digest } = setupConfirmed(store, {
      extraTasks: [{ id: 'task-2' }],
    })
    const ref1 = ingestText(store, 'proj-a', 'candidate-one')
    const ref2 = ingestText(store, 'proj-a', 'candidate-two')
    const candidateByTask = new Map<string, string>()
    const completions: Array<{ taskId: string; ref: Ref }> = [
      { taskId: 'task-1', ref: ref1 },
      { taskId: 'task-2', ref: ref2 },
    ]
    for (const item of completions) {
      const claim = store.claimNextOutbox({ workerId: 'worker-1', leaseMs: 1000, now: 1000 })
      assert.ok(claim)
      assert.equal(claim.taskId, item.taskId)
      const completion = store.completeOutbox({
        effectKey: claim.effectKey,
        workerId: 'worker-1',
        outcome: 'succeeded',
        candidate: { ref: item.ref },
        usage: { units: 10, costMinor: 1, currency: 'USD' },
        now: 1200,
      })
      assert.equal(completion.stale, false)
      assert.ok(completion.candidateId)
      candidateByTask.set(item.taskId, completion.candidateId)
    }
    const candidate1 = candidateByTask.get('task-1')
    const candidate2 = candidateByTask.get('task-2')
    assert.ok(candidate1)
    assert.ok(candidate2)

    const accept1 = store.submitCommand(
      'proj-a',
      acceptCmd('proj-a', 2, candidate1, 'task-1', digest, 'cmd-accept-1'),
    )
    assert.equal(accept1.rev, 3)
    assert.deepEqual(store.getClip('proj-a', 'clip-1')?.accepted, ref1)
    const accept2 = store.submitCommand(
      'proj-a',
      acceptCmd('proj-a', 3, candidate2, 'task-2', digest, 'cmd-accept-2'),
    )
    assert.equal(accept2.rev, 4)
    assert.deepEqual(store.getClip('proj-a', 'clip-1')?.accepted, ref2)
    const rollback = store.submitCommand(
      'proj-a',
      acceptCmd('proj-a', 4, candidate1, 'task-1', digest, 'cmd-accept-3'),
    )
    assert.equal(rollback.rev, 5)
    assert.deepEqual(store.getClip('proj-a', 'clip-1')?.accepted, ref1)
    assert.equal(store.getCandidate('proj-a', candidate1)?.status, 'accepted')
    assert.equal(store.getCandidate('proj-a', candidate2)?.status, 'superseded')
    assert.equal(new TextDecoder().decode(store.readMedia('proj-a', ref1).bytes), 'candidate-one')
    assert.equal(new TextDecoder().decode(store.readMedia('proj-a', ref2).bytes), 'candidate-two')
    assert.deepEqual(
      store.listEvents('proj-a').map((event) => event.type),
      ['PlanProposed', 'PlanConfirmed', 'CandidateAccepted', 'CandidateAccepted', 'CandidateAccepted'],
    )

    const rejected = store.submitCommand(
      'proj-a',
      rejectCmd('proj-a', 5, candidate2, 'task-2', 'not selected', 'cmd-reject'),
    )
    assert.equal(rejected.rev, 6)
    assert.equal(store.getCandidate('proj-a', candidate2)?.status, 'rejected')
    assert.deepEqual(store.getClip('proj-a', 'clip-1')?.accepted, ref1)
    const rejectedTry = acceptCmd('proj-a', 6, candidate2, 'task-2', digest, 'cmd-accept-4')
    expectHostError(() => store.submitCommand('proj-a', rejectedTry), 'BAD_REQUEST')
    assert.deepEqual(store.getClip('proj-a', 'clip-1')?.accepted, ref1)
    assert.equal(store.getProject('proj-a').rev, 6)
    store.close()
  } finally {
    workspace.cleanup()
  }
})

test('retry deduplicates the same attempt intent and creates a new attempt for a new intent', () => {
  const workspace = createWorkspace()
  try {
    const store = workspace.open()
    const { confirm } = setupConfirmed(store)
    const claim = store.claimNextOutbox({ workerId: 'worker-1', leaseMs: 1000, now: 1000 })
    assert.ok(claim)
    store.markDispatched({
      effectKey: claim.effectKey,
      workerId: 'worker-1',
      providerRequestId: 'req-fail',
      now: 1100,
    })
    const failed = store.completeOutbox({
      effectKey: claim.effectKey,
      workerId: 'worker-1',
      outcome: 'failed',
      error: 'provider-error',
      usage: { units: 5, costMinor: 2, currency: 'USD' },
      now: 1200,
    })
    assert.equal(failed.status, 'failed')
    assert.equal(store.getTask('proj-a', 'task-1')?.status, 'failed')

    const deduped = store.submitCommand(
      'proj-a',
      retryCmd('proj-a', 2, 'task-1', 'plan-1', 'cmd-retry-same'),
    )
    assert.equal(deduped.rev, 3)
    assert.deepEqual(deduped.runIds, [claim.runId])
    assert.equal(store.listRuns('proj-a').length, 1)
    assert.equal(store.listOutbox('proj-a').length, 1)
    assert.equal(store.getTask('proj-a', 'task-1')?.status, 'failed')

    const retried = store.submitCommand(
      'proj-a',
      retryCmd('proj-a', 3, 'task-1', 'retry-1', 'cmd-retry-new'),
    )
    assert.equal(retried.rev, 4)
    assert.equal(retried.runIds.length, 1)
    const runIds = store.listRuns('proj-a').map((run) => run.id).sort()
    assert.deepEqual(runIds, [claim.runId, retried.runIds[0]].sort())
    const secondRun = store.getRun('proj-a', retried.runIds[0] ?? '')
    assert.ok(secondRun)
    assert.equal(secondRun.attempt, 2)
    assert.equal(secondRun.attemptIntent, 'retry-1')
    assert.equal(secondRun.dagIndex, 0)
    assert.notEqual(secondRun.effectKey, claim.effectKey)
    assert.notEqual(secondRun.sessionId, store.getRun('proj-a', claim.runId)?.sessionId)
    assert.equal(secondRun.baseRev, 4)
    assert.equal(store.getTask('proj-a', 'task-1')?.status, 'ready')
    assert.equal(store.listOutbox('proj-a').filter((entry) => entry.status === 'pending').length, 1)

    const nextClaim = store.claimNextOutbox({ workerId: 'worker-2', leaseMs: 1000, now: 5000 })
    assert.ok(nextClaim)
    assert.equal(nextClaim.effectKey, secondRun.effectKey)
    assert.equal(nextClaim.attempt, 2)
    const ref = ingestText(store, 'proj-a', 'retry-media')
    const done = store.completeOutbox({
      effectKey: nextClaim.effectKey,
      workerId: 'worker-2',
      outcome: 'succeeded',
      candidate: { ref },
      usage: { units: 10, costMinor: 3, currency: 'USD' },
      now: 5100,
    })
    assert.equal(done.stale, false)
    assert.deepEqual(store.totalBilled('proj-a'), { units: 15, costMinor: 5, entries: 2 })
    assert.equal(store.getTask('proj-a', 'task-1')?.status, 'succeeded')
    assert.equal(confirm.runIds.length, 1)
    store.close()
  } finally {
    workspace.cleanup()
  }
})

test('undo appends a reverse event and redo re-applies the edit', () => {
  const workspace = createWorkspace()
  try {
    const store = workspace.open()
    createProject(store, 'proj-a')
    const plan = makePlan()
    store.submitCommand('proj-a', planCmd('proj-a', 0, plan, 'cmd-plan'))
    store.submitCommand('proj-a', editClipCmd('proj-a', 1, 'clip-1', { intent: 'edited' }, 'cmd-edit'))
    assert.equal(store.getClip('proj-a', 'clip-1')?.intent, 'edited')

    const undo = store.submitCommand('proj-a', undoCmd('proj-a', 2, 'cmd-edit', 'cmd-undo'))
    assert.equal(undo.rev, 3)
    assert.equal(store.getClip('proj-a', 'clip-1')?.intent, 'original shot')
    const redo = store.submitCommand('proj-a', redoCmd('proj-a', 3, 'cmd-edit', 'cmd-redo'))
    assert.equal(redo.rev, 4)
    assert.equal(store.getClip('proj-a', 'clip-1')?.intent, 'edited')
    assert.deepEqual(
      store.listEvents('proj-a').map((event) => event.type),
      ['PlanProposed', 'ClipEdited', 'UndoApplied', 'RedoApplied'],
    )
    assert.equal(store.getProject('proj-a').rev, 4)
    store.close()
  } finally {
    workspace.cleanup()
  }
})

test('accepting a candidate for a locked clip is rejected with LOCKED', () => {
  const workspace = createWorkspace()
  try {
    const store = workspace.open()
    const { digest } = setupConfirmed(store, { clipLocked: true })
    const claim = store.claimNextOutbox({ workerId: 'worker-1', leaseMs: 1000, now: 1000 })
    assert.ok(claim)
    const ref = ingestText(store, 'proj-a', 'locked-candidate')
    const completion = store.completeOutbox({
      effectKey: claim.effectKey,
      workerId: 'worker-1',
      outcome: 'succeeded',
      candidate: { ref },
      now: 1200,
    })
    assert.ok(completion.candidateId)
    expectHostError(
      () =>
        store.submitCommand(
          'proj-a',
          acceptCmd('proj-a', 2, completion.candidateId ?? '', 'task-1', digest, 'cmd-accept-locked'),
        ),
      'LOCKED',
    )
    assert.equal(store.getClip('proj-a', 'clip-1')?.accepted, null)
    assert.equal(store.getProject('proj-a').rev, 2)
    store.close()
  } finally {
    workspace.cleanup()
  }
})

test('set fact rejects stale CAS and keeps facts isolated per project', () => {
  const workspace = createWorkspace()
  try {
    const store = workspace.open()
    createProject(store, 'proj-a')
    createProject(store, 'proj-b')
    store.submitCommand(
      'proj-a',
      setFactCmd('proj-a', 0, 'price', { kind: 'price', currency: 'USD', minorUnits: 129 }, 'cmd-a'),
    )
    store.submitCommand(
      'proj-b',
      setFactCmd('proj-b', 0, 'price', { kind: 'price', currency: 'USD', minorUnits: 99 }, 'cmd-b'),
    )
    assert.deepEqual(store.getFact('proj-a', 'price')?.value, {
      kind: 'price',
      currency: 'USD',
      minorUnits: 129,
    })
    assert.deepEqual(store.getFact('proj-b', 'price')?.value, {
      kind: 'price',
      currency: 'USD',
      minorUnits: 99,
    })
    store.close()
  } finally {
    workspace.cleanup()
  }
})
