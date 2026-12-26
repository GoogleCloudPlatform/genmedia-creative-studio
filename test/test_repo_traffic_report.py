# Copyright 2026 Google LLC
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""Unit tests for scripts/repo_traffic_report.py."""

from __future__ import annotations

import datetime as dt
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from scripts import repo_traffic_report as mod


def test_merge_daily_traffic_deduplicates_and_retains_older_days(
    tmp_path: Path,
) -> None:
    """Overlapping 14-day windows update newer numbers without dropping old dates."""
    csv_path = tmp_path / "daily_traffic.csv"

    # Initial snapshot covering older day + overlapping day
    first = mod.merge_daily_traffic(
        {},
        {
            "views": [
                {"timestamp": "2026-11-01T00:00:00Z", "count": 100, "uniques": 40},
                {"timestamp": "2026-12-15T00:00:00Z", "count": 50, "uniques": 20},
            ],
        },
        {
            "clones": [
                {"timestamp": "2026-11-01T00:00:00Z", "count": 10, "uniques": 5},
                {"timestamp": "2026-12-15T00:00:00Z", "count": 8, "uniques": 4},
            ],
        },
        now_iso="2026-12-15T12:00:00Z",
    )
    mod.write_daily_traffic(csv_path, first)

    # Subsequent snapshot: 2026-11-01 fell off GitHub's 14d window; 2026-12-15 grew
    reloaded = mod.load_daily_traffic(csv_path)
    second = mod.merge_daily_traffic(
        reloaded,
        {
            "views": [
                {"timestamp": "2026-12-15T00:00:00Z", "count": 75, "uniques": 30},
                {"timestamp": "2026-12-26T00:00:00Z", "count": 120, "uniques": 60},
            ],
        },
        {
            "clones": [
                {"timestamp": "2026-12-15T00:00:00Z", "count": 12, "uniques": 6},
                {"timestamp": "2026-12-26T00:00:00Z", "count": 15, "uniques": 7},
            ],
        },
        now_iso="2026-12-26T12:00:00Z",
    )
    mod.write_daily_traffic(csv_path, second)
    final = mod.load_daily_traffic(csv_path)

    assert sorted(final.keys()) == ["2026-11-01", "2026-12-15", "2026-12-26"]
    assert final["2026-11-01"]["views"] == 100  # Retained past 14-day window
    assert final["2026-12-15"]["views"] == 75  # Updated without duplication
    assert final["2026-12-15"]["clones"] == 12
    assert final["2026-12-26"]["unique_views"] == 60


def test_upsert_jsonl_snapshot_deduplicates_same_day(tmp_path: Path) -> None:
    """Re-running snapshot on the same date replaces the entry rather than duplicating."""
    path = tmp_path / "referrers_history.jsonl"

    assert (
        mod.upsert_jsonl_snapshot(
            path,
            "2026-12-20",
            {"referrers": [{"referrer": "github.com", "count": 10, "uniques": 5}]},
        )
        == 1
    )
    assert (
        mod.upsert_jsonl_snapshot(
            path,
            "2026-12-26",
            {"referrers": [{"referrer": "google.com", "count": 20, "uniques": 12}]},
        )
        == 2
    )
    assert (
        mod.upsert_jsonl_snapshot(
            path,
            "2026-12-26",
            {"referrers": [{"referrer": "google.com", "count": 25, "uniques": 15}]},
        )
        == 2
    )

    loaded = mod.load_jsonl_snapshots(path)
    assert [item["snapshot_date"] for item in loaded] == ["2026-12-20", "2026-12-26"]
    assert loaded[-1]["referrers"][0]["count"] == 25


def test_render_markdown_report_respects_day_window() -> None:
    """Report sums only days inside --days window and includes referrers + live stats."""
    rows = {
        "2026-01-01": {
            "date": "2026-01-01",
            "views": 999,
            "unique_views": 500,
            "clones": 99,
            "unique_clones": 50,
            "updated_at": "",
        },
        "2026-12-20": {
            "date": "2026-12-20",
            "views": 100,
            "unique_views": 40,
            "clones": 10,
            "unique_clones": 5,
            "updated_at": "",
        },
        "2026-12-26": {
            "date": "2026-12-26",
            "views": 200,
            "unique_views": 80,
            "clones": 20,
            "unique_clones": 10,
            "updated_at": "",
        },
    }
    referrers = [
        {
            "snapshot_date": "2026-12-26",
            "referrers": [{"referrer": "github.com", "count": 150, "uniques": 70}],
        },
    ]
    paths = [
        {
            "snapshot_date": "2026-12-26",
            "paths": [
                {
                    "path": "/GoogleCloudPlatform/genmedia-creative-studio",
                    "count": 180,
                    "uniques": 90,
                },
            ],
        },
    ]
    live = {
        "since_date": "2026-09-27",
        "stars_total": 1234,
        "forks_total": 321,
        "open_issues_total": 10,
        "merged_prs_in_window": 42,
        "issues_opened_in_window": 18,
        "window_release_downloads": 500,
        "recent_releases": [
            {
                "tag": "v3.27.1",
                "published_at": "2026-12-20",
                "downloads": 500,
                "asset_count": 7,
            },
        ],
    }

    md = mod.render_markdown_report(
        repo="GoogleCloudPlatform/genmedia-creative-studio",
        days=90,
        daily_rows=rows,
        referrers_snapshots=referrers,
        paths_snapshots=paths,
        live_signals=live,
        today=dt.date(2026, 12, 26),
    )

    assert "| Total Views | 300 |" in md
    assert "| Total Clones | 30 |" in md
    assert "999" not in md
    assert "| `github.com` | 150 | 70 |" in md
    assert "| `v3.27.1` | 2026-12-20 | 7 | 500 |" in md
