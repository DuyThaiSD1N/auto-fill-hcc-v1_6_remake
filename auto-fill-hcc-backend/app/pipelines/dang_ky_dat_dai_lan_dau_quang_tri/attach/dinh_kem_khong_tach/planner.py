"""Đính kèm KHÔNG TÁCH cho 20 dòng thành phần hồ sơ trên cổng iGate Quảng Trị (1.013978) — cài đặt tách tắt.

Bảng 20 dòng (mat-checkbox + radio Bản chính/Bản sao + "Chọn tệp tin", engine FE `attp-row`; cổng tick sẵn cả 20 dòng nên
FE bỏ tick hết rồi chỉ tick lại dòng có tệp). Thứ tự dòng KHÁC bản Khánh Hòa cùng mã. componentIndex là STT (đếm từ 1):
FE thử `rows[componentIndex - 1]` trước rồi mới so tên. Ánh xạ thành phần hồ sơ (ảnh ánh xạ của người dùng):

  dòng 1 : văn bản xác định thành viên hộ gia đình chung QSDĐ   -> van_ban_thanh_vien_ho_gia_dinh
  dòng 2 : giấy tờ nhận thừa kế (pháp luật dân sự)              -> KHÔNG đính (đã nộp chung ở dòng 20)
  dòng 3 : văn bản đại diện / ủy quyền                          -> authorization
  dòng 4 : quyết định xử phạt VPHC + chứng từ nộp phạt          -> quyet_dinh_xu_phat
  dòng 5 : giấy tờ Điều 137, khoản 1/5 Điều 148, 149            -> giay_to_dieu_137 (dòng 15 cùng nhóm → không đính)
  dòng 6 : chứng từ nghĩa vụ tài chính                          -> chung_tu_tai_chinh, to_khai_thue (tệp riêng)
  dòng 7 : thỏa thuận cấp chung một Giấy chứng nhận             -> thoa_thuan_cap_chung (dòng 17 trùng → không đính)
  dòng 8 : giấy tờ liên quan xử phạt VPHC                       -> xu_phat_hanh_chinh
  dòng 9 : giao đất không đúng thẩm quyền / Điều 140            -> giao_dat_khong_dung_tham_quyen
  dòng 10: quyền đối với thửa đất liền kề                       -> thua_dat_lien_ke
  dòng 11: hồ sơ thiết kế xây dựng                              -> ho_so_thiet_ke_xay_dung
  dòng 12: giấy tờ chuyển quyền có chữ ký hai bên               -> giay_to_chuyen_quyen
  dòng 13: thừa kế + chuyển quyền khoản 4 Điều 45               -> thua_ke_chuyen_quyen
  dòng 14: thông báo xác nhận kết quả đăng ký                   -> KHÔNG đính (cơ quan phát hành sau)
  dòng 16: giấy xác nhận xây dựng cấp huyện                     -> giay_xac_nhan_xay_dung
  dòng 18: mảnh trích đo / phiếu đo đạc / bản mô tả ranh giới   -> manh_trich_do
  dòng 19: Đơn đăng ký đất đai (eform Mus15DKLD)                -> don_dang_ky (+ tờ khai đi kèm, CCCD, giấy lạ)
  dòng 20: thừa kế QSDĐ chưa được cấp Giấy chứng nhận           -> thua_ke

KHÔNG TÁCH: MỖI FILE ĐÍNH NGUYÊN KHỐI, MỘT LẦN, vào dòng của giấy chính trong file (thứ tự ưu tiên của bản Khánh Hòa: Đơn,
chuyển quyền, thừa kế, Điều 137…), mọi dòng "1 Bản chính". File gộp nhiều giấy giữ TÊN GỐC; giấy có dòng riêng mà nằm
chung file thì cảnh báo cán bộ "đã nộp chung", không đính lặp. Phân loại dùng lại bộ loại giấy + LLM của bản Khánh Hòa
(dang_ky_dat_dai_lan_dau_khanh_hoa.attach) — bộ loại không phụ thuộc thứ tự dòng.
"""

import re
import time
from typing import Any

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
_DON_ROW = 19

# STT -> đoạn chữ đầu cột "Tên giấy tờ" trên cổng; dòng 2, 14, 15, 17 không khai (không đính / trùng dòng khác).
_ROWS: dict[int, str] = {
    1: "Văn bản xác định các thành viên có chung quyền sử dụng đất của hộ gia đình",
    3: "Văn bản về việc đại diện theo quy định của pháp luật về dân sự",
    4: "Quyết định xử phạt vi phạm hành chính trong lĩnh vực đất đai",
    5: "Một trong các loại giấy tờ quy định tại Điều 137, khoản 1, khoản 5 Điều 148",
    6: "Chứng từ thực hiện nghĩa vụ tài chính",
    7: "Văn bản thỏa thuận về việc cấp chung một Giấy chứng nhận",
    8: "Giấy tờ liên quan đến xử phạt vi phạm hành chính trong lĩnh vực đất đai",
    9: "Giấy tờ về giao đất không đúng thẩm quyền",
    10: "Hợp đồng hoặc văn bản thỏa thuận hoặc quyết định của Tòa án nhân dân về việc xác lập quyền đối với thửa đất "
        "liền kề",
    11: "Hồ sơ thiết kế xây dựng công trình",
    12: "Giấy tờ về việc chuyển quyền sử dụng đất, quyền sở hữu tài sản gắn liền với đất có chữ ký của bên chuyển quyền",
    13: "Giấy tờ về việc nhận thừa kế quyền sử dụng đất theo quy định của pháp luật về dân sự và giấy tờ về việc chuyển "
        "quyền sử dụng đất",
    16: "Giấy xác nhận của cơ quan có chức năng quản lý về xây dựng cấp huyện",
    18: "Mảnh trích đo bản đồ địa chính thửa đất",
    19: "Đơn đăng ký đất đai, tài sản gắn liền với đất",
    20: "Giấy tờ về việc nhận thừa kế quyền sử dụng đất theo quy định của pháp luật về dân sự đối với trường hợp nhận "
        "thừa kế quyền sử dụng đất chưa được cấp Giấy chứng nhận",
}

# Loại giấy (bộ loại của bản Khánh Hòa) -> (dòng, tên tài liệu khi đính).
_ROUTES: dict[str, tuple[int, str]] = {
    "van_ban_thanh_vien_ho_gia_dinh": (1, "Văn bản xác định thành viên hộ gia đình"),
    "authorization": (3, "Văn bản đại diện, ủy quyền"),
    "quyet_dinh_xu_phat": (4, "Quyết định xử phạt VPHC và chứng từ nộp phạt"),
    "giay_to_dieu_137": (5, "Giấy tờ về quyền sử dụng đất theo Điều 137"),
    "chung_tu_tai_chinh": (6, "Chứng từ thực hiện nghĩa vụ tài chính"),
    "to_khai_thue": (6, "Tờ khai lệ phí trước bạ, thuế thu nhập"),
    "thoa_thuan_cap_chung": (7, "Văn bản thỏa thuận cấp chung Giấy chứng nhận"),
    "xu_phat_hanh_chinh": (8, "Giấy tờ xử phạt vi phạm hành chính về đất đai"),
    "giao_dat_khong_dung_tham_quyen": (9, "Giấy tờ giao đất không đúng thẩm quyền"),
    "thua_dat_lien_ke": (10, "Giấy tờ xác lập quyền với thửa đất liền kề"),
    "ho_so_thiet_ke_xay_dung": (11, "Hồ sơ thiết kế, nghiệm thu công trình"),
    "giay_to_chuyen_quyen": (12, "Giấy tờ chuyển quyền có chữ ký hai bên"),
    "thua_ke_chuyen_quyen": (13, "Giấy tờ thừa kế kèm chuyển quyền"),
    "giay_xac_nhan_xay_dung": (16, "Giấy xác nhận đủ điều kiện tồn tại công trình"),
    "manh_trich_do": (18, "Mảnh trích đo, bản mô tả ranh giới thửa đất"),
    "don_dang_ky": (_DON_ROW, "Đơn đăng ký đất đai, tài sản gắn liền với đất"),
    # Bảng không có dòng riêng cho giấy tờ nhân thân -> đính chung dòng Đơn.
    "identity": (_DON_ROW, "Giấy tờ nhân thân"),
    "xac_nhan_cmnd_cccd": (_DON_ROW, "Giấy xác nhận số định danh cá nhân"),
    "thua_ke": (20, "Giấy tờ nhận thừa kế quyền sử dụng đất"),
}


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



def route(doc_type: str) -> tuple[int, str]:
    return _ROUTES.get(doc_type, (_DON_ROW, ""))


def attachment(file_index: int, file_name: str, row: int, name: str, doc_type: str) -> dict:
    return {
        "fileIndex": file_index,
        "fileName": file_name,
        "documentName": name,
        "componentName": _ROWS[row],
        "componentIndex": row,
        "loaiBan": "Bản chính",
        "target": "attp-row",
        # Cổng tick sẵn cả 20 dòng → FE bỏ tick hết trước khi đính, chỉ dòng có tệp được tick lại.
        "untickUnplannedRows": True,
        "needsAddComponent": False,
        "detectedType": doc_type,
    }


def build_plan_items(
    files: list[dict],
    ocr_results: list[dict] | None = None,
    llm_types: dict[int, list[str] | str] | None = None,
    *,
    one_doc_files: set[int] | None = None,
    titles: dict[int, str] | None = None,
) -> tuple[list[dict], list[str], list[dict]]:
    """``one_doc_files``: chỉ số tệp chế độ tách đã cắt — mỗi tệp đó là MỘT giấy. Loại phụ LLM trả kèm (Đơn nhắc
    tới CCCD, tờ khai, mảnh trích đo trong mục giấy tờ kèm theo) không phải giấy nằm chung tệp → bỏ, không đổi tên về
    tên tệp, không cảnh báo "gộp nhiều giấy" (req_d3cc268d8a4d trợ lý 01/12/2026: Đơn mang tên "scan-…_trang_1-2.pdf")."""
    del ocr_results  # LLM-first: không suy luận rule từ OCR text ở đây.
    llm_types = llm_types or {}
    attachments: list[dict] = []
    warnings: list[str] = []
    classified: list[dict] = []
    for index, file in enumerate(files):
        file_name = str(file.get("name") or f"file-{index + 1}")
        raw_types = llm_types.get(index)
        doc_types = _doc_types({"docTypes": raw_types}) if raw_types else []
        doc_type = _primary(doc_types)
        if index in (one_doc_files or ()):
            doc_types = [doc_type]
        row, name = route(doc_type)
        # Giấy có dòng riêng mà nằm chung file: không đính lặp, báo cán bộ (giấy nhân thân không có dòng riêng).
        bundled = {route(other)[0]: route(other)[1] for other in doc_types
                   if other in _ROUTES and route(other)[0] not in (row, _DON_ROW)}
        if doc_type == _OTHER or bundled:
            name = file_name
        attachments.append(attachment(index, file_name, row, name, doc_type))
        classified.append({"fileName": file_name, "docType": doc_type, "docTypes": doc_types,
                           "source": "llm" if raw_types else "unknown", "row": row})
        if doc_type == _OTHER:
            warnings.append(f"Chưa nhận diện chắc loại giấy tờ cho '{file_name}' — tạm đính vào dòng {_DON_ROW} (Đơn "
                            "đăng ký đất đai); cán bộ kiểm tra lại.")
        elif bundled:
            rows = "; ".join(f"{label} (dòng {other})" for other, label in sorted(bundled.items()))
            warnings.append(f"'{file_name}' gộp nhiều giấy tờ — đính nguyên file một lần ở dòng {row}, đã nộp chung, "
                            f"không đính lại ở: {rows}.")
    _name_others(attachments, titles or {})
    return attachments, warnings, classified


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None, *,
               one_doc_files: set[int] | None = None) -> dict:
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

    attachments, warnings, classified = build_plan_items(raw_files, ocr_results, llm_types,
                                                         one_doc_files=one_doc_files, titles=titles)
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
