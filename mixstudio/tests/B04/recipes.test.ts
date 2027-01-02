import assert from 'node:assert/strict'
import test from 'node:test'
import {
  CAPABILITIES,
  KNOWN_CHECKS,
  RECIPES,
  RULES,
  activateRecipe,
  computeCapabilityDigest,
  computeRecipeDigest,
  computeRuleDigest,
  defineRecipe,
  getRecipe,
  getTemplate,
  resolveRecipeActions,
  verifyRecipe,
} from '../../packages/knowledge/src/index.ts'
import type {
  CapabilityDescriptor,
  RecipeDefinition,
  RecipeStep,
  RuleDefinition,
} from '../../packages/knowledge/src/index.ts'
import { must } from './helpers.ts'

const VERIFY_INPUT = {
  verifier: 'independent-reviewer',
  verifiedAt: '2027-01-02T15:00:00Z',
  evidenceRefs: ['evidence:b04:recipe:1'],
}

function adRecipe(): RecipeDefinition {
  return must(
    RECIPES.find((recipe) => recipe.definitionId === 'mixstudio.template.ad'),
    'ad recipe',
  )
}

function withDigest<T extends { digest?: string }>(value: T, compute: (draft: Omit<T, 'digest'>) => string): T {
  const { digest: _digest, ...rest } = value
  void _digest
  const draft = rest as Omit<T, 'digest'>
  return { ...draft, digest: compute(draft) } as T
}

test('recipes: 三套内置配方为未核实草稿，仅引用版本化动作并绑定摘要', () => {
  assert.equal(RECIPES.length, 3)
  assert.deepEqual(
    RECIPES.map((recipe) => recipe.recipeId).sort(),
    ['recipe.ad-standard', 'recipe.adaptation-standard', 'recipe.audio-only-standard'],
  )
  for (const recipe of RECIPES) {
    assert.equal(recipe.version, '1.0.0')
    assert.equal(recipe.status, 'draft')
    assert.equal(recipe.verification, null)
    assert.ok(recipe.steps.length > 0)
    assert.equal(computeRecipeDigest(recipe), recipe.digest)
    for (const step of recipe.steps) {
      assert.ok(step.action.version.length > 0)
      assert.match(step.action.digest, /^[a-f0-9]{64}$/u)
      const resolution = resolveRecipeActions(recipe)
      assert.equal(resolution.ok, true, JSON.stringify(resolution))
    }
  }
  const audioRecipe = must(
    RECIPES.find((item) => item.recipeId === 'recipe.audio-only-standard'),
    'audio recipe',
  )
  assert.equal(
    audioRecipe.steps.some((step) => step.action.kind === 'capability' && step.action.id === 'audio.tts'),
    false,
  )
  const audioTemplate = getTemplate('mixstudio.template.audio-only', '1.0.0')
  assert.equal(audioTemplate.ok, true)
  if (audioTemplate.ok) {
    assert.equal(audioTemplate.value.allowedCapabilities.includes('audio.tts'), false)
  }

  const recipe = adRecipe()
  assert.equal(
    recipe.steps.some((step) => step.action.kind === 'rule' && step.action.id === 'price-tag'),
    true,
  )
  assert.equal(
    recipe.steps.some((step) => step.action.kind === 'capability' && step.action.id === 'video.shot'),
    true,
  )
  const resolved = resolveRecipeActions(recipe)
  assert.equal(resolved.ok, true)
  if (resolved.ok) {
    assert.ok(resolved.value.rules.some((rule) => rule.id === 'price-tag'))
    assert.ok(resolved.value.capabilities.some((capability) => capability.capabilityId === 'video.shot'))
    assert.ok(resolved.value.checks.includes('price-consistency'))
  }

  const unknown = getRecipe('recipe.nope', '1.0.0')
  assert.equal(unknown.ok, false)
  if (!unknown.ok) assert.equal(unknown.error.code, 'RECIPE_UNKNOWN')
  const wrongVersion = getRecipe(recipe.recipeId, '9.9.9')
  assert.equal(wrongVersion.ok, false)
  if (!wrongVersion.ok) assert.equal(wrongVersion.error.code, 'RECIPE_VERSION_MISMATCH')
})

test('recipes: 未核实配方不能激活，显式核实并留证后可激活', () => {
  const recipe = adRecipe()
  const denied = activateRecipe(recipe)
  assert.equal(denied.ok, false)
  if (!denied.ok) assert.equal(denied.error.code, 'RECIPE_UNVERIFIED')

  const emptyVerifier = verifyRecipe(recipe, { ...VERIFY_INPUT, verifier: '' })
  assert.equal(emptyVerifier.ok, false)
  if (!emptyVerifier.ok) assert.equal(emptyVerifier.error.code, 'INVALID_VERIFICATION')
  const noEvidence = verifyRecipe(recipe, { ...VERIFY_INPUT, evidenceRefs: [] })
  assert.equal(noEvidence.ok, false)
  if (!noEvidence.ok) assert.equal(noEvidence.error.code, 'INVALID_VERIFICATION')
  const emptyTime = verifyRecipe(recipe, { ...VERIFY_INPUT, verifiedAt: '' })
  assert.equal(emptyTime.ok, false)
  if (!emptyTime.ok) assert.equal(emptyTime.error.code, 'INVALID_VERIFICATION')

  const verified = verifyRecipe(recipe, VERIFY_INPUT)
  assert.equal(verified.ok, true, JSON.stringify(verified))
  if (!verified.ok) return
  assert.equal(verified.value.status, 'verified')
  assert.equal(verified.value.verification?.verifier, VERIFY_INPUT.verifier)
  assert.deepEqual(verified.value.verification?.evidenceRefs, VERIFY_INPUT.evidenceRefs)
  assert.equal(verified.value.verification?.recipeDigest, computeRecipeDigest(verified.value))

  const active = activateRecipe(verified.value)
  assert.equal(active.ok, true)
  if (active.ok) {
    assert.equal(active.value.status, 'active')
    assert.deepEqual(active.value.verification, verified.value.verification)
  }
})

test('recipes: 核实后篡改任一内容即失效 (RECIPE_TAMPERED)', () => {
  const verified = verifyRecipe(adRecipe(), VERIFY_INPUT)
  assert.equal(verified.ok, true)
  if (!verified.ok) return
  const tamperedTitle: RecipeDefinition = { ...verified.value, title: `${verified.value.title} (mutated)` }
  const titleResult = activateRecipe(tamperedTitle)
  assert.equal(titleResult.ok, false)
  if (!titleResult.ok) assert.equal(titleResult.error.code, 'RECIPE_TAMPERED')

  const extraStep: RecipeStep = {
    id: 'step-extra',
    phase: 'validate',
    action: {
      kind: 'rule',
      id: 'price-tag',
      version: '1.0.0',
      digest: must(RULES.find((rule) => rule.id === 'price-tag'), 'rule').digest,
    },
  }
  const tamperedSteps: RecipeDefinition = { ...verified.value, steps: [...verified.value.steps, extraStep] }
  const stepResult = activateRecipe(tamperedSteps)
  assert.equal(stepResult.ok, false)
  if (!stepResult.ok) assert.equal(stepResult.error.code, 'RECIPE_TAMPERED')
})

test('recipes: 定义配方校验模板、未知动作、摘要不符与重复步骤', () => {
  const base = adRecipe()
  const input = {
    recipeId: 'recipe.ad-copy',
    version: '1.0.0',
    definitionId: 'mixstudio.template.ad',
    title: 'Ad copy recipe',
    steps: structuredClone(base.steps),
  }
  const defined = defineRecipe(input)
  assert.equal(defined.ok, true, JSON.stringify(defined))
  if (defined.ok) {
    assert.equal(defined.value.status, 'draft')
    assert.equal(defined.value.verification, null)
    assert.equal(computeRecipeDigest(defined.value), defined.value.digest)
  }

  const unknownTemplate = defineRecipe({ ...input, recipeId: 'recipe.nope', definitionId: 'mixstudio.template.nope' })
  assert.equal(unknownTemplate.ok, false)
  if (!unknownTemplate.ok) assert.equal(unknownTemplate.error.code, 'UNKNOWN_TEMPLATE')

  const unknownActionStep: RecipeStep = {
    id: 'step-unknown',
    phase: 'produce',
    action: { kind: 'capability', id: 'video.teleport', version: '1.0.0', digest: '0'.repeat(64) },
  }
  const unknownAction = defineRecipe({ ...input, recipeId: 'recipe.bad-action', steps: [unknownActionStep] })
  assert.equal(unknownAction.ok, false)
  if (!unknownAction.ok) assert.equal(unknownAction.error.code, 'UNKNOWN_ACTION')

  const badDigestStep: RecipeStep = {
    id: 'step-bad-digest',
    phase: 'decide',
    action: {
      kind: 'rule',
      id: 'price-tag',
      version: '1.0.0',
      digest: 'f'.repeat(64),
    },
  }
  const badDigest = defineRecipe({ ...input, recipeId: 'recipe.bad-digest', steps: [badDigestStep] })
  assert.equal(badDigest.ok, false)
  if (!badDigest.ok) assert.equal(badDigest.error.code, 'ACTION_DIGEST_MISMATCH')

  const unknownCheckStep: RecipeStep = {
    id: 'step-unknown-check',
    phase: 'validate',
    action: { kind: 'check', id: 'made-up-check', version: '1.0.0', digest: '0'.repeat(64) },
  }
  const unknownCheck = defineRecipe({ ...input, recipeId: 'recipe.bad-check', steps: [unknownCheckStep] })
  assert.equal(unknownCheck.ok, false)
  if (!unknownCheck.ok) assert.equal(unknownCheck.error.code, 'UNKNOWN_CHECK')

  const firstStep = must(base.steps[0], 'first step')
  const duplicated = defineRecipe({ ...input, recipeId: 'recipe.dup', steps: [firstStep, firstStep] })
  assert.equal(duplicated.ok, false)
  if (!duplicated.ok) assert.equal(duplicated.error.code, 'INVALID_RECIPE')

  assert.equal(KNOWN_CHECKS.length > 0, true)
  assert.equal(firstStep.id.length > 0, true)
})

test('recipes: 引用未核实规则或能力时核实/激活失败关闭', () => {
  const base = adRecipe()

  const unverifiedRule: RuleDefinition = withDigest(
    { ...must(RULES.find((rule) => rule.id === 'price-tag'), 'price-tag'), verified: false },
    computeRuleDigest,
  )
  const ruleDraft = {
    ...base,
    steps: base.steps.map((step) =>
      step.action.kind === 'rule' && step.action.id === 'price-tag'
        ? { ...step, action: { ...step.action, digest: unverifiedRule.digest } }
        : step,
    ),
  }
  const ruleRecipe = withDigest(ruleDraft, computeRecipeDigest)
  const rules = RULES.map((rule) => (rule.id === 'price-tag' ? unverifiedRule : rule))
  const ruleResult = verifyRecipe(ruleRecipe, VERIFY_INPUT, { rules })
  assert.equal(ruleResult.ok, false)
  if (!ruleResult.ok) assert.equal(ruleResult.error.code, 'RULE_UNVERIFIED')

  const unverifiedShot: CapabilityDescriptor = withDigest(
    { ...must(CAPABILITIES.find((capability) => capability.capabilityId === 'video.shot'), 'video.shot'), verified: false },
    computeCapabilityDigest,
  )
  const capDraft = {
    ...base,
    steps: base.steps.map((step) =>
      step.action.kind === 'capability' && step.action.id === 'video.shot'
        ? { ...step, action: { ...step.action, digest: unverifiedShot.digest } }
        : step,
    ),
  }
  const capRecipe = withDigest(capDraft, computeRecipeDigest)
  const capabilities = CAPABILITIES.map((capability) =>
    capability.capabilityId === 'video.shot' ? unverifiedShot : capability,
  )
  const capResult = verifyRecipe(capRecipe, VERIFY_INPUT, { capabilities })
  assert.equal(capResult.ok, false)
  if (!capResult.ok) assert.equal(capResult.error.code, 'CAPABILITY_UNVERIFIED')
})

test('recipes: 未知动作在解析阶段失败关闭，不产生激活结果', () => {
  const base = adRecipe()
  const unknownAction: RecipeStep = {
    id: 'step-unknown',
    phase: 'decide',
    action: { kind: 'rule', id: 'not-a-rule' as unknown as 'price-tag', version: '1.0.0', digest: 'a'.repeat(64) },
  }
  const draft = { ...base, steps: [unknownAction] }
  const recipe = withDigest(draft, computeRecipeDigest)
  const resolution = resolveRecipeActions(recipe)
  assert.equal(resolution.ok, false)
  if (!resolution.ok) assert.equal(resolution.error.code, 'UNKNOWN_ACTION')
  const activate = activateRecipe({ ...recipe, verification: { ...VERIFY_INPUT, recipeDigest: recipe.digest }, status: 'verified' })
  assert.equal(activate.ok, false)
  if (!activate.ok) assert.equal(activate.error.code, 'UNKNOWN_ACTION')
})

test('recipes: retired 或未知 definitionId 配方不能核实/激活，模板不允许能力被拒绝', () => {
  const verified = verifyRecipe(adRecipe(), VERIFY_INPUT)
  assert.equal(verified.ok, true)
  if (!verified.ok) return

  const retired: RecipeDefinition = { ...verified.value, status: 'retired' }
  const retiredVerify = verifyRecipe(retired, VERIFY_INPUT)
  assert.equal(retiredVerify.ok, false)
  if (!retiredVerify.ok) assert.equal(retiredVerify.error.code, 'RECIPE_RETIRED')
  const retiredActivate = activateRecipe(retired)
  assert.equal(retiredActivate.ok, false)
  if (!retiredActivate.ok) assert.equal(retiredActivate.error.code, 'RECIPE_RETIRED')

  const unknownTemplate = withDigest(
    { ...adRecipe(), definitionId: 'mixstudio.template.unknown' },
    computeRecipeDigest,
  )
  const verifyUnknown = verifyRecipe(unknownTemplate, VERIFY_INPUT)
  assert.equal(verifyUnknown.ok, false)
  if (!verifyUnknown.ok) assert.equal(verifyUnknown.error.code, 'UNKNOWN_TEMPLATE')
  const craftedUnknown: RecipeDefinition = {
    ...unknownTemplate,
    status: 'verified',
    verification: {
      verifier: VERIFY_INPUT.verifier,
      verifiedAt: VERIFY_INPUT.verifiedAt,
      evidenceRefs: VERIFY_INPUT.evidenceRefs,
      recipeDigest: unknownTemplate.digest,
    },
  }
  const activateUnknown = activateRecipe(craftedUnknown)
  assert.equal(activateUnknown.ok, false)
  if (!activateUnknown.ok) assert.equal(activateUnknown.error.code, 'UNKNOWN_TEMPLATE')

  const audioBase = must(
    RECIPES.find((item) => item.recipeId === 'recipe.audio-only-standard'),
    'audio recipe',
  )
  const ttsCapability = must(
    CAPABILITIES.find((capability) => capability.capabilityId === 'audio.tts'),
    'audio.tts capability',
  )
  const illegalTtsStep: RecipeStep = {
    id: 'step-cap-audio-tts-illegal',
    phase: 'produce',
    action: {
      kind: 'capability',
      id: 'audio.tts',
      version: ttsCapability.version,
      digest: ttsCapability.digest,
    },
  }
  const illegalRecipe = withDigest(
    { ...audioBase, steps: [...audioBase.steps, illegalTtsStep] },
    computeRecipeDigest,
  )
  const verifyIllegal = verifyRecipe(illegalRecipe, VERIFY_INPUT)
  assert.equal(verifyIllegal.ok, false)
  if (!verifyIllegal.ok) assert.equal(verifyIllegal.error.code, 'CAPABILITY_NOT_ALLOWED')
})
