import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { ApiError } from "../../api/client";
import type { Operation } from "../../api/generated";
import { useSession } from "../session/SessionGate";

type ViewState = "loading" | "ready" | "error" | "forbidden";

export function OperationDetail() {
  const { operationId } = useParams();
  const { api } = useSession();
  const [operation, setOperation] = useState<Operation | null>(null);
  const [state, setState] = useState<ViewState>("loading");
  const [error, setError] = useState("");
  useEffect(() => {
    if (!operationId) { setState("error"); setError("Operation ID is missing"); return; }
    setState("loading");
    api.operation(operationId).then((value) => { setOperation(value); setState("ready"); }).catch((reason) => {
      setState(reason instanceof ApiError && (reason.status === 401 || reason.status === 403) ? "forbidden" : "error");
      setError(reason instanceof Error ? reason.message : "Could not load operation");
    });
  }, [api, operationId]);
  return <section className="page"><Link to="/operations" className="back-link">← Operations</Link><div className="page-heading"><div><span className="kicker">OPERATION / {operationId ?? "unknown"}</span><h1>{operation?.type ?? "Operation detail"}</h1><p>Canonical transform lineage is immutable and read-only in the console.</p></div></div>{state === "loading" && <div className="empty-state"><span className="spinner" />Reading operation…</div>}{state === "forbidden" && <div className="empty-state error-state"><strong>Operation detail is forbidden.</strong><span>{error}</span></div>}{state === "error" && <div className="empty-state error-state"><strong>Could not load operation.</strong><span>{error}</span></div>}{state === "ready" && operation && <div className="detail-card"><dl className="facts"><div><dt>Operation ID</dt><dd className="hash">{operation.id}</dd></div><div><dt>Output version</dt><dd><Link to={`/versions/${operation.output_version_id}`}>{operation.output_version_id}</Link></dd></div><div><dt>Execution record</dt><dd className="hash">{operation.execution_record_id ?? "—"}</dd></div><div><dt>Inputs</dt><dd>{Object.entries(operation.input_version_ids_by_role ?? {}).map(([role, id]) => <span key={role} className="operation-detail-input">{role}: <Link to={`/versions/${id}`}>{id}</Link></span>)}</dd></div><div><dt>Created</dt><dd>{new Date(operation.created_at).toLocaleString()}</dd></div></dl>{operation.parameters && <pre className="result-json">{JSON.stringify(operation.parameters, null, 2)}</pre>}</div>}</section>;
}


