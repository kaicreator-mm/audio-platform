/**
 * Answer-set state for one planned form (P0-11 hosts this hook, P0-10 keeps it
 * next to the renderer). Initial state = the planner's recommended values, so
 * the operator accepts / modifies precomputed professional choices instead of
 * typing into an empty form (PRD UX-03). The hook holds VALUES only — it never
 * validates; the server decides validity at submission time.
 */
import { useCallback, useMemo, useState } from "react";
import { initialFormValues, type PlannedFormPayload } from "./formspec";

export type PlannedFormState = {
  values: Record<string, unknown>;
  /** Replace the whole answer set (controlled host state). */
  setValues: (values: Record<string, unknown>) => void;
  setValue: (fieldId: string, value: unknown) => void;
  /** Omit a field from the answer set (e.g. emptied number input). */
  clearValue: (fieldId: string) => void;
  /** Restore one field to the recommended value (or clear it if none). */
  resetValue: (fieldId: string) => void;
  /** Restore the initial recommended answer set. */
  resetAll: () => void;
};

export function usePlannedFormValues(planned: PlannedFormPayload): PlannedFormState {
  const [values, setValues] = useState<Record<string, unknown>>(() => initialFormValues(planned));
  const initial = useMemo(() => initialFormValues(planned), [planned]);
  const setValue = useCallback(
    (fieldId: string, value: unknown) => setValues((previous) => ({ ...previous, [fieldId]: value })),
    [],
  );
  const clearValue = useCallback(
    (fieldId: string) =>
      setValues((previous) => {
        const next = { ...previous };
        delete next[fieldId];
        return next;
      }),
    [],
  );
  const resetValue = useCallback(
    (fieldId: string) =>
      setValues((previous) => {
        const next = { ...previous };
        if (fieldId in initial) next[fieldId] = initial[fieldId];
        else delete next[fieldId];
        return next;
      }),
    [initial],
  );
  const resetAll = useCallback(() => setValues(initial), [initial]);
  return { values, setValues, setValue, clearValue, resetValue, resetAll };
}
