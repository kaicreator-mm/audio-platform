import assert from 'node:assert/strict'
import test from 'node:test'
import {
  getRule,
  planPriceImpact,
} from '../../packages/knowledge/src/index.ts'
import type { PriceImpactRequest, PriceImpactResult } from '../../packages/knowledge/src/index.ts'
import type { Clip, FactValue } from '../../packages/ports/src/index.ts'
import {
  adContext,
  adFacts,
  adScope,
  adSpecOf,
  cloneGraph,
  digestOf,
  loadFixture,
  must,
  withClip,
} from './helpers.ts'

function adRequest(overrides: Partial<PriceImpactRequest> = {}): PriceImpactRequest {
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

function apply(overrides: Partial<PriceImpactRequest> = {}): PriceImpactResult {
  return planPriceImpact(adRequest(overrides))
}

function applied(result: PriceImpactResult): PriceImpactResult {
  assert.equal(result.ok, true, JSON.stringify(result))
  assert.equal(result.status, 'applied', JSON.stringify(result))
  assert.equal(result.applied, true)
  return result
}

function changeValue(result: PriceImpactResult, clipId: string, field: string): unknown {
  const change = result.diff.changes.find((item) => item.id === clipId && item.field === field)
  return must(change, `change ${clipId} ${field}`).value
}

test('price-impact: 129→99 沿 field/区间/硬依赖同步价签、含价旁白及下游任务，非目标保持原摘要', () => {
  const fixture = loadFixture('ad-umbrella-12s')
  const graph = cloneGraph(fixture)
  const before = new Map(graph.clips.map((clip) => [clip.id, digestOf(clip)]))
  const result = applied(apply())

  assert.equal(changeValue(result, 'clip-price-tag', 'transforms.priceText'), '¥99.00')
  assert.equal(changeValue(result, 'clip-price-tag', 'transforms.priceMinorUnits'), 9900)
  assert.equal(changeValue(result, 'clip-price-tag', 'transforms.priceCurrency'), 'CNY')
  assert.equal(
    changeValue(result, 'clip-narration', 'transforms.script'),
    '绯雨晴雨伞，现在仅需 99元。',
  )
  assert.equal(changeValue(result, 'clip-narration', 'transforms.requiresTts'), true)
  assert.deepEqual(result.diff.affectedTasks, [
    'task-compose',
    'task-mix',
    'task-narration',
    'task-price-tag',
  ])
  assert.equal(result.diff.reviewHints.length, 0)
  assert.equal(result.conflicts.length, 0)
  assert.equal(result.alternatives.length, 0)

  const ruleIds = result.ruleRefs.map((ref) => ref.id).sort()
  assert.deepEqual(ruleIds, ['price-narration', 'price-tag'])
  const tagRule = getRule('price-tag')
  assert.equal(tagRule.ok, true)
  if (tagRule.ok) {
    const tagRef = must(
      result.ruleRefs.find((ref) => ref.id === 'price-tag'),
      'price-tag rule ref',
    )
    assert.equal(tagRef.version, '1.0.0')
    assert.equal(tagRef.digest, tagRule.value.digest)
  }

  const keptShot = must(
    result.kept.find((entity) => entity.entity === 'clip' && entity.id === 'clip-shot-1'),
    'kept clip-shot-1',
  )
  assert.equal(keptShot.digest, before.get('clip-shot-1'))
  for (const clipId of ['clip-shot-2', 'clip-shot-3', 'clip-shot-4', 'clip-music', 'clip-rain']) {
    const kept = must(
      result.kept.find((entity) => entity.entity === 'clip' && entity.id === clipId),
      `kept ${clipId}`,
    )
    assert.equal(kept.digest, before.get(clipId))
  }
  assert.equal(
    result.kept.some((entity) => entity.entity === 'clip' && entity.id === 'clip-price-tag'),
    false,
  )
  const keptRain = must(
    result.kept.find((entity) => entity.entity === 'resource' && entity.id === 'res-rain-bed'),
    'kept res-rain-bed',
  )
  assert.equal(keptRain.digest, '4ad52038e23c44876f4768effe2ac27e48ae798583c7e5be344c0b367085d66c')
})

test('price-impact: 结果由输入计算而非样片硬编码 (不同价格/名称/币种)', () => {
  const cny = applied(
    apply({
      facts: adFacts(19900, '云山咖啡杯'),
      change: { field: 'product.price', value: { kind: 'price', currency: 'CNY', minorUnits: 19900 } },
    }),
  )
  assert.equal(changeValue(cny, 'clip-price-tag', 'transforms.priceText'), '¥199.00')
  assert.equal(
    changeValue(cny, 'clip-narration', 'transforms.script'),
    '云山咖啡杯，现在仅需 199元。',
  )
  const usd = applied(
    apply({
      facts: { 'product.name': { kind: 'text', text: 'Cloud Cup' }, 'product.price': { kind: 'price', currency: 'USD', minorUnits: 123456 } },
      change: { field: 'product.price', value: { kind: 'price', currency: 'USD', minorUnits: 123456 } },
    }),
  )
  assert.equal(changeValue(usd, 'clip-price-tag', 'transforms.priceText'), '$1,234.56')
  assert.equal(
    changeValue(usd, 'clip-narration', 'transforms.script'),
    'Cloud Cup，现在仅需 USD 1234.56。',
  )
})

test('price-impact: 按选区相交区间传播，区间外目标保持原样', () => {
  const fixture = loadFixture('ad-umbrella-12s')
  const graph = cloneGraph(fixture)
  const clippedNarration = withClip(graph.clips, 'clip-narration', { span: { start: 288000, end: 432000 } })
  const before = new Map(clippedNarration.map((clip) => [clip.id, digestOf(clip)]))

  const outside = applied(
    apply({
      clips: clippedNarration,
      selection: { start: 0, end: 144000 },
    }),
  )
  assert.equal(outside.diff.changes.length, 0)
  assert.deepEqual(outside.diff.affectedTasks, [])
  assert.equal(
    must(
      outside.kept.find((entity) => entity.entity === 'clip' && entity.id === 'clip-price-tag'),
      'kept clip-price-tag',
    ).digest,
    before.get('clip-price-tag'),
  )
  assert.equal(
    must(
      outside.kept.find((entity) => entity.entity === 'clip' && entity.id === 'clip-narration'),
      'kept clip-narration',
    ).digest,
    before.get('clip-narration'),
  )

  const inside = applied(
    apply({
      clips: clippedNarration,
      selection: { start: 288000, end: 432000 },
    }),
  )
  assert.equal(changeValue(inside, 'clip-price-tag', 'transforms.priceText'), '¥99.00')
  assert.equal(
    changeValue(inside, 'clip-narration', 'transforms.script'),
    '绯雨晴雨伞，现在仅需 99元。',
  )
})

test('price-impact: 软参考只提示复核，不进入受影响批次', () => {
  const fixture = loadFixture('ad-umbrella-12s')
  const graph = cloneGraph(fixture)
  const musicBefore = digestOf(
    must(
      graph.clips.find((clip) => clip.id === 'clip-music'),
      'clip-music',
    ),
  )
  const links = [
    ...graph.links,
    {
      from: 'clip-music',
      to: 'res-umbrella-sku',
      kind: 'references' as const,
      field: 'product.price',
      span: { start: 0, end: 576000 },
      hard: false,
    },
  ]
  const result = applied(apply({ links }))
  assert.equal(result.diff.changes.some((change) => change.id === 'clip-music'), false)
  assert.equal(
    result.diff.affectedTasks.includes('task-music'),
    false,
  )
  const hint = must(
    result.diff.reviewHints.find((item) => item.target === 'clip:clip-music'),
    'soft review hint',
  )
  assert.equal(hint.field, 'product.price')
  assert.equal(hint.hard, false)
  assert.ok(hint.message.length > 0)
  const musicKept = must(
    result.kept.find((entity) => entity.entity === 'clip' && entity.id === 'clip-music'),
    'kept clip-music',
  )
  assert.equal(musicKept.digest, musicBefore)
})

test('price-impact: 锁冲突返回整批差异，不部分提交', () => {
  const fixture = loadFixture('ad-umbrella-12s')
  const graph = cloneGraph(fixture)

  const lockedClip = planPriceImpact(
    adRequest({ clips: withClip(graph.clips, 'clip-price-tag', { locked: true }) }),
  )
  assert.equal(lockedClip.ok, false)
  assert.equal(lockedClip.status, 'conflict')
  assert.equal(lockedClip.code, 'LOCKED')
  assert.equal(lockedClip.applied, false)
  assert.ok(lockedClip.conflicts.some((conflict) => conflict.scopeToken === 'clip:clip-price-tag'))
  assert.ok(lockedClip.diff.changes.some((change) => change.id === 'clip-price-tag'))
  assert.ok(lockedClip.diff.changes.some((change) => change.id === 'clip-narration'))
  assert.ok(lockedClip.diff.affectedTasks.includes('task-compose'))

  const lockedByScope = planPriceImpact(adRequest({ context: adContext({ lockedScopes: ['clip:clip-price-tag'] }) }))
  assert.equal(lockedByScope.ok, false)
  assert.equal(lockedByScope.status, 'conflict')
  assert.ok(lockedByScope.conflicts.some((conflict) => conflict.scopeToken === 'clip:clip-price-tag'))
  assert.ok(lockedByScope.diff.changes.length > 0)

  const lockedFact = planPriceImpact(adRequest({ context: adContext({ lockedScopes: ['fact:product.price'] }) }))
  assert.equal(lockedFact.ok, false)
  assert.equal(lockedFact.status, 'conflict')
  assert.equal(lockedFact.code, 'LOCKED')
  assert.ok(lockedFact.conflicts.some((conflict) => conflict.scopeToken === 'fact:product.price'))
  assert.ok(lockedFact.diff.changes.some((change) => change.id === 'clip-price-tag'))
  assert.ok(lockedFact.diff.changes.some((change) => change.id === 'clip-narration'))

  const lockedTask = planPriceImpact(adRequest({ context: adContext({ lockedScopes: ['task:task-price-tag'] }) }))
  assert.equal(lockedTask.ok, false)
  assert.equal(lockedTask.status, 'conflict')
  assert.ok(lockedTask.conflicts.some((conflict) => conflict.scopeToken === 'task:task-price-tag'))
  assert.ok(lockedTask.diff.changes.length > 0)

  const lockedAndBaked = planPriceImpact(
    adRequest({
      clips: withClip(graph.clips, 'clip-price-tag', {
        locked: true,
        transforms: { ...must(graph.clips.find((clip) => clip.id === 'clip-price-tag'), 'tag').transforms, bakedText: true },
      }),
    }),
  )
  assert.equal(lockedAndBaked.status, 'conflict')
})

test('price-impact: A02 契约校验价格事实、权限与版本', () => {
  const unauthorized = planPriceImpact(
    adRequest({
      context: adContext({
        authorizedScope: adScope().filter((token) => token !== 'fact:product.price'),
      }),
    }),
  )
  assert.equal(unauthorized.ok, false)
  assert.equal(unauthorized.status, 'rejected')
  assert.equal(unauthorized.code, 'DENIED')
  assert.equal(unauthorized.diff.changes.length, 0)
  assert.equal(unauthorized.applied, false)

  const stale = planPriceImpact(adRequest({ expectedRev: 5 }))
  assert.equal(stale.ok, false)
  assert.equal(stale.status, 'rejected')
  assert.equal(stale.code, 'STALE_REV')
  assert.equal(stale.diff.changes.length, 0)

  const badCurrency = planPriceImpact(
    adRequest({
      change: { field: 'product.price', value: { kind: 'price', currency: 'cny', minorUnits: 9900 } },
    }),
  )
  assert.equal(badCurrency.status, 'rejected')
  assert.equal(badCurrency.code, 'INVALID_SCHEMA')

  const negative = planPriceImpact(
    adRequest({
      change: { field: 'product.price', value: { kind: 'price', currency: 'CNY', minorUnits: -1 } },
    }),
  )
  assert.equal(negative.status, 'rejected')
  assert.equal(negative.code, 'INVALID_SCHEMA')

  const fractional = planPriceImpact(
    adRequest({
      change: { field: 'product.price', value: { kind: 'price', currency: 'CNY', minorUnits: 9900.5 } },
    }),
  )
  assert.equal(fractional.status, 'rejected')
  assert.equal(fractional.code, 'INVALID_SCHEMA')

  const wrongField = planPriceImpact(
    adRequest({
      change: { field: 'product.other', value: { kind: 'price', currency: 'CNY', minorUnits: 9900 } },
    }),
  )
  assert.equal(wrongField.status, 'rejected')
  assert.equal(wrongField.code, 'INVALID_FACT')
})

test('price-impact: 烘焙进视频的文字提示人工遮罩或局部重制，不承诺直接改字', () => {
  const fixture = loadFixture('ad-umbrella-12s')
  const graph = cloneGraph(fixture)
  const tag = must(
    graph.clips.find((clip) => clip.id === 'clip-price-tag'),
    'clip-price-tag',
  )
  const result = planPriceImpact(
    adRequest({
      clips: withClip(graph.clips, 'clip-price-tag', {
        transforms: { ...tag.transforms, bakedText: true },
      }),
    }),
  )
  assert.equal(result.ok, false)
  assert.equal(result.status, 'requires-review')
  assert.equal(result.code, 'BAKED_TEXT_ALTERNATIVE')
  assert.equal(result.applied, false)
  assert.deepEqual(result.alternatives.map((alt) => alt.id).sort(), ['manual-mask', 'partial-regenerate'])
  assert.equal(
    result.diff.changes.some((change) => change.id === 'clip-price-tag'),
    false,
  )
  assert.ok(result.diff.changes.some((change) => change.id === 'clip-narration'))
})

test('price-impact: 含价字幕随价格确定更新，烘焙字幕同样要求替代方案', () => {
  const fixture = loadFixture('ad-umbrella-12s')
  const graph = cloneGraph(fixture)
  const subtitle: Clip = {
    id: 'clip-subtitle',
    trackId: 'track-subtitle',
    span: { start: 288000, end: 432000 },
    sourceIn: 0,
    role: 'overlay',
    intent: 'editable subtitle',
    constraints: ['subtitle-within-frame', 'price-in-subtitle'],
    references: [],
    transforms: { fontPx: 42, bottomPx: 64 },
    locked: false,
  }
  const facts: Record<string, FactValue> = {
    ...adFacts(),
    'subtitle.text': { kind: 'text', text: '特惠 {{product.price}}' },
  }
  const result = applied(
    apply({
      facts,
      clips: [...graph.clips, subtitle],
    }),
  )
  assert.equal(changeValue(result, 'clip-subtitle', 'transforms.subtitleText'), '特惠 ¥99.00')

  const baked = planPriceImpact(
    adRequest({
      facts,
      clips: [...graph.clips, { ...subtitle, transforms: { ...subtitle.transforms, bakedText: true } }],
    }),
  )
  assert.equal(baked.status, 'requires-review')
  assert.equal(baked.code, 'BAKED_TEXT_ALTERNATIVE')
  assert.deepEqual(baked.alternatives.map((alt) => alt.id).sort(), ['manual-mask', 'partial-regenerate'])
  assert.equal(
    baked.diff.changes.some((change) => change.id === 'clip-subtitle'),
    false,
  )
})

test('price-impact: 旁白超长只提出压缩或重新配音，不改总时长', () => {
  const result = planPriceImpact(
    adRequest({
      speechEstimates: { 'clip-narration': 600000 },
    }),
  )
  assert.equal(result.ok, false)
  assert.equal(result.status, 'requires-review')
  assert.equal(result.code, 'NARRATION_OVERLONG')
  assert.equal(result.applied, false)
  assert.deepEqual(result.alternatives.map((alt) => alt.id).sort(), ['compress-script', 're-voice'])
  assert.equal(result.diff.changes.some((change) => change.id === 'clip-narration'), false)
  assert.equal(
    result.diff.changes.some((change) => change.field === 'span' || change.field.includes('span')),
    false,
  )
  assert.ok(result.diff.changes.some((change) => change.id === 'clip-price-tag'))
})
