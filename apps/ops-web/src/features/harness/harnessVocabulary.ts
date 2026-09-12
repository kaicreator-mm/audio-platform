/**
 * Domain vocabulary for the Harness workbench (P0-11).
 *
 * Frozen vocabularies mirror `packages/audio-harness/.../vocabularies.py`
 * (PRD-v1.5.0 sections 9-13). The UI never invents domain values: unknown
 * values fall back to their raw id so contract drift stays visible instead of
 * being silently relabelled.
 */

export const PRIMITIVE_KIND_LABELS: Record<string, string> = {
  workflow: "Workflow",
  technique: "Technique",
  pattern: "Pattern",
  decision_model: "Decision model",
  constraint: "Constraint",
  standard: "Standard",
  heuristic: "Heuristic",
  convention: "Convention",
  preference: "Preference",
  creative_exception: "Creative exception",
  validation: "Validation",
  checklist: "Checklist",
  failure_mode: "Failure mode",
  remediation: "Remediation",
  anti_pattern: "Anti-pattern",
  example: "Example",
};

export const AUTHORITY_LABELS: Record<string, string> = {
  hard: "Hard rule",
  conditional: "Conditional",
  suggestion: "Suggestion",
  candidate: "Candidate",
  context: "Context",
  preference: "Preference",
  creative_exception: "Creative exception",
  procedural: "Procedural",
  descriptive: "Descriptive",
};

export const LIFECYCLE_LABELS: Record<string, string> = {
  draft: "Draft",
  proposed: "Proposed",
  reviewed: "Reviewed",
  validated: "Validated",
  shadow: "Shadow",
  active: "Active",
  deprecated: "Deprecated",
};

export const EXECUTION_MODE_LABELS: Record<string, string> = {
  advisory: "Advisory",
  assisted: "Assisted",
  auto_with_gates: "Auto with gates",
  rule_automated: "Rule automated",
};

export const RISK_LABELS: Record<string, string> = {
  low: "Low risk",
  medium: "Medium risk",
  high: "High risk",
};

export const ALIAS_LABELS: Record<string, string> = {
  active: "Active",
  shadow: "Shadow",
  candidate: "Candidate",
};

export const SOURCE_KIND_LABELS: Record<string, string> = {
  standard: "Standard",
  textbook: "Textbook",
  course: "Course",
  plugin_doc: "Plugin doc",
  open_source: "Open source",
  expert_note: "Expert note",
  production_evidence: "Production evidence",
  article: "Article",
  interview: "Interview",
};

/** The three mutable alias kinds in their canonical display order. */
export const ALIAS_KIND_ORDER = ["active", "shadow", "candidate"] as const;

export function kindLabel(value: string): string {
  return PRIMITIVE_KIND_LABELS[value] ?? value;
}

export function authorityLabel(value: string): string {
  return AUTHORITY_LABELS[value] ?? value;
}

export function lifecycleLabel(value: string): string {
  return LIFECYCLE_LABELS[value] ?? value;
}

export function executionModeLabel(value: string): string {
  return EXECUTION_MODE_LABELS[value] ?? value;
}

export function riskLabel(value: string): string {
  return RISK_LABELS[value] ?? value;
}

export function sourceKindLabel(value: string): string {
  return SOURCE_KIND_LABELS[value] ?? value;
}

/** "pkg@1.2.0" -> "1.2.0" (aliases and pins point at version ids). */
export function versionLabel(versionId: string): string {
  const at = versionId.lastIndexOf("@");
  return at === -1 ? versionId : versionId.slice(at + 1);
}

/** Short, display-safe content hash (long hashes stay in the raw fold). */
export function shortHash(hash: string, length = 12): string {
  return hash.length <= length ? hash : hash.slice(0, length);
}
