"""Đính kèm cho thủ tục Đăng ký thành lập công ty TNHH một thành viên (2.001583), chế độ KHÔNG tách tệp.

Theo ảnh ánh xạ người dùng gửi (13/12/2026): bộ hồ sơ thường là MỘT tệp PDF gộp (trang bìa Danh mục hồ sơ, Giấy đề nghị
Mẫu số 2, Điều lệ, Danh sách chủ sở hữu hưởng lợi Mẫu số 10) → tải CÙNG tệp đó lên ở MỖI dòng loại tài liệu nó chứa:
"Giấy đề nghị đăng ký doanh nghiệp", "Điều lệ công ty" và "Khác" (cổng bản một thành viên không có loại riêng cho Danh
sách chủ sở hữu hưởng lợi). Trang bìa danh mục không có dòng riêng. Tệp lẻ trùng nội dung tệp gộp (Mẫu số 2, Điều lệ,
Mẫu số 10 tải riêng) KHÔNG đính thêm, tránh nộp trùng.

OCR + LLM chỉ để biết tệp chứa những giấy nào; route loại → loại tài liệu của cổng là TẤT ĐỊNH. Mỗi dòng đính kèm mang
``rowPlan`` để extension tải tệp theo TỪNG DÒNG (một tệp có thể lên nhiều dòng, tệp không có dòng thì không tải).
"""

import re
import time
import unicodedata
from pathlib import Path

from app.config import settings
from app.pipelines._shared import fold as _fold
from app.process.schemas import FileItem
from app.services.llm import client

from .prompt import SYSTEM_PROMPT, build_user_prompt

_OCR_TYPES = {"image/jpeg", "image/png", "image/jpg", "application/pdf"}

# Loại tài liệu đính kèm của cổng (dropdown "Loại tài liệu đính kèm", hồ sơ LLC1). Khoá = hợp đồng với ATTACH_TYPE của
# extension (content/procedures/business-registration.js); nhãn = chữ hiển thị trên cổng, extension khớp option theo nhãn.
_CAT_BUSREG = "ENTREGFRM"
_CAT_CHARTER = "CHARTER"
_CAT_OTHERS = "OTHERS"
_CAT_CPID = "DN_CPID"
_CAT_ORGCERT = "DN_ORGCERT"
_CAT_ESTDEC = "DN_ESTDEC"
_CAT_OWNERAUTH = "DN_OWNERAUTH"
_CAT_AUTH = "DN_AUTH"
_CAT_SOCIAL = "DN_SOCIAL"
_CAT_FEE = "DN_FEE"
_CAT_INVEST = "DN_INVEST"
_CAT_HKDCERT = "DN_HKDCERT"

_LABEL_BY_CAT = {
    _CAT_BUSREG: "Giấy đề nghị đăng ký doanh nghiệp",
    _CAT_CHARTER: "Điều lệ công ty",
    _CAT_CPID: "Bản sao Giấy tờ pháp lý cá nhân",
    _CAT_ORGCERT: "Bản sao Giấy chứng nhận đăng ký kinh doanh/GCNĐKDN/Giấy tờ khác tương đương",
    _CAT_ESTDEC: "Bản sao Quyết định thành lập",
    _CAT_OWNERAUTH: "Văn bản ủy quyền của chủ sở hữu",
    _CAT_AUTH: "Văn bản ủy quyền cho người đại diện làm thủ tục ĐKDN",
    _CAT_SOCIAL: "Cam kết của doanh nghiệp xã hội",
    _CAT_FEE: "Biên lai thu lệ phí",
    _CAT_INVEST: "Chứng nhận đăng ký đầu tư đối với nhà đầu tư nước ngoài theo quy định của Luật đầu tư",
    _CAT_HKDCERT: "Bản sao Giấy chứng nhận đăng ký hộ kinh doanh",
    _CAT_OTHERS: "Khác",
}

# Loại giấy (LLM) → loại tài liệu của cổng. dossier_index: trang bìa danh mục, không có dòng riêng.
_CAT_BY_TYPE = {
    "business_form": _CAT_BUSREG,
    "charter": _CAT_CHARTER,
    "beneficial_owner_list": _CAT_OTHERS,
    "personal_legal": _CAT_CPID,
    "organization_cert": _CAT_ORGCERT,
    "establishment_decision": _CAT_ESTDEC,
    "owner_authorization": _CAT_OWNERAUTH,
    "authorization": _CAT_AUTH,
    "social_commitment": _CAT_SOCIAL,
    "fee_receipt": _CAT_FEE,
    "investment_cert": _CAT_INVEST,
    "household_cert": _CAT_HKDCERT,
    "other": _CAT_OTHERS,
}
_TYPES = {*_CAT_BY_TYPE, "dossier_index"}

# Giấy hồ sơ chỉ có MỘT bản: nằm ở nhiều tệp (tệp gộp + tệp lẻ, hoặc giấy đã cắt + tệp lẻ khi bật tách) thì chỉ đính một.
_SINGLE = ("business_form", "charter", "beneficial_owner_list", "social_commitment")

# Tên tài liệu (tên tệp nộp lên cổng, ≤45 ký tự) theo loại giấy.
_MAX_NAME = 45
_FALLBACK_NAME = "Giấy tờ kèm theo"
_NAME_BY_TYPE = {
    "business_form": "Giấy đề nghị đăng ký doanh nghiệp",
    "charter": "Điều lệ công ty",
    "beneficial_owner_list": "Danh sách chủ sở hữu hưởng lợi",
    "personal_legal": "Giấy tờ pháp lý của cá nhân",
    "organization_cert": "Giấy chứng nhận đăng ký doanh nghiệp",
    "establishment_decision": "Quyết định thành lập",
    "owner_authorization": "Văn bản ủy quyền của chủ sở hữu",
    "authorization": "Giấy ủy quyền",
    "social_commitment": "Cam kết của doanh nghiệp xã hội",
    "fee_receipt": "Biên lai thu lệ phí",
    "investment_cert": "Giấy chứng nhận đăng ký đầu tư",
    "household_cert": "Giấy chứng nhận đăng ký hộ kinh doanh",
}
# Mô tả dòng "Khác" chứa Danh sách chủ sở hữu hưởng lợi (theo ảnh ánh xạ).
_BENEFICIAL_NOTE = "Danh sách chủ sở hữu hưởng lợi của doanh nghiệp (Mẫu số 10, Phụ lục kèm theo Thông tư số 121/2026/TT-BTC)"


def _has(text: str, *needles: str) -> bool:
    return all(n in text for n in needles)


def _marker_types(ocr_text: str) -> list[str]:
    """Dấu hiệu CHẮC của từng giấy trên toàn văn OCR (không chỉ đầu tệp). Đòi cả tiêu đề lẫn nội dung đặc trưng vì trang
    danh mục / giấy đề nghị / giấy ủy quyền đều NHẮC tên các giấy khác."""
    text = _fold(ocr_text or "")
    found: list[str] = []
    if "danh muc ho so" in text:
        found.append("dossier_index")
    if "giay de nghi dang ky doanh nghiep" in text and ("tinh trang thanh lap" in text
                                                        or "ten cong ty viet bang tieng viet" in text):
        found.append("business_form")
    if "dieu le" in text and re.search(r"\bchuong i\b", text) and re.search(r"\bdieu 1\b", text):
        found.append("charter")
    if _has(text, "danh sach chu so huu huong loi") and "kiem soat doanh nghiep" in text:
        found.append("beneficial_owner_list")
    if (re.search(r"\bgiay uy quyen\b|\bvan ban uy quyen\b", text)
            and "ben duoc uy quyen" in text):
        found.append("authorization")
    if not found and re.search(r"\bcan cuoc\b|\bchung minh nhan dan\b|\bho chieu\b|\bpassport\b", text):
        found.append("personal_legal")
    return found


def _digest(text: str, limit: int = 4000) -> str:
    """Đầu tệp + các dòng tiêu đề IN HOA của toàn tệp: LLM thấy đủ các giấy trong tệp gộp nhiều chục trang."""
    raw = unicodedata.normalize("NFC", text or "")
    head = re.sub(r"\s+", " ", raw[:1500]).strip()
    titles: list[str] = []
    for line in raw.splitlines():
        line = line.strip()
        letters = [c for c in line if c.isalpha()]
        if len(letters) >= 6 and sum(c.isupper() for c in letters) / len(letters) > 0.8 and line not in titles:
            titles.append(line)
    out = head + (" || TIÊU ĐỀ TRONG TỆP: " + " | ".join(titles) if titles else "")
    return out if len(out) <= limit else out[:limit] + "..."


def _clip(text: str, limit: int = _MAX_NAME) -> str:
    text = text.strip(" -_,")
    if len(text) > limit:
        text = text[:limit + 1].rsplit(" ", 1)[0][:limit]
    return text.strip(" -_,")


def _clean_name(raw: str) -> str:
    text = re.sub(r"\.(pdf|jpe?g|png|docx?)\s*$", "", unicodedata.normalize("NFC", str(raw or "")), flags=re.I)
    return _clip(" ".join(re.sub(r"[^\w\s,\-]", " ", text).replace("_", " ").split()))


def _unique_document_name(base: str, used: set[str]) -> str:
    name = _clean_name(base) or _FALLBACK_NAME
    if _fold(name) not in used:
        used.add(_fold(name))
        return name
    n = 2
    while True:
        candidate = f"{_clip(name, _MAX_NAME - len(f' {n}'))} {n}"
        if _fold(candidate) not in used:
            used.add(_fold(candidate))
            return candidate
        n += 1


async def _classify_with_llm(documents: list[dict]) -> dict[int, dict]:
    if not documents:
        return {}
    docs = [{"index": item["index"], "text": _digest(item.get("text", ""))} for item in documents]
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": build_user_prompt(docs)},
    ]
    raw = await client.chat(messages, max_tokens=1000, enable_thinking=settings.agent_reasoning)
    parsed = client.extract_json_block(raw)
    parsed_docs = parsed.get("documents", []) or []

    def _coerce(item: dict) -> dict:
        kinds = item.get("types")
        if not isinstance(kinds, list):
            kinds = [item.get("type")]
        clean = list(dict.fromkeys(str(k or "").strip().lower() for k in kinds))
        return {"types": [k for k in clean if k in _TYPES] or ["other"],
                "documentName": str(item.get("documentName") or "").strip()}

    out: dict[int, dict] = {}
    if len(parsed_docs) == len(documents):
        for pos, item in enumerate(parsed_docs):
            if isinstance(item, dict):
                out[documents[pos]["index"]] = _coerce(item)
        return out
    valid = {d["index"] for d in documents}
    items = [(item.get("index"), item) for item in parsed_docs if isinstance(item, dict)]
    offset = 0 if any(i == 0 for i, _ in items) else 1
    for index, item in items:
        try:
            idx = int(index) - offset
        except (TypeError, ValueError):
            continue
        if idx in valid:
            out[idx] = _coerce(item)
    return out


def _file_types(llm: dict | None, ocr_text: str) -> list[str]:
    """Loại giấy của MỘT tệp: LLM là chính; dấu hiệu chắc trên toàn văn bù giấy LLM bỏ sót trong tệp gộp (LLM chỉ đọc
    bản tóm tắt). LLM lỗi / không trả → chỉ dấu hiệu."""
    markers = _marker_types(ocr_text)
    kinds = list((llm or {}).get("types") or [])
    if not kinds or kinds == ["other"]:
        kinds = markers or kinds or ["other"]
    elif len(set(markers) - {"dossier_index"}) >= 2:
        # Tệp gộp: thêm giấy đơn bản có dấu hiệu chắc mà LLM sót.
        kinds += [k for k in markers if k in _SINGLE and k not in kinds]
    return list(dict.fromkeys(kinds))


def _build_item(file: dict, idx: int, kind: str, document_name: str) -> dict:
    category = _CAT_BY_TYPE[kind]
    item = {
        "fileIndex": idx,
        "fileName": str(file.get("name") or f"file-{idx + 1}"),
        "documentName": document_name,
        "componentName": _LABEL_BY_CAT[category],
        "detectedType": _LABEL_BY_CAT[category],
        "category": category,
        "target": "new",
        "needsAddComponent": False,
        # Extension tải tệp theo TỪNG DÒNG đính kèm (một tệp gộp lên nhiều dòng; tệp trùng không có dòng thì không tải).
        "rowPlan": True,
    }
    if kind == "beneficial_owner_list":
        item["description"] = _BENEFICIAL_NOTE
    return item


async def plan(
    files: list[FileItem],
    options: dict | None = None,
    session: dict | None = None,
) -> dict:
    _ = options or {}
    errors: list[str] = []
    raw_files = [{"name": f.name, "type": f.type, "dataUrl": f.dataUrl} for f in files]
    ocr_files = [f for f in raw_files if f.get("type") in _OCR_TYPES]

    from app.services import ocr

    t0 = time.monotonic()
    ocr_results = await ocr.ocr_per_file(ocr_files) if ocr_files else []
    ocr_ms = int((time.monotonic() - t0) * 1000)
    for result in ocr_results:
        if result.get("error"):
            errors.append(f"OCR {result.get('name')}: {result['error']}")

    ocr_by_name = {r.get("name"): r for r in ocr_results}
    texts = [str(ocr_by_name.get(file.get("name"), {}).get("text") or "") for file in raw_files]
    llm_docs = [{"index": idx, "text": text} for idx, text in enumerate(texts)]

    t1 = time.monotonic()
    llm_types: dict[int, dict] = {}
    if any(doc["text"].strip() for doc in llm_docs):
        try:
            llm_types = await _classify_with_llm(llm_docs)
        except Exception as e:  # noqa: BLE001
            errors.append(f"attachment_agent: {e}")
    llm_ms = int((time.monotonic() - t1) * 1000)

    kinds_by_file = [_file_types(llm_types.get(idx), texts[idx]) for idx in range(len(raw_files))]
    rows_by_file = [[k for k in kinds if k != "dossier_index"] for kinds in kinds_by_file]

    # Giấy đơn bản xuất hiện ở nhiều tệp: giữ ở tệp GỘP (nhiều giấy) — đúng ảnh ánh xạ —, không có thì tệp đầu tiên.
    keep_at: dict[str, int] = {}
    for kind in _SINGLE:
        holders = [i for i, rows in enumerate(rows_by_file) if kind in rows]
        if holders:
            keep_at[kind] = max(holders, key=lambda i: (len(rows_by_file[i]) > 1, -i))

    attachments: list[dict] = []
    classified: list[dict] = []
    skipped: list[str] = []
    used_names: set[str] = set()
    for idx, file in enumerate(raw_files):
        rows = [k for k in rows_by_file[idx] if k not in keep_at or keep_at[k] == idx]
        title = _clean_name((llm_types.get(idx) or {}).get("documentName"))
        if not rows:
            # Chỉ có trang danh mục, hoặc mọi giấy trong tệp đã đính ở tệp gộp → không tải tệp này.
            skipped.append(str(file.get("name") or ""))
            classified.append({"fileName": file.get("name"), "types": kinds_by_file[idx], "rows": []})
            continue
        stem = _clean_name(Path(str(file.get("name") or "")).stem)
        for kind in rows:
            # Tệp gộp: mỗi dòng mang tên giấy của dòng đó. Tệp một giấy: tiêu đề LLM đọc → tên loại → tên tệp.
            base = (_NAME_BY_TYPE.get(kind) if len(rows_by_file[idx]) > 1
                    else title or _NAME_BY_TYPE.get(kind) or stem)
            attachments.append(_build_item(file, idx, kind, _unique_document_name(base or _FALLBACK_NAME, used_names)))
        classified.append({"fileName": file.get("name"), "types": kinds_by_file[idx],
                           "rows": [_CAT_BY_TYPE[k] for k in rows]})

    return {
        "attachments": attachments,
        "extracted": {
            "documents": [f["name"] for f in raw_files],
            "ocrDocuments": [r.get("name") for r in ocr_results if r.get("text")],
            "llmDocuments": [f["name"] for f in raw_files],
            "sessionId": (session or {}).get("request_id"),
            "classified": classified,
            "skipped": skipped,
        },
        "stats": {
            "ocr_latency_ms": ocr_ms,
            "llm_latency_ms": llm_ms,
            "total_latency_ms": ocr_ms + llm_ms,
        },
        "errors": errors,
    }
