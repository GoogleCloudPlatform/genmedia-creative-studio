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

"""Tests guarding .gcloudignore and .dockerignore build context exclusions."""

# ruff: noqa: D103

from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent

REQUIRED_EXCLUSIONS = (
    "experiments/",
    "docs-site/",
    "docs/",
    "deploy/",
    "archive/",
    "test/",
    "scripts/",
    "tools/",
    ".beads/",
    "**/node_modules/",
)

REQUIRED_RUNTIME_PATHS = (
    "assets",
    "assets/",
    "README.md",
    "pyproject.toml",
    "uv.lock",
    "main.py",
    "Dockerfile",
    "dist",
    "dist/",
)


def _ignore_entries(filename: str) -> list[str]:
    """Return non-empty, non-comment lines from an ignore file."""
    path = REPO_ROOT / filename
    assert path.is_file(), f"Missing {filename} at repo root"
    return [
        line.strip()
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.strip().startswith("#")
    ]


@pytest.mark.parametrize("filename", [".gcloudignore", ".dockerignore"])
def test_excludes_non_runtime_directories(filename: str) -> None:
    entries = set(_ignore_entries(filename))
    missing = [pattern for pattern in REQUIRED_EXCLUSIONS if pattern not in entries]
    assert not missing, f"{filename} is missing non-runtime exclusions: {missing}"


@pytest.mark.parametrize("filename", [".gcloudignore", ".dockerignore"])
def test_does_not_exclude_runtime_paths_or_ffmpeg_dist(filename: str) -> None:
    entries = set(_ignore_entries(filename))
    forbidden = [p for p in REQUIRED_RUNTIME_PATHS if p in entries]
    assert not forbidden, f"{filename} must not exclude runtime paths: {forbidden}"


def test_gcloudignore_does_not_include_gitignore_or_strip_dockerignore() -> None:
    raw_lines = [
        line.strip()
        for line in (REPO_ROOT / ".gcloudignore").read_text(encoding="utf-8").splitlines()
    ]
    assert "#!include:.gitignore" not in raw_lines, (
        "Do not #!include:.gitignore in .gcloudignore: .gitignore contains 'dist', "
        "which strips assets/ffmpeg/ffmpeg/package/dist/."
    )
    entries = set(_ignore_entries(".gcloudignore"))
    assert ".dockerignore" not in entries
    assert "cloudbuild.yaml" not in entries
