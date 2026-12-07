import asyncio
import base64
import re
from types import SimpleNamespace

import fitz

from app.pipelines._shared import fold
from app.pipelines._shared import khanh_hoa_tach_giay_to
from app.pipelines.dang_ky_dat_dai_lan_dau_quang_tri import attach
from app.pipelines.dang_ky_dat_dai_lan_dau_quang_tri.attach import planner as dispatcher
from app.pipelines.dang_ky_dat_dai_lan_dau_quang_tri.attach.dinh_kem_khong_tach import planner
from app.pipelines.dang_ky_dat_dai_lan_dau_quang_tri.process import mapper
from app.pipelines.dang_ky_dat_dai_lan_dau_quang_tri.process.schema import ALLOWED
from app.pipelines.dang_ky_dat_dai_lan_dau_khanh_hoa.attach.prompt import SYSTEM_PROMPT as KH_ATTACH_PROMPT
from app.procedures.ke_khai_links import KE_KHAI_LINKS, procedure_province_slugs
from app.procedures.registry import PROCEDURES, get_attach_pipeline, get_pipeline, get_procedure

_KEY = "dang-ky-dat-dai-lan-dau-quang-tri"

# Cột "Tên giấy tờ" của 20 dòng thành phần hồ sơ trên cổng Quảng Trị, đúng thứ tự DOM (ảnh ánh xạ).
_ROWS = [
    "Văn bản xác định các thành viên có chung quyền sử dụng đất của hộ gia đình đang sử dụng đất đối với trường hợp "
    "hộ gia đình đang sử dụng đất",
    "Giấy tờ về việc nhận thừa kế quyền sử dụng đất theo quy định của pháp luật về dân sự.",
    "Văn bản về việc đại diện theo quy định của pháp luật về dân sự đối với trường hợp thực hiện thủ tục đăng ký đất "
    "đai, tài sản gắn liền với đất thông qua người đại diện.",
    "Quyết định xử phạt vi phạm hành chính trong lĩnh vực đất đai; chứng từ nộp phạt của người sử dụng đất đối với "
    "trường hợp quy định tại điểm a khoản 6 Điều 25 Nghị định số 101/2024/NĐ-CP.",
    "Một trong các loại giấy tờ quy định tại Điều 137, khoản 1, khoản 5 Điều 148, khoản 1, khoản 5 Điều 149 Luật Đất "
    "đai, sơ đồ nhà ở, công trình xây dựng (nếu có).",
    "Chứng từ thực hiện nghĩa vụ tài chính, giấy tờ liên quan đến việc miễn, giảm nghĩa vụ tài chính về đất đai, tài "
    "sản gắn liền với đất (nếu có).",
    "Văn bản thỏa thuận về việc cấp chung một Giấy chứng nhận đối với trường hợp có nhiều người chung quyền sử dụng "
    "đất, chung quyền sở hữu tài sản gắn liền với đất",
    "Giấy tờ liên quan đến xử phạt vi phạm hành chính trong lĩnh vực đất đai đối với trường hợp có vi phạm hành chính "
    "trong lĩnh vực đất đai.",
    "Giấy tờ về giao đất không đúng thẩm quyền hoặc giấy tờ về việc mua, nhận thanh lý, hóa giá, phân phối nhà ở, công "
    "trình xây dựng gắn liền với đất theo quy định tại Điều 140 Luật Đất đai (nếu có).",
    "Hợp đồng hoặc văn bản thỏa thuận hoặc quyết định của Tòa án nhân dân về việc xác lập quyền đối với thửa đất liền "
    "kề kèm theo sơ đồ thể hiện vị trí, kích thước phần diện tích thửa đất liền kề được quyền sử dụng hạn chế.",
    "Hồ sơ thiết kế xây dựng công trình đã được cơ quan chuyên môn về xây dựng thẩm định hoặc đã có văn bản chấp "
    "thuận kết quả nghiệm thu hoàn thành hạng mục công trình, công trình xây dựng.",
    "Giấy tờ về việc chuyển quyền sử dụng đất, quyền sở hữu tài sản gắn liền với đất có chữ ký của bên chuyển quyền "
    "và bên nhận chuyển quyền đối với trường hợp nhận chuyển quyền sử dụng đất, quyền sở hữu nhà ở, công trình xây "
    "dựng mà chưa thực hiện thủ tục chuyển quyền theo quy định của pháp luật",
    "Giấy tờ về việc nhận thừa kế quyền sử dụng đất theo quy định của pháp luật về dân sự và giấy tờ về việc chuyển "
    "quyền sử dụng đất đối với trường hợp quy định tại khoản 4 Điều 45 Luật Đất đai.",
    "Thông báo xác nhận kết quả đăng ký đất đai.",
    "Một trong các loại giấy tờ quy định tại Điều 137, khoản 4, khoản 5 Điều 148, khoản 4, khoản 5 Điều 149 Luật Đất "
    "đai (nếu có).",
    "Giấy xác nhận của cơ quan có chức năng quản lý về xây dựng cấp huyện trước ngày 01 tháng 7 năm 2025 về đủ điều "
    "kiện tồn tại nhà ở, công trình xây dựng.",
    "Văn bản thỏa thuận về việc cấp chung một Giấy chứng nhận đối với trường hợp có nhiều người chung quyền sử dụng "
    "đất, chung quyền sở hữu tài sản gắn liền với đất.",
    "Mảnh trích đo bản đồ địa chính thửa đất (nếu có).",
    "Đơn đăng ký đất đai, tài sản gắn liền với đất",
    "Giấy tờ về việc nhận thừa kế quyền sử dụng đất theo quy định của pháp luật về dân sự đối với trường hợp nhận "
    "thừa kế quyền sử dụng đất chưa được cấp Giấy chứng nhận theo quy định pháp luật về đất đai.",
]


def _fe_fold(value: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"\s*[-–—]+\s*", " ", fold(value))).strip()


def _fe_matches(row_text: str, name: str) -> bool:
    row, want = _fe_fold(row_text), _fe_fold(name)
    return row == want or want in row or row in want


def _fe_find_row(name: str, index: int) -> int | None:
    """Như findAttachmentRowByComponent của FE: dòng theo STT trước, không khớp tên mới dò dòng khớp đầu tiên."""
    if 1 <= index <= len(_ROWS) and _fe_matches(_ROWS[index - 1], name):
        return index
    return next((stt for stt, row in enumerate(_ROWS, start=1) if _fe_matches(row, name)), None)


def _files(names: list[str]) -> list[dict]:
    return [{"name": name, "type": "application/pdf"} for name in names]


# --------------------------------------------------------------------------------------
# ĐÍNH KÈM — KHÔNG TÁCH
# --------------------------------------------------------------------------------------
def test_sample_four_files_follow_attachment_mapping():
    """Ảnh ánh xạ: Đơn + 2 tờ khai → 19; khai nhận / từ chối di sản + giấy chứng tử → 20; hợp đồng viết tay + văn bản
    cam kết → 12; bản mô tả ranh giới + phiếu đo đạc → 18. Mỗi file một lần, "1 Bản chính", dòng 6 nộp chung dòng 19."""
    attachments, warnings, _ = planner.build_plan_items(
        _files(["don.pdf", "thua-ke.pdf", "giay-to.pdf", "trich-do.pdf"]), None,
        {0: ["don_dang_ky", "to_khai_thue"], 1: ["thua_ke", "identity"], 2: ["giay_to_chuyen_quyen"],
         3: ["manh_trich_do"]})

    assert [(item["fileIndex"], item["componentIndex"]) for item in attachments] == [(0, 19), (1, 20), (2, 12), (3, 18)]
    assert {item["loaiBan"] for item in attachments} == {"Bản chính"}
    assert all(item["untickUnplannedRows"] is True and item["target"] == "attp-row" for item in attachments)
    assert attachments[0]["documentName"] == "don.pdf"  # file gộp giữ tên gốc
    assert attachments[1]["documentName"] == "Giấy tờ nhận thừa kế quyền sử dụng đất"
    assert len(warnings) == 1 and "dòng 6" in warnings[0] and "đã nộp chung" in warnings[0]


def test_separate_documents_go_to_their_own_rows():
    attachments, _, _ = planner.build_plan_items(
        _files(["a.pdf", "b.pdf", "c.pdf", "d.pdf", "e.pdf"]), None,
        {0: ["authorization"], 1: ["to_khai_thue"], 2: ["giay_to_dieu_137"], 3: ["thua_ke_chuyen_quyen"],
         4: ["identity"]})
    assert [item["componentIndex"] for item in attachments] == [3, 6, 5, 13, 19]


def test_unknown_goes_to_don_row_with_original_name():
    attachments, warnings, _ = planner.build_plan_items(_files(["la.pdf"]), None, {0: ["other"]})
    assert [(item["componentIndex"], item["documentName"]) for item in attachments] == [(19, "la")]
    assert "la.pdf" in warnings[0]


def test_component_names_resolve_to_their_own_row_on_fe():
    for row, name in planner._ROWS.items():
        assert _fe_find_row(name, row) == row, row
    # Dòng 2 (nộp chung dòng 20), 14 (cơ quan phát hành sau), 15/17 (trùng dòng 5/7) không bao giờ đính.
    assert not {2, 14, 15, 17} & set(planner._ROWS)
    assert {row for row, _ in planner._ROUTES.values()} <= set(planner._ROWS)


def test_routes_cover_every_khanh_hoa_doc_type():
    """Bộ loại giấy dùng chung với bản Khánh Hòa: mọi loại prompt phân loại trả về đều có dòng ở Quảng Trị."""
    allowed = KH_ATTACH_PROMPT.split("<allowed_types>")[1].split("</allowed_types>")[0]
    types = {item.strip() for item in allowed.split("|")} - {"other"}
    assert types == set(planner._ROUTES)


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


def test_split_each_document_to_its_row_without_missing_pages(monkeypatch):
    """Tách: Đơn (tr.1–2) → 19, tờ khai (tr.3) → 6, văn bản khai nhận di sản (tr.4) → 20; đủ 4 trang."""
    _patch_split(monkeypatch, {0: [(0, "Đơn đăng ký"), (2, "Tờ khai lệ phí trước bạ"), (3, "Văn bản khai nhận di sản")]},
                 {0: ["don_dang_ky"], 1: ["to_khai_thue"], 2: ["thua_ke"]})
    files = [SimpleNamespace(name="ho-so.pdf", type="application/pdf", dataUrl=_pdf_data_url(4), role="ho_so")]

    result = asyncio.run(attach.plan(files, {"splitDocuments": True}))

    assert [(item["componentIndex"], item["sourceSegments"]) for item in result["attachments"]] == [
        (19, [{"fileIndex": 0, "pageIndexes": [0, 1]}]), (6, [{"fileIndex": 0, "pageIndexes": [2]}]),
        (20, [{"fileIndex": 0, "pageIndexes": [3]}])]
    covered = {p for item in result["attachments"] for seg in item["sourceSegments"] for p in seg["pageIndexes"]}
    assert covered == {0, 1, 2, 3}


def test_split_don_keeps_its_name_and_row19_docs_use_split_names(monkeypatch):
    """req_d3cc268d8a4d (trợ lý) vs req_6891c0bb28fe (Auto Fill), 01/12/2026: cùng hồ sơ, đính khác nhau. LLM phân loại
    trả Đơn kèm loại của giấy Đơn nhắc tới → Đơn bị đặt tên "ho-so_trang_1-2.pdf" + cảnh báo gộp; trích lục khai tử lúc
    ra ``identity`` lúc ra ``other`` → tên tệp ảo / tên chung. Tách rồi thì mỗi tệp là một giấy, tên theo bước chia."""
    _patch_split(monkeypatch, {0: [(0, "Đơn đăng ký đất đai"), (1, "Căn cước công dân 035060003959"),
                                   (2, "Trích lục khai tử 83-2024-TLKT-BS"), (3, "Trích lục khai tử 57-TLKT")]},
                 {0: ["don_dang_ky", "to_khai_thue", "identity", "manh_trich_do"], 1: ["identity"], 2: ["other"],
                  3: ["identity"]})
    files = [SimpleNamespace(name="ho-so.pdf", type="application/pdf", dataUrl=_pdf_data_url(4), role="ho_so")]

    result = asyncio.run(attach.plan(files, {"splitDocuments": True}))

    assert [(item["componentIndex"], item["documentName"]) for item in result["attachments"]] == [
        (19, "Đơn đăng ký đất đai, tài sản gắn liền với đất"),
        (19, "Căn cước công dân 035060003959"),
        (19, "Trích lục khai tử 83-2024-TLKT-BS"),
        (19, "Trích lục khai tử 57-TLKT")]
    assert not any("gộp nhiều giấy" in msg for msg in result["errors"])
    assert result["extracted"]["classified"][0]["docTypes"] == ["don_dang_ky"]


def test_split_failure_keeps_bundle_rule_on_whole_file(monkeypatch):
    """Tách lỗi → đính nguyên tệp gốc: tệp gốc có thể gộp nhiều giấy thật → vẫn giữ tên gốc + cảnh báo đã nộp chung."""
    from app.services import ocr

    async def fake_ocr(files):
        return [{"name": item["name"], "type": item["type"], "text": "ocr"} for item in files]

    async def broken_segment(pages_by_file):
        raise ValueError("JSON hỏng")

    async def fake_classify(documents, titles=None):
        return {0: ["don_dang_ky", "manh_trich_do"]}

    monkeypatch.setattr(ocr, "ocr_per_file", fake_ocr)
    monkeypatch.setattr(khanh_hoa_tach_giay_to, "_segment", broken_segment)
    monkeypatch.setattr(planner, "_ocr_for_classify", fake_ocr)
    monkeypatch.setattr(planner, "_classify_with_llm", fake_classify)
    files = [SimpleNamespace(name="ho-so.pdf", type="application/pdf", dataUrl=_pdf_data_url(2), role="ho_so")]

    result = asyncio.run(attach.plan(files, {"splitDocuments": True}))

    assert result["attachments"][0]["documentName"] == "ho-so.pdf"
    assert any("đã nộp chung" in msg and "dòng 18" in msg for msg in result["errors"])


def test_split_failure_falls_back_to_whole_file(monkeypatch):
    from app.services import ocr

    async def fake_ocr(files):
        return [{"name": item["name"], "type": item["type"], "text": "ocr"} for item in files]

    async def broken_segment(pages_by_file):
        raise ValueError("JSON hỏng")

    async def fake_classify(documents, titles=None):
        return {0: ["don_dang_ky", "to_khai_thue"]}

    monkeypatch.setattr(ocr, "ocr_per_file", fake_ocr)
    monkeypatch.setattr(khanh_hoa_tach_giay_to, "_segment", broken_segment)
    monkeypatch.setattr(planner, "_ocr_for_classify", fake_ocr)
    monkeypatch.setattr(planner, "_classify_with_llm", fake_classify)
    files = [SimpleNamespace(name="ho-so.pdf", type="application/pdf", dataUrl=_pdf_data_url(2), role="ho_so")]

    result = asyncio.run(attach.plan(files, {"splitDocuments": True}))

    assert [(item["componentIndex"], "sourceSegments" in item) for item in result["attachments"]] == [(19, False)]
    assert result["errors"][0].startswith("Tách giấy tờ: JSON hỏng")


# --------------------------------------------------------------------------------------
# ĐIỀN
# --------------------------------------------------------------------------------------
_HOME = {"tinh": "Quảng Trị", "xa": "Phường Đông Hà", "chiTietDuoiXa": "12 Lê Lợi"}
_PARCEL = {"tinh": "Quảng Trị", "xa": "Phường Đông Hà", "chiTietDuoiXa": "Khu phố 3"}
_OWNER = dict(
    ChuHoSo_HoTen="TRẦN THỊ HOA",
    ChuHoSo_NgaySinh="2/3/1965",
    ChuHoSo_SoDinhDanh="045165000001",
    ChuHoSo_NgayCap="01/02/2021",
    ChuHoSo_NoiCap="Cục cảnh sát Quản lý hành chính về trật tự xã hội",
    ChuHoSo_NoiCuTru=_HOME,
    ChuHoSo_DienThoai="0912.000.222",
    ThuaDat_SoThua="12",
    ThuaDat_SoTo="5",
    ThuaDat_DienTich="120,5 m2",
    ThuaDat_LoaiDat="LUK",
    ThuaDat_DiaChi=_PARCEL,
    ThuaDat_XaCu="xã Đông Lương",
    ThuaDat_NguonGoc="nhận chuyển nhượng (hợp đồng ngày 01/02/2003) và nhận thừa kế (văn bản khai nhận di sản công "
                     "chứng ngày 03/04/2024)",
)


def _facts(**values) -> list[dict]:
    return [{"name": name, "value": value} for name, value in values.items()]


def _values(fields: list[dict]) -> dict:
    return {item["name"]: item["value"] for item in fields if not item.get("clear")}


def _cleared(fields: list[dict]) -> set[str]:
    return {item["name"] for item in fields if item.get("clear")}


def test_self_submit_fills_both_blocks_like_mapping():
    fields, warnings = mapper.enrich(_facts(**_OWNER))
    values = _values(fields)
    for name in ("data[fullname]", "data[ownerFullname]", "data[test2]"):
        assert values[name] == "TRẦN THỊ HOA"  # giữ chữ in hoa như trên giấy
    for name in ("data[identityNumber]", "data[ownerIdentityNumber]", "data[test1]"):
        assert values[name] == "045165000001"
    assert values["data[identityDate]"] == values["data[ownerIdentityDate]"] == "01/02/2021"
    assert values["data[identityAgency]"] == "Cục Cảnh sát quản lý hành chính về trật tự xã hội"
    assert values["data[birthday]"] == values["data[ownerBirthday]"] == "02/03/1965"
    # Không giấy nào ghi giới tính → suy từ chữ số thứ 4 của số định danh (1 = Nữ).
    assert values["data[gender]"] == values["data[ownerGender]"] == "Nữ"
    assert values["data[phoneNumber]"] == "0912000222"
    assert values["data[address]"] == "12 Lê Lợi" and values["data[district1]"] == "Phường Đông Hà"
    assert values["data[isOwnerDossier]"] is True and values["data[isCheckPostOfficerQBH]"] is True
    assert values["data[noidungyeucaugiaiquyet]"] == (
        "Đăng ký đất đai, cấp Giấy chứng nhận quyền sử dụng đất lần đầu cho bà Trần Thị Hoa – thửa đất số 12, tờ bản "
        "đồ số 5, diện tích 120,5 m² (LUK), địa chỉ Khu phố 3, phường Đông Hà, tỉnh Quảng Trị; nguồn gốc: nhận chuyển "
        "nhượng (hợp đồng ngày 01/02/2003) và nhận thừa kế (văn bản khai nhận di sản công chứng ngày 03/04/2024).")
    assert values["data[diaChiThuaDat]"] == "Khu phố 3, phường Đông Hà, tỉnh Quảng Trị (xã Đông Lương cũ)"
    assert (values["data[test4]"], values["data[test5]"]) == ("5", "12")
    assert _cleared(fields) == {"data[email]", "data[ownerEmail]"}
    assert warnings == []


def test_spouse_goes_to_cmnd_block_when_present():
    fields, _ = mapper.enrich(_facts(**_OWNER, VoChong_HoTen="Lê Văn Bình", VoChong_SoDinhDanh="0450 6400 0002"))
    values = _values(fields)
    assert (values["data[test1]"], values["data[test2]"]) == ("045064000002", "Lê Văn Bình")


def test_authorized_submitter_and_cleared_account_prefill():
    agent = dict(NguoiNop_HoTen="Phạm Văn Cường", NguoiNop_SoDinhDanh="045090000003", NguoiNop_NgayCap="05/06/2025",
                 NguoiNop_NoiCap="Bộ Công an")
    fields, warnings = mapper.enrich(_facts(**_OWNER, **agent))
    values = _values(fields)
    assert values["data[fullname]"] == "Phạm Văn Cường" and values["data[ownerFullname]"] == "TRẦN THỊ HOA"
    assert values["data[gender]"] == "Nam"  # chữ số thứ 4 = 0
    assert values["data[isOwnerDossier]"] is False and "data[isCheckPostOfficerQBH]" not in values
    assert values["data[phoneNumber]"] == "0912000222" and len(warnings) == 1
    assert {"data[birthday]", "data[address]"} <= _cleared(fields)


def test_missing_documents_mark_required_and_keep_short_noi_dung():
    fields, warnings = mapper.enrich(_facts(ThuaDat_SoThua="12"))
    assert _values(fields)["data[noidungyeucaugiaiquyet]"] == (
        "Đăng ký đất đai, cấp Giấy chứng nhận quyền sử dụng đất lần đầu – thửa đất số 12.")
    required = {item["name"] for item in fields if item.get("markEmpty")}
    assert required == set(mapper.REQUIRED_BLANK)
    assert warnings and "Thiếu tên chủ hồ sơ" in warnings[0]


def test_schema_fields():
    assert {"ThuaDat_DienTich", "ThuaDat_LoaiDat", "ThuaDat_NguonGoc", "ThuaDat_XaCu", "VoChong_HoTen"} <= ALLOWED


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
    assert get_pipeline(_KEY).__module__.startswith("app.pipelines.dang_ky_dat_dai_lan_dau_quang_tri.process")
    assert get_attach_pipeline(_KEY).__module__.startswith("app.pipelines.dang_ky_dat_dai_lan_dau_quang_tri.attach")
    links = [link for link in KE_KHAI_LINKS if link["key"] == _KEY]
    assert len(links) == 1 and links[0]["code"] == "1.013978" and links[0]["label"] == procedure["label"]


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
    assert procedure["keKhaiUrl"] == link["url"] and handfree.procedure_code(procedure) == "1.013978"
    assert procedure["bxdFlow"]["capability"] == "supportsBxdFlowQuangTri"
    assert procedure["agencyProvince"] == "Quảng Trị" and "agencyProvinceOnly" not in procedure
    assert procedure["supportsSplitDocuments"] is True
    assert field_review_registry.get(_KEY)["required"] == ()
    assert handfree.is_allowed_in_province(procedure, "quangtri")
    assert not handfree.is_allowed_in_province(procedure, "khanhhoa")
    assert handfree.get_pipeline(_KEY) is get_pipeline(_KEY)
    assert handfree.get_attach_pipeline(_KEY) is get_attach_pipeline(_KEY)
    assert PROCEDURE_HMONG[_KEY] and PROCEDURE_HINTS[_KEY]
