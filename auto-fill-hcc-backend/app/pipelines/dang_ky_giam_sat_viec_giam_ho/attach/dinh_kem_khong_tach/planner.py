"""Đính kèm "Đăng ký giám sát việc giám hộ" (3.000323, cổng Bộ Tư pháp) — chế độ KHÔNG tách giấy tờ. Bảng dòng và loại
giấy dùng chung cho chế độ tách (giấy đã cắt chạy lại planner này).

Bảng "Thành phần hồ sơ" (bước 3 của cổng):
  1. Mẫu hộ tịch điện tử tương tác đăng ký giám sát việc giám hộ (Bắt buộc): cổng tự sinh "Tờ khai.pdf" từ eForm đã kê
     khai ở bước 2 → KHÔNG đính; tờ khai bản giấy trùng mẫu này nên cũng KHÔNG đính.
  2. Văn bản là căn cứ chứng minh việc thoả thuận cử/chọn người giám sát giám hộ theo quy định của Bộ luật Dân sự.
  3. Văn bản ủy quyền theo quy định của pháp luật trong trường hợp ủy quyền thực hiện việc đăng ký giám sát việc giám hộ.
Thẻ căn cước (giấy tờ xuất trình), trích lục đăng ký giám hộ và giấy khác → "Thêm thành phần hồ sơ" mới mang tên giấy.

OCR từng tệp, MỘT lượt LLM liệt kê mọi loại giấy trong từng tệp (docTypes). Tệp có giấy thuộc dòng 2 / 3 đính NGUYÊN tệp
vào mỗi dòng đó (mỗi dòng một lần); tệp không có giấy của dòng nào mà có giấy khác ngoài tờ khai → thêm MỘT thành phần
mới; tệp chỉ có tờ khai → không đính. Cả hồ sơ chỉ có tờ khai → ``nothingToAttach``. OCR rỗng / LLM lỗi → luật dò tiêu
đề.
"""

import re
import unicodedata

from app.pipelines._shared import fold as _fold
from app.pipelines._shared.ten_tai_lieu_tu_phap import ten_khong_trung
from app.pipelines.chia_tach_sap_nhap_hop_nhat_hoi_cap_tinh.attach.dinh_kem_khong_tach.planner import run_plan, ten_giay_la
from app.process.schemas import FileItem

from .prompt import SYSTEM_PROMPT, build_user_prompt

TO_KHAI = "to_khai"
THOA_THUAN = "thoa_thuan"
UY_QUYEN = "uy_quyen"
TRICH_LUC = "trich_luc"
CCCD = "cccd"
OTHER = "other"
ORDER = [TO_KHAI, THOA_THUAN, UY_QUYEN, TRICH_LUC, CCCD, OTHER]
_ALLOWED = set(ORDER)

# componentName = đoạn ĐẦU tên dòng trên cổng (extension khớp theo chữ đã bỏ dấu); componentIndex = STT dòng.
ROWS: dict[int, dict[str, str]] = {
    2: {"componentName": "Văn bản là căn cứ chứng minh việc thoả thuận cử/chọn người giám sát giám hộ",
        "documentName": "Văn bản thỏa thuận cử người giám sát việc giám hộ"},
    3: {"componentName": "Văn bản ủy quyền theo quy định của pháp luật trong trường hợp ủy quyền",
        "documentName": "Văn bản ủy quyền"},
}
ROUTE: dict[str, int] = {THOA_THUAN: 2, UY_QUYEN: 3}
NAMES = {
    THOA_THUAN: ROWS[2]["documentName"],
    UY_QUYEN: ROWS[3]["documentName"],
    TRICH_LUC: "Trích lục đăng ký giám hộ",
    CCCD: "Thẻ căn cước",
}

_ID_CARD_MARKERS = ("can cuoc cong dan", "chung minh nhan dan", "the can cuoc", "citizen identity", "idvnm",
                    "ban chup the can cuoc")


def normalize_type(value: str) -> str:
    t = re.sub(r"[\s-]+", "_", _fold(value or ""))
    if t in _ALLOWED:
        return t
    if "to_khai" in t:
        return TO_KHAI
    if "thoa_thuan" in t or "cu_nguoi" in t or "chon_nguoi" in t:
        return THOA_THUAN
    if "uy_quyen" in t:
        return UY_QUYEN
    if "trich_luc" in t:
        return TRICH_LUC
    if "cccd" in t or "can_cuoc" in t or "cmnd" in t or "ho_chieu" in t:
        return CCCD
    return OTHER


def _upper_fold(text: str) -> str:
    """Bỏ dấu nhưng GIỮ chữ hoa: tiêu đề giấy in HOA, còn tờ khai chỉ nhắc tên giấy bằng chữ thường."""
    value = unicodedata.normalize("NFD", str(text or "")).replace("Đ", "D").replace("đ", "d")
    value = "".join(ch for ch in value if unicodedata.category(ch) != "Mn")
    return re.sub(r"\s+", " ", value)


def rule_type(text: str) -> str:
    """Dự phòng khi LLM không trả: tệp gộp ưu tiên giấy có dòng riêng (tiêu đề IN HOA ở bất kỳ trang nào)."""
    h = _fold(text)
    if not h:
        return OTHER
    upper = _upper_fold(text)
    if re.search(r"VAN BAN THOA THUAN|VAN BAN (?:CU|CHON) NGUOI GIAM SAT", upper):
        return THOA_THUAN
    if re.search(r"(?:GIAY|VAN BAN) UY QUYEN|BEN UY QUYEN", upper):
        return UY_QUYEN
    head = h[:800]
    if "to khai dang ky giam sat viec giam ho" in head:
        return TO_KHAI
    if "trich luc dang ky giam ho" in head:
        return TRICH_LUC
    if any(m in h for m in _ID_CARD_MARKERS):
        return CCCD
    return OTHER


def _item(index: int, file_name: str, document_name: str, doc_type: str, types: list[str], row_idx: int | None) -> dict:
    item = {"fileIndex": index, "fileName": file_name, "documentName": document_name, "detectedType": doc_type,
            "includedTypes": types}
    if row_idx is None:
        return {**item, "target": "new", "componentIndex": None, "componentName": document_name,
                "needsAddComponent": True}
    return {**item, "target": "existing", "componentIndex": row_idx, "componentName": ROWS[row_idx]["componentName"],
            "needsAddComponent": False}


def build_plan_items(
    raw_files: list[dict],
    types_by_file: dict[int, list[str]],
    texts: dict[int, str] | None = None,
    titles: dict[int, str] | None = None,
) -> tuple[list[dict], list[dict], list[str]]:
    """{fileIndex: docTypes} → (attachments, classified, warnings). Thuần tất định, không gọi OCR/LLM."""
    del texts
    order = {t: n for n, t in enumerate(ORDER)}
    attachments: list[dict] = []
    classified: list[dict] = []
    warnings: list[str] = []
    declarations: list[str] = []
    seen: dict[str, int] = {}
    for index, file in enumerate(raw_files):
        file_name = str(file.get("name") or f"file-{index + 1}")
        types = list(dict.fromkeys(types_by_file.get(index) or [OTHER]))
        rows = sorted({ROUTE[t] for t in types if t in ROUTE})
        extras = sorted((t for t in types if t not in ROUTE and t != TO_KHAI), key=lambda t: order.get(t, 99))
        entry = {"fileIndex": index, "fileName": file_name, "docTypes": types,
                 "source": "llm" if index in types_by_file else "unknown", "rows": rows}
        # Tệp gộp nhiều loại giấy giữ TÊN GỐC để cán bộ nhận ra.
        bundled = len([t for t in types if t != OTHER]) > 1
        if rows:
            for row_idx in rows:
                doc_type = next(t for t in types if ROUTE.get(t) == row_idx)
                base = ten_giay_la(file_name, None) if bundled else NAMES[doc_type]
                attachments.append(_item(index, file_name, ten_khong_trung(base, seen), doc_type, types, row_idx))
            if extras:
                warnings.append(f"'{file_name}' gộp nhiều giấy tờ — đính nguyên tệp vào dòng "
                                f"{', '.join(map(str, rows))}. Bật cài đặt \"Tách giấy tờ\" để mỗi giấy đính riêng.")
        elif extras:
            doc_type = extras[0]
            if bundled:
                base = ten_giay_la(file_name, None)
            elif doc_type in NAMES:
                base = NAMES[doc_type]
            else:
                base = ten_giay_la(file_name, (titles or {}).get(index))
            attachments.append(_item(index, file_name, ten_khong_trung(base, seen), doc_type, types, None))
        else:  # chỉ có tờ khai bản giấy
            classified.append({**entry, "skipped": TO_KHAI})
            declarations.append(file_name)
            continue
        classified.append(entry)

    attachments.sort(key=lambda a: (a["componentIndex"] is None, a["componentIndex"] or 0, a["fileIndex"]))
    if declarations:
        warnings.append("Tờ khai bản giấy không đính: dòng 1 \"Mẫu hộ tịch điện tử tương tác\" cổng tự sinh từ tờ khai "
                        "đã kê khai — " + ", ".join(declarations))
    return attachments, classified, warnings


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    del options
    result = await run_plan(
        files, session,
        system_prompt=SYSTEM_PROMPT,
        user_prompt=build_user_prompt,
        normalize=normalize_type,
        rule_type=rule_type,
        build_items=build_plan_items,
        llm_first=True,
        rows=[{"componentIndex": k, **row} for k, row in ROWS.items()],
    )
    classified = (result.get("extracted") or {}).get("classified") or []
    if files and not result.get("attachments") and classified and all(c.get("skipped") == TO_KHAI for c in classified):
        # Chỉ tải lên tờ khai bản giấy (dòng 1 cổng tự sinh) → không có gì để đính, không phải bỏ sót.
        result["nothingToAttach"] = True
    return result
