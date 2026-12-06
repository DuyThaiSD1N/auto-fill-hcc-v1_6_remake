"""Prompt LLM liệt kê giấy tờ trong từng tệp — chế độ KHÔNG tách, "Cấp giấy xác nhận thân nhân của người có công"
(1.010833). Loại giấy lấy nguyên khối của prompt chế độ tách."""

from app.pipelines.chia_tach_sap_nhap_hop_nhat_hoi_cap_tinh.attach.dinh_kem_khong_tach.prompt import (
    build_system_prompt,
    build_user_prompt,
)

from ..dinh_kem_tach import prompt as split_prompt

__all__ = ["SYSTEM_PROMPT", "build_user_prompt"]

SYSTEM_PROMPT = build_system_prompt(
    "Cấp giấy xác nhận thân nhân của người có công",
    split_prompt.SYSTEM_PROMPT,
    '{"documents":[{"index":0,"docTypes":["giay_chung_nhan_ncc"]},{"index":1,"docTypes":["giay_xac_nhan_than_nhan"]},'
    '{"index":2,"docTypes":["cccd"]},'
    '{"index":3,"docTypes":["giay_chung_nhan_ncc","giay_xac_nhan_than_nhan","cccd"]}]}',
    ten_giay=True,
)
