"""Main ETL entrypoint for AI Cloud Status & Uptime Radar."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from src.build_site import build_site_artifacts
from src.diff_engine import compute_diff, update_changelog, update_history
from src.fetch import fetch_all_providers
from src.normalize import normalize_status_data


def _load_json_if_exists(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return default


def run_pipeline(data_dir: Path = Path("data"), docs_dir: Path = Path("docs")) -> dict[str, Any]:
    """Execute fetch -> normalize -> diff -> build_site and return the normalized dataset."""
    fetched = fetch_all_providers()
    previous_latest = _load_json_if_exists(data_dir / "latest.json", None)
    existing_changelog = _load_json_if_exists(data_dir / "changelog.json", [])
    existing_history = _load_json_if_exists(data_dir / "history.json", [])

    current_latest = normalize_status_data(fetched)
    diff_entry = compute_diff(previous_latest, current_latest)
    changelog = update_changelog(existing_changelog, diff_entry)
    history = update_history(existing_history, current_latest["summary"])

    build_site_artifacts(
        latest=current_latest,
        changelog=changelog,
        history=history,
        data_dir=data_dir,
        docs_dir=docs_dir,
    )
    return current_latest


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the AI Cloud Status & Uptime Radar ETL pipeline.")
    parser.add_argument("--data-dir", type=Path, default=Path("data"), help="Output directory for data files.")
    parser.add_argument("--docs-dir", type=Path, default=Path("docs"), help="Output directory for GitHub Pages site.")
    args = parser.parse_args()

    dataset = run_pipeline(data_dir=args.data_dir, docs_dir=args.docs_dir)
    s = dataset["summary"]
    print(
        f"Synced {s['providers_ok']}/{s['total_providers']} providers "
        f"(operational: {s['operational_count']}, degraded: {s['degraded_count']}, outage: {s['outage_count']}, "
        f"30d incidents: {s['incidents_30d_total']}, avg 30d uptime: {s['avg_uptime_30d_pct']:.3f}%)."
    )


if __name__ == "__main__":
    main()
