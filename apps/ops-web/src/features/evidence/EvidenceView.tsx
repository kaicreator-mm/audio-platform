import { useEffect } from "react";
import { Link } from "react-router-dom";
import { useApiList } from "../../api/useApiList";
import { useSession } from "../session/SessionGate";
import { useI18n } from "../../i18n";

export function EvidenceView() {
  const { api } = useSession();
  const { t } = useI18n();
  const { items, state, error, load } = useApiList(() => api.evidence("?limit=100"), "Could not load evidence");
  useEffect(() => { void load(); }, [api, load]);

  return <section className="page">
    <div className="page-heading split"><div><span className="kicker">08 / PROVENANCE</span><h1>{t("page.evidence.title")}</h1><p>{t("page.evidence.copy")}</p></div><button className="secondary-button" onClick={() => void load()} disabled={state === "loading"}>Refresh ledger</button></div>
    <div className="notice"><span className="notice-mark">i</span><p>Unknown is a valid state; it is not a failure or a success. Evidence exports remain unavailable until a durable, accepted record is attached.</p></div>
    {state === "loading" && <div className="empty-state"><span className="spinner" />Reading evidence…</div>}
    {state === "error" && <div className="empty-state error-state"><strong>Could not read evidence.</strong><span>{error}</span></div>}
    {state === "empty" && <div className="empty-state"><span className="empty-glyph">▱</span><strong>No evidence records.</strong><span>Attach an accepted, hashed evidence record through the gated evaluation workflow.</span></div>}
    {state === "ready" && <div className="evidence-stack">{items.map((item, index) => <article className="evidence-card" key={`${item.run_id}-${index}`}><div className="evidence-icon">▱</div><div><div className="evidence-heading"><strong>{String(item.spec_id ?? "evidence bundle")}</strong><span className="status-pill ready"><i />{String(item.status ?? "recorded")}</span></div><small className="hash">run <Link to={`/evidence/${item.run_id}`}>{item.run_id}</Link></small><div className="gate-caption">Exact source and hash retained by the evidence ledger</div></div></article>)}</div>}
  </section>;
}
