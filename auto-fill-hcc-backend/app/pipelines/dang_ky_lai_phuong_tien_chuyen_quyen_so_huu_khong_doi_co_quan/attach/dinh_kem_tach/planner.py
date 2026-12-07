"""Đính kèm bước "Thành phần hồ sơ" cho "Đăng ký lại phương tiện ... chuyển quyền sở hữu" (1.004002, Angular
mat-table, engine FE `attp-row`).

ENGINE TÁCH ĐOẠN (như cap_moi_chung_chi_hanh_nghe_moi_gioi_bat_dong_san): OCR per-file có header "Trang n/m" → LLM
gán KHOẢNG TRANG + loại cho từng đoạn → hậu xử lý tất định → MỖI ĐOẠN (một giấy liền trang trong một tệp) là một item
riêng của dòng (dòng attp-row nhận nhiều tệp), theo thứ tự cố định; đoạn chỉ là một phần tệp thì gửi `sourceSegments`
để FE cắt trang. Hồ sơ hay là MỘT PDF chứa cả bộ giấy tờ.

Bảng 4 dòng (theo ảnh ánh xạ của thủ tục):
  1. Biên lai nộp lệ phí trước bạ                ← Giấy nộp tiền NSNN (Bản chính)
  2. GCN an toàn kỹ thuật và BVMT còn hiệu lực    ← GCN ATKT&BVMT (Bản chính; bản sao chứng thực → Bản sao)
  3. Hợp đồng mua bán / quyết định điều chuyển... ← Hợp đồng + lời chứng, Hóa đơn GTGT, GCN đăng ký PT cũ
                                                   (mỗi giấy một tệp; Bản sao — hợp đồng nộp là bản sao chứng thực)
  4. Đơn đề nghị đăng ký lại PT thủy nội địa      ← Đơn Mẫu 07, Đơn xóa đăng ký Mẫu 10 (mỗi đơn một tệp; chỉ có Bản chính)
GCN đăng ký cũ, hóa đơn, Đơn Mẫu 10 không có dòng riêng → đính chung dòng 3 / 4 thay vì "Thêm giấy tờ". Dòng 1, 2 chỉ
áp dụng phương tiện thuộc diện nộp lệ phí trước bạ / đăng kiểm — không có giấy thì gửi `untickRows` bỏ tick. CCCD và
đoạn chưa rõ loại không có dòng → MỖI ĐOẠN một tệp riêng đính chung dòng 4 (Đơn), kèm cảnh báo.
"""

import re
import time
from typing import Any

from app.config import settings
from app.pipelines._shared import fold as _fold
from app.pipelines._shared.documents import join_ocr_documents
from app.pipelines.cap_moi_chung_chi_hanh_nghe_moi_gioi_bat_dong_san.attach.dinh_kem_tach.planner import _certified
from app.pipelines.chia_tach_sap_nhap_hop_nhat_hoi_cap_tinh.attach.dinh_kem_khong_tach.planner import ten_giay_la
from app.pipelines.chia_tach_sap_nhap_hop_nhat_hoi_cap_tinh.attach.dinh_kem_tach.planner import (
    _fallback_segment,
    _segment_text,
    _source_segment,
    _split_ocr_pages,
)
from app.pipelines.dang_ky_bien_dong_chia_tach_hop_nhat_sap_nhap_to_chuc_cap_gcn_tung_thua.attach.dinh_kem_tach.planner import (
    _coerce_int,
    _merge_adjacent,
    _pdf_page_count,
    _truncate,
    _unique_name,
)
from . import prompt
from app.process.schemas import FileItem
from app.services import ocr
from app.services.llm import client

_OCR_TYPES = {"image/jpeg", "image/png", "image/jpg", "application/pdf"}

_DON_07 = "don_dang_ky_lai"
_DON_10 = "don_xoa_dang_ky"
_GCN_DK = "gcn_dang_ky"
_GCN_ATKT = "gcn_an_toan_ky_thuat"
_HOP_DONG = "hop_dong"
_HOA_DON = "hoa_don"
_BIEN_LAI = "bien_lai_le_phi"
_CCCD = "cccd"
_OTHER = "other"
_ALLOWED = {_DON_07, _DON_10, _GCN_DK, _GCN_ATKT, _HOP_DONG, _HOA_DON, _BIEN_LAI, _CCCD, _OTHER}
# CCCD/đoạn chưa rõ loại không có dòng riêng → đính chung dòng Đơn.
_FALLBACK_ROW = 4

# componentName = ĐOẠN TEXT ĐẶC TRƯNG của dòng (FE khớp substring fold); componentIndex = STT dòng (1-based).
_ROWS: dict[int, dict[str, str]] = {
    1: {"componentName": "Biên lai nộp lệ phí trước bạ",
        "documentName": "Biên lai nộp lệ phí trước bạ", "loaiBan": "Bản chính"},
    2: {"componentName": "Giấy chứng nhận an toàn kỹ thuật và bảo vệ môi trường của phương tiện",
        "documentName": "Giấy chứng nhận an toàn kỹ thuật, môi trường", "loaiBan": "Bản chính"},
    3: {"componentName": "Hợp đồng mua bán phương tiện hoặc quyết định điều chuyển phương tiện",
        "documentName": "Hợp đồng mua bán, hóa đơn, giấy đăng ký cũ", "loaiBan": "Bản sao"},
    4: {"componentName": "Đơn đề nghị đăng ký lại phương tiện thủy nội địa",
        "documentName": "Đơn đề nghị đăng ký lại, đơn xóa đăng ký", "loaiBan": "Bản chính"},
}
_ROUTE = {_BIEN_LAI: 1, _GCN_ATKT: 2, _HOP_DONG: 3, _HOA_DON: 3, _GCN_DK: 3, _DON_07: 4, _DON_10: 4}
# Thứ tự các item trong CÙNG một dòng (theo ảnh ánh xạ).
_ORDER = [_DON_07, _DON_10, _BIEN_LAI, _GCN_ATKT, _HOP_DONG, _HOA_DON, _GCN_DK]
# Dòng chỉ áp dụng cho một số phương tiện → không có giấy thì bỏ tick, chỉ nhắc.
_CONDITIONAL_ROWS = {
    1: "Biên lai nộp lệ phí trước bạ (phương tiện thuộc diện nộp lệ phí trước bạ)",
    2: "Giấy chứng nhận an toàn kỹ thuật và BVMT còn hiệu lực (phương tiện thuộc diện đăng kiểm)",
}
_REQUIRED = [
    (3, "Hợp đồng mua bán / quyết định điều chuyển / giấy tờ cho, tặng, thừa kế phương tiện"),
    (4, "Đơn đề nghị đăng ký lại phương tiện thủy nội địa (Mẫu số 07)"),
]


def _normalize_type(value: str) -> str:
    t = re.sub(r"[\s-]+", "_", _fold(value or ""))
    if t in _ALLOWED:
        return t
    if "xoa" in t:
        return _DON_10
    if "dang_ky_lai" in t or "mau_07" in t or t == "don":
        return _DON_07
    if "an_toan" in t or "dang_kiem" in t or "atkt" in t:
        return _GCN_ATKT
    if "gcn" in t or "chung_nhan_dang_ky" in t:
        return _GCN_DK
    if "hop_dong" in t or "dieu_chuyen" in t or "cong_chung" in t:
        return _HOP_DONG
    if "hoa_don" in t or "vat" in t:
        return _HOA_DON
    if "bien_lai" in t or "le_phi" in t or "ngan_sach" in t or "nop_tien" in t:
        return _BIEN_LAI
    if "cccd" in t or "can_cuoc" in t or "cmnd" in t or "chieu" in t:
        return _CCCD
    return _OTHER


def _validated_segments(raw_segments: list[dict], raw_files: list[dict], file_meta: dict[int, dict],
                        errors: list[str]) -> list[dict]:
    """Chống khoảng trang sai / chồng trang; trang sót thành đoạn `other`."""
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


def _rule_type(text: str) -> str:
    """Dự phòng khi LLM không trả kết quả (lỗi / sót trang). Nhận theo TIÊU ĐỀ đầu đoạn — Đơn 07, hóa đơn, hợp đồng đều nhắc số đăng ký / GCN
    đăng ký trong thân văn bản."""
    h = _fold(text)
    if not h:
        return _OTHER
    head = h[:600]
    if "dang ky lai phuong tien" in head:
        return _DON_07
    if "xoa dang ky phuong tien" in head:
        return _DON_10
    if "an toan ky thuat va bao ve moi truong" in head:
        return _GCN_ATKT
    if "hop dong mua ban phuong tien" in head or "loi chung cua cong chung vien" in head:
        return _HOP_DONG
    if "hoa don gia tri gia tang" in head or "vat invoice" in head:
        return _HOA_DON
    if "nop tien vao ngan sach" in head or "le phi truoc ba" in h:
        return _BIEN_LAI
    if "chung nhan dang ky phuong tien" in head and "da duoc dang ky phuong tien" in h:
        return _GCN_DK
    if any(m in h for m in ("can cuoc cong dan", "chung minh nhan dan", "identity card", "idvnm")):
        return _CCCD
    return _OTHER


def _inherit_continuations(typed: list[tuple[dict, str]],
                           pages_by_file: dict[int, dict[int, str]]) -> list[tuple[dict, str]]:
    """Đoạn LLM KHÔNG trả (``noLlm``) còn `other`, không có quốc hiệu, CÙNG file, ngay sau một giấy tờ → trang nối tiếp
    (trang 2-3 hợp đồng, lời chứng, trang chứng thực bản sao). Đoạn LLM đã trả other thì giữ other."""
    out: list[tuple[dict, str]] = []
    prev: tuple[dict, str] | None = None
    for segment, doc_type in typed:
        if (doc_type == _OTHER and segment.get("noLlm") and prev and prev[1] not in (_OTHER, _CCCD)
                and prev[0]["fileIndex"] == segment["fileIndex"]):
            head = _fold(_segment_text(segment, pages_by_file))[:500]
            if "cong hoa xa hoi chu nghia" not in head:
                doc_type = prev[1]
        out.append((segment, doc_type))
        prev = (segment, doc_type)
    return out


def build_plan_items(
    raw_files: list[dict],
    segments: list[dict],
    file_meta: dict[int, dict],
    pages_by_file: dict[int, dict[int, str]],
) -> tuple[list[dict], list[dict], list[str]]:
    """Đoạn đã hợp lệ → (attachments, classified, warnings). Thuần tất định, không gọi OCR/LLM."""
    typed: list[tuple[dict, str]] = []
    for segment in segments:
        doc_type = segment["type"]
        # LLM là chính — trả other thì giữ other; rule OCR chỉ cho đoạn LLM không trả (LLM lỗi / sót trang).
        if segment.get("noLlm"):
            doc_type = _rule_type(_segment_text(segment, pages_by_file))
        typed.append((segment, doc_type))
    typed = _merge_adjacent(_inherit_continuations(typed, pages_by_file))
    found = {doc_type for _, doc_type in typed}

    classified: list[dict] = []
    warnings: list[str] = []
    extra_pages: list[str] = []
    extra_parts: list[tuple[dict, str]] = []
    by_row: dict[int, list[tuple[dict, str]]] = {}

    for segment, doc_type in typed:
        file = raw_files[segment["fileIndex"]]
        base = {"fileIndex": segment["fileIndex"], "fileName": file.get("name"),
                "pageFrom": segment["pageFrom"], "pageTo": segment["pageTo"], "type": doc_type}
        row_idx = _ROUTE.get(doc_type)
        if row_idx is None:
            extra_pages.append(f"{file.get('name')} trang {segment['pageFrom']}-{segment['pageTo']}")
            extra_parts.append((segment, doc_type))
            classified.append({**base, "componentIndex": _FALLBACK_ROW, "routedTo": _FALLBACK_ROW})
            continue
        by_row.setdefault(row_idx, []).append((segment, doc_type))
        classified.append({**base, "componentIndex": row_idx})

    order = {t: i for i, t in enumerate(_ORDER)}
    attachments: list[dict] = []
    used_names: set[str] = set()

    def segment_item(segment: dict, doc_type: str, base_name: str, row: dict, fallback_name: str = "") -> dict:
        """Một giấy = một file riêng (dòng attp-row nhận nhiều file); chỉ cắt trang khi giấy chiếm một phần file."""
        page_count = file_meta[segment["fileIndex"]]["pageCount"]
        source = _source_segment(segment, page_count)
        item = {
            "fileIndex": segment["fileIndex"],
            "fileName": str(raw_files[segment["fileIndex"]].get("name") or f"file-{segment['fileIndex'] + 1}"),
            "documentName": _unique_name(base_name.replace("/", "-"), used_names,
                                         fallback_name or row["documentName"]),
            "componentName": row["componentName"],
            "loaiBan": row["loaiBan"],
            "target": "attp-row",
            "needsAddComponent": False,
            "detectedType": doc_type,
            "includedTypes": [doc_type],
        }
        if source["pageIndexes"] is not None and source["pageIndexes"] != list(range(page_count)):
            item["sourceSegments"] = [source]
        return item

    for row_idx in sorted(by_row):
        row = _ROWS[row_idx]
        parts = sorted(by_row[row_idx], key=lambda p: (order.get(p[1], 99), p[0]["fileIndex"], p[0]["pageFrom"]))
        for segment, doc_type in parts:
            item = segment_item(segment, doc_type, ten_giay_la(row["documentName"], segment.get("documentName")), row)
            if row_idx == 2 and _certified(_segment_text(segment, pages_by_file)):
                item["loaiBan"] = "Bản sao"
            attachments.append({**item, "componentIndex": row_idx})

    # Đoạn không có dòng riêng: mỗi đoạn một tệp riêng ở dòng Đơn. CCCD tên chuẩn; giấy khác mang tiêu đề LLM đọc
    # trên giấy (không có thì tên tệp bỏ đuôi; tên tệp chung chung kiểu scan_0001 → "Giấy tờ kèm theo").
    fallback_row = _ROWS[_FALLBACK_ROW]
    for segment, doc_type in extra_parts:
        file_name = str(raw_files[segment["fileIndex"]].get("name") or f"file-{segment['fileIndex'] + 1}")
        if doc_type == _CCCD:
            name = fallback_name = "Căn cước công dân"
        else:
            name, fallback_name = ten_giay_la(file_name, segment.get("documentName")), "Giấy tờ kèm theo"
        attachments.append({
            **segment_item(segment, doc_type, name, fallback_row, fallback_name),
            "componentIndex": _FALLBACK_ROW,
        })

    # Dòng 1, 2 chỉ áp dụng một số phương tiện — cổng tick sẵn thì bỏ tick khi hồ sơ không có giấy.
    untick = [_ROWS[idx]["componentName"] for idx in _CONDITIONAL_ROWS if idx not in by_row]
    if attachments and untick:
        attachments[0]["untickRows"] = untick

    # --- Cảnh báo ---
    for row_idx, label in _REQUIRED:
        if row_idx not in by_row:
            warnings.append(f"Chưa có {label} (dòng {row_idx}) — cần bổ sung.")
    for row_idx, label in _CONDITIONAL_ROWS.items():
        if row_idx not in by_row:
            warnings.append(f"Hồ sơ không có {label} — đã bỏ tick dòng {row_idx}; bổ sung nếu phương tiện thuộc diện.")
    if _HOP_DONG in found and _GCN_DK not in found:
        warnings.append("Chưa thấy Giấy chứng nhận đăng ký phương tiện cũ trong hồ sơ — cần nộp kèm để đăng ký lại.")
    if extra_pages:
        warnings.append(f"Giấy tờ không có dòng riêng hoặc chưa rõ loại đã đính chung dòng \"{fallback_row['componentName']}\": "
                        + "; ".join(extra_pages))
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
        max_tokens=max(800, min(4000, page_total * 180)),
        enable_thinking=settings.agent_reasoning,
    )
    parsed = client.extract_json_block(raw)
    return parsed.get("documents", []) or []


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    _ = options or {}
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
            # Import trễ: chế độ không tách import bảng dòng của module này.
            from ..dinh_kem_khong_tach.planner import plan as plan_without_split

            result = await plan_without_split(files, options, session)
            result["errors"] = [f"attachment_agent (tách): {e}", *result.get("errors", [])]
            return result
    llm_ms = int((time.monotonic() - t1) * 1000)

    segments = _validated_segments(raw_segments, raw_files, file_meta, errors)
    attachments, classified, warnings = build_plan_items(raw_files, segments, file_meta, pages_by_file)
    errors.extend(warnings)

    indexed_ocr = []
    for file_index, file in enumerate(raw_files):
        res = ocr_by_index.get(file_index)
        if res:
            indexed_ocr.append({**res, "name": f"fileIndex={file_index} · {file.get('name')}"})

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
