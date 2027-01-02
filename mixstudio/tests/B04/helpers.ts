import { createHash } from 'node:crypto'
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { canonicalJson } from '../../packages/ports/src/index.ts'
import type {
  AudioProjectSpec,
  AudioVisualProjectSpec,
  Clip,
  CommandContext,
  FactValue,
  Link,
  Plan,
  ProjectMode,
  ProjectSpec,
  Ref,
  Task,
} from '../../packages/ports/src/index.ts'

export interface FixtureFile {
  project: {
    id: string
    rev: number
    mode: ProjectMode
    spec: ProjectSpec
    brief: string
    sourceRefs: Ref[]
  }
  plan: Plan
}

export function loadFixture(name: 'ad-umbrella-12s' | 'audio-only-17s' | 'media-adaptation'): FixtureFile {
  const path = fileURLToPath(new URL(`../A02/fixtures/${name}.json`, import.meta.url))
  return JSON.parse(readFileSync(path, 'utf8')) as FixtureFile
}

export function adSpecOf(fixture: FixtureFile): AudioVisualProjectSpec {
  if (fixture.project.spec.mode !== 'audio-visual') throw new Error('expected audio-visual spec')
  return fixture.project.spec
}

export function audioSpecOf(fixture: FixtureFile): AudioProjectSpec {
  if (fixture.project.spec.mode !== 'audio') throw new Error('expected audio spec')
  return fixture.project.spec
}

export function adFacts(minorUnits = 12900, productName = '绯雨晴雨伞'): Record<string, FactValue> {
  return {
    'product.name': { kind: 'text', text: productName },
    'product.price': { kind: 'price', currency: 'CNY', minorUnits },
  }
}

export function adScope(projectId = 'proj-ad-umbrella-j1'): string[] {
  return [
    `project:${projectId}`,
    'fact:product.price',
    'fact:product.name',
    'clip:clip-shot-1',
    'clip:clip-shot-2',
    'clip:clip-shot-3',
    'clip:clip-shot-4',
    'clip:clip-price-tag',
    'clip:clip-narration',
    'clip:clip-music',
    'clip:clip-rain',
    'resource:res-umbrella-sku',
    'resource:res-rain-bed',
    'task:task-shots',
    'task:task-price-tag',
    'task:task-narration',
    'task:task-music',
    'task:task-mix',
    'task:task-compose',
  ]
}

export function adContext(overrides: Partial<CommandContext> = {}): CommandContext {
  return {
    projectId: 'proj-ad-umbrella-j1',
    currentRev: 6,
    authorizedScope: adScope(),
    currentPlanDigest: '8f79440959c6dade6851ab7ee7431b9ffb9f0ccc9985fa6f246d3095ab7b7a55',
    ...overrides,
  }
}

export interface ClipGraph {
  clips: Clip[]
  links: Link[]
  tasks: Task[]
}

export function cloneGraph(fixture: FixtureFile): ClipGraph {
  return structuredClone({ clips: fixture.plan.clips, links: fixture.plan.links, tasks: fixture.plan.tasks })
}

export function withClip(clips: readonly Clip[], clipId: string, patch: Partial<Clip>): Clip[] {
  return clips.map((clip) => (clip.id === clipId ? { ...clip, ...patch } : clip))
}

export function clipOf(clips: readonly Clip[], clipId: string): Clip {
  const found = clips.find((clip) => clip.id === clipId)
  if (!found) throw new Error(`missing clip ${clipId}`)
  return found
}

export function must<T>(value: T | undefined | null, label: string): T {
  if (value === undefined || value === null) throw new Error(`missing ${label}`)
  return value
}

export function sha256Hex(value: string): string {
  return createHash('sha256').update(value).digest('hex')
}

export function digestOf(value: unknown): string {
  return sha256Hex(canonicalJson(value))
}

export function authorityFileSha(relativePath: string): string {
  const url = new URL(`../../../docs/implementation/mixstudio-r3/${relativePath}`, import.meta.url)
  return sha256Hex(readFileSync(url).toString('utf8'))
}
