"""Đính kèm 1.115591 (Lai Châu) — chế độ ĐÍNH NGUYÊN TỆP (tắt "Tách giấy tờ"; chế độ tách gọi lại planner này trên các
PDF con, xem ../dinh_kem_tach/planner.py).

Bước 3 "Thành phần hồ sơ" cổng dichvucong.laichau.gov.vn (ảnh ánh xạ người dùng gửi 25/11/2026): BẢNG 2 DÒNG cố định,
mỗi dòng checkbox ở cột "#" + "Số bản" + "Chọn tệp tin", dưới bảng là khối "Giấy tờ khác" (``HoSoOnline_giayToKhac[]``):
   1 Trích lục vị trí khu đất mà nhà đầu tư đề xuất thực hiện dự án (Bản chính)        ← mảnh trích đo địa chính
   2 Mẫu số 30. Văn bản đề nghị chấp thuận cho tổ chức kinh tế nhận chuyển nhượng, …  ← văn bản đề nghị của công ty
Mỗi tệp khớp đúng một dòng, đính NGUYÊN, không đính chung. Căn cước người đại diện không phải thành phần hồ sơ → "Giấy
tờ khác" (tên "Căn cước công dân") như các thủ tục Lai Châu khác; giấy lạ cũng vào "Giấy tờ khác" mang tiêu đề LLM đọc
trên giấy (không có thì tên tệp bỏ đuôi) + cảnh báo, không bỏ tệp nào.
Không dùng "Lấy giấy tờ từ KDL", "Biểu mẫu giấy tờ" (e-form), "Ký số" (ảnh ánh xạ ô 1, 4, 5).

Phân loại LLM-first (prompt.py, mỗi tệp một docType; LLM trả other thì giữ other). LLM không trả gì cho tệp (lỗi, không
có chữ) thì dự phòng theo tiêu đề: cụm dấu hiệu xuất hiện SỚM NHẤT ở phần đầu chữ OCR thắng (tiêu đề
mảnh trích đo cũng có cụm "chấp thuận cho nhận chuyển nhượng quyền sử dụng đất" nên dấu hiệu văn bản đề nghị chỉ dùng
cụm riêng của nó: "Mẫu số 30", "đề nghị chấp thuận", "nhận góp vốn bằng quyền sử dụng đất"). Bản vẽ OCR méo không ra
tiêu đề → còn cụm "trích đo"/"tọa độ"/"tỷ lệ 1:" ở bất kỳ đâu thì vẫn là trích lục. OCR rỗng → đoán theo tên tệp.

Engine ``fixed-slot`` của extension: khớp dòng theo ``slotKeywords`` (dự phòng ``slotIndex`` 0-based), tích checkbox dòng
(``tickRow``) rồi bơm tệp vào input của dòng; mục ``target="new"`` đi khối "Giấy tờ khác". Cổng chặn tệp quá 6 MB.
"""

import re
import time
from pathlib import Path
from typing import Any

from app.config import settings
from app.pipelines._shared import fold
from app.pipelines._shared.compact_agent.runner import _extract_docx_text, _is_docx
from app.pipelines._shared.documents import join_ocr_documents
from app.pipelines.giao_dat_cho_thue_dat_lai_chau.attach.dinh_kem_khong_tach.planner import (
    _data_url_size,
    _other_item,
)
from app.process.schemas import FileItem
from app.services import ocr
from app.services.llm import client

from .prompt import SYSTEM_PROMPT, build_user_prompt

_OCR_TYPES = {"image/jpeg", "image/png", "image/jpg", "application/pdf"}
_MAX_FILE_BYTES = 6 * 1024 * 1024
_NEAR_LIMIT_BYTES = 6_000_000
_HEAD_CHARS = 1500  # số ký tự (đã fold) đầu tệp dùng để dò tiêu đề

_T_TRICH_LUC, _T_VAN_BAN, _T_CCCD, _T_OTHER = "trich_luc_vi_tri", "van_ban_de_nghi", "identity", "other"

# slotName theo cột "Tên giấy tờ" trên cổng (ảnh ánh xạ); slotKeywords dạng đã fold, mỗi cụm chỉ thuộc một dòng.
SLOTS: list[dict[str, Any]] = [
    {
        "slotKey": "tckt_lc_row01", "slotIndex": 0,
        "slotName": "Trích lục vị trí khu đất mà nhà đầu tư đề xuất thực hiện dự án (Bản chính)",
        "slotKeywords": ["trich luc vi tri khu dat"],
    },
    {
        "slotKey": "tckt_lc_row02", "slotIndex": 1,
        "slotName": "Mẫu số 30. Văn bản đề nghị chấp thuận cho tổ chức kinh tế nhận chuyển nhượng, thuê quyền sử dụng "
        "đất, nhận góp vốn bằng quyền sử dụng đất để thực hiện dự án đầu tư (Bản chính)",
        "slotKeywords": ["mau so 30", "van ban de nghi chap thuan"],
    },
]
_SLOT_BY_TYPE = {_T_TRICH_LUC: SLOTS[0], _T_VAN_BAN: SLOTS[1]}
_TEN = {
    _T_TRICH_LUC: "Trích lục vị trí khu đất",
    _T_VAN_BAN: "Văn bản đề nghị chấp thuận Mẫu số 30",
}
_CCCD_NAME = "Căn cước công dân"
_ALLOWED = {_T_TRICH_LUC, _T_VAN_BAN, _T_CCCD, _T_OTHER}
_TITLE_MAX = 45
_BAT_BUOC = {
    _T_VAN_BAN: "Văn bản đề nghị chấp thuận (Mẫu số 30)",
    _T_TRICH_LUC: "Trích lục vị trí khu đất (mảnh trích đo)",
}

# Cụm dấu hiệu tiêu đề (đã fold, chỉ chữ + số) — loại có cụm xuất hiện SỚM NHẤT ở phần đầu tệp thắng.
_DAU_HIEU: dict[str, tuple[str, ...]] = {
    _T_VAN_BAN: ("mau so 30", "de nghi chap thuan", "nhan gop von bang quyen su dung dat",
                 "to chuc de nghi thuc hien du an"),
    _T_TRICH_LUC: ("manh trich do", "trich do dia chinh", "trich do ban do", "trich luc ban do", "trich luc vi tri",
                   "ban do dia chinh", "so do vi tri", "he toa do vn"),
    _T_CCCD: ("can cuoc", "citizen identity", "identity card", "personal identification", "idvnm",
              "chung minh nhan dan"),
}
# Bản vẽ OCR méo (không ra tiêu đề) vẫn còn các cụm này ở đâu đó.
_TRICH_LUC_BAT_KY = ("trich do", "toa do", "ty le 1 ")
# OCR rỗng → tên tệp (đã fold, chỉ chữ + số, liền nhau).
_TEN_TEP: tuple[tuple[str, tuple[str, ...]], ...] = (
    (_T_CCCD, ("cccd", "cancuoc", "cmnd")),
    (_T_TRICH_LUC, ("trichdo", "trichluc", "sodo", "bando", "manhtrich", "vitrikhudat")),
    (_T_VAN_BAN, ("mau30", "denghi", "congvan", "vanban")),
)


def _chu(text: str) -> str:
    """fold + bỏ mọi ký tự ngoài chữ/số (OCR hay chèn "#", "**", xuống dòng giữa tiêu đề)."""
    return re.sub(r"[^a-z0-9]+", " ", fold(text or "")).strip()


def phan_loai(text: str, file_name: str = "") -> tuple[str, str]:
    """(docType, nguồn: "ocr" | "filename" | "default")."""
    folded = _chu(text)
    if folded:
        head = folded[:_HEAD_CHARS]
        best, best_pos = None, len(head) + 1
        for doc_type, keys in _DAU_HIEU.items():
            for key in keys:
                pos = head.find(key)
                if 0 <= pos < best_pos:
                    best, best_pos = doc_type, pos
        if best:
            return best, "ocr"
        if any(key in f" {folded} " for key in _TRICH_LUC_BAT_KY):
            return _T_TRICH_LUC, "ocr"
        return _T_OTHER, "ocr"
    name = re.sub(r"[^a-z0-9]", "", fold(Path(file_name or "").stem))
    if name.startswith("cv"):  # công văn của doanh nghiệp: "Cv66..."
        return _T_VAN_BAN, "filename"
    for doc_type, keys in _TEN_TEP:
        if any(key in name for key in keys):
            return doc_type, "filename"
    return _T_OTHER, "default"


def _clip_title(value: Any) -> str:
    text = " ".join(re.sub(r"[()\[\]{}.]", " ", str(value or "")).replace("/", "-").split()).strip(" -,;:")
    if len(text) > _TITLE_MAX:
        text = text[:_TITLE_MAX + 1].rsplit(" ", 1)[0][:_TITLE_MAX]
    return text


def _other_name(file_name: str, title: Any = "") -> str:
    """Tên giấy chưa rõ loại: tiêu đề LLM đọc trên giấy; không có thì tên tệp bỏ đuôi (đã làm sạch)."""
    title = re.sub(r"\.(pdf|jpe?g|png|heic|docx?)\s*$", "", str(title or ""), flags=re.IGNORECASE)
    return _clip_title(title) or _clip_title(Path(file_name).stem) or "Giấy tờ kèm theo"


def _numbered(name: str, number: int) -> str:
    """Thêm hậu tố số, cắt tên ở ranh giới chữ để cả tên vẫn ≤45 ký tự."""
    suffix = f" {number}"
    if len(name) + len(suffix) > _TITLE_MAX:
        name = name[:_TITLE_MAX - len(suffix) + 1].rsplit(" ", 1)[0][:_TITLE_MAX - len(suffix)].rstrip(" ,;:-")
    return f"{name}{suffix}"


def _dedupe_names(items: list[dict]) -> None:
    """Tên trùng trong cùng dòng (cùng ô bảng, hoặc cùng khối "Giấy tờ khác") đánh số " 2", " 3"; dòng "Giấy tờ
    khác" lấy tên làm ô tên nên đổi cả componentName."""
    seen: dict[tuple, int] = {}
    for item in items:
        key = (item.get("target"), item.get("slotIndex"), item["documentName"])
        seen[key] = seen.get(key, 0) + 1
        if seen[key] > 1:
            item["documentName"] = _numbered(item["documentName"], seen[key])
            if item.get("target") == "new":
                item["componentName"] = item["documentName"]


def _normalize_doc_type(value: Any) -> str:
    folded = fold(str(value or ""))
    return next((doc_type for doc_type in _ALLOWED if folded == fold(doc_type)), _T_OTHER)


async def _classify_with_llm(
    documents: list[dict[str, Any]], titles: dict[int, str] | None = None
) -> dict[int, str]:
    """→ {index: docType}; ``titles`` (tuỳ chọn) nhận ``tenGiay`` LLM đọc trên giấy loại other."""
    if not documents:
        return {}
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": build_user_prompt(documents)},
    ]
    raw = await client.chat(messages, max_tokens=500, enable_thinking=settings.agent_reasoning)
    parsed = client.extract_json_block(raw)
    result: dict[int, str] = {}
    for item in parsed.get("documents", []) or []:
        try:
            index = int(item.get("index"))
            result[index] = _normalize_doc_type(item.get("docType") or item.get("type"))
            if titles is not None and result[index] == _T_OTHER and str(item.get("tenGiay") or "").strip():
                titles[index] = str(item["tenGiay"]).strip()
        except (TypeError, ValueError, AttributeError):
            continue
    return result


def _slot_item(file_index: int, file_name: str, doc_type: str) -> dict:
    slot = _SLOT_BY_TYPE[doc_type]
    return {
        "fileIndex": file_index,
        "fileName": file_name,
        "documentName": _TEN[doc_type],
        "componentName": slot["slotName"],
        "target": "fixed-slot",
        "needsAddComponent": False,
        "detectedType": doc_type,
        "slotKey": slot["slotKey"],
        "slotIndex": slot["slotIndex"],
        "slotName": slot["slotName"],
        "slotKeywords": slot["slotKeywords"],
        "tickRow": True,
    }


def build_plan_items(
    files: list[dict],
    texts: dict[int, str] | None = None,
    llm_types: dict[int, str] | None = None,
    llm_titles: dict[int, str] | None = None,
) -> tuple[list[dict], list[str], list[dict]]:
    """``llm_types`` = {fileIndex: docType} của LLM (LLM-first); tệp LLM không trả gì mới dò tiêu đề / tên tệp."""
    texts = texts or {}
    llm_types = llm_types or {}
    llm_titles = llm_titles or {}
    slot_items: list[dict] = []
    other_items: list[dict] = []
    warnings: list[str] = []
    classified: list[dict] = []
    seen: set[str] = set()

    for index, file in enumerate(files):
        file_name = str(file.get("name") or f"file-{index + 1}")
        size = _data_url_size(file.get("dataUrl", ""))
        if size > _MAX_FILE_BYTES:
            warnings.append(
                f"File '{file_name}' nặng {size / 1024 / 1024:.1f} MB, vượt giới hạn 6 MB của cổng — "
                "hãy nén PDF (giảm độ phân giải ảnh quét) cho dưới 6 MB rồi đính kèm lại."
            )
            classified.append({"fileName": file_name, "docType": _T_OTHER, "source": "validation", "skipped": True,
                               "reason": "file_too_large"})
            continue
        if size > _NEAR_LIMIT_BYTES:
            size_text = f"{size:,}".replace(",", ".")
            warnings.append(
                f"File '{file_name}' nặng {size_text} byte, sát giới hạn 6 MB — nếu cổng báo quá dung lượng thì nén nhỏ "
                "rồi đính lại."
            )

        text = texts.get(index, "")
        if index in llm_types:
            doc_type, source = _normalize_doc_type(llm_types[index]), "llm"
        else:
            doc_type, source = phan_loai(text, file_name)
        seen.add(doc_type)
        if doc_type in _SLOT_BY_TYPE:
            slot_items.append(_slot_item(index, file_name, doc_type))
            classified.append({"fileName": file_name, "docType": doc_type, "source": source,
                               "slotIndex": [_SLOT_BY_TYPE[doc_type]["slotIndex"]]})
            continue
        if doc_type == _T_CCCD:
            other_items.append(_other_item(index, file_name, _T_CCCD, _CCCD_NAME))
            classified.append({"fileName": file_name, "docType": _T_CCCD, "source": source})
            continue
        # Không rõ loại: vẫn đính vào "Giấy tờ khác" mang tiêu đề LLM đọc trên giấy, cảnh báo để cán bộ kiểm tra.
        name = _other_name(file_name, llm_titles.get(index))
        other_items.append(_other_item(index, file_name, _T_OTHER, name))
        warnings.append(
            f"Không xác định được loại giấy tờ của file '{file_name}' — đã đính vào \"Giấy tờ khác\"; "
            "vui lòng kiểm tra và chuyển sang đúng dòng nếu cần."
        )
        classified.append({"fileName": file_name, "docType": _T_OTHER, "source": source})

    slot_items.sort(key=lambda item: (item["slotIndex"], item["fileIndex"]))
    thieu = [ten for loai, ten in _BAT_BUOC.items() if loai not in seen]
    if (slot_items or other_items) and thieu:
        warnings.append(
            "Chưa nhận ra thành phần hồ sơ bắt buộc: " + "; ".join(thieu) + " — kiểm tra lại tệp đã tải lên."
        )
    if not slot_items and not other_items:
        warnings.append("Không có tài liệu nào để đính kèm.")
    attachments = [*slot_items, *other_items]
    _dedupe_names(attachments)
    return attachments, warnings, classified


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    del options
    raw_files = [{"name": item.name, "type": item.type, "dataUrl": item.dataUrl} for item in files]
    errors: list[str] = []

    small = [item for item in raw_files if _data_url_size(item.get("dataUrl", "")) <= _MAX_FILE_BYTES]
    ocr_files = [item for item in small if item.get("type") in _OCR_TYPES]

    started = time.monotonic()
    ocr_results = await ocr.ocr_per_file(ocr_files) if ocr_files else []
    # OCR không đọc DOCX → lấy chữ thẳng từ XML (văn bản đề nghị soạn bằng Word).
    ocr_results.extend(_extract_docx_text(item) for item in small if _is_docx(item))
    ocr_ms = int((time.monotonic() - started) * 1000)
    for item in ocr_results:
        if item.get("error"):
            errors.append(f"OCR {item.get('name')}: {item['error']}")

    by_name = {item.get("name"): item for item in ocr_results}
    texts = {
        index: str(by_name.get(file.get("name"), {}).get("text") or "")
        for index, file in enumerate(raw_files)
        if str(by_name.get(file.get("name"), {}).get("text") or "").strip()
    }
    llm_documents = [{"index": index, "name": raw_files[index]["name"], "text": text} for index, text in texts.items()]
    started = time.monotonic()
    llm_types: dict[int, str] = {}
    llm_titles: dict[int, str] = {}
    if llm_documents:
        try:
            llm_types = await _classify_with_llm(llm_documents, llm_titles)
        except Exception as exc:  # noqa: BLE001
            errors.append(f"attachment_agent: {exc}")
    llm_ms = int((time.monotonic() - started) * 1000)

    attachments, warnings, classified = build_plan_items(raw_files, texts, llm_types, llm_titles)
    errors.extend(warnings)
    return {
        "attachments": attachments,
        "extracted": {
            "documents": [item["name"] for item in raw_files],
            "ocrDocuments": [item.get("name") for item in ocr_results if item.get("text")],
            "llmDocuments": [item["name"] for item in llm_documents],
            "classified": classified,
            "slots": SLOTS,
            "sessionId": (session or {}).get("request_id"),
        },
        "stats": {"ocr_latency_ms": ocr_ms, "llm_latency_ms": llm_ms, "total_latency_ms": ocr_ms + llm_ms},
        "ocr_text": join_ocr_documents(ocr_results),
        "llm_output": {str(index): value for index, value in llm_types.items()},
        "errors": errors,
    }
