"""1.009759 Quảng Trị - Điều chỉnh dự án đầu tư thuộc thẩm quyền chấp thuận chủ trương đầu tư của Ban Quản lý — nộp Ban
quản lý khu kinh tế.

Hồ sơ mẫu Nhâm Đắc Đạt (file Mapping_DieuChinhDuAnDauTu_TH1_DieuChinhChung_NhamDacDat_DVC_QuangTri_BQLKKT + ảnh ánh xạ đính
kèm Trường hợp 1): 01 Giải trình → dòng 1; 03a Văn bản đề nghị Mẫu I.1.8 + 03b xác nhận giao dịch bảo đảm + 03c bản sao
QĐ 2156 & căn cước (một tệp) → dòng 3; 04 Báo cáo tình hình → dòng 4; bỏ chọn dòng 2, 5. Bìa – danh mục (sheet ghi không
đính) vẫn không bỏ tệp: đính cuối dòng 3 kèm cảnh báo, như 1.009645. Bảng TH2–TH9 dựng theo danh mục thành phần trong bộ hồ
sơ mẫu 9 trường hợp.
"""

import asyncio
import base64
from types import SimpleNamespace

import fitz

from app.pipelines._shared import fold
from app.pipelines._shared import khanh_hoa_tach_giay_to
from app.pipelines.dieu_chinh_du_an_dau_tu_bql_quang_tri import attach
from app.pipelines.dieu_chinh_du_an_dau_tu_bql_quang_tri.attach import planner as dispatcher
from app.pipelines.dieu_chinh_du_an_dau_tu_bql_quang_tri.attach.dinh_kem_khong_tach import planner
from app.pipelines.dieu_chinh_du_an_dau_tu_bql_quang_tri.attach.dinh_kem_khong_tach.prompt import (
    SYSTEM_PROMPT as ATTACH_PROMPT,
)
from app.pipelines.dieu_chinh_du_an_dau_tu_bql_quang_tri.process import mapper
from app.pipelines.dieu_chinh_du_an_dau_tu_bql_quang_tri.process.schema import (
    ALLOWED,
    COMPACT_COMP_BY_NAME,
    UI_COMP_BY_NAME,
)
from app.procedures.ke_khai_links import KE_KHAI_LINKS, procedure_province_slugs
from app.procedures.registry import PROCEDURES, get_attach_pipeline, get_pipeline, get_procedure

_KEY = "dieu-chinh-du-an-dau-tu-bql-quang-tri"
_MODULE = "app.pipelines.dieu_chinh_du_an_dau_tu_bql_quang_tri"
_HINH_THUC = (" (Hình thức nộp: Bản điện tử có ký số hoặc bản sao chứng thực điện tử. Trường hợp nộp bản chụp (bản scan) thì "
              "người nộp mang bản chính hoặc bản sao có chứng thực đến nộp khi đến nhận kết quả hoặc gửi qua dịch vụ bưu "
              "chính).")

# Bảng 5 dòng Trường hợp 1 trên cổng (ảnh ánh xạ, cột "Tên giấy tờ").
_TH1 = [
    "- Giải trình hoặc cung cấp tài liệu liên quan đến việc điều chỉnh những nội dung quy định tại các điểm b, c, d, đ, e, "
    "g và h khoản 1 Điều 33 của Luật Đầu tư (nếu có)." + _HINH_THUC,
    "- Quyết định của nhà đầu tư về việc điều chỉnh dự án đầu tư đối với nhà đầu tư là tổ chức;" + _HINH_THUC,
    "- Văn bản đề nghị điều chỉnh dự án đầu tư;" + _HINH_THUC,
    "- Báo cáo tình hình triển khai dự án đầu tư đến thời điểm điều chỉnh;" + _HINH_THUC,
    "Bản sao Hợp đồng BCC (đối với dự án đầu tư theo hình thức Hợp đồng BCC)",
]
# Các trường hợp khác (danh mục "theo thành phần trên Cổng dịch vụ công" của bộ hồ sơ mẫu, viết đủ chữ viết tắt).
_TH2 = [
    "- Văn bản đề nghị điều chỉnh dự án đầu tư;",
    "- Báo cáo tình hình thực hiện dự án đầu tư đến thời điểm chuyển nhượng dự án đầu tư;",
    "- Hợp đồng hoặc hợp đồng nguyên tắc về việc chuyển nhượng một phần hoặc toàn bộ dự án đầu tư;",
    "- Bản sao tài liệu về tư cách pháp lý của nhà đầu tư chuyển nhượng và nhận chuyển nhượng dự án đầu tư;",
    "- Bản sao Giấy chứng nhận đăng ký đầu tư hoặc Quyết định chấp thuận chủ trương đầu tư, Quyết định chấp thuận nhà đầu "
    "tư (nếu có);",
    "- Bản sao Hợp đồng BCC (đối với dự án đầu tư theo hình thức Hợp đồng BCC);",
    "- Bản sao một trong các tài liệu sau của nhà đầu tư nhận chuyển nhượng dự án đầu tư: báo cáo tài chính 02 năm gần nhất "
    "hoặc báo cáo kiểm toán vốn chủ sở hữu của nhà đầu tư, cam kết hỗ trợ tài chính của công ty mẹ, bảo lãnh về năng lực "
    "tài chính của nhà đầu tư;",
]
_TH3 = [
    "- Văn bản đề nghị điều chỉnh dự án đầu tư;",
    "- Hợp đồng chuyển nhượng dự án đầu tư giữa bên nhận bảo đảm và nhà đầu tư nhận chuyển nhượng;",
    "- Văn bản đề nghị điều chỉnh dự án đầu tư (Mẫu I.1.8.g);",
    "- Hợp đồng hoặc văn bản xác nhận giao dịch bảo đảm (nếu có);",
    "- Tài liệu khác (nếu có);",
    "- Tài liệu về tư cách pháp lý của nhà đầu tư chuyển nhượng và nhận chuyển nhượng;",
    "- Bản sao Giấy chứng nhận đăng ký đầu tư; Quyết định chấp thuận chủ trương đầu tư; Quyết định chấp thuận nhà đầu tư "
    "(nếu có);",
    "- Tài liệu năng lực tài chính của nhà đầu tư nhận chuyển nhượng;",
    "- Văn bản xác nhận của bên nhận bảo đảm về tình trạng pháp lý của tài sản bảo đảm;",
]
_TH4 = [
    "- Văn bản đề nghị điều chỉnh dự án đầu tư;",
    "- Báo cáo tình hình thực hiện dự án đầu tư đến thời điểm chia, tách, sáp nhập dự án;",
    "- Văn bản đề nghị điều chỉnh dự án đầu tư (Mẫu I.1.8.a);",
    "- Tài liệu về tư cách pháp lý của nhà đầu tư;",
    "- Tài liệu về tư cách pháp lý của tổ chức kinh tế sau khi tổ chức lại;",
    "- Giải trình hoặc cung cấp tài liệu liên quan đến việc điều chỉnh những nội dung quy định tại các điểm b, c, d, đ, e, "
    "g và h khoản 1 Điều 32 (nếu có);",
]
_TH5 = [
    "- Văn bản đề nghị điều chỉnh dự án đầu tư;",
    "- Tài liệu về tư cách pháp lý của tổ chức kinh tế sau khi tổ chức lại;",
    "- Bản sao nghị quyết hoặc quyết định của nhà đầu tư là tổ chức kinh tế bị tổ chức lại về việc xử lý tài sản, quyền và "
    "nghĩa vụ liên quan đến dự án đầu tư;",
    "- Giải trình hoặc cung cấp tài liệu liên quan (nếu có);",
    "- Bản sao Giấy chứng nhận đăng ký đầu tư, Quyết định chấp thuận chủ trương đầu tư, Quyết định chấp thuận nhà đầu tư "
    "(nếu có);",
]
_TH6 = [
    "- Văn bản đề nghị điều chỉnh dự án đầu tư;",
    "- Báo cáo tình hình thực hiện dự án đầu tư đến thời điểm góp vốn;",
    "- Thỏa thuận của các cổ đông, thành viên về việc sử dụng quyền sử dụng đất, tài sản gắn liền với đất thuộc dự án đầu "
    "tư để góp vốn;",
    "- Tài liệu về tư cách pháp lý của nhà đầu tư góp vốn, nhà đầu tư nhận góp vốn;",
    "- Bản sao Giấy chứng nhận đăng ký đầu tư, Quyết định chấp thuận chủ trương đầu tư, Quyết định chấp thuận nhà đầu tư "
    "(nếu có) của bên góp vốn;",
    "- Văn bản đề nghị điều chỉnh dự án đầu tư (Mẫu I.1.8.h);",
]
_TH7 = [
    "- Văn bản đề nghị điều chỉnh dự án đầu tư;",
    "- Báo cáo tình hình thực hiện dự án đầu tư đến thời điểm hợp tác kinh doanh;",
    "- Bản sao hợp đồng hợp tác kinh doanh;",
    "- Tài liệu về tư cách pháp lý của các bên tham gia hợp tác kinh doanh;",
    "- Bản sao Giấy chứng nhận đăng ký đầu tư hoặc Quyết định chấp thuận chủ trương đầu tư, Quyết định chấp thuận nhà đầu "
    "tư (nếu có) của nhà đầu tư sử dụng quyền sử dụng đất thuộc dự án để hợp tác kinh doanh;",
    "- Thông tin / bản sao Giấy chứng nhận quyền sử dụng đất;",
    "- Tài liệu năng lực tài chính của bên tham gia hợp tác kinh doanh;",
]
_TH8 = [
    "- Văn bản đề nghị điều chỉnh dự án đầu tư;",
    "- Bản sao tài liệu về tư cách pháp lý của nhà đầu tư;",
    "- Bản sao bản án, quyết định có hiệu lực pháp luật của tòa án, trọng tài;",
    "- Bản sao Giấy chứng nhận đăng ký đầu tư; Quyết định chấp thuận chủ trương đầu tư; Quyết định chấp thuận nhà đầu tư "
    "(nếu có);",
    "- Văn bản đề nghị",
]
_TH9 = [
    "- Văn bản đề nghị của nhà đầu tư (Mẫu I.1.7, I.1.6);",
    "- Bản sao quyết định giao đất, cho thuê đất, cho phép chuyển mục đích sử dụng đất hoặc văn bản bàn giao đất của cơ "
    "quan nhà nước có thẩm quyền;",
    "- Cập nhật thông tin địa điểm do sắp xếp đơn vị hành chính: Văn bản đề nghị của nhà đầu tư, bao gồm thuyết minh;",
]


def _components(rows: list[str]) -> list[dict]:
    return [{"index": index, "componentName": name} for index, name in enumerate(rows, start=1)]


def _fe_matches(row_text: str, name: str) -> bool:
    row, want = fold(row_text), fold(name)
    return row == want or want in row or row in want


def _files(names: list[str]) -> list[dict]:
    return [{"name": name, "type": "application/pdf"} for name in names]


def _plan(names: list[str], types: dict, rows: list[str] | None = _TH1):
    return planner.build_plan_items(_files(names), None, types, _components(rows) if rows else None)


def _rows(attachments: list[dict]) -> list[tuple[int, int]]:
    return [(item["componentIndex"], item["fileIndex"]) for item in attachments]


# --------------------------------------------------------------------------------------
# ĐÍNH KÈM — KHÔNG TÁCH
# --------------------------------------------------------------------------------------
_TH1_FILES = [
    "01_GiaiTrinh_DieuChinhDuAn_K1D31_NhamDacDat.pdf",
    "03a_VanBanDeNghi_DieuChinhDuAn_MauI.1.8_NhamDacDat.pdf",
    "03b_VBXacNhanGDBD_2187-2026_NHNhatLe.pdf",
    "03c_BanSao_QD2156_va_CanCuoc_NhamDacDat.pdf",
    "04_BaoCaoTinhHinhThucHienDA_DenThoiDiemDieuChinh_NhamDacDat.pdf",
    "TH1_TP0_Bia_DanhMuc.pdf",
]
_TH1_TYPES = {0: ["giai_trinh"], 1: ["van_ban_de_nghi"], 2: ["giao_dich_bao_dam"],
              3: ["quyet_dinh_chu_truong", "identity"], 4: ["bao_cao_tinh_hinh"], 5: ["danh_muc"]}


def test_th1_sample_follows_attachment_mapping():
    """Ảnh ánh xạ TH1: tích dòng 1, 3, 4 (đều Bản chính) — 5 tệp; dòng 3 đính chung 03a → 03b → 03c (03c gộp hai giấy giữ
    tên gốc, không tách); dòng 2, 5 không có tệp → FE bỏ tick. Bìa tải kèm → cuối dòng 3, có cảnh báo."""
    attachments, warnings, _ = _plan(_TH1_FILES, _TH1_TYPES)
    assert [(item["componentIndex"], item["fileIndex"], item["loaiBan"]) for item in attachments] == [
        (1, 0, "Bản chính"),
        (3, 1, "Bản chính"), (3, 2, "Bản chính"), (3, 3, "Bản chính"), (3, 5, "Bản chính"),
        (4, 4, "Bản chính"),
    ]
    assert all(item["target"] == "attp-row" and item["untickUnplannedRows"] is True for item in attachments)
    assert [item["documentName"] for item in attachments if item["componentIndex"] == 3] == [
        "Văn bản đề nghị điều chỉnh dự án đầu tư", "Văn bản xác nhận giao dịch bảo đảm",
        "03c_BanSao_QD2156_va_CanCuoc_NhamDacDat.pdf", "Danh mục hồ sơ"]
    assert all(item["componentName"] == _TH1[item["componentIndex"] - 1] for item in attachments)
    assert warnings == ["'TH1_TP0_Bia_DanhMuc.pdf' là bìa / danh mục hồ sơ — đính chung dòng 3 (Văn bản đề nghị); cán bộ "
                        "bỏ nếu không cần."]


def test_plan_reads_live_portal_rows(monkeypatch):
    async def fake_ocr(files):
        return [{"name": item["name"], "text": "ocr"} for item in files]

    async def fake_classify(documents, titles=None):
        return {item["index"]: _TH1_TYPES[item["index"]] for item in documents}

    monkeypatch.setattr(planner, "_ocr_for_classify", fake_ocr)
    monkeypatch.setattr(planner, "_classify_with_llm", fake_classify)
    files = [SimpleNamespace(name=name, type="application/pdf", dataUrl="data:application/pdf;base64,") for name in
             _TH1_FILES[:5]]
    result = asyncio.run(attach.plan(files, {"attachmentContext": {"components": _components(_TH1)}}))
    assert _rows(result["attachments"]) == [(1, 0), (3, 1), (3, 2), (3, 3), (4, 4)]
    assert result["extracted"]["portalRows"] == 5
    assert result["errors"] == []


def test_default_table_is_th1_when_extension_sends_no_rows():
    attachments, warnings, _ = _plan(_TH1_FILES, _TH1_TYPES, rows=None)
    assert _rows(attachments) == [(1, 0), (3, 1), (3, 2), (3, 3), (3, 5), (4, 4)]
    assert any("Không đọc được bảng thành phần hồ sơ" in text for text in warnings)
    for item in attachments:
        assert [index for index, row in enumerate(_TH1, start=1) if _fe_matches(row, item["componentName"])] == [
            item["componentIndex"]]


def test_organization_decision_and_bcc_rows_when_present():
    attachments, _, _ = _plan(["de-nghi.pdf", "qd-hdqt.pdf", "bcc.pdf"],
                              {0: ["van_ban_de_nghi"], 1: ["quyet_dinh_nha_dau_tu"], 2: ["hop_dong_bcc"]})
    assert [(item["componentIndex"], item["fileIndex"], item["loaiBan"]) for item in attachments] == [
        (2, 1, "Bản sao"), (3, 0, "Bản chính"), (5, 2, "Bản sao")]


def test_row_roles_of_every_case_table():
    roles = {
        "TH1": ["giai_trinh", "quyet_dinh_ndt", "de_nghi", "bao_cao", "bcc"],
        "TH2": ["de_nghi", "bao_cao", "chuyen_nhuong", "tu_cach", "chu_truong", "bcc", "nang_luc"],
        "TH3": ["de_nghi", "chuyen_nhuong", "de_nghi", "giao_dich_bao_dam", "khac", "tu_cach", "chu_truong", "nang_luc",
                "xac_nhan_tsbd"],
        "TH4": ["de_nghi", "bao_cao", "de_nghi", "tu_cach", "tu_cach_tckt", "giai_trinh"],
        "TH5": ["de_nghi", "tu_cach_tckt", "quyet_dinh_ndt", "giai_trinh", "chu_truong"],
        "TH6": ["de_nghi", "bao_cao", "gop_von", "tu_cach", "chu_truong", "de_nghi"],
        "TH7": ["de_nghi", "bao_cao", "bcc", "tu_cach", "chu_truong", "gcn_qsdd", "nang_luc"],
        "TH8": ["de_nghi", "tu_cach", "ban_an", "chu_truong", "de_nghi"],
        "TH9": ["de_nghi", "giao_dat", "dia_diem"],
    }
    tables = {"TH1": _TH1, "TH2": _TH2, "TH3": _TH3, "TH4": _TH4, "TH5": _TH5, "TH6": _TH6, "TH7": _TH7, "TH8": _TH8,
              "TH9": _TH9}
    for case, rows in tables.items():
        assert [planner.row_role(row) for row in planner.portal_rows(_components(rows))] == roles[case], case


def test_th2_transfer_each_document_to_its_row():
    names = ["TP1_VBDN_I18a.pdf", "TP2_BaoCao.pdf", "TP3_HDNT.pdf", "TP4_CCCD_GCNDKDN.pdf", "TP5_QD2156.pdf",
             "TP7_BCTC.pdf"]
    types = {0: ["van_ban_de_nghi"], 1: ["bao_cao_tinh_hinh"], 2: ["hop_dong_chuyen_nhuong"],
             3: ["identity", "tu_cach_phap_ly"], 4: ["quyet_dinh_chu_truong"], 5: ["nang_luc_tai_chinh"]}
    attachments, warnings, _ = _plan(names, types, _TH2)
    assert _rows(attachments) == [(1, 0), (2, 1), (3, 2), (4, 3), (5, 4), (7, 5)]
    assert {item["componentIndex"]: item["loaiBan"] for item in attachments} == {
        1: "Bản chính", 2: "Bản chính", 3: "Bản sao", 4: "Bản sao", 5: "Bản sao", 7: "Bản sao"}
    assert warnings == []


def test_th3_two_proposal_rows_share_original_and_copy():
    """TH3: hai dòng "Văn bản đề nghị" (cổng gắn trùng mẫu) — bản chính vào dòng 1, bản sao vào dòng 3 (giữ loại bản mặc
    định của cổng); thông báo xử lý tài sản bảo đảm (giấy lạ) → "Tài liệu khác"."""
    names = ["TP1_VBDN_I18b.pdf", "TP2_HDCN.pdf", "TP3_BanSao_VBDN.pdf", "TP4_HDTC.pdf", "TP5_ThongBao.pdf",
             "TP6_TuCach.pdf", "TP7_QD.pdf", "TP8_BCTC.pdf", "TP9_XacNhan.pdf"]
    types = {0: ["van_ban_de_nghi"], 1: ["hop_dong_chuyen_nhuong"], 2: ["van_ban_de_nghi"], 3: ["giao_dich_bao_dam"],
             4: ["other"], 5: ["identity", "tu_cach_phap_ly"], 6: ["quyet_dinh_chu_truong"], 7: ["nang_luc_tai_chinh"],
             8: ["xac_nhan_tai_san_bao_dam"]}
    attachments, warnings, _ = planner.build_plan_items(_files(names), None, types, _components(_TH3),
                                                        titles={4: "Thông báo xử lý tài sản bảo đảm"})
    assert _rows(attachments) == [(1, 0), (2, 1), (3, 2), (4, 3), (5, 4), (6, 5), (7, 6), (8, 7), (9, 8)]
    assert warnings == []  # giấy lạ vào đúng dòng "Tài liệu khác" thì không nhắc
    row3 = next(item for item in attachments if item["componentIndex"] == 3)
    assert "loaiBan" not in row3
    assert next(item for item in attachments if item["componentIndex"] == 5)["documentName"] == (
        "Thông báo xử lý tài sản bảo đảm")


def test_single_proposal_fills_every_proposal_row():
    """TH8: dòng 5 "Văn bản đề nghị" trùng dòng 1 — một bản Văn bản đề nghị đính cả hai dòng."""
    names = ["TP1_VBDN_I18h.pdf", "TP2_CCCD.pdf", "TP3_BanAn.pdf", "TP4_QD.pdf"]
    types = {0: ["van_ban_de_nghi"], 1: ["identity"], 2: ["ban_an"], 3: ["quyet_dinh_chu_truong"]}
    attachments, _, _ = _plan(names, types, _TH8)
    assert _rows(attachments) == [(1, 0), (2, 1), (3, 2), (4, 3), (5, 0)]


def test_th4_and_th5_legal_documents_split_between_investor_and_new_company():
    attachments, _, _ = _plan(["vbdn.pdf", "bc.pdf", "bansao.pdf", "cccd.pdf", "gcndkdn.pdf", "giaitrinh.pdf",
                               "qd2156.pdf"],
                              {0: ["van_ban_de_nghi"], 1: ["bao_cao_tinh_hinh"], 2: ["van_ban_de_nghi"], 3: ["identity"],
                               4: ["tu_cach_phap_ly"], 5: ["giai_trinh"], 6: ["quyet_dinh_chu_truong"]}, _TH4)
    # TH4 không có dòng Quyết định chủ trương → bản sao QĐ 2156 đính chung dòng Văn bản đề nghị đầu tiên.
    assert _rows(attachments) == [(1, 0), (1, 6), (2, 1), (3, 2), (4, 3), (5, 4), (6, 5)]
    attachments, _, _ = _plan(["vbdn.pdf", "gcndkdn.pdf", "qd-csh.pdf", "gt.pdf", "qd2156.pdf", "cccd.pdf"],
                              {0: ["van_ban_de_nghi"], 1: ["tu_cach_phap_ly"], 2: ["quyet_dinh_nha_dau_tu"],
                               3: ["giai_trinh"], 4: ["quyet_dinh_chu_truong"], 5: ["identity"]}, _TH5)
    # TH5 không có dòng tư cách pháp lý của nhà đầu tư → căn cước vào dòng tổ chức kinh tế sau tổ chức lại.
    assert _rows(attachments) == [(1, 0), (2, 1), (2, 5), (3, 2), (4, 3), (5, 4)]


def test_th6_th7_th9_rows():
    attachments, _, _ = _plan(["vbdn.pdf", "bc.pdf", "thoa-thuan.pdf", "tu-cach.pdf", "qd.pdf", "ban-sao-vbdn.pdf"],
                              {0: ["van_ban_de_nghi"], 1: ["bao_cao_tinh_hinh"], 2: ["thoa_thuan_gop_von"],
                               3: ["identity", "tu_cach_phap_ly"], 4: ["quyet_dinh_chu_truong"], 5: ["van_ban_de_nghi"]},
                              _TH6)
    assert _rows(attachments) == [(1, 0), (2, 1), (3, 2), (4, 3), (5, 4), (6, 5)]
    attachments, _, _ = _plan(["vbdn.pdf", "bc.pdf", "bcc.pdf", "tu-cach.pdf", "qd.pdf", "gcn.pdf", "bctc.pdf"],
                              {0: ["van_ban_de_nghi"], 1: ["bao_cao_tinh_hinh"], 2: ["hop_dong_bcc"],
                               3: ["identity", "tu_cach_phap_ly"], 4: ["quyet_dinh_chu_truong"], 5: ["gcn_qsdd"],
                               6: ["nang_luc_tai_chinh"]}, _TH7)
    assert _rows(attachments) == [(1, 0), (2, 1), (3, 2), (4, 3), (5, 4), (6, 5), (7, 6)]
    attachments, _, _ = _plan(["i16.pdf", "qd-thue-dat.pdf", "i17.pdf", "qd2156.pdf"],
                              {0: ["van_ban_de_nghi"], 1: ["quyet_dinh_giao_dat"], 2: ["van_ban_cap_nhat_dia_diem"],
                               3: ["quyet_dinh_chu_truong"]}, _TH9)
    assert _rows(attachments) == [(1, 0), (1, 3), (2, 1), (3, 2)]


def test_whole_bundle_goes_to_every_row_of_its_documents():
    types = {0: ["danh_muc", "van_ban_de_nghi", "giai_trinh", "giao_dich_bao_dam", "quyet_dinh_chu_truong", "identity"]}
    attachments, warnings, _ = _plan(["HoSo_TronBo.pdf"], types)
    assert [(item["componentIndex"], item["documentName"]) for item in attachments] == [
        (1, "HoSo_TronBo.pdf"), (3, "HoSo_TronBo.pdf")]
    assert len(warnings) == 1 and "dòng 1, dòng 3" in warnings[0]


def test_unknown_goes_to_proposal_row_and_missing_proposal_warns():
    attachments, warnings, _ = _plan(["la.pdf"], {0: ["other"]})
    assert [(item["componentIndex"], item["documentName"], item["loaiBan"]) for item in attachments] == [
        (3, "la", "Bản chính")]
    assert "la.pdf" in warnings[0]
    assert any("Văn bản đề nghị" in text for text in warnings)
    assert planner.doc_types(["GCN", "cccd", "bia", "hop_dong_the_chap"]) == [
        "gcn_qsdd", "identity", "danh_muc", "giao_dich_bao_dam"]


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


def test_split_bundle_each_document_to_its_row_without_missing_pages(monkeypatch):
    """Tệp trọn bộ TH1 15 trang: bìa – danh mục tr.1–2 (cuối dòng 3, không sang "Giấy tờ khác"), Văn bản đề nghị tr.3–6,
    xác nhận giao dịch bảo đảm tr.7, giải trình tr.8–9, bản sao QĐ 2156 tr.10–12, căn cước tr.13, báo cáo tr.14–15."""
    from app.services import ocr

    text = "\n".join(f"───── Trang {n}/15 ─────\nnội dung trang {n}" for n in range(1, 16))

    async def fake_ocr(files):
        return [{"name": item["name"], "type": item["type"], "text": text} for item in files]

    async def fake_segment(pages_by_file):
        return {0: [(0, "Danh mục hồ sơ"), (2, "Văn bản đề nghị"), (6, "Xác nhận giao dịch bảo đảm"),
                    (7, "Giải trình"), (9, "Quyết định 2156"), (12, "Căn cước"), (13, "Báo cáo tình hình")]}

    async def fake_classify_ocr(files):
        return [{"name": item["name"], "text": "ocr"} for item in files]

    async def fake_classify(documents, titles=None):
        types = {0: ["danh_muc"], 1: ["van_ban_de_nghi"], 2: ["giao_dich_bao_dam"], 3: ["giai_trinh"],
                 4: ["quyet_dinh_chu_truong"], 5: ["identity"], 6: ["bao_cao_tinh_hinh"]}
        return {item["index"]: types[item["index"]] for item in documents}

    monkeypatch.setattr(ocr, "ocr_per_file", fake_ocr)
    monkeypatch.setattr(khanh_hoa_tach_giay_to, "_segment", fake_segment)
    monkeypatch.setattr(planner, "_ocr_for_classify", fake_classify_ocr)
    monkeypatch.setattr(planner, "_classify_with_llm", fake_classify)
    files = [SimpleNamespace(name="HoSo_DieuChinhDuAn_TruongHop1_TronBo.pdf", type="application/pdf",
                             dataUrl=_pdf_data_url(15), role="ho_so")]

    result = asyncio.run(attach.plan(files, {"splitDocuments": True,
                                             "attachmentContext": {"components": _components(_TH1)}}))

    def pages(first: int, last: int) -> list[dict]:
        return [{"fileIndex": 0, "pageIndexes": list(range(first, last + 1))}]

    assert [(item["componentIndex"], item["sourceSegments"]) for item in result["attachments"]] == [
        (1, pages(7, 8)),
        (3, pages(2, 5)), (3, pages(6, 6)), (3, pages(9, 11)), (3, pages(12, 12)), (3, pages(0, 1)),
        (4, pages(13, 14)),
    ]
    used = sorted(p for item in result["attachments"] for seg in item["sourceSegments"] for p in seg["pageIndexes"])
    assert used == list(range(15))
    assert not any(item.get("target") == "new" for item in result["attachments"])
    assert not any("Giấy tờ khác" in text for text in result["errors"])


def test_split_failure_falls_back_to_whole_file(monkeypatch):
    from app.services import ocr

    async def fake_ocr(files):
        return [{"name": item["name"], "type": item["type"], "text": "ocr"} for item in files]

    async def broken_segment(pages_by_file):
        raise ValueError("JSON hỏng")

    async def fake_classify(documents, titles=None):
        return {0: ["van_ban_de_nghi", "giai_trinh"]}

    monkeypatch.setattr(ocr, "ocr_per_file", fake_ocr)
    monkeypatch.setattr(khanh_hoa_tach_giay_to, "_segment", broken_segment)
    monkeypatch.setattr(planner, "_ocr_for_classify", fake_ocr)
    monkeypatch.setattr(planner, "_classify_with_llm", fake_classify)
    files = [SimpleNamespace(name="ho-so.pdf", type="application/pdf", dataUrl=_pdf_data_url(2), role="ho_so")]

    result = asyncio.run(attach.plan(files, {"splitDocuments": True}))

    assert [(item["componentIndex"], "sourceSegments" in item) for item in result["attachments"]] == [
        (1, False), (3, False)]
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
    DuAn_Ten="Trung tâm kho bãi và phân phối vật liệu xây dựng Đạt Phát",
    DuAn_MaSo="3715429806",
    DuAn_VanBanChapThuan="Quyết định chấp thuận chủ trương đầu tư đồng thời chấp thuận nhà đầu tư số 2156/QĐ-UBND ngày "
    "18/09/2024 của Ủy ban nhân dân tỉnh Quảng Bình (nay là Ủy ban nhân dân tỉnh Quảng Trị)",
    DuAn_NoiDungDieuChinh="Tăng tổng vốn đầu tư từ 25.000.000.000 đồng lên 31.500.000.000 đồng; nâng công suất xưởng sản "
    "xuất cấu kiện bê tông đúc sẵn từ 3.000 m³/năm lên 6.000 m³/năm.",
)
# Cột "Dữ liệu mẫu" dòng 27 (Nội dung giải quyết).
_TRICH_YEU = (
    "Đề nghị điều chỉnh Dự án Trung tâm kho bãi và phân phối vật liệu xây dựng Đạt Phát (mã số dự án 3715429806) theo "
    "Quyết định chấp thuận chủ trương đầu tư đồng thời chấp thuận nhà đầu tư số 2156/QĐ-UBND ngày 18/09/2024: tăng tổng vốn "
    "đầu tư từ 25.000.000.000 đồng lên 31.500.000.000 đồng; nâng công suất xưởng sản xuất cấu kiện bê tông đúc sẵn từ 3.000 "
    "m³/năm lên 6.000 m³/năm. Nhà đầu tư: Nhâm Đắc Đạt."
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
        assert values[key("fullname")] == "Nhâm Đắc Đạt"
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

    # Tổ chức kinh tế sau tổ chức lại là chủ hồ sơ; "Mã số dự án:" và "Dự án" đầu tên được bỏ; GCN đăng ký đầu tư.
    assert trich_yeu(ChuHoSo_HoTen="CÔNG TY TNHH MỘT THÀNH VIÊN ĐẠT PHÁT QUẢNG TRỊ", DuAn_Ten="Dự án Nhà máy gỗ.",
                     DuAn_MaSo="Mã số dự án: 3715429806", DuAn_VanBanChapThuan="theo Giấy chứng nhận đăng ký đầu tư số "
                     "1234567890 ngày 02/01/2025 của Ban quản lý Khu kinh tế tỉnh Quảng Trị",
                     DuAn_NoiDungDieuChinh="Chuyển giao dự án cho Công ty TNHH Một thành viên Đạt Phát Quảng Trị") == (
        "Đề nghị điều chỉnh Dự án Nhà máy gỗ (mã số dự án 3715429806) theo Giấy chứng nhận đăng ký đầu tư số 1234567890 "
        "ngày 02/01/2025: chuyển giao dự án cho Công ty TNHH Một thành viên Đạt Phát Quảng Trị. Nhà đầu tư: CÔNG TY TNHH "
        "MỘT THÀNH VIÊN ĐẠT PHÁT QUẢNG TRỊ.")
    # Thiếu hết → tên thủ tục.
    assert trich_yeu() == "Đề nghị điều chỉnh dự án đầu tư."


def test_organization_owner_keeps_name_and_tax_code():
    fields, _ = mapper.enrich(_facts(ChuHoSo_HoTen="CÔNG TY CỔ PHẦN VẬT TƯ XÂY DỰNG BẢO NINH XANH",
                                     ChuHoSo_SoDinhDanh="3101876543", ChuHoSo_DienThoai="0232 3 856 279"))
    values = _values(fields)
    assert values["data[fullname]"] == values["data[ownerFullname]"] == "CÔNG TY CỔ PHẦN VẬT TƯ XÂY DỰNG BẢO NINH XANH"
    assert values["data[identityNumber]"] == "3101876543"
    assert values["data[phoneNumber]"] == "02323856279"


def test_authorized_submitter_in_part_one_investor_in_part_two():
    fields, warnings = mapper.enrich(_facts(**_FACTS, NguoiNop_HoTen="Trần Văn Bình", NguoiNop_SoDinhDanh="044090001234"))
    values = _values(fields)
    assert values["data[fullname]"] == "Trần Văn Bình" and values["data[ownerFullname]"] == "Nhâm Đắc Đạt"
    assert values["data[isOwnerDossier]"] is False and values["data[isCheckPostOfficerQBH]"] is True
    assert "data[phoneNumber]" not in values
    assert any("Điện thoại liên hệ" in text for text in warnings)


def test_missing_sources_clear_prefilled_account_fields():
    fields, warnings = mapper.enrich(_facts(DuAn_Ten="Nhà máy gạch"))
    assert warnings and "nhà đầu tư" in warnings[0]
    marked = {item["name"] for item in fields if item.get("markEmpty")}
    assert {"data[identityNumber]", "data[fullname]", "data[phoneNumber]"} <= marked
    fields, _ = mapper.enrich(_facts(ChuHoSo_HoTen="A", ChuHoSo_SoDinhDanh="034203010212"),
                              {"formContext": {"applicantIdentityNumber": "034203010212"}})
    assert not any(item.get("clear") and item["name"] == "data[fullname]" for item in fields)


def test_schema_fields():
    assert {"DuAn_Ten", "DuAn_MaSo", "DuAn_VanBanChapThuan", "DuAn_NoiDungDieuChinh", "ChuHoSo_Email",
            "NguoiNop_HoTen"} <= ALLOWED
    assert COMPACT_COMP_BY_NAME["ChuHoSo_NoiCuTru"] == "x-select-area"
    assert COMPACT_COMP_BY_NAME["ChuHoSo_NgayCap"] == "x-date"
    # Tập field-key của sheet "Mapping" (trừ ô giữ mặc định: dân tộc, số bộ hồ sơ, checkCitizen).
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


def test_detect_by_province_domain_and_agency():
    url = "https://dichvucong.quangtri.gov.vn/vi/padsvc/apply-online/abc"
    title = get_procedure(_KEY)["label"].removeprefix("Quảng Trị - ")
    assert _detect(url, title) == _KEY
    assert _detect(url, "1.009759 - THỦ TỤC ĐIỀU CHỈNH DỰ ÁN ĐẦU TƯ THUỘC THẨM QUYỀN CHẤP THUẬN CHỦ TRƯƠNG ĐẦU TƯ CỦA BAN "
                        "QUẢN LÝ") == _KEY
    # Cùng tên trên cổng Lào Cai; bản UBND cấp tỉnh (1.009646) và chấp thuận chủ trương (1.009645, 1.009748) không khớp.
    assert _detect("https://dichvucong.laocai.gov.vn/vi/padsvc/apply-online/abc", title) != _KEY
    for other in ("Thủ tục điều chỉnh dự án đầu tư thuộc thẩm quyền chấp thuận chủ trương đầu tư của UBND cấp tỉnh",
                  "Thủ tục chấp thuận điều chỉnh chủ trương đầu tư thuộc thẩm quyền của Chủ tịch Uỷ ban nhân dân cấp tỉnh",
                  "Thủ tục chấp thuận chủ trương đầu tư thuộc thẩm quyền của Ban quản lý khu công nghiệp, khu chế xuất, khu "
                  "công nghệ cao, khu kinh tế"):
        assert _detect(url, other) != _KEY, other


def test_registry_and_ke_khai_link_tick_so_then_ban_quan_ly_card():
    procedure = get_procedure(_KEY)
    assert procedure["supportsSplitDocuments"] is True and procedure["hasAttachmentStep"] is True
    assert procedure_province_slugs(procedure) == ["quangtri"]
    assert get_pipeline(_KEY).__module__.startswith(_MODULE + ".process")
    assert get_attach_pipeline(_KEY).__module__.startswith(_MODULE + ".attach")
    links = [link for link in KE_KHAI_LINKS if link["key"] == _KEY]
    assert len(links) == 1 and links[0]["code"] == "1.009759" and links[0]["label"] == procedure["label"]
    assert links[0]["url"] == "https://dichvucong.gov.vn/thu-tuc-hanh-chinh/019d2bfc-9b56-7242-84c0-ad39936561d8"
    assert links[0]["provinceOnlyAgency"] is True and links[0]["selectSo"] is True
    # Chỉ tích "Sở", KHÔNG chọn gì ở ô "Chọn Sở" (người dùng chốt 07/12), rồi bấm thẻ của Ban quản lý khu kinh tế.
    assert "soAgencyByProvince" not in links[0]
    assert links[0]["submitCardIncludes"] == "Ban quản lý khu kinh tế"
    # Hai thủ tục đầu tư khác cùng đợt: chỉ có link, cùng tích Sở rồi bấm thẻ Ban quản lý khu kinh tế.
    for key, code in (("chap-thuan-dieu-chinh-chu-truong-dau-tu-ubnd-tinh-quang-tri", "1.009646"),
                      ("chap-thuan-chu-truong-dau-tu-bql-quang-tri", "1.009748")):
        link = next(link for link in KE_KHAI_LINKS if link["key"] == key)
        assert link["code"] == code and link["selectSo"] is True and "soAgencyByProvince" not in link
        assert link["submitCardIncludes"] == "Ban quản lý khu kinh tế"


def test_dashboard_category_kinh_te():
    from app.dashboard.categories import BY_CODE

    assert BY_CODE["1.009759"] == BY_CODE["1.009646"] == BY_CODE["1.009748"] == "tai-chinh"


def test_tro_ly_chi_tai_khoan_quang_tri_chon_ban_quan_ly_dung_pipeline_loi():
    from app.channels.handfree import procedure_registry as handfree
    from app.channels.handfree.chat.field_review import registry as field_review_registry
    from app.channels.handfree.chat.procedure_picker.prompt import PROCEDURE_HINTS
    from app.channels.handfree.chat.script_mong import PROCEDURE_HMONG

    procedure = handfree.get_procedure(_KEY)
    core = get_procedure(_KEY)
    link = next(link for link in KE_KHAI_LINKS if link["key"] == _KEY)
    assert "Quảng Trị - " + procedure["label"] == core["label"] and procedure["detect"] == core["detect"]
    assert procedure["keKhaiUrl"] == link["url"] and handfree.procedure_code(procedure) == "1.009759"
    assert procedure["agencyProvinceOnly"] is True and procedure["agencySoFirst"] is True
    assert "agencySoByProvince" not in procedure  # không chọn gì ở ô "Chọn Sở"
    assert procedure["agencyCardIncludes"] == link["submitCardIncludes"]
    assert procedure["agencyProvince"] == "Quảng Trị"
    assert procedure["bxdFlow"]["capability"] == "supportsBxdFlowQuangTri"
    assert procedure["supportsSplitDocuments"] is True
    assert field_review_registry.get(_KEY)["required"] == ()
    assert handfree.is_allowed_in_province(procedure, "quangtri")
    assert not handfree.is_allowed_in_province(procedure, "khanhhoa")
    assert handfree.get_pipeline(_KEY) is get_pipeline(_KEY)
    assert handfree.get_attach_pipeline(_KEY) is get_attach_pipeline(_KEY)
    assert PROCEDURE_HMONG[_KEY] and PROCEDURE_HINTS[_KEY]
    assert "agencySoToggle" not in procedure
    assert _KEY not in handfree._TEN_DAY_DU_THEO_TINH["quangtri"]
