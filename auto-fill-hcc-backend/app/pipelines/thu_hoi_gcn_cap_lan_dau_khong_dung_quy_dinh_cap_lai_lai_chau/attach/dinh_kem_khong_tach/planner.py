"""Đính kèm 1.115586 (Lai Châu) — chế độ ĐÍNH NGUYÊN TỆP (tắt "Tách giấy tờ"; chế độ tách gọi lại planner này trên các
PDF con, xem ../dinh_kem_tach/planner.py).

Bước 3 "Thông tin hồ sơ" cổng dichvucong.laichau.gov.vn (file mapping "Mapping_TTHC_1.115586_ThuHoiCapLaiGCN_DVC_LaiChau"
+ ảnh ánh xạ): BẢNG 2 DÒNG, mỗi dòng checkbox iCheck ở cột "#" + "Số bản" (cổng để sẵn 1) + "Chọn tệp tin":
   1 Giấy chứng nhận đã cấp (bản gốc) (Bản chính)                       ← tệp scan Giấy chứng nhận
   2 Văn bản kiến nghị việc cấp Giấy chứng nhận không đúng quy định...  ← tệp kiến nghị, ĐÍNH NGUYÊN (ảnh ánh xạ: Đơn +
                                                                          Bảng áp giá + Giấy ủy quyền + Lời chứng thực
                                                                          chung một tệp 4 trang, KHÔNG tách)
Dưới bảng: "Biểu mẫu giấy tờ" (trống — thủ tục không có eForm), "Về việc" (giữ nguyên), "Ghi chú" (bước điền liệt kê nội
dung tệp chung), khối "Giấy tờ khác" (ảnh ánh xạ để trống khi mọi giấy nằm trong tệp kiến nghị). Không dùng "Lấy giấy tờ
từ KDL" (kho của TÀI KHOẢN đăng nhập, không phải của chủ hồ sơ) và "Ký số" (tệp đã ký số "_signed").

Định tuyến: GCN → dòng 1, kiến nghị → dòng 2, mỗi tệp đính nguyên. Một tệp mở đầu bằng loại này mà còn chứa loại kia ở
các trang sau (LLM trả ``coThem``, hoặc dò tiêu đề từng trang) → đính thêm vào dòng kia khi dòng đó chưa có tệp riêng.
Giấy ủy quyền / lời chứng thực / CCCD / giấy lạ đứng riêng một tệp → "Giấy tờ khác" (giấy lạ mang tiêu đề LLM đọc trên
giấy, không có thì tên tệp bỏ đuôi, kèm cảnh báo), không bỏ tệp nào. Tệp tải hai lần (trùng nội dung) chỉ đính một lần.

Phân loại LLM-first (prompt.py, mỗi tệp một docType = loại của giấy ĐẦU tệp). LLM không trả gì cho tệp thì dự phòng theo
tiêu đề: cụm dấu hiệu xuất hiện SỚM NHẤT ở phần đầu chữ OCR thắng; OCR rỗng → đoán theo tên tệp.

Cổng chặn 6 MB/tệp: tệp vượt được nén bằng ``shrink_oversized`` của 1.115557 (cùng cổng), trả ``replaceFiles`` để extension
đính bản nén; nén hết thang vẫn vượt thì loại tệp kèm cảnh báo. Engine ``fixed-slot`` của extension: khớp dòng theo
``slotKeywords`` (dự phòng ``slotIndex`` 0-based), tích checkbox dòng (``tickRow``) rồi bơm tệp vào input của dòng.
"""

import asyncio
import re
import time
from pathlib import Path
from typing import Any

from app.config import settings
from app.pipelines._shared import fold
from app.pipelines._shared.compact_agent.runner import _extract_docx_text, _is_docx
from app.pipelines._shared.documents import join_ocr_documents, split_ocr_pages
from app.pipelines.cap_lai_giay_chung_nhan_do_bi_mat_lai_chau.attach.dinh_kem_khong_tach.planner import (
    shrink_oversized,
)
from app.pipelines.cap_lai_giay_chung_nhan_do_bi_mat_lai_chau.process.runner import ocr_unique
from app.pipelines.giao_dat_cho_thue_dat_lai_chau.attach.dinh_kem_khong_tach.planner import (
    _data_url_size,
    _other_item,
)
from app.process.schemas import FileItem
from app.services.llm import client

from .prompt import SYSTEM_PROMPT, build_user_prompt

_OCR_TYPES = {"image/jpeg", "image/png", "image/jpg", "application/pdf"}
_MAX_FILE_BYTES = 6 * 1024 * 1024
_NEAR_LIMIT_BYTES = 6_000_000
_HEAD_CHARS = 1500  # số ký tự (đã fold) đầu tệp dùng để dò tiêu đề
_PAGE_HEAD_CHARS = 300  # đầu mỗi trang — dò giấy loại khác nằm ở các trang sau

_T_GCN, _T_KIEN_NGHI = "giay_chung_nhan", "van_ban_kien_nghi"
_T_UQ, _T_CHUNG_THUC, _T_CCCD, _T_OTHER = "giay_uy_quyen", "loi_chung_thuc", "identity", "other"

# slotName theo cột "Tên giấy tờ" trên cổng (ảnh ánh xạ); slotKeywords dạng đã fold, mỗi cụm chỉ thuộc một dòng
# ("giấy chứng nhận" có ở cả hai dòng; dòng 2 ghi "cấp Giấy chứng nhận KHÔNG ĐÚNG" nên không chứa "giấy chứng nhận đã cấp").
SLOTS: list[dict[str, Any]] = [
    {
        "slotKey": "thgcn_lc_row01", "slotIndex": 0,
        "slotName": "Giấy chứng nhận đã cấp (bản gốc) (Bản chính)",
        "slotKeywords": ["giay chung nhan da cap"],
    },
    {
        "slotKey": "thgcn_lc_row02", "slotIndex": 1,
        "slotName": "Văn bản kiến nghị việc cấp Giấy chứng nhận không đúng quy định của pháp luật đất đai (bản chính) "
        "(Bản chính)",
        "slotKeywords": ["van ban kien nghi"],
    },
]
_SLOT_BY_TYPE = {_T_GCN: SLOTS[0], _T_KIEN_NGHI: SLOTS[1]}
_TEN = {_T_GCN: "Giấy chứng nhận đã cấp", _T_KIEN_NGHI: "Văn bản kiến nghị"}
_OTHER_NAMES = {_T_UQ: "Giấy ủy quyền", _T_CHUNG_THUC: "Lời chứng thực chữ ký", _T_CCCD: "Căn cước công dân"}
_ALLOWED = {_T_GCN, _T_KIEN_NGHI, _T_UQ, _T_CHUNG_THUC, _T_CCCD, _T_OTHER}
_TITLE_MAX = 45
_BAT_BUOC = {
    _T_GCN: "Giấy chứng nhận đã cấp (bản gốc)",
    _T_KIEN_NGHI: "Văn bản kiến nghị / Đơn đề nghị thu hồi Giấy chứng nhận",
}

# Cụm dấu hiệu tiêu đề (đã fold, chỉ chữ + số) — loại có cụm xuất hiện SỚM NHẤT ở phần đầu tệp/trang thắng. Đơn đề nghị
# nhắc "giấy chứng nhận quyền sử dụng đất" trong V/v nên dấu hiệu GCN phải là cụm riêng của chính tờ Giấy chứng nhận.
_DAU_HIEU: dict[str, tuple[str, ...]] = {
    _T_KIEN_NGHI: ("don de nghi", "van ban kien nghi", "don kien nghi", "de nghi thu hoi giay chung nhan",
                   "v v thu hoi giay chung nhan"),
    _T_GCN: ("giay chung nhan quyen su dung dat quyen so huu", "nhung thay doi sau khi cap giay chung nhan",
             "nguoi su dung dat chu so huu nha o", "thua dat nha o va tai san khac gan lien",
             "so do thua dat nha o", "so vao so cap gcn", "so vao so cap giay chung nhan"),
    _T_UQ: ("giay uy quyen", "hop dong uy quyen", "ben uy quyen"),
    _T_CHUNG_THUC: ("loi chung chung thuc", "chung thuc chu ky", "loi chung cua cong chung vien"),
    _T_CCCD: ("can cuoc", "citizen identity", "identity card", "personal identification", "idvnm",
              "chung minh nhan dan"),
}
# OCR rỗng → tên tệp (đã fold, chỉ chữ + số, liền nhau). Thứ tự quan trọng: "dondenghi…" trước "giaychungnhan".
_TEN_TEP: tuple[tuple[str, tuple[str, ...]], ...] = (
    (_T_CCCD, ("cccd", "cancuoc", "cmnd")),
    (_T_KIEN_NGHI, ("denghi", "kiennghi", "donthuhoi")),
    (_T_UQ, ("uyquyen",)),
    (_T_CHUNG_THUC, ("chungthuc",)),
    (_T_GCN, ("giaychungnhan", "gcn", "sodo", "sohong")),
)


def _chu(text: str) -> str:
    """fold + bỏ mọi ký tự ngoài chữ/số (OCR hay chèn "#", "**", xuống dòng giữa tiêu đề)."""
    return re.sub(r"[^a-z0-9]+", " ", fold(text or "")).strip()


def _earliest(head: str) -> str | None:
    best, best_pos = None, len(head) + 1
    for doc_type, keys in _DAU_HIEU.items():
        for key in keys:
            pos = head.find(key)
            if 0 <= pos < best_pos:
                best, best_pos = doc_type, pos
    return best


def phan_loai(text: str, file_name: str = "") -> tuple[str, str]:
    """(docType, nguồn: "ocr" | "filename" | "default")."""
    folded = _chu(text)
    if folded:
        return _earliest(folded[:_HEAD_CHARS]) or _T_OTHER, "ocr"
    name = re.sub(r"[^a-z0-9]", "", fold(Path(file_name or "").stem))
    for doc_type, keys in _TEN_TEP:
        if any(key in name for key in keys):
            return doc_type, "filename"
    return _T_OTHER, "default"


def loai_trang_sau(text: str) -> set[str]:
    """Loại dòng (GCN / kiến nghị) có tiêu đề ở đầu các trang TỪ TRANG 2 trở đi của tệp."""
    found: set[str] = set()
    for page in split_ocr_pages(text or "")[1:]:
        kind = _earliest(_chu(page)[:_PAGE_HEAD_CHARS])
        if kind in _SLOT_BY_TYPE:
            found.add(kind)
    return found


def _clip_title(value: Any) -> str:
    text = " ".join(re.sub(r"[()\[\]{}.]", " ", str(value or "")).replace("/", "-").split()).strip(" -,;:")
    if len(text) > _TITLE_MAX:
        text = text[:_TITLE_MAX + 1].rsplit(" ", 1)[0][:_TITLE_MAX]
    return text


def _other_name(file_name: str, title: Any = "") -> str:
    """Tên giấy chưa rõ loại: tiêu đề LLM đọc trên giấy; không có thì tên tệp bỏ đuôi (đã làm sạch)."""
    title = re.sub(r"\.(pdf|jpe?g|png|heic|docx?)\s*$", "", str(title or ""), flags=re.IGNORECASE)
    return _clip_title(title) or _clip_title(Path(file_name).stem) or "Giấy tờ kèm theo"


def _numbered(name: str, number: int) -> str:
    suffix = f" {number}"
    if len(name) + len(suffix) > _TITLE_MAX:
        name = name[:_TITLE_MAX - len(suffix) + 1].rsplit(" ", 1)[0][:_TITLE_MAX - len(suffix)].rstrip(" ,;:-")
    return f"{name}{suffix}"


def _dedupe_names(items: list[dict]) -> None:
    """Tên trùng trong cùng dòng (cùng ô bảng, hoặc cùng khối "Giấy tờ khác") đánh số " 2", " 3"."""
    seen: dict[tuple, int] = {}
    for item in items:
        key = (item.get("target"), item.get("slotIndex"), item["documentName"])
        seen[key] = seen.get(key, 0) + 1
        if seen[key] > 1:
            item["documentName"] = _numbered(item["documentName"], seen[key])
            if item.get("target") == "new":
                item["componentName"] = item["documentName"]


def _normalize_doc_type(value: Any) -> str:
    folded = fold(str(value or ""))
    return next((doc_type for doc_type in _ALLOWED if folded == fold(doc_type)), _T_OTHER)


async def _classify_with_llm(
    documents: list[dict[str, Any]],
    extras: dict[int, set[str]] | None = None,
    titles: dict[int, str] | None = None,
) -> dict[int, str]:
    """→ {index: docType}; ``extras`` nhận ``coThem`` (loại dòng còn có ở trang sau), ``titles`` nhận ``tenGiay``."""
    if not documents:
        return {}
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": build_user_prompt(documents)},
    ]
    raw = await client.chat(messages, max_tokens=600, enable_thinking=settings.agent_reasoning)
    parsed = client.extract_json_block(raw)
    result: dict[int, str] = {}
    for item in parsed.get("documents", []) or []:
        try:
            index = int(item.get("index"))
            result[index] = _normalize_doc_type(item.get("docType") or item.get("type"))
            if extras is not None and isinstance(item.get("coThem"), list):
                extras[index] = {_normalize_doc_type(kind) for kind in item["coThem"]} & set(_SLOT_BY_TYPE)
            if titles is not None and result[index] == _T_OTHER and str(item.get("tenGiay") or "").strip():
                titles[index] = str(item["tenGiay"]).strip()
        except (TypeError, ValueError, AttributeError):
            continue
    return result


def _slot_item(file_index: int, file_name: str, doc_type: str) -> dict:
    slot = _SLOT_BY_TYPE[doc_type]
    return {
        "fileIndex": file_index,
        "fileName": file_name,
        "documentName": _TEN[doc_type],
        "componentName": slot["slotName"],
        "target": "fixed-slot",
        "needsAddComponent": False,
        "detectedType": doc_type,
        "slotKey": slot["slotKey"],
        "slotIndex": slot["slotIndex"],
        "slotName": slot["slotName"],
        "slotKeywords": slot["slotKeywords"],
        "tickRow": True,
    }


def build_plan_items(
    files: list[dict],
    texts: dict[int, str] | None = None,
    llm_types: dict[int, str] | None = None,
    llm_extras: dict[int, set[str]] | None = None,
    llm_titles: dict[int, str] | None = None,
    replaced: dict[str, dict] | None = None,
) -> tuple[list[dict], list[str], list[dict]]:
    """``llm_types`` = {fileIndex: docType} của LLM (LLM-first); tệp LLM không trả gì mới dò tiêu đề / tên tệp.
    ``replaced`` = bản nén theo fileIndex (``replaceFiles``): tệp gốc vượt 6 MB mà bản nén lọt thì vẫn đính."""
    texts = texts or {}
    llm_types = llm_types or {}
    llm_extras = llm_extras or {}
    llm_titles = llm_titles or {}
    replaced = replaced or {}
    slot_items: list[dict] = []
    other_items: list[dict] = []
    warnings: list[str] = []
    classified: list[dict] = []
    extras: list[tuple[int, str, set[str]]] = []
    seen_types: set[str] = set()
    seen_data: dict[str, str] = {}

    for index, file in enumerate(files):
        file_name = str(file.get("name") or f"file-{index + 1}")
        data_url = str(file.get("dataUrl") or "")
        if data_url and data_url in seen_data:
            warnings.append(f"File '{file_name}' trùng nội dung file '{seen_data[data_url]}' — chỉ đính một lần.")
            classified.append({"fileName": file_name, "docType": _T_OTHER, "source": "validation", "skipped": True,
                               "reason": "duplicate"})
            continue
        if data_url:
            seen_data[data_url] = file_name
        size = _data_url_size(data_url)
        shrunk = replaced.get(str(index))
        if size > _MAX_FILE_BYTES:
            if shrunk and int(shrunk.get("bytes") or 0) <= _MAX_FILE_BYTES:
                warnings.append(
                    f"File '{file_name}' nặng {size / 1024 / 1024:.1f} MB, vượt 6 MB của cổng — đã nén còn "
                    f"{int(shrunk['bytes']) / 1024 / 1024:.1f} MB để đính kèm; kiểm tra bản nén còn đọc rõ."
                )
            else:
                warnings.append(
                    f"File '{file_name}' nặng {size / 1024 / 1024:.1f} MB, vượt giới hạn 6 MB của cổng — "
                    "hãy nén PDF (giảm độ phân giải ảnh quét) cho dưới 6 MB rồi đính kèm lại."
                )
                classified.append({"fileName": file_name, "docType": _T_OTHER, "source": "validation",
                                   "skipped": True, "reason": "file_too_large"})
                continue
        elif size > _NEAR_LIMIT_BYTES:
            size_text = f"{size:,}".replace(",", ".")
            warnings.append(
                f"File '{file_name}' nặng {size_text} byte, sát giới hạn 6 MB — nếu cổng báo quá dung lượng thì nén nhỏ "
                "rồi đính lại."
            )

        text = texts.get(index, "")
        if index in llm_types:
            doc_type, source = _normalize_doc_type(llm_types[index]), "llm"
            more = set(llm_extras.get(index) or set())
        else:
            doc_type, source = phan_loai(text, file_name)
            more = loai_trang_sau(text)
        more.discard(doc_type)
        seen_types.add(doc_type)
        entry = {"fileName": file_name, "docType": doc_type, "source": source}
        if more:
            extras.append((index, file_name, more))
            entry["coThem"] = sorted(more)
        classified.append(entry)
        if doc_type in _SLOT_BY_TYPE:
            slot_items.append(_slot_item(index, file_name, doc_type))
            continue
        if doc_type in _OTHER_NAMES:
            other_items.append(_other_item(index, file_name, doc_type, _OTHER_NAMES[doc_type]))
            continue
        # Không rõ loại: vẫn đính vào "Giấy tờ khác" mang tiêu đề LLM đọc trên giấy, cảnh báo để cán bộ kiểm tra.
        other_items.append(_other_item(index, file_name, _T_OTHER, _other_name(file_name, llm_titles.get(index))))
        warnings.append(
            f"Không xác định được loại giấy tờ của file '{file_name}' — đã đính vào \"Giấy tờ khác\"; "
            "vui lòng kiểm tra và chuyển sang đúng dòng nếu cần."
        )

    # Tệp scan chung chứa cả loại của dòng kia → đính thêm vào dòng đó khi dòng chưa có tệp riêng.
    for index, file_name, more in extras:
        for doc_type in sorted(more):
            if doc_type in seen_types:
                continue
            slot_items.append(_slot_item(index, file_name, doc_type))
            seen_types.add(doc_type)
            warnings.append(
                f"File '{file_name}' chứa cả {_BAT_BUOC[doc_type]} — đã đính nguyên tệp vào cả dòng đó."
            )

    slot_items.sort(key=lambda item: (item["slotIndex"], item["fileIndex"]))
    thieu = [ten for loai, ten in _BAT_BUOC.items() if loai not in seen_types]
    if (slot_items or other_items) and thieu:
        warnings.append(
            "Chưa nhận ra thành phần hồ sơ: " + "; ".join(thieu) + " — kiểm tra lại tệp đã tải lên."
        )
    if not slot_items and not other_items:
        warnings.append("Không có tài liệu nào để đính kèm.")
    attachments = [*slot_items, *other_items]
    _dedupe_names(attachments)
    return attachments, warnings, classified


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    del options
    raw_files = [{"name": item.name, "type": item.type, "dataUrl": item.dataUrl} for item in files]
    errors: list[str] = []
    shrink_task = asyncio.create_task(shrink_oversized(raw_files, errors))

    ocr_files = [item for item in raw_files if item.get("type") in _OCR_TYPES]
    started = time.monotonic()
    ocr_results = await ocr_unique(ocr_files) if ocr_files else []
    # OCR không đọc DOCX → lấy chữ thẳng từ XML (Đơn soạn bằng Word).
    ocr_results.extend(_extract_docx_text(item) for item in raw_files if _is_docx(item))
    ocr_ms = int((time.monotonic() - started) * 1000)
    for item in ocr_results:
        if item.get("error"):
            errors.append(f"OCR {item.get('name')}: {item['error']}")

    by_name = {item.get("name"): item for item in ocr_results}
    texts = {
        index: str(by_name.get(file.get("name"), {}).get("text") or "")
        for index, file in enumerate(raw_files)
        if str(by_name.get(file.get("name"), {}).get("text") or "").strip()
    }
    llm_documents = [{"index": index, "name": raw_files[index]["name"], "text": text} for index, text in texts.items()]
    started = time.monotonic()
    llm_types: dict[int, str] = {}
    llm_extras: dict[int, set[str]] = {}
    llm_titles: dict[int, str] = {}
    if llm_documents:
        try:
            llm_types = await _classify_with_llm(llm_documents, llm_extras, llm_titles)
        except Exception as exc:  # noqa: BLE001
            errors.append(f"attachment_agent: {exc}")
    llm_ms = int((time.monotonic() - started) * 1000)

    replace_files = await shrink_task
    attachments, warnings, classified = build_plan_items(
        raw_files, texts, llm_types, llm_extras, llm_titles, replace_files)
    errors.extend(warnings)
    return {
        "attachments": attachments,
        "replaceFiles": replace_files or None,
        "extracted": {
            "documents": [item["name"] for item in raw_files],
            "ocrDocuments": [item.get("name") for item in ocr_results if item.get("text")],
            "llmDocuments": [item["name"] for item in llm_documents],
            "classified": classified,
            "slots": SLOTS,
            "sessionId": (session or {}).get("request_id"),
        },
        "stats": {"ocr_latency_ms": ocr_ms, "llm_latency_ms": llm_ms, "total_latency_ms": ocr_ms + llm_ms},
        "ocr_text": join_ocr_documents(ocr_results),
        "llm_output": {str(index): value for index, value in llm_types.items()},
        "errors": errors,
    }
