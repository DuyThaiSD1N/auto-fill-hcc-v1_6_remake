"""Cài đặt "Tách giấy tờ" cho 6 thủ tục NN&MT không theo tỉnh (thú y, thủy sản, tàu cá) và 13 thủ tục Bộ Tư pháp (hộ
tịch, trợ giúp pháp lý, luật sư, công chứng, khai tử liên thông, chứng thực, cấp bản sao từ sổ gốc, bầu tổ trưởng tổ
hòa giải) — dùng chung ``plan_tach_theo_trang``.

Hợp đồng như test_bo_y_te_tach_giay_to.py (dùng lại các hàm ``kiem_*`` ở đó): BẬT tách thì PDF gộp chia theo trang, mỗi
giấy vào ĐÚNG dòng như khi tải riêng, không sót trang; TẮT tách đính nguyên tệp; LLM chia giấy lỗi quay về không tách.
Nhóm chứng thực / đính kèm thuần (mode attach) thêm: đang tick "tách hồ sơ" (``splitMode``) thì KHÔNG tách giấy.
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
_GCN = "GIẤY CHỨNG NHẬN QUYỀN SỬ DỤNG ĐẤT, QUYỀN SỞ HỮU NHÀ Ở VÀ TÀI SẢN KHÁC GẮN LIỀN VỚI ĐẤT"

# pipeline → (các key registry, tiêu đề trang đầu của 3 giấy trong tệp gộp, các giấy phải vào HAI dòng khác nhau)
CASES = {
    # ---- NN&MT không theo tỉnh ----
    "cap_lai_CCHN_thu_y": (
        ("cap-lai-chung-chi-hanh-nghe-thu-y",),
        ["ĐƠN ĐĂNG KÝ CẤP LẠI CHỨNG CHỈ HÀNH NGHỀ THÚ Y (Mẫu 03.HNTY)", "CHỨNG CHỈ HÀNH NGHỀ THÚ Y Số đăng ký 01", _CCCD],
        None,
    ),
    "gia_han_chung_chi_hanh_nghe_thu_y": (
        ("gia-han-chung-chi-hanh-nghe-thu-y",),
        ["ĐƠN ĐĂNG KÝ GIA HẠN CHỨNG CHỈ HÀNH NGHỀ THÚ Y (Mẫu 02.HNTY)", "GIẤY KHÁM SỨC KHỎE",
         "BẰNG TỐT NGHIỆP ĐẠI HỌC ngành Thú y"],
        (0, 1),
    ),
    "cap_giay_phep_khai_thac_thuy_san": (
        ("cap-giay-phep-khai-thac-thuy-san",),
        ["ĐƠN ĐỀ NGHỊ CẤP GIẤY PHÉP KHAI THÁC THỦY SẢN (Mẫu số 04.KT)", _CCCD, "GIẤY CHỨNG NHẬN ĐĂNG KÝ TÀU CÁ"],
        None,
    ),
    "xoa_dang_ky_tau_ca": (
        ("xoa-dang-ky-tau-ca",),
        ["TỜ KHAI XÓA ĐĂNG KÝ TÀU CÁ (Mẫu số 10.ĐKT)", "GIẤY CHỨNG NHẬN XÓA ĐĂNG KÝ TÀU CÁ (Mẫu số 13.ĐKT)",
         "HỢP ĐỒNG MUA BÁN TÀU CÁ"],
        (0, 1),
    ),
    "cap_gcn_dang_ky_tau_ca": (
        ("cap-gcn-dang-ky-tau-ca",),
        ["TỜ KHAI ĐĂNG KÝ TÀU CÁ (Mẫu số 02a.ĐKT)", "HỢP ĐỒNG MUA BÁN TÀU CÁ",
         "GIẤY CHỨNG NHẬN AN TOÀN KỸ THUẬT TÀU CÁ"],
        (0, 1),
    ),
    "cap_van_ban_chap_thuan_tau_ca": (
        ("cap-van-ban-chap-thuan-tau-ca",),
        ["TỜ KHAI VỀ VIỆC CHẤP THUẬN ĐÓNG MỚI TÀU CÁ (Mẫu số 12.TC)", _CCCD, "GIẤY CHỨNG NHẬN ĐĂNG KÝ TÀU CÁ"],
        None,
    ),
    # ---- Bộ Tư pháp ----
    "xac_nhan_thong_tin_ho_tich": (
        ("xac-nhan-thong-tin-ho-tich",),
        ["TỜ KHAI ĐỀ NGHỊ XÁC NHẬN THÔNG TIN HỘ TỊCH", "GIẤY KHAI SINH", _CCCD],
        None,
    ),
    "yeu_cau_tro_giup_phap_ly": (
        ("yeu-cau-tro-giup-phap-ly",),
        ["THÔNG BÁO VỀ TRỢ GIÚP PHÁP LÝ (Mẫu 03)", "VĂN BẢN ỦY QUYỀN", "ĐƠN YÊU CẦU TRỢ GIÚP PHÁP LÝ (Mẫu 02-TP-TGPL)"],
        None,
    ),
    "khai_tu_lien_thong": (
        ("khai-tu-lien-thong",),
        ["TỜ KHAI ĐĂNG KÝ KHAI TỬ", "GIẤY BÁO TỬ", _CCCD],
        None,
    ),
    "cap_chung_chi_hanh_nghe_luat_su_mien_dao_tao_tap_su": (
        ("cap-chung-chi-hanh-nghe-luat-su-mien-dao-tao-tap-su",),
        ["GIẤY CHỨNG NHẬN SỨC KHỎE", "BẰNG CỬ NHÂN LUẬT", "QUYẾT ĐỊNH BỔ NHIỆM THẨM PHÁN"],
        None,
    ),
    "dang_ky_tham_du_kiem_tra_ket_qua_tap_su_hanh_nghe_cong_chung": (
        ("dang-ky-tham-du-kiem-tra-ket-qua-tap-su-hanh-nghe-cong-chung",),
        ["GIẤY ĐĂNG KÝ THAM DỰ KIỂM TRA KẾT QUẢ TẬP SỰ HÀNH NGHỀ CÔNG CHỨNG (Mẫu TP-TSCC-10)",
         "QUYẾT ĐỊNH CÔNG NHẬN HOÀN THÀNH TẬP SỰ HÀNH NGHỀ CÔNG CHỨNG", "BIÊN LAI THU PHÍ"],
        None,
    ),
    "chung_thuc_di_chuc": (("chung-thuc-di-chuc",), ["DI CHÚC", _GCN, _CCCD], None),
    "cap_ban_sao_so_goc": (("cap-ban-sao-so-goc",), ["GIẤY KHAI SINH", "GIẤY CHỨNG NHẬN KẾT HÔN", _CCCD], None),
    "bau_to_truong_to_hoa_giai": (
        ("bau-to-truong-to-hoa-giai",),
        ["BIÊN BẢN KẾT QUẢ BIỂU QUYẾT BẦU TỔ TRƯỞNG TỔ HÒA GIẢI (Mẫu 04)",
         "GIẤY ĐỀ NGHỊ CÔNG NHẬN TỔ TRƯỞNG TỔ HÒA GIẢI (Mẫu 07)", "DANH SÁCH ĐỀ NGHỊ CÔNG NHẬN HÒA GIẢI VIÊN (Mẫu 06)"],
        None,
    ),
    "chung_thuc_chu_ky_nguoi_dich_ctv": (
        ("chung-thuc-chu-ky-nguoi-dich-ctv", "chung-thuc-chu-ky-nguoi-dich-khong-ctv"),
        ["BẢN DỊCH giấy khai sinh", "GIẤY KHAI SINH", "BẢN DỊCH bằng tốt nghiệp"],
        (0, 1),
    ),
    "chung_thuc_phan_chia_di_san": (
        ("chung-thuc-phan-chia-di-san",),
        ["VĂN BẢN THỎA THUẬN PHÂN CHIA DI SẢN", _GCN, "TRÍCH LỤC KHAI TỬ"],
        None,
    ),
    "chung_thuc_sua_doi_giao_dich": (
        ("chung-thuc-sua-doi-bo-sung-huy-bo-giao-dich",),
        ["VĂN BẢN SỬA ĐỔI, BỔ SUNG HỢP ĐỒNG", "HỢP ĐỒNG CHUYỂN NHƯỢNG QUYỀN SỬ DỤNG ĐẤT đã được chứng thực", _GCN],
        None,
    ),
    "chung_thuc_tu_choi_di_san": (
        ("chung-thuc-tu-choi-nhan-di-san",),
        ["VĂN BẢN TỪ CHỐI NHẬN DI SẢN", _GCN, "TRÍCH LỤC KHAI TỬ"],
        None,
    ),
}

# Planner đọc splitDocuments để đổi cách xếp dòng: mốc "tải riêng" chạy cùng chế độ (không cắt trang được).
RIENG_OPTIONS = {"chung_thuc_phan_chia_di_san": {"splitDocuments": True, "supportsSourceSegments": False}}

# Ca tắt tách: tệp gộp có Tờ khai bản giấy thì planner hộ tịch bỏ CẢ tệp (dòng 1 dùng tờ khai điện tử) → dùng bộ giấy
# không có tờ khai để kiểm "đính nguyên tệp".
TAT_TITLES = {"xac_nhan_thong_tin_ho_tich": ["GIẤY KHAI SINH", _CCCD, "VĂN BẢN ỦY QUYỀN"]}

# Nhóm đính kèm thuần (mode attach): ô "tách hồ sơ" (splitMode) đang bật thì không tách giấy.
HO_SO_MODE = ["bau_to_truong_to_hoa_giai", "cap_ban_sao_so_goc", "chung_thuc_chu_ky_nguoi_dich_ctv", "chung_thuc_di_chuc",
              "chung_thuc_phan_chia_di_san", "chung_thuc_sua_doi_giao_dich", "chung_thuc_tu_choi_di_san"]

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
@pytest.mark.parametrize("pipeline", HO_SO_MODE)
async def test_dang_tick_tach_ho_so_thi_khong_tach_giay(monkeypatch, pipeline):
    dispatcher, khong_tach, tach = modules(pipeline)
    calls = []

    def fake(name):
        async def run(files, options, session):
            calls.append(name)
            return {}
        return run

    monkeypatch.setattr(tach, "plan", fake("tach"))
    monkeypatch.setattr(khong_tach, "plan", fake("khong_tach"))
    await dispatcher.plan([], {"splitDocuments": True, "splitMode": True}, None)
    await dispatcher.plan([], {"splitDocuments": True, "splitMode": False}, None)
    assert calls == ["khong_tach", "tach"]


@pytest.mark.asyncio
@pytest.mark.parametrize("pipeline", _PIPELINES)
async def test_bat_tach_moi_giay_vao_dung_dong_nhu_tai_rieng_khong_sot_trang(monkeypatch, pipeline):
    _, titles, khac_dong = CASES[pipeline]
    await kiem_bat_tach(monkeypatch, pipeline, titles, khac_dong, RIENG_OPTIONS.get(pipeline))


@pytest.mark.asyncio
@pytest.mark.parametrize("pipeline", _PIPELINES)
@pytest.mark.parametrize("options", [{}, None, {"splitDocuments": False}])
async def test_tat_tach_dinh_nguyen_tep(monkeypatch, pipeline, options):
    await kiem_tat_tach(monkeypatch, pipeline, TAT_TITLES.get(pipeline, CASES[pipeline][1]), options)


@pytest.mark.asyncio
@pytest.mark.parametrize("pipeline", _PIPELINES)
async def test_chia_giay_loi_quay_ve_khong_tach(monkeypatch, pipeline):
    await kiem_chia_loi(monkeypatch, pipeline, CASES[pipeline][1])


@pytest.mark.asyncio
async def test_chu_ky_nguoi_dich_moi_giay_mang_ten_giay_da_chuan_hoa(monkeypatch):
    """Chữ ký người dịch: planner không đọc chữ, đặt tên theo tên tệp → bật tách thì mỗi giấy đã cắt mang tên giấy của
    bước chia trang (đã chuẩn hóa theo ô "Tên tài liệu"); giấy đầu vào dòng cố định, giấy sau thêm thành phần mới."""
    pipeline = "chung_thuc_chu_ky_nguoi_dich_ctv"
    items = await kiem_bat_tach(monkeypatch, pipeline, CASES[pipeline][1], (0, 1))
    assert [i["documentName"] for i in items] == ["Giấy 1", "Giấy 2", "Giấy 3"]
    assert [i["target"] for i in items] == ["existing", "new", "new"]


def test_ten_tai_lieu_chu_ky_nguoi_dich_bo_ky_tu_cong_khong_nhan():
    from app.pipelines.chung_thuc_chu_ky_nguoi_dich_ctv.attach.dinh_kem_tach.planner import _ten_tai_lieu

    assert _ten_tai_lieu("Bản dịch Giấy khai sinh / Trích lục số 12.3") == "Bản dịch Giấy khai sinh Trích lục số 12 3"


@pytest.mark.asyncio
async def test_ho_tich_tach_cuu_giay_khai_sinh_trong_tep_gop_co_to_khai(monkeypatch):
    """Không tách: tệp gộp Tờ khai + Giấy khai sinh + CCCD bị nhận là tờ khai bản giấy → cả tệp thành thành phần mới
    mang tên tờ khai (không bỏ tệp). Bật tách: trang tờ khai thành thành phần mới, Giấy khai sinh và CCCD vào dòng 2
    "Giấy tờ, tài liệu có liên quan"."""
    pipeline = "xac_nhan_thong_tin_ho_tich"
    dispatcher, _, _ = modules(pipeline)
    giay = chung._giay(CASES[pipeline][1])
    files = [chung._pdf("bo.pdf", sum(len(g) for g in giay))]
    text = {"bo.pdf": chung._paged([t for g in giay for t in g])}

    chung._mock(monkeypatch, pipeline, text, AssertionError("không gọi chia giấy"))
    items = (await dispatcher.plan(files, {}, None))["attachments"]
    assert [(i["fileIndex"], i["target"], i["documentName"]) for i in items] == [
        (0, "new", "Tờ khai đề nghị xác nhận thông tin hộ tịch")]

    items = await kiem_bat_tach(monkeypatch, pipeline, CASES[pipeline][1], None)
    assert {tuple(i["sourceSegments"][0]["pageIndexes"]): i["componentIndex"] for i in items} == {
        (0, 1): None, (2,): 2, (3,): 2}
