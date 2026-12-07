import asyncio
import base64
import re
from types import SimpleNamespace

import fitz
import pytest

from app.pipelines._shared import fold
from app.pipelines._shared import khanh_hoa_tach_giay_to
from app.pipelines.dang_ky_dat_dai_lan_dau_khanh_hoa.attach.prompt import SYSTEM_PROMPT as KH_ATTACH_PROMPT
from app.pipelines.dang_ky_dat_dai_lan_dau_to_chuc_quang_tri import attach
from app.pipelines.dang_ky_dat_dai_lan_dau_to_chuc_quang_tri.attach import planner as dispatcher
from app.pipelines.dang_ky_dat_dai_lan_dau_to_chuc_quang_tri.attach.dinh_kem_khong_tach import planner
from app.pipelines.dang_ky_dat_dai_lan_dau_to_chuc_quang_tri.process import mapper
from app.pipelines.dang_ky_dat_dai_lan_dau_to_chuc_quang_tri.process.schema import ALLOWED, UI_COMP_BY_NAME
from app.procedures.ke_khai_links import KE_KHAI_LINKS, procedure_province_slugs
from app.procedures.registry import PROCEDURES, get_attach_pipeline, get_pipeline, get_procedure

_KEY = "dang-ky-dat-dai-lan-dau-to-chuc-quang-tri"

_RA_SOAT = "Báo cáo kết quả rà soát hiện trạng sử dụng đất theo Mẫu số 15d ban hành kèm theo Nghị định số 151/2025/NĐ-CP."
_SO_DO = "- Sơ đồ hoặc bản trích lục bản đồ địa chính hoặc mảnh trích đo bản đồ địa chính thửa đất (nếu có)."
_THIET_KE = (
    "Hồ sơ thiết kế xây dựng công trình đã được cơ quan chuyên môn về xây dựng thẩm định hoặc đã có văn bản chấp thuận "
    "kết quả nghiệm thu hoàn thành hạng mục công trình, công trình xây dựng theo quy định của pháp luật về xây dựng đối "
    "với trường hợp chứng nhận quyền sở hữu công trình xây dựng trên đất nông nghiệp mà chủ sở hữu công trình không có "
    "một trong các loại giấy tờ quy định tại Điều 149 Luật Đất đai hoặc công trình được miễn giấy phép xây dựng theo quy "
    "định của pháp luật về xây dựng.")
_QUAN_DOI = (
    "Quyết định vị trí đóng quân hoặc văn bản giao cơ sở nhà đất hoặc địa điểm công trình quốc phòng, an ninh được cấp "
    "có thẩm quyền phê duyệt cho đơn vị quân đội, đơn vị công an, đơn vị sự nghiệp công lập thuộc Quân đội nhân dân, "
    "Công an nhân dân; doanh nghiệp nhà nước do Bộ Quốc phòng, Bộ Công an được giao quản lý, sử dụng đất, công trình gắn "
    "liền với đất.")
_TAI_CHINH = ("Chứng từ thực hiện nghĩa vụ tài chính, giấy tờ liên quan đến việc miễn, giảm nghĩa vụ tài chính về đất "
              "đai, tài sản gắn liền với đất (nếu có).")
_DAI_DIEN = ("Văn bản về việc đại diện theo quy định của pháp luật về dân sự đối với trường hợp thực hiện thủ tục đăng "
             "ký đất đai, tài sản gắn liền với đất thông qua người đại diện.")
_THOA_THUAN = ("Văn bản thỏa thuận về việc cấp chung một Giấy chứng nhận đối với trường hợp có nhiều người chung quyền "
               "sử dụng đất, chung quyền sở hữu tài sản gắn liền với đất.")
_DON = "Đơn đăng ký đất đai, tài sản gắn liền với đất"

# Cột "Tên giấy tờ" đúng thứ tự DOM của hai nhóm quy trình (file mapping, sheet 1/2 và 3/4).
_ROWS_KHONG_NOP_TIEN = [_RA_SOAT, _SO_DO, _THIET_KE, _QUAN_DOI, _TAI_CHINH, _DAI_DIEN, _THOA_THUAN, _DON]
_ROWS_PHAI_NOP_TIEN = [_SO_DO, _RA_SOAT, _TAI_CHINH, _THIET_KE, _QUAN_DOI, _THOA_THUAN, _DAI_DIEN, _DON]


def _fe_fold(value: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"\s*[-–—]+\s*", " ", fold(value))).strip()


def _fe_matches(row_text: str, name: str) -> bool:
    row, want = _fe_fold(row_text), _fe_fold(name)
    return row == want or want in row or row in want


def _fe_find_row(rows: list[str], name: str, index: int) -> int | None:
    """Như findAttachmentRowByComponent của FE: dòng theo STT trước, không khớp tên mới dò dòng khớp đầu tiên."""
    if 1 <= index <= len(rows) and _fe_matches(rows[index - 1], name):
        return index
    return next((stt for stt, row in enumerate(rows, start=1) if _fe_matches(row, name)), None)


def _files(names: list[str]) -> list[dict]:
    return [{"name": name, "type": "application/pdf"} for name in names]


# --------------------------------------------------------------------------------------
# ĐÍNH KÈM — KHÔNG TÁCH
# --------------------------------------------------------------------------------------
def test_sample_four_files_follow_attachment_mapping():
    """Ảnh ánh xạ: Đơn, danh sách người sử dụng chung, file Đơn gộp CCCD → dòng 8 "1 Bản chính", mỗi file một lần;
    file chỉ có CCCD → "+ Thêm giấy tờ" 1 Bản sao."""
    attachments, warnings, _ = planner.build_plan_items(
        _files(["don.pdf", "ds-kem-theo-don.pdf", "don-kem-cccd.pdf", "cc.pdf"]), None,
        {0: ["don_dang_ky"], 1: ["don_dang_ky"], 2: ["don_dang_ky", "identity"], 3: ["identity"]})

    rows = [item for item in attachments if item["target"] == "attp-row"]
    assert [(item["fileIndex"], item["componentIndex"], item["loaiBan"]) for item in rows] == [
        (0, 8, "Bản chính"), (1, 8, "Bản chính"), (2, 8, "Bản chính")]
    assert all(item["untickUnplannedRows"] is True for item in rows)
    assert rows[2]["documentName"] == "don-kem-cccd.pdf"  # file gộp giữ tên gốc
    added = attachments[3]
    assert added["target"] == "add-document-dialog" and added["needsAddComponent"] is True
    assert (added["componentName"], added["loaiBan"], added["quantity"]) == ("Căn cước công dân", "Bản sao", 1)
    assert added["documentName"] == "Căn cước công dân"
    assert added["fallbackComponentName"] == _DON
    assert len(warnings) == 1 and "don-kem-cccd.pdf" in warnings[0] and "đã nộp chung" in warnings[0]


def test_separate_documents_go_to_their_own_rows():
    attachments, warnings, _ = planner.build_plan_items(
        _files(["a.pdf", "b.pdf", "c.pdf", "d.pdf", "e.pdf", "f.pdf"]), None,
        {0: ["manh_trich_do"], 1: ["ho_so_thiet_ke_xay_dung"], 2: ["chung_tu_tai_chinh"], 3: ["to_khai_thue"],
         4: ["authorization"], 5: ["thoa_thuan_cap_chung"]})
    assert [item["componentIndex"] for item in attachments] == [2, 3, 5, 5, 6, 7]
    assert warnings == []


def test_documents_without_row_go_through_add_document():
    attachments, _, _ = planner.build_plan_items(_files(["hd.pdf", "dk.pdf"]), None,
                                                 {0: ["giay_to_chuyen_quyen"], 1: ["giay_to_dieu_137"]})
    assert [(item["target"], item["componentName"]) for item in attachments] == [
        ("add-document-dialog", "Giấy tờ chuyển quyền sử dụng đất"),
        ("add-document-dialog", "Giấy tờ về quyền sử dụng đất theo Điều 137")]


def test_unknown_goes_to_don_row_with_original_name():
    attachments, warnings, _ = planner.build_plan_items(_files(["la.pdf"]), None, {0: ["other"]})
    assert [(item["componentIndex"], item["documentName"]) for item in attachments] == [(8, "la")]
    assert "la.pdf" in warnings[0]


def test_shared_users_list_alone_still_goes_to_don_row():
    """Danh sách người sử dụng chung (Mẫu 13a) đứng riêng file, LLM không trả kết quả → luật chữ OCR đưa về dòng Đơn."""
    ocr = [{"name": "ds.pdf", "text": "Mẫu số 13a. DANH SÁCH NHỮNG NGƯỜI SỬ DỤNG CHUNG THỬA ĐẤT, SỞ HỮU CHUNG TÀI SẢN"}]
    attachments, warnings, classified = planner.build_plan_items(_files(["ds.pdf"]), ocr, {0: []})
    assert attachments[0]["componentIndex"] == 8 and warnings == []
    assert classified[0]["source"] == "rule"


def test_llm_other_is_kept_over_text_rule():
    """LLM-first: LLM trả other thì giữ other (dòng Đơn + cảnh báo), luật chữ OCR không đè."""
    ocr = [{"name": "ds.pdf", "text": "Mẫu số 13a. DANH SÁCH NHỮNG NGƯỜI SỬ DỤNG CHUNG THỬA ĐẤT, SỞ HỮU CHUNG TÀI SẢN"}]
    attachments, warnings, _ = planner.build_plan_items(_files(["ds.pdf"]), ocr, {0: ["other"]})
    assert attachments[0]["componentIndex"] == 8 and attachments[0]["detectedType"] == "other"
    assert any("'ds.pdf'" in w for w in warnings)


@pytest.mark.parametrize("rows", [_ROWS_KHONG_NOP_TIEN, _ROWS_PHAI_NOP_TIEN])
def test_component_names_resolve_to_one_row_in_both_orders(rows):
    """Hai nhóm quy trình xếp 8 dòng khác thứ tự: mỗi tên khai chỉ khớp đúng một dòng, FE dò theo tên khi STT lệch."""
    for stt, name in planner._ROWS.items():
        found = _fe_find_row(rows, name, stt)
        assert found is not None and rows[found - 1] == _ROWS_KHONG_NOP_TIEN[stt - 1], stt
        assert sum(_fe_matches(row, name) for row in rows) == 1, stt
    assert not {1, 4} & set(planner._ROWS)  # báo cáo rà soát (UBND xã lập), đơn vị quân đội: không bao giờ đính


def test_routes_cover_every_khanh_hoa_doc_type():
    """Bộ loại giấy dùng chung với bản Khánh Hòa: mọi loại prompt phân loại trả về đều có chỗ ở thủ tục này."""
    allowed = KH_ATTACH_PROMPT.split("<allowed_types>")[1].split("</allowed_types>")[0]
    types = {item.strip() for item in allowed.split("|")} - {"other"}
    assert types == set(planner._ROUTES)
    assert {place for place, _, _ in planner._ROUTES.values() if isinstance(place, int)} <= set(planner._ROWS)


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


def _patch_split(monkeypatch, starts, types_by_virtual_index):
    from app.services import ocr

    text = "\n".join(f"───── Trang {n}/4 ─────\nnội dung trang {n}" for n in range(1, 5))

    async def fake_ocr(files):
        return [{"name": item["name"], "type": item["type"], "text": text} for item in files]

    async def fake_segment(pages_by_file):
        return starts

    async def fake_classify_ocr(files):
        return [{"name": item["name"], "text": "ocr"} for item in files]

    async def fake_classify(documents, titles=None):
        return {item["index"]: types_by_virtual_index[item["index"]] for item in documents}

    monkeypatch.setattr(ocr, "ocr_per_file", fake_ocr)
    monkeypatch.setattr(khanh_hoa_tach_giay_to, "_segment", fake_segment)
    monkeypatch.setattr(planner, "_ocr_for_classify", fake_classify_ocr)
    monkeypatch.setattr(planner, "_classify_with_llm", fake_classify)


def test_split_each_document_to_its_place_without_missing_pages(monkeypatch):
    """Tách file Đơn gộp CCCD (ảnh ánh xạ file 3): Đơn tr.1–2 → dòng 8, CCCD hai người tr.3–4 → "+ Thêm giấy tờ"."""
    _patch_split(monkeypatch, {0: [(0, "Đơn đăng ký đất đai"), (2, "Căn cước công dân")]},
                 {0: ["don_dang_ky"], 1: ["identity"]})
    files = [SimpleNamespace(name="don-kem-cccd.pdf", type="application/pdf", dataUrl=_pdf_data_url(4), role="ho_so")]

    result = asyncio.run(attach.plan(files, {"splitDocuments": True}))

    assert [(item["target"], item.get("componentIndex"), item["sourceSegments"]) for item in result["attachments"]] == [
        ("attp-row", 8, [{"fileIndex": 0, "pageIndexes": [0, 1]}]),
        ("add-document-dialog", None, [{"fileIndex": 0, "pageIndexes": [2, 3]}])]
    covered = {p for item in result["attachments"] for seg in item["sourceSegments"] for p in seg["pageIndexes"]}
    assert covered == {0, 1, 2, 3}


def test_split_failure_falls_back_to_whole_file(monkeypatch):
    from app.services import ocr

    async def fake_ocr(files):
        return [{"name": item["name"], "type": item["type"], "text": "ocr"} for item in files]

    async def broken_segment(pages_by_file):
        raise ValueError("JSON hỏng")

    async def fake_classify(documents, titles=None):
        return {0: ["don_dang_ky", "identity"]}

    monkeypatch.setattr(ocr, "ocr_per_file", fake_ocr)
    monkeypatch.setattr(khanh_hoa_tach_giay_to, "_segment", broken_segment)
    monkeypatch.setattr(planner, "_ocr_for_classify", fake_ocr)
    monkeypatch.setattr(planner, "_classify_with_llm", fake_classify)
    files = [SimpleNamespace(name="ho-so.pdf", type="application/pdf", dataUrl=_pdf_data_url(2), role="ho_so")]

    result = asyncio.run(attach.plan(files, {"splitDocuments": True}))

    assert [(item["componentIndex"], "sourceSegments" in item) for item in result["attachments"]] == [(8, False)]
    assert result["errors"][0].startswith("Tách giấy tờ: JSON hỏng")


# --------------------------------------------------------------------------------------
# ĐIỀN
# --------------------------------------------------------------------------------------
_HOME = {"tinh": "Quảng Trị", "xa": "Xã Cam Lộ", "chiTietDuoiXa": "Thôn Tân Lập (Nay thuộc Thôn Tân Hòa)"}
_OWNER = dict(
    ChuHoSo_HoTen="LÊ VĂN AN",
    ChuHoSo_NgaySinh="05/06/1980",
    ChuHoSo_GioiTinh="Nam",
    ChuHoSo_SoDinhDanh="045080012345",
    ChuHoSo_NgayCap="10/01/2025",
    ChuHoSo_NoiCap="BỘ CÔNG AN",
    ChuHoSo_NoiCuTru=_HOME,
    ChuHoSo_DienThoai="0912 345 678",
    VoChong_HoTen="TRẦN THỊ BÌNH",
    VoChong_SoDinhDanh="045185012346",
    ThuaDat_SoThua="12",
    ThuaDat_SoTo="5",
    ThuaDat_DienTich="250,5 m2",
    ThuaDat_SuDungChung="250,5",
    ThuaDat_SuDungRieng="0",
    ThuaDat_LoaiDat="ONT (đất ở tại nông thôn)",
    ThuaDat_ThoiDiemSuDung="Năm 2002",
    ThuaDat_ThoiHan="Lâu dài",
    ThuaDat_DiaChi=_HOME,
    ThuaDat_NguonGoc="nhận chuyển nhượng năm 2009",
    Don_KinhGui=["- UBND xã Cam Lộ", "- Phòng Kinh tế xã Cam Lộ"],
    Don_DeNghi=["b) Đề nghị cấp Giấy chứng nhận ☑"],
    Don_GiayToKem="(1) 02 bản căn cước công dân phô tô",
)


def _facts(**values) -> list[dict]:
    return [{"name": name, "value": value} for name, value in values.items()]


def _values(fields: list[dict]) -> dict:
    return {item["name"]: item["value"] for item in fields if not item.get("clear")}


def test_self_submit_fills_both_eforms_like_mapping():
    fields, warnings = mapper.enrich(_facts(**_OWNER))
    values = _values(fields)
    # Phần I / II: người sử dụng đất tự nộp.
    assert values["data[fullname]"] == values["data[ownerFullname]"] == "LÊ VĂN AN"
    assert values["data[identityNumber]"] == values["data[ownerIdentityNumber]"] == "045080012345"
    assert values["data[identityAgency]"] == "Bộ Công an"
    assert values["data[birthday]"] == "05/06/1980" and values["data[gender]"] == "Nam"
    assert values["data[phoneNumber]"] == "0912345678"
    assert values["data[address]"] == "Thôn Tân Lập (Nay thuộc Thôn Tân Hòa)"
    assert values["data[district]"] == values["data[district1]"] == "Xã Cam Lộ"
    assert values["data[isOwnerDossier]"] is True and values["data[isCheckPostOfficerQBH]"] is True
    # Phần III: đề nghị ở mục 4 Đơn + thửa đất.
    assert values["data[noidungyeucaugiaiquyet]"] == (
        "Đề nghị cấp Giấy chứng nhận – thửa đất số 12, tờ bản đồ số 5, Thôn Tân Lập (Nay thuộc Thôn Tân Hòa), xã Cam "
        "Lộ, tỉnh Quảng Trị")
    # Eform "không phải nộp tiền": người sử dụng chung + thửa đất.
    assert (values["data[test1]"], values["data[test2]"]) == ("045185012346", "TRẦN THỊ BÌNH")
    assert (values["data[test4]"], values["data[test5]"]) == ("5", "12")
    assert values["data[diaChiThuaDat]"] == "Thôn Tân Lập (Nay thuộc Thôn Tân Hòa), xã Cam Lộ, tỉnh Quảng Trị"
    # Eform "phải nộp tiền": bố cục Đơn đăng ký biến động.
    assert values["data[textField]"] == "UBND xã Cam Lộ; Phòng Kinh tế xã Cam Lộ"
    assert values["data[textField3]"] == "LÊ VĂN AN"
    assert values["data[textField4]"] == "Thôn Tân Lập (Nay thuộc Thôn Tân Hòa), xã Cam Lộ, tỉnh Quảng Trị"
    assert values["data[textArea1]"] == "Đề nghị cấp Giấy chứng nhận"
    assert values["data[textArea2]"] == (
        "Thửa đất số: 12; Tờ bản đồ số: 5; Địa chỉ: Thôn Tân Lập (Nay thuộc Thôn Tân Hòa), xã Cam Lộ, tỉnh Quảng Trị; "
        "Diện tích: 250,5 m², sử dụng chung: 250,5 m², sử dụng riêng: 0 m²; Mục đích sử dụng: ONT (đất ở tại nông "
        "thôn), từ thời điểm: Năm 2002; Thời hạn sử dụng: Lâu dài")
    assert values["data[textField8]"] == "Đăng ký đất đai, cấp Giấy chứng nhận lần đầu"
    assert values["data[textArea3]"] == "Không đề nghị ghi nợ tiền sử dụng đất"
    assert values["data[textArea4]"] == "(1) 02 bản căn cước công dân phô tô"
    assert values["data[checkbox]"] is True and values["data[checkbox1]"] is False
    assert {item["name"] for item in fields} <= set(UI_COMP_BY_NAME)
    assert warnings == []


def test_ghi_no_and_no_gcn_request_flip_the_ticks():
    fields, _ = mapper.enrich(_facts(**{**_OWNER, "Don_DeNghi": "a) Đề nghị đăng ký đất đai, tài sản gắn liền với đất; "
                                                                "c) Đề nghị ghi nợ tiền sử dụng đất"}))
    values = _values(fields)
    assert values["data[textArea1]"] == ("Đề nghị đăng ký đất đai, tài sản gắn liền với đất; Đề nghị ghi nợ tiền sử "
                                         "dụng đất")
    assert values["data[textArea3]"] == "Đề nghị ghi nợ tiền sử dụng đất"
    assert values["data[checkbox]"] is False and values["data[checkbox1]"] is True


def test_organization_owner_keeps_name_and_business_code():
    """Người sử dụng đất là tổ chức: chủ hồ sơ là tổ chức, mã số doanh nghiệp vào ô giấy tờ, không suy giới tính."""
    org = dict(ChuHoSo_HoTen="Công ty TNHH Nông sản Cam Lộ", ChuHoSo_SoDinhDanh="3200123456", ChuHoSo_NoiCuTru=_HOME,
               ChuHoSo_DienThoai="0233123456", ThuaDat_SoThua="7", ThuaDat_SoTo="3")
    fields, _ = mapper.enrich(_facts(**org))
    values = _values(fields)
    assert values["data[ownerFullname]"] == "Công ty TNHH Nông sản Cam Lộ"
    assert values["data[ownerIdentityNumber]"] == "3200123456"
    assert "data[ownerGender]" not in values and "data[gender]" not in values
    assert values["data[textField3]"] == "CÔNG TY TNHH NÔNG SẢN CAM LỘ"
    assert values["data[noidungyeucaugiaiquyet]"].startswith(
        "Đăng ký đất đai, cấp Giấy chứng nhận quyền sử dụng đất lần đầu – thửa đất số 7, tờ bản đồ số 3")
    # Không đọc được mục 4 Đơn → không tự tích "có / không có nhu cầu cấp GCN mới".
    assert "data[checkbox]" not in values and "data[textArea3]" not in values


def test_missing_documents_mark_required_blank():
    fields, warnings = mapper.enrich(_facts(ThuaDat_SoThua="12"))
    required = {item["name"] for item in fields if item.get("markEmpty")}
    assert required == {"data[identityNumber]", "data[fullname]", "data[phoneNumber]"}
    assert _values(fields)["data[noidungyeucaugiaiquyet]"] == (
        "Đăng ký đất đai, cấp Giấy chứng nhận quyền sử dụng đất lần đầu – thửa đất số 12")
    assert warnings and "Thiếu tên chủ hồ sơ" in warnings[0]


def test_schema_fields():
    assert {"Don_KinhGui", "Don_DeNghi", "Don_GiayToKem", "ThuaDat_SuDungChung", "ThuaDat_ThoiHan",
            "VoChong_HoTen"} <= ALLOWED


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


def test_detect_beats_ca_nhan_card_on_quang_tri_portal():
    url = "https://dichvucong.quangtri.gov.vn/vi/padsvc/apply-online/abc"
    title = get_procedure(_KEY)["label"].removeprefix("Quảng Trị - ")
    assert _detect(url, title) == _KEY
    ca_nhan = get_procedure("dang-ky-dat-dai-lan-dau-quang-tri")["label"].removeprefix("Quảng Trị - ")
    assert _detect(url, ca_nhan) == "dang-ky-dat-dai-lan-dau-quang-tri"
    assert _detect("https://dichvucong.khanhhoa.gov.vn/vi/padsvc/apply-online/abc", title) != _KEY


def test_registry_and_ke_khai_link():
    procedure = get_procedure(_KEY)
    assert procedure["detect"]["urlScope"] == ["quangtri.gov.vn"]
    assert procedure["supportsSplitDocuments"] is True and procedure["hasAttachmentStep"] is True
    assert procedure_province_slugs(procedure) == ["quangtri"]
    assert get_pipeline(_KEY).__module__.startswith("app.pipelines.dang_ky_dat_dai_lan_dau_to_chuc_quang_tri.process")
    assert get_attach_pipeline(_KEY).__module__.startswith(
        "app.pipelines.dang_ky_dat_dai_lan_dau_to_chuc_quang_tri.attach")
    links = [link for link in KE_KHAI_LINKS if link["key"] == _KEY]
    assert len(links) == 1 and links[0]["code"] == "1.012753" and links[0]["label"] == procedure["label"]
    # Cấp UBND phường/xã: DVCQG chọn Tỉnh + Xã.
    assert "provinceOnlyAgency" not in links[0] and "selectSo" not in links[0]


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
    assert procedure["keKhaiUrl"] == link["url"] and handfree.procedure_code(procedure) == "1.012753"
    assert procedure["bxdFlow"]["capability"] == "supportsBxdFlowQuangTri"
    assert procedure["agencyProvince"] == "Quảng Trị" and "agencyProvinceOnly" not in procedure
    assert procedure["supportsSplitDocuments"] is True
    assert field_review_registry.get(_KEY)["required"] == ()
    assert handfree.is_allowed_in_province(procedure, "quangtri")
    assert not handfree.is_allowed_in_province(procedure, "khanhhoa")
    assert handfree.get_pipeline(_KEY) is get_pipeline(_KEY)
    assert handfree.get_attach_pipeline(_KEY) is get_attach_pipeline(_KEY)
    assert PROCEDURE_HMONG[_KEY] and PROCEDURE_HINTS[_KEY]
