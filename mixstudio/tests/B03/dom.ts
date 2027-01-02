import { JSDOM } from 'jsdom'

export interface DomFixture {
  host: HTMLElement
  window: Window & typeof globalThis
  cleanup: () => void
}

export function installDom(): DomFixture {
  const dom = new JSDOM('<!doctype html><html><body></body></html>')
  const window = dom.window as unknown as Window & typeof globalThis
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
  Object.defineProperty(globalThis, 'Option', {
    value: dom.window.Option,
    configurable: true,
    writable: true,
  })
  Object.defineProperty(globalThis, 'matchMedia', {
    value: dom.window.matchMedia.bind(dom.window),
    configurable: true,
    writable: true,
  })
  if (typeof dom.window.Element.prototype.scrollTo !== 'function') {
    dom.window.Element.prototype.scrollTo = () => {}
  }
  if (typeof dom.window.HTMLElement.prototype.scrollIntoView !== 'function') {
    dom.window.HTMLElement.prototype.scrollIntoView = () => {}
  }
  const host = dom.window.document.createElement('div')
  dom.window.document.body.append(host)
  return {
    host,
    window,
    cleanup: () => {
      dom.window.close()
    },
  }
}

export function tick(): Promise<void> {
  return new Promise((resolve) => setTimeout(resolve, 0))
}

export function must<T>(value: T | undefined | null, label: string): T {
  if (value === undefined || value === null) {
    throw new Error(`expected ${label}`)
  }
  return value
}
