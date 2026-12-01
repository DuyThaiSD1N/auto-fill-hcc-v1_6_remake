import asyncio
import base64
from types import SimpleNamespace

import fitz

from app.pipelines._shared import fold
from app.pipelines.tinh_tien_su_dung_dat_nd_50_2026_quang_tri import attach
from app.pipelines.tinh_tien_su_dung_dat_nd_50_2026_quang_tri.attach import planner as dispatcher
from app.pipelines.tinh_tien_su_dung_dat_nd_50_2026_quang_tri.attach.dinh_kem_khong_tach import planner
from app.pipelines.tinh_tien_su_dung_dat_nd_50_2026_quang_tri.attach.dinh_kem_khong_tach.prompt import SYSTEM_PROMPT
from app.pipelines.tinh_tien_su_dung_dat_nd_50_2026_quang_tri.attach.dinh_kem_tach import planner as tach
from app.pipelines.tinh_tien_su_dung_dat_nd_50_2026_quang_tri.attach.dinh_kem_tach.prompt import (
    SYSTEM_PROMPT as TACH_PROMPT,
)
from app.pipelines.tinh_tien_su_dung_dat_nd_50_2026_quang_tri.process import mapper
from app.pipelines.tinh_tien_su_dung_dat_nd_50_2026_quang_tri.process.schema import ALLOWED, UI_COMP_BY_NAME
from app.procedures.ke_khai_links import KE_KHAI_LINKS, procedure_province_slugs
from app.procedures.registry import PROCEDURES, get_attach_pipeline, get_pipeline, get_procedure

_KEY = "tinh-tien-su-dung-dat-nd-50-2026-quang-tri"
_PAGE = "Nội dung trang đủ dài để không bị coi là trang trắng của bản scan hồ sơ tính lại tiền sử dụng đất. " * 2


def _files(names: list[str]) -> list[dict]:
    return [{"name": name, "type": "application/pdf"} for name in names]


def _place(item: dict) -> int | str:
    return item.get("componentIndex") or item["componentName"]


# --------------------------------------------------------------------------------------
# ĐÍNH KÈM — KHÔNG TÁCH
# --------------------------------------------------------------------------------------
def test_sample_bundle_goes_once_to_row_1_and_warns_missing_notice():
    """Ảnh ánh xạ: một PDF gồm Đơn (tr.1–2), bản cam kết (tr.3), Giấy chứng nhận (tr.4–5) → dòng 1 một lần; dòng 2 bắt
    buộc mà hồ sơ chưa có thông báo nộp tiền → cảnh báo, không đính lại file vào dòng 2."""
    attachments, warnings, _ = planner.build_plan_items(_files(["ho-so.pdf"]), None, {0: ["van_ban_de_nghi", "gcn"]})
    assert [(_place(item), item["documentName"], item["target"]) for item in attachments] == [
        (1, "ho-so.pdf", "attp-row")]
    # Hai dòng đều bắt buộc, cổng tick sẵn: không bỏ tick dòng nào, giữ loại bản mặc định của cổng.
    assert "untickUnplannedRows" not in attachments[0] and "loaiBan" not in attachments[0]
    assert any("Dòng 2" in warning and "bắt buộc" in warning for warning in warnings)


def test_notice_receipt_and_bundled_notice():
    attachments, warnings, _ = planner.build_plan_items(
        _files(["don.pdf", "thong-bao.pdf", "bien-lai.pdf", "gop.pdf"]), None,
        {0: ["van_ban_de_nghi"], 1: ["thong_bao_nop_tien"], 2: ["chung_tu_nop_tien"],
         3: ["gcn", "thong_bao_nop_tien"]})
    assert [(item["fileIndex"], _place(item)) for item in attachments] == [
        (0, 1), (1, 2), (2, planner.BIEN_LAI), (3, 1), (3, 2)]
    receipt = attachments[2]
    assert receipt["target"] == "add-document-dialog" and receipt["needsAddComponent"] is True
    assert receipt["fallbackComponentName"] == planner._ROWS[1]
    assert not any("bắt buộc" in warning for warning in warnings)


def test_unknown_file_goes_to_row_1_with_original_name():
    attachments, warnings, _ = planner.build_plan_items(_files(["la.pdf"]), None, {0: ["other"]})
    assert [(_place(item), item["documentName"]) for item in attachments] == [(1, "la.pdf")]
    assert "la.pdf" in warnings[0]


def test_row_names_resolve_on_fe():
    rows = ["Văn bản đề nghị tính hoặc tính lại tiền sử dụng đất",
            "Thông báo nộp tiền sử dụng đất hoặc thông báo điều chỉnh thông báo nộp tiền sử dụng đất gửi cho người sử "
            "dụng đất"]
    for index, name in planner._ROWS.items():
        assert fold(name) in fold(rows[index - 1])
    assert fold(planner._ROWS[1]) not in fold(rows[1])


def test_prompts_list_every_type():
    for doc_type in list(planner._ROUTES) + ["other"]:
        assert doc_type in SYSTEM_PROMPT and doc_type in TACH_PROMPT
    assert "Quảng Trị" in SYSTEM_PROMPT and "Quảng Trị" in TACH_PROMPT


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

    monkeypatch.setattr(dispatcher, "plan_with_split", fake_tach)
    monkeypatch.setattr(dispatcher, "plan_without_split", fake_khong_tach)
    for options in ({"splitDocuments": True}, {}, None, {"splitDocuments": "true"}):
        asyncio.run(attach.plan([], options))
    assert calls == ["tach", "khong_tach", "khong_tach", "khong_tach"]


def test_split_groups_request_and_commitment_drops_blank_and_routes_notice():
    """Đơn (tr.1–2) + bản cam kết (tr.3) cùng loại → một tệp dòng 1; Giấy chứng nhận (tr.4–5) → dòng 1; trang trắng (tr.6)
    bỏ; thông báo nộp tiền (tr.7) → dòng 2."""
    pages = [_PAGE] * 7
    pages[5] = ""
    documents = {0: [(0, "van_ban_de_nghi", "Đơn đề nghị tính lại tiền sử dụng đất"), (2, "van_ban_de_nghi", "Bản cam kết"),
                     (3, "gcn", "Giấy chứng nhận quyền sử dụng đất"), (6, "thong_bao_nop_tien", "Thông báo nộp tiền")]}
    attachments, warnings, _ = tach.build_plan_items(_files(["ho-so.pdf"]), {0: pages}, documents)
    assert [(_place(item), item["documentName"], item["sourceSegments"][0]["pageIndexes"]) for item in attachments] == [
        (1, "Văn bản đề nghị tính lại tiền sử dụng đất", [0, 1, 2]),
        (1, "Giấy chứng nhận quyền sử dụng đất", [3, 4]),
        (2, "Thông báo nộp tiền", [6])]
    assert warnings == []


def test_split_plan_cuts_real_pdf_pages(monkeypatch):
    from app.services import ocr

    text = "\n".join(f"───── Trang {n}/3 ─────\n{_PAGE}" for n in range(1, 4))

    async def fake_ocr(files):
        return [{"name": item["name"], "type": item["type"], "text": text} for item in files]

    async def fake_chat(messages, **kwargs):
        return ('{"tep":[{"fileIndex":0,"giayTo":[{"trangDau":1,"docType":"van_ban_de_nghi","ten":"Đơn"},'
                '{"trangDau":3,"docType":"thong_bao_nop_tien","ten":"Thông báo nộp tiền"}]}]}')

    monkeypatch.setattr(ocr, "ocr_per_file", fake_ocr)
    monkeypatch.setattr(tach.client, "chat", fake_chat)
    files = [SimpleNamespace(name="ho-so.pdf", type="application/pdf", dataUrl=_pdf_data_url(3))]

    result = asyncio.run(attach.plan(files, {"splitDocuments": True}))

    assert [(item["componentIndex"], item["sourceSegments"]) for item in result["attachments"]] == [
        (1, [{"fileIndex": 0, "pageIndexes": [0, 1]}]), (2, [{"fileIndex": 0, "pageIndexes": [2]}])]


def test_split_falls_back_to_no_split_mode(monkeypatch):
    from app.services import ocr

    async def fake_ocr(files):
        return [{"name": item["name"], "type": item["type"], "text": "ocr"} for item in files]

    async def broken_segment(units):
        raise ValueError("JSON hỏng")

    async def fake_chat(messages, **kwargs):
        return '{"documents":[{"index":0,"docTypes":["van_ban_de_nghi"]}]}'

    monkeypatch.setattr(ocr, "ocr_per_file", fake_ocr)
    monkeypatch.setattr(planner, "_ocr_for_classify", fake_ocr)
    monkeypatch.setattr(tach, "_segment", broken_segment)
    monkeypatch.setattr(planner.client, "chat", fake_chat)
    files = [SimpleNamespace(name="ho-so.pdf", type="application/pdf", dataUrl="x")]

    result = asyncio.run(attach.plan(files, {"splitDocuments": True}))

    assert [(item["componentIndex"], "sourceSegments" in item) for item in result["attachments"]] == [(1, False)]
    assert result["errors"][0].startswith("Tách giấy tờ: JSON hỏng")


# --------------------------------------------------------------------------------------
# ĐIỀN
# --------------------------------------------------------------------------------------
_AREA = {"tinh": "Quảng Trị", "xa": "Phường Đông Hà", "chiTietDuoiXa": "12 Lê Lợi"}
_OWNER = dict(
    ChuHoSo_HoTen="LÊ THỊ HOA",
    ChuHoSo_NgaySinh="02/03/1955",
    ChuHoSo_SoDinhDanh="045155.000001",
    ChuHoSo_NgayCap="01/02/2022",
    ChuHoSo_NoiCap="Cục cảnh sát QLHC về TTXH",
    ChuHoSo_NoiCuTru=_AREA,
    ChuHoSo_DienThoai="0912.000.333",
    Don_TieuDe="ĐƠN ĐỀ NGHỊ TÍNH LẠI TIỀN SỬ DỤNG ĐẤT",
    Don_HoSoGoc="chuyển mục đích sử dụng đất",
    ThuaDat_SoThua="12",
    ThuaDat_SoTo="5",
    ThuaDat_DienTichDatO="150",
    ThuaDat_DiaChi={"tinh": "Quảng Trị", "xa": "Phường Đông Hà"},
    GCN_SoPhatHanh="CN1234",
    GCN_NgayCap="01/04/2026",
)


def _facts(**values) -> list[dict]:
    return [{"name": name, "value": value} for name, value in values.items()]


def _values(fields: list[dict]) -> dict:
    return {item["name"]: item["value"] for item in fields if not item.get("clear")}


def test_self_submit_fills_both_blocks_and_noi_dung_like_mapping():
    fields, warnings = mapper.enrich(_facts(**_OWNER))
    values = _values(fields)
    assert values["data[fullname]"] == values["data[ownerFullname]"] == "LÊ THỊ HOA"
    assert values["data[identityNumber]"] == values["data[ownerIdentityNumber]"] == "045155000001"
    assert values["data[identityAgency]"] == "Cục Cảnh sát quản lý hành chính về trật tự xã hội"
    assert values["data[gender]"] == values["data[ownerGender]"] == "Nữ"  # chữ số thứ 4 = 1
    assert values["data[phoneNumber]"] == "0912000333" and values["data[district1]"] == "Phường Đông Hà"
    assert values["data[isOwnerDossier]"] is True and values["data[isCheckPostOfficerQBH]"] is True
    # Đơn ghi số vào sổ vào ô "Số phát hành" → đưa về đúng "số vào sổ".
    assert values["data[noidungyeucaugiaiquyet]"] == (
        "Đề nghị tính lại tiền sử dụng đất theo khoản 2 Điều 12 Nghị định số 50/2026/NĐ-CP ngày 31/01/2026 và Nghị "
        "quyết số 254/2025/QH15 ngày 11/12/2025 đối với hồ sơ chuyển mục đích sử dụng đất của bà Lê Thị Hoa – thửa đất "
        "số 12, tờ bản đồ số 5, diện tích đất ở 150 m², phường Đông Hà, tỉnh Quảng Trị (Giấy chứng nhận số vào sổ cấp "
        "GCN CN1234, cấp ngày 01/04/2026)")
    assert not {"data[test1]", "data[test2]", "data[test4]", "data[diaChiThuaDat]"} & set(values)
    assert warnings == []


def test_gcn_issue_and_book_numbers_and_tinh_tien_lead():
    facts = {**_OWNER, "GCN_SoPhatHanh": "AB 01234567", "GCN_SoVaoSo": "CN 1234",
             "Don_TieuDe": "ĐƠN ĐỀ NGHỊ TÍNH TIỀN SỬ DỤNG ĐẤT"}
    text = _values(mapper.enrich(_facts(**facts))[0])["data[noidungyeucaugiaiquyet]"]
    assert text.startswith("Đề nghị tính tiền sử dụng đất theo khoản 2")
    assert text.endswith("(Giấy chứng nhận số phát hành AB 01234567, số vào sổ cấp GCN CN 1234, cấp ngày 01/04/2026)")


def test_missing_documents_clear_account_prefill():
    fields, warnings = mapper.enrich(_facts(ThuaDat_SoThua="12"))
    required = {item["name"] for item in fields if item.get("markEmpty")}
    assert required == set(mapper.REQUIRED_BLANK)
    assert warnings and "Thiếu tên chủ hồ sơ" in warnings[0]


def test_schema_has_no_parcel_block():
    assert {"Don_HoSoGoc", "GCN_SoPhatHanh", "ThuaDat_DienTichDatO", "ChuHoSo_HoTen"} <= ALLOWED
    assert "data[test1]" not in UI_COMP_BY_NAME and "data[noidungyeucaugiaiquyet]" in UI_COMP_BY_NAME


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
    assert _detect("https://dichvucong.khanhhoa.gov.vn/vi/padsvc/apply-online/abc", title) != _KEY


def test_registry_and_ke_khai_link():
    procedure = get_procedure(_KEY)
    assert procedure["detect"]["urlScope"] == ["quangtri.gov.vn"]
    assert procedure["supportsSplitDocuments"] is True and procedure["hasAttachmentStep"] is True
    assert procedure_province_slugs(procedure) == ["quangtri"]
    assert get_pipeline(_KEY).__module__.startswith("app.pipelines.tinh_tien_su_dung_dat_nd_50_2026_quang_tri.process")
    assert get_attach_pipeline(_KEY).__module__.startswith(
        "app.pipelines.tinh_tien_su_dung_dat_nd_50_2026_quang_tri.attach")
    links = [link for link in KE_KHAI_LINKS if link["key"] == _KEY]
    assert len(links) == 1 and links[0]["code"] == "1.115148" and links[0]["label"] == procedure["label"]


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
    assert procedure["keKhaiUrl"] == link["url"] and handfree.procedure_code(procedure) == "1.115148"
    assert procedure["bxdFlow"]["capability"] == "supportsBxdFlowQuangTri"
    assert procedure["agencyProvince"] == "Quảng Trị" and "agencyProvinceOnly" not in procedure
    assert field_review_registry.get(_KEY)["required"] == ()
    assert handfree.is_allowed_in_province(procedure, "quangtri")
    assert not handfree.is_allowed_in_province(procedure, "khanhhoa")
    assert handfree.get_pipeline(_KEY) is get_pipeline(_KEY)
    assert handfree.get_attach_pipeline(_KEY) is get_attach_pipeline(_KEY)
    assert PROCEDURE_HMONG[_KEY] and PROCEDURE_HINTS[_KEY]
