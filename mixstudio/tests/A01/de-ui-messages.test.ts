import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { dirname } from 'node:path'
import test from 'node:test'
import { fileURLToPath } from 'node:url'
import { JSDOM } from 'jsdom'
import { mountMessages, messageStore } from '@kaicreator/de-ui/messages'
import type { ChatMessage, OutgoingMessage } from '@kaicreator/de-ui/messages'

function installedPackageJson(specifier: string): { name: string; version: string } {
  const resolved = fileURLToPath(import.meta.resolve(specifier))
  let dir = dirname(resolved)
  while (true) {
    try {
      const pkg = JSON.parse(readFileSync(`${dir}/package.json`, 'utf8')) as {
        name?: string
        version?: string
      }
      if (pkg.name && pkg.version) return { name: pkg.name, version: pkg.version }
    } catch {
      // walk up until the package manifest is found
    }
    const parent = dirname(dir)
    if (parent === dir) throw new Error(`PACKAGE_JSON_NOT_FOUND:${specifier}`)
    dir = parent
  }
}

function installDom(): { host: HTMLElement; cleanup: () => void; window: Window & typeof globalThis } {
  const dom = new JSDOM('<!doctype html><html><body></body></html>')
  Object.defineProperty(globalThis, 'document', {
    value: dom.window.document,
    configurable: true,
    writable: true,
  })
  Object.defineProperty(globalThis, 'window', {
    value: dom.window,
    configurable: true,
    writable: true,
  })
  const host = dom.window.document.createElement('div')
  dom.window.document.body.append(host)
  return {
    host,
    window: dom.window as unknown as Window & typeof globalThis,
    cleanup: () => {
      dom.window.close()
    },
  }
}

const message = (id: string, sequence: number, senderId: string, text: string): ChatMessage => ({
  v: 1,
  conversationId: 'conv-a01',
  id,
  sequence,
  senderId,
  type: 'text',
  payload: { text },
})

test('real de-ui/messages mountMessages mounts and reacts to DOM events', async () => {
  const pkg = installedPackageJson('@kaicreator/de-ui/messages')
  assert.equal(pkg.name, '@kaicreator/de-ui')
  assert.equal(pkg.version, '0.1.0-alpha.12')

  const { host, window, cleanup } = installDom()
  try {
    const sent: OutgoingMessage[] = []
    let resolveSend: (() => void) | undefined
    const channel = {
      send: (payload: OutgoingMessage) => {
        sent.push(payload)
        return new Promise<void>((resolve) => {
          resolveSend = resolve
        })
      },
    }
    const history = [
      message('m1', 1, 'host', '雨伞广告 12 秒 25 fps'),
      message('m2', 2, 'me', '请先拆解镜头'),
    ]
    const view = mountMessages(host, {
      conversationId: 'conv-a01',
      selfId: 'me',
      title: '任务对话',
      messages: history,
      channel,
    })
    const shadow = host.shadowRoot
    assert.ok(shadow)
    const articles = () => Array.from(shadow.querySelectorAll('article'))
    assert.equal(articles().length, 2)
    assert.match(shadow.textContent ?? '', /雨伞广告 12 秒 25 fps/)

    // Real DOM input event on the search field filters rendered messages.
    const search = shadow.querySelector('header input') as HTMLInputElement
    assert.ok(search)
    search.value = '雨伞'
    search.dispatchEvent(new window.Event('input', { bubbles: true }))
    const hidden = articles().map((article) => (article as HTMLElement).hidden)
    assert.deepEqual(hidden, [false, true])

    // Real DOM input + submit events on the composer send through the channel.
    const textarea = shadow.querySelector('textarea') as HTMLTextAreaElement
    assert.ok(textarea)
    textarea.value = '把第三镜改为雨景'
    textarea.dispatchEvent(new window.Event('input', { bubbles: true }))
    assert.equal(view.isDirty(), true)
    const form = shadow.querySelector('form') as HTMLFormElement
    assert.ok(form)
    form.dispatchEvent(new window.Event('submit', { bubbles: true, cancelable: true }))
    await new Promise((resolve) => setTimeout(resolve, 0))
    assert.equal(sent.length, 1)
    const outgoing = sent[0]
    assert.ok(outgoing)
    assert.equal(outgoing.v, 1)
    assert.equal(outgoing.conversationId, 'conv-a01')
    assert.equal(outgoing.type, 'text')
    assert.equal(outgoing.payload.text, '把第三镜改为雨景')
    assert.equal(textarea.readOnly, true)
    assert.equal(view.isDirty(), true)

    // Resolve transport acknowledgement; the pending message stays until the host commit arrives.
    resolveSend?.()
    await new Promise((resolve) => setTimeout(resolve, 0))
    assert.equal(textarea.readOnly, false)
    assert.match(shadow.textContent ?? '', /已发送，等待回执/)

    // Host commits the message; mountMessages settles the pending input and advances the cursor.
    search.value = ''
    search.dispatchEvent(new window.Event('input', { bubbles: true }))
    view.update([
      message(outgoing.id, 3, 'me', '把第三镜改为雨景'),
      message('m4', 4, 'host', '已收到修订'),
    ])
    assert.equal(view.cursor(), 4)
    assert.equal(textarea.value, '')
    assert.equal(view.isDirty(), false)
    assert.equal(articles().length, 4)
    assert.match(shadow.textContent ?? '', /已收到修订/)

    view.destroy()
    assert.equal(shadow.querySelector('article'), null)
  } finally {
    cleanup()
  }
})

test('real de-ui/messages messageStore enforces sequence, duplicate and conflict semantics', () => {
  const store = messageStore('conv-a01')
  const first = message('s1', 1, 'host', 'hello')
  const second = message('s2', 2, 'host', 'world')
  assert.equal(store.merge([second]).length, 1)
  assert.equal(store.cursor(), 0)
  assert.throws(() => store.merge([first, { ...second, id: 'conflict' }]), /CONFLICT/)
  assert.equal(store.merge([first, second]).length, 1)
  assert.equal(store.cursor(), 2)
  assert.deepEqual(
    store.messages().map((item) => item.id),
    ['s1', 's2'],
  )
})
