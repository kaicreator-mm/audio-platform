import { act, renderHook } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "./client";
import type { Page } from "./generated";
import { useApiList } from "./useApiList";

const page = <T,>(items: T[]): Page<T> => ({ items, next_cursor: null });

describe("useApiList", () => {
  beforeEach(() => vi.restoreAllMocks());

  it("reports the repository-standard states for success and empty pages", async () => {
    const { result } = renderHook(() => useApiList(async () => page([{ id: "a" }])));
    expect(result.current.state).toBe("loading");
    await act(async () => { await result.current.load(); });
    expect(result.current.state).toBe("ready");
    expect(result.current.items).toEqual([{ id: "a" }]);

    const { result: empty } = renderHook(() => useApiList(async () => page([])));
    await act(async () => { await empty.current.load(); });
    expect(empty.current.state).toBe("empty");
    expect(empty.current.items).toEqual([]);
  });

  it("surfaces ApiError messages and falls back for unexpected failures", async () => {
    const { result: apiFailure } = renderHook(() => useApiList(async () => { throw new ApiError(500, "boom", "backend message"); }));
    await act(async () => { await apiFailure.current.load(); });
    expect(apiFailure.current.state).toBe("error");
    expect(apiFailure.current.error).toBe("backend message");

    const { result: plainFailure } = renderHook(() => useApiList(async () => { throw new Error("file internals"); }, "Could not load things"));
    await act(async () => { await plainFailure.current.load(); });
    expect(plainFailure.current.state).toBe("error");
    expect(plainFailure.current.error).toBe("Could not load things");
    expect(plainFailure.current.items).toEqual([]);
  });

  it("keeps items after a failed reload, so a refresh hiccup does not blank the page", async () => {
    let fail = false;
    const { result } = renderHook(() => useApiList(async () => { if (fail) throw new ApiError(502, "bad_gateway", "upstream down"); return page([{ id: "a" }]); }));
    await act(async () => { await result.current.load(); });
    fail = true;
    await act(async () => { await result.current.load(); });
    expect(result.current.state).toBe("error");
    expect(result.current.items).toEqual([{ id: "a" }]);
  });

  it("silent reloads keep the current data visible and still transition on completion", async () => {
    const { result } = renderHook(() => useApiList(async () => page([{ id: "a" }, { id: "b" }])));
    await act(async () => { await result.current.load(); });
    await act(async () => { await result.current.load(false); });
    expect(result.current.state).toBe("ready");
    expect(result.current.items).toEqual([{ id: "a" }, { id: "b" }]);
  });

  it("uses the latest loader closure, so search params captured in later renders are honoured", async () => {
    const loader = vi.fn(async (q: string) => page([{ id: q }]));
    const { result, rerender } = renderHook(({ q }: { q: string }) => useApiList(() => loader(q)), { initialProps: { q: "one" } });
    rerender({ q: "two" });
    await act(async () => { await result.current.load(); });
    expect(loader).toHaveBeenCalledWith("two");
    expect(result.current.items).toEqual([{ id: "two" }]);
  });

  it("clears the previous error on the next visible load", async () => {
    let fail = true;
    const { result } = renderHook(() => useApiList(async () => { if (fail) throw new ApiError(500, "boom", "gone"); return page([]); }));
    await act(async () => { await result.current.load(); });
    expect(result.current.error).toBe("gone");
    fail = false;
    await act(async () => { await result.current.load(); });
    expect(result.current.error).toBe("");
    expect(result.current.state).toBe("empty");
  });
});