import { useEffect } from "react";
import { Link } from "react-router-dom";
import { useApiList } from "../../api/useApiList";
import { useSession } from "../session/SessionGate";
import { useI18n } from "../../i18n";

export function PerformanceOrders() {
  const { api } = useSession();
  const { t } = useI18n();
  const { items, state, error, load } = useApiList(() => api.performanceOrders(), "Could not load performance orders");
  useEffect(() => { void load(); }, [api, load]);
  return <section className="page"><div className="page-heading"><div><span className="kicker">DELIVERY / ORDERS</span><h1>{t("page.performanceOrders.title")}</h1><p>{t("page.performanceOrders.copy")}</p></div></div>{state === "loading" && <div className="empty-state"><span className="spinner" />{t("page.performanceOrders.loading")}</div>}{state === "error" && <div className="empty-state error-state"><strong>{error}</strong></div>}{state === "empty" && <div className="empty-state">{t("page.performanceOrders.empty")}</div>}{state === "ready" && items.map((item) => <Link className="detail-card" to={`/performance-orders/${item.id}`} key={item.id}><div className="page-heading"><strong>{item.id}</strong><span className={`status-pill ${item.state === "accepted" ? "ready" : "pending"}`}><i />{item.state}</span></div><p>Version {item.version_id} · {item.assignments.length} segment{item.assignments.length === 1 ? "" : "s"}</p></Link>)}</section>;
}

