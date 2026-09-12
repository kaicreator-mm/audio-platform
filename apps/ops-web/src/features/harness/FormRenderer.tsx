/**
 * Deterministic FormSpec renderer (P0-10). Consumes a P0-07 `PlannedForm`
 * payload — validated planner output the SERVER already gated — and renders
 * EXACTLY the frozen 15-widget allowlist via the widget registry.
 *
 * Invariants (P0-02/P0-07 + ops-web AGENTS.md):
 * - the UI NEVER decides validity: it displays server-returned `Issue`s
 *   grouped by JSON path; it runs no schema/business checks of its own;
 * - unknown widget / structurally impossible payload => explicit safe-failure
 *   state, never a silent fallback and never raw HTML;
 * - recommended values are pre-filled and visibly marked; planner
 *   alternatives are selectable; reason / risk / evidence are shown;
 * - `presentation` is inert metadata: a tiny renderer-owned allowlist
 *   (placeholder/unit/max_choices) plus escaped-text display for the rest;
 * - conditional visibility (`show_when_field`/`show_when_value`) is DISPLAY
 *   logic only — hidden fields keep their recommended value so the server
 *   still validates the complete answer set;
 * - deterministic: same payload -> same DOM (no clock, no randomness).
 */
import "./harness-form.css";
import {
  DISPLAY_WIDGETS,
  OPTION_WIDGETS,
  groupIssues,
  isFieldVisible,
  isFormSpecPayload,
  formatValue,
  valuesEqual,
  type FormFieldPayload,
  type FormIssue,
  type PlannedFormPayload,
} from "./formspec";
import { PresentationHints } from "./FormWidgets";
import { widgetFor } from "./widgetRegistry";

export type PickerSuggestions = {
  assets?: string[];
  versions?: string[];
  references?: string[];
};

export type FormRendererProps = {
  planned: PlannedFormPayload;
  /** Current answer set (host state; start from `usePlannedFormValues`). */
  values: Record<string, unknown>;
  /** Replace the whole answer set. */
  onValuesChange: (values: Record<string, unknown>) => void;
  /** Omit one field from the answer set; defaults to local key removal. */
  onClear?: (fieldId: string) => void;
  /** Server-returned validation issues; the ONLY validity signal shown. */
  issues?: FormIssue[];
  disabled?: boolean;
  /** Advisory picker suggestions owned by the host app, not the FormSpec. */
  suggestions?: PickerSuggestions;
  /** When provided, a submit button is rendered (host owns submission). */
  onSubmit?: () => void;
  submitLabel?: string;
  submitting?: boolean;
};

const HEADLESS_WIDGETS: ReadonlySet<string> = new Set([
  "single_select",
  "multi_select",
  "comparison",
  "decision_table",
  "explanation",
  "risk_notice",
]);

/** Widgets that render their own accessible name (legend or inner label). */
const SELF_LABELING_WIDGETS: ReadonlySet<string> = new Set([...HEADLESS_WIDGETS, "toggle"]);

function InvalidFormState() {
  return (
    <div className="harness-form harness-form-invalid" role="alert">
      <p>This FormSpec payload cannot be rendered safely. Request a corrected form.</p>
    </div>
  );
}

function UnsupportedField({ field }: { field: FormFieldPayload }) {
  return (
    <div className="harness-field harness-field-unsupported" data-field-id={field.field_id} role="alert">
      <p>
        {`Unsupported widget "${field.widget}". This FormSpec cannot be rendered safely; `
          + "request a corrected form instead of trusting an unverified fallback."}
      </p>
    </div>
  );
}

function IssueList({ issues }: { issues: FormIssue[] }) {
  return (
    <ul className="harness-issues" role="alert">
      {issues.map((issue, index) => (
        <li key={`${issue.path}-${index}`}>
          <code>{issue.path}</code> {issue.message}
        </li>
      ))}
    </ul>
  );
}

function MetaList({ title, items }: { title: string; items: string[] | undefined }) {
  if (!items || items.length === 0) return null;
  return (
    <section className="harness-meta">
      <h3>{title}</h3>
      <ul>
        {items.map((item, index) => (
          <li key={`${index}-${item}`}>{item}</li>
        ))}
      </ul>
    </section>
  );
}

function FieldBlock(props: {
  field: FormFieldPayload;
  value: unknown;
  recommendedValue: unknown;
  alternatives: unknown[];
  issues: FormIssue[];
  disabled: boolean;
  suggestions: string[];
  onValue: (value: unknown) => void;
  onClearField: () => void;
  onRestore: () => void;
}) {
  const { field, value, recommendedValue, alternatives, issues, disabled, suggestions, onValue, onClearField, onRestore } = props;
  const Widget = widgetFor(field);
  const displayOnly = DISPLAY_WIDGETS.has(field.widget);
  const selfLabeling = SELF_LABELING_WIDGETS.has(field.widget);
  if (Widget === null || (OPTION_WIDGETS.has(field.widget) && (field.options ?? []).length === 0)) {
    return <UnsupportedField field={field} />;
  }
  const modified = !displayOnly && recommendedValue !== undefined && !valuesEqual(value, recommendedValue);
  return (
    <div className="harness-field" data-field-id={field.field_id}>
      <div className="harness-field-head">
        {!selfLabeling ? (
          <label className="harness-field-label" htmlFor={`field-${field.field_id}`}>
            {field.label}
          </label>
        ) : null}
        <span className="harness-badges">
          {!displayOnly && field.required !== false ? <span className="harness-badge">required</span> : null}
          {!displayOnly && recommendedValue !== undefined ? (
            <span className="harness-badge harness-badge-recommended">Recommended</span>
          ) : null}
          {modified ? <span className="harness-badge harness-badge-modified">Modified</span> : null}
        </span>
        {modified ? (
          <button type="button" className="harness-restore" disabled={disabled} onClick={onRestore}>
            {`Use recommended for ${field.label}`}
          </button>
        ) : null}
      </div>
      {!displayOnly && field.help_text ? <p className="harness-field-help">{field.help_text}</p> : null}
      <div className="harness-control-area">
        <Widget
          field={field}
          value={value}
          onChange={onValue}
          onClear={onClearField}
          disabled={disabled}
          suggestions={suggestions}
          recommended={recommendedValue}
        />
      </div>
      {!displayOnly && alternatives.length > 0 ? (
        <div className="harness-alternatives">
          <span className="harness-alt-label">Alternatives:</span>
          {alternatives.map((alternative, index) => (
            <button
              key={`${index}-${formatValue(alternative)}`}
              type="button"
              disabled={disabled || valuesEqual(value, alternative)}
              onClick={() => onValue(alternative)}
            >
              {`Use alternative: ${formatValue(alternative)}`}
            </button>
          ))}
        </div>
      ) : null}
      {issues.length > 0 ? <IssueList issues={issues} /> : null}
      <PresentationHints field={field} />
    </div>
  );
}

export function FormRenderer({
  planned,
  values,
  onValuesChange,
  onClear,
  issues = [],
  disabled = false,
  suggestions,
  onSubmit,
  submitLabel = "Submit form",
  submitting = false,
}: FormRendererProps) {
  if (!isFormSpecPayload(planned.formspec)) return <InvalidFormState />;
  const spec = planned.formspec;
  const recommended = planned.recommended_values ?? {};
  const alternatives = planned.alternatives ?? {};
  const grouped = groupIssues(issues, new Set(spec.fields.map((field) => field.field_id)));
  const visibleFields = spec.fields.filter((field) => isFieldVisible(field, values));
  const hiddenIds = new Set(
    spec.fields.filter((field) => !isFieldVisible(field, values)).map((field) => field.field_id),
  );
  // Issues of hidden fields stay visible at form level: no server finding is
  // ever hidden by display logic.
  const hiddenIssues = spec.fields
    .filter((field) => hiddenIds.has(field.field_id))
    .flatMap((field) => grouped.byField.get(field.field_id) ?? []);
  const formIssues = [...grouped.formLevel, ...hiddenIssues];

  const setValue = (fieldId: string, value: unknown) => onValuesChange({ ...values, [fieldId]: value });
  const clearValue = (fieldId: string) => {
    if (onClear) {
      onClear(fieldId);
      return;
    }
    const next = { ...values };
    delete next[fieldId];
    onValuesChange(next);
  };
  const suggestionsFor = (widget: string): string[] => {
    if (widget === "asset_picker") return suggestions?.assets ?? [];
    if (widget === "version_picker") return suggestions?.versions ?? [];
    if (widget === "reference_picker") return suggestions?.references ?? [];
    return [];
  };

  return (
    <section className="harness-form" aria-label={spec.title}>
      <header className="harness-form-head">
        <span className="harness-kicker">HARNESS FORM</span>
        <h2>{spec.title}</h2>
        {spec.description ? <p className="harness-form-description">{spec.description}</p> : null}
        <p className="harness-form-meta">
          <span className="harness-badge harness-badge-source">
            {planned.source === "fallback" ? "Fallback form" : "AI planned"}
          </span>
          <span className="harness-form-id">{spec.formspec_id}</span>
        </p>
        {planned.source === "fallback" && planned.fallback_reason ? (
          <p className="harness-fallback-reason" role="note">{`Planner unavailable — ${planned.fallback_reason}`}</p>
        ) : null}
        {planned.reason ? (
          <p className="harness-reason">
            <strong>Planner reason:</strong> {planned.reason}
          </p>
        ) : null}
        {planned.risk ? (
          <div className="harness-risk" role="note">
            <span className="harness-badge harness-badge-risk">Risk</span>
            <p>{planned.risk}</p>
          </div>
        ) : null}
        <MetaList title="Missing information" items={planned.missing_information} />
        <MetaList title="Validation requirements" items={planned.validation_requirements} />
        <MetaList title="Evidence refs" items={planned.evidence_refs} />
      </header>
      {formIssues.length > 0 ? <IssueList issues={formIssues} /> : null}
      <div className="harness-fields">
        {visibleFields.map((field) => (
          <FieldBlock
            key={field.field_id}
            field={field}
            value={values[field.field_id]}
            recommendedValue={field.field_id in recommended ? recommended[field.field_id] : undefined}
            alternatives={alternatives[field.field_id] ?? []}
            issues={grouped.byField.get(field.field_id) ?? []}
            disabled={disabled}
            suggestions={suggestionsFor(field.widget)}
            onValue={(value) => setValue(field.field_id, value)}
            onClearField={() => clearValue(field.field_id)}
            onRestore={() => setValue(field.field_id, recommended[field.field_id])}
          />
        ))}
      </div>
      {onSubmit ? (
        <form
          className="harness-form-actions"
          noValidate
          onSubmit={(event) => {
            event.preventDefault();
            onSubmit();
          }}
        >
          <button type="submit" className="primary-button" disabled={disabled || submitting}>
            {submitting ? "Submitting…" : submitLabel}
          </button>
        </form>
      ) : null}
    </section>
  );
}
