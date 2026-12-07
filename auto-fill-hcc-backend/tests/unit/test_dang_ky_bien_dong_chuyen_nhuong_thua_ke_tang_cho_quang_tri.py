import asyncio
import base64
import re
from types import SimpleNamespace

import fitz

from app.pipelines._shared import fold
from app.pipelines._shared import khanh_hoa_tach_giay_to
from app.pipelines.dang_ky_bien_dong_chuyen_nhuong_thua_ke_tang_cho_khanh_hoa.attach.prompt import (
    SYSTEM_PROMPT as KH_ATTACH_PROMPT,
)
from app.pipelines.dang_ky_bien_dong_chuyen_nhuong_thua_ke_tang_cho_quang_tri import attach
from app.pipelines.dang_ky_bien_dong_chuyen_nhuong_thua_ke_tang_cho_quang_tri.attach import planner as dispatcher
from app.pipelines.dang_ky_bien_dong_chuyen_nhuong_thua_ke_tang_cho_quang_tri.attach.dinh_kem_khong_tach import planner
from app.pipelines.dang_ky_bien_dong_chuyen_nhuong_thua_ke_tang_cho_quang_tri.process import mapper
from app.pipelines.dang_ky_bien_dong_chuyen_nhuong_thua_ke_tang_cho_quang_tri.process.schema import ALLOWED
from app.procedures.ke_khai_links import KE_KHAI_LINKS, procedure_province_slugs
from app.procedures.registry import PROCEDURES, get_attach_pipeline, get_pipeline, get_procedure

_KEY = "dang-ky-bien-dong-chuyen-nhuong-thua-ke-tang-cho-quang-tri"

# Cột "Tên giấy tờ" của 13 dòng trên cổng Quảng Trị, đúng thứ tự DOM (file mapping).
_ROWS = [
    "Văn bản của người sử dụng đất đồng ý cho chủ sở hữu tài sản gắn liền với đất được chuyển nhượng, tặng cho, góp vốn "
    "bằng tài sản gắn liền với đất đối với trường hợp chuyển nhượng, tặng cho, góp vốn bằng tài sản gắn liền với đất mà "
    "chủ sở hữu tài sản không có quyền sử dụng đất đối với thửa đất đó.",
    "Mảnh trích đo bản đồ địa chính thửa đất đối với trường hợp người sử dụng đất có nhu cầu đo đạc để xác định lại kích "
    "thước các cạnh, diện tích của thửa đất.",
    "- Văn bản về việc đại diện theo quy định của pháp luật về dân sự đối với trường hợp thực hiện thủ tục đăng ký đất "
    "đai, tài sản gắn liền với đất thông qua người đại diện;",
    "Văn bản về việc cho thuê, cho thuê lại quyền sử dụng đất đối với trường hợp cho thuê, cho thuê lại quyền sử dụng đất "
    "trong dự án xây dựng kinh doanh kết cấu hạ tầng.",
    "Đơn đăng ký biến động đất đai, tài sản gắn liền với đất theo Mẫu số 18",
    "Hợp đồng hoặc văn bản về việc bán hoặc tặng cho hoặc để thừa kế hoặc góp vốn bằng tài sản gắn liền với đất theo quy "
    "định của pháp luật về dân sự đối với trường hợp đất thuê của Nhà nước theo hình thức thuê đất trả tiền hằng năm.",
    "Hợp đồng hoặc văn bản về việc chuyển quyền sử dụng đất, quyền sở hữu tài sản gắn liền với đất đối với trường hợp "
    "chuyển đổi, chuyển nhượng, thừa kế, góp vốn bằng quyền sử dụng đất, quyền sở hữu tài sản gắn liền với đất",
    "Văn bản tặng cho quyền sử dụng đất hoặc biên bản họp giữa đại diện thôn, ấp, làng, bản, tổ dân phố, điểm dân cư với "
    "người sử dụng đất về việc tặng cho quyền sử dụng đất và bản gốc Giấy chứng nhận đã cấp",
    "1. Bản gốc Giấy chứng nhận đã cấp.",
    "Văn bản thỏa thuận về việc cấp chung một Giấy chứng nhận quyền sử dụng đất, quyền sở hữu tài sản gắn liền với đất "
    "đối với trường hợp có nhiều người nhận chuyển quyền sử dụng đất.",
    "Văn bản của bên nhận thế chấp về việc đồng ý cho bên thế chấp được chuyển nhượng, tặng cho quyền sử dụng đất.",
    "Trường hợp có biên bản họp giữa Ủy ban nhân dân cấp xã với người sử dụng đất về việc tặng cho quyền sử dụng đất thì "
    "người sử dụng đất chỉ nộp bản gốc Giấy chứng nhận đã cấp cho Ủy ban nhân dân cấp xã nơi có đất.",
    "Bản vẽ tách thửa đất, hợp thửa đất theo Mẫu số 22 ban hành kèm theo Nghị định số 151/2025/NĐ-CP.",
]


def _fe_fold(value: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"\s*[-–—]+\s*", " ", fold(value))).strip()


def _fe_matches(row_text: str, name: str) -> bool:
    row, want = _fe_fold(row_text), _fe_fold(name)
    return row == want or want in row or row in want


def _fe_find_row(name: str, index: int) -> int | None:
    if 1 <= index <= len(_ROWS) and _fe_matches(_ROWS[index - 1], name):
        return index
    return next((stt for stt, row in enumerate(_ROWS, start=1) if _fe_matches(row, name)), None)


def _files(names: list[str]) -> list[dict]:
    return [{"name": name, "type": "application/pdf"} for name in names]


# --------------------------------------------------------------------------------------
# ĐÍNH KÈM — KHÔNG TÁCH
# --------------------------------------------------------------------------------------
_SAMPLE = ["don.pdf", "don-2.pdf", "don-2-trung.pdf", "uq.pdf", "hdcn.pdf", "gcn-1.pdf", "gcn-2.pdf", "lptb.pdf",
           "lptb-2.pdf", "tncn-2.pdf"]
_SAMPLE_TYPES = {0: ["don_bien_dong"], 1: ["don_bien_dong"], 2: ["don_bien_dong"], 3: ["authorization"],
                 4: ["hop_dong_chuyen_quyen"], 5: ["gcn"], 6: ["gcn"], 7: ["to_khai_thue"], 8: ["to_khai_thue"],
                 9: ["to_khai_thue"]}
_SAMPLE_OCR = [{"name": "lptb.pdf", "text": "Mẫu số 01/LPTB TỜ KHAI LỆ PHÍ TRƯỚC BẠ"},
               {"name": "lptb-2.pdf", "text": "Mẫu số: 01/LPTB TỜ KHAI LỆ PHÍ TRƯỚC BẠ (Áp dụng đối với nhà, đất)"},
               {"name": "tncn-2.pdf", "text": "Mẫu số: 03/BĐS-TNCN TỜ KHAI THUẾ THU NHẬP CÁ NHÂN"}]


def test_sample_ten_files_follow_attachment_mapping():
    """Ảnh ánh xạ: 3 Đơn → 5, ủy quyền → 3, hợp đồng → 7, 2 GCN → 9 (đều 1 Bản chính); 2 tờ khai LPTB → Thêm giấy tờ
    'Tờ khai lệ phí trước bạ', tờ khai TNCN → Thêm giấy tờ 'Tờ khai thuế thu nhập cá nhân'. Mỗi file một lần."""
    attachments, warnings, _ = planner.build_plan_items(_files(_SAMPLE), _SAMPLE_OCR, _SAMPLE_TYPES)

    rows = [(a["fileIndex"], a["componentIndex"]) for a in attachments if a["target"] == "attp-row"]
    assert rows == [(0, 5), (1, 5), (2, 5), (3, 3), (4, 7), (5, 9), (6, 9)]
    assert all(a["loaiBan"] == "Bản chính" and a["untickUnplannedRows"] is True
               for a in attachments if a["target"] == "attp-row")
    added = [(a["fileIndex"], a["componentName"], a["loaiBan"]) for a in attachments
             if a["target"] == "add-document-dialog"]
    assert added == [(7, "Tờ khai lệ phí trước bạ", "Bản chính"), (8, "Tờ khai lệ phí trước bạ", "Bản chính"),
                     (9, "Tờ khai thuế thu nhập cá nhân", "Bản chính")]
    assert all(a["fallbackComponentName"] == planner._ROWS[5] for a in attachments
               if a["target"] == "add-document-dialog")
    assert warnings == []


def test_unknown_goes_to_don_row_and_missing_core_documents_warn():
    attachments, warnings, _ = planner.build_plan_items(_files(["la.pdf"]), None, {0: ["other"]})
    assert [(a["componentIndex"], a["documentName"]) for a in attachments] == [(5, "la")]
    assert any("la.pdf" in w for w in warnings)
    assert sum("chưa có" in w for w in warnings) == 3


def test_bundled_file_once_with_original_name():
    attachments, warnings, _ = planner.build_plan_items(_files(["bo.pdf"]), None,
                                                        {0: ["don_bien_dong", "gcn", "hop_dong_chuyen_quyen"]})
    assert [(a["componentIndex"], a["documentName"]) for a in attachments] == [(5, "bo.pdf")]
    assert any("đã nộp chung" in w and "dòng 9" in w and "dòng 7" in w for w in warnings)


def test_to_khai_split_by_ocr_text():
    assert planner.route_to_khai("TỜ KHAI THUẾ THU NHẬP CÁ NHÂN 03/BĐS-TNCN") == ["Tờ khai thuế thu nhập cá nhân"]
    assert planner.route_to_khai("") == ["Tờ khai lệ phí trước bạ"]
    both = planner.route_to_khai("TỜ KHAI LỆ PHÍ TRƯỚC BẠ … TỜ KHAI THUẾ THU NHẬP CÁ NHÂN")
    assert both == ["Tờ khai lệ phí trước bạ", "Tờ khai thuế thu nhập cá nhân"]


def test_to_khai_thue_su_dung_dat_khong_thanh_le_phi_truoc_ba():
    """Req 30/11/2026: tờ khai thuế SĐĐ phi nông nghiệp / nông nghiệp từng bị gắn tên "Tờ khai lệ phí trước bạ"."""
    pnn = "Mẫu số: 01/TK-SDDPNN\nTỜ KHAI THUẾ SỬ DỤNG ĐẤT PHI NÔNG NGHIỆP\n(Áp dụng đối với hộ gia đình, cá nhân)"
    nn = "Mẫu số: 02/SDDNNN\nUBND PHƯỜNG A\nTỜ KHAI THUẾ SỬ DỤNG ĐẤT NÔNG NGHIỆP"
    assert planner.route_to_khai(pnn) == ["Tờ khai thuế sử dụng đất phi nông nghiệp"]
    assert planner.route_to_khai(nn) == ["Tờ khai thuế sử dụng đất nông nghiệp"]
    ocr = [{"name": "pnn.pdf", "text": pnn}, {"name": "nn.pdf", "text": nn}]
    attachments, warnings, _ = planner.build_plan_items(_files(["pnn.pdf", "nn.pdf"]), ocr,
                                                        {0: ["to_khai_thue"], 1: ["to_khai_thue"]})
    assert [(a["componentName"], a["documentName"]) for a in attachments] == [
        ("Tờ khai thuế sử dụng đất phi nông nghiệp", "Tờ khai thuế sử dụng đất phi nông nghiệp"),
        ("Tờ khai thuế sử dụng đất nông nghiệp", "Tờ khai thuế sử dụng đất nông nghiệp")]
    assert not any("gộp nhiều" in w for w in warnings)


def test_phieu_do_dac_llm_bo_sot_van_vao_dong_trich_do():
    text = "CỘNG HOÀ XÃ HỘI CHỦ NGHĨA VIỆT NAM\nPHIẾU XÁC NHẬN KẾT QUẢ ĐO ĐẠC HIỆN TRẠNG THỬA ĐẤT\n1. Thửa đất số"
    attachments, warnings, _ = planner.build_plan_items(_files(["do.pdf", "la.pdf"]),
                                                        [{"name": "do.pdf", "text": text}], {0: [], 1: ["other"]})
    assert [(a["componentIndex"], a["detectedType"]) for a in attachments] == [(2, "manh_trich_do"), (5, "other")]
    assert not any("'do.pdf'" in w for w in warnings) and any("'la.pdf'" in w for w in warnings)


def test_component_names_resolve_to_their_own_row_on_fe():
    for row, name in planner._ROWS.items():
        assert _fe_find_row(name, row) == row, row
    assert 12 not in planner._ROWS  # câu hướng dẫn, không phải giấy


def test_routes_cover_every_khanh_hoa_doc_type():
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


def test_split_each_document_to_its_place_without_missing_pages(monkeypatch):
    from app.services import ocr

    text = "\n".join(f"───── Trang {n}/4 ─────\nnội dung trang {n}" for n in range(1, 5))

    async def fake_ocr(files):
        return [{"name": item["name"], "type": item["type"], "text": text} for item in files]

    async def fake_segment(pages_by_file):
        return {0: [(0, "Đơn đăng ký biến động"), (1, "Giấy chứng nhận"), (3, "Tờ khai lệ phí trước bạ")]}

    async def fake_classify_ocr(files):
        return [{"name": item["name"], "text": "TỜ KHAI LỆ PHÍ TRƯỚC BẠ" if i == 2 else "ocr"}
                for i, item in enumerate(files)]

    async def fake_classify(documents, titles=None):
        types = {0: ["don_bien_dong"], 1: ["gcn"], 2: ["to_khai_thue"]}
        return {item["index"]: types[item["index"]] for item in documents}

    monkeypatch.setattr(ocr, "ocr_per_file", fake_ocr)
    monkeypatch.setattr(khanh_hoa_tach_giay_to, "_segment", fake_segment)
    monkeypatch.setattr(planner, "_ocr_for_classify", fake_classify_ocr)
    monkeypatch.setattr(planner, "_classify_with_llm", fake_classify)
    files = [SimpleNamespace(name="ho-so.pdf", type="application/pdf", dataUrl=_pdf_data_url(4), role="ho_so")]

    result = asyncio.run(attach.plan(files, {"splitDocuments": True}))

    assert [(a.get("componentIndex") or a["componentName"], a["sourceSegments"]) for a in result["attachments"]] == [
        (5, [{"fileIndex": 0, "pageIndexes": [0]}]), (9, [{"fileIndex": 0, "pageIndexes": [1, 2]}]),
        ("Tờ khai lệ phí trước bạ", [{"fileIndex": 0, "pageIndexes": [3]}])]


_REAL_TEXT = ("Nội dung đủ dài của một giấy tờ thật, có tiêu đề và nhiều thông tin người sử dụng đất, thửa đất số 12, "
              "tờ bản đồ số 3, địa chỉ thửa đất ở thôn Đông.")


def test_split_mat_sau_trang_gop_ve_giay_lien_truoc(monkeypatch):
    """Req 30/11/2026: LLM chia mặt sau gần trắng (chỉ còn dấu đỏ / chữ thấm) thành giấy riêng → `other` → dồn dòng Đơn.
    Bản Quảng Trị gộp trang đó về giấy liền trước; giấy thật đứng sau vẫn tách riêng."""
    from app.pipelines.dang_ky_bien_dong_chuyen_nhuong_thua_ke_tang_cho_quang_tri.attach.dinh_kem_tach import (
        planner as tach,
    )
    from app.services import ocr

    noise = "\n".join(["CÔNG VĂN", "ĐIỆN MÁY ÍT TỬ"] * 10)
    pages = [_REAL_TEXT, "UBND PHƯỜNG A", _REAL_TEXT, noise, _REAL_TEXT]
    text = "\n".join(f"───── Trang {n}/5 ─────\n{page}" for n, page in enumerate(pages, start=1))

    async def fake_ocr(files):
        return [{"name": item["name"], "type": item["type"], "text": text} for item in files]

    async def fake_segment(pages_by_file):
        return {0: [(0, "Giấy khai sinh"), (1, ""), (2, "Trích lục khai tử"), (3, "Công văn"), (4, "Phiếu đo đạc")]}

    async def fake_classify_ocr(files):
        return [{"name": item["name"], "text": "ocr"} for item in files]

    async def fake_classify(documents, titles=None):
        types = {0: ["identity"], 1: ["other"], 2: ["identity"], 3: ["other"], 4: ["manh_trich_do"]}
        return {item["index"]: types[item["index"]] for item in documents}

    monkeypatch.setattr(ocr, "ocr_per_file", fake_ocr)
    monkeypatch.setattr(khanh_hoa_tach_giay_to, "_segment", fake_segment)
    monkeypatch.setattr(planner, "_ocr_for_classify", fake_classify_ocr)
    monkeypatch.setattr(planner, "_classify_with_llm", fake_classify)
    files = [SimpleNamespace(name="ho-so.pdf", type="application/pdf", dataUrl=_pdf_data_url(5), role="ho_so")]

    result = asyncio.run(tach.plan(files, {"splitDocuments": True}))

    assert [(a["fileName"], a["sourceSegments"][0]["pageIndexes"], a["detectedType"]) for a in result["attachments"]] == [
        ("ho-so_trang_1-2.pdf", [0, 1], "identity"), ("ho-so_trang_3-4.pdf", [2, 3], "identity"),
        ("ho-so_trang_5.pdf", [4], "manh_trich_do")]
    assert not any("Chưa nhận diện" in e for e in result["errors"])
    assert any("đã gộp vào giấy liền trước" in e for e in result["errors"])


def test_trang_other_co_chu_that_khong_bi_gop():
    from app.pipelines.dang_ky_bien_dong_chuyen_nhuong_thua_ke_tang_cho_quang_tri.attach.dinh_kem_tach import (
        planner as tach,
    )

    items = [{"fileName": "a_trang_1.pdf", "detectedType": "identity",
              "sourceSegments": [{"fileIndex": 0, "pageIndexes": [0]}]},
             {"fileName": "a_trang_2.pdf", "detectedType": "other",
              "sourceSegments": [{"fileIndex": 0, "pageIndexes": [1]}]}]
    out, merged = tach.merge_blank_pages(items, {0: [_REAL_TEXT, _REAL_TEXT]})
    assert merged == [] and len(out) == 2
    assert tach.blank_page("") and tach.blank_page("UBND PHƯỜNG 18") and not tach.blank_page(_REAL_TEXT)


# --------------------------------------------------------------------------------------
# ĐIỀN
# --------------------------------------------------------------------------------------
_HOME = {"tinh": "Quảng Trị", "xa": "Xã Cam Lộ", "chiTietDuoiXa": "Thôn Đông"}
_AGENT_HOME = {"tinh": "Quảng Trị", "xa": "Phường Đông Hà", "chiTietDuoiXa": "Khu phố 3"}
_PARCEL = {"tinh": "Quảng Trị", "xa": "Xã Cam Lộ", "chiTietDuoiXa": "Thôn Đông"}
_FACTS = dict(
    ChuHoSo_HoTen="LÊ VĂN AN", ChuHoSo_NgaySinh="19/03/1986", ChuHoSo_SoDinhDanh="045086012345",
    ChuHoSo_NgayCap="03/02/2026", ChuHoSo_NoiCap="Bộ Công an", ChuHoSo_NoiCuTru=_HOME, ChuHoSo_DienThoai="0912 345 678",
    VoChong_HoTen="TRẦN THỊ BÌNH", VoChong_SoDinhDanh="045184012346",
    NguoiNop_HoTen="Phạm Văn Cường", NguoiNop_SoDinhDanh="045086099999", NguoiNop_NgayCap="17/03/2026",
    NguoiNop_NoiCap="Bộ Công an", NguoiNop_NoiCuTru=_AGENT_HOME,
    Don_NoiDungDeNghi="- Nhận chuyển nhượng quyền sử dụng đất số: CG 123456, số vào sổ cấp GCN: CH 01234 do Ủy ban nhân "
                      "dân huyện Cam Lộ cấp ngày 13/10/2017 - Tôi có nhu cầu chỉnh sửa trang bìa",
    ThuaDat_SoThua="01", ThuaDat_SoTo="18", ThuaDat_DiaChi=_PARCEL,
)


def _facts(**values) -> list[dict]:
    return [{"name": name, "value": value} for name, value in values.items()]


def _values(fields: list[dict]) -> dict:
    return {item["name"]: item["value"] for item in fields if not item.get("clear")}


def test_authorized_submitter_fills_like_mapping():
    fields, warnings = mapper.enrich(_facts(**_FACTS))
    values = _values(fields)
    assert values["data[fullname]"] == "Phạm Văn Cường" and values["data[identityNumber]"] == "045086099999"
    assert values["data[identityDate]"] == "17/03/2026" and values["data[address]"] == "Khu phố 3"
    assert values["data[isOwnerDossier]"] is False and values["data[isCheckPostOfficerQBH]"] is True
    assert values["data[ownerFullname]"] == "Lê Văn An" and values["data[ownerIdentityNumber]"] == "045086012345"
    assert values["data[ownerBirthday]"] == "19/03/1986" and values["data[district1]"] == "Xã Cam Lộ"
    # Bên được ủy quyền không ghi số điện thoại → dùng số mục 1.7 Đơn, có cảnh báo.
    assert values["data[phoneNumber]"] == values["data[ownerPhoneNumber]"] == "0912345678"
    assert len(warnings) == 1 and "số điện thoại" in warnings[0]
    assert values["data[noidungyeucaugiaiquyet]"].startswith("- Nhận chuyển nhượng quyền sử dụng đất số: CG 123456")
    assert values["data[noidungyeucaugiaiquyet]"].endswith("chỉnh sửa trang bìa")
    assert (values["data[test1]"], values["data[test2]"]) == ("045184012346", "Trần Thị Bình")
    assert values["data[diaChiThuaDat]"] == "Thôn Đông, xã Cam Lộ, tỉnh Quảng Trị"
    assert (values["data[test4]"], values["data[test5]"]) == ("18", "01")


def test_self_submit_ticks_owner_dossier_and_post_officer():
    facts = {k: v for k, v in _FACTS.items() if not k.startswith("NguoiNop_")}
    values = _values(mapper.enrich(_facts(**facts))[0])
    assert values["data[fullname]"] == "Lê Văn An"
    assert values["data[isOwnerDossier]"] is True and values["data[isCheckPostOfficerQBH]"] is True


def test_many_parcels_warn():
    _, warnings = mapper.enrich(_facts(**_FACTS, ThuaDat_ThuaKhac="thửa 01 tờ 15 (GCN CG 123457)"))
    assert any("nhiều thửa" in w and "tờ 15" in w for w in warnings)


def test_schema_fields():
    assert {"ThuaDat_ThuaKhac", "Don_NoiDungDeNghi", "VoChong_HoTen", "NguoiNop_HoTen"} <= ALLOWED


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
    assert _detect("https://dichvucong.ninhbinh.gov.vn/vi/padsvc/apply-online/abc", title) != _KEY


def test_registry_and_ke_khai_link_province_only():
    procedure = get_procedure(_KEY)
    assert procedure["supportsSplitDocuments"] is True and procedure_province_slugs(procedure) == ["quangtri"]
    assert get_pipeline(_KEY).__module__.startswith(
        "app.pipelines.dang_ky_bien_dong_chuyen_nhuong_thua_ke_tang_cho_quang_tri.process")
    assert get_attach_pipeline(_KEY).__module__.startswith(
        "app.pipelines.dang_ky_bien_dong_chuyen_nhuong_thua_ke_tang_cho_quang_tri.attach")
    link = next(link for link in KE_KHAI_LINKS if link["key"] == _KEY)
    assert link["code"] == "1.013831" and link["label"] == procedure["label"]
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
    assert procedure["keKhaiUrl"] == link["url"] and handfree.procedure_code(procedure) == "1.013831"
    assert procedure["agencyProvinceOnly"] is True and procedure["agencyProvince"] == "Quảng Trị"
    assert procedure["bxdFlow"]["capability"] == "supportsBxdFlowQuangTri"
    assert field_review_registry.get(_KEY)["required"] == ()
    assert handfree.is_allowed_in_province(procedure, "quangtri")
    assert not handfree.is_allowed_in_province(procedure, "ninhbinh")
    assert handfree.get_pipeline(_KEY) is get_pipeline(_KEY)
    assert PROCEDURE_HMONG[_KEY] and PROCEDURE_HINTS[_KEY]
