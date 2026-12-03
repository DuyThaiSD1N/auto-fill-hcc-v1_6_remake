"""Đính kèm 3 thủ tục [Lào Cai] chấp thuận / điều chỉnh chủ trương đầu tư — chế độ TÁCH giấy tờ theo cài đặt "Có tách
hồ sơ khi đính kèm".

Dùng lại hàm chia trang chung của các thủ tục cổng Bộ (``an_toan_thuc_pham…plan_tach_theo_trang``): OCR tệp gốc, LLM
chia giấy theo trang trong một lượt (không sót trang), cắt từng giấy thành PDF con rồi chạy planner không tách trên các
giấy đã cắt → văn bản đề nghị luôn vào dòng chính, mỗi dòng tối đa 5 tệp, phần tràn sang "Giấy tờ khác" có tên giấy
(1.009759, 1.009646) hoặc các dòng cùng hồ sơ đề nghị (1.009645). Tệp ở dòng cố định mang tên giấy của bước chia trang.

1.009645 không có "Giấy tờ khác" (sức chứa 4 dòng × 5 tệp): tách ra nhiều giấy hơn sức chứa thì có giấy phải đính tay →
quay về đính NGUYÊN tệp như chế độ không tách (một tệp gộp vẫn vào dòng chính) kèm cảnh báo. OCR / LLM chia giấy lỗi →
chạy chế độ không tách trên tệp gốc.
"""

from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.planner import dat_ten_theo_giay, plan_tach_theo_trang
from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.prompt import build_system_prompt
from app.process.schemas import FileItem

from ..dinh_kem_khong_tach import planner as khong_tach

SYSTEM_PROMPT = build_system_prompt(
    "hồ sơ đề nghị chấp thuận / điều chỉnh chủ trương đầu tư, điều chỉnh dự án đầu tư",
    (
        "VĂN BẢN ĐỀ NGHỊ THỰC HIỆN DỰ ÁN ĐẦU TƯ / VĂN BẢN ĐỀ NGHỊ ĐIỀU CHỈNH DỰ ÁN ĐẦU TƯ",
        "ĐỀ XUẤT DỰ ÁN ĐẦU TƯ",
        "BÁO CÁO TÌNH HÌNH TRIỂN KHAI DỰ ÁN ĐẦU TƯ",
        "BÁO CÁO NGHIÊN CỨU TIỀN KHẢ THI",
        "BÁO CÁO TÀI CHÍNH",
        "GIẤY CHỨNG NHẬN ĐĂNG KÝ DOANH NGHIỆP",
        "QUYẾT ĐỊNH CHẤP THUẬN CHỦ TRƯƠNG ĐẦU TƯ",
        "VĂN BẢN CAM KẾT HỖ TRỢ TÀI CHÍNH",
    ),
    ghi_chu=(
        "Báo cáo / đề xuất dự án nhiều trang (kể cả bảng biểu, phụ lục, bản vẽ đi kèm) là MỘT giấy; quyết định / công "
        "văn kèm phụ lục là MỘT giấy."
    ),
)

_HET_CHO = "Hết chỗ đính"


def _dat_ten_dong_co_dinh(result: dict) -> dict:
    """Mục ở dòng cố định đang mang tên tệp (đoạn cắt "bo_trang_3") → tên giấy của bước chia trang. Mục "Giấy tờ khác"
    giữ tên LLM đặt cho từng giấy (tên đó cũng là chữ gõ vào ô "Tên giấy tờ")."""
    co_dinh = [i for i in result.get("attachments") or [] if i.get("target") != "new"]
    dat_ten_theo_giay({"attachments": co_dinh, "extracted": result.get("extracted") or {}},
                      khong_tach._clean_document_name)
    return result


async def _tach(plan_fn, files: list[FileItem], options: dict | None, session: dict | None) -> dict:
    result = await plan_tach_theo_trang(plan_fn, SYSTEM_PROMPT, files, options, session)
    if any(str(e).startswith(_HET_CHO) for e in result.get("errors") or []):
        so_giay = len((result.get("extracted") or {}).get("tachGiayTo") or [])
        fallback = await plan_fn(files, options, session)
        fallback["errors"] = [
            f"attachment_agent (tách): tách ra {so_giay} giấy vượt sức chứa của cổng (mỗi dòng tối đa "
            f"{khong_tach.MAX_FILES_PER_ROW} tệp, không có \"Giấy tờ khác\") — đính nguyên tệp.",
            *(fallback.get("errors") or []),
        ]
        return fallback
    return _dat_ten_dong_co_dinh(result)


async def plan_dieu_chinh_bql(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    return await _tach(khong_tach.plan_dieu_chinh_bql, files, options, session)


async def plan_dieu_chinh_ubnd(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    return await _tach(khong_tach.plan_dieu_chinh_ubnd, files, options, session)


async def plan_chap_thuan_ubnd(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    return await _tach(khong_tach.plan_chap_thuan_ubnd, files, options, session)
