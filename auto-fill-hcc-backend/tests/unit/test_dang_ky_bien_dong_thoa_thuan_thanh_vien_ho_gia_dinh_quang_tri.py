"""1.013980 Quảng Trị - Đăng ký biến động theo thỏa thuận của các thành viên hộ gia đình / vợ chồng, bản án, xử lý tài sản
thế chấp … — cấp tỉnh.

Hồ sơ mẫu Ngô Văn Trung (file Mapping_DangKyBienDong_ThoaThuanChiaTaiSanChungHoGiaDinh_DVC_QuangTri_KV6 + ảnh
bảng "Thành phần hồ sơ"): bảng đổi theo trường hợp giải quyết — DOM quy trình 19 chỉ một dòng "(3) Một trong các văn bản sau"
→ văn bản thỏa thuận chia tài sản chung vào dòng đó, Đơn Mẫu 18 + 18a, Giấy chứng nhận, văn bản cam kết, tờ khai thuế qua
"+ Thêm giấy tờ" (sheet "Mapping" dòng 35–36).
"""

import asyncio
import base64
from types import SimpleNamespace

import fitz

from app.pipelines._shared import fold
from app.pipelines._shared import khanh_hoa_tach_giay_to
from app.pipelines.dang_ky_bien_dong_thoa_thuan_thanh_vien_ho_gia_dinh_quang_tri import attach
from app.pipelines.dang_ky_bien_dong_thoa_thuan_thanh_vien_ho_gia_dinh_quang_tri.attach import planner as dispatcher
from app.pipelines.dang_ky_bien_dong_thoa_thuan_thanh_vien_ho_gia_dinh_quang_tri.attach.dinh_kem_khong_tach import planner
from app.pipelines.dang_ky_bien_dong_thoa_thuan_thanh_vien_ho_gia_dinh_quang_tri.attach.dinh_kem_khong_tach.prompt import (
    SYSTEM_PROMPT as ATTACH_PROMPT,
)
from app.pipelines.dang_ky_bien_dong_thoa_thuan_thanh_vien_ho_gia_dinh_quang_tri.process import mapper
from app.pipelines.dang_ky_bien_dong_thoa_thuan_thanh_vien_ho_gia_dinh_quang_tri.process.schema import (
    ALLOWED,
    COMPACT_COMP_BY_NAME,
    UI_COMP_BY_NAME,
)
from app.procedures.ke_khai_links import KE_KHAI_LINKS, procedure_province_slugs
from app.procedures.registry import PROCEDURES, get_attach_pipeline, get_pipeline, get_procedure

_KEY = "dang-ky-bien-dong-thoa-thuan-thanh-vien-ho-gia-dinh-quang-tri"
_MODULE = "app.pipelines.dang_ky_bien_dong_thoa_thuan_thanh_vien_ho_gia_dinh_quang_tri"

# Dòng duy nhất của DOM quy trình 19 (ảnh "Thành phần hồ sơ" người dùng gửi).
_ROW_19 = (
    "(3) Một trong các văn bản sau: + Hợp đồng chuyển nhượng quyền sử dụng đất, tài sản gắn liền với đất giữa người sử dụng "
    "đất, chủ sở hữu tài sản gắn liền với đất với người nhận chuyển nhượng; + Hợp đồng chuyển nhượng hoặc hợp đồng chuyển "
    "giao khác về quyền sử dụng đất, quyền sở hữu tài sản gắn liền với đất giữa người có quyền chuyển nhượng, bán tài sản thế "
    "chấp là quyền sử dụng đất, tài sản gắn liền với đất với người nhận chuyển nhượng; + Hợp đồng mua bán tài sản đấu giá "
    "quyền sử dụng đất, tài sản gắn liền với đất hoặc văn bản xác nhận kết quả thi hành án của Cơ quan thi hành án dân sự; + "
    "Hợp đồng thế chấp quyền sử dụng đất, tài sản gắn liền với đất hoặc văn bản khác có thỏa thuận về việc bên nhận thế chấp "
    "có quyền được nhận chính tài sản bảo đảm theo quy định của pháp luật;"
)
_COMPONENTS_19 = [{"index": 1, "componentName": _ROW_19, "required": False, "hasFile": False}]
# Bảng giả định của một quy trình có đủ dòng Đơn / Giấy chứng nhận / văn bản thỏa thuận / đại diện.
_COMPONENTS_FULL = [
    {"index": 1, "componentName": "Đơn đăng ký biến động đất đai, tài sản gắn liền với đất theo Mẫu số 18"},
    {"index": 2, "componentName": "Giấy chứng nhận đã cấp"},
    {"index": 3, "componentName": "(1) Văn bản thỏa thuận về việc thay đổi quyền sử dụng đất, quyền sở hữu tài sản gắn liền "
                                   "với đất theo thỏa thuận của các thành viên hộ gia đình hoặc của vợ và chồng"},
    {"index": 4, "componentName": "Văn bản về việc đại diện theo quy định của pháp luật về dân sự đối với trường hợp thực hiện "
                                   "thủ tục đăng ký đất đai, tài sản gắn liền với đất thông qua người đại diện"},
]
_SAMPLE_FILES = ["Hs đất 1 trường.pdf", "Hs đâ2.pdf", "Cc mẹ (1).pdf", "Cc trường.pdf", "Ks trường.pdf", "Sổ thêm.pdf"]
_SAMPLE_TYPES = {0: ["don", "to_khai", "can_cu"], 1: ["can_cu", "cam_ket"], 2: ["identity"], 3: ["identity"],
                 4: ["ho_tich"], 5: ["gcn"]}


def _files(names: list[str]) -> list[dict]:
    return [{"name": name, "type": "application/pdf"} for name in names]


def _place(item: dict):
    return item.get("componentIndex") or item["componentName"]


# --------------------------------------------------------------------------------------
# ĐÍNH KÈM — KHÔNG TÁCH
# --------------------------------------------------------------------------------------
def test_sample_on_process_19_table_uses_single_row_and_add_document():
    attachments, warnings, _ = planner.build_plan_items(_files(_SAMPLE_FILES), None, _SAMPLE_TYPES, _COMPONENTS_19)
    attp = [item for item in attachments if item["target"] == "attp-row"]
    assert [(item["fileIndex"], item["componentIndex"], item["componentName"]) for item in attp] == [
        (0, 1, _ROW_19), (1, 1, _ROW_19)]
    assert all(item["untickUnplannedRows"] is True and item["loaiBan"] == "Bản sao" for item in attp)
    added = [(item["fileIndex"], item["componentName"], item["documentName"]) for item in attachments
             if item["target"] == "add-document-dialog"]
    assert added == [
        (0, "Đơn đăng ký biến động đất đai Mẫu số 18", "Hs đất 1 trường.pdf"),
        (5, "Bản gốc Giấy chứng nhận đã cấp", "Bản gốc Giấy chứng nhận đã cấp"),
        (1, "Văn bản cam kết về tài sản, xác nhận thành viên hộ gia đình", "Hs đâ2.pdf"),
        (0, "Tờ khai thuế, lệ phí trước bạ", "Hs đất 1 trường.pdf"),
        (2, "Căn cước công dân", "Căn cước công dân"),
        (3, "Căn cước công dân", "Căn cước công dân 2"),
        (4, "Giấy khai sinh", "Giấy khai sinh"),
    ]
    assert all(item["fallbackComponentName"] == _ROW_19 for item in attachments
               if item["target"] == "add-document-dialog")
    # Hai tệp gộp nhiều giấy → cảnh báo gợi ý bật tách; đủ văn bản căn cứ, Đơn, Giấy chứng nhận → không cảnh báo thiếu.
    assert len(warnings) == 2 and all("gộp nhiều giấy tờ" in text for text in warnings)


def test_table_with_dedicated_rows_routes_each_document_to_its_row():
    files = _files(["don.pdf", "gcn.pdf", "thoa-thuan.pdf", "uq.pdf", "to-khai.pdf"])
    types = {0: ["don"], 1: ["gcn"], 2: ["can_cu"], 3: ["authorization"], 4: ["to_khai"]}
    attachments, warnings, _ = planner.build_plan_items(files, None, types, _COMPONENTS_FULL)
    assert [(item["fileIndex"], _place(item)) for item in attachments] == [
        (0, 1), (1, 2), (2, 3), (3, 4), (4, "Tờ khai thuế, lệ phí trước bạ")]
    assert [item["loaiBan"] for item in attachments[:4]] == ["Bản chính", "Bản chính", "Bản sao", "Bản chính"]
    assert attachments[-1]["fallbackComponentName"] == _COMPONENTS_FULL[2]["componentName"]
    assert warnings == []


def test_row_roles_prefer_basis_wording_over_certificate_mentions():
    rows = planner.portal_rows([{"index": 1, "componentName": "Một trong các văn bản sau: + Bản án … đã được cấp Giấy chứng "
                                                              "nhận đã cấp"},
                                {"index": 2, "componentName": "Bản gốc Giấy chứng nhận đã cấp"}])
    roles = planner.row_roles(rows)
    assert roles["can_cu"][0] == 1 and roles["gcn"][0] == 2


def test_without_portal_table_falls_back_to_process_19_row_and_warns():
    attachments, warnings, _ = planner.build_plan_items(_files(["thoa-thuan.pdf", "don.pdf", "gcn.pdf"]), None,
                                                        {0: ["can_cu"], 1: ["don"], 2: ["gcn"]})
    assert attachments[0]["componentIndex"] == 1 and _ROW_19.startswith(attachments[0]["componentName"])
    assert any("Không đọc được bảng thành phần hồ sơ" in text for text in warnings)


def test_unknown_goes_to_basis_row_and_missing_documents_warn():
    attachments, warnings, _ = planner.build_plan_items(_files(["la.pdf"]), None, {0: ["other"]}, _COMPONENTS_19)
    assert [(item["componentIndex"], item["documentName"]) for item in attachments] == [(1, "la")]
    assert "la.pdf" in warnings[0] and "dòng 1" in warnings[0]
    assert any("văn bản căn cứ" in text for text in warnings)
    assert any("Mẫu số 18" in text for text in warnings)
    assert any("Giấy chứng nhận" in text for text in warnings)


def test_synonyms():
    assert planner.doc_types(["thoa_thuan", "ban_an", "don_dang_ky", "to_khai_thue", "khai_sinh", "cccd"]) == [
        "can_cu", "don", "to_khai", "ho_tich", "identity"]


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


def test_split_sample_bundle_each_document_to_its_place_without_missing_pages(monkeypatch):
    """Tệp "Hs đất 1 trường.pdf" 15 trang: Đơn + 18a tr.1–3, tờ khai TNCN tr.4–6, SDĐPNN tr.7–8 và tr.9–10, LPTB tr.11–12,
    văn bản thỏa thuận tr.13–15 → thỏa thuận vào dòng của cổng, Đơn và tờ khai qua "+ Thêm giấy tờ"; đủ 15 trang."""
    from app.services import ocr

    text = "\n".join(f"───── Trang {n}/15 ─────\nnội dung trang {n}" for n in range(1, 16))

    async def fake_ocr(files):
        return [{"name": item["name"], "type": item["type"], "text": text} for item in files]

    async def fake_segment(pages_by_file):
        return {0: [(0, "Đơn đăng ký biến động"), (3, "Tờ khai thuế TNCN"), (6, "Tờ khai SDĐPNN"), (8, "Tờ khai SDĐPNN"),
                    (10, "Tờ khai lệ phí trước bạ"), (12, "Văn bản thỏa thuận chia tài sản chung")]}

    async def fake_classify_ocr(files):
        return [{"name": item["name"], "text": "ocr"} for item in files]

    async def fake_classify(documents, titles=None):
        types = {0: ["don"], 1: ["to_khai"], 2: ["to_khai"], 3: ["to_khai"], 4: ["to_khai"], 5: ["can_cu"]}
        return {item["index"]: types[item["index"]] for item in documents}

    monkeypatch.setattr(ocr, "ocr_per_file", fake_ocr)
    monkeypatch.setattr(khanh_hoa_tach_giay_to, "_segment", fake_segment)
    monkeypatch.setattr(planner, "_ocr_for_classify", fake_classify_ocr)
    monkeypatch.setattr(planner, "_classify_with_llm", fake_classify)
    files = [SimpleNamespace(name="Hs đất 1 trường.pdf", type="application/pdf", dataUrl=_pdf_data_url(15),
                             role="ho_so")]

    result = asyncio.run(attach.plan(files, {"splitDocuments": True,
                                             "attachmentContext": {"components": _COMPONENTS_19}}))

    def pages(first: int, last: int) -> list[dict]:
        return [{"fileIndex": 0, "pageIndexes": list(range(first, last + 1))}]

    assert [(_place(item), item["sourceSegments"]) for item in result["attachments"]] == [
        (1, pages(12, 14)),
        ("Đơn đăng ký biến động đất đai Mẫu số 18", pages(0, 2)),
        ("Tờ khai thuế, lệ phí trước bạ", pages(3, 5)),
        ("Tờ khai thuế, lệ phí trước bạ", pages(6, 7)),
        ("Tờ khai thuế, lệ phí trước bạ", pages(8, 9)),
        ("Tờ khai thuế, lệ phí trước bạ", pages(10, 11)),
    ]
    used = sorted(p for item in result["attachments"] for seg in item["sourceSegments"] for p in seg["pageIndexes"])
    assert used == list(range(15))
    assert not any(item.get("target") == "new" for item in result["attachments"])
    # Bốn tờ khai cùng một dòng "Thêm giấy tờ" → tên tài liệu đánh số để FE không bỏ tệp trùng tên.
    assert [item["documentName"] for item in result["attachments"][2:]] == [
        "Tờ khai thuế, lệ phí trước bạ", *(f"Tờ khai thuế, lệ phí trước bạ {n}" for n in range(2, 5))]


def test_split_failure_falls_back_to_whole_file(monkeypatch):
    from app.services import ocr

    async def fake_ocr(files):
        return [{"name": item["name"], "type": item["type"], "text": "ocr"} for item in files]

    async def broken_segment(pages_by_file):
        raise ValueError("JSON hỏng")

    async def fake_classify(documents, titles=None):
        return {0: ["can_cu", "gcn"]}

    monkeypatch.setattr(ocr, "ocr_per_file", fake_ocr)
    monkeypatch.setattr(khanh_hoa_tach_giay_to, "_segment", broken_segment)
    monkeypatch.setattr(planner, "_ocr_for_classify", fake_ocr)
    monkeypatch.setattr(planner, "_classify_with_llm", fake_classify)
    files = [SimpleNamespace(name="ho-so.pdf", type="application/pdf", dataUrl=_pdf_data_url(2), role="ho_so")]

    result = asyncio.run(attach.plan(files, {"splitDocuments": True,
                                             "attachmentContext": {"components": _COMPONENTS_19}}))

    assert [(_place(item), "sourceSegments" in item) for item in result["attachments"]] == [
        (1, False), ("Bản gốc Giấy chứng nhận đã cấp", False)]
    assert result["errors"][0].startswith("Tách giấy tờ: JSON hỏng")


# --------------------------------------------------------------------------------------
# ĐIỀN — hồ sơ mẫu Ngô Văn Trung (sheet "Mapping", cột "Dữ liệu mẫu")
# --------------------------------------------------------------------------------------
_HOME = {"tinh": "Bắc Ninh", "xa": "Phường Tam Sơn", "chiTietDuoiXa": "Tổ dân phố Tam Sơn"}
_NOI_DUNG = (
    "Có nhu cầu đăng ký cấp mới giấy chứng nhận quyền sử dụng đất: Nhận thoả thuận chia tài sản chung. Thửa đất số: 158; Tờ "
    "bản đồ số: 182; Diện tích: 215,6 m2"
)
_FACTS = dict(
    ChuHoSo_HoTen="NGÔ VĂN TRUNG",
    ChuHoSo_NgaySinh="15/06/1977",
    ChuHoSo_GioiTinh="Nam",
    ChuHoSo_SoDinhDanh="027077000123",
    ChuHoSo_NgayCap="10/05/2021",
    ChuHoSo_NoiCap="Cục Cảnh sát quản lý hành chính về trật tự xã hội",
    ChuHoSo_NoiCuTru=_HOME,
    Don_NoiDungDeNghi=_NOI_DUNG,
    ThuaDat_SoThua="158",
    ThuaDat_SoTo="182",
    ThuaDat_DiaChi="Xóm Mới, thôn Tam Sơn, xã Tam Sơn, thị xã Từ Sơn, tỉnh Bắc Ninh",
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

        assert values[key("identityNumber")] == "027077000123"
        assert values[key("identityDate")] == "10/05/2021"
        assert values[key("fullname")] == "NGÔ VĂN TRUNG"
        assert values[key("birthday")] == "15/06/1977"
        assert values[key("gender")] == "Nam"
    assert values["data[address]"] == values["data[ownerAddress]"] == "Tổ dân phố Tam Sơn"
    # Danh mục địa giới của BE ghi Bắc Ninh là thành phố trực thuộc TW (2026); FE so ô chọn sau khi bỏ tiền tố
    # "Tỉnh"/"Thành phố" (stripAdminPrefix) nên vẫn chọn đúng option "Tỉnh Bắc Ninh" của cổng như cột "Dữ liệu mẫu".
    assert values["data[province]"] == values["data[province1]"] == "Thành phố Bắc Ninh"
    assert values["data[district]"] == values["data[district1]"] == "Phường Tam Sơn"
    assert values["data[isOwnerDossier]"] is True and values["data[isCheckPostOfficerQBH]"] is True
    assert values["data[noidungyeucaugiaiquyet]"] == _NOI_DUNG
    # Khối vợ/chồng để trống (đồng sử dụng Ngô Văn Hải không phải vợ/chồng); địa chỉ thửa nguyên văn GCN.
    assert "data[test1]" not in values and "data[test2]" not in values
    assert values["data[diaChiThuaDat]"] == "Xóm Mới, thôn Tam Sơn, xã Tam Sơn, thị xã Từ Sơn, tỉnh Bắc Ninh"
    assert (values["data[test4]"], values["data[test5]"]) == ("182", "158")
    # Hồ sơ không có số điện thoại, email → ô cổng đổ sẵn theo tài khoản bị xoá, ô bắt buộc tô đỏ.
    marked = {item["name"] for item in fields if item.get("markEmpty")}
    assert "data[phoneNumber]" in marked and "data[email]" not in values
    assert warnings == []


def test_missing_request_paragraph_falls_back_to_procedure_name():
    fields, warnings = mapper.enrich(_facts(ThuaDat_SoThua="158", ThuaDat_SoTo="182"))
    values = _values(fields)
    assert values["data[noidungyeucaugiaiquyet]"] == (
        "Đăng ký biến động quyền sử dụng đất, quyền sở hữu tài sản gắn liền với đất – thửa đất số 158, tờ bản đồ số 182")
    assert warnings and "mục I Đơn đăng ký biến động Mẫu số 18" in warnings[0]


def test_schema_fields():
    assert {"Don_NoiDungDeNghi", "ThuaDat_DiaChi", "VoChong_HoTen", "ChuHoSo_Email"} <= ALLOWED
    assert COMPACT_COMP_BY_NAME["ThuaDat_DiaChi"] == "x-input"
    assert COMPACT_COMP_BY_NAME["ChuHoSo_NoiCuTru"] == "x-select-area"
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


def test_detect_by_province_domain():
    url = "https://dichvucong.quangtri.gov.vn/vi/padsvc/apply-online/abc"
    title = get_procedure(_KEY)["label"].removeprefix("Quảng Trị - ")
    assert _detect(url, title) == _KEY
    assert _detect("https://dichvucong.danang.gov.vn/vi/padsvc/apply-online/abc", title) != _KEY
    assert _detect("https://dichvucong.laocai.gov.vn/vi/padsvc/apply-online/abc", title) != _KEY


def test_registry_and_ke_khai_link_province_only():
    procedure = get_procedure(_KEY)
    assert procedure["supportsSplitDocuments"] is True and procedure["hasAttachmentStep"] is True
    assert procedure_province_slugs(procedure) == ["quangtri"]
    assert get_pipeline(_KEY).__module__.startswith(_MODULE + ".process")
    assert get_attach_pipeline(_KEY).__module__.startswith(_MODULE + ".attach")
    links = [link for link in KE_KHAI_LINKS if link["key"] == _KEY]
    assert len(links) == 1 and links[0]["code"] == "1.013980" and links[0]["label"] == procedure["label"]
    assert links[0]["provinceOnlyAgency"] is True and links[0]["agencySoToggle"] == "quangtri"


def test_dashboard_category_dat_dai():
    from app.dashboard.categories import BY_CODE

    assert BY_CODE["1.013980"] == "nong-nghiep-moi-truong"


def test_tro_ly_chi_tai_khoan_quang_tri_chon_tinh_dung_pipeline_loi():
    from app.channels.handfree import procedure_registry as handfree
    from app.channels.handfree.chat.field_review import registry as field_review_registry
    from app.channels.handfree.chat.procedure_picker.prompt import PROCEDURE_HINTS
    from app.channels.handfree.chat.script_mong import PROCEDURE_HMONG

    procedure = handfree.get_procedure(_KEY)
    core = get_procedure(_KEY)
    link = next(link for link in KE_KHAI_LINKS if link["key"] == _KEY)
    assert "Quảng Trị - " + procedure["label"] == core["label"] and procedure["detect"] == core["detect"]
    assert procedure["keKhaiUrl"] == link["url"] and handfree.procedure_code(procedure) == "1.013980"
    assert procedure["agencyProvinceOnly"] is True and procedure["agencyProvince"] == "Quảng Trị"
    assert procedure["bxdFlow"]["capability"] == "supportsBxdFlowQuangTri"
    assert procedure["supportsSplitDocuments"] is True
    assert field_review_registry.get(_KEY)["required"] == ()
    assert handfree.is_allowed_in_province(procedure, "quangtri")
    assert not handfree.is_allowed_in_province(procedure, "danang")
    assert handfree.get_pipeline(_KEY) is get_pipeline(_KEY)
    assert handfree.get_attach_pipeline(_KEY) is get_attach_pipeline(_KEY)
    assert PROCEDURE_HMONG[_KEY] and PROCEDURE_HINTS[_KEY]
    assert _KEY in handfree._TEN_DAY_DU_THEO_TINH["quangtri"]
    assert handfree.display_label(procedure, "quangtri") == procedure["label"]
    assert handfree.display_label(procedure, "danang") == procedure["shortLabel"]
    toggle = procedure["agencySoToggle"]
    assert toggle["accountProvince"] == "quangtri"
    assert toggle["so"]["agencyCardIncludesByWard"] == handfree._QT_THE_CHI_NHANH_THEO_XA
