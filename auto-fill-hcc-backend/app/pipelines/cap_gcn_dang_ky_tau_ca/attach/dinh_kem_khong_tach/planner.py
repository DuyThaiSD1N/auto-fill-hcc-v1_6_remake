"""Đính kèm bước "Thành phần hồ sơ" cho thủ tục "Cấp giấy chứng nhận đăng ký tàu cá, tàu phục vụ nuôi
trồng thủy sản" (cổng Nông nghiệp & Môi trường — Angular mat-table 16 dòng, engine FE `attp-row`).

Bảng có 16 dòng cố định; mỗi dòng 3 nút loại bản (Bản chính / Bản sao / Scan tệp tin). Ta upload bản
SCAN → loaiBan = "Scan tệp tin". FE khớp dòng bằng componentName (substring fold); các dòng có nhãn LỒNG
nhau (Giấy chứng nhận xóa đăng ký ở dòng 3/8/13) được disambiguate bằng componentIndex (vị trí dòng).

Phân loại **LLM-first**: tệp LLM đã trả kết quả (kể cả other) giữ phán đoán của LLM; rule keyword chỉ dự phòng
khi LLM không trả tệp đó. CCCD KHÔNG có dòng riêng; CCCD và giấy không rõ loại (ảnh tàu OCR nghèo, file gộp...)
→ ĐÍNH CHUNG dòng 5 (Tờ khai đăng ký Mẫu 02a — dòng giấy chính) + cảnh báo; giấy lạ mang tiêu đề LLM đọc trên
giấy; không bỏ file nào.

⚠ Route mặc định theo doc-type PHỔ BIẾN: Giấy chứng nhận xóa đăng ký → dòng 8 (mua bán trong tỉnh/thành
phố). Trường hợp nhập khẩu (dòng 3) / mua bán ngoài tỉnh (dòng 13) hiếm → cần hồ sơ thật để tinh chỉnh.
"""

import re
import time
from pathlib import PurePath
from typing import Any

from app.config import settings
from app.pipelines._shared import fold as _fold
from app.pipelines.cap_gcn_dang_ky_tau_ca.attach.dinh_kem_khong_tach import prompt
from app.process.schemas import FileItem
from app.services.llm import client

_OCR_TYPES = {"image/jpeg", "image/png", "image/jpg", "application/pdf"}
_LOAI_BAN = "Scan tệp tin"

# doc-type → dòng thành phần hồ sơ. componentIndex = STT dòng trên bảng (1..16) để chọn đúng dòng lồng nhau.
_ROWS: dict[str, dict[str, Any]] = {
    "gcn_an_toan_ky_thuat": {
        "componentName": "Giấy chứng nhận an toàn kỹ thuật", "componentIndex": 1,
        "documentName": "Giấy chứng nhận an toàn kỹ thuật tàu cá",
    },
    "to_khai_hai_quan": {
        "componentName": "Tờ khai hải quan", "componentIndex": 2,
        "documentName": "Tờ khai hải quan",
    },
    "tb_thue_truoc_ba": {
        "componentName": "Biên lai nộp thuế trước bạ", "componentIndex": 4,
        "documentName": "Thông báo nộp lệ phí trước bạ",
    },
    "to_khai_02a": {
        "componentName": "Tờ khai đăng ký theo Mẫu số 02a", "componentIndex": 5,
        "documentName": "Tờ khai đăng ký tàu cá Mẫu 02a",
    },
    "gcn_dang_ky_tau_ca_cu": {
        "componentName": "Giấy chứng nhận đăng ký tàu cá cũ", "componentIndex": 7,
        "documentName": "Giấy chứng nhận đăng ký tàu cá cũ",
    },
    "gcn_xoa_dang_ky": {
        "componentName": "Giấy chứng nhận xóa đăng ký", "componentIndex": 8,
        "documentName": "Giấy chứng nhận xóa đăng ký",
    },
    "to_khai_02c": {
        "componentName": "Tờ khai đăng ký theo Mẫu số 02c", "componentIndex": 9,
        "documentName": "Tờ khai đăng ký tàu cá Mẫu 02c",
    },
    "hop_dong_thue_tau_tran": {
        "componentName": "hợp đồng thuê tàu trần", "componentIndex": 10,
        "documentName": "Hợp đồng thuê tàu trần",
    },
    "gcn_xuat_xuong": {
        "componentName": "Giấy chứng nhận xuất xưởng", "componentIndex": 11,
        "documentName": "Giấy chứng nhận xuất xưởng",
    },
    "giay_to_chuyen_nhuong": {
        "componentName": "Giấy tờ chuyển nhượng quyền sở hữu tàu", "componentIndex": 14,
        "documentName": "Giấy tờ chuyển nhượng quyền sở hữu tàu",
    },
    "gcn_cai_hoan": {
        "componentName": "Giấy chứng nhận cải hoán", "componentIndex": 15,
        "documentName": "Giấy chứng nhận cải hoán",
    },
}

_CCCD = "cccd"
_OTHER = "other"
_SKIP_DOCS = {_CCCD}
# Dòng hứng CCCD/giấy không rõ loại: Tờ khai đăng ký (dòng giấy chính của hồ sơ).
_FALLBACK_ROW = "to_khai_02a"
_ALLOWED_DOC_TYPES = set(_ROWS) | _SKIP_DOCS | {_OTHER}
_CCCD_NAME = "Căn cước công dân"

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
    """Thêm hậu tố số, cắt tên ở ranh giới chữ để cả tên vẫn ≤45 ký tự."""
    suffix = f" {number}"
    if len(name) + len(suffix) > _TITLE_MAX:
        name = name[:_TITLE_MAX - len(suffix) + 1].rsplit(" ", 1)[0][:_TITLE_MAX - len(suffix)].rstrip(" ,;:-")
    return f"{name}{suffix}"


def _dedupe_names(items: list[dict]) -> None:
    """Engine attp-row đặt tên tệp tải lên theo documentName và chống trùng theo tên trong từng dòng → tên trùng
    trong cùng dòng đánh số " 2", " 3"."""
    seen: dict[tuple[str, str], int] = {}
    for item in items:
        key = (str(item.get("componentName")), item["documentName"])
        seen[key] = seen.get(key, 0) + 1
        if seen[key] > 1:
            item["documentName"] = _numbered(item["documentName"], seen[key])


def _is_identity_text(text: str) -> bool:
    h = _fold(text)
    return any(m in h for m in ("can cuoc cong dan", "chung minh nhan dan", "the can cuoc", "ho chieu", "passport"))


def _rule_doc_type(text: str) -> str:
    """Route TẤT ĐỊNH theo OCR (dự phòng cho LLM)."""
    h = _fold(text)
    if not h:
        return ""
    if _is_identity_text(h):
        return _CCCD
    if "to khai hai quan" in h:
        return "to_khai_hai_quan"
    if "truoc ba" in h and any(k in h for k in ("thong bao", "bien lai", "co quan thue", "le phi")):
        return "tb_thue_truoc_ba"
    if "thue tau tran" in h:
        return "hop_dong_thue_tau_tran"
    if "02c" in h:
        return "to_khai_02c"
    if "to khai" in h and ("02a" in h or ("dang ky" in h and "tau ca" in h and "giay chung nhan" not in h)):
        return "to_khai_02a"
    if "xuat xuong" in h:
        return "gcn_xuat_xuong"
    if "cai hoan" in h and any(k in h for k in ("giay chung nhan", "quyet dinh", "chap thuan", "04.dkt", "mau so 04")):
        return "gcn_cai_hoan"
    if "xoa dang ky" in h:
        return "gcn_xoa_dang_ky"
    if "an toan ky thuat" in h:
        return "gcn_an_toan_ky_thuat"
    if ("hop dong" in h and ("mua ban" in h or "chuyen nhuong" in h)) or ("ben ban" in h and "ben mua" in h):
        return "giay_to_chuyen_nhuong"
    if "giay chung nhan dang ky tau ca" in h and "xoa" not in h:
        return "gcn_dang_ky_tau_ca_cu"
    return ""


def _normalize_doc_type(value: str) -> str:
    text = _fold(value or "")
    if not text or text == "other":
        return _OTHER
    if text in {_fold(k) for k in _ALLOWED_DOC_TYPES}:
        # LLM trả đúng slug.
        for k in _ALLOWED_DOC_TYPES:
            if _fold(k) == text:
                return k
    if "hai quan" in text:
        return "to_khai_hai_quan"
    if "truoc ba" in text or "thue" in text:
        return "tb_thue_truoc_ba"
    if "02c" in text:
        return "to_khai_02c"
    if "thue tau tran" in text:
        return "hop_dong_thue_tau_tran"
    if "02a" in text or "to khai dang ky" in text:
        return "to_khai_02a"
    if "xuat xuong" in text:
        return "gcn_xuat_xuong"
    if "cai hoan" in text:
        return "gcn_cai_hoan"
    if "xoa dang ky" in text or "xoa" in text:
        return "gcn_xoa_dang_ky"
    if "an toan ky thuat" in text:
        return "gcn_an_toan_ky_thuat"
    if "chuyen nhuong" in text or "mua ban" in text:
        return "giay_to_chuyen_nhuong"
    if "dang ky tau ca" in text:
        return "gcn_dang_ky_tau_ca_cu"
    if any(k in text for k in ("cccd", "can cuoc", "cmnd", "ho chieu")):
        return _CCCD
    return value if value in _ALLOWED_DOC_TYPES else _OTHER


async def _classify_with_llm(documents: list[dict[str, Any]], titles: dict[int, str] | None = None) -> dict[int, str]:
    if not documents:
        return {}
    messages = [
        {"role": "system", "content": prompt.SYSTEM_PROMPT},
        {"role": "user", "content": prompt.build_user_prompt(documents)},
    ]
    raw = await client.chat(messages, max_tokens=800, enable_thinking=settings.agent_reasoning)
    parsed = client.extract_json_block(raw)
    out: dict[int, str] = {}
    for item in parsed.get("documents", []) or []:
        try:
            idx = int(item.get("index"))
        except Exception:  # noqa: BLE001
            continue
        out[idx] = _normalize_doc_type(str(item.get("docType") or item.get("type") or ""))
        if titles is not None and str(item.get("tenGiay") or "").strip():
            titles[idx] = str(item["tenGiay"]).strip()
    return out


def _build_row_item(file: dict, file_index: int, doc_type: str) -> dict:
    row = _ROWS[doc_type]
    file_name = str(file.get("name") or f"file-{file_index + 1}")
    return {
        "fileIndex": file_index,
        "fileName": file_name,
        "documentName": row["documentName"],
        "componentName": row["componentName"],
        "componentIndex": row["componentIndex"],
        "loaiBan": _LOAI_BAN,
        "target": "attp-row",
        "needsAddComponent": False,
        "detectedType": doc_type,
    }


def build_plan_items(
    files: list[dict],
    ocr_results: list[dict],
    llm_types: dict[int, str] | None = None,
    llm_titles: dict[int, str] | None = None,
) -> tuple[list[dict], list[str], list[dict]]:
    llm_types = llm_types or {}
    llm_titles = llm_titles or {}
    by_name = {item.get("name"): item for item in ocr_results}
    items: list[dict] = []
    warnings: list[str] = []
    classified: list[dict] = []
    extra_files: list[str] = []

    for idx, file in enumerate(files):
        file_name = str(file.get("name") or f"file-{idx + 1}")
        text = str(by_name.get(file_name, {}).get("text") or "")
        # LLM-first: tệp LLM đã trả (kể cả other) giữ kết quả LLM; dò chữ chỉ dự phòng khi LLM không trả tệp đó.
        if idx in llm_types:
            doc_type, source = llm_types[idx], "llm"
        else:
            rule_type = _rule_doc_type(text)
            doc_type, source = (rule_type, "rule") if rule_type else (_OTHER, "unknown")

        if doc_type in _ROWS:
            items.append(_build_row_item(file, idx, doc_type))
            classified.append({"fileName": file_name, "docType": doc_type, "source": source})
            continue
        # CCCD/không rõ loại không có dòng riêng → dòng Tờ khai, tên CCCD chuẩn / tiêu đề LLM đọc trên giấy.
        item = _build_row_item(file, idx, _FALLBACK_ROW)
        item["documentName"] = _CCCD_NAME if doc_type == _CCCD else _other_name(file_name, llm_titles.get(idx))
        item["detectedType"] = doc_type
        items.append(item)
        classified.append({"fileName": file_name, "docType": doc_type, "source": source, "routedTo": _FALLBACK_ROW})
        extra_files.append(file_name)

    _dedupe_names(items)
    if extra_files:
        warnings.append(
            "Giấy tờ không có dòng riêng hoặc chưa rõ loại đã đính chung dòng "
            f"\"{_ROWS[_FALLBACK_ROW]['componentName']}\": " + ", ".join(extra_files) + "."
        )
    return items, warnings, classified


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    _ = options or {}
    _ = session
    errors: list[str] = []
    raw_files = [{"name": f.name, "type": f.type, "dataUrl": f.dataUrl} for f in files]
    ocr_files = [f for f in raw_files if f.get("type") in _OCR_TYPES]

    from app.services import ocr

    t0 = time.monotonic()
    ocr_results = await ocr.ocr_per_file(ocr_files) if ocr_files else []
    ocr_ms = int((time.monotonic() - t0) * 1000)
    for item in ocr_results:
        if item.get("error"):
            errors.append(f"OCR {item.get('name')}: {item['error']}")

    ocr_by_name = {item.get("name"): item for item in ocr_results}
    llm_docs: list[dict[str, Any]] = []
    for idx, file in enumerate(raw_files):
        text = str(ocr_by_name.get(file.get("name"), {}).get("text") or "")
        if text.strip():
            llm_docs.append({"index": idx, "text": text})

    t1 = time.monotonic()
    llm_types: dict[int, str] = {}
    llm_titles: dict[int, str] = {}
    if llm_docs:
        try:
            llm_types = await _classify_with_llm(llm_docs, llm_titles)
        except Exception as exc:  # noqa: BLE001
            errors.append(f"attachment_agent: {exc}")
    llm_ms = int((time.monotonic() - t1) * 1000)

    attachments, warnings, classified = build_plan_items(raw_files, ocr_results, llm_types, llm_titles)
    errors.extend(warnings)
    manual = [item for item in classified if item.get("manualAttachment")]
    skipped_ocr = [f["name"] for f in raw_files if f.get("type") not in _OCR_TYPES]

    return {
        "attachments": attachments,
        "extracted": {
            "documents": [f["name"] for f in raw_files],
            "ocrDocuments": [r.get("name") for r in ocr_results if r.get("text")],
            "llmDocuments": [raw_files[doc["index"]]["name"] for doc in llm_docs],
            "classified": classified,
            "manualAttachments": manual,
            "skippedOcr": skipped_ocr,
            "rows": [{"docType": k, **v} for k, v in _ROWS.items()],
        },
        "stats": {"ocr_latency_ms": ocr_ms, "llm_latency_ms": llm_ms, "total_latency_ms": ocr_ms + llm_ms},
        "errors": errors,
    }
