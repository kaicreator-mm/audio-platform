/**
 * Leaf widget implementations — EXACTLY the frozen 15-widget allowlist
 * (P0-02 `FormWidget`). Every widget:
 * - renders constrained FormSpec data only (React escapes all strings; no
 *   dangerouslySetInnerHTML anywhere in this module);
 * - stays deterministic: no clock, no randomness, stable option order;
 * - never validates: it only edits the answer set; the server decides validity.
 *
 * `presentation` is consumed ONLY through the inert allowlist below
 * (placeholder/unit/max_choices); the FormRenderer shows every other key as
 * escaped text metadata. Presentation values never become event handlers or
 * URL attributes.
 */
import { useState } from "react";
import {
  asNumber,
  asString,
  asStringArray,
  asNumberArray,
  formatValue,
  type FormFieldPayload,
} from "./formspec";

export type WidgetProps = {
  field: FormFieldPayload;
  value: unknown;
  /** Replace the field's value in the answer set. */
  onChange: (value: unknown) => void;
  /** Omit the field from the answer set (empty number input, etc.). */
  onClear: () => void;
  disabled: boolean;
  /** Host-provided (P0-11) suggestions for the pickers; purely advisory. */
  suggestions: string[];
  /** The planner's recommended value for option-row marks; display only. */
  recommended: unknown;
};

/** Presentation keys with dedicated inert rendering spots. */
const HANDLED_PRESENTATION_KEYS: ReadonlySet<string> = new Set([
  "placeholder",
  "unit",
  "max_choices",
  "show_when_field",
  "show_when_value",
]);

export function presentationPlaceholder(field: FormFieldPayload): string | undefined {
  const value = field.presentation?.placeholder;
  return typeof value === "string" && value !== "" ? value : undefined;
}

function unitSuffix(field: FormFieldPayload): string {
  const value = field.presentation?.unit;
  return typeof value === "string" ? value : "";
}

function numberBound(field: FormFieldPayload, key: string): number | undefined {
  return asNumber(field.value_schema[key]);
}

// ------------------------------------------------------------- choice groups

export function ChoiceGroup(props: WidgetProps & { multi: boolean; variant?: "comparison" | "decision" }) {
  const { field, value, onChange, disabled, recommended, multi, variant } = props;
  const options = field.options ?? [];
  const current: string[] = Array.isArray(value) ? value.filter((entry): entry is string => typeof entry === "string") : [];
  const name = `field-${field.field_id}`;
  const maxChoices = field.presentation?.max_choices;
  return (
    <fieldset className={`harness-choices${variant ? ` harness-choices-${variant}` : ""}`} id={`field-${field.field_id}`}>
      <legend className="harness-field-label">{field.label}</legend>
      {multi && typeof maxChoices === "number" ? (
        <p className="harness-field-help">Up to {maxChoices} choices (server-verified).</p>
      ) : null}
      {options.map((opt, index) => {
        const inputId = `${name}-${index}`;
        const checked = multi ? current.includes(opt.value) : value === opt.value;
        const isRecommended = multi
          ? Array.isArray(recommended) && recommended.includes(opt.value)
          : recommended === opt.value;
        return (
          <label key={opt.value} className="harness-choice" htmlFor={inputId}>
            <input
              id={inputId}
              type={multi ? "checkbox" : "radio"}
              name={name}
              value={opt.value}
              checked={checked}
              disabled={disabled}
              onChange={(event) => {
                if (multi) {
                  const next = event.target.checked
                    ? [...current, opt.value]
                    : current.filter((entry) => entry !== opt.value);
                  onChange(next);
                } else {
                  onChange(opt.value);
                }
              }}
            />
            <span className="harness-choice-label">{opt.label}</span>
            {opt.hint ? <span className="harness-choice-hint">{opt.hint}</span> : null}
            {isRecommended ? <span className="harness-badge harness-badge-recommended">Recommended</span> : null}
          </label>
        );
      })}
    </fieldset>
  );
}

// -------------------------------------------------------------- basic inputs

export function ToggleWidget({ field, value, onChange, disabled }: WidgetProps) {
  return (
    <label className="harness-control" htmlFor={`field-${field.field_id}`}>
      <input
        id={`field-${field.field_id}`}
        type="checkbox"
        checked={value === true}
        disabled={disabled}
        onChange={(event) => onChange(event.target.checked)}
      />
      <span>{field.label}</span>
    </label>
  );
}

export function NumberWidget({ field, value, onChange, onClear, disabled }: WidgetProps) {
  const numeric = asNumber(value);
  const unit = unitSuffix(field);
  return (
    <span className="harness-control">
      <input
        id={`field-${field.field_id}`}
        type="number"
        value={numeric === undefined ? "" : String(numeric)}
        min={numberBound(field, "minimum")}
        max={numberBound(field, "maximum")}
        step={numberBound(field, "step") ?? (field.value_schema.type === "integer" ? 1 : undefined)}
        disabled={disabled}
        onChange={(event) => {
          const raw = event.target.value;
          if (raw === "") {
            onClear();
            return;
          }
          const parsed = Number(raw);
          if (Number.isFinite(parsed)) onChange(parsed);
        }}
      />
      {unit ? <span className="harness-unit">{unit}</span> : null}
    </span>
  );
}

export function RangeWidget({ field, value, onChange, disabled }: WidgetProps) {
  const numeric = asNumber(value);
  const minimum = numberBound(field, "minimum") ?? 0;
  const maximum = numberBound(field, "maximum") ?? 100;
  return (
    <span className="harness-control harness-range">
      <input
        id={`field-${field.field_id}`}
        type="range"
        value={numeric ?? minimum}
        min={minimum}
        max={maximum}
        step={numberBound(field, "step")}
        disabled={disabled}
        onChange={(event) => onChange(Number(event.target.value))}
      />
      <output className="harness-range-value">{formatValue(numeric)}</output>
    </span>
  );
}

export function TextShortWidget({ field, value, onChange, disabled }: WidgetProps) {
  const maxLength = numberBound(field, "maxLength");
  return (
    <input
      id={`field-${field.field_id}`}
      className="harness-text"
      type="text"
      value={asString(value)}
      placeholder={presentationPlaceholder(field)}
      maxLength={maxLength}
      disabled={disabled}
      onChange={(event) => onChange(event.target.value)}
    />
  );
}

// -------------------------------------------------------------------- pickers

export function ReferencePickerWidget({ field, value, onChange, disabled, suggestions }: WidgetProps) {
  const listId = `field-${field.field_id}-options`;
  return (
    <span className="harness-control">
      <input
        id={`field-${field.field_id}`}
        className="harness-text"
        type="text"
        list={listId}
        value={asString(value)}
        disabled={disabled}
        onChange={(event) => onChange(event.target.value)}
      />
      <datalist id={listId}>
        {suggestions.map((entry) => (
          <option key={entry} value={entry} />
        ))}
      </datalist>
    </span>
  );
}

// ---------------------------------------------------------------- array input

export function TagPickerWidget({ field, value, onChange, disabled }: WidgetProps) {
  const tags = asStringArray(value);
  const [draft, setDraft] = useState("");
  const addTag = () => {
    const tag = draft.trim();
    if (tag === "") return;
    onChange([...tags, tag]);
    setDraft("");
  };
  return (
    <span className="harness-control harness-tags-wrap">
      {tags.length > 0 ? (
        <ul className="harness-tags">
          {tags.map((tag, index) => (
            <li key={`${index}-${tag}`}>
              <span>{tag}</span>
              <button
                type="button"
                aria-label={`Remove ${tag}`}
                disabled={disabled}
                onClick={() => onChange(tags.filter((_, position) => position !== index))}
              >
                ×
              </button>
            </li>
          ))}
        </ul>
      ) : null}
      <input
        id={`field-${field.field_id}`}
        className="harness-text"
        type="text"
        aria-label={`${field.label} — add tag`}
        value={draft}
        placeholder="Add tag"
        disabled={disabled}
        onChange={(event) => setDraft(event.target.value)}
        onKeyDown={(event) => {
          if (event.key === "Enter" || event.key === ",") {
            event.preventDefault();
            addTag();
          }
        }}
      />
    </span>
  );
}

export function WaveformRegionWidget({ field, value, onChange, disabled }: WidgetProps) {
  const points = asNumberArray(value);
  return (
    <span className="harness-control harness-region">
      <ol className="harness-points">
        {points.map((point, index) => (
          <li key={index}>
            <input
              type="number"
              aria-label={`Region point ${index + 1}`}
              value={String(point)}
              disabled={disabled}
              onChange={(event) => {
                const parsed = Number(event.target.value);
                if (!Number.isFinite(parsed)) return;
                const next = [...points];
                next[index] = parsed;
                onChange(next);
              }}
            />
            <button
              type="button"
              aria-label={`Remove point ${index + 1}`}
              disabled={disabled}
              onClick={() => onChange(points.filter((_, position) => position !== index))}
            >
              ×
            </button>
          </li>
        ))}
      </ol>
      <button type="button" className="secondary-button" disabled={disabled} onClick={() => onChange([...points, 0])}>
        Add point
      </button>
    </span>
  );
}

// -------------------------------------------------------------- display only

export function ExplanationWidget({ field }: WidgetProps) {
  return (
    <div className="harness-note" role="note">
      <span className="harness-note-title">{field.label}</span>
      {field.help_text ? <p>{field.help_text}</p> : null}
    </div>
  );
}

export function RiskNoticeWidget({ field }: WidgetProps) {
  return (
    <div className="harness-risk" role="note">
      <span className="harness-badge harness-badge-risk">Risk</span>
      <span className="harness-note-title">{field.label}</span>
      {field.help_text ? <p>{field.help_text}</p> : null}
    </div>
  );
}

// -------------------------------------------------- inert presentation dump

/** Leftover presentation entries render as escaped TEXT metadata, never attributes. */
export function PresentationHints({ field }: { field: FormFieldPayload }) {
  const entries = Object.entries(field.presentation ?? {}).filter(([key]) => !HANDLED_PRESENTATION_KEYS.has(key));
  if (entries.length === 0) return null;
  return (
    <details className="harness-presentation">
      <summary>Hints</summary>
      <dl>
        {entries.map(([key, value]) => (
          <div key={key}>
            <dt>{key}</dt>
            <dd>{formatValue(value)}</dd>
          </div>
        ))}
      </dl>
    </details>
  );
}
