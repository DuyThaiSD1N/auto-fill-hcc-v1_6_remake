"""Đính kèm [Tuyên Quang] đăng ký đất đai, cấp GCN lần đầu (1.013978, ba form) — chế độ TÁCH giấy tờ theo cài đặt "Có
tách hồ sơ khi đính kèm".

Dùng lại hàm chia trang chung (``an_toan_thuc_pham…plan_tach_theo_trang``, như các thủ tục đất đai Bắc Ninh / Lâm Đồng):
OCR tệp gốc, LLM chia giấy theo trang trong một lượt (không sót trang, hai mặt CCCD là một giấy), cắt từng giấy thành PDF
con rồi chạy planner không tách trên các giấy đã cắt → Đơn + CCCD + giấy khai sinh → dòng 16, giấy chuyển quyền → dòng 4,
trích đo → dòng 10, tờ khai thuế / chứng từ tài chính → dòng 1… thay vì đính nguyên tệp gộp ở dòng của giấy chính. Kế
hoạch đổi về tệp gốc bằng ``sourceSegments``. OCR / LLM chia giấy lỗi → chạy chế độ không tách trên tệp gốc.

Bản chưa ký số có bản ký số cùng tên ("DON.pdf" + "DON.signed.pdf") nhận theo TÊN tệp gốc — giấy đã cắt mang tên khác
nên planner không nhận ra nữa → bỏ bản chưa ký số TRƯỚC khi chia trang (không OCR, không đính), rồi đổi chỉ số tệp trong
kế hoạch về danh sách gốc.
"""

from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.planner import plan_tach_theo_trang
from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.prompt import build_system_prompt
from app.process.schemas import FileItem

from ...process.runner import unsigned_copies
from ..dinh_kem_khong_tach.planner import plan as plan_without_split

SYSTEM_PROMPT = build_system_prompt(
    'hồ sơ đăng ký đất đai, tài sản gắn liền với đất, cấp Giấy chứng nhận lần đầu',
    (
        'ĐƠN ĐĂNG KÝ ĐẤT ĐAI, TÀI SẢN GẮN LIỀN VỚI ĐẤT (MẪU SỐ 15)',
        'TỜ KHAI LỆ PHÍ TRƯỚC BẠ / TỜ KHAI THUẾ THU NHẬP CÁ NHÂN',
        'GIẤY TỜ CHUYỂN NHƯỢNG QUYỀN SỬ DỤNG ĐẤT',
        'ĐƠN XIN LÀM NHÀ',
        'GIẤY KHAI SINH',
        'GIẤY TỜ VỀ QUYỀN SỬ DỤNG ĐẤT (ĐIỀU 137 LUẬT ĐẤT ĐAI)',
        'MẢNH TRÍCH ĐO BẢN ĐỒ ĐỊA CHÍNH / PHIẾU ĐO ĐẠC',
        'BẢN MÔ TẢ RANH GIỚI, MỐC GIỚI THỬA ĐẤT',
        'VĂN BẢN ỦY QUYỀN',
    ),
    ghi_chu=(
        'Đơn Mẫu số 15 và các tờ khai thuế, lệ phí quét chung là các giấy riêng. Phiếu đo đạc, bản mô tả ranh giới, '
        'mảnh trích đo là các giấy riêng.'
    ),
)


def _ve_chi_so_goc(result: dict, giu: list[int]) -> None:
    """Chỉ số tệp trong kế hoạch (theo danh sách đã bỏ bản chưa ký số) → chỉ số trong danh sách gốc."""
    for item in result.get("attachments") or []:
        item["fileIndex"] = giu[int(item["fileIndex"])]
        if item.get("sourceFileIndexes"):
            item["sourceFileIndexes"] = [giu[int(i)] for i in item["sourceFileIndexes"]]
        for segment in item.get("sourceSegments") or []:
            segment["fileIndex"] = giu[int(segment["fileIndex"])]


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    twins = unsigned_copies([{"name": f.name, "type": f.type} for f in files])
    if not twins:
        return await plan_tach_theo_trang(plan_without_split, SYSTEM_PROMPT, files, options, session)
    giu = [index for index in range(len(files)) if index not in twins]
    result = await plan_tach_theo_trang(plan_without_split, SYSTEM_PROMPT, [files[i] for i in giu], options, session)
    _ve_chi_so_goc(result, giu)
    result["extracted"] = {**(result.get("extracted") or {}), "documents": [f.name for f in files]}
    result["errors"] = [
        *(result.get("errors") or []),
        *(f"'{files[i].name}' trùng bản ký số '{files[j].name}' — không đính lại, chỉ đính bản ký số."
          for i, j in sorted(twins.items())),
    ]
    return result
