"""Cài đặt "Tách giấy tờ" cho Đăng ký tạm trú (1.004194) và Đăng ký thường trú (1.004222) — Cổng DVC Bộ Công an, dùng
chung ``plan_tach_theo_trang``.

Planner không tách của hai thủ tục chọn MỘT nhóm trường hợp chỗ ở cho cả hồ sơ (sở hữu / được đồng ý / thuê, mượn, ở
nhờ) rồi xếp từng giấy vào dòng của nhóm đó. Bật tách: PDF gộp chia theo trang, mỗi giấy vào đúng dòng như khi tải
riêng, cùng nhóm trường hợp, không sót trang; tắt tách đính nguyên tệp; chia giấy lỗi quay về không tách. LLM phân loại
giả trả JSON đúng khuôn của planner (``case`` + ``documents``) theo chữ trên giấy.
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
_TITLES = ["TỜ KHAI THAY ĐỔI THÔNG TIN CƯ TRÚ (Mẫu CT01)", "HỢP ĐỒNG CHO THUÊ NHÀ Ở", _CCCD]
CASES = {
    "dang_ky_tam_tru": ("dang-ky-tam-tru",),
    "dang_ky_thuong_tru": ("dang-ky-thuong-tru",),
}
_LOAI = {"TỜ KHAI": "to_khai", "HỢP ĐỒNG": "hop_dong", "GIẤY CHỨNG NHẬN QUYỀN": "gcn", "CĂN CƯỚC": "cccd"}


@pytest.fixture
def llm_cu_tru(monkeypatch):
    """Thay hàm phân loại của planner không tách: một lượt cho cả hồ sơ, nhóm "thuê, mượn, ở nhờ"."""
    calls = []

    def apply(pipeline: str):
        _, khong_tach, _ = modules(pipeline)

        async def fake(documents):
            calls.append(len(documents))
            docs = []
            for doc in documents:
                loai = next((v for kw, v in _LOAI.items() if kw in str(doc.get("text") or "")), "other")
                docs.append({"index": doc["index"], "docType": loai, "documentName": ""})
            return {"case": "rented", "documents": docs}

        monkeypatch.setattr(khong_tach, "_classify_with_llm", fake)
        return calls

    return apply


@pytest.mark.parametrize("key", [k for keys in CASES.values() for k in keys])
def test_khai_co_tach_o_ca_loi_va_tro_ly(key):
    kiem_khai_bao(key)


@pytest.mark.parametrize("pipeline", sorted(CASES))
def test_prompt_chia_trang_rieng_tung_thu_tuc(pipeline):
    _, _, tach = modules(pipeline)
    assert "theo TỪNG TRANG" in tach.SYSTEM_PROMPT and "TỜ KHAI THAY ĐỔI THÔNG TIN CƯ TRÚ" in tach.SYSTEM_PROMPT


@pytest.mark.asyncio
@pytest.mark.parametrize("pipeline", sorted(CASES))
async def test_dieu_phoi_chi_tach_khi_bat_va_client_cat_duoc_trang(monkeypatch, pipeline):
    await kiem_dieu_phoi(monkeypatch, pipeline)


@pytest.mark.asyncio
@pytest.mark.parametrize("pipeline", sorted(CASES))
async def test_bat_tach_moi_giay_vao_dung_dong_cung_nhom_truong_hop(monkeypatch, llm_cu_tru, pipeline):
    calls = llm_cu_tru(pipeline)
    items = await kiem_bat_tach(monkeypatch, pipeline, _TITLES, (0, 1))
    # Một lượt phân loại cho mọi giấy đã cắt; tất cả trong CÙNG một nhóm trường hợp (thuê, mượn, ở nhờ).
    assert calls[-1] == 3
    assert len({(i.get("groupIndex"), i.get("groupLabel")) for i in items}) == 1
    assert {i["target"] for i in items} == {"bca-row"}


@pytest.mark.asyncio
@pytest.mark.parametrize("pipeline", sorted(CASES))
@pytest.mark.parametrize("options", [{}, None, {"splitDocuments": False}])
async def test_tat_tach_dinh_nguyen_tep(monkeypatch, llm_cu_tru, pipeline, options):
    llm_cu_tru(pipeline)
    await kiem_tat_tach(monkeypatch, pipeline, _TITLES, options)


@pytest.mark.asyncio
@pytest.mark.parametrize("pipeline", sorted(CASES))
async def test_chia_giay_loi_quay_ve_khong_tach(monkeypatch, llm_cu_tru, pipeline):
    llm_cu_tru(pipeline)
    await kiem_chia_loi(monkeypatch, pipeline, _TITLES)


def test_cac_thu_tuc_cu_tru_dung_chung_clean_name_van_import_duoc():
    """Năm thủ tục cư trú khác dùng lại ``_clean_name`` của planner thường trú (nay ở dinh_kem_khong_tach)."""
    import importlib

    for pkg in ("dieu_chinh_thong_tin_ve_cu_tru", "tach_ho", "xac_nhan_thong_tin_ve_cu_tru", "xoa_dang_ky_tam_tru",
                "xoa_dang_ky_thuong_tru"):
        module = importlib.import_module(f"app.pipelines.{pkg}.attach.dinh_kem_khong_tach.planner")
        assert module._clean_name("  Hợp   đồng thuê nhà ") == "Hợp đồng thuê nhà"
    assert chung  # dùng chung hàm kiem_* của file Bộ Y tế
