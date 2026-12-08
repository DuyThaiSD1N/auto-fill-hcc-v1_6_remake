"""1.014366 Quảng Trị - Đăng ký cấp đổi GCN (điểm h Mục 1 Phần VII Phần C) và đăng ký biến động đổi tên hoặc thay đổi thông
tin về người sử dụng đất, chủ sở hữu tài sản gắn liền với đất — cấp tỉnh, quy trình 27-ĐĐ-TC.CN-VPĐKĐĐ.

Hồ sơ mẫu Nhâm Đắc Đạt thay đổi địa chỉ thường trú + xác định lại diện tích (file
Mapping_DangKyBienDong_ThayDoiThongTin_NhamDacDat_DVC_QuangTri_KV6 + ảnh ánh xạ đính kèm): TP1 Đơn Mẫu 18 + MauBoSung (Phiếu
01a, Đơn Mẫu 16, Bảng 16a) → dòng 1, TP2 Giấy chứng nhận → dòng 2, TP3 mảnh trích đo → dòng 3, TP4 bản sao thẻ căn cước +
giấy xác nhận cư trú CT07 (một tệp, không tách) → dòng 4; bỏ tick dòng 5 (tự nộp); đều "Bản chính".
"""

import asyncio
import base64
from types import SimpleNamespace

import fitz

from app.pipelines._shared import fold
from app.pipelines._shared import khanh_hoa_tach_giay_to
from app.pipelines.cap_doi_gcn_va_dang_ky_bien_dong_doi_ten_quang_tri import attach
from app.pipelines.cap_doi_gcn_va_dang_ky_bien_dong_doi_ten_quang_tri.attach import planner as dispatcher
from app.pipelines.cap_doi_gcn_va_dang_ky_bien_dong_doi_ten_quang_tri.attach.dinh_kem_khong_tach import planner
from app.pipelines.cap_doi_gcn_va_dang_ky_bien_dong_doi_ten_quang_tri.attach.dinh_kem_khong_tach.prompt import (
    SYSTEM_PROMPT as ATTACH_PROMPT,
)
from app.pipelines.cap_doi_gcn_va_dang_ky_bien_dong_doi_ten_quang_tri.process import mapper
from app.pipelines.cap_doi_gcn_va_dang_ky_bien_dong_doi_ten_quang_tri.process.schema import (
    ALLOWED,
    COMPACT_COMP_BY_NAME,
    UI_COMP_BY_NAME,
)
from app.procedures.ke_khai_links import KE_KHAI_LINKS, procedure_province_slugs
from app.procedures.registry import PROCEDURES, get_attach_pipeline, get_pipeline, get_procedure

_KEY = "cap-doi-gcn-va-dang-ky-bien-dong-doi-ten-quang-tri"
_MODULE = "app.pipelines.cap_doi_gcn_va_dang_ky_bien_dong_doi_ten_quang_tri"
_KEY_DOI_TEN = "dang-ky-bien-dong-doi-ten-nguoi-su-dung-dat-quang-tri"  # 1.013833, tên gần giống
_KEY_TAI_SAN = "cap-doi-gcn-va-dang-ky-tai-san-gan-lien-thua-dat-quang-tri"  # 1.014367, cùng phần đầu tên
_KEY_CAP_DOI = "cap-doi-gcn-quyen-su-dung-dat-quang-tri"  # 1.012783

# Cột "Tên giấy tờ" của 5 dòng thành phần hồ sơ trên cổng (ảnh ánh xạ, sheet "Mapping" Phần V).
_ROWS = [
    "+ Đơn đăng ký biến động đất đai, tài sản gắn liền với đất theo Mẫu số 18 ban hành kèm theo Nghị định số "
    "151/2025/NĐ-CP.",
    "+ Giấy chứng nhận đã cấp.",
    "- Mảnh trích đo bản đồ địa chính thửa đất đối với trường hợp người sử dụng đất có nhu cầu đo đạc để xác định lại kích "
    "thước các cạnh, diện tích của thửa đất.",
    "- Bản sao hoặc bản chính giấy tờ chứng minh về việc đổi tên, thay đổi thông tin của người sử dụng đất, chủ sở hữu tài "
    "sản gắn liền với đất đối với trường hợp không khai thác, sử dụng thông tin trong Cơ sở dữ liệu quốc gia về dân cư.",
    "- Văn bản về việc đại diện theo quy định của pháp luật về dân sự đối với trường hợp thực hiện thủ tục đăng ký đất đai, "
    "tài sản gắn liền với đất thông qua người đại diện..",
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


# --------------------------------------------------------------------------------------
# ĐÍNH KÈM — KHÔNG TÁCH
# --------------------------------------------------------------------------------------
def test_sample_five_files_follow_attachment_mapping():
    """Ảnh ánh xạ: 4 dòng tích (1–4) · 5 file, đều "Bản chính"; Đơn đứng trước tệp bổ sung ở dòng 1; TP4 gộp căn cước + CT07
    đính nguyên vào dòng 4, giữ tên gốc; dòng 5 bỏ tick."""
    files = _files(["MauBoSung_PhieuYeuCau01a_Mau16_NhamDacDat.pdf", "TP1_DonDangKyBienDong_Mau18_NhamDacDat.pdf",
                    "TP2_GCN_DaCap_NhamDacDat.pdf", "TP3_ManhTrichDo_146-TD-2026_Thua142.pdf",
                    "TP4_GiayTo_ThayDoiThongTin_NhamDacDat.pdf"])
    attachments, warnings, _ = planner.build_plan_items(
        files, None, {0: ["don_bo_sung"], 1: ["don_bien_dong"], 2: ["gcn"], 3: ["manh_trich_do"],
                      4: ["identity", "proof"]})
    assert [(item["componentIndex"], item["fileIndex"], item["loaiBan"]) for item in attachments] == [
        (1, 1, "Bản chính"), (1, 0, "Bản chính"), (2, 2, "Bản chính"), (3, 3, "Bản chính"), (4, 4, "Bản chính")]
    assert attachments[-1]["documentName"] == "TP4_GiayTo_ThayDoiThongTin_NhamDacDat.pdf"
    assert all(item["target"] == "attp-row" and item["untickUnplannedRows"] is True for item in attachments)
    assert 5 not in {item["componentIndex"] for item in attachments}
    assert warnings == []


def test_authorization_goes_to_row_five():
    attachments, warnings, _ = planner.build_plan_items(
        _files(["don.pdf", "gcn.pdf", "cccd.pdf", "uq.pdf"]), None,
        {0: ["don_bien_dong"], 1: ["gcn"], 2: ["identity"], 3: ["authorization"]})
    assert [(item["fileIndex"], item["componentIndex"], item["documentName"]) for item in attachments] == [
        (0, 1, "Đơn đăng ký biến động đất đai"), (1, 2, "Giấy chứng nhận đã cấp"),
        (2, 4, "Căn cước công dân"), (3, 5, "Văn bản về việc đại diện")]
    assert warnings == []


def test_whole_bundle_goes_to_every_row_and_keeps_name():
    attachments, warnings, _ = planner.build_plan_items(
        _files(["HoSo_TronBo.pdf"]), None, {0: ["don_bien_dong", "gcn", "manh_trich_do", "identity", "proof"]})
    assert [(item["componentIndex"], item["documentName"]) for item in attachments] == [
        (1, "HoSo_TronBo.pdf"), (2, "HoSo_TronBo.pdf"), (3, "HoSo_TronBo.pdf"), (4, "HoSo_TronBo.pdf")]
    assert len(warnings) == 1 and "dòng 1, dòng 2, dòng 3, dòng 4" in warnings[0]


def test_unknown_goes_to_proof_row_and_missing_documents_warn():
    attachments, warnings, _ = planner.build_plan_items(_files(["la.pdf"]), None, {0: ["other"]})
    assert [(item["componentIndex"], item["documentName"]) for item in attachments] == [(4, "la")]
    assert "la.pdf" in warnings[0]
    assert any("dòng 1" in text and "Mẫu số 18" in text for text in warnings)
    assert any("dòng 2" in text and "Giấy chứng nhận" in text for text in warnings)
    assert any("dòng 4" in text and "thay đổi thông tin" in text for text in warnings)


def test_synonyms():
    assert planner.doc_types(["don", "phieu_yeu_cau", "survey", "GCN", "cccd", "xac_nhan_cu_tru", "uy_quyen"]) == [
        "don_bien_dong", "don_bo_sung", "manh_trich_do", "gcn", "identity", "proof", "authorization"]


def test_component_names_resolve_to_their_own_row_on_fe():
    for stt, name in planner._ROWS.items():
        assert _fe_row(name, stt) == stt


def test_attach_prompt_lists_every_type_and_ignores_names_listed_in_don():
    for doc_type in planner._ALLOWED:
        assert f"- {doc_type}:" in ATTACH_PROMPT, doc_type
    assert "XÁC NHẬN THÔNG TIN VỀ CƯ TRÚ" in ATTACH_PROMPT and "NHẮC TÊN" in ATTACH_PROMPT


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
    """Tệp trọn bộ 7 trang như file mẫu: Đơn tr.1–2, Giấy chứng nhận tr.3–4, mảnh trích đo tr.5, bản sao thẻ căn cước tr.6,
    giấy xác nhận cư trú tr.7 → dòng 1, 2, 3, 4, 4; đủ 7 trang, không trang nào thừa ra "Giấy tờ khác"."""
    from app.services import ocr

    text = "\n".join(f"───── Trang {n}/7 ─────\nnội dung trang {n}" for n in range(1, 8))

    async def fake_ocr(files):
        return [{"name": item["name"], "type": item["type"], "text": text} for item in files]

    async def fake_segment(pages_by_file):
        return {0: [(0, "Đơn đăng ký biến động"), (2, "Giấy chứng nhận AT 05128463"), (4, "Mảnh trích đo 146/TĐ-2026"),
                    (5, "Bản sao thẻ căn cước"), (6, "Xác nhận thông tin về cư trú")]}

    async def fake_classify_ocr(files):
        return [{"name": item["name"], "text": "ocr"} for item in files]

    async def fake_classify(documents, titles=None):
        types = {0: ["don_bien_dong"], 1: ["gcn"], 2: ["manh_trich_do"], 3: ["identity"], 4: ["proof"]}
        return {item["index"]: types[item["index"]] for item in documents}

    monkeypatch.setattr(ocr, "ocr_per_file", fake_ocr)
    monkeypatch.setattr(khanh_hoa_tach_giay_to, "_segment", fake_segment)
    monkeypatch.setattr(planner, "_ocr_for_classify", fake_classify_ocr)
    monkeypatch.setattr(planner, "_classify_with_llm", fake_classify)
    files = [SimpleNamespace(name="HoSo_DangKyBienDong_ThayDoiThongTin_NhamDacDat_TronBo.pdf", type="application/pdf",
                             dataUrl=_pdf_data_url(7), role="ho_so")]

    result = asyncio.run(attach.plan(files, {"splitDocuments": True}))

    assert [(item["componentIndex"], item["sourceSegments"]) for item in result["attachments"]] == [
        (1, [{"fileIndex": 0, "pageIndexes": [0, 1]}]),
        (2, [{"fileIndex": 0, "pageIndexes": [2, 3]}]),
        (3, [{"fileIndex": 0, "pageIndexes": [4]}]),
        (4, [{"fileIndex": 0, "pageIndexes": [5]}]),
        (4, [{"fileIndex": 0, "pageIndexes": [6]}]),
    ]
    pages = sorted(p for item in result["attachments"] for seg in item["sourceSegments"] for p in seg["pageIndexes"])
    assert pages == list(range(7))
    assert not any("Giấy tờ khác" in text for text in result["errors"])


def test_split_failure_falls_back_to_whole_file(monkeypatch):
    from app.services import ocr

    async def fake_ocr(files):
        return [{"name": item["name"], "type": item["type"], "text": "ocr"} for item in files]

    async def broken_segment(pages_by_file):
        raise ValueError("JSON hỏng")

    async def fake_classify(documents, titles=None):
        return {0: ["identity", "proof"]}

    monkeypatch.setattr(ocr, "ocr_per_file", fake_ocr)
    monkeypatch.setattr(khanh_hoa_tach_giay_to, "_segment", broken_segment)
    monkeypatch.setattr(planner, "_ocr_for_classify", fake_ocr)
    monkeypatch.setattr(planner, "_classify_with_llm", fake_classify)
    files = [SimpleNamespace(name="TP4.pdf", type="application/pdf", dataUrl=_pdf_data_url(2), role="ho_so")]

    result = asyncio.run(attach.plan(files, {"splitDocuments": True}))

    assert [(item["componentIndex"], "sourceSegments" in item) for item in result["attachments"]] == [(4, False)]
    assert result["errors"][0].startswith("Tách giấy tờ: JSON hỏng")


# --------------------------------------------------------------------------------------
# ĐIỀN — hồ sơ mẫu Nhâm Đắc Đạt (sheet "Mapping", cột "Dữ liệu mẫu")
# --------------------------------------------------------------------------------------
_HOME = {"tinh": "Tỉnh Hưng Yên", "xa": "Xã Đông Quan", "chiTietDuoiXa": "Thôn Trưng Trắc B"}
_NOI_DUNG = (
    "Đăng ký thay đổi thông tin người sử dụng đất và xác định lại kích thước các cạnh, diện tích thửa đất số 142, tờ bản đồ "
    "số 28, địa chỉ: Tổ dân phố 5 (phường Nam Lý cũ), phường Đồng Hới, tỉnh Quảng Trị (trên Giấy chứng nhận ghi: Tổ dân phố "
    "5, phường Nam Lý, thành phố Đồng Hới, tỉnh Quảng Bình); Giấy chứng nhận số phát hành (số seri) AT 05128463, số vào sổ "
    "cấp Giấy chứng nhận VP.05317, cấp ngày 14/03/2025, cụ thể: - Địa chỉ thường trú của người sử dụng đất: từ “thôn Trưng "
    "Trắc B, xã Đông Quan, huyện Đông Hưng, tỉnh Thái Bình” thành “Thôn Trưng Trắc B, xã Đông Quan, tỉnh Hưng Yên” do sắp "
    "xếp đơn vị hành chính; - Diện tích thửa đất: từ 150,0 m² thành 151,4 m² theo Mảnh trích đo bản đồ địa chính số "
    "146/TĐ-2026 ngày 25/11/2026; ranh giới thửa đất không thay đổi, không có tranh chấp. Có nhu cầu cấp mới Giấy chứng "
    "nhận."
)
_FACTS = dict(
    ChuHoSo_HoTen="NHÂM ĐẮC ĐẠT",
    ChuHoSo_NgaySinh="03/12/2003",
    ChuHoSo_GioiTinh="Nam",
    ChuHoSo_SoDinhDanh="034203010212",
    ChuHoSo_NgayCap="01/07/2026",
    ChuHoSo_NoiCap="Bộ Công an",
    ChuHoSo_NoiCuTru=_HOME,
    ChuHoSo_DienThoai="0386 203 212",
    ChuHoSo_Email="nhamdacdat.vt@gmail.com",
    Don_NoiDungDeNghi=_NOI_DUNG,
    ThuaDat_SoThua="142",
    ThuaDat_SoTo="28",
    ThuaDat_DiaChi="Tổ dân phố 5 (phường Nam Lý cũ), phường Đồng Hới, tỉnh Quảng Trị",
    ThuaDat_DiaChiTrenGcn="Tổ dân phố 5, phường Nam Lý, thành phố Đồng Hới, tỉnh Quảng Bình",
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
    # Địa chỉ MỚI (Hưng Yên), không phải địa chỉ cũ Thái Bình trên Giấy chứng nhận.
    assert values["data[address]"] == values["data[ownerAddress]"] == "Thôn Trưng Trắc B"
    assert values["data[province]"] == values["data[province1]"] == "Tỉnh Hưng Yên"
    assert values["data[district]"] == values["data[district1]"] == "Xã Đông Quan"
    assert values["data[isOwnerDossier]"] is True and values["data[isCheckPostOfficerQBH]"] is True
    assert values["data[noidungyeucaugiaiquyet]"] == _NOI_DUNG
    assert "data[test1]" not in values and "data[test2]" not in values
    # Địa chỉ thửa theo mảnh trích đo (giữ "(phường Nam Lý cũ)" như cột "Dữ liệu mẫu").
    assert values["data[diaChiThuaDat]"] == "Tổ dân phố 5 (phường Nam Lý cũ), phường Đồng Hới, tỉnh Quảng Trị"
    assert (values["data[test4]"], values["data[test5]"]) == ("28", "142")
    assert warnings == []


def test_parcel_address_from_don_drops_certificate_note_and_falls_back_to_certificate():
    fields, _ = mapper.enrich(_facts(
        ChuHoSo_HoTen="A", ThuaDat_DiaChi="Tổ dân phố 5 (phường Nam Lý cũ), phường Đồng Hới, tỉnh Quảng Trị (trên Giấy chứng "
        "nhận ghi: Tổ dân phố 5, phường Nam Lý, thành phố Đồng Hới, tỉnh Quảng Bình)"))
    assert _values(fields)["data[diaChiThuaDat]"] == "Tổ dân phố 5 (phường Nam Lý cũ), phường Đồng Hới, tỉnh Quảng Trị"
    fields, _ = mapper.enrich(_facts(ChuHoSo_HoTen="A", ThuaDat_DiaChiTrenGcn="Tổ dân phố 5, phường Nam Lý, thành phố Đồng "
                                     "Hới, tỉnh Quảng Bình"))
    assert _values(fields)["data[diaChiThuaDat]"] == "Tổ dân phố 5, phường Nam Lý, thành phố Đồng Hới, tỉnh Quảng Bình"


def test_owner_address_first_letter_upper():
    fields, _ = mapper.enrich(_facts(**{**_FACTS, "ChuHoSo_NoiCuTru": {**_HOME, "chiTietDuoiXa": "thôn Trưng Trắc B"}}))
    values = _values(fields)
    assert values["data[address]"] == values["data[ownerAddress]"] == "Thôn Trưng Trắc B"


def test_missing_request_paragraph_falls_back_to_procedure_name():
    fields, warnings = mapper.enrich(_facts(ThuaDat_SoThua="142", ThuaDat_SoTo="28"))
    values = _values(fields)
    assert values["data[noidungyeucaugiaiquyet]"] == (
        "Đăng ký cấp đổi Giấy chứng nhận và đăng ký biến động đổi tên hoặc thay đổi thông tin về người sử dụng đất, chủ sở "
        "hữu tài sản gắn liền với đất – thửa đất số 142, tờ bản đồ số 28")
    assert warnings and "mục 1 Đơn đăng ký biến động Mẫu số 18" in warnings[0]
    assert any("Nội dung biến động" in text for text in warnings)
    marked = {item["name"] for item in fields if item.get("markEmpty")}
    assert {"data[identityNumber]", "data[fullname]", "data[phoneNumber]"} <= marked


def test_schema_fields():
    assert {"Don_NoiDungDeNghi", "ThuaDat_DiaChi", "ThuaDat_DiaChiTrenGcn", "VoChong_HoTen", "ChuHoSo_Email"} <= ALLOWED
    assert COMPACT_COMP_BY_NAME["ThuaDat_DiaChi"] == COMPACT_COMP_BY_NAME["ThuaDat_DiaChiTrenGcn"] == "x-input"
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


def test_detect_not_swapped_with_similar_quang_tri_procedures():
    url = "https://dichvucong.quangtri.gov.vn/vi/padsvc/apply-online/abc"
    title = get_procedure(_KEY)["label"].removeprefix("Quảng Trị - ")
    assert _detect(url, title) == _KEY
    # Trang 1.013833 (chỉ biến động đổi tên), 1.014367 (cấp đổi + đăng ký tài sản), 1.012783 (cấp đổi) vẫn nhận đúng bản đó.
    for other in (_KEY_DOI_TEN, _KEY_TAI_SAN, _KEY_CAP_DOI):
        assert _detect(url, get_procedure(other)["label"].removeprefix("Quảng Trị - ")) == other
    assert _detect("https://dichvucong.khanhhoa.gov.vn/vi/padsvc/apply-online/abc", title) != _KEY


def test_registry_and_ke_khai_link_province_only():
    procedure = get_procedure(_KEY)
    assert procedure["supportsSplitDocuments"] is True and procedure["hasAttachmentStep"] is True
    assert procedure_province_slugs(procedure) == ["quangtri"]
    assert get_pipeline(_KEY).__module__.startswith(_MODULE + ".process")
    assert get_attach_pipeline(_KEY).__module__.startswith(_MODULE + ".attach")
    links = [link for link in KE_KHAI_LINKS if link["key"] == _KEY]
    assert len(links) == 1 and links[0]["code"] == "1.014366" and links[0]["label"] == procedure["label"]
    assert links[0]["provinceOnlyAgency"] is True and links[0]["agencySoToggle"] == "quangtri"


def test_dashboard_category_dat_dai():
    from app.dashboard.categories import BY_CODE

    assert BY_CODE["1.014366"] == "nong-nghiep-moi-truong"


def test_tro_ly_chi_tai_khoan_quang_tri_chon_tinh_dung_pipeline_loi():
    from app.channels.handfree import procedure_registry as handfree
    from app.channels.handfree.chat.field_review import registry as field_review_registry
    from app.channels.handfree.chat.procedure_picker.prompt import PROCEDURE_HINTS
    from app.channels.handfree.chat.script_mong import PROCEDURE_HMONG

    procedure = handfree.get_procedure(_KEY)
    core = get_procedure(_KEY)
    link = next(link for link in KE_KHAI_LINKS if link["key"] == _KEY)
    assert "Quảng Trị - " + procedure["label"] == core["label"] and procedure["detect"] == core["detect"]
    assert procedure["keKhaiUrl"] == link["url"] and handfree.procedure_code(procedure) == "1.014366"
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
