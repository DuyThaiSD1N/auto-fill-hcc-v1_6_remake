"""Đính kèm bước 04 cho thủ tục liên thông khai tử.

Bảng thành phần hồ sơ trên cổng (ảnh BA "Anh_xa_giay_to_dinh_kem_Buoc4"):
  Dòng 1 (bắt buộc): Bản chụp Giấy báo tử hoặc giấy tờ thay thế Giấy báo tử.
  Dòng 2: Chứng cứ thay thế — chỉ dùng khi đăng ký cho người chết đã lâu, KHÔNG có dòng 1.
  Dòng 3: Tờ khai đề nghị hỗ trợ chi phí mai táng (Mẫu số 04) — cổng thêm sau ảnh BA (req_9c3c97c50eb9). Gửi kèm
  ``slotKeywords`` để extension khớp dòng theo chữ; cổng chưa có dòng này thì extension lùi về ô trống đầu.
Tờ khai đăng ký khai tử không có dòng riêng; BA chỉ định đính CÙNG dòng với giấy chứng minh sự kiện chết. CCCD và
giấy chưa rõ loại không có dòng riêng nên cũng đính chung dòng đó (không bỏ tệp nào).

Cổng cho đính nhiều tệp rời vào một dòng (xem khai_sinh_lien_thong.attach.planner), nên mỗi tệp là
một item `repeatUpload`; giấy báo tử đứng trước để nếu cổng chỉ giữ một tệp thì đó là giấy báo tử.
`slotKey` không có trong FIXED_SLOT_KEYWORDS của extension, extension khớp dòng theo `slotIndex`.

Phân loại: LLM đọc mọi tệp và quyết loại giấy + tiêu đề; tiêu đề chuẩn (TỜ KHAI ĐĂNG KÝ KHAI TỬ, GIẤY BÁO TỬ,
thẻ CCCD) chỉ là lưới dự phòng cho tệp LLM không trả loại hợp lệ (LLM lỗi, thiếu index).
"""
import re
import time
import unicodedata
from typing import Any

from app.config import settings
from app.pipelines._shared.ten_tai_lieu_tu_phap import TEN_DU_PHONG, ten_moi, ten_tai_lieu
from app.pipelines.khai_tu_lien_thong.attach.dinh_kem_khong_tach import prompt
from app.process.schemas import FileItem
from app.services import ocr
from app.services.llm import client

_OCR_TYPES = {"image/jpeg", "image/png", "image/jpg", "application/pdf"}

_DOC_DEATH_NOTICE = "death_notice"
_DOC_DEATH_EVENT_PROOF = "death_event_proof"
_DOC_DECLARATION = "paper_declaration"
_DOC_FUNERAL_DECLARATION = "funeral_declaration"
_DOC_IDENTITY = "identity"
_DOC_OTHER = "other"
_LLM_TYPES = {
    _DOC_DEATH_NOTICE, _DOC_DEATH_EVENT_PROOF, _DOC_DECLARATION, _DOC_FUNERAL_DECLARATION, _DOC_IDENTITY, _DOC_OTHER,
}

_DOCUMENT_LABELS = {
    _DOC_DEATH_NOTICE: "Giấy báo tử",
    _DOC_DEATH_EVENT_PROOF: "Giấy tờ chứng minh sự kiện chết",
    _DOC_DECLARATION: "Tờ khai đăng ký khai tử",
    _DOC_FUNERAL_DECLARATION: "Tờ khai đề nghị hỗ trợ chi phí mai táng",
    _DOC_IDENTITY: "Căn cước công dân",
}

_DEATH_NOTICE_SLOT = {
    "slotIndex": 0,
    "slotKey": "lien_thong_khai_tu_giay_bao_tu",
    "slotName": "Bản chụp Giấy báo tử hoặc giấy tờ thay thế Giấy báo tử",
}
_DEATH_EVENT_PROOF_SLOT = {
    "slotIndex": 1,
    "slotKey": "lien_thong_khai_tu_chung_cu_thay_the",
    "slotName": "Chứng cứ thay thế Giấy báo tử (người chết đã lâu)",
}
_FUNERAL_DECLARATION_SLOT = {
    "slotIndex": 2,
    "slotKey": "lien_thong_khai_tu_to_khai_mai_tang",
    "slotName": "Tờ khai đề nghị hỗ trợ chi phí mai táng (Mẫu số 04)",
    "slotKeywords": ["chi phi mai tang"],
}

# Một dòng chỉ gồm tiêu đề "GIẤY BÁO TỬ"/"GIẤY CHỨNG TỬ" (text đã fold, giữ xuống dòng).
_DEATH_NOTICE_TITLE_RE = re.compile(r"(?m)^[^a-z0-9\n]*giay (?:bao|chung) tu[^a-z0-9\n]*$")
# Nhãn chỉ có trong nội dung giấy báo tử thật, dùng để xác nhận khi OCR dính tiêu đề vào dòng sau.
_DEATH_NOTICE_BODY_MARKERS = ("nguoi bao tu", "ho ten nguoi chet", "da chet vao luc", "nguyen nhan chet")
# Tiêu đề Mẫu số 04 "TỜ KHAI ĐỀ NGHỊ HỖ TRỢ CHI PHÍ MAI TÁNG" (bản cũ ghi "trợ cấp mai táng").
_FUNERAL_TITLE_RE = re.compile(r"to khai de nghi (?:ho tro chi phi|tro cap|ho tro) mai tang")


def _fold(value: str) -> str:
    """Bỏ dấu, lowercase, gom khoảng trắng nhưng GIỮ xuống dòng để nhận tiêu đề theo dòng."""
    text = unicodedata.normalize("NFD", value or "")
    text = "".join(ch for ch in text if unicodedata.category(ch) != "Mn")
    text = text.replace("Đ", "D").replace("đ", "d").lower()
    return "\n".join(re.sub(r"[ \t]+", " ", line).strip() for line in text.splitlines())


def _is_identity_head(head: str) -> bool:
    is_identity_card = (
        ("identity card" in head or "citizen identity card" in head)
        and ("full name" in head or "personal identification number" in head or "so / no" in head)
    ) or (
        ("can cuoc cong dan" in head or re.search(r"\bcan cuoc\b", head))
        and ("ho va ten" in head or "ho, chu dem va ten khai sinh" in head or "so / no" in head)
    )
    return bool(is_identity_card or "chung minh nhan dan" in head or "passport" in head or "ho chieu" in head)


def _rule_type(text: str) -> str | None:
    """Lưới dự phòng khi LLM không trả loại hợp lệ: loại theo tiêu đề chuẩn; None khi không đủ chắc."""
    folded = _fold(text)
    if not folded.strip():
        return None
    head = folded[:1500]
    has_notice_title = bool(_DEATH_NOTICE_TITLE_RE.search(folded))
    if "to khai dang ky khai tu" in head:
        # Tờ khai có sẵn nhãn "Số Giấy báo tử/Giấy tờ thay thế..." nên chỉ tính là giấy báo tử khi cùng
        # file có trang mang đúng tiêu đề GIẤY BÁO TỬ (quét chung một PDF, vẫn vào dòng 1).
        return _DOC_DEATH_NOTICE if has_notice_title else _DOC_DECLARATION
    # Tờ khai mai táng Mẫu 04 có "ngày chết", "nguyên nhân chết" nên phải nhận trước nhánh nhãn nội dung giấy báo tử.
    if _FUNERAL_TITLE_RE.search(head):
        return _DOC_DEATH_NOTICE if has_notice_title else _DOC_FUNERAL_DECLARATION
    # Nhắc tên "giấy báo tử" thôi thì CHƯA đủ: ảnh chụp màn hình cổng, danh sách tệp hay tài liệu
    # dẫn chiếu cũng có cụm đó. Cần tiêu đề đứng riêng một dòng, hoặc kèm nhãn nội dung thật.
    nhac_ten = bool(re.search(r"giay (?:bao|chung) tu", head)) and "trich luc" not in head
    if has_notice_title or (nhac_ten and any(marker in head for marker in _DEATH_NOTICE_BODY_MARKERS)):
        return _DOC_DEATH_NOTICE
    if _is_identity_head(head):
        return _DOC_IDENTITY
    return None


async def _classify_with_llm(documents: list[dict[str, Any]]) -> dict[int, dict[str, str]]:
    """Trả {fileIndex: câu trả lời}; docType ngoài danh sách → "" để bên gọi dùng lưới dự phòng. Index thiếu/sai thì bỏ,
    không đoán theo vị trí."""
    if not documents:
        return {}
    messages = [
        {"role": "system", "content": prompt.SYSTEM_PROMPT},
        {"role": "user", "content": prompt.build_user_prompt(documents)},
    ]
    raw = await client.chat(messages, max_tokens=200 + 120 * len(documents), enable_thinking=settings.agent_reasoning)
    parsed = client.extract_json_block(raw)
    valid = {doc["index"] for doc in documents}
    out: dict[int, dict[str, str]] = {}
    for item in parsed.get("documents", []) or []:
        try:
            idx = int(item.get("index"))
        except Exception:  # noqa: BLE001
            continue
        doc_type = str(item.get("docType") or "").strip().lower()
        if idx in valid:
            out[idx] = {
                "type": doc_type if doc_type in _LLM_TYPES else "",
                **{k: str(item.get(k) or "").strip() for k in ("documentName", "chuThe", "nguoiKhaiSinh")},
                "matThe": str(item.get("matThe") or "").strip().lower(),
            }
    return out


def _document_name(file_name: str, doc_type: str, answer: dict) -> str:
    """Thẻ CCCD → "Căn cước công dân <tên riêng> [mặt]"; loại đã học → nhãn cố định; giấy khác → tiêu đề LLM đọc →
    tên tệp đọc được như chữ → tên dự phòng."""
    if doc_type == _DOC_IDENTITY:
        side = answer.get("matThe") if answer.get("matThe") in ("truoc", "sau") else "ca_hai"
        return ten_tai_lieu(file_name, {"matThe": side, "chuThe": answer.get("chuThe")})
    if doc_type in _DOCUMENT_LABELS:
        return _DOCUMENT_LABELS[doc_type]
    return ten_tai_lieu(file_name, answer)


async def plan_khai_tu_lien_thong_attachments(
    files: list[FileItem],
    options: dict | None = None,
    session: dict | None = None,
) -> dict:
    _ = options or {}
    errors: list[str] = []
    raw_files = [{"name": f.name, "type": f.type, "dataUrl": f.dataUrl} for f in files]
    ocr_files = [f for f in raw_files if f.get("type") in _OCR_TYPES]

    t0 = time.monotonic()
    ocr_results = await ocr.ocr_per_file(ocr_files) if ocr_files else []
    ocr_ms = int((time.monotonic() - t0) * 1000)
    for result in ocr_results:
        if result.get("error"):
            errors.append(f"OCR {result.get('name')}: {result['error']}")

    # ocr_per_file trả đúng thứ tự đầu vào. Ghép theo VỊ TRÍ, không theo tên: hai file cùng tên
    # (image.pdf) là chuyện thường khi chụp từ điện thoại.
    ocr_iter = iter(ocr_results)
    texts = [
        str(next(ocr_iter, {}).get("text") or "") if f.get("type") in _OCR_TYPES else ""
        for f in raw_files
    ]

    t1 = time.monotonic()
    answers: dict[int, dict[str, str]] = {}
    if raw_files:
        try:
            answers = await _classify_with_llm([
                {"index": idx, "fileName": raw_files[idx]["name"], "text": texts[idx]}
                for idx in range(len(raw_files))
            ])
        except Exception as e:  # noqa: BLE001
            errors.append(f"attachment_agent: {e}")
    llm_ms = int((time.monotonic() - t1) * 1000)

    final_types: dict[int, str] = {}
    sources: dict[int, str] = {}
    for idx, text in enumerate(texts):
        llm_type = (answers.get(idx) or {}).get("type") or ""
        rule_type = "" if llm_type else _rule_type(text)
        final_types[idx] = llm_type or rule_type or _DOC_OTHER
        sources[idx] = "llm" if llm_type else ("rule" if rule_type else "default")

    indices_of = lambda doc_type: [i for i in range(len(raw_files)) if final_types[i] == doc_type]  # noqa: E731
    notices = indices_of(_DOC_DEATH_NOTICE)
    proofs = indices_of(_DOC_DEATH_EVENT_PROOF)
    declarations = indices_of(_DOC_DECLARATION)
    funeral_declarations = indices_of(_DOC_FUNERAL_DECLARATION)

    # Dòng 2 chỉ dùng khi không có giấy báo tử. Không có cả hai thì vẫn dùng dòng 1 (bắt buộc) để không
    # bỏ tệp nào.
    if notices:
        slot, main = _DEATH_NOTICE_SLOT, notices
    elif proofs:
        slot, main = _DEATH_EVENT_PROOF_SLOT, proofs
    else:
        slot, main = _DEATH_NOTICE_SLOT, []
        errors.append(
            "Không tìm thấy Giấy báo tử (hoặc giấy tờ thay thế/chứng cứ chứng minh sự kiện chết) "
            "trong các file đã tải lên."
        )
    # Giấy không có dòng riêng (CCCD, giấy chưa rõ loại, chứng cứ thay thế khi đã có giấy báo tử) đính
    # chung dòng chính, đứng sau giấy chính và tờ khai.
    extras = [
        i for i in range(len(raw_files)) if i not in main and i not in declarations and i not in funeral_declarations
    ]
    if extras:
        errors.append(
            "Giấy tờ không có dòng riêng hoặc chưa rõ loại đã đính chung dòng \"" + slot["slotName"] + "\": "
            + ", ".join(raw_files[i]["name"] for i in extras)
        )

    attachments: list[dict] = []
    used_names: set[str] = set()
    placements = [(idx, slot) for idx in (*main, *declarations, *extras)]
    placements += [(idx, _FUNERAL_DECLARATION_SLOT) for idx in funeral_declarations]
    for idx, row in placements:
        label = _document_name(raw_files[idx]["name"], final_types[idx], answers.get(idx) or {})
        # Nhiều tệp cùng một dòng: cổng chặn trùng TÊN trong danh sách tệp của dòng → khử trùng.
        label = ten_moi(label, used_names, TEN_DU_PHONG)
        attachments.append({
            "fileIndex": idx,
            "fileName": raw_files[idx]["name"],
            "documentName": label,
            "componentName": row["slotName"],
            "target": "fixed-slot",
            **row,
            "needsAddComponent": False,
            "repeatUpload": True,
            "detectedType": label,
        })

    attached = {item["fileIndex"] for item in attachments}
    skipped = [raw_files[i]["name"] for i in range(len(raw_files)) if i not in attached]

    return {
        "attachments": attachments,
        "extracted": {
            "documents": [f["name"] for f in raw_files],
            "ocrDocuments": [r.get("name") for r in ocr_results if r.get("text")],
            "llmDocuments": [f["name"] for f in raw_files],
            "classified": [
                {"fileName": f["name"], "docType": final_types[i], "source": sources[i]}
                for i, f in enumerate(raw_files)
            ],
            "skipped": skipped,
            "sessionId": (session or {}).get("request_id"),
        },
        "stats": {
            "ocr_latency_ms": ocr_ms,
            "llm_latency_ms": llm_ms,
            "total_latency_ms": ocr_ms + llm_ms,
        },
        "errors": errors,
    }


# Entrypoint thống nhất cho registry app.pipelines.<procedure>.attach.
plan = plan_khai_tu_lien_thong_attachments
