"""Đính kèm đăng ký khai sinh kết hợp đăng ký nhận cha, mẹ, con — chế độ TÁCH giấy tờ theo cài đặt của extension.

Một tệp hay gộp nhiều giấy (tờ khai + bản án ly hôn + kết quả ADN + giấy chứng sinh + CCCD...). LLM đọc cả hồ sơ theo
TRANG trong MỘT lượt, chia thành từng giấy và phân loại; mỗi giấy coi như một tệp riêng rồi xếp dòng bằng ĐÚNG luật
của chế độ không tách (`build_plan_items`: STT3 giấy chứng sinh, STT4 văn bản xác nhận quan hệ cha / mẹ / con, STT5
văn bản cam đoan, còn lại thêm dòng mới, gộp hai mặt CCCD cùng người). Kết quả trỏ về tệp gốc kèm `sourceSegments` để
extension cắt đúng trang; giấy chiếm trọn một tệp thì đính nguyên tệp. Không sót trang: trang LLM không nhắc tới gộp
vào giấy liền trước của cùng tệp; trang LLM nói là trang trắng chỉ bỏ khi OCR cũng không có chữ cái nào (còn chữ thì
nhập vào giấy liền kề). OCR / LLM lỗi → quay về chế độ không tách.
"""

import re
import time
from pathlib import Path

from app.config import settings
from app.pipelines.khai_sinh_ket_hop_nhan_cmc.attach.planner import (
    _normalize_llm_type,
    build_plan_items,
    plan_without_split,
)
from app.process.schemas import FileItem
from app.services import ocr
from app.services.llm import client
from app.pipelines._shared.documents import dedupe_identical_files, page_head_tail

from .prompt import SYSTEM_PROMPT, build_user_prompt

_OCR_TYPES = {"image/jpeg", "image/png", "image/jpg", "application/pdf"}
# Mốc trang do dịch vụ OCR chèn ("───── Trang i/N ─────", app/services/ocr_tiengnoi.py). Bắt buộc có gạch trang trí:
# giấy in sẵn dòng chân trang "Trang 1/1" — nhận nó làm mốc là chia đôi một trang, mọi trang sau lệch số.
_PAGE_RE = re.compile(r"(?m)^\s*[─-]{3,}\s*Trang\s+(\d+)\s*/\s*(\d+)\s*[─-]{3,}\s*$")
_BLANK = "blank_page"


def _pages(text: str) -> list[str]:
    """Text OCR → text từng trang theo mốc "Trang i/N"; không có mốc (ảnh) → một trang."""
    marks = list(_PAGE_RE.finditer(text))
    if not marks:
        return [text.strip()]
    return [text[m.end():(marks[k + 1].start() if k + 1 < len(marks) else len(text))].strip()
            for k, m in enumerate(marks)]


@dedupe_identical_files
async def _segment_all(pages_by_file: dict[int, list[str]]) -> list[dict]:
    payload = [{"fileIndex": i, "pages": [{"page": n + 1, "text": page_head_tail(t)} for n, t in enumerate(pages)]}
               for i, pages in pages_by_file.items()]
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": build_user_prompt(payload)},
    ]
    max_tokens = max(1200, min(4000, sum(len(p) for p in pages_by_file.values()) * 180))
    raw = await client.chat(messages, max_tokens=max_tokens, enable_thinking=settings.agent_reasoning)
    documents = client.extract_json_block(raw).get("documents", []) or []
    return [d for d in documents if isinstance(d, dict)]


# Loại giấy đi vào DÒNG CỐ ĐỊNH của bảng (giấy chứng sinh, xác nhận quan hệ, cam đoan, thỏa thuận quốc tịch, hộ chiếu
# người nước ngoài).
_FIXED_ROW_TYPES = {"birth_proof", "relationship_proof", "witness_commitment", "nationality_agreement",
                    "foreign_passport"}


def _merge_fixed_rows(documents: list[dict]) -> list[dict]:
    """Các đoạn LIỀN NHAU (bỏ qua trang trắng) cùng một loại giấy của dòng cố định trong cùng tệp → một giấy: LLM hay cắt
    phiếu ADN thành nhiều đoạn ở trang mã vạch / biểu đồ điện di, mà đằng nào cũng vào chung một dòng. Chỉ gộp trang,
    không đổi loại LLM đã chọn."""
    def first_page(doc: dict) -> int:
        try:
            return min(int(p) for p in doc.get("pages") or [0])
        except (TypeError, ValueError):
            return 0

    ordered = sorted(documents, key=lambda d: (str(d.get("fileIndex")), first_page(d)))
    out: list[dict] = []
    last_real: dict[str, dict] = {}
    for doc in ordered:
        doc_type = str(doc.get("docType") or "").strip()
        file_key = str(doc.get("fileIndex"))
        if doc_type == _BLANK:
            out.append(doc)
            continue
        prev = last_real.get(file_key)
        if prev is not None and doc_type in _FIXED_ROW_TYPES and str(prev.get("docType") or "").strip() == doc_type:
            prev["pages"] = [*(prev.get("pages") or []), *(doc.get("pages") or [])]
            continue
        doc = dict(doc)
        out.append(doc)
        last_real[file_key] = doc
    return out


def _segments(pages_by_file: dict[int, list[str]], documents: list[dict]) -> list[dict]:
    """Giấy LLM chia → đoạn trang (0-based) theo tệp; trang không ai nhận gộp vào giấy liền trước, không sót trang."""
    taken: dict[int, set[int]] = {i: set() for i in pages_by_file}
    segments: list[dict] = []
    near_blank: set[tuple[int, int]] = set()
    for doc in documents:
        try:
            file_index = int(doc.get("fileIndex"))
        except (TypeError, ValueError):
            continue
        if file_index not in pages_by_file:
            continue
        count = len(pages_by_file[file_index])
        pages = []
        for page in doc.get("pages") or []:
            try:
                index = int(page) - 1
            except (TypeError, ValueError):
                continue
            if 0 <= index < count and index not in taken[file_index] and index not in pages:
                pages.append(index)
        if str(doc.get("docType") or "").strip() == _BLANK:
            # Trang LLM gọi là trắng mà OCR vẫn có chữ cái (vd trang chú thích của mẫu tờ khai, dấu, chữ ký) thì KHÔNG
            # bỏ: để trống cho bước dưới gộp vào giấy liền kề — thà đính thừa một trang còn hơn mất trang.
            lettered = {i for i in pages if re.search(r"[^\W\d_]", pages_by_file[file_index][i])}
            near_blank |= {(file_index, i) for i in lettered}
            taken[file_index].update(set(pages) - lettered)
            continue
        if not pages:
            continue
        taken[file_index].update(pages)
        segments.append({"fileIndex": file_index, "pages": sorted(pages), "doc": doc})
    for file_index, pages in pages_by_file.items():
        for index in range(len(pages)):
            if index in taken[file_index]:
                continue
            before = [s for s in segments if s["fileIndex"] == file_index and min(s["pages"]) < index]
            after = [s for s in segments if s["fileIndex"] == file_index and min(s["pages"]) > index]
            if before:
                max(before, key=lambda s: max(s["pages"]))["pages"].append(index)
            elif after and (file_index, index) in near_blank:
                min(after, key=lambda s: min(s["pages"]))["pages"].append(index)
            else:
                segments.append({"fileIndex": file_index, "pages": [index], "doc": {}})
    for segment in segments:
        segment["pages"].sort()
    return sorted(segments, key=lambda s: (s["fileIndex"], s["pages"][0]))


def _parts(raw_files: list[dict], pages_by_file: dict[int, list[str]], documents: list[dict]) -> list[dict]:
    """Mỗi giấy → một "tệp ảo" (text + trang cần cắt). Tệp không có OCR giữ nguyên làm một phần."""
    parts = _segments(pages_by_file, documents)
    covered = {p["fileIndex"] for p in parts}
    parts += [{"fileIndex": i, "pages": None, "doc": {}} for i in range(len(raw_files)) if i not in covered]
    parts.sort(key=lambda p: (p["fileIndex"], (p["pages"] or [0])[0]))
    for part in parts:
        pages = pages_by_file.get(part["fileIndex"]) or []
        name = str(raw_files[part["fileIndex"]].get("name") or f"file-{part['fileIndex'] + 1}")
        if part["pages"] is None or len(part["pages"]) == len(pages):
            part.update(text="\n".join(pages), pageIndexes=None, name=name)
            continue
        first, last = part["pages"][0] + 1, part["pages"][-1] + 1
        path = Path(name)
        # Tên tệp ảo phải khác nhau (build_plan_items tra OCR theo tên) và vẫn đọc được khi phải làm tên giấy.
        part.update(text="\n".join(pages[i] for i in part["pages"]), pageIndexes=part["pages"],
                    name=f"{path.stem} trang {first}-{last}{path.suffix}")
    return parts


def _to_sources(attachments: list[dict], parts: list[dict], raw_files: list[dict]) -> list[dict]:
    """Mục đính kèm của tệp ảo → tệp gốc: giấy cắt trang mang `sourceSegments`; nhiều tệp nguyên (hai mặt CCCD ở
    hai tệp) giữ `sourceFileIndexes` như chế độ không tách."""
    out: list[dict] = []
    for item in attachments:
        sources = [{"fileIndex": parts[v]["fileIndex"], "pageIndexes": parts[v]["pageIndexes"]}
                   for v in item.get("sourceFileIndexes") or [item["fileIndex"]]]
        first = sources[0]["fileIndex"]
        mapped = {k: v for k, v in item.items() if k != "sourceFileIndexes"}
        mapped.update(fileIndex=first, fileName=str(raw_files[first].get("name") or f"file-{first + 1}"))
        if any(s["pageIndexes"] is not None for s in sources):
            mapped["sourceSegments"] = sources
        elif len(sources) > 1:
            mapped["sourceFileIndexes"] = [s["fileIndex"] for s in sources]
        out.append(mapped)
    return out


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    raw_files = [{"name": f.name, "type": f.type, "dataUrl": f.dataUrl} for f in files]
    errors: list[str] = []
    pairs = [(i, f) for i, f in enumerate(raw_files) if f.get("type") in _OCR_TYPES]
    started = time.monotonic()
    ocr_results = await ocr.ocr_per_file([f for _, f in pairs]) if pairs else []
    ocr_ms = int((time.monotonic() - started) * 1000)
    pages_by_file: dict[int, list[str]] = {}
    for (index, file), result in zip(pairs, ocr_results):
        if result.get("error"):
            errors.append(f"OCR {file.get('name')}: {result['error']}")
        if str(result.get("text") or "").strip():
            pages_by_file[index] = _pages(str(result["text"]))
    if not pages_by_file:
        return await plan_without_split(files, options, session)

    started = time.monotonic()
    try:
        documents = await _segment_all(pages_by_file)
    except Exception as exc:  # noqa: BLE001 — chia giấy hỏng thì đính nguyên tệp như chế độ không tách
        result = await plan_without_split(files, options, session)
        result["errors"] = [f"attachment_agent (tách): {exc}", *result.get("errors", [])]
        return result
    llm_ms = int((time.monotonic() - started) * 1000)

    parts = _parts(raw_files, pages_by_file, _merge_fixed_rows(documents))
    virtual_files = [{"name": p["name"], "type": raw_files[p["fileIndex"]]["type"]} for p in parts]
    virtual_ocr = [{"name": p["name"], "text": p["text"]} for p in parts]
    # Giấy LLM không phân loại (trang lạc, tệp không OCR) để trống → build_plan_items dùng luật dự phòng.
    llm_types = {
        v: {"type": _normalize_llm_type(str(p["doc"].get("docType") or "")),
            "documentName": str(p["doc"].get("documentName") or "").strip(),
            "matThe": str(p["doc"].get("matThe") or "").strip().lower(),
            "chuThe": str(p["doc"].get("chuThe") or "").strip()}
        for v, p in enumerate(parts) if p["doc"]
    }
    # build_plan_items đã gộp hai mặt CCCD cùng người (merge_identity_attachments) trên các tệp ảo.
    attachments, classified = build_plan_items(virtual_files, virtual_ocr, llm_types)

    return {
        "attachments": _to_sources(attachments, parts, raw_files),
        "extracted": {
            "documents": [f["name"] for f in raw_files],
            "attachmentMode": "split_documents",
            "classified": [
                {**c, "pages": [i + 1 for i in p["pageIndexes"]] if p["pageIndexes"] is not None else "cả tệp"}
                for c, p in zip(classified, parts)
            ],
            "sessionId": (session or {}).get("request_id"),
        },
        "stats": {"ocr_latency_ms": ocr_ms, "llm_latency_ms": llm_ms, "total_latency_ms": ocr_ms + llm_ms},
        "errors": errors,
    }
