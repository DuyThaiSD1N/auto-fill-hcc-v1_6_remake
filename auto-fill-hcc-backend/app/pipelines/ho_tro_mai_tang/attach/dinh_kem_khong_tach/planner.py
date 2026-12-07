"""Đính kèm cho thủ tục Hỗ trợ chi phí mai táng.

Khác với chứng thực (ví giấy tờ + thêm thành phần mới), form của thủ tục này chỉ còn MỘT dòng thành phần hồ sơ
(Tờ khai). Nhiệm vụ ở đây là OCR + phân loại mỗi file theo 3 loại giấy (để đặt tên) rồi trả "fixed-slot" plan đính
MỌI file vào dòng Tờ khai. Giấy không thuộc 3 loại (CCCD, sổ hộ khẩu…) → tên theo tiêu đề LLM đọc trên giấy (không
có thì tên tệp); không bỏ tệp nào, không cảnh báo vì mọi tệp cùng một dòng.

LLM quyết định loại giấy tờ. Luật dò chữ (`detect_slot_key`) CHỈ dự phòng cho file LLM không trả lời (lỗi/thiếu),
không bao giờ đè kết quả LLM: giấy chỉ NHẮC số căn cước (quyết định thôi hưởng, trích lục khai tử) hay có chữ
"Mẫu số 04" từng bị luật dò chữ bỏ nhầm / xếp nhầm dòng dù LLM nhận đúng.
"""
import re
import time
from pathlib import Path
from typing import Any

from app.config import settings
from app.pipelines._shared import fold as _fold
from app.pipelines.ho_tro_mai_tang.attach.dinh_kem_khong_tach import prompt
from app.process.schemas import FileItem
from app.services.llm import client

_OCR_TYPES = {"image/jpeg", "image/png", "image/jpg", "application/pdf"}

# 3 loại giấy LLM phân loại; dòng đính trên form luôn là SLOTS[0] (Tờ khai).
SLOTS: list[dict] = [
    {
        "slotKey": "to_khai_mai_tang",
        "slotIndex": 0,
        "slotName": "Tờ khai đề nghị hỗ trợ chi phí mai táng (Mẫu số 04)",
        "detectedType": "Tờ khai đề nghị hỗ trợ chi phí mai táng",
    },
    {
        "slotKey": "giay_chung_tu",
        "slotIndex": 1,
        "slotName": "Bản sao giấy chứng tử hoặc giấy báo tử của đối tượng",
        "detectedType": "Giấy chứng tử, trích lục khai tử",
    },
    {
        "slotKey": "quyet_dinh_thoi_huong",
        "slotIndex": 2,
        "slotName": "Bản sao quyết định/danh sách thôi hưởng trợ cấp BHXH",
        "detectedType": "Quyết định thôi hưởng trợ cấp",
    },
]
_SLOT_BY_KEY = {s["slotKey"]: s for s in SLOTS}
# Tên thành tên tệp khi FE dựng file: cổng cắt / từ chối từ 50 ký tự tính cả ".pdf".
_MAX_NAME = 45


def detect_slot_key(text: str, file_name: str = "") -> str:
    """Dự phòng khi LLM không trả lời cho file này: phân loại bằng rule trên OCR text; trả slotKey hoặc "".

    Thứ tự ưu tiên QUAN TRỌNG: tờ khai Mẫu 04 thường liệt kê "giấy chứng tử" trong phần
    hồ sơ kèm theo, nên phải nhận diện tờ khai (theo tiêu đề riêng) TRƯỚC giấy chứng tử,
    nếu không tờ khai sẽ bị xếp nhầm vào ô chứng tử.
    """
    haystack = _fold((text or "") + "\n" + (file_name or ""))
    if not haystack:
        return ""
    # 1. Tờ khai/đơn đề nghị hỗ trợ chi phí mai táng — tín hiệu tiêu đề riêng, trích lục khai tử độc lập KHÔNG bao
    #    giờ chứa cụm "đề nghị hỗ trợ chi phí mai táng" (còn "Mẫu số 04" thì trích lục khai tử cũng có).
    if (
        "de nghi ho tro chi phi mai tang" in haystack
        or "ho tro chi phi mai tang" in haystack
        or "to khai de nghi ho tro" in haystack
    ):
        return "to_khai_mai_tang"
    # 2. Quyết định/danh sách thôi hưởng trợ cấp.
    if "thoi huong" in haystack and ("tro cap" in haystack or "bao hiem xa hoi" in haystack):
        return "quyet_dinh_thoi_huong"
    # 3. Giấy chứng tử/báo tử/trích lục khai tử (tài liệu độc lập).
    if (
        "trich luc khai tu" in haystack
        or "giay chung tu" in haystack
        or "giay bao tu" in haystack
    ):
        return "giay_chung_tu"
    return ""


def _slot_from_llm_type(value: str) -> str:
    text = _fold(value or "")
    if not text or text == "other":
        return ""
    if "chung tu" in text or "bao tu" in text or "khai tu" in text:
        return "giay_chung_tu"
    if "thoi huong" in text:
        return "quyet_dinh_thoi_huong"
    if "mai tang" in text or "to khai" in text:
        return "to_khai_mai_tang"
    return _SLOT_BY_KEY.get(value, {}).get("slotKey", "") if value in _SLOT_BY_KEY else ""


def _clean_title(value: str, limit: int = _MAX_NAME) -> str:
    """Tên ô tài liệu: ≤45 ký tự, bỏ đuôi tệp, ngoặc, "/", dấu chấm (cổng hiểu nhầm đuôi tệp / thư mục); cắt ở ranh
    giới chữ."""
    text = re.sub(r"\.(pdf|jpe?g|png|docx?)\s*$", "", str(value or ""), flags=re.I)
    text = re.sub(r"\s+", " ", re.sub(r"[()\[\]{}/.\\_]+", " ", text)).strip(" -,")
    if len(text) > limit:
        text = text[:limit + 1].rsplit(" ", 1)[0][:limit]
    return text.strip(" -,")


async def _classify_documents_with_llm(documents: list[dict[str, Any]],
                                       titles: dict[int, str] | None = None) -> dict[int, str]:
    """index → slotKey; "" = LLM trả lời là giấy khác (other). File LLM không trả lời thì vắng mặt. `titles` (nếu
    truyền) nhận tiêu đề LLM đọc trên giấy."""
    if not documents:
        return {}
    messages = [
        {"role": "system", "content": prompt.SYSTEM_PROMPT},
        {"role": "user", "content": prompt.build_user_prompt(documents)},
    ]
    raw = await client.chat(messages, max_tokens=400, enable_thinking=settings.agent_reasoning)
    parsed = client.extract_json_block(raw)
    out: dict[int, str] = {}
    for item in parsed.get("documents", []):
        try:
            idx = int(item.get("index"))
        except Exception:  # noqa: BLE001
            continue
        out[idx] = _slot_from_llm_type(str(item.get("type") or ""))
        title = _clean_title(item.get("tenGiay") or item.get("title"))
        if titles is not None and title:
            titles[idx] = title
    return out


def build_plan_items(
    files: list[dict],
    ocr_results: list[dict],
    llm_slots: dict[int, str] | None = None,
    llm_titles: dict[int, str] | None = None,
) -> tuple[list[dict], list[str]]:
    llm_slots = llm_slots or {}
    llm_titles = llm_titles or {}
    by_name = {item.get("name"): item for item in ocr_results}
    items: list[dict] = []
    used: set[str] = set()

    for idx, file in enumerate(files):
        file_name = str(file.get("name") or f"file-{idx + 1}")
        ocr_item = by_name.get(file_name, {})
        text = str(ocr_item.get("text") or "")
        # "" từ LLM = giấy khác (CCCD, sổ hộ khẩu…); rule chỉ chạy khi LLM không trả lời file này.
        slot_key = llm_slots[idx] if idx in llm_slots else detect_slot_key(text, file_name)
        doc_type = _SLOT_BY_KEY.get(slot_key)
        is_extra = doc_type is None
        # Không thuộc 3 loại → tiêu đề LLM đọc trên giấy; LLM không trả tiêu đề mới dùng tên tệp (bỏ đuôi).
        extra_name = llm_titles.get(idx) or _clean_title(Path(file_name).stem) or SLOTS[0]["detectedType"]
        # Cổng (mã 1.116910, dùng chung cả nước) chỉ còn MỘT dòng thành phần là Tờ khai: dòng chứng tử / quyết định
        # không có trên form nên extension bỏ tệp. Mọi tệp đính dòng Tờ khai; extension gộp theo slotKey nên các tệp
        # phải mang chung slotKey của dòng đó. Loại giấy vẫn giữ ở documentName / detectedType.
        slot = SLOTS[0]
        # Một dòng duy nhất: hai tệp cùng tên bị extension coi là đã đính → " 2", " 3", tổng vẫn ≤45.
        base = extra_name if is_extra else doc_type["detectedType"]
        name, n = base, 2
        while _fold(name) in used:
            name, n = f"{_clean_title(base, _MAX_NAME - len(f' {n}'))} {n}", n + 1
        used.add(_fold(name))
        items.append(
            {
                "fileIndex": idx,
                "fileName": file_name,
                "documentName": name,
                "componentName": slot["slotName"],
                "target": "fixed-slot",
                "needsAddComponent": False,
                "detectedType": "other" if is_extra else doc_type["detectedType"],
                "slotKey": slot["slotKey"],
                "slotIndex": slot["slotIndex"],
                "slotName": slot["slotName"],
            }
        )
    return items, []


async def plan(
    files: list[FileItem],
    options: dict | None = None,
    session: dict | None = None,
) -> dict:
    """Entry point đính kèm cho ho-tro-mai-tang (gọi qua registry.get_attach_pipeline)."""
    _ = session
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
    llm_docs: list[dict[str, Any]] = []
    for idx, f in enumerate(raw_files):
        text = str(ocr_by_name.get(f.get("name"), {}).get("text") or "")
        if text.strip():
            llm_docs.append({"index": idx, "fileName": f.get("name"), "text": text})

    t1 = time.monotonic()
    llm_slots: dict[int, str] = {}
    llm_titles: dict[int, str] = {}
    if llm_docs:
        try:
            llm_slots = await _classify_documents_with_llm(llm_docs, llm_titles)
        except Exception as e:  # noqa: BLE001
            errors.append(f"attachment_agent: {e}")
    llm_ms = int((time.monotonic() - t1) * 1000)

    attachments, warnings = build_plan_items(raw_files, ocr_results, llm_slots, llm_titles)
    errors.extend(warnings)
    skipped_ocr = [f["name"] for f in raw_files if f.get("type") not in _OCR_TYPES]

    return {
        "attachments": attachments,
        "extracted": {
            "documents": [f["name"] for f in raw_files],
            "ocrDocuments": [r.get("name") for r in ocr_results if r.get("text")],
            "llmDocuments": [doc["fileName"] for doc in llm_docs],
            "skippedOcr": skipped_ocr,
            "slots": [s["slotName"] for s in SLOTS],
        },
        "stats": {
            "ocr_latency_ms": ocr_ms,
            "llm_latency_ms": llm_ms,
            "total_latency_ms": ocr_ms + llm_ms,
        },
        "errors": errors,
    }
