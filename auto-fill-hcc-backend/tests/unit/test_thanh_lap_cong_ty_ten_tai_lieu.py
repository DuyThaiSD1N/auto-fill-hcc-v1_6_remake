"""Tên tài liệu đính kèm thành lập công ty (cổ phần, TNHH hai thành viên): tên thành tên tệp nộp lên cổng → ≤45 ký
tự, không ngoặc / "/" / dấu chấm / đuôi; giấy lạ = tiêu đề LLM → tên tệp bỏ đuôi → "Giấy tờ kèm theo"; trùng " 2".
Nhãn cổng (componentName) giữ nguyên chữ để khớp option. Dữ liệu giả."""

import asyncio

import pytest

from app.pipelines.thanh_lap_ctcp.attach.dinh_kem_khong_tach import planner as ctcp
from app.pipelines.thanh_lap_ctythnn_2_nguoi.attach.dinh_kem_khong_tach import planner as tnhh2
from app.process.schemas import FileItem
from app.services import ocr


def _plan(monkeypatch, module, names, llm_result):
    async def fake_ocr(files):
        return [{"name": f["name"], "text": "NỘI DUNG GIẤY TỜ"} for f in files]

    async def fake_llm(_docs):
        return llm_result

    monkeypatch.setattr(ocr, "ocr_per_file", fake_ocr)
    monkeypatch.setattr(module, "_classify_with_llm", fake_llm)
    files = [FileItem(name=name, type="application/pdf", dataUrl="data:application/pdf;base64,AAA", role="attachment")
             for name in names]
    return asyncio.run(module.plan(files))["attachments"]


@pytest.mark.parametrize("module", [ctcp, tnhh2], ids=["ctcp", "tnhh2"])
def test_giay_la_ten_theo_tieu_de_roi_ten_tep_va_danh_so(monkeypatch, module):
    items = _plan(monkeypatch, module, ["a.pdf", "b.pdf", "xac_nhan_von.pdf", "d.pdf"], {
        0: {"type": "other", "documentName": "Bản sao (công chứng) giấy xác nhận số 12/QĐ-ABC"},
        1: {"type": "other", "documentName": "Bản sao (công chứng) giấy xác nhận số 12/QĐ-ABC"},
        2: {"type": "other", "documentName": ""},
        3: {"type": "charter", "documentName": ""},
    })
    names = [item["documentName"] for item in items]
    assert names[0] == "Bản sao công chứng giấy xác nhận số 12 QĐ-ABC"
    assert names[1] == "Bản sao công chứng giấy xác nhận số 12 2"  # chừa chỗ hậu tố, cắt ở ranh giới chữ
    assert names[2] == "xac nhan von"
    assert names[3] == "Điều lệ công ty"
    assert items[0]["componentName"] == "Khác"
    assert all(len(name) <= 45 and not any(c in name for c in "()[]/.") for name in names)


def test_chu_so_huu_huong_loi_ten_ngan_nhan_cong_giu_nguyen(monkeypatch):
    items = _plan(monkeypatch, tnhh2, ["bo.pdf"], {0: {"type": "beneficial_owner_list", "documentName": ""}})
    assert items[0]["documentName"] == "Danh sách chủ sở hữu hưởng lợi"
    assert items[0]["componentName"] == "Danh sách chủ sở hữu hưởng lợi của doanh nghiệp"
