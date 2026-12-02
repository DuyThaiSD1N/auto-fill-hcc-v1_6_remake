"""Lưu / đọc phiếu Mẫu 01 — collection `citizen_surveys`, mỗi hồ sơ tối đa một phiếu (_id = mã hồ sơ).

Để collection riêng chứ không nhét vào `dossiers`: báo cáo đọc thẳng theo tài khoản + thời gian, và phiếu
không mất theo khi hồ sơ cũ được dọn / lưu trữ. Mức hài lòng chung vẫn chép sang `dossiers.rating` (flow
làm) để các màn thống kê đánh giá cũ đếm được.

Định danh công dân: chỉ họ tên người đánh giá TỰ ghi trên phiếu (answers.ho_ten, không bắt buộc). Đơn vị = tài khoản quầy tại thời điểm nộp phiếu (chép tỉnh / xã /
tên tài khoản vào phiếu, tài khoản đổi tên sau này cũng không làm lệch báo cáo cũ).
"""
import logging
from datetime import datetime, timezone

from app.citizen_survey import form
from app.db.mongo import get_db

COLLECTION = "citizen_surveys"
logger = logging.getLogger(__name__)


def build_doc(*, dossier_id: str, auth_user: dict, procedure_key: str, procedure_label: str,
              answers: dict, at: datetime | None = None) -> dict:
    now = at or datetime.now(timezone.utc)
    auth_user = auth_user or {}
    return {
        "_id": dossier_id,
        "form": form.FORM,
        "user_id": str(auth_user.get("id") or ""),
        "username": str(auth_user.get("username") or ""),
        "account_name": str(auth_user.get("name") or ""),
        "tinh": str(auth_user.get("tinh") or ""),
        "xa": str(auth_user.get("xa") or ""),
        "procedure_key": procedure_key or "",
        "procedure_label": procedure_label or procedure_key or "",
        "ngay": form.today_vn(),
        "answers": answers,
        "created_at": now,
    }


async def save(doc: dict) -> bool:
    """Ghi phiếu (gửi lại cùng hồ sơ thì ghi đè, không thành hai phiếu). Lỗi DB không được làm hỏng luồng đăng xuất."""
    if not doc.get("_id"):
        return False
    body = {key: value for key, value in doc.items() if key not in ("_id", "created_at")}
    try:
        await get_db()[COLLECTION].update_one(
            {"_id": doc["_id"]},
            {"$set": {**body, "updated_at": doc["created_at"]}, "$setOnInsert": {"created_at": doc["created_at"]}},
            upsert=True,
        )
        return True
    except Exception:  # noqa: BLE001
        logger.exception("Không lưu được phiếu đánh giá Mẫu 01 của hồ sơ %s", doc.get("_id"))
        return False


async def list_for(*, user_ids: list[str] | None, date_from: datetime | None, date_to: datetime | None,
                   limit: int = 20000) -> list[dict]:
    """Phiếu của các tài khoản (None = mọi tài khoản) nộp trong [date_from, date_to), cũ → mới."""
    query: dict = {"form": form.FORM}
    if user_ids is not None:
        ids = sorted({str(x) for x in user_ids if x})
        if not ids:
            return []
        query["user_id"] = {"$in": ids}
    when: dict = {}
    if date_from:
        when["$gte"] = date_from
    if date_to:
        when["$lt"] = date_to
    if when:
        query["created_at"] = when
    try:
        cursor = get_db()[COLLECTION].find(query).sort("created_at", 1)
        return await cursor.to_list(length=limit)
    except Exception:  # noqa: BLE001 — báo cáo chính vẫn phải xuất được khi phần phiếu lỗi
        logger.exception("Không đọc được phiếu đánh giá Mẫu 01")
        return []
