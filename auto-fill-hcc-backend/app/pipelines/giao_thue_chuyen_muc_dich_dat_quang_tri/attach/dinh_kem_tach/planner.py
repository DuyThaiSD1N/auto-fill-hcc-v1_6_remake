"""Đính kèm TÁCH giấy tờ cho thủ tục giao đất, cho thuê đất, chuyển mục đích (iGate Quảng Trị) — cài đặt "Có tách hồ sơ
khi đính kèm" bật.

LLM đọc đầu từng trang trong MỘT lượt, chỉ ra trang nào mở giấy mới và loại giấy; mỗi loại giấy của một tệp thành MỘT tệp
cắt (`sourceSegments`) vào mọi chỗ của loại đó (dinh_kem_khong_tach.targets): Đơn đề nghị → dòng 1, Đơn đăng ký biến
động → dòng 5, Giấy chứng nhận (bản photo + bản màu gộp một tệp) → dòng 6 và 15, CCCD hai người → một dòng "Giấy tờ
nhân thân", ba tờ khai → một dòng "Tờ khai thuế, lệ phí", trích lục → dòng "Trích lục bản đồ địa chính". Trang trắng bỏ.
Tệp không cắt được (ảnh, số trang OCR lệch PDF) và trường hợp LLM chia giấy lỗi → đính như chế độ không tách.
"""

import time

from app.config import settings
from app.pipelines._shared.documents import representative_excerpt
from app.pipelines.di_chuyen_ho_so_nguoi_huong_tro_cap.attach.planner import splittable_pages
from app.pipelines.dinh_chinh_gcn_cap_lan_dau_sai_sot_tuyen_quang.attach.dinh_kem_tach.planner import (
    _clean_name,
    _is_blank,
    _page_ocr,
)
from app.process.schemas import FileItem
from app.services.llm import client

from ..dinh_kem_khong_tach.planner import (
    _name_others,
    _OTHER,
    attachment,
    document_name,
    missing_don_warning,
    normalize_doc_type,
    ordered,
    place_label,
    targets,
    whole_file_items,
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


def _file_groups(pages: list[str], docs: list[tuple[int, str, str]]) -> dict[str, tuple[list[int], list[str]]]:
    """Trang không trắng của từng loại giấy trong một tệp: {docType: (trang 0-based, tên các giấy)}."""
    starts: dict[int, tuple[str, str]] = {}
    for page, doc_type, name in docs:
        starts.setdefault(page, (doc_type, name))
    starts.setdefault(0, (_OTHER, ""))
    bounds = sorted(starts) + [len(pages)]
    groups: dict[str, tuple[list[int], list[str]]] = {}
    for first, end in zip(bounds, bounds[1:]):
        kept = [p for p in range(first, end) if not _is_blank(pages[p])]
        if not kept:
            continue  # đoạn toàn trang trắng
        doc_type, name = starts[first]
        group = groups.setdefault(doc_type, ([], []))
        group[0].extend(kept)
        group[1].append(name)
    return groups


def build_plan_items(
    files: list[dict],
    pages_by_file: dict[int, list[str]],
    documents: dict[int, list[tuple[int, str, str]]],
) -> tuple[list[dict], list[str], list[dict]]:
    """``pages_by_file``: trang OCR của tệp cắt được (>1 trang khớp PDF); tệp có chữ mà không cắt được mang 1 "trang"."""
    attachments: list[dict] = []
    warnings: list[str] = []
    segments: list[dict] = []
    seen_types: set[str] = set()

    for index in range(len(files)):
        file_name = str(files[index].get("name") or f"file-{index + 1}")
        pages = pages_by_file.get(index) or []
        docs = documents.get(index) or []
        seen_types.update(doc_type for _, doc_type, _ in docs)
        if len(pages) <= 1:
            # Ảnh / tệp không cắt được: nguyên tệp vào mọi chỗ của các loại giấy, như chế độ không tách.
            items, notes = whole_file_items(index, file_name, [doc_type for _, doc_type, _ in docs])
            attachments.extend(items)
            warnings.extend(notes)
            segments.extend({"fileName": file_name, "documentName": item["documentName"],
                             "docType": item["detectedType"], "pages": "cả tệp"} for item in items)
            continue
        for doc_type, (kept, names) in _file_groups(pages, docs).items():
            # Nhiều giấy cùng loại (GCN photo + màu, CCCD hai người, ba tờ khai) gộp một tệp → mang tên chung của loại.
            name = (names[0] if len(names) == 1 and names[0] else document_name(doc_type)) or file_name
            whole = kept == list(range(len(pages)))
            for target in targets(doc_type):
                item = attachment(index, file_name, target, name, doc_type)
                if not whole:
                    item["sourceSegments"] = [{"fileIndex": index, "pageIndexes": kept}]
                attachments.append(item)
            segments.append({"fileName": file_name, "documentName": name, "docType": doc_type,
                             "places": [place_label(target) for target in targets(doc_type)],
                             "pages": "cả tệp" if whole else [p + 1 for p in kept]})
            if doc_type == _OTHER:
                warnings.append(f"Chưa nhận diện chắc loại giấy tờ ở {file_name}, trang "
                                f"{', '.join(str(p + 1) for p in kept)} — tạm đính vào dòng 1 (Đơn); cán bộ kiểm tra lại.")
    if files:
        warnings.extend(missing_don_warning(seen_types))
    attachments = ordered(attachments)
    _name_others(attachments, {})
    return attachments, warnings, segments


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    from app.services import ocr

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
    except Exception as exc:  # noqa: BLE001 — chia giấy hỏng thì đính nguyên tệp như chế độ không tách
        result = await plan_without_split(files, options, session)
        result["errors"] = [f"Tách giấy tờ: {exc} — đính nguyên tệp.", *errors, *result.get("errors", [])]
        return result
    if pages_by_file and not any(documents.values()):
        # LLM chia giấy không trả giấy nào → đính nguyên tệp như chế độ không tách (LLM phân loại + đọc tiêu đề giấy lạ),
        # không để mọi tệp thành giấy lạ mang tên tệp.
        result = await plan_without_split(files, options, session)
        result["errors"] = ["Tách giấy tờ: không chia được giấy — đính nguyên tệp.", *errors, *result.get("errors", [])]
        return result
    llm_ms = int((time.monotonic() - started) * 1000)

    attachments, warnings, segments = build_plan_items(raw_files, pages_by_file, documents)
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
