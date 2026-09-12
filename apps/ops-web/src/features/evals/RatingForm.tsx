import { useState } from "react";
import { ApiError, type ApiClient } from "../../api/client";

export type RatingFormProps = { api: ApiClient; runId: string; itemId: string; metricId: string; onSubmitted?: () => void };
type State = "idle" | "submitting" | "succeeded" | "error" | "forbidden";

export function RatingForm({ api, runId, itemId, metricId, onSubmitted }: RatingFormProps) {
  const [value, setValue] = useState("");
  const [state, setState] = useState<State>("idle");
  const [message, setMessage] = useState("");
  const submit = async (event: React.FormEvent) => {
    event.preventDefault();
    const number = Number(value);
    if (!Number.isFinite(number)) {
      setState("error");
      setMessage("Enter a numeric rating.");
      return;
    }
    setState("submitting");
    setMessage("");
    try {
      await api.submitRating(runId, { itemId, metricId, value: number });
      setState("succeeded");
      setMessage("Rating recorded.");
      onSubmitted?.();
    } catch (reason) {
      const forbidden = reason instanceof ApiError && (reason.status === 401 || reason.status === 403);
      setState(forbidden ? "forbidden" : "error");
      setMessage(reason instanceof Error ? reason.message : "Could not submit rating");
    }
  };
  return <form className="rating-form" onSubmit={(event) => void submit(event)} aria-live="polite"><label className="select-label">Rating<input type="number" min="0" max="10" step="0.1" value={value} onChange={(event) => setValue(event.target.value)} required disabled={state === "submitting"} /></label><button className="primary-button" disabled={state === "submitting"}>{state === "submitting" ? "Saving…" : "Submit rating"}</button>{message && <span className={state === "error" || state === "forbidden" ? "form-error" : "card-detail"} role={state === "error" || state === "forbidden" ? "alert" : undefined}>{message}</span>}</form>;
}
