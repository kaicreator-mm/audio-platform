import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { ApiError } from "../../api/client";
import type { Job } from "../../api/generated";
import { useSession } from "../session/SessionGate";

const terminal = new Set(["succeeded", "failed", "cancelled"]);

export function JobDetail() {
  const { jobId } = useParams();
  const { api } = useSession();
  const [job, setJob] = useState<Job | null>(null);
  const [error, setError] = useState("");
  const [reason, setReason] = useState("");
  const [action, setAction] = useState<"idle" | "submitting" | "succeeded" | "error">("idle");
  const [actionMessage, setActionMessage] = useState("");

  const load = async () => {
    if (!jobId) return;
    try {
      setJob(await api.job(jobId));
      setError("");
    } catch (value) {
      setError(value instanceof ApiError ? value.message : "Could not load job");
    }
  };

  useEffect(() => {
    void load();
    const timer = window.setInterval(() => {
      if (!job || terminal.has(job.state)) return;
      void load();
    }, 1200);
    return () => window.clearInterval(timer);
  }, [api, jobId, job?.state]);

  const cancel = async () => {
    if (!job) return;
    setAction("submitting");
    setActionMessage("");
    try {
      setJob(await api.cancelJob(job.id, reason.trim() || "Cancelled from the operator console"));
      setAction("succeeded");
      setActionMessage("Cancellation recorded.");
    } catch (value) {
      setAction("error");
      setActionMessage(value instanceof ApiError ? value.message : "Could not cancel job");
    }
  };

  const retry = async () => {
    if (!job) return;
    setAction("submitting");
    setActionMessage("");
    try {
      const receipt = await api.retryJob(job.id, reason.trim() || "Retried from the operator console");
      setAction("succeeded");
      setActionMessage(`Retry queued · ${receipt.correlation_id}`);
      await load();
    } catch (value) {
      setAction("error");
      setActionMessage(value instanceof ApiError ? value.message : "Could not retry job");
    }
  };

  return <section className="page"><Link to="/jobs" className="back-link">← Work queue</Link>{error && <div className="empty-state error-state"><strong>{error}</strong><button className="quiet-button" onClick={() => void load()}>Try again</button></div>}{!job && !error && <div className="empty-state"><span className="spinner" />Loading job…</div>}{job && <><div className="page-heading"><div><span className="kicker">JOB / {job.id.slice(-12)}</span><h1>{job.kind}</h1><p>Queue {job.queue} · created {new Date(job.created_at).toLocaleString()}</p></div><span className={`status-pill ${job.state === "succeeded" ? "ready" : "pending"}`}><i />{job.state}</span></div><div className="detail-card job-detail-card"><div className="job-progress job-progress-large" aria-label={`Progress ${job.progress}%`}><span style={{ width: `${Math.max(0, Math.min(100, job.progress))}%` }} /></div><p className="progress-caption">{Math.round(job.progress)}% complete{job.heartbeat_at ? ` · heartbeat ${new Date(job.heartbeat_at).toLocaleTimeString()}` : ""}</p><dl className="facts"><div><dt>Attempts</dt><dd>{job.attempt_count} / {job.max_attempts}</dd></div><div><dt>Cancel requested</dt><dd>{job.cancel_requested ? "yes" : "no"}</dd></div><div><dt>Correlation</dt><dd className="hash">{job.id}</dd></div></dl>{job.error_message && <div className="notice error"><span className="notice-mark">!</span><p>{job.error_message}</p></div>}{job.result && <pre className="result-json">{JSON.stringify(job.result, null, 2)}</pre>}<div className="job-actions"><label>Reason<input value={reason} onChange={(event) => setReason(event.target.value)} placeholder="Optional operator note" maxLength={500} /></label>{!terminal.has(job.state) && <button className="secondary-button" onClick={() => void cancel()} disabled={action === "submitting"}>{action === "submitting" ? "Saving…" : "Cancel job"}</button>}{job.state === "failed" && <button className="primary-button" onClick={() => void retry()} disabled={action === "submitting"}>Retry job</button>}</div>{actionMessage && <div className={`notice compact ${action === "error" ? "error" : ""}`}><span className="notice-mark">{action === "error" ? "!" : "i"}</span><p>{actionMessage}</p></div>}</div></>}</section>;
}

