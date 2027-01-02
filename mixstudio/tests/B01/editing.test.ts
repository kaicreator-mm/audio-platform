import assert from 'node:assert/strict'
import test from 'node:test'
import {
  compositionDigest,
  createTimelineView,
  getClipRate,
  isPlaceholderClip,
  setSnapEnabled,
  setTimelineZoom,
  snapMoveStart,
  snapTick,
  spanToFrameRange,
  zoomTimeline,
} from '../../packages/composition/src/index.ts'
import {
  REF_A,
  REF_B,
  SPEC_AV_12S,
  applyEdit,
  baseAV,
  baseNTSC,
  clipById,
  expectFail,
  makeClip,
  rateOf,
  trackById,
  tryEdit,
  unwrap,
} from './helpers.ts'

test('move changes only timeline position/track and preserves duration, sourceIn and references', () => {
  let state = baseAV()
  state = applyEdit(
    state,
    {
      type: 'AddClip',
      clip: makeClip('clip-shot-3', 'track-shot', 'shot', {
        span: { start: 288000, end: 432000 },
        sourceIn: 4800,
        references: [REF_A],
        accepted: REF_A,
        intent: 'third shot',
      }),
    },
    'c-add',
  )
  const beforeDigest = compositionDigest(state)
  const moved = applyEdit(
    state,
    { type: 'MoveClip', clipId: 'clip-shot-3', startTick: 192000 },
    'c-move',
  )
  const movedClip = clipById(moved, 'clip-shot-3')
  assert.deepEqual(movedClip.span, { start: 192000, end: 336000 })
  assert.equal(movedClip.sourceIn, 4800)
  assert.deepEqual(movedClip.references, [REF_A])
  assert.deepEqual(movedClip.accepted, REF_A)
  assert.equal(movedClip.trackId, 'track-shot')
  assert.deepEqual(clipById(state, 'clip-shot-3').span, { start: 288000, end: 432000 })
  assert.ok(compositionDigest(moved) !== beforeDigest)

  const snapshot = compositionDigest(moved)
  const rev = moved.revision
  expectFail(
    tryEdit(moved, { type: 'MoveClip', clipId: 'clip-shot-3', startTick: 575000 }),
    'CLIP_OUT_OF_BOUNDS',
  )
  expectFail(
    tryEdit(moved, { type: 'MoveClip', clipId: 'clip-shot-3', startTick: -1 }),
    'INVALID_SCHEMA',
  )
  expectFail(
    tryEdit(moved, { type: 'MoveClip', clipId: 'clip-shot-3', startTick: 100.5 }),
    'INVALID_SCHEMA',
  )
  expectFail(
    tryEdit(moved, { type: 'MoveClip', clipId: 'clip-missing', startTick: 0 }),
    'NOT_FOUND',
  )
  expectFail(
    tryEdit(moved, {
      type: 'MoveClip',
      clipId: 'clip-shot-3',
      startTick: 0,
      trackId: 'track-audio',
    }),
    'CLIP_ROLE_MISMATCH',
  )
  expectFail(
    tryEdit(moved, {
      type: 'MoveClip',
      clipId: 'clip-shot-3',
      startTick: 0,
      trackId: 'track-missing',
    }),
    'NOT_FOUND',
  )
  assert.equal(compositionDigest(moved), snapshot)
  assert.equal(moved.revision, rev)

  const withTrack = applyEdit(
    moved,
    { type: 'AddTrack', track: { ...trackById(moved, 'track-shot'), id: 'track-shot-2' } },
    'c-track-2',
  )
  const movedTrack = applyEdit(
    withTrack,
    {
      type: 'MoveClip',
      clipId: 'clip-shot-3',
      startTick: 0,
      trackId: 'track-shot-2',
    },
    'c-move-track',
  )
  assert.equal(clipById(movedTrack, 'clip-shot-3').trackId, 'track-shot-2')
  assert.deepEqual(clipById(movedTrack, 'clip-shot-3').span, { start: 0, end: 144000 })
  assert.equal(clipById(movedTrack, 'clip-shot-3').sourceIn, 4800)
})

test('trim adjusts sourceIn for the start edge without mutating source references', () => {
  let state = baseAV()
  state = applyEdit(
    state,
    {
      type: 'AddClip',
      clip: makeClip('clip-rain', 'track-audio', 'audio', {
        span: { start: 96000, end: 288000 },
        sourceIn: 4800,
        references: [REF_A],
        accepted: REF_A,
      }),
    },
    'c-add',
  )
  let next = applyEdit(
    state,
    { type: 'TrimClip', clipId: 'clip-rain', edge: 'end', toTick: 240000 },
    'c-trim-end',
  )
  assert.deepEqual(clipById(next, 'clip-rain').span, { start: 96000, end: 240000 })
  assert.equal(clipById(next, 'clip-rain').sourceIn, 4800)
  assert.deepEqual(clipById(next, 'clip-rain').references, [REF_A])

  next = applyEdit(
    next,
    { type: 'TrimClip', clipId: 'clip-rain', edge: 'start', toTick: 144000 },
    'c-trim-in',
  )
  assert.deepEqual(clipById(next, 'clip-rain').span, { start: 144000, end: 240000 })
  assert.equal(clipById(next, 'clip-rain').sourceIn, 52800)

  next = applyEdit(
    next,
    { type: 'TrimClip', clipId: 'clip-rain', edge: 'start', toTick: 120000 },
    'c-trim-out',
  )
  assert.deepEqual(clipById(next, 'clip-rain').span, { start: 120000, end: 240000 })
  assert.equal(clipById(next, 'clip-rain').sourceIn, 28800)
  assert.deepEqual(clipById(next, 'clip-rain').accepted, REF_A)
  assert.deepEqual(clipById(next, 'clip-rain').references, [REF_A])

  const snapshot = compositionDigest(next)
  const rev = next.revision
  expectFail(
    tryEdit(next, { type: 'TrimClip', clipId: 'clip-rain', edge: 'start', toTick: 0 }),
    'SOURCE_RANGE',
  )
  expectFail(
    tryEdit(next, { type: 'TrimClip', clipId: 'clip-rain', edge: 'start', toTick: 240000 }),
    'INVALID_SCHEMA',
  )
  expectFail(
    tryEdit(next, { type: 'TrimClip', clipId: 'clip-rain', edge: 'end', toTick: 120000 }),
    'INVALID_SCHEMA',
  )
  expectFail(
    tryEdit(next, { type: 'TrimClip', clipId: 'clip-rain', edge: 'end', toTick: 576001 }),
    'CLIP_OUT_OF_BOUNDS',
  )
  expectFail(
    tryEdit(next, { type: 'TrimClip', clipId: 'clip-rain', edge: 'start', toTick: 100.5 }),
    'INVALID_SCHEMA',
  )
  expectFail(
    tryEdit(next, {
      type: 'TrimClip',
      clipId: 'clip-rain',
      edge: 'middle' as never,
      toTick: 130000,
    }),
    'INVALID_COMMAND',
  )
  assert.equal(compositionDigest(next), snapshot)
  assert.equal(next.revision, rev)

  let rateState = baseAV()
  rateState = applyEdit(
    rateState,
    {
      type: 'AddClip',
      clip: makeClip('clip-rate', 'track-audio', 'audio', {
        span: { start: 0, end: 192000 },
        sourceIn: 100,
      }),
    },
    'c-rate-add',
  )
  rateState = applyEdit(
    rateState,
    { type: 'SetClipRate', clipId: 'clip-rate', rate: rateOf(2, 1) },
    'c-rate-set',
  )
  rateState = applyEdit(
    rateState,
    { type: 'TrimClip', clipId: 'clip-rate', edge: 'start', toTick: 10 },
    'c-rate-trim-1',
  )
  assert.equal(clipById(rateState, 'clip-rate').sourceIn, 120)
  rateState = applyEdit(
    rateState,
    { type: 'TrimClip', clipId: 'clip-rate', edge: 'start', toTick: 21 },
    'c-rate-trim-2',
  )
  assert.equal(clipById(rateState, 'clip-rate').sourceIn, 142)
  rateState = applyEdit(
    rateState,
    { type: 'SetClipRate', clipId: 'clip-rate', rate: rateOf(1, 2) },
    'c-rate-half',
  )
  expectFail(
    tryEdit(rateState, {
      type: 'TrimClip',
      clipId: 'clip-rate',
      edge: 'start',
      toTick: 26,
    }),
    'NON_INTEGER_SOURCE_TICK',
  )
  const half = applyEdit(
    rateState,
    { type: 'TrimClip', clipId: 'clip-rate', edge: 'start', toTick: 31 },
    'c-rate-half-trim',
  )
  assert.equal(clipById(half, 'clip-rate').sourceIn, 147)
})

test('split adds left-length times rate to right sourceIn and copies clip metadata', () => {
  let state = baseAV()
  const sourceClip = makeClip('clip-shot-3', 'track-shot', 'shot', {
    span: { start: 288000, end: 432000 },
    sourceIn: 4800,
    accepted: REF_A,
    references: [REF_A],
    intent: 'third shot holds umbrella',
    constraints: ['keep-product-visible'],
    transforms: { opacity: 1 },
  })
  state = applyEdit(state, { type: 'AddClip', clip: sourceClip }, 'c-add')
  state = applyEdit(
    state,
    {
      type: 'SplitClip',
      clipId: 'clip-shot-3',
      atTick: 345600,
      rightClipId: 'clip-shot-3b',
    },
    'c-split',
  )
  assert.deepEqual(
    state.clips.map((clip) => clip.id),
    ['clip-shot-3', 'clip-shot-3b'],
  )
  const left = clipById(state, 'clip-shot-3')
  const right = clipById(state, 'clip-shot-3b')
  assert.deepEqual(left.span, { start: 288000, end: 345600 })
  assert.equal(left.sourceIn, 4800)
  assert.deepEqual(right.span, { start: 345600, end: 432000 })
  assert.equal(right.sourceIn, 62400)
  assert.equal(right.trackId, 'track-shot')
  assert.equal(right.role, 'shot')
  assert.deepEqual(right.accepted, REF_A)
  assert.deepEqual(right.references, [REF_A])
  assert.equal(right.intent, 'third shot holds umbrella')
  assert.deepEqual(right.constraints, ['keep-product-visible'])
  assert.deepEqual(right.transforms, { opacity: 1 })
  assert.equal(right.locked, false)
  assert.deepEqual(clipById(state, 'clip-shot-3'), left)

  const snapshot = compositionDigest(state)
  const rev = state.revision
  expectFail(
    tryEdit(state, {
      type: 'SplitClip',
      clipId: 'clip-shot-3',
      atTick: 288000,
      rightClipId: 'clip-bad-1',
    }),
    'INVALID_COMMAND',
    'split-outside-span',
  )
  expectFail(
    tryEdit(state, {
      type: 'SplitClip',
      clipId: 'clip-shot-3',
      atTick: 345600,
      rightClipId: 'clip-bad-2',
    }),
    'INVALID_COMMAND',
    'split-outside-span',
  )
  expectFail(
    tryEdit(state, {
      type: 'SplitClip',
      clipId: 'clip-shot-3',
      atTick: 300000.5,
      rightClipId: 'clip-bad-3',
    }),
    'INVALID_SCHEMA',
  )
  expectFail(
    tryEdit(state, {
      type: 'SplitClip',
      clipId: 'clip-shot-3',
      atTick: 300000,
      rightClipId: 'clip-shot-3',
    }),
    'INVALID_COMMAND',
    'same-clip-id',
  )
  expectFail(
    tryEdit(state, {
      type: 'SplitClip',
      clipId: 'clip-shot-3',
      atTick: 300000,
      rightClipId: 'clip-shot-3b',
    }),
    'DUPLICATE_ID',
  )
  expectFail(
    tryEdit(state, {
      type: 'SplitClip',
      clipId: 'clip-missing',
      atTick: 300000,
      rightClipId: 'clip-new',
    }),
    'NOT_FOUND',
  )
  assert.equal(compositionDigest(state), snapshot)
  assert.equal(state.revision, rev)

  let rateState = baseAV()
  rateState = applyEdit(
    rateState,
    {
      type: 'AddClip',
      clip: makeClip('clip-double', 'track-overlay', 'overlay', {
        span: { start: 0, end: 576000 },
        sourceIn: 1000,
        transforms: { rate: { numerator: 2, denominator: 1 } },
      }),
    },
    'c-rate-add',
  )
  rateState = applyEdit(
    rateState,
    {
      type: 'SplitClip',
      clipId: 'clip-double',
      atTick: 144000,
      rightClipId: 'clip-double-right',
    },
    'c-rate-split',
  )
  assert.equal(clipById(rateState, 'clip-double-right').sourceIn, 289000)
  rateState = applyEdit(
    rateState,
    {
      type: 'SplitClip',
      clipId: 'clip-double-right',
      atTick: 288000,
      rightClipId: 'clip-double-right-2',
    },
    'c-rate-split-2',
  )
  assert.equal(clipById(rateState, 'clip-double-right-2').sourceIn, 577000)

  let halfState = baseAV()
  halfState = applyEdit(
    halfState,
    {
      type: 'AddClip',
      clip: makeClip('clip-half', 'track-audio', 'audio', {
        span: { start: 0, end: 576000 },
        transforms: { rate: { numerator: 1, denominator: 2 } },
      }),
    },
    'c-half-add',
  )
  expectFail(
    tryEdit(halfState, {
      type: 'SplitClip',
      clipId: 'clip-half',
      atTick: 3,
      rightClipId: 'clip-half-right',
    }),
    'NON_INTEGER_SOURCE_TICK',
  )
  const halfSplit = applyEdit(
    halfState,
    {
      type: 'SplitClip',
      clipId: 'clip-half',
      atTick: 4,
      rightClipId: 'clip-half-right',
    },
    'c-half-split',
  )
  assert.equal(clipById(halfSplit, 'clip-half-right').sourceIn, 2)
})

test('repeated splits preserve exact source mapping and 300-frame boundaries with no drift', () => {
  let state = baseAV()
  state = applyEdit(
    state,
    {
      type: 'AddClip',
      clip: makeClip('clip-full', 'track-shot', 'shot', {
        span: { start: 0, end: 576000 },
        sourceIn: 1000,
        references: [REF_A],
        accepted: REF_A,
      }),
    },
    'c-add',
  )
  state = applyEdit(
    state,
    { type: 'SplitClip', clipId: 'clip-full', atTick: 144000, rightClipId: 'seg-1' },
    'c-split-1',
  )
  state = applyEdit(
    state,
    { type: 'SplitClip', clipId: 'seg-1', atTick: 288000, rightClipId: 'seg-2' },
    'c-split-2',
  )
  state = applyEdit(
    state,
    { type: 'SplitClip', clipId: 'seg-2', atTick: 432000, rightClipId: 'seg-3' },
    'c-split-3',
  )
  assert.deepEqual(
    state.clips.map((clip) => clip.id),
    ['clip-full', 'seg-1', 'seg-2', 'seg-3'],
  )
  const segments = [
    ['clip-full', 0, 144000, 1000],
    ['seg-1', 144000, 288000, 145000],
    ['seg-2', 288000, 432000, 289000],
    ['seg-3', 432000, 576000, 433000],
  ] as const
  for (const [id, start, end, sourceIn] of segments) {
    const clip = clipById(state, id)
    assert.deepEqual(clip.span, { start, end })
    assert.equal(clip.sourceIn, sourceIn)
    assert.equal(clip.sourceIn - 1000, start)
    assert.deepEqual(clip.references, [REF_A])
    assert.deepEqual(clip.accepted, REF_A)
    assert.deepEqual(unwrap(spanToFrameRange(clip.span, SPEC_AV_12S)), {
      startFrame: start / 1920,
      endFrame: end / 1920,
    })
  }
  assert.equal(
    state.clips.reduce((total, clip) => total + (clip.span.end - clip.span.start), 0),
    576000,
  )

  let doubled = baseAV()
  doubled = applyEdit(
    doubled,
    {
      type: 'AddClip',
      clip: makeClip('clip-r2', 'track-overlay', 'overlay', {
        span: { start: 0, end: 576000 },
        sourceIn: 100,
        transforms: { rate: { numerator: 2, denominator: 1 } },
      }),
    },
    'c-r2-add',
  )
  doubled = applyEdit(
    doubled,
    { type: 'SplitClip', clipId: 'clip-r2', atTick: 144000, rightClipId: 'r2-a' },
    'c-r2-split-1',
  )
  doubled = applyEdit(
    doubled,
    { type: 'SplitClip', clipId: 'r2-a', atTick: 432000, rightClipId: 'r2-b' },
    'c-r2-split-2',
  )
  for (const [id, start, sourceIn] of [
    ['r2-a', 144000, 288100],
    ['r2-b', 432000, 864100],
  ] as const) {
    const clip = clipById(doubled, id)
    assert.equal(clip.span.start, start)
    assert.equal(clip.sourceIn, sourceIn)
    assert.equal(clip.sourceIn - 100, 2 * start)
  }
})

test('duplicate, delete, rate and metadata edits are exact', () => {
  let state = baseAV()
  state = applyEdit(
    state,
    {
      type: 'AddClip',
      clip: makeClip('p-src', 'track-overlay', 'overlay', {
        span: { start: 0, end: 48000 },
        intent: 'price tag layer',
        constraints: ['stay-in-frame'],
      }),
    },
    'c-p',
  )
  state = applyEdit(
    state,
    {
      type: 'AddClip',
      clip: makeClip('a-src', 'track-audio', 'audio', {
        span: { start: 0, end: 96000 },
        sourceIn: 100,
        references: [REF_A],
        accepted: REF_A,
        transforms: { gainDb: -6 },
      }),
    },
    'c-a',
  )

  const duplicated = applyEdit(
    state,
    {
      type: 'DuplicateClip',
      clipId: 'p-src',
      newClipId: 'p-dup',
      offsetTicks: 96000,
    },
    'c-dup',
  )
  assert.deepEqual(
    duplicated.clips.map((clip) => clip.id),
    ['p-src', 'a-src', 'p-dup'],
  )
  const pdup = clipById(duplicated, 'p-dup')
  assert.deepEqual(pdup.span, { start: 96000, end: 144000 })
  assert.equal(pdup.sourceIn, 0)
  assert.equal(pdup.intent, 'price tag layer')
  assert.deepEqual(pdup.constraints, ['stay-in-frame'])
  assert.equal(isPlaceholderClip(pdup), true)
  assert.deepEqual(pdup.references, [])
  assert.deepEqual(clipById(state, 'p-src').span, { start: 0, end: 48000 })

  const dupAudio = applyEdit(
    state,
    {
      type: 'DuplicateClip',
      clipId: 'a-src',
      newClipId: 'a-dup',
      offsetTicks: 96000,
    },
    'c-dup-a',
  )
  const adup = clipById(dupAudio, 'a-dup')
  assert.deepEqual(adup.span, { start: 96000, end: 192000 })
  assert.equal(adup.sourceIn, 100)
  assert.deepEqual(adup.references, [REF_A])
  assert.deepEqual(adup.accepted, REF_A)
  assert.deepEqual(adup.transforms, { gainDb: -6 })

  const snapshot = compositionDigest(duplicated)
  const rev = duplicated.revision
  expectFail(
    tryEdit(duplicated, {
      type: 'DuplicateClip',
      clipId: 'p-src',
      newClipId: 'p-oob',
      offsetTicks: 530000,
    }),
    'CLIP_OUT_OF_BOUNDS',
  )
  expectFail(
    tryEdit(duplicated, {
      type: 'DuplicateClip',
      clipId: 'p-src',
      newClipId: 'p-dup',
      offsetTicks: 0,
    }),
    'DUPLICATE_ID',
  )
  expectFail(
    tryEdit(duplicated, {
      type: 'DuplicateClip',
      clipId: 'p-missing',
      newClipId: 'p-new',
      offsetTicks: 0,
    }),
    'NOT_FOUND',
  )
  expectFail(
    tryEdit(duplicated, {
      type: 'DuplicateClip',
      clipId: 'p-src',
      newClipId: 'p-bad-offset',
      offsetTicks: 1.5,
    }),
    'INVALID_SCHEMA',
  )
  assert.equal(compositionDigest(duplicated), snapshot)
  assert.equal(duplicated.revision, rev)

  const deleted = applyEdit(duplicated, { type: 'DeleteClip', clipId: 'a-src' }, 'c-del')
  assert.deepEqual(
    deleted.clips.map((clip) => clip.id),
    ['p-src', 'p-dup'],
  )
  expectFail(
    tryEdit(deleted, { type: 'DeleteClip', clipId: 'a-src' }),
    'NOT_FOUND',
  )

  const rated = applyEdit(
    deleted,
    { type: 'SetClipRate', clipId: 'p-dup', rate: rateOf(2, 4) },
    'c-rate',
  )
  assert.deepEqual(getClipRate(clipById(rated, 'p-dup')), { numerator: 1, denominator: 2 })
  assert.deepEqual(clipById(rated, 'p-dup').transforms, { rate: { numerator: 1, denominator: 2 } })
  const unitRate = applyEdit(
    rated,
    { type: 'SetClipRate', clipId: 'p-dup', rate: rateOf(1, 1) },
    'c-rate-unit',
  )
  assert.deepEqual(getClipRate(clipById(unitRate, 'p-dup')), { numerator: 1, denominator: 1 })
  assert.equal('rate' in clipById(unitRate, 'p-dup').transforms, false)

  for (const [numerator, denominator] of [
    [0, 1],
    [1, 0],
    [-1, 1],
    [1.5, 1],
    [1, 9007199254740992],
  ] as const) {
    expectFail(
      tryEdit(rated, {
        type: 'SetClipRate',
        clipId: 'p-dup',
        rate: { numerator, denominator },
      }),
      'INVALID_SCHEMA',
    )
  }
  expectFail(
    tryEdit(rated, { type: 'SetClipRate', clipId: 'missing', rate: rateOf(1, 1) }),
    'NOT_FOUND',
  )

  const edited = applyEdit(
    rated,
    {
      type: 'EditClip',
      clipId: 'p-dup',
      patch: {
        intent: 'price tag layer v2',
        constraints: ['keep-price-legible'],
        references: [REF_A],
        accepted: REF_B,
        transforms: { opacity: 0.5, rate: { numerator: 4, denominator: 2 } },
      },
    },
    'c-edit',
  )
  const editedClip = clipById(edited, 'p-dup')
  assert.equal(editedClip.intent, 'price tag layer v2')
  assert.deepEqual(editedClip.constraints, ['keep-price-legible'])
  assert.deepEqual(editedClip.references, [REF_A])
  assert.deepEqual(editedClip.accepted, REF_B)
  assert.deepEqual(editedClip.transforms, { opacity: 0.5, rate: { numerator: 2, denominator: 1 } })
  assert.deepEqual(getClipRate(editedClip), { numerator: 2, denominator: 1 })

  expectFail(
    tryEdit(edited, { type: 'EditClip', clipId: 'p-dup', patch: {} }),
    'INVALID_COMMAND',
  )
  expectFail(
    tryEdit(edited, {
      type: 'EditClip',
      clipId: 'p-dup',
      patch: { bogus: true } as never,
    }),
    'INVALID_SCHEMA',
  )
  expectFail(
    tryEdit(edited, {
      type: 'EditClip',
      clipId: 'p-dup',
      patch: { references: [{ ...REF_A, digest: 'not-a-digest' }] },
    }),
    'INVALID_SCHEMA',
  )
  expectFail(
    tryEdit(edited, {
      type: 'EditClip',
      clipId: 'p-dup',
      patch: { constraints: ['dup', 'dup'] },
    }),
    'INVALID_SCHEMA',
  )
  expectFail(
    tryEdit(edited, { type: 'EditClip', clipId: 'missing', patch: { intent: 'x' } }),
    'NOT_FOUND',
  )
  const snapshotEdited = compositionDigest(edited)
  expectFail(
    tryEdit(edited, {
      type: 'EditClip',
      clipId: 'p-dup',
      patch: { transforms: { rate: { numerator: 0, denominator: 1 } } },
    }),
    'INVALID_SCHEMA',
  )
  assert.equal(compositionDigest(edited), snapshotEdited)
})

test('snap resolves frame grid, clip edges and project bounds within threshold', () => {
  let state = baseAV()
  state = applyEdit(
    state,
    {
      type: 'AddClip',
      clip: makeClip('clip-a', 'track-shot', 'shot', {
        span: { start: 0, end: 192000 },
      }),
    },
    'c-a',
  )
  state = applyEdit(
    state,
    {
      type: 'AddClip',
      clip: makeClip('clip-edge', 'track-overlay', 'overlay', {
        span: { start: 0, end: 190000 },
      }),
    },
    'c-edge',
  )
  const stateDigest = compositionDigest(state)

  const edge = unwrap(snapTick(state, 192010, { thresholdTicks: 20 }))
  assert.deepEqual(edge, { tick: 192000, snapped: true, target: 'clip', distance: 10 })
  const edgeNonGrid = unwrap(snapTick(state, 190005, { thresholdTicks: 10 }))
  assert.deepEqual(edgeNonGrid, { tick: 190000, snapped: true, target: 'clip', distance: 5 })
  const excluded = unwrap(
    snapTick(state, 190005, { thresholdTicks: 10, excludeClipIds: ['clip-edge'] }),
  )
  assert.equal(excluded.tick, 190005)
  assert.equal(excluded.snapped, false)
  assert.equal(excluded.target, null)

  const grid = unwrap(snapTick(state, 288010, { thresholdTicks: 20 }))
  assert.deepEqual(grid, { tick: 288000, snapped: true, target: 'grid', distance: 10 })
  const missed = unwrap(snapTick(state, 288010, { thresholdTicks: 9 }))
  assert.deepEqual(missed, { tick: 288010, snapped: false, target: null, distance: 0 })
  const disabled = unwrap(snapTick(state, 288010, { thresholdTicks: 20, enabled: false }))
  assert.equal(disabled.tick, 288010)
  assert.equal(disabled.snapped, false)

  const start = unwrap(snapTick(state, 10, { thresholdTicks: 20 }))
  assert.deepEqual(start, { tick: 0, snapped: true, target: 'project', distance: 10 })
  const end = unwrap(snapTick(state, 575990, { thresholdTicks: 20 }))
  assert.deepEqual(end, { tick: 576000, snapped: true, target: 'project', distance: 10 })
  const noGrid = unwrap(snapTick(state, 288010, { thresholdTicks: 20, gridTicks: null }))
  assert.deepEqual(noGrid, { tick: 288010, snapped: false, target: null, distance: 0 })
  const customGrid = unwrap(snapTick(state, 288010, { thresholdTicks: 20, gridTicks: 1000 }))
  assert.deepEqual(customGrid, { tick: 288000, snapped: true, target: 'grid', distance: 10 })

  const snappedMove = unwrap(
    snapMoveStart(state, 'clip-a', 288010, { thresholdTicks: 20 }),
  )
  assert.equal(snappedMove.startTick, 288000)
  assert.equal(snappedMove.snapped, true)
  assert.equal(snappedMove.target, 'grid')
  const movedBySnap = applyEdit(
    state,
    { type: 'MoveClip', clipId: 'clip-a', startTick: snappedMove.startTick },
    'c-snap-move',
  )
  assert.deepEqual(clipById(movedBySnap, 'clip-a').span, { start: 288000, end: 480000 })

  expectFail(snapTick(state, 1.5, { thresholdTicks: 20 }), 'INVALID_SCHEMA')
  expectFail(snapTick(state, 10, { thresholdTicks: -1 }), 'INVALID_SCHEMA')
  expectFail(snapTick(state, 10, { thresholdTicks: 20, gridTicks: 0 }), 'INVALID_SCHEMA')
  expectFail(snapMoveStart(state, 'missing', 0, { thresholdTicks: 20 }), 'NOT_FOUND')
  assert.equal(compositionDigest(state), stateDigest)

  let ntsc = baseNTSC()
  ntsc = applyEdit(
    ntsc,
    {
      type: 'AddClip',
      clip: makeClip('clip-ntsc', 'track-overlay', 'overlay', {
        span: { start: 0, end: 8008 },
      }),
    },
    'c-ntsc',
  )
  const ntscEdge = unwrap(snapTick(ntsc, 8003, { thresholdTicks: 10 }))
  assert.deepEqual(ntscEdge, { tick: 8008, snapped: true, target: 'clip', distance: 5 })
  const ntscGrid = unwrap(snapTick(ntsc, 16011, { thresholdTicks: 10 }))
  assert.deepEqual(ntscGrid, { tick: 16016, snapped: true, target: 'grid', distance: 5 })
})

test('timeline zoom is integer, clamped and does not touch project state', () => {
  const view = createTimelineView()
  assert.deepEqual(view, { zoomPercent: 100, snapEnabled: true })
  assert.deepEqual(unwrap(zoomTimeline(view, 25)), { zoomPercent: 125, snapEnabled: true })
  assert.deepEqual(unwrap(zoomTimeline(view, -25)), { zoomPercent: 75, snapEnabled: true })
  assert.deepEqual(unwrap(zoomTimeline(view, 10000)), { zoomPercent: 800, snapEnabled: true })
  assert.deepEqual(unwrap(zoomTimeline(view, -10000)), { zoomPercent: 25, snapEnabled: true })
  expectFail(zoomTimeline(view, 12.5), 'INVALID_SCHEMA')
  assert.deepEqual(unwrap(setTimelineZoom(view, 150)), { zoomPercent: 150, snapEnabled: true })
  expectFail(setTimelineZoom(view, 10), 'INVALID_COMMAND')
  expectFail(setTimelineZoom(view, 801), 'INVALID_COMMAND')
  assert.deepEqual(setSnapEnabled(view, false), { zoomPercent: 100, snapEnabled: false })

  const state = baseAV()
  const before = compositionDigest(state)
  unwrap(zoomTimeline(view, 100))
  assert.equal(compositionDigest(state), before)
})
