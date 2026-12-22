import React, { useCallback, useEffect, useRef, useState } from "react";
import { calibrateThreshold, inspectImage, markFalseAlarm, recalibrateThreshold } from "../api.js";

export default function ImageWebcamPanel({
  t,
  activeThreshold,
  onThresholdChange,
  onInspectionDone,
  onFalseAlarmDone,
}) {
  const [dragOver, setDragOver] = useState(false);
  const [selectedFile, setSelectedFile] = useState(null);
  const [previewUrl, setPreviewUrl] = useState("");
  const [result, setResult] = useState(null);
  const [loading, setLoading] = useState(false);
  const [statusMsg, setStatusMsg] = useState("");
  const [errorMsg, setErrorMsg] = useState("");
  const [faMarked, setFaMarked] = useState(false);

  const [thrInput, setThrInput] = useState(Number(activeThreshold || 0.2407).toFixed(4));
  const [camActive, setCamActive] = useState(false);
  const [autoMs, setAutoMs] = useState(0);

  const fileInputRef = useRef(null);
  const videoRef = useRef(null);
  const canvasRef = useRef(null);
  const streamRef = useRef(null);
  const inspectingRef = useRef(false);
  const autoTimerRef = useRef(null);

  useEffect(() => {
    setThrInput(Number(activeThreshold || 0.2407).toFixed(4));
  }, [activeThreshold]);

  useEffect(() => {
    return () => {
      if (previewUrl) URL.revokeObjectURL(previewUrl);
    };
  }, [previewUrl]);

  const stopCamera = useCallback(() => {
    if (autoTimerRef.current) {
      clearInterval(autoTimerRef.current);
      autoTimerRef.current = null;
    }
    setAutoMs(0);
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((track) => track.stop());
      streamRef.current = null;
    }
    if (videoRef.current) {
      videoRef.current.srcObject = null;
    }
    setCamActive(false);
  }, []);

  useEffect(() => () => stopCamera(), [stopCamera]);

  const setFileWithPreview = useCallback((file) => {
    if (!file) return;
    setSelectedFile(file);
    setPreviewUrl((prev) => {
      if (prev) URL.revokeObjectURL(prev);
      return URL.createObjectURL(file);
    });
    setErrorMsg("");
  }, []);

  const runInspectFile = useCallback(
    async (file, source = "upload") => {
      if (!file || inspectingRef.current) return;
      inspectingRef.current = true;
      setLoading(true);
      setErrorMsg("");
      setStatusMsg("");
      setFaMarked(false);
      try {
        const data = await inspectImage(file, source);
        setResult(data);
        if (onInspectionDone) onInspectionDone(data);
      } catch (err) {
        setErrorMsg(`${t("errorPrefix")}: ${err.message}`);
      } finally {
        inspectingRef.current = false;
        setLoading(false);
      }
    },
    [onInspectionDone, t]
  );

  const captureAndInspect = useCallback(async () => {
    const video = videoRef.current;
    if (!streamRef.current || !video || !video.videoWidth || inspectingRef.current) return;
    const canvas = canvasRef.current;
    canvas.width = video.videoWidth;
    canvas.height = video.videoHeight;
    canvas.getContext("2d").drawImage(video, 0, 0, canvas.width, canvas.height);

    const blob = await new Promise((resolve) => canvas.toBlob(resolve, "image/jpeg", 0.92));
    if (!blob) return;
    const file = new File([blob], "webcam_capture.jpg", { type: "image/jpeg" });
    setFileWithPreview(file);
    await runInspectFile(file, "webcam");
  }, [runInspectFile, setFileWithPreview]);

  useEffect(() => {
    if (autoTimerRef.current) {
      clearInterval(autoTimerRef.current);
      autoTimerRef.current = null;
    }
    if (camActive && autoMs > 0) {
      autoTimerRef.current = setInterval(() => {
        if (streamRef.current && !inspectingRef.current) {
          captureAndInspect();
        }
      }, autoMs);
    }
    return () => {
      if (autoTimerRef.current) {
        clearInterval(autoTimerRef.current);
        autoTimerRef.current = null;
      }
    };
  }, [autoMs, camActive, captureAndInspect]);

  useEffect(() => {
    const onKeyDown = (e) => {
      if (e.code !== "Space" || e.repeat || !streamRef.current) return;
      const el = document.activeElement;
      const tag = el ? el.tagName : "";
      if (
        tag === "INPUT" ||
        tag === "TEXTAREA" ||
        tag === "SELECT" ||
        tag === "BUTTON" ||
        el?.isContentEditable
      ) {
        return;
      }
      e.preventDefault();
      captureAndInspect();
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [captureAndInspect]);

  const startCamera = async () => {
    setErrorMsg("");
    if (!navigator.mediaDevices?.getUserMedia) {
      setErrorMsg(t("camErr"));
      return;
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: "environment" },
      });
      streamRef.current = stream;
      if (videoRef.current) {
        videoRef.current.srcObject = stream;
      }
      setCamActive(true);
    } catch {
      setErrorMsg(t("camErr"));
    }
  };

  const handleDrop = (e) => {
    e.preventDefault();
    setDragOver(false);
    const f = e.dataTransfer.files?.[0];
    if (f) setFileWithPreview(f);
  };

  const handleMarkFalseAlarm = async () => {
    if (!result?.id) return;
    try {
      await markFalseAlarm(result.id);
      setFaMarked(true);
      setStatusMsg(t("falseAlarmLogged"));
      if (onFalseAlarmDone) onFalseAlarmDone();
    } catch (err) {
      setErrorMsg(`${t("errorPrefix")}: ${err.message}`);
    }
  };

  const handleUpdateThreshold = async () => {
    const parsed = parseFloat(thrInput);
    if (Number.isNaN(parsed)) return;
    try {
      const data = await calibrateThreshold(parsed);
      setThrInput(Number(data.threshold).toFixed(4));
      if (onThresholdChange) onThresholdChange(data.threshold);
      setStatusMsg(`${t("thrUpdated")}: ${Number(data.threshold).toFixed(4)}`);
      setErrorMsg("");
    } catch (err) {
      setErrorMsg(`${t("errorPrefix")}: ${err.message}`);
    }
  };

  const handleRecalibrate = async () => {
    try {
      const data = await recalibrateThreshold();
      setThrInput(Number(data.threshold).toFixed(4));
      if (onThresholdChange) onThresholdChange(data.threshold);
      if (data.updated) {
        setStatusMsg(
          `${t("recalOk")}: ${Number(data.threshold).toFixed(4)} (${data.samples_used} ${t("samples")})`
        );
      } else {
        setStatusMsg(t("recalNone"));
      }
      setErrorMsg("");
    } catch (err) {
      setErrorMsg(`${t("errorPrefix")}: ${err.message}`);
    }
  };

  const scorePct = result
    ? Math.min(100, Math.max(2, (result.score / Math.max(result.threshold * 1.8, 0.01)) * 100))
    : 0;
  const thrPct = result
    ? Math.min(100, (result.threshold / Math.max(result.threshold * 1.8, 0.01)) * 100)
    : 55;

  return (
    <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
      {/* Left: Upload + Live Camera + Calibration */}
      <div className="flex flex-col gap-4 lg:col-span-5">
        <div className="card">
          <h2 className="mb-3 text-sm font-bold uppercase tracking-wider text-neutral-300">
            {t("uploadTitle")}
          </h2>

          <div
            onDragOver={(e) => {
              e.preventDefault();
              setDragOver(true);
            }}
            onDragLeave={() => setDragOver(false)}
            onDrop={handleDrop}
            onClick={() => fileInputRef.current?.click()}
            className={`flex cursor-pointer flex-col items-center justify-center rounded-xl border border-dashed px-4 py-6 text-center transition ${
              dragOver
                ? "border-limepulse bg-limepulse/10"
                : "border-line bg-obsidian hover:border-neutral-500"
            }`}
          >
            <input
              ref={fileInputRef}
              type="file"
              accept="image/*"
              className="hidden"
              onChange={(e) => setFileWithPreview(e.target.files?.[0])}
            />
            <span className="mb-2 rounded-full border border-line bg-surface px-3 py-1 text-xs font-semibold text-limepulse">
              {t("chooseImage")}
            </span>
            <p className="text-xs text-neutral-400">
              {selectedFile ? selectedFile.name : t("dropHint")}
            </p>
          </div>

          <button
            type="button"
            onClick={() => runInspectFile(selectedFile, "upload")}
            disabled={!selectedFile || loading}
            className="btn-accent mt-3 w-full"
          >
            {loading ? t("inspecting") : t("inspectBtn")}
          </button>
        </div>

        <div className="card">
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-sm font-bold uppercase tracking-wider text-neutral-300">
              {t("cameraTitle")}
            </h2>
            <div className="flex items-center gap-1.5">
              <label htmlFor="auto-ms" className="text-xs text-neutral-400">
                {t("autoLabel")}
              </label>
              <select
                id="auto-ms"
                value={autoMs}
                onChange={(e) => setAutoMs(Number(e.target.value))}
                disabled={!camActive}
                className="input-dark py-1 text-xs"
              >
                <option value={0}>{t("autoOff")}</option>
                <option value={1000}>1s</option>
                <option value={2000}>2s</option>
                <option value={5000}>5s</option>
              </select>
            </div>
          </div>

          <div className="flex flex-wrap gap-2">
            <button type="button" onClick={startCamera} disabled={camActive} className="btn flex-1">
              {t("camStart")}
            </button>
            <button
              type="button"
              onClick={captureAndInspect}
              disabled={!camActive || loading}
              className="btn-accent flex-1"
            >
              {t("camCapture")}
            </button>
            <button type="button" onClick={stopCamera} disabled={!camActive} className="btn-danger">
              {t("camStop")}
            </button>
          </div>

          <p className="mt-2 text-[11px] text-neutral-500">{t("spaceHint")}</p>

          <video
            ref={videoRef}
            autoPlay
            playsInline
            muted
            className={`mt-3 w-full rounded-lg border border-line bg-black object-contain ${
              camActive ? "max-h-56" : "hidden"
            }`}
          />
          <canvas ref={canvasRef} className="hidden" />
        </div>

        <div className="card">
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-xs font-semibold uppercase tracking-wider text-neutral-400">
              {t("threshold")}:
            </span>
            <input
              type="number"
              step="0.005"
              value={thrInput}
              onChange={(e) => setThrInput(e.target.value)}
              className="input-dark w-24 py-1.5 font-mono text-sm"
            />
            <button type="button" onClick={handleUpdateThreshold} className="btn py-1.5 text-xs">
              {t("update")}
            </button>
            <button
              type="button"
              onClick={handleRecalibrate}
              className="btn-outline-accent py-1.5 text-xs"
            >
              {t("autoCalibrate")}
            </button>
          </div>
          {statusMsg && <p className="mt-2 text-xs font-medium text-limepulse">{statusMsg}</p>}
          {errorMsg && <p className="mt-2 text-xs font-medium text-red-400">{errorMsg}</p>}
        </div>
      </div>

      {/* Right: Result + Side-by-Side Original / Heatmap */}
      <div className="card flex flex-col lg:col-span-7">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <h2 className="text-sm font-bold uppercase tracking-wider text-neutral-300">
            {t("resultTitle")}
          </h2>
          {result && (
            <span
              className={`rounded-full px-4 py-1 text-sm font-black tracking-wider ${
                result.verdict === "PASS"
                  ? "bg-limepulse text-obsidian"
                  : "bg-red-500 text-white"
              }`}
            >
              {result.verdict === "PASS" ? t("pass") : t("fail")}
            </span>
          )}
        </div>

        {!result ? (
          <div className="flex flex-1 items-center justify-center rounded-xl border border-dashed border-line bg-obsidian p-10 text-center text-sm text-neutral-500">
            {t("noResult")}
          </div>
        ) : (
          <div className="flex flex-col gap-4">
            {/* Score bar vs threshold */}
            <div className="rounded-lg border border-line bg-obsidian p-3">
              <div className="mb-1.5 flex items-center justify-between text-xs">
                <span className="font-semibold text-neutral-300">
                  {t("score")}:{" "}
                  <span className="font-mono text-white">{Number(result.score).toFixed(4)}</span>
                </span>
                <span className="font-mono text-neutral-400">
                  {t("threshold")}: {Number(result.threshold).toFixed(4)}
                </span>
              </div>
              <div className="relative h-3 w-full overflow-hidden rounded-full bg-surface border border-line">
                <div
                  className={`h-full transition-all ${
                    result.verdict === "PASS" ? "bg-limepulse" : "bg-red-500"
                  }`}
                  style={{ width: `${scorePct}%` }}
                />
                <div
                  title={`${t("threshold")}: ${result.threshold}`}
                  className="absolute top-0 bottom-0 w-0.5 bg-white"
                  style={{ left: `${thrPct}%` }}
                />
              </div>
            </div>

            {/* Glare warning banner */}
            {result.lighting_warning && (
              <div className="rounded-lg border border-yellow-400/50 bg-yellow-400/10 px-3 py-2 text-xs font-semibold text-yellow-300">
                ⚠ {t("glareWarning")} ({result.overexposed_pct}%)
              </div>
            )}

            {/* Side-by-side Original + Heatmap */}
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <div className="rounded-lg border border-line bg-black p-2">
                <p className="mb-1.5 text-[11px] font-semibold uppercase tracking-wider text-neutral-400">
                  {t("original")}
                </p>
                {previewUrl ? (
                  <img
                    src={previewUrl}
                    alt={t("original")}
                    className="h-64 w-full rounded object-contain"
                  />
                ) : (
                  <div className="flex h-64 items-center justify-center text-xs text-neutral-600">
                    —
                  </div>
                )}
              </div>

              <div className="rounded-lg border border-line bg-black p-2">
                <p className="mb-1.5 text-[11px] font-semibold uppercase tracking-wider text-neutral-400">
                  {t("heatmap")}
                </p>
                <img
                  src={`data:image/jpeg;base64,${result.heatmap_b64}`}
                  alt={t("heatmap")}
                  className="h-64 w-full rounded object-contain"
                />
              </div>
            </div>

            {result.verdict === "FAIL" && (
              <div className="flex items-center justify-between gap-2">
                <span className="text-xs text-neutral-500">
                  ID #{result.id} · {result.category} · {result.source}
                </span>
                <button
                  type="button"
                  onClick={handleMarkFalseAlarm}
                  disabled={faMarked}
                  className="btn-danger"
                >
                  {faMarked ? t("falseAlarmLogged") : t("markFalseAlarm")}
                </button>
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
