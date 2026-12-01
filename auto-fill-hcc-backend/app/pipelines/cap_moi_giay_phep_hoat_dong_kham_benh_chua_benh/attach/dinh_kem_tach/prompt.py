"""Prompt chia giấy tờ theo trang khi TÁCH đính kèm cấp mới giấy phép hoạt động cơ sở khám bệnh, chữa bệnh (1.012278).

Khung chung của ATTP Bộ Y tế 1.013855 (``build_system_prompt``); thủ tục này chỉ khai tên hồ sơ và tiêu đề các giấy hay
gặp. Lượt chia không phân loại — dòng của từng giấy do planner không tách quyết định.
"""

from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.prompt import (  # noqa: F401
    build_system_prompt,
    build_user_prompt,
)

SYSTEM_PROMPT = build_system_prompt(
    "hồ sơ đề nghị cấp mới giấy phép hoạt động cơ sở khám bệnh, chữa bệnh",
    (
        "ĐƠN ĐỀ NGHỊ (MẪU 02 PHỤ LỤC II)",
        "QUYẾT ĐỊNH THÀNH LẬP / GIẤY CHỨNG NHẬN ĐĂNG KÝ DOANH NGHIỆP",
        "GIẤY PHÉP HÀNH NGHỀ / CHỨNG CHỈ HÀNH NGHỀ",
        "GIẤY XÁC NHẬN QUÁ TRÌNH HÀNH NGHỀ (MẪU 11)",
        "BẢN KÊ KHAI CƠ SỞ VẬT CHẤT, THIẾT BỊ Y TẾ (MẪU 08)",
        "DANH SÁCH ĐĂNG KÝ NGƯỜI HÀNH NGHỀ (MẪU 01)",
        "DANH MỤC CHUYÊN MÔN KỸ THUẬT",
        "VĂN BẰNG, CHỨNG CHỈ ĐÀO TẠO",
    ),
)
