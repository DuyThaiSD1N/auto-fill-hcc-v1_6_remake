"""Compact schema cho thủ tục 1.011443 — Lào Cai, cổng iGate MỚI (Form.io), cấp Sở (Chi nhánh VPĐKĐĐ khu vực).

"Xóa đăng ký biện pháp bảo đảm bằng quyền sử dụng đất, tài sản gắn liền với đất". Trang nộp (crawl 09/12/2026 ở
dichvucongtest.laocai.gov.vn/vi/padsvc/apply-online/6accf91231d7ff7e9604fe17, cơ quan Chi nhánh VPĐKĐĐ khu vực Lào Cai -
Cam Đường): bước 1 "Thông tin hồ sơ" là ĐÚNG form "FORM NGUOI NOP" (Form.io _id 6916cf3c3c79b700198bc20d) như 1.011441 /
1.011442 → dùng chung bảng ô UI của chuyen_doi_md_sd_dat_igate_lao_cai. Không có eForm tờ khai riêng ("Không có thông tin
chi tiết cần cập nhật").

Dữ kiện nguồn giữ NGUYÊN schema pipeline cổng cũ (xoa_dang_ky_bien_phap_bao_dam_lao_cai) — cùng bộ khoá với
giao_thue_dat_lao_cai (ChuHoSo_* = người yêu cầu xóa ở mục 1 Phiếu 03a, NguoiNop_*, NguoiDuocUyQuyen, DanhSachCccd,
NguoiTrongGiayTo) nên mapper dùng lại mapper cổng mới của 1.115650. Ô "Ghi chú" (data[tenHoSo]) không ghi.
"""

from app.pipelines.chuyen_doi_md_sd_dat_igate_lao_cai.process.schema import UI_ALIASES, UI_COMP_BY_NAME
from app.pipelines.xoa_dang_ky_bien_phap_bao_dam_lao_cai.process.schema import (
    ALIASES,
    ALLOWED,
    COMPACT_COMP_BY_NAME,
    FIELDS,
)

__all__ = ["ALIASES", "ALLOWED", "COMPACT_COMP_BY_NAME", "FIELDS", "UI_COMP_BY_NAME", "UI_ALIASES"]
