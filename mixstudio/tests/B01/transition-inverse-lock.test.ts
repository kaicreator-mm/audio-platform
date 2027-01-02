import assert from 'node:assert/strict'
import test from 'node:test'
import {
  compositionDigest,
  transitionOverlapSpan,
} from '../../packages/composition/src/index.ts'
import {
  applyEdit,
  applyRedo,
  applyUndo,
  baseAV,
  clipById,
  contentSnapshot,
  expectFail,
  makeClip,
  tryEdit,
  unwrap,
} from './helpers.ts'

test('move flipping shot overlap order keeps the transition and undo/redo restore exact digests', () => {
  let state = baseAV()
  state = applyEdit(
    state,
    {
      type: 'AddClip',
      clip: makeClip('shot-a', 'track-shot', 'shot', { span: { start: 0, end: 192000 } }),
    },
    'c-a',
  )
  state = applyEdit(
    state,
    {
      type: 'AddClip',
      clip: makeClip('shot-b', 'track-shot', 'shot', {
        span: { start: 96000, end: 288000 },
      }),
      transitions: [{ id: 'tr-1', kind: 'crossfade', withClipId: 'shot-a' }],
    },
    'c-b',
  )
  assert.equal(state.transitions[0]?.fromClipId, 'shot-a')
  assert.equal(state.transitions[0]?.toClipId, 'shot-b')
  const beforeDigest = compositionDigest(state)

  const moved = applyEdit(
    state,
    { type: 'MoveClip', clipId: 'shot-a', startTick: 120000 },
    'c-move-a',
  )
  assert.equal(moved.transitions.length, 1)
  assert.equal(moved.transitions[0]?.id, 'tr-1')
  assert.equal(moved.transitions[0]?.fromClipId, 'shot-b')
  assert.equal(moved.transitions[0]?.toClipId, 'shot-a')
  assert.deepEqual(unwrap(transitionOverlapSpan(moved, 'tr-1')), {
    start: 120000,
    end: 288000,
  })
  const movedDigest = compositionDigest(moved)

  const undone = applyUndo(moved, 'c-move-a', 'u-move-a')
  assert.equal(compositionDigest(undone), beforeDigest)
  assert.deepEqual(
    undone.clips.map((clip) => [clip.id, clip.span]),
    [
      ['shot-a', { start: 0, end: 192000 }],
      ['shot-b', { start: 96000, end: 288000 }],
    ],
  )
  assert.equal(undone.transitions.length, 1)
  assert.equal(undone.transitions[0]?.fromClipId, 'shot-a')
  assert.equal(undone.transitions[0]?.toClipId, 'shot-b')
  assert.deepEqual(unwrap(transitionOverlapSpan(undone, 'tr-1')), {
    start: 96000,
    end: 192000,
  })
  assert.equal(undone.history.undo.length, 2)
  assert.equal(undone.history.redo.length, 1)

  const redone = applyRedo(undone, 'c-move-a', 'r-move-a')
  assert.equal(compositionDigest(redone), movedDigest)
  assert.equal(redone.transitions[0]?.fromClipId, 'shot-b')
  assert.equal(redone.transitions[0]?.toClipId, 'shot-a')
  assert.deepEqual(unwrap(transitionOverlapSpan(redone, 'tr-1')), {
    start: 120000,
    end: 288000,
  })
  assert.equal(redone.history.undo.length, 3)
  assert.equal(redone.history.redo.length, 0)
})

test('same-start tie flip by clip id is reversible for move', () => {
  let state = baseAV()
  state = applyEdit(
    state,
    {
      type: 'AddClip',
      clip: makeClip('shot-z', 'track-shot', 'shot', { span: { start: 0, end: 192000 } }),
    },
    'c-z',
  )
  state = applyEdit(
    state,
    {
      type: 'AddClip',
      clip: makeClip('shot-a', 'track-shot', 'shot', {
        span: { start: 96000, end: 288000 },
      }),
      transitions: [{ id: 'tr-tie', kind: 'crossfade', withClipId: 'shot-z' }],
    },
    'c-a',
  )
  assert.equal(state.transitions[0]?.fromClipId, 'shot-z')
  assert.equal(state.transitions[0]?.toClipId, 'shot-a')
  const beforeDigest = compositionDigest(state)

  const tied = applyEdit(
    state,
    { type: 'MoveClip', clipId: 'shot-z', startTick: 96000 },
    'c-tie',
  )
  assert.equal(tied.transitions.length, 1)
  assert.equal(tied.transitions[0]?.id, 'tr-tie')
  assert.equal(tied.transitions[0]?.fromClipId, 'shot-a')
  assert.equal(tied.transitions[0]?.toClipId, 'shot-z')
  assert.deepEqual(unwrap(transitionOverlapSpan(tied, 'tr-tie')), {
    start: 96000,
    end: 288000,
  })
  const tiedDigest = compositionDigest(tied)

  const undone = applyUndo(tied, 'c-tie', 'u-tie')
  assert.equal(compositionDigest(undone), beforeDigest)
  assert.equal(undone.transitions[0]?.fromClipId, 'shot-z')
  assert.equal(undone.transitions[0]?.toClipId, 'shot-a')
  const redone = applyRedo(undone, 'c-tie', 'r-tie')
  assert.equal(compositionDigest(redone), tiedDigest)
  assert.equal(redone.transitions[0]?.fromClipId, 'shot-a')
  assert.equal(redone.transitions[0]?.toClipId, 'shot-z')
})

test('trim start flipping shot overlap order keeps the transition and undo/redo restore exact digests', () => {
  let state = baseAV()
  state = applyEdit(
    state,
    {
      type: 'AddClip',
      clip: makeClip('shot-a', 'track-shot', 'shot', { span: { start: 0, end: 288000 } }),
    },
    'c-a',
  )
  state = applyEdit(
    state,
    {
      type: 'AddClip',
      clip: makeClip('shot-b', 'track-shot', 'shot', {
        span: { start: 96000, end: 384000 },
      }),
      transitions: [{ id: 'tr-trim', kind: 'crossfade', withClipId: 'shot-a' }],
    },
    'c-b',
  )
  assert.equal(state.transitions[0]?.fromClipId, 'shot-a')
  assert.equal(state.transitions[0]?.toClipId, 'shot-b')
  const beforeDigest = compositionDigest(state)

  const trimmed = applyEdit(
    state,
    { type: 'TrimClip', clipId: 'shot-a', edge: 'start', toTick: 120000 },
    'c-trim-a',
  )
  assert.equal(clipById(trimmed, 'shot-a').sourceIn, 120000)
  assert.equal(trimmed.transitions.length, 1)
  assert.equal(trimmed.transitions[0]?.id, 'tr-trim')
  assert.equal(trimmed.transitions[0]?.fromClipId, 'shot-b')
  assert.equal(trimmed.transitions[0]?.toClipId, 'shot-a')
  assert.deepEqual(unwrap(transitionOverlapSpan(trimmed, 'tr-trim')), {
    start: 120000,
    end: 288000,
  })
  const trimmedDigest = compositionDigest(trimmed)

  const undone = applyUndo(trimmed, 'c-trim-a', 'u-trim-a')
  assert.equal(compositionDigest(undone), beforeDigest)
  assert.deepEqual(clipById(undone, 'shot-a').span, { start: 0, end: 288000 })
  assert.equal(clipById(undone, 'shot-a').sourceIn, 0)
  assert.equal(undone.transitions[0]?.fromClipId, 'shot-a')
  assert.equal(undone.transitions[0]?.toClipId, 'shot-b')

  const redone = applyRedo(undone, 'c-trim-a', 'r-trim-a')
  assert.equal(compositionDigest(redone), trimmedDigest)
  assert.equal(clipById(redone, 'shot-a').sourceIn, 120000)
  assert.equal(redone.transitions[0]?.fromClipId, 'shot-b')
  assert.equal(redone.transitions[0]?.toClipId, 'shot-a')
})

test('trim start tie flip by clip id is reversible', () => {
  let state = baseAV()
  state = applyEdit(
    state,
    {
      type: 'AddClip',
      clip: makeClip('shot-z', 'track-shot', 'shot', { span: { start: 0, end: 288000 } }),
    },
    'c-z',
  )
  state = applyEdit(
    state,
    {
      type: 'AddClip',
      clip: makeClip('shot-a', 'track-shot', 'shot', {
        span: { start: 96000, end: 384000 },
      }),
      transitions: [{ id: 'tr-tie-trim', kind: 'crossfade', withClipId: 'shot-z' }],
    },
    'c-a',
  )
  assert.equal(state.transitions[0]?.fromClipId, 'shot-z')
  assert.equal(state.transitions[0]?.toClipId, 'shot-a')
  const beforeDigest = compositionDigest(state)

  const tied = applyEdit(
    state,
    { type: 'TrimClip', clipId: 'shot-z', edge: 'start', toTick: 96000 },
    'c-tie-trim',
  )
  assert.equal(clipById(tied, 'shot-z').sourceIn, 96000)
  assert.equal(tied.transitions.length, 1)
  assert.equal(tied.transitions[0]?.id, 'tr-tie-trim')
  assert.equal(tied.transitions[0]?.fromClipId, 'shot-a')
  assert.equal(tied.transitions[0]?.toClipId, 'shot-z')
  assert.deepEqual(unwrap(transitionOverlapSpan(tied, 'tr-tie-trim')), {
    start: 96000,
    end: 288000,
  })
  const tiedDigest = compositionDigest(tied)

  const undone = applyUndo(tied, 'c-tie-trim', 'u-tie-trim')
  assert.equal(compositionDigest(undone), beforeDigest)
  assert.equal(clipById(undone, 'shot-z').sourceIn, 0)
  assert.equal(undone.transitions[0]?.fromClipId, 'shot-z')
  assert.equal(undone.transitions[0]?.toClipId, 'shot-a')
  const redone = applyRedo(undone, 'c-tie-trim', 'r-tie-trim')
  assert.equal(compositionDigest(redone), tiedDigest)
  assert.equal(redone.transitions[0]?.fromClipId, 'shot-a')
  assert.equal(redone.transitions[0]?.toClipId, 'shot-z')
})

test('transitions involving a locked clip fail LOCKED atomically on creation', () => {
  let state = baseAV()
  state = applyEdit(
    state,
    {
      type: 'AddClip',
      clip: makeClip('shot-a', 'track-shot', 'shot', { span: { start: 0, end: 288000 } }),
    },
    'c-a',
  )
  state = applyEdit(
    state,
    {
      type: 'AddClip',
      clip: makeClip('shot-b', 'track-shot', 'shot', {
        span: { start: 384000, end: 576000 },
        sourceIn: 144000,
      }),
    },
    'c-b',
  )
  state = applyEdit(
    state,
    { type: 'EditClip', clipId: 'shot-a', patch: { locked: true } },
    'c-lock-a',
  )
  const snapshot = contentSnapshot(state)
  const digest = compositionDigest(state)
  const rev = state.revision
  const history = JSON.stringify(state.history)

  expectFail(
    tryEdit(state, {
      type: 'MoveClip',
      clipId: 'shot-b',
      startTick: 192000,
      transitions: [{ id: 'tr-move-lock', kind: 'crossfade', withClipId: 'shot-a' }],
    }),
    'LOCKED',
  )
  expectFail(
    tryEdit(state, {
      type: 'TrimClip',
      clipId: 'shot-b',
      edge: 'start',
      toTick: 280000,
      transitions: [{ id: 'tr-trim-lock', kind: 'crossfade', withClipId: 'shot-a' }],
    }),
    'LOCKED',
  )
  expectFail(
    tryEdit(state, {
      type: 'DuplicateClip',
      clipId: 'shot-b',
      newClipId: 'shot-b-copy',
      offsetTicks: -192000,
      transitions: [{ id: 'tr-dup-lock', kind: 'crossfade', withClipId: 'shot-a' }],
    }),
    'LOCKED',
  )
  expectFail(
    tryEdit(state, {
      type: 'AddClip',
      clip: makeClip('shot-c', 'track-shot', 'shot', {
        span: { start: 192000, end: 384000 },
      }),
      transitions: [{ id: 'tr-add-lock', kind: 'crossfade', withClipId: 'shot-a' }],
    }),
    'LOCKED',
  )
  assert.equal(contentSnapshot(state), snapshot)
  assert.equal(compositionDigest(state), digest)
  assert.equal(state.revision, rev)
  assert.equal(JSON.stringify(state.history), history)
  assert.equal(state.clips.length, 2)
  assert.deepEqual(state.transitions, [])
})

test('existing transitions with a locked counterpart block move, trim, split and delete atomically', () => {
  let state = baseAV()
  state = applyEdit(
    state,
    {
      type: 'AddClip',
      clip: makeClip('shot-a', 'track-shot', 'shot', { span: { start: 0, end: 288000 } }),
    },
    'c-a',
  )
  state = applyEdit(
    state,
    {
      type: 'AddClip',
      clip: makeClip('shot-b', 'track-shot', 'shot', {
        span: { start: 192000, end: 480000 },
      }),
      transitions: [{ id: 'tr-existing', kind: 'crossfade', withClipId: 'shot-a' }],
    },
    'c-b',
  )
  const beforeLockDigest = compositionDigest(state)
  state = applyEdit(
    state,
    { type: 'EditClip', clipId: 'shot-a', patch: { locked: true } },
    'c-lock-a',
  )
  assert.equal(state.transitions[0]?.id, 'tr-existing')
  const snapshot = contentSnapshot(state)
  const digest = compositionDigest(state)
  const rev = state.revision
  const history = JSON.stringify(state.history)

  expectFail(
    tryEdit(state, { type: 'MoveClip', clipId: 'shot-b', startTick: 200000 }),
    'LOCKED',
  )
  expectFail(
    tryEdit(state, { type: 'MoveClip', clipId: 'shot-b', startTick: 288000 }),
    'LOCKED',
  )
  expectFail(
    tryEdit(state, {
      type: 'TrimClip',
      clipId: 'shot-b',
      edge: 'end',
      toTick: 400000,
    }),
    'LOCKED',
  )
  expectFail(
    tryEdit(state, {
      type: 'SplitClip',
      clipId: 'shot-b',
      atTick: 300000,
      rightClipId: 'shot-b2',
    }),
    'LOCKED',
  )
  expectFail(tryEdit(state, { type: 'DeleteClip', clipId: 'shot-b' }), 'LOCKED')
  assert.equal(contentSnapshot(state), snapshot)
  assert.equal(compositionDigest(state), digest)
  assert.equal(state.revision, rev)
  assert.equal(JSON.stringify(state.history), history)

  const unlocked = applyEdit(
    state,
    { type: 'EditClip', clipId: 'shot-a', patch: { locked: false } },
    'c-unlock-a',
  )
  const movedApart = applyEdit(
    unlocked,
    { type: 'MoveClip', clipId: 'shot-b', startTick: 288000 },
    'c-apart',
  )
  assert.deepEqual(movedApart.transitions, [])
  assert.deepEqual(clipById(movedApart, 'shot-b').span, { start: 288000, end: 576000 })

  const undoneLock = applyUndo(movedApart, 'c-apart', 'u-apart')
  assert.equal(compositionDigest(undoneLock), compositionDigest(unlocked))
  const relocked = applyEdit(
    undoneLock,
    { type: 'EditClip', clipId: 'shot-a', patch: { locked: true } },
    'c-relock',
  )
  const unlockedAgain = applyEdit(
    relocked,
    { type: 'EditClip', clipId: 'shot-a', patch: { locked: false } },
    'c-unlock-again',
  )
  const undoneAgain = applyUndo(unlockedAgain, 'c-unlock-again', 'u-unlock-again')
  assert.equal(compositionDigest(undoneAgain), compositionDigest(relocked))
  const undoneAll = applyUndo(undoneAgain, 'c-relock', 'u-relock')
  assert.equal(compositionDigest(undoneAll), beforeLockDigest)
})
