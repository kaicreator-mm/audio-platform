import assert from 'node:assert/strict'
import test from 'node:test'
import {
  createTaskHistory,
  mountTaskChat,
} from '../../packages/elements/src/index.ts'
import type { ChatMessage, OutgoingMessage, TaskSendContext } from '../../packages/elements/src/index.ts'
import { installDom, must, tick } from './dom.ts'
import { formCardMessage, textMessage, umbrellaScope } from './fixtures.ts'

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

test('mountTaskChat mounts de-ui/messages for a real task ID and returns DOM send events', async () => {
  const { host, window, cleanup } = installDom()
  try {
    const scope = umbrellaScope()
    const outgoing: Array<{ message: OutgoingMessage; context: TaskSendContext }> = []
    const chat = mountTaskChat(host, {
      scope,
      taskId: 'task-ad-shot-3',
      selfId: 'creator-1',
      title: '第三镜对话',
      messages: [textMessage('task-ad-shot-3', 'm1', 1, 'host', '把第三镜改为雨景')],
      send: (message, context) => {
        outgoing.push({ message, context })
      },
    })
    assert.equal(chat.taskId, 'task-ad-shot-3')
    assert.equal(chat.projectId, 'proj-umbrella')
    assert.equal(chat.readOnly, false)

    const shadow = must(host.shadowRoot, 'shadow root')
    assert.equal(shadow.querySelectorAll('article').length, 1)
    assert.match(shadow.textContent ?? '', /把第三镜改为雨景/)

    // Real DOM filtering input event.
    const search = must(shadow.querySelector('header input') as HTMLInputElement | null, 'search')
    search.value = '不存在'
    search.dispatchEvent(new window.Event('input', { bubbles: true }))
    const article = must(shadow.querySelector('article') as HTMLElement | null, 'article')
    assert.equal(article.hidden, true)
    search.value = ''
    search.dispatchEvent(new window.Event('input', { bubbles: true }))
    assert.equal(article.hidden, false)

    // Real DOM input + submit events deliver the outgoing message for this task ID.
    const textarea = must(shadow.querySelector('textarea') as HTMLTextAreaElement | null, 'textarea')
    textarea.value = '把价格改为99元'
    textarea.dispatchEvent(new window.Event('input', { bubbles: true }))
    assert.equal(chat.isDirty(), true)
    const composer = must(shadow.querySelector('form') as HTMLFormElement | null, 'composer')
    composer.dispatchEvent(new window.Event('submit', { bubbles: true, cancelable: true }))
    await tick()

    assert.equal(outgoing.length, 1)
    const sent = must(outgoing[0], 'outgoing')
    assert.equal(sent.message.v, 1)
    assert.equal(sent.message.conversationId, 'task-ad-shot-3')
    assert.equal(sent.message.type, 'text')
    assert.deepEqual(sent.message.payload, { text: '把价格改为99元' })
    assert.ok(typeof sent.message.id === 'string' && sent.message.id.length > 0)
    assert.deepEqual(sent.context, {
      projectId: 'proj-umbrella',
      taskId: 'task-ad-shot-3',
      taskRevision: 2,
    })
    assert.match(shadow.textContent ?? '', /已发送，等待回执/)

    // The host commits the message and a receipt; the mounted view settles its pending input.
    chat.update([
      textMessage('task-ad-shot-3', sent.message.id, 2, 'creator-1', '把价格改为99元'),
      textMessage('task-ad-shot-3', 'm3', 3, 'host', '已收到修订'),
    ])
    assert.equal(chat.cursor(), 3)
    assert.equal(textarea.value, '')
    assert.equal(shadow.querySelectorAll('article').length, 3)
    assert.match(shadow.textContent ?? '', /已收到修订/)
    assert.equal(chat.isDirty(), false)

    chat.destroy()
    assert.equal(shadow.querySelector('article'), null)
  } finally {
    cleanup()
  }
})

test('mountTaskChat renders a real ui.form card and returns element.submit events', async () => {
  const { host, window, cleanup } = installDom()
  try {
    const scope = umbrellaScope()
    const outgoing: Array<{ message: OutgoingMessage; context: TaskSendContext }> = []
    const card = formCardMessage('task-ad-shot-3', 'card-1', 1, {
      props: {
        title: '修改价签字段',
        fields: [
          {
            name: 'priceMinor',
            type: 'integer',
            label: '价格（分）',
            required: true,
            value: 12900,
          },
        ],
      },
    })
    const chat = mountTaskChat(host, {
      scope,
      taskId: 'task-ad-shot-3',
      selfId: 'creator-1',
      messages: [card],
      send: (message, context) => {
        outgoing.push({ message, context })
      },
    })
    const shadow = must(host.shadowRoot, 'shadow root')
    const cardArticle = must(
      shadow.querySelector('article[data-card="true"]') as HTMLElement | null,
      'card article',
    )
    const cardRoot = must(
      cardArticle.querySelector('div')?.shadowRoot ?? null,
      'card shadow root',
    )
    const input = must(
      cardRoot.querySelector('input[name="priceMinor"]') as HTMLInputElement | null,
      'price input',
    )
    assert.equal(input.value, '12900')
    input.value = '9900'
    input.dispatchEvent(new window.Event('input', { bubbles: true }))

    const form = must(cardRoot.querySelector('form') as HTMLFormElement | null, 'card form')
    form.dispatchEvent(new window.Event('submit', { bubbles: true, cancelable: true }))
    await tick()

    assert.equal(outgoing.length, 1)
    const sent = must(outgoing[0], 'outgoing element submit')
    assert.equal(sent.message.v, 1)
    assert.equal(sent.message.conversationId, 'task-ad-shot-3')
    assert.equal(sent.message.type, 'element.submit')
    assert.equal(sent.message.replyTo, 'card-1')
    assert.deepEqual(sent.message.payload, {
      interactionId: 'ix-price-1',
      token: 'tok-price-1',
      action: 'submit_fields',
      values: { priceMinor: 9900 },
    })
    assert.deepEqual(sent.context, {
      projectId: 'proj-umbrella',
      taskId: 'task-ad-shot-3',
      taskRevision: 2,
    })
    assert.equal(input.disabled, true)
    assert.match(cardArticle.textContent ?? '', /已发送，等待回执/)

    const receipt: ChatMessage = {
      v: 1,
      conversationId: 'task-ad-shot-3',
      id: 'receipt-1',
      sequence: 2,
      senderId: 'host',
      type: 'receipt',
      replyTo: 'card-1',
      payload: { status: 'accepted', requestId: sent.message.id },
    }
    chat.update([receipt])
    assert.match(cardArticle.textContent ?? '', /已受理/)
    const cardDiv = must(cardArticle.querySelector('div') as HTMLElement | null, 'card div')
    assert.equal(cardDiv.inert, true)
    assert.equal(input.disabled, true)
    chat.destroy()
  } finally {
    cleanup()
  }
})

test('completed task chat is read-only: history visible, no composer, cards locked, send rejected', async () => {
  const { host, window, cleanup } = installDom()
  try {
    const scope = umbrellaScope()
    let sends = 0
    const card = formCardMessage('task-ad-price-tag', 'card-done', 2, {
      props: {
        title: '已提交价签',
        fields: [{ name: 'priceMinor', type: 'integer', label: '价格（分）', value: 12900 }],
      },
    })
    const chat = mountTaskChat(host, {
      scope,
      taskId: 'task-ad-price-tag',
      selfId: 'creator-1',
      messages: [textMessage('task-ad-price-tag', 'm-done', 1, 'host', '价签已完成'), card],
      send: () => {
        sends += 1
      },
    })
    assert.equal(chat.readOnly, true)
    const shadow = must(host.shadowRoot, 'shadow root')
    assert.match(shadow.textContent ?? '', /价签已完成/)
    assert.equal(shadow.querySelector('textarea'), null)
    assert.equal(shadow.querySelectorAll('form').length, 0)
    const cardDiv = must(
      shadow.querySelector('article[data-card="true"] div') as HTMLElement | null,
      'card div',
    )
    const cardRoot = must(cardDiv.shadowRoot, 'completed card shadow')
    const controls = Array.from(
      cardRoot.querySelectorAll('input,select,button,textarea'),
    ) as Array<HTMLInputElement | HTMLSelectElement | HTMLButtonElement | HTMLTextAreaElement>
    assert.ok(controls.length > 0)
    assert.equal(
      controls.every((control) => control.disabled),
      true,
    )

    const cardForm = must(cardRoot.querySelector('form') as HTMLFormElement | null, 'card form')
    cardForm.dispatchEvent(new window.Event('submit', { bubbles: true, cancelable: true }))
    await tick()
    assert.equal(sends, 0)

    await assert.rejects(
      async () =>
        chat.send({
          v: 1,
          conversationId: 'task-ad-price-tag',
          id: 'blocked-send',
          type: 'text',
          payload: { text: '不应发送' },
        }),
      (error: unknown) => (error as { code?: string }).code === 'READ_ONLY',
    )
    assert.equal(sends, 0)
    chat.destroy()
  } finally {
    cleanup()
  }
})

test('subscribe-only mountTaskChat exposes no send transport, composer or editable cards', async () => {
  const { host, cleanup } = installDom()
  try {
    const scope = umbrellaScope()
    let listener: ((batch: ChatMessage[]) => unknown) | undefined
    let unsubscribed = false
    const chat = mountTaskChat(host, {
      scope,
      taskId: 'task-ad-shot-3',
      selfId: 'creator-1',
      messages: [
        formCardMessage('task-ad-shot-3', 'card-sub', 1, {
          props: {
            title: '只读表单',
            fields: [{ name: 'priceMinor', type: 'integer', label: '价格（分）', value: 12900 }],
          },
        }),
      ],
      subscribe: (push) => {
        listener = push
        return () => {
          unsubscribed = true
        }
      },
    })
    assert.equal(chat.readOnly, false)
    const shadow = must(host.shadowRoot, 'shadow root')
    assert.equal(shadow.querySelector('textarea'), null)
    assert.equal(shadow.querySelectorAll('form').length, 0)
    const cardDiv = must(
      shadow.querySelector('article[data-card="true"] div') as HTMLElement | null,
      'card div',
    )
    const cardRoot = must(cardDiv.shadowRoot, 'card shadow')
    const controls = Array.from(
      cardRoot.querySelectorAll('input,select,button,textarea'),
    ) as Array<HTMLInputElement | HTMLSelectElement | HTMLButtonElement | HTMLTextAreaElement>
    assert.ok(controls.length > 0)
    assert.equal(
      controls.every((control) => control.disabled),
      true,
    )

    const push = must(listener, 'subscribe listener')
    push([textMessage('task-ad-shot-3', 'm-sub', 2, 'host', '订阅推送消息')])
    assert.equal(shadow.querySelectorAll('article').length, 2)
    assert.match(shadow.textContent ?? '', /订阅推送消息/)

    await assert.rejects(
      async () =>
        chat.send({
          v: 1,
          conversationId: 'task-ad-shot-3',
          id: 'no-transport',
          type: 'text',
          payload: { text: '无法发送' },
        }),
      (error: unknown) => (error as { code?: string }).code === 'NO_TRANSPORT',
    )
    chat.destroy()
    assert.equal(unsubscribed, true)
  } finally {
    cleanup()
  }
})

test('cross-project task chat is denied and history cannot mix conversations', () => {
  const { host, cleanup } = installDom()
  try {
    const scope = umbrellaScope()
    expectCode(
      () =>
        mountTaskChat(host, {
          scope,
          taskId: 'task-audio-plan-1',
          selfId: 'creator-1',
          messages: [],
        }),
      'DENIED',
    )
    assert.equal(host.shadowRoot, null)

    const history = createTaskHistory(scope, 'task-ad-shot-3', { after: 0 })
    assert.equal(history.readOnly, false)
    const first = history.merge([
      textMessage('task-ad-shot-3', 'h1', 1, 'host', '消息一'),
    ])
    assert.equal(first.length, 1)
    assert.equal(history.cursor(), 1)
    assert.equal(history.messages().length, 1)

    // Duplicate ID with identical canonical content is idempotent.
    assert.deepEqual(
      history.merge([textMessage('task-ad-shot-3', 'h1', 1, 'host', '消息一')]),
      [],
    )
    assert.equal(history.cursor(), 1)

    // Conflicting ID, sequence collision and foreign conversations fail closed.
    expectCode(
      () => history.merge([textMessage('task-ad-shot-3', 'h1', 1, 'host', '内容不同')]),
      'CONFLICT',
    )
    expectCode(
      () => history.merge([textMessage('task-ad-shot-3', 'h2', 1, 'host', '序号冲突')]),
      'CONFLICT',
    )
    expectCode(
      () => history.merge([textMessage('task-ad-plan-1', 'h3', 2, 'host', '别的任务')]),
      'MESSAGE',
    )

    // Terminal task history remains displayable in read-only mode.
    const completed = createTaskHistory(scope, 'task-ad-price-tag')
    assert.equal(completed.readOnly, true)
    completed.merge([textMessage('task-ad-price-tag', 'done-1', 1, 'host', '历史消息')])
    assert.equal(completed.messages().length, 1)

    // A foreign task history is unreadable.
    expectCode(() => createTaskHistory(scope, 'task-audio-plan-1'), 'DENIED')
  } finally {
    cleanup()
  }
})
