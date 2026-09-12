import { cleanup, configure } from "@testing-library/react";
import { afterEach, vi } from "vitest";
import "@testing-library/jest-dom/vitest";

// Testing Library's async utils default to a 1000ms waitFor timeout. Under the
// full parallel suite (heavy 250-item render tests on neighboring workers) the
// event loop can be starved long enough for findBy* queries to time out even
// though the mocked fetch resolves immediately. Raise the default to 5s so the
// suite is load-tolerant; no assertion or product code changes.
configure({ asyncUtilTimeout: 5000 });

// vitest runs without `globals: true`, so RTL's auto-cleanup never registers;
// without this, rendered DOM leaks across tests. Unstub globals so fetch/mock
// stubs from one test never leak into another.
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

// Some vitest+jsdom combinations never populate Web Storage on the shared
// global: `window.localStorage` exists as an accessor that returns undefined.
// Locale-persistence behavior under test needs a working storage, so install a
// minimal in-memory shim — only when none is actually usable.
const storageUsable = (name: "localStorage" | "sessionStorage"): boolean => {
  try {
    const store = (globalThis as Record<string, unknown>)[name] as Storage | undefined;
    return !!store && typeof store.getItem === "function";
  } catch {
    return false;
  }
};

const inMemoryStorage = (): Storage => {
  const map = new Map<string, string>();
  return {
    get length() { return map.size; },
    clear: () => map.clear(),
    getItem: (key: string) => (map.has(key) ? map.get(key)! : null),
    key: (index: number) => Array.from(map.keys())[index] ?? null,
    removeItem: (key: string) => { map.delete(key); },
    setItem: (key: string, value: string) => { map.set(key, String(value)); },
  };
};

for (const name of ["localStorage", "sessionStorage"] as const) {
  if (!storageUsable(name)) {
    Object.defineProperty(globalThis, name, { configurable: true, value: inMemoryStorage() });
  }
}