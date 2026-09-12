import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { ApiError } from "../../api/client";
import type { Song, UploadPart, UploadSession as UploadSessionDto, Version, VersionEdge } from "../../api/generated";
import { Waveform } from "../assets/Waveform";
import { useSession } from "../session/SessionGate";
import { CompleteImport } from "../uploads/CompleteImport";
import { UploadSession } from "../uploads/UploadSession";
import { UploadTransfer } from "../uploads/UploadTransfer";
import { VersionDag } from "../versions/VersionDag";

export function SongDetail() {
  const { songId } = useParams();
  const { api } = useSession();
  const [song, setSong] = useState<Song | null>(null);
  const [versions, setVersions] = useState<Version[]>([]);
  const [versionEdges, setVersionEdges] = useState<VersionEdge[]>([]);
  const [error, setError] = useState("");
  const [pendingUpload, setPendingUpload] = useState<{
    session: UploadSessionDto;
    file: File;
    completedParts: UploadPart[];
    transferDone: boolean;
  } | null>(null);
  const [analysisState, setAnalysisState] = useState<"idle" | "running" | "done" | "error">("idle");
  const [analysisMessage, setAnalysisMessage] = useState("");
  const [canonicalState, setCanonicalState] = useState<"idle" | "running" | "done" | "error">("idle");
  const [canonicalMessage, setCanonicalMessage] = useState("");
  const [actionMessage, setActionMessage] = useState("");
  const [diagnosis, setDiagnosis] = useState<Record<string, unknown> | null>(null);
  const [comparison, setComparison] = useState<Record<string, unknown> | null>(null);

  const load = async () => {
    if (!songId) return;
    const [value, graph] = await Promise.all([api.song(songId), api.versions(songId)]);
    setSong(value);
    setVersions(graph.nodes.map((node) => node.version));
    setVersionEdges(graph.edges);
  };

  useEffect(() => {
    setError("");
    void load().catch((reason) => setError(reason instanceof ApiError ? reason.message : "Could not load song"));
  }, [api, songId]);

  if (error) {
    return <section className="page"><Link to="/songs" className="back-link">← Library</Link><div className="empty-state error-state"><strong>{error}</strong></div></section>;
  }
  if (!song) {
    return <section className="page"><div className="empty-state"><span className="spinner" />Loading track…</div></section>;
  }

  const active = versions.find((version) => version.id === song.active_version_id) ?? versions[0];
  const asset = active?.asset_links[0]?.asset;

  const runAnalysis = async () => {
    if (!active) return;
    setAnalysisState("running");
    setAnalysisMessage("");
    try {
      const result = await api.analyze(song.id, active.id);
      setAnalysisState("done");
      setAnalysisMessage(`Job ${result.job_id.slice(0, 16)} queued`);
    } catch (reason) {
      setAnalysisState("error");
      setAnalysisMessage(reason instanceof ApiError ? reason.message : "Could not queue analysis");
    }
  };

  const canonicalize = async () => {
    if (!active) return;
    setCanonicalState("running");
    setCanonicalMessage("");
    try {
      const result = await api.canonicalize(song.id, active.id);
      setCanonicalState("done");
      setCanonicalMessage(`Canonicalization job ${result.job_id.slice(0, 16)} queued`);
    } catch (reason) {
      setCanonicalState("error");
      setCanonicalMessage(reason instanceof ApiError ? reason.message : "Could not queue canonicalization");
    }
  };

  const selectVersion = async (version: Version) => {
    if (version.id === song.active_version_id) return;
    setActionMessage("");
    try {
      const nextSong = await api.selectVersion(song.id, version.id, song.revision);
      setSong(nextSong);
      setActionMessage(`Selected ${version.id.slice(-12)} as the active version.`);
    } catch (reason) {
      setActionMessage(reason instanceof ApiError ? reason.message : "Could not select version");
    }
  };

  const finalizeVersion = async (version: Version) => {
    setActionMessage("");
    try {
      await api.finalizeVersion(version.id, version.state);
      await load();
      setActionMessage(`Version ${version.id.slice(-12)} finalized.`);
    } catch (reason) {
      setActionMessage(reason instanceof ApiError ? reason.message : "Could not finalize version");
    }
  };

  const diagnoseVersion = async () => {
    if (!active) return;
    setActionMessage("");
    try {
      setDiagnosis(await api.diagnose(active.id));
    } catch (reason) {
      setActionMessage(reason instanceof ApiError ? reason.message : "Could not diagnose version");
    }
  };

  const compareVersion = async (version: Version) => {
    if (!active || version.id === active.id) return;
    setActionMessage("");
    try {
      setComparison(await api.compareVersions(active.id, version.id));
    } catch (reason) {
      setActionMessage(reason instanceof ApiError ? reason.message : "Could not compare versions");
    }
  };

  const downloadActive = async () => {
    if (!active?.asset_links[0]?.asset) return;
    setActionMessage("");
    try {
      const intent = await api.exportVersion(active.id);
      const blob = await api.downloadAsset(intent.asset_id);
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = `${song.title}.audio`;
      anchor.click();
      URL.revokeObjectURL(url);
      setActionMessage("Export authorized and downloaded to this browser.");
    } catch (reason) {
      setActionMessage(reason instanceof ApiError ? reason.message : "Could not export asset");
    }
  };

  return (
    <section className="page">
      <Link to="/songs" className="back-link">← Library</Link>
      <div className="detail-heading">
        <div className="detail-art"><span>♪</span><div className="art-bars">{Array.from({ length: 11 }, (_, index) => <i key={index} style={{ height: `${20 + (index * 19) % 68}%` }} />)}</div></div>
        <div>
          <span className="kicker">SONG / {song.id.slice(0, 12)}</span>
          <h1>{song.title}</h1>
          <p>{song.relative_path ?? "Manual song record"}</p>
          <span className={`status-pill ${song.status === "active" ? "ready" : "pending"}`}><i />{song.status}</span>
        </div>
        <div className="heading-actions">
          <button className="primary-button" onClick={canonicalize} disabled={!active || canonicalState === "running"}>{canonicalState === "running" ? "Canonicalizing…" : "Canonicalize 48 kHz"}</button>
          <button className="secondary-button" onClick={runAnalysis} disabled={!active || analysisState === "running"}>{analysisState === "running" ? "Analyzing…" : "Analyze metadata"}</button>
          {analysisMessage && <span className={analysisState === "error" ? "form-error" : "card-detail"} role={analysisState === "error" ? "alert" : undefined}>{analysisMessage}</span>}
          {canonicalMessage && <span className={canonicalState === "error" ? "form-error" : "card-detail"} role={canonicalState === "error" ? "alert" : undefined}>{canonicalMessage}</span>}
        </div>
      </div>

      <div className="song-upload-bar">
        <div><div className="card-label">ADD AUDIO</div><strong>Upload a verified local file</strong><small>Hashing and transfer are incremental; the API verifies the same bytes before import.</small></div>
        <UploadSession songId={song.id} api={api} onCreated={(session, file) => setPendingUpload({ session, file, completedParts: [], transferDone: false })} />
        {pendingUpload && <UploadTransfer api={api} session={pendingUpload.session} file={pendingUpload.file} onCompleted={(completedParts) => setPendingUpload((current) => current ? { ...current, completedParts, transferDone: true } : current)} onError={(reason) => setActionMessage(reason.message)} />}
        {pendingUpload?.transferDone && <CompleteImport api={api} session={pendingUpload.session} completedParts={pendingUpload.completedParts} onImported={() => { setPendingUpload(null); setActionMessage("Asset imported · version graph refreshed"); void load(); }} />}
      </div>

      <div className="detail-grid">
        <div className="detail-card">
          <div className="card-label">ACTIVE SOURCE</div>
          {asset ? <>
            <div className="asset-title"><strong>{asset.media_type}</strong><span>{(asset.size_bytes / 1024 / 1024).toFixed(1)} MB</span></div>
            <dl className="facts"><div><dt>SHA-256</dt><dd className="hash">{asset.content_hash}</dd></div><div><dt>Sample rate</dt><dd>{asset.sample_rate_hz ? `${asset.sample_rate_hz.toLocaleString()} Hz` : "unknown"}</dd></div><div><dt>Frames</dt><dd>{asset.frame_count?.toLocaleString() ?? "unknown"}</dd></div></dl>
            <Waveform assetId={asset.id} api={api} />
            <div className="inline-actions"><button className="secondary-button" onClick={downloadActive}>Export active audio</button><button className="quiet-button" onClick={diagnoseVersion}>Run metadata diagnosis</button><Link className="quiet-button" to={`/assets/${asset.id}`}>Inspect asset</Link><Link className="quiet-button" to={`/analysis/${asset.id}`}>Inspect analysis</Link></div>
          </> : <div className="empty-inline">No asset linked to the active version.</div>}
        </div>
        <div className="detail-card">
          <div className="card-label">VERSION THREAD</div>
          <VersionDag versions={versions} edges={versionEdges} />
          <div className="version-list">
            {versions.map((version) => <div className={`version-row ${version.id === song.active_version_id ? "active" : ""}`} key={version.id}>
              <span className="version-index">{version.id.slice(-4)}</span><div><strong>{version.state}</strong><small>{new Date(version.created_at).toLocaleString()}</small></div>
              <div className="version-actions">{version.id === song.active_version_id ? <span className="active-label">active</span> : <><button className="quiet-button" onClick={() => void selectVersion(version)}>Use</button><button className="quiet-button" onClick={() => void compareVersion(version)}>Compare</button></>}{version.state === "draft" && <button className="quiet-button" onClick={() => void finalizeVersion(version)}>Finalize</button>}</div>
            </div>)}
          </div>
          {actionMessage && <div className="notice compact"><span className="notice-mark">i</span><p>{actionMessage}</p></div>}
          {diagnosis && <pre className="result-json diagnosis-json">{JSON.stringify(diagnosis, null, 2)}</pre>}
          {comparison && <pre className="result-json diagnosis-json">{JSON.stringify(comparison, null, 2)}</pre>}
          {!actionMessage && !diagnosis && !comparison && <div className="notice compact"><span className="notice-mark">i</span><p>Version state is factual. Finalization remains a reviewer action.</p></div>}
        </div>
      </div>
    </section>
  );
}

