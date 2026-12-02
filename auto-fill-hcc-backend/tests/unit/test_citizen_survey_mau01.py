"""Phiếu đánh giá Mẫu 01 (người dân) — riêng tài khoản Ninh Bình, hiện trên Trợ lý sau khi nộp hồ sơ.

Yêu cầu người dùng 02/12/2026:
- có cài đặt bật/tắt (theo tài khoản, chỉ tài khoản Ninh Bình thấy);
- đơn vị lưu theo tài khoản (tỉnh / xã của tài khoản quầy), không hỏi trên phiếu;
- thủ tục lưu theo hồ sơ vừa làm trong phiên;
- xuất báo cáo (trang quản trị + bảng thống kê) có phiếu.
"""
import io
from datetime import datetime, timezone
from unittest.mock import AsyncMock

import pytest
from openpyxl import Workbook, load_workbook

from app.account_settings import service as account_settings
from app.channels.handfree.chat import flow
from app.channels.handfree.chat.intents import Intent
from app.citizen_survey import excel as survey_excel
from app.citizen_survey import form
from app.citizen_survey import store as survey_store

_LOGOUT_CHIPS = ["__action:logout_citizen", "__action:continue_dossiers"]
_PROC_KEY = "khai-sinh-dang-ky-thuong"

_AUTH_NB = {"id": "u-nb", "username": "nghiahung", "name": "HCC xã Nghĩa Hưng",
            "province_slug": "ninhbinh", "tinh": "Ninh Bình", "xa": "Xã Nghĩa Hưng",
            form.SETTING: True}


def _answers(**over) -> dict:
    payload = {
        "ho_ten": "  Nguyễn   Văn A ",
        "do_tuoi": "Từ 30 đến 45",
        "cach": ["Nói bằng giọng nói", "Công chức hỗ trợ"],
        "r": {"r1": 1, "r2": 0, "r3": 2, "r4": 1, "r5": 3, "r6": 2},
        "q7": "Có", "q8": "Không, nộp được ngay", "q9": "Nhanh hơn", "q10": "Có",
        "gop_y": "Trợ lý dễ dùng",
    }
    payload.update(over)
    return payload


def _conv(*, survey: bool = True, caps: bool = True) -> dict:
    auth = dict(_AUTH_NB, **{form.SETTING: survey})
    return {"_id": "c-mau01", "state": "done", "attach_trace_request_id": "req-1",
            "procedure_key": _PROC_KEY, "auth_user": auth,
            "client_capabilities": {"supportsRating": True, "supportsSurveyMau01": caps}}


@pytest.fixture
def saves(monkeypatch):
    rating = AsyncMock()
    survey = AsyncMock(return_value=True)
    monkeypatch.setattr(flow.dossiers_repo, "save_rating", rating)
    monkeypatch.setattr(flow.survey_store, "save", survey)
    return rating, survey


# ── Card nào hiện sau khi nộp ─────────────────────────────────────────────────────────────────

async def test_ninh_binh_bat_cai_dat_nop_xong_hien_phieu_mau01(saves):
    conv = _conv()
    r = await flow._handle_done(conv, Intent("event", "submitted"))
    assert [c.get("kind") for c in r.cards] == ["survey_mau01"]
    card = r.cards[0]
    assert card["items"] == form.ITEMS and card["levels"] == form.LEVELS and card["na"] == [1]
    # Phiếu không hỏi đơn vị / thủ tục / ngày: hệ thống tự lấy.
    asked = {q["k"] for q in card["meta"] + card["more"]}
    assert not asked & {"don_vi", "thu_tuc", "ngay"}
    assert r.chips == [] and r.display_md == "" and r.tts_text
    assert conv["awaiting_rating"] is True
    # Phiếu dài hơn phiếu nhanh → hẹn tự đăng xuất 5 phút, không phải 2.
    assert r.actions == [{"type": "await_logout_choice", "delay_ms": form.LOGOUT_DELAY_MS}]


@pytest.mark.parametrize("survey,caps", [(False, True), (True, False)])
async def test_tat_cai_dat_hoac_extension_cu_van_phieu_nhanh(saves, survey, caps):
    conv = _conv(survey=survey, caps=caps)
    r = await flow._handle_done(conv, Intent("event", "submitted"))
    assert [c.get("kind") for c in r.cards] == ["rating"]
    assert r.actions == [{"type": "await_logout_choice", "delay_ms": 120_000}]


async def test_reload_khi_dang_dien_dung_lai_phieu_mau01(saves):
    conv = _conv()
    await flow._handle_done(conv, Intent("event", "submitted"))
    conv["submitted_completed"] = True
    r = await flow._handle_done(conv, Intent("event", "submitted"))
    assert [c.get("kind") for c in r.cards] == ["survey_mau01"]


# ── Gửi phiếu ─────────────────────────────────────────────────────────────────────────────────

async def test_gui_phieu_luu_theo_tai_khoan_va_thu_tuc_roi_hien_nut_dang_xuat(saves):
    save_rating, save_survey = saves
    conv = _conv()
    await flow._handle_done(conv, Intent("event", "submitted"))
    r = await flow.handle_turn(conv, Intent("action", form.ACTION, _answers()))

    assert save_survey.await_count == 1
    doc = save_survey.await_args.args[0]
    assert doc["_id"] == "c-mau01" and doc["form"] == "mau01"
    # Đơn vị theo TÀI KHOẢN.
    assert (doc["user_id"], doc["tinh"], doc["xa"], doc["account_name"]) == (
        "u-nb", "Ninh Bình", "Xã Nghĩa Hưng", "HCC xã Nghĩa Hưng")
    # Thủ tục theo hồ sơ vừa làm.
    assert doc["procedure_key"] == _PROC_KEY
    assert doc["procedure_label"] == flow.get_procedure(_PROC_KEY)["label"]
    assert doc["answers"]["r"] == {"r1": 1, "r2": 0, "r3": 2, "r4": 1, "r5": 3, "r6": 2}
    assert doc["answers"]["cach"] == ["Nói bằng giọng nói", "Công chức hỗ trợ"]
    assert doc["answers"]["gop_y"] == "Trợ lý dễ dùng"
    assert doc["answers"]["ho_ten"] == "Nguyễn Văn A"   # họ tên người đánh giá, gọn khoảng trắng

    # Mức hài lòng chung (dòng 6: Hài lòng) chép sang phiếu nhanh → màn "Đánh giá công dân" vẫn đếm được.
    assert conv["rating"]["level"] == 4 and conv["rating"]["level_label"] == "Hài lòng"
    assert save_rating.await_args.kwargs["level"] == 4
    assert conv["awaiting_rating"] is False
    assert [c["send"] for c in r.chips] == _LOGOUT_CHIPS


async def test_bo_qua_phieu_mau01_khong_luu_phieu(saves):
    save_rating, save_survey = saves
    conv = _conv()
    await flow._handle_done(conv, Intent("event", "submitted"))
    r = await flow.handle_turn(conv, Intent("action", "rate_skip"))
    assert save_survey.await_count == 0
    assert conv["rating"]["skipped"] is True
    assert [c["send"] for c in r.chips] == _LOGOUT_CHIPS


def test_doc_phieu_lay_don_vi_theo_tai_khoan():
    doc = survey_store.build_doc(dossier_id="d1", auth_user=_AUTH_NB, procedure_key="k",
                                 procedure_label="", answers={}, at=datetime(2026, 12, 2, tzinfo=timezone.utc))
    assert doc["procedure_label"] == "k"        # thiếu tên thì giữ mã, không để trống
    assert len(doc["ngay"]) == 10


# ── Chuẩn hoá câu trả lời ─────────────────────────────────────────────────────────────────────

def test_normalize_bo_dap_an_la_va_bao_dong_thieu():
    answers, missing = form.normalize({
        "do_tuoi": "99 tuổi", "cach": ["Nói bằng giọng nói", "hack"], "q7": "Có",
        "r": {"r1": 1, "r2": 0, "r3": 0, "r4": 9, "r5": "2"}, "gop_y": "x" * 5000, "role": "admin",
    })
    assert answers["do_tuoi"] == "" and answers["cach"] == ["Nói bằng giọng nói"]
    assert answers["r"] == {"r1": 1, "r2": 0, "r5": 2}   # "Không sử dụng" chỉ dòng 2; mã ngoài 1..4 bỏ
    assert missing == ["r3", "r4", "r6"]
    assert len(answers["gop_y"]) == form.NOTE_MAX and "role" not in answers
    assert answers["ho_ten"] == ""   # không ghi tên vẫn hợp lệ (không bắt buộc), không vào danh sách thiếu


def test_ho_ten_nguoi_danh_gia_tren_phieu_va_cat_do_dai():
    card = form.card()
    first = card["meta"][0]
    assert (first["k"], first["type"]) == ("ho_ten", "text")
    assert "Không ghi họ tên" not in card["subtitle"] + card["privacy"]
    answers, missing = form.normalize({"ho_ten": "A" * 500, "r": {f"r{i}": 1 for i in range(1, 7)}})
    assert len(answers["ho_ten"]) == form.NAME_MAX and missing == []


@pytest.mark.parametrize("code,level", [(1, 5), (2, 4), (3, 3), (4, 2), (None, None)])
def test_muc_hai_long_chung_sang_phieu_nhanh(code, level):
    assert form.overall_rating_level({"r": {"r6": code}}) == level


# ── Cài đặt theo tài khoản ────────────────────────────────────────────────────────────────────

def test_cai_dat_chi_tai_khoan_ninh_binh_duoc_dung():
    nb = account_settings.resolve({"tinh": "Ninh Bình"})
    qt = account_settings.resolve({"tinh": "Quảng Trị"})
    assert nb[form.SETTING] is True and nb[form.AVAILABLE] is True     # bật mặc định
    assert qt[form.AVAILABLE] is False
    tat = account_settings.resolve({"tinh": "Tỉnh Ninh Bình", "account_settings": {form.SETTING: False}})
    assert tat[form.SETTING] is False and tat[form.AVAILABLE] is True


# ── Xuất báo cáo ──────────────────────────────────────────────────────────────────────────────

def _doc(i: int, unit: str, r6: int) -> dict:
    a, _ = form.normalize(_answers(r={"r1": 1, "r2": 0, "r3": 2, "r4": 1, "r5": 3, "r6": r6}))
    return {"_id": f"d{i}", "form": "mau01", "user_id": f"u{unit}", "username": f"acc{unit}",
            "account_name": f"HCC {unit}", "tinh": "Ninh Bình", "xa": unit,
            "procedure_label": "Thủ tục đăng ký khai sinh", "ngay": "2026-12-02", "answers": a}


def test_excel_khong_co_phieu_thi_khong_them_sheet():
    wb = Workbook()
    assert survey_excel.append_sheets(wb, []) is False
    assert wb.sheetnames == ["Sheet"]


def test_excel_tong_hop_va_danh_sach_phieu():
    docs = [_doc(1, "Xã Nghĩa Hưng", 1), _doc(2, "Xã Nghĩa Hưng", 4), _doc(3, "Phường Nam Hoa Lư", 2)]
    wb = Workbook()
    assert survey_excel.append_sheets(wb, docs, scope_label="Toàn tỉnh Ninh Bình", period_label="Ngày 02/12/2026")
    assert wb.sheetnames[-2:] == [survey_excel.SUMMARY_TITLE, survey_excel.LIST_TITLE]

    data = survey_excel.summarize(docs)
    overall = data["items"][5]
    assert overall["counts"][1] == 1 and overall["counts"][2] == 1 and overall["counts"][4] == 1
    assert overall["answered"] == 3 and overall["satisfied"] == 2
    voice = data["items"][1]
    assert voice["counts"][0] == 3 and voice["answered"] == 0   # "Không sử dụng" không tính vào tỷ lệ
    assert {u["unit"]: u["count"] for u in data["units"]} == {"Xã Nghĩa Hưng": 2, "Phường Nam Hoa Lư": 1}

    ws = wb[survey_excel.LIST_TITLE]
    rows = [[c.value for c in row] for row in ws.iter_rows(min_row=2)]
    assert len(rows) == 3
    first = rows[0]
    assert ws.cell(row=1, column=3).value == "Người đánh giá"
    assert first[1] == "02/12/2026" and first[2] == "Nguyễn Văn A" and first[3] == "Xã Nghĩa Hưng"
    assert first[6] == "Thủ tục đăng ký khai sinh"
    assert first[9:15] == ["Rất hài lòng", "Không sử dụng", "Hài lòng", "Rất hài lòng", "Bình thường", "Rất hài lòng"]
    assert first[-1] == "Trợ lý dễ dùng"


def test_bao_cao_quan_tri_gan_sheet_mau01():
    from app.reports.excel import build_excel

    date_from = datetime(2026, 11, 30, 17, tzinfo=timezone.utc)
    date_to = datetime(2026, 12, 2, 17, tzinfo=timezone.utc)
    account = {"_id": "uXã Nghĩa Hưng", "name": "HCC Nghĩa Hưng", "tinh": "Ninh Bình", "xa": "Xã Nghĩa Hưng"}
    base = load_workbook(io.BytesIO(build_excel(accounts=[account], stats={}, date_from=date_from, date_to=date_to)))
    withs = load_workbook(io.BytesIO(build_excel(
        accounts=[account], stats={}, date_from=date_from, date_to=date_to,
        surveys=[_doc(1, "Xã Nghĩa Hưng", 1)], survey_scope="Ninh Bình",
    )))
    assert withs.sheetnames == base.sheetnames + [survey_excel.SUMMARY_TITLE, survey_excel.LIST_TITLE]


def test_bang_thong_ke_xuat_danh_gia_gan_sheet_mau01(monkeypatch):
    from app.dashboard import export as dashboard_export
    from app.dashboard.export import build_ratings_workbook

    # Sheet "Tổng hợp" cũ gọi strftime có chữ tiếng Việt — vỡ locale trên Windows (đỏ môi trường đã biết của
    # test_dashboard_xuat_danh_gia.py). Ở đây chỉ kiểm phần gắn phiếu Mẫu 01 nên thay bằng sheet trống.
    monkeypatch.setattr(dashboard_export, "_ratings_overview", lambda wb, data: wb.create_sheet("Tổng hợp"))

    data = {"scope": {"canViewUnits": False, "self": {"name": "HCC Nghĩa Hưng"}}, "range": {"from": None, "to": None},
            "submitted": 1, "rated": 1, "skipped": 0, "unrated": 0, "satisfied": 1, "average": 5,
            "levels": [{"level": 5, "label": "Rất hài lòng", "count": 1}], "units": []}
    names = load_workbook(io.BytesIO(build_ratings_workbook(data, [_doc(1, "Xã Nghĩa Hưng", 1)]))).sheetnames
    assert names[-2:] == [survey_excel.SUMMARY_TITLE, survey_excel.LIST_TITLE]
    assert survey_excel.SUMMARY_TITLE not in load_workbook(io.BytesIO(build_ratings_workbook(data))).sheetnames
