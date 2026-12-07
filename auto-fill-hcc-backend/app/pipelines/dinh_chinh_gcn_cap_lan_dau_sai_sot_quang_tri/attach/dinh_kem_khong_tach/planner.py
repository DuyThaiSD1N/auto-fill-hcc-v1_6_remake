"""Đính kèm KHÔNG TÁCH cho 4 dòng thành phần hồ sơ trên cổng iGate Quảng Trị (1.012796) — cài đặt tách tắt.

Bảng 4 dòng (mat-checkbox + radio "1 Bản chính / 1 Bản sao" + "Chọn tệp tin", engine FE `attp-row`; cổng tick sẵn cả 4
dòng nên FE bỏ tick hết rồi chỉ tick lại dòng có tệp). Ánh xạ thành phần hồ sơ (ảnh ánh xạ của người dùng):

  dòng 1: Đơn đăng ký biến động … theo Mẫu số 18            -> don_bien_dong (Đơn Mẫu 14/18), Bản chính
  dòng 2: Bản gốc Giấy chứng nhận đã cấp                    -> gcn (ảnh chụp bản gốc, bản sao chứng thực), Bản chính
  dòng 3: Văn bản về việc ủy quyền … thông qua người đại diện -> authorization (+ lời chứng), Bản chính
  dòng 4: Giấy tờ chứng minh sai sót thông tin …             -> chung_minh_sai_sot, identity, giấy lạ; "1 Bản sao"

KHÔNG TÁCH: mỗi file đính NGUYÊN KHỐI vào mỗi dòng của các loại giấy nó chứa (ảnh ánh xạ: Scan_0001.pdf 20 trang gộp cả
bộ → đính chung cả 4 dòng; hai ảnh chụp bản gốc Giấy chứng nhận → dòng 2). File gộp nhiều giấy giữ TÊN GỐC.
"""

import re
import time
from typing import Any

from app.config import settings
from app.pipelines._shared import fold as _fold
from app.pipelines._shared.documents import representative_excerpt
from app.pipelines.dang_ky_dat_dai_lan_dau_khanh_hoa.attach.planner import _LLM_TEXT_MAX_CHARS, _ocr_for_classify
from app.process.schemas import FileItem
from app.services.llm import client

from .prompt import SYSTEM_PROMPT, build_user_prompt

_OCR_TYPES = {"image/jpeg", "image/png", "image/jpg", "application/pdf"}
_OTHER = "other"
_SAI_SOT_ROW = 4

_ROWS: dict[int, str] = {
    1: "Đơn đăng ký biến động đất đai, tài sản gắn liền với đất theo Mẫu số 18",
    2: "Bản gốc Giấy chứng nhận đã cấp",
    3: "Văn bản về việc ủy quyền theo quy định của pháp luật về dân sự",
    4: "Giấy tờ chứng minh sai sót thông tin của người được cấp Giấy chứng nhận",
}

# Loại giấy -> (dòng, loại bản, tên tài liệu khi đính). Loại vắng (giấy lạ) → dòng giấy tờ chứng minh sai sót.
_ROUTES: dict[str, tuple[int, str, str]] = {
    "don_bien_dong": (1, "Bản chính", "Đơn đăng ký biến động đất đai"),
    "gcn": (2, "Bản chính", "Giấy chứng nhận quyền sử dụng đất đã cấp"),
    "authorization": (3, "Bản chính", "Giấy ủy quyền"),
    "chung_minh_sai_sot": (_SAI_SOT_ROW, "Bản sao", "Giấy tờ chứng minh sai sót thông tin"),
    "identity": (_SAI_SOT_ROW, "Bản sao", "Căn cước công dân"),
}
_ALLOWED = set(_ROUTES) | {_OTHER}


_TITLE_MAX = 45
_EXT_RE = re.compile(r"\.(pdf|jpe?g|png|heic|webp|tiff?|docx?|xlsx?)$", re.IGNORECASE)
_NAME_BAD_RE = re.compile(r"[()\[\]{}/\\.]")


def _clip_title(raw: Any) -> str:
    """Tên tài liệu ≤45 ký tự, cắt ở ranh giới từ (cổng cắt / từ chối tên dài); bỏ đuôi tệp; ngoặc, "/" và dấu chấm
    (cổng hiểu nhầm là đuôi tệp) thay bằng khoảng trắng."""
    text = " ".join(_NAME_BAD_RE.sub(" ", _EXT_RE.sub("", str(raw or "").strip())).split()).strip(" ,;:-")
    if len(text) > _TITLE_MAX:
        text = text[:_TITLE_MAX + 1].rsplit(" ", 1)[0][:_TITLE_MAX].rstrip(" ,;:-")
    return text


def _other_name(file_name: str, title: Any) -> str:
    """Giấy lạ: tiêu đề LLM đọc trên giấy → tên tệp bỏ đuôi → tên chung."""
    return _clip_title(title) or _clip_title(file_name) or "Giấy tờ kèm theo"


def _name_others(attachments: list[dict], titles: dict[int, str]) -> None:
    """Giấy lạ (loại other) mang tiêu đề LLM đọc trên giấy; tên khác làm sạch ≤45 ký tự, tệp gộp nhiều giấy giữ tên
    gốc; tên trùng trong cùng dòng đánh số " 2", " 3" — FE dựng tên tệp từ documentName, hai tệp cùng tên trong một
    dòng bị bộ chống trùng của cổng bỏ."""
    for item in attachments:
        file_name = str(item.get("fileName") or "")
        current = str(item.get("documentName") or "")
        if item.get("detectedType") == _OTHER:
            title = titles.get(item.get("fileIndex")) or ("" if current == file_name else current)
            item["documentName"] = _other_name(file_name, title)
        elif current != file_name:
            item["documentName"] = _clip_title(current) or current
    seen: dict[tuple, int] = {}
    for item in attachments:
        key = (item.get("componentIndex") or item.get("componentName"), item["documentName"])
        seen[key] = seen.get(key, 0) + 1
        if seen[key] > 1:
            suffix = f" {seen[key]}"
            base = item["documentName"]
            if len(base) + len(suffix) > _TITLE_MAX:
                base = base[:_TITLE_MAX - len(suffix) + 1].rsplit(" ", 1)[0][:_TITLE_MAX - len(suffix)].rstrip(" ,;:-")
            item["documentName"] = base + suffix



def normalize_doc_type(value: Any) -> str:
    folded = _fold(str(value or ""))
    return next((doc_type for doc_type in _ALLOWED if folded == _fold(doc_type)), _OTHER)


def doc_types(raw: Any) -> list[str]:
    out: list[str] = []
    for value in raw if isinstance(raw, list) else [raw]:
        doc_type = normalize_doc_type(value)
        if doc_type not in out:
            out.append(doc_type)
    return out


def route(doc_type: str) -> tuple[int, str, str]:
    return _ROUTES.get(doc_type, (_SAI_SOT_ROW, "Bản sao", ""))


def attachment(file_index: int, file_name: str, doc_type: str, name: str) -> dict:
    row, loai_ban, _ = route(doc_type)
    return {
        "fileIndex": file_index,
        "fileName": file_name,
        "documentName": name,
        "componentName": _ROWS[row],
        "componentIndex": row,
        "loaiBan": loai_ban,
        "target": "attp-row",
        # Cổng tick sẵn cả 4 dòng → FE bỏ tick hết trước khi đính, chỉ dòng có tệp được tick lại.
        "untickUnplannedRows": True,
        "needsAddComponent": False,
        "detectedType": doc_type,
    }


def whole_file_items(file_index: int, file_name: str, types: list[str]) -> tuple[list[dict], list[str]]:
    """Nguyên tệp vào MỖI dòng của các loại giấy trong tệp (mỗi dòng một lần); tệp gộp nhiều giấy giữ TÊN GỐC."""
    known = [doc_type for doc_type in types if doc_type != _OTHER] or [_OTHER]
    by_row: dict[int, str] = {}
    for doc_type in known:
        by_row.setdefault(route(doc_type)[0], doc_type)
    bundled = len(known) > 1
    items = [attachment(file_index, file_name, doc_type,
                        file_name if bundled or doc_type == _OTHER else route(doc_type)[2])
             for _, doc_type in sorted(by_row.items())]
    warnings = []
    if known == [_OTHER]:
        warnings.append(f"Chưa nhận diện chắc loại giấy tờ cho '{file_name}' — tạm đính vào dòng {_SAI_SOT_ROW} (giấy tờ "
                        "chứng minh sai sót); cán bộ kiểm tra lại.")
    elif len(by_row) > 1:
        warnings.append(f"'{file_name}' gộp nhiều giấy tờ — đính nguyên file vào dòng "
                        f"{', '.join(str(row) for row in sorted(by_row))}. Bật 'Có tách hồ sơ khi đính kèm' để mỗi dòng "
                        "chỉ nhận đúng trang của giấy đó.")
    return items, warnings


def missing_warnings(found: set[str]) -> list[str]:
    out = []
    if "don_bien_dong" not in found:
        out.append("Không thấy Đơn đăng ký biến động (dòng 1) trong giấy tờ tải lên — cán bộ bổ sung trước khi nộp.")
    if "gcn" not in found:
        out.append("Không thấy Giấy chứng nhận đã cấp (dòng 2) — hồ sơ đính chính phải có bản gốc Giấy chứng nhận.")
    return out


def build_plan_items(
    files: list[dict],
    ocr_results: list[dict] | None = None,
    llm_types: dict[int, list[str] | str] | None = None,
    titles: dict[int, str] | None = None,
) -> tuple[list[dict], list[str], list[dict]]:
    del ocr_results  # LLM-first: không suy luận rule từ OCR text ở đây.
    types_by_file = {index: doc_types(raw) for index, raw in (llm_types or {}).items() if raw}
    attachments: list[dict] = []
    warnings: list[str] = []
    classified: list[dict] = []
    for index, file in enumerate(files):
        file_name = str(file.get("name") or f"file-{index + 1}")
        types = types_by_file.get(index, [])
        items, notes = whole_file_items(index, file_name, types)
        attachments.extend(items)
        warnings.extend(notes)
        classified.append({"fileName": file_name, "docTypes": types,
                           "source": "llm" if index in types_by_file else "unknown",
                           "rows": [item["componentIndex"] for item in items]})
    if files:
        warnings.extend(missing_warnings({doc_type for types in types_by_file.values() for doc_type in types}))
    attachments.sort(key=lambda item: item["componentIndex"])
    _name_others(attachments, titles or {})
    return attachments, warnings, classified


async def _classify_with_llm(documents: list[dict[str, Any]], titles: dict[int, str] | None = None) -> dict[int, list[str]]:
    if not documents:
        return {}
    messages = [{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": build_user_prompt(documents)}]
    raw = await client.chat(messages, max_tokens=900, enable_thinking=settings.agent_reasoning)
    parsed = client.extract_json_block(raw)
    result: dict[int, list[str]] = {}
    for item in parsed.get("documents", []) or []:
        try:
            result[int(item.get("index"))] = doc_types(item.get("docTypes", item.get("docType")))
            if titles is not None:
                titles[int(item.get("index"))] = str(item.get("tenGiay") or "")
        except (TypeError, ValueError, AttributeError):
            continue
    return result


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    del options
    raw_files = [{"name": item.name, "type": item.type, "dataUrl": item.dataUrl} for item in files]
    ocr_files = [item for item in raw_files if item.get("type") in _OCR_TYPES]
    errors: list[str] = []

    started = time.monotonic()
    ocr_results = await _ocr_for_classify(ocr_files) if ocr_files else []
    ocr_ms = int((time.monotonic() - started) * 1000)
    for item in ocr_results:
        if item.get("error"):
            errors.append(f"OCR {item.get('name')}: {item['error']}")

    by_name = {item.get("name"): item for item in ocr_results}
    llm_documents = [
        {"index": index, "text": representative_excerpt(str(by_name[file.get("name")].get("text")),
                                                        _LLM_TEXT_MAX_CHARS)}
        for index, file in enumerate(raw_files)
        if str(by_name.get(file.get("name"), {}).get("text") or "").strip()
    ]
    started = time.monotonic()
    llm_types: dict[int, list[str]] = {}
    titles: dict[int, str] = {}
    if llm_documents:
        try:
            llm_types = await _classify_with_llm(llm_documents, titles)
        except Exception as exc:  # noqa: BLE001
            errors.append(f"attachment_agent: {exc}")
    llm_ms = int((time.monotonic() - started) * 1000)

    attachments, warnings, classified = build_plan_items(raw_files, ocr_results, llm_types, titles=titles)
    errors.extend(warnings)
    return {
        "attachments": attachments,
        "extracted": {
            "documents": [item["name"] for item in raw_files],
            "ocrDocuments": [item.get("name") for item in ocr_results if item.get("text")],
            "llmDocuments": [raw_files[item["index"]]["name"] for item in llm_documents],
            "classified": classified,
            "sessionId": (session or {}).get("request_id"),
        },
        "stats": {"ocr_latency_ms": ocr_ms, "llm_latency_ms": llm_ms, "total_latency_ms": ocr_ms + llm_ms},
        "errors": errors,
    }
