"""Đính kèm [Bộ VHTTDL] Công nhận hạng cơ sở lưu trú du lịch hạng 1–3 sao (1.004594) — chế độ KHÔNG tách.

Cổng `dichvucong.bvhttdl.gov.vn` — form và bảng thành phần hồ sơ NẰM CHUNG trang `/nop-ho-so`. Bảng có 4 dòng, mỗi
dòng một `<app-upload-flie-multi>` (nhận nhiều tệp) → engine FE `fixed-slot` (slotIndex = thứ tự input file). Thứ tự
trên trang KHÁC số in trong tên thành phần:

  0 : (3) Danh sách người quản lý và nhân viên trong cơ sở lưu trú du lịch               (Bản chính)
  1 : (4) Bản sao có chứng thực văn bằng, chứng chỉ, … giấy chứng nhận thời gian làm việc (Bản sao)
  2 : (1) Đơn đề nghị công nhận hạng cơ sở lưu trú du lịch (Mẫu số 07)                   (Bản chính)
  3 : (2) Bản tự đánh giá chất lượng của cơ sở lưu trú du lịch                            (Bản chính)

Ảnh ánh xạ của file mapping: hồ sơ mẫu là MỘT tệp PDF 21 trang (bìa + đơn + tự đánh giá + 13 trang bản sao + danh
sách) → không tách thì đính CHUNG tệp đó vào cả 4 dòng. Luật: tệp mở đầu bằng trang BÌA "HỒ SƠ ĐỀ NGHỊ…" là bộ hồ sơ
gộp → đính vào mọi dòng chưa có tệp riêng; mọi dòng đã có tệp riêng (bật tách giấy tờ: trang bìa là một giấy đã cắt)
→ trang bìa đi cùng dòng Đơn, không bỏ sót trang.

⚑ TRANG KHÔNG CÓ DÒNG "GIẤY TỜ KHÁC": CCCD vào dòng bản sao văn bằng; giấy chưa rõ loại (GCN đăng ký doanh nghiệp, GCN
an ninh trật tự, PCCC…) vào dòng Đơn kèm cảnh báo. Trang "Chi tiết thủ tục hành chính" / giấy thủ tục khác → không đính.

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
_BAN_SAO = "Bản sao"
# Phân loại chỉ cần các trang đầu (bìa / tiêu đề) — bộ hồ sơ gộp dài 20+ trang.
_CLASSIFY_PAGES = 6

T_BIA = "bia_ho_so"
T_DON = "don_de_nghi"
T_TDG = "tu_danh_gia"
T_DS = "danh_sach_nhan_su"
T_BAN_SAO = "ban_sao_van_bang"
T_CCCD = "cccd"
T_KHONG_LQ = "khong_lien_quan"
T_OTHER = "other"

ROW_DS, ROW_BAN_SAO, ROW_DON, ROW_TDG = 0, 1, 2, 3
SLOT_TEXTS = {
    ROW_DS: "(3) Danh sách người quản lý và nhân viên trong cơ sở lưu trú du lịch",
    ROW_BAN_SAO: "(4) Bản sao có chứng thực văn bằng, chứng chỉ, giấy chứng nhận bồi dưỡng nghiệp vụ và giấy chứng "
                 "nhận thời gian làm việc trong lĩnh vực du lịch của người quản lý, trưởng bộ phận trong cơ sở lưu trú "
                 "du lịch",
    ROW_DON: "(1) Đơn đề nghị công nhận hạng cơ sở lưu trú du lịch (Mẫu số 07 Phụ lục II ban hành kèm theo Thông tư số "
             "06/2017/TT-BVHTTDL ngày 15 tháng 12 năm 2017)",
    ROW_TDG: "(2) Bản tự đánh giá chất lượng của cơ sở lưu trú du lịch theo quy định trong tiêu chuẩn quốc gia về xếp "
             "hạng cơ sở lưu trú du lịch",
}
ROW_LOAI_BAN = {ROW_DS: _BAN_CHINH, ROW_BAN_SAO: _BAN_SAO, ROW_DON: _BAN_CHINH, ROW_TDG: _BAN_CHINH}
# Tên thành phần của từng dòng — tên tệp khi đính bộ hồ sơ gộp vào dòng đó.
ROW_DISPLAY = {
    ROW_DS: "Danh sách người quản lý và nhân viên",
    ROW_BAN_SAO: "Bản sao văn bằng, chứng chỉ người quản lý",
    ROW_DON: "Đơn đề nghị công nhận hạng Mẫu 07",
    ROW_TDG: "Bản tự đánh giá chất lượng",
}

ROUTES: dict[str, int] = {
    T_DS: ROW_DS,
    T_BAN_SAO: ROW_BAN_SAO, T_CCCD: ROW_BAN_SAO,
    T_DON: ROW_DON, T_OTHER: ROW_DON, T_BIA: ROW_DON,
    T_TDG: ROW_TDG,
}
DISPLAY = {
    T_DS: ROW_DISPLAY[ROW_DS],
    T_BAN_SAO: ROW_DISPLAY[ROW_BAN_SAO],
    T_CCCD: "Căn cước công dân",
    T_DON: ROW_DISPLAY[ROW_DON],
    T_TDG: ROW_DISPLAY[ROW_TDG],
    T_BIA: "Bìa và danh mục hồ sơ",
}
_ALLOWED = set(ROUTES) | {T_KHONG_LQ}
_COMPONENT_OF_ROW = {ROW_DS: T_DS, ROW_BAN_SAO: T_BAN_SAO, ROW_DON: T_DON, ROW_TDG: T_TDG}

# Dự phòng khi LLM không trả: dấu hiệu trên tiêu đề (chữ đã bỏ dấu), dấu hiệu xuất hiện SỚM NHẤT thắng.
_DAU_HIEU: tuple[tuple[str, str], ...] = (
    (r"ho so de nghi cong nhan hang", T_BIA),
    (r"don de nghi cong nhan hang", T_DON),
    (r"ban tu danh gia", T_TDG),
    (r"danh sach nguoi quan ly", T_DS),
    (r"chung thuc ban sao", T_BAN_SAO),
    (r"giay xac nhan\W+thoi gian lam viec", T_BAN_SAO),
    (r"\bbang (ky su|cu nhan|thac si|tien si|tot nghiep)", T_BAN_SAO),
    (r"chi tiet thu tuc hanh chinh", T_KHONG_LQ),
    (r"can cuoc", T_CCCD),
)
_HEAD_CHARS = 1500

# Dự phòng cuối: tên tệp (chữ bỏ dấu, bỏ ký tự ngăn cách) — vd "Ho so cong nhan hang co so luu tru…".
_TEN_TEP: tuple[tuple[str, str], ...] = (
    ("chitietthutuc", T_KHONG_LQ),
    ("hosocongnhanhang", T_BIA),
    ("hosodenghi", T_BIA),
    ("dondenghi", T_DON),
    ("tudanhgia", T_TDG),
    ("danhsach", T_DS),
    ("bansao", T_BAN_SAO),
    ("vanbang", T_BAN_SAO),
    ("chungchi", T_BAN_SAO),
    ("xacnhanthoigian", T_BAN_SAO),
    ("cancuoc", T_CCCD),
    ("cccd", T_CCCD),
)

# Cổng cắt / từ chối tên tệp từ 50 ký tự tính cả ".pdf"; ngoặc, "/" và dấu chấm làm hỏng tên tệp tải lên.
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
        if doc_type not in (T_OTHER, T_KHONG_LQ, primary) and doc_type not in out:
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
        "slotKey": f"cnhcslt_{doc_type}",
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
            doc_type, also, source = rule, [], "ocr"
        elif (rule := loai_theo_ten_tep(file_name)) is not None:
            doc_type, also, source = rule, [], "filename"
        else:
            doc_type, also, source = T_OTHER, [], "default"

        if doc_type == T_KHONG_LQ:
            warnings.append(
                f"Không đính '{file_name}': là trang chi tiết thủ tục / giấy của thủ tục khác, không thuộc hồ sơ công "
                "nhận hạng cơ sở lưu trú du lịch."
            )
            classified.append({"fileName": file_name, "docType": doc_type, "source": source, "skipped": True})
            continue
        resolved.append((index, file_name, doc_type, also))
        classified.append({"fileName": file_name, "docType": doc_type, "alsoTypes": also, "source": source,
                           "slotIndex": ROUTES[doc_type]})

    own_rows = {ROUTES[doc_type] for _, _, doc_type, _ in resolved if doc_type != T_BIA}
    covered: set[int] = set()
    la: list[str] = []
    for index, file_name, doc_type, also in resolved:
        if doc_type == T_BIA:
            continue
        slot = ROUTES[doc_type]
        if doc_type == T_OTHER:
            name = _other_name(file_name, llm_titles.get(index))
            la.append(file_name)
        else:
            name = DISPLAY[doc_type]
        attachments.append(_item(index, file_name, slot, name, doc_type))
        # Tệp gộp còn chứa giấy của dòng khác mà dòng đó không có tệp riêng → đính nguyên tệp thêm vào dòng đó.
        for extra in also:
            row = ROUTES[extra]
            if extra in (T_OTHER, T_CCCD, T_BIA) or row == slot or row in own_rows or row in covered:
                continue
            covered.add(row)
            attachments.append(_item(index, file_name, row, DISPLAY[extra], extra))
            warnings.append(
                f"Tệp '{file_name}' gộp cả {DISPLAY[extra].lower()} — đã đính nguyên tệp vào cả dòng "
                f"\"{SLOT_TEXTS[row][:60]}…\"."
            )

    # Tệp NHIỀU TRANG mở đầu bằng trang bìa = bộ hồ sơ gộp → đính chung vào mọi dòng còn trống (mapping: một tệp cho cả
    # 4 dòng). Trang bìa LẺ (bật tách: bìa là một giấy đã cắt; hoặc tải riêng tờ bìa) / dòng nào cũng đã có tệp riêng →
    # đi cùng dòng Đơn, không lấp dòng còn thiếu (giữ cảnh báo "Thiếu …").
    for index, file_name, doc_type, also in resolved:
        if doc_type != T_BIA:
            continue
        bo_gop = bool(also) or (_so_trang_pdf(_pdf_bytes(files[index])) or 1) > 1
        rows = [row for row in SLOT_TEXTS if row not in own_rows and row not in covered] if bo_gop else []
        if not rows:
            attachments.append(_item(index, file_name, ROW_DON, DISPLAY[T_BIA], T_BIA))
            continue
        for row in rows:
            covered.add(row)
            attachments.append(_item(index, file_name, row, ROW_DISPLAY[row], _COMPONENT_OF_ROW[row]))
        if len(rows) > 1:
            warnings.append(
                f"Tệp '{file_name}' là bộ hồ sơ gộp (có trang bìa danh mục) — đã đính chung tệp này vào "
                f"{len(rows)} dòng: " + ", ".join(SLOT_TEXTS[row].split(")")[0] + ")" for row in rows)
                + ". Bật cài đặt \"Tách giấy tờ\" để mỗi dòng chỉ nhận đúng trang của giấy đó."
            )

    _dedupe_names(attachments)
    if la:
        warnings.append(
            "Trang chỉ có 4 dòng đính kèm, KHÔNG có dòng \"Giấy tờ khác\": tệp chưa rõ loại đã đưa vào dòng Đơn đề nghị: "
            f"{', '.join(la)} — cán bộ đối chiếu."
        )
    filled = {item["slotIndex"] for item in attachments}
    for row, ten in ((ROW_DON, "Đơn đề nghị công nhận hạng (Mẫu số 07)"),
                     (ROW_TDG, "Bản tự đánh giá chất lượng"),
                     (ROW_DS, "Danh sách người quản lý và nhân viên"),
                     (ROW_BAN_SAO, "bản sao chứng thực văn bằng, chứng chỉ, giấy xác nhận thời gian làm việc")):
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
