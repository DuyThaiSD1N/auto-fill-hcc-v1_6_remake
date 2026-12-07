"""Đính kèm bước "Thành phần hồ sơ" cho "Xóa đăng ký thuê, cho thuê lại QSDĐ trong dự án xây dựng kinh doanh kết
cấu hạ tầng" — cổng DVC Đà Nẵng (Angular mat-table, engine FE `attp-row`).

Bảng 4 dòng (thứ tự trên cổng, nhãn ghi số mục của Nghị định nên dòng 3 mang "(4)", dòng 4 mang "(3)"):
  [1] (1) Đơn đăng ký biến động đất đai, tài sản gắn liền với đất theo Mẫu số 18      Bản chính
  [2] (2) Giấy chứng nhận đã cấp                                                       Bản chính
  [3] (4) Văn bản về việc đại diện … thông qua người đại diện                          Bản sao
  [4] (3) Văn bản về việc xóa cho thuê, xóa cho thuê lại quyền sử dụng đất             Bản sao

QUY TẮC (theo ảnh ánh xạ đính kèm): KHÔNG tách trang. Mỗi file đi NGUYÊN vào đúng một dòng:
  - File có Đơn Mẫu 18 → dòng 1, kể cả khi file gộp luôn hợp đồng chấm dứt thuê / văn bản thỏa thuận (dòng 4
    coi như đã đính chung, không tải lại).
  - File không có Đơn → theo loại chính: GCN → 2, văn bản đại diện → 3, văn bản xóa thuê → 4.
  - CCCD / giấy tờ khác không có dòng riêng → đính chung dòng 1.
Ô upload mỗi dòng là `multiple` → nhiều file cùng dòng đi thành nhiều tệp riêng (không ghép, không
`sourceSegments`), file có Đơn đứng đầu.

Phân loại LLM-primary theo từng file (loại chính + mọi loại có trong file); rule OCR chỉ vá khi LLM lỗi.
"""

import re
import time
from typing import Any

from app.config import settings
from app.pipelines._shared import fold as _fold
from app.pipelines._shared.documents import join_ocr_documents
from . import prompt
from app.process.schemas import FileItem
from app.services import ocr
from app.services.llm import client

_OCR_TYPES = {"image/jpeg", "image/png", "image/jpg", "application/pdf"}

_DON = "don_bien_dong"
_GCN = "gcn_da_cap"
_DAI_DIEN = "van_ban_dai_dien"
_XOA_THUE = "van_ban_xoa_thue"
_CCCD = "cccd"
_OTHER = "other"
_ALLOWED = {_DON, _GCN, _DAI_DIEN, _XOA_THUE, _CCCD, _OTHER}

_ROW_DON = 1
_ROW_GCN = 2
_ROW_DAI_DIEN = 3
_ROW_XOA_THUE = 4

# componentName = ĐOẠN TEXT ĐẶC TRƯNG của dòng (FE khớp substring fold); componentIndex = STT dòng (1-based).
_ROWS: dict[int, dict[str, Any]] = {
    _ROW_DON: {"componentName": "Đơn đăng ký biến động đất đai", "componentIndex": 1, "loaiBan": "Bản chính",
               "documentName": "Đơn đăng ký biến động đất đai"},
    _ROW_GCN: {"componentName": "Giấy chứng nhận đã cấp", "componentIndex": 2, "loaiBan": "Bản chính",
               "documentName": "Giấy chứng nhận đã cấp"},
    _ROW_DAI_DIEN: {"componentName": "Văn bản về việc đại diện", "componentIndex": 3, "loaiBan": "Bản sao",
                    "documentName": "Văn bản về việc đại diện"},
    _ROW_XOA_THUE: {"componentName": "Văn bản về việc xóa cho thuê", "componentIndex": 4, "loaiBan": "Bản sao",
                    "documentName": "Văn bản xóa cho thuê quyền sử dụng đất"},
}
_ROW_BY_TYPE = {_DON: _ROW_DON, _GCN: _ROW_GCN, _DAI_DIEN: _ROW_DAI_DIEN, _XOA_THUE: _ROW_XOA_THUE}
# Tên tài liệu của file theo loại chính (file có Đơn dùng tên dòng 1); loại lạ → tiêu đề LLM đọc, rỗng thì tên tệp.
_FILE_NAMES = {_GCN: "Giấy chứng nhận đã cấp", _DAI_DIEN: "Văn bản về việc đại diện",
               _XOA_THUE: "Văn bản xóa cho thuê quyền sử dụng đất", _CCCD: "Căn cước công dân"}
_TITLE_MAX = 45
_EXT_RE = re.compile(r"\.(pdf|jpe?g|png|heic|docx?|tiff?)$", re.I)
_GIAY_TO_KEM = "Giấy tờ kèm theo"


def _clip_title(value: Any) -> str:
    """Tiêu đề LLM đọc trên giấy → tên tài liệu: bỏ đuôi tệp, ngoặc, "/", dấu chấm; cắt ở ranh giới chữ ≤45."""
    text = _EXT_RE.sub("", str(value or "").strip())
    text = re.sub(r"[()\[\]{}.]", " ", text).replace("/", "-")
    text = re.sub(r"\s+", " ", text).strip(" -,;:")
    if len(text) > _TITLE_MAX:
        text = text[:_TITLE_MAX + 1].rsplit(" ", 1)[0][:_TITLE_MAX].rstrip(" -,;:")
    return text


def _other_name(file_name: str, title: Any = "") -> str:
    return _clip_title(title) or _clip_title(_EXT_RE.sub("", file_name)) or _GIAY_TO_KEM


def _numbered(name: str, n: int) -> str:
    """Tên trùng thứ n: cắt phần gốc ở ranh giới chữ để cả hậu tố vẫn ≤45."""
    suffix = f" {n}"
    base = name
    if len(base) + len(suffix) > _TITLE_MAX:
        base = base[:_TITLE_MAX - len(suffix) + 1].rsplit(" ", 1)[0][:_TITLE_MAX - len(suffix)].rstrip(" -,;:")
    return base + suffix


_TYPE_LABELS = {
    _GCN: "Giấy chứng nhận đã cấp",
    _XOA_THUE: "Văn bản về việc xóa cho thuê (hợp đồng chấm dứt hợp đồng thuê)",
}


def _normalize_type(value: Any) -> str:
    text = _fold(str(value or "")).replace("-", "_").replace(" ", "_")
    if text in _ALLOWED:
        return text
    if "xoa" in text or "cham_dut" in text or "thanh_ly" in text or "thoa_thuan" in text:
        return _XOA_THUE
    if "uy_quyen" in text or "dai_dien" in text:
        return _DAI_DIEN
    if "don" in text or "bien_dong" in text or "mau_18" in text:
        return _DON
    if "gcn" in text or "chung_nhan" in text or "so_do" in text:
        return _GCN
    if "cccd" in text or "can_cuoc" in text or "cmnd" in text or "ho_chieu" in text:
        return _CCCD
    return _OTHER


def _rule_types(text: str) -> tuple[str, set[str]]:
    """(loại chính, các loại có trong file) theo OCR — dự phòng khi LLM lỗi. Văn bản xóa thuê trước ủy quyền
    và GCN: hợp đồng chấm dứt thuê hay NHẮC 'theo Giấy ủy quyền số …' và số Giấy chứng nhận của thửa đất."""
    h = _fold(text)
    if not h.strip():
        return _OTHER, set()
    found: set[str] = set()
    if "don dang ky bien dong" in h:
        found.add(_DON)
    if any(m in h for m in ("cham dut hop dong thue", "xoa dang ky cho thue", "xoa cho thue", "thanh ly hop dong thue")):
        found.add(_XOA_THUE)
    if not found:
        if any(m in h for m in ("hop dong uy quyen", "giay uy quyen", "van ban uy quyen")):
            found.add(_DAI_DIEN)
        elif "nhung thay doi sau khi cap" in h or "so vao so cap giay chung nhan" in h:
            found.add(_GCN)
        elif "can cuoc" in h or "chung minh nhan dan" in h:
            found.add(_CCCD)
    for main in (_DON, _XOA_THUE, _DAI_DIEN, _GCN, _CCCD):
        if main in found:
            return main, found
    return _OTHER, found


async def _classify_with_llm(documents: list[dict[str, Any]]) -> dict[int, dict]:
    if not documents:
        return {}
    messages = [
        {"role": "system", "content": prompt.SYSTEM_PROMPT},
        {"role": "user", "content": prompt.build_user_prompt(documents)},
    ]
    raw = await client.chat(messages, max_tokens=600, enable_thinking=settings.agent_reasoning)
    parsed = client.extract_json_block(raw)
    out: dict[int, dict] = {}
    for item in parsed.get("documents", []) or []:
        try:
            idx = int(item.get("index"))
        except Exception:  # noqa: BLE001
            continue
        main = _normalize_type(item.get("docType") or item.get("type"))
        contains = {_normalize_type(t) for t in (item.get("containsTypes") or [])} | {main}
        out[idx] = {"docType": main, "containsTypes": contains - {_OTHER} or {main},
                    "title": str(item.get("tenGiay") or "") if main == _OTHER else ""}
    return out


def build_plan_items(
    files: list[dict],
    texts: dict[int, str],
    llm_types: dict[int, dict] | None = None,
) -> tuple[list[dict], list[str], list[dict]]:
    """Mỗi file nguyên vẹn một tệp vào đúng dòng. Trả (attachments, messages, classified)."""
    llm_types = llm_types or {}
    messages: list[str] = []
    classified: list[dict] = []
    by_row: dict[int, list[int]] = {}
    contains_by_file: dict[int, set[str]] = {}

    for idx, file in enumerate(files):
        file_name = str(file.get("name") or f"file-{idx + 1}")
        llm = llm_types.get(idx)
        rule_main, rule_found = _rule_types(texts.get(idx, ""))
        if llm:
            # LLM đã trả lời (kể cả other) thì giữ; luật dò chữ chỉ dự phòng khi LLM không trả gì cho tệp.
            main, contains, source = llm["docType"], set(llm["containsTypes"]) - {_OTHER}, "llm"
        elif rule_found:
            main, contains, source = rule_main, rule_found, "rule"
        else:
            main, contains, source = _OTHER, set(), "unknown"
        contains_by_file[idx] = contains | {main}

        row = _ROW_DON if _DON in contains else _ROW_BY_TYPE.get(main, _ROW_DON)
        by_row.setdefault(row, []).append(idx)
        classified.append({"fileIndex": idx, "fileName": file_name, "docType": main,
                           "containsTypes": sorted(contains_by_file[idx]), "source": source,
                           "componentIndex": _ROWS[row]["componentIndex"]})
        if row == _ROW_DON and _DON not in contains:
            messages.append(f"Tệp '{file_name}' không có dòng riêng trên cổng — đã đính chung ở dòng 1 (Đơn).")

    attachments: list[dict] = []
    used_names: set[str] = set()
    for row in sorted(by_row):
        indexes = by_row[row]
        if row == _ROW_DON:  # file có Đơn đứng đầu dòng.
            indexes = sorted(indexes, key=lambda i: (_DON not in contains_by_file[i], i))
        spec = _ROWS[row]
        for idx in indexes:
            file_name = str(files[idx].get("name") or f"file-{idx + 1}")
            main = next(c["docType"] for c in classified if c["fileIndex"] == idx)
            if _DON in contains_by_file[idx]:
                doc_name = "Đơn đăng ký biến động, văn bản chấm dứt thuê" if _XOA_THUE in contains_by_file[idx] \
                    else spec["documentName"]
            else:
                doc_name = _FILE_NAMES.get(main) or _other_name(file_name, (llm_types.get(idx) or {}).get("title"))
            # Tên khác nhau từng file: FE coi tệp trùng tên đã có trên dòng là đã đính.
            base, n = doc_name, 2
            while _fold(doc_name) in used_names:
                doc_name = _numbered(base, n)
                n += 1
            used_names.add(_fold(doc_name))
            attachments.append({
                "fileIndex": idx,
                "fileName": file_name,
                "documentName": doc_name,
                "componentName": spec["componentName"],
                "componentIndex": spec["componentIndex"],
                "loaiBan": spec["loaiBan"],
                "target": "attp-row",
                "needsAddComponent": False,
                "detectedType": main,
            })

    if not files:
        return attachments, messages, classified

    all_types = set().union(*contains_by_file.values()) if contains_by_file else set()
    if _DON not in all_types:
        messages.append(
            "Không nhận ra Đơn đăng ký biến động đất đai (Mẫu số 18) trong hồ sơ — dòng 1 bắt buộc, cán bộ kiểm "
            "tra lại đã có Đơn chưa."
        )
    for row, doc_type in ((_ROW_GCN, _GCN), (_ROW_XOA_THUE, _XOA_THUE)):
        if row in by_row:
            continue
        label = _TYPE_LABELS[doc_type]
        holder = next((i for i in sorted(contains_by_file) if doc_type in contains_by_file[i]), None)
        if holder is not None:
            name = files[holder].get("name") or f"file-{holder + 1}"
            messages.append(
                f"{label} nằm chung trong tệp '{name}' đã đính ở dòng 1 — dòng {row} không đính lại. Nếu cổng "
                f"bắt buộc dòng {row} có tệp, chọn lại đúng tệp đó (không cắt trang)."
            )
        elif doc_type == _GCN:
            messages.append(
                "Hồ sơ chưa có bản scan Giấy chứng nhận đã cấp (dòng 2, bắt buộc, bản chính). Bổ sung bản scan "
                "hoặc dùng nút 'Lấy giấy tờ từ kho' trước khi nộp."
            )
        else:
            messages.append(
                "Chưa thấy văn bản về việc xóa cho thuê (hợp đồng chấm dứt hợp đồng thuê / văn bản thỏa thuận) — "
                "dòng 4 bắt buộc."
            )
    return attachments, messages, classified


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    _ = options or {}
    errors: list[str] = []
    raw_files = [{"name": f.name, "type": f.type, "dataUrl": f.dataUrl} for f in files]
    ocr_pairs = [(i, f) for i, f in enumerate(raw_files) if f.get("type") in _OCR_TYPES]

    t0 = time.monotonic()
    ocr_results = await ocr.ocr_per_file([f for _, f in ocr_pairs]) if ocr_pairs else []
    ocr_ms = int((time.monotonic() - t0) * 1000)
    ocr_by_index = {ri: res for (ri, _), res in zip(ocr_pairs, ocr_results)}
    for ri, res in ocr_by_index.items():
        if res.get("error"):
            errors.append(f"OCR fileIndex={ri} {raw_files[ri].get('name')}: {res['error']}")
    texts = {ri: str(res.get("text") or "") for ri, res in ocr_by_index.items()}
    llm_docs = [{"index": i, "text": t} for i, t in sorted(texts.items()) if t.strip()]

    t1 = time.monotonic()
    llm_types: dict[int, dict] = {}
    if llm_docs:
        try:
            llm_types = await _classify_with_llm(llm_docs)
        except Exception as exc:  # noqa: BLE001
            errors.append(f"attachment_agent: {exc}")
    llm_ms = int((time.monotonic() - t1) * 1000)

    attachments, messages, classified = build_plan_items(raw_files, texts, llm_types)
    errors.extend(messages)

    indexed_ocr = [{**res, "name": f"fileIndex={i} · {raw_files[i].get('name')}"} for i, res in ocr_by_index.items()]
    return {
        "attachments": attachments,
        "extracted": {
            "documents": [f["name"] for f in raw_files],
            "ocrDocuments": [raw_files[i]["name"] for i, t in texts.items() if t],
            "llmDocuments": [raw_files[d["index"]]["name"] for d in llm_docs],
            "sessionId": (session or {}).get("request_id"),
            "classified": classified,
            "rows": [{"row": k, **v} for k, v in _ROWS.items()],
        },
        "ocr_text": join_ocr_documents(indexed_ocr),
        "llm_output": {"documents": [{"index": k, "docType": v["docType"], "containsTypes": sorted(v["containsTypes"])}
                                     for k, v in llm_types.items()]},
        "stats": {"ocr_latency_ms": ocr_ms, "llm_latency_ms": llm_ms, "total_latency_ms": ocr_ms + llm_ms},
        "errors": errors,
    }
