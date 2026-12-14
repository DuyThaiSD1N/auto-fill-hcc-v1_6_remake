"""Đính kèm cho "Chứng thực chữ ký người dịch mà người dịch là cộng tác viên dịch thuật của
Ủy ban nhân dân cấp xã, tổ chức hành nghề công chứng" (mã 2.000992).

Thủ tục chỉ có MỘT loại giấy tờ ("Bản dịch và giấy tờ, văn bản cần dịch") nên dòng xếp tất định, không phân loại.
OCR + MỘT lượt LLM chỉ để đặt "Tên tài liệu" theo giấy được dịch ("Bản dịch <tên giấy>"): tên tệp tải lên phần lớn là
mã/ngày giờ do máy sinh, không cho biết là giấy gì. LLM lỗi / không đọc được → tên tệp đã làm sạch hoặc "Bản dịch".

Kênh Auto Fill dùng `plan_theo_ten_tep`: cùng cách xếp dòng nhưng tên tài liệu lấy thẳng từ tên tệp, không OCR/LLM
— đúng kế hoạch extension từng tự lập cục bộ trước khi thủ tục chuyển sang gửi tệp lên BE.
"""
import re
import time
import unicodedata

from app.config import settings
from app.pipelines._shared.compact_agent.runner import _extract_docx_text, _is_docx
from app.pipelines._shared.ten_tai_lieu_tu_phap import TEN_DU_PHONG, ten_moi, ten_tu_tep
from app.process.schemas import FileItem
from app.services.llm import client

from .prompt import SYSTEM_PROMPT, build_user_prompt

_OCR_TYPES = {"image/jpeg", "image/png", "image/jpg", "application/pdf"}
_TEN_MAC_DINH = "Bản dịch"

# Khớp NGUYÊN VĂN `clientAttachmentCase.componentName` trong registry: FE tìm dòng cố định
# bằng cách so substring đã fold dấu, lệch một chữ là không thấy hàng.
COMPONENT_NAME = "Bản dịch và giấy tờ, văn bản cần dịch."
COMPONENT_INDEX = 1

# Bỏ dấu chấm cuối khi đánh số cho dòng thêm: "… cần dịch 2" đọc xuôi hơn "… cần dịch. 2".
_COMPONENT_BASE = COMPONENT_NAME.rstrip(".")


def _component_name_for(order: int) -> str:
    """Dòng đầu giữ tên gốc; dòng thêm được đánh số ngay từ backend.

    Cổng cho sửa tên thành phần nhưng input là React có debounce — đặt tên trùng rồi sửa lại ở
    frontend từng bị cổng ghi đè. Phát tên đã khác nhau sẵn thì không bao giờ phải sửa.
    """
    return COMPONENT_NAME if order == 0 else f"{_COMPONENT_BASE} {order + 1}"


def _ten_du_phong(file_name: str) -> str:
    ten = ten_tu_tep(file_name)
    return _TEN_MAC_DINH if ten == TEN_DU_PHONG else ten


async def _doc_ten(files: list[FileItem]) -> tuple[dict[int, str], list[str], dict]:
    """OCR (tệp Word đọc thẳng chữ) rồi một lượt LLM đặt tên cho cả hồ sơ; trả {chỉ số tệp: tên LLM}."""
    from app.services import ocr

    raw_files = [{"name": f.name, "type": f.type, "dataUrl": f.dataUrl} for f in files]
    errors: list[str] = []
    pairs = [(i, f) for i, f in enumerate(raw_files) if f.get("type") in _OCR_TYPES]
    started = time.monotonic()
    ocr_results = await ocr.ocr_per_file([f for _, f in pairs]) if pairs else []
    ocr_ms = int((time.monotonic() - started) * 1000)
    texts: dict[int, str] = {}
    for (index, file), result in zip(pairs, ocr_results):
        if result.get("error"):
            errors.append(f"OCR {file.get('name')}: {result['error']}")
        if str(result.get("text") or "").strip():
            texts[index] = str(result["text"])
    for index, file in enumerate(raw_files):
        if _is_docx(file):
            text = str(_extract_docx_text(file).get("text") or "")
            if text.strip():
                texts[index] = text

    started = time.monotonic()
    names: dict[int, str] = {}
    if texts:
        messages = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": build_user_prompt([{"index": i, "text": t[:6000]} for i, t in texts.items()])},
        ]
        try:
            raw = await client.chat(messages, max_tokens=600, enable_thinking=settings.agent_reasoning)
            for item in client.extract_json_block(raw).get("documents", []) or []:
                try:
                    index = int(item.get("index"))
                except (AttributeError, TypeError, ValueError):
                    continue
                if index in texts and index not in names:
                    names[index] = str(item.get("documentName") or "").strip()
        except Exception as exc:  # noqa: BLE001 — LLM lỗi chỉ mất tên, tệp vẫn đính đủ
            errors.append(f"attachment_agent: {exc}")
    llm_ms = int((time.monotonic() - started) * 1000)
    stats = {"ocr_latency_ms": ocr_ms, "llm_latency_ms": llm_ms, "total_latency_ms": ocr_ms + llm_ms}
    return names, errors, stats


def xep_dong(files: list[FileItem], options: dict | None, names: dict[int, str] | None = None) -> list[dict]:
    """Xếp dòng tất định; ``names`` = tên LLM theo chỉ số tệp (thiếu → tên tệp đã làm sạch / "Bản dịch")."""
    options = options or {}
    names = names or {}
    # Tách nhiều hồ sơ: frontend cắt plan thành MỖI TỆP MỘT HỒ SƠ riêng (mỗi hồ sơ một tab), nên
    # tệp nào cũng rơi vào dòng cố định STT1 của hồ sơ đó — không có dòng nào cần thêm.
    # Gộp: tệp đầu vào STT1, các tệp sau thêm thành phần hồ sơ mới trong cùng một hồ sơ.
    split_mode = options.get("splitMode") is True

    used: set[str] = set()
    attachments: list[dict] = []
    for index, file in enumerate(files):
        file_name = str(getattr(file, "name", "") or f"file-{index + 1}")
        to_fixed_row = split_mode or index == 0
        attachments.append({
            "fileIndex": index,
            "fileName": file_name,
            "documentName": ten_moi(names.get(index), used, _ten_du_phong(file_name)),
            "componentName": COMPONENT_NAME if to_fixed_row else _component_name_for(index),
            "target": "existing" if to_fixed_row else "new",
            "componentIndex": COMPONENT_INDEX if to_fixed_row else None,
            "needsAddComponent": not to_fixed_row,
            "detectedType": _COMPONENT_BASE,
        })
    return attachments


def ten_tu_ten_tep(file_name: str) -> str:
    """Tên tài liệu Auto Fill: bỏ đuôi tệp, chỉ giữ chữ / số / gạch dưới / gạch ngang / khoảng trắng, tối đa 50 ký tự
    (ô "Tên tài liệu" của cổng giới hạn 50) — y cách extension đặt khi còn tự đính cục bộ (popup.js
    clientLocalDocumentName), để tên trên cổng không đổi."""
    raw = unicodedata.normalize("NFC", str(file_name or ""))
    dot = raw.rfind(".")
    stem = raw[:dot] if dot > 0 else raw
    ten = " ".join(re.sub(r"[^\w\s\-]+", " ", stem).split())
    return (ten or _TEN_MAC_DINH)[:50].strip()


def plan_theo_ten_tep(files: list[FileItem], options: dict | None = None) -> dict:
    """Kế hoạch Auto Fill: xếp dòng như `xep_dong`, tên tài liệu theo `ten_tu_ten_tep`; không gọi OCR/LLM."""
    attachments = xep_dong(files, options)
    for item in attachments:
        item["documentName"] = ten_tu_ten_tep(item["fileName"])
    return {
        "attachments": attachments,
        "extracted": {
            "documents": [str(getattr(f, "name", "") or "") for f in files],
            "multiDossierBundleEnabled": (options or {}).get("splitMode") is True,
        },
        "errors": [],
        "stats": {"ocr_latency_ms": 0, "llm_latency_ms": 0, "total_latency_ms": 0},
    }


async def plan(
    files: list[FileItem],
    options: dict | None = None,
    session: dict | None = None,
) -> dict:
    """Entry point đính kèm cho chung-thuc-chu-ky-nguoi-dich-ctv."""
    _ = session
    names, errors, stats = await _doc_ten(files) if files else ({}, [], {})
    return {
        "attachments": xep_dong(files, options, names),
        "extracted": {
            "documents": [str(getattr(f, "name", "") or "") for f in files],
            "multiDossierBundleEnabled": (options or {}).get("splitMode") is True,
        },
        "errors": errors,
        "stats": stats,
    }
