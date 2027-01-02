import assert from 'node:assert/strict'
import test from 'node:test'
import {
  AUTHORITY_REVISION,
  TEMPLATES,
  computeTemplateDigest,
  getTemplate,
  listTemplates,
  validatePlanForTemplate,
  validateTemplateInput,
} from '../../packages/knowledge/src/index.ts'
import type { DataResource } from '../../packages/knowledge/src/index.ts'
import {
  adFacts,
  adSpecOf,
  audioSpecOf,
  authorityFileSha,
  cloneGraph,
  loadFixture,
  must,
} from './helpers.ts'

const L3_SHA = authorityFileSha('L3.md')

function templateOf(definitionId: string) {
  const result = getTemplate(definitionId, '1.0.0')
  assert.equal(result.ok, true, JSON.stringify(result))
  if (!result.ok) throw new Error('template lookup failed')
  return result.value
}

test('templates: 广告/纯音频/改编三种模板具备 definitionId/version/fields/requiredData/allowedCapabilities/checks', () => {
  assert.equal(TEMPLATES.length, 3)
  assert.deepEqual(
    listTemplates()
      .map((template) => template.kind)
      .sort(),
    ['ad', 'adaptation', 'audio-only'],
  )
  for (const template of TEMPLATES) {
    assert.ok(template.definitionId.length > 0)
    assert.equal(template.version, '1.0.0')
    assert.ok(template.fields.length > 0)
    assert.ok(template.requiredData.length > 0)
    assert.ok(template.allowedCapabilities.length > 0)
    assert.ok(template.checks.length > 0)
    assert.equal(template.source.revision, AUTHORITY_REVISION)
    assert.equal(template.source.sha256, L3_SHA)
    assert.equal(template.source.verified, true)
    assert.equal(computeTemplateDigest(template), template.digest)
  }

  const ad = templateOf('mixstudio.template.ad')
  assert.equal(ad.mode, 'audio-visual')
  const priceField = must(
    ad.fields.find((field) => field.field === 'product.price'),
    'ad product.price field',
  )
  assert.equal(priceField.valueKind, 'price')
  assert.equal(priceField.required, true)
  assert.ok(ad.requiredData.some((item) => item.id === 'product-price' && item.field === 'product.price'))
  assert.deepEqual(ad.allowedCapabilities.slice().sort(), [
    'audio.mix',
    'audio.select',
    'audio.tts',
    'video.compose',
    'video.overlay',
    'video.shot',
  ])
  for (const check of ['fact-consistency', 'loudness', 'peak-level', 'price-consistency', 'layer-bounds']) {
    assert.ok(ad.checks.includes(check), `ad checks include ${check}`)
  }

  const audio = templateOf('mixstudio.template.audio-only')
  assert.equal(audio.mode, 'audio')
  assert.ok(audio.requiredData.some((item) => item.id === 'source-audio' && item.kind === 'source-media'))
  assert.ok(audio.allowedCapabilities.includes('audio.mix'))
  assert.equal(audio.allowedCapabilities.includes('video.shot'), false)
  assert.equal(audio.allowedCapabilities.includes('audio.tts'), false)

  const adaptation = templateOf('mixstudio.template.adaptation')
  assert.equal(adaptation.mode, 'audio-visual')
  assert.ok(adaptation.requiredData.some((item) => item.id === 'source-media' && item.kind === 'source-media'))
  assert.ok(adaptation.allowedCapabilities.includes('restudio.extract'))
  assert.ok(adaptation.checks.includes('source-digest-unchanged'))
})

test('templates: 解析失败关闭 (未知定义/版本不符)', () => {
  const unknown = getTemplate('mixstudio.template.does-not-exist', '1.0.0')
  assert.equal(unknown.ok, false)
  if (!unknown.ok) assert.equal(unknown.error.code, 'UNKNOWN_TEMPLATE')
  const wrongVersion = getTemplate('mixstudio.template.ad', '9.9.9')
  assert.equal(wrongVersion.ok, false)
  if (!wrongVersion.ok) assert.equal(wrongVersion.error.code, 'TEMPLATE_VERSION_MISMATCH')
})

test('templates: 广告模板校验字段、资料缺失与 A02 规格契约', () => {
  const fixture = loadFixture('ad-umbrella-12s')
  const spec = adSpecOf(fixture)
  const ad = templateOf('mixstudio.template.ad')

  const complete = validateTemplateInput(ad, { spec, facts: adFacts(), plan: fixture.plan })
  assert.equal(complete.ok, true, JSON.stringify(complete))
  assert.equal(complete.missing.length, 0)
  assert.equal(complete.errors.length, 0)
  assert.deepEqual(complete.resolvedFields['product.price'], {
    kind: 'price',
    currency: 'CNY',
    minorUnits: 12900,
  })
  assert.equal(complete.template.digest, ad.digest)

  const noPriceFacts = adFacts()
  delete noPriceFacts['product.price']
  const missingPrice = validateTemplateInput(ad, { spec, facts: noPriceFacts })
  assert.equal(missingPrice.ok, false)
  assert.equal(missingPrice.errors.length, 0)
  const priceHint = must(
    missingPrice.missing.find((hint) => hint.code === 'MISSING_PRODUCT_PRICE'),
    'MISSING_PRODUCT_PRICE',
  )
  assert.equal(priceHint.field, 'product.price')
  assert.equal(priceHint.kind, 'fact')
  assert.ok(priceHint.recovery.length > 0)
  assert.equal(missingPrice.missing.some((hint) => hint.code === 'MISSING_PRODUCT_NAME'), false)

  const empty = validateTemplateInput(ad, { spec })
  assert.equal(empty.ok, false)
  assert.ok(empty.missing.length >= 2)
  assert.ok(empty.missing.some((hint) => hint.code === 'MISSING_PRODUCT_PRICE'))
  assert.ok(empty.missing.some((hint) => hint.code === 'MISSING_PRODUCT_NAME'))

  const noSpec = validateTemplateInput(ad, { facts: adFacts() })
  assert.equal(noSpec.ok, false)
  assert.ok(noSpec.missing.some((hint) => hint.code === 'MISSING_PROJECT_SPEC' && hint.kind === 'spec'))

  const badPrice = validateTemplateInput(ad, {
    spec,
    facts: {
      ...adFacts(),
      'product.price': { kind: 'price', currency: 'cny', minorUnits: 12900 },
    },
  })
  assert.equal(badPrice.ok, false)
  assert.ok(badPrice.errors.some((error) => error.code === 'INVALID_FACT' && error.field === 'product.price'))

  const floatPrice = validateTemplateInput(ad, {
    spec,
    facts: {
      ...adFacts(),
      'product.price': { kind: 'price', currency: 'CNY', minorUnits: 12900.5 },
    },
  })
  assert.equal(floatPrice.ok, false)
  assert.ok(floatPrice.errors.some((error) => error.code === 'INVALID_FACT' && error.field === 'product.price'))

  const wrongMode = validateTemplateInput(ad, {
    spec: audioSpecOf(loadFixture('audio-only-17s')),
    facts: adFacts(),
  })
  assert.equal(wrongMode.ok, false)
  assert.ok(wrongMode.errors.some((error) => error.code === 'MODE_MISMATCH'))
})

test('templates: 纯音频模板需要工程规格与至少一条音频源，不依赖模型', () => {
  const fixture = loadFixture('audio-only-17s')
  const spec = audioSpecOf(fixture)
  const audio = templateOf('mixstudio.template.audio-only')
  const validResource: DataResource = {
    resourceId: 'res-audio-music',
    versionId: 'ver-music-1',
    digest: must(fixture.project.sourceRefs[1], 'fixture sourceRef').digest,
    kind: 'audio',
    bytes: 2048,
  }
  const ttsTask = must(
    fixture.plan.tasks.find((task) => task.capabilityId === 'audio.tts'),
    'fixture tts task',
  )
  const manualPlan = {
    ...fixture.plan,
    tasks: fixture.plan.tasks
      .filter((task) => task.id !== ttsTask.id)
      .map((task) => ({
        ...task,
        dependsOn: task.dependsOn.filter((dependency) => dependency !== ttsTask.id),
      })),
  }
  const complete = validateTemplateInput(audio, {
    spec,
    resources: [validResource],
    facts: { 'voice.script': { kind: 'text', text: '雨夜环境声。' } },
    plan: manualPlan,
  })
  assert.equal(complete.ok, true, JSON.stringify(complete))
  const withTtsPlan = validateTemplateInput(audio, {
    spec,
    resources: [validResource],
    facts: { 'voice.script': { kind: 'text', text: '雨夜环境声。' } },
    plan: fixture.plan,
  })
  assert.equal(withTtsPlan.ok, false)
  assert.ok(withTtsPlan.errors.some((error) => error.code === 'CAPABILITY_NOT_ALLOWED'))

  const missingSource = validateTemplateInput(audio, { spec, resources: [] })
  assert.equal(missingSource.ok, false)
  const hint = must(
    missingSource.missing.find((item) => item.code === 'MISSING_SOURCE_AUDIO'),
    'MISSING_SOURCE_AUDIO',
  )
  assert.equal(hint.kind, 'source-media')
  assert.ok(hint.recovery.length > 0)

  const wrongSpecMode = validateTemplateInput(audio, {
    spec: adSpecOf(loadFixture('ad-umbrella-12s')),
    resources: [validResource],
  })
  assert.equal(wrongSpecMode.ok, false)
  assert.ok(wrongSpecMode.errors.some((error) => error.code === 'MODE_MISMATCH'))
})

test('templates: 改编模板需要来源媒体、目标规格与字幕资料', () => {
  const fixture = loadFixture('media-adaptation')
  const spec = adSpecOf(fixture)
  const adaptation = templateOf('mixstudio.template.adaptation')
  const sourceRef = must(fixture.project.sourceRefs[0], 'adaptation source ref')
  const sourceResource: DataResource = {
    resourceId: sourceRef.resourceId,
    versionId: sourceRef.versionId,
    digest: sourceRef.digest,
    kind: 'video',
    bytes: 8192,
  }
  const facts = {
    'subtitle.language': { kind: 'text' as const, text: 'zh-CN' },
    'subtitle.text': { kind: 'text' as const, text: '修订后的字幕' },
  }
  const complete = validateTemplateInput(adaptation, {
    spec,
    resources: [sourceResource],
    facts,
    plan: fixture.plan,
  })
  assert.equal(complete.ok, true, JSON.stringify(complete))

  const preserveFalse = validateTemplateInput(adaptation, {
    spec,
    resources: [sourceResource],
    facts: { ...facts, 'preserve.originalAudio': { kind: 'boolean', value: false } },
  })
  assert.equal(preserveFalse.ok, false)
  assert.ok(
    preserveFalse.errors.some(
      (error) => error.code === 'ORIGINAL_AUDIO_REQUIRED' && error.field === 'preserve.originalAudio',
    ),
  )
  const preserveTrue = validateTemplateInput(adaptation, {
    spec,
    resources: [sourceResource],
    facts: { ...facts, 'preserve.originalAudio': { kind: 'boolean', value: true } },
  })
  assert.equal(preserveTrue.ok, true, JSON.stringify(preserveTrue))

  const missingResource = validateTemplateInput(adaptation, { spec, facts })
  assert.equal(missingResource.ok, false)
  assert.ok(missingResource.missing.some((item) => item.code === 'MISSING_SOURCE_MEDIA'))

  const missingFacts = validateTemplateInput(adaptation, {
    spec,
    resources: [sourceResource],
  })
  assert.equal(missingFacts.ok, false)
  assert.ok(missingFacts.missing.some((item) => item.code === 'MISSING_SUBTITLE_LANGUAGE'))
  assert.ok(missingFacts.missing.some((item) => item.code === 'MISSING_SUBTITLE_TEXT'))

  const badDigest = validateTemplateInput(adaptation, {
    spec,
    resources: [{ ...sourceResource, digest: 'not-a-digest' }],
    facts,
  })
  assert.equal(badDigest.ok, false)
  assert.ok(badDigest.errors.some((error) => error.code === 'INVALID_RESOURCE'))
})

test('templates: 计划任务能力/效果/检查项按模板与能力登记失败关闭', () => {
  const adFixture = loadFixture('ad-umbrella-12s')
  const audioFixture = loadFixture('audio-only-17s')
  const adaptationFixture = loadFixture('media-adaptation')
  const ad = templateOf('mixstudio.template.ad')
  const audio = templateOf('mixstudio.template.audio-only')
  const adaptation = templateOf('mixstudio.template.adaptation')

  assert.equal(validatePlanForTemplate(ad, adFixture.plan).ok, true)
  assert.equal(validatePlanForTemplate(adaptation, adaptationFixture.plan).ok, true)

  const ttsTask = must(
    audioFixture.plan.tasks.find((task) => task.capabilityId === 'audio.tts'),
    'audio fixture tts task',
  )
  const ttsRejected = validatePlanForTemplate(audio, audioFixture.plan)
  assert.equal(ttsRejected.ok, false)
  assert.ok(ttsRejected.errors.some((error) => error.code === 'CAPABILITY_NOT_ALLOWED'))
  const manualAudioPlan = {
    ...audioFixture.plan,
    tasks: audioFixture.plan.tasks
      .filter((task) => task.id !== ttsTask.id)
      .map((task) => ({
        ...task,
        dependsOn: task.dependsOn.filter((dependency) => dependency !== ttsTask.id),
      })),
  }
  assert.equal(validatePlanForTemplate(audio, manualAudioPlan).ok, true)

  const crossTemplate = validatePlanForTemplate(adaptation, adFixture.plan)
  assert.equal(crossTemplate.ok, false)
  const notAllowed = crossTemplate.errors.find((error) => error.code === 'CAPABILITY_NOT_ALLOWED')
  assert.ok(notAllowed)

  const graph = cloneGraph(adFixture)
  const unknownCapability = structuredClone(adFixture.plan)
  must(unknownCapability.tasks[0], 'task 0').capabilityId = 'video.teleport'
  const unknownCheck = validatePlanForTemplate(ad, unknownCapability)
  assert.equal(unknownCheck.ok, false)
  assert.ok(unknownCheck.errors.some((error) => error.code === 'UNKNOWN_CAPABILITY'))

  const effectMismatch = structuredClone(adFixture.plan)
  must(effectMismatch.tasks[0], 'task 0').effect = 'local'
  const mismatch = validatePlanForTemplate(ad, effectMismatch)
  assert.equal(mismatch.ok, false)
  assert.ok(mismatch.errors.some((error) => error.code === 'CAPABILITY_EFFECT_MISMATCH'))

  const badCheck = structuredClone(adFixture.plan)
  must(badCheck.tasks[1], 'task 1').checks = ['made-up-check']
  const checkResult = validatePlanForTemplate(ad, badCheck)
  assert.equal(checkResult.ok, false)
  assert.ok(checkResult.errors.some((error) => error.code === 'UNKNOWN_CHECK'))
  assert.equal(graph.tasks.length, adFixture.plan.tasks.length)
})
