import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { ApiError } from "../../api/client";
import type { Evidence } from "../../api/generated";
import { useSession } from "../session/SessionGate";

type ViewState = "loading" | "ready" | "error" | "forbidden";

export function EvidenceDetail() {
  const { runId } = useParams();
  const { api } = useSession();
  const [evidence, setEvidence] = useState<Evidence | null>(null);
  const [state, setState] = useState<ViewState>("loading");
  const [error, setError] = useState("");
  const [exportState, setExportState] = useState<"idle" | "submitting" | "succeeded" | "error">("idle");
  useEffect(() => {
    if (!runId) { setState("error"); setError("Run ID is missing"); return; }
    setState("loading");
    api.evidenceRun(runId).then((value) => { setEvidence(value); setState("ready"); }).catch((reason) => {
      setState(reason instanceof ApiError && (reason.status === 401 || reason.status === 403) ? "forbidden" : "error");
      setError(reason instanceof Error ? reason.message : "Could not load evidence");
    });
  }, [api, runId]);
  const exportBundle = async () => {
    if (!runId || !evidence) return;
    setExportState("submitting");
    try {
      const result = await api.exportEvidence(runId, { specId: typeof evidence.spec_id === "string" ? evidence.spec_id : undefined, specHash: typeof evidence.spec_hash === "string" ? evidence.spec_hash : undefined, candidate: typeof evidence.candidate === "string" ? evidence.candidate : undefined });
      window.open(result.download_url, "_blank", "noopener,noreferrer");
      setExportState("succeeded");
    } catch (reason) {
      setExportState("error");
      setError(reason instanceof Error ? reason.message : "Evidence export unavailable");
    }
  };
  return <section className="page"><Link to="/evidence" className="back-link">← Evidence</Link><div className="page-heading"><div><span className="kicker">EVIDENCE / {runId ?? "unknown"}</span><h1>Evidence bundle</h1><p>Immutable evidence is inspectable by exact run identity and never inferred from an unknown result.</p></div></div>{state === "loading" && <div className="empty-state"><span className="spinner" />Reading evidence…</div>}{state === "forbidden" && <div className="empty-state error-state"><strong>Evidence detail is forbidden.</strong><span>{error}</span></div>}{state === "error" && <div className="empty-state error-state"><strong>Could not load evidence.</strong><span>{error}</span></div>}{state === "ready" && evidence && <div className="detail-card"><dl className="facts"><div><dt>Spec</dt><dd>{String(evidence.spec_id ?? "—")}</dd></div><div><dt>Candidate</dt><dd>{String(evidence.candidate ?? "—")}</dd></div><div><dt>Result hash</dt><dd className="hash">{String(evidence.result_hash ?? "—")}</dd></div><div><dt>Dataset hash</dt><dd className="hash">{String(evidence.dataset_hash ?? "—")}</dd></div><div><dt>Run</dt><dd className="hash">{evidence.run_id}</dd></div></dl><div className="inline-actions"><button className="secondary-button" onClick={() => void exportBundle()} disabled={exportState === "submitting"}>{exportState === "submitting" ? "Preparing…" : "Export evidence"}</button>{exportState === "succeeded" && <span className="card-detail">Download opened in a new tab.</span>}</div>{exportState === "error" && <div className="notice compact error"><span className="notice-mark">!</span><p>{error}</p></div>}<pre className="result-json">{JSON.stringify(evidence, null, 2)}</pre></div>}</section>;
}


