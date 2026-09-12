import { useEffect } from "react";
import { Link } from "react-router-dom";
import { useApiList } from "../../api/useApiList";
import { useSession } from "../session/SessionGate";
import { useI18n } from "../../i18n";

export function EvalRuns() {
  const { api } = useSession();
  const { t } = useI18n();
  const { items, state, error, load } = useApiList(() => api.evalRuns("?limit=100"), "Could not load evaluation runs");
  useEffect(() => { void load(); }, [api, load]);

  return <section className="page">
    <div className="page-heading split"><div><span className="kicker">07 / EVALUATION</span><h1>{t("page.evals.title")}</h1><p>{t("page.evals.copy")}</p></div><button className="secondary-button" onClick={() => void load()} disabled={state === "loading"}>Refresh runs</button></div>
    <div className="notice"><span className="notice-mark">◎</span><p>Native-speaker ratings and calibration are still gated. The console will never turn an unknown result into a pass.</p></div>
    {state === "loading" && <div className="empty-state"><span className="spinner" />Reading evaluation runs…</div>}
    {state === "error" && <div className="empty-state error-state"><strong>Could not read evaluation runs.</strong><span>{error}</span></div>}
    {state === "empty" && <div className="empty-state"><span className="empty-glyph">◌</span><strong>No evaluation runs loaded.</strong><span>Create a structural run through the API, then attach human evidence separately.</span></div>}
    {state === "ready" && <div className="run-stack">{items.map((run) => <article className="run-card" key={run.id}><div className="run-card-heading"><div><strong>{run.spec_id}</strong><small>{run.candidate}</small></div><span className={`status-pill ${run.passed === true ? "ready" : "pending"}`}><i />{run.passed === true ? "passed" : run.state}</span></div><div className="run-facts"><span>run <Link to={`/eval/${run.id}`} className="hash">{run.id}</Link></span><span>dataset <b className="hash">{run.dataset_hash.slice(0, 16)}…</b></span><span>{new Date(run.created_at).toLocaleString()}</span></div><div className="gate-caption">{run.passed === true ? "Evidence-backed result" : "pending human evidence · no score inferred"}</div></article>)}</div>}
  </section>;
}
