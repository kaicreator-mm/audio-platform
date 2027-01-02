import assert from 'node:assert/strict'
import { spawnSync } from 'node:child_process'
import { createHash } from 'node:crypto'
import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import test from 'node:test'
import { fileURLToPath } from 'node:url'

const root = fileURLToPath(new URL('../..', import.meta.url))
const ports = join(root, 'packages', 'ports')
const generator = join(ports, 'scripts', 'generate-contracts.mjs')
const definitionPath = join(ports, 'contract', 'schema-v1.definition.json')
const manifestPath = join(ports, 'contract', 'generation-manifest.json')
const tsPath = join(ports, 'src', 'index.ts')
const pyPath = join(ports, 'python', 'src', 'mixstudio_ports', 'schema_v1.py')

const sha256 = (text: string): string => createHash('sha256').update(text, 'utf8').digest('hex')

test('generated TS and Python counterparts are up to date with the single authority definition', () => {
  const result = spawnSync(process.execPath, [generator, '--check'], {
    cwd: root,
    encoding: 'utf8',
    timeout: 30_000,
    windowsHide: true,
  })
  assert.equal(result.error, undefined, String(result.error))
  assert.equal(result.status, 0, result.stderr || result.stdout)
  const summary = JSON.parse(result.stdout) as {
    status: string
    definitionSha256: string
    outputs: string[]
  }
  assert.equal(summary.status, 'PASS_UP_TO_DATE')
  assert.match(summary.definitionSha256, /^[a-f0-9]{64}$/u)
  assert.deepEqual(summary.outputs, [
    'src/index.ts',
    'python/src/mixstudio_ports/schema_v1.py',
    'python/src/mixstudio_ports/__init__.py',
  ])

  const manifest = JSON.parse(readFileSync(manifestPath, 'utf8')) as {
    schema: string
    contractVersion: string
    definition: string
    definitionSha256: string
    generator: string
    outputs: Record<string, string>
  }
  assert.equal(manifest.schema, 'mixstudio-r3/ports-generation-manifest/v1')
  assert.equal(manifest.contractVersion, '1')
  assert.equal(manifest.definitionSha256, summary.definitionSha256)
  assert.equal(manifest.definition, 'mixstudio/packages/ports/contract/schema-v1.definition.json')
  for (const [relative, expected] of Object.entries(manifest.outputs)) {
    const actual = sha256(readFileSync(join(ports, ...relative.split('/')), 'utf8'))
    assert.equal(actual, expected, relative)
  }

  const ts = readFileSync(tsPath, 'utf8')
  const py = readFileSync(pyPath, 'utf8')
  assert.match(ts, /GENERATED FILE - DO NOT EDIT/u)
  assert.match(py, /GENERATED FILE - DO NOT EDIT/u)
  assert.ok(ts.includes(`DEFINITION_SHA256 = ${JSON.stringify(summary.definitionSha256)} as const`))
  assert.ok(py.includes(`DEFINITION_SHA256 = ${JSON.stringify(summary.definitionSha256)}`))
})

test('single authority definition freezes L3 schema v1 discriminants and semantics', () => {
  const definition = JSON.parse(readFileSync(definitionPath, 'utf8')) as {
    schema: string
    contractVersion: string
    authority: string
    enums: { commandType: string[]; errorCode: string[] }
    errors: Record<string, number>
    commands: Record<string, { payload: string; event: string; requiresPlanDigest: boolean }>
    types: Record<string, unknown>
    limits: { maxDepth: number; maxBytes: number; maxAbsNumber: number }
    semantics: {
      planRequiringPlanDigest: string[]
      spanIntervals: string
      timestampTicks: string
      jsonNumbers: string
      rawJsonNumbers: string
      canonicalNumbers: string
      eventContractMismatchStatus: number
    }
  }
  assert.equal(definition.schema, 'mixstudio-r3/ports-contract-definition/v1')
  assert.equal(definition.contractVersion, '1')
  assert.equal(definition.authority, 'docs/implementation/mixstudio-r3/L3.md#2-工程契约-v1')
  assert.deepEqual(definition.enums.commandType, [
    'EditClip',
    'SetFact',
    'Plan',
    'RevisePlan',
    'Confirm',
    'Cancel',
    'Retry',
    'Accept',
    'Reject',
    'Undo',
    'Redo',
    'Export',
  ])
  assert.deepEqual(Object.keys(definition.commands), definition.enums.commandType)
  for (const coreType of ['Span', 'Ref', 'Clip', 'Link', 'Task']) {
    assert.ok(coreType in definition.types, coreType)
  }
  const generatedTs = readFileSync(tsPath, 'utf8')
  const generatedPy = readFileSync(pyPath, 'utf8')
  for (const generatedType of ['Command', 'ProjectEvent', 'IpcRequest', 'IpcResponse', 'SseFrame', 'Proposal']) {
    assert.ok(generatedTs.includes(`export type ${generatedType} = `), generatedType)
  }
  for (const validator of [
    'validate_command',
    'validate_event',
    'validate_ipc_request',
    'validate_ipc_response',
    'validate_sse_frame',
    'validate_proposal',
    'parse_contract_json',
    'validate_raw_json',
  ]) {
    assert.ok(generatedPy.includes(`def ${validator}(`), validator)
  }
  assert.ok(generatedTs.includes('export const MAX_DEPTH = 256 as const'))
  assert.ok(generatedTs.includes('export const MAX_BYTES = 1000000 as const'))
  assert.ok(generatedTs.includes('export const MAX_ABS_NUMBER = 9007199254740991 as const'))
  assert.ok(generatedPy.includes('MAX_DEPTH = 256'))
  assert.ok(generatedPy.includes('MAX_BYTES = 1000000'))
  assert.ok(generatedPy.includes('MAX_ABS_NUMBER = 9007199254740991'))
  assert.ok(generatedTs.includes('export function parseContractJson('))
  assert.ok(generatedTs.includes('export function validateRawJson('))
  assert.equal(new Set(Object.values(definition.commands).map((entry) => entry.event)).size, 12)
  assert.deepEqual(definition.semantics.planRequiringPlanDigest, [
    'RevisePlan',
    'Confirm',
    'Accept',
    'Export',
  ])
  assert.equal(definition.semantics.spanIntervals, '[start,end)')
  assert.equal(definition.semantics.timestampTicks, 'safe-integer')
  assert.equal(definition.semantics.jsonNumbers, 'safe-integer-or-finite-decimal')
  assert.equal(definition.semantics.rawJsonNumbers, 'strict-decimal-token-kind')
  assert.equal(definition.semantics.canonicalNumbers, 'language-independent-decimal')
  assert.equal(definition.semantics.eventContractMismatchStatus, 422)
  assert.deepEqual(definition.limits, {
    maxDepth: 256,
    maxBytes: 1000000,
    maxAbsNumber: 9007199254740991,
  })
  assert.ok(definition.enums.errorCode.includes('EVENT_CONTRACT_MISMATCH'))
  assert.equal(definition.errors.EVENT_CONTRACT_MISMATCH, 422)
  assert.deepEqual(Object.keys(definition.errors).sort(), [...definition.enums.errorCode].sort())
  for (const [code, status] of Object.entries(definition.errors)) {
    assert.equal(Number.isInteger(status), true, code)
    assert.equal(status >= 400 && status <= 599, true, code)
  }
})
