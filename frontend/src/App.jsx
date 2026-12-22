import React, { useCallback, useEffect, useMemo, useState } from "react";
import { fetchHealth, fetchLogs, fetchModels, fetchStats, selectModel } from "./api.js";
import { createTranslator } from "./i18n.js";
import Navbar from "./components/Navbar.jsx";
import ImageWebcamPanel from "./components/ImageWebcamPanel.jsx";
import VideoTestPanel from "./components/VideoTestPanel.jsx";
import HistoryStatsPanel from "./components/HistoryStatsPanel.jsx";

export default function App() {
  const [lang, setLang] = useState("en");
  const [tab, setTab] = useState("inspect");
  const [health, setHealth] = useState(null);
  const [categories, setCategories] = useState(["tile"]);
  const [activeCategory, setActiveCategory] = useState("tile");
  const [activeThreshold, setActiveThreshold] = useState(0.2407);
  const [switching, setSwitching] = useState(false);

  const [stats, setStats] = useState(null);
  const [logs, setLogs] = useState([]);
  const [filterCategory, setFilterCategory] = useState("");
  const [filterSource, setFilterSource] = useState("");
  const [toast, setToast] = useState("");

  const t = useMemo(() => createTranslator(lang), [lang]);

  const refreshTelemetry = useCallback(async (catOverride, srcOverride) => {
    const cat = catOverride !== undefined ? catOverride : filterCategory;
    const src = srcOverride !== undefined ? srcOverride : filterSource;
    try {
      const [h, st, lg] = await Promise.all([
        fetchHealth().catch(() => null),
        fetchStats({ category: cat, source: src }),
        fetchLogs({ limit: 40, category: cat, source: src }),
      ]);
      if (h) setHealth(h);
      if (st) setStats(st);
      if (lg?.logs) setLogs(lg.logs);
    } catch {
      setHealth({ status: "offline" });
    }
  }, [filterCategory, filterSource]);

  useEffect(() => {
    (async () => {
      try {
        const m = await fetchModels();
        setCategories(m.categories || ["tile"]);
        setActiveCategory(m.active_category || "tile");
        setActiveThreshold(m.active_threshold ?? 0.2407);
      } catch {
        // leave defaults until health recovers
      }
      await refreshTelemetry("", "");
    })();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    refreshTelemetry(filterCategory, filterSource);
  }, [filterCategory, filterSource, refreshTelemetry]);

  const handleSelectCategory = async (category) => {
    setSwitching(true);
    try {
      const data = await selectModel(category);
      setActiveCategory(data.active_category);
      setActiveThreshold(data.active_threshold);
      setCategories(data.categories || categories);
      setToast(`${t("modelSwitched")} ${data.active_category} (${Number(data.active_threshold).toFixed(4)})`);
      setTimeout(() => setToast(""), 3000);
      await refreshTelemetry();
    } finally {
      setSwitching(false);
    }
  };

  const tabs = [
    { id: "inspect", label: t("tabInspect") },
    { id: "video", label: t("tabVideo") },
    { id: "history", label: t("tabHistory") },
  ];

  return (
    <div className="min-h-screen bg-obsidian text-white">
      <Navbar
        t={t}
        lang={lang}
        onLangChange={setLang}
        categories={categories}
        activeCategory={activeCategory}
        activeThreshold={activeThreshold}
        onSelectCategory={handleSelectCategory}
        health={health}
        switching={switching}
      />

      <main className="mx-auto max-w-6xl px-4 py-5 md:px-6">
        <div className="mb-5 flex flex-wrap items-center justify-between gap-3">
          <nav className="inline-flex rounded-xl border border-line bg-surface p-1">
            {tabs.map((item) => (
              <button
                key={item.id}
                type="button"
                onClick={() => setTab(item.id)}
                className={`rounded-lg px-4 py-2 text-sm font-bold transition ${
                  tab === item.id
                    ? "bg-limepulse text-obsidian"
                    : "text-neutral-300 hover:text-white"
                }`}
              >
                {item.label}
              </button>
            ))}
          </nav>

          {toast && (
            <span className="rounded-lg border border-limepulse/40 bg-limepulse/10 px-3 py-1.5 text-xs font-semibold text-limepulse">
              {toast}
            </span>
          )}
        </div>

        <div className={tab === "inspect" ? "block" : "hidden"}>
          <ImageWebcamPanel
            t={t}
            activeThreshold={activeThreshold}
            onThresholdChange={(thr) => {
              setActiveThreshold(thr);
              refreshTelemetry();
            }}
            onInspectionDone={() => refreshTelemetry()}
            onFalseAlarmDone={() => refreshTelemetry()}
          />
        </div>

        <div className={tab === "video" ? "block" : "hidden"}>
          <VideoTestPanel
            t={t}
            onVideoAnalyzed={() => refreshTelemetry()}
            onFalseAlarmDone={() => refreshTelemetry()}
          />
        </div>

        <div className={tab === "history" ? "block" : "hidden"}>
          <HistoryStatsPanel
            t={t}
            categories={categories}
            stats={stats}
            logs={logs}
            filterCategory={filterCategory}
            filterSource={filterSource}
            onFilterCategoryChange={setFilterCategory}
            onFilterSourceChange={setFilterSource}
            onRefresh={() => refreshTelemetry()}
            onThresholdChange={(thr) => {
              setActiveThreshold(thr);
              refreshTelemetry();
            }}
          />
        </div>
      </main>
    </div>
  );
}
