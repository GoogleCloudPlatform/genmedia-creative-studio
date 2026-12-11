---
title: "Compliance & OSCAL"
description: "How to import GenMedia Creative Studio's NIST OSCAL Component Definition into an enterprise SSP, shared responsibility boundaries across Cloud Run and GKE, NIST SP 800-53 Rev 5 control mappings, and NIST AI RMF alignment."
---

GenMedia Creative Studio publishes a machine-readable **[NIST OSCAL](https://pages.nist.gov/OSCAL/learn/) v1.1.3 Component Definition** at [`compliance/oscal/component-definition.json`](https://github.com/GoogleCloudPlatform/genmedia-creative-studio/blob/main/compliance/oscal/component-definition.json) so enterprise and regulated Google Cloud adopters (FedRAMP, Assured Workloads, SOC 2, ISO 27001, internal ATO) can import the application's implemented security controls directly into their own System Security Plan (SSP).

![OSCAL 3-Layer Stack and Shared Responsibility Boundary](./assets/diagrams/core-oscal-compliance-light.webp)

---

## Why a Component Definition (and Not a Full SSP)?

Because GenMedia Creative Studio is deployed by each organization into its **own Google Cloud project** (on Cloud Run or GKE Autopilot), the upstream repository does not own any customer's authorization boundary, IAM group membership, DNS domain, or organizational incident response plan.

In the NIST OSCAL 3-layer architecture:

1. **Control Layer:** Defines baselines such as the pinned NIST SP 800-53 Rev 5 OSCAL Catalog (`usnistgov/oscal-content@v1.3.0`) and NIST AI RMF 1.0 governance categories.
2. **Implementation Layer:** GenMedia Creative Studio ships a reusable **Component Definition** containing two components — the **Core Application (`software`)** and **Terraform Deployment Modules (`service`)** — which your compliance team imports into your organization's **System Security Plan (SSP)** alongside Google Cloud's inherited controls and your local configuration parameters.
3. **Assessment Layer:** Automated GitHub Actions workflows continuously test those controls and emit machine-readable **JUnit XML** and **SARIF 2.1.0** artifacts that transform into NIST OSCAL `v1.1.3` **Assessment Results (AR)** and **POA&M** projections (see **[Assessment Results & POA&M](/genmedia-creative-studio/core/assessment-results/)**).

---

## Shared Responsibility Matrix

Every control in `compliance/oscal/component-definition.json` explicitly tags responsibility (`application`, `iac`, `shared`, `platform-inherited`, or `customer-configured`) and `implementation-status` (`implemented`, `partial`, or `inherited`).

| Security Domain | Core App Implemented (`software`) | Terraform Provisioned (`service`) | GCP Inherited (`cloud-provider`) | Customer Configured (`customer`) |
| :--- | :--- | :--- | :--- | :--- |
| **Identity & Authentication (`ia-2`, `ia-5`, `ia-8`)** | Cryptographic ES256 IAP JWT verification (`common/verified_identity.py`), Cloud Tasks OIDC verification (`common/task_auth.py`), startup fail-fast guards against mock auth (`validate_identity_config`, `validate_serving_environment`), ASGI→WSGI header stripping (`common/identity.py`) | Cloud Run `APP_ENV`, `REQUIRE_AUTHENTICATED_USER="true"`, deterministic `IAP_JWT_AUDIENCE` + `terraform_data` fail-closed preconditions; GKE Autopilot + Workload Identity pool | IAP edge authentication & signing-key rotation, Google Identity MFA/SSO, Cloud Tasks OIDC issuance, keyless IAM `signBlob` | Non-local `var.environment` (`staging`/`prod`), IAP IAM groups (`roles/iap.httpsResourceAccessor`), OAuth consent, optional external IdPs |
| **Access Control & Tenancy (`ac-3`, `ac-6`)** | Server-side Firestore ownership & read authz (`common/authz.py`), fail-closed GCS bucket allowlist on `/media`, `/api/get_signed_url`, `/api/convert_to_gif` (`common/storage.py`), `EDIT_IMAGES_ENABLED=false` route gating, read-only `devstorage.read_only` signed URLs | Dedicated runtime & build SAs (`modules/iam/main.tf`), CEL-scoped `roles/datastore.user`, GCS `public_access_prevention="enforced"` & UBLA, Cloud Run internal-LB/IAP ingress, GKE Workload Identity & `BackendConfig` IAP | Cloud Run gVisor & GKE Autopilot container isolation, IAM & CEL policy enforcement, GCS uniform ACL enforcement | `SHARED_LIBRARY` tenancy policy (`true` shared read-only vs. `false` owner-only), minimal `deployer_members`, periodic IAM access recertification |
| **Transport, CSRF & CORS (`sc-8`, `sc-23`)** | HSTS (`max-age=31536000; includeSubDomains`) & CSP (`main.py`, `common/http_security.py`), literal `Host`/`X-Forwarded-Host` allowlist (`HostAllowlistMiddleware`), default-off CORS rejecting `"*"`, `HttpOnly` + `SameSite=Lax` cookies, cross-identity session rotation | External HTTPS LB (`ssl=true`, `https_redirect=true`, Google-managed cert), GKE `ManagedCertificate` CRD, automatic `ALLOWED_HOSTS` & `CORS_ALLOWED_ORIGINS` wiring | TLS 1.2/1.3 termination at Google Front End / Cloud Run, managed certificate renewal, encrypted Google backbone transport | Custom domain DNS A-records (`var.domain`), optional custom TLS policies or Cloud Armor WAF rules |
| **Data Protection, Keys & Backup (`sc-12`, `sc-28`, `cp-9`)** | No static service-account keys or hardcoded secrets; short-lived V4 signed URLs (15 min API / 60 min display) | Firestore Point-in-Time Recovery (`POINT_IN_TIME_RECOVERY_ENABLED`) & delete protection (`enable_data_deletion=false`), GCS `force_destroy=false` & lifecycle age, Secret Manager containers + per-secret IAM without authoring secret values in state | AES-256 encryption at rest (GCS, Firestore, Artifact Registry, Secret Manager), 7-day Firestore PITR retention, multi-zone durability | Loading Secret Manager payloads out-of-band, optional Cloud KMS CMEK, scheduled long-term Firestore exports & restore drills |
| **Audit & Error Hygiene (`au-3`, `si-11`)** | Outermost `X-Correlation-ID` sanitization & propagation (`main.py`), generic sanitized 500 JSON responses & non-oracle 404s in deployed envs (`public_error_body`), structured telemetry & auth-failure logs | Load Balancer HTTP access logging (`log_config.enable=true`) | Cloud Logging ingestion, Admin Activity Audit Logs | Enabling Data Access Audit Logs, log retention windows, SIEM export sinks |
| **Least Functionality & Supply Chain (`cm-7`, `cm-8`, `sa-10`, `si-2`)** | Locked `uv.lock` with explicit security floors (`pyproject.toml`), `.dockerignore`/`.gcloudignore` build exclusions, Renovate (`renovate.json`), SHA-pinned CI workflows | 16 canonical GCP APIs (`modules/project-services/variables.tf` synced with `deploy/scripts/apis.txt`), `containerscanning.googleapis.com` + Artifact Registry scanning `INHERITED`, GKE managed `release_channel` | Artifact Analysis OS/package CVE scanning, Cloud Run & GKE Autopilot managed runtime/node patching | GCP Organization Policies (`gcp.restrictServiceUsage`), container rebuild/redeployment cadence, branch protection in enterprise mirrors |

---

## Importing into an Enterprise SSP (Cloud Run & GKE)

### 1. Reference the Component Definition in Your SSP

Download or pin `compliance/oscal/component-definition.json` from a tagged release and import it in your OSCAL System Security Plan (`system-security-plan.import-profile` / `system-implementation` / `control-implementation`) using your compliance toolchain (`oscal-cli`, `compliance-trestle`, or your GRC platform):

```bash
# Validate locally against the official NIST OSCAL v1.1.3 JSON Schema
curl -fsSLO https://github.com/usnistgov/OSCAL/releases/download/v1.1.3/oscal_component_schema.json
uvx --from check-jsonschema check-jsonschema \
  --schemafile oscal_component_schema.json \
  compliance/oscal/component-definition.json

# Or verify structural integrity and control-to-code drift with pytest
uv run pytest test/test_oscal_compliance.py -v
```

### 2. Complete Deployment-Specific Customer Parameters

Whether deploying to **Cloud Run** ([Deployment Guide](/genmedia-creative-studio/core/installation/deploy/)) or **GKE Autopilot** ([GKE Guide](/genmedia-creative-studio/core/installation/gke/)), record your organization's values for the customer-configured parameters documented in the Component Definition:

- **Cloud Run (LB + IAP or Native Cloud Run IAP):** Verify `var.environment` is non-local (`staging` / `prod`), `enable_data_deletion = false`, `use_lb` matches your ingress topology, and `ALLOWED_HOSTS`, `IAP_JWT_AUDIENCE`, and `REQUIRE_AUTHENTICATED_USER="true"` are populated by `deploy/terraform/cloudrun/main.tf`.
- **GKE Autopilot:** Confirm Autopilot (`enable_autopilot = true`), Workload Identity (`workload_pool = "<project>.svc.id.goog"`), and `BackendConfig` IAP (`enable_iap = true`). Note the tracked GKE parity item below (`gmcs-eay`) for wiring `APP_ENV`, `REQUIRE_AUTHENTICATED_USER`, and `IAP_JWT_AUDIENCE` in `deploy/terraform/gke/main.tf`.
- **Tenancy & Access:** Explicitly document your `SHARED_LIBRARY` choice (`true` for shared read-only team library vs. `false` for strict owner-only read isolation) and your `roles/iap.httpsResourceAccessor` group bindings.
- **Leveraged Platform Controls:** Link your SSP's leveraged authorization entries to [Google Cloud Compliance](https://cloud.google.com/security/compliance) (FedRAMP, Assured Workloads, SOC 2, ISO 27001) rather than rewriting GCP physical or infrastructure narratives.

---

## NIST SP 800-53 Rev 5 Control-to-Code Matrix

### Core Application (`software` — 13 Controls)

| Control ID | Family | Status / Scope | Primary Source Files | Continuous CI Verification |
| :--- | :--- | :--- | :--- | :--- |
| `ia-2` | Identification & Authentication | Partial / Shared | `common/verified_identity.py`, `common/identity.py`, `main.py`, `config/default.py` | `test_verified_identity.py`, `test_identity.py` (`python-tests.yml`) |
| `ia-5` | Authenticator Management | Partial / Shared | `main.py`, `common/utils.py`, `common/task_auth.py` | `test_signed_url_endpoint.py`, `test_signed_display_urls.py` (`python-tests.yml`) |
| `ia-8` | Service-to-Service Auth | Implemented / Shared | `common/task_auth.py`, `common/tasks.py`, `routers/veo_router.py` | `test_veo_thumbnail_authz.py`, `test_veo_router_authz.py` (`python-tests.yml`) |
| `ac-3` | Access Enforcement | Partial / Shared | `common/authz.py`, `common/metadata.py`, `common/storage.py`, `main.py`, `routers/veo_router.py` | `test_authz_ownership.py`, `test_read_authz.py`, `test_library_tenancy.py`, `test_media_chooser_authz.py`, `test_media_proxy_bucket_allowlist.py`, `test_convert_to_gif_authz.py` (`python-tests.yml`) |
| `ac-6` | Least Privilege | Partial / Shared | `config/default.py`, `main.py`, `Dockerfile` | `test_authz_ownership.py`, `test_signed_url_endpoint.py` (`python-tests.yml`) |
| `sc-8` | Transmission Confidentiality | Partial / Shared | `common/http_security.py`, `main.py` | `test_http_security.py` (`python-tests.yml`) |
| `sc-23` | Session Authenticity | Partial / Shared | `common/http_security.py`, `main.py`, `common/storage.py` | `test_host_header_csrf.py`, `test_cors_policy.py`, `test_authz_ownership.py` (`python-tests.yml`) |
| `si-11` | Error Handling | Implemented / App | `common/http_security.py`, `main.py` | `test_http_security.py`, `test_signed_url_endpoint.py`, `test_media_proxy_bucket_allowlist.py` (`python-tests.yml`) |
| `au-3` | Audit Record Content | Partial / Shared | `common/http_security.py`, `common/analytics.py`, `main.py` | `test_http_security.py`, `test_telemetry.py` (`python-tests.yml`) |
| `cm-7` | Least Functionality | Partial / Shared | `deploy/scripts/apis.txt`, `.dockerignore`, `.gcloudignore` | `test_build_context_ignores.py` (`python-tests.yml`), API parity (`terraform-compliance.yml`, `oscal-validation.yml`) |
| `cm-8` | Component Inventory | Partial / Shared | `pyproject.toml`, `uv.lock`, `config/default.py`, `config/gemini_image_models.py` | `test_gemini_image_models.py`, `test_default_models.py`, `test_imagen_models.py`, `test_omni.py` (`python-tests.yml`), `oscal-validation.yml` |
| `sa-10` | Developer Config Mgmt | Implemented / App | `.github/workflows/python-tests.yml`, `terraform-compliance.yml`, `oscal-validation.yml` | `check_action_pins`, `zizmor`, `Google GitHub Admin: Actions Security` |
| `si-2` | Flaw Remediation | Partial / Shared | `renovate.json`, `pyproject.toml` | `python-tests.yml`, Renovate PR gates |

### Terraform Deployment Modules (`service` — 9 Controls)

| Control ID | Family | Status / Scope | Primary Terraform Modules | Hard-Enforced Checkov CI Gates (`terraform-compliance.yml`) |
| :--- | :--- | :--- | :--- | :--- |
| `ac-3` | Access Enforcement | Partial / Shared | `modules/data-stores/main.tf`, `modules/cloud-run-service/main.tf`, `modules/networking-lb/main.tf`, `modules/artifact-registry/main.tf`, `modules/gke-workload/main.tf` | `CKV_GCP_114`, `CKV_GCP_28`, `CKV_GCP_29`, `CKV_GCP_101`, `CKV_GCP_102` |
| `ac-6` | Least Privilege | Partial / Shared | `modules/iam/main.tf`, `modules/cloud-run-service/main.tf`, `modules/secret-manager/main.tf`, `modules/gke-workload/main.tf` | `CKV_GMCS_GCP_2` (Firestore CEL IAM), `CKV_GMCS_GCP_3` (Cloud Run SA), `CKV_GCP_117`, `CKV_GCP_42`, `CKV_GCP_46` |
| `ia-2` | Identification & Auth | Partial / Shared | `cloudrun/main.tf`, `modules/gke-cluster/main.tf` | `CKV_GMCS_GCP_4` (GKE Autopilot + Workload Identity) |
| `sc-8` | Transmission Confidentiality | Partial / Shared | `modules/networking-lb/main.tf`, `modules/gke-workload/main.tf` | `terraform-compliance.yml` |
| `sc-12` | Cryptographic Keys & Secrets | Partial / Shared | `modules/secret-manager/main.tf`, `modules/cloud-run-service/main.tf` | `terraform-compliance.yml` |
| `sc-28` | Protection at Rest | Partial / Shared | `modules/data-stores/main.tf` | `CKV_GCP_29`, `CKV_GCP_114` |
| `cp-9` | System Backup | Partial / Shared | `modules/data-stores/main.tf`, `environments/prod.tfvars` | `CKV_GMCS_GCP_1` (Firestore PITR) |
| `si-2` | Flaw Remediation | Partial / Shared | `modules/artifact-registry/main.tf`, `modules/project-services/variables.tf`, `modules/gke-cluster/main.tf` | `CKV_GMCS_GCP_5` (Artifact Registry vuln scanning) |
| `cm-7` | Least Functionality | Implemented / IaC | `modules/project-services/variables.tf`, `modules/cloud-run-service/main.tf`, `deploy/scripts/apis.txt` | `test_oscal_compliance.py` (`oscal-validation.yml`), API parity check (`terraform-compliance.yml`) |

---

## NIST AI RMF 1.0 Alignment

Beyond traditional NIST SP 800-53 controls, GenMedia Creative Studio encodes its generative AI guardrails (detailed in **[Responsible AI & Safety Alignment](/genmedia-creative-studio/core/responsible-ai/)**) directly inside [`compliance/oscal/component-definition.json`](https://github.com/GoogleCloudPlatform/genmedia-creative-studio/blob/main/compliance/oscal/component-definition.json) using schema-valid OSCAL v1.1.3 custom properties under the **`https://nist.gov/ai-rmf`** namespace (`name: "ai-rmf-category"`, `class`, `group`, and `remarks`), joined via shared `group` tokens to verified `source-file` pointers and linked to **[NIST AI RMF 1.0 (NIST AI 100-1)](https://www.nist.gov/itl/ai-risk-management-framework)** and `docs-site/src/content/docs/core/responsible-ai.md` in `back-matter`.

| AI RMF Function & Subcategory | OSCAL `group` Token | Implemented GenMedia Creative Studio Capabilities | Verified Codebase & Evidence Pointers |
| :--- | :--- | :--- | :--- |
| **GOVERN** — `GOVERN-1.2` | `ai-rmf-model-registry` | Curated, version-controlled model registries with explicit capability schemas, deprecation paths, and `supports_c2pa` / `supports_person_generation_filter` flags (also cross-walked onto SP 800-53 `cm-8`). | `config/veo_models.py`, `config/gemini_image_models.py`, `config/imagen_models.py`, `config/omni_models.py`, `config/lyria_models.py`, `config/gemini_tts.py`, `test/test_gemini_image_models.py`, `test/test_default_models.py`, `test/test_imagen_models.py`, `test/test_omni.py` |
| **GOVERN** — `GOVERN-1.5` | `ai-rmf-governance` | Documented Responsible AI contributor guardrails prohibiting disabled safety filters on user-facing paths, preserving MST CC-BY-4.0 attribution and C2PA manifests, and delineating shared AI governance boundaries. | `docs-site/src/content/docs/core/responsible-ai.md` |
| **MAP** — `MAP-1.1` | `ai-rmf-intended-use` | Explicit per-workflow `person_generation` policy boundaries: conservative `allow_adult` defaults across Veo, Character Consistency, Motion Portraits, and Storyboarder, and hardcoded `dont_allow` on architectural Interior Design walkthroughs. | `state/veo_state.py`, `models/veo.py`, `components/veo/generation_controls.py`, `models/character_consistency.py`, `models/storyboard_video.py`, `models/workflow_video.py`, `pages/portraits.py`, `test/test_workflow_video.py` |
| **MAP** — `MAP-2.3` | `ai-rmf-inclusive-representation` | Inclusive virtual model taxonomy incorporating the 10-point **Monk Skin Tone (MST) Scale** (`MST-1`–`MST-10`, CC BY 4.0 cited), presentation-based gender wording, and neutral geometric silhouette presets uniformly sampled across Virtual Try-On and Starter Pack. | `config/virtual_model_options.json`, `models/virtual_model_generator.py`, `pages/vto.py`, `models/starter_pack.py`, `pages/test_vto_prompt_generator.py`, `test/test_virtual_model_generator.py` |
| **MEASURE** — `MEASURE-2.6` | `ai-rmf-safety-measurement` | Structured RAI error classification (`ErrorCategory.SAFETY_FILTER`, `retryable: False`) separating moderation/recitation blocks from transient errors in analytics logs (cross-walked onto SP 800-53 `au-3`), plus internal quality critique helpers. | `common/error_handling.py`, `common/analytics.py`, `test/test_telemetry.py` |
| **MEASURE** — `MEASURE-2.7` | `ai-rmf-media-provenance` | Locked-on **SynthID** digital watermarking (`imagen_watermark=True` with visible gallery badge) and **C2PA Content Credentials** extraction (`c2pa-python`) rendered via `<content-credentials>` across Gemini Image, Lyria 3, Veo, and Library cards. | `services/c2pa_service.py`, `components/content_credentials/content_credentials.py`, `components/content_credentials/content_credentials.js`, `components/imagen/advanced_controls.py`, `components/imagen/image_output.py`, `models/lyria.py` |
| **MANAGE** — `MANAGE-2.2` | `ai-rmf-safety-controls` | Vertex AI default RAI safety thresholds retained on user-facing generation paths (`BLOCK_NONE` restricted strictly to internal `analyze_audio`/`critique_images` helpers), Imagen `include_rai_reason=True`, VTO `block_low_and_above` default + UI `safety_filter_level` selector, and non-retryable safety-block handling. | `models/gemini.py`, `models/image_models.py`, `models/vto.py`, `pages/vto.py`, `common/error_handling.py` |
| **MANAGE** — `MANAGE-2.4` | `ai-rmf-operational-guardrails` | Centralized model-registry deprecation/fallback routing, feature-flag route gating (`EDIT_IMAGES_ENABLED=false`), and bounded media/compute caps (`GIF_MAX_SOURCE_MB`, `GIF_MAX_DURATION_S`, Cloud Run `max_instance_count` and timeouts; cross-walked onto SP 800-53 `cm-7`). | `config/default.py`, `config/veo_models.py`, `deploy/terraform/modules/cloud-run-service/main.tf`, `test/test_veo_deprecated_model_fallback.py` |

`test/test_oscal_compliance.py` verifies on every pull request that all four NIST AI RMF 1.0 functions (`GOVERN`, `MAP`, `MEASURE`, `MANAGE`), their `https://nist.gov/ai-rmf` namespace tags, every paired `source-file` pointer, and `.github/workflows/oscal-validation.yml` trigger coverage remain valid and present on disk.

---

## Continuous CI Verification & Open POA&M Transparency

Three GitHub Actions workflows continuously validate the claims in `compliance/oscal/component-definition.json` and publish machine-readable artifacts (30-day retention). For step-by-step instructions on downloading these CI artifacts, generating schema-valid OSCAL `v1.1.3` `assessment-results.json` via `scripts/oscal/generate_assessment_results.py`, and projecting Beads (`bd`) issues to OSCAL POA&M without duplicating state, see **[Assessment Results & POA&M](/genmedia-creative-studio/core/assessment-results/)**.

1. **`Python Tests CI` (`.github/workflows/python-tests.yml`):** Executes all 25 core, security, and Responsible AI unit test suites (369 tests) and uploads `python-security-junit-report` (`core-security-junit.xml`).
2. **`Terraform Compliance CI` (`.github/workflows/terraform-compliance.yml`):** Enforces `apis.txt` ↔ Terraform parity and runs Checkov with `deploy/terraform/.checkov.yaml` and custom policies `CKV_GMCS_GCP_1..5`, uploading `terraform-compliance-reports` (`terraform-compliance-junit.xml` + `terraform-compliance.sarif`).
3. **`OSCAL Compliance Validation CI` (`.github/workflows/oscal-validation.yml`):** Validates `compliance/oscal/component-definition.json` against the SHA-256-verified official NIST OSCAL v1.1.3 JSON Schema (`check-jsonschema`) and runs `test/test_oscal_compliance.py` + `test/test_oscal_assessment_results.py` drift and generator tests, uploading `oscal-validation-junit-report`.

### Tracked Open Hardening Items (POA&M Candidates)

To avoid overstating compliance posture, `compliance/oscal/component-definition.json` and `deploy/terraform/.checkov.yaml` (`soft-fail-on`) transparently preserve open hardening candidates for downstream POA&M tracking:

- **Non-root container user (`ac-6`):** Root `Dockerfile` does not yet declare a non-root `USER` directive (mitigated in part by Cloud Run gVisor / GKE Autopilot isolation).
- **Project-scoped `roles/iam.serviceAccountTokenCreator` (`ac-6`):** `creative_studio_sa_token_creator` in `deploy/terraform/modules/iam/main.tf` is currently project-scoped for IAM `signBlob` rather than scoped to the runtime service account resource (retained in Checkov SARIF as `CKV_GCP_41` / `CKV_GCP_49`).
- **GKE identity env-var parity (`ia-2`):** `deploy/terraform/gke/main.tf` does not yet wire `APP_ENV`, `REQUIRE_AUTHENTICATED_USER`, and `IAP_JWT_AUDIENCE` in parity with `deploy/terraform/cloudrun/main.tf` (tracked in `gmcs-eay` / draft PR #1926).
- **Optional enterprise GKE/KMS settings:** Customer-managed KMS keys (`CKV_GCP_84`), private GKE cluster endpoints/nodes (`CKV_GCP_20`, `CKV_GCP_25`, `CKV_GCP_64`), and GKE pod `securityContext` hardening (`CKV_K8S_28..30`) remain visible in Checkov SARIF for deploying organizations to evaluate against their baseline.
