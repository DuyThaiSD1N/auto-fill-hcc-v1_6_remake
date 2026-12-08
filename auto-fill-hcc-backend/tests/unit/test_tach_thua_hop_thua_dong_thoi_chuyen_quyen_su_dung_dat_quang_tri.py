"""1.014365 Quảng Trị - Đăng ký tách thửa, hợp thửa đất đồng thời với chuyển quyền sử dụng đất, quyền sở hữu tài sản gắn liền
với đất cho cá nhân — cấp tỉnh, quy trình 26-ĐĐ-TC.CN-VPĐKĐĐ.

Hồ sơ mẫu Nhâm Đắc Đạt tách thửa 245 và chuyển nhượng thửa thứ hai cho Phạm Văn Khánh (file
Mapping_TachThua_ChuyenQuyen_NhamDacDat_DVC_QuangTri_KV6 + ảnh ánh xạ đính kèm): 01 Đơn Mẫu 21 → dòng 1, 02 Bản vẽ Mẫu 22 →
dòng 2, 03 Đơn Mẫu 18 (bên nhận) → dòng 3, 04 Giấy chứng nhận → dòng 4, 05 Hợp đồng chuyển nhượng → dòng 6; bỏ tick dòng 5,
7–12; 00 bảng kê thành phần hồ sơ không đính; đều "Bản chính".
"""

import asyncio
import base64
from types import SimpleNamespace

import fitz

from app.pipelines._shared import fold
from app.pipelines._shared import khanh_hoa_tach_giay_to
from app.pipelines.tach_thua_hop_thua_dong_thoi_chuyen_quyen_su_dung_dat_quang_tri import attach
from app.pipelines.tach_thua_hop_thua_dong_thoi_chuyen_quyen_su_dung_dat_quang_tri.attach import planner as dispatcher
from app.pipelines.tach_thua_hop_thua_dong_thoi_chuyen_quyen_su_dung_dat_quang_tri.attach.dinh_kem_khong_tach import (
    planner,
)
from app.pipelines.tach_thua_hop_thua_dong_thoi_chuyen_quyen_su_dung_dat_quang_tri.attach.dinh_kem_khong_tach.prompt import (
    SYSTEM_PROMPT as ATTACH_PROMPT,
)
from app.pipelines.tach_thua_hop_thua_dong_thoi_chuyen_quyen_su_dung_dat_quang_tri.process import mapper
from app.pipelines.tach_thua_hop_thua_dong_thoi_chuyen_quyen_su_dung_dat_quang_tri.process.schema import (
    ALLOWED,
    COMPACT_COMP_BY_NAME,
    UI_COMP_BY_NAME,
)
from app.procedures.ke_khai_links import KE_KHAI_LINKS, procedure_province_slugs
from app.procedures.registry import PROCEDURES, get_attach_pipeline, get_pipeline, get_procedure

_KEY = "tach-thua-hop-thua-dong-thoi-chuyen-quyen-su-dung-dat-quang-tri"
_MODULE = "app.pipelines.tach_thua_hop_thua_dong_thoi_chuyen_quyen_su_dung_dat_quang_tri"
_KEY_TACH_THUA = "tach-thua-hop-thua-dat-quang-tri"  # 1.012784, chỉ tách / hợp thửa
_KEY_CHUYEN_NHUONG = "dang-ky-bien-dong-chuyen-nhuong-thua-ke-tang-cho-quang-tri"  # 1.013831, chuyển nhượng nguyên thửa

# Cột "Tên giấy tờ" của 12 dòng thành phần hồ sơ trên cổng (ảnh ánh xạ, sheet "Mapping" Phần V).
_ROWS = [
    "+ Đơn đề nghị tách thửa đất, hợp thửa đất theo Mẫu số 21 ban hành kèm theo Nghị định số 151/2025/NĐ-CP.",
    "+ Bản vẽ tách thửa đất, hợp thửa đất lập theo Mẫu số 22 ban hành kèm theo Nghị định số 151/2025/NĐ-CP.",
    "+ Đơn đăng ký biến động đất đai, tài sản gắn liền với đất theo Mẫu số 18 ban hành kèm theo Nghị định số "
    "151/2025/NĐ-CP.",
    "+ Giấy chứng nhận đã cấp.",
    "+ Các văn bản của cơ quan có thẩm quyền có thể hiện nội dung tách thửa đất, hợp thửa đất (nếu có).",
    "+ Hợp đồng hoặc văn bản về việc chuyển quyền sử dụng đất, quyền sở hữu tài sản gắn liền với đất đối với trường hợp "
    "chuyển đổi, chuyển nhượng, thừa kế, góp vốn bằng quyền sử dụng đất, quyền sở hữu tài sản gắn liền với đất.",
    "+ Hợp đồng hoặc văn bản về việc bán hoặc tặng cho hoặc để thừa kế hoặc góp vốn bằng tài sản gắn liền với đất theo quy "
    "định của pháp luật về dân sự đối với trường hợp đất thuê của Nhà nước theo hình thức thuê đất trả tiền hằng năm.",
    "+ Văn bản về việc cho thuê, cho thuê lại quyền sử dụng đất đối với trường hợp cho thuê, cho thuê lại quyền sử dụng đất "
    "trong dự án xây dựng kinh doanh kết cấu hạ tầng.",
    "+ Văn bản thỏa thuận về việc cấp chung một Giấy chứng nhận quyền sử dụng đất, quyền sở hữu tài sản gắn liền với đất đối "
    "với trường hợp có nhiều người nhận chuyển quyền sử dụng đất, quyền sở hữu tài sản gắn liền với đất.",
    "+ Văn bản của người sử dụng đất đồng ý cho chủ sở hữu tài sản gắn liền với đất được chuyển nhượng, tặng cho, góp vốn "
    "bằng tài sản gắn liền với đất đối với trường hợp chuyển nhượng, tặng cho, góp vốn bằng tài sản gắn liền với đất mà chủ "
    "sở hữu tài sản không có quyền sử dụng đất đối với thửa đất đó, trừ trường hợp tổ chức nước ngoài, cá nhân nước ngoài "
    "được sở hữu nhà ở theo quy định của pháp luật về nhà ở.",
    "+ Văn bản của bên nhận thế chấp về việc đồng ý cho bên thế chấp được chuyển nhượng, tặng cho quyền sử dụng đất, quyền "
    "sở hữu tài sản gắn liền với đất đối với trường hợp chuyển nhượng, tặng cho quyền sử dụng đất, quyền sở hữu tài sản gắn "
    "liền với đất đang được thế chấp và đã đăng ký tại Văn phòng đăng ký đất đai, Chi nhánh Văn phòng đăng ký đất đai.",
    "+ Văn bản về việc đại diện theo quy định của pháp luật về dân sự đối với trường hợp thực hiện thủ tục đăng ký đất đai, "
    "tài sản gắn liền với đất thông qua người đại diện;",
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
def test_sample_six_files_follow_attachment_mapping():
    """Ảnh ánh xạ: 5 dòng tích (1, 2, 3, 4, 6) · mỗi file một dòng, đều "Bản chính"; bảng kê không bỏ — đính chung
    dòng 1 (Đơn Mẫu 21) kèm cảnh báo."""
    files = _files(["00_BangKe_ThanhPhanHoSo_TachThua_NhamDacDat.pdf", "01_DonDeNghiTachThua_Mau21_NhamDacDat.pdf",
                    "02_BanVeTachThua_Mau22_NhamDacDat.pdf", "03_DonDangKyBienDong_Mau18_PhamVanKhanh.pdf",
                    "04_GCN_DaCap_BanChinh_NhamDacDat.pdf", "05_HopDongChuyenNhuong_QSDD_NhamDacDat_PhamVanKhanh.pdf"])
    attachments, warnings, classified = planner.build_plan_items(
        files, None, {0: ["bang_ke"], 1: ["don_tach_thua"], 2: ["ban_ve"], 3: ["don_bien_dong"], 4: ["gcn"],
                      5: ["hop_dong_chuyen_quyen"]})
    assert [(item["componentIndex"], item["fileIndex"], item["loaiBan"]) for item in attachments] == [
        (1, 1, "Bản chính"), (1, 0, "Bản chính"), (2, 2, "Bản chính"), (3, 3, "Bản chính"), (4, 4, "Bản chính"),
        (6, 5, "Bản chính")]
    assert all(item["target"] == "attp-row" and item["untickUnplannedRows"] is True for item in attachments)
    assert {item["componentIndex"] for item in attachments}.isdisjoint({5, 7, 8, 9, 10, 11, 12})
    assert classified[0]["places"] == [1] and attachments[1]["documentName"] == "Bảng kê thành phần hồ sơ"
    assert warnings == ["'00_BangKe_ThanhPhanHoSo_TachThua_NhamDacDat.pdf' là bảng kê thành phần hồ sơ — đính chung "
                        "dòng 1 (Đơn Mẫu số 21); cán bộ bỏ nếu không cần."]


def test_optional_rows_and_identity_in_own_file():
    files = _files(["cq.pdf", "thue.pdf", "kcht.pdf", "chung.pdf", "ts.pdf", "tc.pdf", "uq.pdf", "cccd.pdf"])
    types = {0: ["van_ban_co_quan"], 1: ["hop_dong_dat_thue"], 2: ["van_ban_cho_thue"], 3: ["thoa_thuan_cap_chung"],
             4: ["dong_y_chu_tai_san"], 5: ["dong_y_the_chap"], 6: ["authorization"], 7: ["identity"]}
    attachments, _, _ = planner.build_plan_items(files, None, types)
    assert [(item["fileIndex"], item.get("componentIndex") or item["componentName"]) for item in attachments] == [
        (0, 5), (1, 7), (2, 8), (3, 9), (4, 10), (5, 11), (6, 12), (7, "Căn cước công dân")]
    added = attachments[-1]
    assert added["target"] == "add-document-dialog" and added["loaiBan"] == "Bản sao"
    assert added["fallbackComponentName"] == planner._ROWS[1]


def test_whole_bundle_goes_to_every_row_and_keeps_name():
    attachments, warnings, _ = planner.build_plan_items(
        _files(["HoSo_TronBo.pdf"]), None,
        {0: ["bang_ke", "don_tach_thua", "ban_ve", "don_bien_dong", "gcn", "hop_dong_chuyen_quyen", "identity"]})
    assert [(item["componentIndex"], item["documentName"]) for item in attachments] == [
        (1, "HoSo_TronBo.pdf"), (2, "HoSo_TronBo.pdf"), (3, "HoSo_TronBo.pdf"), (4, "HoSo_TronBo.pdf"),
        (6, "HoSo_TronBo.pdf")]
    assert len(warnings) == 1 and "dòng 1, dòng 2, dòng 3, dòng 4, dòng 6" in warnings[0]


def test_unknown_goes_to_don_row_and_missing_documents_warn():
    attachments, warnings, _ = planner.build_plan_items(_files(["la.pdf"]), None, {0: ["other"]})
    assert [(item["componentIndex"], item["documentName"]) for item in attachments] == [(1, "la")]
    assert "la.pdf" in warnings[0]
    for text in ("Mẫu số 21 (dòng 1)", "Mẫu số 22 (dòng 2)", "Mẫu số 18", "Giấy chứng nhận đã cấp (dòng 4)",
                 "chuyển quyền sử dụng đất (dòng 6)"):
        assert any(text in warning for warning in warnings), text


def test_synonyms():
    assert planner.doc_types(["don", "ban_ve_tach_thua", "don_mau_18", "GCN", "hop_dong", "cccd", "danh_muc"]) == [
        "don_tach_thua", "ban_ve", "don_bien_dong", "gcn", "hop_dong_chuyen_quyen", "identity", "bang_ke"]


def test_component_names_resolve_to_their_own_row_on_fe():
    for stt, name in planner._ROWS.items():
        assert _fe_row(name, stt) == stt
        # Dò chữ (không theo STT) cũng chỉ ra đúng dòng đó.
        assert _fe_row(name, 0) == stt


def test_attach_prompt_lists_every_type_and_keeps_bang_ke_alone():
    for doc_type in planner._ALLOWED:
        assert f"- {doc_type}:" in ATTACH_PROMPT, doc_type
    assert "CHỈ là\n  bang_ke" in ATTACH_PROMPT and "LỜI CHỨNG CỦA CÔNG CHỨNG VIÊN" in ATTACH_PROMPT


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


def test_split_sample_bundle_each_document_to_its_row_and_keeps_bang_ke(monkeypatch):
    """Tệp trọn bộ 14 trang như file mẫu: bảng kê tr.1, Đơn 21 tr.2–4, Bản vẽ tr.5–7, Đơn 18 tr.8–9, Giấy chứng nhận
    tr.10–11, hợp đồng tr.12–14 → dòng 1, 2, 3, 4, 6; bảng kê đính chung dòng 1, không thành "Giấy tờ khác"."""
    from app.services import ocr

    text = "\n".join(f"───── Trang {n}/14 ─────\nnội dung trang {n}" for n in range(1, 15))

    async def fake_ocr(files):
        return [{"name": item["name"], "type": item["type"], "text": text} for item in files]

    async def fake_segment(pages_by_file):
        return {0: [(0, "Bảng kê thành phần hồ sơ"), (1, "Đơn đề nghị tách thửa"), (4, "Bản vẽ tách thửa"),
                    (7, "Đơn đăng ký biến động"), (9, "Giấy chứng nhận AS 05128734"), (11, "Hợp đồng chuyển nhượng")]}

    async def fake_classify_ocr(files):
        return [{"name": item["name"], "text": "ocr"} for item in files]

    async def fake_classify(documents, titles=None):
        types = {0: ["bang_ke"], 1: ["don_tach_thua"], 2: ["ban_ve"], 3: ["don_bien_dong"], 4: ["gcn"],
                 5: ["hop_dong_chuyen_quyen"]}
        return {item["index"]: types[item["index"]] for item in documents}

    monkeypatch.setattr(ocr, "ocr_per_file", fake_ocr)
    monkeypatch.setattr(khanh_hoa_tach_giay_to, "_segment", fake_segment)
    monkeypatch.setattr(planner, "_ocr_for_classify", fake_classify_ocr)
    monkeypatch.setattr(planner, "_classify_with_llm", fake_classify)
    files = [SimpleNamespace(name="HoSo_TachThua_ChuyenNhuong_NhamDacDat_TronBo.pdf", type="application/pdf",
                             dataUrl=_pdf_data_url(14), role="ho_so")]

    result = asyncio.run(attach.plan(files, {"splitDocuments": True}))

    assert [(item["componentIndex"], item["sourceSegments"]) for item in result["attachments"]] == [
        (1, [{"fileIndex": 0, "pageIndexes": [1, 2, 3]}]),
        (1, [{"fileIndex": 0, "pageIndexes": [0]}]),
        (2, [{"fileIndex": 0, "pageIndexes": [4, 5, 6]}]),
        (3, [{"fileIndex": 0, "pageIndexes": [7, 8]}]),
        (4, [{"fileIndex": 0, "pageIndexes": [9, 10]}]),
        (6, [{"fileIndex": 0, "pageIndexes": [11, 12, 13]}]),
    ]
    assert not any(item.get("target") == "new" for item in result["attachments"])
    assert not any(text.startswith("Giấy không có dòng thành phần hồ sơ tương ứng") for text in result["errors"])


def test_split_failure_falls_back_to_whole_file(monkeypatch):
    from app.services import ocr

    async def fake_ocr(files):
        return [{"name": item["name"], "type": item["type"], "text": "ocr"} for item in files]

    async def broken_segment(pages_by_file):
        raise ValueError("JSON hỏng")

    async def fake_classify(documents, titles=None):
        return {0: ["don_tach_thua", "ban_ve"]}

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
# ĐIỀN — hồ sơ mẫu Nhâm Đắc Đạt (sheet "Mapping", cột "Dữ liệu mẫu")
# --------------------------------------------------------------------------------------
_HOME = {"tinh": "Tỉnh Hưng Yên", "xa": "Xã Đông Quan", "chiTietDuoiXa": "Thôn Trưng Trắc B"}
_NOI_DUNG = (
    "Đăng ký tách thửa đất số 245, tờ bản đồ số 12, diện tích 320,0 m² (GCN số vào sổ CS.08217, số phát hành AS 05128734) "
    "tại Thôn Trưng Trắc B, xã Đông Quan, tỉnh Hưng Yên thành 02 thửa, mỗi thửa 160,0 m² (ONT 100,0 m², CLN 60,0 m²); đồng "
    "thời chuyển nhượng quyền sử dụng đất thửa thứ hai từ ông Nhâm Đắc Đạt cho ông Phạm Văn Khánh theo Hợp đồng chuyển "
    "nhượng quyền sử dụng đất số công chứng 2486/2026/CCGD ngày 01/12/2026."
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
    ThuaDat_SoThua="245",
    ThuaDat_SoTo="12",
    ThuaDat_DiaChi="Thôn Trưng Trắc B, xã Đông Quan, tỉnh Hưng Yên (GCN ghi: thôn Trưng Trắc B, xã Đông Quan, huyện Đông "
    "Hưng, tỉnh Thái Bình)",
    ThuaDat_DiaChiTrenGcn="thôn Trưng Trắc B, xã Đông Quan, huyện Đông Hưng, tỉnh Thái Bình",
    Don_HinhThuc="Tách thửa",
    ThuaDat_DienTich="320,0 m²",
    GCN_SoPhatHanh="AS 05128734",
    GCN_SoVaoSo="CS.08217",
    Don_SoThuaSauTach="02",
    Don_ThuaSauTach="mỗi thửa 160,0 m² (ONT 100,0 m², CLN 60,0 m²)",
    ChuyenQuyen_HinhThuc="chuyển nhượng",
    ChuyenQuyen_ThuaChuyen="thửa thứ hai",
    BenNhan_HoTen="ông PHẠM VĂN KHÁNH",
    ChuyenQuyen_VanBan="Hợp đồng chuyển nhượng quyền sử dụng đất số công chứng 2486/2026/CCGD ngày 01/12/2026",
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
        # File mapping: chữ thường có dấu như tài khoản, không in hoa như CCCD / Đơn.
        assert values[key("fullname")] == "Nhâm Đắc Đạt"
        assert values[key("birthday")] == "03/12/2003"
        assert values[key("gender")] == "Nam"
        assert values[key("email")] == "nhamdacdat.vt@gmail.com"
        assert values[key("phoneNumber")] == "0386203212"
    assert values["data[address]"] == values["data[ownerAddress]"] == "Thôn Trưng Trắc B"
    assert values["data[province]"] == values["data[province1]"] == "Tỉnh Hưng Yên"
    assert values["data[district]"] == values["data[district1]"] == "Xã Đông Quan"
    assert values["data[isOwnerDossier]"] is True and values["data[isCheckPostOfficerQBH]"] is True
    assert values["data[noidungyeucaugiaiquyet]"] == _NOI_DUNG
    # Bên nhận không vào khối vợ/chồng (chủ hồ sơ chưa kết hôn).
    assert "data[test1]" not in values and "data[test2]" not in values
    assert values["data[diaChiThuaDat]"] == "Thôn Trưng Trắc B, xã Đông Quan, tỉnh Hưng Yên"
    assert (values["data[test4]"], values["data[test5]"]) == ("12", "245")
    assert warnings == []


def test_merge_request_uses_don_paragraph_and_other_transfer_kind():
    fields, _ = mapper.enrich(_facts(**{
        **_FACTS, "Don_HinhThuc": "Hợp thửa", "Don_NoiDungDeNghi": "Hợp thửa đất số 10 và thửa đất số 11, tờ bản đồ số 5",
        "ChuyenQuyen_HinhThuc": "Tặng cho quyền sử dụng đất", "ChuyenQuyen_ThuaChuyen": "Toàn bộ thửa đất sau hợp thửa",
        "BenNhan_HoTen": "bà NGUYỄN THỊ LAN", "ChuyenQuyen_VanBan": "Hợp đồng tặng cho số chứng thực 15 ngày 02/12/2026"}))
    assert _values(fields)["data[noidungyeucaugiaiquyet]"] == (
        "Đăng ký hợp thửa đất: Hợp thửa đất số 10 và thửa đất số 11, tờ bản đồ số 5; đồng thời tặng cho quyền sử dụng đất "
        "toàn bộ thửa đất sau hợp thửa từ ông Nhâm Đắc Đạt cho bà Nguyễn Thị Lan theo Hợp đồng tặng cho số chứng thực 15 ngày "
        "02/12/2026.")


def test_parcel_address_falls_back_to_certificate():
    fields, _ = mapper.enrich(_facts(ChuHoSo_HoTen="A", ThuaDat_DiaChiTrenGcn="thôn Trưng Trắc B, xã Đông Quan, huyện Đông "
                                     "Hưng, tỉnh Thái Bình"))
    assert _values(fields)["data[diaChiThuaDat]"] == "thôn Trưng Trắc B, xã Đông Quan, huyện Đông Hưng, tỉnh Thái Bình"


def test_missing_transfer_and_parcel_warn_and_fall_back_to_procedure_name():
    fields, warnings = mapper.enrich(_facts(ChuHoSo_DienThoai="0386203212"))
    values = _values(fields)
    assert values["data[noidungyeucaugiaiquyet]"] == mapper.NOI_DUNG_THU_TUC + "."
    assert any("mục 1 Đơn đề nghị tách thửa đất, hợp thửa đất Mẫu số 21" in text for text in warnings)
    assert any("số thửa hoặc số tờ" in text for text in warnings)
    assert any("bên nhận và hợp đồng" in text for text in warnings)
    marked = {item["name"] for item in fields if item.get("markEmpty")}
    assert {"data[identityNumber]", "data[fullname]"} <= marked


def test_proper_case_only_touches_uppercase_words():
    assert mapper.proper_case("ông PHẠM VĂN KHÁNH và bà LÊ THỊ A") == "ông Phạm Văn Khánh và bà Lê Thị A"
    assert mapper.proper_case("Nhâm Đắc Đạt") == "Nhâm Đắc Đạt"


def test_schema_fields():
    assert {"Don_NoiDungDeNghi", "ThuaDat_DiaChi", "ThuaDat_DiaChiTrenGcn", "BenNhan_HoTen", "ChuyenQuyen_VanBan",
            "ChuyenQuyen_HinhThuc", "Don_ThuaSauTach", "GCN_SoVaoSo"} <= ALLOWED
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
    for other in (_KEY_TACH_THUA, _KEY_CHUYEN_NHUONG):
        assert _detect(url, get_procedure(other)["label"].removeprefix("Quảng Trị - ")) == other
    assert _detect("https://dichvucong.khanhhoa.gov.vn/vi/padsvc/apply-online/abc", title) != _KEY


def test_registry_and_ke_khai_link_province_only():
    procedure = get_procedure(_KEY)
    assert procedure["supportsSplitDocuments"] is True and procedure["hasAttachmentStep"] is True
    assert procedure_province_slugs(procedure) == ["quangtri"]
    assert get_pipeline(_KEY).__module__.startswith(_MODULE + ".process")
    assert get_attach_pipeline(_KEY).__module__.startswith(_MODULE + ".attach")
    links = [link for link in KE_KHAI_LINKS if link["key"] == _KEY]
    assert len(links) == 1 and links[0]["code"] == "1.014365" and links[0]["label"] == procedure["label"]
    assert links[0]["provinceOnlyAgency"] is True and links[0]["agencySoToggle"] == "quangtri"


def test_dashboard_category_dat_dai():
    from app.dashboard.categories import BY_CODE

    assert BY_CODE["1.014365"] == "nong-nghiep-moi-truong"


def test_tro_ly_chi_tai_khoan_quang_tri_chon_tinh_dung_pipeline_loi():
    from app.channels.handfree import procedure_registry as handfree
    from app.channels.handfree.chat.field_review import registry as field_review_registry
    from app.channels.handfree.chat.procedure_picker.prompt import PROCEDURE_HINTS
    from app.channels.handfree.chat.script_mong import PROCEDURE_HMONG

    procedure = handfree.get_procedure(_KEY)
    core = get_procedure(_KEY)
    link = next(link for link in KE_KHAI_LINKS if link["key"] == _KEY)
    assert "Quảng Trị - " + procedure["label"] == core["label"] and procedure["detect"] == core["detect"]
    assert procedure["keKhaiUrl"] == link["url"] and handfree.procedure_code(procedure) == "1.014365"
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
