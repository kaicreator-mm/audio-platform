import assert from 'node:assert/strict'
import test from 'node:test'
import {
  aggregateValidations,
  evaluateRule,
  getTemplate,
  planPriceImpact,
  runRuleValidator,
  selectProjectData,
  validatePlanForTemplate,
  validateTemplateInput,
} from '../../packages/knowledge/src/index.ts'
import type {
  PriceImpactRequest,
  ProjectSnapshot,
  TemplateValidationInput,
  TemplateDefinition,
} from '../../packages/knowledge/src/index.ts'
import type { Clip, FactValue, Plan, SetFactPayload } from '../../packages/ports/src/index.ts'
import {
  adContext,
  adFacts,
  adScope,
  adSpecOf,
  cloneGraph,
  loadFixture,
  must,
} from './helpers.ts'

function adTemplate(): TemplateDefinition {
  const result = getTemplate('mixstudio.template.ad', '1.0.0')
  assert.equal(result.ok, true)
  if (!result.ok) throw new Error('missing ad template')
  return result.value
}

function adImpactRequest(overrides: Partial<PriceImpactRequest> = {}): PriceImpactRequest {
  const fixture = loadFixture('ad-umbrella-12s')
  const graph = cloneGraph(fixture)
  return {
    projectId: fixture.project.id,
    expectedRev: fixture.project.rev,
    spec: adSpecOf(fixture),
    facts: adFacts(),
    clips: graph.clips,
    links: graph.links,
    tasks: graph.tasks,
    change: { field: 'product.price', value: { kind: 'price', currency: 'CNY', minorUnits: 9900 } },
    context: adContext(),
    ...overrides,
  }
}

function adSnapshot(overrides: Partial<ProjectSnapshot> = {}): ProjectSnapshot {
  const fixture = loadFixture('ad-umbrella-12s')
  const graph = cloneGraph(fixture)
  return {
    id: fixture.project.id,
    rev: fixture.project.rev,
    mode: fixture.project.mode,
    spec: adSpecOf(fixture),
    facts: adFacts(),
    clips: graph.clips,
    links: graph.links,
    resources: [],
    ...overrides,
  }
}

function withoutRefs(clip: Clip): Clip {
  const { accepted: _accepted, ...rest } = clip
  void _accepted
  return { ...rest, references: [] }
}

test('hardening: 价格验证器要求完整边界、合法精度且所有 token 与 fact 一致', () => {
  const cny = { kind: 'price' as const, currency: 'CNY', minorUnits: 9900 }
  const speech: {
    kind: 'speech-price-evidence'
    currency: string
    minorUnits: number
    confidence: 'verified' | 'uncertain'
  } = {
    kind: 'speech-price-evidence',
    currency: 'CNY',
    minorUnits: 9900,
    confidence: 'verified',
  }
  const tag = (renderedText: string, fact: FactValue = cny) =>
    runRuleValidator('price-tag', { fact, renderedText })
  assert.equal(tag('¥99.00').status, 'pass')
  assert.equal(tag('现价 ¥99.00').status, 'pass')
  assert.equal(tag('¥99.00（¥99.00）').status, 'pass')
  assert.equal(tag('限时价 ¥99').status, 'pass')
  for (const bad of [
    '¥99.005',
    '¥99.001',
    '¥99.00 原价¥199.00',
    '原价¥129 现价¥99',
    '¥99.00.5',
    '¥99,00.00',
    '$99.00',
    '99.005元',
    '¥99.00abc',
  ]) {
    assert.equal(tag(bad).status, 'fail', `price-tag should reject ${bad}`)
  }
  const usd = { kind: 'price' as const, currency: 'USD', minorUnits: 123456 }
  assert.equal(tag('$1,234.56', usd).status, 'pass')
  assert.equal(tag('$1,234.567', usd).status, 'fail')
  assert.equal(tag('USD 1234.56', usd).status, 'pass')
  const jpy = { kind: 'price' as const, currency: 'JPY', minorUnits: 9900 }
  assert.equal(tag('¥9,900', jpy).status, 'pass')
  assert.equal(tag('¥9,900.00', jpy).status, 'fail')

  const narrate = (
    renderedText: string,
    fact: FactValue = cny,
    speechEvidence: typeof speech | null = speech,
  ) => runRuleValidator('price-narration', { fact, renderedText, speechEvidence })
  assert.equal(narrate('现在仅需 99元。').status, 'pass')
  assert.equal(narrate('现价 ¥99.00。').status, 'pass')
  assert.equal(narrate('原价 ¥129.00，现价 ¥99.00。').status, 'fail')
  assert.equal(narrate('原价129元，现价99元。').status, 'fail')
  assert.equal(narrate('现在仅需 99.005元。').status, 'fail')
  assert.equal(narrate('现在仅需 ¥99.001。').status, 'fail')
  assert.equal(narrate('现在仅需 99元 原价 199元。').status, 'fail')
  assert.equal(narrate('现在仅需 99元。', cny, { ...speech, minorUnits: 12900 }).status, 'fail')
  assert.equal(narrate('现在仅需 99元。', cny, { ...speech, currency: 'USD' }).status, 'fail')
  assert.equal(narrate('现在仅需 99元。', cny, null).status, 'unknown')
  assert.equal(narrate('现在仅需 99元。', cny, { ...speech, confidence: 'uncertain' }).status, 'unknown')
  assert.equal(
    narrate('现在仅需 99元。', { kind: 'price', currency: 'cny', minorUnits: 9900 }, speech).status,
    'fail',
  )
  const cny9950 = { kind: 'price' as const, currency: 'CNY', minorUnits: 9950 }
  assert.equal(
    narrate('现在仅需 99元50分。', cny9950, { ...speech, minorUnits: 9950 }).status,
    'pass',
  )
  assert.equal(narrate('现在仅需 99.005元。', cny9950, { ...speech, minorUnits: 9950 }).status, 'fail')
  const usdSpeech = { ...speech, currency: 'USD', minorUnits: 123456 }
  assert.equal(
    narrate('Cloud Cup，现在仅需 USD 1234.56。', { kind: 'price', currency: 'USD', minorUnits: 123456 }, usdSpeech).status,
    'pass',
  )
})

test('hardening: 不可信输入返回 typed fail-closed，不抛 TypeError', () => {
  const template = adTemplate()
  const fixture = loadFixture('ad-umbrella-12s')

  const nullPlan = validatePlanForTemplate(template, null as unknown as Plan)
  assert.equal(nullPlan.ok, false)
  assert.ok(nullPlan.errors.length > 0)
  assert.ok(nullPlan.errors.some((error) => error.code === 'INVALID_SCHEMA'))

  const missingChecks = structuredClone(fixture.plan)
  const taskWithChecks = must(missingChecks.tasks[1], 'task 1')
  delete (taskWithChecks as { checks?: unknown }).checks
  const missingChecksResult = validatePlanForTemplate(template, missingChecks)
  assert.equal(missingChecksResult.ok, false)
  assert.ok(missingChecksResult.errors.some((error) => error.code === 'INVALID_SCHEMA'))

  const nullTaskResult = validatePlanForTemplate(template, {
    ...fixture.plan,
    tasks: [...fixture.plan.tasks, null],
  } as unknown as Plan)
  assert.equal(nullTaskResult.ok, false)
  assert.ok(nullTaskResult.errors.every((error) => typeof error.code === 'string'))

  const nullInput = validateTemplateInput(template, null as unknown as TemplateValidationInput)
  assert.equal(nullInput.ok, false)
  assert.ok(nullInput.errors.some((error) => error.code === 'INVALID_SCHEMA'))
  assert.deepEqual(nullInput.missing, [])

  const circularValue: Record<string, unknown> = { kind: 'price', currency: 'CNY', minorUnits: 9900 }
  circularValue.self = circularValue
  const circular = planPriceImpact(
    adImpactRequest({
      change: {
        field: 'product.price',
        value: circularValue as unknown as FactValue,
      },
    }),
  )
  assert.equal(circular.ok, false)
  assert.equal(circular.status, 'rejected')
  assert.equal(typeof circular.code, 'string')
  assert.ok(circular.errors.length > 0)

  const bigint = planPriceImpact(
    adImpactRequest({
      change: {
        field: 'product.price',
        value: { kind: 'price', currency: 'CNY', minorUnits: 9900n } as unknown as FactValue,
      },
    }),
  )
  assert.equal(bigint.ok, false)
  assert.equal(bigint.status, 'rejected')
  assert.equal(typeof bigint.code, 'string')
  assert.ok(bigint.errors.length > 0)

  const nullChange = planPriceImpact(
    adImpactRequest({ change: null as unknown as SetFactPayload }),
  )
  assert.equal(nullChange.ok, false)
  assert.equal(nullChange.status, 'rejected')
  assert.equal(typeof nullChange.code, 'string')

  const nullRequest = planPriceImpact(null as unknown as PriceImpactRequest)
  assert.equal(nullRequest.ok, false)
  assert.equal(nullRequest.status, 'rejected')
  assert.equal(typeof nullRequest.code, 'string')
  const malformedRequest = planPriceImpact({
    ...adImpactRequest(),
    clips: null,
  } as unknown as PriceImpactRequest)
  assert.equal(malformedRequest.ok, false)
  assert.equal(malformedRequest.status, 'rejected')
  assert.equal(typeof malformedRequest.code, 'string')
})

test('hardening: 数据选择按选区 overlap 裁剪字幕与锁，占位镜头显式 missing', () => {
  const adaptation = loadFixture('media-adaptation')
  const graph = cloneGraph(adaptation)
  const baseSubtitle = must(
    graph.clips.find((clip) => clip.id === 'clip-subtitle'),
    'clip-subtitle',
  )
  const early: Clip = {
    ...baseSubtitle,
    id: 'clip-subtitle-early',
    span: { start: 0, end: 120000 },
    constraints: [],
    references: [],
    transforms: { fontPx: 42, bottomPx: 64, subtitleText: '早期字幕' },
  }
  const late: Clip = {
    ...baseSubtitle,
    id: 'clip-subtitle-late',
    span: { start: 240000, end: 480000 },
    constraints: [],
    references: [],
    transforms: { fontPx: 42, bottomPx: 64, subtitleText: '晚期字幕' },
  }
  const sourceRef = must(adaptation.project.sourceRefs[0], 'source ref')
  const subtitleSnapshot: ProjectSnapshot = {
    id: adaptation.project.id,
    rev: adaptation.project.rev,
    mode: adaptation.project.mode,
    spec: adSpecOf(adaptation),
    facts: { 'subtitle.language': { kind: 'text', text: 'zh-CN' } },
    clips: [...graph.clips.filter((clip) => clip.id !== 'clip-subtitle'), early, late],
    links: graph.links,
    resources: [{ ...sourceRef, kind: 'video' }],
  }
  const subtitleScope = [
    `project:${subtitleSnapshot.id}`,
    'clip:clip-subtitle-early',
    'clip:clip-subtitle-late',
  ]
  const subtitleRequest = (selection: { start: number; end: number }): Parameters<typeof selectProjectData>[0] => ({
    project: subtitleSnapshot,
    selection,
    requestKinds: ['subtitles'],
    context: { projectId: subtitleSnapshot.id, authorizedScope: subtitleScope },
    budget: { maxItems: 10, maxBytes: 1_000_000 },
  })
  const overlapLate = selectProjectData(subtitleRequest({ start: 120000, end: 480000 }))
  assert.equal(overlapLate.ok, true)
  assert.deepEqual(
    overlapLate.items.map((item) => item.id),
    ['subtitles:clip-subtitle-late'],
  )
  assert.equal(overlapLate.items.some((item) => item.id === 'subtitles:clip-subtitle-early'), false)
  const noOverlap = selectProjectData(subtitleRequest({ start: 120000, end: 240000 }))
  assert.equal(noOverlap.ok, true)
  assert.equal(noOverlap.items.length, 0)
  assert.ok(noOverlap.missing.some((hint) => hint.code === 'MISSING_SUBTITLES_IN_SELECTION'))
  assert.equal(noOverlap.status, 'partial')

  const ad = loadFixture('ad-umbrella-12s')
  const adGraph = cloneGraph(ad)
  const lockedClips = adGraph.clips.map((clip) =>
    clip.id === 'clip-price-tag' || clip.id === 'clip-shot-1' ? { ...clip, locked: true } : clip,
  )
  const lockedSnapshot = adSnapshot({ clips: lockedClips })
  const locksRequest = (selection: { start: number; end: number }) => ({
    project: lockedSnapshot,
    selection,
    requestKinds: ['locks' as const],
    context: {
      projectId: lockedSnapshot.id,
      authorizedScope: [`project:${lockedSnapshot.id}`],
      lockedScopes: ['clip:clip-price-tag', 'fact:product.price', 'clip:clip-shot-1'],
    },
    budget: { maxItems: 5, maxBytes: 1_000_000 },
  })
  const earlyLocks = selectProjectData(locksRequest({ start: 0, end: 144000 }))
  assert.equal(earlyLocks.ok, true)
  assert.deepEqual(must(earlyLocks.items[0], 'early locks').value, {
    lockedClipIds: ['clip-shot-1'],
    lockedScopes: ['clip:clip-shot-1', 'fact:product.price'],
  })
  const lateLocks = selectProjectData(locksRequest({ start: 288000, end: 432000 }))
  assert.equal(lateLocks.ok, true)
  assert.deepEqual(must(lateLocks.items[0], 'late locks').value, {
    lockedClipIds: ['clip-price-tag'],
    lockedScopes: ['clip:clip-price-tag', 'fact:product.price'],
  })

  const placeholderBefore = adSnapshot({
    clips: adGraph.clips.map((clip) =>
      clip.id === 'clip-shot-2' ? withoutRefs(clip) : clip,
    ),
  })
  const frameRequest = {
    project: placeholderBefore,
    selection: { start: 288000, end: 432000 },
    requestKinds: ['frames-before' as const, 'frames-after' as const],
    context: { projectId: placeholderBefore.id, authorizedScope: adScope() },
    budget: { maxItems: 10, maxBytes: 1_000_000 },
  }
  const beforeMissing = selectProjectData(frameRequest)
  assert.equal(beforeMissing.ok, true)
  assert.equal(beforeMissing.items.some((item) => item.kind === 'frames-before'), false)
  assert.ok(beforeMissing.missing.some((hint) => hint.code === 'MISSING_FRAME_BEFORE'))
  assert.ok(beforeMissing.items.some((item) => item.kind === 'frames-after'))
  assert.notEqual(beforeMissing.status, 'complete')

  const placeholderBoth = adSnapshot({
    clips: adGraph.clips.map((clip) =>
      clip.id === 'clip-shot-2' || clip.id === 'clip-shot-4' ? withoutRefs(clip) : clip,
    ),
  })
  const bothMissing = selectProjectData({ ...frameRequest, project: placeholderBoth })
  assert.equal(bothMissing.ok, true)
  assert.equal(bothMissing.items.length, 0)
  assert.ok(bothMissing.missing.some((hint) => hint.code === 'MISSING_FRAME_BEFORE'))
  assert.ok(bothMissing.missing.some((hint) => hint.code === 'MISSING_FRAME_AFTER'))
  assert.equal(bothMissing.status, 'partial')
})

test('hardening: 锁冲突与缺料同时存在时不吞锁', () => {
  const fixture = loadFixture('ad-umbrella-12s')
  const graph = cloneGraph(fixture)
  const factsWithoutName = adFacts()
  delete factsWithoutName['product.name']
  const lockedTagClips = graph.clips.map((clip) =>
    clip.id === 'clip-price-tag' ? { ...clip, locked: true } : clip,
  )
  const impact = planPriceImpact(
    adImpactRequest({ facts: factsWithoutName, clips: lockedTagClips }),
  )
  assert.equal(impact.ok, false)
  assert.equal(impact.status, 'conflict')
  assert.equal(impact.code, 'LOCKED')
  assert.equal(impact.applied, false)
  assert.ok(impact.conflicts.some((conflict) => conflict.scopeToken === 'clip:clip-price-tag'))
  assert.ok(impact.missing.some((hint) => hint.code === 'MISSING_PRODUCT_NAME'))
  assert.ok(impact.diff.changes.length > 0)

  const factLocked = planPriceImpact(
    adImpactRequest({
      facts: factsWithoutName,
      context: adContext({ lockedScopes: ['fact:product.price'] }),
    }),
  )
  assert.equal(factLocked.ok, false)
  assert.equal(factLocked.status, 'conflict')
  assert.ok(factLocked.conflicts.some((conflict) => conflict.scopeToken === 'fact:product.price'))
  assert.ok(factLocked.missing.some((hint) => hint.code === 'MISSING_PRODUCT_NAME'))

  const priceFacts = adFacts()
  delete priceFacts['product.price']
  const ruleMissingPrice = evaluateRule('price-tag', {
    spec: adSpecOf(fixture),
    facts: priceFacts,
    clips: lockedTagClips,
    links: graph.links,
  })
  assert.equal(ruleMissingPrice.ok, false)
  if (!ruleMissingPrice.ok && ruleMissingPrice.status === 'conflict') {
    assert.ok(ruleMissingPrice.conflicts.some((conflict) => conflict.scopeToken === 'clip:clip-price-tag'))
    assert.ok(ruleMissingPrice.missing.some((hint) => hint.code === 'MISSING_PRODUCT_PRICE'))
  } else {
    assert.fail(`expected conflict with missing hint, got ${JSON.stringify(ruleMissingPrice)}`)
  }
})

test('hardening: 普通字幕 {{product.price}} 在空 constraints/links 下被识别；无字幕片段显式 missing', () => {
  const fixture = loadFixture('ad-umbrella-12s')
  const spec = adSpecOf(fixture)
  const graph = cloneGraph(fixture)
  const plainSubtitle: Clip = {
    id: 'clip-subtitle',
    trackId: 'track-subtitle',
    span: { start: 288000, end: 432000 },
    sourceIn: 0,
    role: 'overlay',
    intent: 'plain subtitle',
    constraints: [],
    references: [],
    transforms: { fontPx: 42, bottomPx: 64, subtitleText: '特惠 {{product.price}}' },
    locked: false,
  }
  const impact = planPriceImpact(
    adImpactRequest({ clips: [...graph.clips, plainSubtitle] }),
  )
  assert.equal(impact.ok, true, JSON.stringify(impact))
  assert.equal(impact.status, 'applied')
  assert.ok(
    impact.diff.changes.some(
      (change) =>
        change.id === 'clip-subtitle' &&
        change.field === 'transforms.subtitleText' &&
        change.value === '特惠 ¥99.00',
    ),
  )
  assert.equal(
    impact.kept.some((entity) => entity.entity === 'clip' && entity.id === 'clip-subtitle'),
    false,
  )

  const rule = evaluateRule('subtitle', {
    spec,
    facts: adFacts(9900),
    clips: [...graph.clips, plainSubtitle],
    links: graph.links,
  })
  assert.equal(rule.ok, true)
  if (rule.ok && rule.status === 'applied') {
    assert.ok(
      rule.writes.some(
        (write) =>
          write.target === 'clip:clip-subtitle' &&
          write.field === 'transforms.subtitleText' &&
          write.value === '特惠 ¥99.00',
      ),
    )
  } else {
    assert.fail(`expected subtitle applied, got ${JSON.stringify(rule)}`)
  }

  const factsWithPlaceholder: Record<string, FactValue> = {
    ...adFacts(),
    'subtitle.text': { kind: 'text', text: '特惠 {{product.price}}' },
  }
  const noSubtitleClip = planPriceImpact(
    adImpactRequest({ facts: factsWithPlaceholder }),
  )
  assert.equal(noSubtitleClip.ok, false)
  assert.equal(noSubtitleClip.status, 'missing-data')
  assert.ok(noSubtitleClip.missing.some((hint) => hint.code === 'MISSING_SUBTITLE_CLIP'))
})

test('hardening: aggregateValidations([]) 不得 pass，durationPreserved 由计划写入计算', () => {
  const empty = aggregateValidations([])
  assert.notEqual(empty.status, 'pass')
  assert.equal(empty.blocksDelivery, true)

  const fixture = loadFixture('ad-umbrella-12s')
  const graph = cloneGraph(fixture)
  const normal = evaluateRule('price-narration', {
    spec: adSpecOf(fixture),
    facts: adFacts(9900),
    clips: graph.clips,
    links: graph.links,
  })
  assert.equal(normal.ok, true)
  if (normal.ok && normal.status === 'applied') {
    assert.equal(normal.evidence.durationPreserved, true)
    assert.equal(normal.evidence.plannedSpanChanges, 0)
  }
  const zeroSpanClips = graph.clips.map((clip) =>
    clip.id === 'clip-narration' ? { ...clip, span: { start: 0, end: 0 } } : clip,
  )
  const degenerate = evaluateRule('price-narration', {
    spec: adSpecOf(fixture),
    facts: adFacts(9900),
    clips: zeroSpanClips,
    links: graph.links,
  })
  assert.equal(degenerate.ok, true)
  if (degenerate.ok && degenerate.status === 'applied') {
    assert.equal(degenerate.evidence.durationPreserved, false)
  }
})
