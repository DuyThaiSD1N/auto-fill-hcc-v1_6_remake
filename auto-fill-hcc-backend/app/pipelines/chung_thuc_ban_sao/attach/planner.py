"""Đính kèm cho thủ tục Chứng thực bản sao từ bản chính.

OCR toàn bộ file trong một batch, phân đoạn mọi trang bằng đúng một request LLM, sau đó hậu xử lý
tất định: phủ đủ trang, gom các phần cùng giấy tờ và gom CCCD theo đúng số định danh/chủ thể.
"""
import asyncio
import base64
import logging
import re
import time
import unicodedata
from collections.abc import Callable
from typing import Any

import fitz

from app.config import settings
from app.pipelines._shared import fold as _fold
from app.pipelines._shared import normalize_document_name
from app.pipelines._shared.naming import GENERIC_DOCUMENT_TYPE as _GENERIC_DOCUMENT_TYPE
from app.pipelines.chung_thuc_ban_sao.attach import preserve_prompt, prompt
from app.pipelines._shared.documents import join_ocr_documents
from app.process.schemas import FileItem
from app.services import ocr
from app.services.llm import client

DEFAULT_COPY_CERTIFICATION_COMPONENT = (
    "Bản chính giấy tờ, văn bản làm cơ sở để chứng thực bản sao và bản sao cần chứng thực. "
    "Trường hợp người yêu cầu chứng thực chỉ xuất trình bản chính thì cơ quan, tổ chức tiến hành "
    "chụp từ bản chính để thực hiện chứng thực, trừ trường hợp cơ quan, tổ chức không có phương "
    "tiện để chụp. Bản sao từ bản chính để thực hiện chứng thực phải có đầy đủ các trang đã ghi "
    "thông tin của bản chính."
)

logger = logging.getLogger(__name__)

_OCR_TYPES = {"image/jpeg", "image/png", "image/jpg", "application/pdf"}
_IDENTITY_DOCUMENT_TYPES = {"Căn cước công dân"}
_PAGE_HEADER_RE = re.compile(
    r"(?im)^[\t \u2500-\u257f-]*(?:trang|page)\s+(\d+)\s*/\s*(\d+)"
    r"[\t \u2500-\u257f-]*$"
)
_CCCD_RE = re.compile(r"(?<!\d)\d{12}(?!\d)")
# Nhãn LLM tách tài liệu gắn cho trang trắng (prompt.py, quy tắc 14).
_BLANK_PAGE_KEY = "trang trang"
_FACE_FRONT_MARKERS = (
    "can cuoc cong dan", "citizen identity", "identity card", "ho va ten", "full name",
    "ngay sinh", "date of birth", "gia tri den", "date of expiry",
)
_FACE_BACK_MARKERS = (
    "dac diem nhan dang", "personal identification", "cuc truong cuc canh sat",
    "director general", "idvnm",
)


def _looks_like_identity_document(haystack: str) -> bool:
    if (
        "can cuoc cong dan" in haystack
        or "the can cuoc" in haystack
        or "cccd" in haystack
        or "chung minh nhan dan" in haystack
    ):
        return True

    # Mặt sau CCCD thường không có tiêu đề "Căn cước công dân" hay nhãn "Số định danh cá nhân".
    # OCR vẫn giữ MRZ IDVNM cùng các cụm nhận dạng/vân tay; nhận diện riêng trường hợp này để
    # planner có thể đối chiếu 9 số cuối trong MRZ với số 12 chữ số ở mặt trước và gộp đúng 2 mặt.
    # Bắt buộc IDVNM + thêm một tín hiệu mặt sau để không biến giấy tờ chỉ nhắc chuỗi MRZ thành CCCD.
    if "idvnm" in haystack and any(marker in haystack for marker in (
        "dac diem nhan dang",
        "personal identification",
        "ngon tro trai",
        "left index finger",
        "ngon tro phai",
        "right index finger",
    )):
        return True

    # Một số giấy tờ hộ tịch/đất đai cũng có "số định danh cá nhân" của đương sự.
    # Chỉ dùng tín hiệu này khi có thêm các cụm đặc trưng của chính thẻ CCCD.
    if "so dinh danh ca nhan" not in haystack:
        return False
    identity_markers = [
        "co gia tri den",
        "date of expiry",
        "noi thuong tru",
        "place of residence",
        "que quan",
        "place of origin",
        "dac diem nhan dang",
    ]
    return sum(1 for marker in identity_markers if marker in haystack) >= 2


def detect_document_type(text: str, file_name: str = "") -> str:
    haystack = _fold((text or "") + "\n" + (file_name or ""))
    if "quyet dinh" in haystack:
        return "Quyết định"
    if "bien ban" in haystack:
        return "Biên bản"
    if "cong van" in haystack:
        return "Công văn"
    if "to trinh" in haystack:
        return "Tờ trình"
    if "hop dong" in haystack:
        return "Hợp đồng"
    if "van ban uy quyen" in haystack or "giay uy quyen" in haystack:
        return "Văn bản ủy quyền"
    if "don de nghi" in haystack or "don xin" in haystack:
        return "Đơn đề nghị"
    if "xac nhan tinh trang hon nhan" in haystack:
        return "Giấy xác nhận tình trạng hôn nhân"
    if (
        "giay chung nhan ket hon" in haystack
        or ("ket hon" in haystack and ("vo" in haystack or "chong" in haystack or "ben nam" in haystack or "ben nu" in haystack))
    ):
        return "Giấy chứng nhận kết hôn"
    if "giay khai sinh" in haystack or "trich luc khai sinh" in haystack:
        return "Giấy khai sinh"
    if "giay chung sinh" in haystack:
        return "Giấy chứng sinh"
    if "giay bao tu" in haystack or "bao tu" in haystack:
        return "Giấy báo tử"
    if "ban chinh" in haystack and "giay to" in haystack:
        return "Bản chính giấy tờ"
    if (
        "giay chung nhan quyen su dung dat" in haystack
        or "quyen su dung dat" in haystack
        or "cnqsd" in haystack
        or "gcnqsd" in haystack
        or ("thua dat" in haystack and "so vao so" in haystack)
    ):
        return "Giấy chứng nhận quyền sử dụng đất"
    if _looks_like_identity_document(haystack):
        return "Căn cước công dân"
    if "so ho khau" in haystack:
        return "Sổ hộ khẩu"
    if "trich luc" in haystack:
        return "Trích lục hộ tịch"
    return ""


def canonical_document_type(value: str) -> str:
    text = _fold(value or "")
    if not text or text == "tai lieu chung thuc":
        return _GENERIC_DOCUMENT_TYPE
    if "quyet dinh" in text:
        return "Quyết định"
    if "bien ban" in text:
        return "Biên bản"
    if "cong van" in text:
        return "Công văn"
    if "to trinh" in text:
        return "Tờ trình"
    if "hop dong" in text:
        return "Hợp đồng"
    if "uy quyen" in text:
        return "Văn bản ủy quyền"
    if "don de nghi" in text or "don xin" in text:
        return "Đơn đề nghị"
    if "xac nhan tinh trang hon nhan" in text:
        return "Giấy xác nhận tình trạng hôn nhân"
    if "ket hon" in text:
        return "Giấy chứng nhận kết hôn"
    if "khai sinh" in text:
        return "Giấy khai sinh"
    if "chung sinh" in text:
        return "Giấy chứng sinh"
    if "bao tu" in text:
        return "Giấy báo tử"
    if "quyen su dung dat" in text or "cnqsd" in text or "gcnqsd" in text:
        return "Giấy chứng nhận quyền sử dụng đất"
    if "can cuoc" in text or "cccd" in text or "chung minh nhan dan" in text or text == "cmnd":
        return "Căn cước công dân"
    if "so ho khau" in text:
        return "Sổ hộ khẩu"
    if "trich luc" in text:
        return "Trích lục hộ tịch"
    return _clean_document_name(value, _GENERIC_DOCUMENT_TYPE)[:50].strip()


def _coerce_llm_document_info(value: Any) -> dict[str, str]:
    if isinstance(value, dict):
        detected = canonical_document_type(str(value.get("detectedType") or value.get("type") or ""))
        raw_name = str(value.get("documentName") or value.get("name") or value.get("title") or "")
        document_name = _clean_document_name(raw_name, detected)[:50].strip() if raw_name else ""
        return {"detectedType": detected, "documentName": document_name}

    detected = canonical_document_type(str(value or ""))
    return {"detectedType": detected, "documentName": ""}


def _clean_document_name(raw: str, fallback: str = "") -> str:
    """Làm sạch tên tài liệu do LLM đặt theo bộ ký tự ô "Tên tài liệu" của cổng.

    Không dùng `_shared.normalize_document_name`: hàm đó nhận TÊN FILE nên chạy `Path(raw).stem`, cắt
    bỏ mọi thứ trước dấu "/" — "Phiếu theo dõi ĐG Quý I/2026 Thảo" thành "2026 Thảo", mất hẳn loại
    giấy. "/" đổi thành "-" để giữ mốc "Quý I-2026".
    """
    source = unicodedata.normalize("NFC", str(raw or "").replace("/", "-")).strip()
    chars = [
        ch if (ch.isalnum() or ch in {" ", "_", "-"}) else " "
        for ch in source
        if unicodedata.category(ch) != "Mn"
    ]
    text = re.sub(r"\s+", " ", "".join(chars))
    text = re.sub(r"-{2,}", "-", text).strip(" -_")
    return text or fallback


def _unique_document_name(base: str, used: set[str], fallback: str) -> str:
    source = str(base or "").strip()
    if len(source) > 50:
        # Cắt trước khi gọi helper chung, nếu không phần tên đã bị helper cắt mất và không thể biết
        # ký tự cuối là một từ dở dang hay một từ hoàn chỉnh.
        head = source[:48].rstrip()
        source = head.rsplit(" ", 1)[0].strip() or head
    raw = _clean_document_name(source, fallback)[:50].strip()
    normalized = raw
    if len(raw) >= 50:
        # normalize_document_name giới hạn cứng 50 ký tự. Cắt lại ở ranh giới từ để tên trên
        # cổng không thành "Nguyễn Quố" trong khi vẫn tuân thủ giới hạn của biểu mẫu.
        compact = raw[:50].rstrip()
        normalized = compact.rsplit(" ", 1)[0].strip() or compact
    key = _fold(normalized)
    if key and key not in used:
        used.add(key)
        return normalized

    stem = normalized[:45].strip() or fallback[:45].strip() or _GENERIC_DOCUMENT_TYPE
    n = 2
    while True:
        candidate = f"{stem} {n}"[:50].strip()
        key = _fold(candidate)
        if key not in used:
            used.add(key)
            return candidate
        n += 1


def _truncate_page_text(text: str, limit: int = 2400) -> str:
    value = re.sub(r"\s+", " ", str(text or "")).strip()
    return value if len(value) <= limit else value[:limit] + "..."


def _decode_data_url(data_url: str) -> bytes:
    _, separator, payload = str(data_url or "").partition(",")
    if not separator:
        return b""
    payload += "=" * (-len(payload) % 4)
    return base64.b64decode(payload)


def _pdf_page_count(file: dict) -> int:
    is_pdf = "pdf" in str(file.get("type") or "").lower() or str(file.get("name") or "").lower().endswith(".pdf")
    if not is_pdf:
        return 1
    try:
        document = fitz.open(stream=_decode_data_url(file.get("dataUrl") or ""), filetype="pdf")
        try:
            return max(1, document.page_count)
        finally:
            document.close()
    except Exception:  # noqa: BLE001 - dữ liệu test/định dạng lạ vẫn phải có fallback một trang
        return 1


def _split_ocr_pages(text: str, expected_count: int) -> tuple[list[dict], bool]:
    """Tách OCR theo header Trang n/m; không có header thì không cho LLM đoán ranh giới."""
    value = str(text or "")
    matches = list(_PAGE_HEADER_RE.finditer(value))
    if not matches:
        return [{"pageNumber": 1, "pageTo": expected_count, "ocrText": _truncate_page_text(value)}], expected_count == 1

    pages_by_number: dict[int, str] = {}
    declared_total = expected_count
    for position, match in enumerate(matches):
        page_number = int(match.group(1))
        declared_total = max(declared_total, int(match.group(2)))
        end = matches[position + 1].start() if position + 1 < len(matches) else len(value)
        pages_by_number[page_number] = value[match.end():end].strip()
    return [
        {"pageNumber": page, "ocrText": _truncate_page_text(pages_by_number.get(page, ""))}
        for page in range(1, max(1, declared_total) + 1)
    ], True


async def _classify_documents_with_llm(documents: list[dict[str, Any]]) -> list[dict]:
    """Phân đoạn mọi file bằng đúng một request LLM."""
    if not documents:
        return []
    page_total = sum(len(item.get("pages") or []) for item in documents)
    raw = await client.chat(
        [
            {"role": "system", "content": prompt.SYSTEM_PROMPT},
            {"role": "user", "content": prompt.build_user_prompt(documents)},
        ],
        max_tokens=max(settings.attach_classify_max_tokens, min(5000, page_total * 220)),
        enable_thinking=False,
    )
    parsed = client.extract_json_block(raw)
    return parsed.get("documents", []) or []


# Output giữ nguyên là một object cho MỖI tệp nên dài theo số tệp: hồ sơ vài chục tệp gọi một lượt
# vừa chậm vừa bị cắt ở trần token. Chia nhóm tệp LIỀN NHAU (mặt trước/sau tách hai tệp thường đứng cạnh
# nhau) và gọi song song; hồ sơ không quá một nhóm vẫn đúng một lượt như cũ.
_SOURCE_FILES_PER_LLM_CALL = 8
_SOURCE_TOKENS_PER_FILE = 300


async def _classify_source_files_with_llm(documents: list[dict[str, Any]]) -> list[dict]:
    """Giữ nguyên mỗi file và đặt đúng một tên bằng prompt riêng, mỗi nhóm tệp một request LLM."""
    if not documents:
        return []
    groups = [
        documents[start:start + _SOURCE_FILES_PER_LLM_CALL]
        for start in range(0, len(documents), _SOURCE_FILES_PER_LLM_CALL)
    ]
    results = await asyncio.gather(*(_classify_source_group(group) for group in groups), return_exceptions=True)
    failed = [result for result in results if isinstance(result, BaseException)]
    if len(failed) == len(results):
        raise failed[0]
    for error in failed:
        # Nhóm lỗi: tệp của nhóm đó rơi về tên dự phòng ở _validated_segments, các nhóm khác vẫn dùng.
        logger.warning("Phân loại chứng thực: một nhóm tệp lỗi LLM: %s", error)
    return [doc for result in results if not isinstance(result, BaseException) for doc in result]


async def _classify_source_group(documents: list[dict[str, Any]]) -> list[dict]:
    page_total = sum(len(item.get("pages") or []) for item in documents)
    raw = await client.chat(
        [
            {"role": "system", "content": preserve_prompt.SYSTEM_PROMPT},
            {"role": "user", "content": preserve_prompt.build_user_prompt(documents)},
        ],
        # Mỗi tệp ra ít nhất một object ~10 trường: trần chỉ theo trang thì tệp 1 trang còn ~140 token/object,
        # tên người dài là bị cắt rồi tệp cuối rơi về tên file → thêm mức sàn theo số tệp. Trần chỉ là giới hạn
        # trên, lượt bình thường không sinh thêm token.
        max_tokens=max(
            settings.attach_classify_max_tokens,
            min(3000, max(page_total * 140, len(documents) * _SOURCE_TOKENS_PER_FILE)),
        ),
        enable_thinking=False,
    )
    parsed = client.extract_json_block(raw)
    return parsed.get("documents", []) or []


def _coerce_int(value: Any) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _fallback_segment(file_index: int, page_from: int, page_to: int, file_name: str) -> dict:
    suffix = f" trang {page_from}" if page_from == page_to else f" trang {page_from}-{page_to}"
    return {
        "fileIndex": file_index,
        "pageFrom": page_from,
        "pageTo": page_to,
        "detectedType": "",
        "documentName": f"{file_name}{suffix}",
        "subjectName": "",
        "identityNumber": "",
        "logicalKey": "",
    }


def _validated_segments(
    raw_segments: list[dict], raw_files: list[dict], file_meta: dict[int, dict], errors: list[str]
) -> list[dict]:
    """Không tin khoảng trang từ LLM: loại chồng trang, bù trang thiếu và giữ đúng fileIndex."""
    by_file: dict[int, list[dict]] = {index: [] for index in range(len(raw_files))}
    for raw in raw_segments:
        file_index = _coerce_int(raw.get("fileIndex", raw.get("index")))
        if file_index not in by_file:
            continue
        page_count = file_meta[file_index]["pageCount"]
        page_from = _coerce_int(raw.get("pageFrom")) or 1
        page_to = _coerce_int(raw.get("pageTo")) or page_count
        if not 1 <= page_from <= page_to <= page_count:
            errors.append(f"Phân đoạn fileIndex={file_index} có khoảng trang không hợp lệ: {page_from}-{page_to}.")
            continue
        by_file[file_index].append({
            "fileIndex": file_index,
            "pageFrom": page_from,
            "pageTo": page_to,
            "detectedType": str(raw.get("detectedType") or raw.get("type") or "").strip(),
            "documentName": str(raw.get("documentName") or raw.get("title") or "").strip(),
            "subjectName": str(raw.get("subjectName") or "").strip(),
            "identityNumber": re.sub(r"\D+", "", str(raw.get("identityNumber") or "")),
            "logicalKey": str(raw.get("logicalKey") or "").strip(),
            "isPartOfLargerDocument": raw.get("isPartOfLargerDocument") is True,
            "continuesFrom": _coerce_int(raw.get("continuesFrom")),
        })

    valid: list[dict] = []
    for file_index, file in enumerate(raw_files):
        meta = file_meta[file_index]
        page_count = meta["pageCount"]
        items = sorted(by_file[file_index], key=lambda item: (item["pageFrom"], item["pageTo"]))
        if not meta["pageBoundariesAvailable"]:
            first = items[0] if items else _fallback_segment(file_index, 1, page_count, file.get("name") or "file")
            valid.append({**first, "pageFrom": 1, "pageTo": page_count})
            continue

        occupied: set[int] = set()
        accepted: list[dict] = []
        for item in items:
            pages = set(range(item["pageFrom"], item["pageTo"] + 1))
            if occupied & pages:
                errors.append(
                    f"Phân đoạn fileIndex={file_index} bị chồng trang; bỏ đoạn {item['pageFrom']}-{item['pageTo']}."
                )
                continue
            occupied.update(pages)
            accepted.append(item)

        missing = [page for page in range(1, page_count + 1) if page not in occupied]
        start = previous = None
        for page in missing + [None]:
            if page is not None and start is None:
                start = previous = page
            elif page is not None and page == previous + 1:
                previous = page
            else:
                if start is not None:
                    accepted.append(_fallback_segment(
                        file_index, start, previous, str(file.get("name") or f"file-{file_index + 1}")
                    ))
                start = previous = page
        valid.extend(sorted(accepted, key=lambda item: item["pageFrom"]))
    return sorted(valid, key=lambda item: (item["fileIndex"], item["pageFrom"]))


def _preserve_source_file_segments(
    segments: list[dict],
    raw_files: list[dict],
    file_meta: dict[int, dict],
    *,
    is_identity_segment: Callable[[dict], bool],
    long_name_fallback: str,
    skip_file_indexes: set[int] | frozenset[int] = frozenset(),
) -> list[dict]:
    """Co kết quả phân đoạn về đúng một đoạn đầy đủ cho mỗi file nguồn.

    Prompt giữ nguyên phải trả một object cho mỗi file; helper này ép lại toàn bộ page range để
    backend không bao giờ yêu cầu FE cắt PDF. Nếu provider vẫn trả sai nhiều object, ưu tiên nhãn
    giấy tờ chính để tránh đưa nguyên file hỗn hợp vào ô CCCD.
    """
    by_file: dict[int, list[dict]] = {index: [] for index in range(len(raw_files))}
    for segment in segments:
        file_index = _coerce_int(segment.get("fileIndex"))
        if file_index in by_file:
            by_file[file_index].append(segment)

    preserved: list[dict] = []
    for file_index, file in enumerate(raw_files):
        if file_index in skip_file_indexes:
            continue
        page_count = int(file_meta[file_index]["pageCount"] or 1)
        items = sorted(by_file[file_index], key=lambda item: (item["pageFrom"], item["pageTo"]))
        if not items:
            preserved.append(_fallback_segment(
                file_index, 1, page_count, str(file.get("name") or f"file-{file_index + 1}")
            ))
            continue

        non_identity = [item for item in items if not is_identity_segment(item)]
        primary = non_identity[0] if non_identity else items[0]
        identity_flags = {is_identity_segment(item) for item in items}
        detected_types = {
            _fold(canonical_document_type(item.get("detectedType") or item.get("documentName") or ""))
            for item in items
            if canonical_document_type(item.get("detectedType") or item.get("documentName") or "")
            != _GENERIC_DOCUMENT_TYPE
        }
        logical_keys = {_fold(item.get("logicalKey") or "") for item in items if item.get("logicalKey")}
        is_mixed = len(identity_flags) > 1 or len(detected_types) > 1 or len(logical_keys) > 1

        detected = str(primary.get("detectedType") or primary.get("documentName") or "").strip()
        document_name = str(primary.get("documentName") or "").strip()
        if is_mixed:
            document_name = long_name_fallback
        document_name = (
            _clean_document_name(document_name, canonical_document_type(detected))
            if document_name
            # Chỉ TÊN FILE mới cần bỏ đuôi ".pdf" bằng helper chung.
            else normalize_document_name(
                str(file.get("name") or f"file-{file_index + 1}"), canonical_document_type(detected)
            )
        )
        # Tên dài chỉ bị thay bằng tên nhóm khi file THẬT SỰ gộp nhiều giấy tờ (tên dài lúc đó là liệt kê
        # "A và B"). Giấy tờ đơn lẻ tên 41–50 ký tự ("Phụ lục văn bằng cử nhân Nguyễn Minh Hiếu") vẫn hợp lệ
        # với cổng — thay bằng "Hồ sơ chứng thực" là mất nghĩa; _unique_document_name cắt ở ranh giới từ.
        if len(document_name) > 40 and (is_mixed or _fold(detected).startswith("ho so")):
            document_name = long_name_fallback

        preserved.append({
            **primary,
            "fileIndex": file_index,
            "pageFrom": 1,
            "pageTo": page_count,
            "documentName": document_name,
            # File hỗn hợp là một nguồn nguyên vẹn, không được gom tiếp với file khác theo một
            # logicalKey/CCCD chỉ xuất hiện ở vài trang bên trong.
            "subjectName": "" if is_mixed else str(primary.get("subjectName") or ""),
            "identityNumber": "" if is_mixed else str(primary.get("identityNumber") or ""),
            "logicalKey": "" if is_mixed else str(primary.get("logicalKey") or ""),
            "continuesFrom": None if is_mixed else primary.get("continuesFrom"),
        })
    return preserved


def _continuation_roots(records: list[dict]) -> dict[int, int]:
    """fileIndex → fileIndex trang đầu, cho các tệp LLM báo là trang tiếp (continuesFrom) của tệp khác.

    Giấy nhiều trang chụp mỗi ảnh một trang: LLM nhận ra trang tiếp (không tiêu đề, mở giữa mẫu) ổn
    định hơn việc tự đánh dấu trang đầu, nên nối theo chuỗi trang tiếp → trang trước. Không nối giấy
    tùy thân (đã gộp theo số định danh) và bỏ liên kết trỏ ra ngoài danh sách tệp.
    """
    eligible = {record["fileIndex"] for record in records if not record["isIdentity"]}
    parent = {index: index for index in eligible}

    def find(index: int) -> int:
        while parent[index] != index:
            parent[index] = parent[parent[index]]
            index = parent[index]
        return index

    linked: set[int] = set()
    for record in records:
        file_index = record["fileIndex"]
        source = record["segment"].get("continuesFrom")
        if file_index not in eligible or not isinstance(source, int) or source == file_index or source not in eligible:
            continue
        first, second = find(source), find(file_index)
        if first != second:
            parent[max(first, second)] = min(first, second)
        linked.update((source, file_index))
    return {index: find(index) for index in linked}


def _segment_text(segment: dict, page_text_by_file: dict[int, dict[int, str]], full_text_by_file: dict[int, str]) -> str:
    pages = page_text_by_file.get(segment["fileIndex"]) or {}
    if not pages:
        return full_text_by_file.get(segment["fileIndex"], "")
    return "\n".join(
        pages.get(page, "") for page in range(segment["pageFrom"], segment["pageTo"] + 1)
    ).strip()


def _source_segment(segment: dict, page_count: int) -> dict:
    indexes = None
    if segment["pageFrom"] != 1 or segment["pageTo"] != page_count:
        indexes = list(range(segment["pageFrom"] - 1, segment["pageTo"]))
    return {"fileIndex": segment["fileIndex"], "pageIndexes": indexes}


def _face_rank(text: str) -> int:
    folded = _fold(text)
    has_front = any(marker in folded for marker in _FACE_FRONT_MARKERS)
    has_back = any(marker in folded for marker in _FACE_BACK_MARKERS)
    if has_front and not has_back:
        return 0
    if has_back and not has_front:
        return 1
    return 2


def _identity_number(text: str) -> str:
    match = _CCCD_RE.search(str(text or ""))
    return match.group(0) if match else ""


def _identity_key(record: dict, known_numbers: list[str]) -> str:
    llm_number = re.sub(r"\D+", "", record.get("identityNumber") or "")
    if len(llm_number) == 12:
        return f"id:{llm_number}"
    direct = _identity_number(record["ocrText"])
    if direct:
        return f"id:{direct}"
    digits = re.sub(r"\D+", "", record["ocrText"])
    for number in known_numbers:
        if number in digits or number[-9:] in digits:
            return f"id:{number}"
    subject = _fold(record.get("subjectName") or "")
    return f"name:{subject}" if len(subject.split()) >= 2 else ""


def _logical_group_key(record: dict) -> str:
    if record["isIdentity"]:
        return record.get("identityKey") or ""
    explicit = _fold(record.get("logicalKey") or "")
    if explicit:
        subject = _fold(record.get("subjectName") or "")
        return f"doc:{_fold(record['detectedType'])}:{subject}:{explicit}"
    # Chỉ tự suy nhóm với loại nhiều trang phổ biến và có đúng chủ thể; các loại khác giữ riêng để
    # không vô tình gộp hai quyết định/giấy chứng nhận độc lập của cùng một người.
    detected = _fold(record.get("detectedType") or "")
    subject = _fold(record.get("subjectName") or "")
    if "hoc ba" in detected and len(subject.split()) >= 2:
        return f"doc:hoc-ba:{subject}"
    return ""


def _is_blank_segment(segment: dict) -> bool:
    return _fold(segment.get("detectedType") or "") == _BLANK_PAGE_KEY


def _duplicate_files(raw_files: list[dict]) -> dict[int, int]:
    """{chỉ số tệp trùng: chỉ số tệp gốc} — tệp chọn lại y hệt (cùng nội dung byte) một tệp trước đó.

    Cán bộ hay chọn một tệp hai lần; đính cả hai thì thành hai dòng giống hệt nhau (số bản đã có ô
    "Số bản" riêng trên cổng), gộp thì thành một PDF lặp trang. Chỉ so nội dung, không so tên tệp.
    """
    first_by_content: dict[str, int] = {}
    duplicates: dict[int, int] = {}
    for index, file in enumerate(raw_files):
        data_url = str(file.get("dataUrl") or "")
        payload = data_url.split(",", 1)[1] if "," in data_url else data_url
        if not payload:
            continue
        if payload in first_by_content:
            duplicates[index] = first_by_content[payload]
        else:
            first_by_content[payload] = index
    return duplicates


def _has_letters(text: str) -> bool:
    """OCR có đọc ra CHỮ CÁI nào không (bỏ dòng "Trang n/m"): tệp chỉ có số trang/ký hiệu là trang trắng."""
    return any(ch.isalpha() for ch in _PAGE_HEADER_RE.sub(" ", str(text or "")))


def _drop_blank_segments(
    segments: list[dict],
    raw_files: list[dict],
    file_meta: dict[int, dict],
    page_text_by_file: dict[int, dict[int, str]] | None = None,
    full_text_by_file: dict[int, str] | None = None,
) -> tuple[list[dict], list[dict]]:
    """Bỏ khoảng trang trắng khỏi kế hoạch tách; trả (giữ lại, đã bỏ).

    Chỉ bỏ khoảng LLM gọi là trang trắng mà OCR cũng KHÔNG ra chữ cái nào. Khoảng OCR vẫn có chữ (mặt sau có
    dấu, chữ mờ, ảnh) thì nhập vào giấy liền kề cùng tệp — LLM có thể xem nhầm trang đó là trang trắng.
    File mà LLM gắn trang trắng cho MỌI trang nhưng OCR vẫn có chữ thì đính NGUYÊN file. Tệp OCR không ra chữ
    nào đã bị bỏ trước đó (`_has_letters`).
    """
    page_text_by_file = page_text_by_file or {}
    full_text_by_file = full_text_by_file or {}
    kept: list[dict] = []
    dropped: list[dict] = []
    for file_index, file in enumerate(raw_files):
        items = sorted(
            (segment for segment in segments if segment["fileIndex"] == file_index),
            key=lambda segment: segment["pageFrom"],
        )
        content = [dict(segment) for segment in items if not _is_blank_segment(segment)]
        if items and not content:
            page_count = int(file_meta[file_index]["pageCount"] or 1)
            kept.append(_fallback_segment(
                file_index, 1, page_count, str(file.get("name") or f"file-{file_index + 1}")
            ))
            continue
        file_dropped: list[dict] = []
        for segment in items:
            if not _is_blank_segment(segment):
                continue
            if not _has_letters(_segment_text(segment, page_text_by_file, full_text_by_file)):
                file_dropped.append(segment)
                continue
            # Nhập vào giấy gần nhất phía trước (đầu tệp thì phía sau); trang trắng thật nằm giữa đi theo luôn
            # để khoảng trang liền mạch.
            before = [c for c in content if c["pageTo"] < segment["pageFrom"]]
            if before:
                before[-1]["pageTo"] = segment["pageTo"]
            else:
                after = next(c for c in content if c["pageFrom"] > segment["pageTo"])
                after["pageFrom"] = segment["pageFrom"]
        dropped.extend(
            segment for segment in file_dropped
            if not any(c["pageFrom"] <= segment["pageFrom"] and segment["pageTo"] <= c["pageTo"] for c in content)
        )
        kept.extend(content)
    return kept, dropped


# Trang KHÔNG tiêu đề mà nội dung chỉ có trên một mẫu giấy nhiều mặt → loại giấy (đã fold) của mẫu đó.
# Giấy chứng nhận phẫu thuật (MS 04/BV-01) là tờ gấp: mặt ngoài "Những lần vào viện sau" + bìa có tiêu đề,
# mặt trong "Cách thức phẫu thuật" + "Khám lại". Quét mặt trong TRƯỚC bìa thì LLM hay ghép mặt trong vào
# Giấy ra viện ở trang trước (cùng bác sĩ ký) — req_c5e7b325c6e5.
_TRANG_THEO_MAU: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("phau thuat", ("cach thuc phau thuat", "nhung lan vao vien sau")),
)


def _doi_trang_ve_giay_cua_mau(
    segments: list[dict], page_text_by_file: dict[int, dict[int, str]]
) -> list[dict]:
    """Chuyển trang mép của một giấy sang giấy liền kề khi trang đó là mặt trong của mẫu giấy liền kề.

    Chỉ xét trang ĐẦU / CUỐI của đoạn có từ 2 trang, trang không mang tên loại giấy của đoạn đang chứa nó, và
    đoạn liền kề cùng tệp (sau với trang cuối, trước với trang đầu) đúng là loại giấy của mẫu.
    """
    result = [dict(segment) for segment in segments]
    by_file: dict[int, list[dict]] = {}
    for segment in result:
        by_file.setdefault(segment["fileIndex"], []).append(segment)
    for file_index, items in by_file.items():
        pages = page_text_by_file.get(file_index) or {}
        if not pages:
            continue
        items.sort(key=lambda segment: segment["pageFrom"])

        def thuoc_mau(page: int, owner: dict, neighbor: dict) -> bool:
            text = _fold(pages.get(page, ""))
            owner_type = _fold(owner.get("detectedType") or "")
            neighbor_type = _fold(neighbor.get("detectedType") or "")
            if not text or (owner_type and owner_type in text):
                return False
            return any(
                loai in neighbor_type and loai not in owner_type and any(dau in text for dau in dau_hieu)
                for loai, dau_hieu in _TRANG_THEO_MAU
            )

        for current, following in zip(items, items[1:]):
            # Trang cuối của đoạn trước → đầu đoạn sau.
            while current["pageTo"] > current["pageFrom"] and thuoc_mau(current["pageTo"], current, following):
                current["pageTo"] -= 1
                following["pageFrom"] -= 1
            # Trang đầu của đoạn sau → cuối đoạn trước.
            while following["pageTo"] > following["pageFrom"] and thuoc_mau(following["pageFrom"], following, current):
                following["pageFrom"] += 1
                current["pageTo"] += 1
    return sorted(result, key=lambda segment: (segment["fileIndex"], segment["pageFrom"]))


def _select_primary_index(detected_by_index: dict[int, str], count: int) -> int:
    if count <= 1:
        return 0
    for idx in range(count):
        detected = detected_by_index.get(idx) or ""
        if detected and detected not in _IDENTITY_DOCUMENT_TYPES and detected != "Tài liệu chứng thực":
            return idx
    for idx in range(count):
        detected = detected_by_index.get(idx) or ""
        if detected and detected not in _IDENTITY_DOCUMENT_TYPES:
            return idx
    return 0


def build_plan_items(files: list[dict], ocr_results: list[dict], llm_types: dict[int, Any] | None = None) -> list[dict]:
    llm_types = llm_types or {}
    # OCR service cam kết results[] khớp thứ tự input. Không map bằng fileName: người dùng có thể tải
    # nhiều file cùng tên "image.pdf", khi đó dict theo tên sẽ lấy nhầm OCR của file cuối cho mọi file.
    by_index = {index: item for index, item in enumerate(ocr_results)}
    docs: list[dict] = []

    for idx, file in enumerate(files):
        file_name = str(file.get("name") or f"file-{idx + 1}")
        ocr_item = by_index.get(idx, {})
        llm_info = _coerce_llm_document_info(llm_types[idx]) if idx in llm_types else {"detectedType": "", "documentName": ""}
        llm_detected = llm_info["detectedType"]
        rule_detected = detect_document_type(str(ocr_item.get("text") or ""), file_name)
        detected = llm_detected if llm_detected and llm_detected != _GENERIC_DOCUMENT_TYPE else rule_detected
        if not detected and llm_detected:
            detected = llm_detected
        if not detected:
            detected = _GENERIC_DOCUMENT_TYPE

        document_name = llm_info["documentName"] or normalize_document_name(file_name, detected)
        component_base_name = llm_info["documentName"] or detected
        docs.append(
            {
                "index": idx,
                "fileName": file_name,
                "detectedType": detected,
                "documentName": document_name,
                "componentBaseName": component_base_name,
            }
        )

    detected_by_index = {doc["index"]: doc["detectedType"] for doc in docs}
    primary_index = _select_primary_index(detected_by_index, len(docs))
    ordered_docs = [doc for doc in docs if doc["index"] == primary_index] + [
        doc for doc in docs if doc["index"] != primary_index
    ]

    used_document_names: set[str] = set()
    used_component_names: set[str] = set()
    items: list[dict] = []
    for doc in ordered_docs:
        idx = doc["index"]
        file_name = doc["fileName"]
        detected = doc["detectedType"]
        document_name = _unique_document_name(doc.get("documentName") or detected, used_document_names, detected)

        if idx == primary_index:
            component_name = DEFAULT_COPY_CERTIFICATION_COMPONENT
            target = "existing"
            component_index = 1
        else:
            base = doc.get("componentBaseName") or document_name
            if _fold(base) == _fold(_GENERIC_DOCUMENT_TYPE):
                # OCR trống/không phân loại được → base = "Tài liệu chứng thực" cho MỌI file.
                # Nếu đánh số tên THÀNH PHẦN bằng bộ đếm RIÊNG sẽ lệch pha với documentName và
                # sinh tên trần "Tài liệu chứng thực" — bị FE (khớp substring 2 chiều ở
                # attachmentKeyMatches) coi là trùng của "Tài liệu chứng thực 2/3…" nên bỏ sót
                # file (4/7). Dùng THẲNG documentName đã đánh số duy nhất làm tên thành phần →
                # mỗi file 1 thành phần riêng, các tên không lồng nhau.
                component_name = document_name
                used_component_names.add(_fold(component_name))
            else:
                component_name = _unique_document_name(base, used_component_names, detected)
            target = "new"
            component_index = None

        items.append(
            {
                "fileIndex": idx,
                "fileName": file_name,
                "documentName": document_name,
                "componentName": component_name,
                "target": target,
                "componentIndex": component_index,
                "needsAddComponent": target == "new",
                "detectedType": detected,
            }
        )

    return items


def _ocr_spelled_subject(subject: str, document_name: str, ocr_text: str) -> tuple[str, str]:
    """LLM hay "sửa" dấu họ tên cho quen mắt (thẻ in "HUẾ" → trả "Huệ") rồi đưa tên sai vào documentName = tên tệp
    trên cổng. Họ tên chủ thể trùng một dòng OCR khi bỏ dấu mà khác dấu → chép đúng dấu của dòng đó (chữ in trên
    giấy), sửa cả các chữ tương ứng trong documentName. Dò theo chuỗi từ liên tiếp: chữ OCR của một phần có thể đã
    gộp thành một dòng mỗi trang. Không chuỗi nào trùng → giữ nguyên."""
    words = subject.split()
    if not words:
        return subject, document_name
    want = [_fold(word) for word in words]
    tokens = str(ocr_text or "").split()
    for start in range(len(tokens) - len(words) + 1):
        window = tokens[start:start + len(words)]
        if [_fold(token) for token in window] != want or not any(ord(ch) > 127 for ch in "".join(window)):
            continue
        spelled = [token[:1] + token[1:].lower() if token.isupper() else token for token in window]
        if spelled == words:
            return subject, document_name
        fixes = {word: right for word, right in zip(words, spelled) if word != right}
        return " ".join(spelled), " ".join(fixes.get(token, token) for token in document_name.split(" "))
    return subject, document_name


def build_segment_plan_items(
    files: list[dict],
    segments: list[dict],
    file_meta: dict[int, dict],
    page_text_by_file: dict[int, dict[int, str]],
    full_text_by_file: dict[int, str],
    require_part_flag: bool = False,
) -> tuple[list[dict], list[dict]]:
    """Dựng attachment theo TÀI LIỆU LOGIC, không theo số file người dùng tải lên.

    require_part_flag (chế độ giữ nguyên file): mỗi file đã là một giấy đầy đủ, chỉ gom file với file
    khác khi LLM đánh dấu file là MỘT PHẦN của giấy nằm ở nhiều file. LLM đặt trùng logicalKey cho hai
    giấy độc lập cùng loại (hai giấy ra viện khác đợt) thì không được ghép thành một PDF.
    """
    records: list[dict] = []
    for order, segment in enumerate(segments):
        file_index = segment["fileIndex"]
        file = files[file_index]
        ocr_text = _segment_text(segment, page_text_by_file, full_text_by_file)
        llm_detected = canonical_document_type(segment.get("detectedType") or "")
        rule_detected = detect_document_type(ocr_text, "")
        # LLM đọc toàn bộ ngữ cảnh tài liệu nên nhãn LLM đã có là nguồn quyết định. Rule chỉ làm
        # fallback khi LLM không phân loại được; tuyệt đối không lấy một dòng có chữ "CCCD" trong
        # giấy cam đoan/danh sách đất để ghi đè cả tài liệu thành thẻ căn cước.
        detected = llm_detected if llm_detected != _GENERIC_DOCUMENT_TYPE else rule_detected
        detected = detected or _GENERIC_DOCUMENT_TYPE
        subject_name = str(segment.get("subjectName") or "").strip()
        raw_name = str(segment.get("documentName") or "").strip()
        if not raw_name:
            raw_name = detected if detected != _GENERIC_DOCUMENT_TYPE else str(file.get("name") or "")
        subject_name, raw_name = _ocr_spelled_subject(subject_name, raw_name, ocr_text)
        records.append({
            "order": order,
            "fileIndex": file_index,
            "fileName": str(file.get("name") or f"file-{file_index + 1}"),
            "segment": segment,
            "ocrText": ocr_text,
            "detectedType": detected,
            "documentName": raw_name,
            "subjectName": subject_name,
            "identityNumber": str(segment.get("identityNumber") or ""),
            "logicalKey": str(segment.get("logicalKey") or ""),
            "isIdentity": detected == "Căn cước công dân",
        })

    known_numbers: list[str] = []
    for record in records:
        if not record["isIdentity"]:
            continue
        candidate = re.sub(r"\D+", "", record.get("identityNumber") or "")
        number = candidate if len(candidate) == 12 else _identity_number(record["ocrText"])
        if number and number not in known_numbers:
            known_numbers.append(number)
    for record in records:
        if record["isIdentity"]:
            record["identityKey"] = _identity_key(record, known_numbers)
        if require_part_flag and not record["isIdentity"] and not record["segment"].get("isPartOfLargerDocument"):
            record["groupKey"] = ""
        else:
            record["groupKey"] = _logical_group_key(record)
    continuation_roots = _continuation_roots(records)
    for record in records:
        root = continuation_roots.get(record["fileIndex"])
        if root is not None:
            record["groupKey"] = f"cont:{root}"
    if not require_part_flag:
        # Phần kèm theo một văn bản (danh sách/phụ lục có tiêu đề riêng) LLM hay trả thành mục riêng với loại giấy
        # khác nhưng vẫn cùng logicalKey với văn bản chính. Khoá nhóm có loại giấy nên tách đôi một văn bản: đoạn
        # LIỀN TRANG ngay sau, cùng tệp, cùng logicalKey thì theo nhóm của đoạn trước.
        for previous, record in zip(records, records[1:]):
            same_key = _fold(record["logicalKey"]) and _fold(record["logicalKey"]) == _fold(previous["logicalKey"])
            if (same_key and previous.get("groupKey") and not record["isIdentity"] and not previous["isIdentity"]
                    and record["fileIndex"] == previous["fileIndex"]
                    and record["segment"].get("pageFrom") == (previous["segment"].get("pageTo") or 0) + 1):
                record["groupKey"] = previous["groupKey"]

    groups: list[list[dict]] = []
    group_position: dict[str, int] = {}
    for record in records:
        key = record.get("groupKey") or f"single:{record['order']}"
        if key not in group_position:
            group_position[key] = len(groups)
            groups.append([])
        groups[group_position[key]].append(record)

    # Hai mặt CCCD phải theo thứ tự trước→sau; các giấy tờ khác giữ thứ tự file/trang người dùng tải.
    for group in groups:
        if group and group[0]["isIdentity"]:
            group.sort(key=lambda record: (_face_rank(record["ocrText"]), record["order"]))
        else:
            group.sort(key=lambda record: record["order"])

    def group_name(group: list[dict]) -> str:
        if group[0]["isIdentity"]:
            subject = next((record["subjectName"] for record in group if record["subjectName"]), "")
            if subject:
                return f"CCCD {subject}"
            named = next((record["documentName"] for record in group if record["documentName"]), "")
            return named or "Căn cước công dân"
        return next((record["documentName"] for record in group if record["documentName"]), group[0]["detectedType"])

    # Ô bắt buộc STT1 ưu tiên một giấy tờ không phải CCCD; mọi nhóm còn lại thêm thành phần riêng.
    primary_group_index = next(
        (index for index, group in enumerate(groups) if group and not group[0]["isIdentity"]),
        0,
    ) if groups else 0
    ordered_groups = ([groups[primary_group_index]] + [
        group for index, group in enumerate(groups) if index != primary_group_index
    ]) if groups else []

    used_document_names: set[str] = set()
    attachments: list[dict] = []
    classified: list[dict] = []
    for group_index, group in enumerate(ordered_groups):
        primary = group[0]
        detected = primary["detectedType"]
        document_name = _unique_document_name(group_name(group), used_document_names, detected)
        sources = [
            _source_segment(record["segment"], file_meta[record["fileIndex"]]["pageCount"])
            for record in group
        ]
        item = {
            "fileIndex": sources[0]["fileIndex"],
            "fileName": primary["fileName"],
            "documentName": document_name,
            "componentName": DEFAULT_COPY_CERTIFICATION_COMPONENT if group_index == 0 else document_name,
            "target": "existing" if group_index == 0 else "new",
            "componentIndex": 1 if group_index == 0 else None,
            "needsAddComponent": group_index != 0,
            "detectedType": detected,
        }
        if len(sources) > 1 or sources[0].get("pageIndexes") is not None:
            item["sourceSegments"] = sources
        attachments.append(item)

        for record in group:
            classified.append({
                "fileIndex": record["fileIndex"],
                "fileName": record["fileName"],
                "pageFrom": record["segment"]["pageFrom"],
                "pageTo": record["segment"]["pageTo"],
                "detectedType": record["detectedType"],
                "documentName": document_name,
                "logicalGroup": record.get("groupKey") or None,
                "target": item["target"],
                "componentIndex": item["componentIndex"],
            })
    return attachments, sorted(classified, key=lambda item: (item["fileIndex"], item["pageFrom"]))


def _drop_identity_documents(attachments: list[dict],
                             identity_file_names: list[str] | None = None,
                             drop_identity_types: bool = False,
                             owner_groups: set[str] | None = None,
                             group_by_name: dict[str, str] | None = None,
                             excluded_file_names: list[str] | None = None) -> list[dict]:
    """Công dân trả lời KHÔNG chứng thực thẻ căn cước: thẻ đó chỉ dùng để điền form.

    `identity_file_names` là các tệp ĐÃ được phân loại vào ô "căn cước của chủ hồ sơ" lúc
    upload — khớp đích danh thì chính xác hơn để đây tự đoán lại theo loại giấy tờ. Không có
    danh sách (phiên cũ, một ô duy nhất nên không hề phân loại) mới rơi về suy theo loại.
    Lưu ý khác biệt: căn cước của NGƯỜI KHÁC vẫn là giấy cần chứng thực, và nó không nằm
    trong danh sách này.

    Phải xếp lại vai của các mục còn lại. Mục ĐẦU TIÊN luôn ứng với dòng có sẵn (STT1) của
    cổng, các mục sau mới là thành phần thêm mới; bỏ mục đầu mà không xếp lại là để trống
    đúng dòng bắt buộc và biến mọi thứ thành "new".
    """
    drop = set(identity_file_names or ())
    if owner_groups:
        # Biết số định danh chủ hồ sơ → chỉ bỏ thẻ căn cước CỦA CHÍNH người đó. Phân loại lúc upload
        # có thể xếp cả tệp căn cước của người khác (giấy cần chứng thực) vào ô căn cước chủ hồ sơ.
        excluded = set(excluded_file_names or ())
        kept = [
            item for item in attachments
            if str(item.get("fileName") or "") not in excluded
            and not (item.get("detectedType") in _IDENTITY_DOCUMENT_TYPES
                     and (group_by_name or {}).get(str(item.get("documentName") or "")) in owner_groups)
        ]
    else:
        kept = [
            item for item in attachments
            if str(item.get("fileName") or "") not in drop
            and not (drop_identity_types and item.get("detectedType") in _IDENTITY_DOCUMENT_TYPES)
        ]
    if len(kept) == len(attachments):
        return attachments
    for index, item in enumerate(kept):
        first = index == 0
        item["componentName"] = (
            DEFAULT_COPY_CERTIFICATION_COMPONENT if first else item["documentName"]
        )
        item["target"] = "existing" if first else "new"
        item["componentIndex"] = 1 if first else None
        item["needsAddComponent"] = not first
    return kept


def _duplicate_files_error(raw_files: list[dict], duplicate_of: dict[int, int]) -> str:
    return (
        f"Đã bỏ {len(duplicate_of)} tệp trùng (giống hệt tệp đã chọn trước, chỉ đính 1 lần): "
        + ", ".join(
            name if name == source else f"{name} (trùng {source})"
            for name, source in (
                (str(raw_files[dup].get("name") or ""), str(raw_files[src].get("name") or ""))
                for dup, src in sorted(duplicate_of.items())
            )
        )
        + "."
    )


def _plan_by_file_names(raw_files: list[dict], options: dict) -> dict:
    """Kế hoạch không OCR/LLM: mỗi tệp một tài liệu, tên = tên tệp gốc làm sạch theo ô "Tên tài liệu" (chữ, số, dấu
    cách, "_", "-"; ≤50 ký tự). Mục đầu vào STT1, mục sau thêm thành phần — cùng dạng kế hoạch giữ nguyên tệp; chế độ
    đa tab thì extension đưa từng mục về STT1 của tab mình."""
    errors: list[str] = []
    duplicate_of = _duplicate_files(raw_files)
    if duplicate_of:
        errors.append(_duplicate_files_error(raw_files, duplicate_of))
    excluded = {str(name) for name in options.get("excludeFileNames") or []}
    used_names: set[str] = set()
    attachments: list[dict] = []
    classified: list[dict] = []
    for file_index, file in enumerate(raw_files):
        file_name = str(file.get("name") or "")
        page_count = _pdf_page_count(file)
        skipped = file_index in duplicate_of or file_name in excluded
        document_name = "Tệp trùng" if file_index in duplicate_of else ""
        if not skipped:
            stem = file_name.rsplit(".", 1)[0] if "." in file_name else file_name
            document_name = _unique_document_name(stem, used_names, _GENERIC_DOCUMENT_TYPE)
            first = not attachments
            attachments.append({
                "fileIndex": file_index,
                "fileName": file_name,
                "documentName": document_name,
                "componentName": DEFAULT_COPY_CERTIFICATION_COMPONENT if first else document_name,
                "target": "existing" if first else "new",
                "componentIndex": 1 if first else None,
                "needsAddComponent": not first,
                "detectedType": "",
            })
        classified.append({
            "fileIndex": file_index,
            "fileName": file_name,
            "pageFrom": 1,
            "pageTo": page_count,
            "detectedType": "",
            "documentName": document_name,
            "logicalGroup": None,
            "target": "skipped" if skipped else attachments[-1]["target"],
            "componentIndex": None if skipped else attachments[-1]["componentIndex"],
        })
    return {
        "attachments": attachments,
        "extracted": {
            "documents": [f["name"] for f in raw_files],
            "ocrDocuments": [],
            "llmDocuments": [],
            "skippedOcr": [],
            "documentSplitEnabled": False,
            "documentPromptMode": "file_name",
            "classified": classified,
        },
        "stats": {"ocr_latency_ms": 0, "llm_latency_ms": 0, "total_latency_ms": 0},
        "ocr_text": "",
        "llm_output": {"documents": []},
        "errors": errors,
    }


async def plan(
    files: list[FileItem],
    options: dict | None = None,
    session: dict | None = None,
) -> dict:
    """Entry point đính kèm cho chung-thuc-ban-sao (gọi qua registry.get_attach_pipeline)."""
    _ = session
    options = options or {}
    split_documents = options.get("splitDocuments") is True
    errors: list[str] = []
    raw_files = [{"name": f.name, "type": f.type, "dataUrl": f.dataUrl} for f in files]
    # Không tách giấy, mỗi tệp tự là một hồ sơ (1 tệp, hoặc đa tab) và tài khoản tắt đổi tên tệp → tệp nào cũng vào STT1
    # của hồ sơ mình, OCR + LLM chỉ còn tác dụng đặt tên theo loại giấy. Bật đổi tên (hoặc router chưa đặt khoá) thì tên
    # vẫn theo loại giấy; bỏ căn cước theo loại giấy (excludeIdentityDocuments) cũng cần đọc nội dung.
    if (not split_documents and options.get("renameAttachmentFiles") is False
            and options.get("excludeIdentityDocuments") is not True
            and (len(raw_files) == 1 or options.get("splitMode") is True)):
        return _plan_by_file_names(raw_files, options)
    ocr_pairs = [
        (file_index, file)
        for file_index, file in enumerate(raw_files)
        if file.get("type") in _OCR_TYPES
    ]

    t0 = time.monotonic()
    # Cần OCR đầy đủ để tách PDF hỗn hợp. Vẫn chỉ gọi một batch OCR cho toàn bộ file hỗ trợ.
    ocr_results = await ocr.ocr_per_file([file for _, file in ocr_pairs]) if ocr_pairs else []
    ocr_ms = int((time.monotonic() - t0) * 1000)
    for idx, r in enumerate(ocr_results):
        if r.get("error"):
            # OCR lỗi thường do dịch vụ OCR chập chờn (502/timeout) — KHÔNG phải lỗi hồ sơ.
            # File vẫn được đính kèm (tên fallback qua build_plan_items), nên KHÔNG đẩy vào
            # `errors` để tránh hiện "Cảnh báo xử lý" gây hoang mang cho cán bộ; chỉ log để debug.
            logger.warning("OCR phân loại lỗi (tệp #%d): %s", idx + 1, r["error"])

    # Kết quả OCR khớp thứ tự input. Không map theo tên vì hai file "image.pdf" là hai nguồn khác nhau.
    ocr_by_index = {
        file_index: result
        for (file_index, _), result in zip(ocr_pairs, ocr_results)
    }
    file_meta: dict[int, dict[str, Any]] = {}
    page_text_by_file: dict[int, dict[int, str]] = {}
    full_text_by_file: dict[int, str] = {}
    llm_docs: list[dict[str, Any]] = []
    duplicate_of = _duplicate_files(raw_files)
    for file_index, file in enumerate(raw_files):
        text = str(ocr_by_index.get(file_index, {}).get("text") or "")
        page_count = _pdf_page_count(file)
        pages, boundaries_available = _split_ocr_pages(text, page_count)
        if boundaries_available and pages:
            page_count = max(page_count, max(int(page.get("pageNumber") or 1) for page in pages))
        file_meta[file_index] = {
            "pageCount": page_count,
            "pageBoundariesAvailable": boundaries_available,
        }
        full_text_by_file[file_index] = text
        page_text_by_file[file_index] = {
            int(page.get("pageNumber") or 1): str(page.get("ocrText") or "")
            for page in pages
        }
        if text.strip() and file_index not in duplicate_of:
            llm_docs.append({
                "fileIndex": file_index,
                "pageCount": page_count,
                "pageBoundariesAvailable": boundaries_available,
                "pages": pages,
            })

    t1 = time.monotonic()
    raw_segments: list[dict] = []
    if llm_docs:
        try:
            raw_segments = await (
                _classify_documents_with_llm(llm_docs)
                if split_documents
                else _classify_source_files_with_llm(llm_docs)
            )
        except Exception as e:  # noqa: BLE001
            errors.append(f"attachment_agent: {e}")
    llm_ms = int((time.monotonic() - t1) * 1000)

    segments = _validated_segments(raw_segments, raw_files, file_meta, errors)
    # Tệp scan trắng: OCR CHẠY ĐƯỢC mà không ra chữ cái nào (chỉ số trang/ký hiệu) → không đính, báo cán bộ.
    # OCR lỗi hoặc tệp không OCR được (docx…) KHÔNG tính là trắng. Mọi tệp đều trắng thì vẫn giữ, để kế hoạch
    # không rỗng.
    blank_files = {
        index for index, result in ocr_by_index.items()
        if not result.get("error") and not _has_letters(result.get("text")) and index not in duplicate_of
    }
    if len(blank_files) == len(raw_files):
        blank_files = set()
    if blank_files:
        errors.append(
            "Đã bỏ qua tệp trắng (không đọc được chữ nào): "
            + ", ".join(str(raw_files[i].get("name") or "") for i in sorted(blank_files))
            + " — nếu đó là ảnh cần chứng thực, cán bộ đính tay."
        )
    if duplicate_of:
        errors.append(_duplicate_files_error(raw_files, duplicate_of))
    duplicate_segments = [segment for segment in segments if segment["fileIndex"] in duplicate_of]
    segments = [segment for segment in segments if segment["fileIndex"] not in duplicate_of]
    blank_segments: list[dict] = [segment for segment in segments if segment["fileIndex"] in blank_files]
    segments = [segment for segment in segments if segment["fileIndex"] not in blank_files]
    if split_documents:
        segments, dropped = _drop_blank_segments(
            segments, raw_files, file_meta, page_text_by_file, full_text_by_file
        )
        blank_segments += dropped
        segments = _doi_trang_ve_giay_cua_mau(segments, page_text_by_file)
    else:
        segments = _preserve_source_file_segments(
            segments,
            raw_files,
            file_meta,
            is_identity_segment=lambda segment: canonical_document_type(
                segment.get("detectedType") or segment.get("documentName") or ""
            ) in _IDENTITY_DOCUMENT_TYPES,
            long_name_fallback="Hồ sơ chứng thực",
            skip_file_indexes=blank_files | set(duplicate_of),
        )
    attachments, classified = build_segment_plan_items(
        raw_files,
        segments,
        file_meta,
        page_text_by_file,
        full_text_by_file,
        require_part_flag=not split_documents,
    )
    classified = sorted(classified + [
        {
            "fileIndex": segment["fileIndex"],
            "fileName": str(raw_files[segment["fileIndex"]].get("name") or ""),
            "pageFrom": segment["pageFrom"],
            "pageTo": segment["pageTo"],
            "detectedType": "",
            "documentName": "Tệp trùng",
            "logicalGroup": None,
            "target": "skipped",
            "componentIndex": None,
        }
        for segment in duplicate_segments
    ] + [
        {
            "fileIndex": segment["fileIndex"],
            "fileName": str(raw_files[segment["fileIndex"]].get("name") or ""),
            "pageFrom": segment["pageFrom"],
            "pageTo": segment["pageTo"],
            "detectedType": segment.get("detectedType") or "",
            "documentName": segment.get("documentName") or "",
            "logicalGroup": None,
            "target": "skipped",
            "componentIndex": None,
        }
        for segment in blank_segments
    ], key=lambda item: (item["fileIndex"], item["pageFrom"]))
    # Tệp KHÔNG được đính (giấy ủy quyền có ô riêng ở bước trước; tệp bộ phân loại đã từ chối)
    # và tệp căn cước khi công dân chọn không chứng thực — cùng một việc: bỏ khỏi kế hoạch rồi
    # xếp lại vai, vì mục đầu tiên luôn ứng với dòng STT1 có sẵn của cổng.
    drop_names = [str(name) for name in options.get("excludeFileNames") or []]
    if options.get("excludeIdentityDocuments") is True:
        drop_names += [str(name) for name in options.get("identityFileNames") or []]
    owner_groups = {
        f"id:{number}" for number in (re.sub(r"\D+", "", str(n)) for n in options.get("ownerIdentityNumbers") or [])
        if len(number) == 12
    } if options.get("excludeIdentityDocuments") is True else set()
    if drop_names or options.get("excludeIdentityDocuments") is True:
        attachments = _drop_identity_documents(
            attachments, drop_names,
            drop_identity_types=options.get("excludeIdentityDocuments") is True
            and not options.get("identityFileNames"),
            owner_groups=owner_groups,
            group_by_name={str(row.get("documentName") or ""): str(row.get("logicalGroup") or "")
                           for row in classified if row.get("logicalGroup")},
            excluded_file_names=[str(name) for name in options.get("excludeFileNames") or []],
        )
        kept_names = {str(item.get("fileName") or "") for item in attachments}
        for row in classified:
            if str(row.get("fileName") or "") not in kept_names:
                row["target"] = "skipped"  # giữ trong trace để soi được, nhưng không đính
    skipped_ocr = [f["name"] for f in raw_files if f.get("type") not in _OCR_TYPES]
    indexed_ocr_results = []
    for file_index, file in enumerate(raw_files):
        result = ocr_by_index.get(file_index)
        if not result:
            continue
        indexed_ocr_results.append({
            **result,
            "name": f"fileIndex={file_index} · {file['name']}",
        })

    return {
        "attachments": attachments,
        "extracted": {
            "documents": [f["name"] for f in raw_files],
            "ocrDocuments": [
                raw_files[file_index]["name"]
                for file_index, result in ocr_by_index.items()
                if result.get("text")
            ],
            "llmDocuments": [raw_files[doc["fileIndex"]]["name"] for doc in llm_docs],
            "skippedOcr": skipped_ocr,
            "documentSplitEnabled": split_documents,
            "documentPromptMode": "split" if split_documents else "preserve",
            "classified": classified,
        },
        "stats": {
            "ocr_latency_ms": ocr_ms,
            "llm_latency_ms": llm_ms,
            "total_latency_ms": ocr_ms + llm_ms,
        },
        # Cho trace (AttachmentPlanResp tự lược 2 field này khỏi HTTP response).
        "ocr_text": join_ocr_documents(indexed_ocr_results),
        "llm_output": {"documents": raw_segments},
        "errors": errors,
    }


# Bí danh tương thích tên cũ (router/shim cũ gọi plan_copy_certification_attachments).
plan_copy_certification_attachments = plan
