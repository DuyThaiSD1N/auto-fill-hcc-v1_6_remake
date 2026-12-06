"""Đính kèm KHÔNG TÁCH cho 4 dòng thành phần hồ sơ trên cổng iGate Khánh Hòa (tách thửa hoặc hợp thửa đất, 1.012784) —
cài đặt tách tắt.

Bảng 4 dòng (mat-checkbox + radio "Loại bản" + "Chọn tệp tin", engine FE `attp-row`), dòng "Chọn/Bỏ chọn tất cả" ở trên,
KHÔNG có nút "Thêm giấy tờ". Thứ tự dòng trên cổng KHÁC số (n) in trong tên giấy. Ánh xạ theo ảnh ánh xạ của người dùng
(hồ sơ mẫu Lê Văn Bình, 3 tệp / 5 trang, không tách):

  dòng 1: "(5) Bản vẽ tách thửa đất, hợp thửa đất lập theo Mẫu số 22 …"            -> ban_ve, giay_phep_do_dac (1 Bản sao)
  dòng 2: "(1) Đơn đề nghị tách thửa đất, hợp thửa đất theo Mẫu số 21 …"          -> don (1 Bản chính) + identity /
          authorization / giấy chưa nhận diện (form không có dòng riêng, không có "Thêm giấy tờ" → đính chung dòng Đơn)
  dòng 3: "(4) Các văn bản của cơ quan có thẩm quyền … (nếu có)"                  -> van_ban_cqctq (1 Bản sao); hồ sơ
          không có thì để trống, không tick (Bản vẽ chỉ DẪN CHIẾU quyết định quy hoạch không tính)
  dòng 4: "(3) Giấy chứng nhận đã cấp hoặc bản sao Giấy chứng nhận đã cấp …"      -> gcn (1 Bản sao)

Cổng tick sẵn dòng 1–2, dòng 4 phải tick thêm: mọi mục khai ``untickUnplannedRows`` để FE bỏ tick hết rồi chỉ tick dòng có
tệp (như các thủ tục đất đai Khánh Hòa cùng cổng). KHÔNG TÁCH: mỗi file đính NGUYÊN KHỐI vào MỖI dòng của các loại giấy nó
chứa, mỗi dòng một lần; file gộp nhiều giấy giữ TÊN GỐC. Hồ sơ mẫu: ban_ve.pdf → dòng 1, don.pdf → dòng 2,
gcn.pdf → dòng 4.
"""

import time
from typing import Any

from app.config import settings
from app.pipelines._shared import fold as _fold
from app.pipelines._shared.documents import representative_excerpt
from app.pipelines.dang_ky_dat_dai_lan_dau_khanh_hoa.attach.planner import (
    _LLM_TEXT_MAX_CHARS,
    _dedupe_names,
    _ocr_for_classify,
    _other_name,
    _titles_from,
)
from app.process.schemas import FileItem
from app.services.llm import client

from .prompt import SYSTEM_PROMPT, build_user_prompt

_OCR_TYPES = {"image/jpeg", "image/png", "image/jpg", "application/pdf"}
_OTHER = "other"
_BAN_VE_ROW = 1
_DON_ROW = 2
_VAN_BAN_ROW = 3
_GCN_ROW = 4

# STT -> (đoạn chữ cột "Tên giấy tờ" — FE thử dòng theo STT trước rồi mới dò tên —, loại bản mặc định của cổng).
_ROWS: dict[int, tuple[str, str]] = {
    _BAN_VE_ROW: ("Bản vẽ tách thửa đất, hợp thửa đất lập theo Mẫu số 22", "Bản sao"),
    _DON_ROW: ("Đơn đề nghị tách thửa đất, hợp thửa đất theo Mẫu số 21", "Bản chính"),
    _VAN_BAN_ROW: ("Các văn bản của cơ quan có thẩm quyền có thể hiện nội dung tách thửa đất, hợp thửa đất", "Bản sao"),
    _GCN_ROW: ("Giấy chứng nhận đã cấp hoặc bản sao Giấy chứng nhận đã cấp", "Bản sao"),
}

# Loại giấy -> (dòng nhận, tên tài liệu khi đính).
_ROUTES: dict[str, tuple[int, str]] = {
    "ban_ve": (_BAN_VE_ROW, "Bản vẽ tách thửa đất, hợp thửa đất"),
    "giay_phep_do_dac": (_BAN_VE_ROW, "Giấy phép hoạt động đo đạc và bản đồ"),
    "don": (_DON_ROW, "Đơn đề nghị tách thửa đất, hợp thửa đất"),
    "identity": (_DON_ROW, "Căn cước công dân"),
    "authorization": (_DON_ROW, "Văn bản ủy quyền"),
    "van_ban_cqctq": (_VAN_BAN_ROW, "Văn bản cơ quan thẩm quyền về tách, hợp thửa"),
    "gcn": (_GCN_ROW, "Giấy chứng nhận quyền sử dụng đất đã cấp"),
}
_ALLOWED = set(_ROUTES) | {_OTHER}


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


def row_of(doc_type: str) -> int:
    """Giấy không rõ loại vào dòng Đơn để cán bộ soát (cổng không có "Thêm giấy tờ")."""
    return _ROUTES[doc_type][0] if doc_type in _ROUTES else _DON_ROW


def attachment(file_index: int, file_name: str, row: int, name: str, doc_type: str) -> dict:
    component, loai_ban = _ROWS[row]
    return {
        "fileIndex": file_index,
        "fileName": file_name,
        "documentName": name,
        "componentName": component,
        "componentIndex": row,
        "loaiBan": loai_ban,
        "target": "attp-row",
        # FE bỏ tick mọi dòng không có tệp (cổng tick sẵn dòng 1–2), chỉ dòng có tệp được tick.
        "untickUnplannedRows": True,
        "needsAddComponent": False,
        "detectedType": doc_type,
    }


def whole_file_items(file_index: int, file_name: str, types: list[str],
                     title: str = "") -> tuple[list[dict], list[str]]:
    """Nguyên tệp vào MỖI dòng của các loại giấy trong tệp; tệp gộp nhiều giấy giữ TÊN GỐC, giấy lạ mang tiêu đề
    LLM đọc trên giấy."""
    known = [doc_type for doc_type in types if doc_type != _OTHER] or [_OTHER]
    rows: dict[int, str] = {}
    for doc_type in known:
        rows.setdefault(row_of(doc_type), doc_type)
    bundled = len(known) > 1
    items = [attachment(file_index, file_name, row,
                        file_name if bundled else _other_name(file_name, title) if doc_type == _OTHER else _ROUTES[doc_type][1], doc_type)
             for row, doc_type in rows.items()]
    warnings = []
    if known == [_OTHER]:
        warnings.append(f"Chưa nhận diện chắc loại giấy tờ cho '{file_name}' — tạm đính vào dòng {_DON_ROW} (Đơn đề nghị "
                        "tách thửa đất, hợp thửa đất); cán bộ kiểm tra lại.")
    elif bundled and len(rows) > 1:
        listed = ", ".join(map(str, sorted(rows)))
        warnings.append(f"'{file_name}' gộp nhiều giấy tờ — đính nguyên file vào dòng {listed}. Bật 'Có tách hồ sơ khi "
                        "đính kèm' để mỗi dòng chỉ nhận đúng trang của giấy đó.")
    return items, warnings


def missing_warnings(found: set[str]) -> list[str]:
    out = []
    if "ban_ve" not in found:
        out.append(f"Không thấy Bản vẽ tách thửa đất, hợp thửa đất (dòng {_BAN_VE_ROW}) — cán bộ bổ sung trước khi nộp.")
    if "don" not in found:
        out.append(f"Không thấy Đơn đề nghị tách thửa đất, hợp thửa đất Mẫu số 21 (dòng {_DON_ROW}) — cán bộ bổ sung trước "
                   "khi nộp.")
    if "gcn" not in found:
        out.append(f"Không thấy Giấy chứng nhận đã cấp (dòng {_GCN_ROW}) — cán bộ bổ sung trước khi nộp.")
    return out


def build_plan_items(
    files: list[dict],
    ocr_results: list[dict] | None = None,
    llm_types: dict[int, list[str] | str] | None = None,
    titles: dict[int, str] | None = None,
) -> tuple[list[dict], list[str], list[dict]]:
    del ocr_results  # LLM-first: không suy luận rule từ OCR text ở đây.
    titles = titles or {}
    types_by_file = {index: doc_types(raw) for index, raw in (llm_types or {}).items() if raw}
    attachments: list[dict] = []
    warnings: list[str] = []
    classified: list[dict] = []
    for index, file in enumerate(files):
        file_name = str(file.get("name") or f"file-{index + 1}")
        types = types_by_file.get(index, [])
        items, notes = whole_file_items(index, file_name, types, titles.get(index, ""))
        attachments.extend(items)
        warnings.extend(notes)
        classified.append({"fileName": file_name, "docTypes": types,
                           "source": "llm" if index in types_by_file else "unknown",
                           "places": [item["componentIndex"] for item in items]})
    if files:
        warnings.extend(missing_warnings({doc_type for types in types_by_file.values() for doc_type in types}))
    attachments.sort(key=lambda item: (item["componentIndex"], item["fileIndex"]))
    _dedupe_names(attachments)
    return attachments, warnings, classified


async def _classify_with_llm(documents: list[dict[str, Any]], titles: dict[int, str] | None = None) -> dict[int, list[str]]:
    if not documents:
        return {}
    messages = [{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": build_user_prompt(documents)}]
    raw = await client.chat(messages, max_tokens=900, enable_thinking=settings.agent_reasoning)
    parsed = client.extract_json_block(raw)
    _titles_from(parsed, titles)
    result: dict[int, list[str]] = {}
    for item in parsed.get("documents", []) or []:
        try:
            result[int(item.get("index"))] = doc_types(item.get("docTypes", item.get("docType")))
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

    attachments, warnings, classified = build_plan_items(raw_files, ocr_results, llm_types, titles)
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
