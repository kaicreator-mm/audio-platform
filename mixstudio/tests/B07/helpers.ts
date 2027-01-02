import assert from 'node:assert/strict'
import { createHash } from 'node:crypto'
import { mkdtempSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { crc32, deflateSync } from 'node:zlib'
import type { ProviderOutcome, ValidationIssue } from '../../packages/providers/src/index.ts'

export function sha256Hex(value: string | Uint8Array): string {
  return createHash('sha256').update(value).digest('hex')
}

export function sleep(ms: number): Promise<void> {
  return new Promise((resolve) => {
    setTimeout(resolve, ms)
  })
}

export function must<T>(value: T | null | undefined, label: string): T {
  assert.ok(value !== null && value !== undefined, `expected ${label}`)
  return value
}

export function assertIssue(
  issues: ValidationIssue[],
  expected: { code?: string; detail?: string; path?: string },
): void {
  const found = issues.some(
    (issue) =>
      (expected.code === undefined || issue.code === expected.code) &&
      (expected.detail === undefined || issue.detail === expected.detail) &&
      (expected.path === undefined || issue.path === expected.path),
  )
  assert.equal(
    found,
    true,
    `missing issue ${JSON.stringify(expected)} in ${JSON.stringify(issues)}`,
  )
}

export function withTempDir<T>(prefix: string, action: (dir: string) => T): T {
  const dir = mkdtempSync(join(tmpdir(), `mixstudio-b07-${prefix}-`))
  try {
    return action(dir)
  } finally {
    rmSync(dir, { recursive: true, force: true })
  }
}

export function writeTempFile(dir: string, name: string, bytes: Uint8Array): string {
  const path = join(dir, name)
  writeFileSync(path, bytes)
  return path
}

export function crc32Number(bytes: Uint8Array): number {
  return crc32(bytes) >>> 0
}

export function pngChunk(type: string, data: Uint8Array): Uint8Array {
  const out = new Uint8Array(12 + data.length)
  const view = new DataView(out.buffer)
  view.setUint32(0, data.length, false)
  for (let i = 0; i < 4; i += 1) out[4 + i] = type.charCodeAt(i)
  out.set(data, 8)
  view.setUint32(8 + data.length, crc32Number(out.subarray(4, 8 + data.length)), false)
  return out
}

export function makePng(width: number, height: number): Uint8Array {
  const signature = new Uint8Array([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a])
  const ihdr = new Uint8Array(13)
  const ihdrView = new DataView(ihdr.buffer)
  ihdrView.setUint32(0, width, false)
  ihdrView.setUint32(4, height, false)
  ihdr[8] = 8
  ihdr[9] = 6
  const stride = 1 + width * 4
  const raw = new Uint8Array(stride * height)
  for (let y = 0; y < height; y += 1) {
    const row = y * stride
    raw[row] = 0
    for (let x = 0; x < width; x += 1) {
      const p = row + 1 + x * 4
      raw[p] = (x * 37) % 256
      raw[p + 1] = (y * 53) % 256
      raw[p + 2] = 128
      raw[p + 3] = 255
    }
  }
  const idat = deflateSync(raw)
  const chunks = [
    pngChunk('IHDR', ihdr),
    pngChunk('IDAT', new Uint8Array(idat)),
    pngChunk('IEND', new Uint8Array(0)),
  ]
  const total = signature.length + chunks.reduce((sum, chunk) => sum + chunk.length, 0)
  const out = new Uint8Array(total)
  let offset = 0
  out.set(signature, offset)
  offset += signature.length
  for (const chunk of chunks) {
    out.set(chunk, offset)
    offset += chunk.length
  }
  return out
}

export interface WavSpec {
  sampleRate?: number
  channels?: number
  frames?: number
  amplitude?: number
  silent?: boolean
  truncateBytes?: number
  badRiffSize?: boolean
}

export function makeWav(spec: WavSpec = {}): Uint8Array {
  const sampleRate = spec.sampleRate ?? 48000
  const channels = spec.channels ?? 1
  const frames = spec.frames ?? 2400
  const amplitude = spec.silent === true ? 0 : (spec.amplitude ?? 0.25)
  const bitDepth = 16
  const blockAlign = channels * (bitDepth / 8)
  const dataLength = frames * blockAlign
  const total = 44 + dataLength
  const out = new Uint8Array(total)
  const view = new DataView(out.buffer)
  const writeAscii = (offset: number, text: string): void => {
    for (let i = 0; i < text.length; i += 1) out[offset + i] = text.charCodeAt(i)
  }
  writeAscii(0, 'RIFF')
  view.setUint32(4, spec.badRiffSize === true ? 36 + dataLength + 10 : 36 + dataLength, true)
  writeAscii(8, 'WAVE')
  writeAscii(12, 'fmt ')
  view.setUint32(16, 16, true)
  view.setUint16(20, 1, true)
  view.setUint16(22, channels, true)
  view.setUint32(24, sampleRate, true)
  view.setUint32(28, sampleRate * blockAlign, true)
  view.setUint16(32, blockAlign, true)
  view.setUint16(34, bitDepth, true)
  writeAscii(36, 'data')
  view.setUint32(40, dataLength, true)
  for (let frame = 0; frame < frames; frame += 1) {
    for (let channel = 0; channel < channels; channel += 1) {
      const value =
        amplitude === 0
          ? 0
          : Math.round(Math.sin((2 * Math.PI * 440 * frame) / sampleRate) * amplitude * 32767)
      view.setInt16(44 + frame * blockAlign + channel * 2, value, true)
    }
  }
  if (spec.truncateBytes !== undefined) {
    return out.subarray(0, Math.max(0, out.length - spec.truncateBytes))
  }
  return out
}

export function utf8(value: string): Uint8Array {
  return new TextEncoder().encode(value)
}

export function decodeOutcomeJson(outcome: ProviderOutcome<unknown>): string {
  return JSON.stringify(outcome)
}
