"""Prompt LLM liệt kê giấy tờ trong từng tệp — chế độ KHÔNG tách, "Giải quyết chế độ trợ cấp ưu đãi đối với thân nhân
liệt sĩ" (1.010801). Loại giấy lấy nguyên khối của prompt chế độ tách."""

from app.pipelines.chia_tach_sap_nhap_hop_nhat_hoi_cap_tinh.attach.dinh_kem_khong_tach.prompt import (
    build_system_prompt,
    build_user_prompt,
)

from ..dinh_kem_tach import prompt as split_prompt

__all__ = ["SYSTEM_PROMPT", "build_user_prompt"]

SYSTEM_PROMPT = build_system_prompt(
    "Giải quyết chế độ trợ cấp ưu đãi đối với thân nhân liệt sĩ",
    split_prompt.SYSTEM_PROMPT,
    '{"documents":[{"index":0,"docTypes":["ban_khai"]},{"index":1,"docTypes":["bang_tqgc"]},'
    '{"index":2,"docTypes":["van_ban_dong_thuan"]},'
    '{"index":3,"docTypes":["ban_khai","bang_tqgc","van_ban_dong_thuan","giay_khai_sinh"]}]}',
    ten_giay=True,
)
