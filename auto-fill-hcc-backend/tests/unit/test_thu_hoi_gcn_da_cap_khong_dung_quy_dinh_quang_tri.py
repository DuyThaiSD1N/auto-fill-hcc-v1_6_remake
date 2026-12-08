"""1.012791 Quảng Trị - Thu hồi GCN đã cấp không đúng quy định (người SDĐ phát hiện) và cấp lại GCN — cấp tỉnh.

Hồ sơ mẫu Nhâm Đắc Đạt (file Mapping_ThuHoiGCN_KienNghi_NhamDacDat_DVC_QuangTri_KV6 + ảnh ánh xạ đính kèm bước 2): TP1
Giấy chứng nhận (2 trang) → dòng 1; TP2 Văn bản kiến nghị tr.1–2 + Mảnh trích đo tr.3 + Biên bản ranh giới tr.4 → dòng 2
(đính chung một tệp); "+ Thêm giấy tờ" không dùng.
"""

import asyncio
import base64
from types import SimpleNamespace

import fitz

from app.pipelines._shared import fold
from app.pipelines._shared import khanh_hoa_tach_giay_to
from app.pipelines.thu_hoi_gcn_da_cap_khong_dung_quy_dinh_quang_tri import attach
from app.pipelines.thu_hoi_gcn_da_cap_khong_dung_quy_dinh_quang_tri.attach import planner as dispatcher
from app.pipelines.thu_hoi_gcn_da_cap_khong_dung_quy_dinh_quang_tri.attach.dinh_kem_khong_tach import planner
from app.pipelines.thu_hoi_gcn_da_cap_khong_dung_quy_dinh_quang_tri.attach.dinh_kem_khong_tach.prompt import (
    SYSTEM_PROMPT as ATTACH_PROMPT,
)
from app.pipelines.thu_hoi_gcn_da_cap_khong_dung_quy_dinh_quang_tri.process import mapper
from app.pipelines.thu_hoi_gcn_da_cap_khong_dung_quy_dinh_quang_tri.process.schema import (
    ALLOWED,
    COMPACT_COMP_BY_NAME,
    UI_COMP_BY_NAME,
)
from app.procedures.ke_khai_links import KE_KHAI_LINKS, procedure_province_slugs
from app.procedures.registry import PROCEDURES, get_attach_pipeline, get_pipeline, get_procedure

_KEY = "thu-hoi-gcn-da-cap-khong-dung-quy-dinh-quang-tri"
_MODULE = "app.pipelines.thu_hoi_gcn_da_cap_khong_dung_quy_dinh_quang_tri"
_KEY_CAP_XA = "thu-hoi-gcn-cap-lan-dau-khong-dung-quy-dinh-quang-tri"  # 1.012818, bảng 2 dòng thứ tự ngược

# Cột "Tên giấy tờ" của 2 dòng thành phần hồ sơ trên cổng (ảnh ánh xạ, file mapping Phần V).
_ROWS = [
    "(2) Giấy chứng nhận đã cấp (bản gốc).",
    "(1) Văn bản kiến nghị việc cấp Giấy chứng nhận không đúng quy định của pháp luật đất đai (bản chính)",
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
    """Ảnh ánh xạ: TP1 Giấy chứng nhận → dòng 1, TP2 (văn bản kiến nghị + trích đo + biên bản, một tệp) → dòng 2, cả hai
    "1 Bản chính", mỗi tệp đính đúng một lần, không qua "+ Thêm giấy tờ"."""
    files = _files(["TP1_GCN_DaCap_BanGoc_NhamDacDat.pdf", "TP2_VanBanKienNghi_ThuHoiGCN_NhamDacDat.pdf"])
    attachments, warnings, _ = planner.build_plan_items(files, None,
                                                        {0: ["gcn"], 1: ["kien_nghi", "trich_do", "bien_ban"]})
    assert [(item["fileIndex"], item["componentIndex"], item["loaiBan"]) for item in attachments] == [
        (0, 1, "Bản chính"), (1, 2, "Bản chính")]
    assert all(item["target"] == "attp-row" and item["untickUnplannedRows"] is True for item in attachments)
    assert attachments[0]["documentName"] == "Giấy chứng nhận quyền sử dụng đất đã cấp"
    # Tệp gộp văn bản kiến nghị + chứng cứ chỉ có một chỗ (dòng 2) → giữ tên gốc, không cảnh báo gộp.
    assert attachments[1]["documentName"] == "TP2_VanBanKienNghi_ThuHoiGCN_NhamDacDat.pdf"
    assert warnings == []


def test_evidence_files_go_with_petition_to_row_two():
    files = _files(["kien-nghi.pdf", "trich-do.pdf", "bien-ban.pdf", "xac-nhan.pdf", "gcn.jpg"])
    attachments, warnings, _ = planner.build_plan_items(
        files, None, {0: ["kien_nghi"], 1: ["trich_do"], 2: ["bien_ban"], 3: ["chung_cu"], 4: ["gcn"]})
    assert [(item["fileIndex"], item["componentIndex"]) for item in attachments] == [
        (4, 1), (0, 2), (1, 2), (2, 2), (3, 2)]
    assert {item["loaiBan"] for item in attachments} == {"Bản chính"}  # một radio loại bản cho cả dòng 2
    assert [item["documentName"] for item in attachments[2:4]] == [
        "Mảnh trích đo địa chính thửa đất", "Biên bản xác định ranh giới mốc giới thửa đất"]
    assert warnings == []


def test_identity_and_authorization_go_through_add_document_with_row_two_fallback():
    attachments, _, _ = planner.build_plan_items(_files(["gcn.pdf", "kn.pdf", "cccd.pdf", "uq.pdf"]), None,
                                                 {0: ["gcn"], 1: ["kien_nghi"], 2: ["identity"], 3: ["authorization"]})
    added = [item for item in attachments if item["target"] == "add-document-dialog"]
    assert [(item["componentName"], item["loaiBan"]) for item in added] == [
        ("Căn cước công dân", "Bản sao"), ("Văn bản ủy quyền", "Bản chính")]
    assert all(item["fallbackComponentName"] == planner._ROWS[2] for item in added)


def test_whole_bundle_goes_to_both_rows_and_keeps_name():
    """Tệp trọn bộ (văn bản kiến nghị, trích đo, biên bản, Giấy chứng nhận) khi tắt tách → nguyên tệp vào dòng 1 và 2."""
    attachments, warnings, _ = planner.build_plan_items(_files(["HoSo_TronBo.pdf"]), None,
                                                        {0: ["kien_nghi", "trich_do", "bien_ban", "gcn"]})
    assert [(item["componentIndex"], item["documentName"]) for item in attachments] == [
        (1, "HoSo_TronBo.pdf"), (2, "HoSo_TronBo.pdf")]
    assert len(warnings) == 1 and "dòng 2, dòng 1" in warnings[0]


def test_unknown_goes_to_row_two_and_missing_documents_warn():
    attachments, warnings, _ = planner.build_plan_items(_files(["la.pdf"]), None, {0: ["other"]})
    assert [(item["componentIndex"], item["documentName"]) for item in attachments] == [(2, "la")]
    assert "la.pdf" in warnings[0]
    assert any("dòng 1" in text and "Giấy chứng nhận" in text for text in warnings)
    assert any("dòng 2" in text and "Văn bản kiến nghị" in text for text in warnings)


def test_old_doc_type_name_still_routes_to_petition_row():
    assert planner.doc_types(["don_de_nghi", "GCN"]) == ["kien_nghi", "gcn"]


def test_component_names_resolve_to_their_own_row_on_fe():
    for stt, name in planner._ROWS.items():
        assert [index for index, row in enumerate(_ROWS, start=1) if _fe_matches(row, name)] == [stt]


def test_attach_prompt_lists_every_type():
    for doc_type in planner._ALLOWED:
        assert f"- {doc_type}:" in ATTACH_PROMPT, doc_type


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


def test_split_sample_bundle_each_document_to_its_row_without_missing_pages(monkeypatch):
    """Tệp trọn bộ 6 trang như file mẫu: kiến nghị tr.1–2, trích đo tr.3, biên bản tr.4 → dòng 2 (mỗi giấy một tệp),
    Giấy chứng nhận tr.5–6 → dòng 1; đủ 6 trang, không trang nào thừa ra "Giấy tờ khác"."""
    from app.services import ocr

    text = "\n".join(f"───── Trang {n}/6 ─────\nnội dung trang {n}" for n in range(1, 7))

    async def fake_ocr(files):
        return [{"name": item["name"], "type": item["type"], "text": text} for item in files]

    async def fake_segment(pages_by_file):
        return {0: [(0, "Văn bản kiến nghị"), (2, "Mảnh trích đo địa chính"), (3, "Biên bản xác định ranh giới"),
                    (4, "Giấy chứng nhận AQ 03417529")]}

    async def fake_classify_ocr(files):
        return [{"name": item["name"], "text": "ocr"} for item in files]

    async def fake_classify(documents, titles=None):
        types = {0: ["kien_nghi"], 1: ["trich_do"], 2: ["bien_ban"], 3: ["gcn"]}
        return {item["index"]: types[item["index"]] for item in documents}

    monkeypatch.setattr(ocr, "ocr_per_file", fake_ocr)
    monkeypatch.setattr(khanh_hoa_tach_giay_to, "_segment", fake_segment)
    monkeypatch.setattr(planner, "_ocr_for_classify", fake_classify_ocr)
    monkeypatch.setattr(planner, "_classify_with_llm", fake_classify)
    files = [SimpleNamespace(name="HoSo_ThuHoiGCN_NhamDacDat_TronBo.pdf", type="application/pdf",
                             dataUrl=_pdf_data_url(6), role="ho_so")]

    result = asyncio.run(attach.plan(files, {"splitDocuments": True}))

    assert [(item["componentIndex"], item["sourceSegments"]) for item in result["attachments"]] == [
        (1, [{"fileIndex": 0, "pageIndexes": [4, 5]}]),
        (2, [{"fileIndex": 0, "pageIndexes": [0, 1]}]),
        (2, [{"fileIndex": 0, "pageIndexes": [2]}]),
        (2, [{"fileIndex": 0, "pageIndexes": [3]}]),
    ]
    pages = sorted(p for item in result["attachments"] for seg in item["sourceSegments"] for p in seg["pageIndexes"])
    assert pages == list(range(6))
    assert not any("Giấy tờ khác" in text for text in result["errors"])


def test_split_failure_falls_back_to_whole_file(monkeypatch):
    from app.services import ocr

    async def fake_ocr(files):
        return [{"name": item["name"], "type": item["type"], "text": "ocr"} for item in files]

    async def broken_segment(pages_by_file):
        raise ValueError("JSON hỏng")

    async def fake_classify(documents, titles=None):
        return {0: ["kien_nghi", "gcn"]}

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
# ĐIỀN — hồ sơ mẫu Nhâm Đắc Đạt (sheet "Mapping eform", cột "Dữ liệu mẫu")
# --------------------------------------------------------------------------------------
_HOME = {"tinh": "Tỉnh Hưng Yên", "xa": "Xã Đông Quan", "chiTietDuoiXa": "Thôn Trưng Trắc B"}
_DE_NGHI = (
    "Xem xét, kiểm tra, xác minh và thực hiện thu hồi Giấy chứng nhận số phát hành AQ 03417529, số vào sổ cấp GCN "
    "DH.04782 đã cấp không đúng quy định của pháp luật đất đai và cấp lại Giấy chứng nhận theo đúng ranh giới, diện tích "
    "thực tế 172,2 m² (đất ở tại đô thị 120,0 m²; đất trồng cây lâu năm 52,2 m²) đối với thửa đất số 215, tờ bản đồ số "
    "32 nêu trên, đảm bảo quyền và lợi ích hợp pháp của người sử dụng đất và của chủ sử dụng thửa đất liền kề."
)
_FACTS = dict(
    ChuHoSo_HoTen="NHÂM ĐẮC ĐẠT",
    ChuHoSo_NgaySinh="03/12/2003",
    ChuHoSo_GioiTinh="Nam",
    ChuHoSo_SoDinhDanh="034203010212",
    ChuHoSo_NgayCap="01/07/2026",
    ChuHoSo_NoiCap="Cục Cảnh sát đăng ký, quản lý cư trú và dữ liệu quốc gia về dân cư – Bộ Công an",
    ChuHoSo_NoiCuTru=_HOME,
    ChuHoSo_DienThoai="0386 203 212",
    ChuHoSo_Email="nhamdacdat.vt@gmail.com",
    Don_NoiDungDeNghi=_DE_NGHI,
    ThuaDat_SoThua="215",
    ThuaDat_SoTo="32",
    ThuaDat_DiaChi="Tổ dân phố Nam Lý 3, phường Đồng Hới, tỉnh Quảng Trị",
    ThuaDat_DiaChiTrenGcn="Tổ dân phố 7, phường Nam Lý, thành phố Đồng Hới, tỉnh Quảng Bình",
)


def _facts(**values) -> list[dict]:
    return [{"name": name, "value": value} for name, value in values.items()]


def _values(fields: list[dict]) -> dict:
    return {item["name"]: item["value"] for item in fields if not item.get("clear")}


def test_sample_self_submit_fills_like_mapping():
    fields, warnings = mapper.enrich(_facts(**_FACTS))
    values = _values(fields)
    # Phần I người nộp = Phần II chủ hồ sơ (tự nộp, không ủy quyền).
    for prefix in ("", "owner"):
        def key(name: str, prefix: str = prefix) -> str:
            return f"data[{prefix}{name[:1].upper() + name[1:] if prefix else name}]"

        assert values[key("identityNumber")] == "034203010212"
        assert values[key("identityDate")] == "01/07/2026"
        assert values[key("fullname")] == "NHÂM ĐẮC ĐẠT"
        assert values[key("birthday")] == "03/12/2003"
        assert values[key("gender")] == "Nam"
        assert values[key("email")] == "nhamdacdat.vt@gmail.com"
        assert values[key("phoneNumber")] == "0386203212"
    assert values["data[address]"] == values["data[ownerAddress]"] == "Thôn Trưng Trắc B"
    assert values["data[province]"] == values["data[province1]"] == "Tỉnh Hưng Yên"
    assert values["data[district]"] == values["data[district1]"] == "Xã Đông Quan"
    assert values["data[isOwnerDossier]"] is True and values["data[isCheckPostOfficerQBH]"] is True
    # Phần III: nguyên văn mục 4 "Đề nghị cơ quan có thẩm quyền".
    assert values["data[noidungyeucaugiaiquyet]"] == _DE_NGHI
    # Phần IV: không có vợ/chồng → để trống; địa chỉ thửa theo địa danh mới; số tờ / số thửa.
    assert "data[test1]" not in values and "data[test2]" not in values
    assert values["data[diaChiThuaDat]"] == "Tổ dân phố Nam Lý 3, phường Đồng Hới, tỉnh Quảng Trị"
    assert (values["data[test4]"], values["data[test5]"]) == ("32", "215")
    assert warnings == []


def test_parcel_address_prefers_new_place_names():
    def dia_chi(**facts) -> str:
        return _values(mapper.enrich(_facts(ChuHoSo_HoTen="A", **facts))[0])["data[diaChiThuaDat]"]

    # Văn bản kiến nghị ghi kèm địa chỉ trên Giấy chứng nhận trong ngoặc → bỏ phần ngoặc.
    assert dia_chi(ThuaDat_DiaChi="Tổ dân phố Nam Lý 3, phường Đồng Hới, tỉnh Quảng Trị (địa chỉ ghi trên Giấy chứng "
                   "nhận: Tổ dân phố 7, phường Nam Lý, thành phố Đồng Hới, tỉnh Quảng Bình).") == (
        "Tổ dân phố Nam Lý 3, phường Đồng Hới, tỉnh Quảng Trị")
    # "A (nay là B)" → B.
    assert dia_chi(ThuaDat_DiaChi="Tổ 7, phường Nam Lý, thành phố Đồng Hới (nay là Tổ dân phố Nam Lý 3, phường Đồng "
                   "Hới, tỉnh Quảng Trị)") == "Tổ dân phố Nam Lý 3, phường Đồng Hới, tỉnh Quảng Trị"
    # Chỉ có Giấy chứng nhận → nguyên văn địa chỉ trên đó.
    assert dia_chi(ThuaDat_DiaChiTrenGcn="Tổ dân phố 7, phường Nam Lý, thành phố Đồng Hới, tỉnh Quảng Bình.") == (
        "Tổ dân phố 7, phường Nam Lý, thành phố Đồng Hới, tỉnh Quảng Bình")


def test_spouse_on_certificate_fills_eform_block():
    fields, _ = mapper.enrich(_facts(**_FACTS, VoChong_HoTen="Lê Thị Hoa", VoChong_SoDinhDanh="060 123 456"))
    values = _values(fields)
    assert (values["data[test1]"], values["data[test2]"]) == ("060123456", "Lê Thị Hoa")


def test_authorized_submitter_in_part_one_owner_in_part_two():
    fields, warnings = mapper.enrich(_facts(**_FACTS, NguoiNop_HoTen="Trần Văn Bình", NguoiNop_SoDinhDanh="044090001234"))
    values = _values(fields)
    assert values["data[fullname]"] == "Trần Văn Bình" and values["data[ownerFullname]"] == "NHÂM ĐẮC ĐẠT"
    assert values["data[isOwnerDossier]"] is False
    # Giấy ủy quyền không ghi số của bên được ủy quyền → không mượn số chủ hồ sơ, ô bắt buộc tô đỏ.
    assert "data[phoneNumber]" not in values
    assert any("Điện thoại liên hệ" in text for text in warnings)


def test_missing_request_paragraph_falls_back_to_procedure_name():
    fields, warnings = mapper.enrich(_facts(ThuaDat_SoThua="215", ThuaDat_SoTo="32"))
    values = _values(fields)
    assert values["data[noidungyeucaugiaiquyet]"] == (
        "Đề nghị thu hồi Giấy chứng nhận đã cấp không đúng quy định của pháp luật đất đai và cấp lại Giấy chứng nhận – "
        "thửa đất số 215, tờ bản đồ số 32")
    assert warnings and "người ký Văn bản kiến nghị" in warnings[0]
    # Thiếu nguồn → xoá ô cổng đổ sẵn theo tài khoản, ô bắt buộc tô đỏ.
    marked = {item["name"] for item in fields if item.get("markEmpty")}
    assert {"data[identityNumber]", "data[fullname]", "data[phoneNumber]"} <= marked


def test_schema_fields():
    assert {"Don_NoiDungDeNghi", "ThuaDat_DiaChi", "ThuaDat_DiaChiTrenGcn", "VoChong_HoTen", "ChuHoSo_Email"} <= ALLOWED
    assert COMPACT_COMP_BY_NAME["ThuaDat_DiaChi"] == COMPACT_COMP_BY_NAME["ThuaDat_DiaChiTrenGcn"] == "x-input"
    assert COMPACT_COMP_BY_NAME["ChuHoSo_NoiCuTru"] == "x-select-area"
    # Tập data[...] của sheet "Mapping eform" (trừ ô giữ mặc định / hệ thống tự gán).
    mapping_keys = {
        "data[identityNumber]", "data[identityDate]", "data[identityAgency]", "data[fullname]", "data[birthday]",
        "data[gender]", "data[email]", "data[phoneNumber]", "data[address]", "data[province]", "data[district]",
        "data[isOwnerDossier]", "data[isCheckPostOfficerQBH]", "data[ownerIdentityNumber]", "data[ownerIdentityDate]",
        "data[ownerIdentityAgency]", "data[ownerFullname]", "data[ownerBirthday]", "data[ownerGender]",
        "data[ownerEmail]", "data[ownerPhoneNumber]", "data[ownerAddress]", "data[province1]", "data[district1]",
        "data[noidungyeucaugiaiquyet]", "data[test1]", "data[test2]", "data[diaChiThuaDat]", "data[test4]",
        "data[test5]",
    }
    assert set(UI_COMP_BY_NAME) == mapping_keys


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


def test_detect_by_province_domain_and_not_swapped_with_cap_lan_dau():
    url = "https://dichvucong.quangtri.gov.vn/vi/padsvc/apply-online/abc"
    title = get_procedure(_KEY)["label"].removeprefix("Quảng Trị - ")
    assert _detect(url, title) == _KEY
    assert _detect("https://dichvucong.laocai.gov.vn/vi/padsvc/apply-online/abc", title) != _KEY
    # Trang 1.012818 ("… đã cấp LẦN ĐẦU không đúng quy định …") vẫn nhận đúng bản cấp xã.
    assert _detect(url, get_procedure(_KEY_CAP_XA)["label"].removeprefix("Quảng Trị - ")) == _KEY_CAP_XA


def test_registry_and_ke_khai_link_province_only():
    procedure = get_procedure(_KEY)
    assert procedure["supportsSplitDocuments"] is True and procedure["hasAttachmentStep"] is True
    assert procedure_province_slugs(procedure) == ["quangtri"]
    assert get_pipeline(_KEY).__module__.startswith(_MODULE + ".process")
    assert get_attach_pipeline(_KEY).__module__.startswith(_MODULE + ".attach")
    links = [link for link in KE_KHAI_LINKS if link["key"] == _KEY]
    assert len(links) == 1 and links[0]["code"] == "1.012791" and links[0]["label"] == procedure["label"]
    assert links[0]["provinceOnlyAgency"] is True and links[0]["agencySoToggle"] == "quangtri"


def test_dashboard_category_dat_dai():
    from app.dashboard.categories import BY_CODE

    assert BY_CODE["1.012791"] == "nong-nghiep-moi-truong"


def test_tro_ly_chi_tai_khoan_quang_tri_chon_tinh_dung_pipeline_loi():
    from app.channels.handfree import procedure_registry as handfree
    from app.channels.handfree.chat.field_review import registry as field_review_registry
    from app.channels.handfree.chat.procedure_picker.prompt import PROCEDURE_HINTS
    from app.channels.handfree.chat.script_mong import PROCEDURE_HMONG

    procedure = handfree.get_procedure(_KEY)
    core = get_procedure(_KEY)
    link = next(link for link in KE_KHAI_LINKS if link["key"] == _KEY)
    assert "Quảng Trị - " + procedure["label"] == core["label"] and procedure["detect"] == core["detect"]
    assert procedure["keKhaiUrl"] == link["url"] and handfree.procedure_code(procedure) == "1.012791"
    assert procedure["agencyProvinceOnly"] is True and procedure["agencyProvince"] == "Quảng Trị"
    assert procedure["bxdFlow"]["capability"] == "supportsBxdFlowQuangTri"
    assert procedure["supportsSplitDocuments"] is True
    assert field_review_registry.get(_KEY)["required"] == ()
    assert handfree.is_allowed_in_province(procedure, "quangtri")
    assert not handfree.is_allowed_in_province(procedure, "khanhhoa")
    assert handfree.get_pipeline(_KEY) is get_pipeline(_KEY)
    assert handfree.get_attach_pipeline(_KEY) is get_attach_pipeline(_KEY)
    assert PROCEDURE_HMONG[_KEY] != PROCEDURE_HMONG[_KEY_CAP_XA] and PROCEDURE_HINTS[_KEY]
    # Thủ tục đất đai Quảng Trị cấp tỉnh: tên đầy đủ cho tài khoản Quảng Trị + lựa chọn "Phường/ Xã | Văn phòng đất đai".
    assert _KEY in handfree._TEN_DAY_DU_THEO_TINH["quangtri"]
    assert handfree.display_label(procedure, "quangtri") == procedure["label"]
    assert handfree.display_label(procedure, "khanhhoa") == procedure["shortLabel"]
    toggle = procedure["agencySoToggle"]
    assert toggle["accountProvince"] == "quangtri"
    assert toggle["so"]["agencyCardIncludesByWard"] == handfree._QT_THE_CHI_NHANH_THEO_XA


def test_tro_ly_phuong_dong_hoi_mac_dinh_chi_nhanh_khu_vuc_vi(monkeypatch):
    """Hồ sơ mẫu nộp ở Chi nhánh VPĐKĐĐ khu vực VI (thửa ở Phường Đồng Hới): thẻ nơi làm mặc định "Văn phòng đất đai",
    cổng gạt "Sở", ô thứ hai Sở NN&MT, bấm thẻ chi nhánh khu vực VI."""
    from unittest.mock import AsyncMock

    from app.channels.handfree.chat import flow, store
    from app.channels.handfree.chat.intents import Intent

    monkeypatch.setattr(flow.conv_store, "save", AsyncMock())
    conv = store.new_conversation()
    conv.update({
        "auth_user": {"id": "u1", "province_slug": "quangtri", "tinh": "Tỉnh Quảng Trị", "xa": "Phường Đồng Hới",
                      "role": "commune"},
        "client_capabilities": {"supportsAgencySoToggle": True, "supportsAgencyCard": True, "supportsSoAgency": True,
                                "supportsReplaceLast": True, "supportsProcedureFirst": True},
        "location": {"province": "Tỉnh Quảng Trị", "province_slug": "quangtri", "ward": "Phường Đồng Hới"},
    })
    vi = "Chi nhánh Văn phòng Đăng ký đất đai khu vực VI - tỉnh Quảng Trị"
    reply = asyncio.run(flow.handle_turn(conv, Intent("action", "pick_procedure", {"key": _KEY})))
    card = next(c for c in reply.cards if c["kind"] == "location_picker")
    assert card["agencySoToggle"]["current"] == "so" and card["agencySoToggle"]["office"] == vi
    assert f"tại **{vi}**" in reply.display_md

    proc = flow._agency_level_proc(conv, flow.get_procedure(_KEY))  # noqa: SLF001
    r = flow._guide_login_on_page(conv, proc, dict(conv["location"]), {"agencyBlock": True})  # noqa: SLF001
    action = r.actions[0]
    assert action["soMode"] is True and action["soAgency"] == "Sở Nông nghiệp và Môi trường"
    assert action["cardIncludes"] == vi and action["ward"] == ""
