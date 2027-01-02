# @mixstudio/composition — L3 pure composition model

Deterministic, side-effect-free timeline model for MixStudio R3 (MSR3-B01). It depends only on
`@mixstudio/ports` for the frozen L3 types (`Clip`, `Span`, `Ref`, `ProjectSpec`, `Rational`) and
for `canonicalJson`, `computeTimebase`, `frameRangeToSpan`, `validateClip`, `validateProjectSpec`
and `validateSpan`. No I/O, clocks, randomness, storage or provider access.

## Model

- `createComposition({ projectId, spec, tracks? })` creates a project with `revision: 0`, empty
  history and default tracks (`track-shot`, `track-overlay`, `track-audio`). Pure audio projects
  (`spec.mode === 'audio'`) default visual groups to `hidden: true`; clips and references are
  still allowed and retained in state.
- `CompositionState` holds `spec`, `tracks`, `clips`, `transitions`, `revision` and
  `history: { undo, redo }`. `clips` use the frozen L3 `Clip` shape; playback rate lives in
  `clip.transforms.rate` as a positive rational `{ numerator, denominator }` (absent or `1/1`
  means 1x).
- `compositionDigest(state)` is SHA-256 of `canonicalJson` over content (`schemaVersion`,
  `projectId`, `spec`, `tracks`, `clips`, `transitions`) and excludes `revision`/`history`, so
  undoing a command restores the exact pre-command digest.

## Timebase and ticks

- `timebaseForSpec(spec)` returns `{ timebase, ticksPerFrame, fps, sampleRate }`. Audio-visual
  projects use the rational fps rules from `@mixstudio/ports`; audio projects use sample ticks
  with `ticksPerFrame: null`.
- 12 s / 25 fps / 48 kHz is exactly 300 frames (`ticksPerFrame = 1920`, `durationTicks = 576000`);
  the third shot `[288000, 432000)` maps to frames `[150, 225)`. Fractional fps (for example
  `30000/1001` → `timebase = 240000`, `ticksPerFrame = 8008`) is exact; boundaries are converted
  once and never rounded.
- `durationFrames`, `spanToFrameRange` and `frameSpan` fail closed on audio projects
  (`FRAMES_NOT_APPLICABLE`), unaligned frames (`FRAME_ALIGNMENT`) and unsafe integers.

## Editing commands

All edits go through `applyCompositionCommand(state, command)` with unique `id`, `expectedRev`
(`STALE_REV` on mismatch) and an `EditOperation` payload:

- Tracks: `AddTrack` (optional index), `RemoveTrack` (empty only), `SetTrackFlags`
  (`name`/`locked`/`collapsed`/`muted`/`solo`/`hidden`).
- Clips: `AddClip` (placeholder when `references: []` and no `accepted`), `MoveClip`,
  `TrimClip` (`start` trims shift `sourceIn` by delta × rate; `end` leaves it unchanged),
  `SplitClip` (right `sourceIn = sourceIn + leftLength × rate`), `DuplicateClip`,
  `DeleteClip`, `EditClip` (metadata/references/transforms/lock), `SetClipRate`.
- Placeholders are clips without media references; `isPlaceholderClip` / `listPlaceholders`
  expose them. Creates/edits never touch source files, source times or resource versions.
- Rate math uses exact BigInt rational arithmetic; non-integer source ticks fail with
  `NON_INTEGER_SOURCE_TICK` instead of rounding, guaranteeing repeated splits do not drift.

## Overlap, locks, monitoring and export

- Audio and overlay clips may overlap on one track. Shot clips overlapping on the same track must
  be covered by an explicit `ShotTransition` (`crossfade`, declared through `transitions` on
  `AddClip`/`MoveClip`/`TrimClip`/`DuplicateClip`); uncovered overlap fails with `SHOT_OVERLAP`.
  `transitionOverlapSpan(state, id)` exposes the derived overlap span. Transitions are kept when
  overlap persists, auto-pruned when overlap/track ends, and restored by undo.
- Locked clips/tracks reject writes with `LOCKED` and leave state, revision and history
  unchanged. Only an explicit unlock (`EditClip` patch `{ locked: false }` or `SetTrackFlags`
  flags `{ locked: false }`) is accepted. Any transition creation or mutation that touches a
  locked clip or a clip on a locked track (including move/trim/split/delete of its counterpart)
  fails with `LOCKED` atomically.
- `snapTick` / `snapMoveStart` snap to frame grid, visible clip edges and project bounds within a
  threshold; `createTimelineView`, `zoomTimeline`, `setTimelineZoom` and `setSnapEnabled` manage
  integer, clamped timeline zoom (25–800%).
- `monitorAudibleTrackIds` applies solo/mute for monitoring only. `buildExportProjection` and
  `exportDigest` ignore solo and collapsed, respect hidden visual tracks and muted audio tracks,
  and in audio mode export only audio tracks while state keeps every visual clip and reference.

## Undo / Redo

`Undo` and `Redo` are commands carrying `targetCommandId` (must match the stack top). Each edit
records its inverse as ordinary `EditOperation`s (for example `MoveClip` back, or
`[DeleteClip, TrimClip]` for a split) and replays them through the same mutation/validation
pipeline. A new edit clears the redo stack; empty stacks and target mismatches fail with
`UNDO_EMPTY` / `REDO_EMPTY` / `UNDO_TARGET_MISMATCH` / `REDO_TARGET_MISMATCH`.

## Verification

From `mixstudio/`: `npm run test:task -- B01` runs the acceptance suite in `tests/B01/`
(timebase, tracks/placeholders, move/trim/split/duplicate/delete, snap/zoom, explicit shot
overlap, locks, monitor/export, undo/redo digest restoration).
