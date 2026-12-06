"""Lập kế hoạch đính kèm "Đăng ký tài sản gắn liền với đất - nghĩa vụ tài chính - Miền núi, hải đảo" (QN).

⚠ Form KHÔNG có dòng thành phần hồ sơ sẵn → MỌI file đều target "new" (needsAddComponent) qua nút
"Thêm thành phần hồ sơ". Phân loại LLM-first (KHÔNG rule) chỉ để đặt TÊN thành phần cho đúng; loại không
nhận ra → đặt tên theo tiêu đề giấy (không có thì theo tên tệp). Engine FE wallet-modal (React/Radix).
"""

import asyncio
import re
import time
from typing import Any

from app.config import settings
from app.pipelines._shared import fold as _fold
from app.pipelines._shared import sanitize_wallet_document_label as _wallet_label
from app.process.schemas import FileItem
from app.services.llm import client

from .prompt import SYSTEM_PROMPT, build_user_prompt


_NAME_MAX = 45
_EXT_RE = re.compile(r"\.(pdf|jpe?g|png|heic|webp|tiff?|docx?)$", re.I)


def _wallet_name(text: str, suffix: str = "") -> str:
    """Ô "Tên tài liệu" của ví giấy tờ Quảng Ninh chỉ nhận chữ/số/"_"/"-" → qua ``_wallet_label``; giữ ≤45 ký tự kể cả
    hậu tố trùng, cắt ở ranh giới từ để không đứt giữa chữ."""
    name = _wallet_label(text, "")
    limit = _NAME_MAX - len(suffix)
    if len(name) > limit:
        cut = name[:limit]
        name = (cut.rsplit("_", 1)[0] if "_" in cut else cut).rstrip("_-")
    return name + suffix


def _clean_title(title: Any) -> str:
    return _EXT_RE.sub("", str(title or "").strip()).strip()


def _other_name(file_name: str, title: Any) -> str:
    """Giấy ngoài danh mục: tên theo tiêu đề LLM đọc trên giấy; không có thì tên tệp bỏ đuôi."""
    return (_wallet_name(_clean_title(title)) or _wallet_name(_EXT_RE.sub("", file_name))
            or _wallet_name("Giấy tờ kèm theo"))


def _dedupe_names(items: list[dict]) -> None:
    """Trùng tên trong cùng thành phần hồ sơ → hậu tố _2, _3 để cán bộ phân biệt các tệp."""
    seen: dict[tuple, int] = {}
    for item in items:
        key = (item.get("componentName"), item.get("documentName"))
        seen[key] = seen.get(key, 0) + 1
        if seen[key] > 1:
            item["documentName"] = _wallet_name(str(item["documentName"]), f"_{seen[key]}")


def _new_component_name(file_name: str, title: Any) -> str:
    """Thành phần hồ sơ MỚI cho giấy ngoài danh mục: theo tiêu đề LLM đọc trên giấy (≤45 ký tự, cắt ở ranh giới từ,
    bỏ ngoặc / "/" / dấu chấm); không có tiêu đề thì theo tên file."""
    clean = re.sub(r"\s+", " ", re.sub(r"[()\[\]{}/.]", " ", _clean_title(title))).strip()
    if len(clean) > _NAME_MAX:
        clean = clean[:_NAME_MAX + 1].rsplit(" ", 1)[0][:_NAME_MAX]
    return clean or _derive_component_name(file_name)

_OCR_TYPES = {"image/jpeg", "image/png", "image/jpg", "application/pdf"}
_LOAI_BAN = "Bản chính"
_OTHER = "other"

# docType (LLM) → TÊN thành phần hồ sơ (dùng đặt tên khi thêm thành phần mới).
_DISPLAY: dict[str, str] = {
    "don_dang_ky": "Đơn đăng ký biến động đất đai",
    "gcn_da_cap": "Bản gốc Giấy chứng nhận đã cấp",
    "giay_phep_xay_dung": "Giấy phép xây dựng",
    "ho_so_thiet_ke": "Hồ sơ thiết kế xây dựng nhà ở, công trình",
    "so_do_do_dac": "Sơ đồ, phiếu đo đạc tài sản gắn liền với đất",
    "giay_to_so_huu": "Giấy tờ chứng minh sở hữu tài sản trên đất",
    "to_khai_01_lptb": "Tờ khai lệ phí trước bạ Mẫu số 01",
    "to_khai_04_sddpnn": "Tờ khai thuế đất phi nông nghiệp Mẫu số 04",
    "to_khai_03_bds_tncn": "Tờ khai thuế thu nhập cá nhân Mẫu số 03",
}
_ALLOWED = set(_DISPLAY) | {_OTHER}


def _derive_component_name(file_name: str) -> str:
    """Tên thành phần cho giấy tờ LLM không nhận ra — theo tên file (bỏ đuôi, gạch dưới→cách)."""
    stem = re.sub(r"\.[A-Za-z0-9]{1,5}$", "", str(file_name or "")).strip()
    stem = re.sub(r"[_]+", " ", stem)
    stem = re.sub(r"\s+", " ", stem).strip()
    return stem or "Tài liệu kèm theo"


def _normalize(value: str) -> str:
    """Chuẩn hóa chuỗi docType LLM trả về → mã canonical (chuẩn hóa OUTPUT của LLM, không phải rule)."""
    f = _fold(value)
    if "01/lptb" in f or "le phi truoc ba" in f:
        return "to_khai_01_lptb"
    if "04/tk-sddpnn" in f or "phi nong nghiep" in f:
        return "to_khai_04_sddpnn"
    if "03/bds-tncn" in f or "thu nhap ca nhan" in f:
        return "to_khai_03_bds_tncn"
    if "giay phep xay dung" in f:
        return "giay_phep_xay_dung"
    if "thiet ke" in f:
        return "ho_so_thiet_ke"
    if "so do" in f or "do dac" in f or "ban ve hien trang" in f:
        return "so_do_do_dac"
    if "don" in f and ("dang ky" in f or "bien dong" in f):
        return "don_dang_ky"
    if "so huu" in f:
        return "giay_to_so_huu"
    if "giay chung nhan" in f or "gcn" in f:
        return "gcn_da_cap"
    return value if value in _ALLOWED else _OTHER


async def _classify_one(document: dict[str, Any]) -> tuple[int, str, str]:
    index = int(document.get("index"))
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": build_user_prompt([{"index": index, "text": str(document.get("text") or "")[:12000]}])},
    ]
    raw = await client.chat(messages, max_tokens=120, enable_thinking=settings.agent_reasoning)
    parsed = client.extract_json_block(raw)
    returned = [item for item in parsed.get("documents", []) or [] if isinstance(item, dict)]
    # Lấy đúng mục của tệp này theo index (LLM có thể trả kèm mục khác); không có thì mục đầu.
    first = next((item for item in returned if str(item.get("index")) == str(index)), returned[0] if returned else {})
    return index, _normalize(str(first.get("docType") or first.get("type") or "")), str(first.get("tenGiay") or "")


async def _classify_with_llm(
    documents: list[dict[str, Any]], errors: list[str] | None = None, titles: dict[int, str] | None = None
) -> dict[int, str]:
    if not documents:
        return {}
    outcomes = await asyncio.gather(*(_classify_one(d) for d in documents), return_exceptions=True)
    result: dict[int, str] = {}
    for document, outcome in zip(documents, outcomes, strict=True):
        if isinstance(outcome, BaseException):
            if errors is not None:
                errors.append(f"attachment_agent file {document.get('index')}: {outcome}")
            continue
        result[outcome[0]] = outcome[1]
        if titles is not None:
            titles[outcome[0]] = outcome[2]
    return result


def build_plan_items(
    files: list[dict],
    ocr_results: list[dict],
    llm_types: dict[int, str] | None = None,
    llm_titles: dict[int, str] | None = None,
) -> tuple[list[dict], list[str], list[dict]]:
    _ = ocr_results
    llm_types = llm_types or {}
    llm_titles = llm_titles or {}
    attachments: list[dict] = []
    warnings: list[str] = []
    classified: list[dict] = []

    for index, file in enumerate(files):
        file_name = str(file.get("name") or f"file-{index + 1}")
        # LLM-PRIMARY: LLM đặt tên loại; KHÔNG có dòng sẵn → LUÔN thêm thành phần MỚI.
        doc_type = llm_types.get(index, "")
        if doc_type in _DISPLAY:
            name, document_name = _DISPLAY[doc_type], _wallet_name(_DISPLAY[doc_type])
        else:
            # Giấy lạ: tên theo tiêu đề giấy LLM đọc được (không có thì theo tên tệp).
            name = _new_component_name(file_name, llm_titles.get(index))
            document_name = _other_name(file_name, llm_titles.get(index))
        attachments.append({
            "fileIndex": index,
            "fileName": file_name,
            "documentName": document_name,
            "loaiBan": _LOAI_BAN,
            "detectedType": doc_type if doc_type in _DISPLAY else _OTHER,
            "componentName": name,
            "target": "new",
            "needsAddComponent": True,
        })
        classified.append({
            "fileName": file_name,
            "docType": doc_type if doc_type in _DISPLAY else _OTHER,
            "source": "llm",
            "target": "new",
        })

    _dedupe_names(attachments)
    return attachments, warnings, classified


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    _ = options
    raw_files = [{"name": f.name, "type": f.type, "dataUrl": f.dataUrl} for f in files]
    ocr_files = [f for f in raw_files if f.get("type") in _OCR_TYPES]
    errors: list[str] = []

    from app.services import ocr

    started = time.monotonic()
    ocr_results = await ocr.ocr_per_file(ocr_files) if ocr_files else []
    ocr_ms = int((time.monotonic() - started) * 1000)
    for item in ocr_results:
        if item.get("error"):
            errors.append(f"OCR {item.get('name')}: {item['error']}")

    by_name = {item.get("name"): item for item in ocr_results}
    llm_docs = [
        {"index": index, "text": str(by_name.get(f.get("name"), {}).get("text") or "")}
        for index, f in enumerate(raw_files)
        if str(by_name.get(f.get("name"), {}).get("text") or "").strip()
    ]
    started = time.monotonic()
    llm_types: dict[int, str] = {}
    llm_titles: dict[int, str] = {}
    if llm_docs:
        try:
            llm_types = await _classify_with_llm(llm_docs, errors, llm_titles)
        except Exception as exc:  # noqa: BLE001
            errors.append(f"attachment_agent: {exc}")
    llm_ms = int((time.monotonic() - started) * 1000)

    attachments, warnings, classified = build_plan_items(raw_files, ocr_results, llm_types, llm_titles)
    errors.extend(warnings)
    return {
        "attachments": attachments,
        "extracted": {
            "documents": [f["name"] for f in raw_files],
            "ocrDocuments": [item.get("name") for item in ocr_results if item.get("text")],
            "llmDocuments": [raw_files[d["index"]]["name"] for d in llm_docs],
            "classified": classified,
        },
        "stats": {"ocr_latency_ms": ocr_ms, "llm_latency_ms": llm_ms, "total_latency_ms": ocr_ms + llm_ms},
        "errors": errors,
    }
