"""Nội dung phiếu đánh giá Mẫu 01 (người dân) — NGUỒN DUY NHẤT cho câu chữ và mã đáp án.

Chép từ tệp mẫu `mau-01-nguoi-dan.html` người dùng gửi ngày 02/12/2026. Extension trợ lý dựng card từ
`CARD` (server-driven), BE chuẩn hoá câu trả lời bằng `normalize`, file Excel đọc nhãn cũng từ đây —
sửa câu chữ một chỗ là cả ba khớp nhau.

Khác tệp mẫu:
- Bỏ "Nơi thực hiện / Đơn vị" và "Thủ tục" khỏi phiếu: hệ thống đã biết. Đơn vị lấy theo TÀI KHOẢN
  (tỉnh / xã của tài khoản quầy), thủ tục lấy theo hồ sơ vừa nộp trong phiên trợ lý.
- Bỏ ô "Ngày": BE ghi ngày nộp phiếu theo giờ Việt Nam.
- Thêm ô "Họ và tên người đánh giá" (02/12/2026), lưu cùng câu trả lời và ra cột riêng trong Excel. Từ 03/12/2026
  BẮT BUỘC (người dùng yêu cầu): extension chặn gửi khi trống, BE cũng không lưu phiếu thiếu tên (`normalize`).

Áp dụng khi: tài khoản thuộc Ninh Bình + cài đặt `citizenSurveyMau01` bật + extension khai
`supportsSurveyMau01`. Thiếu một điều kiện thì trợ lý hiện phiếu đánh giá nhanh 5 mức như cũ.
"""
from datetime import datetime, timedelta, timezone

FORM = "mau01"
PROVINCE_SLUG = "ninhbinh"
SETTING = "citizenSurveyMau01"
AVAILABLE = "citizenSurveyMau01Available"
ACTION = "survey_mau01"  # extension gửi `__action:survey_mau01:{json câu trả lời}`; bỏ qua dùng chung `rate_skip`

# Mã 1..4 như tệp mẫu (value = vị trí + 1); 0 = "Không sử dụng" (chỉ các dòng trong NA_ITEMS).
LEVELS = ["Rất hài lòng", "Hài lòng", "Bình thường", "Chưa hài lòng"]
NOT_USED = "Không sử dụng"

# Họ tên người đánh giá (người dùng thêm ngày 02/12/2026): ô chữ một dòng. BẮT BUỘC từ 03/12/2026 (`required`):
# để trống thì extension tô đỏ, không gửi; client cũ không biết cờ này gửi lên thiếu tên thì BE không lưu, hiện lại phiếu.
NAME_KEY = "ho_ten"
NAME_MAX = 100

META = [
    {"k": NAME_KEY, "l": "Họ và tên người đánh giá", "type": "text", "required": True,
     "placeholder": "Nhập họ và tên"},
    {"k": "do_tuoi", "l": "Độ tuổi",
     "o": ["Dưới 30", "Từ 30 đến 45", "Từ 46 đến 60", "Trên 60"],
     "show": ["Dưới 30", "30 – 45", "46 – 60", "Trên 60"]},
    {"k": "cach", "l": "Cách sử dụng", "hint": "chọn được nhiều",
     "o": ["Nói bằng giọng nói", "Thao tác trên màn hình", "Công chức hỗ trợ"], "multi": True},
]

ITEMS = [
    "Hướng dẫn của Trợ lý dễ hiểu, dễ làm theo",
    "Giọng nói của Trợ lý rõ ràng, dễ nghe (nếu có sử dụng)",
    "Được hướng dẫn đầy đủ giấy tờ, thành phần hồ sơ cần nộp",
    "Thông tin trên giấy tờ được điền vào biểu mẫu nhanh, chính xác",
    "Thời gian thực hiện thủ tục",
    "Mức độ hài lòng chung khi sử dụng Trợ lý",
]
NA_ITEMS = [1]  # chỉ số (từ 0) các dòng có cột "Không sử dụng": dòng 2 giọng nói
OVERALL_ITEM = "r6"

MORE = [
    {"k": "q7", "n": 7, "l": "Trước khi Trợ lý đọc giấy tờ, Ông/Bà có được thông báo và hỏi ý kiến đồng ý không?",
     "o": ["Có", "Không", "Không nhớ"]},
    {"k": "q8", "n": 8, "l": "Hồ sơ của Ông/Bà có phải bổ sung, hoàn thiện thêm giấy tờ không?",
     "o": ["Không, nộp được ngay", "Có, phải bổ sung"]},
    {"k": "q9", "n": 9, "l": "So với dự kiến của Ông/Bà, thời gian làm thủ tục hôm nay:",
     "o": ["Nhanh hơn", "Như dự kiến", "Chậm hơn"]},
    {"k": "q10", "n": 10, "l": "Lần sau, Ông/Bà có muốn tiếp tục được hỗ trợ bằng Trợ lý không?",
     "o": ["Có", "Chưa rõ", "Không"]},
    {"k": "gop_y", "n": 11, "l": "Góp ý khác", "type": "area"},
]

NOTE_MAX = 2000
LOGOUT_DELAY_MS = 300_000  # hẹn tự đăng xuất khi phiếu đang mở (phiếu nhanh: 2 phút)

CARD = {
    "form": FORM,
    "title": "Phiếu đánh giá · Mẫu số 01",
    "subtitle": "Mời Ông/Bà dành 1 phút cho biết cảm nhận khi dùng Trợ lý.",
    "rateTitle": "Mức độ hài lòng",
    "rateHint": "Tích một ô ở mỗi dòng",
    "moreTitle": "Ý kiến khác",
    "levels": LEVELS,
    "notUsedLabel": NOT_USED,
    "meta": META,
    "items": ITEMS,
    "na": NA_ITEMS,
    "more": MORE,
    "notePlaceholder": "Có thể bỏ trống",
    "missingText": "Ông/Bà vui lòng điền hoặc chọn thêm {n} mục được tô đỏ.",
    "skipLabel": "Bỏ qua phần đánh giá",
    "submitLabel": "Gửi đánh giá",
    "privacy": "Ý kiến đánh giá không ảnh hưởng đến việc giải quyết hồ sơ",
    "thanks": "Trân trọng cảm ơn Ông/Bà!",
    "thanksSub": "Phiếu đánh giá đã được ghi nhận.",
}

# Mức hài lòng chung (dòng 6, mã 1..4) → mức của phiếu đánh giá nhanh (rating_card, 5..1) để màn
# "Đánh giá công dân" và cột Đánh giá của nhật ký hồ sơ vẫn đếm được hồ sơ Ninh Bình. Nhãn hai bên trùng nhau.
OVERALL_TO_RATING = {1: 5, 2: 4, 3: 3, 4: 2}

_VN_TZ = timezone(timedelta(hours=7))


def applies(conv: dict | None) -> bool:
    """Phiên trợ lý này hiện phiếu Mẫu 01 thay phiếu nhanh không."""
    conv = conv or {}
    caps = conv.get("client_capabilities") or {}
    return caps.get("supportsSurveyMau01") is True and (conv.get("auth_user") or {}).get(SETTING) is True


def card() -> dict:
    return {"kind": "survey_mau01", **CARD}


def item_keys() -> list[str]:
    return [f"r{i + 1}" for i in range(len(ITEMS))]


def level_text(key: str, value) -> str:
    """Nhãn của một câu trả lời dòng mức hài lòng ("" nếu bỏ trống)."""
    if value == 0:
        return NOT_USED
    if isinstance(value, int) and 1 <= value <= len(LEVELS):
        return LEVELS[value - 1]
    return ""


def today_vn() -> str:
    return datetime.now(_VN_TZ).strftime("%Y-%m-%d")


def normalize(payload: dict | None) -> tuple[dict, list[str]]:
    """Câu trả lời thô từ extension → (answers đã lọc, các khoá bắt buộc còn thiếu: họ tên trước, rồi các dòng r1..r6).

    Chỉ nhận đáp án nằm trong danh sách của phiếu: client lạ / bản cũ gửi gì khác thì bỏ, không ghi tuỳ ý vào DB.
    """
    raw = payload if isinstance(payload, dict) else {}
    answers: dict = {}
    missing: list[str] = []
    for q in META + MORE:
        key = q["k"]
        value = raw.get(key)
        if q.get("type") == "area":
            answers[key] = str(value or "").strip()[:NOTE_MAX]
        elif q.get("type") == "text":
            answers[key] = " ".join(str(value or "").split())[:NAME_MAX]
            if q.get("required") and not answers[key]:
                missing.append(key)
        elif q.get("multi"):
            picked = value if isinstance(value, list) else []
            answers[key] = [opt for opt in q["o"] if opt in picked]
        else:
            answers[key] = value if isinstance(value, str) and value in q["o"] else ""
    rates: dict[str, int] = {}
    raw_rates = raw.get("r") if isinstance(raw.get("r"), dict) else {}
    for index, key in enumerate(item_keys()):
        try:
            value = int(raw_rates.get(key))
        except (TypeError, ValueError):
            value = None
        allowed = set(range(1, len(LEVELS) + 1)) | ({0} if index in NA_ITEMS else set())
        if value in allowed:
            rates[key] = value
        else:
            missing.append(key)
    answers["r"] = rates
    return answers, missing


def overall_rating_level(answers: dict) -> int | None:
    return OVERALL_TO_RATING.get((answers.get("r") or {}).get(OVERALL_ITEM))
