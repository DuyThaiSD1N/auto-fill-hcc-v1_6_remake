"""Bảng thành phần hồ sơ cổng Bắc Ninh 1.115474 (đăng ký tài sản gắn liền với thửa đất đã cấp GCN), theo mapping +
ảnh ánh xạ đính kèm ngày 14/12/2026: 8 thành phần, mỗi thành phần có hai dòng con Bản chính (số lượng 1) / Bản sao (số
lượng 0, không đính); cổng không tick sẵn dòng nào. FE (attachBacNinhByPlan) khớp thành phần theo MÃ TP-H05 in ở dòng
tiêu đề, tick ô chọn rồi gán tệp vào dòng ``slotKey``.

Dòng không có giấy (thiết kế trên đất nông nghiệp, gia hạn sở hữu nhà ở nước ngoài, văn bản đại diện…) không tick.
CCCD / giấy khác → "File đính kèm khác".
"""

# (nhãn, mã TP-H05 | None = File đính kèm khác, dòng, mô tả cho LLM)
CATALOG: list[tuple[str, str | None, str, str]] = [
    ("don_18", "TP-H05.000026", "banChinh",
     "Đơn đăng ký biến động đất đai, tài sản gắn liền với đất (Mẫu số 18), GỒM CẢ trang \"Hướng dẫn kê khai đơn\" và "
     "trang \"XÁC NHẬN CỦA ỦY BAN NHÂN DÂN CẤP XÃ\" đi kèm."),
    ("gcn", "TP-H05.000040", "banChinh",
     "Giấy chứng nhận quyền sử dụng đất / quyền sở hữu tài sản gắn liền với đất đã cấp, gồm mọi trang: bìa, trang "
     "chứng nhận, sơ đồ thửa, 'Những thay đổi sau khi cấp'."),
    ("giay_to_tai_san", "TP-H05.000107.S", "banChinh",
     "Giấy tờ về quyền sở hữu nhà ở / công trình xây dựng theo Điều 148, 149 Luật Đất đai: Giấy phép xây dựng (GỒM "
     "CẢ trang 'Chủ đầu tư phải thực hiện…' và BẢN VẼ kèm theo giấy phép), hợp đồng mua bán / tặng cho nhà ở, giấy tờ "
     "về giao, bán nhà, bản án / quyết định về sở hữu nhà ở…"),
    ("so_do_nha", "TP-H05.000108.S", "banChinh",
     "Sơ đồ nhà ở, công trình xây dựng (do đơn vị đo đạc / Chi nhánh văn phòng đăng ký đất đai lập)."),
    ("thiet_ke_dat_nn", "TP-H05.000109.S", "banChinh",
     "Hồ sơ thiết kế xây dựng công trình trên đất nông nghiệp (công trình phục vụ sản xuất nông nghiệp)."),
    ("gia_han_so_huu", "TP-H05.000110.S", "banChinh",
     "Văn bản chấp thuận gia hạn thời hạn sở hữu nhà ở của tổ chức nước ngoài, cá nhân nước ngoài."),
    ("trich_do", "TP-H05.000045", "banChinh",
     "Mảnh trích đo bản đồ địa chính thửa đất (bảng tọa độ đỉnh thửa, thông tin thửa sau đo đạc)."),
    ("dai_dien", "TP-H05.000046", "banChinh",
     "Văn bản về việc đại diện: giấy ủy quyền / hợp đồng ủy quyền / văn bản ủy quyền (GỒM CẢ trang lời chứng chứng "
     "thực đi kèm), giấy giới thiệu, văn bản cử người đại diện."),
    # --- không có dòng riêng → "File đính kèm khác" ---
    ("cccd", None, "banChinh", "Căn cước công dân / CMND / thẻ căn cước / hộ chiếu."),
    ("khac", None, "banChinh", "Giấy tờ khác hoặc không xác định được loại."),
]

LABELS = [label for label, _, _, _ in CATALOG]
_BY_LABEL = {label: (code, slot) for label, code, slot, _ in CATALOG}

_DISPLAY = {
    "don_18": "Đơn đăng ký biến động Mẫu số 18",
    "gcn": "Giấy chứng nhận đã cấp",
    "giay_to_tai_san": "Giấy tờ về quyền sở hữu tài sản",
    "so_do_nha": "Sơ đồ nhà ở công trình xây dựng",
    "thiet_ke_dat_nn": "Hồ sơ thiết kế công trình trên đất nông nghiệp",
    "gia_han_so_huu": "Văn bản chấp thuận gia hạn sở hữu nhà ở",
    "trich_do": "Mảnh trích đo bản đồ địa chính",
    "dai_dien": "Văn bản về việc đại diện",
    "cccd": "Căn cước công dân",
    "khac": "Giấy tờ kèm theo hồ sơ",
}


def normalize(label) -> str:
    text = str(label or "").strip().lower()
    return text if text in _BY_LABEL else "khac"


def is_supplementary(label: str) -> bool:
    return _BY_LABEL.get(label, (None, ""))[0] is None


def resolve(label: str) -> tuple[str, str, str]:
    """Nhãn → (target, componentName = mã TP-H05 | "", slotKey)."""
    code, slot = _BY_LABEL.get(label, (None, "banChinh"))
    if not code:
        return "supplementary", "", "banChinh"
    return "existing", code, slot


def display_name(label: str) -> str:
    return _DISPLAY.get(label, _DISPLAY["khac"])


def llm_options() -> str:
    return "\n".join(f"- {label}: {desc}" for label, _, _, desc in CATALOG)
