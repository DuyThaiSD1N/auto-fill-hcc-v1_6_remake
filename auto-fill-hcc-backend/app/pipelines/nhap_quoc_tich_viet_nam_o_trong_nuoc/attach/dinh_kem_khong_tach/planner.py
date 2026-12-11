"""Đính kèm "Nhập quốc tịch Việt Nam ở trong nước" (2.002039, cổng Bộ Tư pháp) — chế độ KHÔNG tách giấy tờ.

Thủ tục chỉ đính kèm. Bảng "Thành phần hồ sơ" trên cổng (wizard 4 bước như khai sinh có yếu tố nước ngoài):
  STT 1 Đơn xin nhập quốc tịch Việt Nam, STT 6 Bản khai lý lịch: nút "Khai tờ khai" (eForm), KHÔNG có ô chọn tệp →
        bản giấy người dân nộp đính "Thêm thành phần hồ sơ" mới mang tên giấy (như nuôi con nuôi 2.001263).
  STT 2 Bản sao Giấy khai sinh, Hộ chiếu hoặc giấy tờ khác có giá trị thay thế.
  STT 3 Giấy tờ chứng minh về chỗ ở, thời gian thường trú ở Việt Nam (Thẻ thường trú, hợp đồng thuê nhà...).
  STT 4 Giấy tờ của cơ quan nước ngoài về việc giữ quốc tịch nước ngoài / bản cam đoan.
  STT 5 Bản cam kết không sử dụng quốc tịch nước ngoài để gây phương hại...
  STT 7 Giấy tờ chứng minh trình độ tiếng Việt.
  STT 8 Giấy tờ chứng minh thông tin lý lịch tư pháp do cơ quan nước ngoài cấp.
  STT 9 Giấy tờ chứng minh khả năng bảo đảm cuộc sống tại Việt Nam (GCN QSDĐ, xác nhận thu nhập, bảo lãnh...).
Giấy không có dòng riêng (đơn / bản khai lý lịch bản giấy, CCCD / giấy khai sinh / xác nhận cư trú của vợ, chồng, con là
công dân Việt Nam, giấy chứng nhận kết hôn...) → "Thêm thành phần hồ sơ" mới mang tên giấy. Các dòng có sẵn đều không bắt
buộc nên không đôn giấy nào lên dòng.

MỘT lượt LLM cho cả hồ sơ; MỖI TỆP đính NGUYÊN một lần theo giấy ở trang đầu. Số thứ tự + tên dòng lấy từ bảng thật trên
trang (`options.attachmentContext.components`, extension gửi kèm); không có bảng → số thứ tự + đoạn tên theo ảnh chụp
bảng thật. Extension khớp dòng theo tên trước, số thứ tự chỉ là gợi ý. Tệp trên 2 MB nén bằng thang của cải chính,
trả ở `replaceFiles`; hai mặt CCCD ghép một mục như 1.001193.
"""

import asyncio
import re
import time
import unicodedata

from app.config import settings
from app.pipelines._shared.identity_merge import ho_ten_co_dau, mat_the, so_dinh_danh_the
from app.pipelines._shared.ten_tai_lieu_tu_phap import ten_khong_trung, ten_tai_lieu, ten_tu_tep
from app.pipelines.cai_chinh_dvc_moi.attach.dinh_kem_khong_tach.planner import shrink_merged, shrink_oversized
from app.pipelines.khai_sinh_dvc_moi.attach.dinh_kem_khong_tach.planner import (
    _max_tokens,
    _merge_groups,
    both_sides,
    pair_card_sides,
)
from app.process.schemas import FileItem
from app.services.llm import client

from .prompt import SYSTEM_PROMPT, build_user_prompt

_OCR_TYPES = {"image/jpeg", "image/png", "image/jpg", "application/pdf"}

# Loại giấy → dòng có sẵn: số thứ tự mặc định + đoạn ĐẦU tên dòng (extension tìm dòng chứa đoạn này, đã bỏ dấu).
ROWS = {
    "giay_khai_sinh_ho_chieu": {"componentIndex": 2, "componentName":
                                "Bản sao Giấy khai sinh, Hộ chiếu hoặc giấy tờ khác có giá trị thay thế"},
    "cho_o_thuong_tru": {"componentIndex": 3, "componentName":
                         "Giấy tờ chứng minh về chỗ ở, thời gian thường trú ở Việt Nam"},
    "giu_quoc_tich_nuoc_ngoai": {"componentIndex": 4, "componentName":
                                 "Giấy tờ do cơ quan có thẩm quyền của nước ngoài cấp về việc giữ quốc tịch nước ngoài"},
    "cam_ket": {"componentIndex": 5, "componentName": "Bản cam kết không sử dụng quốc tịch nước ngoài"},
    "tieng_viet": {"componentIndex": 7, "componentName":
                   "Giấy tờ chứng minh trình độ tiếng Việt của người xin nhập quốc tịch Việt Nam"},
    "ly_lich_tu_phap": {"componentIndex": 8, "componentName": "Giấy tờ chứng minh thông tin lý lịch tư pháp"},
    "bao_dam_cuoc_song": {"componentIndex": 9, "componentName":
                          "Giấy tờ chứng minh khả năng bảo đảm cuộc sống tại Việt Nam"},
}
# Nhận dòng trên trang theo chữ đã bỏ dấu. Thứ tự xét có chủ ý: dòng 9 cũng chứa "nơi thường trú" và "giấy tờ chứng
# minh", dòng 4 chứa "bản cam đoan" (không phải "cam kết"), dòng 8 chứa "cư trú ở nước ngoài".
_ROW_MARKERS = (
    ("cam_ket", ("cam ket khong su dung",)),
    ("giu_quoc_tich_nuoc_ngoai", ("giu quoc tich nuoc ngoai",)),
    ("ly_lich_tu_phap", ("ly lich tu phap",)),
    ("tieng_viet", ("trinh do tieng viet",)),
    ("bao_dam_cuoc_song", ("bao dam cuoc song",)),
    ("cho_o_thuong_tru", ("thoi gian thuong tru",)),
    ("giay_khai_sinh_ho_chieu", ("giay khai sinh", "ho chieu")),
)
# Dòng "Khai tờ khai" (eForm) — không có ô chọn tệp, không bao giờ nhận giấy.
_EFORM_ROWS = ("don xin nhap quoc tich", "ban khai ly lich")


def _fold(value) -> str:
    text = unicodedata.normalize("NFD", str(value or ""))
    text = "".join(ch for ch in text if unicodedata.category(ch) != "Mn")
    return re.sub(r"\s+", " ", text.replace("Đ", "D").replace("đ", "d")).strip().lower()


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
        folded = _fold(name).lstrip("-+ ")
        if index <= 0 or not folded or folded.startswith(_EFORM_ROWS):
            continue
        doc_type = next((key for key, markers in _ROW_MARKERS if any(m in folded for m in markers)), "")
        if doc_type and doc_type not in found:
            found.add(doc_type)
            rows[doc_type] = {"componentIndex": index, "componentName": name}
    return rows


def plan_item(file_index: int, file_name: str, document_name: str, doc_type: str,
              rows: dict[str, dict] | None = None) -> dict:
    row = (rows or ROWS).get(doc_type)
    item = {
        "fileIndex": file_index,
        "fileName": file_name,
        "documentName": document_name,
        "detectedType": doc_type if doc_type in ROWS else "other",
    }
    if row:
        return {**item, "target": "existing", "componentIndex": row["componentIndex"],
                "componentName": row["componentName"], "needsAddComponent": False}
    return {**item, "target": "new", "componentIndex": None, "componentName": document_name,
            "needsAddComponent": True}


def build_plan_items(file_names: list[str], doc_types: dict[int, str],
                     doc_names: dict[int, str] | None = None, rows: dict[str, dict] | None = None) -> list[dict]:
    items = []
    seen: dict[str, int] = {}
    for index, name in enumerate(file_names):
        # Hai tệp cùng tên giấy (hộ chiếu mới / cũ, CCCD hai người...) → đánh số để cổng và cán bộ phân biệt được.
        document_name = ten_khong_trung((doc_names or {}).get(index) or ten_tu_tep(name), seen)
        items.append(plan_item(index, name, document_name, doc_types.get(index, ""), rows))
    return items


async def _classify_all(texts: dict[int, str]) -> dict[int, dict]:
    """MỘT lượt LLM cho cả hồ sơ; tệp trùng nội dung chỉ gửi một bản rồi dùng chung kết quả."""
    first_of: dict[str, int] = {}
    for i, t in texts.items():
        first_of.setdefault(t, i)
    sent = {i: t for t, i in first_of.items()}
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": build_user_prompt([{"index": i, "text": t[:12000]} for i, t in sent.items()])},
    ]
    raw = await client.chat(messages, max_tokens=_max_tokens(sent), enable_thinking=settings.agent_reasoning)
    answers: dict[int, dict] = {}
    for item in client.extract_json_block(raw).get("documents", []) or []:
        try:
            index = int(item.get("index"))
        except (AttributeError, TypeError, ValueError):
            continue
        if index in sent and index not in answers:
            answers[index] = item
    for i, t in texts.items():
        if i not in answers and first_of[t] in answers:
            answers[i] = answers[first_of[t]]
    return answers


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    from app.services import ocr

    raw_files = [{"name": f.name, "type": f.type, "dataUrl": f.dataUrl} for f in files]
    errors: list[str] = []
    pairs = [(i, f) for i, f in enumerate(raw_files) if f.get("type") in _OCR_TYPES]
    started = time.monotonic()
    shrink_task = asyncio.create_task(shrink_oversized(raw_files, errors))
    ocr_results = await ocr.ocr_per_file([f for _, f in pairs]) if pairs else []
    ocr_ms = int((time.monotonic() - started) * 1000)
    texts = {}
    for (index, file), result in zip(pairs, ocr_results):
        if result.get("error"):
            errors.append(f"OCR {file.get('name')}: {result['error']}")
        if str(result.get("text") or "").strip():
            texts[index] = str(result["text"])

    started = time.monotonic()
    answers: dict[int, dict] = {}
    if texts:
        try:
            answers = await _classify_all(texts)
        except Exception as exc:  # noqa: BLE001 — LLM lỗi → mọi tệp thành phần mới theo tên gốc
            errors.append(f"attachment_agent: {exc}")
    llm_ms = int((time.monotonic() - started) * 1000)
    doc_types = {i: str(a.get("docType") or "").strip() for i, a in answers.items()}
    # Số định danh đọc từ OCR của từng tệp: khoá ghép hai mặt thẻ (họ tên LLM đọc có thể lệch giữa hai mặt).
    for i, a in answers.items():
        a["_soThe"] = so_dinh_danh_the(texts.get(i, ""))
        a["_matTheOcr"] = mat_the(texts.get(i, ""))
        a["chuThe"] = ho_ten_co_dau(a.get("chuThe") or "", texts.get(i, ""))
    doc_names = {i: ten_tai_lieu(raw_files[i]["name"], a) for i, a in answers.items()}
    # Hai TỆP là hai mặt thẻ của cùng một người → một mục gộp (extension ghép thành một PDF).
    groups = pair_card_sides([answers.get(i, {}) for i in range(len(raw_files))])
    for group in groups:
        if len(group) > 1:
            doc_names[group[0]] = ten_tai_lieu(raw_files[group[0]]["name"], both_sides(answers[group[0]]))

    replace_files = await shrink_task
    names = [replace_files[str(i)]["name"] if str(i) in replace_files else f["name"] for i, f in enumerate(raw_files)]
    attachments = _merge_groups(build_plan_items(names, doc_types, doc_names, live_rows(options)), groups)
    await shrink_merged(raw_files, attachments, replace_files, errors)
    return {
        "attachments": attachments,
        "replaceFiles": replace_files or None,
        "extracted": {
            "documents": [f["name"] for f in raw_files],
            "classified": [
                {"fileName": item["fileName"], "docType": item["detectedType"], "target": item["target"],
                 "componentIndex": item["componentIndex"]}
                for item in attachments
            ],
            "shrunk": [
                {"fileName": r["name"], "originalBytes": r["originalBytes"], "bytes": r["bytes"], "level": r["level"]}
                for r in replace_files.values()
            ],
        },
        "stats": {"ocr_latency_ms": ocr_ms, "llm_latency_ms": llm_ms, "total_latency_ms": ocr_ms + llm_ms},
        "errors": errors,
    }
