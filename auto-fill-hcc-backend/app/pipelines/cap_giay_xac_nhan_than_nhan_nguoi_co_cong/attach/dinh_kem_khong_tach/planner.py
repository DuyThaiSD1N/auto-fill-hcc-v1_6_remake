"""Đính kèm "Cấp giấy xác nhận thân nhân của người có công" (1.010833, attp-row 3 dòng) — chế độ KHÔNG tách giấy tờ.

Cài đặt "Tách giấy tờ" tắt (hoặc client cũ): OCR từng tệp, MỘT lượt LLM liệt kê mọi loại giấy có trong từng tệp
(docTypes), rồi mỗi tệp đính NGUYÊN (không `sourceSegments`) vào MỖI dòng của các giấy nó chứa, mỗi dòng một lần (ảnh ánh
xạ: giấy chứng nhận thương binh + CCCD → dòng 1, Giấy xác nhận Mẫu 03 → dòng 2 và dòng 3). Hồ sơ không có đơn đề nghị
riêng → tệp Mẫu 03 đính lại dòng 3. Tệp trùng nội dung các tệp khác (bộ hồ sơ gộp tải lên cùng các tệp lẻ) → không đính
thêm. OCR rỗng / LLM lỗi → tệp về dòng 1, giữ tên gốc + cảnh báo. Bảng dòng, loại bản lấy từ chế độ tách.
"""

from app.pipelines.chia_tach_sap_nhap_hop_nhat_hoi_cap_tinh.attach.dinh_kem_khong_tach.planner import run_plan, ten_giay_la
from app.pipelines.chia_tach_sap_nhap_hop_nhat_hoi_cap_tinh.attach.dinh_kem_tach.planner import _split_ocr_pages
from app.pipelines.dang_ky_bien_dong_chia_tach_hop_nhat_sap_nhap_to_chuc_cap_gcn_tung_thua.attach.dinh_kem_tach.planner import (
    _unique_name,
)
from app.process.schemas import FileItem

from ..dinh_kem_tach.planner import (
    _FALLBACK_ROW,
    _NAMES,
    _ORDER,
    _OTHER,
    _ROUTE,
    _ROWS,
    REUSE_WARNING,
    _normalize_type,
    _rule_type,
    duplicate_files,
    duplicate_warnings,
    missing_warnings,
    reuse_for_don_row,
)
from .prompt import SYSTEM_PROMPT, build_user_prompt


def build_plan_items(
    raw_files: list[dict],
    types_by_file: dict[int, list[str]],
    texts: dict[int, str] | None = None,
    titles: dict[int, str] | None = None,
) -> tuple[list[dict], list[dict], list[str]]:
    """{fileIndex: docTypes} → (attachments, classified, warnings). Thuần tất định, không gọi OCR/LLM."""
    dropped = duplicate_files({i: _split_ocr_pages(t, 1)[0] for i, t in (texts or {}).items()})
    attachments: list[dict] = []
    classified: list[dict] = []
    warnings: list[str] = []
    unknown: list[str] = []
    used_names: set[str] = set()
    found_rows: set[int] = set()
    order = {t: i for i, t in enumerate(_ORDER)}

    for index, file in enumerate(raw_files):
        file_name = str(file.get("name") or f"file-{index + 1}")
        types = types_by_file.get(index) or [_OTHER]
        known = [t for t in types if t in _ROUTE] or [_OTHER]
        rows: dict[int, str] = {}
        for doc_type in sorted(known, key=lambda t: order.get(t, 99)):
            rows.setdefault(_ROUTE.get(doc_type, _FALLBACK_ROW), doc_type)
        entry = {"fileIndex": index, "fileName": file_name, "docTypes": types,
                 "source": "llm" if index in types_by_file else "unknown", "rows": sorted(rows)}
        if index in dropped:
            classified.append({**entry, "duplicateOf": dropped[index]})
            continue
        classified.append(entry)
        found_rows.update(rows)
        bundled = len(known) > 1
        for row_idx, doc_type in sorted(rows.items()):
            row = _ROWS[row_idx]
            # Tệp gộp giữ TÊN GỐC để cán bộ nhận ra; giấy chưa có tên riêng mang tiêu đề LLM đọc trên giấy.
            if bundled:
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
        if known == [_OTHER]:
            unknown.append(file_name)
        elif len(rows) > 1:
            warnings.append(f"'{file_name}' gộp nhiều giấy tờ — đính nguyên tệp vào dòng "
                            f"{', '.join(map(str, sorted(rows)))}. Bật cài đặt \"Tách giấy tờ\" để mỗi dòng chỉ nhận "
                            "đúng trang của giấy đó.")

    if 3 not in found_rows and 2 in found_rows:
        attachments.extend(reuse_for_don_row(attachments))
        warnings.append(REUSE_WARNING)
    attachments.sort(key=lambda a: (a["componentIndex"], order.get(a["detectedType"], 99), a["fileIndex"]))
    if types_by_file:
        warnings.extend(missing_warnings(found_rows))
    warnings.extend(duplicate_warnings(raw_files, dropped))
    if unknown:
        warnings.append("Giấy chưa rõ loại đã đính chung dòng 1: " + ", ".join(unknown))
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
