"""Cài đặt "Tách giấy tờ" cho 2 thủ tục cổng DVC Bộ GD&ĐT (dvc.moet.gov.vn): cấp bản sao văn bằng, chứng chỉ từ sổ gốc
(3.000465) và đề nghị miễn, giảm học phí GDNN, GDĐH tư thục (1.014335) — dùng chung ``plan_tach_theo_trang``.

Hợp đồng như test_bo_y_te_tach_giay_to.py (dùng lại các hàm ``kiem_*`` ở đó): BẬT tách thì PDF gộp chia theo trang, mỗi
giấy vào ĐÚNG dòng như khi tải riêng, không sót trang; TẮT tách đính nguyên tệp; LLM chia giấy lỗi quay về không tách.
Cả hai planner có luật theo tiêu đề dự phòng cho LLM nên không cần hàm phân loại giả.
"""

import pytest

from tests.unit.test_bo_y_te_tach_giay_to import (
    kiem_bat_tach,
    kiem_chia_loi,
    kiem_dieu_phoi,
    kiem_khai_bao,
    kiem_tat_tach,
    modules,
)

_CCCD = "CĂN CƯỚC CÔNG DÂN Số định danh cá nhân 001090000001"

# pipeline → (key registry, tiêu đề trang đầu của 3 giấy trong tệp gộp, hai giấy phải vào HAI dòng khác nhau)
CASES = {
    "cap_ban_sao_van_bang_so_goc": (
        "cap-ban-sao-van-bang-so-goc",
        ["PHIẾU YÊU CẦU CẤP BẢN SAO VĂN BẰNG, CHỨNG CHỈ TỪ SỔ GỐC (Mẫu BM04)", "GIẤY ỦY QUYỀN",
         "BẰNG TỐT NGHIỆP TRUNG HỌC PHỔ THÔNG Số vào sổ cấp bằng: 123"],
        (0, 1)),
    "mien_giam_hoc_phi_gdnn_dai_hoc_tu_thuc": (
        "mien-giam-hoc-phi-gdnn-dai-hoc-tu-thuc",
        ["ĐƠN ĐỀ NGHỊ CHI TRẢ TIỀN MIỄN, GIẢM HỌC PHÍ (Phụ lục IV)",
         "GIẤY XÁC NHẬN (Phụ lục V) Nhà trường xác nhận sinh viên thuộc đối tượng miễn, giảm học phí", _CCCD],
        (0, 1)),
}
_PIPELINES = sorted(CASES)


@pytest.mark.parametrize("pipeline", _PIPELINES)
def test_khai_co_tach_o_ca_loi_va_tro_ly(pipeline):
    kiem_khai_bao(CASES[pipeline][0])


@pytest.mark.parametrize("pipeline", _PIPELINES)
def test_prompt_chia_trang_rieng_tung_thu_tuc(pipeline):
    _, _, tach = modules(pipeline)
    assert "theo TỪNG TRANG" in tach.SYSTEM_PROMPT and "hồ sơ đề nghị" in tach.SYSTEM_PROMPT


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
async def test_van_bang_phieu_va_van_bang_cung_dong_don_uy_quyen_dong_rieng(monkeypatch):
    """3.000465: Phiếu BM04 + bản photo văn bằng đã cắt cùng vào dòng "Đơn đề nghị", giấy ủy quyền vào dòng riêng."""
    items = await kiem_bat_tach(monkeypatch, "cap_ban_sao_van_bang_so_goc", CASES["cap_ban_sao_van_bang_so_goc"][1],
                                (0, 1))
    by_type = {i["detectedType"]: i["componentName"] for i in items}
    assert by_type["don_bm04"] == by_type["van_bang"] == "đề nghị cấp bản sao"
    assert by_type["uy_quyen"] == "người đại diện theo ủy quyền"


@pytest.mark.asyncio
async def test_hoc_phi_moi_giay_da_cat_mot_ten_rieng(monkeypatch):
    """1.014335: cổng coi tệp trùng tên trên một dòng là đã đính → mỗi giấy đã cắt một tên riêng theo loại giấy."""
    items = await kiem_bat_tach(monkeypatch, "mien_giam_hoc_phi_gdnn_dai_hoc_tu_thuc",
                                CASES["mien_giam_hoc_phi_gdnn_dai_hoc_tu_thuc"][1], (0, 1))
    names = [i["documentName"] for i in items]
    assert len(names) == len(set(names)) == 3
    assert {i["detectedType"] for i in items} == {"don_pl4", "gxn_pl5", "cccd"}


@pytest.mark.asyncio
@pytest.mark.parametrize("pipeline", _PIPELINES)
@pytest.mark.parametrize("options", [{}, None, {"splitDocuments": False}])
async def test_tat_tach_dinh_nguyen_tep(monkeypatch, pipeline, options):
    await kiem_tat_tach(monkeypatch, pipeline, CASES[pipeline][1], options)


@pytest.mark.asyncio
@pytest.mark.parametrize("pipeline", _PIPELINES)
async def test_chia_giay_loi_quay_ve_khong_tach(monkeypatch, pipeline):
    await kiem_chia_loi(monkeypatch, pipeline, CASES[pipeline][1])
