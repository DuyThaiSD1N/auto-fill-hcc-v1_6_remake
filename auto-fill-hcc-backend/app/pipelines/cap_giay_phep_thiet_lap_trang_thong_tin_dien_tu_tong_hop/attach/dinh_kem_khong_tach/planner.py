"""Đính kèm [Bộ VHTTDL] Cấp giấy phép thiết lập trang thông tin điện tử tổng hợp (2.001098) — chế độ KHÔNG tách.

Cổng `dichvucong.bvhttdl.gov.vn` — form và bảng thành phần hồ sơ NẰM CHUNG trang `/nop-ho-so`. Bảng có 5 dòng, mỗi dòng
một `<app-upload-flie-multi>` → engine FE `fixed-slot` (slotIndex = thứ tự input file). Thứ tự trang KHÁC số in trong tên:

  0 : (1) Đơn đề nghị cấp giấy phép theo Mẫu số 16                                    (Bản chính)
  1 : (3) Đề án hoạt động có xác nhận của người đại diện theo pháp luật              (Bản chính)
  2 : (4) Bản in / bản chụp màu giao diện trang chủ và các trang chuyên mục chính    (Bản chính — DOM 1 chính / 0 sao)
  3 : (5) Bản sao hợp lệ văn bản thỏa thuận hợp tác nguồn tin với cơ quan báo chí   (Bản sao)
  4 : (2) Bản sao hợp lệ GCN đăng ký đầu tư / Quyết định thành lập / Điều lệ…        (Bản sao, không bắt buộc)

Ảnh ánh xạ của file mapping: hồ sơ mẫu là MỘT tệp PDF 20 trang (Đơn 1–4, GCN 5–6, Đề án 7–11, giao diện 12–17, thỏa thuận
18–20) → không tách thì đính CHUNG tệp đó vào cả 5 dòng. Phân loại chỉ OCR 6 trang đầu nên không thấy hết các giấy phía
sau: tệp mở đầu bằng Đơn mà DÀI hơn một Đơn (> 6 trang) là bộ hồ sơ gộp → đính vào mọi dòng chưa có tệp riêng.

⚑ TRANG KHÔNG CÓ DÒNG "GIẤY TỜ KHÁC": CCCD vào dòng GCN (giấy tờ pháp lý); giấy chưa rõ loại (hợp đồng máy chủ…) vào
dòng Đề án kèm cảnh báo. Trang "Chi tiết thủ tục hành chính" / giấy thủ tục khác → không đính.

Phân loại: LLM trước; LLM không trả (lỗi / OCR rỗng) thì dự phòng theo tiêu đề trên OCR, cuối cùng theo tên tệp.
"""

import asyncio
import re
import time
from pathlib import PurePath
from typing import Any

from app.config import settings
from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.planner import _pdf_bytes, _so_trang_pdf
from app.pipelines.cong_nhan_diem_du_lich.attach.dinh_kem_khong_tach.planner import (
    _canon,
    _dedupe_names,
    _fold,
    _other_name,
)
from app.process.schemas import FileItem
from app.services.llm import client

from .prompt import SYSTEM_PROMPT, build_user_prompt

_OCR_TYPES = {"image/jpeg", "image/png", "image/jpg", "application/pdf"}
_BAN_CHINH = "Bản chính"
_BAN_SAO = "Bản sao"
_CLASSIFY_PAGES = 6
# Đơn Mẫu 16 dài 3–5 trang; tệp mở đầu bằng Đơn mà dài hơn thế là bộ hồ sơ gộp.
_DON_MAX_PAGES = 6

T_DON = "don_de_nghi"
T_GCN = "gcn_dkdn"
T_DE_AN = "de_an"
T_GIAO_DIEN = "giao_dien"
T_THOA_THUAN = "thoa_thuan"
T_CCCD = "cccd"
T_KHONG_LQ = "khong_lien_quan"
T_OTHER = "other"

ROW_DON, ROW_DE_AN, ROW_GIAO_DIEN, ROW_THOA_THUAN, ROW_GCN = 0, 1, 2, 3, 4
SLOT_TEXTS = {
    ROW_DON: "(1) Đơn đề nghị cấp giấy phép thiết lập trang thông tin điện tử tổng hợp theo Mẫu số 16 tại Phụ lục ban "
             "hành kèm theo Nghị định số 147/2024/NĐ-CP",
    ROW_DE_AN: "(3) Đề án hoạt động có xác nhận của người đại diện theo pháp luật doanh nghiệp hoặc người đứng đầu cơ "
               "quan, tổ chức, doanh nghiệp đề nghị cấp giấy phép",
    ROW_GIAO_DIEN: "(4) Bản in/bản scan màu hoặc bản chụp giao diện trang chủ và các trang chuyên mục chính",
    ROW_THOA_THUAN: "(5) Bản sao hợp lệ văn bản đồng ý hợp tác nguồn tin giữa trang thông tin điện tử tổng hợp và cơ "
                    "quan báo chí",
    ROW_GCN: "(2) Bản sao hợp lệ Giấy chứng nhận đăng ký đầu tư/Quyết định thành lập/Điều lệ hoạt động/Giấy chứng nhận "
             "đăng ký doanh nghiệp",
}
ROW_LOAI_BAN = {ROW_DON: _BAN_CHINH, ROW_DE_AN: _BAN_CHINH, ROW_GIAO_DIEN: _BAN_CHINH, ROW_THOA_THUAN: _BAN_SAO,
                ROW_GCN: _BAN_SAO}
ROW_DISPLAY = {
    ROW_DON: "Đơn đề nghị cấp giấy phép Mẫu 16",
    ROW_DE_AN: "Đề án hoạt động trang TTĐT tổng hợp",
    ROW_GIAO_DIEN: "Bản in màu giao diện trang chủ",
    ROW_THOA_THUAN: "Văn bản thỏa thuận hợp tác nguồn tin",
    ROW_GCN: "Giấy chứng nhận đăng ký doanh nghiệp",
}
ROW_REQUIRED = (ROW_DON, ROW_DE_AN, ROW_GIAO_DIEN, ROW_THOA_THUAN)

ROUTES: dict[str, int] = {
    T_DON: ROW_DON, T_DE_AN: ROW_DE_AN, T_OTHER: ROW_DE_AN, T_GIAO_DIEN: ROW_GIAO_DIEN,
    T_THOA_THUAN: ROW_THOA_THUAN, T_GCN: ROW_GCN, T_CCCD: ROW_GCN,
}
_COMPONENT_OF_ROW = {ROW_DON: T_DON, ROW_DE_AN: T_DE_AN, ROW_GIAO_DIEN: T_GIAO_DIEN, ROW_THOA_THUAN: T_THOA_THUAN,
                     ROW_GCN: T_GCN}
DISPLAY = {**{t: ROW_DISPLAY[r] for r, t in _COMPONENT_OF_ROW.items()}, T_CCCD: "Căn cước công dân"}
_ALLOWED = set(ROUTES) | {T_KHONG_LQ}
_CHINH = set(_COMPONENT_OF_ROW.values())

# Dự phòng khi LLM không trả: tiêu đề (chữ đã bỏ dấu); dấu hiệu SỚM NHẤT là loại chính.
_DAU_HIEU: tuple[tuple[str, str], ...] = (
    (r"don de nghi cap giay phep\W+thiet lap\W+trang thong tin", T_DON),
    (r"de an hoat dong\W+trang thong tin", T_DE_AN),
    (r"ban in mau\W+giao dien|giao dien trang chu", T_GIAO_DIEN),
    (r"van ban thoa thuan hop tac", T_THOA_THUAN),
    (r"giay chung nhan\W+dang ky (doanh nghiep|dau tu)", T_GCN),
    (r"chi tiet thu tuc hanh chinh", T_KHONG_LQ),
    (r"can cuoc cong dan|\bcan cuoc\b", T_CCCD),
)
_HEAD_CHARS = 1500
# Tiêu đề ĐỨNG ĐẦU một giấy phía sau (sau Đơn) — để suy tệp gộp khi LLM không trả. Đơn Phần III chỉ NHẮC tên giấy kèm
# theo bằng chữ thường giữa câu; tiêu đề thật của giấy là cụm in hoa — OCR giữ hoa thường nên so trên chữ gốc.
_TIEU_DE_SAU: tuple[tuple[str, str], ...] = (
    (r"GIẤY CHỨNG NHẬN ĐĂNG KÝ (DOANH NGHIỆP|ĐẦU TƯ)", T_GCN),
    (r"ĐỀ ÁN HOẠT ĐỘNG", T_DE_AN),
    (r"BẢN IN MÀU GIAO DIỆN", T_GIAO_DIEN),
    (r"VĂN BẢN THỎA THUẬN HỢP TÁC", T_THOA_THUAN),
)

_TEN_TEP: tuple[tuple[str, str], ...] = (
    ("chitietthutuc", T_KHONG_LQ),
    ("dondenghi", T_DON),
    ("donmau16", T_DON),
    ("hosocapphep", T_DON),
    ("dean", T_DE_AN),
    ("giaodien", T_GIAO_DIEN),
    ("thoathuan", T_THOA_THUAN),
    ("gcn", T_GCN),
    ("dangkydoanhnghiep", T_GCN),
    ("cancuoc", T_CCCD),
    ("cccd", T_CCCD),
)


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
        if doc_type in _CHINH and doc_type != primary and doc_type not in out:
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
    """Đơn đứng đầu mà phía sau có TIÊU ĐỀ IN HOA của giấy khác → tệp gộp cả giấy đó."""
    if primary != T_DON:
        return []
    return [t for pattern, t in _TIEU_DE_SAU if re.search(pattern, str(text or ""))]


def loai_theo_ten_tep(file_name: str) -> str | None:
    compact = re.sub(r"[^a-z0-9]", "", _fold(PurePath(file_name).stem))
    return next((doc_type for key, doc_type in _TEN_TEP if key in compact), None)


def _bo_gop(file: dict, doc_type: str) -> bool:
    return doc_type == T_DON and (_so_trang_pdf(_pdf_bytes(file)) or 1) > _DON_MAX_PAGES


async def _classify_one(document, system_prompt, build_prompt, normalize, normalize_also):
    index = int(document.get("index"))
    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": build_prompt([{"index": index, "text": str(document.get("text") or "")[:14000]}])},
    ]
    raw = await client.chat(messages, max_tokens=300, enable_thinking=settings.agent_reasoning)
    parsed = client.extract_json_block(raw)
    first = next(iter(parsed.get("documents", []) or []), {})
    if not (first.get("docType") or first.get("type")):
        raise ValueError("LLM không trả docType")
    doc_type = normalize(first.get("docType") or first.get("type"))
    return index, doc_type, normalize_also(first.get("alsoTypes"), doc_type), str(first.get("tenGiay") or "").strip()


async def classify_with(
    documents: list[dict[str, Any]],
    system_prompt: str,
    build_prompt,
    normalize,
    normalize_also,
    errors: list[str] | None = None,
    titles: dict[int, str] | None = None,
) -> dict[int, tuple[str, list[str]]]:
    """Gọi LLM phân loại TỪNG tệp song song (dùng chung với 1.005452 sửa đổi, bổ sung giấy phép)."""
    if not documents:
        return {}
    outcomes = await asyncio.gather(
        *(_classify_one(d, system_prompt, build_prompt, normalize, normalize_also) for d in documents),
        return_exceptions=True,
    )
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


async def _classify_with_llm(
    documents: list[dict[str, Any]],
    errors: list[str] | None = None,
    titles: dict[int, str] | None = None,
) -> dict[int, tuple[str, list[str]]]:
    return await classify_with(documents, SYSTEM_PROMPT, build_user_prompt, normalize_doc_type, _normalize_also,
                               errors, titles)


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
        "slotKey": f"gpttdt_{doc_type}",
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
            doc_type, also, source = rule, [], "filename"
        else:
            doc_type, also, source = T_OTHER, [], "default"

        if doc_type == T_KHONG_LQ:
            warnings.append(
                f"Không đính '{file_name}': là trang chi tiết thủ tục / giấy của thủ tục khác, không thuộc hồ sơ cấp giấy "
                "phép trang thông tin điện tử tổng hợp."
            )
            classified.append({"fileName": file_name, "docType": doc_type, "source": source, "skipped": True})
            continue
        resolved.append((index, file_name, doc_type, also))
        classified.append({"fileName": file_name, "docType": doc_type, "alsoTypes": also, "source": source,
                           "slotIndex": ROUTES[doc_type]})

    own_rows = {ROUTES[doc_type] for _, _, doc_type, _ in resolved if doc_type in _CHINH}
    covered: set[int] = set()
    gop: dict[str, list[int]] = {}
    la: list[str] = []
    for index, file_name, doc_type, also in resolved:
        slot = ROUTES[doc_type]
        if doc_type == T_OTHER:
            name = _other_name(file_name, llm_titles.get(index))
            la.append(file_name)
        else:
            name = DISPLAY[doc_type]
        attachments.append(_item(index, file_name, slot, name, doc_type))
        # Tệp gộp: giấy thấy được (alsoTypes) + Đơn dài hơn một Đơn → mọi dòng còn trống (mapping: một tệp cho cả 5 dòng).
        extra_rows = [ROUTES[t] for t in also]
        if _bo_gop(files[index], doc_type):
            extra_rows += list(SLOT_TEXTS)
        for row in dict.fromkeys(extra_rows):
            if row == slot or row in own_rows or row in covered:
                continue
            covered.add(row)
            gop.setdefault(file_name, []).append(row)
            attachments.append(_item(index, file_name, row, ROW_DISPLAY[row], _COMPONENT_OF_ROW[row]))
    for file_name, rows in gop.items():
        warnings.append(
            f"Tệp '{file_name}' là bộ hồ sơ gộp — đã đính chung tệp này vào thêm {len(rows)} dòng: "
            + ", ".join(SLOT_TEXTS[row].split(")")[0] + ")" for row in sorted(rows))
            + ". Bật cài đặt \"Tách giấy tờ\" để mỗi dòng chỉ nhận đúng trang của giấy đó."
        )

    _dedupe_names(attachments)
    if la:
        warnings.append(
            "Trang chỉ có 5 dòng đính kèm, KHÔNG có dòng \"Giấy tờ khác\": tệp chưa rõ loại đã đưa vào dòng Đề án hoạt "
            f"động: {', '.join(la)} — cán bộ đối chiếu."
        )
    filled = {item["slotIndex"] for item in attachments}
    if resolved:
        for row in ROW_REQUIRED:
            if row not in filled:
                warnings.append(f"Thiếu {ROW_DISPLAY[row]} — dòng {row + 1} của bảng thành phần hồ sơ đang trống.")
        if ROW_GCN not in filled:
            warnings.append(
                "Chưa có bản sao Giấy chứng nhận đăng ký doanh nghiệp / quyết định thành lập (dòng 5, không bắt buộc với "
                "doanh nghiệp đã có trong CSDL quốc gia về đăng ký doanh nghiệp)."
            )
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
