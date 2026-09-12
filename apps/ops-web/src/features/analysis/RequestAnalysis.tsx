import { useState } from "react";
import { ApiError, type ApiClient } from "../../api/client";

export type RequestAnalysisProps = {
  api: ApiClient;
  songId: string;
  inputVersionId: string;
  analyzerKind?: string;
  parameters?: Record<string, unknown>;
  onQueued?: (jobId: string) => void;
};

type State = "idle" | "submitting" | "succeeded" | "error" | "forbidden";

export function RequestAnalysis({ api, songId, inputVersionId, analyzerKind = "media.metadata", parameters = {}, onQueued }: RequestAnalysisProps) {
  const [state, setState] = useState<State>("idle");
  const [message, setMessage] = useState("");
  const submit = async () => {
    setState("submitting");
    setMessage("");
    try {
      const receipt = await api.analyze(songId, inputVersionId, analyzerKind, parameters);
      setState("succeeded");
      setMessage(`Job ${receipt.job_id.slice(0, 16)} queued.`);
      onQueued?.(receipt.job_id);
    } catch (reason) {
      const forbidden = reason instanceof ApiError && (reason.status === 401 || reason.status === 403);
      setState(forbidden ? "forbidden" : "error");
      setMessage(reason instanceof Error ? reason.message : "Could not queue analysis");
    }
  };
  return <div className="inline-actions" aria-live="polite"><button className="secondary-button" onClick={() => void submit()} disabled={state === "submitting"}>{state === "submitting" ? "Analyzing…" : "Analyze metadata"}</button>{message && <span className={state === "error" || state === "forbidden" ? "form-error" : "card-detail"} role={state === "error" || state === "forbidden" ? "alert" : undefined}>{message}</span>}</div>;
}
