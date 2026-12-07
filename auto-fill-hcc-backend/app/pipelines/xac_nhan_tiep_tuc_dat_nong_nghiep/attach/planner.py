"""Đính kèm [Lào Cai] 1.115677 — bảng "Thành phần hồ sơ" bước 3 của cổng `dichvucong.laocai.gov.vn`.

Bảng PHẲNG, đúng 2 dòng theo thứ tự DOM; mỗi dòng có checkbox chọn giấy tờ + ô "Số bản" + nút "Chọn
tệp tin" (sau khi tích còn hiện thêm cột "Loại" mặc định "Bản"):

  0. Văn bản đề nghị xác nhận lại thời hạn sử dụng đất theo Mẫu số 39 ban hành kèm theo Quyết định số
     47/2026/QĐ-UBND
  1. Giấy chứng nhận đã cấp...

Bên dưới là khối "Thông tin khác" / "Thành phần hồ sơ khác nếu có" → danh sách "Giấy tờ khác" (3 dòng
mặc định: chọn Loại "Mới", tự gõ tên giấy tờ rồi chọn tệp).

⚑ KHỚP Ô THEO `slotIndex`, KHÔNG theo keyword: bảng phẳng nên engine FE chỉ tra keyword khi slotKey có
mặt trong `FIXED_SLOT_KEYWORDS` của content.js. slotKey ở đây CỐ Ý không nằm trong bảng đó (giống
`giao_thue_dat_lao_cai` và `dk_giay_cn_thua_dat_dien_tich_tang_them`) để FE dùng thẳng thứ tự DOM — vừa
khỏi phải sửa extension, vừa tránh nhầm giữa hai dòng vốn cùng nói về "sử dụng đất".

`tickRow: True` vì cột "#" của mỗi dòng là checkbox chọn giấy tờ — không tích thì cổng không nhận tệp.

MỘT TỆP chỉ đi ĐÚNG MỘT DÒNG: không đính một tệp vào hai dòng (số lượt đính > số tệp làm extension báo
"3/2 file"), cũng KHÔNG cắt trang bằng sourceSegments — cắt sai là mất giấy tờ.

Hệ quả đã biết của quy tắc trên (đúng như ảnh ánh xạ hồ sơ mẫu): file Giấy chứng nhận quét gộp luôn cả
MẢNH TRÍCH ĐO ở trang cuối, nên mảnh trích đo nằm cùng dòng 1 chứ không tách xuống "Giấy tờ khác" —
planner phát cảnh báo để cán bộ tự quyết.

CCCD/giấy tờ nhân thân KHÔNG thuộc thành phần hồ sơ của thủ tục này; hồ sơ mẫu không nộp kèm. Nhưng nếu
người dân có upload thì vẫn đưa xuống "Giấy tờ khác" (kèm cảnh báo) thay vì âm thầm bỏ tệp.

Phân loại THUẦN LLM (không lưới keyword), mỗi file một call để PDF dài/lỗi provider chỉ làm file đó rơi
về "khac". Không rõ loại → dòng "Giấy tờ khác", tuyệt đối không bỏ sót tệp nào.
"""

import asyncio
import re
import time
from typing import Any

from app.config import settings
from app.process.schemas import FileItem
from app.services.llm import client

from .prompt import SYSTEM_PROMPT, build_user_prompt

_OCR_TYPES = {"image/jpeg", "image/png", "image/jpg", "application/pdf"}
# Cổng ghi rõ trên trang: "Dung lượng tối đa là 6 Mb".
_MAX_FILE_BYTES = 6 * 1024 * 1024

_OTHER = "khac"

# 2 dòng cố định của bảng; `slotIndex` là thứ tự DOM 0-based của các ô upload.
_ROWS: dict[int, str] = {
    0: "Văn bản đề nghị xác nhận lại thời hạn sử dụng đất theo Mẫu số 39 ban hành kèm theo Quyết định "
       "số 47/2026/QĐ-UBND",
    1: "Giấy chứng nhận đã cấp",
}

# docType (LLM) → (slotIndex, tên hiển thị của tài liệu).
_ROUTES: dict[str, tuple[int, str]] = {
    "don_mau_39": (0, "Đơn đề nghị xác nhận lại thời hạn sử dụng đất"),
    "gcn": (1, "Giấy chứng nhận quyền sử dụng đất đã cấp"),
}

# docType KHÔNG có dòng riêng trong bảng → xuống "Giấy tờ khác" (tên dòng = documentName).
_OTHER_ROUTES: dict[str, str] = {
    "manh_trich_do": "Mảnh trích đo bản đồ địa chính thửa đất",
    "van_ban_dai_dien": "Văn bản về việc đại diện, giấy ủy quyền",
    "giay_to_nhan_than": "Căn cước công dân và giấy tờ hộ tịch",
    _OTHER: "Tài liệu kèm theo",
}

_ALLOWED = set(_ROUTES) | set(_OTHER_ROUTES)

# documentName thành tên tệp / tên dòng "Giấy tờ khác": cổng cắt / từ chối từ 50 ký tự tính cả ".pdf".
_MAX_NAME = 45
_FALLBACK_NAME = "Giấy tờ kèm theo"

# Cả HAI dòng đều là thành phần hồ sơ BẮT BUỘC của thủ tục — trống thì phải nhắc, không im lặng.
_ROWS_CAN_NHAC = {
    0: "Văn bản đề nghị xác nhận lại thời hạn sử dụng đất (Mẫu số 39)",
    1: "Giấy chứng nhận đã cấp",
}

# Giấy tờ hay bị QUÉT GỘP vào file của dòng chính → nhắc cán bộ tự tách nếu nơi tiếp nhận yêu cầu.
# docType đi ghép → (docType của file chứa nó, mô tả).
_HAY_QUET_GOP: dict[str, tuple[str, str]] = {
    "manh_trich_do": ("gcn", "mảnh trích đo bản đồ địa chính thửa đất"),
}


def _fold(value: Any) -> str:
    import unicodedata

    text = unicodedata.normalize("NFD", str(value or ""))
    text = "".join(ch for ch in text if unicodedata.category(ch) != "Mn")
    text = text.replace("Đ", "D").replace("đ", "d")
    return re.sub(r"\s+", " ", text).strip().lower()


def _canon(value: Any) -> str:
    return re.sub(r"[_\-\s]+", "_", _fold(value)).strip("_")


def _normalize_doc_type(value: Any) -> str:
    canon = _canon(value)
    for doc_type in _ALLOWED:
        if canon == _canon(doc_type):
            return doc_type
    return _OTHER


def _data_url_size(data_url: str) -> int:
    payload = re.sub(r"\s+", "", str(data_url or "").partition(",")[2])
    if not payload:
        return 0
    padding = len(payload) - len(payload.rstrip("="))
    return max(0, (len(payload) * 3) // 4 - padding)


def _clip_name(text: Any, limit: int = _MAX_NAME) -> str:
    """Ngoặc / dấu chấm / "/" làm cổng hiểu nhầm đuôi tệp hoặc thư mục → bỏ; cắt ở ranh giới chữ."""
    value = re.sub(r"\.(pdf|jpe?g|png|docx?)$", "", str(text or "").strip(), flags=re.I).replace("/", "-")
    value = re.sub(r"\s+", " ", re.sub(r"[()\[\]{}.]", " ", value)).strip(" -_,;:")
    if len(value) > limit:
        value = value[:limit + 1].rsplit(" ", 1)[0][:limit]
    return value.strip(" -_,;:")


def _other_display(file_name: str, title: str = "") -> str:
    """Tài liệu chưa rõ loại: tiêu đề LLM đọc trên giấy; LLM không đọc được thì tên tệp bỏ đuôi."""
    name = _clip_name(title)
    if name:
        return name
    stem = re.sub(r"\.[A-Za-z0-9]{1,5}$", "", str(file_name or "")).strip()
    return _clip_name(re.sub(r"_+", " ", stem)) or _FALLBACK_NAME


def _unique_document_name(base: str, used: set[str]) -> str:
    """Hai tệp trùng tên trong một dòng sẽ đè nhau / bị bộ chống trùng bỏ qua → đánh số " 2", " 3"."""
    value = _clip_name(base) or _FALLBACK_NAME
    name, suffix = value, 2
    while _fold(name) in used:
        name = f"{_clip_name(value, _MAX_NAME - len(f' {suffix}'))} {suffix}"
        suffix += 1
    used.add(_fold(name))
    return name


def _llm_entry(raw: Any) -> tuple[str, str]:
    """llm_types nhận cả dạng cũ (chỉ docType) lẫn (docType, tenGiay)."""
    return raw if isinstance(raw, tuple) else (raw or "", "")


async def _classify_one(document: dict[str, Any]) -> tuple[int, str, str]:
    index = int(document.get("index"))
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user",
         "content": build_user_prompt([{"index": index, "text": str(document.get("text") or "")[:12000]}])},
    ]
    raw = await client.chat(messages, max_tokens=200, enable_thinking=settings.agent_reasoning)
    parsed = client.extract_json_block(raw)
    first = next(iter(parsed.get("documents", []) or []), {})
    doc_type = _normalize_doc_type(first.get("docType") or first.get("type"))
    return index, doc_type, str(first.get("tenGiay") or "")


async def _classify_with_llm(
    documents: list[dict[str, Any]],
    errors: list[str] | None = None,
) -> dict[int, tuple[str, str]]:
    if not documents:
        return {}
    outcomes = await asyncio.gather(*(_classify_one(d) for d in documents), return_exceptions=True)
    result: dict[int, tuple[str, str]] = {}
    for document, outcome in zip(documents, outcomes, strict=True):
        if isinstance(outcome, BaseException):
            if errors is not None:
                errors.append(f"attachment_agent file {document.get('index')}: {outcome}")
            continue
        index, doc_type, title = outcome
        result[index] = (doc_type, title)
    return result


def build_plan_items(
    files: list[dict],
    llm_types: dict[int, tuple[str, str] | str] | None = None,
) -> tuple[list[dict], list[str], list[dict]]:
    llm_types = llm_types or {}
    attachments: list[dict] = []
    warnings: list[str] = []
    classified: list[dict] = []
    unknown: list[str] = []
    used_other_names: set[str] = set()
    used_slot_names: dict[int, set[str]] = {}

    for index, file in enumerate(files):
        file_name = str(file.get("name") or f"file-{index + 1}")
        llm_type, llm_title = _llm_entry(llm_types.get(index))
        doc_type = llm_type if llm_type in _ALLOWED else _OTHER
        source = "llm" if llm_type else "default"

        if doc_type in _ROUTES:
            slot_index, document_name = _ROUTES[doc_type]
            document_name = _unique_document_name(document_name, used_slot_names.setdefault(slot_index, set()))
            attachments.append({
                "fileIndex": index,
                "fileName": file_name,
                "documentName": document_name,
                "componentName": _ROWS[slot_index],
                "target": "fixed-slot",
                "needsAddComponent": False,
                # slotKey theo DÒNG (không theo docType) để nhiều tệp cùng dòng được engine GOM vào một
                # lần bơm tệp, thay vì lần sau thấy ô đã dùng rồi báo lỗi.
                "slotKey": f"lc_115677_row_{slot_index}",
                "slotIndex": slot_index,
                "slotName": _ROWS[slot_index],
                "tickRow": True,
                "detectedType": doc_type,
            })
            classified.append({
                "fileName": file_name, "docType": doc_type, "source": source, "slotIndex": slot_index,
            })
            continue

        # Không có dòng riêng → "Giấy tờ khác" (target=new: FE thêm dòng, gõ tên rồi chọn tệp).
        base_name = _other_display(file_name, llm_title) if doc_type == _OTHER else _OTHER_ROUTES[doc_type]
        document_name = _unique_document_name(base_name, used_other_names)
        if doc_type == _OTHER:
            unknown.append(file_name)
        attachments.append({
            "fileIndex": index,
            "fileName": file_name,
            "documentName": document_name,
            "componentName": document_name,
            "target": "new",
            "needsAddComponent": True,
            "detectedType": doc_type,
            # Cổng iGate VNPT: bấm option "Chọn tệp tin" mở hộp thoại file của hệ điều hành → FE chỉ
            # gán thẳng, không có mục "Giấy tờ khác" thì bỏ qua tệp chứ không bấm lung tung.
            "noChooserClick": True,
        })
        classified.append({"fileName": file_name, "docType": doc_type, "source": source, "slotIndex": None})

    if unknown:
        warnings.append(
            "Chưa nhận ra loại giấy tờ, đã tạm đưa xuống \"Giấy tờ khác\" để không bỏ sót — cán bộ kiểm "
            f"tra lại: {', '.join(unknown)}."
        )

    filled_rows = {item["slotIndex"] for item in attachments if item.get("target") == "fixed-slot"}
    thieu = [name for slot, name in sorted(_ROWS_CAN_NHAC.items()) if slot not in filled_rows]
    if thieu:
        warnings.append(
            "Chưa có tệp nào cho dòng: " + "; ".join(thieu) + ". Đây là thành phần hồ sơ bắt buộc của "
            "thủ tục — cán bộ đề nghị người dân bổ sung rồi tích dòng."
        )

    # Giấy tờ quét gộp: không có file RIÊNG loại đó, nhưng có file của dòng chính hay chứa nó.
    have_types = {item.get("detectedType") for item in attachments}
    for doc_type, (host_type, mo_ta) in _HAY_QUET_GOP.items():
        if doc_type not in have_types and host_type in have_types:
            host_row = _ROWS[_ROUTES[host_type][0]]
            warnings.append(
                f"Không thấy tệp riêng cho {mo_ta}. Hồ sơ dạng này thường quét gộp nó vào trang cuối "
                f"file \"{_ROUTES[host_type][1]}\" (dòng \"{host_row[:60]}…\"). Mỗi tệp chỉ được xếp vào "
                "MỘT dòng nên nó đi kèm ở đó; nếu nơi tiếp nhận yêu cầu tách riêng thì cán bộ đề nghị "
                "người dân tách tệp rồi đính bổ sung vào \"Giấy tờ khác\"."
            )

    # Giấy tờ nhân thân không nằm trong thành phần hồ sơ của thủ tục — nói rõ để cán bộ khỏi tưởng lọt.
    if "giay_to_nhan_than" in have_types:
        warnings.append(
            "CCCD/giấy tờ hộ tịch KHÔNG thuộc thành phần hồ sơ của thủ tục này; trợ lý đưa xuống \"Giấy "
            "tờ khác\" để không bỏ sót tệp. Nơi tiếp nhận không yêu cầu thì cán bộ xoá dòng đó đi."
        )

    if not attachments:
        warnings.append("Không có tài liệu nào để đính kèm.")
    return attachments, warnings, classified


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    del options
    errors: list[str] = []
    raw_files = [{"name": f.name, "type": f.type, "dataUrl": f.dataUrl} for f in files]

    valid_files: list[dict] = []
    original_indexes: list[int] = []
    for raw_index, file in enumerate(raw_files):
        size = _data_url_size(file.get("dataUrl", ""))
        if size > _MAX_FILE_BYTES:
            errors.append(
                f"File '{file['name']}' vượt quá 6 MB ({size / 1024 / 1024:.2f} MB) — cổng không nhận, "
                "đã bỏ qua."
            )
        else:
            valid_files.append(file)
            original_indexes.append(raw_index)

    from app.services import ocr

    ocr_files = [f for f in valid_files if f.get("type") in _OCR_TYPES]
    started = time.monotonic()
    ocr_results = await ocr.ocr_per_file(ocr_files) if ocr_files else []
    ocr_ms = int((time.monotonic() - started) * 1000)
    for item in ocr_results:
        if item.get("error"):
            errors.append(f"OCR {item.get('name')}: {item['error']}")

    by_name = {item.get("name"): item for item in ocr_results}
    llm_documents = [
        {"index": index, "text": str(by_name.get(file.get("name"), {}).get("text") or "")}
        for index, file in enumerate(valid_files)
        if str(by_name.get(file.get("name"), {}).get("text") or "").strip()
    ]
    started = time.monotonic()
    llm_types: dict[int, tuple[str, str]] = {}
    if llm_documents:
        try:
            llm_types = await _classify_with_llm(llm_documents, errors)
        except Exception as exc:  # noqa: BLE001
            errors.append(f"attachment_agent: {exc}")
    llm_ms = int((time.monotonic() - started) * 1000)

    attachments, warnings, classified = build_plan_items(valid_files, llm_types)
    # fileIndex do build_plan_items đánh theo valid_files; extension lấy tệp theo vị trí trong danh sách GỐC
    # nên phải đổi lại, không thì tệp đứng sau một tệp quá cỡ bị đính nhầm sang tệp kế bên.
    for item in attachments:
        item["fileIndex"] = original_indexes[item["fileIndex"]]
    errors.extend(warnings)
    return {
        "attachments": attachments,
        "extracted": {
            "documents": [f["name"] for f in raw_files],
            "ocrDocuments": [r.get("name") for r in ocr_results if r.get("text")],
            "llmDocuments": [valid_files[d["index"]]["name"] for d in llm_documents],
            "classified": classified,
            "sessionId": (session or {}).get("request_id"),
        },
        "stats": {"ocr_latency_ms": ocr_ms, "llm_latency_ms": llm_ms, "total_latency_ms": ocr_ms + llm_ms},
        "errors": errors,
    }
