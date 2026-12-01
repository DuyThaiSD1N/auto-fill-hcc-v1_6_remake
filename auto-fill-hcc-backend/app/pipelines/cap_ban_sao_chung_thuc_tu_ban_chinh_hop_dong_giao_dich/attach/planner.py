"""Đính kèm cho "Cấp bản sao có chứng thực từ bản chính hợp đồng, giao dịch đã được chứng thực" (2.000942).

Cùng cổng Bộ Tư pháp (dichvucongnganhtuphap.moj.gov.vn) và cùng kiểu giấy tờ với Chứng thực bản sao (2.000815):
người dân tải lên một hoặc nhiều tệp, có tệp gộp nhiều giấy. Phần OCR + phân đoạn/đặt tên bằng MỘT lượt LLM, gộp
hai mặt CCCD, bỏ trang trắng, khử tệp trùng, và hai chế độ tách / không tách (`options.splitDocuments is True`)
dùng NGUYÊN planner của chung_thuc_ban_sao — không chép lại.

Khác bản sao ở bảng dòng: dòng cố định STT1 của 2.000942 là GIẤY TÙY THÂN của người yêu cầu ("Người yêu cầu chứng
thực xuất trình bản chính hoặc bản sao có chứng thực Giấy chứng minh nhân dân/Thẻ căn cước công dân/…/Hộ chiếu/…"),
không phải giấy cần chứng thực. Nên sau khi có kế hoạch của bản sao:
  - giấy tùy thân đầu tiên (CCCD/CMND/thẻ căn cước/hộ chiếu…) → STT1;
  - không có giấy tùy thân nào → giấy đầu tiên vẫn vào STT1 (dòng bắt buộc, không để trống) và báo cán bộ;
  - mọi giấy còn lại (hợp đồng/giao dịch, giấy tùy thân của người khác…) → "Thêm thành phần hồ sơ" mới.
"""
from app.pipelines._shared import fold as _fold
from app.pipelines.chung_thuc_ban_sao.attach import planner as ban_sao
from app.process.schemas import FileItem

PROCEDURE_KEY = "cap-ban-sao-chung-thuc-tu-ban-chinh-hop-dong-giao-dich"

# Đoạn ĐẦU nguyên văn của dòng STT1 trên cổng. Extension khớp dòng theo substring đã fold dấu
# (componentTextMatches): lấy phần đầu ổn định, không kéo theo danh sách giấy dài phía sau dễ lệch chữ.
IDENTITY_COMPONENT = (
    "Người yêu cầu chứng thực xuất trình bản chính hoặc bản sao có chứng thực Giấy chứng minh nhân dân"
)
IDENTITY_COMPONENT_INDEX = 1

NO_IDENTITY_WARNING = (
    "Chưa thấy giấy tùy thân (CCCD/hộ chiếu) của người yêu cầu chứng thực — đã đính giấy đầu tiên vào dòng "
    "STT 1, cán bộ kiểm lại."
)

# Loại giấy (đã fold) được nhận là giấy tùy thân của dòng STT1. Planner bản sao chỉ chuẩn hóa CCCD/CMND về
# "Căn cước công dân"; hộ chiếu, giấy tờ xuất nhập cảnh giữ nhãn LLM nên dò thêm theo chữ.
_IDENTITY_TYPE_MARKERS = (
    "can cuoc",
    "cccd",
    "cmnd",
    "chung minh nhan dan",
    "ho chieu",
    "passport",
    "xuat nhap canh",
    "di lai quoc te",
    "giay thong hanh",
)
# Tên tài liệu chỉ dùng khi loại giấy chưa xác định: tên BẮT ĐẦU bằng loại giấy tùy thân. Không dò "chứa"
# vì tên hợp đồng có thể nhắc tới CCCD của các bên.
_IDENTITY_NAME_PREFIXES = (
    "cccd",
    "cmnd",
    "can cuoc",
    "the can cuoc",
    "giay chung nhan can cuoc",
    "chung minh nhan dan",
    "ho chieu",
    "passport",
)

# Các cờ của Handfree chứng thực bản sao để BỎ căn cước khỏi kế hoạch (căn cước chỉ dùng điền form). Ở thủ tục
# này căn cước CHÍNH LÀ giấy của dòng STT1 nên không được bỏ.
_IDENTITY_EXCLUDE_OPTIONS = ("excludeIdentityDocuments", "identityFileNames", "ownerIdentityNumbers")


def _is_identity(item: dict) -> bool:
    detected = _fold(str(item.get("detectedType") or ""))
    if detected == _fold(ban_sao._GENERIC_DOCUMENT_TYPE) or not detected:
        name = _fold(str(item.get("documentName") or ""))
        return any(name.startswith(prefix) for prefix in _IDENTITY_NAME_PREFIXES)
    return any(marker in detected for marker in _IDENTITY_TYPE_MARKERS)


def route_rows(attachments: list[dict]) -> tuple[list[dict], bool]:
    """Xếp lại dòng theo bảng của 2.000942. Trả (attachments, có_giấy_tùy_thân)."""
    if not attachments:
        return attachments, False
    primary_index = next((i for i, item in enumerate(attachments) if _is_identity(item)), None)
    has_identity = primary_index is not None
    primary_index = primary_index or 0
    ordered = [attachments[primary_index]] + [
        item for i, item in enumerate(attachments) if i != primary_index
    ]
    routed: list[dict] = []
    for position, item in enumerate(ordered):
        first = position == 0
        routed.append({
            **item,
            "componentName": IDENTITY_COMPONENT if first else (
                item.get("documentName") or item.get("detectedType") or ban_sao._GENERIC_DOCUMENT_TYPE
            ),
            "target": "existing" if first else "new",
            "componentIndex": IDENTITY_COMPONENT_INDEX if first else None,
            "needsAddComponent": not first,
        })
    return routed, has_identity


async def plan(
    files: list[FileItem],
    options: dict | None = None,
    session: dict | None = None,
) -> dict:
    """Entry point đính kèm cho cap-ban-sao-chung-thuc-tu-ban-chinh-hop-dong-giao-dich."""
    options = {
        key: value for key, value in (options or {}).items() if key not in _IDENTITY_EXCLUDE_OPTIONS
    }
    result = await ban_sao.plan(files, options=options, session=session)

    attachments, has_identity = route_rows(list(result.get("attachments") or []))
    result["attachments"] = attachments
    errors = list(result.get("errors") or [])
    if attachments and not has_identity:
        errors.append(NO_IDENTITY_WARNING)
    result["errors"] = errors

    # Trace: dòng của từng đoạn trang theo bảng mới (bản sao ghi theo bảng của nó).
    row_by_name = {
        str(item.get("documentName") or ""): (item["target"], item["componentIndex"]) for item in attachments
    }
    extracted = result.get("extracted") or {}
    for row in extracted.get("classified") or []:
        if row.get("target") == "skipped":
            continue
        target = row_by_name.get(str(row.get("documentName") or ""))
        if target:
            row["target"], row["componentIndex"] = target
    extracted["identityRowFilled"] = has_identity
    result["extracted"] = extracted
    return result
