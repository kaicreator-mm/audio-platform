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
  makeTrack,
  trackById,
  tryCommand,
  tryEdit,
  unwrap,
} from './helpers.ts'

test('overlapping shot clips on one track require an explicit transition and prune cleanly', () => {
  let state = baseAV()
  state = applyEdit(
    state,
    {
      type: 'AddClip',
      clip: makeClip('shot-1', 'track-shot', 'shot', {
        span: { start: 0, end: 288000 },
      }),
    },
    'c-shot-1',
  )
  const snapshot = contentSnapshot(state)
  const digest = compositionDigest(state)
  const rev = state.revision
  expectFail(
    tryEdit(state, {
      type: 'AddClip',
      clip: makeClip('shot-2', 'track-shot', 'shot', {
        span: { start: 192000, end: 480000 },
      }),
    }),
    'SHOT_OVERLAP',
  )
  assert.equal(contentSnapshot(state), snapshot)
  assert.equal(compositionDigest(state), digest)
  assert.equal(state.revision, rev)

  const overlapped = applyEdit(
    state,
    {
      type: 'AddClip',
      clip: makeClip('shot-2', 'track-shot', 'shot', {
        span: { start: 192000, end: 480000 },
      }),
      transitions: [{ id: 'tr-1', kind: 'crossfade', withClipId: 'shot-1' }],
    },
    'c-shot-2',
  )
  assert.deepEqual(overlapped.transitions, [
    {
      id: 'tr-1',
      trackId: 'track-shot',
      fromClipId: 'shot-1',
      toClipId: 'shot-2',
      kind: 'crossfade',
    },
  ])
  assert.deepEqual(unwrap(transitionOverlapSpan(overlapped, 'tr-1')), {
    start: 192000,
    end: 288000,
  })

  expectFail(
    tryEdit(overlapped, {
      type: 'AddClip',
      clip: makeClip('shot-no-overlap', 'track-shot', 'shot', {
        span: { start: 480000, end: 576000 },
      }),
      transitions: [{ id: 'tr-stale', kind: 'crossfade', withClipId: 'shot-2' }],
    }),
    'TRANSITION_CONFLICT',
  )
  expectFail(
    tryEdit(overlapped, {
      type: 'AddClip',
      clip: makeClip('shot-dup-pair', 'track-shot', 'shot', {
        span: { start: 240000, end: 300000 },
      }),
      transitions: [
        { id: 'tr-a', kind: 'crossfade', withClipId: 'shot-1' },
        { id: 'tr-b', kind: 'crossfade', withClipId: 'shot-1' },
      ],
    }),
    'TRANSITION_CONFLICT',
  )
  expectFail(
    tryEdit(overlapped, {
      type: 'AddClip',
      clip: makeClip('shot-missing-other', 'track-shot', 'shot', {
        span: { start: 240000, end: 300000 },
      }),
      transitions: [{ id: 'tr-missing', kind: 'crossfade', withClipId: 'shot-x' }],
    }),
    'NOT_FOUND',
  )

  const shifted = applyEdit(
    overlapped,
    { type: 'MoveClip', clipId: 'shot-2', startTick: 200000 },
    'c-shift',
  )
  assert.equal(shifted.transitions.length, 1)
  assert.equal(shifted.transitions[0]?.id, 'tr-1')
  assert.deepEqual(unwrap(transitionOverlapSpan(shifted, 'tr-1')), {
    start: 200000,
    end: 288000,
  })

  const apart = applyEdit(
    shifted,
    { type: 'MoveClip', clipId: 'shot-2', startTick: 288000 },
    'c-apart',
  )
  assert.deepEqual(apart.transitions, [])
  assert.deepEqual(clipById(apart, 'shot-2').span, { start: 288000, end: 576000 })
  const restoredMove = applyUndo(apart, 'c-apart', 'u-apart')
  assert.equal(compositionDigest(restoredMove), compositionDigest(shifted))
  assert.equal(restoredMove.transitions[0]?.id, 'tr-1')
  assert.deepEqual(unwrap(transitionOverlapSpan(restoredMove, 'tr-1')), {
    start: 200000,
    end: 288000,
  })

  expectFail(
    tryEdit(shifted, {
      type: 'SplitClip',
      clipId: 'shot-2',
      atTick: 240000,
      rightClipId: 'shot-2b',
    }),
    'TRANSITION_CONFLICT',
  )

  const deleted = applyEdit(shifted, { type: 'DeleteClip', clipId: 'shot-2' }, 'c-del-shot-2')
  assert.deepEqual(deleted.transitions, [])
  assert.deepEqual(
    deleted.clips.map((clip) => clip.id),
    ['shot-1'],
  )
  const restoredDelete = applyUndo(deleted, 'c-del-shot-2', 'u-del-shot-2')
  assert.equal(compositionDigest(restoredDelete), compositionDigest(shifted))
  assert.deepEqual(
    restoredDelete.clips.map((clip) => clip.id),
    ['shot-1', 'shot-2'],
  )
  assert.equal(restoredDelete.transitions[0]?.id, 'tr-1')

  let crossTrack = baseAV()
  crossTrack = applyEdit(
    crossTrack,
    {
      type: 'AddClip',
      clip: makeClip('shot-1', 'track-shot', 'shot', { span: { start: 0, end: 288000 } }),
    },
    'c-cross-1',
  )
  crossTrack = applyEdit(
    crossTrack,
    { type: 'AddTrack', track: makeTrack('track-shot-2', 'shot') },
    'c-cross-track',
  )
  crossTrack = applyEdit(
    crossTrack,
    {
      type: 'AddClip',
      clip: makeClip('shot-b', 'track-shot-2', 'shot', {
        span: { start: 0, end: 288000 },
      }),
    },
    'c-cross-2',
  )
  assert.deepEqual(crossTrack.transitions, [])

  let layered = baseAV()
  layered = applyEdit(
    layered,
    {
      type: 'AddClip',
      clip: makeClip('overlay-1', 'track-overlay', 'overlay', {
        span: { start: 0, end: 100000 },
      }),
    },
    'c-ov-1',
  )
  layered = applyEdit(
    layered,
    {
      type: 'AddClip',
      clip: makeClip('overlay-2', 'track-overlay', 'overlay', {
        span: { start: 50000, end: 150000 },
      }),
    },
    'c-ov-2',
  )
  layered = applyEdit(
    layered,
    {
      type: 'AddClip',
      clip: makeClip('audio-1', 'track-audio', 'audio', {
        span: { start: 0, end: 100000 },
      }),
    },
    'c-au-1',
  )
  layered = applyEdit(
    layered,
    {
      type: 'AddClip',
      clip: makeClip('audio-2', 'track-audio', 'audio', {
        span: { start: 50000, end: 150000 },
      }),
    },
    'c-au-2',
  )
  assert.deepEqual(layered.transitions, [])
})

test('move, trim and duplicate creating shot overlap require explicit transitions', () => {
  let state = baseAV()
  state = applyEdit(
    state,
    {
      type: 'AddClip',
      clip: makeClip('shot-1', 'track-shot', 'shot', { span: { start: 0, end: 192000 } }),
    },
    'c-1',
  )
  state = applyEdit(
    state,
    {
      type: 'AddClip',
      clip: makeClip('shot-2', 'track-shot', 'shot', {
        span: { start: 384000, end: 576000 },
      }),
    },
    'c-2',
  )
  const snapshot = contentSnapshot(state)
  expectFail(
    tryEdit(state, { type: 'MoveClip', clipId: 'shot-2', startTick: 150000 }),
    'SHOT_OVERLAP',
  )
  assert.equal(contentSnapshot(state), snapshot)
  const moved = applyEdit(
    state,
    {
      type: 'MoveClip',
      clipId: 'shot-2',
      startTick: 150000,
      transitions: [{ id: 'tr-move', kind: 'crossfade', withClipId: 'shot-1' }],
    },
    'c-move-ov',
  )
  assert.deepEqual(moved.transitions, [
    {
      id: 'tr-move',
      trackId: 'track-shot',
      fromClipId: 'shot-1',
      toClipId: 'shot-2',
      kind: 'crossfade',
    },
  ])
  assert.deepEqual(unwrap(transitionOverlapSpan(moved, 'tr-move')), {
    start: 150000,
    end: 192000,
  })

  let trimmedBase = baseAV()
  trimmedBase = applyEdit(
    trimmedBase,
    {
      type: 'AddClip',
      clip: makeClip('shot-1', 'track-shot', 'shot', { span: { start: 0, end: 192000 } }),
    },
    'c-t1',
  )
  trimmedBase = applyEdit(
    trimmedBase,
    {
      type: 'AddClip',
      clip: makeClip('shot-2', 'track-shot', 'shot', {
        span: { start: 384000, end: 576000 },
      }),
    },
    'c-t2',
  )
  expectFail(
    tryEdit(trimmedBase, {
      type: 'TrimClip',
      clipId: 'shot-1',
      edge: 'end',
      toTick: 400000,
    }),
    'SHOT_OVERLAP',
  )
  const trimmed = applyEdit(
    trimmedBase,
    {
      type: 'TrimClip',
      clipId: 'shot-1',
      edge: 'end',
      toTick: 400000,
      transitions: [{ id: 'tr-trim', kind: 'crossfade', withClipId: 'shot-2' }],
    },
    'c-trim-ov',
  )
  assert.deepEqual(trimmed.transitions, [
    {
      id: 'tr-trim',
      trackId: 'track-shot',
      fromClipId: 'shot-1',
      toClipId: 'shot-2',
      kind: 'crossfade',
    },
  ])
  assert.deepEqual(unwrap(transitionOverlapSpan(trimmed, 'tr-trim')), {
    start: 384000,
    end: 400000,
  })

  let dupBase = baseAV()
  dupBase = applyEdit(
    dupBase,
    {
      type: 'AddClip',
      clip: makeClip('shot-1', 'track-shot', 'shot', { span: { start: 0, end: 192000 } }),
    },
    'c-d1',
  )
  expectFail(
    tryEdit(dupBase, {
      type: 'DuplicateClip',
      clipId: 'shot-1',
      newClipId: 'shot-1b',
      offsetTicks: 96000,
    }),
    'SHOT_OVERLAP',
  )
  const dup = applyEdit(
    dupBase,
    {
      type: 'DuplicateClip',
      clipId: 'shot-1',
      newClipId: 'shot-1b',
      offsetTicks: 96000,
      transitions: [{ id: 'tr-dup', kind: 'crossfade', withClipId: 'shot-1' }],
    },
    'c-dup-ov',
  )
  assert.deepEqual(dup.transitions, [
    {
      id: 'tr-dup',
      trackId: 'track-shot',
      fromClipId: 'shot-1',
      toClipId: 'shot-1b',
      kind: 'crossfade',
    },
  ])
  assert.deepEqual(unwrap(transitionOverlapSpan(dup, 'tr-dup')), {
    start: 96000,
    end: 192000,
  })
  const undoDup = applyUndo(dup, 'c-dup-ov', 'u-dup-ov')
  assert.equal(compositionDigest(undoDup), compositionDigest(dupBase))
})

test('locked clips and locked tracks fail closed without touching state, revision or history', () => {
  let state = baseAV()
  state = applyEdit(
    state,
    {
      type: 'AddClip',
      clip: makeClip('clip-a', 'track-shot', 'shot', { span: { start: 0, end: 192000 } }),
    },
    'c-add',
  )
  state = applyEdit(
    state,
    { type: 'EditClip', clipId: 'clip-a', patch: { locked: true } },
    'c-lock-clip',
  )
  assert.equal(clipById(state, 'clip-a').locked, true)
  const lockedSnapshot = contentSnapshot(state)
  const lockedDigest = compositionDigest(state)
  const lockedRev = state.revision
  const lockedHistory = JSON.stringify(state.history)

  const failures = [
    tryEdit(state, { type: 'MoveClip', clipId: 'clip-a', startTick: 1000 }),
    tryEdit(state, { type: 'TrimClip', clipId: 'clip-a', edge: 'end', toTick: 100000 }),
    tryEdit(state, {
      type: 'SplitClip',
      clipId: 'clip-a',
      atTick: 96000,
      rightClipId: 'clip-a-right',
    }),
    tryEdit(state, {
      type: 'DuplicateClip',
      clipId: 'clip-a',
      newClipId: 'clip-a-copy',
      offsetTicks: 192000,
    }),
    tryEdit(state, { type: 'DeleteClip', clipId: 'clip-a' }),
    tryEdit(state, { type: 'SetClipRate', clipId: 'clip-a', rate: { numerator: 2, denominator: 1 } }),
    tryEdit(state, { type: 'EditClip', clipId: 'clip-a', patch: { intent: 'changed' } }),
    tryEdit(state, {
      type: 'EditClip',
      clipId: 'clip-a',
      patch: { locked: false, intent: 'changed' },
    }),
  ]
  for (const failure of failures) {
    expectFail(failure, 'LOCKED')
  }
  assert.equal(contentSnapshot(state), lockedSnapshot)
  assert.equal(compositionDigest(state), lockedDigest)
  assert.equal(state.revision, lockedRev)
  assert.equal(JSON.stringify(state.history), lockedHistory)

  const unlocked = applyEdit(
    state,
    { type: 'EditClip', clipId: 'clip-a', patch: { locked: false } },
    'c-unlock-clip',
  )
  assert.equal(clipById(unlocked, 'clip-a').locked, false)
  const edited = applyEdit(
    unlocked,
    { type: 'EditClip', clipId: 'clip-a', patch: { intent: 'changed' } },
    'c-edit',
  )
  assert.equal(clipById(edited, 'clip-a').intent, 'changed')

  let tracks = baseAV()
  tracks = applyEdit(tracks, { type: 'AddTrack', track: makeTrack('track-voice', 'audio') }, 'c-tv')
  tracks = applyEdit(
    tracks,
    { type: 'SetTrackFlags', trackId: 'track-voice', flags: { locked: true } },
    'c-lock-empty',
  )
  const snapshotEmpty = contentSnapshot(tracks)
  expectFail(
    tryEdit(tracks, { type: 'RemoveTrack', trackId: 'track-voice' }),
    'LOCKED',
  )
  expectFail(
    tryEdit(tracks, {
      type: 'AddClip',
      clip: makeClip('clip-vo', 'track-voice', 'audio', { span: { start: 0, end: 48000 } }),
    }),
    'LOCKED',
  )
  for (const flags of [
    { muted: true },
    { collapsed: true },
    { hidden: true },
    { solo: true },
    { locked: false, muted: true },
  ]) {
    expectFail(
      tryEdit(tracks, { type: 'SetTrackFlags', trackId: 'track-voice', flags }),
      'LOCKED',
    )
  }
  assert.equal(contentSnapshot(tracks), snapshotEmpty)
  const unlockedEmpty = applyEdit(
    tracks,
    { type: 'SetTrackFlags', trackId: 'track-voice', flags: { locked: false } },
    'c-unlock-empty',
  )
  assert.equal(trackById(unlockedEmpty, 'track-voice').locked, false)
  const mutedEmpty = applyEdit(
    unlockedEmpty,
    { type: 'SetTrackFlags', trackId: 'track-voice', flags: { muted: true } },
    'c-mute-empty',
  )
  assert.equal(trackById(mutedEmpty, 'track-voice').muted, true)

  let lockedTrack = baseAV()
  lockedTrack = applyEdit(
    lockedTrack,
    {
      type: 'AddClip',
      clip: makeClip('clip-track', 'track-shot', 'shot', { span: { start: 0, end: 192000 } }),
    },
    'c-lt-add',
  )
  lockedTrack = applyEdit(
    lockedTrack,
    { type: 'AddTrack', track: makeTrack('track-shot-2', 'shot') },
    'c-lt-track2',
  )
  lockedTrack = applyEdit(
    lockedTrack,
    {
      type: 'AddClip',
      clip: makeClip('clip-other', 'track-shot-2', 'shot', {
        span: { start: 0, end: 96000 },
      }),
    },
    'c-lt-other',
  )
  lockedTrack = applyEdit(
    lockedTrack,
    { type: 'SetTrackFlags', trackId: 'track-shot', flags: { locked: true } },
    'c-lt-lock',
  )
  const ltSnapshot = contentSnapshot(lockedTrack)
  const ltFailures = [
    tryEdit(lockedTrack, { type: 'MoveClip', clipId: 'clip-track', startTick: 1000 }),
    tryEdit(lockedTrack, {
      type: 'TrimClip',
      clipId: 'clip-track',
      edge: 'end',
      toTick: 100000,
    }),
    tryEdit(lockedTrack, {
      type: 'SplitClip',
      clipId: 'clip-track',
      atTick: 96000,
      rightClipId: 'clip-track-right',
    }),
    tryEdit(lockedTrack, {
      type: 'DuplicateClip',
      clipId: 'clip-track',
      newClipId: 'clip-track-copy',
      offsetTicks: 192000,
    }),
    tryEdit(lockedTrack, { type: 'DeleteClip', clipId: 'clip-track' }),
    tryEdit(lockedTrack, {
      type: 'SetClipRate',
      clipId: 'clip-track',
      rate: { numerator: 2, denominator: 1 },
    }),
    tryEdit(lockedTrack, {
      type: 'EditClip',
      clipId: 'clip-track',
      patch: { intent: 'changed' },
    }),
    tryEdit(lockedTrack, {
      type: 'EditClip',
      clipId: 'clip-track',
      patch: { locked: true },
    }),
    tryEdit(lockedTrack, {
      type: 'AddClip',
      clip: makeClip('clip-into-locked', 'track-shot', 'shot', {
        span: { start: 192000, end: 288000 },
      }),
    }),
    tryEdit(lockedTrack, {
      type: 'MoveClip',
      clipId: 'clip-other',
      startTick: 0,
      trackId: 'track-shot',
    }),
    tryEdit(lockedTrack, {
      type: 'MoveClip',
      clipId: 'clip-track',
      startTick: 0,
      trackId: 'track-shot-2',
    }),
  ]
  for (const failure of ltFailures) expectFail(failure, 'LOCKED')
  assert.equal(contentSnapshot(lockedTrack), ltSnapshot)

  const otherTrackAdd = applyEdit(
    lockedTrack,
    {
      type: 'AddClip',
      clip: makeClip('clip-overlay', 'track-overlay', 'overlay', {
        span: { start: 0, end: 48000 },
      }),
    },
    'c-lt-other-track',
  )
  assert.equal(otherTrackAdd.clips.length, 3)

  const unlockedTrack = applyEdit(
    lockedTrack,
    { type: 'SetTrackFlags', trackId: 'track-shot', flags: { locked: false } },
    'c-lt-unlock',
  )
  const movedAfterUnlock = applyEdit(
    unlockedTrack,
    { type: 'MoveClip', clipId: 'clip-track', startTick: 1000 },
    'c-lt-move',
  )
  assert.deepEqual(clipById(movedAfterUnlock, 'clip-track').span, {
    start: 1000,
    end: 193000,
  })
})

test('undo and redo apply ordinary inverse edit operations and restore exact digests', () => {
  let state = baseAV()
  const digests: string[] = [compositionDigest(state)]
  const ids: string[] = []
  const record = (next: typeof state, id: string): void => {
    ids.push(id)
    digests.push(compositionDigest(next))
    state = next
  }

  record(
    applyEdit(
      state,
      {
        type: 'AddClip',
        clip: makeClip('p1', 'track-shot', 'shot', { span: { start: 0, end: 192000 } }),
      },
      'c-add',
    ),
    'c-add',
  )
  record(
    applyEdit(state, { type: 'AddTrack', track: makeTrack('track-audio-2', 'audio') }, 'c-track'),
    'c-track',
  )
  record(
    applyEdit(state, { type: 'MoveClip', clipId: 'p1', startTick: 96000 }, 'c-move'),
    'c-move',
  )
  record(
    applyEdit(
      state,
      { type: 'TrimClip', clipId: 'p1', edge: 'start', toTick: 144000 },
      'c-trim',
    ),
    'c-trim',
  )
  record(
    applyEdit(
      state,
      { type: 'SplitClip', clipId: 'p1', atTick: 240000, rightClipId: 'p2' },
      'c-split',
    ),
    'c-split',
  )
  record(
    applyEdit(
      state,
      { type: 'DuplicateClip', clipId: 'p2', newClipId: 'p3', offsetTicks: 144000 },
      'c-dup',
    ),
    'c-dup',
  )
  record(
    applyEdit(
      state,
      { type: 'SetClipRate', clipId: 'p3', rate: { numerator: 2, denominator: 1 } },
      'c-rate',
    ),
    'c-rate',
  )
  record(
    applyEdit(
      state,
      { type: 'EditClip', clipId: 'p1', patch: { intent: 'shot one', constraints: ['keep'] } },
      'c-edit',
    ),
    'c-edit',
  )
  record(
    applyEdit(
      state,
      {
        type: 'SetTrackFlags',
        trackId: 'track-shot',
        flags: { solo: true, collapsed: true, muted: true },
      },
      'c-flags',
    ),
    'c-flags',
  )
  record(
    applyEdit(
      state,
      { type: 'SetTrackFlags', trackId: 'track-shot', flags: { hidden: true } },
      'c-hide',
    ),
    'c-hide',
  )
  record(
    applyEdit(
      state,
      { type: 'EditClip', clipId: 'p3', patch: { locked: true } },
      'c-lock',
    ),
    'c-lock',
  )

  assert.equal(state.revision, 11)
  assert.equal(state.history.undo.length, 11)
  assert.equal(state.history.redo.length, 0)
  assert.equal(clipById(state, 'p1').sourceIn, 48000)
  assert.deepEqual(clipById(state, 'p1').span, { start: 144000, end: 240000 })
  assert.deepEqual(clipById(state, 'p2').span, { start: 240000, end: 288000 })
  assert.equal(clipById(state, 'p2').sourceIn, 144000)
  assert.deepEqual(clipById(state, 'p3').span, { start: 384000, end: 432000 })
  assert.equal(clipById(state, 'p3').sourceIn, 144000)
  assert.equal(clipById(state, 'p3').locked, true)

  const moveEntry = state.history.undo.find((entry) => entry.commandId === 'c-move')
  assert.ok(moveEntry)
  assert.equal(moveEntry.original.type, 'MoveClip')
  assert.deepEqual(
    moveEntry.inverse.map((op) => op.type),
    ['MoveClip'],
  )
  const moveInverse = moveEntry.inverse[0]
  assert.ok(moveInverse)
  assert.equal(moveInverse.type, 'MoveClip')
  if (moveInverse.type === 'MoveClip') {
    assert.equal(moveInverse.clipId, 'p1')
    assert.equal(moveInverse.startTick, 0)
  }
  const splitEntry = state.history.undo.find((entry) => entry.commandId === 'c-split')
  assert.ok(splitEntry)
  assert.deepEqual(
    splitEntry.inverse.map((op) => op.type),
    ['DeleteClip', 'TrimClip'],
  )
  const splitTrim = splitEntry.inverse[1]
  assert.ok(splitTrim)
  assert.equal(splitTrim.type, 'TrimClip')
  if (splitTrim.type === 'TrimClip') {
    assert.equal(splitTrim.clipId, 'p1')
    assert.equal(splitTrim.edge, 'end')
    assert.equal(splitTrim.toTick, 288000)
  }
  const lockEntry = state.history.undo.find((entry) => entry.commandId === 'c-lock')
  assert.ok(lockEntry)
  assert.deepEqual(lockEntry.inverse, [
    { type: 'EditClip', clipId: 'p3', patch: { locked: false } },
  ])

  for (let index = 10; index >= 0; index -= 1) {
    const target = ids[index]
    assert.ok(target)
    state = applyUndo(state, target, `u-${index}`)
    assert.equal(compositionDigest(state), digests[index])
  }
  assert.equal(state.revision, 22)
  assert.equal(state.history.undo.length, 0)
  assert.equal(state.history.redo.length, 11)
  assert.equal(contentSnapshot(state), contentSnapshot(baseAV()))

  for (let index = 0; index <= 10; index += 1) {
    const target = ids[index]
    assert.ok(target)
    state = applyRedo(state, target, `r-${index}`)
    assert.equal(compositionDigest(state), digests[index + 1])
  }
  assert.equal(state.revision, 33)
  assert.equal(state.history.undo.length, 11)
  assert.equal(state.history.redo.length, 0)
  assert.equal(compositionDigest(state), digests[11])

  const undoneOnce = applyUndo(state, 'c-lock', 'u-lock-once')
  assert.equal(compositionDigest(undoneOnce), digests[10])
  assert.equal(undoneOnce.history.redo.length, 1)
  const newEdit = applyEdit(
    undoneOnce,
    { type: 'EditClip', clipId: 'p2', patch: { intent: 'new branch' } },
    'c-new',
  )
  assert.equal(newEdit.history.redo.length, 0)
  expectFail(tryCommand(newEdit, { type: 'Redo', targetCommandId: 'c-lock' }), 'REDO_EMPTY')
  assert.equal(newEdit.history.undo.at(-1)?.commandId, 'c-new')
})

test('undo/redo fail closed on empty stacks, target mismatch, stale rev and preserves ordering', () => {
  const empty = baseAV()
  expectFail(
    tryCommand(empty, { type: 'Undo', targetCommandId: 'missing' }),
    'UNDO_EMPTY',
  )
  expectFail(
    tryCommand(empty, { type: 'Redo', targetCommandId: 'missing' }),
    'REDO_EMPTY',
  )

  const state = applyEdit(
    empty,
    {
      type: 'AddClip',
      clip: makeClip('clip-x', 'track-overlay', 'overlay', {
        span: { start: 0, end: 48000 },
      }),
    },
    'c-x',
  )
  const afterAdd = compositionDigest(state)
  const mismatch = tryCommand(state, { type: 'Undo', targetCommandId: 'wrong' })
  expectFail(mismatch, 'UNDO_TARGET_MISMATCH')
  assert.equal(compositionDigest(state), afterAdd)
  assert.equal(state.revision, 1)
  const undone = applyUndo(state, 'c-x', 'u-x')
  assert.equal(compositionDigest(undone), compositionDigest(empty))
  expectFail(
    tryCommand(undone, { type: 'Redo', targetCommandId: 'wrong' }),
    'REDO_TARGET_MISMATCH',
  )
  assert.equal(undone.revision, 2)
  const redone = applyRedo(undone, 'c-x', 'r-x')
  assert.equal(compositionDigest(redone), afterAdd)
  assert.equal(redone.revision, 3)

  expectFail(
    tryCommand(state, {
      id: 'c-stale',
      expectedRev: 0,
      type: 'AddClip',
      clip: makeClip('clip-y', 'track-overlay', 'overlay', {
        span: { start: 0, end: 48000 },
      }),
    }),
    'STALE_REV',
  )
  expectFail(
    tryCommand(state, {
      id: 'c-stale-2',
      expectedRev: 0,
      type: 'DeleteClip',
      clipId: 'clip-x',
    }),
    'STALE_REV',
  )
  assert.equal(state.revision, 1)
  assert.equal(state.clips.length, 1)

  let ordering = baseAV()
  ordering = applyEdit(
    ordering,
    {
      type: 'AddClip',
      clip: makeClip('a', 'track-overlay', 'overlay', {
        span: { start: 0, end: 48000 },
      }),
    },
    'c-a',
  )
  ordering = applyEdit(
    ordering,
    {
      type: 'AddClip',
      clip: makeClip('b', 'track-overlay', 'overlay', {
        span: { start: 48000, end: 96000 },
      }),
    },
    'c-b',
  )
  ordering = applyEdit(
    ordering,
    {
      type: 'AddClip',
      clip: makeClip('c', 'track-overlay', 'overlay', {
        span: { start: 96000, end: 144000 },
      }),
    },
    'c-c',
  )
  const orderedDigest = compositionDigest(ordering)
  const deletedMiddle = applyEdit(ordering, { type: 'DeleteClip', clipId: 'b' }, 'c-del-b')
  assert.deepEqual(
    deletedMiddle.clips.map((clip) => clip.id),
    ['a', 'c'],
  )
  const restoredMiddle = applyUndo(deletedMiddle, 'c-del-b', 'u-del-b')
  assert.equal(compositionDigest(restoredMiddle), orderedDigest)
  assert.deepEqual(
    restoredMiddle.clips.map((clip) => clip.id),
    ['a', 'b', 'c'],
  )

  const splitOrdering = applyEdit(
    ordering,
    { type: 'SplitClip', clipId: 'b', atTick: 72000, rightClipId: 'b2' },
    'c-split-b',
  )
  assert.deepEqual(
    splitOrdering.clips.map((clip) => clip.id),
    ['a', 'b', 'b2', 'c'],
  )
  const unsplit = applyUndo(splitOrdering, 'c-split-b', 'u-split-b')
  assert.equal(compositionDigest(unsplit), orderedDigest)
  assert.deepEqual(
    unsplit.clips.map((clip) => clip.id),
    ['a', 'b', 'c'],
  )

  let trackOrder = baseAV()
  trackOrder = applyEdit(
    trackOrder,
    { type: 'AddTrack', track: makeTrack('track-voice', 'audio'), index: 1 },
    'c-voice',
  )
  trackOrder = applyEdit(
    trackOrder,
    { type: 'AddTrack', track: makeTrack('track-fx', 'audio'), index: 2 },
    'c-fx',
  )
  const trackDigest = compositionDigest(trackOrder)
  const withoutFx = applyEdit(trackOrder, { type: 'RemoveTrack', trackId: 'track-fx' }, 'c-rm-fx')
  const restoredFx = applyUndo(withoutFx, 'c-rm-fx', 'u-rm-fx')
  assert.equal(compositionDigest(restoredFx), trackDigest)
  assert.deepEqual(
    restoredFx.tracks.map((track) => track.id),
    ['track-shot', 'track-voice', 'track-fx', 'track-overlay', 'track-audio'],
  )

  let lockHistory = applyEdit(
    empty,
    {
      type: 'AddClip',
      clip: makeClip('locked-1', 'track-audio', 'audio', {
        span: { start: 0, end: 48000 },
      }),
    },
    'c-locked-add',
  )
  lockHistory = applyEdit(
    lockHistory,
    { type: 'EditClip', clipId: 'locked-1', patch: { locked: true } },
    'c-locked-lock',
  )
  const beforeLockDigest = compositionDigest(
    applyUndo(lockHistory, 'c-locked-lock', 'tmp-u'),
  )
  const failedMove = tryEdit(lockHistory, {
    type: 'MoveClip',
    clipId: 'locked-1',
    startTick: 48000,
  })
  expectFail(failedMove, 'LOCKED')
  assert.equal(lockHistory.history.undo.at(-1)?.commandId, 'c-locked-lock')
  const undidLock = applyUndo(lockHistory, 'c-locked-lock', 'u-locked-lock')
  assert.equal(compositionDigest(undidLock), beforeLockDigest)
  assert.equal(clipById(undidLock, 'locked-1').locked, false)
})
