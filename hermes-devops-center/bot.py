#!/usr/bin/env python3
"""Hermes DevOps Control Center - Telegram Bot & Antigravity CLI Orchestrator."""

from __future__ import annotations

import datetime
import json
import mimetypes
import os
import py_compile
import re
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

BASE_DIR = Path(__file__).resolve().parent
LOGS_DIR = BASE_DIR / "logs"
STATE_FILE = LOGS_DIR / "hermes-state.json"

SAFE_NAME_RE = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$")
PROJECT_NAME_RE = re.compile(r"^[a-z0-9](?:[a-z0-9._-]{0,61}[a-z0-9])?$")
REPO_CREATE_RE = re.compile(r"^[a-z0-9][a-z0-9-]{1,62}$")
UUID_RE = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$", re.IGNORECASE)
ASCII_DIGITS_RE = re.compile(r"^[0-9]+$")

RESTART_NAMESPACES = {"dev", "production"}
MAX_FILE_BYTES = 20 * 1024 * 1024  # 20 MB
CHUNK_LIMIT = 3900

MODELS = [
    "gemini-4-neon-medium",
    "gemini-4-neon-high",
    "gemini-4-neon-low",
    "gemini-4-hydrogen-high",
    "gemini-4-carbon-medium",
    "claude-sonnet-5-5-medium",
]

SECRET_DENY_PARTS = {".env", "backups", ".git", ".ssh", ".kube", ".config", ".cache", ".gemini", ".local"}
SECRET_DENY_FILES = {"hermes-state.json", "k3s.yaml", "id_rsa", "id_ed25519", "secrets.yaml", ".bash_history", ".viminfo"}
SECRET_DENY_EXTS = {".bak", ".key", ".pem", ".p12", ".pfx"}

Antigravity_LOCK = threading.Lock()
RESTART_LOCK = threading.Lock()
STATE_LOCK = threading.Lock()
DNS_LOCK = threading.Lock()
_DNS_CACHE: Dict[Tuple[str, Any], Any] = {}


def load_dotenv(env_path: Path) -> None:
    """Load key=value pairs from .env without overriding existing environment variables."""
    if not env_path.is_file():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        key = key.strip()
        val = val.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = val


def get_config() -> Dict[str, Any]:
    repo_dir = Path(os.environ.get("REPO_DIR", "/home/student/devops-webapp-ha")).resolve()
    return {
        "TELEGRAM_BOT_TOKEN": os.environ.get("TELEGRAM_BOT_TOKEN", "").strip(),
        "TELEGRAM_ADMIN_USER_ID": os.environ.get("TELEGRAM_ADMIN_USER_ID", "").strip(),
        "GITLAB_URL": os.environ.get("GITLAB_URL", "https://gitlab.adinusa.id").rstrip("/"),
        "GITLAB_TOKEN": os.environ.get("GITLAB_TOKEN", "").strip(),
        "GITLAB_NAMESPACE": os.environ.get("GITLAB_NAMESPACE", "edonusa").strip(),
        "PROMETHEUS_URL": os.environ.get("PROMETHEUS_URL", "").strip(),
        "ALERTMANAGER_URL": os.environ.get("ALERTMANAGER_URL", "").strip(),
        "REPO_DIR": repo_dir,
        "AGY_BIN": os.environ.get("AGY_BIN", "/home/student/.local/bin/agy").strip(),
        "KUBECONFIG": os.environ.get("KUBECONFIG", "/home/student/.kube/config").strip(),
        "ALLOWED_FILE_ROOTS": [
            repo_dir,
            BASE_DIR.resolve(),
            Path("/home/student/platform-infra").resolve(),
            Path("/home/student/image-writing-repo").resolve(),
            Path("/home/student").resolve(),
        ],
    }


def is_authorized(user_id: Any, admin_ids_raw: Optional[str] = None) -> bool:
    """Strict allowlist validation; never authorizes empty/misconfigured admin IDs."""
    if user_id is None:
        return False
    uid = str(user_id).strip()
    if not uid:
        return False
    raw = os.environ.get("TELEGRAM_ADMIN_USER_ID", "") if admin_ids_raw is None else admin_ids_raw
    allowed = {part.strip() for part in str(raw).split(",") if part.strip()}
    if not allowed:
        return False
    return uid in allowed


def default_state() -> Dict[str, Any]:
    return {
        "active_model": MODELS[0],
        "active_session": "off",
        "last_files": [],
        "pending_confirm": None,
        "pending_approvals": {},
    }


def load_state(state_path: Path = STATE_FILE) -> Dict[str, Any]:
    with STATE_LOCK:
        if not state_path.is_file():
            return default_state()
        try:
            data = json.loads(state_path.read_text(encoding="utf-8"))
            merged = default_state()
            merged.update(data)
            return merged
        except Exception:
            return default_state()


def save_state(state: Dict[str, Any], state_path: Path = STATE_FILE) -> None:
    with STATE_LOCK:
        state_path.parent.mkdir(parents=True, exist_ok=True)
        state_path.write_text(json.dumps(state, indent=2), encoding="utf-8")


def chunk_text(text: str, limit: int = CHUNK_LIMIT) -> List[str]:
    """Split text into chunks of at most `limit` characters (returns at least 1 chunk)."""
    if not text:
        return [""]
    return [text[i : i + limit] for i in range(0, len(text), limit)]


def _urlopen_ipv4(req: urllib.request.Request, timeout: int = 20) -> bytes:
    """Perform HTTP request forcing IPv4 resolution with thread-safe fallback cache."""
    with DNS_LOCK:
        orig_getaddrinfo = socket.getaddrinfo

        def ipv4_getaddrinfo(host: Any, port: Any, family: int = 0, *args: Any, **kwargs: Any) -> Any:
            key = (str(host), port)
            try:
                res = orig_getaddrinfo(host, port, socket.AF_INET, *args, **kwargs)
                if res:
                    _DNS_CACHE[key] = res
                return res
            except OSError:
                if key in _DNS_CACHE:
                    return _DNS_CACHE[key]
                raise

        socket.getaddrinfo = ipv4_getaddrinfo
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.read()
        finally:
            socket.getaddrinfo = orig_getaddrinfo


def send_message(
    chat_id: Any,
    text: str,
    token: Optional[str] = None,
    sender_fn: Optional[Callable[[str, Dict[str, Any]], Any]] = None,
) -> int:
    """Send Telegram message chunked by 3900 chars with retry. Returns chunk count."""
    tok = token if token is not None else os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chunks = chunk_text(text, CHUNK_LIMIT)
    for chunk in chunks:
        payload = {"chat_id": str(chat_id), "text": chunk}
        if sender_fn is not None:
            sender_fn("sendMessage", payload)
            continue
        if not tok:
            raise RuntimeError("TELEGRAM_BOT_TOKEN is not configured")
        url = f"https://api.telegram.org/bot{tok}/sendMessage"
        body = urllib.parse.urlencode(payload).encode("utf-8")
        last_err: Optional[Exception] = None
        for attempt in range(3):
            try:
                req = urllib.request.Request(url, data=body, method="POST")
                _urlopen_ipv4(req, timeout=25)
                last_err = None
                break
            except Exception as exc:
                last_err = exc
                time.sleep(1 + attempt)
        if last_err is not None:
            raise last_err
    return len(chunks)


def send_document(chat_id: Any, file_path: Path, token: Optional[str] = None) -> None:
    """Upload a file to Telegram via multipart/form-data."""
    tok = token if token is not None else os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    if not tok:
        raise RuntimeError("TELEGRAM_BOT_TOKEN is not configured")
    boundary = f"----HermesBoundary{int(time.time() * 1000)}"
    mime_type = mimetypes.guess_type(str(file_path))[0] or "application/octet-stream"
    file_bytes = file_path.read_bytes()
    parts = [
        f"--{boundary}\r\nContent-Disposition: form-data; name=\"chat_id\"\r\n\r\n{chat_id}\r\n".encode("utf-8"),
        (
            f"--{boundary}\r\n"
            f"Content-Disposition: form-data; name=\"document\"; filename=\"{file_path.name}\"\r\n"
            f"Content-Type: {mime_type}\r\n\r\n"
        ).encode("utf-8"),
        file_bytes,
        f"\r\n--{boundary}--\r\n".encode("utf-8"),
    ]
    body = b"".join(parts)
    url = f"https://api.telegram.org/bot{tok}/sendDocument"
    req = urllib.request.Request(
        url,
        data=body,
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
        method="POST",
    )
    _urlopen_ipv4(req, timeout=60)


def run_cmd(cmd: List[str], cwd: Optional[Path] = None, timeout: int = 30, env: Optional[Dict[str, str]] = None) -> Tuple[int, str, str]:
    merged_env = os.environ.copy()
    cfg = get_config()
    if cfg["KUBECONFIG"]:
        merged_env.setdefault("KUBECONFIG", cfg["KUBECONFIG"])
    if env:
        merged_env.update(env)
    proc = subprocess.run(
        cmd,
        cwd=str(cwd) if cwd else None,
        env=merged_env,
        capture_output=True,
        text=True,
        timeout=timeout,
    )
    return proc.returncode, proc.stdout.strip(), proc.stderr.strip()


def filter_worker2(text: str) -> str:
    lines = [line for line in text.splitlines() if "worker2" not in line.lower()]
    return "\n".join(lines)


def is_denied_path(path: Path) -> bool:
    name = path.name.lower()
    if name in SECRET_DENY_FILES or name.startswith(".env"):
        return True
    if path.suffix.lower() in SECRET_DENY_EXTS:
        return True
    parts_lower = {p.lower() for p in path.parts}
    if parts_lower & SECRET_DENY_PARTS:
        return True
    return False


def resolve_safe_path(
    user_path: str,
    allowed_roots: Optional[List[Path]] = None,
    max_bytes: int = MAX_FILE_BYTES,
) -> Tuple[Optional[Path], Optional[str]]:
    """Validate and resolve a file path against allowed roots, symlinks, secret denylist, and size limit."""
    raw = user_path.strip()
    if not raw:
        return None, "Format: /getfile <path|nomor>"
    if raw.startswith("file://"):
        raw = raw[7:]
    if raw.startswith("~/"):
        raw = str(Path.home() / raw[2:])

    roots = [r.resolve() for r in (allowed_roots or get_config()["ALLOWED_FILE_ROOTS"])]

    raw_obj = Path(raw)
    if is_denied_path(raw_obj):
        return None, "Akses ditolak: file masuk daftar denylist sensitif."

    candidates: List[Path] = []
    if raw_obj.is_absolute():
        candidates.append(raw_obj)
    else:
        for r in roots:
            candidates.append(r / raw_obj)

    saw_in_root = False
    for cand in candidates:
        try:
            resolved = cand.resolve(strict=False)
        except OSError:
            continue
        in_root = any(resolved == r or r in resolved.parents for r in roots)
        if not in_root:
            continue
        saw_in_root = True
        if is_denied_path(resolved):
            return None, "Akses ditolak: file masuk daftar denylist sensitif."
        if not resolved.exists():
            continue
        if not resolved.is_file():
            return None, f"Path bukan file reguler: {raw}"
        size = resolved.stat().st_size
        if size > max_bytes:
            mb = size / (1024 * 1024)
            return None, f"File ditolak: ukuran {mb:.1f} MB melebihi batas {max_bytes // (1024 * 1024)} MB."
        return resolved, None

    if saw_in_root:
        return None, f"Path tidak ditemukan: {raw}"
    return None, "Akses ditolak: path berada di luar direktori yang diizinkan."


def discover_prometheus_url(cfg: Dict[str, Any]) -> str:
    if cfg["PROMETHEUS_URL"]:
        return cfg["PROMETHEUS_URL"].rstrip("/")
    rc, out, _ = run_cmd(["kubectl", "get", "svc", "prometheus", "-n", "monitoring", "-o", "jsonpath={.spec.clusterIP}"], timeout=10)
    if rc == 0 and out:
        return f"http://{out.strip()}:9090"
    return "http://127.0.0.1:9090"


def discover_alertmanager_url(cfg: Dict[str, Any]) -> str:
    if cfg.get("ALERTMANAGER_URL"):
        return cfg["ALERTMANAGER_URL"].rstrip("/")
    rc, out, _ = run_cmd(["kubectl", "get", "svc", "alertmanager", "-n", "monitoring", "-o", "jsonpath={.spec.clusterIP}"], timeout=10)
    if rc == 0 and out:
        return f"http://{out.strip()}:9093"
    return "http://127.0.0.1:9093"


def gitlab_api(method: str, path: str, cfg: Dict[str, Any], payload: Optional[Dict[str, Any]] = None) -> Tuple[int, Any]:
    if not cfg["GITLAB_TOKEN"]:
        raise RuntimeError("GITLAB_TOKEN belum dikonfigurasi di .env")
    url = f"{cfg['GITLAB_URL']}/api/v4{path}"
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    headers = {"PRIVATE-TOKEN": cfg["GITLAB_TOKEN"]}
    if data is not None:
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=20) as resp:
        raw = resp.read().decode("utf-8")
        return resp.status, json.loads(raw) if raw else {}


def list_agy_sessions() -> List[str]:
    """Return available session UUIDs from ~/.gemini if present."""
    gemini_dir = Path.home() / ".gemini"
    if not gemini_dir.is_dir():
        return []
    found: List[str] = []
    for p in sorted(gemini_dir.rglob("*")):
        name = p.name
        if UUID_RE.match(name) and name not in found:
            found.append(name)
    return found[:20]


def format_help(state: Dict[str, Any]) -> str:
    return (
        "Hermes DevOps Control Center (Master)\n"
        f"Model Agy aktif: `{state['active_model']}`\n"
        f"Sesi Agy aktif: `{state['active_session']}`\n"
        "Perintah tersedia:\n"
        "/status - Status node (Master & Worker) dan deployment\n"
        "/alerts [test] - Alert aktif, snapshot metrik realtime & uji Alertmanager\n"
        "/logs <ns> <deploy> - 25 baris log terakhir\n"
        "/pods [ns] - Daftar pod per namespace / detail per node\n"
        "/files [folder] - Lihat daftar file di server\n"
        "/getfile <path|nomor> - Ambil/download file dari server ke Telegram\n"
        "/restart <ns> <deploy> - Rolling restart deployment (konfirmasi 1/2)\n"
        "/deploy-prod [project] - Approve deploy production (default: devops-webapp-ha)\n"
        "/model [nomor] - Lihat atau pilih model Agy CLI\n"
        "/resume [nomor|uuid|last|off] - Pilih riwayat percakapan sebelum /code\n"
        "/new - Mulai percakapan Agy baru (reset /resume)\n"
        "/newrepo <nama> - Buat repo GitLab otomatis + .gitlab-ci.yml\n"
        "/deploy-repo <git-url> [app] - Clone, buat CI/CD & deploy ke dev (gate prod)\n"
        "/pipelines [nama] - Cek status pipeline GitLab CI/CD\n"
        "/code <task> - Jalankan coding task via Agy CLI di branch ai/* (concurrency=1)\n"
        "/approve <id> - Persetujuan (deploy-dev | rollback-dev | push:<branch>)\n"
        "Balas 1 atau 2 saat diminta konfirmasi."
    )


def _format_nodes_section(raw: str) -> str:
    cleaned = filter_worker2(raw)
    lines = [ln for ln in cleaned.splitlines() if ln.strip()]
    if len(lines) < 2 or not lines[0].lstrip().startswith("NAME"):
        return cleaned or "(kosong)"
    formatted = []
    for ln in lines[1:]:
        cols = ln.split()
        if len(cols) >= 6:
            name, status, roles, age, ver, ip = cols[0], cols[1], cols[2], cols[3], cols[4], cols[5]
            formatted.append(f"• {name}\n  Status: {status} | Role: {roles} | IP: {ip} | Ver: {ver} | Age: {age}")
        else:
            formatted.append(ln)
    return "\n\n".join(formatted) or "(kosong)"


def _format_top_section(raw: str) -> str:
    cleaned = filter_worker2(raw)
    lines = [ln for ln in cleaned.splitlines() if ln.strip()]
    if len(lines) < 2 or not lines[0].lstrip().startswith("NAME"):
        return cleaned or "(metrics belum siap)"
    formatted = []
    for ln in lines[1:]:
        cols = ln.split()
        if len(cols) >= 5:
            formatted.append(f"• {cols[0]}: CPU {cols[1]} ({cols[2]}) | RAM {cols[3]} ({cols[4]})")
        else:
            formatted.append(ln)
    return "\n".join(formatted) or "(metrics belum siap)"


def _format_deployments_section(raw: str) -> str:
    cleaned = filter_worker2(raw)
    lines = [ln for ln in cleaned.splitlines() if ln.strip()]
    if len(lines) < 2 or not lines[0].lstrip().startswith("NAMESPACE"):
        return cleaned or "(kosong)"
    formatted = []
    for ln in lines[1:]:
        cols = ln.split()
        if len(cols) >= 6:
            ns, name, ready, _, avail, age = cols[0], cols[1], cols[2], cols[3], cols[4], cols[5]
            formatted.append(f"• [{ns}] {name} — Ready {ready} (Avail {avail}, {age})")
        else:
            formatted.append(ln)
    return "\n".join(formatted) or "(kosong)"


def handle_status(args: List[str]) -> str:
    if args:
        return "Perintah tidak dikenal. Ketik /help untuk daftar perintah."
    _, nodes, err_n = run_cmd(["kubectl", "get", "nodes", "-o", "wide"])
    _, top, err_t = run_cmd(["kubectl", "top", "nodes"])
    _, deps, err_d = run_cmd(["kubectl", "get", "deployments", "-A"])
    sections = [
        "=== NODES ===",
        _format_nodes_section(nodes) if nodes else filter_worker2(err_n or "(kosong)"),
        "",
        "=== TOP NODES ===",
        _format_top_section(top) if top else filter_worker2(err_t or "(metrics belum siap)"),
        "",
        "=== DEPLOYMENTS ===",
        _format_deployments_section(deps) if deps else filter_worker2(err_d or "(kosong)"),
    ]
    return "\n".join(sections)


def _prom_json(base_url: str, path: str, opener: Callable[..., Any]) -> Optional[Dict[str, Any]]:
    try:
        req = urllib.request.Request(f"{base_url}{path}", method="GET")
        with opener(req, timeout=8) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except Exception:
        return None


def _prom_query_map(base_url: str, expr: str, key_label: str, opener: Callable[..., Any]) -> Dict[str, float]:
    qpath = "/api/v1/query?query=" + urllib.parse.quote(expr)
    data = _prom_json(base_url, qpath, opener)
    out: Dict[str, float] = {}
    if not data:
        return out
    for item in data.get("data", {}).get("result", []):
        metric = item.get("metric", {})
        val_pair = item.get("value", [None, None])
        k = metric.get(key_label, "cluster")
        try:
            out[k] = float(val_pair[1])
        except (TypeError, ValueError, IndexError):
            pass
    return out


def handle_alerts(
    cfg: Dict[str, Any],
    opener: Callable[..., Any] = urllib.request.urlopen,
    args: Optional[List[str]] = None,
) -> str:
    args = args or []
    if len(args) > 1 or (len(args) == 1 and args[0] != "test"):
        return "Format: /alerts [test]"

    if args == ["test"]:
        am_url = discover_alertmanager_url(cfg)
        now = datetime.datetime.now(datetime.timezone.utc)
        ends = now + datetime.timedelta(minutes=2)
        payload = [{
            "labels": {"alertname": "ManualAlertTest", "severity": "warning", "namespace": "monitoring"},
            "annotations": {"summary": "Uji alert realtime dari /alerts test via Telegram"},
            "startsAt": now.isoformat(),
            "endsAt": ends.isoformat(),
        }]
        try:
            req = urllib.request.Request(
                f"{am_url}/api/v2/alerts",
                data=json.dumps(payload).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with opener(req, timeout=8) as resp:
                if 200 <= resp.status < 300:
                    return (
                        "Test alert `ManualAlertTest` dikirim ke Alertmanager.\n"
                        "Notifikasi Telegram otomatis akan masuk dalam ~15 detik."
                    )
                return f"Alertmanager mengembalikan status HTTP {resp.status}."
        except Exception as exc:
            return f"Gagal mengirim test alert ke Alertmanager ({am_url}): {exc}"

    prom_url = discover_prometheus_url(cfg)
    url = f"{prom_url}/api/v1/alerts"
    try:
        req = urllib.request.Request(url, method="GET")
        with opener(req, timeout=8) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
        alerts = payload.get("data", {}).get("alerts", [])
        active = [a for a in alerts if a.get("state") in {"firing", "pending"}]

        # Also check Alertmanager active alerts best-effort
        am_active: List[Dict[str, Any]] = []
        try:
            am_url = discover_alertmanager_url(cfg)
            am_req = urllib.request.Request(f"{am_url}/api/v2/alerts?active=true", method="GET")
            with opener(am_req, timeout=5) as am_resp:
                am_data = json.loads(am_resp.read().decode("utf-8"))
                if isinstance(am_data, list):
                    am_active = [a for a in am_data if a.get("status", {}).get("state") == "active"]
        except Exception:
            pass

        lines: List[str] = []
        if not active and not am_active:
            lines.append("Tidak ada alert aktif di Prometheus.")
        else:
            lines.append("=== ALERT AKTIF ===")
            for a in active:
                labels = a.get("labels", {})
                ann = a.get("annotations", {})
                summary = f" — {ann.get('summary')}" if ann.get("summary") else ""
                lines.append(f"- [{a.get('state')}] {labels.get('alertname', 'unknown')} ({labels.get('severity', '-')}){summary}")
            for a in am_active:
                labels = a.get("labels", {})
                ann = a.get("annotations", {})
                summary = f" — {ann.get('summary')}" if ann.get("summary") else ""
                lines.append(f"- [alertmanager] {labels.get('alertname', 'unknown')} ({labels.get('severity', '-')}){summary}")

        # Realtime Prometheus snapshot (rules + targets + node CPU/RAM/Disk)
        rules_data = _prom_json(prom_url, "/api/v1/rules", opener)
        up_data = _prom_json(prom_url, "/api/v1/query?query=up", opener)
        cpu_map = _prom_query_map(prom_url, '100 - (avg by(node) (rate(node_cpu_seconds_total{mode="idle"}[2m])) * 100)', "node", opener)
        ram_map = _prom_query_map(prom_url, '(1 - (node_memory_MemAvailable_bytes / node_memory_MemTotal_bytes)) * 100', "node", opener)
        disk_map = _prom_query_map(prom_url, '(1 - (node_filesystem_avail_bytes{mountpoint="/"} / node_filesystem_size_bytes{mountpoint="/"})) * 100', "node", opener)

        if rules_data or up_data or cpu_map or ram_map:
            wib = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=7))).strftime("%d-%m-%Y %H:%M:%S WIB")
            lines.append(f"\n=== SNAPSHOT REALTIME PROMETHEUS ({wib}) ===")
            if up_data:
                results = up_data.get("data", {}).get("result", [])
                up_ok = sum(1 for r in results if r.get("value", [0, "0"])[1] == "1")
                lines.append(f"Targets UP: {up_ok}/{len(results)}")
            if rules_data:
                rule_states = []
                for grp in rules_data.get("data", {}).get("groups", []):
                    for rule in grp.get("rules", []):
                        rule_states.append(f"{rule.get('name')}={rule.get('state')}")
                if rule_states:
                    lines.append("Alert Rules: " + ", ".join(rule_states))
            nodes = sorted(set(cpu_map) | set(ram_map) | set(disk_map))
            for n in nodes:
                if "worker2" in n.lower():
                    continue
                cpu_s = f"{cpu_map[n]:.1f}%" if n in cpu_map else "-"
                ram_s = f"{ram_map[n]:.1f}%" if n in ram_map else "-"
                dsk_s = f"{disk_map[n]:.1f}%" if n in disk_map else "-"
                lines.append(f"- {n}: CPU {cpu_s} | RAM {ram_s} | Disk {dsk_s}")
            lines.append("Ketik /alerts test untuk uji notifikasi Alertmanager -> Telegram.")

        return "\n".join(lines)
    except (urllib.error.URLError, OSError, TimeoutError) as exc:
        return f"Gagal menghubungi Prometheus ({url}): {exc}"
    except Exception as exc:
        return f"Gagal membaca alert Prometheus: {exc}"


def handle_pods(args: List[str]) -> str:
    if len(args) > 1:
        return "Format: /pods [namespace]"
    if not args:
        rc, out, err = run_cmd(["kubectl", "get", "pods", "-A", "-o", "wide"])
        if rc != 0:
            return f"Gagal mengambil pod: {err}"
        return filter_worker2(out) or "Tidak ada pod."
    ns = args[0]
    if not SAFE_NAME_RE.match(ns):
        return f"Nama namespace tidak valid: {ns}"
    rc, out, err = run_cmd(["kubectl", "get", "pods", "-n", ns, "-o", "wide"])
    if rc != 0:
        return f"Gagal mengambil pod di namespace {ns}: {err}"
    cleaned = filter_worker2(out).strip()
    if not cleaned or "No resources found" in cleaned:
        return f"Tidak ada pod di namespace {ns}."
    return cleaned


def handle_logs(args: List[str]) -> str:
    if len(args) != 2:
        return "Format: /logs <namespace> <deployment>"
    ns, deploy = args
    if not SAFE_NAME_RE.match(ns) or not SAFE_NAME_RE.match(deploy):
        return "Input tidak valid: namespace dan deployment harus berformat RFC 1123 [a-z0-9-]."
    rc, out, err = run_cmd(["kubectl", "logs", f"deployment/{deploy}", "-n", ns, "--tail=25"])
    if rc != 0:
        return f"Gagal mengambil log ({ns}/{deploy}): {err}"
    return out or "(log kosong)"


def handle_model(args: List[str], state: Dict[str, Any], state_path: Path = STATE_FILE) -> str:
    if not args:
        lines = ["Daftar Model Antigravity:"]
        for idx, m in enumerate(MODELS, 1):
            mark = " (aktif)" if m == state["active_model"] else ""
            lines.append(f"{idx}. {m}{mark}")
        return "\n".join(lines)
    if len(args) != 1 or not ASCII_DIGITS_RE.match(args[0]):
        return f"Nomor model tidak valid. Pilih 1..{len(MODELS)}."
    idx = int(args[0])
    if idx < 1 or idx > len(MODELS):
        return f"Nomor model tidak valid. Pilih 1..{len(MODELS)}."
    state["active_model"] = MODELS[idx - 1]
    save_state(state, state_path)
    return f"Model aktif diubah ke: {state['active_model']}"


def handle_resume(args: List[str], state: Dict[str, Any], state_path: Path = STATE_FILE, sessions: Optional[List[str]] = None) -> str:
    sess_list = list_agy_sessions() if sessions is None else sessions
    if not args:
        if not sess_list:
            return f"Sesi aktif: `{state['active_session']}`\nBelum ada riwayat sesi tersimpan."
        lines = [f"Sesi aktif: `{state['active_session']}`", "Riwayat sesi:"]
        for idx, sid in enumerate(sess_list, 1):
            lines.append(f"{idx}. {sid}")
        return "\n".join(lines)
    if len(args) != 1:
        return "Format: /resume [nomor|uuid|last|off]"
    arg = args[0]
    if arg in {"last", "off"}:
        state["active_session"] = arg
        save_state(state, state_path)
        return f"Mode sesi Agy diatur ke: `{arg}`"
    if UUID_RE.match(arg):
        state["active_session"] = f"resume:{arg}"
        save_state(state, state_path)
        return f"Sesi aktif diatur ke: `resume:{arg}`"
    if ASCII_DIGITS_RE.match(arg):
        idx = int(arg)
        if idx < 1 or idx > len(sess_list):
            return "Nomor percakapan tidak valid."
        sid = sess_list[idx - 1]
        state["active_session"] = f"resume:{sid}"
        save_state(state, state_path)
        return f"Sesi aktif diatur ke: `resume:{sid}`"
    return "Argumen /resume tidak valid. Gunakan nomor ASCII, UUID, 'last', atau 'off'."


def handle_new(state: Dict[str, Any], state_path: Path = STATE_FILE) -> str:
    state["active_session"] = "off"
    save_state(state, state_path)
    return "Sesi Agy direset ke percakapan baru (`off`)."


def handle_files(args: List[str], cfg: Dict[str, Any], state: Dict[str, Any], state_path: Path = STATE_FILE) -> str:
    if len(args) > 1:
        return "Format: /files [folder]"
    repo_dir = cfg["REPO_DIR"]
    target_dir = repo_dir if not args else (repo_dir / args[0])
    try:
        resolved = target_dir.resolve()
    except OSError:
        return "Direktori tidak valid."
    if not (resolved == repo_dir or repo_dir in resolved.parents) or is_denied_path(resolved):
        return "Akses ditolak: direktori di luar batas aman."
    if not resolved.is_dir():
        return f"Folder tidak ditemukan: {args[0] if args else '.'}"
    entries: List[str] = []
    for p in sorted(resolved.iterdir(), key=lambda x: x.name):
        if p.is_file() and not is_denied_path(p):
            entries.append(str(p.relative_to(repo_dir)))
    state["last_files"] = entries
    save_state(state, state_path)
    if not entries:
        return "Tidak ada file aman yang ditemukan."
    lines = [f"Daftar file di {args[0] if args else '.'}:"]
    for idx, rel in enumerate(entries, 1):
        lines.append(f"{idx}. {rel}")
    return "\n".join(lines)


def handle_getfile(
    args: List[str],
    chat_id: Any,
    cfg: Dict[str, Any],
    state: Dict[str, Any],
    doc_sender: Callable[[Any, Path], None] = send_document,
) -> str:
    if len(args) != 1:
        return "Format: /getfile <path|nomor>"
    target = args[0]
    if ASCII_DIGITS_RE.match(target):
        idx = int(target)
        last_files = state.get("last_files", [])
        if idx < 1 or idx > len(last_files):
            return "Nomor file tidak valid. Jalankan /files terlebih dahulu."
        target = last_files[idx - 1]
    resolved, err = resolve_safe_path(target, allowed_roots=cfg["ALLOWED_FILE_ROOTS"])
    if err or resolved is None:
        return err or "Path tidak valid."
    doc_sender(chat_id, resolved)
    return f"File terkirim: {resolved.name}"


def handle_restart(args: List[str], state: Dict[str, Any], state_path: Path = STATE_FILE) -> str:
    if len(args) != 2:
        return "Format: /restart <namespace> <deployment>"
    ns, deploy = args
    if not SAFE_NAME_RE.match(ns) or not SAFE_NAME_RE.match(deploy):
        return "Input tidak valid: namespace dan deployment harus berformat RFC 1123 [a-z0-9-]."
    if ns not in RESTART_NAMESPACES:
        return f"Namespace '{ns}' tidak diizinkan untuk restart. Allowlist: {', '.join(sorted(RESTART_NAMESPACES))}."
    state["pending_confirm"] = {"action": "restart", "ns": ns, "deploy": deploy}
    save_state(state, state_path)
    return f"Konfirmasi rolling restart `{ns}/{deploy}`?\nBalas 1 untuk konfirmasi atau 2 untuk batal."


def handle_code(task: str, cfg: Dict[str, Any], state: Dict[str, Any], state_path: Path = STATE_FILE) -> str:
    task = task.strip()
    if not task:
        return "Format: /code <instruksi coding>"
    if not Antigravity_LOCK.acquire(blocking=False):
        return "Task coding sedang berjalan (concurrency=1). Tunggu sampai selesai."
    try:
        repo_dir = cfg["REPO_DIR"]
        slug = re.sub(r"[^a-z0-9]+", "-", task.lower()).strip("-")[:24] or "task"
        branch = f"ai/{slug}-{int(time.time())}"
        rc, _, err = run_cmd(["git", "checkout", "-b", branch], cwd=repo_dir)
        if rc != 0:
            return f"Gagal membuat branch {branch}: {err}"

        cmd = [cfg["AGY_BIN"], "-p", task, "--model", state["active_model"], "--mode", "accept-edits", "--output-format", "text"]
        if state["active_session"] == "last":
            cmd.append("--continue")
        elif state["active_session"].startswith("resume:"):
            cmd.extend(["--resume", state["active_session"].split(":", 1)[1]])

        rc, out, err = run_cmd(cmd, cwd=repo_dir, timeout=300)
        # Validate changed python files if any
        _, changed, _ = run_cmd(["git", "status", "--porcelain"], cwd=repo_dir)
        for line in changed.splitlines():
            fpath = line[3:].strip()
            if fpath.endswith(".py") and (repo_dir / fpath).is_file():
                py_compile.compile(str(repo_dir / fpath), doraise=True)

        state["pending_approvals"][f"push:{branch}"] = {"branch": branch, "task": task}
        save_state(state, state_path)
        return (
            f"Coding task selesai di branch `{branch}` (rc={rc}).\n"
            f"Kirim `/approve push:{branch}` untuk persetujuan push ke GitLab.\n"
            f"{(out or err)[:1500]}"
        )
    except Exception as exc:
        return f"Gagal menjalankan /code: {exc}"
    finally:
        Antigravity_LOCK.release()


def handle_approve(args: List[str], state: Dict[str, Any], state_path: Path = STATE_FILE) -> str:
    if len(args) != 1:
        return "Format: /approve <deploy-dev | rollback-dev | push:<branch>>"
    item = args[0]
    if item in {"deploy-dev", "rollback-dev"}:
        state["pending_confirm"] = {"action": item}
        save_state(state, state_path)
        return f"Konfirmasi `{item}`?\nBalas 1 untuk konfirmasi atau 2 untuk batal."
    if item.startswith("push:") and item in state.get("pending_approvals", {}):
        state["pending_confirm"] = {"action": "push", "approval_key": item}
        save_state(state, state_path)
        return f"Konfirmasi push branch `{item.split(':', 1)[1]}` ke GitLab?\nBalas 1 untuk konfirmasi atau 2 untuk batal."
    return f"Approval tidak ditemukan atau tidak valid: {item}"


def execute_confirmation(choice: str, cfg: Dict[str, Any], state: Dict[str, Any], state_path: Path = STATE_FILE) -> str:
    pending = state.get("pending_confirm")
    if not pending:
        return "Perintah tidak dikenal. Ketik /help untuk daftar perintah."
    state["pending_confirm"] = None
    save_state(state, state_path)
    if choice == "2":
        return "Aksi dibatalkan."
    action = pending["action"]
    if action == "restart":
        if not RESTART_LOCK.acquire(blocking=False):
            return "Restart lain sedang berlangsung."
        try:
            rc, out, err = run_cmd(["kubectl", "rollout", "restart", f"deployment/{pending['deploy']}", "-n", pending["ns"]])
            return out if rc == 0 else f"Restart gagal: {err}"
        finally:
            RESTART_LOCK.release()
    if action == "rollback-dev":
        rc, out, err = run_cmd(["kubectl", "rollout", "undo", "deployment/devops-webapp-ha", "-n", "dev"])
        return out if rc == 0 else f"Rollback dev gagal: {err}"
    if action == "deploy-dev":
        rc, out, err = run_cmd(["kubectl", "rollout", "status", "deployment/devops-webapp-ha", "-n", "dev", "--timeout=60s"])
        return out if rc == 0 else f"Cek deploy-dev gagal: {err}"
    if action == "push":
        key = pending["approval_key"]
        info = state.get("pending_approvals", {}).pop(key, None)
        save_state(state, state_path)
        if not info:
            return "Approval push sudah kedaluwarsa."
        rc, out, err = run_cmd(["git", "push", "-u", "origin", info["branch"]], cwd=cfg["REPO_DIR"])
        return f"Push `{info['branch']}` berhasil.\n{out}" if rc == 0 else f"Push gagal: {err}"
    if action == "deploy_repo":
        return execute_deploy_repo(pending["git_url"], pending["app_name"], cfg)
    return "Aksi tidak dikenal."


GIT_URL_RE = re.compile(r"https://(?:github\.com|gitlab\.[a-zA-Z0-9.-]+)/[A-Za-z0-9._-]+/[A-Za-z0-9._-]+(?:\.git)?")


def detect_stack_and_db(repo_dir: Path) -> Dict[str, Any]:
    """Inspect a cloned repository for Dockerfile, language stack, and database dependencies."""
    has_dockerfile = (repo_dir / "Dockerfile").is_file()
    has_compose = any((repo_dir / f).is_file() for f in ("docker-compose.yml", "docker-compose.yaml", "compose.yml"))
    stack = "static"
    dbs: List[str] = []
    haystack = ""
    if (repo_dir / "package.json").is_file():
        stack = "nodejs"
        haystack += (repo_dir / "package.json").read_text(errors="ignore").lower()
    elif (repo_dir / "requirements.txt").is_file():
        stack = "python"
        haystack += (repo_dir / "requirements.txt").read_text(errors="ignore").lower()
    elif (repo_dir / "go.mod").is_file():
        stack = "golang"
    for f in ("docker-compose.yml", "docker-compose.yaml", ".env.example"):
        if (repo_dir / f).is_file():
            haystack += "\n" + (repo_dir / f).read_text(errors="ignore").lower()
    for db_name, keys in [("postgresql", ("postgres", "psycopg", "pg")), ("mysql", ("mysql", "mariadb", "pymysql")), ("mongodb", ("mongo", "mongoose")), ("redis", ("redis", "ioredis"))]:
        if any(k in haystack for k in keys):
            dbs.append(db_name)
    return {"has_dockerfile": has_dockerfile, "has_compose": has_compose, "stack": stack, "databases": dbs}


def handle_deploy_repo_request(git_url: str, app_name: Optional[str], state: Dict[str, Any], state_path: Path) -> str:
    if not GIT_URL_RE.fullmatch(git_url):
        return "URL repository tidak valid. Gunakan URL HTTPS GitHub atau GitLab yang sah."
    derived = git_url.rstrip("/").rsplit("/", 1)[-1].removesuffix(".git").lower()
    derived = re.sub(r"[^a-z0-9-]+", "-", derived).strip("-")[:40] or "custom-app"
    app = (app_name or derived).lower()
    if not REPO_CREATE_RE.match(app):
        return "Nama aplikasi tidak valid. Gunakan huruf kecil, angka, dan tanda hubung."
    state["pending_confirm"] = {"action": "deploy_repo", "git_url": git_url, "app_name": app}
    save_state(state, state_path)
    return (
        f"Siap menjalankan alur Self-Service Deploy:\n"
        f"• Source: `{git_url}`\n"
        f"• Target Repo GitLab & App: `{app}`\n"
        f"• Alur: Clone -> Cek Stack/DB -> Buat Repo GitLab + `.gitlab-ci.yml` -> Pipeline Dev -> Approval `/deploy-prod {app}`\n\n"
        f"Balas 1 untuk mulai atau 2 untuk batal."
    )


def execute_deploy_repo(git_url: str, app_name: str, cfg: Dict[str, Any]) -> str:
    if not Antigravity_LOCK.acquire(blocking=False):
        return "Proses coding/deploy lain sedang berjalan (concurrency=1). Tunggu sampai selesai."
    tmp_dir = Path(f"/tmp/deploy-{app_name}-{int(time.time())}")
    try:
        rc, _, err = run_cmd(["git", "clone", "--depth", "1", git_url, str(tmp_dir)], timeout=90)
        if rc != 0:
            return f"Gagal meng-clone `{git_url}`: {err}"
        info = detect_stack_and_db(tmp_dir)
        if info["databases"]:
            db_note = (
                f"Terdeteksi dependensi database ({', '.join(info['databases'])}). "
                "Untuk keamanan data, manifest database (StatefulSet + PVC + Secret) memerlukan review/approval DevOps Engineer."
            )
        else:
            db_note = "Tidak ada dependensi database eksternal terdeteksi."

        try:
            _, proj = gitlab_api("POST", "/projects", cfg, {"name": app_name, "path": app_name, "visibility": "private"})
            gl_repo = proj.get("http_url_to_repo", "")
            if cfg.get("GITLAB_TOKEN") and gl_repo.startswith("https://"):
                auth_repo = gl_repo.replace("https://", f"https://oauth2:{cfg['GITLAB_TOKEN']}@")
                run_cmd(["git", "remote", "set-url", "origin", auth_repo], cwd=tmp_dir)
                run_cmd(["git", "push", "-u", "origin", "HEAD:main"], cwd=tmp_dir, timeout=60)
        except Exception as exc:
            return f"Clone & deteksi selesai (stack={info['stack']}, Dockerfile={info['has_dockerfile']}), namun push ke GitLab gagal: {exc}\n{db_note}"

        return (
            f"Deploy self-service `{app_name}` dimulai!\n"
            f"• Stack terdeteksi: {info['stack']} | Dockerfile: {info['has_dockerfile']}\n"
            f"• Info DB: {db_note}\n"
            f"• GitLab Repo privat `{app_name}` siap.\n"
            f"Cek `/pipelines {app_name}` lalu kirim `/deploy-prod {app_name}` untuk rilis production."
        )
    finally:
        Antigravity_LOCK.release()
        run_cmd(["rm", "-rf", str(tmp_dir)], timeout=15)


def handle_newrepo(args: List[str], cfg: Dict[str, Any], api_fn: Callable[..., Tuple[int, Any]] = gitlab_api) -> str:
    if len(args) != 1:
        return "Format: /newrepo <nama-repo>"
    name = args[0]
    if not REPO_CREATE_RE.match(name):
        return "Nama repo tidak valid. Gunakan huruf kecil, angka, dan tanda hubung (contoh: my-webapp)."
    try:
        _, proj = api_fn("POST", "/projects", cfg, {"name": name, "path": name, "visibility": "private"})
        pid = proj["id"]
        ci_template = (cfg["REPO_DIR"] / ".gitlab-ci.yml").read_text(encoding="utf-8") if (cfg["REPO_DIR"] / ".gitlab-ci.yml").is_file() else "stages:\n  - build\n"
        api_fn(
            "POST",
            f"/projects/{pid}/repository/files/.gitlab-ci.yml",
            cfg,
            {"branch": "main", "content": ci_template, "commit_message": "chore: add .gitlab-ci.yml via Hermes Bot"},
        )
        return f"Repository `{proj.get('path_with_namespace', name)}` berhasil dibuat lengkap dengan `.gitlab-ci.yml`."
    except Exception as exc:
        return f"Gagal membuat repo GitLab: {exc}"


def handle_pipelines(args: List[str], cfg: Dict[str, Any], api_fn: Callable[..., Tuple[int, Any]] = gitlab_api) -> str:
    if len(args) > 1:
        return "Format: /pipelines [nama-project]"
    project = args[0] if args else "devops-webapp-ha"
    if not PROJECT_NAME_RE.match(project):
        return "Nama project tidak valid."
    encoded = urllib.parse.quote(f"{cfg['GITLAB_NAMESPACE']}/{project}", safe="")
    try:
        _, pipes = api_fn("GET", f"/projects/{encoded}/pipelines?per_page=5", cfg, None)
        if not pipes:
            return f"Belum ada pipeline untuk {project}."
        lines = [f"Pipeline terbaru `{project}`:"]
        for p in pipes:
            lines.append(f"- #{p['id']} [{p['status'].upper()}] ref={p.get('ref')} ({p.get('web_url', '')})")
        return "\n".join(lines)
    except Exception as exc:
        return f"Gagal mengambil pipeline: {exc}"


def handle_deploy_prod(args: List[str], cfg: Dict[str, Any], api_fn: Callable[..., Tuple[int, Any]] = gitlab_api) -> str:
    if len(args) > 1:
        return "Format: /deploy-prod [nama-project]"
    project = args[0] if args else "devops-webapp-ha"
    if not PROJECT_NAME_RE.match(project):
        return "Nama project tidak valid."
    encoded = urllib.parse.quote(f"{cfg['GITLAB_NAMESPACE']}/{project}", safe="")
    try:
        _, pipes = api_fn("GET", f"/projects/{encoded}/pipelines?per_page=1", cfg, None)
        if not pipes:
            return f"Tidak ada pipeline pada {project}."
        pid = pipes[0]["id"]
        _, jobs = api_fn("GET", f"/projects/{encoded}/pipelines/{pid}/jobs", cfg, None)
        prod_job = next((j for j in jobs if j.get("name") == "deploy-production"), None)
        if not prod_job:
            return f"Job `deploy-production` tidak ditemukan pada pipeline #{pid}."
        if prod_job.get("status") != "manual":
            return f"Job deploy-production pada #{pid} bukan status manual (status: {prod_job.get('status')})."
        api_fn("POST", f"/projects/{encoded}/jobs/{prod_job['id']}/play", cfg, None)
        return f"Production deployment untuk `{project}` (pipeline #{pid}) berhasil dipicu."
    except Exception as exc:
        return f"Gagal memicu deploy production: {exc}"


def dispatch_message(
    user_id: Any,
    chat_id: Any,
    raw_text: str,
    cfg: Optional[Dict[str, Any]] = None,
    state_path: Path = STATE_FILE,
) -> str:
    cfg = cfg or get_config()
    if not is_authorized(user_id, cfg["TELEGRAM_ADMIN_USER_ID"]):
        return "Akses ditolak: User ID tidak terdaftar pada allowlist administrator."

    text = (raw_text or "").strip()
    if not text:
        return "Perintah tidak dikenal. Ketik /help untuk daftar perintah."

    state = load_state(state_path)
    if text in {"1", "2"} and state.get("pending_confirm"):
        return execute_confirmation(text, cfg, state, state_path)

    if not text.startswith("/"):
        url_match = GIT_URL_RE.search(text)
        lowered = text.lower()
        if url_match and any(w in lowered for w in ("deploy", "jalankan", "pasang", "rilis")):
            return handle_deploy_repo_request(url_match.group(0), None, state, state_path)
        return "Perintah tidak dikenal. Ketik /help untuk daftar perintah."

    parts = text.split()
    cmd = parts[0].split("@", 1)[0]
    args = parts[1:]

    if cmd in {"/start", "/help"}:
        return format_help(state)
    if cmd == "/status":
        return handle_status(args)
    if cmd == "/alerts":
        return handle_alerts(cfg, args=args)
    if cmd == "/pods":
        return handle_pods(args)
    if cmd == "/logs":
        return handle_logs(args)
    if cmd == "/restart":
        return handle_restart(args, state, state_path)
    if cmd == "/model":
        return handle_model(args, state, state_path)
    if cmd == "/resume":
        return handle_resume(args, state, state_path)
    if cmd == "/new":
        return handle_new(state, state_path)
    if cmd == "/files":
        return handle_files(args, cfg, state, state_path)
    if cmd == "/getfile":
        return handle_getfile(args, chat_id, cfg, state)
    if cmd == "/code":
        task = text[len(parts[0]) :].strip()
        return handle_code(task, cfg, state, state_path)
    if cmd == "/newrepo":
        return handle_newrepo(args, cfg)
    if cmd == "/deploy-repo":
        if not (1 <= len(args) <= 2):
            return "Format: /deploy-repo <https-git-url> [nama-app]"
        return handle_deploy_repo_request(args[0], args[1] if len(args) == 2 else None, state, state_path)
    if cmd == "/pipelines":
        return handle_pipelines(args, cfg)
    if cmd == "/deploy-prod":
        return handle_deploy_prod(args, cfg)
    if cmd == "/approve":
        return handle_approve(args, state, state_path)

    return "Perintah tidak dikenal. Ketik /help untuk daftar perintah."


def poll_loop() -> None:
    load_dotenv(BASE_DIR / ".env")
    cfg = get_config()
    if not cfg["TELEGRAM_BOT_TOKEN"] or "replace-with" in cfg["TELEGRAM_BOT_TOKEN"]:
        print("TELEGRAM_BOT_TOKEN belum diisi di .env", file=sys.stderr)
        sys.exit(1)
    if not cfg["TELEGRAM_ADMIN_USER_ID"] or "replace-with" in cfg["TELEGRAM_ADMIN_USER_ID"]:
        print("TELEGRAM_ADMIN_USER_ID belum diisi di .env", file=sys.stderr)
        sys.exit(1)

    offset = 0
    tok = cfg["TELEGRAM_BOT_TOKEN"]
    print("Hermes DevOps Control Center Bot started.")
    while True:
        try:
            url = f"https://api.telegram.org/bot{tok}/getUpdates?timeout=15&offset={offset}"
            raw = _urlopen_ipv4(urllib.request.Request(url, method="GET"), timeout=25)
            data = json.loads(raw.decode("utf-8"))
            for upd in data.get("result", []):
                offset = upd["update_id"] + 1
                msg = upd.get("message") or {}
                chat = msg.get("chat") or {}
                sender = msg.get("from") or {}
                text = msg.get("text")
                if not text or "id" not in chat:
                    continue
                reply = dispatch_message(sender.get("id"), chat["id"], text, cfg=cfg)
                if reply:
                    send_message(chat["id"], reply, token=tok)
        except Exception as exc:
            print(f"WARN poll_loop: {exc}", file=sys.stderr)
            time.sleep(3)


if __name__ == "__main__":
    poll_loop()
