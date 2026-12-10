"""Đính kèm chấp thuận thay đổi nội dung giấy phép xuất bản bản tin (1.009386) — chế độ TÁCH giấy tờ (cài đặt "Tách giấy
tờ" bật).

Dùng lại hàm chia trang chung của các thủ tục cổng Bộ (``an_toan_thuc_pham…plan_tach_theo_trang``): OCR tệp gốc, LLM
chia giấy theo trang trong một lượt (không sót trang, hai mặt CCCD là một giấy), cắt từng giấy thành PDF con rồi chạy
planner không tách trên các giấy đã cắt → Văn bản đề nghị dòng 1; mẫu trình bày tên gọi (thuyết minh + bìa một + bìa cuối)
dòng 2; danh mục, quyết định giao nhiệm vụ, văn bằng dòng 3 (mỗi giấy một tệp mang tên giấy của bước chia trang, vd
"Bằng thạc sĩ"). Kế hoạch đổi về tệp gốc bằng ``sourceSegments``. OCR / LLM chia giấy lỗi → chạy chế độ không tách trên tệp gốc.
"""

from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.planner import (
    dat_ten_theo_giay,
    plan_tach_theo_trang,
    ten_giay_de_doc,
)
from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.prompt import build_system_prompt
from app.process.schemas import FileItem

from ..dinh_kem_khong_tach.planner import ROW_CHUNG_MINH
from ..dinh_kem_khong_tach.planner import plan as plan_without_split

SYSTEM_PROMPT = build_system_prompt(
    "hồ sơ đề nghị chấp thuận thay đổi nội dung ghi trong giấy phép xuất bản bản tin",
    (
        "V/v ĐỀ NGHỊ CHẤP THUẬN THAY ĐỔI NỘI DUNG GHI TRONG GIẤY PHÉP XUẤT BẢN BẢN TIN (công văn)",
        "MẪU TRÌNH BÀY TÊN GỌI BẢN TIN",
        "DANH MỤC TÀI LIỆU CHỨNG MINH ĐÁP ỨNG ĐIỀU KIỆN",
        "QUYẾT ĐỊNH về việc giao nhiệm vụ chịu trách nhiệm xuất bản bản tin",
        "BẰNG THẠC SĨ / BẰNG KỸ SƯ / BẰNG CỬ NHÂN",
        "CĂN CƯỚC CÔNG DÂN",
    ),
    ghi_chu=(
        "Công văn đề nghị dài nhiều trang (bảng nội dung thay đổi, người chịu trách nhiệm, hồ sơ kèm theo, trang ký) là "
        "MỘT giấy. Mẫu trình bày tên gọi bản tin gồm trang thuyết minh + trang bìa một + trang bìa cuối (chữ \"BẢN TIN\", "
        "tên bản tin, khung thông tin xuất bản) là MỘT giấy — trang bìa không mở giấy mới."
    ),
)


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    result = await plan_tach_theo_trang(plan_without_split, SYSTEM_PROMPT, files, options, session)
    # Dòng 3 nhận nhiều giấy (danh mục, quyết định, từng văn bằng) → mỗi giấy đã cắt mang tên giấy thay cho "Tài liệu
    # chứng minh điều kiện 2, 3…"; dòng 1, 2 giữ tên planner.
    return dat_ten_theo_giay(result, ten_giay_de_doc, giu_ten=lambda item: item.get("slotIndex") != ROW_CHUNG_MINH)
