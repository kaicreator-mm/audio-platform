/**
 * Harness Workbench — package list (P0-11).
 *
 * Domain semantics only: display name, purpose, version count and where the
 * three mutable alias pointers currently sit. Registry rows and JSON payloads
 * never appear as the primary experience; identifiers stay secondary.
 */
import "./harness-workbench.css";
import { useCallback, useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { useApiList } from "../../api/useApiList";
import type { HarnessRegistryEntry } from "../../api/client";
import { useI18n } from "../../i18n";
import { useSession } from "../session/SessionGate";
import { aliasPointers } from "./harnessWorkbenchModel";

export function HarnessWorkbench() {
  const { api } = useSession();
  const { t } = useI18n();
  const { items, state, error, load } = useApiList<HarnessRegistryEntry>(
    () => api.harnessPackages(),
    "Could not load the harness registry",
  );
  const [query, setQuery] = useState("");

  useEffect(() => { void load(); }, [api, load]);

  const filtered = useMemo(() => {
    const needle = query.trim().toLowerCase();
    if (!needle) return items;
    return items.filter(({ package: pkg }) =>
      [pkg.display_name, pkg.package_id, pkg.description].some((field) => field.toLowerCase().includes(needle)));
  }, [items, query]);

  return <section className="page">
    <div className="page-heading split">
      <div><span className="kicker">HARNESS / REGISTRY</span><h1>{t("page.harness.title")}</h1><p>{t("page.harness.copy")}</p></div>
      <button className="secondary-button" onClick={() => void load()} disabled={state === "loading"}>{t("page.harness.refresh")}</button>
    </div>
    {state === "loading" && <div className="empty-state"><span className="spinner" />Reading the harness registry…</div>}
    {state === "error" && <div className="empty-state error-state"><strong>Could not read the harness registry.</strong><span>{error}</span><button className="quiet-button" onClick={() => void load()}>Try again</button></div>}
    {state === "empty" && <div className="empty-state"><span className="empty-glyph">⌘</span><strong>No harness packages registered.</strong><span>Register a package with at least one version to make it resolvable here.</span></div>}
    {state === "ready" && <>
      <div className="harness-wb-toolbar">
        <input
          className="harness-wb-search"
          type="search"
          value={query}
          onChange={(event) => setQuery(event.target.value)}
          placeholder={t("page.harness.searchPlaceholder")}
          aria-label={t("page.harness.search")}
        />
        <span className="harness-wb-count">{filtered.length === items.length ? t("page.harness.packageCount", { count: String(items.length) }) : t("page.harness.filteredCount", { count: String(filtered.length), total: String(items.length) })}</span>
      </div>
      <div className="harness-wb-stack">
        {filtered.map(({ package: pkg, versions, aliases }) => <article className="harness-wb-card" key={pkg.package_id}>
          <div className="harness-wb-card-head">
            <Link to={`/harness/packages/${pkg.package_id}`}>{pkg.display_name}</Link>
            <span className="harness-wb-package-id">{pkg.package_id}</span>
          </div>
          <p className="harness-wb-card-description">{pkg.description}</p>
          <div className="harness-wb-card-meta">
            <span>{t("page.harness.versionCount", { count: String(versions.length) })}</span>
            {aliasPointers(aliases).filter((pointer) => pointer.set).map((pointer) => (
              <span key={pointer.alias}><span className={`harness-wb-badge alias-${pointer.alias}`}>{pointer.aliasLabel}</span>{" "}<small>→ {pointer.targetVersionLabel}</small></span>
            ))}
            {(pkg.depends_on ?? []).map((dependency) => <span className="harness-wb-dep" key={dependency}>{dependency}</span>)}
          </div>
        </article>)}
      </div>
      {filtered.length === 0 && <div className="empty-inline">No package matches this search.</div>}
    </>}
  </section>;
}
