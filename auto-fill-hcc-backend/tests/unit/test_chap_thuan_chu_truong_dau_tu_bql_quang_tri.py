"""1.009748 Quảng Trị - Chấp thuận chủ trương đầu tư thuộc thẩm quyền của Ban quản lý khu công nghiệp, khu chế xuất, khu công
nghệ cao, khu kinh tế — nộp Ban quản lý khu kinh tế (tích "Sở", để trống ô "Chọn Sở", bấm thẻ Ban quản lý).

Hồ sơ mẫu Nhâm Đắc Đạt (file Mapping_ChapThuanChuTruongDauTu_BQLKKT_NhamDacDat_DVC_QuangTri + ảnh ánh xạ đính kèm TH1,
HoSo_ChapThuanChuTruongDauTu_BQLKKT_NhamDacDat_TronBo.pdf 26 trang): TP7 giải trình công nghệ → dòng 1; TP1 Văn bản đề nghị
+ TP0 bìa – danh mục → dòng 5; TP5 bản kê + 3 GCN → dòng 6; TP3 năng lực tài chính → dòng 7; TP6 văn bản 6852 → dòng 8; TP2
căn cước → dòng 9; TP4 Đề xuất → dòng 10; bỏ chọn dòng 2, 3, 4. TH2 (cơ quan nhà nước lập,
HoSo_ChapThuanChuTruongDauTu_TH2_CoQuanNhaNuoc_TronBo.pdf): Đề xuất I.1.2 → dòng 2, Tờ trình + giải trình công nghệ → dòng 3.
"""

import asyncio
import base64
from types import SimpleNamespace

import fitz

from app.pipelines._shared import fold
from app.pipelines._shared import khanh_hoa_tach_giay_to
from app.pipelines.chap_thuan_chu_truong_dau_tu_bql_quang_tri import attach
from app.pipelines.chap_thuan_chu_truong_dau_tu_bql_quang_tri.attach import planner as dispatcher
from app.pipelines.chap_thuan_chu_truong_dau_tu_bql_quang_tri.attach.dinh_kem_khong_tach import planner
from app.pipelines.chap_thuan_chu_truong_dau_tu_bql_quang_tri.attach.dinh_kem_khong_tach.prompt import (
    SYSTEM_PROMPT as ATTACH_PROMPT,
)
from app.pipelines.chap_thuan_chu_truong_dau_tu_bql_quang_tri.process import mapper
from app.pipelines.chap_thuan_chu_truong_dau_tu_bql_quang_tri.process.schema import (
    ALLOWED,
    COMPACT_COMP_BY_NAME,
    UI_COMP_BY_NAME,
)
from app.procedures.ke_khai_links import KE_KHAI_LINKS, procedure_province_slugs
from app.procedures.registry import PROCEDURES, get_attach_pipeline, get_pipeline, get_procedure

_KEY = "chap-thuan-chu-truong-dau-tu-bql-quang-tri"
_MODULE = "app.pipelines.chap_thuan_chu_truong_dau_tu_bql_quang_tri"
_URL = "https://dichvucong.quangtri.gov.vn/vi/padsvc/apply-online/abc"
_HINH_THUC = (" (Hình thức nộp: Bản điện tử có ký số hoặc bản sao chứng thực điện tử. Trường hợp nộp bản chụp (bản scan) thì "
              "người nộp mang bản chính hoặc bản sao có chứng thực đến nộp khi đến nhận kết quả hoặc gửi qua dịch vụ bưu "
              "chính);")
# Cột "Tên giấy tờ" của 10 dòng trên cổng (ảnh ánh xạ, quy trình 11/KKT).
_ROWS = [
    "+ Nội dung giải trình về công nghệ sử dụng trong dự án đầu tư đối với dự án thuộc diện thẩm định, lấy ý kiến về công "
    "nghệ theo quy định của pháp luật về chuyển giao công nghệ;" + _HINH_THUC,
    "+ Đề xuất dự án đầu tư gồm các nội dung chủ yếu sau: mục tiêu, quy mô đầu tư, vốn đầu tư, địa điểm, thời hạn, tiến độ "
    "thực hiện, tác động, hiệu quả kinh tế - xã hội của dự án; thông tin về hiện trạng sử dụng đất tại địa điểm thực hiện "
    "dự án, điều kiện thu hồi đất đối với dự án thuộc diện thu hồi đất, dự kiến nhu cầu sử dụng đất (nếu có); đánh giá sơ "
    "bộ tác động môi trường (nếu có); dự kiến hình thức lựa chọn nhà đầu tư và điều kiện đối với nhà đầu tư (nếu có); cơ "
    "chế, chính sách đặc biệt (nếu có). Trường hợp pháp luật về xây dựng quy định lập báo cáo nghiên cứu tiền khả thi thì "
    "cơ quan nhà nước có thẩm quyền được sử dụng báo cáo nghiên cứu tiền khả thi thay cho đề xuất dự án đầu tư." + _HINH_THUC,
    "- Hồ sơ đề nghị chấp thuận chủ trương đầu tư dự án đầu tư do cơ quan nhà nước có thẩm quyền lập bao gồm:" + _HINH_THUC
    + " + Tờ trình chấp thuận chủ trương đầu tư;",
    "+ Hợp đồng BCC đối với dự án đầu tư theo hình thức hợp đồng BCC;" + _HINH_THUC,
    "+ Văn bản đề nghị thực hiện dự án đầu tư, gồm cả cam kết chịu mọi chi phí, rủi ro nếu dự án không được chấp thuận;"
    + _HINH_THUC,
    "+ Trường hợp dự án đầu tư không đề nghị Nhà nước giao đất, cho thuê đất, cho phép chuyển mục đích sử dụng đất thì nộp "
    "bản sao giấy tờ về quyền sử dụng đất hoặc tài liệu khác xác định quyền sử dụng địa điểm để thực hiện dự án đầu tư;"
    + _HINH_THUC,
    "+ Tài liệu chứng minh năng lực tài chính của nhà đầu tư gồm ít nhất một trong các tài liệu sau: báo cáo tài chính 02 năm "
    "gần nhất của nhà đầu tư; cam kết hỗ trợ tài chính của công ty mẹ; cam kết hỗ trợ tài chính của tổ chức tài chính; bảo "
    "lãnh về năng lực tài chính của nhà đầu tư; tài liệu khác chứng minh năng lực tài chính của nhà đầu tư" + _HINH_THUC,
    "+ Tài liệu khác liên quan đến dự án đầu tư, yêu cầu về điều kiện, năng lực của nhà đầu tư theo quy định của pháp luật "
    "(nếu có);" + _HINH_THUC,
    "+ Tài liệu về tư cách pháp lý của nhà đầu tư;" + _HINH_THUC,
    "+ Đề xuất dự án đầu tư gồm các nội dung chủ yếu sau: nhà đầu tư hoặc hình thức lựa chọn nhà đầu tư, mục tiêu đầu tư, quy "
    "mô đầu tư, vốn đầu tư và phương án huy động vốn, địa điểm, thời hạn, tiến độ thực hiện, thông tin về hiện trạng sử dụng "
    "đất tại địa điểm thực hiện dự án và đề xuất nhu cầu sử dụng đất (nếu có), nhu cầu về lao động, đề xuất hưởng ưu đãi "
    "đầu tư, tác động, hiệu quả kinh tế - xã hội của dự án; đánh giá sơ bộ tác động môi trường (nếu có)." + _HINH_THUC,
]


def _components(rows: list[str]) -> list[dict]:
    return [{"index": index, "componentName": name} for index, name in enumerate(rows, start=1)]


def _fe_matches(row_text: str, name: str) -> bool:
    row, want = fold(row_text), fold(name)
    return row == want or want in row or row in want


def _files(names: list[str]) -> list[dict]:
    return [{"name": name, "type": "application/pdf"} for name in names]


def _plan(names: list[str], types: dict, rows: list[str] | None = _ROWS):
    return planner.build_plan_items(_files(names), None, types, _components(rows) if rows else None)


# --------------------------------------------------------------------------------------
# ĐÍNH KÈM — KHÔNG TÁCH
# --------------------------------------------------------------------------------------
_TH1_FILES = [
    "TP0_Bia_DanhMucHoSo.pdf",
    "TP1_VanBanDeNghiThucHienDuAn_MauI.1.1.pdf",
    "TP2_TaiLieuTuCachPhapLy_BanSaoCanCuoc.pdf",
    "TP3_NangLucTaiChinh_XacNhanSoDu_CamKetTinDung.pdf",
    "TP4_DeXuatDuAnDauTu_MauI.1.3.pdf",
    "TP5_BanKe_BanSao_03GCN_QSDD.pdf",
    "TP6_TaiLieuKhac_VanBan6852_UBNDTinh.pdf",
    "TP7_NoiDungGiaiTrinhCongNghe.pdf",
]
_TH1_TYPES = {0: ["danh_muc"], 1: ["van_ban_de_nghi"], 2: ["identity"], 3: ["nang_luc_tai_chinh"], 4: ["de_xuat"],
              5: ["quyen_su_dung_dat"], 6: ["van_ban_du_an"], 7: ["giai_trinh_cong_nghe"]}


def test_th1_sample_follows_attachment_mapping():
    """Ảnh ánh xạ TH1: 7 dòng tích (1, 5, 6, 7, 8, 9, 10), 8 tệp; dòng 5 = TP1 rồi TP0 đính chung; Bản chính dòng 1, 5, 10,
    Bản sao dòng 6–9; dòng 2, 3, 4 không có tệp → FE bỏ tick."""
    attachments, warnings, _ = _plan(_TH1_FILES, _TH1_TYPES)
    assert [(item["componentIndex"], item["fileIndex"], item["loaiBan"]) for item in attachments] == [
        (1, 7, "Bản chính"),
        (5, 1, "Bản chính"), (5, 0, "Bản chính"),
        (6, 5, "Bản sao"), (7, 3, "Bản sao"), (8, 6, "Bản sao"), (9, 2, "Bản sao"),
        (10, 4, "Bản chính"),
    ]
    assert all(item["target"] == "attp-row" and item["untickUnplannedRows"] is True for item in attachments)
    assert all(item["componentName"] == _ROWS[item["componentIndex"] - 1] for item in attachments)
    assert warnings == ["'TP0_Bia_DanhMucHoSo.pdf' là bìa / danh mục hồ sơ — đính kèm chung dòng 5; cán bộ bỏ nếu không cần."]


def test_th2_state_prepared_dossier_uses_rows_2_and_3():
    """TH2 (UBND phường lập): Đề xuất I.1.2 → dòng 2; Tờ trình → dòng 3, giải trình công nghệ đính chung sau Tờ trình (không
    vào dòng 1); không nhắc thiếu Văn bản đề nghị."""
    attachments, warnings, _ = _plan(["TH2_ToTrinh.pdf", "TH2_DeXuat_I12.pdf", "TP7_GiaiTrinh.pdf"],
                                     {0: ["to_trinh"], 1: ["de_xuat_co_quan"], 2: ["giai_trinh_cong_nghe"]})
    assert [(item["componentIndex"], item["fileIndex"], item["loaiBan"]) for item in attachments] == [
        (2, 1, "Bản chính"), (3, 0, "Bản chính"), (3, 2, "Bản chính")]
    assert warnings == []
    # Tệp trọn bộ TH2 (Tờ trình + Đề xuất I.1.2 + giải trình) khi tắt tách → nguyên tệp vào dòng 2 và 3.
    attachments, warnings, _ = _plan(["HoSo_TH2_TronBo.pdf"],
                                     {0: ["to_trinh", "de_xuat_co_quan", "giai_trinh_cong_nghe"]})
    assert [(item["componentIndex"], item["documentName"]) for item in attachments] == [
        (2, "HoSo_TH2_TronBo.pdf"), (3, "HoSo_TH2_TronBo.pdf")]
    assert len(warnings) == 1 and "dòng 2, dòng 3" in warnings[0]


def test_default_table_when_extension_sends_no_rows_resolves_on_fe():
    attachments, warnings, _ = _plan(_TH1_FILES, _TH1_TYPES, rows=None)
    assert [item["componentIndex"] for item in attachments] == [1, 5, 5, 6, 7, 8, 9, 10]
    assert any("Không đọc được bảng thành phần hồ sơ" in text for text in warnings)
    for item in attachments:
        assert [index for index, row in enumerate(_ROWS, start=1) if _fe_matches(row, item["componentName"])] == [
            item["componentIndex"]], item["componentName"]


def test_row_roles_of_portal_table():
    assert [planner.row_role(row) for row in planner.portal_rows(_components(_ROWS))] == [
        "giai_trinh_cong_nghe", "de_xuat_co_quan", "to_trinh", "bcc", "de_nghi", "quyen_su_dung_dat", "nang_luc", "khac",
        "tu_cach", "de_xuat"]
    assert [planner.row_role(row) for row in planner.default_rows()] == [
        planner.row_role(row) for row in planner.portal_rows(_components(_ROWS))]


def test_whole_bundle_goes_to_every_row_of_its_documents():
    types = {0: ["danh_muc", "van_ban_de_nghi", "identity", "nang_luc_tai_chinh", "de_xuat", "quyen_su_dung_dat",
                 "van_ban_du_an", "giai_trinh_cong_nghe"]}
    attachments, warnings, _ = _plan(["HoSo_TronBo.pdf"], types)
    assert [item["componentIndex"] for item in attachments] == [1, 5, 6, 7, 8, 9, 10]
    assert {item["documentName"] for item in attachments} == {"HoSo_TronBo.pdf"}
    assert len(warnings) == 1


def test_unknown_goes_to_other_documents_row_and_rare_types():
    attachments, warnings, _ = _plan(["la.pdf", "bcc.pdf", "bao-cao.pdf", "uy-quyen.pdf", "de-nghi.pdf"],
                                     {0: ["other"], 1: ["hop_dong_bcc"], 2: ["bao_cao_tinh_hinh"], 3: ["authorization"],
                                      4: ["van_ban_de_nghi"]}, )
    assert [(item["componentIndex"], item["fileIndex"]) for item in attachments] == [
        (4, 1), (5, 4), (5, 3), (8, 0), (10, 2)]
    assert "loaiBan" not in attachments[0]  # dòng BCC: giữ loại bản mặc định của cổng
    assert not any("la.pdf" in text for text in warnings)  # giấy lạ vào đúng dòng "Tài liệu khác"
    assert planner.doc_types(["GCN", "cccd", "bia", "de_xuat_cq"]) == [
        "quyen_su_dung_dat", "identity", "danh_muc", "de_xuat_co_quan"]


def test_missing_documents_warn_for_investor_dossier():
    _, warnings, _ = _plan(["cccd.pdf"], {0: ["identity"]})
    assert any("Văn bản đề nghị" in text for text in warnings)
    assert any("Đề xuất dự án" in text for text in warnings)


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


def test_split_sample_bundle_each_document_to_its_row_without_missing_pages(monkeypatch):
    """Tệp trọn bộ 26 trang như file mẫu: bìa – danh mục tr.1–2, Văn bản đề nghị tr.3–8, căn cước tr.9, số dư + cam kết tín
    dụng tr.10–11, Đề xuất tr.12–19, bản kê + 3 GCN tr.20–23 (LLM chia thành 4 giấy như lượt chạy thật — gộp lại một tệp
    theo ảnh ánh xạ "không tách"), văn bản 6852 tr.24, giải trình công nghệ tr.25–26."""
    from app.services import ocr

    text = "\n".join(f"───── Trang {n}/26 ─────\nnội dung trang {n}" for n in range(1, 27))

    async def fake_ocr(files):
        return [{"name": item["name"], "type": item["type"], "text": text} for item in files]

    async def fake_segment(pages_by_file):
        return {0: [(0, "Danh mục hồ sơ"), (2, "Văn bản đề nghị"), (8, "Căn cước"), (9, "Năng lực tài chính"),
                    (11, "Đề xuất dự án"), (19, "Bản kê Giấy chứng nhận"), (20, "GCN AT 05128901"),
                    (21, "GCN AT 05128902"), (22, "GCN AT 05128903"), (23, "Văn bản 6852"), (24, "Giải trình công nghệ")]}

    async def fake_classify_ocr(files):
        return [{"name": item["name"], "text": "ocr"} for item in files]

    async def fake_classify(documents, titles=None):
        types = {0: ["danh_muc"], 1: ["van_ban_de_nghi"], 2: ["identity"], 3: ["nang_luc_tai_chinh"], 4: ["de_xuat"],
                 5: ["quyen_su_dung_dat"], 6: ["quyen_su_dung_dat"], 7: ["quyen_su_dung_dat"], 8: ["quyen_su_dung_dat"],
                 9: ["van_ban_du_an"], 10: ["giai_trinh_cong_nghe"]}
        return {item["index"]: types[item["index"]] for item in documents}

    monkeypatch.setattr(ocr, "ocr_per_file", fake_ocr)
    monkeypatch.setattr(khanh_hoa_tach_giay_to, "_segment", fake_segment)
    monkeypatch.setattr(planner, "_ocr_for_classify", fake_classify_ocr)
    monkeypatch.setattr(planner, "_classify_with_llm", fake_classify)
    files = [SimpleNamespace(name="HoSo_ChapThuanChuTruongDauTu_BQLKKT_NhamDacDat_TronBo.pdf", type="application/pdf",
                             dataUrl=_pdf_data_url(26), role="ho_so")]

    result = asyncio.run(attach.plan(files, {"splitDocuments": True,
                                             "attachmentContext": {"components": _components(_ROWS)}}))

    def pages(first: int, last: int) -> list[dict]:
        return [{"fileIndex": 0, "pageIndexes": list(range(first, last + 1))}]

    assert [(item["componentIndex"], item["sourceSegments"]) for item in result["attachments"]] == [
        (1, pages(24, 25)),
        (5, pages(2, 7)), (5, pages(0, 1)),
        (6, pages(19, 22)), (7, pages(9, 10)), (8, pages(23, 23)), (9, pages(8, 8)),
        (10, pages(11, 18)),
    ]
    used = sorted(p for item in result["attachments"] for seg in item["sourceSegments"] for p in seg["pageIndexes"])
    assert used == list(range(26))
    assert not any(item.get("target") == "new" for item in result["attachments"])
    assert next(item for item in result["attachments"] if item["componentIndex"] == 6)["documentName"] == (
        "Giấy tờ về quyền sử dụng đất")


def test_merge_adjacent_keeps_non_contiguous_or_different_documents_apart():
    from app.pipelines.chap_thuan_chu_truong_dau_tu_bql_quang_tri.attach.dinh_kem_tach.planner import merge_adjacent

    def item(row: int, doc_type: str, pages: list[int], file_index: int = 0) -> dict:
        return {"componentIndex": row, "detectedType": doc_type, "target": "attp-row", "documentName": doc_type,
                "sourceSegments": [{"fileIndex": file_index, "pageIndexes": pages}]}

    merged = merge_adjacent([item(6, "gcn", [3]), item(6, "gcn", [4, 5]), item(6, "gcn", [7]), item(6, "ke", [8]),
                             item(7, "ke", [9]), item(7, "ke", [10], file_index=1)])
    assert [(m["componentIndex"], m["sourceSegments"][0]["pageIndexes"]) for m in merged] == [
        (6, [3, 4, 5]), (6, [7]), (6, [8]), (7, [9]), (7, [10])]


def test_split_failure_falls_back_to_whole_file(monkeypatch):
    from app.services import ocr

    async def fake_ocr(files):
        return [{"name": item["name"], "type": item["type"], "text": "ocr"} for item in files]

    async def broken_segment(pages_by_file):
        raise ValueError("JSON hỏng")

    async def fake_classify(documents, titles=None):
        return {0: ["van_ban_de_nghi", "de_xuat"]}

    monkeypatch.setattr(ocr, "ocr_per_file", fake_ocr)
    monkeypatch.setattr(khanh_hoa_tach_giay_to, "_segment", broken_segment)
    monkeypatch.setattr(planner, "_ocr_for_classify", fake_ocr)
    monkeypatch.setattr(planner, "_classify_with_llm", fake_classify)
    files = [SimpleNamespace(name="ho-so.pdf", type="application/pdf", dataUrl=_pdf_data_url(2), role="ho_so")]

    result = asyncio.run(attach.plan(files, {"splitDocuments": True}))

    assert [(item["componentIndex"], "sourceSegments" in item) for item in result["attachments"]] == [
        (5, False), (10, False)]
    assert result["errors"][0].startswith("Tách giấy tờ: JSON hỏng")


# --------------------------------------------------------------------------------------
# ĐIỀN — hồ sơ mẫu Nhâm Đắc Đạt (sheet "Mapping", cột "Dữ liệu mẫu")
# --------------------------------------------------------------------------------------
_HOME = {"tinh": "Tỉnh Hưng Yên", "xa": "Xã Đông Quan", "chiTietDuoiXa": "Thôn Trưng Trắc B"}
_FACTS = dict(
    ChuHoSo_HoTen="NHÂM ĐẮC ĐẠT",
    ChuHoSo_NgaySinh="03/12/2003",
    ChuHoSo_GioiTinh="Nam",
    ChuHoSo_SoDinhDanh="034203010212",
    ChuHoSo_NgayCap="01/07/2026",
    ChuHoSo_NoiCuTru=_HOME,
    ChuHoSo_DienThoai="0386 203 212",
    ChuHoSo_Email="nhamdacdat.vt@gmail.com",
    DuAn_Ten="Xưởng sản xuất gạch không nung và cấu kiện bê tông đúc sẵn Đạt Phát.",
    DuAn_DiaDiem="Thửa đất số 215, 216, 217, tờ bản đồ số 12, Tổ dân phố Đức Thị, phường Đồng Sơn, tỉnh Quảng Trị. Địa "
    "điểm nằm ngoài khu công nghiệp, khu chế xuất, khu công nghệ cao, khu kinh tế.",
    DuAn_DongThoiChapThuanNhaDauTu="có",
    DuAn_TongVon="18.000.000.000 đồng (Mười tám tỷ đồng) và tương đương 683.112 USD",
    DuAn_NhaDauTu="NHÂM ĐẮC ĐẠT",
)
# Cột "Dữ liệu mẫu" dòng 27 (Nội dung giải quyết).
_TRICH_YEU = (
    "Đề nghị chấp thuận chủ trương đầu tư đồng thời chấp thuận nhà đầu tư dự án Xưởng sản xuất gạch không nung và cấu kiện "
    "bê tông đúc sẵn Đạt Phát tại Thửa đất số 215, 216, 217, tờ bản đồ số 12, Tổ dân phố Đức Thị, phường Đồng Sơn, tỉnh "
    "Quảng Trị – Nhà đầu tư: NHÂM ĐẮC ĐẠT – Tổng vốn đầu tư 18.000.000.000 đồng."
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
        assert values[key("fullname")] == "NHÂM ĐẮC ĐẠT"  # giữ IN HOA như giấy (điểm cần xác nhận 4)
        assert values[key("birthday")] == "03/12/2003"
        assert values[key("gender")] == "Nam"
        assert values[key("email")] == "nhamdacdat.vt@gmail.com"
        assert values[key("phoneNumber")] == "0386203212"
    assert values["data[address]"] == values["data[ownerAddress]"] == "Thôn Trưng Trắc B"
    assert values["data[province]"] == values["data[province1]"] == "Tỉnh Hưng Yên"
    assert values["data[district]"] == values["data[district1]"] == "Xã Đông Quan"
    assert values["data[isOwnerDossier]"] is True and values["data[isCheckPostOfficerQBH]"] is True
    assert values["data[noidungyeucaugiaiquyet]"] == _TRICH_YEU
    assert "data[identityAgency]" not in values and "data[ownerIdentityAgency]" not in values
    assert warnings == []


def test_trich_yeu_variants():
    def trich_yeu(**facts) -> str:
        return _values(mapper.enrich(_facts(**facts))[0])["data[noidungyeucaugiaiquyet]"]

    # Hồ sơ cơ quan nhà nước lập: chủ hồ sơ là UBND phường, nhà đầu tư lấy từ Tờ trình; địa điểm có phần ngoặc ghi chú.
    assert trich_yeu(ChuHoSo_HoTen="Ủy ban nhân dân phường Đồng Sơn", DuAn_Ten="Dự án Nhà máy gỗ",
                     DuAn_DiaDiem="Lô CN-05, Khu kinh tế Đông Nam, tỉnh Quảng Trị (trong khu kinh tế)",
                     DuAn_NhaDauTu="CÔNG TY TNHH GỖ VIỆT", DuAn_TongVon="25.500.000.000 đồng") == (
        "Đề nghị chấp thuận chủ trương đầu tư dự án Nhà máy gỗ tại Lô CN-05, Khu kinh tế Đông Nam, tỉnh Quảng Trị – Nhà đầu "
        "tư: CÔNG TY TNHH GỖ VIỆT – Tổng vốn đầu tư 25.500.000.000 đồng.")
    # Thiếu nhà đầu tư của dự án → tên chủ hồ sơ; thiếu hết → tên thủ tục.
    assert trich_yeu(ChuHoSo_HoTen="NGUYỄN VĂN A") == "Đề nghị chấp thuận chủ trương đầu tư – Nhà đầu tư: NGUYỄN VĂN A."
    assert trich_yeu() == "Đề nghị chấp thuận chủ trương đầu tư."


def test_authorized_submitter_in_part_one_investor_in_part_two():
    fields, warnings = mapper.enrich(_facts(**_FACTS, NguoiNop_HoTen="TRẦN VĂN BÌNH", NguoiNop_SoDinhDanh="044090001234"))
    values = _values(fields)
    assert values["data[fullname]"] == "TRẦN VĂN BÌNH" and values["data[ownerFullname]"] == "NHÂM ĐẮC ĐẠT"
    assert values["data[isOwnerDossier]"] is False
    assert "data[phoneNumber]" not in values
    assert any("Điện thoại liên hệ" in text for text in warnings)


def test_missing_sources_clear_prefilled_account_fields():
    fields, warnings = mapper.enrich(_facts(DuAn_Ten="Nhà máy gạch"))
    assert warnings and "nhà đầu tư" in warnings[0]
    marked = {item["name"] for item in fields if item.get("markEmpty")}
    assert {"data[identityNumber]", "data[fullname]", "data[phoneNumber]"} <= marked


def test_schema_fields():
    assert {"DuAn_Ten", "DuAn_DiaDiem", "DuAn_TongVon", "DuAn_NhaDauTu", "DuAn_DongThoiChapThuanNhaDauTu",
            "NguoiNop_HoTen"} <= ALLOWED
    assert COMPACT_COMP_BY_NAME["ChuHoSo_NoiCuTru"] == "x-select-area"
    assert COMPACT_COMP_BY_NAME["ChuHoSo_NgayCap"] == "x-date"
    mapping_keys = {
        "data[identityNumber]", "data[identityDate]", "data[identityAgency]", "data[fullname]", "data[birthday]",
        "data[gender]", "data[email]", "data[phoneNumber]", "data[address]", "data[province]", "data[district]",
        "data[isOwnerDossier]", "data[isCheckPostOfficerQBH]", "data[ownerIdentityNumber]", "data[ownerIdentityDate]",
        "data[ownerIdentityAgency]", "data[ownerFullname]", "data[ownerBirthday]", "data[ownerGender]",
        "data[ownerEmail]", "data[ownerPhoneNumber]", "data[ownerAddress]", "data[province1]", "data[district1]",
        "data[noidungyeucaugiaiquyet]",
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


def test_detect_by_page_title_not_swapped_with_other_investment_procedures():
    dom = "Thủ tục chấp thuận chủ trương đầu tư của Ban Quản lý quy định tại khoản 7 Điều 33 Nghị định số 31/2021/NĐ-CP"
    assert _detect(_URL, dom) == _KEY
    assert _detect("https://dichvucong.laocai.gov.vn/vi/padsvc/apply-online/abc", dom) != _KEY
    assert _detect(_URL, "Thủ tục điều chỉnh dự án đầu tư thuộc thẩm quyền chấp thuận chủ trương đầu tư của Ban Quản lý") \
        == "dieu-chinh-du-an-dau-tu-bql-quang-tri"
    assert _detect(_URL, "Thủ tục chấp thuận chủ trương đầu tư thuộc thẩm quyền của Chủ tịch Uỷ ban nhân dân cấp tỉnh") \
        == "chap-thuan-chu-truong-dau-tu-ubnd-tinh-quang-tri"


def test_registry_and_ke_khai_link_tick_so_then_ban_quan_ly_card():
    procedure = get_procedure(_KEY)
    assert procedure["supportsSplitDocuments"] is True and procedure["hasAttachmentStep"] is True
    assert procedure_province_slugs(procedure) == ["quangtri"]
    assert get_pipeline(_KEY).__module__.startswith(_MODULE + ".process")
    assert get_attach_pipeline(_KEY).__module__.startswith(_MODULE + ".attach")
    links = [link for link in KE_KHAI_LINKS if link["key"] == _KEY]
    assert len(links) == 1 and links[0]["code"] == "1.009748" and links[0]["label"] == procedure["label"]
    assert links[0]["url"] == "https://dichvucong.gov.vn/thu-tuc-hanh-chinh/019d2bfc-9b44-73f5-b7e6-d0073dd6fe1e"
    assert links[0]["provinceOnlyAgency"] is True and links[0]["selectSo"] is True
    assert "soAgencyByProvince" not in links[0] and links[0]["submitCardIncludes"] == "Ban quản lý khu kinh tế"


def test_dashboard_category_kinh_te():
    from app.dashboard.categories import BY_CODE

    assert BY_CODE["1.009748"] == "tai-chinh"


def test_tro_ly_chi_tai_khoan_quang_tri_tich_so_chon_the_ban_quan_ly():
    from app.channels.handfree import procedure_registry as handfree
    from app.channels.handfree.chat.field_review import registry as field_review_registry
    from app.channels.handfree.chat.procedure_picker.prompt import PROCEDURE_HINTS
    from app.channels.handfree.chat.script_mong import PROCEDURE_HMONG

    procedure = handfree.get_procedure(_KEY)
    core = get_procedure(_KEY)
    link = next(link for link in KE_KHAI_LINKS if link["key"] == _KEY)
    assert "Quảng Trị - " + procedure["label"] == core["label"] and procedure["detect"] == core["detect"]
    assert procedure["keKhaiUrl"] == link["url"] and handfree.procedure_code(procedure) == "1.009748"
    assert procedure["agencyProvinceOnly"] is True and procedure["agencySoFirst"] is True
    assert "agencySoByProvince" not in procedure and procedure["agencyCardIncludes"] == link["submitCardIncludes"]
    assert procedure["agencyProvince"] == "Quảng Trị"
    assert procedure["bxdFlow"]["capability"] == "supportsBxdFlowQuangTri"
    assert procedure["supportsSplitDocuments"] is True
    assert field_review_registry.get(_KEY)["required"] == ()
    assert handfree.is_allowed_in_province(procedure, "quangtri")
    assert not handfree.is_allowed_in_province(procedure, "khanhhoa")
    assert handfree.get_pipeline(_KEY) is get_pipeline(_KEY)
    assert handfree.get_attach_pipeline(_KEY) is get_attach_pipeline(_KEY)
    assert PROCEDURE_HMONG[_KEY] and PROCEDURE_HINTS[_KEY]
