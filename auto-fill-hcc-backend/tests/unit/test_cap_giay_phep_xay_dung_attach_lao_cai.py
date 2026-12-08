"""GPXD đính kèm: nhà ở riêng lẻ STT 1/2/4, riêng phường Cam Đường (Lào Cai) STT 12/13/16; tên Đơn kèm họ tên chủ đầu tư. Dữ liệu giả."""

import pytest

from app.pipelines.cap_giay_phep_xay_dung.attach.dinh_kem_khong_tach import planner
from app.process.schemas import FileItem

_FILES = [{"name": n, "type": "application/pdf"} for n in ("don.pdf", "gcn.pdf", "banve.pdf", "camket.pdf")]
_OCR = [{"name": f["name"], "text": "ocr"} for f in _FILES]
_LLM = {
    0: {"type": "building_permit_application", "title": "Đơn đề nghị cấp giấy phép xây dựng", "chuDauTu": "Nguyễn Văn A"},
    1: {"type": "land_legal_document", "title": "Giấy chứng nhận"},
    2: {"type": "construction_design_drawings", "title": "Bản vẽ"},
    3: {"type": "safety_commitment", "title": "Bản cam kết"},
}


def _stt(nhanh):
    items, _, _ = planner.build_plan_items(_FILES, _OCR, _LLM, nhanh)
    return {it["fileName"]: it["componentIndex"] for it in items}, items


def test_khoi_khong_theo_tuyen_stt_1_2_4_cam_ket_vao_ban_ve():
    stt, items = _stt("khong_theo_tuyen")
    assert stt == {"don.pdf": 1, "gcn.pdf": 2, "banve.pdf": 4, "camket.pdf": 4}
    assert all(it["slotIndex"] == it["componentIndex"] - 1 for it in items)
    assert all(it["slotKey"].startswith("gpxd_ktt_") for it in items)


def test_nha_o_rieng_le_moi_tai_khoan_vao_1_2_4():
    """17/11/2026: nhà ở riêng lẻ chuyển từ 12/13/16 lên 1/2/4 cho mọi tài khoản, không cần cờ Lào Cai."""
    stt, items = _stt("nha_o_rieng_le")
    assert stt == {"don.pdf": 1, "gcn.pdf": 2, "banve.pdf": 4, "camket.pdf": 4}
    assert all(it["slotIndex"] == it["componentIndex"] - 1 for it in items)
    assert all(it["slotKey"].startswith("gpxd_nrl_") for it in items)


def test_ten_don_kem_ten_chu_dau_tu_khong_ghi_ca_ho_ten():
    _, items = _stt("nha_o_rieng_le")
    names = {it["fileName"]: it["documentName"] for it in items}
    # Chỉ kèm TÊN (chữ cuối họ tên) của chủ đầu tư, không ghi đủ họ và tên vào tên tệp nộp lên cổng.
    assert names["don.pdf"] == "Đơn đề nghị cấp giấy phép xây dựng A"
    assert "Nguyễn" not in names["don.pdf"] and "A" not in names["gcn.pdf"].split()
    assert planner._label_for_type("building_permit_application", "", "Nguyễn Thị Phương Thảo Hoài") == (
        "Đơn đề nghị cấp giấy phép xây dựng Hoài")


def test_khoi_12_cam_duong_stt_12_13_16_cam_ket_vao_ban_ve():
    stt, items = _stt("nha_o_rieng_le_khoi_12")
    assert stt == {"don.pdf": 12, "gcn.pdf": 13, "banve.pdf": 16, "camket.pdf": 16}
    assert all(it["slotIndex"] == it["componentIndex"] - 1 for it in items)
    # slotKey "gpxd_*" không có trong FIXED_SLOT_KEYWORDS → extension đi thẳng theo slotIndex.
    assert all(it["slotKey"].startswith("gpxd_nrl12_") for it in items)
    assert next(it for it in items if it["fileName"] == "banve.pdf")["componentName"].startswith(
        "Bộ bản vẽ thiết kế xây dựng kèm theo")


_CAM_DUONG = {"tinh": "Tỉnh Lào Cai", "xa": "Phường Cam Đường"}


def test_hook_chi_bat_cho_tai_khoan_cam_duong_lao_cai():
    key = planner.PROCEDURE_KEY
    assert planner.with_account_attach_options({}, _CAM_DUONG, key)[planner.KHOI_12_OPTION] is True
    # Xã/phường khác của Lào Cai, tỉnh khác, thủ tục khác: không bật; client tự gửi cờ (mới hay cũ) thì bị bỏ.
    for user, proc in (({"tinh": "Tỉnh Lào Cai", "xa": "Phường Yên Bái"}, key), ({"tinh": "Hà Nội"}, key),
                       (_CAM_DUONG, "thu-tuc-khac"), (None, key)):
        got = planner.with_account_attach_options(
            {planner.KHOI_12_OPTION: True, "_gpxdKhoiKhongTheoTuyen": True}, user, proc)
        assert planner.KHOI_12_OPTION not in got and "_gpxdKhoiKhongTheoTuyen" not in got


async def _plan_stt(monkeypatch, options):
    async def fake_ocr(files):
        return [{"name": f["name"], "text": "ocr"} for f in files]

    async def fake_llm(docs):
        return {d["index"]: _LLM[d["index"]] for d in docs}, "nha_o_rieng_le"

    monkeypatch.setattr(planner.ocr, "ocr_per_file", fake_ocr)
    monkeypatch.setattr(planner, "_classify_with_llm", fake_llm)
    files = [FileItem(name=f["name"], type=f["type"], role="attachment", dataUrl="data:application/pdf;base64,JVBERi0=") for f in _FILES]
    out = await planner.plan(files, options)
    return {it["fileName"]: it["componentIndex"] for it in out["attachments"]}, out["extracted"]["congTrinhNhanh"]


@pytest.mark.asyncio
async def test_plan_cam_duong_vao_12_13_16_con_lai_1_2_4(monkeypatch):
    key = planner.PROCEDURE_KEY
    cam_duong = planner.with_account_attach_options({}, _CAM_DUONG, key)
    stt, nhanh = await _plan_stt(monkeypatch, cam_duong)
    assert stt == {"don.pdf": 12, "gcn.pdf": 13, "banve.pdf": 16, "camket.pdf": 16}
    assert nhanh == "nha_o_rieng_le_khoi_12"
    for user in ({"tinh": "Tỉnh Lào Cai", "xa": "Phường Yên Bái"}, {"tinh": "Tỉnh Lai Châu", "xa": "Phường Đoàn Kết"}):
        stt, nhanh = await _plan_stt(monkeypatch, planner.with_account_attach_options({}, user, key))
        assert stt == {"don.pdf": 1, "gcn.pdf": 2, "banve.pdf": 4, "camket.pdf": 4}
        assert nhanh == "nha_o_rieng_le"
