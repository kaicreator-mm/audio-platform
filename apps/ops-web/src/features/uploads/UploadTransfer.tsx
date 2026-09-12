import { useEffect, useRef, useState } from "react";
import { ApiError, type ApiClient } from "../../api/client";
import type { UploadPart, UploadSession } from "../../api/generated";

export type UploadTransferProps = {
  api: ApiClient;
  session: UploadSession;
  file: File;
  onCompleted?: (parts: UploadPart[]) => void;
  onError?: (error: Error) => void;
};

type State = "idle" | "submitting" | "succeeded" | "error" | "forbidden";

/** Transfer bytes using the returned capability; bearer credentials never go to a presigned URL. */
export function UploadTransfer({ api, session, file, onCompleted, onError }: UploadTransferProps) {
  const [state, setState] = useState<State>("idle");
  const [progress, setProgress] = useState(0);
  const [message, setMessage] = useState("");
  const controller = useRef<AbortController | null>(null);

  useEffect(() => () => controller.current?.abort(), []);

  const transfer = async () => {
    if (state === "submitting") return;
    const requests = session.requests;
    if (!requests.length) {
      setState("error");
      setMessage("The upload session returned no transfer requests.");
      return;
    }
    controller.current = new AbortController();
    setState("submitting");
    setMessage("Uploading and checking the capability-bound bytes…");
    try {
      const parts: UploadPart[] = [];
      const total = Math.max(file.size, 1);
      let sent = 0;
      for (const request of requests) {
        if (controller.current.signal.aborted) throw new DOMException("Upload cancelled", "AbortError");
        const partNumber = request.part_number;
        const chunk = partNumber == null || requests.length === 1
          ? file
          : file.slice((partNumber - 1) * (session.part_size ?? file.size), partNumber * (session.part_size ?? file.size));
        const uploadToken = request.headers["X-Upload-Token"];
        let etag = "";
        if (request.url.startsWith("/api/") && uploadToken) {
          const result = requests.length === 1
            ? await api.uploadBytes(session.upload_id, chunk, uploadToken, request.headers["Content-Type"] ?? file.type)
            : await api.uploadPart(session.upload_id, partNumber ?? 1, chunk, uploadToken, request.headers["Content-Type"] ?? file.type);
          etag = "etag" in result ? String(result.etag) : "";
        } else {
          const headers = new Headers(request.headers);
          const response = await fetch(request.url, { method: request.method, headers, body: chunk, signal: controller.current.signal });
          if (!response.ok) throw new ApiError(response.status, "upload_failed", "The storage upload was rejected");
          etag = response.headers.get("ETag")?.replaceAll('"', "") ?? "";
        }
        sent += chunk.size;
        setProgress(Math.min(100, Math.round((sent / total) * 100)));
        if (partNumber != null) parts.push({ part_number: partNumber, etag, size_bytes: chunk.size });
      }
      setProgress(100);
      setState("succeeded");
      setMessage("Upload complete; ready to import.");
      onCompleted?.(parts);
    } catch (reason) {
      const error = reason instanceof Error ? reason : new Error("Could not upload bytes");
      const forbidden = reason instanceof ApiError && (reason.status === 401 || reason.status === 403);
      setState(forbidden ? "forbidden" : "error");
      setMessage(error.name === "AbortError" ? "Upload cancelled." : error.message);
      onError?.(error);
    } finally {
      controller.current = null;
    }
  };

  const cancel = () => controller.current?.abort();
  return (
    <div className="upload-transfer" aria-live="polite">
      <div className="job-progress" aria-label={`Upload progress ${progress}%`}><span style={{ width: `${progress}%` }} /></div>
      <span className="card-detail">{message || `${file.name} · ${Math.round(file.size / 1024)} KiB`}</span>
      <div className="inline-actions">
        {state !== "succeeded" && <button className="primary-button" onClick={() => void transfer()} disabled={state === "submitting"}>{state === "submitting" ? `${progress}% · Uploading…` : "Upload bytes"}</button>}
        {state === "submitting" && <button className="quiet-button" onClick={cancel}>Cancel</button>}
      </div>
      {(state === "error" || state === "forbidden") && <span className="form-error" role="alert">{message}</span>}
    </div>
  );
}
