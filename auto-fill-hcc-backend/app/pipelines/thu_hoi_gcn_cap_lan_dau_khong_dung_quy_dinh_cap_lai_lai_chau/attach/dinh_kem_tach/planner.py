"""Đính kèm 1.115586 (Lai Châu) — chế độ TÁCH giấy tờ (cài đặt "Tách giấy tờ" bật, ``splitDocuments is True``).

Dùng lại hàm chia trang chung (``an_toan_thuc_pham…plan_tach_theo_trang``, như 1.115557 cùng cổng): OCR tệp gốc, LLM chia
giấy theo trang trong MỘT lượt (không sót trang, hai mặt CCCD là một giấy), cắt từng giấy thành PDF con rồi chạy planner
không tách trên các giấy đã cắt → Giấy chứng nhận → dòng 1, Đơn đề nghị → dòng 2; Giấy ủy quyền (kèm trang lời chứng
thực ngay sau nó — cùng một giấy), Bảng tổng hợp áp giá đền bù, CCCD và giấy khác vào "Giấy tờ khác" (đúng các dòng file
mapping ghi "để trống — không tách"). Kế hoạch đổi về tệp gốc bằng ``sourceSegments``. OCR / LLM chia giấy lỗi → chạy chế
độ không tách trên tệp gốc.

Bản nén ``replaceFiles`` (tệp quá 6 MB): khung chia trang bỏ khoá này vì nó đánh số theo tệp ảo. Tệp không cắt là chính tệp
gốc → đổi khoá về chỉ số tệp gốc; giấy đã cắt mà vẫn quá 6 MB không thay được bằng bản nén → cảnh báo (như 1.115557).
"""

from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.planner import plan_tach_theo_trang
from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.prompt import build_system_prompt
from app.process.schemas import FileItem

from ..dinh_kem_khong_tach.planner import plan as plan_without_split

SYSTEM_PROMPT = build_system_prompt(
    "hồ sơ đề nghị thu hồi Giấy chứng nhận đã cấp lần đầu không đúng quy định để cấp lại",
    (
        "GIẤY CHỨNG NHẬN QUYỀN SỬ DỤNG ĐẤT, QUYỀN SỞ HỮU NHÀ Ở VÀ TÀI SẢN KHÁC GẮN LIỀN VỚI ĐẤT",
        "ĐƠN ĐỀ NGHỊ (V/V THU HỒI GIẤY CHỨNG NHẬN QUYỀN SỬ DỤNG ĐẤT)",
        "BẢNG TỔNG HỢP ÁP GIÁ ĐỀN BÙ",
        "GIẤY ỦY QUYỀN",
        "LỜI CHỨNG CHỨNG THỰC CHỮ KÝ",
    ),
    ghi_chu=(
        "Giấy chứng nhận nhiều trang (bìa + mục I, IV; trang thửa đất + sơ đồ, có khi in ngược chiều) là MỘT giấy. "
        "Trang \"Lời chứng chứng thực chữ ký\" đứng ngay sau Giấy ủy quyền là phần của Giấy ủy quyền đó (cùng một giấy)."
    ),
)


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    # Extension không cắt được trang (trợ lý bản cũ) → đính nguyên tệp, không chia.
    if (options or {}).get("supportsSourceSegments") is False:
        return await plan_without_split(files, options, session)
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
