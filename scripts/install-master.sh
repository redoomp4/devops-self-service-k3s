#!/usr/bin/env bash
set -euo pipefail

# Reproducible installation script for Master VM (Ubuntu 22.04+, no Ansible).
# Usage:
#   NODE_IP=10.10.10.10 FLANNEL_IFACE=enp0s8 ./scripts/install-master.sh

NODE_IP="${NODE_IP:-10.10.10.10}"
FLANNEL_IFACE="${FLANNEL_IFACE:-enp0s8}"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"

echo "[1/7] Installing base packages, Docker, and Nginx..."
sudo apt-get -o Acquire::ForceIPv4=true update -qq
sudo apt-get -o Acquire::ForceIPv4=true install -y -qq curl ca-certificates gnupg docker.io nginx python3
sudo systemctl enable --now docker nginx
sudo usermod -aG docker "$USER"

echo "[2/7] Installing K3s Server bound to ${NODE_IP} (${FLANNEL_IFACE})..."
curl -sfL https://get.k3s.io | INSTALL_K3S_EXEC="server --node-ip=${NODE_IP} --advertise-address=${NODE_IP} --flannel-iface=${FLANNEL_IFACE} --write-kubeconfig-mode=644" sh -

mkdir -p "$HOME/.kube"
sudo cp /etc/rancher/k3s/k3s.yaml "$HOME/.kube/config"
sudo chown "$USER:$USER" "$HOME/.kube/config"
chmod 600 "$HOME/.kube/config"

echo "[3/7] Creating namespaces (dev, production, monitoring)..."
for NS in dev production monitoring; do
  kubectl create namespace "$NS" --dry-run=client -o yaml | kubectl apply -f -
done

echo "[4/7] Installing GitLab Runner & Tailscale..."
curl -4fsSL "https://packages.gitlab.com/install/repositories/runner/gitlab-runner/script.deb.sh" | sudo bash
sudo apt-get -o Acquire::ForceIPv4=true install -y -qq gitlab-runner
sudo usermod -aG docker gitlab-runner
curl -4fsSL https://tailscale.com/install.sh | sh

echo "[5/7] Deploying Monitoring Stack (Prometheus, Node Exporter, KSM, Grafana, Alertmanager)..."
kubectl apply -f "$ROOT_DIR/monitoring/prometheus.yaml"
kubectl apply -f "$ROOT_DIR/monitoring/node-exporter.yaml"
kubectl apply -f "$ROOT_DIR/monitoring/kube-state-metrics.yaml"
kubectl apply -f "$ROOT_DIR/monitoring/grafana.yaml"
echo "NOTE: Create secret 'alertmanager-telegram' in 'monitoring' and edit chat_id in monitoring/alertmanager.yaml before applying it."

echo "[6/7] Installing Hermes Bot systemd unit..."
mkdir -p "$HOME/hermes-devops-center"
cp -n "$ROOT_DIR/hermes-devops-center/"* "$HOME/hermes-devops-center/" || true
sudo cp "$ROOT_DIR/hermes-devops-center/hermes-bot.service" /etc/systemd/system/hermes-bot.service
sudo systemctl daemon-reload

echo "[7/7] Master base installation complete!"
echo "Next manual steps (never store credentials in git):"
echo "  1. Run 'sudo tailscale up' and get Tailscale IP."
echo "  2. Run 'sudo gitlab-runner register' (executor: shell)."
echo "  3. Fill '$HOME/hermes-devops-center/.env' from '.env.example' and run 'sudo systemctl enable --now hermes-bot'."
echo "  4. Create 'alertmanager-telegram' secret and apply monitoring/alertmanager.yaml."
echo "  5. Join Worker node using ./scripts/install-worker.sh with token from /var/lib/rancher/k3s/server/node-token."
