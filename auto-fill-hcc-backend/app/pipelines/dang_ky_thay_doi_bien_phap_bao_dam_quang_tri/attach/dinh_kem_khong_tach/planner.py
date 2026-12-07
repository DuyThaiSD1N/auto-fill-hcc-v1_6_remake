"""Đính kèm KHÔNG TÁCH cho 12 dòng thành phần hồ sơ trên cổng iGate Quảng Trị (đăng ký thay đổi biện pháp bảo đảm bằng
QSDĐ, 1.011442) — cài đặt tách tắt.

Bảng 12 dòng (mat-checkbox + Số bản + Loại bản + "Chọn tệp tin", engine FE `attp-row`; cổng tick sẵn cả 12 dòng nên FE bỏ
tick hết rồi chỉ tick lại dòng có tệp). Ánh xạ thành phần hồ sơ (2 ảnh ánh xạ hồ sơ mẫu Đặng Văn Lộc / Đặng Văn Hải +
file mapping sheet "Thành phần hồ sơ"):

  dòng 1:  "Giấy chứng nhận đã cấp"                                   -> gcn (1 Bản chính)
  dòng 2:  "Phiếu yêu cầu … đăng ký thay đổi nội dung biện pháp bảo đảm … theo Mẫu số 02a" -> phieu_yeu_cau (radio "1 Bản
           chính"); Mau so 02a_dang ky thay doi.docx chỉ là mẫu trống, không đính
  dòng 3:  điểm b khoản 1 Điều 18 — thêm Giấy chứng nhận đối với tài sản -> KHÔNG tự đính (Giấy chứng nhận đã ở dòng 1)
  dòng 4:  "Văn bản chuyển giao quyền đòi nợ, chuyển giao nghĩa vụ"   -> chuyen_giao (Bản sao)
  dòng 5:  "Văn bản khác chứng minh có căn cứ đăng ký thay đổi"       -> can_cu_khac (Bản sao): quyết định đổi tên ngân hàng…
  dòng 6:  "Văn bản sửa đổi, bổ sung hợp đồng bảo đảm"                 -> hd_sua_doi (Bản sao)
  dòng 7:  "(i) … thông qua người đại diện thì văn bản có nội dung về đại diện" -> dai_dien (Bản sao) + CCCD của bên ủy
           quyền / bên được ủy quyền đính CHUNG dòng này (danh mục không có dòng CCCD)
  dòng 8:  "(ii) chi nhánh … phòng giao dịch của pháp nhân là tổ chức tín dụng" -> giao_nhiem_vu (Bản sao)
  dòng 9:  "(iii) … được miễn nghĩa vụ nộp phí"                       -> mien_phi
  dòng 10: "(iv) … gồm nhiều người"                                    -> nhieu_chu_the
  dòng 11: "(v) … Công ty quản lý tài sản … bên nhận bảo đảm mới"      -> ben_nhan_moi
  dòng 12: "(vi) … Mẫu số 01đ hoặc Mẫu số 02đ"                          -> danh_muc
  "+ Thêm giấy tờ": hợp đồng thế chấp gốc, giấy chứng nhận đăng ký doanh nghiệp / hoạt động chi nhánh, giấy chưa nhận diện,
           CCCD khi hồ sơ không có văn bản đại diện — CHỈ khi tệp không vào dòng nào. Modal không thêm được dòng thì FE đính
           chung dòng 2.

KHÔNG TÁCH: mỗi file đính NGUYÊN KHỐI vào MỖI dòng của các loại giấy nó chứa (mỗi dòng một lần); file gộp nhiều giấy giữ
TÊN GỐC. Hồ sơ mẫu: so do.pdf → dòng 1, phieu yc thay doi.pdf → dòng 2, qd.pdf (QĐ 1919 + QĐ 322,
6 trang) → dòng 5, uy quyen.pdf + 2 tệp CCCD → dòng 7; các dòng còn lại bỏ tích.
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
_OTHER = "other"
_IDENTITY = "identity"
_GCN_ROW = 1
_PHIEU_ROW = 2
_DAI_DIEN_ROW = 7
_BAN_CHINH = "Bản chính"
_BAN_SAO = "Bản sao"
_CCCD = "Căn cước công dân"
_GIAY_TO_KHAC = "Giấy tờ khác"

# STT -> đoạn chữ của cột "Tên giấy tờ" (FE khớp chuỗi con sau khi bỏ dấu; dòng 2 cổng in lặp "Phiếu yêu cầu yêu cầu").
_ROWS: dict[int, str] = {
    1: "Giấy chứng nhận đã cấp",
    2: "đăng ký thay đổi nội dung biện pháp bảo đảm bằng quyền sử dụng đất, tài sản gắn liền với đất theo Mẫu số 02a",
    3: "Trường hợp đăng ký thay đổi quy định tại điểm b khoản 1 Điều 18",
    4: "Văn bản chuyển giao quyền đòi nợ, chuyển giao nghĩa vụ",
    5: "Văn bản khác chứng minh có căn cứ đăng ký thay đổi",
    6: "Văn bản sửa đổi, bổ sung hợp đồng bảo đảm",
    7: "Trường hợp thực hiện thông qua người đại diện thì văn bản có nội dung về đại diện",
    8: "chi nhánh hoặc phòng giao dịch của pháp nhân là tổ chức tín dụng",
    9: "Trường hợp được miễn nghĩa vụ nộp phí",
    10: "Trường hợp bên bảo đảm hoặc bên nhận bảo đảm gồm nhiều người",
    11: "trở thành bên nhận bảo đảm mới",
    12: "Trường hợp thay đổi bên nhận bảo đảm quy định tại điểm a khoản 1 và khoản 2 Điều 18",
}

# Loại giấy -> (chỗ nhận, loại bản, tên tài liệu khi đính). Chỗ nhận: STT dòng, hoặc tên dòng tạo qua "+ Thêm giấy tờ".
# CCCD: dòng 7 khi hồ sơ có văn bản đại diện (xem target()), không thì "+ Thêm giấy tờ".
_ROUTES: dict[str, tuple[int | str, str, str]] = {
    "gcn": (_GCN_ROW, _BAN_CHINH, "Giấy chứng nhận đã cấp"),
    "phieu_yeu_cau": (_PHIEU_ROW, _BAN_CHINH,
                      "Phiếu yêu cầu thay đổi biện pháp bảo đảm"),
    "chuyen_giao": (4, _BAN_SAO, "Văn bản chuyển giao quyền đòi nợ, nghĩa vụ"),
    "can_cu_khac": (5, _BAN_SAO, "Văn bản chứng minh căn cứ đăng ký thay đổi"),
    "hd_sua_doi": (6, _BAN_SAO, "Văn bản sửa đổi, bổ sung hợp đồng bảo đảm"),
    "dai_dien": (_DAI_DIEN_ROW, _BAN_SAO, "Văn bản về việc đại diện"),
    "giao_nhiem_vu": (8, _BAN_SAO, "Văn bản pháp nhân giao nhiệm vụ cho chi nhánh"),
    "mien_phi": (9, _BAN_SAO, "Giấy tờ chứng minh miễn phí đăng ký"),
    "nhieu_chu_the": (10, _BAN_SAO, "Văn bản đại diện nhiều bên bảo đảm"),
    "ben_nhan_moi": (11, _BAN_SAO, "Văn bản xác định bên nhận bảo đảm mới"),
    "danh_muc": (12, _BAN_SAO, "Danh mục văn bản Mẫu số 01đ, 02đ"),
    "hop_dong_the_chap": ("Hợp đồng thế chấp", _BAN_SAO, "Hợp đồng thế chấp"),
    "dkdn": ("Giấy chứng nhận đăng ký doanh nghiệp", _BAN_SAO, "Giấy chứng nhận đăng ký doanh nghiệp"),
    _IDENTITY: (_CCCD, _BAN_SAO, _CCCD),
}
_ALLOWED = set(_ROUTES) | {_OTHER}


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
    return next((doc_type for doc_type in _ALLOWED if folded == _fold(doc_type)), _OTHER)


def doc_types(raw: Any) -> list[str]:
    out: list[str] = []
    for value in raw if isinstance(raw, list) else [raw]:
        doc_type = normalize_doc_type(value)
        if doc_type not in out:
            out.append(doc_type)
    return out


def target(doc_type: str, has_representation: bool = False) -> int | str:
    if doc_type == _IDENTITY and has_representation:
        return _DAI_DIEN_ROW  # ảnh ánh xạ: CCCD đính chung dòng văn bản đại diện
    return _ROUTES[doc_type][0] if doc_type in _ROUTES else _GIAY_TO_KHAC


def place_label(place: int | str) -> str:
    return f"dòng {place}" if isinstance(place, int) else f"Thêm giấy tờ '{place}'"


def attachment(file_index: int, file_name: str, place: int | str, name: str, doc_type: str) -> dict:
    loai_ban = _ROUTES[doc_type][1] if doc_type in _ROUTES else _BAN_SAO
    if isinstance(place, str):
        return {
            "fileIndex": file_index,
            "fileName": file_name,
            "documentName": name,
            "componentName": place,
            "loaiBan": loai_ban,
            "quantity": 1,
            "target": "add-document-dialog",
            "needsAddComponent": True,
            # Modal không tạo được dòng → FE đính chung dòng Phiếu yêu cầu thay vì bỏ tệp.
            "fallbackComponentName": _ROWS[_PHIEU_ROW],
            "detectedType": doc_type,
        }
    return {
        "fileIndex": file_index,
        "fileName": file_name,
        "documentName": name,
        "componentName": _ROWS[place],
        "componentIndex": place,
        "loaiBan": loai_ban,
        "quantity": 1,
        "target": "attp-row",
        # Cổng tick sẵn cả 12 dòng → FE bỏ tick hết trước khi đính, chỉ dòng có tệp được tick lại.
        "untickUnplannedRows": True,
        "needsAddComponent": False,
        "detectedType": doc_type,
    }


def whole_file_items(file_index: int, file_name: str, types: list[str],
                     has_representation: bool = False) -> tuple[list[dict], list[str]]:
    """Nguyên tệp vào MỖI dòng của các loại giấy trong tệp; giấy ngoài danh mục chỉ "+ Thêm giấy tờ" khi tệp không vào dòng
    nào. Tệp gộp nhiều giấy hoặc giấy lạ giữ TÊN GỐC."""
    known = [doc_type for doc_type in types if doc_type != _OTHER] or [_OTHER]
    places: dict[int | str, str] = {}
    for doc_type in known:
        place = target(doc_type, has_representation)
        if isinstance(place, int):
            places.setdefault(place, doc_type)
    if not places:
        for doc_type in known:
            places.setdefault(target(doc_type, has_representation), doc_type)
    bundled = len(known) > 1
    items = [attachment(file_index, file_name, place,
                        file_name if bundled or doc_type == _OTHER else _ROUTES[doc_type][2], doc_type)
             for place, doc_type in sorted(places.items(), key=lambda pair: (isinstance(pair[0], str), str(pair[0])))]
    warnings = []
    if known == [_OTHER]:
        warnings.append(f"Chưa nhận diện chắc loại giấy tờ cho '{file_name}' — tạm đính qua '+ Thêm giấy tờ' (tên "
                        f"'{_GIAY_TO_KHAC}'); cán bộ kiểm tra lại.")
    elif len(places) > 1:
        warnings.append(f"'{file_name}' gộp nhiều giấy tờ — đính nguyên file vào "
                        f"{', '.join(place_label(item.get('componentIndex') or item['componentName']) for item in items)}."
                        " Bật 'Có tách hồ sơ khi đính kèm' để mỗi chỗ chỉ nhận đúng trang của giấy đó.")
    return items, warnings


def missing_warnings(found: set[str]) -> list[str]:
    out = []
    if "gcn" not in found:
        out.append(f"Không thấy Giấy chứng nhận đã cấp (dòng {_GCN_ROW}) — scan đủ các trang, kèm trang những thay đổi sau "
                   "khi cấp.")
    if "phieu_yeu_cau" not in found:
        out.append(f"Không thấy Phiếu yêu cầu đăng ký thay đổi Mẫu số 02a (dòng {_PHIEU_ROW}) — cán bộ bổ sung trước khi "
                   "nộp.")
    if not found & {"chuyen_giao", "can_cu_khac", "hd_sua_doi"}:
        out.append("Không thấy văn bản làm căn cứ thay đổi (dòng 4 chuyển giao quyền đòi nợ, dòng 5 văn bản khác chứng minh "
                   "căn cứ, dòng 6 văn bản sửa đổi, bổ sung hợp đồng bảo đảm) — bổ sung văn bản ghi ở Phiếu mục 2.")
    return out


def build_plan_items(
    files: list[dict],
    ocr_results: list[dict] | None = None,
    llm_types: dict[int, list[str] | str] | None = None,
    titles: dict[int, str] | None = None,
) -> tuple[list[dict], list[str], list[dict]]:
    del ocr_results  # LLM-first: không suy luận rule từ OCR text ở đây.
    types_by_file = {index: doc_types(raw) for index, raw in (llm_types or {}).items() if raw}
    found = {doc_type for types in types_by_file.values() for doc_type in types}
    has_representation = "dai_dien" in found
    attachments: list[dict] = []
    warnings: list[str] = []
    classified: list[dict] = []
    for index, file in enumerate(files):
        file_name = str(file.get("name") or f"file-{index + 1}")
        types = types_by_file.get(index, [])
        items, notes = whole_file_items(index, file_name, types, has_representation)
        attachments.extend(items)
        warnings.extend(notes)
        classified.append({"fileName": file_name, "docTypes": types,
                           "source": "llm" if index in types_by_file else "unknown",
                           "places": [item.get("componentIndex") or item["componentName"] for item in items]})
    if files:
        warnings.extend(missing_warnings(found))
    attachments.sort(key=lambda item: item.get("componentIndex") or 99)
    _name_others(attachments, titles or {})
    return attachments, warnings, classified


async def _classify_with_llm(documents: list[dict[str, Any]], titles: dict[int, str] | None = None) -> dict[int, list[str]]:
    if not documents:
        return {}
    messages = [{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": build_user_prompt(documents)}]
    raw = await client.chat(messages, max_tokens=900, enable_thinking=settings.agent_reasoning)
    parsed = client.extract_json_block(raw)
    result: dict[int, list[str]] = {}
    for item in parsed.get("documents", []) or []:
        try:
            result[int(item.get("index"))] = doc_types(item.get("docTypes", item.get("docType")))
            if titles is not None:
                titles[int(item.get("index"))] = str(item.get("tenGiay") or "")
        except (TypeError, ValueError, AttributeError):
            continue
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
