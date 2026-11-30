import asyncio
import base64
from types import SimpleNamespace

import fitz

from app.pipelines._shared import fold
from app.pipelines._shared import khanh_hoa_tach_giay_to
from app.pipelines.dang_ky_bien_dong_doi_ten_nguoi_su_dung_dat_quang_tri import attach
from app.pipelines.dang_ky_bien_dong_doi_ten_nguoi_su_dung_dat_quang_tri.attach import planner as dispatcher
from app.pipelines.dang_ky_bien_dong_doi_ten_nguoi_su_dung_dat_quang_tri.attach.dinh_kem_khong_tach import planner
from app.pipelines.dang_ky_bien_dong_doi_ten_nguoi_su_dung_dat_quang_tri.process import mapper
from app.pipelines.dang_ky_bien_dong_doi_ten_nguoi_su_dung_dat_quang_tri.process.schema import (
    ALLOWED,
    COMPACT_COMP_BY_NAME,
)
from app.procedures.ke_khai_links import KE_KHAI_LINKS, procedure_province_slugs
from app.procedures.registry import PROCEDURES, get_attach_pipeline, get_pipeline, get_procedure

_KEY = "dang-ky-bien-dong-doi-ten-nguoi-su-dung-dat-quang-tri"
_MODULE = "app.pipelines.dang_ky_bien_dong_doi_ten_nguoi_su_dung_dat_quang_tri"

# Cột "Tên giấy tờ" của 8 dòng trên cổng Quảng Trị (file mapping, Bước 2). Dòng 4 lặp dòng 3 (không có dấu chấm cuối).
_ROWS = [
    "Bản sao hoặc bản chính giấy tờ chứng minh về việc đổi tên, thay đổi thông tin của người sử dụng đất, chủ sở hữu tài "
    "sản gắn liền với đất đối với trường hợp không khai thác, sử dụng thông tin trong Cơ sở dữ liệu quốc gia về dân cư",
    "Văn bản của cơ quan có thẩm quyền cho phép hoặc công nhận việc đổi tên hoặc thay đổi thông tin theo quy định của "
    "pháp luật đối với tổ chức, người gốc Việt Nam định cư ở nước ngoài, cộng đồng dân cư",
    "Văn bản về việc đại diện theo quy định của pháp luật về dân sự đối với trường hợp thực hiện thủ tục đăng ký đất đai, "
    "tài sản gắn liền với đất thông qua người đại diện.",
    "Văn bản về việc đại diện theo quy định của pháp luật về dân sự đối với trường hợp thực hiện thủ tục đăng ký đất đai, "
    "tài sản gắn liền với đất thông qua người đại diện",
    "Đơn đăng ký biến động đất đai, tài sản gắn liền với đất theo Mẫu số 18",
    "1. Bản gốc Giấy chứng nhận đã cấp.",
    "Mảnh trích đo bản đồ địa chính thửa đất đối với trường hợp người sử dụng đất có nhu cầu đo đạc để xác định lại kích "
    "thước các cạnh, diện tích của thửa đất.",
    "Văn bản về việc thay đổi quyền của người có quyền lợi liên quan theo quy định của pháp luật dân sự",
]


def _fe_matches(row_text: str, name: str) -> bool:
    row, want = fold(row_text), fold(name)
    return row == want or want in row or row in want


def _fe_row(component_index: int, name: str) -> int:
    """Mô phỏng findAttachmentRowByComponent: thử rows[componentIndex - 1] trước, không khớp thì dòng khớp tên đầu tiên."""
    if _fe_matches(_ROWS[component_index - 1], name):
        return component_index
    return next(i for i, row in enumerate(_ROWS, start=1) if _fe_matches(row, name))


def _files(names: list[str]) -> list[dict]:
    return [{"name": name, "type": "application/pdf"} for name in names]


# --------------------------------------------------------------------------------------
# ĐÍNH KÈM — KHÔNG TÁCH
# --------------------------------------------------------------------------------------
def test_sample_bundle_goes_to_rows_1_and_5_and_warns_missing_gcn():
    """Hồ sơ mẫu: một PDF 5 trang (Đơn Mẫu 18 + CCCD + đơn xin xác nhận số định danh + CCCD thành viên hộ) → nguyên file
    vào dòng 1 và dòng 5, "1 Bản chính", giữ tên gốc; chưa có Giấy chứng nhận (dòng 6)."""
    attachments, warnings, _ = planner.build_plan_items(_files(["ho-so.pdf"]), None,
                                                        {0: ["don", "identity", "proof"]})
    assert [(a["fileIndex"], a["componentIndex"], a["loaiBan"], a["documentName"]) for a in attachments] == [
        (0, 1, "Bản chính", "ho-so.pdf"), (0, 5, "Bản chính", "ho-so.pdf")]
    assert all(a["target"] == "attp-row" and a["untickUnplannedRows"] is True for a in attachments)
    assert any("gộp nhiều giấy tờ" in w and "dòng 1, dòng 5" in w for w in warnings)
    assert any("Giấy chứng nhận đã cấp (dòng 6)" in w for w in warnings)
    assert not any("dòng 1)" in w for w in warnings)


def test_each_document_type_goes_to_its_row():
    types = {0: ["don"], 1: ["proof"], 2: ["identity"], 3: ["gcn"], 4: ["authorization"], 5: ["agency_approval"],
             6: ["survey"], 7: ["related_rights"]}
    attachments, warnings, _ = planner.build_plan_items(_files([f"f{i}.pdf" for i in range(8)]), None, types)
    assert [(a["fileIndex"], a["componentIndex"]) for a in attachments] == [
        (1, 1), (2, 1), (5, 2), (4, 3), (0, 5), (3, 6), (6, 7), (7, 8)]
    assert attachments[4]["documentName"] == "Đơn đăng ký biến động đất đai, tài sản gắn liền với đất (Mẫu số 18)"
    assert warnings == []


def test_unknown_document_goes_to_row_1_with_warning():
    attachments, warnings, _ = planner.build_plan_items(_files(["la.pdf"]), None, {0: ["other"]})
    assert [(a["componentIndex"], a["documentName"]) for a in attachments] == [(1, "la.pdf")]
    assert any("la.pdf" in w and "dòng 1" in w for w in warnings)


def test_component_names_resolve_to_their_own_row_on_fe():
    for stt, name in planner._ROWS.items():
        assert _fe_row(stt, name) == stt
    assert 4 not in planner._ROWS  # dòng lặp của cổng không nhận tệp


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

    text = "\n".join(f"───── Trang {n}/5 ─────\nnội dung trang {n}" for n in range(1, 6))

    async def fake_ocr(files):
        return [{"name": item["name"], "type": item["type"], "text": text} for item in files]

    async def fake_classify_ocr(files):
        return [{"name": item["name"], "text": "ocr"} for item in files]

    async def fake_classify(documents):
        # Giấy cắt: 0 = Đơn, 1 = CCCD chủ hồ sơ, 2 = đơn xin xác nhận, 3 + 4 = CCCD thành viên hộ; tệp gốc gộp cả.
        if len(documents) == 1:
            return {0: ["don", "identity", "proof"]}
        types = {0: ["don"], 1: ["identity"], 2: ["proof"], 3: ["identity"], 4: ["identity"]}
        return {item["index"]: types[item["index"]] for item in documents}

    monkeypatch.setattr(ocr, "ocr_per_file", fake_ocr)
    monkeypatch.setattr(khanh_hoa_tach_giay_to, "_segment", segment)
    monkeypatch.setattr(planner, "_ocr_for_classify", fake_classify_ocr)
    monkeypatch.setattr(planner, "_classify_with_llm", fake_classify)
    return [SimpleNamespace(name="ho-so.pdf", type="application/pdf", dataUrl=_pdf_data_url(5), role="ho_so")]


def test_split_bundle_to_rows_without_missing_pages(monkeypatch):
    async def fake_segment(pages_by_file):
        return {0: [(0, "Đơn đăng ký biến động"), (1, "Căn cước"), (2, "Đơn xin xác nhận"), (3, "Căn cước"),
                    (4, "Căn cước")]}

    files = _patch_split(monkeypatch, fake_segment)
    result = asyncio.run(attach.plan(files, {"splitDocuments": True}))

    rows = [(a["componentIndex"], a["sourceSegments"][0]["pageIndexes"]) for a in result["attachments"]]
    assert rows == [(1, [1]), (1, [2]), (1, [3]), (1, [4]), (5, [0])]
    pages = sorted(p for a in result["attachments"] for seg in a["sourceSegments"] for p in seg["pageIndexes"])
    assert pages == [0, 1, 2, 3, 4]


def test_split_failure_falls_back_to_whole_file(monkeypatch):
    async def broken_segment(pages_by_file):
        raise RuntimeError("LLM hỏng")

    files = _patch_split(monkeypatch, broken_segment)
    result = asyncio.run(attach.plan(files, {"splitDocuments": True}))

    assert [a["componentIndex"] for a in result["attachments"]] == [1, 5]
    assert all("sourceSegments" not in a for a in result["attachments"])
    assert any("Tách giấy tờ" in e for e in result["errors"])


# --------------------------------------------------------------------------------------
# ĐIỀN
# --------------------------------------------------------------------------------------
_HOME = {"tinh": "Quảng Trị", "xa": "Xã Cam Lộ", "chiTietDuoiXa": "thôn Đông"}
_FACTS = dict(
    ChuHoSo_HoTen="LÊ VĂN AN", ChuHoSo_SoDinhDanh="045072012345", ChuHoSo_NgaySinh="10/07/1972",
    ChuHoSo_NgayCap="14/05/2023", ChuHoSo_NoiCap="Cục Cảnh sát quản lý hành chính về trật tự xã hội",
    ChuHoSo_NoiCuTru=_HOME, ChuHoSo_DienThoai="0912 345 678",
    VoChong_HoTen="TRẦN THỊ BÌNH", VoChong_SoDinhDanh="045176012345",
    Don_NguoiSuDungDat="Hộ ông LÊ VĂN AN, năm sinh 1972",
    Don_NoiDungDeNghi='Chỉnh lý thông tin "CCCD số: 045071001234" thành "CCCD số: 045072012345" ..........',
)


def _facts(**values) -> list[dict]:
    return [{"name": name, "value": value} for name, value in values.items()]


def _values(fields: list[dict]) -> dict:
    return {item["name"]: item["value"] for item in fields if not item.get("clear")}


def test_self_submit_fills_like_mapping():
    fields, warnings = mapper.enrich(_facts(**_FACTS))
    values = _values(fields)
    assert values["data[fullname]"] == values["data[ownerFullname]"] == "LÊ VĂN AN"
    assert values["data[identityNumber]"] == values["data[ownerIdentityNumber]"] == "045072012345"
    assert values["data[identityDate]"] == values["data[ownerIdentityDate]"] == "14/05/2023"
    assert values["data[birthday]"] == values["data[ownerBirthday]"] == "10/07/1972"
    assert values["data[gender]"] == values["data[ownerGender]"] == "Nam"  # chữ số thứ 4 = 0
    assert values["data[phoneNumber]"] == "0912345678"
    assert values["data[isOwnerDossier]"] is True and values["data[isCheckPostOfficerQBH]"] is True
    # Chi tiết địa chỉ viết hoa chữ đầu như mẫu ("Thôn …").
    assert values["data[address]"] == values["data[ownerAddress]"] == "Thôn Đông"
    assert values["data[district1]"] == "Xã Cam Lộ"
    assert values["data[noidungyeucaugiaiquyet]"] == (
        'Chỉnh lý thông tin "CCCD số: 045071001234" thành "CCCD số: 045072012345"')
    assert (values["data[test1]"], values["data[test2]"]) == ("045176012345", "TRẦN THỊ BÌNH")
    # Đơn chỉ ghi "Hộ ông …" → vợ/chồng suy từ CCCD, phải cảnh báo xác nhận; chưa có GCN → cảnh báo thửa đất.
    assert any("không ghi vợ/chồng" in w and "TRẦN THỊ BÌNH" in w for w in warnings)
    assert any("số tờ, số thửa" in w for w in warnings)
    assert not any("điện thoại" in w for w in warnings)


def test_spouse_named_on_don_and_parcel_from_gcn_no_warnings():
    facts = dict(_FACTS, Don_NguoiSuDungDat="Ông Lê Văn An và bà Trần Thị Bình", ThuaDat_SoTo="24", ThuaDat_SoThua="112",
                 ThuaDat_DiaChi={"tinh": "Quảng Trị", "xa": "Xã Cam Lộ", "chiTietDuoiXa": "Thôn Tây"})
    fields, warnings = mapper.enrich(_facts(**facts))
    values = _values(fields)
    assert (values["data[test4]"], values["data[test5]"]) == ("24", "112")
    assert "Thôn Tây" in values["data[diaChiThuaDat]"]
    assert warnings == []


def test_missing_phone_and_noi_dung_warn_and_blank_required():
    facts = {key: _FACTS[key] for key in ("ChuHoSo_HoTen", "ChuHoSo_SoDinhDanh", "ChuHoSo_NoiCuTru")}
    fields, warnings = mapper.enrich(_facts(**facts))
    assert "data[phoneNumber]" in {item["name"] for item in fields if item.get("markEmpty")}
    assert "data[noidungyeucaugiaiquyet]" not in _values(fields)
    assert any("số điện thoại" in w for w in warnings)
    assert any("Nội dung biến động" in w for w in warnings)
    assert not any("vợ/chồng" in w for w in warnings)


def test_authorized_person_submits():
    fields, _ = mapper.enrich(_facts(**_FACTS, NguoiNop_HoTen="Phạm Văn Cường", NguoiNop_SoDinhDanh="045095012345",
                                     NguoiNop_DienThoai="0987654321"))
    values = _values(fields)
    assert values["data[fullname]"] == "Phạm Văn Cường" and values["data[phoneNumber]"] == "0987654321"
    assert values["data[ownerFullname]"] == "LÊ VĂN AN"
    assert values["data[isOwnerDossier]"] is False and values["data[isCheckPostOfficerQBH]"] is True


def test_schema_fields():
    assert {"Don_NguoiSuDungDat", "Don_NoiDungDeNghi", "VoChong_HoTen", "VoChong_SoDinhDanh", "ThuaDat_SoTo",
            "ThuaDat_SoThua", "ThuaDat_DiaChi", "ChuHoSo_NoiCap"} <= ALLOWED
    assert COMPACT_COMP_BY_NAME["ThuaDat_DiaChi"] == "x-select-area"
    assert COMPACT_COMP_BY_NAME["ChuHoSo_NgayCap"] == "x-date"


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


def test_registry_and_ke_khai_link_province_only():
    procedure = get_procedure(_KEY)
    assert procedure["supportsSplitDocuments"] is True and procedure_province_slugs(procedure) == ["quangtri"]
    assert get_pipeline(_KEY).__module__.startswith(_MODULE + ".process")
    assert get_attach_pipeline(_KEY).__module__.startswith(_MODULE + ".attach")
    link = next(link for link in KE_KHAI_LINKS if link["key"] == _KEY)
    assert link["code"] == "1.013833" and link["label"] == procedure["label"]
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
    assert procedure["keKhaiUrl"] == link["url"] and handfree.procedure_code(procedure) == "1.013833"
    assert procedure["agencyProvinceOnly"] is True and procedure["agencyProvince"] == "Quảng Trị"
    assert procedure["bxdFlow"]["capability"] == "supportsBxdFlowQuangTri"
    assert procedure["supportsSplitDocuments"] is True
    assert field_review_registry.get(_KEY)["required"] == ()
    assert handfree.is_allowed_in_province(procedure, "quangtri")
    assert not handfree.is_allowed_in_province(procedure, "laocai")
    assert handfree.get_pipeline(_KEY) is get_pipeline(_KEY)
    assert PROCEDURE_HMONG[_KEY] and PROCEDURE_HINTS[_KEY]
