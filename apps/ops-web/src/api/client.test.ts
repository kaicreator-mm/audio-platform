import { describe, expect, it, vi } from "vitest";
import { ApiError, createApiClient } from "./client";

const jsonResponse = (body: unknown, status = 200, headers: Record<string, string> = {}) =>
  new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json", ...headers } });

describe("internal API client", () => {
  it("sends the in-memory bearer token and parses a page", async () => {
    const fetchMock = vi.fn().mockResolvedValue(new Response(JSON.stringify({ items: [], next_cursor: null }), { status: 200, headers: { "content-type": "application/json" } }));
    vi.stubGlobal("fetch", fetchMock);
    const page = await createApiClient("t".repeat(32)).songs();
    expect(page.items).toEqual([]);
    expect(fetchMock.mock.calls[0][1]).toMatchObject({ headers: expect.any(Headers) });
    expect((fetchMock.mock.calls[0][1]!.headers as Headers).get("Authorization")).toBe(`Bearer ${"t".repeat(32)}`);
  });

  it("keeps the server error code and request id", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(JSON.stringify({ error: { code: "forbidden", message: "no" } }), { status: 403, headers: { "X-Correlation-ID": "req-1" } })));
    await expect(createApiClient("t".repeat(32)).songs()).rejects.toMatchObject({ code: "forbidden", requestId: "req-1" } satisfies Partial<ApiError>);
  });

  it("signals onUnauthorized exactly once across concurrent 401 responses", async () => {
    let resets = 0;
    const client = createApiClient("t".repeat(32), { onUnauthorized: () => resets++ });
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(jsonResponse({ error: { code: "invalid_token", message: "expired" } }, 401)));
    const [songsOutcome, jobsOutcome] = await Promise.allSettled([client.songs(), client.jobs()]);
    expect(songsOutcome.status).toBe("rejected");
    expect(jobsOutcome.status).toBe("rejected");
    expect(resets).toBe(1);
  });

  it("keeps the session on success and on non-401 errors", async () => {
    let resets = 0;
    const client = createApiClient("t".repeat(32), { onUnauthorized: () => resets++ });
    const fetchMock = vi.fn()
      .mockResolvedValueOnce(jsonResponse({ items: [], next_cursor: null }))
      .mockResolvedValueOnce(jsonResponse({ error: { code: "forbidden", message: "no" } }, 403));
    vi.stubGlobal("fetch", fetchMock);
    await client.songs();
    await expect(client.evalRuns()).rejects.toMatchObject({ status: 403 });
    expect(resets).toBe(0);
  });

  it("auto-retries an idempotent mutation reusing the same key after unknown transport outcomes", async () => {
    vi.useFakeTimers();
    try {
      const fetchMock = vi.fn()
        .mockRejectedValueOnce(new TypeError("Failed to fetch"))
        .mockRejectedValueOnce(new TypeError("Failed to fetch"))
        .mockResolvedValue(jsonResponse({ job_id: "j1", state: "queued", correlation_id: "c1" }));
      vi.stubGlobal("fetch", fetchMock);
      const pending = createApiClient("t".repeat(32), { onUnauthorized: () => { throw new Error("unexpected"); } }).createSong("A", "key-abc");
      await vi.runAllTimersAsync();
      await expect(pending).resolves.toMatchObject({ job_id: "j1" });
      expect(fetchMock).toHaveBeenCalledTimes(3);
      for (const call of fetchMock.mock.calls) {
        expect((call[1]!.headers as Headers).get("Idempotency-Key")).toBe("key-abc");
      }
    } finally { vi.useRealTimers(); }
  });

  it("gives up after bounded retries and surfaces a network error", async () => {
    vi.useFakeTimers();
    try {
      const fetchMock = vi.fn().mockRejectedValue(new TypeError("Failed to fetch"));
      vi.stubGlobal("fetch", fetchMock);
      const pending = createApiClient("t".repeat(32)).createSong("A", "key-abc");
      const outcome = expect(pending).rejects.toMatchObject({ status: 0, code: "network_error" } satisfies Partial<ApiError>);
      await vi.runAllTimersAsync();
      await outcome;
      expect(fetchMock).toHaveBeenCalledTimes(3);
    } finally { vi.useRealTimers(); }
  });

  it("does not auto-retry reads (no idempotency key) and maps network failure to ApiError", async () => {
    const fetchMock = vi.fn().mockRejectedValue(new TypeError("Failed to fetch"));
    vi.stubGlobal("fetch", fetchMock);
    await expect(createApiClient("t".repeat(32)).songs()).rejects.toMatchObject({ status: 0, code: "network_error" } satisfies Partial<ApiError>);
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it("gives every new user-initiated mutation a fresh key", async () => {
    const fetchMock = vi.fn().mockResolvedValue(jsonResponse({ job_id: "j1", state: "queued", correlation_id: "c1" }));
    vi.stubGlobal("fetch", fetchMock);
    const client = createApiClient("t".repeat(32));
    await client.scan();
    await client.scan();
    const keys = fetchMock.mock.calls.map((call) => (call[1]!.headers as Headers).get("Idempotency-Key"));
    expect(keys[0]).toMatch(/^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/);
    expect(keys[1]).not.toBe(keys[0]);
  });
});
