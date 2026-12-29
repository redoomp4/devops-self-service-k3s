# MIGRATION & INSTALLATION PLAN

## Status Kondisi Awal

Hasil audit pada 29 Desember 2026 menunjukkan bahwa kedua VM (`pod-muhammadridho-master` dan `pod-muhammadridho-worker`) berada dalam kondisi bersih (belum terdapat cluster `kubeadm` maupun `k3s` yang aktif; hanya terdapat sisa konfigurasi paket lama `docker-ce`/`containerd.io` berstatus `rc`). Oleh karena itu, implementasi dilakukan sebagai **instalasi K3s bersih bertahap** mengikuti protokol keamanan dan verifikasi.

## Tahapan Implementasi

1. **Tahap 1 — Audit Lingkungan:** Verifikasi OS, CPU/RAM/disk, interface jaringan (`enp0s8`), SSH antar-node, dan manifest repository.
2. **Tahap 2 — Backup Konfigurasi Awal:** Catat kondisi `/etc/hosts`, `~/.ssh`, dan manifest original di repository (`BACKUP_INVENTORY.md`).
3. **Tahap 3 — Instalasi Control Plane & Worker K3s:**
   - Master (`10.10.10.10`): `INSTALL_K3S_EXEC="server --node-ip=10.10.10.10 --advertise-address=10.10.10.10 --flannel-iface=enp0s8 --write-kubeconfig-mode=644"`.
   - Worker (`10.10.10.20`): `INSTALL_K3S_EXEC="agent --node-ip=10.10.10.20 --flannel-iface=enp0s8"`.
   - Pembuatan namespace `dev`, `production`, dan `monitoring`.
4. **Tahap 4 — Instalasi Komponen Pendukung:** Docker (`docker.io`), `gitlab-runner` (grup `docker`), dan `tailscale` pada Master.
5. **Tahap 5 — Perbaikan Manifest & Deployment Aplikasi:**
   - Penyesuaian `nodeAffinity` pada `k8s/deployment.yaml` agar mencakup `pod-muhammadridho-worker`.
   - Build image lokal `devops-webapp-ha:local`, import ke `k3s ctr`, deploy ke `dev` & `production`, dan uji self-healing Pod.
6. **Tahap 6 — Monitoring Stack & Hermes Bot:** Deploy Prometheus, Alertmanager, Grafana, Node Exporter, Kube-State-Metrics, serta Hermes DevOps Control Center (`bot.py` + `test_bot.py`).
7. **Tahap 7 — Validasi & Serah Terima Credential:** Verifikasi seluruh endpoint lokal dan serahkan langkah pengisian `.env` / registrasi runner / `tailscale up` kepada pemilik sistem.
