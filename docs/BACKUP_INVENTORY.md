# BACKUP INVENTORY

Daftar aset, konfigurasi, dan komponen sebelum dan sesudah instalasi pada `pod-muhammadridho-master` dan `pod-muhammadridho-worker`:

| Item | Lokasi | Deskripsi | Catatan Pemulihan |
|---|---|---|---|
| **Source Repository** | `/home/student/devops-webapp-ha` | Source code web, Dockerfile, `.gitlab-ci.yml`, manifest `k8s/`, PDF laporan, diagram | Dikelola via Git (`origin/main`) |
| **Monitoring Manifests** | `/home/student/platform-infra/monitoring/` | YAML Prometheus, Node Exporter, Kube-State-Metrics, Alertmanager, Grafana | Dapat di-apply ulang dengan `kubectl apply -f` |
| **Hermes Bot Center** | `/home/student/hermes-devops-center/` | `bot.py`, `test_bot.py`, `.env.example`, `hermes-bot.service`, `logs/hermes-state.json` | `.env` berisi secret bersifat lokal & tidak di-commit |
| **Kubeconfig** | `/home/student/.kube/config` & `/etc/rancher/k3s/k3s.yaml` | Kredensial akses cluster K3s | Dibuat otomatis oleh K3s server |
| **Node Token K3s** | `/var/lib/rancher/k3s/server/node-token` | Token join Worker ke Master | Rahasia (root-only), jangan disalin ke repo |
| **Snapshot VM (Disarankan)** | VirtualBox Host (Windows) | Snapshot `pod-muhammadridho-master` dan `pod-muhammadridho-worker` | Dibuat oleh administrator melalui GUI/CLI VirtualBox host |
