/**
 * @mixstudio/providers — MSR3-B07 provider ports.
 *
 * Structured LLM plan proposals, shot image generation and TTS through the
 * audio-kernel contract, with strict plan validation, bound capabilities,
 * timeout/AbortSignal handling, receipts, usage and explicit unknown cost,
 * stale output archiving, no blind resend of uncertain requests, media decode
 * validation, Host-only provider configuration and fixture isolation.
 */
import { createHash, randomUUID } from 'node:crypto'
import { crc32, inflateSync } from 'node:zlib'
import {
  MAX_SAFE_INTEGER,
  ParsedJsonFloat,
  canonicalJson,
  computePlanDigest,
  computeTimebase,
  parseContractJson,
  validatePlan,
  validateProjectSpec,
  validateRef,
} from '@mixstudio/ports'
import type {
  Clip,
  ClipRole,
  JsonObject,
  Link,
  Plan,
  ProjectSpec,
  Ref,
  Span,
  Task,
  TaskEffect,
} from '@mixstudio/ports'

export type { Clip, ClipRole, JsonObject, Link, Plan, ProjectSpec, Ref, Span, Task, TaskEffect }

export const PROVIDER_TOOL_VERSION = '1.0.0'
export const AUDIO_KERNEL_SAMPLE_RATE = 48000
export const AUDIO_KERNEL_PREPROCESSING_VERSION = 'canonical_v1' as const
export const AUDIO_KERNEL_CANONICAL_SAMPLE_FORMAT = 'pcm_s24le' as const
export const AUDIO_KERNEL_DECODER = 'ffmpeg' as const
export const MAX_MEDIA_BYTES = 32 * 1024 * 1024
export const MAX_LLM_RESPONSE_BYTES = 4 * 1024 * 1024
export const MAX_PNG_DIMENSION = 4096
export const MAX_PNG_RAW_BYTES = 22 * 1024 * 1024
export const MAX_PLAN_REQUIREMENT_LENGTH = 4000
export const MAX_PLAN_BRIEF_LENGTH = 2000
export const LEDGER_SNAPSHOT_SCHEMA = 'mixstudio-r3/provider-ledger/v1'
const ID_PATTERN = /^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$/u
const SHA256_PATTERN = /^[a-f0-9]{64}$/u
const CURRENCY_PATTERN = /^[A-Z]{3}$/u
const BASE64_PATTERN = /^(?:[A-Za-z0-9+/]{4})*(?:[A-Za-z0-9+/]{2}==|[A-Za-z0-9+/]{3}=)?$/u

// ---------------------------------------------------------------------------
// Errors and small helpers
// ---------------------------------------------------------------------------

export class ProviderError extends Error {
  readonly code: string
  readonly path: string | null
  readonly details: unknown

  constructor(code: string, message: string, options: { path?: string; details?: unknown } = {}) {
    super(`${code}: ${message}`)
    this.name = 'ProviderError'
    this.code = code
    this.path = options.path ?? null
    this.details = options.details ?? null
  }
}

function isProviderError(error: unknown): error is ProviderError {
  return error instanceof ProviderError
}

function toProviderError(error: unknown): ProviderError {
  if (isProviderError(error)) return error
  const name = error instanceof Error ? error.name : 'unknown-error'
  return new ProviderError('INTERNAL_ERROR', name)
}

function sha256Hex(value: string | Uint8Array): string {
  return createHash('sha256').update(value).digest('hex')
}

function isSignalAborted(signal: AbortSignal | undefined): boolean {
  return signal !== undefined && signal.aborted
}

function isPlainRecord(value: unknown): value is Record<string, unknown> {
  if (typeof value !== 'object' || value === null || Array.isArray(value)) return false
  const proto = Object.getPrototypeOf(value) as unknown
  return proto === Object.prototype || proto === null
}

function hasOwn(value: Record<string, unknown>, key: string): boolean {
  return Object.prototype.hasOwnProperty.call(value, key)
}

function isId(value: unknown): value is string {
  return typeof value === 'string' && ID_PATTERN.test(value)
}

function isSha256(value: unknown): value is string {
  return typeof value === 'string' && SHA256_PATTERN.test(value)
}

function isSafeInt(value: unknown, min: number, max: number): value is number {
  return typeof value === 'number' && Number.isSafeInteger(value) && value >= min && value <= max
}

function isStringArray(value: unknown): value is string[] {
  return Array.isArray(value) && value.every((item) => typeof item === 'string')
}

function isUniqueIdArray(value: unknown): value is string[] {
  if (!Array.isArray(value)) return false
  const seen = new Set<string>()
  for (const item of value) {
    if (!isId(item) || seen.has(item)) return false
    seen.add(item)
  }
  return true
}

function clampString(value: string, max: number): string {
  return value.length <= max ? value : value.slice(0, max)
}

function childPath(path: string, key: string): string {
  return /^[A-Za-z_][A-Za-z0-9_]*$/u.test(key) ? `${path}.${key}` : `${path}[${JSON.stringify(key)}]`
}

function refKey(ref: Ref): string {
  return `${ref.resourceId}\u0000${ref.versionId}\u0000${ref.digest}`
}

function headerValue(headers: Record<string, string>, name: string): string | null {
  const direct = headers[name.toLowerCase()]
  if (typeof direct === 'string' && direct.length > 0) return direct
  const target = name.toLowerCase()
  for (const [key, value] of Object.entries(headers)) {
    if (key.toLowerCase() === target && value.length > 0) return value
  }
  return null
}

function utf8Bytes(text: string): Uint8Array {
  return new TextEncoder().encode(text)
}

function decodeUtf8Strict(bytes: Uint8Array): string {
  try {
    return new TextDecoder('utf-8', { fatal: true }).decode(bytes)
  } catch {
    throw new ProviderError('INVALID_RESPONSE', 'invalid-utf8')
  }
}

function mustValue<T>(value: T | null | undefined, label: string): T {
  if (value === null || value === undefined) throw new ProviderError('INTERNAL_ERROR', label)
  return value
}

// ---------------------------------------------------------------------------
// Cost, usage and receipts
// ---------------------------------------------------------------------------

export type CostRecord =
  | { kind: 'known'; currency: string; minorUnits: number; basis: string }
  | { kind: 'unknown'; reason: string }

export interface TokenUsage {
  inputTokens: number
  outputTokens: number
  totalTokens: number
}

export interface AudioUsage {
  frames: number
  sampleRate: number
  channels: 1 | 2
  seconds: number
}

export interface UsageRecord {
  tokens?: TokenUsage
  images?: number
  audio?: AudioUsage
  cost: CostRecord
}

export interface ProviderReceipt {
  requestId: string
  providerRequestId: string | null
  capabilityId: string
  httpStatus: number | null
  model: string | null
  sentAt: number | null
  receivedAt: number | null
  latencyMs: number | null
}

export interface Provenance {
  kind: 'live' | 'fixture'
  fixture: boolean
  realEvidence: boolean
  toolId: string
  toolVersion: string
  capabilityId: string
}

export type ProviderFailureCode =
  | 'PROVIDER_NOT_CONFIGURED'
  | 'PROVIDER_NOT_AUTHORIZED'
  | 'LIVE_NOT_AUTHORIZED'
  | 'CONFIG_INVALID'
  | 'BROWSER_SECRET_FORBIDDEN'
  | 'UNKNOWN_CAPABILITY'
  | 'UNBOUND_CAPABILITY'
  | 'CAPABILITY_MISMATCH'
  | 'FIXTURE_FORBIDDEN'
  | 'INVALID_REQUEST'
  | 'UNCERTAIN_NO_BLIND_RESEND'
  | 'EFFECT_ALREADY_SUCCEEDED'
  | 'DUPLICATE_REQUEST_ID'
  | 'HTTP_ERROR'
  | 'INVALID_RESPONSE'
  | 'INVALID_PROPOSAL'
  | 'INVALID_MEDIA'
  | 'TIMEOUT'
  | 'CANCELLED'
  | 'UNCERTAIN'
  | 'STALE'
  | 'NOT_LIVE_EVIDENCE'
  | 'INTERNAL_ERROR'

export type ProviderStatus =
  | 'SUCCEEDED'
  | 'FAILED'
  | 'CANCELLED'
  | 'TIMED_OUT'
  | 'UNCERTAIN'
  | 'STALE'

export type FailureStatus = Exclude<ProviderStatus, 'SUCCEEDED'>

export interface ProviderOutcomeBase {
  requestId: string | null
  existingRequestId: string | null
  capabilityId: string
  status: ProviderStatus
  code: ProviderFailureCode | null
  message: string | null
  receipt: ProviderReceipt | null
  receipts: ProviderReceipt[]
  usage: UsageRecord
  provenance: Provenance | null
  fixture: boolean
  realEvidence: boolean
  uncertain: boolean
  stale: boolean
  blockedResend: boolean
  manualReviewRequired: boolean
  attempts: number
  issues: ValidationIssue[]
}

export type ProviderOutcome<T> =
  | (ProviderOutcomeBase & { status: 'SUCCEEDED'; value: T })
  | (ProviderOutcomeBase & { status: FailureStatus })

function unknownUsage(reason: string): UsageRecord {
  return { cost: { kind: 'unknown', reason } }
}

function newOutcomeBase(capabilityId: string, provenance: Provenance, fixture: boolean): ProviderOutcomeBase {
  return {
    requestId: null,
    existingRequestId: null,
    capabilityId,
    status: 'FAILED',
    code: null,
    message: null,
    receipt: null,
    receipts: [],
    usage: unknownUsage('request-not-completed'),
    provenance,
    fixture,
    realEvidence: false,
    uncertain: false,
    stale: false,
    blockedResend: false,
    manualReviewRequired: false,
    attempts: 0,
    issues: [],
  }
}

function finalizeSuccess<T>(base: ProviderOutcomeBase, value: T): ProviderOutcome<T> {
  const realEvidence =
    base.fixture === false && base.provenance !== null && base.provenance.kind === 'live'
  return {
    ...base,
    status: 'SUCCEEDED',
    code: null,
    message: null,
    realEvidence,
    value,
  }
}

function finalizeFailure(
  base: ProviderOutcomeBase,
  status: FailureStatus,
  code: ProviderFailureCode,
  message: string,
): ProviderOutcome<never> {
  return { ...base, status, code, message, realEvidence: false }
}

export function assertLiveEvidence(outcome: ProviderOutcome<unknown>): void {
  if (
    outcome.status !== 'SUCCEEDED' ||
    outcome.realEvidence !== true ||
    outcome.fixture !== false ||
    outcome.provenance === null ||
    outcome.provenance.kind !== 'live'
  ) {
    throw new ProviderError('NOT_LIVE_EVIDENCE', 'outcome is not successful live provider evidence')
  }
}

// ---------------------------------------------------------------------------
// Host configuration (Node Host only; never browser)
// ---------------------------------------------------------------------------

export interface LlmPricing {
  inputMinorUnitsPerMillionTokens: number
  outputMinorUnitsPerMillionTokens: number
  currency: string
}

export interface ImagePricing {
  perImageMinorUnits: number
  currency: string
}

export interface TtsPricing {
  per1000CharactersMinorUnits: number
  currency: string
}

export interface ProviderPricingSet {
  llm?: LlmPricing
  image?: ImagePricing
  tts?: TtsPricing
}

export interface BaseEndpointConfig {
  baseUrl: string
  apiKey: string
  model: string
  timeoutMs: number
  allowInsecureLoopback?: boolean
}

export interface LlmEndpointConfig extends BaseEndpointConfig {
  maxOutputTokens?: number
  pricing?: LlmPricing
}

export interface ImageEndpointConfig extends BaseEndpointConfig {
  pricing?: ImagePricing
}

export interface TtsEndpointConfig extends BaseEndpointConfig {
  voice: string
  pricing?: TtsPricing
}

export type EndpointConfig = BaseEndpointConfig

export interface LiveHostProviderConfig {
  mode: 'live'
  liveAuthorized: true
  llm?: LlmEndpointConfig
  image?: ImageEndpointConfig
  tts?: TtsEndpointConfig
  defaults: { timeoutMs: number }
}

export interface FixtureHostProviderConfig {
  mode: 'fixture'
  fixtureLabel: string
  defaults: { timeoutMs: number; pricing?: ProviderPricingSet }
}

export type HostProviderConfig = LiveHostProviderConfig | FixtureHostProviderConfig

export interface HostConfigReadOptions {
  runtime?: { isBrowser?: boolean }
}

function assertHostEnvironment(options?: HostConfigReadOptions): void {
  const globals = globalThis as { window?: unknown; document?: unknown }
  const isBrowser =
    options?.runtime?.isBrowser === true ||
    globals.window !== undefined ||
    globals.document !== undefined
  if (isBrowser) {
    throw new ProviderError(
      'BROWSER_SECRET_FORBIDDEN',
      'provider secrets and endpoints may only be configured in the Node Host environment',
    )
  }
}

function isLoopbackHostname(hostname: string): boolean {
  return (
    hostname === 'localhost' ||
    hostname === '127.0.0.1' ||
    hostname === '::1' ||
    hostname === '[::1]'
  )
}

function validateBaseUrl(baseUrl: string, allowInsecureLoopback: boolean | undefined): string {
  let url: URL
  try {
    url = new URL(baseUrl)
  } catch {
    throw new ProviderError('CONFIG_INVALID', 'endpoint base URL is not a valid URL')
  }
  if (url.username.length > 0 || url.password.length > 0) {
    throw new ProviderError('CONFIG_INVALID', 'endpoint base URL must not contain credentials')
  }
  if (url.search.length > 0 || url.hash.length > 0) {
    throw new ProviderError('CONFIG_INVALID', 'endpoint base URL must not contain a query string or fragment')
  }
  if (url.protocol === 'https:') return baseUrl.replace(/\/+$/u, '')
  if (url.protocol === 'http:' && allowInsecureLoopback === true && isLoopbackHostname(url.hostname)) {
    return baseUrl.replace(/\/+$/u, '')
  }
  throw new ProviderError('CONFIG_INVALID', 'endpoint base URL must use https (http only allowed for explicit loopback)')
}

function resolveEndpointUrl(
  endpoint: BaseEndpointConfig,
  suffix: string,
): string {
  const base = validateBaseUrl(endpoint.baseUrl, endpoint.allowInsecureLoopback)
  return `${base}/${suffix.replace(/^\/+/u, '')}`
}

function parseEnvInt(
  env: Record<string, string | undefined>,
  key: string,
  min: number,
  max: number,
): number | undefined {
  const raw = env[key]
  if (raw === undefined || raw.trim().length === 0) return undefined
  const value = Number(raw.trim())
  if (!Number.isSafeInteger(value) || value < min || value > max) {
    throw new ProviderError('CONFIG_INVALID', `${key} must be an integer between ${min} and ${max}`)
  }
  return value
}

function readCurrency(env: Record<string, string | undefined>, key: string): string {
  const raw = env[key]?.trim() ?? ''
  if (!CURRENCY_PATTERN.test(raw)) {
    throw new ProviderError('CONFIG_INVALID', `${key} must be a three-letter uppercase currency code`)
  }
  return raw
}

function anyEnvSet(env: Record<string, string | undefined>, keys: string[]): boolean {
  return keys.some((key) => {
    const value = env[key]
    return value !== undefined && value.trim().length > 0
  })
}

function readBaseEndpoint(
  env: Record<string, string | undefined>,
  prefix: 'LLM' | 'IMAGE' | 'TTS',
  defaultTimeoutMs: number,
  allowInsecureLoopback: boolean | undefined,
): BaseEndpointConfig | null {
  const label = prefix.toLowerCase()
  const urlKey = `MIXSTUDIO_${prefix}_BASE_URL`
  const keyKey = `MIXSTUDIO_${prefix}_API_KEY`
  const modelKey = `MIXSTUDIO_${prefix}_MODEL`
  const timeoutKey = `MIXSTUDIO_${prefix}_TIMEOUT_MS`
  const keys = [urlKey, keyKey, modelKey]
  if (!anyEnvSet(env, keys) && env[timeoutKey] === undefined) return null
  const missing = keys.filter((key) => (env[key]?.trim() ?? '').length === 0)
  if (missing.length > 0) {
    throw new ProviderError(
      'CONFIG_INVALID',
      `incomplete live ${label} endpoint configuration: missing ${missing.join(', ')}`,
    )
  }
  const baseUrl = (env[urlKey] ?? '').trim()
  const apiKey = (env[keyKey] ?? '').trim()
  const model = (env[modelKey] ?? '').trim()
  validateBaseUrl(baseUrl, allowInsecureLoopback)
  const timeoutMs = parseEnvInt(env, timeoutKey, 100, 600000) ?? defaultTimeoutMs
  return {
    baseUrl,
    apiKey,
    model,
    timeoutMs,
    ...(allowInsecureLoopback === true ? { allowInsecureLoopback: true } : {}),
  }
}

function readLlmEndpoint(
  env: Record<string, string | undefined>,
  defaultTimeoutMs: number,
  allowInsecureLoopback: boolean | undefined,
): LlmEndpointConfig | undefined {
  const base = readBaseEndpoint(env, 'LLM', defaultTimeoutMs, allowInsecureLoopback)
  if (base === null) {
    const pricingAny = anyEnvSet(env, [
      'MIXSTUDIO_LLM_PRICE_INPUT_MINOR_PER_MILLION',
      'MIXSTUDIO_LLM_PRICE_OUTPUT_MINOR_PER_MILLION',
      'MIXSTUDIO_LLM_PRICE_CURRENCY',
    ])
    if (pricingAny) {
      throw new ProviderError('CONFIG_INVALID', 'llm pricing requires endpoint configuration')
    }
    return undefined
  }
  const maxOutputTokens = parseEnvInt(env, 'MIXSTUDIO_LLM_MAX_OUTPUT_TOKENS', 1, 100000)
  const pricingKeys = [
    'MIXSTUDIO_LLM_PRICE_INPUT_MINOR_PER_MILLION',
    'MIXSTUDIO_LLM_PRICE_OUTPUT_MINOR_PER_MILLION',
    'MIXSTUDIO_LLM_PRICE_CURRENCY',
  ]
  let pricing: LlmPricing | undefined
  if (anyEnvSet(env, pricingKeys)) {
    const missing = pricingKeys.filter((key) => (env[key]?.trim() ?? '').length === 0)
    if (missing.length > 0) {
      throw new ProviderError('CONFIG_INVALID', `incomplete llm pricing configuration: missing ${missing.join(', ')}`)
    }
    const input = parseEnvInt(env, pricingKeys[0] as string, 0, MAX_SAFE_INTEGER)
    const output = parseEnvInt(env, pricingKeys[1] as string, 0, MAX_SAFE_INTEGER)
    pricing = validateLlmPricing(
      {
        inputMinorUnitsPerMillionTokens: mustValue(input, 'llm input pricing'),
        outputMinorUnitsPerMillionTokens: mustValue(output, 'llm output pricing'),
        currency: readCurrency(env, pricingKeys[2] as string),
      },
      'llm',
    )
  }
  return {
    ...base,
    ...(maxOutputTokens === undefined ? {} : { maxOutputTokens }),
    ...(pricing === undefined ? {} : { pricing }),
  }
}

function readImageEndpoint(
  env: Record<string, string | undefined>,
  defaultTimeoutMs: number,
  allowInsecureLoopback: boolean | undefined,
): ImageEndpointConfig | undefined {
  const base = readBaseEndpoint(env, 'IMAGE', defaultTimeoutMs, allowInsecureLoopback)
  if (base === null) return undefined
  const amountKey = 'MIXSTUDIO_IMAGE_PRICE_PER_IMAGE_MINOR'
  const currencyKey = 'MIXSTUDIO_IMAGE_PRICE_CURRENCY'
  let pricing: ImagePricing | undefined
  if (anyEnvSet(env, [amountKey, currencyKey])) {
    const missing = [amountKey, currencyKey].filter((key) => (env[key]?.trim() ?? '').length === 0)
    if (missing.length > 0) {
      throw new ProviderError('CONFIG_INVALID', `incomplete image pricing configuration: missing ${missing.join(', ')}`)
    }
    pricing = validateImagePricing(
      {
        perImageMinorUnits: mustValue(parseEnvInt(env, amountKey, 0, MAX_SAFE_INTEGER), 'image pricing'),
        currency: readCurrency(env, currencyKey),
      },
      'image',
    )
  }
  return { ...base, ...(pricing === undefined ? {} : { pricing }) }
}

function readTtsEndpoint(
  env: Record<string, string | undefined>,
  defaultTimeoutMs: number,
  allowInsecureLoopback: boolean | undefined,
): TtsEndpointConfig | undefined {
  const base = readBaseEndpoint(env, 'TTS', defaultTimeoutMs, allowInsecureLoopback)
  if (base === null) return undefined
  const voice = (env.MIXSTUDIO_TTS_VOICE ?? '').trim()
  if (voice.length === 0) {
    throw new ProviderError('CONFIG_INVALID', 'incomplete live tts endpoint configuration: missing MIXSTUDIO_TTS_VOICE')
  }
  const amountKey = 'MIXSTUDIO_TTS_PRICE_PER_1000_CHARS_MINOR'
  const currencyKey = 'MIXSTUDIO_TTS_PRICE_CURRENCY'
  let pricing: TtsPricing | undefined
  if (anyEnvSet(env, [amountKey, currencyKey])) {
    const missing = [amountKey, currencyKey].filter((key) => (env[key]?.trim() ?? '').length === 0)
    if (missing.length > 0) {
      throw new ProviderError('CONFIG_INVALID', `incomplete tts pricing configuration: missing ${missing.join(', ')}`)
    }
    pricing = validateTtsPricing(
      {
        per1000CharactersMinorUnits: mustValue(parseEnvInt(env, amountKey, 0, MAX_SAFE_INTEGER), 'tts pricing'),
        currency: readCurrency(env, currencyKey),
      },
      'tts',
    )
  }
  return { ...base, voice, ...(pricing === undefined ? {} : { pricing }) }
}

function assertSafeNonNegativeInt(value: unknown, label: string): number {
  if (!isSafeInt(value, 0, MAX_SAFE_INTEGER)) {
    throw new ProviderError('CONFIG_INVALID', `${label} must be a non-negative safe integer`)
  }
  return value
}

function assertCurrencyCode(value: unknown, label: string): string {
  if (typeof value !== 'string' || !CURRENCY_PATTERN.test(value)) {
    throw new ProviderError('CONFIG_INVALID', `${label} must be a three-letter uppercase currency code`)
  }
  return value
}

function assertExactPricingKeys(obj: Record<string, unknown>, keys: string[], label: string): void {
  for (const key of keys) {
    if (!hasOwn(obj, key)) throw new ProviderError('CONFIG_INVALID', `${label} pricing missing ${key}`)
  }
  for (const key of Object.keys(obj)) {
    if (!keys.includes(key)) throw new ProviderError('CONFIG_INVALID', `${label} pricing has unknown field ${key}`)
  }
}

function validateLlmPricing(value: unknown, label: string): LlmPricing {
  if (!isPlainRecord(value)) throw new ProviderError('CONFIG_INVALID', `${label} pricing must be an object`)
  assertExactPricingKeys(
    value,
    ['inputMinorUnitsPerMillionTokens', 'outputMinorUnitsPerMillionTokens', 'currency'],
    `${label} llm`,
  )
  return {
    inputMinorUnitsPerMillionTokens: assertSafeNonNegativeInt(
      value.inputMinorUnitsPerMillionTokens,
      `${label} llm input pricing`,
    ),
    outputMinorUnitsPerMillionTokens: assertSafeNonNegativeInt(
      value.outputMinorUnitsPerMillionTokens,
      `${label} llm output pricing`,
    ),
    currency: assertCurrencyCode(value.currency, `${label} llm pricing`),
  }
}

function validateImagePricing(value: unknown, label: string): ImagePricing {
  if (!isPlainRecord(value)) throw new ProviderError('CONFIG_INVALID', `${label} pricing must be an object`)
  assertExactPricingKeys(value, ['perImageMinorUnits', 'currency'], `${label} image`)
  return {
    perImageMinorUnits: assertSafeNonNegativeInt(value.perImageMinorUnits, `${label} image pricing`),
    currency: assertCurrencyCode(value.currency, `${label} image pricing`),
  }
}

function validateTtsPricing(value: unknown, label: string): TtsPricing {
  if (!isPlainRecord(value)) throw new ProviderError('CONFIG_INVALID', `${label} pricing must be an object`)
  assertExactPricingKeys(value, ['per1000CharactersMinorUnits', 'currency'], `${label} tts`)
  return {
    per1000CharactersMinorUnits: assertSafeNonNegativeInt(
      value.per1000CharactersMinorUnits,
      `${label} tts pricing`,
    ),
    currency: assertCurrencyCode(value.currency, `${label} tts pricing`),
  }
}

function validateProviderPricingSet(value: unknown, label: string): ProviderPricingSet | undefined {
  if (value === undefined) return undefined
  if (!isPlainRecord(value)) throw new ProviderError('CONFIG_INVALID', `${label} pricing must be an object`)
  const allowed = ['llm', 'image', 'tts']
  for (const key of Object.keys(value)) {
    if (!allowed.includes(key)) {
      throw new ProviderError('CONFIG_INVALID', `${label} pricing has unknown section ${key}`)
    }
  }
  const out: ProviderPricingSet = {}
  if (value.llm !== undefined) out.llm = validateLlmPricing(value.llm, label)
  if (value.image !== undefined) out.image = validateImagePricing(value.image, label)
  if (value.tts !== undefined) out.tts = validateTtsPricing(value.tts, label)
  return out
}

function isValidLlmPricing(value: LlmPricing): boolean {
  return (
    isSafeInt(value.inputMinorUnitsPerMillionTokens, 0, MAX_SAFE_INTEGER) &&
    isSafeInt(value.outputMinorUnitsPerMillionTokens, 0, MAX_SAFE_INTEGER) &&
    typeof value.currency === 'string' &&
    CURRENCY_PATTERN.test(value.currency)
  )
}

function isValidImagePricing(value: ImagePricing): boolean {
  return (
    isSafeInt(value.perImageMinorUnits, 0, MAX_SAFE_INTEGER) &&
    typeof value.currency === 'string' &&
    CURRENCY_PATTERN.test(value.currency)
  )
}

function isValidTtsPricing(value: TtsPricing): boolean {
  return (
    isSafeInt(value.per1000CharactersMinorUnits, 0, MAX_SAFE_INTEGER) &&
    typeof value.currency === 'string' &&
    CURRENCY_PATTERN.test(value.currency)
  )
}

export function createFixtureHostConfig(
  label: string,
  options: { timeoutMs?: number; pricing?: ProviderPricingSet } = {},
): FixtureHostProviderConfig {
  if (typeof label !== 'string' || label.trim().length === 0) {
    throw new ProviderError('CONFIG_INVALID', 'fixture label is required')
  }
  const timeoutMs = options.timeoutMs ?? 60000
  if (!isSafeInt(timeoutMs, 1, 600000)) {
    throw new ProviderError('CONFIG_INVALID', 'fixture timeoutMs must be a positive safe integer')
  }
  const pricing = validateProviderPricingSet(options.pricing, 'fixture')
  return {
    mode: 'fixture',
    fixtureLabel: label.trim(),
    defaults: {
      timeoutMs,
      ...(pricing === undefined ? {} : { pricing }),
    },
  }
}

export function readHostProviderConfig(
  env: Record<string, string | undefined>,
  options?: HostConfigReadOptions,
): LiveHostProviderConfig | FixtureHostProviderConfig | null {
  assertHostEnvironment(options)
  const rawMode = env.MIXSTUDIO_PROVIDER_MODE?.trim().toLowerCase()
  if (rawMode === undefined || rawMode.length === 0) return null
  if (rawMode === 'fixture') {
    const label = env.MIXSTUDIO_FIXTURE_LABEL?.trim() || 'fixture'
    const timeoutMs = parseEnvInt(env, 'MIXSTUDIO_PROVIDER_TIMEOUT_MS', 1, 600000) ?? 60000
    return createFixtureHostConfig(label, { timeoutMs })
  }
  if (rawMode !== 'live') {
    throw new ProviderError('CONFIG_INVALID', 'MIXSTUDIO_PROVIDER_MODE must be live or fixture')
  }
  if (env.MIXSTUDIO_PROVIDER_LIVE_AUTHORIZED?.trim() !== '1') {
    throw new ProviderError(
      'PROVIDER_NOT_AUTHORIZED',
      'live provider mode requires MIXSTUDIO_PROVIDER_LIVE_AUTHORIZED=1 for external/paid calls',
    )
  }
  const defaultTimeoutMs = parseEnvInt(env, 'MIXSTUDIO_PROVIDER_TIMEOUT_MS', 1, 600000) ?? 60000
  const allowLoopback = env.MIXSTUDIO_PROVIDER_ALLOW_HTTP_LOOPBACK?.trim() === '1' ? true : undefined
  const llm = readLlmEndpoint(env, defaultTimeoutMs, allowLoopback)
  const image = readImageEndpoint(env, defaultTimeoutMs, allowLoopback)
  const tts = readTtsEndpoint(env, defaultTimeoutMs, allowLoopback)
  return {
    mode: 'live',
    liveAuthorized: true,
    ...(llm === undefined ? {} : { llm }),
    ...(image === undefined ? {} : { image }),
    ...(tts === undefined ? {} : { tts }),
    defaults: { timeoutMs: defaultTimeoutMs },
  }
}

export type LiveGate =
  | { status: 'NOT_RUN'; reason: string }
  | { status: 'BLOCKED'; code: string; message: string }
  | { status: 'READY'; config: LiveHostProviderConfig }

export function evaluateLiveGate(
  env: Record<string, string | undefined>,
  options?: HostConfigReadOptions,
): LiveGate {
  try {
    assertHostEnvironment(options)
  } catch (error) {
    const pe = toProviderError(error)
    return { status: 'BLOCKED', code: pe.code, message: pe.message }
  }
  const rawMode = env.MIXSTUDIO_PROVIDER_MODE?.trim().toLowerCase()
  if (rawMode !== 'live') {
    return {
      status: 'NOT_RUN',
      reason: `MIXSTUDIO_PROVIDER_MODE is ${rawMode ?? 'unset'}; live verification requires explicit live mode`,
    }
  }
  if (env.MIXSTUDIO_PROVIDER_LIVE_AUTHORIZED?.trim() !== '1') {
    return {
      status: 'NOT_RUN',
      reason: 'MIXSTUDIO_PROVIDER_LIVE_AUTHORIZED is not 1; external and paid calls are not authorized',
    }
  }
  const missing: string[] = []
  for (const cap of ['LLM', 'IMAGE', 'TTS'] as const) {
    for (const part of ['BASE_URL', 'API_KEY', 'MODEL'] as const) {
      const key = `MIXSTUDIO_${cap}_${part}`
      if ((env[key]?.trim() ?? '').length === 0) missing.push(`${cap} ${part.toLowerCase()}`)
    }
  }
  if ((env.MIXSTUDIO_TTS_VOICE?.trim() ?? '').length === 0) missing.push('TTS voice')
  if (missing.length > 0) {
    return { status: 'NOT_RUN', reason: `missing live endpoint config: ${missing.join(', ')}` }
  }
  try {
    const config = readHostProviderConfig(env, options)
    if (config === null || config.mode !== 'live' || !config.llm || !config.image || !config.tts) {
      return { status: 'NOT_RUN', reason: 'live config incomplete' }
    }
    return { status: 'READY', config }
  } catch (error) {
    const pe = toProviderError(error)
    return { status: 'BLOCKED', code: pe.code, message: pe.message }
  }
}

export function redactHostProviderConfig(config: HostProviderConfig): Record<string, unknown> {
  const summarize = (
    endpoint: BaseEndpointConfig | undefined,
  ): Record<string, unknown> | null => {
    if (!endpoint) return null
    let origin = 'invalid-url'
    try {
      origin = new URL(endpoint.baseUrl).origin
    } catch {
      origin = 'invalid-url'
    }
    return {
      configured: true,
      origin,
      model: endpoint.model,
      timeoutMs: endpoint.timeoutMs,
      credentials: endpoint.apiKey.length > 0 ? 'host-secret-redacted' : 'none',
    }
  }
  if (config.mode === 'fixture') {
    return {
      mode: 'fixture',
      fixtureLabel: config.fixtureLabel,
      liveAuthorized: false,
      endpoints: { llm: null, image: null, tts: null },
    }
  }
  return {
    mode: 'live',
    liveAuthorized: config.liveAuthorized === true,
    endpoints: {
      llm: summarize(config.llm),
      image: summarize(config.image),
      tts: summarize(config.tts),
    },
  }
}

// ---------------------------------------------------------------------------
// Tool registry and bound capabilities
// ---------------------------------------------------------------------------

export type ToolKind = 'llm' | 'image' | 'tts'

export interface ToolDescriptor {
  schemaVersion: '1'
  id: string
  version: string
  capabilityId: string
  kind: ToolKind
  effect: 'provider'
  supportedInputs: string[]
  supportedOutputs: string[]
  deterministic: boolean
  costModel: 'unknown' | 'config-priced'
  timeoutMs: number
  cancellation: 'abort-signal'
  verification: string[]
  dataScope: string[]
  fixture: boolean
}

export interface BindCapabilityInput {
  capabilityId: string
  projectId: string
  taskId: string
  scope: string[]
  toolVersion?: string
}

export interface CapabilityBinding {
  capabilityId: string
  toolId: string
  toolVersion: string
  effect: TaskEffect
  projectId: string
  taskId: string
  scope: string[]
  fixture: boolean
}

const TOOL_DESCRIPTOR_KEYS = [
  'schemaVersion',
  'id',
  'version',
  'capabilityId',
  'kind',
  'effect',
  'supportedInputs',
  'supportedOutputs',
  'deterministic',
  'costModel',
  'timeoutMs',
  'cancellation',
  'verification',
  'dataScope',
  'fixture',
]

function validateToolDescriptor(tool: unknown): asserts tool is ToolDescriptor {
  if (!isPlainRecord(tool)) throw new ProviderError('TOOL_DESCRIPTOR_INVALID', 'descriptor must be an object')
  for (const key of TOOL_DESCRIPTOR_KEYS) {
    if (!hasOwn(tool, key)) throw new ProviderError('TOOL_DESCRIPTOR_INVALID', `missing field ${key}`)
  }
  for (const key of Object.keys(tool)) {
    if (!TOOL_DESCRIPTOR_KEYS.includes(key)) {
      throw new ProviderError('TOOL_DESCRIPTOR_INVALID', `unknown field ${key}`)
    }
  }
  if (tool.schemaVersion !== '1') throw new ProviderError('TOOL_DESCRIPTOR_INVALID', 'schemaVersion must be 1')
  if (!isId(tool.id)) throw new ProviderError('TOOL_DESCRIPTOR_INVALID', 'invalid tool id')
  if (typeof tool.version !== 'string' || tool.version.length === 0) {
    throw new ProviderError('TOOL_DESCRIPTOR_INVALID', 'invalid tool version')
  }
  if (!isId(tool.capabilityId)) throw new ProviderError('TOOL_DESCRIPTOR_INVALID', 'invalid capabilityId')
  if (tool.kind !== 'llm' && tool.kind !== 'image' && tool.kind !== 'tts') {
    throw new ProviderError('TOOL_DESCRIPTOR_INVALID', 'invalid tool kind')
  }
  if (tool.effect !== 'provider') throw new ProviderError('TOOL_DESCRIPTOR_INVALID', 'effect must be provider')
  if (!isStringArray(tool.supportedInputs) || tool.supportedInputs.length === 0) {
    throw new ProviderError('TOOL_DESCRIPTOR_INVALID', 'supportedInputs must be a non-empty string array')
  }
  if (!isStringArray(tool.supportedOutputs) || tool.supportedOutputs.length === 0) {
    throw new ProviderError('TOOL_DESCRIPTOR_INVALID', 'supportedOutputs must be a non-empty string array')
  }
  if (typeof tool.deterministic !== 'boolean') {
    throw new ProviderError('TOOL_DESCRIPTOR_INVALID', 'deterministic must be boolean')
  }
  if (tool.costModel !== 'unknown' && tool.costModel !== 'config-priced') {
    throw new ProviderError('TOOL_DESCRIPTOR_INVALID', 'invalid costModel')
  }
  if (!isSafeInt(tool.timeoutMs, 1, 600000)) {
    throw new ProviderError('TOOL_DESCRIPTOR_INVALID', 'timeoutMs must be a positive safe integer')
  }
  if (tool.cancellation !== 'abort-signal') {
    throw new ProviderError('TOOL_DESCRIPTOR_INVALID', 'cancellation must be abort-signal')
  }
  if (!isStringArray(tool.verification) || tool.verification.length === 0) {
    throw new ProviderError('TOOL_DESCRIPTOR_INVALID', 'verification must be a non-empty string array')
  }
  if (!isStringArray(tool.dataScope) || tool.dataScope.length === 0) {
    throw new ProviderError('TOOL_DESCRIPTOR_INVALID', 'dataScope must be a non-empty string array')
  }
  if (typeof tool.fixture !== 'boolean') throw new ProviderError('TOOL_DESCRIPTOR_INVALID', 'fixture must be boolean')
}

const DEFAULT_TOOLS: ToolDescriptor[] = [
  {
    schemaVersion: '1',
    id: 'provider.llm.structured',
    version: PROVIDER_TOOL_VERSION,
    capabilityId: 'llm.plan',
    kind: 'llm',
    effect: 'provider',
    supportedInputs: ['application/json', 'text/plain'],
    supportedOutputs: ['application/json'],
    deterministic: false,
    costModel: 'config-priced',
    timeoutMs: 60000,
    cancellation: 'abort-signal',
    verification: ['proposal-schema-v1', 'strict-plan-validation', 'port-plan-validation'],
    dataScope: [
      'projectId',
      'mode',
      'spec',
      'brief',
      'requirement',
      'planRev',
      'sourceRefs',
      'capabilities',
      'budget',
      'lockedTargets',
      'unlockAuthorization',
      'currentPlanDigest',
    ],
    fixture: false,
  },
  {
    schemaVersion: '1',
    id: 'provider.image.shot',
    version: PROVIDER_TOOL_VERSION,
    capabilityId: 'image.shot',
    kind: 'image',
    effect: 'provider',
    supportedInputs: ['text/plain'],
    supportedOutputs: ['image/png'],
    deterministic: false,
    costModel: 'config-priced',
    timeoutMs: 120000,
    cancellation: 'abort-signal',
    verification: ['base64-strict', 'png-decode', 'dimension-match'],
    dataScope: ['projectId', 'taskId', 'clipId', 'prompt', 'width', 'height', 'sourceRefs'],
    fixture: false,
  },
  {
    schemaVersion: '1',
    id: 'provider.audio.tts',
    version: PROVIDER_TOOL_VERSION,
    capabilityId: 'audio.tts',
    kind: 'tts',
    effect: 'provider',
    supportedInputs: ['text/plain'],
    supportedOutputs: ['audio/wav'],
    deterministic: false,
    costModel: 'config-priced',
    timeoutMs: 60000,
    cancellation: 'abort-signal',
    verification: ['wav-decode', 'audio-kernel-48k', 'non-silent'],
    dataScope: ['projectId', 'taskId', 'clipId', 'text', 'voice', 'sampleRate', 'channels', 'sourceRefs'],
    fixture: false,
  },
]

export class ToolRegistry {
  private readonly tools = new Map<string, ToolDescriptor>()
  private readonly allowFixtures: boolean

  constructor(options: { allowFixtures?: boolean } = {}) {
    this.allowFixtures = options.allowFixtures === true
  }

  register(tool: ToolDescriptor): void {
    validateToolDescriptor(tool)
    if (tool.fixture && !this.allowFixtures) {
      throw new ProviderError('FIXTURE_FORBIDDEN', 'fixture tools cannot be registered in a production registry')
    }
    if (this.tools.has(tool.capabilityId)) {
      throw new ProviderError('TOOL_ALREADY_REGISTERED', `capability ${tool.capabilityId} is already registered`)
    }
    this.tools.set(tool.capabilityId, Object.freeze({ ...tool }))
  }

  get(capabilityId: string): ToolDescriptor {
    const tool = this.tools.get(capabilityId)
    if (!tool) throw new ProviderError('UNKNOWN_CAPABILITY', `unknown capability ${capabilityId}`)
    return tool
  }

  list(): ToolDescriptor[] {
    return [...this.tools.values()].sort((left, right) =>
      left.capabilityId < right.capabilityId ? -1 : left.capabilityId > right.capabilityId ? 1 : 0,
    )
  }

  capabilityEffects(): Record<string, TaskEffect> {
    const out: Record<string, TaskEffect> = {}
    for (const tool of this.tools.values()) out[tool.capabilityId] = tool.effect
    return out
  }

  bind(input: BindCapabilityInput, options: { fixtureMode?: boolean } = {}): CapabilityBinding {
    if (!isPlainRecord(input)) throw new ProviderError('UNBOUND_CAPABILITY', 'binding input is required')
    const tool = this.get(typeof input.capabilityId === 'string' ? input.capabilityId : '')
    if (!isId(input.projectId) || !isId(input.taskId)) {
      throw new ProviderError('UNBOUND_CAPABILITY', 'binding requires valid projectId and taskId')
    }
    if (!isStringArray(input.scope)) {
      throw new ProviderError('UNBOUND_CAPABILITY', 'binding requires a scope array')
    }
    const scope = [...input.scope]
    if (!scope.includes(`project:${input.projectId}`) || !scope.includes(`task:${input.taskId}`)) {
      throw new ProviderError('UNBOUND_CAPABILITY', 'binding requires project and task scope tokens')
    }
    if (input.toolVersion !== undefined && input.toolVersion !== tool.version) {
      throw new ProviderError('CAPABILITY_MISMATCH', 'requested tool version does not match registered tool')
    }
    const fixtureMode = options.fixtureMode === true
    if (tool.fixture && !fixtureMode) {
      throw new ProviderError('FIXTURE_FORBIDDEN', 'fixture tool cannot bind in live mode')
    }
    return {
      capabilityId: tool.capabilityId,
      toolId: tool.id,
      toolVersion: tool.version,
      effect: tool.effect,
      projectId: input.projectId,
      taskId: input.taskId,
      scope,
      fixture: fixtureMode,
    }
  }
}

export function createToolRegistry(
  options: { allowFixtures?: boolean; includeDefaults?: boolean } = {},
): ToolRegistry {
  const registry = new ToolRegistry(options)
  if (options.includeDefaults !== false) {
    for (const tool of DEFAULT_TOOLS) registry.register(tool)
  }
  return registry
}

function checkBinding(
  binding: CapabilityBinding,
  expectedCapability: string,
  expectedProjectId: unknown,
  expectedTaskId: unknown,
  registry: ToolRegistry,
  fixtureMode: boolean,
): { code: ProviderFailureCode; message: string } | null {
  if (!isPlainRecord(binding)) {
    return { code: 'UNBOUND_CAPABILITY', message: 'capability binding is required' }
  }
  let tool: ToolDescriptor
  try {
    tool = registry.get(typeof binding.capabilityId === 'string' ? binding.capabilityId : '')
  } catch {
    return { code: 'UNKNOWN_CAPABILITY', message: 'unknown capability binding' }
  }
  if (binding.capabilityId !== expectedCapability) {
    return { code: 'CAPABILITY_MISMATCH', message: `binding ${binding.capabilityId} cannot run ${expectedCapability}` }
  }
  if (binding.toolId !== tool.id || binding.toolVersion !== tool.version) {
    return { code: 'CAPABILITY_MISMATCH', message: 'binding tool does not match registered tool' }
  }
  if (binding.effect !== 'provider' || tool.effect !== 'provider') {
    return { code: 'CAPABILITY_MISMATCH', message: 'binding effect must be provider' }
  }
  if (binding.fixture !== fixtureMode) {
    return { code: 'CAPABILITY_MISMATCH', message: 'binding fixture mode does not match runtime' }
  }
  if (typeof expectedProjectId === 'string' && binding.projectId !== expectedProjectId) {
    return { code: 'CAPABILITY_MISMATCH', message: 'binding project does not match request' }
  }
  if (typeof expectedTaskId === 'string' && binding.taskId !== expectedTaskId) {
    return { code: 'CAPABILITY_MISMATCH', message: 'binding task does not match request' }
  }
  if (
    !Array.isArray(binding.scope) ||
    !binding.scope.includes(`project:${binding.projectId}`) ||
    !binding.scope.includes(`task:${binding.taskId}`)
  ) {
    return { code: 'UNBOUND_CAPABILITY', message: 'binding scope is incomplete' }
  }
  return null
}

// ---------------------------------------------------------------------------
// Proposal validation
// ---------------------------------------------------------------------------

export interface PlanBudget {
  maxTasks: number
  maxClips: number
  maxOutputTokens?: number
  maxCostMinorUnits?: number
}

export interface ProposalProject {
  id: string
  mode: 'audio-visual' | 'audio'
  spec: ProjectSpec
  brief?: string
  sourceRefs: Ref[]
}

export interface ProposalContext {
  project: ProposalProject
  planRev: number
  capabilities: Record<string, TaskEffect>
  knownRefs?: Ref[]
  lockedTargets?: string[]
  unlockAuthorization?: string[]
  budget: PlanBudget
  capabilityCosts?: Record<string, CostRecord>
  visualCapabilities?: string[]
}

export interface ProposalTask {
  id: string
  definitionId: string
  version: string
  capabilityId: string
  effect: TaskEffect
  targets: string[]
  inputs: Ref[]
  checks: string[]
}

export type ProposalEdgeKind = 'dependsOn' | 'uses' | 'references' | 'produces' | 'checks' | 'places'

export interface ProposalEdge {
  from: string
  to: string
  kind: ProposalEdgeKind
  hard: boolean
  field?: string
  span?: Span
}

export interface ProposalPlacement {
  id: string
  trackId: string
  span: Span
  sourceIn: number
  role: ClipRole
  intent: string
  constraints: string[]
  references: Ref[]
  transforms: JsonObject
  locked: boolean
}

export interface PlanProposal {
  schemaVersion: '1'
  tasks: ProposalTask[]
  edges: ProposalEdge[]
  placements: ProposalPlacement[]
  assumptions: string[]
  alternatives: string[]
}

export interface ValidationIssue {
  code: string
  path: string
  detail: string
}

export interface ValidatedProposal {
  proposal: PlanProposal
  plan: Plan
  planDigest: string
  cost: CostRecord
}

export type ProposalVerdict =
  | { ok: true; value: ValidatedProposal }
  | { ok: false; errors: ValidationIssue[] }

function issue(code: string, path: string, detail: string): ValidationIssue {
  return { code, path, detail }
}

const TASK_KEYS = ['id', 'definitionId', 'version', 'capabilityId', 'effect', 'targets', 'inputs', 'checks']
const PLACEMENT_KEYS = [
  'id',
  'trackId',
  'span',
  'sourceIn',
  'role',
  'intent',
  'constraints',
  'references',
  'transforms',
  'locked',
]
const EDGE_REQUIRED_KEYS = Object.keys({ from: true, to: true, kind: true, hard: true })
const EDGE_OPTIONAL_KEYS = ['field', 'span']
const EDGE_KINDS: ProposalEdgeKind[] = [
  'dependsOn',
  'uses',
  'references',
  'produces',
  'checks',
  'places',
]
const LINK_KINDS = ['produces', 'uses', 'references', 'checks', 'places'] as const
const CLIP_ROLES: ClipRole[] = ['shot', 'overlay', 'audio']
const TASK_EFFECTS: TaskEffect[] = ['pure', 'local', 'provider', 'manual']
const DEFAULT_VISUAL_CAPABILITIES = ['image.shot', 'text.overlay', 'video.shot', 'video.edit']

function findDuplicateJsonKey(text: string): string | null {
  interface Frame {
    kind: 'object' | 'array'
    expectKey: boolean
    keys: Set<string>
  }
  const stack: Frame[] = []
  let index = 0
  while (index < text.length) {
    const ch = text.charAt(index)
    if (ch === '{') {
      stack.push({ kind: 'object', expectKey: true, keys: new Set<string>() })
      index += 1
      continue
    }
    if (ch === '}') {
      stack.pop()
      index += 1
      continue
    }
    if (ch === '[') {
      stack.push({ kind: 'array', expectKey: false, keys: new Set<string>() })
      index += 1
      continue
    }
    if (ch === ']') {
      stack.pop()
      index += 1
      continue
    }
    if (ch === ',') {
      const top = stack[stack.length - 1]
      if (top?.kind === 'object') top.expectKey = true
      index += 1
      continue
    }
    if (ch === ':') {
      const top = stack[stack.length - 1]
      if (top?.kind === 'object') top.expectKey = false
      index += 1
      continue
    }
    if (ch === '"') {
      const start = index
      index += 1
      while (index < text.length) {
        const current = text.charAt(index)
        if (current === '\\') {
          index += 2
          continue
        }
        if (current === '"') {
          index += 1
          break
        }
        index += 1
      }
      const token = text.slice(start, index)
      const top = stack[stack.length - 1]
      if (top?.kind === 'object' && top.expectKey) {
        let key: string
        try {
          const decoded = JSON.parse(token) as unknown
          if (typeof decoded !== 'string') {
            index += 1
            continue
          }
          key = decoded
        } catch {
          index += 1
          continue
        }
        if (top.keys.has(key)) return key
        top.keys.add(key)
      }
      continue
    }
    index += 1
  }
  return null
}

function normalizeJsonValue(value: unknown, depth: number): unknown {
  if (depth > 128) throw new Error('depth')
  if (value === null) return null
  if (value instanceof ParsedJsonFloat) return value.value
  if (typeof value === 'number') {
    if (!Number.isFinite(value) || Math.abs(value) > MAX_SAFE_INTEGER) throw new Error('number')
    return value
  }
  if (typeof value === 'string' || typeof value === 'boolean') return value
  if (Array.isArray(value)) return value.map((item) => normalizeJsonValue(item, depth + 1))
  if (isPlainRecord(value)) {
    const out: Record<string, unknown> = {}
    for (const [key, item] of Object.entries(value)) out[key] = normalizeJsonValue(item, depth + 1)
    return out
  }
  throw new Error('unsupported')
}

function checkExactKeys(
  obj: Record<string, unknown>,
  required: string[],
  optional: string[],
  path: string,
  errors: ValidationIssue[],
): void {
  for (const key of required) {
    if (!hasOwn(obj, key)) errors.push(issue('INVALID_SCHEMA', childPath(path, key), 'missing-field'))
  }
  for (const key of Object.keys(obj)) {
    if (!required.includes(key) && !optional.includes(key)) {
      errors.push(issue('INVALID_SCHEMA', childPath(path, key), 'unknown-field'))
    }
  }
}

function validateSpanValue(
  value: unknown,
  path: string,
  errors: ValidationIssue[],
  allowZero?: boolean,
): Span | null {
  if (!isPlainRecord(value)) {
    errors.push(issue('INVALID_SCHEMA', path, 'expected-object'))
    return null
  }
  checkExactKeys(value, ['start', 'end'], [], path, errors)
  const start = readIntegerField(value.start, `${path}.start`, errors, true)
  const end = readIntegerField(value.end, `${path}.end`, errors, true)
  if (start === null || end === null) return null
  if (start < 0 || end < 0) {
    errors.push(issue('INVALID_PLAN', path, 'out-of-bounds'))
    return null
  }
  if (allowZero !== true && end <= start) {
    errors.push(issue('INVALID_PLAN', `${path}.end`, 'span-order'))
    return null
  }
  return { start, end }
}

function readIntegerField(
  value: unknown,
  path: string,
  errors: ValidationIssue[],
  allowNegative?: boolean,
): number | null {
  if (value instanceof ParsedJsonFloat) {
    errors.push(issue('INVALID_SCHEMA', path, 'not-safe-integer'))
    return null
  }
  if (typeof value !== 'number' || !Number.isSafeInteger(value)) {
    errors.push(issue('INVALID_SCHEMA', path, 'expected-integer'))
    return null
  }
  if (allowNegative !== true && value < 0) {
    errors.push(issue('INVALID_PLAN', path, 'out-of-bounds'))
    return null
  }
  return value
}

function validateRefItem(value: unknown, path: string, errors: ValidationIssue[]): Ref | null {
  const verdict = validateRef(value)
  if (!verdict.ok) {
    errors.push(issue('INVALID_SCHEMA', path, 'invalid-ref'))
    return null
  }
  const ref = value as Ref
  return { resourceId: ref.resourceId, versionId: ref.versionId, digest: ref.digest }
}

function validateRefArray(
  value: unknown,
  path: string,
  errors: ValidationIssue[],
): Ref[] {
  if (!Array.isArray(value)) {
    errors.push(issue('INVALID_SCHEMA', path, 'expected-array'))
    return []
  }
  const refs: Ref[] = []
  const seen = new Set<string>()
  for (let index = 0; index < value.length; index += 1) {
    const ref = validateRefItem(value[index], `${path}[${index}]`, errors)
    if (ref === null) continue
    const key = refKey(ref)
    if (seen.has(key)) {
      errors.push(issue('INVALID_SCHEMA', `${path}[${index}]`, 'duplicate-item'))
      continue
    }
    seen.add(key)
    refs.push(ref)
  }
  return refs
}

function validateStringArrayField(
  value: unknown,
  path: string,
  errors: ValidationIssue[],
  options: { nonEmptyItems?: boolean; unique?: boolean; maxLength?: number } = {},
): string[] {
  if (!Array.isArray(value)) {
    errors.push(issue('INVALID_SCHEMA', path, 'expected-array'))
    return []
  }
  const out: string[] = []
  const seen = new Set<string>()
  for (let index = 0; index < value.length; index += 1) {
    const item = value[index]
    if (typeof item !== 'string') {
      errors.push(issue('INVALID_SCHEMA', `${path}[${index}]`, 'expected-string'))
      continue
    }
    if (options.nonEmptyItems === true && item.length === 0) {
      errors.push(issue('INVALID_SCHEMA', `${path}[${index}]`, 'empty-string'))
      continue
    }
    if (options.maxLength !== undefined && item.length > options.maxLength) {
      errors.push(issue('INVALID_SCHEMA', `${path}[${index}]`, 'too-long'))
      continue
    }
    if (options.unique === true) {
      if (seen.has(item)) {
        errors.push(issue('INVALID_SCHEMA', `${path}[${index}]`, 'duplicate-item'))
        continue
      }
      seen.add(item)
    }
    out.push(item)
  }
  return out
}

function isValidProposalContext(context: ProposalContext): boolean {
  if (!isPlainRecord(context)) return false
  if (!isPlainRecord(context.project)) return false
  if (!isPlainRecord(context.capabilities)) return false
  if (!isPlainRecord(context.budget)) return false
  if (!isSafeInt(context.planRev, 1, MAX_SAFE_INTEGER)) return false
  return true
}

export function validatePlanProposal(raw: unknown, context: ProposalContext): ProposalVerdict {
  if (!isValidProposalContext(context)) {
    return { ok: false, errors: [issue('INVALID_SCHEMA', '$.context', 'invalid-context')] }
  }
  let value: unknown = raw
  if (typeof raw === 'string') {
    const duplicate = findDuplicateJsonKey(raw)
    if (duplicate !== null) {
      return { ok: false, errors: [issue('INVALID_SCHEMA', '$', 'duplicate-key')] }
    }
    const parsed = parseContractJson(raw)
    if (!parsed.ok) {
      return {
        ok: false,
        errors: parsed.errors.map((error) => ({
          code: error.code === 'INVALID_PLAN' ? 'INVALID_PLAN' : 'INVALID_SCHEMA',
          path: error.path,
          detail: error.detail,
        })),
      }
    }
    value = parsed.value
  }
  if (!isPlainRecord(value)) {
    return { ok: false, errors: [issue('INVALID_SCHEMA', '$', 'expected-object')] }
  }
  try {
    return validateProposalObject(value, context)
  } catch (error) {
    const name = error instanceof Error ? error.name : 'unknown'
    return { ok: false, errors: [issue('INVALID_SCHEMA', '$', `validation-error:${name}`)] }
  }
}

function validateProposalObject(
  value: Record<string, unknown>,
  context: ProposalContext,
): ProposalVerdict {
  const errors: ValidationIssue[] = []
  const budget = context.budget

  // schemaVersion
  if (!hasOwn(value, 'schemaVersion')) {
    errors.push(issue('INVALID_SCHEMA', '$.schemaVersion', 'missing-field'))
  } else if (value.schemaVersion !== '1') {
    errors.push(issue('INVALID_SCHEMA', '$.schemaVersion', 'schema-version'))
  }
  checkExactKeys(
    value,
    ['schemaVersion', 'tasks', 'edges', 'placements', 'assumptions', 'alternatives'],
    [],
    '$',
    errors,
  )

  // ---- tasks shape ----
  const tasksRaw = value.tasks
  const tasks: ProposalTask[] = []
  const taskIds = new Set<string>()
  if (!Array.isArray(tasksRaw)) {
    errors.push(issue('INVALID_SCHEMA', '$.tasks', 'expected-array'))
  } else if (tasksRaw.length < 1) {
    errors.push(issue('INVALID_SCHEMA', '$.tasks', 'too-few-items'))
  } else if (tasksRaw.length > budget.maxTasks) {
    errors.push(issue('INVALID_PLAN', '$.tasks', 'over-budget'))
  } else {
    for (let index = 0; index < tasksRaw.length; index += 1) {
      const item = tasksRaw[index]
      const path = `$.tasks[${index}]`
      if (!isPlainRecord(item)) {
        errors.push(issue('INVALID_SCHEMA', path, 'expected-object'))
        continue
      }
      checkExactKeys(item, TASK_KEYS, [], path, errors)
      const id = readIdField(item.id, `${path}.id`, errors)
      const definitionId = readIdField(item.definitionId, `${path}.definitionId`, errors)
      const version = typeof item.version === 'string' && item.version.length > 0 && item.version.length <= 128
        ? item.version
        : null
      if (version === null) errors.push(issue('INVALID_SCHEMA', `${path}.version`, typeof item.version === 'string' ? 'empty-string' : 'expected-string'))
      const capabilityId = readIdField(item.capabilityId, `${path}.capabilityId`, errors)
      const effect = readEffectField(item.effect, `${path}.effect`, errors)
      const targets = readStringArrayFieldWithUniqueness(item.targets, `${path}.targets`, errors)
      const inputs = validateRefArray(item.inputs, `${path}.inputs`, errors)
      const checks = validateStringArrayField(item.checks, `${path}.checks`, errors, { nonEmptyItems: true, unique: true })
      if (id !== null) {
        if (taskIds.has(id)) errors.push(issue('INVALID_PLAN', `${path}.id`, 'duplicate-id'))
        taskIds.add(id)
      }
      if (id !== null && definitionId !== null && version !== null && capabilityId !== null && effect !== null) {
        tasks.push({ id, definitionId, version, capabilityId, effect, targets, inputs, checks })
      }
    }
  }

  // ---- placements shape ----
  const placementsRaw = value.placements
  const placements: ProposalPlacement[] = []
  const placementIds = new Set<string>()
  if (!Array.isArray(placementsRaw)) {
    errors.push(issue('INVALID_SCHEMA', '$.placements', 'expected-array'))
  } else if (placementsRaw.length > budget.maxClips) {
    errors.push(issue('INVALID_PLAN', '$.placements', 'over-budget'))
  } else {
    for (let index = 0; index < placementsRaw.length; index += 1) {
      const item = placementsRaw[index]
      const path = `$.placements[${index}]`
      if (!isPlainRecord(item)) {
        errors.push(issue('INVALID_SCHEMA', path, 'expected-object'))
        continue
      }
      checkExactKeys(item, PLACEMENT_KEYS, [], path, errors)
      const id = readIdField(item.id, `${path}.id`, errors)
      const trackId = readIdField(item.trackId, `${path}.trackId`, errors)
      const span = validateSpanValue(item.span, `${path}.span`, errors)
      const sourceIn = readIntegerField(item.sourceIn, `${path}.sourceIn`, errors, false)
      const role = readRoleField(item.role, `${path}.role`, errors)
      const intent = typeof item.intent === 'string' && item.intent.length <= 4000
        ? item.intent
        : null
      if (intent === null) errors.push(issue('INVALID_SCHEMA', `${path}.intent`, 'expected-string'))
      const constraints = validateStringArrayField(item.constraints, `${path}.constraints`, errors, { nonEmptyItems: true, unique: true })
      const references = validateRefArray(item.references, `${path}.references`, errors)
      let transforms: JsonObject | null = null
      if (!isPlainRecord(item.transforms)) {
        errors.push(issue('INVALID_SCHEMA', `${path}.transforms`, 'expected-object'))
      } else {
        try {
          const normalized = normalizeJsonValue(item.transforms, 0)
          if (!isPlainRecord(normalized)) throw new Error('object')
          canonicalJson(normalized)
          transforms = normalized as JsonObject
        } catch {
          errors.push(issue('INVALID_SCHEMA', `${path}.transforms`, 'invalid-json-value'))
        }
      }
      const locked = typeof item.locked === 'boolean' ? item.locked : null
      if (locked === null) errors.push(issue('INVALID_SCHEMA', `${path}.locked`, 'expected-boolean'))
      if (id !== null) {
        if (placementIds.has(id) || taskIds.has(id)) {
          errors.push(issue('INVALID_PLAN', `${path}.id`, 'duplicate-id'))
        }
        placementIds.add(id)
      }
      if (id !== null && trackId !== null && span !== null && sourceIn !== null && role !== null && intent !== null && transforms !== null && locked !== null) {
        placements.push({ id, trackId, span, sourceIn, role, intent, constraints, references, transforms, locked })
      }
    }
  }

  // ---- edges shape ----
  const edgesRaw = value.edges
  const edges: ProposalEdge[] = []
  if (!Array.isArray(edgesRaw)) {
    errors.push(issue('INVALID_SCHEMA', '$.edges', 'expected-array'))
  } else {
    for (let index = 0; index < edgesRaw.length; index += 1) {
      const item = edgesRaw[index]
      const path = `$.edges[${index}]`
      if (!isPlainRecord(item)) {
        errors.push(issue('INVALID_SCHEMA', path, 'expected-object'))
        continue
      }
      checkExactKeys(item, EDGE_REQUIRED_KEYS, EDGE_OPTIONAL_KEYS, path, errors)
      const from = readIdField(item.from, `${path}.from`, errors)
      const to = readIdField(item.to, `${path}.to`, errors)
      let kind: ProposalEdgeKind | null = null
      if (typeof item.kind !== 'string' || !EDGE_KINDS.includes(item.kind as ProposalEdgeKind)) {
        errors.push(issue('INVALID_SCHEMA', `${path}.kind`, 'invalid-edge-kind'))
      } else {
        kind = item.kind as ProposalEdgeKind
      }
      const hard = typeof item.hard === 'boolean' ? item.hard : null
      if (hard === null) errors.push(issue('INVALID_SCHEMA', `${path}.hard`, 'expected-boolean'))
      let field: string | undefined
      if (item.field !== undefined) {
        if (typeof item.field !== 'string' || item.field.length === 0 || item.field.length > 256) {
          errors.push(issue('INVALID_SCHEMA', `${path}.field`, 'expected-string'))
        } else {
          field = item.field
        }
      }
      let span: Span | undefined
      if (item.span !== undefined) {
        const parsedSpan = validateSpanValue(item.span, `${path}.span`, errors)
        if (parsedSpan !== null) span = parsedSpan
      }
      if (from !== null && to !== null && kind !== null && hard !== null) {
        edges.push({
          from,
          to,
          kind,
          hard,
          ...(field === undefined ? {} : { field }),
          ...(span === undefined ? {} : { span }),
        })
      }
    }
  }

  // ---- assumptions / alternatives ----
  const assumptions = validateStringArrayField(value.assumptions, '$.assumptions', errors, {
    nonEmptyItems: true,
    unique: true,
    maxLength: 2000,
  })
  const alternatives = validateStringArrayField(value.alternatives, '$.alternatives', errors, {
    nonEmptyItems: true,
    unique: true,
    maxLength: 2000,
  })

  if (errors.length > 0) return { ok: false, errors }

  // ---- semantic validation ----
  const specCheck = validateProjectSpec(context.project.spec)
  if (!specCheck.ok) {
    return { ok: false, errors: [issue('INVALID_PLAN', '$.context.project.spec', 'invalid-spec')] }
  }
  const spec = context.project.spec
  if (spec.mode !== context.project.mode) {
    return { ok: false, errors: [issue('INVALID_PLAN', '$.context.project', 'invalid-spec')] }
  }
  const durationTicks = spec.durationTicks
  let ticksPerFrame: number | null = null
  if (spec.mode === 'audio-visual') {
    const tb = computeTimebase(spec.fps, spec.sampleRate)
    if (!tb.ok) {
      return { ok: false, errors: [issue('INVALID_PLAN', '$.context.project.spec', 'invalid-spec')] }
    }
    ticksPerFrame = tb.value.ticksPerFrame
  }

  const semantic: ValidationIssue[] = []
  const knownRefs = new Set<string>()
  for (const ref of [...context.project.sourceRefs, ...(context.knownRefs ?? [])]) {
    if (validateRef(ref).ok) knownRefs.add(refKey(ref))
  }
  const lockedTargets = new Set<string>(context.lockedTargets ?? [])
  const unlockAuthorization = new Set<string>(context.unlockAuthorization ?? [])
  const visualCapabilities = new Set<string>([
    ...DEFAULT_VISUAL_CAPABILITIES,
    ...(context.visualCapabilities ?? []),
  ])
  const placementById = new Map<string, ProposalPlacement>()
  for (const placement of placements) placementById.set(placement.id, placement)

  // capability + source + target + lock checks
  for (let index = 0; index < tasks.length; index += 1) {
    const task = tasks[index] as ProposalTask
    const path = `$.tasks[${index}]`
    const expectedEffect = context.capabilities[task.capabilityId]
    if (expectedEffect === undefined) {
      semantic.push(issue('INVALID_PLAN', `${path}.capabilityId`, 'unknown-capability'))
    } else if (expectedEffect !== task.effect) {
      semantic.push(issue('INVALID_PLAN', `${path}.effect`, 'capability-effect-mismatch'))
    }
    if (spec.mode === 'audio' && visualCapabilities.has(task.capabilityId)) {
      semantic.push(
        issue('INVALID_PLAN', `${path}.capabilityId`, 'visual-capability-in-audio-mode'),
      )
    }
    if (task.effect === 'provider' && task.inputs.length === 0) {
      semantic.push(issue('INVALID_PLAN', `${path}.inputs`, 'unsourced-task'))
    }
    for (let inputIndex = 0; inputIndex < task.inputs.length; inputIndex += 1) {
      const input = task.inputs[inputIndex] as Ref
      if (!knownRefs.has(refKey(input))) {
        semantic.push(issue('INVALID_PLAN', `${path}.inputs[${inputIndex}]`, 'unknown-source'))
      }
    }
    for (let targetIndex = 0; targetIndex < task.targets.length; targetIndex += 1) {
      const target = task.targets[targetIndex] as string
      const placement = placementById.get(target)
      if (!placement) {
        semantic.push(issue('INVALID_PLAN', `${path}.targets[${targetIndex}]`, 'dangling-reference'))
        continue
      }
      if ((lockedTargets.has(target) || placement.locked) && !unlockAuthorization.has(target)) {
        semantic.push(issue('INVALID_PLAN', `${path}.targets[${targetIndex}]`, 'locked-without-authorization'))
      }
    }
  }

  // placement bounds, roles, refs and locked redefinition
  for (let index = 0; index < placements.length; index += 1) {
    const placement = placements[index] as ProposalPlacement
    const path = `$.placements[${index}]`
    if (placement.span.end > durationTicks || placement.span.start < 0 || placement.span.end < 0) {
      semantic.push(issue('INVALID_PLAN', `${path}.span`, 'out-of-bounds'))
    }
    if (placement.span.end <= placement.span.start) {
      semantic.push(issue('INVALID_PLAN', `${path}.span`, 'span-order'))
    }
    if (spec.mode === 'audio-visual' && ticksPerFrame !== null) {
      if (placement.span.start % ticksPerFrame !== 0 || placement.span.end % ticksPerFrame !== 0) {
        semantic.push(issue('INVALID_PLAN', `${path}.span`, 'off-frame-boundary'))
      }
    }
    if (spec.mode === 'audio' && placement.role !== 'audio') {
      semantic.push(issue('INVALID_PLAN', `${path}.role`, 'role-not-allowed'))
    }
    for (let refIndex = 0; refIndex < placement.references.length; refIndex += 1) {
      const ref = placement.references[refIndex] as Ref
      if (!knownRefs.has(refKey(ref))) {
        semantic.push(issue('INVALID_PLAN', `${path}.references[${refIndex}]`, 'unknown-source'))
      }
    }
    if (lockedTargets.has(placement.id) && !unlockAuthorization.has(placement.id)) {
      semantic.push(issue('INVALID_PLAN', `${path}.id`, 'locked-without-authorization'))
    }
    if (placement.locked && !unlockAuthorization.has(placement.id)) {
      semantic.push(issue('INVALID_PLAN', `${path}.locked`, 'locked-without-authorization'))
    }
  }

  // edge semantics
  const dependsOnByTask = new Map<string, string[]>()
  for (const task of tasks) dependsOnByTask.set(task.id, [])
  const dependsSeen = new Set<string>()
  const linkSeen = new Set<string>()
  const trackIds = new Set<string>(placements.map((placement) => placement.trackId))
  const resourceIds = new Set<string>()
  for (const placement of placements) {
    for (const ref of placement.references) resourceIds.add(ref.resourceId)
  }
  const linkNodes = new Set<string>([...taskIds, ...placementIds, ...trackIds, ...resourceIds])

  for (let index = 0; index < edges.length; index += 1) {
    const edge = edges[index] as ProposalEdge
    const path = `$.edges[${index}]`
    if (edge.span !== undefined) {
      if (edge.span.end > durationTicks || edge.span.start < 0) {
        semantic.push(issue('INVALID_PLAN', `${path}.span`, 'out-of-bounds'))
      }
      if (
        spec.mode === 'audio-visual' &&
        ticksPerFrame !== null &&
        (edge.span.start % ticksPerFrame !== 0 || edge.span.end % ticksPerFrame !== 0)
      ) {
        semantic.push(issue('INVALID_PLAN', `${path}.span`, 'off-frame-boundary'))
      }
    }
    if (edge.kind === 'dependsOn') {
      if (!taskIds.has(edge.from) || !taskIds.has(edge.to)) {
        semantic.push(issue('INVALID_PLAN', path, 'dangling-edge'))
        continue
      }
      if (edge.from === edge.to) {
        semantic.push(issue('INVALID_PLAN', path, 'self-dependency'))
        continue
      }
      const key = `${edge.from}\u0000${edge.to}`
      if (dependsSeen.has(key)) {
        semantic.push(issue('INVALID_PLAN', path, 'duplicate-edge'))
        continue
      }
      dependsSeen.add(key)
      dependsOnByTask.get(edge.from)?.push(edge.to)
      continue
    }
    if (!linkNodes.has(edge.from) || !linkNodes.has(edge.to)) {
      semantic.push(issue('INVALID_PLAN', path, 'dangling-edge'))
      continue
    }
    if (edge.from === edge.to) {
      semantic.push(issue('INVALID_PLAN', path, 'self-link'))
      continue
    }
    const key = `${edge.from}\u0000${edge.to}\u0000${edge.kind}`
    if (linkSeen.has(key)) {
      semantic.push(issue('INVALID_PLAN', path, 'duplicate-edge'))
      continue
    }
    linkSeen.add(key)
  }

  // dependency cycle (Kahn)
  if (semantic.length === 0) {
    const indegree = new Map<string, number>()
    const outgoing = new Map<string, string[]>()
    for (const task of tasks) {
      indegree.set(task.id, 0)
      outgoing.set(task.id, [])
    }
    for (const task of tasks) {
      const deps = dependsOnByTask.get(task.id) ?? []
      for (const dep of deps) {
        indegree.set(task.id, (indegree.get(task.id) ?? 0) + 1)
        outgoing.get(dep)?.push(task.id)
      }
    }
    const queue: string[] = []
    for (const task of tasks) {
      if ((indegree.get(task.id) ?? 0) === 0) queue.push(task.id)
    }
    let visited = 0
    while (queue.length > 0) {
      const id = queue.shift() as string
      visited += 1
      for (const next of outgoing.get(id) ?? []) {
        const count = (indegree.get(next) ?? 0) - 1
        indegree.set(next, count)
        if (count === 0) queue.push(next)
      }
    }
    if (visited !== tasks.length) {
      semantic.push(issue('INVALID_PLAN', '$.tasks', 'dependency-cycle'))
    }
  }

  // cost & budget
  const cost = computeProposalCost(tasks, context.capabilityCosts)
  if (cost.kind === 'known' && budget.maxCostMinorUnits !== undefined && cost.minorUnits > budget.maxCostMinorUnits) {
    semantic.push(issue('INVALID_PLAN', '$.budget', 'over-budget'))
  }

  if (semantic.length > 0) return { ok: false, errors: semantic }

  // ---- build Plan for @mixstudio/ports validation ----
  const planTasks: Task[] = tasks.map((task) => ({
    id: task.id,
    definitionId: task.definitionId,
    version: task.version,
    planRev: context.planRev,
    dependsOn: [...(dependsOnByTask.get(task.id) ?? [])],
    targets: [...task.targets],
    capabilityId: task.capabilityId,
    inputs: task.inputs.map((ref) => ({ ...ref })),
    checks: [...task.checks],
    effect: task.effect,
  }))
  const planClips: Clip[] = placements.map((placement) => ({
    id: placement.id,
    trackId: placement.trackId,
    span: { start: placement.span.start, end: placement.span.end },
    sourceIn: placement.sourceIn,
    role: placement.role,
    intent: placement.intent,
    constraints: [...placement.constraints],
    references: placement.references.map((ref) => ({ ...ref })),
    transforms: placement.transforms,
    locked: placement.locked,
  }))
  const planLinks: Link[] = []
  for (const edge of edges) {
    if (edge.kind === 'dependsOn') continue
    if (!(LINK_KINDS as readonly string[]).includes(edge.kind)) {
      return { ok: false, errors: [issue('INVALID_SCHEMA', '$.edges', 'invalid-edge-kind')] }
    }
    planLinks.push({
      from: edge.from,
      to: edge.to,
      kind: edge.kind as Link['kind'],
      hard: edge.hard,
      ...(edge.field === undefined ? {} : { field: edge.field }),
      ...(edge.span === undefined
        ? {}
        : { span: { start: edge.span.start, end: edge.span.end } }),
    })
  }
  const plan: Plan = {
    schemaVersion: '1',
    planRev: context.planRev,
    tasks: planTasks,
    clips: planClips,
    links: planLinks,
    assumptions: [...assumptions],
    alternatives: [...alternatives],
  }
  const portVerdict = validatePlan(plan)
  if (!portVerdict.ok) {
    const first = portVerdict.errors[0]
    return {
      ok: false,
      errors: [
        issue(
          first?.code === 'INVALID_PLAN' ? 'INVALID_PLAN' : 'INVALID_SCHEMA',
          first?.path ?? '$',
          first?.detail ?? 'port-plan-invalid',
        ),
      ],
    }
  }
  const normalizedProposal: PlanProposal = {
    schemaVersion: '1',
    tasks: planTasks.map((task) => ({
      id: task.id,
      definitionId: task.definitionId,
      version: task.version,
      capabilityId: task.capabilityId,
      effect: task.effect,
      targets: [...task.targets],
      inputs: task.inputs.map((ref) => ({ ...ref })),
      checks: [...task.checks],
    })),
    edges: edges.map((edge) => ({
      from: edge.from,
      to: edge.to,
      kind: edge.kind,
      hard: edge.hard,
      ...(edge.field === undefined ? {} : { field: edge.field }),
      ...(edge.span === undefined ? {} : { span: { start: edge.span.start, end: edge.span.end } }),
    })),
    placements: placements.map((placement) => ({
      id: placement.id,
      trackId: placement.trackId,
      span: { start: placement.span.start, end: placement.span.end },
      sourceIn: placement.sourceIn,
      role: placement.role,
      intent: placement.intent,
      constraints: [...placement.constraints],
      references: placement.references.map((ref) => ({ ...ref })),
      transforms: placement.transforms,
      locked: placement.locked,
    })),
    assumptions: [...assumptions],
    alternatives: [...alternatives],
  }
  return {
    ok: true,
    value: {
      proposal: normalizedProposal,
      plan,
      planDigest: computePlanDigest(plan),
      cost,
    },
  }
}

function computeProposalCost(
  tasks: ProposalTask[],
  capabilityCosts: Record<string, CostRecord> | undefined,
): CostRecord {
  if (capabilityCosts === undefined) {
    const hasProvider = tasks.some((task) => task.effect === 'provider')
    return hasProvider
      ? { kind: 'unknown', reason: 'capability-cost-unknown' }
      : { kind: 'known', currency: 'XXX', minorUnits: 0, basis: 'no-provider-tasks' }
  }
  let total = 0
  let currency: string | null = null
  let unknownReason: string | null = null
  let sawKnown = false
  for (const task of tasks) {
    if (task.effect !== 'provider' && task.effect !== 'local') continue
    const cost = capabilityCosts[task.capabilityId]
    if (cost === undefined) {
      if (task.effect === 'provider') unknownReason = 'capability-cost-unknown'
      continue
    }
    if (cost.kind === 'unknown') {
      unknownReason = cost.reason
      continue
    }
    if (
      !isSafeInt(cost.minorUnits, 0, MAX_SAFE_INTEGER) ||
      typeof cost.currency !== 'string' ||
      !CURRENCY_PATTERN.test(cost.currency)
    ) {
      unknownReason = 'invalid-capability-cost'
      continue
    }
    if (currency !== null && currency !== cost.currency) {
      unknownReason = 'mixed-currency-cost'
      continue
    }
    currency = cost.currency
    sawKnown = true
    total += cost.minorUnits
    if (!Number.isSafeInteger(total)) return { kind: 'unknown', reason: 'cost-overflow' }
  }
  if (unknownReason !== null) return { kind: 'unknown', reason: unknownReason }
  if (!sawKnown) return { kind: 'unknown', reason: 'capability-cost-unknown' }
  return {
    kind: 'known',
    currency: mustValue(currency, 'currency'),
    minorUnits: total,
    basis: 'capability-cost-sum',
  }
}

function readIdField(value: unknown, path: string, errors: ValidationIssue[]): string | null {
  if (typeof value !== 'string') {
    errors.push(issue('INVALID_SCHEMA', path, 'expected-string'))
    return null
  }
  if (!isId(value)) {
    errors.push(issue('INVALID_SCHEMA', path, 'pattern-mismatch'))
    return null
  }
  return value
}

function readEffectField(value: unknown, path: string, errors: ValidationIssue[]): TaskEffect | null {
  if (typeof value !== 'string' || !TASK_EFFECTS.includes(value as TaskEffect)) {
    errors.push(issue('INVALID_SCHEMA', path, 'invalid-effect'))
    return null
  }
  return value as TaskEffect
}

function readRoleField(value: unknown, path: string, errors: ValidationIssue[]): ClipRole | null {
  if (typeof value !== 'string' || !CLIP_ROLES.includes(value as ClipRole)) {
    errors.push(issue('INVALID_SCHEMA', path, 'invalid-role'))
    return null
  }
  return value as ClipRole
}

function readStringArrayFieldWithUniqueness(
  value: unknown,
  path: string,
  errors: ValidationIssue[],
): string[] {
  if (!Array.isArray(value)) {
    errors.push(issue('INVALID_SCHEMA', path, 'expected-array'))
    return []
  }
  const out: string[] = []
  const seen = new Set<string>()
  for (let index = 0; index < value.length; index += 1) {
    const item = value[index]
    if (!isId(item)) {
      errors.push(issue('INVALID_SCHEMA', `${path}[${index}]`, 'pattern-mismatch'))
      continue
    }
    if (seen.has(item)) {
      errors.push(issue('INVALID_SCHEMA', `${path}[${index}]`, 'duplicate-item'))
      continue
    }
    seen.add(item)
    out.push(item)
  }
  return out
}

// ---------------------------------------------------------------------------
// Media decode validation
// ---------------------------------------------------------------------------

export interface DecodedPng {
  format: 'png'
  width: number
  height: number
  bitDepth: number
  colorType: number
  inflatedBytes: number
}

function pngFail(detail: string): never {
  throw new ProviderError('INVALID_MEDIA', detail)
}

function readUint32BE(bytes: Uint8Array, offset: number): number {
  return (
    ((bytes[offset] ?? 0) * 0x1000000) +
    (((bytes[offset + 1] ?? 0) << 16) >>> 0) +
    ((bytes[offset + 2] ?? 0) << 8) +
    (bytes[offset + 3] ?? 0)
  )
}

export function decodePngImage(bytes: Uint8Array): DecodedPng {
  const signature = [0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a]
  if (bytes.length < 8) pngFail('truncated')
  for (let i = 0; i < signature.length; i += 1) {
    if (bytes[i] !== signature[i]) pngFail('unsupported-image-format')
  }
  let offset = 8
  let sawIhdr = false
  let width = 0
  let height = 0
  let bitDepth = 0
  let colorType = 0
  let sawPlte = false
  let sawIend = false
  const idatParts: Uint8Array[] = []
  while (offset < bytes.length) {
    if (offset + 8 > bytes.length) pngFail('truncated')
    const length = readUint32BE(bytes, offset)
    if (length > 0x7fffffff) pngFail('invalid-png-chunk')
    const dataStart = offset + 8
    const dataEnd = dataStart + length
    const crcEnd = dataEnd + 4
    if (crcEnd > bytes.length) pngFail('truncated')
    const type = String.fromCharCode(
      bytes[offset + 4] ?? 0,
      bytes[offset + 5] ?? 0,
      bytes[offset + 6] ?? 0,
      bytes[offset + 7] ?? 0,
    )
    if (!/^[A-Za-z]{4}$/u.test(type)) pngFail('invalid-png-chunk')
    const expectedCrc = readUint32BE(bytes, dataEnd)
    const actualCrc = crc32(bytes.subarray(offset + 4, dataEnd)) >>> 0
    if (expectedCrc !== actualCrc) pngFail('crc-mismatch')
    if (type === 'IHDR') {
      if (sawIhdr || offset !== 8) pngFail('invalid-png-ihdr')
      if (length !== 13) pngFail('invalid-png-ihdr')
      sawIhdr = true
      width = readUint32BE(bytes, dataStart)
      height = readUint32BE(bytes, dataStart + 4)
      bitDepth = bytes[dataStart + 8] ?? 0
      colorType = bytes[dataStart + 9] ?? 0
      const compression = bytes[dataStart + 10] ?? 0
      const filter = bytes[dataStart + 11] ?? 0
      const interlace = bytes[dataStart + 12] ?? 0
      if (width < 1 || height < 1 || width > MAX_PNG_DIMENSION || height > MAX_PNG_DIMENSION) pngFail('invalid-png-dimensions')
      const depthAllowed: Record<number, number[]> = {
        0: [1, 2, 4, 8, 16],
        2: [8, 16],
        3: [1, 2, 4, 8],
        4: [8, 16],
        6: [8, 16],
      }
      const allowed = depthAllowed[colorType]
      if (!allowed || !allowed.includes(bitDepth)) pngFail('invalid-png-format')
      if (compression !== 0 || filter !== 0) pngFail('invalid-png-format')
      if (interlace !== 0) pngFail('unsupported-png-interlace')
    } else if (type === 'PLTE') {
      sawPlte = true
    } else if (type === 'IDAT') {
      if (!sawIhdr) pngFail('invalid-png-chunk-order')
      idatParts.push(bytes.subarray(dataStart, dataEnd))
    } else if (type === 'IEND') {
      if (length !== 0) pngFail('invalid-png-chunk')
      sawIend = true
      if (crcEnd !== bytes.length) pngFail('trailing-data')
      offset = crcEnd
      break
    }
    offset = crcEnd
  }
  if (!sawIhdr || idatParts.length === 0 || !sawIend) pngFail('truncated')
  if (colorType === 3 && !sawPlte) pngFail('invalid-png-format')
  const channels = colorType === 0 ? 1 : colorType === 2 ? 3 : colorType === 3 ? 1 : colorType === 4 ? 2 : 4
  const bitsPerPixel = channels * bitDepth
  const rowBytes = Math.ceil((width * bitsPerPixel) / 8)
  const expectedRaw = height * (1 + rowBytes)
  if (expectedRaw > MAX_PNG_RAW_BYTES) pngFail('image-too-large')
  let raw: Uint8Array
  try {
    const total = idatParts.reduce((sum, part) => sum + part.length, 0)
    const joined = new Uint8Array(total)
    let cursor = 0
    for (const part of idatParts) {
      joined.set(part, cursor)
      cursor += part.length
    }
    raw = new Uint8Array(inflateSync(joined, { maxOutputLength: expectedRaw + 1 }))
  } catch {
    pngFail('invalid-png-data')
  }
  if (raw.length !== expectedRaw) pngFail('invalid-png-data')
  for (let y = 0; y < height; y += 1) {
    const filter = raw[y * (1 + rowBytes)] ?? 0xff
    if (filter > 4) pngFail('invalid-png-filter')
  }
  return {
    format: 'png',
    width,
    height,
    bitDepth,
    colorType,
    inflatedBytes: raw.length,
  }
}

export interface DecodedWav {
  format: 'pcm'
  sampleRate: number
  channels: 1 | 2
  bitDepth: 16 | 24 | 32
  frames: number
  dataOffset: number
  dataLength: number
  peakSample: number
  peakDbfs: number
  durationSeconds: number
}

function wavFail(detail: string): never {
  throw new ProviderError('INVALID_MEDIA', detail)
}

function readUint32LE(bytes: Uint8Array, offset: number): number {
  return (
    (bytes[offset] ?? 0) +
    ((bytes[offset + 1] ?? 0) << 8) +
    ((bytes[offset + 2] ?? 0) << 16) +
    ((bytes[offset + 3] ?? 0) * 0x1000000)
  )
}

function readUint16LE(bytes: Uint8Array, offset: number): number {
  return (bytes[offset] ?? 0) + ((bytes[offset + 1] ?? 0) << 8)
}

function ascii4(bytes: Uint8Array, offset: number): string {
  return String.fromCharCode(
    bytes[offset] ?? 0,
    bytes[offset + 1] ?? 0,
    bytes[offset + 2] ?? 0,
    bytes[offset + 3] ?? 0,
  )
}

export function decodeWavAudio(bytes: Uint8Array): DecodedWav {
  if (bytes.length < 12) wavFail('truncated')
  if (ascii4(bytes, 0) !== 'RIFF' || ascii4(bytes, 8) !== 'WAVE') wavFail('invalid-wav')
  const riffSize = readUint32LE(bytes, 4)
  if (riffSize + 8 !== bytes.length) wavFail('invalid-wav')
  let offset = 12
  let fmt: {
    channels: 1 | 2
    sampleRate: number
    bitDepth: 16 | 24 | 32
    blockAlign: number
  } | null = null
  let data: { offset: number; length: number } | null = null
  while (offset + 8 <= bytes.length) {
    const id = ascii4(bytes, offset)
    const size = readUint32LE(bytes, offset + 4)
    const dataStart = offset + 8
    const dataEnd = dataStart + size
    if (dataEnd > bytes.length) wavFail('truncated')
    if (id === 'fmt ') {
      if (fmt !== null) wavFail('invalid-wav')
      if (size < 16) wavFail('invalid-wav')
      const audioFormat = readUint16LE(bytes, dataStart)
      const channels = readUint16LE(bytes, dataStart + 2)
      const sampleRate = readUint32LE(bytes, dataStart + 4)
      const byteRate = readUint32LE(bytes, dataStart + 8)
      const blockAlign = readUint16LE(bytes, dataStart + 12)
      const bitDepth = readUint16LE(bytes, dataStart + 14)
      if (audioFormat !== 1) wavFail('unsupported-wav-format')
      if (channels !== 1 && channels !== 2) wavFail('unsupported-channels')
      if (sampleRate !== AUDIO_KERNEL_SAMPLE_RATE) wavFail('unsupported-sample-rate')
      if (bitDepth !== 16 && bitDepth !== 24 && bitDepth !== 32) wavFail('unsupported-bit-depth')
      const expectedBlockAlign = channels * (bitDepth / 8)
      if (blockAlign !== expectedBlockAlign) wavFail('invalid-wav')
      if (byteRate !== sampleRate * blockAlign) wavFail('invalid-wav')
      fmt = { channels, sampleRate, bitDepth, blockAlign }
    } else if (id === 'data') {
      if (data !== null) wavFail('duplicate-data')
      data = { offset: dataStart, length: size }
    }
    const padded = size + (size % 2)
    offset = dataStart + padded
  }
  if (offset !== bytes.length) wavFail('invalid-wav')
  if (fmt === null || data === null) wavFail('invalid-wav')
  if (data.length === 0) wavFail('empty-audio')
  if (data.length % fmt.blockAlign !== 0) wavFail('invalid-wav')
  const frames = data.length / fmt.blockAlign
  if (frames <= 0) wavFail('empty-audio')
  let peak = 0
  if (fmt.bitDepth === 16) {
    for (let frame = 0; frame < frames; frame += 1) {
      for (let channel = 0; channel < fmt.channels; channel += 1) {
        const pos = data.offset + frame * fmt.blockAlign + channel * 2
        const raw = readUint16LE(bytes, pos)
        const value = raw >= 0x8000 ? raw - 0x10000 : raw
        const magnitude = Math.abs(value)
        if (magnitude > peak) peak = magnitude
      }
    }
  } else if (fmt.bitDepth === 24) {
    for (let frame = 0; frame < frames; frame += 1) {
      for (let channel = 0; channel < fmt.channels; channel += 1) {
        const pos = data.offset + frame * fmt.blockAlign + channel * 3
        let value =
          (bytes[pos] ?? 0) + ((bytes[pos + 1] ?? 0) << 8) + ((bytes[pos + 2] ?? 0) << 16)
        if ((value & 0x800000) !== 0) value -= 0x1000000
        const magnitude = Math.abs(value)
        if (magnitude > peak) peak = magnitude
      }
    }
  } else {
    for (let frame = 0; frame < frames; frame += 1) {
      for (let channel = 0; channel < fmt.channels; channel += 1) {
        const pos = data.offset + frame * fmt.blockAlign + channel * 4
        let value =
          (bytes[pos] ?? 0) +
          ((bytes[pos + 1] ?? 0) << 8) +
          ((bytes[pos + 2] ?? 0) << 16) +
          ((bytes[pos + 3] ?? 0) * 0x1000000)
        if (value >= 0x80000000) value -= 0x100000000
        const magnitude = Math.abs(value)
        if (magnitude > peak) peak = magnitude
      }
    }
  }
  if (peak === 0) wavFail('silent-audio')
  const fullScale = 2 ** (fmt.bitDepth - 1)
  const peakDbfs = Math.round(20 * Math.log10(peak / fullScale) * 1000) / 1000
  return {
    format: 'pcm',
    sampleRate: AUDIO_KERNEL_SAMPLE_RATE,
    channels: fmt.channels,
    bitDepth: fmt.bitDepth,
    frames,
    dataOffset: data.offset,
    dataLength: data.length,
    peakSample: peak,
    peakDbfs,
    durationSeconds: frames / AUDIO_KERNEL_SAMPLE_RATE,
  }
}

export function decodeBase64Strict(text: string): Uint8Array {
  if (text.length === 0 || text.length % 4 !== 0 || !BASE64_PATTERN.test(text)) {
    throw new ProviderError('INVALID_MEDIA', 'invalid-base64')
  }
  const decoded = Buffer.from(text, 'base64')
  if (decoded.toString('base64') !== text) {
    throw new ProviderError('INVALID_MEDIA', 'invalid-base64')
  }
  return new Uint8Array(decoded)
}

// ---------------------------------------------------------------------------
// Ledger and stale archive
// ---------------------------------------------------------------------------

export type LedgerState = 'in-flight' | 'succeeded' | 'failed' | 'uncertain' | 'stale'

export interface LedgerSnapshot {
  schema: 'mixstudio-r3/provider-ledger/v1'
  entries: LedgerEntry[]
  knownRequestIds: string[]
}

export interface LedgerResolution {
  state: 'succeeded' | 'failed' | 'cancelled'
  note: string | null
  resolvedAt: number
}

export interface LedgerEntry {
  effectKey: string
  requestId: string
  capabilityId: string
  toolId: string
  toolVersion: string
  state: LedgerState
  attempts: number
  reason: string | null
  providerRequestId: string | null
  recordedAt: number
  resolution: LedgerResolution | null
}

const LEDGER_STATES: LedgerState[] = ['in-flight', 'succeeded', 'failed', 'uncertain', 'stale']
const LEDGER_ENTRY_KEYS = Object.keys({
  effectKey: true,
  requestId: true,
  capabilityId: true,
  toolId: true,
  toolVersion: true,
  state: true,
  attempts: true,
  reason: true,
  providerRequestId: true,
  recordedAt: true,
  resolution: true,
})

function validateLedgerSnapshotEntry(raw: unknown): LedgerEntry {
  if (!isPlainRecord(raw)) {
    throw new ProviderError('LEDGER_SNAPSHOT_INVALID', 'ledger entry must be an object')
  }
  const keys = Object.keys(raw)
  if (keys.length !== LEDGER_ENTRY_KEYS.length || keys.some((key) => !LEDGER_ENTRY_KEYS.includes(key))) {
    throw new ProviderError('LEDGER_SNAPSHOT_INVALID', 'ledger entry fields are invalid')
  }
  if (!isSha256(raw.effectKey)) {
    throw new ProviderError('LEDGER_SNAPSHOT_INVALID', 'invalid effectKey')
  }
  if (!isId(raw.requestId)) {
    throw new ProviderError('LEDGER_SNAPSHOT_INVALID', 'invalid requestId')
  }
  if (typeof raw.capabilityId !== 'string' || raw.capabilityId.length === 0) {
    throw new ProviderError('LEDGER_SNAPSHOT_INVALID', 'invalid capabilityId')
  }
  if (typeof raw.toolId !== 'string' || raw.toolId.length === 0) {
    throw new ProviderError('LEDGER_SNAPSHOT_INVALID', 'invalid toolId')
  }
  if (typeof raw.toolVersion !== 'string' || raw.toolVersion.length === 0) {
    throw new ProviderError('LEDGER_SNAPSHOT_INVALID', 'invalid toolVersion')
  }
  if (typeof raw.state !== 'string' || !LEDGER_STATES.includes(raw.state as LedgerState)) {
    throw new ProviderError('LEDGER_SNAPSHOT_INVALID', 'invalid ledger state')
  }
  if (!isSafeInt(raw.attempts, 1, MAX_SAFE_INTEGER)) {
    throw new ProviderError('LEDGER_SNAPSHOT_INVALID', 'invalid attempts')
  }
  if (raw.reason !== null && typeof raw.reason !== 'string') {
    throw new ProviderError('LEDGER_SNAPSHOT_INVALID', 'invalid reason')
  }
  if (
    raw.providerRequestId !== null &&
    (typeof raw.providerRequestId !== 'string' || raw.providerRequestId.length === 0)
  ) {
    throw new ProviderError('LEDGER_SNAPSHOT_INVALID', 'invalid providerRequestId')
  }
  if (typeof raw.recordedAt !== 'number' || !Number.isFinite(raw.recordedAt) || raw.recordedAt < 0) {
    throw new ProviderError('LEDGER_SNAPSHOT_INVALID', 'invalid recordedAt')
  }
  let resolution: LedgerResolution | null = null
  if (raw.resolution !== null) {
    if (!isPlainRecord(raw.resolution)) {
      throw new ProviderError('LEDGER_SNAPSHOT_INVALID', 'invalid resolution')
    }
    const resolutionKeys = Object.keys(raw.resolution)
    if (
      resolutionKeys.length !== 3 ||
      !hasOwn(raw.resolution, 'state') ||
      !hasOwn(raw.resolution, 'note') ||
      !hasOwn(raw.resolution, 'resolvedAt')
    ) {
      throw new ProviderError('LEDGER_SNAPSHOT_INVALID', 'resolution fields are invalid')
    }
    const resolutionState = raw.resolution.state
    if (
      resolutionState !== 'succeeded' &&
      resolutionState !== 'failed' &&
      resolutionState !== 'cancelled'
    ) {
      throw new ProviderError('LEDGER_SNAPSHOT_INVALID', 'invalid resolution state')
    }
    if (raw.resolution.note !== null && typeof raw.resolution.note !== 'string') {
      throw new ProviderError('LEDGER_SNAPSHOT_INVALID', 'invalid resolution note')
    }
    const resolvedAt = raw.resolution.resolvedAt
    if (typeof resolvedAt !== 'number' || !Number.isFinite(resolvedAt) || resolvedAt < 0) {
      throw new ProviderError('LEDGER_SNAPSHOT_INVALID', 'invalid resolution timestamp')
    }
    resolution = {
      state: resolutionState,
      note: raw.resolution.note,
      resolvedAt,
    }
  }
  return {
    effectKey: raw.effectKey,
    requestId: raw.requestId,
    capabilityId: raw.capabilityId,
    toolId: raw.toolId,
    toolVersion: raw.toolVersion,
    state: raw.state as LedgerState,
    attempts: raw.attempts,
    reason: raw.reason,
    providerRequestId: raw.providerRequestId,
    recordedAt: raw.recordedAt,
    resolution,
  }
}

export class RequestLedger {
  private readonly entries = new Map<string, LedgerEntry>()
  private readonly knownRequestIds = new Set<string>()

  begin(input: {
    effectKey: string
    requestId: string
    capabilityId: string
    toolId: string
    toolVersion: string
    now: number
  }): LedgerEntry {
    const existing = this.entries.get(input.effectKey)
    if (existing) {
      if (existing.state === 'in-flight' || existing.state === 'uncertain') {
        throw new ProviderError(
          'UNCERTAIN_NO_BLIND_RESEND',
          existing.state === 'in-flight' ? 'effect-in-flight' : 'previous-request-uncertain',
          { details: { existingRequestId: existing.requestId } },
        )
      }
      if (existing.state === 'succeeded' || existing.state === 'stale') {
        throw new ProviderError('EFFECT_ALREADY_SUCCEEDED', 'effect-already-succeeded', {
          details: { existingRequestId: existing.requestId },
        })
      }
    }
    if (this.knownRequestIds.has(input.requestId)) {
      throw new ProviderError('DUPLICATE_REQUEST_ID', 'request-id-already-used')
    }
    const entry: LedgerEntry = {
      effectKey: input.effectKey,
      requestId: input.requestId,
      capabilityId: input.capabilityId,
      toolId: input.toolId,
      toolVersion: input.toolVersion,
      state: 'in-flight',
      attempts: existing ? existing.attempts + 1 : 1,
      reason: null,
      providerRequestId: null,
      recordedAt: input.now,
      resolution: null,
    }
    this.entries.set(input.effectKey, entry)
    this.knownRequestIds.add(input.requestId)
    return entry
  }

  finish(
    requestId: string,
    state: 'succeeded' | 'failed' | 'uncertain' | 'stale',
    details: { reason?: string; providerRequestId?: string | null; recordedAt: number },
  ): LedgerEntry | null {
    const entry = this.findByRequestId(requestId)
    if (!entry) return null
    entry.state = state
    entry.reason = details.reason ?? null
    if (details.providerRequestId !== undefined) entry.providerRequestId = details.providerRequestId
    entry.recordedAt = details.recordedAt
    return entry
  }

  resolveUncertain(
    requestId: string,
    resolution: { state: 'succeeded' | 'failed' | 'cancelled'; note?: string; now?: number },
  ): LedgerEntry | null {
    if (typeof requestId !== 'string' || !isPlainRecord(resolution)) return null
    const state = resolution.state
    if (state !== 'succeeded' && state !== 'failed' && state !== 'cancelled') return null
    const note = resolution.note
    if (note !== undefined && typeof note !== 'string') return null
    const resolvedAtInput = resolution.now
    if (
      resolvedAtInput !== undefined &&
      (typeof resolvedAtInput !== 'number' || !Number.isFinite(resolvedAtInput))
    ) {
      return null
    }
    const entry = this.findByRequestId(requestId)
    if (!entry || entry.state !== 'uncertain') return null
    const resolvedAt = resolvedAtInput ?? Date.now()
    entry.resolution = {
      state,
      note: note ?? null,
      resolvedAt,
    }
    entry.state = state === 'succeeded' ? 'succeeded' : 'failed'
    entry.recordedAt = resolvedAt
    return entry
  }

  serialize(): LedgerSnapshot {
    return {
      schema: LEDGER_SNAPSHOT_SCHEMA,
      entries: this.list(),
      knownRequestIds: [...this.knownRequestIds],
    }
  }

  static restore(snapshot: unknown): RequestLedger {
    if (!isPlainRecord(snapshot)) {
      throw new ProviderError('LEDGER_SNAPSHOT_INVALID', 'snapshot must be an object')
    }
    const keys = Object.keys(snapshot)
    if (
      keys.length !== 3 ||
      snapshot.schema !== LEDGER_SNAPSHOT_SCHEMA ||
      !Array.isArray(snapshot.entries) ||
      !Array.isArray(snapshot.knownRequestIds)
    ) {
      throw new ProviderError('LEDGER_SNAPSHOT_INVALID', 'snapshot shape is invalid')
    }
    const ledger = new RequestLedger()
    for (const rawKnown of snapshot.knownRequestIds) {
      if (!isId(rawKnown)) {
        throw new ProviderError('LEDGER_SNAPSHOT_INVALID', 'knownRequestIds contains invalid request id')
      }
      if (ledger.knownRequestIds.has(rawKnown)) {
        throw new ProviderError('LEDGER_SNAPSHOT_INVALID', 'duplicate known request id')
      }
      ledger.knownRequestIds.add(rawKnown)
    }
    for (const rawEntry of snapshot.entries) {
      const entry = validateLedgerSnapshotEntry(rawEntry)
      if (ledger.entries.has(entry.effectKey)) {
        throw new ProviderError('LEDGER_SNAPSHOT_INVALID', 'duplicate effectKey in snapshot')
      }
      if (ledger.list().some((existing) => existing.requestId === entry.requestId)) {
        throw new ProviderError('LEDGER_SNAPSHOT_INVALID', 'duplicate requestId in snapshot')
      }
      if (!ledger.knownRequestIds.has(entry.requestId)) {
        throw new ProviderError('LEDGER_SNAPSHOT_INVALID', 'entry requestId missing from knownRequestIds')
      }
      ledger.entries.set(entry.effectKey, entry)
    }
    return ledger
  }

  get(effectKey: string): LedgerEntry | null {
    return this.entries.get(effectKey) ?? null
  }

  list(): LedgerEntry[] {
    return [...this.entries.values()].map((entry) => ({
      ...entry,
      resolution: entry.resolution === null ? null : { ...entry.resolution },
    }))
  }

  private findByRequestId(requestId: string): LedgerEntry | null {
    for (const entry of this.entries.values()) {
      if (entry.requestId === requestId) return entry
    }
    return null
  }
}

export type StaleReason = 'late-after-timeout' | 'late-after-cancel' | 'superseded'

export type StaleOutput =
  | {
      kind: 'bytes'
      mediaType: string
      bytes: Uint8Array
      byteLength: number
      digest: string
    }
  | {
      kind: 'value'
      digest: string
      value: unknown
    }

export interface StaleEntry {
  requestId: string
  providerRequestId: string | null
  capabilityId: string
  toolId: string
  toolVersion: string
  reason: StaleReason
  httpStatus: number | null
  bodyDigest: string | null
  bodyLength: number | null
  receipt: ProviderReceipt | null
  archivedAt: number
  adoptable: false
  output: StaleOutput
}

function cloneStaleOutput(output: StaleOutput): StaleOutput {
  if (output.kind === 'bytes') {
    return { ...output, bytes: new Uint8Array(output.bytes) }
  }
  let cloned: unknown
  try {
    cloned = structuredClone(output.value)
  } catch {
    cloned = output.value
  }
  return { ...output, value: cloned }
}

function cloneStaleEntry(entry: StaleEntry): StaleEntry {
  return {
    ...entry,
    receipt: entry.receipt === null ? null : { ...entry.receipt },
    output: cloneStaleOutput(entry.output),
  }
}

export class StaleArchive {
  private readonly entries: StaleEntry[] = []

  archive(entry: StaleEntry): void {
    this.entries.push(cloneStaleEntry(entry))
  }

  list(): StaleEntry[] {
    return this.entries.map((entry) => cloneStaleEntry(entry))
  }

  get(requestId: string): StaleEntry | null {
    const found = this.entries.find((entry) => entry.requestId === requestId)
    return found === undefined ? null : cloneStaleEntry(found)
  }

  retrieve(requestId: string): StaleOutput | null {
    const entry = this.get(requestId)
    return entry === null ? null : entry.output
  }
}

export function assertStaleNotAdoptable(entry: StaleEntry | null): never {
  if (entry === null) {
    throw new ProviderError('INVALID_REQUEST', 'stale candidate not found')
  }
  throw new ProviderError(
    'STALE_NOT_ADOPTABLE',
    `stale candidate ${entry.requestId} is archived as ${entry.reason} and cannot be adopted`,
  )
}

export interface EffectKeyInput {
  projectId: string
  taskId: string
  capabilityId: string
  inputDigest: string
  toolVersion: string
  model: string
  endpoint: string
  attemptIntent: string
}

export function computeEffectKey(input: EffectKeyInput): string {
  return sha256Hex(
    canonicalJson({
      projectId: input.projectId,
      taskId: input.taskId,
      capabilityId: input.capabilityId,
      inputDigest: input.inputDigest,
      toolVersion: input.toolVersion,
      model: input.model,
      endpoint: input.endpoint,
      attemptIntent: input.attemptIntent,
    }),
  )
}

// ---------------------------------------------------------------------------
// Transport
// ---------------------------------------------------------------------------

export interface ProviderHttpRequest {
  url: string
  method: 'POST'
  headers: Record<string, string>
  body: Uint8Array
  capabilityId: string
  requestId: string
  signal: AbortSignal
}

export interface ProviderHttpResponse {
  status: number
  headers: Record<string, string>
  body: Uint8Array
}

export interface FixtureManifestMarker {
  readonly fixture: true
  readonly realEvidence: false
  readonly label: string
}

export interface ProviderTransport {
  readonly kind: 'http' | 'fixture'
  readonly fixtureManifest?: FixtureManifestMarker
  send(request: ProviderHttpRequest): Promise<ProviderHttpResponse>
}

export function responseLimitFor(capabilityId: string): number {
  return capabilityId === 'llm.plan' ? MAX_LLM_RESPONSE_BYTES : MAX_MEDIA_BYTES
}

export interface FetchTransportOptions {
  fetchImpl?: typeof fetch
  maxResponseBytes?: number
}

async function readLimitedResponseBody(response: Response, limit: number): Promise<Uint8Array> {
  if (response.body === null) return new Uint8Array(0)
  const reader = response.body.getReader()
  const chunks: Uint8Array[] = []
  let total = 0
  try {
    for (;;) {
      const { done, value } = await reader.read()
      if (done) break
      if (value !== undefined && value.byteLength > 0) {
        total += value.byteLength
        if (total > limit) {
          try {
            await reader.cancel()
          } catch {
            // ignore cancellation failure while failing closed
          }
          throw new ProviderError('RESPONSE_TOO_LARGE', 'response-too-large', {
            details: { status: response.status },
          })
        }
        chunks.push(value)
      }
    }
  } finally {
    try {
      reader.releaseLock()
    } catch {
      // locked reader already released/cancelled
    }
  }
  const out = new Uint8Array(total)
  let offset = 0
  for (const chunk of chunks) {
    out.set(chunk, offset)
    offset += chunk.byteLength
  }
  return out
}

export function createFetchTransport(options: FetchTransportOptions = {}): ProviderTransport {
  const fetchImpl: typeof fetch =
    options.fetchImpl ?? ((input, init) => fetch(input, init))
  return {
    kind: 'http',
    async send(request: ProviderHttpRequest): Promise<ProviderHttpResponse> {
      let response: Response
      try {
        response = await fetchImpl(request.url, {
          method: request.method,
          headers: request.headers,
          body: request.body,
          signal: request.signal,
          redirect: 'manual',
        })
      } catch (error) {
        if (request.signal.aborted) {
          throw new DOMException('aborted', 'AbortError')
        }
        if (isProviderError(error)) throw error
        const name = error instanceof Error ? error.name : 'Error'
        throw new ProviderError('NETWORK_ERROR', `fetch failed (${name})`)
      }
      const headers: Record<string, string> = {}
      response.headers.forEach((value, key) => {
        headers[key.toLowerCase()] = value
      })
      if (response.status >= 300 && response.status < 400) {
        try {
          await response.body?.cancel()
        } catch {
          // ignore
        }
        return { status: response.status, headers, body: new Uint8Array(0) }
      }
      const limit =
        options.maxResponseBytes !== undefined &&
        isSafeInt(options.maxResponseBytes, 1, MAX_SAFE_INTEGER)
          ? options.maxResponseBytes
          : responseLimitFor(request.capabilityId)
      const declaredLength = response.headers.get('content-length')
      if (declaredLength !== null && /^\d+$/u.test(declaredLength.trim())) {
        const declared = Number(declaredLength.trim())
        if (Number.isFinite(declared) && declared > limit) {
          try {
            await response.body?.cancel()
          } catch {
            // ignore
          }
          throw new ProviderError('RESPONSE_TOO_LARGE', 'response-too-large', {
            details: { status: response.status },
          })
        }
      }
      let body: Uint8Array
      try {
        body = await readLimitedResponseBody(response, limit)
      } catch (error) {
        if (isProviderError(error) || request.signal.aborted) throw error
        const name = error instanceof Error ? error.name : 'Error'
        throw new ProviderError('NETWORK_ERROR', `response body failed (${name})`)
      }
      return { status: response.status, headers, body }
    },
  }
}

function validateFixtureTransport(transport: ProviderTransport): void {
  const marker = transport.fixtureManifest as unknown
  if (
    transport.kind !== 'fixture' ||
    !isPlainRecord(marker) ||
    marker.fixture !== true ||
    marker.realEvidence !== false ||
    typeof marker.label !== 'string' ||
    marker.label.length === 0
  ) {
    throw new ProviderError(
      'FIXTURE_TRANSPORT_REQUIRED',
      'fixture mode requires a transport explicitly marked fixture:true and realEvidence:false',
    )
  }
}

// ---------------------------------------------------------------------------
// HTTP request builders
// ---------------------------------------------------------------------------

export interface LlmMessage {
  role: 'system' | 'user' | 'assistant'
  content: string
}

export interface BuiltHttpRequest {
  url: string
  method: 'POST'
  headers: Record<string, string>
  body: Uint8Array
}

function baseHeaders(
  capabilityId: string,
  requestId: string,
  apiKey: string,
  accept: string,
): Record<string, string> {
  return {
    'content-type': 'application/json',
    accept,
    'x-mixstudio-request-id': requestId,
    'idempotency-key': requestId,
    'x-mixstudio-capability': capabilityId,
    ...(apiKey.length > 0 ? { authorization: `Bearer ${apiKey}` } : {}),
  }
}

export function buildLlmHttpRequest(input: {
  endpoint: LlmEndpointConfig
  requestId: string
  messages: LlmMessage[]
  maxOutputTokens?: number
}): BuiltHttpRequest {
  if (!isId(input.requestId)) throw new ProviderError('CONFIG_INVALID', 'invalid request id')
  const url = resolveEndpointUrl(input.endpoint, 'chat/completions')
  const maxTokens = input.maxOutputTokens ?? input.endpoint.maxOutputTokens ?? 2048
  if (!isSafeInt(maxTokens, 1, 100000)) {
    throw new ProviderError('CONFIG_INVALID', 'maxOutputTokens must be a positive safe integer')
  }
  const body = {
    model: input.endpoint.model,
    messages: input.messages,
    temperature: 0,
    response_format: { type: 'json_object' },
    max_tokens: maxTokens,
  }
  return {
    url,
    method: 'POST',
    headers: baseHeaders('llm.plan', input.requestId, input.endpoint.apiKey, 'application/json'),
    body: utf8Bytes(JSON.stringify(body)),
  }
}

export function buildShotHttpRequest(input: {
  endpoint: ImageEndpointConfig
  requestId: string
  prompt: string
  width: number
  height: number
}): BuiltHttpRequest {
  if (!isId(input.requestId)) throw new ProviderError('CONFIG_INVALID', 'invalid request id')
  const url = resolveEndpointUrl(input.endpoint, 'images/generations')
  const body = {
    model: input.endpoint.model,
    prompt: input.prompt,
    size: `${input.width}x${input.height}`,
    n: 1,
    response_format: 'b64_json',
  }
  return {
    url,
    method: 'POST',
    headers: baseHeaders('image.shot', input.requestId, input.endpoint.apiKey, 'application/json'),
    body: utf8Bytes(JSON.stringify(body)),
  }
}

export function buildTtsHttpRequest(input: {
  endpoint: TtsEndpointConfig
  requestId: string
  text: string
  voice?: string
}): BuiltHttpRequest {
  if (!isId(input.requestId)) throw new ProviderError('CONFIG_INVALID', 'invalid request id')
  const url = resolveEndpointUrl(input.endpoint, 'audio/speech')
  const voice = input.voice ?? input.endpoint.voice
  if (typeof voice !== 'string' || voice.length === 0) {
    throw new ProviderError('CONFIG_INVALID', 'tts voice is required')
  }
  const body = {
    model: input.endpoint.model,
    input: input.text,
    voice,
    response_format: 'wav',
    speed: 1,
  }
  return {
    url,
    method: 'POST',
    headers: baseHeaders('audio.tts', input.requestId, input.endpoint.apiKey, 'audio/wav'),
    body: utf8Bytes(JSON.stringify(body)),
  }
}

// ---------------------------------------------------------------------------
// Prompt minimization and system prompt
// ---------------------------------------------------------------------------

const PLAN_SYSTEM_PROMPT = [
  'You are the MixStudio R3 structured planning model.',
  'Return ONLY one JSON object, no markdown fences, matching this exact schema:',
  '{"schemaVersion":"1","tasks":[...],"edges":[...],"placements":[...],"assumptions":[...],"alternatives":[...]}.',
  'tasks[] fields: id, definitionId, version, capabilityId, effect, targets, inputs, checks.',
  'edges[] fields: from, to, kind, hard, optional field, optional span. kind is dependsOn or one of produces, uses, references, checks, places.',
  'placements[] fields: id, trackId, span{start,end}, sourceIn, role, intent, constraints, references, transforms, locked.',
  'Rules: use only listed capabilities with their matching effect; reference only known sourceRefs;',
  'stay within the project spec duration and frame boundaries; never modify locked targets without unlockAuthorization;',
  'every provider task must have at least one source input; respect task and clip budgets; avoid duplicate IDs, dangling edges and dependency cycles;',
  'unknown fields are rejected. If a correction request lists validation errors, fix all of them.',
].join(' ')

export function minimizePlanProjection(
  request: PlanRequest,
  capabilities: Record<string, TaskEffect>,
): Record<string, unknown> {
  const capabilityList = Object.entries(capabilities)
    .map(([capabilityId, effect]) => ({ capabilityId, effect }))
    .sort((left, right) =>
      left.capabilityId < right.capabilityId ? -1 : left.capabilityId > right.capabilityId ? 1 : 0,
    )
  const budget = request.budget
  const projectionBudget: Record<string, unknown> = {
    maxTasks: budget.maxTasks,
    maxClips: budget.maxClips,
  }
  if (budget.maxOutputTokens !== undefined) projectionBudget.maxOutputTokens = budget.maxOutputTokens
  if (budget.maxCostMinorUnits !== undefined) projectionBudget.maxCostMinorUnits = budget.maxCostMinorUnits
  const lockedTargets =
    request.lockedTargets === undefined ? undefined : [...request.lockedTargets].sort()
  const unlockAuthorization =
    request.unlockAuthorization === undefined
      ? undefined
      : [...request.unlockAuthorization].sort()
  return {
    schemaVersion: '1',
    projectId: request.project.id,
    mode: request.project.mode,
    spec: request.project.spec,
    brief: request.project.brief,
    requirement: request.requirement,
    planRev: request.planRev,
    sourceRefs: request.project.sourceRefs.map((ref) => ({
      resourceId: ref.resourceId,
      versionId: ref.versionId,
      digest: ref.digest,
    })),
    capabilities: capabilityList,
    budget: projectionBudget,
    ...(lockedTargets === undefined ? {} : { lockedTargets }),
    ...(unlockAuthorization === undefined ? {} : { unlockAuthorization }),
    ...(request.currentPlanDigest === undefined
      ? {}
      : { currentPlanDigest: request.currentPlanDigest }),
  }
}

function buildPlanMessages(projection: Record<string, unknown>): LlmMessage[] {
  return [
    { role: 'system', content: PLAN_SYSTEM_PROMPT },
    { role: 'user', content: canonicalJson(projection) },
  ]
}

function buildRepairMessages(
  baseMessages: LlmMessage[],
  invalidContent: string,
  issues: ValidationIssue[],
): LlmMessage[] {
  const listed = issues
    .slice(0, 12)
    .map((item) => `${item.path}: ${item.code}/${item.detail}`)
    .join('; ')
  return [
    ...baseMessages,
    { role: 'assistant', content: clampString(invalidContent, 8000) },
    {
      role: 'user',
      content: `Your previous proposal failed validation with these errors: ${listed}. Return a corrected strict JSON proposal only; do not add any text outside the JSON object.`,
    },
  ]
}

// ---------------------------------------------------------------------------
// Request types and validation
// ---------------------------------------------------------------------------

export interface PlanRequest {
  project: {
    id: string
    mode: 'audio-visual' | 'audio'
    spec: ProjectSpec
    brief: string
    sourceRefs: Ref[]
  }
  requirement: string
  planRev: number
  budget: PlanBudget
  lockedTargets?: string[]
  unlockAuthorization?: string[]
  currentPlanDigest?: string
  effectKey?: string
  attemptIntent?: string
  requestId?: string
  timeoutMs?: number
  signal?: AbortSignal
  stillCurrent?: () => boolean
}

export interface ShotRequest {
  projectId: string
  taskId: string
  clipId: string
  prompt: string
  width: number
  height: number
  sourceRefs: Ref[]
  effectKey?: string
  attemptIntent?: string
  requestId?: string
  timeoutMs?: number
  signal?: AbortSignal
  stillCurrent?: () => boolean
}

export interface TtsRequest {
  projectId: string
  taskId: string
  clipId?: string
  text: string
  voice?: string
  sampleRate?: number
  channels?: 1 | 2
  sourceRefs: Ref[]
  effectKey?: string
  attemptIntent?: string
  requestId?: string
  timeoutMs?: number
  signal?: AbortSignal
  stillCurrent?: () => boolean
}

export interface PlanProposalValue {
  proposal: PlanProposal
  plan: Plan
  planDigest: string
  projectionDigest: string
}

export interface ShotValue {
  mediaType: 'image/png'
  bytes: Uint8Array
  digest: string
  byteLength: number
  width: number
  height: number
  clipId: string
  sourceRefs: Ref[]
  decode: DecodedPng
  providerRequestId: string | null
}

export interface AudioKernelCanonicalSpec {
  sample_rate: 48000
  sample_format: 'pcm_s24le'
  decoder: 'ffmpeg'
  preserve_channels: true
  version: 'canonical_v1'
}

export const AUDIO_KERNEL_CANONICAL_SPEC: AudioKernelCanonicalSpec = Object.freeze({
  sample_rate: 48000,
  sample_format: 'pcm_s24le',
  decoder: 'ffmpeg',
  preserve_channels: true,
  version: 'canonical_v1',
})

export interface AudioKernelTtsContract {
  canonicalSpec: AudioKernelCanonicalSpec
  canonicalized: false
  adapterGap: 'B05'
}

export interface TtsValue {
  mediaType: 'audio/wav'
  bytes: Uint8Array
  digest: string
  byteLength: number
  sampleRate: 48000
  channels: 1 | 2
  bitDepth: 16 | 24 | 32
  frames: number
  durationTicks: number
  durationSeconds: number
  peakSample: number
  peakDbfs: number
  audioKernel: AudioKernelTtsContract
  text: string
  voice: string
  sourceRefs: Ref[]
  clipId: string | null
}

function validateCommonRequestOptions(record: Record<string, unknown>): string | null {
  if (record.attemptIntent !== undefined && !isId(record.attemptIntent)) return 'invalid attemptIntent'
  if (record.effectKey !== undefined && !isSha256(record.effectKey)) return 'invalid effectKey'
  if (record.requestId !== undefined && !isId(record.requestId)) return 'invalid requestId'
  if (record.timeoutMs !== undefined && !isSafeInt(record.timeoutMs, 1, 600000)) return 'invalid timeoutMs'
  if (record.signal !== undefined) {
    const signal = record.signal as { aborted?: unknown; addEventListener?: unknown }
    if (
      typeof signal !== 'object' ||
      signal === null ||
      typeof signal.aborted !== 'boolean' ||
      typeof signal.addEventListener !== 'function'
    ) {
      return 'invalid signal'
    }
  }
  if (record.stillCurrent !== undefined && typeof record.stillCurrent !== 'function') {
    return 'invalid stillCurrent'
  }
  return null
}

function validateSourceRefs(value: unknown, requireNonEmpty: boolean): string | null {
  if (!Array.isArray(value)) return 'sourceRefs must be an array'
  if (requireNonEmpty && value.length === 0) return 'unsourced-generated-media'
  if (value.length > 256) return 'too many sourceRefs'
  for (const item of value) {
    if (!validateRef(item).ok) return 'invalid sourceRef'
  }
  return null
}

function validatePlanRequest(request: unknown): string | null {
  if (!isPlainRecord(request)) return 'request must be an object'
  const common = validateCommonRequestOptions(request)
  if (common !== null) return common
  const project = request.project
  if (!isPlainRecord(project)) return 'project must be an object'
  if (!isId(project.id)) return 'invalid project id'
  if (project.mode !== 'audio-visual' && project.mode !== 'audio') return 'invalid project mode'
  if (!validateProjectSpec(project.spec).ok) return 'invalid project spec'
  const spec = project.spec as ProjectSpec
  if (spec.mode !== project.mode) return 'project mode mismatch'
  if (typeof project.brief !== 'string') return 'invalid brief'
  if (project.brief.length > MAX_PLAN_BRIEF_LENGTH) return 'brief-too-long'
  const refsError = validateSourceRefs(project.sourceRefs, false)
  if (refsError !== null) return refsError
  if (typeof request.requirement !== 'string' || request.requirement.length === 0) {
    return 'invalid requirement'
  }
  if (request.requirement.length > MAX_PLAN_REQUIREMENT_LENGTH) return 'requirement-too-long'
  if (!isSafeInt(request.planRev, 1, MAX_SAFE_INTEGER)) return 'invalid planRev'
  const budget = request.budget
  if (!isPlainRecord(budget)) return 'invalid budget'
  if (!isSafeInt(budget.maxTasks, 0, MAX_SAFE_INTEGER)) return 'invalid budget.maxTasks'
  if (!isSafeInt(budget.maxClips, 0, MAX_SAFE_INTEGER)) return 'invalid budget.maxClips'
  if (budget.maxOutputTokens !== undefined && !isSafeInt(budget.maxOutputTokens, 1, 100000)) {
    return 'invalid budget.maxOutputTokens'
  }
  if (budget.maxCostMinorUnits !== undefined && !isSafeInt(budget.maxCostMinorUnits, 0, MAX_SAFE_INTEGER)) {
    return 'invalid budget.maxCostMinorUnits'
  }
  if (request.currentPlanDigest !== undefined && !isSha256(request.currentPlanDigest)) {
    return 'invalid currentPlanDigest'
  }
  if (request.lockedTargets !== undefined && !isUniqueIdArray(request.lockedTargets)) {
    return 'invalid lockedTargets'
  }
  if (request.unlockAuthorization !== undefined && !isUniqueIdArray(request.unlockAuthorization)) {
    return 'invalid unlockAuthorization'
  }
  return null
}

function validateShotRequest(request: unknown): string | null {
  if (!isPlainRecord(request)) return 'request must be an object'
  const common = validateCommonRequestOptions(request)
  if (common !== null) return common
  if (!isId(request.projectId)) return 'invalid projectId'
  if (!isId(request.taskId)) return 'invalid taskId'
  if (!isId(request.clipId)) return 'invalid clipId'
  if (typeof request.prompt !== 'string' || request.prompt.length === 0 || request.prompt.length > 8000) {
    return 'invalid prompt'
  }
  if (!isSafeInt(request.width, 1, MAX_SAFE_INTEGER)) return 'invalid width'
  if (!isSafeInt(request.height, 1, MAX_SAFE_INTEGER)) return 'invalid height'
  if (request.width > MAX_PNG_DIMENSION || request.height > MAX_PNG_DIMENSION) {
    return 'oversized-shot-request'
  }
  if (request.height * (1 + request.width * 4) > MAX_PNG_RAW_BYTES) {
    return 'oversized-shot-request'
  }
  return validateSourceRefs(request.sourceRefs, true)
}

function validateTtsRequest(request: unknown): string | null {
  if (!isPlainRecord(request)) return 'request must be an object'
  const common = validateCommonRequestOptions(request)
  if (common !== null) return common
  if (!isId(request.projectId)) return 'invalid projectId'
  if (!isId(request.taskId)) return 'invalid taskId'
  if (request.clipId !== undefined && !isId(request.clipId)) return 'invalid clipId'
  if (typeof request.text !== 'string' || request.text.length === 0 || request.text.length > 8000) {
    return 'invalid text'
  }
  if (request.voice !== undefined && (typeof request.voice !== 'string' || request.voice.length === 0 || request.voice.length > 80)) {
    return 'invalid voice'
  }
  if (request.sampleRate !== undefined && request.sampleRate !== AUDIO_KERNEL_SAMPLE_RATE) {
    return 'unsupported-sample-rate'
  }
  if (request.channels !== undefined && request.channels !== 1 && request.channels !== 2) {
    return 'invalid channels'
  }
  return validateSourceRefs(request.sourceRefs, true)
}

// ---------------------------------------------------------------------------
// Response envelope parsing and receipts
// ---------------------------------------------------------------------------

interface ParsedLlmEnvelope {
  content: string
  usage: TokenUsage
  providerRequestId: string | null
  model: string
}

function parseLlmEnvelope(
  bytes: Uint8Array,
  endpointModel: string,
  headerRequestId: string | null,
): ParsedLlmEnvelope {
  const text = decodeUtf8Strict(bytes)
  if (findDuplicateJsonKey(text) !== null) {
    throw new ProviderError('INVALID_RESPONSE', 'duplicate-key')
  }
  const parsed = parseContractJson(text)
  if (!parsed.ok) {
    const detail = parsed.errors[0]?.detail ?? 'invalid-json'
    throw new ProviderError('INVALID_RESPONSE', `invalid-json-envelope:${detail}`)
  }
  if (!isPlainRecord(parsed.value)) throw new ProviderError('INVALID_RESPONSE', 'expected-object-envelope')
  const root = parsed.value
  const choices = root.choices
  if (!Array.isArray(choices) || choices.length === 0) {
    throw new ProviderError('INVALID_RESPONSE', 'missing-choices')
  }
  const first = choices[0]
  if (!isPlainRecord(first)) throw new ProviderError('INVALID_RESPONSE', 'invalid-choice')
  if (typeof first.finish_reason !== 'string') {
    throw new ProviderError('INVALID_RESPONSE', 'missing-finish-reason')
  }
  if (first.finish_reason === 'length') throw new ProviderError('INVALID_RESPONSE', 'truncated')
  if (first.finish_reason !== 'stop') {
    throw new ProviderError('INVALID_RESPONSE', 'unexpected-finish-reason')
  }
  const message = first.message
  if (!isPlainRecord(message)) throw new ProviderError('INVALID_RESPONSE', 'missing-message')
  if (message.tool_calls !== undefined || message.function_call !== undefined) {
    throw new ProviderError('INVALID_RESPONSE', 'unexpected-tool-call')
  }
  if (typeof message.refusal === 'string' && message.refusal.length > 0) {
    throw new ProviderError('INVALID_RESPONSE', 'refusal')
  }
  if (typeof message.content !== 'string') {
    throw new ProviderError('INVALID_RESPONSE', 'missing-content')
  }
  const usageRaw = root.usage
  if (!isPlainRecord(usageRaw)) throw new ProviderError('INVALID_RESPONSE', 'missing-usage')
  const prompt = readUsageToken(usageRaw.prompt_tokens)
  const completion = readUsageToken(usageRaw.completion_tokens)
  const total = readUsageToken(usageRaw.total_tokens)
  if (prompt === null || completion === null || total === null || total !== prompt + completion) {
    throw new ProviderError('INVALID_RESPONSE', 'invalid-usage')
  }
  const bodyId = typeof root.id === 'string' && root.id.length > 0 ? root.id : null
  const model = typeof root.model === 'string' && root.model.length > 0 ? root.model : endpointModel
  return {
    content: message.content,
    usage: { inputTokens: prompt, outputTokens: completion, totalTokens: total },
    providerRequestId: bodyId ?? headerRequestId,
    model,
  }
}

function readUsageToken(value: unknown): number | null {
  if (value instanceof ParsedJsonFloat) return null
  if (typeof value !== 'number' || !Number.isSafeInteger(value) || value < 0) return null
  return value
}

interface ParsedImageEnvelope {
  bytes: Uint8Array
  providerRequestId: string | null
  model: string
}

function parseImageEnvelope(
  response: ProviderHttpResponse,
  endpointModel: string,
  headerRequestId: string | null,
): ParsedImageEnvelope {
  if (response.body.length > MAX_MEDIA_BYTES) {
    throw new ProviderError('INVALID_MEDIA', 'media-too-large')
  }
  const text = decodeUtf8Strict(response.body)
  if (findDuplicateJsonKey(text) !== null) {
    throw new ProviderError('INVALID_RESPONSE', 'duplicate-key')
  }
  const parsed = parseContractJson(text)
  if (!parsed.ok) throw new ProviderError('INVALID_RESPONSE', 'invalid-json-envelope')
  if (!isPlainRecord(parsed.value)) throw new ProviderError('INVALID_RESPONSE', 'expected-object-envelope')
  const data = parsed.value.data
  if (!Array.isArray(data) || data.length !== 1) {
    throw new ProviderError('INVALID_RESPONSE', 'missing-image-data')
  }
  const item = data[0]
  if (!isPlainRecord(item)) throw new ProviderError('INVALID_RESPONSE', 'invalid-image-item')
  if (item.b64_json !== undefined) {
    if (typeof item.b64_json !== 'string' || item.b64_json.length === 0) {
      throw new ProviderError('INVALID_MEDIA', 'invalid-base64')
    }
    const bytes = decodeBase64Strict(item.b64_json)
    if (bytes.length === 0) throw new ProviderError('INVALID_MEDIA', 'invalid-base64')
    const bodyId = typeof parsed.value.id === 'string' && parsed.value.id.length > 0 ? parsed.value.id : null
    const model = typeof parsed.value.model === 'string' && parsed.value.model.length > 0
      ? parsed.value.model
      : endpointModel
    return { bytes, providerRequestId: bodyId ?? headerRequestId, model }
  }
  if (item.url !== undefined) {
    throw new ProviderError('INVALID_RESPONSE', 'url-not-allowed')
  }
  throw new ProviderError('INVALID_RESPONSE', 'missing-image-data')
}

function buildReceipt(params: {
  requestId: string
  capabilityId: string
  response: ProviderHttpResponse
  sentAt: number
  receivedAt: number
  model: string | null
  providerRequestId?: string | null
}): ProviderReceipt {
  const headerId = headerValue(params.response.headers, 'x-request-id')
  return {
    requestId: params.requestId,
    providerRequestId: params.providerRequestId ?? headerId,
    capabilityId: params.capabilityId,
    httpStatus: params.response.status,
    model: params.model,
    sentAt: params.sentAt,
    receivedAt: params.receivedAt,
    latencyMs: Math.max(0, params.receivedAt - params.sentAt),
  }
}

function archiveStaleResponse(params: {
  staleArchive: StaleArchive
  requestId: string
  capabilityId: string
  toolId: string
  toolVersion: string
  reason: StaleReason
  response: ProviderHttpResponse
  receipt: ProviderReceipt
  archivedAt: number
  output: StaleOutput
}): void {
  params.staleArchive.archive({
    requestId: params.requestId,
    providerRequestId: params.receipt.providerRequestId,
    capabilityId: params.capabilityId,
    toolId: params.toolId,
    toolVersion: params.toolVersion,
    reason: params.reason,
    httpStatus: params.response.status,
    bodyDigest: sha256Hex(params.response.body),
    bodyLength: params.response.body.length,
    receipt: { ...params.receipt },
    archivedAt: params.archivedAt,
    adoptable: false,
    output: params.output,
  })
}

function bytesStaleOutput(capabilityId: string, response: ProviderHttpResponse): StaleOutput {
  const contentType = headerValue(response.headers, 'content-type')
  const mediaType =
    contentType?.split(';')[0]?.trim() ||
    (capabilityId === 'llm.plan' ? 'application/json' : 'application/octet-stream')
  const bytes = new Uint8Array(response.body)
  return {
    kind: 'bytes',
    mediaType,
    bytes,
    byteLength: bytes.length,
    digest: sha256Hex(bytes),
  }
}

// ---------------------------------------------------------------------------
// Sending with timeout, cancellation and late-response archival
// ---------------------------------------------------------------------------

type SendResult =
  | { kind: 'response'; response: ProviderHttpResponse; sentAt: number; receivedAt: number }
  | { kind: 'aborted'; by: 'timeout' | 'caller'; dispatched: boolean; sentAt: number; settledAt: number }
  | { kind: 'network-error'; errorName: string; sentAt: number; settledAt: number }
  | {
      kind: 'definite-error'
      code: ProviderFailureCode
      message: string
      httpStatus: number | null
      sentAt: number
      settledAt: number
    }

async function sendAttempt(params: {
  transport: ProviderTransport
  built: BuiltHttpRequest
  capabilityId: string
  requestId: string
  timeoutMs: number
  callerSignal: AbortSignal | undefined
  toolId: string
  toolVersion: string
  model: string
  now: () => number
  staleArchive: StaleArchive
}): Promise<SendResult> {
  const controller = new AbortController()
  const sentAt = params.now()
  return await new Promise<SendResult>((resolve) => {
    let done = false
    let timedOut = false
    let callerAborted = false
    let dispatched = false
    let timer: ReturnType<typeof setTimeout> | null = null
    const onCallerAbort = (): void => {
      callerAborted = true
      controller.abort()
      finish({ kind: 'aborted', by: 'caller', dispatched, sentAt, settledAt: params.now() })
    }
    const cleanup = (): void => {
      if (timer !== null) {
        clearTimeout(timer)
        timer = null
      }
      params.callerSignal?.removeEventListener('abort', onCallerAbort)
    }
    const finish = (result: SendResult): void => {
      if (done) return
      done = true
      cleanup()
      resolve(result)
    }
    const archiveLate = (late: ProviderHttpResponse): void => {
      const receivedAt = params.now()
      const receipt = buildReceipt({
        requestId: params.requestId,
        capabilityId: params.capabilityId,
        response: late,
        sentAt,
        receivedAt,
        model: params.model,
      })
      archiveStaleResponse({
        staleArchive: params.staleArchive,
        requestId: params.requestId,
        capabilityId: params.capabilityId,
        toolId: params.toolId,
        toolVersion: params.toolVersion,
        reason: callerAborted ? 'late-after-cancel' : 'late-after-timeout',
        response: late,
        receipt,
        archivedAt: receivedAt,
        output: bytesStaleOutput(params.capabilityId, late),
      })
    }
    params.callerSignal?.addEventListener('abort', onCallerAbort, { once: true })
    if (params.callerSignal?.aborted === true) {
      onCallerAbort()
      return
    }
    timer = setTimeout(() => {
      timedOut = true
      controller.abort()
      finish({ kind: 'aborted', by: 'timeout', dispatched, sentAt, settledAt: params.now() })
    }, params.timeoutMs)
    let pending: Promise<ProviderHttpResponse>
    try {
      dispatched = true
      pending = params.transport.send({
        ...params.built,
        capabilityId: params.capabilityId,
        requestId: params.requestId,
        signal: controller.signal,
      })
    } catch (error) {
      if (timedOut || callerAborted) {
        finish({ kind: 'aborted', by: timedOut ? 'timeout' : 'caller', dispatched, sentAt, settledAt: params.now() })
      } else if (isProviderError(error) && error.code === 'RESPONSE_TOO_LARGE') {
        const httpStatus =
          isPlainRecord(error.details) && typeof error.details.status === 'number'
            ? error.details.status
            : null
        finish({
          kind: 'definite-error',
          code: 'INVALID_RESPONSE',
          message: 'response-too-large',
          httpStatus,
          sentAt,
          settledAt: params.now(),
        })
      } else {
        finish({ kind: 'network-error', errorName: error instanceof Error ? error.name : 'Error', sentAt, settledAt: params.now() })
      }
      return
    }
    pending.then(
      (response) => {
        if (done) {
          archiveLate(response)
          return
        }
        finish({ kind: 'response', response, sentAt, receivedAt: params.now() })
      },
      (error: unknown) => {
        if (done) return
        if (timedOut || callerAborted) {
          finish({ kind: 'aborted', by: timedOut ? 'timeout' : 'caller', dispatched, sentAt, settledAt: params.now() })
          return
        }
        if (isProviderError(error) && error.code === 'RESPONSE_TOO_LARGE') {
          const httpStatus =
            isPlainRecord(error.details) && typeof error.details.status === 'number'
              ? error.details.status
              : null
          finish({
            kind: 'definite-error',
            code: 'INVALID_RESPONSE',
            message: 'response-too-large',
            httpStatus,
            sentAt,
            settledAt: params.now(),
          })
          return
        }
        finish({
          kind: 'network-error',
          errorName: error instanceof Error ? error.name : 'UnknownError',
          sentAt,
          settledAt: params.now(),
        })
      },
    )
  })
}

// ---------------------------------------------------------------------------
// Cost helpers
// ---------------------------------------------------------------------------

function llmUsage(inputTokens: number, outputTokens: number, pricing: LlmPricing | undefined): UsageRecord {
  const tokens: TokenUsage = {
    inputTokens,
    outputTokens,
    totalTokens: inputTokens + outputTokens,
  }
  if (pricing !== undefined) {
    if (!isValidLlmPricing(pricing)) {
      return { tokens, cost: { kind: 'unknown', reason: 'invalid-pricing' } }
    }
    const total =
      (BigInt(inputTokens) * BigInt(pricing.inputMinorUnitsPerMillionTokens) +
        BigInt(outputTokens) * BigInt(pricing.outputMinorUnitsPerMillionTokens) +
        999_999n) /
      1_000_000n
    if (total <= BigInt(MAX_SAFE_INTEGER)) {
      return {
        tokens,
        cost: {
          kind: 'known',
          currency: pricing.currency,
          minorUnits: Number(total),
          basis: 'configured-token-pricing',
        },
      }
    }
    return { tokens, cost: { kind: 'unknown', reason: 'pricing-overflow' } }
  }
  return { tokens, cost: { kind: 'unknown', reason: 'no-pricing-configured' } }
}

function imageUsage(pricing: ImagePricing | undefined): UsageRecord {
  if (pricing !== undefined) {
    if (!isValidImagePricing(pricing)) {
      return { images: 1, cost: { kind: 'unknown', reason: 'invalid-pricing' } }
    }
    return {
      images: 1,
      cost: {
        kind: 'known',
        currency: pricing.currency,
        minorUnits: pricing.perImageMinorUnits,
        basis: 'configured-image-pricing',
      },
    }
  }
  return { images: 1, cost: { kind: 'unknown', reason: 'no-pricing-configured' } }
}

function ttsUsage(
  text: string,
  decoded: DecodedWav,
  pricing: TtsPricing | undefined,
): UsageRecord {
  const audio: AudioUsage = {
    frames: decoded.frames,
    sampleRate: AUDIO_KERNEL_SAMPLE_RATE,
    channels: decoded.channels,
    seconds: decoded.durationSeconds,
  }
  if (pricing !== undefined) {
    if (!isValidTtsPricing(pricing)) {
      return { audio, cost: { kind: 'unknown', reason: 'invalid-pricing' } }
    }
    const total =
      (BigInt(text.length) * BigInt(pricing.per1000CharactersMinorUnits) + 999n) / 1000n
    if (total <= BigInt(MAX_SAFE_INTEGER)) {
      return {
        audio,
        cost: {
          kind: 'known',
          currency: pricing.currency,
          minorUnits: Number(total),
          basis: 'configured-character-pricing',
        },
      }
    }
    return { audio, cost: { kind: 'unknown', reason: 'pricing-overflow' } }
  }
  return { audio, cost: { kind: 'unknown', reason: 'no-pricing-configured' } }
}

// ---------------------------------------------------------------------------
// Runtime
// ---------------------------------------------------------------------------

export type ProviderRuntimeMode = 'live' | 'fixture' | 'unconfigured'

export interface CreateRuntimeOptions {
  config: HostProviderConfig | null
  transport?: ProviderTransport
  ledger?: RequestLedger
  staleArchive?: StaleArchive
  registry?: ToolRegistry
  planCapabilities?: Record<string, TaskEffect>
  now?: () => number
  generateRequestId?: () => string
}

export interface ProviderRuntime {
  readonly mode: ProviderRuntimeMode
  readonly registry: ToolRegistry
  readonly ledger: RequestLedger
  readonly staleArchive: StaleArchive
  bindCapability(input: BindCapabilityInput): CapabilityBinding
  proposePlan(binding: CapabilityBinding, request: PlanRequest): Promise<ProviderOutcome<PlanProposalValue>>
  generateShot(binding: CapabilityBinding, request: ShotRequest): Promise<ProviderOutcome<ShotValue>>
  synthesizeSpeech(binding: CapabilityBinding, request: TtsRequest): Promise<ProviderOutcome<TtsValue>>
  resolveUncertain(
    requestId: string,
    resolution: { state: 'succeeded' | 'failed' | 'cancelled'; note?: string },
  ): boolean
  inspectLedger(): LedgerEntry[]
  inspectStale(): StaleEntry[]
}

interface RuntimeContext {
  config: HostProviderConfig | null
  mode: ProviderRuntimeMode
  transport: ProviderTransport | null
  registry: ToolRegistry
  ledger: RequestLedger
  staleArchive: StaleArchive
  planCapabilities: Record<string, TaskEffect>
  now: () => number
  generateRequestId: () => string
}

function provenanceFor(
  mode: ProviderRuntimeMode,
  tool: ToolDescriptor | null,
  capabilityId: string,
): Provenance {
  const fixture = mode === 'fixture'
  return {
    kind: fixture ? 'fixture' : 'live',
    fixture,
    realEvidence: false,
    toolId: tool?.id ?? '',
    toolVersion: tool?.version ?? '',
    capabilityId,
  }
}

function endpointEffectIdentity(
  config: HostProviderConfig | null,
  endpoint: BaseEndpointConfig,
): string {
  if (config?.mode === 'fixture') return `fixture:${config.fixtureLabel}`
  return endpoint.baseUrl.replace(/\/+$/u, '')
}

function resolveLlmEndpoint(config: HostProviderConfig | null): LlmEndpointConfig {
  if (config === null) {
    throw new ProviderError('PROVIDER_NOT_CONFIGURED', 'provider configuration is missing')
  }
  if (config.mode === 'fixture') {
    const rawPricing = config.defaults.pricing?.llm
    const pricing =
      rawPricing === undefined ? undefined : validateLlmPricing(rawPricing, 'fixture llm')
    return {
      baseUrl: 'https://fixture.invalid/v1',
      apiKey: '',
      model: `fixture-${config.fixtureLabel}`,
      timeoutMs: config.defaults.timeoutMs,
      maxOutputTokens: 2048,
      ...(pricing === undefined ? {} : { pricing }),
    }
  }
  if (!config.llm) {
    throw new ProviderError('PROVIDER_NOT_CONFIGURED', 'missing live llm endpoint configuration')
  }
  return {
    ...config.llm,
    ...(config.llm.pricing === undefined
      ? {}
      : { pricing: validateLlmPricing(config.llm.pricing, 'live llm') }),
  }
}

function resolveImageEndpoint(config: HostProviderConfig | null): ImageEndpointConfig {
  if (config === null) {
    throw new ProviderError('PROVIDER_NOT_CONFIGURED', 'provider configuration is missing')
  }
  if (config.mode === 'fixture') {
    const rawPricing = config.defaults.pricing?.image
    const pricing =
      rawPricing === undefined ? undefined : validateImagePricing(rawPricing, 'fixture image')
    return {
      baseUrl: 'https://fixture.invalid/v1',
      apiKey: '',
      model: `fixture-${config.fixtureLabel}`,
      timeoutMs: config.defaults.timeoutMs,
      ...(pricing === undefined ? {} : { pricing }),
    }
  }
  if (!config.image) {
    throw new ProviderError('PROVIDER_NOT_CONFIGURED', 'missing live image endpoint configuration')
  }
  return {
    ...config.image,
    ...(config.image.pricing === undefined
      ? {}
      : { pricing: validateImagePricing(config.image.pricing, 'live image') }),
  }
}

function resolveTtsEndpoint(config: HostProviderConfig | null): TtsEndpointConfig {
  if (config === null) {
    throw new ProviderError('PROVIDER_NOT_CONFIGURED', 'provider configuration is missing')
  }
  if (config.mode === 'fixture') {
    const rawPricing = config.defaults.pricing?.tts
    const pricing =
      rawPricing === undefined ? undefined : validateTtsPricing(rawPricing, 'fixture tts')
    return {
      baseUrl: 'https://fixture.invalid/v1',
      apiKey: '',
      model: `fixture-${config.fixtureLabel}`,
      voice: 'fixture-voice',
      timeoutMs: config.defaults.timeoutMs,
      ...(pricing === undefined ? {} : { pricing }),
    }
  }
  if (!config.tts) {
    throw new ProviderError('PROVIDER_NOT_CONFIGURED', 'missing live tts endpoint configuration')
  }
  return {
    ...config.tts,
    ...(config.tts.pricing === undefined
      ? {}
      : { pricing: validateTtsPricing(config.tts.pricing, 'live tts') }),
  }
}

function planCapabilityMap(context: RuntimeContext): Record<string, TaskEffect> {
  const out: Record<string, TaskEffect> = {}
  for (const tool of context.registry.list()) {
    if (tool.capabilityId === 'llm.plan') continue
    out[tool.capabilityId] = tool.effect
  }
  for (const [capabilityId, effect] of Object.entries(context.planCapabilities)) {
    out[capabilityId] = effect
  }
  return out
}

function planCosts(config: HostProviderConfig | null): Record<string, CostRecord> | undefined {
  if (config === null) return undefined
  const pricing =
    config.mode === 'fixture'
      ? config.defaults.pricing
      : {
          llm: config.llm?.pricing,
          image: config.image?.pricing,
          tts: config.tts?.pricing,
        }
  if (pricing === undefined) return undefined
  const costs: Record<string, CostRecord> = {}
  if (pricing.image !== undefined) {
    costs['image.shot'] = isValidImagePricing(pricing.image)
      ? {
          kind: 'known',
          currency: pricing.image.currency,
          minorUnits: pricing.image.perImageMinorUnits,
          basis: 'configured-image-pricing',
        }
      : { kind: 'unknown', reason: 'invalid-pricing' }
  }
  if (pricing.tts !== undefined) {
    costs['audio.tts'] = isValidTtsPricing(pricing.tts)
      ? { kind: 'unknown', reason: 'tts-cost-depends-on-text-length' }
      : { kind: 'unknown', reason: 'invalid-pricing' }
  }
  if (pricing.llm !== undefined) {
    costs['llm.plan'] = isValidLlmPricing(pricing.llm)
      ? { kind: 'unknown', reason: 'llm-cost-depends-on-tokens' }
      : { kind: 'unknown', reason: 'invalid-pricing' }
  }
  return Object.keys(costs).length > 0 ? costs : undefined
}

function ledgerBlockedOutcome(
  base: ProviderOutcomeBase,
  error: ProviderError,
  attemptRequestId: string,
  issues: ValidationIssue[],
  receipts: ProviderReceipt[],
  attempts: number,
  manualReviewRequired: boolean,
): ProviderOutcome<never> {
  base.requestId = attemptRequestId
  base.existingRequestId = extractExistingRequestId(error)
  base.blockedResend =
    error.code === 'UNCERTAIN_NO_BLIND_RESEND' || error.code === 'EFFECT_ALREADY_SUCCEEDED'
  base.uncertain = error.code === 'UNCERTAIN_NO_BLIND_RESEND'
  base.manualReviewRequired = manualReviewRequired
  base.issues = issues
  base.receipts = receipts
  base.receipt = receipts.length > 0 ? (receipts[receipts.length - 1] ?? null) : null
  base.attempts = attempts
  base.usage = unknownUsage('request-outcome-uncertain')
  const code = error.code as ProviderFailureCode
  return finalizeFailure(base, 'FAILED', code, error.message)
}

function extractExistingRequestId(error: ProviderError): string | null {
  if (isPlainRecord(error.details) && typeof error.details.existingRequestId === 'string') {
    return error.details.existingRequestId
  }
  return null
}

function nextRepairRequestId(baseRequestId: string, generateRequestId: () => string): string {
  const candidate = `${baseRequestId}-r1`
  return isId(candidate) ? candidate : generateRequestId()
}

async function runPlan(
  context: RuntimeContext,
  binding: CapabilityBinding,
  request: PlanRequest,
): Promise<ProviderOutcome<PlanProposalValue>> {
  const capabilityId = 'llm.plan'
  let tool: ToolDescriptor | null = null
  try {
    tool = context.registry.get(capabilityId)
  } catch {
    tool = null
  }
  const base = newOutcomeBase(
    capabilityId,
    provenanceFor(context.mode, tool, capabilityId),
    context.mode === 'fixture',
  )
  const requestRecord: Record<string, unknown> = isPlainRecord(request) ? request : {}
  const projectRecord: Record<string, unknown> = isPlainRecord(requestRecord.project) ? requestRecord.project : {}
  const expectedProjectId = typeof projectRecord.id === 'string' ? projectRecord.id : undefined
  const bindingError = checkBinding(
    binding,
    capabilityId,
    expectedProjectId,
    undefined,
    context.registry,
    context.mode === 'fixture',
  )
  if (bindingError !== null) {
    return finalizeFailure(base, 'FAILED', bindingError.code, bindingError.message)
  }
  const requestError = validatePlanRequest(request)
  if (requestError !== null) {
    return finalizeFailure(base, 'FAILED', 'INVALID_REQUEST', requestError)
  }
  let endpoint: LlmEndpointConfig
  try {
    endpoint = resolveLlmEndpoint(context.config)
  } catch (error) {
    const pe = toProviderError(error)
    return finalizeFailure(base, 'FAILED', pe.code as ProviderFailureCode, pe.message)
  }
  if (isSignalAborted(request.signal)) {
    return finalizeFailure(base, 'CANCELLED', 'CANCELLED', 'cancelled before dispatch')
  }
  const capabilities = planCapabilityMap(context)
  const costs = planCosts(context.config)
  const proposalContext: ProposalContext = {
    project: {
      id: request.project.id,
      mode: request.project.mode,
      spec: request.project.spec,
      brief: request.project.brief,
      sourceRefs: request.project.sourceRefs,
    },
    planRev: request.planRev,
    capabilities,
    knownRefs: request.project.sourceRefs,
    budget: request.budget,
    ...(request.lockedTargets === undefined ? {} : { lockedTargets: request.lockedTargets }),
    ...(request.unlockAuthorization === undefined
      ? {}
      : { unlockAuthorization: request.unlockAuthorization }),
    ...(costs === undefined ? {} : { capabilityCosts: costs }),
    visualCapabilities: context.registry
      .list()
      .filter((item) => item.kind === 'image')
      .map((item) => item.capabilityId),
  }
  const projection = minimizePlanProjection(request, capabilities)
  const projectionJson = canonicalJson(projection)
  const projectionDigest = sha256Hex(projectionJson)
  const attemptIntent = request.attemptIntent ?? 'initial'
  const effectKey =
    request.effectKey ??
    computeEffectKey({
      projectId: request.project.id,
      taskId: binding.taskId,
      capabilityId,
      inputDigest: projectionDigest,
      toolVersion: mustValue(tool, 'llm tool').version,
      model: endpoint.model,
      endpoint: endpointEffectIdentity(context.config, endpoint),
      attemptIntent,
    })
  const baseRequestId = request.requestId ?? context.generateRequestId()
  const baseMessages = buildPlanMessages(projection)
  let currentMessages = baseMessages
  let attemptRequestId = baseRequestId
  let tokensInput = 0
  let tokensOutput = 0
  let lastIssues: ValidationIssue[] = []
  let attempts = 0
  const receipts: ProviderReceipt[] = []
  const timeoutMs = request.timeoutMs ?? endpoint.timeoutMs

  for (let attemptIndex = 0; attemptIndex < 2; attemptIndex += 1) {
    if (isSignalAborted(request.signal)) {
      base.uncertain = false
      base.manualReviewRequired = false
      base.issues = lastIssues
      base.receipts = receipts
      base.receipt = receipts.length > 0 ? (receipts[receipts.length - 1] ?? null) : null
      base.requestId =
        receipts.length > 0
          ? (receipts[receipts.length - 1]?.requestId ?? null)
          : baseRequestId
      base.attempts = attempts
      base.usage =
        attempts > 0
          ? llmUsage(tokensInput, tokensOutput, endpoint.pricing)
          : unknownUsage('cancelled-before-dispatch')
      return finalizeFailure(base, 'CANCELLED', 'CANCELLED', 'cancelled before dispatch')
    }
    try {
      context.ledger.begin({
        effectKey,
        requestId: attemptRequestId,
        capabilityId,
        toolId: mustValue(tool, 'llm tool').id,
        toolVersion: mustValue(tool, 'llm tool').version,
        now: context.now(),
      })
    } catch (error) {
      const pe = toProviderError(error)
      return ledgerBlockedOutcome(base, pe, attemptRequestId, lastIssues, receipts, attempts, attemptIndex > 0)
    }
    let built: BuiltHttpRequest
    try {
      built = buildLlmHttpRequest({
        endpoint,
        requestId: attemptRequestId,
        messages: currentMessages,
        ...(request.budget.maxOutputTokens === undefined
          ? {}
          : { maxOutputTokens: request.budget.maxOutputTokens }),
      })
    } catch (error) {
      const pe = toProviderError(error)
      context.ledger.finish(attemptRequestId, 'failed', { reason: pe.code, recordedAt: context.now() })
      base.requestId = attemptRequestId
      base.attempts = attempts
      base.receipts = receipts
      base.receipt = receipts.length > 0 ? (receipts[receipts.length - 1] ?? null) : null
      return finalizeFailure(base, 'FAILED', pe.code as ProviderFailureCode, pe.message)
    }
    attempts += 1
    base.requestId = attemptRequestId
    base.attempts = attempts
    const send = await sendAttempt({
      transport: mustValue(context.transport, 'runtime transport'),
      built,
      capabilityId,
      requestId: attemptRequestId,
      timeoutMs,
      callerSignal: request.signal,
      toolId: mustValue(tool, 'llm tool').id,
      toolVersion: mustValue(tool, 'llm tool').version,
      model: endpoint.model,
      now: context.now,
      staleArchive: context.staleArchive,
    })
    if (send.kind === 'definite-error') {
      context.ledger.finish(attemptRequestId, 'failed', {
        reason: send.message,
        recordedAt: context.now(),
      })
      const receipt =
        send.httpStatus === null
          ? null
          : buildReceipt({
              requestId: attemptRequestId,
              capabilityId,
              response: { status: send.httpStatus, headers: {}, body: new Uint8Array(0) },
              sentAt: send.sentAt,
              receivedAt: send.settledAt,
              model: endpoint.model,
            })
      if (receipt !== null) receipts.push(receipt)
      base.receipts = receipts
      base.receipt = receipt
      base.issues = lastIssues
      base.manualReviewRequired = attemptIndex > 0
      base.usage = unknownUsage('response-invalid')
      return finalizeFailure(base, 'FAILED', send.code, send.message)
    }
    if (send.kind === 'aborted' || send.kind === 'network-error') {
      if (send.kind === 'aborted' && !send.dispatched) {
        context.ledger.finish(attemptRequestId, 'failed', {
          reason: 'cancelled-before-dispatch',
          recordedAt: context.now(),
        })
        base.uncertain = false
        base.manualReviewRequired = false
        base.issues = lastIssues
        base.receipts = receipts
        base.receipt = receipts.length > 0 ? (receipts[receipts.length - 1] ?? null) : null
        base.attempts = attempts - 1
        base.usage =
          attempts > 1
            ? llmUsage(tokensInput, tokensOutput, endpoint.pricing)
            : unknownUsage('cancelled-before-dispatch')
        return finalizeFailure(base, 'CANCELLED', 'CANCELLED', 'cancelled before dispatch')
      }
      const isTimeout = send.kind === 'aborted' && send.by === 'timeout'
      const isNetwork = send.kind === 'network-error'
      context.ledger.finish(attemptRequestId, 'uncertain', {
        reason: isNetwork ? 'network' : send.kind === 'aborted' ? send.by : 'unknown',
        recordedAt: context.now(),
      })
      base.uncertain = true
      base.manualReviewRequired = true
      base.issues = lastIssues
      base.receipts = receipts
      base.receipt = receipts.length > 0 ? (receipts[receipts.length - 1] ?? null) : null
      base.usage = unknownUsage('request-outcome-uncertain')
      if (isNetwork) {
        return finalizeFailure(base, 'UNCERTAIN', 'UNCERTAIN', `provider transport error ${send.errorName}`)
      }
      if (isTimeout) {
        return finalizeFailure(base, 'TIMED_OUT', 'TIMEOUT', 'provider request timed out after dispatch')
      }
      return finalizeFailure(base, 'CANCELLED', 'CANCELLED', 'provider request cancelled after dispatch')
    }
    const response = send.response
    const receipt = buildReceipt({
      requestId: attemptRequestId,
      capabilityId,
      response,
      sentAt: send.sentAt,
      receivedAt: send.receivedAt,
      model: endpoint.model,
    })
    if (response.status < 200 || response.status >= 300) {
      context.ledger.finish(attemptRequestId, 'failed', {
        reason: `http-${response.status}`,
        recordedAt: send.receivedAt,
      })
      receipts.push(receipt)
      base.receipts = receipts
      base.receipt = receipt
      base.issues = lastIssues
      base.manualReviewRequired = attemptIndex > 0
      base.usage = unknownUsage(`http-error-${response.status}`)
      return finalizeFailure(base, 'FAILED', 'HTTP_ERROR', `http-${response.status}`)
    }
    if (response.body.length > responseLimitFor(capabilityId)) {
      context.ledger.finish(attemptRequestId, 'failed', {
        reason: 'response-too-large',
        recordedAt: send.receivedAt,
      })
      receipts.push(receipt)
      base.receipts = receipts
      base.receipt = receipt
      base.issues = lastIssues
      base.manualReviewRequired = attemptIndex > 0
      base.usage = unknownUsage('response-invalid')
      return finalizeFailure(base, 'FAILED', 'INVALID_RESPONSE', 'response-too-large')
    }
    let envelope: ParsedLlmEnvelope
    try {
      envelope = parseLlmEnvelope(
        response.body,
        endpoint.model,
        headerValue(response.headers, 'x-request-id'),
      )
    } catch (error) {
      const pe = toProviderError(error)
      context.ledger.finish(attemptRequestId, 'failed', {
        reason: pe.code,
        recordedAt: send.receivedAt,
      })
      receipts.push(receipt)
      base.receipts = receipts
      base.receipt = receipt
      base.issues = lastIssues
      base.manualReviewRequired = attemptIndex > 0
      base.usage = unknownUsage('response-invalid')
      return finalizeFailure(base, 'FAILED', pe.code as ProviderFailureCode, pe.message)
    }
    receipt.providerRequestId = envelope.providerRequestId ?? receipt.providerRequestId
    receipt.model = envelope.model
    receipts.push(receipt)
    tokensInput += envelope.usage.inputTokens
    tokensOutput += envelope.usage.outputTokens
    base.receipt = receipt
    base.receipts = receipts
    const verdict = validatePlanProposal(envelope.content, proposalContext)
    if (verdict.ok) {
      context.ledger.finish(attemptRequestId, 'succeeded', {
        providerRequestId: envelope.providerRequestId,
        recordedAt: send.receivedAt,
      })
      base.usage = llmUsage(tokensInput, tokensOutput, endpoint.pricing)
      base.issues = []
      const value: PlanProposalValue = {
        proposal: verdict.value.proposal,
        plan: verdict.value.plan,
        planDigest: verdict.value.planDigest,
        projectionDigest,
      }
      if (request.stillCurrent !== undefined && !request.stillCurrent()) {
        archiveStaleResponse({
          staleArchive: context.staleArchive,
          requestId: attemptRequestId,
          capabilityId,
          toolId: mustValue(tool, 'llm tool').id,
          toolVersion: mustValue(tool, 'llm tool').version,
          reason: 'superseded',
          response,
          receipt,
          archivedAt: send.receivedAt,
          output: { kind: 'value', digest: value.planDigest, value },
        })
        base.stale = true
        return finalizeFailure(base, 'STALE', 'STALE', 'result superseded before commit')
      }
      return finalizeSuccess(base, value)
    }
    lastIssues = verdict.errors
    context.ledger.finish(attemptRequestId, 'failed', {
      reason: 'invalid-proposal',
      recordedAt: send.receivedAt,
    })
    base.issues = lastIssues
    if (attemptIndex === 0) {
      currentMessages = buildRepairMessages(baseMessages, envelope.content, verdict.errors)
      attemptRequestId = nextRepairRequestId(baseRequestId, context.generateRequestId)
      continue
    }
    base.manualReviewRequired = true
    base.usage = llmUsage(tokensInput, tokensOutput, endpoint.pricing)
    return finalizeFailure(base, 'FAILED', 'INVALID_PROPOSAL', 'proposal-invalid-after-repair')
  }
  return finalizeFailure(base, 'FAILED', 'INVALID_PROPOSAL', 'proposal-invalid-after-repair')
}

async function runShot(
  context: RuntimeContext,
  binding: CapabilityBinding,
  request: ShotRequest,
): Promise<ProviderOutcome<ShotValue>> {
  const capabilityId = 'image.shot'
  let tool: ToolDescriptor | null = null
  try {
    tool = context.registry.get(capabilityId)
  } catch {
    tool = null
  }
  const base = newOutcomeBase(
    capabilityId,
    provenanceFor(context.mode, tool, capabilityId),
    context.mode === 'fixture',
  )
  const requestRecord: Record<string, unknown> = isPlainRecord(request) ? request : {}
  const bindingError = checkBinding(
    binding,
    capabilityId,
    requestRecord.projectId,
    requestRecord.taskId,
    context.registry,
    context.mode === 'fixture',
  )
  if (bindingError !== null) {
    return finalizeFailure(base, 'FAILED', bindingError.code, bindingError.message)
  }
  const requestError = validateShotRequest(request)
  if (requestError !== null) {
    return finalizeFailure(base, 'FAILED', 'INVALID_REQUEST', requestError)
  }
  let endpoint: ImageEndpointConfig
  try {
    endpoint = resolveImageEndpoint(context.config)
  } catch (error) {
    const pe = toProviderError(error)
    return finalizeFailure(base, 'FAILED', pe.code as ProviderFailureCode, pe.message)
  }
  if (isSignalAborted(request.signal)) {
    return finalizeFailure(base, 'CANCELLED', 'CANCELLED', 'cancelled before dispatch')
  }
  const inputDigest = sha256Hex(
    canonicalJson({
      capability: capabilityId,
      prompt: request.prompt,
      width: request.width,
      height: request.height,
      clipId: request.clipId,
      sourceRefs: request.sourceRefs,
    }),
  )
  const attemptIntent = request.attemptIntent ?? 'initial'
  const effectKey =
    request.effectKey ??
    computeEffectKey({
      projectId: request.projectId,
      taskId: binding.taskId,
      capabilityId,
      inputDigest,
      toolVersion: mustValue(tool, 'image tool').version,
      model: endpoint.model,
      endpoint: endpointEffectIdentity(context.config, endpoint),
      attemptIntent,
    })
  const requestId = request.requestId ?? context.generateRequestId()
  base.requestId = requestId
  try {
    context.ledger.begin({
      effectKey,
      requestId,
      capabilityId,
      toolId: mustValue(tool, 'image tool').id,
      toolVersion: mustValue(tool, 'image tool').version,
      now: context.now(),
    })
  } catch (error) {
    const pe = toProviderError(error)
    return ledgerBlockedOutcome(base, pe, requestId, [], [], 0, false)
  }
  let built: BuiltHttpRequest
  try {
    built = buildShotHttpRequest({
      endpoint,
      requestId,
      prompt: request.prompt,
      width: request.width,
      height: request.height,
    })
  } catch (error) {
    const pe = toProviderError(error)
    context.ledger.finish(requestId, 'failed', { reason: pe.code, recordedAt: context.now() })
    return finalizeFailure(base, 'FAILED', pe.code as ProviderFailureCode, pe.message)
  }
  base.attempts = 1
  const send = await sendAttempt({
    transport: mustValue(context.transport, 'runtime transport'),
    built,
    capabilityId,
    requestId,
    timeoutMs: request.timeoutMs ?? endpoint.timeoutMs,
    callerSignal: request.signal,
    toolId: mustValue(tool, 'image tool').id,
    toolVersion: mustValue(tool, 'image tool').version,
    model: endpoint.model,
    now: context.now,
    staleArchive: context.staleArchive,
  })
  if (send.kind === 'definite-error') {
    context.ledger.finish(requestId, 'failed', { reason: send.message, recordedAt: context.now() })
    const receipt =
      send.httpStatus === null
        ? null
        : buildReceipt({
            requestId,
            capabilityId,
            response: { status: send.httpStatus, headers: {}, body: new Uint8Array(0) },
            sentAt: send.sentAt,
            receivedAt: send.settledAt,
            model: endpoint.model,
          })
    base.receipt = receipt
    base.receipts = receipt === null ? [] : [receipt]
    base.usage = unknownUsage('response-invalid')
    return finalizeFailure(base, 'FAILED', send.code, send.message)
  }
  if (send.kind === 'aborted' || send.kind === 'network-error') {
    if (send.kind === 'aborted' && !send.dispatched) {
      context.ledger.finish(requestId, 'failed', {
        reason: 'cancelled-before-dispatch',
        recordedAt: context.now(),
      })
      base.attempts = 0
      base.uncertain = false
      base.manualReviewRequired = false
      base.usage = unknownUsage('cancelled-before-dispatch')
      return finalizeFailure(base, 'CANCELLED', 'CANCELLED', 'cancelled before dispatch')
    }
    const isTimeout = send.kind === 'aborted' && send.by === 'timeout'
    const isNetwork = send.kind === 'network-error'
    context.ledger.finish(requestId, 'uncertain', {
      reason: isNetwork ? 'network' : send.kind === 'aborted' ? send.by : 'unknown',
      recordedAt: context.now(),
    })
    base.uncertain = true
    base.manualReviewRequired = true
    base.usage = unknownUsage('request-outcome-uncertain')
    if (isNetwork) {
      return finalizeFailure(base, 'UNCERTAIN', 'UNCERTAIN', `provider transport error ${send.errorName}`)
    }
    if (isTimeout) {
      return finalizeFailure(base, 'TIMED_OUT', 'TIMEOUT', 'provider request timed out after dispatch')
    }
    return finalizeFailure(base, 'CANCELLED', 'CANCELLED', 'provider request cancelled after dispatch')
  }
  const response = send.response
  const receipt = buildReceipt({
    requestId,
    capabilityId,
    response,
    sentAt: send.sentAt,
    receivedAt: send.receivedAt,
    model: endpoint.model,
  })
  if (response.status < 200 || response.status >= 300) {
    context.ledger.finish(requestId, 'failed', {
      reason: `http-${response.status}`,
      recordedAt: send.receivedAt,
    })
    base.receipt = receipt
    base.receipts = [receipt]
    base.usage = unknownUsage(`http-error-${response.status}`)
    return finalizeFailure(base, 'FAILED', 'HTTP_ERROR', `http-${response.status}`)
  }
  if (response.body.length > responseLimitFor(capabilityId)) {
    context.ledger.finish(requestId, 'failed', {
      reason: 'response-too-large',
      recordedAt: send.receivedAt,
    })
    base.receipt = receipt
    base.receipts = [receipt]
    base.usage = unknownUsage('response-invalid')
    return finalizeFailure(base, 'FAILED', 'INVALID_RESPONSE', 'response-too-large')
  }
  let parsed: ParsedImageEnvelope
  try {
    parsed = parseImageEnvelope(
      response,
      endpoint.model,
      headerValue(response.headers, 'x-request-id'),
    )
  } catch (error) {
    const pe = toProviderError(error)
    context.ledger.finish(requestId, 'failed', { reason: pe.code, recordedAt: send.receivedAt })
    base.receipt = receipt
    base.receipts = [receipt]
    base.usage = unknownUsage('response-invalid')
    return finalizeFailure(base, 'FAILED', pe.code as ProviderFailureCode, pe.message)
  }
  receipt.providerRequestId = parsed.providerRequestId ?? receipt.providerRequestId
  receipt.model = parsed.model
  let decoded: DecodedPng
  try {
    decoded = decodePngImage(parsed.bytes)
  } catch (error) {
    const pe = toProviderError(error)
    context.ledger.finish(requestId, 'failed', { reason: pe.code, recordedAt: send.receivedAt })
    base.receipt = receipt
    base.receipts = [receipt]
    base.usage = unknownUsage('response-invalid')
    return finalizeFailure(base, 'FAILED', pe.code as ProviderFailureCode, pe.message)
  }
  if (decoded.width !== request.width || decoded.height !== request.height) {
    context.ledger.finish(requestId, 'failed', { reason: 'dimension-mismatch', recordedAt: send.receivedAt })
    base.receipt = receipt
    base.receipts = [receipt]
    base.usage = unknownUsage('response-invalid')
    return finalizeFailure(base, 'FAILED', 'INVALID_MEDIA', 'INVALID_MEDIA: dimension-mismatch')
  }
  context.ledger.finish(requestId, 'succeeded', {
    providerRequestId: parsed.providerRequestId,
    recordedAt: send.receivedAt,
  })
  base.receipt = receipt
  base.receipts = [receipt]
  base.usage = imageUsage(endpoint.pricing)
  const value: ShotValue = {
    mediaType: 'image/png',
    bytes: parsed.bytes,
    digest: sha256Hex(parsed.bytes),
    byteLength: parsed.bytes.length,
    width: decoded.width,
    height: decoded.height,
    clipId: request.clipId,
    sourceRefs: request.sourceRefs,
    decode: decoded,
    providerRequestId: parsed.providerRequestId,
  }
  if (request.stillCurrent !== undefined && !request.stillCurrent()) {
    archiveStaleResponse({
      staleArchive: context.staleArchive,
      requestId,
      capabilityId,
      toolId: mustValue(tool, 'image tool').id,
      toolVersion: mustValue(tool, 'image tool').version,
      reason: 'superseded',
      response,
      receipt,
      archivedAt: send.receivedAt,
      output: { kind: 'value', digest: value.digest, value },
    })
    base.stale = true
    return finalizeFailure(base, 'STALE', 'STALE', 'result superseded before commit')
  }
  return finalizeSuccess(base, value)
}

const ALLOWED_TTS_CONTENT_TYPES = new Set([
  'audio/wav',
  'audio/x-wav',
  'audio/wave',
  'application/octet-stream',
])

async function runTts(
  context: RuntimeContext,
  binding: CapabilityBinding,
  request: TtsRequest,
): Promise<ProviderOutcome<TtsValue>> {
  const capabilityId = 'audio.tts'
  let tool: ToolDescriptor | null = null
  try {
    tool = context.registry.get(capabilityId)
  } catch {
    tool = null
  }
  const base = newOutcomeBase(
    capabilityId,
    provenanceFor(context.mode, tool, capabilityId),
    context.mode === 'fixture',
  )
  const requestRecord: Record<string, unknown> = isPlainRecord(request) ? request : {}
  const bindingError = checkBinding(
    binding,
    capabilityId,
    requestRecord.projectId,
    requestRecord.taskId,
    context.registry,
    context.mode === 'fixture',
  )
  if (bindingError !== null) {
    return finalizeFailure(base, 'FAILED', bindingError.code, bindingError.message)
  }
  const requestError = validateTtsRequest(request)
  if (requestError !== null) {
    return finalizeFailure(base, 'FAILED', 'INVALID_REQUEST', requestError)
  }
  let endpoint: TtsEndpointConfig
  try {
    endpoint = resolveTtsEndpoint(context.config)
  } catch (error) {
    const pe = toProviderError(error)
    return finalizeFailure(base, 'FAILED', pe.code as ProviderFailureCode, pe.message)
  }
  if (isSignalAborted(request.signal)) {
    return finalizeFailure(base, 'CANCELLED', 'CANCELLED', 'cancelled before dispatch')
  }
  const effectiveVoice = request.voice ?? endpoint.voice
  const effectiveChannels: 1 | 2 = request.channels ?? 1
  const inputDigest = sha256Hex(
    canonicalJson({
      capability: capabilityId,
      text: request.text,
      voice: effectiveVoice,
      channels: effectiveChannels,
      sampleRate: AUDIO_KERNEL_SAMPLE_RATE,
      clipId: request.clipId ?? null,
      sourceRefs: request.sourceRefs,
    }),
  )
  const attemptIntent = request.attemptIntent ?? 'initial'
  const effectKey =
    request.effectKey ??
    computeEffectKey({
      projectId: request.projectId,
      taskId: binding.taskId,
      capabilityId,
      inputDigest,
      toolVersion: mustValue(tool, 'tts tool').version,
      model: endpoint.model,
      endpoint: endpointEffectIdentity(context.config, endpoint),
      attemptIntent,
    })
  const requestId = request.requestId ?? context.generateRequestId()
  base.requestId = requestId
  try {
    context.ledger.begin({
      effectKey,
      requestId,
      capabilityId,
      toolId: mustValue(tool, 'tts tool').id,
      toolVersion: mustValue(tool, 'tts tool').version,
      now: context.now(),
    })
  } catch (error) {
    const pe = toProviderError(error)
    return ledgerBlockedOutcome(base, pe, requestId, [], [], 0, false)
  }
  let built: BuiltHttpRequest
  try {
    built = buildTtsHttpRequest({
      endpoint,
      requestId,
      text: request.text,
      voice: effectiveVoice,
    })
  } catch (error) {
    const pe = toProviderError(error)
    context.ledger.finish(requestId, 'failed', { reason: pe.code, recordedAt: context.now() })
    return finalizeFailure(base, 'FAILED', pe.code as ProviderFailureCode, pe.message)
  }
  base.attempts = 1
  const send = await sendAttempt({
    transport: mustValue(context.transport, 'runtime transport'),
    built,
    capabilityId,
    requestId,
    timeoutMs: request.timeoutMs ?? endpoint.timeoutMs,
    callerSignal: request.signal,
    toolId: mustValue(tool, 'tts tool').id,
    toolVersion: mustValue(tool, 'tts tool').version,
    model: endpoint.model,
    now: context.now,
    staleArchive: context.staleArchive,
  })
  if (send.kind === 'definite-error') {
    context.ledger.finish(requestId, 'failed', { reason: send.message, recordedAt: context.now() })
    const receipt =
      send.httpStatus === null
        ? null
        : buildReceipt({
            requestId,
            capabilityId,
            response: { status: send.httpStatus, headers: {}, body: new Uint8Array(0) },
            sentAt: send.sentAt,
            receivedAt: send.settledAt,
            model: endpoint.model,
          })
    base.receipt = receipt
    base.receipts = receipt === null ? [] : [receipt]
    base.usage = unknownUsage('response-invalid')
    return finalizeFailure(base, 'FAILED', send.code, send.message)
  }
  if (send.kind === 'aborted' || send.kind === 'network-error') {
    if (send.kind === 'aborted' && !send.dispatched) {
      context.ledger.finish(requestId, 'failed', {
        reason: 'cancelled-before-dispatch',
        recordedAt: context.now(),
      })
      base.attempts = 0
      base.uncertain = false
      base.manualReviewRequired = false
      base.usage = unknownUsage('cancelled-before-dispatch')
      return finalizeFailure(base, 'CANCELLED', 'CANCELLED', 'cancelled before dispatch')
    }
    const isTimeout = send.kind === 'aborted' && send.by === 'timeout'
    const isNetwork = send.kind === 'network-error'
    context.ledger.finish(requestId, 'uncertain', {
      reason: isNetwork ? 'network' : send.kind === 'aborted' ? send.by : 'unknown',
      recordedAt: context.now(),
    })
    base.uncertain = true
    base.manualReviewRequired = true
    base.usage = unknownUsage('request-outcome-uncertain')
    if (isNetwork) {
      return finalizeFailure(base, 'UNCERTAIN', 'UNCERTAIN', `provider transport error ${send.errorName}`)
    }
    if (isTimeout) {
      return finalizeFailure(base, 'TIMED_OUT', 'TIMEOUT', 'provider request timed out after dispatch')
    }
    return finalizeFailure(base, 'CANCELLED', 'CANCELLED', 'provider request cancelled after dispatch')
  }
  const response = send.response
  const receipt = buildReceipt({
    requestId,
    capabilityId,
    response,
    sentAt: send.sentAt,
    receivedAt: send.receivedAt,
    model: endpoint.model,
  })
  if (response.status < 200 || response.status >= 300) {
    context.ledger.finish(requestId, 'failed', {
      reason: `http-${response.status}`,
      recordedAt: send.receivedAt,
    })
    base.receipt = receipt
    base.receipts = [receipt]
    base.usage = unknownUsage(`http-error-${response.status}`)
    return finalizeFailure(base, 'FAILED', 'HTTP_ERROR', `http-${response.status}`)
  }
  if (response.body.length > responseLimitFor(capabilityId)) {
    context.ledger.finish(requestId, 'failed', {
      reason: 'response-too-large',
      recordedAt: send.receivedAt,
    })
    base.receipt = receipt
    base.receipts = [receipt]
    base.usage = unknownUsage('response-invalid')
    return finalizeFailure(base, 'FAILED', 'INVALID_RESPONSE', 'response-too-large')
  }
  const contentTypeHeader = headerValue(response.headers, 'content-type')
  if (contentTypeHeader !== null) {
    const contentType = contentTypeHeader.split(';')[0]?.trim().toLowerCase() ?? ''
    if (!ALLOWED_TTS_CONTENT_TYPES.has(contentType)) {
      context.ledger.finish(requestId, 'failed', { reason: 'unsupported-media-type', recordedAt: send.receivedAt })
      base.receipt = receipt
      base.receipts = [receipt]
      base.usage = unknownUsage('response-invalid')
      return finalizeFailure(base, 'FAILED', 'INVALID_MEDIA', 'INVALID_MEDIA: unsupported-media-type')
    }
  }
  let decoded: DecodedWav
  try {
    decoded = decodeWavAudio(response.body)
  } catch (error) {
    const pe = toProviderError(error)
    context.ledger.finish(requestId, 'failed', { reason: pe.code, recordedAt: send.receivedAt })
    base.receipt = receipt
    base.receipts = [receipt]
    base.usage = unknownUsage('response-invalid')
    return finalizeFailure(base, 'FAILED', pe.code as ProviderFailureCode, pe.message)
  }
  if (decoded.channels !== effectiveChannels) {
    context.ledger.finish(requestId, 'failed', { reason: 'channel-mismatch', recordedAt: send.receivedAt })
    base.receipt = receipt
    base.receipts = [receipt]
    base.usage = unknownUsage('response-invalid')
    return finalizeFailure(base, 'FAILED', 'INVALID_MEDIA', 'INVALID_MEDIA: channel-mismatch')
  }
  const providerRequestId = headerValue(response.headers, 'x-request-id')
  receipt.providerRequestId = providerRequestId ?? receipt.providerRequestId
  context.ledger.finish(requestId, 'succeeded', {
    providerRequestId,
    recordedAt: send.receivedAt,
  })
  base.receipt = receipt
  base.receipts = [receipt]
  base.usage = ttsUsage(request.text, decoded, endpoint.pricing)
  const audioKernel: AudioKernelTtsContract = {
    canonicalSpec: AUDIO_KERNEL_CANONICAL_SPEC,
    canonicalized: false,
    adapterGap: 'B05',
  }
  const value: TtsValue = {
    mediaType: 'audio/wav',
    bytes: response.body,
    digest: sha256Hex(response.body),
    byteLength: response.body.length,
    sampleRate: AUDIO_KERNEL_SAMPLE_RATE,
    channels: decoded.channels,
    bitDepth: decoded.bitDepth,
    frames: decoded.frames,
    durationTicks: decoded.frames,
    durationSeconds: decoded.durationSeconds,
    peakSample: decoded.peakSample,
    peakDbfs: decoded.peakDbfs,
    audioKernel,
    text: request.text,
    voice: effectiveVoice,
    sourceRefs: request.sourceRefs,
    clipId: request.clipId ?? null,
  }
  if (request.stillCurrent !== undefined && !request.stillCurrent()) {
    archiveStaleResponse({
      staleArchive: context.staleArchive,
      requestId,
      capabilityId,
      toolId: mustValue(tool, 'tts tool').id,
      toolVersion: mustValue(tool, 'tts tool').version,
      reason: 'superseded',
      response,
      receipt,
      archivedAt: send.receivedAt,
      output: { kind: 'value', digest: value.digest, value },
    })
    base.stale = true
    return finalizeFailure(base, 'STALE', 'STALE', 'result superseded before commit')
  }
  return finalizeSuccess(base, value)
}

export function createProviderRuntime(options: CreateRuntimeOptions): ProviderRuntime {
  const config = options.config
  if (config !== null && config.mode === 'live' && config.liveAuthorized !== true) {
    throw new ProviderError('LIVE_NOT_AUTHORIZED', 'live mode requires liveAuthorized=true')
  }
  let transport: ProviderTransport | null = null
  if (config?.mode === 'live') {
    if (options.transport !== undefined) {
      throw new ProviderError(
        'LIVE_TRANSPORT_REQUIRED',
        'live mode uses the built-in fetch transport only; injected transports are fixture-only',
      )
    }
    transport = createFetchTransport()
  } else if (config?.mode === 'fixture') {
    if (options.transport === undefined) {
      throw new ProviderError('FIXTURE_TRANSPORT_REQUIRED', 'fixture mode requires an explicit fixture transport')
    }
    validateFixtureTransport(options.transport)
    transport = options.transport
  } else if (options.transport !== undefined) {
    validateFixtureTransport(options.transport)
    transport = options.transport
  }
  const registry = options.registry ?? createToolRegistry()
  const ledger = options.ledger ?? new RequestLedger()
  const staleArchive = options.staleArchive ?? new StaleArchive()
  const context: RuntimeContext = {
    config,
    mode: config === null ? 'unconfigured' : config.mode,
    transport,
    registry,
    ledger,
    staleArchive,
    planCapabilities: { ...(options.planCapabilities ?? {}) },
    now: options.now ?? (() => Date.now()),
    generateRequestId: options.generateRequestId ?? (() => `req-${randomUUID()}`),
  }
  return {
    mode: context.mode,
    registry,
    ledger,
    staleArchive,
    bindCapability(input: BindCapabilityInput): CapabilityBinding {
      return registry.bind(input, { fixtureMode: context.mode === 'fixture' })
    },
    proposePlan(binding: CapabilityBinding, request: PlanRequest): Promise<ProviderOutcome<PlanProposalValue>> {
      return runPlan(context, binding, request)
    },
    generateShot(binding: CapabilityBinding, request: ShotRequest): Promise<ProviderOutcome<ShotValue>> {
      return runShot(context, binding, request)
    },
    synthesizeSpeech(binding: CapabilityBinding, request: TtsRequest): Promise<ProviderOutcome<TtsValue>> {
      return runTts(context, binding, request)
    },
    resolveUncertain(
      requestId: string,
      resolution: { state: 'succeeded' | 'failed' | 'cancelled'; note?: string },
    ): boolean {
      if (typeof requestId !== 'string' || !isPlainRecord(resolution)) return false
      const state = resolution.state
      if (state !== 'succeeded' && state !== 'failed' && state !== 'cancelled') return false
      const note = resolution.note
      if (note !== undefined && typeof note !== 'string') return false
      const entry = ledger.resolveUncertain(requestId, {
        state,
        ...(note === undefined ? {} : { note }),
        now: context.now(),
      })
      return entry !== null
    },
    inspectLedger(): LedgerEntry[] {
      return ledger.list()
    },
    inspectStale(): StaleEntry[] {
      return staleArchive.list()
    },
  }
}
