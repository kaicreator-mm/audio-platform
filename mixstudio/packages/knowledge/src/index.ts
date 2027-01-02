/**
 * @mixstudio/knowledge — MixStudio R3 domain knowledge package (MSR3-B04).
 *
 * Provides versioned, source-traceable templates, rules, capability registry, data selection,
 * price propagation and experience retrieval for R01/R04/R07/R09. All decisions fail closed on
 * missing data, unknown capabilities, unverified recipes and lock conflicts.
 */
import { createHash } from 'node:crypto'
import {
  canonicalJson,
  parseContractJson,
  validateCommandSubmission,
  validateProjectSpec,
  validateRawJson,
  validateRef,
  validateSpan,
} from '@mixstudio/ports'
import type {
  AudioVisualProjectSpec,
  Clip,
  ClipRole,
  CommandContext,
  FactValue,
  JsonObject,
  JsonValue,
  Link,
  Plan,
  PriceFactValue,
  ProjectMode,
  ProjectSpec,
  Ref,
  ScopeContext,
  SetFactPayload,
  Span,
  Task,
  TaskEffect,
} from '@mixstudio/ports'

export const KNOWLEDGE_VERSION = '1.0.0' as const
export const AUTHORITY_REVISION = 'f96a607f3a31aaacf52c0cefb3df8a34b457167f' as const
export const L3_PATH = 'docs/implementation/mixstudio-r3/L3.md'
export const L3_SECTION = '§4 领域规则和制作'
export const L3_ANCHOR = '#4-领域规则和制作'
export const L3_SHA256 = '702a1bfc988c1429fa20b33131ab3e0370620277b7c457b388ef244825108b6a'
export const AUTHORITY_DOCS = {
  prd: {
    path: 'docs/implementation/mixstudio-r3/PRD-L1.md',
    sha256: '8bf36dc22fda55a23dd22243ac549bda4e85c6fbe61b102f9408c705f90950ef',
  },
  l2: {
    path: 'docs/implementation/mixstudio-r3/L2.md',
    sha256: '9b2875989066af0e76065d243fba5b1e6b2a4e0bba9bfc409be94bd0093b1a66',
  },
  l3: { path: L3_PATH, sha256: L3_SHA256 },
  tasks: {
    path: 'docs/implementation/mixstudio-r3/TASKS.md',
    sha256: '1d006e27b2639b7e87979aa7f4c540e37bb8b0334a9d5f1fd1f7c292cb507eb2',
  },
  handoff: {
    path: 'docs/implementation/mixstudio-r3/HANDOFF.md',
    sha256: '7f8809e7c946401608a0e8ddc3fb1e3888d85218230e770caa652c6c2e6fb293',
  },
} as const

export interface LocalCandidateThreshold {
  id: string
  value: number
  unit: string
  provenance: 'local-candidate'
  verified: false
  note: string
}

function localCandidate(id: string, value: number, unit: string, note: string): LocalCandidateThreshold {
  return { id, value, unit, provenance: 'local-candidate', verified: false, note }
}

/**
 * Local numeric heuristics that are NOT specified by the frozen L3 authority. They are recorded
 * explicitly as unverified candidates; validators and rule decisions only apply them when the
 * caller supplies explicit targets/policies, otherwise they stay unknown.
 */
export const LOCAL_CANDIDATE_THRESHOLDS: readonly LocalCandidateThreshold[] = [
  localCandidate(
    'loudness.integratedLufsTarget',
    -16,
    'LUFS',
    '未在冻结 L3 给出具体响度目标；仅作本地候选，校验需显式 loudnessTarget',
  ),
  localCandidate(
    'loudness.integratedLufsTolerance',
    1,
    'LU',
    '本地候选容差；不作为 L3 已核实事实，需显式 loudnessTarget.toleranceLufs',
  ),
  localCandidate(
    'loudness.truePeakCeiling',
    -1,
    'dBFS',
    '本地候选峰值上限；需显式 peakCeilingDbfs 才校验',
  ),
  localCandidate('loudness.musicDuckGain', -12, 'dB', '本地候选音乐压低目标；需显式 loudnessPolicy 才决策'),
  localCandidate('loudness.ambienceDuckGain', -6, 'dB', '本地候选环境声压低目标；需显式 loudnessPolicy 才决策'),
  localCandidate('loudness.duckTolerance', 1, 'dB', '本地候选压低容差；需显式 loudnessPolicy.toleranceDb'),
  localCandidate(
    'layer.safeMarginRatio',
    0.04,
    'ratio',
    '已移除：图层与价签边界按画幅 0..width/height 校验，不强制未核实的安全区比例',
  ),
  localCandidate(
    'subtitle.maxLines',
    2,
    'lines',
    '已移除：字幕可容纳行数按画幅高度与行高几何推导，不强制固定 2 行',
  ),
]

export type FactKind = 'price' | 'text' | 'integer' | 'boolean'
export type OutcomeStatus = 'pass' | 'fail' | 'unknown'
export type TemplateKind = 'ad' | 'audio-only' | 'adaptation'

export interface KnowledgeError {
  code: string
  message: string
  field?: string
  detail?: string
  recovery?: string
  details?: JsonObject
}

export type KnowledgeResult<T> = { ok: true; value: T } | { ok: false; error: KnowledgeError }

export interface MissingDataHint {
  code: string
  kind:
    | 'fact'
    | 'spec'
    | 'resource'
    | 'source-media'
    | 'text'
    | 'selection'
    | 'geometry'
    | 'speech-evidence'
    | 'metrics'
    | 'beats'
    | 'experience'
    | 'recipe'
  field?: string
  message: string
  recovery: string
}

export interface RuleSource {
  kind: 'frozen-authority'
  document: string
  section: string
  anchor: string
  revision: string
  sha256: string
  verified: boolean
  requirements: string[]
}

export interface DataResource {
  resourceId: string
  versionId: string
  digest: string
  kind: 'image' | 'audio' | 'video' | 'text' | 'subtitle' | 'other'
  bytes?: number
}

export interface BeatMarker {
  tick: number
  strength?: number
}

// ---------------------------------------------------------------------------
// Internal helpers
// ---------------------------------------------------------------------------

function sha256Hex(text: string): string {
  return createHash('sha256').update(text, 'utf8').digest('hex')
}

function digestOfValue(value: unknown): string {
  return sha256Hex(canonicalJson(value))
}

function ok<T>(value: T): KnowledgeResult<T> {
  return { ok: true, value }
}

function kerr(code: string, message: string, extra: Omit<KnowledgeError, 'code' | 'message'> = {}): KnowledgeError {
  return { code, message, ...extra }
}

function fail<T = never>(
  code: string,
  message: string,
  extra: Omit<KnowledgeError, 'code' | 'message'> = {},
): KnowledgeResult<T> {
  return { ok: false, error: { code, message, ...extra } }
}

function isPlainObject(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value)
}

function isNonEmptyString(value: unknown): value is string {
  return typeof value === 'string' && value.trim().length > 0
}

function isSafeInt(value: unknown, min = Number.MIN_SAFE_INTEGER): value is number {
  return typeof value === 'number' && Number.isSafeInteger(value) && value >= min
}

const ID_PATTERN = /^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$/u
const CURRENCY_PATTERN = /^[A-Z]{3}$/u
const SHA256_PATTERN = /^[a-f0-9]{64}$/u

function utf8Bytes(text: string): number {
  return Buffer.byteLength(text, 'utf8')
}

function unicodeLength(text: string): number {
  return Array.from(text).length
}

function spansOverlap(left: Span, right: Span): boolean {
  return left.start < right.end && right.start < left.end
}

function hasConstraint(clip: Clip, constraint: string): boolean {
  return clip.constraints.includes(constraint)
}

function isPriceFact(value: unknown): value is PriceFactValue {
  return isPlainObject(value) && value.kind === 'price'
}

function validateFactForKind(
  value: unknown,
  kind: FactKind,
): { ok: true; value: FactValue } | { ok: false; error: KnowledgeError } {
  const schemaName = kind === 'price' ? 'PriceFactValue' : 'FactValue'
  const schemaCheck = validateRawJson(schemaName, JSON.stringify(value))
  if (!schemaCheck.ok) {
    const first = schemaCheck.errors[0]
    const extra: Omit<KnowledgeError, 'code' | 'message'> = {}
    if (first?.detail !== undefined) extra.detail = first.detail
    return {
      ok: false,
      error: kerr('INVALID_FACT', `事实不符合 A02 契约 (${kind})`, extra),
    }
  }
  const fact = value as FactValue
  if (fact.kind !== kind) {
    return {
      ok: false,
      error: kerr('INVALID_FACT', `事实类型不符：期望 ${kind}，实际 ${fact.kind}`, { detail: 'kind-mismatch' }),
    }
  }
  return { ok: true, value: fact }
}

function authoritySource(requirements: string[]): RuleSource {
  return {
    kind: 'frozen-authority',
    document: L3_PATH,
    section: L3_SECTION,
    anchor: L3_ANCHOR,
    revision: AUTHORITY_REVISION,
    sha256: L3_SHA256,
    verified: true,
    requirements: [...requirements],
  }
}

function pushMissing(list: MissingDataHint[], hint: MissingDataHint): void {
  const exists = list.some((item) => item.code === hint.code && item.field === hint.field)
  if (!exists) list.push(hint)
}

function missingHint(
  code: string,
  kind: MissingDataHint['kind'],
  message: string,
  recovery: string,
  field?: string,
): MissingDataHint {
  const hint: MissingDataHint = { code, kind, message, recovery }
  if (field !== undefined) hint.field = field
  return hint
}

// ---------------------------------------------------------------------------
// Known checks
// ---------------------------------------------------------------------------

export interface CheckDefinition {
  id: string
  version: string
  blocking: boolean
  digest: string
}

function makeCheck(id: string, blocking = true): CheckDefinition {
  const draft = { id, version: '1.0.0', blocking }
  return { ...draft, digest: digestOfValue({ schema: 'mixstudio-r3/knowledge/check/v1', ...draft }) }
}

export const KNOWN_CHECKS: readonly CheckDefinition[] = [
  makeCheck('frame-count'),
  makeCheck('product-visible'),
  makeCheck('fact-consistency'),
  makeCheck('loudness'),
  makeCheck('bed-level'),
  makeCheck('peak-level'),
  makeCheck('duration'),
  makeCheck('price-consistency'),
  makeCheck('sample-rate'),
  makeCheck('silence'),
  makeCheck('sample-count'),
  makeCheck('source-digest-unchanged'),
  makeCheck('subtitle-in-frame'),
  makeCheck('audio-duration'),
  makeCheck('layer-bounds'),
  makeCheck('layer-overlap'),
  makeCheck('price-tag-text'),
]

// ---------------------------------------------------------------------------
// Templates (R01)
// ---------------------------------------------------------------------------

export interface TemplateFieldDef {
  field: string
  valueKind: FactKind
  required: boolean
  description: string
}

export interface RequiredDataDef {
  id: string
  kind: 'spec' | 'fact' | 'source-media'
  field?: string
  factKind?: FactKind
  resourceKind?: string
  description: string
  recovery: string
}

export interface TemplateDefinition {
  definitionId: string
  version: string
  kind: TemplateKind
  mode: ProjectMode
  title: string
  fields: TemplateFieldDef[]
  requiredData: RequiredDataDef[]
  allowedCapabilities: string[]
  checks: string[]
  source: RuleSource
  digest: string
}

export function computeTemplateDigest(template: Omit<TemplateDefinition, 'digest'>): string {
  return digestOfValue({
    schema: 'mixstudio-r3/knowledge/template/v1',
    definitionId: template.definitionId,
    version: template.version,
    kind: template.kind,
    mode: template.mode,
    title: template.title,
    fields: template.fields,
    requiredData: template.requiredData,
    allowedCapabilities: template.allowedCapabilities,
    checks: template.checks,
    source: template.source,
  })
}

function makeTemplate(definition: Omit<TemplateDefinition, 'digest'>): TemplateDefinition {
  return { ...definition, digest: computeTemplateDigest(definition) }
}

const AD_TEMPLATE: Omit<TemplateDefinition, 'digest'> = {
  definitionId: 'mixstudio.template.ad',
  version: '1.0.0',
  kind: 'ad',
  mode: 'audio-visual',
  title: '短广告（价签、含价旁白、音乐与环境声）',
  fields: [
    { field: 'product.name', valueKind: 'text', required: true, description: '商品名称' },
    { field: 'product.price', valueKind: 'price', required: true, description: '商品售价（currency + minorUnits）' },
    { field: 'product.image', valueKind: 'text', required: false, description: '商品图资源引用' },
    { field: 'subtitle.text', valueKind: 'text', required: false, description: '字幕文案模板，可含 {{product.price}}' },
    { field: 'narration.template', valueKind: 'text', required: false, description: '含价旁白文案模板' },
    { field: 'mix.ambience.gainDb', valueKind: 'integer', required: false, description: '环境声增益 dB' },
  ],
  requiredData: [
    {
      id: 'project-spec',
      kind: 'spec',
      description: '音视频工程规格（时长/画幅/帧率/采样率）',
      recovery: '确认 16:9 画幅、帧率与采样率后重试',
    },
    {
      id: 'product-price',
      kind: 'fact',
      field: 'product.price',
      factKind: 'price',
      description: '商品售价事实',
      recovery: '设置 product.price：{ kind: "price", currency, minorUnits }',
    },
    {
      id: 'product-name',
      kind: 'fact',
      field: 'product.name',
      factKind: 'text',
      description: '商品名称事实',
      recovery: '设置 product.name 文本事实',
    },
  ],
  allowedCapabilities: ['video.shot', 'video.overlay', 'audio.tts', 'audio.select', 'audio.mix', 'video.compose'],
  checks: [
    'frame-count',
    'product-visible',
    'fact-consistency',
    'loudness',
    'bed-level',
    'peak-level',
    'duration',
    'price-consistency',
    'subtitle-in-frame',
    'layer-bounds',
    'layer-overlap',
  ],
  source: authoritySource(['R01', 'R04', 'R07', 'R09']),
}

const AUDIO_ONLY_TEMPLATE: Omit<TemplateDefinition, 'digest'> = {
  definitionId: 'mixstudio.template.audio-only',
  version: '1.0.0',
  kind: 'audio-only',
  mode: 'audio',
  title: '纯音频（无视觉组，手工或导入即可制作）',
  fields: [
    { field: 'voice.script', valueKind: 'text', required: false, description: '配音文案资料（纯音频模板不启用模型 TTS）' },
    { field: 'mix.ambience.gainDb', valueKind: 'integer', required: false, description: '环境声增益 dB' },
  ],
  requiredData: [
    {
      id: 'project-spec',
      kind: 'spec',
      description: '纯音频工程规格（采样率/声道/时长）',
      recovery: '确认采样率、声道数与时长',
    },
    {
      id: 'source-audio',
      kind: 'source-media',
      resourceKind: 'audio',
      description: '至少一条音频资源',
      recovery: '导入或关联音频资源（resourceId/versionId/digest）',
    },
  ],
  allowedCapabilities: ['audio.import', 'audio.gain', 'audio.mix', 'audio.preserve'],
  checks: ['loudness', 'peak-level', 'sample-rate', 'silence', 'sample-count', 'audio-duration', 'duration'],
  source: authoritySource(['R01', 'R07', 'R09']),
}

const ADAPTATION_TEMPLATE: Omit<TemplateDefinition, 'digest'> = {
  definitionId: 'mixstudio.template.adaptation',
  version: '1.0.0',
  kind: 'adaptation',
  mode: 'audio-visual',
  title: '已有媒体改编（保留源摘要与原声，修订字幕）',
  fields: [
    { field: 'subtitle.language', valueKind: 'text', required: true, description: '目标字幕语言' },
    { field: 'subtitle.text', valueKind: 'text', required: true, description: '修订后的字幕文案' },
    { field: 'rights.license', valueKind: 'text', required: false, description: '来源许可说明' },
    {
      field: 'preserve.originalAudio',
      valueKind: 'boolean',
      required: false,
      description: '是否保留原声（模板检查要求保留）',
    },
  ],
  requiredData: [
    {
      id: 'source-media',
      kind: 'source-media',
      resourceKind: 'video',
      description: '待改编的原始媒体（源摘要保持不变）',
      recovery: '导入原始短片资源（含 resourceId/versionId/digest）',
    },
    {
      id: 'target-spec',
      kind: 'spec',
      description: '目标规格（画幅/帧率/采样率/时长）',
      recovery: '确认目标规格后重试',
    },
    {
      id: 'subtitle-language',
      kind: 'fact',
      field: 'subtitle.language',
      factKind: 'text',
      description: '目标字幕语言',
      recovery: '设置 subtitle.language 文本事实',
    },
    {
      id: 'subtitle-text',
      kind: 'fact',
      field: 'subtitle.text',
      factKind: 'text',
      description: '修订后的字幕文案',
      recovery: '提供 subtitle.text 文本事实',
    },
  ],
  allowedCapabilities: ['restudio.extract', 'subtitle.revise', 'audio.preserve', 'video.recompose'],
  checks: ['source-digest-unchanged', 'subtitle-in-frame', 'audio-duration', 'duration', 'layer-bounds', 'layer-overlap'],
  source: authoritySource(['R01', 'R04', 'R07', 'R09']),
}

export const TEMPLATES: readonly TemplateDefinition[] = [
  makeTemplate(AD_TEMPLATE),
  makeTemplate(AUDIO_ONLY_TEMPLATE),
  makeTemplate(ADAPTATION_TEMPLATE),
]

export function listTemplates(): TemplateDefinition[] {
  return [...TEMPLATES]
}

export function getTemplate(definitionId: string, version?: string): KnowledgeResult<TemplateDefinition> {
  const found = TEMPLATES.find((template) => template.definitionId === definitionId)
  if (!found) {
    return fail('UNKNOWN_TEMPLATE', `未知模板 ${String(definitionId)}`, {
      field: 'definitionId',
      recovery: '使用 listTemplates() 查看已登记模板',
    })
  }
  if (version !== undefined && found.version !== version) {
    return fail('TEMPLATE_VERSION_MISMATCH', `模板版本不符：${definitionId} 期望 ${version}，实际 ${found.version}`, {
      field: 'version',
    })
  }
  return ok(found)
}

export interface TemplateValidationInput {
  spec?: ProjectSpec
  facts?: Record<string, FactValue>
  resources?: DataResource[]
  plan?: Plan
}

export interface TemplateValidationResult {
  ok: boolean
  template: { definitionId: string; version: string; digest: string }
  errors: KnowledgeError[]
  missing: MissingDataHint[]
  resolvedFields: Record<string, JsonValue>
}

export interface TemplatePlanValidationResult {
  ok: boolean
  errors: KnowledgeError[]
  missing: MissingDataHint[]
  template: { definitionId: string; version: string; digest: string }
}

function templateRef(template: TemplateDefinition): { definitionId: string; version: string; digest: string } {
  return { definitionId: template.definitionId, version: template.version, digest: template.digest }
}

function missingCodeFromId(id: string): string {
  return `MISSING_${id.toUpperCase().replace(/-/gu, '_')}`
}

function fieldMissingCode(field: string): string {
  return `MISSING_${field.toUpperCase().replace(/[^A-Z0-9]+/gu, '_')}`
}

export function validateTemplateInput(
  template: TemplateDefinition,
  input: TemplateValidationInput,
): TemplateValidationResult {
  if (typeof input !== 'object' || input === null || Array.isArray(input)) {
    return {
      ok: false,
      template: templateRef(template),
      errors: [kerr('INVALID_SCHEMA', '模板校验输入必须为对象', { field: 'input' })],
      missing: [],
      resolvedFields: {},
    }
  }
  const errors: KnowledgeError[] = []
  const pushError = (error: KnowledgeError): void => {
    const duplicate = errors.some(
      (item) => item.code === error.code && item.field === error.field && item.detail === error.detail,
    )
    if (!duplicate) errors.push(error)
  }
  const missing: MissingDataHint[] = []
  const resolvedFields: Record<string, JsonValue> = {}
  const facts = input.facts ?? {}
  const resources = input.resources ?? []

  for (const resource of resources) {
    const refCheck = validateRef({
      resourceId: resource.resourceId,
      versionId: resource.versionId,
      digest: resource.digest,
    })
    if (!refCheck.ok) {
      const first = refCheck.errors[0]
      pushError(
        kerr('INVALID_RESOURCE', `资源引用非法：${String(resource.resourceId)}`, {
          field: 'resources',
          ...(first?.detail !== undefined ? { detail: first.detail } : {}),
        }),
      )
    }
  }

  const specRequirement = template.requiredData.find((item) => item.kind === 'spec')
  if (input.spec === undefined) {
    if (specRequirement) {
      pushMissing(
        missing,
        missingHint(
          missingCodeFromId(specRequirement.id),
          'spec',
          `缺少工程规格：${specRequirement.description}`,
          specRequirement.recovery,
          'spec',
        ),
      )
    }
  } else {
    const specCheck = validateProjectSpec(input.spec)
    if (!specCheck.ok) {
      const first = specCheck.errors[0]
      pushError(
        kerr('INVALID_SPEC', '工程规格不符合 A02 契约', {
          field: 'spec',
          ...(first?.detail !== undefined ? { detail: first.detail } : {}),
        }),
      )
    } else if (input.spec.mode !== template.mode) {
      pushError(
        kerr('MODE_MISMATCH', `模板 ${template.definitionId} 需要 ${template.mode} 工程，实际 ${input.spec.mode}`, {
          field: 'spec',
        }),
      )
    }
  }

  for (const item of template.requiredData) {
    if (item.kind === 'spec') continue
    if (item.kind === 'source-media') {
      const matching = resources.filter(
        (resource) => item.resourceKind === undefined || resource.kind === item.resourceKind,
      )
      if (matching.length === 0) {
        pushMissing(
          missing,
          missingHint(
            missingCodeFromId(item.id),
            'source-media',
            `缺少必需资料：${item.description}`,
            item.recovery,
            item.resourceKind ?? item.id,
          ),
        )
      }
      continue
    }
    const field = item.field ?? item.id
    const fact = facts[field]
    if (fact === undefined) {
      pushMissing(
        missing,
        missingHint(
          missingCodeFromId(item.id),
          'fact',
          `缺少必需资料：${item.description}`,
          item.recovery,
          field,
        ),
      )
      continue
    }
    const validated = validateFactForKind(fact, item.factKind ?? 'text')
    if (!validated.ok) {
      pushError({ ...validated.error, field })
    }
  }

  for (const field of template.fields) {
    const value = facts[field.field]
    if (value === undefined) {
      if (field.required) {
        pushMissing(
          missing,
          missingHint(
            fieldMissingCode(field.field),
            'fact',
            `缺少必填字段 ${field.field}：${field.description}`,
            `设置 ${field.field}（${field.valueKind} 事实）`,
            field.field,
          ),
        )
      }
      continue
    }
    const validated = validateFactForKind(value, field.valueKind)
    if (!validated.ok) {
      pushError({ ...validated.error, field: field.field })
      continue
    }
    resolvedFields[field.field] = validated.value as unknown as JsonValue
  }

  if (template.kind === 'adaptation') {
    const preserve = facts['preserve.originalAudio']
    if (
      preserve !== undefined &&
      isPlainObject(preserve) &&
      preserve.kind === 'boolean' &&
      preserve.value === false
    ) {
      pushError(
        kerr('ORIGINAL_AUDIO_REQUIRED', '改编模板要求保留原声：preserve.originalAudio=false 被拒绝', {
          field: 'preserve.originalAudio',
        }),
      )
    }
  }

  if (input.plan !== undefined) {
    const planCheck = validatePlanForTemplate(template, input.plan)
    for (const error of planCheck.errors) pushError(error)
    for (const hint of planCheck.missing) pushMissing(missing, hint)
  }

  return {
    ok: errors.length === 0 && missing.length === 0,
    template: templateRef(template),
    errors,
    missing,
    resolvedFields,
  }
}

// ---------------------------------------------------------------------------
// Capability registry (R04/R11)
// ---------------------------------------------------------------------------

export interface CapabilityDescriptor {
  capabilityId: string
  version: string
  title: string
  effect: TaskEffect
  deterministic: boolean
  supports: { inputs: string[]; outputs: string[] }
  cost: { kind: 'unknown' } | { kind: 'fixed'; currency: string; minorUnits: number }
  timeoutMs: number
  cancellable: boolean
  requiresSource: boolean
  externalEgress: boolean
  adapterRequired: boolean
  adapterId: string | null
  checks: string[]
  validator: { id: string; version: string } | null
  verified: boolean
  source: RuleSource
  digest: string
}

export function computeCapabilityDigest(capability: Omit<CapabilityDescriptor, 'digest'>): string {
  return digestOfValue({
    schema: 'mixstudio-r3/knowledge/capability/v1',
    capabilityId: capability.capabilityId,
    version: capability.version,
    title: capability.title,
    effect: capability.effect,
    deterministic: capability.deterministic,
    supports: capability.supports,
    cost: capability.cost,
    timeoutMs: capability.timeoutMs,
    cancellable: capability.cancellable,
    requiresSource: capability.requiresSource,
    externalEgress: capability.externalEgress,
    adapterRequired: capability.adapterRequired,
    adapterId: capability.adapterId,
    checks: capability.checks,
    validator: capability.validator,
    verified: capability.verified,
    source: capability.source,
  })
}

function makeCapability(definition: Omit<CapabilityDescriptor, 'digest'>): CapabilityDescriptor {
  return { ...definition, digest: computeCapabilityDigest(definition) }
}

const TASK_EFFECTS: readonly TaskEffect[] = ['pure', 'local', 'provider', 'manual']
const FIXED_ZERO_COST = { kind: 'fixed', currency: 'CNY', minorUnits: 0 } as const
const UNKNOWN_COST = { kind: 'unknown' } as const

function capability(
  capabilityId: string,
  title: string,
  effect: TaskEffect,
  options: {
    deterministic: boolean
    inputs: string[]
    outputs: string[]
    cost: { kind: 'unknown' } | { kind: 'fixed'; currency: string; minorUnits: number }
    timeoutMs: number
    cancellable: boolean
    requiresSource: boolean
    externalEgress: boolean
    adapterId: string | null
    checks: string[]
    validatorId: string | null
  },
): CapabilityDescriptor {
  const adapterRequired = options.adapterId !== null
  return makeCapability({
    capabilityId,
    version: '1.0.0',
    title,
    effect,
    deterministic: options.deterministic,
    supports: { inputs: options.inputs, outputs: options.outputs },
    cost: options.cost,
    timeoutMs: options.timeoutMs,
    cancellable: options.cancellable,
    requiresSource: options.requiresSource,
    externalEgress: options.externalEgress,
    adapterRequired,
    adapterId: options.adapterId,
    checks: options.checks,
    validator:
      options.validatorId === null ? null : { id: options.validatorId, version: '1.0.0' },
    verified: true,
    source: authoritySource(['R04', 'R07', 'R11']),
  })
}

export const CAPABILITIES: readonly CapabilityDescriptor[] = [
  capability('video.shot', '镜头视频生成', 'provider', {
    deterministic: false,
    inputs: ['text', 'image', 'fact:product.name', 'fact:product.price'],
    outputs: ['video'],
    cost: UNKNOWN_COST,
    timeoutMs: 300000,
    cancellable: true,
    requiresSource: true,
    externalEgress: true,
    adapterId: 'provider.video-shot',
    checks: ['frame-count', 'product-visible'],
    validatorId: 'shot-frames',
  }),
  capability('video.overlay', '价签/字幕确定性叠加', 'local', {
    deterministic: true,
    inputs: ['text', 'fact:product.price'],
    outputs: ['overlay'],
    cost: FIXED_ZERO_COST,
    timeoutMs: 30000,
    cancellable: true,
    requiresSource: false,
    externalEgress: false,
    adapterId: null,
    checks: ['fact-consistency', 'layer-bounds'],
    validatorId: 'layer-placement',
  }),
  capability('video.compose', '画面合成与编码', 'local', {
    deterministic: true,
    inputs: ['video', 'overlay', 'audio'],
    outputs: ['video'],
    cost: FIXED_ZERO_COST,
    timeoutMs: 240000,
    cancellable: true,
    requiresSource: false,
    externalEgress: false,
    adapterId: null,
    checks: ['duration', 'price-consistency'],
    validatorId: 'compose-probe',
  }),
  capability('video.recompose', '改编后再合成', 'local', {
    deterministic: true,
    inputs: ['video', 'subtitle', 'audio'],
    outputs: ['video'],
    cost: FIXED_ZERO_COST,
    timeoutMs: 240000,
    cancellable: true,
    requiresSource: true,
    externalEgress: false,
    adapterId: null,
    checks: ['duration', 'source-digest-unchanged'],
    validatorId: 'recompose-probe',
  }),
  capability('audio.tts', '含价旁白合成（TTS 端口）', 'provider', {
    deterministic: false,
    inputs: ['text', 'fact:product.price'],
    outputs: ['audio'],
    cost: UNKNOWN_COST,
    timeoutMs: 120000,
    cancellable: true,
    requiresSource: true,
    externalEgress: true,
    adapterId: 'provider.tts',
    checks: ['loudness', 'price-consistency'],
    validatorId: 'audio-probe',
  }),
  capability('audio.select', '配乐库选择', 'local', {
    deterministic: true,
    inputs: ['text', 'library'],
    outputs: ['audio'],
    cost: FIXED_ZERO_COST,
    timeoutMs: 30000,
    cancellable: true,
    requiresSource: true,
    externalEgress: false,
    adapterId: null,
    checks: ['bed-level'],
    validatorId: 'audio-probe',
  }),
  capability('audio.mix', '区间混音与响度处理', 'local', {
    deterministic: true,
    inputs: ['audio'],
    outputs: ['audio'],
    cost: FIXED_ZERO_COST,
    timeoutMs: 120000,
    cancellable: true,
    requiresSource: false,
    externalEgress: false,
    adapterId: null,
    checks: ['peak-level', 'silence'],
    validatorId: 'loudness',
  }),
  capability('audio.import', '音频导入与规格校验', 'local', {
    deterministic: true,
    inputs: ['file'],
    outputs: ['audio'],
    cost: FIXED_ZERO_COST,
    timeoutMs: 60000,
    cancellable: true,
    requiresSource: true,
    externalEgress: false,
    adapterId: null,
    checks: ['sample-rate'],
    validatorId: 'audio-probe',
  }),
  capability('audio.gain', '音频增益与淡化', 'local', {
    deterministic: true,
    inputs: ['audio'],
    outputs: ['audio'],
    cost: FIXED_ZERO_COST,
    timeoutMs: 60000,
    cancellable: true,
    requiresSource: false,
    externalEgress: false,
    adapterId: null,
    checks: ['peak-level'],
    validatorId: 'loudness',
  }),
  capability('audio.preserve', '原声保留', 'local', {
    deterministic: true,
    inputs: ['audio'],
    outputs: ['audio'],
    cost: FIXED_ZERO_COST,
    timeoutMs: 60000,
    cancellable: true,
    requiresSource: true,
    externalEgress: false,
    adapterId: null,
    checks: ['audio-duration'],
    validatorId: 'audio-probe',
  }),
  capability('restudio.extract', '来源核对与 Content IR 提取', 'pure', {
    deterministic: true,
    inputs: ['video'],
    outputs: ['content-ir'],
    cost: FIXED_ZERO_COST,
    timeoutMs: 60000,
    cancellable: true,
    requiresSource: true,
    externalEgress: false,
    adapterId: null,
    checks: ['source-digest-unchanged'],
    validatorId: 'content-ir',
  }),
  capability('subtitle.revise', '字幕修订与排版', 'local', {
    deterministic: true,
    inputs: ['subtitle', 'text', 'content-ir'],
    outputs: ['subtitle'],
    cost: FIXED_ZERO_COST,
    timeoutMs: 30000,
    cancellable: true,
    requiresSource: true,
    externalEgress: false,
    adapterId: null,
    checks: ['subtitle-in-frame'],
    validatorId: 'subtitle-in-frame',
  }),
]

export interface CapabilityRegistry {
  list(): CapabilityDescriptor[]
  get(capabilityId: string, version?: string): KnowledgeResult<CapabilityDescriptor>
}

function makeRegistry(entries: readonly CapabilityDescriptor[]): CapabilityRegistry {
  return {
    list: () => [...entries],
    get(capabilityId: string, version?: string): KnowledgeResult<CapabilityDescriptor> {
      const matches = entries.filter((entry) => entry.capabilityId === capabilityId)
      if (matches.length === 0) {
        return fail('UNKNOWN_CAPABILITY', `未登记能力 ${String(capabilityId)}`, {
          field: 'capabilityId',
          recovery: '在能力登记中声明该能力后再使用',
        })
      }
      if (version === undefined) {
        const first = matches[0]
        if (!first) return fail('UNKNOWN_CAPABILITY', `未登记能力 ${String(capabilityId)}`)
        return ok(first)
      }
      const found = matches.find((entry) => entry.version === version)
      if (!found) {
        return fail(
          'CAPABILITY_VERSION_MISMATCH',
          `能力版本不符：${capabilityId} 期望 ${version}，未登记该版本`,
          { field: 'version' },
        )
      }
      return ok(found)
    },
  }
}

function capabilityIssues(descriptor: CapabilityDescriptor): string[] {
  const issues: string[] = []
  if (!isNonEmptyString(descriptor.capabilityId) || !ID_PATTERN.test(descriptor.capabilityId)) {
    issues.push('capabilityId')
  }
  if (!isNonEmptyString(descriptor.version) || !ID_PATTERN.test(descriptor.version)) {
    issues.push('version')
  }
  if (!isNonEmptyString(descriptor.title)) issues.push('title')
  if (!TASK_EFFECTS.includes(descriptor.effect)) issues.push('effect')
  if (typeof descriptor.deterministic !== 'boolean') issues.push('deterministic')
  if (
    !isPlainObject(descriptor.supports) ||
    !Array.isArray(descriptor.supports.inputs) ||
    !Array.isArray(descriptor.supports.outputs) ||
    descriptor.supports.inputs.length === 0 ||
    descriptor.supports.outputs.length === 0 ||
    !descriptor.supports.inputs.every(isNonEmptyString) ||
    !descriptor.supports.outputs.every(isNonEmptyString)
  ) {
    issues.push('supports')
  }
  if (
    !isPlainObject(descriptor.cost) ||
    !(
      descriptor.cost.kind === 'unknown' ||
      (descriptor.cost.kind === 'fixed' &&
        CURRENCY_PATTERN.test(descriptor.cost.currency) &&
        isSafeInt(descriptor.cost.minorUnits, 0))
    )
  ) {
    issues.push('cost')
  }
  if (!isSafeInt(descriptor.timeoutMs, 1)) issues.push('timeoutMs')
  if (typeof descriptor.cancellable !== 'boolean') issues.push('cancellable')
  if (typeof descriptor.requiresSource !== 'boolean') issues.push('requiresSource')
  if (typeof descriptor.externalEgress !== 'boolean') issues.push('externalEgress')
  if (typeof descriptor.adapterRequired !== 'boolean') issues.push('adapterRequired')
  if (descriptor.adapterRequired) {
    if (!isNonEmptyString(descriptor.adapterId)) issues.push('adapterId')
  } else if (descriptor.adapterId !== null) {
    issues.push('adapterId')
  }
  if (!Array.isArray(descriptor.checks) || !descriptor.checks.every(isNonEmptyString)) issues.push('checks')
  if (descriptor.validator !== null) {
    if (
      !isPlainObject(descriptor.validator) ||
      !isNonEmptyString(descriptor.validator.id) ||
      !isNonEmptyString(descriptor.validator.version)
    ) {
      issues.push('validator')
    }
  }
  if (typeof descriptor.verified !== 'boolean') issues.push('verified')
  if (!isPlainObject(descriptor.source)) issues.push('source')
  if (descriptor.digest !== computeCapabilityDigest(descriptor)) issues.push('digest')
  return issues
}

export function createCapabilityRegistry(
  descriptors: readonly CapabilityDescriptor[] = CAPABILITIES,
): CapabilityRegistry {
  const seen = new Set<string>()
  for (const descriptor of descriptors) {
    const issues = capabilityIssues(descriptor)
    if (issues.length > 0) {
      throw new Error(`INVALID_CAPABILITY: ${descriptor.capabilityId} [${issues.join(',')}]`)
    }
    const key = `${descriptor.capabilityId}@${descriptor.version}`
    if (seen.has(key)) throw new Error(`CAPABILITY_DUPLICATE: ${key}`)
    seen.add(key)
  }
  return makeRegistry(descriptors)
}

export function defaultCapabilityRegistry(): CapabilityRegistry {
  return makeRegistry(CAPABILITIES)
}

export function getCapability(
  capabilityId: string,
  version?: string,
  registry: CapabilityRegistry = defaultCapabilityRegistry(),
): KnowledgeResult<CapabilityDescriptor> {
  return registry.get(capabilityId, version)
}

export function registerCapability(
  registry: CapabilityRegistry,
  descriptor: CapabilityDescriptor,
): KnowledgeResult<CapabilityRegistry> {
  const issues = capabilityIssues(descriptor)
  if (issues.length > 0) {
    return fail('INVALID_CAPABILITY', `能力登记非法：${issues.join(', ')}`, { field: issues[0] ?? 'capability' })
  }
  const existing = registry.get(descriptor.capabilityId, descriptor.version)
  if (existing.ok) {
    return fail(
      'CAPABILITY_DUPLICATE',
      `能力已登记：${descriptor.capabilityId}@${descriptor.version}`,
      { field: 'capabilityId' },
    )
  }
  return ok(makeRegistry([...registry.list(), descriptor]))
}

export interface EgressNotice {
  capabilityId: string
  version: string
  external: boolean
  requiresConfirmation: boolean
  dataScopes: string[]
  message: string
  inputRefs: Ref[]
}

export function describeEgress(
  capabilityId: string,
  inputs: Ref[] = [],
  registry: CapabilityRegistry = defaultCapabilityRegistry(),
): KnowledgeResult<EgressNotice> {
  const capabilityResult = registry.get(capabilityId)
  if (!capabilityResult.ok) return capabilityResult
  const descriptor = capabilityResult.value
  for (const input of inputs) {
    const refCheck = validateRef(input)
    if (!refCheck.ok) {
      return fail('INVALID_SCHEMA', '外发输入引用非法', { field: 'inputs' })
    }
  }
  const external = descriptor.externalEgress
  const dataScopes = external ? [...new Set(descriptor.supports.inputs)].sort() : []
  return ok({
    capabilityId: descriptor.capabilityId,
    version: descriptor.version,
    external,
    requiresConfirmation: external,
    dataScopes,
    message: external
      ? `能力 ${descriptor.capabilityId}@${descriptor.version} 将外发数据范围：${dataScopes.join(', ')}；确认后方可调用`
      : `能力 ${descriptor.capabilityId}@${descriptor.version} 在本地确定性执行，无需外发确认`,
    inputRefs: [...inputs],
  })
}

export interface CapabilityReadiness {
  capabilityId: string
  version: string
  ready: boolean
  adapterId: string | null
  message: string
}

export function checkCapabilityReady(
  capabilityId: string,
  boundAdapters: readonly string[] = [],
  registry: CapabilityRegistry = defaultCapabilityRegistry(),
  version?: string,
): KnowledgeResult<CapabilityReadiness> {
  const capabilityResult = registry.get(capabilityId, version)
  if (!capabilityResult.ok) return capabilityResult
  const descriptor = capabilityResult.value
  if (!descriptor.verified) {
    return fail('CAPABILITY_UNVERIFIED', `能力 ${descriptor.capabilityId}@${descriptor.version} 未核实，不能就绪`, {
      field: 'verified',
    })
  }
  if (descriptor.adapterRequired) {
    if (descriptor.adapterId === null || !boundAdapters.includes(descriptor.adapterId)) {
      return fail('PROVIDER_UNAVAILABLE', `能力 ${descriptor.capabilityId} 需要适配器 ${descriptor.adapterId ?? 'unknown'}，当前未绑定`, {
        field: 'adapterId',
        recovery: '绑定对应 provider 适配器或改用离线/手工路径',
      })
    }
  }
  return ok({
    capabilityId: descriptor.capabilityId,
    version: descriptor.version,
    ready: true,
    adapterId: descriptor.adapterId,
    message: 'capacity ready',
  })
}

export function validatePlanForTemplate(
  template: TemplateDefinition,
  plan: Plan,
  registry: CapabilityRegistry = defaultCapabilityRegistry(),
): TemplatePlanValidationResult {
  const errors: KnowledgeError[] = []
  const missing: MissingDataHint[] = []
  if (!isPlainObject(plan) || !Array.isArray(plan.tasks)) {
    errors.push(kerr('INVALID_SCHEMA', '计划格式非法：缺少 tasks', { field: 'plan' }))
    return { ok: false, errors, missing, template: templateRef(template) }
  }
  for (const rawTask of plan.tasks as unknown[]) {
    if (!isPlainObject(rawTask) || !isNonEmptyString(rawTask.id) || !isNonEmptyString(rawTask.capabilityId)) {
      errors.push(kerr('INVALID_SCHEMA', '计划任务格式非法：缺少 id/capabilityId', { field: 'tasks' }))
      continue
    }
    const task = rawTask as unknown as Task
    if (!Array.isArray(task.checks) || !task.checks.every(isNonEmptyString)) {
      errors.push(
        kerr('INVALID_SCHEMA', `任务 ${task.id} 缺少合法的 checks 数组`, {
          field: `tasks.${task.id}.checks`,
        }),
      )
      continue
    }
    if (!Array.isArray(task.dependsOn) || !Array.isArray(task.targets)) {
      errors.push(
        kerr('INVALID_SCHEMA', `任务 ${task.id} 缺少合法的 dependsOn/targets 数组`, {
          field: `tasks.${task.id}`,
        }),
      )
      continue
    }
    const taskId = task.id
    const capabilityResult = registry.get(task.capabilityId)
    if (!capabilityResult.ok) {
      errors.push(
        kerr('UNKNOWN_CAPABILITY', `任务 ${taskId} 使用未登记能力 ${task.capabilityId}`, {
          field: `tasks.${taskId}.capabilityId`,
        }),
      )
      continue
    }
    const descriptor = capabilityResult.value
    if (!descriptor.verified) {
      errors.push(
        kerr('CAPABILITY_UNVERIFIED', `能力 ${descriptor.capabilityId}@${descriptor.version} 未核实`, {
          field: `tasks.${taskId}.capabilityId`,
        }),
      )
    }
    if (!template.allowedCapabilities.includes(task.capabilityId)) {
      errors.push(
        kerr('CAPABILITY_NOT_ALLOWED', `模板 ${template.definitionId} 不允许能力 ${task.capabilityId}`, {
          field: `tasks.${taskId}.capabilityId`,
        }),
      )
    }
    if (descriptor.effect !== task.effect) {
      errors.push(
        kerr(
          'CAPABILITY_EFFECT_MISMATCH',
          `能力 ${task.capabilityId} 要求 effect=${descriptor.effect}，任务声明 ${task.effect}`,
          { field: `tasks.${taskId}.effect` },
        ),
      )
    }
    for (const check of task.checks) {
      const known = KNOWN_CHECKS.find((definition) => definition.id === check)
      if (!known) {
        errors.push(
          kerr('UNKNOWN_CHECK', `任务 ${taskId} 使用未知检查项 ${check}`, {
            field: `tasks.${taskId}.checks`,
          }),
        )
      } else if (!template.checks.includes(check)) {
        errors.push(
          kerr('UNKNOWN_CHECK', `模板 ${template.definitionId} 未登记检查项 ${check}`, {
            field: `tasks.${taskId}.checks`,
          }),
        )
      }
    }
  }
  return { ok: errors.length === 0, errors, missing, template: templateRef(template) }
}

// ---------------------------------------------------------------------------
// Rules (R07/R09)
// ---------------------------------------------------------------------------

export type RuleId = 'price-tag' | 'subtitle' | 'price-narration' | 'loudness' | 'layer'

export interface RuleRef {
  id: RuleId
  version: string
  digest: string
}

export type RuleCondition =
  | { kind: 'mode'; mode: ProjectMode }
  | {
      kind: 'target-present'
      target: 'price-tag' | 'subtitle' | 'price-narration' | 'audio-clip' | 'overlay-clip'
    }

export interface RuleAlternative {
  id: string
  action: string
  description: string
  requiresConfirmation: boolean
}

export interface RuleAlternativeDef extends RuleAlternative {
  trigger: string
}

export interface RuleDefinition {
  id: RuleId
  version: string
  title: string
  source: RuleSource
  applicableWhen: RuleCondition[]
  reads: string[]
  writes: string[]
  decision: { kind: 'deterministic'; summary: string }
  alternatives: RuleAlternativeDef[]
  thresholds: LocalCandidateThreshold[]
  validator: { id: string; version: string; blocking: boolean; checks: string[] }
  verified: boolean
  digest: string
}

export function computeRuleDigest(rule: Omit<RuleDefinition, 'digest'>): string {
  return digestOfValue({
    schema: 'mixstudio-r3/knowledge/rule/v1',
    id: rule.id,
    version: rule.version,
    title: rule.title,
    source: rule.source,
    applicableWhen: rule.applicableWhen,
    reads: rule.reads,
    writes: rule.writes,
    decision: rule.decision,
    alternatives: rule.alternatives,
    thresholds: rule.thresholds,
    validator: rule.validator,
    verified: rule.verified,
  })
}

function altDef(
  id: string,
  trigger: string,
  action: string,
  description: string,
  requiresConfirmation = true,
): RuleAlternativeDef {
  return { id, trigger, action, description, requiresConfirmation }
}

function thresholdsByIds(ids: string[]): LocalCandidateThreshold[] {
  return ids.map((id) => {
    const found = LOCAL_CANDIDATE_THRESHOLDS.find((threshold) => threshold.id === id)
    if (found === undefined) throw new Error(`UNKNOWN_LOCAL_CANDIDATE_THRESHOLD: ${id}`)
    return found
  })
}

function ruleSkeleton(
  id: RuleId,
  title: string,
  requirements: string[],
  applicableWhen: RuleCondition[],
  reads: string[],
  writes: string[],
  decisionSummary: string,
  alternatives: RuleAlternativeDef[],
  thresholds: LocalCandidateThreshold[],
  validator: { id: string; version: string; blocking: boolean; checks: string[] },
): RuleDefinition {
  const draft: Omit<RuleDefinition, 'digest'> = {
    id,
    version: '1.0.0',
    title,
    source: authoritySource(requirements),
    applicableWhen,
    reads,
    writes,
    decision: { kind: 'deterministic', summary: decisionSummary },
    alternatives,
    thresholds,
    validator,
    verified: true,
  }
  return { ...draft, digest: computeRuleDigest(draft) }
}

const ALT_MANUAL_MASK: RuleAlternative = {
  id: 'manual-mask',
  action: 'manual-mask',
  description: '文字已烘焙进视频时提示人工遮罩，不承诺可直接改字',
  requiresConfirmation: true,
}
const ALT_PARTIAL_REGENERATE: RuleAlternative = {
  id: 'partial-regenerate',
  action: 'partial-regenerate',
  description: '文字已烘焙进视频时提示局部重制该区域',
  requiresConfirmation: true,
}
const ALT_COMPRESS_SCRIPT: RuleAlternative = {
  id: 'compress-script',
  action: 'compress-script',
  description: '旁白超长时先提议压缩文案，不偷偷改总时长',
  requiresConfirmation: true,
}
const ALT_RE_VOICE: RuleAlternative = {
  id: 're-voice',
  action: 're-voice',
  description: '旁白超长时提议重新配音，保持片段时长不变',
  requiresConfirmation: true,
}
const ALT_SPLIT_LINES: RuleAlternative = {
  id: 'split-lines',
  action: 'split-lines',
  description: '字幕超出行数时提议重新断行或分时显示',
  requiresConfirmation: true,
}
const ALT_REDUCE_FONT: RuleAlternative = {
  id: 'reduce-font',
  action: 'reduce-font',
  description: '字幕或价签越界时提议减小字号',
  requiresConfirmation: true,
}
const ALT_REPLACE_OVERLAY: RuleAlternative = {
  id: 'replace-overlay',
  action: 'replace-overlay',
  description: '图层相交时显式选择替换，不暗中覆盖',
  requiresConfirmation: true,
}
const ALT_NEW_TRACK: RuleAlternative = {
  id: 'new-track',
  action: 'new-track',
  description: '图层相交时显式新增轨道',
  requiresConfirmation: true,
}
const ALT_CLAMP_SAFE_AREA: RuleAlternative = {
  id: 'clamp-safe-area',
  action: 'clamp-safe-area',
  description: '图层越界时显式移动到画幅边界内',
  requiresConfirmation: true,
}
const ALT_RESOLVE_LOCK: RuleAlternative = {
  id: 'resolve-lock',
  action: 'resolve-lock',
  description: '锁冲突时显式解除锁定或确认替换，全部差异一并处理',
  requiresConfirmation: true,
}
const ALT_MANUAL_MIX: RuleAlternative = {
  id: 'manual-mix-adjust',
  action: 'manual-mix-adjust',
  description: '响度校验不通过时人工调整混音参数',
  requiresConfirmation: true,
}

export const RULES: readonly RuleDefinition[] = [
  ruleSkeleton(
    'price-tag',
    '价签确定性排版与价格事实一致',
    ['R07', 'R09'],
    [
      { kind: 'mode', mode: 'audio-visual' },
      { kind: 'target-present', target: 'price-tag' },
    ],
    ['product.price', 'product.name', 'clip.transforms.x', 'clip.transforms.y', 'clip.transforms.fontPx', 'spec.width', 'spec.height'],
    [
      'clip.transforms.priceText',
      'clip.transforms.priceCurrency',
      'clip.transforms.priceMinorUnits',
      'clip.transforms.layout',
    ],
    '将 product.price 以 currency+minorUnits 确定性排版写入价签图层，按画幅边界计算布局（不强制未核实安全区）',
    [
      altDef('manual-mask', 'baked-text', 'manual-mask', ALT_MANUAL_MASK.description),
      altDef('partial-regenerate', 'baked-text', 'partial-regenerate', ALT_PARTIAL_REGENERATE.description),
      altDef('clamp-safe-area', 'out-of-bounds', 'clamp-safe-area', ALT_CLAMP_SAFE_AREA.description),
      altDef('reduce-font', 'out-of-bounds', 'reduce-font', ALT_REDUCE_FONT.description),
      altDef('resolve-lock', 'locked', 'resolve-lock', ALT_RESOLVE_LOCK.description),
    ],
    [],
    { id: 'price-tag-text', version: '1.0.0', blocking: true, checks: ['price-tag-text'] },
  ),
  ruleSkeleton(
    'subtitle',
    '字幕确定性排版、含价替换与越界处理',
    ['R07', 'R09'],
    [
      { kind: 'mode', mode: 'audio-visual' },
      { kind: 'target-present', target: 'subtitle' },
    ],
    [
      'product.price',
      'subtitle.text',
      'subtitle.language',
      'clip.transforms.fontPx',
      'clip.transforms.bottomPx',
      'spec.width',
      'spec.height',
    ],
    ['clip.transforms.subtitleText', 'clip.transforms.subtitleLayout'],
    '按画幅几何确定性断行并替换 {{product.price}}，越界只给替代方案（不强制固定行数或安全区）',
    [
      altDef('split-lines', 'subtitle-overflow', 'split-lines', ALT_SPLIT_LINES.description),
      altDef('reduce-font', 'subtitle-overflow', 'reduce-font', ALT_REDUCE_FONT.description),
      altDef('manual-mask', 'baked-text', 'manual-mask', ALT_MANUAL_MASK.description),
      altDef('partial-regenerate', 'baked-text', 'partial-regenerate', ALT_PARTIAL_REGENERATE.description),
      altDef('resolve-lock', 'locked', 'resolve-lock', ALT_RESOLVE_LOCK.description),
    ],
    [],
    { id: 'subtitle-in-frame', version: '1.0.0', blocking: true, checks: ['subtitle-in-frame'] },
  ),
  ruleSkeleton(
    'price-narration',
    '含价旁白脚本走 TTS，缺名提示，超长不改时长',
    ['R04', 'R07'],
    [{ kind: 'target-present', target: 'price-narration' }],
    ['product.price', 'product.name', 'narration.template', 'clip.transforms.maxChars', 'clip.span'],
    ['clip.transforms.script', 'clip.transforms.priceText', 'clip.transforms.requiresTts'],
    '用商品名与 price.spokenText 生成确定性旁白脚本并要求重走 TTS；超长只提出压缩或重新配音',
    [
      altDef('compress-script', 'narration-overlong', 'compress-script', ALT_COMPRESS_SCRIPT.description),
      altDef('re-voice', 'narration-overlong', 're-voice', ALT_RE_VOICE.description),
      altDef('resolve-lock', 'locked', 'resolve-lock', ALT_RESOLVE_LOCK.description),
    ],
    [],
    { id: 'price-consistency', version: '1.0.0', blocking: true, checks: ['price-consistency'] },
  ),
  ruleSkeleton(
    'loudness',
    '旁白优先的铺底响度与峰值校验',
    ['R07', 'R09'],
    [{ kind: 'target-present', target: 'audio-clip' }],
    ['clip.role', 'clip.trackId', 'clip.transforms.gainDb', 'clip.constraints', 'clip.span', 'metrics'],
    ['clip.transforms.gainDb', 'metrics.integratedLufs', 'metrics.truePeakDbfs'],
    '按显式 loudnessPolicy 的铺底目标与容差决策压低增益；未提供策略时返回本地候选 unknown/review，不把候选阈值标成 L3 事实',
    [
      altDef('manual-mix-adjust', 'metrics-fail', 'manual-mix-adjust', ALT_MANUAL_MIX.description),
      altDef('resolve-lock', 'locked', 'resolve-lock', ALT_RESOLVE_LOCK.description),
    ],
    thresholdsByIds([
      'loudness.integratedLufsTarget',
      'loudness.integratedLufsTolerance',
      'loudness.truePeakCeiling',
      'loudness.musicDuckGain',
      'loudness.ambienceDuckGain',
      'loudness.duckTolerance',
    ]),
    { id: 'loudness', version: '1.0.0', blocking: true, checks: ['loudness', 'peak-level'] },
  ),
  ruleSkeleton(
    'layer',
    '图层边界、重叠与纯音频隐藏视觉组',
    ['R01', 'R05', 'R07'],
    [
      { kind: 'mode', mode: 'audio-visual' },
      { kind: 'target-present', target: 'overlay-clip' },
    ],
    ['clip.role', 'clip.transforms', 'clip.trackId', 'spec.width', 'spec.height'],
    ['clip.transforms.layout'],
    '按画幅边界确定性计算图层矩形（不强制未核实安全区）；重叠时必须显式替换或新增轨；纯音频工程拒绝视觉图层',
    [
      altDef('replace-overlay', 'layer-overlap', 'replace-overlay', ALT_REPLACE_OVERLAY.description),
      altDef('new-track', 'layer-overlap', 'new-track', ALT_NEW_TRACK.description),
      altDef('clamp-safe-area', 'layer-out-of-bounds', 'clamp-safe-area', ALT_CLAMP_SAFE_AREA.description),
      altDef('reduce-font', 'layer-out-of-bounds', 'reduce-font', ALT_REDUCE_FONT.description),
      altDef('resolve-lock', 'locked', 'resolve-lock', ALT_RESOLVE_LOCK.description),
    ],
    [],
    { id: 'layer-placement', version: '1.0.0', blocking: true, checks: ['layer-bounds', 'layer-overlap'] },
  ),
]

function mustRule(ruleId: string): RuleDefinition {
  const found = RULES.find((rule) => rule.id === ruleId)
  if (!found) throw new Error(`UNKNOWN_RULE: ${String(ruleId)}`)
  return found
}

export function getRule(ruleId: string, version?: string): KnowledgeResult<RuleDefinition> {
  const found = RULES.find((rule) => rule.id === ruleId)
  if (!found) {
    return fail('UNKNOWN_RULE', `未知规则 ${String(ruleId)}`, {
      field: 'ruleId',
      recovery: '使用 RULES 查看已登记规则',
    })
  }
  if (version !== undefined && found.version !== version) {
    return fail('RULE_VERSION_MISMATCH', `规则版本不符：${ruleId} 期望 ${version}，实际 ${found.version}`, {
      field: 'version',
    })
  }
  return ok(found)
}

function ruleRefOf(rule: RuleDefinition): RuleRef {
  return { id: rule.id, version: rule.version, digest: rule.digest }
}

export interface LoudnessPolicy {
  musicTargetGainDb: number
  ambienceTargetGainDb: number
  toleranceDb: number
}

export interface RuleContext {
  spec: ProjectSpec
  facts: Record<string, FactValue>
  clips: Clip[]
  links: Link[]
  selection?: Span
  lockedScopes?: string[]
  layerTexts?: Record<string, string>
  speechEstimates?: Record<string, number>
  loudnessPolicy?: LoudnessPolicy
}

export interface FieldWrite {
  target: string
  field: string
  value: JsonValue
}

export interface RuleConflict {
  target: string
  scopeToken: string
  reason: string
}

export interface ReviewHint {
  target: string
  field: string
  message: string
  hard: false
}

export type RuleEvaluation =
  | {
      ok: true
      status: 'applied'
      rule: RuleRef
      writes: FieldWrite[]
      reviewHints: ReviewHint[]
      alternatives: RuleAlternative[]
      evidence: JsonObject
    }
  | { ok: true; status: 'not-applicable'; rule: RuleRef; unmet: RuleCondition[] }
  | { ok: false; status: 'missing-data'; rule: RuleRef; missing: MissingDataHint[] }
  | {
      ok: false
      status: 'requires-review'
      rule: RuleRef
      writes: FieldWrite[]
      alternatives: RuleAlternative[]
      hints: string[]
      evidence: JsonObject
    }
  | {
      ok: false
      status: 'conflict'
      rule: RuleRef
      conflicts: RuleConflict[]
      writes: FieldWrite[]
      missing: MissingDataHint[]
    }
  | { ok: false; status: 'invalid'; rule: RuleRef; errors: KnowledgeError[] }

export interface PriceDisplay {
  currency: string
  minorUnits: number
  text: string
  spokenText: string
}

const CURRENCY_SYMBOLS: Record<string, string> = {
  CNY: '¥',
  USD: '$',
  EUR: '€',
  GBP: '£',
  JPY: '¥',
}
const ZERO_DECIMAL_CURRENCIES = new Set(['JPY', 'KRW'])

function groupDigits(digits: string): string {
  let out = ''
  for (let index = 0; index < digits.length; index += 1) {
    const fromRight = digits.length - index
    if (index > 0 && fromRight % 3 === 0) out += ','
    out += digits[index] ?? ''
  }
  return out
}

export function formatPriceFact(value: PriceFactValue): KnowledgeResult<PriceDisplay> {
  if (!isPlainObject(value) || value.kind !== 'price') {
    return fail('INVALID_PRICE_FACT', '价格事实必须为 { kind: "price", currency, minorUnits }')
  }
  const schemaCheck = validateRawJson('PriceFactValue', JSON.stringify(value))
  if (!schemaCheck.ok) {
    const first = schemaCheck.errors[0]
    const extra: Omit<KnowledgeError, 'code' | 'message'> = {}
    if (first?.detail !== undefined) extra.detail = first.detail
    return fail('INVALID_PRICE_FACT', '价格事实不符合 A02 契约 (currency + minorUnits)', extra)
  }
  const currency = value.currency
  const minorUnits = value.minorUnits
  const digits = ZERO_DECIMAL_CURRENCIES.has(currency) ? 0 : 2
  const divisor = digits === 0 ? 1 : 100
  const major = Math.floor(minorUnits / divisor)
  const minor = minorUnits % divisor
  const fraction = digits === 0 ? '' : String(minor).padStart(digits, '0')
  const symbol = CURRENCY_SYMBOLS[currency]
  const prefix = symbol !== undefined ? symbol : `${currency} `
  const text = `${prefix}${groupDigits(String(major))}${digits === 0 ? '' : `.${fraction}`}`
  let spokenText: string
  if (currency === 'CNY') {
    spokenText = minor === 0 ? `${major}元` : `${major}元${String(minor).padStart(2, '0')}分`
  } else if (currency === 'JPY') {
    spokenText = `${major}日元`
  } else {
    spokenText = `${currency} ${major}${digits === 0 ? '' : `.${fraction}`}`
  }
  return ok({ currency, minorUnits, text, spokenText })
}

export function validatePriceFactRaw(rawText: string): KnowledgeResult<PriceFactValue> {
  const parsed = parseContractJson(rawText)
  if (!parsed.ok) {
    const first = parsed.errors[0]
    const extra: Omit<KnowledgeError, 'code' | 'message'> = {}
    if (first?.detail !== undefined) extra.detail = first.detail
    return fail(first?.code ?? 'INVALID_SCHEMA', '价格事实原始 JSON 非法', extra)
  }
  const schemaCheck = validateRawJson('PriceFactValue', rawText)
  if (!schemaCheck.ok) {
    const first = schemaCheck.errors[0]
    const extra: Omit<KnowledgeError, 'code' | 'message'> = {}
    if (first?.detail !== undefined) extra.detail = first.detail
    return fail(first?.code ?? 'INVALID_SCHEMA', '价格事实不符合 A02 契约', extra)
  }
  return ok(parsed.value as PriceFactValue)
}

interface ParsedPriceToken {
  raw: string
  currency: string
  minorUnits: number
}

type PriceTokenScan = { ok: true; tokens: ParsedPriceToken[] } | { ok: false; detail: string }

interface RawPriceMatch {
  index: number
  end: number
  raw: string
  marker?: string
  numberText?: string
  suffix?: string
  fenText?: string
}

function collectRawPriceMatches(text: string): RawPriceMatch[] {
  const matches: RawPriceMatch[] = []
  const prefixPattern = /(CNY|USD|EUR|GBP|JPY|¥|￥|\$|€|£)\s*([0-9]+(?:[.,][0-9]+)*)/gu
  for (const match of text.matchAll(prefixPattern)) {
    const marker = match[1]
    const numberText = match[2]
    if (marker === undefined || numberText === undefined || match.index === undefined) continue
    matches.push({
      index: match.index,
      end: match.index + match[0].length,
      raw: match[0],
      marker,
      numberText,
    })
  }
  const suffixPattern = /([0-9]+(?:[.,][0-9]+)*)\s*(元(?:\s*([0-9]{1,2})\s*分)?|日元)/gu
  for (const match of text.matchAll(suffixPattern)) {
    const numberText = match[1]
    const suffix = match[2]
    if (numberText === undefined || suffix === undefined || match.index === undefined) continue
    const entry: RawPriceMatch = {
      index: match.index,
      end: match.index + match[0].length,
      raw: match[0],
      numberText,
      suffix,
    }
    if (match[3] !== undefined) entry.fenText = match[3]
    matches.push(entry)
  }
  matches.sort((left, right) => left.index - right.index || right.end - left.end)
  const chosen: RawPriceMatch[] = []
  let consumedUntil = -1
  for (const match of matches) {
    if (match.index < consumedUntil) continue
    chosen.push(match)
    consumedUntil = match.end
  }
  return chosen
}

function parseNumberParts(
  numberText: string,
): { ok: true; majorText: string; fractionDigits: number; fractionText: string } | { ok: false; detail: string } {
  if (!/^[0-9]+(?:[.,][0-9]+)*$/u.test(numberText)) return { ok: false, detail: 'malformed-price-number' }
  const dotParts = numberText.split('.')
  if (dotParts.length > 2) return { ok: false, detail: 'malformed-price-number' }
  let majorText = dotParts[0] ?? ''
  const fractionText = dotParts[1] ?? ''
  if (majorText.includes(',')) {
    if (!/^[0-9]{1,3}(?:,[0-9]{3})*$/u.test(majorText)) return { ok: false, detail: 'invalid-price-grouping' }
    majorText = majorText.replace(/,/gu, '')
  }
  if (majorText.length === 0 || !/^[0-9]+$/u.test(majorText)) return { ok: false, detail: 'malformed-price-number' }
  if (fractionText.length > 0 && !/^[0-9]+$/u.test(fractionText)) {
    return { ok: false, detail: 'malformed-price-number' }
  }
  return { ok: true, majorText, fractionDigits: fractionText.length, fractionText }
}

function scaledMinorUnits(majorText: string, fractionText: string, minorDigits: number): number | null {
  const major = Number(majorText)
  if (!Number.isSafeInteger(major)) return null
  if (fractionText.length > minorDigits) return null
  const padded = minorDigits === 0 ? '' : fractionText.padEnd(minorDigits, '0')
  const factor = 10 ** minorDigits
  const minor = major * factor + (padded.length === 0 ? 0 : Number(padded))
  return Number.isSafeInteger(minor) ? minor : null
}

function currencyForPrefixMarker(marker: string, factCurrency: string): string | null {
  if (marker === 'CNY' || marker === 'USD' || marker === 'EUR' || marker === 'GBP' || marker === 'JPY') {
    return marker
  }
  if (marker === '$') return 'USD'
  if (marker === '€') return 'EUR'
  if (marker === '£') return 'GBP'
  if (marker === '¥' || marker === '￥') {
    return factCurrency === 'JPY' ? 'JPY' : factCurrency === 'CNY' ? 'CNY' : 'CNY'
  }
  return null
}

function parseRawPriceMatch(match: RawPriceMatch, factCurrency: string): ParsedPriceToken | string {
  const numberText = match.numberText
  if (numberText === undefined) return 'malformed-price-token'
  const parts = parseNumberParts(numberText)
  if (!parts.ok) return parts.detail
  if (match.marker !== undefined) {
    const currency = currencyForPrefixMarker(match.marker, factCurrency)
    if (currency === null) return 'unknown-currency-marker'
    const digits = currency === 'JPY' ? 0 : 2
    if (parts.fractionDigits > digits) return 'invalid-price-precision'
    const minorUnits = scaledMinorUnits(parts.majorText, parts.fractionText, digits)
    if (minorUnits === null) return 'price-overflow'
    return { raw: match.raw, currency, minorUnits }
  }
  if (match.suffix === '日元') {
    if (parts.fractionDigits !== 0) return 'invalid-price-precision'
    const minorUnits = scaledMinorUnits(parts.majorText, '', 0)
    if (minorUnits === null) return 'price-overflow'
    return { raw: match.raw, currency: 'JPY', minorUnits }
  }
  if (match.suffix !== undefined && match.suffix.startsWith('元')) {
    if (match.fenText !== undefined) {
      if (parts.fractionDigits !== 0) return 'invalid-price-precision'
      const major = Number(parts.majorText)
      if (!Number.isSafeInteger(major)) return 'price-overflow'
      const fen = Number(match.fenText)
      if (!Number.isSafeInteger(fen) || fen < 0 || fen > 99) return 'invalid-price-precision'
      const minorUnits = major * 100 + fen
      if (!Number.isSafeInteger(minorUnits)) return 'price-overflow'
      return { raw: match.raw, currency: 'CNY', minorUnits }
    }
    if (parts.fractionDigits > 2) return 'invalid-price-precision'
    const minorUnits = scaledMinorUnits(parts.majorText, parts.fractionText, 2)
    if (minorUnits === null) return 'price-overflow'
    return { raw: match.raw, currency: 'CNY', minorUnits }
  }
  return 'malformed-price-token'
}

function scanPriceTokens(text: string, factCurrency: string): PriceTokenScan {
  if (typeof text !== 'string') return { ok: false, detail: 'rendered-not-string' }
  const matches = collectRawPriceMatches(text)
  const tokens: ParsedPriceToken[] = []
  for (const match of matches) {
    const before = match.index > 0 ? text[match.index - 1] : undefined
    const after = match.end < text.length ? text[match.end] : undefined
    if (before !== undefined && /[0-9A-Za-z.,]/u.test(before)) {
      return { ok: false, detail: 'price-token-boundary' }
    }
    if (after !== undefined && /[0-9A-Za-z]/u.test(after)) {
      return { ok: false, detail: 'price-token-boundary' }
    }
    const parsed = parseRawPriceMatch(match, factCurrency)
    if (typeof parsed === 'string') return { ok: false, detail: parsed }
    tokens.push(parsed)
  }
  return { ok: true, tokens }
}

function validateRenderedPriceTokens(
  fact: PriceFactValue,
  renderedText: string,
): { status: OutcomeStatus; detail: string } {
  const scan = scanPriceTokens(renderedText, fact.currency)
  if (!scan.ok) return { status: 'fail', detail: scan.detail }
  if (scan.tokens.length === 0) return { status: 'fail', detail: 'missing-price-token' }
  for (const token of scan.tokens) {
    if (token.currency !== fact.currency) return { status: 'fail', detail: 'price-token-currency-mismatch' }
    if (token.minorUnits !== fact.minorUnits) return { status: 'fail', detail: 'price-token-value-mismatch' }
  }
  return { status: 'pass', detail: 'price-tokens-match-fact' }
}

function isAudioVisualSpec(spec: ProjectSpec): spec is AudioVisualProjectSpec {
  return spec.mode === 'audio-visual'
}

function numberField(record: JsonObject, key: string): number | undefined {
  const value = record[key]
  return typeof value === 'number' && Number.isFinite(value) ? value : undefined
}

function stringField(record: JsonObject, key: string): string | undefined {
  const value = record[key]
  return typeof value === 'string' ? value : undefined
}

function charWidth(fontPx: number): number {
  return Math.ceil((fontPx * 3) / 5)
}

function lineHeight(fontPx: number): number {
  return Math.ceil((fontPx * 6) / 5)
}

function wrapText(text: string, maxChars: number): string[] {
  const chars = Array.from(text)
  if (chars.length === 0) return ['']
  const lines: string[] = []
  for (let index = 0; index < chars.length; index += maxChars) {
    lines.push(chars.slice(index, index + maxChars).join(''))
  }
  return lines
}

function isBakedClip(clip: Clip): boolean {
  return clip.transforms.bakedText === true || clip.constraints.includes('baked-text')
}

function isLockedClip(clip: Clip, context: RuleContext): boolean {
  return clip.locked || (context.lockedScopes ?? []).includes(`clip:${clip.id}`)
}

interface TargetInfo {
  clip: Clip
  hard: boolean
  span: Span
}

function priceLinks(links: Link[], fromId: string): Link[] {
  return links.filter((link) => link.from === fromId && link.field === 'product.price')
}

function subtitleTemplateText(context: RuleContext, clip: Clip): string | null {
  const fact = context.facts['subtitle.text']
  if (fact !== undefined && isPlainObject(fact) && fact.kind === 'text' && typeof fact.text === 'string') {
    return fact.text
  }
  const transform = clip.transforms.subtitleText
  return typeof transform === 'string' ? transform : null
}

function isNarrationClip(clip: Clip): boolean {
  return (
    clip.role === 'audio' &&
    (hasConstraint(clip, 'price-spoken-matches-fact') || hasConstraint(clip, 'narration'))
  )
}

function isMusicBed(clip: Clip): boolean {
  return (
    hasConstraint(clip, 'music-bed') ||
    clip.trackId.startsWith('track-music') ||
    clip.trackId.startsWith('track-audio-music')
  )
}

function isPriceTagTargetClip(clip: Clip, links: Link[]): boolean {
  const linked = priceLinks(links, clip.id).length > 0
  if (clip.role === 'overlay') {
    return hasConstraint(clip, 'price-consistent-with-fact') || linked
  }
  return linked
}

function isSubtitleTargetClip(clip: Clip, context: RuleContext): boolean {
  if (clip.role !== 'overlay') return false
  if (
    hasConstraint(clip, 'subtitle-within-frame') ||
    hasConstraint(clip, 'price-in-subtitle') ||
    context.links.some((link) => link.from === clip.id && link.field === 'subtitle.source')
  ) {
    return true
  }
  if (isPriceTagTargetClip(clip, context.links)) return false
  if (typeof clip.transforms.subtitleText === 'string') return true
  const fact = context.facts['subtitle.text']
  return (
    fact !== undefined &&
    isPlainObject(fact) &&
    fact.kind === 'text' &&
    typeof fact.text === 'string' &&
    fact.text.includes('{{product.price}}')
  )
}

function subtitleIsPriceDependent(context: RuleContext, clip: Clip): boolean {
  if (hasConstraint(clip, 'price-in-subtitle')) return true
  const text = subtitleTemplateText(context, clip)
  if (text !== null && text.includes('{{product.price}}')) return true
  return priceLinks(context.links, clip.id).some((link) => link.hard)
}

function rawTargets(
  target: 'price-tag' | 'subtitle' | 'price-narration' | 'audio-clip' | 'overlay-clip',
  context: RuleContext,
): Clip[] {
  switch (target) {
    case 'price-tag':
      return context.clips.filter((clip) => isPriceTagTargetClip(clip, context.links))
    case 'subtitle':
      return context.clips.filter((clip) => isSubtitleTargetClip(clip, context))
    case 'price-narration':
      return context.clips.filter(
        (clip) => clip.role === 'audio' && hasConstraint(clip, 'price-spoken-matches-fact'),
      )
    case 'audio-clip':
      return context.clips.filter((clip) => clip.role === 'audio')
    case 'overlay-clip':
      return context.clips.filter((clip) => clip.role === 'overlay')
  }
}

function conditionMet(condition: RuleCondition, context: RuleContext): boolean {
  if (condition.kind === 'mode') return context.spec.mode === condition.mode
  return rawTargets(condition.target, context).length > 0
}

function priceTagTargets(context: RuleContext): TargetInfo[] {
  const targets: TargetInfo[] = []
  const selection = context.selection
  for (const clip of rawTargets('price-tag', context)) {
    const links = priceLinks(context.links, clip.id)
    const constraint = hasConstraint(clip, 'price-consistent-with-fact')
    const hard = links.length > 0 ? links.some((link) => link.hard) : constraint
    const linkSpans = links
      .map((link) => link.span)
      .filter((span): span is Span => span !== undefined)
    const spans = linkSpans.length > 0 ? linkSpans : [clip.span]
    if (selection !== undefined && !spans.some((span) => spansOverlap(span, selection))) {
      continue
    }
    const span = linkSpans[0] ?? clip.span
    targets.push({ clip, hard, span })
  }
  return targets
}

function subtitleTargets(context: RuleContext): TargetInfo[] {
  const targets: TargetInfo[] = []
  for (const clip of rawTargets('subtitle', context)) {
    if (context.selection !== undefined && !spansOverlap(clip.span, context.selection)) continue
    targets.push({ clip, hard: subtitleIsPriceDependent(context, clip), span: clip.span })
  }
  return targets
}

function narrationTargets(context: RuleContext): TargetInfo[] {
  const targets: TargetInfo[] = []
  for (const clip of rawTargets('price-narration', context)) {
    if (context.selection !== undefined && !spansOverlap(clip.span, context.selection)) continue
    targets.push({ clip, hard: true, span: clip.span })
  }
  return targets
}

function overlayTargets(context: RuleContext): TargetInfo[] {
  const targets: TargetInfo[] = []
  for (const clip of rawTargets('overlay-clip', context)) {
    if (context.selection !== undefined && !spansOverlap(clip.span, context.selection)) continue
    targets.push({ clip, hard: true, span: clip.span })
  }
  return targets
}

function pushAlternatives(list: RuleAlternative[], items: RuleAlternative[]): void {
  for (const item of items) {
    if (!list.some((existing) => existing.id === item.id)) list.push(item)
  }
}

function evaluatePriceTag(rule: RuleDefinition, context: RuleContext): RuleEvaluation {
  const ref = ruleRefOf(rule)
  const targets = priceTagTargets(context)
  if (targets.length === 0) {
    return { ok: true, status: 'not-applicable', rule: ref, unmet: [{ kind: 'target-present', target: 'price-tag' }] }
  }
  if (!isAudioVisualSpec(context.spec)) {
    return {
      ok: false,
      status: 'invalid',
      rule: ref,
      errors: [kerr('VISUAL_CLIP_IN_AUDIO_PROJECT', '纯音频工程不能包含价签图层', { field: 'clips' })],
    }
  }
  const spec = context.spec
  const lockedConflicts: RuleConflict[] = []
  for (const target of targets) {
    if (target.hard && isLockedClip(target.clip, context)) {
      lockedConflicts.push({
        target: `clip:${target.clip.id}`,
        scopeToken: `clip:${target.clip.id}`,
        reason: 'locked',
      })
    }
  }
  const priceFact = context.facts['product.price']
  if (!isPriceFact(priceFact)) {
    const hint = missingHint(
      'MISSING_PRODUCT_PRICE',
      'fact',
      '缺少商品售价事实，无法更新价签',
      '设置 product.price：{ kind: "price", currency, minorUnits }',
      'product.price',
    )
    if (lockedConflicts.length > 0) {
      return { ok: false, status: 'conflict', rule: ref, conflicts: lockedConflicts, writes: [], missing: [hint] }
    }
    return { ok: false, status: 'missing-data', rule: ref, missing: [hint] }
  }
  const displayResult = formatPriceFact(priceFact)
  if (!displayResult.ok) {
    return { ok: false, status: 'invalid', rule: ref, errors: [displayResult.error] }
  }
  const display = displayResult.value
  const writes: FieldWrite[] = []
  const alternatives: RuleAlternative[] = []
  const hints: string[] = []
  const reviewHints: ReviewHint[] = []
  let requiresReview = false
  let bakedFlag = false

  for (const target of targets) {
    const clip = target.clip
    if (!target.hard) {
      reviewHints.push({
        target: `clip:${clip.id}`,
        field: 'product.price',
        message: '软参考，仅提示复核，不进入受影响批次',
        hard: false,
      })
      continue
    }
    if (isBakedClip(clip)) {
      bakedFlag = true
      pushAlternatives(alternatives, [ALT_MANUAL_MASK, ALT_PARTIAL_REGENERATE])
      hints.push(`clip:${clip.id} 文字已烘焙进视频，提示人工遮罩或局部重制，不承诺直接改字`)
      continue
    }
    const x = numberField(clip.transforms, 'x')
    const y = numberField(clip.transforms, 'y')
    const fontPx = numberField(clip.transforms, 'fontPx')
    if (x === undefined || y === undefined || fontPx === undefined || fontPx <= 0) {
      const hint = missingHint(
        'MISSING_LAYER_GEOMETRY',
        'geometry',
        `价签片段 ${clip.id} 缺少布局参数 x/y/fontPx`,
        '为片段补充 transforms.x/y/fontPx',
        `clip:${clip.id}.transforms`,
      )
      if (lockedConflicts.length > 0) {
        return { ok: false, status: 'conflict', rule: ref, conflicts: lockedConflicts, writes, missing: [hint] }
      }
      return { ok: false, status: 'missing-data', rule: ref, missing: [hint] }
    }
    const width = unicodeLength(display.text) * charWidth(fontPx)
    const height = lineHeight(fontPx)
    const inFrame = x >= 0 && y >= 0 && x + width <= spec.width && y + height <= spec.height
    if (!inFrame) {
      requiresReview = true
      pushAlternatives(alternatives, [ALT_CLAMP_SAFE_AREA, ALT_REDUCE_FONT])
      hints.push(`clip:${clip.id} 价签超出画幅边界`)
      continue
    }
    writes.push(
      { target: `clip:${clip.id}`, field: 'transforms.priceText', value: display.text },
      { target: `clip:${clip.id}`, field: 'transforms.priceCurrency', value: display.currency },
      { target: `clip:${clip.id}`, field: 'transforms.priceMinorUnits', value: display.minorUnits },
      {
        target: `clip:${clip.id}`,
        field: 'transforms.layout',
        value: { x, y, width, height },
      },
    )
  }

  const evidence: JsonObject = {
    priceText: display.text,
    targets: targets.length,
    hardTargets: targets.filter((target) => target.hard).length,
  }
  if (lockedConflicts.length > 0) {
    return { ok: false, status: 'conflict', rule: ref, conflicts: lockedConflicts, writes, missing: [] }
  }
  if (requiresReview || bakedFlag) {
    return {
      ok: false,
      status: 'requires-review',
      rule: ref,
      writes,
      alternatives,
      hints,
      evidence: { ...evidence, reason: bakedFlag ? 'baked-text' : 'layer-out-of-bounds' },
    }
  }
  return { ok: true, status: 'applied', rule: ref, writes, reviewHints, alternatives: [], evidence }
}

function evaluateSubtitle(rule: RuleDefinition, context: RuleContext): RuleEvaluation {
  const ref = ruleRefOf(rule)
  const targets = subtitleTargets(context)
  if (targets.length === 0) {
    return { ok: true, status: 'not-applicable', rule: ref, unmet: [{ kind: 'target-present', target: 'subtitle' }] }
  }
  if (!isAudioVisualSpec(context.spec)) {
    return {
      ok: false,
      status: 'invalid',
      rule: ref,
      errors: [kerr('VISUAL_CLIP_IN_AUDIO_PROJECT', '纯音频工程不能包含字幕图层', { field: 'clips' })],
    }
  }
  const spec = context.spec
  const lockedConflicts: RuleConflict[] = targets
    .filter((target) => isLockedClip(target.clip, context))
    .map((target) => ({
      target: `clip:${target.clip.id}`,
      scopeToken: `clip:${target.clip.id}`,
      reason: 'locked',
    }))
  const priceFact = context.facts['product.price']
  const anyPriceNeed = targets.some((target) => subtitleIsPriceDependent(context, target.clip))
  let display: PriceDisplay | null = null
  if (anyPriceNeed) {
    if (!isPriceFact(priceFact)) {
      const hint = missingHint(
        'MISSING_PRODUCT_PRICE',
        'fact',
        '含价字幕需要商品售价事实',
        '设置 product.price：{ kind: "price", currency, minorUnits }',
        'product.price',
      )
      if (lockedConflicts.length > 0) {
        return { ok: false, status: 'conflict', rule: ref, conflicts: lockedConflicts, writes: [], missing: [hint] }
      }
      return { ok: false, status: 'missing-data', rule: ref, missing: [hint] }
    }
    const displayResult = formatPriceFact(priceFact)
    if (!displayResult.ok) {
      return { ok: false, status: 'invalid', rule: ref, errors: [displayResult.error] }
    }
    display = displayResult.value
  }

  const writes: FieldWrite[] = []
  const alternatives: RuleAlternative[] = []
  const hints: string[] = []
  let requiresReview = false
  let bakedFlag = false
  const renderedTexts: string[] = []

  for (const target of targets) {
    const clip = target.clip
    const rawText = subtitleTemplateText(context, clip)
    if (rawText === null) {
      const hint = missingHint(
        'MISSING_SUBTITLE_TEXT',
        'text',
        '字幕片段缺少字幕文本',
        '设置 subtitle.text 文本事实或片段 transforms.subtitleText',
        'subtitle.text',
      )
      if (lockedConflicts.length > 0) {
        return { ok: false, status: 'conflict', rule: ref, conflicts: lockedConflicts, writes, missing: [hint] }
      }
      return { ok: false, status: 'missing-data', rule: ref, missing: [hint] }
    }
    if (isBakedClip(clip)) {
      bakedFlag = true
      pushAlternatives(alternatives, [ALT_MANUAL_MASK, ALT_PARTIAL_REGENERATE])
      hints.push(`clip:${clip.id} 字幕已烘焙进视频，提示人工遮罩或局部重制，不承诺直接改字`)
      continue
    }
    let rendered = rawText
    if (display !== null) rendered = rendered.split('{{product.price}}').join(display.text)
    renderedTexts.push(rendered)
    const fontPx = numberField(clip.transforms, 'fontPx')
    const bottomPx = numberField(clip.transforms, 'bottomPx')
    if (fontPx === undefined || fontPx <= 0 || bottomPx === undefined || bottomPx < 0) {
      const hint = missingHint(
        'MISSING_LAYER_GEOMETRY',
        'geometry',
        `字幕片段 ${clip.id} 缺少布局参数 fontPx/bottomPx`,
        '为片段补充 transforms.fontPx 与 transforms.bottomPx',
        `clip:${clip.id}.transforms`,
      )
      if (lockedConflicts.length > 0) {
        return { ok: false, status: 'conflict', rule: ref, conflicts: lockedConflicts, writes, missing: [hint] }
      }
      return { ok: false, status: 'missing-data', rule: ref, missing: [hint] }
    }
    const cw = charWidth(fontPx)
    const maxCharsPerLine = Math.max(1, Math.floor(spec.width / cw))
    const lines = wrapText(rendered, maxCharsPerLine)
    const lh = lineHeight(fontPx)
    const maxLines = Math.max(1, Math.floor((spec.height - bottomPx) / lh))
    const width = Math.max(...lines.map((line) => unicodeLength(line))) * cw
    const height = lh * lines.length
    const x = 0
    const y = spec.height - bottomPx - height
    const overflow =
      lines.length > maxLines ||
      lines.some((line) => unicodeLength(line) > maxCharsPerLine) ||
      x + width > spec.width ||
      y < 0 ||
      y + height > spec.height
    if (overflow) {
      requiresReview = true
      pushAlternatives(alternatives, [ALT_SPLIT_LINES, ALT_REDUCE_FONT])
      hints.push(`clip:${clip.id} 字幕超出画幅几何可容纳范围，需显式选择重新断行或减小字号`)
      continue
    }
    const layout: SubtitleLayout = {
      lines,
      fontPx,
      maxCharsPerLine,
      maxLines,
      x,
      y,
      width,
      height,
    }
    writes.push(
      { target: `clip:${clip.id}`, field: 'transforms.subtitleText', value: rendered },
      {
        target: `clip:${clip.id}`,
        field: 'transforms.subtitleLayout',
        value: layout as unknown as JsonValue,
      },
    )
  }

  const evidence: JsonObject = {
    subtitleClips: targets.length,
    renderedTexts,
  }
  if (lockedConflicts.length > 0) {
    return { ok: false, status: 'conflict', rule: ref, conflicts: lockedConflicts, writes, missing: [] }
  }
  if (requiresReview || bakedFlag) {
    return {
      ok: false,
      status: 'requires-review',
      rule: ref,
      writes,
      alternatives,
      hints,
      evidence: { ...evidence, reason: bakedFlag ? 'baked-text' : 'subtitle-overflow' },
    }
  }
  return { ok: true, status: 'applied', rule: ref, writes, reviewHints: [], alternatives: [], evidence }
}

function evaluatePriceNarration(rule: RuleDefinition, context: RuleContext): RuleEvaluation {
  const ref = ruleRefOf(rule)
  const targets = narrationTargets(context)
  if (targets.length === 0) {
    return {
      ok: true,
      status: 'not-applicable',
      rule: ref,
      unmet: [{ kind: 'target-present', target: 'price-narration' }],
    }
  }
  const lockedConflicts: RuleConflict[] = targets
    .filter((target) => isLockedClip(target.clip, context))
    .map((target) => ({
      target: `clip:${target.clip.id}`,
      scopeToken: `clip:${target.clip.id}`,
      reason: 'locked',
    }))
  const priceFact = context.facts['product.price']
  if (!isPriceFact(priceFact)) {
    const hint = missingHint(
      'MISSING_PRODUCT_PRICE',
      'fact',
      '含价旁白需要商品售价事实',
      '设置 product.price：{ kind: "price", currency, minorUnits }',
      'product.price',
    )
    if (lockedConflicts.length > 0) {
      return { ok: false, status: 'conflict', rule: ref, conflicts: lockedConflicts, writes: [], missing: [hint] }
    }
    return { ok: false, status: 'missing-data', rule: ref, missing: [hint] }
  }
  const displayResult = formatPriceFact(priceFact)
  if (!displayResult.ok) {
    return { ok: false, status: 'invalid', rule: ref, errors: [displayResult.error] }
  }
  const display = displayResult.value
  const nameFact = context.facts['product.name']
  const productName =
    nameFact !== undefined && isPlainObject(nameFact) && nameFact.kind === 'text' && typeof nameFact.text === 'string'
      ? nameFact.text
      : null
  if (productName === null) {
    const hint = missingHint(
      'MISSING_PRODUCT_NAME',
      'fact',
      '缺少商品名称事实，无法生成含价旁白',
      '设置 product.name 文本事实',
      'product.name',
    )
    if (lockedConflicts.length > 0) {
      return { ok: false, status: 'conflict', rule: ref, conflicts: lockedConflicts, writes: [], missing: [hint] }
    }
    return { ok: false, status: 'missing-data', rule: ref, missing: [hint] }
  }
  const templateFact = context.facts['narration.template']
  const template =
    templateFact !== undefined &&
    isPlainObject(templateFact) &&
    templateFact.kind === 'text' &&
    typeof templateFact.text === 'string'
      ? templateFact.text
      : '{{product.name}}，现在仅需 {{product.price}}。'
  const script = template.split('{{product.name}}').join(productName).split('{{product.price}}').join(display.spokenText)

  const writes: FieldWrite[] = []
  const alternatives: RuleAlternative[] = []
  const hints: string[] = []
  let requiresReview = false
  let overlongFlag = false
  let estimatedTicks: number | null = null
  let availableTicks: number | null = null

  for (const target of targets) {
    const clip = target.clip
    const maxChars = numberField(clip.transforms, 'maxChars')
    const estimate = context.speechEstimates?.[clip.id]
    const spanTicks = clip.span.end - clip.span.start
    if (estimate !== undefined) {
      estimatedTicks = estimate
      availableTicks = spanTicks
    }
    const overlong =
      (maxChars !== undefined && unicodeLength(script) > maxChars) ||
      (estimate !== undefined && estimate > spanTicks)
    if (overlong) {
      overlongFlag = true
      requiresReview = true
      pushAlternatives(alternatives, [ALT_COMPRESS_SCRIPT, ALT_RE_VOICE])
      hints.push(`clip:${clip.id} 旁白超长：先提议压缩文案或重新配音，不偷偷改总时长`)
      continue
    }
    writes.push(
      { target: `clip:${clip.id}`, field: 'transforms.script', value: script },
      { target: `clip:${clip.id}`, field: 'transforms.priceText', value: display.text },
      { target: `clip:${clip.id}`, field: 'transforms.requiresTts', value: true },
    )
  }

  const plannedSpanChanges = writes.filter(
    (write) => write.field === 'span' || write.field.startsWith('span.') || write.field.includes('duration'),
  )
  const durationPreserved =
    plannedSpanChanges.length === 0 && targets.every((target) => target.clip.span.end > target.clip.span.start)
  const evidence: JsonObject = {
    script,
    targets: targets.length,
    durationPreserved,
    plannedSpanChanges: plannedSpanChanges.length,
    estimatedTicks,
    availableTicks,
  }
  if (lockedConflicts.length > 0) {
    return { ok: false, status: 'conflict', rule: ref, conflicts: lockedConflicts, writes, missing: [] }
  }
  if (requiresReview || overlongFlag) {
    return {
      ok: false,
      status: 'requires-review',
      rule: ref,
      writes,
      alternatives,
      hints,
      evidence: { ...evidence, reason: 'narration-overlong' },
    }
  }
  return { ok: true, status: 'applied', rule: ref, writes, reviewHints: [], alternatives: [], evidence }
}

function evaluateLoudness(rule: RuleDefinition, context: RuleContext): RuleEvaluation {
  const ref = ruleRefOf(rule)
  const audioClips = rawTargets('audio-clip', context)
  if (audioClips.length === 0) {
    return { ok: true, status: 'not-applicable', rule: ref, unmet: [{ kind: 'target-present', target: 'audio-clip' }] }
  }
  const narrationClips = audioClips.filter(isNarrationClip)
  const narrationClipId = narrationClips[0]?.id ?? null
  const beds = new Map<string, Clip>()
  for (const narration of narrationClips) {
    for (const clip of audioClips) {
      if (isNarrationClip(clip)) continue
      if (!spansOverlap(clip.span, narration.span)) continue
      beds.set(clip.id, clip)
    }
  }
  if (beds.size === 0) {
    const evidence: JsonObject = {
      narrationClipId,
      beds: [],
      thresholdProvenance: 'not-needed',
      policyProvided: context.loudnessPolicy !== undefined,
    }
    return { ok: true, status: 'applied', rule: ref, writes: [], reviewHints: [], alternatives: [], evidence }
  }
  const policy = context.loudnessPolicy
  if (policy === undefined) {
    return {
      ok: false,
      status: 'requires-review',
      rule: ref,
      writes: [],
      alternatives: [ALT_MANUAL_MIX],
      hints: ['本地候选阈值未核实（loudness 候选目标需显式 loudnessPolicy 才生效）'],
      evidence: {
        narrationClipId,
        bedClipIds: [...beds.keys()],
        thresholdProvenance: 'local-candidate',
        verified: false,
        reason: 'local-candidate-thresholds',
        candidateThresholdIds: ['loudness.musicDuckGain', 'loudness.ambienceDuckGain', 'loudness.duckTolerance'],
      },
    }
  }
  if (
    !isPlainObject(policy) ||
    typeof policy.musicTargetGainDb !== 'number' ||
    !Number.isFinite(policy.musicTargetGainDb) ||
    typeof policy.ambienceTargetGainDb !== 'number' ||
    !Number.isFinite(policy.ambienceTargetGainDb) ||
    typeof policy.toleranceDb !== 'number' ||
    !Number.isFinite(policy.toleranceDb) ||
    policy.toleranceDb < 0
  ) {
    return {
      ok: false,
      status: 'invalid',
      rule: ref,
      errors: [
        kerr(
          'INVALID_LOUDNESS_POLICY',
          'loudnessPolicy 需要有限的 musicTargetGainDb/ambienceTargetGainDb/toleranceDb>=0',
          { field: 'loudnessPolicy' },
        ),
      ],
    }
  }
  const writes: FieldWrite[] = []
  const conflicts: RuleConflict[] = []
  const bedEvidence: JsonValue[] = []
  for (const clip of beds.values()) {
    const targetGain = isMusicBed(clip) ? policy.musicTargetGainDb : policy.ambienceTargetGainDb
    const current = numberField(clip.transforms, 'gainDb') ?? 0
    const action = current > targetGain + policy.toleranceDb ? 'duck' : 'keep'
    bedEvidence.push({
      clipId: clip.id,
      currentGainDb: current,
      targetGainDb: targetGain,
      toleranceDb: policy.toleranceDb,
      action,
    })
    if (action === 'duck') {
      if (isLockedClip(clip, context)) {
        conflicts.push({ target: `clip:${clip.id}`, scopeToken: `clip:${clip.id}`, reason: 'locked' })
      }
      writes.push({ target: `clip:${clip.id}`, field: 'transforms.gainDb', value: targetGain })
    }
  }
  const evidence: JsonObject = {
    narrationClipId,
    beds: bedEvidence,
    thresholdProvenance: 'explicit-policy',
  }
  if (conflicts.length > 0) {
    return { ok: false, status: 'conflict', rule: ref, conflicts, writes, missing: [] }
  }
  return { ok: true, status: 'applied', rule: ref, writes, reviewHints: [], alternatives: [], evidence }
}

export interface LayerRect {
  x: number
  y: number
  width: number
  height: number
}

export interface LayerLayout {
  clipId: string
  role: ClipRole
  trackId: string
  rect: LayerRect
}

function rectsOverlap(left: LayerRect, right: LayerRect): boolean {
  return (
    left.x < right.x + right.width &&
    right.x < left.x + left.width &&
    left.y < right.y + right.height &&
    right.y < left.y + left.height
  )
}

function computeLayerRect(
  clip: Clip,
  spec: AudioVisualProjectSpec,
  context: RuleContext,
): { ok: true; layer: LayerLayout } | { ok: false; hint: MissingDataHint } {
  const layoutValue = clip.transforms.subtitleLayout
  if (isPlainObject(layoutValue)) {
    const x = numberField(layoutValue, 'x')
    const y = numberField(layoutValue, 'y')
    const width = numberField(layoutValue, 'width')
    const height = numberField(layoutValue, 'height')
    if (x !== undefined && y !== undefined && width !== undefined && height !== undefined) {
      return {
        ok: true,
        layer: { clipId: clip.id, role: clip.role, trackId: clip.trackId, rect: { x, y, width, height } },
      }
    }
  }
  const x = numberField(clip.transforms, 'x')
  const y = numberField(clip.transforms, 'y')
  const fontPx = numberField(clip.transforms, 'fontPx')
  if (x !== undefined && y !== undefined && fontPx !== undefined && fontPx > 0) {
    const text = context.layerTexts?.[clip.id] ?? stringField(clip.transforms, 'priceText') ?? ''
    const width = unicodeLength(text) * charWidth(fontPx)
    const height = lineHeight(fontPx)
    return {
      ok: true,
      layer: { clipId: clip.id, role: clip.role, trackId: clip.trackId, rect: { x, y, width, height } },
    }
  }
  const bottomPx = numberField(clip.transforms, 'bottomPx')
  if (fontPx !== undefined && fontPx > 0 && bottomPx !== undefined && bottomPx >= 0) {
    const text = context.layerTexts?.[clip.id] ?? stringField(clip.transforms, 'subtitleText') ?? ''
    const cw = charWidth(fontPx)
    const maxChars = Math.max(1, Math.floor(spec.width / cw))
    const lines = wrapText(text, maxChars)
    const lh = lineHeight(fontPx)
    const width = Math.max(...lines.map((line) => unicodeLength(line))) * cw
    const height = lh * lines.length
    const rect: LayerRect = { x: 0, y: spec.height - bottomPx - height, width, height }
    return { ok: true, layer: { clipId: clip.id, role: clip.role, trackId: clip.trackId, rect } }
  }
  return {
    ok: false,
    hint: missingHint(
      'MISSING_LAYER_GEOMETRY',
      'geometry',
      `图层片段 ${clip.id} 缺少布局几何`,
      '补充 transforms.x/y/fontPx 或 transforms.bottomPx 或 transforms.subtitleLayout',
      `clip:${clip.id}.transforms`,
    ),
  }
}

function evaluateLayer(rule: RuleDefinition, context: RuleContext): RuleEvaluation {
  const ref = ruleRefOf(rule)
  const targets = overlayTargets(context)
  if (targets.length === 0) {
    return { ok: true, status: 'not-applicable', rule: ref, unmet: [{ kind: 'target-present', target: 'overlay-clip' }] }
  }
  if (!isAudioVisualSpec(context.spec)) {
    return {
      ok: false,
      status: 'invalid',
      rule: ref,
      errors: [kerr('VISUAL_CLIP_IN_AUDIO_PROJECT', '纯音频工程不能包含视觉图层', { field: 'clips' })],
    }
  }
  const spec = context.spec
  const lockedConflicts: RuleConflict[] = targets
    .filter((target) => isLockedClip(target.clip, context))
    .map((target) => ({
      target: `clip:${target.clip.id}`,
      scopeToken: `clip:${target.clip.id}`,
      reason: 'locked',
    }))
  const layers: LayerLayout[] = []
  const writes: FieldWrite[] = []

  for (const target of targets) {
    const clip = target.clip
    const built = computeLayerRect(clip, spec, context)
    if (!built.ok) {
      if (lockedConflicts.length > 0) {
        return { ok: false, status: 'conflict', rule: ref, conflicts: lockedConflicts, writes, missing: [built.hint] }
      }
      return { ok: false, status: 'missing-data', rule: ref, missing: [built.hint] }
    }
    layers.push(built.layer)
    writes.push({
      target: `clip:${clip.id}`,
      field: 'transforms.layout',
      value: built.layer.rect as unknown as JsonValue,
    })
  }

  const outOfBounds = layers.filter((layer) => {
    const { x, y, width, height } = layer.rect
    return x < 0 || y < 0 || x + width > spec.width || y + height > spec.height
  })
  const overlapPairs: Array<[LayerLayout, LayerLayout]> = []
  for (let left = 0; left < layers.length; left += 1) {
    for (let right = left + 1; right < layers.length; right += 1) {
      const a = layers[left]
      const b = layers[right]
      if (a !== undefined && b !== undefined && rectsOverlap(a.rect, b.rect)) overlapPairs.push([a, b])
    }
  }
  const alternatives: RuleAlternative[] = []
  const hints: string[] = []
  if (overlapPairs.length > 0) {
    pushAlternatives(alternatives, [ALT_REPLACE_OVERLAY, ALT_NEW_TRACK])
    for (const [a, b] of overlapPairs) hints.push(`layers overlap: ${a.clipId}:${b.clipId}`)
  }
  if (outOfBounds.length > 0) {
    pushAlternatives(alternatives, [ALT_CLAMP_SAFE_AREA, ALT_REDUCE_FONT])
    hints.push(`layer out of bounds: ${outOfBounds.map((layer) => layer.clipId).join(',')}`)
  }

  const evidence: JsonObject = {
    layerCount: layers.length,
    layers: layers.map((layer) => ({
      clipId: layer.clipId,
      role: layer.role,
      trackId: layer.trackId,
      rect: { x: layer.rect.x, y: layer.rect.y, width: layer.rect.width, height: layer.rect.height },
    })),
  }
  if (lockedConflicts.length > 0) {
    return { ok: false, status: 'conflict', rule: ref, conflicts: lockedConflicts, writes, missing: [] }
  }
  if (alternatives.length > 0) {
    return {
      ok: false,
      status: 'requires-review',
      rule: ref,
      writes: [],
      alternatives,
      hints,
      evidence: { ...evidence, reason: overlapPairs.length > 0 ? 'layer-overlap' : 'layer-out-of-bounds' },
    }
  }
  return { ok: true, status: 'applied', rule: ref, writes, reviewHints: [], alternatives: [], evidence }
}

export function evaluateRule(ruleId: RuleId, context: RuleContext): RuleEvaluation {
  const rule = mustRule(ruleId)
  const ref = ruleRefOf(rule)
  if (context.spec.mode === 'audio' && (ruleId === 'layer' || ruleId === 'price-tag' || ruleId === 'subtitle')) {
    const visualClips = context.clips.filter((clip) => clip.role === 'overlay' || clip.role === 'shot')
    const targetType = ruleId === 'price-tag' ? 'price-tag' : ruleId === 'subtitle' ? 'subtitle' : 'overlay-clip'
    const relevant =
      ruleId === 'layer'
        ? visualClips.length > 0
        : rawTargets(targetType, context).length > 0
    if (relevant) {
      return {
        ok: false,
        status: 'invalid',
        rule: ref,
        errors: [kerr('VISUAL_CLIP_IN_AUDIO_PROJECT', '纯音频工程不能包含视觉图层', { field: 'clips' })],
      }
    }
  }
  const unmet: RuleCondition[] = []
  for (const condition of rule.applicableWhen) {
    if (!conditionMet(condition, context)) unmet.push(condition)
  }
  if (unmet.length > 0) {
    return { ok: true, status: 'not-applicable', rule: ref, unmet }
  }
  switch (ruleId) {
    case 'price-tag':
      return evaluatePriceTag(rule, context)
    case 'subtitle':
      return evaluateSubtitle(rule, context)
    case 'price-narration':
      return evaluatePriceNarration(rule, context)
    case 'loudness':
      return evaluateLoudness(rule, context)
    case 'layer':
      return evaluateLayer(rule, context)
  }
}

// ---------------------------------------------------------------------------
// Rule validators (pass / fail / unknown; blocking unknown cannot pass)
// ---------------------------------------------------------------------------

export interface AudioMetrics {
  integratedLufs?: number
  truePeakDbfs?: number
}

export interface SpeechPriceEvidence {
  kind: 'speech-price-evidence'
  currency: string
  minorUnits: number
  confidence: 'verified' | 'uncertain'
}

export interface SubtitleLayout {
  lines: string[]
  fontPx: number
  maxCharsPerLine: number
  maxLines: number
  x: number
  y: number
  width: number
  height: number
}

export interface LoudnessTarget {
  integratedLufs: number
  toleranceLufs: number
}

export interface AudioGainSample {
  clipId: string
  gainDb: number
  targetGainDb?: number
  toleranceDb?: number
}

export interface RuleValidationInput {
  fact?: FactValue | null
  renderedText?: string | null
  speechEvidence?: SpeechPriceEvidence | null
  spec?: ProjectSpec
  subtitle?: SubtitleLayout | null
  layer?: LayerLayout | null
  otherLayers?: LayerLayout[]
  metrics?: AudioMetrics | null
  loudnessTarget?: LoudnessTarget | null
  peakCeilingDbfs?: number | null
  gains?: AudioGainSample[]
  narrationClipId?: string | null
}

export interface CheckOutcome {
  id: string
  status: OutcomeStatus
  detail: string
}

export interface RuleValidation {
  rule: RuleRef
  validator: { id: string; version: string; blocking: boolean }
  status: OutcomeStatus
  checks: CheckOutcome[]
  evidence: JsonObject
}

export interface RuleValidationSummary {
  status: OutcomeStatus
  blocksDelivery: boolean
  results: RuleValidation[]
  failures: string[]
  unknowns: string[]
}

function finalizeValidation(rule: RuleDefinition, checks: CheckOutcome[], evidence: JsonObject): RuleValidation {
  let status: OutcomeStatus = 'pass'
  if (checks.some((check) => check.status === 'fail')) status = 'fail'
  else if (checks.some((check) => check.status === 'unknown')) status = 'unknown'
  return {
    rule: ruleRefOf(rule),
    validator: {
      id: rule.validator.id,
      version: rule.validator.version,
      blocking: rule.validator.blocking,
    },
    status,
    checks,
    evidence,
  }
}

export function runRuleValidator(ruleId: RuleId, input: RuleValidationInput): RuleValidation {
  const rule = mustRule(ruleId)
  switch (ruleId) {
    case 'price-tag': {
      const fact = input.fact ?? null
      const rendered = input.renderedText ?? null
      if (fact === null || rendered === null) {
        return finalizeValidation(
          rule,
          [{ id: 'price-tag-text', status: 'unknown', detail: fact === null ? 'missing-fact' : 'missing-rendered-text' }],
          { expectedText: null, renderedText: rendered },
        )
      }
      const factCheck = validateFactForKind(fact, 'price')
      if (!factCheck.ok) {
        return finalizeValidation(rule, [{ id: 'price-tag-text', status: 'fail', detail: 'invalid-fact' }], {
          expectedText: null,
          renderedText: rendered,
        })
      }
      const priceFact = factCheck.value as PriceFactValue
      const displayResult = formatPriceFact(priceFact)
      if (!displayResult.ok) {
        return finalizeValidation(rule, [{ id: 'price-tag-text', status: 'fail', detail: 'invalid-fact' }], {
          expectedText: null,
          renderedText: rendered,
        })
      }
      const display = displayResult.value
      const tokenCheck = validateRenderedPriceTokens(priceFact, rendered)
      return finalizeValidation(
        rule,
        [{ id: 'price-tag-text', status: tokenCheck.status, detail: tokenCheck.detail }],
        { expectedText: display.text, renderedText: rendered },
      )
    }
    case 'subtitle': {
      const spec = input.spec
      const subtitle = input.subtitle ?? null
      if (spec === undefined || spec.mode !== 'audio-visual' || subtitle === null) {
        return finalizeValidation(rule, [{ id: 'subtitle-in-frame', status: 'unknown', detail: 'missing-geometry' }], {
          lineCount: null,
        })
      }
      let detail = 'in-frame'
      let status: OutcomeStatus = 'pass'
      if (!Number.isFinite(subtitle.fontPx) || subtitle.fontPx <= 0) {
        status = 'fail'
        detail = 'invalid-font'
      } else if (subtitle.lines.length > subtitle.maxLines) {
        status = 'fail'
        detail = 'too-many-lines'
      } else if (subtitle.lines.some((line) => unicodeLength(line) > subtitle.maxCharsPerLine)) {
        status = 'fail'
        detail = 'line-overflow'
      } else if (
        subtitle.x < 0 ||
        subtitle.y < 0 ||
        subtitle.x + subtitle.width > spec.width ||
        subtitle.y + subtitle.height > spec.height
      ) {
        status = 'fail'
        detail = 'out-of-frame'
      }
      return finalizeValidation(rule, [{ id: 'subtitle-in-frame', status, detail }], {
        lineCount: subtitle.lines.length,
        maxLines: subtitle.maxLines,
        renderedText: subtitle.lines.join('\n'),
      })
    }
    case 'price-narration': {
      const fact = input.fact ?? null
      const rendered = input.renderedText ?? null
      const speech = input.speechEvidence ?? null
      if (fact === null || rendered === null || speech === null) {
        return finalizeValidation(
          rule,
          [
            {
              id: 'price-consistency',
              status: 'unknown',
              detail:
                fact === null
                  ? 'missing-fact'
                  : rendered === null
                    ? 'missing-rendered-text'
                    : 'missing-speech-evidence',
            },
          ],
          { expectedText: null, expectedSpoken: null, speechConfidence: null },
        )
      }
      if (speech.kind !== 'speech-price-evidence' || speech.confidence !== 'verified') {
        return finalizeValidation(rule, [{ id: 'price-consistency', status: 'unknown', detail: 'speech-uncertain' }], {
          expectedText: null,
          expectedSpoken: null,
          speechConfidence: speech.confidence,
        })
      }
      const factCheck = validateFactForKind(fact, 'price')
      if (!factCheck.ok) {
        return finalizeValidation(rule, [{ id: 'price-consistency', status: 'fail', detail: 'invalid-fact' }], {
          expectedText: null,
          expectedSpoken: null,
          speechConfidence: speech.confidence,
        })
      }
      const priceFact = factCheck.value as PriceFactValue
      const displayResult = formatPriceFact(priceFact)
      if (!displayResult.ok) {
        return finalizeValidation(rule, [{ id: 'price-consistency', status: 'fail', detail: 'invalid-fact' }], {
          expectedText: null,
          expectedSpoken: null,
          speechConfidence: speech.confidence,
        })
      }
      const display = displayResult.value
      const tokenCheck = validateRenderedPriceTokens(priceFact, rendered)
      if (tokenCheck.status !== 'pass') {
        return finalizeValidation(
          rule,
          [{ id: 'price-consistency', status: 'fail', detail: tokenCheck.detail }],
          {
            expectedText: display.text,
            expectedSpoken: display.spokenText,
            speechConfidence: speech.confidence,
          },
        )
      }
      const speechMatch = speech.currency === priceFact.currency && speech.minorUnits === priceFact.minorUnits
      if (!speechMatch) {
        return finalizeValidation(
          rule,
          [{ id: 'price-consistency', status: 'fail', detail: 'speech-mismatch' }],
          {
            expectedText: display.text,
            expectedSpoken: display.spokenText,
            speechConfidence: speech.confidence,
          },
        )
      }
      return finalizeValidation(
        rule,
        [{ id: 'price-consistency', status: 'pass', detail: 'consistent' }],
        {
          expectedText: display.text,
          expectedSpoken: display.spokenText,
          speechConfidence: speech.confidence,
        },
      )
    }
    case 'loudness': {
      const checks: CheckOutcome[] = []
      const metrics = input.metrics ?? null
      if (metrics === null) {
        checks.push({ id: 'loudness', status: 'unknown', detail: 'missing-metrics' })
        checks.push({ id: 'peak-level', status: 'unknown', detail: 'missing-metrics' })
      } else {
        const lufs = metrics.integratedLufs
        if (typeof lufs !== 'number' || !Number.isFinite(lufs)) {
          checks.push({ id: 'loudness', status: 'unknown', detail: 'missing-integrated-lufs' })
        } else {
          const target = input.loudnessTarget ?? null
          if (
            target === null ||
            typeof target.integratedLufs !== 'number' ||
            !Number.isFinite(target.integratedLufs) ||
            typeof target.toleranceLufs !== 'number' ||
            !Number.isFinite(target.toleranceLufs) ||
            target.toleranceLufs < 0
          ) {
            checks.push({ id: 'loudness', status: 'unknown', detail: 'no-verified-loudness-target' })
          } else {
            const pass = Math.abs(lufs - target.integratedLufs) <= target.toleranceLufs
            checks.push({
              id: 'loudness',
              status: pass ? 'pass' : 'fail',
              detail: pass ? 'within-target-tolerance' : 'loudness-out-of-tolerance',
            })
          }
        }
        const peak = metrics.truePeakDbfs
        if (typeof peak !== 'number' || !Number.isFinite(peak)) {
          checks.push({ id: 'peak-level', status: 'unknown', detail: 'missing-true-peak' })
        } else {
          const ceiling = input.peakCeilingDbfs
          if (typeof ceiling !== 'number' || !Number.isFinite(ceiling)) {
            checks.push({ id: 'peak-level', status: 'unknown', detail: 'no-verified-peak-ceiling' })
          } else {
            const pass = peak <= ceiling
            checks.push({
              id: 'peak-level',
              status: pass ? 'pass' : 'fail',
              detail: pass ? 'below-peak-ceiling' : 'peak-ceiling-exceeded',
            })
          }
        }
      }
      const narrationClipId = input.narrationClipId ?? null
      if (narrationClipId !== null) {
        const gains = input.gains
        if (gains === undefined) {
          checks.push({ id: 'bed-target', status: 'unknown', detail: 'missing-bed-gains' })
        } else {
          const bedGains = gains.filter((gain) => gain.clipId !== narrationClipId)
          if (bedGains.length === 0) {
            checks.push({ id: 'bed-target', status: 'pass', detail: 'no-overlapping-beds' })
          } else {
            let unknownTarget = false
            let mismatchClipId: string | null = null
            for (const gain of bedGains) {
              const target = gain.targetGainDb
              const tolerance = gain.toleranceDb
              if (
                typeof gain.gainDb !== 'number' ||
                !Number.isFinite(gain.gainDb) ||
                typeof target !== 'number' ||
                !Number.isFinite(target) ||
                typeof tolerance !== 'number' ||
                !Number.isFinite(tolerance) ||
                tolerance < 0
              ) {
                unknownTarget = true
                break
              }
              if (mismatchClipId === null && Math.abs(gain.gainDb - target) > tolerance) {
                mismatchClipId = gain.clipId
              }
            }
            if (unknownTarget) {
              checks.push({ id: 'bed-target', status: 'unknown', detail: 'missing-bed-target-or-tolerance' })
            } else if (mismatchClipId !== null) {
              checks.push({
                id: 'bed-target',
                status: 'fail',
                detail: `bed-out-of-tolerance:${mismatchClipId}`,
              })
            } else {
              checks.push({ id: 'bed-target', status: 'pass', detail: 'beds-within-target-tolerance' })
            }
          }
        }
      }
      const targetEvidence = input.loudnessTarget
      const evidence: JsonObject = {
        integratedLufs: metrics?.integratedLufs ?? null,
        truePeakDbfs: metrics?.truePeakDbfs ?? null,
        loudnessTarget:
          targetEvidence === undefined || targetEvidence === null
            ? null
            : {
                integratedLufs: targetEvidence.integratedLufs,
                toleranceLufs: targetEvidence.toleranceLufs,
              },
        peakCeilingDbfs: input.peakCeilingDbfs ?? null,
      }
      return finalizeValidation(rule, checks, evidence)
    }
    case 'layer': {
      const spec = input.spec
      const layer = input.layer ?? null
      if (spec === undefined || spec.mode !== 'audio-visual' || layer === null) {
        return finalizeValidation(rule, [{ id: 'layer-bounds', status: 'unknown', detail: 'missing-geometry' }], {
          boundsOk: null,
          overlap: null,
        })
      }
      const boundsOk =
        layer.rect.x >= 0 &&
        layer.rect.y >= 0 &&
        layer.rect.x + layer.rect.width <= spec.width &&
        layer.rect.y + layer.rect.height <= spec.height
      const others = input.otherLayers ?? []
      const overlap = others.some((other) => rectsOverlap(layer.rect, other.rect))
      return finalizeValidation(
        rule,
        [
          { id: 'layer-bounds', status: boundsOk ? 'pass' : 'fail', detail: boundsOk ? 'in-bounds' : 'out-of-bounds' },
          { id: 'layer-overlap', status: overlap ? 'fail' : 'pass', detail: overlap ? 'overlap' : 'clear' },
        ],
        { boundsOk, overlap },
      )
    }
  }
}

export function aggregateValidations(results: RuleValidation[]): RuleValidationSummary {
  const failures = results
    .filter((result) => result.status === 'fail')
    .map((result) => `${result.rule.id}:${result.validator.id}`)
  const unknowns = results
    .filter((result) => result.status === 'unknown')
    .map((result) => `${result.rule.id}:${result.validator.id}`)
  let status: OutcomeStatus = 'pass'
  if (failures.length > 0) status = 'fail'
  else if (unknowns.length > 0 || results.length === 0) status = 'unknown'
  const blocksDelivery = results.length === 0 || results.some((result) => result.validator.blocking && result.status !== 'pass')
  return { status, blocksDelivery, results: [...results], failures, unknowns }
}

// ---------------------------------------------------------------------------
// Price propagation & lock semantics (R07) — aligned with A02 Link/Clip/CommandContext
// ---------------------------------------------------------------------------

export interface PriceImpactRequest {
  projectId: string
  expectedRev: number
  spec: ProjectSpec
  facts: Record<string, FactValue>
  clips: Clip[]
  links: Link[]
  tasks?: Task[]
  selection?: Span
  change: SetFactPayload
  context: CommandContext
  layerTexts?: Record<string, string>
  speechEstimates?: Record<string, number>
}

export interface ImpactChange {
  entity: 'clip'
  id: string
  field: string
  value: JsonValue
  rule: RuleRef
}

export interface ImpactDiff {
  changes: ImpactChange[]
  affectedTasks: string[]
  reviewHints: ReviewHint[]
}

export interface KeptEntity {
  entity: 'clip' | 'resource' | 'fact'
  id: string
  versionId?: string
  digest: string
}

export interface PriceImpactResult {
  ok: boolean
  status: 'applied' | 'requires-review' | 'conflict' | 'rejected' | 'missing-data'
  code: string | null
  errors: KnowledgeError[]
  ruleRefs: RuleRef[]
  diff: ImpactDiff
  applied: boolean
  conflicts: RuleConflict[]
  kept: KeptEntity[]
  alternatives: RuleAlternative[]
  missing: MissingDataHint[]
}

function computeAffectedTasks(tasks: readonly Task[], affectedClipIds: ReadonlySet<string>): string[] {
  const affected = new Set<string>()
  for (const task of tasks) {
    if (task.targets.some((target) => affectedClipIds.has(target))) affected.add(task.id)
  }
  let changed = true
  while (changed) {
    changed = false
    for (const task of tasks) {
      if (!affected.has(task.id) && task.dependsOn.some((dependency) => affected.has(dependency))) {
        affected.add(task.id)
        changed = true
      }
    }
  }
  return [...affected].sort()
}

function discoverImpactClipIds(context: RuleContext): Set<string> {
  const affected = new Set<string>()
  for (const target of priceTagTargets(context)) {
    if (target.hard) affected.add(target.clip.id)
  }
  for (const target of narrationTargets(context)) affected.add(target.clip.id)
  for (const target of subtitleTargets(context)) {
    if (subtitleIsPriceDependent(context, target.clip)) affected.add(target.clip.id)
  }
  return affected
}

export function planPriceImpact(request: PriceImpactRequest): PriceImpactResult {
  const baseDiff: ImpactDiff = { changes: [], affectedTasks: [], reviewHints: [] }
  const reject = (
    code: string,
    errors: KnowledgeError[],
    kept: KeptEntity[] = [],
  ): PriceImpactResult => ({
    ok: false,
    status: 'rejected',
    code,
    errors,
    ruleRefs: [],
    diff: baseDiff,
    applied: false,
    conflicts: [],
    kept,
    alternatives: [],
    missing: [],
  })

  if (
    typeof request !== 'object' ||
    request === null ||
    typeof request.facts !== 'object' ||
    request.facts === null ||
    !Array.isArray(request.clips) ||
    !Array.isArray(request.links) ||
    typeof request.spec !== 'object' ||
    request.spec === null ||
    typeof request.context !== 'object' ||
    request.context === null
  ) {
    return reject('INVALID_SCHEMA', [
      kerr('INVALID_SCHEMA', '价格影响请求缺少合法的 facts/clips/links/spec/context', { field: 'request' }),
    ])
  }
  if (!isPlainObject(request.change) || request.change.field !== 'product.price') {
    return reject('INVALID_FACT', [
      kerr('INVALID_FACT', '价格更新仅支持 product.price 字段', { field: 'change.field' }),
    ])
  }
  let serializedChange: string | undefined
  try {
    serializedChange = JSON.stringify(request.change.value)
  } catch {
    serializedChange = undefined
  }
  if (serializedChange === undefined) {
    return reject('INVALID_FACT', [
      kerr('INVALID_FACT', '价格事实不可序列化（循环引用或 BigInt）', { field: 'change.value' }),
    ])
  }
  const rawResult = validatePriceFactRaw(serializedChange)
  if (!rawResult.ok) {
    return reject(rawResult.error.code, [rawResult.error])
  }
  const newPrice = rawResult.value

  const command = {
    id: 'cmd-b04-price-update',
    projectId: request.projectId,
    expectedRev: request.expectedRev,
    type: 'SetFact' as const,
    payload: request.change,
    scope: [`project:${request.projectId}`, 'fact:product.price'],
  }
  const submission = validateCommandSubmission(command, request.context)
  const lockedByCommand = !submission.ok && submission.errors.some((error) => error.code === 'LOCKED')
  if (!submission.ok && !lockedByCommand) {
    const first = submission.errors[0]
    const code = first?.code ?? 'INVALID_SCHEMA'
    const extra: Omit<KnowledgeError, 'code' | 'message'> = {}
    if (first?.detail !== undefined) extra.detail = first.detail
    return reject(code, [kerr(code, `A02 命令校验失败：${first?.detail ?? code}`, extra)])
  }

  const facts: Record<string, FactValue> = { ...request.facts, 'product.price': newPrice }
  const context: RuleContext = {
    spec: request.spec,
    facts,
    clips: request.clips,
    links: request.links,
  }
  if (request.selection !== undefined) context.selection = request.selection
  if (request.context.lockedScopes !== undefined) context.lockedScopes = request.context.lockedScopes
  if (request.layerTexts !== undefined) context.layerTexts = request.layerTexts
  if (request.speechEstimates !== undefined) context.speechEstimates = request.speechEstimates

  const ruleRefs: RuleRef[] = []
  const collectedWrites: Array<{ write: FieldWrite; rule: RuleRef }> = []
  const reviewHints: ReviewHint[] = []
  const alternatives: RuleAlternative[] = []
  const missing: MissingDataHint[] = []
  const errors: KnowledgeError[] = []
  const conflicts: RuleConflict[] = []
  let reviewReason: string | null = null

  for (const ruleId of ['price-tag', 'price-narration', 'subtitle'] as const) {
    if (
      ruleId === 'subtitle' &&
      !subtitleTargets(context).some((target) => subtitleIsPriceDependent(context, target.clip))
    ) {
      continue
    }
    const evaluation = evaluateRule(ruleId, context)
    if (evaluation.status === 'not-applicable') continue
    ruleRefs.push(evaluation.rule)
    if (evaluation.ok) {
      if (evaluation.status === 'applied') {
        for (const write of evaluation.writes) collectedWrites.push({ write, rule: evaluation.rule })
        reviewHints.push(...evaluation.reviewHints)
      }
      continue
    }
    switch (evaluation.status) {
      case 'missing-data':
        for (const hint of evaluation.missing) pushMissing(missing, hint)
        break
      case 'invalid':
        errors.push(...evaluation.errors)
        break
      case 'conflict':
        for (const write of evaluation.writes) collectedWrites.push({ write, rule: evaluation.rule })
        for (const hint of evaluation.missing) pushMissing(missing, hint)
        conflicts.push(...evaluation.conflicts)
        break
      case 'requires-review':
        for (const write of evaluation.writes) collectedWrites.push({ write, rule: evaluation.rule })
        pushAlternatives(alternatives, evaluation.alternatives)
        if (reviewReason === null && typeof evaluation.evidence.reason === 'string') {
          reviewReason = evaluation.evidence.reason
        }
        break
    }
  }

  const subtitleFact = facts['subtitle.text']
  const subtitlePlaceholderPresent =
    subtitleFact !== undefined &&
    isPlainObject(subtitleFact) &&
    subtitleFact.kind === 'text' &&
    typeof subtitleFact.text === 'string' &&
    subtitleFact.text.includes('{{product.price}}')
  if (
    subtitlePlaceholderPresent &&
    !subtitleTargets(context).some((target) => subtitleIsPriceDependent(context, target.clip))
  ) {
    pushMissing(
      missing,
      missingHint(
        'MISSING_SUBTITLE_CLIP',
        'selection',
        'subtitle.text 含 {{product.price}} 但没有字幕片段',
        '新增字幕 overlay 片段或移除价格占位符',
        'subtitle.text',
      ),
    )
  }

  const affectedClipIds = discoverImpactClipIds(context)
  const changes: ImpactChange[] = []
  for (const entry of collectedWrites) {
    if (!entry.write.target.startsWith('clip:')) continue
    const clipId = entry.write.target.slice('clip:'.length)
    if (!affectedClipIds.has(clipId)) continue
    changes.push({
      entity: 'clip',
      id: clipId,
      field: entry.write.field,
      value: entry.write.value,
      rule: entry.rule,
    })
  }

  const affectedTasks = computeAffectedTasks(request.tasks ?? [], affectedClipIds)
  const lockedScopes = request.context.lockedScopes ?? []
  if (lockedByCommand || lockedScopes.includes('fact:product.price')) {
    if (!conflicts.some((conflict) => conflict.scopeToken === 'fact:product.price')) {
      conflicts.push({ target: 'fact:product.price', scopeToken: 'fact:product.price', reason: 'locked-fact' })
    }
  }
  for (const taskId of affectedTasks) {
    const token = `task:${taskId}`
    if (lockedScopes.includes(token) && !conflicts.some((conflict) => conflict.scopeToken === token)) {
      conflicts.push({ target: token, scopeToken: token, reason: 'locked-task' })
    }
  }

  const kept: KeptEntity[] = []
  const seenRefs = new Set<string>()
  for (const clip of request.clips) {
    if (!affectedClipIds.has(clip.id)) {
      kept.push({ entity: 'clip', id: clip.id, digest: digestOfValue(clip) })
    }
  }
  for (const clip of request.clips) {
    const refs: Ref[] = []
    if (clip.accepted !== undefined) refs.push(clip.accepted)
    refs.push(...clip.references)
    for (const ref of refs) {
      const key = `${ref.resourceId}@${ref.versionId}`
      if (seenRefs.has(key)) continue
      seenRefs.add(key)
      kept.push({ entity: 'resource', id: ref.resourceId, versionId: ref.versionId, digest: ref.digest })
    }
  }

  if (errors.length > 0) {
    const code = errors[0]?.code ?? 'INVALID_SCHEMA'
    return {
      ok: false,
      status: 'rejected',
      code,
      errors,
      ruleRefs,
      diff: baseDiff,
      applied: false,
      conflicts: [],
      kept,
      alternatives: [],
      missing: [],
    }
  }
  const diff: ImpactDiff = { changes, affectedTasks, reviewHints }
  if (conflicts.length > 0) {
    return {
      ok: false,
      status: 'conflict',
      code: 'LOCKED',
      errors: [],
      ruleRefs,
      diff,
      applied: false,
      conflicts,
      kept,
      alternatives,
      missing,
    }
  }
  if (missing.length > 0) {
    return {
      ok: false,
      status: 'missing-data',
      code: 'MISSING_FACT',
      errors: [],
      ruleRefs,
      diff: baseDiff,
      applied: false,
      conflicts: [],
      kept,
      alternatives: [],
      missing,
    }
  }
  if (alternatives.length > 0) {
    const code =
      reviewReason === 'narration-overlong'
        ? 'NARRATION_OVERLONG'
        : reviewReason === 'baked-text'
          ? 'BAKED_TEXT_ALTERNATIVE'
          : 'REVIEW_REQUIRED'
    return {
      ok: false,
      status: 'requires-review',
      code,
      errors: [],
      ruleRefs,
      diff,
      applied: false,
      conflicts: [],
      kept,
      alternatives,
      missing: [],
    }
  }
  return {
    ok: true,
    status: 'applied',
    code: null,
    errors: [],
    ruleRefs,
    diff,
    applied: true,
    conflicts: [],
    kept,
    alternatives: [],
    missing: [],
  }
}

// ---------------------------------------------------------------------------
// Data Factory selection (R01/R04) — project + selection + permissions + budget
// ---------------------------------------------------------------------------

export type DataKind =
  | 'frames-before'
  | 'frames-after'
  | 'product-image'
  | 'subtitles'
  | 'beats'
  | 'locks'
  | 'spec'

export const DATA_KIND_PRIORITY: readonly DataKind[] = [
  'spec',
  'locks',
  'frames-before',
  'frames-after',
  'product-image',
  'subtitles',
  'beats',
]

export const DATA_KINDS: readonly DataKind[] = DATA_KIND_PRIORITY

export interface ProjectSnapshot {
  id: string
  rev: number
  mode: ProjectMode
  spec: ProjectSpec
  facts: Record<string, FactValue>
  clips: Clip[]
  links: Link[]
  resources: DataResource[]
  beats?: BeatMarker[]
  brief?: string
}

export interface DataSelectionRequest {
  project: ProjectSnapshot
  selection: Span
  requestKinds: DataKind[]
  context: ScopeContext & { lockedScopes?: string[] }
  budget: { maxItems: number; maxBytes?: number }
}

export interface DataItem {
  kind: DataKind
  id: string
  scopeToken: string
  trust: 'structured' | 'untrusted-text'
  value: JsonValue
  bytes: number
  digest: string
}

export interface OmittedData {
  kind: DataKind
  id: string
  reason: 'denied' | 'budget'
  scopeToken: string
  hint: string
}

export interface DataSelectionResult {
  ok: boolean
  status: 'complete' | 'partial' | 'denied' | 'invalid'
  code: string | null
  errors: KnowledgeError[]
  items: DataItem[]
  omitted: OmittedData[]
  missing: MissingDataHint[]
  budget: { maxItems: number; maxBytes: number | null; usedItems: number; usedBytes: number }
  policyDigest: string
}

function buildDataItem(
  kind: DataKind,
  id: string,
  scopeToken: string,
  trust: DataItem['trust'],
  value: JsonValue,
): DataItem {
  const canonical = canonicalJson(value)
  return {
    kind,
    id,
    scopeToken,
    trust,
    value,
    bytes: utf8Bytes(canonical),
    digest: sha256Hex(canonicalJson({ kind, id, scopeToken, trust, value })),
  }
}

function frameItemForClip(kind: 'frames-before' | 'frames-after', clip: Clip): DataItem {
  const refs: JsonValue[] = []
  if (clip.accepted !== undefined) {
    refs.push({
      resourceId: clip.accepted.resourceId,
      versionId: clip.accepted.versionId,
      digest: clip.accepted.digest,
    })
  }
  for (const ref of clip.references) {
    refs.push({ resourceId: ref.resourceId, versionId: ref.versionId, digest: ref.digest })
  }
  return buildDataItem(kind, `${kind}:${clip.id}`, `clip:${clip.id}`, 'structured', {
    clipId: clip.id,
    span: { start: clip.span.start, end: clip.span.end },
    refs,
  })
}

function findProductImage(
  project: ProjectSnapshot,
): { resource: DataResource } | { missing: MissingDataHint } {
  const clips = project.clips ?? []
  const links = project.links ?? []
  const resources = project.resources ?? []
  const facts = project.facts ?? {}
  let resourceId: string | null = null
  const link = links.find((item) => item.field === 'product.image')
  if (link !== undefined) resourceId = link.to
  if (resourceId === null) {
    const fact = facts['product.image']
    if (fact !== undefined && isPlainObject(fact) && fact.kind === 'text' && typeof fact.text === 'string') {
      resourceId = fact.text
    }
  }
  if (resourceId === null) {
    for (const clip of clips) {
      if (clip.role !== 'shot' || !hasConstraint(clip, 'keep-product-visible')) continue
      for (const ref of clip.references) {
        const candidate = resources.find(
          (resource) => resource.resourceId === ref.resourceId && resource.kind === 'image',
        )
        if (candidate !== undefined) {
          resourceId = candidate.resourceId
          break
        }
      }
      if (resourceId !== null) break
    }
  }
  if (resourceId === null) {
    return {
      missing: missingHint(
        'MISSING_PRODUCT_IMAGE',
        'resource',
        '选区请求了商品图，但工程没有关联商品图资源',
        '关联商品图（link field=product.image，或 keep-product-visible 镜头引用 image 资源）',
        'product.image',
      ),
    }
  }
  const resource = resources.find((item) => item.resourceId === resourceId)
  if (resource === undefined) {
    return {
      missing: missingHint(
        'MISSING_PRODUCT_IMAGE',
        'resource',
        `商品图资源 ${resourceId} 未在工程资源中登记`,
        '登记商品图资源或重新关联',
        resourceId,
      ),
    }
  }
  return { resource }
}

export function selectProjectData(request: DataSelectionRequest): DataSelectionResult {
  const { project, context, selection, budget } = request
  const baseBudget = {
    maxItems: typeof budget?.maxItems === 'number' ? budget.maxItems : 0,
    maxBytes: typeof budget?.maxBytes === 'number' ? budget.maxBytes : null,
    usedItems: 0,
    usedBytes: 0,
  }
  const failResult = (status: 'denied' | 'invalid', code: string, message: string): DataSelectionResult => ({
    ok: false,
    status,
    code,
    errors: [kerr(code, message)],
    items: [],
    omitted: [],
    missing: [],
    budget: baseBudget,
    policyDigest: '',
  })

  if (!isPlainObject(project) || !isPlainObject(context)) {
    return failResult('invalid', 'INVALID_SCHEMA', '请求缺少 project 或 context')
  }
  if (context.projectId !== project.id) {
    return failResult('denied', 'DENIED', `跨工程数据选择被拒绝：${String(context.projectId)} != ${project.id}`)
  }
  const authorized = Array.isArray(context.authorizedScope) ? [...context.authorizedScope] : []
  const projectToken = `project:${project.id}`
  if (!authorized.includes(projectToken)) {
    return failResult('denied', 'DENIED', `缺少工程权限 ${projectToken}`)
  }
  const selectionCheck = validateSpan(selection)
  const durationTicks =
    isPlainObject(project.spec) && typeof project.spec.durationTicks === 'number'
      ? project.spec.durationTicks
      : -1
  if (
    !selectionCheck.ok ||
    selection.start < 0 ||
    selection.end <= selection.start ||
    selection.end > durationTicks
  ) {
    return failResult('invalid', 'INVALID_SELECTION', '选区非法或超出工程时长')
  }
  if (
    !isPlainObject(budget) ||
    !isSafeInt(budget.maxItems, 0) ||
    (budget.maxBytes !== undefined && !isSafeInt(budget.maxBytes, 0))
  ) {
    return failResult('invalid', 'INVALID_BUDGET', '预算非法：maxItems/maxBytes 需为非负安全整数')
  }
  if (!Array.isArray(request.requestKinds) || request.requestKinds.length === 0) {
    return failResult('invalid', 'INVALID_DATA_KINDS', 'requestKinds 不能为空')
  }
  for (const kind of request.requestKinds) {
    if (!DATA_KINDS.includes(kind)) {
      return failResult('invalid', 'UNKNOWN_DATA_KIND', `未知数据种类 ${String(kind)}`)
    }
  }
  const requested = new Set<DataKind>(request.requestKinds)
  const orderedKinds = DATA_KIND_PRIORITY.filter((kind) => requested.has(kind))
  const maxBytes = budget.maxBytes ?? null
  const lockedScopes = [...(context.lockedScopes ?? [])].sort()
  const policyDigest = sha256Hex(
    canonicalJson({
      schema: 'mixstudio-r3/knowledge/data-policy/v1',
      projectId: project.id,
      rev: project.rev,
      selection: { start: selection.start, end: selection.end },
      requestKinds: orderedKinds,
      budget: { maxItems: budget.maxItems, maxBytes },
      authorizedScope: [...authorized].sort(),
      lockedScopes,
    }),
  )

  const facts = project.facts ?? {}
  const clips = project.clips ?? []
  const links = project.links ?? []
  const built = new Map<DataKind, { items: DataItem[]; missing: MissingDataHint[] }>()

  if (requested.has('spec')) {
    built.set('spec', {
      items: [
        buildDataItem('spec', `spec:${project.id}`, projectToken, 'structured', project.spec as unknown as JsonValue),
      ],
      missing: [],
    })
  }
  if (requested.has('locks')) {
    const overlappingClips = clips.filter((clip) => spansOverlap(clip.span, selection))
    const overlappingClipIds = new Set(overlappingClips.map((clip) => clip.id))
    const selectionLockedScopes = lockedScopes.filter((token) => {
      if (!token.startsWith('clip:')) return true
      return overlappingClipIds.has(token.slice('clip:'.length))
    })
    built.set('locks', {
      items: [
        buildDataItem('locks', `locks:${project.id}`, projectToken, 'structured', {
          lockedClipIds: overlappingClips
            .filter((clip) => clip.locked)
            .map((clip) => clip.id)
            .sort(),
          lockedScopes: selectionLockedScopes,
        }),
      ],
      missing: [],
    })
  }
  if (requested.has('frames-before')) {
    const candidates = clips
      .filter((clip) => clip.role === 'shot' && clip.span.end <= selection.start)
      .sort((left, right) => right.span.end - left.span.end || left.id.localeCompare(right.id))
    const chosen = candidates[0]
    const hasRefs =
      chosen !== undefined && ((chosen.accepted !== undefined ? 1 : 0) + chosen.references.length > 0)
    built.set(
      'frames-before',
      chosen !== undefined && hasRefs
        ? { items: [frameItemForClip('frames-before', chosen)], missing: [] }
        : {
            items: [],
            missing: [
              missingHint(
                'MISSING_FRAME_BEFORE',
                'selection',
                chosen === undefined
                  ? '选区前没有可用的前序镜头帧'
                  : `前序镜头 ${chosen.id} 为占位（缺少 accepted/references），无法提供前后帧`,
                '扩展选区或补齐前序镜头素材/引用',
                'selection.start',
              ),
            ],
          },
    )
  }
  if (requested.has('frames-after')) {
    const candidates = clips
      .filter((clip) => clip.role === 'shot' && clip.span.start >= selection.end)
      .sort((left, right) => left.span.start - right.span.start || left.id.localeCompare(right.id))
    const chosen = candidates[0]
    const hasRefs =
      chosen !== undefined && ((chosen.accepted !== undefined ? 1 : 0) + chosen.references.length > 0)
    built.set(
      'frames-after',
      chosen !== undefined && hasRefs
        ? { items: [frameItemForClip('frames-after', chosen)], missing: [] }
        : {
            items: [],
            missing: [
              missingHint(
                'MISSING_FRAME_AFTER',
                'selection',
                chosen === undefined
                  ? '选区后没有可用的后续镜头帧'
                  : `后续镜头 ${chosen.id} 为占位（缺少 accepted/references），无法提供前后帧`,
                '扩展选区或补齐后续镜头素材/引用',
                'selection.end',
              ),
            ],
          },
    )
  }
  if (requested.has('product-image')) {
    const found = findProductImage(project)
    if ('resource' in found) {
      const resource = found.resource
      built.set('product-image', {
        items: [
          buildDataItem(
            'product-image',
            `product-image:${resource.resourceId}`,
            `resource:${resource.resourceId}`,
            'structured',
            {
              resourceId: resource.resourceId,
              versionId: resource.versionId,
              digest: resource.digest,
              kind: resource.kind,
              bytes: resource.bytes ?? 0,
            },
          ),
        ],
        missing: [],
      })
    } else {
      built.set('product-image', { items: [], missing: [found.missing] })
    }
  }
  if (requested.has('subtitles')) {
    const subtitleFact = facts['subtitle.text']
    const subtitlePlaceholder =
      subtitleFact !== undefined &&
      isPlainObject(subtitleFact) &&
      subtitleFact.kind === 'text' &&
      typeof subtitleFact.text === 'string' &&
      subtitleFact.text.includes('{{product.price}}')
    const allSubtitleClips = clips.filter((clip) => {
      if (clip.role !== 'overlay') return false
      if (
        hasConstraint(clip, 'subtitle-within-frame') ||
        hasConstraint(clip, 'price-in-subtitle') ||
        links.some((link) => link.from === clip.id && link.field === 'subtitle.source')
      ) {
        return true
      }
      if (isPriceTagTargetClip(clip, links)) return false
      if (typeof clip.transforms.subtitleText === 'string') return true
      return subtitlePlaceholder
    })
    const subtitleClips = allSubtitleClips.filter((clip) => spansOverlap(clip.span, selection))
    const items: DataItem[] = []
    const missing: MissingDataHint[] = []
    if (allSubtitleClips.length === 0) {
      missing.push(
        missingHint(
          'MISSING_SUBTITLES',
          'text',
          '选区请求了字幕，但工程没有字幕片段',
          '新增字幕片段或改为请求其他资料',
          'subtitles',
        ),
      )
    } else if (subtitleClips.length === 0) {
      missing.push(
        missingHint(
          'MISSING_SUBTITLES_IN_SELECTION',
          'selection',
          '选区内没有字幕片段',
          '扩展选区或关闭字幕数据请求',
          'selection',
        ),
      )
    }
    for (const clip of subtitleClips) {
      const fact = facts['subtitle.text']
      let text: string | null = null
      if (fact !== undefined && isPlainObject(fact) && fact.kind === 'text' && typeof fact.text === 'string') {
        text = fact.text
      } else if (typeof clip.transforms.subtitleText === 'string') {
        text = clip.transforms.subtitleText
      }
      if (text === null) {
        missing.push(
          missingHint(
            'MISSING_SUBTITLE_TEXT',
            'text',
            `字幕片段 ${clip.id} 缺少文本`,
            '设置 subtitle.text 文本事实或片段 transforms.subtitleText',
            'subtitle.text',
          ),
        )
        continue
      }
      const sourceRefs: JsonValue[] = clip.references.map((ref) => ({
        resourceId: ref.resourceId,
        versionId: ref.versionId,
        digest: ref.digest,
      }))
      items.push(
        buildDataItem('subtitles', `subtitles:${clip.id}`, `clip:${clip.id}`, 'untrusted-text', {
          clipId: clip.id,
          span: { start: clip.span.start, end: clip.span.end },
          text,
          sourceRefs,
        }),
      )
    }
    built.set('subtitles', { items, missing })
  }
  if (requested.has('beats')) {
    const beats = project.beats ?? []
    if (beats.length === 0) {
      built.set('beats', {
        items: [],
        missing: [
          missingHint('MISSING_BEATS', 'beats', '工程没有节拍数据', '先分析配乐节拍或改为手工裁剪', 'beats'),
        ],
      })
    } else {
      const inWindow = beats
        .filter((beat) => beat.tick >= selection.start && beat.tick < selection.end)
        .sort((left, right) => left.tick - right.tick)
        .map((beat) => {
          const entry: { tick: number; strength?: number } = { tick: beat.tick }
          if (beat.strength !== undefined) entry.strength = beat.strength
          return entry
        })
      if (inWindow.length === 0) {
        built.set('beats', {
          items: [],
          missing: [
            missingHint(
              'MISSING_BEATS_IN_SELECTION',
              'beats',
              '选区内没有节拍点',
              '扩大选区或关闭节拍数据请求',
              'selection',
            ),
          ],
        })
      } else {
        built.set('beats', {
          items: [
            buildDataItem('beats', `beats:${project.id}`, projectToken, 'structured', {
              beats: inWindow,
              window: { start: selection.start, end: selection.end },
            }),
          ],
          missing: [],
        })
      }
    }
  }

  const items: DataItem[] = []
  const omitted: OmittedData[] = []
  const missing: MissingDataHint[] = []
  let usedBytes = 0
  let trimmed = 0

  for (const kind of orderedKinds) {
    const entry = built.get(kind)
    if (entry === undefined) continue
    for (const hint of entry.missing) pushMissing(missing, hint)
    for (const item of entry.items) {
      if (!authorized.includes(item.scopeToken)) {
        omitted.push({
          kind,
          id: item.id,
          reason: 'denied',
          scopeToken: item.scopeToken,
          hint: `缺少权限 ${item.scopeToken}`,
        })
        pushMissing(
          missing,
          missingHint(
            'SCOPE_DENIED',
            'selection',
            `无权访问 ${item.scopeToken}`,
            `申请授权 ${item.scopeToken}`,
            item.scopeToken,
          ),
        )
        continue
      }
      const fitsItems = items.length + 1 <= budget.maxItems
      const fitsBytes = maxBytes === null || usedBytes + item.bytes <= maxBytes
      if (!fitsItems || !fitsBytes) {
        trimmed += 1
        omitted.push({
          kind,
          id: item.id,
          reason: 'budget',
          scopeToken: item.scopeToken,
          hint: `预算不足，未包含 ${item.id}`,
        })
        continue
      }
      items.push(item)
      usedBytes += item.bytes
    }
  }

  if (trimmed > 0) {
    pushMissing(
      missing,
      missingHint(
        'BUDGET_TRUNCATED',
        'selection',
        `预算裁减了 ${trimmed} 项资料`,
        '提高预算或缩小选区/请求范围',
        'budget',
      ),
    )
    if (items.length === 0) {
      pushMissing(
        missing,
        missingHint('BUDGET_EXCEEDED', 'selection', '预算不足以包含任何请求资料', '提高预算后重试', 'budget'),
      )
    }
  }

  const status = omitted.length > 0 || missing.length > 0 ? 'partial' : 'complete'
  return {
    ok: true,
    status,
    code: null,
    errors: [],
    items,
    omitted,
    missing,
    budget: {
      maxItems: budget.maxItems,
      maxBytes,
      usedItems: items.length,
      usedBytes,
    },
    policyDigest,
  }
}

// ---------------------------------------------------------------------------
// Recipes (R09) — versioned actions, explicit verification before activation
// ---------------------------------------------------------------------------

export interface RecipeActionRef {
  kind: 'rule' | 'capability' | 'check'
  id: string
  version: string
  digest: string
}

export interface RecipeStep {
  id: string
  phase: 'decide' | 'produce' | 'validate'
  action: RecipeActionRef
}

export interface RecipeVerification {
  verifier: string
  verifiedAt: string
  evidenceRefs: string[]
  recipeDigest: string
}

export interface RecipeDefinition {
  recipeId: string
  version: string
  definitionId: string
  title: string
  steps: RecipeStep[]
  source: RuleSource
  status: 'draft' | 'verified' | 'active' | 'retired'
  verification: RecipeVerification | null
  digest: string
}

export interface RecipeInput {
  recipeId: string
  version: string
  definitionId: string
  title: string
  steps: RecipeStep[]
}

export interface RecipeVerificationInput {
  verifier: string
  verifiedAt: string
  evidenceRefs: string[]
}

export interface RecipeResolutionOptions {
  rules?: readonly RuleDefinition[]
  capabilities?: readonly CapabilityDescriptor[]
  checks?: readonly CheckDefinition[]
}

export interface RecipeResolution {
  rules: RuleRef[]
  capabilities: CapabilityDescriptor[]
  checks: string[]
}

export function computeRecipeDigest(
  recipe: Pick<RecipeDefinition, 'recipeId' | 'version' | 'definitionId' | 'title' | 'steps' | 'source'>,
): string {
  return digestOfValue({
    schema: 'mixstudio-r3/knowledge/recipe/v1',
    recipeId: recipe.recipeId,
    version: recipe.version,
    definitionId: recipe.definitionId,
    title: recipe.title,
    steps: recipe.steps,
    source: recipe.source,
  })
}

export function resolveRecipeActions(
  recipe: Pick<RecipeDefinition, 'steps'>,
  options: RecipeResolutionOptions = {},
): KnowledgeResult<RecipeResolution> {
  const rules = options.rules ?? RULES
  const capabilities = options.capabilities ?? CAPABILITIES
  const checks = options.checks ?? KNOWN_CHECKS
  const resolvedRules: RuleRef[] = []
  const resolvedCapabilities: CapabilityDescriptor[] = []
  const resolvedChecks: string[] = []
  for (const step of recipe.steps) {
    const action = step.action
    if (action.kind === 'rule') {
      const found = rules.find((rule) => rule.id === action.id && rule.version === action.version)
      if (found === undefined) {
        return fail('UNKNOWN_ACTION', `配方引用未登记规则 ${String(action.id)}@${String(action.version)}`, {
          field: 'steps.action',
        })
      }
      if (found.digest !== action.digest) {
        return fail('ACTION_DIGEST_MISMATCH', `规则摘要不符：${found.id}@${found.version}`, {
          field: 'steps.action.digest',
        })
      }
      if (!found.verified) {
        return fail('RULE_UNVERIFIED', `规则 ${found.id}@${found.version} 未核实，不能用于配方`, {
          field: 'steps.action',
        })
      }
      if (!resolvedRules.some((ref) => ref.id === found.id && ref.version === found.version)) {
        resolvedRules.push({ id: found.id, version: found.version, digest: found.digest })
      }
    } else if (action.kind === 'capability') {
      const found = capabilities.find(
        (capabilityItem) =>
          capabilityItem.capabilityId === action.id && capabilityItem.version === action.version,
      )
      if (found === undefined) {
        return fail('UNKNOWN_ACTION', `配方引用未登记能力 ${String(action.id)}@${String(action.version)}`, {
          field: 'steps.action',
        })
      }
      if (found.digest !== action.digest) {
        return fail('ACTION_DIGEST_MISMATCH', `能力摘要不符：${found.capabilityId}@${found.version}`, {
          field: 'steps.action.digest',
        })
      }
      if (!found.verified) {
        return fail('CAPABILITY_UNVERIFIED', `能力 ${found.capabilityId}@${found.version} 未核实，不能用于配方`, {
          field: 'steps.action',
        })
      }
      if (
        !resolvedCapabilities.some(
          (item) => item.capabilityId === found.capabilityId && item.version === found.version,
        )
      ) {
        resolvedCapabilities.push(found)
      }
    } else if (action.kind === 'check') {
      const found = checks.find((check) => check.id === action.id && check.version === action.version)
      if (found === undefined) {
        return fail('UNKNOWN_CHECK', `配方引用未登记检查项 ${String(action.id)}@${String(action.version)}`, {
          field: 'steps.action',
        })
      }
      if (found.digest !== action.digest) {
        return fail('ACTION_DIGEST_MISMATCH', `检查项摘要不符：${found.id}@${found.version}`, {
          field: 'steps.action.digest',
        })
      }
      if (!resolvedChecks.includes(found.id)) resolvedChecks.push(found.id)
    } else {
      return fail('INVALID_RECIPE', `未知动作类型 ${String((action as { kind?: unknown }).kind)}`, {
        field: 'steps.action.kind',
      })
    }
  }
  return ok({ rules: resolvedRules, capabilities: resolvedCapabilities, checks: resolvedChecks })
}

function ruleStep(id: string, ruleId: RuleId): RecipeStep {
  const rule = mustRule(ruleId)
  return {
    id,
    phase: 'decide',
    action: { kind: 'rule', id: rule.id, version: rule.version, digest: rule.digest },
  }
}

function capabilityStep(id: string, capabilityId: string): RecipeStep {
  const found = CAPABILITIES.find((capabilityItem) => capabilityItem.capabilityId === capabilityId)
  if (found === undefined) throw new Error(`UNKNOWN_CAPABILITY: ${capabilityId}`)
  return {
    id,
    phase: 'produce',
    action: { kind: 'capability', id: found.capabilityId, version: found.version, digest: found.digest },
  }
}

function checkStep(id: string, checkId: string): RecipeStep {
  const found = KNOWN_CHECKS.find((check) => check.id === checkId)
  if (found === undefined) throw new Error(`UNKNOWN_CHECK: ${checkId}`)
  return {
    id,
    phase: 'validate',
    action: { kind: 'check', id: found.id, version: found.version, digest: found.digest },
  }
}

function makeRecipe(
  recipeId: string,
  definitionId: string,
  title: string,
  steps: RecipeStep[],
): RecipeDefinition {
  const source = authoritySource(['R01', 'R04', 'R07', 'R09'])
  const base = { recipeId, version: '1.0.0', definitionId, title, steps, source }
  return {
    ...base,
    status: 'draft',
    verification: null,
    digest: computeRecipeDigest(base),
  }
}

export const RECIPES: readonly RecipeDefinition[] = [
  makeRecipe('recipe.ad-standard', 'mixstudio.template.ad', '短广告标准配方（未核实草稿）', [
    ruleStep('step-rule-price-tag', 'price-tag'),
    ruleStep('step-rule-price-narration', 'price-narration'),
    ruleStep('step-rule-subtitle', 'subtitle'),
    ruleStep('step-rule-loudness', 'loudness'),
    ruleStep('step-rule-layer', 'layer'),
    capabilityStep('step-cap-video-shot', 'video.shot'),
    capabilityStep('step-cap-video-overlay', 'video.overlay'),
    capabilityStep('step-cap-audio-tts', 'audio.tts'),
    capabilityStep('step-cap-audio-select', 'audio.select'),
    capabilityStep('step-cap-audio-mix', 'audio.mix'),
    capabilityStep('step-cap-video-compose', 'video.compose'),
    checkStep('step-check-price-consistency', 'price-consistency'),
    checkStep('step-check-loudness', 'loudness'),
    checkStep('step-check-layer-bounds', 'layer-bounds'),
    checkStep('step-check-subtitle-in-frame', 'subtitle-in-frame'),
  ]),
  makeRecipe('recipe.audio-only-standard', 'mixstudio.template.audio-only', '纯音频标准配方（未核实草稿）', [
    ruleStep('step-rule-loudness', 'loudness'),
    capabilityStep('step-cap-audio-import', 'audio.import'),
    capabilityStep('step-cap-audio-gain', 'audio.gain'),
    capabilityStep('step-cap-audio-mix', 'audio.mix'),
    capabilityStep('step-cap-audio-preserve', 'audio.preserve'),
    checkStep('step-check-loudness', 'loudness'),
    checkStep('step-check-peak-level', 'peak-level'),
    checkStep('step-check-silence', 'silence'),
    checkStep('step-check-sample-count', 'sample-count'),
  ]),
  makeRecipe('recipe.adaptation-standard', 'mixstudio.template.adaptation', '改编标准配方（未核实草稿）', [
    ruleStep('step-rule-subtitle', 'subtitle'),
    ruleStep('step-rule-layer', 'layer'),
    ruleStep('step-rule-loudness', 'loudness'),
    capabilityStep('step-cap-restudio-extract', 'restudio.extract'),
    capabilityStep('step-cap-subtitle-revise', 'subtitle.revise'),
    capabilityStep('step-cap-audio-preserve', 'audio.preserve'),
    capabilityStep('step-cap-video-recompose', 'video.recompose'),
    checkStep('step-check-source-digest', 'source-digest-unchanged'),
    checkStep('step-check-subtitle-in-frame', 'subtitle-in-frame'),
    checkStep('step-check-duration', 'duration'),
  ]),
]

export function getRecipe(recipeId: string, version?: string): KnowledgeResult<RecipeDefinition> {
  const found = RECIPES.find((recipe) => recipe.recipeId === recipeId)
  if (found === undefined) {
    return fail('RECIPE_UNKNOWN', `未登记配方 ${String(recipeId)}`, {
      field: 'recipeId',
      recovery: '使用 RECIPES 查看已登记配方',
    })
  }
  if (version !== undefined && found.version !== version) {
    return fail('RECIPE_VERSION_MISMATCH', `配方版本不符：${recipeId} 期望 ${version}，实际 ${found.version}`, {
      field: 'version',
    })
  }
  return ok(found)
}

function validateRecipeShape(input: RecipeInput): KnowledgeError | null {
  if (!isNonEmptyString(input.recipeId) || !ID_PATTERN.test(input.recipeId)) {
    return kerr('INVALID_RECIPE', 'recipeId 非法', { field: 'recipeId' })
  }
  if (!isNonEmptyString(input.version) || !ID_PATTERN.test(input.version)) {
    return kerr('INVALID_RECIPE', 'version 非法', { field: 'version' })
  }
  if (!isNonEmptyString(input.title)) return kerr('INVALID_RECIPE', 'title 不能为空', { field: 'title' })
  if (!Array.isArray(input.steps) || input.steps.length === 0) {
    return kerr('INVALID_RECIPE', 'steps 不能为空', { field: 'steps' })
  }
  const seen = new Set<string>()
  for (const step of input.steps) {
    if (!isPlainObject(step) || !isNonEmptyString(step.id) || !ID_PATTERN.test(step.id)) {
      return kerr('INVALID_RECIPE', 'step id 非法', { field: 'steps.id' })
    }
    if (seen.has(step.id)) return kerr('INVALID_RECIPE', `重复步骤 ${step.id}`, { field: 'steps.id' })
    seen.add(step.id)
    if (step.phase !== 'decide' && step.phase !== 'produce' && step.phase !== 'validate') {
      return kerr('INVALID_RECIPE', `步骤 ${step.id} phase 非法`, { field: 'steps.phase' })
    }
    const action = step.action
    if (
      !isPlainObject(action) ||
      !isNonEmptyString(action.id) ||
      !isNonEmptyString(action.version) ||
      (action.kind !== 'rule' && action.kind !== 'capability' && action.kind !== 'check')
    ) {
      return kerr('INVALID_RECIPE', `步骤 ${step.id} 动作引用非法`, { field: 'steps.action' })
    }
  }
  return null
}

function recipeCapabilityError(template: TemplateDefinition, resolution: RecipeResolution): KnowledgeError | null {
  for (const capability of resolution.capabilities) {
    if (!template.allowedCapabilities.includes(capability.capabilityId)) {
      return kerr(
        'CAPABILITY_NOT_ALLOWED',
        `模板 ${template.definitionId} 不允许配方能力 ${capability.capabilityId}`,
        { field: 'steps.action' },
      )
    }
  }
  return null
}

export function defineRecipe(input: RecipeInput): KnowledgeResult<RecipeDefinition> {
  if (!isPlainObject(input)) return fail('INVALID_RECIPE', '配方输入非法')
  const template = getTemplate(input.definitionId)
  if (!template.ok) {
    return fail('UNKNOWN_TEMPLATE', `配方引用未知模板 ${String(input.definitionId)}`, {
      field: 'definitionId',
    })
  }
  const shapeError = validateRecipeShape(input)
  if (shapeError !== null) return { ok: false, error: shapeError }
  const resolution = resolveRecipeActions({ steps: input.steps })
  if (!resolution.ok) return resolution
  const capabilityError = recipeCapabilityError(template.value, resolution.value)
  if (capabilityError !== null) return { ok: false, error: capabilityError }
  const source = authoritySource(['R01', 'R04', 'R07', 'R09'])
  const base = {
    recipeId: input.recipeId,
    version: input.version,
    definitionId: input.definitionId,
    title: input.title,
    steps: structuredClone(input.steps),
    source,
  }
  return ok({
    ...base,
    status: 'draft',
    verification: null,
    digest: computeRecipeDigest(base),
  })
}

export function verifyRecipe(
  recipe: RecipeDefinition,
  input: RecipeVerificationInput,
  options: RecipeResolutionOptions = {},
): KnowledgeResult<RecipeDefinition> {
  if (
    !isPlainObject(input) ||
    !isNonEmptyString(input.verifier) ||
    !isNonEmptyString(input.verifiedAt) ||
    !Array.isArray(input.evidenceRefs) ||
    input.evidenceRefs.length === 0 ||
    !input.evidenceRefs.every(isNonEmptyString)
  ) {
    return fail('INVALID_VERIFICATION', '显式核实需要 verifier、verifiedAt 与至少一条 evidenceRefs', {
      field: 'verification',
    })
  }
  if (recipe.status === 'retired') {
    return fail('RECIPE_RETIRED', `配方 ${recipe.recipeId} 已退役，不能核实`, { field: 'status' })
  }
  const digest = computeRecipeDigest(recipe)
  if (recipe.digest !== digest) {
    return fail('RECIPE_TAMPERED', '配方摘要与内容不符，拒绝核实', { field: 'digest' })
  }
  const template = getTemplate(recipe.definitionId)
  if (!template.ok) {
    return fail('UNKNOWN_TEMPLATE', `配方引用未知模板 ${String(recipe.definitionId)}`, {
      field: 'definitionId',
    })
  }
  const resolution = resolveRecipeActions(recipe, options)
  if (!resolution.ok) return resolution
  const capabilityError = recipeCapabilityError(template.value, resolution.value)
  if (capabilityError !== null) return { ok: false, error: capabilityError }
  const verification: RecipeVerification = {
    verifier: input.verifier.trim(),
    verifiedAt: input.verifiedAt,
    evidenceRefs: [...input.evidenceRefs],
    recipeDigest: digest,
  }
  return ok({ ...recipe, status: 'verified', verification, digest })
}

export function activateRecipe(
  recipe: RecipeDefinition,
  options: RecipeResolutionOptions = {},
): KnowledgeResult<RecipeDefinition> {
  if (recipe.status === 'retired') {
    return fail('RECIPE_RETIRED', `配方 ${recipe.recipeId} 已退役，不能激活`, { field: 'status' })
  }
  if (recipe.verification === null) {
    return fail('RECIPE_UNVERIFIED', `配方 ${recipe.recipeId} 未核实，不能激活`, {
      field: 'verification',
      recovery: '先显式核实并记录审核者与证据',
    })
  }
  const digest = computeRecipeDigest(recipe)
  if (
    recipe.digest !== digest ||
    recipe.verification.recipeDigest !== digest
  ) {
    return fail('RECIPE_TAMPERED', `配方 ${recipe.recipeId} 核实后内容发生变化，拒绝激活`, {
      field: 'verification.recipeDigest',
    })
  }
  const template = getTemplate(recipe.definitionId)
  if (!template.ok) {
    return fail('UNKNOWN_TEMPLATE', `配方引用未知模板 ${String(recipe.definitionId)}`, {
      field: 'definitionId',
    })
  }
  const resolution = resolveRecipeActions(recipe, options)
  if (!resolution.ok) return resolution
  const capabilityError = recipeCapabilityError(template.value, resolution.value)
  if (capabilityError !== null) return { ok: false, error: capabilityError }
  if (recipe.status !== 'verified' && recipe.status !== 'active') {
    return fail('RECIPE_UNVERIFIED', `配方 ${recipe.recipeId} 状态为 ${recipe.status}，不能激活`, {
      field: 'status',
    })
  }
  return ok({ ...recipe, status: 'active' })
}

// ---------------------------------------------------------------------------
// Experiences (R09) — retrieval only after explicit review
// ---------------------------------------------------------------------------

export const EXPERIENCE_SCENES = [
  'price-change',
  'shot-replace',
  'subtitle-revise',
  'audio-mix',
  'media-adaptation',
] as const
export type ExperienceScene = (typeof EXPERIENCE_SCENES)[number]
export type ExperienceOutcome = 'accepted' | 'rejected' | 'failed'

export interface ExperienceInput {
  scene: ExperienceScene
  mode: ProjectMode
  projectId: string
  recordedBy: string
  summary: string
  outcome: ExperienceOutcome
  failureReasons?: string[]
  evidenceRefs: string[]
  inputs?: Ref[]
  ruleRefs?: RuleRef[]
  visibility?: 'project' | 'global'
  recordedAt: string
}

export interface ExperienceReview {
  reviewer: string
  decision: 'approved' | 'rejected'
  reviewedAt: string
  evidenceRefs: string[]
  note: string
}

export interface ExperienceReviewInput {
  reviewer: string
  decision: 'approved' | 'rejected'
  reviewedAt: string
  evidenceRefs: string[]
  note: string
}

export interface ExperienceRecord {
  id: string
  scene: ExperienceScene
  mode: ProjectMode
  projectId: string
  recordedBy: string
  summary: string
  outcome: ExperienceOutcome
  failureReasons: string[]
  evidenceRefs: string[]
  inputs: Ref[]
  ruleRefs: RuleRef[]
  visibility: 'project' | 'global'
  recordedAt: string
  review: ExperienceReview | null
  digest: string
}

export interface ExperienceQuery {
  scene: ExperienceScene
  mode?: ProjectMode
  projectId?: string
  outcome?: ExperienceOutcome
  maxResults?: number
}

export interface RetrievedExperience {
  experience: ExperienceRecord
  review: ExperienceReview
}

export interface ExperienceRetrievalResult {
  ok: boolean
  error: KnowledgeError | null
  items: RetrievedExperience[]
  excluded: Array<{ id: string; reason: string }>
}

function experienceDigest(record: Omit<ExperienceRecord, 'digest'>): string {
  return digestOfValue({
    schema: 'mixstudio-r3/knowledge/experience/v1',
    id: record.id,
    scene: record.scene,
    mode: record.mode,
    projectId: record.projectId,
    recordedBy: record.recordedBy,
    summary: record.summary,
    outcome: record.outcome,
    failureReasons: record.failureReasons,
    evidenceRefs: record.evidenceRefs,
    inputs: record.inputs,
    ruleRefs: record.ruleRefs,
    visibility: record.visibility,
    recordedAt: record.recordedAt,
    review: record.review,
  })
}

function recordDigestMatches(record: ExperienceRecord): boolean {
  try {
    const { digest, ...rest } = record
    return typeof digest === 'string' && experienceDigest(rest) === digest
  } catch {
    return false
  }
}

function validRuleRef(rule: unknown): rule is RuleRef {
  if (!isPlainObject(rule)) return false
  return (
    isNonEmptyString(rule.id) &&
    isNonEmptyString(rule.version) &&
    typeof rule.digest === 'string' &&
    SHA256_PATTERN.test(rule.digest)
  )
}

export function recordExperience(input: ExperienceInput): KnowledgeResult<ExperienceRecord> {
  if (!isPlainObject(input)) return fail('INVALID_EXPERIENCE', '经验输入非法')
  if (!EXPERIENCE_SCENES.includes(input.scene)) {
    return fail('UNKNOWN_SCENE', `未知经验场景 ${String(input.scene)}`, { field: 'scene' })
  }
  if (input.mode !== 'audio-visual' && input.mode !== 'audio') {
    return fail('INVALID_EXPERIENCE', 'mode 非法', { field: 'mode' })
  }
  if (
    !isNonEmptyString(input.projectId) ||
    !isNonEmptyString(input.recordedBy) ||
    !isNonEmptyString(input.summary) ||
    !isNonEmptyString(input.recordedAt)
  ) {
    return fail('INVALID_EXPERIENCE', '经验缺少必要字段（projectId/recordedBy/summary/recordedAt）', {
      field: 'experience',
    })
  }
  if (
    input.outcome !== 'accepted' &&
    input.outcome !== 'rejected' &&
    input.outcome !== 'failed'
  ) {
    return fail('INVALID_EXPERIENCE', 'outcome 非法', { field: 'outcome' })
  }
  if (
    !Array.isArray(input.evidenceRefs) ||
    input.evidenceRefs.length === 0 ||
    !input.evidenceRefs.every(isNonEmptyString)
  ) {
    return fail('INVALID_EXPERIENCE', '记录经验至少需要一条证据引用', { field: 'evidenceRefs' })
  }
  const failureReasons = input.failureReasons ?? []
  if (
    !Array.isArray(failureReasons) ||
    !failureReasons.every(isNonEmptyString) ||
    (input.outcome === 'failed' && failureReasons.length === 0)
  ) {
    return fail('INVALID_EXPERIENCE', '失败经验必须记录失败原因', { field: 'failureReasons' })
  }
  const inputs = input.inputs ?? []
  if (!Array.isArray(inputs)) {
    return fail('INVALID_EXPERIENCE', 'inputs 非法', { field: 'inputs' })
  }
  for (const ref of inputs) {
    const refCheck = validateRef(ref)
    if (!refCheck.ok) return fail('INVALID_EXPERIENCE', 'inputs 引用非法', { field: 'inputs' })
  }
  const ruleRefs = input.ruleRefs ?? []
  if (!Array.isArray(ruleRefs) || !ruleRefs.every(validRuleRef)) {
    return fail('INVALID_EXPERIENCE', 'ruleRefs 非法', { field: 'ruleRefs' })
  }
  const visibility = input.visibility ?? 'project'
  if (visibility !== 'project' && visibility !== 'global') {
    return fail('INVALID_EXPERIENCE', 'visibility 非法', { field: 'visibility' })
  }
  const core = {
    scene: input.scene,
    mode: input.mode,
    projectId: input.projectId,
    recordedBy: input.recordedBy,
    summary: input.summary,
    outcome: input.outcome,
    failureReasons: [...failureReasons],
    evidenceRefs: [...input.evidenceRefs],
    inputs: structuredClone(inputs),
    ruleRefs: structuredClone(ruleRefs),
    visibility,
    recordedAt: input.recordedAt,
  }
  const id = `exp-${sha256Hex(
    canonicalJson({ schema: 'mixstudio-r3/knowledge/experience-id/v1', ...core }),
  ).slice(0, 16)}`
  const withoutDigest: Omit<ExperienceRecord, 'digest'> = { id, ...core, review: null }
  return ok({ ...withoutDigest, digest: experienceDigest(withoutDigest) })
}

export function reviewExperience(
  record: ExperienceRecord,
  review: ExperienceReviewInput,
): KnowledgeResult<ExperienceRecord> {
  if (!recordDigestMatches(record)) {
    return fail('EXPERIENCE_TAMPERED', `经验 ${String(record.id)} 摘要不符，拒绝审核`, { field: 'digest' })
  }
  if (record.review !== null) {
    return fail('EXPERIENCE_ALREADY_REVIEWED', `经验 ${record.id} 已审核，不能重复审核`, {
      field: 'review',
    })
  }
  if (
    !isPlainObject(review) ||
    !isNonEmptyString(review.reviewer) ||
    !isNonEmptyString(review.reviewedAt) ||
    (review.decision !== 'approved' && review.decision !== 'rejected') ||
    !Array.isArray(review.evidenceRefs) ||
    review.evidenceRefs.length === 0 ||
    !review.evidenceRefs.every(isNonEmptyString)
  ) {
    return fail('INVALID_REVIEW', '显式审核需要审核者、时间、结论与至少一条证据', { field: 'review' })
  }
  const reviewer = review.reviewer.trim()
  if (reviewer === record.recordedBy.trim()) {
    return fail('SELF_REVIEW_FORBIDDEN', '记录者不能自行审核自己的经验', { field: 'review.reviewer' })
  }
  const note = typeof review.note === 'string' ? review.note : ''
  const newReview: ExperienceReview = {
    reviewer,
    decision: review.decision,
    reviewedAt: review.reviewedAt,
    evidenceRefs: [...review.evidenceRefs],
    note,
  }
  const { digest: _oldDigest, ...rest } = record
  void _oldDigest
  const withoutDigest: Omit<ExperienceRecord, 'digest'> = { ...rest, review: newReview }
  return ok({ ...withoutDigest, digest: experienceDigest(withoutDigest) })
}

export function retrieveExperiences(
  records: readonly ExperienceRecord[],
  query: ExperienceQuery,
): ExperienceRetrievalResult {
  const queryError = (code: string, message: string): ExperienceRetrievalResult => ({
    ok: false,
    error: kerr(code, message, { field: 'query' }),
    items: [],
    excluded: [],
  })
  if (!isPlainObject(query) || !EXPERIENCE_SCENES.includes(query.scene)) {
    return queryError('UNKNOWN_SCENE', `未知经验场景 ${String(query.scene)}`)
  }
  if (query.mode !== undefined && query.mode !== 'audio-visual' && query.mode !== 'audio') {
    return queryError('INVALID_QUERY', 'mode 非法')
  }
  if (
    query.outcome !== undefined &&
    query.outcome !== 'accepted' &&
    query.outcome !== 'rejected' &&
    query.outcome !== 'failed'
  ) {
    return queryError('INVALID_QUERY', 'outcome 非法')
  }
  if (query.maxResults !== undefined && !isSafeInt(query.maxResults, 1)) {
    return queryError('INVALID_QUERY', 'maxResults 需为正安全整数')
  }

  const matched: RetrievedExperience[] = []
  const excluded: Array<{ id: string; reason: string }> = []
  for (const record of records) {
    if (!recordDigestMatches(record)) {
      excluded.push({ id: record.id, reason: 'tampered' })
      continue
    }
    if (record.review === null) {
      excluded.push({ id: record.id, reason: 'unreviewed' })
      continue
    }
    const review = record.review
    if (review.decision !== 'approved') {
      excluded.push({ id: record.id, reason: 'rejected' })
      continue
    }
    if (record.scene !== query.scene) {
      excluded.push({ id: record.id, reason: 'scene-mismatch' })
      continue
    }
    if (query.mode !== undefined && record.mode !== query.mode) {
      excluded.push({ id: record.id, reason: 'mode-mismatch' })
      continue
    }
    if (query.outcome !== undefined && record.outcome !== query.outcome) {
      excluded.push({ id: record.id, reason: 'outcome-mismatch' })
      continue
    }
    if (
      record.visibility === 'project' &&
      (query.projectId === undefined || query.projectId !== record.projectId)
    ) {
      excluded.push({ id: record.id, reason: 'project-mismatch' })
      continue
    }
    matched.push({ experience: record, review })
  }
  const rank: Record<ExperienceOutcome, number> = { accepted: 0, rejected: 1, failed: 2 }
  matched.sort(
    (left, right) =>
      rank[left.experience.outcome] - rank[right.experience.outcome] ||
      left.experience.id.localeCompare(right.experience.id),
  )
  const limited = query.maxResults === undefined ? matched : matched.slice(0, query.maxResults)
  if (query.maxResults !== undefined) {
    for (const item of matched.slice(query.maxResults)) {
      excluded.push({ id: item.experience.id, reason: 'limit' })
    }
  }
  return { ok: true, error: null, items: limited, excluded }
}

// ---------------------------------------------------------------------------
// Cache key — covers input versions, params, rules, model, seed and project isolation
// ---------------------------------------------------------------------------

export interface CacheKeyInput {
  projectId: string
  inputs: Ref[]
  params: JsonValue
  rules: RuleRef[]
  model: { provider: string; model: string; version?: string } | null
  seed: string | number | null
}

export function buildCacheKey(input: CacheKeyInput): KnowledgeResult<string> {
  if (!isPlainObject(input)) return fail('INVALID_CACHE_KEY', '缓存键输入非法')
  if (!isNonEmptyString(input.projectId) || !ID_PATTERN.test(input.projectId)) {
    return fail('INVALID_CACHE_KEY', 'projectId 非法', { field: 'projectId' })
  }
  if (!Array.isArray(input.inputs)) {
    return fail('INVALID_CACHE_KEY', 'inputs 非法', { field: 'inputs' })
  }
  for (const ref of input.inputs) {
    const refCheck = validateRef(ref)
    if (!refCheck.ok) return fail('INVALID_CACHE_KEY', '输入引用非法', { field: 'inputs' })
  }
  if (!Array.isArray(input.rules)) {
    return fail('INVALID_CACHE_KEY', 'rules 非法', { field: 'rules' })
  }
  for (const rule of input.rules) {
    if (
      !isPlainObject(rule) ||
      !isNonEmptyString(rule.id) ||
      !isNonEmptyString(rule.version) ||
      typeof rule.digest !== 'string' ||
      !SHA256_PATTERN.test(rule.digest)
    ) {
      return fail('INVALID_CACHE_KEY', '规则引用非法', { field: 'rules' })
    }
  }
  let model: { provider: string; model: string; version: string | null } | null = null
  if (input.model !== null) {
    if (
      !isPlainObject(input.model) ||
      !isNonEmptyString(input.model.provider) ||
      !isNonEmptyString(input.model.model)
    ) {
      return fail('INVALID_CACHE_KEY', 'model 非法', { field: 'model' })
    }
    if (input.model.version !== undefined && !isNonEmptyString(input.model.version)) {
      return fail('INVALID_CACHE_KEY', 'model.version 非法', { field: 'model.version' })
    }
    model = {
      provider: input.model.provider,
      model: input.model.model,
      version: input.model.version ?? null,
    }
  }
  const seed = input.seed
  if (
    seed !== null &&
    typeof seed !== 'string' &&
    !(typeof seed === 'number' && Number.isFinite(seed))
  ) {
    return fail('INVALID_CACHE_KEY', 'seed 非法', { field: 'seed' })
  }
  const inputs = input.inputs
    .map((ref) => ({ resourceId: ref.resourceId, versionId: ref.versionId, digest: ref.digest }))
    .sort((left, right) =>
      `${left.resourceId}@${left.versionId}@${left.digest}`.localeCompare(
        `${right.resourceId}@${right.versionId}@${right.digest}`,
      ),
    )
  const rules = input.rules
    .map((rule) => ({ id: rule.id, version: rule.version, digest: rule.digest }))
    .sort((left, right) =>
      `${left.id}@${left.version}@${left.digest}`.localeCompare(
        `${right.id}@${right.version}@${right.digest}`,
      ),
    )
  try {
    const payload = {
      schema: 'mixstudio-r3/knowledge/cache/v1',
      projectId: input.projectId,
      inputs,
      params: input.params,
      rules,
      model,
      seed,
    }
    return ok(sha256Hex(canonicalJson(payload)))
  } catch {
    return fail('INVALID_CACHE_KEY', '缓存键参数不可规范化')
  }
}
