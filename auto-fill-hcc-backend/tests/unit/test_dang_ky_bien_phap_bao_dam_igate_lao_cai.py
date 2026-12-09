"""[Lào Cai - cổng iGate mới] 1.011441 đăng ký biện pháp bảo đảm — nhận diện 2 cổng + link kê khai, mapper Form.io
data[...], đính kèm bảng 20 dòng (cổng tích sẵn → bỏ tick dòng thừa), tách / không tách / tách lỗi.

Dữ liệu trong file đều là ví dụ bịa.
"""

import asyncio
import base64
from types import SimpleNamespace

import fitz

from app.pipelines._shared import lao_cai_tach_giay_to
from app.pipelines.dang_ky_bien_phap_bao_dam_igate_lao_cai import attach
from app.pipelines.dang_ky_bien_phap_bao_dam_igate_lao_cai.attach import planner as dispatcher
from app.pipelines.dang_ky_bien_phap_bao_dam_igate_lao_cai.attach.dinh_kem_khong_tach import planner
from app.pipelines.dang_ky_bien_phap_bao_dam_igate_lao_cai.process import mapper
from app.pipelines.dang_ky_bien_phap_bao_dam_khanh_hoa.attach.dinh_kem_khong_tach import planner as kh_planner
from app.procedures.ke_khai_links import KE_KHAI_LINKS
from app.procedures.registry import _ATTACH_PIPELINE, _PIPELINE, PROCEDURES, get_procedure
from tests.unit.test_dang_ky_bien_phap_bao_dam_khanh_hoa import _fe_find_row
from tests.unit.test_thu_hoi_gcn_igate_lao_cai import _popup_match

_KEY = "dang-ky-bien-phap-bao-dam-igate-lao-cai"
_CU = "dang-ky-bien-phap-bao-dam-lao-cai"

_CHU = {
    "HoTen": "Phạm Văn Giả", "SoDinhDanh": "001080000011", "NgaySinh": "02/03/1980", "GioiTinh": "Nam",
    "NgayCap": "01/02/2021", "NoiCap": "Cục Cảnh sát quản lý hành chính về trật tự xã hội",
    "DienThoai": "0900000011", "NoiCuTru": {"tinh": "Lào Cai", "xa": "Cam Đường", "chiTietDuoiXa": "Tổ 1"},
}
_CCCD_CAN_BO = {
    "HoTen": "Lê Thị Cán Bộ", "SoDinhDanh": "001190000033", "NgaySinh": "07/08/1990", "GioiTinh": "Nữ",
    "NgayCap": "09/10/2022", "NoiCap": "Bộ Công an", "DienThoai": "0900000033",
    "NoiCuTru": {"tinh": "Lào Cai", "xa": "Cam Đường", "chiTietDuoiXa": "Tổ 5"},
}
_FACTS = [
    {"name": "ChuHoSo_HoTen", "value": "Phạm Văn Giả"},
    {"name": "ChuHoSo_LaToChuc", "value": False},
    {"name": "ChuHoSo_SoDinhDanh", "value": "001080000011"},
    {"name": "ChuHoSo_NoiCuTru", "value": {"tinh": "Lào Cai", "xa": "Cam Đường", "chiTietDuoiXa": "Tổ 1"}},
    {"name": "ChuHoSo_DienThoai", "value": "0900000011"},
    {"name": "NguoiTrongGiayTo", "value": [_CHU]},
    {"name": "NguoiDuocUyQuyen", "value": {
        "hoTen": "Lê Thị Cán Bộ", "soDinhDanh": "001190000033", "donVi": "QUỸ TÍN DỤNG GIẢ ĐỊNH",
    }},
    {"name": "DanhSachCccd", "value": [_CCCD_CAN_BO]},
]
_TK_CAN_BO = {"formContext": {"applicantFullname": "LÊ THỊ CÁN BỘ", "applicantIdentityNumber": "001190000033"}}
_O_KHOA = ("data[fullname]", "data[identityNumber]", "data[birthday]")


def _values(fields):
    return {f["name"]: f["value"] for f in fields if f["comp"] != "dom-expect"}


# --------------------------------------------------------------------------------------
# KHAI BÁO + NHẬN DIỆN
# --------------------------------------------------------------------------------------
def test_registry_hai_cong_cung_pipeline_va_dung_truoc_muc_cu():
    chinh, test = get_procedure(_KEY), get_procedure(_KEY + "-test")
    assert test["label"] == chinh["label"] + " - test"
    assert chinh["supportsSplitDocuments"] is True and test["supportsSplitDocuments"] is True
    keys = [p["key"] for p in PROCEDURES]
    for key in (_KEY, _KEY + "-test"):
        assert _PIPELINE[key] is _PIPELINE[_KEY] and _ATTACH_PIPELINE[key] is _ATTACH_PIPELINE[_KEY]
        assert keys.index(key) < keys.index(_CU)


def test_link_ke_khai_cap_so_chi_nhanh_theo_xa():
    link = next(x for x in KE_KHAI_LINKS if x["key"] == _CU)
    assert link["code"] == "1.011441"
    assert link["url"].endswith("/019d2bfd-7e5d-7318-a451-84198f210213")
    assert link["selectSo"] is True and link["provinceOnlyAgency"] is True
    assert link["agencyLevelByAccount"]["xa"]["submitCardIncludesByWard"]["Phường Cam Đường"] == (
        "khu vực Lào Cai - Cam Đường")


def test_nhan_dien_cong_test_chinh_thuc_va_cong_cu():
    body = "Dịch vụ công trực tuyến Đăng ký biện pháp bảo đảm bằng quyền sử dụng đất, tài sản gắn liền với đất"
    form = ("https://dichvucongtest.laocai.gov.vn/vi/padsvc/apply-online/6accf9421cb38349268a4a4e"
            "?agency=6aa0baa8011bb86290465320&process=6accf9421cb38349268a4a66")
    assert _popup_match(form) == _KEY + "-test"
    assert _popup_match(form, body) == _KEY + "-test"
    assert _popup_match(form.replace("dichvucongtest", "dichvucong"), body) == _KEY
    chon = "https://dichvucong.laocai.gov.vn/vi/nps/apply?MaTTHC=1.011441&MaDVC=1.011441.01"
    assert _popup_match(chon) == _KEY
    cu = "https://dichvucong.laocai.gov.vn/dich-vu-cong/tiep-nhan-online/nhap-thong-tin-ho-so?sid=1"
    assert _popup_match(cu, "1.011441.000.00.00.H38 - " + body) == _CU


# --------------------------------------------------------------------------------------
# ĐIỀN
# --------------------------------------------------------------------------------------
def test_can_bo_duoc_gioi_thieu_nop_theo_tai_khoan():
    fields, _ = mapper.enrich(_FACTS, _TK_CAN_BO)
    values = _values(fields)
    assert all(f["name"].startswith("data[") and not f.get("clear") for f in fields)
    assert not any(k in values for k in _O_KHOA)
    # Khối người nộp theo CCCD của CHÍNH cán bộ đăng nhập.
    assert values["data[gender]"] == "Nữ"
    assert values["data[identityDate]"] == "09/10/2022"
    assert values["data[idIssuePlace]"] == "Bộ Công An"
    assert values["data[province]"].endswith("Lào Cai")
    assert values["data[district]"].endswith("Cam Đường") and values["data[address]"] == "Tổ 5"
    assert values["data[phoneNumber]"] == "0900000033"
    # Chủ hồ sơ = người yêu cầu đăng ký, không lẫn nhân thân người nộp.
    assert values["data[ChuHS]"] == "Cá nhân"
    assert values["data[ownerFullname]"] == "PHẠM VĂN GIẢ"
    assert values["data[ownerIdentityNumber]"] == "001080000011"
    assert values["data[ownerBirthday]"] == "02/03/1980"
    assert values["data[ownerGender]"] == "Nam"
    assert values["data[ownerIdentityAgency22]"] == "Cục Cảnh sát quản lý hành chính về trật tự xã hội"
    assert values["data[ownerAddress]"] == "Tổ 1"
    assert values["data[ownerPhoneNumber]"] == "0900000011"
    assert "data[isOwnerDossier]" not in values
    # Ô tổ chức của người nộp cổng mới không có (ẩn/khoá) → không phát.
    assert not any(k in values for k in ("data[organization]", "data[taxCode]"))


def test_ngan_hang_yeu_cau_dang_ky_la_doanh_nghiep():
    facts = [
        {"name": "ChuHoSo_LaToChuc", "value": True},
        {"name": "ChuHoSo_TenToChuc", "value": "Ngân hàng TMCP Giả Định - Chi nhánh Lào Cai"},
        {"name": "ChuHoSo_MaSoThue", "value": "0100000001-001"},
        {"name": "ChuHoSo_NoiCuTru", "value": {"tinh": "Lào Cai", "xa": "Cam Đường", "chiTietDuoiXa": "Số 2"}},
        {"name": "ChuHoSo_DienThoai", "value": "0214000002"},
        {"name": "DanhSachCccd", "value": [_CCCD_CAN_BO]},
    ]
    fields, _ = mapper.enrich(facts, _TK_CAN_BO)
    values = _values(fields)
    names = [f["name"] for f in fields]
    assert values["data[ChuHS]"] == "Doanh nghiệp"
    assert names.index("data[ChuHS]") < names.index("data[ownerOrganizationFullname]")
    assert values["data[ownerOrganizationFullname]"] == "NGÂN HÀNG TMCP GIẢ ĐỊNH - CHI NHÁNH LÀO CAI"
    assert values["data[ownerTaxCode]"] == "0100000001-001"
    assert values["data[ownerAddress]"] == "Số 2" and values["data[ownerPhoneNumber]"] == "0214000002"
    assert not any(k in values for k in ("data[ownerFullname]", "data[ownerIdentityNumber]", "data[ownerGender]"))
    # Quỹ tín dụng / cơ quan không mang dấu hiệu doanh nghiệp → "Tổ chức".
    facts[1] = {"name": "ChuHoSo_TenToChuc", "value": "Quỹ tín dụng nhân dân Giả Định"}
    assert _values(mapper.enrich(facts, _TK_CAN_BO)[0])["data[ChuHS]"] == "Tổ chức"


def test_tai_khoan_khong_co_trong_ho_so_bo_trong_khoi_nguoi_nop():
    fields, warnings = mapper.enrich(_FACTS, {"formContext": {
        "applicantFullname": "NGUYỄN TÀI KHOẢN", "applicantIdentityNumber": "001199000001"}})
    values = _values(fields)
    assert not any(k in values for k in ("data[gender]", "data[province]", "data[phoneNumber]"))
    assert any(f["name"] == "data[phoneNumber]" and f["comp"] == "dom-expect" for f in fields)
    assert values["data[ownerFullname]"] == "PHẠM VĂN GIẢ"
    assert any("CHÍNH người đang đăng nhập" in w for w in warnings)


def test_theo_to_khai_lech_tai_khoan_mo_khoa_ghi_de():
    options = {**_TK_CAN_BO, "submitterMode": "owner_as_submitter",
               "formContext": {"applicantFullname": "NGUYỄN TÀI KHOẢN", "applicantIdentityNumber": "001199000001"}}
    fields, warnings = mapper.enrich(_FACTS, options)
    by_name = {f["name"]: f for f in fields}
    assert [f["name"] for f in fields[:3]] == list(_O_KHOA)
    assert all(by_name[n]["enableInput"] is True for n in _O_KHOA)
    # Người được giới thiệu đứng trước chủ hồ sơ trong chế độ tờ khai.
    assert by_name["data[fullname]"]["value"] == "LÊ THỊ CÁN BỘ"
    assert by_name["data[identityNumber]"]["value"] == "001190000033"
    assert by_name["data[birthday]"]["value"] == "07/08/1990"
    assert any("mở khoá" in w for w in warnings)
    assert not any("đang điền theo TỜ KHAI" in w for w in warnings)


def test_theo_to_khai_trung_tai_khoan_khong_mo_khoa():
    fields, warnings = mapper.enrich(_FACTS, {**_TK_CAN_BO, "submitterMode": "owner_as_submitter"})
    values = _values(fields)
    assert not any(k in values for k in _O_KHOA)  # cổng đã khoá đúng người
    assert values["data[gender]"] == "Nữ" and values["data[phoneNumber]"] == "0900000033"
    assert values["data[ownerFullname]"] == "PHẠM VĂN GIẢ"
    assert not any("mở khoá" in w for w in warnings)


# --------------------------------------------------------------------------------------
# ĐÍNH KÈM — KHÔNG TÁCH
# --------------------------------------------------------------------------------------
def _files(names):
    return [{"name": name, "type": "application/pdf"} for name in names]


def test_tep_gop_vao_dong_1_14_15_18_va_bo_tick_dong_thua():
    attachments, warnings, _ = planner.build_plan_items(
        _files(["ho-so-the-chap.pdf"]), None,
        {0: ["phieu_yeu_cau", "hop_dong_the_chap", "bien_ban_dinh_gia", "gcn"]}, {0})
    assert [a["componentIndex"] for a in attachments] == [1, 14, 15, 18]
    assert all(a["target"] == "attp-row" and a["untickUnplannedRows"] is True for a in attachments)
    assert len(warnings) == 1 and "Tách giấy tờ" in warnings[0] and "Có tách hồ sơ" not in warnings[0]


def test_tep_rieng_vao_dung_dong():
    attachments, warnings, _ = planner.build_plan_items(
        _files(["pyc.pdf", "hd.pdf", "gcn.pdf", "uq.pdf", "cccd.pdf", "qd.pdf"]), None,
        {0: ["phieu_yeu_cau"], 1: ["hop_dong_the_chap"], 2: ["gcn"], 3: ["authorization"], 4: ["identity"],
         5: ["van_ban_phap_nhan"]})
    placed = [(a["fileIndex"], a["componentIndex"]) for a in attachments]
    assert placed == [(2, 1), (0, 14), (4, 14), (1, 15), (5, 17), (3, 19)]
    assert all(a["untickUnplannedRows"] is True for a in attachments) and warnings == []


def test_ten_dong_khop_dung_dong_cua_bang_lao_cai():
    """Bảng 20 dòng Lào Cai (crawl 09/12/2026) trùng nguyên văn bảng Khánh Hòa → FE tìm đúng dòng theo STT + tên."""
    for stt, name in kh_planner._ROWS.items():
        assert _fe_find_row(name, stt) == stt, stt


# --------------------------------------------------------------------------------------
# ĐÍNH KÈM — TÁCH / ĐIỀU PHỐI
# --------------------------------------------------------------------------------------
def _pdf_data_url(pages: int) -> str:
    with fitz.open() as doc:
        for _ in range(pages):
            doc.new_page()
        return "data:application/pdf;base64," + base64.b64encode(doc.tobytes()).decode()


def test_dieu_phoi_chi_tach_khi_bat(monkeypatch):
    calls = []

    def fake(name):
        async def run(files, options, session):
            calls.append(name)
            return {}
        return run

    monkeypatch.setattr(dispatcher, "plan_with_split", fake("tach"))
    monkeypatch.setattr(dispatcher, "plan_without_split", fake("khong_tach"))
    for options in ({"splitDocuments": True}, {}, None, {"splitDocuments": False}, {"splitDocuments": "true"}):
        asyncio.run(attach.plan([], options))
    assert calls == ["tach", "khong_tach", "khong_tach", "khong_tach", "khong_tach"]


def _split_fixtures(monkeypatch, pages: int, starts, types: dict[int, list[str]], many: set[int] | None = None):
    from app.services import ocr

    text = "\n".join(f"───── Trang {n}/{pages} ─────\nnội dung trang {n}" for n in range(1, pages + 1))

    async def fake_ocr(files, **_):
        return [{"name": item["name"], "type": item["type"], "text": text} for item in files]

    async def fake_segment(pages_by_file):
        if isinstance(starts, Exception):
            raise starts
        return {0: starts}

    async def fake_classify_ocr(files):
        return [{"name": item["name"], "text": "ocr"} for item in files]

    async def fake_classify(documents, titles=None):
        return ({item["index"]: types[item["index"]] for item in documents},
                {item["index"] for item in documents} & (many or set()))

    monkeypatch.setattr(ocr, "ocr_per_file", fake_ocr)
    monkeypatch.setattr(lao_cai_tach_giay_to, "_segment", fake_segment)
    monkeypatch.setattr(kh_planner, "_ocr_for_classify", fake_classify_ocr)
    monkeypatch.setattr(kh_planner, "_classify_with_llm", fake_classify)
    return [SimpleNamespace(name="ho-so.pdf", type="application/pdf", dataUrl=_pdf_data_url(pages), role="ho_so")]


def test_bat_tach_moi_giay_vao_dung_dong_khong_sot_trang(monkeypatch):
    """Tệp chung 12 trang: Phiếu (tr.1–2), hợp đồng + lời chứng (tr.3–8), biên bản (tr.9), GCN (tr.10–12)."""
    files = _split_fixtures(
        monkeypatch, 12,
        [(0, "Phiếu yêu cầu"), (2, "Hợp đồng thế chấp"), (8, "Biên bản định giá"), (9, "Giấy chứng nhận")],
        {0: ["phieu_yeu_cau"], 1: ["hop_dong_the_chap"], 2: ["bien_ban_dinh_gia"], 3: ["gcn"]})
    result = asyncio.run(attach.plan(files, {"splitDocuments": True}))
    placed = [(a["componentIndex"], a["sourceSegments"][0]["pageIndexes"]) for a in result["attachments"]]
    assert placed == [(1, [9, 10, 11]), (14, [0, 1]), (15, [2, 3, 4, 5, 6, 7]), (15, [8])]
    assert all(a["untickUnplannedRows"] is True and a["fileIndex"] == 0 for a in result["attachments"])
    covered = sorted({p for a in result["attachments"] for s in a["sourceSegments"] for p in s["pageIndexes"]})
    assert covered == list(range(12))


def test_tat_tach_dinh_nguyen_tep(monkeypatch):
    files = _split_fixtures(monkeypatch, 4, AssertionError("không được chia"), {0: ["phieu_yeu_cau", "gcn"]})
    for options in ({}, None, {"splitDocuments": False}):
        result = asyncio.run(attach.plan(files, options))
        assert [a["componentIndex"] for a in result["attachments"]] == [1, 14]
        assert all(not a.get("sourceSegments") for a in result["attachments"])


def test_chia_giay_loi_dinh_nguyen_tep(monkeypatch):
    files = _split_fixtures(monkeypatch, 4, RuntimeError("LLM sập"), {0: ["phieu_yeu_cau", "gcn"]})
    result = asyncio.run(attach.plan(files, {"splitDocuments": True}))
    assert [a["componentIndex"] for a in result["attachments"]] == [1, 14]
    assert all(a.get("sourceSegments") in (None, []) or a["sourceSegments"][0]["pageIndexes"] is None
               for a in result["attachments"])
    assert result["errors"][0] == "Tách giấy tờ: LLM sập — đính nguyên tệp."
