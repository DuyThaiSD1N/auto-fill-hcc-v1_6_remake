"""Cài đặt "Tách giấy tờ" cho 6 thủ tục đất đai Lai Châu và 6 thủ tục đất đai Ninh Bình — dùng chung
``plan_tach_theo_trang`` như các thủ tục đất đai Bắc Ninh / Lâm Đồng.

Hợp đồng như test_bo_y_te_tach_giay_to.py (dùng lại các hàm ``kiem_*`` ở đó): BẬT tách thì PDF gộp chia theo trang, mỗi
giấy vào ĐÚNG dòng như khi tải riêng, không sót trang; TẮT tách đính nguyên tệp; LLM chia giấy lỗi quay về không tách.
Cấp lại GCN Lai Châu tự nén tệp quá 6 MB (``replaceFiles``): bật tách thì bản nén của tệp không cắt vẫn trả về đúng chỉ
số tệp gốc.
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
_DON_BIEN_DONG = "ĐƠN ĐĂNG KÝ BIẾN ĐỘNG ĐẤT ĐAI, TÀI SẢN GẮN LIỀN VỚI ĐẤT"
_TRICH_DO = "MẢNH TRÍCH ĐO BẢN ĐỒ ĐỊA CHÍNH THỬA ĐẤT"

# pipeline → (các key registry, tiêu đề trang đầu của 3 giấy trong tệp gộp, các giấy phải vào HAI dòng khác nhau)
CASES = {
    # --- Lai Châu
    "dinh_chinh_sai_sot": (("dinh-chinh-sai-sot",), [f"{_DON_BIEN_DONG} (Mẫu số 11/ĐK)", _GCN, _CCCD], (0, 1)),
    "dang_ky_dat_dai_tai_san": (
        ("dang-ky-dat-dai-tai-san-lan-dau-nguoi-o-nuoc-ngoai",),
        ["ĐƠN ĐĂNG KÝ ĐẤT ĐAI, TÀI SẢN GẮN LIỀN VỚI ĐẤT (Mẫu số 13)", _TRICH_DO, _CCCD], (0, 1)),
    "dang_ky_cap_giay_chung_nhan_doi_voi_toan_bo_dien_tich_dat_lai_chau": (
        ("dang-ky-cap-giay-chung-nhan-doi-voi-toan-bo-dien-tich-dat-lai-chau",),
        [f"{_DON_BIEN_DONG} (Mẫu số 16)", _GCN, "GIẤY ỦY QUYỀN"], (0, 2)),
    "chuyen_muc_dich_su_dung_dat_mien_nui_lai_chau": (
        ("chuyen-muc-dich-su-dung-dat-mien-nui-lai-chau",),
        ["ĐƠN ĐỀ NGHỊ CHUYỂN MỤC ĐÍCH SỬ DỤNG ĐẤT (Mẫu số 02)", "TRÍCH LỤC BẢN ĐỒ ĐỊA CHÍNH", _GCN], (0, 1)),
    "giao_dat_cho_thue_dat_lai_chau": (
        ("giao-dat-cho-thue-dat-lai-chau",),
        ["ĐƠN ĐỀ NGHỊ GIAO ĐẤT, CHO THUÊ ĐẤT (Mẫu số 01)", "QUYẾT ĐỊNH PHÊ DUYỆT DỰ ÁN ĐẦU TƯ", _CCCD], (0, 1)),
    "cap_lai_giay_chung_nhan_do_bi_mat_lai_chau": (
        ("cap-lai-giay-chung-nhan-do-bi-mat-lai-chau",), [f"{_DON_BIEN_DONG} (Mẫu số 16)", _GCN, _CCCD], (0, 1)),
    # --- Ninh Bình
    "giao_thue_chuyen_muc_dich_dat_ninh_binh": (
        ("giao-thue-chuyen-muc-dich-dat-ninh-binh",),
        ["ĐƠN ĐỀ NGHỊ CHO PHÉP CHUYỂN MỤC ĐÍCH SỬ DỤNG ĐẤT (Mẫu số 01)", _GCN, _CCCD], (0, 1)),
    "dinh_chinh_gcn_da_cap_ninh_binh": (
        ("dinh-chinh-gcn-da-cap-ninh-binh",), [f"{_DON_BIEN_DONG} (Mẫu số 18)", _GCN, _CCCD], (0, 1)),
    "dinh_chinh_da_cap_ninh_binh": (
        ("dinh-chinh-da-cap-ninh-binh",), [f"{_DON_BIEN_DONG} (Mẫu số 11/ĐK)", _GCN, _CCCD], (0, 1)),
    "dang_ky_dat_dai_lan_dau_ninh_binh": (
        ("dang-ky-dat-dai-lan-dau-ninh-binh",),
        ["ĐƠN ĐĂNG KÝ ĐẤT ĐAI, TÀI SẢN GẮN LIỀN VỚI ĐẤT (Mẫu số 15)", _TRICH_DO, _CCCD], (0, 1)),
    "cap_doi_gcn_ninh_binh": (
        ("cap-doi-gcn-ninh-binh",), [_TRICH_DO, f"{_DON_BIEN_DONG} (Mẫu số 11/ĐK)", _GCN], (0, 1)),
    "dang_ky_bien_dong_dat_dai_ninh_binh": (
        ("dang-ky-bien-dong-dat-dai-ninh-binh",),
        [f"{_DON_BIEN_DONG} (Mẫu số 18)", _GCN, "HỢP ĐỒNG CHUYỂN NHƯỢNG QUYỀN SỬ DỤNG ĐẤT"], (0, 1)),
}

# Planner chỉ phân loại bằng LLM (hoặc LLM trước, luật chỉ khi LLM im lặng): hàm phân loại giả theo chữ trên giấy (cơ chế
# ``LLM_GIA`` của file Bộ Y tế). Các planner còn lại xếp dòng bằng luật theo tiêu đề khi LLM giả trả rỗng.
_KHOP_GCN = {"GIẤY CHỨNG NHẬN QUYỀN": "land_certificate"}
LLM_GIA: dict[str, tuple[str, dict[str, object]]] = {
    "dang_ky_dat_dai_tai_san": ("_classify_with_llm", {
        "Mẫu số 13": "don_dang_ky", "TRÍCH ĐO": "so_do_trich_luc_trich_do", "CĂN CƯỚC": "identity"}),
    "giao_thue_chuyen_muc_dich_dat_ninh_binh": ("_classify_with_llm", {
        "CHUYỂN MỤC ĐÍCH": "don_mau_01", "GIẤY CHỨNG NHẬN QUYỀN": "gcn", "CĂN CƯỚC": "cccd"}),
    "dinh_chinh_da_cap_ninh_binh": ("_classify_with_llm", {
        "Mẫu số 11": "don_bien_dong", **_KHOP_GCN, "CĂN CƯỚC": "identity"}),
    "cap_doi_gcn_ninh_binh": ("_classify_with_llm", {
        "TRÍCH ĐO": "manh_trich_do", "Mẫu số 11": "don_bien_dong", **_KHOP_GCN}),
    "dang_ky_bien_dong_dat_dai_ninh_binh": ("_classify_with_llm", {
        "ĐƠN ĐĂNG KÝ BIẾN ĐỘNG": "don_bien_dong", **_KHOP_GCN, "HỢP ĐỒNG": "hop_dong_chuyen_quyen"}),
}
# Đăng ký lần đầu Ninh Bình: hàm phân loại trả (loại, tên đọc trên giấy) — giả riêng.
_LAN_DAU = "dang_ky_dat_dai_lan_dau_ninh_binh"
_LAN_DAU_THEO_CHU = {"Mẫu số 15": "don_dang_ky", "TRÍCH ĐO": "manh_trich_do", "CĂN CƯỚC": "identity"}

_PIPELINES = sorted(CASES)
_KEYS = [key for p in _PIPELINES for key in CASES[p][0]]


@pytest.fixture(autouse=True)
def _llm_gia(monkeypatch):
    monkeypatch.setattr(chung, "LLM_GIA", {**chung.LLM_GIA, **LLM_GIA})
    goc = chung._mock

    def mock(mp, pipeline, texts, segments):
        calls = goc(mp, pipeline, texts, segments)
        if pipeline == _LAN_DAU:
            async def fake_classify(documents, *_, **__):
                types = {}
                for doc in documents:
                    value = next((v for kw, v in _LAN_DAU_THEO_CHU.items() if kw in str(doc.get("text") or "")), None)
                    if value:
                        types[int(doc["index"])] = value
                return types, {}

            mp.setattr(modules(pipeline)[1], "_classify_with_llm", fake_classify)
        return calls

    monkeypatch.setattr(chung, "_mock", mock)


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
async def test_toan_bo_dien_tich_don_va_uy_quyen_scan_chung_tach_dung_hai_dong(monkeypatch):
    """1.115590: không tách thì tệp chung Đơn + Giấy ủy quyền đính nguyên vào cả dòng 1 và dòng 3; bật tách thì Đơn chỉ
    ở dòng 1, Giấy ủy quyền chỉ ở dòng 3."""
    pipeline = "dang_ky_cap_giay_chung_nhan_doi_voi_toan_bo_dien_tich_dat_lai_chau"
    dispatcher, _, _ = modules(pipeline)
    giay = chung._giay([f"{_DON_BIEN_DONG} (Mẫu số 16)", "GIẤY ỦY QUYỀN"])
    texts = {"bo.pdf": chung._paged([t for g in giay for t in g])}
    files = [chung._pdf("bo.pdf", sum(len(g) for g in giay))]

    chung._mock(monkeypatch, pipeline, texts, AssertionError("không gọi chia giấy"))
    khong = await dispatcher.plan(files, {}, None)
    assert sorted(i["slotIndex"] for i in khong["attachments"]) == [0, 2]
    assert all(not i.get("sourceSegments") for i in khong["attachments"])

    segments = [{"fileIndex": 0, "pages": [1, 2], "docType": "giay_to", "documentName": "Đơn đăng ký biến động"},
                {"fileIndex": 0, "pages": [3], "docType": "giay_to", "documentName": "Giấy ủy quyền"}]
    chung._mock(monkeypatch, pipeline, texts, segments)
    res = await dispatcher.plan(files, {"splitDocuments": True}, None)
    rows = {i["slotIndex"]: i["sourceSegments"] for i in res["attachments"]}
    assert rows == {0: [{"fileIndex": 0, "pageIndexes": [0, 1]}], 2: [{"fileIndex": 0, "pageIndexes": [2]}]}


@pytest.mark.asyncio
async def test_cap_lai_gcn_bat_tach_giu_ban_nen_cua_tep_khong_cat(monkeypatch):
    """Tệp quá 6 MB được nén (``replaceFiles``). Bật tách: tệp không cắt (một giấy) giữ bản nén theo chỉ số tệp GỐC; giấy
    đã cắt không thay được bằng bản nén → cảnh báo."""
    pipeline = "cap_lai_giay_chung_nhan_do_bi_mat_lai_chau"
    dispatcher, khong_tach, _ = modules(pipeline)
    monkeypatch.setattr(khong_tach, "_MAX_FILE_BYTES", 300)
    monkeypatch.setattr(khong_tach, "_shrink", lambda raw: (b"%PDF-nen", "muc-1"))

    giay = chung._giay([f"{_DON_BIEN_DONG} (Mẫu số 16)", _GCN])  # Đơn 2 trang + GCN 1 trang
    cccd = chung._giay([_CCCD])[0]  # một giấy một trang → không cắt
    texts = {"bo.pdf": chung._paged([t for g in giay for t in g]), "cccd.pdf": chung._paged(cccd)}
    files = [chung._pdf("bo.pdf", 3), chung._pdf("cccd.pdf", 1)]
    segments = [{"fileIndex": 0, "pages": [1, 2], "docType": "giay_to", "documentName": "Đơn"},
                {"fileIndex": 0, "pages": [3], "docType": "giay_to", "documentName": "Giấy chứng nhận"},
                {"fileIndex": 1, "pages": [1], "docType": "giay_to", "documentName": "Căn cước công dân"}]
    chung._mock(monkeypatch, pipeline, texts, segments)
    res = await dispatcher.plan(files, {"splitDocuments": True}, None)

    assert res["extracted"]["attachmentMode"] == "split"
    assert set(res["replaceFiles"]) == {"1"} and res["replaceFiles"]["1"]["name"] == "cccd.pdf"
    canh_bao = [e for e in res["errors"] if "sau khi cắt vẫn nặng quá 6 MB" in e]
    assert len(canh_bao) == 2
    rows = {(i.get("target"), i.get("slotIndex")) for i in res["attachments"]}
    assert ("fixed-slot", 0) in rows and ("fixed-slot", 1) in rows and ("new", None) in rows


@pytest.mark.asyncio
@pytest.mark.parametrize("pipeline", _PIPELINES)
@pytest.mark.parametrize("options", [{}, None, {"splitDocuments": False}])
async def test_tat_tach_dinh_nguyen_tep(monkeypatch, pipeline, options):
    await kiem_tat_tach(monkeypatch, pipeline, CASES[pipeline][1], options)


@pytest.mark.asyncio
@pytest.mark.parametrize("pipeline", _PIPELINES)
async def test_chia_giay_loi_quay_ve_khong_tach(monkeypatch, pipeline):
    await kiem_chia_loi(monkeypatch, pipeline, CASES[pipeline][1])
