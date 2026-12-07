"""Đính kèm [Bộ VHTTDL] Thủ tục cấp Chứng chỉ hành nghề bảo quản, tu bổ, phục hồi di tích (1.001822, QT-09).

Cổng `dichvucong.bvhttdl.gov.vn` — form và bảng thành phần hồ sơ CHUNG trang `/nop-ho-so`. Bảng có 3 dòng, mỗi
dòng một `<app-upload-flie-multi>` (input file multiple) → engine FE `fixed-slot`, dò ô THEO CHỮ của dòng
(sectionHeader + slotKeywords) như thủ tục quảng cáo băng-rôn:

  0 : (1) Đơn đề nghị cấp CCHN … theo Mẫu số 51                                   — Bản chính 1
  1 : (2) Bản sao chứng thực CCHN thiết kế quy hoạch xây dựng / thiết kế xây dựng /
          giám sát thi công, bằng tốt nghiệp đại học trở lên chuyên ngành liên quan  — Bản sao 1
  2 : (3) Ít nhất 02 ảnh màu khổ 4 cm x 6 cm                                        — Bản chính 1

Dòng (2) nhận CHUNG CCHN xây dựng + CCHN kiến trúc + bằng đại học + chứng chỉ bồi dưỡng; dòng (3) nhận cả hai
ảnh — các tệp cùng dòng chung `slotKey` để engine gom vào một lần gán input `multiple`.

⚑ CHỨNG CHỈ BỒI DƯỠNG không có dòng riêng trong bảng. Ánh xạ của BA đặt nó ở mục "Hồ sơ gửi kèm" (vùng kéo thả
ngoài bảng, engine fixed-slot không với tới, chưa có DOM để làm) → xếp vào dòng (2) như bản mapping Excel ("tạm
xếp vào đây"), không để sót tệp (trace req_ddac8c0e0653). CCCD không có dòng riêng → cũng
vào dòng (2), không bỏ sót tệp. Tệp chưa nhận ra loại → dòng (2) kèm cảnh báo.

⚑ ẢNH 4x6 không có chữ nên OCR rỗng → nhận tất định (tệp ảnh/PDF gần như không có chữ, không tính dấu chữ ký
số), không chờ LLM.
"""

import asyncio
import re
import time
import unicodedata
from pathlib import PurePath
from typing import Any

from app.config import settings
from app.process.schemas import FileItem
from app.services.llm import client

from .prompt import SYSTEM_PROMPT, build_user_prompt

_OCR_TYPES = {"image/jpeg", "image/png", "image/jpg", "application/pdf"}

_T_DON = "don_de_nghi"
_T_CCHN_XD = "cchn_xay_dung"
_T_CCHN_KT = "cchn_kien_truc"
_T_VAN_BANG = "van_bang"
_T_BOI_DUONG = "chung_chi_boi_duong"
_T_ANH = "anh_the"
_T_CCCD = "cccd"
_T_OTHER = "other"

_SLOT_DON, _SLOT_BAN_SAO, _SLOT_ANH = 0, 1, 2

_SLOT_TEXTS = {
    _SLOT_DON: "Đơn đề nghị cấp Chứng chỉ hành nghề bảo quản, tu bổ, phục hồi di tích theo Mẫu số 51",
    _SLOT_BAN_SAO: (
        "Bản sao có chứng thực Chứng chỉ hành nghề thiết kế quy hoạch xây dựng, hành nghề thiết kế xây dựng, hành "
        "nghề giám sát thi công xây dựng, bằng tốt nghiệp đại học trở lên"
    ),
    _SLOT_ANH: "Ít nhất 02 ảnh màu khổ 4 cm x 6 cm",
}
_LOAI_BAN = {_SLOT_DON: "Bản chính", _SLOT_BAN_SAO: "Bản sao", _SLOT_ANH: "Bản chính"}

# Engine khoanh các dòng dưới tiêu đề bảng rồi khớp cụm chữ riêng của từng dòng (đã fold dấu). Cụm không lặp ở
# dòng khác: dòng (2) cũng có chữ "đề nghị cấp Chứng chỉ hành nghề bảo quản" nhưng không có "mẫu số 51".
_BANG_HEADER = "Thành phần hồ sơ"
_SLOT_KEYWORDS = {
    _SLOT_DON: ["mau so 51"],
    _SLOT_BAN_SAO: ["bang tot nghiep dai hoc"],
    _SLOT_ANH: ["anh mau kho 4"],
}

_ROUTES: dict[str, int] = {
    _T_DON: _SLOT_DON,
    _T_CCHN_XD: _SLOT_BAN_SAO,
    _T_CCHN_KT: _SLOT_BAN_SAO,
    _T_VAN_BANG: _SLOT_BAN_SAO,
    _T_BOI_DUONG: _SLOT_BAN_SAO,
    _T_ANH: _SLOT_ANH,
    # CCCD không có dòng riêng → dòng (2) như giấy tờ lạ, không bỏ sót tệp.
    _T_CCCD: _SLOT_BAN_SAO,
}
_DISPLAY = {
    _T_DON: "Đơn đề nghị cấp chứng chỉ hành nghề Mẫu số 51",
    _T_CCHN_XD: "Chứng chỉ hành nghề hoạt động xây dựng",
    _T_CCHN_KT: "Bản sao Chứng chỉ hành nghề kiến trúc",
    _T_VAN_BANG: "Bản sao bằng tốt nghiệp đại học",
    _T_BOI_DUONG: "Chứng chỉ bồi dưỡng bảo quản, tu bổ di tích",
    _T_ANH: "Ảnh màu 4 cm x 6 cm",
    _T_CCCD: "Căn cước công dân",
}
_ALLOWED = set(_ROUTES) | {_T_OTHER}
_SLOT_GIAY_TO_LA = _SLOT_BAN_SAO

# Tệp ảnh/PDF có ít hơn ngần này ký tự chữ-số sau OCR coi như ảnh chân dung (ảnh 4x6 không có chữ).
_PHOTO_MAX_TEXT_CHARS = 30
# PDF ảnh đã ký số: OCR chỉ đọc ra dấu chữ ký ("Ký bởi/Ký hiệu: …", "Ngày ký: …", giờ ký) cùng vài mảnh tên cơ
# quan vỡ chữ — bỏ các dòng đó rồi đếm phần còn lại với ngưỡng nới cho mảnh tên cơ quan (có ảnh 4x6
# ký số ra ~100 ký tự → xếp nhầm dòng 2). Giấy tờ ký số thật có hàng trăm ký tự nên không lọt.
_SIGNED_PHOTO_MAX_TEXT_CHARS = 60
_SIGNATURE_LINE_RE = re.compile(
    r"^(ky boi|ky hieu|ngay ky|ky ngay|thoi gian ky|signed by)\b|\d{1,2}:\d{2}(:\d{2})?|\d{1,2}[-/]\d{1,2}[-/]\d{4}"
)


# Cổng cắt / từ chối tên tệp từ 50 ký tự tính cả ".pdf"; ngoặc, "/" và dấu chấm làm hỏng tên tệp tải lên.
_TITLE_MAX = 45


def _clip_title(value: Any) -> str:
    text = " ".join(re.sub(r"[()\[\]{}.]", " ", str(value or "")).replace("/", "-").split()).strip(" -,;:")
    if len(text) > _TITLE_MAX:
        text = text[:_TITLE_MAX + 1].rsplit(" ", 1)[0][:_TITLE_MAX]
    return text


def _other_name(file_name: str, title: Any = "") -> str:
    """Tên giấy chưa rõ loại: tiêu đề LLM đọc trên giấy; không có thì tên tệp bỏ đuôi (đã làm sạch)."""
    title = re.sub(r"\.(pdf|jpe?g|png|heic|docx?)\s*$", "", str(title or ""), flags=re.IGNORECASE)
    return _clip_title(title) or _clip_title(PurePath(file_name).stem) or "Giấy tờ kèm theo"


def _numbered(name: str, number: int) -> str:
    """Thêm hậu tố số, cắt tên ở ranh giới chữ để cả tên vẫn ≤45 ký tự."""
    suffix = f" {number}"
    if len(name) + len(suffix) > _TITLE_MAX:
        name = name[:_TITLE_MAX - len(suffix) + 1].rsplit(" ", 1)[0][:_TITLE_MAX - len(suffix)].rstrip(" ,;:-")
    return f"{name}{suffix}"


def _dedupe_names(items: list[dict]) -> None:
    """Engine đặt tên tệp tải lên theo documentName và chống trùng theo tên trong từng ô → trùng đánh số " 2"."""
    seen: dict[tuple[int, str], int] = {}
    for item in items:
        key = (item["slotIndex"], item["documentName"])
        seen[key] = seen.get(key, 0) + 1
        if seen[key] > 1:
            item["documentName"] = _numbered(item["documentName"], seen[key])


def _fold(value: Any) -> str:
    text = unicodedata.normalize("NFD", str(value or ""))
    text = "".join(ch for ch in text if unicodedata.category(ch) != "Mn")
    return re.sub(r"\s+", " ", text.replace("Đ", "D").replace("đ", "d")).strip().lower()


def _canon(value: Any) -> str:
    return re.sub(r"[_\-\s]+", "_", _fold(value)).strip("_")


def _normalize_doc_type(value: Any) -> str:
    canon = _canon(value)
    return next((t for t in _ALLOWED if canon == _canon(t)), _T_OTHER)


def _looks_like_photo(file: dict, text: str) -> bool:
    kind = str(file.get("type") or "").lower()
    if not (kind.startswith("image/") or kind == "application/pdf"):
        return False
    all_lines = (text or "").splitlines()
    lines = [line for line in all_lines if not _SIGNATURE_LINE_RE.search(_fold(line))]
    limit = _SIGNED_PHOTO_MAX_TEXT_CHARS if len(lines) < len(all_lines) else _PHOTO_MAX_TEXT_CHARS
    return len(re.sub(r"[\W_]+", "", "".join(lines))) < limit


async def _classify_one(document: dict[str, Any]) -> tuple[int, str, str]:
    index = int(document["index"])
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": build_user_prompt(
            [{"index": index, "text": str(document.get("text") or "")[:14000]}]
        )},
    ]
    raw = await client.chat(messages, max_tokens=300, enable_thinking=settings.agent_reasoning)
    parsed = client.extract_json_block(raw)
    first = next(iter(parsed.get("documents", []) or []), {})
    return index, _normalize_doc_type(first.get("docType") or first.get("type")), str(first.get("tenGiay") or "").strip()


async def _classify_with_llm(documents: list[dict[str, Any]], errors: list[str],
                             titles: dict[int, str] | None = None) -> dict[int, str]:
    outcomes = await asyncio.gather(*(_classify_one(d) for d in documents), return_exceptions=True)
    result: dict[int, str] = {}
    for document, outcome in zip(documents, outcomes, strict=True):
        if isinstance(outcome, BaseException):
            errors.append(f"attachment_agent file {document.get('index')}: {outcome}")
            continue
        result[outcome[0]] = outcome[1]
        if titles is not None and outcome[2]:
            titles[outcome[0]] = outcome[2]
    return result


def build_plan_items(
    files: list[dict], llm_types: dict[int, str] | None = None, llm_titles: dict[int, str] | None = None,
) -> tuple[list[dict], list[str], list[dict]]:
    """`llm_types[index]` = docType. Tệp ảnh 4x6 đã được planner gán sẵn `anh_the`."""
    llm_types = llm_types or {}
    llm_titles = llm_titles or {}
    attachments: list[dict] = []
    classified: list[dict] = []
    la: list[str] = []
    seen: set[str] = set()

    for index, file in enumerate(files):
        file_name = str(file.get("name") or f"file-{index + 1}")
        doc_type = llm_types.get(index, _T_OTHER)
        if doc_type not in _ALLOWED:
            doc_type = _T_OTHER
        source = "llm" if index in llm_types else "default"
        seen.add(doc_type)


        slot = _ROUTES.get(doc_type, _SLOT_GIAY_TO_LA)
        if doc_type == _T_OTHER:
            la.append(file_name)
        attachments.append({
            "fileIndex": index,
            "fileName": file_name,
            "documentName": _DISPLAY.get(doc_type) or _other_name(file_name, llm_titles.get(index)),
            "componentName": _SLOT_TEXTS[slot],
            "loaiBan": _LOAI_BAN[slot],
            "target": "fixed-slot",
            "needsAddComponent": False,
            # slotKey theo DÒNG: các tệp cùng dòng phải chung key để engine gom vào một lần gán input.
            "slotKey": f"cchn_di_tich_row_{slot}",
            "slotIndex": slot,
            "slotName": _SLOT_TEXTS[slot],
            "sectionHeader": _BANG_HEADER,
            "slotKeywords": _SLOT_KEYWORDS[slot],
            "detectedType": doc_type,
        })
        classified.append({"fileName": file_name, "docType": doc_type, "source": source, "slotIndex": slot})

    by_slot: dict[int, int] = {}
    for item in attachments:
        by_slot[item["slotIndex"]] = by_slot.get(item["slotIndex"], 0) + 1

    _dedupe_names(attachments)
    warnings: list[str] = []
    if la:
        warnings.append(
            "Chưa nhận ra loại giấy tờ, đã đưa vào dòng (2) bản sao chứng chỉ/văn bằng (trang không có ô giấy tờ "
            f"khác): {', '.join(la)} — cán bộ đối chiếu lại, bỏ tệp nếu nơi tiếp nhận không yêu cầu."
        )
    if _SLOT_DON not in by_slot:
        warnings.append("Chưa thấy ĐƠN ĐỀ NGHỊ (Mẫu số 51) — thành phần bắt buộc, cán bộ bổ sung trước khi nộp.")
    if not seen & {_T_CCHN_XD, _T_CCHN_KT, _T_VAN_BANG}:
        warnings.append(
            "Chưa thấy bản sao CHỨNG CHỈ HÀNH NGHỀ xây dựng/kiến trúc hoặc BẰNG TỐT NGHIỆP đại học — thành phần "
            "bắt buộc (2), cán bộ bổ sung."
        )
    so_anh = by_slot.get(_SLOT_ANH, 0)
    if so_anh < 2:
        warnings.append(
            f"Thành phần (3) cần ít nhất 02 ảnh màu 4 cm x 6 cm, hồ sơ mới có {so_anh} ảnh — tải thêm ảnh rồi đính lại."
        )
    return attachments, warnings, classified


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    del options
    raw_files = [{"name": f.name, "type": f.type, "dataUrl": f.dataUrl} for f in files]
    ocr_pairs = [(index, file) for index, file in enumerate(raw_files) if file.get("type") in _OCR_TYPES]
    errors: list[str] = []

    from app.services import ocr

    started = time.monotonic()
    ocr_results = await ocr.ocr_per_file([file for _, file in ocr_pairs]) if ocr_pairs else []
    ocr_ms = int((time.monotonic() - started) * 1000)

    # Kết quả OCR khớp THỨ TỰ đầu vào — hai ảnh 4x6 giống hệt nhau vẫn là hai tệp, không map theo tên.
    llm_types: dict[int, str] = {}
    llm_titles: dict[int, str] = {}
    llm_documents: list[dict[str, Any]] = []
    for (index, file), result in zip(ocr_pairs, ocr_results):
        text = str(result.get("text") or "")
        if result.get("error"):
            errors.append(f"OCR {result.get('name')}: {result['error']}")
        # Ảnh 4x6 không có chữ → nhận tất định. Tệp OCR lỗi thì KHÔNG coi là ảnh (có thể là đơn).
        elif _looks_like_photo(file, text):
            llm_types[index] = _T_ANH
            continue
        if text.strip():
            llm_documents.append({"index": index, "text": text})

    started = time.monotonic()
    if llm_documents:
        llm_types.update(await _classify_with_llm(llm_documents, errors, llm_titles))
    llm_ms = int((time.monotonic() - started) * 1000)

    attachments, warnings, classified = build_plan_items(raw_files, llm_types, llm_titles)
    errors.extend(warnings)
    return {
        "attachments": attachments,
        "extracted": {
            "documents": [f["name"] for f in raw_files],
            "llmDocuments": [raw_files[d["index"]]["name"] for d in llm_documents],
            "classified": classified,
            "sessionId": (session or {}).get("request_id"),
        },
        "stats": {"ocr_latency_ms": ocr_ms, "llm_latency_ms": llm_ms, "total_latency_ms": ocr_ms + llm_ms},
        "errors": errors,
    }
