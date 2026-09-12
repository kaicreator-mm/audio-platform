/**
 * Typed mirror of the FROZEN FormSpec payload contract
 * (`packages/audio-harness/src/audio_harness/contracts/formspec.py`,
 * schema identities `apx.harness.formspec/v1` / `apx.harness.form-field/v1` /
 * `apx.harness.form-option/v1`) plus the P0-07 planner/submission payloads the
 * server sends to this client (`validation/planner.py` PlannedForm,
 * `validation/errors.py` Issue).
 *
 * Renderer rules (P0-10):
 * - the UI NEVER decides validity; server-returned Issues are the only
 *   validation surface (grouped here purely for display);
 * - structural guards below exist only so the renderer fails safe on
 *   impossible data instead of crashing; they re-decide nothing the server
 *   already decided and are never used to accept a submission;
 * - rendering is deterministic: same payload -> same DOM.
 */

export const FORM_SPEC_SCHEMA = "apx.harness.formspec/v1";
export const FORM_FIELD_SCHEMA = "apx.harness.form-field/v1";
export const FORM_OPTION_SCHEMA = "apx.harness.form-option/v1";

/** The complete frozen widget allowlist (PRD 18.2; `FormWidget` StrEnum). */
export const FORM_WIDGETS = [
  "single_select",
  "multi_select",
  "toggle",
  "number",
  "range",
  "tag_picker",
  "asset_picker",
  "version_picker",
  "reference_picker",
  "waveform_region",
  "comparison",
  "decision_table",
  "text_short",
  "explanation",
  "risk_notice",
] as const;

export type FormWidgetName = (typeof FORM_WIDGETS)[number];

export function isKnownWidget(widget: string): widget is FormWidgetName {
  return (FORM_WIDGETS as readonly string[]).includes(widget);
}

/** Widgets whose value is one of a fixed set of pre-generated options. */
export const OPTION_WIDGETS: ReadonlySet<string> = new Set([
  "single_select",
  "multi_select",
  "comparison",
  "decision_table",
]);

/** Widgets whose array value must not contain repeated entries (server rule). */
export const UNIQUE_VALUE_WIDGETS: ReadonlySet<string> = new Set(["multi_select", "tag_picker"]);

/** Display-only widgets: they carry no decision value and take no submission. */
export const DISPLAY_WIDGETS: ReadonlySet<string> = new Set(["explanation", "risk_notice"]);

/** Scalar, inert presentation values (contract: snake_case keys, scalar values). */
export type PresentationValue = string | number | boolean | null;

export type FormOptionPayload = {
  schema?: string;
  value: string;
  label: string;
  hint?: string;
};

export type FormFieldPayload = {
  schema?: string;
  field_id: string;
  widget: string;
  label: string;
  value_schema: Record<string, unknown>;
  required?: boolean;
  options?: FormOptionPayload[];
  presentation?: Record<string, PresentationValue>;
  help_text?: string;
};

export type FormSpecPayload = {
  schema?: string;
  formspec_id: string;
  title: string;
  description?: string;
  fields: FormFieldPayload[];
};

/** P0-07 `PlannedForm`: validated planner output, the ONLY renderable shape. */
export type PlannedFormPayload = {
  formspec: FormSpecPayload;
  source?: string;
  recommended_values?: Record<string, unknown>;
  alternatives?: Record<string, unknown[]>;
  reason?: string;
  risk?: string;
  missing_information?: string[];
  validation_requirements?: string[];
  evidence_refs?: string[];
  content_hash?: string;
  fallback_reason?: string;
};

/** P0-07 `Issue`: flat list entries addressed by JSON path ($.field / $.field[i]). */
export type FormIssue = { path: string; message: string };

// ---------------------------------------------------------------------------
// Render-safety structural guards (NOT business validation)
// ---------------------------------------------------------------------------

/** Fail closed on payloads that are not even shaped like a FormSpec /v1. */
export function isFormSpecPayload(value: unknown): value is FormSpecPayload {
  if (typeof value !== "object" || value === null) return false;
  const candidate = value as Record<string, unknown>;
  if (candidate.schema !== undefined && candidate.schema !== FORM_SPEC_SCHEMA) return false;
  if (typeof candidate.formspec_id !== "string" || candidate.formspec_id === "") return false;
  if (typeof candidate.title !== "string" || candidate.title === "") return false;
  if (!Array.isArray(candidate.fields) || candidate.fields.length === 0) return false;
  return candidate.fields.every((entry) => {
    if (typeof entry !== "object" || entry === null) return false;
    const field = entry as Record<string, unknown>;
    return (
      (field.schema === undefined || field.schema === FORM_FIELD_SCHEMA) &&
      typeof field.field_id === "string" &&
      field.field_id !== "" &&
      typeof field.widget === "string" &&
      typeof field.label === "string" &&
      typeof field.value_schema === "object" &&
      field.value_schema !== null
    );
  });
}

// ---------------------------------------------------------------------------
// Server-issue grouping (display only; issues are NEVER dropped)
// ---------------------------------------------------------------------------

const ISSUE_PATH_RE = /^\$\.([A-Za-z0-9_]+)(?:\[(\d+)\])?$/;

export function parseIssuePath(path: string): { fieldId: string; index?: number } | null {
  const match = ISSUE_PATH_RE.exec(path);
  if (!match) return null;
  return { fieldId: match[1], index: match[2] === undefined ? undefined : Number(match[2]) };
}

export type GroupedIssues = {
  /** field_id -> issues in server order (unknown field ids land in formLevel). */
  byField: Map<string, FormIssue[]>;
  /** Everything not addressed to a field of this form, in server order. */
  formLevel: FormIssue[];
};

export function groupIssues(issues: FormIssue[], fieldIds: ReadonlySet<string>): GroupedIssues {
  const byField = new Map<string, FormIssue[]>();
  const formLevel: FormIssue[] = [];
  for (const issue of issues) {
    const parsed = parseIssuePath(issue.path);
    if (parsed !== null && fieldIds.has(parsed.fieldId)) {
      const bucket = byField.get(parsed.fieldId);
      if (bucket) bucket.push(issue);
      else byField.set(parsed.fieldId, [issue]);
    } else {
      formLevel.push(issue);
    }
  }
  return { byField, formLevel };
}

// ---------------------------------------------------------------------------
// Deterministic value helpers (render decisions only)
// ---------------------------------------------------------------------------

export function valuesEqual(left: unknown, right: unknown): boolean {
  return JSON.stringify(left) === JSON.stringify(right);
}

/** Human label for a constrained value (never HTML: React escapes it). */
export function formatValue(value: unknown): string {
  if (value === undefined) return "";
  if (Array.isArray(value)) return value.map((entry) => formatValue(entry)).join(", ");
  if (value === null) return "null";
  if (typeof value === "boolean") return value ? "true" : "false";
  return String(value);
}

export function asString(value: unknown): string {
  return typeof value === "string" ? value : "";
}

export function asNumber(value: unknown): number | undefined {
  return typeof value === "number" && Number.isFinite(value) ? value : undefined;
}

export function asStringArray(value: unknown): string[] {
  return Array.isArray(value) ? value.filter((entry): entry is string => typeof entry === "string") : [];
}

export function asNumberArray(value: unknown): number[] {
  return Array.isArray(value)
    ? value.filter((entry): entry is number => typeof entry === "number" && Number.isFinite(entry))
    : [];
}

/**
 * Initial answer set: the planner's recommended values, pre-filled so the
 * human accepts / modifies instead of typing from scratch (PRD UX-03).
 * Entries are kept in field order; unknown field ids and display-only widgets
 * are skipped (display widgets take no submission).
 */
export function initialFormValues(planned: PlannedFormPayload): Record<string, unknown> {
  const values: Record<string, unknown> = {};
  if (!isFormSpecPayload(planned.formspec)) return values;
  const recommended = planned.recommended_values ?? {};
  for (const field of planned.formspec.fields) {
    if (DISPLAY_WIDGETS.has(field.widget)) continue;
    if (field.field_id in recommended) values[field.field_id] = recommended[field.field_id];
  }
  return values;
}

/**
 * Conditional visibility: pure DISPLAY logic driven by inert presentation
 * scalars (`show_when_field` + `show_when_value`). It never claims validity
 * and never blocks submission — hidden fields keep their (recommended) value
 * so the server still validates the complete answer set. No eval, no rules
 * engine: one equality check.
 */
export function isFieldVisible(field: FormFieldPayload, values: Record<string, unknown>): boolean {
  const presentation = field.presentation ?? {};
  const whenField = presentation.show_when_field;
  if (typeof whenField !== "string" || whenField === "") return true;
  return valuesEqual(values[whenField], presentation.show_when_value);
}
