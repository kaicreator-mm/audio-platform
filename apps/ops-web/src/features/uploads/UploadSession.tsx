import { useState } from "react";
import { ApiError, type ApiClient } from "../../api/client";
import { hashFile } from "../../api/hash";
import type { UploadSession as UploadSessionDto } from "../../api/generated";

export type UploadSessionProps = {
  songId: string;
  api: ApiClient;
  onCreated?: (session: UploadSessionDto, file: File) => void;
  disabled?: boolean;
};

type State = "idle" | "hashing" | "submitting" | "succeeded" | "error" | "forbidden";

/** Acquire an upload capability without persisting the bearer or upload token. */
export function UploadSession({ songId, api, onCreated, disabled = false }: UploadSessionProps) {
  const [state, setState] = useState<State>("idle");
  const [message, setMessage] = useState("");

  const selectFile = async (event: React.ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file) return;
    const mediaType = file.type || ({
      ".mp3": "audio/mpeg",
      ".wav": "audio/wav",
      ".flac": "audio/flac",
      ".m4a": "audio/mp4",
      ".ogg": "audio/ogg",
      ".opus": "audio/opus",
    }[file.name.slice(file.name.lastIndexOf(".")).toLowerCase()] ?? "");
    if (!mediaType.startsWith("audio/")) {
      setState("error");
      setMessage("Choose an audio file with a recognized media type.");
      return;
    }
    setState("hashing");
    setMessage("Hashing the selected bytes locally…");
    try {
      const contentHash = await hashFile(file);
      setState("submitting");
      setMessage("Requesting a single-resource upload capability…");
      const session = await api.createUploadSession({
        songId,
        filename: file.name,
        mediaType,
        sizeBytes: file.size,
        contentHash,
      });
      setState("succeeded");
      setMessage("Upload session ready.");
      onCreated?.({ ...session, content_hash: contentHash, size_bytes: file.size }, file);
    } catch (reason) {
      const forbidden = reason instanceof ApiError && (reason.status === 401 || reason.status === 403);
      setState(forbidden ? "forbidden" : "error");
      setMessage(reason instanceof Error ? reason.message : "Could not create upload session");
    }
  };

  const choosing = state === "hashing" || state === "submitting";
  return (
    <div className="upload-session-control" aria-live="polite">
      <label className="file-button">
        <span>{choosing ? (state === "hashing" ? "Hashing…" : "Preparing…") : "Choose audio"}</span>
        <input
          type="file"
          accept="audio/*,.mp3,.wav,.flac,.m4a,.ogg,.opus"
          onChange={(event) => void selectFile(event)}
          disabled={disabled || choosing}
        />
      </label>
      {message && <span className={state === "error" || state === "forbidden" ? "form-error" : "card-detail"} role={state === "error" || state === "forbidden" ? "alert" : undefined}>{message}</span>}
    </div>
  );
}

export { hashFile };
