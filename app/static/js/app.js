const apiBase = window.APP_CONFIG?.apiBase || "/api/v1/media";

const form = document.getElementById("analyze-form");
const urlInput = document.getElementById("url-input");
const analyzeButton = document.getElementById("analyze-button");
const flash = document.getElementById("flash");
const resultSection = document.getElementById("result");
const resultContent = document.getElementById("result-content");
const historyGrid = document.getElementById("history-grid");

function escapeHtml(value) {
  return String(value)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");
}

function formatBytes(bytes) {
  if (!bytes) return "Unknown size";
  const units = ["B", "KB", "MB", "GB", "TB"];
  let value = bytes;
  let unitIndex = 0;

  while (value >= 1024 && unitIndex < units.length - 1) {
    value /= 1024;
    unitIndex += 1;
  }

  return `${value.toFixed(value >= 10 ? 0 : 1)} ${units[unitIndex]}`;
}

function formatDuration(seconds) {
  if (!seconds) return "Unknown";
  const hours = Math.floor(seconds / 3600);
  const minutes = Math.floor((seconds % 3600) / 60);
  const remainder = seconds % 60;
  return [hours, minutes, remainder]
    .filter((value, index) => value > 0 || index > 0)
    .map((value) => String(value).padStart(2, "0"))
    .join(":");
}

function formatDate(value) {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "Unknown";
  return date.toLocaleString();
}

function setFlash(message, kind = "info") {
  flash.hidden = false;
  flash.className = `flash flash-${kind}`;
  flash.textContent = message;
}

function clearFlash() {
  flash.hidden = true;
  flash.textContent = "";
  flash.className = "flash";
}

function isHttpUrl(value) {
  try {
    const parsed = new URL(value);
    return parsed.protocol === "http:" || parsed.protocol === "https:";
  } catch {
    return false;
  }
}

function renderResult(job) {
  const previewMedia = job.thumbnail_url
    ? `<img src="${escapeHtml(job.thumbnail_url)}" alt="${escapeHtml(job.title)} preview" />`
    : `<div class="preview-fallback">${escapeHtml(job.media_type)}</div>`;

  const formats = job.formats
    .map((format) => {
      const tags = [
        format.extension.toUpperCase(),
        format.quality || null,
        format.resolution || null,
        format.has_audio ? "Audio" : null,
        format.has_video ? "Video" : null,
        format.is_original ? "Original" : null,
        format.mime_type || null,
        format.filesize_bytes ? formatBytes(format.filesize_bytes) : null,
      ]
        .filter(Boolean)
        .map((tag) => `<span class="tag">${escapeHtml(tag)}</span>`)
        .join("");

      const baseDownloadUrl = `${apiBase}/jobs/${encodeURIComponent(job.id)}/download/${encodeURIComponent(format.id)}`;
      return `
        <article class="format-card">
          <div>
            <h4 class="format-title">${escapeHtml(format.label)}</h4>
            <div class="format-meta">${tags}</div>
          </div>
          <a class="download-link" href="${baseDownloadUrl}?mode=direct" download>
            Turbo Download (Fastest)
          </a>
          <a class="download-link" href="${baseDownloadUrl}?mode=proxy" download>
            Force Download (Stable)
          </a>
        </article>
      `;
    })
    .join("");

  resultContent.innerHTML = `
    <div class="result-shell">
      <article class="preview-card">
        <div class="preview-media">${previewMedia}</div>
        <div class="meta-list">
          <div class="meta-item"><span>Title</span><span>${escapeHtml(job.title)}</span></div>
          <div class="meta-item"><span>Source</span><span>${escapeHtml(job.source_name)}</span></div>
          <div class="meta-item"><span>Type</span><span>${escapeHtml(job.media_type)}</span></div>
          <div class="meta-item"><span>Duration</span><span>${escapeHtml(formatDuration(job.duration_seconds))}</span></div>
          <div class="meta-item"><span>Status</span><span>${escapeHtml(job.status)}</span></div>
          <div class="meta-item"><span>Created</span><span>${escapeHtml(formatDate(job.created_at))}</span></div>
        </div>
      </article>
      <section class="formats-panel">
        <div class="capsules">
          <span>${job.formats.length} format${job.formats.length === 1 ? "" : "s"} ready</span>
          <span>${escapeHtml(job.original_url)}</span>
        </div>
        <div class="formats-grid">${formats}</div>
      </section>
    </div>
  `;

  resultSection.hidden = false;
}

function renderHistory(jobs) {
  if (!jobs.length) {
    historyGrid.innerHTML = `<div class="empty-state">Your latest analyzed links will show up here.</div>`;
    return;
  }

  historyGrid.innerHTML = jobs
    .map(
      (job) => `
        <article class="history-card">
          <div>
            <h4 class="history-title">${escapeHtml(job.title)}</h4>
            <div class="history-meta">
              <span class="tag">${escapeHtml(job.source_name)}</span>
              <span class="tag">${escapeHtml(job.media_type)}</span>
              <span class="tag">${job.formats.length} format${job.formats.length === 1 ? "" : "s"}</span>
            </div>
          </div>
          <div class="meta-list">
            <div class="meta-item"><span>Created</span><span>${escapeHtml(formatDate(job.created_at))}</span></div>
            <div class="meta-item"><span>Status</span><span>${escapeHtml(job.status)}</span></div>
          </div>
        </article>
      `,
    )
    .join("");
}

async function loadHistory() {
  try {
    const response = await fetch(`${apiBase}/jobs?limit=6`);
    if (!response.ok) {
      throw new Error("Could not load recent jobs.");
    }
    const jobs = await response.json();
    renderHistory(jobs);
  } catch (error) {
    historyGrid.innerHTML = `<div class="empty-state">Recent job history will appear here once the database is running.</div>`;
  }
}

async function handleSubmit(event) {
  event.preventDefault();
  const url = urlInput.value.trim();

  if (!url) {
    setFlash("Paste a valid media link first.", "error");
    return;
  }
  if (!isHttpUrl(url)) {
    setFlash("Enter a full link starting with http:// or https://", "error");
    return;
  }

  analyzeButton.disabled = true;
  analyzeButton.textContent = "Analyzing...";
  setFlash("Checking the link and collecting available formats...", "info");

  try {
    const response = await fetch(`${apiBase}/analyze`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify({ url }),
    });

    const raw = await response.text();
    let payload = null;
    try {
      payload = raw ? JSON.parse(raw) : null;
    } catch {
      payload = null;
    }

    if (!response.ok) {
      if (payload && typeof payload === "object" && payload.detail) {
        const detail =
          typeof payload.detail === "string"
            ? payload.detail
            : JSON.stringify(payload.detail);
        throw new Error(detail);
      }
      throw new Error(raw?.trim() || `Request failed (${response.status}).`);
    }

    if (!payload || typeof payload !== "object") {
      throw new Error("Server returned an invalid response.");
    }

    renderResult(payload);
    setFlash("Formats are ready. Pick the one you want to download.", "success");
    await loadHistory();
  } catch (error) {
    setFlash(error.message || "Something went wrong while analyzing the link.", "error");
  } finally {
    analyzeButton.disabled = false;
    analyzeButton.textContent = "Fetch Media";
  }
}

document.addEventListener("DOMContentLoaded", () => {
  form.addEventListener("submit", handleSubmit);
  clearFlash();
  loadHistory();
});

