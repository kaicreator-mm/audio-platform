import assert from 'node:assert/strict'
import { readFileSync, readdirSync } from 'node:fs'
import { join } from 'node:path'
import test from 'node:test'
import { fileURLToPath } from 'node:url'
import {
  COMMAND_EVENTS,
  computeInputHash,
  computePlanDigest,
  computeTimebase,
  frameRangeToSpan,
  validateChatRequest,
  validateCommand,
  validateCommandResult,
  validateCommandSubmission,
  validateEvent,
  validateEventForCommand,
  validateIpcRequest,
  validateIpcResponse,
  validatePlan,
  validateProjectProjection,
  validateProjectSpec,
  validateProposal,
  validateSseFrame,
} from '../../packages/ports/src/index.ts'
import type {
  Command,
  CommandContext,
  CommandType,
  IpcRequest,
  IpcResponse,
  Plan,
  ProjectEvent,
  ProjectProjection,
  Proposal,
  ScopeContext,
  SseFrame,
  Verdict,
} from '../../packages/ports/src/index.ts'

const root = fileURLToPath(new URL('../..', import.meta.url))
const fixturesDir = join(root, 'tests', 'A02', 'fixtures')

interface FixtureMeta {
  schema: string
  fixture: boolean
  synthetic: boolean
  realEvidence: boolean
  task: string
  kind: 'ad' | 'audio' | 'media-adaptation'
  label: string
  journey: string
  note: string
  expectedSamplesPerChannel?: number
  sourceDigest?: string
  originalSourceRef?: { resourceId: string; versionId: string; digest: string }
  sourceMutable?: boolean
}

interface FixtureCommand {
  name: string
  command: Command
  context: CommandContext
}

interface FixtureTick {
  fps?: { numerator: number; denominator: number }
  sampleRate: number
  startFrame?: number
  endFrame?: number
  expectedSpan?: { start: number; end: number }
  expectedTicksPerFrame?: number
  totalFrames?: number
  totalSpan?: { start: number; end: number }
  durationSeconds?: number
  durationTicks?: number
  expectedSamplesPerChannel?: number
  channels?: number
}

interface Fixture {
  meta: FixtureMeta
  project: ProjectProjection
  plan: Plan
  commands: FixtureCommand[]
  events: ProjectEvent[]
  tick: FixtureTick
  ipc: {
    requests: IpcRequest[]
    responses: IpcResponse[]
    chatContext: ScopeContext
  }
}

function assertOk(verdict: Verdict, label: string): void {
  assert.equal(verdict.ok, true, `${label}: ${JSON.stringify(verdict)}`)
}

function loadFixture(name: string): Fixture {
  return JSON.parse(readFileSync(join(fixturesDir, name), 'utf8')) as Fixture
}

const ad = loadFixture('ad-umbrella-12s.json')
const audio = loadFixture('audio-only-17s.json')
const media = loadFixture('media-adaptation.json')
const allFixtures: Array<[string, Fixture]> = [
  ['ad-umbrella-12s.json', ad],
  ['audio-only-17s.json', audio],
  ['media-adaptation.json', media],
]

function findIpcResult<T>(fixture: Fixture, op: string): T {
  for (const response of fixture.ipc.responses) {
    if (response.status === 'ok' && response.op === op) {
      return (response as unknown as { result: T }).result
    }
  }
  assert.fail(`missing ok response for ${op}`)
}

test('three isolated fixtures exist and explicitly declare synthetic fixture-only data', () => {
  assert.deepEqual(readdirSync(fixturesDir).sort(), [
    'ad-umbrella-12s.json',
    'audio-only-17s.json',
    'media-adaptation.json',
  ])
  const expected: Record<string, { kind: string; label: string; journey: string }> = {
    'ad-umbrella-12s.json': { kind: 'ad', label: '广告', journey: 'J1' },
    'audio-only-17s.json': { kind: 'audio', label: '纯音频', journey: 'J4' },
    'media-adaptation.json': { kind: 'media-adaptation', label: '已有媒体改编', journey: 'J5' },
  }
  for (const [name, fixture] of allFixtures) {
    const meta = fixture.meta
    assert.equal(meta.schema, 'mixstudio-r3/a02-fixture/v1', name)
    assert.equal(meta.fixture, true, name)
    assert.equal(meta.synthetic, true, name)
    assert.equal(meta.realEvidence, false, name)
    assert.equal(meta.task, 'MSR3-A02', name)
    assert.equal(meta.kind, expected[name]?.kind, name)
    assert.equal(meta.label, expected[name]?.label, name)
    assert.equal(meta.journey, expected[name]?.journey, name)
    assert.match(meta.note, /Synthetic schema-only contract fixture/u, name)
    assert.match(meta.note, /Never used as real media/u, name)
  }

  const portsTs = readFileSync(join(root, 'packages', 'ports', 'src', 'index.ts'), 'utf8')
  const portsPy = readFileSync(
    join(root, 'packages', 'ports', 'python', 'src', 'mixstudio_ports', 'schema_v1.py'),
    'utf8',
  )
  for (const [label, source] of [
    ['ts', portsTs],
    ['py', portsPy],
  ] as const) {
    assert.equal(source.includes('ad-umbrella-12s'), false, `${label} must not embed fixtures`)
    assert.equal(source.includes('_tmp'), false, `${label} must not reference tmp evidence`)
    assert.equal(/(?:[A-Za-z]:[\\/]|\/d\/xDev|\/c\/Users)/u.test(source), false, label)
  }
})

test('fixtures validate end to end against the frozen schema v1', () => {
  for (const [name, fixture] of allFixtures) {
    assertOk(validateProjectSpec(fixture.project.spec), `${name} spec`)
    assertOk(validateProjectProjection(fixture.project), `${name} projection`)
    assertOk(validatePlan(fixture.plan), `${name} plan`)
    assert.equal(fixture.project.planDigest, computePlanDigest(fixture.plan), `${name} planDigest`)

    for (const item of fixture.commands) {
      assertOk(validateCommand(item.command), `${name} command schema ${item.name}`)
      assertOk(validateCommandSubmission(item.command, item.context), `${name} submission ${item.name}`)
    }

    assert.equal(fixture.events.length, fixture.commands.length, `${name} event count`)
    for (const [index, event] of fixture.events.entries()) {
      const item = fixture.commands.find((entry) => entry.command.id === event.commandId)
      assert.ok(item, `${name} event ${index} has command`)
      assert.equal(event.seq, index + 1, `${name} event seq`)
      assert.equal(event.inputHash, computeInputHash(item.command), `${name} inputHash`)
      assertOk(validateEvent(event), `${name} event ${index}`)
      assertOk(validateEventForCommand(item.command, event), `${name} event binding ${index}`)
    }

    for (const request of fixture.ipc.requests) {
      assertOk(validateIpcRequest(request), `${name} ipc request ${request.op}`)
    }
    for (const response of fixture.ipc.responses) {
      assertOk(validateIpcResponse(response), `${name} ipc response ${response.op}/${response.status}`)
    }
    const chat = fixture.ipc.requests.find((request) => request.op === 'Chat')
    assert.ok(chat, `${name} chat request`)
    assertOk(validateChatRequest(chat, fixture.ipc.chatContext), `${name} chat auth`)

    const commandResult = findIpcResult<unknown>(fixture, 'SubmitCommand')
    assertOk(validateCommandResult(commandResult), `${name} command result`)

    if (fixture.tick.fps && fixture.tick.startFrame !== undefined && fixture.tick.endFrame !== undefined) {
      const tb = computeTimebase(fixture.tick.fps, fixture.tick.sampleRate)
      assert.equal(tb.ok, true, `${name} timebase`)
      if (tb.ok) {
        assert.equal(tb.value.ticksPerFrame, fixture.tick.expectedTicksPerFrame, `${name} tpf`)
      }
      const span = frameRangeToSpan(
        fixture.tick.startFrame,
        fixture.tick.endFrame,
        fixture.tick.fps,
        fixture.tick.sampleRate,
      )
      assert.equal(span.ok, true, `${name} span`)
      if (span.ok) assert.deepEqual(span.value, fixture.tick.expectedSpan, `${name} span value`)
      if (fixture.tick.totalFrames !== undefined) {
        const total = frameRangeToSpan(
          0,
          fixture.tick.totalFrames,
          fixture.tick.fps,
          fixture.tick.sampleRate,
        )
        assert.equal(total.ok, true, `${name} total span`)
        if (total.ok) assert.deepEqual(total.value, fixture.tick.totalSpan, `${name} total span value`)
      }
    }

    const sseFrames: SseFrame[] = []
    for (const response of fixture.ipc.responses) {
      if (response.status === 'ok' && response.op === 'StreamEvents') {
        const result = (response as { result: { frames: SseFrame[] } }).result
        sseFrames.push(...result.frames)
      }
    }
    for (const frame of sseFrames) {
      assertOk(validateSseFrame(frame), `${name} sse frame`)
    }

    const proposals: Proposal[] = []
    for (const response of fixture.ipc.responses) {
      if (response.status === 'ok' && response.op === 'Chat') {
        const result = (response as { result: { proposals: Proposal[] } }).result
        proposals.push(...result.proposals)
      }
    }
    assert.ok(proposals.length > 0, `${name} has chat proposals`)
    for (const proposal of proposals) {
      assertOk(validateProposal(proposal), `${name} proposal`)
    }
  }
})

test('ad fixture covers 12s/25fps/48k, third shot 288000-432000 = frames 150-225, and four shots', () => {
  assert.equal(ad.meta.kind, 'ad')
  assert.equal(ad.project.mode, 'audio-visual')
  assert.deepEqual(ad.project.spec, {
    mode: 'audio-visual',
    fps: { numerator: 25, denominator: 1 },
    sampleRate: 48000,
    durationTicks: 576000,
    width: 1920,
    height: 1080,
  })
  assert.equal(ad.tick.expectedTicksPerFrame, 1920)
  assert.deepEqual(ad.tick.expectedSpan, { start: 288000, end: 432000 })
  const third = ad.plan.clips.find((clip) => clip.id === 'clip-shot-3')
  assert.ok(third)
  assert.deepEqual(third.span, { start: 288000, end: 432000 })
  assert.equal(third.span.start / 1920, 150)
  assert.equal(third.span.end / 1920, 225)
  const shots = ad.plan.clips.filter((clip) => clip.role === 'shot')
  assert.equal(shots.length, 4)
  assert.deepEqual(
    shots.map((clip) => clip.span),
    [
      { start: 0, end: 144000 },
      { start: 144000, end: 288000 },
      { start: 288000, end: 432000 },
      { start: 432000, end: 576000 },
    ],
  )
  assert.ok(ad.plan.clips.some((clip) => clip.role === 'overlay' && clip.id === 'clip-price-tag'))
  assert.equal(ad.plan.clips.filter((clip) => clip.role === 'audio').length, 3)
  const priceFact = ad.commands.find((item) => item.command.type === 'SetFact')
  assert.ok(priceFact)
  const payload = priceFact.command.payload as {
    field: string
    value: { kind: string; currency?: string; minorUnits?: number }
  }
  assert.equal(payload.field, 'product.price')
  assert.equal(payload.value.kind, 'price')
  assert.equal(payload.value.currency, 'CNY')
  assert.equal(payload.value.minorUnits, 9900)
})

test('audio fixture covers 17s/48k stereo 816000 samples per channel with no visual clips', () => {
  assert.equal(audio.meta.kind, 'audio')
  assert.equal(audio.meta.expectedSamplesPerChannel, 816000)
  assert.equal(audio.project.mode, 'audio')
  assert.deepEqual(audio.project.spec, {
    mode: 'audio',
    sampleRate: 48000,
    durationTicks: 816000,
    channels: 2,
  })
  assert.equal(audio.tick.durationSeconds, 17)
  assert.equal(audio.tick.durationTicks, 816000)
  assert.equal(816000, 17 * 48000)
  assert.equal(audio.plan.clips.length, 3)
  assert.equal(audio.plan.clips.every((clip) => clip.role === 'audio'), true)
  assert.equal(audio.plan.clips.some((clip) => clip.role === 'shot' || clip.role === 'overlay'), false)
  const exportCommand = audio.commands.find((item) => item.command.type === 'Export')
  assert.ok(exportCommand)
  assert.deepEqual(exportCommand.command.payload, {
    format: 'wav',
    sampleRate: 48000,
    channels: 2,
    bitDepth: 16,
  })
})

test('media adaptation fixture preserves existing source digest, original audio and target spec', () => {
  assert.equal(media.meta.kind, 'media-adaptation')
  assert.equal(media.meta.sourceMutable, false)
  const sourceRef = media.project.sourceRefs[0]
  assert.ok(sourceRef)
  assert.equal(media.meta.sourceDigest, sourceRef.digest)
  assert.deepEqual(media.meta.originalSourceRef, sourceRef)
  const videoClip = media.plan.clips.find((clip) => clip.id === 'clip-source-video')
  const audioClip = media.plan.clips.find((clip) => clip.id === 'clip-original-audio')
  assert.ok(videoClip)
  assert.ok(audioClip)
  assert.equal(videoClip.locked, true)
  assert.equal(audioClip.locked, true)
  assert.equal(videoClip.accepted?.digest, sourceRef.digest)
  assert.equal(audioClip.references[0]?.digest, sourceRef.digest)
  assert.deepEqual(media.project.spec, {
    mode: 'audio-visual',
    fps: { numerator: 30, denominator: 1 },
    sampleRate: 48000,
    durationTicks: 480000,
    width: 1280,
    height: 720,
  })
  assert.equal(media.tick.expectedTicksPerFrame, 1600)
  const taskIds = media.plan.tasks.map((task) => task.id)
  assert.ok(taskIds.includes('task-extract'))
  assert.ok(taskIds.includes('task-subtitle-revise'))
  assert.ok(taskIds.includes('task-preserve-audio'))
  const exportCommand = media.commands.find((item) => item.command.type === 'Export')
  assert.ok(exportCommand)
  const payload = exportCommand.command.payload as { format: string; width?: number; height?: number }
  assert.equal(payload.format, 'mp4')
  assert.equal(payload.width, 1280)
  assert.equal(payload.height, 720)
})

test('fixtures collectively cover all 12 command discriminants and all 12 event types', () => {
  const types = new Set<CommandType>()
  const eventTypes = new Set<string>()
  for (const [, fixture] of allFixtures) {
    for (const item of fixture.commands) types.add(item.command.type)
    for (const event of fixture.events) eventTypes.add(event.type)
  }
  assert.deepEqual([...types].sort(), [
    'Accept',
    'Cancel',
    'Confirm',
    'EditClip',
    'Export',
    'Plan',
    'Redo',
    'Reject',
    'Retry',
    'RevisePlan',
    'SetFact',
    'Undo',
  ])
  assert.deepEqual([...eventTypes].sort(), Object.values(COMMAND_EVENTS).sort())
})
