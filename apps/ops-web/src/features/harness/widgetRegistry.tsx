/**
 * Widget registry — the single mapping between a frozen `FormWidget` name and
 * its deterministic React implementation (RJSF-style registry layering, kept
 * to this project's own design system). Anything outside the allowlist has NO
 * entry, so an unknown widget renders an explicit safe failure upstream and
 * never a permissive fallback.
 */
import type { ComponentType } from "react";
import { isKnownWidget, type FormFieldPayload, type FormWidgetName } from "./formspec";
import {
  ChoiceGroup,
  ExplanationWidget,
  NumberWidget,
  RangeWidget,
  ReferencePickerWidget,
  RiskNoticeWidget,
  TagPickerWidget,
  TextShortWidget,
  ToggleWidget,
  WaveformRegionWidget,
  type WidgetProps,
} from "./FormWidgets";

const REGISTRY: Record<FormWidgetName, ComponentType<WidgetProps>> = {
  single_select: (props) => <ChoiceGroup {...props} multi={false} />,
  multi_select: (props) => <ChoiceGroup {...props} multi={true} />,
  comparison: (props) => <ChoiceGroup {...props} multi={false} variant="comparison" />,
  decision_table: (props) => <ChoiceGroup {...props} multi={false} variant="decision" />,
  toggle: ToggleWidget,
  number: NumberWidget,
  range: RangeWidget,
  tag_picker: TagPickerWidget,
  asset_picker: ReferencePickerWidget,
  version_picker: ReferencePickerWidget,
  reference_picker: ReferencePickerWidget,
  waveform_region: WaveformRegionWidget,
  text_short: TextShortWidget,
  explanation: ExplanationWidget,
  risk_notice: RiskNoticeWidget,
};

/** The allowlisted implementation, or null when the widget is unknown. */
export function widgetFor(field: FormFieldPayload): ComponentType<WidgetProps> | null {
  return isKnownWidget(field.widget) ? REGISTRY[field.widget] : null;
}
