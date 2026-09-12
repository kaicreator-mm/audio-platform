/**
 * P0-11 Harness Workbench — route/render tests.
 *
 * Follows the existing ops-web frontend test mode (App.test.tsx): no backend
 * is started — the global fetch is stubbed with wire-accurate P0-09 payloads
 * (the nested package registry read model, snapshot payloads) and the pages
 * render through the real App layout + router so route reachability and the
 * shell integration are proven, not assumed.
 */
import { fireEvent, render, screen, within } from "@testing-library/react";
import { createBrowserRouter, RouterProvider } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import { App } from "../../app/App";
import { featureRoutes } from "../../app/featureRoutes";

// ---------------------------------------------------------------- test server

const json = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } });

type HandlerResult = { status?: number; body?: unknown } | undefined;
type Handler = (path: string) => HandlerResult;

function stubOpsApi(handler: Handler) {
  vi.stubGlobal("fetch", vi.fn(async (input: RequestInfo | URL) => {
    const url = typeof input === "string" ? input : input instanceof URL ? input.href : input.url;
    const path = url.replace(/^https?:\/\/[^/]+/, "");
    // SessionGate verifies the token against the songs list before sign-in.
    if (path.startsWith("/api/songs")) return json({ items: [], next_cursor: null });
    const result = handler(path);
    if (!result) return json({ error: { code: "unmocked", message: `no mock for ${path}` } }, 500);
    return json(result.body ?? {}, result.status ?? 200);
  }));
}

function renderAt(path: string) {
  window.history.pushState({}, "", path);
  const router = createBrowserRouter([{ path: "/", element: <App />, children: featureRoutes }]);
  return render(<RouterProvider router={router} />);
}

async function signIn() {
  const tokenInput = await screen.findByLabelText("Operator token");
  fireEvent.change(tokenInput, { target: { value: "t".repeat(32) } });
  fireEvent.submit(tokenInput.closest("form")!);
}

// ------------------------------------------------------------------- fixtures

const PKG = "audio.delivery";
const COMPILED_AT = "2026-02-01T00:00:00Z";

const versionRow = (version: string, overrides: Record<string, unknown> = {}) => ({
  version_id: `${PKG}@${version}`,
  package_id: PKG,
  version,
  status: "active",
  execution_mode: "assisted",
  risk_level: "medium",
  primitive_ids: [`${PKG}.standard.loudness`, `${PKG}.technique.headroom`],
  created_at: "2026-01-01T00:00:00Z",
  created_by: "harness-keeper",
  updated_at: "2026-01-02T00:00:00Z",
  ...overrides,
});

const snapshotPrimitive = (overrides: Record<string, unknown>) => ({
  schema: "apx.harness.resolved-primitive/v1",
  primitive_id: `${PKG}.standard.loudness`,
  kind: "standard",
  name: "Loudness gate",
  authority: "hard",
  risk_level: "low",
  goal: "Keep programmes inside the loudness target.",
  rule_ids: [`${PKG}.rule.bs1770`],
  provenance_refs: [
    { ref: "std://itu-r-bs.1770", kind: "standard" },
    { ref: "book://mixing-101", kind: "textbook" },
  ],
  ...overrides,
});

const V1_PRIMITIVES = [
  snapshotPrimitive({}),
  snapshotPrimitive({
    primitive_id: `${PKG}.technique.headroom`,
    kind: "technique",
    name: "Headroom check",
    authority: "suggestion",
    goal: "Verify recording headroom before processing.",
    rule_ids: [],
    provenance_refs: [{ ref: "note://expert-9", kind: "expert_note" }],
  }),
  snapshotPrimitive({
    primitive_id: `${PKG}.constraint.sample-rate-floor`,
    kind: "constraint",
    name: "Sample-rate floor",
    authority: "hard",
    goal: "Never process below 44.1 kHz.",
    rule_ids: [],
    provenance_refs: [],
  }),
];

const V2_PRIMITIVES = [
  snapshotPrimitive({ risk_level: "high" }),
  snapshotPrimitive({
    primitive_id: `${PKG}.technique.headroom`,
    kind: "technique",
    name: "Headroom check",
    authority: "suggestion",
    goal: "Verify recording headroom before processing.",
    rule_ids: [],
    provenance_refs: [{ ref: "note://expert-9", kind: "expert_note" }],
  }),
  snapshotPrimitive({
    primitive_id: `${PKG}.technique.de-esser`,
    kind: "technique",
    name: "De-esser",
    authority: "suggestion",
    goal: "Tame sibilance.",
    rule_ids: [],
    provenance_refs: [],
  }),
];

const snapshotDetail = (snapshotId: string, version: string, primitives: unknown[]) => ({
  snapshot_id: snapshotId,
  package_id: PKG,
  version_id: `${PKG}@${version}`,
  compiler_version: "audio-harness/0.1.0",
  compiled_at: COMPILED_AT,
  content_hash: `sha256:${snapshotId}`,
  payload: {
    schema: "apx.harness.snapshot/v1",
    snapshot_id: snapshotId,
    package_id: PKG,
    version_id: `${PKG}@${version}`,
    primitives,
    rules: [],
    required_tools: ["ffmpeg"],
    provenance_refs: [],
    content_hash: `sha256:${snapshotId}`,
  },
});

const registryEntry = (versions: unknown[], aliases: unknown[]) => ({
  package: {
    package_id: PKG,
    display_name: "Delivery QC",
    description: "Loudness and delivery quality gates for mastered songs.",
    depends_on: ["audio.source"],
    created_at: "2026-01-01T00:00:00Z",
    updated_at: "2026-01-05T00:00:00Z",
  },
  versions,
  aliases,
});

const singlePackageHandler = (): Handler => (path) => {
  const entry = registryEntry(
    [versionRow("1.0.0"), versionRow("1.1.0", { status: "validated", risk_level: "low" })],
    [{ package_id: PKG, alias: "active", version_id: `${PKG}@1.0.0`, revision: 3, updated_at: COMPILED_AT, updated_by: "release-manager" }],
  );
  const pins: Record<string, string> = { "1.0.0": "hsnap-100", "1.1.0": "hsnap-110" };
  const versionMatch = path.match(new RegExp(`^/api/harness/packages/${PKG}/versions/(\\d+\\.\\d+\\.\\d+)$`));
  if (path === `/api/harness/packages/${PKG}`) return { body: entry };
  if (path === `/api/harness/packages/${PKG}/versions`) return { body: { items: entry.versions, next_cursor: null } };
  if (versionMatch) {
    const pin = pins[versionMatch[1]];
    const pinned = entry.versions.find((v) => (v as { version: string }).version === versionMatch[1]) as Record<string, unknown>;
    return { body: { ...pinned, latest_snapshot: { snapshot_id: pin, content_hash: `sha256:${pin}`, compiled_at: COMPILED_AT } } };
  }
  if (path === "/api/harness/snapshots/hsnap-100") return { body: snapshotDetail("hsnap-100", "1.0.0", V1_PRIMITIVES) };
  if (path === "/api/harness/snapshots/hsnap-110") return { body: snapshotDetail("hsnap-110", "1.1.0", V2_PRIMITIVES) };
  return undefined;
};

// --------------------------------------------------------------------- tests

describe("HarnessWorkbench package list (/harness)", () => {
  it("renders domain semantics: display name, purpose, version count and alias pointers", async () => {
    stubOpsApi((path) => (path === "/api/harness/packages"
      ? { body: { items: [registryEntry(
          [versionRow("1.0.0"), versionRow("1.1.0", { status: "validated" })],
          [
            { package_id: PKG, alias: "active", version_id: `${PKG}@1.0.0`, revision: 3, updated_at: COMPILED_AT, updated_by: "release-manager" },
            { package_id: PKG, alias: "shadow", version_id: `${PKG}@1.1.0`, revision: 1, updated_at: COMPILED_AT, updated_by: "release-manager" },
          ],
        )], next_cursor: null } }
      : undefined));
    const { container } = renderAt("/harness");
    await signIn();
    // the list page heading renders in every state; wait for the DATA to arrive
    expect(await screen.findByRole("link", { name: "Delivery QC" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Harness registry" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Delivery QC" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Harness registry" })).toBeInTheDocument();
    // the page lives inside the existing app shell (primary navigation present)
    expect(screen.getByRole("link", { name: /^Harness\s*Registry/ })).toBeInTheDocument();
    expect(screen.getByText("Loudness and delivery quality gates for mastered songs.")).toBeInTheDocument();
    expect(screen.getByText("2 versions")).toBeInTheDocument();
    expect(screen.getByText("Active")).toBeInTheDocument();
    expect(screen.getByText("→ 1.0.0")).toBeInTheDocument();
    expect(screen.getByText("→ 1.1.0")).toBeInTheDocument();
    expect(screen.getByText("audio.source")).toBeInTheDocument();
    // no raw JSON dump as the primary experience
    expect(container.querySelector("pre")).toBeNull();
  });

  it("shows an error state instead of a white screen when the registry read fails", async () => {
    stubOpsApi(() => ({ status: 500, body: { error: { code: "internal", message: "boom" } } }));
    renderAt("/harness");
    await signIn();
    expect(await screen.findByText("Could not read the harness registry.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Try again" })).toBeInTheDocument();
    // retry recovers when the API answers again
    stubOpsApi((path) => (path === "/api/harness/packages" ? { body: { items: [], next_cursor: null } } : undefined));
    fireEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByText("No harness packages registered.")).toBeInTheDocument();
  });

  it("renders 250 packages stably and narrows them through the search filter", async () => {
    const items = Array.from({ length: 250 }, (_, index) => {
      const id = `audio.pkg.p${index}`;
      return {
        package: {
          package_id: id,
          display_name: `Delivery QC ${index}`,
          description: `package number ${index}`,
          depends_on: [],
          created_at: "2026-01-01T00:00:00Z",
          updated_at: "2026-01-01T00:00:00Z",
        },
        versions: [versionRow("1.0.0", { package_id: id, version_id: `${id}@1.0.0` })],
        aliases: [],
      };
    });
    stubOpsApi((path) => (path === "/api/harness/packages" ? { body: { items, next_cursor: null } } : undefined));
    const { container } = renderAt("/harness");
    await signIn();
    await screen.findByRole("link", { name: "Delivery QC 0" });
    expect(container.querySelectorAll(".harness-wb-card")).toHaveLength(250);
    expect(screen.getByText("250 packages")).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Search harness packages"), { target: { value: "qc 242" } });
    expect(container.querySelectorAll(".harness-wb-card")).toHaveLength(1);
    expect(screen.getByText("1 of 250 packages")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Delivery QC 242" })).toBeInTheDocument();
  });
});

describe("HarnessPackageDetail (/harness/packages/:packageId)", () => {
  it("renders the three alias pointers and the version lineage with badges", async () => {
    stubOpsApi(singlePackageHandler());
    renderAt(`/harness/packages/${PKG}`);
    await signIn();
    expect(await screen.findByRole("heading", { name: "Delivery QC" })).toBeInTheDocument();
    expect(screen.getByText("Active pointer")).toBeInTheDocument();
    expect(screen.getByText("Shadow pointer")).toBeInTheDocument();
    expect(screen.getByText("Candidate pointer")).toBeInTheDocument();
    expect(screen.getByText("rev 3")).toBeInTheDocument();
    expect(screen.getByText("moved by release-manager")).toBeInTheDocument();
    expect(screen.getAllByText("No version promoted to this alias.").length).toBe(2);
    // alias target and version row both link to the concrete version page
    const versionLinks = screen.getAllByRole("link", { name: "1.0.0" });
    expect(versionLinks.length).toBeGreaterThanOrEqual(1);
    expect(versionLinks[0]).toHaveAttribute("href", `/harness/packages/${PKG}/versions/1.0.0`);
    expect(screen.getByText("Validated")).toBeInTheDocument();
    expect(screen.getAllByText("Assisted").length).toBeGreaterThanOrEqual(1);
    expect(screen.getAllByText("Medium risk").length).toBeGreaterThanOrEqual(1);
    expect(screen.getByText("audio.source")).toBeInTheDocument();
  });

  it("renders a 250-version package incrementally without dropping content", async () => {
    const versions = Array.from({ length: 250 }, (_, index) => versionRow(`0.0.${index + 1}`, { status: "draft", risk_level: "low" }));
    stubOpsApi((path) => (path === `/api/harness/packages/${PKG}` ? { body: registryEntry(versions, []) } : undefined));
    const { container } = renderAt(`/harness/packages/${PKG}`);
    await signIn();
    await screen.findByRole("heading", { name: "Delivery QC" });
    expect(container.querySelectorAll(".harness-wb-version-row")).toHaveLength(25);
    expect(screen.getByText("Versions (250)")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Show more versions (225 hidden)" }));
    expect(container.querySelectorAll(".harness-wb-version-row")).toHaveLength(50);
    fireEvent.click(screen.getByRole("button", { name: "Show more versions (200 hidden)" }));
    fireEvent.click(screen.getByRole("button", { name: "Show more versions (175 hidden)" }));
    // keep expanding until everything is visible
    for (let hidden = 150; hidden > 0; hidden -= 25) {
      fireEvent.click(screen.getByRole("button", { name: `Show more versions (${hidden} hidden)` }));
    }
    expect(container.querySelectorAll(".harness-wb-version-row")).toHaveLength(250);
    expect(screen.getByRole("link", { name: "0.0.250" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Show more versions/ })).not.toBeInTheDocument();
  });

  it("shows an error state instead of a white screen when the package read fails", async () => {
    stubOpsApi(() => ({ status: 404, body: { error: { code: "not_found", message: "unknown package" } } }));
    renderAt("/harness/packages/audio.nope");
    await signIn();
    expect(await screen.findByText("Could not load this package.")).toBeInTheDocument();
    expect(screen.getByText("unknown package")).toBeInTheDocument();
  });
});

describe("HarnessVersionDetail (/harness/packages/:packageId/versions/:version)", () => {
  it("renders lifecycle, primitive summary by kind/authority and provenance overview", async () => {
    stubOpsApi(singlePackageHandler());
    const { container } = renderAt(`/harness/packages/${PKG}/versions/1.0.0`);
    await signIn();
    expect(await screen.findByRole("heading", { name: "Version 1.0.0" })).toBeInTheDocument();
    expect(screen.getAllByText("Active").length).toBeGreaterThanOrEqual(1);
    expect(screen.getAllByText("Low risk").length).toBeGreaterThanOrEqual(1);
    expect(screen.getByText("Assisted")).toBeInTheDocument();
    expect(screen.getByText("Primitive summary (3)")).toBeInTheDocument();
    const summarySection = screen.getByText("Primitive summary (3)").closest<HTMLElement>(".harness-wb-section")!;
    expect(within(summarySection).getByText("Standard")).toBeInTheDocument();
    expect(within(summarySection).getAllByText("Hard rule")).toHaveLength(2);
    expect(within(summarySection).getByText("Technique")).toBeInTheDocument();
    expect(within(summarySection).getByText("Constraint")).toBeInTheDocument();
    expect(within(summarySection).getByText("Suggestion")).toBeInTheDocument();
    expect(within(summarySection).getByText("1 bound rule")).toBeInTheDocument();
    const provenanceSection = screen.getByText("Provenance (3 source references)").closest<HTMLElement>(".harness-wb-section")!;
    expect(provenanceSection).toHaveTextContent("Standard × 1");
    expect(provenanceSection).toHaveTextContent("Textbook × 1");
    expect(provenanceSection).toHaveTextContent("Expert note × 1");
    expect(within(provenanceSection).getByText("std://itu-r-bs.1770")).toBeInTheDocument();
    expect(within(provenanceSection).getByText("pinned standard · cited by Loudness gate")).toBeInTheDocument();
    // raw payload is a collapsed secondary fold, never the primary display
    const raw = container.querySelector("details.harness-wb-raw")!;
    expect(raw).toHaveTextContent("View raw snapshot payload");
    expect((raw as HTMLDetailsElement).open).toBe(false);
  });

  it("computes the diff against a sibling version purely on the frontend", async () => {
    stubOpsApi(singlePackageHandler());
    const { container } = renderAt(`/harness/packages/${PKG}/versions/1.0.0`);
    await signIn();
    await screen.findByRole("heading", { name: "Version 1.0.0" });
    fireEvent.change(screen.getByLabelText("Compare with"), { target: { value: "1.1.0" } });
    expect(await screen.findByText("Added (1)")).toBeInTheDocument();
    expect(screen.getByText("Removed (1)")).toBeInTheDocument();
    expect(screen.getByText("Changed (1)")).toBeInTheDocument();
    const addedGroup = screen.getByText("Added (1)").closest(".harness-wb-diff-group")!;
    expect(addedGroup).toHaveTextContent("De-esser");
    const removedGroup = screen.getByText("Removed (1)").closest(".harness-wb-diff-group")!;
    expect(removedGroup).toHaveTextContent("Sample-rate floor");
    const changedGroup = screen.getByText("Changed (1)").closest(".harness-wb-diff-group")!;
    expect(changedGroup).toHaveTextContent("Loudness gate");
    expect(changedGroup).toHaveTextContent("Risk:");
    expect(changedGroup).toHaveTextContent("low");
    expect(changedGroup).toHaveTextContent("high");
    expect(container.querySelector(".harness-wb-diff-group")!.className).toContain("added");
    expect(screen.getByText("1 unchanged primitive.")).toBeInTheDocument();
  });

  it("falls back to registered primitive ids when no snapshot is compiled", async () => {
    stubOpsApi((path) => {
      if (path === `/api/harness/packages/${PKG}`) {
        return { body: registryEntry([versionRow("0.1.0")], []) };
      }
      if (path === `/api/harness/packages/${PKG}/versions`) return { body: { items: [], next_cursor: null } };
      if (path === `/api/harness/packages/${PKG}/versions/0.1.0`) return { body: versionRow("0.1.0", { status: "draft" }) };
      return undefined;
    });
    renderAt(`/harness/packages/${PKG}/versions/0.1.0`);
    await signIn();
    expect(await screen.findByRole("heading", { name: "Version 0.1.0" })).toBeInTheDocument();
    expect(screen.getByText("Draft")).toBeInTheDocument();
    expect(screen.getByText("not compiled yet")).toBeInTheDocument();
    expect(screen.getByText(/No compiled snapshot for this version yet/)).toBeInTheDocument();
    expect(screen.getByText(`${PKG}.standard.loudness`)).toBeInTheDocument();
    expect(screen.getByText("This package has no other version to compare with.")).toBeInTheDocument();
  });

  it("shows an error state instead of a white screen when the version read fails", async () => {
    stubOpsApi(() => ({ status: 404, body: { error: { code: "not_found", message: "unknown version" } } }));
    renderAt(`/harness/packages/${PKG}/versions/9.9.9`);
    await signIn();
    expect(await screen.findByText("Could not load this version.")).toBeInTheDocument();
    expect(screen.getByText("unknown version")).toBeInTheDocument();
  });
});
