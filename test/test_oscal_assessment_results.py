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

"""Unit tests for the OSCAL Assessment Results CI artifact generator."""

# ruff: noqa: D103

from __future__ import annotations

import json
import re
from pathlib import Path

from scripts.oscal.generate_assessment_results import (
    OSCAL_VERSION,
    AssessmentInputs,
    generate_assessment_results,
    main,
)

REPO_ROOT = Path(__file__).resolve().parent.parent
COMPONENT_DEF_PATH = REPO_ROOT / "compliance" / "oscal" / "component-definition.json"
UUID_V4_RE = re.compile(
    r"^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$",
)

SAMPLE_PYTEST_JUNIT_OK = """<?xml version="1.0" encoding="utf-8"?>
<testsuites name="pytest tests">
  <testsuite name="pytest" tests="3" failures="0" errors="0" skipped="0">
    <testcase classname="test.test_verified_identity" name="test_iap_valid" time="0.01"/>
    <testcase classname="test.test_identity" name="test_normalize_email" time="0.01"/>
    <testcase classname="test.test_http_security" name="test_hsts_header" time="0.01"/>
  </testsuite>
</testsuites>
"""

SAMPLE_PYTEST_JUNIT_FAIL = """<?xml version="1.0" encoding="utf-8"?>
<testsuites name="pytest tests">
  <testsuite name="pytest" tests="2" failures="1" errors="0" skipped="0">
    <testcase classname="test.test_verified_identity" name="test_iap_valid" time="0.01">
      <failure message="AssertionError: bad signature accepted">Traceback</failure>
    </testcase>
    <testcase classname="test.test_identity" name="test_normalize_email" time="0.01"/>
  </testsuite>
</testsuites>
"""

SAMPLE_CHECKOV_JUNIT_OK = """<?xml version="1.0" encoding="utf-8"?>
<testsuites>
  <testsuite name="terraform scan" tests="2" failures="0" errors="0">
    <testcase classname="module.data.google_firestore_database.create_studio_asset_metadata"
              name="[NONE][CKV_GMCS_GCP_1] Ensure Firestore PITR enabled" time="0.01"/>
    <testcase classname="module.data.google_storage_bucket.assets"
              name="[NONE][CKV_GCP_114] Ensure public access prevention is enforced" time="0.01"/>
  </testsuite>
</testsuites>
"""

SAMPLE_CHECKOV_JUNIT_FAIL = """<?xml version="1.0" encoding="utf-8"?>
<testsuites>
  <testsuite name="terraform scan" tests="1" failures="1" errors="0">
    <testcase classname="module.data.google_firestore_database.create_studio_asset_metadata"
              name="[NONE][CKV_GMCS_GCP_1] Ensure Firestore PITR enabled" time="0.01">
      <failure message="point_in_time_recovery_enablement disabled"/>
    </testcase>
  </testsuite>
</testsuites>
"""

SAMPLE_CHECKOV_SARIF = {
    "version": "2.1.0",
    "runs": [
        {
            "tool": {"driver": {"name": "Checkov"}},
            "results": [
                {
                    "ruleId": "CKV_GCP_41",
                    "message": {"text": "TokenCreator at project scope"},
                    "locations": [
                        {
                            "physicalLocation": {
                                "artifactLocation": {
                                    "uri": "deploy/terraform/modules/iam/main.tf",
                                },
                                "region": {"startLine": 94},
                            },
                        },
                    ],
                },
            ],
        },
    ],
}


def _collect_uuids(node: object, found: list[str]) -> None:
    if isinstance(node, dict):
        if "uuid" in node:
            found.append(str(node["uuid"]))
        for v in node.values():
            _collect_uuids(v, found)
    elif isinstance(node, list):
        for item in node:
            _collect_uuids(item, found)


def test_passing_artifacts_produce_satisfied_findings_and_valid_refs(
    tmp_path: Path,
) -> None:
    pytest_xml = tmp_path / "pytest.xml"
    checkov_xml = tmp_path / "checkov.xml"
    checkov_sarif = tmp_path / "checkov.sarif"
    pytest_xml.write_text(SAMPLE_PYTEST_JUNIT_OK, encoding="utf-8")
    checkov_xml.write_text(SAMPLE_CHECKOV_JUNIT_OK, encoding="utf-8")
    checkov_sarif.write_text(json.dumps(SAMPLE_CHECKOV_SARIF), encoding="utf-8")

    doc = generate_assessment_results(
        AssessmentInputs(
            component_def_path=COMPONENT_DEF_PATH,
            pytest_junit_paths=[pytest_xml],
            checkov_junit_path=checkov_xml,
            checkov_sarif_path=checkov_sarif,
            git_sha="deadbeef",
        ),
    )

    ar = doc["assessment-results"]
    assert isinstance(ar, dict)
    assert ar["metadata"]["oscal-version"] == OSCAL_VERSION

    uuids: list[str] = []
    _collect_uuids(ar, uuids)
    assert uuids
    assert len(uuids) == len(set(uuids))
    for uid in uuids:
        assert UUID_V4_RE.match(uid)

    resource_uuids = {r["uuid"] for r in ar["back-matter"]["resources"]}
    assert ar["import-ap"]["href"].lstrip("#") in resource_uuids

    result = ar["results"][0]
    obs_uuids = {o["uuid"] for o in result["observations"]}
    assert any(
        any(p.get("value") == "checkov-sarif-advisory" for p in o.get("props", []))
        for o in result["observations"]
    )
    for obs in result["observations"]:
        for ev in obs.get("relevant-evidence", []):
            assert ev["href"].lstrip("#") in resource_uuids

    findings_by_target = {
        (f["target"]["target-id"], f["props"][2]["value"]): f
        for f in result["findings"]
    }
    assert (
        findings_by_target[("ia-2_obj", "GenMedia Creative Studio Core Application")][
            "target"
        ]["status"]["state"]
        == "satisfied"
    )
    assert (
        findings_by_target[
            ("cp-9_obj", "GenMedia Creative Studio Terraform Deployment Modules")
        ]["target"]["status"]["state"]
        == "satisfied"
    )
    assert "risks" not in result

    for finding in result["findings"]:
        for rel in finding["related-observations"]:
            assert rel["observation-uuid"] in obs_uuids


def test_failing_pytest_and_checkov_emit_not_satisfied_and_open_risks(
    tmp_path: Path,
) -> None:
    pytest_xml = tmp_path / "pytest-fail.xml"
    checkov_xml = tmp_path / "checkov-fail.xml"
    pytest_xml.write_text(SAMPLE_PYTEST_JUNIT_FAIL, encoding="utf-8")
    checkov_xml.write_text(SAMPLE_CHECKOV_JUNIT_FAIL, encoding="utf-8")

    out_path = tmp_path / "ar.json"
    exit_code = main(
        [
            "--component-definition",
            str(COMPONENT_DEF_PATH),
            "--pytest-junit",
            str(pytest_xml),
            "--checkov-junit",
            str(checkov_xml),
            "--output",
            str(out_path),
            "--json-summary",
        ],
    )
    assert exit_code == 1
    ar = json.loads(out_path.read_text(encoding="utf-8"))["assessment-results"]
    result = ar["results"][0]

    states = {
        f["target"]["target-id"]: f["target"]["status"]["state"]
        for f in result["findings"]
    }
    assert states["ia-2_obj"] == "not-satisfied"
    assert states["cp-9_obj"] == "not-satisfied"

    risk_uuids = {r["uuid"] for r in result["risks"]}
    assert len(risk_uuids) == 2
    for finding in result["findings"]:
        if finding["target"]["status"]["state"] == "not-satisfied":
            assert finding["related-risks"][0]["risk-uuid"] in risk_uuids


def test_container_scan_critical_cve_flags_si2(tmp_path: Path) -> None:
    scan_json = tmp_path / "container-vulns.json"
    scan_json.write_text(
        json.dumps(
            [
                {
                    "noteName": "projects/goog-vulnz/notes/CVE-2026-99999",
                    "vulnerability": {
                        "effectiveSeverity": "CRITICAL",
                        "shortDescription": "Test critical container CVE",
                        "packageIssue": [{"affectedPackage": "openssl"}],
                    },
                },
            ],
        ),
        encoding="utf-8",
    )

    doc = generate_assessment_results(
        AssessmentInputs(
            component_def_path=COMPONENT_DEF_PATH,
            pytest_junit_paths=[],
            container_scan_path=scan_json,
        ),
    )
    result = doc["assessment-results"]["results"][0]
    si2_findings = [
        f for f in result["findings"] if f["target"]["target-id"] == "si-2_obj"
    ]
    assert len(si2_findings) == 1
    assert si2_findings[0]["target"]["status"]["state"] == "not-satisfied"
    assert "CVE-2026-99999" in si2_findings[0]["description"]
    assert len(result["risks"]) == 1
