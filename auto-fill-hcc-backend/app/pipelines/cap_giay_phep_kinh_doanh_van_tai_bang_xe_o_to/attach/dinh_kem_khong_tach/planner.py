"""Đính kèm KHÔNG TÁCH cho 4 dòng thành phần hồ sơ trên cổng DVC Bộ Xây dựng (1.000703) — cài đặt tách tắt.

Bảng 4 dòng (mat-checkbox + Loại bản + "Scan / Chọn tệp tin", engine FE `attp-row`), ánh xạ của người dùng:

  dòng 1: Giấy đề nghị cấp Giấy phép kinh doanh theo mẫu quy định (1 Bản chính)            -> giay_de_nghi
  dòng 2: … Quyết định thành lập và quy định chức năng, nhiệm vụ bộ phận quản lý an toàn     -> qd_bo_phan_an_toan
  dòng 3: … văn bằng, chứng chỉ của người trực tiếp điều hành hoạt động vận tải (1 Bản sao)  -> van_bang
  dòng 4: … Quyết định giao nhiệm vụ đối với người điều hành vận tải                         -> qd_giao_nhiem_vu
  GCN đăng ký, CCCD, giấy khác, giấy chưa rõ loại: không có dòng riêng → đính chung dòng 1, kèm cảnh báo.

Mỗi file đính NGUYÊN KHỐI. Tệp gộp cả bộ hồ sơ (ánh xạ: 00_Bo_ho_so… 7 trang = danh mục + Giấy đề nghị + bìa văn bằng +
2 QĐ) vào dòng của giấy CHÍNH (Giấy đề nghị → dòng 1), và vào các dòng khác của giấy nó chứa CHỈ KHI dòng đó chưa có tệp
riêng — giấy đã có tệp riêng thì không đính lặp. Hai bản Giấy đề nghị cùng nội dung (mẫu Phụ lục I + mẫu hộ kinh doanh)
→ giữ bản mẫu Phụ lục I, bỏ bản còn lại (ánh xạ: không đính 01b). Loại bản giữ mặc định của cổng.
Cổng tick sẵn cả 4 dòng → mọi mục gửi ``untickUnplannedRows``: dòng không có tệp (vd dòng 3 khi thiếu văn bằng) bỏ tick.
"""

import time
from typing import Any

from app.config import settings
from app.pipelines._shared import fold as _fold
from app.pipelines._shared.documents import representative_excerpt
from app.pipelines.dang_ky_dat_dai_lan_dau_khanh_hoa.attach.planner import _LLM_TEXT_MAX_CHARS, _ocr_for_classify
from app.process.schemas import FileItem
from app.services.llm import client

from .prompt import SYSTEM_PROMPT, build_user_prompt

_OCR_TYPES = {"image/jpeg", "image/png", "image/jpg", "application/pdf"}
_OTHER = "other"
_DE_NGHI = "giay_de_nghi"
_DANH_MUC = "danh_muc"
_FALLBACK_ROW = 1

# STT -> (đoạn chữ cột "Tên giấy tờ", tên tài liệu khi đính). Dòng 2–4 cùng mở đầu "Bản sao hoặc bản sao có chứng thực…"
# nên tên dòng giữ cụm đặc trưng phía sau.
_ROWS: dict[int, tuple[str, str]] = {
    1: ("Giấy đề nghị cấp Giấy phép kinh doanh theo mẫu quy định",
        "Giấy đề nghị cấp Giấy phép kinh doanh vận tải bằng xe ô tô"),
    2: ("Quyết định thành lập và quy định chức năng, nhiệm vụ bộ phận quản lý an toàn",
        "Quyết định thành lập Bộ phận quản lý an toàn giao thông"),
    3: ("văn bằng, chứng chỉ của người trực tiếp điều hành hoạt động vận tải",
        "Văn bằng, chứng chỉ của người điều hành vận tải"),
    4: ("Quyết định giao nhiệm vụ đối với người điều hành vận tải",
        "Quyết định giao nhiệm vụ người điều hành vận tải"),
}
_ROUTE = {_DE_NGHI: 1, "qd_bo_phan_an_toan": 2, "van_bang": 3, "qd_giao_nhiem_vu": 4}
_EXTRA = {"gcn_dang_ky": "Giấy chứng nhận đăng ký doanh nghiệp/hộ kinh doanh", "identity": "Căn cước công dân"}
_ALLOWED = set(_ROUTE) | set(_EXTRA) | {_DANH_MUC, _OTHER}
_REQUIRED = {1: "Giấy đề nghị cấp Giấy phép kinh doanh vận tải",
             2: "Quyết định thành lập và quy định chức năng, nhiệm vụ Bộ phận quản lý an toàn giao thông",
             4: "Quyết định giao nhiệm vụ người trực tiếp điều hành vận tải"}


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
        "componentName": _ROWS[row][0],
        "componentIndex": row,
        "target": "attp-row",
        # Cổng tick sẵn cả 4 dòng → dòng không có tệp (thường dòng 3 văn bằng) vẫn tick, chặn chuyển bước; FE bỏ tick
        # hết rồi tick lại dòng có tệp.
        "untickUnplannedRows": True,
        "needsAddComponent": False,
        "detectedType": doc_type,
    }


def build_plan_items(
    files: list[dict],
    ocr_results: list[dict] | None = None,
    llm_types: dict[int, list[str] | str] | None = None,
    phu_luc_i: set[int] | None = None,
) -> tuple[list[dict], list[str], list[dict]]:
    """``phu_luc_i``: chỉ số file có Giấy đề nghị theo mẫu Phụ lục I."""
    del ocr_results  # LLM-first: không suy luận rule từ OCR text ở đây.
    phu_luc_i = phu_luc_i or set()
    types_by_file = {index: doc_types(raw) for index, raw in (llm_types or {}).items() if raw}
    names = [str(file.get("name") or f"file-{index + 1}") for index, file in enumerate(files)]
    known = {index: [t for t in types_by_file.get(index, []) if t not in (_OTHER, _DANH_MUC)]
             for index in range(len(files))}
    only_danh_muc = {index for index, types in types_by_file.items() if types == [_DANH_MUC]}
    warnings: list[str] = []

    # Hai bản Giấy đề nghị đứng riêng → giữ bản mẫu Phụ lục I.
    single = {index: types[0] for index, types in known.items() if len(types) == 1}
    de_nghi_files = [index for index, doc_type in single.items() if doc_type == _DE_NGHI]
    skipped: set[int] = set()
    if len(de_nghi_files) > 1 and any(index in phu_luc_i for index in de_nghi_files):
        skipped = {index for index in de_nghi_files if index not in phu_luc_i}
        if skipped:
            warnings.append("Hồ sơ có nhiều bản Giấy đề nghị cùng nội dung — chỉ đính bản theo mẫu Phụ lục I, bỏ: "
                            + ", ".join(names[index] for index in sorted(skipped)) + ".")
    covered = {_ROUTE[doc_type] for index, doc_type in single.items() if doc_type in _ROUTE and index not in skipped}

    attachments: list[dict] = []
    classified: list[dict] = []
    for index, file_name in enumerate(names):
        types = known[index]
        rows: dict[int, str] = {}
        if index in skipped:
            pass
        elif index in only_danh_muc:
            rows[_FALLBACK_ROW] = _DANH_MUC  # trang bìa danh mục hồ sơ: đính chung dòng 1, giữ tên gốc
        elif not types:
            rows[_FALLBACK_ROW] = _OTHER
            warnings.append(f"Chưa nhận diện chắc loại giấy tờ cho '{file_name}' — tạm đính vào dòng 1 (Giấy đề nghị); "
                            "cán bộ kiểm tra lại.")
        elif len(types) == 1:
            rows[_ROUTE.get(types[0], _FALLBACK_ROW)] = types[0]
        else:
            in_table = [t for t in types if t in _ROUTE]
            primary = in_table[0] if in_table else types[0]
            rows[_ROUTE.get(primary, _FALLBACK_ROW)] = primary
            for doc_type in in_table[1:]:
                if _ROUTE[doc_type] not in covered:
                    rows.setdefault(_ROUTE[doc_type], doc_type)
            if len(rows) > 1:
                warnings.append(f"'{file_name}' gộp nhiều giấy tờ — đính nguyên file vào dòng "
                                f"{', '.join(map(str, sorted(rows)))}. Bật 'Có tách hồ sơ khi đính kèm' để mỗi dòng chỉ "
                                "nhận đúng trang của giấy đó.")
        extras = [t for t in types if t in _EXTRA]
        if extras and len(types) == len(extras):
            warnings.append(f"'{file_name}' ({', '.join(_EXTRA[t] for t in extras)}) không có dòng riêng trong thành "
                            "phần hồ sơ — đã đính chung dòng 1; có thể bỏ nếu không cần.")
        bundled = len(types) > 1
        for row, doc_type in rows.items():
            name = file_name if bundled or doc_type not in _ROUTE else _ROWS[row][1]
            attachments.append(attachment(index, file_name, row, name, doc_type))
        classified.append({"fileName": file_name, "docTypes": types_by_file.get(index, []),
                           "source": "llm" if index in types_by_file else "unknown", "skipped": index in skipped,
                           "places": sorted(rows)})

    if files:
        found = {item["componentIndex"] for item in attachments if item["detectedType"] in _ROUTE}
        found |= {_ROUTE[t] for types in known.values() for t in types if t in _ROUTE}
        warnings.extend(f"Chưa có {label} (dòng {row}, bắt buộc) — cần bổ sung." for row, label in _REQUIRED.items()
                        if row not in found)
        if 3 not in found:
            warnings.append("Chưa có văn bằng, chứng chỉ của người trực tiếp điều hành hoạt động vận tải (dòng 3, 1 Bản "
                            "sao) — scan bản sao chứng thực rồi đính vào dòng 3.")
    attachments.sort(key=lambda item: (item["componentIndex"], item["fileIndex"]))
    return attachments, warnings, classified


async def _classify_with_llm(documents: list[dict[str, Any]]) -> tuple[dict[int, list[str]], set[int]]:
    if not documents:
        return {}, set()
    messages = [{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": build_user_prompt(documents)}]
    raw = await client.chat(messages, max_tokens=900, enable_thinking=settings.agent_reasoning)
    parsed = client.extract_json_block(raw)
    result: dict[int, list[str]] = {}
    phu_luc_i: set[int] = set()
    for item in parsed.get("documents", []) or []:
        try:
            index = int(item.get("index"))
            result[index] = doc_types(item.get("docTypes", item.get("docType")))
        except (TypeError, ValueError, AttributeError):
            continue
        if item.get("mauPhuLucI") is True:
            phu_luc_i.add(index)
    return result, phu_luc_i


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
    phu_luc_i: set[int] = set()
    if llm_documents:
        try:
            llm_types, phu_luc_i = await _classify_with_llm(llm_documents)
        except Exception as exc:  # noqa: BLE001
            errors.append(f"attachment_agent: {exc}")
    llm_ms = int((time.monotonic() - started) * 1000)

    attachments, warnings, classified = build_plan_items(raw_files, ocr_results, llm_types, phu_luc_i)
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
