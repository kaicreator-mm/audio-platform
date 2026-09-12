import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { ApiError } from "../../api/client";
import { useApiList } from "../../api/useApiList";
import { useSession } from "../session/SessionGate";
import { useI18n } from "../../i18n";

const formatBytes = (value?: number | null) => value == null ? "—" : `${(value / 1024 / 1024).toFixed(1)} MB`;

export function SongList() {
  const { api } = useSession();
  const { t } = useI18n();
  const [query, setQuery] = useState("");
  const [scanning, setScanning] = useState(false);
  const [title, setTitle] = useState("");
  const [creating, setCreating] = useState(false);
  const [createMessage, setCreateMessage] = useState("");
  const { items: songs, state, error: listMessage, load } = useApiList(() => api.songs(query ? `?q=${encodeURIComponent(query)}` : ""), "Could not load the library");

  useEffect(() => { void load(); }, [api, load]);

  const scan = async () => {
    setScanning(true);
    try {
      await api.scan();
      window.setTimeout(() => void load(), 650);
      window.setTimeout(() => void load(), 1800);
    } catch {
      // Scan failures keep the current list state; the library either reloads below or the user retries.
    } finally {
      setScanning(false);
    }
  };

  const createSong = async (event: React.FormEvent) => {
    event.preventDefault();
    const trimmed = title.trim();
    if (!trimmed) return;
    setCreating(true);
    setCreateMessage("");
    try {
      await api.createSong(trimmed);
      setTitle("");
      setCreateMessage("Song created · ready for an upload or source import");
      await load();
    } catch (error) {
      setCreateMessage(error instanceof ApiError ? error.message : "Could not create song");
    } finally {
      setCreating(false);
    }
  };

  return (
    <section className="page">
      <div className="page-heading split">
        <div>
          <span className="kicker">02 / LIBRARY</span>
          <h1>{t("page.songs.title")}</h1>
          <p>{t("page.songs.copy")}</p>
        </div>
        <div className="heading-actions">
          <button className="secondary-button" onClick={() => void scan()} disabled={scanning}>
            {scanning ? t("page.songs.indexing") : t("page.songs.scan")}
          </button>
          <span className="source-chip"><i />read-only source</span>
        </div>
      </div>

      <div className="library-toolbar">
        <form onSubmit={(event) => { event.preventDefault(); void load(); }} className="search-form">
          <span className="search-icon">⌕</span>
          <input aria-label={t("page.songs.search")} value={query} onChange={(event) => setQuery(event.target.value)} placeholder={t("page.songs.searchPlaceholder")} />
          <button type="submit">{t("page.songs.search")}</button>
        </form>
        <span className="result-count">{songs.length} indexed</span>
      </div>

      <form className="create-song-card" onSubmit={createSong}>
        <div>
          <div className="card-label">NEW SONG</div>
          <strong>Create a work record</strong>
          <small>Use this for an upload that is not already in the authorized library.</small>
        </div>
        <div className="create-song-controls">
          <label className="sr-only" htmlFor="new-song-title">{t("page.songs.titleLabel")}</label>
          <input id="new-song-title" value={title} onChange={(event) => setTitle(event.target.value)} placeholder={t("page.songs.titleLabel")} maxLength={300} required />
          <button className="primary-button" disabled={creating}>{creating ? t("page.songs.creating") : t("page.songs.create")}</button>
        </div>
        {createMessage && <span className={createMessage.includes("Could") ? "form-error" : "card-detail"} role={createMessage.includes("Could") ? "alert" : undefined}>{createMessage}</span>}
      </form>

      {state === "loading" && <div className="empty-state"><span className="spinner" />Reading the library…</div>}
      {state === "error" && <div className="empty-state error-state"><strong>Could not reach the library.</strong><span>{listMessage}</span><button className="quiet-button" onClick={() => void load()}>Try again</button></div>}
      {state === "empty" && <div className="empty-state"><span className="empty-glyph">∿</span><strong>No songs indexed yet.</strong><span>Scan the authorized folder or create a song record above.</span></div>}
      {(state === "ready" || state === "empty") && songs.length > 0 && (
        <div className="song-table-wrap">
          <table className="song-table">
            <thead><tr><th>Track</th><th>Path</th><th>Status</th><th>Size</th><th>Version</th></tr></thead>
            <tbody>{songs.map((song) => <tr key={song.id}>
              <td><Link to={`/songs/${song.id}`} className="song-link"><span className="track-thumb">♪</span><span><strong>{song.title}</strong><small>{song.media_type ?? "audio source"}</small></span></Link></td>
              <td className="muted-cell">{song.relative_path ?? "manual song"}</td>
              <td><span className={`status-dot ${song.status}`}><i />{song.status}</span></td>
              <td className="muted-cell">{formatBytes(song.size_bytes)}</td>
              <td className="mono-cell">{song.active_version_id ? song.active_version_id.slice(0, 12) : "—"}</td>
            </tr>)}</tbody>
          </table>
        </div>
      )}
    </section>
  );
}

