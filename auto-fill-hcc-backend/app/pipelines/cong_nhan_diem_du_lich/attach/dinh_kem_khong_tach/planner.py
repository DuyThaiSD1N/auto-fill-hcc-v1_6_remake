"""Đính kèm [Bộ VHTTDL] Công nhận điểm du lịch (1.004528) — chế độ KHÔNG tách.

Cổng `dichvucong.bvhttdl.gov.vn` — form và bảng thành phần hồ sơ NẰM CHUNG trang `/nop-ho-so`. Bảng có 2 dòng, mỗi dòng
một `<app-upload-flie-multi>` (nhận nhiều tệp) → engine FE `fixed-slot` (slotIndex = thứ tự input file):

  0 : (1) Đơn đề nghị công nhận điểm du lịch (Mẫu số 01 Phụ lục II, TT 06/2017/TT-BVHTTDL)   (Bản chính)
  1 : (2) Bản thuyết minh về điều kiện công nhận điểm du lịch                               (Bản chính)

Ảnh ánh xạ của file mapping: hồ sơ mẫu là MỘT tệp PDF 5 trang (trang 1 Đơn, trang 2–5 Bản thuyết minh) → không tách thì
đính CHUNG tệp đó vào cả 2 dòng. Luật: tệp chứa đủ cả hai giấy (LLM trả alsoTypes / tiêu đề Bản thuyết minh nằm sau Đơn
trên OCR) mà dòng kia chưa có tệp riêng → đính nguyên tệp thêm vào dòng kia.

⚑ TRANG KHÔNG CÓ DÒNG "GIẤY TỜ KHÁC": CCCD vào dòng Đơn; giấy minh chứng chưa rõ loại (bản đồ ranh giới, GCN ATTP…) vào
dòng Bản thuyết minh kèm cảnh báo. Trang "Chi tiết thủ tục hành chính" / giấy thủ tục khác → không đính.

Phân loại: LLM trước; LLM không trả (lỗi / OCR rỗng) thì dự phòng theo tiêu đề trên OCR, cuối cùng theo tên tệp.
"""

import asyncio
import re
import time
import unicodedata
from pathlib import PurePath
from typing import Any

from app.config import settings
from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.planner import _pdf_bytes, _so_trang_pdf
from app.process.schemas import FileItem
from app.services.llm import client

from .prompt import SYSTEM_PROMPT, build_user_prompt

_OCR_TYPES = {"image/jpeg", "image/png", "image/jpg", "application/pdf"}
_BAN_CHINH = "Bản chính"
_CLASSIFY_PAGES = 6

T_DON = "don_de_nghi"
T_TM = "thuyet_minh"
T_CCCD = "cccd"
T_KHONG_LQ = "khong_lien_quan"
T_OTHER = "other"

ROW_DON, ROW_TM = 0, 1
SLOT_TEXTS = {
    ROW_DON: "(1) Đơn đề nghị công nhận điểm du lịch (Mẫu số 01 Phụ lục II ban hành kèm theo Thông tư số "
             "06/2017/TT-BVHTTDL ngày 15 tháng 12 năm 2017)",
    ROW_TM: "(2) Bản thuyết minh về điều kiện công nhận điểm du lịch",
}
ROW_LOAI_BAN = {ROW_DON: _BAN_CHINH, ROW_TM: _BAN_CHINH}
ROW_DISPLAY = {
    ROW_DON: "Đơn đề nghị công nhận điểm du lịch",
    ROW_TM: "Bản thuyết minh điều kiện công nhận",
}

ROUTES: dict[str, int] = {T_DON: ROW_DON, T_CCCD: ROW_DON, T_TM: ROW_TM, T_OTHER: ROW_TM}
DISPLAY = {T_DON: ROW_DISPLAY[ROW_DON], T_TM: ROW_DISPLAY[ROW_TM], T_CCCD: "Căn cước công dân"}
_ALLOWED = set(ROUTES) | {T_KHONG_LQ}

# Dự phòng khi LLM không trả: dấu hiệu trên tiêu đề (chữ đã bỏ dấu), dấu hiệu xuất hiện SỚM NHẤT thắng.
_TM_TITLE = r"ban thuyet minh\W+ve dieu kien cong nhan"
_DAU_HIEU: tuple[tuple[str, str], ...] = (
    (r"don de nghi\W+cong nhan\W+diem du lich", T_DON),
    (_TM_TITLE, T_TM),
    (r"chi tiet thu tuc hanh chinh", T_KHONG_LQ),
    (r"can cuoc", T_CCCD),
)
_HEAD_CHARS = 1500

# Dự phòng cuối: tên tệp (chữ bỏ dấu, bỏ ký tự ngăn cách) — vd "Ho so cong nhan diem du lich.pdf" (bộ gộp, Đơn đứng đầu).
_TEN_TEP: tuple[tuple[str, str], ...] = (
    ("chitietthutuc", T_KHONG_LQ),
    ("thuyetminh", T_TM),
    ("dondenghi", T_DON),
    ("hosocongnhandiem", T_DON),
    ("cancuoc", T_CCCD),
    ("cccd", T_CCCD),
)

_TITLE_MAX = 45


def _fold(value: Any) -> str:
    text = unicodedata.normalize("NFD", str(value or ""))
    text = "".join(ch for ch in text if unicodedata.category(ch) != "Mn")
    text = text.replace("Đ", "D").replace("đ", "d")
    return re.sub(r"\s+", " ", text).strip().lower()


def _canon(value: Any) -> str:
    return re.sub(r"[_\-\s]+", "_", _fold(value)).strip("_")


def _clip_title(value: Any) -> str:
    text = " ".join(re.sub(r"[()\[\]{}.]", " ", str(value or "")).replace("/", "-").split()).strip(" -,;:")
    if len(text) > _TITLE_MAX:
        text = text[:_TITLE_MAX + 1].rsplit(" ", 1)[0][:_TITLE_MAX]
    return text


def _other_name(file_name: str, title: Any = "") -> str:
    title = re.sub(r"\.(pdf|jpe?g|png|heic|docx?)\s*$", "", str(title or ""), flags=re.IGNORECASE)
    return _clip_title(title) or _clip_title(PurePath(file_name).stem) or "Giấy tờ kèm theo"


def _numbered(name: str, number: int) -> str:
    suffix = f" {number}"
    if len(name) + len(suffix) > _TITLE_MAX:
        name = name[:_TITLE_MAX - len(suffix) + 1].rsplit(" ", 1)[0][:_TITLE_MAX - len(suffix)].rstrip(" ,;:-")
    return f"{name}{suffix}"


def _dedupe_names(items: list[dict]) -> None:
    """Engine đặt tên tệp tải lên theo documentName, chống trùng trong từng ô → trùng thì đánh số " 2"."""
    seen: dict[tuple[int, str], int] = {}
    for item in items:
        key = (item["slotIndex"], item["documentName"])
        seen[key] = seen.get(key, 0) + 1
        if seen[key] > 1:
            item["documentName"] = _numbered(item["documentName"], seen[key])


def normalize_doc_type(value: Any) -> str:
    canon = _canon(value)
    for doc_type in _ALLOWED:
        if canon == _canon(doc_type):
            return doc_type
    return T_OTHER


def _normalize_also(values: Any, primary: str) -> list[str]:
    if not isinstance(values, list):
        return []
    out: list[str] = []
    for value in values:
        doc_type = normalize_doc_type(value)
        if doc_type in (T_DON, T_TM) and doc_type != primary and doc_type not in out:
            out.append(doc_type)
    return out


def loai_theo_tieu_de(text: str) -> str | None:
    head = _fold(text)[:_HEAD_CHARS]
    best: tuple[int, str] | None = None
    for pattern, doc_type in _DAU_HIEU:
        match = re.search(pattern, head)
        if match and (best is None or match.start() < best[0]):
            best = (match.start(), doc_type)
    return best[1] if best else None


def gop_theo_tieu_de(text: str, primary: str) -> list[str]:
    """Đơn đứng đầu mà phía sau có tiêu đề Bản thuyết minh → tệp gộp cả hai giấy (Bản thuyết minh chỉ NHẮC Đơn trong
    dòng "Kèm theo Đơn đề nghị…" nên chiều ngược lại không suy)."""
    return [T_TM] if primary == T_DON and re.search(_TM_TITLE, _fold(text)) else []


def gop_theo_ten_tep(file: dict, primary: str) -> list[str]:
    """OCR / LLM đều chết: tệp tên "Hồ sơ …" NHIỀU TRANG nhận là Đơn = bộ gộp Đơn + Bản thuyết minh (hồ sơ mẫu)."""
    compact = re.sub(r"[^a-z0-9]", "", _fold(PurePath(str(file.get("name") or "")).stem))
    if primary != T_DON or not compact.startswith("hoso"):
        return []
    return [T_TM] if (_so_trang_pdf(_pdf_bytes(file)) or 1) > 1 else []


def loai_theo_ten_tep(file_name: str) -> str | None:
    compact = re.sub(r"[^a-z0-9]", "", _fold(PurePath(file_name).stem))
    return next((doc_type for key, doc_type in _TEN_TEP if key in compact), None)


async def _classify_one(document: dict[str, Any]) -> tuple[int, str, list[str], str]:
    index = int(document.get("index"))
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": build_user_prompt([{"index": index, "text": str(document.get("text") or "")[:14000]}])},
    ]
    raw = await client.chat(messages, max_tokens=300, enable_thinking=settings.agent_reasoning)
    parsed = client.extract_json_block(raw)
    first = next(iter(parsed.get("documents", []) or []), {})
    if not (first.get("docType") or first.get("type")):
        raise ValueError("LLM không trả docType")
    doc_type = normalize_doc_type(first.get("docType") or first.get("type"))
    return index, doc_type, _normalize_also(first.get("alsoTypes"), doc_type), str(first.get("tenGiay") or "").strip()


async def _classify_with_llm(
    documents: list[dict[str, Any]],
    errors: list[str] | None = None,
    titles: dict[int, str] | None = None,
) -> dict[int, tuple[str, list[str]]]:
    if not documents:
        return {}
    outcomes = await asyncio.gather(*(_classify_one(d) for d in documents), return_exceptions=True)
    result: dict[int, tuple[str, list[str]]] = {}
    for document, outcome in zip(documents, outcomes, strict=True):
        if isinstance(outcome, BaseException):
            if errors is not None:
                errors.append(f"attachment_agent file {document.get('index')}: {outcome}")
            continue
        index, doc_type, also, title = outcome
        result[index] = (doc_type, also)
        if titles is not None and title:
            titles[index] = title
    return result


def _item(index: int, file_name: str, slot_index: int, document_name: str, doc_type: str) -> dict:
    return {
        "fileIndex": index,
        "fileName": file_name,
        "documentName": document_name,
        "componentName": SLOT_TEXTS[slot_index],
        "loaiBan": ROW_LOAI_BAN[slot_index],
        "target": "fixed-slot",
        "needsAddComponent": False,
        # Cố ý không trùng FIXED_SLOT_KEYWORDS của extension để FE đi thẳng theo slotIndex.
        "slotKey": f"cndl_{doc_type}",
        "slotIndex": slot_index,
        "slotName": SLOT_TEXTS[slot_index],
        "detectedType": doc_type,
    }


def build_plan_items(
    files: list[dict],
    texts: dict[int, str] | None = None,
    llm_types: dict[int, tuple[str, list[str]] | str] | None = None,
    llm_titles: dict[int, str] | None = None,
) -> tuple[list[dict], list[str], list[dict]]:
    texts = texts or {}
    llm_types = llm_types or {}
    llm_titles = llm_titles or {}

    attachments: list[dict] = []
    warnings: list[str] = []
    classified: list[dict] = []
    seen_data: dict[str, str] = {}
    resolved: list[tuple[int, str, str, list[str]]] = []

    for index, file in enumerate(files):
        file_name = str(file.get("name") or f"file-{index + 1}")
        data = str(file.get("dataUrl") or "")
        if data and data in seen_data:
            warnings.append(f"Tệp '{file_name}' trùng nội dung với '{seen_data[data]}' — chỉ đính một lần.")
            classified.append({"fileName": file_name, "docType": None, "source": "duplicate", "skipped": True})
            continue
        if data:
            seen_data[data] = file_name

        raw = llm_types.get(index)
        if raw is not None:
            doc_type, also = raw if isinstance(raw, tuple) else (raw, [])
            doc_type = normalize_doc_type(doc_type)
            also = _normalize_also(also, doc_type)
            source = "llm"
        elif (rule := loai_theo_tieu_de(texts.get(index, ""))) is not None:
            doc_type, also, source = rule, gop_theo_tieu_de(texts.get(index, ""), rule), "ocr"
        elif (rule := loai_theo_ten_tep(file_name)) is not None:
            doc_type, also, source = rule, gop_theo_ten_tep(file, rule), "filename"
        else:
            doc_type, also, source = T_OTHER, [], "default"

        if doc_type == T_KHONG_LQ:
            warnings.append(
                f"Không đính '{file_name}': là trang chi tiết thủ tục / giấy của thủ tục khác, không thuộc hồ sơ công "
                "nhận điểm du lịch."
            )
            classified.append({"fileName": file_name, "docType": doc_type, "source": source, "skipped": True})
            continue
        resolved.append((index, file_name, doc_type, also))
        classified.append({"fileName": file_name, "docType": doc_type, "alsoTypes": also, "source": source,
                           "slotIndex": ROUTES[doc_type]})

    own_rows = {ROUTES[doc_type] for _, _, doc_type, _ in resolved if doc_type in (T_DON, T_TM)}
    covered: set[int] = set()
    la: list[str] = []
    for index, file_name, doc_type, also in resolved:
        slot = ROUTES[doc_type]
        if doc_type == T_OTHER:
            name = _other_name(file_name, llm_titles.get(index))
            la.append(file_name)
        else:
            name = DISPLAY[doc_type]
        attachments.append(_item(index, file_name, slot, name, doc_type))
        # Tệp gộp Đơn + Bản thuyết minh mà dòng kia không có tệp riêng → đính nguyên tệp thêm vào dòng đó (mapping).
        for extra in also:
            row = ROUTES[extra]
            if row == slot or row in own_rows or row in covered:
                continue
            covered.add(row)
            attachments.append(_item(index, file_name, row, DISPLAY[extra], extra))
            warnings.append(
                f"Tệp '{file_name}' gộp cả Đơn đề nghị và Bản thuyết minh — đã đính chung tệp này vào cả 2 dòng. Bật cài "
                "đặt \"Tách giấy tờ\" để mỗi dòng chỉ nhận đúng trang của giấy đó."
            )

    _dedupe_names(attachments)
    if la:
        warnings.append(
            "Trang chỉ có 2 dòng đính kèm, KHÔNG có dòng \"Giấy tờ khác\": tệp chưa rõ loại đã đưa vào dòng Bản thuyết "
            f"minh: {', '.join(la)} — cán bộ đối chiếu."
        )
    filled = {item["slotIndex"] for item in attachments}
    for row, ten in ((ROW_DON, "Đơn đề nghị công nhận điểm du lịch (Mẫu số 01)"),
                     (ROW_TM, "Bản thuyết minh về điều kiện công nhận điểm du lịch")):
        if resolved and row not in filled:
            warnings.append(f"Thiếu {ten} — dòng {row + 1} của bảng thành phần hồ sơ đang trống.")
    return attachments, warnings, classified


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    del options
    raw_files = [{"name": f.name, "type": f.type, "dataUrl": f.dataUrl} for f in files]
    errors: list[str] = []

    from app.services import ocr
    from app.services.pdf_utils import trim_files_for_classify

    started = time.monotonic()
    ocr_input = [(i, f) for i, f in enumerate(trim_files_for_classify(raw_files, _CLASSIFY_PAGES))
                 if f.get("type") in _OCR_TYPES]
    ocr_results = await ocr.ocr_per_file([f for _, f in ocr_input]) if ocr_input else []
    ocr_ms = int((time.monotonic() - started) * 1000)
    texts: dict[int, str] = {}
    for (index, _), item in zip(ocr_input, ocr_results):
        if item.get("error"):
            errors.append(f"OCR {item.get('name')}: {item['error']}")
        if str(item.get("text") or "").strip():
            texts[index] = str(item["text"])

    llm_documents = [{"index": index, "text": text} for index, text in sorted(texts.items())]
    started = time.monotonic()
    llm_types: dict[int, tuple[str, list[str]]] = {}
    llm_titles: dict[int, str] = {}
    if llm_documents:
        try:
            llm_types = await _classify_with_llm(llm_documents, errors, llm_titles)
        except Exception as exc:  # noqa: BLE001
            errors.append(f"attachment_agent: {exc}")
    llm_ms = int((time.monotonic() - started) * 1000)

    attachments, warnings, classified = build_plan_items(raw_files, texts, llm_types, llm_titles)
    errors.extend(warnings)
    return {
        "attachments": attachments,
        "extracted": {
            "documents": [f["name"] for f in raw_files],
            "ocrDocuments": [raw_files[i]["name"] for i in texts],
            "llmDocuments": [raw_files[d["index"]]["name"] for d in llm_documents],
            "classified": classified,
            "sessionId": (session or {}).get("request_id"),
        },
        "stats": {"ocr_latency_ms": ocr_ms, "llm_latency_ms": llm_ms, "total_latency_ms": ocr_ms + llm_ms},
        "errors": errors,
    }
