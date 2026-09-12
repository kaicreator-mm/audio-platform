import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { ApiError } from "../../api/client";
import type { PerformanceOrder } from "../../api/generated";
import { useSession } from "../session/SessionGate";
import { useI18n } from "../../i18n";

export function PerformanceOrderDetail() {
  const { api } = useSession();
  const { t } = useI18n();
  const { orderId } = useParams();
  const [item, setItem] = useState<PerformanceOrder | null>(null);
  const [error, setError] = useState("");
  useEffect(() => {
    if (!orderId) return;
    void api.performanceOrder(orderId).then(setItem).catch((value) => setError(value instanceof ApiError ? value.message : "Could not load performance order"));
  }, [api, orderId]);
  if (error) return <section className="page"><div className="empty-state error-state"><strong>{error}</strong></div></section>;
  if (!item) return <section className="page"><div className="empty-state"><span className="spinner" />{t("page.performanceOrders.loading")}</div></section>;
  return <section className="page"><Link to="/performance-orders" className="back-link">← {t("page.performanceOrders.back")}</Link><div className="page-heading"><div><span className="kicker">PERFORMANCE ORDER</span><h1>{item.id}</h1><p>Version {item.version_id} · {item.created_by}</p></div><span className="status-pill pending"><i />{item.state}</span></div><div className="detail-card"><div className="card-label">ASSIGNMENTS</div>{item.assignments.length ? item.assignments.map((assignment, index) => <div className="dependency" key={`${item.id}-${index}`}><span>{assignment.role}</span><strong>{assignment.source}</strong></div>) : <p className="card-detail">No segments assigned yet.</p>}<p className="card-detail">State transitions are optimistic-concurrency protected and audited by the API.</p></div></section>;
}

