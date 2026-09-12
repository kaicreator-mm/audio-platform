import { useCallback, useRef, useState } from "react";
import { ApiError } from "./client";
import type { Page } from "./generated";

export type ListState = "loading" | "ready" | "empty" | "error";

/**
 * Normalized server-state fetch for read-only list pages.
 *
 * `load(showLoading)` is stable, so polling loops and effects can depend on
 * its identity while the loader closure keeps the latest captured values
 * (search query, params) via a ref. Pages own their mount effect and their
 * rendered state markup.
 */
export function useApiList<T>(loader: () => Promise<Page<T>>, message = "Could not load this list") {
  const loaderRef = useRef(loader);
  loaderRef.current = loader;
  const [items, setItems] = useState<T[]>([]);
  const [state, setState] = useState<ListState>("loading");
  const [error, setError] = useState("");

  const load = useCallback(async (showLoading = true) => {
    if (showLoading) {
      setState("loading");
      setError("");
    }
    try {
      const page = await loaderRef.current();
      setItems(page.items);
      setState(page.items.length > 0 ? "ready" : "empty");
    } catch (reason) {
      setState("error");
      setError(reason instanceof ApiError ? reason.message : message);
    }
  }, [message]);

  return { items, state, error, load };
}