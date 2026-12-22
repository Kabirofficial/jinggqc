import React from "react";

export default function Navbar({
  t,
  lang,
  onLangChange,
  categories,
  activeCategory,
  activeThreshold,
  onSelectCategory,
  health,
  switching,
}) {
  const isOk = health?.status === "ok";
  const isDegraded = health?.status === "degraded";
  const dotClass = isOk
    ? "bg-limepulse shadow-[0_0_8px_#CEFB05]"
    : isDegraded
    ? "bg-yellow-400"
    : "bg-red-500";
  const healthLabel = isOk
    ? t("healthOk")
    : isDegraded
    ? t("healthDegraded")
    : t("healthOffline");

  return (
    <header className="sticky top-0 z-20 border-b border-line bg-obsidian/95 backdrop-blur">
      <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-3 px-4 py-3.5 md:px-6">
        <div className="flex items-center gap-3">
          <div className="flex h-9 w-9 items-center justify-center rounded-lg border border-limepulse/40 bg-limepulse/10 font-black text-limepulse">
            JQ
          </div>
          <div>
            <div className="flex items-baseline gap-2">
              <span className="text-lg font-extrabold tracking-tight text-white">
                Jingg<span className="text-limepulse">QC</span>
              </span>
              <span className="rounded bg-surface px-1.5 py-0.5 text-[10px] font-bold uppercase tracking-wider text-neutral-400 border border-line">
                v4.0
              </span>
            </div>
            <p className="text-[11px] uppercase tracking-wider text-neutral-500">
              {t("subtitle")}
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <div className="flex items-center gap-2 rounded-lg border border-line bg-surface px-2.5 py-1.5">
            <label htmlFor="cat-select" className="text-xs font-medium text-neutral-400">
              {t("model")}
            </label>
            <select
              id="cat-select"
              value={activeCategory}
              disabled={switching || categories.length === 0}
              onChange={(e) => onSelectCategory(e.target.value)}
              className="bg-transparent text-sm font-bold text-white outline-none disabled:opacity-50"
            >
              {categories.map((cat) => (
                <option key={cat} value={cat} className="bg-obsidian text-white">
                  {cat}
                </option>
              ))}
            </select>
          </div>

          <div className="rounded-full border border-limepulse/40 bg-limepulse/10 px-3 py-1.5 text-xs font-bold text-limepulse">
            {t("threshold")}: {Number(activeThreshold || 0).toFixed(4)}
          </div>

          <div className="flex items-center gap-1.5 rounded-full border border-line bg-surface px-2.5 py-1.5 text-[11px] font-bold tracking-wider text-neutral-300">
            <span className={`h-2 w-2 rounded-full ${dotClass}`} />
            <span>{healthLabel}</span>
          </div>

          <select
            aria-label="Language"
            value={lang}
            onChange={(e) => onLangChange(e.target.value)}
            className="input-dark py-1.5 text-xs font-semibold"
          >
            <option value="en">English</option>
            <option value="gu">ગુજરાતી</option>
            <option value="hi">हिन्दी</option>
          </select>
        </div>
      </div>
    </header>
  );
}
