---
title: "Assessment Results & POA&M"
description: "How GenMedia Creative Studio's CI workflows emit machine-readable compliance evidence (JUnit XML, SARIF 2.1.0, Artifact Registry scans), transform them into NIST OSCAL v1.1.3 Assessment Results, and project Beads (bd) backlog items to OSCAL POA&M without duplicating tracking state."
---

While the **[Compliance & OSCAL](/genmedia-creative-studio/core/compliance/)** page covers the **Implementation Layer** (`compliance/oscal/component-definition.json`), this guide documents the **Assessment Layer**: how automated GitHub Actions workflows generate machine-readable security evidence, how to assemble and validate a NIST OSCAL **v1.1.3 Assessment Results (`assessment-results.json`)** package, and how accepted Checkov deviations and open security hardening items map to a **Plan of Action and Milestones (POA&M)** without duplicating issue-tracking state.

For the underlying tooling evaluation (`compliance-trestle` vs. `lula` vs. Python stdlib transform) and architectural rationale, see [`compliance/oscal/ASSESSMENT_RESULTS_AND_POAM.md`](https://github.com/GoogleCloudPlatform/genmedia-creative-studio/blob/main/compliance/oscal/ASSESSMENT_RESULTS_AND_POAM.md).

---

## 1. Live CI Compliance Evidence Pipeline

Every pull request and push to `main` runs automated verification workflows that test the controls declared in `compliance/oscal/component-definition.json` and publish machine-readable artifacts (30-day retention via `actions/upload-artifact`):

| Workflow | Artifact Name | Output File(s) | Controls & Scope Verified |
| :--- | :--- | :--- | :--- |
| **`Python Tests CI`** (`.github/workflows/python-tests.yml`) | `python-security-junit-report` | `core-security-junit.xml` (JUnit XML) | All 25 core, security, and Responsible AI pytest suites (369 tests: `test_verified_identity.py`, `test_identity.py`, `test_veo_thumbnail_authz.py`, `test_veo_router_authz.py`, `test_authz_ownership.py`, `test_read_authz.py`, `test_library_tenancy.py`, `test_convert_to_gif_authz.py`, `test_media_chooser_authz.py`, `test_http_security.py`, `test_host_header_csrf.py`, `test_cors_policy.py`, `test_media_proxy_bucket_allowlist.py`, `test_signed_display_urls.py`, `test_signed_url_endpoint.py`, `test_build_context_ignores.py`, `test_telemetry.py`, `test_gemini_image_models.py`, `test_app_imports.py`, `test_virtual_model_generator.py`, `test_default_models.py`, `test_imagen_models.py`, `test_veo_deprecated_model_fallback.py`, `test_omni.py`, `test_workflow_video.py`). |
| **`Terraform Compliance CI`** (`.github/workflows/terraform-compliance.yml`) | `terraform-compliance-reports` | `terraform-compliance-junit.xml` (JUnit XML) + `terraform-compliance.sarif` (SARIF 2.1.0) | `deploy/scripts/apis.txt` ↔ `deploy/terraform/modules/project-services/variables.tf` parity check, plus Checkov static analysis (`deploy/terraform/.checkov.yaml`) running built-in GCP/Kubernetes checks and custom NIST SP 800-53 policies **`CKV_GMCS_GCP_1..5`** (`deploy/terraform/policies/`). |
| **`OSCAL Compliance Validation CI`** (`.github/workflows/oscal-validation.yml`) | `oscal-validation-junit-report` | `oscal-compliance-junit.xml` (JUnit XML) | Official NIST OSCAL `v1.1.3/oscal_component_schema.json` validation (SHA-256 verified) plus `test/test_oscal_compliance.py` (structural integrity, NIST AI RMF 1.0 properties, workflow path-trigger coverage, and control-to-code drift checks) and `test/test_oscal_assessment_results.py`. |
| **Artifact Registry Scanning** (Runtime / Deployed GCP Project) | Operator export | `container-vulns.json` (`gcloud artifacts docker images list-vulnerabilities --format=json`) | OS and package CVE scanning enabled via `containerscanning.googleapis.com` and Artifact Registry `vulnerability_scanning_config.enablement_config = "INHERITED"` (enforced in IaC by `CKV_GMCS_GCP_5`). |

### Custom Terraform Checkov Policies (`CKV_GMCS_GCP_1..5`)

Five custom Checkov policies under `deploy/terraform/policies/` are **hard-enforced** (blocking) on every Terraform pull request:

| Policy ID | File | NIST SP 800-53 Control | Enforcement |
| :--- | :--- | :--- | :--- |
| `CKV_GMCS_GCP_1` | `firestore_pitr.yaml` | `CP-9` (System Backup) | Firestore Native database enables `POINT_IN_TIME_RECOVERY_ENABLED`. |
| `CKV_GMCS_GCP_2` | `firestore_iam_condition.yaml` | `AC-6` (Least Privilege) | `roles/datastore.user` binding enforces a CEL IAM condition scoping access to the studio Firestore database. |
| `CKV_GMCS_GCP_3` | `cloud_run_service_account.yaml` | `AC-6`, `IA-4` | Cloud Run service template explicitly binds a dedicated runtime service account instead of the default Compute Engine SA. |
| `CKV_GMCS_GCP_4` | `gke_autopilot_workload_identity.yaml` | `IA-2`, `SC-7` | GKE cluster enables `enable_autopilot = true` and `workload_identity_config.workload_pool`. |
| `CKV_GMCS_GCP_5` | `artifact_registry_vuln_scanning.yaml` | `SI-2`, `RA-5` | Artifact Registry repository enables `vulnerability_scanning_config` (`INHERITED`). |

---

## 2. Transforming CI Artifacts into OSCAL v1.1.3 Assessment Results

Rather than maintaining a second control-mapping file that can drift from the Component Definition, [`scripts/oscal/generate_assessment_results.py`](https://github.com/GoogleCloudPlatform/genmedia-creative-studio/blob/main/scripts/oscal/generate_assessment_results.py) (zero third-party runtime dependencies — Python 3.11+ standard library only) reads `compliance/oscal/component-definition.json` directly as the single source of truth:

```text
compliance/oscal/component-definition.json
  ├── component.uuid (Core App software / Terraform service)
  └── implemented-requirement (uuid, control-id, props[evidence-path, checkov-check])
          │
          ▼  matched dynamically against ingested CI artifacts
  ├── Pytest JUnit XML (core-security-junit.xml, oscal-compliance-junit.xml)
  │     classname "test.test_verified_identity" ──▶ evidence-path "test/test_verified_identity.py" ──▶ ia-2
  ├── Checkov JUnit XML + SARIF 2.1.0 (terraform-compliance-junit.xml, terraform-compliance.sarif)
  │     testcase "[NONE][CKV_GMCS_GCP_1] ..."   ──▶ checkov-check "CKV_GMCS_GCP_1"                ──▶ cp-9
  │     SARIF baseline advisories (soft-fail-on)──▶ EXAMINE observation (preserves POA&M visibility)
  └── Optional Artifact Registry Scan JSON (gcloud artifacts docker images list-vulnerabilities)
        CRITICAL / HIGH CVE occurrences         ──▶ software component si-2 observation & open risk
          │
          ▼  emits schema-valid OSCAL v1.1.3 assessment-results.json
  ├── metadata (version, oscal-version: 1.1.3, Automated CI party)
  ├── import-ap (#<component-definition-resource-uuid>)
  ├── results[0].reviewed-controls (sorted assessed SP 800-53 control-ids)
  ├── results[0].observations[] (methods: TEST/EXAMINE, subject-uuid, SHA-256 back-matter rlinks)
  ├── results[0].findings[] (target-id: "<control-id>_obj", state: satisfied | not-satisfied)
  ├── results[0].risks[] (emitted automatically for any failed gate or CRITICAL/HIGH CVE)
  └── back-matter.resources[] (SHA-256 digests for component-definition.json and every input artifact)
```

### Downloading CI Artifacts and Generating `assessment-results.json`

Auditors and platform operators can download workflow artifacts from any `main` run (or run tests locally) and assemble a verified OSCAL Assessment Results package:

```bash
# 1. Download CI artifacts from recent workflow runs (substitute actual run IDs)
gh run download <python-tests-run-id> \
  -R GoogleCloudPlatform/genmedia-creative-studio \
  -n python-security-junit-report -D ./ci-evidence

gh run download <oscal-validation-run-id> \
  -R GoogleCloudPlatform/genmedia-creative-studio \
  -n oscal-validation-junit-report -D ./ci-evidence

gh run download <terraform-compliance-run-id> \
  -R GoogleCloudPlatform/genmedia-creative-studio \
  -n terraform-compliance-reports -D ./ci-evidence

# (Optional) Export Artifact Registry vulnerability occurrences for your deployed image
gcloud artifacts docker images list-vulnerabilities \
  "<region>-docker.pkg.dev/<project>/<repo>/creative-studio@sha256:<digest>" \
  --format=json > ./ci-evidence/container-vulns.json

# 2. Generate NIST OSCAL v1.1.3 Assessment Results JSON
python3 scripts/oscal/generate_assessment_results.py \
  --component-definition compliance/oscal/component-definition.json \
  --pytest-junit ./ci-evidence/core-security-junit.xml \
  --pytest-junit ./ci-evidence/oscal-compliance-junit.xml \
  --checkov-junit ./ci-evidence/terraform-compliance-junit.xml \
  --checkov-sarif ./ci-evidence/terraform-compliance.sarif \
  --container-scan ./ci-evidence/container-vulns.json \
  --git-sha "$(git rev-parse HEAD)" \
  --output ./ci-evidence/assessment-results.json \
  --json-summary
```

The script exits `0` when all evaluated control findings are `satisfied`, or exits `1` and populates `results[0].risks[]` linked from every `not-satisfied` finding if any pytest security test, hard-enforced Checkov check, or `CRITICAL`/`HIGH` container CVE fails.

### Verifying Schema Conformance & Provenance Integrity

Validate the generated document against the official SHA-256-pinned NIST OSCAL `v1.1.3` Assessment Results JSON Schema:

```bash
SCHEMA_SHA256="d9e34757f0c12aff61f52b821f0b8f83ba0ba75b3a149a202b08ba82f82bc4c3"
curl -fsSL \
  https://github.com/usnistgov/OSCAL/releases/download/v1.1.3/oscal_assessment-results_schema.json \
  -o /tmp/oscal_assessment-results_schema.json
echo "${SCHEMA_SHA256}  /tmp/oscal_assessment-results_schema.json" | sha256sum -c -

uvx --from check-jsonschema check-jsonschema \
  --schemafile /tmp/oscal_assessment-results_schema.json \
  ./ci-evidence/assessment-results.json
```

Verify the generator's unit tests anytime with:

```bash
uv run pytest test/test_oscal_assessment_results.py -v
```

---

## 3. Distribution & GitHub Releases Policy

| Lifecycle Event | Distribution Channel | Retention | Scope & Framing |
| :--- | :--- | :--- | :--- |
| **Pull Requests & `main` Pushes** | GitHub Actions workflow artifacts (`python-security-junit-report`, `terraform-compliance-reports`, `oscal-validation-junit-report`) | 30 days | Continuous regression evidence per commit without cluttering Releases. |
| **Tagged Core App Releases (`v1.x.y`)** | GitHub Release assets (`component-definition.json`, `assessment-results-v1.x.y.json`, `SHA256SUMS`) | Permanent | Immutable, SHA-256-verified **upstream software & IaC build-time provenance** for regulated adopters pinning a release tag. |
| **Customer-Specific SSP / POA&M** | Deploying organization's private GRC repository | Organization-defined | **Never published upstream.** Upstream artifacts explicitly tag `assessment-scope = ci-build-time-and-static-analysis` and do not attest to a customer's live GCP project, IAM groups, or org policies. |

---

## 4. POA&M Workflow & Beads (`bd`) Single Source of Truth

### Golden Rule: Project Read-Only, Never Duplicate State

In this repository, **Beads (`bd` on Dolt)** is the single authoritative tracker for open security and compliance remediation tasks. An OSCAL Plan of Action and Milestones (`plan-of-action-and-milestones.json`) artifact is always **projected read-only** from `bd list --json` and `deploy/terraform/.checkov.yaml` — never hand-edited in parallel where status and milestones can drift.

### Separating Accepted Baseline Deviations from True POA&M Items

`deploy/terraform/.checkov.yaml` uses `soft-fail-on` so known platform defaults and future hardening items remain visible in `terraform-compliance.sarif` (and are captured as an `EXAMINE` observation in `assessment-results.json`) without blocking unrelated pull requests. When building a POA&M, separate the two categories explicitly:

1. **Intentional Architecture & Platform Deviations (NOT POA&M Items):**
   - **GKE Autopilot platform defaults:** `CKV_GCP_12` (Dataplane V2 network policy), `CKV_GCP_13` (client certs disabled by Autopilot), `CKV_GCP_61` (intranode visibility), `CKV_GCP_69` (Metadata Server enforced by Autopilot), and `CKV_GCP_21` (labels applied via provider `default_labels`).
   - **Terraform Registry semver pinning:** `CKV_TF_1` (modules use versioned Terraform Registry constraints verified by `CKV_TF_2` rather than git commit URLs).
   - **Reference-architecture storage/logging defaults:** `CKV_GCP_62` (Cloud Audit Logs used instead of legacy GCS access-log buckets), `CKV_GCP_78` (GCS object versioning intentionally off in favor of `asset_lifecycle_age_days` expiry), and `CKV_GCP_84` (Google-managed AES-256 encryption default; operators may opt into Cloud KMS CMEK).
   - **Disposition:** Documented with explicit rationale in `deploy/terraform/.checkov.yaml` and preserved as SARIF/AR `EXAMINE` observations.

2. **Open Hardening Backlog Items (Tracked in `bd` → Projected to OSCAL POA&M):**
   - **Non-root container user (`ac-6`):** Root `Dockerfile` does not yet declare a non-root `USER` directive (mitigated in part by Cloud Run gVisor and GKE Autopilot runtime isolation).
   - **SA-scoped `roles/iam.serviceAccountTokenCreator` (`ac-6`):** `creative_studio_sa_token_creator` in `deploy/terraform/modules/iam/main.tf` is currently project-scoped for IAM `signBlob` rather than bound to the runtime service account resource (`CKV_GCP_41`, `CKV_GCP_49`).
   - **GKE Terraform identity parity (`ia-2`):** Tracked in `gmcs-eay` — wire `APP_ENV`, `REQUIRE_AUTHENTICATED_USER`, and `IAP_JWT_AUDIENCE` in `deploy/terraform/gke/main.tf` in parity with `deploy/terraform/cloudrun/main.tf`.
   - **Shared Library governance model (`ac-3`):** Tracked in `gmcs-puc` — define administrative governance for `SHARED_LIBRARY` tenancy.
   - **GKE pod `securityContext` hardening (`ac-6`):** Drop `NET_RAW` and declare explicit pod/container `securityContext` fields (`CKV_K8S_28`, `CKV_K8S_29`, `CKV_K8S_30`).

### Field-Level Mapping Convention (`bd` → OSCAL POA&M)

Tag POA&M-eligible remediation tasks in Beads with labels `security` and `poam` (noting the SP 800-53 control ID in the issue metadata/description, e.g., `oscal-control: ac-6`):

| `bd` Field | OSCAL POA&M Target (`plan-of-action-and-milestones`) | Mapping Rule |
| :--- | :--- | :--- |
| `id` (e.g., `gmcs-eay`) | `poam-items[].props[name="beads-id"]` + deterministic UUIDv5 | Stable identifier across exports; zero manual UUID drift. |
| `title` | `poam-items[].title` and `risks[].title` | Direct projection. |
| `description` | `poam-items[].description` and `risks[].description` | Direct projection. |
| `status` (`open`, `in_progress`, `blocked`, `closed`) | `risks[].status` (`open` → `open`, `in_progress` → `remediating`, `blocked` → `investigating`, `closed` → `closed`) | Lifecycle state stays authoritative in `bd`. |
| `priority` (`P0`–`P4`) | `risks[].characterizations[].facets[name="likelihood"/"impact"]` (`P0`/`P1` → `high`, `P2` → `moderate`, `P3`/`P4` → `low`) | Consistent severity normalization. |
| `labels` (`security`, `poam`, `oscal`) | Filter predicate (`security` + `poam`) | Excludes unrelated feature or UI issues from compliance exports. |
| `external_ref` (e.g., `gh-2217`) | `poam-items[].links[rel="related"]` | Traceability to public GitHub issues and pull requests. |

---

## 5. Related Compliance & Operations Documentation

- **[Compliance & OSCAL](/genmedia-creative-studio/core/compliance/):** Component Definition structure, shared responsibility matrix, NIST SP 800-53 Rev 5 control-to-code mapping, and NIST AI RMF 1.0 properties.
- **[Responsible AI & Safety Alignment](/genmedia-creative-studio/core/responsible-ai/):** Monk Skin Tone Scale taxonomy, `person_generation` policies, safety filters, and SynthID/C2PA provenance.
- **[Terraform Installation](/genmedia-creative-studio/core/installation/terraform/):** Provisioning Cloud Run / GKE infrastructure baselines and isolating Terraform state.
- **[Developer's Guide](/genmedia-creative-studio/core/developers_guide/):** Local testing, lockfile conventions, and keeping OSCAL artifacts in sync with code changes.
