"""Đính kèm KHÔNG TÁCH cho 1.014203 (thẩm định / đánh giá định kỳ / kiểm soát thay đổi GDP-GPP) — cài đặt tách tắt.

Bảng thành phần hồ sơ (cổng Bộ Y tế, engine FE `attp-row`, loại bản "1 Bản chính") có 8 dòng, mỗi trường hợp dùng một
nhóm dòng (bảng mapping 02/12/2026):
  A  [1] Tài liệu về cơ sở vật chất, chuyên môn kỹ thuật, nhân sự  ← ho_so_tong_the (Mẫu 05/GDP)
     [2] Tài liệu pháp lý về việc thành lập cơ sở                  ← tai_lieu_phap_ly (QĐ thành lập / tổ chức lại)
     [3] Văn bản đề nghị cấp GCN GDP                               ← van_ban_de_nghi
  B  [4] Văn bản đề nghị cấp GCN GDP hoặc GPP                      ← van_ban_de_nghi
     [5] Tài liệu kỹ thuật cập nhật về điều kiện cơ sở vật chất…    ← ho_so_tong_the
     [6] Báo cáo hoạt động 03 năm, duy trì GDP/GPP                  ← bao_cao_03_nam
  C  [7] Báo cáo thay đổi                                          ← bao_cao_thay_doi (Mẫu 06/GDP)
     [8] Tài liệu kỹ thuật tương ứng với sự thay đổi                ← tai_lieu_ky_thuat_thay_doi + ho_so_tong_the
Trường hợp chốt theo giấy có trong hồ sơ (C nếu có giấy thay đổi, B nếu có báo cáo 03 năm, A nếu có tài liệu pháp lý),
không rõ thì theo LLM / chữ OCR ("Trường hợp …" trên Danh mục hồ sơ), cuối cùng là B.

OCR từng tệp → MỘT lượt LLM liệt kê mọi loại giấy trong từng tệp + trường hợp. MỖI TỆP đính NGUYÊN vào MỌI dòng có giấy
của nó ("đính kèm chung, giữ nguyên 1 tệp" như ảnh mapping: bộ C 13 trang vào cả dòng 7 và 8). Danh mục hồ sơ, CCCD, giấy
chưa rõ loại không có dòng riêng: đi cùng tệp; tệp CHỈ có các giấy đó thì đính vào dòng chính của trường hợp (văn bản đề
nghị A/B, Báo cáo thay đổi C). Tệp chưa rõ loại mang tên theo tiêu đề LLM đọc trên giấy. LLM lỗi → rule theo tiêu đề
từng trang. Không bao giờ bỏ tệp.

Chế độ tách (dinh_kem_tach) chạy CHÍNH planner này trên từng giấy đã cắt theo trang.
"""

import re
import time
import unicodedata
from pathlib import PurePath
from typing import Any

from app.config import settings
from app.pipelines._shared import fold as _fold
from app.pipelines._shared.documents import join_ocr_documents, representative_excerpt, split_ocr_pages
from app.process.schemas import FileItem
from app.services import ocr
from app.services.llm import client

from .prompt import SYSTEM_PROMPT, build_user_prompt

_OCR_TYPES = {"image/jpeg", "image/png", "image/jpg", "application/pdf"}
_LLM_TEXT_MAX_CHARS = 8000
_LOAI_BAN = "Bản chính"
# Cổng BYT cắt / từ chối tên tệp từ 50 ký tự (tính cả đuôi ".pdf").
_TITLE_MAX = 45

DANH_MUC = "danh_muc_ho_so"
VAN_BAN = "van_ban_de_nghi"
PHAP_LY = "tai_lieu_phap_ly"
HO_SO_TONG_THE = "ho_so_tong_the"
BAO_CAO_3_NAM = "bao_cao_03_nam"
BAO_CAO_THAY_DOI = "bao_cao_thay_doi"
TL_THAY_DOI = "tai_lieu_ky_thuat_thay_doi"
CCCD = "cccd"
OTHER = "other"
_ALLOWED = (DANH_MUC, VAN_BAN, PHAP_LY, HO_SO_TONG_THE, BAO_CAO_3_NAM, BAO_CAO_THAY_DOI, TL_THAY_DOI, CCCD, OTHER)

# componentName = đoạn chữ ĐẶC TRƯNG DUY NHẤT của dòng (FE khớp substring đã bỏ dấu, giữ dấu ngoặc); componentIndex =
# STT dòng làm gợi ý. Dòng 3 và 4 cùng mở đầu "Văn bản đề nghị cấp Giấy chứng nhận GDP" → dòng 3 phải kèm "(trường hợp".
ROWS: dict[int, dict[str, Any]] = {
    1: {"componentName": "Tài liệu về cơ sở vật chất, tài liệu chuyên môn kỹ thuật và nhân sự",
        "documentName": "Hồ sơ tổng thể Mẫu 05-GDP"},
    2: {"componentName": "Tài liệu pháp lý về việc thành lập cơ sở",
        "documentName": "Tài liệu pháp lý về việc thành lập cơ sở"},
    3: {"componentName": "Văn bản đề nghị cấp Giấy chứng nhận GDP (trường hợp có đề nghị)",
        "documentName": "Văn bản đề nghị cấp Giấy chứng nhận GDP"},
    4: {"componentName": "Văn bản đề nghị cấp Giấy chứng nhận GDP hoặc GPP",
        "documentName": "Văn bản đề nghị cấp Giấy chứng nhận GDP, GPP"},
    5: {"componentName": "Tài liệu kỹ thuật cập nhật về điều kiện cơ sở vật chất",
        "documentName": "Tài liệu kỹ thuật cập nhật Hồ sơ tổng thể"},
    6: {"componentName": "Báo cáo về hoạt động kinh doanh, phân phối thuốc",
        "documentName": "Báo cáo hoạt động 03 năm và duy trì GDP, GPP"},
    7: {"componentName": "Báo cáo thay đổi",
        "documentName": "Báo cáo thay đổi Mẫu 06-GDP"},
    8: {"componentName": "Tài liệu kỹ thuật tương ứng với sự thay đổi",
        "documentName": "Tài liệu kỹ thuật tương ứng với sự thay đổi"},
}

# Dòng của từng loại giấy theo trường hợp. Loại vắng trong một trường hợp → đi dòng chính (MAIN_ROW) kèm cảnh báo.
_ROW_BY_CASE: dict[str, dict[str, int]] = {
    "A": {HO_SO_TONG_THE: 1, PHAP_LY: 2, VAN_BAN: 3},
    "B": {VAN_BAN: 4, HO_SO_TONG_THE: 5, BAO_CAO_3_NAM: 6},
    "C": {BAO_CAO_THAY_DOI: 7, TL_THAY_DOI: 8, HO_SO_TONG_THE: 8},
}
MAIN_ROW = {"A": 3, "B": 4, "C": 7}
_ROW_PRIMARY = {1: HO_SO_TONG_THE, 2: PHAP_LY, 3: VAN_BAN, 4: VAN_BAN, 5: HO_SO_TONG_THE, 6: BAO_CAO_3_NAM,
                7: BAO_CAO_THAY_DOI, 8: TL_THAY_DOI}
# Giấy không có dòng riêng ở mọi trường hợp — đi cùng tệp, không cần cảnh báo với danh mục hồ sơ.
_COMPANIONS = {DANH_MUC, CCCD, OTHER}
_DOC_LABEL = {
    DANH_MUC: "Danh mục hồ sơ", VAN_BAN: "Văn bản đề nghị", PHAP_LY: "Tài liệu pháp lý thành lập cơ sở",
    HO_SO_TONG_THE: "Hồ sơ tổng thể", BAO_CAO_3_NAM: "Báo cáo hoạt động 03 năm", BAO_CAO_THAY_DOI: "Báo cáo thay đổi",
    TL_THAY_DOI: "Tài liệu kỹ thuật tương ứng với sự thay đổi", CCCD: "CCCD", OTHER: "Giấy chưa rõ loại",
}
_ID_MARKERS = ("can cuoc cong dan", "chung minh nhan dan", "the can cuoc", "identity card", "citizen identity")


def normalize_type(value: Any) -> str:
    t = re.sub(r"[\s-]+", "_", _fold(str(value or "")))
    if t in _ALLOWED:
        return t
    if "danh_muc" in t:
        return DANH_MUC
    if "ky_thuat" in t and "thay_doi" in t:
        return TL_THAY_DOI
    if "thay_doi" in t:
        return BAO_CAO_THAY_DOI
    if "03_nam" in t or "3_nam" in t or "duy_tri" in t:
        return BAO_CAO_3_NAM
    if "tong_the" in t or "05" in t or "co_so_vat_chat" in t or "ky_thuat" in t:
        return HO_SO_TONG_THE
    if "phap_ly" in t or "quyet_dinh" in t or "thanh_lap" in t:
        return PHAP_LY
    if "de_nghi" in t or "cong_van" in t:
        return VAN_BAN
    if "cccd" in t or "can_cuoc" in t or "cmnd" in t:
        return CCCD
    return OTHER


def doc_types(raw: Any) -> list[str]:
    """docTypes LLM trả (chuỗi hoặc danh sách) → danh sách loại hợp lệ, không trùng, giữ thứ tự."""
    out: list[str] = []
    for value in raw if isinstance(raw, list) else [raw]:
        doc_type = normalize_type(value)
        if doc_type not in out:
            out.append(doc_type)
    return out


def _upper_plain(text: str) -> str:
    """Bỏ dấu nhưng GIỮ hoa/thường — tiêu đề giấy in HOA, còn chữ nhắc tên giấy trong giấy khác thì viết thường."""
    value = str(text or "").replace("Đ", "D").replace("đ", "d")
    value = "".join(ch for ch in unicodedata.normalize("NFD", value) if unicodedata.category(ch) != "Mn")
    return re.sub(r"\s+", " ", value)


def page_type(text: str) -> str:
    """Loại giấy theo TIÊU ĐỀ đầu trang (rule dự phòng); trang nối tiếp không có tiêu đề → ""."""
    head = str(text or "")[:700]
    up = _upper_plain(head)
    low = _fold(head)
    if "DANH MUC HO SO" in up:
        return DANH_MUC
    if "TAI LIEU KY THUAT TUONG UNG" in up:
        return TL_THAY_DOI
    # Chỉ tiêu đề IN HOA: trang nối tiếp của Báo cáo thay đổi nhắc "Hồ sơ tổng thể … (Mẫu số 05/GDP)" ngay đầu trang.
    if "BAO CAO THAY DOI" in up:
        return BAO_CAO_THAY_DOI
    if "HO SO TONG THE" in up:
        return HO_SO_TONG_THE
    if "QUYET DINH" in up and ("thanh lap" in low or "to chuc lai" in low or "chuc nang" in low):
        return PHAP_LY
    if "BAO CAO" in up and ("03 nam" in low or "3 nam" in low or "duy tri dap ung" in low):
        return BAO_CAO_3_NAM
    if "v/v de nghi" in low or ("kinh gui" in low and "de nghi" in low and "giay chung nhan" in low):
        return VAN_BAN
    if any(marker in low for marker in _ID_MARKERS):
        return CCCD
    return ""


def rule_types(text: str) -> list[str]:
    out: list[str] = []
    for page in split_ocr_pages(text):
        doc_type = page_type(page)
        if doc_type and doc_type not in out:
            out.append(doc_type)
    return out


def case_from_text(text: str) -> str | None:
    low = _fold(text)
    for case in ("c", "b", "a"):
        if re.search(rf"truong hop {case}\b", low):
            return case.upper()
    if "bao cao thay doi ve thuc hanh tot" in low:
        return "C"
    if "danh gia dinh ky" in low or "trong 03 nam gan nhat" in low:
        return "B"
    if "khong vi muc dich thuong mai" in low:
        return "A"
    return None


def decide_case(types_by_file: dict[int, list[str]], llm_case: str | None, full_text: str) -> str:
    found = {t for types in types_by_file.values() for t in types}
    if found & {BAO_CAO_THAY_DOI, TL_THAY_DOI}:
        return "C"
    if BAO_CAO_3_NAM in found:
        return "B"
    if PHAP_LY in found:
        return "A"
    return llm_case or case_from_text(full_text) or "B"


def _llm_case(value: Any) -> str | None:
    m = re.fullmatch(r"\s*([ABC])\s*", str(value or "").upper())
    return m.group(1) if m else None


def _with_suffix(base: str, n: int, limit: int = 45) -> str:
    """Tên trùng trong dòng thêm " n"; cả tên (kể cả hậu tố) ≤ limit — cắt phần gốc ở ranh giới từ."""
    suffix = f" {n}"
    room = limit - len(suffix)
    if len(base) > room:
        base = base[:room + 1].rsplit(" ", 1)[0] if " " in base[:room + 1] else base[:room]
    return f"{base.rstrip(' ,')}{suffix}"


def _clip_title(value: Any) -> str:
    text = " ".join(re.sub(r"[()\[\]{}.]", " ", str(value or "")).split()).strip(" -,;:")
    if len(text) > _TITLE_MAX:
        text = text[:_TITLE_MAX + 1].rsplit(" ", 1)[0][:_TITLE_MAX]
    return text


def _other_name(file_name: str, title: Any = "") -> str:
    """Tên tệp chưa rõ loại: tiêu đề LLM đọc trên giấy; không có thì tên tệp bỏ đuôi (đã làm sạch)."""
    title = re.sub(r"\.(pdf|jpe?g|png|heic|docx?)\s*$", "", str(title or ""), flags=re.IGNORECASE)
    return _clip_title(title) or _clip_title(PurePath(file_name).stem) or "Giấy tờ kèm theo"


async def _classify_with_llm(
    documents: list[dict[str, Any]], titles: dict[int, str] | None = None,
) -> tuple[dict[int, list[str]], str | None]:
    """``titles`` nhận tiêu đề LLM đọc trên giấy của tệp chưa rõ loại."""
    if not documents:
        return {}, None
    raw = await client.chat(
        [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": build_user_prompt(documents)},
        ],
        max_tokens=max(600, min(2000, len(documents) * 120)),
        enable_thinking=settings.agent_reasoning,
    )
    parsed = client.extract_json_block(raw)
    result: dict[int, list[str]] = {}
    for item in parsed.get("documents", []) or []:
        try:
            index = int(item.get("index"))
            result[index] = doc_types(item.get("docTypes", item.get("docType", item.get("type"))))
        except (TypeError, ValueError, AttributeError):
            continue
        if titles is not None and str(item.get("tenGiay") or "").strip():
            titles[index] = str(item["tenGiay"])
    return result, _llm_case(parsed.get("truongHop") or parsed.get("case"))


def build_items(
    raw_files: list[dict],
    types_by_file: dict[int, list[str]],
    case: str,
    titles: dict[int, str] | None = None,
) -> tuple[list[dict], list[dict], list[str]]:
    """(attachments, classified, warnings) — thuần tất định. Mỗi tệp vào mọi dòng có giấy của nó, mỗi dòng một lần.
    ``titles``: tiêu đề LLM đọc trên giấy, đặt tên cho tệp chưa rõ loại."""
    titles = titles or {}
    rows_of_case = _ROW_BY_CASE[case]
    main = MAIN_ROW[case]
    attachments: list[dict] = []
    classified: list[dict] = []
    warnings: list[str] = []
    names_by_row: dict[int, set[str]] = {}
    for index, file in enumerate(raw_files):
        file_name = str(file.get("name") or f"file-{index + 1}")
        types = types_by_file.get(index) or [OTHER]
        rows: list[int] = []
        misplaced: list[str] = []
        for doc_type in types:
            row = rows_of_case.get(doc_type)
            if row:
                if row not in rows:
                    rows.append(row)
            elif doc_type not in _COMPANIONS:
                misplaced.append(doc_type)
        if not rows:
            rows = [main]
            unknown = [t for t in types if t in (CCCD, OTHER)] + misplaced
            if unknown:
                warnings.append(
                    f"'{file_name}' ({', '.join(_DOC_LABEL[t] for t in unknown)}) không có dòng riêng ở trường hợp {case} "
                    f"— đã đính vào dòng {main} ({ROWS[main]['componentName']}); cán bộ kiểm tra lại."
                )
        elif misplaced:
            warnings.append(
                f"'{file_name}' có {', '.join(_DOC_LABEL[t] for t in misplaced)} — không có dòng riêng ở trường hợp "
                f"{case}, đi cùng tệp ở dòng {', '.join(map(str, rows))}."
            )
        # Tệp gộp nhiều giấy giữ TÊN GỐC ở mọi dòng (cán bộ nhận ra cùng một bộ); tệp một giấy mang tên dòng.
        many_docs = len([t for t in types if t not in (CCCD, OTHER)]) > 1
        for row in rows:
            own = next((t for t in types if rows_of_case.get(t) == row), None)
            if many_docs:
                base = file_name
            elif not own and types[0] == OTHER:
                base = _other_name(file_name, titles.get(index))
            else:
                # Giấy chính của dòng mang tên dòng; giấy đi chung dòng (Hồ sơ tổng thể ở dòng 8) mang tên loại giấy.
                base = ROWS[row]["documentName"] if own == _ROW_PRIMARY[row] else _DOC_LABEL[own or types[0]]
            name, n = base, 2
            used = names_by_row.setdefault(row, set())
            while _fold(name) in used:
                name, n = _with_suffix(base, n, _TITLE_MAX), n + 1
            used.add(_fold(name))
            attachments.append({
                "fileIndex": index,
                "fileName": file_name,
                "documentName": name,
                "componentName": ROWS[row]["componentName"],
                "componentIndex": row,
                "loaiBan": _LOAI_BAN,
                "target": "attp-row",
                "needsAddComponent": False,
                "detectedType": own or types[0],
            })
        classified.append({"fileIndex": index, "fileName": file_name, "docTypes": types, "rows": rows})

    missing = sorted(set(rows_of_case.values()) - {item["componentIndex"] for item in attachments})
    if missing:
        warnings.append(
            f"Trường hợp {case}: chưa thấy giấy cho dòng {', '.join(map(str, missing))} — vui lòng kiểm tra và đính tay "
            "nếu cần."
        )
    return attachments, classified, warnings


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    _ = options or {}
    errors: list[str] = []
    raw_files = [{"name": f.name, "type": f.type, "dataUrl": f.dataUrl} for f in files]
    ocr_pairs = [(i, f) for i, f in enumerate(raw_files) if f.get("type") in _OCR_TYPES]

    t0 = time.monotonic()
    ocr_results = await ocr.ocr_per_file([f for _, f in ocr_pairs]) if ocr_pairs else []
    ocr_ms = int((time.monotonic() - t0) * 1000)
    ocr_by_index = {ri: res for (ri, _), res in zip(ocr_pairs, ocr_results)}
    for ri, res in ocr_by_index.items():
        if res.get("error"):
            errors.append(f"OCR fileIndex={ri} {raw_files[ri].get('name')}: {res['error']}")

    text_by_file = {i: str((ocr_by_index.get(i) or {}).get("text") or "") for i in range(len(raw_files))}
    llm_docs = [
        {"index": i, "text": representative_excerpt(text, _LLM_TEXT_MAX_CHARS)}
        for i, text in text_by_file.items() if text.strip()
    ]

    t1 = time.monotonic()
    llm_types: dict[int, list[str]] = {}
    llm_case: str | None = None
    llm_titles: dict[int, str] = {}
    if llm_docs:
        try:
            llm_types, llm_case = await _classify_with_llm(llm_docs, llm_titles)
        except Exception as e:  # noqa: BLE001 — LLM lỗi → rule theo tiêu đề trang, không bỏ tệp
            errors.append(f"attachment_agent: {e}")
    llm_ms = int((time.monotonic() - t1) * 1000)

    types_by_file: dict[int, list[str]] = {}
    source: dict[int, str] = {}
    for index in range(len(raw_files)):
        llm = [t for t in llm_types.get(index) or [] if t != OTHER]
        # LLM-first: rule theo tiêu đề trang chỉ dự phòng khi LLM không trả kết quả cho tệp; other LLM đã trả thì giữ.
        rule = [] if index in llm_types else rule_types(text_by_file[index])
        types_by_file[index] = llm or rule or [OTHER]
        source[index] = "llm" if llm else ("rule" if rule else "unknown")

    case = decide_case(types_by_file, llm_case, "\n".join(text_by_file.values()))
    attachments, classified, warnings = build_items(raw_files, types_by_file, case, llm_titles)
    for entry in classified:
        entry["source"] = source[entry["fileIndex"]]
    errors.extend(warnings)

    indexed_ocr = [
        {**res, "name": f"fileIndex={i} · {raw_files[i].get('name')}"} for i, res in sorted(ocr_by_index.items())
    ]
    return {
        "attachments": attachments,
        "extracted": {
            "documents": [f["name"] for f in raw_files],
            "ocrDocuments": [raw_files[i]["name"] for i, r in ocr_by_index.items() if r.get("text")],
            "llmDocuments": [raw_files[d["index"]]["name"] for d in llm_docs],
            "sessionId": (session or {}).get("request_id"),
            "attachmentMode": "whole_files",
            "truongHop": case,
            "classified": classified,
            "rows": [{"componentIndex": k, **v} for k, v in ROWS.items()],
        },
        "ocr_text": join_ocr_documents(indexed_ocr),
        "llm_output": {"truongHop": llm_case,
                       "documents": [{"index": i, "docTypes": t} for i, t in sorted(llm_types.items())]},
        "stats": {"ocr_latency_ms": ocr_ms, "llm_latency_ms": llm_ms, "total_latency_ms": ocr_ms + llm_ms},
        "errors": errors,
    }
