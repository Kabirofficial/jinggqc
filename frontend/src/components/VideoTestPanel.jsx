import React, { useMemo, useRef, useState } from "react";
import { inspectVideo, markFalseAlarm } from "../api.js";

export default function VideoTestPanel({ t, onVideoAnalyzed, onFalseAlarmDone }) {
  const [videoFile, setVideoFile] = useState(null);
  const [dragOver, setDragOver] = useState(false);
  const [sampleEverySec, setSampleEverySec] = useState(1.0);
  const [maxFrames, setMaxFrames] = useState(30);
  const [saveFlaggedOnly, setSaveFlaggedOnly] = useState(false);
  const [loading, setLoading] = useState(false);
  const [errorMsg, setErrorMsg] = useState("");
  const [report, setReport] = useState(null);
  const [filter, setFilter] = useState("ALL");
  const [heatmapMode, setHeatmapMode] = useState(true);
  const [selectedFrame, setSelectedFrame] = useState(null);
  const [markedIds, setMarkedIds] = useState({});
  const inputRef = useRef(null);

  const filteredFrames = useMemo(() => {
    if (!report?.frames) return [];
    if (filter === "FAIL") return report.frames.filter((f) => f.verdict === "FAIL");
    if (filter === "GLARE") return report.frames.filter((f) => f.lighting_warning);
    return report.frames;
  }, [report, filter]);

  const handleAnalyze = async () => {
    if (!videoFile || loading) return;
    setLoading(true);
    setErrorMsg("");
    setSelectedFrame(null);
    setMarkedIds({});
    try {
      const data = await inspectVideo(videoFile, {
        sampleEverySec,
        maxFrames,
        saveFlaggedOnly,
      });
      setReport(data);
      setFilter("ALL");
      if (data.frames?.length) setSelectedFrame(data.frames[0]);
      if (onVideoAnalyzed) onVideoAnalyzed(data);
    } catch (err) {
      setErrorMsg(`${t("errorPrefix")}: ${err.message}`);
    } finally {
      setLoading(false);
    }
  };

  const handleFlagFrame = async (frame) => {
    if (!frame?.log_id || markedIds[frame.log_id]) return;
    try {
      await markFalseAlarm(frame.log_id);
      setMarkedIds((prev) => ({ ...prev, [frame.log_id]: true }));
      if (onFalseAlarmDone) onFalseAlarmDone();
    } catch (err) {
      setErrorMsg(`${t("errorPrefix")}: ${err.message}`);
    }
  };

  const handleDrop = (e) => {
    e.preventDefault();
    setDragOver(false);
    const f = e.dataTransfer.files?.[0];
    if (f) {
      setVideoFile(f);
      setErrorMsg("");
    }
  };

  return (
    <div className="flex flex-col gap-4">
      <div className="card">
        <h2 className="mb-3 text-sm font-bold uppercase tracking-wider text-neutral-300">
          {t("videoTitle")}
        </h2>

        <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
          <div className="lg:col-span-6">
            <div
              onDragOver={(e) => {
                e.preventDefault();
                setDragOver(true);
              }}
              onDragLeave={() => setDragOver(false)}
              onDrop={handleDrop}
              onClick={() => inputRef.current?.click()}
              className={`flex h-full min-h-[120px] cursor-pointer flex-col items-center justify-center rounded-xl border border-dashed px-4 py-5 text-center transition ${
                dragOver
                  ? "border-limepulse bg-limepulse/10"
                  : "border-line bg-obsidian hover:border-neutral-500"
              }`}
            >
              <input
                ref={inputRef}
                type="file"
                accept=".mp4,.avi,.mov,.mkv,.webm,video/*"
                className="hidden"
                onChange={(e) => {
                  setVideoFile(e.target.files?.[0] || null);
                  setErrorMsg("");
                }}
              />
              <span className="mb-2 rounded-full border border-line bg-surface px-3 py-1 text-xs font-semibold text-limepulse">
                {t("chooseVideo")}
              </span>
              <p className="text-xs text-neutral-400">
                {videoFile ? videoFile.name : t("videoDropHint")}
              </p>
            </div>
          </div>

          <div className="flex flex-col justify-between gap-3 lg:col-span-6">
            <div className="grid grid-cols-2 gap-3">
              <label className="flex flex-col gap-1 text-xs text-neutral-400">
                <span>{t("sampleEvery")}</span>
                <input
                  type="number"
                  min={0.25}
                  max={10}
                  step={0.25}
                  value={sampleEverySec}
                  onChange={(e) => setSampleEverySec(Number(e.target.value))}
                  className="input-dark font-mono"
                />
              </label>
              <label className="flex flex-col gap-1 text-xs text-neutral-400">
                <span>{t("maxFrames")}</span>
                <input
                  type="number"
                  min={1}
                  max={120}
                  step={1}
                  value={maxFrames}
                  onChange={(e) => setMaxFrames(Number(e.target.value))}
                  className="input-dark font-mono"
                />
              </label>
            </div>

            <label className="flex items-center gap-2 text-xs text-neutral-300">
              <input
                type="checkbox"
                checked={saveFlaggedOnly}
                onChange={(e) => setSaveFlaggedOnly(e.target.checked)}
                className="h-4 w-4 accent-[#CEFB05]"
              />
              <span>{t("saveFlaggedOnly")}</span>
            </label>

            <button
              type="button"
              onClick={handleAnalyze}
              disabled={!videoFile || loading}
              className="btn-accent w-full"
            >
              {loading ? t("processingVideo") : t("runVideo")}
            </button>
          </div>
        </div>

        {loading && (
          <div className="mt-3 h-1.5 w-full overflow-hidden rounded-full bg-obsidian border border-line">
            <div className="h-full w-1/3 animate-pulse rounded-full bg-limepulse" />
          </div>
        )}
        {errorMsg && <p className="mt-3 text-xs font-medium text-red-400">{errorMsg}</p>}
      </div>

      {!report ? (
        <div className="card py-10 text-center text-sm text-neutral-500">{t("noVideoYet")}</div>
      ) : (
        <>
          {/* Summary KPI strip */}
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
            <KpiCard label={t("videoFrames")} value={report.total_frames_sampled} />
            <KpiCard label={t("statPass")} value={report.pass_count} accent="lime" />
            <KpiCard label={t("statFail")} value={report.fail_count} accent="red" />
            <KpiCard label={t("statGlare")} value={report.glare_count} accent="yellow" />
            <KpiCard label={t("videoAvgScore")} value={Number(report.avg_score).toFixed(4)} />
            <KpiCard label={t("videoDuration")} value={`${report.duration_sec}s`} />
          </div>

          {/* Filter chips & heatmap toggle */}
          <div className="card">
            <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
              <div className="flex flex-wrap gap-2">
                {[
                  ["ALL", `${t("filterAll")} (${report.total_frames_sampled})`],
                  ["FAIL", `${t("filterFail")} (${report.fail_count})`],
                  ["GLARE", `${t("filterGlare")} (${report.glare_count})`],
                ].map(([key, label]) => (
                  <button
                    key={key}
                    type="button"
                    onClick={() => setFilter(key)}
                    className={`rounded-full border px-3 py-1 text-xs font-bold transition ${
                      filter === key
                        ? "border-limepulse bg-limepulse text-obsidian"
                        : "border-line bg-obsidian text-neutral-300 hover:border-neutral-500"
                    }`}
                  >
                    {label}
                  </button>
                ))}
              </div>

              <button
                type="button"
                onClick={() => setHeatmapMode((v) => !v)}
                className="btn-outline-accent py-1 text-xs"
              >
                {heatmapMode ? t("showHeatmap") : t("showOriginal")}
              </button>
            </div>

            {selectedFrame && (
              <div className="mb-4 grid grid-cols-1 gap-3 rounded-xl border border-line bg-obsidian p-3 md:grid-cols-12">
                <div className="grid grid-cols-2 gap-2 md:col-span-7">
                  <div>
                    <p className="mb-1 text-[11px] uppercase text-neutral-400">{t("original")}</p>
                    <img
                      src={`data:image/jpeg;base64,${selectedFrame.thumbnail}`}
                      alt="frame original"
                      className="h-44 w-full rounded border border-line bg-black object-contain"
                    />
                  </div>
                  <div>
                    <p className="mb-1 text-[11px] uppercase text-neutral-400">{t("heatmap")}</p>
                    <img
                      src={`data:image/jpeg;base64,${selectedFrame.heatmap_overlay}`}
                      alt="frame heatmap"
                      className="h-44 w-full rounded border border-line bg-black object-contain"
                    />
                  </div>
                </div>
                <div className="flex flex-col justify-between gap-2 md:col-span-5">
                  <div className="space-y-1 text-xs">
                    <div className="flex items-center gap-2">
                      <span
                        className={`rounded-full px-2.5 py-0.5 text-[11px] font-black ${
                          selectedFrame.verdict === "PASS"
                            ? "bg-limepulse text-obsidian"
                            : "bg-red-500 text-white"
                        }`}
                      >
                        {selectedFrame.verdict === "PASS" ? t("pass") : t("fail")}
                      </span>
                      <span className="font-mono text-neutral-300">
                        #{selectedFrame.frame_index} · {selectedFrame.timestamp_sec}s
                      </span>
                    </div>
                    <p className="font-mono text-neutral-300">
                      {t("score")}: {Number(selectedFrame.score).toFixed(4)} / {Number(report.threshold).toFixed(4)}
                    </p>
                    {selectedFrame.lighting_warning && (
                      <p className="font-semibold text-yellow-300">
                        ⚠ {t("glareWarning")} ({selectedFrame.overexposed_pct}%)
                      </p>
                    )}
                  </div>

                  {selectedFrame.log_id ? (
                    <button
                      type="button"
                      onClick={() => handleFlagFrame(selectedFrame)}
                      disabled={Boolean(markedIds[selectedFrame.log_id])}
                      className="btn-danger py-1.5 text-xs"
                    >
                      {markedIds[selectedFrame.log_id]
                        ? t("falseAlarmLogged")
                        : t("markFalseAlarm")}
                    </button>
                  ) : (
                    <span className="text-[11px] text-neutral-500">{t("notLogged")}</span>
                  )}
                </div>
              </div>
            )}

            {filteredFrames.length === 0 ? (
              <p className="py-6 text-center text-sm text-neutral-500">{t("noFramesMatch")}</p>
            ) : (
              <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-5">
                {filteredFrames.map((frame) => {
                  const isSelected = selectedFrame?.frame_index === frame.frame_index;
                  const src = heatmapMode ? frame.heatmap_overlay : frame.thumbnail;
                  return (
                    <button
                      key={frame.frame_index}
                      type="button"
                      onClick={() => setSelectedFrame(frame)}
                      className={`group flex flex-col overflow-hidden rounded-lg border bg-obsidian text-left transition ${
                        isSelected
                          ? "border-limepulse ring-1 ring-limepulse"
                          : "border-line hover:border-neutral-500"
                      }`}
                    >
                      <div className="relative">
                        <img
                          src={`data:image/jpeg;base64,${src}`}
                          alt={`Frame ${frame.frame_index}`}
                          className="h-28 w-full object-cover"
                        />
                        <span
                          className={`absolute left-1.5 top-1.5 rounded-full px-2 py-0.5 text-[10px] font-black ${
                            frame.verdict === "PASS"
                              ? "bg-limepulse text-obsidian"
                              : "bg-red-500 text-white"
                          }`}
                        >
                          {frame.verdict === "PASS" ? t("pass") : t("fail")}
                        </span>
                        {frame.lighting_warning && (
                          <span className="absolute right-1.5 top-1.5 rounded bg-yellow-400/90 px-1.5 py-0.5 text-[10px] font-bold text-obsidian">
                            ⚠
                          </span>
                        )}
                      </div>
                      <div className="flex items-center justify-between px-2 py-1.5 text-[11px]">
                        <span className="font-mono text-neutral-400">{frame.timestamp_sec}s</span>
                        <span className="font-mono font-semibold text-white">
                          {Number(frame.score).toFixed(3)}
                        </span>
                      </div>
                    </button>
                  );
                })}
              </div>
            )}
          </div>
        </>
      )}
    </div>
  );
}

function KpiCard({ label, value, accent }) {
  const valueClass =
    accent === "lime"
      ? "text-limepulse"
      : accent === "red"
      ? "text-red-400"
      : accent === "yellow"
      ? "text-yellow-300"
      : "text-white";
  return (
    <div className="card py-3">
      <p className="text-[11px] font-semibold uppercase tracking-wider text-neutral-400">
        {label}
      </p>
      <p className={`mt-1 font-mono text-xl font-black ${valueClass}`}>{value}</p>
    </div>
  );
}
