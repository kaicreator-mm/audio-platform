import { useEffect, useState } from "react";
import { ApiError } from "../../api/client";
import type { Activity, Song } from "../../api/generated";
import { useSession } from "../session/SessionGate";
import { useI18n } from "../../i18n";

export function Activities() {
  const { api } = useSession();
  const { t } = useI18n();
  const [songs, setSongs] = useState<Song[]>([]);
  const [songId, setSongId] = useState("");
  const [items, setItems] = useState<Activity[]>([]);
  const [state, setState] = useState<"loading" | "ready" | "empty" | "error">("loading");
  const [error, setError] = useState("");

  useEffect(() => {
    api.songs("?limit=100").then((page) => {
      setSongs(page.items);
      setSongId((current) => current || page.items[0]?.id || "");
    }).catch((reason) => {
      setState("error");
      setError(reason instanceof ApiError ? reason.message : "Could not load songs");
    });
  }, [api]);

  useEffect(() => {
    if (!songId) {
      if (songs.length === 0) setState("empty");
      return;
    }
    setState("loading");
    api.activities(songId).then((page) => {
      setItems(page.items);
      setState(page.items.length ? "ready" : "empty");
    }).catch((reason) => {
      setState("error");
      setError(reason instanceof ApiError ? reason.message : "Could not load activity");
    });
  }, [api, songId, songs.length]);

  const selectedSong = songs.find((song) => song.id === songId);
  return <section className="page">
    <div className="page-heading split"><div><span className="kicker">06 / TRACE</span><h1>{t("page.activities.title")}</h1><p>{t("page.activities.copy")}</p></div>{songs.length > 0 && <label className="select-label">Song<select aria-label="Activity song" value={songId} onChange={(event) => setSongId(event.target.value)}>{songs.map((song) => <option key={song.id} value={song.id}>{song.title}</option>)}</select></label>}</div>
    {state === "loading" && <div className="empty-state"><span className="spinner" />Reading activity…</div>}
    {state === "error" && <div className="empty-state error-state"><strong>Could not read activity.</strong><span>{error}</span></div>}
    {state === "empty" && <div className="empty-state"><span className="empty-glyph">↯</span><strong>{selectedSong ? "No activity for this song yet." : "No songs indexed yet."}</strong><span>{selectedSong ? "Scan, import, or request analysis to create an append-only event." : "Scan the authorized MM folder to create the first local catalogue."}</span></div>}
    {state === "ready" && <div className="timeline">{items.map((item) => <article className="timeline-item" key={item.id}><span className="timeline-dot"><i /></span><div><div className="timeline-heading"><strong>{item.kind}</strong><time>{new Date(item.occurred_at).toLocaleString()}</time></div><small className="hash">{item.id}</small>{item.actor_id && <span className="timeline-meta">by {item.actor_id}</span>}{item.details && Object.keys(item.details).length > 0 && <code className="timeline-details">{JSON.stringify(item.details)}</code>}</div></article>)}</div>}
  </section>;
}
