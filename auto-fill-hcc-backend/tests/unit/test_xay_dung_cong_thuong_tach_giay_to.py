"""Cài đặt "Tách giấy tờ" cho 6 thủ tục lĩnh vực Bộ Xây dựng (cổng tỉnh / cổng Bộ chưa tách) và 4 thủ tục Bộ Công
Thương — dùng chung ``plan_tach_theo_trang``.

Hợp đồng như test_bo_y_te_tach_giay_to.py (dùng lại các hàm ``kiem_*`` ở đó): BẬT tách thì PDF gộp chia theo trang, mỗi
giấy vào ĐÚNG dòng như khi tải riêng, không sót trang; TẮT tách đính nguyên tệp; LLM chia giấy lỗi quay về không tách.
"""

import pytest

from tests.unit import test_bo_y_te_tach_giay_to as chung
from tests.unit.test_bo_y_te_tach_giay_to import (
    kiem_bat_tach,
    kiem_chia_loi,
    kiem_dieu_phoi,
    kiem_khai_bao,
    kiem_tat_tach,
    modules,
)

# pipeline → (các key registry, tiêu đề trang đầu của 3 giấy trong tệp gộp, các giấy phải vào HAI dòng khác nhau)
CASES = {
    "cung_cap_thong_tin_quy_hoach": (
        ("cung-cap-thong-tin-quy-hoach",),
        ["VĂN BẢN ĐỀ NGHỊ CUNG CẤP THÔNG TIN VỀ QUY HOẠCH ĐÔ THỊ VÀ NÔNG THÔN",
         "GIẤY CHỨNG NHẬN QUYỀN SỬ DỤNG ĐẤT, QUYỀN SỞ HỮU TÀI SẢN GẮN LIỀN VỚI ĐẤT",
         "CĂN CƯỚC CÔNG DÂN Số định danh cá nhân 001090000001"],
        None,
    ),
    "dang_ky_nha_o_xa_hoi_tuyen_quang": (
        ("dang-ky-nha-o-xa-hoi-tuyen-quang",),
        ["GIẤY XÁC NHẬN VỀ ĐIỀU KIỆN NHÀ Ở (Mẫu số 02)", "GIẤY XÁC NHẬN VỀ ĐIỀU KIỆN THU NHẬP (Mẫu số 05)",
         "GIẤY CHỨNG NHẬN KẾT HÔN"],
        (0, 1),
    ),
    "dang_ky_nha_o_xa_hoi_bac_ninh": (
        ("dang-ky-nha-o-xa-hoi-bac-ninh",),
        ["GIẤY XÁC NHẬN VỀ ĐIỀU KIỆN NHÀ Ở (Mẫu số 02)", "GIẤY CHỨNG NHẬN KẾT HÔN",
         "GIẤY XÁC NHẬN CỦA DOANH NGHIỆP VỀ ĐỐI TƯỢNG"],
        (0, 2),
    ),
    "xoa_dang_ky_phuong_tien_thuy": (
        ("xoa-dang-ky-phuong-tien-thuy",),
        ["ĐƠN ĐỀ NGHỊ XÓA ĐĂNG KÝ PHƯƠNG TIỆN THỦY NỘI ĐỊA (Mẫu số 10)",
         "GIẤY CHỨNG NHẬN ĐĂNG KÝ PHƯƠNG TIỆN THỦY NỘI ĐỊA",
         "CĂN CƯỚC CÔNG DÂN Số định danh cá nhân 001090000001"],
        None,
    ),
    "cap_gcn_so_nha_da_nang": (
        ("cap-gcn-so-nha-da-nang",),
        ["ĐƠN ĐỀ NGHỊ CẤP GIẤY CHỨNG NHẬN BIỂN SỐ NHÀ VÀ SƠ ĐỒ",
         "GIẤY CHỨNG NHẬN QUYỀN SỬ DỤNG ĐẤT, QUYỀN SỞ HỮU NHÀ Ở VÀ TÀI SẢN KHÁC GẮN LIỀN VỚI ĐẤT",
         "CĂN CƯỚC CÔNG DÂN Số định danh cá nhân 001090000001"],
        (0, 1),
    ),
    "xac_nhan_ho_so_so_nha_da_nang": (
        ("xac-nhan-ho-so-so-nha-da-nang",),
        ["ĐƠN ĐỀ NGHỊ CẤP GIẤY CHỨNG NHẬN SỐ NHÀ",
         "GIẤY CHỨNG NHẬN QUYỀN SỬ DỤNG ĐẤT, QUYỀN SỞ HỮU NHÀ Ở VÀ TÀI SẢN KHÁC GẮN LIỀN VỚI ĐẤT",
         "CĂN CƯỚC CÔNG DÂN Số định danh cá nhân 001090000001"],
        None,
    ),
    "thong_bao_phat_trien_nguon_dien_mat_troi_mai_nha": (
        ("thong-bao-phat-trien-nguon-dien-mat-troi-mai-nha",),
        ["THÔNG BÁO PHÁT TRIỂN NGUỒN ĐIỆN MẶT TRỜI MÁI NHÀ TỰ SẢN XUẤT, TỰ TIÊU THỤ (Mẫu số 01)",
         "BẢN VẼ THIẾT KẾ LẮP ĐẶT NGUỒN ĐIỆN MẶT TRỜI MÁI NHÀ",
         "GIẤY CHỨNG NHẬN QUYỀN SỬ DỤNG ĐẤT, QUYỀN SỞ HỮU NHÀ Ở"],
        (0, 1),
    ),
    "thong_bao_sua_doi_ctkm": (
        ("thong-bao-sua-doi-bo-sung-noi-dung-chuong-trinh-khuyen-mai",),
        ["THÔNG BÁO SỬA ĐỔI, BỔ SUNG NỘI DUNG CHƯƠNG TRÌNH KHUYẾN MẠI (Mẫu 06)",
         "THỂ LỆ CHƯƠNG TRÌNH KHUYẾN MẠI", "CĂN CƯỚC CÔNG DÂN Số định danh cá nhân 001090000001"],
        None,
    ),
    "dang_ky_khuyen_mai_may_rui": (
        ("dang-ky-khuyen-mai-may-rui-mot-tinh",),
        ["ĐĂNG KÝ THỰC HIỆN KHUYẾN MẠI (Mẫu số 02 ĐP)", "THỂ LỆ CHƯƠNG TRÌNH KHUYẾN MẠI (Mẫu số 03 ĐP)",
         "MẪU PHIẾU BỐC THĂM TRÚNG THƯỞNG"],
        (0, 1),
    ),
    # 1.116659 (11/12/2026): bốn giấy bốn dòng.
    "cap_lai_giay_phep_khai_thac_khoang_san": (
        ("cap-lai-giay-phep-khai-thac-khoang-san",),
        ["VĂN BẢN ĐỀ NGHỊ CẤP LẠI GIẤY PHÉP KHAI THÁC KHOÁNG SẢN (Mẫu số 03)",
         "BẢN ĐỒ KHU VỰC KHAI THÁC KHOÁNG SẢN (Mẫu số 19)",
         "BÁO CÁO Kết quả hoạt động khai thác khoáng sản từ khi được cấp phép"],
        (0, 1),
    ),
    # 1.004088 (14/12/2026): Đơn dòng 6, Bản kê khai dòng 9, Hợp đồng dòng 4.
    "dang_ky_phuong_tien_lan_dau_chua_khai_thac": (
        ("dang-ky-phuong-tien-lan-dau-chua-khai-thac",),
        ["ĐƠN ĐỀ NGHỊ ĐĂNG KÝ PHƯƠNG TIỆN THỦY NỘI ĐỊA (Mẫu số 01)",
         "BẢN KÊ KHAI ĐIỀU KIỆN AN TOÀN CỦA PHƯƠNG TIỆN THỦY NỘI ĐỊA",
         "HỢP ĐỒNG MUA BÁN PHƯƠNG TIỆN THỦY NỘI ĐỊA"],
        (0, 1),
    ),
}

_PIPELINES = sorted(CASES)
_KEYS = [key for p in _PIPELINES for key in CASES[p][0]]


@pytest.fixture(autouse=True)
def _llm_gia(monkeypatch):
    """Planner chỉ phân loại bằng LLM: khai hàm phân loại giả (dùng chung cơ chế ``LLM_GIA`` của file Bộ Y tế)."""
    monkeypatch.setattr(chung, "LLM_GIA", {**chung.LLM_GIA, **LLM_GIA})


LLM_GIA: dict[str, tuple[str, dict[str, object]]] = {
    "dang_ky_khuyen_mai_may_rui": ("_classify_with_llm", {
        "ĐĂNG KÝ THỰC HIỆN": "dang_ky", "THỂ LỆ": "the_le", "PHIẾU BỐC THĂM": "bang_chung"}),
    "cap_lai_giay_phep_khai_thac_khoang_san": ("_classify_with_llm", {
        "VĂN BẢN ĐỀ NGHỊ": "van_ban_de_nghi", "KHU VỰC KHAI THÁC KHOÁNG SẢN (Mẫu số 19)": "ban_do",
        "Kết quả hoạt động": "bao_cao_ket_qua"}),
    "dang_ky_phuong_tien_lan_dau_chua_khai_thac": ("_classify_with_llm", {
        "ĐƠN ĐỀ NGHỊ": ["don_de_nghi"], "BẢN KÊ KHAI": ["ban_ke_khai"], "HỢP ĐỒNG": ["hop_dong"]}),
    "dang_ky_nha_o_xa_hoi_tuyen_quang": ("_classify_with_llm", {
        "ĐIỀU KIỆN NHÀ Ở": ["mau_02"], "ĐIỀU KIỆN THU NHẬP": ["mau_05"], "KẾT HÔN": ["hon_nhan"]}),
    "thong_bao_phat_trien_nguon_dien_mat_troi_mai_nha": ("_classify_with_llm", {
        "THÔNG BÁO PHÁT TRIỂN": {"docType": "thong_bao", "bundle": False},
        "BẢN VẼ": {"docType": "ban_ve", "bundle": False},
        "GIẤY CHỨNG NHẬN QUYỀN": {"docType": "tai_lieu_cong_trinh", "bundle": False}}),
}


@pytest.mark.parametrize("key", _KEYS)
def test_khai_co_tach_o_ca_loi_va_tro_ly(key):
    kiem_khai_bao(key)


@pytest.mark.parametrize("pipeline", _PIPELINES)
def test_prompt_chia_trang_rieng_tung_thu_tuc(pipeline):
    _, _, tach = modules(pipeline)
    assert "theo TỪNG TRANG" in tach.SYSTEM_PROMPT and "hồ sơ" in tach.SYSTEM_PROMPT


@pytest.mark.asyncio
@pytest.mark.parametrize("pipeline", _PIPELINES)
async def test_dieu_phoi_chi_tach_khi_bat_va_client_cat_duoc_trang(monkeypatch, pipeline):
    await kiem_dieu_phoi(monkeypatch, pipeline)


@pytest.mark.asyncio
@pytest.mark.parametrize("pipeline", _PIPELINES)
async def test_bat_tach_moi_giay_vao_dung_dong_nhu_tai_rieng_khong_sot_trang(monkeypatch, pipeline):
    _, titles, khac_dong = CASES[pipeline]
    await kiem_bat_tach(monkeypatch, pipeline, titles, khac_dong)


@pytest.mark.asyncio
@pytest.mark.parametrize("pipeline", _PIPELINES)
@pytest.mark.parametrize("options", [{}, None, {"splitDocuments": False}])
async def test_tat_tach_dinh_nguyen_tep(monkeypatch, pipeline, options):
    await kiem_tat_tach(monkeypatch, pipeline, CASES[pipeline][1], options)


@pytest.mark.asyncio
@pytest.mark.parametrize("pipeline", _PIPELINES)
async def test_chia_giay_loi_quay_ve_khong_tach(monkeypatch, pipeline):
    await kiem_chia_loi(monkeypatch, pipeline, CASES[pipeline][1])


def test_prompt_ghi_chu_rieng_cua_thu_tuc():
    """Luật gộp trang riêng: sơ đồ đi liền Đơn số nhà, bộ bản vẽ điện mặt trời, hai Mẫu 02 vợ / chồng Bắc Ninh."""
    assert "Sơ đồ vị trí nhà" in modules("cap_gcn_so_nha_da_nang")[2].SYSTEM_PROMPT
    assert "Bộ bản vẽ thiết kế" in modules("thong_bao_phat_trien_nguon_dien_mat_troi_mai_nha")[2].SYSTEM_PROMPT
    assert "HAI Mẫu số 02" in modules("dang_ky_nha_o_xa_hoi_bac_ninh")[2].SYSTEM_PROMPT
