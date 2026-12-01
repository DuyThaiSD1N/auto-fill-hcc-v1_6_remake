import asyncio
import base64
from types import SimpleNamespace

import fitz

from app.pipelines._shared import fold
from app.pipelines._shared import khanh_hoa_tach_giay_to
from app.pipelines.cap_doi_gcn_quyen_su_dung_dat_quang_tri import attach
from app.pipelines.cap_doi_gcn_quyen_su_dung_dat_quang_tri.attach import planner as dispatcher
from app.pipelines.cap_doi_gcn_quyen_su_dung_dat_quang_tri.attach.dinh_kem_khong_tach import planner
from app.pipelines.cap_doi_gcn_quyen_su_dung_dat_quang_tri.process import mapper
from app.pipelines.cap_doi_gcn_quyen_su_dung_dat_quang_tri.process.schema import ALLOWED, COMPACT_COMP_BY_NAME, FIELDS
from app.procedures.ke_khai_links import KE_KHAI_LINKS, procedure_province_slugs
from app.procedures.registry import PROCEDURES, get_attach_pipeline, get_pipeline, get_procedure

_KEY = "cap-doi-gcn-quyen-su-dung-dat-quang-tri"
_MODULE = "app.pipelines.cap_doi_gcn_quyen_su_dung_dat_quang_tri"

# Cột "Tên giấy tờ" của 3 dòng trên cổng Quảng Trị (ảnh ánh xạ đính kèm, file mapping Phần V).
_ROWS = [
    "(2) Bản gốc Giấy chứng nhận đã cấp.",
    "(1) Đơn đăng ký biến động đất đai, tài sản gắn liền với đất theo Mẫu số 18 ban hành kèm theo Nghị định số "
    "151/2025/NĐ-CP. Trường hợp hộ gia đình có yêu cầu ghi đầy đủ tên thành viên có chung quyền sử dụng đất của hộ gia đình "
    "thì trong Đơn đăng ký biến động đất đai, tài sản gắn liền với đất phải thể hiện thông tin các thành viên có chung quyền "
    "sử dụng đất của hộ gia đình.",
    "(3) Mảnh trích đo bản đồ địa chính thửa đất đối với trường hợp trích đo địa chính thửa đất mà ranh giới thửa đất không "
    "thay đổi hoặc trường hợp cấp đổi Giấy chứng nhận mà người sử dụng đất có nhu cầu đo đạc để xác định lại kích thước các "
    "cạnh, diện tích của thửa đất.",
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
def test_sample_don_goes_whole_to_row_2_and_warns_missing_gcn_and_cccd():
    """Hồ sơ mẫu: "Đơn lan.pdf" 2 trang chỉ có Đơn Mẫu 18 → nguyên file vào dòng 2 "1 Bản chính"; chưa có Giấy chứng nhận
    (dòng 1) và bản phô tô căn cước (+ Thêm giấy tờ) → cảnh báo; dòng 3 mảnh trích đo không có tệp → FE bỏ tích."""
    attachments, warnings, _ = planner.build_plan_items(_files(["Đơn lan.pdf"]), None, {0: ["don"]})
    assert [(a["fileIndex"], a["componentIndex"], a["loaiBan"], a["documentName"]) for a in attachments] == [
        (0, 2, "Bản chính", "Đơn đăng ký biến động đất đai, tài sản gắn liền với đất (Mẫu số 18)")]
    assert attachments[0]["target"] == "attp-row" and attachments[0]["untickUnplannedRows"] is True
    assert any("Giấy chứng nhận đã cấp (dòng 1)" in w for w in warnings)
    assert any("Bản phô tô căn cước công dân" in w and "Thêm giấy tờ" in w for w in warnings)
    assert not any("gộp nhiều giấy tờ" in w for w in warnings)


def test_each_document_type_goes_to_its_place():
    types = {0: ["don"], 1: ["gcn"], 2: ["survey"], 3: ["identity"], 4: ["authorization"], 5: ["proof"]}
    attachments, warnings, _ = planner.build_plan_items(_files([f"f{i}.pdf" for i in range(6)]), None, types)
    rows = [(a["fileIndex"], a.get("componentIndex"), a["componentName"], a["loaiBan"]) for a in attachments]
    assert rows[:3] == [(1, 1, planner._ROWS[1], "Bản chính"), (0, 2, planner._ROWS[2], "Bản chính"),
                        (2, 3, planner._ROWS[3], "Bản sao")]
    added = {a["fileIndex"]: a for a in attachments[3:]}
    assert added[3]["componentName"] == added[3]["documentName"] == "Bản phô tô căn cước công dân"
    assert added[3]["loaiBan"] == "Bản sao" and added[3]["needsAddComponent"] is True
    assert added[3]["target"] == "add-document-dialog" and added[3]["fallbackComponentName"] == planner._ROWS[2]
    assert added[4]["componentName"] == "Văn bản ủy quyền" and added[4]["loaiBan"] == "Bản chính"
    assert added[5]["loaiBan"] == "Bản sao"
    assert warnings == []


def test_bundled_file_with_cccd_stays_on_rows_not_add_document():
    """Tệp gộp Đơn + Giấy chứng nhận + CCCD: nguyên file vào dòng 1 và dòng 2, CCCD đã nằm trong file chung."""
    attachments, warnings, _ = planner.build_plan_items(_files(["ho-so.pdf"]), None, {0: ["don", "gcn", "identity"]})
    assert [(a["componentIndex"], a["documentName"]) for a in attachments] == [(1, "ho-so.pdf"), (2, "ho-so.pdf")]
    assert any("gộp nhiều giấy tờ" in w and "dòng 2, dòng 1" in w for w in warnings)
    assert not any("Không thấy" in w for w in warnings)


def test_unknown_document_goes_to_don_row_with_warning():
    attachments, warnings, _ = planner.build_plan_items(_files(["la.pdf"]), None, {0: ["other"]})
    assert [(a["componentIndex"], a["documentName"]) for a in attachments] == [(2, "la.pdf")]
    assert any("la.pdf" in w and "dòng 2" in w for w in warnings)


def test_component_names_resolve_to_their_own_row_on_fe():
    for stt, name in planner._ROWS.items():
        assert _fe_row(stt, name) == stt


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
        # Giấy cắt: 0 = Đơn (2 trang), 1 = Giấy chứng nhận (2 trang), 2 = CCCD hai mặt; tệp gốc gộp cả.
        if len(documents) == 1:
            return {0: ["don", "gcn", "identity"]}
        types = {0: ["don"], 1: ["gcn"], 2: ["identity"]}
        return {item["index"]: types[item["index"]] for item in documents}

    monkeypatch.setattr(ocr, "ocr_per_file", fake_ocr)
    monkeypatch.setattr(khanh_hoa_tach_giay_to, "_segment", segment)
    monkeypatch.setattr(planner, "_ocr_for_classify", fake_classify_ocr)
    monkeypatch.setattr(planner, "_classify_with_llm", fake_classify)
    return [SimpleNamespace(name="ho-so.pdf", type="application/pdf", dataUrl=_pdf_data_url(5), role="ho_so")]


def test_split_bundle_to_rows_without_missing_pages(monkeypatch):
    async def fake_segment(pages_by_file):
        return {0: [(0, "Đơn đăng ký biến động"), (2, "Giấy chứng nhận"), (4, "Căn cước")]}

    files = _patch_split(monkeypatch, fake_segment)
    result = asyncio.run(attach.plan(files, {"splitDocuments": True}))

    rows = [(a.get("componentIndex") or a["componentName"], a["sourceSegments"][0]["pageIndexes"])
            for a in result["attachments"]]
    assert rows == [(1, [2, 3]), (2, [0, 1]), ("Bản phô tô căn cước công dân", [4])]
    pages = sorted(p for a in result["attachments"] for seg in a["sourceSegments"] for p in seg["pageIndexes"])
    assert pages == [0, 1, 2, 3, 4]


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
# Hồ sơ mẫu bà Phạm Thị Lan: Đơn viết tay + CCCD (nơi thường trú địa danh cũ đã đổi sang Phường Vũ Ninh, Bắc Ninh).
_HOME = {"tinh": "Bắc Ninh", "xa": "Phường Vũ Ninh", "chiTietDuoiXa": "khu 3"}
_FACTS = dict(
    ChuHoSo_HoTen="Phạm thị Lan", ChuHoSo_SoDinhDanh="027159001234", ChuHoSo_NgaySinh="15/03/1959",
    ChuHoSo_NgayCap="20/06/2021", ChuHoSo_NoiCap="Cục Cảnh sát quản lý hành chính về trật tự xã hội",
    ChuHoSo_NoiCuTru=_HOME, ChuHoSo_DienThoai="0.912.345.678",
    Don_NoiDungDeNghi="có nhu cầu cấp đổi Giấy chứng nhận thay đổi từ số CMTND: 125 123 456 thành CCCD: 027159001234 "
    "..........",
)


def _facts(**values) -> list[dict]:
    return [{"name": name, "value": value} for name, value in values.items()]


def _values(fields: list[dict]) -> dict:
    return {item["name"]: item["value"] for item in fields if not item.get("clear")}


def test_sample_self_submit_fills_like_mapping():
    fields, warnings = mapper.enrich(_facts(**_FACTS))
    values = _values(fields)
    assert values["data[fullname]"] == values["data[ownerFullname]"] == "Phạm Thị Lan"
    assert values["data[identityNumber]"] == values["data[ownerIdentityNumber]"] == "027159001234"
    assert values["data[identityDate]"] == values["data[ownerIdentityDate]"] == "20/06/2021"
    assert values["data[birthday]"] == values["data[ownerBirthday]"] == "15/03/1959"
    assert values["data[gender]"] == values["data[ownerGender]"] == "Nữ"  # chữ số thứ 4 = 1
    assert values["data[phoneNumber]"] == values["data[ownerPhoneNumber]"] == "0912345678"
    assert values["data[isOwnerDossier]"] is True and values["data[isCheckPostOfficerQBH]"] is True
    assert values["data[address]"] == values["data[ownerAddress]"] == "Khu 3"
    # Nhãn tỉnh theo danh mục chung (Bắc Ninh ghi "Thành phố Bắc Ninh"); FE khớp ô Choices theo tên trần.
    assert values["data[province1]"].endswith("Bắc Ninh") and values["data[district1]"] == "Phường Vũ Ninh"
    assert values["data[noidungyeucaugiaiquyet]"] == (
        "có nhu cầu cấp đổi Giấy chứng nhận thay đổi từ số CMTND: 125 123 456 thành CCCD: 027159001234")
    # Đơn để trống khối người thứ hai → không có vợ/chồng; chưa có Giấy chứng nhận → cảnh báo thửa đất.
    assert "data[test1]" not in values and "data[test2]" not in values
    assert any("số tờ, số thửa" in w for w in warnings)
    assert not any("điện thoại" in w or "Nội dung biến động" in w for w in warnings)


def test_name_upper_case_from_cccd_kept():
    fields, _ = mapper.enrich(_facts(**dict(_FACTS, ChuHoSo_HoTen="PHẠM THỊ LAN")))
    assert _values(fields)["data[ownerFullname]"] == "PHẠM THỊ LAN"


def test_gcn_parcel_and_spouse_no_warnings():
    facts = dict(_FACTS, VoChong_HoTen="Trần văn Bình", VoChong_SoDinhDanh="027058001234", ThuaDat_SoTo="12",
                 ThuaDat_SoThua="345", ThuaDat_DiaChi={"tinh": "Bắc Ninh", "xa": "Phường Vũ Ninh", "chiTietDuoiXa": "Khu 3"})
    fields, warnings = mapper.enrich(_facts(**facts))
    values = _values(fields)
    assert (values["data[test1]"], values["data[test2]"]) == ("027058001234", "Trần Văn Bình")
    assert (values["data[test4]"], values["data[test5]"]) == ("12", "345")
    assert "Khu 3" in values["data[diaChiThuaDat]"]
    assert warnings == []


def test_missing_phone_and_noi_dung_warn_and_blank_required():
    facts = {key: _FACTS[key] for key in ("ChuHoSo_HoTen", "ChuHoSo_SoDinhDanh", "ChuHoSo_NoiCuTru")}
    fields, warnings = mapper.enrich(_facts(**facts))
    assert "data[phoneNumber]" in {item["name"] for item in fields if item.get("markEmpty")}
    assert "data[noidungyeucaugiaiquyet]" not in _values(fields)
    assert any("số điện thoại" in w for w in warnings)
    assert any("Nội dung biến động" in w for w in warnings)


def test_authorized_person_submits():
    fields, _ = mapper.enrich(_facts(**_FACTS, NguoiNop_HoTen="Nhâm Đắc Đạt", NguoiNop_SoDinhDanh="034203010212",
                                     NguoiNop_DienThoai="0987654321"))
    values = _values(fields)
    assert values["data[fullname]"] == "Nhâm Đắc Đạt" and values["data[phoneNumber]"] == "0987654321"
    assert values["data[identityNumber]"] == "034203010212" and values["data[gender]"] == "Nam"
    assert values["data[ownerFullname]"] == "Phạm Thị Lan"
    assert values["data[isOwnerDossier]"] is False and values["data[isCheckPostOfficerQBH]"] is True


def test_schema_fields():
    assert {"Don_NoiDungDeNghi", "VoChong_HoTen", "VoChong_SoDinhDanh", "ThuaDat_SoTo", "ThuaDat_SoThua",
            "ThuaDat_DiaChi", "ChuHoSo_NoiCap"} <= ALLOWED
    descs = {field["name"]: field["desc"] for field in FIELDS}
    assert "CMTND" in descs["ChuHoSo_HoTen"] and "cấp đổi" in descs["Don_NoiDungDeNghi"]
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
    assert _detect("https://dichvucong.khanhhoa.gov.vn/vi/padsvc/apply-online/abc", title) == "cap-doi-gcn-khanh-hoa"


def test_registry_and_ke_khai_link_province_only():
    procedure = get_procedure(_KEY)
    assert procedure["supportsSplitDocuments"] is True and procedure_province_slugs(procedure) == ["quangtri"]
    assert get_pipeline(_KEY).__module__.startswith(_MODULE + ".process")
    assert get_attach_pipeline(_KEY).__module__.startswith(_MODULE + ".attach")
    link = next(link for link in KE_KHAI_LINKS if link["key"] == _KEY)
    assert link["code"] == "1.012783" and link["label"] == procedure["label"]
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
    assert procedure["keKhaiUrl"] == link["url"] and handfree.procedure_code(procedure) == "1.012783"
    assert procedure["agencyProvinceOnly"] is True and procedure["agencyProvince"] == "Quảng Trị"
    assert procedure["bxdFlow"]["capability"] == "supportsBxdFlowQuangTri"
    assert procedure["supportsSplitDocuments"] is True
    assert field_review_registry.get(_KEY)["required"] == ()
    assert handfree.is_allowed_in_province(procedure, "quangtri")
    assert not handfree.is_allowed_in_province(procedure, "khanhhoa")
    assert handfree.get_pipeline(_KEY) is get_pipeline(_KEY)
    assert PROCEDURE_HMONG[_KEY] and PROCEDURE_HINTS[_KEY]
