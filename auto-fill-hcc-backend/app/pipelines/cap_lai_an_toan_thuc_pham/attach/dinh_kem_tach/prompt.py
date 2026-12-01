"""Prompt chia giấy tờ theo trang khi TÁCH đính kèm cấp lại GCN cơ sở đủ điều kiện an toàn thực phẩm (Bộ Công Thương, 2.000535).

Khung chung của ATTP Bộ Y tế 1.013855 (``build_system_prompt``); thủ tục này chỉ khai tên hồ sơ và tiêu đề các giấy hay
gặp. Lượt chia không phân loại — dòng của từng giấy do planner không tách quyết định.
"""

from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.prompt import (  # noqa: F401
    build_system_prompt,
    build_user_prompt,
)

SYSTEM_PROMPT = build_system_prompt(
    "hồ sơ đề nghị cấp lại Giấy chứng nhận cơ sở đủ điều kiện an toàn thực phẩm",
    (
        "ĐƠN ĐỀ NGHỊ CẤP LẠI GIẤY CHỨNG NHẬN",
        "GIẤY CHỨNG NHẬN CƠ SỞ ĐỦ ĐIỀU KIỆN AN TOÀN THỰC PHẨM ĐÃ ĐƯỢC CẤP",
        "BẢN THUYẾT MINH VỀ CƠ SỞ VẬT CHẤT",
        "GIẤY XÁC NHẬN ĐÃ ĐƯỢC TẬP HUẤN KIẾN THỨC AN TOÀN THỰC PHẨM",
        "DANH SÁCH TỔNG HỢP ĐỦ SỨC KHỎE",
        "GIẤY CHỨNG NHẬN ĐĂNG KÝ KINH DOANH / DOANH NGHIỆP",
    ),
)
