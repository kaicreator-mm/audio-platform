import { useEffect } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { useApiList } from "../../api/useApiList";
import { useSession } from "../session/SessionGate";

export function JobList() {
  const { api } = useSession();
  const [searchParams] = useSearchParams();
  const stateFilter = searchParams.get("state") ?? "";
  const query = stateFilter ? `?state=${encodeURIComponent(stateFilter)}` : "";
  const { items: jobs, state: viewState, load } = useApiList(() => api.jobs(query), "Could not read jobs");
  useEffect(() => {
    void load();
    const timer = window.setInterval(() => {
      if (document.visibilityState === "visible") void load(false);
    }, 2000);
    return () => window.clearInterval(timer);
  }, [api, query, load]);
  const heading = stateFilter ? `Work queue · ${stateFilter}` : "Work queue";
  return <section className="page"><div className="page-heading"><div><span className="kicker">03 / EXECUTION</span><h1>{heading}</h1><p>Durable job state lives in the app store; local analysis runs in a bounded worker.</p></div><button className="secondary-button" onClick={() => void load()}>Refresh queue</button></div>{viewState === "loading" && <div className="empty-state"><span className="spinner" />Reading queue…</div>}{viewState === "error" && <div className="empty-state error-state">Could not read jobs.</div>}{viewState === "empty" && <div className="empty-state"><strong>No work yet.</strong><span>Request an analysis from a song detail page or scan the library.</span></div>}{viewState === "ready" && <div className="job-stack">{jobs.map((job) => <Link className="job-card" to={`/jobs/${job.id}`} key={job.id}><div className="job-status"><span className={`status-dot ${job.state}`}><i />{job.state}</span><span className="job-time">{new Date(job.created_at).toLocaleTimeString()}</span></div><strong>{job.kind}</strong><small>{job.id} · attempt {job.attempt_count}/{job.max_attempts} · {Math.round(job.progress)}%</small><div className="job-progress"><span style={{ width: `${Math.max(0, Math.min(100, job.progress))}%` }} /></div></Link>)}</div>}</section>;
}

