"""Đính kèm cho [Lai Châu] Chuyển mục đích sử dụng đất (xã miền núi, biên giới; đảo; vùng khó khăn, mã 1.115578).

Bước 3 cổng dichvucong.laichau.gov.vn là BẢNG 3 DÒNG cố định, mỗi dòng có checkbox ở cột "#" + ô "Số bản" (cổng để
sẵn 1) + một ``input[type=file]``; dưới bảng là "Về việc" (cổng điền sẵn tên thủ tục, giữ nguyên), "Ghi chú" và khối
"Giấy tờ khác" (``HoSoOnline_giayToKhac[]`` tên + tệp). Cùng khuôn bảng với
``dang_ky_cap_giay_chung_nhan_doi_voi_toan_bo_dien_tich_dat_lai_chau``.

Định tuyến chốt theo ảnh ánh xạ của bộ hồ sơ mẫu (mỗi file đính NGUYÊN, không tách trang):
  - dòng 1 Đơn đề nghị chuyển mục đích sử dụng đất Mẫu số 02 (2 trang nộp chung);
  - dòng 2 Bản trích lục / trích đo bản đồ địa chính;
  - dòng 3 Giấy chứng nhận (khoản 21 Điều 3, khoản 3 Điều 256 Luật Đất đai) hoặc quyết định giao đất, cho thuê đất,
    cho phép chuyển mục đích — GCN đính đủ trang kể cả trang bổ sung;
  - CCCD không có dòng riêng → "Giấy tờ khác", tên "Căn cước công dân".
Thứ tự dòng trên cổng KHÁC ảnh hướng dẫn của thủ tục (hướng dẫn: GCN dòng 2, trích lục dòng 3) → extension khớp dòng
theo ``slotKeywords`` (tên giấy tờ), ``slotIndex`` chỉ là dự phòng theo đúng thứ tự trên cổng.

Ảnh ánh xạ đặt CCCD vào ô "Chọn tệp tin" một tệp ở khối "Giấy tờ khác" thứ hai; extension hiện chỉ biết danh sách
``HoSoOnline_giayToKhac[]`` (tên + tệp) nên CCCD đi danh sách đó như các thủ tục Lai Châu khác.

Phân loại: LLM trước (LLM trả other thì giữ other), LLM không trả gì cho tệp mới dùng rule theo TIÊU ĐỀ văn bản. Tệp
không nhận ra vẫn không bị rớt: đưa vào "Giấy tờ khác" mang tiêu đề LLM đọc trên giấy (không có thì tên tệp bỏ đuôi),
kèm cảnh báo. Cổng chặn 6 MB/tệp → tệp vượt bị loại kèm cảnh báo tách nhỏ.
"""

import re
import time
from pathlib import Path
from typing import Any

from app.config import settings
from app.pipelines._shared import fold
from app.pipelines._shared.compact_agent.runner import _extract_docx_text, _is_docx
from app.pipelines._shared.documents import join_ocr_documents
from app.process.schemas import FileItem
from app.services import ocr
from app.services.llm import client

from .prompt import SYSTEM_PROMPT, build_user_prompt

_OCR_TYPES = {"image/jpeg", "image/png", "image/jpg", "application/pdf"}
_MAX_FILE_BYTES = 6 * 1024 * 1024
# Tiêu đề văn bản nằm ở đầu; Đơn mục 8 và Trích lục mục 4 nhắc tới giấy khác trong thân bài nên chỉ soi phần đầu.
_HEAD_CHARS = 800

_DON = "don_de_nghi"
_TRICH_LUC = "trich_luc_ban_do"
_GCN = "giay_chung_nhan"
_QUYET_DINH = "quyet_dinh_dat"
_UY_QUYEN = "van_ban_uy_quyen"
_IDENTITY = "identity"
_OTHER = "other"
_CCCD_NAME = "Căn cước công dân"

# slotName theo cột "Tên giấy tờ" trên cổng (dòng 3 bị cắt ở "theo quy ..." trên ảnh, phần đuôi lấy theo tên thành
# phần hồ sơ quốc gia); slotKeywords dạng đã fold (khớp foldChoiceText của extension), mỗi cụm chỉ thuộc một dòng.
SLOTS: list[dict[str, Any]] = [
    {
        "slotKey": "cmdsdd_mn_lc_row01",
        "slotIndex": 0,
        "slotName": "Mẫu số 02. Đơn đề nghị chuyển mục đích sử dụng đất (Bản chính)",
        "slotKeywords": ["don de nghi chuyen muc dich"],
    },
    {
        "slotKey": "cmdsdd_mn_lc_row02",
        "slotIndex": 1,
        "slotName": "Bản trích lục bản đồ địa chính hoặc trích đo bản đồ địa chính (Bản chính)",
        "slotKeywords": ["trich luc ban do dia chinh"],
    },
    {
        "slotKey": "cmdsdd_mn_lc_row03",
        "slotIndex": 2,
        "slotName": "Một trong các giấy chứng nhận quy định tại khoản 21 Điều 3, khoản 3 Điều 256 Luật Đất đai hoặc "
        "một trong các loại giấy tờ quy định tại Điều 137 Luật Đất đai hoặc quyết định giao đất, quyết định cho thuê "
        "đất, quyết định cho phép chuyển mục đích sử dụng đất của cơ quan nhà nước có thẩm quyền theo quy định của "
        "pháp luật về đất đai qua các thời kỳ (Bản chính)",
        "slotKeywords": ["khoan 21 dieu 3"],
    },
]
_SLOT_BY_INDEX = {slot["slotIndex"]: slot for slot in SLOTS}

# docType -> [(slotIndex, tên tài liệu hiển thị)].
_ROUTES: dict[str, list[tuple[int, str]]] = {
    _DON: [(0, "Đơn đề nghị chuyển mục đích sử dụng đất")],
    _TRICH_LUC: [(1, "Trích lục bản đồ địa chính")],
    _GCN: [(2, "Giấy chứng nhận quyền sử dụng đất")],
    _QUYET_DINH: [(2, "Quyết định giao đất, cho thuê đất")],
}
# Giấy tờ nhận ra được nhưng bảng không có dòng → "Giấy tờ khác" với tên chuẩn, không cảnh báo.
_OTHER_NAMES = {_UY_QUYEN: "Văn bản ủy quyền"}
_ALLOWED = set(_ROUTES) | set(_OTHER_NAMES) | {_IDENTITY, _OTHER}

_DON_MARKERS = (
    "don de nghi chuyen muc dich", "don xin chuyen muc dich", "don de nghi chuyen hinh thuc su dung dat",
    "don de nghi gia han su dung dat", "don de nghi dieu chinh thoi han su dung dat",
)
_TRICH_LUC_MARKERS = (
    "trich luc ban do dia chinh", "trich do ban do dia chinh", "manh trich do", "phieu do dac chinh ly",
)
_GCN_MARKERS = (
    "noi dung thay doi va co so phap ly", "nhung thay doi sau khi cap giay chung nhan", "so vao so cap",
    "quyen so huu nha o va tai san khac gan lien voi dat",
)

_IDENTITY_NAME_RE = re.compile(
    r"(?:full\s*name|h[ọo],?\s*ch[ữu]\s*đ[ệe]m\s*v[àa]\s*t[êe]n(?:\s*khai\s*sinh)?|h[ọo]\s*v[àa]\s*t[êe]n)"
    r"[^\n:]*:?[ \t]*([^\n]*)(?:\n[ \t]*([^\n]*))?",
    re.IGNORECASE,
)

_TITLE_MAX = 45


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
    for doc_type in _ALLOWED:
        if folded == fold(doc_type):
            return doc_type
    return _OTHER


def _rule_doc_type(text: str) -> str:
    """Rule theo TIÊU ĐỀ — Đơn nhắc GCN + trích lục + CCCD, Trích lục nhắc GCN nên xét chúng trước."""
    haystack = fold(text)
    if not haystack:
        return ""
    head = haystack[:_HEAD_CHARS]
    if any(marker in haystack for marker in _DON_MARKERS):
        return _DON
    if any(marker in head for marker in _TRICH_LUC_MARKERS):
        return _TRICH_LUC
    if any(marker in head for marker in ("giay uy quyen", "hop dong uy quyen")):
        return _UY_QUYEN
    if "quyet dinh" in head and any(marker in head for marker in (
        "ve viec giao dat", "ve viec cho thue dat", "cho phep chuyen muc dich",
    )):
        return _QUYET_DINH
    if any(marker in haystack for marker in _GCN_MARKERS) or (
        "giay chung nhan" in head and "quyen su dung dat" in head
    ):
        return _GCN
    if any(marker in haystack for marker in _TRICH_LUC_MARKERS):
        return _TRICH_LUC
    if any(marker in haystack for marker in ("can cuoc", "chung minh nhan dan", "identity card", "passport")):
        return _IDENTITY
    return ""


def _identity_holder_name(text: str) -> str | None:
    """Họ tên chủ thẻ đọc từ OCR CCCD ("Họ và tên / Full name: ...") → "Nguyễn Văn A"."""
    for match in _IDENTITY_NAME_RE.finditer(text or ""):
        for candidate in match.groups():
            name = " ".join(re.sub(r"[^\w\s]", " ", candidate or "").split())
            if name and not re.search(r"\d", name) and 2 <= len(name.split()) <= 6 and "name" not in name.lower():
                return name.title()
    return None


def _data_url_size(data_url: str) -> int:
    payload = str(data_url or "").partition(",")[2]
    if not payload:
        return 0
    payload = re.sub(r"\s+", "", payload)
    padding = len(payload) - len(payload.rstrip("="))
    return max(0, (len(payload) * 3) // 4 - padding)


async def _classify_with_llm(
    documents: list[dict[str, Any]], titles: dict[int, str] | None = None
) -> dict[int, str]:
    """``titles`` (tuỳ chọn) nhận ``tenGiay`` LLM đọc trên giấy loại other."""
    if not documents:
        return {}
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": build_user_prompt(documents)},
    ]
    raw = await client.chat(messages, max_tokens=700, enable_thinking=settings.agent_reasoning)
    parsed = client.extract_json_block(raw)
    result: dict[int, str] = {}
    for item in parsed.get("documents", []) or []:
        try:
            index = int(item.get("index"))
            result[index] = _normalize_doc_type(item.get("docType") or item.get("type"))
            if titles is not None and result[index] == _OTHER and str(item.get("tenGiay") or "").strip():
                titles[index] = str(item["tenGiay"]).strip()
        except (TypeError, ValueError, AttributeError):
            continue
    return result


def _slot_item(file_index: int, file_name: str, doc_type: str, slot_index: int, document_name: str) -> dict:
    slot = _SLOT_BY_INDEX[slot_index]
    return {
        "fileIndex": file_index,
        "fileName": file_name,
        "documentName": document_name,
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


def _other_item(file_index: int, file_name: str, doc_type: str, name: str) -> dict:
    return {
        "fileIndex": file_index,
        "fileName": file_name,
        "documentName": name,
        "componentName": name,
        "target": "new",
        "componentIndex": None,
        "needsAddComponent": True,
        "detectedType": doc_type,
    }


def build_plan_items(
    files: list[dict],
    ocr_results: list[dict] | None = None,
    llm_types: dict[int, str] | None = None,
    llm_titles: dict[int, str] | None = None,
) -> tuple[list[dict], list[str], list[dict]]:
    llm_types = llm_types or {}
    llm_titles = llm_titles or {}
    text_by_name = {item.get("name"): str(item.get("text") or "") for item in ocr_results or []}
    attachments: list[dict] = []
    warnings: list[str] = []
    classified: list[dict] = []

    for index, file in enumerate(files):
        file_name = str(file.get("name") or f"file-{index + 1}")
        size = _data_url_size(file.get("dataUrl", ""))
        if size > _MAX_FILE_BYTES:
            warnings.append(
                f"File '{file_name}' nặng {size / 1024 / 1024:.1f} MB, vượt giới hạn 6 MB của cổng — "
                "hãy tách nhỏ hoặc giảm độ phân giải (mỗi tệp dưới 6 MB) rồi đính kèm lại."
            )
            classified.append(
                {"fileName": file_name, "docType": _OTHER, "source": "validation", "skipped": True,
                 "reason": "file_too_large"}
            )
            continue

        text = text_by_name.get(file_name, "")
        rule_type = _rule_doc_type(text)
        # LLM-first: rule theo tiêu đề chỉ dự phòng khi LLM không trả kết quả cho tệp; LLM trả other thì giữ other.
        if index in llm_types:
            doc_type, source = _normalize_doc_type(llm_types[index]), "llm"
        else:
            doc_type, source = (rule_type, "rule") if rule_type else (_OTHER, "unknown")

        if doc_type in _ROUTES:
            for slot_index, document_name in _ROUTES[doc_type]:
                attachments.append(_slot_item(index, file_name, doc_type, slot_index, document_name))
            classified.append({
                "fileName": file_name, "docType": doc_type, "source": source,
                "slotIndex": [slot_index for slot_index, _ in _ROUTES[doc_type]],
            })
            continue

        if doc_type == _IDENTITY:
            attachments.append(_other_item(index, file_name, _IDENTITY, _CCCD_NAME))
            classified.append({"fileName": file_name, "docType": _IDENTITY, "source": source})
            continue

        if doc_type in _OTHER_NAMES:
            attachments.append(_other_item(index, file_name, doc_type, _OTHER_NAMES[doc_type]))
            classified.append({"fileName": file_name, "docType": doc_type, "source": source})
            continue

        # Không rõ loại: vẫn đính vào "Giấy tờ khác" với tên tệp gốc, cảnh báo để cán bộ kiểm tra.
        name = _other_name(file_name, llm_titles.get(index))
        attachments.append(_other_item(index, file_name, _OTHER, name))
        warnings.append(
            f"Không xác định được loại giấy tờ của file '{file_name}' — đã đính vào \"Giấy tờ khác\"; "
            "vui lòng kiểm tra và chuyển sang đúng dòng nếu cần."
        )
        classified.append({"fileName": file_name, "docType": _OTHER, "source": source})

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
    # OCR không đọc DOCX → lấy chữ thẳng từ XML (Đơn soạn bằng Word).
    ocr_results.extend(_extract_docx_text(item) for item in small if _is_docx(item))
    ocr_ms = int((time.monotonic() - started) * 1000)
    for item in ocr_results:
        if item.get("error"):
            errors.append(f"OCR {item.get('name')}: {item['error']}")

    by_name = {item.get("name"): item for item in ocr_results}
    llm_documents = [
        {"index": index, "name": file["name"], "text": str(by_name.get(file.get("name"), {}).get("text") or "")}
        for index, file in enumerate(raw_files)
        if str(by_name.get(file.get("name"), {}).get("text") or "").strip()
    ]

    started = time.monotonic()
    llm_types: dict[int, str] = {}
    llm_titles: dict[int, str] = {}
    if llm_documents:
        try:
            llm_types = await _classify_with_llm(llm_documents, llm_titles)
        except Exception as exc:  # noqa: BLE001
            errors.append(f"attachment_agent: {exc}")
    llm_ms = int((time.monotonic() - started) * 1000)

    attachments, warnings, classified = build_plan_items(raw_files, ocr_results, llm_types, llm_titles)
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
