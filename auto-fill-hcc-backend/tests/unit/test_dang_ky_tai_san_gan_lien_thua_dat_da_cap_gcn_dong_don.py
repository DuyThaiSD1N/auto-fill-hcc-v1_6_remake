"""Dòng 1 (Đơn đăng ký biến động) của cổng Đà Nẵng đổi tên theo mẫu mới; FE khớp componentName là chuỗi con đã bỏ dấu
→ tên dòng ở BE không được kèm số mẫu."""
import unicodedata

import pytest

from app.pipelines.dang_ky_bien_dong_chia_tach_hop_nhat_sap_nhap_to_chuc_cap_gcn_tung_thua.attach.dinh_kem_tach import (
    planner as chia_tach_planner,
)
from app.pipelines.dang_ky_tai_san_gan_lien_thua_dat_da_cap_gcn.attach.dinh_kem_tach import planner


def _fold(text: str) -> str:
    text = unicodedata.normalize("NFD", text).replace("đ", "d").replace("Đ", "D")
    return "".join(c for c in text if unicodedata.category(c) != "Mn").lower()


@pytest.mark.parametrize("row", [planner._ROWS[planner._DON18], chia_tach_planner._ROWS[1]])
def test_ten_dong_don_khop_ca_mau_cu_lan_mau_moi(row):
    name = _fold(row["componentName"])
    old_row = "Đơn đăng ký biến động đất đai, tài sản gắn liền với đất theo Mẫu số 18 ban hành kèm theo Nghị định"
    new_row = ("Đơn đăng ký biến động đất đai, tài sản gắn liền với đất theo Mẫu số 25 ban hành kèm theo Quyết định "
               "của UBND thành phố")
    assert name in _fold(old_row)
    assert name in _fold(new_row)
    assert "mau so" not in _fold(row["documentName"])
