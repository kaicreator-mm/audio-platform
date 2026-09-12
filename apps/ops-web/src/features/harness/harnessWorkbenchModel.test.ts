import { describe, expect, it } from "vitest";
import {
  aliasPointers,
  diffPrimitives,
  groupPrimitives,
  provenanceSummary,
  snapshotPayload,
  type SnapshotPrimitiveView,
} from "./harnessWorkbenchModel";
import { authorityLabel, kindLabel, lifecycleLabel } from "./harnessVocabulary";

const primitive = (overrides: Partial<SnapshotPrimitiveView> & { primitive_id: string; name: string }): SnapshotPrimitiveView => ({
  kind: "standard",
  authority: "hard",
  risk_level: "low",
  goal: "Keep loudness inside the target.",
  ...overrides,
});

describe("harness vocabulary labels", () => {
  it("maps frozen vocabulary values to human labels and falls back to raw ids", () => {
    expect(kindLabel("anti_pattern")).toBe("Anti-pattern");
    expect(authorityLabel("hard")).toBe("Hard rule");
    expect(lifecycleLabel("auto_with_gates")).toBe("auto_with_gates");
    expect(kindLabel("brand_new_kind")).toBe("brand_new_kind");
  });
});

describe("aliasPointers", () => {
  it("shows the three alias kinds in canonical order, including unset ones", () => {
    const pointers = aliasPointers([
      { package_id: "pkg", alias: "active", version_id: "pkg@1.0.0", revision: 2, updated_at: "2026-01-01T00:00:00Z", updated_by: "op" },
    ]);
    expect(pointers.map((pointer) => pointer.alias)).toEqual(["active", "shadow", "candidate"]);
    expect(pointers[0]).toMatchObject({ set: true, targetVersionLabel: "1.0.0", revision: 2, updatedBy: "op" });
    expect(pointers[1].set).toBe(false);
    expect(pointers[2].set).toBe(false);
  });
});

describe("groupPrimitives", () => {
  it("groups by kind then authority with stable item order", () => {
    const groups = groupPrimitives([
      primitive({ primitive_id: "a", name: "beta", kind: "technique", authority: "suggestion" }),
      primitive({ primitive_id: "b", name: "alpha", kind: "technique", authority: "conditional", rule_ids: ["r1"] }),
      primitive({ primitive_id: "c", name: "alpha", kind: "technique", authority: "suggestion" }),
      primitive({ primitive_id: "d", name: "gamma", kind: "constraint", authority: "hard", rule_ids: ["r2", "r3"] }),
    ]);
    expect(groups.map((group) => group.kindLabel)).toEqual(["Technique", "Constraint"]);
    expect(groups[1].byAuthority[0].authorityLabel).toBe("Hard rule");
    expect(groups[1].total).toBe(1);
    expect(groups[0].byAuthority.map((entry) => entry.authorityLabel)).toEqual(["Conditional", "Suggestion"]);
    expect(groups[0].byAuthority[1].items.map((item) => item.name)).toEqual(["alpha", "beta"]);
    expect(groups[0].byAuthority[0].items[0].ruleCount).toBe(1);
  });

  it("tolerates primitives without rules or provenance", () => {
    const groups = groupPrimitives([primitive({ primitive_id: "a", name: "solo", rule_ids: undefined, provenance_refs: undefined })]);
    expect(groups[0].byAuthority[0].items[0]).toMatchObject({ ruleCount: 0, provenanceCount: 0 });
  });
});

describe("provenanceSummary", () => {
  it("counts source kinds and pins deduplicated standard citations with their users", () => {
    const summary = provenanceSummary([
      primitive({
        primitive_id: "a",
        name: "Loudness gate",
        provenance_refs: [
          { ref: "std://itu-r-bs.1770", kind: "standard" },
          { ref: "book://mixing-101", kind: "textbook" },
        ],
      }),
      primitive({
        primitive_id: "b",
        name: "True-peak cap",
        provenance_refs: [{ ref: "std://itu-r-bs.1770", kind: "standard" }],
      }),
      primitive({ primitive_id: "c", name: "Vocal tip", provenance_refs: [{ ref: "note://expert-9", kind: "expert_note" }] }),
    ]);
    expect(summary.totalRefs).toBe(4);
    expect(summary.byKind[0]).toMatchObject({ kind: "standard", count: 2 });
    expect(summary.standardRefs).toEqual([{ ref: "std://itu-r-bs.1770", usedBy: ["Loudness gate", "True-peak cap"] }]);
  });

  it("reports zero provenance as empty without failing", () => {
    const summary = provenanceSummary([primitive({ primitive_id: "a", name: "bare" })]);
    expect(summary).toMatchObject({ totalRefs: 0, byKind: [], standardRefs: [] });
  });
});

describe("diffPrimitives", () => {
  it("splits added, removed, changed and unchanged primitives", () => {
    const left: SnapshotPrimitiveView[] = [
      primitive({ primitive_id: "keep-same", name: "Same", goal: "Identical goal." }),
      primitive({ primitive_id: "keep-changed", name: "Changed", goal: "Old goal.", risk_level: "low" }),
      primitive({ primitive_id: "dropped", name: "Dropped" }),
    ];
    const right: SnapshotPrimitiveView[] = [
      primitive({ primitive_id: "keep-same", name: "Same", goal: "Identical goal." }),
      primitive({ primitive_id: "keep-changed", name: "Changed", goal: "Old goal.", risk_level: "high" }),
      primitive({ primitive_id: "fresh", name: "Fresh" }),
    ];
    const diff = diffPrimitives(left, right);
    expect(diff.added.map((p) => p.name)).toEqual(["Fresh"]);
    expect(diff.removed.map((p) => p.name)).toEqual(["Dropped"]);
    expect(diff.changed).toHaveLength(1);
    expect(diff.changed[0]).toMatchObject({ id: "keep-changed", name: "Changed" });
    expect(diff.changed[0].changes).toEqual([{ field: "Risk", from: "low", to: "high" }]);
    expect(diff.unchangedCount).toBe(1);
  });

  it("treats whitespace-only differences as unchanged", () => {
    const diff = diffPrimitives(
      [primitive({ primitive_id: "a", name: "A", goal: "one  two" })],
      [primitive({ primitive_id: "a", name: "A", goal: "one two" })],
    );
    expect(diff.changed).toHaveLength(0);
    expect(diff.unchangedCount).toBe(1);
  });

  it("reports bound-rule and provenance edits as changes", () => {
    const diff = diffPrimitives(
      [primitive({ primitive_id: "a", name: "A", rule_ids: ["r1"], provenance_refs: [{ ref: "s://1", kind: "standard" }] })],
      [primitive({ primitive_id: "a", name: "A", rule_ids: ["r1", "r2"], provenance_refs: [] })],
    );
    expect(diff.changed[0].changes.map((change) => change.field)).toEqual(["Bound rules", "Provenance"]);
  });
});

describe("snapshotPayload", () => {
  it("accepts arbitrary payloads and neutralizes null", () => {
    expect(snapshotPayload(null)).toEqual({});
    expect(snapshotPayload({ primitives: [] })).toEqual({ primitives: [] });
  });
});
