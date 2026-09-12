import { useState } from "react";
import type React from "react";
import { ApiError } from "../../api/client";
import { useI18n } from "../../i18n";
import { useSession } from "../session/SessionGate";

type FormState = "idle" | "submitting" | "queued" | "error";

export function RequestGeneration() {
  const { api } = useSession();
  const { t } = useI18n();
  const [songId, setSongId] = useState("");
  const [prompt, setPrompt] = useState("");
  const [evidenceKey, setEvidenceKey] = useState("");
  const [state, setState] = useState<FormState>("idle");
  const [message, setMessage] = useState("");

  const submit = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setState("submitting");
    setMessage("");
    try {
      const receipt = await api.generate({
        songId: songId.trim(),
        useCase: "internal.music_generation",
        providerId: "minimax",
        modelId: "minimax-music-3.0",
        evidenceKey: evidenceKey.trim(),
        parameters: { prompt: prompt.trim() },
      });
      setState("queued");
      setMessage(t("page.generation.queued", { job: receipt.job_id.slice(0, 16) }));
    } catch (reason) {
      setState("error");
      setMessage(reason instanceof ApiError ? reason.message : t("page.generation.error"));
    }
  };

  return <section className="page">
    <div className="page-heading"><div><span className="kicker">06 / GENERATION</span><h1>{t("page.generation.title")}</h1><p>{t("page.generation.copy")}</p></div></div>
    <form className="detail-card form-card" onSubmit={(event) => void submit(event)}>
      <label>{t("page.generation.songId")}<input required value={songId} onChange={(event) => setSongId(event.target.value)} placeholder="song_…" /></label>
      <label>{t("page.generation.prompt")}<textarea required minLength={1} maxLength={2000} value={prompt} onChange={(event) => setPrompt(event.target.value)} placeholder={t("page.generation.promptPlaceholder")} /></label>
      <label>{t("page.generation.evidenceKey")}<input required value={evidenceKey} onChange={(event) => setEvidenceKey(event.target.value)} placeholder="evidence/…" /></label>
      <div className="form-actions"><button className="primary-button" type="submit" disabled={state === "submitting"}>{state === "submitting" ? t("page.generation.submitting") : t("page.generation.submit")}</button>{message && <span className={state === "error" ? "form-error" : "card-detail"} role={state === "error" ? "alert" : undefined}>{message}</span>}</div>
    </form>
  </section>;
}

