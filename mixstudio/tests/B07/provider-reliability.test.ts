import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import test from 'node:test'
import type {
  CapabilityBinding,
  CostRecord,
  CreateRuntimeOptions,
  EndpointConfig,
  FixtureHostProviderConfig,
  HostProviderConfig,
  LlmEndpointConfig,
  PlanRequest,
  ProviderOutcome,
  ProviderRuntime,
  ProviderTransport,
  ShotRequest,
  TtsRequest,
} from '../../packages/providers/src/index.ts'
import {
  buildLlmHttpRequest,
  buildShotHttpRequest,
  buildTtsHttpRequest,
  computeEffectKey,
  createFixtureHostConfig,
  createProviderRuntime,
  createToolRegistry,
  decodePngImage,
  decodeWavAudio,
  evaluateLiveGate,
  readHostProviderConfig,
  redactHostProviderConfig,
  validatePlanProposal,
} from '../../packages/providers/src/index.ts'
import type { FixtureTransportOptions } from './fixtures/fixture-provider.ts'
import {
  createFixtureTransport,
  fixturePlanRequest,
  fixtureProposalContext,
  loadFixtureScenario,
} from './fixtures/fixture-provider.ts'
import {
  makePng,
  makeWav,
  must,
  sha256Hex,
  sleep,
  utf8,
  withTempDir,
  writeTempFile,
} from './helpers.ts'

const ad = loadFixtureScenario('ad-umbrella-12s')
const audio = loadFixtureScenario('audio-only-17s')
const adProjectId = ad.request.project.id
const audioProjectId = audio.request.project.id
const FIXTURE_PLAN_CAPS = { 'audio.mix': 'local', 'text.overlay': 'local' } as const

function bind(
  runtime: ProviderRuntime,
  capabilityId: string,
  projectId: string,
  taskId: string,
  toolVersion?: string,
): CapabilityBinding {
  return runtime.bindCapability({
    capabilityId,
    projectId,
    taskId,
    scope: [`project:${projectId}`, `task:${taskId}`],
    ...(toolVersion === undefined ? {} : { toolVersion }),
  })
}

function captureError(action: () => unknown): { code: string | undefined; message: string } {
  try {
    action()
  } catch (error) {
    const typed = error as { code?: string; message?: string }
    return { code: typed.code, message: typed.message ?? '' }
  }
  assert.fail('expected an error')
}

function fixtureRuntime(
  scenario = ad,
  transportOptions: FixtureTransportOptions = {},
  runtimeOptions: Partial<CreateRuntimeOptions> = {},
): { runtime: ProviderRuntime; transport: ReturnType<typeof createFixtureTransport>; config: FixtureHostProviderConfig } {
  const config = createFixtureHostConfig(scenario.meta.scenario)
  const transport = createFixtureTransport(scenario, transportOptions)
  const runtime = createProviderRuntime({
    config,
    transport,
    planCapabilities: FIXTURE_PLAN_CAPS,
    ...runtimeOptions,
  })
  return { runtime, transport, config }
}

function llmEnvelope(content: string, options: { usage?: unknown; finishReason?: string; id?: string } = {}): string {
  const body: Record<string, unknown> = {
    id: options.id ?? 'prov-llm-1',
    object: 'chat.completion',
    model: 'model-x',
    choices: [
      {
        index: 0,
        message: { role: 'assistant', content },
        finish_reason: options.finishReason ?? 'stop',
      },
    ],
  }
  if (options.usage !== undefined) body.usage = options.usage
  return JSON.stringify(body)
}

const defaultUsage = { prompt_tokens: 10, completion_tokens: 20, total_tokens: 30 }

function assertNotSuccess(outcome: ProviderOutcome<unknown>): void {
  assert.notEqual(outcome.status, 'SUCCEEDED')
  assert.equal('value' in outcome, false)
  assert.equal(outcome.realEvidence, false)
}

function assertNoSecret(payload: unknown, secrets: string[]): void {
  const text = typeof payload === 'string' ? payload : JSON.stringify(payload)
  for (const secret of secrets) {
    assert.equal(text.includes(secret), false, `secret leaked: ${secret}`)
  }
}

const fullLiveEnv: Record<string, string> = {
  MIXSTUDIO_PROVIDER_MODE: 'live',
  MIXSTUDIO_PROVIDER_LIVE_AUTHORIZED: '1',
  MIXSTUDIO_LLM_BASE_URL: 'https://llm.example.invalid/v1',
  MIXSTUDIO_LLM_API_KEY: 'sk-live-llm-secret-b07',
  MIXSTUDIO_LLM_MODEL: 'model-live-a',
  MIXSTUDIO_LLM_PRICE_INPUT_MINOR_PER_MILLION: '10000',
  MIXSTUDIO_LLM_PRICE_OUTPUT_MINOR_PER_MILLION: '30000',
  MIXSTUDIO_LLM_PRICE_CURRENCY: 'CNY',
  MIXSTUDIO_IMAGE_BASE_URL: 'https://img.example.invalid/v1',
  MIXSTUDIO_IMAGE_API_KEY: 'sk-live-img-secret-b07',
  MIXSTUDIO_IMAGE_MODEL: 'image-live-a',
  MIXSTUDIO_TTS_BASE_URL: 'https://tts.example.invalid/v1',
  MIXSTUDIO_TTS_API_KEY: 'sk-live-tts-secret-b07',
  MIXSTUDIO_TTS_MODEL: 'tts-live-a',
  MIXSTUDIO_TTS_VOICE: 'voice-live-a',
}

const liveSecrets = [
  'sk-live-llm-secret-b07',
  'sk-live-img-secret-b07',
  'sk-live-tts-secret-b07',
]

test('host config is explicit: missing config is null, ambient vendor keys are ignored, browser is denied', () => {
  assert.equal(readHostProviderConfig({}), null)
  assert.equal(
    readHostProviderConfig({
      DEEPSEEK_API_KEY: 'ambient-deepseek',
      OPENAI_API_KEY: 'ambient-openai',
      MINIMAX_API_KEY: 'ambient-minimax',
    }),
    null,
  )
  const unauthorized = captureError(() =>
    readHostProviderConfig({ MIXSTUDIO_PROVIDER_MODE: 'live', DEEPSEEK_API_KEY: 'ambient-deepseek' }),
  )
  assert.equal(unauthorized.code, 'PROVIDER_NOT_AUTHORIZED')
  assert.equal(unauthorized.message.includes('ambient-deepseek'), false)

  const partial = readHostProviderConfig({
    MIXSTUDIO_PROVIDER_MODE: 'live',
    MIXSTUDIO_PROVIDER_LIVE_AUTHORIZED: '1',
    DEEPSEEK_API_KEY: 'ambient-deepseek',
  })
  assert.ok(partial)
  assert.equal(partial.mode, 'live')
  if (partial.mode === 'live') {
    assert.equal(partial.llm, undefined)
    assert.equal(partial.image, undefined)
    assert.equal(partial.tts, undefined)
  }

  const browser = captureError(() => readHostProviderConfig(fullLiveEnv, { runtime: { isBrowser: true } }))
  assert.equal(browser.code, 'BROWSER_SECRET_FORBIDDEN')
  assertNoSecret(browser.message, liveSecrets)

  const originalWindow = (globalThis as Record<string, unknown>).window
  ;(globalThis as Record<string, unknown>).window = {}
  try {
    const globalBrowser = captureError(() => readHostProviderConfig(fullLiveEnv))
    assert.equal(globalBrowser.code, 'BROWSER_SECRET_FORBIDDEN')
  } finally {
    if (originalWindow === undefined) delete (globalThis as Record<string, unknown>).window
    else (globalThis as Record<string, unknown>).window = originalWindow
  }

  const fixture = readHostProviderConfig({ MIXSTUDIO_PROVIDER_MODE: 'fixture', MIXSTUDIO_FIXTURE_LABEL: 'unit-fixture' })
  assert.ok(fixture)
  assert.equal(fixture.mode, 'fixture')
  if (fixture.mode === 'fixture') assert.equal(fixture.fixtureLabel, 'unit-fixture')
})

test('live config parsing validates endpoints, pricing and authorization without exposing secrets', () => {
  const config = readHostProviderConfig(fullLiveEnv)
  assert.ok(config)
  assert.equal(config?.mode, 'live')
  if (config?.mode !== 'live') return
  assert.equal(config.liveAuthorized, true)
  const llm = must(config.llm, 'llm endpoint')
  assert.equal(llm.baseUrl, 'https://llm.example.invalid/v1')
  assert.equal(llm.apiKey, 'sk-live-llm-secret-b07')
  assert.equal(llm.model, 'model-live-a')
  assert.ok(llm.pricing)
  if (llm.pricing) {
    assert.equal(llm.pricing.currency, 'CNY')
    assert.equal(llm.pricing.inputMinorUnitsPerMillionTokens, 10000)
    assert.equal(llm.pricing.outputMinorUnitsPerMillionTokens, 30000)
  }
  const tts = must(config.tts, 'tts endpoint')
  assert.equal(tts.voice, 'voice-live-a')

  const redacted = redactHostProviderConfig(config)
  assertNoSecret(redacted, liveSecrets)
  const redactedText = JSON.stringify(redacted)
  assert.equal(redactedText.includes('llm.example.invalid'), true)
  assert.equal(redactedText.includes('Authorization'), false)

  const insecureEnv = {
    ...fullLiveEnv,
    MIXSTUDIO_LLM_BASE_URL: 'http://remote.example.invalid/v1',
  }
  const insecure = captureError(() => readHostProviderConfig(insecureEnv))
  assert.equal(insecure.code, 'CONFIG_INVALID')
  assertNoSecret(insecure.message, liveSecrets)

  const loopbackEnv = {
    ...fullLiveEnv,
    MIXSTUDIO_LLM_BASE_URL: 'http://127.0.0.1:8080/v1',
    MIXSTUDIO_PROVIDER_ALLOW_HTTP_LOOPBACK: '1',
  }
  const loopback = readHostProviderConfig(loopbackEnv)
  assert.ok(loopback?.mode === 'live' ? loopback.llm : undefined)
  if (loopback?.mode === 'live' && loopback.llm) {
    assert.equal(loopback.llm.allowInsecureLoopback, true)
  }

  const badPricingEnv = {
    ...fullLiveEnv,
    MIXSTUDIO_LLM_PRICE_INPUT_MINOR_PER_MILLION: '10000',
    MIXSTUDIO_LLM_PRICE_OUTPUT_MINOR_PER_MILLION: '30000',
    MIXSTUDIO_LLM_PRICE_CURRENCY: 'cny',
  }
  const badPricing = captureError(() => readHostProviderConfig(badPricingEnv))
  assert.equal(badPricing.code, 'CONFIG_INVALID')
})

test('live gate is explicit NOT_RUN unless authorized live mode with all endpoints is configured', () => {
  assert.equal(evaluateLiveGate({}).status, 'NOT_RUN')
  assert.equal(evaluateLiveGate({ MIXSTUDIO_PROVIDER_MODE: 'fixture' }).status, 'NOT_RUN')
  const unauthorized = evaluateLiveGate({ ...fullLiveEnv, MIXSTUDIO_PROVIDER_LIVE_AUTHORIZED: '0' })
  assert.equal(unauthorized.status, 'NOT_RUN')
  if (unauthorized.status === 'NOT_RUN') assert.match(unauthorized.reason, /AUTHORIZED/u)

  const ambientOnly = evaluateLiveGate({ DEEPSEEK_API_KEY: 'ambient', MIXSTUDIO_PROVIDER_MODE: 'live' })
  assert.equal(ambientOnly.status, 'NOT_RUN')

  const partial = { ...fullLiveEnv }
  delete partial.MIXSTUDIO_TTS_MODEL
  const missingTts = evaluateLiveGate(partial)
  assert.equal(missingTts.status, 'NOT_RUN')
  if (missingTts.status === 'NOT_RUN') assert.match(missingTts.reason, /TTS/u)

  const blocked = evaluateLiveGate({ ...fullLiveEnv, MIXSTUDIO_IMAGE_BASE_URL: 'http://remote.example.invalid/v1' })
  assert.equal(blocked.status, 'BLOCKED')
  if (blocked.status === 'BLOCKED') assertNoSecret(blocked.message, liveSecrets)

  const ready = evaluateLiveGate(fullLiveEnv)
  assert.equal(ready.status, 'READY')
  if (ready.status === 'READY') {
    assert.equal(ready.config.mode, 'live')
    assertNoSecret(redactHostProviderConfig(ready.config), liveSecrets)
  }
})

test('missing configuration fails closed without sending a request or faking success', async () => {
  const runtime = createProviderRuntime({ config: null })
  const planBinding = bind(runtime, 'llm.plan', adProjectId, 'task-plan')
  const plan = await runtime.proposePlan(planBinding, fixturePlanRequest(ad))
  assert.equal(plan.status, 'FAILED')
  assert.equal(plan.code, 'PROVIDER_NOT_CONFIGURED')
  assertNotSuccess(plan)
  assert.equal(plan.attempts, 0)
  assert.equal(plan.receipt, null)

  const shotBinding = bind(runtime, 'image.shot', adProjectId, 'task-shots')
  const shot = await runtime.generateShot(shotBinding, {
    projectId: adProjectId,
    taskId: 'task-shots',
    clipId: 'clip-shot-1',
    prompt: 'rainbow umbrella',
    width: 1920,
    height: 1080,
    sourceRefs: ad.request.project.sourceRefs,
  })
  assert.equal(shot.status, 'FAILED')
  assert.equal(shot.code, 'PROVIDER_NOT_CONFIGURED')
  assertNotSuccess(shot)

  const ttsBinding = bind(runtime, 'audio.tts', adProjectId, 'task-narration')
  const tts = await runtime.synthesizeSpeech(ttsBinding, {
    projectId: adProjectId,
    taskId: 'task-narration',
    clipId: 'clip-narration',
    text: '雨伞轻便',
    sourceRefs: ad.request.project.sourceRefs,
  })
  assert.equal(tts.status, 'FAILED')
  assert.equal(tts.code, 'PROVIDER_NOT_CONFIGURED')
  assertNotSuccess(tts)

  const liveConfig: HostProviderConfig = {
    mode: 'live',
    liveAuthorized: true,
    llm: {
      baseUrl: 'https://llm.example.invalid/v1',
      apiKey: 'sk-partial-secret',
      model: 'model-x',
      timeoutMs: 1000,
    },
    defaults: { timeoutMs: 1000 },
  }
  const partialRuntime = createProviderRuntime({ config: liveConfig })
  const partialShot = await partialRuntime.generateShot(shotBinding, {
    projectId: adProjectId,
    taskId: 'task-shots',
    clipId: 'clip-shot-1',
    prompt: 'rainbow umbrella',
    width: 1920,
    height: 1080,
    sourceRefs: ad.request.project.sourceRefs,
  })
  assert.equal(partialShot.status, 'FAILED')
  assert.equal(partialShot.code, 'PROVIDER_NOT_CONFIGURED')
  assertNoSecret(partialShot, ['sk-partial-secret'])

  const badAuth = captureError(() =>
    createProviderRuntime({
      config: { mode: 'live', liveAuthorized: false, defaults: { timeoutMs: 1000 } } as unknown as HostProviderConfig,
    }),
  )
  assert.equal(badAuth.code, 'LIVE_NOT_AUTHORIZED')
})

test('tool registry validates descriptors and binds capabilities with project/task scope', () => {
  const registry = createToolRegistry()
  const tools = registry.list()
  assert.equal(tools.length, 3)
  for (const tool of tools) {
    assert.equal(tool.schemaVersion, '1')
    assert.equal(tool.effect, 'provider')
    assert.equal(tool.deterministic, false)
    assert.equal(tool.cancellation, 'abort-signal')
    assert.equal(tool.timeoutMs > 0, true)
    assert.equal(tool.verification.length > 0, true)
    assert.equal(tool.dataScope.length > 0, true)
    assert.equal(tool.fixture, false)
  }
  const llmTool = must(tools.find((tool) => tool.capabilityId === 'llm.plan'), 'llm tool')
  assert.equal(llmTool.supportedOutputs.includes('application/json'), true)
  const duplicate = captureError(() => registry.register(llmTool))
  assert.equal(duplicate.code, 'TOOL_ALREADY_REGISTERED')
  const invalidDescriptor = captureError(() =>
    registry.register({ ...llmTool, id: 'broken.tool', timeoutMs: 0 }),
  )
  assert.equal(invalidDescriptor.code, 'TOOL_DESCRIPTOR_INVALID')
  const badSchema = captureError(() =>
    registry.register({ ...llmTool, id: 'broken.schema', schemaVersion: '2' as unknown as '1' }),
  )
  assert.equal(badSchema.code, 'TOOL_DESCRIPTOR_INVALID')

  const runtime = createProviderRuntime({ config: null })
  const unknown = captureError(() => bind(runtime, 'shell.exec', adProjectId, 'task-x'))
  assert.equal(unknown.code, 'UNKNOWN_CAPABILITY')
  const missingScope = captureError(() =>
    runtime.bindCapability({
      capabilityId: 'llm.plan',
      projectId: adProjectId,
      taskId: 'task-x',
      scope: [`project:${adProjectId}`],
    }),
  )
  assert.equal(missingScope.code, 'UNBOUND_CAPABILITY')
  const wrongProject = captureError(() =>
    runtime.bindCapability({
      capabilityId: 'llm.plan',
      projectId: adProjectId,
      taskId: 'task-x',
      scope: ['project:other-project', 'task:task-x'],
    }),
  )
  assert.equal(wrongProject.code, 'UNBOUND_CAPABILITY')
  const wrongVersion = captureError(() => bind(runtime, 'llm.plan', adProjectId, 'task-x', '9.9.9'))
  assert.equal(wrongVersion.code, 'CAPABILITY_MISMATCH')
})

test('bound capability mismatches and malformed requests fail closed', async () => {
  const { runtime, transport } = fixtureRuntime(ad)
  const shotBinding = bind(runtime, 'image.shot', adProjectId, 'task-shots')
  const crossed = await runtime.proposePlan(shotBinding, fixturePlanRequest(ad))
  assert.equal(crossed.status, 'FAILED')
  assert.equal(crossed.code, 'CAPABILITY_MISMATCH')
  assertNotSuccess(crossed)
  assert.equal(transport.requests.length, 0)

  const wrongProject = await runtime.generateShot(shotBinding, {
    projectId: 'proj-other',
    taskId: 'task-shots',
    clipId: 'clip-shot-1',
    prompt: 'umbrella',
    width: 1920,
    height: 1080,
    sourceRefs: ad.request.project.sourceRefs,
  })
  assert.equal(wrongProject.status, 'FAILED')
  assert.equal(wrongProject.code, 'CAPABILITY_MISMATCH')
  assert.equal(transport.requests.length, 0)

  const wrongTask = await runtime.generateShot(shotBinding, {
    projectId: adProjectId,
    taskId: 'task-other',
    clipId: 'clip-shot-1',
    prompt: 'umbrella',
    width: 1920,
    height: 1080,
    sourceRefs: ad.request.project.sourceRefs,
  })
  assert.equal(wrongTask.status, 'FAILED')
  assert.equal(wrongTask.code, 'CAPABILITY_MISMATCH')
  assert.equal(transport.requests.length, 0)

  const ttsBinding = bind(runtime, 'audio.tts', adProjectId, 'task-narration')
  const unsourcedTts = await runtime.synthesizeSpeech(ttsBinding, {
    projectId: adProjectId,
    taskId: 'task-narration',
    text: '雨伞',
    sourceRefs: [],
  })
  assert.equal(unsourcedTts.status, 'FAILED')
  assert.equal(unsourcedTts.code, 'INVALID_REQUEST')
  assert.equal(transport.requests.length, 0)

  const liveConfig: HostProviderConfig = {
    mode: 'live',
    liveAuthorized: true,
    llm: {
      baseUrl: 'https://llm.example.invalid/v1',
      apiKey: 'sk-binding-test-secret',
      model: 'model-x',
      timeoutMs: 1000,
    },
    defaults: { timeoutMs: 1000 },
  }
  const fixtureBinding = bind(runtime, 'llm.plan', adProjectId, 'task-plan')
  const liveRuntime = createProviderRuntime({ config: liveConfig })
  const fixtureInLive = await liveRuntime.proposePlan(fixtureBinding, fixturePlanRequest(ad))
  assert.equal(fixtureInLive.status, 'FAILED')
  assert.equal(fixtureInLive.code, 'CAPABILITY_MISMATCH')
  assertNotSuccess(fixtureInLive)
  assertNoSecret(fixtureInLive, ['sk-binding-test-secret'])
})

test('fixture LLM success records request id, receipt, usage, unknown cost and minimal projection', async () => {
  const { runtime, transport } = fixtureRuntime(ad)
  const binding = bind(runtime, 'llm.plan', adProjectId, 'task-plan')
  const base = fixturePlanRequest(ad)
  const request = {
    ...base,
    extraSecret: 'must-not-be-projected',
    project: { ...base.project, privateNote: 'also-not-projected' },
  } as unknown as PlanRequest
  const outcome = await runtime.proposePlan(binding, request)
  assert.equal(outcome.status, 'SUCCEEDED', JSON.stringify(outcome))
  if (outcome.status !== 'SUCCEEDED') return
  assert.equal(outcome.fixture, true)
  assert.equal(outcome.realEvidence, false)
  assert.equal(outcome.attempts, 1)
  assert.equal(outcome.code, null)
  assert.equal(outcome.value.plan.tasks.length, 5)
  assert.equal(outcome.value.planDigest.length, 64)
  assert.equal(outcome.value.projectionDigest.length, 64)
  assert.ok(outcome.usage.tokens)
  assert.deepEqual(outcome.usage.tokens, { inputTokens: 180, outputTokens: 420, totalTokens: 600 })
  assert.equal(outcome.usage.cost.kind, 'unknown')
  assert.ok(outcome.receipt)
  assert.equal(outcome.receipt.providerRequestId, 'fixture-llm-ad-1')
  assert.equal(outcome.receipt.model, 'fixture-llm-v1')
  assert.equal(outcome.receipt.httpStatus, 200)
  assert.equal(outcome.receipt.requestId, outcome.requestId)
  assert.equal(outcome.receipts.length, 1)
  assert.equal(transport.requests.length, 1)
  const sent = must(transport.requests[0], 'llm request')
  assert.equal(sent.method, 'POST')
  assert.equal(sent.headers['x-mixstudio-request-id'], outcome.requestId)
  assert.equal(sent.headers['idempotency-key'], outcome.requestId)
  assert.equal(sent.headers['x-mixstudio-capability'], 'llm.plan')
  assert.equal(sent.headers['content-type'], 'application/json')
  assert.equal(sent.headers.authorization, undefined)
  const body = JSON.parse(new TextDecoder().decode(sent.body)) as {
    model: string
    messages: Array<{ role: string; content: string }>
    temperature: number
    response_format: { type: string }
    max_tokens: number
  }
  assert.equal(body.temperature, 0)
  assert.deepEqual(body.response_format, { type: 'json_object' })
  assert.equal(body.max_tokens, 2048)
  assert.equal(body.messages.length, 2)
  assert.equal(must(body.messages[0], 'system').role, 'system')
  const user = must(body.messages[1], 'user')
  const projection = JSON.parse(user.content) as Record<string, unknown>
  assert.equal(projection.projectId, adProjectId)
  assert.equal(projection.requirement, ad.request.requirement)
  assert.equal(projection.mode, 'audio-visual')
  assert.equal(JSON.stringify(projection).includes('must-not-be-projected'), false)
  assert.equal(JSON.stringify(projection).includes('also-not-projected'), false)
  assert.equal(JSON.stringify(projection).includes('sk-'), false)
  const capabilities = projection.capabilities as Array<{ capabilityId: string; effect: string }>
  assert.equal(capabilities.some((item) => item.capabilityId === 'image.shot' && item.effect === 'provider'), true)
  assert.equal(capabilities.some((item) => item.capabilityId === 'audio.mix' && item.effect === 'local'), true)
  assertNoSecret(JSON.stringify(outcome), liveSecrets)
})

test('known cost is computed from configured pricing; unknown cost is explicit otherwise', async () => {
  const config = createFixtureHostConfig(ad.meta.scenario, {
    pricing: {
      llm: {
        inputMinorUnitsPerMillionTokens: 10000,
        outputMinorUnitsPerMillionTokens: 30000,
        currency: 'CNY',
      },
      image: { perImageMinorUnits: 250, currency: 'CNY' },
      tts: { per1000CharactersMinorUnits: 30, currency: 'CNY' },
    },
  })
  const transport = createFixtureTransport(ad)
  const runtime = createProviderRuntime({ config, transport, planCapabilities: FIXTURE_PLAN_CAPS })
  const planBinding = bind(runtime, 'llm.plan', adProjectId, 'task-plan')
  const plan = await runtime.proposePlan(planBinding, fixturePlanRequest(ad))
  assert.equal(plan.status, 'SUCCEEDED')
  assert.equal(plan.usage.cost.kind, 'known')
  if (plan.usage.cost.kind === 'known') {
    assert.equal(plan.usage.cost.minorUnits, 15)
    assert.equal(plan.usage.cost.currency, 'CNY')
    assert.equal(plan.usage.cost.basis, 'configured-token-pricing')
  }

  const shotBinding = bind(runtime, 'image.shot', adProjectId, 'task-shots')
  const shot = await runtime.generateShot(shotBinding, {
    projectId: adProjectId,
    taskId: 'task-shots',
    clipId: 'clip-shot-1',
    prompt: 'rainy street umbrella product shot',
    width: 1920,
    height: 1080,
    sourceRefs: ad.request.project.sourceRefs,
  })
  assert.equal(shot.status, 'SUCCEEDED')
  assert.equal(shot.usage.cost.kind, 'known')
  if (shot.usage.cost.kind === 'known') {
    assert.equal(shot.usage.cost.minorUnits, 250)
    assert.equal(shot.usage.cost.currency, 'CNY')
  }

  const ttsText = '雨伞轻便，晴雨两用。'
  const ttsBinding = bind(runtime, 'audio.tts', adProjectId, 'task-narration')
  const tts = await runtime.synthesizeSpeech(ttsBinding, {
    projectId: adProjectId,
    taskId: 'task-narration',
    clipId: 'clip-narration',
    text: ttsText,
    sourceRefs: ad.request.project.sourceRefs,
  })
  assert.equal(tts.status, 'SUCCEEDED')
  assert.equal(tts.usage.cost.kind, 'known')
  if (tts.usage.cost.kind === 'known') {
    assert.equal(tts.usage.cost.minorUnits, Math.ceil((ttsText.length * 30) / 1000))
    assert.equal(tts.usage.cost.currency, 'CNY')
  }

  const unknownBundle = fixtureRuntime(ad)
  const unknownBinding = bind(unknownBundle.runtime, 'llm.plan', adProjectId, 'task-plan')
  const unknown = await unknownBundle.runtime.proposePlan(unknownBinding, fixturePlanRequest(ad))
  assert.equal(unknown.status, 'SUCCEEDED')
  assert.equal(unknown.usage.cost.kind, 'unknown')
})

test('invalid proposal gets one correction attempt; still invalid goes to manual review', async () => {
  const badProposal = JSON.parse(JSON.stringify(ad.proposal)) as Record<string, unknown>
  badProposal.extra = 'not-allowed'
  const repair = fixtureRuntime(ad, { llmContents: [JSON.stringify(badProposal)] })
  const binding = bind(repair.runtime, 'llm.plan', adProjectId, 'task-plan')
  const repaired = await repair.runtime.proposePlan(binding, fixturePlanRequest(ad))
  assert.equal(repaired.status, 'SUCCEEDED', JSON.stringify(repaired))
  assert.equal(repaired.attempts, 2)
  assert.equal(repaired.receipts.length, 2)
  assert.equal(repair.transport.requests.length, 2)
  assert.ok(repaired.usage.tokens)
  assert.deepEqual(repaired.usage.tokens, { inputTokens: 360, outputTokens: 840, totalTokens: 1200 })
  const firstRequest = must(repair.transport.requests[0], 'first request')
  const secondRequest = must(repair.transport.requests[1], 'second request')
  assert.notEqual(firstRequest.headers['x-mixstudio-request-id'], secondRequest.headers['x-mixstudio-request-id'])
  const secondBody = JSON.parse(new TextDecoder().decode(secondRequest.body)) as {
    messages: Array<{ role: string; content: string }>
  }
  assert.equal(secondBody.messages.length, 4)
  const assistant = must(secondBody.messages[2], 'assistant repair context')
  assert.equal(assistant.role, 'assistant')
  assert.equal(assistant.content, JSON.stringify(badProposal))
  const correction = must(secondBody.messages[3], 'user correction')
  assert.equal(correction.role, 'user')
  assert.match(correction.content, /unknown-field/u)
  assert.match(correction.content, /validation/u)

  const badAgain = fixtureRuntime(ad, {
    llmContents: [JSON.stringify(badProposal), JSON.stringify(badProposal)],
  })
  const manualBinding = bind(badAgain.runtime, 'llm.plan', adProjectId, 'task-plan')
  const manual = await badAgain.runtime.proposePlan(manualBinding, fixturePlanRequest(ad))
  assert.equal(manual.status, 'FAILED')
  assert.equal(manual.code, 'INVALID_PROPOSAL')
  assert.equal(manual.manualReviewRequired, true)
  assert.equal(manual.attempts, 2)
  assert.equal(manual.receipts.length, 2)
  assert.equal(manual.issues.length > 0, true)
  assertNotSuccess(manual)

  const malformed = fixtureRuntime(ad, {
    llmContents: ['{not valid json', JSON.stringify(ad.proposal)],
  })
  const malformedBinding = bind(malformed.runtime, 'llm.plan', adProjectId, 'task-plan')
  const malformedOutcome = await malformed.runtime.proposePlan(malformedBinding, fixturePlanRequest(ad))
  assert.equal(malformedOutcome.status, 'SUCCEEDED', JSON.stringify(malformedOutcome))
  assert.equal(malformedOutcome.attempts, 2)
})

test('bad provider responses fail closed and never masquerade as success', async () => {
  const content = JSON.stringify(ad.proposal)
  const cases: Array<{ name: string; options: FixtureTransportOptions; code: string }> = [
    {
      name: 'missing usage',
      options: { llmRawBody: llmEnvelope(content) },
      code: 'INVALID_RESPONSE',
    },
    {
      name: 'malformed usage',
      options: {
        llmRawBody: llmEnvelope(content, { usage: { prompt_tokens: 10, completion_tokens: 20 } }),
      },
      code: 'INVALID_RESPONSE',
    },
    {
      name: 'float usage tokens',
      options: {
        llmRawBody: llmEnvelope(content, { usage: defaultUsage }).replace(
          '"prompt_tokens":10',
          '"prompt_tokens":10.0',
        ),
      },
      code: 'INVALID_RESPONSE',
    },
    {
      name: 'truncated finish reason',
      options: {
        llmRawBody: llmEnvelope(content, { usage: defaultUsage, finishReason: 'length' }),
      },
      code: 'INVALID_RESPONSE',
    },
    {
      name: 'non-json body',
      options: { llmRawBody: 'not json' },
      code: 'INVALID_RESPONSE',
    },
    {
      name: 'invalid utf8',
      options: { llmRawBody: new Uint8Array([0xff, 0xfe, 0xfd]) },
      code: 'INVALID_RESPONSE',
    },
    {
      name: 'http 500',
      options: { llmStatus: 500 },
      code: 'HTTP_ERROR',
    },
  ]
  for (const item of cases) {
    const { runtime, transport } = fixtureRuntime(ad, item.options)
    const binding = bind(runtime, 'llm.plan', adProjectId, 'task-plan')
    const outcome = await runtime.proposePlan(binding, fixturePlanRequest(ad))
    assert.equal(outcome.status, 'FAILED', item.name)
    assert.equal(outcome.code, item.code, item.name)
    assertNotSuccess(outcome)
    assert.equal(outcome.attempts, 1, item.name)
    assert.equal(outcome.fixture, true, item.name)
    assert.equal(transport.requests.length, 1, item.name)
    if (item.code === 'HTTP_ERROR') {
      assert.equal(outcome.uncertain, false, item.name)
      assert.ok(outcome.receipt, item.name)
      assert.equal(outcome.receipt.httpStatus, 500, item.name)
      assert.equal(outcome.usage.cost.kind, 'unknown', item.name)
    } else {
      assert.ok(outcome.receipt, item.name)
      assert.equal(outcome.usage.cost.kind, 'unknown', item.name)
    }
  }
})

test('timeout marks the request uncertain, archives late output as stale and blocks blind resend', async () => {
  const slow = createFixtureTransport(ad, { delayMs: 80 })
  let calls = 0
  const transport: ProviderTransport = {
    kind: 'fixture',
    fixtureManifest: slow.fixtureManifest,
    async send(request) {
      calls += 1
      if (calls === 1) return slow.send(request)
      return createFixtureTransport(ad).send(request)
    },
  }
  const config = createFixtureHostConfig(ad.meta.scenario)
  const runtime = createProviderRuntime({ config, transport, planCapabilities: FIXTURE_PLAN_CAPS })
  const binding = bind(runtime, 'llm.plan', adProjectId, 'task-plan')
  const request = { ...fixturePlanRequest(ad), timeoutMs: 20 }
  const timedOut = await runtime.proposePlan(binding, request)
  assert.equal(timedOut.status, 'TIMED_OUT')
  assert.equal(timedOut.code, 'TIMEOUT')
  assert.equal(timedOut.uncertain, true)
  assert.equal(timedOut.blockedResend, false)
  assertNotSuccess(timedOut)
  assert.equal(calls, 1)
  const firstRequestId = must(timedOut.requestId, 'timed out request id')

  const blocked = await runtime.proposePlan(binding, request)
  assert.equal(blocked.status, 'FAILED')
  assert.equal(blocked.code, 'UNCERTAIN_NO_BLIND_RESEND')
  assert.equal(blocked.blockedResend, true)
  assert.equal(blocked.uncertain, true)
  assert.equal(blocked.existingRequestId, firstRequestId)
  assert.equal(calls, 1)

  await sleep(120)
  const stale = runtime.inspectStale()
  assert.equal(stale.length, 1)
  assert.equal(stale[0]?.reason, 'late-after-timeout')
  assert.equal(stale[0]?.requestId, firstRequestId)
  assert.equal(stale[0]?.httpStatus, 200)
  assert.equal(stale[0]?.bodyDigest?.length, 64)
  assert.ok(stale[0]?.receipt)
  assert.equal(runtime.inspectLedger().length, 1)
  assert.equal(runtime.inspectLedger()[0]?.state, 'uncertain')

  assert.equal(runtime.resolveUncertain(firstRequestId, { state: 'failed', note: 'manual retry' }), true)
  const retried = await runtime.proposePlan(binding, request)
  assert.equal(retried.status, 'SUCCEEDED', JSON.stringify(retried))
  assert.notEqual(retried.requestId, firstRequestId)
  assert.equal(calls, 2)
  assert.equal(runtime.inspectLedger()[0]?.state, 'succeeded')
})

test('cancellation before send does nothing; cancellation after send is uncertain and blocks resend', async () => {
  const pre = fixtureRuntime(ad)
  const preBinding = bind(pre.runtime, 'llm.plan', adProjectId, 'task-plan')
  const preController = new AbortController()
  preController.abort('user-abort')
  const preOutcome = await pre.runtime.proposePlan(preBinding, {
    ...fixturePlanRequest(ad),
    signal: preController.signal,
  })
  assert.equal(preOutcome.status, 'CANCELLED')
  assert.equal(preOutcome.code, 'CANCELLED')
  assert.equal(preOutcome.uncertain, false)
  assert.equal(preOutcome.blockedResend, false)
  assertNotSuccess(preOutcome)
  assert.equal(pre.transport.requests.length, 0)
  assert.equal(pre.runtime.inspectLedger().length, 0)

  const slow = createFixtureTransport(ad, { delayMs: 80 })
  let calls = 0
  const transport: ProviderTransport = {
    kind: 'fixture',
    fixtureManifest: slow.fixtureManifest,
    async send(request) {
      calls += 1
      if (calls === 1) return slow.send(request)
      return createFixtureTransport(ad).send(request)
    },
  }
  const runtime = createProviderRuntime({
    config: createFixtureHostConfig(ad.meta.scenario),
    transport,
    planCapabilities: FIXTURE_PLAN_CAPS,
  })
  const binding = bind(runtime, 'llm.plan', adProjectId, 'task-plan')
  const controller = new AbortController()
  const inFlight = runtime.proposePlan(binding, {
    ...fixturePlanRequest(ad),
    timeoutMs: 5000,
    signal: controller.signal,
  })
  setTimeout(() => {
    controller.abort('user-cancel')
  }, 10)
  const cancelled = await inFlight
  assert.equal(cancelled.status, 'CANCELLED')
  assert.equal(cancelled.code, 'CANCELLED')
  assert.equal(cancelled.uncertain, true)
  assertNotSuccess(cancelled)
  const firstRequestId = must(cancelled.requestId, 'cancelled request id')
  assert.equal(calls, 1)

  const blocked = await runtime.proposePlan(binding, fixturePlanRequest(ad))
  assert.equal(blocked.status, 'FAILED')
  assert.equal(blocked.code, 'UNCERTAIN_NO_BLIND_RESEND')
  assert.equal(blocked.existingRequestId, firstRequestId)
  assert.equal(calls, 1)

  await sleep(120)
  const stale = runtime.inspectStale()
  assert.equal(stale.length, 1)
  assert.equal(stale[0]?.reason, 'late-after-cancel')
  assert.equal(stale[0]?.requestId, firstRequestId)

  assert.equal(runtime.resolveUncertain(firstRequestId, { state: 'cancelled', note: 'operator' }), true)
  const retried = await runtime.proposePlan(binding, fixturePlanRequest(ad))
  assert.equal(retried.status, 'SUCCEEDED', JSON.stringify(retried))
  assert.equal(calls, 2)
})

test('network failure after dispatch is uncertain, never blindly resent, and recoverable after reconciliation', async () => {
  const fast = createFixtureTransport(ad)
  let calls = 0
  const transport: ProviderTransport = {
    kind: 'fixture',
    fixtureManifest: fast.fixtureManifest,
    async send(request) {
      calls += 1
      if (calls === 1) throw new TypeError('socket hang up')
      return fast.send(request)
    },
  }
  const runtime = createProviderRuntime({
    config: createFixtureHostConfig(ad.meta.scenario),
    transport,
    planCapabilities: FIXTURE_PLAN_CAPS,
  })
  const binding = bind(runtime, 'llm.plan', adProjectId, 'task-plan')
  const outcome = await runtime.proposePlan(binding, fixturePlanRequest(ad))
  assert.equal(outcome.status, 'UNCERTAIN')
  assert.equal(outcome.code, 'UNCERTAIN')
  assert.equal(outcome.uncertain, true)
  assert.equal(outcome.blockedResend, false)
  assertNotSuccess(outcome)
  const firstRequestId = must(outcome.requestId, 'uncertain request id')
  assert.equal(calls, 1)
  assert.equal(runtime.inspectLedger().length, 1)
  assert.equal(runtime.inspectLedger()[0]?.state, 'uncertain')

  const blocked = await runtime.proposePlan(binding, fixturePlanRequest(ad))
  assert.equal(blocked.status, 'FAILED')
  assert.equal(blocked.code, 'UNCERTAIN_NO_BLIND_RESEND')
  assert.equal(blocked.existingRequestId, firstRequestId)
  assert.equal(calls, 1)

  assert.equal(runtime.resolveUncertain(firstRequestId, { state: 'failed', note: 'confirmed no charge' }), true)
  const recovered = await runtime.proposePlan(binding, fixturePlanRequest(ad))
  assert.equal(recovered.status, 'SUCCEEDED', JSON.stringify(recovered))
  assert.equal(calls, 2)
  assert.equal(runtime.inspectLedger()[0]?.state, 'succeeded')

  const replayOutcome = await runtime.proposePlan(binding, fixturePlanRequest(ad))
  assert.equal(replayOutcome.status, 'FAILED')
  assert.equal(replayOutcome.code, 'EFFECT_ALREADY_SUCCEEDED')
  assert.equal(calls, 2)
})

test('superseded responses are archived stale instead of returned as success', async () => {
  const { runtime, transport } = fixtureRuntime(ad)
  const binding = bind(runtime, 'llm.plan', adProjectId, 'task-plan')
  const outcome = await runtime.proposePlan(binding, {
    ...fixturePlanRequest(ad),
    stillCurrent: () => false,
  })
  assert.equal(outcome.status, 'STALE')
  assert.equal(outcome.code, 'STALE')
  assert.equal(outcome.stale, true)
  assertNotSuccess(outcome)
  assert.ok(outcome.receipt)
  assert.equal(outcome.receipt.httpStatus, 200)
  assert.equal(transport.requests.length, 1)
  const stale = runtime.inspectStale()
  assert.equal(stale.length, 1)
  assert.equal(stale[0]?.reason, 'superseded')
  assert.equal(stale[0]?.requestId, outcome.requestId)
  assert.equal(stale[0]?.bodyDigest?.length, 64)

  const replay = await runtime.proposePlan(binding, fixturePlanRequest(ad))
  assert.equal(replay.status, 'FAILED')
  assert.equal(replay.code, 'EFFECT_ALREADY_SUCCEEDED')
  assert.equal(replay.blockedResend, true)
  assert.equal(transport.requests.length, 1)
})

test('shot generation succeeds through fixture transport, decodes and persists valid PNG', async () => {
  const { runtime, transport } = fixtureRuntime(ad)
  const binding = bind(runtime, 'image.shot', adProjectId, 'task-shots')
  const request: ShotRequest = {
    projectId: adProjectId,
    taskId: 'task-shots',
    clipId: 'clip-shot-1',
    prompt: 'rainy street umbrella product shot',
    width: 1920,
    height: 1080,
    sourceRefs: ad.request.project.sourceRefs.slice(0, 1),
    attemptIntent: 'initial',
  }
  const outcome = await runtime.generateShot(binding, request)
  assert.equal(outcome.status, 'SUCCEEDED', JSON.stringify(outcome))
  if (outcome.status !== 'SUCCEEDED') return
  assert.equal(outcome.fixture, true)
  assert.equal(outcome.realEvidence, false)
  assert.equal(outcome.value.mediaType, 'image/png')
  assert.equal(outcome.value.width, 1920)
  assert.equal(outcome.value.height, 1080)
  assert.equal(outcome.value.clipId, 'clip-shot-1')
  assert.equal(outcome.value.digest, sha256Hex(scenarioBytes(ad)))
  assert.equal(outcome.value.byteLength, must(ad.shotPng, 'shot png').length)
  assert.deepEqual(outcome.value.decode, {
    format: 'png',
    width: 1920,
    height: 1080,
    bitDepth: 8,
    colorType: 6,
    inflatedBytes: 1080 * (1 + 1920 * 4),
  })
  assert.equal(outcome.usage.images, 1)
  assert.equal(outcome.usage.cost.kind, 'unknown')
  assert.equal(outcome.receipt?.providerRequestId, 'fixture-img-ad-1')
  const bytes = outcome.value.bytes
  withTempDir('shot', (dir) => {
    const path = writeTempFile(dir, 'shot.png', bytes)
    const readBack = new Uint8Array(readFileSync(path))
    assert.deepEqual(readBack, must(ad.shotPng, 'shot png'))
    const decoded = decodePngImage(readBack)
    assert.equal(decoded.width, 1920)
    assert.equal(decoded.height, 1080)
    assert.equal(sha256Hex(readBack), outcome.value.digest)
  })
  const sent = must(transport.requests[0], 'shot request')
  assert.equal(sent.url.endsWith('/images/generations'), true)
  assert.equal(sent.headers['x-mixstudio-capability'], 'image.shot')
  assert.equal(sent.headers['x-mixstudio-request-id'], outcome.requestId)
  const body = JSON.parse(new TextDecoder().decode(sent.body)) as Record<string, unknown>
  assert.equal(body.prompt, 'rainy street umbrella product shot')
  assert.equal(body.size, '1920x1080')
  assert.equal(body.n, 1)
  assert.equal(body.response_format, 'b64_json')
})

function scenarioBytes(scenario: typeof ad): Uint8Array {
  return must(scenario.shotPng, 'shot bytes')
}

test('bad image responses, wrong dimensions and URL-only responses fail closed', async () => {
  const pngBytes = must(ad.shotPng, 'shot png')
  const corrupted = new Uint8Array(pngBytes)
  corrupted[20] = (corrupted[20] ?? 0) ^ 0xff
  const tiny = makePng(2, 2)
  const cases: Array<{
    name: string
    options: FixtureTransportOptions
    code: string
    detail?: string
  }> = [
    {
      name: 'invalid base64',
      options: { imageBase64: '!!!not-base64!!!' },
      code: 'INVALID_MEDIA',
    },
    {
      name: 'garbage bytes',
      options: { imageBase64: Buffer.from('not a png at all').toString('base64') },
      code: 'INVALID_MEDIA',
    },
    {
      name: 'corrupted crc',
      options: { imageBase64: Buffer.from(corrupted).toString('base64') },
      code: 'INVALID_MEDIA',
    },
    {
      name: 'truncated png',
      options: { imageBase64: Buffer.from(pngBytes.subarray(0, 120)).toString('base64') },
      code: 'INVALID_MEDIA',
    },
    {
      name: 'dimension mismatch',
      options: { imageBase64: Buffer.from(tiny).toString('base64') },
      code: 'INVALID_MEDIA',
      detail: 'dimension-mismatch',
    },
    {
      name: 'url only response',
      options: {
        imageRawBody: JSON.stringify({
          created: 0,
          data: [{ url: 'https://cdn.example.invalid/shot.png' }],
        }),
      },
      code: 'INVALID_RESPONSE',
      detail: 'url-not-allowed',
    },
    {
      name: 'invalid json envelope',
      options: { imageRawBody: 'not json' },
      code: 'INVALID_RESPONSE',
    },
    {
      name: 'http 500',
      options: { imageStatus: 500 },
      code: 'HTTP_ERROR',
    },
  ]
  for (const item of cases) {
    const { runtime, transport } = fixtureRuntime(ad, item.options)
    const binding = bind(runtime, 'image.shot', adProjectId, 'task-shots')
    const outcome = await runtime.generateShot(binding, {
      projectId: adProjectId,
      taskId: 'task-shots',
      clipId: 'clip-shot-1',
      prompt: 'rainy street umbrella product shot',
      width: 1920,
      height: 1080,
      sourceRefs: ad.request.project.sourceRefs.slice(0, 1),
    })
    assert.equal(outcome.status, 'FAILED', item.name)
    assert.equal(outcome.code, item.code, item.name)
    if (item.detail !== undefined) {
      assert.equal(outcome.message?.includes(item.detail), true, `${item.name}: ${outcome.message}`)
    }
    assertNotSuccess(outcome)
    assert.equal(outcome.usage.cost.kind, 'unknown', item.name)
    assert.equal(transport.requests.length, 1, item.name)
  }
})

test('TTS succeeds through fixture transport, decodes WAV and exposes audio-kernel contract', async () => {
  const { runtime, transport } = fixtureRuntime(audio)
  const binding = bind(runtime, 'audio.tts', audioProjectId, 'task-voice')
  const text = '纯音频旁白，十七秒。'
  const request: TtsRequest = {
    projectId: audioProjectId,
    taskId: 'task-voice',
    clipId: 'clip-voice',
    text,
    sourceRefs: audio.request.project.sourceRefs,
    attemptIntent: 'initial',
  }
  const outcome = await runtime.synthesizeSpeech(binding, request)
  assert.equal(outcome.status, 'SUCCEEDED', JSON.stringify(outcome))
  if (outcome.status !== 'SUCCEEDED') return
  const wavBytes = must(audio.speechWav, 'speech wav')
  assert.equal(outcome.fixture, true)
  assert.equal(outcome.realEvidence, false)
  assert.equal('contract' in outcome.value, false)
  assert.equal(outcome.value.mediaType, 'audio/wav')
  assert.equal(outcome.value.sampleRate, 48000)
  assert.equal(outcome.value.channels, 1)
  assert.equal(outcome.value.bitDepth, 16)
  assert.equal(outcome.value.frames, 12000)
  assert.equal(outcome.value.durationTicks, 12000)
  assert.equal(outcome.value.durationSeconds, 0.25)
  assert.equal(outcome.value.digest, sha256Hex(wavBytes))
  assert.equal(outcome.value.byteLength, wavBytes.length)
  assert.equal(outcome.value.peakSample, 8192)
  assert.equal(outcome.value.peakDbfs < 0, true)
  assert.deepEqual(outcome.value.audioKernel.canonicalSpec, {
    sample_rate: 48000,
    sample_format: 'pcm_s24le',
    decoder: 'ffmpeg',
    preserve_channels: true,
    version: 'canonical_v1',
  })
  assert.equal(outcome.value.audioKernel.canonicalized, false)
  assert.equal(outcome.value.audioKernel.adapterGap, 'B05')
  assert.equal(outcome.usage.audio?.frames, 12000)
  assert.equal(outcome.usage.audio?.sampleRate, 48000)
  assert.equal(outcome.usage.audio?.channels, 1)
  assert.equal(outcome.usage.audio?.seconds, 0.25)
  assert.equal(outcome.usage.cost.kind, 'unknown')
  assert.equal(outcome.receipt?.providerRequestId, 'fixture-tts-audio-1')
  const bytes = outcome.value.bytes
  withTempDir('tts', (dir) => {
    const path = writeTempFile(dir, 'speech.wav', bytes)
    const readBack = new Uint8Array(readFileSync(path))
    assert.deepEqual(readBack, wavBytes)
    const decoded = decodeWavAudio(readBack)
    assert.equal(decoded.sampleRate, 48000)
    assert.equal(decoded.frames, 12000)
    assert.equal(decoded.peakSample, outcome.value.peakSample)
    assert.equal(sha256Hex(readBack), outcome.value.digest)
  })
  const sent = must(transport.requests[0], 'tts request')
  assert.equal(sent.url.endsWith('/audio/speech'), true)
  assert.equal(sent.headers['x-mixstudio-capability'], 'audio.tts')
  const body = JSON.parse(new TextDecoder().decode(sent.body)) as Record<string, unknown>
  assert.equal(body.input, text)
  assert.equal(body.response_format, 'wav')
  assert.equal(body.speed, 1)
  assert.equal(typeof body.voice, 'string')
  assert.equal(typeof body.model, 'string')
})

test('bad audio, wrong sample rate, silence and truncated output fail closed', async () => {
  const text = '纯音频坏样本测试'
  const cases: Array<{
    name: string
    options: FixtureTransportOptions
    code: string
    channels?: 1 | 2
  }> = [
    {
      name: 'wrong sample rate',
      options: { audioBytes: makeWav({ sampleRate: 44100 }) },
      code: 'INVALID_MEDIA',
    },
    {
      name: 'silent audio',
      options: { audioBytes: makeWav({ silent: true }) },
      code: 'INVALID_MEDIA',
    },
    {
      name: 'truncated wav',
      options: { audioBytes: makeWav({ truncateBytes: 100 }) },
      code: 'INVALID_MEDIA',
    },
    {
      name: 'bad riff size',
      options: { audioBytes: makeWav({ badRiffSize: true }) },
      code: 'INVALID_MEDIA',
    },
    {
      name: 'garbage wav bytes',
      options: { audioBytes: utf8('ID3fake-mp3-data'), audioContentType: 'audio/mpeg' },
      code: 'INVALID_MEDIA',
    },
    {
      name: 'json error with 200',
      options: { audioRawBody: JSON.stringify({ error: { message: 'quota' } }), audioContentType: 'audio/wav' },
      code: 'INVALID_MEDIA',
    },
    {
      name: 'channel mismatch',
      options: { audioBytes: makeWav({ channels: 2 }) },
      code: 'INVALID_MEDIA',
      channels: 1,
    },
    {
      name: 'http 500',
      options: { audioStatus: 500 },
      code: 'HTTP_ERROR',
    },
  ]
  for (const item of cases) {
    const { runtime, transport } = fixtureRuntime(audio, item.options)
    const binding = bind(runtime, 'audio.tts', audioProjectId, 'task-voice')
    const outcome = await runtime.synthesizeSpeech(binding, {
      projectId: audioProjectId,
      taskId: 'task-voice',
      clipId: 'clip-voice',
      text,
      sourceRefs: audio.request.project.sourceRefs,
      ...(item.channels === undefined ? {} : { channels: item.channels }),
    })
    assert.equal(outcome.status, 'FAILED', item.name)
    assert.equal(outcome.code, item.code, item.name)
    assertNotSuccess(outcome)
    assert.equal(transport.requests.length, 1, item.name)
  }
})

test('http request builders attach auth only to headers, require https and keep secrets out of bodies', () => {
  const llmEndpoint: LlmEndpointConfig = {
    baseUrl: 'https://llm.example.invalid/v1/',
    apiKey: 'sk-builder-secret-b07',
    model: 'model-builder',
    timeoutMs: 5000,
    maxOutputTokens: 777,
  }
  const built = buildLlmHttpRequest({
    endpoint: llmEndpoint,
    requestId: 'req-builder-1',
    messages: [
      { role: 'system', content: 'system instruction' },
      { role: 'user', content: '{"projectId":"p"}' },
    ],
  })
  assert.equal(built.url, 'https://llm.example.invalid/v1/chat/completions')
  assert.equal(built.method, 'POST')
  assert.equal(built.headers.authorization, 'Bearer sk-builder-secret-b07')
  assert.equal(built.headers['x-mixstudio-request-id'], 'req-builder-1')
  assert.equal(built.headers['idempotency-key'], 'req-builder-1')
  assert.equal(built.headers['x-mixstudio-capability'], 'llm.plan')
  assert.equal(built.headers['content-type'], 'application/json')
  const llmBody = JSON.parse(new TextDecoder().decode(built.body)) as Record<string, unknown>
  assert.equal(llmBody.model, 'model-builder')
  assert.equal(llmBody.max_tokens, 777)
  assert.equal(JSON.stringify(llmBody).includes('sk-builder-secret-b07'), false)

  const imageEndpoint: EndpointConfig = {
    baseUrl: 'https://img.example.invalid/v1',
    apiKey: 'sk-builder-image-secret',
    model: 'img-builder',
    timeoutMs: 5000,
  }
  const shot = buildShotHttpRequest({
    endpoint: imageEndpoint,
    requestId: 'req-builder-2',
    prompt: 'umbrella shot',
    width: 640,
    height: 360,
  })
  assert.equal(shot.url, 'https://img.example.invalid/v1/images/generations')
  assert.equal(shot.headers['x-mixstudio-capability'], 'image.shot')
  const shotBody = JSON.parse(new TextDecoder().decode(shot.body)) as Record<string, unknown>
  assert.equal(shotBody.size, '640x360')
  assert.equal(shotBody.response_format, 'b64_json')
  assert.equal(JSON.stringify(shotBody).includes('sk-builder-image-secret'), false)

  const ttsEndpoint = {
    baseUrl: 'https://tts.example.invalid/v1',
    apiKey: 'sk-builder-tts-secret',
    model: 'tts-builder',
    voice: 'voice-builder',
    timeoutMs: 5000,
  }
  const speech = buildTtsHttpRequest({
    endpoint: ttsEndpoint,
    requestId: 'req-builder-3',
    text: 'hello world',
  })
  assert.equal(speech.url, 'https://tts.example.invalid/v1/audio/speech')
  assert.equal(speech.headers['x-mixstudio-capability'], 'audio.tts')
  const ttsBody = JSON.parse(new TextDecoder().decode(speech.body)) as Record<string, unknown>
  assert.equal(ttsBody.input, 'hello world')
  assert.equal(ttsBody.voice, 'voice-builder')
  assert.equal(ttsBody.response_format, 'wav')

  const insecure = captureError(() =>
    buildLlmHttpRequest({
      endpoint: { ...llmEndpoint, baseUrl: 'http://remote.example.invalid/v1' },
      requestId: 'req-builder-4',
      messages: [{ role: 'user', content: '{}' }],
    }),
  )
  assert.equal(insecure.code, 'CONFIG_INVALID')
  assert.equal(insecure.message.includes('sk-builder-secret-b07'), false)

  const loopbackDenied = captureError(() =>
    buildLlmHttpRequest({
      endpoint: { ...llmEndpoint, baseUrl: 'http://127.0.0.1:8080/v1' },
      requestId: 'req-builder-5',
      messages: [{ role: 'user', content: '{}' }],
    }),
  )
  assert.equal(loopbackDenied.code, 'CONFIG_INVALID')
  const loopbackAllowed = buildLlmHttpRequest({
    endpoint: { ...llmEndpoint, baseUrl: 'http://127.0.0.1:8080/v1', allowInsecureLoopback: true },
    requestId: 'req-builder-6',
    messages: [{ role: 'user', content: '{}' }],
  })
  assert.equal(loopbackAllowed.url, 'http://127.0.0.1:8080/v1/chat/completions')
})

test('media decoders reject malformed inputs and effect keys are deterministic', () => {
  const png = decodePngImage(must(ad.shotPng, 'shot png'))
  assert.equal(png.width, 1920)
  assert.equal(png.height, 1080)
  const badPng = new Uint8Array(must(ad.shotPng, 'shot png'))
  badPng[badPng.length - 1] = 0
  assert.throws(() => decodePngImage(badPng), (error: { code?: string }) => error.code === 'INVALID_MEDIA')
  assert.throws(() => decodePngImage(utf8('nope')), (error: { code?: string }) => error.code === 'INVALID_MEDIA')
  const wav = decodeWavAudio(must(audio.speechWav, 'speech wav'))
  assert.equal(wav.frames, 12000)
  assert.throws(() => decodeWavAudio(utf8('RIFF')), (error: { code?: string }) => error.code === 'INVALID_MEDIA')

  const input = {
    projectId: adProjectId,
    taskId: 'task-plan',
    capabilityId: 'llm.plan',
    inputDigest: 'a'.repeat(64),
    toolVersion: '1.0.0',
    model: 'model-a',
    endpoint: 'https://llm.example.invalid/v1',
    attemptIntent: 'initial',
  }
  const first = computeEffectKey(input)
  const second = computeEffectKey({ ...input })
  const third = computeEffectKey({ ...input, attemptIntent: 'retry-1' })
  assert.equal(first, second)
  assert.equal(first.length, 64)
  assert.notEqual(first, third)
  assert.equal(computeEffectKey({ ...input, toolVersion: '1.0.1' }) !== first, true)
  assert.equal(computeEffectKey({ ...input, model: 'model-b' }) !== first, true)
  assert.equal(computeEffectKey({ ...input, endpoint: 'https://llm.example.invalid/v2' }) !== first, true)

  const context = fixtureProposalContext(ad)
  const result = validatePlanProposal(ad.proposal, context)
  assert.equal(result.ok, true)
  const binding = createProviderRuntime({ config: null }).bindCapability({
    capabilityId: 'llm.plan',
    projectId: adProjectId,
    taskId: 'task-plan',
    scope: [`project:${adProjectId}`, 'task:task-plan'],
  })
  assert.equal(binding.effect, 'provider')
  assert.equal(binding.fixture, false)
  const cost: CostRecord = { kind: 'unknown', reason: 'test' }
  assert.equal(cost.kind, 'unknown')
})
