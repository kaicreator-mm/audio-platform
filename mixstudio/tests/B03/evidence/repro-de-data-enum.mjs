// Minimal reproduction of the locked @kaicreator/de-data enum-schema defect.
// Pinned source: domain-elements 652f0e118288c279724df4b3f07f2af2b3fa4a23
// Path: packages/data/task-view.mjs, checkSchemaStructure line 20 (`check` is not defined).
import { assessData } from '@kaicreator/de-data/task-view'

const contract = {
  id: 'product-price',
  version: 1,
  schema: {
    type: 'object',
    properties: {
      priceMinor: { type: 'integer', required: true },
      currency: { type: 'string', required: true, enum: ['CNY', 'USD'] },
    },
  },
  units: {},
}

try {
  assessData({
    requirements: [],
    contracts: [contract],
    facts: [],
    invalidRefs: [],
    now: 0,
    scope: { scope: 'proj-umbrella', taskId: 'task-ad-price-tag', revision: 5 },
  })
  console.log(JSON.stringify({ defect: 'NOT_REPRODUCED' }))
  process.exitCode = 1
} catch (error) {
  console.log(
    JSON.stringify({
      defect: 'DE_TASK_VIEW_ENUM_CHECK_UNDEFINED',
      code: error?.code ?? null,
      message: error?.message ?? String(error),
    }),
  )
}
