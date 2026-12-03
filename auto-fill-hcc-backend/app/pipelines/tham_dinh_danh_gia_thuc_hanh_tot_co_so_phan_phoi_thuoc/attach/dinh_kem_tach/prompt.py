"""Prompt chia giấy tờ theo trang khi TÁCH đính kèm 1.014203 (đánh giá GDP/GPP).

Khung chung của ATTP Bộ Y tế 1.013855 (``build_system_prompt``); thủ tục này chỉ khai tên hồ sơ và tiêu đề các giấy hay
gặp. Lượt chia không phân loại — dòng của từng giấy do planner không tách quyết định.
"""

from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.prompt import (  # noqa: F401
    build_system_prompt,
    build_user_prompt,
)

SYSTEM_PROMPT = build_system_prompt(
    "hồ sơ đề nghị thẩm định, đánh giá đáp ứng Thực hành tốt phân phối thuốc (GDP) / bán lẻ thuốc (GPP)",
    (
        "DANH MỤC HỒ SƠ",
        "V/v đề nghị đánh giá ... và cấp Giấy chứng nhận GDP (văn bản đề nghị)",
        "QUYẾT ĐỊNH Về việc thành lập / tổ chức lại ...",
        "HỒ SƠ TỔNG THỂ VỀ CƠ SỞ PHÂN PHỐI THUỐC, NGUYÊN LIỆU LÀM THUỐC (Mẫu số 05/GDP)",
        "BÁO CÁO Hoạt động kinh doanh, phân phối thuốc và việc duy trì đáp ứng tiêu chuẩn GDP trong 03 năm gần nhất",
        "BÁO CÁO THAY ĐỔI VỀ THỰC HÀNH TỐT PHÂN PHỐI THUỐC, NGUYÊN LIỆU LÀM THUỐC (Mẫu số 06/GDP)",
        "TÀI LIỆU KỸ THUẬT TƯƠNG ỨNG VỚI SỰ THAY ĐỔI",
    ),
)
