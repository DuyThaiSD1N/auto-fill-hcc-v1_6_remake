import asyncio
import base64
from types import SimpleNamespace

import fitz

from app.pipelines._shared import fold
from app.pipelines._shared import khanh_hoa_tach_giay_to
from app.pipelines.xoa_dang_ky_bien_phap_bao_dam_quang_tri import attach
from app.pipelines.xoa_dang_ky_bien_phap_bao_dam_quang_tri.attach import planner as dispatcher
from app.pipelines.xoa_dang_ky_bien_phap_bao_dam_quang_tri.attach.dinh_kem_khong_tach import planner
from app.pipelines.xoa_dang_ky_bien_phap_bao_dam_quang_tri.process import mapper
from app.pipelines.xoa_dang_ky_bien_phap_bao_dam_quang_tri.process.schema import ALLOWED, COMPACT_COMP_BY_NAME
from app.procedures.ke_khai_links import KE_KHAI_LINKS, procedure_province_slugs
from app.procedures.registry import PROCEDURES, get_attach_pipeline, get_pipeline, get_procedure

_KEY = "xoa-dang-ky-bien-phap-bao-dam-quang-tri"

# Cột "Tên giấy tờ" của 3 dòng trên cổng Quảng Trị (ảnh ánh xạ).
_ROWS = [
    "Trường hợp người yêu cầu xóa đăng ký không phải là bên nhận bảo đảm và trên Phiếu yêu cầu không có chữ ký, con dấu "
    "(nếu có) của bên nhận bảo đảm thì ngoài giấy tờ, tài liệu quy định tại khoản 1 và khoản 2 Điều 33 Nghị định số "
    "99/2022/NĐ-CP còn nộp thêm giấy tờ, tài liệu sau đây (01 bản chính hoặc 01 bản sao có chứng thực)",
    "Phiếu yêu cầu theo Mẫu số 03a tại Phụ lục (01 bản chính)",
    "Giấy chứng nhận (bản gốc) trong trường hợp tài sản bảo đảm có Giấy chứng nhận.",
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
    """Ảnh ánh xạ: Phiếu YC → dòng 2, GCN 3 trang (kèm trang bổ sung) → dòng 3, cả hai "Bản chính"; dòng 1 bỏ tick."""
    attachments, warnings, _ = planner.build_plan_items(_files(["pyc.pdf", "gcn.pdf"]), None,
                                                        {0: ["phieu_yeu_cau"], 1: ["gcn"]})
    assert [(a["fileIndex"], a["componentIndex"], a["loaiBan"]) for a in attachments] == [
        (0, 2, "Bản chính"), (1, 3, "Bản chính")]
    assert all(a["target"] == "attp-row" and a["untickUnplannedRows"] is True for a in attachments)
    assert warnings == []


def test_consent_letter_goes_to_row_1_and_identity_to_add_document():
    attachments, _, _ = planner.build_plan_items(
        _files(["pyc.pdf", "gcn.pdf", "nh.pdf", "cccd.pdf"]), None,
        {0: ["phieu_yeu_cau"], 1: ["gcn"], 2: ["van_ban_dong_y_xoa"], 3: ["identity"]})
    assert [a.get("componentIndex") or a["componentName"] for a in attachments] == [1, 2, 3, "Căn cước công dân"]
    added = attachments[-1]
    assert added["target"] == "add-document-dialog" and added["loaiBan"] == "Bản sao"
    assert added["fallbackComponentName"] == planner._ROWS[2]


def test_unknown_and_missing_documents_warn():
    attachments, warnings, _ = planner.build_plan_items(_files(["la.pdf"]), None, {0: ["other"]})
    assert [(a["componentIndex"], a["documentName"]) for a in attachments] == [(2, "la")]
    assert any("la.pdf" in w for w in warnings) and any("dòng 3" in w for w in warnings)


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


def test_split_bundle_to_rows_without_missing_pages(monkeypatch):
    from app.services import ocr

    text = "\n".join(f"───── Trang {n}/4 ─────\nnội dung trang {n}" for n in range(1, 5))

    async def fake_ocr(files):
        return [{"name": item["name"], "type": item["type"], "text": text} for item in files]

    async def fake_segment(pages_by_file):
        return {0: [(0, "Phiếu yêu cầu"), (1, "Giấy chứng nhận")]}

    async def fake_classify_ocr(files):
        return [{"name": item["name"], "text": "ocr"} for item in files]

    async def fake_classify(documents, titles=None):
        types = {0: ["phieu_yeu_cau"], 1: ["gcn"]}
        return {item["index"]: types[item["index"]] for item in documents}

    monkeypatch.setattr(ocr, "ocr_per_file", fake_ocr)
    monkeypatch.setattr(khanh_hoa_tach_giay_to, "_segment", fake_segment)
    monkeypatch.setattr(planner, "_ocr_for_classify", fake_classify_ocr)
    monkeypatch.setattr(planner, "_classify_with_llm", fake_classify)
    files = [SimpleNamespace(name="ho-so.pdf", type="application/pdf", dataUrl=_pdf_data_url(4), role="ho_so")]

    result = asyncio.run(attach.plan(files, {"splitDocuments": True}))

    assert [(a["componentIndex"], a["sourceSegments"]) for a in result["attachments"]] == [
        (2, [{"fileIndex": 0, "pageIndexes": [0]}]), (3, [{"fileIndex": 0, "pageIndexes": [1, 2, 3]}])]


# --------------------------------------------------------------------------------------
# ĐIỀN
# --------------------------------------------------------------------------------------
_HOME = {"tinh": "Quảng Trị", "xa": "Xã Cam Lộ", "chiTietDuoiXa": "Thôn Đông"}
_FACTS = dict(
    ChuHoSo_HoTen="LÊ VĂN AN", ChuHoSo_SoDinhDanh="045074012345", ChuHoSo_NgayCap="09/05/2021",
    ChuHoSo_NoiCap="Cục Cảnh sát quản lý hành chính về trật tự xã hội", ChuHoSo_NoiCuTru=_HOME,
    ThuaDat_SoThua="194", ThuaDat_SoTo="22",
    ThuaDat_DiaChi="thôn Tây, xã Cam Thành, huyện Cam Lộ, tỉnh Quảng Trị",
    ThuaDat_DiaChiHienNay="thôn Đông, xã Cam Lộ, tỉnh Quảng Trị",
    TheChap_DienTich="288,9 m² (bằng chữ: Hai trăm tám mươi tám phẩy chín mét vuông)",
    TheChap_GiayChungNhan="Giấy chứng nhận quyền sử dụng đất số DD 123456, số vào sổ cấp GCN: CS 01234 do Sở Tài nguyên "
                          "và Môi trường tỉnh Quảng Trị cấp ngày 29/11/2021",
    TheChap_NgayDangKy="06/12/2021", TheChap_BenNhanBaoDam="Ngân hàng Mẫu – Chi nhánh Cam Lộ",
    TheChap_HoSoSo="01234.5678.TC", NguoiYeuCau_Vai="Bên bảo đảm",
)


def _facts(**values) -> list[dict]:
    return [{"name": name, "value": value} for name, value in values.items()]


def _values(fields: list[dict]) -> dict:
    return {item["name"]: item["value"] for item in fields if not item.get("clear")}


def test_self_submit_fills_like_mapping():
    fields, warnings = mapper.enrich(_facts(**_FACTS))
    values = _values(fields)
    assert values["data[fullname]"] == values["data[ownerFullname]"] == "LÊ VĂN AN"  # giữ chữ in hoa
    assert values["data[identityNumber]"] == values["data[ownerIdentityNumber]"] == "045074012345"
    assert values["data[gender]"] == "Nam"  # chữ số thứ 4 = 0
    assert values["data[isOwnerDossier]"] is True and values["data[isCheckPostOfficerQBH]"] is True
    assert values["data[address]"] == "Thôn Đông" and values["data[district]"] == "Xã Cam Lộ"
    assert values["data[noidungyeucaugiaiquyet]"] == (
        "Xóa đăng ký biện pháp bảo đảm (thế chấp) bằng quyền sử dụng đất đối với thửa đất số 194, tờ bản đồ số 22, địa "
        "chỉ thửa đất: thôn Tây, xã Cam Thành, huyện Cam Lộ, tỉnh Quảng Trị (nay là thôn Đông, xã Cam Lộ, tỉnh Quảng "
        "Trị), diện tích đất thế chấp 288,9 m² (bằng chữ: Hai trăm tám mươi tám phẩy chín mét vuông); Giấy chứng nhận "
        "quyền sử dụng đất số DD 123456, số vào sổ cấp GCN: CS 01234 do Sở Tài nguyên và Môi trường tỉnh Quảng Trị cấp "
        "ngày 29/11/2021; đã đăng ký thế chấp ngày 06/12/2021 với Ngân hàng Mẫu – Chi nhánh Cam Lộ theo hồ sơ số "
        "01234.5678.TC. Người yêu cầu: ông Lê Văn An (bên bảo đảm).")
    assert values["data[diaChiThuaDat]"] == (
        "thôn Tây, xã Cam Thành, huyện Cam Lộ, tỉnh Quảng Trị (nay là thôn Đông, xã Cam Lộ, tỉnh Quảng Trị)")
    assert (values["data[test4]"], values["data[test5]"]) == ("22", "194")
    assert "data[test1]" not in values and "data[test2]" not in values  # Giấy chứng nhận chỉ một người
    # Phiếu không ghi số điện thoại → ô bắt buộc để trống tô đỏ + cảnh báo.
    assert "data[phoneNumber]" in {item["name"] for item in fields if item.get("markEmpty")}
    assert any("số điện thoại" in w for w in warnings)


def test_missing_mortgage_info_keeps_short_noi_dung():
    values = _values(mapper.enrich(_facts(ThuaDat_SoThua="194", ThuaDat_SoTo="22"))[0])
    assert values["data[noidungyeucaugiaiquyet]"] == (
        "Xóa đăng ký biện pháp bảo đảm (thế chấp) bằng quyền sử dụng đất đối với thửa đất số 194, tờ bản đồ số 22.")


def test_schema_fields():
    assert {"TheChap_DienTich", "TheChap_GiayChungNhan", "TheChap_NgayDangKy", "TheChap_BenNhanBaoDam",
            "TheChap_HoSoSo", "ThuaDat_DiaChiHienNay", "NguoiYeuCau_Vai"} <= ALLOWED
    assert COMPACT_COMP_BY_NAME["ThuaDat_DiaChi"] == "x-input"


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
    assert _detect("https://dichvucong.quangninh.gov.vn/vi/padsvc/apply-online/abc", title) != _KEY


def test_registry_and_ke_khai_link_province_only():
    procedure = get_procedure(_KEY)
    assert procedure["supportsSplitDocuments"] is True and procedure_province_slugs(procedure) == ["quangtri"]
    assert get_pipeline(_KEY).__module__.startswith("app.pipelines.xoa_dang_ky_bien_phap_bao_dam_quang_tri.process")
    assert get_attach_pipeline(_KEY).__module__.startswith("app.pipelines.xoa_dang_ky_bien_phap_bao_dam_quang_tri.attach")
    link = next(link for link in KE_KHAI_LINKS if link["key"] == _KEY)
    assert link["code"] == "1.011443" and link["label"] == procedure["label"]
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
    assert procedure["keKhaiUrl"] == link["url"] and handfree.procedure_code(procedure) == "1.011443"
    assert procedure["agencyProvinceOnly"] is True and procedure["agencyProvince"] == "Quảng Trị"
    assert procedure["bxdFlow"]["capability"] == "supportsBxdFlowQuangTri"
    assert field_review_registry.get(_KEY)["required"] == ()
    assert handfree.is_allowed_in_province(procedure, "quangtri")
    assert not handfree.is_allowed_in_province(procedure, "bacninh")
    assert handfree.get_pipeline(_KEY) is get_pipeline(_KEY)
    assert PROCEDURE_HMONG[_KEY] and PROCEDURE_HINTS[_KEY]
