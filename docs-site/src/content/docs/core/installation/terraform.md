---
title: 'Terraform Installation'
---

GenMedia Creative Studio can be easily deployed to Google Cloud using the provided Terraform configuration.

## Prerequisites
- [Terraform](https://www.terraform.io/downloads.html) installed
- [Google Cloud SDK (gcloud)](https://cloud.google.com/sdk/docs/install) installed

## Deployment Steps

The Cloud Run Terraform root lives in `deploy/terraform/cloudrun`. Run the
commands from that directory:

```bash
gcloud auth application-default login
cd deploy/terraform/cloudrun
terraform init
terraform plan
terraform apply
```

## Deploying to multiple projects / environments

Service accounts are created at **project scope**, so the same `account_id` (e.g., `service-creative-studio`) yields a distinct SA per project — there is no cross-project name collision at the GCP level. What must be isolated is **Terraform state**.

The GCS backend in `deploy/terraform/cloudrun/backend.tf` uses a fixed `prefix = "creative-studio/prod"`. If you reuse the same state bucket **and** prefix for two projects, both deployments share state and one will apply against the other project's resources (for example, an `iam.serviceaccounts.actAs` denial referencing an SA in a different project).

To deploy into multiple projects, isolate the state per environment using any one of:

- A **different state bucket** per project (`terraform init -backend-config="bucket=..."`), or
- A **different `prefix`** per project (`terraform init -backend-config="prefix=creative-studio/<env>"`), or
- Separate **Terraform workspaces** (`terraform workspace new <env>`).

## Static Compliance & OSCAL Mapping

All Terraform modules under `deploy/terraform/` are continuously scanned on pull requests by `Terraform Compliance CI` (Checkov built-in GCP/Kubernetes rules plus custom NIST SP 800-53 policies `CKV_GMCS_GCP_1..5` defined in `deploy/terraform/policies/` and configured in `deploy/terraform/.checkov.yaml`).

- See **[Compliance & OSCAL](/genmedia-creative-studio/core/compliance/)** for the full Terraform control-to-code mapping, shared responsibility boundaries, and SSP import instructions.
- See **[Assessment Results & POA&M](/genmedia-creative-studio/core/assessment-results/)** for downloading Checkov JUnit XML / SARIF artifacts, generating OSCAL `v1.1.3` `assessment-results.json`, and triaging `soft-fail-on` baseline deviations vs. open POA&M items.
