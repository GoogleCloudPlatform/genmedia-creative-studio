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

"""Structural integrity and control-to-code drift tests for OSCAL artifacts."""

# ruff: noqa: D103

from __future__ import annotations

import fnmatch
import json
import re
from collections.abc import Iterator
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
COMPONENT_DEF_PATH = REPO_ROOT / "compliance" / "oscal" / "component-definition.json"
EXPECTED_NS = "https://github.com/GoogleCloudPlatform/genmedia-creative-studio/ns/oscal"
AI_RMF_NS = "https://nist.gov/ai-rmf"

UUID_V4_RE = re.compile(
    r"^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$",
)
RFC3339_TZ_RE = re.compile(
    r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})$",
)
SEMVER_RE = re.compile(r"^\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?$")
CONTROL_ID_RE = re.compile(r"^[a-z]{2,4}-[0-9]+(?:\.[0-9]+)?$")
AI_RMF_CATEGORY_RE = re.compile(r"^(GOVERN|MAP|MEASURE|MANAGE)-[0-9]+\.[0-9]+$")
REQUIRED_AI_RMF_FUNCTIONS = {"GOVERN", "MAP", "MEASURE", "MANAGE"}
MIN_AI_RMF_REMARKS_LEN = 60
PLACEHOLDER_RE = re.compile(
    r"^(?:tbd|todo|placeholder|n/a|none|compliant|handled by cloud)\.?$",
    re.IGNORECASE,
)

VALID_IMPL_STATUSES = {"implemented", "partial", "inherited"}
VALID_RESPONSIBILITIES = {
    "application",
    "iac",
    "shared",
    "platform-inherited",
    "customer-configured",
}


@pytest.fixture(scope="module")
def oscal_doc() -> dict[str, object]:
    assert COMPONENT_DEF_PATH.is_file(), f"Missing {COMPONENT_DEF_PATH}"
    data = json.loads(COMPONENT_DEF_PATH.read_text(encoding="utf-8"))
    assert isinstance(data, dict)
    assert list(data.keys()) == ["component-definition"]
    body = data["component-definition"]
    assert isinstance(body, dict)
    return body


def _walk_dicts(
    node: object,
    path: str = "component-definition",
) -> Iterator[tuple[str, dict[str, object]]]:
    if isinstance(node, dict):
        yield path, node
        for key, value in node.items():
            yield from _walk_dicts(value, f"{path}.{key}")
    elif isinstance(node, list):
        for idx, item in enumerate(node):
            yield from _walk_dicts(item, f"{path}[{idx}]")


def _all_props(doc: dict[str, object]) -> list[tuple[str, dict[str, object]]]:
    found: list[tuple[str, dict[str, object]]] = []
    for path, obj in _walk_dicts(doc):
        props = obj.get("props")
        if isinstance(props, list):
            for idx, prop in enumerate(props):
                if isinstance(prop, dict):
                    found.append((f"{path}.props[{idx}]", prop))
    return found


def _read_apis_txt() -> set[str]:
    apis_file = REPO_ROOT / "deploy" / "scripts" / "apis.txt"
    return {
        line.strip()
        for line in apis_file.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.strip().startswith("#")
    }


def _read_terraform_activate_apis() -> set[str]:
    tf_file = (
        REPO_ROOT
        / "deploy"
        / "terraform"
        / "modules"
        / "project-services"
        / "variables.tf"
    )
    tf_text = tf_file.read_text(encoding="utf-8")
    match = re.search(
        r'variable\s+"activate_apis"\s*\{.*?default\s*=\s*\[(.*?)\]',
        tf_text,
        re.DOTALL,
    )
    assert match, f"Could not parse activate_apis default in {tf_file}"
    return set(re.findall(r'"([^"]+\.googleapis\.com)"', match.group(1)))


def _read_checkov_soft_fail_ids() -> set[str]:
    cfg_text = (REPO_ROOT / "deploy" / "terraform" / ".checkov.yaml").read_text(
        encoding="utf-8",
    )
    soft_fail_ids: set[str] = set()
    in_soft_fail = False
    for line in cfg_text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if not line.startswith((" ", "\t")) and stripped.endswith(":"):
            in_soft_fail = stripped == "soft-fail-on:"
            continue
        if in_soft_fail:
            match = re.match(r"-\s*(CKV[A-Z0-9_]+)", stripped)
            if match:
                soft_fail_ids.add(match.group(1))
    return soft_fail_ids


def _read_custom_checkov_policy_ids() -> set[str]:
    policy_ids: set[str] = set()
    for policy_file in (REPO_ROOT / "deploy" / "terraform" / "policies").glob("*.yaml"):
        text = policy_file.read_text(encoding="utf-8")
        match = re.search(r'^\s*id:\s*"?(CKV_[A-Z0-9_]+)"?', text, re.MULTILINE)
        if match:
            policy_ids.add(match.group(1))
    return policy_ids


def test_metadata_and_oscal_version(oscal_doc: dict[str, object]) -> None:
    meta = oscal_doc["metadata"]
    assert isinstance(meta, dict)
    title = meta.get("title")
    assert isinstance(title, str)
    assert title.strip()
    last_modified = meta.get("last-modified")
    assert isinstance(last_modified, str)
    assert RFC3339_TZ_RE.match(last_modified), (
        "metadata.last-modified must be RFC 3339 with explicit timezone"
    )
    version = meta.get("version")
    assert isinstance(version, str)
    assert SEMVER_RE.match(version), "metadata.version must be a valid semantic version"
    oscal_version = meta.get("oscal-version")
    assert isinstance(oscal_version, str)
    assert oscal_version.startswith("1.1."), (
        f"Expected OSCAL v1.1.x, got {oscal_version!r}"
    )


def test_all_uuids_are_valid_v4_and_globally_unique(
    oscal_doc: dict[str, object],
) -> None:
    seen: dict[str, list[str]] = {}
    for path, obj in _walk_dicts(oscal_doc):
        if "uuid" in obj:
            uid = obj["uuid"]
            assert isinstance(uid, str), f"Non-string UUID at {path}.uuid: {uid!r}"
            assert UUID_V4_RE.match(uid), (
                f"Invalid RFC 4122 v4 UUID at {path}.uuid: {uid!r}"
            )
            seen.setdefault(uid, []).append(f"{path}.uuid")
    duplicates = {uid: locs for uid, locs in seen.items() if len(locs) > 1}
    assert not duplicates, f"Duplicate UUIDs detected: {duplicates}"


def test_internal_references_resolve(oscal_doc: dict[str, object]) -> None:
    meta = oscal_doc["metadata"]
    assert isinstance(meta, dict)
    roles = meta.get("roles", [])
    parties = meta.get("parties", [])
    back_matter = oscal_doc.get("back-matter", {})
    assert isinstance(roles, list)
    assert isinstance(parties, list)
    assert isinstance(back_matter, dict)
    resources = back_matter.get("resources", [])
    assert isinstance(resources, list)

    defined_roles = {r["id"] for r in roles if isinstance(r, dict)}
    defined_parties = {p["uuid"] for p in parties if isinstance(p, dict)}
    defined_resources = {r["uuid"] for r in resources if isinstance(r, dict)}
    assert defined_roles
    assert defined_parties
    assert defined_resources

    for path, obj in _walk_dicts(oscal_doc):
        if "role-id" in obj:
            assert obj["role-id"] in defined_roles, (
                f"Undeclared role-id at {path}: {obj['role-id']!r}"
            )
        party_uuids = obj.get("party-uuids", [])
        if isinstance(party_uuids, list):
            for pu in party_uuids:
                assert pu in defined_parties, f"Undeclared party-uuid at {path}: {pu!r}"
        for key in ("href", "source"):
            val = obj.get(key)
            if isinstance(val, str) and val.startswith("#"):
                target = val[1:]
                assert target in defined_resources, (
                    f"Broken back-matter reference at {path}.{key}: {val!r}"
                )


def test_custom_props_are_namespaced(oscal_doc: dict[str, object]) -> None:
    for path, prop in _all_props(oscal_doc):
        name = str(prop.get("name", ""))
        expected = AI_RMF_NS if name.startswith("ai-rmf-") else EXPECTED_NS
        assert prop.get("ns") == expected, (
            f"Custom prop at {path} missing expected ns {expected!r}: {prop}"
        )


def test_nist_ai_rmf_properties_cover_all_functions_and_groups(
    oscal_doc: dict[str, object],
) -> None:
    components = oscal_doc.get("components", [])
    assert isinstance(components, list)
    software_components = [
        c for c in components if isinstance(c, dict) and c.get("type") == "software"
    ]
    assert software_components, "Expected Core Application software component"
    core_app = software_components[0]

    props = core_app.get("props", [])
    assert isinstance(props, list)
    ai_rmf_props = [
        p for p in props if isinstance(p, dict) and p.get("name") == "ai-rmf-category"
    ]
    assert ai_rmf_props, "Expected NIST AI RMF ai-rmf-category props on Core App"

    grouped_sources: dict[str, list[str]] = {}
    for prop in props:
        if isinstance(prop, dict) and prop.get("name") == "source-file":
            group = prop.get("group")
            if isinstance(group, str) and group:
                grouped_sources.setdefault(group, []).append(str(prop["value"]))

    seen_functions: set[str] = set()
    for prop in ai_rmf_props:
        assert prop.get("ns") == AI_RMF_NS
        val = str(prop.get("value", ""))
        match = AI_RMF_CATEGORY_RE.match(val)
        assert match, f"Non-canonical NIST AI RMF category: {val!r}"
        fn_name = match.group(1)
        seen_functions.add(fn_name)
        assert prop.get("class") == fn_name.lower(), (
            f"Expected class={fn_name.lower()!r} for {val!r}, got {prop.get('class')!r}"
        )
        group = str(prop.get("group", ""))
        assert group, f"AI RMF prop {val!r} must declare a group linking source files"
        assert grouped_sources.get(group), (
            f"AI RMF group {group!r} ({val}) has no paired source-file props"
        )
        remarks = str(prop.get("remarks", "")).strip()
        assert len(remarks) >= MIN_AI_RMF_REMARKS_LEN, (
            f"AI RMF prop {val!r} remarks too brief"
        )

    assert seen_functions == REQUIRED_AI_RMF_FUNCTIONS, (
        f"Missing NIST AI RMF functions: {REQUIRED_AI_RMF_FUNCTIONS - seen_functions}"
    )

    links = core_app.get("links", [])
    assert isinstance(links, list)
    link_texts = " ".join(
        str(link.get("text", "")) for link in links if isinstance(link, dict)
    )
    assert "AI RMF" in link_texts
    assert "Responsible AI" in link_texts


def test_implemented_requirements_quality_and_shared_responsibility(
    oscal_doc: dict[str, object],
) -> None:
    components = oscal_doc.get("components", [])
    assert isinstance(components, list)
    assert len(components) >= 2, (
        "Expected Core App (software) and Terraform (service) components"
    )

    for comp in components:
        assert isinstance(comp, dict)
        assert comp.get("type") in {"software", "service", "policy", "validation"}
        control_impls = comp.get("control-implementations", [])
        assert isinstance(control_impls, list)
        for ci in control_impls:
            assert isinstance(ci, dict)
            assert ci.get("source"), f"Missing source catalog href on {comp['title']}"
            reqs = ci.get("implemented-requirements", [])
            assert isinstance(reqs, list)
            assert reqs, f"Empty implemented-requirements on {comp['title']}"
            for req in reqs:
                assert isinstance(req, dict)
                cid = str(req["control-id"])
                assert CONTROL_ID_RE.match(cid), f"Non-canonical control-id: {cid!r}"
                desc = str(req.get("description", "")).strip()
                assert len(desc) >= 60, f"Description too brief for {cid}"
                assert not PLACEHOLDER_RE.match(desc), (
                    f"Placeholder description on {cid}"
                )
                assert req.get("responsible-roles"), (
                    f"Missing responsible-roles on {comp['title']} / {cid}"
                )
                props = req.get("props", [])
                assert isinstance(props, list)
                prop_map = {
                    str(p["name"]): str(p["value"])
                    for p in props
                    if isinstance(p, dict)
                }
                assert prop_map.get("implementation-status") in VALID_IMPL_STATUSES, (
                    f"Invalid implementation-status on {comp['title']} / {cid}"
                )
                assert prop_map.get("responsibility") in VALID_RESPONSIBILITIES, (
                    f"Invalid responsibility on {comp['title']} / {cid}"
                )


def _iter_back_matter_repo_paths(
    oscal_doc: dict[str, object],
) -> Iterator[tuple[str, str]]:
    back_matter = oscal_doc.get("back-matter", {})
    if not isinstance(back_matter, dict):
        return
    resources = back_matter.get("resources", [])
    if not isinstance(resources, list):
        return
    for res in resources:
        if not isinstance(res, dict):
            continue
        rlinks = res.get("rlinks", [])
        if not isinstance(rlinks, list):
            continue
        title = str(res.get("title", "unnamed"))
        for rlink in rlinks:
            if not isinstance(rlink, dict):
                continue
            href = str(rlink.get("href", ""))
            if (
                href
                and not re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*://", href)
                and not href.startswith("#")
            ):
                yield f"back-matter({title})", href.split("#", 1)[0].split("?", 1)[0]


def test_referenced_repo_paths_exist(oscal_doc: dict[str, object]) -> None:
    path_props = {"source-file", "terraform-module", "evidence-path"}
    missing: list[str] = []

    for location, prop in _all_props(oscal_doc):
        if prop.get("name") in path_props:
            rel = str(prop["value"]).split(":", 1)[0].split("#", 1)[0].strip()
            if not (REPO_ROOT / rel).exists():
                missing.append(f"{location}: {rel}")

    for location, rel in _iter_back_matter_repo_paths(oscal_doc):
        if not (REPO_ROOT / rel).exists():
            missing.append(f"{location}: {rel}")

    assert not missing, f"OSCAL references missing repository paths: {missing}"


def test_referenced_env_vars_exist_in_codebase(oscal_doc: dict[str, object]) -> None:
    search_files = [
        REPO_ROOT / "config" / "default.py",
        REPO_ROOT / "common" / "verified_identity.py",
        REPO_ROOT / "common" / "identity.py",
        REPO_ROOT / "common" / "storage.py",
        REPO_ROOT / "common" / "tasks.py",
        REPO_ROOT / "main.py",
        REPO_ROOT / "deploy" / "terraform" / "cloudrun" / "main.tf",
    ]
    corpus = "\n".join(p.read_text(encoding="utf-8") for p in search_files)

    env_vars = sorted(
        {
            str(prop["value"])
            for _, prop in _all_props(oscal_doc)
            if prop.get("name") == "env-var"
        },
    )
    assert env_vars, (
        "Expected at least one env-var property in component-definition.json"
    )
    missing = [
        var for var in env_vars if not re.search(rf"\b{re.escape(var)}\b", corpus)
    ]
    assert not missing, f"OSCAL references unknown/stale env vars: {missing}"


def test_gcp_api_inventory_matches_single_source_and_terraform(
    oscal_doc: dict[str, object],
) -> None:
    oscal_apis = {
        str(prop["value"])
        for _, prop in _all_props(oscal_doc)
        if prop.get("name") == "gcp-api"
    }
    apis_txt = _read_apis_txt()
    tf_apis = _read_terraform_activate_apis()

    assert oscal_apis == apis_txt, (
        "OSCAL gcp-api props drifted from deploy/scripts/apis.txt: "
        f"only_in_oscal={sorted(oscal_apis - apis_txt)}, "
        f"only_in_apis_txt={sorted(apis_txt - oscal_apis)}"
    )
    assert apis_txt == tf_apis, (
        "deploy/scripts/apis.txt drifted from deploy/terraform/modules/project-services/variables.tf"
    )


def test_ci_evidence_claims_are_wired_in_workflows(
    oscal_doc: dict[str, object],
) -> None:
    python_ci = (REPO_ROOT / ".github" / "workflows" / "python-tests.yml").read_text(
        encoding="utf-8",
    )
    oscal_ci = (REPO_ROOT / ".github" / "workflows" / "oscal-validation.yml").read_text(
        encoding="utf-8",
    )
    ci_corpus = python_ci + "\n" + oscal_ci

    cited_tests = sorted(
        {
            str(prop["value"])
            for _, prop in _all_props(oscal_doc)
            if prop.get("name") == "evidence-path"
            and str(prop["value"]).startswith("test/test_")
        },
    )
    assert cited_tests, "Expected security pytest files cited as evidence-path"
    unwired = [t for t in cited_tests if t not in ci_corpus]
    assert not unwired, f"OSCAL cites test files not wired in CI workflows: {unwired}"

    soft_fail_checks = _read_checkov_soft_fail_ids()
    custom_policy_ids = _read_custom_checkov_policy_ids()

    cited_checks = sorted(
        {
            str(prop["value"])
            for _, prop in _all_props(oscal_doc)
            if prop.get("name") == "checkov-check"
        },
    )
    assert cited_checks, "Expected Checkov checks cited in Terraform component"
    for check_id in cited_checks:
        assert check_id not in soft_fail_checks, (
            f"Hard-enforced OSCAL checkov-check {check_id!r} is soft-failed in .checkov.yaml"
        )
        if check_id.startswith("CKV_GMCS_"):
            assert check_id in custom_policy_ids, (
                f"Custom checkov-check {check_id!r} not found in deploy/terraform/policies/"
            )


def _extract_workflow_paths(workflow_text: str, section: str) -> list[str]:
    patterns: list[str] = []
    in_section = False
    in_paths = False
    for line in workflow_text.splitlines():
        if re.match(rf"^  {re.escape(section)}:\s*$", line):
            in_section = True
            in_paths = False
            continue
        if in_section and re.match(r"^  [a-z_]+:", line):
            break
        if in_section and re.match(r"^    paths:\s*$", line):
            in_paths = True
            continue
        if in_paths:
            match = re.match(r'^\s+-\s+"([^"]+)"', line)
            if match:
                patterns.append(match.group(1))
            elif line.strip() and not line.strip().startswith("#"):
                in_paths = False
    return patterns


def _path_matches_workflow_patterns(rel_path: str, patterns: list[str]) -> bool:
    for pat in patterns:
        if pat == rel_path:
            return True
        if pat.endswith("/**") and rel_path.startswith(pat[:-3]):
            return True
        if fnmatch.fnmatch(rel_path, pat):
            return True
    return False


def test_oscal_workflow_paths_cover_cited_files(
    oscal_doc: dict[str, object],
) -> None:
    oscal_ci = (REPO_ROOT / ".github" / "workflows" / "oscal-validation.yml").read_text(
        encoding="utf-8",
    )
    path_props = {"source-file", "terraform-module", "evidence-path"}
    cited_paths = {
        str(prop["value"]).split(":", 1)[0].split("#", 1)[0].strip()
        for _, prop in _all_props(oscal_doc)
        if prop.get("name") in path_props
    }
    cited_paths.update(rel for _, rel in _iter_back_matter_repo_paths(oscal_doc))

    for trigger in ("push", "pull_request"):
        patterns = _extract_workflow_paths(oscal_ci, trigger)
        assert patterns, f"No {trigger}.paths found in oscal-validation.yml"
        untriggered = sorted(
            p for p in cited_paths if not _path_matches_workflow_patterns(p, patterns)
        )
        assert not untriggered, (
            f"oscal-validation.yml {trigger}.paths misses files cited in "
            f"component-definition.json: {untriggered}"
        )
