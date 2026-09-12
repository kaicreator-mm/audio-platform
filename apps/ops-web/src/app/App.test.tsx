import { fireEvent, render, screen } from "@testing-library/react";
import { useState } from "react";
import { describe, expect, it, vi } from "vitest";
import { SessionGate, useSession } from "../features/session/SessionGate";
import { I18nProvider, LanguageSwitcher } from "../i18n";

function ProtectedCall() {
  const { api } = useSession();
  const [status, setStatus] = useState("idle");
  const call = () => { api.songs().then(() => setStatus("ok")).catch(() => setStatus("failed")); };
  return <div><span>probe:{status}</span><button onClick={call}>call</button></div>;
}

describe("session shell", () => {
  it("does not render protected navigation before token verification", () => {
    render(<SessionGate><div>protected</div></SessionGate>);
    expect(screen.getByRole("heading", { name: /listen closer/i })).toBeInTheDocument();
    expect(screen.queryByText("protected")).not.toBeInTheDocument();
  });

  it("returns to the login form when a protected request answers 401", async () => {
    vi.stubGlobal("fetch", vi.fn()
      .mockResolvedValueOnce(new Response(JSON.stringify({ items: [], next_cursor: null }), { status: 200, headers: { "content-type": "application/json" } }))
      .mockResolvedValue(new Response(JSON.stringify({ error: { code: "invalid_token", message: "expired" } }), { status: 401, headers: { "content-type": "application/json" } })));
    render(<SessionGate><ProtectedCall /></SessionGate>);
    const tokenInput = screen.getByLabelText("Operator token");
    fireEvent.change(tokenInput, { target: { value: "t".repeat(32) } });
    fireEvent.submit(tokenInput.closest("form")!);
    expect(await screen.findByText(/probe:/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "call" }));
    expect(await screen.findByRole("heading", { name: /listen closer/i })).toBeInTheDocument();
    expect(screen.queryByText(/probe:/)).not.toBeInTheDocument();
  });

  it("switches the login language without persisting the bearer token", () => {
    render(<I18nProvider><SessionGate><div>protected</div></SessionGate><LanguageSwitcher /></I18nProvider>);
    const switchers = screen.getAllByLabelText("Switch to 中文");
    expect(switchers.at(-1)).toBeInTheDocument();
    fireEvent.click(switchers.at(-1)!);
    expect(screen.getAllByLabelText("切换为English")[0]).toBeInTheDocument();
    expect(screen.getByLabelText("操作员令牌")).toBeInTheDocument();
    expect(window.localStorage.getItem("mm-studio-locale")).toBe("zh");
    window.localStorage.removeItem("mm-studio-locale");
  });
});
