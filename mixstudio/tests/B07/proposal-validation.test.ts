import assert from 'node:assert/strict'
import test from 'node:test'
import { computePlanDigest, validatePlan } from '../../packages/ports/src/index.ts'
import type { CostRecord, ProposalContext, ValidationIssue } from '../../packages/providers/src/index.ts'
import { validatePlanProposal } from '../../packages/providers/src/index.ts'
import type { FixtureScenario } from './fixtures/fixture-provider.ts'
import {
  fixtureProposalContext,
  loadFixtureScenario,
} from './fixtures/fixture-provider.ts'
import { assertIssue, must } from './helpers.ts'

type Mutable = Record<string, unknown>

const ad = loadFixtureScenario('ad-umbrella-12s')
const audio = loadFixtureScenario('audio-only-17s')

function cloneProposal(scenario: FixtureScenario): Mutable {
  return JSON.parse(JSON.stringify(scenario.proposal)) as Mutable
}

function list(proposal: Mutable, key: 'tasks' | 'edges' | 'placements'): Array<Record<string, unknown>> {
  return proposal[key] as Array<Record<string, unknown>>
}

function expectInvalid(
  raw: unknown,
  context: ProposalContext,
  expected: { code?: string; detail?: string; path?: string },
): ValidationIssue[] {
  const result = validatePlanProposal(raw, context)
  assert.equal(result.ok, false, `expected invalid proposal, got ok`)
  if (result.ok) return []
  assertIssue(result.errors, expected)
  return result.errors
}

function expectValid(raw: unknown, context: ProposalContext): void {
  const result = validatePlanProposal(raw, context)
  assert.equal(result.ok, true, `expected valid proposal, got ${JSON.stringify(result)}`)
}

test('valid ad and audio fixtures convert to distinct schema-v1 plans', () => {
  const adResult = validatePlanProposal(ad.proposal, fixtureProposalContext(ad))
  assert.equal(adResult.ok, true, JSON.stringify(adResult))
  const audioResult = validatePlanProposal(audio.proposal, fixtureProposalContext(audio))
  assert.equal(audioResult.ok, true, JSON.stringify(audioResult))
  if (!adResult.ok || !audioResult.ok) return

  const adPlan = adResult.value.plan
  const audioPlan = audioResult.value.plan
  assert.equal(validatePlan(adPlan).ok, true, JSON.stringify(validatePlan(adPlan)))
  assert.equal(validatePlan(audioPlan).ok, true, JSON.stringify(validatePlan(audioPlan)))
  assert.equal(adPlan.schemaVersion, '1')
  assert.equal(adPlan.planRev, 1)
  assert.equal(adPlan.tasks.length, 5)
  assert.equal(adPlan.clips.length, 8)
  assert.equal(adPlan.links.length, 12)
  const adMix = must(adPlan.tasks.find((task) => task.id === 'task-mix'), 'task-mix')
  assert.deepEqual([...adMix.dependsOn].sort(), ['task-narration', 'task-rain'])
  const shot3 = must(adPlan.clips.find((clip) => clip.id === 'clip-shot-3'), 'clip-shot-3')
  assert.deepEqual(shot3.span, { start: 288000, end: 432000 })
  assert.equal(shot3.role, 'shot')
  const shot1 = must(adPlan.clips.find((clip) => clip.id === 'clip-shot-1'), 'clip-shot-1')
  assert.equal(shot1.transforms.zoom, 1.05)
  const refLink = must(
    adPlan.links.find((link) => link.kind === 'references' && link.field === 'product.price'),
    'references link',
  )
  assert.deepEqual(refLink.span, { start: 288000, end: 432000 })
  assert.equal(refLink.hard, true)
  assert.equal(adResult.value.cost.kind, 'unknown')

  assert.equal(audioPlan.tasks.length, 3)
  assert.equal(audioPlan.clips.length, 3)
  assert.equal(audioPlan.clips.every((clip) => clip.role === 'audio'), true)
  const audioMix = must(audioPlan.tasks.find((task) => task.id === 'task-mix'), 'audio task-mix')
  assert.deepEqual([...audioMix.dependsOn].sort(), ['task-music', 'task-voice'])

  assert.equal(adResult.value.planDigest, computePlanDigest(adPlan))
  assert.equal(audioResult.value.planDigest, computePlanDigest(audioPlan))
  assert.notEqual(adResult.value.planDigest, audioResult.value.planDigest)
  assert.notDeepEqual(adPlan.clips, audioPlan.clips)
})

test('strict schema rejects unknown fields, missing fields and bad schemaVersion', () => {
  const context = fixtureProposalContext(ad)
  for (const badVersion of ['2', 1, null, undefined]) {
    const proposal = cloneProposal(ad)
    if (badVersion === undefined) delete proposal.schemaVersion
    else proposal.schemaVersion = badVersion
    expectInvalid(proposal, context, {
      code: badVersion === undefined ? 'INVALID_SCHEMA' : 'INVALID_SCHEMA',
      detail: badVersion === undefined ? 'missing-field' : 'schema-version',
    })
  }
  const topExtra = cloneProposal(ad)
  topExtra.extra = true
  expectInvalid(topExtra, context, { code: 'INVALID_SCHEMA', detail: 'unknown-field', path: '$.extra' })

  const taskExtra = cloneProposal(ad)
  must(list(taskExtra, 'tasks')[0], 'task').debug = 'no'
  expectInvalid(taskExtra, context, {
    code: 'INVALID_SCHEMA',
    detail: 'unknown-field',
    path: '$.tasks[0].debug',
  })

  const placementExtra = cloneProposal(ad)
  must(list(placementExtra, 'placements')[0], 'placement').accepted = null
  expectInvalid(placementExtra, context, {
    code: 'INVALID_SCHEMA',
    detail: 'unknown-field',
    path: '$.placements[0].accepted',
  })

  const edgeExtra = cloneProposal(ad)
  must(list(edgeExtra, 'edges')[0], 'edge').weight = 1
  expectInvalid(edgeExtra, context, { code: 'INVALID_SCHEMA', detail: 'unknown-field' })

  const missingEdgeHard = cloneProposal(ad)
  delete must(list(missingEdgeHard, 'edges')[0], 'edge').hard
  expectInvalid(missingEdgeHard, context, { code: 'INVALID_SCHEMA', detail: 'missing-field' })

  const emptyTasks = cloneProposal(ad)
  emptyTasks.tasks = []
  expectInvalid(emptyTasks, context, { code: 'INVALID_SCHEMA', detail: 'too-few-items' })

  const badAssumptions = cloneProposal(ad)
  badAssumptions.assumptions = ['', '']
  expectInvalid(badAssumptions, context, { code: 'INVALID_SCHEMA', detail: 'empty-string' })

  const duplicateAssumptions = cloneProposal(ad)
  duplicateAssumptions.assumptions = ['same', 'same']
  expectInvalid(duplicateAssumptions, context, { code: 'INVALID_SCHEMA', detail: 'duplicate-item' })

  const badAlternatives = cloneProposal(ad)
  badAlternatives.alternatives = 'not-an-array'
  expectInvalid(badAlternatives, context, { code: 'INVALID_SCHEMA', detail: 'expected-array' })
})

test('duplicate IDs, dangling edges, self dependencies and cycles fail closed', () => {
  const context = fixtureProposalContext(ad)

  const dupTask = cloneProposal(ad)
  must(list(dupTask, 'tasks')[1], 'task-1').id = 'task-shots'
  expectInvalid(dupTask, context, { code: 'INVALID_PLAN', detail: 'duplicate-id' })

  const dupClip = cloneProposal(ad)
  must(list(dupClip, 'placements')[1], 'placement-1').id = 'clip-shot-1'
  expectInvalid(dupClip, context, { code: 'INVALID_PLAN', detail: 'duplicate-id' })

  const crossId = cloneProposal(ad)
  must(list(crossId, 'placements')[0], 'placement-0').id = 'task-shots'
  expectInvalid(crossId, context, { code: 'INVALID_PLAN', detail: 'duplicate-id' })

  const selfDep = cloneProposal(ad)
  list(selfDep, 'edges').push({ from: 'task-shots', to: 'task-shots', kind: 'dependsOn', hard: true })
  expectInvalid(selfDep, context, { code: 'INVALID_PLAN', detail: 'self-dependency' })

  const cycle = cloneProposal(ad)
  list(cycle, 'edges').push({ from: 'task-narration', to: 'task-mix', kind: 'dependsOn', hard: true })
  expectInvalid(cycle, context, { code: 'INVALID_PLAN', detail: 'dependency-cycle' })

  const danglingDep = cloneProposal(ad)
  list(danglingDep, 'edges').push({ from: 'task-miss', to: 'task-shots', kind: 'dependsOn', hard: true })
  expectInvalid(danglingDep, context, { code: 'INVALID_PLAN', detail: 'dangling-edge' })

  const danglingLink = cloneProposal(ad)
  list(danglingLink, 'edges').push({ from: 'task-shots', to: 'clip-missing', kind: 'produces', hard: true })
  expectInvalid(danglingLink, context, { code: 'INVALID_PLAN', detail: 'dangling-edge' })

  const selfLink = cloneProposal(ad)
  list(selfLink, 'edges').push({ from: 'clip-shot-1', to: 'clip-shot-1', kind: 'produces', hard: true })
  expectInvalid(selfLink, context, { code: 'INVALID_PLAN', detail: 'self-link' })

  const dupEdge = cloneProposal(ad)
  list(dupEdge, 'edges').push({ from: 'task-shots', to: 'clip-shot-1', kind: 'produces', hard: true })
  expectInvalid(dupEdge, context, { code: 'INVALID_PLAN', detail: 'duplicate-edge' })

  const missingTarget = cloneProposal(ad)
  ;(must(list(missingTarget, 'tasks')[0], 'task-0').targets as string[]).push('clip-missing')
  expectInvalid(missingTarget, context, { code: 'INVALID_PLAN', detail: 'dangling-reference' })

  const badEdgeKind = cloneProposal(ad)
  must(list(badEdgeKind, 'edges')[0], 'edge-0').kind = 'hacks'
  expectInvalid(badEdgeKind, context, { code: 'INVALID_SCHEMA', detail: 'invalid-edge-kind' })
})

test('out-of-bounds spans, off-frame ticks, bad sourceIn and visual roles in audio mode fail closed', () => {
  const context = fixtureProposalContext(ad)

  const beyond = cloneProposal(ad)
  const lastShot = must(list(beyond, 'placements')[3], 'shot-4')
  lastShot.span = { start: 432000, end: 768000 }
  expectInvalid(beyond, context, { code: 'INVALID_PLAN', detail: 'out-of-bounds' })

  const offFrame = cloneProposal(ad)
  const firstShot = must(list(offFrame, 'placements')[0], 'shot-1')
  firstShot.span = { start: 1, end: 144000 }
  expectInvalid(offFrame, context, { code: 'INVALID_PLAN', detail: 'off-frame-boundary' })

  const reversed = cloneProposal(ad)
  const shot2 = must(list(reversed, 'placements')[1], 'shot-2')
  shot2.span = { start: 144000, end: 144000 }
  expectInvalid(reversed, context, { code: 'INVALID_PLAN', detail: 'span-order' })

  const negativeSourceIn = cloneProposal(ad)
  must(list(negativeSourceIn, 'placements')[0], 'shot-1').sourceIn = -1
  expectInvalid(negativeSourceIn, context, { code: 'INVALID_PLAN', detail: 'out-of-bounds' })

  const audioContext = fixtureProposalContext(audio)
  const audioWithShot = cloneProposal(audio)
  const clipVoice = must(list(audioWithShot, 'placements')[0], 'clip-voice')
  clipVoice.role = 'shot'
  expectInvalid(audioWithShot, audioContext, { code: 'INVALID_PLAN', detail: 'role-not-allowed' })

  const unknownRole = cloneProposal(ad)
  must(list(unknownRole, 'placements')[0], 'shot-1').role = 'title'
  expectInvalid(unknownRole, context, { code: 'INVALID_SCHEMA', detail: 'invalid-role' })

  const dependencySpan = cloneProposal(ad)
  const dependencyEdge = must(
    list(dependencySpan, 'edges').find((edge) => edge.kind === 'dependsOn'),
    'dependsOn edge',
  )
  dependencyEdge.span = { start: 432000, end: 999999 }
  expectInvalid(dependencySpan, context, { code: 'INVALID_PLAN', detail: 'out-of-bounds' })
})

test('unknown capabilities and effect mismatches fail closed', () => {
  const context = fixtureProposalContext(ad)
  const unknownCapability = cloneProposal(ad)
  must(list(unknownCapability, 'tasks')[0], 'task-0').capabilityId = 'shell.exec'
  expectInvalid(unknownCapability, context, { code: 'INVALID_PLAN', detail: 'unknown-capability' })

  const effectMismatch = cloneProposal(ad)
  must(list(effectMismatch, 'tasks')[0], 'task-0').effect = 'local'
  expectInvalid(effectMismatch, context, { code: 'INVALID_PLAN', detail: 'capability-effect-mismatch' })

  const invalidEffect = cloneProposal(ad)
  must(list(invalidEffect, 'tasks')[0], 'task-0').effect = 'remote'
  expectInvalid(invalidEffect, context, { code: 'INVALID_SCHEMA', detail: 'invalid-effect' })

  const audioContext = fixtureProposalContext(audio)
  const audioVisualImage = cloneProposal(audio)
  must(list(audioVisualImage, 'tasks')[0], 'task-voice').capabilityId = 'image.shot'
  expectInvalid(audioVisualImage, audioContext, {
    code: 'INVALID_PLAN',
    detail: 'visual-capability-in-audio-mode',
  })

  const audioVisualOverlay = cloneProposal(audio)
  const musicRef = must(
    (must(list(audioVisualOverlay, 'placements')[1], 'clip-music').references as Mutable[])[0],
    'music ref',
  )
  list(audioVisualOverlay, 'tasks').push({
    id: 'task-overlay',
    definitionId: 'def-overlay',
    version: 'fixture-1.0.0',
    capabilityId: 'text.overlay',
    effect: 'local',
    targets: ['clip-voice'],
    inputs: [{ ...musicRef }],
    checks: ['overlay-safe'],
  })
  expectInvalid(audioVisualOverlay, audioContext, {
    code: 'INVALID_PLAN',
    detail: 'visual-capability-in-audio-mode',
  })
})

test('generated tasks and references must be sourced from known refs', () => {
  const context = fixtureProposalContext(ad)

  const unsourcedTask = cloneProposal(ad)
  must(list(unsourcedTask, 'tasks')[0], 'task-0').inputs = []
  expectInvalid(unsourcedTask, context, { code: 'INVALID_PLAN', detail: 'unsourced-task' })

  const unknownInput = cloneProposal(ad)
  const inputs = must(list(unknownInput, 'tasks')[0], 'task-0').inputs as Array<Mutable>
  must(inputs[0], 'input-0').digest = '0'.repeat(64)
  expectInvalid(unknownInput, context, { code: 'INVALID_PLAN', detail: 'unknown-source' })

  const unknownClipRef = cloneProposal(ad)
  const references = must(list(unknownClipRef, 'placements')[0], 'shot-1').references as Mutable[]
  references.push({
    resourceId: 'res-unlisted',
    versionId: 'ver-1',
    digest: '1'.repeat(64),
  })
  expectInvalid(unknownClipRef, context, { code: 'INVALID_PLAN', detail: 'unknown-source' })

  const badRef = cloneProposal(ad)
  const badRefs = must(list(badRef, 'placements')[0], 'shot-1').references as Mutable[]
  must(badRefs[0], 'ref-0').digest = 'short'
  expectInvalid(badRef, context, { code: 'INVALID_SCHEMA', detail: 'invalid-ref' })

  const duplicateRef = cloneProposal(ad)
  const dupRefs = must(list(duplicateRef, 'placements')[0], 'shot-1').references as Mutable[]
  dupRefs.push({ ...must(dupRefs[0], 'ref-0') })
  expectInvalid(duplicateRef, context, { code: 'INVALID_SCHEMA', detail: 'duplicate-item' })
})

test('locked targets require explicit unlock authorization', () => {
  const lockedTaskContext = fixtureProposalContext(ad, { lockedTargets: ['clip-shot-1'] })
  expectInvalid(ad.proposal, lockedTaskContext, {
    code: 'INVALID_PLAN',
    detail: 'locked-without-authorization',
  })
  expectValid(
    ad.proposal,
    fixtureProposalContext(ad, {
      lockedTargets: ['clip-shot-1'],
      unlockAuthorization: ['clip-shot-1'],
    }),
  )

  const lockedPlacement = cloneProposal(ad)
  must(list(lockedPlacement, 'placements')[1], 'shot-2').locked = true
  expectInvalid(lockedPlacement, fixtureProposalContext(ad), {
    code: 'INVALID_PLAN',
    detail: 'locked-without-authorization',
  })
  expectValid(
    lockedPlacement,
    fixtureProposalContext(ad, { unlockAuthorization: ['clip-shot-2'] }),
  )

  const unreferencedLocked = cloneProposal(ad)
  const sourceRef = must(
    (must(list(unreferencedLocked, 'placements')[0], 'shot-1').references as Mutable[])[0],
    'source ref',
  )
  list(unreferencedLocked, 'placements').push({
    id: 'clip-locked-extra',
    trackId: 'track-overlay',
    span: { start: 0, end: 144000 },
    sourceIn: 0,
    role: 'overlay',
    intent: 'locked placement not referenced by any task',
    constraints: [],
    references: [{ ...sourceRef }],
    transforms: { lockedNote: true },
    locked: true,
  })
  expectInvalid(unreferencedLocked, fixtureProposalContext(ad), {
    code: 'INVALID_PLAN',
    detail: 'locked-without-authorization',
  })
  expectValid(
    unreferencedLocked,
    fixtureProposalContext(ad, { unlockAuthorization: ['clip-locked-extra'] }),
  )
})

test('task, clip and known-cost budgets fail closed while unknown cost stays explicit', () => {
  expectInvalid(ad.proposal, fixtureProposalContext(ad, { budget: { maxTasks: 4 } }), {
    code: 'INVALID_PLAN',
    detail: 'over-budget',
    path: '$.tasks',
  })
  expectInvalid(ad.proposal, fixtureProposalContext(ad, { budget: { maxClips: 7 } }), {
    code: 'INVALID_PLAN',
    detail: 'over-budget',
    path: '$.placements',
  })

  const knownCosts: Record<string, CostRecord> = {
    'image.shot': { kind: 'known', currency: 'CNY', minorUnits: 100, basis: 'test-image-price' },
    'audio.tts': { kind: 'known', currency: 'CNY', minorUnits: 50, basis: 'test-tts-price' },
  }
  const overBudget = validatePlanProposal(
    ad.proposal,
    fixtureProposalContext(ad, { capabilityCosts: knownCosts, budget: { maxCostMinorUnits: 149 } }),
  )
  assert.equal(overBudget.ok, false)
  if (!overBudget.ok) assertIssue(overBudget.errors, { code: 'INVALID_PLAN', detail: 'over-budget' })

  const withinBudget = validatePlanProposal(
    ad.proposal,
    fixtureProposalContext(ad, { capabilityCosts: knownCosts, budget: { maxCostMinorUnits: 150 } }),
  )
  assert.equal(withinBudget.ok, true, JSON.stringify(withinBudget))
  if (withinBudget.ok) {
    assert.equal(withinBudget.value.cost.kind, 'known')
    if (withinBudget.value.cost.kind === 'known') {
      assert.equal(withinBudget.value.cost.minorUnits, 150)
      assert.equal(withinBudget.value.cost.currency, 'CNY')
    }
  }

  const mixedCosts: Record<string, CostRecord> = {
    'image.shot': { kind: 'unknown', reason: 'no-image-pricing' },
    'audio.tts': { kind: 'known', currency: 'CNY', minorUnits: 50, basis: 'test-tts-price' },
  }
  const unknown = validatePlanProposal(
    ad.proposal,
    fixtureProposalContext(ad, { capabilityCosts: mixedCosts, budget: { maxCostMinorUnits: 100 } }),
  )
  assert.equal(unknown.ok, true, JSON.stringify(unknown))
  if (unknown.ok) assert.equal(unknown.value.cost.kind, 'unknown')
})

test('raw JSON content is parsed strictly: no float ticks, duplicate keys or unsafe numbers', () => {
  const context = fixtureProposalContext(audio)
  const validText = JSON.stringify(audio.proposal)
  expectValid(validText, context)

  const floatTick = validText.replace('"sourceIn":0', '"sourceIn":0.0')
  assert.notEqual(floatTick, validText)
  expectInvalid(floatTick, context, { code: 'INVALID_SCHEMA', detail: 'not-safe-integer' })

  const duplicateKey =
    '{"schemaVersion":"1","schemaVersion":"1","tasks":[],"edges":[],"placements":[],"assumptions":[],"alternatives":[]}'
  expectInvalid(duplicateKey, context, { code: 'INVALID_SCHEMA', detail: 'duplicate-key' })

  expectInvalid('{', context, { code: 'INVALID_SCHEMA' })
  expectInvalid('[]', context, { code: 'INVALID_SCHEMA', detail: 'expected-object' })
  expectInvalid(42, context, { code: 'INVALID_SCHEMA', detail: 'expected-object' })
  expectInvalid(
    validText.replace('"schemaVersion":"1"', '"schemaVersion":1'),
    context,
    { code: 'INVALID_SCHEMA', detail: 'schema-version' },
  )
  const unsafe =
    '{"schemaVersion":"1","tasks":[],"edges":[],"placements":[],"assumptions":[],"alternatives":[],"x":9007199254740992}'
  expectInvalid(unsafe, context, { code: 'INVALID_SCHEMA', detail: 'not-safe-integer' })
})

test('invalid project spec and malformed proposal structures fail closed without throwing', () => {
  const badSpec = JSON.parse(JSON.stringify(ad.request.project)) as Record<string, unknown>
  badSpec.spec = { mode: 'audio-visual', fps: { numerator: 25, denominator: 1 }, sampleRate: 48000, durationTicks: 1, width: 1920, height: 1080 }
  const badSpecContext: ProposalContext = { ...fixtureProposalContext(ad), project: badSpec as unknown as ProposalContext['project'] }
  expectInvalid(ad.proposal, badSpecContext, { code: 'INVALID_PLAN', detail: 'invalid-spec' })

  expectInvalid({ schemaVersion: '1' }, fixtureProposalContext(ad), {
    code: 'INVALID_SCHEMA',
    detail: 'missing-field',
  })
  const nullTask = cloneProposal(ad)
  list(nullTask, 'tasks')[0] = null as unknown as Record<string, unknown>
  const result = validatePlanProposal(nullTask, fixtureProposalContext(ad))
  assert.equal(result.ok, false)
})
