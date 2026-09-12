import { useState } from "react";
import { ApiError, type ApiClient } from "../../api/client";
import type { Asset, UploadPart, UploadSession, Version } from "../../api/generated";

export type CompleteImportProps = {
  api: ApiClient;
  session: UploadSession;
  completedParts?: UploadPart[];
  onImported?: (value: { asset: Asset; version: Version }) => void;
};

type State = "idle" | "submitting" | "succeeded" | "error" | "forbidden";

export function CompleteImport({ api, session, completedParts = [], onImported }: CompleteImportProps) {
  const [state, setState] = useState<State>("idle");
  const [message, setMessage] = useState("");
  const submit = async () => {
    if (state === "submitting" || state === "succeeded") return;
    setState("submitting");
    setMessage("Verifying the immutable object and importing it into the version graph…");
    try {
      const value = await api.importUpload(session.upload_id, completedParts);
      setState("succeeded");
      setMessage(`Imported ${value.asset.id}.`);
      onImported?.(value);
    } catch (reason) {
      const forbidden = reason instanceof ApiError && (reason.status === 401 || reason.status === 403);
      setState(forbidden ? "forbidden" : "error");
      setMessage(reason instanceof Error ? reason.message : "Could not import upload");
    }
  };
  return <div className="complete-import" aria-live="polite"><button className="secondary-button" onClick={() => void submit()} disabled={state === "submitting" || state === "succeeded"}>{state === "submitting" ? "Importing…" : state === "succeeded" ? "Imported" : "Import verified upload"}</button>{message && <span className={state === "error" || state === "forbidden" ? "form-error" : "card-detail"} role={state === "error" || state === "forbidden" ? "alert" : undefined}>{message}</span>}</div>;
}
