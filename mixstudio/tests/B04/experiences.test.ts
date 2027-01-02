import assert from 'node:assert/strict'
import test from 'node:test'
import {
  EXPERIENCE_SCENES,
  RULES,
  buildCacheKey,
  recordExperience,
  retrieveExperiences,
  reviewExperience,
} from '../../packages/knowledge/src/index.ts'
import type {
  CacheKeyInput,
  ExperienceInput,
  ExperienceRecord,
  ExperienceScene,
  RuleRef,
} from '../../packages/knowledge/src/index.ts'
import { must } from './helpers.ts'

function baseInput(overrides: Partial<ExperienceInput> = {}): ExperienceInput {
  return {
    scene: 'price-change',
    mode: 'audio-visual',
    projectId: 'proj-ad-umbrella-j1',
    recordedBy: 'user-1',
    summary: '129→99 价签与含价旁白同步采用',
    outcome: 'accepted',
    evidenceRefs: ['evidence:price-change:1'],
    inputs: [
      {
        resourceId: 'res-umbrella-sku',
        versionId: 'ver-sku-1',
        digest: '23082b74e31ba6e7d90a3d9a56a6e635d102e93d9a4b55bbb2bb0ecdba5badc7',
      },
    ],
    ruleRefs: [],
    recordedAt: '2027-01-02T10:00:00Z',
    ...overrides,
  }
}

const REVIEWER = {
  reviewer: 'independent-reviewer',
  decision: 'approved' as const,
  reviewedAt: '2027-01-02T12:00:00Z',
  evidenceRefs: ['evidence:review:1'],
  note: '已复核选择与证据',
}

function record(input: ExperienceInput): ExperienceRecord {
  const result = recordExperience(input)
  assert.equal(result.ok, true, JSON.stringify(result))
  if (!result.ok) throw new Error('record failed')
  return result.value
}

function approved(input: ExperienceInput): ExperienceRecord {
  const draft = record(input)
  const reviewed = reviewExperience(draft, REVIEWER)
  assert.equal(reviewed.ok, true, JSON.stringify(reviewed))
  if (!reviewed.ok) throw new Error('review failed')
  return reviewed.value
}

test('experiences: 记录经验默认未审核，校验场景/证据/失败原因', () => {
  assert.deepEqual([...EXPERIENCE_SCENES].sort(), [
    'audio-mix',
    'media-adaptation',
    'price-change',
    'shot-replace',
    'subtitle-revise',
  ])
  const first = record(baseInput())
  const second = record(baseInput())
  assert.equal(first.review, null)
  assert.equal(first.visibility, 'project')
  assert.match(first.id, /^exp-[a-f0-9]{16}$/u)
  assert.match(first.digest, /^[a-f0-9]{64}$/u)
  assert.equal(first.id, second.id)
  assert.equal(first.digest, second.digest)
  assert.deepEqual(first.inputs, baseInput().inputs)

  const unknownScene = recordExperience(baseInput({ scene: 'selfie' as unknown as ExperienceScene }))
  assert.equal(unknownScene.ok, false)
  if (!unknownScene.ok) assert.equal(unknownScene.error.code, 'UNKNOWN_SCENE')

  const noEvidence = recordExperience(baseInput({ evidenceRefs: [] }))
  assert.equal(noEvidence.ok, false)
  if (!noEvidence.ok) assert.equal(noEvidence.error.code, 'INVALID_EXPERIENCE')

  const failedNoReason = recordExperience(
    baseInput({ outcome: 'failed', failureReasons: [], evidenceRefs: ['evidence:fail:1'] }),
  )
  assert.equal(failedNoReason.ok, false)
  if (!failedNoReason.ok) assert.equal(failedNoReason.error.code, 'INVALID_EXPERIENCE')

  const failed = record(
    baseInput({ outcome: 'failed', failureReasons: ['tts-timeout'], evidenceRefs: ['evidence:fail:1'] }),
  )
  assert.deepEqual(failed.failureReasons, ['tts-timeout'])
})

test('experiences: 未显式审核的经验不能检索或复用', () => {
  const record1 = record(baseInput())
  const retrieval = retrieveExperiences([record1], {
    scene: 'price-change',
    projectId: 'proj-ad-umbrella-j1',
  })
  assert.equal(retrieval.ok, true)
  assert.equal(retrieval.items.length, 0)
  assert.deepEqual(retrieval.excluded, [{ id: record1.id, reason: 'unreviewed' }])
})

test('experiences: 审核需独立审核者与证据，自审/缺证/重复审核失败', () => {
  const record1 = record(baseInput())
  const selfReview = reviewExperience(record1, { ...REVIEWER, reviewer: 'user-1' })
  assert.equal(selfReview.ok, false)
  if (!selfReview.ok) assert.equal(selfReview.error.code, 'SELF_REVIEW_FORBIDDEN')
  const noEvidence = reviewExperience(record1, { ...REVIEWER, evidenceRefs: [] })
  assert.equal(noEvidence.ok, false)
  if (!noEvidence.ok) assert.equal(noEvidence.error.code, 'INVALID_REVIEW')
  const noTime = reviewExperience(record1, { ...REVIEWER, reviewedAt: '' })
  assert.equal(noTime.ok, false)
  if (!noTime.ok) assert.equal(noTime.error.code, 'INVALID_REVIEW')
  const noReviewer = reviewExperience(record1, { ...REVIEWER, reviewer: '  ' })
  assert.equal(noReviewer.ok, false)
  if (!noReviewer.ok) assert.equal(noReviewer.error.code, 'INVALID_REVIEW')

  const rejected = reviewExperience(record1, { ...REVIEWER, decision: 'rejected' })
  assert.equal(rejected.ok, true)
  if (rejected.ok) {
    assert.equal(rejected.value.review?.decision, 'rejected')
    assert.notEqual(rejected.value.digest, record1.digest)
    const again = reviewExperience(rejected.value, REVIEWER)
    assert.equal(again.ok, false)
    if (!again.ok) assert.equal(again.error.code, 'EXPERIENCE_ALREADY_REVIEWED')
  }

  const approvedRecord = approved(baseInput())
  assert.equal(approvedRecord.review?.decision, 'approved')
  assert.deepEqual(approvedRecord.review?.evidenceRefs, REVIEWER.evidenceRefs)
  assert.equal(approvedRecord.review?.reviewer, REVIEWER.reviewer)
  const retrieval = retrieveExperiences([approvedRecord], {
    scene: 'price-change',
    projectId: 'proj-ad-umbrella-j1',
  })
  assert.equal(retrieval.ok, true)
  assert.equal(retrieval.items.length, 1)
  const item = must(retrieval.items[0], 'retrieved item')
  assert.equal(item.experience.id, approvedRecord.id)
  assert.equal(item.review.decision, 'approved')
  assert.equal(item.review.reviewer, REVIEWER.reviewer)
})

test('experiences: 按场景检索，仅返回显式审核通过且符合工程/可见性/模式的方案', () => {
  const approvedPrice = approved(baseInput())
  const rejectedPrice = reviewExperience(record(baseInput({ recordedBy: 'user-2' })), {
    ...REVIEWER,
    decision: 'rejected',
  })
  assert.equal(rejectedPrice.ok, true)
  const rejectedRecord = rejectedPrice.ok ? rejectedPrice.value : record(baseInput())
  const approvedShot = approved(baseInput({ scene: 'shot-replace', summary: '第三镜替换方案' }))
  const globalPrice = approved(baseInput({ projectId: 'proj-other', visibility: 'global', recordedBy: 'user-3' }))

  const sceneResult = retrieveExperiences([approvedPrice, rejectedRecord, approvedShot, globalPrice], {
    scene: 'price-change',
    projectId: 'proj-ad-umbrella-j1',
  })
  assert.equal(sceneResult.ok, true)
  assert.deepEqual(
    sceneResult.items.map((item) => item.experience.id).sort(),
    [approvedPrice.id, globalPrice.id].sort(),
  )
  assert.equal(
    sceneResult.items.some((item) => item.experience.id === approvedShot.id),
    false,
  )
  assert.ok(sceneResult.excluded.some((entry) => entry.id === approvedShot.id && entry.reason === 'scene-mismatch'))
  assert.ok(sceneResult.excluded.some((entry) => entry.id === rejectedRecord.id && entry.reason === 'rejected'))

  const otherProject = retrieveExperiences([approvedPrice, globalPrice], {
    scene: 'price-change',
    projectId: 'proj-other-2',
  })
  assert.equal(otherProject.ok, true)
  assert.deepEqual(
    otherProject.items.map((item) => item.experience.id),
    [globalPrice.id],
  )
  assert.ok(
    otherProject.excluded.some((entry) => entry.id === approvedPrice.id && entry.reason === 'project-mismatch'),
  )

  const modeFiltered = retrieveExperiences([approvedPrice], {
    scene: 'price-change',
    projectId: 'proj-ad-umbrella-j1',
    mode: 'audio',
  })
  assert.equal(modeFiltered.ok, true)
  assert.equal(modeFiltered.items.length, 0)
  assert.ok(modeFiltered.excluded.some((entry) => entry.reason === 'mode-mismatch'))
})

test('experiences: 检索结果确定排序，失败与拒绝记录保留原因且不越过上限', () => {
  const accepted = approved(baseInput({ summary: 'accepted' }))
  const rejected = approved(
    baseInput({ outcome: 'rejected', failureReasons: ['user-prefers-tag-only'], recordedBy: 'user-2' }),
  )
  const failed = approved(
    baseInput({ outcome: 'failed', failureReasons: ['tts-timeout'], recordedBy: 'user-3' }),
  )
  const all = retrieveExperiences([rejected, failed, accepted], {
    scene: 'price-change',
    projectId: 'proj-ad-umbrella-j1',
  })
  assert.equal(all.ok, true)
  assert.deepEqual(
    all.items.map((item) => item.experience.outcome),
    ['accepted', 'rejected', 'failed'],
  )
  assert.deepEqual(
    must(all.items[2], 'failed item').experience.failureReasons,
    ['tts-timeout'],
  )
  const limited = retrieveExperiences([rejected, failed, accepted], {
    scene: 'price-change',
    projectId: 'proj-ad-umbrella-j1',
    maxResults: 2,
  })
  assert.equal(limited.ok, true)
  assert.deepEqual(
    limited.items.map((item) => item.experience.outcome),
    ['accepted', 'rejected'],
  )
  assert.ok(limited.excluded.some((entry) => entry.reason === 'limit'))

  const badQuery = retrieveExperiences([accepted], {
    scene: 'selfie' as unknown as ExperienceScene,
  })
  assert.equal(badQuery.ok, false)
  const badLimit = retrieveExperiences([accepted], {
    scene: 'price-change',
    maxResults: 0,
  })
  assert.equal(badLimit.ok, false)
})

test('experiences: 缓存键覆盖输入版本/参数/规则/模型/种子并按工程隔离', () => {
  const ruleRef: RuleRef = {
    id: 'price-tag',
    version: '1.0.0',
    digest: must(RULES.find((rule) => rule.id === 'price-tag'), 'rule').digest,
  }
  const base: CacheKeyInput = {
    projectId: 'proj-ad-umbrella-j1',
    inputs: [
      {
        resourceId: 'res-umbrella-sku',
        versionId: 'ver-sku-1',
        digest: '23082b74e31ba6e7d90a3d9a56a6e635d102e93d9a4b55bbb2bb0ecdba5badc7',
      },
    ],
    params: { gainDb: -6, fadeMs: 1000 },
    rules: [ruleRef],
    model: { provider: 'local', model: 'template-renderer', version: '1' },
    seed: 42,
  }
  const key = buildCacheKey(base)
  assert.equal(key.ok, true)
  if (!key.ok) return
  assert.match(key.value, /^[a-f0-9]{64}$/u)
  const reordered: CacheKeyInput = {
    ...base,
    params: { fadeMs: 1000, gainDb: -6 },
  }
  const reorderedKey = buildCacheKey(reordered)
  assert.equal(reorderedKey.ok, true)
  if (reorderedKey.ok) assert.equal(reorderedKey.value, key.value)

  const variants: CacheKeyInput[] = [
    { ...base, params: { gainDb: -12, fadeMs: 1000 } },
    {
      ...base,
      inputs: [
        {
          resourceId: 'res-umbrella-sku',
          versionId: 'ver-sku-2',
          digest: base.inputs[0]?.digest ?? '',
        },
      ],
    },
    {
      ...base,
      inputs: [
        {
          resourceId: 'res-umbrella-sku',
          versionId: 'ver-sku-1',
          digest: 'f'.repeat(64),
        },
      ],
    },
    { ...base, rules: [{ ...ruleRef, version: '2.0.0' }] },
    { ...base, rules: [{ ...ruleRef, digest: 'e'.repeat(64) }] },
    { ...base, model: null },
    { ...base, model: { provider: 'local', model: 'template-renderer', version: '2' } },
    { ...base, seed: 43 },
    { ...base, seed: '42' },
  ]
  for (const variant of variants) {
    const variantKey = buildCacheKey(variant)
    assert.equal(variantKey.ok, true)
    if (variantKey.ok) assert.notEqual(variantKey.value, key.value)
  }
  const crossProject = buildCacheKey({ ...base, projectId: 'proj-other' })
  assert.equal(crossProject.ok, true)
  if (crossProject.ok) assert.notEqual(crossProject.value, key.value)

  const emptyProject = buildCacheKey({ ...base, projectId: '' })
  assert.equal(emptyProject.ok, false)
  if (!emptyProject.ok) assert.equal(emptyProject.error.code, 'INVALID_CACHE_KEY')
  const badInput = buildCacheKey({
    ...base,
    inputs: [{ resourceId: 'res-x', versionId: 'ver-1', digest: 'bad' }],
  })
  assert.equal(badInput.ok, false)
  if (!badInput.ok) assert.equal(badInput.error.code, 'INVALID_CACHE_KEY')
})

test('experiences: review/retrieve 重算 digest，篡改记录或审核字段被拒绝/排除', () => {
  const draft = record(baseInput())
  const tamperedDraft = { ...draft, summary: '篡改摘要' }
  const reviewedTampered = reviewExperience(tamperedDraft, REVIEWER)
  assert.equal(reviewedTampered.ok, false)
  if (!reviewedTampered.ok) assert.equal(reviewedTampered.error.code, 'EXPERIENCE_TAMPERED')

  const approvedRecord = approved(baseInput())
  const tamperedSummary = { ...approvedRecord, summary: '被篡改摘要' }
  const tamperedOutcome = { ...approvedRecord, outcome: 'failed' as const }
  const tamperedReview = {
    ...approvedRecord,
    review: approvedRecord.review ? { ...approvedRecord.review, decision: 'rejected' as const } : null,
  }
  const retrieval = retrieveExperiences(
    [tamperedSummary, tamperedOutcome, tamperedReview],
    { scene: 'price-change', projectId: 'proj-ad-umbrella-j1' },
  )
  assert.equal(retrieval.ok, true)
  assert.equal(retrieval.items.length, 0)
  for (const tampered of [tamperedSummary, tamperedOutcome, tamperedReview]) {
    assert.ok(retrieval.excluded.some((entry) => entry.id === tampered.id && entry.reason === 'tampered'))
  }
  const good = retrieveExperiences([approvedRecord], {
    scene: 'price-change',
    projectId: 'proj-ad-umbrella-j1',
  })
  assert.equal(good.ok, true)
  assert.equal(good.items.length, 1)
})
