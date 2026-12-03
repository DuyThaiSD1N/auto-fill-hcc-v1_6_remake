"""Loại thủ tục (6 nhóm quầy) trên trang thống kê: mọi thủ tục trong danh mục đều có loại, dòng thống kê gộp theo mã
mang đúng loại, Excel tab Theo thủ tục lọc được theo loại."""
import io

import pytest
from openpyxl import load_workbook

from app.dashboard import categories
from app.dashboard import procedures as dashboard_procedures
from app.dashboard import router as dashboard_router
from app.dashboard.export import build_dashboard_workbook


def test_moi_thu_tuc_trong_danh_muc_deu_co_loai():
    """Thêm thủ tục mới mà chưa xếp loại trong app/dashboard/categories.py → đỏ ở đây."""
    items = dashboard_procedures.catalog({"scopeKind": "all", "province": None, "units": []})["items"]
    missing = [(i["key"], i["codes"]) for i in items
               if i["category"] is None and i["key"] not in categories.UNCATEGORIZED_KEYS]
    assert missing == []


def test_sau_loai_dung_id_va_khong_trung():
    ids = [c["id"] for c in categories.CATEGORIES]
    assert len(ids) == 6 == len(set(ids))
    assert set(categories.BY_CODE.values()) | set(categories.BY_KEY.values()) <= set(ids)


def test_dong_thong_ke_theo_ma_hoac_key():
    assert categories.category_of_row("tthc:2.000815") == "tu-phap"
    assert categories.category_of_row("tthc:1.004873") == "ho-tich"
    assert categories.category_of_row("key:tach-hop-thua-dat-da-nang") == "dat-dai"
    assert categories.category_of_row("key:dien-thong-tin-tai-khoan-bac-ninh") is None
    assert categories.category_of_row("tthc:9.999999") is None


def _summary(**kw):
    return {"scope": {"canViewUnits": True, "province": "Tỉnh Quảng Trị", "scopeKind": "province"},
            "range": {"from": "2026-11-01", "to": "2026-11-30"}, "units": [], "selectedUnits": [], "kpis": {},
            "byDay": [], "sources": {"handfree": True},
            "byProcedure": [{"key": "tthc:2.000815", "label": "Chứng thực bản sao", "count": 8, "units": 2,
                             "category": "tu-phap"},
                            {"key": "tthc:1.004873", "label": "Xác nhận hôn nhân", "count": 2, "units": 1,
                             "category": "ho-tich"}]}


def test_excel_theo_thu_tuc_co_cot_loai():
    ws = load_workbook(io.BytesIO(build_dashboard_workbook(_summary(), [], "procedures")))["Theo thủ tục"]
    rows = list(ws.iter_rows(values_only=True))
    assert rows[0][:4] == ("Hạng", "Tên thủ tục", "Loại", "Số hồ sơ")
    assert rows[1][1:4] == ("Chứng thực bản sao", "Tư pháp – Chứng thực", 8)
    assert rows[-1][0] == "TỔNG CỘNG" and rows[-1][3] == 10


@pytest.mark.asyncio
async def test_xuat_tab_theo_thu_tuc_loc_theo_loai(monkeypatch):
    async def fake_summary(**kw):
        return _summary()

    monkeypatch.setattr(dashboard_router, "summary", fake_summary)
    res = await dashboard_router.export(user={"id": "u"}, dateFrom=None, dateTo=None, unit=None, province=None,
                                        view="procedures", category="ho-tich")
    body = b"".join([chunk async for chunk in res.body_iterator])
    rows = list(load_workbook(io.BytesIO(body))["Theo thủ tục"].iter_rows(values_only=True))
    assert [r[1] for r in rows[1:-1]] == ["Xác nhận hôn nhân"]
    assert rows[-1][3] == 2
