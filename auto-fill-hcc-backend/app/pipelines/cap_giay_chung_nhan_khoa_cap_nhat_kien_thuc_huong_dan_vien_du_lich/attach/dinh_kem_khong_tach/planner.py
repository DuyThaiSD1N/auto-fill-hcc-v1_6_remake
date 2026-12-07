"""Đính kèm [Bộ VHTTDL] Thủ tục cấp GCN khóa cập nhật kiến thức cho hướng dẫn viên du lịch (1.004605, QT-123).

Cổng `dichvucong.bvhttdl.gov.vn` — form và bảng thành phần hồ sơ CHUNG trang `/nop-ho-so`. Bảng chỉ có MỘT dòng, một
`<app-upload-flie-multi>` (input file multiple) → engine FE `fixed-slot`, dò ô THEO CHỮ của dòng (sectionHeader +
slotKeywords) như các thủ tục liz khác:

  0 : (1) Đăng ký tham dự khóa cập nhật kiến thức cho hướng dẫn viên du lịch (Mẫu số 06 Phụ lục II ban hành kèm
          theo Thông tư 04/2024/TT-BVHTTDL)                                       — Bản chính 1, Bản sao 0

Đơn đính NGUYÊN FILE, không tách trang. CCCD, thẻ HDV và tệp chưa nhận ra loại → vẫn vào dòng (1) (trang không có ô
giấy tờ khác, tệp người dân đưa không được bỏ sót) kèm cảnh báo để cán bộ đối chiếu.
"""

import asyncio
import re
import time
import unicodedata
from typing import Any

from app.config import settings
from app.process.schemas import FileItem
from app.services.llm import client
from app.services.pdf_utils import trim_files_for_classify

from .prompt import SYSTEM_PROMPT, build_user_prompt

_OCR_TYPES = {"image/jpeg", "image/png", "image/jpg", "application/pdf"}
# Phân loại chỉ cần trang đầu; bản scan nhiều trang OCR đủ là dễ quá timeout 100s của extension.
_CLASSIFY_MAX_PAGES = 2

_T_DON = "don_dang_ky"
_T_CCCD = "cccd"
_T_THE = "the_hdv"
_T_OTHER = "other"

_SLOT_DON = 0
_SLOT_TEXT = (
    "(1) Đăng ký tham dự khóa cập nhật kiến thức cho hướng dẫn viên du lịch (Mẫu số 06 Phụ lục II Thông tư "
    "04/2024/TT-BVHTTDL)"
)
_DISPLAY_DON = "Đăng ký tham dự khóa cập nhật kiến thức"
# Cổng cắt / từ chối tên tệp từ 50 ký tự tính cả ".pdf"; ngoặc, "/" và dấu chấm làm hỏng tên tệp.
_TITLE_MAX = 45
_GIAY_TO_KEM = "Giấy tờ kèm theo"
_EXT_RE = re.compile(r"\.(pdf|jpe?g|png|heic|docx?|tiff?)$", re.I)

# Engine khoanh các dòng dưới tiêu đề bảng rồi khớp cụm chữ riêng của dòng (đã fold dấu).
_BANG_HEADER = "Thành phần hồ sơ"
_SLOT_KEYWORDS = ["khoa cap nhat kien thuc", "mau so 06"]
_SLOT_KEY = "khoa_cap_nhat_hdv_row_0"

# Giấy kèm không thuộc thành phần hồ sơ nhưng vẫn đính dòng (1) để không bỏ sót tệp: loại → tên tài liệu.
_DISPLAY_KEM = {
    _T_CCCD: "Căn cước công dân",
    _T_THE: "Thẻ hướng dẫn viên du lịch",
}
_ALLOWED = {_T_DON, _T_OTHER, *_DISPLAY_KEM}

# Đơn còn dòng chú thích của bản mẫu → chưa phải bản đã sửa, đã ký.
_BAN_MAU_RE = re.compile(r"ban mau tham khao|thong tin dien mau")


def _fold(value: Any) -> str:
    text = unicodedata.normalize("NFD", str(value or ""))
    text = "".join(ch for ch in text if unicodedata.category(ch) != "Mn")
    return re.sub(r"\s+", " ", text.replace("Đ", "D").replace("đ", "d")).strip().lower()


def _canon(value: Any) -> str:
    return re.sub(r"[_\-\s]+", "_", _fold(value)).strip("_")


def _normalize_doc_type(value: Any) -> str:
    canon = _canon(value)
    return next((t for t in _ALLOWED if canon == _canon(t)), _T_OTHER)


async def _classify_one(document: dict[str, Any]) -> tuple[int, str, str]:
    index = int(document["index"])
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": build_user_prompt(
            [{"index": index, "text": str(document.get("text") or "")[:14000]}]
        )},
    ]
    raw = await client.chat(messages, max_tokens=260, enable_thinking=settings.agent_reasoning)
    parsed = client.extract_json_block(raw)
    first = next(iter(parsed.get("documents", []) or []), {})
    doc_type = _normalize_doc_type(first.get("docType") or first.get("type"))
    title = str(first.get("tenGiay") or "").strip() if doc_type == _T_OTHER else ""
    return index, doc_type, title


async def _classify_with_llm(
    documents: list[dict[str, Any]], errors: list[str], titles: dict[int, str] | None = None,
) -> dict[int, str]:
    outcomes = await asyncio.gather(*(_classify_one(d) for d in documents), return_exceptions=True)
    result: dict[int, str] = {}
    for document, outcome in zip(documents, outcomes, strict=True):
        if isinstance(outcome, BaseException):
            errors.append(f"attachment_agent file {document.get('index')}: {outcome}")
            continue
        index, doc_type, title = outcome
        result[index] = doc_type
        if titles is not None and title:
            titles[index] = title
    return result


def _clip_title(value: Any) -> str:
    """Tiêu đề LLM đọc trên giấy → tên tài liệu: bỏ đuôi tệp, ngoặc, "/", dấu chấm; cắt ở ranh giới chữ ≤45."""
    text = _EXT_RE.sub("", str(value or "").strip())
    text = re.sub(r"[()\[\]{}.]", " ", text).replace("/", "-")
    text = re.sub(r"\s+", " ", text).strip(" -,;:")
    if len(text) > _TITLE_MAX:
        text = text[:_TITLE_MAX + 1].rsplit(" ", 1)[0][:_TITLE_MAX].rstrip(" -,;:")
    return text


def _other_name(file_name: str, title: Any = "") -> str:
    return _clip_title(title) or _clip_title(_EXT_RE.sub("", file_name)) or _GIAY_TO_KEM


def _numbered(name: str, n: int) -> str:
    """Tên trùng thứ n trong cùng dòng: cắt phần gốc ở ranh giới chữ để cả hậu tố vẫn ≤45."""
    suffix = f" {n}"
    base = name
    if len(base) + len(suffix) > _TITLE_MAX:
        base = base[:_TITLE_MAX - len(suffix) + 1].rsplit(" ", 1)[0][:_TITLE_MAX - len(suffix)].rstrip(" -,;:")
    return base + suffix


def _dedupe_names(items: list[dict]) -> None:
    """Hai tệp cùng dòng cùng tên → engine FE coi là trùng tài liệu; đánh số " 2", " 3"."""
    seen: dict[tuple[int, str], int] = {}
    for item in items:
        key = (item["slotIndex"], item["documentName"])
        seen[key] = seen.get(key, 0) + 1
        if seen[key] > 1:
            item["documentName"] = _numbered(item["documentName"], seen[key])


def build_plan_items(
    files: list[dict], llm_types: dict[int, str] | None = None, texts: dict[int, str] | None = None,
    llm_titles: dict[int, str] | None = None,
) -> tuple[list[dict], list[str], list[dict]]:
    """`llm_types[index]` = docType; `texts[index]` = OCR (chỉ để nhận dòng chú thích bản mẫu trên đơn);
    `llm_titles[index]` = tiêu đề LLM đọc trên giấy lạ — làm tên tài liệu thay tên tệp."""
    llm_types = llm_types or {}
    llm_titles = llm_titles or {}
    texts = texts or {}
    attachments: list[dict] = []
    classified: list[dict] = []
    la: list[str] = []
    ban_mau: list[str] = []
    so_don = 0

    for index, file in enumerate(files):
        file_name = str(file.get("name") or f"file-{index + 1}")
        doc_type = llm_types.get(index, _T_OTHER)
        if doc_type not in _ALLOWED:
            doc_type = _T_OTHER
        source = "llm" if index in llm_types else "default"

        if doc_type == _T_DON:
            so_don += 1
            if _BAN_MAU_RE.search(_fold(texts.get(index))):
                ban_mau.append(file_name)
        elif doc_type == _T_OTHER:
            la.append(file_name)
        attachments.append({
            "fileIndex": index,
            "fileName": file_name,
            "documentName": (_DISPLAY_DON if doc_type == _T_DON else _DISPLAY_KEM.get(doc_type)
                             or _other_name(file_name, llm_titles.get(index))),
            "componentName": _SLOT_TEXT,
            "loaiBan": "Bản chính",
            "target": "fixed-slot",
            "needsAddComponent": False,
            # Mọi tệp chung một dòng → chung slotKey để engine gom vào một lần gán input `multiple`.
            "slotKey": _SLOT_KEY,
            "slotIndex": _SLOT_DON,
            "slotName": _SLOT_TEXT,
            "sectionHeader": _BANG_HEADER,
            "slotKeywords": _SLOT_KEYWORDS,
            "detectedType": doc_type,
        })
        classified.append({"fileName": file_name, "docType": doc_type, "source": source, "slotIndex": _SLOT_DON})

    _dedupe_names(attachments)
    warnings: list[str] = []
    if la:
        warnings.append(
            "Chưa nhận ra loại giấy tờ, đã đưa vào dòng (1) Đăng ký tham dự khóa (trang chỉ có một dòng thành phần): "
            f"{', '.join(la)} — cán bộ đối chiếu lại, bỏ tệp nếu nơi tiếp nhận không yêu cầu."
        )
    if not so_don:
        warnings.append(
            "Chưa thấy ĐƠN ĐĂNG KÝ tham dự khóa cập nhật kiến thức (Mẫu số 06) — thành phần bắt buộc, cán bộ bổ sung "
            "trước khi nộp."
        )
    elif so_don > 1:
        warnings.append(
            f"Có {so_don} tệp Đơn đăng ký (Mẫu số 06) cùng vào dòng (1) — thành phần chỉ cần 01 bản chính, cán bộ bỏ "
            "bản thừa."
        )
    if ban_mau:
        warnings.append(
            f"Đơn {', '.join(ban_mau)} còn dòng \"BẢN MẪU THAM KHẢO – THÔNG TIN ĐIỀN MẪU\" — đây là bản mẫu, cán bộ "
            "thay bằng đơn đã sửa thông tin thật và đã ký trước khi nộp."
        )
    return attachments, warnings, classified


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    del options
    raw_files = [{"name": f.name, "type": f.type, "dataUrl": f.dataUrl} for f in files]
    ocr_pairs = [(index, file) for index, file in enumerate(raw_files) if file.get("type") in _OCR_TYPES]
    errors: list[str] = []

    from app.services import ocr

    started = time.monotonic()
    ocr_input = trim_files_for_classify([file for _, file in ocr_pairs], _CLASSIFY_MAX_PAGES)
    ocr_results = await ocr.ocr_per_file(ocr_input) if ocr_pairs else []
    ocr_ms = int((time.monotonic() - started) * 1000)

    # Kết quả OCR khớp THỨ TỰ đầu vào, không map theo tên (hai tệp có thể trùng tên).
    texts: dict[int, str] = {}
    llm_documents: list[dict[str, Any]] = []
    for (index, _file), result in zip(ocr_pairs, ocr_results):
        text = str(result.get("text") or "")
        if result.get("error"):
            errors.append(f"OCR {result.get('name')}: {result['error']}")
        if text.strip():
            texts[index] = text
            llm_documents.append({"index": index, "text": text})

    started = time.monotonic()
    llm_titles: dict[int, str] = {}
    llm_types = await _classify_with_llm(llm_documents, errors, llm_titles) if llm_documents else {}
    llm_ms = int((time.monotonic() - started) * 1000)

    attachments, warnings, classified = build_plan_items(raw_files, llm_types, texts, llm_titles)
    errors.extend(warnings)
    return {
        "attachments": attachments,
        "extracted": {
            "documents": [f["name"] for f in raw_files],
            "llmDocuments": [raw_files[d["index"]]["name"] for d in llm_documents],
            "classified": classified,
            "sessionId": (session or {}).get("request_id"),
        },
        "stats": {"ocr_latency_ms": ocr_ms, "llm_latency_ms": llm_ms, "total_latency_ms": ocr_ms + llm_ms},
        "errors": errors,
    }
