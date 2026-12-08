"""Đính kèm thay đổi, cải chính hộ tịch có yếu tố nước ngoài (2.000748, cổng Bộ Tư pháp) — chế độ KHÔNG tách giấy tờ.

Bước "Thành phần hồ sơ" (ảnh ánh xạ đính kèm của BA): STT 1 "Mẫu hộ tịch điện tử tương tác" cổng tự sinh Tờ khai.pdf từ
eForm (giữ nguyên, không đính); STT 2 "Giấy tờ làm căn cứ thay đổi, cải chính, bổ sung thông tin hộ tịch" — một dòng
nhận nhiều tệp; STT 3 "Văn bản ủy quyền". Không dùng "Thêm thành phần hồ sơ".
- Văn bản ủy quyền → dòng 3; mọi giấy khác (trích lục, tờ khai nhận cha mẹ con, CCCD, giấy tờ nước ngoài…) → dòng 2,
  đính nguyên tệp. Hai mặt CCCD của cùng người ở hai tệp ghép một tệp như khai tử có yếu tố nước ngoài.
- Tờ khai thay đổi, cải chính bản giấy KHÔNG đính (trùng mẫu dòng 1; cần bản có chữ ký thì cán bộ tự thay ở dòng 1).
- Tệp gộp cả bộ hồ sơ (tờ khai + các giấy đã tải riêng) chỉ để lưu, không đính: mọi trang của nó là trang tờ khai hoặc
  trùng một trang ở tệp KHÁC ít trang hơn.
- Câu trích yếu cho ô "Ghi chú (Trích yếu nội dung hồ sơ)" LLM viết từ tờ khai → gợi ý trong `errors`.
LLM lỗi / OCR hụt → mọi tệp về dòng 2 (tờ khai và tệp gộp vẫn nhận theo chữ OCR), không tệp nào bị bỏ ngoài hai loại đó.
"""

import asyncio
import re
import time

from app.config import settings
from app.pipelines._shared.compact_agent.runner import _extract_docx_text, _is_docx
from app.pipelines._shared.identity_merge import ho_ten_co_dau, mat_the, so_dinh_danh_the
from app.pipelines._shared.naming import fold
from app.pipelines._shared.ten_tai_lieu_tu_phap import ten_khong_trung, ten_tai_lieu, ten_tu_tep
from app.pipelines.cai_chinh_dvc_moi.attach.dinh_kem_khong_tach.planner import shrink_merged, shrink_oversized
from app.pipelines.khai_sinh_dvc_moi.attach.dinh_kem_khong_tach.planner import (
    _max_tokens,
    _merge_groups,
    both_sides,
    pair_card_sides,
)
from app.pipelines.khai_sinh_dvc_moi.attach.dinh_kem_tach.planner import _pages
from app.process.schemas import FileItem
from app.services.llm import client

from .prompt import SYSTEM_PROMPT, build_user_prompt

_OCR_TYPES = {"image/jpeg", "image/png", "image/jpg", "application/pdf"}

TO_KHAI = "to_khai"
UY_QUYEN = "uy_quyen"
CAN_CU = "can_cu"
# Loại giấy → dòng có sẵn: số thứ tự mặc định + tên dòng (extension tìm dòng chứa đoạn này).
ROWS = {
    CAN_CU: {"componentIndex": 2,
             "componentName": "Giấy tờ làm căn cứ thay đổi, cải chính, bổ sung thông tin hộ tịch"},
    UY_QUYEN: {"componentIndex": 3, "componentName": "Văn bản ủy quyền"},
}
# Nhận dòng trên trang theo chữ đã bỏ dấu; dòng ủy quyền nhắc "thay đổi, cải chính" nên xét trước.
_ROW_MARKERS = (
    (UY_QUYEN, ("uy quyen",)),
    (CAN_CU, ("can cu",)),
)
TEN_TEP_GOP = "Giấy tờ làm căn cứ kèm tờ khai"

# Tiêu đề tờ khai thay đổi, cải chính (đã bỏ dấu); chỉ xét đầu trang để chữ "tờ khai ..." nhắc trong thân giấy khác
# không bị tính.
_TIEU_DE_TO_KHAI = re.compile(r"to\s*khai\W+(?:dang\s*ky\W+)?(?:viec\W+)?thay\s*doi\W+cai\s*chinh")
_DAU_TRANG = 1000
# Trang 2 của tờ khai: phần ý kiến người được thay đổi / cha mẹ in sẵn ở cuối mẫu.
_DUOI_TO_KHAI = re.compile(r"y\s*kien\s*cua\s*(?:nguoi\s*duoc\s*thay\s*doi|cha\s*va\s*me)")
# Hai trang coi là MỘT khi trùng ≥ ngưỡng cụm 3 từ (cùng giấy scan / xuất lại). Hai thẻ CCCD khác người chung khuôn in
# vẫn khác họ tên, số, địa chỉ, MRZ nên thấp hơn nhiều.
_NGUONG_TRUNG = 0.85
_CHU_TOI_THIEU = 40  # ít chữ cái hơn → trang trắng / chỉ ký tự rác


def _fold(value) -> str:
    return fold(str(value or ""))


def trang_to_khai(pages: list[str]) -> list[bool]:
    """Từng trang có phải trang tờ khai thay đổi, cải chính không (trang đầu theo tiêu đề, trang sau theo phần ý kiến)."""
    flags: list[bool] = []
    for index, page in enumerate(pages):
        folded = _fold(page)
        is_to_khai = bool(_TIEU_DE_TO_KHAI.search(folded[:_DAU_TRANG]))
        if not is_to_khai and index and flags[index - 1]:
            is_to_khai = bool(_DUOI_TO_KHAI.search(folded)) and not re.search(r"\bto\s*khai\b", folded[:_DAU_TRANG])
        flags.append(is_to_khai)
    return flags


def _cum_tu(page: str) -> set[str]:
    words = re.sub(r"[^a-z0-9]+", " ", _fold(page)).split()
    return {" ".join(words[i:i + 3]) for i in range(max(0, len(words) - 2))}


def _trang_trang(page: str) -> bool:
    return sum(ch.isalpha() for ch in str(page or "")) < _CHU_TOI_THIEU


def trang_lap(pages_by_file: dict[int, list[str]]) -> set[tuple[int, int]]:
    """(tệp, trang 0-based) trùng một trang của tệp KHÁC ít trang hơn: tệp gộp cả bộ scan lại giấy đã tải riêng."""
    grams = {f: [_cum_tu(p) for p in pages] for f, pages in pages_by_file.items()}
    out: set[tuple[int, int]] = set()
    for f, own in grams.items():
        others = [g for h, pages in grams.items() if h != f and len(pages) < len(own) for g in pages if g]
        for p, gram in enumerate(own):
            if gram and any(len(gram & other) / len(gram | other) >= _NGUONG_TRUNG for other in others):
                out.add((f, p))
    return out


def tep_bo_qua(pages_by_file: dict[int, list[str]], answers: dict[int, dict] | None = None) -> dict[int, str]:
    """{tệp: lý do} tệp không đính: "to_khai" (chỉ có tờ khai thay đổi, cải chính, có thể kèm trang trắng) hoặc "trung"
    (tệp nhiều trang mà mọi trang là tờ khai / trang trắng / trùng một trang ở tệp khác ít trang hơn)."""
    answers = answers or {}
    lap = trang_lap(pages_by_file)
    out: dict[int, str] = {}
    for f, pages in pages_by_file.items():
        if not pages:
            continue
        flags = trang_to_khai(pages)
        content = [p for p in range(len(pages)) if not _trang_trang(pages[p])]
        answer = answers.get(f) or {}
        # OCR đọc lệch tiêu đề → tin LLM, nhưng chỉ khi nó nói rõ tệp một giấy và tệp ngắn như một tờ khai.
        llm_to_khai = (str(answer.get("docType") or "").strip() == TO_KHAI and answer.get("coGiayKhac") is False
                       and len(content) <= 2 and "cai chinh" in _fold(" ".join(pages)))
        if (content and all(flags[p] for p in content)) or llm_to_khai:
            out[f] = TO_KHAI
        elif len(pages) > 1 and content and all(flags[p] or (f, p) in lap for p in content):
            out[f] = "trung"
    return out


def canh_bao_bo_qua(file_name: str, reason: str) -> str:
    if reason == TO_KHAI:
        return (f'Không đính "{file_name}": tờ khai bản giấy trùng mẫu hộ tịch điện tử cổng tự sinh ở dòng 1 '
                "(Tờ khai.pdf). Cần bản có chữ ký thì bấm thay thế ở dòng 1.")
    return f'Không đính "{file_name}": mọi trang đã có ở các tệp tải riêng (tệp gộp cả bộ hồ sơ chỉ để lưu).'


def canh_bao_trich_yeu(trich_yeu) -> str:
    text = re.sub(r"\s+", " ", str(trich_yeu or "")).strip()
    return f"Ghi chú (Trích yếu nội dung hồ sơ) đề xuất: {text}" if text else ""


def live_rows(options: dict | None) -> dict[str, dict]:
    """{loại giấy: {componentIndex, componentName}} theo bảng thật trên trang; dòng không thấy giữ mặc định."""
    rows = {key: dict(row) for key, row in ROWS.items()}
    found: set[str] = set()
    components = ((options or {}).get("attachmentContext") or {}).get("components") or []
    for component in components:
        if not isinstance(component, dict):
            continue
        try:
            index = int(component.get("index"))
        except (TypeError, ValueError):
            continue
        name = str(component.get("componentName") or "").strip()
        folded = _fold(name).lstrip("- ")
        # Dòng mẫu hộ tịch điện tử / tờ khai do cổng tự sinh → không phải đích đính kèm.
        if index <= 0 or not folded or folded.startswith(("to khai", "mau ho tich")):
            continue
        doc_type = next((key for key, markers in _ROW_MARKERS if any(m in folded for m in markers)), "")
        if doc_type and doc_type not in found:
            found.add(doc_type)
            rows[doc_type] = {"componentIndex": index, "componentName": name}
    return rows


def plan_item(file_index: int, file_name: str, document_name: str, doc_type: str,
              rows: dict[str, dict] | None = None) -> dict:
    """Mục đính kèm vào dòng có sẵn: ủy quyền → dòng ủy quyền, còn lại → dòng giấy tờ làm căn cứ."""
    kind = UY_QUYEN if doc_type == UY_QUYEN else CAN_CU
    row = (rows or ROWS)[kind]
    return {
        "fileIndex": file_index,
        "fileName": file_name,
        "documentName": document_name,
        "detectedType": kind,
        "target": "existing",
        "componentIndex": row["componentIndex"],
        "componentName": row["componentName"],
        "needsAddComponent": False,
    }


def thieu_can_cu(attachments: list[dict]) -> str:
    if any(item.get("detectedType") == CAN_CU for item in attachments):
        return ""
    return f'Chưa có "{ROWS[CAN_CU]["componentName"]}" (dòng 2) — mời bổ sung.'


async def _classify_all(texts: dict[int, str]) -> tuple[dict[int, dict], str]:
    """MỘT lượt LLM cho cả hồ sơ; tệp trùng nội dung chỉ gửi một bản rồi dùng chung kết quả."""
    first_of: dict[str, int] = {}
    for i, t in texts.items():
        first_of.setdefault(t, i)
    sent = {i: t for t, i in first_of.items()}
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": build_user_prompt([{"index": i, "text": t[:12000]} for i, t in sent.items()])},
    ]
    raw = await client.chat(messages, max_tokens=_max_tokens(sent) + 400, enable_thinking=settings.agent_reasoning)
    data = client.extract_json_block(raw)
    answers: dict[int, dict] = {}
    for item in data.get("documents", []) or []:
        try:
            index = int(item.get("index"))
        except (AttributeError, TypeError, ValueError):
            continue
        if index in sent and index not in answers:
            answers[index] = item
    for i, t in texts.items():
        if i not in answers and first_of[t] in answers:
            answers[i] = answers[first_of[t]]
    return answers, str(data.get("trichYeu") or "")


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    from app.services import ocr

    raw_files = [{"name": f.name, "type": f.type, "dataUrl": f.dataUrl} for f in files]
    errors: list[str] = []
    pairs = [(i, f) for i, f in enumerate(raw_files) if f.get("type") in _OCR_TYPES]
    started = time.monotonic()
    shrink_task = asyncio.create_task(shrink_oversized(raw_files, errors))
    ocr_results = await ocr.ocr_per_file([f for _, f in pairs]) if pairs else []
    ocr_ms = int((time.monotonic() - started) * 1000)
    texts: dict[int, str] = {}
    for (index, file), result in zip(pairs, ocr_results):
        if result.get("error"):
            errors.append(f"OCR {file.get('name')}: {result['error']}")
        if str(result.get("text") or "").strip():
            texts[index] = str(result["text"])
    # Tệp Word không qua OCR: đọc chữ trong tệp để LLM đặt tên theo tiêu đề như tệp scan.
    for index, file in enumerate(raw_files):
        if _is_docx(file):
            text = str(_extract_docx_text(file).get("text") or "")
            if text.strip():
                texts[index] = text

    started = time.monotonic()
    answers: dict[int, dict] = {}
    trich_yeu = ""
    if texts:
        try:
            answers, trich_yeu = await _classify_all(texts)
        except Exception as exc:  # noqa: BLE001 — LLM lỗi → mọi tệp về dòng giấy tờ làm căn cứ, giữ tên gốc
            errors.append(f"attachment_agent: {exc}")
    llm_ms = int((time.monotonic() - started) * 1000)

    skipped = tep_bo_qua({i: _pages(t) for i, t in texts.items()}, answers)
    for i, a in answers.items():
        a["_soThe"] = so_dinh_danh_the(texts.get(i, ""))
        a["_matTheOcr"] = mat_the(texts.get(i, ""))
        a["chuThe"] = ho_ten_co_dau(a.get("chuThe") or "", texts.get(i, ""))
        if str(a.get("docType") or "").strip() == TO_KHAI and i not in skipped:
            # Tệp mở đầu bằng tờ khai nhưng còn giấy khác chưa tải riêng → đính cả tệp vào dòng căn cứ.
            a["documentName"] = TEN_TEP_GOP
    doc_types = {i: str(a.get("docType") or "").strip() for i, a in answers.items()}
    doc_names = {i: ten_tai_lieu(raw_files[i]["name"], a) for i, a in answers.items()}
    # Hai TỆP là hai mặt thẻ của cùng một người → một mục gộp (extension ghép thành một PDF).
    groups = pair_card_sides([{} if i in skipped else answers.get(i, {}) for i in range(len(raw_files))])
    for group in groups:
        if len(group) > 1:
            doc_names[group[0]] = ten_tai_lieu(raw_files[group[0]]["name"], both_sides(answers[group[0]]))

    replace_files = await shrink_task
    names = [replace_files[str(i)]["name"] if str(i) in replace_files else f["name"] for i, f in enumerate(raw_files)]
    rows = live_rows(options)
    seen: dict[str, int] = {}
    items = [plan_item(i, name, ten_khong_trung(doc_names.get(i) or ten_tu_tep(name), seen), doc_types.get(i, ""), rows)
             for i, name in enumerate(names)]
    attachments = [item for item in _merge_groups(items, groups) if item["fileIndex"] not in skipped]
    await shrink_merged(raw_files, attachments, replace_files, errors)

    for i, reason in sorted(skipped.items()):
        errors.append(canh_bao_bo_qua(raw_files[i]["name"], reason))
    for warning in (thieu_can_cu(attachments), canh_bao_trich_yeu(trich_yeu)):
        if warning:
            errors.append(warning)
    return {
        "attachments": attachments,
        "replaceFiles": replace_files or None,
        "extracted": {
            "documents": [f["name"] for f in raw_files],
            "classified": [
                {"fileName": item["fileName"], "docType": item["detectedType"], "target": item["target"],
                 "componentIndex": item["componentIndex"]}
                for item in attachments
            ] + [
                {"fileName": raw_files[i]["name"], "docType": reason, "target": "skipped", "componentIndex": None}
                for i, reason in sorted(skipped.items())
            ],
            "trichYeu": trich_yeu,
            "shrunk": [
                {"fileName": r["name"], "originalBytes": r["originalBytes"], "bytes": r["bytes"], "level": r["level"]}
                for r in replace_files.values()
            ],
        },
        "stats": {"ocr_latency_ms": ocr_ms, "llm_latency_ms": llm_ms, "total_latency_ms": ocr_ms + llm_ms},
        "errors": errors,
    }
