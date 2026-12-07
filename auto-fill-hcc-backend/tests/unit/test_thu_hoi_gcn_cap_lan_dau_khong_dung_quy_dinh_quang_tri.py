import asyncio
import base64
from types import SimpleNamespace

import fitz

from app.pipelines._shared import fold
from app.pipelines._shared import khanh_hoa_tach_giay_to
from app.pipelines.thu_hoi_gcn_cap_lan_dau_khong_dung_quy_dinh_quang_tri import attach
from app.pipelines.thu_hoi_gcn_cap_lan_dau_khong_dung_quy_dinh_quang_tri.attach import planner as dispatcher
from app.pipelines.thu_hoi_gcn_cap_lan_dau_khong_dung_quy_dinh_quang_tri.attach.dinh_kem_khong_tach import planner
from app.pipelines.thu_hoi_gcn_cap_lan_dau_khong_dung_quy_dinh_quang_tri.process import mapper
from app.pipelines.thu_hoi_gcn_cap_lan_dau_khong_dung_quy_dinh_quang_tri.process.schema import (
    ALLOWED,
    COMPACT_COMP_BY_NAME,
)
from app.procedures.ke_khai_links import KE_KHAI_LINKS, procedure_province_slugs
from app.procedures.registry import PROCEDURES, get_attach_pipeline, get_pipeline, get_procedure

_KEY = "thu-hoi-gcn-cap-lan-dau-khong-dung-quy-dinh-quang-tri"

# Cột "Tên giấy tờ" của 2 dòng thành phần hồ sơ trên cổng (ảnh ánh xạ).
_ROWS = [
    "(1) Văn bản kiến nghị việc cấp Giấy chứng nhận không đúng quy định của pháp luật đất đai (bản chính)",
    "(2) Giấy chứng nhận đã cấp (bản gốc).",
]


def _fe_matches(row_text: str, name: str) -> bool:
    row, want = fold(row_text), fold(name)
    return row == want or want in row or row in want


def _files(names: list[str]) -> list[dict]:
    return [{"name": name, "type": "application/pdf"} for name in names]


# --------------------------------------------------------------------------------------
# ĐÍNH KÈM — KHÔNG TÁCH
# --------------------------------------------------------------------------------------
def test_sample_two_files_follow_attachment_mapping():
    """Ảnh ánh xạ: Đơn đề nghị thu hồi → dòng 1, Giấy chứng nhận → dòng 2, cả hai "1 Bản chính", mỗi file một lần."""
    attachments, warnings, _ = planner.build_plan_items(_files(["don.pdf", "so-do.pdf"]), None,
                                                        {0: ["don_de_nghi"], 1: ["gcn"]})
    assert [(item["fileIndex"], item["componentIndex"], item["loaiBan"]) for item in attachments] == [
        (0, 1, "Bản chính"), (1, 2, "Bản chính")]
    assert all(item["target"] == "attp-row" and item["untickUnplannedRows"] is True for item in attachments)
    assert attachments[0]["documentName"] == "Đơn đề nghị thu hồi Giấy chứng nhận"
    assert warnings == []


def test_identity_and_authorization_go_through_add_document():
    attachments, _, _ = planner.build_plan_items(_files(["don.pdf", "gcn.pdf", "cccd.pdf", "uq.pdf"]), None,
                                                 {0: ["don_de_nghi"], 1: ["gcn"], 2: ["identity"],
                                                  3: ["authorization"]})
    added = [item for item in attachments if item["target"] == "add-document-dialog"]
    assert [(item["componentName"], item["loaiBan"]) for item in added] == [
        ("Căn cước công dân", "Bản sao"), ("Văn bản ủy quyền", "Bản chính")]
    assert all(item["fallbackComponentName"] == planner._ROWS[1] for item in added)


def test_bundled_file_goes_to_every_place_and_keeps_name():
    attachments, warnings, _ = planner.build_plan_items(_files(["ho-so.pdf"]), None, {0: ["don_de_nghi", "gcn"]})
    assert [(item["componentIndex"], item["documentName"]) for item in attachments] == [
        (1, "ho-so.pdf"), (2, "ho-so.pdf")]
    assert len(warnings) == 1 and "dòng 1, dòng 2" in warnings[0]


def test_unknown_and_missing_documents_warn():
    attachments, warnings, _ = planner.build_plan_items(_files(["la.pdf"]), None, {0: ["other"]})
    assert [(item["componentIndex"], item["documentName"]) for item in attachments] == [(1, "la")]
    assert "la.pdf" in warnings[0]
    assert any("dòng 1" in text and "Đơn đề nghị" in text for text in warnings)
    assert any("dòng 2" in text for text in warnings)


def test_component_names_resolve_to_their_own_row_on_fe():
    for stt, name in planner._ROWS.items():
        assert [index for index, row in enumerate(_ROWS, start=1) if _fe_matches(row, name)] == [stt]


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


def test_split_each_document_to_its_row_without_missing_pages(monkeypatch):
    """Tách file gộp: Đơn tr.1–2 → dòng 1, Giấy chứng nhận tr.3–4 → dòng 2; đủ 4 trang."""
    from app.services import ocr

    text = "\n".join(f"───── Trang {n}/4 ─────\nnội dung trang {n}" for n in range(1, 5))

    async def fake_ocr(files):
        return [{"name": item["name"], "type": item["type"], "text": text} for item in files]

    async def fake_segment(pages_by_file):
        return {0: [(0, "Đơn đề nghị thu hồi"), (2, "Giấy chứng nhận")]}

    async def fake_classify_ocr(files):
        return [{"name": item["name"], "text": "ocr"} for item in files]

    async def fake_classify(documents, titles=None):
        types = {0: ["don_de_nghi"], 1: ["gcn"]}
        return {item["index"]: types[item["index"]] for item in documents}

    monkeypatch.setattr(ocr, "ocr_per_file", fake_ocr)
    monkeypatch.setattr(khanh_hoa_tach_giay_to, "_segment", fake_segment)
    monkeypatch.setattr(planner, "_ocr_for_classify", fake_classify_ocr)
    monkeypatch.setattr(planner, "_classify_with_llm", fake_classify)
    files = [SimpleNamespace(name="ho-so.pdf", type="application/pdf", dataUrl=_pdf_data_url(4), role="ho_so")]

    result = asyncio.run(attach.plan(files, {"splitDocuments": True}))

    assert [(item["componentIndex"], item["sourceSegments"]) for item in result["attachments"]] == [
        (1, [{"fileIndex": 0, "pageIndexes": [0, 1]}]), (2, [{"fileIndex": 0, "pageIndexes": [2, 3]}])]


def test_split_failure_falls_back_to_whole_file(monkeypatch):
    from app.services import ocr

    async def fake_ocr(files):
        return [{"name": item["name"], "type": item["type"], "text": "ocr"} for item in files]

    async def broken_segment(pages_by_file):
        raise ValueError("JSON hỏng")

    async def fake_classify(documents, titles=None):
        return {0: ["don_de_nghi", "gcn"]}

    monkeypatch.setattr(ocr, "ocr_per_file", fake_ocr)
    monkeypatch.setattr(khanh_hoa_tach_giay_to, "_segment", broken_segment)
    monkeypatch.setattr(planner, "_ocr_for_classify", fake_ocr)
    monkeypatch.setattr(planner, "_classify_with_llm", fake_classify)
    files = [SimpleNamespace(name="ho-so.pdf", type="application/pdf", dataUrl=_pdf_data_url(2), role="ho_so")]

    result = asyncio.run(attach.plan(files, {"splitDocuments": True}))

    assert [(item["componentIndex"], "sourceSegments" in item) for item in result["attachments"]] == [
        (1, False), (2, False)]
    assert result["errors"][0].startswith("Tách giấy tờ: JSON hỏng")


# --------------------------------------------------------------------------------------
# ĐIỀN
# --------------------------------------------------------------------------------------
_HOME = {"tinh": "Quảng Trị", "xa": "Xã Cam Lộ", "chiTietDuoiXa": "Thôn 02"}
_DE_NGHI = ("Gia đình chúng tôi đề nghị các cấp có thẩm quyền thu hồi/hủy bỏ Giấy chứng nhận quyền sử dụng đất số vào "
            "sổ CH 00012; số phát hành: BD 123456; cấp ngày 31/12/2009; diện tích 1.200 m²; mục đích sử dụng đất: RSX;")
_FACTS = dict(
    ChuHoSo_HoTen="Trần Thị Mai",
    ChuHoSo_NgaySinh="21/5/1950",
    ChuHoSo_SoDinhDanh="045150012345",
    ChuHoSo_NgayCap="07/9/2021",
    ChuHoSo_NoiCuTru=_HOME,
    VoChong_HoTen="Lê Văn Hùng",
    VoChong_SoDinhDanh="060 123 456",
    Don_NoiDungDeNghi=_DE_NGHI,
    ThuaDat_SoThua="45",
    ThuaDat_SoTo="2",
    ThuaDat_DiaChi="Tổ 5, thị trấn Cam Lộ, huyện Cam Lộ, tỉnh Quảng Trị.",
    ThuaDat_DiaChiHienNay="khu phố 5, xã Cam Lộ, tỉnh Quảng Trị",
)


def _facts(**values) -> list[dict]:
    return [{"name": name, "value": value} for name, value in values.items()]


def _values(fields: list[dict]) -> dict:
    return {item["name"]: item["value"] for item in fields if not item.get("clear")}


def test_self_submit_fills_like_mapping():
    fields, warnings = mapper.enrich(_facts(**_FACTS))
    values = _values(fields)
    assert values["data[fullname]"] == values["data[ownerFullname]"] == "Trần Thị Mai"
    assert values["data[identityNumber]"] == values["data[ownerIdentityNumber]"] == "045150012345"
    assert values["data[identityDate]"] == "07/09/2021" and values["data[birthday]"] == "21/05/1950"
    assert values["data[gender]"] == values["data[ownerGender]"] == "Nữ"  # chữ số thứ 4 = 1
    assert values["data[address]"] == "Thôn 02" and values["data[district1]"] == "Xã Cam Lộ"
    assert values["data[isOwnerDossier]"] is True and values["data[isCheckPostOfficerQBH]"] is True
    assert values["data[noidungyeucaugiaiquyet]"] == _DE_NGHI.rstrip(";")
    # Khối vợ/chồng: người còn lại trên Giấy chứng nhận, số CMND 9 số in trên đó.
    assert (values["data[test1]"], values["data[test2]"]) == ("060123456", "Lê Văn Hùng")
    assert values["data[diaChiThuaDat]"] == (
        "Tổ 5, thị trấn Cam Lộ, huyện Cam Lộ, tỉnh Quảng Trị (nay là khu phố 5, xã Cam Lộ, tỉnh Quảng Trị)")
    assert (values["data[test4]"], values["data[test5]"]) == ("2", "45")
    # Hồ sơ không có số điện thoại → ô bắt buộc để trống, tô đỏ.
    marked = {item["name"] for item in fields if item.get("markEmpty")}
    assert "data[phoneNumber]" in marked
    assert warnings == []


def test_missing_request_paragraph_falls_back_to_procedure_name():
    fields, warnings = mapper.enrich(_facts(ThuaDat_SoThua="45", ThuaDat_SoTo="2"))
    values = _values(fields)
    assert values["data[noidungyeucaugiaiquyet]"] == (
        "Đề nghị thu hồi Giấy chứng nhận đã cấp lần đầu không đúng quy định của pháp luật đất đai – thửa đất số 45, tờ "
        "bản đồ số 2")
    assert warnings and "người ký Đơn đề nghị thu hồi" in warnings[0]


def test_schema_fields():
    assert {"Don_NoiDungDeNghi", "ThuaDat_DiaChi", "ThuaDat_DiaChiHienNay", "VoChong_HoTen"} <= ALLOWED
    assert COMPACT_COMP_BY_NAME["ThuaDat_DiaChi"] == "x-input"  # chữ nguyên văn Giấy chứng nhận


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
    assert _detect("https://dichvucong.laocai.gov.vn/vi/padsvc/apply-online/abc", title) != _KEY


def test_registry_and_ke_khai_link():
    procedure = get_procedure(_KEY)
    assert procedure["supportsSplitDocuments"] is True and procedure["hasAttachmentStep"] is True
    assert procedure_province_slugs(procedure) == ["quangtri"]
    assert get_pipeline(_KEY).__module__.startswith(
        "app.pipelines.thu_hoi_gcn_cap_lan_dau_khong_dung_quy_dinh_quang_tri.process")
    assert get_attach_pipeline(_KEY).__module__.startswith(
        "app.pipelines.thu_hoi_gcn_cap_lan_dau_khong_dung_quy_dinh_quang_tri.attach")
    links = [link for link in KE_KHAI_LINKS if link["key"] == _KEY]
    assert len(links) == 1 and links[0]["code"] == "1.012818" and links[0]["label"] == procedure["label"]


def test_tro_ly_chi_tai_khoan_quang_tri_dung_pipeline_loi():
    from app.channels.handfree import procedure_registry as handfree
    from app.channels.handfree.chat.field_review import registry as field_review_registry
    from app.channels.handfree.chat.procedure_picker.prompt import PROCEDURE_HINTS
    from app.channels.handfree.chat.script_mong import PROCEDURE_HMONG

    procedure = handfree.get_procedure(_KEY)
    core = get_procedure(_KEY)
    link = next(link for link in KE_KHAI_LINKS if link["key"] == _KEY)
    assert "Quảng Trị - " + procedure["label"] == core["label"]
    assert procedure["detect"] == core["detect"]
    assert procedure["keKhaiUrl"] == link["url"] and handfree.procedure_code(procedure) == "1.012818"
    assert procedure["bxdFlow"]["capability"] == "supportsBxdFlowQuangTri"
    assert procedure["supportsSplitDocuments"] is True
    assert field_review_registry.get(_KEY)["required"] == ()
    assert handfree.is_allowed_in_province(procedure, "quangtri")
    assert not handfree.is_allowed_in_province(procedure, "laocai")
    assert handfree.get_pipeline(_KEY) is get_pipeline(_KEY)
    assert handfree.get_attach_pipeline(_KEY) is get_attach_pipeline(_KEY)
    assert PROCEDURE_HMONG[_KEY] and PROCEDURE_HINTS[_KEY]
