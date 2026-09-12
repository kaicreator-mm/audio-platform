import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { ApiError } from "../../api/client";
import type { EvalRun } from "../../api/generated";
import { useSession } from "../session/SessionGate";

type ViewState = "loading" | "ready" | "error" | "forbidden";

export function EvalRunDetail() {
  const { runId } = useParams();
  const { api } = useSession();
  const [run, setRun] = useState<EvalRun | null>(null);
  const [state, setState] = useState<ViewState>("loading");
  const [error, setError] = useState("");
  useEffect(() => {
    if (!runId) { setState("error"); setError("Run ID is missing"); return; }
    setState("loading");
    api.evalRun(runId).then((value) => { setRun(value); setState("ready"); }).catch((reason) => {
      setState(reason instanceof ApiError && (reason.status === 401 || reason.status === 403) ? "forbidden" : "error");
      setError(reason instanceof Error ? reason.message : "Could not load evaluation run");
    });
  }, [api, runId]);
  return <section className="page"><Link to="/eval" className="back-link">← Evaluation</Link><div className="page-heading"><div><span className="kicker">EVAL RUN / {runId ?? "unknown"}</span><h1>{run?.spec_id ?? "Evaluation detail"}</h1><p>Run identity and objective coverage are durable; pass status remains evidence-backed.</p></div>{run && <span className={`status-pill ${run.passed === true ? "ready" : "pending"}`}><i />{run.passed === true ? "passed" : run.state}</span>}</div>{state === "loading" && <div className="empty-state"><span className="spinner" />Reading evaluation run…</div>}{state === "forbidden" && <div className="empty-state error-state"><strong>Evaluation detail is forbidden.</strong><span>{error}</span></div>}{state === "error" && <div className="empty-state error-state"><strong>Could not load evaluation run.</strong><span>{error}</span></div>}{state === "ready" && run && <div className="detail-card"><dl className="facts"><div><dt>Candidate</dt><dd>{run.candidate}</dd></div><div><dt>Dataset hash</dt><dd className="hash">{run.dataset_hash}</dd></div><div><dt>Spec hash</dt><dd className="hash">{run.spec_hash}</dd></div><div><dt>Created</dt><dd>{new Date(run.created_at).toLocaleString()}</dd></div><div><dt>Closed</dt><dd>{run.closed_at ? new Date(run.closed_at).toLocaleString() : "—"}</dd></div></dl>{run.objectives?.length ? <><div className="card-label version-assets-label">OBJECTIVES</div><div className="version-list">{run.objectives.map((objective) => <div className="version-row" key={objective.metric_id}><strong>{objective.metric_id}</strong><small>coverage {objective.required_coverage} · raters {objective.required_raters}</small></div>)}</div></> : <div className="empty-inline">No objective records attached.</div>}{run.result && <pre className="result-json">{JSON.stringify(run.result, null, 2)}</pre>}</div>}</section>;
}


