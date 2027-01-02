import assert from 'node:assert/strict'
import { spawnSync } from 'node:child_process'
import { readFileSync } from 'node:fs'
import test from 'node:test'
import { fileURLToPath } from 'node:url'

test('committed evidence documents the locked de-data enum defect with exact SHA and adaptation', () => {
  const evidence = readFileSync(
    new URL('./evidence/de-data-enum-defect.md', import.meta.url),
    'utf8',
  )
  for (const needle of [
    '652f0e118288c279724df4b3f07f2af2b3fa4a23',
    'packages/data/task-view.mjs',
    'checkSchemaStructure',
    'check',
    'SHAPE',
    'assessTaskData',
    'CNY',
    'USD',
    'JPY',
    'invalidRefs',
    'TASK_LEARNING=MATERIAL_DEFECT_FOUND',
  ]) {
    assert.ok(evidence.includes(needle), `evidence missing ${needle}`)
  }
  assert.ok(evidence.includes('@kaicreator/de-data@0.1.0-alpha.12'))
  assert.ok(evidence.includes('cc743608adc8a7f53265c093f07a72b7434b93d99d7b6f2796a8a64920a30c20'))
})

test('locked de-data enum defect reproduces from the committed evidence script', () => {
  const script = fileURLToPath(new URL('./evidence/repro-de-data-enum.mjs', import.meta.url))
  const result = spawnSync(process.execPath, [script], {
    encoding: 'utf8',
    windowsHide: true,
  })
  assert.equal(result.status, 0, result.stderr)
  const payload = JSON.parse(result.stdout.trim()) as { defect?: string; code?: string }
  assert.equal(payload.defect, 'DE_TASK_VIEW_ENUM_CHECK_UNDEFINED')
  assert.equal(payload.code, 'SHAPE')
})
