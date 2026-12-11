"""Đính kèm KHÔNG TÁCH cho thủ tục giao đất, cho thuê đất, chuyển mục đích (iGate Quảng Trị, 1.117088, trước 1.013949) — cài đặt tách tắt.

Bảng 15 dòng (mat-checkbox + radio Bản chính/Bản sao + "Chọn tệp tin", engine FE `attp-row`; cổng tick sẵn cả 15 dòng nên
FE bỏ tick hết rồi chỉ tick lại dòng có tệp). componentIndex là STT (đếm từ 1): FE thử `rows[componentIndex - 1]` trước
rồi mới so tên, nên dòng 7/9 và 2/13 trùng chữ không bị nhầm. Ánh xạ thành phần hồ sơ (ảnh ánh xạ của người dùng):

  dòng 1 : Đơn theo Mẫu số 01                       -> don_de_nghi (Đơn đề nghị chuyển mục đích, Mẫu 01/02), Bản chính
  dòng 2 : Phương án sử dụng tầng đất mặt Mẫu số 26 -> phuong_an_tang_dat_mat (dòng 13 trùng → không đính)
  dòng 3 : Kết quả đấu giá thuê rừng                -> dau_gia_thue_rung
  dòng 4 : Dự án đầu tư khu rừng đề nghị giao       -> du_an_giao_rung
  dòng 5 : Đơn theo Mẫu số 04                       -> don_bien_dong (Đơn đăng ký biến động Mẫu 14), don_gia_han
  dòng 6 : "Một trong các giấy tờ sau: + Bản sao một trong các giấy chứng nhận" -> gcn, Bản sao
  dòng 7 : "Một trong các loại giấy tờ sau" (nhóm đầu tư) -> giay_to_dau_tu_tong_hop (dòng 9 trùng → không đính)
  dòng 8 / 10 / 11 : phương án sử dụng đất của tổ chức kinh tế / đất thu hồi / công ty nông, lâm nghiệp
  dòng 12: văn bản phê duyệt dự án đầu tư            dòng 14: văn bản phê duyệt kết quả lựa chọn nhà đầu tư
  dòng 15: "Một trong các giấy chứng nhận quy định tại khoản 21 Điều 3" -> gcn (dùng chung Giấy chứng nhận dòng 6)
  "+ Thêm giấy tờ": Giấy tờ nhân thân (CCCD, Bản sao), Trích lục bản đồ địa chính, Tờ khai thuế, lệ phí (Bản chính),
                    Văn bản ủy quyền (Bản chính). Modal không thêm được dòng thì FE đính chung dòng 1.

KHÔNG TÁCH: mỗi file đính NGUYÊN KHỐI vào MỌI chỗ của các loại giấy nó chứa (file gộp cả bộ → dòng 1, 5, 6, 15 và ba lần
Thêm giấy tờ, như ảnh ánh xạ). Giấy không rõ loại đính dòng 1 giữ tên gốc để cán bộ soát.
"""

import re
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

_DON_DE_NGHI = "don_de_nghi"
_DON_BIEN_DONG = "don_bien_dong"
_DON_GIA_HAN = "don_gia_han"
_GCN = "gcn"
_TRICH_LUC = "trich_luc"
_TO_KHAI_THUE = "to_khai_thue"
_IDENTITY = "identity"
_AUTHORIZATION = "authorization"
_OTHER = "other"

_DON_ROW = 1
_BAN_CHINH = "Bản chính"
_BAN_SAO = "Bản sao"

# STT -> đoạn chữ đầu cột "Tên giấy tờ" trên cổng; dòng 9 trùng dòng 7, dòng 13 trùng dòng 2 nên không khai.
_ROWS: dict[int, str] = {
    1: "Đơn theo Mẫu số 01",
    2: "Phương án sử dụng tầng đất mặt theo Mẫu số 26",
    3: "Kết quả đấu giá thuê rừng",
    4: "Dự án đầu tư đối với khu rừng đề nghị giao",
    5: "Đơn theo Mẫu số 04",
    6: "Một trong các giấy tờ sau: + Bản sao một trong các giấy chứng nhận",
    7: "Một trong các loại giấy tờ sau: + Bản sao văn bản phê duyệt dự án đầu tư",
    8: "Bản sao Phương án sử dụng đất đã được cơ quan, tổ chức có thẩm quyền phê duyệt đối với tổ chức kinh tế",
    10: "Bản sao Phương án sử dụng đất đã được cơ quan, tổ chức có thẩm quyền phê duyệt đối với diện tích đất thu hồi",
    11: "Bản sao Phương án sử dụng đất của công ty nông, lâm nghiệp tại địa phương",
    12: "Bản sao văn bản phê duyệt dự án đầu tư, quyết định chấp thuận chủ trương đầu tư",
    14: "Bản sao văn bản phê duyệt kết quả lựa chọn nhà đầu tư",
    15: "Một trong các giấy chứng nhận quy định tại khoản 21 Điều 3",
}

# Loại giấy -> (chỗ nhận, loại bản, tên tài liệu khi đính). Chỗ nhận: số dòng, hoặc tên dòng tạo qua "+ Thêm giấy tờ".
_ROUTES: dict[str, tuple[tuple[int | str, ...], str, str]] = {
    _DON_DE_NGHI: ((1,), _BAN_CHINH, "Đơn đề nghị giao, thuê, chuyển mục đích đất"),
    _DON_BIEN_DONG: ((5,), _BAN_CHINH, "Đơn đăng ký biến động đất đai"),
    _DON_GIA_HAN: ((5,), _BAN_CHINH, "Đơn đề nghị gia hạn sử dụng đất"),
    _GCN: ((6, 15), _BAN_SAO, "Giấy chứng nhận quyền sử dụng đất"),
    "phuong_an_tang_dat_mat": ((2,), _BAN_CHINH, "Phương án sử dụng tầng đất mặt"),
    "dau_gia_thue_rung": ((3,), _BAN_CHINH, "Kết quả đấu giá thuê rừng"),
    "du_an_giao_rung": ((4,), _BAN_CHINH, "Dự án đầu tư khu rừng đề nghị giao"),
    "giay_to_dau_tu_tong_hop": ((7,), _BAN_SAO, "Giấy tờ chấp thuận nhà đầu tư, đấu giá dự án"),
    "phuong_an_to_chuc_kinh_te": ((8,), _BAN_SAO, "Phương án sử dụng đất của tổ chức kinh tế"),
    "phuong_an_dat_thu_hoi": ((10,), _BAN_SAO, "Phương án sử dụng diện tích đất thu hồi"),
    "phuong_an_cong_ty_nong_lam": ((11,), _BAN_SAO, "Phương án sử dụng đất công ty nông lâm nghiệp"),
    "van_ban_phe_duyet_du_an": ((12,), _BAN_SAO, "Văn bản phê duyệt dự án đầu tư"),
    "ket_qua_lua_chon_nha_dau_tu": ((14,), _BAN_SAO, "Văn bản phê duyệt kết quả lựa chọn nhà đầu tư"),
    _IDENTITY: (("Giấy tờ nhân thân",), _BAN_SAO, "Giấy tờ nhân thân"),
    _TRICH_LUC: (("Trích lục bản đồ địa chính",), _BAN_CHINH, "Trích lục bản đồ địa chính"),
    _TO_KHAI_THUE: (("Tờ khai thuế, lệ phí",), _BAN_CHINH, "Tờ khai thuế, lệ phí"),
    _AUTHORIZATION: (("Văn bản ủy quyền",), _BAN_CHINH, "Văn bản ủy quyền"),
}
_ALLOWED = set(_ROUTES) | {_OTHER}
_DON_TYPES = (_DON_DE_NGHI, _DON_BIEN_DONG, _DON_GIA_HAN)


_TITLE_MAX = 45
_EXT_RE = re.compile(r"\.(pdf|jpe?g|png|heic|webp|tiff?|docx?|xlsx?)$", re.IGNORECASE)
_NAME_BAD_RE = re.compile(r"[()\[\]{}/\\.]")


def _clip_title(raw: Any) -> str:
    """Tên tài liệu ≤45 ký tự, cắt ở ranh giới từ (cổng cắt / từ chối tên dài); bỏ đuôi tệp; ngoặc, "/" và dấu chấm
    (cổng hiểu nhầm là đuôi tệp) thay bằng khoảng trắng."""
    text = " ".join(_NAME_BAD_RE.sub(" ", _EXT_RE.sub("", str(raw or "").strip())).split()).strip(" ,;:-")
    if len(text) > _TITLE_MAX:
        text = text[:_TITLE_MAX + 1].rsplit(" ", 1)[0][:_TITLE_MAX].rstrip(" ,;:-")
    return text


def _other_name(file_name: str, title: Any) -> str:
    """Giấy lạ: tiêu đề LLM đọc trên giấy → tên tệp bỏ đuôi → tên chung."""
    return _clip_title(title) or _clip_title(file_name) or "Giấy tờ kèm theo"


def _name_others(attachments: list[dict], titles: dict[int, str]) -> None:
    """Giấy lạ (loại other) mang tiêu đề LLM đọc trên giấy; tên khác làm sạch ≤45 ký tự, tệp gộp nhiều giấy giữ tên
    gốc; tên trùng trong cùng dòng đánh số " 2", " 3" — FE dựng tên tệp từ documentName, hai tệp cùng tên trong một
    dòng bị bộ chống trùng của cổng bỏ."""
    for item in attachments:
        file_name = str(item.get("fileName") or "")
        current = str(item.get("documentName") or "")
        if item.get("detectedType") == _OTHER:
            title = titles.get(item.get("fileIndex")) or ("" if current == file_name else current)
            item["documentName"] = _other_name(file_name, title)
        elif current != file_name:
            item["documentName"] = _clip_title(current) or current
    seen: dict[tuple, int] = {}
    for item in attachments:
        key = (item.get("componentIndex") or item.get("componentName"), item["documentName"])
        seen[key] = seen.get(key, 0) + 1
        if seen[key] > 1:
            suffix = f" {seen[key]}"
            base = item["documentName"]
            if len(base) + len(suffix) > _TITLE_MAX:
                base = base[:_TITLE_MAX - len(suffix) + 1].rsplit(" ", 1)[0][:_TITLE_MAX - len(suffix)].rstrip(" ,;:-")
            item["documentName"] = base + suffix



def normalize_doc_type(value: Any) -> str:
    folded = _fold(str(value or ""))
    for doc_type in _ALLOWED:
        if folded == _fold(doc_type):
            return doc_type
    return _OTHER


def _doc_types(raw: Any) -> list[str]:
    if not isinstance(raw, list):
        raw = [raw]
    out: list[str] = []
    for value in raw:
        doc_type = normalize_doc_type(value)
        if doc_type not in out:
            out.append(doc_type)
    return out


def targets(doc_type: str) -> tuple[int | str, ...]:
    """Chỗ nhận giấy; giấy lạ đi dòng 1 (Đơn)."""
    return _ROUTES[doc_type][0] if doc_type in _ROUTES else (_DON_ROW,)


def document_name(doc_type: str) -> str:
    return _ROUTES[doc_type][2] if doc_type in _ROUTES else ""


def place_label(target: int | str) -> str:
    return f"dòng {target}" if isinstance(target, int) else f"Thêm giấy tờ '{target}'"


def attachment(file_index: int, file_name: str, target: int | str, name: str, doc_type: str) -> dict:
    loai_ban = _ROUTES[doc_type][1] if doc_type in _ROUTES else _BAN_CHINH
    if isinstance(target, str):
        return {
            "fileIndex": file_index,
            "fileName": file_name,
            "documentName": name,
            "componentName": target,
            "loaiBan": loai_ban,
            "quantity": 1,
            "target": "add-document-dialog",
            "needsAddComponent": True,
            # Modal không tạo được dòng → FE đính chung dòng Đơn thay vì bỏ tệp.
            "fallbackComponentName": _ROWS[_DON_ROW],
            "detectedType": doc_type,
        }
    return {
        "fileIndex": file_index,
        "fileName": file_name,
        "documentName": name,
        "componentName": _ROWS[target],
        "componentIndex": target,
        "loaiBan": loai_ban,
        "target": "attp-row",
        # Cổng tick sẵn cả 15 dòng → FE bỏ tick hết trước khi đính, chỉ dòng có tệp được tick lại.
        "untickUnplannedRows": True,
        "needsAddComponent": False,
        "detectedType": doc_type,
    }


_ADD_ORDER = ("Giấy tờ nhân thân", "Trích lục bản đồ địa chính", "Tờ khai thuế, lệ phí", "Văn bản ủy quyền")


def ordered(items: list[dict]) -> list[dict]:
    """Dòng có sẵn theo STT, rồi các lần "+ Thêm giấy tờ" theo thứ tự ánh xạ (nhân thân, trích lục, tờ khai, ủy quyền)."""
    def key(item: dict) -> tuple[int, int]:
        if item["target"] == "attp-row":
            return 0, item["componentIndex"]
        name = item["componentName"]
        return 1, _ADD_ORDER.index(name) if name in _ADD_ORDER else len(_ADD_ORDER)
    return sorted(items, key=key)


def missing_don_warning(doc_types: set[str]) -> list[str]:
    if doc_types & set(_DON_TYPES):
        return []
    return ["Không thấy Đơn đề nghị (dòng 1) hay Đơn đăng ký biến động/gia hạn (dòng 5) trong giấy tờ tải lên — cán bộ "
            "bổ sung Đơn trước khi nộp."]


async def _classify_with_llm(documents: list[dict[str, Any]], titles: dict[int, str] | None = None) -> dict[int, list[str]]:
    if not documents:
        return {}
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": build_user_prompt(documents)},
    ]
    raw = await client.chat(messages, max_tokens=900, enable_thinking=settings.agent_reasoning)
    parsed = client.extract_json_block(raw)
    result: dict[int, list[str]] = {}
    for item in parsed.get("documents", []) or []:
        try:
            result[int(item.get("index"))] = _doc_types(item.get("docTypes", item.get("docType")))
            if titles is not None:
                titles[int(item.get("index"))] = str(item.get("tenGiay") or "")
        except (TypeError, ValueError, AttributeError):
            continue
    return result


def whole_file_items(file_index: int, file_name: str, doc_types: list[str]) -> tuple[list[dict], list[str]]:
    """Nguyên tệp vào MỌI chỗ của các loại giấy trong tệp; tệp gộp nhiều giấy giữ TÊN GỐC."""
    known = [doc_type for doc_type in doc_types if doc_type in _ROUTES]
    if not known:
        item = attachment(file_index, file_name, _DON_ROW, file_name, _OTHER)
        return [item], [f"Chưa nhận diện chắc loại giấy tờ cho '{file_name}' — tạm đính vào dòng {_DON_ROW} (Đơn); "
                        "cán bộ kiểm tra lại."]
    items: list[dict] = []
    used: set[int | str] = set()
    for doc_type in known:
        for target in targets(doc_type):
            if target in used:
                continue
            used.add(target)
            name = file_name if len(known) > 1 else document_name(doc_type)
            items.append(attachment(file_index, file_name, target, name, doc_type))
    warnings = []
    if len(known) > 1:
        places = ", ".join(place_label(item.get("componentIndex") or item["componentName"]) for item in items)
        warnings.append(f"'{file_name}' gộp nhiều giấy tờ — đính nguyên tệp vào {places}. Bật 'Có tách hồ sơ khi đính "
                        "kèm' để mỗi dòng chỉ nhận đúng trang của giấy đó.")
    return items, warnings


def build_plan_items(
    files: list[dict],
    ocr_results: list[dict] | None = None,
    llm_types: dict[int, list[str] | str] | None = None,
    titles: dict[int, str] | None = None,
) -> tuple[list[dict], list[str], list[dict]]:
    del ocr_results  # LLM-first: không suy luận rule từ OCR text ở đây.
    types_by_file = {index: _doc_types(raw) for index, raw in (llm_types or {}).items() if raw}
    attachments: list[dict] = []
    warnings: list[str] = []
    classified: list[dict] = []
    for index, file in enumerate(files):
        file_name = str(file.get("name") or f"file-{index + 1}")
        doc_types = types_by_file.get(index, [])
        items, notes = whole_file_items(index, file_name, doc_types)
        attachments.extend(items)
        warnings.extend(notes)
        classified.append({"fileName": file_name, "docTypes": doc_types,
                           "source": "llm" if index in types_by_file else "unknown",
                           "places": [item.get("componentIndex") or item["componentName"] for item in items]})
    if files:
        warnings.extend(missing_don_warning({doc_type for types in types_by_file.values() for doc_type in types}))
    _name_others(attachments, titles or {})
    return ordered(attachments), warnings, classified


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
    titles: dict[int, str] = {}
    if llm_documents:
        try:
            llm_types = await _classify_with_llm(llm_documents, titles)
        except Exception as exc:  # noqa: BLE001
            errors.append(f"attachment_agent: {exc}")
    llm_ms = int((time.monotonic() - started) * 1000)

    attachments, warnings, classified = build_plan_items(raw_files, ocr_results, llm_types, titles=titles)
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
