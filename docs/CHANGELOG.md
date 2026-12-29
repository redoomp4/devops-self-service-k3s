# CHANGELOG

## [2026-12-29] — Instalasi Lengkap Platform pada K3s & Hermes Control Center

### Ditambahkan
- **K3s Cluster (`v1.37.4+k3s1`)**: Instalasi K3s Server pada `pod-muhammadridho-master` (`10.10.10.10`) dan K3s Agent pada `pod-muhammadridho-worker` (`10.10.10.20`) terikat ke `enp0s8`, beserta namespace `dev`, `production`, dan `monitoring`.
- **Docker, GitLab Runner & Tailscale**: Instalasi `docker.io`, `gitlab-runner` (ditambahkan ke grup `docker`), dan `tailscale` pada Master.
- **Monitoring Stack (`/home/student/platform-infra/monitoring/`)**: Deployment Prometheus (`v2.53.3`, retensi 24h), Node Exporter (`v1.8.2`), Kube-State-Metrics (`v2.13.0`), Alertmanager (`v0.27.0`), dan Grafana (`11.2.2`, NodePort `30300`).
- **Hermes DevOps Control Center (`/home/student/hermes-devops-center/`)**: Implementasi `bot.py` dengan 17 perintah Telegram, kontrol akses ketat, `ai/*` branch isolation, `concurrency=1`, proteksi path traversal & secret denylist, unit/black-box suite `test_bot.py`, `.env.example`, dan systemd unit `hermes-bot.service`.
- **Dokumentasi Audit & Arsitektur (`/home/student/devops-webapp-ha/docs/`)**: Seluruh dokumen wajib hasil audit, arsitektur, rencana instalasi, backup/rollback, integrasi komponen, rencana & hasil uji.

### Diubah
- `k8s/deployment.yaml`: Menambahkan hostname aktual worker `pod-muhammadridho-worker` ke dalam `nodeAffinity` agar workload dapat dijadwalkan di Worker.
- `README.md`: Diperbarui agar selaras dengan 8 stage `.gitlab-ci.yml`, cluster K3s aktual, dan indeks dokumentasi di `docs/`.
