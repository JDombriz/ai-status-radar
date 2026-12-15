"""Export open-data JSON/CSV/RSS artifacts and offline bootstrap bundle for docs/."""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape as xml_escape

SITE_URL = "https://jdombriz.github.io/ai-status-radar/"

CSV_COLUMNS = [
    "id",
    "provider",
    "provider_slug",
    "category",
    "title",
    "impact",
    "status",
    "created_at",
    "resolved_at",
    "duration_minutes",
    "affected_components",
    "url",
]


def _write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def _write_csv(path: Path, incidents: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=CSV_COLUMNS)
        writer.writeheader()
        for inc in incidents:
            row = {col: inc.get(col, "") for col in CSV_COLUMNS}
            if isinstance(row.get("affected_components"), list):
                row["affected_components"] = "|".join(row["affected_components"])
            writer.writerow(row)


def build_rss_feed(latest: dict[str, Any]) -> str:
    """Generate a valid RSS 2.0 XML feed of active and recent incidents."""
    summary = latest.get("summary") or {}
    updated_at = summary.get("updated_at") or ""
    incidents = (latest.get("incidents") or [])[:30]

    items_xml: list[str] = []
    for inc in incidents:
        title = xml_escape(f"[{inc['impact'].upper()}] {inc['provider']}: {inc['title']}")
        desc = xml_escape(
            f"Status: {inc['status']} | Created: {inc['created_at']} | Duration: {inc['duration_minutes']} min."
        )
        link = xml_escape(inc.get("url") or SITE_URL)
        guid = xml_escape(inc["id"])
        items_xml.append(
            "    <item>\n"
            f"      <title>{title}</title>\n"
            f"      <link>{link}</link>\n"
            f"      <guid isPermaLink=\"false\">{guid}</guid>\n"
            f"      <description>{desc}</description>\n"
            "    </item>"
        )

    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<rss version="2.0">\n'
        "  <channel>\n"
        "    <title>AI Cloud Status &amp; Uptime Radar</title>\n"
        f"    <link>{xml_escape(SITE_URL)}</link>\n"
        "    <description>Live status and recent incidents across AI APIs, Cloud AI, and Dev Infra.</description>\n"
        f"    <lastBuildDate>{xml_escape(updated_at)}</lastBuildDate>\n"
        + "\n".join(items_xml)
        + "\n  </channel>\n</rss>\n"
    )


def build_site_artifacts(
    latest: dict[str, Any],
    changelog: list[dict[str, Any]],
    history: list[dict[str, Any]],
    data_dir: Path = Path("data"),
    docs_dir: Path = Path("docs"),
) -> None:
    """Write ``latest.json``, ``incidents.csv``, ``changelog.json``, ``history.json``, ``feed.xml``, and ``bootstrap.js``."""
    docs_data_dir = docs_dir / "data"
    rss_xml = build_rss_feed(latest)

    for target_dir in (data_dir, docs_data_dir):
        _write_json(target_dir / "latest.json", latest)
        _write_json(target_dir / "changelog.json", changelog)
        _write_json(target_dir / "history.json", history)
        _write_csv(target_dir / "incidents.csv", latest["incidents"])
        target_dir.mkdir(parents=True, exist_ok=True)
        (target_dir / "feed.xml").write_text(rss_xml, encoding="utf-8")

    bootstrap_payload = {
        "latest": latest,
        "changelog": changelog,
        "history": history,
    }
    bootstrap_path = docs_data_dir / "bootstrap.js"
    bootstrap_path.parent.mkdir(parents=True, exist_ok=True)
    bootstrap_path.write_text(
        "window.__AI_STATUS_BOOTSTRAP__ = "
        + json.dumps(bootstrap_payload, ensure_ascii=False)
        + ";\n",
        encoding="utf-8",
    )
