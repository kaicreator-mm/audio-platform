import assert from 'node:assert/strict'
import test from 'node:test'
import { bindTask } from '@kaicreator/de-core/task-dag'
import {
  createTaskGraph,
  createTaskScope,
  mountTaskBoard,
  mountTaskReview,
} from '../../packages/elements/src/index.ts'
import type { TaskSnapshot } from '../../packages/elements/src/index.ts'
import { installDom, must, tick } from './dom.ts'
import {
  ALL_TASKS,
  AUDIO_ONLY_PLAN,
  DEFINITIONS,
  T0,
  UM_ACTIVE_PLAN,
  UM_ACTIVE_SHOT,
  umbrellaScope,
} from './fixtures.ts'

interface SelectionShape {
  ref: { host: string; scope: string; graphId: string; revision: string }
  nodeId: string
  projection: string
}

interface ContextShape {
  projectId: string
  taskId: string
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

function buttonByText(root: ParentNode, text: string): HTMLButtonElement {
  const button = Array.from(root.querySelectorAll('button')).find(
    (item) => (item.textContent ?? '').trim() === text,
  )
  return must(button as HTMLButtonElement | undefined, `button ${text}`)
}

function graphRoot(host: HTMLElement): ShadowRoot {
  const shadow = must(host.shadowRoot, 'board shadow')
  const canvas = must(shadow.querySelector('div.canvas') as HTMLElement | null, 'graph canvas')
  return must(canvas.shadowRoot, 'graph shadow')
}

function nodeButton(root: ParentNode, nodeId: string): HTMLButtonElement {
  const button = Array.from(root.querySelectorAll('button.item')).find((item) =>
    (item.textContent ?? '').includes(nodeId),
  )
  return must(button as HTMLButtonElement | undefined, `node button ${nodeId}`)
}

test('createTaskGraph binds real task IDs through bindTask and strict selectionIndex', () => {
  const scope = umbrellaScope()
  const before = scope.listTasks().length
  const built = createTaskGraph(scope, { graphId: 'ad-umbrella-dag', revision: '7' })

  assert.equal(built.graph.schema, 'graph.v1')
  assert.deepEqual(built.graph.ref, {
    host: 'mixstudio',
    scope: 'proj-umbrella',
    graphId: 'ad-umbrella-dag',
    revision: '7',
  })
  assert.deepEqual(
    built.graph.nodes.map((node) => node.id),
    ['node-plan', 'node-shot-3', 'node-price-tag', 'node-audio-mix'],
  )
  assert.equal(built.graph.nodes.some((node) => node.id === 'node-audio-plan'), false)
  assert.deepEqual(
    built.graph.edges.map((edge) => [edge.from.node, edge.kind, edge.to.node]),
    [
      ['node-plan', 'control', 'node-shot-3'],
      ['node-shot-3', 'control', 'node-price-tag'],
      ['node-shot-3', 'control', 'node-audio-mix'],
    ],
  )
  assert.equal(built.analysis.valid, true)
  assert.deepEqual(built.analysis.layers, [
    ['node-plan'],
    ['node-shot-3'],
    ['node-price-tag', 'node-audio-mix'],
  ])
  assert.equal(built.taskByNode.get('node-plan'), 'task-ad-plan-1')
  assert.equal(built.nodeByTask.get('task-ad-price-tag'), 'node-price-tag')

  const planBinding = must(built.bindings.get('node-plan'), 'plan binding') as Record<string, unknown>
  assert.deepEqual(planBinding, {
    ref: built.graph.ref,
    nodeId: 'node-plan',
    externalTaskRef: 'task-ad-plan-1',
    contextVersion: 'ctx-ad-plan-v3',
    definition: { id: 'ad-plan', version: '1.0.0' },
    instanceId: 'task-ad-plan-1',
  })

  const planLocator = must(built.locators.get('node-plan'), 'plan locator') as SelectionShape
  assert.deepEqual(planLocator, {
    ref: built.graph.ref,
    nodeId: 'node-plan',
    projection: 'source',
  })
  assert.deepEqual(built.decodeSelection(planLocator), planLocator)
  expectCode(
    () => built.decodeSelection({ ...planLocator, nodeId: 'node-audio-plan' }),
    'TARGET',
  )
  expectCode(
    () =>
      built.decodeSelection({
        ...planLocator,
        ref: { ...planLocator.ref, scope: 'proj-audio-only' },
      }),
    'TARGET',
  )

  // DE bindTask refuses forged instances and unregistered bindings.
  expectCode(
    () =>
      bindTask(
        built.graph,
        planBinding,
        {
          id: 'task-ad-plan-1',
          definitionId: 'ad-plan',
          version: '1.0.0',
          contextVersion: 'ctx-forged',
          nodeId: 'node-plan',
        },
        planBinding,
      ),
    'INSTANCE',
  )
  expectCode(
    () =>
      bindTask(
        built.graph,
        { ...planBinding, nodeId: 'node-shot-3' },
        {
          id: 'task-ad-plan-1',
          definitionId: 'ad-plan',
          version: '1.0.0',
          contextVersion: 'ctx-ad-plan-v3',
          nodeId: 'node-plan',
        },
        planBinding,
      ),
    'REGISTRATION',
  )

  // Foreign task IDs are never added to a project graph.
  expectCode(() => createTaskGraph(scope, { taskIds: ['task-audio-plan-1'] }), 'DENIED')
  assert.equal(scope.listTasks().length, before)
})

test('createTaskGraph only accepts task IDs in dependsOn and hashes real task content', () => {
  const scope = umbrellaScope()
  const base = createTaskGraph(scope, { graphId: 'digest-graph', revision: '1' })
  const again = createTaskGraph(scope, { graphId: 'digest-graph', revision: '1' })
  assert.equal(base.graph.sourceDigest, again.graph.sourceDigest)
  assert.notEqual(base.graph.sourceDigest, 'tasks:proj-umbrella:1:4:3')

  const changedValues = umbrellaScope(
    ALL_TASKS.map((task) =>
      task.taskId === 'task-ad-shot-3'
        ? { ...task, values: { ...task.values, shotId: 'shot-9' } }
        : task,
    ),
  )
  const changed = createTaskGraph(changedValues, { graphId: 'digest-graph', revision: '1' })
  assert.notEqual(changed.graph.sourceDigest, base.graph.sourceDigest)

  const changedTitle = umbrellaScope(
    ALL_TASKS.map((task) =>
      task.taskId === 'task-ad-plan-1' ? { ...task, title: '改过的标题' } : task,
    ),
  )
  const retitled = createTaskGraph(changedTitle, { graphId: 'digest-graph', revision: '1' })
  assert.notEqual(retitled.graph.sourceDigest, base.graph.sourceDigest)

  const changedRevision = umbrellaScope(
    ALL_TASKS.map((task) =>
      task.taskId === 'task-ad-shot-3' ? { ...task, revision: 9 } : task,
    ),
  )
  const revised = createTaskGraph(changedRevision, { graphId: 'digest-graph', revision: '1' })
  assert.notEqual(revised.graph.sourceDigest, base.graph.sourceDigest)

  // Runtime identity/retry/waiting fields are part of the content digest too.
  const identityFieldPatches: Array<Partial<TaskSnapshot>> = [
    { attempts: 2 },
    { attempt: 2 },
    { retryCount: 1 },
    { runRef: 'run-digest-1' },
    { lastRunRef: 'run-digest-0' },
    { deadlineAt: T0 + 5000 },
    { waitingUntil: T0 + 6000 },
    { waitingSince: T0 - 1000 },
  ]
  for (const patch of identityFieldPatches) {
    const variantScope = umbrellaScope(
      ALL_TASKS.map((task) =>
        task.taskId === 'task-ad-plan-1' ? { ...task, ...patch } : task,
      ),
    )
    const variant = createTaskGraph(variantScope, { graphId: 'digest-graph', revision: '1' })
    assert.notEqual(
      variant.graph.sourceDigest,
      base.graph.sourceDigest,
      JSON.stringify(patch),
    )
  }

  // nodeId is a DAG position, never an accepted dependsOn reference.
  const nodeIdDependency = createTaskScope({
    projectId: 'proj-umbrella',
    tasks: [UM_ACTIVE_PLAN, { ...UM_ACTIVE_SHOT, dependsOn: ['node-plan'] }],
    definitions: DEFINITIONS,
  })
  expectCode(() => createTaskGraph(nodeIdDependency), 'NOT_FOUND')

  const selfNodeDependency = createTaskScope({
    projectId: 'proj-umbrella',
    tasks: [UM_ACTIVE_PLAN, { ...UM_ACTIVE_SHOT, dependsOn: ['node-shot-3'] }],
    definitions: DEFINITIONS,
  })
  expectCode(() => createTaskGraph(selfNodeDependency), 'NOT_FOUND')

  // Cross-project task IDs fail closed and never create a silent edge.
  const crossProject = createTaskScope({
    projectId: 'proj-umbrella',
    tasks: [
      UM_ACTIVE_PLAN,
      { ...UM_ACTIVE_SHOT, dependsOn: ['task-audio-plan-1'] },
      AUDIO_ONLY_PLAN,
    ],
    definitions: DEFINITIONS,
  })
  expectCode(() => createTaskGraph(crossProject), 'DENIED')
  assert.equal(crossProject.listTasks().length, 2)
})

test('mountTaskBoard mounts mountTaskDag, returns selections for real task IDs and creates no task', async () => {
  const { host, cleanup } = installDom()
  try {
    const scope = umbrellaScope()
    const before = scope.listTasks().map((task) => task.taskId)
    const selections: Array<{ selection: SelectionShape; context: ContextShape }> = []
    const deselections: ContextShape[] = []
    const intents: Array<{ intent: unknown; context: { projectId: string } }> = []
    const board = mountTaskBoard(host, {
      scope,
      graphId: 'ad-umbrella-dag',
      revision: '7',
      title: '雨伞广告任务图',
      chat: true,
      onSelect: (selection, context) => {
        selections.push({ selection, context })
      },
      onIntent: (intent, context) => {
        intents.push({ intent, context })
      },
      onDeselect: (context) => {
        deselections.push(context)
      },
    })
    const shadow = must(host.shadowRoot, 'shadow root')
    assert.equal(graphRoot(host).querySelectorAll('button.item').length, 4)
    assert.match(graphRoot(host).textContent ?? '', /雨伞广告任务图/)

    nodeButton(graphRoot(host), 'node-plan').click()
    await tick()
    assert.equal(selections.length, 1)
    const first = must(selections[0], 'first selection')
    assert.equal(first.selection.nodeId, 'node-plan')
    assert.equal(first.selection.projection, 'source')
    assert.deepEqual(first.selection.ref, board.built.graph.ref)
    assert.deepEqual(first.context, {
      projectId: 'proj-umbrella',
      taskId: 'task-ad-plan-1',
    })

    // Selection is navigation only: no task was created or mutated and no message was sent.
    assert.deepEqual(
      scope.listTasks().map((task) => task.taskId),
      before,
    )
    assert.equal(intents.length, 0)

    // A selected node exposes the chat jump intent carrying the real task ID.
    const inspector = must(shadow.querySelector('aside') as HTMLElement | null, 'inspector')
    assert.match(inspector.textContent ?? '', /雨伞广告计划/)
    buttonByText(inspector, '打开对话').click()
    await tick()
    assert.equal(intents.length, 1)
    const opened = intents[0]
    assert.ok(opened)
    const intent = opened.intent as {
      kind: string
      taskId: string
      selection: SelectionShape
    }
    assert.equal(intent.kind, 'openChat')
    assert.equal(intent.taskId, 'task-ad-plan-1')
    assert.equal(intent.selection.nodeId, 'node-plan')
    assert.deepEqual(opened.context, { projectId: 'proj-umbrella' })
    assert.deepEqual(
      scope.listTasks().map((task) => task.taskId),
      before,
    )

    nodeButton(graphRoot(host), 'node-audio-mix').click()
    await tick()
    assert.equal(selections.length, 2)
    assert.equal(must(selections[1], 'second selection').context.taskId, 'task-ad-audio-mix')
    assert.deepEqual(
      scope.listTasks().map((task) => task.taskId),
      before,
    )

    // Programmatic updateSelection(null) behaves exactly like UI deselect.
    board.updateSelection(null)
    await tick()
    assert.equal(board.built.selection, null)
    assert.equal(board.model.selection, null)
    assert.deepEqual(deselections, [{ projectId: 'proj-umbrella', taskId: 'task-ad-audio-mix' }])
    assert.match(inspector.textContent ?? '', /请选择节点/)
    assert.equal(
      Array.from(graphRoot(host).querySelectorAll('button.item')).some(
        (button) => button.getAttribute('aria-pressed') === 'true',
      ),
      false,
    )
    assert.equal(selections.length, 2)

    // UI deselect via the inspector back button reports the previous task as well.
    nodeButton(graphRoot(host), 'node-audio-mix').click()
    await tick()
    assert.equal(selections.length, 3)
    buttonByText(inspector, '返回').click()
    await tick()
    assert.deepEqual(deselections, [
      { projectId: 'proj-umbrella', taskId: 'task-ad-audio-mix' },
      { projectId: 'proj-umbrella', taskId: 'task-ad-audio-mix' },
    ])
    assert.equal(board.built.selection, null)
    assert.equal(board.model.selection, null)
    assert.match(inspector.textContent ?? '', /请选择节点/)
    assert.equal(
      Array.from(graphRoot(host).querySelectorAll('button.item')).some(
        (button) => button.getAttribute('aria-pressed') === 'true',
      ),
      false,
    )
    assert.equal(selections.length, 3)
    assert.equal(intents.length, 1)
    assert.deepEqual(
      scope.listTasks().map((task) => task.taskId),
      before,
    )

    board.destroy()
    assert.equal(must(host.shadowRoot, 'shadow root').querySelector('div.canvas'), null)
  } finally {
    cleanup()
  }
})

test('mountTaskReview mounts mountReview and emits confirm/preview/reject only when authorized', () => {
  const { window, cleanup } = installDom()
  try {
    const scope = umbrellaScope()
    const diff = {
      changes: [
        {
          op: 'update',
          id: 'task-ad-shot-3',
          kind: 'fields',
          before: { shotId: 'shot-2' },
          after: { shotId: 'shot-3' },
        },
        {
          op: 'update',
          id: 'task-ad-audio-mix',
          kind: 'fields',
          before: { gainDb: -3 },
          after: { gainDb: -6 },
        },
      ],
      potential: ['task-ad-price-tag'],
      recheck: ['task-ad-plan-1'],
    }
    const review = {
      reviewId: 'review-ad-1',
      proposalId: 'proposal-price-1',
      candidateDigest: 'c'.repeat(64),
      impactDigest: 'i'.repeat(64),
      basisRef: 'basis-ad-1',
      expiresAt: Date.now() + 60_000,
    }
    const freshHost = (): HTMLElement => {
      const host = window.document.createElement('div')
      window.document.body.append(host)
      return host
    }
    const mount = (
      taskId: string,
      authorizeReview: (() => boolean) | undefined,
      reviewOverrides: Record<string, unknown> = {},
      canConfirm = true,
    ) => {
      const host = freshHost()
      const events: Array<{
        intent: { kind: string; reviewId: string; indices: number[] }
        context: ContextShape
      }> = []
      const mounted = mountTaskReview(host, {
        scope,
        taskId,
        graphId: 'ad-review',
        revision: '9',
        diff,
        review: { ...review, ...reviewOverrides },
        canConfirm,
        ...(authorizeReview ? { authorizeReview } : {}),
        onIntent: (intent, context) => {
          events.push({ intent, context })
        },
      })
      return { host, events, mounted }
    }

    // Confirm requires every change checked; partial selection can only request a new preview.
    const partial = mount('task-ad-plan-1', () => true)
    const pShadow = partial.host
    assert.match(pShadow.textContent ?? '', /变更审核 · 2/)
    assert.match(pShadow.textContent ?? '', /潜在影响 task-ad-price-tag/)
    assert.match(pShadow.textContent ?? '', /重查门禁 task-ad-plan-1/)
    const boxes = Array.from(
      pShadow.querySelectorAll('input[type="checkbox"]'),
    ) as HTMLInputElement[]
    assert.equal(boxes.length, 2)
    assert.equal(
      boxes.every((box) => box.checked),
      true,
    )
    const acceptButton = buttonByText(pShadow, '确认此版本')
    const adjustButton = buttonByText(pShadow, '重新预览')
    assert.equal(acceptButton.disabled, false)
    assert.equal(adjustButton.disabled, false)
    const firstBox = must(boxes[0], 'first checkbox')
    firstBox.checked = false
    firstBox.dispatchEvent(new window.Event('change', { bubbles: true }))
    assert.equal(acceptButton.disabled, true)
    assert.equal(adjustButton.disabled, false)
    adjustButton.click()
    assert.equal(partial.events.length, 1)
    const preview = must(partial.events[0], 'preview event')
    assert.deepEqual(preview.intent, {
      kind: 'preview',
      reviewId: 'review-ad-1',
      indices: [1],
    })
    assert.deepEqual(preview.context, {
      projectId: 'proj-umbrella',
      taskId: 'task-ad-plan-1',
    })
    assert.equal(acceptButton.disabled, true)
    acceptButton.click()
    assert.equal(partial.events.length, 1)

    // Full confirmation emits exactly one confirm intent.
    const confirmed = mount('task-ad-plan-1', () => true)
    const cShadow = confirmed.host
    const confirmButton = buttonByText(cShadow, '确认此版本')
    confirmButton.click()
    confirmButton.click()
    assert.equal(confirmed.events.length, 1)
    const confirm = must(confirmed.events[0], 'confirm event')
    assert.deepEqual(confirm.intent, {
      kind: 'confirm',
      reviewId: 'review-ad-1',
      indices: [0, 1],
    })
    assert.deepEqual(confirm.context, {
      projectId: 'proj-umbrella',
      taskId: 'task-ad-plan-1',
    })

    // Reject sends the reject intent for the displayed review.
    const rejected = mount('task-ad-plan-1', () => true)
    const rShadow = rejected.host
    buttonByText(rShadow, '拒绝').click()
    assert.equal(rejected.events.length, 1)
    assert.equal(must(rejected.events[0], 'reject event').intent.kind, 'reject')

    // Missing or false host authorization disables every action.
    for (const authorize of [undefined, () => false]) {
      const denied = mount('task-ad-plan-1', authorize)
      const dShadow = denied.host
      for (const label of ['确认此版本', '重新预览', '拒绝']) {
        const button = buttonByText(dShadow, label)
        assert.equal(button.disabled, true, label)
        button.click()
      }
      assert.equal(denied.events.length, 0)
    }

    // Expired reviews and canConfirm=false are read-only.
    const expired = mount('task-ad-plan-1', () => true, {
      expiresAt: Date.now() - 1000,
    })
    const eShadow = expired.host
    buttonByText(eShadow, '确认此版本').click()
    assert.equal(expired.events.length, 0)

    const notConfirmable = mount('task-ad-plan-1', () => true, {}, false)
    const nShadow = notConfirmable.host
    buttonByText(nShadow, '确认此版本').click()
    assert.equal(notConfirmable.events.length, 0)

    // A completed task can never confirm a review from history.
    const terminal = mount('task-ad-price-tag', () => true)
    const tShadow = terminal.host
    assert.equal(buttonByText(tShadow, '确认此版本').disabled, true)
    buttonByText(tShadow, '拒绝').click()
    assert.equal(terminal.events.length, 0)

    // Cross-project task review fails closed before mounting.
    const foreignHost = freshHost()
    expectCode(
      () =>
        mountTaskReview(foreignHost, {
          scope,
          taskId: 'task-audio-plan-1',
          graphId: 'ad-review',
          revision: '9',
          diff,
          review,
          canConfirm: true,
          authorizeReview: () => true,
        }),
      'DENIED',
    )
    assert.equal(foreignHost.shadowRoot, null)
  } finally {
    cleanup()
  }
})
