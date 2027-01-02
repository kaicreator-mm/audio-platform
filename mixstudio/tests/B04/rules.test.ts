import assert from 'node:assert/strict'
import test from 'node:test'
import {
  AUTHORITY_DOCS,
  AUTHORITY_REVISION,
  LOCAL_CANDIDATE_THRESHOLDS,
  RULES,
  aggregateValidations,
  computeRuleDigest,
  evaluateRule,
  formatPriceFact,
  getRule,
  runRuleValidator,
  validatePriceFactRaw,
} from '../../packages/knowledge/src/index.ts'
import type { RuleContext, RuleEvaluation, RuleValidation } from '../../packages/knowledge/src/index.ts'
import type { Clip, ProjectSpec } from '../../packages/ports/src/index.ts'
import {
  adFacts,
  adSpecOf,
  audioSpecOf,
  authorityFileSha,
  cloneGraph,
  loadFixture,
  must,
} from './helpers.ts'

function applied(ruleId: 'price-tag' | 'subtitle' | 'price-narration' | 'loudness' | 'layer', ctx: RuleContext) {
  const result: RuleEvaluation = evaluateRule(ruleId, ctx)
  assert.equal(result.ok, true, JSON.stringify(result))
  if (!result.ok || result.status !== 'applied') {
    throw new Error(`expected applied, got ${JSON.stringify(result)}`)
  }
  return result
}

function findWrite(result: { writes: Array<{ target: string; field: string; value: unknown }> }, target: string, field: string) {
  return must(
    result.writes.find((write) => write.target === target && write.field === field),
    `write ${target} ${field}`,
  )
}

function subtitleClip(overrides: Partial<Clip> = {}): Clip {
  return {
    id: 'clip-subtitle',
    trackId: 'track-subtitle',
    span: { start: 0, end: 576000 },
    sourceIn: 0,
    role: 'overlay',
    intent: 'editable subtitle layer',
    constraints: ['subtitle-within-frame', 'price-in-subtitle'],
    references: [],
    transforms: { fontPx: 42, bottomPx: 64 },
    locked: false,
    ...overrides,
  }
}

test('rules: 五条规则具备 id/version/来源定位/适用条件/读写字段/决策/替代项/验证器', () => {
  for (const rule of RULES) {
    assert.ok(rule.id.length > 0)
    assert.equal(rule.version, '1.0.0')
    assert.equal(rule.source.document, 'docs/implementation/mixstudio-r3/L3.md')
    assert.equal(rule.source.revision, AUTHORITY_REVISION)
    assert.equal(rule.source.sha256, authorityFileSha('L3.md'))
    assert.equal(rule.source.verified, true)
    assert.ok(rule.source.section.length > 0)
    assert.ok(rule.applicableWhen.length > 0)
    assert.ok(rule.reads.length > 0)
    assert.ok(rule.writes.length > 0)
    assert.equal(rule.decision.kind, 'deterministic')
    assert.ok(rule.alternatives.length > 0)
    assert.ok(rule.alternatives.every((alt) => alt.id && alt.action && alt.description))
    assert.ok(rule.validator.id.length > 0)
    assert.equal(rule.validator.version, '1.0.0')
    assert.equal(rule.validator.blocking, true)
    assert.ok(rule.validator.checks.length > 0)
    assert.equal(rule.verified, true)
    assert.ok(Array.isArray(rule.thresholds))
    assert.ok(
      rule.thresholds.every(
        (threshold) => threshold.provenance === 'local-candidate' && threshold.verified === false,
      ),
    )
    assert.equal(computeRuleDigest(rule), rule.digest)
  }
  const byId = new Map(RULES.map((rule) => [rule.id, rule]))
  const loudnessThresholds = must(byId.get('loudness'), 'loudness').thresholds.map(
    (threshold) => threshold.id,
  )
  assert.ok(loudnessThresholds.includes('loudness.integratedLufsTarget'))
  assert.ok(loudnessThresholds.includes('loudness.truePeakCeiling'))
  assert.ok(loudnessThresholds.includes('loudness.musicDuckGain'))
  assert.equal(must(byId.get('price-tag'), 'price-tag').thresholds.length, 0)
  assert.equal(must(byId.get('subtitle'), 'subtitle').thresholds.length, 0)
  assert.equal(must(byId.get('layer'), 'layer').thresholds.length, 0)
  assert.ok(LOCAL_CANDIDATE_THRESHOLDS.length > 0)
  for (const candidate of LOCAL_CANDIDATE_THRESHOLDS) {
    assert.equal(candidate.provenance, 'local-candidate')
    assert.equal(candidate.verified, false)
    assert.ok(candidate.note.length > 0)
  }
  assert.ok(must(byId.get('price-tag'), 'price-tag').reads.includes('product.price'))
  assert.ok(must(byId.get('price-tag'), 'price-tag').writes.some((field) => field.includes('priceText')))
  assert.ok(must(byId.get('price-narration'), 'price-narration').alternatives.some((alt) => alt.id === 'compress-script'))
  assert.ok(must(byId.get('price-narration'), 'price-narration').alternatives.some((alt) => alt.id === 're-voice'))
  assert.ok(must(byId.get('price-tag'), 'price-tag').alternatives.some((alt) => alt.id === 'manual-mask'))
  assert.ok(must(byId.get('price-tag'), 'price-tag').alternatives.some((alt) => alt.id === 'partial-regenerate'))
  assert.ok(must(byId.get('layer'), 'layer').alternatives.some((alt) => alt.id === 'replace-overlay'))
  assert.ok(must(byId.get('layer'), 'layer').alternatives.some((alt) => alt.id === 'new-track'))

  const unknown = getRule('does-not-exist')
  assert.equal(unknown.ok, false)
  if (!unknown.ok) assert.equal(unknown.error.code, 'UNKNOWN_RULE')
  const wrongVersion = getRule('price-tag', '9.9.9')
  assert.equal(wrongVersion.ok, false)
  if (!wrongVersion.ok) assert.equal(wrongVersion.error.code, 'RULE_VERSION_MISMATCH')
  assert.equal(AUTHORITY_DOCS.l3.sha256, authorityFileSha('L3.md'))
})

test('rules: 价格事实使用 currency + minorUnits，确定性排版且拒绝非法金额', () => {
  const cny = formatPriceFact({ kind: 'price', currency: 'CNY', minorUnits: 9900 })
  assert.equal(cny.ok, true)
  if (cny.ok) {
    assert.equal(cny.value.text, '¥99.00')
    assert.equal(cny.value.spokenText, '99元')
  }
  const cnyCents = formatPriceFact({ kind: 'price', currency: 'CNY', minorUnits: 19950 })
  assert.equal(cnyCents.ok, true)
  if (cnyCents.ok) {
    assert.equal(cnyCents.value.text, '¥199.50')
    assert.equal(cnyCents.value.spokenText, '199元50分')
  }
  const usd = formatPriceFact({ kind: 'price', currency: 'USD', minorUnits: 123456 })
  assert.equal(usd.ok, true)
  if (usd.ok) {
    assert.equal(usd.value.text, '$1,234.56')
    assert.equal(usd.value.spokenText, 'USD 1234.56')
  }
  const jpy = formatPriceFact({ kind: 'price', currency: 'JPY', minorUnits: 9900 })
  assert.equal(jpy.ok, true)
  if (jpy.ok) {
    assert.equal(jpy.value.text, '¥9,900')
    assert.equal(jpy.value.spokenText, '9900日元')
  }

  const negative = formatPriceFact({ kind: 'price', currency: 'CNY', minorUnits: -1 })
  assert.equal(negative.ok, false)
  if (!negative.ok) assert.equal(negative.error.code, 'INVALID_PRICE_FACT')
  const lowercase = formatPriceFact({ kind: 'price', currency: 'cny', minorUnits: 9900 })
  assert.equal(lowercase.ok, false)
  if (!lowercase.ok) assert.equal(lowercase.error.code, 'INVALID_PRICE_FACT')
  const fractional = formatPriceFact({ kind: 'price', currency: 'CNY', minorUnits: 99.5 })
  assert.equal(fractional.ok, false)
  const unsafe = formatPriceFact({ kind: 'price', currency: 'CNY', minorUnits: 9007199254740992 })
  assert.equal(unsafe.ok, false)

  const rawOk = validatePriceFactRaw('{"kind":"price","currency":"CNY","minorUnits":9900}')
  assert.equal(rawOk.ok, true)
  if (rawOk.ok) assert.equal(rawOk.value.minorUnits, 9900)
  const rawFloat = validatePriceFactRaw('{"kind":"price","currency":"CNY","minorUnits":9900.0}')
  assert.equal(rawFloat.ok, false)
  if (!rawFloat.ok) {
    assert.equal(rawFloat.error.code, 'INVALID_SCHEMA')
    assert.ok((rawFloat.error.detail ?? '').includes('not-safe-integer'))
  }
  const rawUnsafe = validatePriceFactRaw('{"kind":"price","currency":"CNY","minorUnits":9007199254740992}')
  assert.equal(rawUnsafe.ok, false)
  const rawBadCurrency = validatePriceFactRaw('{"kind":"price","currency":"cny","minorUnits":9900}')
  assert.equal(rawBadCurrency.ok, false)
})

test('rules: 价签规则按链接/条件定位目标，应用条件与选区限制', () => {
  const fixture = loadFixture('ad-umbrella-12s')
  const spec = adSpecOf(fixture)
  const graph = cloneGraph(fixture)
  const ctx: RuleContext = { spec, facts: adFacts(12900), clips: graph.clips, links: graph.links }
  const first = applied('price-tag', ctx)
  const second = applied('price-tag', ctx)
  assert.deepEqual(first, second)
  const priceTagRule = must(
    RULES.find((rule) => rule.id === 'price-tag'),
    'price-tag rule',
  )
  assert.deepEqual(first.rule, {
    id: 'price-tag',
    version: '1.0.0',
    digest: priceTagRule.digest,
  })
  const text = findWrite(first, 'clip:clip-price-tag', 'transforms.priceText')
  assert.equal(text.value, '¥129.00')
  assert.equal(findWrite(first, 'clip:clip-price-tag', 'transforms.priceCurrency').value, 'CNY')
  assert.equal(findWrite(first, 'clip:clip-price-tag', 'transforms.priceMinorUnits').value, 12900)
  const layout = findWrite(first, 'clip:clip-price-tag', 'transforms.layout')
  assert.deepEqual(layout.value, { x: 1340, y: 860, width: 273, height: 77 })

  const noTargetCtx: RuleContext = {
    spec: audioSpecOf(loadFixture('audio-only-17s')),
    facts: adFacts(),
    clips: cloneGraph(loadFixture('audio-only-17s')).clips,
    links: [],
  }
  const notApplicable = evaluateRule('price-tag', noTargetCtx)
  assert.equal(notApplicable.ok, true)
  if (notApplicable.ok) {
    assert.equal(notApplicable.status, 'not-applicable')
    if (notApplicable.status === 'not-applicable') assert.ok(notApplicable.unmet.length > 0)
  }

  const noPriceFacts = adFacts()
  delete noPriceFacts['product.price']
  const missing = evaluateRule('price-tag', { ...ctx, facts: noPriceFacts })
  assert.equal(missing.ok, false)
  if (!missing.ok && missing.status === 'missing-data') {
    const hint = must(
      missing.missing.find((item) => item.code === 'MISSING_PRODUCT_PRICE'),
      'MISSING_PRODUCT_PRICE',
    )
    assert.equal(hint.field, 'product.price')
  } else {
    assert.fail(`expected missing-data, got ${JSON.stringify(missing)}`)
  }

  const outsideSelection = evaluateRule('price-tag', { ...ctx, selection: { start: 0, end: 144000 } })
  assert.equal(outsideSelection.ok, true)
  if (outsideSelection.ok) {
    assert.equal(outsideSelection.status, 'not-applicable')
  }

  const softOnly = evaluateRule('price-tag', {
    ...ctx,
    links: graph.links.map((link) => (link.field === 'product.price' ? { ...link, hard: false } : link)),
  })
  assert.equal(softOnly.ok, true)
  if (softOnly.ok && softOnly.status === 'applied') {
    assert.equal(softOnly.writes.length, 0)
    assert.ok(softOnly.reviewHints.length > 0)
  } else {
    assert.fail(`expected applied soft hints, got ${JSON.stringify(softOnly)}`)
  }

  const baked = evaluateRule('price-tag', {
    ...ctx,
    clips: graph.clips.map((clip) =>
      clip.id === 'clip-price-tag' ? { ...clip, transforms: { ...clip.transforms, bakedText: true } } : clip,
    ),
  })
  assert.equal(baked.ok, false)
  if (!baked.ok && baked.status === 'requires-review') {
    const ids = baked.alternatives.map((alt) => alt.id).sort()
    assert.deepEqual(ids, ['manual-mask', 'partial-regenerate'])
    assert.equal(baked.writes.some((write) => write.field === 'transforms.priceText'), false)
  } else {
    assert.fail(`expected requires-review, got ${JSON.stringify(baked)}`)
  }

  const locked = evaluateRule('price-tag', {
    ...ctx,
    clips: graph.clips.map((clip) =>
      clip.id === 'clip-price-tag' ? { ...clip, locked: true } : clip,
    ),
  })
  assert.equal(locked.ok, false)
  if (!locked.ok && locked.status === 'conflict') {
    assert.ok(locked.conflicts.some((conflict) => conflict.scopeToken === 'clip:clip-price-tag'))
  }
})

test('rules: 字幕规则确定性排版、越界替代与烘焙文字提示', () => {
  const fixture = loadFixture('ad-umbrella-12s')
  const spec = adSpecOf(fixture)
  const clips = [subtitleClip()]
  const facts = { ...adFacts(12900), 'subtitle.text': { kind: 'text' as const, text: '限时价 {{product.price}}' } }
  const result = applied('subtitle', { spec, facts, clips, links: [] })
  assert.equal(findWrite(result, 'clip:clip-subtitle', 'transforms.subtitleText').value, '限时价 ¥129.00')
  const layout = findWrite(result, 'clip:clip-subtitle', 'transforms.subtitleLayout').value
  assert.deepEqual(layout, {
    lines: ['限时价 ¥129.00'],
    fontPx: 42,
    maxCharsPerLine: 73,
    maxLines: 19,
    x: 0,
    y: 965,
    width: 286,
    height: 51,
  })

  const noPrice = { 'subtitle.text': { kind: 'text' as const, text: '限时价 {{product.price}}' } }
  const missing = evaluateRule('subtitle', { spec, facts: noPrice, clips, links: [] })
  assert.equal(missing.ok, false)
  if (!missing.ok && missing.status === 'missing-data') {
    assert.ok(missing.missing.some((hint) => hint.code === 'MISSING_PRODUCT_PRICE'))
  }

  const narrowSpec: ProjectSpec = {
    mode: 'audio-visual',
    fps: { numerator: 25, denominator: 1 },
    sampleRate: 48000,
    durationTicks: 576000,
    width: 640,
    height: 360,
  }
  const longText = '这是一段非常非常长的字幕文案用于验证越界与重新断行提示是否显式给出替代方案'.repeat(2)
  const overlong = evaluateRule('subtitle', {
    spec: narrowSpec,
    facts: { ...adFacts(12900), 'subtitle.text': { kind: 'text', text: longText } },
    clips: [subtitleClip({ transforms: { fontPx: 64, bottomPx: 32 } })],
    links: [],
  })
  assert.equal(overlong.ok, false)
  if (!overlong.ok && overlong.status === 'requires-review') {
    const ids = overlong.alternatives.map((alt) => alt.id).sort()
    assert.deepEqual(ids, ['reduce-font', 'split-lines'])
  } else {
    assert.fail(`expected requires-review, got ${JSON.stringify(overlong)}`)
  }

  const baked = evaluateRule('subtitle', {
    spec,
    facts,
    clips: [subtitleClip({ transforms: { fontPx: 42, bottomPx: 64, bakedText: true } })],
    links: [],
  })
  assert.equal(baked.ok, false)
  if (!baked.ok && baked.status === 'requires-review') {
    const ids = baked.alternatives.map((alt) => alt.id).sort()
    assert.deepEqual(ids, ['manual-mask', 'partial-regenerate'])
    assert.equal(baked.writes.some((write) => write.field === 'transforms.subtitleText'), false)
  }

  const locked = evaluateRule('subtitle', {
    spec,
    facts,
    clips: [subtitleClip({ locked: true })],
    links: [],
  })
  assert.equal(locked.ok, false)
  if (!locked.ok && locked.status === 'conflict') {
    assert.ok(locked.conflicts.some((conflict) => conflict.scopeToken === 'clip:clip-subtitle'))
  }

  const noSubtitle = evaluateRule('subtitle', {
    spec,
    facts,
    clips: cloneGraph(fixture).clips,
    links: [],
  })
  assert.equal(noSubtitle.ok, true)
  if (noSubtitle.ok) assert.equal(noSubtitle.status, 'not-applicable')
})

test('rules: 含价旁白走模板+TTS，缺商品名提示，超长只提议不偷偷改总时长', () => {
  const fixture = loadFixture('ad-umbrella-12s')
  const spec = adSpecOf(fixture)
  const graph = cloneGraph(fixture)
  const result = applied('price-narration', {
    spec,
    facts: adFacts(9900, '绯雨晴雨伞'),
    clips: graph.clips,
    links: graph.links,
  })
  assert.equal(
    findWrite(result, 'clip:clip-narration', 'transforms.script').value,
    '绯雨晴雨伞，现在仅需 99元。',
  )
  assert.equal(findWrite(result, 'clip:clip-narration', 'transforms.requiresTts').value, true)
  assert.equal(findWrite(result, 'clip:clip-narration', 'transforms.priceText').value, '¥99.00')

  const missingName = adFacts(9900)
  delete missingName['product.name']
  const missing = evaluateRule('price-narration', {
    spec,
    facts: missingName,
    clips: graph.clips,
    links: graph.links,
  })
  assert.equal(missing.ok, false)
  if (!missing.ok && missing.status === 'missing-data') {
    assert.ok(missing.missing.some((hint) => hint.code === 'MISSING_PRODUCT_NAME'))
  }

  const overlong = evaluateRule('price-narration', {
    spec,
    facts: adFacts(9900, '绯雨晴雨伞'),
    clips: graph.clips,
    links: graph.links,
    speechEstimates: { 'clip-narration': 600000 },
  })
  assert.equal(overlong.ok, false)
  if (!overlong.ok && overlong.status === 'requires-review') {
    const ids = overlong.alternatives.map((alt) => alt.id).sort()
    assert.deepEqual(ids, ['compress-script', 're-voice'])
    assert.equal(
      overlong.writes.some((write) => write.field === 'span' || write.field.includes('span')),
      false,
    )
    assert.equal(overlong.evidence.durationPreserved, true)
  } else {
    assert.fail(`expected requires-review, got ${JSON.stringify(overlong)}`)
  }
})

test('rules: 响度规则按显式目标与容差决策，未提供策略时为本地候选 unknown', () => {
  const fixture = loadFixture('ad-umbrella-12s')
  const spec = adSpecOf(fixture)
  const graph = cloneGraph(fixture)
  const policy = { musicTargetGainDb: -12, ambienceTargetGainDb: -6, toleranceDb: 1 }

  const candidateOnly = evaluateRule('loudness', {
    spec,
    facts: adFacts(),
    clips: graph.clips,
    links: graph.links,
  })
  assert.equal(candidateOnly.ok, false)
  if (!candidateOnly.ok && candidateOnly.status === 'requires-review') {
    assert.equal(candidateOnly.writes.length, 0)
    assert.ok(candidateOnly.alternatives.some((alt) => alt.id === 'manual-mix-adjust'))
    assert.equal(candidateOnly.evidence.thresholdProvenance, 'local-candidate')
    assert.equal(candidateOnly.evidence.verified, false)
  } else {
    assert.fail(`expected requires-review for unverified candidates, got ${JSON.stringify(candidateOnly)}`)
  }

  const compliant = applied('loudness', {
    spec,
    facts: adFacts(),
    clips: graph.clips,
    links: graph.links,
    loudnessPolicy: policy,
  })
  assert.equal(compliant.writes.length, 0)
  assert.equal(compliant.evidence.narrationClipId, 'clip-narration')
  assert.equal(compliant.evidence.thresholdProvenance, 'explicit-policy')

  const loudMusic = graph.clips.map((clip) =>
    clip.id === 'clip-music' ? { ...clip, transforms: { ...clip.transforms, gainDb: -3 } } : clip,
  )
  const ducked = applied('loudness', {
    spec,
    facts: adFacts(),
    clips: loudMusic,
    links: graph.links,
    loudnessPolicy: policy,
  })
  assert.equal(findWrite(ducked, 'clip:clip-music', 'transforms.gainDb').value, -12)
  assert.equal(ducked.writes.some((write) => write.target === 'clip:clip-rain'), false)

  const withinTolerance = graph.clips.map((clip) =>
    clip.id === 'clip-music' ? { ...clip, transforms: { ...clip.transforms, gainDb: -11 } } : clip,
  )
  const tolerated = applied('loudness', {
    spec,
    facts: adFacts(),
    clips: withinTolerance,
    links: graph.links,
    loudnessPolicy: policy,
  })
  assert.equal(tolerated.writes.length, 0)

  const outsideTolerance = graph.clips.map((clip) =>
    clip.id === 'clip-music' ? { ...clip, transforms: { ...clip.transforms, gainDb: -10.5 } } : clip,
  )
  const duckOutside = applied('loudness', {
    spec,
    facts: adFacts(),
    clips: outsideTolerance,
    links: graph.links,
    loudnessPolicy: policy,
  })
  assert.equal(findWrite(duckOutside, 'clip:clip-music', 'transforms.gainDb').value, -12)

  const audioFixture = loadFixture('audio-only-17s')
  const audioGraph = cloneGraph(audioFixture)
  const audioResult = applied('loudness', {
    spec: audioSpecOf(audioFixture),
    facts: {},
    clips: audioGraph.clips,
    links: audioGraph.links,
  })
  assert.equal(audioResult.writes.length, 0)
  assert.equal(audioResult.evidence.narrationClipId, null)

  const pass = runRuleValidator('loudness', {
    metrics: { integratedLufs: -16.5, truePeakDbfs: -1.5 },
    loudnessTarget: { integratedLufs: -16, toleranceLufs: 1 },
    peakCeilingDbfs: -1,
    gains: [
      { clipId: 'clip-narration', gainDb: 0 },
      { clipId: 'clip-music', gainDb: -12, targetGainDb: -12, toleranceDb: 1 },
    ],
    narrationClipId: 'clip-narration',
  })
  assert.equal(pass.status, 'pass')
  const withinGainTolerance = runRuleValidator('loudness', {
    metrics: { integratedLufs: -16, truePeakDbfs: -1.5 },
    loudnessTarget: { integratedLufs: -16, toleranceLufs: 1 },
    peakCeilingDbfs: -1,
    gains: [{ clipId: 'clip-music', gainDb: -12.8, targetGainDb: -12, toleranceDb: 1 }],
    narrationClipId: 'clip-narration',
  })
  assert.equal(withinGainTolerance.status, 'pass')
  const simpleSix = runRuleValidator('loudness', {
    metrics: { integratedLufs: -16, truePeakDbfs: -1.5 },
    loudnessTarget: { integratedLufs: -16, toleranceLufs: 1 },
    peakCeilingDbfs: -1,
    gains: [{ clipId: 'clip-music', gainDb: -6, targetGainDb: -12, toleranceDb: 1 }],
    narrationClipId: 'clip-narration',
  })
  assert.equal(simpleSix.status, 'fail')
  const unknown = runRuleValidator('loudness', { metrics: null })
  assert.equal(unknown.status, 'unknown')
  const noExplicitTargets = runRuleValidator('loudness', {
    metrics: { integratedLufs: -16, truePeakDbfs: -1.5 },
  })
  assert.equal(noExplicitTargets.status, 'unknown')
  const missingBedTarget = runRuleValidator('loudness', {
    metrics: { integratedLufs: -16, truePeakDbfs: -1.5 },
    loudnessTarget: { integratedLufs: -16, toleranceLufs: 1 },
    peakCeilingDbfs: -1,
    gains: [{ clipId: 'clip-music', gainDb: -12 }],
    narrationClipId: 'clip-narration',
  })
  assert.equal(missingBedTarget.status, 'unknown')
  const tooLoud = runRuleValidator('loudness', {
    metrics: { integratedLufs: -12, truePeakDbfs: -1.5 },
    loudnessTarget: { integratedLufs: -16, toleranceLufs: 1 },
    peakCeilingDbfs: -1,
  })
  assert.equal(tooLoud.status, 'fail')
  const clipped = runRuleValidator('loudness', {
    metrics: { integratedLufs: -16, truePeakDbfs: -0.2 },
    loudnessTarget: { integratedLufs: -16, toleranceLufs: 1 },
    peakCeilingDbfs: -1,
  })
  assert.equal(clipped.status, 'fail')
})

test('rules: 图层规则确定性布局、越界/重叠显式替代，纯音频拒绝视觉图层', () => {
  const fixture = loadFixture('ad-umbrella-12s')
  const spec = adSpecOf(fixture)
  const graph = cloneGraph(fixture)
  const baseCtx: RuleContext = {
    spec,
    facts: adFacts(12900),
    clips: graph.clips,
    links: graph.links,
    layerTexts: { 'clip-price-tag': '¥129.00' },
  }
  const placed = applied('layer', baseCtx)
  assert.deepEqual(findWrite(placed, 'clip:clip-price-tag', 'transforms.layout').value, {
    x: 1340,
    y: 860,
    width: 273,
    height: 77,
  })
  assert.equal(placed.evidence.layerCount, 1)

  const nearEdge = applied('layer', {
    ...baseCtx,
    clips: graph.clips.map((clip) =>
      clip.id === 'clip-price-tag' ? { ...clip, transforms: { ...clip.transforms, x: 10, y: 10 } } : clip,
    ),
  })
  assert.deepEqual(findWrite(nearEdge, 'clip:clip-price-tag', 'transforms.layout').value, {
    x: 10,
    y: 10,
    width: 273,
    height: 77,
  })

  const outOfBounds = evaluateRule('layer', {
    ...baseCtx,
    clips: graph.clips.map((clip) =>
      clip.id === 'clip-price-tag' ? { ...clip, transforms: { ...clip.transforms, x: 1900 } } : clip,
    ),
  })
  assert.equal(outOfBounds.ok, false)
  if (!outOfBounds.ok && outOfBounds.status === 'requires-review') {
    const ids = outOfBounds.alternatives.map((alt) => alt.id).sort()
    assert.deepEqual(ids, ['clamp-safe-area', 'reduce-font'])
  } else {
    assert.fail(`expected requires-review, got ${JSON.stringify(outOfBounds)}`)
  }

  const overlappingSubtitle = subtitleClip({
    id: 'clip-subtitle',
    constraints: ['subtitle-within-frame'],
    transforms: {
      fontPx: 64,
      bottomPx: 64,
      subtitleLayout: {
        lines: ['特价'],
        fontPx: 64,
        maxCharsPerLine: 44,
        maxLines: 2,
        x: 1300,
        y: 803,
        width: 300,
        height: 77,
      },
    },
  })
  const overlap = evaluateRule('layer', {
    ...baseCtx,
    clips: [...graph.clips, overlappingSubtitle],
  })
  assert.equal(overlap.ok, false)
  if (!overlap.ok && overlap.status === 'requires-review') {
    const ids = overlap.alternatives.map((alt) => alt.id).sort()
    assert.deepEqual(ids, ['new-track', 'replace-overlay'])
    assert.ok(overlap.hints.some((hint) => hint.includes('overlap') || hint.includes('重叠')))
  } else {
    assert.fail(`expected requires-review, got ${JSON.stringify(overlap)}`)
  }

  const locked = evaluateRule('layer', {
    ...baseCtx,
    clips: graph.clips.map((clip) =>
      clip.id === 'clip-price-tag' ? { ...clip, locked: true } : clip,
    ),
  })
  assert.equal(locked.ok, false)
  if (!locked.ok && locked.status === 'conflict') {
    assert.ok(locked.conflicts.some((conflict) => conflict.scopeToken === 'clip:clip-price-tag'))
  }

  const audioFixture = loadFixture('audio-only-17s')
  const visualInAudio = evaluateRule('layer', {
    spec: audioSpecOf(audioFixture),
    facts: {},
    clips: [...cloneGraph(audioFixture).clips, subtitleClip()],
    links: [],
  })
  assert.equal(invalidResult(visualInAudio), 'VISUAL_CLIP_IN_AUDIO_PROJECT')

  const noOverlay = evaluateRule('layer', {
    spec,
    facts: adFacts(),
    clips: graph.clips.filter((clip) => clip.role !== 'overlay'),
    links: graph.links,
  })
  assert.equal(noOverlay.ok, true)
  if (noOverlay.ok) assert.equal(noOverlay.status, 'not-applicable')

  const layerPass = runRuleValidator('layer', {
    spec,
    layer: { clipId: 'clip-price-tag', role: 'overlay', trackId: 'track-overlay', rect: { x: 1340, y: 860, width: 273, height: 77 } },
    otherLayers: [],
  })
  assert.equal(layerPass.status, 'pass')
  const layerNearEdge = runRuleValidator('layer', {
    spec,
    layer: { clipId: 'clip-price-tag', role: 'overlay', trackId: 'track-overlay', rect: { x: 10, y: 10, width: 273, height: 77 } },
    otherLayers: [],
  })
  assert.equal(layerNearEdge.status, 'pass')
  const layerUnknown = runRuleValidator('layer', { spec, layer: null })
  assert.equal(layerUnknown.status, 'unknown')
  const layerOut = runRuleValidator('layer', {
    spec,
    layer: { clipId: 'clip-price-tag', role: 'overlay', trackId: 'track-overlay', rect: { x: 1900, y: 860, width: 273, height: 77 } },
  })
  assert.equal(layerOut.status, 'fail')
  const layerOverlap = runRuleValidator('layer', {
    spec,
    layer: { clipId: 'clip-price-tag', role: 'overlay', trackId: 'track-overlay', rect: { x: 1340, y: 860, width: 273, height: 77 } },
    otherLayers: [
      { clipId: 'clip-subtitle', role: 'overlay', trackId: 'track-subtitle', rect: { x: 1300, y: 850, width: 300, height: 80 } },
    ],
  })
  assert.equal(layerOverlap.status, 'fail')
})

function invalidResult(result: RuleEvaluation): string | null {
  if (!result.ok && result.status === 'invalid') {
    return result.errors[0]?.code ?? null
  }
  return null
}

test('rules: 验证器区分 pass/fail/unknown，阻断项 unknown 不能通过', () => {
  const price = { kind: 'price' as const, currency: 'CNY', minorUnits: 9900 }
  const tagPass = runRuleValidator('price-tag', { fact: price, renderedText: '¥99.00' })
  assert.equal(tagPass.status, 'pass')
  const tagFail = runRuleValidator('price-tag', { fact: price, renderedText: '¥129.00' })
  assert.equal(tagFail.status, 'fail')
  const tagUnknown = runRuleValidator('price-tag', { fact: price, renderedText: null })
  assert.equal(tagUnknown.status, 'unknown')

  const speech = { kind: 'speech-price-evidence' as const, currency: 'CNY', minorUnits: 9900, confidence: 'verified' as const }
  const narrationPass = runRuleValidator('price-narration', {
    fact: price,
    renderedText: '现在仅需 99元。',
    speechEvidence: speech,
  })
  assert.equal(narrationPass.status, 'pass')
  const narrationUnknown = runRuleValidator('price-narration', {
    fact: price,
    renderedText: '现在仅需 99元。',
    speechEvidence: null,
  })
  assert.equal(narrationUnknown.status, 'unknown')
  const narrationUncertain = runRuleValidator('price-narration', {
    fact: price,
    renderedText: '现在仅需 99元。',
    speechEvidence: { ...speech, confidence: 'uncertain' },
  })
  assert.equal(narrationUncertain.status, 'unknown')
  const narrationMismatch = runRuleValidator('price-narration', {
    fact: price,
    renderedText: '现在仅需 99元。',
    speechEvidence: { ...speech, minorUnits: 12900 },
  })
  assert.equal(narrationMismatch.status, 'fail')

  const spec = adSpecOf(loadFixture('ad-umbrella-12s'))
  const subtitlePass = runRuleValidator('subtitle', {
    spec,
    subtitle: {
      lines: ['限时价 ¥99.00'],
      fontPx: 42,
      maxCharsPerLine: 73,
      maxLines: 19,
      x: 0,
      y: 965,
      width: 286,
      height: 51,
    },
  })
  assert.equal(subtitlePass.status, 'pass')
  const subtitleThreeLines = runRuleValidator('subtitle', {
    spec,
    subtitle: {
      lines: ['一', '二', '三'],
      fontPx: 42,
      maxCharsPerLine: 73,
      maxLines: 19,
      x: 0,
      y: 863,
      width: 26,
      height: 153,
    },
  })
  assert.equal(subtitleThreeLines.status, 'pass')
  const subtitleUnknown = runRuleValidator('subtitle', { spec, subtitle: null })
  assert.equal(subtitleUnknown.status, 'unknown')
  const subtitleFail = runRuleValidator('subtitle', {
    spec,
    subtitle: {
      lines: ['一', '二', '三'],
      fontPx: 42,
      maxCharsPerLine: 73,
      maxLines: 19,
      x: 0,
      y: 1000,
      width: 26,
      height: 153,
    },
  })
  assert.equal(subtitleFail.status, 'fail')

  const all: RuleValidation[] = [tagPass, narrationUnknown, subtitleUnknown]
  const summary = aggregateValidations(all)
  assert.equal(summary.status, 'unknown')
  assert.equal(summary.blocksDelivery, true)
  assert.equal(summary.unknowns.length, 2)
  const failed = aggregateValidations([tagPass, tagFail, narrationUnknown])
  assert.equal(failed.status, 'fail')
  assert.equal(failed.blocksDelivery, true)
  const clean = aggregateValidations([tagPass, subtitlePass, narrationPass])
  assert.equal(clean.status, 'pass')
  assert.equal(clean.blocksDelivery, false)
  const empty = aggregateValidations([])
  assert.notEqual(empty.status, 'pass')
  assert.equal(empty.blocksDelivery, true)
})
