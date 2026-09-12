import { useEffect } from "react";
import { Link } from "react-router-dom";
import { useApiList } from "../../api/useApiList";
import { useSession } from "../session/SessionGate";
import { useI18n } from "../../i18n";

export function Operations() {
  const { api } = useSession();
  const { t } = useI18n();
  const { items, state, error, load } = useApiList(() => api.operations("?limit=100"), "Could not load operations");

  useEffect(() => { void load(); }, [api, load]);

  return <section className="page">
      <div className="page-heading split">
      <div><span className="kicker">05 / LINEAGE</span><h1>{t("page.operations.title")}</h1><p>{t("page.operations.copy")}</p></div>
      <button className="secondary-button" onClick={() => void load()} disabled={state === "loading"}>{t("page.operations.refresh")}</button>
    </div>
    {state === "loading" && <div className="empty-state"><span className="spinner" />Reading operations…</div>}
    {state === "error" && <div className="empty-state error-state"><strong>Could not read operations.</strong><span>{error}</span><button className="quiet-button" onClick={() => void load()}>Try again</button></div>}
    {state === "empty" && <div className="empty-state"><span className="empty-glyph">⌘</span><strong>No transform operations yet.</strong><span>Source imports and local metadata analysis are tracked as versions, artifacts, and activities without inventing a transform.</span></div>}
    {state === "ready" && <div className="operation-stack">
      {items.map((operation) => <article className="operation-card" key={operation.id}>
        <div className="operation-icon">⌘</div>
        <div className="operation-main"><div className="operation-heading"><strong>{operation.type}</strong><span className="status-dot succeeded"><i />recorded</span></div><small className="hash"><Link to={`/operations/${operation.id}`}>{operation.id}</Link></small><div className="operation-links"><span>output <Link to={`/versions/${operation.output_version_id}`}>{operation.output_version_id}</Link></span><span>{Object.keys(operation.input_version_ids_by_role ?? {}).length} input(s)</span><span>{new Date(operation.created_at).toLocaleString()}</span></div></div>
      </article>)}
    </div>}
  </section>;
}

