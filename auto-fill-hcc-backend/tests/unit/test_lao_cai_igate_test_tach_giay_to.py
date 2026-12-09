"""Cài đặt "Tách giấy tờ" cho bản CỔNG TEST (dichvucongtest.laocai.gov.vn) của 18 thủ tục đất đai Lào Cai iGate — 17
pipeline dùng chung với bản cổng chính thức, tách bằng bộ chia trang của cổng Lào Cai
(``_shared/lao_cai_tach_giay_to.plan_with_split``, như 1.115684).

Hợp đồng: cờ ``supportsSplitDocuments`` CHỈ ở mục "<key>-test" (bản chính thức chưa khai → extension không gửi
``splitDocuments``, đính nguyên tệp như cũ). BẬT tách thì PDF gộp chia theo trang, mỗi giấy vào đúng dòng như khi tải
riêng, giấy không có dòng → "Giấy tờ khác", không sót trang; TẮT tách đính nguyên tệp; chia giấy lỗi → đính nguyên tệp.
"""

import importlib

import pytest

from app.attachments.schemas import AttachmentPlanResp
from app.pipelines._shared import lao_cai_tach_giay_to as engine
from app.procedures import registry
from app.services import ocr as ocr_service
from app.services.llm import client as llm_client
from tests.unit import test_bo_y_te_tach_giay_to as chung

# 17 pipeline vừa thêm chế độ tách → các mục "-test" dùng chúng.
PIPELINES = {
    "cap_gcn_nhan_chuyen_nhuong_igate_lao_cai": ["dang-ky-cap-gcn-nhan-chuyen-nhuong-du-an-bat-dong-san-igate-lao-cai"],
    "cho_thue_dat_thue_rung_igate_lao_cai": ["cho-thue-dat-thue-rung-igate-lao-cai"],
    "chuyen_doi_md_sd_dat_igate_lao_cai": ["chuyen-muc-dich-su-dung-dat-igate-lao-cai",
                                           "chuyen-muc-dich-su-dung-dat-khoan-1-dieu-175-igate-lao-cai"],
    "dang_ky_bien_dong_chia_tach_to_chuc_igate_lao_cai": ["dang-ky-bien-dong-chia-tach-to-chuc-igate-lao-cai"],
    "dang_ky_bien_dong_thoa_thuan_igate_lao_cai": ["dang-ky-bien-dong-thoa-thuan-thanh-vien-ho-gia-dinh-igate-lao-cai"],
    "dang_ky_cap_gcn_dien_tich_tang_them_thay_doi_ranh_gioi_igate_lao_cai": [
        "dang-ky-cap-gcn-dien-tich-tang-them-thay-doi-ranh-gioi-igate-lao-cai"],
    "dang_ky_dat_dai_lan_dau_ho_gia_dinh_igate_lao_cai": ["dang-ky-dat-dai-lan-dau-ho-gia-dinh-igate-lao-cai"],
    "dang_ky_gcn_chuyen_quyen_igate_lao_cai": ["dang-ky-gcn-chuyen-quyen-truoc-2024-igate-lao-cai"],
    "dieu_chinh_giao_dat_igate_lao_cai": ["dieu-chinh-quyet-dinh-giao-dat-igate-lao-cai"],
    "dk_dat_dai_gan_tai_san_igate_lao_cai": ["dang-ky-dat-dai-cap-gcn-lan-dau-to-chuc-igate-lao-cai"],
    "giao_thue_dat_igate_lao_cai": ["giao-thue-dat-igate-lao-cai"],
    "su_dung_dat_ket_hop_da_muc_dich_igate_lao_cai": ["su-dung-dat-ket-hop-da-muc-dich-cap-xa-igate-lao-cai"],
    "tang_cho_qsdd_nha_nuoc_chua_cap_gcn_igate_lao_cai": ["tang-cho-qsdd-nha-nuoc-chua-cap-gcn-igate-lao-cai"],
    "thu_hoi_gcn_igate_lao_cai": ["thu-hoi-gcn-cap-lan-dau-khong-dung-quy-dinh-igate-lao-cai"],
    "to_chuc_kinh_te_nhan_chuyen_nhuong_igate_lao_cai": ["to-chuc-kinh-te-nhan-chuyen-nhuong-qsdd-du-an-igate-lao-cai"],
    "xac_dinh_lai_dien_tich_dat_o_igate_lao_cai": ["xac-dinh-lai-dien-tich-dat-o-truoc-01-7-2004-igate-lao-cai"],
    "xac_nhan_tiep_tuc_dat_nong_nghiep_igate_lao_cai": ["xac-nhan-tiep-tuc-su-dung-dat-nong-nghiep-igate-lao-cai"],
}
_PIPELINES = sorted(PIPELINES)
_REAL_KEYS = [k for p in _PIPELINES for k in PIPELINES[p]]

_TITLES = ["ĐƠN ĐĂNG KÝ BIẾN ĐỘNG ĐẤT ĐAI, TÀI SẢN GẮN LIỀN VỚI ĐẤT (Mẫu số 11/ĐK)",
           "GIẤY CHỨNG NHẬN QUYỀN SỬ DỤNG ĐẤT, QUYỀN SỞ HỮU NHÀ Ở VÀ TÀI SẢN KHÁC GẮN LIỀN VỚI ĐẤT",
           "CĂN CƯỚC CÔNG DÂN Số định danh cá nhân 001090000001"]


def _modules(pipeline: str):
    base = f"app.pipelines.{pipeline}.attach"
    return (importlib.import_module(f"{base}.planner"), importlib.import_module(f"{base}.dinh_kem_khong_tach.planner"),
            importlib.import_module(f"{base}.dinh_kem_tach.planner"))


def _mock(monkeypatch, texts: dict[str, str], starts):
    """OCR giả (chữ nạp sẵn trước, rồi theo tên tệp); LLM phân loại của planner trả rỗng; lượt chia giấy giả trả
    ``starts`` ({tệp: [(trang đầu 0-based, tên)]}) hoặc ném lỗi."""
    calls = {"chia": 0}

    async def fake_ocr(files, **_):
        return [{"name": f["name"], "type": f.get("type"), "provider": "tiengnoi",
                 "text": ocr_service.preset_text(f.get("dataUrl") or "") or texts.get(f["name"], "")} for f in files]

    async def fake_segment(pages_by_file):
        calls["chia"] += 1
        if isinstance(starts, Exception):
            raise starts
        return starts

    async def fake_chat(messages, **_):
        return "{}"

    monkeypatch.setattr(ocr_service, "ocr_per_file", fake_ocr)
    monkeypatch.setattr(engine, "_segment", fake_segment)
    monkeypatch.setattr(llm_client, "chat", fake_chat)
    return calls


def _rows(items: list[dict]) -> dict:
    out: dict = {}
    for item in items:
        segments = item.get("sourceSegments")
        parts = ([(s["fileIndex"], tuple(s["pageIndexes"]) if s.get("pageIndexes") is not None else None)
                  for s in segments] if segments else
                 [(i, None) for i in (item.get("sourceFileIndexes") or [item["fileIndex"]])])
        row = (item.get("target"), item.get("componentIndex"), item.get("componentName"), item.get("slotIndex"),
               item.get("slotKey"))
        for part in parts:
            out.setdefault(part, set()).add(row)
    return out


# --------------------------------------------------------------------------------------
# KHAI BÁO
# --------------------------------------------------------------------------------------
def test_moi_muc_cong_test_lao_cai_khai_co_tach():
    tests = [p["key"] for p in registry.PROCEDURES
             if p["detect"].get("urlScope") == ["dichvucongtest.laocai.gov.vn/vi/"]]
    assert len(tests) == 26  # + 1.011441 / 1.011442 / 1.011443 đăng ký / thay đổi / xóa biện pháp bảo đảm (09/12/2026)
    assert all(registry.get_procedure(k)["supportsSplitDocuments"] is True for k in tests)


@pytest.mark.parametrize("key", _REAL_KEYS)
def test_ban_chinh_thuc_chua_khai_co_va_dung_chung_bo_dieu_phoi(key):
    """Bản cổng chính thức chưa bật tách (extension không gửi splitDocuments); bản test dùng CHUNG pipeline."""
    assert not registry.get_procedure(key).get("supportsSplitDocuments")
    assert registry.get_procedure(f"{key}-test")["supportsSplitDocuments"] is True
    assert registry.get_attach_pipeline(f"{key}-test") is registry.get_attach_pipeline(key)


# --------------------------------------------------------------------------------------
# ĐIỀU PHỐI
# --------------------------------------------------------------------------------------
@pytest.mark.asyncio
@pytest.mark.parametrize("pipeline", _PIPELINES)
async def test_dieu_phoi_chi_tach_khi_bat(monkeypatch, pipeline):
    dispatcher, khong_tach, tach = _modules(pipeline)
    calls = []

    def fake(name):
        async def run(files, options, session):
            calls.append(name)
            return {}
        return run

    monkeypatch.setattr(dispatcher, "plan_with_split", fake("tach"))
    monkeypatch.setattr(dispatcher, "plan_without_split", fake("khong_tach"))
    for options in ({"splitDocuments": True}, {}, None, {"splitDocuments": False}, {"splitDocuments": "true"}):
        await dispatcher.plan([], options, None)
    assert calls == ["tach", "khong_tach", "khong_tach", "khong_tach", "khong_tach"]


@pytest.mark.asyncio
@pytest.mark.parametrize("pipeline", _PIPELINES)
async def test_router_da_chia_hoac_client_khong_cat_trang_thi_khong_chia_lan_hai(monkeypatch, pipeline):
    _, khong_tach, tach = _modules(pipeline)
    calls = []

    async def fake_plan(files, options, session):
        calls.append("khong_tach")
        return {"attachments": []}

    async def fake_split(*_a, **_k):
        calls.append("chia")
        return {"attachments": []}

    monkeypatch.setattr(tach, "plan_without_split", fake_plan)
    monkeypatch.setattr(tach, "_chia_trang", fake_split)
    await tach.plan([], {"splitDocuments": True, engine.ALWAYS_SPLIT_OPTION: True}, None)
    await tach.plan([], {"splitDocuments": True, "supportsSourceSegments": False}, None)
    await tach.plan([], {"splitDocuments": True}, None)
    assert calls == ["khong_tach", "khong_tach", "chia"]


# --------------------------------------------------------------------------------------
# TÁCH
# --------------------------------------------------------------------------------------
@pytest.mark.asyncio
@pytest.mark.parametrize("pipeline", _PIPELINES)
async def test_bat_tach_moi_giay_vao_dung_dong_khong_sot_trang(monkeypatch, pipeline):
    dispatcher, _, _ = _modules(pipeline)
    giay = chung._giay(_TITLES)
    total = sum(len(g) for g in giay)

    # Mốc: mỗi giấy một tệp riêng, chế độ không tách.
    _mock(monkeypatch, {f"giay{k}.pdf": chung._paged(p) for k, p in enumerate(giay)}, AssertionError("không chia"))
    rieng = _rows((await dispatcher.plan([chung._pdf(f"giay{k}.pdf", len(p)) for k, p in enumerate(giay)], {},
                                         None))["attachments"])

    starts, first = [], 0
    for k, pages in enumerate(giay):
        starts.append((first, f"Giấy {k + 1}"))
        first += len(pages)
    calls = _mock(monkeypatch, {"bo.pdf": chung._paged([t for g in giay for t in g])}, {0: starts})
    res = await dispatcher.plan([chung._pdf("bo.pdf", total)], {"splitDocuments": True}, None)
    items = res["attachments"]

    assert calls["chia"] == 1
    AttachmentPlanResp.model_validate({"attachments": items})
    assert items and all(i.get("sourceSegments") for i in items)
    got = _rows(items)
    first = 0
    for k, pages in enumerate(giay):
        chosen = tuple(range(first, first + len(pages)))
        if (k, None) in rieng:
            assert got[(0, chosen)] == rieng[(k, None)], (pipeline, k)
        else:  # tải riêng không có dòng → chế độ tách đưa vào "Giấy tờ khác" có tên giấy, không bỏ
            assert {r[0] for r in got[(0, chosen)]} == {"new"}, (pipeline, k)
        first += len(pages)
    pages = sorted(p for i in items for s in i["sourceSegments"] for p in s["pageIndexes"])
    assert sorted(set(pages)) == list(range(total))


@pytest.mark.asyncio
@pytest.mark.parametrize("pipeline", _PIPELINES)
@pytest.mark.parametrize("options", [{}, None, {"splitDocuments": False}])
async def test_tat_tach_dinh_nguyen_tep(monkeypatch, pipeline, options):
    dispatcher, _, _ = _modules(pipeline)
    giay = chung._giay(_TITLES)
    calls = _mock(monkeypatch, {"bo.pdf": chung._paged([t for g in giay for t in g])}, AssertionError("không chia"))
    res = await dispatcher.plan([chung._pdf("bo.pdf", sum(len(g) for g in giay))], options, None)
    assert calls["chia"] == 0
    assert res["attachments"] and all(i["fileIndex"] == 0 and not i.get("sourceSegments") for i in res["attachments"])


@pytest.mark.asyncio
@pytest.mark.parametrize("pipeline", _PIPELINES)
async def test_chia_giay_loi_dinh_nguyen_tep(monkeypatch, pipeline):
    dispatcher, _, _ = _modules(pipeline)
    giay = chung._giay(_TITLES)
    texts = {"bo.pdf": chung._paged([t for g in giay for t in g])}
    files = [chung._pdf("bo.pdf", sum(len(g) for g in giay))]
    _mock(monkeypatch, texts, AssertionError("không chia"))
    khong = _rows((await dispatcher.plan(files, {}, None))["attachments"])
    calls = _mock(monkeypatch, texts, RuntimeError("LLM sập"))
    res = await dispatcher.plan(files, {"splitDocuments": True}, None)
    assert calls["chia"] == 1 and res["errors"][0] == "Tách giấy tờ: LLM sập — đính nguyên tệp."
    assert _rows(res["attachments"]) == khong
