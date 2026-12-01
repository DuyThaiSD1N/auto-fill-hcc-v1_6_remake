import asyncio
import base64
from types import SimpleNamespace

import fitz

from app.pipelines._shared import fold
from app.pipelines.xac_nhan_dieu_kien_dien_tich_nha_o_dang_ky_thuong_tru_quang_tri import attach
from app.pipelines.xac_nhan_dieu_kien_dien_tich_nha_o_dang_ky_thuong_tru_quang_tri.attach import planner as dispatcher
from app.pipelines.xac_nhan_dieu_kien_dien_tich_nha_o_dang_ky_thuong_tru_quang_tri.attach.dinh_kem_khong_tach import (
    planner,
)
from app.pipelines.xac_nhan_dieu_kien_dien_tich_nha_o_dang_ky_thuong_tru_quang_tri.attach.dinh_kem_khong_tach.prompt import (  # noqa: E501
    SYSTEM_PROMPT,
)
from app.pipelines.xac_nhan_dieu_kien_dien_tich_nha_o_dang_ky_thuong_tru_quang_tri.attach.dinh_kem_tach import (
    planner as tach,
)
from app.pipelines.xac_nhan_dieu_kien_dien_tich_nha_o_dang_ky_thuong_tru_quang_tri.attach.dinh_kem_tach.prompt import (
    SYSTEM_PROMPT as TACH_PROMPT,
)
from app.pipelines.xac_nhan_dieu_kien_dien_tich_nha_o_dang_ky_thuong_tru_quang_tri.process import mapper
from app.pipelines.xac_nhan_dieu_kien_dien_tich_nha_o_dang_ky_thuong_tru_quang_tri.process.schema import (
    ALLOWED,
    UI_COMP_BY_NAME,
)
from app.procedures.ke_khai_links import KE_KHAI_LINKS, procedure_province_slugs
from app.procedures.registry import PROCEDURES, get_attach_pipeline, get_pipeline, get_procedure

_KEY = "xac-nhan-dieu-kien-dien-tich-nha-o-dang-ky-thuong-tru-quang-tri"
_PAGE = "Nội dung trang đủ dài để không bị coi là trang trắng của bản scan hồ sơ xác nhận chỗ ở hợp pháp. " * 2
_PORTAL_ROW = ("Tờ khai xác nhận tình trạng chỗ ở hợp pháp, diện tích nhà ở tối thiểu để đăng ký thường trú, đăng ký "
               "tạm trú (Mẫu số 02 ban hành kèm theo Nghị định số 154/2024/NĐ-CP).")


def _files(names: list[str]) -> list[dict]:
    return [{"name": name, "type": "application/pdf"} for name in names]


def _place(item: dict) -> int | str:
    return item.get("componentIndex") or item["componentName"]


# --------------------------------------------------------------------------------------
# ĐÍNH KÈM — KHÔNG TÁCH
# --------------------------------------------------------------------------------------
def test_sample_three_files_follow_attachment_mapping():
    """Ảnh ánh xạ + file mapping: Tờ khai → dòng 1; Giấy chứng nhận và đơn xác nhận có nhà ở cũ → '+ Thêm giấy tờ'."""
    attachments, warnings, _ = planner.build_plan_items(
        _files(["to-khai.pdf", "don-cu.pdf", "gcn.pdf"]), None,
        {0: ["to_khai"], 1: ["giay_to_cho_o"], 2: ["gcn"]})
    assert [(item["fileIndex"], _place(item), item["target"]) for item in attachments] == [
        (0, 1, "attp-row"),
        (1, "Giấy tờ chứng minh chỗ ở hợp pháp", "add-document-dialog"),
        (2, "Giấy chứng nhận quyền sử dụng đất", "add-document-dialog")]
    assert "loaiBan" not in attachments[0] and "untickUnplannedRows" not in attachments[0]
    assert attachments[2]["loaiBan"] == "Bản sao" and attachments[1]["loaiBan"] == "Bản chính"
    assert {item["fallbackComponentName"] for item in attachments[1:]} == {planner.ROW_NAME}
    assert warnings == []


def test_bundle_and_unknown_and_missing_to_khai():
    attachments, warnings, _ = planner.build_plan_items(_files(["gop.pdf", "la.pdf"]), None,
                                                        {0: ["gcn", "identity"], 1: ["other"]})
    assert [(item["fileIndex"], _place(item)) for item in attachments] == [
        (1, 1), (0, "Giấy chứng nhận quyền sử dụng đất"), (0, "Căn cước công dân")]
    assert attachments[0]["documentName"] == "la.pdf"
    assert any("gộp nhiều giấy" in w for w in warnings) and any("Mẫu số 02" in w for w in warnings)


def test_row_name_matches_portal_row():
    assert fold(planner.ROW_NAME) in fold(_PORTAL_ROW)


def test_prompts_list_every_type_and_old_confirmation_is_not_to_khai():
    for doc_type in list(planner._ROUTES) + ["other"]:
        assert doc_type in SYSTEM_PROMPT and doc_type in TACH_PROMPT
    assert "ĐƠN XIN XÁC NHẬN CÓ NHÀ Ở" in SYSTEM_PROMPT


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


def test_split_bundle_each_document_to_its_place():
    pages = [_PAGE] * 6
    pages[4] = ""
    documents = {0: [(0, "to_khai", "Tờ khai xác nhận tình trạng chỗ ở hợp pháp"),
                     (2, "giay_to_cho_o", "Đơn xin xác nhận có nhà ở"),
                     (3, "gcn", "Giấy chứng nhận quyền sử dụng đất")]}
    attachments, warnings, _ = tach.build_plan_items(_files(["ho-so.pdf"]), {0: pages}, documents)
    assert [(_place(item), item["sourceSegments"][0]["pageIndexes"]) for item in attachments] == [
        (1, [0, 1]), ("Giấy tờ chứng minh chỗ ở hợp pháp", [2]), ("Giấy chứng nhận quyền sử dụng đất", [3, 5])]
    assert warnings == []


def test_split_plan_cuts_real_pdf_pages(monkeypatch):
    from app.services import ocr

    text = "\n".join(f"───── Trang {n}/3 ─────\n{_PAGE}" for n in range(1, 4))

    async def fake_ocr(files):
        return [{"name": item["name"], "type": item["type"], "text": text} for item in files]

    async def fake_chat(messages, **kwargs):
        return ('{"tep":[{"fileIndex":0,"giayTo":[{"trangDau":1,"docType":"to_khai","ten":"Tờ khai"},'
                '{"trangDau":3,"docType":"gcn","ten":"Giấy chứng nhận"}]}]}')

    monkeypatch.setattr(ocr, "ocr_per_file", fake_ocr)
    monkeypatch.setattr(tach.client, "chat", fake_chat)
    files = [SimpleNamespace(name="ho-so.pdf", type="application/pdf", dataUrl=_pdf_data_url(3))]

    result = asyncio.run(attach.plan(files, {"splitDocuments": True}))

    assert [(_place(item), item["sourceSegments"]) for item in result["attachments"]] == [
        (1, [{"fileIndex": 0, "pageIndexes": [0, 1]}]),
        ("Giấy chứng nhận quyền sử dụng đất", [{"fileIndex": 0, "pageIndexes": [2]}])]


def test_split_falls_back_to_no_split_mode(monkeypatch):
    from app.services import ocr

    async def fake_ocr(files):
        return [{"name": item["name"], "type": item["type"], "text": "ocr"} for item in files]

    async def broken_segment(units):
        raise ValueError("JSON hỏng")

    async def fake_chat(messages, **kwargs):
        return '{"documents":[{"index":0,"docTypes":["to_khai"]}]}'

    monkeypatch.setattr(ocr, "ocr_per_file", fake_ocr)
    monkeypatch.setattr(planner, "_ocr_for_classify", fake_ocr)
    monkeypatch.setattr(tach, "_segment", broken_segment)
    monkeypatch.setattr(planner.client, "chat", fake_chat)
    files = [SimpleNamespace(name="ho-so.pdf", type="application/pdf", dataUrl="x")]

    result = asyncio.run(attach.plan(files, {"splitDocuments": True}))

    assert [(item["componentIndex"], "sourceSegments" in item) for item in result["attachments"]] == [(1, False)]
    assert result["errors"][0].startswith("Tách giấy tờ: JSON hỏng")


# --------------------------------------------------------------------------------------
# ĐIỀN
# --------------------------------------------------------------------------------------
_FACTS = dict(
    ChuHoSo_HoTen="Trần Văn An",
    ChuHoSo_NgaySinh="02/03/1980",
    ChuHoSo_SoDinhDanh="045.080.000.001",
    ChuHoSo_NgayCap="10/05/2021",
    ChuHoSo_NoiCap="CỤC TRƯỞNG CỤC CẢNH SÁT QUẢN LÝ HÀNH CHÍNH VỀ TRẬT TỰ XÃ HỘI",
    ChuHoSo_NoiCuTru={"tinh": "Quảng Trị", "xa": "Phường Đông Hà", "chiTietDuoiXa": "Khu phố 5"},
    ChoO_DiaChi="12 Lê Lợi, phường Đồng Hới, tỉnh Quảng Trị",
    ThuaDat_SoThua="12",
    ThuaDat_SoTo="5",
    DienTich_ThuaDat="100,5 m2",
    DienTich_XayDung="80",
    DienTich_San="160 m2",
)


def _facts(**values) -> list[dict]:
    return [{"name": name, "value": value} for name, value in values.items()]


def _values(fields: list[dict]) -> dict:
    return {item["name"]: item["value"] for item in fields if not item.get("clear")}


def test_self_submit_and_noi_dung_like_mapping():
    fields, warnings = mapper.enrich(_facts(**_FACTS))
    values = _values(fields)
    assert values["data[fullname]"] == values["data[ownerFullname]"] == "Trần Văn An"
    assert values["data[identityNumber]"] == values["data[ownerIdentityNumber]"] == "045080000001"
    assert values["data[identityAgency]"] == "Cục Cảnh sát quản lý hành chính về trật tự xã hội"
    assert values["data[gender]"] == "Nam" and values["data[address]"] == "Khu phố 5"
    assert values["data[isOwnerDossier]"] is True and values["data[isCheckPostOfficerQBH]"] is True
    assert values["data[noidungyeucaugiaiquyet]"] == (
        "Đề nghị xác nhận tình trạng chỗ ở hợp pháp, diện tích nhà ở tối thiểu để đăng ký thường trú, đăng ký tạm trú "
        "tại chỗ ở hợp pháp số 12 Lê Lợi, phường Đồng Hới, tỉnh Quảng Trị (thửa đất số 12, tờ bản đồ số 5; diện tích "
        "thửa đất 100,5 m², diện tích xây dựng 80 m², diện tích sàn 160 m²) – Người đề nghị: Trần Văn An, số định danh "
        "cá nhân 045080000001")
    # Giấy tờ không ghi số điện thoại → xoá ô cổng đổ sẵn, tô đỏ ô bắt buộc.
    cleared = {item["name"]: item for item in fields if item.get("clear")}
    assert cleared["data[phoneNumber]"].get("markEmpty") is True
    assert warnings == []


def test_short_noi_dung_and_missing_owner_warning():
    fields, warnings = mapper.enrich(_facts(ChoO_DiaChi="Thôn 1, xã Cam Lộ, tỉnh Quảng Trị"))
    assert _values(fields)["data[noidungyeucaugiaiquyet]"] == (
        "Đề nghị xác nhận tình trạng chỗ ở hợp pháp, diện tích nhà ở tối thiểu để đăng ký thường trú, đăng ký tạm trú "
        "tại chỗ ở hợp pháp Thôn 1, xã Cam Lộ, tỉnh Quảng Trị")
    assert warnings and "Tờ khai" in warnings[0]


def test_schema_fields():
    assert {"ChoO_DiaChi", "DienTich_San", "ThuaDat_SoThua", "NguoiNop_HoTen"} <= ALLOWED
    assert "data[test1]" not in UI_COMP_BY_NAME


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


def test_detect_beats_generic_entry_on_quang_tri_portal_only():
    title = get_procedure(_KEY)["label"].removeprefix("Quảng Trị - ")
    assert _detect("https://dichvucong.quangtri.gov.vn/vi/padsvc/apply-online/abc", title) == _KEY
    assert _detect("https://dichvucong.quangngai.gov.vn/vi/padsvc/apply-online/abc", title) != _KEY


def test_registry_and_ke_khai_link():
    procedure = get_procedure(_KEY)
    assert procedure["detect"]["urlScope"] == ["quangtri.gov.vn"]
    assert procedure["supportsSplitDocuments"] is True and procedure["hasAttachmentStep"] is True
    assert procedure_province_slugs(procedure) == ["quangtri"]
    assert get_pipeline(_KEY).__module__.startswith(
        "app.pipelines.xac_nhan_dieu_kien_dien_tich_nha_o_dang_ky_thuong_tru_quang_tri.process")
    assert get_attach_pipeline(_KEY).__module__.startswith(
        "app.pipelines.xac_nhan_dieu_kien_dien_tich_nha_o_dang_ky_thuong_tru_quang_tri.attach")
    links = [link for link in KE_KHAI_LINKS if link["key"] == _KEY]
    assert len(links) == 1 and links[0]["code"] == "1.013314" and links[0]["label"] == procedure["label"]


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
    assert procedure["keKhaiUrl"] == link["url"] and handfree.procedure_code(procedure) == "1.013314"
    assert procedure["bxdFlow"]["capability"] == "supportsBxdFlowQuangTri"
    assert procedure["agencyProvince"] == "Quảng Trị" and "agencyProvinceOnly" not in procedure
    assert field_review_registry.get(_KEY)["required"] == ()
    assert handfree.is_allowed_in_province(procedure, "quangtri")
    assert not handfree.is_allowed_in_province(procedure, "khanhhoa")
    assert handfree.get_pipeline(_KEY) is get_pipeline(_KEY)
    assert handfree.get_attach_pipeline(_KEY) is get_attach_pipeline(_KEY)
    assert PROCEDURE_HMONG[_KEY] and PROCEDURE_HINTS[_KEY]
