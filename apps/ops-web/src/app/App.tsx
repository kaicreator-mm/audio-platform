import { NavLink, Outlet } from "react-router-dom";
import { useState } from "react";
import { SessionGate, useSession } from "../features/session/SessionGate";
import { LanguageSwitcher, useI18n } from "../i18n";

const nav = [
  ["/", "nav.overview", "nav.overviewLocal"],
  ["/songs", "nav.library", "nav.libraryLocal"],
  ["/jobs", "nav.jobs", "nav.jobsLocal"],
  ["/operators", "nav.operators", "nav.operatorsLocal"],
  ["/operations", "nav.operations", "nav.operationsLocal"],
  ["/activities", "nav.activity", "nav.activityLocal"],
  ["/eval", "nav.evaluation", "nav.evaluationLocal"],
  ["/evidence", "nav.evidence", "nav.evidenceLocal"],
  ["/benchmarks", "nav.benchmarks", "nav.benchmarksLocal"],
  ["/generation", "nav.generation", "nav.generationLocal"],
  ["/harness", "nav.harness", "nav.harnessLocal"],
  ["/qc", "nav.qc", "nav.qcLocal"],
  ["/performers", "nav.performers", "nav.performersLocal"],
  ["/performance-orders", "nav.performanceOrders", "nav.performanceOrdersLocal"],
];

function Shell() {
  const { signOut, token } = useSession();
  const { t } = useI18n();
  const [compact, setCompact] = useState(false);
  return (
    <div className={`app-shell ${compact ? "is-compact" : ""}`}>
      <aside className="rail">
        <div className="brand-mark" aria-label="MM Studio">
          <span className="brand-glyph">MM</span><span className="brand-caption">studio / intranet</span>
        </div>
        <div className="rail-rule" />
        <nav aria-label={t("shell.primaryNavigation")} className="nav-list">
          {nav.map(([path, label, local]) => <NavLink key={path} to={path} end={path === "/"} className={({ isActive }) => isActive ? "nav-link active" : "nav-link"}><span>{t(label)}</span><small>{t(local)}</small></NavLink>)}
        </nav>
        <div className="rail-footer">
          <button className="icon-button" onClick={() => setCompact(!compact)} aria-label={t("shell.toggleCompact")}>{compact ? "→" : "←"}</button>
          <LanguageSwitcher />
          <button className="quiet-button" onClick={signOut}>{t("shell.signOut")}</button>
          <span className="token-dot" title={t("shell.memorySession")}><i />{t("shell.memorySession")}</span>
        </div>
      </aside>
      <main className="main-column">
        <header className="topbar"><span className="eyebrow">{t("shell.eyebrow")}</span><span className="topbar-status"><i /> {t("shell.protected")}</span><span className="topbar-token">{token ? t("shell.operatorSession") : t("shell.signedOut")}</span></header>
        <div className="content-wrap"><Outlet /></div>
      </main>
    </div>
  );
}

export function App() { return <SessionGate><Shell /></SessionGate>; }
