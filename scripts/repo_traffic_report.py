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

"""Snapshot and report GitHub repository traffic, referrals, and release stats.

GitHub's Traffic API retains only a rolling 14-day window. Running ``snapshot``
periodically (for example, weekly) merges each 14-day window into deduplicated
files under ``local/traffic/`` (gitignored) so 90-day/quarterly reports can be
rendered without losing historical daily metrics.

Examples:
    python3 scripts/repo_traffic_report.py snapshot
    python3 scripts/repo_traffic_report.py report --days 90
    python3 scripts/repo_traffic_report.py snapshot --report --days 90

"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

DEFAULT_REPO = "GoogleCloudPlatform/genmedia-creative-studio"
DEFAULT_DATA_DIR = Path("local") / "traffic"

DAILY_CSV_FIELDS = (
    "date",
    "views",
    "unique_views",
    "clones",
    "unique_clones",
    "updated_at",
)


def _gh_api_json(
    endpoint: str,
    *,
    headers: list[str] | None = None,
) -> dict[str, Any] | list[Any]:
    """Call ``gh api`` and return parsed JSON."""
    cmd = ["gh", "api"]
    for header in headers or []:
        cmd.extend(["-H", header])
    cmd.append(endpoint)
    proc = subprocess.run(  # noqa: S603
        cmd,
        check=True,
        capture_output=True,
        text=True,
    )
    return json.loads(proc.stdout)


def load_daily_traffic(csv_path: Path) -> dict[str, dict[str, Any]]:
    """Load existing deduplicated daily traffic keyed by ISO date (YYYY-MM-DD)."""
    rows: dict[str, dict[str, Any]] = {}
    if not csv_path.exists():
        return rows
    with csv_path.open("r", encoding="utf-8", newline="") as fh:
        reader = csv.DictReader(fh)
        for row in reader:
            day = (row.get("date") or "").strip()
            if not day:
                continue
            rows[day] = {
                "date": day,
                "views": int(row.get("views") or 0),
                "unique_views": int(row.get("unique_views") or 0),
                "clones": int(row.get("clones") or 0),
                "unique_clones": int(row.get("unique_clones") or 0),
                "updated_at": row.get("updated_at") or "",
            }
    return rows


def merge_daily_traffic(
    existing: dict[str, dict[str, Any]],
    views_payload: dict[str, Any],
    clones_payload: dict[str, Any],
    *,
    now_iso: str,
) -> dict[str, dict[str, Any]]:
    """Merge new 14-day views/clones payloads into existing history by ISO date.

    Preserves all historical dates outside the new 14-day window and updates
    overlapping dates with the fresher values from GitHub.
    """
    merged: dict[str, dict[str, Any]] = {
        day: dict(rec) for day, rec in existing.items()
    }

    for entry in views_payload.get("views") or []:
        day = str(entry["timestamp"])[:10]
        rec = merged.setdefault(
            day,
            {
                "date": day,
                "views": 0,
                "unique_views": 0,
                "clones": 0,
                "unique_clones": 0,
                "updated_at": now_iso,
            },
        )
        rec["views"] = int(entry.get("count") or 0)
        rec["unique_views"] = int(entry.get("uniques") or 0)
        rec["updated_at"] = now_iso

    for entry in clones_payload.get("clones") or []:
        day = str(entry["timestamp"])[:10]
        rec = merged.setdefault(
            day,
            {
                "date": day,
                "views": 0,
                "unique_views": 0,
                "clones": 0,
                "unique_clones": 0,
                "updated_at": now_iso,
            },
        )
        rec["clones"] = int(entry.get("count") or 0)
        rec["unique_clones"] = int(entry.get("uniques") or 0)
        rec["updated_at"] = now_iso

    return dict(sorted(merged.items()))


def write_daily_traffic(csv_path: Path, rows: dict[str, dict[str, Any]]) -> None:
    """Write sorted daily traffic rows to CSV."""
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    with csv_path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=DAILY_CSV_FIELDS)
        writer.writeheader()
        for day in sorted(rows):
            writer.writerow({k: rows[day].get(k, "") for k in DAILY_CSV_FIELDS})


def upsert_jsonl_snapshot(
    jsonl_path: Path,
    snapshot_date: str,
    record: dict[str, Any],
) -> int:
    """Insert or replace the snapshot entry for ``snapshot_date`` in a JSONL file.

    Returns the total number of dated snapshots stored after the upsert.
    """
    entries: dict[str, dict[str, Any]] = {}
    if jsonl_path.exists():
        for raw_line in jsonl_path.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line:
                continue
            item = json.loads(line)
            key = str(item.get("snapshot_date") or "")
            if key:
                entries[key] = item

    payload = {"snapshot_date": snapshot_date, **record}
    entries[snapshot_date] = payload

    jsonl_path.parent.mkdir(parents=True, exist_ok=True)
    with jsonl_path.open("w", encoding="utf-8") as fh:
        for key in sorted(entries):
            fh.write(json.dumps(entries[key], sort_keys=True) + "\n")
    return len(entries)


def load_jsonl_snapshots(jsonl_path: Path) -> list[dict[str, Any]]:
    """Read all snapshots from a JSONL file sorted by snapshot_date."""
    if not jsonl_path.exists():
        return []
    out: list[dict[str, Any]] = []
    for raw_line in jsonl_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if line:
            out.append(json.loads(line))
    out.sort(key=lambda item: str(item.get("snapshot_date") or ""))
    return out


def fetch_quarterly_github_signals(
    repo: str,
    *,
    days: int,
    today: dt.date,
) -> dict[str, Any]:
    """Fetch live historical signals available beyond GitHub's 14-day traffic cap."""
    since_date = (today - dt.timedelta(days=days)).isoformat()

    repo_meta = _gh_api_json(f"repos/{repo}")
    releases = _gh_api_json(f"repos/{repo}/releases?per_page=30")
    merged_prs_search = _gh_api_json(
        f"search/issues?q=repo:{repo}+is:pr+is:merged+merged:>={since_date}&per_page=1",
    )
    opened_issues_search = _gh_api_json(
        f"search/issues?q=repo:{repo}+is:issue+created:>={since_date}&per_page=1",
    )

    recent_releases = []
    window_release_downloads = 0
    for rel in releases:
        published = (rel.get("published_at") or "")[:10]
        assets = rel.get("assets") or []
        dl_total = sum(int(a.get("download_count") or 0) for a in assets)
        if published >= since_date:
            window_release_downloads += dl_total
            recent_releases.append(
                {
                    "tag": rel.get("tag_name") or "",
                    "published_at": published,
                    "downloads": dl_total,
                    "asset_count": len(assets),
                },
            )

    return {
        "since_date": since_date,
        "stars_total": int(repo_meta.get("stargazers_count") or 0),
        "forks_total": int(repo_meta.get("forks_count") or 0),
        "open_issues_total": int(repo_meta.get("open_issues_count") or 0),
        "merged_prs_in_window": int(merged_prs_search.get("total_count") or 0),
        "issues_opened_in_window": int(opened_issues_search.get("total_count") or 0),
        "recent_releases": recent_releases,
        "window_release_downloads": window_release_downloads,
    }


def take_snapshot(repo: str, data_dir: Path) -> dict[str, Any]:
    """Pull current GitHub traffic + repo metrics and persist deduplicated history."""
    now = dt.datetime.now(tz=dt.UTC)
    now_iso = now.replace(microsecond=0).isoformat().replace("+00:00", "Z")
    snapshot_date = now.date().isoformat()

    views_payload = _gh_api_json(f"repos/{repo}/traffic/views")
    clones_payload = _gh_api_json(f"repos/{repo}/traffic/clones")
    referrers = _gh_api_json(f"repos/{repo}/traffic/popular/referrers")
    paths = _gh_api_json(f"repos/{repo}/traffic/popular/paths")
    repo_meta = _gh_api_json(f"repos/{repo}")
    releases = _gh_api_json(f"repos/{repo}/releases?per_page=20")

    daily_path = data_dir / "daily_traffic.csv"
    existing = load_daily_traffic(daily_path)
    merged = merge_daily_traffic(
        existing,
        views_payload,
        clones_payload,
        now_iso=now_iso,
    )
    write_daily_traffic(daily_path, merged)

    upsert_jsonl_snapshot(
        data_dir / "referrers_history.jsonl",
        snapshot_date,
        {"captured_at": now_iso, "repo": repo, "referrers": referrers},
    )
    upsert_jsonl_snapshot(
        data_dir / "paths_history.jsonl",
        snapshot_date,
        {"captured_at": now_iso, "repo": repo, "paths": paths},
    )
    release_summary = [
        {
            "tag": r.get("tag_name") or "",
            "published_at": (r.get("published_at") or "")[:10],
            "downloads": sum(
                int(a.get("download_count") or 0) for a in (r.get("assets") or [])
            ),
        }
        for r in releases
    ]
    upsert_jsonl_snapshot(
        data_dir / "repo_metrics_history.jsonl",
        snapshot_date,
        {
            "captured_at": now_iso,
            "repo": repo,
            "stars": int(repo_meta.get("stargazers_count") or 0),
            "forks": int(repo_meta.get("forks_count") or 0),
            "open_issues": int(repo_meta.get("open_issues_count") or 0),
            "releases": release_summary,
        },
    )

    return {
        "snapshot_date": snapshot_date,
        "daily_rows_total": len(merged),
        "window_views_14d": int(views_payload.get("count") or 0),
        "window_unique_views_14d": int(views_payload.get("uniques") or 0),
        "window_clones_14d": int(clones_payload.get("count") or 0),
        "window_unique_clones_14d": int(clones_payload.get("uniques") or 0),
        "referrers_count": len(referrers),
        "paths_count": len(paths),
    }


def render_markdown_report(  # noqa: PLR0913
    *,
    repo: str,
    days: int,
    daily_rows: dict[str, dict[str, Any]],
    referrers_snapshots: list[dict[str, Any]],
    paths_snapshots: list[dict[str, Any]],
    live_signals: dict[str, Any] | None = None,
    today: dt.date | None = None,
) -> str:
    """Render a concise Markdown report from accumulated snapshots and live signals."""
    ref_day = today or dt.datetime.now(tz=dt.UTC).date()
    cutoff = (ref_day - dt.timedelta(days=days)).isoformat()

    in_window = [row for day, row in sorted(daily_rows.items()) if day >= cutoff]
    total_views = sum(r["views"] for r in in_window)
    sum_daily_unique_views = sum(r["unique_views"] for r in in_window)
    total_clones = sum(r["clones"] for r in in_window)
    sum_daily_unique_clones = sum(r["unique_clones"] for r in in_window)

    first_day = in_window[0]["date"] if in_window else "n/a"
    last_day = in_window[-1]["date"] if in_window else "n/a"

    lines = [
        f"# GitHub Traffic & Activity Report — `{repo}`",
        "",
        f"- **Generated:** {ref_day.isoformat()} (window: last **{days} days**, since `{cutoff}`)",
        f"- **Local traffic coverage:** **{len(in_window)} day(s)** (`{first_day}` → `{last_day}`)",
        "",
        "> GitHub's Traffic API only exposes a rolling 14-day window. Run `snapshot` at least every 14 days to accumulate a complete quarterly series.",
        "",
        "## Accumulated Traffic (Local History)",
        "",
        "| Metric | Value | Notes |",
        "| :--- | ---: | :--- |",
        f"| Total Views | {total_views:,} | Exact sum across {len(in_window)} captured day(s) |",
        f"| Sum of Daily Unique Visitors | {sum_daily_unique_views:,} | Daily uniques summed (cross-day uniques are not deduplicable) |",
        f"| Total Clones | {total_clones:,} | Exact sum across {len(in_window)} captured day(s) |",
        f"| Sum of Daily Unique Cloners | {sum_daily_unique_clones:,} | Daily uniques summed |",
        "",
    ]

    if referrers_snapshots:
        latest_ref = referrers_snapshots[-1]
        lines.extend(
            [
                f"## Top Referrers (Latest 14-Day Snapshot: `{latest_ref['snapshot_date']}`)",
                "",
                "| Referrer | Views | Unique Visitors |",
                "| :--- | ---: | ---: |",
            ],
        )
        lines.extend(
            f"| `{item.get('referrer', '')}` | {int(item.get('count', 0)):,} | {int(item.get('uniques', 0)):,} |"
            for item in (latest_ref.get("referrers") or [])
        )
        lines.append("")

    if paths_snapshots:
        latest_paths = paths_snapshots[-1]
        lines.extend(
            [
                f"## Top Content Paths (Latest 14-Day Snapshot: `{latest_paths['snapshot_date']}`)",
                "",
                "| Path | Views | Unique Visitors |",
                "| :--- | ---: | ---: |",
            ],
        )
        lines.extend(
            f"| `{item.get('path', '')}` | {int(item.get('count', 0)):,} | {int(item.get('uniques', 0)):,} |"
            for item in (latest_paths.get("paths") or [])
        )
        lines.append("")

    if live_signals:
        lines.extend(
            [
                f"## {days}-Day Repository & Release Activity (Live GitHub API)",
                "",
                "| Metric | Value |",
                "| :--- | ---: |",
                f"| Total Stars | {live_signals['stars_total']:,} |",
                f"| Total Forks | {live_signals['forks_total']:,} |",
                f"| Open Issues & PRs | {live_signals['open_issues_total']:,} |",
                f"| PRs Merged (last {days}d) | {live_signals['merged_prs_in_window']:,} |",
                f"| Issues Opened (last {days}d) | {live_signals['issues_opened_in_window']:,} |",
                f"| Release Asset Downloads (releases in last {days}d) | {live_signals['window_release_downloads']:,} |",
                "",
            ],
        )
        recent_releases = live_signals.get("recent_releases") or []
        if recent_releases:
            lines.extend(
                [
                    f"### Releases Published in Last {days} Days",
                    "",
                    "| Tag | Published | Assets | Total Downloads |",
                    "| :--- | :---: | ---: | ---: |",
                ],
            )
            lines.extend(
                f"| `{rel['tag']}` | {rel['published_at']} | {rel['asset_count']} | {rel['downloads']:,} |"
                for rel in recent_releases
            )
            lines.append("")

    return "\n".join(lines).rstrip() + "\n"


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Snapshot and report GitHub repo traffic into gitignored local/traffic/.",
    )
    parser.add_argument(
        "--repo",
        default=DEFAULT_REPO,
        help=f"GitHub owner/repo (default: {DEFAULT_REPO})",
    )
    parser.add_argument(
        "--data-dir",
        type=Path,
        default=DEFAULT_DATA_DIR,
        help=f"Local gitignored directory for snapshots (default: {DEFAULT_DATA_DIR})",
    )

    sub = parser.add_subparsers(dest="command", required=True)

    snap = sub.add_parser(
        "snapshot",
        help="Fetch current 14-day traffic + metrics and deduplicate into local history.",
    )
    snap.add_argument(
        "--report",
        action="store_true",
        help="Also render a Markdown report after taking the snapshot.",
    )
    snap.add_argument("--days", type=int, default=90, help="Report window in days.")
    snap.add_argument(
        "--out",
        type=Path,
        default=None,
        help="Optional Markdown output path.",
    )

    rep = sub.add_parser(
        "report",
        help="Render a Markdown report from local history + live GitHub API signals.",
    )
    rep.add_argument("--days", type=int, default=90, help="Report window in days.")
    rep.add_argument(
        "--offline",
        action="store_true",
        help="Skip live GitHub API queries and render from local history only.",
    )
    rep.add_argument(
        "--out",
        type=Path,
        default=None,
        help="Optional Markdown output path.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint."""
    args = _build_parser().parse_args(argv)

    if args.command == "snapshot":
        summary = take_snapshot(args.repo, args.data_dir)
        print(
            f"Saved snapshot {summary['snapshot_date']} to {args.data_dir} "
            f"(daily rows={summary['daily_rows_total']}, "
            f"14d views={summary['window_views_14d']:,}, "
            f"14d clones={summary['window_clones_14d']:,})",
            file=sys.stderr,
        )
        if not args.report:
            return 0

    today = dt.datetime.now(tz=dt.UTC).date()
    daily_rows = load_daily_traffic(args.data_dir / "daily_traffic.csv")
    referrers = load_jsonl_snapshots(args.data_dir / "referrers_history.jsonl")
    paths = load_jsonl_snapshots(args.data_dir / "paths_history.jsonl")

    live_signals = None
    if not getattr(args, "offline", False):
        live_signals = fetch_quarterly_github_signals(
            args.repo,
            days=args.days,
            today=today,
        )

    md = render_markdown_report(
        repo=args.repo,
        days=args.days,
        daily_rows=daily_rows,
        referrers_snapshots=referrers,
        paths_snapshots=paths,
        live_signals=live_signals,
        today=today,
    )
    if args.out is not None:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(md, encoding="utf-8")
        print(f"Wrote report to {args.out}", file=sys.stderr)
    else:
        sys.stdout.write(md)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
