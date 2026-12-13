"""Đính kèm (chỉ đính kèm) "[Bắc Ninh] Tính hoặc tính lại tiền sử dụng đất" (1.115148) — chế độ KHÔNG tách.

LLM phân loại từng tệp theo tiêu đề → nhãn (catalog.py) → Văn bản đề nghị vào dòng Bản chính của thành phần
TP-G12.00011111, mọi giấy khác vào "File đính kèm khác". LLM lỗi / không trả tệp nào → dò tiêu đề trên OCR rồi tên tệp.
Thiếu Văn bản đề nghị (thành phần bắt buộc duy nhất) → cảnh báo.
"""

import re
import time
from typing import Any

from app.config import settings
from app.pipelines._shared import fold as _fold
from app.pipelines.ho_tro_nguoi_cao_tuoi_bac_ninh.attach.dinh_kem_khong_tach.planner import (
    _OCR_TYPES,
    _looks_like_identity,
    _truncate_text,
    _unique_document_name,
)
from app.process.schemas import FileItem
from app.services.llm import client

from . import catalog
from .prompt import SYSTEM_PROMPT, build_user_prompt

# Tiêu đề nằm ở đầu giấy: chỉ dò phần đầu để tên giấy nhắc trong thân bài (mục VI của Văn bản đề nghị) không làm lệch.
_HEAD_CHARS = 700

THIEU_VAN_BAN = (
    "Chưa nhận ra Văn bản đề nghị tính hoặc tính lại tiền sử dụng đất trong hồ sơ — thành phần TP-G12.00011111 bắt buộc, "
    "vui lòng kiểm tra lại."
)


def _label_by_keywords(ocr_text: str) -> str | None:
    h = _fold(ocr_text or "")
    if not h.strip():
        return None
    head = h[:_HEAD_CHARS]
    if "tien su dung dat" in head and (
        "van ban de nghi" in head or "tinh hoac tinh lai" in head or "nguoi de nghi" in h
    ):
        return "van_ban_de_nghi"
    if "uy quyen" in head and any(k in head for k in ("giay uy quyen", "hop dong uy quyen", "van ban uy quyen")):
        return "uy_quyen"
    if "thong bao" in head and "nop tien" in head:
        return "thong_bao_nop_tien"
    if any(k in head for k in ("giay nop tien vao ngan sach", "chung tu nop tien", "bien lai thu", "uy nhiem chi")):
        return "chung_tu_nop_tien"
    if "giay chung nhan" in head and "quyen su dung dat" in head:
        return "gcn"
    if "quyet dinh" in head and any(k in head for k in (
        "chuyen muc dich", "giao dat", "cho thue dat", "cong nhan quyen su dung dat",
    )):
        return "quyet_dinh"
    if _looks_like_identity(h):
        return "cccd"
    return None


def _label_by_filename(name: str) -> str | None:
    h = re.sub(r"[^a-z0-9]+", " ", _fold(name or ""))  # "van-ban_de-nghi.pdf" → "van ban de nghi pdf"
    if not h.strip():
        return None
    if "can cuoc" in h or "cccd" in h or "cmnd" in h:
        return "cccd"
    if "uy quyen" in h:
        return "uy_quyen"
    if "de nghi" in h or "tinh lai" in h:
        return "van_ban_de_nghi"
    if "thong bao" in h:
        return "thong_bao_nop_tien"
    if "chung tu" in h or "nop tien" in h or "bien lai" in h:
        return "chung_tu_nop_tien"
    if "gcn" in h or "giay chung nhan" in h or "so do" in h:
        return "gcn"
    if "quyet dinh" in h:
        return "quyet_dinh"
    return None


async def _classify_with_llm(documents: list[dict[str, Any]]) -> dict[int, dict[str, str]]:
    if not documents:
        return {}
    docs = [{"index": item["index"], "text": _truncate_text(item.get("text", ""))} for item in documents]
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": build_user_prompt(docs)},
    ]
    raw = await client.chat(messages, max_tokens=900, enable_thinking=settings.agent_reasoning)
    parsed_docs = (client.extract_json_block(raw) or {}).get("documents", []) or []

    def _coerce(item: dict) -> dict[str, str]:
        label = str(item.get("label") or "").strip()
        return {
            "label": label if catalog.is_valid(label) else "",
            "documentName": str(item.get("documentName") or "").strip(),
        }

    out: dict[int, dict[str, str]] = {}
    if len(parsed_docs) == len(documents):
        for pos, item in enumerate(parsed_docs):
            if isinstance(item, dict):
                out[documents[pos]["index"]] = _coerce(item)
        return out
    valid = {d["index"] for d in documents}
    raw_items: list[tuple[int, dict]] = []
    for item in parsed_docs:
        try:
            raw_items.append((int(item.get("index")), item))
        except Exception:  # noqa: BLE001
            continue
    offset = 0 if any(r == 0 for r, _ in raw_items) else 1
    for r, item in raw_items:
        if r - offset in valid:
            out[r - offset] = _coerce(item)
    return out


def build_items(raw_files: list[dict], texts: list[str], llm_types: dict[int, dict[str, str]]):
    """Tệp → mục đính kèm (thuần, không gọi OCR / LLM) + bảng phân loại + cảnh báo."""
    attachments: list[dict] = []
    classified: list[dict] = []
    warnings: list[str] = []
    used_names: set[str] = set()
    for idx, file in enumerate(raw_files):
        detected = llm_types.get(idx)
        ocr_text = texts[idx] if idx < len(texts) else ""
        label = (detected or {}).get("label") or ""
        route_src = "llm" if label else ""
        if not label:
            # LLM không trả / trả nhãn lạ → dò tiêu đề trên OCR → tên tệp.
            fb = _label_by_keywords(ocr_text) or _label_by_filename(file.get("name"))
            if fb:
                label, route_src = fb, "keyword_filename"
        if not catalog.is_valid(label):
            label, route_src = "khac", route_src or "default"

        fallback_label = catalog.display_name(label)
        title = str((detected or {}).get("documentName") or "")
        base = title or (str(file.get("name") or "") if label == "khac" else fallback_label)
        document_name = _unique_document_name(base, used_names, fallback_label)
        target, component_name, slot_key = catalog.resolve(label)
        attachments.append({
            "fileIndex": idx,
            "fileName": str(file.get("name") or f"file-{idx + 1}"),
            "documentName": document_name,
            "componentName": component_name,  # mã thành phần (existing) hoặc "" (File đính kèm khác)
            "target": target,
            "slotKey": slot_key,
            "needsAddComponent": False,
            "detectedType": label,
        })
        classified.append({
            "fileName": file.get("name"), "label": label, "routeSrc": route_src, "documentName": document_name,
            "target": target, "componentName": component_name, "slotKey": slot_key,
        })
    if raw_files and not any(c["label"] == "van_ban_de_nghi" for c in classified):
        warnings.append(THIEU_VAN_BAN)
    return attachments, classified, warnings


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    _ = options or {}
    errors: list[str] = []
    raw_files = [{"name": f.name, "type": f.type, "dataUrl": f.dataUrl} for f in files]
    ocr_files = [f for f in raw_files if f.get("type") in _OCR_TYPES]

    from app.services import ocr

    t0 = time.monotonic()
    ocr_results = await ocr.ocr_per_file(ocr_files) if ocr_files else []
    ocr_ms = int((time.monotonic() - t0) * 1000)
    for r in ocr_results:
        if r.get("error"):
            errors.append(f"OCR {r.get('name')}: {r['error']}")
    ocr_by_name = {r.get("name"): r for r in ocr_results}
    texts = [str(ocr_by_name.get(f.get("name"), {}).get("text") or "") for f in raw_files]
    llm_docs = [{"index": idx, "text": text} for idx, text in enumerate(texts)]

    t1 = time.monotonic()
    llm_types: dict[int, dict[str, str]] = {}
    if any(d["text"].strip() for d in llm_docs):
        try:
            llm_types = await _classify_with_llm(llm_docs)
        except Exception as e:  # noqa: BLE001
            errors.append(f"attachment_agent: {e}")
    llm_ms = int((time.monotonic() - t1) * 1000)

    attachments, classified, warnings = build_items(raw_files, texts, llm_types)
    errors.extend(warnings)
    return {
        "attachments": attachments,
        "extracted": {
            "documents": [f["name"] for f in raw_files],
            "ocrDocuments": [r.get("name") for r in ocr_results if r.get("text")],
            "llmDocuments": [f["name"] for f in raw_files],
            "sessionId": (session or {}).get("request_id"),
            "classified": classified,
        },
        "stats": {"ocr_latency_ms": ocr_ms, "llm_latency_ms": llm_ms, "total_latency_ms": ocr_ms + llm_ms},
        "errors": errors,
    }
