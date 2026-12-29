# TEST PLAN

Rencana pengujian end-to-end dan unit/black-box untuk memvalidasi setiap komponen yang telah terpasang:

| ID Uji | Komponen | Skenario Pengujian | Kriteria Keberhasilan |
|---|---|---|---|
| **TP-K3S-01** | K3s Cluster | `kubectl get nodes -o wide` & `kubectl top nodes` | Kedua node (`pod-muhammadridho-master` dan `pod-muhammadridho-worker`) berstatus `Ready` dengan IP `enp0s8` (`10.10.10.10` & `10.10.10.20`) dan metrics CPU/RAM terbaca. |
| **TP-APP-01** | `devops-webapp-ha` (Dev & Prod) | Rollout & HTTP check ke ClusterIP `/healthz` dan `/` | Kedua Pod `1/1 Running` tersebar di Master & Worker, `/healthz` mengembalikan `ok` (HTTP 200), `/` memuat HTML `DevOps Automation`. |
| **TP-APP-02** | HPA & PDB | `kubectl get hpa,pdb -n dev -n production` | HPA aktif (min 2, max 4, target CPU 70%, metrik terbaca) dan PDB `minAvailable: 1` tersedia. |
| **TP-APP-03** | Self-Healing Pod | Hapus 1 Pod di namespace `dev` (`kubectl delete pod`) | ReplicaSet otomatis membuat Pod pengganti hingga kembali `2/2` Ready. |
| **TP-MON-01** | Monitoring Stack | Cek pod di `monitoring`, query Prometheus `up`, Alertmanager `/api/v2/status`, Grafana `/api/health` | Seluruh pod `Running`, Prometheus mengembalikan `status: success` (6 target `up=1`), Alertmanager `ready`, Grafana `database: ok`. |
| **TP-TOOL-01** | Docker, GitLab Runner, Tailscale | Cek versi dan status systemd service | Service `docker`, `gitlab-runner`, dan `tailscaled` berstatus `active`. |
| **TP-BOT-01** | Hermes Bot (`test_bot.py`) | Jalankan `python3 -m unittest test_bot.py -v` (13 test group mencakup BB-AUTH, BB-CODE, BB-APPR, BB-FILE, BB-GL, BB-HELP, BB-LOGS, BB-MDL, BB-PODS, BB-RST, BB-RES, BB-STAT, BB-ALRT, BB-WEB-05) | Seluruh test case lulus (`OK`, exit code 0) tanpa celah allowlist bypass, flag injection, path traversal, atau secret leak. |
