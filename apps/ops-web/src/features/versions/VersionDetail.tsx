import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { ApiError } from "../../api/client";
import type { Version } from "../../api/generated";
import { useSession } from "../session/SessionGate";

export function VersionDetail() {
  const { versionId } = useParams();
  const { api } = useSession();
  const [version, setVersion] = useState<Version | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!versionId) return;
    api.version(versionId).then(setVersion).catch((reason) => {
      setError(reason instanceof ApiError ? reason.message : "Could not load version");
    });
  }, [api, versionId]);

  if (error) return <section className="page"><Link to="/operations" className="back-link">← Operations</Link><div className="empty-state error-state"><strong>Could not read version.</strong><span>{error}</span></div></section>;
  if (!version) return <section className="page"><Link to="/operations" className="back-link">← Operations</Link><div className="empty-state"><span className="spinner" />Reading version…</div></section>;

  return <section className="page">
    <Link to={version.work_id ? `/songs/${version.work_id}` : "/operations"} className="back-link">← {version.work_id ? "Song" : "Operations"}</Link>
    <div className="page-heading"><div><span className="kicker">VERSION / {version.id.slice(-12)}</span><h1>{version.state} version</h1><p>Immutable output in the canonical version graph.</p></div><span className={`status-pill ${version.state === "final" ? "ready" : "pending"}`}><i />{version.state}</span></div>
    <div className="detail-card version-detail-card"><dl className="facts"><div><dt>Version id</dt><dd className="hash">{version.id}</dd></div><div><dt>Song / work</dt><dd className="hash">{version.work_id ?? version.song_id ?? "unknown"}</dd></div><div><dt>Created</dt><dd>{new Date(version.created_at).toLocaleString()}</dd></div></dl><div className="card-label version-assets-label">LINKED ASSETS</div>{version.asset_links.length ? <div className="version-asset-list">{version.asset_links.map((link) => <div className="version-asset-row" key={`${link.role}-${link.asset.id}`}><span>{link.role}</span><span className="hash">{link.asset.content_hash.slice(0, 16)}…</span><span>{(link.asset.size_bytes / 1024 / 1024).toFixed(1)} MB</span></div>)}</div> : <div className="empty-inline">No assets linked.</div>}</div>
  </section>;
}

