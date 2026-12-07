"""Tên giấy chưa xếp loại (dồn dòng cố định) ở 4 thủ tục Bộ Y tế: lấy tiêu đề LLM đọc trên giấy, làm sạch (bỏ ngoặc,
đuôi tệp, ≤45 ký tự), không có thì tên tệp bỏ đuôi; hai giấy lạ cùng tiêu đề cùng dòng được đánh số."""

import pytest

from app.pipelines.cap_lai_giay_phep_hanh_nghe_truoc_2024.attach.dinh_kem_khong_tach import planner as gphn_2024
from app.pipelines.cap_moi_giay_phep_hoat_dong_kham_benh_chua_benh.attach.dinh_kem_khong_tach import planner as kcb_moi
from app.pipelines.dieu_chinh_giay_phep_hanh_nghe_chuyen_tiep.attach import planner as gphn_dc
from app.pipelines.dieu_chinh_giay_phep_hoat_dong_kcb.attach.dinh_kem_khong_tach import planner as kcb_dc

_FILES = [{"name": n, "type": "application/pdf"} for n in ("scan_0001.pdf", "scan_0002.pdf", "IMG_1.jpg", "zalo.pdf")]
_TITLES = {0: "Giấy ủy quyền", 1: "Giấy ủy quyền", 2: "Quyết định (bản sao) số 12.pdf"}
_WANT = ["Giấy ủy quyền", "Giấy ủy quyền 2", "Quyết định bản sao số 12", "zalo"]


@pytest.mark.parametrize("planner,other", [
    (gphn_dc, "other"), (kcb_dc, "other"), (gphn_2024, "other"), (kcb_moi, ["other"]),
])
def test_giay_la_lay_tieu_de_llm_va_khu_trung(planner, other):
    items, _, _ = planner.build_plan_items(_FILES, {i: other for i in range(4)}, llm_titles=_TITLES)
    assert [i["documentName"] for i in sorted(items, key=lambda i: i["fileIndex"])] == _WANT
    assert len({i["componentName"] for i in items}) == 1


@pytest.mark.parametrize("planner", [gphn_dc, kcb_dc, gphn_2024, kcb_moi])
async def test_classify_tra_ten_giay(planner, monkeypatch):
    async def fake_chat(messages, **kwargs):
        return '{"documents":[{"index":0,"docType":"other","docTypes":["other"],"tenGiay":"Giấy ủy quyền"}]}'

    monkeypatch.setattr(planner.client, "chat", fake_chat)
    titles: dict[int, str] = {}
    types = await planner._classify_with_llm([{"index": 3, "name": "x.pdf", "text": "x"}], None, titles)
    assert list(types) == [3] and titles == {3: "Giấy ủy quyền"}
