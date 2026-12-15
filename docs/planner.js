(function () {
  "use strict";

  function evaluateRedundancy(primary, fallback) {
    if (!primary || !fallback) return null;
    const same = primary.slug === fallback.slug;
    const u1 = Math.max(0, Math.min(1, (primary.uptime_30d_pct || 0) / 100));
    const u2 = Math.max(0, Math.min(1, (fallback.uptime_30d_pct || 0) / 100));
    const combinedPct = same ? primary.uptime_30d_pct : (1 - (1 - u1) * (1 - u2)) * 100;

    const set1 = new Set(primary.incident_days_30d || []);
    const set2 = new Set(fallback.incident_days_30d || []);
    let overlapDays = 0;
    for (const d of set1) {
      if (set2.has(d)) overlapDays += 1;
    }

    return {
      same,
      combinedPct: Math.min(100, Number(combinedPct.toFixed(4))),
      overlapDays,
      primaryDownMin: primary.downtime_minutes_30d || 0,
      fallbackDownMin: fallback.downtime_minutes_30d || 0,
    };
  }

  function buildMarkdownSummary(primary, fallback, result) {
    return [
      "# AI Cloud Status Radar — Redundancy Plan",
      "",
      `- **Primary:** ${primary.name} (${primary.uptime_30d_pct}% est. 30d uptime, ${primary.downtime_minutes_30d}m downtime)`,
      `- **Fallback:** ${fallback.name} (${fallback.uptime_30d_pct}% est. 30d uptime, ${fallback.downtime_minutes_30d}m downtime)`,
      `- **Combined Est. Availability:** **${result.combinedPct.toFixed(4)}%**`,
      `- **Simultaneous Incident Days (30d):** ${result.overlapDays}`,
    ].join("\n");
  }

  window.ASR_PLANNER = { evaluateRedundancy, buildMarkdownSummary };
})();
