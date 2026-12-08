"""1.014367 Quảng Trị - Đăng ký cấp đổi GCN (điểm h Mục 1 Phần VII Phần C) và đăng ký tài sản gắn liền với thửa đất đã được
cấp GCN — cấp tỉnh, quy trình 28-ĐĐ-TC.CN-VPĐKĐĐ.

Hồ sơ mẫu Nhâm Đắc Đạt bổ sung nhà ở (file Mapping_DangKyTaiSan_BoSungNhaO_NhamDacDat_DVC_QuangTri_KV6 + ảnh ánh xạ đính kèm):
TP1 Đơn Mẫu 18 + MauBoSung (Phiếu 01a, Đơn Mẫu 16, Bảng 16a) → dòng 2, TP2 Giấy chứng nhận → dòng 4, TP4 sơ đồ nhà ở → dòng
6, TP3 giấy phép xây dựng kèm bản vẽ (một tệp, không tách) → dòng 7; bỏ tick dòng 1, 3, 5; đều "1 Bản chính".
"""

import asyncio
import base64
from types import SimpleNamespace

import fitz

from app.pipelines._shared import fold
from app.pipelines._shared import khanh_hoa_tach_giay_to
from app.pipelines.cap_doi_gcn_va_dang_ky_tai_san_gan_lien_thua_dat_quang_tri import attach
from app.pipelines.cap_doi_gcn_va_dang_ky_tai_san_gan_lien_thua_dat_quang_tri.attach import planner as dispatcher
from app.pipelines.cap_doi_gcn_va_dang_ky_tai_san_gan_lien_thua_dat_quang_tri.attach.dinh_kem_khong_tach import planner
from app.pipelines.cap_doi_gcn_va_dang_ky_tai_san_gan_lien_thua_dat_quang_tri.attach.dinh_kem_khong_tach.prompt import (
    SYSTEM_PROMPT as ATTACH_PROMPT,
)
from app.pipelines.cap_doi_gcn_va_dang_ky_tai_san_gan_lien_thua_dat_quang_tri.process import mapper
from app.pipelines.cap_doi_gcn_va_dang_ky_tai_san_gan_lien_thua_dat_quang_tri.process.schema import (
    ALLOWED,
    COMPACT_COMP_BY_NAME,
    UI_COMP_BY_NAME,
)
from app.procedures.ke_khai_links import KE_KHAI_LINKS, procedure_province_slugs
from app.procedures.registry import PROCEDURES, get_attach_pipeline, get_pipeline, get_procedure

_KEY = "cap-doi-gcn-va-dang-ky-tai-san-gan-lien-thua-dat-quang-tri"
_MODULE = "app.pipelines.cap_doi_gcn_va_dang_ky_tai_san_gan_lien_thua_dat_quang_tri"
_KEY_TAI_SAN = "dang-ky-tai-san-gan-lien-thua-dat-da-cap-gcn-quang-tri"  # 1.013995, tên gần giống

# Cột "Tên giấy tờ" của 7 dòng thành phần hồ sơ trên cổng (ảnh ánh xạ, sheet "Mapping" Phần V).
_ROWS = [
    "+ Văn bản về việc đại diện theo quy định của pháp luật về dân sự đối với trường hợp thực hiện thủ tục đăng ký đất đai, "
    "tài sản gắn liền với đất thông qua người đại diện.",
    "+ Đơn đăng ký biến động đất đai, tài sản gắn liền với đất theo Mẫu số 18 ban hành kèm theo Nghị định số "
    "151/2025/NĐ-CP.",
    "+ Văn bản chấp thuận gia hạn thời hạn sở hữu nhà ở của cơ quan có thẩm quyền đối với trường hợp gia hạn thời hạn sở hữu "
    "nhà ở của tổ chức nước ngoài, cá nhân nước ngoài theo quy định của pháp luật về nhà ở.",
    "+ Giấy chứng nhận đã cấp",
    "+ Hồ sơ thiết kế xây dựng công trình đã được cơ quan chuyên môn về xây dựng thẩm định hoặc đã có văn bản chấp thuận kết "
    "quả nghiệm thu hoàn thành hạng mục công trình, công trình xây dựng theo quy định của pháp luật về xây dựng đối với "
    "trường hợp chứng nhận quyền sở hữu công trình xây dựng trên đất nông nghiệp mà chủ sở hữu công trình không có một trong "
    "các loại giấy tờ quy định tại Điều 149 của Luật Đất đai hoặc công trình được miễn giấy phép xây dựng theo quy định của "
    "pháp luật về xây dựng.",
    "+ Sơ đồ nhà ở, công trình xây dựng, trừ trường hợp đã nộp một trong các loại giấy tờ quy định tại Điều 148, Điều 149 của "
    "Luật Đất đai mà có sơ đồ phù hợp với hiện trạng nhà ở, công trình đã xây dựng.",
    "+ Một trong các loại giấy tờ theo quy định tại các Điều 148, Điều 149 của Luật Đất đai (nếu có).",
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
    """Tổng hợp đính kèm: 4 dòng tích (2, 4, 6, 7) · 5 file, đều "1 Bản chính"; Đơn đứng trước tệp bổ sung ở dòng 2."""
    files = _files(["MauBoSung_PhieuYeuCau01a_Mau16_NhamDacDat_1.pdf",
                    "TP1_DonDangKyBienDong_Mau18_BoSungNhaO_NhamDacDat.pdf", "TP2_GCN_DaCap_AT05128463_NhamDacDat.pdf",
                    "TP3_GiayPhepXayDung_186-GPXD_KemBanVe.pdf", "TP4_SoDoNhaO_152-SD-2026_Thua142.pdf"])
    attachments, warnings, _ = planner.build_plan_items(
        files, None, {0: ["don_bo_sung"], 1: ["don_bien_dong"], 2: ["gcn"], 3: ["giay_to_148_149"], 4: ["so_do_nha"]})
    assert [(item["componentIndex"], item["fileIndex"], item["loaiBan"]) for item in attachments] == [
        (2, 1, "Bản chính"), (2, 0, "Bản chính"), (4, 2, "Bản chính"), (6, 4, "Bản chính"), (7, 3, "Bản chính")]
    assert all(item["target"] == "attp-row" and item["untickUnplannedRows"] is True for item in attachments)
    assert {item["componentIndex"] for item in attachments}.isdisjoint({1, 3, 5})
    assert warnings == []


def test_rare_rows_and_add_document_items():
    files = _files(["uq.pdf", "gh.pdf", "tk.pdf", "cccd.pdf", "td.pdf", "don.pdf", "gcn.pdf", "gpxd.pdf"])
    types = {0: ["authorization"], 1: ["van_ban_gia_han"], 2: ["ho_so_thiet_ke"], 3: ["identity"], 4: ["manh_trich_do"],
             5: ["don_bien_dong"], 6: ["gcn"], 7: ["giay_to_148_149"]}
    attachments, warnings, _ = planner.build_plan_items(files, None, types)
    assert [(item["fileIndex"], item.get("componentIndex") or item["componentName"]) for item in attachments] == [
        (0, 1), (5, 2), (1, 3), (6, 4), (2, 5), (7, 7),
        (4, "Mảnh trích đo bản đồ địa chính thửa đất"), (3, "Căn cước công dân")]
    added = [item for item in attachments if item["target"] == "add-document-dialog"]
    assert all(item["fallbackComponentName"] == planner._ROWS[2] for item in added)
    assert added[-1]["loaiBan"] == "Bản sao"
    assert warnings == []


def test_whole_bundle_goes_to_every_row_and_keeps_name():
    attachments, warnings, _ = planner.build_plan_items(
        _files(["HoSo_TronBo.pdf"]), None, {0: ["don_bien_dong", "gcn", "giay_to_148_149", "so_do_nha"]})
    assert [(item["componentIndex"], item["documentName"]) for item in attachments] == [
        (2, "HoSo_TronBo.pdf"), (4, "HoSo_TronBo.pdf"), (6, "HoSo_TronBo.pdf"), (7, "HoSo_TronBo.pdf")]
    assert len(warnings) == 1 and "dòng 2, dòng 4, dòng 7, dòng 6" in warnings[0]


def test_unknown_goes_to_don_row_and_missing_documents_warn():
    attachments, warnings, _ = planner.build_plan_items(_files(["la.pdf"]), None, {0: ["other"]})
    assert [(item["componentIndex"], item["documentName"]) for item in attachments] == [(2, "la")]
    assert "la.pdf" in warnings[0]
    assert any("dòng 2" in text and "Mẫu số 18" in text for text in warnings)
    assert any("dòng 4" in text and "Giấy chứng nhận" in text for text in warnings)
    assert any("dòng 7" in text and "dòng 6" in text for text in warnings)


def test_synonyms():
    assert planner.doc_types(["don", "phieu_yeu_cau", "gpxd", "so_do", "GCN", "cccd"]) == [
        "don_bien_dong", "don_bo_sung", "giay_to_148_149", "so_do_nha", "gcn", "identity"]


def test_component_names_resolve_to_their_own_row_on_fe():
    for stt, name in planner._ROWS.items():
        assert _fe_row(name, stt) == stt


def test_attach_prompt_lists_every_type_and_keeps_permit_drawings_with_permit():
    for doc_type in planner._ALLOWED:
        assert f"- {doc_type}:" in ATTACH_PROMPT, doc_type
    assert "BẢN VẼ KÈM THEO GIẤY PHÉP" in ATTACH_PROMPT and "KHÔNG thêm so_do_nha" in ATTACH_PROMPT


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
    """Tệp trọn bộ 8 trang như file mẫu: Đơn tr.1–2, Giấy chứng nhận tr.3–4, giấy phép xây dựng kèm bản vẽ tr.5–7, sơ đồ nhà
    ở tr.8 → dòng 2, 4, 7, 6; đủ 8 trang, không trang nào thừa ra "Giấy tờ khác"."""
    from app.services import ocr

    text = "\n".join(f"───── Trang {n}/8 ─────\nnội dung trang {n}" for n in range(1, 9))

    async def fake_ocr(files):
        return [{"name": item["name"], "type": item["type"], "text": text} for item in files]

    async def fake_segment(pages_by_file):
        return {0: [(0, "Đơn đăng ký biến động"), (2, "Giấy chứng nhận AT 05128463"),
                    (4, "Giấy phép xây dựng 186/GPXD"), (7, "Sơ đồ nhà ở 152/SĐ-2026")]}

    async def fake_classify_ocr(files):
        return [{"name": item["name"], "text": "ocr"} for item in files]

    async def fake_classify(documents, titles=None):
        types = {0: ["don_bien_dong"], 1: ["gcn"], 2: ["giay_to_148_149"], 3: ["so_do_nha"]}
        return {item["index"]: types[item["index"]] for item in documents}

    monkeypatch.setattr(ocr, "ocr_per_file", fake_ocr)
    monkeypatch.setattr(khanh_hoa_tach_giay_to, "_segment", fake_segment)
    monkeypatch.setattr(planner, "_ocr_for_classify", fake_classify_ocr)
    monkeypatch.setattr(planner, "_classify_with_llm", fake_classify)
    files = [SimpleNamespace(name="HoSo_DangKyBienDong_BoSungNhaO_NhamDacDat_TronBo.pdf", type="application/pdf",
                             dataUrl=_pdf_data_url(8), role="ho_so")]

    result = asyncio.run(attach.plan(files, {"splitDocuments": True}))

    assert [(item["componentIndex"], item["sourceSegments"]) for item in result["attachments"]] == [
        (2, [{"fileIndex": 0, "pageIndexes": [0, 1]}]),
        (4, [{"fileIndex": 0, "pageIndexes": [2, 3]}]),
        (6, [{"fileIndex": 0, "pageIndexes": [7]}]),
        (7, [{"fileIndex": 0, "pageIndexes": [4, 5, 6]}]),
    ]
    pages = sorted(p for item in result["attachments"] for seg in item["sourceSegments"] for p in seg["pageIndexes"])
    assert pages == list(range(8))
    assert not any("Giấy tờ khác" in text for text in result["errors"])


def test_split_failure_falls_back_to_whole_file(monkeypatch):
    from app.services import ocr

    async def fake_ocr(files):
        return [{"name": item["name"], "type": item["type"], "text": "ocr"} for item in files]

    async def broken_segment(pages_by_file):
        raise ValueError("JSON hỏng")

    async def fake_classify(documents, titles=None):
        return {0: ["don_bien_dong", "gcn"]}

    monkeypatch.setattr(ocr, "ocr_per_file", fake_ocr)
    monkeypatch.setattr(khanh_hoa_tach_giay_to, "_segment", broken_segment)
    monkeypatch.setattr(planner, "_ocr_for_classify", fake_ocr)
    monkeypatch.setattr(planner, "_classify_with_llm", fake_classify)
    files = [SimpleNamespace(name="ho-so.pdf", type="application/pdf", dataUrl=_pdf_data_url(2), role="ho_so")]

    result = asyncio.run(attach.plan(files, {"splitDocuments": True}))

    assert [(item["componentIndex"], "sourceSegments" in item) for item in result["attachments"]] == [
        (2, False), (4, False)]
    assert result["errors"][0].startswith("Tách giấy tờ: JSON hỏng")


# --------------------------------------------------------------------------------------
# ĐIỀN — hồ sơ mẫu Nhâm Đắc Đạt (sheet "Mapping", cột "Dữ liệu mẫu")
# --------------------------------------------------------------------------------------
_HOME = {"tinh": "Tỉnh Hưng Yên", "xa": "Xã Đông Quan", "chiTietDuoiXa": "Thôn Trưng Trắc B"}
_NOI_DUNG = (
    "Đăng ký bổ sung quyền sở hữu tài sản gắn liền với đất (nhà ở riêng lẻ) vào Giấy chứng nhận đã cấp (số phát hành AT "
    "05128463, số vào sổ cấp GCN VP.05317, do Văn phòng đăng ký đất đai tỉnh Quảng Bình cấp ngày 14/03/2025) đối với thửa "
    "đất số 142, tờ bản đồ số 28, diện tích 150,0 m², địa chỉ: Tổ dân phố 5, phường Nam Lý, thành phố Đồng Hới, tỉnh Quảng "
    "Bình (nay là phường Đồng Hới, tỉnh Quảng Trị). Tài sản đề nghị chứng nhận: nhà ở riêng lẻ 03 tầng, diện tích xây dựng "
    "90,0 m², tổng diện tích sàn 270,0 m², kết cấu khung, sàn, mái bê tông cốt thép, cấp công trình III, năm hoàn thành xây "
    "dựng 2026; xây dựng theo Giấy phép xây dựng số 186/GPXD ngày 18/08/2025 của UBND phường Đồng Hới. Có nhu cầu cấp mới "
    "Giấy chứng nhận."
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
    assert values["data[address]"] == values["data[ownerAddress]"] == "Thôn Trưng Trắc B"
    assert values["data[province]"] == values["data[province1]"] == "Tỉnh Hưng Yên"
    assert values["data[district]"] == values["data[district1]"] == "Xã Đông Quan"
    assert values["data[isOwnerDossier]"] is True and values["data[isCheckPostOfficerQBH]"] is True
    assert values["data[noidungyeucaugiaiquyet]"] == _NOI_DUNG
    assert "data[test1]" not in values and "data[test2]" not in values
    # Địa chỉ thửa theo sơ đồ nhà ở (giữ "(phường Nam Lý cũ)" như cột "Dữ liệu mẫu").
    assert values["data[diaChiThuaDat]"] == "Tổ dân phố 5 (phường Nam Lý cũ), phường Đồng Hới, tỉnh Quảng Trị"
    assert (values["data[test4]"], values["data[test5]"]) == ("28", "142")
    assert warnings == []


def test_parcel_address_falls_back_to_certificate():
    fields, _ = mapper.enrich(_facts(ChuHoSo_HoTen="A", ThuaDat_DiaChiTrenGcn="Tổ dân phố 5, phường Nam Lý, thành phố Đồng "
                                     "Hới, tỉnh Quảng Bình"))
    assert _values(fields)["data[diaChiThuaDat]"] == "Tổ dân phố 5, phường Nam Lý, thành phố Đồng Hới, tỉnh Quảng Bình"


def test_missing_request_paragraph_falls_back_to_procedure_name():
    fields, warnings = mapper.enrich(_facts(ThuaDat_SoThua="142", ThuaDat_SoTo="28"))
    values = _values(fields)
    assert values["data[noidungyeucaugiaiquyet]"] == (
        "Đăng ký cấp đổi Giấy chứng nhận và đăng ký tài sản gắn liền với thửa đất đã được cấp Giấy chứng nhận – thửa đất số "
        "142, tờ bản đồ số 28")
    assert warnings and "mục 1 Đơn đăng ký biến động Mẫu số 18" in warnings[0]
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


def test_detect_not_swapped_with_1013995():
    url = "https://dichvucong.quangtri.gov.vn/vi/padsvc/apply-online/abc"
    title = get_procedure(_KEY)["label"].removeprefix("Quảng Trị - ")
    assert _detect(url, title) == _KEY
    # Trang 1.013995 ("Đăng ký tài sản gắn liền với thửa đất đã được cấp Giấy chứng nhận hoặc …") vẫn nhận đúng bản đó.
    assert _detect(url, get_procedure(_KEY_TAI_SAN)["label"].removeprefix("Quảng Trị - ")) == _KEY_TAI_SAN
    assert _detect("https://dichvucong.khanhhoa.gov.vn/vi/padsvc/apply-online/abc", title) != _KEY


def test_registry_and_ke_khai_link_province_only():
    procedure = get_procedure(_KEY)
    assert procedure["supportsSplitDocuments"] is True and procedure["hasAttachmentStep"] is True
    assert procedure_province_slugs(procedure) == ["quangtri"]
    assert get_pipeline(_KEY).__module__.startswith(_MODULE + ".process")
    assert get_attach_pipeline(_KEY).__module__.startswith(_MODULE + ".attach")
    links = [link for link in KE_KHAI_LINKS if link["key"] == _KEY]
    assert len(links) == 1 and links[0]["code"] == "1.014367" and links[0]["label"] == procedure["label"]
    assert links[0]["provinceOnlyAgency"] is True and links[0]["agencySoToggle"] == "quangtri"


def test_dashboard_category_dat_dai():
    from app.dashboard.categories import BY_CODE

    assert BY_CODE["1.014367"] == "nong-nghiep-moi-truong"


def test_tro_ly_chi_tai_khoan_quang_tri_chon_tinh_dung_pipeline_loi():
    from app.channels.handfree import procedure_registry as handfree
    from app.channels.handfree.chat.field_review import registry as field_review_registry
    from app.channels.handfree.chat.procedure_picker.prompt import PROCEDURE_HINTS
    from app.channels.handfree.chat.script_mong import PROCEDURE_HMONG

    procedure = handfree.get_procedure(_KEY)
    core = get_procedure(_KEY)
    link = next(link for link in KE_KHAI_LINKS if link["key"] == _KEY)
    assert "Quảng Trị - " + procedure["label"] == core["label"] and procedure["detect"] == core["detect"]
    assert procedure["keKhaiUrl"] == link["url"] and handfree.procedure_code(procedure) == "1.014367"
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
