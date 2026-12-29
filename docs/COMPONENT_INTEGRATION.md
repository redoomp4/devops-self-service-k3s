# COMPONENT INTEGRATION

## Matriks Integrasi Antarkomponen

| Sumber | Tujuan | Protokol / Mekanisme | Fungsi |
|---|---|---|---|
| **Developer / Admin** | **Telegram Bot (`@Devops_Controller_bot`)** | Telegram Bot API (HTTPS IPv4 polling) | Mengirim perintah (`/status`, `/code`, `/newrepo`, `/deploy-prod`, `/approve`) dan menerima notifikasi |
| **Hermes Bot (`bot.py`)** | **Antigravity CLI (`agy`)** | Subprocess non-interaktif (`agy -p`) di branch `ai/*` | Eksekusi coding task terisolasi dengan `concurrency=1` dan manajemen sesi (`--resume`/`--continue`) |
| **Hermes Bot (`bot.py`)** | **GitLab (`gitlab.adinusa.id`)** | GitLab REST API v4 (`PRIVATE-TOKEN`) | Membuat repo privat (`/newrepo`), cek pipeline (`/pipelines`), dan trigger manual job (`/deploy-prod`) |
| **Hermes Bot (`bot.py`)** | **K3s Cluster** | `kubectl` via `/home/student/.kube/config` | Inspeksi node/pod/log (`/status`, `/pods`, `/logs`), rolling restart (`/restart`), rollback (`/approve rollback-dev`) |
| **Hermes Bot (`bot.py`)** | **Prometheus** | HTTP REST (`/api/v1/alerts`) via ClusterIP | Mengambil daftar alert aktif (`/alerts`) |
| **GitLab CI/CD** | **GitLab Runner** | Shell executor + Docker engine | Menjalankan 8 stage pipeline (`source`, `build`, `test`, `push`, `deploy`, `verify`, `notify`, `rollback`) |
| **GitLab Runner** | **Telegram API** | `curl -4` POST `/sendMessage` | Mengirim notifikasi pipeline dev/production sukses atau gagal |
| **Prometheus** | **Node Exporter, KSM, cAdvisor** | HTTP/HTTPS scrape setiap 15 detik | Mengumpulkan metrik node, Pod, container, HPA, dan Deployment |
| **Prometheus** | **Alertmanager** | HTTP Alerting (`alertmanager:9093`) | Meneruskan alert (`NodeDown`, `HighCPUUsage`, `HighMemoryUsage`, `PodCrashLooping`) |
| **Grafana** | **Prometheus** | Provisioned datasource (`http://prometheus:9090`) | Visualisasi metrik infrastruktur dan workload pada port `3000` / NodePort `30300` |
| **Tailscale** | **Layanan Master VM** | Mesh VPN (`tailscaled`) | Akses jarak jauh privat ke dashboard Grafana dan layanan cluster tanpa membuka port publik |

## Alur Integrasi Telegram, Hermes, Antigravity & GitLab CI/CD

```mermaid
sequenceDiagram
    participant U as Admin/Developer
    participant T as Telegram Bot (@Devops_Controller_bot)
    participant H as Hermes Bot (bot.py)
    participant A as Antigravity CLI (agy)
    participant G as GitLab CI/CD & Runner
    participant K as K3s Cluster

    U->>T: /code <instruksi>
    T->>H: Validasi Admin User ID + Lock concurrency=1
    H->>A: Checkout branch ai/* & jalankan agy -p
    A-->>H: Perubahan tervalidasi (py_compile)
    H-->>U: Minta persetujuan (/approve push:ai/*)
    U->>T: /approve push:ai/* -> balas 1
    H->>G: Push branch ai/* ke GitLab
    G->>K: Pipeline (source..deploy-dev..verify-dev)
    G-->>U: Notifikasi Telegram & gate /deploy-prod
```

## Alur Monitoring dan Alerting

```mermaid
flowchart LR
    NE["Node Exporter (:9100)"] -->|scrape| PROM["Prometheus (:9090)"]
    KSM["Kube-State-Metrics (:8080)"] -->|scrape| PROM
    CAD["Kubelet cAdvisor"] -->|scrape| PROM
    PROM -->|"Datasource"| GRAF["Grafana (:30300)"]
    PROM -->|"Alert Rules"| AM["Alertmanager (:9093)"]
    AM -->|"Webhook / Notifikasi"| TG["Telegram Bot"]
```
