"""Lưu / đọc phiếu Mẫu 01 — collection `citizen_surveys`, mỗi hồ sơ tối đa một phiếu (_id = mã hồ sơ).

Để collection riêng chứ không nhét vào `dossiers`: báo cáo đọc thẳng theo tài khoản + thời gian, và phiếu
không mất theo khi hồ sơ cũ được dọn / lưu trữ. Mức hài lòng chung vẫn chép sang `dossiers.rating` (flow
làm) để các màn thống kê đánh giá cũ đếm được.

Định danh công dân: chỉ họ tên người đánh giá TỰ ghi trên phiếu (answers.ho_ten, bắt buộc từ 03/12/2026). Đơn vị = tài khoản quầy tại thời điểm nộp phiếu (chép tỉnh / xã /
tên tài khoản vào phiếu, tài khoản đổi tên sau này cũng không làm lệch báo cáo cũ).

Ảnh toàn bộ phiếu đã điền (PNG, `image.render_png`, người dùng yêu cầu 03/12/2026) nằm ở collection riêng
`citizen_survey_images` cùng `_id`: báo cáo Excel đọc `citizen_surveys` hàng nghìn phiếu không phải kéo theo ảnh.
Ảnh ghi kèm `v` = `image.VERSION`; ảnh khác phiên bản (vd bản 1 còn in mã hồ sơ) coi như chưa có → lúc xuất vẽ lại.
"""
import asyncio
import logging
from datetime import datetime, timezone

from app.citizen_survey import form
from app.citizen_survey import image as survey_image
from app.db.mongo import get_db

COLLECTION = "citizen_surveys"
IMAGE_COLLECTION = "citizen_survey_images"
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
    """Ghi phiếu (gửi lại cùng hồ sơ thì ghi đè, không thành hai phiếu) rồi lưu ảnh cả phiếu.

    Lỗi DB / lỗi vẽ ảnh không được làm hỏng luồng đăng xuất. Ảnh lỗi thì phiếu vẫn lưu; lúc xuất ảnh
    trên web thống kê sẽ vẽ bù từ câu trả lời.
    """
    if not doc.get("_id"):
        return False
    body = {key: value for key, value in doc.items() if key not in ("_id", "created_at")}
    try:
        await get_db()[COLLECTION].update_one(
            {"_id": doc["_id"]},
            {"$set": {**body, "updated_at": doc["created_at"]}, "$setOnInsert": {"created_at": doc["created_at"]}},
            upsert=True,
        )
    except Exception:  # noqa: BLE001
        logger.exception("Không lưu được phiếu đánh giá Mẫu 01 của hồ sơ %s", doc.get("_id"))
        return False
    await save_image(doc)
    return True


async def render_image(doc: dict) -> bytes | None:
    """Vẽ ảnh phiếu trong luồng phụ (Pillow ~0,15 s/phiếu, không chặn event loop). Lỗi → None."""
    try:
        return await asyncio.to_thread(survey_image.render_png, doc)
    except Exception:  # noqa: BLE001
        logger.exception("Không vẽ được ảnh phiếu Mẫu 01 của hồ sơ %s", doc.get("_id"))
        return None


async def store_image(dossier_id: str, png: bytes) -> bool:
    now = datetime.now(timezone.utc)
    try:
        await get_db()[IMAGE_COLLECTION].update_one(
            {"_id": dossier_id},
            {"$set": {"form": form.FORM, "png": png, "size": len(png), "v": survey_image.VERSION, "updated_at": now},
             "$setOnInsert": {"created_at": now}},
            upsert=True,
        )
        return True
    except Exception:  # noqa: BLE001
        logger.exception("Không lưu được ảnh phiếu Mẫu 01 của hồ sơ %s", dossier_id)
        return False


async def save_image(doc: dict) -> bool:
    """Vẽ + lưu ảnh toàn bộ phiếu đã điền (gửi lại cùng hồ sơ thì ảnh mới đè ảnh cũ)."""
    if not doc.get("_id"):
        return False
    png = await render_image(doc)
    return bool(png) and await store_image(str(doc["_id"]), png)


async def images_for(dossier_ids: list[str]) -> dict[str, bytes]:
    """Ảnh đã lưu ĐÚNG phiên bản vẽ hiện tại của các hồ sơ (thiếu ảnh / ảnh bản cũ thì không có khoá → nơi gọi vẽ
    lại). Đọc theo lô để không vượt giới hạn một lượt."""
    found: dict[str, bytes] = {}
    ids = [str(x) for x in dossier_ids if x]
    try:
        for start in range(0, len(ids), 200):
            cursor = get_db()[IMAGE_COLLECTION].find(
                {"_id": {"$in": ids[start:start + 200]}, "v": survey_image.VERSION}, {"png": 1})
            for row in await cursor.to_list(length=None):
                if row.get("png"):
                    found[str(row["_id"])] = bytes(row["png"])
    except Exception:  # noqa: BLE001 — thiếu ảnh thì nơi gọi vẽ bù
        logger.exception("Không đọc được ảnh phiếu Mẫu 01")
    return found


def _query(user_ids: list[str] | None, date_from: datetime | None, date_to: datetime | None) -> dict | None:
    """Lọc phiếu theo tài khoản (None = mọi tài khoản) + kỳ; danh sách tài khoản rỗng → None (không có phiếu)."""
    query: dict = {"form": form.FORM}
    if user_ids is not None:
        ids = sorted({str(x) for x in user_ids if x})
        if not ids:
            return None
        query["user_id"] = {"$in": ids}
    when: dict = {}
    if date_from:
        when["$gte"] = date_from
    if date_to:
        when["$lt"] = date_to
    if when:
        query["created_at"] = when
    return query


async def count_for(*, user_ids: list[str] | None, date_from: datetime | None, date_to: datetime | None) -> int:
    """Số phiếu cùng bộ lọc với `list_for` (web thống kê hiện / ẩn nút xuất ảnh phiếu)."""
    query = _query(user_ids, date_from, date_to)
    if query is None:
        return 0
    try:
        return int(await get_db()[COLLECTION].count_documents(query))
    except Exception:  # noqa: BLE001
        logger.exception("Không đếm được phiếu đánh giá Mẫu 01")
        return 0


async def list_for(*, user_ids: list[str] | None, date_from: datetime | None, date_to: datetime | None,
                   limit: int = 20000) -> list[dict]:
    """Phiếu của các tài khoản (None = mọi tài khoản) nộp trong [date_from, date_to), cũ → mới."""
    query = _query(user_ids, date_from, date_to)
    if query is None:
        return []
    try:
        cursor = get_db()[COLLECTION].find(query).sort("created_at", 1)
        return await cursor.to_list(length=limit)
    except Exception:  # noqa: BLE001 — báo cáo chính vẫn phải xuất được khi phần phiếu lỗi
        logger.exception("Không đọc được phiếu đánh giá Mẫu 01")
        return []
