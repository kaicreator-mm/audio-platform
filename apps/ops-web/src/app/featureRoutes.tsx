import { lazy, Suspense } from "react";
import type { ComponentType, LazyExoticComponent, ReactNode } from "react";

// Route metadata lives here (eager, tiny) while every page component loads
// lazily behind a Suspense boundary, so the entry bundle stays small and each
// feature chunk is fetched only when its route is entered.
export type FeatureRoute = {
  path: string;
  element: ReactNode;
  errorElement?: ReactNode;
};

export function RouteSuspense({ children }: { children: ReactNode }) {
  return <Suspense fallback={<PageFallback />}>{children}</Suspense>;
}

export function PageFallback() {
  return <section className="page"><div className="empty-state"><span className="spinner" />Loading this section…</div></section>;
}

export function RouteFallbackError() {
  return <section className="page"><div className="empty-state error-state"><strong>Could not load this section.</strong><span>The page code failed to load — check the network and refresh.</span></div></section>;
}

const page = (Component: LazyExoticComponent<ComponentType>) =>
  ({ element: <RouteSuspense><Component /></RouteSuspense>, errorElement: <RouteFallbackError /> });

const LazyActivities = lazy(() => import("../features/activities/Activities").then((m) => ({ default: m.Activities })));
const LazyAnalysisInspector = lazy(() => import("../features/analysis/AnalysisInspector").then((m) => ({ default: m.AnalysisInspector })));
const LazyAssetInspector = lazy(() => import("../features/assets/AssetInspector").then((m) => ({ default: m.AssetDetail })));
const LazyBenchmarkStatus = lazy(() => import("../features/benchmarks/BenchmarkStatus").then((m) => ({ default: m.BenchmarkStatus })));
const LazyEvalRunDetail = lazy(() => import("../features/evals/EvalRunDetail").then((m) => ({ default: m.EvalRunDetail })));
const LazyEvalRuns = lazy(() => import("../features/evals/EvalRuns").then((m) => ({ default: m.EvalRuns })));
const LazyEvidenceDetail = lazy(() => import("../features/evidence/EvidenceDetail").then((m) => ({ default: m.EvidenceDetail })));
const LazyEvidenceView = lazy(() => import("../features/evidence/EvidenceView").then((m) => ({ default: m.EvidenceView })));
const LazyHarnessWorkbench = lazy(() => import("../features/harness/HarnessWorkbench").then((m) => ({ default: m.HarnessWorkbench })));
const LazyHarnessPackageDetail = lazy(() => import("../features/harness/HarnessPackageDetail").then((m) => ({ default: m.HarnessPackageDetail })));
const LazyHarnessVersionDetail = lazy(() => import("../features/harness/HarnessVersionDetail").then((m) => ({ default: m.HarnessVersionDetail })));
const LazyRequestGeneration = lazy(() => import("../features/generation/RequestGeneration").then((m) => ({ default: m.RequestGeneration })));
const LazyJobDetail = lazy(() => import("../features/jobs/JobDetail").then((m) => ({ default: m.JobDetail })));
const LazyJobList = lazy(() => import("../features/jobs/JobList").then((m) => ({ default: m.JobList })));
const LazyOperationDetail = lazy(() => import("../features/operations/OperationDetail").then((m) => ({ default: m.OperationDetail })));
const LazyOperations = lazy(() => import("../features/operations/Operations").then((m) => ({ default: m.Operations })));
const LazyOperatorDetail = lazy(() => import("../features/operators/OperatorDetail").then((m) => ({ default: m.OperatorDetail })));
const LazyOperators = lazy(() => import("../features/operators/Operators").then((m) => ({ default: m.Operators })));
const LazyPerformanceOrderDetail = lazy(() => import("../features/performers/PerformanceOrderDetail").then((m) => ({ default: m.PerformanceOrderDetail })));
const LazyPerformanceOrders = lazy(() => import("../features/performers/PerformanceOrders").then((m) => ({ default: m.PerformanceOrders })));
const LazyPerformerTasks = lazy(() => import("../features/performers/PerformerTasks").then((m) => ({ default: m.PerformerTasks })));
const LazyQcWorkbench = lazy(() => import("../features/qc/QcWorkbench").then((m) => ({ default: m.QcWorkbench })));
const LazySongDetail = lazy(() => import("../features/songs/SongDetail").then((m) => ({ default: m.SongDetail })));
const LazySongList = lazy(() => import("../features/songs/SongList").then((m) => ({ default: m.SongList })));
const LazySystemStatus = lazy(() => import("../features/system/SystemStatus").then((m) => ({ default: m.SystemStatus })));
const LazyVersionDetail = lazy(() => import("../features/versions/VersionDetail").then((m) => ({ default: m.VersionDetail })));

export const featureRoutes: FeatureRoute[] = [
  { path: "/", ...page(LazySystemStatus) },
  { path: "/songs", ...page(LazySongList) },
  { path: "/songs/:songId", ...page(LazySongDetail) },
  { path: "/jobs", ...page(LazyJobList) },
  { path: "/jobs/:jobId", ...page(LazyJobDetail) },
  { path: "/operators", ...page(LazyOperators) },
  { path: "/operators/:operatorId", ...page(LazyOperatorDetail) },
  { path: "/operations", ...page(LazyOperations) },
  { path: "/operations/:operationId", ...page(LazyOperationDetail) },
  { path: "/activities", ...page(LazyActivities) },
  { path: "/eval", ...page(LazyEvalRuns) },
  { path: "/eval/:runId", ...page(LazyEvalRunDetail) },
  { path: "/evidence", ...page(LazyEvidenceView) },
  { path: "/evidence/:runId", ...page(LazyEvidenceDetail) },
  { path: "/benchmarks", ...page(LazyBenchmarkStatus) },
  { path: "/generation", ...page(LazyRequestGeneration) },
  { path: "/harness", ...page(LazyHarnessWorkbench) },
  { path: "/harness/packages/:packageId", ...page(LazyHarnessPackageDetail) },
  { path: "/harness/packages/:packageId/versions/:version", ...page(LazyHarnessVersionDetail) },
  { path: "/qc", ...page(LazyQcWorkbench) },
  { path: "/performers", ...page(LazyPerformerTasks) },
  { path: "/performance-orders", ...page(LazyPerformanceOrders) },
  { path: "/performance-orders/:orderId", ...page(LazyPerformanceOrderDetail) },
  { path: "/assets/:assetId", ...page(LazyAssetInspector) },
  { path: "/analysis/:assetId", ...page(LazyAnalysisInspector) },
  { path: "/versions/:versionId", ...page(LazyVersionDetail) },
];