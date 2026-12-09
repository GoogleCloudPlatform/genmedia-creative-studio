#!/bin/bash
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

# Automated workflow to deploy Go MCP servers to Google Cloud Run as private
# Streamable HTTP endpoints with application-layer OIDC auth (MCP_AUTH_AUDIENCE)
# and a dedicated least-privilege runtime service account.

set -euo pipefail

# Colors
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[0;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

find_mcp_servers() {
  # Exclude deprecated mcp-imagen-go and library-only mcp-common.
  find . -mindepth 1 -maxdepth 1 -type d -name 'mcp-*-go' ! -name 'mcp-imagen-go' | sed 's|^\./||' | sort
}

check_gcloud() {
  if ! command -v gcloud &> /dev/null; then
    echo -e "${RED}gcloud CLI is not installed.${NC}"
    echo "Please install it from: https://cloud.google.com/sdk/docs/install"
    exit 1
  fi
}

main() {
  check_gcloud

  # Resolve Project ID
  if [[ -z "${GOOGLE_CLOUD_PROJECT:-}" ]] && [[ -n "${PROJECT_ID:-}" ]]; then
    export GOOGLE_CLOUD_PROJECT="${PROJECT_ID}"
  fi

  if [[ -z "${GOOGLE_CLOUD_PROJECT:-}" ]]; then
    echo -e "${YELLOW}GOOGLE_CLOUD_PROJECT not set, retrieving from gcloud config...${NC}"
    GOOGLE_CLOUD_PROJECT=$(gcloud config get-value project 2>/dev/null || true)
    if [[ -z "${GOOGLE_CLOUD_PROJECT}" ]]; then
      echo -e "${RED}ERROR: Could not retrieve GOOGLE_CLOUD_PROJECT. Please set it manually.${NC}"
      echo "Example: export GOOGLE_CLOUD_PROJECT=your-gcp-project-id"
      exit 1
    fi
  fi
  echo -e "${GREEN}Project ID: ${GOOGLE_CLOUD_PROJECT}${NC}"

  # Prompt/Select Region
  read -r -p "Select Deployment Region [us-central1]: " REGION
  REGION=${REGION:-us-central1}
  echo -e "${GREEN}Region: ${REGION}${NC}"

  # Select MCP Server to Deploy
  echo -e "\n${BLUE}Please choose an MCP server to deploy to Cloud Run:${NC}"
  SERVERS=()
  while IFS= read -r srv; do
    [[ -n "${srv}" ]] && SERVERS+=("${srv}")
  done < <(find_mcp_servers)
  select server in "${SERVERS[@]}" "Exit"; do
    case "${server:-}" in
      "Exit")
        echo "Exiting."
        exit 0
        ;;
      "")
        echo -e "${RED}Invalid selection.${NC}"
        ;;
      *)
        SERVER_NAME="${server}"
        break
        ;;
    esac
  done

  APP_VERSION="dev"
  if [[ -f "VERSION" ]]; then
    APP_VERSION=$(tr -d '[:space:]' < VERSION)
  fi
  IMAGE_SUFFIX=$(git rev-parse --short HEAD 2>/dev/null || date -u +%Y%m%d%H%M%S)

  # Dedicated least-privilege runtime service account (avoid defaulting to the
  # broad Compute Engine default SA).
  DEFAULT_SA_NAME="${SERVER_NAME}-sa"
  DEFAULT_SA_EMAIL="${DEFAULT_SA_NAME}@${GOOGLE_CLOUD_PROJECT}.iam.gserviceaccount.com"
  SERVICE_ACCOUNT="${MCP_SERVICE_ACCOUNT:-${DEFAULT_SA_EMAIL}}"
  if [[ -z "${MCP_SERVICE_ACCOUNT:-}" ]]; then
    read -r -p "Runtime Service Account [${DEFAULT_SA_EMAIL}]: " sa_input
    SERVICE_ACCOUNT="${sa_input:-${DEFAULT_SA_EMAIL}}"
  fi

  if ! gcloud iam service-accounts describe "${SERVICE_ACCOUNT}" --project="${GOOGLE_CLOUD_PROJECT}" &>/dev/null; then
    if [[ "${SERVICE_ACCOUNT}" == "${DEFAULT_SA_EMAIL}" ]]; then
      echo -e "${YELLOW}Creating dedicated service account ${SERVICE_ACCOUNT}...${NC}"
      gcloud iam service-accounts create "${DEFAULT_SA_NAME}" \
        --project="${GOOGLE_CLOUD_PROJECT}" \
        --display-name="MCP ${SERVER_NAME} Cloud Run runtime"
    else
      echo -e "${RED}ERROR: Service account ${SERVICE_ACCOUNT} does not exist in ${GOOGLE_CLOUD_PROJECT}.${NC}"
      exit 1
    fi
  fi

  # Resolve expected OIDC audience (MCP_AUTH_AUDIENCE) before deploy so the
  # fail-closed HTTP auth middleware starts cleanly on revision 1.
  AUTH_AUDIENCE="${MCP_AUTH_AUDIENCE:-}"
  if [[ -z "${AUTH_AUDIENCE}" ]]; then
    EXISTING_URL=$(gcloud run services describe "${SERVER_NAME}" \
      --project="${GOOGLE_CLOUD_PROJECT}" \
      --region="${REGION}" \
      --format="value(status.url)" 2>/dev/null || true)
    if [[ -n "${EXISTING_URL}" ]]; then
      AUTH_AUDIENCE="${EXISTING_URL}"
    else
      PROJECT_NUMBER=$(gcloud projects describe "${GOOGLE_CLOUD_PROJECT}" --format="value(projectNumber)")
      DEFAULT_AUDIENCE="https://${SERVER_NAME}-${PROJECT_NUMBER}.${REGION}.run.app"
      read -r -p "OIDC Auth Audience (MCP_AUTH_AUDIENCE) [${DEFAULT_AUDIENCE}]: " aud_input
      AUTH_AUDIENCE="${aud_input:-${DEFAULT_AUDIENCE}}"
    fi
  fi
  echo -e "${GREEN}OIDC Auth Audience: ${AUTH_AUDIENCE}${NC}"

  echo -e "\n${BLUE}Starting deployment for ${SERVER_NAME} (v${APP_VERSION})...${NC}"

  # 1. Verify/Create Artifact Registry Repository
  echo -e "${YELLOW}[1/4] Verifying Artifact Registry repository 'mcp-servers'...${NC}"
  if ! gcloud artifacts repositories describe mcp-servers \
    --project="${GOOGLE_CLOUD_PROJECT}" \
    --location="${REGION}" &>/dev/null; then
    echo "Creating Docker repository 'mcp-servers' in ${REGION}..."
    gcloud artifacts repositories create mcp-servers \
      --project="${GOOGLE_CLOUD_PROJECT}" \
      --repository-format=docker \
      --location="${REGION}" \
      --description="Repository for hosted MCP servers"
  else
    echo -e "${GREEN}Repository 'mcp-servers' already exists.${NC}"
  fi

  # 2. Build Container Image via Cloud Build (immutable versioned tag)
  echo -e "\n${YELLOW}[2/4] Building container image in the cloud via Cloud Build...${NC}"
  IMAGE_TAG="${REGION}-docker.pkg.dev/${GOOGLE_CLOUD_PROJECT}/mcp-servers/${SERVER_NAME}:${APP_VERSION}-${IMAGE_SUFFIX}"

  gcloud builds submit . \
    --project="${GOOGLE_CLOUD_PROJECT}" \
    --config=cloudbuild.yaml \
    --substitutions="_IMAGE=${IMAGE_TAG},_SERVER_NAME=${SERVER_NAME},_VERSION=${APP_VERSION}"
  echo -e "${GREEN}Container image built successfully: ${IMAGE_TAG}${NC}"

  # 3. Deploy to Cloud Run
  # Use a custom '^|^' delimiter so comma-separated allowlists in
  # MCP_AUTH_ALLOWED_SERVICE_ACCOUNTS or MCP_ALLOWED_ORIGINS pass cleanly.
  echo -e "\n${YELLOW}[3/4] Deploying service to Cloud Run (Private, dedicated SA, OIDC auth)...${NC}"
  ENV_VARS="^|^GOOGLE_CLOUD_PROJECT=${GOOGLE_CLOUD_PROJECT}|LOCATION=${REGION}|MCP_AUTH_AUDIENCE=${AUTH_AUDIENCE}"
  if [[ -n "${MCP_AUTH_ALLOWED_SERVICE_ACCOUNTS:-}" ]]; then
    ENV_VARS="${ENV_VARS}|MCP_AUTH_ALLOWED_SERVICE_ACCOUNTS=${MCP_AUTH_ALLOWED_SERVICE_ACCOUNTS}"
  fi
  if [[ -n "${MCP_ALLOWED_ORIGINS:-}" ]]; then
    ENV_VARS="${ENV_VARS}|MCP_ALLOWED_ORIGINS=${MCP_ALLOWED_ORIGINS}"
  fi

  gcloud run deploy "${SERVER_NAME}" \
    --project="${GOOGLE_CLOUD_PROJECT}" \
    --image="${IMAGE_TAG}" \
    --region="${REGION}" \
    --service-account="${SERVICE_ACCOUNT}" \
    --port=8080 \
    --no-allow-unauthenticated \
    --set-env-vars "${ENV_VARS}"

  # Get Service URL
  SERVICE_URL=$(gcloud run services describe "${SERVER_NAME}" \
    --project="${GOOGLE_CLOUD_PROJECT}" \
    --region="${REGION}" \
    --format="value(status.url)")
  echo -e "${GREEN}Cloud Run Service deployed successfully!${NC}"
  echo -e "URL: ${BLUE}${SERVICE_URL}${NC}"
  if [[ "${SERVICE_URL}" != "${AUTH_AUDIENCE}" ]]; then
    echo -e "${YELLOW}Note: Cloud Run reported URL ${SERVICE_URL} while MCP_AUTH_AUDIENCE is ${AUTH_AUDIENCE}.${NC}"
    echo -e "${YELLOW}Pass --audiences=${AUTH_AUDIENCE} when minting ID tokens, or update MCP_AUTH_AUDIENCE if needed.${NC}"
  fi

  # 4. Bind Minimal IAM Roles (Optional)
  echo -e "\n${YELLOW}[4/4] Configuring IAM Roles for ${SERVICE_ACCOUNT}...${NC}"
  read -r -p "Grant Vertex AI User (roles/aiplatform.user) and Storage Object User (roles/storage.objectUser)? (y/N): " grant_iam
  case "${grant_iam}" in
    [yY]|[yY][eE][sS])
      echo "Granting Vertex AI User..."
      gcloud projects add-iam-policy-binding "${GOOGLE_CLOUD_PROJECT}" \
        --member="serviceAccount:${SERVICE_ACCOUNT}" \
        --role="roles/aiplatform.user" >/dev/null

      echo "Granting Storage Object User..."
      gcloud projects add-iam-policy-binding "${GOOGLE_CLOUD_PROJECT}" \
        --member="serviceAccount:${SERVICE_ACCOUNT}" \
        --role="roles/storage.objectUser" >/dev/null

      echo -e "${GREEN}IAM configuration complete.${NC}"
      ;;
    *)
      echo "Skipping IAM bindings configuration."
      ;;
  esac

  echo -e "\n${GREEN}Deployment Complete!${NC}"
  echo -e "To configure this server in Gemini Enterprise, use the following endpoint URL:"
  echo -e "  ${BLUE}${SERVICE_URL}/mcp${NC}\n"
}

main "$@"
