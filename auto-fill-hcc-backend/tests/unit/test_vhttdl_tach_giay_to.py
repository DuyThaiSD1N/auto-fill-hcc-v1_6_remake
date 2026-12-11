"""Cài đặt "Tách giấy tờ" cho 11 thủ tục Bộ VHTTDL (quảng cáo băng rôn, biểu diễn nghệ thuật, thẻ hướng dẫn viên du lịch
×5, chứng chỉ hành nghề tu bổ di tích ×2, điểm trò chơi điện tử, xuất bản tài liệu không kinh doanh, giấy phép bản tin 1.009374, công nhận hạng
cơ sở lưu trú du lịch 1.004594, công nhận điểm du lịch 1.004528, thay đổi nội dung giấy phép bản tin 1.009386, đăng cai giải thể thao cấp tỉnh
1.001782, GCN đủ điều kiện kinh doanh hoạt động thể thao 1.002396) — dùng chung
``plan_tach_theo_trang``.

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

_CCCD = "CĂN CƯỚC CÔNG DÂN Số định danh cá nhân 001090000001"
_BANG = "BẰNG TỐT NGHIỆP ĐẠI HỌC Hiệu trưởng Trường Đại học A cấp bằng cử nhân"

# pipeline → (các key registry, tiêu đề trang đầu của 3 giấy trong tệp gộp, các giấy phải vào HAI dòng khác nhau)
CASES = {
    "thong_bao_san_pham_quang_cao_bang_ron": (
        ("thong-bao-san-pham-quang-cao-bang-ron",),
        ["THÔNG BÁO SẢN PHẨM QUẢNG CÁO TRÊN BẢNG QUẢNG CÁO, BĂNG-RÔN (Mẫu số 01)",
         "GIẤY CHỨNG NHẬN ĐĂNG KÝ DOANH NGHIỆP Mã số doanh nghiệp 0100000001", "MA-KÉT SẢN PHẨM QUẢNG CÁO"],
        (0, 1),
    ),
    "to_chuc_bieu_dien_nghe_thuat": (
        ("to-chuc-bieu-dien-nghe-thuat",),
        ["VĂN BẢN ĐỀ NGHỊ TỔ CHỨC BIỂU DIỄN NGHỆ THUẬT (Mẫu số 02)", "KỊCH BẢN CHƯƠNG TRÌNH BIỂU DIỄN",
         "GIẤY CHỨNG NHẬN ĐĂNG KÝ DOANH NGHIỆP Mã số doanh nghiệp 0100000001"],
        (0, 1),
    ),
    "cap_the_huong_dan_vien_du_lich_noi_dia": (
        ("cap-the-huong-dan-vien-du-lich-noi-dia",),
        ["ĐƠN ĐỀ NGHỊ CẤP THẺ HƯỚNG DẪN VIÊN DU LỊCH NỘI ĐỊA (Mẫu số 04)", _BANG,
         "CHỨNG CHỈ NGHIỆP VỤ HƯỚNG DẪN DU LỊCH NỘI ĐỊA"],
        (0, 1),
    ),
    "cap_the_huong_dan_vien_du_lich_quoc_te": (
        ("cap-the-huong-dan-vien-du-lich-quoc-te",),
        ["ĐƠN ĐỀ NGHỊ CẤP THẺ HƯỚNG DẪN VIÊN DU LỊCH QUỐC TẾ (Mẫu số 04)", "IELTS TEST REPORT FORM Overall Band 7.0",
         _BANG],
        (0, 1),
    ),
    "cap_doi_the_huong_dan_vien_du_lich_da_nang": (
        ("cap-doi-the-huong-dan-vien-du-lich-da-nang",),
        ["ĐƠN ĐỀ NGHỊ CẤP ĐỔI THẺ HƯỚNG DẪN VIÊN DU LỊCH (Mẫu số 05)", "THẺ HƯỚNG DẪN VIÊN DU LỊCH Số thẻ 148000001",
         "GIẤY CHỨNG NHẬN ĐÃ QUA KHÓA CẬP NHẬT KIẾN THỨC CHO HƯỚNG DẪN VIÊN DU LỊCH"],
        (0, 1),
    ),
    "cap_chung_chi_hanh_nghe_bao_quan_tu_bo_phuc_hoi_di_tich": (
        ("cap-chung-chi-hanh-nghe-bao-quan-tu-bo-phuc-hoi-di-tich",),
        ["ĐƠN ĐỀ NGHỊ CẤP CHỨNG CHỈ HÀNH NGHỀ BẢO QUẢN, TU BỔ, PHỤC HỒI DI TÍCH (Mẫu số 51)",
         "CHỨNG CHỈ HÀNH NGHỀ HOẠT ĐỘNG XÂY DỰNG", _BANG],
        (0, 1),
    ),
    "cap_giay_chung_nhan_khoa_cap_nhat_kien_thuc_huong_dan_vien_du_lich": (
        ("cap-giay-chung-nhan-khoa-cap-nhat-kien-thuc-huong-dan-vien-du-lich",),
        ["ĐĂNG KÝ THAM DỰ KHÓA CẬP NHẬT KIẾN THỨC CHO HƯỚNG DẪN VIÊN DU LỊCH (Mẫu số 06)", _CCCD,
         "THẺ HƯỚNG DẪN VIÊN DU LỊCH Số thẻ 148000001"],
        None,
    ),
    "cap_the_huong_dan_vien_du_lich_tai_diem_da_nang": (
        ("cap-the-huong-dan-vien-du-lich-tai-diem-da-nang",),
        ["ĐƠN ĐỀ NGHỊ CẤP THẺ HƯỚNG DẪN VIÊN DU LỊCH TẠI ĐIỂM (Mẫu số 06)",
         "GIẤY CHỨNG NHẬN NGHIỆP VỤ HƯỚNG DẪN DU LỊCH TẠI ĐIỂM", _CCCD],
        None,  # cổng chỉ có dòng Đơn + dòng Ảnh: chứng chỉ, văn bằng đính chung dòng Đơn
    ),
    "cap_lai_chung_chi_hanh_nghe_bao_quan_tu_bo_phuc_hoi_di_tich": (
        ("cap-lai-chung-chi-hanh-nghe-bao-quan-tu-bo-phuc-hoi-di-tich",),
        ["ĐƠN ĐỀ NGHỊ CẤP LẠI CHỨNG CHỈ HÀNH NGHỀ BẢO QUẢN, TU BỔ, PHỤC HỒI DI TÍCH (Mẫu số 51)",
         "CHỨNG CHỈ HÀNH NGHỀ BẢO QUẢN, TU BỔ, PHỤC HỒI DI TÍCH", _BANG],
        (0, 1),
    ),
    "cap_gcn_diem_tro_choi_dien_tu": (
        ("cap-gcn-diem-tro-choi-dien-tu-cong-cong",),
        ["ĐƠN ĐỀ NGHỊ CẤP GIẤY CHỨNG NHẬN ĐỦ ĐIỀU KIỆN HOẠT ĐỘNG ĐIỂM CUNG CẤP DỊCH VỤ TRÒ CHƠI ĐIỆN TỬ CÔNG CỘNG "
         "(Mẫu số 51a)", _CCCD, "GIẤY CHỨNG NHẬN ĐĂNG KÝ HỘ KINH DOANH"],
        (0, 1),
    ),
    "cap_giay_phep_ban_tin": (
        ("cap-giay-phep-ban-tin",),
        ["TỜ KHAI ĐỀ NGHỊ CẤP GIẤY PHÉP XUẤT BẢN BẢN TIN (Mẫu số 01)", "SƠ YẾU LÝ LỊCH NGƯỜI CHỊU TRÁCH NHIỆM XUẤT BẢN",
         "QUYẾT ĐỊNH V/v thành lập Trường A"],
        (0, 1),
    ),
    "cong_nhan_hang_co_so_luu_tru_du_lich": (
        ("cong-nhan-hang-co-so-luu-tru-du-lich",),
        ["ĐƠN ĐỀ NGHỊ CÔNG NHẬN HẠNG CƠ SỞ LƯU TRÚ DU LỊCH (Mẫu số 07)",
         "DANH SÁCH NGƯỜI QUẢN LÝ VÀ NHÂN VIÊN TRONG CƠ SỞ LƯU TRÚ DU LỊCH",
         "BẢN TỰ ĐÁNH GIÁ CHẤT LƯỢNG CỦA CƠ SỞ LƯU TRÚ DU LỊCH"],
        (0, 1),
    ),
    "cong_nhan_diem_du_lich": (
        ("cong-nhan-diem-du-lich",),
        ["ĐƠN ĐỀ NGHỊ CÔNG NHẬN ĐIỂM DU LỊCH (Mẫu số 01)",
         "BẢN THUYẾT MINH VỀ ĐIỀU KIỆN CÔNG NHẬN ĐIỂM DU LỊCH", _CCCD],
        (0, 1),
    ),
    "cap_giay_phep_thiet_lap_trang_thong_tin_dien_tu_tong_hop": (
        ("cap-giay-phep-thiet-lap-trang-thong-tin-dien-tu-tong-hop",),
        ["ĐƠN ĐỀ NGHỊ CẤP GIẤY PHÉP THIẾT LẬP TRANG THÔNG TIN ĐIỆN TỬ TỔNG HỢP (Mẫu số 16)",
         "ĐỀ ÁN HOẠT ĐỘNG TRANG THÔNG TIN ĐIỆN TỬ TỔNG HỢP", "GIẤY CHỨNG NHẬN ĐĂNG KÝ DOANH NGHIỆP"],
        (0, 1),
    ),
    "sua_doi_bo_sung_giay_phep_thiet_lap_trang_thong_tin_dien_tu_tong_hop": (
        ("sua-doi-bo-sung-giay-phep-thiet-lap-trang-thong-tin-dien-tu-tong-hop",),
        ["ĐƠN ĐỀ NGHỊ SỬA ĐỔI, BỔ SUNG GIẤY PHÉP THIẾT LẬP TRANG THÔNG TIN ĐIỆN TỬ TỔNG HỢP (Mẫu số 22)",
         "GIẤY CHỨNG NHẬN ĐĂNG KÝ DOANH NGHIỆP", "GIẤY PHÉP THIẾT LẬP TRANG THÔNG TIN ĐIỆN TỬ TỔNG HỢP số 01/GP"],
        (0, 1),
    ),
    "chap_thuan_thay_doi_noi_dung_giay_phep_xuat_ban_ban_tin": (
        ("chap-thuan-thay-doi-noi-dung-giay-phep-xuat-ban-ban-tin",),
        ["V/v đề nghị chấp thuận thay đổi nội dung ghi trong giấy phép xuất bản bản tin",
         "MẪU TRÌNH BÀY TÊN GỌI BẢN TIN", "DANH MỤC TÀI LIỆU CHỨNG MINH ĐÁP ỨNG ĐIỀU KIỆN"],
        (0, 1),
    ),
    "dang_cai_to_chuc_giai_thi_dau_vo_dich_tung_mon_the_thao_cap_tinh": (
        ("dang-cai-to-chuc-giai-thi-dau-vo-dich-tung-mon-the-thao-cap-tinh",),
        ["ĐƠN XIN ĐĂNG CAI TỔ CHỨC GIẢI THI ĐẤU Giải vô địch Mẫu", "ĐIỀU LỆ Giải vô địch Mẫu (Ban hành kèm theo Quyết định)",
         "CHƯƠNG TRÌNH THI ĐẤU Giải vô địch Mẫu"],
        (0, 1),
    ),
    "cap_giay_chung_nhan_du_dieu_kien_kinh_doanh_hoat_dong_the_thao": (
        ("cap-giay-chung-nhan-du-dieu-kien-kinh-doanh-hoat-dong-the-thao",),
        ["THÔNG TIN GIẤY CHỨNG NHẬN ĐĂNG KÝ DOANH NGHIỆP Mã số doanh nghiệp 0100000009",
         "ĐƠN ĐỀ NGHỊ CẤP GIẤY CHỨNG NHẬN ĐỦ ĐIỀU KIỆN KINH DOANH HOẠT ĐỘNG THỂ THAO",
         "TÌNH HÌNH CHUẨN BỊ CÁC ĐIỀU KIỆN KINH DOANH HOẠT ĐỘNG THỂ THAO"],
        (0, 1),
    ),
    "cap_giay_phep_xuat_ban_tai_lieu_khong_kinh_doanh": (
        ("cap-giay-phep-xuat-ban-tai-lieu-khong-kinh-doanh",),
        ["ĐƠN ĐỀ NGHỊ CẤP GIẤY PHÉP XUẤT BẢN TÀI LIỆU KHÔNG KINH DOANH (Mẫu số 04)", "BẢN THẢO TÀI LIỆU",
         "GIẤY PHÉP HOẠT ĐỘNG IN"],
        (0, 1),
    ),
}

# Planner chỉ phân loại bằng LLM: hàm phân loại giả (cơ chế ``LLM_GIA`` của file Bộ Y tế).
# Trên giấy (theo thứ tự kiểm) → giá trị hàm trả cho giấy đó. Thẻ hướng dẫn viên / xuất bản trả (loại, loại phụ).
LLM_GIA: dict[str, tuple[str, dict[str, object]]] = {
    "thong_bao_san_pham_quang_cao_bang_ron": ("_classify_with_llm", {
        "THÔNG BÁO SẢN PHẨM": "thong_bao_mau_01", "GIẤY CHỨNG NHẬN ĐĂNG KÝ DOANH NGHIỆP": "gcn_dang_ky_doanh_nghiep",
        "MA-KÉT": "maket"}),
    "to_chuc_bieu_dien_nghe_thuat": ("_classify_with_llm", {
        "VĂN BẢN ĐỀ NGHỊ": "van_ban_de_nghi", "KỊCH BẢN": "kich_ban",
        "GIẤY CHỨNG NHẬN ĐĂNG KÝ DOANH NGHIỆP": "gcn_dkdn"}),
    "cap_the_huong_dan_vien_du_lich_noi_dia": ("_classify_with_llm", {
        "ĐƠN ĐỀ NGHỊ": ("don_de_nghi", []), "BẰNG TỐT NGHIỆP": ("van_bang", []),
        "CHỨNG CHỈ NGHIỆP VỤ": ("chung_chi_nghiep_vu", [])}),
    "cap_the_huong_dan_vien_du_lich_quoc_te": ("_classify_with_llm", {
        "ĐƠN ĐỀ NGHỊ": ("don_de_nghi", []), "IELTS": ("chung_chi_ngoai_ngu", []), "BẰNG TỐT NGHIỆP": ("van_bang", [])}),
    "cap_doi_the_huong_dan_vien_du_lich_da_nang": ("_classify_with_llm", {
        "ĐƠN ĐỀ NGHỊ CẤP ĐỔI": ("don_cap_doi", []), "GIẤY CHỨNG NHẬN ĐÃ QUA KHÓA": ("gcn_cap_nhat_kien_thuc", []),
        "THẺ HƯỚNG DẪN VIÊN": ("the_hdv", [])}),
    "cap_chung_chi_hanh_nghe_bao_quan_tu_bo_phuc_hoi_di_tich": ("_classify_with_llm", {
        "ĐƠN ĐỀ NGHỊ": "don_de_nghi", "CHỨNG CHỈ HÀNH NGHỀ HOẠT ĐỘNG XÂY DỰNG": "cchn_xay_dung",
        "BẰNG TỐT NGHIỆP": "van_bang"}),
    "cap_giay_chung_nhan_khoa_cap_nhat_kien_thuc_huong_dan_vien_du_lich": ("_classify_with_llm", {
        "ĐĂNG KÝ THAM DỰ": "don_dang_ky", "CĂN CƯỚC": "cccd", "THẺ HƯỚNG DẪN VIÊN": "the_hdv"}),
    "cap_the_huong_dan_vien_du_lich_tai_diem_da_nang": ("_classify_with_llm", {
        "ĐƠN ĐỀ NGHỊ": ("don_de_nghi", []), "GIẤY CHỨNG NHẬN NGHIỆP VỤ": ("chung_chi_nghiep_vu", [])}),
    "cap_lai_chung_chi_hanh_nghe_bao_quan_tu_bo_phuc_hoi_di_tich": ("_classify_with_llm", {
        "ĐƠN ĐỀ NGHỊ": "don_de_nghi", "CHỨNG CHỈ HÀNH NGHỀ BẢO QUẢN": "chung_chi_da_cap", "BẰNG TỐT NGHIỆP": "van_bang"}),
    "cap_giay_phep_ban_tin": ("_classify_with_llm", {
        "TỜ KHAI": ("to_khai", []), "SƠ YẾU LÝ LỊCH": ("so_yeu_ly_lich", []),
        "QUYẾT ĐỊNH V/v thành lập": ("quyet_dinh_thanh_lap", [])}),
    "cong_nhan_hang_co_so_luu_tru_du_lich": ("_classify_with_llm", {
        "ĐƠN ĐỀ NGHỊ": ("don_de_nghi", []), "DANH SÁCH NGƯỜI QUẢN LÝ": ("danh_sach_nhan_su", []),
        "BẢN TỰ ĐÁNH GIÁ": ("tu_danh_gia", [])}),
    "cong_nhan_diem_du_lich": ("_classify_with_llm", {
        "BẢN THUYẾT MINH": ("thuyet_minh", []), "ĐƠN ĐỀ NGHỊ": ("don_de_nghi", []), "CĂN CƯỚC": ("cccd", [])}),
    "cap_giay_phep_thiet_lap_trang_thong_tin_dien_tu_tong_hop": ("_classify_with_llm", {
        "ĐỀ ÁN HOẠT ĐỘNG": ("de_an", []), "ĐƠN ĐỀ NGHỊ": ("don_de_nghi", []),
        "GIẤY CHỨNG NHẬN ĐĂNG KÝ": ("gcn_dkdn", [])}),
    "sua_doi_bo_sung_giay_phep_thiet_lap_trang_thong_tin_dien_tu_tong_hop": ("_classify_with_llm", {
        "ĐƠN ĐỀ NGHỊ": ("don_de_nghi", []), "GIẤY CHỨNG NHẬN ĐĂNG KÝ": ("gcn_dkdn", []),
        "GIẤY PHÉP THIẾT LẬP": ("giay_phep", [])}),
    "chap_thuan_thay_doi_noi_dung_giay_phep_xuat_ban_ban_tin": ("_classify_with_llm", {
        "đề nghị chấp thuận": ("van_ban_de_nghi", []), "MẪU TRÌNH BÀY": ("mau_trinh_bay", []),
        "DANH MỤC TÀI LIỆU": ("chung_minh_dieu_kien", [])}),
    "dang_cai_to_chuc_giai_thi_dau_vo_dich_tung_mon_the_thao_cap_tinh": ("_classify_with_llm", {
        "ĐƠN XIN ĐĂNG CAI": ("don_dang_cai", []), "ĐIỀU LỆ": ("dieu_le", []),
        "CHƯƠNG TRÌNH THI ĐẤU": ("chuong_trinh_thi_dau", [])}),
    "cap_giay_chung_nhan_du_dieu_kien_kinh_doanh_hoat_dong_the_thao": ("_classify_with_llm", {
        "THÔNG TIN GIẤY CHỨNG NHẬN": ("gcn_dkdn", []), "ĐƠN ĐỀ NGHỊ": ("don_de_nghi", []),
        "TÌNH HÌNH CHUẨN BỊ": ("ban_tom_tat", [])}),
    "cap_giay_phep_xuat_ban_tai_lieu_khong_kinh_doanh": ("_classify_with_llm", {
        "ĐƠN ĐỀ NGHỊ": ("don_de_nghi", []), "BẢN THẢO": ("ban_thao", [])}),
}

_PIPELINES = sorted(CASES)
_KEYS = [key for p in _PIPELINES for key in CASES[p][0]]


@pytest.fixture(autouse=True)
def _llm_gia(monkeypatch):
    monkeypatch.setattr(chung, "LLM_GIA", {**chung.LLM_GIA, **LLM_GIA})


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
