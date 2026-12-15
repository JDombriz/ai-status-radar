"""HTTP fetchers and adapters for Statuspage v2, GCP JSON, and RSS/Atom feeds (stdlib only)."""

from __future__ import annotations

import json
import sys
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

DEFAULT_USER_AGENT = "ai-status-radar/1.0 (+https://github.com/JDombriz/ai-status-radar)"


def load_providers(path: Path | None = None) -> list[dict[str, Any]]:
    """Load provider catalog from ``src/providers.json``."""
    target = path or (Path(__file__).resolve().parent / "providers.json")
    return json.loads(target.read_text(encoding="utf-8"))


def fetch_text(url: str, timeout: int = 18) -> str:
    """Fetch raw UTF-8 text from ``url``."""
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": DEFAULT_USER_AGENT,
            "Accept": "application/json, application/xml, application/rss+xml, text/xml;q=0.9, */*;q=0.8",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", errors="replace")


def fetch_json(url: str, timeout: int = 18) -> Any:
    """Fetch and decode JSON from ``url``."""
    return json.loads(fetch_text(url, timeout=timeout))


def fetch_statuspage_v2(provider: dict[str, Any], timeout: int = 18) -> dict[str, Any]:
    """Fetch Statuspage.io v2 ``summary.json`` and ``incidents.json``."""
    summary = fetch_json(provider["summary_url"], timeout=timeout)
    incidents_payload = fetch_json(provider["incidents_url"], timeout=timeout)
    return {
        "provider": provider,
        "fetch_ok": True,
        "fetch_error": None,
        "summary": summary if isinstance(summary, dict) else {},
        "incidents": incidents_payload.get("incidents", []) if isinstance(incidents_payload, dict) else [],
    }


def fetch_gcp_incidents(provider: dict[str, Any], timeout: int = 18) -> dict[str, Any]:
    """Fetch Google Cloud ``incidents.json``."""
    payload = fetch_json(provider["incidents_url"], timeout=timeout)
    if not isinstance(payload, list):
        raise ValueError("Unexpected GCP incidents.json shape: expected list")
    return {
        "provider": provider,
        "fetch_ok": True,
        "fetch_error": None,
        "incidents": payload,
    }


def parse_rss_atom(xml_text: str) -> list[dict[str, str]]:
    """Parse RSS 2.0 or Atom XML text into a uniform list of entry dicts."""
    root = ET.fromstring(xml_text.strip())
    items: list[dict[str, str]] = []

    # RSS 2.0
    for item in root.findall(".//item"):
        title = (item.findtext("title") or "").strip()
        link = (item.findtext("link") or "").strip()
        pub = (item.findtext("pubDate") or "").strip()
        desc = (item.findtext("description") or "").strip()
        guid = (item.findtext("guid") or link or title).strip()
        items.append({"id": guid, "title": title, "link": link, "published": pub, "description": desc})

    # Atom fallback
    if not items:
        ns = {"atom": "http://www.w3.org/2005/Atom"}
        for entry in root.findall(".//atom:entry", ns) or root.findall(".//entry"):
            title = (entry.findtext("atom:title", "", ns) or entry.findtext("title") or "").strip()
            link_el = entry.find("atom:link", ns) or entry.find("link")
            link = (link_el.attrib.get("href", "") if link_el is not None else "").strip()
            pub = (entry.findtext("atom:updated", "", ns) or entry.findtext("updated") or "").strip()
            desc = (entry.findtext("atom:summary", "", ns) or entry.findtext("summary") or "").strip()
            eid = (entry.findtext("atom:id", "", ns) or entry.findtext("id") or link or title).strip()
            items.append({"id": eid, "title": title, "link": link, "published": pub, "description": desc})

    return items


def fetch_rss_feed(provider: dict[str, Any], timeout: int = 18) -> dict[str, Any]:
    """Fetch and parse an RSS/Atom status feed."""
    xml_text = fetch_text(provider["feed_url"], timeout=timeout)
    entries = parse_rss_atom(xml_text)
    return {
        "provider": provider,
        "fetch_ok": True,
        "fetch_error": None,
        "entries": entries,
    }


def fetch_provider(provider: dict[str, Any], timeout: int = 18) -> dict[str, Any]:
    """Dispatch provider fetch by adapter with safe error degradation."""
    adapter = provider.get("adapter")
    try:
        if adapter == "statuspage_v2":
            return fetch_statuspage_v2(provider, timeout=timeout)
        if adapter == "gcp_json":
            return fetch_gcp_incidents(provider, timeout=timeout)
        if adapter == "rss_atom":
            return fetch_rss_feed(provider, timeout=timeout)
        raise ValueError(f"Unknown adapter: {adapter}")
    except (urllib.error.URLError, TimeoutError, ValueError, json.JSONDecodeError, ET.ParseError) as exc:
        print(f"Warning: {provider.get('name')} fetch failed ({exc}).", file=sys.stderr)
        return {
            "provider": provider,
            "fetch_ok": False,
            "fetch_error": str(exc),
        }


def fetch_all_providers(providers: list[dict[str, Any]] | None = None, timeout: int = 18) -> list[dict[str, Any]]:
    """Fetch all configured providers sequentially with safe error handling."""
    catalog = providers if providers is not None else load_providers()
    return [fetch_provider(p, timeout=timeout) for p in catalog]
