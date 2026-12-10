"""Unit test "[Tỉnh Bắc Ninh] Đăng ký đất đai, cấp GCN lần đầu" (1.115443) — khối ủy quyền.

Trang nộp có khối "Thông tin trong trường hợp được ủy quyền" (doiTuongKhac*) như các thủ tục đất đai Bắc Ninh khác:
lượt purpose="authorized_person" trích chủ hồ sơ (người đứng Đơn Mẫu 15 / bên A Giấy ủy quyền), Auto Fill có nút
"Điền thông tin người ủy quyền", trợ lý khai bacNinhAuthorizedPerson. Dữ liệu trong test là bịa.
"""

import asyncio
from pathlib import Path

from app.channels.handfree.procedure_registry import get_procedure
from app.pipelines.dang_ky_dat_dai_lan_dau_bac_ninh.process import runner, schema

_KEY = "dang-ky-dat-dai-lan-dau-bac-ninh"


def test_runner_tach_luot_theo_purpose(monkeypatch):
    calls = []

    async def fake_run(files_by_role, **kwargs):
        calls.append(kwargs)
        if kwargs["fields"] is schema.FIELDS_UYQUYEN:
            return {"fields": [
                {"name": "ChuHoSo_HoTen", "value": "Nguyễn Văn An"},
                {"name": "ChuHoSo_SoDinhDanh", "value": "0270.900.01234"},
                {"name": "ChuHoSo_NgaySinh", "value": "01/01/1950"},
                {"name": "ChuHoSo_NoiCap", "value": "Cục CS QLHC về TTXH"},
                {"name": "ChuHoSo_ThuongTru",
                 "value": {"tinh": "Bắc Ninh", "xa": "Phường Tân Hồng", "chiTietDuoiXa": "Thôn Đông"}},
            ]}
        return {"fields": [{"name": "Cccd_HoTen", "value": "Nguyễn Văn An"}]}

    monkeypatch.setattr(runner.runner, "run", fake_run)
    res = asyncio.run(runner.run({}, {"purpose": "authorized_person"}))
    assert calls[-1]["fields"] is schema.FIELDS_UYQUYEN
    assert calls[-1]["extra_rules"] == runner.RULES_UYQUYEN
    by = {f["name"]: f for f in res["fields"]}
    assert by["doiTuongKhachoTen"]["value"] == "Nguyễn Văn An"
    assert by["doiTuongKhacsoDinhDanh"]["value"] == "027090001234"
    assert by["doiTuongKhacnoiCap"]["value"] == "Cục Cảnh sát quản lý hành chính về trật tự xã hội"
    assert by["doiTuongKhacdiaChiChiTiet"]["value"] == "Thôn Đông"
    names = [f["name"] for f in res["fields"]]
    assert names.index("doiTuongKhactinhThanhId") < names.index("doiTuongKhacphuongXaId")
    assert res["authorizedSubject"] == "Người cao tuổi"

    res = asyncio.run(runner.run({}, {}))
    assert calls[-1]["fields"] is schema.FIELDS
    assert not any(f["name"].startswith("doiTuongKhac") for f in res["fields"])
    assert any(f["name"] == schema.L_HOTEN for f in res["fields"])


def test_luot_uy_quyen_thieu_cccd_bao_loi(monkeypatch):
    async def fake_run(files_by_role, **kwargs):
        return {"fields": [{"name": "ChuHoSo_HoTen", "value": "Nguyễn Văn An"}]}

    monkeypatch.setattr(runner.runner, "run", fake_run)
    res = asyncio.run(runner.run({}, {"purpose": "authorized_person"}))
    assert res["fields"] == []
    assert res["errors"] and "authorizedSubject" not in res


def test_tro_ly_khai_khoi_uy_quyen():
    proc = get_procedure(_KEY)
    assert proc["bacNinhAuthorizedPerson"]["subjectOption"] == "Cá nhân khác là Công dân Việt Nam"
    assert "authorized_person" in proc["bacNinhAuthorizedPerson"]["executionSubjects"]
    assert proc["bacNinhAuthorizedAsk"] is True


def test_auto_fill_co_nut_dien_nguoi_uy_quyen():
    popup = Path(__file__).resolve().parents[3] / "auto-fill-hcc-extension" / "popup.js"
    if not popup.exists():  # image Docker không có extension
        return
    text = popup.read_text(encoding="utf-8")
    start = text.index("const BAC_NINH_AUTHORIZED_PERSON_CONFIG")
    block = text[start:text.index("]);", start)]
    assert f'["{_KEY}", {{' in block
