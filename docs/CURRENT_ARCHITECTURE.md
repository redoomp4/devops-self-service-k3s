# CURRENT ARCHITECTURE

## Gambaran Arsitektur Aktual Platform

Platform **DevOps Automation, Monitoring & AI Coding Control Center** mengintegrasikan GitLab CI/CD, Docker, K3s (`v1.37.4+k3s1`), Prometheus, Grafana, Alertmanager, Tailscale, serta Hermes Bot + Google Antigravity CLI (`agy`).

```mermaid
flowchart LR
    DEV["Developer"] -->|"Push kode / Request via Telegram"| TG["Telegram Bot (@Devops_Controller_bot)"]
    DEVOPS["DevOps Engineer"] -->|"Review, Approval, Konfigurasi"| TG
    DEVOPS -->|"Kelola Infrastruktur & Manifest"| GL["GitLab Repository & CI/CD"]

    TG -->|"Orkestrasi Perintah & AI"| HERMES["Hermes DevOps Control Center (bot.py)"]
    HERMES -->|"Coding Task (branch ai/*)"| AGY["Antigravity CLI (agy)"]
    HERMES -->|"API: newrepo, pipelines, deploy-prod"| GL
    HERMES -->|"kubectl status/pods/logs/restart"| K3S["K3s Cluster (Master + Worker)"]

    GL -->|"Trigger Pipeline (8 Stage)"| RUNNER["GitLab Runner (Shell + Docker)"]
    RUNNER -->|"Build & Push Image"| REG["Docker Registry"]
    RUNNER -->|"kubectl apply -n dev / production"| K3S

    K3S -->|"Scrape Metrics"| PROM["Prometheus"]
    PROM -->|"Visualisasi"| GRAF["Grafana (:30300 / :3000)"]
    PROM -->|"Evaluasi Alert Rules"| AM["Alertmanager"]
    AM -->|"Notifikasi Alert"| TG
    RUNNER -->|"Notifikasi Pipeline"| TG
    TS["Tailscale Private Network"] -.->|"Akses Privat"| K3S
```

## Pembagian Peran (Least Privilege)

| Aktor / Komponen | Tanggung Jawab | Batasan Keamanan |
|---|---|---|
| **Developer** | Mengembangkan aplikasi, push kode ke GitLab, mengajukan request via Telegram. | Tidak memiliki akses langsung ke konfigurasi cluster/production tanpa approval. |
| **Hermes + Antigravity CLI** | Menerima perintah terotorisasi, menjalankan coding pada branch terpisah `ai/*`, memvalidasi sintaks. | `concurrency=1`, dilarang push ke `main` atau deploy production tanpa `/approve`. |
| **DevOps Engineer** | Mengelola K3s, GitLab Runner, monitoring, keamanan, serta melakukan review dan approval. | Pengendali penuh atas secret, izin restart (`dev`/`production`), dan `deploy-production`. |
| **GitLab CI/CD** | Menjalankan 8 stage (`source` → `build` → `test` → `push` → `deploy` → `verify` → `notify` → `rollback`). | Job `deploy-production`, `rollback-dev`, dan `rollback-production` bersifat `manual`. |
