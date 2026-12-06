"""Đính kèm TÁCH giấy tờ cho xác nhận điều kiện diện tích nhà ở để đăng ký thường trú (1.013314, cổng Khánh Hòa) — cài đặt
"Tách giấy tờ" bật.

LLM đọc đầu từng trang trong MỘT lượt, chỉ ra trang nào mở giấy mới và loại giấy; mỗi giấy thành một mục có
`sourceSegments` (extension cắt đúng các trang) vào dòng duy nhất của bảng (Tờ khai Mẫu 02). Trang trắng bỏ. Tệp không cắt
được (ảnh, số trang OCR lệch PDF) → nguyên tệp một lần; LLM chia giấy lỗi → đính như chế độ không tách. Hàm chia trang dùng
lại của thủ tục cùng nền iGate (đính chính GCN Tuyên Quang, tính lại tiền sử dụng đất Khánh Hòa 1.115148), chỉ prompt và
bảng dòng / loại giấy là riêng.
"""

import time

from app.config import settings
from app.pipelines._shared import fold as _fold
from app.pipelines._shared.documents import representative_excerpt
from app.pipelines.dang_ky_dat_dai_lan_dau_khanh_hoa.attach.planner import _clip_title, _numbered, _other_name
from app.pipelines.di_chuyen_ho_so_nguoi_huong_tro_cap.attach.planner import splittable_pages
from app.pipelines.dinh_chinh_gcn_cap_lan_dau_sai_sot_tuyen_quang.attach.dinh_kem_tach.planner import (
    _clean_name,
    _is_blank,
    _label,
    _page_ocr,
)
from app.process.schemas import FileItem
from app.services.llm import client

from ..dinh_kem_khong_tach.planner import (
    _NAMES,
    _OTHER,
    attachment,
    document_name,
    missing_declaration_warning,
    normalize_doc_type,
    portal_rows,
    primary,
    resolve_row,
)
from ..dinh_kem_khong_tach.planner import plan as plan_without_split
from .prompt import SYSTEM_PROMPT, build_user_prompt

_OCR_TYPES = {"image/jpeg", "image/png", "image/jpg", "application/pdf"}


def parse_documents(data: dict, page_counts: dict[int, int]) -> dict[int, list[tuple[int, str, str]]]:
    """JSON LLM → {tệp: [(trang đầu 0-based, docType, tên)]} theo trang tăng dần; bỏ số trang ngoài tệp."""
    out: dict[int, list[tuple[int, str, str]]] = {}
    for item in data.get("tep") or []:
        if not isinstance(item, dict):
            continue
        try:
            file_index = int(item.get("fileIndex"))
        except (TypeError, ValueError):
            continue
        count = page_counts.get(file_index) or 0
        if not count or file_index in out:
            continue
        docs: list[tuple[int, str, str]] = []
        for doc in item.get("giayTo") or []:
            if not isinstance(doc, dict):
                continue
            try:
                page = int(doc.get("trangDau")) - 1
            except (TypeError, ValueError):
                continue
            if 0 <= page < count:
                docs.append((page, normalize_doc_type(doc.get("docType")), _clean_name(doc.get("ten"))))
        out[file_index] = sorted(docs, key=lambda doc: doc[0])
    return out


async def _segment(units: dict[int, list[str]]) -> dict[int, list[tuple[int, str, str]]]:
    payload = [
        {"fileIndex": index, "soTrang": len(pages),
         "trang": [{"trang": n + 1, "ocr": _page_ocr(page)} for n, page in enumerate(pages)]}
        for index, pages in units.items()
    ]
    messages = [{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": build_user_prompt(payload)}]
    total = sum(len(pages) for pages in units.values())
    for attempt in range(2):  # JSON hỏng → hỏi lại một lần
        # temperature 0: cùng tệp phải ra cùng cách chia giữa các lần chạy.
        raw = await client.chat(messages, temperature=0, max_tokens=max(400, min(4000, 120 + 60 * total)),
                                enable_thinking=settings.agent_reasoning)
        try:
            return parse_documents(client.extract_json_block(raw), {i: len(p) for i, p in units.items()})
        except Exception:  # noqa: BLE001
            if attempt:
                raise
    return {}


def build_plan_items(
    files: list[dict],
    pages_by_file: dict[int, list[str]],
    documents: dict[int, list[tuple[int, str, str]]],
    rows: list[tuple[int, str, str]] | None = None,
) -> tuple[list[dict], list[str], list[dict]]:
    """``pages_by_file``: trang OCR của tệp cắt được (>1 trang khớp PDF); tệp có chữ mà không cắt được mang 1 "trang"."""
    row, row_name, note = resolve_row(rows or [])
    attachments: list[dict] = []
    warnings: list[str] = [note] if note else []
    segments: list[dict] = []
    seen_names: dict[str, int] = {}
    found: set[str] = set()

    def add(file_index: int, doc_type: str, name: str, pages: list[int] | None) -> None:
        file_name = str(files[file_index].get("name") or f"file-{file_index + 1}")
        # Tên LLM đọc trên giấy làm sạch ≤45 ký tự; tệp gộp nhiều giấy giữ tên gốc.
        if name != file_name:
            name = _clip_title(name)
        name = name or (_other_name(file_name) if doc_type == _OTHER else document_name(doc_type))
        # Hai giấy cùng tên (CCCD hai người...) → đánh số để cổng và cán bộ phân biệt được.
        key = _fold(name)
        seen_names[key] = seen_names.get(key, 0) + 1
        if seen_names[key] > 1:
            name = _numbered(name, seen_names[key])
        item = attachment(file_index, file_name, row, row_name, name, doc_type)
        if pages is not None:
            item["sourceSegments"] = [{"fileIndex": file_index, "pageIndexes": pages}]
        attachments.append(item)
        segments.append({"fileName": file_name, "documentName": name, "docType": doc_type, "row": row,
                         "pages": "cả tệp" if pages is None else [p + 1 for p in pages]})
        if doc_type == _OTHER:
            where = f"{file_name}, {_label(pages)}" if pages is not None else file_name
            warnings.append(f"Chưa nhận diện chắc loại giấy tờ '{name}' ({where}) — vẫn đính vào dòng {row}; cán bộ "
                            "kiểm tra lại.")

    for index in range(len(files)):
        pages = pages_by_file.get(index) or []
        docs = documents.get(index) or []
        found.update(doc_type for _, doc_type, _ in docs)
        if len(pages) <= 1:
            # Ảnh / tệp không cắt được: nguyên tệp MỘT lần, tên theo giấy chính, như chế độ không tách.
            types = [doc_type for _, doc_type, _ in docs]
            doc_type = primary(types)
            file_name = str(files[index].get("name") or f"file-{index + 1}")
            bundled = {item for item in types if item in _NAMES}
            name = file_name if len(bundled) > 1 else next((n for _, item, n in docs if item == doc_type), "")
            add(index, doc_type, name, None)
            continue
        starts: dict[int, tuple[str, str]] = {}
        for page, doc_type, name in docs:
            starts.setdefault(page, (doc_type, name))
        starts.setdefault(0, (_OTHER, ""))
        bounds = sorted(starts) + [len(pages)]
        for first, end in zip(bounds, bounds[1:]):
            kept = [p for p in range(first, end) if not _is_blank(pages[p])]
            if not kept:
                continue  # đoạn toàn trang trắng (vd mặt sau trắng của Tờ khai)
            doc_type, name = starts[first]
            add(index, doc_type, name, None if kept == list(range(len(pages))) else kept)

    if files:
        message = missing_declaration_warning(found)
        if message:
            warnings.append(message)
    return attachments, warnings, segments


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    from app.services import ocr

    rows = portal_rows(options)
    raw_files = [{"name": item.name, "type": item.type, "dataUrl": item.dataUrl} for item in files]
    pairs = [(index, file) for index, file in enumerate(raw_files) if file.get("type") in _OCR_TYPES]
    errors: list[str] = []

    started = time.monotonic()
    ocr_results = await ocr.ocr_per_file([file for _, file in pairs]) if pairs else []
    ocr_ms = int((time.monotonic() - started) * 1000)
    pages_by_file: dict[int, list[str]] = {}
    for (index, file), result in zip(pairs, ocr_results):
        if result.get("error"):
            errors.append(f"OCR {file.get('name')}: {result['error']}")
        text = str(result.get("text") or "")
        if text.strip():
            # Không cắt được (số trang OCR lệch PDF) → cả tệp là một "trang" trích đoạn đại diện.
            pages_by_file[index] = splittable_pages(file, text) or [representative_excerpt(text, 6000)]

    started = time.monotonic()
    try:
        documents = await _segment(pages_by_file) if pages_by_file else {}
        if pages_by_file and not any(documents.values()):
            # LLM không trả bảng chia giấy cho tệp nào → như chia giấy lỗi, để lượt phân loại không tách đặt tên.
            raise ValueError("LLM không trả bảng chia giấy")
    except Exception as exc:  # noqa: BLE001 — chia giấy hỏng thì đính nguyên tệp như chế độ không tách
        result = await plan_without_split(files, options, session)
        result["errors"] = [f"Tách giấy tờ: {exc} — đính nguyên tệp.", *errors, *result.get("errors", [])]
        return result
    llm_ms = int((time.monotonic() - started) * 1000)

    attachments, warnings, segments = build_plan_items(raw_files, pages_by_file, documents, rows)
    errors.extend(warnings)
    return {
        "attachments": attachments,
        "extracted": {
            "documents": [item["name"] for item in raw_files],
            "tachGiayTo": segments,
            "sessionId": (session or {}).get("request_id"),
        },
        "stats": {"ocr_latency_ms": ocr_ms, "llm_latency_ms": llm_ms, "total_latency_ms": ocr_ms + llm_ms},
        "errors": errors,
    }
