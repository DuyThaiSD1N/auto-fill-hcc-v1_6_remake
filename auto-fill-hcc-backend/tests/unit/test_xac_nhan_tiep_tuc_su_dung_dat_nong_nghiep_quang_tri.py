import asyncio
import base64
from types import SimpleNamespace

import fitz

from app.pipelines._shared import fold
from app.pipelines._shared import khanh_hoa_tach_giay_to
from app.pipelines.xac_nhan_tiep_tuc_su_dung_dat_nong_nghiep_quang_tri import attach
from app.pipelines.xac_nhan_tiep_tuc_su_dung_dat_nong_nghiep_quang_tri.attach import planner as dispatcher
from app.pipelines.xac_nhan_tiep_tuc_su_dung_dat_nong_nghiep_quang_tri.attach.dinh_kem_khong_tach import planner
from app.pipelines.xac_nhan_tiep_tuc_su_dung_dat_nong_nghiep_quang_tri.process import mapper
from app.pipelines.xac_nhan_tiep_tuc_su_dung_dat_nong_nghiep_quang_tri.process.schema import (
    ALLOWED,
    COMPACT_COMP_BY_NAME,
)
from app.procedures.ke_khai_links import KE_KHAI_LINKS, procedure_province_slugs
from app.procedures.registry import PROCEDURES, get_attach_pipeline, get_pipeline, get_procedure

_KEY = "xac-nhan-tiep-tuc-su-dung-dat-nong-nghiep-quang-tri"
_MODULE = "app.pipelines.xac_nhan_tiep_tuc_su_dung_dat_nong_nghiep_quang_tri"

# Cột "Tên giấy tờ" của 2 dòng trên cổng Quảng Trị (file mapping, Phần V).
_ROWS = [
    "(2) Giấy chứng nhận đã cấp.,",
    "Văn bản đề nghị xác nhận lại thời hạn sử dụng đất theo Mẫu số 09",
]


def _fe_matches(row_text: str, name: str) -> bool:
    row, want = fold(row_text), fold(name)
    return row == want or want in row or row in want


def _files(names: list[str]) -> list[dict]:
    return [{"name": name, "type": "application/pdf"} for name in names]


# --------------------------------------------------------------------------------------
# ĐÍNH KÈM — KHÔNG TÁCH
# --------------------------------------------------------------------------------------
def test_sample_don_only_goes_to_row_2_and_warns_missing_gcn():
    """Hồ sơ mẫu: một PDF 2 trang (Đơn Mẫu 09 + xác nhận UBND xã) → dòng 2 "Bản chính"; chưa có Giấy chứng nhận."""
    attachments, warnings, _ = planner.build_plan_items(_files(["don.pdf"]), None, {0: ["don"]})
    assert [(a["fileIndex"], a["componentIndex"], a["loaiBan"]) for a in attachments] == [(0, 2, "Bản chính")]
    assert attachments[0]["target"] == "attp-row" and attachments[0]["untickUnplannedRows"] is True
    assert attachments[0]["documentName"] == "Đơn xác nhận lại thời hạn đất nông nghiệp"
    assert any("Giấy chứng nhận đã cấp (dòng 1)" in w for w in warnings)
    assert not any("dòng 2" in w for w in warnings)


def test_gcn_and_don_follow_attachment_mapping():
    attachments, warnings, _ = planner.build_plan_items(_files(["don.pdf", "gcn.pdf"]), None,
                                                        {0: ["don"], 1: ["gcn"]})
    assert [(a["fileIndex"], a["componentIndex"], a["loaiBan"]) for a in attachments] == [
        (1, 1, "Bản chính"), (0, 2, "Bản chính")]
    assert warnings == []


def test_bundle_attaches_whole_file_to_each_row_keeping_name():
    attachments, warnings, _ = planner.build_plan_items(_files(["ho-so.pdf"]), None, {0: ["don", "gcn"]})
    assert [(a["componentIndex"], a["documentName"]) for a in attachments] == [(1, "ho-so.pdf"), (2, "ho-so.pdf")]
    assert any("gộp nhiều giấy tờ" in w for w in warnings)


def test_identity_and_authorization_go_to_add_document():
    attachments, _, _ = planner.build_plan_items(
        _files(["don.pdf", "gcn.pdf", "cccd.pdf", "uq.pdf"]), None,
        {0: ["don"], 1: ["gcn"], 2: ["identity"], 3: ["authorization"]})
    assert [a.get("componentIndex") or a["componentName"] for a in attachments] == [
        1, 2, "Căn cước công dân", "Văn bản ủy quyền"]
    cccd, uq = attachments[2], attachments[3]
    assert cccd["target"] == uq["target"] == "add-document-dialog"
    assert (cccd["loaiBan"], uq["loaiBan"]) == ("Bản sao", "Bản chính")
    assert cccd["fallbackComponentName"] == planner._ROWS[2]


def test_unknown_document_goes_to_row_2_with_warning():
    attachments, warnings, _ = planner.build_plan_items(_files(["la.pdf"]), None, {0: ["other"]})
    assert [(a["componentIndex"], a["documentName"]) for a in attachments] == [(2, "la")]
    assert any("la.pdf" in w for w in warnings) and any("dòng 2" in w for w in warnings)


def test_component_names_resolve_to_their_own_row_on_fe():
    for stt, name in planner._ROWS.items():
        assert [i for i, row in enumerate(_ROWS, start=1) if _fe_matches(row, name)] == [stt]


# --------------------------------------------------------------------------------------
# ĐÍNH KÈM — TÁCH
# --------------------------------------------------------------------------------------
def _pdf_data_url(pages: int) -> str:
    with fitz.open() as doc:
        for _ in range(pages):
            doc.new_page()
        return "data:application/pdf;base64," + base64.b64encode(doc.tobytes()).decode()


def test_dispatcher_picks_mode_from_split_setting(monkeypatch):
    calls = []

    async def fake_tach(files, options, session):
        calls.append("tach")
        return {}

    async def fake_khong_tach(files, options, session):
        calls.append("khong_tach")
        return {}

    monkeypatch.setattr(dispatcher.tach, "plan", fake_tach)
    monkeypatch.setattr(dispatcher.khong_tach, "plan", fake_khong_tach)
    for options in ({"splitDocuments": True}, {}, None, {"splitDocuments": "true"}):
        asyncio.run(attach.plan([], options))
    assert calls == ["tach", "khong_tach", "khong_tach", "khong_tach"]


def _patch_split(monkeypatch, segment):
    from app.services import ocr

    text = "\n".join(f"───── Trang {n}/4 ─────\nnội dung trang {n}" for n in range(1, 5))

    async def fake_ocr(files):
        return [{"name": item["name"], "type": item["type"], "text": text} for item in files]

    async def fake_classify_ocr(files):
        return [{"name": item["name"], "text": "ocr"} for item in files]

    async def fake_classify(documents, titles=None):
        # Giấy cắt: 0 = Đơn (2 trang), 1 = Giấy chứng nhận; tệp gốc (khi chia lỗi) gộp cả hai.
        types = {0: ["don", "gcn"]} if len(documents) == 1 else {0: ["don"], 1: ["gcn"]}
        return {item["index"]: types[item["index"]] for item in documents}

    monkeypatch.setattr(ocr, "ocr_per_file", fake_ocr)
    monkeypatch.setattr(khanh_hoa_tach_giay_to, "_segment", segment)
    monkeypatch.setattr(planner, "_ocr_for_classify", fake_classify_ocr)
    monkeypatch.setattr(planner, "_classify_with_llm", fake_classify)
    return [SimpleNamespace(name="ho-so.pdf", type="application/pdf", dataUrl=_pdf_data_url(4), role="ho_so")]


def test_split_bundle_to_rows_without_missing_pages(monkeypatch):
    async def fake_segment(pages_by_file):
        # Trang 2 "II- Xác nhận của UBND cấp xã" nối tiếp Đơn; Giấy chứng nhận từ trang 3.
        return {0: [(0, "Đơn xin xác nhận lại thời hạn"), (2, "Giấy chứng nhận")]}

    files = _patch_split(monkeypatch, fake_segment)
    result = asyncio.run(attach.plan(files, {"splitDocuments": True}))

    assert [(a["componentIndex"], a["sourceSegments"]) for a in result["attachments"]] == [
        (1, [{"fileIndex": 0, "pageIndexes": [2, 3]}]), (2, [{"fileIndex": 0, "pageIndexes": [0, 1]}])]
    pages = sorted(p for a in result["attachments"] for seg in a["sourceSegments"] for p in seg["pageIndexes"])
    assert pages == [0, 1, 2, 3]


def test_split_failure_falls_back_to_whole_file(monkeypatch):
    async def broken_segment(pages_by_file):
        raise RuntimeError("LLM hỏng")

    files = _patch_split(monkeypatch, broken_segment)
    result = asyncio.run(attach.plan(files, {"splitDocuments": True}))

    assert [a["componentIndex"] for a in result["attachments"]] == [1, 2]
    assert all("sourceSegments" not in a for a in result["attachments"])
    assert any("Tách giấy tờ" in e for e in result["errors"])


# --------------------------------------------------------------------------------------
# ĐIỀN
# --------------------------------------------------------------------------------------
_HOME = {"tinh": "Quảng Trị", "xa": "Xã Cam Lộ", "chiTietDuoiXa": "Thôn Đông"}
_FACTS = dict(
    ChuHoSo_HoTen="Lê Văn An", ChuHoSo_SoDinhDanh="045074012345", ChuHoSo_NoiCuTru=_HOME,
    VoChong_HoTen="Trần Thị Bình", VoChong_SoDinhDanh="045178012345",
    Don_NguoiSuDungDat="Hộ ông Lê Văn An-bà Trần Thị Bình,",
    Don_NoiDungDeNghi="từ 15/10/2013 đến 15/10/2063",
    ThuaDat_SoThua="34/1", ThuaDat_SoTo="24", ThuaDat_XuDong="Đồng Mẫu", ThuaDat_DienTich="288m2",
    ThuaDat_MucDich="Nông Nghiệp.",
    ThuaDat_DiaChi="Thôn Tây, xã Cam Thành", ThuaDat_DiaChiHienNay="Thôn Đông, xã Cam Lộ, tỉnh Quảng Trị",
    GCN_SoPhatHanh="AK 123456", GCN_SoVaoSo="01234", GCN_NgayCap="16/10/2006",
)


def _facts(**values) -> list[dict]:
    return [{"name": name, "value": value} for name, value in values.items()]


def _values(fields: list[dict]) -> dict:
    return {item["name"]: item["value"] for item in fields if not item.get("clear")}


def test_self_submit_fills_like_mapping():
    fields, warnings = mapper.enrich(_facts(**_FACTS))
    values = _values(fields)
    assert values["data[fullname]"] == values["data[ownerFullname]"] == "Lê Văn An"
    assert values["data[identityNumber]"] == values["data[ownerIdentityNumber]"] == "045074012345"
    assert values["data[gender]"] == values["data[ownerGender]"] == "Nam"  # chữ số thứ 4 = 0
    assert values["data[isOwnerDossier]"] is True and values["data[isCheckPostOfficerQBH]"] is True
    assert values["data[ownerAddress]"] == "Thôn Đông" and values["data[district1]"] == "Xã Cam Lộ"
    assert (values["data[test1]"], values["data[test2]"]) == ("045178012345", "Trần Thị Bình")
    assert (values["data[test4]"], values["data[test5]"]) == ("24", "34/1")
    assert values["data[diaChiThuaDat]"] == "Thôn Tây, xã Cam Thành (nay là Thôn Đông, xã Cam Lộ, tỉnh Quảng Trị)"
    assert values["data[noidungyeucaugiaiquyet]"] == (
        "Đề nghị xác nhận lại thời hạn sử dụng đất nông nghiệp từ 15/10/2013 đến 15/10/2063 – Hộ ông Lê Văn An - bà "
        "Trần Thị Bình; thửa đất số 34/1, tờ bản đồ số 24, xứ đồng Đồng Mẫu, diện tích 288 m², mục đích sử dụng: Nông "
        "nghiệp; địa điểm: Thôn Tây, xã Cam Thành (nay là Thôn Đông, xã Cam Lộ, tỉnh Quảng Trị); GCN QSDĐ số phát hành "
        "AK 123456, số vào sổ 01234, ngày cấp 16/10/2006")
    # Đơn không ghi số điện thoại → ô bắt buộc để trống tô đỏ + cảnh báo; ngày sinh (không có CCCD) trả trống.
    assert "data[phoneNumber]" in {item["name"] for item in fields if item.get("markEmpty")}
    assert "data[ownerBirthday]" in {item["name"] for item in fields if item.get("clear")}
    assert any("số điện thoại" in w for w in warnings)


def test_noi_dung_without_don_line_uses_names_and_skips_missing_parts():
    facts = {key: _FACTS[key] for key in ("ChuHoSo_HoTen", "ChuHoSo_SoDinhDanh", "VoChong_HoTen", "VoChong_SoDinhDanh",
                                          "ThuaDat_SoThua", "ThuaDat_SoTo")}
    values = _values(mapper.enrich(_facts(**facts))[0])
    assert values["data[noidungyeucaugiaiquyet]"] == (
        "Đề nghị xác nhận lại thời hạn sử dụng đất nông nghiệp – ông Lê Văn An - bà Trần Thị Bình; thửa đất số 34/1, tờ "
        "bản đồ số 24")
    assert "data[diaChiThuaDat]" not in values


def test_noi_dung_does_not_repeat_lead_and_upper_names_title_cased():
    values = _values(mapper.enrich(_facts(
        ChuHoSo_HoTen="LÊ VĂN AN", ChuHoSo_SoDinhDanh="045074012345",
        Don_NoiDungDeNghi="Xác nhận lại thời hạn sử dụng đất từ 15/10/2013 đến 15/10/2063."))[0])
    assert values["data[ownerFullname]"] == "LÊ VĂN AN"  # ô họ tên giữ chữ in hoa như thẻ
    assert values["data[noidungyeucaugiaiquyet]"] == (
        "Đề nghị xác nhận lại thời hạn sử dụng đất từ 15/10/2013 đến 15/10/2063 – ông Lê Văn An")


def test_authorized_person_submits():
    fields, _ = mapper.enrich(_facts(**_FACTS, NguoiNop_HoTen="Phạm Văn Cường", NguoiNop_SoDinhDanh="045095012345",
                                     NguoiNop_DienThoai="0912345678"))
    values = _values(fields)
    assert values["data[fullname]"] == "Phạm Văn Cường" and values["data[phoneNumber]"] == "0912345678"
    assert values["data[ownerFullname]"] == "Lê Văn An"
    assert values["data[isOwnerDossier]"] is False and values["data[isCheckPostOfficerQBH]"] is True


def test_schema_fields():
    assert {"Don_NguoiSuDungDat", "Don_NoiDungDeNghi", "ThuaDat_XuDong", "ThuaDat_DienTich", "ThuaDat_MucDich",
            "ThuaDat_DiaChiHienNay", "GCN_SoPhatHanh", "GCN_SoVaoSo", "GCN_NgayCap", "VoChong_HoTen"} <= ALLOWED
    assert COMPACT_COMP_BY_NAME["ThuaDat_DiaChi"] == "x-input"
    assert COMPACT_COMP_BY_NAME["GCN_NgayCap"] == "x-date"


# --------------------------------------------------------------------------------------
# REGISTRY + NHẬN DIỆN + LINK KÊ KHAI + TRỢ LÝ
# --------------------------------------------------------------------------------------
def _detect(url: str, body: str) -> str:
    text = fold(body)
    best, best_score = "", 0
    for procedure in PROCEDURES:
        detect = procedure.get("detect") or {}
        if not detect.get("textPriority"):
            continue
        if detect.get("urlScope") and not any(scope.lower() in url for scope in detect["urlScope"]):
            continue
        phrases = [fold(phrase) for phrase in detect.get("textIncludes") or []]
        if phrases and all(phrase in text for phrase in phrases) and sum(map(len, phrases)) > best_score:
            best, best_score = procedure["key"], sum(map(len, phrases))
    return best


def test_detect_by_province_domain():
    title = get_procedure(_KEY)["label"].removeprefix("Quảng Trị - ")
    assert _detect("https://dichvucong.quangtri.gov.vn/vi/padsvc/apply-online/abc", title) == _KEY
    assert _detect("https://dichvucong.khanhhoa.gov.vn/vi/padsvc/apply-online/abc", title) != _KEY


def test_registry_and_ke_khai_link_province_only():
    procedure = get_procedure(_KEY)
    assert procedure["supportsSplitDocuments"] is True and procedure_province_slugs(procedure) == ["quangtri"]
    assert get_pipeline(_KEY).__module__.startswith(_MODULE + ".process")
    assert get_attach_pipeline(_KEY).__module__.startswith(_MODULE + ".attach")
    link = next(link for link in KE_KHAI_LINKS if link["key"] == _KEY)
    assert link["code"] == "1.013947" and link["label"] == procedure["label"]
    assert link["provinceOnlyAgency"] is True and "selectSo" not in link


def test_tro_ly_chi_tai_khoan_quang_tri_chon_tinh():
    from app.channels.handfree import procedure_registry as handfree
    from app.channels.handfree.chat.field_review import registry as field_review_registry
    from app.channels.handfree.chat.procedure_picker.prompt import PROCEDURE_HINTS
    from app.channels.handfree.chat.script_mong import PROCEDURE_HMONG

    procedure = handfree.get_procedure(_KEY)
    core = get_procedure(_KEY)
    link = next(link for link in KE_KHAI_LINKS if link["key"] == _KEY)
    assert "Quảng Trị - " + procedure["label"] == core["label"] and procedure["detect"] == core["detect"]
    assert procedure["keKhaiUrl"] == link["url"] and handfree.procedure_code(procedure) == "1.013947"
    assert procedure["agencyProvinceOnly"] is True and procedure["agencyProvince"] == "Quảng Trị"
    assert procedure["bxdFlow"]["capability"] == "supportsBxdFlowQuangTri"
    assert procedure["supportsSplitDocuments"] is True
    assert field_review_registry.get(_KEY)["required"] == ()
    assert handfree.is_allowed_in_province(procedure, "quangtri")
    assert not handfree.is_allowed_in_province(procedure, "khanhhoa")
    assert handfree.get_pipeline(_KEY) is get_pipeline(_KEY)
    assert PROCEDURE_HMONG[_KEY] and PROCEDURE_HINTS[_KEY]
