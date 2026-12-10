# OSCAL Assessment Results (AR) & Beads (`bd`) POA&M Workflow Recommendation

> **Status:** Accepted Spike Recommendation (`gmcs-p0a.5`)  
> **Target OSCAL Version:** `1.1.3` (aligned with [`compliance/oscal/component-definition.json`](component-definition.json))  
> **Prototype Implementation:** [`scripts/oscal/generate_assessment_results.py`](../../scripts/oscal/generate_assessment_results.py)  
> **Unit Tests:** [`test/test_oscal_assessment_results.py`](../../test/test_oscal_assessment_results.py)

---

## 1. Tooling Evaluation & Decision

We evaluated three approaches for converting GenMedia Creative Studio's live GitHub Actions compliance artifacts (pytest JUnit XML, Checkov Terraform JUnit XML / SARIF 2.1.0, and Artifact Registry container vulnerability scans) into NIST OSCAL **Assessment Results** (`assessment-results.json`):

| Criterion | IBM / OSCAL Compass `compliance-trestle` | Defense Unicorns `lula` | Lightweight Python Stdlib Transform *(Recommended)* |
| :--- | :--- | :--- | :--- |
| **Primary Strength** | Pydantic OSCAL models & Markdown GitOps authoring workbench | Executing live OPA/Kyverno/API validations against Kubernetes clusters & cloud APIs | Deterministic transformation of already-executed CI artifacts (JUnit XML, SARIF, JSON) |
| **OSCAL Schema Alignment** | `5.2.2` natively targets OSCAL `1.2.1` and expects a `trestle init` workspace | YAML-first Lula provider blocks embedded in component definitions | Emits exact OSCAL **`1.1.3`** matching `component-definition.json`; verified directly against official NIST `v1.1.3/oscal_assessment-results_schema.json` |
| **CI Footprint** | Heavy Python dependency tree + still requires custom JUnit/SARIF parser glue | Adds Go binary + OPA/Kyverno provider execution layer | **Zero third-party dependencies** (Python 3.14 stdlib only); executes in `< 0.1s` |
| **Maintenance Drift Risk** | Medium (duplicate mapping rules unless coupled to `component-definition.json`) | Medium (requires maintaining separate Lula validation YAML alongside pytest/Checkov) | **Low** — reads `compliance/oscal/component-definition.json` directly as single source of truth |

### Decision

Adopt the **lightweight zero-dependency Python transform** (`scripts/oscal/generate_assessment_results.py`) paired with **official SHA-256-verified NIST OSCAL v1.1.3 JSON Schema validation** (`check-jsonschema`, `oscal_assessment-results_schema.json`, SHA-256 `d9e34757f0c12aff61f52b821f0b8f83ba0ba75b3a149a202b08ba82f82bc4c3`).

- Use `compliance-trestle` or `oscal-cli` optionally on developer workstations for XML/YAML conversion or downstream GRC workbench imports.
- Revisit `lula` only if a future enterprise deployment requires live runtime cluster-state probing inside a customer GCP project.

---

## 2. CI Evidence → OSCAL Assessment Results Mapping

Rather than maintaining a second control-mapping table that can drift from `component-definition.json`, `scripts/oscal/generate_assessment_results.py` reads the Component Definition at runtime and binds every ingested CI artifact to the exact component and requirement UUIDs already published in the repository:

```text
compliance/oscal/component-definition.json
  ├── component.uuid (Core App software / Terraform service)
  └── implemented-requirement (uuid, control-id, props[evidence-path, checkov-check])
          │
          ▼  matched against ingested CI artifacts
  ├── Python Tests CI (core-security-junit.xml, oscal-compliance-junit.xml)
  │     classname "test.test_verified_identity" ──▶ evidence-path "test/test_verified_identity.py" ──▶ ia-2
  ├── Terraform Compliance CI (terraform-compliance-junit.xml + terraform-compliance.sarif)
  │     testcase "[NONE][CKV_GMCS_GCP_1] ..."   ──▶ checkov-check "CKV_GMCS_GCP_1"                ──▶ cp-9
  │     SARIF baseline advisories (soft-fail-on)──▶ EXAMINE observation (preserves POA&M visibility)
  └── Artifact Registry Scan (gcloud artifacts docker images list-vulnerabilities --format=json)
        CRITICAL / HIGH CVE occurrences         ──▶ software component si-2 observation & open risk
          │
          ▼  emits schema-valid OSCAL v1.1.3 assessment-results.json
  ├── metadata (version, oscal-version: 1.1.3, Automated CI party)
  ├── import-ap (#<component-definition-resource-uuid>)
  ├── results[0].reviewed-controls (sorted assessed control-ids)
  ├── results[0].observations[] (methods: TEST/EXAMINE, subject-uuid, SHA-256 back-matter rlinks)
  ├── results[0].findings[] (target-id: "<control-id>_obj", state: satisfied | not-satisfied, implementation-statement-uuid)
  ├── results[0].risks[] (emitted automatically for any failed hard-enforced check or CRITICAL/HIGH CVE)
  └── back-matter.resources[] (SHA-256 digests for component-definition.json and every input artifact)
```

### Live Empirical Baseline (Prototype Run on `main`)

Running the prototype against the repository's live headless pytest JUnit XML (238 tests), OSCAL drift JUnit XML (9 tests), Checkov JUnit XML (120 evaluations), and Checkov SARIF 2.1.0 (33 baseline advisories) produces:

- **31 observations** (19 security/core pytest suites + 11 hard-enforced Checkov policies + 1 SARIF baseline advisory observation)
- **16 control-level findings** (`16/16 satisfied`, `0 open risks`)
- **Validation:** `ok -- validation done` against official NIST `v1.1.3/oscal_assessment-results_schema.json` and `PASS (P0: 0 | P1: 0 | P2: 0)` under `oscal-review` `lint_oscal.py`.

---

## 3. Should Assessment Results Be Attached to GitHub Releases?

### Recommendation: **YES for Tagged Core App Releases (`v1.x.y`), with Explicit Scope Framing**

| Event | Attach to GitHub Release? | Artifact Retention | Rationale |
| :--- | :--- | :--- | :--- |
| **Pull Requests & `main` Pushes** | No (Workflow Artifacts only) | 30 days (`actions/upload-artifact`) | Provides per-PR regression evidence without cluttering Releases. |
| **Tagged Core App Releases (`v1.x.y`)** | **Yes** (`component-definition.json`, `assessment-results-v1.x.y.json`, `SHA256SUMS`) | Permanent (Release Assets) | Regulated adopters pinning a release tag receive immutable, hash-verified build/static-analysis provenance alongside the release notes. |
| **Customer-Specific POA&M / SSP** | **No** | Never published upstream | Upstream cannot attest to a customer's live GCP project, IAM groups, or org policies. |

### Required Framing on Release-Attached AR Artifacts

Every generated `assessment-results.json` explicitly tags `props[name="assessment-scope", value="ci-build-time-and-static-analysis"]` and states in `results[0].description` that it represents **upstream software & IaC build-time verification**, not a runtime scan of the deploying organization's GCP environment.

### Blueprint for Release Workflow Integration (Follow-Up Workflow PR)

When wiring AR publishing into a future release workflow (kept outside this spike PR to avoid unnecessary workflow edits):

```yaml
# Sketch for a SHA-pinned release job triggered on Core App release tags (v1.*.*):
# 1. Run core security pytest (--junitxml=artifacts/core-security-junit.xml)
# 2. Run OSCAL drift pytest (--junitxml=artifacts/oscal-compliance-junit.xml)
# 3. Run Checkov with deploy/terraform/.checkov.yaml (JUnit + SARIF)
# 4. Generate assessment-results-${TAG}.json via scripts/oscal/generate_assessment_results.py
# 5. Validate against SHA-256-verified NIST v1.1.3/oscal_assessment-results_schema.json
# 6. Compute SHA256SUMS and upload component-definition.json + assessment-results-${TAG}.json
#    to the GitHub Release via `gh release upload "${TAG}" ...`.
```

---

## 4. Mapping Beads (`bd`) & Checkov SARIF Advisories to OSCAL POA&M Without Duplicating State

### Golden Rule: Single Source of Truth

**Beads (`bd` on Dolt) remains the sole authoritative issue tracker** for security and compliance remediation work. Any OSCAL Plan of Action and Milestones (`plan-of-action-and-milestones.json`) artifact MUST be **projected read-only** from `bd list --json` + `deploy/terraform/.checkov.yaml`, never hand-maintained in parallel.

### Distinguishing Accepted Deviations vs. True POA&M Items

Not every Checkov `soft-fail-on` SARIF entry represents an open vulnerability:

1. **Intentional Architecture / Platform Deviations (NOT POA&M items):**
   - GKE Autopilot defaults enforced or forbidden by GCP (`CKV_GCP_12`, `CKV_GCP_13`, `CKV_GCP_61`, `CKV_GCP_69`) and provider-level `default_labels` (`CKV_GCP_21`).
   - Terraform Registry semver module pinning (`CKV_TF_1`, already covered by `CKV_TF_2`).
   - Intentional reference-architecture defaults (`CKV_GCP_62` Cloud Audit Logs vs. legacy log buckets, `CKV_GCP_78` lifecycle-expired media buckets, `CKV_GCP_84` GMEK default vs. optional CMEK).
   - **Handling:** Documented with rationale in `deploy/terraform/.checkov.yaml` and preserved in SARIF/AR `EXAMINE` observations as accepted deviations.

2. **True Open Hardening Backlog Items (Tracked in `bd` → Projected to OSCAL POA&M):**
   - `Dockerfile` non-root `USER` directive (`ac-6`).
   - Project-scoped `creative_studio_sa_token_creator` IAM tightening to runtime SA resource (`ac-6`, `CKV_GCP_41`/`CKV_GCP_49`).
   - `gmcs-eay` — GKE Terraform root parity for `APP_ENV` / `REQUIRE_AUTHENTICATED_USER` / `IAP_JWT_AUDIENCE` (`ia-2`, draft PR #1926).
   - `gmcs-puc` — Governance model for `SHARED_LIBRARY` (`ac-3`).
   - GKE container `securityContext` & `NET_RAW` drop (`ac-6`, `CKV_K8S_28..30`).

### Field-Level Mapping Convention (`bd` → OSCAL POA&M)

Tag POA&M-eligible beads with labels `security` + `poam` (and optionally note the SP 800-53 control ID in the description/metadata, e.g., `oscal-control: ac-6`):

| `bd` Field | OSCAL POA&M Target (`plan-of-action-and-milestones`) | Rule |
| :--- | :--- | :--- |
| `id` (e.g., `gmcs-eay`) | `poam-items[].props[name="beads-id"]` + deterministic UUIDv5 namespace | Stable ID across exports; zero manual UUID drift |
| `title` | `poam-items[].title` and `risks[].title` | Direct projection |
| `description` | `poam-items[].description` and `risks[].description` | Direct projection |
| `status` (`open`, `in_progress`, `blocked`, `closed`) | `risks[].status` (`open` → `open`, `in_progress` → `remediating`, `blocked` → `investigating`, `closed` → `closed`) | Lifecycle stays authoritative in `bd` |
| `priority` (`P0`–`P4`) | `risks[].characterizations[].facets[name="likelihood"/"impact"]` (`P0`/`P1` → `high`, `P2` → `moderate`, `P3`/`P4` → `low`) | Consistent severity normalization |
| `labels` (`security`, `poam`, `oscal`) | Filter predicate (`security` + `poam` selects POA&M items) | Excludes unrelated feature/UI beads |
| `external_ref` (e.g., `gh-2217`) | `poam-items[].links[rel="related"]` | Traceability to public GitHub issues/PRs |

---

## 5. Next Steps

1. **Starlight Documentation (`gmcs-p0a.7`):** Document the live CI evidence pipeline, `generate_assessment_results.py` usage, release attachment policy, and `bd` → POA&M workflow in Astro Starlight alongside `core/compliance.md`.
2. **Optional Release Workflow PR:** Wire `scripts/oscal/generate_assessment_results.py` + NIST `v1.1.3` schema validation into a tagged Core App release workflow once the team cuts the next Core release (`v1.28.0+`).
