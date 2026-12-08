"""[Bộ VHTTDL] Cấp giấy phép thiết lập trang thông tin điện tử tổng hợp (mã 2.001098).

Khóa theo file mapping "Mapping_QT78_Cap_GP_trang_TTDT_tong_hop" + ảnh ánh xạ đính kèm:
  - process: khối người nộp lấy từ CCCD của chính người nộp, không có thẻ mà số tài khoản trùng người đại diện trên GCN
    ĐKDN thì lấy mục người đại diện; ô số điện thoại người nộp chỉ nhận DI ĐỘNG (số di động trong dòng điện thoại của
    nhân sự trùng tên tài khoản); doanh nghiệp → tích "Thông tin người ủy quyền"; Phần I–III Mẫu 16 chép nguyên văn;
    biên lai đủ 5 ô mới điền;
  - attach: bảng 5 dòng Đơn / Đề án / giao diện / thỏa thuận / GCN; bộ hồ sơ gộp một tệp → đính chung mọi dòng; tách
    giấy tờ khoá ở test_vhttdl_tach_giay_to.py.

Dữ liệu trong test là PLACEHOLDER, không phải hồ sơ thật.
"""

import base64

import fitz

from app.attachments.schemas import AttachmentPlanResp
from app.pipelines.cap_giay_phep_thiet_lap_trang_thong_tin_dien_tu_tong_hop.attach.dinh_kem_khong_tach import planner
from app.pipelines.cap_giay_phep_thiet_lap_trang_thong_tin_dien_tu_tong_hop.process import mapper
from app.pipelines.cap_giay_phep_thiet_lap_trang_thong_tin_dien_tu_tong_hop.process.prompt import EXTRA_RULES
from app.pipelines.cap_giay_phep_thiet_lap_trang_thong_tin_dien_tu_tong_hop.process.schema import (
    ALLOWED,
    LABEL_CAP_NGAY,
    LABEL_DT,
    LABEL_GCN,
    S_ANY,
    S_BL,
    S_DM,
    S_NOP,
    S_P1,
    S_QL,
    S_TN,
    S_UQ,
    UI_FIELDS,
    UY_QUYEN_CHECKBOX,
)
from app.procedures.ke_khai_links import KE_KHAI_LINKS
from app.procedures.registry import get_attach_pipeline, get_pipeline, get_procedure

KEY = "cap-giay-phep-thiet-lap-trang-thong-tin-dien-tu-tong-hop"
DD_ID = "001085000009"
MST = "0100000009"


def _facts(**extra) -> list[dict]:
    base = {
        "DaiDien_HoTen": "NGUYỄN VĂN MẪU",
        "DaiDien_SoGiayTo": DD_ID,
        "DaiDien_NgaySinh": "12/05/1985",
        "DaiDien_NgayCap": "10/7/2021",
        "DaiDien_NoiCap": "Cục Cảnh sát quản lý hành chính về trật tự xã hội",
        "DaiDien_ThuongTru": {"tinh": "Thành phố Hà Nội", "xa": "Phường Cầu Giấy", "chiTietDuoiXa": "Số 1 phố Mẫu"},
        "ToChuc_Ten": "Công ty TNHH Truyền thông Mẫu",
        "ToChuc_MaSo": MST,
        "ToChuc_NgayCapLanDau": "12/03/2019",
        "ToChuc_CoQuanCap": "Phòng Đăng ký kinh doanh – Sở Tài chính thành phố Hà Nội",
        "ToChuc_NoiCap": "Hà Nội",
        "ToChuc_TruSo": {"tinh": "Thành phố Hà Nội", "xa": "Phường Cầu Giấy", "chiTietDuoiXa": "Tầng 9, số 2 phố Mẫu"},
        "ToChuc_TruSoNguyenVan": "Tầng 9, số 2 phố Mẫu, phường Cầu Giấy, thành phố Hà Nội",
        "ToChuc_CoQuanChuQuan": "Công ty Cổ phần Tập đoàn Mẫu",
        "ToChuc_DienThoai": "024 3000 0001",
        "ToChuc_Fax": "024 3000 0002",
        "ToChuc_Email": "lienhe@tinmau.vn",
        "ToChuc_Website": "https://tinmau.vn",
        "Trang_Ten": "Tin Mẫu",
        "Trang_MucDich": "(1) Tổng hợp tin tức chính thống; (2) phục vụ bạn đọc.",
        "Trang_NoiDung": "Thời sự; Kinh tế; Văn hóa",
        "Trang_DoiTuong": "Người dùng Internet trong và ngoài nước",
        "Trang_NguonTin": "Báo Mẫu điện tử",
        "Trang_TenMien": "tinmau.vn",
        "Trang_NhaCungCapInternet": "Công ty Viễn thông Mẫu",
        "Trang_MayChu": "Trung tâm dữ liệu Mẫu, Hà Nội",
        "Trang_ThoiHan": "05 năm",
        "Trang_EmailNhanMa": "banquantri@tinmau.vn",
        "TN_HoTen": "Ông Nguyễn Văn Mẫu",
        "TN_ChucDanh": "Giám đốc",
        "TN_DienThoai": "024 3000 0001 (máy lẻ 101) – 0912 000 001",
        "QL_HoTen": "Bà Trần Thị Mẫu",
        "QL_ChucDanh": "Tổng biên tập",
        "QL_DienThoai": "0987 000 002",
        "TaiLieuKemTheo": ["1. Bản sao Giấy chứng nhận đăng ký doanh nghiệp.", "2. Đề án hoạt động."],
        "DauMoi_HoTen": "Ông Lê Văn Mẫu",
        "DauMoi_ChucVu": "Trưởng phòng",
        "DauMoi_DienThoai": "0977 000 003",
        "DauMoi_Email": "lienhe.mau@tinmau.vn",
        "KinhGui": "Sở Văn hóa và Thể thao thành phố Hà Nội",
    }
    base.update(extra)
    return [{"name": k, "value": v} for k, v in base.items() if v is not None]


def _ctx(identity=DD_ID, name="NGUYỄN VĂN MẪU") -> dict:
    return {"formContext": {"identityNumber": identity, "applicantFullname": name}}


def _by(fields: list[dict]) -> dict:
    return {(f["section"], f["name"]): f["value"] for f in fields}


def test_ui_fields_khong_trung_nhan_khong_khoi_la_duy_nhat():
    keys = [(s, l) for s, l, *_ in UI_FIELDS]
    assert len(keys) == len(set(keys))
    labels = [l for _s, l, *_ in UI_FIELDS]
    # Nhãn gửi không kèm khối (engine khớp lỏng mọi khối) phải là nhãn DUY NHẤT trên trang.
    assert all(labels.count(l) == 1 for s, l, *_ in UI_FIELDS if s == S_ANY)
    assert "Tên người nộp / Tên đơn vị" not in labels  # cổng khoá theo tài khoản


def test_ho_so_mau_nguoi_dai_dien_tu_nop_khong_co_cccd():
    fields, warnings = mapper.enrich(_facts(), _ctx())
    got = _by(fields)
    # Khối người nộp lấy mục người đại diện của GCN ĐKDN (số tài khoản trùng số giấy tờ người đại diện).
    assert got[(S_NOP, "Ngày sinh")] == "12/05/1985"
    assert got[(S_NOP, "Ngày cấp")] == "10/07/2021"
    assert got[(S_NOP, "Địa chỉ hành chính")] == "Phường Cầu Giấy, Thành phố Hà Nội"
    assert got[(S_NOP, "Địa chỉ chi tiết")] == "Số 1 phố Mẫu"
    assert got[(S_NOP, "Email")] == "lienhe@tinmau.vn"
    # Dòng điện thoại 10a có máy bàn + máy lẻ + di động → chỉ lấy di động.
    assert got[(S_NOP, "Số điện thoại")] == "0912000001"

    names = [f["name"] for f in fields]
    assert names.index(UY_QUYEN_CHECKBOX) < names.index("Tên người / Tên đơn vị ủy quyền")
    assert got[(S_UQ, "Tên người / Tên đơn vị ủy quyền")] == "Công ty TNHH Truyền thông Mẫu"
    assert got[(S_UQ, "CMND/Hộ chiếu/MST Doanh nghiệp")] == MST
    assert got[(S_UQ, "Ngày cấp")] == "12/03/2019"
    assert got[(S_UQ, "Địa chỉ chi tiết")] == "Tầng 9, số 2 phố Mẫu"
    assert (S_UQ, "Số điện thoại") not in got  # số máy bàn không vào ô số điện thoại

    assert got[(S_ANY, LABEL_GCN)] == MST
    assert got[(S_ANY, LABEL_CAP_NGAY)] == "12/03/2019"
    assert got[(S_P1, "Nơi cấp")] == "Hà Nội"
    assert got[(S_ANY, "Tên cơ quan chủ quản (nếu có)")] == "Công ty Cổ phần Tập đoàn Mẫu"
    assert got[(S_ANY, "Mục đích thiết lập trang thông tin điện tử tổng hợp")].startswith("(1) Tổng hợp")
    assert got[(S_ANY, "a) Trên trang thông tin điện tử tại tên miền")] == "tinmau.vn"
    assert got[(S_TN, "Họ và tên")] == "Ông Nguyễn Văn Mẫu"
    assert got[(S_QL, LABEL_DT)] == "0987 000 002"
    assert got[(S_ANY, "Tài liệu kèm theo")] == (
        "1. Bản sao Giấy chứng nhận đăng ký doanh nghiệp.\n2. Đề án hoạt động.")
    assert got[(S_DM, "Họ và tên")] == "Lê Văn Mẫu"
    assert got[(S_DM, "Email")] == "lienhe.mau@tinmau.vn"

    assert got[(S_BL, "Tên khách hàng/đơn vị")] == "Công ty TNHH Truyền thông Mẫu"
    assert got[(S_BL, "MST/Số CCCD")] == MST
    assert any("Sở Văn hóa và Thể thao thành phố Hà Nội" in w for w in warnings)
    assert any("ô cam kết" in w for w in warnings)
    assert not any("tên miền" in w for w in warnings)


def test_cccd_nguoi_khac_khong_dien_khoi_nguoi_nop():
    card = {"Cccd_HoTen": "PHẠM VĂN KHÁC", "Cccd_SoDinhDanh": "001090000077", "Cccd_NgaySinh": "01/01/1990"}
    fields, warnings = mapper.enrich(_facts(**card), _ctx(identity="001090000088", name="HOÀNG VĂN NỘP"))
    got = _by(fields)
    assert (S_NOP, "Ngày sinh") not in got and (S_NOP, "Địa chỉ hành chính") not in got
    assert (S_NOP, "Số điện thoại") not in got  # không ai trong hồ sơ trùng tên tài khoản
    assert any("không phải của chủ tài khoản" in w for w in warnings)
    assert any("chỉ nhận số DI ĐỘNG" in w for w in warnings)


def test_dien_thoai_nguoi_nop_theo_dau_moi_trung_ten():
    fields, _ = mapper.enrich(_facts(), _ctx(identity="001090000088", name="LÊ VĂN MẪU"))
    assert _by(fields)[(S_NOP, "Số điện thoại")] == "0977000003"


def test_khong_tich_uy_quyen_khi_dang_nhap_tai_khoan_doanh_nghiep_hoac_thieu_ma_so():
    fields, _ = mapper.enrich(_facts(), _ctx(identity=MST, name="CÔNG TY TNHH TRUYỀN THÔNG MẪU"))
    assert UY_QUYEN_CHECKBOX not in [f["name"] for f in fields]
    fields, warnings = mapper.enrich(_facts(ToChuc_MaSo=None), _ctx())
    assert UY_QUYEN_CHECKBOX not in [f["name"] for f in fields]
    assert any("Không tích" in w and "mã số doanh nghiệp" in w for w in warnings)
    # Thiếu mã số → biên lai thiếu ô → không điền ô nào.
    assert not any(f["section"] == S_BL for f in fields)
    assert any("Thông tin biên lai" in w for w in warnings)


def test_prompt_va_schema():
    assert {"ToChuc_Ten", "ToChuc_MaSo", "Trang_TenMien", "TN_DienThoai", "DauMoi_Email"} <= ALLOWED
    assert "NGUYÊN VĂN" in EXTRA_RULES and "LẦN ĐẦU" in EXTRA_RULES


_TEXTS = {
    "don.pdf": "ĐƠN ĐỀ NGHỊ CẤP GIẤY PHÉP THIẾT LẬP TRANG THÔNG TIN ĐIỆN TỬ TỔNG HỢP Kính gửi: Sở Mẫu … Phần III. Tài liệu "
               "kèm theo 1. Bản sao Giấy chứng nhận đăng ký doanh nghiệp 2. Đề án hoạt động",
    "gcn.pdf": "GIẤY CHỨNG NHẬN ĐĂNG KÝ DOANH NGHIỆP CÔNG TY TNHH MỘT THÀNH VIÊN Mã số doanh nghiệp: 0100000009",
    "de-an.pdf": "ĐỀ ÁN HOẠT ĐỘNG TRANG THÔNG TIN ĐIỆN TỬ TỔNG HỢP (Kèm theo Đơn đề nghị cấp giấy phép số 01)",
    "giao-dien.pdf": "BẢN IN MÀU GIAO DIỆN TRANG CHỦ VÀ CÁC TRANG CHUYÊN MỤC CHÍNH",
    "thoa-thuan.pdf": "VĂN BẢN THỎA THUẬN HỢP TÁC cung cấp nguồn tin giữa Báo Mẫu và Công ty Mẫu",
    "chi-tiet.pdf": "CHI TIẾT THỦ TỤC HÀNH CHÍNH Mã thủ tục 2.001098",
    "gop.pdf": "ĐƠN ĐỀ NGHỊ CẤP GIẤY PHÉP THIẾT LẬP TRANG THÔNG TIN ĐIỆN TỬ TỔNG HỢP … "
               "GIẤY CHỨNG NHẬN ĐĂNG KÝ DOANH NGHIỆP … ĐỀ ÁN HOẠT ĐỘNG TRANG THÔNG TIN ĐIỆN TỬ TỔNG HỢP",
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


def test_bang_5_dong_theo_thu_tu_trang():
    assert [planner.SLOT_TEXTS[i][:3] for i in range(5)] == ["(1)", "(3)", "(4)", "(5)", "(2)"]
    assert planner.ROW_LOAI_BAN == {0: "Bản chính", 1: "Bản chính", 2: "Bản chính", 3: "Bản sao", 4: "Bản sao"}


def test_tung_giay_rieng_theo_tieu_de_ocr():
    names = ["don.pdf", "gcn.pdf", "de-an.pdf", "giao-dien.pdf", "thoa-thuan.pdf", "chi-tiet.pdf"]
    attachments, warnings, _ = planner.build_plan_items(_files(names), {i: _TEXTS[n] for i, n in enumerate(names)})
    assert _rows(attachments) == {0: ["don.pdf"], 1: ["de-an.pdf"], 2: ["giao-dien.pdf"], 3: ["thoa-thuan.pdf"],
                                  4: ["gcn.pdf"]}
    assert any("Không đính 'chi-tiet.pdf'" in w for w in warnings)
    assert not any("Thiếu" in w or "đính chung" in w for w in warnings)
    AttachmentPlanResp(attachments=attachments)


def test_don_phan_iii_chi_nhac_ten_giay_khong_lap_dong_khac():
    attachments, warnings, _ = planner.build_plan_items(_files(["don.pdf"]), {0: _TEXTS["don.pdf"]})
    assert _rows(attachments) == {0: ["don.pdf"]}
    assert sum("Thiếu" in w for w in warnings) == 3
    assert any("dòng 5, không bắt buộc" in w for w in warnings)


def test_tep_gop_theo_tieu_de_hoac_llm():
    attachments, warnings, _ = planner.build_plan_items(_files(["gop.pdf"]), {0: _TEXTS["gop.pdf"]})
    assert _rows(attachments) == {0: ["gop.pdf"], 1: ["gop.pdf"], 4: ["gop.pdf"]}
    assert any("đính chung" in w and "Tách giấy tờ" in w for w in warnings)
    attachments, _, _ = planner.build_plan_items(
        _files(["x.pdf", "y.pdf"]), {}, {0: ("don_de_nghi", ["de_an", "giao_dien"]), 1: ("de_an", [])})
    # Dòng Đề án đã có tệp riêng → tệp gộp chỉ lấp dòng giao diện.
    assert _rows(attachments) == {0: ["x.pdf"], 1: ["y.pdf"], 2: ["x.pdf"]}


def test_bo_ho_so_20_trang_ocr_rong_dinh_chung_5_dong_theo_anh_xa():
    files = [_pdf_nhieu_trang("Ho_so_cap_phep_trang_TTDT_tong_hop_Mau.pdf", 20)]
    attachments, warnings, classified = planner.build_plan_items(files, {})
    assert classified[0]["source"] == "filename"
    assert _rows(attachments) == {i: [files[0]["name"]] for i in range(5)}
    assert not any("Thiếu" in w for w in warnings)
    # Đơn 4 trang → chỉ là Đơn.
    files = [_pdf_nhieu_trang("Don de nghi Mau 16.pdf", 4)]
    attachments, _, _ = planner.build_plan_items(files, {})
    assert _rows(attachments) == {0: [files[0]["name"]]}


def test_giay_la_vao_dong_de_an_cccd_vao_dong_gcn():
    llm = {0: ("don_de_nghi", []), 1: ("other", []), 2: ("cccd", [])}
    attachments, warnings, _ = planner.build_plan_items(
        _files(["a.pdf", "b.pdf", "c.pdf"]), {}, llm, {1: "Hợp đồng thuê chỗ đặt máy chủ"})
    by_row = {(i["fileName"], i["slotIndex"], i["documentName"]) for i in attachments}
    assert ("b.pdf", 1, "Hợp đồng thuê chỗ đặt máy chủ") in by_row
    assert ("c.pdf", 4, "Căn cước công dân") in by_row
    assert any("KHÔNG có dòng \"Giấy tờ khác\"" in w for w in warnings)


def test_registry_va_ke_khai_links_cung_key():
    procedure = get_procedure(KEY)
    assert procedure["detect"]["urlIncludes"] == ["matthc=2.001098"]
    assert procedure["hasAttachmentStep"] is True and procedure["supportsSplitDocuments"] is True
    assert callable(get_pipeline(KEY)) and callable(get_attach_pipeline(KEY))
    link = next(item for item in KE_KHAI_LINKS if item["key"] == KEY)
    assert link["code"] == "2.001098" and link["selectSo"] is True and link["needsAgencySelect"] is True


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
