/** Run the tests owned by one task id. A task without tests fails closed. */
import { spawnSync } from 'node:child_process'
import { existsSync, readdirSync } from 'node:fs'
import { dirname, join, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

const root = resolve(dirname(fileURLToPath(import.meta.url)), '..', '..')
const taskId = process.argv[2]
if (!taskId || !/^[A-Z][A-Z0-9_]*$/u.test(taskId)) {
  console.error('USAGE: npm run test:task -- <ID> (for example A01)')
  process.exit(2)
}
const taskDir = join(root, 'tests', taskId)
const files = existsSync(taskDir)
  ? readdirSync(taskDir)
      .filter((name) => /\.test\.(?:mjs|ts)$/u.test(name))
      .sort()
      .map((name) => join(taskDir, name))
  : []
if (files.length === 0) {
  console.error(`NO_TESTS_FOR_TASK ${taskId} (expected ${taskDir}/*.test.mjs or *.test.ts)`)
  process.exit(1)
}
const result = spawnSync(process.execPath, ['--test', ...files], {
  cwd: root,
  stdio: 'inherit',
  windowsHide: true,
})
if (result.error) {
  console.error(`TEST_TASK_SPAWN_FAILED ${String(result.error)}`)
  process.exit(1)
}
process.exit(result.status ?? 1)
