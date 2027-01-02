import assert from 'node:assert/strict'
import test from 'node:test'
import {
  createTaskDocumentDraft,
  createTaskDraftJournal,
  createTaskGraph,
  mountTaskForm,
  mountTaskProgress,
} from '../../packages/elements/src/index.ts'
import type { TaskProgressSnapshot } from '../../packages/elements/src/index.ts'
import { installDom, must, tick } from './dom.ts'
import { umbrellaScope } from './fixtures.ts'

interface SelectionShape {
  ref: { host: string; scope: string; graphId: string; revision: string }
  nodeId: string
  projection: string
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

test('draft journal keys drafts by real task selection, isolates tasks and blocks terminal edits', () => {
  const scope = umbrellaScope()
  const built = createTaskGraph(scope, { graphId: 'ad-draft', revision: '1' })
  const journal = createTaskDraftJournal(scope)
  const before = scope.listTasks().length
  const selPlan = built.decodeSelection(
    must(built.locators.get('node-plan'), 'plan locator'),
  ) as SelectionShape
  const selShot = built.decodeSelection(
    must(built.locators.get('node-shot-3'), 'shot locator'),
  ) as SelectionShape
  const selPrice = built.decodeSelection(
    must(built.locators.get('node-price-tag'), 'price locator'),
  ) as SelectionShape

  const planSlot = journal.slot({
    actor: 'creator-1',
    taskId: 'task-ad-plan-1',
    selection: selPlan,
    conversationId: 'task-ad-plan-1',
    decodeSelection: built.decodeSelection,
  })
  assert.equal(planSlot.read().value, null)
  const editedA = planSlot.edit({ durationSeconds: 12, fps: 25 })
  assert.deepEqual(editedA.value, { durationSeconds: 12, fps: 25 })
  const editedB = planSlot.edit({ durationSeconds: 15, fps: 25 })
  assert.deepEqual(editedB.value, { durationSeconds: 15, fps: 25 })
  assert.deepEqual(planSlot.undo().value, { durationSeconds: 12, fps: 25 })
  assert.deepEqual(planSlot.redo().value, { durationSeconds: 15, fps: 25 })

  // begin binds the edit epoch; settle only clears the applied matching epoch.
  const begun = planSlot.begin('req-draft-1')
  assert.deepEqual(begun.pending, ['req-draft-1'])
  assert.equal(planSlot.settle('req-draft-1', 'applied'), true)
  assert.equal(planSlot.read().value, null)
  assert.deepEqual(planSlot.read().pending, [])

  planSlot.begin('req-draft-2')
  const editedAfterBegin = planSlot.edit({ durationSeconds: 18, fps: 25 })
  assert.deepEqual(editedAfterBegin.value, { durationSeconds: 18, fps: 25 })
  assert.equal(planSlot.settle('req-draft-2', 'applied'), false)
  assert.deepEqual(planSlot.read().value, { durationSeconds: 18, fps: 25 })
  assert.deepEqual(planSlot.read().pending, [])

  // A different task has its own draft; edits and undo cannot leak across tasks.
  const shotSlot = journal.slot({
    actor: 'creator-1',
    taskId: 'task-ad-shot-3',
    selection: selShot,
    conversationId: 'task-ad-shot-3',
    decodeSelection: built.decodeSelection,
  })
  assert.equal(shotSlot.read().value, null)
  shotSlot.edit({ shotId: 'shot-3' })
  shotSlot.edit({ shotId: 'shot-4' })
  shotSlot.undo()
  assert.deepEqual(shotSlot.read().value, { shotId: 'shot-3' })
  assert.deepEqual(planSlot.read().value, { durationSeconds: 18, fps: 25 })

  // Foreign tasks and forged selections fail closed.
  expectCode(
    () =>
      journal.slot({
        actor: 'creator-1',
        taskId: 'task-audio-plan-1',
        selection: selPlan,
        conversationId: 'task-audio-plan-1',
        decodeSelection: built.decodeSelection,
      }),
    'DENIED',
  )
  expectCode(
    () =>
      journal.slot({
        actor: 'creator-1',
        taskId: 'task-ad-plan-1',
        selection: {
          ref: built.graph.ref,
          nodeId: 'node-audio-plan',
          projection: 'source',
        },
        decodeSelection: built.decodeSelection,
      }),
    'TARGET',
  )

  // Completed task drafts are read-only.
  const priceSlot = journal.slot({
    actor: 'creator-1',
    taskId: 'task-ad-price-tag',
    selection: selPrice,
    conversationId: 'task-ad-price-tag',
    decodeSelection: built.decodeSelection,
  })
  assert.equal(priceSlot.read().value, null)
  expectCode(() => priceSlot.edit({ priceMinor: 100 }), 'READ_ONLY')
  expectCode(() => priceSlot.begin('req-terminal'), 'READ_ONLY')
  expectCode(() => priceSlot.undo(), 'READ_ONLY')

  // Selecting nodes and opening journal slots never creates tasks.
  assert.equal(scope.listTasks().length, before)
})

test('draft controller commits only the matching identity epoch and rejects terminal or cross-project tasks', () => {
  const scope = umbrellaScope()
  const identity = {
    host: 'mixstudio',
    tenant: 'local',
    actor: 'creator-1',
    kind: 'task-form',
    target: 'task-ad-shot-3',
    authEpoch: '1',
    baseRef: 'rev-2',
    schemaRef: 'price-label@1',
    contextRef: 'ctx-ad-shot-v2',
  }
  const validate = (value: unknown): boolean =>
    typeof value === 'object' &&
    value !== null &&
    !Array.isArray(value) &&
    typeof (value as { shotId?: unknown }).shotId === 'string'

  const draft = createTaskDocumentDraft(scope, {
    taskId: 'task-ad-shot-3',
    identity,
    initial: '{"shotId":"shot-3"}',
    validate,
  })
  assert.equal(draft.readOnly, false)
  const initial = draft.read()
  assert.equal(initial.dirty, false)
  assert.equal(initial.error, null)
  assert.deepEqual(initial.parsed, { shotId: 'shot-3' })
  assert.deepEqual(initial.applied, { shotId: 'shot-3' })

  draft.edit('{"shotId":"shot-4"}')
  assert.equal(draft.read().dirty, true)
  assert.deepEqual(draft.read().parsed, { shotId: 'shot-4' })
  const version = draft.read().epoch
  assert.deepEqual(draft.begin('req-doc-1', identity, version), { shotId: 'shot-4' })
  assert.equal(draft.settle('req-doc-1', identity, 'applied'), true)
  const settled = draft.read()
  assert.equal(settled.dirty, false)
  assert.equal(settled.rebase, true)
  assert.deepEqual(settled.applied, { shotId: 'shot-4' })
  assert.deepEqual(settled.pending, [])

  assert.throws(() => draft.begin('req-doc-2', identity, draft.read().epoch), /STALE/)

  const invalidJson = draft.edit('not-json')
  assert.equal(invalidJson.error, 'INVALID')
  assert.equal(invalidJson.dirty, true)
  const invalidValue = draft.edit('{"shotId":5}')
  assert.equal(invalidValue.error, 'INVALID')

  const fresh = createTaskDocumentDraft(scope, {
    taskId: 'task-ad-shot-3',
    identity,
    initial: '{"shotId":"shot-3"}',
    validate,
  })
  fresh.edit('{"shotId":"shot-5"}')
  assert.throws(
    () =>
      fresh.begin(
        'req-doc-3',
        { ...identity, contextRef: 'ctx-other' },
        fresh.read().epoch,
      ),
    /STALE/,
  )
  assert.equal(fresh.settle('req-doc-missing', identity, 'applied'), false)

  const terminal = createTaskDocumentDraft(scope, {
    taskId: 'task-ad-price-tag',
    identity: { ...identity, target: 'task-ad-price-tag' },
    initial: '{}',
    validate: () => true,
  })
  assert.equal(terminal.readOnly, true)
  expectCode(() => terminal.edit('{}'), 'READ_ONLY')
  expectCode(() => terminal.begin('req-terminal', identity, terminal.read().epoch), 'READ_ONLY')

  expectCode(
    () =>
      createTaskDocumentDraft(scope, {
        taskId: 'task-audio-plan-1',
        identity: { ...identity, target: 'task-audio-plan-1' },
        initial: '{}',
        validate: () => true,
      }),
    'DENIED',
  )

  fresh.destroy()
  assert.throws(() => fresh.edit('{"shotId":"shot-6"}'), /DISPOSED/)
})

test('mountTaskForm mounts de-ui/form and returns typed submit events; terminal tasks stay locked', async () => {
  const { host, window, cleanup } = installDom()
  try {
    const scope = umbrellaScope()
    const submitted: Array<{
      values: Record<string, unknown>
      context: { projectId: string; taskId: string; taskRevision: number }
    }> = []
    const form = mountTaskForm(host, {
      scope,
      taskId: 'task-ad-shot-3',
      title: '生成参数',
      fields: [
        { name: 'shotId', type: 'string', label: '镜头', required: true, value: 'shot-3' },
        { name: 'startFrame', type: 'integer', label: '起始帧', required: true, value: 150 },
        { name: 'locked', type: 'boolean', label: '锁定' },
      ],
      onSubmit: (values, context) => {
        submitted.push({ values, context })
      },
    })
    assert.equal(form.readOnly, false)
    const shadow = must(host.shadowRoot, 'form shadow')
    const startFrame = must(
      shadow.querySelector('input[name="startFrame"]') as HTMLInputElement | null,
      'startFrame input',
    )
    assert.equal(startFrame.value, '150')
    startFrame.value = '288'
    startFrame.dispatchEvent(new window.Event('input', { bubbles: true }))
    const formElement = must(shadow.querySelector('form') as HTMLFormElement | null, 'form')
    formElement.dispatchEvent(new window.Event('submit', { bubbles: true, cancelable: true }))
    await tick()

    assert.equal(submitted.length, 1)
    const first = must(submitted[0], 'submitted')
    assert.deepEqual(first.values, { shotId: 'shot-3', startFrame: 288 })
    assert.deepEqual(first.context, {
      projectId: 'proj-umbrella',
      taskId: 'task-ad-shot-3',
      taskRevision: 2,
    })
    assert.equal(startFrame.disabled, true)

    let completedSubmits = 0
    const completedHost = window.document.createElement('div')
    window.document.body.append(completedHost)
    const completedForm = mountTaskForm(completedHost, {
      scope,
      taskId: 'task-ad-price-tag',
      title: '已提交价签',
      fields: [{ name: 'priceMinor', type: 'integer', label: '价格（分）', required: true, value: 12900 }],
      onSubmit: () => {
        completedSubmits += 1
      },
    })
    assert.equal(completedForm.readOnly, true)
    const completedShadow = must(completedHost.shadowRoot, 'completed form shadow')
    const completedInput = must(
      completedShadow.querySelector('input') as HTMLInputElement | null,
      'completed input',
    )
    assert.equal(completedInput.disabled, true)
    const completedElement = must(
      completedShadow.querySelector('form') as HTMLFormElement | null,
      'completed form',
    )
    completedElement.dispatchEvent(new window.Event('submit', { bubbles: true, cancelable: true }))
    await tick()
    assert.equal(completedSubmits, 0)

    const foreignHost = window.document.createElement('div')
    window.document.body.append(foreignHost)
    expectCode(
      () =>
        mountTaskForm(foreignHost, {
          scope,
          taskId: 'task-audio-plan-1',
          fields: [{ name: 'x', type: 'integer', required: true }],
          onSubmit: () => {},
        }),
      'DENIED',
    )
    assert.equal(foreignHost.shadowRoot, null)

    form.destroy()
    completedForm.destroy()
  } finally {
    cleanup()
  }
})

test('mountTaskProgress mounts de-ui/progress and wires cancel, update and failure events', async () => {
  const { host, window, cleanup } = installDom()
  try {
    const scope = umbrellaScope()
    const cancelled: string[] = []
    const failures: string[] = []
    let emit: ((snapshot: TaskProgressSnapshot) => void) | undefined
    let unsubscribed = false
    const progress = mountTaskProgress(host, {
      scope,
      taskId: 'task-ad-shot-3',
      runId: 'run-task-ad-shot-3-1',
      subscribe: (_id, push) => {
        emit = push
        return () => {
          unsubscribed = true
        }
      },
      cancel: async (id) => {
        cancelled.push(id)
      },
      onFailure: (id) => {
        failures.push(id)
      },
    })
    assert.equal(progress.taskId, 'task-ad-shot-3')
    progress.update('run-task-ad-shot-3-1', {
      label: '生成第三镜',
      status: 'running',
      value: 0.4,
    })
    const status = must(host.querySelector('[role="status"]') as HTMLElement | null, 'status')
    assert.match(status.textContent ?? '', /生成第三镜 · running/)
    const bar = must(host.querySelector('progress') as HTMLProgressElement | null, 'progress')
    assert.equal(bar.value, 0.4)
    const cancelButton = must(host.querySelector('button') as HTMLButtonElement | null, 'cancel')
    assert.equal(cancelButton.hidden, false)
    cancelButton.click()
    await tick()
    assert.deepEqual(cancelled, ['run-task-ad-shot-3-1'])

    const push = must(emit, 'subscribe emitter')
    push({ label: '生成第三镜', status: 'completed', value: 1 })
    assert.match(status.textContent ?? '', /生成第三镜 · completed/)
    assert.equal(cancelButton.hidden, true)
    assert.equal(bar.value, 1)
    progress.destroy()
    assert.equal(unsubscribed, true)
    assert.equal(host.children.length, 0)

    // Cancellation failure surfaces through onFailure.
    const failureHost = window.document.createElement('div')
    window.document.body.append(failureHost)
    const failing = mountTaskProgress(failureHost, {
      scope,
      taskId: 'task-ad-shot-3',
      runId: 'run-task-ad-shot-3-2',
      cancel: async () => {
        throw new Error('cancelled rejected')
      },
      onFailure: (id) => {
        failures.push(id)
      },
    })
    failing.update('run-task-ad-shot-3-2', {
      label: '生成第三镜',
      status: 'running',
      value: 0.1,
    })
    const failingButton = must(
      failureHost.querySelector('button') as HTMLButtonElement | null,
      'failing cancel',
    )
    failingButton.click()
    await tick()
    await tick()
    assert.deepEqual(failures, ['run-task-ad-shot-3-2'])
    failing.destroy()

    // Completed tasks cannot accept running updates or cancel requests.
    const doneHost = window.document.createElement('div')
    window.document.body.append(doneHost)
    let doneCancelCalls = 0
    const done = mountTaskProgress(doneHost, {
      scope,
      taskId: 'task-ad-price-tag',
      runId: 'run-task-ad-price-tag-1',
      cancel: async () => {
        doneCancelCalls += 1
      },
    })
    assert.equal(done.readOnly, true)
    done.update('run-task-ad-price-tag-1', {
      label: '价签完成',
      status: 'completed',
      value: 1,
    })
    const doneButton = must(
      doneHost.querySelector('button') as HTMLButtonElement | null,
      'done cancel',
    )
    assert.equal(doneButton.hidden, true)
    expectCode(
      () =>
        done.update('run-task-ad-price-tag-1', {
          label: '价签完成',
          status: 'running',
        }),
      'READ_ONLY',
    )
    await assert.rejects(
      async () => done.cancel('run-task-ad-price-tag-1'),
      (error: unknown) => (error as { code?: string }).code === 'READ_ONLY',
    )
    assert.equal(doneCancelCalls, 0)
    done.destroy()

    const foreignHost = window.document.createElement('div')
    window.document.body.append(foreignHost)
    expectCode(
      () =>
        mountTaskProgress(foreignHost, {
          scope,
          taskId: 'task-audio-plan-1',
          runId: 'run-task-audio-plan-1-1',
        }),
      'DENIED',
    )
    assert.equal(foreignHost.children.length, 0)
  } finally {
    cleanup()
  }
})
