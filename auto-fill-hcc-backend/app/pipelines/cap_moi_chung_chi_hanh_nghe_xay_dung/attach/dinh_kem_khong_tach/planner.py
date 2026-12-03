"""Đính kèm KHÔNG TÁCH cho 6 dòng thành phần hồ sơ "Cấp mới chứng chỉ hành nghề hoạt động xây dựng" (1.013237, cổng DVC
Bộ Xây dựng) — cài đặt tách tắt.

Bảng 6 dòng (mat-checkbox + Loại bản + "Scan / Chọn tệp tin", engine FE `attp-row`), theo ảnh ánh xạ của người dùng:

  dòng 1: Đơn đề nghị cấp chứng chỉ hành nghề theo Mẫu số 01                  -> don_de_nghi (+ danh mục, công văn tổ chức)
  dòng 2: Tệp tin ảnh màu cỡ 4x6 cm nền trắng                                  -> anh_the
  dòng 3: Bản sao … Văn bằng do cơ sở đào tạo hợp pháp cấp (kèm bảng điểm)     -> van_bang
  dòng 4: Bản sao … Chứng chỉ hành nghề (nếu có) đã được cấp trước đó          -> cchn_cu, cam_ket_mat
  dòng 5: Bản sao … quyết định phân công công việc / xác nhận chủ đầu tư / HĐ  -> kinh_nghiem
  dòng 6: Bản sao … Giấy tờ về cư trú hoặc giấy phép lao động (người nước ngoài) -> cu_tru_nuoc_ngoai

Cổng tick sẵn cả 6 dòng → gửi ``untickUnplannedRows`` (FE bỏ tick hết rồi tick lại dòng có tệp). Danh mục hồ sơ và công văn
của tổ chức không có dòng riêng → đính chung dòng 1, giữ tên gốc (ánh xạ trường hợp B). CCCD chỉ dùng để điền, bảng không
có dòng → không đính. Giấy chưa rõ loại → dòng 1 kèm cảnh báo. Mỗi file đính NGUYÊN KHỐI; tệp gộp nhiều giấy vào dòng của
giấy chính và vào dòng khác của giấy nó chứa CHỈ KHI dòng đó chưa có tệp riêng. Ảnh 4x6 chụp rời (OCR gần như không có chữ)
→ dòng 2. Loại bản giữ mặc định của cổng ("1 Bản chính").
"""

import time
from typing import Any

from app.config import settings
from app.pipelines._shared.documents import representative_excerpt
from app.pipelines.cap_moi_chung_chi_hanh_nghe_moi_gioi_bat_dong_san.attach.dinh_kem_tach.planner import _is_photo
from app.pipelines.dang_ky_dat_dai_lan_dau_khanh_hoa.attach.planner import _LLM_TEXT_MAX_CHARS, _ocr_for_classify
from app.process.schemas import FileItem
from app.services.llm import client

from .prompt import SYSTEM_PROMPT, build_user_prompt

_OCR_TYPES = {"image/jpeg", "image/png", "image/jpg", "application/pdf"}
_OTHER = "other"
_DON = "don_de_nghi"
_ANH = "anh_the"
_VAN_BANG = "van_bang"
_CCHN_CU = "cchn_cu"
_CAM_KET = "cam_ket_mat"
_KINH_NGHIEM = "kinh_nghiem"
_CU_TRU = "cu_tru_nuoc_ngoai"
_DANH_MUC = "danh_muc"
_CONG_VAN = "cong_van_to_chuc"
_IDENTITY = "identity"
_FALLBACK_ROW = 1

# STT -> (đoạn chữ ĐẶC TRƯNG cột "Tên giấy tờ" — FE khớp substring fold, tên tài liệu khi đính). Dòng 3–6 cùng mở đầu "Bản
# sao có chứng thực hoặc tệp tin bản sao điện tử…" nên lấy cụm phía sau; dòng 1 / 3 / 4 đều có chữ "chứng chỉ hành nghề".
_ROWS: dict[int, tuple[str, str]] = {
    1: ("Đơn đề nghị cấp chứng chỉ hành nghề theo Mẫu số 01", "Đơn đề nghị cấp chứng chỉ hành nghề (Mẫu số 01)"),
    2: ("Tệp tin ảnh màu cỡ 4x6 cm", "Ảnh màu 4x6 cm"),
    3: ("Văn bằng do cơ sở đào tạo hợp pháp cấp phù hợp", "Văn bằng, bảng điểm"),
    4: ("Chứng chỉ hành nghề (nếu có) đã được cơ quan có thẩm quyền cấp trước đó", "Chứng chỉ hành nghề đã được cấp"),
    5: ("Các quyết định phân công công việc (giao nhiệm vụ)", "Quyết định phân công công việc, xác nhận kinh nghiệm"),
    6: ("Giấy tờ về cư trú hoặc giấy phép lao động tại Việt Nam", "Giấy tờ cư trú, giấy phép lao động"),
}
_ROUTE = {_DON: 1, _ANH: 2, _VAN_BANG: 3, _CCHN_CU: 4, _CAM_KET: 4, _KINH_NGHIEM: 5, _CU_TRU: 6}
# Giấy không có dòng riêng nhưng thuộc hồ sơ → đính chung dòng 1, giữ tên gốc, không cảnh báo "chưa rõ".
_WITH_DON = {_DANH_MUC, _CONG_VAN}
_ALLOWED = set(_ROUTE) | _WITH_DON | {_IDENTITY, _OTHER}
# Thứ tự trong cùng một dòng: giấy chính của dòng trước, giấy đi kèm sau.
_ORDER = [_DON, _CONG_VAN, _DANH_MUC, _ANH, _VAN_BANG, _CCHN_CU, _CAM_KET, _KINH_NGHIEM, _CU_TRU]
_REQUIRED = {1: "Đơn đề nghị cấp chứng chỉ hành nghề (Mẫu số 01)",
             2: "Tệp ảnh màu 4x6 cm nền trắng chụp trong 06 tháng"}


def normalize_doc_type(value: Any) -> str:
    text = str(value or "").strip().lower()
    return text if text in _ALLOWED else _OTHER


def doc_types(raw: Any) -> list[str]:
    out: list[str] = []
    for value in raw if isinstance(raw, list) else [raw]:
        doc_type = normalize_doc_type(value)
        if doc_type not in out:
            out.append(doc_type)
    return out


def _row_of(doc_type: str) -> int:
    return _ROUTE.get(doc_type, _FALLBACK_ROW)


def attachment(file_index: int, file_name: str, row: int, name: str, doc_type: str) -> dict:
    return {
        "fileIndex": file_index,
        "fileName": file_name,
        "documentName": name,
        "componentName": _ROWS[row][0],
        "componentIndex": row,
        "target": "attp-row",
        # Cổng tick sẵn cả 6 dòng → dòng không đính bị bắt buộc khi chuyển bước; FE bỏ tick hết rồi tick dòng có tệp.
        "untickUnplannedRows": True,
        "needsAddComponent": False,
        "detectedType": doc_type,
    }


def build_plan_items(
    files: list[dict],
    texts: dict[int, str] | None = None,
    llm_types: dict[int, list[str] | str] | None = None,
) -> tuple[list[dict], list[str], list[dict]]:
    """``texts``: chữ OCR theo chỉ số tệp (nhận ảnh 4x6 rời); ``llm_types``: loại giấy LLM liệt kê cho từng tệp."""
    texts = texts or {}
    types_by_file = {index: doc_types(raw) for index, raw in (llm_types or {}).items() if raw}
    names = [str(file.get("name") or f"file-{index + 1}") for index, file in enumerate(files)]
    known: dict[int, list[str]] = {}
    for index, file in enumerate(files):
        types = [t for t in types_by_file.get(index, []) if t != _OTHER]
        if not types and _is_photo(file, texts.get(index, "")):
            types = [_ANH]
        known[index] = types
    warnings: list[str] = []

    single = {index: types[0] for index, types in known.items() if len(types) == 1}
    covered = {_ROUTE[doc_type] for doc_type in single.values() if doc_type in _ROUTE}
    # Nhiều tệp riêng cùng một loại trên một dòng (bằng + bảng điểm, nhiều QĐ phân công) → giữ tên gốc cho khỏi trùng.
    same_type = {t for t in single.values() if list(single.values()).count(t) > 1}

    placed: list[tuple[int, int, dict]] = []
    classified: list[dict] = []
    order = {t: i for i, t in enumerate(_ORDER)}
    for index, file_name in enumerate(names):
        types = known[index]
        rows: dict[int, str] = {}
        if not types:
            rows[_FALLBACK_ROW] = _OTHER
            warnings.append(f"Chưa nhận diện chắc loại giấy tờ cho '{file_name}' — tạm đính vào dòng 1 (Đơn đề nghị); "
                            "cán bộ kiểm tra lại.")
        elif types == [_IDENTITY]:
            warnings.append(f"'{file_name}' (căn cước công dân) chỉ dùng để điền thông tin — thành phần hồ sơ không có dòng "
                            "riêng nên không đính.")
        else:
            in_table = [t for t in types if t in _ROUTE]
            primary = in_table[0] if in_table else next(t for t in types if t != _IDENTITY)
            rows[_row_of(primary)] = primary
            for doc_type in in_table[1:]:
                if _ROUTE[doc_type] not in covered:
                    rows.setdefault(_ROUTE[doc_type], doc_type)
            if len(rows) > 1:
                warnings.append(f"'{file_name}' gộp nhiều giấy tờ — đính nguyên file vào dòng "
                                f"{', '.join(map(str, sorted(rows)))}. Bật 'Có tách hồ sơ khi đính kèm' để mỗi dòng chỉ "
                                "nhận đúng trang của giấy đó.")
        bundled = len([t for t in types if t != _IDENTITY]) > 1
        for row, doc_type in rows.items():
            own_name = doc_type in _ROUTE and not bundled and doc_type not in same_type
            name = _ROWS[row][1] if own_name else file_name
            placed.append((row, order.get(doc_type, 99), attachment(index, file_name, row, name, doc_type)))
        classified.append({"fileName": file_name, "docTypes": types_by_file.get(index, []), "types": types,
                           "source": "llm" if index in types_by_file else ("rule" if types else "unknown"),
                           "places": sorted(rows)})

    attachments = [item for _, _, item in sorted(placed, key=lambda p: (p[0], p[1], p[2]["fileIndex"]))]
    if files:
        found = {_ROUTE[t] for types in known.values() for t in types if t in _ROUTE}
        warnings.extend(f"Chưa có {label} (dòng {row}, bắt buộc) — cần bổ sung." for row, label in _REQUIRED.items()
                        if row not in found)
        found_types = {t for types in known.values() for t in types}
        if _CONG_VAN in found_types:
            warnings.append("Công văn của tổ chức đề nghị cấp chứng chỉ không có dòng riêng — đã đính chung dòng 1 (Đơn).")
        if 3 not in found and 4 not in found:
            warnings.append("Chưa có bản sao văn bằng (dòng 3, cấp mới) hoặc chứng chỉ hành nghề đã cấp (dòng 4, cấp lại) "
                            "— kiểm tra lại hồ sơ.")
    return attachments, warnings, classified


async def _classify_with_llm(documents: list[dict[str, Any]]) -> dict[int, list[str]]:
    if not documents:
        return {}
    messages = [{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": build_user_prompt(documents)}]
    raw = await client.chat(messages, max_tokens=max(600, min(2000, 200 + 80 * len(documents))),
                            enable_thinking=settings.agent_reasoning)
    parsed = client.extract_json_block(raw)
    result: dict[int, list[str]] = {}
    for item in parsed.get("documents", []) or []:
        try:
            index = int(item.get("index"))
        except (TypeError, ValueError, AttributeError):
            continue
        result[index] = doc_types(item.get("docTypes", item.get("docType")))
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
    texts = {index: str(by_name.get(file.get("name"), {}).get("text") or "") for index, file in enumerate(raw_files)}
    llm_documents = [
        {"index": index, "text": representative_excerpt(text, _LLM_TEXT_MAX_CHARS)}
        for index, text in texts.items()
        if text.strip() and not _is_photo(raw_files[index], text)
    ]
    started = time.monotonic()
    llm_types: dict[int, list[str]] = {}
    if llm_documents:
        try:
            llm_types = await _classify_with_llm(llm_documents)
        except Exception as exc:  # noqa: BLE001
            errors.append(f"attachment_agent: {exc}")
    llm_ms = int((time.monotonic() - started) * 1000)

    attachments, warnings, classified = build_plan_items(raw_files, texts, llm_types)
    errors.extend(warnings)
    return {
        "attachments": attachments,
        "extracted": {
            "documents": [item["name"] for item in raw_files],
            "ocrDocuments": [item.get("name") for item in ocr_results if item.get("text")],
            "llmDocuments": [raw_files[item["index"]]["name"] for item in llm_documents],
            "classified": classified,
            "rows": [{"componentIndex": row, "componentName": name, "documentName": doc}
                     for row, (name, doc) in _ROWS.items()],
            "sessionId": (session or {}).get("request_id"),
        },
        "stats": {"ocr_latency_ms": ocr_ms, "llm_latency_ms": llm_ms, "total_latency_ms": ocr_ms + llm_ms},
        "errors": errors,
    }
