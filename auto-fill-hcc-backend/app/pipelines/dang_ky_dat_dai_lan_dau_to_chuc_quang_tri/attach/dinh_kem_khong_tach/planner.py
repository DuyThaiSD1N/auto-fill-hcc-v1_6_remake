"""Đính kèm KHÔNG TÁCH cho 8 dòng thành phần hồ sơ trên cổng iGate Quảng Trị (1.012753) — cài đặt tách tắt.

Bảng 8 dòng (mat-checkbox + radio "1 Bản chính / 1 Bản sao" + "Chọn tệp tin", engine FE `attp-row`; cổng tick sẵn cả 8
dòng nên FE bỏ tick hết rồi chỉ tick lại dòng có tệp). Ánh xạ thành phần hồ sơ (ảnh ánh xạ của người dùng, quy trình
"không phải nộp tiền"):

  dòng 1: báo cáo rà soát hiện trạng sử dụng đất Mẫu 15d      -> KHÔNG đính (UBND xã lập)
  dòng 2: sơ đồ / trích lục bản đồ / mảnh trích đo thửa đất   -> manh_trich_do
  dòng 3: hồ sơ thiết kế xây dựng / công trình miễn giấy phép -> ho_so_thiet_ke_xay_dung, giay_xac_nhan_xay_dung
  dòng 4: quyết định vị trí đóng quân (quốc phòng, an ninh)    -> không có loại giấy riêng
  dòng 5: chứng từ thực hiện nghĩa vụ tài chính               -> chung_tu_tai_chinh, to_khai_thue
  dòng 6: văn bản về việc đại diện                             -> authorization
  dòng 7: văn bản thỏa thuận cấp chung một Giấy chứng nhận     -> thoa_thuan_cap_chung
  dòng 8: Đơn đăng ký đất đai (eform Mus15DKLD)               -> don_dang_ky (+ danh sách người sử dụng chung Mẫu
                                                                  13a, CCCD nằm chung file, giấy lạ)
  "+ Thêm giấy tờ": căn cước công dân (1 Bản sao) và giấy tờ không có dòng riêng (nguồn gốc đất, thừa kế, xử phạt…).
                    Modal không thêm được dòng thì FE đính chung dòng 8.

Quy trình "phải nộp tiền" xếp 8 dòng theo thứ tự khác (sơ đồ 1, rà soát 2, nghĩa vụ tài chính 3, thiết kế 4, đóng quân
5, thỏa thuận 6, đại diện 7, Đơn 8): FE chỉ dùng STT khi tên dòng ở STT đó khớp, không khớp thì dò theo tên — mỗi tên dưới
đây chỉ khớp đúng một dòng ở cả hai thứ tự.

KHÔNG TÁCH: MỖI FILE ĐÍNH NGUYÊN KHỐI, MỘT LẦN, vào chỗ của giấy chính trong file (thứ tự ưu tiên của bản Khánh Hòa: Đơn
trước, CCCD sau) — file Đơn gộp CCCD chỉ vào dòng 8, file chỉ có CCCD vào "Thêm giấy tờ". File gộp nhiều giấy giữ TÊN
GỐC; giấy có chỗ riêng mà nằm chung file thì cảnh báo cán bộ "đã nộp chung", không đính lặp. Phân loại dùng lại bộ loại
giấy + LLM của bản Khánh Hòa (dang_ky_dat_dai_lan_dau_khanh_hoa.attach).
"""

import re
import time
from typing import Any

from app.pipelines._shared import fold
from app.pipelines.dang_ky_dat_dai_lan_dau_khanh_hoa.attach.planner import (
    _LLM_TEXT_MAX_CHARS,
    _OTHER,
    _classify_with_llm,
    _doc_types,
    _ocr_for_classify,
    _primary,
)
from app.process.schemas import FileItem

_OCR_TYPES = {"image/jpeg", "image/png", "image/jpg", "application/pdf"}
_DON_ROW = 8
_BAN_CHINH = "Bản chính"
_BAN_SAO = "Bản sao"

# STT (thứ tự quy trình "không phải nộp tiền") -> đoạn chữ của cột "Tên giấy tờ"; dòng 1 (báo cáo rà soát do UBND xã
# lập) và dòng 4 (đơn vị quân đội, công an) không bao giờ đính nên không khai.
_ROWS: dict[int, str] = {
    2: "Sơ đồ hoặc bản trích lục bản đồ địa chính hoặc mảnh trích đo bản đồ địa chính thửa đất",
    3: "Hồ sơ thiết kế xây dựng công trình",
    5: "Chứng từ thực hiện nghĩa vụ tài chính",
    6: "Văn bản về việc đại diện theo quy định của pháp luật về dân sự",
    7: "Văn bản thỏa thuận về việc cấp chung một Giấy chứng nhận",
    8: "Đơn đăng ký đất đai, tài sản gắn liền với đất",
}

# Loại giấy (bộ loại của bản Khánh Hòa) -> (chỗ nhận, loại bản, tên tài liệu khi đính). Chỗ nhận: STT dòng, hoặc tên dòng
# tạo qua "+ Thêm giấy tờ".
_ROUTES: dict[str, tuple[int | str, str, str]] = {
    "don_dang_ky": (_DON_ROW, _BAN_CHINH, "Đơn đăng ký đất đai, tài sản gắn liền với đất"),
    "manh_trich_do": (2, _BAN_CHINH, "Sơ đồ, trích lục, mảnh trích đo thửa đất"),
    "ho_so_thiet_ke_xay_dung": (3, _BAN_CHINH, "Hồ sơ thiết kế, nghiệm thu công trình"),
    "giay_xac_nhan_xay_dung": (3, _BAN_CHINH, "Giấy xác nhận đủ điều kiện tồn tại công trình"),
    "chung_tu_tai_chinh": (5, _BAN_CHINH, "Chứng từ thực hiện nghĩa vụ tài chính"),
    "to_khai_thue": (5, _BAN_CHINH, "Tờ khai lệ phí trước bạ, thuế thu nhập"),
    "authorization": (6, _BAN_CHINH, "Văn bản đại diện, ủy quyền"),
    "thoa_thuan_cap_chung": (7, _BAN_CHINH, "Văn bản thỏa thuận cấp chung Giấy chứng nhận"),
    # Bảng không có dòng riêng -> "+ Thêm giấy tờ".
    "identity": ("Căn cước công dân", _BAN_SAO, "Căn cước công dân"),
    "xac_nhan_cmnd_cccd": ("Giấy xác nhận số định danh cá nhân", _BAN_SAO,
                           "Giấy xác nhận số định danh cá nhân"),
    "giay_to_chuyen_quyen": ("Giấy tờ chuyển quyền sử dụng đất", _BAN_SAO, "Giấy tờ chuyển quyền sử dụng đất"),
    "thua_ke": ("Giấy tờ nhận thừa kế quyền sử dụng đất", _BAN_SAO, "Giấy tờ nhận thừa kế quyền sử dụng đất"),
    "thua_ke_chuyen_quyen": ("Giấy tờ thừa kế và chuyển quyền sử dụng đất", _BAN_SAO,
                             "Giấy tờ thừa kế và chuyển quyền sử dụng đất"),
    "giay_to_dieu_137": ("Giấy tờ về quyền sử dụng đất theo Điều 137", _BAN_SAO,
                         "Giấy tờ về quyền sử dụng đất Điều 137"),
    "giao_dat_khong_dung_tham_quyen": ("Giấy tờ giao đất không đúng thẩm quyền", _BAN_SAO,
                                       "Giấy tờ giao đất không đúng thẩm quyền"),
    "van_ban_thanh_vien_ho_gia_dinh": ("Văn bản xác định thành viên hộ gia đình", _BAN_SAO,
                                       "Văn bản xác định thành viên hộ gia đình"),
    "thua_dat_lien_ke": ("Giấy tờ về quyền đối với thửa đất liền kề", _BAN_SAO,
                         "Giấy tờ xác lập quyền với thửa đất liền kề"),
    "quyet_dinh_xu_phat": ("Quyết định xử phạt vi phạm hành chính", _BAN_SAO,
                           "Quyết định xử phạt VPHC và chứng từ nộp phạt"),
    "xu_phat_hanh_chinh": ("Giấy tờ liên quan xử phạt vi phạm hành chính", _BAN_SAO,
                           "Giấy tờ xử phạt vi phạm hành chính về đất đai"),
}

# Danh sách người sử dụng chung (Mẫu 13a) đứng riêng một file: LLM có lượt trả "other" → vẫn là phụ lục của Đơn.
_DANH_SACH_SU_DUNG_CHUNG = "danh sach nhung nguoi su dung chung"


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



def target(doc_type: str) -> int | str:
    return _ROUTES[doc_type][0] if doc_type in _ROUTES else _DON_ROW


def place_label(place: int | str) -> str:
    return f"dòng {place}" if isinstance(place, int) else f"Thêm giấy tờ '{place}'"


def attachment(file_index: int, file_name: str, place: int | str, name: str, doc_type: str) -> dict:
    loai_ban = _ROUTES[doc_type][1] if doc_type in _ROUTES else _BAN_CHINH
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
            # Modal không tạo được dòng → FE đính chung dòng Đơn thay vì bỏ tệp.
            "fallbackComponentName": _ROWS[_DON_ROW],
            "detectedType": doc_type,
        }
    return {
        "fileIndex": file_index,
        "fileName": file_name,
        "documentName": name,
        "componentName": _ROWS[place],
        "componentIndex": place,
        "loaiBan": loai_ban,
        "target": "attp-row",
        # Cổng tick sẵn cả 8 dòng → FE bỏ tick hết trước khi đính, chỉ dòng có tệp được tick lại.
        "untickUnplannedRows": True,
        "needsAddComponent": False,
        "detectedType": doc_type,
    }


def _rule_types(text: str) -> list[str]:
    return ["don_dang_ky"] if _DANH_SACH_SU_DUNG_CHUNG in fold(text) else []


def build_plan_items(
    files: list[dict],
    ocr_results: list[dict] | None = None,
    llm_types: dict[int, list[str] | str] | None = None,
    titles: dict[int, str] | None = None,
) -> tuple[list[dict], list[str], list[dict]]:
    llm_types = llm_types or {}
    texts = {item.get("name"): str(item.get("text") or "") for item in ocr_results or []}
    attachments: list[dict] = []
    warnings: list[str] = []
    classified: list[dict] = []
    for index, file in enumerate(files):
        file_name = str(file.get("name") or f"file-{index + 1}")
        raw_types = llm_types.get(index)
        doc_types = _doc_types({"docTypes": raw_types}) if raw_types else []
        source = "llm" if raw_types else "unknown"
        # LLM-first: dò chữ chỉ dự phòng khi LLM không trả kết quả cho tệp; LLM trả other thì giữ other.
        if not raw_types and (rule := _rule_types(texts.get(file.get("name"), ""))):
            doc_types, source = rule, "rule"
        doc_type = _primary(doc_types)
        place = target(doc_type)
        name = _ROUTES[doc_type][2] if doc_type in _ROUTES else file_name
        # Giấy có chỗ riêng mà nằm chung file: không đính lặp, báo cán bộ.
        bundled = {target(other): _ROUTES[other][2] for other in doc_types
                   if other in _ROUTES and target(other) != place}
        if bundled:
            name = file_name
        attachments.append(attachment(index, file_name, place, name, doc_type))
        classified.append({"fileName": file_name, "docType": doc_type, "docTypes": doc_types, "source": source,
                           "place": place})
        if doc_type == _OTHER:
            warnings.append(f"Chưa nhận diện chắc loại giấy tờ cho '{file_name}' — tạm đính vào dòng {_DON_ROW} (Đơn "
                            "đăng ký đất đai); cán bộ kiểm tra lại.")
        elif bundled:
            places = "; ".join(f"{label} ({place_label(other)})" for other, label in bundled.items())
            warnings.append(f"'{file_name}' gộp nhiều giấy tờ — đính nguyên file một lần ở {place_label(place)}, đã nộp "
                            f"chung, không đính lại ở: {places}.")
    _name_others(attachments, titles or {})
    return attachments, warnings, classified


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
    llm_documents: list[dict[str, Any]] = [
        {"index": index, "text": str(by_name.get(file.get("name"), {}).get("text") or "")[:_LLM_TEXT_MAX_CHARS]}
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
