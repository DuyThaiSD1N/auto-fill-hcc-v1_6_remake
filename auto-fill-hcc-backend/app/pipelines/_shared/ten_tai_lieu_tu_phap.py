"""Tên tài liệu đính kèm các thủ tục Tư pháp (cổng Bộ Tư pháp và Cổng DVC quốc gia mới).

- Tối đa 45 ký tự, cắt ở ranh giới chữ; chỉ giữ chữ, số, khoảng trắng, gạch ngang (ô "Tên tài liệu" của cổng chỉ
  nhận vậy); bỏ đuôi tệp. Không dùng `normalize_document_name` (hàm cho TÊN TỆP: `Path.stem` cắt mất phần trước "/"
  và sau dấu chấm cuối).
- Thẻ CCCD/CMND → "Căn cước công dân <tên riêng> [mặt trước|mặt sau]"; giấy khai sinh → "<tên giấy> <tên riêng người
  được khai sinh>": hồ sơ hay có nhiều thẻ / giấy khai sinh, tên riêng đủ để phân biệt mà không ghi cả họ tên.
- LLM không đặt tên → tên tệp đã làm sạch khi nó đọc được như chữ; tên do máy sinh (ảnh "IMG_…", mã tải về, ngày giờ
  xuất tệp) không cho biết là giấy gì → "Giấy tờ kèm theo".
- Trùng tên → thêm " 2", " 3"… mà vẫn ≤ 45 ký tự.
"""

import os
import re
import unicodedata

from app.pipelines._shared.naming import fold

MAX_LEN = 45
TEN_THE = "Căn cước công dân"
TEN_DU_PHONG = "Giấy tờ kèm theo"
_MAT_THE = {"truoc": "mặt trước", "sau": "mặt sau", "ca_hai": ""}
_DUOI_TEP = re.compile(r"\.(pdf|jpe?g|png|tiff?|docx?|heic)$", re.IGNORECASE)
_TEN_MAY_ANH = re.compile(r"(img|dsc|pxl|mvimg|image|photo|screenshot)[\s_-]*\d", re.IGNORECASE)


def _clip(text: str, limit: int = MAX_LEN) -> str:
    words = text.split()
    while len(words) > 1 and len(" ".join(words)) > limit:
        words.pop()
    return " ".join(words)[:limit].strip()


def _clean(text) -> str:
    text = _DUOI_TEP.sub("", unicodedata.normalize("NFC", str(text or "")).strip())
    return " ".join(re.sub(r"[^\w\s\-]|_", " ", text).split()).strip(" -")


def _sentence_case(name: str) -> str:
    """Tiêu đề in HOA ("GIẤY KHAI SINH") → hoa chữ đầu, để tên các tệp đồng nhất và đánh số trùng khớp nhau."""
    letters = [ch for ch in name if ch.isalpha()]
    if letters and sum(ch.isupper() for ch in letters) * 2 > len(letters):
        return name[:1].upper() + name[1:].lower()
    return name


def ten_rieng(ho_ten) -> str:
    """Tiếng cuối của họ tên, hoa chữ đầu; dòng MRZ ("NGUYEN<<VAN<AN") đổi "<" thành khoảng trắng."""
    words = [w for w in re.sub(r"[^\w ]+|_", " ", str(ho_ten or "").replace("<", " ")).split() if not w.isdigit()]
    return words[-1].capitalize() if words else ""


def ten_tu_tep(file_name: str) -> str:
    raw = os.path.splitext(os.path.basename(str(file_name or "")))[0]
    stem = _clean(raw)
    words = stem.split()
    # Không có tiếng nào ≥ 2 chữ cái, dãy số dài (ngày giờ, mã), chuỗi mã liền > 20 ký tự, tên ảnh máy chụp.
    may_sinh = (not re.search(r"[^\W\d_]{2,}", stem) or re.search(r"\d{6,}", stem)
                or any(len(w) > 20 for w in words) or _TEN_MAY_ANH.match(raw))
    return TEN_DU_PHONG if may_sinh else _clip(stem)


def ten_tai_lieu(file_name: str, answer: dict | None) -> str:
    """Tên tài liệu từ câu trả lời LLM của một giấy (`documentName`, `matThe`, `chuThe`, `nguoiKhaiSinh`)."""
    answer = answer or {}
    side = str(answer.get("matThe") or "").strip().lower()
    if side in _MAT_THE:
        title = TEN_THE
        suffix = " ".join(p for p in (ten_rieng(answer.get("chuThe")), _MAT_THE[side]) if p)
    else:
        title = _sentence_case(_clean(answer.get("documentName")))
        suffix = ten_rieng(answer.get("nguoiKhaiSinh")) if title else ""
    if not title:
        return ten_tu_tep(file_name)
    if not suffix:
        return _clip(title)
    return f"{_clip(title, MAX_LEN - len(suffix) - 1)} {suffix}"


def ten_khong_trung(name: str, seen: dict[str, int]) -> str:
    key = name.lower()
    seen[key] = seen.get(key, 0) + 1
    if seen[key] == 1:
        return name
    tail = f" {seen[key]}"
    return _clip(name, MAX_LEN - len(tail)) + tail


def ten_sach(title, fallback: str = "") -> str:
    """Tiêu đề LLM đọc (hoặc tên cố định) → tên ≤ 45 ký tự đã làm sạch; rỗng → `fallback` (cũng làm sạch)."""
    return _clip(_clean(title)) or _clip(_clean(fallback))


def ten_moi(base, used: set[str], fallback: str) -> str:
    """`ten_sach` + khử trùng theo dạng bỏ dấu (`used` giữ các tên đã dùng): trùng → " 2", " 3"… vẫn ≤ 45 ký tự."""
    name = ten_sach(base, fallback) or TEN_DU_PHONG
    n = 1
    candidate = name
    while fold(candidate) in used:
        n += 1
        tail = f" {n}"
        candidate = _clip(name, MAX_LEN - len(tail)) + tail
    used.add(fold(candidate))
    return candidate
