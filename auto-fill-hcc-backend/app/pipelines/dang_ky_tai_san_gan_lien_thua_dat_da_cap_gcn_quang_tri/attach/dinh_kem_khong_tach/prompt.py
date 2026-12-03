"""Prompt LLM-first liệt kê giấy tờ trong từng file — đăng ký tài sản gắn liền với thửa đất đã cấp GCN (Quảng Trị,
1.013995). Định nghĩa loại giấy dùng lại của bản Khánh Hòa cùng mã (cùng thành phần hồ sơ quốc gia)."""

from app.pipelines.dang_ky_tai_san_gan_lien_thua_dat_da_cap_gcn_khanh_hoa.attach.prompt import (  # noqa: F401
    build_user_prompt,
)
from app.pipelines.dang_ky_tai_san_gan_lien_thua_dat_da_cap_gcn_khanh_hoa.attach.prompt import (
    SYSTEM_PROMPT as _KHANH_HOA_PROMPT,
)

SYSTEM_PROMPT = _KHANH_HOA_PROMPT.replace("(cổng dịch vụ công tỉnh Khánh Hòa)", "(cổng dịch vụ công tỉnh Quảng Trị)")
