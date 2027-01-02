import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import test from 'node:test'
import { validatePlan } from '../../packages/ports/src/index.ts'
import type {
  CapabilityBinding,
  PlanRequest,
  ProviderRuntime,
  Ref,
} from '../../packages/providers/src/index.ts'
import {
  createProviderRuntime,
  decodePngImage,
  decodeWavAudio,
  evaluateLiveGate,
  readHostProviderConfig,
} from '../../packages/providers/src/index.ts'
import { sha256Hex, withTempDir, writeTempFile } from './helpers.ts'

const LIVE_PLAN_CAPS = { 'audio.mix': 'local', 'text.overlay': 'local' } as const

function liveRefs(prefix: string): Ref[] {
  return [
    {
      resourceId: `${prefix}-source`,
      versionId: 'ver-1',
      digest: sha256Hex(`${prefix}-source-bytes`),
    },
  ]
}

function adLiveRequest(): PlanRequest {
  return {
    requirement:
      '制作12秒雨伞广告，25fps，四镜，独立价签、旁白、音乐和雨声；请给出严格计划JSON',
    project: {
      id: 'proj-b07-live-ad',
      mode: 'audio-visual',
      spec: {
        mode: 'audio-visual',
        fps: { numerator: 25, denominator: 1 },
        sampleRate: 48000,
        durationTicks: 576000,
        width: 1280,
        height: 720,
      },
      brief: '12 second umbrella advertisement with price tag, narration, music and rain.',
      sourceRefs: liveRefs('live-ad'),
    },
    planRev: 1,
    budget: { maxTasks: 6, maxClips: 8, maxOutputTokens: 2048 },
  }
}

function audioLiveRequest(): PlanRequest {
  return {
    requirement:
      '从空白建立17秒纯音频作品，导入两条源，环境音降低6dB并淡出1秒；请给出严格计划JSON',
    project: {
      id: 'proj-b07-live-audio',
      mode: 'audio',
      spec: {
        mode: 'audio',
        sampleRate: 48000,
        durationTicks: 816000,
        channels: 2,
      },
      brief: '17 second audio-only piece with narration, ambient music and a fade out.',
      sourceRefs: liveRefs('live-audio'),
    },
    planRev: 1,
    budget: { maxTasks: 5, maxClips: 5, maxOutputTokens: 2048 },
  }
}

function bindLive(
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

const gate = evaluateLiveGate(process.env)

if (gate.status === 'READY') {
  test('B07 live: two different requirements produce different plans and generated media decodes', async () => {
    const { config } = gate
    const runtime = createProviderRuntime({ config, planCapabilities: LIVE_PLAN_CAPS })
    const adRequest = adLiveRequest()
    const audioRequest = audioLiveRequest()

    const adBinding = bindLive(runtime, 'llm.plan', adRequest.project.id, 'task-plan')
    const audioBinding = bindLive(runtime, 'llm.plan', audioRequest.project.id, 'task-plan')
    const adOutcome = await runtime.proposePlan(adBinding, { ...adRequest, attemptIntent: 'live-ad' })
    const audioOutcome = await runtime.proposePlan(audioBinding, {
      ...audioRequest,
      attemptIntent: 'live-audio',
    })
    assert.equal(adOutcome.status, 'SUCCEEDED', JSON.stringify(adOutcome))
    assert.equal(audioOutcome.status, 'SUCCEEDED', JSON.stringify(audioOutcome))
    if (adOutcome.status !== 'SUCCEEDED' || audioOutcome.status !== 'SUCCEEDED') return
    assert.equal(adOutcome.realEvidence, true)
    assert.equal(audioOutcome.realEvidence, true)
    assert.equal(adOutcome.fixture, false)
    assert.equal(audioOutcome.fixture, false)
    assert.equal(adOutcome.usage.cost.kind === 'known' || adOutcome.usage.cost.kind === 'unknown', true)
    assert.equal(validatePlan(adOutcome.value.plan).ok, true)
    assert.equal(validatePlan(audioOutcome.value.plan).ok, true)
    assert.notEqual(adOutcome.value.planDigest, audioOutcome.value.planDigest)

    const shotBinding = bindLive(runtime, 'image.shot', adRequest.project.id, 'task-shots')
    const shot = await runtime.generateShot(shotBinding, {
      projectId: adRequest.project.id,
      taskId: 'task-shots',
      clipId: 'clip-live-shot',
      prompt: 'rainy street umbrella product shot, clean advertising still',
      width: 512,
      height: 512,
      sourceRefs: adRequest.project.sourceRefs,
      attemptIntent: 'live-ad',
    })
    assert.equal(shot.status, 'SUCCEEDED', JSON.stringify(shot))
    if (shot.status !== 'SUCCEEDED') return
    assert.equal(shot.realEvidence, true)
    withTempDir('live-shot', (dir) => {
      const path = writeTempFile(dir, 'shot.png', shot.value.bytes)
      const decoded = decodePngImage(new Uint8Array(readFileSync(path)))
      assert.equal(decoded.width, 512)
      assert.equal(decoded.height, 512)
    })

    const ttsBinding = bindLive(runtime, 'audio.tts', audioRequest.project.id, 'task-voice')
    const tts = await runtime.synthesizeSpeech(ttsBinding, {
      projectId: audioRequest.project.id,
      taskId: 'task-voice',
      clipId: 'clip-live-voice',
      text: '纯音频旁白，十七秒。',
      sourceRefs: audioRequest.project.sourceRefs,
      attemptIntent: 'live-audio',
    })
    assert.equal(tts.status, 'SUCCEEDED', JSON.stringify(tts))
    if (tts.status !== 'SUCCEEDED') return
    assert.equal(tts.realEvidence, true)
    withTempDir('live-tts', (dir) => {
      const path = writeTempFile(dir, 'speech.wav', tts.value.bytes)
      const decoded = decodeWavAudio(new Uint8Array(readFileSync(path)))
      assert.equal(decoded.sampleRate, 48000)
      assert.equal(decoded.frames > 0, true)
    })

    const evidence = {
      gate: 'READY',
      plans: [adOutcome, audioOutcome].map((outcome) => ({
        requestId: outcome.requestId,
        receipt: outcome.receipt,
        usage: outcome.usage,
        planDigest: outcome.value.planDigest,
        tasks: outcome.value.plan.tasks.length,
        clips: outcome.value.plan.clips.length,
      })),
      shot: { requestId: shot.requestId, receipt: shot.receipt, usage: shot.usage, digest: shot.value.digest },
      tts: { requestId: tts.requestId, receipt: tts.receipt, usage: tts.usage, digest: tts.value.digest },
    }
    console.log(`B07_LIVE_EVIDENCE ${JSON.stringify(evidence)}`)
  })
} else {
  test('B07 live validation is explicitly NOT_RUN without host-authorized endpoints', (t) => {
    assert.equal(gate.status, 'NOT_RUN', JSON.stringify(gate))
    if (gate.status !== 'NOT_RUN') return
    t.diagnostic(`B07_LIVE=NOT_RUN ${gate.reason}`)
    console.log(`B07_LIVE=NOT_RUN reason=${gate.reason}`)
  })

  test('ambient vendor keys and fixture mode cannot enable live verification', () => {
    const env = {
      ...process.env,
      DEEPSEEK_API_KEY: 'ambient-deepseek',
      MINIMAX_API_KEY: 'ambient-minimax',
      GMI_MINIMAX_API_KEY: 'ambient-gmi',
      MIXSTUDIO_PROVIDER_MODE: 'fixture',
    }
    const fixtureGate = evaluateLiveGate(env)
    assert.equal(fixtureGate.status, 'NOT_RUN')
    const config = readHostProviderConfig(env)
    assert.equal(config?.mode, 'fixture')
    const live = { ...process.env }
    delete live.MIXSTUDIO_PROVIDER_MODE
    delete live.MIXSTUDIO_PROVIDER_LIVE_AUTHORIZED
    assert.equal(evaluateLiveGate(live).status, 'NOT_RUN')
  })
}
