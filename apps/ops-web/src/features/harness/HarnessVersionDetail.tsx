/**
 * Harness Workbench — version detail (P0-11).
 *
 * One harness version rendered as domain semantics: lifecycle / execution
 * mode / risk badges, the compiled primitive set grouped by kind and
 * authority, a SourceRef provenance overview (source-type distribution plus
 * the pinned standard citations), and a frontend diff against another version
 * of the same package (the backend has no diff endpoint by design). The raw
 * snapshot payload stays available as one collapsed secondary fold.
 */
import "./harness-workbench.css";
import { useCallback, useEffect, useMemo, useState } from "react";
import { Link, useParams } from "react-router-dom";
import type { HarnessVersion } from "../../api/generated";
import { useSession } from "../session/SessionGate";
import {
  diffPrimitives,
  groupPrimitives,
  provenanceSummary,
  snapshotPayload,
  type SnapshotPayloadView,
  type SnapshotPrimitiveView,
  type VersionDiffView,
} from "./harnessWorkbenchModel";
import { executionModeLabel, lifecycleLabel, riskLabel, shortHash } from "./harnessVocabulary";

type VersionState =
  | { phase: "loading" }
  | { phase: "error"; message: string }
  | { phase: "ready"; version: HarnessVersion; payload: SnapshotPayloadView | null; snapshotError: string | null };

type CompareState =
  | { phase: "idle" }
  | { phase: "loading" }
  | { phase: "error"; message: string }
  | { phase: "ready"; diff: VersionDiffView };

export function HarnessVersionDetail() {
  const { packageId, version } = useParams();
  const { api } = useSession();
  const [state, setState] = useState<VersionState>({ phase: "loading" });
  const [siblings, setSiblings] = useState<string[]>([]);
  const [compareWith, setCompareWith] = useState("");
  const [compare, setCompare] = useState<CompareState>({ phase: "idle" });

  useEffect(() => {
    if (!packageId || !version) { setState({ phase: "error", message: "Package or version is missing" }); return; }
    setState({ phase: "loading" });
    setCompareWith("");
    setCompare({ phase: "idle" });
    let cancelled = false;
    void (async () => {
      try {
        const loaded = await api.harnessVersion(packageId, version);
        const listed = await api.harnessVersions(packageId);
        let payload: SnapshotPayloadView | null = null;
        let snapshotError: string | null = null;
        if (loaded.latest_snapshot) {
          try {
            const snapshot = await api.harnessSnapshot(loaded.latest_snapshot.snapshot_id);
            payload = snapshotPayload(snapshot.payload);
          } catch (reason) {
            snapshotError = reason instanceof Error ? reason.message : "Could not load the compiled snapshot";
          }
        }
        if (!cancelled) {
          setSiblings(listed.items.map((candidate) => candidate.version).filter((candidate) => candidate !== loaded.version));
          setState({ phase: "ready", version: loaded, payload, snapshotError });
        }
      } catch (reason) {
        if (!cancelled) setState({ phase: "error", message: reason instanceof Error ? reason.message : "Could not load this version" });
      }
    })();
    return () => { cancelled = true; };
  }, [api, packageId, version]);

  const payload = state.phase === "ready" ? state.payload : null;
  const primitives: SnapshotPrimitiveView[] = useMemo(() => payload?.primitives ?? [], [payload]);
  const groups = useMemo(() => groupPrimitives(primitives), [primitives]);
  const provenance = useMemo(() => provenanceSummary(primitives), [primitives]);

  const runCompare = useCallback(async (target: string) => {
    if (!packageId || !version || !target) { setCompare({ phase: "idle" }); return; }
    setCompareWith(target);
    setCompare({ phase: "loading" });
    try {
      const [mine, theirs] = await Promise.all([
        api.harnessVersion(packageId, version),
        api.harnessVersion(packageId, target),
      ]);
      const mineSnapshot = mine.latest_snapshot ? snapshotPayload((await api.harnessSnapshot(mine.latest_snapshot.snapshot_id)).payload) : null;
      const theirsSnapshot = theirs.latest_snapshot ? snapshotPayload((await api.harnessSnapshot(theirs.latest_snapshot.snapshot_id)).payload) : null;
      if (!mineSnapshot || !theirsSnapshot) {
        setCompare({ phase: "error", message: !mineSnapshot && !theirsSnapshot
          ? "Neither version has a compiled snapshot to compare."
          : "The other version has no compiled snapshot yet, so primitive sets cannot be compared." });
        return;
      }
      const diff = diffPrimitives(mineSnapshot.primitives ?? [], theirsSnapshot.primitives ?? []);
      setCompare({ phase: "ready", diff });
    } catch (reason) {
      setCompare({ phase: "error", message: reason instanceof Error ? reason.message : "Could not compare these versions" });
    }
  }, [api, packageId, version]);

  if (state.phase === "loading") return <section className="page"><div className="empty-state"><span className="spinner" />Reading version…</div></section>;
  if (state.phase === "error") {
    return <section className="page">
      <Link to={packageId ? `/harness/packages/${packageId}` : "/harness"} className="back-link">← Harness</Link>
      <div className="empty-state error-state"><strong>Could not load this version.</strong><span>{state.message}</span></div>
    </section>;
  }

  const loaded = state.version;
  const snapshotError = state.snapshotError;

  return <section className="page">
    <Link to={`/harness/packages/${packageId}`} className="back-link">← {loaded.package_id}</Link>
    <div className="page-heading split">
      <div>
        <span className="kicker">HARNESS VERSION / {loaded.version_id}</span>
        <h1>Version {loaded.version}</h1>
        <p>What this harness release contains, how it may act, and how it differs from sibling versions.</p>
      </div>
      <div className="harness-wb-version-meta">
        <span className={`harness-wb-badge status-${loaded.status}`}>{lifecycleLabel(loaded.status)}</span>
        <span className={`harness-wb-badge risk-${loaded.risk_level}`}>{riskLabel(loaded.risk_level)}</span>
        <span className="harness-wb-badge">{executionModeLabel(loaded.execution_mode)}</span>
      </div>
    </div>
    <div className="harness-wb">
      <div className="harness-wb-section">
        <h2 className="harness-wb-section-title">Release facts</h2>
        <dl className="facts">
          <div><dt>Created</dt><dd>{loaded.created_by} · {new Date(loaded.created_at).toLocaleString()}</dd></div>
          <div><dt>Last updated</dt><dd>{loaded.updated_at ? new Date(loaded.updated_at).toLocaleString() : "—"}</dd></div>
          <div><dt>Compiled snapshot</dt><dd>{loaded.latest_snapshot ? <span className="hash">{loaded.latest_snapshot.snapshot_id} · {shortHash(loaded.latest_snapshot.content_hash)}</span> : "not compiled yet"}</dd></div>
          <div><dt>Compiled at</dt><dd>{loaded.latest_snapshot ? new Date(loaded.latest_snapshot.compiled_at).toLocaleString() : "—"}</dd></div>
          <div><dt>Required tools</dt><dd>{(payload?.required_tools ?? []).length > 0 ? (payload?.required_tools ?? []).join(", ") : "—"}</dd></div>
        </dl>
        {snapshotError && <p className="harness-wb-pointer-meta">Snapshot payload unavailable: {snapshotError}</p>}
      </div>

      <div className="harness-wb-section">
        <h2 className="harness-wb-section-title">Primitive summary ({payload ? primitives.length : (loaded.primitive_ids ?? []).length})</h2>
        {!payload && !snapshotError && <p>No compiled snapshot for this version yet — showing the registered primitive ids only.</p>}
        {payload && primitives.length === 0 && <p>This snapshot compiled without primitives.</p>}
        {payload && groups.map((group) => <div className="harness-wb-kind-group" key={group.kind}>
          <div className="harness-wb-kind-head"><strong>{group.kindLabel}</strong><small>{group.total} primitive{group.total === 1 ? "" : "s"}</small></div>
          {group.byAuthority.map((authorityGroup) => <div className="harness-wb-authority-group" key={authorityGroup.authority}>
            <div className="harness-wb-authority-head"><span className="harness-wb-badge">{authorityGroup.authorityLabel}</span><span>{authorityGroup.items.length}</span></div>
            {authorityGroup.items.map((item) => <div className="harness-wb-primitive" key={item.id}>
              <strong>{item.name}</strong>
              <span>{item.goal}</span>
              <span className={`harness-wb-badge risk-${item.riskLevel}`}>{riskLabel(item.riskLevel)}</span>
              {item.ruleCount > 0 && <small>{item.ruleCount} bound rule{item.ruleCount === 1 ? "" : "s"}</small>}
              {item.provenanceCount > 0 && <small>{item.provenanceCount} source{item.provenanceCount === 1 ? "" : "s"}</small>}
            </div>)}
          </div>)}
        </div>)}
        {!payload && (loaded.primitive_ids ?? []).length > 0 && <div className="harness-wb-primitive">{(loaded.primitive_ids ?? []).map((id) => <small key={id}>{id}</small>)}</div>}
      </div>

      {payload && <div className="harness-wb-section">
        <h2 className="harness-wb-section-title">Provenance ({provenance.totalRefs} source {provenance.totalRefs === 1 ? "reference" : "references"})</h2>
        {provenance.totalRefs === 0
          ? <p>No provenance references bound in this snapshot.</p>
          : <>
            <div className="harness-wb-chips">
              {provenance.byKind.map((entry) => <span className="harness-wb-chip" key={entry.kind}>{entry.kindLabel} <b>× {entry.count}</b></span>)}
            </div>
            {provenance.standardRefs.length > 0 && <div className="harness-wb-standard-list">
              {provenance.standardRefs.map((standard) => <div className="harness-wb-standard-row" key={standard.ref}>
                <code>{standard.ref}</code>
                <small>pinned standard · cited by {standard.usedBy.join(", ")}</small>
              </div>)}
            </div>}
          </>}
      </div>}

      <div className="harness-wb-section">
        <h2 className="harness-wb-section-title">Version diff</h2>
        <p>Compare this version's compiled primitive set with a sibling version of the same package.</p>
        <div className="harness-wb-diff-controls">
          <label htmlFor="harness-wb-compare-select">Compare with</label>
          <select
            id="harness-wb-compare-select"
            className="harness-wb-select"
            value={compareWith}
            onChange={(event) => void runCompare(event.target.value)}
          >
            <option value="">Select a version…</option>
            {siblings.map((candidate) => <option key={candidate} value={candidate}>{candidate}</option>)}
          </select>
          {compare.phase === "loading" && <span className="harness-wb-pointer-meta">Comparing…</span>}
        </div>
        {siblings.length === 0 && <p>This package has no other version to compare with.</p>}
        {compare.phase === "error" && <div className="empty-state error-state"><strong>Could not compare.</strong><span>{compare.message}</span></div>}
        {compare.phase === "ready" && <DiffView diff={compare.diff} />}
      </div>

      {payload && <details className="harness-wb-raw">
        <summary>View raw snapshot payload</summary>
        <pre>{JSON.stringify(payload, null, 2)}</pre>
      </details>}
    </div>
  </section>;
}

function DiffView({ diff }: { diff: VersionDiffView }) {
  return <div className="harness-wb-diff-grid">
    <div className="harness-wb-diff-group added">
      <div className="harness-wb-diff-title">Added ({diff.added.length})</div>
      {diff.added.length === 0 && <span className="harness-wb-pointer-meta">No new primitives.</span>}
      {diff.added.map((primitive) => <div className="harness-wb-diff-item" key={primitive.primitive_id}><strong>{primitive.name}</strong><small>{primitive.primitive_id}</small></div>)}
    </div>
    <div className="harness-wb-diff-group removed">
      <div className="harness-wb-diff-title">Removed ({diff.removed.length})</div>
      {diff.removed.length === 0 && <span className="harness-wb-pointer-meta">Nothing removed.</span>}
      {diff.removed.map((primitive) => <div className="harness-wb-diff-item" key={primitive.primitive_id}><strong>{primitive.name}</strong><small>{primitive.primitive_id}</small></div>)}
    </div>
    <div className="harness-wb-diff-group changed">
      <div className="harness-wb-diff-title">Changed ({diff.changed.length})</div>
      {diff.changed.length === 0 && <span className="harness-wb-pointer-meta">No shared primitive changed meaning.</span>}
      {diff.changed.map((entry) => <div className="harness-wb-diff-item" key={entry.id}>
        <strong>{entry.name}</strong>
        {entry.changes.map((change) => <div className="harness-wb-diff-field" key={change.field}><b>{change.field}:</b><span>“{change.from}” → “{change.to}”</span></div>)}
      </div>)}
    </div>
    <div className="harness-wb-pointer-meta">{diff.unchangedCount} unchanged primitive{diff.unchangedCount === 1 ? "" : "s"}.</div>
  </div>;
}
