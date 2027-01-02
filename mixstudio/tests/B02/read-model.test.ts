import assert from 'node:assert/strict'
import test from 'node:test'
import { computePlanDigest } from '../../packages/ports/src/index.ts'
import {
  createProject,
  createWorkspace,
  editClipCmd,
  expectHostError,
  ingestText,
  makePlan,
  planCmd,
} from './helpers.ts'

test('conversations are append-only after close and successors do not share identity', () => {
  const workspace = createWorkspace()
  try {
    const store = workspace.open()
    createProject(store, 'proj-a')
    createProject(store, 'proj-b')
    const conversation = store.createConversation('proj-a', { id: 'conv-1', title: 'first chat' })
    assert.equal(conversation.id, 'conv-1')
    assert.equal(conversation.readonly, false)
    const user = store.appendMessage('proj-a', 'conv-1', {
      id: 'msg-1',
      role: 'user',
      text: 'make it shorter',
      clientId: 'client-1',
    })
    const replay = store.appendMessage('proj-a', 'conv-1', {
      id: 'msg-2',
      role: 'user',
      text: 'make it shorter',
      clientId: 'client-1',
    })
    assert.equal(replay.id, user.id)
    store.appendMessage('proj-a', 'conv-1', {
      id: 'msg-3',
      role: 'assistant',
      text: 'proposal attached',
    })
    assert.equal(store.listMessages('proj-a', 'conv-1').length, 2)
    const closed = store.closeConversation('proj-a', 'conv-1')
    assert.equal(closed.readonly, true)
    expectHostError(
      () =>
        store.appendMessage('proj-a', 'conv-1', {
          id: 'msg-4',
          role: 'user',
          text: 'late message',
        }),
      'LOCKED',
    )
    assert.equal(store.listMessages('proj-a', 'conv-1').length, 2)
    const successor = store.createSuccessorConversation('proj-a', 'conv-1')
    assert.notEqual(successor.id, 'conv-1')
    assert.equal(successor.predecessorId, 'conv-1')
    assert.equal(successor.readonly, false)
    store.appendMessage('proj-a', successor.id, {
      id: 'msg-5',
      role: 'user',
      text: 'continue',
    })
    assert.equal(store.listMessages('proj-a', successor.id).length, 1)
    expectHostError(
      () => store.listMessages('proj-b', 'conv-1'),
      'NOT_FOUND',
    )
    store.close()
  } finally {
    workspace.cleanup()
  }
})

test('drafts are project-isolated and replaceable by id', () => {
  const workspace = createWorkspace()
  try {
    const store = workspace.open()
    createProject(store, 'proj-a')
    createProject(store, 'proj-b')
    const saved = store.saveDraft('proj-a', {
      id: 'draft-1',
      kind: 'chat',
      scope: ['project:proj-a'],
      payload: { text: 'draft v1' },
    })
    assert.equal(saved.id, 'draft-1')
    assert.deepEqual(store.getDraft('proj-a', 'draft-1')?.payload, { text: 'draft v1' })
    store.saveDraft('proj-a', {
      id: 'draft-1',
      kind: 'chat',
      scope: ['project:proj-a', 'clip:clip-1'],
      payload: { text: 'draft v2' },
    })
    assert.deepEqual(store.getDraft('proj-a', 'draft-1')?.payload, { text: 'draft v2' })
    assert.deepEqual(store.getDraft('proj-a', 'draft-1')?.scope, ['project:proj-a', 'clip:clip-1'])
    assert.equal(store.getDraft('proj-b', 'draft-1'), null)
    assert.equal(store.deleteDraft('proj-a', 'draft-1'), true)
    assert.equal(store.getDraft('proj-a', 'draft-1'), null)
    assert.equal(store.deleteDraft('proj-a', 'draft-1'), false)
    store.close()
  } finally {
    workspace.cleanup()
  }
})

test('plans persist links and clip projections for the current revision', () => {
  const workspace = createWorkspace()
  try {
    const store = workspace.open()
    createProject(store, 'proj-a')
    const ref = ingestText(store, 'proj-a', 'link-source')
    const plan = makePlan({ clipRefs: [ref] })
    plan.links = [{ from: 'clip-1', to: 'track-1', kind: 'references', hard: false }]
    const digest = computePlanDigest(plan)
    store.submitCommand('proj-a', planCmd('proj-a', 0, plan, 'cmd-plan'))
    const links = store.listLinks('proj-a')
    assert.equal(links.length, 1)
    assert.equal(links[0]?.from, 'clip-1')
    assert.equal(links[0]?.to, 'track-1')
    assert.equal(links[0]?.kind, 'references')
    assert.equal(links[0]?.hard, false)
    assert.equal(store.getProject('proj-a').planDigest, digest)
    store.submitCommand(
      'proj-a',
      editClipCmd('proj-a', 1, 'clip-1', { intent: 'with links' }, 'cmd-edit'),
    )
    assert.equal(store.getClip('proj-a', 'clip-1')?.intent, 'with links')
    assert.equal(store.listLinks('proj-a').length, 1)
    store.close()
  } finally {
    workspace.cleanup()
  }
})

test('experiences only activate with an accepted candidate and a passing check', () => {
  const workspace = createWorkspace()
  try {
    const store = workspace.open()
    createProject(store, 'proj-a')
    const plan = makePlan({ extraTasks: [{ id: 'task-2' }] })
    const digest = computePlanDigest(plan)
    store.submitCommand('proj-a', planCmd('proj-a', 0, plan, 'cmd-plan'))
    store.submitCommand('proj-a', {
      id: 'cmd-confirm',
      projectId: 'proj-a',
      expectedRev: 1,
      type: 'Confirm',
      payload: { planRev: 1 },
      scope: ['project:proj-a'],
      planDigest: digest,
    })
    const refs = [
      ingestText(store, 'proj-a', 'exp-media-1'),
      ingestText(store, 'proj-a', 'exp-media-2'),
    ]
    const candidateIds: string[] = []
    for (const [index, ref] of refs.entries()) {
      const claim = store.claimNextOutbox({ workerId: 'worker-1', leaseMs: 1000, now: 1000 })
      assert.ok(claim)
      const completion = store.completeOutbox({
        effectKey: claim.effectKey,
        workerId: 'worker-1',
        outcome: 'succeeded',
        candidate: { ref },
        now: 1200 + index,
      })
      assert.ok(completion.candidateId)
      candidateIds.push(completion.candidateId)
    }
    const acceptedCandidate = candidateIds[0]
    const pendingCandidate = candidateIds[1]
    assert.ok(acceptedCandidate)
    assert.ok(pendingCandidate)
    store.submitCommand('proj-a', {
      id: 'cmd-accept',
      projectId: 'proj-a',
      expectedRev: 2,
      type: 'Accept',
      payload: { candidateId: acceptedCandidate, taskId: 'task-1' },
      scope: ['project:proj-a', 'task:task-1'],
      planDigest: digest,
    })

    const passCheck = store.recordCheck('proj-a', {
      id: 'check-pass',
      candidateId: acceptedCandidate,
      targetKind: 'candidate',
      targetId: acceptedCandidate,
      ruleId: 'rule-delivery',
      ruleVersion: '1',
      status: 'pass',
      metrics: { peakDb: -1.2 },
      evidence: { source: 'measurement' },
    })
    assert.equal(passCheck.status, 'pass')
    const failCheck = store.recordCheck('proj-a', {
      id: 'check-fail',
      candidateId: pendingCandidate,
      targetKind: 'candidate',
      targetId: pendingCandidate,
      ruleId: 'rule-delivery',
      ruleVersion: '1',
      status: 'fail',
      evidence: { reason: 'too loud' },
    })
    assert.equal(failCheck.status, 'fail')

    const recorded = store.recordExperience('proj-a', {
      id: 'exp-1',
      scene: 'ad-price',
      candidateId: acceptedCandidate,
      checkId: 'check-pass',
      recipeDigest: digest,
    })
    assert.equal(recorded.approved, false)
    assert.equal(store.listExperiences('proj-a', { activeOnly: true }).length, 0)
    const activated = store.activateExperience('proj-a', 'exp-1')
    assert.equal(activated.approved, true)
    assert.equal(store.listExperiences('proj-a', { activeOnly: true }).length, 1)

    expectHostError(
      () =>
        store.recordExperience('proj-a', {
          id: 'exp-2',
          scene: 'ad-price',
          candidateId: pendingCandidate,
          checkId: 'check-pass',
        }),
      'BAD_REQUEST',
    )
    expectHostError(
      () =>
        store.recordExperience('proj-a', {
          id: 'exp-3',
          scene: 'ad-price',
          candidateId: acceptedCandidate,
          checkId: 'check-fail',
        }),
      'BAD_REQUEST',
    )
    assert.equal(store.getProject('proj-a').rev, 3)
    store.close()
  } finally {
    workspace.cleanup()
  }
})
