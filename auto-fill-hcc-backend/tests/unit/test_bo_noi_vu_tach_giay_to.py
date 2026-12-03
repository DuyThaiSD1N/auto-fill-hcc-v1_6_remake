"""Cài đặt "Tách giấy tờ" cho 13 thủ tục Bộ Nội vụ (người có công, liệt sĩ, kháng chiến, mai táng dân công hỏa tuyến,
thi tuyển / xét tuyển công chức, viên chức) — dùng chung ``plan_tach_theo_trang``.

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
_PHIEU = "PHIẾU ĐĂNG KÝ DỰ TUYỂN (Mẫu số 01 ban hành kèm theo Nghị định)"

# pipeline → (các key registry, tiêu đề trang đầu của 3 giấy trong tệp gộp, các giấy phải vào HAI dòng khác nhau)
CASES = {
    "cap_bo_sung_cap_lai_giay_chung_nhan_nguoi_co_cong": (
        ("cap-bo-sung-cap-lai-giay-chung-nhan-nguoi-co-cong",),
        ["ĐƠN ĐỀ NGHỊ CẤP BỔ SUNG HOẶC CẤP LẠI GIẤY CHỨNG NHẬN (Mẫu số 25)", "GIẤY CHỨNG NHẬN NGƯỜI CÓ CÔNG VỚI CÁCH MẠNG",
         _CCCD],
        None,
    ),
    "bo_sung_than_nhan_liet_si": (
        ("bo-sung-than-nhan-liet-si",),
        ["ĐƠN ĐỀ NGHỊ SỬA ĐỔI, BỔ SUNG THÔNG TIN TRONG HỒ SƠ LIỆT SĨ (Mẫu số 26)", "GIẤY KHAI SINH", "CÔNG VĂN đề nghị"],
        (0, 1),
    ),
    "cap_trich_luc_sao_ho_so_nguoi_co_cong": (
        ("cap-trich-luc-sao-ho-so-nguoi-co-cong",),
        ["ĐƠN ĐỀ NGHỊ CẤP TRÍCH LỤC HOẶC SAO HỒ SƠ NGƯỜI CÓ CÔNG VỚI CÁCH MẠNG", _CCCD, "GIẤY KHAI SINH"],
        None,
    ),
    "cap_lai_to_quoc_ghi_cong": (
        ("cap-lai-to-quoc-ghi-cong",),
        ["ĐƠN ĐỀ NGHỊ CẤP ĐỔI, CẤP LẠI BẰNG \"TỔ QUỐC GHI CÔNG\" (Mẫu số 16)", "BẰNG TỔ QUỐC GHI CÔNG liệt sĩ Nguyễn Văn B", _CCCD],
        (0, 1),
    ),
    "tham_vieng_mo_liet_si": (
        ("tham-vieng-mo-liet-si",),
        ["ĐƠN ĐỀ NGHỊ THĂM VIẾNG MỘ LIỆT SĨ (Mẫu số 42)", "TRÍCH LỤC HỒ SƠ LIỆT SĨ",
         "GIẤY CHỨNG NHẬN GIA ĐÌNH LIỆT SĨ"],
        (0, 1),
    ),
    "giai_quyet_che_do_khang_chien": (
        ("giai-quyet-che-do-khang-chien",),
        ["BẢN KHAI ĐỀ NGHỊ GIẢI QUYẾT CHẾ ĐỘ NGƯỜI HOẠT ĐỘNG KHÁNG CHIẾN (Mẫu số 11)",
         "GIẤY CHỨNG NHẬN HUÂN CHƯƠNG KHÁNG CHIẾN", _CCCD],
        (0, 1),
    ),
    "mai_tang_dan_cong": (
        ("mai-tang-dan-cong-hoa-tuyen",),
        ["BẢN KHAI CỦA THÂN NHÂN ĐỀ NGHỊ HƯỞNG CHẾ ĐỘ MAI TÁNG PHÍ (Mẫu 02-MTP)",
         "BẢN TRÍCH SAO QUYẾT ĐỊNH VỀ VIỆC HƯỞNG TRỢ CẤP MỘT LẦN", "TRÍCH LỤC KHAI TỬ (Bản sao)"],
        (1, 2),
    ),
    "xet_tuyen_vien_chuc": (("xet-tuyen-vien-chuc",), [_PHIEU, _CCCD, "BẰNG TỐT NGHIỆP ĐẠI HỌC"], None),
    "xet_tuyen_vien_chuc_lai_chau": (("xet-tuyen-vien-chuc-lai-chau",), [_PHIEU, _CCCD, "BẰNG TỐT NGHIỆP ĐẠI HỌC"], None),
    "xet_tuyen_cong_chuc": (("xet-tuyen-cong-chuc",), [_PHIEU, _CCCD, "BẰNG TỐT NGHIỆP ĐẠI HỌC"], None),
    "thi_tuyen_cong_chuc": (("thi-tuyen-cong-chuc",), [_PHIEU, _CCCD, "BẰNG TỐT NGHIỆP ĐẠI HỌC"], None),
    "thi_tuyen_cong_chuc_mot_cua_moha": (
        ("thi-tuyen-cong-chuc-mot-cua-moha",), [_PHIEU, _CCCD, "BẰNG TỐT NGHIỆP ĐẠI HỌC"], None),
    "sua_doi_thong_tin_ho_so_nguoi_co_cong": (
        ("sua-doi-thong-tin-ho-so-nguoi-co-cong",),
        ["ĐƠN ĐỀ NGHỊ SỬA ĐỔI, BỔ SUNG THÔNG TIN CÁ NHÂN TRONG HỒ SƠ NGƯỜI CÓ CÔNG (Mẫu số 26)", "GIẤY KHAI SINH", _CCCD],
        None,
    ),
}

# Planner chỉ phân loại bằng LLM: hàm phân loại giả (cơ chế ``LLM_GIA`` của file Bộ Y tế).
LLM_GIA: dict[str, tuple[str, dict[str, object]]] = {}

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


@pytest.mark.asyncio
async def test_xet_tuyen_lai_chau_moi_giay_mang_ten_cua_buoc_chia_trang(monkeypatch):
    """Lai Châu: planner không tách đặt tên trung tính "Hồ sơ dự tuyển viên chức N"; bật tách thì mỗi giấy đã cắt
    mang tên giấy của bước chia trang, vẫn chung một ô Phiếu đăng ký."""
    pipeline = "xet_tuyen_vien_chuc_lai_chau"
    items = await kiem_bat_tach(monkeypatch, pipeline, CASES[pipeline][1], None)
    assert [i["documentName"] for i in items] == ["Giấy 1", "Giấy 2", "Giấy 3"]
    assert len({i["slotKey"] for i in items}) == 1


def test_xet_tuyen_lai_chau_ten_trung_hoac_rong_khong_doi():
    from app.pipelines.xet_tuyen_vien_chuc_lai_chau.attach.dinh_kem_tach.planner import dat_ten_theo_giay

    result = {
        "attachments": [
            {"fileName": "bo.pdf", "documentName": "Hồ sơ dự tuyển viên chức",
             "sourceSegments": [{"fileIndex": 0, "pageIndexes": [0, 1]}]},
            {"fileName": "bo.pdf", "documentName": "Hồ sơ dự tuyển viên chức 2",
             "sourceSegments": [{"fileIndex": 0, "pageIndexes": [2]}]},
            {"fileName": "bo.pdf", "documentName": "Hồ sơ dự tuyển viên chức 3",
             "sourceSegments": [{"fileIndex": 0, "pageIndexes": [3]}]},
            {"fileName": "anh.jpg", "documentName": "Hồ sơ dự tuyển viên chức 4"},
        ],
        "extracted": {"tachGiayTo": [
            {"fileName": "bo.pdf", "name": "Căn cước công dân", "pages": [1, 2]},
            {"fileName": "bo.pdf", "name": "Căn cước công dân", "pages": [3]},
            {"fileName": "bo.pdf", "name": "", "pages": [4]},
            {"fileName": "anh.jpg", "name": "Bằng", "pages": "cả tệp"},
        ]},
    }
    names = [i["documentName"] for i in dat_ten_theo_giay(result)["attachments"]]
    assert names == ["Căn cước công dân", "Căn cước công dân 2", "Hồ sơ dự tuyển viên chức 3",
                     "Hồ sơ dự tuyển viên chức 4"]
