#!/usr/bin/env python3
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

"""Generate a NIST OSCAL v1.1.3 Assessment Results (AR) document from CI artifacts.

Consumes the repository's OSCAL Component Definition as the single source of
truth for control-to-evidence mappings and transforms machine-readable CI
outputs (pytest JUnit XML, Checkov JUnit XML / SARIF 2.1.0, and optional
Artifact Registry vulnerability JSON) into a schema-valid OSCAL
``assessment-results.json`` document.

Zero third-party runtime dependencies (Python 3.11+ standard library only).
"""

from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import re
import uuid
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path

OSCAL_VERSION = "1.1.3"
CUSTOM_NS = "https://github.com/GoogleCloudPlatform/genmedia-creative-studio/ns/oscal"
CHECKOV_ID_RE = re.compile(r"\[(CKV[0-9A-Z_]+)\]")
MAX_PREVIEW_RULES = 10


@dataclass
class AssessmentInputs:
    """Input artifacts and metadata for OSCAL Assessment Results generation."""

    component_def_path: Path
    pytest_junit_paths: list[Path] = field(default_factory=list)
    checkov_junit_path: Path | None = None
    checkov_sarif_path: Path | None = None
    container_scan_path: Path | None = None
    app_version: str | None = None
    git_sha: str | None = None


@dataclass
class SuiteResult:
    """Aggregated outcome for a single pytest module or Checkov check ID."""

    key: str
    source_file: str
    passed: int = 0
    failed: int = 0
    errors: int = 0
    skipped: int = 0
    failure_messages: list[str] = field(default_factory=list)

    @property
    def total(self) -> int:
        """Return total executed and skipped test/check count."""
        return self.passed + self.failed + self.errors + self.skipped

    @property
    def ok(self) -> bool:
        """Return True when at least one check passed with zero failures/errors."""
        return self.failed == 0 and self.errors == 0 and self.passed > 0


@dataclass
class SarifAdvisory:
    """Single SARIF 2.1.0 finding (e.g., Checkov soft-fail baseline item)."""

    rule_id: str
    message: str
    uri: str
    start_line: int | None = None


@dataclass
class ContainerVuln:
    """Single Artifact Registry / Grafeas container vulnerability occurrence."""

    cve_id: str
    severity: str
    package: str
    description: str


@dataclass
class _EvidenceBundle:
    """Parsed CI artifacts and their corresponding back-matter resource UUIDs."""

    collected_ts: str
    pytest_suites: dict[str, tuple[SuiteResult, str]]
    checkov_suites: dict[str, SuiteResult]
    checkov_junit_res_uuid: str
    sarif_advisories: list[SarifAdvisory]
    sarif_res_uuid: str
    container_vulns: list[ContainerVuln]
    container_res_uuid: str
    has_container_scan: bool


@dataclass
class _EvalContext:
    """Mutable assessment context shared while evaluating components."""

    bundle: _EvidenceBundle
    obs_cache: dict[tuple[str, str, str], dict[str, object]] = field(
        default_factory=dict,
    )
    observations: list[dict[str, object]] = field(default_factory=list)


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _utc_now_rfc3339() -> str:
    return (
        datetime.datetime.now(datetime.UTC)
        .replace(microsecond=0)
        .isoformat()
        .replace("+00:00", "Z")
    )


def _classname_to_test_path(classname: str) -> str:
    """Convert pytest JUnit classname (e.g. 'test.test_identity.TestFoo') to 'test/test_identity.py'."""
    parts = [p for p in classname.split(".") if p]
    if not parts:
        return classname
    module_parts: list[str] = []
    for part in parts:
        if part[0].isupper() and module_parts:
            break
        module_parts.append(part)
    return "/".join(module_parts) + ".py"


def parse_pytest_junit(path: Path) -> dict[str, SuiteResult]:
    """Parse a pytest JUnit XML report into per-test-file SuiteResult objects."""
    tree = ET.parse(path)  # noqa: S314 - trusted local CI artifact
    root = tree.getroot()
    results: dict[str, SuiteResult] = {}

    for tc in root.findall(".//testcase"):
        classname = tc.attrib.get("classname", "")
        name = tc.attrib.get("name", "unknown")
        test_path = _classname_to_test_path(classname)
        suite = results.setdefault(
            test_path,
            SuiteResult(key=test_path, source_file=str(path)),
        )
        failure = tc.find("failure")
        error = tc.find("error")
        skipped = tc.find("skipped")
        if failure is not None:
            suite.failed += 1
            msg = failure.attrib.get("message") or (failure.text or "").strip()
            suite.failure_messages.append(f"{name}: {msg[:200]}")
        elif error is not None:
            suite.errors += 1
            msg = error.attrib.get("message") or (error.text or "").strip()
            suite.failure_messages.append(f"{name}: {msg[:200]}")
        elif skipped is not None:
            suite.skipped += 1
        else:
            suite.passed += 1
    return results


def parse_checkov_junit(path: Path) -> dict[str, SuiteResult]:
    """Parse a Checkov JUnit XML report into per-check-ID SuiteResult objects."""
    tree = ET.parse(path)  # noqa: S314 - trusted local CI artifact
    root = tree.getroot()
    results: dict[str, SuiteResult] = {}

    for tc in root.findall(".//testcase"):
        tc_name = tc.attrib.get("name", "")
        match = CHECKOV_ID_RE.search(tc_name)
        if not match:
            continue
        check_id = match.group(1)
        suite = results.setdefault(
            check_id,
            SuiteResult(key=check_id, source_file=str(path)),
        )
        failure = tc.find("failure")
        error = tc.find("error")
        skipped = tc.find("skipped")
        if failure is not None:
            suite.failed += 1
            resource = tc.attrib.get("classname", "")
            msg = failure.attrib.get("message") or tc_name
            suite.failure_messages.append(f"{resource}: {msg[:200]}")
        elif error is not None:
            suite.errors += 1
            suite.failure_messages.append(tc_name[:200])
        elif skipped is not None:
            suite.skipped += 1
        else:
            suite.passed += 1
    return results


def parse_checkov_sarif(path: Path) -> list[SarifAdvisory]:
    """Parse a Checkov SARIF 2.1.0 report into advisory findings."""
    payload = json.loads(path.read_text(encoding="utf-8"))
    advisories: list[SarifAdvisory] = []
    for run in payload.get("runs", []):
        for result in run.get("results", []):
            rule_id = str(result.get("ruleId", "UNKNOWN"))
            message = str((result.get("message") or {}).get("text", "")).strip()
            uri = ""
            start_line: int | None = None
            locations = result.get("locations") or []
            if locations:
                phys = locations[0].get("physicalLocation") or {}
                uri = str((phys.get("artifactLocation") or {}).get("uri", ""))
                region = phys.get("region") or {}
                raw_line = region.get("startLine")
                if isinstance(raw_line, int):
                    start_line = raw_line
            advisories.append(
                SarifAdvisory(
                    rule_id=rule_id,
                    message=message,
                    uri=uri,
                    start_line=start_line,
                ),
            )
    return advisories


def parse_container_scan(path: Path) -> list[ContainerVuln]:
    """Parse Artifact Registry vulnerability JSON (gcloud list-vulnerabilities format)."""
    payload = json.loads(path.read_text(encoding="utf-8"))
    entries = payload if isinstance(payload, list) else payload.get("occurrences", [])
    vulns: list[ContainerVuln] = []
    for item in entries:
        if not isinstance(item, dict):
            continue
        vuln = item.get("vulnerability") or item
        severity = str(
            vuln.get("effectiveSeverity") or vuln.get("severity") or "UNKNOWN",
        ).upper()
        note = str(item.get("noteName") or vuln.get("cve") or "UNKNOWN")
        cve_id = note.rsplit("/", maxsplit=1)[-1]
        pkg = ""
        pkg_issues = vuln.get("packageIssue") or []
        if pkg_issues and isinstance(pkg_issues[0], dict):
            pkg = str(pkg_issues[0].get("affectedPackage") or "")
        desc = str(vuln.get("shortDescription") or vuln.get("longDescription") or "")
        vulns.append(
            ContainerVuln(
                cve_id=cve_id,
                severity=severity,
                package=pkg,
                description=desc[:240],
            ),
        )
    return vulns


def _make_back_matter_resource(
    path: Path,
    title: str,
    description: str,
    media_type: str,
) -> dict[str, object]:
    return {
        "uuid": str(uuid.uuid4()),
        "title": title,
        "description": description,
        "rlinks": [
            {
                "href": path.name,
                "media-type": media_type,
                "hashes": [
                    {
                        "algorithm": "SHA-256",
                        "value": _sha256_file(path),
                    },
                ],
            },
        ],
    }


def _build_pytest_observation(
    comp_uuid: str,
    test_path: str,
    suite: SuiteResult,
    collected_ts: str,
    resource_uuid: str,
) -> dict[str, object]:
    status_str = "PASS" if suite.ok else "FAIL"
    desc = (
        f"Automated pytest suite {test_path}: {status_str} "
        f"({suite.passed}/{suite.total} passed, {suite.failed} failed, "
        f"{suite.errors} errors, {suite.skipped} skipped)."
    )
    if suite.failure_messages:
        desc += " Failures: " + "; ".join(suite.failure_messages[:5])
    return {
        "uuid": str(uuid.uuid4()),
        "title": f"Pytest Security Suite: {test_path}",
        "description": desc,
        "methods": ["TEST"],
        "types": ["finding"],
        "subjects": [{"subject-uuid": comp_uuid, "type": "component"}],
        "relevant-evidence": [
            {
                "href": f"#{resource_uuid}",
                "description": f"JUnit XML test report covering {test_path}.",
            },
        ],
        "collected": collected_ts,
        "props": [
            {"name": "evidence-kind", "ns": CUSTOM_NS, "value": "pytest-junit"},
            {"name": "evidence-path", "ns": CUSTOM_NS, "value": test_path},
            {"name": "passed-count", "ns": CUSTOM_NS, "value": str(suite.passed)},
            {
                "name": "failed-count",
                "ns": CUSTOM_NS,
                "value": str(suite.failed + suite.errors),
            },
        ],
    }


def _build_checkov_observation(
    comp_uuid: str,
    check_id: str,
    suite: SuiteResult,
    collected_ts: str,
    resource_uuid: str,
) -> dict[str, object]:
    status_str = "PASS" if suite.ok else "FAIL"
    desc = (
        f"Automated Checkov Terraform policy {check_id}: {status_str} "
        f"({suite.passed}/{suite.total} resource checks passed, "
        f"{suite.failed + suite.errors} failed)."
    )
    if suite.failure_messages:
        desc += " Failures: " + "; ".join(suite.failure_messages[:5])
    return {
        "uuid": str(uuid.uuid4()),
        "title": f"Checkov Terraform Policy: {check_id}",
        "description": desc,
        "methods": ["TEST"],
        "types": ["finding"],
        "subjects": [{"subject-uuid": comp_uuid, "type": "component"}],
        "relevant-evidence": [
            {
                "href": f"#{resource_uuid}",
                "description": f"Checkov JUnit XML report for policy {check_id}.",
            },
        ],
        "collected": collected_ts,
        "props": [
            {"name": "evidence-kind", "ns": CUSTOM_NS, "value": "checkov-junit"},
            {"name": "checkov-check", "ns": CUSTOM_NS, "value": check_id},
            {"name": "passed-count", "ns": CUSTOM_NS, "value": str(suite.passed)},
            {
                "name": "failed-count",
                "ns": CUSTOM_NS,
                "value": str(suite.failed + suite.errors),
            },
        ],
    }


def _build_container_observation(
    comp_uuid: str,
    bundle: _EvidenceBundle,
) -> tuple[dict[str, object], list[ContainerVuln]]:
    high_crit = [
        v for v in bundle.container_vulns if v.severity in {"CRITICAL", "HIGH"}
    ]
    obs: dict[str, object] = {
        "uuid": str(uuid.uuid4()),
        "title": "Artifact Registry Container Vulnerability Scan",
        "description": (
            f"Container scan reported {len(bundle.container_vulns)} total vulnerabilities "
            f"({len(high_crit)} CRITICAL/HIGH)."
        ),
        "methods": ["TEST"],
        "types": ["finding"],
        "subjects": [{"subject-uuid": comp_uuid, "type": "component"}],
        "relevant-evidence": [
            {
                "href": f"#{bundle.container_res_uuid}",
                "description": "Artifact Registry vulnerability scan JSON.",
            },
        ],
        "collected": bundle.collected_ts,
        "props": [
            {
                "name": "evidence-kind",
                "ns": CUSTOM_NS,
                "value": "artifact-registry-scan",
            },
            {
                "name": "critical-high-count",
                "ns": CUSTOM_NS,
                "value": str(len(high_crit)),
            },
        ],
    }
    return obs, high_crit


def _build_sarif_advisory_observation(
    terraform_comp_uuid: str,
    bundle: _EvidenceBundle,
) -> dict[str, object]:
    unique_rules = sorted({a.rule_id for a in bundle.sarif_advisories})
    preview = ", ".join(unique_rules[:MAX_PREVIEW_RULES])
    suffix = "..." if len(unique_rules) > MAX_PREVIEW_RULES else ""
    return {
        "uuid": str(uuid.uuid4()),
        "title": "Checkov Terraform SARIF Baseline Advisories (POA&M & Accepted Deviations)",
        "description": (
            f"Checkov SARIF preserved {len(bundle.sarif_advisories)} baseline advisory finding(s) "
            f"across {len(unique_rules)} rule IDs ({preview}{suffix}). Refer to "
            "deploy/terraform/.checkov.yaml and open bd issues to distinguish Autopilot/reference "
            "deviations from POA&M backlog items."
        ),
        "methods": ["EXAMINE"],
        "types": ["finding"],
        "subjects": [{"subject-uuid": terraform_comp_uuid, "type": "component"}],
        "relevant-evidence": [
            {
                "href": f"#{bundle.sarif_res_uuid}",
                "description": "Checkov SARIF 2.1.0 report containing baseline advisories.",
            },
        ],
        "collected": bundle.collected_ts,
        "props": [
            {
                "name": "evidence-kind",
                "ns": CUSTOM_NS,
                "value": "checkov-sarif-advisory",
            },
            {
                "name": "advisory-count",
                "ns": CUSTOM_NS,
                "value": str(len(bundle.sarif_advisories)),
            },
            {
                "name": "unique-rule-count",
                "ns": CUSTOM_NS,
                "value": str(len(unique_rules)),
            },
        ],
    }


def _load_evidence_bundle(
    inputs: AssessmentInputs,
    collected_ts: str,
    back_matter_resources: list[dict[str, object]],
) -> _EvidenceBundle:
    pytest_suites: dict[str, tuple[SuiteResult, str]] = {}
    for jpath in inputs.pytest_junit_paths:
        res = _make_back_matter_resource(
            jpath,
            f"Pytest JUnit XML Artifact ({jpath.name})",
            "Automated Python core & security unit test JUnit XML output.",
            "application/xml",
        )
        back_matter_resources.append(res)
        res_uuid = str(res["uuid"])
        for test_path, suite in parse_pytest_junit(jpath).items():
            pytest_suites[test_path] = (suite, res_uuid)

    checkov_suites: dict[str, SuiteResult] = {}
    checkov_junit_res_uuid = ""
    if inputs.checkov_junit_path is not None:
        res = _make_back_matter_resource(
            inputs.checkov_junit_path,
            f"Checkov Terraform JUnit XML Artifact ({inputs.checkov_junit_path.name})",
            "Automated Checkov Terraform compliance scan JUnit XML output.",
            "application/xml",
        )
        back_matter_resources.append(res)
        checkov_junit_res_uuid = str(res["uuid"])
        checkov_suites = parse_checkov_junit(inputs.checkov_junit_path)

    sarif_advisories: list[SarifAdvisory] = []
    sarif_res_uuid = ""
    if inputs.checkov_sarif_path is not None:
        res = _make_back_matter_resource(
            inputs.checkov_sarif_path,
            f"Checkov Terraform SARIF 2.1.0 Artifact ({inputs.checkov_sarif_path.name})",
            "Automated Checkov Terraform compliance scan SARIF 2.1.0 output preserving baseline advisories.",
            "application/sarif+json",
        )
        back_matter_resources.append(res)
        sarif_res_uuid = str(res["uuid"])
        sarif_advisories = parse_checkov_sarif(inputs.checkov_sarif_path)

    container_vulns: list[ContainerVuln] = []
    container_res_uuid = ""
    if inputs.container_scan_path is not None:
        res = _make_back_matter_resource(
            inputs.container_scan_path,
            f"Artifact Registry Container Scan ({inputs.container_scan_path.name})",
            "Automated Artifact Analysis container vulnerability scan output.",
            "application/json",
        )
        back_matter_resources.append(res)
        container_res_uuid = str(res["uuid"])
        container_vulns = parse_container_scan(inputs.container_scan_path)

    return _EvidenceBundle(
        collected_ts=collected_ts,
        pytest_suites=pytest_suites,
        checkov_suites=checkov_suites,
        checkov_junit_res_uuid=checkov_junit_res_uuid,
        sarif_advisories=sarif_advisories,
        sarif_res_uuid=sarif_res_uuid,
        container_vulns=container_vulns,
        container_res_uuid=container_res_uuid,
        has_container_scan=inputs.container_scan_path is not None,
    )


def _match_pytest_evidence(
    comp_uuid: str,
    prop_list: list[object],
    ctx: _EvalContext,
) -> tuple[list[dict[str, object]], list[str]]:
    matched: list[dict[str, object]] = []
    failures: list[str] = []
    for prop in prop_list:
        if not isinstance(prop, dict) or prop.get("name") != "evidence-path":
            continue
        test_path = str(prop.get("value", ""))
        if (
            not test_path.startswith("test/test_")
            or test_path not in ctx.bundle.pytest_suites
        ):
            continue
        suite, res_uuid = ctx.bundle.pytest_suites[test_path]
        cache_key = (comp_uuid, "pytest", test_path)
        if cache_key not in ctx.obs_cache:
            obs = _build_pytest_observation(
                comp_uuid,
                test_path,
                suite,
                ctx.bundle.collected_ts,
                res_uuid,
            )
            ctx.obs_cache[cache_key] = obs
            ctx.observations.append(obs)
        matched.append(ctx.obs_cache[cache_key])
        if not suite.ok:
            failures.append(f"{test_path} ({suite.failed + suite.errors} failing)")
    return matched, failures


def _match_checkov_evidence(
    comp_uuid: str,
    prop_list: list[object],
    ctx: _EvalContext,
) -> tuple[list[dict[str, object]], list[str]]:
    matched: list[dict[str, object]] = []
    failures: list[str] = []
    for prop in prop_list:
        if not isinstance(prop, dict) or prop.get("name") != "checkov-check":
            continue
        check_id = str(prop.get("value", ""))
        if check_id not in ctx.bundle.checkov_suites:
            continue
        suite = ctx.bundle.checkov_suites[check_id]
        cache_key = (comp_uuid, "checkov", check_id)
        if cache_key not in ctx.obs_cache:
            obs = _build_checkov_observation(
                comp_uuid,
                check_id,
                suite,
                ctx.bundle.collected_ts,
                ctx.bundle.checkov_junit_res_uuid,
            )
            ctx.obs_cache[cache_key] = obs
            ctx.observations.append(obs)
        matched.append(ctx.obs_cache[cache_key])
        if not suite.ok:
            failures.append(f"{check_id} ({suite.failed + suite.errors} failing)")
    return matched, failures


def _evaluate_requirement(
    comp: dict[str, object],
    req: dict[str, object],
    ctx: _EvalContext,
) -> tuple[dict[str, object], dict[str, object] | None] | None:
    comp_uuid = str(comp["uuid"])
    comp_title = str(comp["title"])
    control_id = str(req["control-id"])
    req_uuid = str(req["uuid"])
    raw_props = req.get("props", [])
    prop_list = raw_props if isinstance(raw_props, list) else []

    py_obs, py_fail = _match_pytest_evidence(comp_uuid, prop_list, ctx)
    ckv_obs, ckv_fail = _match_checkov_evidence(comp_uuid, prop_list, ctx)
    matched_obs = py_obs + ckv_obs
    failed_reasons = py_fail + ckv_fail

    if (
        control_id == "si-2"
        and ctx.bundle.has_container_scan
        and comp.get("type") == "software"
    ):
        c_key = (comp_uuid, "container-scan", "si-2")
        c_obs, high_crit = _build_container_observation(comp_uuid, ctx.bundle)
        if c_key not in ctx.obs_cache:
            ctx.obs_cache[c_key] = c_obs
            ctx.observations.append(c_obs)
        matched_obs.append(ctx.obs_cache[c_key])
        if high_crit:
            cves = ", ".join(v.cve_id for v in high_crit[:5])
            failed_reasons.append(
                f"Container scan found {len(high_crit)} CRITICAL/HIGH CVEs ({cves})",
            )

    if not matched_obs:
        return None

    state = "satisfied" if not failed_reasons else "not-satisfied"
    risk_entry: dict[str, object] | None = None
    if failed_reasons:
        risk_entry = {
            "uuid": str(uuid.uuid4()),
            "title": f"Failed CI Compliance Gate for {control_id.upper()} ({comp_title})",
            "description": "Automated CI verification failed: "
            + "; ".join(failed_reasons),
            "statement": (
                f"Control {control_id} on {comp_title} failed automated CI verification "
                "and requires remediation before release."
            ),
            "status": "open",
            "props": [
                {"name": "control-id", "ns": CUSTOM_NS, "value": control_id},
                {"name": "component-title", "ns": CUSTOM_NS, "value": comp_title},
            ],
        }

    finding: dict[str, object] = {
        "uuid": str(uuid.uuid4()),
        "title": f"{control_id.upper()} Automated Assessment ({comp_title})",
        "description": (
            f"Evaluated {len(matched_obs)} automated CI evidence source(s) for control "
            f"{control_id} on {comp_title}: status={state}."
            + (f" Failures: {'; '.join(failed_reasons)}" if failed_reasons else "")
        ),
        "target": {
            "type": "objective-id",
            "target-id": f"{control_id}_obj",
            "status": {"state": state},
        },
        "implementation-statement-uuid": req_uuid,
        "related-observations": [
            {"observation-uuid": str(o["uuid"])} for o in matched_obs
        ],
        "props": [
            {"name": "control-id", "ns": CUSTOM_NS, "value": control_id},
            {"name": "component-uuid", "ns": CUSTOM_NS, "value": comp_uuid},
            {"name": "component-title", "ns": CUSTOM_NS, "value": comp_title},
        ],
    }
    if risk_entry is not None:
        finding["related-risks"] = [{"risk-uuid": str(risk_entry["uuid"])}]
    return finding, risk_entry


def generate_assessment_results(inputs: AssessmentInputs) -> dict[str, object]:
    """Build a NIST OSCAL v1.1.3 Assessment Results document from CI artifacts."""
    raw_cd = json.loads(inputs.component_def_path.read_text(encoding="utf-8"))
    comp_def = raw_cd["component-definition"]
    now = _utc_now_rfc3339()
    version = inputs.app_version or str(comp_def["metadata"].get("version", "0.0.0"))

    party_uuid = str(uuid.uuid4())
    cd_resource = _make_back_matter_resource(
        inputs.component_def_path,
        "GenMedia Creative Studio OSCAL Component Definition (Baseline Reference)",
        "Source Component Definition supplying component UUIDs, control-ids, and evidence mappings.",
        "application/oscal.component-definition+json",
    )
    back_matter_resources: list[dict[str, object]] = [cd_resource]

    bundle = _load_evidence_bundle(inputs, now, back_matter_resources)
    ctx = _EvalContext(bundle=bundle)
    findings: list[dict[str, object]] = []
    risks: list[dict[str, object]] = []
    reviewed_control_ids: set[str] = set()
    terraform_comp_uuid = ""

    for comp in comp_def.get("components", []):
        if comp.get("type") == "service" and not terraform_comp_uuid:
            terraform_comp_uuid = str(comp["uuid"])
        for ci in comp.get("control-implementations", []):
            for req in ci.get("implemented-requirements", []):
                evaluated = _evaluate_requirement(comp, req, ctx)
                if evaluated is None:
                    continue
                finding, risk_entry = evaluated
                reviewed_control_ids.add(str(req["control-id"]))
                findings.append(finding)
                if risk_entry is not None:
                    risks.append(risk_entry)

    if bundle.sarif_advisories and terraform_comp_uuid:
        ctx.observations.append(
            _build_sarif_advisory_observation(terraform_comp_uuid, bundle),
        )

    result_props: list[dict[str, str]] = [
        {
            "name": "assessment-scope",
            "ns": CUSTOM_NS,
            "value": "ci-build-time-and-static-analysis",
        },
        {"name": "app-version", "ns": CUSTOM_NS, "value": version},
    ]
    if inputs.git_sha:
        result_props.append(
            {"name": "git-commit", "ns": CUSTOM_NS, "value": inputs.git_sha},
        )

    result_entry: dict[str, object] = {
        "uuid": str(uuid.uuid4()),
        "title": f"GenMedia Creative Studio Automated CI Compliance Assessment ({version})",
        "description": (
            "Automated build-time and static-analysis assessment derived from GitHub Actions CI "
            "artifacts (pytest security unit tests, Checkov Terraform policies, and optional "
            "Artifact Registry container scans). Represents upstream software/IaC evidence, "
            "not a live customer-project runtime scan."
        ),
        "start": now,
        "end": now,
        "props": result_props,
        "reviewed-controls": {
            "control-selections": [
                {
                    "description": (
                        "NIST SP 800-53 Rev 5 controls with automated CI evidence mapped "
                        "in component-definition.json."
                    ),
                    "include-controls": [
                        {"control-id": cid} for cid in sorted(reviewed_control_ids)
                    ],
                },
            ],
        },
        "observations": ctx.observations,
        "findings": findings,
    }
    if risks:
        result_entry["risks"] = risks

    return {
        "assessment-results": {
            "uuid": str(uuid.uuid4()),
            "metadata": {
                "title": f"GenMedia Creative Studio OSCAL Assessment Results ({version})",
                "last-modified": now,
                "version": version,
                "oscal-version": OSCAL_VERSION,
                "roles": [
                    {
                        "id": "assessor",
                        "title": "Automated CI Compliance Pipeline (GitHub Actions)",
                    },
                ],
                "parties": [
                    {
                        "uuid": party_uuid,
                        "type": "organization",
                        "name": "GenMedia Creative Studio Automated CI",
                        "links": [
                            {
                                "href": "https://github.com/GoogleCloudPlatform/genmedia-creative-studio",
                                "rel": "website",
                            },
                        ],
                    },
                ],
                "responsible-parties": [
                    {
                        "role-id": "assessor",
                        "party-uuids": [party_uuid],
                    },
                ],
            },
            "import-ap": {
                "href": f"#{cd_resource['uuid']}",
                "remarks": (
                    "References the repository's OSCAL Component Definition as the "
                    "automated CI assessment baseline."
                ),
            },
            "results": [result_entry],
            "back-matter": {
                "resources": back_matter_resources,
            },
        },
    }


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint for generating OSCAL Assessment Results JSON."""
    parser = argparse.ArgumentParser(
        description="Generate a NIST OSCAL v1.1.3 Assessment Results JSON document from CI artifacts.",
    )
    parser.add_argument(
        "--component-definition",
        type=Path,
        default=Path("compliance/oscal/component-definition.json"),
        help="Path to the OSCAL Component Definition JSON file.",
    )
    parser.add_argument(
        "--pytest-junit",
        type=Path,
        action="append",
        default=[],
        help="Path to a pytest JUnit XML artifact (repeatable).",
    )
    parser.add_argument(
        "--checkov-junit",
        type=Path,
        default=None,
        help="Path to a Checkov Terraform JUnit XML artifact.",
    )
    parser.add_argument(
        "--checkov-sarif",
        type=Path,
        default=None,
        help="Path to a Checkov Terraform SARIF 2.1.0 artifact.",
    )
    parser.add_argument(
        "--container-scan",
        type=Path,
        default=None,
        help="Optional path to Artifact Registry container vulnerability JSON.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        required=True,
        help="Destination path for the generated assessment-results.json.",
    )
    parser.add_argument(
        "--app-version",
        default=None,
        help="Override metadata version.",
    )
    parser.add_argument(
        "--git-sha",
        default=None,
        help="Git commit SHA under assessment.",
    )
    parser.add_argument(
        "--json-summary",
        action="store_true",
        help="Print a compact JSON summary to stdout.",
    )
    args = parser.parse_args(argv)

    ar_doc = generate_assessment_results(
        AssessmentInputs(
            component_def_path=args.component_definition,
            pytest_junit_paths=args.pytest_junit,
            checkov_junit_path=args.checkov_junit,
            checkov_sarif_path=args.checkov_sarif,
            container_scan_path=args.container_scan,
            app_version=args.app_version,
            git_sha=args.git_sha,
        ),
    )

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(ar_doc, indent=2) + "\n", encoding="utf-8")

    ar_body = ar_doc["assessment-results"]
    assert isinstance(ar_body, dict)  # noqa: S101
    results_list = ar_body["results"]
    assert isinstance(results_list, list)  # noqa: S101
    result = results_list[0]
    assert isinstance(result, dict)  # noqa: S101
    findings = result.get("findings", [])
    assert isinstance(findings, list)  # noqa: S101

    satisfied = sum(
        1
        for f in findings
        if isinstance(f, dict)
        and isinstance(f.get("target"), dict)
        and isinstance(f["target"].get("status"), dict)
        and f["target"]["status"].get("state") == "satisfied"
    )
    not_satisfied = len(findings) - satisfied
    obs_list = result.get("observations", [])
    risk_list = result.get("risks", [])
    summary = {
        "output": str(args.output),
        "oscal_version": OSCAL_VERSION,
        "observations": len(obs_list) if isinstance(obs_list, list) else 0,
        "findings_total": len(findings),
        "findings_satisfied": satisfied,
        "findings_not_satisfied": not_satisfied,
        "risks": len(risk_list) if isinstance(risk_list, list) else 0,
    }
    if args.json_summary:
        print(json.dumps(summary, indent=2))
    else:
        print(
            f"Generated OSCAL {OSCAL_VERSION} Assessment Results at {args.output}: "
            f"{summary['observations']} observations, {summary['findings_satisfied']}/"
            f"{summary['findings_total']} findings satisfied, {summary['risks']} open risks.",
        )
    return 1 if not_satisfied > 0 else 0


if __name__ == "__main__":
    raise SystemExit(main())
