import { createContext, useCallback, useContext, useMemo, useState } from "react";
import { createApiClient, ApiError } from "../../api/client";
import { LanguageSwitcher, useI18n } from "../../i18n";

type Session = { token: string; api: ReturnType<typeof createApiClient>; signOut: () => void };
const SessionContext = createContext<Session | null>(null);

export function useSession() {
  const value = useContext(SessionContext);
  if (!value) throw new Error("useSession must be used inside SessionGate");
  return value;
}

export function SessionGate({ children }: { children: React.ReactNode }) {
  const { t } = useI18n();
  const [token, setToken] = useState("");
  const [draft, setDraft] = useState("");
  const [state, setState] = useState<"signed_out" | "verifying" | "signed_in" | "error">("signed_out");
  const [message, setMessage] = useState("");
  const signOut = useCallback(() => { setToken(""); setDraft(""); setState("signed_out"); }, []);
  const api = useMemo(() => createApiClient(token, { onUnauthorized: signOut }), [token, signOut]);
  if (state !== "signed_in") {
    const submit = async (event: React.FormEvent) => {
      event.preventDefault(); setState("verifying"); setMessage("");
      const client = createApiClient(draft.trim());
      try { await client.songs("?limit=1"); setToken(draft.trim()); setState("signed_in"); }
      catch (error) { setState("error"); setMessage(error instanceof ApiError ? `${error.message}${error.requestId ? ` · ${error.requestId}` : ""}` : t("login.verifyError")); }
    };
    return <main className="login-stage"><div className="login-panel"><div className="login-toolbar"><span className="kicker">{t("login.kicker")}</span><LanguageSwitcher /></div><h1>{t("login.title")}<br /><em>{t("login.subtitle")}</em></h1><p className="login-copy">{t("login.copy")}</p><form onSubmit={submit}><label htmlFor="token">{t("login.token")}</label><input id="token" autoComplete="off" type="password" value={draft} onChange={(event) => setDraft(event.target.value)} placeholder={t("login.placeholder")} minLength={32} required /><button className="primary-button" disabled={state === "verifying"}>{state === "verifying" ? t("login.verifying") : t("login.enter")}</button>{message && <p role="alert" className="form-error">{message}</p>}</form><div className="login-note"><span><i className="live-dot" />{t("login.internalOnly")}</span><span>{t("login.noCloud")}</span><span>v1.0.0</span></div></div><div className="login-ribbon" aria-hidden="true"><span /><span /><span /><span /><span /><span /><span /><span /><span /><span /><span /><span /><span /><span /><span /></div></main>;
  }
  return <SessionContext.Provider value={{ token, api, signOut }}>{children}</SessionContext.Provider>;
}
