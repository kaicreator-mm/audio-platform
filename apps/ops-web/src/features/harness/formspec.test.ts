import { describe, expect, it } from "vitest";
import {
  FORM_WIDGETS,
  asNumberArray,
  asStringArray,
  formatValue,
  groupIssues,
  initialFormValues,
  isFieldVisible,
  isFormSpecPayload,
  parseIssuePath,
  valuesEqual,
  type FormFieldPayload,
  type PlannedFormPayload,
} from "./formspec";

const fieldOf = (fieldId: string, widget: string): FormFieldPayload => ({
  schema: "apx.harness.form-field/v1",
  field_id: fieldId,
  widget,
  label: fieldId,
  value_schema: { type: "string" },
});

const plannedOf = (fields: FormFieldPayload[], recommended: Record<string, unknown> = {}): PlannedFormPayload => ({
  formspec: {
    schema: "apx.harness.formspec/v1",
    formspec_id: "form.test",
    title: "Test form",
    fields,
  },
  recommended_values: recommended,
});

describe("widget allowlist", () => {
  it("is exactly the frozen 15-widget contract (P0-02)", () => {
    expect([...FORM_WIDGETS].sort()).toEqual(
      [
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
      ].sort(),
    );
  });
});

describe("parseIssuePath", () => {
  it("parses field paths and array-index paths", () => {
    expect(parseIssuePath("$.processing_intensity")).toEqual({ fieldId: "processing_intensity" });
    expect(parseIssuePath("$.tags[2]")).toEqual({ fieldId: "tags", index: 2 });
    expect(parseIssuePath("$.formspec_id")).toEqual({ fieldId: "formspec_id" });
    expect(parseIssuePath("$")).toBeNull();
    expect(parseIssuePath("nope")).toBeNull();
  });
});

describe("groupIssues", () => {
  it("groups by field, keeps server order, and never drops an issue", () => {
    const fieldIds = new Set(["intensity", "tags"]);
    const issues = [
      { path: "$.tags[0]", message: "must be string" },
      { path: "$.intensity", message: "required value missing" },
      { path: "$.tags", message: "duplicate entries" },
      { path: "$.formspec_id", message: "submission targets the wrong form" },
      { path: "$.unknown_field", message: "unknown field" },
    ];
    const grouped = groupIssues(issues, fieldIds);
    expect(grouped.byField.get("intensity")).toEqual([{ path: "$.intensity", message: "required value missing" }]);
    expect(grouped.byField.get("tags")).toEqual([
      { path: "$.tags[0]", message: "must be string" },
      { path: "$.tags", message: "duplicate entries" },
    ]);
    expect(grouped.formLevel).toEqual([
      { path: "$.formspec_id", message: "submission targets the wrong form" },
      { path: "$.unknown_field", message: "unknown field" },
    ]);
    expect(grouped.byField.size).toBe(2);
  });
});

describe("initialFormValues", () => {
  it("prefills recommended values in field order for submittable fields only", () => {
    const planned = plannedOf(
      [
        fieldOf("goal_confirmation", "text_short"),
        fieldOf("explanation_card", "explanation"),
        fieldOf("proceed", "single_select"),
      ],
      { proceed: "confirm", goal_confirmation: "polish vocals", explanation_card: "nope", ghost: "x" },
    );
    expect(initialFormValues(planned)).toEqual({ goal_confirmation: "polish vocals", proceed: "confirm" });
  });

  it("returns an empty record for a structurally impossible form", () => {
    expect(initialFormValues({ formspec: { formspec_id: "", title: "", fields: [] } })).toEqual({});
  });
});

describe("valuesEqual / formatValue", () => {
  it("compares canonically and formats deterministically", () => {
    expect(valuesEqual(["a", "b"], ["a", "b"])).toBe(true);
    expect(valuesEqual(["a", "b"], ["b", "a"])).toBe(false);
    expect(valuesEqual(undefined, undefined)).toBe(true);
    expect(formatValue(["conservative", "balanced"])).toBe("conservative, balanced");
    expect(formatValue(true)).toBe("true");
    expect(formatValue(1.5)).toBe("1.5");
    expect(formatValue(undefined)).toBe("");
  });
});

describe("asStringArray / asNumberArray", () => {
  it("narrows renderable entries and never throws", () => {
    expect(asStringArray(["a", 1, "b"])).toEqual(["a", "b"]);
    expect(asNumberArray([1, "x", 2])).toEqual([1, 2]);
    expect(asStringArray("nope")).toEqual([]);
    expect(asNumberArray(undefined)).toEqual([]);
  });
});

describe("isFieldVisible (conditional display)", () => {
  it("is visible without a show_when hint", () => {
    expect(isFieldVisible(fieldOf("a", "toggle"), {})).toBe(true);
  });

  it("follows the inert presentation scalars deterministically", () => {
    const conditional: FormFieldPayload = {
      ...fieldOf("adjust", "text_short"),
      presentation: { show_when_field: "proceed", show_when_value: "adjust" },
    };
    expect(isFieldVisible(conditional, { proceed: "confirm" })).toBe(false);
    expect(isFieldVisible(conditional, { proceed: "adjust" })).toBe(true);
    expect(isFieldVisible(conditional, {})).toBe(false);
  });
});

describe("isFormSpecPayload", () => {
  it("accepts a minimal /v1 payload", () => {
    expect(isFormSpecPayload(plannedOf([fieldOf("a", "toggle")]).formspec)).toBe(true);
  });

  it("rejects garbage without throwing", () => {
    expect(isFormSpecPayload(null)).toBe(false);
    expect(isFormSpecPayload("form")).toBe(false);
    expect(isFormSpecPayload({ formspec_id: "x", title: "t", fields: [] })).toBe(false);
    expect(
      isFormSpecPayload({ formspec_id: "x", title: "t", fields: [{ field_id: "a", widget: 1, label: "l", value_schema: {} }] }),
    ).toBe(false);
    expect(
      isFormSpecPayload({
        schema: "apx.harness.formspec/v2",
        formspec_id: "x",
        title: "t",
        fields: [fieldOf("a", "toggle")],
      }),
    ).toBe(false);
  });
});
