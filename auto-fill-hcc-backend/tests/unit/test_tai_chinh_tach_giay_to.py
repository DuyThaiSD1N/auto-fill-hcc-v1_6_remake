"""Cài đặt "Tách giấy tờ" cho 5 thủ tục lĩnh vực Bộ Tài chính: đăng ký thành lập công ty TNHH hai thành viên trở lên /
công ty cổ phần (cổng ĐKKD qua mạng) và 3 thủ tục [Lào Cai] chấp thuận / điều chỉnh chủ trương đầu tư.

Hai thủ tục thành lập công ty dùng chung các hàm ``kiem_*`` của test_bo_y_te_tach_giay_to.py. Module chủ trương đầu tư
có ba hàm ``plan_*`` (mỗi thủ tục một dòng đích, mỗi dòng cổng nhận tối đa 5 tệp) nên kiểm riêng: ≤ 5 giấy vào dòng chính
mang tên giấy; > 5 giấy tràn sang "Giấy tờ khác"; 1.009645 (không có "Giấy tờ khác") tách ra quá sức chứa thì đính
nguyên tệp.
"""

import inspect

import pytest

from app.attachments.schemas import AttachmentPlanResp
from app.pipelines.chu_truong_dau_tu_lao_cai.attach import planner as dieu_phoi
from app.pipelines.chu_truong_dau_tu_lao_cai.attach.dinh_kem_khong_tach import planner as khong_tach
from app.pipelines.chu_truong_dau_tu_lao_cai.attach.dinh_kem_tach import planner as tach
from app.procedures import registry
from tests.unit import test_bo_y_te_tach_giay_to as chung
from tests.unit.test_bo_y_te_tach_giay_to import (
    kiem_bat_tach,
    kiem_chia_loi,
    kiem_dieu_phoi,
    kiem_khai_bao,
    kiem_tat_tach,
    modules,
)

CASES = {
    "thanh_lap_ctythnn_2_nguoi": (
        ("thanh-lap-cong-ty-tnhh-hai-thanh-vien",),
        ["GIẤY ĐỀ NGHỊ ĐĂNG KÝ DOANH NGHIỆP Công ty trách nhiệm hữu hạn hai thành viên trở lên", "ĐIỀU LỆ CÔNG TY",
         "DANH SÁCH THÀNH VIÊN CÔNG TY TRÁCH NHIỆM HỮU HẠN HAI THÀNH VIÊN TRỞ LÊN"],
        (0, 1),
    ),
    "thanh_lap_cong_ty_tnhh_mot_thanh_vien": (
        ("thanh-lap-cong-ty-tnhh-mot-thanh-vien",),
        ["GIẤY ĐỀ NGHỊ ĐĂNG KÝ DOANH NGHIỆP CÔNG TY TRÁCH NHIỆM HỮU HẠN MỘT THÀNH VIÊN\n1. Tình trạng thành lập",
         "ĐIỀU LỆ CÔNG TY\nChương I\nĐiều 1. Tên công ty",
         "DANH SÁCH CHỦ SỞ HỮU HƯỞNG LỢI CỦA DOANH NGHIỆP\nKiểm soát doanh nghiệp"],
        (0, 1),
    ),
    "thanh_lap_ctcp": (
        ("thanh-lap-cong-ty-co-phan",),
        ["GIẤY ĐỀ NGHỊ ĐĂNG KÝ DOANH NGHIỆP Công ty cổ phần", "ĐIỀU LỆ CÔNG TY", "DANH SÁCH CỔ ĐÔNG SÁNG LẬP"],
        (0, 1),
    ),
}
_PIPELINES = sorted(CASES)

_CTDT = {
    "chap-thuan-dieu-chinh-chu-truong-dau-tu-bql-lao-cai": "plan_dieu_chinh_bql",
    "dieu-chinh-du-an-dau-tu-ubnd-tinh-lao-cai": "plan_dieu_chinh_ubnd",
    "chap-thuan-chu-truong-dau-tu-ubnd-tinh-lao-cai": "plan_chap_thuan_ubnd",
}


# --------------------------------------------------------------------------------------
# THÀNH LẬP CÔNG TY
# --------------------------------------------------------------------------------------
@pytest.mark.parametrize("key", [k for p in _PIPELINES for k in CASES[p][0]])
def test_khai_co_tach(key):
    kiem_khai_bao(key)


@pytest.mark.parametrize("pipeline", _PIPELINES)
def test_prompt_chia_trang_rieng_tung_thu_tuc(pipeline):
    _, _, t = modules(pipeline)
    assert "theo TỪNG TRANG" in t.SYSTEM_PROMPT and "hồ sơ" in t.SYSTEM_PROMPT


@pytest.mark.asyncio
@pytest.mark.parametrize("pipeline", _PIPELINES)
async def test_dieu_phoi_thanh_lap_cong_ty(monkeypatch, pipeline):
    await kiem_dieu_phoi(monkeypatch, pipeline)


@pytest.mark.asyncio
@pytest.mark.parametrize("pipeline", _PIPELINES)
async def test_bat_tach_thanh_lap_cong_ty_moi_giay_mot_loai_tai_lieu(monkeypatch, pipeline):
    _, titles, khac_dong = CASES[pipeline]
    await kiem_bat_tach(monkeypatch, pipeline, titles, khac_dong)


@pytest.mark.asyncio
@pytest.mark.parametrize("pipeline", _PIPELINES)
@pytest.mark.parametrize("options", [{}, None, {"splitDocuments": False}])
async def test_tat_tach_thanh_lap_cong_ty(monkeypatch, pipeline, options):
    await kiem_tat_tach(monkeypatch, pipeline, CASES[pipeline][1], options)


@pytest.mark.asyncio
@pytest.mark.parametrize("pipeline", _PIPELINES)
async def test_chia_giay_loi_thanh_lap_cong_ty(monkeypatch, pipeline):
    await kiem_chia_loi(monkeypatch, pipeline, CASES[pipeline][1])


# --------------------------------------------------------------------------------------
# CHỦ TRƯƠNG ĐẦU TƯ LÀO CAI
# --------------------------------------------------------------------------------------
def _bo(n: int):
    """PDF gộp n giấy, mỗi giấy 1 trang (giấy 1 là văn bản đề nghị) + danh sách đoạn mà lượt chia giấy giả trả."""
    titles = ["VĂN BẢN ĐỀ NGHỊ THỰC HIỆN DỰ ÁN ĐẦU TƯ"] + [f"TÀI LIỆU KÈM THEO SỐ {k}" for k in range(2, n + 1)]
    text = chung._paged([f"CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM\n{t}" for t in titles])
    segments = [{"fileIndex": 0, "pages": [k + 1], "docType": "giay_to", "documentName": f"Giấy {k + 1}"}
                for k in range(n)]
    return [chung._pdf("bo.pdf", n)], {"bo.pdf": text}, segments


def _mock_ctdt(monkeypatch, texts, segments):
    calls = chung._mock(monkeypatch, "thanh_lap_ctcp", texts, segments)

    async def fake_classify_one(index, text):
        de_nghi = "VĂN BẢN ĐỀ NGHỊ" in text
        return index, ("van_ban_de_nghi" if de_nghi else "other"), f"Tài liệu đầu tư {index + 1}"

    monkeypatch.setattr(khong_tach, "_classify_one", fake_classify_one)
    return calls


@pytest.mark.parametrize("key", list(_CTDT))
def test_chu_truong_dau_tu_khai_co_tach_va_tro_vao_bo_dieu_phoi(key):
    assert registry.get_procedure(key)["supportsSplitDocuments"] is True
    # Cổng Lào Cai bọc planner bằng lớp nén tệp quá 6 MB (lao_cai_nen_tep) → so với planner bên trong.
    assert inspect.unwrap(registry.get_attach_pipeline(key)) is getattr(dieu_phoi, _CTDT[key])


@pytest.mark.asyncio
@pytest.mark.parametrize("fn", sorted(set(_CTDT.values())))
async def test_chu_truong_dau_tu_dieu_phoi(monkeypatch, fn):
    calls = []

    def fake(name):
        async def run(files, options, session):
            calls.append(name)
            return {}
        return run

    monkeypatch.setattr(tach, fn, fake("tach"))
    monkeypatch.setattr(khong_tach, fn, fake("khong_tach"))
    for options in ({"splitDocuments": True}, {}, None, {"splitDocuments": "true"},
                    {"splitDocuments": True, "supportsSourceSegments": False}):
        await getattr(dieu_phoi, fn)([], options, None)
    assert calls == ["tach", "khong_tach", "khong_tach", "khong_tach", "khong_tach"]


@pytest.mark.asyncio
@pytest.mark.parametrize("fn", sorted(set(_CTDT.values())))
async def test_chu_truong_dau_tu_it_giay_vao_dong_chinh_mang_ten_giay(monkeypatch, fn):
    files, texts, segments = _bo(3)
    calls = _mock_ctdt(monkeypatch, texts, segments)
    res = await getattr(dieu_phoi, fn)(files, {"splitDocuments": True}, None)
    items = res["attachments"]
    AttachmentPlanResp.model_validate({"attachments": items})
    assert calls["chia_giay"] == 1 and res["extracted"]["attachmentMode"] == "split"
    assert [i["sourceSegments"] for i in items] == [[{"fileIndex": 0, "pageIndexes": [k]}] for k in range(3)]
    assert {i["target"] for i in items} == {"fixed-slot"} and len({i["slotKey"] for i in items}) == 1
    assert [i["documentName"] for i in items] == ["Giấy 1", "Giấy 2", "Giấy 3"]


@pytest.mark.asyncio
@pytest.mark.parametrize("fn", ["plan_dieu_chinh_bql", "plan_dieu_chinh_ubnd"])
async def test_chu_truong_dau_tu_nhieu_giay_tran_sang_giay_to_khac(monkeypatch, fn):
    files, texts, segments = _bo(7)
    _mock_ctdt(monkeypatch, texts, segments)
    res = await getattr(dieu_phoi, fn)(files, {"splitDocuments": True}, None)
    items = res["attachments"]
    fixed = [i for i in items if i["target"] == "fixed-slot"]
    other = [i for i in items if i["target"] == "new"]
    assert len(fixed) == khong_tach.MAX_FILES_PER_ROW and len(other) == 2
    assert fixed[0]["sourceSegments"] == [{"fileIndex": 0, "pageIndexes": [0]}]  # văn bản đề nghị đứng đầu
    # "Giấy tờ khác": tên LLM đặt (cũng là chữ gõ vào ô "Tên giấy tờ"), không bị đổi.
    assert [(i["documentName"], i["componentName"]) for i in other] == [
        ("Tài liệu đầu tư 6", "Tài liệu đầu tư 6"), ("Tài liệu đầu tư 7", "Tài liệu đầu tư 7")]
    pages = sorted(p for i in items for s in i["sourceSegments"] for p in s["pageIndexes"])
    assert pages == list(range(7))


@pytest.mark.asyncio
async def test_chap_thuan_ubnd_tach_qua_suc_chua_thi_dinh_nguyen_tep(monkeypatch):
    """1.009645 không có "Giấy tờ khác": 4 dòng × 5 tệp. Tách ra 25 giấy thì 5 giấy hết chỗ → đính nguyên tệp gộp vào
    dòng chính như chế độ không tách, kèm cảnh báo."""
    files, texts, segments = _bo(25)
    _mock_ctdt(monkeypatch, texts, segments)
    res = await dieu_phoi.plan_chap_thuan_ubnd(files, {"splitDocuments": True}, None)
    assert "vượt sức chứa" in res["errors"][0]
    assert [(i["fileIndex"], i.get("sourceSegments")) for i in res["attachments"]] == [(0, None)]
    assert res["attachments"][0]["slotKey"] == khong_tach.ROW_CHAP_THUAN_UBND["slotKey"]


@pytest.mark.asyncio
@pytest.mark.parametrize("fn", sorted(set(_CTDT.values())))
async def test_chu_truong_dau_tu_tat_tach_hoac_chia_loi_dinh_nguyen_tep(monkeypatch, fn):
    files, texts, segments = _bo(3)
    calls = _mock_ctdt(monkeypatch, texts, segments)
    tat = await getattr(dieu_phoi, fn)(files, {}, None)
    assert calls["chia_giay"] == 0
    assert [(i["fileIndex"], i.get("sourceSegments")) for i in tat["attachments"]] == [(0, None)]

    calls = _mock_ctdt(monkeypatch, texts, RuntimeError("LLM sập"))
    loi = await getattr(dieu_phoi, fn)(files, {"splitDocuments": True}, None)
    assert calls["chia_giay"] == 1 and loi["errors"][0] == "attachment_agent (tách): LLM sập — đính nguyên tệp."
    assert [(i["fileIndex"], i.get("sourceSegments")) for i in loi["attachments"]] == [(0, None)]
