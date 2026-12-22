(function () {
  "use strict";

  const I18N = window.ASR_I18N || { en: {}, es: {} };
  const CHARTS = window.ASR_CHARTS || {};
  const PLANNER = window.ASR_PLANNER || {};

  function safeStorageGet(key) {
    try { return localStorage.getItem(key); } catch (_) { return null; }
  }
  function safeStorageSet(key, val) {
    try { localStorage.setItem(key, val); } catch (_) {}
  }
  function safeStorageRemove(key) {
    try { localStorage.removeItem(key); } catch (_) {}
  }

  const WATCHLIST_KEY = "asr-watchlist-v1";
  const NOTES_KEY = "asr-notes-v1";
  function loadJsonSet(k) { try { const arr = JSON.parse(safeStorageGet(k) || "[]"); return new Set(Array.isArray(arr) ? arr : []); } catch (_) { return new Set(); } }
  function loadJsonMap(k) { try { const o = JSON.parse(safeStorageGet(k) || "{}"); return o && typeof o === "object" && !Array.isArray(o) ? o : {}; } catch (_) { return {}; } }

  const state = {
    latest: null,
    changelog: [],
    history: [],
    lang: "en",
    category: "all",
    search: "",
    providerFilter: "",
    impactFilter: "all",
    primarySlug: "openai",
    fallbackSlug: "anthropic",
    sortKey: "created_at",
    sortDir: "desc",
    lastPlan: null,
    onlyWatchlist: false,
    filtersOpen: false,
    watchlist: loadJsonSet(WATCHLIST_KEY),
    notes: loadJsonMap(NOTES_KEY),
    visibleProviders: [],
    modalSlug: "",
  };

  let lastFocusedBeforeModal = null;
  let lastFocusedBeforeBriefing = null;

  function t(key, vars = {}) {
    const dict = I18N[state.lang] || I18N.en;
    let str = dict[key] ?? I18N.en[key] ?? key;
    for (const [k, v] of Object.entries(vars)) {
      str = str.replaceAll(`{${k}}`, String(v));
    }
    return str;
  }

  function escapeHtml(str) {
    return String(str ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function fmtNum(val, minDec = 0, maxDec = minDec) {
    return Number(val).toLocaleString(state.lang === "es" ? "es-ES" : "en-US", {
      minimumFractionDigits: minDec,
      maximumFractionDigits: maxDec,
      useGrouping: "always",
    });
  }

  function statusBadge(status) {
    const cls =
      status === "operational" ? "badge-green" :
      status === "degraded" || status === "maintenance" ? "badge-amber" :
      status === "major_outage" ? "badge-red" : "badge-muted";
    return `<span class="badge ${cls}">${escapeHtml(t("status_" + (status || "unknown")))}</span>`;
  }

  function impactBadge(impact) {
    const cls =
      impact === "critical" || impact === "major" ? "badge-red" :
      impact === "minor" ? "badge-amber" : "badge-muted";
    const key = ["critical", "major", "minor", "maintenance"].includes(impact) ? "imp_" + impact : "imp_minor";
    return `<span class="badge ${cls}">${escapeHtml(t(key))}</span>`;
  }

  function applyStaticI18n() {
    document.documentElement.lang = state.lang;
    document.querySelectorAll("[data-i18n]").forEach((el) => {
      el.textContent = t(el.dataset.i18n);
    });
    document.querySelectorAll("[data-i18n-placeholder]").forEach((el) => {
      el.setAttribute("placeholder", t(el.dataset.i18nPlaceholder));
    });
    const theme = document.documentElement.getAttribute("data-theme") || "dark";
    const btn = document.getElementById("theme-toggle");
    const label = theme === "dark" ? t("light_mode") : t("dark_mode");
    btn.textContent = theme === "dark" ? "☀" : "☾";
    btn.setAttribute("aria-label", label);
    btn.setAttribute("title", label);
    document.getElementById("lang-en").classList.toggle("active", state.lang === "en");
    document.getElementById("lang-es").classList.toggle("active", state.lang === "es");
  }

  function initTheme() {
    const saved = safeStorageGet("ai-radar-suite-theme") || safeStorageGet("asr-theme") || "dark";
    document.documentElement.setAttribute("data-theme", saved);
    const btn = document.getElementById("theme-toggle");
    btn.addEventListener("click", () => {
      const next = document.documentElement.getAttribute("data-theme") === "dark" ? "light" : "dark";
      document.documentElement.setAttribute("data-theme", next);
      safeStorageSet("ai-radar-suite-theme", next);
      safeStorageSet("asr-theme", next);
      const label = next === "dark" ? t("light_mode") : t("dark_mode");
      btn.textContent = next === "dark" ? "☀" : "☾";
      btn.setAttribute("aria-label", label);
      btn.setAttribute("title", label);
    });
  }

  function initLang() {
    state.lang = safeStorageGet("ai-radar-suite-lang") || safeStorageGet("asr-lang") || "en";
    applyStaticI18n();
    document.querySelectorAll(".lang-seg-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        const nextLang = btn.dataset.lang;
        if (!nextLang || nextLang === state.lang) return;
        state.lang = nextLang;
        safeStorageSet("ai-radar-suite-lang", state.lang);
        safeStorageSet("asr-lang", state.lang);
        applyStaticI18n();
        if (state.latest) {
          renderKPIs();
          renderProviders();
          renderPlanner();
          renderChangelog();
          renderCharts();
          updateWatchlistBtn();
          updateFiltersToggleBtn();
          renderTable();
        }
      });
    });
  }

  async function loadData() {
    if (window.__AI_STATUS_BOOTSTRAP__) {
      const b = window.__AI_STATUS_BOOTSTRAP__;
      state.latest = b.latest;
      state.changelog = b.changelog || [];
      state.history = b.history || [];
      return;
    }
    const [latest, changelog, history] = await Promise.all([
      fetch("./data/latest.json").then((r) => {
        if (!r.ok) throw new Error(`HTTP ${r.status}`);
        return r.json();
      }),
      fetch("./data/changelog.json").then((r) => (r.ok ? r.json() : [])).catch(() => []),
      fetch("./data/history.json").then((r) => (r.ok ? r.json() : [])).catch(() => []),
    ]);
    state.latest = latest;
    state.changelog = changelog;
    state.history = history;
  }

  function renderKPIs() {
    const s = state.latest.summary;
    const statusText = document.querySelector("#last-updated-badge .status-text");
    if (statusText) statusText.textContent = `${t("updated")} ${s.updated_at.slice(0, 16).replace("T", " ")} UTC`;

    document.getElementById("kpi-operational").textContent = fmtNum(s.operational_count, 0);
    document.getElementById("kpi-degraded").textContent = fmtNum(s.degraded_count, 0);
    document.getElementById("kpi-outage").textContent = fmtNum(s.outage_count, 0);
    document.getElementById("kpi-incidents-30d").textContent = fmtNum(s.incidents_30d_total, 0);
    document.getElementById("kpi-avg-uptime").textContent = fmtNum(s.avg_uptime_30d_pct, 2) + "%";
  }

  function updateWatchlistBtn() {
    const btn = document.getElementById("btn-watchlist-filter");
    if (!btn) return;
    btn.classList.toggle("btn-watch-active", state.onlyWatchlist);
    btn.textContent = `★ ${t("btn_my_providers")} (${state.watchlist.size})`;
  }
  function updateFiltersToggleBtn() {
    const btn = document.getElementById("btn-toggle-filters");
    const panel = document.getElementById("filters-secondary");
    if (!btn || !panel) return;
    const cnt = state.providerFilter ? 1 : 0;
    panel.classList.toggle("open", state.filtersOpen);
    btn.setAttribute("aria-expanded", String(state.filtersOpen));
    btn.textContent = `${t("btn_filters")}${cnt > 0 ? ` (${cnt})` : ""} ${state.filtersOpen ? "▴" : "▾"}`;
  }
  function syncDrawerStarBtn() {
    const btn = document.getElementById("drawer-star-btn");
    if (!btn || !state.modalSlug) return;
    const on = state.watchlist.has(state.modalSlug);
    btn.classList.toggle("btn-watch-active", on);
    btn.textContent = on ? t("watch_saved") : t("watch_add");
  }
  function toggleWatchlist(slug) {
    if (!slug) return;
    if (state.watchlist.has(slug)) state.watchlist.delete(slug);
    else state.watchlist.add(slug);
    if (state.watchlist.size === 0) state.onlyWatchlist = false;
    safeStorageSet(WATCHLIST_KEY, JSON.stringify(Array.from(state.watchlist)));
    updateWatchlistBtn();
    syncDrawerStarBtn();
    renderProviders();
  }
  async function copyTextResilient(text) {
    if (navigator.clipboard && navigator.clipboard.writeText) {
      try { await Promise.race([navigator.clipboard.writeText(text), new Promise((_, rej) => setTimeout(() => rej(new Error("timeout")), 1200))]); return true; } catch (_) {}
    }
    try { const ta = document.createElement("textarea"); ta.value = text; ta.setAttribute("readonly", ""); ta.style.cssText = "position:fixed;top:-9999px;opacity:0;"; document.body.appendChild(ta); ta.focus(); ta.select(); const ok = document.execCommand("copy"); ta.remove(); return Boolean(ok); } catch (_) { return false; }
  }
  function buildReliabilityBriefMarkdown() {
    const list = (state.latest?.providers || []).filter((p) => state.watchlist.has(p.slug) || Boolean((state.notes[p.slug] || "").trim()));
    const dateStr = (state.latest?.summary?.updated_at || new Date().toISOString()).slice(0, 10);
    if (!list.length) return `# AI Cloud Status Radar — Reliability Brief (${dateStr})\n\nNo watched providers or runbook notes yet.\n`;
    const lines = [`# AI Cloud Status Radar — Reliability Brief (${dateStr})`, "", `- Watched / noted providers: **${list.length}**`, ""];
    for (const p of list) {
      const note = (state.notes[p.slug] || "").trim();
      lines.push(`## ${state.watchlist.has(p.slug) ? "★ " : ""}${p.name} — ${t("status_" + (p.status || "unknown"))}`);
      lines.push(`- **30d Uptime:** ${fmtNum(p.uptime_30d_pct, 3)}% · **Downtime (30d):** ${fmtNum(p.downtime_minutes_30d, 0)}m · **Incidents (30d):** ${fmtNum(p.incidents_30d, 0)}`);
      lines.push(`- **Official Status:** ${p.status_page_url}`);
      if (note) lines.push(`- **Runbook Note:** ${note}`);
      lines.push("");
    }
    return lines.join("\n");
  }
  function stepDrawer(delta) {
    const list = state.visibleProviders.length ? state.visibleProviders : (state.latest?.providers || []);
    if (!state.modalSlug || !list.length) return;
    const idx = list.findIndex((p) => p.slug === state.modalSlug);
    const nextIdx = idx + delta;
    if (idx >= 0 && nextIdx >= 0 && nextIdx < list.length) openProviderModal(list[nextIdx].slug);
  }
  function renderProviders() {
    const grid = document.getElementById("providers-grid");
    const list = state.latest.providers.filter((p) => {
      if (state.onlyWatchlist && !state.watchlist.has(p.slug)) return false;
      return state.category === "all" || p.category === state.category;
    });
    state.visibleProviders = list;
    updateWatchlistBtn();
    if (!list.length) {
      grid.innerHTML = `<p class="section-desc" style="grid-column:1/-1;">${escapeHtml(state.lang === "es" ? "No hay proveedores en seguimiento todavía." : "No watched providers match this filter yet.")}</p>`;
      return;
    }
    grid.innerHTML = list
      .map((p) => `
        <div role="button" tabindex="0" class="prov-card status-${escapeHtml(p.status)}" data-slug="${escapeHtml(p.slug)}">
          <div class="prov-card-head">
            <span class="prov-head-left">
              <button type="button" class="row-star-btn${state.watchlist.has(p.slug) ? " is-starred" : ""}" data-star-slug="${escapeHtml(p.slug)}" aria-label="Toggle watch provider">${state.watchlist.has(p.slug) ? "★" : "☆"}</button>
              <strong>${escapeHtml(p.name)}</strong>${(state.notes[p.slug] || "").trim() ? '<span class="row-note-dot" title="Has runbook note">✎</span>' : ""}
            </span>
            ${statusBadge(p.status)}
          </div>
          <p class="prov-desc truncate" title="${escapeHtml(p.status_description)}">${escapeHtml(p.status_description)}</p>
          <div class="prov-metrics mono">
            <span>${escapeHtml(t("uptime_30d"))}: <strong>${fmtNum(p.uptime_30d_pct, 2)}%</strong></span>
            <span>${escapeHtml(t("incidents_30d"))}: <strong>${fmtNum(p.incidents_30d, 0)}</strong></span>
          </div>
        </div>
      `)
      .join("");
  }

  function populateDropdowns() {
    const providers = state.latest.providers;
    const incProvSel = document.getElementById("provider-filter");
    const primSel = document.getElementById("planner-primary");
    const fallSel = document.getElementById("planner-fallback");

    for (const p of providers) {
      const opt1 = document.createElement("option");
      opt1.value = p.slug;
      opt1.textContent = p.name;
      incProvSel.appendChild(opt1);

      const opt2 = opt1.cloneNode(true);
      const opt3 = opt1.cloneNode(true);
      primSel.appendChild(opt2);
      fallSel.appendChild(opt3);
    }

    if (providers.some((p) => p.slug === state.primarySlug)) primSel.value = state.primarySlug;
    if (providers.some((p) => p.slug === state.fallbackSlug)) fallSel.value = state.fallbackSlug;
  }

  function renderPlanner() {
    if (!PLANNER.evaluateRedundancy) return;
    const p1 = state.latest.providers.find((p) => p.slug === state.primarySlug) || state.latest.providers[0];
    const p2 = state.latest.providers.find((p) => p.slug === state.fallbackSlug) || state.latest.providers[1] || p1;
    const res = PLANNER.evaluateRedundancy(p1, p2);
    state.lastPlan = { p1, p2, res };
    if (!res) return;

    document.getElementById("planner-combined").textContent = fmtNum(res.combinedPct, 3) + "%";
    document.getElementById("planner-overlap").textContent = fmtNum(res.overlapDays, 0);
    document.getElementById("planner-downtime").textContent = `${fmtNum(res.primaryDownMin, 0)}m / ${fmtNum(res.fallbackDownMin, 0)}m`;

    const recEl = document.getElementById("planner-rec");
    if (res.same) recEl.textContent = t("planner_rec_same");
    else if (res.overlapDays <= 2) recEl.textContent = t("planner_rec_good", { overlap: fmtNum(res.overlapDays, 0) });
    else recEl.textContent = t("planner_rec_warn", { overlap: fmtNum(res.overlapDays, 0) });
  }

  function renderTable() {
    const tbody = document.getElementById("incidents-tbody");
    const q = state.search.trim().toLowerCase();
    const rows = state.latest.incidents.filter((inc) => {
      if (q) {
        const hay = `${inc.title} ${inc.provider} ${(inc.affected_components || []).join(" ")}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      if (state.providerFilter && inc.provider_slug !== state.providerFilter) return false;
      if (state.impactFilter !== "all" && inc.impact !== state.impactFilter) return false;
      return true;
    });

    rows.sort((a, b) => {
      const dir = state.sortDir === "asc" ? 1 : -1;
      const va = a[state.sortKey];
      const vb = b[state.sortKey];
      if (typeof va === "string") return va.localeCompare(vb) * dir;
      return ((va || 0) - (vb || 0)) * dir;
    });

    document.getElementById("results-count").textContent = t("incidents_count", { n: fmtNum(rows.length, 0) });
    updateFiltersToggleBtn();
    const hasFilters = Boolean(q || state.providerFilter || state.impactFilter !== "all");
    document.getElementById("clear-filters-btn").hidden = !hasFilters;

    if (!rows.length) {
      tbody.innerHTML = `
        <tr class="empty-row">
          <td colspan="7" class="empty-state-cell">
            <p>${escapeHtml(t("empty_table_msg"))}</p>
            <button type="button" class="btn btn-secondary btn-sm empty-clear-btn">${escapeHtml(t("clear_filters"))}</button>
          </td>
        </tr>
      `;
      return;
    }

    tbody.innerHTML = rows
      .slice(0, 250)
      .map((inc) => `
        <tr data-slug="${escapeHtml(inc.provider_slug)}" tabindex="0">
          <td>${escapeHtml(inc.provider)}</td>
          <td class="truncate" title="${escapeHtml(inc.title)}">${escapeHtml(inc.title)}</td>
          <td>${impactBadge(inc.impact)}</td>
          <td><span class="badge badge-muted">${escapeHtml(inc.status)}</span></td>
          <td class="mono">${escapeHtml(inc.created_at.slice(0, 16).replace("T", " "))}</td>
          <td class="num">${fmtNum(inc.duration_minutes, 0)}m</td>
          <td><a href="${escapeHtml(inc.url)}" target="_blank" rel="noopener noreferrer" class="btn btn-ghost btn-xs" onclick="event.stopPropagation()">↗</a></td>
        </tr>
      `)
      .join("");
  }

  function renderChangelog() {
    const list = document.getElementById("changelog-list");
    const badge = document.getElementById("changelog-summary-badge");
    if (!state.changelog.length) {
      badge.textContent = t("changelog_none");
      list.innerHTML = `<p class="section-desc">${escapeHtml(t("changelog_empty"))}</p>`;
      return;
    }
    const latestDiff = state.changelog[0];
    const st = latestDiff.stats || {};
    badge.textContent = latestDiff.is_baseline
      ? t("changelog_baseline", { date: latestDiff.date })
      : t("changelog_events", { n: (st.status_changes_count || 0) + (st.new_incidents_count || 0) + (st.resolved_incidents_count || 0), date: latestDiff.date });

    list.innerHTML = state.changelog
      .slice(0, 14)
      .map((entry) => {
        const items = [];
        if (entry.is_baseline) {
          items.push(`<li>${escapeHtml(t("changelog_baseline_item"))}</li>`);
        } else {
          for (const s of entry.status_changes || []) {
            items.push(`<li><strong>${escapeHtml(t("cl_status_change"))}:</strong> ${escapeHtml(s.provider)} (${escapeHtml(s.old_status)} → ${escapeHtml(s.new_status)})</li>`);
          }
          for (const n of entry.new_incidents || []) {
            items.push(`<li><strong>${escapeHtml(t("cl_new_inc"))}:</strong> ${escapeHtml(n.provider)} — ${escapeHtml(n.title)}</li>`);
          }
          for (const r of entry.resolved_incidents || []) {
            items.push(`<li><strong>${escapeHtml(t("cl_resolved"))}:</strong> ${escapeHtml(r.provider)} — ${escapeHtml(r.title)}</li>`);
          }
          if (!items.length) items.push(`<li>${escapeHtml(t("changelog_no_changes"))}</li>`);
        }
        return `
          <div class="changelog-day">
            <div class="changelog-day-head"><strong>${escapeHtml(entry.date)}</strong><span class="badge badge-muted">${entry.is_baseline ? "Baseline" : items.length}</span></div>
            <ul class="changelog-items">${items.join("")}</ul>
          </div>
        `;
      })
      .join("");
  }

  function renderCharts() {
    const deps = { t, fmtNum, escapeHtml };
    if (CHARTS.renderActivityChart) CHARTS.renderActivityChart(state.latest.daily_counts_30d, deps);
    if (CHARTS.renderUptimeChart) CHARTS.renderUptimeChart(state.latest.providers, deps);
  }

  function openProviderModal(slug) {
    const p = state.latest.providers.find((x) => x.slug === slug);
    if (!p) return;
    lastFocusedBeforeModal = document.activeElement;
    state.modalSlug = slug;
    document.getElementById("modal-provider").textContent = t("cat_" + p.category);
    document.getElementById("modal-title").textContent = p.name;
    document.getElementById("modal-official-link").href = p.status_page_url;

    const items = [
      [t("modal_status"), t("status_" + p.status)],
      [t("modal_uptime"), fmtNum(p.uptime_30d_pct, 3) + "%"],
      [t("modal_downtime"), fmtNum(p.downtime_minutes_30d, 0) + " min"],
      [t("modal_inc_30d"), fmtNum(p.incidents_30d, 0)],
      [t("modal_major_30d"), fmtNum(p.major_incidents_30d, 0)],
      [t("modal_components"), fmtNum(p.components_total, 0)],
    ];
    document.getElementById("modal-body").innerHTML = items
      .map(([lbl, val]) => `<div class="detail-item"><span>${escapeHtml(lbl)}</span><strong>${escapeHtml(val)}</strong></div>`)
      .join("");

    const provIncs = state.latest.incidents.filter((i) => i.provider_slug === p.slug).slice(0, 6);
    const incHtml = provIncs.length
      ? `<ul class="changelog-items">${provIncs.map((i) => `<li><strong>${escapeHtml(i.created_at.slice(0, 10))}:</strong> ${escapeHtml(i.title)} (${escapeHtml(i.status)})</li>`).join("")}</ul>`
      : `<p class="audit-meta">${escapeHtml(t("modal_no_inc"))}</p>`;

    document.getElementById("modal-audit").innerHTML = `
      <div class="audit-section">
        <h3>${escapeHtml(t("modal_recent_inc"))}</h3>
        ${incHtml}
      </div>
    `;

    const list = state.visibleProviders.length ? state.visibleProviders : state.latest.providers;
    const pos = list.findIndex((x) => x.slug === slug);
    const posEl = document.getElementById("drawer-pos");
    if (posEl) posEl.textContent = pos >= 0 ? `${pos + 1} / ${list.length}` : "—";
    const pBtn = document.getElementById("drawer-prev"), nBtn = document.getElementById("drawer-next");
    if (pBtn) pBtn.disabled = pos <= 0;
    if (nBtn) nBtn.disabled = pos < 0 || pos >= list.length - 1;
    syncDrawerStarBtn();
    const nEl = document.getElementById("drawer-note");
    if (nEl) nEl.value = state.notes[slug] || "";
    document.getElementById("provider-modal").hidden = false;
    document.getElementById("modal-close")?.focus();
  }

  function closeProviderModal() {
    const modal = document.getElementById("provider-modal");
    if (!modal || modal.hidden) return;
    modal.hidden = true;
    if (lastFocusedBeforeModal && typeof lastFocusedBeforeModal.focus === "function") lastFocusedBeforeModal.focus();
    lastFocusedBeforeModal = null;
  }

  function buildShareUrl() {
    const url = new URL(window.location.href);
    url.search = "";
    url.searchParams.set("primary", state.primarySlug);
    url.searchParams.set("fallback", state.fallbackSlug);
    url.searchParams.set("lang", state.lang);
    return url.toString();
  }

  function applyUrlParams() {
    const params = new URLSearchParams(window.location.search);
    if (!params.toString()) return false;
    const langParam = params.get("lang");
    if (langParam === "en" || langParam === "es") {
      state.lang = langParam;
      applyStaticI18n();
    }
    if (params.has("primary")) state.primarySlug = params.get("primary");
    if (params.has("fallback")) state.fallbackSlug = params.get("fallback");
    return Boolean(params.get("primary") || params.get("fallback"));
  }

  function bindEvents() {
    document.querySelectorAll(".cat-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        state.category = btn.dataset.cat;
        document.querySelectorAll(".cat-btn").forEach((b) => b.classList.toggle("active", b === btn));
        renderProviders();
      });
    });

    document.getElementById("providers-grid").addEventListener("click", (e) => {
      const starBtn = e.target.closest(".row-star-btn");
      if (starBtn) { e.stopPropagation(); toggleWatchlist(starBtn.dataset.starSlug); return; }
      const card = e.target.closest(".prov-card[data-slug]");
      if (card) openProviderModal(card.dataset.slug);
    });
    document.getElementById("providers-grid").addEventListener("keydown", (e) => {
      if (e.key !== "Enter" && e.key !== " ") return;
      if (e.target.closest(".row-star-btn")) return;
      const card = e.target.closest(".prov-card[data-slug]");
      if (card) { e.preventDefault(); openProviderModal(card.dataset.slug); }
    });

    document.getElementById("planner-primary").addEventListener("change", (e) => {
      state.primarySlug = e.target.value;
      renderPlanner();
    });
    document.getElementById("planner-fallback").addEventListener("change", (e) => {
      state.fallbackSlug = e.target.value;
      renderPlanner();
    });
    document.getElementById("planner-copy-btn").addEventListener("click", async () => {
      if (!state.lastPlan || !PLANNER.buildMarkdownSummary) return;
      try {
        await navigator.clipboard.writeText(PLANNER.buildMarkdownSummary(state.lastPlan.p1, state.lastPlan.p2, state.lastPlan.res));
        const btn = document.getElementById("planner-copy-btn");
        btn.textContent = t("planner_copied");
        setTimeout(() => { btn.textContent = t("planner_copy_md"); }, 1600);
      } catch (_) {}
    });
    document.getElementById("planner-share-btn").addEventListener("click", async () => {
      const url = buildShareUrl();
      try { window.history.replaceState(null, "", url); } catch (_) {}
      let copied = false;
      try {
        if (navigator.clipboard?.writeText) { await navigator.clipboard.writeText(url); copied = true; }
      } catch (_) {}
      const btn = document.getElementById("planner-share-btn");
      btn.textContent = copied ? t("planner_share_copied") : t("planner_share_updated");
      setTimeout(() => { btn.textContent = t("planner_share"); }, 1800);
    });

    document.getElementById("search-input").addEventListener("input", (e) => { state.search = e.target.value; renderTable(); });
    document.getElementById("provider-filter").addEventListener("change", (e) => { state.providerFilter = e.target.value; renderTable(); });
    document.querySelectorAll(".imp-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        state.impactFilter = btn.dataset.impact;
        document.querySelectorAll(".imp-btn").forEach((b) => b.classList.toggle("active", b === btn));
        renderTable();
      });
    });

    const resetFilters = () => {
      state.search = "";
      state.providerFilter = "";
      state.impactFilter = "all";
      document.getElementById("search-input").value = "";
      document.getElementById("provider-filter").value = "";
      document.querySelectorAll(".imp-btn").forEach((b) => b.classList.toggle("active", b.dataset.impact === "all"));
      renderTable();
    };
    document.getElementById("clear-filters-btn").addEventListener("click", resetFilters);

    document.querySelectorAll("th.sortable").forEach((th) => {
      th.addEventListener("click", () => {
        const key = th.dataset.sort;
        if (state.sortKey === key) state.sortDir = state.sortDir === "asc" ? "desc" : "asc";
        else { state.sortKey = key; state.sortDir = "asc"; }
        document.querySelectorAll("th.sortable").forEach((el) => {
          el.classList.remove("sort-asc", "sort-desc");
          if (el.dataset.sort === state.sortKey) el.classList.add(state.sortDir === "asc" ? "sort-asc" : "sort-desc");
        });
        renderTable();
      });
    });

    document.getElementById("incidents-tbody").addEventListener("click", (e) => {
      if (e.target.closest(".empty-clear-btn")) { resetFilters(); return; }
      const tr = e.target.closest("tr[data-slug]");
      if (tr) openProviderModal(tr.dataset.slug);
    });
    document.getElementById("incidents-tbody").addEventListener("keydown", (e) => {
      if (e.key !== "Enter" && e.key !== " ") return;
      const tr = e.target.closest("tr[data-slug]");
      if (!tr) return;
      if (e.key === " ") e.preventDefault();
      openProviderModal(tr.dataset.slug);
    });

    document.getElementById("changelog-toggle").addEventListener("click", (ev) => {
      const btn = ev.currentTarget;
      const expanded = btn.getAttribute("aria-expanded") === "true";
      btn.setAttribute("aria-expanded", String(!expanded));
      document.getElementById("changelog-body").hidden = expanded;
    });

    document.addEventListener("click", (e) => {
      const dd = document.getElementById("data-dropdown");
      if (dd && dd.open && !dd.contains(e.target)) dd.open = false;
    });

    const modal = document.getElementById("provider-modal");
    document.getElementById("modal-close").addEventListener("click", closeProviderModal);
    modal.addEventListener("click", (e) => { if (e.target === modal) closeProviderModal(); });
    document.addEventListener("keydown", (e) => { if (e.key === "Escape" && !modal.hidden) closeProviderModal(); });

    // v3 My Providers watchlist, collapsible incident filters, drawer stepping, notes, scroll & keys
    document.getElementById("btn-toggle-filters").addEventListener("click", () => { state.filtersOpen = !state.filtersOpen; updateFiltersToggleBtn(); });
    document.getElementById("btn-watchlist-filter").addEventListener("click", () => { state.onlyWatchlist = !state.onlyWatchlist; renderProviders(); });
    document.getElementById("drawer-star-btn").addEventListener("click", () => { if (state.modalSlug) toggleWatchlist(state.modalSlug); });
    document.getElementById("drawer-prev").addEventListener("click", () => stepDrawer(-1));
    document.getElementById("drawer-next").addEventListener("click", () => stepDrawer(1));
    document.getElementById("drawer-note").addEventListener("input", (e) => {
      if (!state.modalSlug) return;
      const v = String(e.target.value || "").trim();
      if (v) state.notes[state.modalSlug] = v;
      else delete state.notes[state.modalSlug];
      safeStorageSet(NOTES_KEY, JSON.stringify(state.notes));
      renderProviders();
    });
    const wlModal = document.getElementById("modal-watchlist-export");
    const wlArea = document.getElementById("wl-export-textarea");
    const wlFb = document.getElementById("wl-export-feedback");
    const closeWl = () => { wlModal.hidden = true; };
    document.getElementById("btn-export-watchlist").addEventListener("click", () => { wlArea.value = buildReliabilityBriefMarkdown(); wlFb.hidden = true; wlModal.hidden = false; });
    document.getElementById("wl-export-close").addEventListener("click", closeWl);
    document.getElementById("wl-export-close-2").addEventListener("click", closeWl);
    wlModal.addEventListener("click", (e) => { if (e.target === wlModal) closeWl(); });
    document.getElementById("wl-export-copy").addEventListener("click", async () => { wlFb.textContent = (await copyTextResilient(wlArea.value)) ? t("copied") : "Ctrl/Cmd+C"; wlFb.hidden = false; });
    document.getElementById("wl-export-download").addEventListener("click", () => {
      const blob = new Blob([wlArea.value], { type: "text/markdown;charset=utf-8" });
      const u = URL.createObjectURL(blob); const el = document.createElement("a");
      el.href = u; el.download = `ai-status-reliability-brief-${(state.latest?.summary?.updated_at || "radar").slice(0, 10)}.md`;
      document.body.appendChild(el); el.click(); el.remove(); setTimeout(() => URL.revokeObjectURL(u), 1000);
    });
    window.addEventListener("scroll", () => {
      const max = Math.max(1, document.documentElement.scrollHeight - document.documentElement.clientHeight);
      document.getElementById("read-progress-fill").style.width = `${Math.min(100, Math.max(0, (window.scrollY / max) * 100)).toFixed(1)}%`;
      document.getElementById("btn-back-to-top").hidden = window.scrollY < 480;
    }, { passive: true });
    document.getElementById("btn-back-to-top").addEventListener("click", () => window.scrollTo({ top: 0, behavior: "smooth" }));
    document.addEventListener("keydown", (e) => {
      const tag = document.activeElement ? document.activeElement.tagName : "";
      const typing = tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT";
      if (e.key === "Escape") { closeWl(); return; }
      if (typing || e.ctrlKey || e.metaKey || e.altKey) return;
      if (!modal.hidden && (e.key === "ArrowLeft" || e.key === "ArrowRight")) { e.preventDefault(); stepDrawer(e.key === "ArrowRight" ? 1 : -1); }
      else if (e.key === "/") { e.preventDefault(); document.getElementById("search-input").focus(); }
      else if (e.key === "?") { e.preventDefault(); document.getElementById("guide-open-btn")?.click(); }
    });
  }

  function initBriefing(skipAutoOpen = false) {
    const modal = document.getElementById("briefing-modal");
    const dontShow = document.getElementById("briefing-dont-show");
    const openBtn = document.getElementById("guide-open-btn");
    const closeBtn = document.getElementById("briefing-close");
    const startBtn = document.getElementById("briefing-start");
    if (!modal || !dontShow) return;

    const persistPref = () => {
      if (dontShow.checked) safeStorageSet("asr-hide-briefing", "1");
      else safeStorageRemove("asr-hide-briefing");
    };
    const openBriefing = () => {
      lastFocusedBeforeBriefing = document.activeElement;
      dontShow.checked = safeStorageGet("asr-hide-briefing") === "1";
      modal.hidden = false;
      closeBtn?.focus();
    };
    const closeBriefing = () => {
      persistPref();
      modal.hidden = true;
      if (lastFocusedBeforeBriefing && typeof lastFocusedBeforeBriefing.focus === "function") lastFocusedBeforeBriefing.focus();
      lastFocusedBeforeBriefing = null;
    };

    dontShow.addEventListener("change", persistPref);
    openBtn?.addEventListener("click", openBriefing);
    closeBtn?.addEventListener("click", closeBriefing);
    startBtn?.addEventListener("click", closeBriefing);
    modal.addEventListener("click", (e) => { if (e.target === modal) closeBriefing(); });
    document.addEventListener("keydown", (e) => { if (e.key === "Escape" && !modal.hidden) closeBriefing(); });

    if (!skipAutoOpen && safeStorageGet("asr-hide-briefing") !== "1") openBriefing();
  }

  async function boot() {
    initTheme();
    initLang();
    await loadData();
    const hasUrlState = applyUrlParams();
    populateDropdowns();
    initBriefing(hasUrlState);
    renderKPIs();
    renderProviders();
    renderPlanner();
    renderChangelog();
    renderCharts();
    bindEvents();
    renderTable();
  }

  boot().catch((err) => {
    console.error("Failed to initialize AI Cloud Status Radar:", err);
  });
})();
