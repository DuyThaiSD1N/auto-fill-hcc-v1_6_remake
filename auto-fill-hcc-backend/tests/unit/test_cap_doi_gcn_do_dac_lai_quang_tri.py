"""1.117058 Quảng Trị - Cấp đổi Giấy chứng nhận quyền sử dụng đất, quyền sở hữu tài sản gắn liền với đất — trường hợp đo
đạc xác định lại kích thước cạnh, diện tích thửa đất, ranh giới không đổi (cấp tỉnh, quy trình 05-ĐĐ-TC.CN-VPĐKĐĐ).

Hồ sơ mẫu Nhâm Đắc Đạt (file Mapping_CapDoiGCN_DoDacLai_Mau16_NhamDacDat_DVC_QuangTri_KV6 + ảnh ánh xạ đính kèm): TP1 Đơn
Mẫu 16 (đơn + hướng dẫn + Bảng 16a, 3 trang) → dòng 1, TP2 mảnh trích đo → dòng 2, TP3 Giấy chứng nhận (2 trang) → "+ Thêm
giấy tờ" tên "Bản gốc Giấy chứng nhận đã cấp"; đều "Bản chính", không tách.
"""

import asyncio
import base64
from types import SimpleNamespace

import fitz

from app.pipelines._shared import fold
from app.pipelines._shared import khanh_hoa_tach_giay_to
from app.pipelines.cap_doi_gcn_do_dac_lai_quang_tri import attach
from app.pipelines.cap_doi_gcn_do_dac_lai_quang_tri.attach import planner as dispatcher
from app.pipelines.cap_doi_gcn_do_dac_lai_quang_tri.attach.dinh_kem_khong_tach import planner
from app.pipelines.cap_doi_gcn_do_dac_lai_quang_tri.attach.dinh_kem_khong_tach.prompt import (
    SYSTEM_PROMPT as ATTACH_PROMPT,
)
from app.pipelines.cap_doi_gcn_do_dac_lai_quang_tri.process import mapper
from app.pipelines.cap_doi_gcn_do_dac_lai_quang_tri.process.prompt import EXTRA_RULES
from app.pipelines.cap_doi_gcn_do_dac_lai_quang_tri.process.schema import (
    ALLOWED,
    COMPACT_COMP_BY_NAME,
    UI_COMP_BY_NAME,
)
from app.procedures.ke_khai_links import KE_KHAI_LINKS, procedure_province_slugs
from app.procedures.registry import PROCEDURES, get_attach_pipeline, get_pipeline, get_procedure

_KEY = "cap-doi-gcn-do-dac-lai-quang-tri"
_MODULE = "app.pipelines.cap_doi_gcn_do_dac_lai_quang_tri"
_KEY_CAP_DOI = "cap-doi-gcn-quyen-su-dung-dat-quang-tri"  # 1.012783, TRÙNG tên trên cổng
_KEY_DOI_TEN = "cap-doi-gcn-va-dang-ky-bien-dong-doi-ten-quang-tri"  # 1.014366
_KEY_TAI_SAN = "cap-doi-gcn-va-dang-ky-tai-san-gan-lien-thua-dat-quang-tri"  # 1.014367
_GCN = "Bản gốc Giấy chứng nhận đã cấp"

# Cột "Tên giấy tờ" của 2 dòng thành phần hồ sơ trên cổng (ảnh ánh xạ, sheet "Mapping" Phần IV).
_ROWS = [
    "Đơn đăng ký biến động đất đai, tài sản gắn liền với đất theo Mẫu số 16 ban hành kèm theo Quyết định số "
    "59/2026/QĐ-UBND ngày 23/7/2026 của UBND tỉnh Quảng Trị",
    "Mảnh trích đo bản đồ địa chính thửa đất đối với trường hợp trích đo địa chính thửa đất mà ranh giới thửa đất không "
    "thay đổi hoặc trường hợp cấp đổi Giấy chứng nhận mà người sử dụng đất có nhu cầu đo đạc để xác định lại các cạnh, "
    "diện tích của thửa đất",
]


def _fe_row(name: str, index: int) -> int | None:
    """Như findAttachmentRowByComponent của FE: xét dòng đúng STT trước, rồi mới dò chữ."""
    def matches(row_text: str) -> bool:
        row, want = fold(row_text), fold(name)
        return row == want or want in row or row in want

    if index and matches(_ROWS[index - 1]):
        return index
    return next((stt for stt, row in enumerate(_ROWS, start=1) if matches(row)), None)


def _files(names: list[str]) -> list[dict]:
    return [{"name": name, "type": "application/pdf"} for name in names]


def _place(item: dict):
    return item.get("componentIndex") or item["componentName"]


# --------------------------------------------------------------------------------------
# ĐÍNH KÈM — KHÔNG TÁCH
# --------------------------------------------------------------------------------------
def test_sample_three_files_follow_attachment_mapping():
    """Ảnh ánh xạ: dòng 1 Đơn Mẫu 16, dòng 2 mảnh trích đo, "+ Thêm giấy tờ" Giấy chứng nhận; 3 file, đều "Bản chính"."""
    files = _files(["TP1_DonDangKyBienDong_Mau16_NhamDacDat.pdf", "TP2_ManhTrichDo_171-TD-2026_Thua142_NhamDacDat.pdf",
                    "TP3_GCN_DaCap_AT05128463_NhamDacDat.pdf"])
    attachments, warnings, _ = planner.build_plan_items(files, None, {0: ["don"], 1: ["survey"], 2: ["gcn"]})
    assert [(_place(item), item["fileIndex"], item["loaiBan"], item["documentName"]) for item in attachments] == [
        (1, 0, "Bản chính", "Đơn đăng ký biến động đất đai"),
        (2, 1, "Bản chính", "Mảnh trích đo bản đồ địa chính thửa đất"),
        (_GCN, 2, "Bản chính", _GCN),
    ]
    rows, gcn = attachments[:2], attachments[2]
    assert all(item["target"] == "attp-row" and item["untickUnplannedRows"] is True for item in rows)
    assert gcn["target"] == "add-document-dialog" and gcn["needsAddComponent"] is True
    assert gcn["fallbackComponentName"] == planner._ROWS[1]
    assert warnings == []


def test_identity_and_authorization_go_to_add_document():
    attachments, warnings, _ = planner.build_plan_items(
        _files(["don.pdf", "td.pdf", "gcn.pdf", "cccd.pdf", "uq.pdf"]), None,
        {0: ["don"], 1: ["survey"], 2: ["gcn"], 3: ["identity"], 4: ["authorization"]})
    assert [(item["fileIndex"], _place(item), item["loaiBan"]) for item in attachments] == [
        (0, 1, "Bản chính"), (1, 2, "Bản chính"), (2, _GCN, "Bản chính"),
        (3, "Bản phô tô căn cước công dân", "Bản sao"), (4, "Văn bản ủy quyền", "Bản chính")]
    assert warnings == []


def test_whole_bundle_goes_to_both_rows_and_keeps_name():
    """Tệp trọn bộ chứa đủ giấy: nguyên tệp vào dòng 1 và 2 (Giấy chứng nhận đã nằm trong file chung), giữ tên gốc."""
    attachments, warnings, _ = planner.build_plan_items(
        _files(["HoSo_TronBo.pdf"]), None, {0: ["don", "survey", "gcn"]})
    assert [(_place(item), item["documentName"]) for item in attachments] == [
        (1, "HoSo_TronBo.pdf"), (2, "HoSo_TronBo.pdf")]
    assert len(warnings) == 1 and "dòng 1, dòng 2" in warnings[0]


def test_unknown_goes_to_don_row_and_missing_documents_warn():
    attachments, warnings, _ = planner.build_plan_items(_files(["la.pdf"]), None, {0: ["other"]})
    assert [(item["componentIndex"], item["documentName"]) for item in attachments] == [(1, "la")]
    assert "la.pdf" in warnings[0]
    assert any("dòng 1" in text and "Mẫu số 16" in text for text in warnings)
    assert any("dòng 2" in text and "Mảnh trích đo" in text for text in warnings)
    assert any("Thêm giấy tờ" in text and _GCN in text for text in warnings)


def test_synonyms():
    assert planner.doc_types(["don_bien_dong", "Bảng 16a", "manh_trich_do", "giay_chung_nhan", "cccd", "uy_quyen",
                              "xyz"]) == ["don", "survey", "gcn", "identity", "authorization", "other"]


def test_component_names_resolve_to_their_own_row_on_fe():
    for stt, name in planner._ROWS.items():
        assert _fe_row(name, stt) == stt


def test_attach_prompt_lists_every_type_and_ignores_names_listed_in_don():
    for doc_type in planner._ALLOWED:
        assert f"- {doc_type}:" in ATTACH_PROMPT, doc_type
    assert "Bảng 16a" in ATTACH_PROMPT and "NHẮC TÊN" in ATTACH_PROMPT and "Mẫu số 16" in ATTACH_PROMPT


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


def test_split_sample_bundle_each_document_to_its_place_without_missing_pages(monkeypatch):
    """Tệp trọn bộ 6 trang như file mẫu: Đơn tr.1–3 (đơn, hướng dẫn, Bảng 16a), mảnh trích đo tr.4, Giấy chứng nhận tr.5–6
    → dòng 1, dòng 2, "+ Thêm giấy tờ"; đủ 6 trang, không trang nào thừa."""
    from app.services import ocr

    text = "\n".join(f"───── Trang {n}/6 ─────\nnội dung trang {n}" for n in range(1, 7))

    async def fake_ocr(files):
        return [{"name": item["name"], "type": item["type"], "text": text} for item in files]

    async def fake_segment(pages_by_file):
        return {0: [(0, "Đơn đăng ký biến động Mẫu số 16"), (3, "Mảnh trích đo 171/TĐ-2026"),
                    (4, "Giấy chứng nhận AT 05128463")]}

    async def fake_classify_ocr(files):
        return [{"name": item["name"], "text": "ocr"} for item in files]

    async def fake_classify(documents, titles=None):
        types = {0: ["don"], 1: ["survey"], 2: ["gcn"]}
        return {item["index"]: types[item["index"]] for item in documents}

    monkeypatch.setattr(ocr, "ocr_per_file", fake_ocr)
    monkeypatch.setattr(khanh_hoa_tach_giay_to, "_segment", fake_segment)
    monkeypatch.setattr(planner, "_ocr_for_classify", fake_classify_ocr)
    monkeypatch.setattr(planner, "_classify_with_llm", fake_classify)
    files = [SimpleNamespace(name="HoSo_CapDoiGCN_DoDacLai_Mau16_NhamDacDat_TronBo.pdf", type="application/pdf",
                             dataUrl=_pdf_data_url(6), role="ho_so")]

    result = asyncio.run(attach.plan(files, {"splitDocuments": True}))

    assert [(_place(item), item["sourceSegments"]) for item in result["attachments"]] == [
        (1, [{"fileIndex": 0, "pageIndexes": [0, 1, 2]}]),
        (2, [{"fileIndex": 0, "pageIndexes": [3]}]),
        (_GCN, [{"fileIndex": 0, "pageIndexes": [4, 5]}]),
    ]
    pages = sorted(p for item in result["attachments"] for seg in item["sourceSegments"] for p in seg["pageIndexes"])
    assert pages == list(range(6))


def test_split_failure_falls_back_to_whole_file(monkeypatch):
    from app.services import ocr

    async def fake_ocr(files):
        return [{"name": item["name"], "type": item["type"], "text": "ocr"} for item in files]

    async def broken_segment(pages_by_file):
        raise ValueError("JSON hỏng")

    async def fake_classify(documents, titles=None):
        return {0: ["survey"]}

    monkeypatch.setattr(ocr, "ocr_per_file", fake_ocr)
    monkeypatch.setattr(khanh_hoa_tach_giay_to, "_segment", broken_segment)
    monkeypatch.setattr(planner, "_ocr_for_classify", fake_ocr)
    monkeypatch.setattr(planner, "_classify_with_llm", fake_classify)
    files = [SimpleNamespace(name="TP2.pdf", type="application/pdf", dataUrl=_pdf_data_url(1), role="ho_so")]

    result = asyncio.run(attach.plan(files, {"splitDocuments": True}))

    assert [(item["componentIndex"], "sourceSegments" in item) for item in result["attachments"]] == [(2, False)]
    assert result["errors"][0].startswith("Tách giấy tờ: JSON hỏng")


# --------------------------------------------------------------------------------------
# ĐIỀN — hồ sơ mẫu Nhâm Đắc Đạt (sheet "Mapping", cột "Dữ liệu mẫu")
# --------------------------------------------------------------------------------------
_HOME = {"tinh": "Tỉnh Hưng Yên", "xa": "Xã Đông Quan", "chiTietDuoiXa": "Thôn Trưng Trắc B"}
_NOI_DUNG = (
    "Đề nghị cấp đổi Giấy chứng nhận do có nhu cầu đo đạc xác định lại kích thước các cạnh, diện tích thửa đất số 142, tờ "
    "bản đồ số 28, Tổ dân phố 5, phường Đồng Hới, tỉnh Quảng Trị; Giấy chứng nhận đã cấp có số seri AT 05128463, số vào sổ "
    "VP.05317, do Văn phòng đăng ký đất đai tỉnh Quảng Bình cấp ngày 14/03/2025. Ranh giới thửa đất không thay đổi; diện "
    "tích theo Giấy chứng nhận 150,0 m², theo Mảnh trích đo số 171/TĐ-2026 ngày 02/12/2026 là 151,4 m². Có nhu cầu cấp mới "
    "Giấy chứng nhận."
)
_FACTS = dict(
    ChuHoSo_HoTen="NHÂM ĐẮC ĐẠT",
    ChuHoSo_NgaySinh="03/12/2003",
    ChuHoSo_GioiTinh="Nam",
    ChuHoSo_SoDinhDanh="034203010212",
    ChuHoSo_NgayCap="01/07/2026",
    ChuHoSo_NoiCap="Cục Cảnh sát đăng ký, quản lý cư trú và dữ liệu quốc gia về dân cư",
    ChuHoSo_NoiCuTru=_HOME,
    ChuHoSo_DienThoai="0386 203 212",
    ChuHoSo_Email="nhamdacdat.vt@gmail.com",
    Don_NoiDungDeNghi=_NOI_DUNG,
    ThuaDat_SoThua="142",
    ThuaDat_SoTo="28",
)


def _facts(**values) -> list[dict]:
    return [{"name": name, "value": value} for name, value in values.items()]


def _values(fields: list[dict]) -> dict:
    return {item["name"]: item["value"] for item in fields if not item.get("clear")}


def test_sample_self_submit_fills_like_mapping():
    fields, warnings = mapper.enrich(_facts(**_FACTS))
    values = _values(fields)
    for prefix in ("", "owner"):
        def key(name: str, prefix: str = prefix) -> str:
            return f"data[{prefix}{name[:1].upper() + name[1:] if prefix else name}]"

        assert values[key("identityNumber")] == "034203010212"
        assert values[key("identityDate")] == "01/07/2026"
        assert values[key("identityAgency")]
        assert values[key("fullname")] == "NHÂM ĐẮC ĐẠT"
        assert values[key("birthday")] == "03/12/2003"
        assert values[key("gender")] == "Nam"
        assert values[key("email")] == "nhamdacdat.vt@gmail.com"
        assert values[key("phoneNumber")] == "0386203212"
    # Địa chỉ MỚI (Hưng Yên) theo CCCD / Đơn, không phải địa chỉ cũ Thái Bình trên Giấy chứng nhận.
    assert values["data[address]"] == values["data[ownerAddress]"] == "Thôn Trưng Trắc B"
    assert values["data[province]"] == values["data[province1]"] == "Tỉnh Hưng Yên"
    assert values["data[district]"] == values["data[district1]"] == "Xã Đông Quan"
    assert values["data[isOwnerDossier]"] is True and values["data[isCheckPostOfficerQBH]"] is True
    assert values["data[noidungyeucaugiaiquyet]"] == _NOI_DUNG
    # Form không có khối eform vợ/chồng + thửa đất.
    assert not {"data[test1]", "data[test2]", "data[diaChiThuaDat]", "data[test4]", "data[test5]"} & {
        item["name"] for item in fields}
    assert set(values) <= set(UI_COMP_BY_NAME)
    assert warnings == []


def test_handwritten_name_and_address_case():
    fields, _ = mapper.enrich(_facts(**{**_FACTS, "ChuHoSo_HoTen": "nhâm đắc đạt",
                                        "ChuHoSo_NoiCuTru": {**_HOME, "chiTietDuoiXa": "thôn Trưng Trắc B"}}))
    values = _values(fields)
    assert values["data[fullname]"] == values["data[ownerFullname]"] == "Nhâm Đắc Đạt"
    assert values["data[address]"] == values["data[ownerAddress]"] == "Thôn Trưng Trắc B"


def test_missing_request_paragraph_falls_back_and_warns():
    fields, warnings = mapper.enrich(_facts(ThuaDat_SoThua="142", ThuaDat_SoTo="28"))
    values = _values(fields)
    assert values["data[noidungyeucaugiaiquyet]"] == (
        "Đề nghị cấp đổi Giấy chứng nhận do có nhu cầu đo đạc xác định lại kích thước các cạnh, diện tích thửa đất số "
        "142, tờ bản đồ số 28")
    assert any("mục I Đơn đăng ký biến động Mẫu số 16" in text for text in warnings)
    assert any("Nội dung biến động" in text for text in warnings)
    assert any("điện thoại" in text for text in warnings)
    marked = {item["name"] for item in fields if item.get("markEmpty")}
    assert {"data[identityNumber]", "data[fullname]", "data[phoneNumber]"} <= marked


def test_schema_fields_and_prompt():
    assert {"Don_NoiDungDeNghi", "ChuHoSo_Email", "ThuaDat_SoThua", "ThuaDat_SoTo"} <= ALLOWED
    assert not {"VoChong_HoTen", "VoChong_SoDinhDanh", "ThuaDat_DiaChi"} & ALLOWED
    assert COMPACT_COMP_BY_NAME["ChuHoSo_NoiCuTru"] == "x-select-area"
    assert COMPACT_COMP_BY_NAME["ChuHoSo_NgayCap"] == "x-date"
    assert set(UI_COMP_BY_NAME) == {
        "data[identityNumber]", "data[identityDate]", "data[identityAgency]", "data[fullname]", "data[birthday]",
        "data[gender]", "data[email]", "data[phoneNumber]", "data[address]", "data[province]", "data[district]",
        "data[isOwnerDossier]", "data[isCheckPostOfficerQBH]", "data[ownerIdentityNumber]", "data[ownerIdentityDate]",
        "data[ownerIdentityAgency]", "data[ownerFullname]", "data[ownerBirthday]", "data[ownerGender]",
        "data[ownerEmail]", "data[ownerPhoneNumber]", "data[ownerAddress]", "data[province1]", "data[district1]",
        "data[noidungyeucaugiaiquyet]",
    }
    assert "Mẫu số" in EXTRA_RULES and "16" in EXTRA_RULES and "Thái Bình" in EXTRA_RULES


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


def test_detect_not_swapped_with_same_name_1012783():
    url = "https://dichvucong.quangtri.gov.vn/vi/padsvc/apply-online/abc"
    # Đầu trang thật (ảnh ánh xạ): tên thủ tục + quy trình 05-ĐĐ-TC.CN-VPĐKĐĐ.
    page = (
        "(Quảng Trị) Cấp đổi Giấy chứng nhận quyền sử dụng đất, quyền sở hữu tài sản gắn liền với đất Chi nhánh Văn phòng "
        "Đăng ký đất đai khu vực VI Quy trình: Quyết định 4231/QĐ-UBND ngày 05/10/2026-05-ĐĐ-TC.CN-VPĐKĐĐ-TH2B-Miền núi-CN6-"
        "Cấp đổi Giấy chứng nhận quyền sử dụng đất, quyền sở hữu tài sản gắn liền với đất (trường hợp cấp đổi GCN do thay đổi "
        "kích thước cạnh, diện tích, số hiệu của thửa đất do đo đạc lập bản đồ địa chính, trích đo địa chính thửa đất mà "
        "ranh giới thửa đất không thay đổi)"
    )
    assert _detect(url, page) == _KEY
    # Trang 1.012783 (chỉ có tên chung), 1.014366, 1.014367 vẫn nhận đúng bản đó.
    assert _detect(url, "(Quảng Trị) Cấp đổi Giấy chứng nhận quyền sử dụng đất, quyền sở hữu tài sản gắn liền với "
                        "đất") == _KEY_CAP_DOI
    for other in (_KEY_DOI_TEN, _KEY_TAI_SAN):
        assert _detect(url, get_procedure(other)["label"].removeprefix("Quảng Trị - ")) == other
    assert _detect("https://dichvucong.khanhhoa.gov.vn/vi/padsvc/apply-online/abc", page) != _KEY


def test_registry_and_ke_khai_link_province_only():
    procedure = get_procedure(_KEY)
    assert procedure["supportsSplitDocuments"] is True and procedure["hasAttachmentStep"] is True
    assert procedure_province_slugs(procedure) == ["quangtri"]
    assert get_pipeline(_KEY).__module__.startswith(_MODULE + ".process")
    assert get_attach_pipeline(_KEY).__module__.startswith(_MODULE + ".attach")
    links = [link for link in KE_KHAI_LINKS if link["key"] == _KEY]
    assert len(links) == 1 and links[0]["code"] == "1.117058" and links[0]["label"] == procedure["label"]
    assert links[0]["url"] == "https://dichvucong.gov.vn/thu-tuc-hanh-chinh/01a0cd34-ec40-778f-951e-1e7ff181dac5"
    assert links[0]["provinceOnlyAgency"] is True and links[0]["agencySoToggle"] == "quangtri"


def test_dashboard_category_dat_dai():
    from app.dashboard.categories import BY_CODE

    assert BY_CODE["1.117058"] == "nong-nghiep-moi-truong"


def test_tro_ly_chi_tai_khoan_quang_tri_chon_tinh_dung_pipeline_loi():
    from app.channels.handfree import procedure_registry as handfree
    from app.channels.handfree.chat.field_review import registry as field_review_registry
    from app.channels.handfree.chat.procedure_picker.prompt import PROCEDURE_HINTS
    from app.channels.handfree.chat.script_mong import PROCEDURE_HMONG

    procedure = handfree.get_procedure(_KEY)
    core = get_procedure(_KEY)
    link = next(link for link in KE_KHAI_LINKS if link["key"] == _KEY)
    assert "Quảng Trị - " + procedure["label"] == core["label"] and procedure["detect"] == core["detect"]
    assert procedure["keKhaiUrl"] == link["url"] and handfree.procedure_code(procedure) == "1.117058"
    assert procedure["agencyProvinceOnly"] is True and procedure["agencyProvince"] == "Quảng Trị"
    assert procedure["bxdFlow"]["capability"] == "supportsBxdFlowQuangTri"
    assert procedure["supportsSplitDocuments"] is True
    assert field_review_registry.get(_KEY)["required"] == ()
    assert handfree.is_allowed_in_province(procedure, "quangtri")
    assert not handfree.is_allowed_in_province(procedure, "khanhhoa")
    assert handfree.get_pipeline(_KEY) is get_pipeline(_KEY)
    assert handfree.get_attach_pipeline(_KEY) is get_attach_pipeline(_KEY)
    assert PROCEDURE_HMONG[_KEY] and PROCEDURE_HINTS[_KEY]
    assert _KEY in handfree._TEN_DAY_DU_THEO_TINH["quangtri"]
    assert handfree.display_label(procedure, "quangtri") == procedure["label"]
    assert handfree.display_label(procedure, "khanhhoa") == procedure["shortLabel"]
    toggle = procedure["agencySoToggle"]
    assert toggle["accountProvince"] == "quangtri"
    assert toggle["so"]["agencyCardIncludesByWard"] == handfree._QT_THE_CHI_NHANH_THEO_XA
