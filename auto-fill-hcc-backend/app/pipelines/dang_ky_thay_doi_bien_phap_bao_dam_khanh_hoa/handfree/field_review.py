"""Bổ sung ô còn trống trên tờ khai đăng ký thay đổi biện pháp bảo đảm bằng QSDĐ (1.011442) — cổng iGate Khánh Hòa (cùng
template Form.io ba khối với đăng ký tài sản Khánh Hòa)."""

from app.pipelines.dang_ky_tai_san_gan_lien_thua_dat_da_cap_gcn_khanh_hoa.handfree.field_review import NO_ASK  # noqa: F401

PROCEDURE_KEYS = ("dang-ky-thay-doi-bien-phap-bao-dam-khanh-hoa",)

# Cổng đánh dấu ô bắt buộc trên component (class "required") và báo lỗi dưới ô sau khi bấm Tiếp tục — extension đọc thẳng
# các dấu đó nên không khai thêm tên ô.
REQUIRED = ()
