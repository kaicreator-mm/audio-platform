import { ERROR_STATUS } from '../../../packages/ports/src/index.ts'

export type HostDbErrorCode =
  | 'BAD_REQUEST'
  | 'DENIED'
  | 'NOT_FOUND'
  | 'IDEMPOTENCY_CONFLICT'
  | 'STALE_REV'
  | 'LOCKED'
  | 'INVALID_SCHEMA'
  | 'INVALID_PLAN'
  | 'EVENT_CONTRACT_MISMATCH'
  | 'UNKNOWN_CAPABILITY'
  | 'PROVIDER_UNAVAILABLE'
  | 'STORAGE_FULL'
  | 'LEASE_LOST'
  | 'TASK_CANCELLED'
  | 'UNCERTAIN'
  | 'MEDIA_NOT_FOUND'
  | 'MEDIA_CORRUPT'
  | 'INVALID_STATE'

const CUSTOM_STATUS: Record<string, number> = {
  STORAGE_FULL: 503,
  LEASE_LOST: 409,
  TASK_CANCELLED: 409,
  UNCERTAIN: 409,
  MEDIA_NOT_FOUND: 404,
  MEDIA_CORRUPT: 422,
  INVALID_STATE: 409,
}

const DEFAULT_RECOVERY: Record<string, string> = {
  BAD_REQUEST: 'fix-request',
  DENIED: 'request-scope-grant',
  NOT_FOUND: 'refresh-projection',
  IDEMPOTENCY_CONFLICT: 'use-new-command-id',
  STALE_REV: 'refresh-project-and-retry',
  LOCKED: 'unlock-or-choose-other-target',
  INVALID_SCHEMA: 'fix-payload-against-contract',
  INVALID_PLAN: 'revise-plan',
  EVENT_CONTRACT_MISMATCH: 'rebuild-event-from-command',
  UNKNOWN_CAPABILITY: 'register-capability',
  PROVIDER_UNAVAILABLE: 'retry-later',
  STORAGE_FULL: 'free-space-and-retry',
  LEASE_LOST: 'reconcile-before-reclaim',
  TASK_CANCELLED: 'stop-work',
  UNCERTAIN: 'query-provider-or-resolve-manually',
  MEDIA_NOT_FOUND: 'import-media',
  MEDIA_CORRUPT: 'reimport-media',
  INVALID_STATE: 'refresh-projection',
}

export function statusForCode(code: HostDbErrorCode): number {
  const known = ERROR_STATUS[code]
  if (typeof known === 'number') return known
  return CUSTOM_STATUS[code] ?? 500
}

export interface HostDbErrorOptions {
  object?: string
  recovery?: string
  status?: number
}

export class HostDbError extends Error {
  readonly code: HostDbErrorCode
  readonly status: number
  readonly object: string
  readonly recovery: string

  constructor(code: HostDbErrorCode, message: string, options: HostDbErrorOptions = {}) {
    super(message)
    this.name = 'HostDbError'
    this.code = code
    this.status = options.status ?? statusForCode(code)
    this.object = options.object ?? '$'
    this.recovery = options.recovery ?? DEFAULT_RECOVERY[code] ?? 'retry'
  }

  toIpcError(): {
    code: HostDbErrorCode
    status: number
    message: string
    object: string
    recovery: string
  } {
    return {
      code: this.code,
      status: this.status,
      message: this.message,
      object: this.object,
      recovery: this.recovery,
    }
  }
}

export function storageFull(object: string, message = 'disk or database storage is full'): HostDbError {
  return new HostDbError('STORAGE_FULL', message, { object })
}
