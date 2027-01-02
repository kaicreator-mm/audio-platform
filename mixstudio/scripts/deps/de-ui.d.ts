/** Minimum ambient declarations for the pinned @kaicreator/de-ui/messages public subpath consumed by A01. */
declare module '@kaicreator/de-ui/messages' {
  export interface ChatMessage {
    v: 1
    conversationId: string
    id: string
    sequence: number
    senderId: string
    type: 'text' | 'element' | 'receipt'
    payload: Record<string, unknown>
        [key: string]: unknown
  }

  export interface OutgoingMessage {
    v: 1
    conversationId: string
    id: string
    type: string
    payload: Record<string, unknown>
        [key: string]: unknown
  }

  export interface MessagesChannel {
    send(message: OutgoingMessage, options?: { signal?: AbortSignal }): Promise<void>
    subscribe?(listener: (batch: ChatMessage[]) => unknown): () => void
  }

  export interface MessagesOptions {
    conversationId: string
    selfId: string
    title?: string
    messages?: ChatMessage[]
    channel?: MessagesChannel
    after?: number
    canInteract?: (message: ChatMessage) => boolean
  }

  export interface MessagesView {
    update(batch: ChatMessage[]): boolean
    isDirty(): boolean
    hasText(): boolean
    cursor(): number
    destroy(): void
  }

  export interface MessageStore {
    merge(batch: ChatMessage[]): ChatMessage[]
    cursor(): number
    messages(): ChatMessage[]
  }

  export function mountMessages(host: HTMLElement, options: MessagesOptions): MessagesView
  export function messageStore(conversationId: string, options?: { after?: number }): MessageStore
}
