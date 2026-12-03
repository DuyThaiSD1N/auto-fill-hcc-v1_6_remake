"""Cài đặt của CHÍNH tài khoản đang đăng nhập, dùng chung cho cả hai extension.

Lưu trong document user (`users.account_settings`) chứ không ở máy quầy: máy quầy dùng chung
nhiều cán bộ, và cán bộ đổi máy vẫn giữ cài đặt. Khoá thiếu trong DB = giá trị ở DEFAULTS —
tài khoản cũ chưa từng lưu chạy y hành vi trước khi có cài đặt.
"""
from bson import ObjectId

from app.citizen_survey import form as survey_form
from app.db.mongo import get_db
from app.locations.lookup import location_for

FIELD = "account_settings"

DEFAULTS: dict[str, object] = {
    # Đổi tên tệp theo loại giấy tờ khi đính kèm lên cổng (extension quyết định tên tệp).
    "renameAttachmentFiles": True,
    # Handfree: lấy người nộp theo tờ khai (bỏ so khớp tài khoản đăng nhập) → options.submitterMode của pipeline.
    "submitterFromDeclaration": False,
    # Handfree, chứng thực bản sao + cấp bản sao từ sổ gốc: tới bước Thành phần hồ sơ thì hỏi công dân có dùng lại giấy
    # tờ đã ký số trong Ví cá nhân của cổng không (chat/wallet_reuse.py). Tắt mặc định: tài khoản tự bật trong Cài đặt.
    "reuseWalletDocuments": False,
    # Handfree: tỉ lệ cỡ chữ của khung Trợ lý (extension phóng cả khung). Khoảng 0.9–1.3 do router chặn: nhỏ hơn thì
    # chữ phụ dưới 10px khó đọc, lớn hơn thì khung 400px còn chưa tới 310px, các khối rộng bị vỡ.
    "fontScale": 1.0,
    # Handfree: giọng đọc + tốc độ cán bộ chọn. Rỗng / null = theo mặc định ở web quản trị (tab Giọng nói), giọng không
    # còn trong bảng thì BE dùng giọng dự phòng (voice/store.py) — lưu ở đây không cần kiểm lại.
    "ttsVoiceVi": "",
    "ttsVoiceHmong": "",
    "ttsTempo": None,
    # Handfree, CHỈ tài khoản Ninh Bình: nộp xong hồ sơ thì hiện phiếu đánh giá Mẫu 01 thay phiếu nhanh 5 mức
    # (app/citizen_survey). Bật mặc định theo yêu cầu người dùng 02/12/2026; tài khoản tự tắt trong Cài đặt.
    survey_form.SETTING: True,
    # Handfree, CHỈ tài khoản Bắc Ninh: trợ lý mở "Dịch vụ công của tôi" trên Cổng DVC quốc gia, quét hồ sơ công dân
    # chưa đánh giá và bấm đánh giá hộ (chat/dvc_rating.py). Mặc định thật tính theo đơn vị ở dvc_rating_default().
    "dvcRatingAssist": True,
}

DVC_RATING_SETTING = "dvcRatingAssist"
DVC_RATING_AVAILABLE = "dvcRatingAssistAvailable"
DVC_RATING_PROVINCE_SLUG = "bacninh"
# Đơn vị Bắc Ninh mặc định TẮT (tự bật trong Cài đặt); đơn vị Bắc Ninh khác mặc định bật. Tên xã chuẩn của location_for.
DVC_RATING_DEFAULT_OFF_WARDS = frozenset({"Phường Việt Yên"})


def survey_available(user: dict) -> bool:
    """Tài khoản có được dùng phiếu Mẫu 01 không (tỉnh của tài khoản là Ninh Bình)."""
    loc = location_for((user or {}).get("tinh"), None) or {}
    return loc.get("province_slug") == survey_form.PROVINCE_SLUG


def dvc_rating_available(user: dict) -> bool:
    """Tài khoản có được dùng "Đánh giá hồ sơ trên dịch vụ công" không (tỉnh của tài khoản là Bắc Ninh)."""
    loc = location_for((user or {}).get("tinh"), None) or {}
    return loc.get("province_slug") == DVC_RATING_PROVINCE_SLUG


def dvc_rating_default(user: dict) -> bool:
    """Giá trị khi tài khoản chưa tự lưu cài đặt: bật cho đơn vị Bắc Ninh, trừ các đơn vị trong DVC_RATING_DEFAULT_OFF_WARDS."""
    if not dvc_rating_available(user):
        return False
    ward = (location_for((user or {}).get("tinh"), (user or {}).get("xa")) or {}).get("ward") or ""
    return ward not in DVC_RATING_DEFAULT_OFF_WARDS


def resolve(user: dict) -> dict[str, object]:
    stored = user.get(FIELD) or {}
    if not isinstance(stored, dict):
        stored = {}
    result = {key: stored.get(key, default) for key, default in DEFAULTS.items()}
    # Chỉ đọc, không lưu: extension chỉ hiện công tắc phiếu Mẫu 01 cho tài khoản Ninh Bình.
    result[survey_form.AVAILABLE] = survey_available(user)
    if DVC_RATING_SETTING not in stored:
        result[DVC_RATING_SETTING] = dvc_rating_default(user)
    # Chỉ đọc: extension chỉ hiện công tắc + nút "Đánh giá hồ sơ trên dịch vụ công" cho tài khoản Bắc Ninh.
    result[DVC_RATING_AVAILABLE] = dvc_rating_available(user)
    return result


async def update(user: dict, changes: dict[str, object]) -> dict[str, object]:
    changes = {key: value for key, value in changes.items() if key in DEFAULTS and value is not None}
    if not changes:
        return resolve(user)
    doc = await get_db().users.find_one_and_update(
        {"_id": ObjectId(user["id"])},
        {"$set": {f"{FIELD}.{key}": value for key, value in changes.items()}},
        projection={FIELD: 1, "tinh": 1, "xa": 1},
        return_document=True,
    )
    return resolve(doc or {})
