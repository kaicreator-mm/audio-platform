import { useEffect } from "react";
import { useApiList } from "../../api/useApiList";
import { useSession } from "../session/SessionGate";
import { useI18n } from "../../i18n";

export function BenchmarkStatus() {
  const { api } = useSession();
  const { t } = useI18n();
  const { items, state, error, load } = useApiList(() => api.benchmarks("?limit=100"), "Could not load benchmark profiles");
  useEffect(() => { void load(); }, [api, load]);

  return <section className="page">
    <div className="page-heading split"><div><span className="kicker">09 / BENCHMARKS</span><h1>{t("page.benchmarks.title")}</h1><p>{t("page.benchmarks.copy")}</p></div><button className="secondary-button" onClick={() => void load()} disabled={state === "loading"}>Refresh profiles</button></div>
    {state === "loading" && <div className="empty-state"><span className="spinner" />Reading profiles…</div>}
    {state === "error" && <div className="empty-state error-state"><strong>Could not read benchmark profiles.</strong><span>{error}</span></div>}
    {state === "empty" && <div className="benchmark-card"><span className="status-pill pending"><i />unknown</span><div><strong>No measured profiles</strong><small>Evidence required · no scores invented</small></div></div>}
    {state === "ready" && <div className="benchmark-stack">{items.map((profile) => <article className="benchmark-card" key={profile.profile_id}><span className={`status-pill ${profile.status === "passed" ? "ready" : "pending"}`}><i />{profile.status}</span><div><strong>{profile.profile_id}</strong><small>{profile.evidence_ref ? `evidence ${profile.evidence_ref}` : "Evidence required · no scores invented"}</small></div></article>)}</div>}
  </section>;
}
