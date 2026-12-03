"""Cài đặt "Tách giấy tờ" cho 4 thủ tục đất đai Lâm Đồng (cổng dichvucong.lamdong.gov.vn): diện tích tăng thêm 1.116356,
đăng ký lần đầu 1.116360, chuyển mục đích / hình thức / gia hạn 1.116365, đính chính sai sót 1.116358 — dùng chung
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

_DON_18 = "ĐƠN ĐĂNG KÝ BIẾN ĐỘNG ĐẤT ĐAI, TÀI SẢN GẮN LIỀN VỚI ĐẤT (Mẫu số 18)"
_GCN = "GIẤY CHỨNG NHẬN QUYỀN SỬ DỤNG ĐẤT, QUYỀN SỞ HỮU NHÀ Ở VÀ TÀI SẢN KHÁC GẮN LIỀN VỚI ĐẤT"
_TRICH_DO = "MẢNH TRÍCH ĐO BẢN ĐỒ ĐỊA CHÍNH THỬA ĐẤT"

# pipeline → (key registry, tiêu đề trang đầu của 3 giấy trong tệp gộp, hai giấy phải vào HAI dòng khác nhau)
CASES = {
    # Tệp quét gộp hay gặp: mảnh đo đạc + bản mô tả ranh giới (ảnh ánh xạ 1.116356) — tách thì vào đủ dòng 4 và dòng 3.
    "dang_ky_dien_tich_tang_them_lam_dong": (
        "dang-ky-dien-tich-tang-them-lam-dong", [_DON_18, _TRICH_DO, "BẢN MÔ TẢ RANH GIỚI, MỐC GIỚI THỬA ĐẤT"], (1, 2)),
    "dang_ky_dat_dai_lan_dau_lam_dong": (
        "dang-ky-dat-dai-lan-dau-lam-dong",
        ["ĐƠN ĐĂNG KÝ ĐẤT ĐAI, TÀI SẢN GẮN LIỀN VỚI ĐẤT (Mẫu số 15)", _TRICH_DO, "GIẤY ỦY QUYỀN"], (0, 1)),
    "chuyen_muc_dich_su_dung_dat_lam_dong": (
        "chuyen-muc-dich-su-dung-dat-lam-dong",
        ["ĐƠN ĐỀ NGHỊ CHO PHÉP CHUYỂN MỤC ĐÍCH SỬ DỤNG ĐẤT (Mẫu số 02)", _GCN, "TRÍCH LỤC BẢN ĐỒ ĐỊA CHÍNH"], (0, 1)),
    "dinh_chinh_sai_sot_lam_dong": ("dinh-chinh-sai-sot-lam-dong", [_DON_18, _GCN, "GIẤY KHAI SINH"], (0, 1)),
}
_PIPELINES = sorted(CASES)

# Ba planner chỉ phân loại bằng LLM: hàm phân loại giả theo chữ trên giấy (cơ chế ``LLM_GIA`` của file Bộ Y tế), đúng
# kiểu trả của từng planner. Đính chính sai sót có luật theo tiêu đề nên không cần.
LLM_GIA: dict[str, tuple[str, dict[str, object]]] = {
    "dang_ky_dien_tich_tang_them_lam_dong": ("_classify_with_llm", {
        "BIẾN ĐỘNG": "don_bien_dong", "MẢNH TRÍCH ĐO": "manh_do_dac", "MÔ TẢ RANH GIỚI": "chung_minh_tang_them"}),
    "dang_ky_dat_dai_lan_dau_lam_dong": ("_classify_with_llm", {
        "Mẫu số 15": {"type": "application", "documentName": ""},
        "MẢNH TRÍCH ĐO": {"type": "survey_adjust", "documentName": ""},
        "ỦY QUYỀN": {"type": "authorization", "documentName": ""}}),
    "chuyen_muc_dich_su_dung_dat_lam_dong": ("_classify_with_llm", {
        "CHUYỂN MỤC ĐÍCH": "don_chuyen_muc_dich", "GIẤY CHỨNG NHẬN": "giay_chung_nhan",
        "TRÍCH LỤC": "trich_luc_ban_do"}),
}


@pytest.fixture(autouse=True)
def _llm_gia(monkeypatch):
    monkeypatch.setattr(chung, "LLM_GIA", {**chung.LLM_GIA, **LLM_GIA})


@pytest.mark.parametrize("pipeline", _PIPELINES)
def test_khai_co_tach_o_ca_loi_va_tro_ly(pipeline):
    kiem_khai_bao(CASES[pipeline][0])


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
    items = await kiem_bat_tach(monkeypatch, pipeline, titles, khac_dong)
    # Ba giấy, ba dòng khác nhau: không giấy nào rơi chung dòng Đơn vì thiếu phân loại.
    assert len({chung._row(i) for i in items}) == 3


@pytest.mark.asyncio
async def test_dien_tich_tang_them_tep_quet_gop_vao_du_dong_3_va_4(monkeypatch):
    """1.116356: bật tách → mảnh đo đạc vào dòng 4, bản mô tả ranh giới vào dòng 3 (không chế độ thì chỉ một dòng)."""
    pipeline = "dang_ky_dien_tich_tang_them_lam_dong"
    items = await kiem_bat_tach(monkeypatch, pipeline, CASES[pipeline][1], (1, 2))
    assert {i["detectedType"]: i["componentIndex"] for i in items} == {
        "don_bien_dong": 1, "manh_do_dac": 4, "chung_minh_tang_them": 3}


@pytest.mark.asyncio
@pytest.mark.parametrize("pipeline", _PIPELINES)
@pytest.mark.parametrize("options", [{}, None, {"splitDocuments": False}])
async def test_tat_tach_dinh_nguyen_tep(monkeypatch, pipeline, options):
    await kiem_tat_tach(monkeypatch, pipeline, CASES[pipeline][1], options)


@pytest.mark.asyncio
@pytest.mark.parametrize("pipeline", _PIPELINES)
async def test_chia_giay_loi_quay_ve_khong_tach(monkeypatch, pipeline):
    await kiem_chia_loi(monkeypatch, pipeline, CASES[pipeline][1])
