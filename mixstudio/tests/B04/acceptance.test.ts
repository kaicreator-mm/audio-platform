import assert from 'node:assert/strict'
import test from 'node:test'
import {
  AUTHORITY_DOCS,
  AUTHORITY_REVISION,
  RECIPES,
  RULES,
  TEMPLATES,
  activateRecipe,
  aggregateValidations,
  computeRecipeDigest,
  computeRuleDigest,
  evaluateRule,
  getCapability,
  getRecipe,
  getRule,
  getTemplate,
  planPriceImpact,
  runRuleValidator,
  validatePlanForTemplate,
  validateTemplateInput,
  verifyRecipe,
} from '../../packages/knowledge/src/index.ts'
import {
  adContext,
  adFacts,
  adSpecOf,
  authorityFileSha,
  cloneGraph,
  loadFixture,
  must,
} from './helpers.ts'

test('B04 acceptance: 规则版本可追溯 (id/version/来源定位/摘要绑定冻结权威)', () => {
  assert.equal(AUTHORITY_REVISION, 'f96a607f3a31aaacf52c0cefb3df8a34b457167f')
  assert.equal(RULES.length, 5)
  const ids = RULES.map((rule) => rule.id).sort()
  assert.deepEqual(ids, ['layer', 'loudness', 'price-narration', 'price-tag', 'subtitle'])
  for (const rule of RULES) {
    assert.ok(rule.version.length > 0)
    assert.ok(rule.source.document.endsWith('docs/implementation/mixstudio-r3/L3.md'))
    assert.ok(rule.source.section.length > 0)
    assert.ok(rule.source.anchor.length > 0)
    assert.equal(rule.source.revision, AUTHORITY_REVISION)
    assert.equal(rule.source.verified, true)
    assert.equal(rule.source.sha256, authorityFileSha('L3.md'))
    assert.equal(computeRuleDigest(rule), rule.digest)
    assert.match(rule.digest, /^[a-f0-9]{64}$/u)
    assert.ok(rule.reads.length > 0)
    assert.ok(rule.writes.length > 0)
    assert.equal(rule.decision.kind, 'deterministic')
    assert.ok(rule.alternatives.length > 0)
    assert.ok(rule.validator.id.length > 0)
    const resolved = getRule(rule.id, rule.version)
    assert.equal(resolved.ok, true)
    if (resolved.ok) assert.deepEqual(resolved.value, rule)
  }
  assert.equal(AUTHORITY_DOCS.l3.sha256, authorityFileSha('L3.md'))
  assert.equal(AUTHORITY_DOCS.tasks.sha256, authorityFileSha('TASKS.md'))
  assert.equal(AUTHORITY_DOCS.prd.sha256, authorityFileSha('PRD-L1.md'))
  assert.equal(AUTHORITY_DOCS.l2.sha256, authorityFileSha('L2.md'))
  assert.equal(AUTHORITY_DOCS.handoff.sha256, authorityFileSha('HANDOFF.md'))
  assert.equal(AUTHORITY_DOCS.l3.path, 'docs/implementation/mixstudio-r3/L3.md')
})

test('B04 acceptance: 缺资料显式提示，不默认不伪造', () => {
  const fixture = loadFixture('ad-umbrella-12s')
  const spec = adSpecOf(fixture)
  const ad = getTemplate('mixstudio.template.ad', '1.0.0')
  assert.equal(ad.ok, true)
  if (!ad.ok) return
  const facts = adFacts()
  delete facts['product.price']
  const validation = validateTemplateInput(ad.value, { spec, facts })
  assert.equal(validation.ok, false)
  assert.equal(validation.errors.length, 0)
  const priceHint = must(
    validation.missing.find((hint) => hint.code === 'MISSING_PRODUCT_PRICE'),
    'MISSING_PRODUCT_PRICE hint',
  )
  assert.equal(priceHint.field, 'product.price')
  assert.equal(priceHint.kind, 'fact')
  assert.ok(priceHint.message.length > 0)
  assert.ok(priceHint.recovery.length > 0)
  assert.equal(Object.hasOwn(validation.resolvedFields, 'product.price'), false)

  const graph = cloneGraph(fixture)
  const facts2 = adFacts()
  delete facts2['product.name']
  const impact = planPriceImpact({
    projectId: fixture.project.id,
    expectedRev: fixture.project.rev,
    spec,
    facts: facts2,
    clips: graph.clips,
    links: graph.links,
    tasks: graph.tasks,
    change: { field: 'product.price', value: { kind: 'price', currency: 'CNY', minorUnits: 9900 } },
    context: adContext(),
  })
  assert.equal(impact.ok, false)
  assert.equal(impact.status, 'missing-data')
  assert.equal(impact.applied, false)
  assert.equal(impact.diff.changes.length, 0)
  const nameHint = must(
    impact.missing.find((hint) => hint.code === 'MISSING_PRODUCT_NAME'),
    'MISSING_PRODUCT_NAME hint',
  )
  assert.equal(nameHint.field, 'product.name')
  assert.ok(nameHint.recovery.length > 0)
})

test('B04 acceptance: 未核实配方不能激活，显式核实后才可激活且改动即失效', () => {
  assert.equal(RECIPES.length, 3)
  const recipe = must(
    RECIPES.find((item) => item.definitionId === 'mixstudio.template.ad'),
    'ad recipe',
  )
  assert.equal(recipe.status, 'draft')
  assert.equal(recipe.verification, null)
  assert.equal(computeRecipeDigest(recipe), recipe.digest)
  const resolved = getRecipe(recipe.recipeId, recipe.version)
  assert.equal(resolved.ok, true)
  const denied = activateRecipe(recipe)
  assert.equal(denied.ok, false)
  if (!denied.ok) assert.equal(denied.error.code, 'RECIPE_UNVERIFIED')

  const verified = verifyRecipe(recipe, {
    verifier: 'independent-reviewer',
    verifiedAt: '2027-01-02T15:00:00Z',
    evidenceRefs: ['evidence:b04:verification:1'],
  })
  assert.equal(verified.ok, true)
  if (!verified.ok) return
  assert.equal(verified.value.status, 'verified')
  assert.ok(verified.value.verification)
  const active = activateRecipe(verified.value)
  assert.equal(active.ok, true)
  if (active.ok) assert.equal(active.value.status, 'active')

  const tampered = { ...verified.value, title: 'tampered title' }
  const rejected = activateRecipe(tampered)
  assert.equal(rejected.ok, false)
  if (!rejected.ok) assert.equal(rejected.error.code, 'RECIPE_TAMPERED')
})

test('B04 acceptance: 未知能力失败关闭，样片不能冒充成功', () => {
  const fixture = loadFixture('ad-umbrella-12s')
  const spec = adSpecOf(fixture)
  const ad = getTemplate('mixstudio.template.ad', '1.0.0')
  assert.equal(ad.ok, true)
  if (!ad.ok) return
  assert.equal(TEMPLATES.length, 3)

  const graph = cloneGraph(fixture)
  const badPlan = structuredClone(fixture.plan)
  const firstTask = must(badPlan.tasks[0], 'first task')
  firstTask.capabilityId = 'video.teleport'
  const planCheck = validatePlanForTemplate(ad.value, badPlan)
  assert.equal(planCheck.ok, false)
  assert.ok(planCheck.errors.some((error) => error.code === 'UNKNOWN_CAPABILITY'))
  const capability = getCapability('video.teleport')
  assert.equal(capability.ok, false)
  if (!capability.ok) assert.equal(capability.error.code, 'UNKNOWN_CAPABILITY')

  const factsA = adFacts(12900, '绯雨晴雨伞')
  const ctxA = { spec, facts: factsA, clips: graph.clips, links: graph.links }
  const tagA = evaluateRule('price-tag', ctxA)
  assert.equal(tagA.ok, true)
  if (!tagA.ok || tagA.status !== 'applied') return
  const textA = must(
    tagA.writes.find((write) => write.target === 'clip:clip-price-tag' && write.field === 'transforms.priceText'),
    'priceText write A',
  )
  assert.equal(textA.value, '¥129.00')

  const factsB = adFacts(19900, '云山咖啡杯')
  const ctxB = { spec, facts: factsB, clips: graph.clips, links: graph.links }
  const tagB = evaluateRule('price-tag', ctxB)
  assert.equal(tagB.ok, true)
  if (!tagB.ok || tagB.status !== 'applied') return
  const textB = must(
    tagB.writes.find((write) => write.target === 'clip:clip-price-tag' && write.field === 'transforms.priceText'),
    'priceText write B',
  )
  assert.equal(textB.value, '¥199.00')
  const narrationB = evaluateRule('price-narration', ctxB)
  assert.equal(narrationB.ok, true)
  if (narrationB.ok && narrationB.status === 'applied') {
    const script = must(
      narrationB.writes.find((write) => write.field === 'transforms.script'),
      'script write',
    )
    assert.equal(script.value, '云山咖啡杯，现在仅需 199元。')
  }

  const priceFact = { kind: 'price' as const, currency: 'CNY', minorUnits: 9900 }
  const passTag = runRuleValidator('price-tag', { fact: priceFact, renderedText: '¥99.00' })
  assert.equal(passTag.status, 'pass')
  assert.equal(passTag.validator.blocking, true)
  const unknownNarration = runRuleValidator('price-narration', {
    fact: priceFact,
    renderedText: '现在仅需 99元。',
    speechEvidence: null,
  })
  assert.equal(unknownNarration.status, 'unknown')
  const summary = aggregateValidations([passTag, unknownNarration])
  assert.equal(summary.status, 'unknown')
  assert.equal(summary.blocksDelivery, true)
})
