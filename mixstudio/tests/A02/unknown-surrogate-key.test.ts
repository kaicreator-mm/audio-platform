import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import test from 'node:test'
import { fileURLToPath } from 'node:url'
import {
  validateCommandSubmission,
  validateRawJson,
  validateSpan,
} from '../../packages/ports/src/index.ts'
import type { Command, CommandContext } from '../../packages/ports/src/index.ts'

const root = fileURLToPath(new URL('../..', import.meta.url))
const fixturesDir = join(root, 'tests', 'A02', 'fixtures')
const ad = JSON.parse(readFileSync(join(fixturesDir, 'ad-umbrella-12s.json'), 'utf8')) as {
  commands: Array<{ command: Command; context: CommandContext }>
}
const confirmItem = ad.commands.find((item) => item.command.type === 'Confirm')
assert.ok(confirmItem)

const LONE = '\ud800'
const LONE_PATH = '$["\\ud800"]'

function assertUnknownField(
  verdict: { ok: boolean; errors?: Array<{ code: string; path: string; detail: string }> },
  path: string,
): void {
  assert.equal(verdict.ok, false, JSON.stringify(verdict))
  if (verdict.ok) return
  const first = verdict.errors?.[0]
  assert.ok(first)
  assert.equal(first.code, 'INVALID_SCHEMA', JSON.stringify(verdict))
  assert.equal(first.path, path, JSON.stringify(verdict))
  assert.equal(first.detail, 'unknown-field', JSON.stringify(verdict))
}

test('object validation reports unknown lone-surrogate keys as unknown-field', () => {
  assertUnknownField(validateSpan({ start: 0, end: 1, [LONE]: 1 }), LONE_PATH)
  assertUnknownField(validateSpan({ start: 0, end: 1, [LONE]: 1, a: 2 }), '$.a')
})

test('raw JSON validation reports unknown lone-surrogate keys as unknown-field', () => {
  const raw = '{"start":0,"end":1,"\\ud800":1}'
  assertUnknownField(validateSpan(raw), LONE_PATH)
  assertUnknownField(validateRawJson('Span', raw), LONE_PATH)
})

test('command submission reports unknown lone-surrogate keys in command and context', () => {
  const commandRaw =
    JSON.stringify(confirmItem.command).slice(0, -1) + ',"\\ud800":1}'
  assertUnknownField(
    validateCommandSubmission({ ...confirmItem.command, [LONE]: 1 }, confirmItem.context),
    LONE_PATH,
  )
  assertUnknownField(validateCommandSubmission(commandRaw, confirmItem.context), LONE_PATH)
  assertUnknownField(
    validateCommandSubmission(confirmItem.command, { ...confirmItem.context, [LONE]: 1 }),
    `$.context${LONE_PATH.slice(1)}`,
  )
})
