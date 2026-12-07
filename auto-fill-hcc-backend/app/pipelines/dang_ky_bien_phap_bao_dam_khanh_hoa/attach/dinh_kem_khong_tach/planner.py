"""Đính kèm KHÔNG TÁCH cho 20 dòng thành phần hồ sơ trên cổng iGate Khánh Hòa (1.011441) — cài đặt tách tắt.

Bảng 20 dòng (mat-checkbox + "Loại bản" + "Chọn tệp tin", engine FE `attp-row`; cổng KHÔNG tick sẵn dòng nào; dòng 17–20
có radio 1 Bản chính / 1 Bản sao, mặc định Bản chính). Ánh xạ thành phần hồ sơ (hai ảnh ánh xạ của người dùng):

  dòng 1 : Giấy chứng nhận (bản gốc), trừ trường hợp khoản 2 Điều 35 (khoản 3 Điều 27)   -> gcn
  dòng 14: Phiếu yêu cầu theo Mẫu số 01a (khoản 1 Điều 27)                              -> phieu_yeu_cau
  dòng 15: Hợp đồng bảo đảm hoặc hợp đồng bảo đảm có công chứng (khoản 2 Điều 27)       -> hop_dong_the_chap
           (kèm lời chứng) + bien_ban_dinh_gia (biên bản lập "kèm theo Hợp đồng thế chấp", cổng không có dòng riêng)
  dòng 17: chi nhánh / phòng giao dịch của pháp nhân là tổ chức tín dụng                -> van_ban_phap_nhan
  dòng 18: bên bảo đảm hoặc bên nhận bảo đảm gồm nhiều người — đủ chữ ký các bên          -> phieu_yeu_cau khi Phiếu có
           từ hai bên bảo đảm / bên nhận bảo đảm trở lên (LLM trả nhieuNguoi)
  dòng 19: thực hiện thông qua người đại diện                                          -> authorization
  Dòng 2–13, 16, 20 (dự án đầu tư, tài sản hình thành trong tương lai, công trình xây dựng, miễn phí…) không áp dụng → không
  khai. Cổng KHÔNG có nút "Thêm giấy tờ" (ánh xạ: "Lấy giấy tờ từ kho" không dùng) → CCCD và giấy không rõ loại đính chung
  dòng 14 (Phiếu yêu cầu).

KHÔNG TÁCH: mỗi file đính NGUYÊN KHỐI vào MỖI dòng của các loại giấy nó chứa, mỗi dòng một lần (ảnh ánh xạ: file 20 trang
gộp Phiếu ×2 + hợp đồng + lời chứng + biên bản định giá + Giấy chứng nhận → dòng 1, 14, 15, 18). File gộp giữ TÊN GỐC. Loại
bản giữ mặc định của cổng (dòng 1, 14, 15, 18 đều "1 Bản chính").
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
_PHIEU = "phieu_yeu_cau"
_PHIEU_ROW = 14
_NHIEU_NGUOI_ROW = 18

# STT -> đoạn chữ cột "Tên giấy tờ" (FE thử dòng theo STT trước; dòng 1, 4, 5, 7, 12 cùng mở đầu "Giấy chứng nhận" nên tên
# dòng 1 giữ cụm "trừ trường hợp quy định tại khoản 2 Điều 35").
_ROWS: dict[int, str] = {
    1: "Giấy chứng nhận (bản gốc), trừ trường hợp quy định tại khoản 2 Điều 35",
    14: "Phiếu yêu cầu theo Mẫu số 01a",
    15: "Hợp đồng bảo đảm hoặc hợp đồng bảo đảm có công chứng",
    17: "Trường hợp chi nhánh của pháp nhân",
    18: "Trường hợp bên bảo đảm hoặc bên nhận bảo đảm gồm nhiều người",
    19: "Trường hợp thực hiện thông qua người đại diện",
}

# Loại giấy -> (các dòng nhận, tên tài liệu khi đính).
_ROUTES: dict[str, tuple[tuple[int, ...], str]] = {
    "gcn": ((1,), "Giấy chứng nhận quyền sử dụng đất"),
    _PHIEU: ((_PHIEU_ROW,), "Phiếu yêu cầu đăng ký biện pháp bảo đảm"),
    "hop_dong_the_chap": ((15,), "Hợp đồng thế chấp quyền sử dụng đất"),
    "bien_ban_dinh_gia": ((15,), "Biên bản xác định giá trị tài sản bảo đảm"),
    "van_ban_phap_nhan": ((17,), "Văn bản giao nhiệm vụ của pháp nhân"),
    "authorization": ((19,), "Văn bản về việc đại diện, ủy quyền"),
    "identity": ((_PHIEU_ROW,), "Căn cước công dân"),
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


def targets(doc_type: str, many_parties: bool = False) -> tuple[int, ...]:
    rows = _ROUTES[doc_type][0] if doc_type in _ROUTES else (_PHIEU_ROW,)
    return rows + (_NHIEU_NGUOI_ROW,) if doc_type == _PHIEU and many_parties else rows


def attachment(file_index: int, file_name: str, row: int, name: str, doc_type: str) -> dict:
    return {
        "fileIndex": file_index,
        "fileName": file_name,
        "documentName": name,
        "componentName": _ROWS[row],
        "componentIndex": row,
        "target": "attp-row",
        "needsAddComponent": False,
        "detectedType": doc_type,
    }


def whole_file_items(file_index: int, file_name: str, types: list[str],
                     many_parties: bool = False, title: str = "") -> tuple[list[dict], list[str]]:
    """Nguyên tệp vào MỖI dòng của các loại giấy trong tệp; tệp gộp nhiều giấy giữ TÊN GỐC, giấy lạ mang tiêu đề
    LLM đọc trên giấy."""
    known = [doc_type for doc_type in types if doc_type != _OTHER] or [_OTHER]
    rows: dict[int, str] = {}
    for doc_type in known:
        for row in targets(doc_type, many_parties):
            rows.setdefault(row, doc_type)
    bundled = len(known) > 1
    items = [attachment(file_index, file_name, row,
                        file_name if bundled else _other_name(file_name, title) if doc_type == _OTHER else _ROUTES[doc_type][1], doc_type)
             for row, doc_type in rows.items()]
    warnings = []
    if known == [_OTHER]:
        warnings.append(f"Chưa nhận diện chắc loại giấy tờ cho '{file_name}' — tạm đính vào dòng {_PHIEU_ROW} (Phiếu "
                        "yêu cầu); cán bộ kiểm tra lại.")
    elif bundled:
        listed = ", ".join(map(str, sorted(rows)))
        warnings.append(f"'{file_name}' gộp nhiều giấy tờ — đính nguyên file vào dòng {listed}. Bật 'Có tách hồ sơ khi "
                        "đính kèm' để mỗi dòng chỉ nhận đúng trang của giấy đó.")
    return items, warnings


def missing_warnings(found: set[str]) -> list[str]:
    out = []
    if _PHIEU not in found:
        out.append(f"Không thấy Phiếu yêu cầu đăng ký Mẫu số 01a (dòng {_PHIEU_ROW}) — cán bộ bổ sung trước khi nộp.")
    if "hop_dong_the_chap" not in found:
        out.append("Không thấy hợp đồng thế chấp / hợp đồng bảo đảm (dòng 15) — cán bộ kiểm tra.")
    if "gcn" not in found:
        out.append("Không thấy Giấy chứng nhận quyền sử dụng đất (bản gốc, dòng 1) — cán bộ kiểm tra.")
    return out


def build_plan_items(
    files: list[dict],
    ocr_results: list[dict] | None = None,
    llm_types: dict[int, list[str] | str] | None = None,
    many_parties: set[int] | None = None,
    titles: dict[int, str] | None = None,
) -> tuple[list[dict], list[str], list[dict]]:
    """``many_parties``: chỉ số file có Phiếu yêu cầu mà bên bảo đảm / bên nhận bảo đảm từ hai người trở lên (→ dòng 18)."""
    del ocr_results  # LLM-first: không suy luận rule từ OCR text ở đây.
    many_parties = many_parties or set()
    titles = titles or {}
    types_by_file = {index: doc_types(raw) for index, raw in (llm_types or {}).items() if raw}
    attachments: list[dict] = []
    warnings: list[str] = []
    classified: list[dict] = []
    for index, file in enumerate(files):
        file_name = str(file.get("name") or f"file-{index + 1}")
        types = types_by_file.get(index, [])
        items, notes = whole_file_items(index, file_name, types, index in many_parties, titles.get(index, ""))
        attachments.extend(items)
        warnings.extend(notes)
        classified.append({"fileName": file_name, "docTypes": types, "manyParties": index in many_parties,
                           "source": "llm" if index in types_by_file else "unknown",
                           "places": [item["componentIndex"] for item in items]})
    if files:
        warnings.extend(missing_warnings({doc_type for types in types_by_file.values() for doc_type in types}))
    attachments.sort(key=lambda item: (item["componentIndex"], item["fileIndex"]))
    _dedupe_names(attachments)
    return attachments, warnings, classified


async def _classify_with_llm(documents: list[dict[str, Any]], titles: dict[int, str] | None = None) -> tuple[dict[int, list[str]], set[int]]:
    if not documents:
        return {}, set()
    messages = [{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": build_user_prompt(documents)}]
    raw = await client.chat(messages, max_tokens=900, enable_thinking=settings.agent_reasoning)
    parsed = client.extract_json_block(raw)
    _titles_from(parsed, titles)
    result: dict[int, list[str]] = {}
    many: set[int] = set()
    for item in parsed.get("documents", []) or []:
        try:
            index = int(item.get("index"))
            result[index] = doc_types(item.get("docTypes", item.get("docType")))
        except (TypeError, ValueError, AttributeError):
            continue
        if item.get("nhieuNguoi") is True:
            many.add(index)
    return result, many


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
    many_parties: set[int] = set()
    titles: dict[int, str] = {}
    if llm_documents:
        try:
            llm_types, many_parties = await _classify_with_llm(llm_documents, titles)
        except Exception as exc:  # noqa: BLE001
            errors.append(f"attachment_agent: {exc}")
    llm_ms = int((time.monotonic() - started) * 1000)

    attachments, warnings, classified = build_plan_items(raw_files, ocr_results, llm_types, many_parties, titles)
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
