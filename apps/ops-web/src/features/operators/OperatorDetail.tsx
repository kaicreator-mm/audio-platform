import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { ApiError } from "../../api/client";
import type { Operator } from "../../api/generated";
import { useSession } from "../session/SessionGate";

type ViewState = "loading" | "ready" | "error" | "forbidden";

export function OperatorDetail() {
  const { operatorId } = useParams();
  const { api } = useSession();
  const [operator, setOperator] = useState<Operator | null>(null);
  const [state, setState] = useState<ViewState>("loading");
  const [error, setError] = useState("");
  useEffect(() => {
    if (!operatorId) { setState("error"); setError("Operator ID is missing"); return; }
    setState("loading");
    api.operator(operatorId).then((value) => { setOperator(value); setState("ready"); }).catch((reason) => {
      setState(reason instanceof ApiError && (reason.status === 401 || reason.status === 403) ? "forbidden" : "error");
      setError(reason instanceof Error ? reason.message : "Could not load operator");
    });
  }, [api, operatorId]);
  return <section className="page"><Link to="/operators" className="back-link">← Operators</Link><div className="page-heading"><div><span className="kicker">OPERATOR / {operatorId ?? "unknown"}</span><h1>{operator?.display_name ?? "Operator detail"}</h1><p>Identity is read from the internal access store; this page never exposes token material.</p></div>{operator && <span className={`status-pill ${operator.disabled ? "pending" : "ready"}`}><i />{operator.disabled ? "disabled" : "active"}</span>}</div>{state === "loading" && <div className="empty-state"><span className="spinner" />Reading operator…</div>}{state === "forbidden" && <div className="empty-state error-state"><strong>Operator detail is forbidden.</strong><span>{error}</span></div>}{state === "error" && <div className="empty-state error-state"><strong>Could not load operator.</strong><span>{error}</span></div>}{state === "ready" && operator && <div className="detail-card"><dl className="facts"><div><dt>Handle</dt><dd>{operator.handle ?? "—"}</dd></div><div><dt>Role</dt><dd>{operator.role}</dd></div><div><dt>Revision</dt><dd>{operator.revision ?? "—"}</dd></div><div><dt>Operator ID</dt><dd className="hash">{operator.id}</dd></div><div><dt>Created</dt><dd>{operator.created_at ? new Date(operator.created_at).toLocaleString() : "—"}</dd></div><div><dt>Updated</dt><dd>{operator.updated_at ? new Date(operator.updated_at).toLocaleString() : "—"}</dd></div></dl></div>}</section>;
}


