import { useState } from "react";
import { ApiError, type ApiClient } from "../../api/client";

export type DiagnosisViewProps = { api: ApiClient; versionId: string; policyId?: string };
type State = "idle" | "submitting" | "ready" | "error" | "forbidden";

export function DiagnosisView({ api, versionId, policyId = "metadata-only" }: DiagnosisViewProps) {
  const [state, setState] = useState<State>("idle");
  const [value, setValue] = useState<Record<string, unknown> | null>(null);
  const [message, setMessage] = useState("");
  const diagnose = async () => {
    setState("submitting");
    setMessage("");
    try {
      setValue(await api.diagnose(versionId, policyId));
      setState("ready");
    } catch (reason) {
      const forbidden = reason instanceof ApiError && (reason.status === 401 || reason.status === 403);
      setState(forbidden ? "forbidden" : "error");
      setMessage(reason instanceof Error ? reason.message : "Could not diagnose version");
    }
  };
  return <div className="diagnosis-view" aria-live="polite"><button className="quiet-button" onClick={() => void diagnose()} disabled={state === "submitting"}>{state === "submitting" ? "Reading facts…" : "Run metadata diagnosis"}</button>{state === "ready" && value && <pre className="result-json diagnosis-json">{JSON.stringify(value, null, 2)}</pre>}{(state === "error" || state === "forbidden") && <span className="form-error" role="alert">{message}</span>}</div>;
}
