"""Đính kèm "Giải quyết chế độ mai táng phí đối với thanh niên xung phong thời kỳ chống Pháp" (2.002308, attp-row 4 dòng) —
chế độ KHÔNG tách giấy tờ. Bảng dòng, loại giấy, luật bỏ tích dùng chung cho chế độ tách (giấy đã cắt chạy lại planner
này).

Bảng 4 dòng (cổng tích sẵn cả 4):
  1. "Bản khai theo Mẫu số 03 Thông tư số 21/2026/TT-BNV …" (1 Bản chính)            ← Bản khai Mẫu 03 (TH a).
  2. "Bản khai theo Mẫu số 04 Thông tư số 21/2026/TT-BNV …" (1 Bản chính)            ← Bản khai Mẫu 04 (TH b).
  3. "Bản sao có chứng thực một trong các giấy tờ xác nhận là thanh niên xung phong …" (1 Bản sao) ← chỉ TH b.
  4. "Bản sao chứng thực giấy chứng tử hoặc trích lục khai tử" (1 Bản sao)            ← cả hai trường hợp.
Ảnh ánh xạ: TH a tệp gộp (Mẫu 03 + trích lục + giấy tiếp nhận) đính NGUYÊN tệp vào dòng 1 và dòng 4, bỏ tích dòng 2, 3;
TH b tệp gộp (Mẫu 04 + giấy chứng nhận TNXP + trích lục + giấy tiếp nhận) đính nguyên tệp vào dòng 2, 3, 4, bỏ tích dòng 1.

OCR từng tệp, MỘT lượt LLM liệt kê mọi loại giấy trong từng tệp (docTypes), rồi mỗi tệp đính NGUYÊN (không
`sourceSegments`) vào MỖI dòng của các giấy nó chứa, mỗi dòng một lần. Giấy tiếp nhận hồ sơ và hẹn trả kết quả không thuộc
dòng nào: tệp chỉ có giấy đó thì không đính. CCCD / giấy chưa rõ loại đính chung dòng bản khai. Tệp trùng nội dung các
tệp khác (bộ hồ sơ gộp tải lên cùng các tệp lẻ) → không đính thêm. OCR rỗng / LLM lỗi → luật dò tiêu đề, không nhận ra
thì về dòng bản khai, giữ tên gốc + cảnh báo.
"""

import re

from app.pipelines._shared import fold as _fold
from app.pipelines.chia_tach_sap_nhap_hop_nhat_hoi_cap_tinh.attach.dinh_kem_khong_tach.planner import run_plan, ten_giay_la
from app.pipelines.chia_tach_sap_nhap_hop_nhat_hoi_cap_tinh.attach.dinh_kem_tach.planner import _split_ocr_pages
from app.pipelines.dang_ky_bien_dong_chia_tach_hop_nhat_sap_nhap_to_chuc_cap_gcn_tung_thua.attach.dinh_kem_tach.planner import (
    _unique_name,
)
from app.pipelines.giai_quyet_che_do_mai_tang_cuu_chien_binh_2002307.attach.dinh_kem_tach.planner import (
    duplicate_files,
    duplicate_warnings,
)
from app.process.schemas import FileItem

from .prompt import SYSTEM_PROMPT, build_user_prompt

MAU_03 = "ban_khai_mau_03"
MAU_04 = "ban_khai_mau_04"
XAC_NHAN_TNXP = "xac_nhan_tnxp"
TRICH_LUC = "trich_luc_khai_tu"
TIEP_NHAN = "giay_tiep_nhan"
CCCD = "cccd"
OTHER = "other"
ORDER = [MAU_03, MAU_04, XAC_NHAN_TNXP, TRICH_LUC, CCCD, OTHER, TIEP_NHAN]
_ALLOWED = set(ORDER)

# componentName = ĐOẠN TEXT ĐẶC TRƯNG của dòng (FE khớp substring fold); componentIndex = STT dòng (1-based).
ROWS: dict[int, dict[str, str]] = {
    1: {"componentName": "Bản khai theo Mẫu số 03", "documentName": "Bản khai Mẫu số 03", "loaiBan": "Bản chính"},
    2: {"componentName": "Bản khai theo Mẫu số 04", "documentName": "Bản khai Mẫu số 04", "loaiBan": "Bản chính"},
    3: {"componentName": "giấy tờ xác nhận là thanh niên xung phong",
        "documentName": "Giấy xác nhận thanh niên xung phong", "loaiBan": "Bản sao"},
    4: {"componentName": "Bản sao chứng thực giấy chứng tử hoặc trích lục khai tử",
        "documentName": "Trích lục khai tử", "loaiBan": "Bản sao"},
}
ROUTE: dict[str, int] = {MAU_03: 1, MAU_04: 2, XAC_NHAN_TNXP: 3, TRICH_LUC: 4}
NAMES = {**{t: ROWS[r]["documentName"] for t, r in ROUTE.items()}, CCCD: "Căn cước công dân"}

_ID_CARD_MARKERS = ("can cuoc cong dan", "chung minh nhan dan", "the can cuoc", "citizen identity")
_TNXP_MARKERS = ("thanh nien xung phong", "tnxp")
_MAU_04_MARKERS = ("mau so 04", "mau 04", "thuoc don vi thanh nien xung phong", "duoc cong nhan la thanh nien xung phong")
_MAU_03_MARKERS = ("mau so 03", "mau 03", "so the bao hiem y te", "the bhyt")


def normalize_type(value: str) -> str:
    t = re.sub(r"[\s-]+", "_", _fold(value or ""))
    if t in _ALLOWED:
        return t
    if "tiep_nhan" in t or "hen_tra" in t or "bien_nhan" in t:
        return TIEP_NHAN
    if "ban_khai" in t or "mau" in t:
        if "04" in t:
            return MAU_04
        if "03" in t:
            return MAU_03
    if "xung_phong" in t or "tnxp" in t or "doi_vien" in t:
        return XAC_NHAN_TNXP
    if any(k in t for k in ("khai_tu", "chung_tu", "bao_tu", "trich_luc")):
        return TRICH_LUC
    if "cccd" in t or "can_cuoc" in t or "cmnd" in t:
        return CCCD
    return OTHER


def rule_type(text: str) -> str:
    """Fallback khi LLM không trả — nhận theo TIÊU ĐỀ đầu giấy. Bản khai, giấy tiếp nhận, giấy chứng nhận TNXP xét trước
    trích lục: cả ba đều nhắc "Giấy chứng tử" / "Trích lục khai tử" trong thân."""
    h = _fold(text)
    if not h:
        return OTHER
    head = h[:800]
    if "ban khai" in head and any(k in head for k in _TNXP_MARKERS):
        if any(k in h for k in _MAU_04_MARKERS):
            return MAU_04
        if any(k in h for k in _MAU_03_MARKERS):
            return MAU_03
        return OTHER
    if "giay tiep nhan ho so" in head or "hen tra ket qua" in head:
        return TIEP_NHAN
    if any(k in head for k in _TNXP_MARKERS) and any(k in head for k in ("giay chung nhan", "the doi vien", "giay khen",
                                                                          "xac nhan")):
        return XAC_NHAN_TNXP
    if any(k in head for k in ("trich luc khai tu", "giay chung tu", "giay bao tu")):
        return TRICH_LUC
    if any(m in h for m in _ID_CARD_MARKERS):
        return CCCD
    return OTHER


def fallback_row(found_rows: set[int]) -> int:
    """Dòng nhận CCCD / giấy chưa rõ loại: dòng bản khai của hồ sơ (Mẫu 04 khi chỉ có Mẫu 04), mặc định dòng 1."""
    return 2 if 2 in found_rows and 1 not in found_rows else 1


def untick_rows(found_rows: set[int]) -> list[str]:
    """Dòng cổng tích sẵn mà trường hợp này không dùng: TH a (Mẫu 03) bỏ dòng 2, 3; TH b (Mẫu 04) bỏ dòng 1. Không xác
    định được trường hợp (không có / có cả hai bản khai) thì không bỏ dòng nào."""
    if 1 in found_rows and 2 not in found_rows:
        return [ROWS[r]["componentName"] for r in (2, 3) if r not in found_rows]
    if 2 in found_rows and 1 not in found_rows:
        return [ROWS[1]["componentName"]]
    return []


def missing_warnings(found_rows: set[int]) -> list[str]:
    warnings = []
    if 1 not in found_rows and 2 not in found_rows:
        warnings.append("Chưa có Bản khai (Mẫu số 03 nếu thanh niên xung phong đang hưởng BHYT theo Quyết định "
                        "170/2008/QĐ-TTg, Mẫu số 04 nếu không hưởng) — cần bổ sung.")
    elif 1 in found_rows and 2 in found_rows:
        warnings.append("Hồ sơ có cả Bản khai Mẫu số 03 và Mẫu số 04 — mỗi hồ sơ chỉ nộp MỘT mẫu, vui lòng kiểm tra lại "
                        "và bỏ tích dòng không dùng.")
    if 2 in found_rows and 3 not in found_rows:
        warnings.append("Bản khai Mẫu số 04 cần kèm bản sao chứng thực giấy tờ xác nhận là thanh niên xung phong (dòng 3: "
                        "giấy chứng nhận của Tỉnh đoàn Mẫu số 05, thẻ đội viên…) — cần bổ sung.")
    if 4 not in found_rows:
        warnings.append("Chưa có bản sao trích lục khai tử / giấy chứng tử (dòng 4) — cổng có thể tự lấy từ CSDL hộ tịch "
                        "điện tử; nếu cổng vẫn bắt buộc thì bổ sung.")
    return warnings


def _rows_of(types: list[str]) -> list[int]:
    return sorted({ROUTE[t] for t in types if t in ROUTE})


def build_plan_items(
    raw_files: list[dict],
    types_by_file: dict[int, list[str]],
    texts: dict[int, str] | None = None,
    titles: dict[int, str] | None = None,
) -> tuple[list[dict], list[dict], list[str]]:
    """{fileIndex: docTypes} → (attachments, classified, warnings). Thuần tất định, không gọi OCR/LLM."""
    dropped = duplicate_files({i: _split_ocr_pages(t, 1)[0] for i, t in (texts or {}).items()})
    kept = [i for i in range(len(raw_files)) if i not in dropped]
    found_rows = {r for i in kept for r in _rows_of(types_by_file.get(i) or [])}
    spare_row = fallback_row(found_rows)
    order = {t: n for n, t in enumerate(ORDER)}

    attachments: list[dict] = []
    classified: list[dict] = []
    warnings: list[str] = []
    unknown: list[str] = []
    receipts: list[str] = []
    used_names: set[str] = set()
    for index, file in enumerate(raw_files):
        file_name = str(file.get("name") or f"file-{index + 1}")
        types = types_by_file.get(index) or [OTHER]
        known = [t for t in sorted(dict.fromkeys(types), key=lambda t: order.get(t, 99)) if t in ROUTE]
        rows: dict[int, str] = {ROUTE[t]: t for t in reversed(known)}
        if not rows:
            extra = next((t for t in (CCCD, OTHER) if t in types), None)
            if extra:
                rows = {spare_row: extra}
        entry = {"fileIndex": index, "fileName": file_name, "docTypes": types,
                 "source": "llm" if index in types_by_file else "unknown", "rows": sorted(rows)}
        if index in dropped:
            classified.append({**entry, "duplicateOf": dropped[index]})
            continue
        if not rows:  # chỉ có giấy tiếp nhận hồ sơ
            classified.append({**entry, "skipped": TIEP_NHAN})
            receipts.append(file_name)
            continue
        classified.append(entry)
        bundled = len([t for t in dict.fromkeys(types) if t not in (OTHER,)]) > 1
        for row_idx, doc_type in sorted(rows.items()):
            row = ROWS[row_idx]
            # Tệp gộp giữ TÊN GỐC để cán bộ nhận ra; giấy chưa có tên riêng mang tiêu đề LLM đọc trên giấy.
            if bundled:
                base_name = ten_giay_la(file_name, None)
            elif doc_type in NAMES:
                base_name = NAMES[doc_type]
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
        if not known:
            unknown.append(file_name)
        elif len(rows) > 1:
            warnings.append(f"'{file_name}' gộp nhiều giấy tờ — đính nguyên tệp vào dòng "
                            f"{', '.join(map(str, sorted(rows)))}. Bật cài đặt \"Tách giấy tờ\" để mỗi dòng chỉ nhận "
                            "đúng trang của giấy đó.")

    attachments.sort(key=lambda a: (a["componentIndex"], order.get(a["detectedType"], 99), a["fileIndex"]))
    if attachments and (untick := untick_rows(found_rows)):
        attachments[0]["untickRows"] = untick
    if types_by_file:
        warnings.extend(missing_warnings(found_rows))
    warnings.extend(duplicate_warnings(raw_files, dropped))
    if unknown:
        warnings.append(f"CCCD / giấy chưa rõ loại đã đính chung dòng {spare_row} (Bản khai): " + ", ".join(unknown))
    if receipts:
        warnings.append("Giấy tiếp nhận hồ sơ và hẹn trả kết quả không thuộc thành phần hồ sơ — không đính: "
                        + ", ".join(receipts))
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
    if files and not result.get("attachments") and classified \
            and all(c.get("skipped") == TIEP_NHAN or c.get("duplicateOf") for c in classified):
        # Chỉ tải lên giấy tiếp nhận hồ sơ (không thuộc thành phần hồ sơ) → không có gì để đính, không phải bỏ sót.
        result["nothingToAttach"] = True
    return result
