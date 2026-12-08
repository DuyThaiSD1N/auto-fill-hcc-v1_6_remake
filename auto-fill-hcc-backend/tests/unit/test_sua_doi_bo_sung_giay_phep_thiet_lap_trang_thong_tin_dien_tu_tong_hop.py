"""[Bộ VHTTDL] Sửa đổi, bổ sung giấy phép thiết lập trang thông tin điện tử tổng hợp (mã 1.005452).

Khóa theo file mapping "Mapping - Sua doi bo sung GP trang TTDT tong hop - Lai Chau" + ảnh ánh xạ đính kèm:
  - process: "Ghi chú" = tóm tắt Phần II.1 Đơn Mẫu 22; khối người nộp lấy từ CCCD của người nộp hoặc mục người đại diện
    trên GCN ĐKDN (số tài khoản trùng); số điện thoại + email người nộp theo đầu mối liên hệ cuối Đơn (chỉ số DI ĐỘNG);
    doanh nghiệp → tích "Thông tin người ủy quyền" (mã số theo GCN, ngày đăng ký lần đầu, địa chỉ MỚI theo Đơn); biên
    lai đủ 5 ô mới điền;
  - attach: bảng 2 dòng — dòng 1 tài liệu chứng minh (tệp gộp 3 giấy, bản sao), dòng 2 Đơn Mẫu 22 (bản chính); tách
    giấy tờ khoá ở test_vhttdl_tach_giay_to.py.

Dữ liệu trong test là PLACEHOLDER, không phải hồ sơ thật.
"""

import base64

import fitz

from app.attachments.schemas import AttachmentPlanResp
from app.pipelines.sua_doi_bo_sung_giay_phep_thiet_lap_trang_thong_tin_dien_tu_tong_hop.attach.dinh_kem_khong_tach import (
    planner,
)
from app.pipelines.sua_doi_bo_sung_giay_phep_thiet_lap_trang_thong_tin_dien_tu_tong_hop.process import mapper
from app.pipelines.sua_doi_bo_sung_giay_phep_thiet_lap_trang_thong_tin_dien_tu_tong_hop.process.prompt import (
    EXTRA_RULES,
)
from app.pipelines.sua_doi_bo_sung_giay_phep_thiet_lap_trang_thong_tin_dien_tu_tong_hop.process.schema import (
    ALLOWED,
    LABEL_GHI_CHU,
    S_BL,
    S_CHUNG,
    S_NOP,
    S_UQ,
    UI_FIELDS,
    UY_QUYEN_CHECKBOX,
)
from app.procedures.ke_khai_links import KE_KHAI_LINKS
from app.procedures.registry import get_attach_pipeline, get_pipeline, get_procedure

KEY = "sua-doi-bo-sung-giay-phep-thiet-lap-trang-thong-tin-dien-tu-tong-hop"
DD_ID = "001085000009"
MST = "6200000009"


def _facts(**extra) -> list[dict]:
    base = {
        "DaiDien_HoTen": "NGUYỄN VĂN MẪU",
        "DaiDien_SoGiayTo": DD_ID,
        "DaiDien_NgaySinh": "12/05/1985",
        "DaiDien_NgayCap": "10/7/2021",
        "DaiDien_NoiCap": "Cục Cảnh sát quản lý hành chính về trật tự xã hội",
        "DaiDien_ThuongTru": {"tinh": "Tỉnh Lai Châu", "xa": "Phường Tân Phong", "chiTietDuoiXa": "Tổ 1"},
        "ToChuc_Ten": "Công ty TNHH Truyền thông Mẫu",
        "ToChuc_MaSoGcn": MST,
        "ToChuc_NgayCapLanDau": "12/03/2019",
        "ToChuc_CoQuanCap": "Phòng Đăng ký kinh doanh - Sở Tài chính tỉnh Lai Châu",
        "ToChuc_TruSo": {"tinh": "Tỉnh Lai Châu", "xa": "Phường Tân Phong", "chiTietDuoiXa": "Số 1 đường Mẫu"},
        "ToChuc_TruSoNguyenVan": "Số 1 đường Mẫu, phường Tân Phong, tỉnh Lai Châu",
        "ToChuc_DienThoai": "0213 3000 001",
        "ToChuc_Email": "lienhe@tinmau.vn",
        "NoiDungDeNghi": "Đề nghị sửa đổi địa chỉ trụ sở chính ghi trên Giấy phép số 01/GP-STTTT từ “Số 2 đường Cũ” thành "
                         "“Số 1 đường Mẫu” và bổ sung ứng dụng “Tin Mẫu”.",
        "GiayPhep_So": "01/GP-STTTT",
        "DauMoi_HoTen": "Nguyễn Văn Mẫu",
        "DauMoi_DienThoai": "0912 000 001",
        "DauMoi_Email": "mau.nv@tinmau.vn",
        "QL_HoTen": "Trần Thị Mẫu",
        "QL_DienThoai": "0987 000 002",
        "QL_Email": "mau.tt@tinmau.vn",
        "KinhGui": "Sở Văn hóa, Thể thao và Du lịch tỉnh Lai Châu",
    }
    base.update(extra)
    return [{"name": k, "value": v} for k, v in base.items() if v is not None]


def _ctx(identity=DD_ID, name="NGUYỄN VĂN MẪU") -> dict:
    return {"formContext": {"identityNumber": identity, "applicantFullname": name}}


def _by(fields: list[dict]) -> dict:
    return {(f["section"], f["name"]): f["value"] for f in fields}


def test_ui_fields_khong_trung_va_bo_o_cong_khoa():
    keys = [(s, l) for s, l, *_ in UI_FIELDS]
    assert len(keys) == len(set(keys))
    labels = [l for _s, l, *_ in UI_FIELDS]
    assert all(labels.count(l) == 1 for s, l, *_ in UI_FIELDS if s == S_CHUNG)
    assert "Tên người nộp / Tên đơn vị" not in labels
    assert not any("tư vấn" in l for l in labels)  # mapping: để trống


def test_ho_so_mau_nguoi_dai_dien_tu_nop():
    fields, warnings = mapper.enrich(_facts(), _ctx())
    got = _by(fields)
    assert got[(S_CHUNG, LABEL_GHI_CHU)].startswith("Đề nghị sửa đổi địa chỉ trụ sở chính")
    assert got[(S_NOP, "Ngày sinh")] == "12/05/1985"
    assert got[(S_NOP, "Ngày cấp")] == "10/07/2021"
    assert got[(S_NOP, "Địa chỉ hành chính")] == "Phường Tân Phong, Tỉnh Lai Châu"
    assert got[(S_NOP, "Địa chỉ chi tiết")] == "Tổ 1"
    # Liên hệ người nộp theo đầu mối liên hệ cuối Đơn (cùng tên tài khoản).
    assert got[(S_NOP, "Số điện thoại")] == "0912000001"
    assert got[(S_NOP, "Email")] == "mau.nv@tinmau.vn"

    names = [f["name"] for f in fields]
    assert names.index(UY_QUYEN_CHECKBOX) < names.index("Tên người / Tên đơn vị ủy quyền")
    assert got[(S_UQ, "Tên người / Tên đơn vị ủy quyền")] == "Công ty TNHH Truyền thông Mẫu"
    assert got[(S_UQ, "CMND/Hộ chiếu/MST Doanh nghiệp")] == MST
    assert got[(S_UQ, "Ngày cấp")] == "12/03/2019"
    assert got[(S_UQ, "Nơi cấp")] == "Phòng Đăng ký kinh doanh - Sở Tài chính tỉnh Lai Châu"
    assert got[(S_UQ, "Email")] == "lienhe@tinmau.vn"
    assert got[(S_UQ, "Địa chỉ chi tiết")] == "Số 1 đường Mẫu"
    assert (S_UQ, "Số điện thoại") not in got  # số máy bàn không vào ô số điện thoại

    assert got[(S_BL, "Tên khách hàng/đơn vị")] == "Công ty TNHH Truyền thông Mẫu"
    assert got[(S_BL, "MST/Số CCCD")] == MST
    assert got[(S_BL, "Địa chỉ")] == "Số 1 đường Mẫu, phường Tân Phong, tỉnh Lai Châu"
    assert got[(S_BL, "Số điện thoại")] == "02133000001"
    assert any("Lai Châu" in w and "Cơ quan giải quyết" in w for w in warnings)
    assert any("ô cam kết" in w for w in warnings)


def test_nguoi_nop_la_nguoi_quan_ly_noi_dung():
    fields, _ = mapper.enrich(_facts(), _ctx(identity="001090000088", name="TRẦN THỊ MẪU"))
    got = _by(fields)
    assert got[(S_NOP, "Số điện thoại")] == "0987000002" and got[(S_NOP, "Email")] == "mau.tt@tinmau.vn"
    assert (S_NOP, "Ngày sinh") not in got  # không có CCCD, không phải người đại diện


def test_nguoi_nop_la_nguoi_khac_khong_lay_lien_he_cua_dau_moi():
    fields, warnings = mapper.enrich(_facts(), _ctx(identity="001090000088", name="HOÀNG VĂN NỘP"))
    got = _by(fields)
    assert (S_NOP, "Số điện thoại") not in got
    assert got[(S_NOP, "Email")] == "lienhe@tinmau.vn"  # không có email riêng → email doanh nghiệp
    assert any("chỉ nhận số DI ĐỘNG" in w for w in warnings)
    assert any("không trùng người đại diện" in w for w in warnings)


def test_ma_so_lech_giua_don_va_gcn_lay_theo_gcn_va_canh_bao():
    fields, warnings = mapper.enrich(_facts(ToChuc_MaSoDon="0100000001"), _ctx())
    assert _by(fields)[(S_UQ, "CMND/Hộ chiếu/MST Doanh nghiệp")] == MST
    assert any("0100000001" in w and MST in w for w in warnings)
    # Không có GCN → lấy mã số ghi trên Đơn.
    fields, _ = mapper.enrich(_facts(ToChuc_MaSoGcn=None, ToChuc_MaSoDon="0100000001"), _ctx())
    assert _by(fields)[(S_UQ, "CMND/Hộ chiếu/MST Doanh nghiệp")] == "0100000001"


def test_khong_tich_uy_quyen_khi_dang_nhap_tai_khoan_doanh_nghiep_hoac_thieu_ma_so():
    fields, _ = mapper.enrich(_facts(), _ctx(identity=MST, name="CÔNG TY TNHH TRUYỀN THÔNG MẪU"))
    assert UY_QUYEN_CHECKBOX not in [f["name"] for f in fields]
    fields, warnings = mapper.enrich(_facts(ToChuc_MaSoGcn=None), _ctx())
    assert UY_QUYEN_CHECKBOX not in [f["name"] for f in fields]
    assert any("Không tích" in w and "mã số doanh nghiệp" in w for w in warnings)
    assert not any(f["section"] == S_BL for f in fields)
    assert any("Thông tin biên lai" in w for w in warnings)


def test_prompt_va_schema():
    assert {"ToChuc_Ten", "ToChuc_MaSoGcn", "NoiDungDeNghi", "DauMoi_DienThoai", "QL_Email"} <= ALLOWED
    assert "Đăng ký lần đầu" in EXTRA_RULES and "giấy phép cũ" in EXTRA_RULES


_TEXTS = {
    "don.pdf": "Mẫu số 22 ĐƠN ĐỀ NGHỊ SỬA ĐỔI, BỔ SUNG GIẤY PHÉP THIẾT LẬP TRANG THÔNG TIN ĐIỆN TỬ TỔNG HỢP Kính gửi … "
               "Phần III. Tài liệu kèm theo 1. Bản sao Giấy chứng nhận đăng ký doanh nghiệp 2. Bản sao Giấy phép thiết "
               "lập trang thông tin điện tử tổng hợp số 01/GP-STTTT",
    "gcn.pdf": "BẢN SAO GIẤY CHỨNG NHẬN ĐĂNG KÝ DOANH NGHIỆP Mã số doanh nghiệp: 6200000009",
    "gp.pdf": "SỞ THÔNG TIN VÀ TRUYỀN THÔNG Số: 01/GP-STTTT GIẤY PHÉP THIẾT LẬP TRANG THÔNG TIN ĐIỆN TỬ TỔNG HỢP xét hồ sơ "
              "đề nghị cấp giấy phép",
    "mo-ta.pdf": "TÀI LIỆU MÔ TẢ ỨNG DỤNG “TIN MẪU” (Kèm theo Đơn đề nghị sửa đổi, bổ sung giấy phép số 01)",
    "chi-tiet.pdf": "CHI TIẾT THỦ TỤC HÀNH CHÍNH Mã thủ tục 1.005452",
    "gop.pdf": "ĐƠN ĐỀ NGHỊ SỬA ĐỔI, BỔ SUNG GIẤY PHÉP THIẾT LẬP TRANG THÔNG TIN ĐIỆN TỬ TỔNG HỢP … "
               "GIẤY CHỨNG NHẬN ĐĂNG KÝ DOANH NGHIỆP …",
}


def _files(names: list[str]) -> list[dict]:
    return [{"name": n, "type": "application/pdf",
             "dataUrl": "data:application/pdf;base64," + base64.b64encode(n.encode()).decode()} for n in names]


def _pdf_nhieu_trang(name: str, pages: int) -> dict:
    with fitz.open() as doc:
        for _ in range(pages):
            doc.new_page()
        data = doc.tobytes()
    return {"name": name, "type": "application/pdf",
            "dataUrl": "data:application/pdf;base64," + base64.b64encode(data).decode()}


def _rows(attachments: list[dict]) -> dict[int, list[str]]:
    rows: dict[int, list[str]] = {}
    for item in attachments:
        rows.setdefault(item["slotIndex"], []).append(item["fileName"])
    return rows


def test_bang_2_dong_theo_anh_xa():
    assert planner.SLOT_TEXTS[0].startswith("Các tài liệu chứng minh") and "Mẫu số 22" in planner.SLOT_TEXTS[1]
    assert planner.ROW_LOAI_BAN == {0: "Bản sao", 1: "Bản chính"}


def test_tung_giay_rieng_theo_tieu_de_ocr():
    names = ["don.pdf", "gcn.pdf", "gp.pdf", "mo-ta.pdf", "chi-tiet.pdf"]
    attachments, warnings, classified = planner.build_plan_items(
        _files(names), {i: _TEXTS[n] for i, n in enumerate(names)})
    assert _rows(attachments) == {0: ["gcn.pdf", "gp.pdf", "mo-ta.pdf"], 1: ["don.pdf"]}
    assert [c["docType"] for c in classified[:4]] == ["don_de_nghi", "gcn_dkdn", "giay_phep", "mo_ta_ung_dung"]
    assert any("Không đính 'chi-tiet.pdf'" in w for w in warnings)
    assert not any("Thiếu" in w or "đính chung" in w for w in warnings)
    AttachmentPlanResp(attachments=attachments)


def test_tep_chung_minh_gop_3_giay_vao_dong_1():
    attachments, warnings, _ = planner.build_plan_items(
        _files(["chung-minh.pdf", "don.pdf"]), {}, {0: ("gcn_dkdn", ["giay_phep", "mo_ta_ung_dung"]),
                                                     1: ("don_de_nghi", [])})
    assert _rows(attachments) == {0: ["chung-minh.pdf"], 1: ["don.pdf"]}
    assert not any("đính chung" in w for w in warnings)


def test_ocr_rong_theo_ten_tep_mapping():
    files = _files(["Cac tai lieu chung minh co lien quan - ban sao gop.pdf",
                    "Mau so 22 - Don de nghi sua doi bo sung GP trang TTDT tong hop.pdf"])
    attachments, warnings, classified = planner.build_plan_items(files, {})
    assert [c["source"] for c in classified] == ["filename", "filename"]
    assert _rows(attachments) == {0: [files[0]["name"]], 1: [files[1]["name"]]}
    assert attachments[0]["documentName"] == "Các tài liệu chứng minh có liên quan"
    assert not any("Thiếu" in w for w in warnings)


def test_don_gop_giay_chung_minh_dinh_them_dong_1():
    attachments, warnings, _ = planner.build_plan_items(_files(["gop.pdf"]), {0: _TEXTS["gop.pdf"]})
    assert _rows(attachments) == {1: ["gop.pdf"], 0: ["gop.pdf"]}
    assert any("đính chung" in w for w in warnings)
    # Đơn chỉ NHẮC giấy chứng minh ở Phần III → không lấp dòng 1.
    attachments, warnings, _ = planner.build_plan_items(_files(["don.pdf"]), {0: _TEXTS["don.pdf"]})
    assert _rows(attachments) == {1: ["don.pdf"]}
    assert any("Chưa có tài liệu chứng minh" in w for w in warnings)
    # Đơn dài hơn một Đơn (OCR rỗng) → bộ hồ sơ gộp.
    files = [_pdf_nhieu_trang("Don de nghi sua doi.pdf", 5)]
    attachments, _, _ = planner.build_plan_items(files, {})
    assert _rows(attachments) == {1: [files[0]["name"]], 0: [files[0]["name"]]}


def test_thieu_don_va_giay_la_vao_dong_1():
    attachments, warnings, _ = planner.build_plan_items(
        _files(["a.pdf", "b.pdf"]), {}, {0: ("other", []), 1: ("cccd", [])}, {0: "Văn bản thỏa thuận hợp tác"})
    by_row = {(i["fileName"], i["slotIndex"], i["documentName"]) for i in attachments}
    assert ("a.pdf", 0, "Văn bản thỏa thuận hợp tác") in by_row and ("b.pdf", 0, "Căn cước công dân") in by_row
    assert any("Thiếu Đơn" in w for w in warnings)


def test_registry_va_ke_khai_links_cung_key():
    procedure = get_procedure(KEY)
    assert procedure["detect"]["urlIncludes"] == ["matthc=1.005452"]
    assert procedure["hasAttachmentStep"] is True and procedure["supportsSplitDocuments"] is True
    assert callable(get_pipeline(KEY)) and callable(get_attach_pipeline(KEY))
    link = next(item for item in KE_KHAI_LINKS if item["key"] == KEY)
    assert link["code"] == "1.005452" and link["selectSo"] is True and link["needsAgencySelect"] is True


def test_tro_ly_cung_key_va_dung_pipeline_loi():
    from app.channels.handfree import procedure_registry as handfree
    from app.channels.handfree.chat.procedure_picker.prompt import PROCEDURE_HINTS
    from app.channels.handfree.chat.script_mong import PROCEDURE_HMONG

    procedure = handfree.get_procedure(KEY)
    assert "provinceOnly" not in procedure  # mặc định toàn quốc
    assert handfree._HOAN_THIEN_THEO_TINH[KEY] is handfree._TAT_CA
    assert procedure["agencyDeptLabel"] == "Sở Văn hóa, Thể thao và Du lịch"
    assert procedure["supportsSplitDocuments"] is True
    assert procedure["keKhaiUrl"] == next(item["url"] for item in KE_KHAI_LINKS if item["key"] == KEY)
    assert procedure["detect"]["urlIncludes"][1] in procedure["keKhaiUrl"]
    assert handfree.get_pipeline(KEY) is get_pipeline(KEY)
    assert handfree.get_attach_pipeline(KEY) is get_attach_pipeline(KEY)
    assert PROCEDURE_HMONG[KEY] and PROCEDURE_HINTS[KEY]
