"""Đính kèm [Lai Châu] cấp lại Giấy chứng nhận do bị mất (1.115557) — chế độ TÁCH giấy tờ theo cài đặt "Có tách hồ sơ
khi đính kèm".

Dùng lại hàm chia trang chung (``an_toan_thuc_pham…plan_tach_theo_trang``, như các thủ tục đất đai Bắc Ninh / Lâm Đồng):
OCR tệp gốc, LLM chia giấy theo trang trong một lượt (không sót trang, hai mặt CCCD là một giấy), cắt từng giấy thành PDF
con rồi chạy planner không tách trên các giấy đã cắt → Đơn Mẫu 16 → dòng 1, Giấy chứng nhận → dòng 2, mảnh trích đo →
dòng 3; Bảng 16a / trang sổ địa chính lên dòng 1 / dòng 2 khi dòng đó chưa có giấy chính, không thì cùng CCCD, Mẫu 03a,
Mẫu 09, ủy quyền vào "Giấy tờ khác". Tệp scan chung không còn đính nguyên vào cả dòng 1 lẫn dòng 2 như chế độ không tách;
tải hai bản giống nhau thì giấy của bản thứ hai trùng nội dung, không đính lần nữa. Kế hoạch đổi về tệp gốc bằng
``sourceSegments``. OCR / LLM chia giấy lỗi → chạy chế độ không tách trên tệp gốc.

Bản nén ``replaceFiles`` (tệp quá 6 MB): khung chia trang bỏ khoá này vì nó đánh số theo tệp ảo. Tệp không cắt (chỉ có
một giấy, ảnh) là chính tệp gốc → đổi khoá về chỉ số tệp gốc để extension vẫn đính bản nén. Giấy đã cắt mà vẫn quá 6 MB
không thay được bằng bản nén (extension cắt trang trên tệp gốc) → cảnh báo.
"""

from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.planner import plan_tach_theo_trang
from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.prompt import build_system_prompt
from app.process.schemas import FileItem

from ..dinh_kem_khong_tach.planner import plan as plan_without_split

SYSTEM_PROMPT = build_system_prompt(
    'hồ sơ đề nghị cấp lại Giấy chứng nhận do bị mất',
    (
        'ĐƠN ĐĂNG KÝ BIẾN ĐỘNG ĐẤT ĐAI, TÀI SẢN GẮN LIỀN VỚI ĐẤT (MẪU SỐ 16)',
        'BẢNG 16A DANH SÁCH NHỮNG NGƯỜI SỬ DỤNG ĐẤT',
        'BẢN SAO GIẤY CHỨNG NHẬN QUYỀN SỬ DỤNG ĐẤT',
        'TRANG SỔ ĐỊA CHÍNH',
        'MẢNH TRÍCH ĐO BẢN ĐỒ ĐỊA CHÍNH',
        'PHIẾU YÊU CẦU XÓA ĐĂNG KÝ BIỆN PHÁP BẢO ĐẢM (MẪU SỐ 03A)',
        'ĐƠN XIN XÁC NHẬN LẠI THỜI HẠN SỬ DỤNG ĐẤT NÔNG NGHIỆP (MẪU SỐ 09)',
    ),
    ghi_chu=(
        'Đơn Mẫu số 16 và Bảng 16a là các giấy riêng; CCCD của từng người cùng sử dụng đất là các giấy riêng. '
        'Giấy chứng nhận nhiều trang (trang sơ đồ thửa đất, trang những thay đổi sau khi cấp) là MỘT giấy.'
    ),
)


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    nen: dict[str, dict] = {}
    ao: list[FileItem] = []

    async def plan_khong_tach(virtual: list[FileItem], opts: dict | None, sess: dict | None) -> dict:
        result = await plan_without_split(virtual, opts, sess)
        nen.clear()
        nen.update(result.get("replaceFiles") or {})
        ao[:] = virtual
        return result

    result = await plan_tach_theo_trang(plan_khong_tach, SYSTEM_PROMPT, files, options, session)
    if (result.get("extracted") or {}).get("attachmentMode") != "split" or not nen:
        return result  # chia giấy lỗi: planner chạy trên tệp gốc, replaceFiles giữ nguyên
    goc = {f.dataUrl: index for index, f in enumerate(files)}
    replace: dict[str, dict] = {}
    for key, value in nen.items():
        virtual = ao[int(key)]
        if virtual.dataUrl in goc:
            replace[str(goc[virtual.dataUrl])] = value
        else:
            result.setdefault("errors", []).append(
                f"Giấy '{virtual.name}' sau khi cắt vẫn nặng quá 6 MB, cổng có thể từ chối — giảm độ phân giải bản "
                "quét rồi đính lại."
            )
    if replace:
        result["replaceFiles"] = replace
    return result
