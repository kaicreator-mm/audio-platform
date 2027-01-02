import assert from 'node:assert/strict'
import { mkdirSync, symlinkSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'
import test from 'node:test'
import { createProjectIo } from '../../packages/io/src/index.ts'
import { expectIoError, venvPython, withProjectContext, workerEntry } from './support.ts'

test('de-file controlled stat, list and read serve a bound project', async () => {
  await withProjectContext('file', async ({ io, projectRoot, projectId }) => {
    const payload = Uint8Array.from([0, 1, 2, 250, 255])
    mkdirSync(join(projectRoot, 'media', 'nested'), { recursive: true })
    writeFileSync(join(projectRoot, 'media', 'tone.bin'), payload)
    writeFileSync(join(projectRoot, 'media', 'nested', 'inner.txt'), 'inner')

    const fileStat = await io.stat(projectId, 'media/tone.bin')
    assert.deepEqual(fileStat, { name: 'tone.bin', type: 'file', size: payload.byteLength })
    assert.equal(await io.stat(projectId, 'media/missing.bin'), null)

    const dirStat = await io.stat(projectId, 'media')
    assert.equal(dirStat?.type, 'dir')
    assert.equal(dirStat?.name, 'media')
    assert.equal(dirStat?.size, null)

    const mediaEntries = await io.list(projectId, 'media')
    assert.deepEqual(
      mediaEntries.map((entry) => entry.name).sort(),
      ['nested', 'tone.bin'],
    )
    const rootEntries = await io.list(projectId)
    assert.deepEqual(
      rootEntries.map((entry) => entry.name),
      ['media'],
    )
    assert.deepEqual(await io.list(projectId, 'media/nested'), [
      { name: 'inner.txt', type: 'file', size: 5 },
    ])

    const bytes = await io.read(projectId, 'media/tone.bin')
    assert.deepEqual([...bytes], [...payload])
    await expectIoError(() => io.read(projectId, 'media/missing.bin'), 'NOT_FOUND')
    await expectIoError(() => io.read(projectId, 'media'), 'NOT_FILE')
    await expectIoError(() => io.read(projectId, 'media/tone.bin/child'), 'NOT_DIRECTORY')
  })
})

test('project binding and path boundaries fail closed', async () => {
  await withProjectContext('boundary', async ({ io, projectsRoot, projectRoot, projectId }) => {
    await expectIoError(() => io.stat('unknown-project', 'media/tone.bin'), 'UNKNOWN_PROJECT')

    for (const badId of ['', '.', '..', '../proj-b', 'a/b', 'a\\b', 'con', 'x'.repeat(65)]) {
      assert.throws(
        () => io.bindProject(badId),
        (error: unknown) => {
          assert.ok(error instanceof Error)
          assert.equal((error as { code?: string }).code, 'INVALID_PROJECT')
          return true
        },
      )
    }
    assert.throws(
      () => io.bindProject('missing-dir-project'),
      (error: unknown) => (error as { code?: string }).code === 'NOT_FOUND',
    )

    await expectIoError(() => io.stat(projectId, 'media/../media/tone.bin'), 'PATH_OUT_OF_SCOPE')
    await expectIoError(() => io.stat(projectId, '../proj-b/media/secret.txt'), 'PATH_OUT_OF_SCOPE')
    await expectIoError(() => io.read(projectId, '../proj-b/media/secret.txt'), 'PATH_OUT_OF_SCOPE')
    await expectIoError(() => io.list(projectId, '../proj-b'), 'PATH_OUT_OF_SCOPE')
    await expectIoError(() => io.stat(projectId, ''), 'PATH_OUT_OF_SCOPE')
    await expectIoError(
      () => io.read(projectId, join(projectRoot, 'media', 'tone.bin')),
      'PATH_OUT_OF_SCOPE',
    )
    await expectIoError(() => io.read(projectId, 'file:media/tone.bin'), 'PATH_OUT_OF_SCOPE')
    await expectIoError(() => io.read(projectId, 'media\\tone.bin'), 'PATH_OUT_OF_SCOPE')
    await expectIoError(() => io.read(projectId, 'media/tone.bin.'), 'PATH_OUT_OF_SCOPE')
    await expectIoError(() => io.read(projectId, 'media/CON'), 'PATH_OUT_OF_SCOPE')
    await expectIoError(() => io.read(projectId, 'media/nul\0.bin'), 'PATH_OUT_OF_SCOPE')

    // Symlinked project root and symlinked file must not escape the bound root.
    try {
      symlinkSync(join(projectsRoot, 'proj-b'), join(projectsRoot, 'proj-link'), 'dir')
      assert.throws(
        () => io.bindProject('proj-link'),
        (error: unknown) => (error as { code?: string }).code === 'PATH_OUT_OF_SCOPE',
      )
      symlinkSync(
        join(projectsRoot, 'proj-b', 'media', 'secret.txt'),
        join(projectRoot, 'media', 'escape-link.txt'),
      )
      await expectIoError(() => io.read(projectId, 'media/escape-link.txt'), 'PATH_OUT_OF_SCOPE')
      await expectIoError(() => io.stat(projectId, 'media/escape-link.txt'), 'PATH_OUT_OF_SCOPE')
    } catch (error) {
      const code = (error as { code?: string }).code
      if (code !== 'EPERM' && code !== 'EACCES' && code !== 'ENOTSUP') throw error
    }
  })
})

test('project IO configuration fails closed when host bindings are invalid', async () => {
  await withProjectContext('config', async ({ projectsRoot, dir }) => {
    const invalidConfigs: Array<Record<string, unknown>> = [
      { projectsRoot: 'relative/projects', pythonPath: venvPython(), workerEntry },
      { projectsRoot, pythonPath: 'python', workerEntry },
      { projectsRoot, pythonPath: venvPython(), workerEntry: join(dir, 'missing-worker.py') },
      { projectsRoot, pythonPath: venvPython(), workerEntry, executorTarget: 'ssh-remote' },
      { projectsRoot, pythonPath: venvPython(), workerEntry, ffmpegPath: '-af' },
      { projectsRoot, pythonPath: venvPython(), workerEntry, probeTimeoutMs: 0 },
    ]
    for (const config of invalidConfigs) {
      assert.throws(
        () => createProjectIo(config as never),
        (error: unknown) => {
          const code = (error as { code?: string }).code
          assert.ok(
            code === 'INVALID_CONFIG' || code === 'UNKNOWN_EXECUTOR',
            `unexpected config error ${String(error)}`,
          )
          return true
        },
      )
    }
  })
})
