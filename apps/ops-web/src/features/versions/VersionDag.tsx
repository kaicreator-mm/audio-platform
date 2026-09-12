import type { Version, VersionEdge } from "../../api/generated";

export type { VersionEdge } from "../../api/generated";

export function validateVersionDag(versions: Version[], edges: VersionEdge[] = []): string[] {
  const errors: string[] = [];
  const ids = new Set<string>();
  for (const version of versions) {
    if (ids.has(version.id)) errors.push(`duplicate version id: ${version.id}`);
    ids.add(version.id);
  }
  const adjacency = new Map<string, string[]>();
  for (const edge of edges) {
    if (!ids.has(edge.input_version_id)) errors.push(`missing input endpoint: ${edge.input_version_id}`);
    if (!ids.has(edge.output_version_id)) errors.push(`missing output endpoint: ${edge.output_version_id}`);
    if (edge.input_version_id === edge.output_version_id) errors.push(`self edge: ${edge.input_version_id}`);
    if (ids.has(edge.input_version_id) && ids.has(edge.output_version_id)) {
      adjacency.set(edge.input_version_id, [...(adjacency.get(edge.input_version_id) ?? []), edge.output_version_id]);
    }
  }
  const visiting = new Set<string>();
  const visited = new Set<string>();
  const visit = (id: string): boolean => {
    if (visiting.has(id)) return true;
    if (visited.has(id)) return false;
    visiting.add(id);
    if ((adjacency.get(id) ?? []).some(visit)) return true;
    visiting.delete(id);
    visited.add(id);
    return false;
  };
  if ([...ids].some(visit)) errors.push("cycle detected in version graph");
  return [...new Set(errors)];
}

function layout(versions: Version[], edges: VersionEdge[]) {
  const parents = new Map<string, string[]>();
  for (const edge of edges) parents.set(edge.output_version_id, [...(parents.get(edge.output_version_id) ?? []), edge.input_version_id]);
  const memo = new Map<string, number>();
  const depth = (id: string, stack = new Set<string>()): number => {
    if (memo.has(id)) return memo.get(id)!;
    if (stack.has(id)) return 0;
    const next = new Set(stack).add(id);
    const value = Math.max(0, ...(parents.get(id) ?? []).map((parent) => depth(parent, next) + 1));
    memo.set(id, value);
    return value;
  };
  const groups = new Map<number, Version[]>();
  [...versions].sort((left, right) => left.created_at.localeCompare(right.created_at) || left.id.localeCompare(right.id)).forEach((version) => {
    const value = depth(version.id);
    groups.set(value, [...(groups.get(value) ?? []), version]);
  });
  return [...groups.entries()].sort(([left], [right]) => left - right);
}

export function VersionDag({ versions, edges = [] }: { versions: Version[]; edges?: VersionEdge[] }) {
  const errors = validateVersionDag(versions, edges);
  if (errors.length) return <div className="notice error" role="alert"><span className="notice-mark">!</span><div><strong>Version graph is invalid</strong>{errors.map((error) => <p key={error}>{error}</p>)}</div></div>;
  if (!versions.length) return <div className="empty-inline">No versions in this graph.</div>;
  return <div className="version-dag" aria-label="Version graph">{layout(versions, edges).map(([level, nodes]) => <div className="dag-column" key={level}><span className="dag-level">LEVEL {level + 1}</span>{nodes.map((version, index) => <div className={`dag-node ${version.state === "final" ? "final" : ""}`} key={version.id}><span>{String(index + 1).padStart(2, "0")}</span><strong>{version.state}</strong><small>{version.id.slice(-8)}</small>{edges.filter((edge) => edge.output_version_id === version.id).map((edge) => <em key={`${edge.operation_id}-${edge.role}`}>{edge.role} ← {edge.input_version_id.slice(-8)}</em>)}</div>)}</div>)}</div>;
}
