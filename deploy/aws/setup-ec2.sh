#!/usr/bin/env bash
set -euo pipefail

# Bootstrap FasalMitra AI on an AWS EC2 Free Tier Ubuntu instance (t2.micro / t3.micro).
# Usage: sudo bash deploy/aws/setup-ec2.sh

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/../.." && pwd)"
COMPOSE_FILE="${SCRIPT_DIR}/docker-compose.ec2.yml"

echo "==> 1/5 Ensuring 2 GB swap is active for 1 GB RAM Free Tier safety..."
if ! swapon --show | grep -q '/swapfile'; then
  if [ ! -f /swapfile ]; then
    fallocate -l 2G /swapfile || dd if=/dev/zero of=/swapfile bs=1M count=2048
    chmod 600 /swapfile
    mkswap /swapfile
  fi
  swapon /swapfile
  if ! grep -q '^/swapfile ' /etc/fstab; then
    echo '/swapfile none swap sw 0 0' >> /etc/fstab
  fi
fi

echo "==> 2/5 Installing Docker and Compose plugin..."
if ! command -v docker >/dev/null 2>&1; then
  apt-get update -y
  apt-get install -y ca-certificates curl
  curl -fsSL https://get.docker.com | sh
fi
systemctl enable --now docker

if ! docker compose version >/dev/null 2>&1; then
  apt-get update -y
  apt-get install -y docker-compose-plugin
fi

echo "==> 3/5 Preparing .env and HTTPS domain..."
ENV_FILE="${REPO_ROOT}/.env"
if [ ! -f "${ENV_FILE}" ]; then
  cp "${REPO_ROOT}/.env.example" "${ENV_FILE}"
  echo "Created ${ENV_FILE} from .env.example — fill LYZR_API_KEY, LYZR_AGENT_ID, DATA_GOV_API_KEY."
fi

TOKEN=$(curl -s -m 2 -X PUT "http://169.254.169.254/latest/api/token" -H "X-aws-ec2-metadata-token-ttl-seconds: 21600" || true)
PUBLIC_IP=""
if [ -n "${TOKEN}" ]; then
  PUBLIC_IP=$(curl -s -m 2 -H "X-aws-ec2-metadata-token: ${TOKEN}" "http://169.254.169.254/latest/meta-data/public-ipv4" || true)
fi

if [ -n "${PUBLIC_IP}" ] && ! grep -q '^APP_DOMAIN=' "${ENV_FILE}"; then
  echo "APP_DOMAIN=${PUBLIC_IP}.sslip.io" >> "${ENV_FILE}"
  echo "Configured automatic HTTPS domain: https://${PUBLIC_IP}.sslip.io"
fi

echo "==> 4/5 Pulling FasalMitra container image from GHCR..."
if ! docker compose --env-file "${ENV_FILE}" -f "${COMPOSE_FILE}" pull; then
  echo "Pull failed. Make sure the GHCR package ghcr.io/rite9717/fasalmitra-ai is Public (GitHub -> Packages -> Package settings -> Change visibility -> Public), or run 'docker login ghcr.io' first, then re-run this script."
  exit 1
fi

echo "==> 5/5 Starting FasalMitra AI + Caddy HTTPS proxy..."
docker compose --env-file "${ENV_FILE}" -f "${COMPOSE_FILE}" up -d

echo ""
echo "Done! Check status with:"
echo "  docker compose --env-file ${ENV_FILE} -f ${COMPOSE_FILE} ps"
echo "Health check:"
echo "  curl -fsS http://127.0.0.1:8000/health"
if [ -n "${PUBLIC_IP}" ]; then
  echo "App URL (Wait ~20s for Let's Encrypt cert):"
  echo "  https://${PUBLIC_IP}.sslip.io"
fi
