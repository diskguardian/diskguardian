const state = { lastScanId: null, lastRootPath: null };

function formatBytes(bytes) {
  if (!bytes) return "0 o";
  const units = ["o", "Ko", "Mo", "Go", "To"];
  let i = 0;
  let value = bytes;
  while (value >= 1024 && i < units.length - 1) {
    value /= 1024;
    i++;
  }
  return `${value.toFixed(1)} ${units[i]}`;
}

function riskClass(score) {
  if (score >= 0.6) return "risk-high";
  if (score >= 0.3) return "risk-medium";
  return "risk-low";
}

async function api(path, options = {}) {
  const response = await fetch(path, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    throw new Error(body.detail || `Erreur ${response.status}`);
  }
  return response.status === 204 ? null : response.json();
}

async function refreshSummary() {
  const summary = await api("/api/dashboard/summary");
  const grid = document.getElementById("summary-grid");

  const bars = Object.entries(summary.reclaimable_by_classification)
    .sort((a, b) => b[1] - a[1])
    .map(([label, bytes]) => {
      const pct = summary.reclaimable_bytes ? (bytes / summary.reclaimable_bytes) * 100 : 0;
      return `<div class="bar-row"><span style="width:110px">${label}</span>
        <div class="bar-track"><div class="bar-fill" style="width:${pct}%"></div></div>
        <span>${formatBytes(bytes)}</span></div>`;
    })
    .join("");

  grid.innerHTML = `
    <div class="stat-tile"><div class="value">${summary.total_files_tracked}</div><div class="label">Fichiers suivis</div></div>
    <div class="stat-tile"><div class="value">${formatBytes(summary.reclaimable_bytes)}</div><div class="label">Espace récupérable</div></div>
    <div class="stat-tile"><div class="value">${summary.suspicious_links_count}</div><div class="label">Liens suspects</div></div>
    <div class="stat-tile"><div class="value">${formatBytes(summary.apt_cache_bytes)}</div><div class="label">Cache apt</div></div>
    <div class="stat-tile" style="grid-column: span 2">${bars || '<span class="label">Aucune donnée pour le moment</span>'}</div>
  `;

  if (summary.last_scan) {
    state.lastScanId = summary.last_scan.id;
    state.lastRootPath = summary.last_scan.root_path;
  }
}

async function refreshFiles() {
  const classification = document.getElementById("classification-filter").value;
  const params = new URLSearchParams({ status: "active" });
  if (classification) params.set("classification", classification);
  if (state.lastScanId) params.set("scan_run_id", state.lastScanId);

  const files = await api(`/api/files?${params.toString()}`);
  const tbody = document.querySelector("#files-table tbody");
  tbody.innerHTML = files.map(f => `
    <tr data-id="${f.id}">
      <td title="${f.path}">${f.path}</td>
      <td>${formatBytes(f.size_bytes)}</td>
      <td><span class="badge">${f.classification}</span></td>
      <td>${f.reasons}</td>
      <td>${f.llm_explanation || "—"}</td>
      <td class="${riskClass(f.risk_score)}">${f.llm_recommendation || "—"}</td>
      <td>
        <button class="secondary" data-action="trash">Corbeille</button>
        <button class="secondary" data-action="quarantine">Quarantaine</button>
      </td>
    </tr>
  `).join("") || `<tr><td colspan="7">Aucun fichier. Lance un scan.</td></tr>`;
}

async function refreshLinks() {
  const links = await api("/api/security/links");
  const tbody = document.querySelector("#links-table tbody");
  tbody.innerHTML = links.map(l => `
    <tr data-id="${l.id}">
      <td><a href="${l.url}" target="_blank" rel="noopener noreferrer">${l.url}</a></td>
      <td>${l.domain}</td>
      <td class="${riskClass(l.risk_score)}">${(l.risk_score * 100).toFixed(0)}%</td>
      <td>${l.reasons}</td>
      <td title="${l.source_path}">${l.source_path}</td>
      <td><button class="secondary" data-action="ignore">Ignorer</button></td>
    </tr>
  `).join("") || `<tr><td colspan="6">Aucun lien suspect détecté.</td></tr>`;
}

document.getElementById("scan-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const path = document.getElementById("scan-path").value.trim();
  const statusEl = document.getElementById("scan-status");
  statusEl.textContent = "Scan en cours...";
  try {
    const run = await api("/api/scan", { method: "POST", body: JSON.stringify({ root_path: path }) });
    state.lastScanId = run.id;
    state.lastRootPath = run.root_path;
    statusEl.textContent = `Scan terminé : ${run.files_scanned} fichiers, ${formatBytes(run.total_size_bytes)}.`;
    await Promise.all([refreshSummary(), refreshFiles()]);
  } catch (err) {
    statusEl.textContent = `Erreur : ${err.message}`;
  }
});

document.getElementById("classification-filter").addEventListener("change", refreshFiles);

document.getElementById("explain-btn").addEventListener("click", async () => {
  if (!state.lastScanId) return alert("Lance d'abord un scan.");
  const btn = document.getElementById("explain-btn");
  btn.disabled = true;
  btn.textContent = "Analyse en cours...";
  try {
    await api(`/api/scans/${state.lastScanId}/explain`, { method: "POST" });
    await refreshFiles();
  } catch (err) {
    alert(err.message);
  } finally {
    btn.disabled = false;
    btn.textContent = "Expliquer avec l'IA";
  }
});

document.getElementById("security-scan-btn").addEventListener("click", async () => {
  const path = state.lastRootPath || document.getElementById("scan-path").value.trim();
  if (!path) return alert("Indique un dossier à scanner (champ ci-dessus) d'abord.");
  try {
    const result = await api("/api/security/scan", { method: "POST", body: JSON.stringify({ root_path: path }) });
    alert(`${result.flagged} nouveau(x) lien(s) suspect(s) détecté(s).`);
    await Promise.all([refreshSummary(), refreshLinks()]);
  } catch (err) {
    alert(err.message);
  }
});

document.querySelector("#files-table tbody").addEventListener("click", async (e) => {
  const button = e.target.closest("button[data-action]");
  if (!button) return;
  const row = button.closest("tr");
  const id = row.dataset.id;
  try {
    await api(`/api/files/${id}/${button.dataset.action}`, { method: "POST" });
    await Promise.all([refreshSummary(), refreshFiles()]);
  } catch (err) {
    alert(err.message);
  }
});

document.querySelector("#links-table tbody").addEventListener("click", async (e) => {
  const button = e.target.closest("button[data-action='ignore']");
  if (!button) return;
  const id = button.closest("tr").dataset.id;
  try {
    await api(`/api/security/links/${id}/ignore`, { method: "POST" });
    await refreshLinks();
  } catch (err) {
    alert(err.message);
  }
});

document.getElementById("apt-preview-btn").addEventListener("click", async () => {
  const el = document.getElementById("apt-preview");
  el.textContent = "Chargement...";
  try {
    const preview = await api("/api/system/apt/autoremove-preview");
    el.textContent = preview.packages.length
      ? `Paquets à supprimer : ${preview.packages.join(", ")}\nEspace estimé libéré : ${preview.estimated_space_freed || "inconnu"}`
      : "Aucun paquet orphelin détecté.";
  } catch (err) {
    el.textContent = `Erreur : ${err.message}`;
  }
});

(async function init() {
  await refreshSummary();
  await Promise.all([refreshFiles(), refreshLinks()]);
})();
