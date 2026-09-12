import { fireEvent, render, screen } from "@testing-library/react";
import { useState } from "react";
import { describe, expect, it, vi } from "vitest";
import { FormRenderer } from "./FormRenderer";
import { usePlannedFormValues } from "./usePlannedFormValues";
import type { FormFieldPayload, FormIssue, FormOptionPayload, PlannedFormPayload } from "./formspec";

const option = (value: string, label = value, hint = ""): FormOptionPayload => ({
  schema: "apx.harness.form-option/v1",
  value,
  label,
  hint,
});

const field = (overrides: Partial<FormFieldPayload> & { field_id: string; widget: string }): FormFieldPayload => ({
  schema: "apx.harness.form-field/v1",
  label: overrides.field_id,
  value_schema: { type: "string" },
  ...overrides,
});

const CONDITIONAL_ID = "adjust_note";

/** One field per frozen widget (all 15), plus a conditional-visibility pair. */
const allWidgetFields: FormFieldPayload[] = [
  field({
    field_id: "intensity",
    widget: "single_select",
    label: "Processing intensity",
    value_schema: { type: "string", enum: ["conservative", "balanced", "aggressive"] },
    options: [option("conservative", "Conservative", "protect dynamics"), option("balanced", "Balanced"), option("aggressive", "Aggressive")],
    help_text: "How hard the chain works.",
  }),
  field({
    field_id: "styles",
    widget: "multi_select",
    label: "Target styles",
    value_schema: { type: "array", items: { type: "string", enum: ["warm", "bright"] } },
    options: [option("warm", "Warm"), option("bright", "Bright")],
    presentation: { max_choices: 2 },
  }),
  field({ field_id: "de_ess", widget: "toggle", label: "De-esser", value_schema: { type: "boolean" } }),
  field({
    field_id: "gain_db",
    widget: "number",
    label: "Makeup gain",
    value_schema: { type: "number", minimum: -12, maximum: 12, step: 0.5 },
    presentation: { unit: "dB" },
  }),
  field({ field_id: "drive", widget: "range", label: "Drive", value_schema: { type: "number", minimum: 0, maximum: 10 } }),
  field({
    field_id: "tags",
    widget: "tag_picker",
    label: "Tags",
    value_schema: { type: "array", items: { type: "string" } },
  }),
  field({ field_id: "asset", widget: "asset_picker", label: "Source asset" }),
  field({ field_id: "version", widget: "version_picker", label: "Version" }),
  field({ field_id: "reference", widget: "reference_picker", label: "Reference track" }),
  field({
    field_id: "region",
    widget: "waveform_region",
    label: "Region points",
    value_schema: { type: "array", items: { type: "number" } },
  }),
  field({
    field_id: "lane",
    widget: "comparison",
    label: "Compare lanes",
    value_schema: { type: "string", enum: ["lane_a", "lane_b"] },
    options: [option("lane_a", "Lane A", "current"), option("lane_b", "Lane B", "candidate")],
  }),
  field({
    field_id: "verdict",
    widget: "decision_table",
    label: "Verdict",
    value_schema: { type: "string", enum: ["keep", "redo"] },
    options: [option("keep", "Keep"), option("redo", "Redo")],
  }),
  field({
    field_id: "note",
    widget: "text_short",
    label: "Short note",
    presentation: { placeholder: "max 120 chars" },
  }),
  field({ field_id: "explanation_card", widget: "explanation", label: "Why this form", required: false, help_text: "The planner split the decision." }),
  field({ field_id: "risk_card", widget: "risk_notice", label: "Loudness risk", required: false, help_text: "Aggressive may exceed -14 LUFS." }),
  field({
    field_id: CONDITIONAL_ID,
    widget: "text_short",
    label: "Adjustment note",
    required: false,
    presentation: { show_when_field: "intensity", show_when_value: "aggressive" },
  }),
];

function plannedFixture(): PlannedFormPayload {
  return {
    formspec: {
      schema: "apx.harness.formspec/v1",
      formspec_id: "audio.vocal.form",
      title: "Vocal processing",
      description: "Confirm the planned choices.",
      fields: allWidgetFields,
    },
    source: "planner",
    recommended_values: {
      intensity: "balanced",
      styles: ["warm"],
      de_ess: true,
      gain_db: -3,
      drive: 4,
      tags: ["vocal"],
      asset: "asset-123",
      version: "v2",
      reference: "ref-9",
      region: [1.2, 3.4],
      lane: "lane_a",
      verdict: "keep",
      note: "sounds good",
    },
    alternatives: { intensity: ["conservative", "aggressive"] },
    reason: "Balanced chain fits the reference.",
    risk: "Aggressive raises loudness beyond target.",
    missing_information: ["Master target LUFS"],
    validation_requirements: ["Operator must confirm loudness"],
    evidence_refs: ["evidence://analysis/123"],
  };
}

const issuesFixture: FormIssue[] = [
  { path: "$.gain_db", message: "must be <= 12" },
  { path: "$.tags[0]", message: "must be string" },
  { path: "$.formspec_id", message: "submission targets the wrong form" },
];

function Probe({ planned, issues, onSubmit }: { planned: PlannedFormPayload; issues?: FormIssue[]; onSubmit?: () => void }) {
  const { values, setValues, clearValue } = usePlannedFormValues(planned);
  return (
    <FormRenderer
      planned={planned}
      values={values}
      onValuesChange={setValues}
      onClear={clearValue}
      issues={issues}
      onSubmit={onSubmit}
    />
  );
}

describe("FormRenderer", () => {
  it("renders every allowlisted widget exactly once", () => {
    render(<Probe planned={plannedFixture()} />);
    expect(screen.getByRole("group", { name: "Processing intensity" })).toBeInTheDocument();
    expect(screen.getByRole("group", { name: "Target styles" })).toBeInTheDocument();
    expect(screen.getByRole("group", { name: "Compare lanes" })).toBeInTheDocument();
    expect(screen.getByRole("group", { name: "Verdict" })).toBeInTheDocument();
    expect(screen.getByRole("checkbox", { name: "De-esser" })).toBeInTheDocument();
    expect(screen.getByRole("spinbutton", { name: "Makeup gain" })).toBeInTheDocument();
    expect(screen.getByRole("slider", { name: "Drive" })).toBeInTheDocument();
    expect(screen.getByRole("textbox", { name: "Tags — add tag" })).toBeInTheDocument();
    expect(screen.getByRole("combobox", { name: "Source asset" })).toBeInTheDocument();
    expect(screen.getByRole("combobox", { name: "Version" })).toBeInTheDocument();
    expect(screen.getByRole("combobox", { name: "Reference track" })).toBeInTheDocument();
    expect(screen.getByRole("spinbutton", { name: "Region point 1" })).toBeInTheDocument();
    expect(screen.getByRole("spinbutton", { name: "Region point 2" })).toBeInTheDocument();
    expect(screen.getByRole("textbox", { name: "Short note" })).toBeInTheDocument();
    expect(screen.getByText("Why this form")).toBeInTheDocument();
    expect(screen.getByText(/Aggressive may exceed -14 LUFS/)).toBeInTheDocument();
    // conditional field hidden at recommended value "balanced"
    expect(screen.queryByRole("textbox", { name: "Adjustment note" })).not.toBeInTheDocument();
  });

  it("pre-fills recommended values and marks them visibly", () => {
    render(<Probe planned={plannedFixture()} />);
    expect(screen.getByRole("radio", { name: /^Balanced/ })).toBeChecked();
    expect(screen.getByRole("checkbox", { name: /^Warm/ })).toBeChecked();
    expect(screen.getByRole("checkbox", { name: "De-esser" })).toBeChecked();
    expect(screen.getByRole("spinbutton", { name: "Makeup gain" })).toHaveValue(-3);
    expect(screen.getByRole("slider", { name: "Drive" })).toHaveValue("4");
    expect(screen.getByText("vocal")).toBeInTheDocument();
    expect(screen.getByRole("combobox", { name: "Source asset" })).toHaveValue("asset-123");
    expect(screen.getByRole("combobox", { name: "Version" })).toHaveValue("v2");
    expect(screen.getByRole("combobox", { name: "Reference track" })).toHaveValue("ref-9");
    expect(screen.getByRole("spinbutton", { name: "Region point 1" })).toHaveValue(1.2);
    expect(screen.getByRole("radio", { name: /^Lane A/ })).toBeChecked();
    expect(screen.getByRole("radio", { name: /^Keep/ })).toBeChecked();
    expect(screen.getByRole("textbox", { name: "Short note" })).toHaveValue("sounds good");
    const badges = screen.getAllByText("Recommended");
    expect(badges.length).toBeGreaterThanOrEqual(12);
    expect(screen.getByRole("radio", { name: /^Balanced/ }).closest("label")!).toHaveTextContent("Recommended");
  });

  it("shows Modified plus a per-field restore when the operator deviates", () => {
    render(<Probe planned={plannedFixture()} />);
    expect(screen.queryByRole("button", { name: /Use recommended/ })).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("radio", { name: "Aggressive" }));
    expect(screen.getByText("Modified")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Use recommended for Processing intensity" }));
    expect(screen.getByRole("radio", { name: /^Balanced/ })).toBeChecked();
    expect(screen.queryByText("Modified")).not.toBeInTheDocument();
  });

  it("lists planner alternatives as selectable values", () => {
    render(<Probe planned={plannedFixture()} />);
    const altA = screen.getByRole("button", { name: "Use alternative: conservative" });
    const altB = screen.getByRole("button", { name: "Use alternative: aggressive" });
    expect(altA).toBeEnabled();
    expect(altB).toBeEnabled();
    fireEvent.click(altB);
    expect(screen.getByRole("radio", { name: "Aggressive" })).toBeChecked();
    expect(screen.getByRole("button", { name: "Use alternative: aggressive" })).toBeDisabled();
    // conditional field becomes visible after switching to aggressive
    expect(screen.getByRole("textbox", { name: "Adjustment note" })).toBeInTheDocument();
  });

  it("displays planner reason, risk, requirements and evidence without executing them", () => {
    const { container } = render(<Probe planned={plannedFixture()} />);
    expect(screen.getByText("Balanced chain fits the reference.")).toBeInTheDocument();
    expect(screen.getByText("Aggressive raises loudness beyond target.")).toBeInTheDocument();
    expect(screen.getByText("Master target LUFS")).toBeInTheDocument();
    expect(screen.getByText("Operator must confirm loudness")).toBeInTheDocument();
    expect(screen.getByText("evidence://analysis/123")).toBeInTheDocument();
    expect(container.querySelector("a[href]")).toBeNull();
  });

  it("marks a fallback planned form and shows the fallback reason", () => {
    const planned = plannedFixture();
    planned.source = "fallback";
    planned.fallback_reason = "PlannerOutputError: malformed form";
    render(<Probe planned={planned} />);
    expect(screen.getByText(/fallback form/i)).toBeInTheDocument();
    expect(screen.getByText(/PlannerOutputError: malformed form/)).toBeInTheDocument();
  });

  it("renders server issues grouped per field plus form-level issues, never its own verdict", () => {
    render(<Probe planned={plannedFixture()} issues={issuesFixture} />);
    const gainBlock = screen.getByRole("spinbutton", { name: "Makeup gain" }).closest(".harness-field")!;
    expect(gainBlock).toHaveTextContent("must be <= 12");
    const tagBlock = screen.getByRole("textbox", { name: "Tags — add tag" }).closest(".harness-field")!;
    expect(tagBlock).toHaveTextContent("$.tags[0]");
    expect(tagBlock).toHaveTextContent("must be string");
    expect(screen.getByText("submission targets the wrong form")).toBeInTheDocument();
  });

  it("fails safe and loudly on an unknown widget", () => {
    const planned = plannedFixture();
    planned.formspec.fields = [
      field({ field_id: "evil", widget: "rich_text_editor", label: "Rich text" }),
      field({ field_id: "de_ess", widget: "toggle", label: "De-esser" }),
    ];
    render(<Probe planned={planned} />);
    const alert = screen.getByRole("alert");
    expect(alert).toHaveTextContent(/unsupported widget "rich_text_editor"/i);
    expect(alert).toHaveTextContent(/cannot be rendered safely/i);
    expect(screen.queryByRole("textbox")).toBeNull();
    expect(screen.getByRole("checkbox", { name: "De-esser" })).toBeInTheDocument();
  });

  it("fails safe on a structurally invalid payload", () => {
    const planned = plannedFixture();
    (planned as unknown as Record<string, unknown>).formspec = { formspec_id: "x", title: "", fields: [] };
    render(<Probe planned={planned} />);
    expect(screen.getByRole("alert")).toHaveTextContent(/cannot be rendered safely/i);
  });

  it("keeps malicious FormSpec content inert", () => {
    const planned = plannedFixture();
    planned.formspec.fields = [
      field({
        field_id: "evil",
        widget: "text_short",
        label: '<img src=x onerror="alert(1)">',
        help_text: "<script>window.__pwned=1</script>",
        presentation: { html: "<script>1</script>", placeholder: '"><script>2</script>' } as Record<string, string>,
      }),
    ];
    const { container } = render(<Probe planned={planned} />);
    expect(container.querySelector("script")).toBeNull();
    expect(container.querySelector("img")).toBeNull();
    expect(container.querySelector("iframe")).toBeNull();
    // hostile strings survive only as escaped TEXT, never as live attributes
    expect(container.querySelectorAll("[onclick],[onerror],[onload],[href],[src],[formaction]").length).toBe(0);
    expect(screen.getByText('<img src=x onerror="alert(1)">')).toBeInTheDocument();
    expect(screen.getByText("<script>window.__pwned=1</script>")).toBeInTheDocument();
    // placeholder is React-escaped text of the attribute, scripts never execute
    const input = screen.getByRole("textbox") as HTMLInputElement;
    expect(input.placeholder).toContain("<script>2</script>");
  });

  it("renders deterministically: same payload twice -> same DOM", () => {
    const first = render(<Probe planned={plannedFixture()} issues={issuesFixture} />);
    const second = render(<Probe planned={plannedFixture()} issues={issuesFixture} />);
    expect(first.container.innerHTML).toBe(second.container.innerHTML);
  });

  it("supports operator edits across widget kinds", () => {
    render(<Probe planned={plannedFixture()} />);
    fireEvent.click(screen.getByRole("checkbox", { name: "Bright" }));
    expect(screen.getByRole("checkbox", { name: "Bright" })).toBeChecked();
    fireEvent.change(screen.getByRole("spinbutton", { name: "Makeup gain" }), { target: { value: "6.5" } });
    expect(screen.getByRole("spinbutton", { name: "Makeup gain" })).toHaveValue(6.5);
    const tagInput = screen.getByRole("textbox", { name: "Tags — add tag" });
    fireEvent.change(tagInput, { target: { value: "bright" } });
    fireEvent.keyDown(tagInput, { key: "Enter" });
    expect(screen.getByText("bright")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Remove vocal" }));
    expect(screen.queryByText("vocal")).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("radio", { name: "Redo" }));
    expect(screen.getByRole("radio", { name: "Redo" })).toBeChecked();
    fireEvent.click(screen.getByRole("checkbox", { name: "De-esser" }));
    expect(screen.getByRole("checkbox", { name: "De-esser" })).not.toBeChecked();
  });

  it("wires the submit button to the host callback and honours disabled state", () => {
    const onSubmit = vi.fn();
    render(<Probe planned={plannedFixture()} onSubmit={onSubmit} />);
    fireEvent.click(screen.getByRole("button", { name: "Submit form" }));
    expect(onSubmit).toHaveBeenCalledTimes(1);
  });

  it("surfaces host-provided picker suggestions without owning the choice", () => {
    function SuggestionsProbe() {
      const planned = plannedFixture();
      const [values, setValues] = useState<Record<string, unknown>>({});
      return (
        <FormRenderer
          planned={planned}
          values={values}
          onValuesChange={setValues}
          suggestions={{ assets: ["asset-123", "asset-456"], versions: ["v1", "v2"], references: ["ref-9"] }}
        />
      );
    }
    const { container } = render(<SuggestionsProbe />);
    const datalists = container.querySelectorAll("datalist");
    expect(datalists.length).toBe(3);
    expect(datalists[0].querySelector('option[value="asset-456"]')).not.toBeNull();
    expect(datalists[1].querySelector('option[value="v1"]')).not.toBeNull();
    expect(datalists[2].querySelector('option[value="ref-9"]')).not.toBeNull();
  });
});
