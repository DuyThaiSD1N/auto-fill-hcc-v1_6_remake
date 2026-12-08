"""Đính kèm "Giải quyết chế độ hỗ trợ để theo học đến trình độ đại học…" (1.010821, cổng Bộ Nội vụ — Angular mat-table,
engine FE `attp-row`) — chế độ KHÔNG tách giấy tờ.

Bảng 2 dòng theo ảnh ánh xạ thành phần hồ sơ (bước 2):
  1. "- Đơn đề nghị theo Mẫu số 20 Phụ lục I Nghị định số 131/2021/NĐ-CP." (1 Bản chính) ← Đơn đề nghị (Mẫu 20, hoặc Đơn
     đề nghị chi trả tiền miễn, giảm học phí Phụ lục IV NĐ 238) + Phiếu cung cấp thông tin nhận chế độ.
  2. "- Giấy xác nhận theo Mẫu số 41 Phụ lục I Nghị định số 131/2021/NĐ-CP." (1 Bản chính) ← Giấy xác nhận của cơ sở giáo
     dục (Mẫu 41 / Phụ lục V NĐ 238) và MỌI giấy còn lại (quyết định, danh sách, dự toán, hóa đơn, bằng tốt nghiệp, xác
     nhận cư trú, giấy khai sinh, CCCD…) — form không có dòng riêng cho chúng.

OCR từng tệp, MỘT lượt LLM liệt kê mọi loại giấy có trong từng tệp (docTypes), rồi mỗi tệp đính NGUYÊN vào MỖI dòng của
các giấy nó chứa, mỗi dòng một lần (ảnh ánh xạ: tệp Đơn + Phiếu → dòng 1, tệp 20 trang Quyết định … Giấy xác nhận … giấy
khai sinh → dòng 2, không tách). Không lọc tệp trùng nội dung: hồ sơ hay có hai bản sao chứng thực của cùng một bằng,
ở chế độ tách hai giấy đó giống nhau mà vẫn phải đính đủ. OCR rỗng / LLM lỗi → tệp về dòng 2, giữ tên gốc + cảnh báo. Chế độ tách (`dinh_kem_tach`) chạy lại planner này trên từng
giấy đã cắt.
"""

import re

from app.pipelines._shared import fold as _fold
from app.pipelines.chia_tach_sap_nhap_hop_nhat_hoi_cap_tinh.attach.dinh_kem_khong_tach.planner import run_plan, ten_giay_la
from app.pipelines.dang_ky_bien_dong_chia_tach_hop_nhat_sap_nhap_to_chuc_cap_gcn_tung_thua.attach.dinh_kem_tach.planner import (
    _unique_name,
)
from app.process.schemas import FileItem

from .prompt import SYSTEM_PROMPT, build_user_prompt

_DON = "don_de_nghi"
_PHIEU = "phieu_thong_tin"
_GXN = "giay_xac_nhan"
_QD = "quyet_dinh"
_DS = "danh_sach"
_DU_TOAN = "du_toan"
_HOA_DON = "hoa_don"
_BANG = "van_bang"
_CU_TRU = "xac_nhan_cu_tru"
_KHAI_SINH = "giay_khai_sinh"
_NCC = "giay_to_nguoi_co_cong"
_CCCD = "cccd"
_OTHER = "other"
# Thứ tự trong từng dòng: giấy chính của dòng trước, giấy kèm theo sau.
_ORDER = [_DON, _PHIEU, _GXN, _QD, _DS, _DU_TOAN, _HOA_DON, _NCC, _BANG, _CU_TRU, _CCCD, _KHAI_SINH, _OTHER]
_ALLOWED = set(_ORDER)

# componentName = ĐOẠN TEXT ĐẶC TRƯNG của dòng (FE khớp substring fold); componentIndex = STT dòng (1-based).
ROWS: dict[int, dict[str, str]] = {
    1: {"componentName": "Đơn đề nghị theo Mẫu số 20", "documentName": "Đơn đề nghị", "loaiBan": "Bản chính"},
    2: {"componentName": "Giấy xác nhận theo Mẫu số 41", "documentName": "Giấy xác nhận của cơ sở giáo dục",
        "loaiBan": "Bản chính"},
}
ROUTE: dict[str, int] = {_DON: 1, _PHIEU: 1}
FALLBACK_ROW = 2
# Tên tệp khi LLM không đọc được tiêu đề giấy.
_NAMES = {_DON: "Đơn đề nghị", _PHIEU: "Phiếu cung cấp thông tin nhận chế độ",
          _GXN: "Giấy xác nhận của cơ sở giáo dục", _QD: "Quyết định", _DS: "Danh sách kèm quyết định",
          _DU_TOAN: "Dự toán kinh phí cấp bù", _HOA_DON: "Hóa đơn học phí", _BANG: "Bằng tốt nghiệp",
          _CU_TRU: "Xác nhận thông tin về cư trú", _KHAI_SINH: "Giấy khai sinh",
          _NCC: "Giấy tờ người có công", _CCCD: "Căn cước công dân"}
_ID_CARD_MARKERS = ("can cuoc cong dan", "chung minh nhan dan", "the can cuoc", "identity card", "idvnm")


def normalize_type(value: str) -> str:
    t = re.sub(r"[\s-]+", "_", _fold(value or ""))
    if t in _ALLOWED:
        return t
    for needle, doc_type in (("phieu", _PHIEU), ("hoa_don", _HOA_DON), ("don", _DON), ("xac_nhan_cu_tru", _CU_TRU), ("cu_tru", _CU_TRU),
                             ("xac_nhan", _GXN), ("quyet_dinh", _QD), ("danh_sach", _DS), ("du_toan", _DU_TOAN),
                             ("bang", _BANG), ("khai_sinh", _KHAI_SINH),
                             ("nguoi_co_cong", _NCC), ("cccd", _CCCD), ("can_cuoc", _CCCD), ("cmnd", _CCCD)):
        if needle in t:
            return doc_type
    return _OTHER


_TITLE_MARKERS = (("phieu cung cap thong tin", _PHIEU), ("don de nghi", _DON),
                  ("xac nhan thong tin ve cu tru", _CU_TRU), ("du toan kinh phi", _DU_TOAN), ("hoa don", _HOA_DON),
                  ("danh sach hoc sinh", _DS), ("giay xac nhan", _GXN), ("quyet dinh", _QD),
                  ("bang tot nghiep", _BANG), ("giay khai sinh", _KHAI_SINH), ("trich luc khai sinh", _KHAI_SINH))


def rule_type(text: str) -> str:
    """Fallback khi LLM không trả mục cho tệp — nhận theo TIÊU ĐỀ đầu tệp: dấu hiệu xuất hiện SỚM NHẤT thắng (danh sách
    kèm quyết định nhắc "quyết định" sau tiêu đề, quyết định nhắc "danh sách" trong Điều 1)."""
    h = _fold(text)
    if not h:
        return _OTHER
    head = h[:700]
    found = [(head.find(needle), doc_type) for needle, doc_type in _TITLE_MARKERS if needle in head]
    if found:
        return min(found, key=lambda pair: pair[0])[1]
    if any(m in h for m in _ID_CARD_MARKERS):
        return _CCCD
    return _OTHER


def missing_warnings(types: set[str]) -> list[str]:
    warnings = []
    if _DON not in types:
        warnings.append("Chưa có Đơn đề nghị (dòng 1 'Đơn đề nghị theo Mẫu số 20') — cần bổ sung.")
    if _GXN not in types:
        warnings.append("Chưa có Giấy xác nhận của cơ sở giáo dục (dòng 2 'Giấy xác nhận theo Mẫu số 41') — cần bổ sung.")
    return warnings


def build_plan_items(
    raw_files: list[dict],
    types_by_file: dict[int, list[str]],
    texts: dict[int, str] | None = None,
    titles: dict[int, str] | None = None,
) -> tuple[list[dict], list[dict], list[str]]:
    """{fileIndex: docTypes} → (attachments, classified, warnings). Thuần tất định, không gọi OCR/LLM."""
    del texts
    attachments: list[dict] = []
    classified: list[dict] = []
    warnings: list[str] = []
    unknown: list[str] = []
    used_names: set[str] = set()
    found_types: set[str] = set()
    order = {t: i for i, t in enumerate(_ORDER)}

    for index, file in enumerate(raw_files):
        file_name = str(file.get("name") or f"file-{index + 1}")
        types = types_by_file.get(index) or [_OTHER]
        known = sorted({t if t in _ALLOWED else _OTHER for t in types}, key=lambda t: order[t])
        rows: dict[int, str] = {}
        for doc_type in known:
            rows.setdefault(ROUTE.get(doc_type, FALLBACK_ROW), doc_type)
        entry = {"fileIndex": index, "fileName": file_name, "docTypes": types,
                 "source": "llm" if index in types_by_file else "unknown", "rows": sorted(rows)}
        classified.append(entry)
        found_types.update(known)
        bundled = len([t for t in known if t != _OTHER]) > 1
        title = (titles or {}).get(index)
        for row_idx, doc_type in sorted(rows.items()):
            row = ROWS[row_idx]
            # Tệp gộp giữ TÊN GỐC để cán bộ nhận ra; tệp một giấy mang tiêu đề LLM đọc trên giấy.
            if bundled:
                base_name = file_name
            elif title:
                base_name = ten_giay_la(file_name, title)
            else:
                base_name = _NAMES.get(doc_type) or ten_giay_la(file_name, None)
            attachments.append({
                "fileIndex": index,
                "fileName": file_name,
                "documentName": _unique_name(base_name.replace("/", "-"), used_names, row["documentName"]),
                "loaiBan": row["loaiBan"],
                "detectedType": doc_type,
                "includedTypes": types,
                "componentName": row["componentName"],
                "componentIndex": row_idx,
                "target": "attp-row",
                "needsAddComponent": False,
            })
        if known == [_OTHER]:
            unknown.append(file_name)
        elif len(rows) > 1:
            warnings.append(f"'{file_name}' gộp nhiều giấy tờ — đính nguyên tệp vào dòng "
                            f"{', '.join(map(str, sorted(rows)))}. Bật cài đặt \"Tách giấy tờ\" để mỗi dòng chỉ nhận "
                            "đúng trang của giấy đó.")

    attachments.sort(key=lambda a: (a["componentIndex"], order.get(a["detectedType"], 99), a["fileIndex"]))
    if types_by_file:
        warnings.extend(missing_warnings(found_types))
    if unknown:
        warnings.append("Giấy chưa rõ loại đã đính chung dòng 2: " + ", ".join(unknown))
    return attachments, classified, warnings


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    del options
    return await run_plan(
        files, session,
        system_prompt=SYSTEM_PROMPT,
        user_prompt=build_user_prompt,
        normalize=normalize_type,
        rule_type=rule_type,
        build_items=build_plan_items,
        llm_first=True,
        rows=[{"componentIndex": k, **row} for k, row in ROWS.items()],
    )
