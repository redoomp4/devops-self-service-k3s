# CURRENT INFRASTRUCTURE

## Spesifikasi Node VirtualBox Aktual

| Parameter | Master Node | Worker Node |
|---|---|---|
| **Hostname** | `pod-muhammadridho-master` | `pod-muhammadridho-worker` |
| **OS / Kernel** | Ubuntu 22.04.1 LTS / `5.15.0-46-generic` | Ubuntu 22.04.1 LTS / `5.15.0-46-generic` |
| **CPU** | 4 vCPU (AMD Ryzen 5 7535HS) | 2 vCPU (AMD Ryzen 5 7535HS) |
| **RAM / Swap** | 5.9 GiB / 0 B | 3.8 GiB / 0 B |
| **Root Disk (`/`)** | 18 GB (`/dev/sda1`) | 18 GB (`/dev/sda1`) |
| **NAT Interface (`enp0s3`)** | `192.168.0.11/24` | `192.168.0.11/24` |
| **Private Cluster Interface (`enp0s8`)** | `10.10.10.10/24` | `10.10.10.20/24` |
| **Peran K3s** | `control-plane` (K3s Server `v1.37.4+k3s1`) | Worker Agent (`v1.37.4+k3s1`) |
| **Container Runtime Cluster** | `containerd://2.3.8-k3s1` | `containerd://2.3.8-k3s1` |

## Topologi Infrastruktur

```mermaid
flowchart TB
    subgraph HOST["Host Windows / VirtualBox"]
        subgraph MASTER["VM: pod-muhammadridho-master (10.10.10.10)"]
            K3SM["K3s Server (API :6443, Flannel enp0s8)"]
            DOCK["Docker Engine + GitLab Runner"]
            HERM["Hermes Bot Service + Agy CLI"]
            TSM["Tailscale Daemon"]
        end
        subgraph WORKER["VM: pod-muhammadridho-worker (10.10.10.20)"]
            K3SW["K3s Agent (Flannel enp0s8)"]
            WORKLOADS["App Pods (dev/production) & Monitoring Pods"]
        end
        MASTER <-->|"Host-Only Network enp0s8 (10.10.10.0/24)"| WORKER
    end
```

## Namespace & Resource K3s

- `kube-system`: `coredns`, `metrics-server`, `local-path-provisioner`, `traefik`, `svclb-traefik`.
- `dev`: Deployment `devops-webapp-ha`, Service `devops-webapp-ha-service`, PDB (`minAvailable: 1`), HPA (2–4 replika, 70% CPU).
- `production`: Deployment `devops-webapp-ha`, Service `devops-webapp-ha-service`, PDB (`minAvailable: 1`), HPA (2–4 replika, 70% CPU).
- `monitoring`: `prometheus`, `alertmanager`, `grafana` (NodePort `30300`), `kube-state-metrics`, `node-exporter` (DaemonSet pada Master & Worker).
