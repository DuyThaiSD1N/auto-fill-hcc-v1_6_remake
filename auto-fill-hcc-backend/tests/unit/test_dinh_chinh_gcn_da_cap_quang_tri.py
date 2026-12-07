import asyncio
import base64
from types import SimpleNamespace

import fitz

from app.pipelines._shared import fold
from app.pipelines._shared import khanh_hoa_tach_giay_to
from app.pipelines.dinh_chinh_gcn_da_cap_quang_tri import attach
from app.pipelines.dinh_chinh_gcn_da_cap_quang_tri.attach import planner as dispatcher
from app.pipelines.dinh_chinh_gcn_da_cap_quang_tri.attach.dinh_kem_khong_tach import planner
from app.pipelines.dinh_chinh_gcn_da_cap_quang_tri.process import mapper
from app.pipelines.dinh_chinh_gcn_da_cap_quang_tri.process.schema import ALLOWED, COMPACT_COMP_BY_NAME, FIELDS
from app.procedures.ke_khai_links import KE_KHAI_LINKS, procedure_province_slugs
from app.procedures.registry import PROCEDURES, get_attach_pipeline, get_pipeline, get_procedure

_KEY = "dinh-chinh-gcn-da-cap-quang-tri"
_MODULE = "app.pipelines.dinh_chinh_gcn_da_cap_quang_tri"

# Cột "Tên giấy tờ" của 4 dòng trên cổng Quảng Trị (ảnh ánh xạ đính kèm, file mapping Phần V).
_ROWS = [
    "(1) Đơn đăng ký biến động đất đai, tài sản gắn liền với đất theo Mẫu số 18 ban hành kèm theo Nghị định số "
    "151/2025/NĐ-CP.",
    "+ Bản gốc Giấy chứng nhận đã cấp;",
    "+ Giấy tờ chứng minh sai sót thông tin của người được cấp Giấy chứng nhận so với thông tin tại thời điểm đề nghị đính "
    "chính hoặc sai sót thông tin về thửa đất, tài sản gắn liền với đất so với thông tin trên Giấy chứng nhận đã cấp;",
    "- Văn bản về việc ủy quyền theo quy định của pháp luật về dân sự đối với trường hợp thực hiện thủ tục thông qua người "
    "đại diện.",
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
def test_sample_nam_like_mapping_image():
    """Ảnh ánh xạ: Don_nam.pdf → dòng 1 Bản chính, So_nam.pdf → dòng 2 "1 Bản chính", Cccd_nam.pdf → "+ Thêm giấy tờ"
    (Bản sao); dòng 3 (giấy tờ chứng minh sai sót) và dòng 4 (ủy quyền) không có tệp → FE bỏ tích."""
    files = _files(["Don_nam.pdf", "So_nam.pdf", "Cccd_nam.pdf"])
    attachments, warnings, _ = planner.build_plan_items(files, None, {0: ["don"], 1: ["gcn"], 2: ["identity"]})
    assert [(a["fileIndex"], a.get("componentIndex"), a["loaiBan"]) for a in attachments] == [
        (0, 1, "Bản chính"), (1, 2, "Bản chính"), (2, None, "Bản sao")]
    assert all(a["untickUnplannedRows"] for a in attachments[:2])
    cccd = attachments[2]
    assert cccd["componentName"] == cccd["documentName"] == "Căn cước công dân"
    assert cccd["target"] == "add-document-dialog" and cccd["needsAddComponent"] is True
    assert cccd["fallbackComponentName"] == planner._ROWS[1]
    assert any("giấy tờ chứng minh sai sót (dòng 3)" in w and "bỏ tích" in w for w in warnings)
    assert not any("Không thấy" in w or "gộp nhiều" in w for w in warnings)


def test_each_document_type_goes_to_its_row():
    types = {0: ["don"], 1: ["gcn"], 2: ["proof"], 3: ["authorization"]}
    attachments, warnings, _ = planner.build_plan_items(_files([f"f{i}.pdf" for i in range(4)]), None, types)
    assert [(a["fileIndex"], a["componentIndex"], a["componentName"], a["loaiBan"]) for a in attachments] == [
        (0, 1, planner._ROWS[1], "Bản chính"), (1, 2, planner._ROWS[2], "Bản chính"),
        (2, 3, planner._ROWS[3], "Bản sao"), (3, 4, planner._ROWS[4], "Bản sao")]
    assert warnings == [w for w in warnings if "căn cước" in w]


def test_bundled_file_with_cccd_stays_on_rows_not_add_document():
    """Tệp gộp Đơn + Giấy chứng nhận + CCCD: nguyên file vào dòng 1 và dòng 2, CCCD đã nằm trong file chung."""
    attachments, warnings, _ = planner.build_plan_items(_files(["ho-so.pdf"]), None, {0: ["don", "gcn", "identity"]})
    assert [(a["componentIndex"], a["documentName"]) for a in attachments] == [(1, "ho-so.pdf"), (2, "ho-so.pdf")]
    assert any("gộp nhiều giấy tờ" in w and "dòng 1, dòng 2" in w for w in warnings)
    assert not any("Không thấy" in w for w in warnings)


def test_unknown_document_goes_to_proof_row_with_warning():
    attachments, warnings, _ = planner.build_plan_items(_files(["la.pdf"]), None, {0: ["other"]})
    assert [(a["componentIndex"], a["documentName"]) for a in attachments] == [(3, "la")]
    assert any("la.pdf" in w and "dòng 3" in w for w in warnings)


def test_missing_don_and_gcn_warn():
    _, warnings, _ = planner.build_plan_items(_files(["cccd.pdf"]), None, {0: ["identity"]})
    assert any("Đơn đăng ký biến động" in w and "dòng 1" in w for w in warnings)
    assert any("Giấy chứng nhận đã cấp (dòng 2)" in w for w in warnings)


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

    text = "\n".join(f"───── Trang {n}/6 ─────\nnội dung trang {n}" for n in range(1, 7))

    async def fake_ocr(files):
        return [{"name": item["name"], "type": item["type"], "text": text} for item in files]

    async def fake_classify_ocr(files):
        return [{"name": item["name"], "text": "ocr"} for item in files]

    async def fake_classify(documents, titles=None):
        # Giấy cắt: 0 = Đơn (2 trang), 1 = Giấy chứng nhận (2 trang), 2 = CCCD hai mặt; tệp gốc gộp cả.
        if len(documents) == 1:
            return {0: ["don", "gcn", "identity"]}
        types = {0: ["don"], 1: ["gcn"], 2: ["identity"]}
        return {item["index"]: types[item["index"]] for item in documents}

    monkeypatch.setattr(ocr, "ocr_per_file", fake_ocr)
    monkeypatch.setattr(khanh_hoa_tach_giay_to, "_segment", segment)
    monkeypatch.setattr(planner, "_ocr_for_classify", fake_classify_ocr)
    monkeypatch.setattr(planner, "_classify_with_llm", fake_classify)
    return [SimpleNamespace(name="ho-so-nam.pdf", type="application/pdf", dataUrl=_pdf_data_url(6), role="ho_so")]


def test_split_bundle_to_rows_without_missing_pages(monkeypatch):
    """Hồ sơ ông Nam scan gộp 6 trang: Đơn tr.1–2 → dòng 1, Giấy chứng nhận tr.3–4 → dòng 2, CCCD hai mặt tr.5–6 →
    "+ Thêm giấy tờ"; không sót trang."""
    async def fake_segment(pages_by_file):
        return {0: [(0, "Đơn đăng ký biến động"), (2, "Giấy chứng nhận"), (4, "Căn cước")]}

    files = _patch_split(monkeypatch, fake_segment)
    result = asyncio.run(attach.plan(files, {"splitDocuments": True}))

    rows = [(a.get("componentIndex") or a["componentName"], a["sourceSegments"][0]["pageIndexes"])
            for a in result["attachments"]]
    assert rows == [(1, [0, 1]), (2, [2, 3]), ("Căn cước công dân", [4, 5])]
    pages = sorted(p for a in result["attachments"] for seg in a["sourceSegments"] for p in seg["pageIndexes"])
    assert pages == [0, 1, 2, 3, 4, 5]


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
# Hồ sơ mẫu ông Vũ Văn Nam (file mapping): CCCD nơi thường trú địa danh cũ "Khu Châm Khê, Phong Khê, Thành phố Bắc Ninh"
# → Phường Võ Cường; Giấy chứng nhận thửa 108, tờ 21, phường Võ Cường, tỉnh Bắc Ninh.
_HOME = {"tinh": "Bắc Ninh", "xa": "Phong Khê", "chiTietDuoiXa": "Khu Châm Khê"}
_FACTS = dict(
    ChuHoSo_HoTen="VŨ VĂN NAM", ChuHoSo_SoDinhDanh="027096001234", ChuHoSo_NgaySinh="14/08/1996",
    ChuHoSo_GioiTinh="Nam", ChuHoSo_NgayCap="25/07/2021",
    ChuHoSo_NoiCap="Cục Cảnh sát quản lý hành chính về trật tự xã hội", ChuHoSo_NoiCuTru=_HOME,
    ChuHoSo_DienThoai="0961234567", ChuHoSo_Email="VVN12345@Gmail.com",
    Don_NoiDungDeNghi="Đính chính nguồn gốc sử dụng đất do sai thông tin trên mã quét ..........",
    ThuaDat_SoTo="21", ThuaDat_SoThua="108", ThuaDat_DiaChi={"tinh": "Bắc Ninh", "xa": "phường Võ Cường"},
)


def _facts(**values) -> list[dict]:
    return [{"name": name, "value": value} for name, value in values.items()]


def _values(fields: list[dict]) -> dict:
    return {item["name"]: item["value"] for item in fields if not item.get("clear")}


def test_sample_nam_self_submit_fills_like_mapping():
    fields, warnings = mapper.enrich(_facts(**_FACTS))
    values = _values(fields)
    assert values["data[fullname]"] == values["data[ownerFullname]"] == "VŨ VĂN NAM"
    assert values["data[identityNumber]"] == values["data[ownerIdentityNumber]"] == "027096001234"
    assert values["data[identityDate]"] == values["data[ownerIdentityDate]"] == "25/07/2021"
    assert values["data[birthday]"] == values["data[ownerBirthday]"] == "14/08/1996"
    assert values["data[gender]"] == values["data[ownerGender]"] == "Nam"
    assert values["data[phoneNumber]"] == values["data[ownerPhoneNumber]"] == "0961234567"
    assert values["data[email]"] == values["data[ownerEmail]"] == "vvn12345@gmail.com"
    assert values["data[isOwnerDossier]"] is True and values["data[isCheckPostOfficerQBH]"] is True
    assert values["data[address]"] == values["data[ownerAddress]"] == "Khu Châm Khê"
    # Phong Khê nhập vào Phường Võ Cường (NQ 1658/NQ-UBTVQH15); nhãn tỉnh theo danh mục chung, FE khớp theo tên trần.
    assert values["data[province1]"].endswith("Bắc Ninh") and values["data[district1]"] == "Phường Võ Cường"
    assert values["data[district]"] == "Phường Võ Cường"
    assert values["data[noidungyeucaugiaiquyet]"] == "Đính chính nguồn gốc sử dụng đất do sai thông tin trên mã quét"
    assert (values["data[test4]"], values["data[test5]"]) == ("21", "108")
    assert "Võ Cường" in values["data[diaChiThuaDat]"] and "Bắc Ninh" in values["data[diaChiThuaDat]"]
    # Giấy chứng nhận "Sử dụng riêng", Đơn để trống khối người thứ hai → không có vợ/chồng.
    assert "data[test1]" not in values and "data[test2]" not in values
    assert warnings == []


def test_blurry_cccd_back_leaves_issue_date_blank_with_warning():
    facts = {key: value for key, value in _FACTS.items() if key != "ChuHoSo_NgayCap"}
    fields, warnings = mapper.enrich(_facts(**facts))
    values = _values(fields)
    assert "data[ownerIdentityDate]" not in values and "data[identityDate]" not in values
    # Cổng đổ sẵn theo tài khoản → ô ngày cấp trả trống (clear), không giữ ngày của người khác.
    assert "data[ownerIdentityDate]" in {item["name"] for item in fields if item.get("clear")}
    assert any("ngày cấp CCCD" in w for w in warnings)


def test_handwritten_lower_case_name_capitalized():
    fields, _ = mapper.enrich(_facts(**dict(_FACTS, ChuHoSo_HoTen="Vũ văn Nam")))
    assert _values(fields)["data[ownerFullname]"] == "Vũ Văn Nam"


def test_missing_phone_noi_dung_and_parcel_warn():
    facts = {key: _FACTS[key] for key in ("ChuHoSo_HoTen", "ChuHoSo_SoDinhDanh", "ChuHoSo_NgayCap", "ChuHoSo_NoiCuTru")}
    fields, warnings = mapper.enrich(_facts(**facts))
    assert "data[phoneNumber]" in {item["name"] for item in fields if item.get("markEmpty")}
    assert "data[noidungyeucaugiaiquyet]" not in _values(fields)
    assert any("số điện thoại" in w for w in warnings)
    assert any("Nội dung biến động" in w for w in warnings)
    assert any("số tờ, số thửa" in w for w in warnings)


def test_authorized_person_submits():
    """Tài khoản Nhâm Đắc Đạt nộp thay có giấy ủy quyền → Phần I là người được ủy quyền, Phần II vẫn ông Nam."""
    fields, _ = mapper.enrich(_facts(**_FACTS, NguoiNop_HoTen="Nhâm Đắc Đạt", NguoiNop_SoDinhDanh="034203010212",
                                     NguoiNop_DienThoai="0987654321"))
    values = _values(fields)
    assert values["data[fullname]"] == "Nhâm Đắc Đạt" and values["data[phoneNumber]"] == "0987654321"
    assert values["data[identityNumber]"] == "034203010212"
    assert values["data[ownerFullname]"] == "VŨ VĂN NAM" and values["data[ownerIdentityNumber]"] == "027096001234"
    assert values["data[isOwnerDossier]"] is False and values["data[isCheckPostOfficerQBH]"] is True


def test_schema_fields():
    assert {"Don_NoiDungDeNghi", "VoChong_HoTen", "VoChong_SoDinhDanh", "ThuaDat_SoTo", "ThuaDat_SoThua",
            "ThuaDat_DiaChi", "ChuHoSo_NoiCap", "ChuHoSo_Email"} <= ALLOWED
    descs = {field["name"]: field["desc"] for field in FIELDS}
    assert "mã quét" in descs["Don_NoiDungDeNghi"] and "Khu Châm Khê" in descs["ChuHoSo_NoiCuTru"]
    assert "BỎ field" in descs["ChuHoSo_NgayCap"]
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


def test_detect_by_province_domain_and_not_steal_1012796():
    url = "https://dichvucong.quangtri.gov.vn/vi/padsvc/apply-online/abc"
    assert _detect(url, "Đính chính Giấy chứng nhận đã cấp") == _KEY
    # Trang 1.012796 cùng cổng: tên dài hơn chứa tên 1.012790 → entry 1.012796 phải thắng.
    assert _detect(url, "Đính chính Giấy chứng nhận đã cấp lần đầu có sai sót") == (
        "dinh-chinh-gcn-cap-lan-dau-sai-sot-quang-tri")
    assert _detect("https://dichvucong.khanhhoa.gov.vn/x", "Đính chính Giấy chứng nhận đã cấp") != _KEY


def test_registry_and_ke_khai_link_province_only():
    procedure = get_procedure(_KEY)
    assert procedure["supportsSplitDocuments"] is True and procedure_province_slugs(procedure) == ["quangtri"]
    assert get_pipeline(_KEY).__module__.startswith(_MODULE + ".process")
    assert get_attach_pipeline(_KEY).__module__.startswith(_MODULE + ".attach")
    link = next(link for link in KE_KHAI_LINKS if link["key"] == _KEY)
    assert link["code"] == "1.012790" and link["label"] == procedure["label"]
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
    assert procedure["keKhaiUrl"] == link["url"] and handfree.procedure_code(procedure) == "1.012790"
    assert procedure["agencyProvinceOnly"] is True and procedure["agencyProvince"] == "Quảng Trị"
    assert procedure["bxdFlow"]["capability"] == "supportsBxdFlowQuangTri"
    assert procedure["supportsSplitDocuments"] is True
    assert field_review_registry.get(_KEY)["required"] == ()
    assert handfree.is_allowed_in_province(procedure, "quangtri")
    assert not handfree.is_allowed_in_province(procedure, "khanhhoa")
    assert handfree.get_pipeline(_KEY) is get_pipeline(_KEY)
    assert PROCEDURE_HMONG[_KEY] and PROCEDURE_HINTS[_KEY]
