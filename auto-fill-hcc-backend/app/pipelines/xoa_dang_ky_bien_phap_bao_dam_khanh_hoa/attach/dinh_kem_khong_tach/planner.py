"""Đính kèm KHÔNG TÁCH cho 13 dòng thành phần hồ sơ trên cổng iGate Khánh Hòa (1.011443) — cài đặt tách tắt.

Bảng 13 dòng (mat-checkbox + "Loại bản" + "Chọn tệp tin", engine FE `attp-row`). Cổng TICK SẴN dòng 4–7 và chưa tick dòng
1–3 → mỗi mục đính khai ``untickUnplannedRows``: FE bỏ tick mọi dòng không có tệp, chỉ tick dòng có tệp. Ánh xạ (ảnh ánh xạ
của người dùng, hồ sơ mẫu):

  dòng 1 : văn bản bên nhận bảo đảm đồng ý xóa / xác nhận bảo đảm đã chấm dứt (chỉ khi Phiếu không có chữ ký, con dấu bên
           nhận bảo đảm)                                                       -> van_ban_dong_y_xoa
  dòng 2 : Giấy chứng nhận (bản gốc) — kèm trang bổ sung, một tệp               -> gcn
  dòng 3 : Phiếu yêu cầu theo Mẫu số 03a (khoản 1 Điều 33)                      -> phieu_yeu_cau
  dòng 4 : hợp đồng / văn bản chuyển giao hợp pháp tài sản bảo đảm             -> hop_dong_chuyen_giao
  dòng 5 : hợp đồng mua bán tài sản đấu giá / văn bản kết quả thi hành án      -> van_ban_dau_gia_thi_hanh_an
  dòng 7 : văn bản xác nhận giải thể pháp nhân                                 -> van_ban_giai_the
  dòng 8 : thực hiện thông qua người đại diện                                  -> authorization
  dòng 9 : bên bảo đảm / bên nhận bảo đảm gồm nhiều người                       -> phieu_yeu_cau khi LLM trả nhieuNguoi
  dòng 12: chi nhánh / phòng giao dịch của pháp nhân là tổ chức tín dụng        -> van_ban_phap_nhan
  dòng 13: bản án, quyết định có hiệu lực của Tòa án (điểm m khoản 1 Điều 20)   -> ban_an
  Dòng 6 (bên nhận bảo đảm là tổ chức kinh tế không phải tổ chức tín dụng), 10 (nhiều biện pháp bảo đảm), 11 (miễn phí)
  không tự đính. Cổng không có nút "Thêm giấy tờ" → CCCD và giấy không rõ loại đính chung dòng 3 (Phiếu yêu cầu).

KHÔNG TÁCH: mỗi file đính NGUYÊN KHỐI vào MỖI dòng của các loại giấy nó chứa, mỗi dòng một lần (ánh xạ: GCN.pdf 3
trang gồm GCN + trang bổ sung → dòng 2; PYC.pdf → dòng 3). File gộp giữ TÊN GỐC. Loại bản giữ mặc định của cổng.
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
_PHIEU_ROW = 3
_NHIEU_NGUOI_ROW = 9

# STT -> đoạn chữ cột "Tên giấy tờ" (FE thử dòng theo STT trước rồi mới dò tên).
_ROWS: dict[int, str] = {
    1: "Văn bản có nội dung thể hiện việc bên nhận bảo đảm đồng ý xóa đăng ký",
    2: "Giấy chứng nhận (bản gốc) trong trường hợp tài sản bảo đảm có Giấy chứng nhận",
    3: "Phiếu yêu cầu theo Mẫu số 03a",
    4: "Hợp đồng hoặc văn bản khác đã có hiệu lực pháp luật chứng minh việc chuyển giao hợp pháp tài sản bảo đảm",
    5: "Hợp đồng mua bán tài sản đấu giá",
    7: "Văn bản xác nhận của cơ quan có thẩm quyền về việc giải thể pháp nhân",
    8: "Trường hợp thực hiện thông qua người đại diện",
    9: "Trường hợp bên bảo đảm hoặc bên nhận bảo đảm gồm nhiều người",
    12: "Trường hợp chi nhánh của pháp nhân",
    13: "Trường hợp xóa đăng ký quy định tại điểm m khoản 1 Điều 20",
}

# Loại giấy -> (các dòng nhận, tên tài liệu khi đính).
_ROUTES: dict[str, tuple[tuple[int, ...], str]] = {
    "van_ban_dong_y_xoa": ((1,), "Văn bản đồng ý xóa đăng ký của bên nhận"),
    "gcn": ((2,), "Giấy chứng nhận quyền sử dụng đất"),
    _PHIEU: ((_PHIEU_ROW,), "Phiếu yêu cầu xóa đăng ký biện pháp bảo đảm"),
    "hop_dong_chuyen_giao": ((4,), "Văn bản chuyển giao hợp pháp tài sản bảo đảm"),
    "van_ban_dau_gia_thi_hanh_an": ((5,), "Hợp đồng mua tài sản đấu giá, thi hành án"),
    "van_ban_giai_the": ((7,), "Văn bản xác nhận giải thể pháp nhân"),
    "authorization": ((8,), "Văn bản về việc đại diện, ủy quyền"),
    "van_ban_phap_nhan": ((12,), "Văn bản giao nhiệm vụ của pháp nhân"),
    "ban_an": ((13,), "Bản án, quyết định của Tòa án"),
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
        # Cổng tick sẵn dòng 4–7 → FE bỏ tick mọi dòng không có tệp, chỉ dòng có tệp được tick.
        "untickUnplannedRows": True,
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
        out.append(f"Không thấy Phiếu yêu cầu xóa đăng ký Mẫu số 03a (dòng {_PHIEU_ROW}) — cán bộ bổ sung trước khi nộp.")
    if "gcn" not in found:
        out.append("Không thấy Giấy chứng nhận quyền sử dụng đất (bản gốc, dòng 2) — cán bộ kiểm tra.")
    return out


def build_plan_items(
    files: list[dict],
    ocr_results: list[dict] | None = None,
    llm_types: dict[int, list[str] | str] | None = None,
    many_parties: set[int] | None = None,
    titles: dict[int, str] | None = None,
) -> tuple[list[dict], list[str], list[dict]]:
    """``many_parties``: chỉ số file có Phiếu yêu cầu mà bên bảo đảm / bên nhận bảo đảm từ hai người trở lên (→ dòng 9)."""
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
