import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { ApiError } from "../../api/client";
import { useSession } from "../session/SessionGate";

type AnalysisPayload = { asset_id: string; items: Record<string, unknown>[] };

export function AnalysisInspector() {
  const { assetId } = useParams();
  const { api } = useSession();
  const [state, setState] = useState<"idle" | "loading" | "ready" | "empty" | "error">("idle");
  const [payload, setPayload] = useState<AnalysisPayload | null>(null);
  const [message, setMessage] = useState("");

  useEffect(() => {
    if (!assetId) return;
    setState("loading");
    void api.assetAnalysis(assetId).then((value) => {
      setPayload(value);
      setState(value.items.length ? "ready" : "empty");
    }).catch((reason) => {
      setMessage(reason instanceof ApiError ? reason.message : "Could not load analysis");
      setState("error");
    });
  }, [api, assetId]);

  return <section className="page">
    <Link to="/songs" className="back-link">← Library</Link>
    <div className="page-heading"><div><span className="kicker">ANALYSIS / INSPECTOR</span><h1>Factual analysis</h1><p>Persisted observations are shown with their artifact and content-hash provenance.</p></div></div>
    {state === "loading" || state === "idle" ? <div className="empty-state"><span className="spinner" />Reading analysis…</div> : null}
    {state === "error" ? <div className="empty-state error-state"><strong>{message}</strong></div> : null}
    {state === "empty" ? <div className="empty-state"><strong>No analysis artifacts yet.</strong><span>Run metadata analysis from the song page, then refresh this inspector.</span></div> : null}
    {state === "ready" && payload ? <div className="analysis-artifacts">{payload.items.map((item, index) => <article className="detail-card" key={String(item.id ?? index)}><div className="card-label">ARTIFACT {String(index + 1).padStart(2, "0")}</div><dl className="facts"><div><dt>Type</dt><dd>{String(item.type ?? item.kind ?? "unknown")}</dd></div><div><dt>Producer</dt><dd>{String(item.producer ?? "local")}</dd></div><div><dt>Payload hash</dt><dd className="hash">{String(item.payload_hash ?? "unknown")}</dd></div></dl>{item.result ? <pre className="result-json">{JSON.stringify(item.result, null, 2)}</pre> : <div className="notice compact"><span className="notice-mark">i</span><p>Artifact payload is unavailable; metadata remains truthful.</p></div>}</article>)}</div> : null}
  </section>;
}


