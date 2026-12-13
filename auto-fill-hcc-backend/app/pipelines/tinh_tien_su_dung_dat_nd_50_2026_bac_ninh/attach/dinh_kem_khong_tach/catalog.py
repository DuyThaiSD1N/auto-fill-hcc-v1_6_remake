"""Thành phần hồ sơ cổng Bắc Ninh 1.115148 (tính hoặc tính lại tiền sử dụng đất, NĐ 50/2026), theo ảnh ánh xạ đính kèm
ngày 11/12/2026: MỘT thành phần "TP-G12.00011111 Văn bản đề nghị tính hoặc tính lại tiền sử dụng đất" với hai dòng con
Bản chính (số lượng 1) / Bản sao (số lượng 0, không đính). FE (attachBacNinhByPlan) khớp thành phần theo MÃ in ở dòng
tiêu đề (substring đã fold), tick ô chọn rồi gán tệp vào dòng ``slotKey``.

Giấy tờ kèm theo (mục VI của Văn bản: Giấy chứng nhận, quyết định giao đất / chuyển mục đích, thông báo nộp tiền, chứng
từ nộp tiền), Giấy ủy quyền, CCCD, giấy khác → "File đính kèm khác".
"""

MA_VAN_BAN = "TP-G12.00011111"

# (nhãn, mã thành phần | None = File đính kèm khác, dòng, mô tả cho LLM)
CATALOG: list[tuple[str, str | None, str, str]] = [
    ("van_ban_de_nghi", MA_VAN_BAN, "banChinh",
     "Văn bản đề nghị tính hoặc tính lại tiền sử dụng đất (khoản 2 Điều 12 Nghị định 50/2026/NĐ-CP): các mục I. Thông tin "
     "người sử dụng đất (người đề nghị), II. Thông tin thửa đất, III. Trường hợp đề nghị, IV. Nội dung đề nghị, V. Cam "
     "kết, VI. Tài liệu kèm theo, chữ ký NGƯỜI ĐỀ NGHỊ — mọi trang là MỘT giấy. Tệp scan chung cả bộ mà có văn bản này "
     "→ xếp vào đây."),
    # --- không có dòng riêng → "File đính kèm khác" ---
    ("gcn", None, "banChinh",
     "Giấy chứng nhận quyền sử dụng đất / quyền sở hữu nhà ở và tài sản khác gắn liền với đất (bìa, trang chứng nhận, "
     "sơ đồ thửa, trang thay đổi)."),
    ("quyet_dinh", None, "banChinh",
     "Quyết định của UBND giao đất / cho thuê đất / cho phép chuyển mục đích sử dụng đất / công nhận quyền sử dụng đất."),
    ("thong_bao_nop_tien", None, "banChinh",
     "Thông báo nộp tiền sử dụng đất của cơ quan thuế (Thuế cơ sở / Chi cục Thuế)."),
    ("chung_tu_nop_tien", None, "banChinh",
     "Chứng từ / giấy nộp tiền vào ngân sách nhà nước, biên lai, ủy nhiệm chi nộp tiền sử dụng đất."),
    ("uy_quyen", None, "banChinh",
     "Giấy ủy quyền / hợp đồng ủy quyền / văn bản ủy quyền, GỒM CẢ trang lời chứng chứng thực chữ ký đi kèm."),
    ("cccd", None, "banChinh", "Căn cước công dân / CMND / thẻ căn cước / hộ chiếu."),
    ("khac", None, "banChinh", "Giấy tờ khác hoặc không xác định được loại."),
]

LABELS = [label for label, _, _, _ in CATALOG]
_BY_LABEL = {label: (code, slot) for label, code, slot, _ in CATALOG}

_DISPLAY = {
    "van_ban_de_nghi": "Văn bản đề nghị tính lại tiền sử dụng đất",
    "gcn": "Giấy chứng nhận quyền sử dụng đất",
    "quyet_dinh": "Quyết định giao đất chuyển mục đích",
    "thong_bao_nop_tien": "Thông báo nộp tiền sử dụng đất",
    "chung_tu_nop_tien": "Chứng từ nộp tiền sử dụng đất",
    "uy_quyen": "Giấy ủy quyền",
    "cccd": "Căn cước công dân",
    "khac": "Giấy tờ kèm theo hồ sơ",
}


def is_valid(label: str) -> bool:
    return label in _BY_LABEL


def resolve(label: str) -> tuple[str, str, str]:
    """Nhãn → (target, componentName, slotKey)."""
    code, slot = _BY_LABEL.get(label, (None, "banChinh"))
    if code:
        return ("existing", code, slot)
    return ("supplementary", "", slot)


def display_name(label: str) -> str:
    return _DISPLAY.get(label, "Giấy tờ kèm theo hồ sơ")


def llm_options() -> str:
    return "\n".join(f"- {label}: {desc}" for label, _, _, desc in CATALOG)
