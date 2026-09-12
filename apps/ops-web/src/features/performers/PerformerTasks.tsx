import { useEffect } from "react";
import { useApiList } from "../../api/useApiList";
import { useSession } from "../session/SessionGate";
import { useI18n } from "../../i18n";

export function PerformerTasks() {
  const { api } = useSession();
  const { t } = useI18n();
  const { items, state, error, load } = useApiList(() => api.performerTasks(), "Could not load performer tasks");
  useEffect(() => { void load(); }, [api, load]);
  return <section className="page"><div className="page-heading"><div><span className="kicker">DELIVERY / PERFORMERS</span><h1>{t("page.performers.title")}</h1><p>{t("page.performers.copy")}</p></div></div>{state === "loading" && <div className="empty-state"><span className="spinner" />Reading performer tasks…</div>}{error && <div className="notice error"><span className="notice-mark">!</span><p>{error}</p></div>}{state === "empty" && <div className="empty-state">{t("page.performers.empty")}</div>}{items.map((item) => <article className="detail-card" key={item.id}><div className="page-heading"><strong>{item.performer_ref}</strong><span className="status-pill pending"><i />{item.state}</span></div><p>Song {item.song_id} · evidence {item.rights_evidence_ref}</p></article>)}</section>;
}

