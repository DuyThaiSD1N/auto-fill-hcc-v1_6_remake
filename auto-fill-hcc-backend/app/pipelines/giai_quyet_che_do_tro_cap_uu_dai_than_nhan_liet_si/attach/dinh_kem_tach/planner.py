"""Đính kèm bước "Thành phần hồ sơ" cho "Giải quyết chế độ trợ cấp ưu đãi đối với thân nhân liệt sĩ" (1.010801, cổng Bộ
Nội vụ — Angular mat-table, engine FE `attp-row`) — chế độ TÁCH giấy tờ.

OCR per-file có header "Trang n/m" → MỘT lượt LLM gán KHOẢNG TRANG + loại cho từng đoạn → hậu xử lý tất định (chống chồng
/ sót trang, trang nối tiếp mang loại giấy trước) → MỖI giấy một mục riêng vào đúng dòng; chỉ cắt trang (`sourceSegments`)
khi giấy chiếm một phần file. LLM lỗi → chế độ không tách (đính nguyên tệp). Khuôn chép từ cấp giấy xác nhận thân nhân
người có công (1.010833, cùng cổng).

Bảng 3 dòng theo ảnh ánh xạ thành phần hồ sơ:
  1. "Đơn đề nghị Mẫu số 05 Phụ lục I Nghị định số 131/2021/NĐ-CP …" (1 Bản chính) ← Bản khai Mẫu 05 (2 trang, một giấy).
  2. "Bản sao được chứng thực từ Bằng “Tổ quốc ghi công” …" (1 Bản sao) ← Bằng TQGC (bản sao + trang lời chứng).
  3. "Và một trong các giấy tờ sau: …" (1 Bản chính, ô nhận nhiều tệp) ← văn bản đồng thuận → giấy khai sinh → giấy xác
     nhận cơ sở giáo dục → giấy xác nhận khuyết tật → giấy xác nhận thu nhập Mẫu 47 (đúng thứ tự 3.1 → 3.5), CCCD và giấy
     chưa rõ loại xếp cuối dòng 3.
Tệp TRÙNG nội dung các tệp khác (bộ hồ sơ PDF gộp tải lên cùng các tệp lẻ, ảnh ánh xạ: "không đính kèm tệp …TronBo.pdf")
→ không đính thêm (`duplicate_files` của 2.002307).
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

_BAN_KHAI = "ban_khai"
_BANG = "bang_tqgc"
_DONG_THUAN = "van_ban_dong_thuan"
_KHAI_SINH = "giay_khai_sinh"
_GIAO_DUC = "gxn_co_so_giao_duc"
_KHUYET_TAT = "gxn_khuyet_tat"
_THU_NHAP = "gxn_thu_nhap"
_CCCD = "cccd"
_OTHER = "other"
_ORDER = [_BAN_KHAI, _BANG, _DONG_THUAN, _KHAI_SINH, _GIAO_DUC, _KHUYET_TAT, _THU_NHAP, _CCCD, _OTHER]
_ALLOWED = set(_ORDER)

# componentName = ĐOẠN TEXT ĐẶC TRƯNG của dòng (FE khớp substring fold); componentIndex = STT dòng (1-based). Cổng ghi
# "131/2021/NĐ- CP" (có dấu cách) và ngoặc kép cong quanh "Tổ quốc ghi công" → cắt trước các chỗ đó.
_ROWS: dict[int, dict[str, str]] = {
    1: {"componentName": "Đơn đề nghị Mẫu số 05 Phụ lục I Nghị định số 131/2021",
        "documentName": "Bản khai tình hình thân nhân liệt sĩ", "loaiBan": "Bản chính"},
    2: {"componentName": "Bản sao được chứng thực từ Bằng",
        "documentName": "Bản sao Bằng Tổ quốc ghi công", "loaiBan": "Bản sao"},
    3: {"componentName": "Và một trong các giấy tờ sau",
        "documentName": "Giấy tờ chứng minh thân nhân liệt sĩ", "loaiBan": "Bản chính"},
}
_ROUTE: dict[str, int] = {_BAN_KHAI: 1, _BANG: 2, _DONG_THUAN: 3, _KHAI_SINH: 3, _GIAO_DUC: 3, _KHUYET_TAT: 3,
                          _THU_NHAP: 3, _CCCD: 3}
_FALLBACK_ROW = 3
_NAMES = {_BAN_KHAI: _ROWS[1]["documentName"], _BANG: _ROWS[2]["documentName"],
          _DONG_THUAN: "Văn bản đồng thuận của thân nhân liệt sĩ", _KHAI_SINH: "Bản sao Giấy khai sinh",
          _GIAO_DUC: "Giấy xác nhận của cơ sở giáo dục", _KHUYET_TAT: "Giấy xác nhận khuyết tật",
          _THU_NHAP: "Giấy xác nhận thu nhập Mẫu 47", _CCCD: "Căn cước công dân"}
_ID_CARD_MARKERS = ("can cuoc cong dan", "chung minh nhan dan", "the can cuoc", "citizen identity", "idvnm")


def _normalize_type(value: str) -> str:
    t = re.sub(r"[\s-]+", "_", _fold(value or ""))
    if t in _ALLOWED:
        return t
    if "ban_khai" in t or "mau_05" in t or "mau_so_05" in t:
        return _BAN_KHAI
    if "ghi_cong" in t or "tqgc" in t:
        return _BANG
    if "dong_thuan" in t:
        return _DONG_THUAN
    if "khai_sinh" in t:
        return _KHAI_SINH
    if "giao_duc" in t or "theo_hoc" in t or "sinh_vien" in t:
        return _GIAO_DUC
    if "khuyet_tat" in t:
        return _KHUYET_TAT
    if "thu_nhap" in t or "mau_47" in t:
        return _THU_NHAP
    if "cccd" in t or "can_cuoc" in t or "cmnd" in t:
        return _CCCD
    return _OTHER


def _rule_type(text: str) -> str:
    """Fallback khi LLM trả other — nhận theo TIÊU ĐỀ đầu đoạn (giấy thu nhập nhắc giấy khuyết tật → xét trước)."""
    h = _fold(text)
    if not h:
        return _OTHER
    head = h[:700]
    if "tinh hinh than nhan liet si" in head:
        return _BAN_KHAI
    if "giay xac nhan thu nhap" in head:
        return _THU_NHAP
    if "giay xac nhan khuyet tat" in head:
        return _KHUYET_TAT
    if "van ban dong thuan" in head:
        return _DONG_THUAN
    if "giay khai sinh" in head or "trich luc khai sinh" in head:
        return _KHAI_SINH
    if "dang theo hoc" in head:
        return _GIAO_DUC
    if "to quoc ghi cong" in head:
        return _BANG
    if any(m in h for m in _ID_CARD_MARKERS):
        return _CCCD
    return _OTHER


def _validated_segments(raw_segments: list[dict], raw_files: list[dict], file_meta: dict[int, dict],
                        errors: list[str]) -> list[dict]:
    """Chống khoảng trang sai / chồng trang; trang sót thành đoạn `other` (như 1.010833, bộ loại riêng)."""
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
        warnings.append("Chưa có Bản khai tình hình thân nhân liệt sĩ Mẫu số 05 (dòng 1) — cần bổ sung.")
    if 2 not in found_rows:
        warnings.append("Chưa có bản sao chứng thực Bằng 'Tổ quốc ghi công' (dòng 2) — cần bổ sung.")
    if 3 not in found_rows:
        warnings.append("Chưa có giấy tờ chứng minh của dòng 3 (văn bản đồng thuận / giấy khai sinh / giấy xác nhận cơ sở "
                        "giáo dục / giấy xác nhận khuyết tật / giấy xác nhận thu nhập) — cổng bắt buộc dòng này, cần bổ "
                        "sung.")
    return warnings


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
    if unknown:
        warnings.append("Giấy chưa rõ loại đã đính chung dòng 3: " + "; ".join(unknown))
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
