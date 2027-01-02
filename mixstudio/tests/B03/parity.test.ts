import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import test from 'node:test'
import { assessData } from '@kaicreator/de-data/task-view'
import { guardTransition } from '@kaicreator/de-core/task-policy'
import { planMemory } from '@kaicreator/de-core/task-memory'
import { reduceProposal } from '@kaicreator/de-core/proposal'
import { planRoutes } from '@kaicreator/de-core/router'
import { templateDigest, validateTemplate } from '@kaicreator/de-core/task-template'
import {
  applyTaskProposal,
  assessTaskData,
  digestTaskTemplate,
  guardTaskTransition,
  planTaskMemory,
  planTaskRoutes,
  validateTaskTemplate,
} from '../../packages/elements/src/index.ts'
import {
  DEFINITIONS,
  PRICE_BINDINGS,
  PRICE_CATALOG,
  PRICE_FIXTURES,
  T0,
  memoryRecord,
  priceFact,
  priceProposal,
  priceProposalPolicy,
  priceRequirement,
  priceTemplateBody,
  productPriceContract,
  signedPriceTemplate,
  umbrellaScope,
} from './fixtures.ts'

function must<T>(value: T | undefined, label: string): T {
  assert.ok(value !== undefined, `expected ${label}`)
  return value
}

test('elements adapters return the exact locked DE decision results', () => {
  const scope = umbrellaScope()
  const currentTasks = scope.listTasks()

  // de-core/router planRoutes
  const routeRequest = {
    messageId: 'msg-parity-1',
    origin: 'task-chat:task-ad-plan-1',
    text: '继续当前任务',
    currentTaskId: 'task-ad-plan-1',
    segments: [
      {
        key: 'seg-0',
        op: 'continue' as const,
        start: 0,
        end: 6,
        targetTaskIds: [],
        resolution: 'EXPLICIT_CURRENT' as const,
      },
    ],
  }
  const routed = planTaskRoutes(scope, routeRequest)
  const directRoute = planRoutes({
    v: 1,
    messageId: routeRequest.messageId,
    origin: routeRequest.origin,
    text: routeRequest.text,
    currentId: 'task-ad-plan-1',
    visible: currentTasks.map((task) => ({
      id: task.taskId,
      revision: task.revision,
      phase: task.phase,
      allowedOps: [...task.allowedOps],
    })),
    definitions: [...DEFINITIONS],
    parts: [
      {
        key: 'seg-0',
        op: 'continue',
        span: [0, 6],
        ids: [],
        targetResolution: 'EXPLICIT_CURRENT',
        evidenceRefs: [],
      },
    ],
  })
  assert.deepEqual(routed.plan, directRoute)

  // de-core/task-policy guardTransition
  const template = signedPriceTemplate()
  const decision = guardTaskTransition(scope, {
    taskId: 'task-ad-plan-1',
    event: { kind: 'ask', expectedRevision: 3 },
    template,
    now: T0,
  })
  const directDecision = guardTransition({
    instance: { taskId: 'task-ad-plan-1', revision: 3, phase: 'active', state: 'active' },
    event: { kind: 'ask', taskId: 'task-ad-plan-1', expectedRevision: 3 },
    template,
    now: T0,
  })
  assert.deepEqual(decision, directDecision)

  // de-core/proposal reduceProposal
  const proposal = priceProposal()
  const event = {
    expectedRevision: 0,
    kind: 'edit',
    requestId: 'req-edit-1',
    patch: { priceMinor: 9900 },
  }
  const policy = priceProposalPolicy()
  const reduced = applyTaskProposal({ proposal, event, now: T0, policy })
  const directReduced = reduceProposal({ proposal, event, now: T0, policy })
  assert.deepEqual(reduced, directReduced)

  // de-core/task-template validateTemplate + templateDigest
  const parityTemplate = signedPriceTemplate()
  const body = priceTemplateBody()
  const digest = digestTaskTemplate(parityTemplate)
  assert.equal(digest, templateDigest(parityTemplate))
  assert.equal(digest, parityTemplate.digest)
  const validated = validateTaskTemplate({
    template: parityTemplate,
    catalog: PRICE_CATALOG,
    bindings: PRICE_BINDINGS,
    fixtures: PRICE_FIXTURES,
  })
  const directValidated = validateTemplate({
    template: parityTemplate,
    catalog: PRICE_CATALOG,
    bindings: PRICE_BINDINGS,
    fixtures: PRICE_FIXTURES,
  })
  assert.deepEqual(validated, directValidated)
  const unsigned = { ...body }
  unsigned.digest = digest
  assert.equal(validated.valid, true)

  // de-core/task-memory planMemory
  const records = [
    memoryRecord('r-parity', {
      layer: 'task',
      subject: 'task-ad-plan-1',
      key: 'plan',
      taskId: 'task-ad-plan-1',
      taskRevision: 3,
      phase: 'active',
      sourceRefs: [{ id: 'source:conv-plan', version: 1 }],
    }),
  ]
  const liveTasks = currentTasks.map((task) => ({
    taskId: task.taskId,
    revision: task.revision,
    phase: task.phase,
  }))
  const planned = planTaskMemory(scope, {
    records,
    revokedRefs: [],
    query: { text: '', taskId: 'task-ad-plan-1' },
    now: T0,
    budget: 1000,
    reserved: 0,
  })
  const directPlanned = planMemory({
    records,
    revokedRefs: [],
    query: { scope: 'proj-umbrella', text: '', taskId: 'task-ad-plan-1' },
    liveTasks,
    now: T0,
    budget: 1000,
    reserved: 0,
    turns: [],
  })
  assert.deepEqual(planned, directPlanned)

  // de-data/task-view assessData
  const assessed = assessTaskData(scope, {
    taskId: 'task-ad-price-tag',
    requirements: [priceRequirement()],
    contracts: [productPriceContract()],
    facts: [priceFact()],
    invalidRefs: [],
    now: T0,
  })
  // The locked de-data package cannot accept enum schemas; compare against the
  // equivalent enum-free schema while the adapter enforces the enum constraint itself.
  const directContract = productPriceContract()
  const directSchema = directContract.schema as {
    properties?: Record<string, Record<string, unknown>>
  }
  if (directSchema.properties?.currency !== undefined) {
    delete directSchema.properties.currency.enum
  }
  const directAssessed = assessData({
    requirements: [priceRequirement()],
    contracts: [directContract],
    facts: [priceFact()],
    invalidRefs: [],
    now: T0,
    scope: { scope: 'proj-umbrella', taskId: 'task-ad-price-tag', revision: 5 },
  })
  assert.deepEqual(assessed, directAssessed)
  assert.equal(assessed.availability, 'ready')
  assert.equal(must(assessed.view.requirements[0], 'assessed requirement').fields.priceMinor, 12900)
})

test('elements source consumes every required locked DE public entry and copies no implementation', () => {
  const source = readFileSync(
    new URL('../../packages/elements/src/index.ts', import.meta.url),
    'utf8',
  )
  const required = [
    '@kaicreator/de-core/router',
    '@kaicreator/de-core/task-policy',
    '@kaicreator/de-core/proposal',
    '@kaicreator/de-core/task-template',
    '@kaicreator/de-core/task-memory',
    '@kaicreator/de-data/task-view',
    '@kaicreator/de-ui/messages',
    '@kaicreator/de-ui/task-dag',
    '@kaicreator/de-core/task-dag',
    '@kaicreator/de-core/draft',
    '@kaicreator/de-core/graph',
    '@kaicreator/de-core/dag',
    '@kaicreator/de-ui/form',
    '@kaicreator/de-ui/progress',
  ]
  for (const specifier of required) {
    assert.ok(source.includes(`'${specifier}'`), `missing locked DE import ${specifier}`)
  }
  for (const symbol of [
    'planRoutes',
    'guardTransition',
    'reduceProposal',
    'prefillValues',
    'validateTemplate',
    'templateDigest',
    'planMemory',
    'assessData',
    'mountMessages',
    'messageStore',
    'mountTaskDag',
    'mountReview',
    'bindTask',
    'selectionIndex',
    'draftJournal',
    'draftController',
    'mountForm',
    'mountProgress',
  ]) {
    assert.ok(source.includes(`import`) && new RegExp(`\\b${symbol}\\b`, 'u').test(source), symbol)
    assert.equal(
      new RegExp(`function\\s+${symbol}\\s*\\(`, 'u').test(source),
      false,
      `local reimplementation of ${symbol}`,
    )
  }
  assert.equal(/\beval\s*\(/u.test(source), false)
  assert.equal(/new\s+Function\s*\(/u.test(source), false)
})
