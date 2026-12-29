# DevOps Automation, Monitoring & AI Coding Control Center

> **Self-Service Deployment Platform based on GitLab CI/CD, K3s, Prometheus, Grafana, Alertmanager, Tailscale, Telegram Bot, and AI Coding Agent (`Antigravity CLI`)**

This repository contains the complete, secret-free Infrastructure-as-Code, CI/CD configuration, Kubernetes/K3s manifests, monitoring stack, Telegram Bot + AI Agent orchestrator, documentation, and reproducible installation scripts so the entire platform can be rebuilt on any fresh Ubuntu VM pair (or cloud VM) without paid VPS dependencies or Ansible.

---

## Architecture Overview

```mermaid
flowchart LR
    DEV["Developer"] -->|"Push / Chat Request"| TG["Telegram Bot"]
    OPS["DevOps Engineer"] -->|"Review & Approval Gates"| TG
    TG -->|"Orchestration & Guardrails"| HERMES["Hermes Bot (bot.py)"]
    HERMES -->|"Isolated Coding (ai/*, concurrency=1)"| AGY["Antigravity CLI (agy)"]
    HERMES -->|"REST API (/newrepo, /pipelines, /deploy-prod)"| GL["GitLab Repository & CI/CD"]
    HERMES -->|"kubectl (/status, /pods, /logs, /restart)"| K3S["K3s Cluster (Master + Worker)"]
    GL -->|"8-Stage Pipeline"| RUNNER["GitLab Runner (Shell + Docker)"]
    RUNNER -->|"Build & Push"| REG["Container Registry"]
    RUNNER -->|"Deploy Dev / Manual Prod"| K3S
    K3S -->|"Scrape 15s"| PROM["Prometheus"]
    PROM -->|"Auto-Refresh 10s"| GRAF["Grafana Dashboard"]
    PROM -->|"Alert Rules"| AM["Alertmanager"]
    AM -->|"Realtime Alerts"| TG
    TS["Tailscale + Nginx"] -.->|"Private Access"| K3S
```

---

## Repository Structure

```text
.
├── app/                         # Web app source, Dockerfile, .gitlab-ci.yml & K3s manifests
│   ├── k8s/                     # Deployment (anti-affinity, probes), Service + PDB, HPA (2-4)
│   └── mdwa/                    # Optional multi-stage React Docker build example
├── monitoring/                  # Prometheus, Node Exporter, KSM, Grafana (provisioned), Alertmanager
├── hermes-devops-center/        # Telegram Bot + Antigravity CLI orchestrator (17 commands + tests)
├── nginx/                       # Nginx reverse proxy template for Tailscale/local access
├── scripts/                     # One-command reproducible setup for Ubuntu Master & Worker VMs
└── docs/                        # Audit, architecture, migration/rollback docs & PlantUML diagrams
```

---

## Key Features

- **8-Stage GitLab CI/CD Pipeline (`app/.gitlab-ci.yml`):** `source` → `build` → `test` → `push` → `deploy` (`dev` auto, `production` manual gate) → `verify` → `notify` (Telegram) → `rollback` (`manual`).
- **Lightweight Multi-Node K3s Orchestration:** Runs on resource-constrained VirtualBox VMs with Pod *self-healing*, *PodDisruptionBudget* (`minAvailable: 1`), *HorizontalPodAutoscaler* (2–4 replicas, 70% CPU), and multi-node *podAntiAffinity*.
- **Realtime Monitoring & Alerting:** Prometheus (`scrape_interval: 15s`, 24h retention), pre-provisioned Grafana Home Dashboard (`K3s Cluster & Node Infrastructure Monitoring`), and Alertmanager (`group_wait: 5s`) routing directly to Telegram.
- **Controlled Self-Service Telegram Bot (`hermes-devops-center/bot.py`):**
  - Strict numeric Admin User ID allowlist.
  - Cluster & Monitoring: `/start`, `/help`, `/status`, `/pods [ns]`, `/logs <ns> <deploy>`, `/alerts [test]`.
  - GitLab & Deployments: `/newrepo <name>`, `/deploy-repo <https-git-url>`, `/pipelines [project]`, `/deploy-prod [project]`, `/restart <ns> <deploy>` (1/2 confirmation), `/approve <id>`.
  - Isolated AI Coding: `/model [1..6]`, `/resume`, `/new`, `/code <task>` (runs in isolated `ai/*` branch with `concurrency=1`).
  - Safe File Access: `/files [folder]`, `/getfile <path|num>` (path-traversal protection, secret denylist, 20 MB cap).
  - Verified with **14 automated unit & black-box security tests** (`test_bot.py`).

---

## Quickstart: Rebuild on Fresh Ubuntu VMs (Zero VPS Cost)

### 1. Prepare Master VM (Ubuntu 22.04+, 4 vCPU / 6 GiB RAM recommended)
```bash
git clone https://github.com/redoomp4/<your-repo-name>.git
cd <your-repo-name>
chmod +x scripts/*.sh
NODE_IP=10.10.10.10 FLANNEL_IFACE=enp0s8 ./scripts/install-master.sh
```

### 2. Join Worker VM (Optional multi-node, 2 vCPU / 4 GiB RAM)
On Master, read the node token (`sudo cat /var/lib/rancher/k3s/server/node-token`), then on Worker:
```bash
MASTER_IP=10.10.10.10 WORKER_IP=10.10.10.20 FLANNEL_IFACE=enp0s8 K3S_TOKEN="<token>" ./scripts/install-worker.sh
```

### 3. Configure Secrets Locally (Never Commit Secrets)
1. Copy `hermes-devops-center/.env.example` to `~/hermes-devops-center/.env`, fill in `TELEGRAM_BOT_TOKEN`, `TELEGRAM_ADMIN_USER_ID`, and `GITLAB_TOKEN`, then start the bot:
   ```bash
   sudo systemctl enable --now hermes-bot
   ```
2. Create `alertmanager-telegram` secret, update `chat_id` in `monitoring/alertmanager.yaml`, and apply:
   ```bash
   kubectl create secret generic alertmanager-telegram -n monitoring --from-literal=bot_token="<TELEGRAM_BOT_TOKEN>"
   kubectl apply -f monitoring/alertmanager.yaml
   ```
3. Register GitLab Runner (`sudo gitlab-runner register` with `shell` executor) and create `registry-secret` in `dev` and `production` namespaces.
4. Connect Tailscale (`sudo tailscale up`), render `nginx/tailscale-proxy.nginx.conf.template` to `/etc/nginx/sites-available/tailscale-proxy`, reload Nginx, or expose temporarily during interviews with `cloudflared tunnel --url http://127.0.0.1:8080`.

---

## Run Automated Bot Tests Locally

```bash
cd hermes-devops-center
python3 -m unittest test_bot.py -v
```
