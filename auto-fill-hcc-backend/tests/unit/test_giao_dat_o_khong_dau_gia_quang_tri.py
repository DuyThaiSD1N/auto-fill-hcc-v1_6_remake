import asyncio
import base64
from types import SimpleNamespace

import fitz

from app.pipelines._shared import fold
from app.pipelines._shared import khanh_hoa_tach_giay_to
from app.pipelines.giao_dat_o_khong_dau_gia_quang_tri import attach
from app.pipelines.giao_dat_o_khong_dau_gia_quang_tri.attach import planner as dispatcher
from app.pipelines.giao_dat_o_khong_dau_gia_quang_tri.attach.dinh_kem_khong_tach import planner
from app.pipelines.giao_dat_o_khong_dau_gia_quang_tri.process import mapper
from app.pipelines.giao_dat_o_khong_dau_gia_quang_tri.process.schema import ALLOWED, COMPACT_COMP_BY_NAME
from app.procedures.ke_khai_links import KE_KHAI_LINKS, procedure_province_slugs
from app.procedures.registry import PROCEDURES, get_attach_pipeline, get_pipeline, get_procedure

_KEY = "giao-dat-o-khong-dau-gia-quang-tri"

# Cột "Tên giấy tờ" của dòng thành phần hồ sơ duy nhất trên cổng (ảnh ánh xạ).
_ROWS = ["Đơn theo Mẫu số 01"]

# Bốn tệp mẫu người dùng gửi (03/12/2026); tệp "chỉnh lý bản vẽ" gộp trang chỉnh lý + trang bản vẽ cắm mốc.
_MAU = ["đơn đn giao đất mau 3962.pdf", "quyết định mau 3962.pdf", "trích lục mau 3962.pdf",
        "chính lý bản vẽ mau 3962.pdf"]
_MAU_LOAI = {0: ["don_de_nghi"], 1: ["quyet_dinh"], 2: ["trich_luc"], 3: ["chinh_ly", "ban_ve_cam_moc"]}


def _fe_matches(row_text: str, name: str) -> bool:
    row, want = fold(row_text), fold(name)
    return row == want or want in row or row in want


def _files(names: list[str]) -> list[dict]:
    return [{"name": name, "type": "application/pdf"} for name in names]


# --------------------------------------------------------------------------------------
# ĐÍNH KÈM — KHÔNG TÁCH
# --------------------------------------------------------------------------------------
def test_sample_files_follow_attachment_mapping():
    """Ảnh ánh xạ: Đơn → dòng 1 "Đơn theo Mẫu số 01" (1 Bản chính); quyết định, trích lục, chỉnh lý, bản vẽ cắm mốc qua
    "+ Thêm giấy tờ" (sheet mapping dòng 40)."""
    attachments, warnings, _ = planner.build_plan_items(_files(_MAU), None, _MAU_LOAI)
    rows = [item for item in attachments if item["target"] == "attp-row"]
    assert [(item["fileIndex"], item["componentIndex"], item["componentName"], item["loaiBan"]) for item in rows] == [
        (0, 1, "Đơn theo Mẫu số 01", "Bản chính")]
    assert rows[0]["documentName"] == "Đơn đề nghị giao đất" and rows[0]["untickUnplannedRows"] is True
    added = [item for item in attachments if item["target"] == "add-document-dialog"]
    assert [(item["fileIndex"], item["componentName"], item["loaiBan"]) for item in added] == [
        (1, "Quyết định phê duyệt phương án bồi thường, hỗ trợ, tái định cư / giao đất", "Bản sao"),
        (2, "Trích lục bản đồ địa chính", "Bản chính"),
        (3, "Chỉnh lý bản đồ địa chính", "Bản chính"),
        (3, "Bản vẽ hoàn công cắm mốc phân lô", "Bản chính")]
    assert all(item["needsAddComponent"] and item["fallbackComponentName"] == "Đơn theo Mẫu số 01" for item in added)
    # Tệp gộp chỉnh lý + cắm mốc giữ tên gốc ở cả hai chỗ, nhắc bật tách.
    assert {item["documentName"] for item in added if item["fileIndex"] == 3} == {_MAU[3]}
    assert len(warnings) == 1 and _MAU[3] in warnings[0] and "Có tách hồ sơ" in warnings[0]


def test_identity_authorization_and_beneficiary_papers_go_through_add_document():
    attachments, warnings, _ = planner.build_plan_items(_files(["don.pdf", "cccd.pdf", "uq.pdf", "cong-tac.pdf"]), None,
                                                        {0: ["don_de_nghi"], 1: ["identity"], 2: ["authorization"],
                                                         3: ["doi_tuong"]})
    added = [item for item in attachments if item["target"] == "add-document-dialog"]
    assert [(item["componentName"], item["loaiBan"]) for item in added] == [
        ("Căn cước công dân", "Bản sao"), ("Văn bản ủy quyền", "Bản chính"),
        ("Giấy tờ chứng minh đối tượng được giao đất ở", "Bản sao")]
    assert warnings == []


def test_unknown_and_missing_application_warn():
    attachments, warnings, _ = planner.build_plan_items(_files(["la.pdf", "qd.pdf"]), None,
                                                        {0: ["other"], 1: ["quyet_dinh"]})
    assert [(item.get("componentIndex"), item["documentName"]) for item in attachments][0] == (1, "la")
    assert "la.pdf" in warnings[0]
    assert any("Đơn đề nghị giao đất" in text and "dòng 1" in text for text in warnings)


def test_component_name_resolves_to_portal_row():
    for stt, name in planner._ROWS.items():
        assert [index for index, row in enumerate(_ROWS, start=1) if _fe_matches(row, name)] == [stt]


def test_llm_doc_types_are_normalized():
    assert planner.doc_types(["Quyet_Dinh", "TRICH_LUC", "la", "quyet_dinh"]) == ["quyet_dinh", "trich_luc", "other"]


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


def test_split_each_document_to_its_place_without_missing_pages(monkeypatch):
    """Tách file gộp 5 trang: Đơn tr.1 → dòng 1; quyết định tr.2–3, chỉnh lý tr.4, bản vẽ cắm mốc tr.5 → mỗi giấy một
    dòng "Thêm giấy tờ"; đủ 5 trang, mỗi trang đúng một chỗ."""
    from app.services import ocr

    text = "\n".join(f"───── Trang {n}/5 ─────\nnội dung trang {n}" for n in range(1, 6))

    async def fake_ocr(files):
        return [{"name": item["name"], "type": item["type"], "text": text} for item in files]

    async def fake_segment(pages_by_file):
        return {0: [(0, "Đơn đề nghị giao đất"), (1, "Quyết định"), (3, "Chỉnh lý bản đồ địa chính"),
                    (4, "Bản vẽ hoàn công cắm mốc phân lô")]}

    async def fake_classify_ocr(files):
        return [{"name": item["name"], "text": "ocr"} for item in files]

    async def fake_classify(documents, titles=None):
        types = {0: ["don_de_nghi"], 1: ["quyet_dinh"], 2: ["chinh_ly"], 3: ["ban_ve_cam_moc"]}
        return {item["index"]: types[item["index"]] for item in documents}

    monkeypatch.setattr(ocr, "ocr_per_file", fake_ocr)
    monkeypatch.setattr(khanh_hoa_tach_giay_to, "_segment", fake_segment)
    monkeypatch.setattr(planner, "_ocr_for_classify", fake_classify_ocr)
    monkeypatch.setattr(planner, "_classify_with_llm", fake_classify)
    files = [SimpleNamespace(name="ho-so.pdf", type="application/pdf", dataUrl=_pdf_data_url(5), role="ho_so")]

    result = asyncio.run(attach.plan(files, {"splitDocuments": True}))

    places = [(item.get("componentIndex") or item["componentName"], item["sourceSegments"])
              for item in result["attachments"]]
    assert places == [
        (1, [{"fileIndex": 0, "pageIndexes": [0]}]),
        ("Quyết định phê duyệt phương án bồi thường, hỗ trợ, tái định cư / giao đất",
         [{"fileIndex": 0, "pageIndexes": [1, 2]}]),
        ("Chỉnh lý bản đồ địa chính", [{"fileIndex": 0, "pageIndexes": [3]}]),
        ("Bản vẽ hoàn công cắm mốc phân lô", [{"fileIndex": 0, "pageIndexes": [4]}]),
    ]


def test_split_failure_falls_back_to_whole_file(monkeypatch):
    from app.services import ocr

    async def fake_ocr(files):
        return [{"name": item["name"], "type": item["type"], "text": "ocr"} for item in files]

    async def broken_segment(pages_by_file):
        raise ValueError("JSON hỏng")

    async def fake_classify(documents, titles=None):
        return {0: ["don_de_nghi", "trich_luc"]}

    monkeypatch.setattr(ocr, "ocr_per_file", fake_ocr)
    monkeypatch.setattr(khanh_hoa_tach_giay_to, "_segment", broken_segment)
    monkeypatch.setattr(planner, "_ocr_for_classify", fake_ocr)
    monkeypatch.setattr(planner, "_classify_with_llm", fake_classify)
    files = [SimpleNamespace(name="ho-so.pdf", type="application/pdf", dataUrl=_pdf_data_url(2), role="ho_so")]

    result = asyncio.run(attach.plan(files, {"splitDocuments": True}))

    assert [(item.get("componentIndex") or item["componentName"], "sourceSegments" in item)
            for item in result["attachments"]] == [(1, False), ("Trích lục bản đồ địa chính", False)]
    assert result["errors"][0].startswith("Tách giấy tờ: JSON hỏng")


# --------------------------------------------------------------------------------------
# ĐIỀN
# --------------------------------------------------------------------------------------
_NOI_O = {"tinh": "Quảng Trị", "xa": "Phường Đông Hà", "chiTietDuoiXa": "Tổ dân phố Đông Hà"}
_THUA = {"tinh": "Quảng Trị", "xa": "Phường Đông Hà", "chiTietDuoiXa": ""}
# Facts như hồ sơ mẫu (sheet "Dữ liệu hồ sơ"): Đơn viết tay IN HOA, cấp ngày "25/6/21", nơi cấp viết tắt.
_FACTS = dict(
    ChuHoSo_HoTen="NGUYỄN THỊ MINH THU",
    ChuHoSo_NgaySinh="15/06/1996",
    ChuHoSo_SoDinhDanh="045196000789",
    ChuHoSo_NgayCap="25/6/21",
    ChuHoSo_NoiCap="Cục Cảnh Sát..",
    ChuHoSo_NoiCuTru=_NOI_O,
    ChuHoSo_DienThoai="0905000123",
    GiaoDat_TaiDinhCu="Có",
    ThuaDat_SoThua="315",
    ThuaDat_SoTo="47",
    ThuaDat_DiaChi=_THUA,
    ThuaDat_KhuDat="thuộc khu CSHT Khu dân cư số 5",
    ThuaDat_DienTich="180,5",
    ThuaDat_LoaiDat="Đất ở tại đô thị (ODT)",
    ThuaDat_ThoiHan="Lâu dài",
    QuyetDinh_So="Số 1250 /QĐ-UBND",
    QuyetDinh_Ngay="10/10/2026",
    QuyetDinh_CoQuan="Chủ tịch UBND phường Đông Hà",
)
# Cột "Dữ liệu mẫu" dòng 27 của sheet mapping.
_TRICH_YEU = ("Đề nghị giao đất ở tái định cư có thu tiền sử dụng đất tại thửa đất số 315, tờ bản đồ số 47, phường Đông "
              "Hà, tỉnh Quảng Trị (thuộc khu CSHT Khu dân cư số 5); diện tích 180,5 m²; loại đất: Đất ở tại đô thị "
              "(ODT); thời hạn sử dụng: lâu dài – theo Quyết định số 1250/QĐ-UBND ngày 10/10/2026 của Chủ tịch UBND "
              "phường Đông Hà")


def _facts(**values) -> list[dict]:
    return [{"name": name, "value": value} for name, value in values.items()]


def _values(fields: list[dict]) -> dict:
    return {item["name"]: item["value"] for item in fields if not item.get("clear")}


def test_self_submit_fills_like_mapping_sample():
    fields, warnings = mapper.enrich(_facts(**_FACTS))
    values = _values(fields)
    assert values["data[fullname]"] == values["data[ownerFullname]"] == "Nguyễn Thị Minh Thu"
    assert values["data[identityNumber]"] == values["data[ownerIdentityNumber]"] == "045196000789"
    assert values["data[identityDate]"] == values["data[ownerIdentityDate]"] == "25/06/2021"
    assert values["data[identityAgency]"] == "Cục Cảnh sát quản lý hành chính về trật tự xã hội"
    assert values["data[birthday]"] == values["data[ownerBirthday]"] == "15/06/1996"
    assert values["data[gender]"] == values["data[ownerGender]"] == "Nữ"  # chữ số thứ 4 của số định danh = 1
    assert values["data[phoneNumber]"] == values["data[ownerPhoneNumber]"] == "0905000123"
    assert (values["data[address]"], values["data[district]"], values["data[province]"]) == (
        "Tổ dân phố Đông Hà", "Phường Đông Hà", "Tỉnh Quảng Trị")
    assert values["data[district1]"] == "Phường Đông Hà"
    assert values["data[isOwnerDossier]"] is True and values["data[isCheckPostOfficerQBH]"] is True
    assert values["data[noidungyeucaugiaiquyet]"] == _TRICH_YEU
    assert values["data[diaChiThuaDat]"] == (
        "Thửa đất số 315, tờ bản đồ số 47, phường Đông Hà, tỉnh Quảng Trị (thuộc khu CSHT Khu dân cư số 5)")
    # Thửa ĐƯỢC GIAO, không phải thửa 98 bị thu hồi.
    assert (values["data[test4]"], values["data[test5]"]) == ("47", "315")
    # Đơn mục 1.2 để trống → khối vợ/chồng trống; không có email → xoá ô cổng đổ sẵn.
    assert "data[test1]" not in values and "data[test2]" not in values
    assert {item["name"] for item in fields if item.get("clear")} == {"data[email]", "data[ownerEmail]"}
    assert warnings == []


def test_not_resettlement_and_land_code_only():
    """Hồ sơ cán bộ / giáo viên (không có phương án tái định cư), trích lục chỉ ghi mã ODT, không có quyết định."""
    facts = {**_FACTS, "ThuaDat_LoaiDat": "ODT", "ThuaDat_KhuDat": None, "QuyetDinh_So": None,
             "VoChong_HoTen": "LÊ VĂN AN", "VoChong_SoDinhDanh": "045 096 001 234"}
    facts.pop("GiaoDat_TaiDinhCu")
    values = _values(mapper.enrich(_facts(**{k: v for k, v in facts.items() if v is not None}))[0])
    assert values["data[noidungyeucaugiaiquyet]"] == (
        "Đề nghị giao đất ở có thu tiền sử dụng đất tại thửa đất số 315, tờ bản đồ số 47, phường Đông Hà, tỉnh Quảng "
        "Trị; diện tích 180,5 m²; loại đất: Đất ở tại đô thị (ODT); thời hạn sử dụng: lâu dài")
    assert (values["data[test1]"], values["data[test2]"]) == ("045096001234", "Lê Văn An")


def test_missing_parcel_falls_back_to_procedure_name():
    fields, warnings = mapper.enrich(_facts(ChuHoSo_HoTen="Nguyễn Thị Minh Thu"))
    values = _values(fields)
    assert values["data[noidungyeucaugiaiquyet]"] == mapper.NOI_DUNG_THU_TUC
    assert "data[diaChiThuaDat]" not in values and warnings == []
    assert "Thiếu tên chủ hồ sơ" in mapper.enrich(_facts(ThuaDat_SoThua="315"))[1][0]


def test_authorized_submitter_fills_part_one_without_borrowing_phone():
    facts = {**_FACTS, "NguoiNop_HoTen": "Trần Văn Bình", "NguoiNop_SoDinhDanh": "045090000111",
             "NguoiNop_NgayCap": "1/2/22"}
    fields, warnings = mapper.enrich(_facts(**facts))
    values = _values(fields)
    assert values["data[fullname]"] == "Trần Văn Bình" and values["data[ownerFullname]"] == "Nguyễn Thị Minh Thu"
    assert values["data[identityDate]"] == "01/02/2022"
    assert values["data[isOwnerDossier]"] is False and values["data[isCheckPostOfficerQBH]"] is True
    assert "data[phoneNumber]" not in values
    assert "data[phoneNumber]" in {item["name"] for item in fields if item.get("markEmpty")}
    assert warnings and "số điện thoại" in warnings[0]


def test_two_digit_years():
    assert mapper._full_year("25/6/21") == "25/06/2021"
    assert mapper._full_year("15.6.96") == "15/06/1996"
    assert mapper._full_year("15/06/1996") == "15/06/1996"


def test_schema_fields():
    assert {"ThuaDat_SoThua", "ThuaDat_DienTich", "GiaoDat_TaiDinhCu", "QuyetDinh_So", "VoChong_HoTen"} <= ALLOWED
    assert "Don_NoiDungDeNghi" not in ALLOWED  # trích yếu do mapper ghép
    assert COMPACT_COMP_BY_NAME["ThuaDat_DiaChi"] == "x-select-area"
    assert COMPACT_COMP_BY_NAME["QuyetDinh_Ngay"] == "x-date"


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
    assert get_pipeline(_KEY).__module__.startswith("app.pipelines.giao_dat_o_khong_dau_gia_quang_tri.process")
    assert get_attach_pipeline(_KEY).__module__.startswith("app.pipelines.giao_dat_o_khong_dau_gia_quang_tri.attach")
    links = [link for link in KE_KHAI_LINKS if link["key"] == _KEY]
    assert len(links) == 1 and links[0]["code"] == "1.013962" and links[0]["label"] == procedure["label"]
    # Cấp phường/xã: DVCQG chọn Tỉnh + Xã, không có lựa chọn "Văn phòng đất đai".
    assert "provinceOnlyAgency" not in links[0] and "agencySoToggle" not in links[0]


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
    assert procedure["keKhaiUrl"] == link["url"] and handfree.procedure_code(procedure) == "1.013962"
    assert procedure["bxdFlow"]["capability"] == "supportsBxdFlowQuangTri"
    assert procedure["supportsSplitDocuments"] is True
    assert "agencyProvinceOnly" not in procedure and "agencySoToggle" not in procedure
    assert _KEY in handfree._DAT_DAI_QUANG_TRI  # tài khoản Quảng Trị thấy tên đầy đủ
    assert field_review_registry.get(_KEY)["required"] == ()
    assert handfree.is_allowed_in_province(procedure, "quangtri")
    assert not handfree.is_allowed_in_province(procedure, "laocai")
    assert handfree.get_pipeline(_KEY) is get_pipeline(_KEY)
    assert handfree.get_attach_pipeline(_KEY) is get_attach_pipeline(_KEY)
    assert PROCEDURE_HMONG[_KEY] and PROCEDURE_HINTS[_KEY]
