import assert from 'node:assert/strict'
import { DatabaseSync } from 'node:sqlite'
import test from 'node:test'
import { Worker } from 'node:worker_threads'
import { openHostDb } from '../../apps/host/db/index.ts'
import { computePlanDigest } from '../../packages/ports/src/index.ts'
import type { Command, CommandResult } from '../../packages/ports/src/index.ts'
import {
  confirmCmd,
  createProject,
  createWorkspace,
  editClipCmd,
  expectHostError,
  ingestText,
  makePlan,
  planCmd,
  setFactCmd,
} from './helpers.ts'

interface WriterReply {
  ok: boolean
  result?: CommandResult
  code?: string
  message?: string
}

function runWriters(
  workspace: ReturnType<typeof createWorkspace>,
  projectId: string,
  commands: Command[],
): Promise<WriterReply[]> {
  const startAt = Date.now() + 80
  return Promise.all(
    commands.map(
      (command) =>
        new Promise<WriterReply>((resolve, reject) => {
          const worker = new Worker(new URL('./helpers/writer-worker.ts', import.meta.url), {
            workerData: {
              dbPath: workspace.dbPath,
              mediaRoot: workspace.mediaRoot,
              projectId,
              command,
              startAt,
            },
          })
          worker.once('message', (message: WriterReply) => resolve(message))
          worker.once('error', (error: Error) => reject(error))
        }),
    ),
  )
}

function rawRowCount(dbPath: string, table: string): number {
  const raw = new DatabaseSync(dbPath)
  try {
    const row = raw.prepare(`SELECT COUNT(*) AS count FROM ${table}`).get() as { count: number }
    return row.count
  } finally {
    raw.close()
  }
}

test('Plan and Confirm commit event, read model and outbox in one transaction', () => {
  const workspace = createWorkspace()
  try {
    const store = workspace.open()
    createProject(store, 'proj-a')
    const ref = ingestText(store, 'proj-a', 'source-media')
    const plan = makePlan({ clipRefs: [ref] })
    const digest = computePlanDigest(plan)

    const planned = store.submitCommand('proj-a', planCmd('proj-a', 0, plan, 'cmd-plan'))
    assert.deepEqual(planned, {
      rev: 1,
      eventIds: ['evt-1'],
      affected: ['task-1', 'clip-1'],
      kept: [],
      conflicts: [],
      runIds: [],
    })
    assert.equal(store.getProject('proj-a').rev, 1)
    assert.equal(store.listEvents('proj-a').at(-1)?.seq, 1)
    assert.equal(store.getProject('proj-a').planDigest, digest)
    assert.equal(store.listPlans('proj-a').length, 1)
    assert.equal(store.listPlans('proj-a')[0]?.status, 'draft')
    assert.deepEqual(store.listEvents('proj-a').map((event) => event.type), ['PlanProposed'])
    assert.equal(store.listOutbox('proj-a').length, 0)
    const clips = store.listClips('proj-a')
    assert.equal(clips.length, 1)
    assert.deepEqual(clips[0]?.references, [ref])
    assert.equal(clips[0]?.accepted, null)
    assert.equal(store.getTask('proj-a', 'task-1')?.status, 'planned')

    const confirmed = store.submitCommand(
      'proj-a',
      confirmCmd('proj-a', 1, 1, digest, 'cmd-confirm'),
    )
    assert.equal(confirmed.rev, 2)
    assert.deepEqual(confirmed.eventIds, ['evt-2'])
    assert.deepEqual(confirmed.affected, ['task-1'])
    assert.equal(confirmed.runIds.length, 1)
    const runId = confirmed.runIds[0]
    assert.ok(runId)
    assert.equal(store.listEvents('proj-a').length, 2)
    assert.equal(store.listEvents('proj-a')[1]?.type, 'PlanConfirmed')
    assert.equal(store.listPlans('proj-a')[0]?.status, 'confirmed')
    assert.equal(store.getTask('proj-a', 'task-1')?.status, 'ready')
    const runs = store.listRuns('proj-a')
    assert.equal(runs.length, 1)
    const run = runs[0]
    assert.ok(run)
    assert.equal(run.id, runId)
    assert.equal(run.attempt, 1)
    assert.equal(run.attemptIntent, 'plan-1')
    assert.equal(run.baseRev, 2)
    assert.equal(run.planDigest, digest)
    assert.equal(run.status, 'queued')
    assert.match(run.sessionId, /^sess-/u)
    assert.match(run.effectKey, /^[a-f0-9]{64}$/u)
    const outbox = store.listOutbox('proj-a')
    assert.equal(outbox.length, 1)
    assert.equal(outbox[0]?.status, 'pending')
    assert.equal(outbox[0]?.effectKey, run.effectKey)
    assert.equal(outbox[0]?.runId, runId)
    assert.equal(outbox[0]?.taskId, 'task-1')
    assert.equal(outbox[0]?.kind, 'task')
    store.close()
  } finally {
    workspace.cleanup()
  }
})

test('Confirm rolls back event, command row, read model and outbox together on fault', () => {
  const workspace = createWorkspace()
  try {
    const store = workspace.open()
    createProject(store, 'proj-a')
    const plan = makePlan()
    const digest = computePlanDigest(plan)
    store.submitCommand('proj-a', planCmd('proj-a', 0, plan, 'cmd-plan'))

    expectHostError(
      () =>
        store.submitCommand('proj-a', confirmCmd('proj-a', 1, 1, digest, 'cmd-confirm'), {
          faults: { failBeforeOutboxInsert: true },
        }),
      'STORAGE_FULL',
    )
    assert.equal(store.getProject('proj-a').rev, 1)
    assert.equal(store.listEvents('proj-a').length, 1)
    assert.equal(store.listPlans('proj-a')[0]?.status, 'draft')
    assert.equal(store.getTask('proj-a', 'task-1')?.status, 'planned')
    assert.equal(store.listRuns('proj-a').length, 0)
    assert.equal(store.listOutbox('proj-a').length, 0)
    assert.equal(rawRowCount(workspace.dbPath, 'commands'), 1)

    expectHostError(
      () =>
        store.submitCommand('proj-a', confirmCmd('proj-a', 1, 1, digest, 'cmd-confirm'), {
          faults: { failBeforeCommit: true },
        }),
      'STORAGE_FULL',
    )
    assert.equal(store.getProject('proj-a').rev, 1)
    assert.equal(store.listOutbox('proj-a').length, 0)
    assert.equal(rawRowCount(workspace.dbPath, 'commands'), 1)

    const confirmed = store.submitCommand('proj-a', confirmCmd('proj-a', 1, 1, digest, 'cmd-confirm'))
    assert.equal(confirmed.rev, 2)
    assert.equal(store.listOutbox('proj-a').length, 1)
    assert.equal(store.getTask('proj-a', 'task-1')?.status, 'ready')
    assert.equal(rawRowCount(workspace.dbPath, 'commands'), 2)
    store.close()
  } finally {
    workspace.cleanup()
  }
})

test('SQLITE_FULL during a command commit leaves no partial state and retry succeeds', () => {
  const workspace = createWorkspace()
  try {
    const setup = workspace.open()
    createProject(setup, 'proj-a')
    setup.close()
    const raw = new DatabaseSync(workspace.dbPath)
    let pageCount = 0
    try {
      raw.exec('PRAGMA busy_timeout = 5000')
      pageCount = (raw.prepare('PRAGMA page_count').get() as { page_count: number }).page_count
    } finally {
      raw.close()
    }
    const limited = openHostDb({
      dbPath: workspace.dbPath,
      mediaRoot: workspace.mediaRoot,
      maxPageCount: pageCount,
    })
    const bigText = 'x'.repeat(200000)
    const command = setFactCmd('proj-a', 0, 'big', { kind: 'text', text: bigText }, 'cmd-big')
    expectHostError(() => limited.submitCommand('proj-a', command), 'STORAGE_FULL')
    assert.equal(limited.getProject('proj-a').rev, 0)
    assert.equal(limited.listFacts('proj-a').length, 0)
    assert.equal(limited.listEvents('proj-a').length, 0)
    assert.equal(rawRowCount(workspace.dbPath, 'commands'), 0)
    limited.close()

    const reopened = workspace.open()
    const committed = reopened.submitCommand('proj-a', command)
    assert.equal(committed.rev, 1)
    assert.equal(reopened.listFacts('proj-a')[0]?.field, 'big')
    assert.equal(reopened.listEvents('proj-a').length, 1)
    reopened.close()
  } finally {
    workspace.cleanup()
  }
})

test('expectedRev CAS rejects stale writers without changing business state', () => {
  const workspace = createWorkspace()
  try {
    const store = workspace.open()
    createProject(store, 'proj-a')
    const plan = makePlan()
    store.submitCommand('proj-a', planCmd('proj-a', 0, plan, 'cmd-plan'))
    const stale = editClipCmd('proj-a', 0, 'clip-1', { intent: 'stale edit' }, 'cmd-stale')
    expectHostError(() => store.submitCommand('proj-a', stale), 'STALE_REV')
    assert.equal(store.getProject('proj-a').rev, 1)
    assert.equal(store.listEvents('proj-a').length, 1)
    assert.equal(store.getClip('proj-a', 'clip-1')?.intent, 'original shot')
    assert.equal(rawRowCount(workspace.dbPath, 'commands'), 1)

    const fresh = editClipCmd('proj-a', 1, 'clip-1', { intent: 'fresh edit' }, 'cmd-fresh')
    const result = store.submitCommand('proj-a', fresh)
    assert.equal(result.rev, 2)
    assert.equal(store.getClip('proj-a', 'clip-1')?.intent, 'fresh edit')
    store.close()
  } finally {
    workspace.cleanup()
  }
})

test('same command id replays the original result and rejects a different digest', () => {
  const workspace = createWorkspace()
  try {
    const store = workspace.open()
    createProject(store, 'proj-a')
    const plan = makePlan()
    const command = planCmd('proj-a', 0, plan, 'cmd-idem')
    const first = store.submitCommand('proj-a', command)
    const replay = store.submitCommand('proj-a', command)
    assert.deepEqual(replay, first)
    assert.equal(store.getProject('proj-a').rev, 1)
    assert.equal(store.listEvents('proj-a').length, 1)
    assert.equal(rawRowCount(workspace.dbPath, 'commands'), 1)

    const conflicting = planCmd(
      'proj-a',
      0,
      makePlan({ intent: 'different plan body' }),
      'cmd-idem',
    )
    expectHostError(() => store.submitCommand('proj-a', conflicting), 'IDEMPOTENCY_CONFLICT')
    assert.equal(store.getProject('proj-a').rev, 1)
    assert.equal(store.listEvents('proj-a').length, 1)
    assert.equal(store.listClips('proj-a')[0]?.intent, 'original shot')
    store.close()
  } finally {
    workspace.cleanup()
  }
})

test('locked clips reject edits and keep the projection unchanged', () => {
  const workspace = createWorkspace()
  try {
    const store = workspace.open()
    createProject(store, 'proj-a')
    const plan = makePlan({ clipLocked: true })
    store.submitCommand('proj-a', planCmd('proj-a', 0, plan, 'cmd-plan'))
    expectHostError(
      () => store.submitCommand('proj-a', editClipCmd('proj-a', 1, 'clip-1', { intent: 'nope' })),
      'LOCKED',
    )
    assert.equal(store.getProject('proj-a').rev, 1)
    assert.equal(store.getClip('proj-a', 'clip-1')?.intent, 'original shot')
    assert.equal(store.getClip('proj-a', 'clip-1')?.locked, true)
    store.close()
  } finally {
    workspace.cleanup()
  }
})

test('two writers submitting different commands for the same rev commit exactly once', async () => {
  const workspace = createWorkspace()
  try {
    const store = workspace.open()
    createProject(store, 'proj-a')
    store.close()
    const replies = await runWriters(workspace, 'proj-a', [
      setFactCmd('proj-a', 0, 'color', { kind: 'text', text: 'mint' }, 'cmd-writer-a'),
      setFactCmd('proj-a', 0, 'price', { kind: 'integer', value: 129 }, 'cmd-writer-b'),
    ])
    const successes = replies.filter((reply) => reply.ok)
    const failures = replies.filter((reply) => !reply.ok)
    assert.equal(successes.length, 1)
    assert.equal(failures.length, 1)
    assert.equal(successes[0]?.result?.rev, 1)
    assert.equal(failures[0]?.code, 'STALE_REV')

    const reopened = workspace.open()
    assert.equal(reopened.getProject('proj-a').rev, 1)
    assert.equal(reopened.listEvents('proj-a').length, 1)
    assert.equal(reopened.listFacts('proj-a').length, 1)
    assert.equal(rawRowCount(workspace.dbPath, 'commands'), 1)
    assert.equal(rawRowCount(workspace.dbPath, 'events'), 1)
    reopened.close()
  } finally {
    workspace.cleanup()
  }
})

test('two writers submitting the same command id commit once and both observe the same result', async () => {
  const workspace = createWorkspace()
  try {
    const store = workspace.open()
    createProject(store, 'proj-a')
    store.close()
    const command = setFactCmd('proj-a', 0, 'color', { kind: 'text', text: 'mint' }, 'cmd-shared')
    const replies = await runWriters(workspace, 'proj-a', [command, command])
    assert.ok(replies.every((reply) => reply.ok), JSON.stringify(replies))
    assert.deepEqual(replies[0]?.result, replies[1]?.result)
    assert.equal(replies[0]?.result?.rev, 1)

    const reopened = workspace.open()
    assert.equal(reopened.getProject('proj-a').rev, 1)
    assert.equal(reopened.listEvents('proj-a').length, 1)
    assert.equal(reopened.listFacts('proj-a').length, 1)
    assert.equal(rawRowCount(workspace.dbPath, 'commands'), 1)
    assert.equal(rawRowCount(workspace.dbPath, 'events'), 1)
    reopened.close()
  } finally {
    workspace.cleanup()
  }
})
