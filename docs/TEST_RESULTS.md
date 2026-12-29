# TEST RESULTS

**Tanggal Pengujian:** 29 Desember 2026  
**Cluster:** K3s `v1.37.4+k3s1` (`pod-muhammadridho-master` + `pod-muhammadridho-worker`)

---

## Ringkasan Hasil Pengujian Aktual

| ID Uji | Komponen | Hasil | Bukti Aktual yang Diamati |
|---|---|---|---|
| **TP-K3S-01** | K3s Cluster & Metrics Server | **PASS** | `pod-muhammadridho-master` (`10.10.10.10`, `Ready`, `control-plane`) & `pod-muhammadridho-worker` (`10.10.10.20`, `Ready`). `kubectl top nodes`: Master `687m` (17%) / `2895Mi` (47%), Worker `68m` (3%) / `788Mi` (20%). |
| **TP-APP-01** | `devops-webapp-ha` (`dev` & `production`) | **PASS** | `dev` & `production` masing-masing memiliki 2/2 Pod `1/1 Running` tersebar di Master dan Worker. `GET /healthz` pada kedua ClusterIP mengembalikan `ok`; `GET /` memuat `<title>DevOps Automation — Web Server (CI/CD)</title>`. |
| **TP-APP-02** | HPA & PDB | **PASS** | `devops-webapp-ha-hpa` aktif membaca CPU (`cpu: 5%/70%`, `MINPODS: 2`, `MAXPODS: 4`, `REPLICAS: 2`) pada `dev` dan `production`. `devops-webapp-ha-pdb` aktif (`minAvailable: 1`, `ALLOWED DISRUPTIONS: 1`). *(Catatan: uji beban autoscaling 2→4 belum dijalankan).* |
| **TP-APP-03** | Self-Healing Pod (`dev`) | **PASS** | Pod `devops-webapp-ha-5f6575bcd8-bkxv7` dihapus via `kubectl delete pod -n dev`; Kubernetes langsung menjadwalkan pengganti `devops-webapp-ha-5f6575bcd8-qdnt8` hingga `1/1 Running` dan rollout `dev` selesai sukses. |
| **TP-MON-01** | Prometheus, Alertmanager, Grafana | **PASS** | Seluruh 6 pod di `monitoring` berstatus `1/1 Running`. Prometheus `/api/v1/query?query=up` mengembalikan `status: success` dengan 6 target `up=1` (`kube-state-metrics`, 2x `kubernetes-cadvisor`, 2x `node-exporter`, `prometheus`). Alertmanager `v0.27.0` berstatus `ready`. Grafana `11.2.2` `/api/health` mengembalikan `{"database": "ok"}`. |
| **TP-TOOL-01** | Docker, GitLab Runner, Tailscale | **PASS** | `Docker version 29.1.3` (`active`), `gitlab-runner 19.7.0` (`active`, tergabung grup `docker`), `tailscale 1.106.6` (`active`). |
| **TP-BOT-01** | Hermes Bot (`test_bot.py`) | **PASS** | `python3 -m unittest test_bot.py -v` menjalankan 13 test group: **Ran 13 tests in 0.039s — OK**. |
| **TP-BOT-02** | Hermes Bot Live & Telegram | **PASS** | `hermes-bot.service` `active`. Eksekusi live `/help`, `/status`, `/pods`, `/pods production`, `/alerts`, `/logs production devops-webapp-ha`, `/pipelines`, `/files docs`, `/model`, `/resume`, `/new` berhasil dan `bot.send_message` mengirim notifikasi ke Telegram (`1 chunk`). |
| **TP-AGY-01** | Hermes → Antigravity CLI (`agy`) | **PASS** | `agy -p "Reply with exactly: HERMES_AGY_OK" --model gemini-4-hydrogen-high --output-format text` mengembalikan `HERMES_AGY_OK`. |
| **TP-AM-01** | Alertmanager → Telegram Realtime | **PASS** | Uji alert `HermesRealtimeAlertTest` ke `http://<TAILSCALE_IP>:9093/api/v2/alerts` (HTTP 200); metrik `alertmanager_notifications_total{integration="telegram"}` = `2` dengan `failed_total` = `0`. |
| **TP-TS-01** | Tailscale Private Access (`<TAILSCALE_IP>`) | **PASS** | `tailscale-k3s-proxy.service` `active`; endpoint `:8080` (Production), `:8081` (Dev), `:3000` (Grafana), `:9090` (Prometheus), `:9093` (Alertmanager) seluruhnya mengembalikan `HTTP 200`. |

---

## Cakupan yang Belum Diuji Secara Live

1. **Uji Beban HPA (Scale 2 → 4)**: Belum dilakukan load test CPU > 70% untuk membuktikan penambahan replika otomatis.
2. **Eksekusi Full Pipeline GitLab CI/CD End-to-End setelah Push Baru**: Runner `id=1658` sudah `online` & `active` serta 7 variable GitLab terverifikasi; eksekusi pipeline baru dapat didemokan saat demo live.
