import assert from 'node:assert/strict'
import test from 'node:test'
import {
  buildExportProjection,
  compositionDigest,
  exportDigest,
  getClipRate,
  isPlaceholderClip,
  listPlaceholders,
  monitorAudibleTrackIds,
} from '../../packages/composition/src/index.ts'
import type { Clip } from '../../packages/composition/src/index.ts'
import {
  REF_A,
  REF_B,
  REF_C,
  applyEdit,
  applyUndo,
  baseAV,
  baseAudio,
  clipById,
  expectFail,
  makeClip,
  makeTrack,
  trackById,
  tryEdit,
} from './helpers.ts'

test('placeholder clips store constraints without media and resolve later', () => {
  const initial = baseAV()
  const placeholder = makeClip('clip-1', 'track-shot', 'shot', {
    span: { start: 0, end: 192000 },
    intent: 'rain umbrella opening shot',
    constraints: ['keep-product-visible', 'no-black-frames'],
  })
  assert.equal(isPlaceholderClip(placeholder), true)
  assert.equal(placeholder.references.length, 0)
  assert.equal(placeholder.accepted, undefined)

  const withPlaceholder = applyEdit(initial, { type: 'AddClip', clip: placeholder }, 'c-add')
  assert.equal(withPlaceholder.clips.length, 1)
  assert.ok(compositionDigest(withPlaceholder) !== compositionDigest(initial))
  assert.equal(isPlaceholderClip(clipById(withPlaceholder, 'clip-1')), true)
  assert.deepEqual(
    listPlaceholders(withPlaceholder).map((clip) => clip.id),
    ['clip-1'],
  )
  assert.deepEqual(clipById(withPlaceholder, 'clip-1').constraints, [
    'keep-product-visible',
    'no-black-frames',
  ])
  assert.equal(getClipRate(clipById(withPlaceholder, 'clip-1')).numerator, 1)
  assert.equal(getClipRate(clipById(withPlaceholder, 'clip-1')).denominator, 1)

  const resolved = applyEdit(
    withPlaceholder,
    {
      type: 'EditClip',
      clipId: 'clip-1',
      patch: {
        intent: 'rain umbrella opening shot v2',
        references: [REF_A],
        accepted: REF_A,
      },
    },
    'c-resolve',
  )
  const resolvedClip = clipById(resolved, 'clip-1')
  assert.equal(isPlaceholderClip(resolvedClip), false)
  assert.deepEqual(resolvedClip.references, [REF_A])
  assert.deepEqual(resolvedClip.accepted, REF_A)
  assert.equal(resolvedClip.intent, 'rain umbrella opening shot v2')
  assert.deepEqual(listPlaceholders(resolved), [])
  assert.equal(clipById(withPlaceholder, 'clip-1').intent, 'rain umbrella opening shot')

  const withCleared = applyEdit(
    resolved,
    { type: 'EditClip', clipId: 'clip-1', patch: { accepted: null, references: [] } },
    'c-clear',
  )
  assert.equal(isPlaceholderClip(clipById(withCleared, 'clip-1')), true)
  assert.equal(clipById(withCleared, 'clip-1').accepted, undefined)

  const snapshot = compositionDigest(withPlaceholder)
  const rev = withPlaceholder.revision
  const badUnknown = { ...makeClip('clip-x', 'track-shot', 'shot'), extra: true } as unknown as Clip
  expectFail(tryEdit(withPlaceholder, { type: 'AddClip', clip: badUnknown }), 'INVALID_SCHEMA')
  expectFail(
    tryEdit(withPlaceholder, {
      type: 'AddClip',
      clip: makeClip('clip-1', 'track-overlay', 'overlay'),
    }),
    'DUPLICATE_ID',
  )
  expectFail(
    tryEdit(withPlaceholder, {
      type: 'AddClip',
      clip: makeClip('clip-role', 'track-shot', 'audio'),
    }),
    'CLIP_ROLE_MISMATCH',
  )
  expectFail(
    tryEdit(withPlaceholder, {
      type: 'AddClip',
      clip: makeClip('clip-oob', 'track-shot', 'shot', { span: { start: 0, end: 576001 } }),
    }),
    'CLIP_OUT_OF_BOUNDS',
  )
  expectFail(
    tryEdit(withPlaceholder, {
      type: 'AddClip',
      clip: makeClip('clip-no-track', 'track-missing', 'shot'),
    }),
    'NOT_FOUND',
  )
  expectFail(
    tryEdit(withPlaceholder, {
      type: 'AddClip',
      clip: makeClip('clip-negative-source', 'track-shot', 'shot', {
        sourceIn: -1,
      }),
    }),
    'INVALID_SCHEMA',
  )
  assert.equal(compositionDigest(withPlaceholder), snapshot)
  assert.equal(withPlaceholder.revision, rev)
})

test('tracks support ordered add/remove, rename and collapse flags', () => {
  const base = baseAV()
  const voice = makeTrack('track-voice', 'audio', { name: 'Voice' })
  const withTrack = applyEdit(
    base,
    { type: 'AddTrack', track: voice, index: 2 },
    'c-track',
  )
  assert.deepEqual(
    withTrack.tracks.map((track) => track.id),
    ['track-shot', 'track-overlay', 'track-voice', 'track-audio'],
  )
  assert.equal(trackById(withTrack, 'track-voice').name, 'Voice')

  const withFlags = applyEdit(
    withTrack,
    { type: 'SetTrackFlags', trackId: 'track-voice', flags: { collapsed: true, name: 'VO' } },
    'c-flags',
  )
  assert.equal(trackById(withFlags, 'track-voice').collapsed, true)
  assert.equal(trackById(withFlags, 'track-voice').name, 'VO')
  assert.ok(compositionDigest(withFlags) !== compositionDigest(withTrack))

  const withClip = applyEdit(
    withFlags,
    {
      type: 'AddClip',
      clip: makeClip('clip-vo', 'track-voice', 'audio', {
        span: { start: 0, end: 48000 },
        references: [REF_C],
        accepted: REF_C,
      }),
    },
    'c-clip',
  )
  const snapshot = compositionDigest(withClip)
  expectFail(
    tryEdit(withClip, { type: 'RemoveTrack', trackId: 'track-voice' }),
    'TRACK_NOT_EMPTY',
  )
  assert.equal(compositionDigest(withClip), snapshot)

  const withoutEmpty = applyEdit(
    withFlags,
    { type: 'RemoveTrack', trackId: 'track-voice' },
    'c-remove',
  )
  assert.deepEqual(
    withoutEmpty.tracks.map((track) => track.id),
    ['track-shot', 'track-overlay', 'track-audio'],
  )
  const restored = applyUndo(withoutEmpty, 'c-remove', 'u-remove')
  assert.equal(compositionDigest(restored), compositionDigest(withFlags))
  assert.deepEqual(
    restored.tracks.map((track) => track.id),
    ['track-shot', 'track-overlay', 'track-voice', 'track-audio'],
  )

  expectFail(
    tryEdit(base, { type: 'AddTrack', track: makeTrack('track-audio', 'audio') }),
    'DUPLICATE_ID',
  )
  expectFail(
    tryEdit(base, { type: 'AddTrack', track: makeTrack('bad id', 'audio') }),
    'INVALID_SCHEMA',
  )
  expectFail(
    tryEdit(base, { type: 'AddTrack', track: voice, index: 99 }),
    'INVALID_COMMAND',
  )
  expectFail(
    tryEdit(base, { type: 'SetTrackFlags', trackId: 'track-missing', flags: { muted: true } }),
    'NOT_FOUND',
  )
  expectFail(
    tryEdit(base, { type: 'SetTrackFlags', trackId: 'track-audio', flags: {} }),
    'INVALID_COMMAND',
  )
  expectFail(
    tryEdit(base, {
      type: 'SetTrackFlags',
      trackId: 'track-audio',
      flags: { muted: true, extra: true } as never,
    }),
    'INVALID_SCHEMA',
  )
})

test('pure audio hides visual groups by default while retaining visual clips and references', () => {
  let state = baseAudio()
  assert.deepEqual(trackById(state, 'track-shot').hidden, true)
  assert.deepEqual(trackById(state, 'track-overlay').hidden, true)
  assert.deepEqual(trackById(state, 'track-audio').hidden, false)

  state = applyEdit(
    state,
    {
      type: 'AddClip',
      clip: makeClip('clip-visual-hidden', 'track-shot', 'shot', {
        span: { start: 0, end: 48000 },
        references: [REF_B],
        accepted: REF_B,
        constraints: ['keep-reference'],
      }),
    },
    'c-visual',
  )
  state = applyEdit(
    state,
    {
      type: 'AddClip',
      clip: makeClip('clip-audio', 'track-audio', 'audio', {
        span: { start: 0, end: 96000 },
        references: [REF_A],
        accepted: REF_A,
      }),
    },
    'c-audio',
  )

  assert.equal(clipById(state, 'clip-visual-hidden').references.length, 1)
  assert.deepEqual(clipById(state, 'clip-visual-hidden').accepted, REF_B)
  assert.equal(listPlaceholders(state).length, 0)

  const projection = buildExportProjection(state)
  assert.equal(projection.mode, 'audio')
  assert.equal(projection.frameCount, null)
  assert.deepEqual(projection.timebase, {
    timebase: 48000,
    ticksPerFrame: null,
    fps: null,
    sampleRate: 48000,
  })
  assert.deepEqual(
    projection.tracks.map((track) => track.id),
    ['track-audio'],
  )
  assert.deepEqual(
    projection.clips.map((clip) => clip.id),
    ['clip-audio'],
  )

  const unhidden = applyEdit(
    state,
    { type: 'SetTrackFlags', trackId: 'track-shot', flags: { hidden: false } },
    'c-unhide',
  )
  assert.equal(trackById(unhidden, 'track-shot').hidden, false)
  assert.equal(clipById(unhidden, 'clip-visual-hidden').references[0]?.digest, REF_B.digest)
  assert.deepEqual(
    buildExportProjection(unhidden).tracks.map((track) => track.id),
    ['track-audio'],
  )
  assert.deepEqual(
    buildExportProjection(unhidden).clips.map((clip) => clip.id),
    ['clip-audio'],
  )
})

test('mute and hide are non-destructive; solo is monitor-only and never changes export', () => {
  let state = baseAV()
  state = applyEdit(state, { type: 'AddTrack', track: makeTrack('track-music', 'audio') }, 'c-music')
  state = applyEdit(
    state,
    {
      type: 'AddClip',
      clip: makeClip('clip-shot', 'track-shot', 'shot', {
        span: { start: 0, end: 192000 },
        references: [REF_A],
        accepted: REF_A,
      }),
    },
    'c-shot',
  )
  state = applyEdit(
    state,
    {
      type: 'AddClip',
      clip: makeClip('clip-rain', 'track-audio', 'audio', {
        span: { start: 0, end: 96000 },
        references: [REF_B],
        accepted: REF_B,
      }),
    },
    'c-rain',
  )
  state = applyEdit(
    state,
    {
      type: 'AddClip',
      clip: makeClip('clip-music', 'track-music', 'audio', {
        span: { start: 0, end: 96000 },
        references: [REF_C],
        accepted: REF_C,
      }),
    },
    'c-music-clip',
  )

  const baselineExport = buildExportProjection(state)
  const baselineExportDigest = exportDigest(state)
  assert.equal(baselineExport.frameCount, 300)
  assert.deepEqual(
    baselineExport.clips.map((clip) => clip.id),
    ['clip-shot', 'clip-rain', 'clip-music'],
  )
  assert.deepEqual(monitorAudibleTrackIds(state), ['track-audio', 'track-music'])

  const muted = applyEdit(
    state,
    { type: 'SetTrackFlags', trackId: 'track-audio', flags: { muted: true } },
    'c-mute',
  )
  assert.deepEqual(
    buildExportProjection(muted).clips.map((clip) => clip.id),
    ['clip-shot', 'clip-music'],
  )
  assert.ok(exportDigest(muted) !== baselineExportDigest)
  assert.deepEqual(clipById(muted, 'clip-rain').references, [REF_B])
  assert.deepEqual(clipById(muted, 'clip-rain').accepted, REF_B)
  assert.deepEqual(monitorAudibleTrackIds(muted), ['track-music'])

  const solo = applyEdit(
    state,
    { type: 'SetTrackFlags', trackId: 'track-audio', flags: { solo: true } },
    'c-solo',
  )
  assert.equal(trackById(solo, 'track-audio').solo, true)
  assert.deepEqual(monitorAudibleTrackIds(solo), ['track-audio'])
  assert.deepEqual(buildExportProjection(solo), baselineExport)
  assert.equal(exportDigest(solo), baselineExportDigest)
  assert.ok(compositionDigest(solo) !== compositionDigest(state))
  assert.deepEqual(clipById(solo, 'clip-rain').references, [REF_B])

  const soloBoth = applyEdit(
    solo,
    { type: 'SetTrackFlags', trackId: 'track-music', flags: { solo: true } },
    'c-solo-both',
  )
  assert.deepEqual(monitorAudibleTrackIds(soloBoth), ['track-audio', 'track-music'])
  assert.equal(exportDigest(soloBoth), baselineExportDigest)

  const collapsed = applyEdit(
    state,
    { type: 'SetTrackFlags', trackId: 'track-audio', flags: { collapsed: true } },
    'c-collapse',
  )
  assert.equal(trackById(collapsed, 'track-audio').collapsed, true)
  assert.equal(exportDigest(collapsed), baselineExportDigest)
  assert.deepEqual(buildExportProjection(collapsed), baselineExport)

  const hidden = applyEdit(
    state,
    { type: 'SetTrackFlags', trackId: 'track-shot', flags: { hidden: true } },
    'c-hide',
  )
  assert.deepEqual(
    buildExportProjection(hidden).clips.map((clip) => clip.id),
    ['clip-rain', 'clip-music'],
  )
  assert.deepEqual(clipById(hidden, 'clip-shot').references, [REF_A])
  const unhidden = applyEdit(
    hidden,
    { type: 'SetTrackFlags', trackId: 'track-shot', flags: { hidden: false } },
    'c-unhide',
  )
  assert.equal(exportDigest(unhidden), baselineExportDigest)

  const undone = applyUndo(muted, 'c-mute', 'u-mute')
  assert.equal(compositionDigest(undone), compositionDigest(state))
  assert.equal(exportDigest(undone), baselineExportDigest)
})
