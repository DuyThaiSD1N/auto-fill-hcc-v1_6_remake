"""Mục "Giấy tờ soạn tại quầy" trên màn chọn thủ tục của sidebar.

Chỉ tiếng Việt: công cụ của cán bộ tại quầy, không có bản dịch tiếng Mông → ẩn ở chế độ Mông
(chế độ Mông không được hiện chữ Việt).
"""

COUNTER_TOOLS_SECTION = {"title": "Giấy tờ soạn tại quầy", "note": "Không thuộc dịch vụ công"}

AUTHORIZATION_LETTER_TOOL = {
    "key": "giay-uy-quyen",
    "title": "Tạo giấy ủy quyền",
    "subtitle": "Chụp CCCD hai bên · máy tự điền vào mẫu · in ngay tại quầy",
    "icon": "✍️",
}

# Văn bản ủy quyền lĩnh lương hưu / trợ cấp BHXH vào tài khoản (Mẫu 13-HSB).
SALARY_AUTHORIZATION_TOOL = {
    "key": "uy-quyen-linh-luong",
    "title": "Uỷ quyền lĩnh lương",
    "subtitle": "Mẫu 13-HSB · chụp CCCD hai bên · nhận lương hưu, trợ cấp vào tài khoản",
    "icon": "💰",
}

# Người dùng chốt 03/12/2026: chỉ tài khoản Bắc Ninh có nút "Uỷ quyền lĩnh lương", và nút giấy ủy quyền
# cũ đổi tên thành "Uỷ quyền làm thủ tục hành chính". Tỉnh khác giữ nguyên một nút "Tạo giấy ủy quyền".
_TOOLS_THEO_TINH = {
    "bacninh": (
        {**AUTHORIZATION_LETTER_TOOL, "title": "Uỷ quyền làm thủ tục hành chính"},
        SALARY_AUTHORIZATION_TOOL,
    ),
}


def counter_tool_items(province_slug: str) -> list[dict]:
    """Các công cụ soạn tại quầy tài khoản thấy, theo tỉnh của TÀI KHOẢN."""
    tools = _TOOLS_THEO_TINH.get(str(province_slug or ""), (AUTHORIZATION_LETTER_TOOL,))
    return [dict(t) for t in tools]
