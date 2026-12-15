"""Compute status diffs, incident changelog (with same-day merge), and KPI history."""

from __future__ import annotations

from typing import Any


def compute_diff(
    previous_dataset: dict[str, Any] | None,
    current_dataset: dict[str, Any],
) -> dict[str, Any]:
    """Compare ``previous_dataset`` and ``current_dataset`` for status & incident changes."""
    summary = current_dataset["summary"]
    cur_date = summary["date"]
    updated_at = summary["updated_at"]

    if not previous_dataset or not previous_dataset.get("providers"):
        return {
            "date": cur_date,
            "updated_at": updated_at,
            "is_baseline": True,
            "status_changes": [],
            "new_incidents": [],
            "resolved_incidents": [],
            "stats": {
                "status_changes_count": 0,
                "new_incidents_count": 0,
                "resolved_incidents_count": 0,
            },
        }

    prev_provs = {p["slug"]: p for p in previous_dataset.get("providers", [])}
    curr_provs = {p["slug"]: p for p in current_dataset.get("providers", [])}

    status_changes: list[dict[str, Any]] = []
    for slug in sorted(set(prev_provs) & set(curr_provs)):
        old_s = prev_provs[slug].get("status")
        new_s = curr_provs[slug].get("status")
        if old_s != new_s and "unknown" not in (old_s, new_s):
            status_changes.append(
                {
                    "slug": slug,
                    "provider": curr_provs[slug]["name"],
                    "old_status": old_s,
                    "new_status": new_s,
                }
            )

    prev_inc = {i["id"]: i for i in previous_dataset.get("incidents", [])}
    curr_inc = {i["id"]: i for i in current_dataset.get("incidents", [])}

    new_incidents = [
        {
            "id": curr_inc[iid]["id"],
            "provider": curr_inc[iid]["provider"],
            "title": curr_inc[iid]["title"],
            "impact": curr_inc[iid]["impact"],
        }
        for iid in sorted(set(curr_inc) - set(prev_inc))
    ]

    resolved_incidents = [
        {
            "id": iid,
            "provider": curr_inc[iid]["provider"],
            "title": curr_inc[iid]["title"],
        }
        for iid in sorted(set(curr_inc) & set(prev_inc))
        if prev_inc[iid].get("status") != "resolved" and curr_inc[iid].get("status") == "resolved"
    ]

    return {
        "date": cur_date,
        "updated_at": updated_at,
        "is_baseline": False,
        "status_changes": status_changes,
        "new_incidents": new_incidents,
        "resolved_incidents": resolved_incidents,
        "stats": {
            "status_changes_count": len(status_changes),
            "new_incidents_count": len(new_incidents),
            "resolved_incidents_count": len(resolved_incidents),
        },
    }


def _merge_same_day_diff(existing: dict[str, Any], incoming: dict[str, Any]) -> dict[str, Any]:
    inc_sc = incoming.get("status_changes") or []
    inc_new = incoming.get("new_incidents") or []
    inc_res = incoming.get("resolved_incidents") or []
    if existing.get("is_baseline") and not (inc_sc or inc_new or inc_res):
        return {**existing, "updated_at": incoming.get("updated_at", existing.get("updated_at"))}

    sc_map = {s["slug"]: dict(s) for s in (existing.get("status_changes") or []) if s.get("slug")}
    for s in inc_sc:
        slug = s.get("slug")
        if slug:
            if slug in sc_map:
                sc_map[slug]["new_status"] = s["new_status"]
            else:
                sc_map[slug] = dict(s)

    new_map = {i["id"]: i for i in (existing.get("new_incidents") or []) if i.get("id")}
    for i in inc_new:
        if i.get("id"):
            new_map[i["id"]] = i

    res_map = {i["id"]: i for i in (existing.get("resolved_incidents") or []) if i.get("id")}
    for i in inc_res:
        if i.get("id"):
            res_map[i["id"]] = i

    status_changes = [sc_map[k] for k in sorted(sc_map)]
    new_incidents = [new_map[k] for k in sorted(new_map)]
    resolved_incidents = [res_map[k] for k in sorted(res_map)]

    return {
        "date": incoming["date"],
        "updated_at": incoming.get("updated_at", existing.get("updated_at")),
        "is_baseline": False,
        "status_changes": status_changes,
        "new_incidents": new_incidents,
        "resolved_incidents": resolved_incidents,
        "stats": {
            "status_changes_count": len(status_changes),
            "new_incidents_count": len(new_incidents),
            "resolved_incidents_count": len(resolved_incidents),
        },
    }


def update_changelog(
    existing_changelog: list[dict[str, Any]] | None,
    diff_entry: dict[str, Any],
    max_days: int = 90,
) -> list[dict[str, Any]]:
    """Upsert ``diff_entry`` by date, merging same-day reruns up to ``max_days``."""
    same_day = next((e for e in (existing_changelog or []) if e.get("date") == diff_entry["date"]), None)
    merged = _merge_same_day_diff(same_day, diff_entry) if same_day is not None else diff_entry
    entries = [e for e in (existing_changelog or []) if e.get("date") != diff_entry["date"]]
    entries.insert(0, merged)
    entries.sort(key=lambda e: e.get("date", ""), reverse=True)
    return entries[:max_days]


def update_history(
    existing_history: list[dict[str, Any]] | None,
    current_summary: dict[str, Any],
    max_days: int = 365,
) -> list[dict[str, Any]]:
    """Upsert daily KPI snapshot by date, sorted ascending up to ``max_days``."""
    snapshot = {
        "date": current_summary["date"],
        "total_providers": current_summary["total_providers"],
        "operational_count": current_summary["operational_count"],
        "degraded_count": current_summary["degraded_count"],
        "outage_count": current_summary["outage_count"],
        "active_incidents_count": current_summary["active_incidents_count"],
        "incidents_30d_total": current_summary["incidents_30d_total"],
        "avg_uptime_30d_pct": current_summary["avg_uptime_30d_pct"],
    }
    entries = [e for e in (existing_history or []) if e.get("date") != snapshot["date"]]
    entries.append(snapshot)
    entries.sort(key=lambda e: e.get("date", ""))
    return entries[-max_days:]
