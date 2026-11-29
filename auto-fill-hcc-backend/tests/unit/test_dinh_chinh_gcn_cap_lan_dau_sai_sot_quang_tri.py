import asyncio
import base64
from types import SimpleNamespace

import fitz

from app.pipelines._shared import fold
from app.pipelines.dinh_chinh_gcn_cap_lan_dau_sai_sot_quang_tri import attach
from app.pipelines.dinh_chinh_gcn_cap_lan_dau_sai_sot_quang_tri.attach import planner as dispatcher
from app.pipelines.dinh_chinh_gcn_cap_lan_dau_sai_sot_quang_tri.attach.dinh_kem_khong_tach import planner
from app.pipelines.dinh_chinh_gcn_cap_lan_dau_sai_sot_quang_tri.attach.dinh_kem_khong_tach.prompt import SYSTEM_PROMPT
from app.pipelines.dinh_chinh_gcn_cap_lan_dau_sai_sot_quang_tri.attach.dinh_kem_tach import planner as tach
from app.pipelines.dinh_chinh_gcn_cap_lan_dau_sai_sot_quang_tri.attach.dinh_kem_tach.prompt import (
    SYSTEM_PROMPT as TACH_PROMPT,
)
from app.pipelines.dinh_chinh_gcn_cap_lan_dau_sai_sot_quang_tri.process import mapper
from app.pipelines.dinh_chinh_gcn_cap_lan_dau_sai_sot_quang_tri.process.schema import FIELDS
from app.procedures.ke_khai_links import KE_KHAI_LINKS, procedure_province_slugs
from app.procedures.registry import PROCEDURES, get_attach_pipeline, get_pipeline, get_procedure

_KEY = "dinh-chinh-gcn-cap-lan-dau-sai-sot-quang-tri"
_PAGE = "Nội dung trang đủ dài để không bị coi là trang trắng của bản scan hồ sơ đính chính giấy chứng nhận. " * 2
_BUNDLE = ["don_bien_dong", "chung_minh_sai_sot", "authorization", "gcn", "identity"]
# Tên dòng trên cổng (ảnh ánh xạ).
_PORTAL_ROWS = [
    "Đơn đăng ký biến động đất đai, tài sản gắn liền với đất theo Mẫu số 18",
    "- Bản gốc Giấy chứng nhận đã cấp.",
    "Văn bản về việc ủy quyền theo quy định của pháp luật về dân sự đối với trường hợp thực hiện thủ tục thông qua "
    "người đại diện.",
    "Giấy tờ chứng minh sai sót thông tin của người được cấp Giấy chứng nhận so với thông tin tại thời điểm đề nghị "
    "đính chính hoặc sai sót thông tin về thửa đất, tài sản gắn liền với đất so với thông tin Giấy chứng nhận đã cấp.",
]


def _files(names: list[str]) -> list[dict]:
    return [{"name": name, "type": "application/pdf"} for name in names]


# --------------------------------------------------------------------------------------
# ĐÍNH KÈM — KHÔNG TÁCH
# --------------------------------------------------------------------------------------
def test_sample_bundle_and_photos_follow_attachment_mapping():
    """Ảnh ánh xạ: file scan gộp 20 trang đính chung cả 4 dòng; hai ảnh chụp bản gốc Giấy chứng nhận → dòng 2."""
    attachments, warnings, _ = planner.build_plan_items(
        _files(["ho-so.pdf", "gcn-1.jpg", "gcn-2.jpg"]), None, {0: _BUNDLE, 1: ["gcn"], 2: ["gcn"]})
    assert [(item["fileIndex"], item["componentIndex"], item["loaiBan"]) for item in attachments] == [
        (0, 1, "Bản chính"), (0, 2, "Bản chính"), (1, 2, "Bản chính"), (2, 2, "Bản chính"), (0, 3, "Bản chính"),
        (0, 4, "Bản sao")]
    assert {item["documentName"] for item in attachments if item["fileIndex"] == 0} == {"ho-so.pdf"}
    assert attachments[2]["documentName"] == "Giấy chứng nhận quyền sử dụng đất đã cấp"
    assert all(item["untickUnplannedRows"] is True and item["target"] == "attp-row" for item in attachments)
    assert len(warnings) == 1 and "dòng 1, 2, 3, 4" in warnings[0]


def test_identity_and_unknown_go_to_row_4_and_missing_warnings():
    attachments, warnings, _ = planner.build_plan_items(_files(["cccd.jpg", "la.pdf"]), None,
                                                        {0: ["identity"], 1: ["other"]})
    assert [(item["componentIndex"], item["documentName"]) for item in attachments] == [
        (4, "Căn cước công dân"), (4, "la.pdf")]
    assert any("Đơn đăng ký biến động" in w for w in warnings) and any("Giấy chứng nhận đã cấp" in w for w in warnings)


def test_row_names_resolve_on_fe():
    for row, name in planner._ROWS.items():
        assert fold(name) in fold(_PORTAL_ROWS[row - 1])
        assert all(fold(name) not in fold(other) for i, other in enumerate(_PORTAL_ROWS, 1) if i != row)


def test_prompts_list_every_type():
    for doc_type in list(planner._ROUTES) + ["other"]:
        assert doc_type in SYSTEM_PROMPT and doc_type in TACH_PROMPT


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

    monkeypatch.setattr(dispatcher, "plan_with_split", fake_tach)
    monkeypatch.setattr(dispatcher, "plan_without_split", fake_khong_tach)
    for options in ({"splitDocuments": True}, {}, None, {"splitDocuments": "true"}):
        asyncio.run(attach.plan([], options))
    assert calls == ["tach", "khong_tach", "khong_tach", "khong_tach"]


def test_split_sample_bundle_pages_follow_mapping():
    """Bộ 20 trang như ảnh ánh xạ: trắng tr.6, 8, 10, 12, 18, 20 bị bỏ, không sót trang có chữ."""
    pages = [_PAGE] * 20
    for blank in (5, 7, 9, 11, 17, 19):
        pages[blank] = ""
    documents = {0: [(0, "don_bien_dong", "Đơn đăng ký biến động"), (2, "chung_minh_sai_sot", "Đơn cam kết tài sản"),
                     (4, "authorization", "Giấy ủy quyền"), (8, "chung_minh_sai_sot", "Biên bản làm việc"),
                     (10, "chung_minh_sai_sot", "Giấy khai sinh"), (12, "chung_minh_sai_sot", "Giấy chứng nhận kết hôn"),
                     (14, "gcn", "Giấy chứng nhận"), (16, "identity", "Căn cước công dân"),
                     (18, "identity", "Căn cước")]}
    attachments, warnings, _ = tach.build_plan_items(_files(["ho-so.pdf"]), {0: pages}, documents)
    assert [(item["componentIndex"], [p + 1 for p in item["sourceSegments"][0]["pageIndexes"]])
            for item in attachments] == [
        (1, [1, 2]), (2, [15, 16]), (3, [5, 7]), (4, [3, 4, 9, 11, 13, 14, 17, 19])]
    assert attachments[3]["loaiBan"] == "Bản sao"
    covered = {p for item in attachments for p in item["sourceSegments"][0]["pageIndexes"]}
    assert covered == {p for p in range(20) if pages[p]}
    assert warnings == []


def test_split_photo_goes_whole():
    attachments, _, _ = tach.build_plan_items(_files(["gcn.jpg"]), {0: ["bìa giấy chứng nhận"]},
                                              {0: [(0, "gcn", "Giấy chứng nhận")]})
    assert [(item["componentIndex"], "sourceSegments" in item) for item in attachments] == [(2, False)]


def test_split_plan_cuts_real_pdf_pages(monkeypatch):
    from app.services import ocr

    text = "\n".join(f"───── Trang {n}/3 ─────\n{_PAGE}" for n in range(1, 4))

    async def fake_ocr(files):
        return [{"name": item["name"], "type": item["type"], "text": text} for item in files]

    async def fake_chat(messages, **kwargs):
        return ('{"tep":[{"fileIndex":0,"giayTo":[{"trangDau":1,"docType":"don_bien_dong","ten":"Đơn"},'
                '{"trangDau":3,"docType":"gcn","ten":"Giấy chứng nhận"}]}]}')

    monkeypatch.setattr(ocr, "ocr_per_file", fake_ocr)
    monkeypatch.setattr(tach.client, "chat", fake_chat)
    files = [SimpleNamespace(name="ho-so.pdf", type="application/pdf", dataUrl=_pdf_data_url(3))]

    result = asyncio.run(attach.plan(files, {"splitDocuments": True}))

    assert [(item["componentIndex"], item["sourceSegments"]) for item in result["attachments"]] == [
        (1, [{"fileIndex": 0, "pageIndexes": [0, 1]}]), (2, [{"fileIndex": 0, "pageIndexes": [2]}])]


def test_split_falls_back_to_no_split_mode(monkeypatch):
    from app.services import ocr

    async def fake_ocr(files):
        return [{"name": item["name"], "type": item["type"], "text": "ocr"} for item in files]

    async def broken_segment(units):
        raise ValueError("JSON hỏng")

    async def fake_chat(messages, **kwargs):
        return '{"documents":[{"index":0,"docTypes":["don_bien_dong","gcn"]}]}'

    monkeypatch.setattr(ocr, "ocr_per_file", fake_ocr)
    monkeypatch.setattr(planner, "_ocr_for_classify", fake_ocr)
    monkeypatch.setattr(tach, "_segment", broken_segment)
    monkeypatch.setattr(planner.client, "chat", fake_chat)
    files = [SimpleNamespace(name="ho-so.pdf", type="application/pdf", dataUrl="x")]

    result = asyncio.run(attach.plan(files, {"splitDocuments": True}))

    assert [(item["componentIndex"], "sourceSegments" in item) for item in result["attachments"]] == [
        (1, False), (2, False)]
    assert result["errors"][0].startswith("Tách giấy tờ: JSON hỏng")


# --------------------------------------------------------------------------------------
# ĐIỀN
# --------------------------------------------------------------------------------------
_AREA = {"tinh": "Quảng Trị", "xa": "Phường Đông Hà", "chiTietDuoiXa": "Khu phố 3"}
_OWNER = dict(
    ChuHoSo_HoTen="TRẦN VĂN AN",
    ChuHoSo_NgaySinh="02/03/1960",
    ChuHoSo_SoDinhDanh="045060000001",
    ChuHoSo_NgayCap="01/02/2026",
    ChuHoSo_NoiCap="BỘ CÔNG AN",
    ChuHoSo_NoiCuTru=_AREA,
    ChuHoSo_DienThoai="0912000444",
    VoChong_HoTen="LÊ THỊ KIM BÌNH",
    VoChong_SoDinhDanh="045165000002",
    Don_NoiDungDeNghi="-Đính chính chữ hộ: từ Hộ ông A và bà B thành ông A và bà B\n- Đính chính tên đệm: Từ bà Lê Thị "
                      "Bình thành bà Lê Thị Kim Bình",
    ThuaDat_SoThua="12",
    ThuaDat_SoTo="5",
    ThuaDat_DiaChi=_AREA,
)
_AGENT = dict(NguoiNop_HoTen="Phạm Thị Cúc", NguoiNop_NgaySinh="1990", NguoiNop_SoDinhDanh="045190000003",
              NguoiNop_NgayCap="11/08/2021", NguoiNop_NoiCap="Cục cảnh sát quản lý hành chính về trật tự xã hội",
              NguoiNop_NoiCuTru={"tinh": "Quảng Trị", "xa": "Phường Đông Hà", "chiTietDuoiXa": "Khu phố 9"})


def _facts(**values) -> list[dict]:
    return [{"name": name, "value": value} for name, value in values.items()]


def _values(fields: list[dict]) -> dict:
    return {item["name"]: item["value"] for item in fields if not item.get("clear")}


def test_authorized_submitter_like_mapping():
    fields, warnings = mapper.enrich(_facts(**_OWNER, **_AGENT))
    values = _values(fields)
    assert values["data[fullname]"] == "Phạm Thị Cúc" and values["data[gender]"] == "Nữ"
    assert values["data[identityNumber]"] == "045190000003" and values["data[address]"] == "Khu phố 9"
    assert values["data[ownerFullname]"] == "TRẦN VĂN AN" and values["data[ownerIdentityAgency]"] == "Bộ Công an"
    assert values["data[ownerPhoneNumber]"] == "0912000444"
    # Người nộp là bên được ủy quyền: không tích "chủ hồ sơ cũng là người nộp", vẫn tích "không phải cán bộ".
    assert values["data[isOwnerDossier]"] is False and values["data[isCheckPostOfficerQBH]"] is True
    # Số điện thoại trên Đơn là của chủ hồ sơ → không mượn; ngày sinh người nộp chỉ có năm → xoá ô cổng đổ sẵn.
    cleared = {item["name"]: item for item in fields if item.get("clear")}
    assert cleared["data[phoneNumber]"].get("markEmpty") is True and "data[birthday]" in cleared
    assert len(warnings) == 1 and "điện thoại" in warnings[0]
    assert values["data[noidungyeucaugiaiquyet]"] == (
        "-Đính chính chữ hộ: từ Hộ ông A và bà B thành ông A và bà B - Đính chính tên đệm: Từ bà Lê Thị Bình thành bà "
        "Lê Thị Kim Bình")
    assert (values["data[test1]"], values["data[test2]"]) == ("045165000002", "LÊ THỊ KIM BÌNH")
    assert values["data[diaChiThuaDat]"] == "Khu phố 3, phường Đông Hà, tỉnh Quảng Trị"
    assert (values["data[test4]"], values["data[test5]"]) == ("5", "12")


def test_self_submit_ticks_owner_box_and_uses_owner_phone():
    fields, warnings = mapper.enrich(_facts(**_OWNER))
    values = _values(fields)
    assert values["data[fullname]"] == "TRẦN VĂN AN" and values["data[phoneNumber]"] == "0912000444"
    assert values["data[isOwnerDossier]"] is True and values["data[isCheckPostOfficerQBH]"] is True
    assert warnings == []


def test_schema_overrides_descriptions_for_correction_dossier():
    desc = {field["name"]: field["desc"] for field in FIELDS}
    assert "TÊN ĐÚNG" in desc["VoChong_HoTen"] and "Nội dung biến động" in desc["Don_NoiDungDeNghi"]
    assert "CMND 9 số" in desc["ChuHoSo_SoDinhDanh"]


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
    title = "Đính chính Giấy chứng nhận đã cấp lần đầu có sai sót UBND phường Đông Hà"
    assert _detect("https://dichvucong.quangtri.gov.vn/vi/padsvc/apply-online/abc", title) == _KEY
    assert _detect("https://dichvucong.tuyenquang.gov.vn/vi/padsvc/apply-online/abc", title) != _KEY


def test_registry_and_ke_khai_link():
    procedure = get_procedure(_KEY)
    assert procedure["detect"]["urlScope"] == ["quangtri.gov.vn"]
    assert procedure["supportsSplitDocuments"] is True and procedure["hasAttachmentStep"] is True
    assert procedure_province_slugs(procedure) == ["quangtri"]
    assert get_pipeline(_KEY).__module__.startswith("app.pipelines.dinh_chinh_gcn_cap_lan_dau_sai_sot_quang_tri.process")
    assert get_attach_pipeline(_KEY).__module__.startswith(
        "app.pipelines.dinh_chinh_gcn_cap_lan_dau_sai_sot_quang_tri.attach")
    links = [link for link in KE_KHAI_LINKS if link["key"] == _KEY]
    assert len(links) == 1 and links[0]["code"] == "1.012796" and links[0]["label"] == procedure["label"]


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
    assert procedure["keKhaiUrl"] == link["url"] and handfree.procedure_code(procedure) == "1.012796"
    assert procedure["bxdFlow"]["capability"] == "supportsBxdFlowQuangTri"
    assert procedure["agencyProvince"] == "Quảng Trị" and "agencyProvinceOnly" not in procedure
    assert field_review_registry.get(_KEY)["required"] == ()
    assert handfree.is_allowed_in_province(procedure, "quangtri")
    assert not handfree.is_allowed_in_province(procedure, "tuyenquang")
    assert handfree.get_pipeline(_KEY) is get_pipeline(_KEY)
    assert handfree.get_attach_pipeline(_KEY) is get_attach_pipeline(_KEY)
    assert PROCEDURE_HMONG[_KEY] and PROCEDURE_HINTS[_KEY]
