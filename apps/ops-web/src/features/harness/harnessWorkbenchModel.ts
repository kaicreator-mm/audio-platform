/**
 * Domain-semantic view models for the Harness workbench (P0-11).
 *
 * Pure presentation logic over the P0-09 read models: every function here
 * turns registry/snapshot payloads into grouped, human-readable views so the
 * pages never show database fields or raw JSON as the primary experience.
 * The snapshot payload stays one `<details>` fold away, nothing more.
 */
import type { HarnessAliasEntry } from "../../api/generated";
import {
  ALIAS_KIND_ORDER,
  authorityLabel,
  kindLabel,
  sourceKindLabel,
  versionLabel,
} from "./harnessVocabulary";

// --------------------------------------------------------------- payload types
// Structural views over the frozen snapshot contract
// (`apx.harness.snapshot/v1`); unknown extra fields are ignored on purpose.

export type SourceRefView = { ref: string; kind: string };

export type SnapshotPrimitiveView = {
  primitive_id: string;
  kind: string;
  name: string;
  authority: string;
  risk_level: string;
  goal: string;
  description?: string;
  rule_ids?: string[];
  provenance_refs?: SourceRefView[];
};

export type SnapshotPayloadView = {
  primitives?: SnapshotPrimitiveView[];
  rules?: Array<{ rule_id: string }>;
  required_tools?: string[];
  provenance_refs?: SourceRefView[];
};

export function snapshotPayload(payload: unknown): SnapshotPayloadView {
  return payload && typeof payload === "object" ? (payload as SnapshotPayloadView) : {};
}

// -------------------------------------------------------------- alias pointers

export type AliasPointerView = {
  alias: string;
  aliasLabel: string;
  set: boolean;
  targetVersionId: string | null;
  targetVersionLabel: string | null;
  revision: number | null;
  updatedBy: string | null;
};

/** The three alias kinds in canonical order, pointing or explicitly empty. */
export function aliasPointers(aliases: HarnessAliasEntry[]): AliasPointerView[] {
  return ALIAS_KIND_ORDER.map((kind) => {
    const entry = aliases.find((candidate) => candidate.alias === kind);
    return {
      alias: kind,
      aliasLabel: kind[0].toUpperCase() + kind.slice(1),
      set: entry !== undefined,
      targetVersionId: entry?.version_id ?? null,
      targetVersionLabel: entry ? versionLabel(entry.version_id) : null,
      revision: entry?.revision ?? null,
      updatedBy: entry?.updated_by ?? null,
    };
  });
}

// ----------------------------------------------------------- primitive summary

export type PrimitiveItemView = {
  id: string;
  name: string;
  riskLevel: string;
  goal: string;
  ruleCount: number;
  provenanceCount: number;
};

export type PrimitiveAuthorityGroup = {
  authority: string;
  authorityLabel: string;
  items: PrimitiveItemView[];
};

export type PrimitiveKindGroup = {
  kind: string;
  kindLabel: string;
  total: number;
  byAuthority: PrimitiveAuthorityGroup[];
};

/**
 * Resolved primitives grouped by kind, sub-grouped by authority — the
 * "what may this harness act on" overview, not a payload dump.
 */
export function groupPrimitives(primitives: SnapshotPrimitiveView[]): PrimitiveKindGroup[] {
  const byKind = new Map<string, Map<string, PrimitiveItemView[]>>();
  for (const primitive of primitives) {
    const kinds = byKind.get(primitive.kind) ?? new Map<string, PrimitiveItemView[]>();
    const items = kinds.get(primitive.authority) ?? [];
    items.push({
      id: primitive.primitive_id,
      name: primitive.name,
      riskLevel: primitive.risk_level,
      goal: primitive.goal,
      ruleCount: primitive.rule_ids?.length ?? 0,
      provenanceCount: primitive.provenance_refs?.length ?? 0,
    });
    kinds.set(primitive.authority, items);
    byKind.set(primitive.kind, kinds);
  }
  return [...byKind.entries()].map(([kind, authorities]) => ({
    kind,
    kindLabel: kindLabel(kind),
    total: [...authorities.values()].reduce((sum, items) => sum + items.length, 0),
    byAuthority: [...authorities.entries()]
      .map(([authority, items]) => ({
        authority,
        authorityLabel: authorityLabel(authority),
        items: [...items].sort((left, right) => left.name.localeCompare(right.name)),
      }))
      .sort((left, right) => left.authority.localeCompare(right.authority)),
  }));
}

// ---------------------------------------------------------- provenance summary

export type ProvenanceKindCount = { kind: string; kindLabel: string; count: number };

export type PinnedStandardRef = { ref: string; usedBy: string[] };

export type ProvenanceSummaryView = {
  totalRefs: number;
  byKind: ProvenanceKindCount[];
  standardRefs: PinnedStandardRef[];
};

/**
 * SourceRef provenance overview: how much of the knowledge is traceable and
 * of which source category, plus the pinned standard citations (the HARD
 * authority backbone) with the primitives that cite them.
 */
export function provenanceSummary(primitives: SnapshotPrimitiveView[]): ProvenanceSummaryView {
  const counts = new Map<string, number>();
  const standards = new Map<string, Set<string>>();
  let totalRefs = 0;
  for (const primitive of primitives) {
    for (const reference of primitive.provenance_refs ?? []) {
      totalRefs += 1;
      counts.set(reference.kind, (counts.get(reference.kind) ?? 0) + 1);
      if (reference.kind === "standard") {
        const usedBy = standards.get(reference.ref) ?? new Set<string>();
        usedBy.add(primitive.name);
        standards.set(reference.ref, usedBy);
      }
    }
  }
  return {
    totalRefs,
    byKind: [...counts.entries()]
      .map(([kind, count]) => ({ kind, kindLabel: sourceKindLabel(kind), count }))
      .sort((left, right) => right.count - left.count || left.kind.localeCompare(right.kind)),
    standardRefs: [...standards.entries()]
      .map(([ref, usedBy]) => ({ ref, usedBy: [...usedBy].sort((a, b) => a.localeCompare(b)) }))
      .sort((left, right) => left.ref.localeCompare(right.ref)),
  };
}

// --------------------------------------------------------------- version diff

export type PrimitiveFieldChange = { field: string; from: string; to: string };

export type VersionDiffView = {
  added: SnapshotPrimitiveView[];
  removed: SnapshotPrimitiveView[];
  changed: Array<{ id: string; name: string; changes: PrimitiveFieldChange[] }>;
  unchangedCount: number;
};

const DIFF_FIELDS: Array<{ field: string; read: (p: SnapshotPrimitiveView) => string }> = [
  { field: "Kind", read: (p) => p.kind },
  { field: "Authority", read: (p) => p.authority },
  { field: "Risk", read: (p) => p.risk_level },
  { field: "Goal", read: (p) => p.goal },
  { field: "Description", read: (p) => p.description ?? "" },
  { field: "Bound rules", read: (p) => (p.rule_ids ?? []).join(", ") },
  {
    field: "Provenance",
    read: (p) => (p.provenance_refs ?? []).map((ref) => `${ref.kind}:${ref.ref}`).join(", "),
  },
];

function normalizeWhitespace(value: string): string {
  return value.replace(/\s+/g, " ").trim();
}

/**
 * Primitive-set diff between two compiled snapshots of the same package.
 * Added/removed come from identity; "changed" compares the domain-relevant
 * resolved fields so a revision shows up as meaning, not as a hash.
 */
export function diffPrimitives(
  left: SnapshotPrimitiveView[],
  right: SnapshotPrimitiveView[],
): VersionDiffView {
  const leftById = new Map(left.map((primitive) => [primitive.primitive_id, primitive]));
  const rightById = new Map(right.map((primitive) => [primitive.primitive_id, primitive]));
  const added = right.filter((primitive) => !leftById.has(primitive.primitive_id));
  const removed = left.filter((primitive) => !rightById.has(primitive.primitive_id));
  const changed: VersionDiffView["changed"] = [];
  let unchangedCount = 0;
  for (const [id, leftPrimitive] of leftById) {
    const rightPrimitive = rightById.get(id);
    if (!rightPrimitive) continue;
    const changes = DIFF_FIELDS.flatMap(({ field, read }) => {
      const from = normalizeWhitespace(read(leftPrimitive));
      const to = normalizeWhitespace(read(rightPrimitive));
      return from === to ? [] : [{ field, from, to }];
    });
    if (changes.length === 0) unchangedCount += 1;
    else changed.push({ id, name: rightPrimitive.name, changes });
  }
  changed.sort((a, b) => a.name.localeCompare(b.name));
  return { added, removed, changed, unchangedCount };
}
