"""Đính kèm bước 3 cho thủ tục đăng ký lại kết hôn."""
import re
import time
import unicodedata
from typing import Any

from app.config import settings
from app.pipelines._shared import fold
from app.pipelines._shared.identity_merge import merge_identity_attachments
from app.pipelines._shared.ten_tai_lieu_tu_phap import TEN_DU_PHONG, ten_moi, ten_tai_lieu
from app.pipelines.ket_hon_lai.attach.prompt import SYSTEM_PROMPT, build_user_prompt
from app.process.schemas import FileItem
from app.services.llm import client

_OCR_TYPES = {"image/jpeg", "image/png", "image/jpg", "application/pdf"}

_DECLARATION_LABEL = "Tờ khai đăng ký lại kết hôn"
_COMMITMENT_LABEL = "Bản cam đoan"
_OTHER_LABEL = "Tài liệu đăng ký lại kết hôn"
_ALLOWED_DOC_TYPES = {"identity", "marriage_certificate", "marriage_declaration", "commitment", "other"}

# componentName = substring khớp dòng STT2 có sẵn (dòng trên form ghi tên rất dài).
# documentName = tên tài liệu đặt trong ví/khi tải lên — ngắn gọn.
_ROW_2_COMPONENT = "Bản sao Giấy chứng nhận kết hôn"
_ROW_2_DOCUMENT_NAME = "Bản sao Giấy chứng nhận kết hôn"
# Dòng STT2 ghi rõ: không có bản sao GCN kết hôn thì nộp bản sao hồ sơ, giấy tờ cá nhân có thông tin
# liên quan đến nội dung đăng ký kết hôn → giấy tờ thay thế cũng vào dòng này, không thêm dòng mới.
_ROW_2_SUBSTITUTE_NAME = "Giấy tờ liên quan đến đăng ký kết hôn"

_SIDE_MAP = {"nam": "male", "nu": "female", "ca_hai": "both", "both": "both", "male": "male", "female": "female"}
_FACE_MAP = {"truoc": "front", "sau": "back", "ca_hai": "", "both": "", "front": "front", "back": "back"}
_MAT_THE = {"front": "truoc", "back": "sau"}


def _fold(value: str) -> str:
    text = unicodedata.normalize("NFD", value or "")
    text = "".join(ch for ch in text if unicodedata.category(ch) != "Mn")
    return re.sub(r"\s+", " ", text.replace("Đ", "D").replace("đ", "d")).strip().lower()


def _digits(value: Any) -> str:
    return re.sub(r"\D+", "", str(value or ""))


def _rule_doc_type(text: str) -> str:
    folded = _fold(text)
    if "to khai dang ky lai ket hon" in folded or "to khai dang ky ket hon" in folded:
        return "marriage_declaration"
    if "ban cam doan" in folded or "cam ket" in folded:
        return "commitment"
    if "giay chung nhan ket hon" in folded or "chung nhan ket hon" in folded or "trich luc ket hon" in folded:
        return "marriage_certificate"
    return "identity"


async def _classify_doc_types_with_llm(documents: list[dict[str, Any]]) -> dict[int, dict[str, str]]:
    if not documents:
        return {}
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": build_user_prompt(documents)},
    ]
    raw = await client.chat(messages, max_tokens=600, enable_thinking=settings.agent_reasoning)
    parsed = client.extract_json_block(raw)
    parsed_docs = parsed.get("documents", []) or []

    def _coerce(item: dict) -> dict[str, str]:
        t = re.sub(r"[\s-]+", "_", str(item.get("type") or "").strip().lower())
        return {
            "type": t if t in _ALLOWED_DOC_TYPES else "other",
            "side": re.sub(r"[\s-]+", "_", str(item.get("side") or "").strip().lower()),
            "face": re.sub(r"[\s-]+", "_", str(item.get("face") or "").strip().lower()),
            "documentName": str(item.get("documentName") or "").strip(),
            "chuThe": str(item.get("chuThe") or "").strip(),
            "nguoiKhaiSinh": str(item.get("nguoiKhaiSinh") or "").strip(),
        }

    out: dict[int, dict[str, str]] = {}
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


def _label_for_doc_type(doc_type: str) -> str:
    if doc_type == "marriage_declaration":
        return _DECLARATION_LABEL
    if doc_type == "commitment":
        return _COMMITMENT_LABEL
    return _OTHER_LABEL


def _fields_by_name(session: dict | None) -> dict[str, Any]:
    fields = (session or {}).get("fields") or []
    return {
        str(item.get("name")): item.get("value")
        for item in fields
        if isinstance(item, dict) and item.get("value") not in (None, "", {}, [])
    }


def _identity_numbers_from_session(session: dict | None) -> tuple[str, str]:
    values = _fields_by_name(session)
    male = _digits(values.get("SoDinhDanh_BenNam") or values.get("SoGiayToDinhDanh_BenNam"))
    female = _digits(values.get("SoDinhDanh_BenNu") or values.get("SoGiayToDinhDanh_BenNu"))
    return male, female


def _id_in_text(id_num: str, digits: str) -> bool:
    if not id_num or not digits:
        return False
    if id_num in digits:
        return True
    tail = id_num[-9:]
    return len(tail) >= 9 and tail in digits


def _detect_side_from_text(text: str, male_id: str, female_id: str) -> str:
    digits = _digits(text)
    has_male = _id_in_text(male_id, digits)
    has_female = _id_in_text(female_id, digits)
    if has_male and has_female:
        return "both"
    if has_male:
        return "male"
    if has_female:
        return "female"

    folded = _fold(text)
    if "gioi tinh nam" in folded or "sex nam" in folded:
        return "male"
    if "gioi tinh nu" in folded or "sex nu" in folded:
        return "female"
    return "unknown"


def _detect_face_from_text(text: str) -> str:
    folded = _fold(text)
    back_markers = (
        "dac diem nhan dang",
        "personal identification",
        "cuc truong cuc canh sat",
        "director general",
        "idvnm",
    )
    front_markers = (
        "can cuoc cong dan",
        "citizen identity",
        "ho va ten",
        "full name",
        "ngay sinh",
        "date of birth",
        "gia tri den",
        "date of expiry",
    )
    has_back = any(m in folded for m in back_markers)
    has_front = any(m in folded for m in front_markers)
    if has_back and has_front:
        return ""
    if has_back:
        return "back"
    if has_front:
        return "front"
    return ""


def _resolve_unknown_sides(sides: list[str]) -> list[str]:
    resolved = sides[:]
    if len(resolved) != 2:
        return resolved
    known = set(side for side in resolved if side in {"male", "female"})
    unknown_indexes = [idx for idx, side in enumerate(resolved) if side == "unknown"]
    if len(unknown_indexes) == 1 and len(known) == 1:
        resolved[unknown_indexes[0]] = "female" if "male" in known else "male"
    return resolved


def _identity_name(file_name: str, face: str, info: dict) -> str:
    """Tên dòng CCCD theo tên riêng chủ thẻ LLM đọc + mặt thẻ; không đọc được tên thì chỉ "Căn cước công dân"."""
    return ten_tai_lieu(file_name, {"matThe": _MAT_THE.get(face, "ca_hai"), "chuThe": info.get("chuThe")})


def _paper_name(file_name: str, info: dict, fallback: str) -> str:
    """Giấy khác: tiêu đề LLM đọc trên giấy → tên tệp đọc được như chữ → ``fallback`` khi tên tệp do máy sinh."""
    name = ten_tai_lieu(file_name, info)
    return fallback if name == TEN_DU_PHONG else name


def _rename_merged_identity(attachments: list[dict], files: list[dict], infos: list[dict]) -> list[dict]:
    """Item CCCD đã gộp mặt trước + mặt sau thành 1 PDF → bỏ hậu tố mặt khỏi tên.

    merge_identity_attachments giữ nguyên tên của item mặt trước, nên tài liệu chứa CẢ hai mặt lại
    mang tên "… mặt trước". Đặt lại như ca một file có đủ hai mặt; mặt sau không có dòng họ tên nên lấy tên chủ
    thẻ ở bất kỳ mặt nào trong nhóm.
    """
    merged = [a for a in attachments if len(a.get("sourceFileIndexes") or []) > 1]
    if not merged:
        return attachments
    merged_ids = {id(a) for a in merged}
    used = {fold(str(a.get("documentName") or "")) for a in attachments if id(a) not in merged_ids}
    renamed: dict[int, dict] = {}
    for item in merged:
        sources = item["sourceFileIndexes"]
        owner = next((infos[i].get("chuThe") for i in sources if i < len(infos) and infos[i].get("chuThe")), "")
        name = _identity_name(str(files[item["fileIndex"]].get("name") or ""), "", {"chuThe": owner})
        label = ten_moi(name, used, name)
        update = {"documentName": label, "detectedType": label}
        if item.get("target") != "existing":
            update["componentName"] = label
        renamed[id(item)] = {**item, **update}
    return [renamed.get(id(a), a) for a in attachments]


def _build_item(file: dict, idx: int, label: str, detected_type: str) -> dict:
    return {
        "fileIndex": idx,
        "fileName": str(file.get("name") or f"file-{idx + 1}"),
        "documentName": label,
        "componentName": label,
        "target": "new",
        "componentIndex": None,
        "needsAddComponent": True,
        "detectedType": detected_type,
    }


def build_plan_items(
    files: list[dict],
    ocr_results: list[dict],
    llm_types: dict[int, dict[str, str]],
    session: dict | None = None,
) -> tuple[list[dict], list[dict]]:
    """Xếp dòng cho từng tệp đã phân loại — dùng chung cho chế độ không tách và chế độ tách (mỗi giấy một tệp ảo)."""
    male_id, female_id = _identity_numbers_from_session(session)
    ocr_by_name = {r.get("name"): r for r in ocr_results}
    doc_types: list[str] = []
    sides: list[str] = []
    faces: list[str] = []
    is_cert: list[bool] = []
    for idx, file in enumerate(files):
        text = str(ocr_by_name.get(file.get("name"), {}).get("text") or "")
        info = llm_types.get(idx) or {}
        # LLM quyết loại; luật dò chữ chỉ dự phòng khi LLM không trả gì cho tệp này.
        doc_type = info.get("type") or _rule_doc_type(text)
        cert = doc_type == "marriage_certificate"
        is_cert.append(cert)
        doc_types.append(doc_type)
        if doc_type == "identity" and not cert:
            side = _SIDE_MAP.get(info.get("side", "")) or _detect_side_from_text(text, male_id, female_id)
            llm_face = info.get("face", "")
            face = _FACE_MAP[llm_face] if llm_face in _FACE_MAP else _detect_face_from_text(text)
            sides.append(side)
            faces.append(face)
        else:
            sides.append("")
            faces.append("")

    id_indexes = [i for i, t in enumerate(doc_types) if t == "identity" and not is_cert[i]]
    if len(id_indexes) == 2:
        resolved = _resolve_unknown_sides([sides[i] for i in id_indexes])
        for i, s in zip(id_indexes, resolved):
            sides[i] = s
    elif len(id_indexes) == 1 and sides[id_indexes[0]] == "unknown":
        sides[id_indexes[0]] = "both"

    # Dòng STT2 chỉ nhận 1 file: ưu tiên GCN kết hôn cũ; không có thì giấy tờ cá nhân liên quan
    # (other), rồi mới tới bản cam đoan — thường là bộ gộp "cam đoan + giấy khai sinh" nộp thay GCN.
    row_2_idx = next((i for i in range(len(files)) if is_cert[i]), None)
    for substitute_type in ("other", "commitment"):
        if row_2_idx is None:
            row_2_idx = next(
                (i for i, t in enumerate(doc_types) if t == substitute_type and not is_cert[i]),
                None,
            )

    attachments: list[dict] = []
    used_labels: set[str] = set()
    infos = [llm_types.get(idx) or {} for idx in range(len(files))]
    for idx, file in enumerate(files):
        file_name = str(file.get("name") or "")
        if idx == row_2_idx:
            if is_cert[idx]:
                row_2_name = _ROW_2_DOCUMENT_NAME
            elif doc_types[idx] == "other":
                row_2_name = _paper_name(file_name, infos[idx], _ROW_2_SUBSTITUTE_NAME)
            else:
                row_2_name = _ROW_2_SUBSTITUTE_NAME
            attachments.append({
                "fileIndex": idx,
                "fileName": str(file.get("name") or f"file-{idx + 1}"),
                "documentName": ten_moi(row_2_name, used_labels, _ROW_2_SUBSTITUTE_NAME),
                "componentName": _ROW_2_COMPONENT,
                "target": "existing",
                "componentIndex": 2,
                "needsAddComponent": False,
                "detectedType": "marriage_certificate" if is_cert[idx] else doc_types[idx],
            })
            continue
        if doc_types[idx] == "identity" and not is_cert[idx]:
            # Một tệp chứa thẻ của cả hai bên: không gắn tên riêng của một người cho cả tệp.
            both = _SIDE_MAP.get(infos[idx].get("side", "")) == "both"
            base = _identity_name(file_name, faces[idx], {} if both else infos[idx])
        elif doc_types[idx] in {"marriage_declaration", "commitment"}:
            base = _label_for_doc_type(doc_types[idx])
        else:
            base = _paper_name(file_name, infos[idx], _OTHER_LABEL)
        label = ten_moi(base, used_labels, _OTHER_LABEL)
        attachments.append(_build_item(file, idx, label, label))

    # Chỉ ghép mặt trước/mặt sau của cùng một số định danh. CCCD của hai bên
    # (hoặc chủ thể khác) luôn giữ thành các dòng riêng.
    attachments = merge_identity_attachments(
        attachments,
        {
            idx: str(ocr_by_name.get(file.get("name"), {}).get("text") or "")
            for idx, file in enumerate(files)
        },
        id_indexes,
    )
    attachments = _rename_merged_identity(attachments, files, infos)

    matched = [
        {
            "fileName": files[i].get("name"),
            "docType": "marriage_certificate" if is_cert[i] else doc_types[i],
            "side": sides[i],
        }
        for i in range(len(files))
    ]
    return attachments, matched


async def plan_ket_hon_lai_attachments(
    files: list[FileItem],
    options: dict | None = None,
    session: dict | None = None,
) -> dict:
    """Chỉ boolean ``True`` mới tách giấy theo trang; client cũ / mất option luôn giữ nguyên từng tệp."""
    if (options or {}).get("splitDocuments") is True:
        # Import muộn: nhánh tách import ngược hàm xếp dòng của file này.
        from app.pipelines.ket_hon_lai.attach.dinh_kem_tach.planner import plan as plan_with_split

        return await plan_with_split(files, options, session)
    return await plan_without_split(files, options, session)


async def plan_without_split(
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
    for r in ocr_results:
        if r.get("error"):
            errors.append(f"OCR {r.get('name')}: {r['error']}")

    ocr_by_name = {r.get("name"): r for r in ocr_results}

    llm_docs = [
        {
            "index": idx,
            "fileName": file.get("name"),
            "text": str(ocr_by_name.get(file.get("name"), {}).get("text") or ""),
        }
        for idx, file in enumerate(raw_files)
    ]
    t1 = time.monotonic()
    llm_types: dict[int, dict[str, str]] = {}
    if llm_docs:
        try:
            llm_types = await _classify_doc_types_with_llm(llm_docs)
        except Exception as e:  # noqa: BLE001
            errors.append(f"attachment_agent: {e}")
    llm_ms = int((time.monotonic() - t1) * 1000)

    attachments, matched = build_plan_items(raw_files, ocr_results, llm_types, session)

    return {
        "attachments": attachments,
        "extracted": {
            "documents": [f["name"] for f in raw_files],
            "ocrDocuments": [r.get("name") for r in ocr_results if r.get("text")],
            "sessionId": (session or {}).get("request_id"),
            "matched": matched,
        },
        "stats": {"ocr_latency_ms": ocr_ms, "llm_latency_ms": llm_ms, "total_latency_ms": ocr_ms + llm_ms},
        "errors": errors,
    }


plan = plan_ket_hon_lai_attachments
