"""Đính kèm bước "Thành phần hồ sơ" cho "Cấp lại giấy phép khai thác khoáng sản thuộc thẩm quyền của Chủ tịch UBND
cấp tỉnh" (1.116659, cổng Bộ Công Thương — bảng Angular, engine FE `attp-row`).

Bảng có 4 dòng cố định, cổng tick sẵn cả 4 (ảnh ánh xạ người dùng gửi 11/12/2026; FE khớp dòng theo componentName,
substring đã fold):
  1. Văn bản đề nghị cấp lại giấy phép khai thác khoáng sản (1 Bản chính) ← Mẫu 03, kèm Phụ lục ranh giới cùng tệp.
  2. Bản đồ khu vực khai thác khoáng sản (1 Bản chính)                    ← Mẫu 19.
  3. Báo cáo kết quả hoạt động khai thác khoáng sản … (radio Bản chính)    ← BC KQKT (cả sơ đồ hiện trạng trong tệp).
  4. Báo cáo đánh giá tác động môi trường đã được phê duyệt … (radio Bản chính) ← BC ĐTM; quyết định phê duyệt ĐTM /
     giấy phép môi trường đính CHUNG dòng này.
CCCD, giấy phép cũ, GCN đăng ký doanh nghiệp và giấy khác không có dòng → đính chung dòng 1 (ô upload nhận nhiều tệp),
không bỏ tệp nào. Không dùng "+ Thêm giấy tờ" / "Lấy giấy tờ từ kho" (file mapping: đủ 4 thành phần).

Phân loại LLM-first trên OCR vài trang đầu; LLM không trả tệp nào thì dò tiêu đề tất định; vẫn không ra thì về dòng 1.
documentName = tên theo loại giấy; giấy chưa biết loại mang tiêu đề LLM đọc trên giấy, không có thì tên tệp bỏ đuôi.
"""

import re
import time
from pathlib import PurePath
from typing import Any

from app.config import settings
from app.pipelines._shared.documents import join_ocr_documents
from app.pipelines.cap_lai_giay_phep_khai_thac_khoang_san.attach.dinh_kem_khong_tach import prompt
from app.pipelines.dang_ky_khuyen_mai_may_rui.process.mapper import _fold
from app.process.schemas import FileItem
from app.services import ocr
from app.services.llm import client
from app.services.pdf_utils import trim_files_for_classify

_OCR_TYPES = {"image/jpeg", "image/png", "image/jpg", "application/pdf"}
# Tiêu đề mỗi giấy nằm ở trang đầu; báo cáo ĐTM thật dài hàng trăm trang.
_CLASSIFY_PAGES = 3

_VAN_BAN = "van_ban_de_nghi"
_BAN_DO = "ban_do"
_KET_QUA = "bao_cao_ket_qua"
_DTM = "bao_cao_dtm"
_PHE_DUYET = "phe_duyet_moi_truong"
_CCCD = "cccd"
_OTHER = "other"

_ROWS: dict[str, dict[str, str]] = {
    _VAN_BAN: {"componentName": "Văn bản đề nghị cấp lại giấy phép khai thác khoáng sản", "loaiBan": "Bản chính"},
    _BAN_DO: {"componentName": "Bản đồ khu vực khai thác khoáng sản", "loaiBan": "Bản chính"},
    _KET_QUA: {"componentName": "Báo cáo kết quả hoạt động khai thác khoáng sản", "loaiBan": "Bản chính"},
    _DTM: {"componentName": "Báo cáo đánh giá tác động môi trường", "loaiBan": "Bản chính"},
}
# Loại không có dòng riêng → dòng nhận.
_ROUTE = {_PHE_DUYET: _DTM}
_FALLBACK = _VAN_BAN
_LABELS: dict[str, str] = {
    _VAN_BAN: "Văn bản đề nghị cấp lại giấy phép khai thác",
    _BAN_DO: "Bản đồ khu vực khai thác khoáng sản",
    _KET_QUA: "Báo cáo kết quả hoạt động khai thác",
    _DTM: "Báo cáo đánh giá tác động môi trường",
    _PHE_DUYET: "Quyết định phê duyệt báo cáo ĐTM",
    _CCCD: "Căn cước công dân",
}
_ALLOWED = set(_ROWS) | {_PHE_DUYET, _CCCD, _OTHER}

# Tên tệp đính ≤45 ký tự, không ngoặc / "/" / dấu chấm (cổng cắt tên dài, hiểu nhầm dấu chấm là đuôi tệp).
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
    suffix = f" {number}"
    if len(name) + len(suffix) > _TITLE_MAX:
        name = name[:_TITLE_MAX - len(suffix) + 1].rsplit(" ", 1)[0][:_TITLE_MAX - len(suffix)].rstrip(" ,;:-")
    return f"{name}{suffix}"


def _dedupe_names(items: list[dict]) -> None:
    """Engine attp-row đặt tên tệp theo documentName → tên trùng trong cùng dòng đánh số " 2", " 3"."""
    seen: dict[tuple[str, str], int] = {}
    for item in items:
        key = (str(item.get("componentName")), item["documentName"])
        seen[key] = seen.get(key, 0) + 1
        if seen[key] > 1:
            item["documentName"] = _numbered(item["documentName"], seen[key])


def _rule_doc_type(text: str) -> str:
    """Dò tiêu đề tất định (dự phòng khi LLM không trả tệp). Báo cáo trước bản đồ: BC KQKT có sơ đồ + bảng tọa độ."""
    h = _fold(text)
    if not h:
        return ""
    if "van ban de nghi cap lai" in h and "khai thac khoang san" in h:
        return _VAN_BAN
    if "ket qua hoat dong khai thac" in h:
        return _KET_QUA
    if "danh gia tac dong moi truong" in h and "bao cao" in h and "quyet dinh" not in h[:300]:
        return _DTM
    if "ban do khu vuc khai thac" in h:
        return _BAN_DO
    if "giay phep moi truong" in h or ("quyet dinh" in h[:300] and "tac dong moi truong" in h):
        return _PHE_DUYET
    if any(m in h for m in ("can cuoc cong dan", "chung minh nhan dan", "the can cuoc")):
        return _CCCD
    return ""


def _normalize_type(value: Any) -> str:
    text = str(value or "").strip().lower()
    return text if text in _ALLOWED else _OTHER


async def _classify_with_llm(documents: list[dict[str, Any]], titles: dict[int, str] | None = None) -> dict[int, str]:
    if not documents:
        return {}
    messages = [
        {"role": "system", "content": prompt.SYSTEM_PROMPT},
        {"role": "user", "content": prompt.build_user_prompt(documents)},
    ]
    raw = await client.chat(messages, max_tokens=max(400, 80 * len(documents)), enable_thinking=settings.agent_reasoning)
    parsed = client.extract_json_block(raw)
    wanted = {int(doc["index"]) for doc in documents}
    out: dict[int, str] = {}
    for item in parsed.get("documents", []) or []:
        try:
            idx = int(item.get("index"))
        except Exception:  # noqa: BLE001
            continue
        if idx not in wanted or idx in out:
            continue
        out[idx] = _normalize_type(item.get("docType") or item.get("type"))
        if titles is not None and str(item.get("tenGiay") or "").strip():
            titles[idx] = str(item["tenGiay"]).strip()
    return out


def build_plan_items(
    files: list[dict],
    llm_types: dict[int, str] | None = None,
    llm_titles: dict[int, str] | None = None,
    texts: dict[int, str] | None = None,
) -> tuple[list[dict], list[str], list[dict]]:
    llm_types = llm_types or {}
    llm_titles = llm_titles or {}
    texts = texts or {}
    items: list[dict] = []
    classified: list[dict] = []
    for idx, file in enumerate(files):
        file_name = str(file.get("name") or f"file-{idx + 1}")
        if idx in llm_types:
            doc_type, source = llm_types[idx], "llm"
        else:
            rule_type = _rule_doc_type(texts.get(idx, ""))
            doc_type, source = (rule_type, "rule") if rule_type else (_OTHER, "unknown")
        document_name = _LABELS.get(doc_type) or _other_name(file_name, llm_titles.get(idx))
        row_type = _ROUTE.get(doc_type, doc_type)
        row_type = row_type if row_type in _ROWS else _FALLBACK
        row = _ROWS[row_type]
        entry = {"fileName": file_name, "docType": doc_type, "source": source}
        if row_type != doc_type:
            entry["routedTo"] = row_type
        items.append({
            "fileIndex": idx,
            "fileName": file_name,
            "documentName": document_name,
            "componentName": row["componentName"],
            "loaiBan": row["loaiBan"],
            "target": "attp-row",
            "needsAddComponent": False,
            "detectedType": doc_type,
        })
        classified.append(entry)
    _dedupe_names(items)

    warnings: list[str] = []
    found = {item["detectedType"] for item in items}
    missing = [_LABELS[t] for t in (_VAN_BAN, _BAN_DO, _KET_QUA, _DTM) if t not in found]
    if items and missing:
        warnings.append("Chưa nhận ra trong hồ sơ: " + "; ".join(missing) + " — cả 4 dòng thành phần đều bắt buộc, "
                        "vui lòng kiểm tra lại.")
    return items, warnings, classified


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    _ = options, session
    errors: list[str] = []
    raw_files = [{"name": f.name, "type": f.type, "dataUrl": f.dataUrl} for f in files]
    ocr_indexes = [i for i, f in enumerate(raw_files) if f.get("type") in _OCR_TYPES]
    ocr_files = trim_files_for_classify([raw_files[i] for i in ocr_indexes], _CLASSIFY_PAGES)

    t0 = time.monotonic()
    ocr_results = await ocr.ocr_per_file(ocr_files) if ocr_files else []
    ocr_ms = int((time.monotonic() - t0) * 1000)
    texts: dict[int, str] = {}
    for idx, res in zip(ocr_indexes, ocr_results):
        if res.get("error"):
            errors.append(f"OCR {raw_files[idx].get('name')}: {res['error']}")
        text = str(res.get("text") or "")
        if text.strip():
            texts[idx] = text
    llm_docs = [{"index": idx, "text": text} for idx, text in texts.items()]

    t1 = time.monotonic()
    llm_types: dict[int, str] = {}
    llm_titles: dict[int, str] = {}
    if llm_docs:
        try:
            llm_types = await _classify_with_llm(llm_docs, llm_titles)
        except Exception as exc:  # noqa: BLE001
            errors.append(f"attachment_agent: {exc}")
    llm_ms = int((time.monotonic() - t1) * 1000)

    attachments, warnings, classified = build_plan_items(raw_files, llm_types, llm_titles, texts)
    errors.extend(warnings)
    return {
        "attachments": attachments,
        "extracted": {
            "documents": [f["name"] for f in raw_files],
            "llmDocuments": [raw_files[doc["index"]]["name"] for doc in llm_docs],
            "classified": classified,
            "rows": [{"docType": k, **v} for k, v in _ROWS.items()],
        },
        "stats": {"ocr_latency_ms": ocr_ms, "llm_latency_ms": llm_ms, "total_latency_ms": ocr_ms + llm_ms},
        "ocr_text": join_ocr_documents(ocr_results),
        "llm_output": {str(idx): val for idx, val in llm_types.items()},
        "errors": errors,
    }
