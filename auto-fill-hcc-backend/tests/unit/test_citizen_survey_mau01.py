"""Phiếu đánh giá Mẫu 01 (người dân) — riêng tài khoản Ninh Bình, hiện trên Trợ lý sau khi nộp hồ sơ.

Yêu cầu người dùng 02/12/2026:
- có cài đặt bật/tắt (theo tài khoản, chỉ tài khoản Ninh Bình thấy);
- đơn vị lưu theo tài khoản (tỉnh / xã của tài khoản quầy), không hỏi trên phiếu;
- thủ tục lưu theo hồ sơ vừa làm trong phiên;
- xuất báo cáo (trang quản trị + bảng thống kê) có phiếu.
Yêu cầu 03/12/2026: ảnh phiếu không in mã hồ sơ; họ tên người đánh giá bắt buộc khi gửi.
"""
import io
import urllib.parse
from datetime import datetime, timezone
from unittest.mock import AsyncMock

import pytest
from openpyxl import Workbook, load_workbook

from app.account_settings import service as account_settings
from app.channels.handfree.chat import flow
from app.channels.handfree.chat import script_vi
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
    assert [{k: v for k, v in a.items() if k != "warning"} for a in r.actions] == [{"type": "await_logout_choice", "delay_ms": form.LOGOUT_DELAY_MS}]


@pytest.mark.parametrize("survey,caps", [(False, True), (True, False)])
async def test_tat_cai_dat_hoac_extension_cu_van_phieu_nhanh(saves, survey, caps):
    conv = _conv(survey=survey, caps=caps)
    r = await flow._handle_done(conv, Intent("event", "submitted"))
    assert [c.get("kind") for c in r.cards] == ["rating"]
    assert [{k: v for k, v in a.items() if k != "warning"} for a in r.actions] == [{"type": "await_logout_choice", "delay_ms": 120_000}]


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


@pytest.mark.parametrize("ten", ["", "   ", None])
async def test_gui_phieu_thieu_ho_ten_khong_luu_va_hien_lai_phieu(saves, ten):
    # Extension cũ không biết họ tên bắt buộc → gửi lên thiếu tên: BE không lưu, nhắc nhập tên, hiện lại phiếu.
    save_rating, save_survey = saves
    conv = _conv()
    await flow._handle_done(conv, Intent("event", "submitted"))
    r = await flow.handle_turn(conv, Intent("action", form.ACTION, _answers(ho_ten=ten)))
    assert save_survey.await_count == 0 and save_rating.await_count == 0
    assert [c.get("kind") for c in r.cards] == ["survey_mau01"]
    assert "họ và tên" in r.display_md and r.tts_text
    assert r.chips == [] and r.actions == []       # không hiện nút đăng xuất, không đặt lại đồng hồ
    assert conv["awaiting_rating"] is True and "rating" not in conv

    # Nhập tên rồi gửi lại thì lưu bình thường.
    r = await flow.handle_turn(conv, Intent("action", form.ACTION, _answers(ho_ten="Trần Thị B")))
    assert save_survey.await_args.args[0]["answers"]["ho_ten"] == "Trần Thị B"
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
    assert missing == ["ho_ten", "r3", "r4", "r6"]   # họ tên bắt buộc (03/12/2026), đứng trước như trên phiếu
    assert len(answers["gop_y"]) == form.NOTE_MAX and "role" not in answers
    assert answers["ho_ten"] == ""


def test_ho_ten_nguoi_danh_gia_tren_phieu_va_cat_do_dai():
    card = form.card()
    first = card["meta"][0]
    assert (first["k"], first["type"], first.get("required")) == ("ho_ten", "text", True)
    assert "hint" not in first        # không còn "có thể bỏ trống"
    assert "bỏ trống" not in card["subtitle"] + card["privacy"]
    assert "không ghi họ tên" not in script_vi.SURVEY_MAU01_INVITE["md"]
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


# ── Ảnh toàn bộ phiếu đã điền (yêu cầu 03/12/2026) ───────────────────────────────────────────

def _png_size(png: bytes) -> tuple[int, int]:
    from PIL import Image

    assert png[:8] == b"\x89PNG\r\n\x1a\n"
    return Image.open(io.BytesIO(png)).size


def _pen_pixels(png: bytes) -> int:
    """Số điểm ảnh màu mực (dấu tích + chữ người dân ghi) — phiếu điền nhiều hơn thì nhiều hơn."""
    from PIL import Image

    from app.citizen_survey import image as survey_image

    img = Image.open(io.BytesIO(png)).convert("RGB")
    pr, pg, pb = survey_image._PEN
    raw = img.tobytes()
    return sum(1 for i in range(0, len(raw), 3)
               if abs(raw[i] - pr) < 40 and abs(raw[i + 1] - pg) < 40 and abs(raw[i + 2] - pb) < 40)


def test_anh_phieu_ve_ca_phieu_va_dau_tich():
    from app.citizen_survey import image as survey_image

    doc = dict(_doc(1, "Xã Nghĩa Hưng", 2), created_at=datetime(2026, 12, 3, 3, 15, tzinfo=timezone.utc))
    png = survey_image.render_png(doc)
    width, height = _png_size(png)
    assert width == survey_image.WIDTH and height > 1500   # cả phiếu một ảnh, không cắt trang

    # Phiếu chỉ trả lời 6 dòng bắt buộc (không họ tên, không câu 7–11) ít dấu mực hơn hẳn phiếu điền đủ.
    sparse = dict(doc, answers=form.normalize({"r": {"r1": 1, "r2": 1, "r3": 1, "r4": 1, "r5": 1, "r6": 1}})[0])
    assert 0 < _pen_pixels(survey_image.render_png(sparse)) < _pen_pixels(png)

    # Góp ý dài xuống dòng trong khung → ảnh dài thêm, không tràn ngang.
    long_note = dict(doc, answers={**doc["answers"], "gop_y": "Trợ lý dễ dùng. " * 80})
    assert _png_size(survey_image.render_png(long_note))[1] > height


def test_anh_phieu_khong_in_ma_ho_so():
    from app.citizen_survey import image as survey_image

    doc = dict(_doc(1, "Xã Nghĩa Hưng", 2), created_at=datetime(2026, 12, 3, 3, 15, tzinfo=timezone.utc))
    # Hai phiếu chỉ khác mã hồ sơ ra đúng một ảnh từng điểm ảnh → mã hồ sơ không được vẽ.
    assert (survey_image.render_png(dict(doc, _id="req_aaaaaaaaaaaa"))
            == survey_image.render_png(dict(doc, _id="req_bbbbbbbbbbbb")))


def test_anh_phieu_cu_thieu_truong_van_ve_duoc():
    from app.citizen_survey import image as survey_image

    # Phiếu thiếu giờ gửi / đơn vị / câu trả lời (bản ghi lạ) vẫn ra ảnh, không làm hỏng cả tệp .zip.
    assert _png_size(survey_image.render_png({"_id": "d-cu", "answers": {}}))[0] == survey_image.WIDTH


def test_ten_anh_trong_zip_khong_dau_khong_ho_ten_khong_ma_ho_so():
    from app.citizen_survey import image as survey_image

    name = survey_image.zip_entry_name(7, _doc(3, "Xã Nghĩa Hưng", 1))
    assert name == "0007_02-12-2026_Xa-Nghia-Hung.png"
    assert "Nguyen" not in name and "d3" not in name


class _FakeColl:
    def __init__(self, fail: bool = False):
        self.rows: dict = {}
        self.fail = fail

    async def update_one(self, flt, update, upsert=False):
        if self.fail:
            raise RuntimeError("mongo down")
        row = self.rows.setdefault(flt["_id"], {"_id": flt["_id"]})
        row.update(update.get("$set") or {})
        for key, value in (update.get("$setOnInsert") or {}).items():
            row.setdefault(key, value)

    def find(self, query, _projection=None):
        rows = [row for row in self.rows.values()
                if row["_id"] in query["_id"]["$in"] and all(row.get(k) == v for k, v in query.items() if k != "_id")]

        class _Cursor:
            async def to_list(self, length=None):
                return rows

        return _Cursor()


class _FakeDb(dict):
    def __missing__(self, name):
        coll = self[name] = _FakeColl()
        return coll


async def test_gui_phieu_luu_ca_anh_toan_bo_phieu(monkeypatch):
    db = _FakeDb()
    monkeypatch.setattr(survey_store, "get_db", lambda: db)
    doc = survey_store.build_doc(dossier_id="c-mau01", auth_user=_AUTH_NB, procedure_key=_PROC_KEY,
                                 procedure_label="Đăng ký khai sinh", answers=form.normalize(_answers())[0])
    assert await survey_store.save(doc) is True
    assert "c-mau01" in db[survey_store.COLLECTION].rows
    saved = db[survey_store.IMAGE_COLLECTION].rows["c-mau01"]
    assert saved["form"] == form.FORM and saved["size"] == len(saved["png"])
    assert _png_size(saved["png"])[1] > 1500
    assert saved["v"] == survey_store.survey_image.VERSION


async def test_anh_ban_cu_in_ma_ho_so_khong_dung_lai_khi_xuat(monkeypatch):
    # Ảnh lưu trước 03/12/2026 (chưa có `v`, còn in mã hồ sơ) coi như chưa có → lúc xuất vẽ lại bản mới.
    db = _FakeDb()
    monkeypatch.setattr(survey_store, "get_db", lambda: db)
    images = db[survey_store.IMAGE_COLLECTION]
    images.rows = {"cu": {"_id": "cu", "png": b"anh-ban-1"},
                   "moi": {"_id": "moi", "png": b"anh-ban-moi", "v": survey_store.survey_image.VERSION}}
    assert await survey_store.images_for(["cu", "moi", "khong-co"]) == {"moi": b"anh-ban-moi"}


async def test_ve_anh_loi_van_luu_phieu(monkeypatch):
    from app.citizen_survey import image as survey_image

    db = _FakeDb()
    monkeypatch.setattr(survey_store, "get_db", lambda: db)

    def _boom(_doc):
        raise OSError("không có font")

    monkeypatch.setattr(survey_image, "render_png", _boom)
    doc = survey_store.build_doc(dossier_id="c2", auth_user=_AUTH_NB, procedure_key=_PROC_KEY,
                                 procedure_label="", answers={})
    assert await survey_store.save(doc) is True      # phiếu vẫn lưu, ảnh vẽ bù lúc xuất
    assert "c2" in db[survey_store.COLLECTION].rows
    assert survey_store.IMAGE_COLLECTION not in db


# ── Nút "Xuất ảnh phiếu" trên màn Đánh giá công dân ──────────────────────────────────────────

_NB_UNITS = [
    {"unitId": "u1", "name": "HCC Xã Nghĩa Hưng", "xa": "Xã Nghĩa Hưng", "tinh": "Ninh Bình", "role": "commune"},
    {"unitId": "u2", "name": "HCC Phường Nam Hoa Lư", "xa": "Phường Nam Hoa Lư", "tinh": "Ninh Bình", "role": "commune"},
]


@pytest.fixture
def board(monkeypatch):
    """Bảng thống kê tài khoản Tỉnh Ninh Bình; phiếu u1 có ảnh lưu sẵn, phiếu cũ của u2 chưa có ảnh."""
    from app.dashboard import router as dashboard_router
    from app.users import tdp_rollup

    state = {"can_view_units": True, "docs": [], "stored": {}, "listed": [], "saved_images": {}}

    async def _scope(_user):
        units = _NB_UNITS if state["can_view_units"] else _NB_UNITS[:1]
        return {"role": "province_admin" if state["can_view_units"] else "commune",
                "scopeKind": "province" if state["can_view_units"] else "unit", "province": "Tỉnh Ninh Bình",
                "canViewUnits": state["can_view_units"], "units": units, "self": units[0]}

    async def _links():
        return {"tdp1": {"parentId": "u1", "parentName": "HCC Xã Nghĩa Hưng"}}

    async def _list_for(*, user_ids, date_from, date_to, limit=20000):
        state["listed"].append({"user_ids": user_ids, "limit": limit})
        return [d for d in state["docs"] if d["user_id"] in user_ids][:limit]

    async def _count_for(*, user_ids, date_from, date_to):
        return len([d for d in state["docs"] if d["user_id"] in user_ids])

    async def _images_for(ids):
        return {i: state["stored"][i] for i in ids if i in state["stored"]}

    async def _store_image(dossier_id, png):
        state["saved_images"][dossier_id] = png
        return True

    monkeypatch.setattr(dashboard_router, "resolve_dashboard_scope", _scope)
    monkeypatch.setattr(tdp_rollup, "load_tdp_parents", _links)
    monkeypatch.setattr(survey_store, "list_for", _list_for)
    monkeypatch.setattr(survey_store, "count_for", _count_for)
    monkeypatch.setattr(survey_store, "images_for", _images_for)
    monkeypatch.setattr(survey_store, "store_image", _store_image)
    return dashboard_router, state


def _board_doc(i: int, user_id: str, xa: str) -> dict:
    return dict(_doc(i, xa, 1), user_id=user_id, created_at=datetime(2026, 12, 2, i, tzinfo=timezone.utc))


async def _zip_of(response) -> "zipfile.ZipFile":
    import zipfile

    body = b"".join([chunk async for chunk in response.body_iterator])
    assert int(response.headers["content-length"]) == len(body)
    return zipfile.ZipFile(io.BytesIO(body))


async def test_xuat_anh_phieu_theo_pham_vi_va_ve_bu_phieu_cu(board):
    router, state = board
    state["docs"] = [_board_doc(1, "u1", "Xã Nghĩa Hưng"), _board_doc(2, "tdp1", "Xã Nghĩa Hưng"),
                     _board_doc(3, "u2", "Phường Nam Hoa Lư"), _board_doc(4, "u-khac-tinh", "Xã X")]
    state["stored"] = {"d1": b"\x89PNG\r\n\x1a\nanh-da-luu"}

    info = await router.survey_images_info(user={}, dateFrom=None, dateTo=None, unit=None, province=None)
    assert info == {"count": 3, "cap": router.SURVEY_IMAGE_CAP}

    res = await router.survey_images_export(user={}, dateFrom=None, dateTo=None, unit=None, province=None)
    assert res.media_type == "application/zip"
    assert "Anh%20phieu%20Mau%2001" in res.headers["content-disposition"]
    assert res.headers["content-disposition"].endswith(".zip")
    archive = await _zip_of(res)
    names = archive.namelist()
    # Đủ phiếu trong phạm vi (cả tổ dân phố của xã), cũ → mới; phiếu tỉnh khác không lọt vào. Tên ảnh không mang mã hồ sơ.
    assert names == ["0001_02-12-2026_Xa-Nghia-Hung.png", "0002_02-12-2026_Xa-Nghia-Hung.png",
                     "0003_02-12-2026_Phuong-Nam-Hoa-Lu.png"]
    assert archive.read(names[0]) == state["stored"]["d1"]           # ảnh đã lưu dùng lại nguyên vẹn
    # Phiếu cũ chưa có ảnh: vẽ bù từ câu trả lời và lưu luôn cho lần xuất sau.
    assert set(state["saved_images"]) == {"d2", "d3"}
    assert _png_size(archive.read(names[1]))[1] > 1500


async def test_xuat_anh_phieu_loc_mot_don_vi(board):
    router, state = board
    state["docs"] = [_board_doc(1, "u1", "Xã Nghĩa Hưng"), _board_doc(3, "u2", "Phường Nam Hoa Lư")]
    res = await router.survey_images_export(user={}, dateFrom="2026-12-01", dateTo="2026-12-03", unit="u2",
                                            province=None)
    assert (await _zip_of(res)).namelist() == ["0001_02-12-2026_Phuong-Nam-Hoa-Lu.png"]
    assert "HCC Phường Nam Hoa Lư" in urllib.parse.unquote(res.headers["content-disposition"])


async def test_tai_khoan_xa_khong_xuat_duoc_anh_don_vi_khac(board):
    from app.core.errors import AppError

    router, state = board
    state["can_view_units"] = False
    state["docs"] = [_board_doc(3, "u2", "Phường Nam Hoa Lư")]
    with pytest.raises(AppError) as err:
        await router.survey_images_export(user={}, dateFrom=None, dateTo=None, unit="u2", province=None)
    assert err.value.code == 403
    with pytest.raises(AppError):
        await router.survey_images_info(user={}, dateFrom=None, dateTo=None, unit="u2", province=None)


async def test_khong_co_phieu_hoac_qua_nhieu_phieu_thi_bao_ro(board, monkeypatch):
    from app.core.errors import AppError

    router, state = board
    with pytest.raises(AppError) as err:
        await router.survey_images_export(user={}, dateFrom=None, dateTo=None, unit=None, province=None)
    assert err.value.code == 404

    monkeypatch.setattr(router, "SURVEY_IMAGE_CAP", 2)
    state["docs"] = [_board_doc(i, "u1", "Xã Nghĩa Hưng") for i in range(1, 4)]
    with pytest.raises(AppError) as err:
        await router.survey_images_export(user={}, dateFrom=None, dateTo=None, unit=None, province=None)
    assert err.value.code == 422 and "khoảng ngày ngắn hơn" in err.value.message
    assert state["listed"][-1]["limit"] == 3       # chỉ đọc cap + 1 phiếu để biết là vượt
    assert state["saved_images"] == {}             # không vẽ gì khi đã vượt giới hạn
