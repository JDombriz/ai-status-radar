"""Normalize Statuspage v2, GCP JSON, and RSS/Atom feeds into a unified status & uptime schema."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from typing import Any

MINUTES_30D = 30 * 24 * 60  # 43,200 minutes
AI_KEYWORDS = (
    "vertex", "gemini", "ai platform", "generative", "tpu", "gpu",
    "ml engine", "cloud run", "compute", "multiple products",
)


def parse_dt(value: Any) -> datetime | None:
    """Parse ISO-8601 or RFC-2822 timestamps into UTC-aware datetimes."""
    if not value:
        return None
    raw = str(value).strip()
    try:
        iso = raw[:-1] + "+00:00" if raw.endswith("Z") else raw
        dt = datetime.fromisoformat(iso)
        return dt.astimezone(timezone.utc) if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except ValueError:
        pass
    try:
        dt = parsedate_to_datetime(raw)
        return dt.astimezone(timezone.utc) if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except (TypeError, ValueError):
        return None


def _map_statuspage_indicator(indicator: str) -> str:
    ind = (indicator or "").strip().lower()
    if ind == "none":
        return "operational"
    if ind == "minor":
        return "degraded"
    if ind in ("major", "critical"):
        return "major_outage"
    if ind == "maintenance":
        return "maintenance"
    return "unknown"


def _normalize_impact(raw_impact: str, title: str = "") -> str:
    imp = (raw_impact or "").strip().lower()
    if imp in ("critical", "major", "minor", "maintenance", "none"):
        return imp
    low = title.lower()
    if any(k in low for k in ("outage", "critical", "unavailable", "down")):
        return "major"
    if any(k in low for k in ("degraded", "elevated", "latency", "partial", "issue", "error")):
        return "minor"
    if "maintenance" in low:
        return "maintenance"
    return "minor"


def _calc_duration_minutes(created: datetime, resolved: datetime | None, now_dt: datetime, impact: str) -> int:
    if impact in ("none", "maintenance"):
        return 0
    end_dt = resolved or now_dt
    mins = max(1, int((end_dt - created).total_seconds() // 60))
    # Cap single incident contribution to 24h to avoid stale unclosed tickets skewing 30d uptime
    return min(mins, 1440)


def _merge_intervals(intervals: list[tuple[datetime, datetime]]) -> list[tuple[datetime, datetime]]:
    if not intervals:
        return []
    ordered = sorted(intervals, key=lambda iv: iv[0])
    merged = [ordered[0]]
    for start, end in ordered[1:]:
        prev_start, prev_end = merged[-1]
        if start <= prev_end:
            merged[-1] = (prev_start, max(prev_end, end))
        else:
            merged.append((start, end))
    return merged


def _subtract_intervals(
    base: list[tuple[datetime, datetime]],
    exclude: list[tuple[datetime, datetime]],
) -> list[tuple[datetime, datetime]]:
    if not base or not exclude:
        return base
    result: list[tuple[datetime, datetime]] = []
    for b_start, b_end in base:
        segs = [(b_start, b_end)]
        for e_start, e_end in exclude:
            next_segs: list[tuple[datetime, datetime]] = []
            for s, e in segs:
                if e_end <= s or e_start >= e:
                    next_segs.append((s, e))
                else:
                    if s < e_start:
                        next_segs.append((s, e_start))
                    if e_end < e:
                        next_segs.append((e_end, e))
            segs = next_segs
            if not segs:
                break
        result.extend(segs)
    return result


def _intervals_minutes(intervals: list[tuple[datetime, datetime]]) -> float:
    return sum(max(0.0, (e - s).total_seconds() / 60.0) for s, e in intervals)


def normalize_status_data(
    fetched_results: list[dict[str, Any]],
    now: datetime | None = None,
) -> dict[str, Any]:
    """Normalize provider fetch results into ``latest.json`` structure."""
    now_dt = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    cutoff_30d = now_dt - timedelta(days=30)
    cutoff_90d = now_dt - timedelta(days=90)

    providers_out: list[dict[str, Any]] = []
    incidents_out: list[dict[str, Any]] = []

    for item in fetched_results:
        prov = item["provider"]
        slug = prov["slug"]
        name = prov["name"]
        category = prov["category"]
        adapter = prov["adapter"]
        fetch_ok = bool(item.get("fetch_ok"))
        fetch_error = item.get("fetch_error")
        status_page_url = prov.get("status_page_url") or ""

        cur_status = "unknown"
        status_desc = "Unavailable" if not fetch_ok else "Operational"
        components_total = 0
        components_degraded = 0
        prov_incidents: list[dict[str, Any]] = []

        if fetch_ok and adapter == "statuspage_v2":
            summary = item.get("summary") or {}
            status_obj = summary.get("status") or {}
            cur_status = _map_statuspage_indicator(str(status_obj.get("indicator") or "none"))
            status_desc = str(status_obj.get("description") or cur_status.title())

            comps = summary.get("components") or []
            real_comps = [c for c in comps if isinstance(c, dict) and not c.get("group")]
            components_total = len(real_comps)
            components_degraded = sum(
                1 for c in real_comps if str(c.get("status") or "operational") != "operational"
            )

            for inc in item.get("incidents") or []:
                created = parse_dt(inc.get("created_at") or inc.get("started_at"))
                if not created or created < cutoff_90d:
                    continue
                resolved = parse_dt(inc.get("resolved_at"))
                impact = _normalize_impact(str(inc.get("impact") or ""), str(inc.get("name") or ""))
                status = str(inc.get("status") or ("resolved" if resolved else "investigating")).lower()
                comp_names = [
                    str(c.get("name"))
                    for c in (inc.get("components") or [])
                    if isinstance(c, dict) and c.get("name")
                ]
                dur = _calc_duration_minutes(created, resolved, now_dt, impact)
                prov_incidents.append(
                    {
                        "id": f"{slug}::{inc.get('id') or created.isoformat()}",
                        "provider": name,
                        "provider_slug": slug,
                        "category": category,
                        "title": str(inc.get("name") or "Incident").strip(),
                        "impact": impact,
                        "status": status,
                        "created_at": created.strftime("%Y-%m-%dT%H:%M:%SZ"),
                        "resolved_at": resolved.strftime("%Y-%m-%dT%H:%M:%SZ") if resolved else None,
                        "duration_minutes": dur,
                        "url": str(inc.get("shortlink") or status_page_url),
                        "affected_components": comp_names[:6],
                    }
                )

        elif fetch_ok and adapter == "gcp_json":
            cur_status = "operational"
            status_desc = "All Services Operational"
            for inc in item.get("incidents") or []:
                created = parse_dt(inc.get("begin") or inc.get("created"))
                if not created or created < cutoff_90d:
                    continue
                service_name = str(inc.get("service_name") or "")
                desc = str(inc.get("external_desc") or "")
                hay = f"{service_name} {desc}".lower()
                if not any(kw in hay for kw in AI_KEYWORDS):
                    continue
                resolved = parse_dt(inc.get("end"))
                is_active = resolved is None
                sev = str(inc.get("severity") or "").lower()
                impact = "major" if sev in ("high", "critical") else "minor"
                if is_active and cur_status == "operational":
                    cur_status = "major_outage" if impact == "major" else "degraded"
                    status_desc = desc[:90] or "Active GCP Incident"
                dur = _calc_duration_minutes(created, resolved, now_dt, impact)
                uri = str(inc.get("uri") or "")
                inc_url = f"https://status.cloud.google.com/{uri.lstrip('/')}" if uri else status_page_url
                prov_incidents.append(
                    {
                        "id": f"{slug}::{inc.get('id') or created.isoformat()}",
                        "provider": name,
                        "provider_slug": slug,
                        "category": category,
                        "title": (desc or service_name or "GCP Incident").strip()[:160],
                        "impact": impact,
                        "status": "investigating" if is_active else "resolved",
                        "created_at": created.strftime("%Y-%m-%dT%H:%M:%SZ"),
                        "resolved_at": resolved.strftime("%Y-%m-%dT%H:%M:%SZ") if resolved else None,
                        "duration_minutes": dur,
                        "url": inc_url,
                        "affected_components": [service_name] if service_name else [],
                    }
                )

        elif fetch_ok and adapter == "rss_atom":
            cur_status = "operational"
            status_desc = "Operating Normally"
            for ent in item.get("entries") or []:
                created = parse_dt(ent.get("published"))
                if not created or created < cutoff_90d:
                    continue
                title = str(ent.get("title") or "Status Notice").strip()
                desc = str(ent.get("description") or "").strip()
                low = f"{title} {desc}".lower()
                is_resolved = any(k in low for k in ("resolved", "mitigated", "recovered", "operating normally"))
                impact = _normalize_impact("", title)
                # Consider RSS entry active only if recent (<12h) and not marked resolved
                is_active = (not is_resolved) and ((now_dt - created) <= timedelta(hours=12))
                if is_active and cur_status == "operational":
                    cur_status = "major_outage" if impact == "major" else "degraded"
                    status_desc = title[:90]
                dur = _calc_duration_minutes(created, created + timedelta(minutes=30) if not is_active else None, now_dt, impact)
                prov_incidents.append(
                    {
                        "id": f"{slug}::{ent.get('id') or created.isoformat()}",
                        "provider": name,
                        "provider_slug": slug,
                        "category": category,
                        "title": title[:160],
                        "impact": impact,
                        "status": "investigating" if is_active else "resolved",
                        "created_at": created.strftime("%Y-%m-%dT%H:%M:%SZ"),
                        "resolved_at": None if is_active else created.strftime("%Y-%m-%dT%H:%M:%SZ"),
                        "duration_minutes": dur,
                        "url": ent.get("link") or status_page_url,
                        "affected_components": [],
                    }
                )

        inc_30d = [i for i in prov_incidents if parse_dt(i["created_at"]) >= cutoff_30d]
        major_30d = [i for i in inc_30d if i["impact"] in ("major", "critical")]

        crit_raw: list[tuple[datetime, datetime]] = []
        major_raw: list[tuple[datetime, datetime]] = []
        minor_raw: list[tuple[datetime, datetime]] = []
        for inc_item in inc_30d:
            imp = inc_item["impact"]
            if imp in ("none", "maintenance"):
                continue
            c_dt = parse_dt(inc_item["created_at"])
            if not c_dt:
                continue
            r_dt = parse_dt(inc_item["resolved_at"]) or now_dt
            capped_end = min(r_dt, c_dt + timedelta(minutes=1440), now_dt)
            iv_start = max(c_dt, cutoff_30d)
            iv_end = max(iv_start + timedelta(minutes=1), capped_end)
            if imp == "critical":
                crit_raw.append((iv_start, iv_end))
            elif imp == "major":
                major_raw.append((iv_start, iv_end))
            else:
                minor_raw.append((iv_start, iv_end))

        crit_ivs = _merge_intervals(crit_raw)
        major_ivs = _subtract_intervals(_merge_intervals(major_raw), crit_ivs)
        higher_ivs = _merge_intervals(crit_ivs + major_ivs)
        minor_ivs = _subtract_intervals(_merge_intervals(minor_raw), higher_ivs)

        incident_minutes_30d = int(round(_intervals_minutes(_merge_intervals(crit_ivs + major_ivs + minor_ivs))))
        weighted_min_float = (
            1.0 * _intervals_minutes(crit_ivs)
            + 0.5 * _intervals_minutes(major_ivs)
            + 0.1 * _intervals_minutes(minor_ivs)
        )
        downtime_min = min(MINUTES_30D, int(round(weighted_min_float)))
        if weighted_min_float > 0 and downtime_min == 0:
            downtime_min = 1
        uptime_pct = round(max(0.0, 100.0 - (min(float(MINUTES_30D), weighted_min_float) / MINUTES_30D) * 100.0), 3)
        inc_days = sorted({i["created_at"][:10] for i in inc_30d})
        active_inc_count = sum(1 for i in prov_incidents if i["status"] != "resolved")
        telemetry_scope = "active_feed_only" if adapter == "rss_atom" else "full_30d"

        providers_out.append(
            {
                "name": name,
                "slug": slug,
                "category": category,
                "adapter": adapter,
                "telemetry_scope": telemetry_scope,
                "fetch_ok": fetch_ok,
                "fetch_error": fetch_error,
                "status": cur_status,
                "status_description": status_desc,
                "status_page_url": status_page_url,
                "components_total": components_total,
                "components_degraded": components_degraded,
                "active_incidents_count": active_inc_count,
                "incidents_30d": len(inc_30d),
                "major_incidents_30d": len(major_30d),
                "incident_minutes_30d": incident_minutes_30d,
                "downtime_minutes_30d": downtime_min,
                "uptime_30d_pct": uptime_pct,
                "incident_days_30d": inc_days,
            }
        )
        incidents_out.extend(prov_incidents)

    incidents_out.sort(key=lambda i: i["created_at"], reverse=True)

    # Build daily_counts_30d for chart
    day_buckets: dict[str, dict[str, Any]] = {}
    for offset in range(29, -1, -1):
        d_str = (now_dt - timedelta(days=offset)).strftime("%Y-%m-%d")
        day_buckets[d_str] = {"date": d_str, "critical_major": 0, "minor": 0, "other": 0, "total": 0}

    for inc in incidents_out:
        d_str = inc["created_at"][:10]
        if d_str not in day_buckets:
            continue
        if inc["impact"] in ("critical", "major"):
            day_buckets[d_str]["critical_major"] += 1
        elif inc["impact"] == "minor":
            day_buckets[d_str]["minor"] += 1
        else:
            day_buckets[d_str]["other"] += 1
        day_buckets[d_str]["total"] += 1

    ok_provs = [p for p in providers_out if p["fetch_ok"]]
    avg_uptime = round(sum(p["uptime_30d_pct"] for p in ok_provs) / len(ok_provs), 3) if ok_provs else 100.0

    summary = {
        "updated_at": now_dt.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "date": now_dt.strftime("%Y-%m-%d"),
        "total_providers": len(providers_out),
        "providers_ok": len(ok_provs),
        "operational_count": sum(1 for p in providers_out if p["status"] == "operational"),
        "degraded_count": sum(1 for p in providers_out if p["status"] in ("degraded", "maintenance")),
        "outage_count": sum(1 for p in providers_out if p["status"] == "major_outage"),
        "unknown_count": sum(1 for p in providers_out if p["status"] == "unknown"),
        "active_incidents_count": sum(1 for i in incidents_out if i["status"] != "resolved"),
        "incidents_30d_total": sum(p["incidents_30d"] for p in providers_out),
        "avg_uptime_30d_pct": avg_uptime,
        "uptime_methodology": "severity_weighted_merged_30d",
    }

    return {
        "summary": summary,
        "providers": providers_out,
        "incidents": incidents_out,
        "daily_counts_30d": list(day_buckets.values()),
    }
