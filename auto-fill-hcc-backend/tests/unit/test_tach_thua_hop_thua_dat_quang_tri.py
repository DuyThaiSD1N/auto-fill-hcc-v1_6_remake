import asyncio
import base64
from types import SimpleNamespace

import fitz

from app.pipelines._shared import fold
from app.pipelines._shared import khanh_hoa_tach_giay_to
from app.pipelines.tach_thua_hop_thua_dat_quang_tri import attach
from app.pipelines.tach_thua_hop_thua_dat_quang_tri.attach import planner as dispatcher
from app.pipelines.tach_thua_hop_thua_dat_quang_tri.attach.dinh_kem_khong_tach import planner
from app.pipelines.tach_thua_hop_thua_dat_quang_tri.process import mapper
from app.pipelines.tach_thua_hop_thua_dat_quang_tri.process.schema import ALLOWED, COMPACT_COMP_BY_NAME
from app.procedures.ke_khai_links import KE_KHAI_LINKS, procedure_province_slugs
from app.procedures.registry import PROCEDURES, get_attach_pipeline, get_pipeline, get_procedure

_KEY = "tach-thua-hop-thua-dat-quang-tri"
_MODULE = "app.pipelines.tach_thua_hop_thua_dat_quang_tri"

# Cột "Tên giấy tờ" của 4 dòng trên cổng Quảng Trị (ảnh ánh xạ đính kèm + file mapping Phần V).
_ROWS = [
    "(1) Đơn đề nghị tách thửa đất, hợp thửa đất theo Mẫu số 21 ban hành kèm theo Nghị định số 151/2025/NĐ-CP.",
    "(3) Giấy chứng nhận đã cấp hoặc bản sao Giấy chứng nhận đã cấp kèm bản gốc để đối chiếu hoặc nộp bản sao có công "
    "chứng, chứng thực;",
    "(4) Các văn bản của cơ quan có thẩm quyền có thể hiện nội dung tách thửa đất, hợp thửa đất (nếu có).",
    "(5) Bản vẽ tách thửa đất, hợp thửa đất lập theo Mẫu số 22 ban hành kèm theo Nghị định số 151/2025/NĐ-CP.",
]


def _fe_matches(row_text: str, name: str) -> bool:
    row, want = fold(row_text), fold(name)
    return row == want or want in row or row in want


def _files(names: list[str]) -> list[dict]:
    return [{"name": name, "type": "application/pdf"} for name in names]


def _places(attachments: list[dict]) -> list:
    return [a.get("componentIndex") or a["componentName"] for a in attachments]


# --------------------------------------------------------------------------------------
# ĐÍNH KÈM — KHÔNG TÁCH
# --------------------------------------------------------------------------------------
def test_bundle_like_sample_goes_to_rows_1_2_4_only():
    """Hồ sơ mẫu: một PDF gộp GCN + Đơn Mẫu 21 + Bản vẽ + CCCD + Đơn cam kết → nguyên file ở dòng 1, 2, 4 (giữ tên gốc);
    CCCD, Đơn cam kết đã nằm trong file chung nên không thêm dòng; dòng 3 không có văn bản → không đính (bỏ tích)."""
    attachments, warnings, _ = planner.build_plan_items(
        _files(["ho-so.pdf"]), None, {0: ["gcn", "don", "ban_ve", "identity", "don_cam_ket"]})
    assert [(a["componentIndex"], a["loaiBan"], a["documentName"]) for a in attachments] == [
        (1, "Bản chính", "ho-so.pdf"), (2, "Bản sao", "ho-so.pdf"), (4, "Bản sao", "ho-so.pdf")]
    assert all(a["target"] == "attp-row" and a["untickUnplannedRows"] is True for a in attachments)
    assert any("gộp nhiều giấy tờ" in w for w in warnings)
    assert not any("Không thấy" in w for w in warnings)


def test_separate_files_follow_attachment_mapping():
    attachments, warnings, _ = planner.build_plan_items(
        _files(["don.pdf", "gcn.pdf", "ban-ve.pdf", "qd.pdf"]), None,
        {0: ["don"], 1: ["gcn"], 2: ["ban_ve"], 3: ["van_ban_cqctq"]})
    assert [(a["fileIndex"], a["componentIndex"], a["loaiBan"]) for a in attachments] == [
        (0, 1, "Bản chính"), (1, 2, "Bản sao"), (3, 3, "Bản sao"), (2, 4, "Bản sao")]
    assert attachments[0]["documentName"].startswith("Đơn đề nghị tách thửa đất")
    assert warnings == []


def test_standalone_identity_cam_ket_and_authorization_go_to_add_document():
    attachments, _, _ = planner.build_plan_items(
        _files(["don.pdf", "cccd.pdf", "cam-ket.pdf", "uq.pdf", "gp.pdf"]), None,
        {0: ["don"], 1: ["identity"], 2: ["don_cam_ket"], 3: ["authorization"], 4: ["giay_phep_do_dac"]})
    assert _places(attachments) == [1, 4, "Căn cước công dân", "Đơn đề nghị và cam kết", "Văn bản ủy quyền"]
    extra = attachments[2:]
    assert all(a["target"] == "add-document-dialog" for a in extra)
    assert [a["loaiBan"] for a in extra] == ["Bản sao", "Bản chính", "Bản chính"]
    assert extra[0]["fallbackComponentName"] == planner._ROWS[1]


def test_missing_core_documents_warn():
    _, warnings, _ = planner.build_plan_items(_files(["don.pdf"]), None, {0: ["don"]})
    assert any("Giấy chứng nhận đã cấp (dòng 2)" in w for w in warnings)
    assert any("Bản vẽ tách thửa đất, hợp thửa đất Mẫu số 22 (dòng 4)" in w for w in warnings)
    assert not any("dòng 1" in w for w in warnings)


def test_unknown_document_goes_to_row_1_with_warning():
    attachments, warnings, _ = planner.build_plan_items(_files(["la.pdf"]), None, {0: ["other"]})
    assert [(a["componentIndex"], a["documentName"]) for a in attachments] == [(1, "la")]
    assert any("la.pdf" in w and "dòng 1" in w for w in warnings)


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


_SPLIT_TYPES = ["gcn", "don", "ban_ve", "identity", "don_cam_ket"]


def _patch_split(monkeypatch, segment):
    from app.services import ocr

    text = "\n".join(f"───── Trang {n}/8 ─────\nnội dung trang {n}" for n in range(1, 9))

    async def fake_ocr(files):
        return [{"name": item["name"], "type": item["type"], "text": text} for item in files]

    async def fake_classify_ocr(files):
        return [{"name": item["name"], "text": "ocr"} for item in files]

    async def fake_classify(documents, titles=None):
        # Giấy cắt theo thứ tự của _SPLIT_TYPES; tệp gốc (khi chia lỗi) gộp cả bộ.
        if len(documents) == 1:
            return {documents[0]["index"]: list(_SPLIT_TYPES)}
        return {item["index"]: [_SPLIT_TYPES[item["index"]]] for item in documents}

    monkeypatch.setattr(ocr, "ocr_per_file", fake_ocr)
    monkeypatch.setattr(khanh_hoa_tach_giay_to, "_segment", segment)
    monkeypatch.setattr(planner, "_ocr_for_classify", fake_classify_ocr)
    monkeypatch.setattr(planner, "_classify_with_llm", fake_classify)
    return [SimpleNamespace(name="ho-so.pdf", type="application/pdf", dataUrl=_pdf_data_url(8), role="ho_so")]


def test_split_bundle_to_rows_without_missing_pages(monkeypatch):
    async def fake_segment(pages_by_file):
        # GCN trang 1–2, Đơn trang 3–4, Bản vẽ trang 5–6 (xoay ngang, nối tiếp), CCCD trang 7, Đơn cam kết trang 8.
        return {0: [(0, "Giấy chứng nhận"), (2, "Đơn đề nghị tách thửa"), (4, "Bản vẽ tách thửa"), (6, "CCCD"),
                    (7, "Đơn đề nghị và cam kết")]}

    files = _patch_split(monkeypatch, fake_segment)
    result = asyncio.run(attach.plan(files, {"splitDocuments": True}))

    got = [(a.get("componentIndex") or a["componentName"], a["sourceSegments"]) for a in result["attachments"]]
    assert got == [
        (1, [{"fileIndex": 0, "pageIndexes": [2, 3]}]),
        (2, [{"fileIndex": 0, "pageIndexes": [0, 1]}]),
        (4, [{"fileIndex": 0, "pageIndexes": [4, 5]}]),
        ("Căn cước công dân", [{"fileIndex": 0, "pageIndexes": [6]}]),
        ("Đơn đề nghị và cam kết", [{"fileIndex": 0, "pageIndexes": [7]}]),
    ]
    pages = sorted(p for a in result["attachments"] for seg in a["sourceSegments"] for p in seg["pageIndexes"])
    assert pages == list(range(8))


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
_HOME = {"tinh": "Quảng Trị", "xa": "Phường Đông Hà", "chiTietDuoiXa": "Khu phố 3"}
_FACTS = dict(
    ChuHoSo_HoTen="LÊ VĂN AN", ChuHoSo_SoDinhDanh="045074012345", ChuHoSo_NgaySinh="05/06/1974",
    ChuHoSo_NgayCap="10/05/2021", ChuHoSo_NoiCap="Cục Cảnh sát quản lý hành chính về trật tự xã hội",
    ChuHoSo_NoiCuTru=_HOME,
    Don_HinhThuc="Tách thửa",
    ThuaDat_SoThua="52", ThuaDat_SoTo="141 (31 cũ)", ThuaDat_SoToCu="31", ThuaDat_DienTich="500.0 m²",
    ThuaDat_LoaiDat="Đất ở đô thị: 300.0 m², đất trồng cây lâu năm: 200.0 m²",
    ThuaDat_DiaChi="Phường Đông Hà, tỉnh Quảng Trị",
    GCN_SoPhatHanh="AB 01234567", GCN_SoVaoSo="CN 123", GCN_CoQuanCap="Chi nhánh văn phòng đăng ký đất đai thành phố Đông Hà",
    GCN_NgayCap="16/06/2025",
    Don_SoThuaSauTach="02", Don_ThuaSauTach="52-1: 250.0 m²; 52-2: 250.0 m²",
    Don_LyDo="Tách làm 02 thửa", Don_DeNghiCapGCN="Có thay đổi người sử dụng đất",
)


def _facts(**values) -> list[dict]:
    return [{"name": name, "value": value} for name, value in values.items()]


def _values(fields: list[dict]) -> dict:
    return {item["name"]: item["value"] for item in fields if not item.get("clear")}


def test_self_submit_fills_like_mapping():
    fields, warnings = mapper.enrich(_facts(**_FACTS))
    values = _values(fields)
    assert values["data[fullname]"] == values["data[ownerFullname]"] == "LÊ VĂN AN"
    assert values["data[identityNumber]"] == values["data[ownerIdentityNumber]"] == "045074012345"
    assert values["data[birthday]"] == values["data[ownerBirthday]"] == "05/06/1974"
    assert values["data[gender]"] == values["data[ownerGender]"] == "Nam"  # chữ số thứ 4 = 0
    assert values["data[isOwnerDossier]"] is True and values["data[isCheckPostOfficerQBH]"] is True
    assert values["data[ownerAddress]"] == "Khu phố 3" and values["data[district1]"] == "Phường Đông Hà"
    assert (values["data[test4]"], values["data[test5]"]) == ("141", "52")
    assert values["data[diaChiThuaDat]"] == "Phường Đông Hà, tỉnh Quảng Trị"
    assert "data[test1]" not in values and "data[test2]" not in values  # GCN sử dụng riêng → không có vợ/chồng
    assert values["data[noidungyeucaugiaiquyet]"] == (
        "Đề nghị tách thửa đất số 52, tờ bản đồ số 141 (31 cũ), diện tích 500.0 m² (Đất ở đô thị: 300.0 m², đất trồng cây "
        "lâu năm: 200.0 m²), địa chỉ thửa đất: Phường Đông Hà, tỉnh Quảng Trị; Giấy chứng nhận số AB 01234567, số vào sổ "
        "cấp GCN: CN 123, do Chi nhánh văn phòng đăng ký đất đai thành phố Đông Hà cấp ngày 16/06/2025, thành 02 thửa "
        "(52-1: 250.0 m²; 52-2: 250.0 m²). Lý do: Tách làm 02 thửa. Đề nghị cấp Giấy chứng nhận: Có thay đổi người sử "
        "dụng đất. Người sử dụng đất: Ông Lê Văn An.")
    # Đơn không ghi số điện thoại → ô bắt buộc để trống tô đỏ + cảnh báo.
    assert "data[phoneNumber]" in {item["name"] for item in fields if item.get("markEmpty")}
    assert any("số điện thoại" in w for w in warnings)


def test_missing_cccd_clears_account_prefilled_dates():
    facts = {key: _FACTS[key] for key in ("ChuHoSo_HoTen", "ChuHoSo_SoDinhDanh", "ThuaDat_SoThua", "ThuaDat_SoTo")}
    fields, _ = mapper.enrich(_facts(**facts))
    cleared = {item["name"] for item in fields if item.get("clear")}
    assert {"data[ownerBirthday]", "data[birthday]"} <= cleared  # cổng đổ sẵn ngày sinh của tài khoản
    assert _values(fields)["data[noidungyeucaugiaiquyet]"] == (
        "Đề nghị tách thửa đất số 52, tờ bản đồ số 141. Người sử dụng đất: Ông Lê Văn An.")


def test_merge_request_uses_section_2_2_verbatim():
    values = _values(mapper.enrich(_facts(
        ChuHoSo_HoTen="Trần Thị Bình", ChuHoSo_SoDinhDanh="045178012345", Don_HinhThuc="Hợp thửa",
        Don_NoiDungDeNghi="thửa số 10 và thửa số 11, tờ bản đồ số 7", Don_LyDo="Hợp thành một thửa ……"))[0])
    assert values["data[noidungyeucaugiaiquyet]"] == (
        "Đề nghị hợp thửa đất: thửa số 10 và thửa số 11, tờ bản đồ số 7. Lý do: Hợp thành một thửa. Người sử dụng đất: "
        "Bà Trần Thị Bình.")


def test_authorized_person_submits():
    fields, _ = mapper.enrich(_facts(**_FACTS, NguoiNop_HoTen="Phạm Văn Cường", NguoiNop_SoDinhDanh="045095012345",
                                     NguoiNop_DienThoai="0912345678"))
    values = _values(fields)
    assert values["data[fullname]"] == "Phạm Văn Cường" and values["data[phoneNumber]"] == "0912345678"
    assert values["data[ownerFullname]"] == "LÊ VĂN AN"
    assert values["data[isOwnerDossier]"] is False and values["data[isCheckPostOfficerQBH]"] is True


def test_schema_fields():
    assert {"Don_HinhThuc", "ThuaDat_SoToCu", "ThuaDat_DienTich", "ThuaDat_LoaiDat", "GCN_SoPhatHanh", "GCN_SoVaoSo",
            "GCN_CoQuanCap", "GCN_NgayCap", "Don_SoThuaSauTach", "Don_ThuaSauTach", "Don_LyDo", "Don_DeNghiCapGCN",
            "VoChong_HoTen"} <= ALLOWED
    assert COMPACT_COMP_BY_NAME["ThuaDat_DiaChi"] == "x-input"
    assert COMPACT_COMP_BY_NAME["ChuHoSo_NoiCuTru"] == "x-select-area"
    assert COMPACT_COMP_BY_NAME["GCN_NgayCap"] == "x-date"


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
    title = "Tách thửa hoặc hợp thửa đất."
    assert _detect("https://dichvucong.quangtri.gov.vn/vi/padsvc/apply-online/abc", title) == _KEY
    assert _detect("https://dichvucong.ninhbinh.gov.vn/vi/padsvc/apply-online/abc", title) == (
        "tach-thua-hop-thua-dat-ninh-binh")


def test_registry_and_ke_khai_link_province_only():
    procedure = get_procedure(_KEY)
    assert procedure["supportsSplitDocuments"] is True and procedure_province_slugs(procedure) == ["quangtri"]
    assert get_pipeline(_KEY).__module__.startswith(_MODULE + ".process")
    assert get_attach_pipeline(_KEY).__module__.startswith(_MODULE + ".attach")
    link = next(link for link in KE_KHAI_LINKS if link["key"] == _KEY)
    assert link["code"] == "1.012784" and link["label"] == procedure["label"]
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
    assert procedure["keKhaiUrl"] == link["url"] and handfree.procedure_code(procedure) == "1.012784"
    assert procedure["agencyProvinceOnly"] is True and procedure["agencyProvince"] == "Quảng Trị"
    assert procedure["bxdFlow"]["capability"] == "supportsBxdFlowQuangTri"
    assert procedure["supportsSplitDocuments"] is True
    assert field_review_registry.get(_KEY)["required"] == ()
    assert handfree.is_allowed_in_province(procedure, "quangtri")
    assert not handfree.is_allowed_in_province(procedure, "ninhbinh")
    assert handfree.get_pipeline(_KEY) is get_pipeline(_KEY)
    assert PROCEDURE_HMONG[_KEY] and PROCEDURE_HINTS[_KEY]
