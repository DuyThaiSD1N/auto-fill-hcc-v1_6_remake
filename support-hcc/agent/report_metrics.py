"""Chạy trên từng máy chủ (asrock, máy dự phòng Lai Châu, Spark…): đọc CPU / RAM / đĩa / GPU / container rồi đẩy
lên web support mỗi ``--every`` giây. Chỉ dùng thư viện chuẩn + ``nvidia-smi`` / ``docker`` nếu có.

    SUPPORT_URL=https://<web-support> SUPPORT_PUSH_TOKEN=... python3 report_metrics.py --host asrock --every 30
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import time
import urllib.request


def _cpu_times() -> tuple[int, int]:
    with open("/proc/stat", encoding="ascii") as fh:
        parts = [int(x) for x in fh.readline().split()[1:]]
    idle = parts[3] + (parts[4] if len(parts) > 4 else 0)
    return idle, sum(parts)


def cpu_percent(interval: float = 1.0) -> float | None:
    try:
        i1, t1 = _cpu_times()
        time.sleep(interval)
        i2, t2 = _cpu_times()
    except OSError:
        return None
    return round(100 * (1 - (i2 - i1) / max(t2 - t1, 1)), 1)


def ram_percent() -> float | None:
    try:
        info = {}
        with open("/proc/meminfo", encoding="ascii") as fh:
            for line in fh:
                k, v = line.split(":", 1)
                info[k] = int(v.split()[0])
        return round(100 * (1 - info["MemAvailable"] / info["MemTotal"]), 1)
    except (OSError, KeyError, ValueError):
        return None


def disk_percent(path: str) -> float | None:
    try:
        du = shutil.disk_usage(path)
        return round(100 * du.used / du.total, 1)
    except OSError:
        return None


def gpus() -> list[dict]:
    if not shutil.which("nvidia-smi"):
        return []
    try:
        out = subprocess.run(
            ["nvidia-smi", "--query-gpu=index,name,utilization.gpu,memory.used,memory.total,temperature.gpu",
             "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=15, check=True).stdout
    except (subprocess.SubprocessError, OSError):
        return []
    rows = []
    for line in out.strip().splitlines():
        p = [x.strip() for x in line.split(",")]
        try:
            used, total = float(p[3]), float(p[4])
            rows.append({"index": int(p[0]), "name": p[1], "util": float(p[2]), "mem_used_mb": used,
                         "mem_total_mb": total, "mem": round(100 * used / total, 1) if total else None,
                         "temp": float(p[5])})
        except (IndexError, ValueError):
            continue
    return rows


def containers() -> list[dict]:
    if not shutil.which("docker"):
        return []
    try:
        out = subprocess.run(["docker", "ps", "-a", "--format", "{{.Names}}|{{.State}}|{{.Status}}"],
                             capture_output=True, text=True, timeout=15, check=True).stdout
    except (subprocess.SubprocessError, OSError):
        return []
    watch = [w for w in os.environ.get("SUPPORT_WATCH_CONTAINERS", "").split(",") if w]
    rows = []
    for line in out.strip().splitlines():
        name, state, status = (line.split("|") + ["", ""])[:3]
        if watch and not any(w in name for w in watch):
            continue
        rows.append({"name": name, "state": state, "status": status})
    return rows


def sample(host: str, label: str, disk_path: str) -> dict:
    g = gpus()
    try:
        load1 = os.getloadavg()[0]
    except (OSError, AttributeError):
        load1 = None
    return {"host": host, "label": label, "cpu": cpu_percent(), "ram": ram_percent(), "disk": disk_percent(disk_path),
            "gpu": max((x["util"] for x in g), default=None), "gpu_mem": max((x["mem"] or 0 for x in g), default=None),
            "load1": load1, "gpus": g, "containers": containers()}


def push(url: str, token: str, payload: dict) -> None:
    req = urllib.request.Request(f"{url.rstrip('/')}/api/infra/push", data=json.dumps(payload).encode(),
                                 method="POST", headers={"Content-Type": "application/json",
                                                         "Authorization": f"Bearer {token}"})
    urllib.request.urlopen(req, timeout=15).read()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", required=True)
    ap.add_argument("--label", default="")
    ap.add_argument("--every", type=int, default=30)
    ap.add_argument("--disk", default="/")
    ap.add_argument("--once", action="store_true")
    args = ap.parse_args()
    url, token = os.environ["SUPPORT_URL"], os.environ["SUPPORT_PUSH_TOKEN"]
    while True:
        try:
            push(url, token, sample(args.host, args.label, args.disk))
        except Exception as exc:  # noqa: BLE001
            print(f"gửi số liệu lỗi: {exc}", flush=True)
        if args.once:
            return
        time.sleep(max(args.every - 1, 5))


if __name__ == "__main__":
    main()
