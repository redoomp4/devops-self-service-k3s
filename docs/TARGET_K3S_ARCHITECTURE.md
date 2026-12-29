# TARGET K3S ARCHITECTURE

## Alasan Pemilihan K3s

Lingkungan lab berjalan di atas VirtualBox dengan RAM terbatas (5.9 GiB pada Master dan 3.8 GiB pada Worker). K3s dipilih karena binary tunggal yang ringan, sudah menyertakan `containerd`, `Flannel` CNI, `CoreDNS`, `metrics-server`, `Traefik`, dan `local-path-provisioner` tanpa overhead control plane `kubeadm` yang berat.

## Arsitektur Cluster Target

```mermaid
flowchart TB
    subgraph K3S["K3s Cluster v1.37.4+k3s1 (enp0s8: 10.10.10.0/24)"]
        subgraph M["pod-muhammadridho-master (10.10.10.10) — Control Plane"]
            API["K3s Server (API :6443, SQLite/etcd embedded)"]
            CTRL["Controller Manager, Scheduler, CoreDNS, Metrics Server"]
            PROM_P["Prometheus + Node Exporter"]
        end
        subgraph W["pod-muhammadridho-worker (10.10.10.20) — Worker"]
            KLT["K3s Agent + Kubelet + Containerd"]
            APP_D["devops-webapp-ha (ns: dev, HPA 2-4, PDB minAvailable:1)"]
            APP_P["devops-webapp-ha (ns: production, HPA 2-4, PDB minAvailable:1)"]
            MON_W["Grafana + Alertmanager + Kube-State-Metrics + Node Exporter"]
        end
        M <-->|"Flannel VXLAN over enp0s8"| W
    end
```

## Klarifikasi Konsep Ketersediaan (High Availability vs Workload Recovery)

1. **Self-healing Pod:** Ketika sebuah Pod mati atau gagal liveness probe, `ReplicaSet` controller di Master otomatis menjadwalkan Pod pengganti baru.
2. **Rescheduling Workload:** Jika salah satu node mengalami masalah dan berstatus `NotReady`, scheduler dapat menempatkan Pod pada node lain yang `Ready` (sesuai aturan affinity/taints).
3. **Pemulihan Node:** Kubernetes tidak dapat menyalakan ulang VM VirtualBox yang mati atau memperbaiki jaringan host secara otomatis; pemulihan VM membutuhkan tindakan pada host/VirtualBox.
4. **Pemulihan Control Plane & HA Infrastruktur:** Cluster ini memiliki **1 Master (`control-plane`) + 1 Worker** (single control plane). Oleh karena itu, cluster mendukung **workload self-healing dan anti-affinity multi-node**, namun **bukan** High Availability Control Plane (karena jika VM Master mati, API server ikut tidak tersedia).
