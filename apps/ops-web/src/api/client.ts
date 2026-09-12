import type {
  Activity,
  Asset,
  AssetAnalysis,
  Benchmark,
  CleanupApproval,
  CleanupResult,
  DiagnosisResult,
  Evidence,
  EvidenceExport,
  EvalRun,
  ExportReceipt,
  Health,
  HarnessAliasAuditEntry,
  HarnessAliasEntry,
  HarnessAliasResolution,
  HarnessPackage,
  HarnessPin,
  HarnessSnapshot,
  HarnessSnapshotSummary,
  HarnessVersion,
  ImportReceipt,
  Job,
  JobReceipt,
  Operation,
  Operator,
  OrphanInventory,
  Page,
  PerformanceOrder,
  PerformerTask,
  ProviderList,
  ProviderStatus,
  QcResult,
  Rating,
  Song,
  StorageStatus,
  SweepResult,
  UploadPart,
  UploadPartReceipt,
  UploadSession,
  UploadWriteReceipt,
  VerifyResult,
  Version,
  VersionComparison,
  VersionEdge,
  VersionGraph,
  Waveform,
} from "./generated";

export class ApiError extends Error {
  constructor(public status: number, public code: string, message: string, public requestId?: string, options?: ErrorOptions) {
    super(message, options);
    this.name = "ApiError";
  }
}

export type ApiClient = ReturnType<typeof createApiClient>;

/**
 * Wire shape of the Harness registry read model (P0-09
 * ``package_registry_view``): one package row plus its versions and alias
 * pointers, fetched in bulk so the workbench never becomes an N+1 tree.
 */
export type HarnessRegistryEntry = {
  package: HarnessPackage;
  versions: HarnessVersion[];
  aliases: HarnessAliasEntry[];
};

export type HarnessAliasKind = "active" | "shadow" | "candidate";

export type ApiClientOptions = {
  baseUrl?: string;
  /** Fired at most once per client instance the first time a protected request answers 401. */
  onUnauthorized?: () => void;
};

// A transport failure leaves the outcome unknown: the server may or may not
// have committed. Requests carrying an Idempotency-Key can therefore be
// retried safely — the key is the identity of the logical mutation attempt,
// so every retry sends the same key instead of minting a new attempt.
const TRANSPORT_RETRY_DELAY_MS = 300;
const TRANSPORT_MAX_TRIES = 3;

export function createApiClient(token: string, options: ApiClientOptions = {}) {
  const { baseUrl = "" } = options;
  let unauthorizedSignalled = false;

  const unauthorized = (response: Response) => {
    if (response.status === 401 && !unauthorizedSignalled) {
      unauthorizedSignalled = true;
      options.onUnauthorized?.();
    }
  };

  const headersFor = (init: RequestInit): Headers => {
    const headers = new Headers(init.headers);
    if (!headers.has("Accept")) headers.set("Accept", "application/json");
    headers.set("Authorization", `Bearer ${token}`);
    if (init.body && !headers.has("Content-Type")) headers.set("Content-Type", "application/json");
    return headers;
  };

  const request = async <T>(path: string, init: RequestInit = {}): Promise<T> => {
    const headers = headersFor(init);
    const retriesAllowed = headers.has("Idempotency-Key");
    for (let attempt = 1; ; attempt++) {
      let response: Response;
      try {
        response = await fetch(`${baseUrl}${path}`, { ...init, headers: new Headers(headers) });
      } catch (cause) {
        if (retriesAllowed && attempt < TRANSPORT_MAX_TRIES) {
          await new Promise((resolve) => setTimeout(resolve, TRANSPORT_RETRY_DELAY_MS * attempt));
          continue;
        }
        throw new ApiError(0, "network_error", retriesAllowed ? `Network request failed after ${attempt} attempts` : "Network request failed", undefined, { cause });
      }
      unauthorized(response);
      const requestId = response.headers.get("X-Correlation-ID") ?? undefined;
      let payload: unknown = null;
      try { payload = await response.json(); } catch { /* empty response */ }
      if (!response.ok) {
        const error = (payload as { error?: { code?: string; message?: string } } | null)?.error;
        throw new ApiError(response.status, error?.code ?? "request_error", error?.message ?? "Request failed", requestId);
      }
      return payload as T;
    }
  };

  return {
    health: () => request<Health>("/api/system/health"),
    songs: (params = "") => request<Page<Song>>(`/api/songs${params}`),
    song: (id: string) => request<Song>(`/api/songs/${encodeURIComponent(id)}`),
    createSong: (title: string, idempotencyKey: string = crypto.randomUUID()) => request<Song>("/api/songs", { method: "POST", headers: { "Idempotency-Key": idempotencyKey }, body: JSON.stringify({ title }) }),
    scan: (idempotencyKey: string = crypto.randomUUID()) => request<JobReceipt>("/api/songs/scan", { method: "POST", headers: { "Idempotency-Key": idempotencyKey } }),
    analyze: (songId: string, inputVersionId: string, analyzerKind = "media.metadata", parameters: Record<string, unknown> = {}) => request<JobReceipt>("/api/analysis", { method: "POST", headers: { "Idempotency-Key": crypto.randomUUID() }, body: JSON.stringify({ song_id: songId, input_version_id: inputVersionId, analyzer_kind: analyzerKind, parameters }) }),
    generate: (input: { songId: string; useCase: string; providerId: string; modelId: string; evidenceKey: string; parameters?: Record<string, unknown> }, idempotencyKey: string = crypto.randomUUID()) => request<JobReceipt>("/api/generation", { method: "POST", headers: { "Idempotency-Key": idempotencyKey }, body: JSON.stringify({ song_id: input.songId, use_case: input.useCase, provider_id: input.providerId, model_id: input.modelId, evidence_key: input.evidenceKey, parameters: input.parameters ?? {} }) }),
    qcResults: (versionId: string, params = "") => request<Page<QcResult>>(`/api/qc?version_id=${encodeURIComponent(versionId)}${params}`),
    performerTasks: (params = "") => request<Page<PerformerTask>>(`/api/performers/tasks${params}`),
    performanceOrders: (params = "") => request<Page<PerformanceOrder>>(`/api/performance-orders${params}`),
    performanceOrder: (id: string) => request<PerformanceOrder>(`/api/performance-orders/${encodeURIComponent(id)}`),
    canonicalize: (songId: string, inputVersionId: string) => request<JobReceipt>("/api/canonicalize", { method: "POST", headers: { "Idempotency-Key": crypto.randomUUID() }, body: JSON.stringify({ song_id: songId, input_version_id: inputVersionId }) }),
    createUploadSession: (input: { songId: string; filename: string; mediaType: string; sizeBytes: number; contentHash: string; multipart?: boolean }, idempotencyKey: string = crypto.randomUUID()) => request<UploadSession>("/api/assets/upload-sessions", { method: "POST", headers: { "Idempotency-Key": idempotencyKey }, body: JSON.stringify({ song_id: input.songId, filename: input.filename, media_type: input.mediaType, size_bytes: input.sizeBytes, content_hash: input.contentHash, multipart: input.multipart ?? false }) }),
    uploadBytes: (uploadId: string, bytes: Blob, uploadToken: string, mediaType: string, idempotencyKey: string = crypto.randomUUID()) => request<UploadWriteReceipt>(`/api/assets/uploads/${encodeURIComponent(uploadId)}`, { method: "PUT", headers: { "Idempotency-Key": idempotencyKey, "X-Upload-Token": uploadToken, "Content-Type": mediaType }, body: bytes }),
    uploadPart: (uploadId: string, partNumber: number, bytes: Blob, uploadToken: string, mediaType: string, idempotencyKey: string = crypto.randomUUID()) => request<UploadPartReceipt>(`/api/assets/uploads/${encodeURIComponent(uploadId)}/parts/${partNumber}`, { method: "PUT", headers: { "Idempotency-Key": idempotencyKey, "X-Upload-Token": uploadToken, "Content-Type": mediaType }, body: bytes }),
    importUpload: (uploadId: string, completedParts: UploadPart[] = [], idempotencyKey: string = crypto.randomUUID()) => request<ImportReceipt>("/api/assets/imports", { method: "POST", headers: { "Idempotency-Key": idempotencyKey }, body: JSON.stringify({ upload_id: uploadId, completed_parts: completedParts }) }),
    asset: (id: string) => request<Asset>(`/api/assets/${encodeURIComponent(id)}`),
    versions: (songId: string) => request<VersionGraph>(`/api/songs/${encodeURIComponent(songId)}/versions`),
    version: (id: string) => request<Version>(`/api/versions/${encodeURIComponent(id)}`),
    compareVersions: (leftId: string, rightId: string) => request<VersionComparison>(`/api/versions/${encodeURIComponent(leftId)}/compare/${encodeURIComponent(rightId)}`),
    selectVersion: (songId: string, versionId: string, expectedSongRevision: number, idempotencyKey: string = crypto.randomUUID()) => request<Song>(`/api/songs/${encodeURIComponent(songId)}/versions/${encodeURIComponent(versionId)}/select`, { method: "POST", headers: { "Idempotency-Key": idempotencyKey }, body: JSON.stringify({ expected_song_revision: expectedSongRevision }) }),
    finalizeVersion: (versionId: string, expectedState = "draft", idempotencyKey: string = crypto.randomUUID()) => request<Version>(`/api/versions/${encodeURIComponent(versionId)}/finalize`, { method: "POST", headers: { "Idempotency-Key": idempotencyKey }, body: JSON.stringify({ expected_state: expectedState }) }),
    exportVersion: (versionId: string, assetRole = "audio.source", disposition = "inline", idempotencyKey: string = crypto.randomUUID()) => request<ExportReceipt>(`/api/versions/${encodeURIComponent(versionId)}/exports`, { method: "POST", headers: { "Idempotency-Key": idempotencyKey }, body: JSON.stringify({ asset_role: assetRole, disposition }) }),
    downloadAsset: async (assetId: string): Promise<Blob> => {
      const response = await fetch(`${baseUrl}/api/assets/${encodeURIComponent(assetId)}/download`, { headers: headersFor({ headers: { Accept: "audio/*" } }) });
      unauthorized(response);
      if (!response.ok) throw new ApiError(response.status, "download_failed", "Could not download asset", response.headers.get("X-Correlation-ID") ?? undefined);
      return response.blob();
    },
    jobs: (params = "") => request<Page<Job>>(`/api/jobs${params}`),
    job: (id: string) => request<Job>(`/api/jobs/${encodeURIComponent(id)}`),
    operations: (params = "") => request<Page<Operation>>(`/api/operations${params}`),
    activities: (songId: string, params = "") => {
      const suffix = params ? (params.startsWith("?") ? `&${params.slice(1)}` : params) : "";
      return request<Page<Activity>>(`/api/activities?song_id=${encodeURIComponent(songId)}${suffix}`);
    },
    evalRuns: (params = "") => request<Page<EvalRun>>(`/api/eval/runs${params}`),
    evalRun: (id: string) => request<EvalRun>(`/api/eval/runs/${encodeURIComponent(id)}`),
    closeEvalRun: (id: string, expectedState = "open", idempotencyKey: string = crypto.randomUUID()) => request<EvalRun>(`/api/eval/runs/${encodeURIComponent(id)}/close`, { method: "POST", headers: { "Idempotency-Key": idempotencyKey }, body: JSON.stringify({ expected_state: expectedState }) }),
    submitRating: (runId: string, input: { itemId: string; metricId: string; value: unknown }, idempotencyKey: string = crypto.randomUUID()) => request<Rating>(`/api/eval/runs/${encodeURIComponent(runId)}/ratings`, { method: "POST", headers: { "Idempotency-Key": idempotencyKey }, body: JSON.stringify({ item_id: input.itemId, metric_id: input.metricId, value: input.value }) }),
    evidence: (params = "") => request<Page<Evidence>>(`/api/evidence${params}`),
    evidenceRun: (id: string, params = "") => request<Evidence>(`/api/evidence/${encodeURIComponent(id)}${params}`),
    exportEvidence: (id: string, input: { specId?: string; specHash?: string; candidate?: string }, idempotencyKey: string = crypto.randomUUID()) => request<EvidenceExport>(`/api/evidence/${encodeURIComponent(id)}/exports`, { method: "POST", headers: { "Idempotency-Key": idempotencyKey }, body: JSON.stringify({ spec_id: input.specId, spec_hash: input.specHash, candidate: input.candidate }) }),
    benchmarks: (params = "") => request<Page<Benchmark>>(`/api/benchmarks${params}`),
    benchmark: (id: string) => request<Benchmark>(`/api/benchmarks/${encodeURIComponent(id)}`),
    providers: () => request<ProviderList>("/api/system/providers"),
    storage: () => request<StorageStatus>("/api/system/storage"),
    scanOrphans: (idempotencyKey: string = crypto.randomUUID()) => request<OrphanInventory>("/api/system/storage/orphans/scan", { method: "POST", headers: { "Idempotency-Key": idempotencyKey } }),
    approveOrphans: (inventory: OrphanInventory, idempotencyKey: string = crypto.randomUUID()) => request<CleanupApproval>("/api/system/storage/orphans/approve", { method: "POST", headers: { "Idempotency-Key": idempotencyKey }, body: JSON.stringify({ inventory }) }),
    cleanupOrphans: (inventory: OrphanInventory, approval: CleanupApproval | null = null, dryRun = true, idempotencyKey: string = crypto.randomUUID()) => request<CleanupResult>("/api/system/storage/orphans/cleanup", { method: "POST", headers: { "Idempotency-Key": idempotencyKey }, body: JSON.stringify({ inventory, approval, dry_run: dryRun }) }),
    sweepExpiredIngestion: (idempotencyKey: string = crypto.randomUUID()) => request<SweepResult>("/api/system/storage/ingestion/sweep", { method: "POST", headers: { "Idempotency-Key": idempotencyKey } }),
    verifyAsset: (assetId: string, idempotencyKey: string = crypto.randomUUID()) => request<VerifyResult>(`/api/system/storage/assets/${encodeURIComponent(assetId)}/verify`, { method: "POST", headers: { "Idempotency-Key": idempotencyKey } }),
    operators: (params = "") => request<Page<Operator>>(`/api/operators${params}`),
    operator: (id: string) => request<Operator>(`/api/operators/${encodeURIComponent(id)}`),
    operation: (id: string) => request<Operation>(`/api/operations/${encodeURIComponent(id)}`),
    activity: (id: string) => request<Activity>(`/api/activities/${encodeURIComponent(id)}`),
    waveform: (id: string, maxPoints = 2000) => request<Waveform>(`/api/assets/${encodeURIComponent(id)}/waveform?max_points=${maxPoints}`),
    assetAnalysis: (id: string) => request<AssetAnalysis>(`/api/assets/${encodeURIComponent(id)}/analysis`),
    cancelJob: (id: string, reason: string) => request<Job>(`/api/jobs/${encodeURIComponent(id)}/cancel`, { method: "POST", headers: { "Idempotency-Key": crypto.randomUUID() }, body: JSON.stringify({ reason }) }),
    retryJob: (id: string, reason: string) => request<JobReceipt>(`/api/jobs/${encodeURIComponent(id)}/retry`, { method: "POST", headers: { "Idempotency-Key": crypto.randomUUID() }, body: JSON.stringify({ reason }) }),
    diagnose: (id: string, policyId = "metadata-only") => request<DiagnosisResult>(`/api/versions/${encodeURIComponent(id)}/diagnosis`, { method: "POST", headers: { "Idempotency-Key": crypto.randomUUID() }, body: JSON.stringify({ policy_id: policyId }) }),
    // Harness registry reads (P0-09 surface, P0-11 workbench). Read-only: the
    // minimal UI displays domain semantics; compile/promote stay out of scope.
    harnessPackages: () => request<Page<HarnessRegistryEntry>>("/api/harness/packages"),
    harnessPackage: (packageId: string) => request<HarnessRegistryEntry>(`/api/harness/packages/${encodeURIComponent(packageId)}`),
    harnessVersions: (packageId: string) => request<Page<HarnessVersion>>(`/api/harness/packages/${encodeURIComponent(packageId)}/versions`),
    harnessVersion: (packageId: string, version: string) => request<HarnessVersion>(`/api/harness/packages/${encodeURIComponent(packageId)}/versions/${encodeURIComponent(version)}`),
    harnessAliases: (packageId: string) => request<Page<HarnessAliasEntry>>(`/api/harness/packages/${encodeURIComponent(packageId)}/aliases`),
    harnessAlias: (packageId: string, alias: HarnessAliasKind) => request<HarnessAliasResolution>(`/api/harness/packages/${encodeURIComponent(packageId)}/aliases/${alias}`),
    harnessAliasAudit: (packageId: string, alias: HarnessAliasKind) => request<Page<HarnessAliasAuditEntry>>(`/api/harness/packages/${encodeURIComponent(packageId)}/aliases/${alias}/audit`),
    harnessAliasResolve: (packageId: string, alias: HarnessAliasKind) => request<HarnessPin>(`/api/harness/packages/${encodeURIComponent(packageId)}/aliases/${alias}/resolve`),
    harnessSnapshots: (packageId: string) => request<Page<HarnessSnapshotSummary>>(`/api/harness/packages/${encodeURIComponent(packageId)}/snapshots`),
    harnessSnapshot: (snapshotId: string) => request<HarnessSnapshot>(`/api/harness/snapshots/${encodeURIComponent(snapshotId)}`),
  };
}
