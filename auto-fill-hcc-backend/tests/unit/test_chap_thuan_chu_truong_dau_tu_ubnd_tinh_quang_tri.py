"""1.009645 Quảng Trị - Chấp thuận chủ trương đầu tư thuộc thẩm quyền của Chủ tịch UBND cấp tỉnh — nộp Sở Tài chính.

Hồ sơ mẫu Nhâm Đắc Đạt (file Mapping_ChapThuanChuTruongDauTu_NDTDeXuat_NhamDacDat_DVC_QuangTri_STC + ảnh ánh xạ đính kèm
Trường hợp 1): TP4 Đề xuất + TP7 giải trình công nghệ → dòng 1; TP3 năng lực tài chính → dòng 2 (Bản sao); TP5 Giấy chứng
nhận + TP6 văn bản 6852/UBND-KT → dòng 3 (Bản sao); TP1 Văn bản đề nghị + TP2 CCCD → dòng 8; bỏ chọn dòng 4–7.
"""

import asyncio
import base64
from types import SimpleNamespace

import fitz

from app.pipelines._shared import fold
from app.pipelines._shared import khanh_hoa_tach_giay_to
from app.pipelines.chap_thuan_chu_truong_dau_tu_ubnd_tinh_quang_tri import attach
from app.pipelines.chap_thuan_chu_truong_dau_tu_ubnd_tinh_quang_tri.attach import planner as dispatcher
from app.pipelines.chap_thuan_chu_truong_dau_tu_ubnd_tinh_quang_tri.attach.dinh_kem_khong_tach import planner
from app.pipelines.chap_thuan_chu_truong_dau_tu_ubnd_tinh_quang_tri.attach.dinh_kem_khong_tach.prompt import (
    SYSTEM_PROMPT as ATTACH_PROMPT,
)
from app.pipelines.chap_thuan_chu_truong_dau_tu_ubnd_tinh_quang_tri.process import mapper
from app.pipelines.chap_thuan_chu_truong_dau_tu_ubnd_tinh_quang_tri.process.schema import (
    ALLOWED,
    COMPACT_COMP_BY_NAME,
    UI_COMP_BY_NAME,
)
from app.procedures.ke_khai_links import KE_KHAI_LINKS, procedure_province_slugs
from app.procedures.registry import PROCEDURES, get_attach_pipeline, get_pipeline, get_procedure

_KEY = "chap-thuan-chu-truong-dau-tu-ubnd-tinh-quang-tri"
_MODULE = "app.pipelines.chap_thuan_chu_truong_dau_tu_ubnd_tinh_quang_tri"
_KEY_LAO_CAI = "chap-thuan-chu-truong-dau-tu-ubnd-tinh-lao-cai"  # cùng mã 1.009645, cổng iGate Lào Cai

# Cột "Tên giấy tờ" của 8 dòng thành phần hồ sơ trên cổng (sheet "Ánh xạ thành phần").
_ROWS = [
    "+ Đề xuất dự án đầu tư gồm các nội dung chủ yếu sau: nhà đầu tư hoặc hình thức lựa chọn nhà đầu tư, mục tiêu đầu tư, "
    "quy mô đầu tư, vốn đầu tư và phương án huy động vốn, địa điểm, thời hạn, tiến độ thực hiện, thông tin về hiện trạng "
    "sử dụng đất tại địa điểm thực hiện dự án và đề xuất nhu cầu sử dụng đất (nếu có), nhu cầu về lao động, đề xuất hưởng "
    "ưu đãi đầu tư, tác động, hiệu quả kinh tế - xã hội của dự án, đánh giá sơ bộ tác động môi trường (nếu có) theo quy "
    "định của pháp luật về bảo vệ môi trường; cơ chế, chính sách đặc biệt (nếu có). (Hình thức nộp: Bản điện tử có ký số "
    "hoặc bản sao chứng thực điện tử. Trường hợp nộp bản chụp (bản scan) thì người nộp mang bản chính hoặc bản sao có chứng "
    "thực đến nộp khi đến nhận kết quả hoặc gửi DVBC)",
    "- Bản sao một trong các tài liệu sau của nhà đầu tư nhận chuyển nhượng dự án đầu tư: báo cáo tài chính 02 năm gần nhất "
    "hoặc báo cáo kiểm toán vốn chủ sở hữu của nhà đầu tư, cam kết hỗ trợ tài chính của công ty mẹ, cam kết hỗ trợ tài chính "
    "của tổ chức tài chính, bảo lãnh về năng lực tài chính của nhà đầu tư, tài liệu thuyết minh năng lực tài chính của nhà "
    "đầu tư.",
    "- Bản sao Giấy chứng nhận quyền sử dụng đất, văn bản/tài liệu về dự án đầu tư.",
    "- Báo cáo tình hình thực hiện dự án đầu tư đến thời điểm chuyển nhượng dự án đầu tư.",
    "- Hợp đồng hoặc hợp đồng nguyên tắc về việc chuyển nhượng một phần hoặc toàn bộ dự án đầu tư (Hình thức nộp: Bản điện "
    "tử có ký số hoặc bản sao chứng thực điện tử. Trường hợp nộp bản chụp scan thì người nộp mang bản chính hoặc bản sao có "
    "chứng thực đến nộp khi đến nhận kết quả hoặc gửi qua dịch vụ bưu chính);",
    "- Hợp đồng BCC (đối với dự án đầu tư theo hình thức Hợp đồng BCC) (Hình thức nộp: Bản điện tử có ký số hoặc bản sao "
    "chứng thực điện tử. Trường hợp nộp bản chụp scan thì người nộp mang bản chính hoặc bản sao có chứng thực đến nộp khi "
    "đến nhận kết quả hoặc gửi qua dịch vụ bưu chính);",
    "+ Tờ trình chấp thuận chủ trương đầu tư;",
    "+ Văn bản đề nghị thực hiện dự án đầu tư, gồm cả cam kết chịu mọi chi phí, rủi ro nếu dự án không được chấp thuận;",
]


def _fe_matches(row_text: str, name: str) -> bool:
    row, want = fold(row_text), fold(name)
    return row == want or want in row or row in want


def _files(names: list[str]) -> list[dict]:
    return [{"name": name, "type": "application/pdf"} for name in names]


# --------------------------------------------------------------------------------------
# ĐÍNH KÈM — KHÔNG TÁCH
# --------------------------------------------------------------------------------------
_SAMPLE_FILES = [
    "TP1_VanBanDeNghi_MauI.1.1_NhamDacDat.pdf",
    "TP2_BanSao_CanCuoc_NhamDacDat.pdf",
    "TP3_NangLucTaiChinh_XacNhanSoDu_CamKetTinDung.pdf",
    "TP4_DeXuatDuAn_MauI.1.3_NhamDacDat.pdf",
    "TP5_ThongTin_BanSao_GCN_QSDD_Thua215_216_217.pdf",
    "TP6_BanSao_VanBan6852-UBND-KT_ChapThuanThoaThuanNhanQSDD.pdf",
    "TP7_GiaiTrinh_CongNghe_NhamDacDat.pdf",
]
_SAMPLE_TYPES = {0: ["van_ban_de_nghi"], 1: ["identity"], 2: ["nang_luc_tai_chinh"], 3: ["de_xuat"],
                 4: ["quyen_su_dung_dat"], 5: ["van_ban_du_an"], 6: ["giai_trinh_cong_nghe"]}


def test_sample_seven_files_follow_attachment_mapping():
    """Bảng tổng hợp đính kèm: 4 dòng tích (1, 2, 3, 8) → 7 tệp; giấy chính trước giấy đính chung trong cùng dòng; loại
    bản theo dòng (2, 3 Bản sao; 1, 8 Bản chính); dòng 4–7 không có tệp → FE bỏ tick (untickUnplannedRows)."""
    attachments, warnings, _ = planner.build_plan_items(_files(_SAMPLE_FILES), None, _SAMPLE_TYPES)
    assert [(item["componentIndex"], item["fileIndex"], item["loaiBan"]) for item in attachments] == [
        (1, 3, "Bản chính"), (1, 6, "Bản chính"),
        (2, 2, "Bản sao"),
        (3, 4, "Bản sao"), (3, 5, "Bản sao"),
        (8, 0, "Bản chính"), (8, 1, "Bản chính"),
    ]
    assert all(item["target"] == "attp-row" and item["untickUnplannedRows"] is True for item in attachments)
    assert {item["componentIndex"] for item in attachments}.isdisjoint({4, 5, 6, 7})
    assert [item["documentName"] for item in attachments if item["componentIndex"] == 8] == [
        "Văn bản đề nghị thực hiện dự án đầu tư", "Căn cước của nhà đầu tư"]
    assert warnings == []


def test_main_document_goes_first_even_when_uploaded_after():
    """CCCD tải lên trước Văn bản đề nghị: dòng 8 vẫn ① Văn bản đề nghị ② CCCD, loại bản dòng vẫn Bản chính."""
    attachments, _, _ = planner.build_plan_items(_files(["cccd.pdf", "de-nghi.pdf", "de-xuat.pdf"]), None,
                                                 {0: ["identity"], 1: ["van_ban_de_nghi"], 2: ["de_xuat"]})
    row8 = [item for item in attachments if item["componentIndex"] == 8]
    assert [item["fileIndex"] for item in row8] == [1, 0]
    assert {item["loaiBan"] for item in row8} == {"Bản chính"}


def test_state_prepared_dossier_uses_to_trinh_row():
    """Trường hợp 2 (UBND phường lập): Tờ trình → dòng 7, Đề xuất Mẫu I.1.2 → dòng 1; không cảnh báo thiếu dòng 8."""
    attachments, warnings, _ = planner.build_plan_items(_files(["to-trinh.pdf", "de-xuat-i12.pdf", "gcn.pdf"]), None,
                                                        {0: ["to_trinh"], 1: ["de_xuat"], 2: ["quyen_su_dung_dat"]})
    assert [(item["fileIndex"], item["componentIndex"]) for item in attachments] == [(1, 1), (2, 3), (0, 7)]
    assert warnings == []


def test_whole_bundle_goes_to_every_row_and_cover_page_is_ignored():
    """Tệp trọn bộ (bìa – danh mục + các thành phần) khi tắt tách → nguyên tệp vào dòng 1, 2, 3, 8, giữ tên gốc; bìa không
    sinh dòng."""
    types = {0: ["danh_muc", "van_ban_de_nghi", "identity", "nang_luc_tai_chinh", "de_xuat", "quyen_su_dung_dat",
                 "van_ban_du_an", "giai_trinh_cong_nghe"]}
    attachments, warnings, _ = planner.build_plan_items(_files(["HoSo_TronBo.pdf"]), None, types)
    assert [(item["componentIndex"], item["documentName"]) for item in attachments] == [
        (1, "HoSo_TronBo.pdf"), (2, "HoSo_TronBo.pdf"), (3, "HoSo_TronBo.pdf"), (8, "HoSo_TronBo.pdf")]
    assert len(warnings) == 1 and "dòng 1, dòng 2, dòng 3, dòng 8" in warnings[0]


def test_cover_only_file_attached_with_de_nghi_row():
    """Không bỏ tệp theo loại: bìa / danh mục hồ sơ đính chung dòng 8 (Văn bản đề nghị) kèm cảnh báo."""
    attachments, warnings, _ = planner.build_plan_items(_files(["TP0_Bia.pdf", "de-nghi.pdf", "de-xuat.pdf"]), None,
                                                        {0: ["danh_muc"], 1: ["van_ban_de_nghi"], 2: ["de_xuat"]})
    assert [(item["fileIndex"], item["componentIndex"]) for item in attachments] == [(2, 1), (1, 8), (0, 8)]
    assert attachments[-1]["documentName"] == "Danh mục hồ sơ"
    assert warnings == ["'TP0_Bia.pdf' là bìa / danh mục hồ sơ — đính chung dòng 8 (Văn bản đề nghị); cán bộ bỏ nếu "
                        "không cần."]


def test_unknown_goes_to_project_row_and_missing_documents_warn():
    attachments, warnings, _ = planner.build_plan_items(_files(["la.pdf"]), None, {0: ["other"]})
    assert [(item["componentIndex"], item["documentName"], item["loaiBan"]) for item in attachments] == [
        (3, "la", "Bản sao")]
    assert "la.pdf" in warnings[0]
    assert any("dòng 1" in text and "Đề xuất dự án" in text for text in warnings)
    assert any("dòng 8" in text and "Văn bản đề nghị" in text for text in warnings)


def test_rare_rows_and_synonyms():
    attachments, _, _ = planner.build_plan_items(_files(["hd-bcc.pdf", "hd-cn.pdf", "bc.pdf"]), None,
                                                 {0: ["hop_dong_bcc"], 1: ["hop_dong_chuyen_nhuong"],
                                                  2: ["bao_cao_tinh_hinh"]})
    assert [(item["fileIndex"], item["componentIndex"]) for item in attachments] == [(2, 1), (1, 5), (0, 6)]
    assert planner.doc_types(["GCN", "cccd", "bia"]) == ["quyen_su_dung_dat", "identity", "danh_muc"]


def test_component_names_resolve_to_their_own_row_on_fe():
    for stt, name in planner._ROWS.items():
        assert [index for index, row in enumerate(_ROWS, start=1) if _fe_matches(row, name)] == [stt]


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
    """Tệp trọn bộ 29 trang như file mẫu TruongHop1: bìa tr.1–2 (không đính), Văn bản đề nghị tr.3–10, CCCD tr.11, số dư
    tr.12, cam kết tín dụng tr.13, Đề xuất tr.14–22, Giấy chứng nhận + bản kê tr.23–26, văn bản 6852 tr.27, giải trình
    công nghệ tr.28–29 → mỗi giấy đúng dòng; ngoài bìa đủ mọi trang, không trang nào thừa ra "Giấy tờ khác"."""
    from app.services import ocr

    text = "\n".join(f"───── Trang {n}/29 ─────\nnội dung trang {n}" for n in range(1, 30))

    async def fake_ocr(files):
        return [{"name": item["name"], "type": item["type"], "text": text} for item in files]

    async def fake_segment(pages_by_file):
        return {0: [(0, "Danh mục hồ sơ"), (2, "Văn bản đề nghị thực hiện dự án đầu tư"), (10, "Căn cước"),
                    (11, "Giấy xác nhận số dư"), (12, "Văn bản cam kết cấp tín dụng"), (13, "Đề xuất dự án đầu tư"),
                    (22, "Thông tin tài liệu quyền sử dụng đất"), (26, "Văn bản 6852/UBND-KT"),
                    (27, "Giải trình công nghệ")]}

    async def fake_classify_ocr(files):
        return [{"name": item["name"], "text": "ocr"} for item in files]

    async def fake_classify(documents, titles=None):
        types = {0: ["danh_muc"], 1: ["van_ban_de_nghi"], 2: ["identity"], 3: ["nang_luc_tai_chinh"],
                 4: ["nang_luc_tai_chinh"], 5: ["de_xuat"], 6: ["quyen_su_dung_dat"], 7: ["van_ban_du_an"],
                 8: ["giai_trinh_cong_nghe"]}
        return {item["index"]: types[item["index"]] for item in documents}

    monkeypatch.setattr(ocr, "ocr_per_file", fake_ocr)
    monkeypatch.setattr(khanh_hoa_tach_giay_to, "_segment", fake_segment)
    monkeypatch.setattr(planner, "_ocr_for_classify", fake_classify_ocr)
    monkeypatch.setattr(planner, "_classify_with_llm", fake_classify)
    files = [SimpleNamespace(name="HoSo_ChapThuanChuTruongDauTu_TruongHop1_NhamDacDat_TronBo.pdf",
                             type="application/pdf", dataUrl=_pdf_data_url(29), role="ho_so")]

    result = asyncio.run(attach.plan(files, {"splitDocuments": True}))

    def pages(first: int, last: int) -> list[dict]:
        return [{"fileIndex": 0, "pageIndexes": list(range(first, last + 1))}]

    assert [(item["componentIndex"], item["loaiBan"], item["sourceSegments"]) for item in result["attachments"]] == [
        (1, "Bản chính", pages(13, 21)), (1, "Bản chính", pages(27, 28)),
        (2, "Bản sao", pages(11, 11)), (2, "Bản sao", pages(12, 12)),
        (3, "Bản sao", pages(22, 25)), (3, "Bản sao", pages(26, 26)),
        (8, "Bản chính", pages(2, 9)), (8, "Bản chính", pages(10, 10)), (8, "Bản chính", pages(0, 1)),
    ]
    used = sorted(p for item in result["attachments"] for seg in item["sourceSegments"] for p in seg["pageIndexes"])
    assert used == list(range(29))  # bìa – danh mục (tr.1–2) đính chung dòng 8, không bỏ trang
    assert not any(item.get("target") == "new" for item in result["attachments"])
    assert not any("Giấy tờ khác" in text for text in result["errors"])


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
        (1, False), (8, False)]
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
    DuAn_Ten="Xưởng sản xuất gạch không nung và cấu kiện bê tông đúc sẵn Đạt Phát",
    DuAn_DiaDiem="Thửa đất số 215, 216, 217, tờ bản đồ địa chính số 12, Tổ dân phố Đức Thị, phường Đồng Sơn, tỉnh Quảng "
    "Trị (địa điểm nằm ngoài khu công nghiệp, khu chế xuất, khu công nghệ cao, khu kinh tế).",
    DuAn_DongThoiChapThuanNhaDauTu="có",
)
_TRICH_YEU = (
    "Đề nghị chấp thuận chủ trương đầu tư đồng thời chấp thuận nhà đầu tư dự án Xưởng sản xuất gạch không nung và cấu kiện "
    "bê tông đúc sẵn Đạt Phát tại thửa đất số 215, 216, 217, tờ bản đồ địa chính số 12, Tổ dân phố Đức Thị, phường Đồng "
    "Sơn, tỉnh Quảng Trị"
)


def _facts(**values) -> list[dict]:
    return [{"name": name, "value": value} for name, value in values.items()]


def _values(fields: list[dict]) -> dict:
    return {item["name"]: item["value"] for item in fields if not item.get("clear")}


def test_sample_self_submit_fills_like_mapping():
    fields, warnings = mapper.enrich(_facts(**_FACTS))
    values = _values(fields)
    # Phần I người nộp = Phần II chủ hồ sơ (nhà đầu tư tự nộp).
    for prefix in ("", "owner"):
        def key(name: str, prefix: str = prefix) -> str:
            return f"data[{prefix}{name[:1].upper() + name[1:] if prefix else name}]"

        assert values[key("identityNumber")] == "034203010212"
        assert values[key("identityDate")] == "01/07/2026"
        assert values[key("fullname")] == "Nhâm Đắc Đạt"  # dạng thường như tài khoản DVC (điểm cần xác nhận 5)
        assert values[key("birthday")] == "03/12/2003"
        assert values[key("gender")] == "Nam"
        assert values[key("email")] == "nhamdacdat.vt@gmail.com"
        assert values[key("phoneNumber")] == "0386203212"
    assert values["data[address]"] == values["data[ownerAddress]"] == "Thôn Trưng Trắc B"
    assert values["data[province]"] == values["data[province1]"] == "Tỉnh Hưng Yên"
    assert values["data[district]"] == values["data[district1]"] == "Xã Đông Quan"
    assert values["data[isOwnerDossier]"] is True and values["data[isCheckPostOfficerQBH]"] is True
    assert values["data[noidungyeucaugiaiquyet]"] == _TRICH_YEU
    # CCCD không in nhãn nơi cấp → không chọn ô nơi cấp (danh mục cổng rỗng).
    assert "data[identityAgency]" not in values and "data[ownerIdentityAgency]" not in values
    assert warnings == []


def test_trich_yeu_variants():
    def trich_yeu(**facts) -> str:
        return _values(mapper.enrich(_facts(ChuHoSo_HoTen="A", **facts))[0])["data[noidungyeucaugiaiquyet]"]

    # Không đồng thời chấp thuận nhà đầu tư; tên dự án có chữ "Dự án" đầu; địa điểm "Tại …".
    assert trich_yeu(DuAn_Ten="Dự án Nhà máy chế biến gỗ Hưng Phát.", DuAn_DiaDiem="Tại Lô CN-05, Khu công nghiệp Quán "
                     "Ngang, xã Gio Linh, tỉnh Quảng Trị", DuAn_DongThoiChapThuanNhaDauTu="không") == (
        "Đề nghị chấp thuận chủ trương đầu tư dự án Nhà máy chế biến gỗ Hưng Phát tại lô CN-05, Khu công nghiệp Quán "
        "Ngang, xã Gio Linh, tỉnh Quảng Trị")
    # Thiếu cả tên lẫn địa điểm → tên thủ tục.
    assert trich_yeu() == "Đề nghị chấp thuận chủ trương đầu tư"


def test_organization_investor_keeps_name_as_written():
    fields, _ = mapper.enrich(_facts(ChuHoSo_HoTen="CÔNG TY TNHH XÂY DỰNG ĐẠT PHÁT", ChuHoSo_SoDinhDanh="3101234567",
                                     ChuHoSo_DienThoai="0232 3822 123", DuAn_Ten="Nhà máy gạch"))
    values = _values(fields)
    assert values["data[fullname]"] == values["data[ownerFullname]"] == "CÔNG TY TNHH XÂY DỰNG ĐẠT PHÁT"
    assert values["data[identityNumber]"] == "3101234567"
    assert values["data[phoneNumber]"] == "02323822123"


def test_authorized_submitter_in_part_one_investor_in_part_two():
    fields, warnings = mapper.enrich(_facts(**_FACTS, NguoiNop_HoTen="Trần Văn Bình", NguoiNop_SoDinhDanh="044090001234"))
    values = _values(fields)
    assert values["data[fullname]"] == "Trần Văn Bình" and values["data[ownerFullname]"] == "Nhâm Đắc Đạt"
    assert values["data[isOwnerDossier]"] is False and values["data[isCheckPostOfficerQBH]"] is True
    # Giấy ủy quyền không ghi số của bên được ủy quyền → không mượn số nhà đầu tư, ô bắt buộc tô đỏ.
    assert "data[phoneNumber]" not in values
    assert any("Điện thoại liên hệ" in text for text in warnings)


def test_missing_sources_clear_prefilled_account_fields():
    fields, warnings = mapper.enrich(_facts(DuAn_Ten="Nhà máy gạch"))
    assert warnings and "nhà đầu tư" in warnings[0]
    marked = {item["name"] for item in fields if item.get("markEmpty")}
    assert {"data[identityNumber]", "data[fullname]", "data[phoneNumber]"} <= marked
    # Tài khoản đăng nhập chính là người nộp (formContext cùng số) → giữ Phần I cổng đổ sẵn.
    fields, _ = mapper.enrich(_facts(ChuHoSo_HoTen="A", ChuHoSo_SoDinhDanh="034203010212"),
                              {"formContext": {"applicantIdentityNumber": "034203010212"}})
    assert not any(item.get("clear") and item["name"] == "data[fullname]" for item in fields)


def test_schema_fields():
    assert {"DuAn_Ten", "DuAn_DiaDiem", "DuAn_DongThoiChapThuanNhaDauTu", "ChuHoSo_Email", "NguoiNop_HoTen"} <= ALLOWED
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


def test_detect_by_province_domain_not_swapped_with_lao_cai():
    url = "https://dichvucong.quangtri.gov.vn/vi/padsvc/apply-online/abc"
    title = get_procedure(_KEY)["label"].removeprefix("Quảng Trị - ")
    assert _detect(url, title) == _KEY
    assert _detect(url, "1.009645 - Thủ tục chấp thuận chủ trương đầu tư thuộc thẩm quyền của Chủ tịch Ủy ban nhân dân "
                        "cấp tỉnh") == _KEY
    assert _detect("https://dichvucong.laocai.gov.vn/vi/padsvc/apply-online/abc", title) != _KEY
    # Điều chỉnh chủ trương đầu tư không khớp.
    assert _detect(url, "Thủ tục chấp thuận điều chỉnh chủ trương đầu tư thuộc thẩm quyền của Ủy ban nhân dân cấp tỉnh") \
        != _KEY
    assert get_procedure(_KEY_LAO_CAI)["detect"]["urlScope"] == ["dichvucong.laocai.gov.vn"]


def test_registry_and_ke_khai_link_province_only_select_so():
    procedure = get_procedure(_KEY)
    assert procedure["supportsSplitDocuments"] is True and procedure["hasAttachmentStep"] is True
    assert procedure_province_slugs(procedure) == ["quangtri"]
    assert get_pipeline(_KEY).__module__.startswith(_MODULE + ".process")
    assert get_attach_pipeline(_KEY).__module__.startswith(_MODULE + ".attach")
    links = [link for link in KE_KHAI_LINKS if link["key"] == _KEY]
    assert len(links) == 1 and links[0]["code"] == "1.009645" and links[0]["label"] == procedure["label"]
    assert links[0]["url"] == "https://dichvucong.gov.vn/thu-tuc-hanh-chinh/019d2bfc-93b7-742b-aca6-1793c4d7f9ad"
    assert links[0]["provinceOnlyAgency"] is True and links[0]["selectSo"] is True
    assert links[0]["soAgencyByProvince"] == {"quangtri": "Sở Tài chính"}
    assert "agencySoToggle" not in links[0]


def test_dashboard_category_kinh_te():
    from app.dashboard.categories import BY_CODE

    assert BY_CODE["1.009645"] == "tai-chinh"


def test_tro_ly_chi_tai_khoan_quang_tri_chon_so_tai_chinh_dung_pipeline_loi():
    from app.channels.handfree import procedure_registry as handfree
    from app.channels.handfree.chat.field_review import registry as field_review_registry
    from app.channels.handfree.chat.procedure_picker.prompt import PROCEDURE_HINTS
    from app.channels.handfree.chat.script_mong import PROCEDURE_HMONG

    procedure = handfree.get_procedure(_KEY)
    core = get_procedure(_KEY)
    link = next(link for link in KE_KHAI_LINKS if link["key"] == _KEY)
    assert "Quảng Trị - " + procedure["label"] == core["label"] and procedure["detect"] == core["detect"]
    assert procedure["keKhaiUrl"] == link["url"] and handfree.procedure_code(procedure) == "1.009645"
    assert procedure["agencyProvinceOnly"] is True and procedure["agencySoFirst"] is True
    assert procedure["agencySoByProvince"] == {"quangtri": "Sở Tài chính"}
    assert procedure["agencyProvince"] == "Quảng Trị"
    assert procedure["bxdFlow"]["capability"] == "supportsBxdFlowQuangTri"
    assert procedure["supportsSplitDocuments"] is True
    assert field_review_registry.get(_KEY)["required"] == ()
    assert handfree.is_allowed_in_province(procedure, "quangtri")
    assert not handfree.is_allowed_in_province(procedure, "khanhhoa")
    assert handfree.get_pipeline(_KEY) is get_pipeline(_KEY)
    assert handfree.get_attach_pipeline(_KEY) is get_attach_pipeline(_KEY)
    assert PROCEDURE_HMONG[_KEY] and PROCEDURE_HINTS[_KEY]
    # Không phải thủ tục đất đai: không có lựa chọn "Phường/ Xã | Văn phòng đất đai", tên ngắn như tỉnh khác.
    assert "agencySoToggle" not in procedure
    assert _KEY not in handfree._TEN_DAY_DU_THEO_TINH["quangtri"]
