"""Đính kèm KHÔNG TÁCH cho đăng ký thay đổi biện pháp bảo đảm (1.011442, Lào Cai, cổng iGate mới) — cài đặt tách tắt.

Bước 2 "Thành phần hồ sơ hệ thống" (crawl 09/12/2026 ở dichvucongtest.laocai.gov.vn, Chi nhánh VPĐKĐĐ khu vực Lào Cai -
Cam Đường) là bảng 12 dòng (mat-checkbox + "Loại bản" + "Scan / Chọn tệp tin", engine FE ``attp-row``, có ô "Chọn/Bỏ chọn
tất cả" và nút "Thêm giấy tờ"). CÙNG 12 thành phần với bảng iGate Quảng Trị cùng mã nhưng THỨ TỰ KHÁC → dùng lại phân
loại LLM (prompt, loại giấy, loại bản, tên tài liệu) của dang_ky_thay_doi_bien_phap_bao_dam_quang_tri, bảng dòng riêng:

  dòng 1 : điểm b khoản 1 Điều 18 — thêm Giấy chứng nhận đối với tài sản -> KHÔNG tự đính (Giấy chứng nhận vào dòng 6)
  dòng 2 : Văn bản khác chứng minh có căn cứ đăng ký thay đổi            -> can_cu_khac (QĐ đổi tên ngân hàng…)
  dòng 3 : Văn bản sửa đổi, bổ sung hợp đồng bảo đảm                     -> hd_sua_doi
  dòng 4 : Văn bản chuyển giao quyền đòi nợ, chuyển giao nghĩa vụ        -> chuyen_giao
  dòng 5 : Phiếu yêu cầu theo Mẫu số 02a                                 -> phieu_yeu_cau (Bản chính)
  dòng 6 : Giấy chứng nhận (bản gốc)                                     -> gcn (Bản chính)
  dòng 7 : được miễn nghĩa vụ nộp phí                                    -> mien_phi
  dòng 8 : Công ty quản lý tài sản … trở thành bên nhận bảo đảm mới      -> ben_nhan_moi
  dòng 9 : thông qua người đại diện                                      -> dai_dien + CCCD đính chung (như Quảng Trị)
  dòng 10: chi nhánh / phòng giao dịch của pháp nhân là tổ chức tín dụng -> giao_nhiem_vu
  dòng 11: Danh mục văn bản Mẫu số 01đ / 02đ                             -> danh_muc (cổng chỉ có Bản sao)
  dòng 12: bên bảo đảm / bên nhận bảo đảm gồm nhiều người                -> nhieu_chu_the
  "Thêm giấy tờ": hợp đồng thế chấp gốc, giấy chứng nhận đăng ký doanh nghiệp, giấy chưa nhận diện, CCCD khi hồ sơ không
  có văn bản đại diện — CHỈ khi tệp không vào dòng nào; modal không thêm được dòng thì FE đính chung dòng 5.

Cổng TÍCH SẴN cả 12 dòng → mọi mục dòng gửi ``untickUnplannedRows`` để FE bỏ chọn rồi chỉ tích dòng có tệp. KHÔNG TÁCH:
mỗi tệp đính NGUYÊN KHỐI vào MỖI dòng của các loại giấy nó chứa; tệp gộp nhiều giấy giữ TÊN GỐC.
"""

import time
from typing import Any

from app.config import settings
from app.pipelines._shared.documents import representative_excerpt
from app.pipelines.dang_ky_dat_dai_lan_dau_khanh_hoa.attach.planner import _LLM_TEXT_MAX_CHARS, _ocr_for_classify
from app.pipelines.dang_ky_thay_doi_bien_phap_bao_dam_quang_tri.attach.dinh_kem_khong_tach import planner as _qt
from app.pipelines.dang_ky_thay_doi_bien_phap_bao_dam_quang_tri.attach.dinh_kem_khong_tach.prompt import (
    SYSTEM_PROMPT as _SYSTEM_PROMPT_QT,
)
from app.pipelines.dang_ky_thay_doi_bien_phap_bao_dam_quang_tri.attach.dinh_kem_khong_tach.prompt import (
    build_user_prompt,
)
from app.process.schemas import FileItem
from app.services.llm import client

# Loại giấy của thủ tục không đổi theo tỉnh; chỉ câu giới thiệu cổng.
SYSTEM_PROMPT = _SYSTEM_PROMPT_QT.replace("tỉnh Quảng Trị", "tỉnh Lào Cai")

_OCR_TYPES = {"image/jpeg", "image/png", "image/jpg", "application/pdf"}
_OTHER = _qt._OTHER
_IDENTITY = _qt._IDENTITY
_GIAY_TO_KHAC = _qt._GIAY_TO_KHAC
_PHIEU_ROW = 5
_GCN_ROW = 6
_DAI_DIEN_ROW = 9

# STT -> đoạn chữ của cột "Tên giấy tờ" (FE khớp chuỗi con sau khi bỏ dấu; mỗi đoạn chỉ có trong đúng một dòng).
_ROWS: dict[int, str] = {
    1: "Trường hợp đăng ký thay đổi quy định tại điểm b khoản 1 Điều 18",
    2: "Văn bản khác chứng minh có căn cứ đăng ký thay đổi",
    3: "Văn bản sửa đổi, bổ sung hợp đồng bảo đảm",
    4: "Văn bản chuyển giao quyền đòi nợ, chuyển giao nghĩa vụ",
    5: "Phiếu yêu cầu theo Mẫu số 02a",
    6: "trong trường hợp tài sản bảo đảm có Giấy chứng nhận",
    7: "Trường hợp được miễn nghĩa vụ nộp phí",
    8: "trở thành bên nhận bảo đảm mới",
    9: "Trường hợp thực hiện thông qua người đại diện thì văn bản có nội dung về đại diện",
    10: "chi nhánh hoặc phòng giao dịch của pháp nhân là tổ chức tín dụng",
    11: "Trường hợp thay đổi bên nhận bảo đảm quy định tại điểm a khoản 1 và khoản 2 Điều 18",
    12: "Trường hợp bên bảo đảm hoặc bên nhận bảo đảm gồm nhiều người",
}

# Loại giấy -> STT dòng trên cổng Lào Cai. Loại không có ở đây (hợp đồng thế chấp gốc, ĐKDN, CCCD) đi "Thêm giấy tờ" với
# tên dòng của bản Quảng Trị.
_ROW_BY_TYPE: dict[str, int] = {
    "can_cu_khac": 2,
    "hd_sua_doi": 3,
    "chuyen_giao": 4,
    "phieu_yeu_cau": _PHIEU_ROW,
    "gcn": _GCN_ROW,
    "mien_phi": 7,
    "ben_nhan_moi": 8,
    "dai_dien": _DAI_DIEN_ROW,
    "giao_nhiem_vu": 10,
    "danh_muc": 11,
    "nhieu_chu_the": 12,
}


def target(doc_type: str, has_representation: bool = False) -> int | str:
    if doc_type == _IDENTITY and has_representation:
        return _DAI_DIEN_ROW  # CCCD bên ủy quyền / được ủy quyền đính chung dòng văn bản đại diện
    if doc_type in _ROW_BY_TYPE:
        return _ROW_BY_TYPE[doc_type]
    if doc_type in _qt._ROUTES:
        return _qt._ROUTES[doc_type][0]
    return _GIAY_TO_KHAC


def place_label(place: int | str) -> str:
    return f"dòng {place}" if isinstance(place, int) else f"Thêm giấy tờ '{place}'"


def attachment(file_index: int, file_name: str, place: int | str, name: str, doc_type: str) -> dict:
    loai_ban = _qt._ROUTES[doc_type][1] if doc_type in _qt._ROUTES else _qt._BAN_SAO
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
        # Cổng tích sẵn cả 12 dòng → FE bỏ tích hết trước khi đính, chỉ dòng có tệp được tích lại.
        "untickUnplannedRows": True,
        "needsAddComponent": False,
        "detectedType": doc_type,
    }


def whole_file_items(file_index: int, file_name: str, types: list[str],
                     has_representation: bool = False) -> tuple[list[dict], list[str]]:
    """Nguyên tệp vào MỖI dòng của các loại giấy trong tệp; giấy ngoài danh mục chỉ "Thêm giấy tờ" khi tệp không vào dòng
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
                        file_name if bundled or doc_type == _OTHER else _qt._ROUTES[doc_type][2], doc_type)
             for place, doc_type in sorted(places.items(), key=lambda pair: (isinstance(pair[0], str), str(pair[0])))]
    warnings = []
    if known == [_OTHER]:
        warnings.append(f"Chưa nhận diện chắc loại giấy tờ cho '{file_name}' — tạm đính qua 'Thêm giấy tờ' (tên "
                        f"'{_GIAY_TO_KHAC}'); cán bộ kiểm tra lại.")
    elif len(places) > 1:
        warnings.append(f"'{file_name}' gộp nhiều giấy tờ — đính nguyên file vào "
                        f"{', '.join(place_label(item.get('componentIndex') or item['componentName']) for item in items)}."
                        " Bật cài đặt \"Tách giấy tờ\" để mỗi chỗ chỉ nhận đúng trang của giấy đó.")
    return items, warnings


def missing_warnings(found: set[str]) -> list[str]:
    out = []
    if "gcn" not in found:
        out.append(f"Không thấy Giấy chứng nhận (dòng {_GCN_ROW}) — scan đủ các trang, kèm trang những thay đổi sau khi "
                   "cấp.")
    if "phieu_yeu_cau" not in found:
        out.append(f"Không thấy Phiếu yêu cầu đăng ký thay đổi Mẫu số 02a (dòng {_PHIEU_ROW}) — cán bộ bổ sung trước khi "
                   "nộp.")
    if not found & {"chuyen_giao", "can_cu_khac", "hd_sua_doi"}:
        out.append("Không thấy văn bản làm căn cứ thay đổi (dòng 2 văn bản khác chứng minh căn cứ, dòng 3 văn bản sửa "
                   "đổi, bổ sung hợp đồng bảo đảm, dòng 4 chuyển giao quyền đòi nợ) — bổ sung văn bản ghi ở Phiếu mục 2.")
    return out


def build_plan_items(
    files: list[dict],
    ocr_results: list[dict] | None = None,
    llm_types: dict[int, list[str] | str] | None = None,
    titles: dict[int, str] | None = None,
) -> tuple[list[dict], list[str], list[dict]]:
    del ocr_results  # LLM-first: không suy luận rule từ OCR text ở đây.
    types_by_file = {index: _qt.doc_types(raw) for index, raw in (llm_types or {}).items() if raw}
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
    _qt._name_others(attachments, titles or {})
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
            result[int(item.get("index"))] = _qt.doc_types(item.get("docTypes", item.get("docType")))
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
