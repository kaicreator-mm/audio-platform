import { useState } from "react";
import { ApiError } from "../../api/client";
import type { QcResult } from "../../api/generated";
import { useSession } from "../session/SessionGate";
import { useI18n } from "../../i18n";

export function QcWorkbench() {
  const { api } = useSession();
  const { t } = useI18n();
  const [versionId, setVersionId] = useState("");
  const [items, setItems] = useState<QcResult[]>([]);
  const [error, setError] = useState("");
  const load = async () => {
    if (!versionId.trim()) return;
    try { setItems((await api.qcResults(versionId.trim())).items); setError(""); }
    catch (value) { setError(value instanceof ApiError ? value.message : "Could not load QC"); }
  };
  return <section className="page"><div className="page-heading"><div><span className="kicker">QUALITY / QC</span><h1>{t("page.qc.title")}</h1><p>{t("page.qc.copy")}</p></div></div><div className="detail-card"><label>{t("page.qc.version")}<input value={versionId} onChange={(event) => setVersionId(event.target.value)} /></label><button className="primary-button" onClick={() => void load()}>{t("page.qc.load")}</button></div>{error && <div className="notice error"><span className="notice-mark">!</span><p>{error}</p></div>}{items.length === 0 && !error && <div className="empty-state">{t("page.qc.empty")}</div>}{items.map((item) => <article className="detail-card" key={item.id}><div className="kicker">{item.id}</div><p>{item.submitted_by} · {new Date(item.created_at).toLocaleString()}</p><pre className="result-json">{JSON.stringify(item.checks, null, 2)}</pre></article>)}</section>;
}

