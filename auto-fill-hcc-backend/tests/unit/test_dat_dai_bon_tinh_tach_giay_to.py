"""Cài đặt "Tách giấy tờ" cho 33 thủ tục đất đai Quảng Ninh, Đà Nẵng, Quảng Ngãi, Tuyên Quang (31 pipeline) — dùng chung
``plan_tach_theo_trang`` như các thủ tục đất đai Bắc Ninh / Lâm Đồng / Lai Châu / Ninh Bình.

Hợp đồng như test_bo_y_te_tach_giay_to.py (dùng lại các hàm ``kiem_*`` ở đó): BẬT tách thì PDF gộp chia theo trang, mỗi
giấy vào ĐÚNG dòng như khi tải riêng, không sót trang; TẮT tách đính nguyên tệp; LLM chia giấy lỗi quay về không tách.
Planner Quảng Ninh / Đà Nẵng chỉ OCR 2 trang đầu (``trim_files_for_classify``) vẫn đọc được chữ nạp sẵn của giấy đã cắt.
Tuyên Quang bỏ bản chưa ký số (theo tên tệp gốc) trước khi chia trang.
"""

import pytest

from app.services import ocr as ocr_service
from app.services.pdf_utils import trim_files_for_classify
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
_GCN = "GIẤY CHỨNG NHẬN QUYỀN SỬ DỤNG ĐẤT, QUYỀN SỞ HỮU NHÀ Ở VÀ TÀI SẢN KHÁC GẮN LIỀN VỚI ĐẤT"
_DON18 = "ĐƠN ĐĂNG KÝ BIẾN ĐỘNG ĐẤT ĐAI, TÀI SẢN GẮN LIỀN VỚI ĐẤT (Mẫu số 18)"
_DON11 = "ĐƠN ĐĂNG KÝ BIẾN ĐỘNG ĐẤT ĐAI, TÀI SẢN GẮN LIỀN VỚI ĐẤT (Mẫu số 11/ĐK)"
_DON15 = "ĐƠN ĐĂNG KÝ ĐẤT ĐAI, TÀI SẢN GẮN LIỀN VỚI ĐẤT (Mẫu số 15)"
_TRICH_DO = "MẢNH TRÍCH ĐO BẢN ĐỒ ĐỊA CHÍNH THỬA ĐẤT"
_HD = "HỢP ĐỒNG CHUYỂN NHƯỢNG QUYỀN SỬ DỤNG ĐẤT"
_GCN_KW = "GIẤY CHỨNG NHẬN QUYỀN"
_DON18_KW = "ĐƠN ĐĂNG KÝ BIẾN ĐỘNG"


def _qn(don: str, gcn: str, thu_ba: tuple[str, str]) -> tuple[str, dict[str, object]]:
    return "_classify_with_llm", {_DON18_KW: don, _GCN_KW: gcn, thu_ba[0]: thu_ba[1]}


# pipeline → (các key registry, tiêu đề trang đầu của 3 giấy trong tệp gộp, các giấy phải vào HAI dòng khác nhau,
#             hàm phân loại giả: cụm chữ trên giấy → giá trị hàm trả cho giấy đó)
CASES = {
    # --- Quảng Ngãi
    "giao_thue_chuyen_muc_dich_dat_quang_ngai": (
        ("giao-thue-chuyen-muc-dich-dat-quang-ngai",),
        ["ĐƠN ĐỀ NGHỊ GIAO ĐẤT, CHO THUÊ ĐẤT, CHUYỂN MỤC ĐÍCH SỬ DỤNG ĐẤT", _GCN, _CCCD], (0, 1),
        ("_classify_with_llm", {"ĐƠN ĐỀ NGHỊ GIAO": "don_de_nghi", _GCN_KW: "gcn", "CĂN CƯỚC": "identity"})),
    "dang_ky_dat_dai_lan_dau_quang_ngai": (
        ("dang-ky-dat-dai-lan-dau-quang-ngai",), [_DON15, _TRICH_DO, _CCCD], (0, 1),
        ("_classify_with_llm", {"Mẫu số 15": "don_dang_ky", "TRÍCH ĐO": "manh_trich_do", "CĂN CƯỚC": "identity"})),
    "xac_dinh_lai_dien_tich_dat_o_quang_ngai": (
        ("xac-dinh-lai-dien-tich-dat-o-quang-ngai",), [_DON11, _GCN, _CCCD], (0, 1),
        ("_classify_with_llm", {"Mẫu số 11": "don_bien_dong", _GCN_KW: "land_certificate", "CĂN CƯỚC": "identity"})),
    "dinh_chinh_sai_sot_quang_ngai": (
        ("dinh-chinh-sai-sot-quang-ngai",), [_DON18, _GCN, _CCCD], (0, 1),
        ("_classify_with_llm", {"Mẫu số 18": "don_bien_dong", _GCN_KW: "land_certificate", "CĂN CƯỚC": "identity"})),
    "tinh_tien_su_dung_dat_nd_50_2026_quang_ngai": (
        ("tinh-tien-su-dung-dat-nd-50-2026-quang-ngai",),
        ["ĐƠN ĐỀ NGHỊ TÍNH LẠI TIỀN SỬ DỤNG ĐẤT", "THÔNG BÁO NỘP TIỀN SỬ DỤNG ĐẤT", "BIÊN LAI THU TIỀN"], (0, 1),
        ("_classify_with_llm", {"ĐƠN ĐỀ NGHỊ": "don_de_nghi", "THÔNG BÁO": "thong_bao_nop_tien",
                                "BIÊN LAI": "bien_lai_nop_tien"})),
    # --- Quảng Ninh
    "dang_ky_dat_dai_lan_dau_quang_ninh_mien_nui_hai_dao": (
        ("dang-ky-dat-dai-lan-dau-quang-ninh-mien-nui-hai-dao",),
        [_DON15, _TRICH_DO, "HỒ SƠ THIẾT KẾ XÂY DỰNG CÔNG TRÌNH"], (0, 1),
        ("_classify_with_llm", {"Mẫu số 15": "don_mau_15", "TRÍCH ĐO": "manh_trich_do",
                                "THIẾT KẾ": "ho_so_thiet_ke_xay_dung"})),
    "dang_ky_bien_dong_chuyen_nhuong_quang_ninh_mien_nui_hai_dao": (
        ("dang-ky-bien-dong-chuyen-nhuong-quang-ninh-mien-nui-hai-dao",), [_DON18, _GCN, _HD], (0, 1),
        _qn("don_mau_18", "gcn_da_cap", ("HỢP ĐỒNG", "hop_dong_chuyen_quyen"))),
    "chuyen_muc_dich_su_dung_dat_quang_ninh_mien_nui_hai_dao": (
        ("chuyen-muc-dich-su-dung-dat-quang-ninh-mien-nui-hai-dao",),
        ["ĐƠN ĐỀ NGHỊ CHUYỂN MỤC ĐÍCH SỬ DỤNG ĐẤT (Mẫu số 02)", "TỜ KHAI LỆ PHÍ TRƯỚC BẠ (Mẫu số 01/LPTB)",
         "GIẤY TỜ CHỨNG MINH MIỄN, GIẢM NGHĨA VỤ TÀI CHÍNH"], (0, 1),
        ("_classify_with_llm", {"CHUYỂN MỤC ĐÍCH": "don_chuyen_muc_dich", "LỆ PHÍ TRƯỚC BẠ": "to_khai_01_lptb",
                                "MIỄN, GIẢM": "giay_to_mien_giam_nghia_vu_tai_chinh"})),
    "cap_doi_gcn_quang_ninh_mien_nui_hai_dao": (
        ("cap-doi-gcn-quang-ninh-mien-nui-hai-dao",), [_DON18, _GCN, _TRICH_DO], (0, 1),
        _qn("don_mau_18", "gcn_da_cap", ("TRÍCH ĐO", "manh_trich_do"))),
    "cap_doi_gcn_do_do_dac_khong_nvtc_quang_ninh_mien_nui_hai_dao": (
        ("cap-doi-gcn-do-do-dac-khong-nvtc-quang-ninh-mien-nui-hai-dao",), [_DON18, _GCN, _TRICH_DO], (0, 1),
        _qn("don_mau_18", "gcn_da_cap", ("TRÍCH ĐO", "manh_trich_do"))),
    "tach_hop_thua_dat_quang_ninh_mien_nui_hai_dao": (
        ("tach-hop-thua-dat-quang-ninh-mien-nui-hai-dao",),
        ["ĐƠN ĐỀ NGHỊ TÁCH THỬA ĐẤT, HỢP THỬA ĐẤT (Mẫu số 26)", "BẢN VẼ TÁCH THỬA ĐẤT, HỢP THỬA ĐẤT (Mẫu số 27)", _GCN],
        (0, 1),
        ("_classify_with_llm", {"ĐƠN ĐỀ NGHỊ TÁCH": "don_mau_26", "BẢN VẼ": "ban_ve_mau_27", _GCN_KW: "gcn_da_cap"})),
    "dang_ky_tai_san_dat_quang_ninh_mien_nui_hai_dao": (
        ("dang-ky-tai-san-dat-quang-ninh-mien-nui-hai-dao",), [_DON18, "GIẤY PHÉP XÂY DỰNG", _GCN], (0, 1),
        _qn("don_dang_ky", "gcn_da_cap", ("GIẤY PHÉP XÂY DỰNG", "giay_phep_xay_dung"))),
    "dang_ky_bien_dong_doi_ten_quang_ninh_mien_nui_hai_dao": (
        ("dang-ky-bien-dong-doi-ten-quang-ninh-mien-nui-hai-dao",),
        [_DON18, _GCN, "GIẤY TỜ CHỨNG MINH VIỆC ĐỔI TÊN"], (0, 1),
        _qn("don_mau_18", "gcn_da_cap", ("ĐỔI TÊN", "giay_to_doi_ten"))),
    "dang_ky_cap_gcn_toan_bo_dien_tich_quang_ninh_mien_nui_hai_dao": (
        ("dang-ky-cap-gcn-toan-bo-dien-tich-dang-su-dung-quang-ninh",),
        [_DON18, _GCN, "TỜ KHAI LỆ PHÍ TRƯỚC BẠ (Mẫu số 01/LPTB)"], (0, 1),
        _qn("don_mau_18", "gcn_da_cap", ("LỆ PHÍ TRƯỚC BẠ", "to_khai_01_lptb"))),
    "tinh_tien_su_dung_dat_nd_50_2026_quang_ninh": (
        ("tinh-tien-su-dung-dat-nd-50-2026-quang-ninh",),
        ["ĐƠN ĐỀ NGHỊ TÍNH LẠI TIỀN SỬ DỤNG ĐẤT", "QUYẾT ĐỊNH CHO PHÉP CHUYỂN MỤC ĐÍCH SỬ DỤNG ĐẤT",
         "THÔNG BÁO NỘP TIỀN SỬ DỤNG ĐẤT"], (0, 1),
        ("_classify_with_llm", {"ĐƠN ĐỀ NGHỊ": "don_de_nghi", "QUYẾT ĐỊNH": "giay_to_kem_theo",
                                "THÔNG BÁO": "giay_to_kem_theo"})),
    "cap_lai_gcn_do_bi_mat_quang_ninh": (
        ("cap-lai-gcn-do-bi-mat-quang-ninh",), [_DON18, "GIẤY XÁC NHẬN VIỆC MẤT GIẤY CHỨNG NHẬN", _TRICH_DO], (0, 1),
        ("_classify_with_llm", {_DON18_KW: "don_mau_18", "VIỆC MẤT": "giay_to_cap_lai_bi_mat",
                                "TRÍCH ĐO": "manh_trich_do"})),
    "dang_ky_bien_dong_chuyen_muc_dich_sdd_khong_xin_phep_quang_ninh": (
        ("dang-ky-bien-dong-chuyen-muc-dich-sdd-khong-xin-phep-quang-ninh",), [_DON18, _GCN, _TRICH_DO], (0, 1),
        _qn("don_mau_18", "gcn_da_cap", ("TRÍCH ĐO", "manh_trich_do"))),
    "xoa_dang_ky_bien_phap_bao_dam_quang_ninh": (
        ("xoa-dang-ky-bien-phap-bao-dam-quang-ninh",),
        ["PHIẾU YÊU CẦU XÓA ĐĂNG KÝ BIỆN PHÁP BẢO ĐẢM", "CÔNG VĂN ĐỒNG Ý XÓA ĐĂNG KÝ CỦA NGÂN HÀNG", _GCN], (0, 1),
        ("_classify_with_llm", {"PHIẾU YÊU CẦU": "phieu_yeu_cau_02a", "CÔNG VĂN": "cong_van_dong_y_xoa",
                                _GCN_KW: "gcn"})),
    "dang_ky_bien_phap_bao_dam_quang_ninh": (
        ("dang-ky-bien-phap-bao-dam-quang-ninh",),
        ["PHIẾU YÊU CẦU ĐĂNG KÝ BIỆN PHÁP BẢO ĐẢM", _GCN, "VĂN BẢN SỬA ĐỔI, BỔ SUNG HỢP ĐỒNG BẢO ĐẢM"], (0, 1),
        ("_classify_with_llm", {"PHIẾU YÊU CẦU": "phieu_yeu_cau", _GCN_KW: "gcn", "SỬA ĐỔI": "van_ban_sua_doi_hd"})),
    # --- Đà Nẵng
    "dang_ky_bien_phap_bao_dam_qsdd": (
        ("dang-ky-bien-phap-bao-dam-qsdd",),
        ["PHIẾU YÊU CẦU ĐĂNG KÝ BIỆN PHÁP BẢO ĐẢM (Mẫu số 01a)", "HỢP ĐỒNG THẾ CHẤP QUYỀN SỬ DỤNG ĐẤT", _GCN], (0, 1),
        ("_classify_with_llm", {"PHIẾU YÊU CẦU": "phieu_yeu_cau", "HỢP ĐỒNG THẾ CHẤP": "hop_dong_bao_dam",
                                _GCN_KW: "giay_chung_nhan"})),
    "dang_ky_bien_dong_dat_dai_da_nang": (
        ("dang-ky-bien-dong-dat-dai-da-nang",), [_DON18, _HD, _GCN], (0, 1),
        _qn("don_bien_dong", "ban_goc_gcn", ("HỢP ĐỒNG", "hop_dong_chuyen_quyen"))),
    "dang_ky_bien_dong_thoa_thuan_thanh_vien_ho_gia_dinh_da_nang": (
        ("dang-ky-bien-dong-thoa-thuan-thanh-vien-ho-gia-dinh-da-nang",), [_DON18, _GCN, _HD], (0, 1),
        _qn("don_bien_dong", "giay_chung_nhan", ("HỢP ĐỒNG", "hop_dong_chuyen_quyen"))),
    "chuyen_muc_dich_su_dung_dat_da_nang": (
        ("chuyen-muc-dich-su-dung-dat-da-nang",), [_DON18, _HD, _GCN], (0, 1),
        _qn("don_bien_dong", "ban_goc_gcn", ("HỢP ĐỒNG", "hop_dong_chuyen_quyen"))),
    "tach_hop_thua_dat_da_nang": (
        ("tach-hop-thua-dat-da-nang",),
        ["ĐƠN ĐỀ NGHỊ TÁCH THỬA ĐẤT, HỢP THỬA ĐẤT (Mẫu số 21)", "BẢN VẼ TÁCH THỬA ĐẤT, HỢP THỬA ĐẤT (Mẫu số 22)", _GCN],
        (0, 1),
        ("_classify_with_llm", {"ĐƠN ĐỀ NGHỊ TÁCH": "don_m21", "BẢN VẼ": "ban_ve_m22", _GCN_KW: "gcn"})),
    "giao_thue_chuyen_muc_dich_dat_da_nang": (
        ("giao-thue-chuyen-muc-dich-dat-da-nang",),
        ["ĐƠN ĐỀ NGHỊ GIAO ĐẤT, CHO THUÊ ĐẤT (Mẫu số 01)", _GCN, _CCCD], (0, 1),
        ("_classify_with_llm", {"ĐƠN ĐỀ NGHỊ GIAO": "don_m01", _GCN_KW: "gcn", "CĂN CƯỚC": "cccd"})),
    "dang_ky_dat_dai_lan_dau_da_nang": (
        ("dang-ky-dat-dai-lan-dau-da-nang",), [_DON15, _TRICH_DO, "CHỨNG TỪ THỰC HIỆN NGHĨA VỤ TÀI CHÍNH"], (0, 1),
        ("_classify_with_llm", {"Mẫu số 15": "don_m15", "TRÍCH ĐO": "ho_so_do_dac",
                                "NGHĨA VỤ TÀI CHÍNH": "nghia_vu_tai_chinh"})),
    "cap_doi_gcn_da_nang": (
        ("cap-doi-gcn-da-nang",), [_DON18, _GCN, _TRICH_DO], (0, 1),
        _qn("don_m18", "ban_goc_gcn", ("TRÍCH ĐO", "manh_trich_do"))),
    "xoa_dang_ky_bien_phap_bao_dam_da_nang": (
        ("xoa-dang-ky-bien-phap-bao-dam-da-nang",),
        ["PHIẾU YÊU CẦU XÓA ĐĂNG KÝ BIỆN PHÁP BẢO ĐẢM (Mẫu số 03a)", _GCN, "VĂN BẢN ĐỒNG Ý XÓA ĐĂNG KÝ"], (0, 1),
        ("_classify_with_llm", {"PHIẾU YÊU CẦU": "phieu_yeu_cau_03a", _GCN_KW: "ban_goc_gcn",
                                "ĐỒNG Ý XÓA": "van_ban_dong_y_xoa"})),
    "dang_ky_thay_doi_bien_phap_bao_dam_qsdd": (
        ("dang-ky-thay-doi-bien-phap-bao-dam-qsdd",),
        ["PHIẾU YÊU CẦU ĐĂNG KÝ THAY ĐỔI BIỆN PHÁP BẢO ĐẢM (Mẫu số 02a)", "VĂN BẢN SỬA ĐỔI, BỔ SUNG HỢP ĐỒNG BẢO ĐẢM",
         _GCN], (0, 1),
        ("_classify_with_llm", {"PHIẾU YÊU CẦU": "phieu_02a", "SỬA ĐỔI": "van_ban_sua_doi_hdbd", _GCN_KW: "gcn"})),
    "xoa_dang_ky_thue_cho_thue_lai_qsdd_du_an_ket_cau_ha_tang": (
        ("xoa-dang-ky-thue-cho-thue-lai-qsdd-du-an-ket-cau-ha-tang",),
        [_DON18, _GCN, "HỢP ĐỒNG CHẤM DỨT HỢP ĐỒNG THUÊ QUYỀN SỬ DỤNG ĐẤT"], (0, 1),
        ("_classify_with_llm", {
            _DON18_KW: {"docType": "don_bien_dong", "containsTypes": {"don_bien_dong"}},
            _GCN_KW: {"docType": "gcn_da_cap", "containsTypes": {"gcn_da_cap"}},
            "CHẤM DỨT": {"docType": "van_ban_xoa_thue", "containsTypes": {"van_ban_xoa_thue"}}})),
    # --- Tuyên Quang (ba form chung một pipeline)
    "dang_ky_dat_dai_lan_dau_tuyen_quang": (
        ("dang-ky-dat-dai-lan-dau-tuyen-quang", "dang-ky-dat-dai-lan-dau-tuyen-quang-ilis",
         "dang-ky-dat-dai-lan-dau-tuyen-quang-vbdlis"),
        [_DON15, "GIẤY CHUYỂN NHƯỢNG QUYỀN SỬ DỤNG ĐẤT", _TRICH_DO], (0, 1),
        ("_classify_with_llm", {"Mẫu số 15": ["don_dang_ky"], "CHUYỂN NHƯỢNG": ["giay_to_chuyen_quyen"],
                                "TRÍCH ĐO": ["manh_trich_do"]})),
}
LLM_GIA = {pipeline: case[3] for pipeline, case in CASES.items()}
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
    _, titles, khac_dong, _ = CASES[pipeline]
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


def test_cat_trang_phan_loai_giu_nguyen_tep_co_chu_nap_san():
    """Giấy do chế độ tách cắt ra đã có chữ OCR đủ trang: giữ nguyên dataUrl để OCR tra được, không cắt còn 2 trang."""
    co_chu, chua = chung._pdf("giay.pdf", 3), chung._pdf("khac.pdf", 3)
    files = [{"name": f.name, "type": f.type, "dataUrl": f.dataUrl} for f in (co_chu, chua)]
    with ocr_service.preset_texts({co_chu.dataUrl: "chữ đủ ba trang"}):
        out = trim_files_for_classify(files, 2)
    assert out[0]["dataUrl"] == co_chu.dataUrl
    assert out[1]["dataUrl"] != chua.dataUrl  # tệp thường vẫn cắt còn 2 trang đầu
    assert trim_files_for_classify(files, 2)[0]["dataUrl"] != co_chu.dataUrl  # ngoài chế độ tách: cắt như cũ


@pytest.mark.asyncio
async def test_tuyen_quang_bat_tach_bo_ban_chua_ky_so_va_giu_chi_so_tep_goc(monkeypatch):
    """DON.pdf + DON.signed.pdf: bỏ bản chưa ký số trước khi chia trang (không OCR, không đính); kế hoạch trỏ đúng chỉ số
    tệp gốc."""
    pipeline = "dang_ky_dat_dai_lan_dau_tuyen_quang"
    dispatcher, _, _ = modules(pipeline)
    don = chung._giay([_DON15])[0] + ["Người viết đơn ký tên"]
    bo = chung._giay(["GIẤY CHUYỂN NHƯỢNG QUYỀN SỬ DỤNG ĐẤT", _TRICH_DO])
    texts = {"DON.pdf": chung._paged(don), "DON.signed.pdf": chung._paged(don),
             "bo.pdf": chung._paged([t for g in bo for t in g])}
    files = [chung._pdf("DON.pdf", 2), chung._pdf("DON.signed.pdf", 2), chung._pdf("bo.pdf", 3)]
    # Chỉ số theo danh sách đã bỏ bản chưa ký số: DON.signed.pdf = 0, bo.pdf = 1.
    segments = [{"fileIndex": 0, "pages": [1, 2], "docType": "giay_to", "documentName": "Đơn"},
                {"fileIndex": 1, "pages": [1, 2], "docType": "giay_to", "documentName": "Giấy chuyển nhượng"},
                {"fileIndex": 1, "pages": [3], "docType": "giay_to", "documentName": "Mảnh trích đo"}]
    chung._mock(monkeypatch, pipeline, texts, segments)
    res = await dispatcher.plan(files, {"splitDocuments": True}, None)

    assert res["extracted"]["attachmentMode"] == "split"
    assert res["extracted"]["documents"] == ["DON.pdf", "DON.signed.pdf", "bo.pdf"]
    rows = {(i["componentIndex"], i["fileIndex"], tuple(tuple(s["pageIndexes"] or ()) for s in i.get("sourceSegments")
                                                         or ())) for i in res["attachments"]}
    assert rows == {(16, 1, ()), (4, 2, ((0, 1),)), (10, 2, ((2,),))}
    assert all(i["fileIndex"] != 0 for i in res["attachments"])
    assert any("trùng bản ký số 'DON.signed.pdf'" in e for e in res["errors"])
