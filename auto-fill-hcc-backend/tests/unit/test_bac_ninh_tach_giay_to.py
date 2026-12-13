"""Cài đặt "Tách giấy tờ" cho 13 thủ tục đất đai Bắc Ninh (11 pipeline) — dùng chung ``plan_tach_theo_trang`` như các
thủ tục Bắc Ninh đã tách cùng cổng (người cao tuổi, hỏa táng, nhà ở xã hội).

Hợp đồng như test_bo_y_te_tach_giay_to.py (dùng lại các hàm ``kiem_*`` ở đó): BẬT tách thì PDF gộp chia theo trang, mỗi
giấy vào ĐÚNG dòng như khi tải riêng, không sót trang; TẮT tách đính nguyên tệp; LLM chia giấy lỗi quay về không tách.
Biến động đất đai 1.115468 / 1.115470 chung planner, phân biệt bằng ``ma`` — bản thỏa thuận tách đúng bảng của nó.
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
_DON_18 = "ĐƠN ĐĂNG KÝ BIẾN ĐỘNG ĐẤT ĐAI, TÀI SẢN GẮN LIỀN VỚI ĐẤT (Mẫu số 18)"

# pipeline → (các key registry, tiêu đề trang đầu của 3 giấy trong tệp gộp, các giấy phải vào HAI dòng khác nhau)
CASES = {
    "dinh_chinh_sai_sot_bac_ninh": (("dinh-chinh-sai-sot-bac-ninh",), [_DON_18, _GCN, _CCCD], (0, 1)),
    # 1.115148 (11/12/2026, chỉ đính kèm): Văn bản đề nghị → TP-G12.00011111, giấy khác → "File đính kèm khác".
    "tinh_tien_su_dung_dat_nd_50_2026_bac_ninh": (
        ("tinh-tien-su-dung-dat-nd-50-2026-bac-ninh",),
        ["VĂN BẢN ĐỀ NGHỊ TÍNH HOẶC TÍNH LẠI TIỀN SỬ DỤNG ĐẤT", "THÔNG BÁO NỘP TIỀN SỬ DỤNG ĐẤT", _CCCD], (0, 1)),
    "giao_thue_chuyen_muc_dich_dat_bac_ninh": (
        ("giao-thue-chuyen-muc-dich-dat-bac-ninh",),
        ["ĐƠN ĐỀ NGHỊ CHO PHÉP CHUYỂN MỤC ĐÍCH SỬ DỤNG ĐẤT (Mẫu số 02)", _GCN, _CCCD], (0, 1)),
    "dang_ky_dat_dai_lan_dau_bac_ninh": (
        ("dang-ky-dat-dai-lan-dau-bac-ninh",),
        ["ĐƠN ĐĂNG KÝ ĐẤT ĐAI, TÀI SẢN GẮN LIỀN VỚI ĐẤT (Mẫu số 15)", "GIẤY CHỨNG NHẬN KẾT HÔN", _CCCD], (0, 1)),
    "thu_hoi_gcn_cap_sai_bac_ninh": (
        ("thu-hoi-gcn-cap-sai-bac-ninh",),
        ["BIÊN BẢN HỌP GIA ĐÌNH kiến nghị thu hồi Giấy chứng nhận", _GCN, _CCCD], (0, 1)),
    "dang_ky_bien_dong_chuyen_nhuong_bac_ninh": (
        ("dang-ky-bien-dong-chuyen-nhuong-bac-ninh",),
        [_DON_18, _GCN, "HỢP ĐỒNG CHUYỂN NHƯỢNG QUYỀN SỬ DỤNG ĐẤT"], (0, 1)),
    "dang_ky_bien_dong_dat_dai_bac_ninh": (
        ("dang-ky-bien-dong-dat-dai-bac-ninh", "dang-ky-bien-dong-thoa-thuan-bac-ninh"),
        [_DON_18, _GCN, "HỢP ĐỒNG CHUYỂN NHƯỢNG QUYỀN SỬ DỤNG ĐẤT"], (0, 1)),
    "xoa_dang_ky_bien_phap_bao_dam_bac_ninh": (
        ("xoa-dang-ky-bien-phap-bao-dam-bac-ninh",),
        ["PHIẾU YÊU CẦU XÓA ĐĂNG KÝ BIỆN PHÁP BẢO ĐẢM (Mẫu số 03a)", _GCN, _CCCD], (0, 1)),
    "dang_ky_bien_phap_bao_dam_bac_ninh": (
        ("dang-ky-bien-phap-bao-dam-bac-ninh",),
        ["PHIẾU YÊU CẦU ĐĂNG KÝ BIỆN PHÁP BẢO ĐẢM (Mẫu số 01a)", "HỢP ĐỒNG THẾ CHẤP QUYỀN SỬ DỤNG ĐẤT", _GCN], (0, 1)),
    "tach_hop_thua_dat_bac_ninh": (
        ("tach-hop-thua-dat-bac-ninh",),
        ["ĐƠN ĐỀ NGHỊ TÁCH THỬA ĐẤT, HỢP THỬA ĐẤT (Mẫu số 22)", "BẢN VẼ TÁCH THỬA ĐẤT, HỢP THỬA ĐẤT (Mẫu số 22a)",
         _GCN], (0, 1)),
    "dinh_chinh_gcn_da_cap_bac_ninh": (
        ("dinh-chinh-gcn-da-cap-bac-ninh", "dinh-chinh-gcn-da-cap-1115476-bac-ninh"), [_DON_18, _GCN, _CCCD], (0, 1)),
}
_CHUNG_MA = "dang_ky_bien_dong_dat_dai_bac_ninh"  # bộ điều phối nhận thêm tham số ``ma``



def _nhan(theo_chu: dict[str, str]) -> dict[str, dict[str, str]]:
    return {kw: {"label": label, "documentName": ""} for kw, label in theo_chu.items()}


# Planner chỉ phân loại bằng LLM (nhãn rút gọn của catalog.py): hàm phân loại giả theo chữ trên giấy (cơ chế
# ``LLM_GIA`` của file Bộ Y tế). Hai planner đính chính xếp dòng theo chữ OCR sẵn, không cần.
_KHOP_GIAY_TO = {"GIẤY CHỨNG NHẬN QUYỀN": "gcn", "CĂN CƯỚC": "cccd"}
LLM_GIA: dict[str, tuple[str, dict[str, object]]] = {
    "giao_thue_chuyen_muc_dich_dat_bac_ninh": ("_classify_with_llm", _nhan(
        {"CHUYỂN MỤC ĐÍCH": "don_chuyen_muc_dich", **_KHOP_GIAY_TO})),
    "dang_ky_dat_dai_lan_dau_bac_ninh": ("_classify_with_llm", _nhan(
        {"Mẫu số 15": "don_mau_15", "KẾT HÔN": "gcn_ket_hon", "CĂN CƯỚC": "cccd"})),
    "thu_hoi_gcn_cap_sai_bac_ninh": ("_classify_with_llm", _nhan(
        {"BIÊN BẢN HỌP": "van_ban_kien_nghi", **_KHOP_GIAY_TO})),
    "dang_ky_bien_dong_chuyen_nhuong_bac_ninh": ("_classify_with_llm", _nhan(
        {"ĐƠN ĐĂNG KÝ BIẾN ĐỘNG": "don_bien_dong", "HỢP ĐỒNG": "hop_dong_chuyen_quyen", **_KHOP_GIAY_TO})),
    "dang_ky_bien_dong_dat_dai_bac_ninh": ("_classify_with_llm", _nhan(
        {"ĐƠN ĐĂNG KÝ BIẾN ĐỘNG": "don_bien_dong", "HỢP ĐỒNG": "hop_dong_chuyen_quyen", **_KHOP_GIAY_TO})),
    "xoa_dang_ky_bien_phap_bao_dam_bac_ninh": ("_classify_with_llm", _nhan(
        {"PHIẾU YÊU CẦU XÓA": "phieu_yc_03a", **_KHOP_GIAY_TO})),
    "dang_ky_bien_phap_bao_dam_bac_ninh": ("_classify_with_llm", {
        "PHIẾU YÊU CẦU": {"labels": ["phieu_01a"], "documentName": ""},
        "HỢP ĐỒNG THẾ CHẤP": {"labels": ["hop_dong_bao_dam"], "documentName": ""},
        "GIẤY CHỨNG NHẬN QUYỀN": {"labels": ["gcn_qsdd"], "documentName": ""}}),
    "tach_hop_thua_dat_bac_ninh": ("_classify_with_llm", _nhan(
        {"ĐƠN ĐỀ NGHỊ TÁCH": "don_tach_thua", "BẢN VẼ": "ban_ve_tach_thua", **_KHOP_GIAY_TO})),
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
@pytest.mark.parametrize("pipeline", [p for p in _PIPELINES if p != _CHUNG_MA])
async def test_dieu_phoi_chi_tach_khi_bat_va_client_cat_duoc_trang(monkeypatch, pipeline):
    await kiem_dieu_phoi(monkeypatch, pipeline)


@pytest.mark.asyncio
async def test_bien_dong_dieu_phoi_truyen_ma_thu_tuc(monkeypatch):
    """1.115468 / 1.115470 chung planner: bộ điều phối giữ ``ma`` khi chọn tách / không tách."""
    from app.pipelines.dang_ky_bien_dong_dat_dai_bac_ninh import attach as goi
    from app.pipelines.dang_ky_bien_dong_dat_dai_bac_ninh.attach.dinh_kem_khong_tach import catalog

    dispatcher, khong_tach, tach = modules(_CHUNG_MA)
    calls = []

    def fake(name):
        async def run(files, options, session, ma):
            calls.append((name, ma))
            return {}
        return run

    monkeypatch.setattr(tach, "plan", fake("tach"))
    monkeypatch.setattr(khong_tach, "plan", fake("khong_tach"))
    await goi.plan([], {"splitDocuments": True}, None)
    await goi.plan_thoa_thuan([], {"splitDocuments": True}, None)
    await goi.plan_thoa_thuan([], {}, None)
    await dispatcher.plan([], {"splitDocuments": "true"}, None)
    assert calls == [("tach", catalog.MA_CHUYEN_QUYEN), ("tach", catalog.MA_THOA_THUAN),
                     ("khong_tach", catalog.MA_THOA_THUAN), ("khong_tach", catalog.MA_CHUYEN_QUYEN)]


@pytest.mark.asyncio
@pytest.mark.parametrize("pipeline", _PIPELINES)
async def test_bat_tach_moi_giay_vao_dung_dong_nhu_tai_rieng_khong_sot_trang(monkeypatch, pipeline):
    _, titles, khac_dong = CASES[pipeline]
    await kiem_bat_tach(monkeypatch, pipeline, titles, khac_dong)


@pytest.mark.asyncio
async def test_ban_thoa_thuan_tach_dung_bang_cua_no(monkeypatch):
    """1.115470: bật tách → giấy đã cắt chạy planner với ``ma`` bản thỏa thuận (bảng 18 thành phần riêng)."""
    from app.pipelines.dang_ky_bien_dong_dat_dai_bac_ninh import attach as goi

    _, titles, _ = CASES[_CHUNG_MA]
    # Bảng thỏa thuận: hợp đồng chuyển nhượng mang nhãn ``hd_chuyen_nhuong`` (bảng chuyển quyền là nhãn khác).
    monkeypatch.setitem(chung.LLM_GIA, _CHUNG_MA, ("_classify_with_llm", _nhan(
        {"ĐƠN ĐĂNG KÝ BIẾN ĐỘNG": "don_bien_dong", "HỢP ĐỒNG": "hd_chuyen_nhuong", **_KHOP_GIAY_TO})))
    giay = chung._giay(titles)
    total = sum(len(g) for g in giay)
    chung._mock(monkeypatch, _CHUNG_MA, {f"giay{k}.pdf": chung._paged(p) for k, p in enumerate(giay)},
                AssertionError("không chia"))
    rieng = chung._rows_by_source((await goi.plan_thoa_thuan(
        [chung._pdf(f"giay{k}.pdf", len(p)) for k, p in enumerate(giay)], {}, None))["attachments"])
    segments, start = [], 1
    for k, pages in enumerate(giay):
        segments.append({"fileIndex": 0, "pages": list(range(start, start + len(pages))), "docType": "giay_to",
                         "documentName": f"Giấy {k + 1}"})
        start += len(pages)
    chung._mock(monkeypatch, _CHUNG_MA, {"bo.pdf": chung._paged([t for g in giay for t in g])}, segments)
    res = await goi.plan_thoa_thuan([chung._pdf("bo.pdf", total)], {"splitDocuments": True}, None)
    got = chung._rows_by_source(res["attachments"])
    assert len({frozenset(rieng[(k, None)]) for k in range(len(giay))}) == len(giay)  # ba giấy, ba dòng khác nhau
    start = 0
    for k, pages in enumerate(giay):
        chosen = tuple(range(start, start + len(pages)))
        assert got.get((0, chosen), set()) == rieng.get((k, None), set()), k
        start += len(pages)


@pytest.mark.asyncio
@pytest.mark.parametrize("pipeline", _PIPELINES)
@pytest.mark.parametrize("options", [{}, None, {"splitDocuments": False}])
async def test_tat_tach_dinh_nguyen_tep(monkeypatch, pipeline, options):
    await kiem_tat_tach(monkeypatch, pipeline, CASES[pipeline][1], options)


@pytest.mark.asyncio
@pytest.mark.parametrize("pipeline", _PIPELINES)
async def test_chia_giay_loi_quay_ve_khong_tach(monkeypatch, pipeline):
    await kiem_chia_loi(monkeypatch, pipeline, CASES[pipeline][1])
