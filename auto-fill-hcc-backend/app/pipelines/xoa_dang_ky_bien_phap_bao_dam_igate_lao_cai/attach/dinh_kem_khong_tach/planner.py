"""Đính kèm KHÔNG TÁCH cho xóa đăng ký biện pháp bảo đảm (1.011443, Lào Cai, cổng iGate mới) — cài đặt tách tắt.

Bước 2 "Thành phần hồ sơ hệ thống" (crawl 09/12/2026 ở dichvucongtest.laocai.gov.vn, Chi nhánh VPĐKĐĐ khu vực Lào Cai -
Cam Đường) là bảng 13 dòng (mat-checkbox + "Loại bản" + "Scan / Chọn tệp tin", engine FE ``attp-row``) GIỐNG NGUYÊN VĂN
bảng 13 dòng của cổng iGate Khánh Hòa cùng mã → dùng lại phân loại + ánh xạ dòng của
xoa_dang_ky_bien_phap_bao_dam_khanh_hoa/attach/dinh_kem_khong_tach:

  dòng 1 : văn bản bên nhận bảo đảm đồng ý xóa / xác nhận hợp đồng bảo đảm đã chấm dứt  -> van_ban_dong_y_xoa
  dòng 2 : Giấy chứng nhận (bản gốc), kèm trang bổ sung                               -> gcn
  dòng 3 : Phiếu yêu cầu theo Mẫu số 03a                                             -> phieu_yeu_cau (+ CCCD, giấy chưa rõ loại)
  dòng 4 : hợp đồng / văn bản chuyển giao hợp pháp tài sản bảo đảm                    -> hop_dong_chuyen_giao
  dòng 5 : hợp đồng mua tài sản đấu giá / văn bản kết quả thi hành án                 -> van_ban_dau_gia_thi_hanh_an
  dòng 7 : văn bản xác nhận giải thể pháp nhân                                        -> van_ban_giai_the
  dòng 8 : thực hiện thông qua người đại diện                                         -> authorization
  dòng 9 : bên bảo đảm / bên nhận bảo đảm gồm nhiều người                              -> Phiếu khi có từ hai bên trở lên
  dòng 12: chi nhánh / phòng giao dịch của pháp nhân là tổ chức tín dụng               -> van_ban_phap_nhan
  dòng 13: bản án, quyết định có hiệu lực của Tòa án                                  -> ban_an
  Dòng 6, 10, 11 không tự đính.

KHÁC Khánh Hòa: cổng Lào Cai tích sẵn các dòng (có ô "Chọn/Bỏ chọn tất cả") → mọi mục gửi ``untickUnplannedRows`` để FE
bỏ chọn tất cả rồi chỉ tích dòng có tệp. Cổng có nút "Thêm giấy tờ" nhưng giữ cách Khánh Hòa: CCCD / giấy không rõ loại
đính chung dòng 3 (vẫn là tệp riêng), không tạo dòng mới.
"""

from app.pipelines.xoa_dang_ky_bien_phap_bao_dam_khanh_hoa.attach.dinh_kem_khong_tach import planner as _kh
from app.process.schemas import FileItem

# Cảnh báo tệp gộp của bản Khánh Hòa nhắc tên cài đặt tách bên đó → đổi sang tên cài đặt của extension Auto Fill.
_CAI_DAT_KH = "Bật 'Có tách hồ sơ khi đính kèm'"
_CAI_DAT = "Bật cài đặt \"Tách giấy tờ\""


def _lao_cai(attachments: list[dict]) -> list[dict]:
    # Cổng tích sẵn các dòng → FE bỏ chọn tất cả rồi chỉ tích dòng được đính.
    return [{**item, "untickUnplannedRows": True} for item in attachments]


def _canh_bao(warnings: list[str]) -> list[str]:
    return [str(w).replace(_CAI_DAT_KH, _CAI_DAT) for w in warnings]


def build_plan_items(
    files: list[dict],
    ocr_results: list[dict] | None = None,
    llm_types: dict[int, list[str] | str] | None = None,
    many_parties: set[int] | None = None,
    titles: dict[int, str] | None = None,
) -> tuple[list[dict], list[str], list[dict]]:
    attachments, warnings, classified = _kh.build_plan_items(files, ocr_results, llm_types, many_parties, titles)
    return _lao_cai(attachments), _canh_bao(warnings), classified


async def plan(files: list[FileItem], options: dict | None = None, session: dict | None = None) -> dict:
    result = await _kh.plan(files, options, session)
    result["attachments"] = _lao_cai(result.get("attachments") or [])
    result["errors"] = _canh_bao(result.get("errors") or [])
    return result
