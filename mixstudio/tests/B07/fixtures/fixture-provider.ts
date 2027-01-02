/**
 * FIXTURE-ONLY provider transport for MSR3-B07 tests.
 *
 * Every scenario in this directory is synthetic offline fixture data marked
 * `fixture: true`, `synthetic: true`, `realEvidence: false`. This transport
 * never performs network I/O and its results are always tagged as fixture
 * provenance; they can never be reported as live provider evidence.
 */
import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import { fileURLToPath } from 'node:url'
import type {
  CostRecord,
  FixtureHostProviderConfig,
  FixtureManifestMarker,
  PlanBudget,
  PlanRequest,
  ProjectSpec,
  ProposalContext,
  ProviderHttpRequest,
  ProviderHttpResponse,
  ProviderPricingSet,
  ProviderRuntime,
  ProviderTransport,
  Ref,
  TaskEffect,
} from '../../../packages/providers/src/index.ts'
import {
  createFixtureHostConfig,
  createProviderRuntime,
} from '../../../packages/providers/src/index.ts'

export interface FixtureScenarioMeta {
  schema: string
  fixture: boolean
  synthetic: boolean
  realEvidence: boolean
  task: string
  scenario: string
  label: string
  expectRequirement: string
  expectProjectId: string
  expectImagePrompt?: string
  expectTtsText?: string
  providerRequestIds: {
    llm: string
    image: string
    tts: string
  }
  note: string
}

export interface FixtureScenarioRequest {
  requirement: string
  project: {
    id: string
    mode: 'audio-visual' | 'audio'
    spec: ProjectSpec
    brief: string
    sourceRefs: Ref[]
  }
  planRev: number
  budget: PlanBudget
}

export interface FixtureScenarioLlm {
  fixture: boolean
  synthetic: boolean
  realEvidence: boolean
  model: string
  providerRequestId: string
  usage: {
    inputTokens: number
    outputTokens: number
    totalTokens: number
  }
}

export interface FixtureScenario {
  dir: string
  meta: FixtureScenarioMeta
  request: FixtureScenarioRequest
  proposal: Record<string, unknown>
  llm: FixtureScenarioLlm
  shotPng: Uint8Array | null
  speechWav: Uint8Array | null
}

export const FIXTURES_DIR = fileURLToPath(new URL('.', import.meta.url))
export const SCENARIOS_DIR = join(FIXTURES_DIR, 'scenarios')

function readJson(path: string): unknown {
  try {
    return JSON.parse(readFileSync(path, 'utf8')) as unknown
  } catch (error) {
    const fault = new Error(`FIXTURE_READ_FAILED ${path}: ${String(error)}`)
    throw fault
  }
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value)
}

function assertFixtureMarker(value: unknown, label: string): asserts value is Record<string, unknown> {
  if (
    !isRecord(value) ||
    value.fixture !== true ||
    value.synthetic !== true ||
    value.realEvidence !== false
  ) {
    const error = new Error(
      `FIXTURE_MARKER_REQUIRED ${label}: fixture=true, synthetic=true, realEvidence=false are mandatory`,
    ) as Error & { code?: string }
    error.code = 'FIXTURE_MARKER_REQUIRED'
    throw error
  }
}

export function loadFixtureScenario(name: string): FixtureScenario {
  const manifest = readJson(join(FIXTURES_DIR, 'manifest.json'))
  assertFixtureMarker(manifest, 'manifest.json')
  if (manifest.schema !== 'mixstudio-r3/b07-fixture-manifest/v1') {
    throw new Error('FIXTURE_MANIFEST_SCHEMA_INVALID')
  }
  if (manifest.task !== 'MSR3-B07') throw new Error('FIXTURE_MANIFEST_TASK_INVALID')
  if (!Array.isArray(manifest.scenarios) || !manifest.scenarios.includes(name)) {
    throw new Error(`FIXTURE_SCENARIO_NOT_LISTED ${name}`)
  }
  const dir = join(SCENARIOS_DIR, name)
  const meta = readJson(join(dir, 'meta.json'))
  assertFixtureMarker(meta, `${name}/meta.json`)
  if (meta.schema !== 'mixstudio-r3/b07-fixture-scenario/v1') {
    throw new Error(`FIXTURE_SCENARIO_SCHEMA_INVALID ${name}`)
  }
  if (meta.scenario !== name || meta.task !== 'MSR3-B07') {
    throw new Error(`FIXTURE_SCENARIO_IDENTITY_INVALID ${name}`)
  }
  const request = readJson(join(dir, 'request.json'))
  const proposal = readJson(join(dir, 'proposal.json'))
  const llm = readJson(join(dir, 'llm.json'))
  assertFixtureMarker(llm, `${name}/llm.json`)
  if (!isRecord(proposal)) throw new Error(`FIXTURE_PROPOSAL_INVALID ${name}`)
  if (!isRecord(request)) throw new Error(`FIXTURE_REQUEST_INVALID ${name}`)
  if (!isRecord(llm)) throw new Error(`FIXTURE_LLM_INVALID ${name}`)
  let shotPng: Uint8Array | null = null
  let speechWav: Uint8Array | null = null
  try {
    shotPng = new Uint8Array(readFileSync(join(dir, 'shot.png')))
  } catch {
    shotPng = null
  }
  try {
    speechWav = new Uint8Array(readFileSync(join(dir, 'speech.wav')))
  } catch {
    speechWav = null
  }
  return {
    dir,
    meta: meta as unknown as FixtureScenarioMeta,
    request: request as unknown as FixtureScenarioRequest,
    proposal,
    llm: llm as unknown as FixtureScenarioLlm,
    shotPng,
    speechWav,
  }
}

export interface FixtureTransportOptions {
  delayMs?: number
  llmContents?: string[]
  llmRawBody?: string | Uint8Array
  llmStatus?: number
  imageBase64?: string
  imageRawBody?: string | Uint8Array
  imageStatus?: number
  audioBytes?: Uint8Array
  audioRawBody?: string | Uint8Array
  audioContentType?: string
  audioStatus?: number
}

export interface FixtureTransport extends ProviderTransport {
  readonly kind: 'fixture'
  readonly fixtureManifest: FixtureManifestMarker
  readonly requests: ProviderHttpRequest[]
  readonly scenario: FixtureScenario
}

function toBytes(value: string | Uint8Array): Uint8Array {
  return typeof value === 'string' ? new TextEncoder().encode(value) : value
}

function jsonResponse(status: number, body: unknown, headers: Record<string, string>): ProviderHttpResponse {
  return {
    status,
    headers: { 'content-type': 'application/json', ...headers },
    body: new TextEncoder().encode(JSON.stringify(body)),
  }
}

function decodeUtf8(bytes: Uint8Array): string {
  return new TextDecoder('utf-8').decode(bytes)
}

function validateExpectation(scenario: FixtureScenario, request: ProviderHttpRequest): string | null {
  let body: Record<string, unknown>
  try {
    const parsed = JSON.parse(decodeUtf8(request.body)) as unknown
    if (!isRecord(parsed)) return 'request-body-not-object'
    body = parsed
  } catch {
    return 'request-body-not-json'
  }
  const url = new URL(request.url)
  if (url.pathname.endsWith('/chat/completions')) {
    const messages = body.messages
    if (!Array.isArray(messages)) return 'missing-messages'
    const user = messages.find((item) => isRecord(item) && item.role === 'user')
    if (!isRecord(user) || typeof user.content !== 'string') return 'missing-user-message'
    let projection: unknown
    try {
      projection = JSON.parse(user.content) as unknown
    } catch {
      return 'projection-not-json'
    }
    if (!isRecord(projection)) return 'projection-not-object'
    if (projection.projectId !== scenario.meta.expectProjectId) return 'project-id-mismatch'
    if (
      typeof projection.requirement !== 'string' ||
      !projection.requirement.includes(scenario.meta.expectRequirement)
    ) {
      return 'requirement-mismatch'
    }
    return null
  }
  if (url.pathname.endsWith('/images/generations')) {
    if (scenario.meta.expectImagePrompt !== undefined) {
      if (typeof body.prompt !== 'string' || !body.prompt.includes(scenario.meta.expectImagePrompt)) {
        return 'image-prompt-mismatch'
      }
    }
    return null
  }
  if (url.pathname.endsWith('/audio/speech')) {
    if (scenario.meta.expectTtsText !== undefined) {
      if (typeof body.input !== 'string' || !body.input.includes(scenario.meta.expectTtsText)) {
        return 'tts-text-mismatch'
      }
    }
    return null
  }
  return 'unknown-endpoint'
}

export function createFixtureTransport(
  scenario: FixtureScenario,
  options: FixtureTransportOptions = {},
): FixtureTransport {
  const requests: ProviderHttpRequest[] = []
  const llmQueue = [...(options.llmContents ?? [])]
  const providerIds = scenario.meta.providerRequestIds
  const transport: FixtureTransport = {
    kind: 'fixture',
    fixtureManifest: {
      fixture: true,
      realEvidence: false,
      label: scenario.meta.scenario,
    },
    requests,
    scenario,
    async send(request: ProviderHttpRequest): Promise<ProviderHttpResponse> {
      requests.push(request)
      const delayMs = options.delayMs ?? 0
      if (delayMs > 0) {
        // Deliberately ignores request.signal so tests can exercise late responses.
        await new Promise<void>((resolve) => {
          setTimeout(resolve, delayMs)
        })
      }
      const mismatch = validateExpectation(scenario, request)
      if (mismatch !== null) {
        return jsonResponse(400, { error: { message: `fixture-expectation-mismatch: ${mismatch}` } }, {
          'x-request-id': 'fixture-expectation-error',
        })
      }
      const path = new URL(request.url).pathname
      if (path.endsWith('/chat/completions')) {
        const status = options.llmStatus ?? 200
        if (status !== 200) {
          return jsonResponse(status, { error: { message: 'fixture-llm-error' } }, {
            'x-request-id': providerIds.llm,
          })
        }
        if (options.llmRawBody !== undefined) {
          return {
            status: 200,
            headers: { 'content-type': 'application/json', 'x-request-id': providerIds.llm },
            body: toBytes(options.llmRawBody),
          }
        }
        const content = llmQueue.shift() ?? JSON.stringify(scenario.proposal)
        const body = {
          id: providerIds.llm,
          object: 'chat.completion',
          created: 0,
          model: scenario.llm.model,
          choices: [
            {
              index: 0,
              message: { role: 'assistant', content },
              finish_reason: 'stop',
            },
          ],
          usage: {
            prompt_tokens: scenario.llm.usage.inputTokens,
            completion_tokens: scenario.llm.usage.outputTokens,
            total_tokens: scenario.llm.usage.totalTokens,
          },
        }
        return jsonResponse(200, body, { 'x-request-id': providerIds.llm })
      }
      if (path.endsWith('/images/generations')) {
        const status = options.imageStatus ?? 200
        if (status !== 200) {
          return jsonResponse(status, { error: { message: 'fixture-image-error' } }, {
            'x-request-id': providerIds.image,
          })
        }
        if (options.imageRawBody !== undefined) {
          return {
            status: 200,
            headers: { 'content-type': 'application/json', 'x-request-id': providerIds.image },
            body: toBytes(options.imageRawBody),
          }
        }
        if (options.imageBase64 !== undefined) {
          return jsonResponse(200, { created: 0, data: [{ b64_json: options.imageBase64 }] }, {
            'x-request-id': providerIds.image,
          })
        }
        if (scenario.shotPng === null) throw new Error(`FIXTURE_MISSING_SHOT_PNG ${scenario.meta.scenario}`)
        const png = Buffer.from(scenario.shotPng).toString('base64')
        return jsonResponse(200, { created: 0, data: [{ b64_json: png }] }, {
          'x-request-id': providerIds.image,
        })
      }
      if (path.endsWith('/audio/speech')) {
        const status = options.audioStatus ?? 200
        if (status !== 200) {
          return jsonResponse(status, { error: { message: 'fixture-tts-error' } }, {
            'x-request-id': providerIds.tts,
          })
        }
        if (options.audioRawBody !== undefined) {
          return {
            status: 200,
            headers: {
              'content-type': options.audioContentType ?? 'audio/wav',
              'x-request-id': providerIds.tts,
            },
            body: toBytes(options.audioRawBody),
          }
        }
        if (options.audioBytes !== undefined) {
          return {
            status: 200,
            headers: {
              'content-type': options.audioContentType ?? 'audio/wav',
              'x-request-id': providerIds.tts,
            },
            body: options.audioBytes,
          }
        }
        if (scenario.speechWav === null) {
          throw new Error(`FIXTURE_MISSING_SPEECH_WAV ${scenario.meta.scenario}`)
        }
        return {
          status: 200,
          headers: { 'content-type': 'audio/wav', 'x-request-id': providerIds.tts },
          body: scenario.speechWav,
        }
      }
      return jsonResponse(404, { error: { message: 'fixture-unknown-endpoint' } }, {})
    },
  }
  return transport
}

export const FIXTURE_CAPABILITIES: Record<string, TaskEffect> = {
  'image.shot': 'provider',
  'audio.tts': 'provider',
  'audio.mix': 'local',
  'text.overlay': 'local',
}

export function fixturePlanRequest(scenario: FixtureScenario): PlanRequest {
  return scenario.request as unknown as PlanRequest
}

export function fixtureProposalContext(
  scenario: FixtureScenario,
  overrides: {
    lockedTargets?: string[]
    unlockAuthorization?: string[]
    budget?: Partial<PlanBudget>
    capabilityCosts?: Record<string, CostRecord>
    capabilities?: Record<string, TaskEffect>
  } = {},
): ProposalContext {
  const context: ProposalContext = {
    project: scenario.request.project,
    planRev: scenario.request.planRev,
    capabilities: { ...FIXTURE_CAPABILITIES, ...(overrides.capabilities ?? {}) },
    knownRefs: scenario.request.project.sourceRefs,
    budget: { ...scenario.request.budget, ...(overrides.budget ?? {}) },
    ...(overrides.lockedTargets !== undefined ? { lockedTargets: overrides.lockedTargets } : {}),
    ...(overrides.unlockAuthorization !== undefined
      ? { unlockAuthorization: overrides.unlockAuthorization }
      : {}),
    ...(overrides.capabilityCosts !== undefined ? { capabilityCosts: overrides.capabilityCosts } : {}),
  }
  return context
}

export interface FixtureRuntimeBundle {
  runtime: ProviderRuntime
  transport: FixtureTransport
  config: FixtureHostProviderConfig
  scenario: FixtureScenario
}

export interface FixtureBundleOptions extends FixtureTransportOptions {
  pricing?: ProviderPricingSet
  timeoutMs?: number
}

export function createFixtureRuntimeBundle(
  scenario: FixtureScenario,
  options: FixtureBundleOptions = {},
): FixtureRuntimeBundle {
  const config = createFixtureHostConfig(scenario.meta.scenario, {
    ...(options.timeoutMs === undefined ? {} : { timeoutMs: options.timeoutMs }),
    ...(options.pricing === undefined ? {} : { pricing: options.pricing }),
  })
  const transport = createFixtureTransport(scenario, options)
  const runtime = createProviderRuntime({
    config,
    transport,
    planCapabilities: { 'audio.mix': 'local', 'text.overlay': 'local' },
  })
  return { runtime, transport, config, scenario }
}
