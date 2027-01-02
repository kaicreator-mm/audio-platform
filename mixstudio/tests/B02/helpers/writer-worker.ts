import { parentPort, workerData } from 'node:worker_threads'
import { openHostDb } from '../../../apps/host/db/index.ts'
import type { Command } from '../../../packages/ports/src/index.ts'

interface WriterData {
  dbPath: string
  mediaRoot: string
  projectId: string
  command: Command
  startAt?: number
}

interface WriterReply {
  ok: boolean
  result?: unknown
  code?: string
  message?: string
}

const data = workerData as WriterData
const store = openHostDb({ dbPath: data.dbPath, mediaRoot: data.mediaRoot })

let reply: WriterReply
try {
  if (typeof data.startAt === 'number') {
    while (Date.now() < data.startAt) {
      // spin briefly so all writers reach the submit call at the same wall-clock instant
    }
  }
  const result = store.submitCommand(data.projectId, data.command)
  reply = { ok: true, result }
} catch (error) {
  const code =
    error && typeof error === 'object' && 'code' in error
      ? String((error as { code: unknown }).code)
      : 'UNKNOWN'
  reply = {
    ok: false,
    code,
    message: error instanceof Error ? error.message : String(error),
  }
} finally {
  store.close()
}

parentPort?.postMessage(reply)
