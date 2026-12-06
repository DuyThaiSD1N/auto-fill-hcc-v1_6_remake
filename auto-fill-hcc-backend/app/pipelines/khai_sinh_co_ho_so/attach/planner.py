"""Đính kèm bước 3 cho thủ tục "Đăng ký khai sinh cho người đã có hồ sơ, giấy tờ cá nhân" (1.004772).

Bảng "Thành phần hồ sơ" của thủ tục này có 5 dòng CỐ ĐỊNH:
  STT 1 — Mẫu hộ tịch điện tử tương tác (Tờ khai.pdf): BẮT BUỘC nhưng hệ thống TỰ SINH từ bước Kê khai
          → planner KHÔNG BAO GIỜ đính file vào dòng này.
  STT 2 — Văn bản cam đoan về việc chưa được đăng ký khai sinh (một văn bản).
  STT 3 — Bản sao TOÀN BỘ hồ sơ, giấy tờ cá nhân: CCCD, thẻ BHYT, giấy tờ cư trú, bằng/chứng chỉ/học bạ,
          giấy chứng nhận kết hôn, trích lục khai tử của cha/mẹ, giấy đề nghị xác nhận…
          → Ô GOM: NHIỀU tài liệu cùng vào một dòng (khác đăng ký lại khai sinh — ở đó mỗi ô một file).
  STT 4 — Văn bản xác nhận của Thủ trưởng cơ quan (chỉ khi người yêu cầu là cán bộ/CCVC/lực lượng vũ trang).
  STT 5 — Văn bản ủy quyền (chỉ khi ủy quyền thực hiện).

Tờ khai bản GIẤY người dân nộp kèm chỉ dùng để OCR ở bước 2; đính vào thành phần MỚI để không đụng
STT 1 mà cũng không bỏ rơi file nào.

Cài đặt "Tách giấy tờ" (``options.splitDocuments`` là boolean true): tệp scan gộp nhiều giấy được chia theo
trang trước, rồi mỗi giấy mới được phân loại riêng (xem ``_plan_tach_giay_to``). Thiếu cờ → giữ nguyên tệp.
"""
import re
import time
import unicodedata
from typing import Any

from app.config import settings
# Helper chia trang/cắt PDF của bộ tách HKD không gắn với giấy tờ HKD (prompt chia giấy là của thủ tục này).
from app.pipelines._shared import kinh_doanh_tach_giay_to as tach
from app.pipelines._shared.identity_merge import merge_identity_attachments
from app.pipelines._shared.ten_tai_lieu_tu_phap import (
    MAX_LEN,
    TEN_DU_PHONG,
    TEN_THE,
    ten_moi,
    ten_rieng,
    ten_sach,
    ten_tai_lieu,
    ten_tu_tep,
)
from app.pipelines.khai_sinh_co_ho_so.attach import prompt
from app.process.schemas import FileItem
from app.services.llm import client

_OCR_TYPES = {"image/jpeg", "image/png", "image/jpg", "application/pdf"}

_ALLOWED_TYPES = {
    "commitment",
    "personal_document",
    "civil_servant_doc",
    "authorization",
    "paper_declaration",
    "other",
}

# Ô CÓ SẴN trên form → (componentIndex, đoạn text khớp dòng). FE khớp componentName theo substring đã
# fold nên chỉ cần đoạn đặc trưng; componentIndex chỉ là gợi ý vị trí (FE tự dò lại theo tên nếu lệch).
_ROW_2 = "Văn bản cam đoan của người yêu cầu về việc chưa được đăng ký khai sinh"
_ROW_3 = (
    "Bản sao toàn bộ hồ sơ, giấy tờ của người yêu cầu hoặc hồ sơ, giấy tờ, tài liệu khác "
    "trong đó có thông tin liên quan đến nội dung khai sinh"
)
_ROW_4 = (
    "Trường hợp người yêu cầu đăng ký khai sinh là cán bộ, công chức, viên chức, người đang công tác "
    "trong lực lượng vũ trang"
)
_ROW_5 = (
    "Văn bản ủy quyền theo quy định của pháp luật trong trường hợp ủy quyền thực hiện việc "
    "đăng ký khai sinh"
)

_EXISTING_ROUTE = {
    "commitment": (2, _ROW_2),
    "personal_document": (3, _ROW_3),
    "civil_servant_doc": (4, _ROW_4),
    "authorization": (5, _ROW_5),
}

# STT 3 là ô GOM: nhiều tài liệu cùng vào một dòng. Các ô còn lại chỉ nhận một tài liệu; file thứ hai
# rơi xuống STT 3 vì bản chất nó vẫn là "hồ sơ, giấy tờ khác của người yêu cầu".
_MULTI_FILE_SLOTS = {3}
_OVERFLOW_ROUTE = (3, _ROW_3)

# Nhãn hiển thị (documentName = tên tài liệu khi upload) cho từng loại.
_DOC_LABEL = {
    "commitment": "Bản cam đoan",
    "personal_document": "Giấy tờ cá nhân",
    "civil_servant_doc": "Văn bản xác nhận của cơ quan",
    "authorization": "Văn bản ủy quyền",
    "paper_declaration": "Tờ khai đăng ký",
    "other": "Tài liệu khai sinh",
}

_CCCD_MARKERS = (
    "can cuoc cong dan", "the can cuoc", "cccd", "citizen identity",
    "identity card", "chung minh nhan dan", "so dinh danh ca nhan", "idvnm",
)
_PERSONAL_DOC_MARKERS = (
    "bao hiem y te", "bhyt", "ma so bhxh",
    "giay chung nhan ket hon", "trich luc khai tu", "giay chung tu", "giay bao tu",
    "hoc ba", "bang tot nghiep", "chung chi", "ho so hoc tap",
    "giay xac nhan thong tin ve cu tru", "giay de nghi xac nhan", "ho chieu",
)
_COMMITMENT_MARKERS = ("cam doan", "cam ket")
_MAT_THE_RE = re.compile(r" mặt (trước|sau)$")


def _fold(value: str) -> str:
    text = unicodedata.normalize("NFD", value or "")
    text = "".join(ch for ch in text if unicodedata.category(ch) != "Mn")
    return re.sub(r"\s+", " ", text.replace("Đ", "D").replace("đ", "d")).strip().lower()


def _is_cccd_text(text: str) -> bool:
    folded = _fold(text)
    return any(marker in folded for marker in _CCCD_MARKERS)


def _is_personal_document_text(text: str) -> bool:
    folded = _fold(text)
    return any(marker in folded for marker in _PERSONAL_DOC_MARKERS)


def _is_commitment_text(text: str) -> bool:
    """Bản cam đoan CỦA THỦ TỤC NÀY: cam đoan về việc chưa được đăng ký khai sinh."""
    folded = _fold(text)
    if not any(marker in folded for marker in _COMMITMENT_MARKERS):
        return False
    return "chua duoc dang ky khai sinh" in folded or "chua dang ky khai sinh" in folded


def _extract_person_name(text: str) -> str:
    """Trích họ tên chủ CCCD từ OCR (sau 'Full name'/'Họ và tên'...) để đặt tên tài liệu riêng."""
    if not text:
        return ""
    m = re.search(
        r"(?:Full name|tên khai sinh|H[oọ] và tên|H[oọ], chữ đệm)\s*[:.\-/]*\s*"
        r"([A-ZÀ-ỸĐ][A-ZÀ-ỸĐ\s]{2,45}?)\s+"
        r"(?:Ngày|Ngay|Date|Quốc|Quoc|Giới|Gioi|Sex|Nationality|Số|So)\b",
        text,
    )
    if not m:
        return ""
    name = re.sub(r"\s+", " ", m.group(1)).strip()
    name = re.sub(r"\b[Ii]\b$", "", name).strip()
    return name.title() if name else ""


def _canonical_type(value: str) -> str:
    t = re.sub(r"[\s-]+", "_", str(value or "").strip().lower())
    aliases = {
        "identity": "personal_document",
        "cccd": "personal_document",
        "cmnd": "personal_document",
        "passport": "personal_document",
        "residence_proof": "personal_document",
        "education_document": "personal_document",
        "commitment_statement": "commitment",
    }
    t = aliases.get(t, t)
    # Mã loại lạ / rỗng = LLM không trả loại hợp lệ → luật dò chữ dự phòng quyết.
    return t if t in _ALLOWED_TYPES else ""


async def _classify_with_llm(documents: list[dict[str, Any]]) -> dict[int, dict[str, str]]:
    if not documents:
        return {}
    messages = [
        {"role": "system", "content": prompt.SYSTEM_PROMPT},
        {"role": "user", "content": prompt.build_user_prompt(documents)},
    ]
    raw = await client.chat(messages, max_tokens=700, enable_thinking=settings.agent_reasoning)
    parsed = client.extract_json_block(raw)
    parsed_docs = parsed.get("documents", []) or []

    def _coerce(item: dict) -> dict[str, str]:
        return {
            "type": _canonical_type(item.get("type") or item.get("docType")),
            "title": str(item.get("title") or "").strip(),
            "matThe": str(item.get("matThe") or "").strip().lower(),
            "chuThe": str(item.get("chuThe") or "").strip(),
        }

    out: dict[int, dict[str, str]] = {}
    # Bền vững: LLM trả đúng số lượng → map theo THỨ TỰ (tránh lệch 0/1-based index).
    if len(parsed_docs) == len(documents):
        for pos, item in enumerate(parsed_docs):
            out[documents[pos]["index"]] = _coerce(item)
        return out
    raw_items: list[tuple[int, dict]] = []
    for item in parsed_docs:
        try:
            raw_items.append((int(item.get("index")), item))
        except Exception:  # noqa: BLE001
            continue
    offset = 0 if any(r == 0 for r, _ in raw_items) else 1
    valid = {d["index"] for d in documents}
    for r, item in raw_items:
        idx = r - offset
        if idx in valid:
            out[idx] = _coerce(item)
    return out


def _unique_label(base: str, used: set[str]) -> str:
    """Tên DUY NHẤT (form coi trùng tên là 'đã có' → bỏ qua). Trùng → thêm ' 2', ' 3'... vẫn ≤ 45 ký tự."""
    return ten_moi(base, used, TEN_DU_PHONG)


def _ten_so(base: str, n: int) -> str:
    """``base`` + " n", cắt ``base`` ở ranh giới chữ để tổng vẫn ≤ 45 ký tự."""
    tail = f" {n}"
    words = base.split()
    while len(words) > 1 and len(" ".join(words)) + len(tail) > MAX_LEN:
        words.pop()
    return " ".join(words)[:MAX_LEN - len(tail)].strip() + tail


def _danh_so_ten_trung(attachments: list[dict], classified: list[dict]) -> None:
    """Tách giấy tờ: các giấy CÙNG TÊN được đánh số từ 1 ("Căn cước công dân 1", "Căn cước công dân 2").

    Tên file tải lên cổng chính là documentName (extension đặt tên PDF cắt ra theo nó). Chạy SAU khi ghép
    hai mặt CCCD để mặt sau đã gộp không chiếm một số. Tên không trùng giữ nguyên, không gắn số.
    """
    so_lan: dict[str, int] = {}
    for item in attachments:
        key = _fold(item["_ten_goc"])
        so_lan[key] = so_lan.get(key, 0) + 1
    da_dem: dict[str, int] = {}
    used: set[str] = set()
    ten_theo_tep: dict[int, str] = {}
    for item in attachments:
        base = item["_ten_goc"]
        key = _fold(base)
        if so_lan[key] > 1:
            while True:
                da_dem[key] = da_dem.get(key, 0) + 1
                name = _ten_so(base, da_dem[key])
                if _fold(name) not in used:
                    break
            used.add(_fold(name))
        else:
            name = _unique_label(base, used)
        item["documentName"] = item["detectedType"] = name
        if item.get("target") == "new":
            item["componentName"] = name
        for ref in item.get("sourceFileIndexes") or [item["fileIndex"]]:
            ten_theo_tep[int(ref)] = name
    for entry in classified:
        name = ten_theo_tep.get(int(entry["fileIndex"]))
        if name is None:
            continue
        entry["documentName"] = name
        if entry.get("target") == "new":
            entry["componentName"] = name


def _fallback_type(doc_type: str, text: str) -> str:
    """LLM không trả loại hợp lệ cho tệp (lỗi / thiếu phần tử) → đoán theo OCR; LLM đã trả loại (kể cả other) thì giữ.

    Mọi giấy tờ mang thông tin nhân thân của người được khai sinh đều thuộc STT 3, nên dự phòng ở đây
    thiên về personal_document: bỏ sót một giấy tờ cá nhân vào ô gom tệ hơn là gắn dư một thành phần.
    """
    if doc_type:
        return doc_type
    if _is_commitment_text(text):
        return "commitment"
    if _is_cccd_text(text) or _is_personal_document_text(text):
        return "personal_document"
    return "other"


async def _plan_theo_tep(
    files: list[FileItem],
    options: dict | None = None,
    session: dict | None = None,
    *,
    danh_so_tu_1: bool = False,
) -> dict:
    """Phân loại NGUYÊN từng tệp vào dòng thành phần hồ sơ.

    ``danh_so_tu_1`` (chế độ tách giấy tờ): giấy trùng tên đánh số " 1", " 2"… thay vì giữ tên trơn cho
    giấy đầu và " 2", " 3" cho giấy sau.
    """
    _ = options or {}
    errors: list[str] = []
    raw_files = [{"name": f.name, "type": f.type, "dataUrl": f.dataUrl} for f in files]
    ocr_files = [f for f in raw_files if f.get("type") in _OCR_TYPES]

    from app.services import ocr

    t0 = time.monotonic()
    ocr_results = await ocr.ocr_per_file(ocr_files) if ocr_files else []
    ocr_ms = int((time.monotonic() - t0) * 1000)
    for r in ocr_results:
        if r.get("error"):
            errors.append(f"OCR {r.get('name')}: {r['error']}")

    ocr_by_name = {r.get("name"): r for r in ocr_results}
    llm_docs = [
        {"index": idx, "fileName": file.get("name"),
         "text": str(ocr_by_name.get(file.get("name"), {}).get("text") or "")}
        for idx, file in enumerate(raw_files)
    ]

    t1 = time.monotonic()
    llm_types: dict[int, dict[str, str]] = {}
    if llm_docs:
        try:
            llm_types = await _classify_with_llm(llm_docs)
        except Exception as e:  # noqa: BLE001
            errors.append(f"attachment_agent: {e}")
    llm_ms = int((time.monotonic() - t1) * 1000)

    used_labels: set[str] = set()
    used_single_slots: set[int] = set()
    attachments: list[dict] = []
    classified: list[dict] = []
    identity_indexes: set[int] = set()
    for idx, file in enumerate(raw_files):
        detected = llm_types.get(idx) or {"type": "", "title": ""}
        text = str(ocr_by_name.get(file.get("name"), {}).get("text") or "")
        doc_type = _fallback_type(detected["type"], text)

        route = _EXISTING_ROUTE.get(doc_type)
        if route and route[0] in used_single_slots:
            # Ô một-file đã có chủ → dồn xuống ô gom STT 3 thay vì đẻ thành phần mới.
            route = _OVERFLOW_ROUTE
        if route:
            comp_index, existing_component = route
            if comp_index not in _MULTI_FILE_SLOTS:
                used_single_slots.add(comp_index)
            if comp_index == _OVERFLOW_ROUTE[0]:
                # Ô gom chứa nhiều giấy tờ khác nhau → tên tài liệu phải nói rõ đó là giấy gì,
                # kèm tên người với CCCD để cán bộ phân biệt được các file trong cùng một dòng.
                label = detected.get("title") or _DOC_LABEL[doc_type]
                if detected.get("matThe") in ("truoc", "sau", "ca_hai"):
                    # LLM xác nhận là thẻ: "Căn cước công dân <tên riêng> [mặt]", không ghi cả họ tên.
                    base_name = ten_tai_lieu("", {"matThe": detected["matThe"], "chuThe": detected.get("chuThe")})
                else:
                    # Chỉ gắn tên người khi tài liệu ĐÚNG là một tấm thẻ: bộ gộp nhiều giấy có CCCD ở trang đầu mà
                    # gắn tên thì đọc như CCCD của một người.
                    is_card = any(k in _fold(label) for k in ("can cuoc", "chung minh"))
                    person = ten_rieng(_extract_person_name(text)) if is_card and _is_cccd_text(text) else ""
                    base_name = f"{TEN_THE} {person}" if person else label
            else:
                base_name = detected.get("title") or _DOC_LABEL.get(doc_type, "Tài liệu")
            base_name = ten_sach(base_name, _DOC_LABEL[doc_type])
            document_name = _unique_label(base_name, used_labels)
            item = {
                "fileIndex": idx,
                "fileName": file["name"],
                "documentName": document_name,
                "componentName": existing_component,
                "target": "existing",
                "componentIndex": comp_index,
                "needsAddComponent": False,
                "detectedType": document_name,
                "_ten_goc": base_name,
            }
        else:
            # paper_declaration / other: không thuộc ô nào có sẵn. KHÔNG đính vào STT 1 (mẫu điện tử
            # do hệ thống tự sinh) — thêm thành phần mới để không bỏ rơi file người dân đã tải lên.
            # Tờ khai giấy luôn mang tên cố định, không lấy title LLM đặt.
            if doc_type == "paper_declaration":
                label = _DOC_LABEL["paper_declaration"]
            else:
                # Giấy chưa học LLM không đặt tên → tên tệp đọc được như chữ, tên máy sinh → tên chung.
                stem = ten_tu_tep(file["name"])
                label = detected.get("title") or (stem if stem != TEN_DU_PHONG else _DOC_LABEL["other"])
            label = ten_sach(label, _DOC_LABEL["other"])
            component_name = _unique_label(label, used_labels)
            item = {
                "fileIndex": idx,
                "fileName": file["name"],
                "documentName": component_name,
                "componentName": component_name,
                "target": "new",
                "componentIndex": None,
                "needsAddComponent": True,
                "detectedType": component_name,
                "_ten_goc": label,
            }

        # Chỉ giấy tờ cá nhân mới được ghép 2 mặt. Tờ khai/bản cam đoan cũng in "Số định danh cá nhân"
        # trùng số CCCD → nếu đưa vào đây sẽ bị ghép nhầm thành "mặt sau" CCCD và rơi vào STT 3.
        if doc_type == "personal_document" and _is_cccd_text(text):
            identity_indexes.add(idx)

        attachments.append(item)
        classified.append({
            "fileIndex": idx,
            "fileName": file["name"],
            "type": doc_type,
            "target": item["target"],
            "componentIndex": item["componentIndex"],
            "documentName": item["documentName"],
            "componentName": item["componentName"],
        })

    # Hai mặt chỉ được ghép khi OCR chứng minh cùng số định danh. Mỗi chủ thể khác nhau vẫn là một
    # item riêng; mặt sau không xác định được chủ thể được giữ lẻ.
    attachments = merge_identity_attachments(
        attachments,
        {
            idx: str(ocr_by_name.get(file.get("name"), {}).get("text") or "")
            for idx, file in enumerate(raw_files)
        },
        identity_indexes,
    )
    for item in attachments:
        # Hai mặt thẻ đã gộp một tệp → tên bỏ phần "mặt trước/mặt sau" của mặt đứng đầu.
        if len(item.get("sourceFileIndexes") or []) > 1:
            item["_ten_goc"] = _MAT_THE_RE.sub("", item["_ten_goc"])
            item["documentName"] = item["detectedType"] = _MAT_THE_RE.sub("", item["documentName"])
            if item.get("target") == "new":
                item["componentName"] = item["documentName"]
    if danh_so_tu_1:
        _danh_so_ten_trung(attachments, classified)
    for item in attachments:
        item.pop("_ten_goc", None)

    return {
        "attachments": attachments,
        "extracted": {
            "documents": [f["name"] for f in raw_files],
            "ocrDocuments": [r.get("name") for r in ocr_results if r.get("text")],
            "llmDocuments": [doc["fileName"] for doc in llm_docs],
            "sessionId": (session or {}).get("request_id"),
            "classified": classified,
        },
        "stats": {
            "ocr_latency_ms": ocr_ms,
            "llm_latency_ms": llm_ms,
            "total_latency_ms": ocr_ms + llm_ms,
        },
        "errors": errors,
    }


async def _chia_giay(pages_by_file: dict[int, list[str]]) -> dict[int, list[int]]:
    """LLM chỉ ra trang nào MỞ giấy mới → {tệp: [trang đầu 0-based]}."""
    total = sum(len(pages) for pages in pages_by_file.values())
    # temperature 0: chỉ ra số trang, cần ổn định giữa các lần chạy cùng tệp.
    raw = await client.chat(
        [
            {"role": "system", "content": prompt.SPLIT_SYSTEM_PROMPT},
            {"role": "user", "content": prompt.build_split_user_prompt(pages_by_file)},
        ],
        temperature=0,
        max_tokens=max(300, min(2000, 100 + 20 * total)),
        enable_thinking=settings.agent_reasoning,
    )
    return tach.page_starts(client.extract_json_block(raw), pages_by_file)


def _ve_tep_goc(item: dict, segments: list[dict]) -> dict:
    """Mục kế hoạch trên tệp ảo (một giấy đã cắt) → mục trên tệp gốc kèm sourceSegments.

    Hai mặt CCCD nằm ở hai tệp ảo được merge_identity_attachments gộp bằng sourceFileIndexes → giữ đủ cả hai.
    """
    refs = item.get("sourceFileIndexes") or [item["fileIndex"]]
    parts = [segments[int(ref)] for ref in refs]
    out = {k: v for k, v in item.items() if k not in ("sourceSegments", "sourceFileIndexes")}
    out["fileIndex"] = parts[0]["source"]
    if all(part["pages"] is None for part in parts):
        if len(parts) > 1:
            out["sourceFileIndexes"] = [part["source"] for part in parts]
    else:
        # pageIndexes None = lấy cả tệp (extension hiểu như vậy).
        out["sourceSegments"] = [
            {"fileIndex": part["source"], "pageIndexes": part["pages"]} for part in parts
        ]
    return out


async def _plan_tach_giay_to(
    files: list[FileItem],
    options: dict | None = None,
    session: dict | None = None,
) -> dict:
    """Tách tệp scan gộp nhiều giấy rồi phân loại TỪNG giấy.

    Không tách thì cả bộ (cam đoan + CCCD + ủy quyền…) chỉ vào được một dòng. Cách làm:
    1. OCR tệp gốc một lần; LLM đọc đầu từng trang, chỉ ra trang nào mở giấy mới.
    2. Cắt mỗi đoạn thành PDF con, chạy ``_plan_theo_tep`` trên các PDF con (chữ OCR nạp sẵn qua
       ``ocr.preset_texts``, không OCR lần hai) → cam đoan vào STT 2, giấy tờ cá nhân STT 3, ủy quyền STT 5…
    3. Đổi kế hoạch về tệp gốc bằng ``sourceSegments``; extension cắt trang trước khi tải lên cổng.
    LLM chia lỗi / tệp ảnh / số trang OCR lệch PDF → tệp đó đính nguyên như không tách.
    """
    from app.services import ocr

    raw_files = [{"name": f.name, "type": f.type, "dataUrl": f.dataUrl, "role": f.role} for f in files]
    ocr_pairs = [(idx, file) for idx, file in enumerate(raw_files) if file.get("type") in _OCR_TYPES]
    t0 = time.monotonic()
    ocr_results = await ocr.ocr_per_file([file for _, file in ocr_pairs]) if ocr_pairs else []
    ocr_ms = int((time.monotonic() - t0) * 1000)
    texts = {
        idx: str(result.get("text") or "")
        for (idx, _), result in zip(ocr_pairs, ocr_results)
        if not result.get("error") and str(result.get("text") or "").strip()
    }
    pages_by_file = {
        idx: pages for idx, text in texts.items() if len(pages := tach.split_pages(text)) > 1
    }

    errors: list[str] = []
    t1 = time.monotonic()
    starts: dict[int, list[int]] = {}
    if pages_by_file:
        try:
            starts = await _chia_giay(pages_by_file)
        except Exception as e:  # noqa: BLE001 — chia giấy hỏng thì đính nguyên tệp
            errors.append(f"Tách giấy tờ: {e} — đính nguyên tệp.")
    split_ms = int((time.monotonic() - t1) * 1000)

    segments = tach.build_segments(raw_files, texts, starts)
    virtual = [FileItem(**segment["file"]) for segment in segments]
    with ocr.preset_texts({seg["file"]["dataUrl"]: seg["text"] for seg in segments if seg["text"]}):
        result = await _plan_theo_tep(virtual, options, session, danh_so_tu_1=True)

    result["attachments"] = [_ve_tep_goc(item, segments) for item in result.get("attachments") or []]
    extracted = dict(result.get("extracted") or {})
    classified = []
    for entry in extracted.get("classified") or []:
        segment = segments[int(entry["fileIndex"])]
        entry = {**entry, "fileIndex": segment["source"],
                 "fileName": raw_files[segment["source"]]["name"]}
        if segment["pages"] is not None:
            entry["pageFrom"], entry["pageTo"] = segment["pages"][0] + 1, segment["pages"][-1] + 1
        classified.append(entry)
    result["extracted"] = {
        **extracted,
        "documents": [file["name"] for file in raw_files],
        "attachmentMode": "split_documents",
        "classified": classified,
        "tachGiayTo": [
            {"fileName": raw_files[seg["source"]]["name"],
             "pages": "cả tệp" if seg["pages"] is None else [p + 1 for p in seg["pages"]]}
            for seg in segments
        ],
    }
    result["errors"] = [*errors, *(result.get("errors") or [])]
    stats = dict(result.get("stats") or {})
    stats["ocr_latency_ms"] = int(stats.get("ocr_latency_ms") or 0) + ocr_ms
    stats["llm_latency_ms"] = int(stats.get("llm_latency_ms") or 0) + split_ms
    stats["total_latency_ms"] = int(stats.get("total_latency_ms") or 0) + ocr_ms + split_ms
    result["stats"] = stats
    return result


async def plan_khai_sinh_co_ho_so_attachments(
    files: list[FileItem],
    options: dict | None = None,
    session: dict | None = None,
) -> dict:
    """Chỉ boolean ``True`` mới tách (và extension phải cắt được trang); client cũ giữ nguyên tệp."""
    planner = _plan_tach_giay_to if tach.split_requested(options) else _plan_theo_tep
    return await planner(files, options, session)


plan = plan_khai_sinh_co_ho_so_attachments

__all__ = ["plan", "plan_khai_sinh_co_ho_so_attachments"]
