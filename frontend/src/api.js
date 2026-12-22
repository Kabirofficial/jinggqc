async function handleJson(res) {
  let payload = null;
  try {
    payload = await res.json();
  } catch {
    payload = null;
  }
  if (!res.ok) {
    const detail = payload?.detail || `HTTP ${res.status}`;
    throw new Error(detail);
  }
  return payload;
}

export function fetchHealth() {
  return fetch("/health").then(handleJson);
}

export function fetchModels() {
  return fetch("/models").then(handleJson);
}

export function selectModel(category) {
  return fetch(`/models/select?category=${encodeURIComponent(category)}`, {
    method: "POST",
  }).then(handleJson);
}

export function inspectImage(file, source = "upload") {
  const form = new FormData();
  form.append("file", file);
  form.append("source", source);
  return fetch("/inspect", { method: "POST", body: form }).then(handleJson);
}

export function inspectVideo(file, { sampleEverySec = 1.0, maxFrames = 30, saveFlaggedOnly = false }) {
  const form = new FormData();
  form.append("file", file);
  form.append("sample_every_sec", String(sampleEverySec));
  form.append("max_frames", String(maxFrames));
  form.append("save_flagged_only", String(Boolean(saveFlaggedOnly)));
  return fetch("/inspect/video", { method: "POST", body: form }).then(handleJson);
}

export function fetchLogs({ limit = 25, category = "", source = "" } = {}) {
  const params = new URLSearchParams({ limit: String(limit) });
  if (category) params.set("category", category);
  if (source) params.set("source", source);
  return fetch(`/logs?${params.toString()}`).then(handleJson);
}

export function fetchStats({ category = "", source = "" } = {}) {
  const params = new URLSearchParams();
  if (category) params.set("category", category);
  if (source) params.set("source", source);
  const qs = params.toString();
  return fetch(`/stats${qs ? `?${qs}` : ""}`).then(handleJson);
}

export function markFalseAlarm(logId) {
  return fetch(`/feedback/${logId}`, { method: "POST" }).then(handleJson);
}

export function calibrateThreshold(newThreshold) {
  return fetch(`/calibrate?new_threshold=${encodeURIComponent(newThreshold)}`, {
    method: "POST",
  }).then(handleJson);
}

export function recalibrateThreshold() {
  return fetch("/recalibrate", { method: "POST" }).then(handleJson);
}

export function getExportUrl() {
  return "/export";
}
