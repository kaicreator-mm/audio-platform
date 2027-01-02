import assert from 'node:assert/strict'
import test from 'node:test'
import {
  createComposition,
  durationFrames,
  frameSpan,
  spanToFrameRange,
  timebaseForSpec,
} from '../../packages/composition/src/index.ts'
import {
  SPEC_AUDIO_17S,
  SPEC_AV_12S,
  SPEC_NTSC_300F,
  applyEdit,
  baseNTSC,
  clipById,
  expectFail,
  makeClip,
  unwrap,
} from './helpers.ts'

test('12s at 25fps/48k is exactly 300 frames and the L3 third shot [288000,432000)', () => {
  const state = unwrap(
    createComposition({ projectId: 'proj-umbrella', spec: SPEC_AV_12S }),
  )
  assert.equal(state.schemaVersion, '1')
  assert.equal(state.revision, 0)
  assert.deepEqual(state.clips, [])
  assert.deepEqual(state.transitions, [])
  assert.deepEqual(state.history, { undo: [], redo: [] })
  assert.equal(state.spec.mode, 'audio-visual')

  assert.deepEqual(unwrap(timebaseForSpec(SPEC_AV_12S)), {
    timebase: 48000,
    ticksPerFrame: 1920,
    fps: { numerator: 25, denominator: 1 },
    sampleRate: 48000,
  })
  assert.equal(unwrap(durationFrames(SPEC_AV_12S)), 300)
  assert.deepEqual(unwrap(spanToFrameRange({ start: 288000, end: 432000 }, SPEC_AV_12S)), {
    startFrame: 150,
    endFrame: 225,
  })
  assert.deepEqual(unwrap(frameSpan(SPEC_AV_12S, 150, 225)), { start: 288000, end: 432000 })
  assert.deepEqual(unwrap(frameSpan(SPEC_AV_12S, 0, 300)), { start: 0, end: 576000 })

  assert.deepEqual(
    state.tracks.map((track) => [track.id, track.role, track.hidden]),
    [
      ['track-shot', 'shot', false],
      ['track-overlay', 'overlay', false],
      ['track-audio', 'audio', false],
    ],
  )
  for (const track of state.tracks) {
    assert.equal(track.locked, false)
    assert.equal(track.collapsed, false)
    assert.equal(track.muted, false)
    assert.equal(track.solo, false)
  }
})

test('fractional 30000/1001 fps uses exact rational ticks with no frame rounding', () => {
  assert.deepEqual(unwrap(timebaseForSpec(SPEC_NTSC_300F)), {
    timebase: 240000,
    ticksPerFrame: 8008,
    fps: { numerator: 30000, denominator: 1001 },
    sampleRate: 48000,
  })
  assert.equal(unwrap(durationFrames(SPEC_NTSC_300F)), 300)
  assert.deepEqual(unwrap(frameSpan(SPEC_NTSC_300F, 150, 225)), {
    start: 1201200,
    end: 1801800,
  })
  assert.deepEqual(unwrap(spanToFrameRange({ start: 1201200, end: 1801800 }, SPEC_NTSC_300F)), {
    startFrame: 150,
    endFrame: 225,
  })
  const state = unwrap(createComposition({ projectId: 'proj-ntsc', spec: SPEC_NTSC_300F }))
  assert.equal(state.spec.mode, 'audio-visual')
  if (state.spec.mode === 'audio-visual') assert.equal(state.spec.durationTicks, 2402400)

  expectFail(frameSpan(SPEC_NTSC_300F, 150.5, 225), 'INVALID_SCHEMA')
  expectFail(spanToFrameRange({ start: 1201201, end: 1801800 }, SPEC_NTSC_300F), 'FRAME_ALIGNMENT')
  expectFail(spanToFrameRange({ start: 1201200, end: 1801800.5 }, SPEC_NTSC_300F), 'INVALID_SCHEMA')
  expectFail(
    createComposition({
      projectId: 'proj-ntsc',
      spec: { ...SPEC_NTSC_300F, durationTicks: 2402399 },
    }),
    'INVALID_SCHEMA',
  )
  expectFail(
    timebaseForSpec({
      mode: 'audio-visual',
      fps: { numerator: 30000, denominator: 0 },
      sampleRate: 48000,
      durationTicks: 48000,
      width: 640,
      height: 360,
    }),
    'INVALID_SCHEMA',
  )

  let editState = baseNTSC()
  editState = applyEdit(
    editState,
    {
      type: 'AddClip',
      clip: makeClip('clip-ntsc', 'track-overlay', 'overlay', {
        span: { start: 0, end: 2402400 },
        sourceIn: 0,
      }),
    },
    'c-ntsc',
  )
  editState = applyEdit(
    editState,
    {
      type: 'SplitClip',
      clipId: 'clip-ntsc',
      atTick: 1201200,
      rightClipId: 'clip-ntsc-b',
    },
    'c-ntsc-split',
  )
  const left = clipById(editState, 'clip-ntsc')
  const right = clipById(editState, 'clip-ntsc-b')
  assert.deepEqual(left.span, { start: 0, end: 1201200 })
  assert.equal(left.sourceIn, 0)
  assert.deepEqual(right.span, { start: 1201200, end: 2402400 })
  assert.equal(right.sourceIn, 1201200)
  assert.deepEqual(unwrap(spanToFrameRange(left.span, SPEC_NTSC_300F)), {
    startFrame: 0,
    endFrame: 150,
  })
  assert.deepEqual(unwrap(spanToFrameRange(right.span, SPEC_NTSC_300F)), {
    startFrame: 150,
    endFrame: 300,
  })
})

test('audio project ticks are samples, has no frame grid and hides visual groups by default', () => {
  const state = unwrap(createComposition({ projectId: 'proj-rain', spec: SPEC_AUDIO_17S }))
  assert.deepEqual(unwrap(timebaseForSpec(SPEC_AUDIO_17S)), {
    timebase: 48000,
    ticksPerFrame: null,
    fps: null,
    sampleRate: 48000,
  })
  expectFail(durationFrames(SPEC_AUDIO_17S), 'FRAMES_NOT_APPLICABLE')
  expectFail(spanToFrameRange({ start: 0, end: 48000 }, SPEC_AUDIO_17S), 'FRAMES_NOT_APPLICABLE')
  expectFail(frameSpan(SPEC_AUDIO_17S, 0, 1), 'FRAMES_NOT_APPLICABLE')

  assert.deepEqual(
    state.tracks.map((track) => [track.id, track.role, track.hidden]),
    [
      ['track-shot', 'shot', true],
      ['track-overlay', 'overlay', true],
      ['track-audio', 'audio', false],
    ],
  )

  expectFail(
    createComposition({
      projectId: 'proj-bad',
      spec: { ...SPEC_AUDIO_17S, sampleRate: 0 },
    }),
    'INVALID_SCHEMA',
  )
  expectFail(
    createComposition({
      projectId: 'proj-bad',
      spec: { ...SPEC_AUDIO_17S, durationTicks: 0 },
    }),
    'INVALID_SCHEMA',
  )
  expectFail(
    createComposition({
      projectId: '',
      spec: SPEC_AUDIO_17S,
    }),
    'INVALID_SCHEMA',
  )
})

test('safe-integer checks reject unsafe ticks and non-id project ids', () => {
  expectFail(
    createComposition({
      projectId: 'proj-unsafe',
      spec: { ...SPEC_AV_12S, durationTicks: 9007199254740992 },
    }),
    'INVALID_SCHEMA',
  )
  expectFail(
    frameSpan(SPEC_AV_12S, 0, 9007199254741),
    'INVALID_SCHEMA',
  )
  expectFail(
    spanToFrameRange({ start: 0, end: 9007199254740992 }, SPEC_AV_12S),
    'INVALID_SCHEMA',
  )
  expectFail(
    createComposition({ projectId: 'bad project id', spec: SPEC_AV_12S }),
    'INVALID_SCHEMA',
  )
  expectFail(
    createComposition({
      projectId: 'proj-bad-dims',
      spec: {
        mode: 'audio-visual',
        fps: { numerator: 25, denominator: 1 },
        sampleRate: 48000,
        durationTicks: 576000,
        width: 0,
        height: 1080,
      },
    }),
    'INVALID_SCHEMA',
  )
})
