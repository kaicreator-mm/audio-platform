import { useEffect } from "react";
import { Link } from "react-router-dom";
import { useApiList } from "../../api/useApiList";
import { useSession } from "../session/SessionGate";

export function Operators() {
  const { api } = useSession();
  const { items, state, error, load } = useApiList(() => api.operators("?limit=100"), "Could not load operators");
  useEffect(() => { void load(); }, [api, load]);
  return <section className="page"><div className="page-heading"><div><span className="kicker">04 / PEOPLE</span><h1>Operators</h1><p>Identity status and role are owned by the internal access store.</p></div></div>{state === "loading" && <div className="empty-state"><span className="spinner" />Reading operators…</div>}{state === "error" && <div className="empty-state error-state"><strong>Could not load operators.</strong><span>{error}</span></div>}{state === "empty" && <div className="empty-state">No operator records.</div>}{state === "ready" && <div className="operator-grid">{items.map((item) => <Link className="operator-card" to={`/operators/${item.id}`} key={item.id}><span className="avatar">{item.display_name.slice(0, 1)}</span><div><strong>{item.display_name}</strong><small>{item.id}</small></div><span className="role-tag">{item.role}</span></Link>)}</div>}</section>;
}
