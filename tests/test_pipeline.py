"""Unit tests for AI Cloud Status & Uptime Radar ETL pipeline."""

from __future__ import annotations

import csv
import json
import struct
import tempfile
import unittest
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

from src.build_site import build_site_artifacts
from src.diff_engine import compute_diff, update_changelog, update_history
from src.fetch import fetch_provider, parse_rss_atom
from src.normalize import normalize_status_data


class TestNormalizeStatus(unittest.TestCase):
    def test_statuspage_gcp_and_rss_normalization_and_uptime(self) -> None:
        fixed_now = datetime(2026, 12, 15, 12, 0, tzinfo=timezone.utc)
        fetched = [
            {
                "provider": {
                    "name": "OpenAI",
                    "slug": "openai",
                    "category": "ai_api",
                    "adapter": "statuspage_v2",
                    "status_page_url": "https://status.openai.com",
                },
                "fetch_ok": True,
                "fetch_error": None,
                "summary": {
                    "status": {"indicator": "minor", "description": "Partial System Outage"},
                    "components": [{"name": "API", "status": "degraded_performance", "group": False}],
                },
                "incidents": [
                    {
                        "id": "inc-1",
                        "name": "Elevated API errors",
                        "impact": "minor",
                        "status": "investigating",
                        "created_at": "2026-12-15T10:00:00Z",
                        "resolved_at": None,
                        "shortlink": "https://status.openai.com/incidents/inc-1",
                        "components": [{"name": "API"}],
                    }
                ],
            },
            {
                "provider": {
                    "name": "Google Cloud / Vertex AI",
                    "slug": "google-cloud",
                    "category": "cloud_ai",
                    "adapter": "gcp_json",
                    "status_page_url": "https://status.cloud.google.com",
                },
                "fetch_ok": True,
                "fetch_error": None,
                "incidents": [
                    {
                        "id": "gcp-1",
                        "service_name": "Vertex AI",
                        "external_desc": "Gemini latency spike",
                        "severity": "medium",
                        "begin": "2026-12-10T08:00:00Z",
                        "end": "2026-12-10T09:00:00Z",
                        "uri": "incidents/gcp-1",
                    },
                    {
                        "id": "gcp-ignored",
                        "service_name": "Cloud DNS",
                        "external_desc": "DNS issue",
                        "begin": "2026-12-10T08:00:00Z",
                        "end": "2026-12-10T09:00:00Z",
                    },
                ],
            },
            {
                "provider": {
                    "name": "AWS Bedrock",
                    "slug": "aws-bedrock",
                    "category": "cloud_ai",
                    "adapter": "rss_atom",
                    "status_page_url": "https://health.aws.amazon.com/health/status",
                },
                "fetch_ok": True,
                "fetch_error": None,
                "entries": [
                    {
                        "id": "aws-1",
                        "title": "Service is operating normally: [RESOLVED] Elevated error rates",
                        "link": "https://health.aws.amazon.com",
                        "published": "Tue, 08 Dec 2026 10:00:00 +0000",
                        "description": "Issue resolved.",
                    }
                ],
            },
        ]

        res = normalize_status_data(fetched, now=fixed_now)
        provs = {p["slug"]: p for p in res["providers"]}

        self.assertEqual(res["summary"]["total_providers"], 3)
        self.assertEqual(res["summary"]["degraded_count"], 1)
        self.assertEqual(res["summary"]["operational_count"], 2)
        self.assertEqual(provs["openai"]["downtime_minutes_30d"], 12)
        self.assertEqual(provs["openai"]["incident_minutes_30d"], 120)
        self.assertLess(provs["openai"]["uptime_30d_pct"], 100.0)
        self.assertEqual(provs["google-cloud"]["incidents_30d"], 1)  # Cloud DNS filtered out
        self.assertEqual(provs["aws-bedrock"]["status"], "operational")
        self.assertEqual(provs["aws-bedrock"]["telemetry_scope"], "active_feed_only")
        self.assertEqual(provs["openai"]["telemetry_scope"], "full_30d")
        self.assertEqual(res["summary"]["uptime_methodology"], "severity_weighted_merged_30d")
        self.assertEqual(len(res["daily_counts_30d"]), 30)

    def test_overlapping_and_weighted_minor_uptime(self) -> None:
        fixed_now = datetime(2026, 12, 23, 6, 0, tzinfo=timezone.utc)
        fetched = [
            {
                "provider": {
                    "name": "Cloudflare",
                    "slug": "cloudflare",
                    "category": "dev_infra",
                    "adapter": "statuspage_v2",
                    "status_page_url": "https://www.cloudflarestatus.com",
                },
                "fetch_ok": True,
                "fetch_error": None,
                "summary": {"status": {"indicator": "none", "description": "All Systems Operational"}, "components": []},
                "incidents": [
                    # Two overlapping 600-min minor incidents (span = 900 min total, not 1200)
                    {"id": "m1", "name": "POP A latency", "impact": "minor", "status": "resolved", "created_at": "2026-12-20T00:00:00Z", "resolved_at": "2026-12-20T10:00:00Z"},
                    {"id": "m2", "name": "POP B latency", "impact": "minor", "status": "resolved", "created_at": "2026-12-20T05:00:00Z", "resolved_at": "2026-12-20T15:00:00Z"},
                    # One 200-min major overlapping m2 for 100 min (200m major @ 0.5 + 800m remaining minor @ 0.1 = 180m weighted)
                    {"id": "maj1", "name": "API errors", "impact": "major", "status": "resolved", "created_at": "2026-12-20T13:20:00Z", "resolved_at": "2026-12-20T16:40:00Z"},
                    # Zero-weight incidents
                    {"id": "n1", "name": "Notice", "impact": "none", "status": "resolved", "created_at": "2026-12-21T00:00:00Z", "resolved_at": "2026-12-21T10:00:00Z"},
                    {"id": "mt1", "name": "Maintenance", "impact": "maintenance", "status": "resolved", "created_at": "2026-12-21T12:00:00Z", "resolved_at": "2026-12-21T14:00:00Z"},
                ],
            }
        ]
        res = normalize_status_data(fetched, now=fixed_now)
        cf = res["providers"][0]
        self.assertEqual(cf["incident_minutes_30d"], 1000)  # 00:00 -> 16:40
        self.assertEqual(cf["downtime_minutes_30d"], 180)   # 200*0.5 + 800*0.1
        self.assertGreater(cf["uptime_30d_pct"], 99.5)
        self.assertEqual(res["summary"]["uptime_methodology"], "severity_weighted_merged_30d")


class TestDiffAndBuildSite(unittest.TestCase):
    def test_diff_same_day_merge_and_artifacts(self) -> None:
        day1 = {
            "summary": {
                "date": "2026-12-14", "updated_at": "2026-12-14T12:00:00Z",
                "total_providers": 1, "operational_count": 1, "degraded_count": 0,
                "outage_count": 0, "active_incidents_count": 0, "incidents_30d_total": 0, "avg_uptime_30d_pct": 100.0,
            },
            "providers": [{"slug": "openai", "name": "OpenAI", "status": "operational"}],
            "incidents": [],
        }
        day2 = {
            "summary": {**day1["summary"], "date": "2026-12-15", "updated_at": "2026-12-15T12:00:00Z"},
            "providers": [{"slug": "openai", "name": "OpenAI", "status": "degraded"}],
            "incidents": [
                {
                    "id": "openai::inc-1", "provider": "OpenAI", "provider_slug": "openai",
                    "category": "ai_api", "title": "API latency & errors", "impact": "minor",
                    "status": "investigating", "created_at": "2026-12-15T10:00:00Z",
                    "resolved_at": None, "duration_minutes": 60, "affected_components": ["API"], "url": "https://status.openai.com",
                }
            ],
        }
        diff2 = compute_diff(day1, day2)
        self.assertEqual(len(diff2["status_changes"]), 1)
        self.assertEqual(len(diff2["new_incidents"]), 1)

        empty_rerun = {
            "date": "2026-12-15", "updated_at": "2026-12-15T14:00:00Z", "is_baseline": False,
            "status_changes": [], "new_incidents": [], "resolved_incidents": [],
            "stats": {"status_changes_count": 0, "new_incidents_count": 0, "resolved_incidents_count": 0},
        }
        cl = update_changelog([], diff2, max_days=90)
        cl = update_changelog(cl, empty_rerun, max_days=90)
        self.assertEqual(len(cl[0]["new_incidents"]), 1)

        hist = update_history([], day1["summary"], max_days=1)
        hist = update_history(hist, day2["summary"], max_days=1)
        self.assertEqual([h["date"] for h in hist], ["2026-12-15"])

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            build_site_artifacts(day2, cl, hist, root / "data", root / "docs")
            with (root / "docs" / "data" / "incidents.csv").open(encoding="utf-8") as fh:
                rows = list(csv.DictReader(fh))
            self.assertEqual(len(rows), 1)
            rss_root = ET.fromstring((root / "docs" / "data" / "feed.xml").read_text(encoding="utf-8"))
            self.assertEqual(rss_root.tag, "rss")
            bs = (root / "docs" / "data" / "bootstrap.js").read_text(encoding="utf-8")
            payload = json.loads(bs[len("window.__AI_STATUS_BOOTSTRAP__ = "):-2])
            self.assertEqual(payload["latest"]["providers"][0]["slug"], "openai")

    def test_rss_parser_and_network_fallback(self) -> None:
        rss = """<?xml version="1.0"?><rss version="2.0"><channel><item><title>Test</title><link>https://example.com</link><pubDate>Tue, 15 Dec 2026 10:00:00 +0000</pubDate><description>Ok</description></item></channel></rss>"""
        parsed = parse_rss_atom(rss)
        self.assertEqual(len(parsed), 1)
        self.assertEqual(parsed[0]["title"], "Test")

        with patch("src.fetch.fetch_json", side_effect=TimeoutError("timed out")):
            res = fetch_provider({"name": "OpenAI", "slug": "openai", "adapter": "statuspage_v2", "summary_url": "x", "incidents_url": "y"})
        self.assertFalse(res["fetch_ok"])


class TestSuiteAssetsInvariants(unittest.TestCase):
    @staticmethod
    def _png_size(path: Path) -> tuple[int, int]:
        header = path.read_bytes()[:24]
        assert header[:8] == b"\x89PNG\r\n\x1a\n" and header[12:16] == b"IHDR"
        return struct.unpack(">II", header[16:24])

    def test_v3_brand_assets_and_markup(self) -> None:
        docs = Path(__file__).resolve().parent.parent / "docs"
        self.assertTrue((docs / "assets" / "logo.svg").exists())
        self.assertEqual(self._png_size(docs / "assets" / "icon-192.png"), (192, 192))
        self.assertEqual(self._png_size(docs / "assets" / "icon-512.png"), (512, 512))
        self.assertEqual(self._png_size(docs / "assets" / "og-card.png"), (1200, 630))
        manifest = json.loads((docs / "manifest.webmanifest").read_text(encoding="utf-8"))
        self.assertEqual(manifest["display"], "standalone")
        html = (docs / "index.html").read_text(encoding="utf-8")
        app_js = (docs / "app.js").read_text(encoding="utf-8")
        for token in (
            'href="manifest.webmanifest"', 'href="assets/logo.svg"', ">Hub</a>",
            'id="btn-toggle-filters"', 'id="filters-secondary"', 'id="btn-watchlist-filter"',
            'id="modal-watchlist-export"', 'id="drawer-prev"', 'id="drawer-next"',
            'id="drawer-note"', 'id="drawer-star-btn"', ">☀</button>",
        ):
            self.assertIn(token, html, f"Missing token: {token}")
        self.assertNotIn("☀️", html)
        self.assertNotIn("🌙", html)
        self.assertIn('? "☀" : "☾"', app_js)
        self.assertNotIn("☀️", app_js)
        self.assertNotIn("🌙", app_js)


if __name__ == "__main__":
    unittest.main()
