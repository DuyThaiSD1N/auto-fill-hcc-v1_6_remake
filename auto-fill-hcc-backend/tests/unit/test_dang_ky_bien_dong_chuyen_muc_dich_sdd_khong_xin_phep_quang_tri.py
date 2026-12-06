import asyncio
import base64
from types import SimpleNamespace

import fitz

from app.pipelines._shared import fold
from app.pipelines._shared import khanh_hoa_tach_giay_to
from app.pipelines.dang_ky_bien_dong_chuyen_muc_dich_sdd_khong_xin_phep_quang_tri import attach
from app.pipelines.dang_ky_bien_dong_chuyen_muc_dich_sdd_khong_xin_phep_quang_tri.attach import planner as dispatcher
from app.pipelines.dang_ky_bien_dong_chuyen_muc_dich_sdd_khong_xin_phep_quang_tri.attach.dinh_kem_khong_tach import (
    planner,
)
from app.pipelines.dang_ky_bien_dong_chuyen_muc_dich_sdd_khong_xin_phep_quang_tri.process import mapper
from app.pipelines.dang_ky_bien_dong_chuyen_muc_dich_sdd_khong_xin_phep_quang_tri.process.schema import (
    ALLOWED,
    COMPACT_COMP_BY_NAME,
    FIELDS,
)
from app.procedures.ke_khai_links import KE_KHAI_LINKS, procedure_province_slugs
from app.procedures.registry import PROCEDURES, get_attach_pipeline, get_pipeline, get_procedure

_KEY = "dang-ky-bien-dong-chuyen-muc-dich-sdd-khong-xin-phep-quang-tri"
_MODULE = "app.pipelines.dang_ky_bien_dong_chuyen_muc_dich_sdd_khong_xin_phep_quang_tri"
_LIEN_QUAN = "Văn bản liên quan đến chuyển mục đích sử dụng đất"

# Cột "Tên giấy tờ" của 4 dòng trên cổng Quảng Trị (ảnh ánh xạ đính kèm, file mapping Phần V).
_ROWS = [
    "(1) Đơn đăng ký biến động đất đai, tài sản gắn liền với đất theo Mẫu số 18 ban hành kèm theo Nghị định số "
    "151/2025/NĐ-CP.",
    "(2) Giấy chứng nhận đã cấp.",
    "(3) Mảnh trích đo bản đồ địa chính thửa đất đối với trường hợp người sử dụng đất có nhu cầu đo đạc để xác định lại "
    "kích thước các cạnh, diện tích của thửa đất.",
    "(4) Văn bản về việc đại diện theo quy định của pháp luật về dân sự đối với trường hợp thực hiện thủ tục thông qua "
    "người đại diện",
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
def test_sample_le_thanh_anh_like_mapping_image():
    """Ảnh ánh xạ: ho-so-agribank.pdf 10 trang (Đơn, giấy giới thiệu, 2 công văn, trang trắng, Giấy chứng nhận, quyết định
    ủy quyền) → cùng một file vào dòng 1 (Bản chính), dòng 2, dòng 4 (Bản sao); dòng 3 bỏ tích; công văn đã nằm trong file
    chung nên không "+ Thêm giấy tờ"."""
    files = _files(["ho-so-agribank.pdf"])
    attachments, warnings, classified = planner.build_plan_items(
        files, None, {0: ["don", "representation", "related", "gcn", "representation"]})
    assert [(a["fileIndex"], a["componentIndex"], a["loaiBan"], a["documentName"]) for a in attachments] == [
        (0, 1, "Bản chính", "ho-so-agribank.pdf"), (0, 2, "Bản sao", "ho-so-agribank.pdf"),
        (0, 4, "Bản sao", "ho-so-agribank.pdf")]
    assert all(a["target"] == "attp-row" and a["untickUnplannedRows"] for a in attachments)
    assert any("gộp nhiều giấy tờ" in w and "dòng 1, dòng 2, dòng 4" in w for w in warnings)
    assert any("mảnh trích đo (dòng 3)" in w and "bỏ tích" in w for w in warnings)
    assert not any("Không thấy" in w or "văn bản về việc đại diện" in w for w in warnings)
    assert classified[0]["places"] == [1, 2, 4]


def test_each_document_type_goes_to_its_row():
    types = {0: ["don"], 1: ["gcn"], 2: ["survey"], 3: ["representation"]}
    attachments, warnings, _ = planner.build_plan_items(_files([f"f{i}.pdf" for i in range(4)]), None, types)
    assert [(a["fileIndex"], a["componentIndex"], a["componentName"], a["loaiBan"]) for a in attachments] == [
        (0, 1, planner._ROWS[1], "Bản chính"), (1, 2, planner._ROWS[2], "Bản sao"),
        (2, 3, planner._ROWS[3], "Bản sao"), (3, 4, planner._ROWS[4], "Bản sao")]
    assert warnings == []


def test_separate_cccd_and_cong_van_go_to_add_document():
    files = _files(["don.pdf", "cccd.pdf", "cong-van.pdf"])
    attachments, _, _ = planner.build_plan_items(files, None, {0: ["don"], 1: ["identity"], 2: ["related"]})
    added = [a for a in attachments if a["target"] == "add-document-dialog"]
    assert [(a["fileIndex"], a["componentName"], a["documentName"], a["loaiBan"]) for a in added] == [
        (1, "Căn cước công dân", "Căn cước công dân", "Bản sao"), (2, _LIEN_QUAN, "Văn bản liên quan chuyển mục đích sử dụng đất", "Bản sao")]
    assert all(a["needsAddComponent"] and a["fallbackComponentName"] == planner._ROWS[1] for a in added)


def test_unknown_document_goes_to_add_document_with_warning():
    attachments, warnings, _ = planner.build_plan_items(_files(["la.pdf"]), None, {0: ["other"]})
    assert [(a["target"], a["componentName"], a["documentName"]) for a in attachments] == [
        ("add-document-dialog", "Giấy tờ khác", "la")]
    assert any("la.pdf" in w and "Chưa nhận diện" in w for w in warnings)


def test_missing_don_gcn_and_representation_warn():
    _, warnings, _ = planner.build_plan_items(_files(["cccd.pdf"]), None, {0: ["identity"]})
    assert any("Đơn đăng ký biến động" in w and "dòng 1" in w for w in warnings)
    assert any("Giấy chứng nhận đã cấp (dòng 2)" in w for w in warnings)
    assert any("văn bản về việc đại diện (dòng 4)" in w and "giấy giới thiệu" in w for w in warnings)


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


# Giấy cắt của hồ sơ mẫu theo thứ tự trang: Đơn, giấy giới thiệu, công văn 257, công văn UBND phường (kèm trang trắng),
# Giấy chứng nhận, quyết định ủy quyền.
_SPLIT_TYPES = [["don"], ["representation"], ["related"], ["related"], ["gcn"], ["representation"]]


def _patch_split(monkeypatch, segment):
    from app.services import ocr

    text = "\n".join(f"───── Trang {n}/10 ─────\nnội dung trang {n}" for n in range(1, 11))

    async def fake_ocr(files):
        return [{"name": item["name"], "type": item["type"], "text": text} for item in files]

    async def fake_classify_ocr(files):
        return [{"name": item["name"], "text": "ocr"} for item in files]

    async def fake_classify(documents, titles=None):
        if len(documents) == 1:  # tệp gốc (chia giấy hỏng) gộp cả
            return {0: ["don", "representation", "related", "gcn"]}
        return {item["index"]: _SPLIT_TYPES[item["index"]] for item in documents}

    monkeypatch.setattr(ocr, "ocr_per_file", fake_ocr)
    monkeypatch.setattr(khanh_hoa_tach_giay_to, "_segment", segment)
    monkeypatch.setattr(planner, "_ocr_for_classify", fake_classify_ocr)
    monkeypatch.setattr(planner, "_classify_with_llm", fake_classify)
    return [SimpleNamespace(name="ho-so-agribank.pdf", type="application/pdf", dataUrl=_pdf_data_url(10), role="ho_so")]


def test_split_sample_to_rows_without_missing_pages(monkeypatch):
    """Tách ho-so-agribank.pdf: tr.1 → dòng 1, tr.7–8 → dòng 2, tr.2 và tr.9–10 → dòng 4, công văn tr.3–4 và tr.5–6 (trang
    trắng thuộc công văn UBND) → "+ Thêm giấy tờ"; đủ 10 trang, không sót trang."""
    async def fake_segment(pages_by_file):
        return {0: [(0, "Đơn đăng ký biến động"), (1, "Giấy giới thiệu số 519-GT"), (2, "Công văn số 257"),
                    (4, "Công văn số 1235-UBND-KTHT ĐT"), (6, "Giấy chứng nhận BE 123456"), (8, "Quyết định số 2670")]}

    files = _patch_split(monkeypatch, fake_segment)
    result = asyncio.run(attach.plan(files, {"splitDocuments": True}))

    rows = [(a.get("componentIndex") or a["componentName"], a["sourceSegments"][0]["pageIndexes"])
            for a in result["attachments"]]
    assert rows == [(1, [0]), (2, [6, 7]), (4, [1]), (4, [8, 9]), (_LIEN_QUAN, [2, 3]), (_LIEN_QUAN, [4, 5])]
    pages = sorted(p for a in result["attachments"] for seg in a["sourceSegments"] for p in seg["pageIndexes"])
    assert pages == list(range(10))


def test_split_failure_falls_back_to_whole_file(monkeypatch):
    async def broken_segment(pages_by_file):
        raise RuntimeError("LLM hỏng")

    files = _patch_split(monkeypatch, broken_segment)
    result = asyncio.run(attach.plan(files, {"splitDocuments": True}))

    assert [a["componentIndex"] for a in result["attachments"]] == [1, 2, 4]
    assert all("sourceSegments" not in a for a in result["attachments"])
    assert any("Tách giấy tờ" in e for e in result["errors"])


# --------------------------------------------------------------------------------------
# ĐIỀN
# --------------------------------------------------------------------------------------
# Hồ sơ mẫu (file mapping): chủ hồ sơ Agribank (Đơn mục 1, MSDN 0100686174, trụ sở Số 02 Láng Hạ, phường Giảng Võ, Hà
# Nội); người nộp ông HÀ VĂN PHÚC theo giấy giới thiệu 123/GT (không kèm CCCD); thửa 112, tờ 114 (số mới ở trang bổ sung
# Giấy chứng nhận), 353 Trường Chinh, phường An Khê, Đà Nẵng.
_ORG = "Ngân hàng Nông nghiệp và Phát triển Nông thôn Việt Nam"
_FACTS = dict(
    ChuHoSo_HoTen=_ORG, ChuHoSo_SoDinhDanh="0100686174",
    ChuHoSo_NoiCuTru={"tinh": "Hà Nội", "xa": "phường Giảng Võ", "chiTietDuoiXa": "Số 02 Láng Hạ"},
    ChuHoSo_DienThoai="0912000444",
    NguoiNop_HoTen="HÀ VĂN PHÚC", NguoiNop_NgaySinh="01/10/1966.", NguoiNop_SoDinhDanh="049066001234",
    NguoiNop_NgayCap="01/08/2021", NguoiNop_NoiCap="CCSQLHC TTXH",
    Don_NoiDungDeNghi="- Chuyển mục đích sử dụng đất từ Đất ở tại đô thị thành Đất thương mại, dịch vụ.",
    ThuaDat_SoTo="114", ThuaDat_SoThua="112",
    ThuaDat_DiaChi={"tinh": "Thành phố Đà Nẵng", "xa": "Phường An Khê", "chiTietDuoiXa": "353 Trường Chinh"},
)


def _facts(**values) -> list[dict]:
    return [{"name": name, "value": value} for name, value in values.items()]


def _values(fields: list[dict]) -> dict:
    return {item["name"]: item["value"] for item in fields if not item.get("clear")}


def _cleared(fields: list[dict]) -> set[str]:
    return {item["name"] for item in fields if item.get("clear")}


def test_sample_agribank_fills_like_mapping():
    fields, warnings = mapper.enrich(_facts(**_FACTS))
    values = _values(fields)
    # Phần I — ông Hà Văn Phúc (giấy giới thiệu 123/GT).
    assert values["data[fullname]"] == "HÀ VĂN PHÚC"
    assert values["data[identityNumber]"] == "049066001234" and values["data[identityDate]"] == "01/08/2021"
    assert values["data[identityAgency]"] == "Cục Cảnh sát quản lý hành chính về trật tự xã hội"
    assert values["data[birthday]"] == "01/10/1966" and values["data[gender]"] == "Nam"  # suy từ số định danh
    assert values["data[phoneNumber]"] == "0912000444"  # Đơn 18 mục 1.d
    assert {"data[email]", "data[address]"} <= _cleared(fields)  # hồ sơ không có CCCD / email của người nộp
    # Phần II — tổ chức.
    assert values["data[isOwnerDossier]"] is False and values["data[isCheckPostOfficerQBH]"] is True
    assert values["data[ownerFullname]"] == _ORG and values["data[ownerIdentityNumber]"] == "0100686174"
    assert values["data[ownerPhoneNumber]"] == "0912000444" and values["data[ownerAddress]"] == "Số 02 Láng Hạ"
    assert values["data[province1]"] == "Thành phố Hà Nội" and values["data[district1]"] == "Phường Giảng Võ"
    assert {"data[ownerIdentityDate]", "data[ownerBirthday]", "data[ownerEmail]"} <= _cleared(fields)
    assert "data[ownerGender]" not in values
    # Phần III, IV.
    assert values["data[noidungyeucaugiaiquyet]"] == (
        "Chuyển mục đích sử dụng đất từ Đất ở tại đô thị thành Đất thương mại, dịch vụ")
    assert values["data[diaChiThuaDat]"] == "353 Trường Chinh, phường An Khê, thành phố Đà Nẵng"
    assert (values["data[test4]"], values["data[test5]"]) == ("114", "112")
    assert "data[test1]" not in values and "data[test2]" not in values
    assert any("số liên hệ ở Đơn mục 1.d" in w for w in warnings)
    assert any("tổ chức" in w and "0100686174" in w and "Ngày cấp" in w for w in warnings)
    assert any("CCCD của người nộp (HÀ VĂN PHÚC)" in w for w in warnings)
    assert not any("số tờ, số thửa" in w or "Nội dung biến động" in w for w in warnings)


def test_org_name_kept_as_written_and_org_spouse_ignored():
    fields, _ = mapper.enrich(_facts(**_FACTS, ChuHoSo_GioiTinh="Nam", ChuHoSo_NgaySinh="03/12/2003",
                                     VoChong_HoTen="Nguyễn Thị Mai", VoChong_SoDinhDanh="201123456"))
    values = _values(fields)
    assert values["data[ownerFullname]"] == _ORG  # không thành "Ngân Hàng Nông Nghiệp Và …"
    assert "data[ownerGender]" not in values and "data[ownerBirthday]" not in values
    assert "data[test1]" not in values and "data[test2]" not in values


def test_individual_self_submit_with_spouse():
    facts = dict(ChuHoSo_HoTen="Trần văn Bình", ChuHoSo_SoDinhDanh="045090001234", ChuHoSo_NgaySinh="02/03/1990",
                 ChuHoSo_NgayCap="25/07/2021", ChuHoSo_NoiCap="Bộ Công an",
                 ChuHoSo_NoiCuTru={"tinh": "Quảng Trị", "xa": "Phường Đông Hà", "chiTietDuoiXa": "khu phố 3"},
                 ChuHoSo_DienThoai="0912 345 678", VoChong_HoTen="LÊ THỊ HOA", VoChong_SoDinhDanh="045190005678",
                 Don_NoiDungDeNghi=_FACTS["Don_NoiDungDeNghi"], ThuaDat_SoTo="7", ThuaDat_SoThua="35",
                 ThuaDat_DiaChi={"tinh": "Quảng Trị", "xa": "Phường Đông Hà", "chiTietDuoiXa": "khu phố 3"})
    fields, warnings = mapper.enrich(_facts(**facts))
    values = _values(fields)
    assert values["data[fullname]"] == values["data[ownerFullname]"] == "Trần Văn Bình"
    assert values["data[isOwnerDossier]"] is True and values["data[isCheckPostOfficerQBH]"] is True
    assert values["data[ownerGender]"] == "Nam" and values["data[ownerBirthday]"] == "02/03/1990"
    assert values["data[phoneNumber]"] == "0912345678" and values["data[ownerAddress]"] == "Khu phố 3"
    assert (values["data[test1]"], values["data[test2]"]) == ("045190005678", "LÊ THỊ HOA")
    assert not any("tổ chức" in w for w in warnings)


def test_org_without_representative_submits_as_org():
    facts = {key: value for key, value in _FACTS.items() if not key.startswith("NguoiNop_")}
    fields, warnings = mapper.enrich(_facts(**facts))
    values = _values(fields)
    assert values["data[fullname]"] == values["data[ownerFullname]"] == _ORG
    assert values["data[isOwnerDossier]"] is True
    assert "data[birthday]" in _cleared(fields) and "data[gender]" not in values
    assert not any("CCCD của người nộp" in w for w in warnings)


def test_multi_item_noi_dung_keeps_dashes():
    text = "- Chuyển mục đích từ đất trồng cây hằng năm sang đất trồng cây lâu năm; - Diện tích 200 m2 ........"
    assert mapper.noi_dung({"Don_NoiDungDeNghi": text}) == (
        "- Chuyển mục đích từ đất trồng cây hằng năm sang đất trồng cây lâu năm; - Diện tích 200 m2")


def test_missing_phone_noi_dung_and_parcel_warn():
    facts = {key: _FACTS[key] for key in ("ChuHoSo_HoTen", "ChuHoSo_SoDinhDanh")}
    fields, warnings = mapper.enrich(_facts(**facts))
    assert "data[phoneNumber]" in {item["name"] for item in fields if item.get("markEmpty")}
    assert "data[noidungyeucaugiaiquyet]" not in _values(fields)
    assert any("số điện thoại" in w for w in warnings)
    assert any("Nội dung biến động" in w for w in warnings)
    assert any("số tờ, số thửa" in w for w in warnings)


def test_schema_fields():
    assert {"Don_NoiDungDeNghi", "NguoiNop_HoTen", "VoChong_HoTen", "ThuaDat_SoTo", "ThuaDat_SoThua", "ThuaDat_DiaChi",
            "ChuHoSo_NoiCap", "ChuHoSo_Email"} <= ALLOWED
    descs = {field["name"]: field["desc"] for field in FIELDS}
    assert "Trân trọng giới thiệu đồng chí" in descs["NguoiNop_HoTen"]
    assert "0100686174-580" in descs["ChuHoSo_SoDinhDanh"] and "04/2/1997" in descs["ChuHoSo_NgayCap"]
    assert "'112'" in descs["ThuaDat_SoThua"] and "'114'" in descs["ThuaDat_SoTo"]
    assert COMPACT_COMP_BY_NAME["ThuaDat_DiaChi"] == "x-select-area"
    assert COMPACT_COMP_BY_NAME["NguoiNop_NgayCap"] == "x-date"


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


def test_detect_by_province_domain_and_not_steal_other_procedures():
    url = "https://dichvucong.quangtri.gov.vn/vi/padsvc/apply-online/abc"
    name = "Đăng ký biến động chuyển mục đích sử dụng đất không phải xin phép cơ quan nhà nước có thẩm quyền"
    assert _detect(url, name) == _KEY
    # 1.013949 cùng cổng (giao đất, cho thuê đất, chuyển mục đích PHẢI xin phép) vẫn về entry của nó.
    assert _detect(url, "Giao đất, cho thuê đất, chuyển mục đích sử dụng đất đối với trường hợp giao đất, cho thuê đất "
                        "không đấu giá quyền sử dụng đất … gia hạn sử dụng đất khi hết thời hạn sử dụng đất") == (
        "giao-thue-chuyen-muc-dich-dat-quang-tri")
    assert _detect("https://dichvucong.danang.gov.vn/x", name) == "chuyen-muc-dich-su-dung-dat-da-nang"


def test_registry_and_ke_khai_link_province_only():
    procedure = get_procedure(_KEY)
    assert procedure["supportsSplitDocuments"] is True and procedure_province_slugs(procedure) == ["quangtri"]
    assert get_pipeline(_KEY).__module__.startswith(_MODULE + ".process")
    assert get_attach_pipeline(_KEY).__module__.startswith(_MODULE + ".attach")
    link = next(link for link in KE_KHAI_LINKS if link["key"] == _KEY)
    assert link["code"] == "1.013992" and link["label"] == procedure["label"]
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
    assert procedure["keKhaiUrl"] == link["url"] and handfree.procedure_code(procedure) == "1.013992"
    assert procedure["agencyProvinceOnly"] is True and procedure["agencyProvince"] == "Quảng Trị"
    assert procedure["bxdFlow"]["capability"] == "supportsBxdFlowQuangTri"
    assert procedure["supportsSplitDocuments"] is True
    assert field_review_registry.get(_KEY)["required"] == ()
    assert handfree.is_allowed_in_province(procedure, "quangtri")
    assert not handfree.is_allowed_in_province(procedure, "khanhhoa")
    assert handfree.get_pipeline(_KEY) is get_pipeline(_KEY)
    assert _KEY in handfree._TEN_DAY_DU_THEO_TINH["quangtri"]
    assert handfree.display_label(procedure, "quangtri") == procedure["label"]
    assert PROCEDURE_HMONG[_KEY] and PROCEDURE_HINTS[_KEY]
