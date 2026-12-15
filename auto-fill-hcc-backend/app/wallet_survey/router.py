"""Khảo sát ví giấy tờ Cổng DVC quốc gia (thử nghiệm, chạy ngầm — CHƯA gắn vào thủ tục nào).

Hai extension gom hồ sơ cá nhân + danh sách/chi tiết hồ sơ + tài liệu điện tử của công dân trên
dichvucong.gov.vn rồi POST lên đây (Bearer tài khoản quầy). BE KHÔNG giữ dữ liệu người dân trên
server chính: đóng gói type ``citizen_wallet`` gửi THẲNG kho (hcc-vault) rồi thôi; kho lỗi thì giữ
tạm ``citizen_wallets`` cho archiver gửi lại và xoá. Không API quản trị/Monitor nào đọc collection
này. Mẫu theo app/page_snapshots/relay.py.
"""
from __future__ import annotations

import json
import logging
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Request

from app.archive.client import VaultClient
from app.archive.config import archive_settings
from app.core.deps import require_auth
from app.core.errors import AppError
from app.db.mongo import get_db

logger = logging.getLogger("app.wallet_survey")

router = APIRouter(prefix="/api/v1/assistant", tags=["assistant"])

COLL = "citizen_wallets"
MAX_BODY_BYTES = 8 * 1024 * 1024
# Chỉ giữ các khoá khảo sát cần; bỏ phần thừa extension lỡ gửi kèm.
_WALLET_KEYS = ("v", "source", "ext", "ext_version", "citizen_id", "collected_at", "sent_at",
                "profile", "dossiers", "edocuments", "timings")

_client: VaultClient | None = None


def _vault() -> VaultClient:
    global _client
    if _client is None:
        _client = VaultClient()
    return _client


def _build_bundle(wallet: dict, user: dict) -> dict:
    return {
        "v": 1,
        "type": "citizen_wallet",
        "id": uuid.uuid4().hex,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "experience": "wallet",
        # Đơn vị = tài khoản QUẦY gửi gói (kho/viewer lọc khảo sát theo đơn vị). Dữ liệu ví là của công dân.
        "unit": {"user_id": str(user.get("id") or ""), "username": user.get("username"), "name": user.get("name")},
        "wallet": wallet,
        "files": [],
    }


@router.post("/wallet-survey")
async def wallet_survey(request: Request, user: dict = Depends(require_auth)) -> dict:
    # Không có kho thì không nhận: dữ liệu công dân không được nằm lại server chính.
    if not archive_settings.enabled:
        raise AppError("WALLET_SURVEY_DISABLED", "Chưa bật kho lưu trữ", 403)
    raw = await request.body()
    if len(raw) > MAX_BODY_BYTES:
        raise AppError("WALLET_SURVEY_TOO_LARGE", "Gói khảo sát quá lớn", 413)
    try:
        body = json.loads(raw)
    except ValueError:
        raise AppError("WALLET_SURVEY_INVALID", "Gói không phải JSON", 422) from None
    if not isinstance(body, dict) or not body.get("citizen_id"):
        raise AppError("WALLET_SURVEY_INVALID", "Thiếu citizen_id", 422)

    wallet = {k: body[k] for k in _WALLET_KEYS if k in body}
    bundle = _build_bundle(wallet, user)
    try:
        await _vault().send(bundle, {})
        return {"ok": True, "id": bundle["id"]}
    except Exception as exc:  # noqa: BLE001 — kho lỗi: giữ tạm cho archiver gửi lại, đừng để extension mất gói
        logger.warning("[wallet_survey] gửi kho lỗi, chờ gửi lại: %s %s", type(exc).__name__, exc)
        await get_db()[COLL].insert_one(
            {"_id": bundle["id"], "bundle": bundle, "created_at": datetime.now(timezone.utc)})
        return {"ok": True, "id": bundle["id"], "queued": True}
