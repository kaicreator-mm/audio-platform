import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { ApiError, type ApiClient } from "../../api/client";
import type { Asset } from "../../api/generated";
import { Waveform } from "./Waveform";
import { useSession } from "../session/SessionGate";

export type AssetInspectorProps = { api: ApiClient; assetId: string };
type State = "idle" | "loading" | "ready" | "empty" | "error" | "forbidden";

export function AssetInspector({ api, assetId }: AssetInspectorProps) {
  const [asset, setAsset] = useState<Asset | null>(null);
  const [state, setState] = useState<State>("idle");
  const [message, setMessage] = useState("");
  useEffect(() => {
    let live = true;
    setState("loading");
    setMessage("");
    void api.asset(assetId).then((value) => {
      if (!live) return;
      setAsset(value);
      setState("ready");
    }).catch((reason) => {
      if (!live) return;
      const forbidden = reason instanceof ApiError && (reason.status === 401 || reason.status === 403);
      setState(forbidden ? "forbidden" : "error");
      setMessage(reason instanceof Error ? reason.message : "Could not load asset");
    });
    return () => { live = false; };
  }, [api, assetId]);
  if (state === "loading" || state === "idle") return <div className="empty-inline"><span className="spinner" /> Reading asset…</div>;
  if (state === "empty") return <div className="empty-inline">Asset metadata is empty.</div>;
  if (state === "error" || state === "forbidden") return <div className="form-error" role="alert">{message}</div>;
  if (!asset) return null;
  return <article className="detail-card asset-inspector"><div className="card-label">ASSET METADATA</div><div className="asset-title"><strong>{asset.kind}</strong><span>{asset.media_type}</span></div><dl className="facts"><div><dt>Object</dt><dd className="hash">{asset.object_uri}</dd></div><div><dt>SHA-256</dt><dd className="hash">{asset.content_hash}</dd></div><div><dt>Size</dt><dd>{asset.size_bytes.toLocaleString()} bytes</dd></div><div><dt>Sample rate</dt><dd>{asset.sample_rate_hz ? `${asset.sample_rate_hz.toLocaleString()} Hz` : "unknown"}</dd></div><div><dt>Frames</dt><dd>{asset.frame_count?.toLocaleString() ?? "unknown"}</dd></div></dl><Waveform api={api} assetId={asset.id} /></article>;
}

/** Standalone asset route used by the operation console and deep links. */
export function AssetDetail() {
  const { assetId } = useParams();
  const { api } = useSession();
  if (!assetId) {
    return <section className="page"><Link to="/songs" className="back-link">← Library</Link><div className="empty-state error-state"><strong>Asset ID is missing.</strong></div></section>;
  }
  return <section className="page"><Link to="/songs" className="back-link">← Library</Link><div className="page-heading"><div><span className="kicker">ASSET / {assetId.slice(-12)}</span><h1>Asset inspector</h1><p>Object metadata and waveform are read through the protected asset contract.</p></div></div><AssetInspector api={api} assetId={assetId} /></section>;
}

