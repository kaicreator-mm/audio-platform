import assert from 'node:assert/strict'
import { readFileSync, readdirSync } from 'node:fs'
import { join } from 'node:path'
import test from 'node:test'
import {
  assertLiveEvidence,
  createFetchTransport,
  createFixtureHostConfig,
  createProviderRuntime,
  createToolRegistry,
} from '../../packages/providers/src/index.ts'
import type {
  CapabilityBinding,
  FixtureManifestMarker,
  HostProviderConfig,
  ProviderRuntime,
  ProviderTransport,
  ToolDescriptor,
} from '../../packages/providers/src/index.ts'
import {
  FIXTURES_DIR,
  SCENARIOS_DIR,
  createFixtureRuntimeBundle,
  createFixtureTransport,
  fixturePlanRequest,
  loadFixtureScenario,
} from './fixtures/fixture-provider.ts'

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

const fixtureTool: ToolDescriptor = {
  schemaVersion: '1',
  id: 'fixture.tool',
  version: '1.0.0',
  capabilityId: 'fixture.only',
  kind: 'llm',
  effect: 'provider',
  supportedInputs: ['application/json'],
  supportedOutputs: ['application/json'],
  deterministic: true,
  costModel: 'unknown',
  timeoutMs: 1000,
  cancellation: 'abort-signal',
  verification: ['fixture-marker'],
  dataScope: ['requirement'],
  fixture: true,
}

test('offline fixture directory is independent and explicitly marked synthetic non-evidence', () => {
  const manifest = JSON.parse(readFileSync(join(FIXTURES_DIR, 'manifest.json'), 'utf8')) as {
    schema: string
    task: string
    fixture: boolean
    synthetic: boolean
    realEvidence: boolean
    scenarios: string[]
    note: string
  }
  assert.equal(manifest.schema, 'mixstudio-r3/b07-fixture-manifest/v1')
  assert.equal(manifest.task, 'MSR3-B07')
  assert.equal(manifest.fixture, true)
  assert.equal(manifest.synthetic, true)
  assert.equal(manifest.realEvidence, false)
  assert.match(manifest.note, /Never real provider output/u)
  assert.deepEqual([...manifest.scenarios].sort(), ['ad-umbrella-12s', 'audio-only-17s'])
  assert.deepEqual(readdirSync(SCENARIOS_DIR).sort(), ['ad-umbrella-12s', 'audio-only-17s'])

  for (const name of manifest.scenarios) {
    const dir = join(SCENARIOS_DIR, name)
    const files = readdirSync(dir).sort()
    assert.equal(files.includes('meta.json'), true, name)
    assert.equal(files.includes('request.json'), true, name)
    assert.equal(files.includes('proposal.json'), true, name)
    assert.equal(files.includes('llm.json'), true, name)
    assert.equal(files.includes('speech.wav'), true, name)
    if (name === 'ad-umbrella-12s') assert.equal(files.includes('shot.png'), true, name)
    const meta = JSON.parse(readFileSync(join(dir, 'meta.json'), 'utf8')) as {
      schema: string
      fixture: boolean
      synthetic: boolean
      realEvidence: boolean
      task: string
      scenario: string
      note: string
    }
    assert.equal(meta.schema, 'mixstudio-r3/b07-fixture-scenario/v1', name)
    assert.equal(meta.fixture, true, name)
    assert.equal(meta.synthetic, true, name)
    assert.equal(meta.realEvidence, false, name)
    assert.equal(meta.task, 'MSR3-B07', name)
    assert.equal(meta.scenario, name, name)
    assert.match(meta.note, /Never real provider output/u, name)
    const llm = JSON.parse(readFileSync(join(dir, 'llm.json'), 'utf8')) as {
      fixture: boolean
      synthetic: boolean
      realEvidence: boolean
    }
    assert.equal(llm.fixture, true, name)
    assert.equal(llm.synthetic, true, name)
    assert.equal(llm.realEvidence, false, name)
  }

  const ad = loadFixtureScenario('ad-umbrella-12s')
  const audio = loadFixtureScenario('audio-only-17s')
  assert.notEqual(ad.request.requirement, audio.request.requirement)
  assert.equal(ad.meta.expectRequirement !== audio.meta.expectRequirement, true)
  assert.ok(ad.shotPng)
  assert.ok(ad.speechWav)
  assert.ok(audio.speechWav)
})

test('providers package source embeds no fixture data, evidence paths or machine paths', () => {
  const srcDir = join(import.meta.dirname, '..', '..', 'packages', 'providers', 'src')
  const files = readdirSync(srcDir).filter((name) => name.endsWith('.ts'))
  assert.ok(files.length > 0)
  for (const file of files) {
    const source = readFileSync(join(srcDir, file), 'utf8')
    for (const forbidden of [
      'ad-umbrella-12s',
      'audio-only-17s',
      'proj-b07',
      'res-umbrella-sku',
      'fixture-llm-ad-1',
      'fixture-synthetic',
      '_tmp',
      'mixstudio-r3-b07',
    ]) {
      assert.equal(source.includes(forbidden), false, `${file} must not embed ${forbidden}`)
    }
    assert.equal(/(?<![A-Za-z])[A-Za-z]:[\\/]|\/d\/xDev|\/c\/Users/u.test(source), false, file)
  }
  const pkg = readFileSync(join(import.meta.dirname, '..', '..', 'packages', 'providers', 'package.json'), 'utf8')
  assert.equal(pkg.includes('ad-umbrella'), false)
})

test('fixture provenance is explicit and can never be asserted as live evidence', async () => {
  const scenario = loadFixtureScenario('ad-umbrella-12s')
  const bundle = createFixtureRuntimeBundle(scenario)
  const binding = bind(bundle.runtime, 'llm.plan', scenario.request.project.id, 'task-plan')
  const outcome = await bundle.runtime.proposePlan(binding, fixturePlanRequest(scenario))
  assert.equal(outcome.status, 'SUCCEEDED')
  assert.equal(outcome.fixture, true)
  assert.equal(outcome.realEvidence, false)
  assert.ok(outcome.provenance)
  assert.equal(outcome.provenance.kind, 'fixture')
  assert.equal(outcome.provenance.fixture, true)
  assert.equal(outcome.provenance.realEvidence, false)
  const error = captureError(() => assertLiveEvidence(outcome))
  assert.equal(error.code, 'NOT_LIVE_EVIDENCE')
  assert.equal(bundle.transport.kind, 'fixture')
  assert.equal(bundle.transport.fixtureManifest.fixture, true)
  assert.equal(bundle.transport.fixtureManifest.realEvidence, false)
})

test('fixture and live modes reject mismatched or unmarked transports', () => {
  const scenario = loadFixtureScenario('ad-umbrella-12s')
  const config = createFixtureHostConfig(scenario.meta.scenario)
  const http = createFetchTransport()
  const missing = captureError(() => createProviderRuntime({ config }))
  assert.equal(missing.code, 'FIXTURE_TRANSPORT_REQUIRED')
  const mismatch = captureError(() => createProviderRuntime({ config, transport: http }))
  assert.equal(mismatch.code, 'FIXTURE_TRANSPORT_REQUIRED')

  const badMarkerTransport: ProviderTransport = {
    kind: 'fixture',
    fixtureManifest: {
      fixture: true,
      realEvidence: true,
      label: 'bad',
    } as unknown as FixtureManifestMarker,
    async send() {
      throw new Error('unused')
    },
  }
  const badMarker = captureError(() => createProviderRuntime({ config, transport: badMarkerTransport }))
  assert.equal(badMarker.code, 'FIXTURE_TRANSPORT_REQUIRED')

  const liveConfig: HostProviderConfig = {
    mode: 'live',
    liveAuthorized: true,
    llm: {
      baseUrl: 'https://provider.example.invalid/v1',
      apiKey: 'live-secret-key',
      model: 'live-model',
      timeoutMs: 1000,
    },
    defaults: { timeoutMs: 1000 },
  }
  const fixture = createFixtureTransport(scenario)
  const liveMismatch = captureError(() => createProviderRuntime({ config: liveConfig, transport: fixture }))
  assert.equal(liveMismatch.code, 'LIVE_TRANSPORT_REQUIRED')
  assert.equal(liveMismatch.message.includes('live-secret-key'), false)
})

test('fixture tools are rejected by default and cannot bind in live mode', () => {
  const registry = createToolRegistry()
  assert.deepEqual(
    registry.list().map((tool) => tool.capabilityId).sort(),
    ['audio.tts', 'image.shot', 'llm.plan'],
  )
  for (const tool of registry.list()) assert.equal(tool.fixture, false)
  const rejected = captureError(() => registry.register(fixtureTool))
  assert.equal(rejected.code, 'FIXTURE_FORBIDDEN')

  const fixtureRegistry = createToolRegistry({ allowFixtures: true })
  fixtureRegistry.register(fixtureTool)
  const liveBind = captureError(() =>
    fixtureRegistry.bind(
      { capabilityId: 'fixture.only', projectId: 'proj-x', taskId: 'task-x', scope: ['project:proj-x', 'task:task-x'] },
      { fixtureMode: false },
    ),
  )
  assert.equal(liveBind.code, 'FIXTURE_FORBIDDEN')
  const fixtureBind = fixtureRegistry.bind(
    { capabilityId: 'fixture.only', projectId: 'proj-x', taskId: 'task-x', scope: ['project:proj-x', 'task:task-x'] },
    { fixtureMode: true },
  )
  assert.equal(fixtureBind.fixture, true)
})

test('fixture mode never touches global fetch', async () => {
  const originalFetch = globalThis.fetch
  let fetchCalls = 0
  globalThis.fetch = (async () => {
    fetchCalls += 1
    throw new Error('NETWORK_FORBIDDEN')
  }) as typeof fetch
  try {
    const scenario = loadFixtureScenario('ad-umbrella-12s')
    const bundle = createFixtureRuntimeBundle(scenario)
    const projectId = scenario.request.project.id
    const planBinding = bind(bundle.runtime, 'llm.plan', projectId, 'task-plan')
    const plan = await bundle.runtime.proposePlan(planBinding, fixturePlanRequest(scenario))
    assert.equal(plan.status, 'SUCCEEDED')
    const shotBinding = bind(bundle.runtime, 'image.shot', projectId, 'task-shots')
    const shot = await bundle.runtime.generateShot(shotBinding, {
      projectId,
      taskId: 'task-shots',
      clipId: 'clip-shot-1',
      prompt: 'rainy street umbrella product shot',
      width: 1920,
      height: 1080,
      sourceRefs: scenario.request.project.sourceRefs.slice(0, 1),
    })
    assert.equal(shot.status, 'SUCCEEDED')
    const ttsBinding = bind(bundle.runtime, 'audio.tts', projectId, 'task-narration')
    const tts = await bundle.runtime.synthesizeSpeech(ttsBinding, {
      projectId,
      taskId: 'task-narration',
      clipId: 'clip-narration',
      text: '雨伞轻便，晴雨两用。',
      sourceRefs: scenario.request.project.sourceRefs,
    })
    assert.equal(tts.status, 'SUCCEEDED')
    assert.equal(fetchCalls, 0)
    assert.equal(bundle.transport.requests.length, 3)
  } finally {
    globalThis.fetch = originalFetch
  }
})
