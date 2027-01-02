import assert from 'node:assert/strict'
import test from 'node:test'
import {
  AUTHORITY_REVISION,
  CAPABILITIES,
  checkCapabilityReady,
  computeCapabilityDigest,
  createCapabilityRegistry,
  defaultCapabilityRegistry,
  describeEgress,
  getCapability,
  getTemplate,
  registerCapability,
  validatePlanForTemplate,
} from '../../packages/knowledge/src/index.ts'
import type { CapabilityDescriptor, CapabilityRegistry } from '../../packages/knowledge/src/index.ts'
import { authorityFileSha, loadFixture, must } from './helpers.ts'

const L3_SHA = authorityFileSha('L3.md')

test('capabilities: 能力登记覆盖 A02 契约中的能力，字段完整且摘要可追溯', () => {
  const ids = CAPABILITIES.map((capability) => capability.capabilityId).sort()
  assert.deepEqual(ids, [
    'audio.gain',
    'audio.import',
    'audio.mix',
    'audio.preserve',
    'audio.select',
    'audio.tts',
    'restudio.extract',
    'subtitle.revise',
    'video.compose',
    'video.overlay',
    'video.recompose',
    'video.shot',
  ])
  const expectedEffects: Record<string, string> = {
    'video.shot': 'provider',
    'audio.tts': 'provider',
    'video.overlay': 'local',
    'video.compose': 'local',
    'video.recompose': 'local',
    'audio.select': 'local',
    'audio.mix': 'local',
    'audio.import': 'local',
    'audio.gain': 'local',
    'audio.preserve': 'local',
    'restudio.extract': 'pure',
    'subtitle.revise': 'local',
  }
  for (const capability of CAPABILITIES) {
    assert.equal(capability.version, '1.0.0')
    assert.equal(capability.effect, expectedEffects[capability.capabilityId], capability.capabilityId)
    assert.ok(capability.supports.inputs.length > 0)
    assert.ok(capability.supports.outputs.length > 0)
    assert.ok(Number.isSafeInteger(capability.timeoutMs) && capability.timeoutMs > 0)
    assert.equal(typeof capability.cancellable, 'boolean')
    assert.equal(typeof capability.deterministic, 'boolean')
    assert.equal(capability.source.revision, AUTHORITY_REVISION)
    assert.equal(capability.source.sha256, L3_SHA)
    assert.equal(capability.source.verified, true)
    assert.equal(capability.verified, true)
    assert.equal(computeCapabilityDigest(capability), capability.digest)
    assert.match(capability.digest, /^[a-f0-9]{64}$/u)
    if (capability.cost.kind === 'fixed') {
      assert.match(capability.cost.currency, /^[A-Z]{3}$/u)
      assert.ok(Number.isSafeInteger(capability.cost.minorUnits))
    }
  }
  const shot = must(
    CAPABILITIES.find((item) => item.capabilityId === 'video.shot'),
    'video.shot',
  )
  assert.equal(shot.effect, 'provider')
  assert.equal(shot.deterministic, false)
  assert.equal(shot.cost.kind, 'unknown')
  assert.equal(shot.cancellable, true)
  assert.equal(shot.requiresSource, true)
  assert.equal(shot.externalEgress, true)
  assert.equal(shot.adapterRequired, true)
  assert.equal(shot.adapterId, 'provider.video-shot')

  const mix = must(
    CAPABILITIES.find((item) => item.capabilityId === 'audio.mix'),
    'audio.mix',
  )
  assert.equal(mix.deterministic, true)
  assert.equal(mix.effect, 'local')
  assert.equal(mix.cost.kind, 'fixed')
  if (mix.cost.kind === 'fixed') assert.equal(mix.cost.minorUnits, 0)
  assert.equal(mix.externalEgress, false)
  assert.equal(mix.adapterRequired, false)
})

test('capabilities: 未登记能力与版本不符均失败关闭', () => {
  const missing = getCapability('video.teleport')
  assert.equal(missing.ok, false)
  if (!missing.ok) assert.equal(missing.error.code, 'UNKNOWN_CAPABILITY')
  const wrongVersion = getCapability('video.shot', '9.9.9')
  assert.equal(wrongVersion.ok, false)
  if (!wrongVersion.ok) assert.equal(wrongVersion.error.code, 'CAPABILITY_VERSION_MISMATCH')
  const registry = defaultCapabilityRegistry()
  assert.equal(registry.list().length, CAPABILITIES.length)
  assert.equal(registry.get('audio.mix').ok, true)
})

function withoutDigest(capability: CapabilityDescriptor): Omit<CapabilityDescriptor, 'digest'> {
  const { digest: _digest, ...rest } = capability
  void _digest
  return rest
}

test('capabilities: 能力登记校验摘要/重复/字段合法性', () => {
  const base = must(
    CAPABILITIES.find((item) => item.capabilityId === 'audio.gain'),
    'audio.gain',
  )
  const draft = { ...withoutDigest(base), capabilityId: 'audio.test-tone' }
  const fresh: CapabilityDescriptor = { ...draft, digest: computeCapabilityDigest(draft) }
  const registry = defaultCapabilityRegistry()
  const added = registerCapability(registry, fresh)
  assert.equal(added.ok, true)
  if (added.ok) {
    assert.equal(added.value.get('audio.test-tone').ok, true)
    assert.equal(added.value.list().length, CAPABILITIES.length + 1)
  }
  assert.equal(registry.get('audio.test-tone').ok, false)

  const duplicate = registerCapability(registry, base)
  assert.equal(duplicate.ok, false)
  if (!duplicate.ok) assert.equal(duplicate.error.code, 'CAPABILITY_DUPLICATE')

  const badDigest = registerCapability(registry, { ...fresh, digest: '0'.repeat(64) })
  assert.equal(badDigest.ok, false)
  if (!badDigest.ok) assert.equal(badDigest.error.code, 'INVALID_CAPABILITY')

  const badTimeout = registerCapability(registry, {
    ...fresh,
    capabilityId: 'audio.bad-timeout',
    timeoutMs: 0,
  })
  assert.equal(badTimeout.ok, false)
  if (!badTimeout.ok) assert.equal(badTimeout.error.code, 'INVALID_CAPABILITY')

  const badSupports = registerCapability(registry, {
    ...fresh,
    capabilityId: 'audio.bad-supports',
    supports: { inputs: [], outputs: ['audio'] },
  })
  assert.equal(badSupports.ok, false)
  if (!badSupports.ok) assert.equal(badSupports.error.code, 'INVALID_CAPABILITY')
})

test('capabilities: 外发范围与适配器缺失失败关闭', () => {
  const egress = describeEgress('video.shot', [])
  assert.equal(egress.ok, true)
  if (egress.ok) {
    assert.equal(egress.value.external, true)
    assert.equal(egress.value.requiresConfirmation, true)
    assert.ok(egress.value.dataScopes.includes('image'))
    assert.ok(egress.value.message.length > 0)
  }
  const local = describeEgress('audio.mix', [])
  assert.equal(local.ok, true)
  if (local.ok) {
    assert.equal(local.value.external, false)
    assert.equal(local.value.requiresConfirmation, false)
  }
  const unknown = describeEgress('video.teleport', [])
  assert.equal(unknown.ok, false)
  if (!unknown.ok) assert.equal(unknown.error.code, 'UNKNOWN_CAPABILITY')

  const disconnected = checkCapabilityReady('audio.tts', [])
  assert.equal(disconnected.ok, false)
  if (!disconnected.ok) assert.equal(disconnected.error.code, 'PROVIDER_UNAVAILABLE')
  const connected = checkCapabilityReady('audio.tts', ['provider.tts'])
  assert.equal(connected.ok, true)
  if (connected.ok) assert.equal(connected.value.ready, true)
  const localReady = checkCapabilityReady('audio.mix', [])
  assert.equal(localReady.ok, true)
  const unknownReady = checkCapabilityReady('video.teleport', [])
  assert.equal(unknownReady.ok, false)
  if (!unknownReady.ok) assert.equal(unknownReady.error.code, 'UNKNOWN_CAPABILITY')
})

test('capabilities: checkCapabilityReady 校验 verified 与版本/适配器合规', () => {
  const descriptors = CAPABILITIES.map((capability) => {
    if (capability.capabilityId !== 'audio.tts') return capability
    const draft = { ...withoutDigest(capability), verified: false }
    return { ...draft, digest: computeCapabilityDigest(draft) }
  })
  const unverifiedRegistry: CapabilityRegistry = createCapabilityRegistry(descriptors)
  const unverified = checkCapabilityReady('audio.tts', ['provider.tts'], unverifiedRegistry)
  assert.equal(unverified.ok, false)
  if (!unverified.ok) assert.equal(unverified.error.code, 'CAPABILITY_UNVERIFIED')

  const registry = defaultCapabilityRegistry()
  const okVersion = checkCapabilityReady('video.shot', ['provider.video-shot'], registry, '1.0.0')
  assert.equal(okVersion.ok, true)
  const wrongVersion = checkCapabilityReady('video.shot', ['provider.video-shot'], registry, '9.9.9')
  assert.equal(wrongVersion.ok, false)
  if (!wrongVersion.ok) assert.equal(wrongVersion.error.code, 'CAPABILITY_VERSION_MISMATCH')
  const wrongAdapter = checkCapabilityReady('video.shot', ['provider.tts'], registry, '1.0.0')
  assert.equal(wrongAdapter.ok, false)
  if (!wrongAdapter.ok) assert.equal(wrongAdapter.error.code, 'PROVIDER_UNAVAILABLE')
})

test('capabilities: 计划校验拒绝未核实能力', () => {
  const fixture = loadFixture('ad-umbrella-12s')
  const ad = getTemplate('mixstudio.template.ad', '1.0.0')
  assert.equal(ad.ok, true)
  if (!ad.ok) return
  const descriptors = CAPABILITIES.map((capability) => {
    if (capability.capabilityId !== 'video.shot') return capability
    const draft = { ...withoutDigest(capability), verified: false }
    return { ...draft, digest: computeCapabilityDigest(draft) }
  })
  const registry: CapabilityRegistry = createCapabilityRegistry(descriptors)
  const result = validatePlanForTemplate(ad.value, fixture.plan, registry)
  assert.equal(result.ok, false)
  assert.ok(result.errors.some((error) => error.code === 'CAPABILITY_UNVERIFIED'))
})
