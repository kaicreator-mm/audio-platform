import { useEffect, useRef, useState } from "react";
import type { ApiClient } from "../../api/client";

export function Waveform({ assetId, api }: { assetId: string; api: ApiClient }) {
  const canvasRef = useRef<HTMLCanvasElement>(null); const [state, setState] = useState<"loading" | "ready" | "error">("loading");
  useEffect(() => { let live = true; api.waveform(assetId, 180).then((data) => { if (!live) return; setState("ready"); const canvas = canvasRef.current; if (!canvas) return; const context = canvas.getContext("2d"); if (!context) return; canvas.width = canvas.clientWidth * 2; canvas.height = canvas.clientHeight * 2; context.scale(2, 2); const h = canvas.clientHeight; context.fillStyle = "#edf0ed"; context.fillRect(0, 0, canvas.clientWidth, h); context.strokeStyle = "#bf7d50"; context.lineWidth = 1; const step = canvas.clientWidth / Math.max(1, data.max.length); data.max.forEach((peak, index) => { const low = data.min[index] ?? -peak; context.beginPath(); context.moveTo(index * step, h / 2 + low * h * 0.42); context.lineTo(index * step, h / 2 + peak * h * 0.42); context.stroke(); }); }).catch(() => live && setState("error")); return () => { live = false; }; }, [api, assetId]);
  return <div className="waveform-box" aria-label={state === "ready" ? "Audio waveform" : "Waveform unavailable"}>{state === "loading" && <span className="wave-overlay">loading waveform…</span>}{state === "error" && <span className="wave-overlay">waveform unavailable</span>}<canvas ref={canvasRef} /></div>;
}
