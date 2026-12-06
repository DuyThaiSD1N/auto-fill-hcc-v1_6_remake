"""Đính kèm bước "Thành phần hồ sơ" cho "Cấp giấy xác nhận thân nhân của người có công" (1.010833, cổng Bộ Nội vụ —
Angular mat-table, engine FE `attp-row`) — chế độ TÁCH giấy tờ.

OCR per-file có header "Trang n/m" → MỘT lượt LLM gán KHOẢNG TRANG + loại cho từng đoạn → hậu xử lý tất định (chống chồng
/ sót trang, trang nối tiếp mang loại giấy trước) → MỖI giấy một file riêng vào đúng dòng; chỉ cắt trang
(`sourceSegments`) khi giấy chiếm một phần file. LLM lỗi → chế độ không tách (đính nguyên tệp). Khuôn chép từ mai táng
phí cựu chiến binh (2.002307, cùng cổng).

Bảng 3 dòng theo ảnh ánh xạ thành phần hồ sơ (FE tick dòng có tệp, dòng 2 cổng để trống tick):
  1. "Bản sao được chứng thực từ một trong các giấy tờ sau: + Giấy chứng nhận người có công …" (1 Bản sao)
     ← giấy chứng nhận người có công, giấy tờ xác nhận quan hệ, CCCD (cổng gộp chung một dòng).
  2. "Giấy xác nhận thân nhân của người có công" (1 Bản chính) ← Giấy xác nhận Mẫu số 03.
  3. "Đơn đề nghị cấp giấy xác nhận thân nhân của người có công" (1 Bản chính) ← đơn đề nghị riêng; hồ sơ KHÔNG có đơn
     riêng thì đính lại đúng giấy Mẫu 03 của dòng 2 (Mẫu 03 có phần "Người đề nghị xác nhận") + cảnh báo.
Giấy chưa rõ loại → dòng 1, không bỏ file nào. Tệp TRÙNG nội dung các tệp khác (bộ hồ sơ PDF gộp tải lên cùng các tệp
lẻ) → không đính thêm (`duplicate_files` của 2.002307).
"""

import re
import time
from typing import Any

from app.config import settings
from app.pipelines._shared import fold as _fold
from app.pipelines._shared.documents import join_ocr_documents
from app.pipelines.chia_tach_sap_nhap_hop_nhat_hoi_cap_tinh.attach.dinh_kem_tach.planner import (
    _segment_text,
    _source_segment,
    _split_ocr_pages,
)
from app.pipelines.dang_ky_bien_dong_chia_tach_hop_nhat_sap_nhap_to_chuc_cap_gcn_tung_thua.attach.dinh_kem_tach.planner import (
    _coerce_int,
    _fallback_segment,
    _merge_adjacent,
    _pdf_page_count,
    _truncate,
    _unique_name,
)
from app.pipelines.dang_ky_noi_quy_lao_dong.attach.dinh_kem_tach.planner import _inherit_continuations
from app.pipelines.giai_quyet_che_do_mai_tang_cuu_chien_binh_2002307.attach.dinh_kem_tach.planner import (
    duplicate_files,
    duplicate_warnings,
)
from app.process.schemas import FileItem
from app.services import ocr
from app.services.llm import client

from . import prompt

_OCR_TYPES = {"image/jpeg", "image/png", "image/jpg", "application/pdf"}

_XAC_NHAN = "giay_xac_nhan_than_nhan"
_DON = "don_de_nghi"
_GCN_NCC = "giay_chung_nhan_ncc"
_QUAN_HE = "giay_to_quan_he"
_CCCD = "cccd"
_OTHER = "other"
_ORDER = [_GCN_NCC, _QUAN_HE, _CCCD, _XAC_NHAN, _DON, _OTHER]
_ALLOWED = set(_ORDER)

# componentName = ĐOẠN TEXT ĐẶC TRƯNG của dòng (FE khớp substring fold); componentIndex = STT dòng (1-based). Tên dòng 2
# nằm trọn trong tên dòng 3 → FE thử STT trước nên vẫn vào đúng dòng 2.
_ROWS: dict[int, dict[str, str]] = {
    1: {"componentName": "Bản sao được chứng thực từ một trong các giấy tờ sau",
        "documentName": "Giấy chứng nhận người có công", "loaiBan": "Bản sao"},
    2: {"componentName": "Giấy xác nhận thân nhân của người có công",
        "documentName": "Giấy xác nhận thân nhân người có công", "loaiBan": "Bản chính"},
    3: {"componentName": "Đơn đề nghị cấp giấy xác nhận thân nhân của người có công",
        "documentName": "Đơn đề nghị cấp giấy xác nhận thân nhân", "loaiBan": "Bản chính"},
}
_ROUTE: dict[str, int] = {_GCN_NCC: 1, _QUAN_HE: 1, _CCCD: 1, _XAC_NHAN: 2, _DON: 3}
_FALLBACK_ROW = 1
_NAMES = {_GCN_NCC: "Giấy chứng nhận người có công", _QUAN_HE: "Giấy tờ xác nhận quan hệ với người có công",
          _CCCD: "Căn cước công dân", _XAC_NHAN: _ROWS[2]["documentName"], _DON: _ROWS[3]["documentName"]}
_ID_CARD_MARKERS = ("can cuoc cong dan", "chung minh nhan dan", "the can cuoc", "citizen identity", "idvnm")
_NCC_MARKERS = ("giay chung nhan thuong binh", "giay chung nhan benh binh", "to quoc ghi cong", "huan chuong",
                "huy chuong", "ky niem chuong", "giay chung nhan nguoi hoat dong khang chien")
_QUAN_HE_MARKERS = ("giay khai sinh", "trich luc khai sinh", "giay chung nhan ket hon", "trich luc ket hon",
                    "nuoi con nuoi")

REUSE_WARNING = ("Hồ sơ chưa có Đơn đề nghị cấp giấy xác nhận thân nhân riêng — đã đính lại Giấy xác nhận Mẫu 03 (phần "
                 "'Người đề nghị xác nhận') ở dòng 3; nếu có đơn riêng thì thay tệp ở dòng này.")


def _normalize_type(value: str) -> str:
    t = re.sub(r"[\s-]+", "_", _fold(value or ""))
    if t in _ALLOWED:
        return t
    if "xac_nhan_than_nhan" in t or "mau_03" in t or "mau_so_03" in t:
        return _XAC_NHAN
    if "don" in t and "de_nghi" in t:
        return _DON
    if "quan_he" in t or "khai_sinh" in t or "ket_hon" in t:
        return _QUAN_HE
    if any(k in t for k in ("chung_nhan", "thuong_binh", "benh_binh", "ghi_cong", "huan_chuong", "ncc")):
        return _GCN_NCC
    if "cccd" in t or "can_cuoc" in t or "cmnd" in t:
        return _CCCD
    return _OTHER


def _rule_type(text: str) -> str:
    """Fallback khi LLM trả other — nhận theo TIÊU ĐỀ đầu đoạn. Mẫu 03 xét trước: mục 2 có nhắc tên giấy chứng nhận."""
    h = _fold(text)
    if not h:
        return _OTHER
    head = h[:700]
    if "xac nhan than nhan nguoi co cong" in head:
        return _XAC_NHAN
    if "don de nghi" in head and "xac nhan than nhan" in head:
        return _DON
    if any(k in head for k in _NCC_MARKERS):
        return _GCN_NCC
    if any(k in head for k in _QUAN_HE_MARKERS):
        return _QUAN_HE
    if any(m in h for m in _ID_CARD_MARKERS):
        return _CCCD
    return _OTHER


def _validated_segments(raw_segments: list[dict], raw_files: list[dict], file_meta: dict[int, dict],
                        errors: list[str]) -> list[dict]:
    """Chống khoảng trang sai / chồng trang; trang sót thành đoạn `other` (như 2.002307, bộ loại riêng)."""
    by_file: dict[int, list[dict]] = {i: [] for i in range(len(raw_files))}
    for raw in raw_segments:
        if not isinstance(raw, dict):
            continue
        file_index = _coerce_int(raw.get("fileIndex", raw.get("index")))
        if file_index not in by_file:
            continue
        page_count = file_meta[file_index]["pageCount"]
        page_from = _coerce_int(raw.get("pageFrom")) or 1
        page_to = _coerce_int(raw.get("pageTo")) or page_count
        if not 1 <= page_from <= page_to <= page_count:
            errors.append(f"Phân đoạn fileIndex={file_index} có khoảng trang không hợp lệ: {page_from}-{page_to}.")
            continue
        by_file[file_index].append({
            "fileIndex": file_index, "pageFrom": page_from, "pageTo": page_to,
            "type": _normalize_type(raw.get("type") or raw.get("detectedType")),
            "documentName": str(raw.get("documentName") or raw.get("title") or "").strip(),
        })

    valid: list[dict] = []
    for file_index in range(len(raw_files)):
        meta = file_meta[file_index]
        page_count = meta["pageCount"]
        items = sorted(by_file[file_index], key=lambda x: (x["pageFrom"], x["pageTo"]))
        if not meta["pageBoundariesAvailable"]:
            first = items[0] if items else _fallback_segment(file_index, 1, page_count)
            valid.append({**first, "pageFrom": 1, "pageTo": page_count})
            continue
        occupied: set[int] = set()
        accepted: list[dict] = []
        for item in items:
            pages = set(range(item["pageFrom"], item["pageTo"] + 1))
            if occupied & pages:
                errors.append(f"Phân đoạn fileIndex={file_index} bị chồng trang; bỏ đoạn {item['pageFrom']}-{item['pageTo']}.")
                continue
            occupied.update(pages)
            accepted.append(item)
        missing = [p for p in range(1, page_count + 1) if p not in occupied]
        start = prev = None
        for page in missing + [None]:
            if page is not None and start is None:
                start = prev = page
            elif page is not None and page == prev + 1:
                prev = page
            else:
                if start is not None:
                    accepted.append(_fallback_segment(file_index, start, prev))
                start = prev = page
        valid.extend(sorted(accepted, key=lambda x: x["pageFrom"]))
    return sorted(valid, key=lambda x: (x["fileIndex"], x["pageFrom"]))


def missing_warnings(found_rows: set[int]) -> list[str]:
    warnings = []
    if 1 not in found_rows:
        warnings.append("Chưa có bản sao chứng thực giấy chứng nhận người có công / giấy tờ xác nhận quan hệ với người có "
                        "công (dòng 1) — cần bổ sung.")
    if 2 not in found_rows:
        warnings.append("Chưa có Giấy xác nhận thân nhân người có công Mẫu số 03 (dòng 2) — cần bổ sung.")
    return warnings


def reuse_for_don_row(attachments: list[dict]) -> list[dict]:
    """Không có đơn riêng → mỗi mục Mẫu 03 của dòng 2 thêm một bản sang dòng 3 (cùng tệp / cùng trang)."""
    row = _ROWS[3]
    return [{**item, "componentName": row["componentName"], "componentIndex": 3, "loaiBan": row["loaiBan"],
             "reusedFromRow": 2}
            for item in attachments if item["componentIndex"] == 2]


def build_plan_items(
    raw_files: list[dict],
    segments: list[dict],
    file_meta: dict[int, dict],
    pages_by_file: dict[int, dict[int, str]],
) -> tuple[list[dict], list[dict], list[str]]:
    """Đoạn đã hợp lệ → (attachments, classified, warnings). Thuần tất định, không gọi OCR/LLM."""
    dropped = duplicate_files(pages_by_file)
    typed: list[tuple[dict, str]] = []
    for segment in segments:
        doc_type = segment["type"]
        if doc_type == _OTHER and segment.get("noLlm"):
            doc_type = _rule_type(_segment_text(segment, pages_by_file))
        typed.append((segment, doc_type))
    typed = _merge_adjacent(_inherit_continuations(typed, pages_by_file))

    classified: list[dict] = []
    unknown: list[str] = []
    by_row: dict[int, list[tuple[dict, str]]] = {}
    for segment, doc_type in typed:
        file = raw_files[segment["fileIndex"]]
        row_idx = _ROUTE.get(doc_type, _FALLBACK_ROW)
        entry = {"fileIndex": segment["fileIndex"], "fileName": file.get("name"), "pageFrom": segment["pageFrom"],
                 "pageTo": segment["pageTo"], "type": doc_type, "componentIndex": row_idx}
        if segment["fileIndex"] in dropped:
            classified.append({**entry, "duplicateOf": dropped[segment["fileIndex"]]})
            continue
        if doc_type not in _ROUTE:
            unknown.append(f"{file.get('name')} trang {segment['pageFrom']}-{segment['pageTo']}")
        by_row.setdefault(row_idx, []).append((segment, doc_type))
        classified.append(entry)

    order = {t: i for i, t in enumerate(_ORDER)}
    attachments: list[dict] = []
    used_names: set[str] = set()
    for row_idx in sorted(by_row):
        row = _ROWS[row_idx]
        parts = sorted(by_row[row_idx], key=lambda p: (order.get(p[1], 99), p[0]["fileIndex"], p[0]["pageFrom"]))
        for segment, doc_type in parts:
            file = raw_files[segment["fileIndex"]]
            default_name = _NAMES.get(doc_type, "Giấy tờ kèm theo")
            source = _source_segment(segment, file_meta[segment["fileIndex"]]["pageCount"])
            item = {
                "fileIndex": segment["fileIndex"],
                "fileName": str(file.get("name") or f"file-{segment['fileIndex'] + 1}"),
                "documentName": _unique_name(
                    (segment.get("documentName") or default_name).replace("/", "-"), used_names, default_name),
                "loaiBan": row["loaiBan"],
                "detectedType": doc_type,
                "componentName": row["componentName"],
                "componentIndex": row_idx,
                "target": "attp-row",
                "needsAddComponent": False,
            }
            if source["pageIndexes"] is not None:
                item["sourceSegments"] = [source]
            attachments.append(item)

    warnings = missing_warnings(set(by_row)) + duplicate_warnings(raw_files, dropped)
    if 3 not in by_row and 2 in by_row:
        attachments.extend(reuse_for_don_row(attachments))
        warnings.append(REUSE_WARNING)
    if unknown:
        warnings.append("Giấy chưa rõ loại đã đính chung dòng 1: " + "; ".join(unknown))
    return attachments, classified, warnings


async def _classify_with_llm(documents: list[dict[str, Any]]) -> list[dict]:
    if not documents:
        return []
    page_total = sum(len(d.get("pages") or []) for d in documents)
    raw = await client.chat(
        [
            {"role": "system", "content": prompt.SYSTEM_PROMPT},
            {"role": "user", "content": prompt.build_user_prompt(documents)},
        ],
        max_tokens=max(1200, min(6000, page_total * 120)),
        enable_thinking=settings.agent_reasoning,
    )
    return client.extract_json_block(raw).get("documents", []) or []


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    errors: list[str] = []
    raw_files = [{"name": f.name, "type": f.type, "dataUrl": f.dataUrl} for f in files]
    ocr_pairs = [(i, f) for i, f in enumerate(raw_files) if f.get("type") in _OCR_TYPES]

    t0 = time.monotonic()
    ocr_results = await ocr.ocr_per_file([f for _, f in ocr_pairs]) if ocr_pairs else []
    ocr_ms = int((time.monotonic() - t0) * 1000)
    ocr_by_index = {ri: res for (ri, _), res in zip(ocr_pairs, ocr_results)}
    for ri, res in ocr_by_index.items():
        if res.get("error"):
            errors.append(f"OCR fileIndex={ri} {raw_files[ri].get('name')}: {res['error']}")

    file_meta: dict[int, dict] = {}
    pages_by_file: dict[int, dict[int, str]] = {}
    llm_docs: list[dict] = []
    for file_index, file in enumerate(raw_files):
        text = str((ocr_by_index.get(file_index) or {}).get("text") or "")
        page_count = _pdf_page_count(file)
        pages, boundaries = _split_ocr_pages(text, page_count)
        page_count = max(page_count, max(pages, default=1))
        file_meta[file_index] = {"pageCount": page_count, "pageBoundariesAvailable": boundaries}
        pages_by_file[file_index] = pages
        if text.strip():
            llm_docs.append({
                "fileIndex": file_index, "pageCount": page_count, "pageBoundariesAvailable": boundaries,
                "pages": [{"pageNumber": p, "ocrText": _truncate(t)} for p, t in sorted(pages.items())],
            })

    t1 = time.monotonic()
    raw_segments: list[dict] = []
    if llm_docs:
        try:
            raw_segments = await _classify_with_llm(llm_docs)
        except Exception as e:  # noqa: BLE001 — chia giấy hỏng thì đính nguyên tệp như chế độ không tách
            from ..dinh_kem_khong_tach.planner import plan as plan_without_split

            result = await plan_without_split(files, options, session)
            result["errors"] = [f"attachment_agent (tách): {e}", *result.get("errors", [])]
            return result
    llm_ms = int((time.monotonic() - t1) * 1000)

    segments = _validated_segments(raw_segments, raw_files, file_meta, errors)
    attachments, classified, warnings = build_plan_items(raw_files, segments, file_meta, pages_by_file)
    errors.extend(warnings)

    indexed_ocr = [{**res, "name": f"fileIndex={i} · {raw_files[i].get('name')}"} for i, res in ocr_by_index.items()]
    return {
        "attachments": attachments,
        "extracted": {
            "documents": [f["name"] for f in raw_files],
            "ocrDocuments": [raw_files[i]["name"] for i, r in ocr_by_index.items() if r.get("text")],
            "llmDocuments": [raw_files[d["fileIndex"]]["name"] for d in llm_docs],
            "sessionId": (session or {}).get("request_id"),
            "classified": classified,
            "rows": [{"componentIndex": k, **row} for k, row in _ROWS.items()],
        },
        "ocr_text": join_ocr_documents(indexed_ocr),
        "llm_output": {"documents": raw_segments},
        "stats": {"ocr_latency_ms": ocr_ms, "llm_latency_ms": llm_ms, "total_latency_ms": ocr_ms + llm_ms},
        "errors": errors,
    }
