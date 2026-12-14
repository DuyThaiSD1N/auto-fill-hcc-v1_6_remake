"""Cấu hình đọc từ biến môi trường (xem .env.example). Không biến nào bắt buộc trừ khi bật phần tương ứng."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path


def _float(name: str, default: float) -> float:
    try:
        return float(os.environ.get(name, default))
    except ValueError:
        return default


def _int(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name, default))
    except ValueError:
        return default


def _targets(raw: str) -> list[tuple[str, str]]:
    """``tên=url,tên2=url2`` → [(tên, url)]. Dòng thiếu dấu = thì lấy chính url làm tên."""
    out = []
    for part in raw.split(","):
        part = part.strip()
        if not part:
            continue
        name, _, url = part.partition("=")
        out.append((name.strip(), url.strip()) if url else (part, part))
    return out


@dataclass
class Settings:
    vault_dir: Path = field(default_factory=lambda: Path(os.environ.get("SUPPORT_VAULT_DIR", "/vault")))
    state_dir: Path = field(default_factory=lambda: Path(os.environ.get("SUPPORT_STATE_DIR", "/state")))
    session_hours: int = field(default_factory=lambda: _int("SUPPORT_SESSION_HOURS", 12))
    # Lần quét đầu chỉ đọc gói nhận trong chừng này ngày; sau đó quét nối tiếp theo received_at.
    scan_days: int = field(default_factory=lambda: _int("SUPPORT_SCAN_DAYS", 3))
    scan_interval: int = field(default_factory=lambda: _int("SUPPORT_SCAN_SECONDS", 30))
    # Cùng một dấu vân tay ở từ chừng này đơn vị trong cửa sổ → nghi cổng đổi giao diện / sự cố diện rộng.
    spike_units: int = field(default_factory=lambda: _int("SUPPORT_SPIKE_UNITS", 3))
    spike_minutes: int = field(default_factory=lambda: _int("SUPPORT_SPIKE_MINUTES", 30))

    # Đồng bộ báo lỗi của xã từ backend (tài khoản admin của web thống kê). Không đặt → bỏ qua.
    be_url: str = field(default_factory=lambda: os.environ.get("SUPPORT_BE_URL", "").rstrip("/"))
    be_user: str = field(default_factory=lambda: os.environ.get("SUPPORT_BE_USER", ""))
    be_password: str = field(default_factory=lambda: os.environ.get("SUPPORT_BE_PASSWORD", ""))
    bug_sync_interval: int = field(default_factory=lambda: _int("SUPPORT_BUG_SYNC_SECONDS", 60))

    # Giám sát hạ tầng.
    health_targets: list[tuple[str, str]] = field(
        default_factory=lambda: _targets(os.environ.get("SUPPORT_HEALTH_TARGETS", "")))
    health_interval: int = field(default_factory=lambda: _int("SUPPORT_HEALTH_SECONDS", 30))
    health_slow_ms: int = field(default_factory=lambda: _int("SUPPORT_HEALTH_SLOW_MS", 3000))
    push_token: str = field(default_factory=lambda: os.environ.get("SUPPORT_PUSH_TOKEN", ""))
    cpu_max: float = field(default_factory=lambda: _float("SUPPORT_CPU_MAX", 90))
    ram_max: float = field(default_factory=lambda: _float("SUPPORT_RAM_MAX", 90))
    disk_max: float = field(default_factory=lambda: _float("SUPPORT_DISK_MAX", 90))
    gpu_max: float = field(default_factory=lambda: _float("SUPPORT_GPU_MAX", 97))
    gpu_mem_max: float = field(default_factory=lambda: _float("SUPPORT_GPU_MEM_MAX", 95))
    # Máy không gửi số liệu quá chừng này giây → báo mất liên lạc.
    metrics_stale: int = field(default_factory=lambda: _int("SUPPORT_METRICS_STALE_SECONDS", 180))
    keep_days: int = field(default_factory=lambda: _int("SUPPORT_KEEP_DAYS", 14))

    # Web Agent tự sửa (auto-test-hcc, 12008): nút "Gửi Agent tự sửa" mở form tạo ca điền sẵn mã lượt + mô tả.
    agent_web_url: str = field(default_factory=lambda: os.environ.get("SUPPORT_AGENT_WEB_URL", "").rstrip("/"))

    telegram_token: str = field(default_factory=lambda: os.environ.get("SUPPORT_TELEGRAM_TOKEN", ""))
    telegram_chat: str = field(default_factory=lambda: os.environ.get("SUPPORT_TELEGRAM_CHAT", ""))

    @property
    def bug_sync_enabled(self) -> bool:
        return bool(self.be_url and self.be_user and self.be_password)


settings = Settings()
