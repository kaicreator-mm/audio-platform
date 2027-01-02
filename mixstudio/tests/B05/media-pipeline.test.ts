import assert from 'node:assert/strict'
import test from 'node:test'
import {
  asNumber,
  asRecord,
  asString,
  toneSamples,
  withProjectContext,
} from './support.ts'

function asAudioStreams(payload: Record<string, unknown>): Array<Record<string, unknown>> {
  const streams = payload.streams
  assert.ok(Array.isArray(streams) && streams.length > 0, 'expected media streams')
  return (streams as unknown[]).map((stream, index) => asRecord(stream, `streams[${index}]`))
}

test('real WAV is generated, decoded, probed and transformed by -6 dB within 0.2 dB', async () => {
  await withProjectContext('pipeline', async ({ io, projectId }) => {
    const receipt = await io.checkExecutor()
    assert.equal(receipt.status, 'completed')
    assert.equal(receipt.exitCode, 0)

    const samples = toneSamples()
    const write = await io.writeWaveform(projectId, {
      output: 'media/tone.wav',
      sampleRate: 16000,
      channels: 1,
      samples,
    })
    assert.equal(write.capabilityId, 'audio.waveform.write')
    assert.deepEqual(write.artifactUris, ['media/tone.wav'])
    assert.equal(asNumber(write.payload, 'sampleRate'), 16000)
    assert.equal(asNumber(write.payload, 'channels'), 1)
    assert.equal(asNumber(write.payload, 'frameCount'), 4000)
    assert.ok(Math.abs(asNumber(write.payload, 'peak') - 0.5) < 0.01)
    assert.match(asString(write.payload, 'sha256'), /^[0-9a-f]{64}$/u)

    const stat = await io.stat(projectId, 'media/tone.wav')
    assert.equal(stat?.type, 'file')
    assert.equal(stat?.size, 44 + 4000 * 2)
    const wavBytes = await io.read(projectId, 'media/tone.wav')
    assert.equal(Buffer.from(wavBytes.subarray(0, 4)).toString('ascii'), 'RIFF')
    assert.equal(Buffer.from(wavBytes.subarray(8, 12)).toString('ascii'), 'WAVE')

    const probe = await io.probeMedia(projectId, 'media/tone.wav')
    assert.match(probe.format, /wav/u)
    assert.ok(probe.durationSeconds !== null && Math.abs(probe.durationSeconds - 0.25) < 0.01)
    const probeNames = probe.streams.map((stream) => stream.type)
    assert.ok(probeNames.includes('audio'))
    const probeAudio = probe.streams.find((stream) => stream.type === 'audio')
    assert.equal(probeAudio?.codec, 'pcm_s16le')
    assert.equal(probeAudio?.sampleRate, 16000)
    assert.equal(probeAudio?.channels, 1)

    const workerProbe = await io.probeWithWorker(projectId, 'media/tone.wav')
    assert.equal(workerProbe.capabilityId, 'media.probe')
    assert.deepEqual(workerProbe.artifactUris, [])
    assert.match(asString(workerProbe.payload, 'format'), /wav/u)
    const workerProbeAudio = asAudioStreams(workerProbe.payload).find(
      (stream) => stream.type === 'audio',
    )
    assert.equal(workerProbeAudio?.codec, 'pcm_s16le')
    assert.equal(workerProbeAudio?.sampleRate, 16000)
    assert.equal(workerProbeAudio?.channels, 1)

    const read = await io.readWaveform(projectId, { source: 'media/tone.wav', points: 8 })
    assert.equal(read.capabilityId, 'audio.waveform.read')
    assert.deepEqual(read.artifactUris, [])
    const beforePeak = asNumber(read.payload, 'peak')
    assert.ok(Math.abs(beforePeak - 0.5) < 0.01)
    assert.equal(asNumber(read.payload, 'sampleRate'), 16000)
    assert.equal(asNumber(read.payload, 'channels'), 1)
    assert.equal(asNumber(read.payload, 'frameCount'), 4000)
    assert.equal(asNumber(read.payload, 'sampleCount'), 4000)
    assert.ok(Math.abs(asNumber(read.payload, 'durationSeconds') - 0.25) < 0.001)
    assert.ok(asNumber(read.payload, 'rms') > 0)
    const peaks = read.payload.peaks
    assert.ok(Array.isArray(peaks) && peaks.length === 8)
    for (const peak of peaks as unknown[]) {
      assert.equal(typeof peak, 'number')
      assert.ok((peak as number) > 0 && (peak as number) <= beforePeak + 1e-9)
    }

    const gain = await io.applyGain(projectId, {
      source: 'media/tone.wav',
      output: 'media/tone-gain.wav',
      gainDb: -6,
    })
    assert.equal(gain.capabilityId, 'audio.effect.gain.ffmpeg')
    assert.deepEqual(gain.artifactUris, ['media/tone-gain.wav'])
    assert.equal(asNumber(gain.payload, 'gainDb'), -6)
    assert.equal(asNumber(gain.payload, 'frameCount'), 4000)
    assert.match(asString(gain.measurements, 'outputSha256'), /^[0-9a-f]{64}$/u)

    const gainBytes = await io.read(projectId, 'media/tone-gain.wav')
    assert.equal(Buffer.from(gainBytes.subarray(0, 4)).toString('ascii'), 'RIFF')
    assert.equal(gainBytes.byteLength, 44 + 4000 * 2)
    assert.notDeepEqual([...gainBytes], [...wavBytes])

    const after = await io.readWaveform(projectId, { source: 'media/tone-gain.wav', points: 8 })
    const afterPeak = asNumber(after.payload, 'peak')
    assert.ok(afterPeak > 0 && afterPeak < 1, `expected non-clipped peak, got ${afterPeak}`)
    assert.equal(asNumber(after.payload, 'frameCount'), 4000)
    const measuredDb = 20 * Math.log10(afterPeak / beforePeak)
    assert.ok(
      Math.abs(measuredDb - -6) <= 0.2,
      `expected -6 dB within 0.2 dB, measured ${measuredDb.toFixed(4)} dB`,
    )

    const gainProbe = await io.probeMedia(projectId, 'media/tone-gain.wav')
    assert.ok(
      gainProbe.durationSeconds !== null && Math.abs(gainProbe.durationSeconds - 0.25) < 0.01,
    )
  })
})
