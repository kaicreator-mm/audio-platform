import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import test from 'node:test'
import { validatePlan } from '../../packages/ports/src/index.ts'
import type { CapabilityBinding, ProviderRuntime } from '../../packages/providers/src/index.ts'
import {
  decodePngImage,
  decodeWavAudio,
  evaluateLiveGate,
} from '../../packages/providers/src/index.ts'
import {
  createFixtureRuntimeBundle,
  fixturePlanRequest,
  loadFixtureScenario,
} from './fixtures/fixture-provider.ts'
import type { FixtureScenario } from './fixtures/fixture-provider.ts'
import { must, sha256Hex, withTempDir, writeTempFile } from './helpers.ts'

const ad = loadFixtureScenario('ad-umbrella-12s')
const audio = loadFixtureScenario('audio-only-17s')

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

function decodeRequestProjection(transportRequest: { body: Uint8Array }): Record<string, unknown> {
  const body = JSON.parse(new TextDecoder().decode(transportRequest.body)) as {
    messages: Array<{ role: string; content: string }>
  }
  const user = must(
    body.messages.find((message) => message.role === 'user'),
    'user message',
  )
  return JSON.parse(user.content) as Record<string, unknown>
}

test('two different requirements configured through the provider pipeline produce different validated plans', async () => {
  const adBundle = createFixtureRuntimeBundle(ad)
  const audioBundle = createFixtureRuntimeBundle(audio)
  const adBinding = bind(adBundle.runtime, 'llm.plan', ad.request.project.id, 'task-plan')
  const audioBinding = bind(audioBundle.runtime, 'llm.plan', audio.request.project.id, 'task-plan')

  const adOutcome = await adBundle.runtime.proposePlan(adBinding, fixturePlanRequest(ad))
  const audioOutcome = await audioBundle.runtime.proposePlan(audioBinding, fixturePlanRequest(audio))
  assert.equal(adOutcome.status, 'SUCCEEDED', JSON.stringify(adOutcome))
  assert.equal(audioOutcome.status, 'SUCCEEDED', JSON.stringify(audioOutcome))
  if (adOutcome.status !== 'SUCCEEDED' || audioOutcome.status !== 'SUCCEEDED') return

  assert.equal(adOutcome.fixture, true)
  assert.equal(audioOutcome.fixture, true)
  assert.equal(adOutcome.realEvidence, false)
  assert.equal(audioOutcome.realEvidence, false)
  assert.equal(validatePlan(adOutcome.value.plan).ok, true)
  assert.equal(validatePlan(audioOutcome.value.plan).ok, true)
  assert.notEqual(adOutcome.value.planDigest, audioOutcome.value.planDigest)
  assert.notDeepEqual(adOutcome.value.plan, audioOutcome.value.plan)

  const adPlan = adOutcome.value.plan
  const audioPlan = audioOutcome.value.plan
  assert.equal(adPlan.clips.filter((clip) => clip.role === 'shot').length, 4)
  assert.equal(audioPlan.clips.every((clip) => clip.role === 'audio'), true)
  assert.equal(adPlan.schemaVersion, '1')
  assert.equal(audioPlan.schemaVersion, '1')
  assert.equal(adPlan.clips.some((clip) => clip.id === 'clip-shot-3'), true)
  assert.equal(audioPlan.clips.some((clip) => clip.id === 'clip-shot-3'), false)

  assert.equal(adBundle.transport.requests.length, 1)
  assert.equal(audioBundle.transport.requests.length, 1)
  const adProjection = decodeRequestProjection(must(adBundle.transport.requests[0], 'ad request'))
  const audioProjection = decodeRequestProjection(must(audioBundle.transport.requests[0], 'audio request'))
  assert.equal(adProjection.requirement, ad.request.requirement)
  assert.equal(audioProjection.requirement, audio.request.requirement)
  assert.notEqual(adProjection.requirement, audioProjection.requirement)
  assert.equal(adProjection.mode, 'audio-visual')
  assert.equal(audioProjection.mode, 'audio')
  assert.notDeepEqual(adProjection.spec, audioProjection.spec)
  assert.notDeepEqual(adProjection.budget, audioProjection.budget)
  assert.equal(JSON.stringify(adProjection).includes(audio.request.requirement), false)
  assert.equal(JSON.stringify(audioProjection).includes(ad.request.requirement), false)
})

test('generated fixture media files decode end to end from disk', async () => {
  const scenario: FixtureScenario = ad
  const shotBundle = createFixtureRuntimeBundle(scenario)
  const shotBinding = bind(shotBundle.runtime, 'image.shot', scenario.request.project.id, 'task-shots')
  const shot = await shotBundle.runtime.generateShot(shotBinding, {
    projectId: scenario.request.project.id,
    taskId: 'task-shots',
    clipId: 'clip-shot-3',
    prompt: 'rainy street umbrella product shot',
    width: 1920,
    height: 1080,
    sourceRefs: scenario.request.project.sourceRefs.slice(0, 1),
  })
  assert.equal(shot.status, 'SUCCEEDED', JSON.stringify(shot))
  if (shot.status !== 'SUCCEEDED') return

  const audioBundle = createFixtureRuntimeBundle(audio)
  const ttsBinding = bind(audioBundle.runtime, 'audio.tts', audio.request.project.id, 'task-voice')
  const tts = await audioBundle.runtime.synthesizeSpeech(ttsBinding, {
    projectId: audio.request.project.id,
    taskId: 'task-voice',
    clipId: 'clip-voice',
    text: '纯音频旁白，十七秒。',
    sourceRefs: audio.request.project.sourceRefs,
  })
  assert.equal(tts.status, 'SUCCEEDED', JSON.stringify(tts))
  if (tts.status !== 'SUCCEEDED') return

  assert.equal(shot.fixture, true)
  assert.equal(tts.fixture, true)
  assert.equal(shot.realEvidence, false)
  assert.equal(tts.realEvidence, false)

  withTempDir('media', (dir) => {
    const pngPath = writeTempFile(dir, 'clip-shot-3.png', shot.value.bytes)
    const pngRead = new Uint8Array(readFileSync(pngPath))
    const png = decodePngImage(pngRead)
    assert.equal(png.width, 1920)
    assert.equal(png.height, 1080)
    assert.equal(png.bitDepth, 8)
    assert.equal(png.colorType, 6)
    assert.equal(sha256Hex(pngRead), shot.value.digest)
    assert.equal(pngRead.length, must(scenario.shotPng, 'fixture shot').length)

    const wavPath = writeTempFile(dir, 'clip-voice.wav', tts.value.bytes)
    const wavRead = new Uint8Array(readFileSync(wavPath))
    const wav = decodeWavAudio(wavRead)
    assert.equal(wav.sampleRate, 48000)
    assert.equal(wav.channels, 1)
    assert.equal(wav.frames, 12000)
    assert.equal(wav.frames, tts.value.durationTicks)
    assert.equal(wav.peakSample > 0, true)
    assert.equal(sha256Hex(wavRead), tts.value.digest)
    assert.equal(tts.value.audioKernel.canonicalSpec.sample_rate, 48000)
    assert.equal(tts.value.audioKernel.canonicalSpec.sample_format, 'pcm_s24le')
    assert.equal(tts.value.audioKernel.canonicalized, false)
  })
})

test('live provider verification is explicitly NOT_RUN unless a host-authorized endpoint is configured', () => {
  const gate = evaluateLiveGate(process.env)
  if (gate.status === 'READY') {
    assert.equal(gate.status, 'READY')
    return
  }
  assert.equal(gate.status, 'NOT_RUN', JSON.stringify(gate))
  if (gate.status === 'NOT_RUN') {
    assert.equal(gate.reason.length > 0, true)
    console.log(`B07_LIVE=NOT_RUN reason=${gate.reason}`)
  }
  const ambient = evaluateLiveGate({
    DEEPSEEK_API_KEY: 'ambient',
    OPENAI_API_KEY: 'ambient',
    MINIMAX_API_KEY: 'ambient',
    GMI_MINIMAX_API_KEY: 'ambient',
  })
  assert.equal(ambient.status, 'NOT_RUN')
})
