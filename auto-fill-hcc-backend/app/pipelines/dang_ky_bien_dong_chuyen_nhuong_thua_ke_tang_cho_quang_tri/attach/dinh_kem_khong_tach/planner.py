"""Đính kèm KHÔNG TÁCH cho 13 dòng thành phần hồ sơ trên cổng iGate Quảng Trị (1.013831) — cài đặt tách tắt.

Bảng 13 dòng (mat-checkbox + radio "1 Bản chính / 1 Bản sao" + "Chọn tệp tin", engine FE `attp-row`; cổng tick sẵn cả 13
dòng nên FE bỏ tick hết rồi chỉ tick lại dòng có tệp). Thứ tự dòng KHÁC bản Khánh Hòa cùng mã. Ánh xạ (ảnh ánh xạ của người
dùng, mọi dòng "1 Bản chính"):

  dòng 1 : văn bản người SDĐ đồng ý cho chủ sở hữu tài sản        -> dong_y_chu_tai_san
  dòng 2 : mảnh trích đo bản đồ địa chính                         -> manh_trich_do
  dòng 3 : văn bản về việc đại diện (giấy ủy quyền)                -> authorization
  dòng 4 : văn bản cho thuê, cho thuê lại QSDĐ trong dự án hạ tầng -> cho_thue_ha_tang
  dòng 5 : Đơn đăng ký biến động Mẫu số 18 (eform Mus18DKBD)       -> don_bien_dong (mọi Đơn, kể cả bản trùng)
  dòng 6 : bán / tặng cho / thừa kế tài sản trên đất thuê hằng năm -> dat_thue_hang_nam
  dòng 7 : hợp đồng / văn bản chuyển quyền sử dụng đất             -> hop_dong_chuyen_quyen
  dòng 8 : văn bản tặng cho / biên bản họp đại diện thôn           -> tang_cho_cong_dong
  dòng 9 : bản gốc Giấy chứng nhận đã cấp                          -> gcn
  dòng 10: văn bản thỏa thuận cấp chung một Giấy chứng nhận         -> thoa_thuan_cap_chung
  dòng 11: văn bản của bên nhận thế chấp                           -> van_ban_the_chap
  dòng 12: ghi chú biên bản họp với UBND cấp xã                    -> KHÔNG route (câu hướng dẫn)
  dòng 13: bản vẽ tách thửa, hợp thửa Mẫu số 22                    -> ban_ve_tach_hop_thua
  "+ Thêm giấy tờ": "Tờ khai lệ phí trước bạ", "Tờ khai thuế thu nhập cá nhân", "Tờ khai thuế sử dụng đất (phi) nông
                    nghiệp" (1 Bản chính), chứng từ nộp tiền, quyết định xử phạt, giấy tờ nhân thân (1 Bản sao). Modal
                    không thêm được dòng nào thì FE đính chung dòng Đơn riêng dòng đó.

KHÔNG TÁCH: MỖI FILE ĐÍNH NGUYÊN KHỐI, MỘT LẦN, vào chỗ của giấy chính trong file (thứ tự ưu tiên của bản Khánh Hòa).
File gộp nhiều giấy giữ TÊN GỐC; giấy có chỗ riêng nằm chung file thì cảnh báo "đã nộp chung". Phân loại dùng lại bộ loại
giấy + LLM của bản Khánh Hòa (dang_ky_bien_dong_chuyen_nhuong_thua_ke_tang_cho_khanh_hoa.attach); bộ đó gộp tờ khai lệ phí
trước bạ và tờ khai thuế TNCN vào một loại `to_khai_thue` → tách lại theo chữ OCR để vào hai dòng "Thêm giấy tờ" riêng.
"""

import re
import time
from typing import Any

from app.pipelines._shared import fold
from app.pipelines.dang_ky_bien_dong_chuyen_nhuong_thua_ke_tang_cho_khanh_hoa.attach.planner import (
    _OTHER,
    _classify_with_llm,
    _doc_types,
    _primary,
)
from app.pipelines.dang_ky_dat_dai_lan_dau_khanh_hoa.attach.planner import _LLM_TEXT_MAX_CHARS, _ocr_for_classify
from app.process.schemas import FileItem

_OCR_TYPES = {"image/jpeg", "image/png", "image/jpg", "application/pdf"}
_DON_ROW = 5
_BAN_CHINH = "Bản chính"
_BAN_SAO = "Bản sao"
_TO_KHAI = "to_khai_thue"
_LPTB = "Tờ khai lệ phí trước bạ"
_TNCN = "Tờ khai thuế thu nhập cá nhân"
_SDD_PNN = "Tờ khai thuế sử dụng đất phi nông nghiệp"
_SDD_NN = "Tờ khai thuế sử dụng đất nông nghiệp"
# "su dung dat nong nghiep" không nằm trong "su dung dat phi nong nghiep" (chữ "phi" chen giữa) nên không bắt chéo.
_TO_KHAI_KEYS: tuple[tuple[str, tuple[str, ...]], ...] = (
    (_LPTB, ("le phi truoc ba", "lptb")),
    (_TNCN, ("thu nhap ca nhan", "tncn")),
    (_SDD_PNN, ("su dung dat phi nong nghiep", "sddpnn")),
    (_SDD_NN, ("thue su dung dat nong nghiep", "sddnnn")),
)
_TRICH_DO_TITLES = ("phieu xac nhan ket qua do dac", "manh trich do")

# STT -> đoạn chữ của cột "Tên giấy tờ"; dòng 12 (câu hướng dẫn) không khai. Tên dòng 9 nằm cả trong chữ dòng 8, 12 → FE thử
# STT trước nên vẫn vào đúng dòng 9.
_ROWS: dict[int, str] = {
    1: "Văn bản của người sử dụng đất đồng ý cho chủ sở hữu tài sản",
    2: "Mảnh trích đo bản đồ địa chính thửa đất",
    3: "Văn bản về việc đại diện theo quy định của pháp luật về dân sự",
    4: "Văn bản về việc cho thuê, cho thuê lại quyền sử dụng đất",
    5: "Đơn đăng ký biến động đất đai, tài sản gắn liền với đất theo Mẫu số 18",
    6: "về việc bán hoặc tặng cho hoặc để thừa kế hoặc góp vốn bằng tài sản gắn liền với đất",
    7: "Hợp đồng hoặc văn bản về việc chuyển quyền sử dụng đất",
    8: "biên bản họp giữa đại diện thôn",
    9: "Bản gốc Giấy chứng nhận đã cấp",
    10: "Văn bản thỏa thuận về việc cấp chung một Giấy chứng nhận",
    11: "Văn bản của bên nhận thế chấp",
    13: "Bản vẽ tách thửa đất, hợp thửa đất",
}

# Loại giấy (bộ loại của bản Khánh Hòa) -> (chỗ nhận, loại bản, tên tài liệu khi đính). Chỗ nhận: STT dòng, hoặc tên dòng
# tạo qua "+ Thêm giấy tờ". `to_khai_thue` tách theo chữ OCR (route_to_khai).
_ROUTES: dict[str, tuple[int | str, str, str]] = {
    "dong_y_chu_tai_san": (1, _BAN_CHINH, "Văn bản đồng ý của người sử dụng đất"),
    "manh_trich_do": (2, _BAN_CHINH, "Mảnh trích đo, phiếu đo đạc chỉnh lý thửa đất"),
    "authorization": (3, _BAN_CHINH, "Văn bản đại diện, ủy quyền"),
    "cho_thue_ha_tang": (4, _BAN_CHINH, "Văn bản cho thuê, cho thuê lại đất"),
    "don_bien_dong": (_DON_ROW, _BAN_CHINH, "Đơn đăng ký biến động đất đai"),
    "dat_thue_hang_nam": (6, _BAN_CHINH, "Hợp đồng về tài sản trên đất thuê hằng năm"),
    "hop_dong_chuyen_quyen": (7, _BAN_CHINH, "Hợp đồng chuyển quyền sử dụng đất"),
    "tang_cho_cong_dong": (8, _BAN_CHINH, "Văn bản tặng cho quyền sử dụng đất"),
    "gcn": (9, _BAN_CHINH, "Bản gốc Giấy chứng nhận đã cấp"),
    "thoa_thuan_cap_chung": (10, _BAN_CHINH, "Văn bản thỏa thuận cấp chung Giấy chứng nhận"),
    "van_ban_the_chap": (11, _BAN_CHINH, "Văn bản bên nhận thế chấp đồng ý chuyển quyền"),
    "ban_ve_tach_hop_thua": (13, _BAN_CHINH, "Bản vẽ tách thửa đất, hợp thửa đất"),
    _TO_KHAI: (_LPTB, _BAN_CHINH, _LPTB),
    "chung_tu_nop_tien": ("Chứng từ nộp tiền", _BAN_CHINH, "Giấy nộp tiền, biên lai, thông báo nộp thuế"),
    "quyet_dinh_xu_phat": ("Quyết định xử phạt vi phạm hành chính", _BAN_SAO,
                           "Quyết định xử phạt vi phạm hành chính"),
    "identity": ("Giấy tờ nhân thân", _BAN_SAO, "Giấy tờ nhân thân, hộ tịch"),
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



def route_to_khai(text: str) -> list[str]:
    """Tờ khai nào trong tệp, theo thứ tự xuất hiện: lệ phí trước bạ (01/LPTB), thuế TNCN (03/BĐS-TNCN), thuế sử
    dụng đất phi nông nghiệp (01/TK-SDDPNN), thuế sử dụng đất nông nghiệp (02/SDDNNN); không rõ → lệ phí trước bạ.

    Bộ loại Khánh Hòa gộp mọi tờ khai thuế vào `to_khai_thue`; tờ khai thuế SDĐ mà gắn tên "lệ phí trước bạ" là đính
    nhầm (req 30/11/2026: ba tờ khai cùng thành "Tờ khai lệ phí trước bạ")."""
    folded = fold(text)
    found: list[tuple[int, str]] = []
    for name, keys in _TO_KHAI_KEYS:
        hits = [folded.find(key) for key in keys if key in folded]
        if hits:
            found.append((min(hits), name))
    return [name for _, name in sorted(found)] or [_LPTB]


def _fallback_type(text: str) -> str:
    """LLM không trả kết quả cho tệp mà tiêu đề OCR rõ là phiếu đo đạc / mảnh trích đo → `manh_trich_do`."""
    folded = fold(text)[:600]
    return "manh_trich_do" if any(key in folded for key in _TRICH_DO_TITLES) else _OTHER


def target(doc_type: str, text: str = "") -> int | str:
    if doc_type == _TO_KHAI:
        return route_to_khai(text)[0]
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
        # Cổng tick sẵn cả 13 dòng → FE bỏ tick hết trước khi đính, chỉ dòng có tệp được tick lại.
        "untickUnplannedRows": True,
        "needsAddComponent": False,
        "detectedType": doc_type,
    }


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
    present: set[str] = set()
    for index, file in enumerate(files):
        file_name = str(file.get("name") or f"file-{index + 1}")
        text = texts.get(file.get("name"), "")
        raw_types = llm_types.get(index)
        doc_types = _doc_types({"docTypes": raw_types}) if raw_types else []
        # LLM-first: dò tiêu đề chỉ dự phòng khi LLM không trả kết quả cho tệp; LLM trả other thì giữ other.
        if not raw_types:
            doc_types = [_fallback_type(text)]
        present.update(doc_types)
        doc_type = _primary(doc_types)
        place = target(doc_type, text)
        if doc_type == _TO_KHAI:
            name = place if len(route_to_khai(text)) == 1 else file_name
        else:
            name = _ROUTES[doc_type][2] if doc_type in _ROUTES else file_name
        # Giấy có chỗ riêng mà nằm chung file (giấy nhân thân thì không tính): không đính lặp, báo cán bộ.
        bundled = {target(other, text): _ROUTES[other][2] for other in doc_types
                   if other in _ROUTES and other != "identity" and target(other, text) != place}
        if doc_type == _TO_KHAI:
            bundled.update({extra: extra for extra in route_to_khai(text)[1:]})
        if bundled:
            name = file_name
        attachments.append(attachment(index, file_name, place, name, doc_type))
        classified.append({"fileName": file_name, "docType": doc_type, "docTypes": doc_types,
                           "source": "llm" if raw_types else "unknown", "place": place})
        if doc_type == _OTHER:
            warnings.append(f"Chưa nhận diện chắc loại giấy tờ cho '{file_name}' — tạm đính vào dòng {_DON_ROW} (Đơn "
                            "đăng ký biến động); cán bộ kiểm tra lại.")
        elif bundled:
            places = "; ".join(f"{label} ({place_label(other)})" for other, label in bundled.items())
            warnings.append(f"'{file_name}' gộp nhiều giấy tờ — đính nguyên file một lần ở {place_label(place)}, đã nộp "
                            f"chung, không đính lại ở: {places}.")
    if files:
        for doc_type, row, label in (("gcn", 9, "Bản gốc Giấy chứng nhận đã cấp"),
                                     ("hop_dong_chuyen_quyen", 7, "hợp đồng/văn bản chuyển quyền"),
                                     ("don_bien_dong", 5, "Đơn đăng ký biến động Mẫu 18")):
            if doc_type not in present:
                warnings.append(f"Hồ sơ chưa có {label} (dòng {row}) — cán bộ bổ sung.")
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
