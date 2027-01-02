import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import test from 'node:test'
import { fileURLToPath } from 'node:url'
import {
  MAX_ABS_NUMBER,
  MAX_BYTES,
  MAX_DEPTH,
  MAX_SAFE_INTEGER,
  canonicalJson,
  computeInputHash,
  computePlanDigest,
  parseContractJson,
  validateClip,
  validateCommand,
  validatePlan,
  validateProjectSpec,
  validateRawJson,
  validateSpan,
  validateTask,
} from '../../packages/ports/src/index.ts'
import type { Clip, Command, JsonValue, Plan } from '../../packages/ports/src/index.ts'

const root = fileURLToPath(new URL('../..', import.meta.url))
const fixturesDir = join(root, 'tests', 'A02', 'fixtures')
const definitionPath = join(root, 'packages', 'ports', 'contract', 'schema-v1.definition.json')
const readmePath = join(root, 'packages', 'ports', 'README.md')

interface AdFixture {
  plan: Plan
  project: { spec: unknown }
  commands: Array<{ command: Command }>
  events: Array<Record<string, unknown>>
}

const ad = JSON.parse(readFileSync(join(fixturesDir, 'ad-umbrella-12s.json'), 'utf8')) as AdFixture
const shot3 = ad.plan.clips.find((clip) => clip.id === 'clip-shot-3') as Clip
const confirmCommand = ad.commands.find((item) => item.command.type === 'Confirm')?.command
assert.ok(confirmCommand)
const UNSAFE_INT = Number.MAX_SAFE_INTEGER + 1

function nestedArray(depth: number): unknown {
  let value: unknown = 1
  for (let index = 0; index < depth; index += 1) value = [value]
  return value
}

function clipWithTotalDepth(totalDepth: number): Clip {
  return {
    ...shot3,
    transforms: { nested: nestedArray(totalDepth - 2) as JsonValue },
  }
}

function assertOk(verdict: { ok: boolean; errors?: unknown }): void {
  assert.equal(verdict.ok, true, JSON.stringify(verdict))
}

function assertFail(
  verdict: { ok: boolean; errors?: Array<{ code: string; path: string; detail: string }> },
  code?: string,
  path?: string,
  detail?: string,
): void {
  assert.equal(verdict.ok, false, `expected failure, got ${JSON.stringify(verdict)}`)
  if (verdict.ok) return
  const first = verdict.errors?.[0]
  assert.ok(first, 'expected error')
  if (code !== undefined) assert.equal(first.code, code, JSON.stringify(verdict))
  if (path !== undefined) assert.equal(first.path, path, JSON.stringify(verdict))
  if (detail !== undefined) assert.equal(first.detail, detail, JSON.stringify(verdict))
}

test('limits are declared in the single authority definition and exported consistently', () => {
  const definition = JSON.parse(readFileSync(definitionPath, 'utf8')) as {
    limits?: { maxDepth: number; maxBytes: number; maxAbsNumber: number }
    semantics?: Record<string, unknown>
  }
  assert.deepEqual(definition.limits, {
    maxDepth: 256,
    maxBytes: 1000000,
    maxAbsNumber: 9007199254740991,
  })
  assert.equal(MAX_DEPTH, definition.limits.maxDepth)
  assert.equal(MAX_BYTES, definition.limits.maxBytes)
  assert.equal(MAX_ABS_NUMBER, definition.limits.maxAbsNumber)
  assert.equal(MAX_SAFE_INTEGER, definition.limits.maxAbsNumber)
  const readme = readFileSync(readmePath, 'utf8')
  assert.match(readme, /Host raw JSON boundary/u)
  assert.match(readme, /parseContractJson/u)
  assert.match(readme, /parse_contract_json/u)
})

test('maxDepth 255/256 accepted and 257 rejected across raw, object and canonicalJson', () => {
  const raw255 = `${'['.repeat(255)}1${']'.repeat(255)}`
  const raw256 = `${'['.repeat(256)}1${']'.repeat(256)}`
  const raw257 = `${'['.repeat(257)}1${']'.repeat(257)}`
  assertOk(parseContractJson(raw255))
  assertOk(parseContractJson(raw256))
  assertFail(parseContractJson(raw257), 'INVALID_SCHEMA', '$', 'max-depth-exceeded')

  const raw5000 = `${'['.repeat(5000)}1${']'.repeat(5000)}`
  assertFail(parseContractJson(raw5000), 'INVALID_SCHEMA', '$', 'max-depth-exceeded')

  assert.ok(canonicalJson(nestedArray(256)))
  assert.throws(() => canonicalJson(nestedArray(257)), /MAX_DEPTH_EXCEEDED/u)
  assert.throws(() => canonicalJson(nestedArray(5000)), /MAX_DEPTH_EXCEEDED/u)

  const clip256 = clipWithTotalDepth(256)
  const clip257 = clipWithTotalDepth(257)
  assertOk(validateClip(clip256))
  assertOk(validateClip(JSON.stringify(clip256)))
  assertFail(validateClip(clip257), 'INVALID_SCHEMA', '$', 'max-depth-exceeded')
  assertFail(
    validateClip(JSON.stringify(clip257)),
    'INVALID_SCHEMA',
    '$',
    'max-depth-exceeded',
  )
  assert.ok(canonicalJson(clip256))
  assert.throws(() => canonicalJson(clip257), /MAX_DEPTH_EXCEEDED/u)
  assertFail(
    validateClip({ ...shot3, transforms: { nested: nestedArray(5000) as JsonValue } }),
    'INVALID_SCHEMA',
    '$',
    'max-depth-exceeded',
  )
})

test('maxBytes 1_000_000 accepted and 1_000_001 rejected across raw, object and canonicalJson', () => {
  const exact = 1_000_000
  const rawExact = `{"a":"${'x'.repeat(exact - 8)}"}`
  const rawOver = `{"a":"${'x'.repeat(exact - 7)}"}`
  assert.equal(Buffer.byteLength(rawExact, 'utf8'), exact)
  assert.equal(Buffer.byteLength(rawOver, 'utf8'), exact + 1)
  assertOk(parseContractJson(rawExact))
  assertFail(parseContractJson(rawOver), 'INVALID_SCHEMA', '$', 'max-bytes-exceeded')

  const rawUniExact = `{"a":"${'中'.repeat(333330)}xx"}`
  const rawUniOver = `{"a":"${'中'.repeat(333331)}"}`
  assert.equal(Buffer.byteLength(rawUniExact, 'utf8'), exact)
  assert.equal(Buffer.byteLength(rawUniOver, 'utf8'), exact + 1)
  assertOk(parseContractJson(rawUniExact))
  assertFail(parseContractJson(rawUniOver), 'INVALID_SCHEMA', '$', 'max-bytes-exceeded')
  const emojiExact = { a: `${'😀'.repeat(249998)}` }
  const emojiOver = { a: `${'😀'.repeat(249997)}xxxxx` }
  assert.equal(Buffer.byteLength(canonicalJson(emojiExact), 'utf8'), exact)
  assert.throws(() => canonicalJson(emojiOver), /MAX_BYTES_EXCEEDED/u)

  const objExact = canonicalJson({ a: 'x'.repeat(exact - 8) })
  assert.equal(Buffer.byteLength(objExact, 'utf8'), exact)
  assert.throws(
    () => canonicalJson({ a: 'x'.repeat(exact - 7) }),
    /MAX_BYTES_EXCEEDED/u,
  )

  const base = { ...shot3, transforms: { pad: '' } }
  const baseBytes = Buffer.byteLength(JSON.stringify(base), 'utf8')
  const clipExact = {
    ...shot3,
    transforms: { pad: 'x'.repeat(exact - baseBytes) },
  }
  const clipOver = {
    ...shot3,
    transforms: { pad: 'x'.repeat(exact + 1 - baseBytes) },
  }
  assert.equal(Buffer.byteLength(JSON.stringify(clipExact), 'utf8'), exact)
  assert.ok(validateClip(clipExact))
  assert.ok(validateClip(JSON.stringify(clipExact)))
  assertFail(validateClip(clipOver), 'INVALID_SCHEMA', '$', 'max-bytes-exceeded')
  assertFail(
    validateClip(JSON.stringify(clipOver)),
    'INVALID_SCHEMA',
    '$',
    'max-bytes-exceeded',
  )
  assert.equal(Buffer.byteLength(canonicalJson(clipExact), 'utf8'), exact)
  assert.throws(() => canonicalJson(clipOver), /MAX_BYTES_EXCEEDED/u)
})

test('cyclic in-memory values fail closed without RangeError or RecursionError', () => {
  const cyclic: Record<string, unknown> = { a: 1 }
  cyclic.self = cyclic
  assertFail(
    validateClip({ ...shot3, transforms: cyclic as never }),
    'INVALID_SCHEMA',
    '$',
    'cyclic-value',
  )
  assert.throws(() => canonicalJson(cyclic), /CYCLIC_VALUE/u)
})

test('canonical JSON strings follow JS JSON.stringify UTF-16 semantics', () => {
  assert.equal(canonicalJson('\ud800'), '"\\ud800"')
  assert.equal(canonicalJson('\udfff'), '"\\udfff"')
  assert.equal(canonicalJson('\ud83d\ude00'), '"😀"')
  assert.equal(canonicalJson('😀'), '"😀"')
  assert.equal(canonicalJson('中文'), '"中文"')
  assert.equal(canonicalJson('\b\f\n\r\t\u0001'), '"\\b\\f\\n\\r\\t\\u0001"')
  assert.equal(canonicalJson({ '😀': '中' }), '{"😀":"中"}')
  assert.equal(canonicalJson({ 中: 2, '\ud800': 1, '😀': 3 }), '{"中":2,"\\ud800":1,"😀":3}')
  assert.equal(canonicalJson({ a: '\ud800' }), '{"a":"\\ud800"}')
  const withLone = { ...shot3, transforms: { label: 'a\ud800b😀中' } }
  assertOk(validateClip(withLone))
  assert.equal(typeof computePlanDigest({ ...ad.plan, clips: [withLone] }), 'string')
  assert.equal(
    canonicalJson(parseContractJson('{"a":"\\ud800"}').ok ? '\ud800' : ''),
    '"\\ud800"',
  )
})

test('transforms allow finite floats with canonical decimal hashes; tick fields still reject raw floats', () => {
  const floatClip: Clip = {
    ...shot3,
    transforms: {
      opacity: 0.5,
      gain: 1.0,
      fade: 1e-7,
      mix: 1.5e2,
      neg: -0.5,
      nz: -0.0,
      nested: [0.1, 1e-6, 1.2e-7],
    },
  }
  assertOk(validateClip(floatClip))
  const rawTransforms =
    '{"opacity":0.5,"gain":1.0,"fade":1e-7,"mix":1.5e2,"neg":-0.5,"nz":-0.0,"nested":[0.1,1e-6,1.2e-7]}'
  const rawFloatClip = JSON.stringify(shot3).replace(
    /"transforms":\{[^}]*\}/u,
    `"transforms":${rawTransforms}`,
  )
  assert.notEqual(rawFloatClip, JSON.stringify(shot3))
  assertOk(validateClip(rawFloatClip))
  assertOk(validateRawJson('Clip', rawFloatClip))
  const parsedRaw = parseContractJson(rawFloatClip)
  assert.equal(parsedRaw.ok, true, JSON.stringify(parsedRaw))
  if (parsedRaw.ok) {
    assert.equal(canonicalJson(parsedRaw.value), canonicalJson(floatClip))
    assert.equal(computePlanDigest(parsedRaw.value), computePlanDigest(floatClip))
  }
  assertOk(parseContractJson('{"a":150.0}'))
  assertOk(parseContractJson('{"a":1.5e2}'))
  assertOk(parseContractJson('{"a":1e-7}'))
  assertOk(parseContractJson('{"a":0.0}'))
  assertOk(parseContractJson('{"a":-0.0}'))
  assertFail(parseContractJson('{"a":1e16}'), 'INVALID_SCHEMA', '$.a', 'not-safe-integer')
  assertFail(parseContractJson('{"a":1e-400}'), 'INVALID_SCHEMA', '$.a', 'not-safe-integer')
  assertFail(parseContractJson('{"a":9007199254740993}'), 'INVALID_SCHEMA', '$.a', 'not-safe-integer')

  assert.equal(canonicalJson(0.5), '0.5')
  assert.equal(canonicalJson(1.0), '1')
  assert.equal(canonicalJson(1e-7), '1e-7')
  assert.equal(canonicalJson(1.5e2), '150')
  assert.equal(canonicalJson(-0.0), '0')
  assert.equal(canonicalJson(-0.5), '-0.5')
  assert.equal(canonicalJson(0.1), '0.1')
  assert.equal(canonicalJson(1e-6), '0.000001')
  assert.equal(canonicalJson(1.2e-7), '1.2e-7')
  assert.equal(canonicalJson(9007199254740991.0), '9007199254740991')
  assert.throws(() => canonicalJson(1e16), /CANONICAL_NON_SAFE_NUMBER/u)
  assert.throws(() => canonicalJson(Number.NaN), /CANONICAL_NON_SAFE_NUMBER/u)
  assert.throws(() => canonicalJson(Number.POSITIVE_INFINITY), /CANONICAL_NON_SAFE_NUMBER/u)
  assert.throws(() => canonicalJson({ n: UNSAFE_INT }), /CANONICAL_NON_SAFE_NUMBER/u)

  assertFail(validateClip({ ...shot3, transforms: { n: Number.NaN } }), 'INVALID_SCHEMA', '$.transforms.n', 'not-safe-integer')
  assertFail(
    validateClip({ ...shot3, transforms: { n: Number.POSITIVE_INFINITY } }),
    'INVALID_SCHEMA',
    '$.transforms.n',
    'not-safe-integer',
  )
  assertFail(
    validateClip({ ...shot3, transforms: { n: 1e16 } }),
    'INVALID_SCHEMA',
    '$.transforms.n',
    'not-safe-integer',
  )
  assertFail(
    validateClip({ ...shot3, transforms: { n: UNSAFE_INT } }),
    'INVALID_SCHEMA',
    '$.transforms.n',
    'not-safe-integer',
  )

  // Tick/revision/sampleRate fields remain strict safe-integer raw tokens only.
  assertFail(validateSpan('{"start":150.0,"end":225}'), 'INVALID_SCHEMA', '$.start', 'not-safe-integer')
  assertFail(validateTask('{"id":"t","definitionId":"d","version":"1","planRev":1.0,"dependsOn":[],"targets":[],"capabilityId":"c","inputs":[],"checks":[],"effect":"local"}'), 'INVALID_SCHEMA', '$.planRev', 'not-safe-integer')
  assertFail(validateCommand(JSON.stringify(confirmCommand).replace('"expectedRev":6', '"expectedRev":6.0')), 'INVALID_SCHEMA', '$.expectedRev', 'not-safe-integer')
  assertFail(validateProjectSpec(JSON.stringify(ad.project.spec).replace('"sampleRate":48000', '"sampleRate":48000.0')), 'INVALID_SCHEMA', '$.sampleRate', 'not-safe-integer')
  assertFail(validatePlan(JSON.stringify(ad.plan).replace('"sourceIn":0', '"sourceIn":0.0')), 'INVALID_SCHEMA', '$.clips[0].sourceIn', 'not-safe-integer')
  const planCommand = ad.commands.find((item) => item.command.type === 'Plan')?.command
  assert.ok(planCommand)
  const floatCommand = {
    ...planCommand,
    payload: {
      plan: {
        ...ad.plan,
        clips: ad.plan.clips.map((clip) =>
          clip.id === shot3.id ? { ...clip, transforms: { opacity: 0.5 } } : clip,
        ),
      },
    },
  } as Command
  assertOk(validateCommand(floatCommand))
  assert.equal(typeof computeInputHash(floatCommand), 'string')
})
