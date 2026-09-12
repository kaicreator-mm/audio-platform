import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { useSession } from "../session/SessionGate";
import { useI18n } from "../../i18n";
import type { CleanupApproval, Health, Job, OrphanInventory, ProviderStatus, StorageStatus } from "../../api/generated";

function errorMessage(value: unknown, fallback: string) {
  return value instanceof Error ? value.message : fallback;
}

export function SystemStatus() {
  const { api } = useSession();
  const { t } = useI18n();
  const [health, setHealth] = useState<Health | null>(null);
  const [storage, setStorage] = useState<StorageStatus | null>(null);
  const [jobs, setJobs] = useState<Job[]>([]);
  const [jobsError, setJobsError] = useState("");
  const [providers, setProviders] = useState<ProviderStatus[]>([]);
  const [providersError, setProvidersError] = useState("");
  const [error, setError] = useState("");
  const [storageError, setStorageError] = useState("");
  const [inventory, setInventory] = useState<OrphanInventory | null>(null);
  const [approval, setApproval] = useState<CleanupApproval | null>(null);
  const [assetId, setAssetId] = useState("");
  const [maintenanceMessage, setMaintenanceMessage] = useState("");
  const [maintenanceError, setMaintenanceError] = useState("");
  const [maintenanceBusy, setMaintenanceBusy] = useState(false);
  useEffect(() => {
    let live = true;
    const load = () => Promise.allSettled([api.health(), api.storage(), api.jobs("?limit=100"), api.providers()]).then(([healthResult, storageResult, jobsResult, providersResult]) => {
      if (!live) return;
      if (healthResult.status === "fulfilled") setHealth(healthResult.value);
      else setError(errorMessage(healthResult.reason, "Could not read health"));
      if (storageResult.status === "fulfilled") setStorage(storageResult.value);
      else setStorageError(errorMessage(storageResult.reason, "Storage status unavailable"));
      if (jobsResult.status === "fulfilled") {
        setJobs(jobsResult.value.items);
        setJobsError("");
      } else {
        setJobsError(errorMessage(jobsResult.reason, "Job status unavailable"));
      }
      if (providersResult.status === "fulfilled") {
        setProviders(providersResult.value.items);
        setProvidersError("");
      } else {
        setProvidersError(errorMessage(providersResult.reason, "Provider status unavailable"));
      }
    });
    void load();
    const timer = window.setInterval(() => {
      if (document.visibilityState === "visible" && !maintenanceBusy) void load();
    }, 5000);
    return () => { live = false; window.clearInterval(timer); };
  }, [api, maintenanceBusy]);

  const runMaintenance = async (action: () => Promise<unknown>, message: (value: any) => string) => {
    setMaintenanceBusy(true);
    setMaintenanceError("");
    setMaintenanceMessage("");
    try {
      const result = await action();
      setMaintenanceMessage(message(result));
      const refreshed = await api.storage();
      setStorage(refreshed);
    } catch (value) {
      setMaintenanceError(errorMessage(value, "Storage maintenance failed"));
    } finally {
      setMaintenanceBusy(false);
    }
  };

  const scan = () => void runMaintenance(
    async () => {
      const result = await api.scanOrphans();
      setInventory(result);
      setApproval(null);
      return result;
    },
    (result: OrphanInventory) => `${result.candidates.length} orphan candidate${result.candidates.length === 1 ? "" : "s"} found`,
  );
  const approve = () => {
    if (!inventory) return;
    void runMaintenance(
      async () => {
        const result = await api.approveOrphans(inventory);
        setApproval(result);
        return result;
      },
      () => "Admin approval recorded for this exact inventory",
    );
  };
  const cleanup = (dryRun: boolean) => {
    if (!inventory || !approval) return;
    void runMaintenance(
      () => api.cleanupOrphans(inventory, approval, dryRun),
      (result: { deleted_count?: number; candidate_count?: number }) => dryRun
        ? `Dry run checked ${result.candidate_count ?? 0} candidate${result.candidate_count === 1 ? "" : "s"}; no objects deleted`
        : `${result.deleted_count ?? 0} approved orphan object${result.deleted_count === 1 ? "" : "s"} deleted and audited`,
    );
  };
  const sweep = () => void runMaintenance(
    () => api.sweepExpiredIngestion(),
    (result: { deleted_count?: number }) => `${result.deleted_count ?? 0} expired ingestion object${result.deleted_count === 1 ? "" : "s"} swept`,
  );
  const verify = () => {
    const selected = assetId.trim();
    if (!selected) {
      setMaintenanceError("Enter an asset ID before verifying its hash");
      return;
    }
    void runMaintenance(
      () => api.verifyAsset(selected),
      () => `Asset ${selected} integrity verified`,
    );
  };

  const entries = Object.entries(health?.dependencies ?? {});
  const capabilities = Object.entries(storage?.capabilities ?? {});
  const jobCounts = jobs.reduce<Record<string, number>>((counts, job) => {
    counts[job.state] = (counts[job.state] ?? 0) + 1;
    return counts;
  }, {});
  const recentFailures = jobs.filter((job) => job.state === "failed").slice(0, 3);
  return (
    <section className="page">
      <div className="page-heading">
        <div><span className="kicker">01 / SYSTEM</span><h1>{t("page.system.title")}</h1><p>{t("page.system.copy")}</p></div>
        <span className={`status-pill ${health?.status === "ready" ? "ready" : "pending"}`}><i />{health?.status ?? (error ? "unavailable" : "checking")}</span>
      </div>
      <div className="pulse-grid">
        <div className="pulse-card feature-card"><div className="card-label">SOURCE LIBRARY</div><div className="big-number">MM</div><div className="card-detail">D:/Music/MM · read-only</div><div className="wave-ribbon" aria-hidden="true">{Array.from({ length: 34 }, (_, index) => <i key={index} style={{ height: `${18 + ((index * 29) % 54)}%` }} />)}</div></div>
        <div className="pulse-card"><div className="card-label">DEPENDENCIES</div><div className="dependency-list">{entries.length ? entries.map(([name, state]) => <div className="dependency" key={name}><span>{name.replace("object_storage", "object storage")}</span><strong className={state === "ready" ? "text-ready" : "text-muted"}>{state}</strong></div>) : <div className="skeleton-line">{error || "Waiting for protected health…"}</div>}</div></div>
        <div className="pulse-card"><div className="card-label">OBJECT STORAGE</div>{storage ? <><div className="storage-summary"><strong>{String(storage.backend ?? "unknown")}</strong><span>{String(storage.durable_reference_count ?? 0)} durable refs</span></div><div className="dependency-list">{capabilities.length ? capabilities.map(([name, state]) => <div className="dependency" key={name}><span>{name.replaceAll("_", " ")}</span><strong className={state === "ready" || state === "passed" ? "text-ready" : "text-muted"}>{state}</strong></div>) : <div className="skeleton-line">No capability observations</div>}</div><small className="card-detail">{storage.deletion_audit_count == null ? "Deletion audit unavailable" : `${String(storage.deletion_audit_count)} deletion audits recorded`}</small></> : <div className="skeleton-line">{storageError || "Reading storage status…"}</div>}</div>
        <div className="pulse-card job-pulse-card"><div className="card-label">WORK QUEUE</div>{jobs.length ? <><div className="job-counts">{["running", "queued", "failed", "succeeded", "cancelled"].map((state) => <Link to={`/jobs?state=${state}`} key={state} className={`job-count ${state}`}><strong>{jobCounts[state] ?? 0}</strong><small>{state}</small></Link>)}</div>{recentFailures.length ? <div className="recent-failures"><span className="card-label">LATEST FAILURES</span>{recentFailures.map((job) => <Link to={`/jobs/${job.id}`} key={job.id}><strong>{job.kind}</strong><small>{job.error_code ?? "handler_failed"}</small></Link>)}</div> : <small className="card-detail">No failed jobs in the latest 100 records.</small>}</> : <div className="skeleton-line">{jobsError || "No jobs recorded yet."}</div>}</div>
        <div className="pulse-card provider-pulse-card"><div className="card-label">PROVIDER BINDINGS</div>{providers.length ? <div className="dependency-list">{providers.map((provider) => <div className="dependency" key={provider.provider_id}><span>{provider.provider_id}</span><strong className={provider.configured && provider.evidence_status === "passed" ? "text-ready" : "text-muted"}>{provider.configured ? provider.evidence_status : "not configured"}</strong></div>)}</div> : <div className="skeleton-line">{providersError || "No provider bindings recorded."}</div>}<small className="card-detail">Configuration and evidence only; no provider is called from this dashboard.</small></div>
        <div className="pulse-card gate-card"><div className="card-label">GUARDED CAPABILITIES</div><div className="gate-row"><span className="gate-icon">⌁</span><div><strong>Generation</strong><small>human gate · locked</small></div></div><div className="gate-row"><span className="gate-icon">◎</span><div><strong>Native-speaker QC</strong><small>evidence required · locked</small></div></div><div className="gate-row"><span className="gate-icon">↗</span><div><strong>Performer workflow</strong><small>rights evidence · locked</small></div></div></div>
      </div>
      <div className="maintenance-panel">
        <div className="card-label">STORAGE MAINTENANCE</div>
        <p className="card-detail">Read-only scans are available to all operators. Cleanup and hash verification require an admin/reviewer role and always write an audit event.</p>
        <div className="maintenance-actions">
          <button className="secondary-button" onClick={scan} disabled={maintenanceBusy}>Scan orphans</button>
          <button className="secondary-button" onClick={sweep} disabled={maintenanceBusy}>Sweep expired ingestion</button>
          <label className="maintenance-input">Asset ID<input value={assetId} onChange={(event) => setAssetId(event.target.value)} placeholder="asset_…" /></label>
          <button className="secondary-button" onClick={verify} disabled={maintenanceBusy || !assetId.trim()}>Verify asset hash</button>
        </div>
        {inventory && <div className="maintenance-result"><strong>Inventory {inventory.inventory_sha256.slice(0, 16)}…</strong><span>{inventory.candidates.length} candidates · grace {Math.round(inventory.grace_period_seconds / 3600)}h</span><div className="maintenance-actions"><button className="secondary-button" onClick={approve} disabled={maintenanceBusy || Boolean(approval)}>Create admin approval</button>{approval && <><button className="secondary-button" onClick={() => cleanup(true)} disabled={maintenanceBusy}>Dry-run cleanup</button><button className="primary-button" onClick={() => cleanup(false)} disabled={maintenanceBusy}>Execute approved cleanup</button></>}</div></div>}
        {maintenanceMessage && <div className="notice compact"><span className="notice-mark">i</span><p>{maintenanceMessage}</p></div>}
        {maintenanceError && <div className="notice compact error"><span className="notice-mark">!</span><p>{maintenanceError}</p></div>}
      </div>
      <div className="notice"><span className="notice-mark">i</span><p>Metadata analysis is factual and local. Unknown benchmarks, human ratings, and provider capability claims remain unknown until their evidence gates are accepted.</p></div>
    </section>
  );
}

