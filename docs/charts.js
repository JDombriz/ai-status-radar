(function () {
  "use strict";

  function positionTooltip(tooltip, ev) {
    const pad = 12;
    const vw = window.innerWidth || document.documentElement.clientWidth || 1280;
    const vh = window.innerHeight || document.documentElement.clientHeight || 800;
    const tw = tooltip.offsetWidth || 210;
    const th = tooltip.offsetHeight || 80;
    tooltip.style.left = Math.min(Math.max(pad, ev.clientX + 12), Math.max(pad, vw - tw - pad)) + "px";
    tooltip.style.top = Math.min(Math.max(pad, ev.clientY + 12), Math.max(pad, vh - th - pad)) + "px";
  }

  function renderActivityChart(dailyCounts, deps) {
    const { t, fmtNum, escapeHtml } = deps;
    const wrap = document.getElementById("activity-chart-wrap");
    if (!wrap) return;
    if (!dailyCounts || !dailyCounts.length) {
      wrap.innerHTML = `<p class="section-desc">${escapeHtml(t("empty_table_msg"))}</p>`;
      return;
    }

    const maxTotal = Math.max(...dailyCounts.map((d) => d.total || 0), 1);
    const W = 640;
    const H = 250;
    const pad = { top: 20, right: 16, bottom: 34, left: 32 };
    const plotW = W - pad.left - pad.right;
    const plotH = H - pad.top - pad.bottom;
    const step = plotW / dailyCounts.length;
    const barW = Math.max(6, step * 0.68);

    const bars = dailyCounts
      .map((d, i) => {
        const x = pad.left + i * step + (step - barW) / 2;
        const cmH = ((d.critical_major || 0) / maxTotal) * plotH;
        const minH = ((d.minor || 0) / maxTotal) * plotH;
        const othH = ((d.other || 0) / maxTotal) * plotH;
        const baseY = pad.top + plotH;

        let curY = baseY;
        const rects = [];
        if (cmH > 0) {
          curY -= cmH;
          rects.push(`<rect x="${x.toFixed(1)}" y="${curY.toFixed(1)}" width="${barW.toFixed(1)}" height="${cmH.toFixed(1)}" rx="2" fill="var(--red)" />`);
        }
        if (minH > 0) {
          curY -= minH;
          rects.push(`<rect x="${x.toFixed(1)}" y="${curY.toFixed(1)}" width="${barW.toFixed(1)}" height="${minH.toFixed(1)}" rx="2" fill="var(--amber)" />`);
        }
        if (othH > 0) {
          curY -= othH;
          rects.push(`<rect x="${x.toFixed(1)}" y="${curY.toFixed(1)}" width="${barW.toFixed(1)}" height="${othH.toFixed(1)}" rx="2" fill="var(--text-muted)" fill-opacity="0.5" />`);
        }
        const xLbl = i % 5 === 0 || i === dailyCounts.length - 1
          ? `<text x="${(x + barW / 2).toFixed(1)}" y="${H - 12}" fill="var(--text-muted)" font-size="9.5" text-anchor="middle">${escapeHtml(d.date.slice(5))}</text>`
          : "";

        return `
          <g class="act-bar" data-date="${escapeHtml(d.date)}" data-total="${d.total}" data-cm="${d.critical_major}" data-minor="${d.minor}">
            <rect x="${x.toFixed(1)}" y="${pad.top}" width="${barW.toFixed(1)}" height="${plotH}" fill="transparent" />
            ${rects.join("")}
            ${xLbl}
          </g>
        `;
      })
      .join("");

    wrap.innerHTML = `
      <div class="chart-legend" aria-hidden="true">
        <span class="chart-legend-item"><span class="legend-dot" style="background:var(--red)"></span>${escapeHtml(t("chart_crit_major"))}</span>
        <span class="chart-legend-item"><span class="legend-dot" style="background:var(--amber)"></span>${escapeHtml(t("chart_minor"))}</span>
      </div>
      <svg viewBox="0 0 ${W} ${H}" role="img" aria-label="30-day incident activity chart">
        <line x1="${pad.left}" y1="${pad.top + plotH}" x2="${W - pad.right}" y2="${pad.top + plotH}" stroke="var(--border)" />
        ${bars}
      </svg>
    `;

    const tooltip = document.getElementById("chart-tooltip");
    if (!tooltip) return;
    wrap.querySelectorAll(".act-bar").forEach((el) => {
      el.addEventListener("mouseenter", (ev) => {
        tooltip.innerHTML = `
          <strong>${escapeHtml(el.dataset.date)}</strong><br>
          Total: ${fmtNum(el.dataset.total, 0)}<br>
          ${escapeHtml(t("chart_crit_major"))}: ${fmtNum(el.dataset.cm, 0)} · ${escapeHtml(t("chart_minor"))}: ${fmtNum(el.dataset.minor, 0)}
        `;
        tooltip.hidden = false;
        positionTooltip(tooltip, ev);
      });
      el.addEventListener("mousemove", (ev) => positionTooltip(tooltip, ev));
      el.addEventListener("mouseleave", () => { tooltip.hidden = true; });
    });
  }

  function renderUptimeChart(providers, deps) {
    const { fmtNum, escapeHtml } = deps;
    const wrap = document.getElementById("uptime-chart-wrap");
    if (!wrap) return;

    const sorted = [...providers].sort((a, b) => a.uptime_30d_pct - b.uptime_30d_pct);
    const W = 440;
    const H = Math.max(250, sorted.length * 24 + 28);
    const pad = { top: 10, right: 54, bottom: 14, left: 132 };
    const plotW = W - pad.left - pad.right;
    const rowH = (H - pad.top - pad.bottom) / Math.max(sorted.length, 1);
    const barH = Math.min(16, rowH * 0.62);

    const bars = sorted
      .map((p, i) => {
        const y = pad.top + i * rowH + (rowH - barH) / 2;
        const w = Math.max(2, (p.uptime_30d_pct / 100) * plotW);
        const color = p.uptime_30d_pct >= 99 ? "var(--green)" : p.uptime_30d_pct >= 95 ? "var(--amber)" : "var(--red)";
        return `
          <text x="${pad.left - 8}" y="${(y + barH / 2).toFixed(1)}" fill="var(--text)" font-size="10.5" text-anchor="end" dominant-baseline="middle">${escapeHtml(p.name)}</text>
          <rect x="${pad.left}" y="${y.toFixed(1)}" width="${plotW.toFixed(1)}" height="${barH.toFixed(1)}" rx="4" fill="var(--surface-2)" />
          <rect x="${pad.left}" y="${y.toFixed(1)}" width="${w.toFixed(1)}" height="${barH.toFixed(1)}" rx="4" fill="${color}" fill-opacity="0.9" />
          <text x="${(pad.left + plotW + 6).toFixed(1)}" y="${(y + barH / 2).toFixed(1)}" fill="var(--text-muted)" font-size="10" dominant-baseline="middle">${fmtNum(p.uptime_30d_pct, 2)}%</text>
        `;
      })
      .join("");

    wrap.innerHTML = `
      <svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Estimated 30-day uptime by provider">
        ${bars}
      </svg>
    `;
  }

  window.ASR_CHARTS = { renderActivityChart, renderUptimeChart };
})();
