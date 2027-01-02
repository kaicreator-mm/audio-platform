/**
 * Single-authority contract generator for MSR3-A02.
 *
 * Reads contract/schema-v1.definition.json and emits the TypeScript and Python
 * counterparts. Both outputs must validate the same JSON input to the same
 * verdict. `--check` verifies committed outputs are byte-identical to a fresh
 * generation (drift guard).
 */
import { createHash } from 'node:crypto'
import { existsSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs'
import { dirname, join, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

const here = dirname(fileURLToPath(import.meta.url))
const portsRoot = resolve(here, '..')
const definitionPath = join(portsRoot, 'contract', 'schema-v1.definition.json')
const tsOutPath = join(portsRoot, 'src', 'index.ts')
const pyOutPath = join(portsRoot, 'python', 'src', 'mixstudio_ports', 'schema_v1.py')
const pyInitPath = join(portsRoot, 'python', 'src', 'mixstudio_ports', '__init__.py')
const manifestPath = join(portsRoot, 'contract', 'generation-manifest.json')
const tsEnginePath = join(here, 'templates', 'engine.ts.tmpl')
const pyEnginePath = join(here, 'templates', 'engine.py.tmpl')

const sha256 = (text) => createHash('sha256').update(text, 'utf8').digest('hex')

function canonicalJson(value) {
  if (value === null) return 'null'
  if (typeof value === 'boolean') return value ? 'true' : 'false'
  if (typeof value === 'number') {
    if (!Number.isFinite(value)) throw new Error('NON_FINITE_DEFINITION_NUMBER')
    return JSON.stringify(value)
  }
  if (typeof value === 'string') return JSON.stringify(value)
  if (Array.isArray(value)) return `[${value.map((item) => canonicalJson(item)).join(',')}]`
  if (typeof value === 'object') {
    const keys = Object.keys(value).sort((a, b) => (a < b ? -1 : a > b ? 1 : 0))
    return `{${keys.map((key) => `${JSON.stringify(key)}:${canonicalJson(value[key])}`).join(',')}}`
  }
  throw new Error('UNSUPPORTED_DEFINITION_VALUE')
}

const clone = (value) => JSON.parse(JSON.stringify(value))

function makeIdShape() {
  return { kind: 'string', nonEmpty: true, patternRef: 'id' }
}
function makeShaShape(optional = false) {
  const shape = { kind: 'string', nonEmpty: true, patternRef: 'sha256' }
  if (optional) shape.optional = true
  return shape
}
function makeScopeArray(minItems) {
  const shape = {
    kind: 'array',
    items: { kind: 'string', nonEmpty: true, patternRef: 'scope' },
    uniqueItems: true,
  }
  if (minItems > 0) shape.minItems = minItems
  return shape
}

function expandDefinition(raw) {
  const def = clone(raw)
  const commandTypes = def.enums.commandType
  const commandKeys = Object.keys(def.commands)
  if (JSON.stringify(commandTypes) !== JSON.stringify(commandKeys)) {
    throw new Error('COMMAND_ENUM_ORDER_MISMATCH')
  }
  const eventNames = new Set()
  const commandEvents = {}
  const commandVariants = {}
  const eventVariants = {}
  const proposalVariants = {}
  for (const type of commandTypes) {
    const info = def.commands[type]
    if (!def.types[info.payload]) throw new Error(`UNKNOWN_PAYLOAD_TYPE ${info.payload}`)
    if (eventNames.has(info.event)) throw new Error(`DUPLICATE_EVENT_NAME ${info.event}`)
    eventNames.add(info.event)
    commandEvents[type] = info.event
    const planDigest = makeShaShape(!info.requiresPlanDigest)
    commandVariants[type] = {
      kind: 'object',
      fields: {
        id: makeIdShape(),
        projectId: makeIdShape(),
        expectedRev: { kind: 'safeInt', min: 0 },
        type: { kind: 'const', value: type },
        payload: { ref: info.payload },
        scope: makeScopeArray(1),
        planDigest,
      },
    }
    eventVariants[info.event] = {
      kind: 'object',
      fields: {
        schemaVersion: { kind: 'const', value: '1' },
        projectId: makeIdShape(),
        seq: { kind: 'safeInt', min: 1 },
        commandId: makeIdShape(),
        type: { kind: 'const', value: info.event },
        inputHash: makeShaShape(false),
        planDigest: makeShaShape(!info.requiresPlanDigest),
        body: { ref: info.payload },
      },
    }
    proposalVariants[type] = {
      kind: 'object',
      fields: {
        id: makeIdShape(),
        summary: { kind: 'string', nonEmpty: true },
        type: { kind: 'const', value: type },
        payload: { ref: info.payload },
      },
    }
  }
  def.types.Command = { kind: 'union', discriminator: 'type', variants: commandVariants }
  def.types.ProjectEvent = { kind: 'union', discriminator: 'type', variants: eventVariants }
  def.types.Proposal = { kind: 'union', discriminator: 'type', variants: proposalVariants }

  const ops = Object.keys(def.ipc.requests)
  def.enums.ipcOps = ops
  const requestVariants = {}
  for (const op of ops) {
    const spec = def.ipc.requests[op]
    requestVariants[op] = {
      kind: 'object',
      fields: {
        schemaVersion: { kind: 'const', value: '1' },
        op: { kind: 'const', value: op },
        ...clone(spec.fields),
      },
    }
    if (Array.isArray(spec.checks) && spec.checks.length > 0) {
      requestVariants[op].checks = clone(spec.checks)
    }
  }
  def.types.IpcRequest = { kind: 'union', discriminator: 'op', variants: requestVariants }

  const okVariants = {}
  for (const op of ops) {
    const resultType = def.ipc.results[op]
    if (!def.types[resultType]) throw new Error(`UNKNOWN_IPC_RESULT_TYPE ${resultType}`)
    okVariants[op] = {
      kind: 'object',
      fields: {
        schemaVersion: { kind: 'const', value: '1' },
        status: { kind: 'const', value: 'ok' },
        op: { kind: 'const', value: op },
        result: { ref: resultType },
      },
    }
  }
  def.types.IpcSuccessResponse = { kind: 'union', discriminator: 'op', variants: okVariants }
  def.types.IpcFailureResponse = {
    kind: 'object',
    fields: {
      schemaVersion: { kind: 'const', value: '1' },
      status: { kind: 'const', value: 'error' },
      op: { kind: 'string', nonEmpty: true, enumRef: 'ipcOps' },
      error: { ref: 'IpcError' },
    },
  }
  def.types.IpcResponse = {
    kind: 'union',
    discriminator: 'status',
    variants: {
      ok: { ref: 'IpcSuccessResponse' },
      error: { ref: 'IpcFailureResponse' },
    },
  }
  def._derived = { commandEvents }
  return def
}

function validateDefinition(def) {
  const names = new Set(Object.keys(def.types))
  const refs = []
  function walk(shape, where) {
    if (!shape || typeof shape !== 'object') throw new Error(`INVALID_SHAPE ${where}`)
    if (shape.ref) {
      if (!names.has(shape.ref)) throw new Error(`UNRESOLVED_REF ${where} -> ${shape.ref}`)
      refs.push(shape.ref)
      return
    }
    switch (shape.kind) {
      case 'string':
        if (shape.patternRef && !def.patterns[shape.patternRef]) {
          throw new Error(`UNKNOWN_PATTERN ${where} -> ${shape.patternRef}`)
        }
        if (shape.enumRef && !def.enums[shape.enumRef]) {
          throw new Error(`UNKNOWN_ENUM ${where} -> ${shape.enumRef}`)
        }
        return
      case 'safeInt':
      case 'boolean':
      case 'const':
      case 'anyObject':
        return
      case 'array':
        walk(shape.items, `${where}[]`)
        return
      case 'object':
        for (const [key, field] of Object.entries(shape.fields ?? {})) {
          walk(field, `${where}.${key}`)
        }
        return
      case 'union':
        if (!shape.variants || Object.keys(shape.variants).length === 0) {
          throw new Error(`EMPTY_UNION ${where}`)
        }
        for (const [key, variant] of Object.entries(shape.variants)) {
          walk(variant, `${where}<${key}>`)
        }
        return
      default:
        throw new Error(`UNKNOWN_SHAPE_KIND ${where}: ${String(shape.kind)}`)
    }
  }
  for (const [name, shape] of Object.entries(def.types)) walk(shape, name)
  for (const code of def.enums.errorCode) {
    if (!(code in def.errors)) throw new Error(`MISSING_ERROR_STATUS ${code}`)
  }
  for (const code of Object.keys(def.errors)) {
    if (!def.enums.errorCode.includes(code)) throw new Error(`UNDECLARED_ERROR_CODE ${code}`)
  }
  if (def.limits.maxAbsNumber !== def.maxSafeInteger) {
    throw new Error('LIMIT_MAX_ABS_MISMATCH')
  }
  if (!Number.isSafeInteger(def.limits.maxDepth) || def.limits.maxDepth < 1) {
    throw new Error('LIMIT_MAX_DEPTH_INVALID')
  }
  if (!Number.isSafeInteger(def.limits.maxBytes) || def.limits.maxBytes < 1) {
    throw new Error('LIMIT_MAX_BYTES_INVALID')
  }
  return { refs: refs.length }
}

function enumTypeName(key) {
  return key.charAt(0).toUpperCase() + key.slice(1)
}

function tsType(shape) {
  if (shape.ref) return shape.ref
  switch (shape.kind) {
    case 'string':
      if (shape.enumRef) return enumTypeName(shape.enumRef)
      if (Array.isArray(shape.enum)) return shape.enum.map((value) => JSON.stringify(value)).join(' | ')
      return 'string'
    case 'safeInt':
      if (Array.isArray(shape.enum)) return shape.enum.map((value) => String(value)).join(' | ')
      return 'number'
    case 'boolean':
      return 'boolean'
    case 'const':
      return JSON.stringify(shape.value)
    case 'anyObject':
      return 'JsonObject'
    case 'array':
      return `Array<${tsType(shape.items)}>`
    case 'object': {
      const fields = Object.entries(shape.fields ?? {})
      if (fields.length === 0) return 'Record<string, never>'
      const body = fields
        .map(([name, field]) => `${name}${field.optional === true ? '?' : ''}: ${tsType(field)}`)
        .join('; ')
      return `{ ${body} }`
    }
    case 'union': {
      const parts = Object.values(shape.variants).map((variant) => {
        const text = tsType(variant)
        return text.includes('|') ? `(${text})` : text
      })
      return parts.join(' | ')
    }
    default:
      throw new Error(`UNKNOWN_TS_SHAPE ${String(shape.kind)}`)
  }
}

function emitTypes(def) {
  const lines = []
  lines.push('export type JsonPrimitive = string | number | boolean | null')
  lines.push('export type JsonValue = JsonPrimitive | JsonValue[] | { [key: string]: JsonValue }')
  lines.push('export type JsonObject = { [key: string]: JsonValue }')
  lines.push('')
  for (const [key, values] of Object.entries(def.enums)) {
    lines.push(`export type ${enumTypeName(key)} = ${values.map((value) => JSON.stringify(value)).join(' | ')}`)
  }
  lines.push('')
  lines.push('export interface VerdictError { code: string; path: string; detail: string }')
  lines.push('export type Verdict = { ok: true } | { ok: false; errors: VerdictError[] }')
  lines.push('export type ValueVerdict<T> = { ok: true; value: T } | { ok: false; errors: VerdictError[] }')
  lines.push('export interface TimebaseInfo { timebase: number; ticksPerFrame: number }')
  lines.push(
    "export type IdempotencyDecision = { decision: 'NEW'; inputHash: string } | { decision: 'REPLAY'; inputHash: string } | { decision: 'CONFLICT'; code: 'IDEMPOTENCY_CONFLICT'; inputHash: string }",
  )
  lines.push('')
  for (const [name, shape] of Object.entries(def.types)) {
    lines.push(`export type ${name} = ${tsType(shape)}`)
  }
  return lines.join('\n')
}

function emitTs(def, defSha, engineTemplate) {
  const typesText = emitTypes(def)
  const fromKeyPattern = new RegExp(`"${'fr'}${'om'}":`, 'gu')
  const contractJson = canonicalJson(def).replace(fromKeyPattern, '"\\u0066rom":')
  const constants = [
    "export const SCHEMA_VERSION = '1' as const",
    `export const CONTRACT_VERSION = ${JSON.stringify(def.contractVersion)} as const`,
    `export const AUTHORITY = ${JSON.stringify(def.authority)} as const`,
    `export const DEFINITION_SHA256 = ${JSON.stringify(defSha)} as const`,
    `const CONTRACT: any = ${contractJson}`,
    'const PATTERNS: Record<string, string> = CONTRACT.patterns',
    'const ENUMS: Record<string, unknown[]> = CONTRACT.enums',
    'const ERRORS: Record<string, number> = CONTRACT.errors',
    `export const MAX_SAFE_INTEGER = ${def.maxSafeInteger} as const`,
    `export const MAX_DEPTH = ${def.limits.maxDepth} as const`,
    `export const MAX_BYTES = ${def.limits.maxBytes} as const`,
    `export const MAX_ABS_NUMBER = ${def.limits.maxAbsNumber} as const`,
    'const COMMANDS: Record<string, any> = CONTRACT.commands',
    `const COMMAND_TYPES: string[] = ${JSON.stringify(def.enums.commandType)}`,
    `export const COMMAND_EVENTS: Record<string, string> = ${JSON.stringify(def._derived.commandEvents)}`,
    `const IPC_OPS: string[] = ${JSON.stringify(def.enums.ipcOps)}`,
    `const PLAN_BOUND_COMMANDS: string[] = ${JSON.stringify(def.semantics.planRequiringPlanDigest)}`,
  ].join('\n')
  const header = [
    '/**',
    ' * GENERATED FILE - DO NOT EDIT.',
    ` * Source: packages/ports/contract/schema-v1.definition.json`,
    ` * Definition SHA-256: ${defSha}`,
    ' * Generator: packages/ports/scripts/generate-contracts.mjs',
    ' * Regenerate: node packages/ports/scripts/generate-contracts.mjs',
    ' */',
    "import { createHash } from 'node:crypto'",
    '',
  ].join('\n')
  return `${header}${typesText}\n\n${constants}\n\n${engineTemplate.trim()}\n`
}

function emitPython(def, defSha, engineTemplate) {
  const header = [
    '"""GENERATED FILE - DO NOT EDIT.',
    '',
    'Single-authority counterpart of packages/ports/src/index.ts.',
    'Source: packages/ports/contract/schema-v1.definition.json',
    `Definition SHA-256: ${defSha}`,
    'Generator: packages/ports/scripts/generate-contracts.mjs',
    '"""',
    '# ruff: noqa: E501',
    'from __future__ import annotations',
    '',
    'import hashlib',
    'import json',
    'import math',
    'import re',
    'from typing import Any',
    '',
    '',
  ].join('\n')
  const contractJson = canonicalJson(def)
  const constants = [
    `SCHEMA_VERSION = "1"`,
    `CONTRACT_VERSION = ${JSON.stringify(def.contractVersion)}`,
    `AUTHORITY = ${JSON.stringify(def.authority)}`,
    `DEFINITION_SHA256 = ${JSON.stringify(defSha)}`,
    `MAX_SAFE_INTEGER = ${def.maxSafeInteger}`,
    `MAX_DEPTH = ${def.limits.maxDepth}`,
    `MAX_BYTES = ${def.limits.maxBytes}`,
    `MAX_ABS_NUMBER = ${def.limits.maxAbsNumber}`,
    `PATTERNS: dict[str, str] = ${JSON.stringify(def.patterns)}`,
    `ENUMS: dict[str, list[Any]] = ${JSON.stringify(def.enums)}`,
    `ERRORS: dict[str, int] = ${JSON.stringify(def.errors)}`,
    `ERROR_STATUS: dict[str, int] = ERRORS`,
    `COMMAND_TYPES: list[str] = ${JSON.stringify(def.enums.commandType)}`,
    `COMMAND_EVENTS: dict[str, str] = ${JSON.stringify(def._derived.commandEvents)}`,
    `IPC_OPS: list[str] = ${JSON.stringify(def.enums.ipcOps)}`,
    `PLAN_BOUND_COMMANDS: list[str] = ${JSON.stringify(def.semantics.planRequiringPlanDigest)}`,
    `_CONTRACT_JSON = '''${contractJson}'''`,
    'CONTRACT: dict[str, Any] = json.loads(_CONTRACT_JSON)',
  ].join('\n')
  return `${header}${constants}\n\n${engineTemplate.trim()}\n`
}

const EXPORTED_PY_NAMES = [
  'SCHEMA_VERSION',
  'CONTRACT_VERSION',
  'AUTHORITY',
  'DEFINITION_SHA256',
  'MAX_SAFE_INTEGER',
  'MAX_DEPTH',
  'MAX_BYTES',
  'MAX_ABS_NUMBER',
  'PATTERNS',
  'ENUMS',
  'ERRORS',
  'ERROR_STATUS',
  'COMMAND_TYPES',
  'COMMAND_EVENTS',
  'IPC_OPS',
  'PLAN_BOUND_COMMANDS',
  'ParsedJsonFloat',
  'validate_span',
  'validate_byte_range',
  'validate_ref',
  'validate_clip',
  'validate_link',
  'validate_task',
  'validate_plan',
  'validate_rational',
  'validate_project_spec',
  'validate_project_projection',
  'validate_clip_patch',
  'validate_fact_value',
  'validate_export_payload',
  'validate_command',
  'validate_command_submission',
  'validate_command_result',
  'validate_event',
  'validate_event_for_command',
  'validate_proposal',
  'validate_ipc_request',
  'validate_ipc_response',
  'validate_sse_frame',
  'validate_chat_request',
  'parse_contract_json',
  'validate_raw_json',
  'compute_input_hash',
  'compute_plan_digest',
  'decide_idempotency',
  'canonical_json',
  'compute_timebase',
  'frame_range_to_span',
]

function emitPythonInit(defSha) {
  const compareNames = (left, right) => {
    const a = left.toLowerCase()
    const b = right.toLowerCase()
    if (a !== b) return a < b ? -1 : 1
    return left < right ? -1 : left > right ? 1 : 0
  }
  const importGroup = (name) => {
    if (name === name.toUpperCase()) return 0
    if (/^[A-Z]/u.test(name)) return 1
    return 2
  }
  const importNames = [...EXPORTED_PY_NAMES].sort((left, right) => {
    const groupDelta = importGroup(left) - importGroup(right)
    if (groupDelta !== 0) return groupDelta
    return compareNames(left, right)
  })
  const allNames = [...EXPORTED_PY_NAMES].sort(compareNames)
  const lines = [
    '"""Generated Python package surface for MixStudio ports schema v1."""',
    '',
    'from .schema_v1 import' + ' (',
  ]
  for (const name of importNames) lines.push(`    ${name},`)
  lines.push(')')
  lines.push('')
  lines.push('__all__ = [')
  for (const name of allNames) lines.push(`    ${JSON.stringify(name)},`)
  lines.push(']')
  lines.push('')
  lines.push(`__contract_sha256__ = ${JSON.stringify(defSha)}`)
  lines.push('')
  return lines.join('\n')
}

function main() {
  const check = process.argv.includes('--check')
  const raw = JSON.parse(readFileSync(definitionPath, 'utf8'))
  const def = expandDefinition(raw)
  validateDefinition(def)
  const defSha = sha256(canonicalJson(def))
  const tsTemplate = readFileSync(tsEnginePath, 'utf8')
  const pyTemplate = readFileSync(pyEnginePath, 'utf8')
  const outputs = [
    { path: tsOutPath, content: emitTs(def, defSha, tsTemplate) },
    { path: pyOutPath, content: emitPython(def, defSha, pyTemplate) },
    { path: pyInitPath, content: emitPythonInit(defSha) },
  ]
  const manifest = {
    schema: 'mixstudio-r3/ports-generation-manifest/v1',
    contractVersion: def.contractVersion,
    definition: 'mixstudio/packages/ports/contract/schema-v1.definition.json',
    definitionSha256: defSha,
    generator: 'mixstudio/packages/ports/scripts/generate-contracts.mjs',
    outputs: Object.fromEntries(
      outputs.map((item) => [
        item.path.slice(portsRoot.length + 1).split('\\').join('/'),
        sha256(item.content),
      ]),
    ),
  }
  const manifestContent = `${JSON.stringify(manifest, null, 2)}\n`

  if (check) {
    const mismatches = []
    for (const item of outputs) {
      if (!existsSync(item.path) || readFileSync(item.path, 'utf8') !== item.content) {
        mismatches.push(item.path.slice(portsRoot.length + 1).split('\\').join('/'))
      }
    }
    if (!existsSync(manifestPath) || readFileSync(manifestPath, 'utf8') !== manifestContent) {
      mismatches.push('contract/generation-manifest.json')
    }
    if (mismatches.length > 0) {
      console.error(
        JSON.stringify({
          status: 'FAIL',
          code: 'GENERATED_DRIFT',
          definitionSha256: defSha,
          mismatches,
        }),
      )
      process.exit(1)
    }
    console.log(
      JSON.stringify({
        status: 'PASS_UP_TO_DATE',
        definitionSha256: defSha,
        outputs: Object.keys(manifest.outputs),
      }),
    )
    return
  }

  for (const item of outputs) {
    mkdirSync(dirname(item.path), { recursive: true })
    writeFileSync(item.path, item.content, 'utf8')
  }
  mkdirSync(dirname(manifestPath), { recursive: true })
  writeFileSync(manifestPath, manifestContent, 'utf8')
  console.log(
    JSON.stringify({
      status: 'GENERATED',
      definitionSha256: defSha,
      outputs: Object.keys(manifest.outputs),
    }),
  )
}

main()
