/**
 * Harness Workbench — package overview (P0-11).
 *
 * One registry read (package + versions + alias pointers in a single P0-09
 * read model) rendered as domain semantics: where active/shadow/candidate
 * currently point (revision, target version, who moved it) and the version
 * lineage with lifecycle / execution mode / risk badges. Long version lists
 * render incrementally so a 200+ version package stays stable.
 */
import "./harness-workbench.css";
import { useEffect, useMemo, useState } from "react";
import { Link, useParams } from "react-router-dom";
import type { HarnessRegistryEntry } from "../../api/client";
import { useSession } from "../session/SessionGate";
import { aliasPointers } from "./harnessWorkbenchModel";
import {
  executionModeLabel,
  lifecycleLabel,
  riskLabel,
  shortHash,
} from "./harnessVocabulary";

const VERSION_PAGE_SIZE = 25;

export function HarnessPackageDetail() {
  const { packageId } = useParams();
  const { api } = useSession();
  const [entry, setEntry] = useState<HarnessRegistryEntry | null>(null);
  const [state, setState] = useState<"loading" | "ready" | "error">("loading");
  const [error, setError] = useState("");
  const [visible, setVisible] = useState(VERSION_PAGE_SIZE);

  useEffect(() => {
    if (!packageId) { setState("error"); setError("Package ID is missing"); return; }
    setState("loading");
    setVisible(VERSION_PAGE_SIZE);
    let cancelled = false;
    api.harnessPackage(packageId)
      .then((value) => { if (!cancelled) { setEntry(value); setState("ready"); } })
      .catch((reason) => { if (!cancelled) { setState("error"); setError(reason instanceof Error ? reason.message : "Could not load this package"); } });
    return () => { cancelled = true; };
  }, [api, packageId]);

  const pointers = useMemo(() => aliasPointers(entry?.aliases ?? []), [entry]);

  if (state === "loading") return <section className="page"><div className="empty-state"><span className="spinner" />Reading package…</div></section>;
  if (state === "error") return <section className="page"><Link to="/harness" className="back-link">← Harness</Link><div className="empty-state error-state"><strong>Could not load this package.</strong><span>{error}</span></div></section>;
  if (!entry) return null;
  const { package: pkg, versions } = entry;

  return <section className="page">
    <Link to="/harness" className="back-link">← Harness</Link>
    <div className="page-heading split">
      <div><span className="kicker">HARNESS PACKAGE / {pkg.package_id}</span><h1>{pkg.display_name}</h1><p>{pkg.description}</p></div>
    </div>
    <div className="harness-wb">
      <div className="harness-wb-pointers">
        {pointers.map((pointer) => <div className="harness-wb-pointer" key={pointer.alias}>
          <div className="harness-wb-pointer-head">
            <span className="harness-wb-pointer-name">{pointer.aliasLabel} pointer</span>
            <span className={`harness-wb-badge alias-${pointer.set ? pointer.alias : "unset"}`}>{pointer.set ? `rev ${pointer.revision}` : "not set"}</span>
          </div>
          {pointer.set && pointer.targetVersionId
            ? <Link className="harness-wb-pointer-target" to={`/harness/packages/${pkg.package_id}/versions/${pointer.targetVersionLabel}`}>{pointer.targetVersionLabel}</Link>
            : <span className="harness-wb-pointer-none">No version promoted to this alias.</span>}
          {pointer.set && <span className="harness-wb-pointer-meta">moved by {pointer.updatedBy}</span>}
        </div>)}
      </div>
      <div className="harness-wb-section">
        <h2 className="harness-wb-section-title">Versions ({versions.length})</h2>
        {versions.length === 0
          ? <p>No version registered yet — the package cannot resolve until one exists.</p>
          : <>
            <div className="harness-wb-version-list">
              {versions.slice(0, visible).map((version) => <div className="harness-wb-version-row" key={version.version_id}>
                <Link to={`/harness/packages/${pkg.package_id}/versions/${version.version}`}>{version.version}</Link>
                <span className={`harness-wb-badge status-${version.status}`}>{lifecycleLabel(version.status)}</span>
                <div className="harness-wb-version-meta">
                  <small>{executionModeLabel(version.execution_mode)}</small>
                  <span className={`harness-wb-badge risk-${version.risk_level}`}>{riskLabel(version.risk_level)}</span>
                  <small>{(version.primitive_ids ?? []).length} primitives</small>
                  <small>{version.latest_snapshot ? `snapshot ${shortHash(version.latest_snapshot.snapshot_id)}` : "no snapshot"}</small>
                </div>
              </div>)}
            </div>
            {visible < versions.length && <button className="harness-wb-more" onClick={() => setVisible((current) => current + VERSION_PAGE_SIZE)}>Show more versions ({versions.length - visible} hidden)</button>}
          </>}
      </div>
      <div className="harness-wb-section">
        <h2 className="harness-wb-section-title">Package facts</h2>
        <dl className="facts">
          <div><dt>Registered</dt><dd>{new Date(pkg.created_at).toLocaleString()}</dd></div>
          <div><dt>Last updated</dt><dd>{new Date(pkg.updated_at).toLocaleString()}</dd></div>
          <div><dt>Depends on</dt><dd>{(pkg.depends_on ?? []).length > 0 ? (pkg.depends_on ?? []).join(", ") : "—"}</dd></div>
        </dl>
      </div>
    </div>
  </section>;
}
