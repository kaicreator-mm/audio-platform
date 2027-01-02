import assert from 'node:assert/strict'
import { symlinkSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'
import test from 'node:test'
import {
  expectIoError,
  toneSamples,
  withProjectContext,
  type ProjectContext,
} from './support.ts'

async function writeTone(context: ProjectContext, output = 'media/tone.wav'): Promise<void> {
  await context.io.writeWaveform(context.projectId, {
    output,
    sampleRate: 16000,
    channels: 1,
    samples: toneSamples(),
  })
}

test('unknown capability and invalid parameters fail closed before or inside the worker', async () => {
  await withProjectContext('unknown', async (context) => {
    const { io, projectId } = context
    await writeTone(context)

    await expectIoError(
      () => io.runCapability(projectId, { capabilityId: 'audio.unknown.capability' }),
      'UNKNOWN_CAPABILITY',
    )
    assert.equal(await io.stat(projectId, 'media/unknown.wav'), null)
    await expectIoError(
      () => io.applyGain(projectId, { source: 'media/tone.wav', output: 'media/bad.wav', gainDb: -120 }),
      'INVALID_REQUEST',
    )
    assert.equal(await io.stat(projectId, 'media/bad.wav'), null)

    await expectIoError(
      () =>
        io.writeWaveform(projectId, {
          output: 'media/bad-samples.wav',
          sampleRate: 16000,
          channels: 1,
          samples: [2],
        }),
      'INVALID_REQUEST',
    )
    assert.equal(await io.stat(projectId, 'media/bad-samples.wav'), null)

    await expectIoError(
      () =>
        io.writeWaveform(projectId, {
          output: 'media/empty-samples.wav',
          sampleRate: 16000,
          channels: 1,
          samples: [],
        }),
      'INVALID_REQUEST',
    )
    assert.equal(await io.stat(projectId, 'media/empty-samples.wav'), null)
  })
})

test('out-of-bounds paths, cross-project reads and conflicts fail closed', async () => {
  await withProjectContext('paths', async (context) => {
    const { io, projectId, projectRoot } = context
    await writeTone(context)
    const originalBytes = await io.read(projectId, 'media/tone.wav')

    await expectIoError(
      () => io.probeMedia(projectId, '../proj-b/media/secret.txt'),
      'PATH_OUT_OF_SCOPE',
    )
    await expectIoError(
      () =>
        io.applyGain(projectId, {
          source: '../proj-b/media/secret.txt',
          output: 'media/escape.wav',
          gainDb: -6,
        }),
      'PATH_OUT_OF_SCOPE',
    )
    await expectIoError(
      () =>
        io.applyGain(projectId, {
          source: 'media/tone.wav',
          output: '../proj-b/media/escaped.wav',
          gainDb: -6,
        }),
      'PATH_OUT_OF_SCOPE',
    )
    await expectIoError(
      () =>
        io.applyGain(projectId, {
          source: 'media/tone.wav',
          output: join(projectRoot, 'media', 'absolute.wav'),
          gainDb: -6,
        }),
      'PATH_OUT_OF_SCOPE',
    )
    await expectIoError(
      () => io.readWaveform(projectId, { source: join(projectRoot, 'media', 'tone.wav') }),
      'PATH_OUT_OF_SCOPE',
    )
    await expectIoError(
      () =>
        io.applyGain(projectId, {
          source: 'media/tone.wav',
          output: 'file:escaped.wav',
          gainDb: -6,
        }),
      'PATH_OUT_OF_SCOPE',
    )
    await expectIoError(
      () =>
        io.applyGain(projectId, {
          source: 'media/tone.wav',
          output: 'media/../../escaped.wav',
          gainDb: -6,
        }),
      'PATH_OUT_OF_SCOPE',
    )
    await expectIoError(
      () =>
        io.applyGain(projectId, {
          source: 'media/tone.wav',
          output: 'missing-dir/out.wav',
          gainDb: -6,
        }),
      'NOT_FOUND',
    )
    await expectIoError(
      () =>
        io.applyGain(projectId, {
          source: 'media/tone.wav',
          output: 'media/tone.wav',
          gainDb: -6,
        }),
      'CONFLICT',
    )
    assert.deepEqual([...(await io.read(projectId, 'media/tone.wav'))], [...originalBytes])

    try {
      symlinkSync(
        join(projectRoot, '..', 'proj-b', 'media', 'secret.txt'),
        join(projectRoot, 'media', 'secret-link.wav'),
      )
      await expectIoError(
        () => io.readWaveform(projectId, { source: 'media/secret-link.wav' }),
        'PATH_OUT_OF_SCOPE',
      )
      await expectIoError(
        () => io.probeMedia(projectId, 'media/secret-link.wav'),
        'PATH_OUT_OF_SCOPE',
      )
    } catch (error) {
      const code = (error as { code?: string }).code
      if (code !== 'EPERM' && code !== 'EACCES' && code !== 'ENOTSUP') throw error
    }
  })
})

test('bad and truncated media fail closed without partial artifacts', async () => {
  await withProjectContext('badmedia', async (context) => {
    const { io, projectId, projectRoot } = context
    await writeTone(context)
    const fullBytes = await io.read(projectId, 'media/tone.wav')
    writeFileSync(join(projectRoot, 'media', 'garbage.wav'), 'not a wav file at all '.repeat(4))
    writeFileSync(
      join(projectRoot, 'media', 'truncated.wav'),
      Buffer.from(fullBytes).subarray(0, 4000),
    )

    await expectIoError(() => io.probeMedia(projectId, 'media/garbage.wav'), 'PROBE_FAILED')
    await expectIoError(
      () => io.readWaveform(projectId, { source: 'media/garbage.wav' }),
      'INVALID_MEDIA',
    )
    await expectIoError(
      () =>
        io.applyGain(projectId, {
          source: 'media/garbage.wav',
          output: 'media/garbage-gain.wav',
          gainDb: -6,
        }),
      'PROBE_FAILED',
    )
    assert.equal(await io.stat(projectId, 'media/garbage-gain.wav'), null)

    await expectIoError(() => io.probeMedia(projectId, 'media/truncated.wav'), 'TRUNCATED')
    await expectIoError(
      () => io.readWaveform(projectId, { source: 'media/truncated.wav' }),
      'TRUNCATED',
    )
    await expectIoError(
      () =>
        io.applyGain(projectId, {
          source: 'media/truncated.wav',
          output: 'media/truncated-gain.wav',
          gainDb: -6,
        }),
      'TRUNCATED',
    )
    assert.equal(await io.stat(projectId, 'media/truncated-gain.wav'), null)

    await expectIoError(() => io.probeMedia(projectId, 'media/absent.wav'), 'NOT_FOUND')
    await expectIoError(() => io.readWaveform(projectId, { source: 'media/absent.wav' }), 'NOT_FOUND')
  })
})

test('missing tools and unavailable capabilities fail closed', async () => {
  await withProjectContext(
    'missing-tools',
    async (context) => {
      const { io, projectId } = context
      await writeTone(context)

      await expectIoError(() => io.probeMedia(projectId, 'media/tone.wav'), 'TOOL_MISSING')
      await expectIoError(() => io.probeWithWorker(projectId, 'media/tone.wav'), 'CAPABILITY_UNAVAILABLE')
      await expectIoError(
        () =>
          io.applyGain(projectId, {
            source: 'media/tone.wav',
            output: 'media/no-tool-gain.wav',
            gainDb: -6,
          }),
        'CAPABILITY_UNAVAILABLE',
      )
      assert.equal(await io.stat(projectId, 'media/no-tool-gain.wav'), null)
    },
    { ffmpegPath: 'mixstudio-missing-ffmpeg', ffprobePath: 'mixstudio-missing-ffprobe' },
  )
})

test('timeouts and cancellation fail closed without artifacts', async () => {
  await withProjectContext('timeout', async (context) => {
    const { io, projectId } = context
    await writeTone(context)

    await expectIoError(() => io.probeMedia(projectId, 'media/tone.wav', { timeoutMs: 1 }), 'TIMEOUT')
    await expectIoError(
      () =>
        io.applyGain(
          projectId,
          { source: 'media/tone.wav', output: 'media/timeout-gain.wav', gainDb: -6 },
          { timeoutMs: 1 },
        ),
      'TIMEOUT',
    )
    assert.equal(await io.stat(projectId, 'media/timeout-gain.wav'), null)

    const aborted = new AbortController()
    aborted.abort()
    await expectIoError(
      () => io.probeMedia(projectId, 'media/tone.wav', { signal: aborted.signal }),
      'CANCELLED',
    )
    await expectIoError(
      () =>
        io.writeWaveform(
          projectId,
          { output: 'media/cancelled.wav', sampleRate: 16000, channels: 1, samples: toneSamples() },
          { signal: aborted.signal },
        ),
      'CANCELLED',
    )
    assert.equal(await io.stat(projectId, 'media/cancelled.wav'), null)

    const inflight = new AbortController()
    const pending = io.applyGain(
      projectId,
      { source: 'media/tone.wav', output: 'media/cancelled-gain.wav', gainDb: -6 },
      { signal: inflight.signal },
    )
    inflight.abort()
    await expectIoError(() => pending, 'CANCELLED')
    assert.equal(await io.stat(projectId, 'media/cancelled-gain.wav'), null)
  })
})
