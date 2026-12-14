"""Đính kèm KHÔNG TÁCH cho 9 dòng thành phần hồ sơ trên cổng DVC Bộ Xây dựng (1.004088) — cài đặt tách tắt.

Bảng 9 dòng (mat-checkbox + Loại bản "1 Bản chính / 1 Bản sao" + "Scan / Chọn tệp tin", engine FE `attp-row`), cổng tick
sẵn cả 9 dòng. Ánh xạ của người dùng (hồ sơ phương tiện không thuộc diện đăng kiểm):

  dòng 1: Giấy tờ chứng minh được phép hoạt động / cư trú (tổ chức, cá nhân nước ngoài)   -> nuoc_ngoai
  dòng 2: Hợp đồng cho thuê tài chính                                                      -> thue_tai_chinh
  dòng 3: Giấy chứng nhận an toàn kỹ thuật và bảo vệ môi trường (thuộc diện đăng kiểm)     -> gcn_an_toan
  dòng 4: Hợp đồng mua bán / hợp đồng đóng mới phương tiện (1 Bản chính)                   -> hop_dong (+ biên bản bàn giao)
  dòng 5: Biên lai nộp lệ phí trước bạ (1 Bản chính)                                       -> bien_lai_le_phi
  dòng 6: Đơn đề nghị đăng ký phương tiện thủy nội địa (1 Bản chính)                       -> don_de_nghi + CCCD
  dòng 7: chú thích "*Trường hợp chủ phương tiện là cơ sở đóng mới…" (không có ô tải tệp)  -> không bao giờ đính
  dòng 8: Giấy phép hoặc tờ khai phương tiện nhập khẩu                                     -> nhap_khau
  dòng 9: Bản kê khai điều kiện an toàn (không thuộc diện đăng kiểm, 1 Bản chính)          -> ban_ke_khai
  CCCD, GCN đăng ký doanh nghiệp, giấy ủy quyền, danh mục hồ sơ, giấy chưa rõ loại: không có dòng riêng → đính chung
  dòng 6 sau Đơn (giấy lạ kèm cảnh báo).

Mỗi file đính NGUYÊN KHỐI. Tệp gộp nhiều giấy vào dòng của giấy chính (Đơn nếu có, không thì giấy đầu tiên có dòng) và
vào các dòng khác của giấy nó chứa CHỈ KHI dòng đó chưa có tệp riêng. Mọi mục gửi ``untickUnplannedRows``: dòng không có
tệp (luôn gồm dòng 7) bỏ tick; loại bản "Bản chính".
"""

import time
from typing import Any

from app.config import settings
from app.pipelines._shared import fold as _fold
from app.pipelines._shared.documents import representative_excerpt
from app.pipelines.cap_giay_phep_kinh_doanh_van_tai_bang_xe_o_to.attach.dinh_kem_khong_tach.planner import (
    _clip,
    _dedupe,
)
from app.pipelines.dang_ky_dat_dai_lan_dau_khanh_hoa.attach.planner import _LLM_TEXT_MAX_CHARS, _ocr_for_classify
from app.process.schemas import FileItem
from app.services.llm import client

from .prompt import SYSTEM_PROMPT, build_user_prompt

_OCR_TYPES = {"image/jpeg", "image/png", "image/jpg", "application/pdf"}
_OTHER = "other"
_DON = "don_de_nghi"
_DANH_MUC = "danh_muc"
_DON_ROW = 6
_LOAI_BAN = "Bản chính"

# STT -> (đoạn chữ cột "Tên giấy tờ" để FE dò dòng, tên tài liệu khi đính). Dòng 7 là chú thích, không đính.
ROWS: dict[int, tuple[str, str]] = {
    1: ("Giấy tờ chứng minh được phép hoạt động và có trụ sở tại Việt Nam",
        "Giấy phép hoạt động, cư trú tại Việt Nam"),
    2: ("Hợp đồng cho thuê tài chính", "Hợp đồng cho thuê tài chính"),
    3: ("Giấy chứng nhận an toàn kỹ thuật và bảo vệ môi trường của phương tiện",
        "Giấy chứng nhận an toàn kỹ thuật"),
    4: ("Hợp đồng mua bán phương tiện hoặc hợp đồng đóng mới phương tiện", "Hợp đồng mua bán phương tiện"),
    5: ("Biên lai nộp lệ phí trước bạ", "Biên lai nộp lệ phí trước bạ"),
    6: ("Đơn đề nghị đăng ký phương tiện thủy nội địa", "Đơn đề nghị đăng ký phương tiện"),
    8: ("Giấy phép hoặc tờ khai phương tiện nhập khẩu", "Tờ khai phương tiện nhập khẩu"),
    9: ("Bản kê khai điều kiện an toàn của phương tiện thủy nội địa", "Bản kê khai điều kiện an toàn"),
}
ROUTE = {"nuoc_ngoai": 1, "thue_tai_chinh": 2, "gcn_an_toan": 3, "hop_dong": 4, "bien_lai_le_phi": 5, _DON: 6,
         "nhap_khau": 8, "ban_ke_khai": 9}
_EXTRA = {"identity": "Căn cước công dân", "gcn_dang_ky": "Giấy chứng nhận đăng ký doanh nghiệp",
          "uy_quyen": "Giấy ủy quyền", _DANH_MUC: "Danh mục thành phần hồ sơ"}
_FALLBACK_NAME = "Giấy tờ kèm theo"
_ALLOWED = set(ROUTE) | set(_EXTRA) | {_OTHER}


def normalize_doc_type(value: Any) -> str:
    folded = _fold(str(value or ""))
    return next((doc_type for doc_type in _ALLOWED if folded == _fold(doc_type)), _OTHER)


def doc_types(raw: Any) -> list[str]:
    out: list[str] = []
    for value in raw if isinstance(raw, list) else [raw]:
        doc_type = normalize_doc_type(value)
        if doc_type not in out:
            out.append(doc_type)
    return out


def attachment(file_index: int, file_name: str, row: int, name: str, doc_type: str) -> dict:
    return {
        "fileIndex": file_index,
        "fileName": file_name,
        "documentName": name,
        "componentName": ROWS[row][0],
        "componentIndex": row,
        "target": "attp-row",
        "loaiBan": _LOAI_BAN,
        # Cổng tick sẵn cả 9 dòng (kể cả dòng chú thích 7) → FE bỏ tick hết rồi tick lại dòng có tệp.
        "untickUnplannedRows": True,
        "needsAddComponent": False,
        "detectedType": doc_type,
    }


def build_plan_items(
    files: list[dict],
    ocr_results: list[dict] | None = None,
    llm_types: dict[int, list[str] | str] | None = None,
    llm_titles: dict[int, str] | None = None,
) -> tuple[list[dict], list[str], list[dict]]:
    """``llm_types``: loại giấy LLM đọc theo chỉ số file; ``llm_titles``: tiêu đề LLM đọc trên giấy lạ."""
    del ocr_results  # LLM-first: không suy luận rule từ OCR text ở đây.
    llm_titles = llm_titles or {}
    types_by_file = {index: doc_types(raw) for index, raw in (llm_types or {}).items() if raw}
    names = [str(file.get("name") or f"file-{index + 1}") for index, file in enumerate(files)]
    known = {index: [t for t in types_by_file.get(index, []) if t != _OTHER] for index in range(len(files))}
    warnings: list[str] = []

    single = {index: types[0] for index, types in known.items() if len(types) == 1}
    covered = {ROUTE[doc_type] for doc_type in single.values() if doc_type in ROUTE}

    attachments: list[dict] = []
    classified: list[dict] = []
    for index, file_name in enumerate(names):
        types = known[index]
        in_table = [t for t in types if t in ROUTE]
        rows: dict[int, str] = {}
        if not types:
            rows[_DON_ROW] = _OTHER
            warnings.append(f"Chưa nhận diện chắc loại giấy tờ cho '{file_name}' — tạm đính vào dòng 6 (Đơn đề nghị); "
                            "cán bộ kiểm tra lại.")
        elif not in_table:
            rows[_DON_ROW] = types[0]  # CCCD / GCN đăng ký / ủy quyền / danh mục: không có dòng riêng → chung dòng Đơn
            if any(t in ("gcn_dang_ky", "uy_quyen") for t in types):
                warnings.append(f"'{file_name}' ({', '.join(_EXTRA[t] for t in types if t in _EXTRA)}) không có dòng "
                                "riêng trong thành phần hồ sơ — đã đính chung dòng 6 (Đơn); có thể bỏ nếu không cần.")
        else:
            primary = _DON if _DON in in_table else in_table[0]
            rows[ROUTE[primary]] = primary
            for doc_type in in_table:
                if ROUTE[doc_type] not in covered:
                    rows.setdefault(ROUTE[doc_type], doc_type)
            if len(rows) > 1:
                warnings.append(f"'{file_name}' gộp nhiều giấy tờ — đính nguyên file vào dòng "
                                f"{', '.join(map(str, sorted(rows)))}. Bật 'Tách giấy tờ' để mỗi dòng chỉ nhận đúng trang "
                                "của giấy đó.")
        bundled = len(types) > 1
        for row, doc_type in rows.items():
            if bundled:
                name = _clip(file_name) or _FALLBACK_NAME  # tệp gộp nhiều giấy: giữ tên tệp (bỏ đuôi)
            elif doc_type in ROUTE:
                name = ROWS[row][1]
            elif doc_type in _EXTRA:
                name = _EXTRA[doc_type]
            else:
                name = _clip(llm_titles.get(index, "")) or _clip(file_name) or _FALLBACK_NAME
            attachments.append(attachment(index, file_name, row, name, doc_type))
        classified.append({"fileName": file_name, "docTypes": types_by_file.get(index, []),
                           "source": "llm" if index in types_by_file else "unknown", "skipped": False,
                           "places": sorted(rows)})

    if files:
        found = {ROUTE[t] for types in known.values() for t in types if t in ROUTE}
        if _DON_ROW not in found:
            warnings.append("Chưa có Đơn đề nghị đăng ký phương tiện thủy nội địa (dòng 6, bắt buộc) — cần bổ sung.")
        if 5 not in found:
            warnings.append("Chưa có biên lai / Giấy nộp tiền lệ phí trước bạ (dòng 5) — phương tiện phải nộp lệ phí "
                            "trước bạ thì cần bổ sung.")
        if 9 not in found and 3 not in found:
            warnings.append("Chưa có Bản kê khai điều kiện an toàn (dòng 9, phương tiện không thuộc diện đăng kiểm) hoặc "
                            "Giấy chứng nhận an toàn kỹ thuật (dòng 3, thuộc diện đăng kiểm) — cần bổ sung.")
    # Trong một dòng: giấy của chính dòng trước (Đơn trước CCCD ở dòng 6), rồi theo thứ tự tệp.
    attachments.sort(key=lambda item: (item["componentIndex"], item["detectedType"] not in ROUTE, item["fileIndex"]))
    _dedupe(attachments)
    return attachments, warnings, classified


async def _classify_with_llm(
    documents: list[dict[str, Any]], titles: dict[int, str] | None = None,
) -> dict[int, list[str]]:
    """``titles`` (tuỳ chọn) nhận thêm tiêu đề LLM đọc trên giấy lạ (``tenGiay``)."""
    if not documents:
        return {}
    messages = [{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": build_user_prompt(documents)}]
    raw = await client.chat(messages, max_tokens=900, enable_thinking=settings.agent_reasoning)
    parsed = client.extract_json_block(raw)
    result: dict[int, list[str]] = {}
    for item in parsed.get("documents", []) or []:
        try:
            index = int(item.get("index"))
            result[index] = doc_types(item.get("docTypes", item.get("docType")))
        except (TypeError, ValueError, AttributeError):
            continue
        if titles is not None and str(item.get("tenGiay") or "").strip():
            titles[index] = str(item.get("tenGiay"))
    return result


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    del options
    raw_files = [{"name": item.name, "type": item.type, "dataUrl": item.dataUrl} for item in files]
    ocr_files = [item for item in raw_files if item.get("type") in _OCR_TYPES]
    errors: list[str] = []

    started = time.monotonic()
    ocr_results = await _ocr_for_classify(ocr_files) if ocr_files else []
    ocr_ms = int((time.monotonic() - started) * 1000)
    for item in ocr_results:
        if item.get("error"):
            errors.append(f"OCR {item.get('name')}: {item['error']}")

    by_name = {item.get("name"): item for item in ocr_results}
    llm_documents = [
        {"index": index, "text": representative_excerpt(str(by_name[file.get("name")].get("text")),
                                                        _LLM_TEXT_MAX_CHARS)}
        for index, file in enumerate(raw_files)
        if str(by_name.get(file.get("name"), {}).get("text") or "").strip()
    ]
    started = time.monotonic()
    llm_types: dict[int, list[str]] = {}
    llm_titles: dict[int, str] = {}
    if llm_documents:
        try:
            llm_types = await _classify_with_llm(llm_documents, llm_titles)
        except Exception as exc:  # noqa: BLE001
            errors.append(f"attachment_agent: {exc}")
    llm_ms = int((time.monotonic() - started) * 1000)

    attachments, warnings, classified = build_plan_items(raw_files, ocr_results, llm_types, llm_titles)
    errors.extend(warnings)
    return {
        "attachments": attachments,
        "extracted": {
            "documents": [item["name"] for item in raw_files],
            "ocrDocuments": [item.get("name") for item in ocr_results if item.get("text")],
            "llmDocuments": [raw_files[item["index"]]["name"] for item in llm_documents],
            "classified": classified,
            "sessionId": (session or {}).get("request_id"),
        },
        "stats": {"ocr_latency_ms": ocr_ms, "llm_latency_ms": llm_ms, "total_latency_ms": ocr_ms + llm_ms},
        "errors": errors,
    }
