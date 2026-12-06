"""Đính kèm "Công nhận và giải quyết chế độ ưu đãi người hoạt động kháng chiến bị nhiễm chất độc hóa học" (1.010816,
attp-row 4 dòng) — chế độ KHÔNG tách giấy tờ.

Cài đặt "Tách giấy tờ" tắt (hoặc client cũ): OCR từng tệp, MỘT lượt LLM liệt kê mọi loại giấy có trong từng tệp
(docTypes), rồi MỖI TỆP đính NGUYÊN, MỘT lần (không `sourceSegments`), vào dòng của giấy chính theo _PRIORITY: Bản khai
trước, rồi giấy tờ kháng chiến / giải mã phiên hiệu, giấy xác nhận không có con đẻ, giấy tờ mắc bệnh; CCCD, giấy chưa rõ
cuối (về dòng 1). Bảng dòng, loại bản, dòng bỏ tick lấy từ chế độ tách nên hai chế độ đặt cùng dòng. Tệp gộp nhiều giấy
có dòng riêng → cảnh báo. OCR rỗng / LLM lỗi → tệp về dòng 1, giữ tên gốc + cảnh báo. Không bỏ tệp nào.
"""

from app.pipelines.chia_tach_sap_nhap_hop_nhat_hoi_cap_tinh.attach.dinh_kem_khong_tach.planner import (
    gop_warning,
    run_plan,
    ten_giay_la,
)
from app.pipelines.dang_ky_bien_dong_chia_tach_hop_nhat_sap_nhap_to_chuc_cap_gcn_tung_thua.attach.dinh_kem_tach.planner import (
    _unique_name,
)
from app.process.schemas import FileItem

from ..dinh_kem_tach.planner import (
    _BAN_KHAI,
    _BENH,
    _CCCD,
    _EXTRA_NAMES,
    _KHANG_CHIEN,
    _KHONG_CON,
    _OTHER,
    _PHIEN_HIEU,
    _ROUTE,
    _ROWS,
    _normalize_type,
    _rule_type,
    missing_warnings,
    untick_rows,
)
from .prompt import SYSTEM_PROMPT, build_user_prompt

_FALLBACK_ROW = 1
# Tệp gộp nhiều giấy: dòng của giấy ĐỨNG TRƯỚC nhận nguyên tệp.
_PRIORITY = (_BAN_KHAI, _KHANG_CHIEN, _PHIEN_HIEU, _KHONG_CON, _BENH, _CCCD, _OTHER)
_NAMES = {
    _BAN_KHAI: _ROWS[1]["documentName"],
    _KHANG_CHIEN: _ROWS[2]["documentName"],
    _PHIEN_HIEU: "Giấy xác nhận giải mã phiên hiệu đơn vị",
    _KHONG_CON: _ROWS[3]["documentName"],
    _BENH: _ROWS[4]["documentName"],
    **_EXTRA_NAMES,
}


def primary(types: list[str]) -> str:
    return next((t for t in _PRIORITY if t in types), _OTHER)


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
    shared: list[str] = []
    used_names: set[str] = set()
    found_rows: set[int] = set()

    for index, file in enumerate(raw_files):
        file_name = str(file.get("name") or f"file-{index + 1}")
        types = types_by_file.get(index) or [_OTHER]
        doc_type = primary(types)
        row_idx = _ROUTE.get(doc_type, _FALLBACK_ROW)
        other_rows = sorted({_ROUTE[t] for t in types if t in _ROUTE} - {row_idx})
        # Giấy trong tệp gộp vẫn tính là có (không báo thiếu dòng của nó).
        found_rows.update(_ROUTE[t] for t in types if t in _ROUTE)
        found_rows.add(row_idx)
        row = _ROWS[row_idx]
        # Tệp gộp giữ TÊN GỐC để cán bộ nhận ra; giấy chưa có tên riêng mang tiêu đề LLM đọc trên giấy.
        if other_rows:
            base_name = file_name
        elif doc_type in _NAMES:
            base_name = _NAMES[doc_type]
        else:
            base_name = ten_giay_la(file_name, (titles or {}).get(index))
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
        classified.append({"fileIndex": index, "fileName": file_name, "type": doc_type, "docTypes": types,
                           "source": "llm" if index in types_by_file else "unknown", "componentIndex": row_idx})
        if doc_type not in _ROUTE:
            shared.append(file_name)
        if other_rows:
            warnings.append(gop_warning(file_name, row_idx, row["componentName"], other_rows))

    order = {t: i for i, t in enumerate(_PRIORITY)}
    attachments.sort(key=lambda a: (a["componentIndex"], order.get(a["detectedType"], 99), a["fileIndex"]))
    # Tệp gộp có dòng 3/4 nhưng đính nguyên ở dòng khác: dòng đó không có tệp → vẫn bỏ tick theo dòng thực đính.
    planned_rows = {a["componentIndex"] for a in attachments}
    if attachments and (untick := untick_rows(planned_rows)):
        attachments[0]["untickRows"] = untick
    if types_by_file:
        warnings.extend(missing_warnings(found_rows))
    if shared:
        warnings.append("Giấy tờ không có dòng riêng (CCCD, giấy chưa rõ loại) đã đính chung dòng 1 Bản khai: "
                        + ", ".join(shared))
    return attachments, classified, warnings


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    del options
    return await run_plan(
        files, session,
        system_prompt=SYSTEM_PROMPT,
        user_prompt=build_user_prompt,
        normalize=_normalize_type,
        rule_type=_rule_type,
        build_items=build_plan_items,
        llm_first=True,
        rows=[{"componentIndex": k, **row} for k, row in _ROWS.items()],
    )
