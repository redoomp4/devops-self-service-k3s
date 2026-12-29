# AUDIT REPORT — Platform Self-Service Deployment (`devops-webapp-ha`)

**Tanggal Audit:** 29 Desember 2026  
**Target Sistem:** `pod-muhammadridho-master` (`10.10.10.10`) & `pod-muhammadridho-worker` (`10.10.10.20`)  
**Repository Utama:** `/home/student/devops-webapp-ha` (`origin: https://gitlab.adinusa.id/edonusa/devops-webapp-ha.git`)  

---

## 1. Ringkasan Temuan Audit

| Komponen | Kondisi Awal Sebelum Instalasi | Ketidaksesuaian / Temuan Penting | Tindakan yang Dilakukan |
|---|---|---|---|
| **VM & Jaringan** | 2 VirtualBox VM Ubuntu 22.04.1 LTS (Master 4 vCPU / 5.9 GiB, Worker 2 vCPU / 3.8 GiB, disk 18G) | Kedua VM memiliki IP identik pada `enp0s3` (`192.168.0.11/24`, VirtualBox NAT). IP privat antar-node ada di `enp0s8` (`10.10.10.10` & `10.10.10.20`). | Mengikat K3s (`--node-ip` dan `--flannel-iface=enp0s8`) secara eksplisit ke `enp0s8`. |
| **Kubernetes** | Belum terpasang (`kubectl`, `kubeadm`, `k3s` tidak ditemukan). | Tidak ada cluster aktif untuk di-migrate dari `kubeadm`. | Instalasi bersih K3s `v1.37.4+k3s1` (Server di Master, Agent di Worker). |
| **Manifest K8s (`k8s/deployment.yaml`)** | `nodeAffinity` mencantumkan `pod-muhammadridho-master` dan `pod-muhammadridho-worker1`. | Hostname aktual worker adalah `pod-muhammadridho-worker` (tanpa angka `1`), sehingga pod tidak akan terjadwal di Worker. | Menambahkan `pod-muhammadridho-worker` pada daftar `nodeAffinity` sambil mempertahankan kompatibilitas. |
| **GitLab CI/CD (`.gitlab-ci.yml`)** | Pipeline memiliki **8 stage**: `source`, `build`, `test`, `push`, `deploy`, `verify`, `notify`, `rollback`. | `README.md` dan `index.html` lama masih menyebut "7-stage pipeline", sedangkan aktual di `.gitlab-ci.yml` ada 8 stage (termasuk `rollback`). | Didokumentasikan akurat sebagai 8 stage (7 alur utama + 1 manual `rollback`). |
| **Telegram Bot & Hermes** | Tersedia gambar `@Devops_Controller_bot` (`opsi_perintah_di_telegram.png`) dan spesifikasi di Laporan KP Bab 5, namun source code bot belum ada di VM. | Membutuhkan implementasi 17 perintah bot, kontrol akses ketat, integrasi `agy` CLI (`ai/*`, concurrency=1), dan integrasi GitLab API. | Dibangun di `/home/student/hermes-devops-center/bot.py` beserta suite pengujian `test_bot.py` & systemd unit. |
| **Monitoring Stack** | Belum terpasang di cluster. | Laporan KP menyebut Prometheus, Grafana, Alertmanager dengan retensi 24 jam (`emptyDir`). | Diterapkan manifest ringan di `/home/student/platform-infra/monitoring/` pada namespace `monitoring`. |
| **Docker & GitLab Runner** | Hanya menyisakan konfigurasi residual (`rc docker-ce`, `rc containerd.io`). | Dibutuhkan oleh `.gitlab-ci.yml` shell runner untuk build/test/push image. | Dipasang `docker.io`, `gitlab-runner`, dan `tailscale` pada Master. |
| **Worker2** | Tidak tersedia di lab aktual. | Master Prompt & Laporan KP membatasi ruang lingkup pada Master & Worker saja. | Tidak diaktifkan; perintah bot menyaring referensi `worker2`. |
| **Ansible** | Tidak ada di sistem. | Dilarang keras dalam arsitektur proyek. | Tidak digunakan pada implementasi maupun dokumentasi. |

---

## 2. Konsistensi Laporan Kerja Praktik vs Implementasi Aktual

- **Sesuai:** Judul sistem *DevOps Automation, Monitoring & AI Coding Control Center*, pembagian peran Developer vs DevOps Engineer, alur GitLab CI/CD (`devops-webapp-ha`), HPA 2–4 replika (target CPU 70%), PDB `minAvailable: 1`, monitoring Prometheus + Grafana + Alertmanager, serta daftar perintah Telegram Bot pada Tabel 1 & Tabel 2 Laporan KP.
- **Perbedaan yang Dicatat:**
  1. Laporan KP menuliskan "Ubuntu 26.04 LTS" pada diagram topologi, sedangkan OS aktual VM adalah **Ubuntu 22.04.1 LTS** (`5.15.0-46-generic`).
  2. Laporan KP menyebut `pod-muhammadridho-worker1`, sedangkan hostname aktual VM worker adalah **`pod-muhammadridho-worker`**.
  3. Integrasi token eksternal (`TELEGRAM_BOT_TOKEN`, `GITLAB_TOKEN`, Runner token, Registry secret, Tailscale login) belum aktif otomatis karena credential tidak disimpan di repository (prinsip keamanan least privilege).
