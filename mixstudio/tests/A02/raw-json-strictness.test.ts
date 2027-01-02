import assert from 'node:assert/strict'
import { createHash } from 'node:crypto'
import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import test from 'node:test'
import { fileURLToPath } from 'node:url'
import {
  ERROR_STATUS,
  canonicalJson,
  computeInputHash,
  computePlanDigest,
  parseContractJson,
  validateClip,
  validateCommand,
  validateEventForCommand,
  validateIpcResponse,
  validatePlan,
  validateProjectSpec,
  validateRawJson,
  validateSpan,
  validateTask,
} from '../../packages/ports/src/index.ts'
import type { Clip, Command, Plan } from '../../packages/ports/src/index.ts'

const root = fileURLToPath(new URL('../..', import.meta.url))
const fixturesDir = join(root, 'tests', 'A02', 'fixtures')
const UNSAFE_INT = Number.MAX_SAFE_INTEGER + 1

interface AdFixture {
  plan: Plan
  project: { spec: unknown }
  commands: Array<{
    name: string
    command: Command
    context: Record<string, unknown>
  }>
  events: Array<Record<string, unknown>>
}

const ad = JSON.parse(readFileSync(join(fixturesDir, 'ad-umbrella-12s.json'), 'utf8')) as AdFixture
const shot3 = ad.plan.clips.find((clip) => clip.id === 'clip-shot-3') as Clip
const confirmItem = ad.commands.find((item) => item.command.type === 'Confirm')
assert.ok(confirmItem)
const confirmEvent = ad.events.find((event) => event.commandId === confirmItem.command.id)
assert.ok(confirmEvent)
const sha256 = (value: string): string => createHash('sha256').update(value).digest('hex')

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

test('raw JSON text rejects float tick tokens (150.0 / 225.0) in both-span representation', () => {
  assertFail(
    validateSpan('{"start":150.0,"end":225}'),
    'INVALID_SCHEMA',
    '$.start',
    'not-safe-integer',
  )
  assertFail(
    validateSpan('{"start":0,"end":225.0}'),
    'INVALID_SCHEMA',
    '$.end',
    'not-safe-integer',
  )
  assertFail(
    validateSpan('{"start":1.5e2,"end":225}'),
    'INVALID_SCHEMA',
    '$.start',
    'not-safe-integer',
  )
  assertFail(
    validateSpan('{"start":0,"end":9007199254740993}'),
    'INVALID_SCHEMA',
    '$.end',
    'not-safe-integer',
  )
  assertOk(validateSpan('{"start":288000,"end":432000}'))
})

test('raw JSON text rejects float ticks in Clip, Task, Command, ProjectSpec and Plan', () => {
  const clipRaw = JSON.stringify(shot3).replace('"sourceIn":0', '"sourceIn":0.0')
  assert.notEqual(clipRaw, JSON.stringify(shot3))
  assertFail(validateClip(clipRaw), 'INVALID_SCHEMA', '$.sourceIn', 'not-safe-integer')

  const taskRaw = JSON.stringify(ad.plan.tasks[0]).replace('"planRev":1', '"planRev":1.0')
  assert.notEqual(taskRaw, JSON.stringify(ad.plan.tasks[0]))
  assertFail(validateTask(taskRaw), 'INVALID_SCHEMA', '$.planRev', 'not-safe-integer')

  const commandRaw = JSON.stringify(confirmItem.command).replace('"expectedRev":6', '"expectedRev":6.0')
  assert.notEqual(commandRaw, JSON.stringify(confirmItem.command))
  assertFail(validateCommand(commandRaw), 'INVALID_SCHEMA', '$.expectedRev', 'not-safe-integer')

  const specRaw = JSON.stringify(ad.project.spec).replace('"sampleRate":48000', '"sampleRate":48000.0')
  assert.notEqual(specRaw, JSON.stringify(ad.project.spec))
  assertFail(validateProjectSpec(specRaw), 'INVALID_SCHEMA', '$.sampleRate', 'not-safe-integer')

  const planRaw = JSON.stringify(ad.plan).replace('"sourceIn":0', '"sourceIn":0.0')
  assert.notEqual(planRaw, JSON.stringify(ad.plan))
  assertFail(validatePlan(planRaw), 'INVALID_SCHEMA', '$.clips[0].sourceIn', 'not-safe-integer')
})

test('free-form JSON (transforms) rejects unsafe numbers and allows finite floats', () => {
  assertFail(
    validateClip({ ...shot3, transforms: { opacity: UNSAFE_INT } }),
    'INVALID_SCHEMA',
    '$.transforms.opacity',
    'not-safe-integer',
  )
  assertOk(validateClip({ ...shot3, transforms: { opacity: 0.5 } }))
  assertOk(validateClip({ ...shot3, transforms: { opacity: 1.0, fade: 1e-7, mix: 1.5e2 } }))
  assertFail(
    validateClip({ ...shot3, transforms: { opacity: 1e16 } }),
    'INVALID_SCHEMA',
    '$.transforms.opacity',
    'not-safe-integer',
  )
  assertFail(
    validateClip({ ...shot3, transforms: { opacity: Number.NaN } }),
    'INVALID_SCHEMA',
    '$.transforms.opacity',
    'not-safe-integer',
  )
  assertFail(
    validateClip({ ...shot3, transforms: { nested: { values: [1, UNSAFE_INT] } } }),
    'INVALID_SCHEMA',
    '$.transforms.nested.values[1]',
    'not-safe-integer',
  )
  assertOk(validateClip({ ...shot3, transforms: { opacity: 1, gainDb: -6 } }))

  const badClip = { ...shot3, transforms: { nested: { values: [1, UNSAFE_INT] } } }
  assertFail(
    validatePlan({ ...ad.plan, clips: ad.plan.clips.map((clip) => (clip.id === shot3.id ? badClip : clip)) }),
    'INVALID_SCHEMA',
    '$.clips[2].transforms.nested.values[1]',
    'not-safe-integer',
  )

  const rawWithUnsafe = JSON.stringify(shot3).replace(
    '"transforms":{',
    '"transforms":{"gain":9007199254740993,',
  )
  assert.notEqual(rawWithUnsafe, JSON.stringify(shot3))
  assertFail(
    validateClip(rawWithUnsafe),
    'INVALID_SCHEMA',
    '$.transforms.gain',
    'not-safe-integer',
  )

  const rawWithFloat = JSON.stringify(shot3).replace(
    '"transforms":{',
    '"transforms":{"opacity":0.5,"gain":1.0,"fade":1e-7,"mix":1.5e2,',
  )
  assertOk(validateClip(rawWithFloat))
  assertFail(
    validateClip(JSON.stringify(shot3).replace('"transforms":{', '"transforms":{"opacity":1e16,')),
    'INVALID_SCHEMA',
    '$.transforms.opacity',
    'not-safe-integer',
  )
})

test('canonical JSON hashing normalizes finite floats and rejects unsafe numbers', () => {
  assert.equal(canonicalJson({ n: 0.5 }), '{"n":0.5}')
  assert.equal(canonicalJson({ n: 1.0 }), '{"n":1}')
  assert.equal(canonicalJson({ n: 1e-7 }), '{"n":1e-7}')
  assert.equal(canonicalJson({ n: 1.5e2 }), '{"n":150}')
  assert.throws(() => canonicalJson({ n: UNSAFE_INT }))
  assert.throws(() => canonicalJson({ n: 9007199254740992 }))
  assert.throws(() => canonicalJson({ n: 1e16 }))
  assert.throws(() => canonicalJson({ n: Number.NaN }))
  assert.throws(() => canonicalJson({ n: Number.POSITIVE_INFINITY }))
  assert.throws(() =>
    computePlanDigest({
      ...ad.plan,
      clips: ad.plan.clips.map((clip) =>
        clip.id === shot3.id ? { ...clip, transforms: { opacity: UNSAFE_INT } } : clip,
      ),
    }),
  )
  assert.throws(() =>
    computeInputHash({
      ...confirmItem.command,
      payload: {
        plan: {
          ...ad.plan,
          clips: ad.plan.clips.map((clip) =>
            clip.id === shot3.id ? { ...clip, transforms: { opacity: UNSAFE_INT } } : clip,
          ),
        },
      },
    } as Command),
  )
})

test('EVENT_CONTRACT_MISMATCH has a strict 422 error mapping and IPC response contract', () => {
  assert.equal(ERROR_STATUS.EVENT_CONTRACT_MISMATCH, 422)
  const mismatch = validateEventForCommand(confirmItem.command, {
    ...confirmEvent,
    inputHash: sha256('wrong'),
  })
  assertFail(mismatch, 'EVENT_CONTRACT_MISMATCH', '$.inputHash', 'input-hash-mismatch')
  if (!mismatch.ok) {
    const firstError = mismatch.errors[0]
    assert.ok(firstError)
    assert.equal(ERROR_STATUS[firstError.code], 422)
  }

  const errorResponse = {
    schemaVersion: '1',
    status: 'error',
    op: 'SubmitCommand',
    error: {
      code: 'EVENT_CONTRACT_MISMATCH',
      status: 422,
      message: 'event does not match command',
      object: confirmItem.command.id,
      recovery: 'rebuild the event from the submitted command and replay',
    },
  }
  assertOk(validateIpcResponse(errorResponse))
  assertFail(
    validateIpcResponse({
      ...errorResponse,
      error: { ...errorResponse.error, status: 409 },
    }),
    'INVALID_SCHEMA',
    '$.error.status',
    'status-mismatch',
  )
  assertOk(
    validateIpcResponse({
      ...errorResponse,
      error: { ...errorResponse.error, code: 'UNKNOWN_CAPABILITY', status: 422 },
    }),
  )
})

test('parseContractJson and validateRawJson enforce strict rational raw JSON numbers', () => {
  const parsed = parseContractJson('{"a":1,"b":[-6,0,9007199254740991],"c":"x"}')
  assert.equal(parsed.ok, true)
  if (parsed.ok) {
    assert.deepEqual(parsed.value, { a: 1, b: [-6, 0, 9007199254740991], c: 'x' })
  }
  assert.deepEqual(parseContractJson('"150.0"'), { ok: true, value: '150.0' })
  assert.deepEqual(parseContractJson('-0'), { ok: true, value: 0 })
  const parsedFloat = parseContractJson('{"a":150.0}')
  assert.equal(parsedFloat.ok, true)
  if (parsedFloat.ok) assert.equal(canonicalJson(parsedFloat.value), '{"a":150}')
  const parsedExp = parseContractJson('{"a":1e2}')
  assert.equal(parsedExp.ok, true)
  if (parsedExp.ok) assert.equal(canonicalJson(parsedExp.value), '{"a":100}')
  const parsedNestedFloat = parseContractJson('{"a":{"b":[1,2.0]}}')
  assert.equal(parsedNestedFloat.ok, true)
  if (parsedNestedFloat.ok) assert.equal(canonicalJson(parsedNestedFloat.value), '{"a":{"b":[1,2]}}')
  assertFail(
    parseContractJson('{"a":9007199254740993}'),
    'INVALID_SCHEMA',
    '$.a',
    'not-safe-integer',
  )
  assertFail(
    parseContractJson('{"a":9007199254740992}'),
    'INVALID_SCHEMA',
    '$.a',
    'not-safe-integer',
  )
  assertFail(parseContractJson('{"a":1e16}'), 'INVALID_SCHEMA', '$.a', 'not-safe-integer')
  assertFail(parseContractJson('{"a":1e-400}'), 'INVALID_SCHEMA', '$.a', 'not-safe-integer')
  assertFail(parseContractJson('{"a":01}'), 'INVALID_SCHEMA', '$', 'invalid-json')
  assertFail(parseContractJson('{"a":1,}'), 'INVALID_SCHEMA', '$', 'invalid-json')
  assertFail(parseContractJson('{"a":1} trailing'), 'INVALID_SCHEMA', '$', 'invalid-json')
  assertFail(parseContractJson(''), 'INVALID_SCHEMA', '$', 'invalid-json')
  assertFail(parseContractJson(150), 'INVALID_SCHEMA', '$', 'expected-string')

  assertOk(validateRawJson('Span', '{"start":0,"end":1}'))
  assertFail(
    validateRawJson('Span', '{"start":150.0,"end":225}'),
    'INVALID_SCHEMA',
    '$.start',
    'not-safe-integer',
  )
  assertFail(
    validateRawJson('NoSuchType', '{"start":0,"end":1}'),
    'INVALID_SCHEMA',
    '$',
    'unknown-type',
  )
  assertFail(validateRawJson('Span', 150), 'INVALID_SCHEMA', '$', 'expected-string')

  for (const name of ['ad-umbrella-12s.json', 'audio-only-17s.json', 'media-adaptation.json']) {
    const rawText = readFileSync(join(fixturesDir, name), 'utf8')
    assert.equal(parseContractJson(rawText).ok, true, name)
  }
  assertOk(validateRawJson('Plan', JSON.stringify(ad.plan)))
})
