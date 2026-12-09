"""Compact schema cho thủ tục 1.011442 — Lào Cai, cổng iGate MỚI (Form.io), cấp Sở (Chi nhánh VPĐKĐĐ khu vực).

"Đăng ký thay đổi biện pháp bảo đảm bằng quyền sử dụng đất, tài sản gắn liền với đất". Trang nộp (crawl 09/12/2026 ở
dichvucongtest.laocai.gov.vn/vi/padsvc/apply-online/6accfd73d801550ceb9c44a5, cơ quan Chi nhánh VPĐKĐĐ khu vực Lào Cai -
Cam Đường): bước 1 "Thông tin hồ sơ" là ĐÚNG form "FORM NGUOI NOP" (machineName hccmauchungbgd) như 1.011441 → dùng chung
bảng ô UI của chuyen_doi_md_sd_dat_igate_lao_cai. Không có eForm tờ khai riêng ("Không có thông tin chi tiết cần cập
nhật").

Dữ kiện nguồn giữ NGUYÊN schema pipeline cổng cũ (dang_ky_thay_doi_bien_phap_bao_dam_lao_cai): chủ hồ sơ = người yêu cầu
đăng ký ở mục 1 Phiếu 02a (cá nhân hoặc tổ chức), ứng viên người nộp (CCCD, người trong giấy tờ, người được giới thiệu /
ủy quyền, khối phẳng NguoiNop_*). Ô "Ghi chú" (data[tenHoSo]) không ghi; tệp gộp nhiều giấy dùng cài đặt "Tách giấy tờ".
"""

from app.pipelines.chuyen_doi_md_sd_dat_igate_lao_cai.process.schema import UI_ALIASES, UI_COMP_BY_NAME
from app.pipelines.dang_ky_thay_doi_bien_phap_bao_dam_lao_cai.process.schema import (
    ALIASES,
    ALLOWED,
    COMPACT_COMP_BY_NAME,
    FIELDS,
)

__all__ = ["ALIASES", "ALLOWED", "COMPACT_COMP_BY_NAME", "FIELDS", "UI_COMP_BY_NAME", "UI_ALIASES"]
