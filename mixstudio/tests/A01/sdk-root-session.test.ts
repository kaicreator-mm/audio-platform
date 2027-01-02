import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { dirname } from 'node:path'
import test from 'node:test'
import { fileURLToPath } from 'node:url'
import { StandardWorkflowSession } from '@kaicreator/domain-harness'
import type {
  StandardWorkflowOutcome,
  WorkflowKnowledgePolicy,
  WorkflowNode,
  WorkflowObservation,
} from '@kaicreator/domain-harness'

const ok = <T>(value: T): StandardWorkflowOutcome<T> => ({ status: 'COMPLETE', value })
const reject = <T>(code: string): StandardWorkflowOutcome<T> => ({
  status: 'REJECT',
  reason: { code, message: code },
})

function installedPackageJson(specifier: string): { name: string; version: string } {
  const resolved = fileURLToPath(import.meta.resolve(specifier))
  let dir = dirname(resolved)
  while (true) {
    try {
      const pkg = JSON.parse(readFileSync(`${dir}/package.json`, 'utf8')) as {
        name?: string
        version?: string
        exports?: unknown
      }
      if (pkg.name && pkg.version) return { name: pkg.name, version: pkg.version }
    } catch {
      // walk up until the package manifest is found
    }
    const parent = dirname(dir)
    if (parent === dir) throw new Error(`PACKAGE_JSON_NOT_FOUND:${specifier}`)
    dir = parent
  }
}

test('real SDK root node ends and records observations and settlement', async () => {
  const pkg = installedPackageJson('@kaicreator/domain-harness')
  assert.equal(pkg.name, '@kaicreator/domain-harness')
  assert.equal(pkg.version, '0.11.11')

  const knowledge: WorkflowKnowledgePolicy = {
    maxItems: 1,
    equal: (_key, left, right) => Object.is(left, right),
    current: () => ({
      epoch: 1,
      context: { scope: 'mixstudio-a01', revisions: new Map([['spec', '1']]) },
    }),
  }
  const current = () => true
  const requirements = [{ key: 'spec', accepts: ['authority'] as const }]
  const observations = [
    {
      key: 'spec',
      origin: 'authority' as const,
      state: 'known' as const,
      value: '12s-25fps',
      source: { id: 'spec', scope: 'mixstudio-a01', revision: '1' },
    },
  ]
  let beforeCalls = 0
  let runCalls = 0
  let afterCalls = 0
  const node: WorkflowNode<string, string> = {
    id: 'plan',
    goal: 'confirm bounded plan',
    requiredKnowledge: requirements,
    knowledge: () => ok(observations),
    before: (input) => {
      beforeCalls += 1
      return input === '12s-25fps' ? ok(undefined) : reject('INPUT_INVALID')
    },
    run: (input) => {
      runCalls += 1
      return ok(`${input}:ready`)
    },
    after: (input, attempt) => {
      afterCalls += 1
      return attempt.kind === 'returned' &&
        attempt.outcome.status === 'COMPLETE' &&
        attempt.outcome.value === `${input}:ready`
        ? ok(undefined)
        : reject('POST_INVALID')
    },
    project: (attempt) => ({ effect: 'none', detail: { attempt: attempt.kind } }),
    replay: 'pure-read-only',
  }

  const trace: WorkflowObservation[] = []
  const session = new StandardWorkflowSession(
    { maxCalls: 40, maxSteps: 80, maxDepth: 0 },
    {
      knowledge,
      current,
      limits: {
        maxWork: 10_000_000,
        maxEvents: 60,
        maxActiveScopes: 8,
        maxActiveMs: 10000,
        maxSettlementMs: 1000,
        maxNoProgress: 3,
      },
      observe: (record) => {
        trace.push(record)
      },
    },
  )

  const result = await session.run(
    async (root) => {
      const fixed = await root.node(node, '12s-25fps', { knowledge, current })
      if (fixed.status !== 'COMPLETE') return fixed
      return ok(fixed.value)
    },
    {
      goal: 'plan ready',
      requiredKnowledge: [],
      terminalReads: 0,
      validate: (value) => (value === '12s-25fps:ready' ? ok(undefined) : reject('GOAL_MISMATCH')),
    },
  )

  assert.deepEqual(result, ok('12s-25fps:ready'))
  assert.equal(beforeCalls, 1)
  assert.equal(runCalls, 1)
  assert.equal(afterCalls, 1)

  // Final dispositions are the SDK settlement verdict for the run.
  const dispositions = session.dispositions()
  const nodeDispositions = dispositions.filter((record) => record.kind === 'node')
  assert.equal(nodeDispositions.length, 1)
  const disposition = nodeDispositions[0]
  assert.ok(disposition?.kind === 'node')
  assert.equal(disposition.acceptance, 'accepted')
  assert.equal(disposition.entered, true)
  assert.equal(disposition.post, 'passed')
  assert.equal(disposition.effect, 'none')
  assert.equal(disposition.outcome?.status, 'COMPLETE')
  const scopeDispositions = dispositions.filter((record) => record.kind === 'scope')
  assert.equal(scopeDispositions.length, 1)
  const settlement = scopeDispositions[0]
  assert.ok(settlement?.kind === 'scope')
  assert.equal(settlement.phase, 'closed')
  assert.equal(settlement.reason, 'WORKFLOW_ACCEPTED')
  assert.equal(settlement.localQuiescent, true)
  assert.equal(settlement.outcome?.status, 'COMPLETE')

  // The observe channel must contain real observations for one run and root scope.
  assert.equal(trace.length > 0, true)
  assert.equal(new Set(trace.map((record) => record.runId)).size, 1)
  assert.ok(trace.some((record) => record.kind === 'scope' && record.phase === 'open'))
  const actual = trace.find((record) => record.kind === 'node' && record.phase === 'actual')
  assert.ok(actual?.kind === 'node')
  assert.equal(actual.entered, true)
  assert.equal(actual.post, 'passed')
  assert.equal(actual.effect, 'none')
  assert.equal(actual.outcome?.status, 'COMPLETE')
  assert.ok(
    trace.some((record) => record.kind === 'node' && record.phase === 'candidate' && record.acceptance === 'pending'),
  )
  const rootCandidate = trace.find((record) => record.kind === 'scope' && record.phase === 'candidate')
  assert.ok(rootCandidate?.kind === 'scope')
  assert.equal(rootCandidate.outcome?.status, 'COMPLETE')
})

test('real SDK rejects an unverified goal instead of returning business success', async () => {
  const knowledge: WorkflowKnowledgePolicy = {
    maxItems: 1,
    equal: (_key, left, right) => Object.is(left, right),
    current: () => ({
      epoch: 1,
      context: { scope: 'mixstudio-a01-negative', revisions: new Map([['spec', '1']]) },
    }),
  }
  const current = () => true
  const trace: WorkflowObservation[] = []
  const session = new StandardWorkflowSession(
    { maxCalls: 8, maxSteps: 16, maxDepth: 0 },
    {
      knowledge,
      current,
      limits: {
        maxWork: 10_000_000,
        maxEvents: 60,
        maxActiveScopes: 8,
        maxActiveMs: 10000,
        maxSettlementMs: 1000,
        maxNoProgress: 3,
      },
      observe: (record) => {
        trace.push(record)
      },
    },
  )
  const result = await session.run(async (root) => root.invoke(() => 'wrong-value'), {
    goal: 'must equal expected',
    requiredKnowledge: [],
    terminalReads: 0,
    validate: (value) => (value === 'expected-value' ? ok(undefined) : reject('GOAL_MISMATCH')),
  })
  assert.equal(result.status, 'REJECT')
  const reason = result.status === 'REJECT' ? result.reason : undefined
  assert.equal(reason?.code, 'GOAL_MISMATCH')
  const rootCandidate = trace.find((record) => record.kind === 'scope' && record.phase === 'candidate')
  assert.ok(rootCandidate?.kind === 'scope')
  assert.equal(rootCandidate.outcome?.status, 'REJECT')
  const settlement = session.dispositions().find((record) => record.kind === 'scope')
  assert.ok(settlement?.kind === 'scope')
  assert.equal(settlement.phase, 'closed')
  assert.equal(settlement.reason, 'WORKFLOW_NOT_ACCEPTED')
  assert.equal(settlement.outcome?.status, 'REJECT')
})
