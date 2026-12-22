import React, { useState } from "react";
import { getExportUrl, markFalseAlarm, recalibrateThreshold } from "../api.js";

export default function HistoryStatsPanel({
  t,
  categories,
  stats,
  logs,
  filterCategory,
  filterSource,
  onFilterCategoryChange,
  onFilterSourceChange,
  onRefresh,
  onThresholdChange,
}) {
  const [statusMsg, setStatusMsg] = useState("");
  const [errorMsg, setErrorMsg] = useState("");

  const handleRecalibrate = async () => {
    setErrorMsg("");
    try {
      const data = await recalibrateThreshold();
      if (onThresholdChange) onThresholdChange(data.threshold);
      if (data.updated) {
        setStatusMsg(
          `${t("recalOk")}: ${Number(data.threshold).toFixed(4)} (${data.samples_used} ${t("samples")})`
        );
      } else {
        setStatusMsg(t("recalNone"));
      }
      if (onRefresh) onRefresh();
    } catch (err) {
      setErrorMsg(`${t("errorPrefix")}: ${err.message}`);
    }
  };

  const handleFlagRow = async (logId) => {
    setErrorMsg("");
    try {
      await markFalseAlarm(logId);
      setStatusMsg(t("falseAlarmLogged"));
      if (onRefresh) onRefresh();
    } catch (err) {
      setErrorMsg(`${t("errorPrefix")}: ${err.message}`);
    }
  };

  const sourceBadge = (src) => {
    if (src === "webcam") return { text: t("srcWebcam"), cls: "border-sky-500/50 text-sky-300 bg-sky-500/10" };
    if (src === "video") return { text: t("srcVideo"), cls: "border-purple-500/50 text-purple-300 bg-purple-500/10" };
    return { text: t("srcUpload"), cls: "border-line text-neutral-300 bg-obsidian" };
  };

  return (
    <div className="flex flex-col gap-4">
      {/* KPI cards */}
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
        <StatCard label={t("statTotal")} value={stats?.total ?? 0} />
        <StatCard label={t("statPass")} value={stats?.pass_count ?? 0} cls="text-limepulse" />
        <StatCard label={t("statFail")} value={stats?.fail_count ?? 0} cls="text-red-400" />
        <StatCard label={t("statDefect")} value={`${stats?.defect_rate_pct ?? 0}%`} />
        <StatCard label={t("statGlare")} value={stats?.glare_warnings ?? 0} cls="text-yellow-300" />
        <StatCard label={t("statFa")} value={stats?.false_alarm_count ?? 0} cls="text-red-300" />
      </div>

      <div className="card">
        <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
          <h2 className="text-sm font-bold uppercase tracking-wider text-neutral-300">
            {t("historyTitle")}
          </h2>

          <div className="flex flex-wrap items-center gap-2">
            <select
              aria-label={t("filterCategory")}
              value={filterCategory}
              onChange={(e) => onFilterCategoryChange(e.target.value)}
              className="input-dark py-1.5 text-xs"
            >
              <option value="">{t("allCategories")}</option>
              {categories.map((cat) => (
                <option key={cat} value={cat}>
                  {cat}
                </option>
              ))}
            </select>

            <select
              aria-label={t("filterSource")}
              value={filterSource}
              onChange={(e) => onFilterSourceChange(e.target.value)}
              className="input-dark py-1.5 text-xs"
            >
              <option value="">{t("allSources")}</option>
              <option value="upload">{t("srcUpload")}</option>
              <option value="webcam">{t("srcWebcam")}</option>
              <option value="video">{t("srcVideo")}</option>
            </select>

            <button type="button" onClick={onRefresh} className="btn py-1.5 text-xs">
              {t("refresh")}
            </button>

            <button type="button" onClick={handleRecalibrate} className="btn-outline-accent py-1.5 text-xs">
              {t("autoCalibrate")}
            </button>

            <a
              href={getExportUrl()}
              download="jinggqc_inspections.csv"
              className="btn-accent py-1.5 text-xs"
            >
              {t("exportCsv")}
            </a>
          </div>
        </div>

        {statusMsg && <p className="mb-3 text-xs font-medium text-limepulse">{statusMsg}</p>}
        {errorMsg && <p className="mb-3 text-xs font-medium text-red-400">{errorMsg}</p>}

        <div className="overflow-x-auto">
          <table className="w-full border-collapse text-left text-sm">
            <thead>
              <tr className="border-b border-line text-[11px] uppercase tracking-wider text-neutral-400">
                <th className="px-3 py-2">{t("thTime")}</th>
                <th className="px-3 py-2">{t("thCategory")}</th>
                <th className="px-3 py-2">{t("thSource")}</th>
                <th className="px-3 py-2">{t("thVerdict")}</th>
                <th className="px-3 py-2">{t("thScore")}</th>
                <th className="px-3 py-2">{t("thGlare")}</th>
                <th className="px-3 py-2 text-right">{t("thAction")}</th>
              </tr>
            </thead>
            <tbody>
              {(!logs || logs.length === 0) ? (
                <tr>
                  <td colSpan={7} className="px-3 py-8 text-center text-sm text-neutral-500">
                    {t("emptyHistory")}
                  </td>
                </tr>
              ) : (
                logs.map((row) => {
                  const sb = sourceBadge(row.source);
                  return (
                    <tr key={row.id} className="border-b border-line/60 hover:bg-obsidian/60">
                      <td className="whitespace-nowrap px-3 py-2 font-mono text-xs text-neutral-300">
                        {row.ts ? row.ts.replace("T", " ") : "—"}
                        {row.video_ts_sec !== null && row.video_ts_sec !== undefined && (
                          <span className="ml-1.5 text-[10px] text-purple-300">
                            @{row.video_ts_sec}s
                          </span>
                        )}
                      </td>
                      <td className="whitespace-nowrap px-3 py-2 text-xs font-semibold text-white">
                        {row.category || "tile"}
                      </td>
                      <td className="whitespace-nowrap px-3 py-2">
                        <span className={`rounded border px-1.5 py-0.5 text-[10px] font-bold ${sb.cls}`}>
                          {sb.text}
                        </span>
                      </td>
                      <td className="whitespace-nowrap px-3 py-2">
                        <span
                          className={`rounded-full px-2.5 py-0.5 text-[10px] font-black ${
                            row.verdict === "PASS"
                              ? "bg-limepulse text-obsidian"
                              : "bg-red-500 text-white"
                          }`}
                        >
                          {row.verdict === "PASS" ? t("pass") : t("fail")}
                        </span>
                        {row.false_alarm && (
                          <span className="ml-1.5 text-[10px] font-bold text-red-300">
                            {t("faShort")}
                          </span>
                        )}
                      </td>
                      <td className="whitespace-nowrap px-3 py-2 font-mono text-xs text-white">
                        {Number(row.score).toFixed(4)}
                      </td>
                      <td className="whitespace-nowrap px-3 py-2 text-xs">
                        {row.lighting_warning ? (
                          <span className="font-bold text-yellow-300" title={t("glareWarning")}>
                            ⚠
                          </span>
                        ) : (
                          <span className="text-neutral-600">—</span>
                        )}
                      </td>
                      <td className="whitespace-nowrap px-3 py-2 text-right">
                        {row.verdict === "FAIL" && !row.false_alarm ? (
                          <button
                            type="button"
                            onClick={() => handleFlagRow(row.id)}
                            className="rounded border border-red-500/60 px-2 py-0.5 text-[11px] font-semibold text-red-300 transition hover:bg-red-500/15"
                          >
                            {t("faShort")}
                          </button>
                        ) : (
                          <span className="text-xs text-neutral-700">—</span>
                        )}
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}

function StatCard({ label, value, cls = "text-white" }) {
  return (
    <div className="card py-3">
      <p className="text-[11px] font-semibold uppercase tracking-wider text-neutral-400">
        {label}
      </p>
      <p className={`mt-1 font-mono text-xl font-black ${cls}`}>{value}</p>
    </div>
  );
}
