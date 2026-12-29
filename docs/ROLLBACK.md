# ROLLBACK PROCEDURE

Dokumen ini menjelaskan langkah pemulihan apabila terjadi kegagalan pada aplikasi, konfigurasi monitoring, maupun instalasi K3s.

## 1. Rollback Deployment Aplikasi (`dev` / `production`)

Melalui `kubectl` atau job manual di GitLab CI/CD (`rollback-dev` / `rollback-production`), atau melalui Telegram `/approve rollback-dev`:

```bash
kubectl rollout undo deployment/devops-webapp-ha -n dev
kubectl rollout status deployment/devops-webapp-ha -n dev --timeout=120s
```

Untuk namespace `production`:

```bash
kubectl rollout undo deployment/devops-webapp-ha -n production
kubectl rollout status deployment/devops-webapp-ha -n production --timeout=120s
```

## 2. Rollback Monitoring Stack

Jika konfigurasi monitoring menimbulkan tekanan RAM/CPU berlebih:

```bash
kubectl delete -f /home/student/platform-infra/monitoring/
```

## 3. Rollback Layanan Hermes Bot

```bash
sudo systemctl stop hermes-bot
sudo systemctl disable hermes-bot
```

## 4. Rollback Penuh Cluster K3s (Jika Diperlukan)

**Peringatan:** Hanya jalankan setelah snapshot/backup VM dipastikan tersedia.

- Di Worker (`10.10.10.20`):
  ```bash
  /usr/local/bin/k3s-agent-uninstall.sh
  ```
- Di Master (`10.10.10.10`):
  ```bash
  /usr/local/bin/k3s-uninstall.sh
  ```
- Pulihkan snapshot VM VirtualBox apabila ingin kembali ke kondisi sebelum instalasi.
