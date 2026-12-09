"""Đính kèm KHÔNG TÁCH cho đăng ký biện pháp bảo đảm (1.011441, Lào Cai, cổng iGate mới) — cài đặt tách tắt.

Bước 2 "Thành phần hồ sơ hệ thống" (crawl 09/12/2026 ở dichvucongtest.laocai.gov.vn, Chi nhánh VPĐKĐĐ khu vực Lào Cai -
Cam Đường) là bảng 20 dòng (mat-checkbox + "Loại bản" + "Scan / Chọn tệp tin", engine FE ``attp-row``) GIỐNG NGUYÊN VĂN
bảng 20 dòng của cổng iGate Khánh Hòa cùng mã → dùng lại phân loại + ánh xạ dòng của
dang_ky_bien_phap_bao_dam_khanh_hoa/attach/dinh_kem_khong_tach:

  dòng 1 : Giấy chứng nhận (bản gốc), trừ trường hợp khoản 2 Điều 35            -> gcn
  dòng 14: Phiếu yêu cầu theo Mẫu số 01a                                       -> phieu_yeu_cau (+ CCCD, giấy chưa rõ loại)
  dòng 15: Hợp đồng bảo đảm (kèm lời chứng) + biên bản xác định giá trị TSBĐ    -> hop_dong_the_chap, bien_ban_dinh_gia
  dòng 17: văn bản pháp nhân giao nhiệm vụ cho chi nhánh                        -> van_ban_phap_nhan
  dòng 18: bên bảo đảm / bên nhận bảo đảm gồm nhiều người                       -> Phiếu khi có từ hai bên trở lên
  dòng 19: thực hiện thông qua người đại diện                                   -> authorization
  Dòng 2–13, 16, 20 (dự án, tài sản hình thành trong tương lai, miễn phí…) không áp dụng.

KHÁC Khánh Hòa: cổng Lào Cai TÍCH SẴN cả 20 dòng (có ô "Chọn/Bỏ chọn tất cả") → mọi mục gửi ``untickUnplannedRows`` để
FE bỏ chọn tất cả rồi chỉ tích dòng có tệp. Cổng có nút "Thêm giấy tờ" nhưng giữ cách Khánh Hòa: CCCD / giấy không rõ
loại đính chung dòng 14 (vẫn là tệp riêng), không tạo dòng mới.
"""

from app.pipelines.dang_ky_bien_phap_bao_dam_khanh_hoa.attach.dinh_kem_khong_tach import planner as _kh
from app.process.schemas import FileItem

# Cảnh báo tệp gộp của bản Khánh Hòa nhắc tên cài đặt tách bên đó → đổi sang tên cài đặt của extension Auto Fill.
_CAI_DAT_KH = "Bật 'Có tách hồ sơ khi đính kèm'"
_CAI_DAT = "Bật cài đặt \"Tách giấy tờ\""


def _lao_cai(attachments: list[dict]) -> list[dict]:
    # Cổng tích sẵn mọi dòng → FE bỏ chọn tất cả rồi chỉ tích dòng được đính.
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
