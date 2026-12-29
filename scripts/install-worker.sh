#!/usr/bin/env bash
set -euo pipefail

# Reproducible installation script for Worker VM (Ubuntu 22.04+, no Ansible).
# Usage:
#   MASTER_IP=10.10.10.10 WORKER_IP=10.10.10.20 FLANNEL_IFACE=enp0s8 K3S_TOKEN="<node-token>" ./scripts/install-worker.sh

MASTER_IP="${MASTER_IP:-10.10.10.10}"
WORKER_IP="${WORKER_IP:-10.10.10.20}"
FLANNEL_IFACE="${FLANNEL_IFACE:-enp0s8}"

if [[ -z "${K3S_TOKEN:-}" ]]; then
  echo "ERROR: K3S_TOKEN is required (read /var/lib/rancher/k3s/server/node-token on Master)." >&2
  exit 1
fi

echo "[1/2] Configuring DNS fallback for pod reliability..."
sudo mkdir -p /etc/systemd/resolved.conf.d
printf "[Resolve]\nDNS=8.8.8.8 1.1.1.1\nFallbackDNS=8.8.4.4\n" | sudo tee /etc/systemd/resolved.conf.d/dns-fallback.conf >/dev/null
sudo systemctl restart systemd-resolved

echo "[2/2] Joining K3s Worker (${WORKER_IP} / ${FLANNEL_IFACE}) to Master (${MASTER_IP})..."
curl -sfL https://get.k3s.io | K3S_URL="https://${MASTER_IP}:6443" K3S_TOKEN="${K3S_TOKEN}" INSTALL_K3S_EXEC="agent --node-ip=${WORKER_IP} --flannel-iface=${FLANNEL_IFACE}" sh -

echo "Worker joined successfully. Verify on Master with: kubectl get nodes -o wide"
