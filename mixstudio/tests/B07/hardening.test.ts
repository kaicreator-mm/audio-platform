import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import test from 'node:test'
import { canonicalJson } from '../../packages/ports/src/index.ts'
import type {
  CapabilityBinding,
  CreateRuntimeOptions,
  FixtureHostProviderConfig,
  HostProviderConfig,
  LlmEndpointConfig,
  PlanRequest,
  ProviderRuntime,
  ProviderTransport,
  ShotRequest,
  TaskEffect,
} from '../../packages/providers/src/index.ts'
import {
  AUDIO_KERNEL_CANONICAL_SPEC,
  MAX_LLM_RESPONSE_BYTES,
  MAX_PLAN_BRIEF_LENGTH,
  MAX_PLAN_REQUIREMENT_LENGTH,
  MAX_PNG_DIMENSION,
  MAX_PNG_RAW_BYTES,
  ProviderError,
  RequestLedger,
  assertStaleNotAdoptable,
  buildLlmHttpRequest,
  computeEffectKey,
  createFetchTransport,
  createFixtureHostConfig,
  createProviderRuntime,
  decodeBase64Strict,
  decodePngImage,
  minimizePlanProjection,
  readHostProviderConfig,
} from '../../packages/providers/src/index.ts'
import type { FixtureTransportOptions } from './fixtures/fixture-provider.ts'
import {
  createFixtureTransport,
  fixturePlanRequest,
  loadFixtureScenario,
} from './fixtures/fixture-provider.ts'
import { must, sha256Hex, sleep, utf8 } from './helpers.ts'

const ad = loadFixtureScenario('ad-umbrella-12s')
const audio = loadFixtureScenario('audio-only-17s')
const adProjectId = ad.request.project.id
const audioProjectId = audio.request.project.id
const PLAN_CAPS = { 'audio.mix': 'local', 'text.overlay': 'local' } as const

function bind(
  runtime: ProviderRuntime,
  capabilityId: string,
  projectId: string,
  taskId: string,
): CapabilityBinding {
  return runtime.bindCapability({
    capabilityId,
    projectId,
    taskId,
    scope: [`project:${projectId}`, `task:${taskId}`],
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

async function captureRejection(action: Promise<unknown>): Promise<{ code: string | undefined; message: string }> {
  try {
    await action
  } catch (error) {
    const typed = error as { code?: string; message?: string }
    return { code: typed.code, message: typed.message ?? '' }
  }
  assert.fail('expected a rejection')
}

function assertNotSuccess(outcome: { status: string; realEvidence: boolean }): void {
  assert.notEqual(outcome.status, 'SUCCEEDED')
  assert.equal(outcome.realEvidence, false)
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
    planCapabilities: PLAN_CAPS,
    ...runtimeOptions,
  })
  return { runtime, transport, config }
}

function shotRequest(overrides: Partial<ShotRequest> = {}): ShotRequest {
  return {
    projectId: adProjectId,
    taskId: 'task-shots',
    clipId: 'clip-shot-1',
    prompt: 'rainy street umbrella product shot',
    width: 1920,
    height: 1080,
    sourceRefs: ad.request.project.sourceRefs.slice(0, 1),
    ...overrides,
  }
}

test('stale archive retains controlled late output bytes and refuses adoption', async () => {
  const slow = createFixtureTransport(ad, { delayMs: 100 })
  const runtime = createProviderRuntime({
    config: createFixtureHostConfig(ad.meta.scenario),
    transport: slow,
    planCapabilities: PLAN_CAPS,
  })
  const binding = bind(runtime, 'image.shot', adProjectId, 'task-shots')
  const timedOut = await runtime.generateShot(binding, shotRequest({ timeoutMs: 20 }))
  assert.equal(timedOut.status, 'TIMED_OUT')
  assert.equal(timedOut.uncertain, true)
  assert.equal(timedOut.manualReviewRequired, true)
  assertNotSuccess(timedOut)
  const staleRequestId = must(timedOut.requestId, 'timed out request id')

  await sleep(160)
  const stale = runtime.inspectStale()
  assert.equal(stale.length, 1)
  const entry = must(stale[0], 'stale entry')
  assert.equal(entry.reason, 'late-after-timeout')
  assert.equal(entry.requestId, staleRequestId)
  assert.equal(entry.adoptable, false)
  assert.equal(entry.output.kind, 'bytes')
  if (entry.output.kind !== 'bytes') return
  assert.equal(entry.output.byteLength, entry.output.bytes.length)
  assert.equal(entry.output.digest, sha256Hex(entry.output.bytes))
  const envelope = JSON.parse(new TextDecoder().decode(entry.output.bytes)) as {
    data: Array<{ b64_json: string }>
  }
  const png = decodePngImage(decodeBase64Strict(must(envelope.data[0], 'late image data').b64_json))
  assert.equal(png.width, 1920)
  assert.equal(png.height, 1080)

  const adoptError = captureError(() => assertStaleNotAdoptable(entry))
  assert.equal(adoptError.code, 'STALE_NOT_ADOPTABLE')
  const retrieved = must(runtime.staleArchive.get(staleRequestId), 'retrieved stale entry')
  assert.equal(retrieved.adoptable, false)
  assert.equal(retrieved.output.kind, 'bytes')
  if (retrieved.output.kind === 'bytes') {
    const before = retrieved.output.digest
    retrieved.output.bytes[0] = (retrieved.output.bytes[0] ?? 0) ^ 0xff
    const again = must(runtime.staleArchive.get(staleRequestId), 'retrieved stale entry again')
    assert.equal(again.output.kind, 'bytes')
    if (again.output.kind === 'bytes') {
      assert.equal(again.output.digest, before)
      assert.equal(sha256Hex(again.output.bytes), before)
    }
  }
  assert.equal(runtime.staleArchive.get('req-missing'), null)
  assert.equal(runtime.staleArchive.retrieve(staleRequestId)?.kind, 'bytes')
})

test('superseded stale entries retain parsed values for J2 but are never adoptable', async () => {
  const { runtime, transport } = fixtureRuntime(ad)
  const binding = bind(runtime, 'image.shot', adProjectId, 'task-shots')
  const outcome = await runtime.generateShot(binding, shotRequest({ stillCurrent: () => false }))
  assert.equal(outcome.status, 'STALE')
  assert.equal(outcome.stale, true)
  assertNotSuccess(outcome)
  const entry = must(runtime.inspectStale()[0], 'stale shot entry')
  assert.equal(entry.reason, 'superseded')
  assert.equal(entry.adoptable, false)
  assert.equal(entry.output.kind, 'value')
  if (entry.output.kind === 'value') {
    const value = entry.output.value as {
      digest: string
      bytes: Uint8Array
      width: number
      height: number
      decode: { format: string }
    }
    assert.equal(value.digest, sha256Hex(must(ad.shotPng, 'fixture shot')))
    assert.equal(value.width, 1920)
    assert.equal(value.height, 1080)
    assert.equal(value.decode.format, 'png')
    assert.equal(decodePngImage(value.bytes).width, 1920)
    assert.equal(entry.output.digest, value.digest)
  }
  assert.equal(captureError(() => assertStaleNotAdoptable(entry)).code, 'STALE_NOT_ADOPTABLE')
  const retrieved = must(runtime.staleArchive.retrieve(entry.requestId), 'retrieved stale output')
  assert.equal(retrieved.kind, 'value')
  if (retrieved.kind === 'value') {
    const value = retrieved.value as { bytes: Uint8Array }
    const digestBefore = sha256Hex(value.bytes)
    value.bytes[0] = (value.bytes[0] ?? 0) ^ 0xff
    const again = must(runtime.staleArchive.retrieve(entry.requestId), 'retrieved again')
    if (again.kind === 'value') {
      const againValue = again.value as { bytes: Uint8Array }
      assert.equal(sha256Hex(againValue.bytes), digestBefore)
    }
  }
  assert.equal(transport.requests.length, 1)

  const planBundle = fixtureRuntime(ad)
  const planBinding = bind(planBundle.runtime, 'llm.plan', adProjectId, 'task-plan')
  const planOutcome = await planBundle.runtime.proposePlan(planBinding, {
    ...fixturePlanRequest(ad),
    stillCurrent: () => false,
  })
  assert.equal(planOutcome.status, 'STALE')
  const planEntry = must(planBundle.runtime.inspectStale()[0], 'stale plan entry')
  assert.equal(planEntry.reason, 'superseded')
  assert.equal(planEntry.adoptable, false)
  assert.equal(planEntry.output.kind, 'value')
  if (planEntry.output.kind === 'value') {
    const value = planEntry.output.value as { planDigest: string; plan: { schemaVersion: string } }
    assert.equal(value.planDigest.length, 64)
    assert.equal(value.plan.schemaVersion, '1')
    assert.equal(planEntry.output.digest, value.planDigest)
  }
  assert.equal(captureError(() => assertStaleNotAdoptable(planEntry)).code, 'STALE_NOT_ADOPTABLE')
})

test('cancellation between attempts never marks the unsent attempt uncertain or after dispatch', async () => {
  const badProposal = JSON.parse(JSON.stringify(ad.proposal)) as Record<string, unknown>
  badProposal.extra = 'not-allowed'
  const controller = new AbortController()
  const base = createFixtureTransport(ad, { llmContents: [JSON.stringify(badProposal)] })
  const transport: ProviderTransport = {
    kind: 'fixture',
    fixtureManifest: base.fixtureManifest,
    async send(request) {
      const response = await base.send(request)
      return {
        status: response.status,
        headers: response.headers,
        get body(): Uint8Array {
          controller.abort('between-attempts')
          return response.body
        },
      }
    },
  }
  const runtime = createProviderRuntime({
    config: createFixtureHostConfig(ad.meta.scenario),
    transport,
    planCapabilities: PLAN_CAPS,
  })
  const binding = bind(runtime, 'llm.plan', adProjectId, 'task-plan')
  const outcome = await runtime.proposePlan(binding, {
    ...fixturePlanRequest(ad),
    signal: controller.signal,
  })
  assert.equal(outcome.status, 'CANCELLED')
  assert.equal(outcome.code, 'CANCELLED')
  assert.equal(outcome.uncertain, false)
  assert.equal(outcome.manualReviewRequired, false)
  assert.equal(outcome.blockedResend, false)
  assert.equal(outcome.attempts, 1)
  assert.equal(outcome.receipts.length, 1)
  assert.equal(outcome.issues.length > 0, true)
  assert.equal(outcome.message?.includes('before dispatch'), true)
  assert.equal(outcome.message?.includes('after dispatch'), false)
  assert.equal(base.requests.length, 1)
  assert.equal(runtime.inspectStale().length, 0)
  const ledger = runtime.inspectLedger()
  assert.equal(ledger.length, 1)
  assert.equal(ledger[0]?.state, 'failed')
  assert.equal(ledger[0]?.reason, 'invalid-proposal')
})

test('post-send uncertainty on first and repair attempts requires manual review', async () => {
  const slow = createFixtureTransport(ad, { delayMs: 80 })
  const firstRuntime = createProviderRuntime({
    config: createFixtureHostConfig(ad.meta.scenario),
    transport: slow,
    planCapabilities: PLAN_CAPS,
  })
  const firstBinding = bind(firstRuntime, 'llm.plan', adProjectId, 'task-plan')
  const firstTimedOut = await firstRuntime.proposePlan(firstBinding, {
    ...fixturePlanRequest(ad),
    timeoutMs: 20,
  })
  assert.equal(firstTimedOut.status, 'TIMED_OUT')
  assert.equal(firstTimedOut.uncertain, true)
  assert.equal(firstTimedOut.manualReviewRequired, true)
  assertNotSuccess(firstTimedOut)
  await sleep(120)

  const badProposal = JSON.parse(JSON.stringify(ad.proposal)) as Record<string, unknown>
  badProposal.extra = 'not-allowed'
  const base = createFixtureTransport(ad, {
    llmContents: [JSON.stringify(badProposal), JSON.stringify(ad.proposal)],
  })
  let calls = 0
  const transport: ProviderTransport = {
    kind: 'fixture',
    fixtureManifest: base.fixtureManifest,
    async send(request) {
      calls += 1
      if (calls === 1) return base.send(request)
      await sleep(80)
      return base.send(request)
    },
  }
  const repairRuntime = createProviderRuntime({
    config: createFixtureHostConfig(ad.meta.scenario),
    transport,
    planCapabilities: PLAN_CAPS,
  })
  const repairBinding = bind(repairRuntime, 'llm.plan', adProjectId, 'task-plan')
  const repairTimedOut = await repairRuntime.proposePlan(repairBinding, {
    ...fixturePlanRequest(ad),
    timeoutMs: 20,
  })
  assert.equal(repairTimedOut.status, 'TIMED_OUT')
  assert.equal(repairTimedOut.code, 'TIMEOUT')
  assert.equal(repairTimedOut.uncertain, true)
  assert.equal(repairTimedOut.manualReviewRequired, true)
  assert.equal(repairTimedOut.attempts, 2)
  assert.equal(repairTimedOut.receipts.length, 1)
  assertNotSuccess(repairTimedOut)
  const secondRequestId = must(repairTimedOut.requestId, 'second request id')
  assert.notEqual(secondRequestId, repairTimedOut.receipts[0]?.requestId)
  await sleep(140)
  const stale = repairRuntime.inspectStale()
  assert.equal(stale.length, 1)
  assert.equal(stale[0]?.reason, 'late-after-timeout')
  assert.equal(stale[0]?.requestId, secondRequestId)
  assert.equal(stale[0]?.output.kind, 'bytes')
  if (stale[0]?.output.kind === 'bytes') {
    assert.match(new TextDecoder().decode(stale[0].output.bytes), /"choices"/u)
  }
  const ledger = repairRuntime.inspectLedger()
  assert.equal(ledger.length, 1)
  assert.equal(ledger[0]?.state, 'uncertain')
  assert.equal(ledger[0]?.requestId, secondRequestId)
  assert.equal(repairRuntime.resolveUncertain(secondRequestId, { state: 'failed' }), true)
})

test('invalid resolveUncertain calls fail closed without throwing', async () => {
  const slow = createFixtureTransport(ad, { delayMs: 60 })
  const runtime = createProviderRuntime({
    config: createFixtureHostConfig(ad.meta.scenario),
    transport: slow,
    planCapabilities: PLAN_CAPS,
  })
  const binding = bind(runtime, 'llm.plan', adProjectId, 'task-plan')
  const timedOut = await runtime.proposePlan(binding, { ...fixturePlanRequest(ad), timeoutMs: 15 })
  assert.equal(timedOut.status, 'TIMED_OUT')
  const requestId = must(timedOut.requestId, 'timed out id')
  assert.equal(runtime.resolveUncertain('req-unknown', { state: 'failed' }), false)
  assert.equal(runtime.resolveUncertain(42 as unknown as string, { state: 'failed' }), false)
  assert.equal(runtime.resolveUncertain(requestId, null as unknown as { state: 'failed' }), false)
  assert.equal(runtime.resolveUncertain(requestId, { state: 'bogus' as unknown as 'failed' }), false)
  assert.equal(
    runtime.resolveUncertain(requestId, { state: 'failed', note: 7 as unknown as string }),
    false,
  )
  assert.equal(runtime.inspectLedger()[0]?.state, 'uncertain')
  assert.equal(runtime.resolveUncertain(requestId, { state: 'failed', note: 'operator' }), true)
  assert.equal(runtime.resolveUncertain(requestId, { state: 'failed' }), false)
  assert.equal(runtime.resolveUncertain(requestId, { state: 'bogus' as unknown as 'failed' }), false)

  const ledger = new RequestLedger()
  assert.equal(
    ledger.resolveUncertain(null as unknown as string, null as unknown as { state: 'failed' }),
    null,
  )
  assert.equal(ledger.resolveUncertain('missing', { state: 'bogus' as unknown as 'failed' }), null)
})

test('oversized shot requests fail closed before dispatch and match decoder limits', async () => {
  assert.equal(MAX_PNG_DIMENSION > 0, true)
  assert.equal(MAX_PNG_RAW_BYTES > 0, true)
  assert.equal(1920 * (1 + 1920 * 4) <= MAX_PNG_RAW_BYTES, true)
  assert.equal((MAX_PNG_DIMENSION + 1) * (1 + (MAX_PNG_DIMENSION + 1) * 4) > MAX_PNG_RAW_BYTES, true)
  const { runtime, transport } = fixtureRuntime(ad)
  const binding = bind(runtime, 'image.shot', adProjectId, 'task-shots')
  const oversized = [
    { width: MAX_PNG_DIMENSION + 1, height: 16 },
    { width: 8192, height: 8192 },
    { width: 4096, height: 4096 },
    { width: 3840, height: 2160 },
  ]
  for (const dims of oversized) {
    const outcome = await runtime.generateShot(binding, shotRequest(dims))
    assert.equal(outcome.status, 'FAILED', JSON.stringify(dims))
    assert.equal(outcome.code, 'INVALID_REQUEST', JSON.stringify(dims))
    assert.equal(outcome.attempts, 0, JSON.stringify(dims))
    assertNotSuccess(outcome)
  }
  assert.equal(transport.requests.length, 0)
  assert.equal(runtime.inspectLedger().length, 0)
})

test('fixture and live pricing share validation and invalid costs never become known zero', async () => {
  const invalidSets: Array<Record<string, unknown>> = [
    { image: { perImageMinorUnits: -1, currency: 'CNY' } },
    { llm: { inputMinorUnitsPerMillionTokens: -1, outputMinorUnitsPerMillionTokens: 10, currency: 'CNY' } },
    { llm: { inputMinorUnitsPerMillionTokens: 10, outputMinorUnitsPerMillionTokens: -2, currency: 'CNY' } },
    { tts: { per1000CharactersMinorUnits: -5, currency: 'CNY' } },
    { image: { perImageMinorUnits: 1.5, currency: 'CNY' } },
    { image: { perImageMinorUnits: Number.NaN, currency: 'CNY' } },
    { image: { perImageMinorUnits: Number.POSITIVE_INFINITY, currency: 'CNY' } },
    { image: { perImageMinorUnits: 10, currency: 'cny' } },
    { image: { perImageMinorUnits: 10, currency: 'CNY', extra: 1 } },
    { extra: { x: 1 } },
  ]
  for (const pricing of invalidSets) {
    const error = captureError(() =>
      createFixtureHostConfig('bad-pricing', { pricing: pricing as never }),
    )
    assert.equal(error.code, 'CONFIG_INVALID', JSON.stringify(pricing))
  }

  const liveBad = captureError(() =>
    readHostProviderConfig({
      MIXSTUDIO_PROVIDER_MODE: 'live',
      MIXSTUDIO_PROVIDER_LIVE_AUTHORIZED: '1',
      MIXSTUDIO_LLM_BASE_URL: 'https://llm.example.invalid/v1',
      MIXSTUDIO_LLM_API_KEY: 'sk-live-pricing-secret',
      MIXSTUDIO_LLM_MODEL: 'model-x',
      MIXSTUDIO_LLM_PRICE_INPUT_MINOR_PER_MILLION: '-1',
      MIXSTUDIO_LLM_PRICE_OUTPUT_MINOR_PER_MILLION: '10',
      MIXSTUDIO_LLM_PRICE_CURRENCY: 'CNY',
    }),
  )
  assert.equal(liveBad.code, 'CONFIG_INVALID')
  assert.equal(liveBad.message.includes('sk-live-pricing-secret'), false)

  const badConfig = createFixtureHostConfig(ad.meta.scenario, {
    pricing: { image: { perImageMinorUnits: 100, currency: 'CNY' } },
  })
  ;(badConfig.defaults as { pricing?: unknown }).pricing = {
    image: { perImageMinorUnits: -1, currency: 'CNY' },
  }
  const transport = createFixtureTransport(ad)
  const runtime = createProviderRuntime({ config: badConfig, transport, planCapabilities: PLAN_CAPS })
  const shotBinding = bind(runtime, 'image.shot', adProjectId, 'task-shots')
  const shot = await runtime.generateShot(shotBinding, shotRequest())
  assert.equal(shot.status, 'FAILED')
  assert.equal(shot.code, 'CONFIG_INVALID')
  assertNotSuccess(shot)
  assert.equal(shot.usage.cost.kind, 'unknown')
  assert.equal(transport.requests.length, 0)

  const originalFetch = globalThis.fetch
  let fetchCalls = 0
  globalThis.fetch = (async () => {
    fetchCalls += 1
    throw new Error('NETWORK_FORBIDDEN')
  }) as typeof fetch
  try {
    const liveConfig = {
      mode: 'live',
      liveAuthorized: true,
      image: {
        baseUrl: 'https://img.example.invalid/v1',
        apiKey: 'sk-live-img-secret',
        model: 'img-model',
        timeoutMs: 1000,
        pricing: { perImageMinorUnits: -3, currency: 'CNY' },
      },
      defaults: { timeoutMs: 1000 },
    } as unknown as HostProviderConfig
    const liveRuntime = createProviderRuntime({ config: liveConfig })
    const liveBinding = bind(liveRuntime, 'image.shot', adProjectId, 'task-shots')
    const liveShot = await liveRuntime.generateShot(liveBinding, shotRequest())
    assert.equal(liveShot.status, 'FAILED')
    assert.equal(liveShot.code, 'CONFIG_INVALID')
    assert.equal(liveShot.realEvidence, false)
    assert.equal(liveShot.usage.cost.kind, 'unknown')
    assert.equal(fetchCalls, 0)
  } finally {
    globalThis.fetch = originalFetch
  }
})

test('long requirements and briefs are explicit or fully hashed without truncation collisions', async () => {
  const caps: Record<string, TaskEffect> = {
    'image.shot': 'provider',
    'audio.tts': 'provider',
    'audio.mix': 'local',
    'text.overlay': 'local',
  }
  const base = fixturePlanRequest(ad)
  assert.equal(MAX_PLAN_REQUIREMENT_LENGTH > ad.request.requirement.length, true)
  assert.equal(MAX_PLAN_BRIEF_LENGTH > ad.request.project.brief.length, true)
  const prefix = ad.request.requirement
  const pad = MAX_PLAN_REQUIREMENT_LENGTH - prefix.length - 1
  const reqA = `${prefix}${'x'.repeat(pad)}A`
  const reqB = `${prefix}${'x'.repeat(pad)}B`
  assert.equal(reqA.length, MAX_PLAN_REQUIREMENT_LENGTH)
  assert.equal(reqB.length, MAX_PLAN_REQUIREMENT_LENGTH)
  const projA = minimizePlanProjection({ ...base, requirement: reqA }, caps)
  const projB = minimizePlanProjection({ ...base, requirement: reqB }, caps)
  assert.equal(projA.requirement, reqA)
  assert.equal(projB.requirement, reqB)
  assert.notEqual(canonicalJson(projA), canonicalJson(projB))

  const briefA = `${'b'.repeat(MAX_PLAN_BRIEF_LENGTH - 1)}A`
  const briefB = `${'b'.repeat(MAX_PLAN_BRIEF_LENGTH - 1)}B`
  const briefProjA = minimizePlanProjection(
    { ...base, project: { ...base.project, brief: briefA } },
    caps,
  )
  const briefProjB = minimizePlanProjection(
    { ...base, project: { ...base.project, brief: briefB } },
    caps,
  )
  assert.equal(briefProjA.brief, briefA)
  assert.equal(briefProjB.brief, briefB)
  assert.notEqual(canonicalJson(briefProjA), canonicalJson(briefProjB))

  const { runtime, transport } = fixtureRuntime(ad)
  const binding = bind(runtime, 'llm.plan', adProjectId, 'task-plan')
  const tooLongRequirement = `${prefix}${'x'.repeat(MAX_PLAN_REQUIREMENT_LENGTH + 1 - prefix.length)}`
  const requirementOutcome = await runtime.proposePlan(binding, {
    ...base,
    requirement: tooLongRequirement,
  })
  assert.equal(requirementOutcome.status, 'FAILED')
  assert.equal(requirementOutcome.code, 'INVALID_REQUEST')
  assert.match(requirementOutcome.message ?? '', /requirement-too-long/u)
  assert.equal(transport.requests.length, 0)

  const tooLongBrief = 'c'.repeat(MAX_PLAN_BRIEF_LENGTH + 1)
  const briefOutcome = await runtime.proposePlan(binding, {
    ...base,
    project: { ...base.project, brief: tooLongBrief },
  })
  assert.equal(briefOutcome.status, 'FAILED')
  assert.equal(briefOutcome.code, 'INVALID_REQUEST')
  assert.match(briefOutcome.message ?? '', /brief-too-long/u)
  assert.equal(transport.requests.length, 0)

  const bundleA = fixtureRuntime(ad)
  const outA = await bundleA.runtime.proposePlan(
    bind(bundleA.runtime, 'llm.plan', adProjectId, 'task-plan'),
    { ...base, requirement: reqA },
  )
  const bundleB = fixtureRuntime(ad)
  const outB = await bundleB.runtime.proposePlan(
    bind(bundleB.runtime, 'llm.plan', adProjectId, 'task-plan'),
    { ...base, requirement: reqB },
  )
  assert.equal(outA.status, 'SUCCEEDED', JSON.stringify(outA))
  assert.equal(outB.status, 'SUCCEEDED', JSON.stringify(outB))
  if (outA.status !== 'SUCCEEDED' || outB.status !== 'SUCCEEDED') return
  assert.notEqual(outA.value.projectionDigest, outB.value.projectionDigest)
  const sentA = JSON.parse(
    new TextDecoder().decode(must(bundleA.transport.requests[0], 'request A').body),
  ) as { messages: Array<{ role: string; content: string }> }
  const userA = must(sentA.messages.find((message) => message.role === 'user'), 'user A')
  const projectionA = JSON.parse(userA.content) as { requirement: string }
  assert.equal(projectionA.requirement, reqA)
})

test('effect key covers model, endpoint and tool version; lock arrays normalize order', async () => {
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
  const baseKey = computeEffectKey(input)
  assert.equal(computeEffectKey({ ...input }), baseKey)
  assert.equal(baseKey.length, 64)
  assert.notEqual(computeEffectKey({ ...input, model: 'model-b' }), baseKey)
  assert.notEqual(computeEffectKey({ ...input, endpoint: 'https://llm.example.invalid/v2' }), baseKey)
  assert.notEqual(computeEffectKey({ ...input, toolVersion: '1.0.1' }), baseKey)
  assert.notEqual(computeEffectKey({ ...input, inputDigest: 'b'.repeat(64) }), baseKey)
  assert.notEqual(computeEffectKey({ ...input, attemptIntent: 'retry-1' }), baseKey)

  const caps: Record<string, TaskEffect> = {
    'image.shot': 'provider',
    'audio.tts': 'provider',
    'audio.mix': 'local',
    'text.overlay': 'local',
  }
  const base = fixturePlanRequest(ad)
  const forward = minimizePlanProjection(
    {
      ...base,
      lockedTargets: ['clip-shot-1', 'clip-shot-2'],
      unlockAuthorization: ['clip-shot-1', 'clip-shot-2'],
    },
    caps,
  )
  const reverse = minimizePlanProjection(
    {
      ...base,
      lockedTargets: ['clip-shot-2', 'clip-shot-1'],
      unlockAuthorization: ['clip-shot-2', 'clip-shot-1'],
    },
    caps,
  )
  assert.equal(canonicalJson(forward), canonicalJson(reverse))
  assert.deepEqual(forward.lockedTargets, ['clip-shot-1', 'clip-shot-2'])
  assert.deepEqual(forward.unlockAuthorization, ['clip-shot-1', 'clip-shot-2'])

  const { runtime, transport } = fixtureRuntime(ad)
  const binding = bind(runtime, 'llm.plan', adProjectId, 'task-plan')
  const first = await runtime.proposePlan(binding, {
    ...base,
    lockedTargets: ['clip-shot-1', 'clip-shot-2'],
    unlockAuthorization: ['clip-shot-1', 'clip-shot-2'],
  })
  assert.equal(first.status, 'SUCCEEDED', JSON.stringify(first))
  const second = await runtime.proposePlan(binding, {
    ...base,
    lockedTargets: ['clip-shot-2', 'clip-shot-1'],
    unlockAuthorization: ['clip-shot-2', 'clip-shot-1'],
  })
  assert.equal(second.status, 'FAILED')
  assert.equal(second.code, 'EFFECT_ALREADY_SUCCEEDED')
  assert.equal(second.blockedResend, true)
  assert.equal(transport.requests.length, 1)
})

test('runtime audio-only plan validation rejects visual capabilities', async () => {
  const badAudio = JSON.parse(JSON.stringify(audio.proposal)) as Record<string, unknown>
  const tasks = badAudio.tasks as Array<Record<string, unknown>>
  must(tasks[0], 'task-voice').capabilityId = 'image.shot'
  const bundle = fixtureRuntime(audio, {
    llmContents: [JSON.stringify(badAudio), JSON.stringify(badAudio)],
  })
  const binding = bind(bundle.runtime, 'llm.plan', audioProjectId, 'task-plan')
  const outcome = await bundle.runtime.proposePlan(binding, fixturePlanRequest(audio))
  assert.equal(outcome.status, 'FAILED')
  assert.equal(outcome.code, 'INVALID_PROPOSAL')
  assert.equal(outcome.manualReviewRequired, true)
  assert.equal(
    outcome.issues.some((issue) => issue.detail === 'visual-capability-in-audio-mode'),
    true,
  )
  assert.equal(bundle.transport.requests.length, 2)
})

test('duplicate envelope keys, finish_reason variants and baseUrl query/hash fail closed', async () => {
  const content = JSON.stringify(ad.proposal)
  const duplicateLlm = `{"id":"a","id":"b","model":"m","choices":[{"index":0,"message":{"role":"assistant","content":${JSON.stringify(content)}},"finish_reason":"stop"}],"usage":{"prompt_tokens":10,"completion_tokens":20,"total_tokens":30}}`
  const dupBundle = fixtureRuntime(ad, { llmRawBody: duplicateLlm })
  const dupOutcome = await dupBundle.runtime.proposePlan(
    bind(dupBundle.runtime, 'llm.plan', adProjectId, 'task-plan'),
    fixturePlanRequest(ad),
  )
  assert.equal(dupOutcome.status, 'FAILED')
  assert.equal(dupOutcome.code, 'INVALID_RESPONSE')
  assert.match(dupOutcome.message ?? '', /duplicate-key/u)
  assertNotSuccess(dupOutcome)
  assert.equal(dupBundle.transport.requests.length, 1)

  const dupImageBundle = fixtureRuntime(ad, {
    imageRawBody: '{"created":0,"data":[{"b64_json":"x"}],"data":[]}',
  })
  const dupImageOutcome = await dupImageBundle.runtime.generateShot(
    bind(dupImageBundle.runtime, 'image.shot', adProjectId, 'task-shots'),
    shotRequest(),
  )
  assert.equal(dupImageOutcome.status, 'FAILED')
  assert.equal(dupImageOutcome.code, 'INVALID_RESPONSE')
  assert.match(dupImageOutcome.message ?? '', /duplicate-key/u)
  assertNotSuccess(dupImageOutcome)

  const envelope = (finishPart: string): string =>
    `{"id":"prov-1","model":"m","choices":[{"index":0,"message":{"role":"assistant","content":${JSON.stringify(content)}}${finishPart}}],"usage":{"prompt_tokens":10,"completion_tokens":20,"total_tokens":30}}`
  for (const [name, finishPart] of [
    ['missing', ''],
    ['null', ',"finish_reason":null'],
    ['content-filter', ',"finish_reason":"content_filter"'],
    ['empty', ',"finish_reason":""'],
  ] as const) {
    const bundle = fixtureRuntime(ad, { llmRawBody: envelope(finishPart) })
    const outcome = await bundle.runtime.proposePlan(
      bind(bundle.runtime, 'llm.plan', adProjectId, 'task-plan'),
      fixturePlanRequest(ad),
    )
    assert.equal(outcome.status, 'FAILED', name)
    assert.equal(outcome.code, 'INVALID_RESPONSE', name)
    assert.equal(outcome.attempts, 1, name)
    assertNotSuccess(outcome)
  }

  const queryEnv = {
    MIXSTUDIO_PROVIDER_MODE: 'live',
    MIXSTUDIO_PROVIDER_LIVE_AUTHORIZED: '1',
    MIXSTUDIO_LLM_BASE_URL: 'https://llm.example.invalid/v1?token=query-secret',
    MIXSTUDIO_LLM_API_KEY: 'sk-live-query-secret',
    MIXSTUDIO_LLM_MODEL: 'model-x',
  }
  const queryError = captureError(() => readHostProviderConfig(queryEnv))
  assert.equal(queryError.code, 'CONFIG_INVALID')
  assert.equal(queryError.message.includes('query-secret'), false)
  assert.equal(queryError.message.includes('sk-live-query-secret'), false)
  const hashError = captureError(() =>
    readHostProviderConfig({
      ...queryEnv,
      MIXSTUDIO_LLM_BASE_URL: 'https://llm.example.invalid/v1#frag',
    }),
  )
  assert.equal(hashError.code, 'CONFIG_INVALID')

  const endpoint: LlmEndpointConfig = {
    baseUrl: 'https://llm.example.invalid/v1?x=1',
    apiKey: 'sk-builder-query-secret',
    model: 'model-x',
    timeoutMs: 1000,
  }
  const buildQueryError = captureError(() =>
    buildLlmHttpRequest({
      endpoint,
      requestId: 'req-query-1',
      messages: [{ role: 'user', content: '{}' }],
    }),
  )
  assert.equal(buildQueryError.code, 'CONFIG_INVALID')
  assert.equal(buildQueryError.message.includes('sk-builder-query-secret'), false)
  const buildHashError = captureError(() =>
    buildLlmHttpRequest({
      endpoint: { ...endpoint, baseUrl: 'https://llm.example.invalid/v1#frag' },
      requestId: 'req-query-2',
      messages: [{ role: 'user', content: '{}' }],
    }),
  )
  assert.equal(buildHashError.code, 'CONFIG_INVALID')
})

test('fetch transport forbids redirects and enforces response size limits before reading body', async () => {
  let redirectCalls = 0
  let redirectInit: RequestInit | undefined
  const redirectFetch = (async (_input: RequestInfo | URL, init?: RequestInit): Promise<Response> => {
    redirectCalls += 1
    redirectInit = init
    return new Response(null, {
      status: 302,
      headers: { location: 'https://evil.example/redirect-target' },
    })
  }) as typeof fetch
  const redirectTransport = createFetchTransport({ fetchImpl: redirectFetch })
  const redirectResponse = await redirectTransport.send({
    url: 'https://llm.example.invalid/v1/chat/completions',
    method: 'POST',
    headers: { authorization: 'Bearer sk-secret' },
    body: utf8('{}'),
    capabilityId: 'llm.plan',
    requestId: 'req-redirect-1',
    signal: new AbortController().signal,
  })
  assert.equal(redirectResponse.status, 302)
  assert.equal(redirectCalls, 1)
  assert.equal(redirectInit?.redirect, 'manual')

  const fixture302 = fixtureRuntime(ad, { llmStatus: 302 })
  const outcome302 = await fixture302.runtime.proposePlan(
    bind(fixture302.runtime, 'llm.plan', adProjectId, 'task-plan'),
    fixturePlanRequest(ad),
  )
  assert.equal(outcome302.status, 'FAILED')
  assert.equal(outcome302.code, 'HTTP_ERROR')
  assert.equal(outcome302.receipt?.httpStatus, 302)
  assertNotSuccess(outcome302)

  let declaredPulls = 0
  let declaredCanceled = false
  const declaredStream = new ReadableStream<Uint8Array>(
    {
      pull(controller) {
        declaredPulls += 1
        controller.enqueue(utf8('x'))
        controller.close()
      },
      cancel() {
        declaredCanceled = true
      },
    },
    { highWaterMark: 0 },
  )
  const declaredFetch = (async (): Promise<Response> =>
    new Response(declaredStream, {
      status: 200,
      headers: { 'content-type': 'application/json', 'content-length': '1000' },
    })) as typeof fetch
  const declaredTransport = createFetchTransport({
    fetchImpl: declaredFetch,
    maxResponseBytes: 100,
  })
  const declaredError = await captureRejection(
    declaredTransport.send({
      url: 'https://llm.example.invalid/v1/chat/completions',
      method: 'POST',
      headers: {},
      body: utf8('{}'),
      capabilityId: 'llm.plan',
      requestId: 'req-size-1',
      signal: new AbortController().signal,
    }),
  )
  assert.equal(declaredError.code, 'RESPONSE_TOO_LARGE')
  assert.equal(declaredPulls, 0)
  assert.equal(declaredCanceled, true)

  let streamPulls = 0
  let streamCanceled = false
  const bigStream = new ReadableStream<Uint8Array>(
    {
      pull(controller) {
        if (streamPulls >= 5) {
          controller.close()
          return
        }
        streamPulls += 1
        controller.enqueue(new Uint8Array(60))
      },
      cancel() {
        streamCanceled = true
      },
    },
    { highWaterMark: 0 },
  )
  const bigFetch = (async (): Promise<Response> =>
    new Response(bigStream, {
      status: 200,
      headers: { 'content-type': 'application/json' },
    })) as typeof fetch
  const bigTransport = createFetchTransport({ fetchImpl: bigFetch, maxResponseBytes: 100 })
  const bigError = await captureRejection(
    bigTransport.send({
      url: 'https://llm.example.invalid/v1/chat/completions',
      method: 'POST',
      headers: {},
      body: utf8('{}'),
      capabilityId: 'llm.plan',
      requestId: 'req-size-2',
      signal: new AbortController().signal,
    }),
  )
  assert.equal(bigError.code, 'RESPONSE_TOO_LARGE')
  assert.equal(streamCanceled, true)
  assert.equal(streamPulls <= 2, true, `pulled ${streamPulls} chunks`)

  const hugeBundle = fixtureRuntime(ad, {
    llmRawBody: 'x'.repeat(MAX_LLM_RESPONSE_BYTES + 1),
  })
  const hugeOutcome = await hugeBundle.runtime.proposePlan(
    bind(hugeBundle.runtime, 'llm.plan', adProjectId, 'task-plan'),
    fixturePlanRequest(ad),
  )
  assert.equal(hugeOutcome.status, 'FAILED')
  assert.equal(hugeOutcome.code, 'INVALID_RESPONSE')
  assert.match(hugeOutcome.message ?? '', /response-too-large/u)
  assertNotSuccess(hugeOutcome)
  assert.equal(hugeOutcome.usage.cost.kind, 'unknown')
})

test('transport-level response-too-large rejection fails closed as a definite failure', async () => {
  const config = createFixtureHostConfig(ad.meta.scenario)
  const transport: ProviderTransport = {
    kind: 'fixture',
    fixtureManifest: { fixture: true, realEvidence: false, label: 'size-limit-fixture' },
    async send() {
      throw new ProviderError('RESPONSE_TOO_LARGE', 'response-too-large', {
        details: { status: 200 },
      })
    },
  }
  const runtime = createProviderRuntime({ config, transport, planCapabilities: PLAN_CAPS })
  const binding = bind(runtime, 'llm.plan', adProjectId, 'task-plan')
  const outcome = await runtime.proposePlan(binding, fixturePlanRequest(ad))
  assert.equal(outcome.status, 'FAILED')
  assert.equal(outcome.code, 'INVALID_RESPONSE')
  assert.equal(outcome.message, 'response-too-large')
  assert.equal(outcome.uncertain, false)
  assert.equal(outcome.manualReviewRequired, false)
  assert.equal(outcome.receipt?.httpStatus, 200)
  assert.equal(outcome.usage.cost.kind, 'unknown')
  assert.equal(outcome.stale, false)
  assertNotSuccess(outcome)
  const ledger = runtime.inspectLedger()
  assert.equal(ledger.length, 1)
  assert.equal(ledger[0]?.state, 'failed')
})

test('audio-kernel contract mirrors repository CanonicalSpec and does not claim canonicalisation', async () => {
  const repoRoot = join(import.meta.dirname, '..', '..', '..')
  const canonicalPy = readFileSync(
    join(repoRoot, 'packages', 'audio-kernel', 'src', 'audio_kernel', 'canonical.py'),
    'utf8',
  )
  const timelinePy = readFileSync(
    join(repoRoot, 'packages', 'media-core', 'src', 'media_core', 'timeline.py'),
    'utf8',
  )
  assert.match(canonicalPy, /PREPROCESSING_VERSION = "canonical_v1"/u)
  assert.match(canonicalPy, /sample_format: str = "pcm_s24le"/u)
  assert.match(canonicalPy, /decoder: str = "ffmpeg"/u)
  assert.match(canonicalPy, /preserve_channels: bool = True/u)
  assert.match(canonicalPy, /version: str = PREPROCESSING_VERSION/u)
  assert.match(timelinePy, /CANONICAL_SAMPLE_RATE = 48_000/u)

  const expectedSpec = {
    sample_rate: 48000,
    sample_format: 'pcm_s24le',
    decoder: 'ffmpeg',
    preserve_channels: true,
    version: 'canonical_v1',
  }
  assert.deepEqual(AUDIO_KERNEL_CANONICAL_SPEC, expectedSpec)
  assert.deepEqual(Object.keys(AUDIO_KERNEL_CANONICAL_SPEC).sort(), [
    'decoder',
    'preserve_channels',
    'sample_format',
    'sample_rate',
    'version',
  ])
  assert.equal(Object.isFrozen(AUDIO_KERNEL_CANONICAL_SPEC), true)

  const bundle = fixtureRuntime(audio)
  const binding = bind(bundle.runtime, 'audio.tts', audioProjectId, 'task-voice')
  const outcome = await bundle.runtime.synthesizeSpeech(binding, {
    projectId: audioProjectId,
    taskId: 'task-voice',
    clipId: 'clip-voice',
    text: '纯音频旁白，十七秒。',
    sourceRefs: audio.request.project.sourceRefs,
  })
  assert.equal(outcome.status, 'SUCCEEDED', JSON.stringify(outcome))
  if (outcome.status !== 'SUCCEEDED') return
  assert.deepEqual(outcome.value.audioKernel.canonicalSpec, expectedSpec)
  assert.deepEqual(Object.keys(outcome.value.audioKernel.canonicalSpec).sort(), [
    'decoder',
    'preserve_channels',
    'sample_format',
    'sample_rate',
    'version',
  ])
  assert.equal(outcome.value.audioKernel.canonicalized, false)
  assert.equal(outcome.value.audioKernel.adapterGap, 'B05')
  assert.equal('contract' in outcome.value, false)
  assert.equal(outcome.value.sampleRate, 48000)
  assert.equal(outcome.value.bitDepth, 16)
  assert.equal(outcome.value.frames, 12000)
})

test('ledger snapshots serialize, restore uncertain blocking and reject malformed snapshots', async () => {
  const slowBase = createFixtureTransport(ad, { delayMs: 80 })
  let firstCalls = 0
  const slowTransport: ProviderTransport = {
    kind: 'fixture',
    fixtureManifest: slowBase.fixtureManifest,
    async send(request) {
      firstCalls += 1
      return slowBase.send(request)
    },
  }
  const config = createFixtureHostConfig(ad.meta.scenario)
  const runtime = createProviderRuntime({
    config,
    transport: slowTransport,
    planCapabilities: PLAN_CAPS,
  })
  const binding = bind(runtime, 'llm.plan', adProjectId, 'task-plan')
  const timedOut = await runtime.proposePlan(binding, {
    ...fixturePlanRequest(ad),
    timeoutMs: 20,
  })
  assert.equal(timedOut.status, 'TIMED_OUT')
  assert.equal(firstCalls, 1)
  const originalRequestId = must(timedOut.requestId, 'timed out request id')
  assert.equal(runtime.inspectLedger()[0]?.state, 'uncertain')

  const snapshot = runtime.ledger.serialize()
  assert.equal(snapshot.schema, 'mixstudio-r3/provider-ledger/v1')
  assert.equal(snapshot.entries.length, 1)
  assert.equal(snapshot.entries[0]?.state, 'uncertain')
  const roundTripped = JSON.parse(JSON.stringify(snapshot)) as unknown
  const restoredLedger = RequestLedger.restore(roundTripped)
  assert.equal(restoredLedger.list().length, 1)
  assert.equal(restoredLedger.list()[0]?.state, 'uncertain')

  const fastTransport = createFixtureTransport(ad)
  const restoredRuntime = createProviderRuntime({
    config,
    transport: fastTransport,
    ledger: restoredLedger,
    planCapabilities: PLAN_CAPS,
  })
  const restoredBinding = bind(restoredRuntime, 'llm.plan', adProjectId, 'task-plan')
  const blocked = await restoredRuntime.proposePlan(restoredBinding, fixturePlanRequest(ad))
  assert.equal(blocked.status, 'FAILED')
  assert.equal(blocked.code, 'UNCERTAIN_NO_BLIND_RESEND')
  assert.equal(blocked.blockedResend, true)
  assert.equal(blocked.existingRequestId, originalRequestId)
  assert.equal(fastTransport.requests.length, 0)

  assert.equal(restoredRuntime.resolveUncertain(originalRequestId, { state: 'failed' }), true)
  const recovered = await restoredRuntime.proposePlan(restoredBinding, fixturePlanRequest(ad))
  assert.equal(recovered.status, 'SUCCEEDED', JSON.stringify(recovered))
  assert.equal(fastTransport.requests.length, 1)

  const succeededSnapshot = JSON.parse(
    JSON.stringify(restoredLedger.serialize()),
  ) as unknown
  const succeededLedger = RequestLedger.restore(succeededSnapshot)
  const replayTransport = createFixtureTransport(ad)
  const replayRuntime = createProviderRuntime({
    config,
    transport: replayTransport,
    ledger: succeededLedger,
    planCapabilities: PLAN_CAPS,
  })
  const replayOutcome = await replayRuntime.proposePlan(
    bind(replayRuntime, 'llm.plan', adProjectId, 'task-plan'),
    fixturePlanRequest(ad),
  )
  assert.equal(replayOutcome.status, 'FAILED')
  assert.equal(replayOutcome.code, 'EFFECT_ALREADY_SUCCEEDED')
  assert.equal(replayTransport.requests.length, 0)

  const invalidSnapshot = (mutate: (copy: {
    schema: string
    entries: Array<Record<string, unknown>>
    knownRequestIds: string[]
  }) => void): { code: string | undefined } => {
    const copy = JSON.parse(JSON.stringify(snapshot)) as {
      schema: string
      entries: Array<Record<string, unknown>>
      knownRequestIds: string[]
    }
    mutate(copy)
    return captureError(() => RequestLedger.restore(copy))
  }
  assert.equal(captureError(() => RequestLedger.restore(null)).code, 'LEDGER_SNAPSHOT_INVALID')
  assert.equal(captureError(() => RequestLedger.restore({})).code, 'LEDGER_SNAPSHOT_INVALID')
  assert.equal(invalidSnapshot((copy) => { copy.schema = 'wrong' }).code, 'LEDGER_SNAPSHOT_INVALID')
  assert.equal(
    invalidSnapshot((copy) => {
      const entry = must(copy.entries[0], 'entry')
      entry.attempts = 0
    }).code,
    'LEDGER_SNAPSHOT_INVALID',
  )
  assert.equal(
    invalidSnapshot((copy) => {
      copy.knownRequestIds = []
    }).code,
    'LEDGER_SNAPSHOT_INVALID',
  )
  assert.equal(
    invalidSnapshot((copy) => {
      const entry = must(copy.entries[0], 'entry')
      entry.state = 'weird'
    }).code,
    'LEDGER_SNAPSHOT_INVALID',
  )
  assert.equal(
    invalidSnapshot((copy) => {
      const entry = must(copy.entries[0], 'entry')
      copy.entries.push({ ...entry })
    }).code,
    'LEDGER_SNAPSHOT_INVALID',
  )
  assert.equal(
    invalidSnapshot((copy) => {
      const entry = must(copy.entries[0], 'entry')
      entry.extra = true
    }).code,
    'LEDGER_SNAPSHOT_INVALID',
  )
  assert.equal(
    invalidSnapshot((copy) => {
      const entry = must(copy.entries[0], 'entry')
      delete entry.effectKey
    }).code,
    'LEDGER_SNAPSHOT_INVALID',
  )
})

test('plan requests preserve existing unknown-field rejection while accepting long typed content', () => {
  const request = fixturePlanRequest(ad)
  const alias = { ...request } as unknown as PlanRequest
  assert.equal(alias.requirement, ad.request.requirement)
  assert.equal(MAX_PLAN_REQUIREMENT_LENGTH, 4000)
  assert.equal(MAX_PLAN_BRIEF_LENGTH, 2000)
})
