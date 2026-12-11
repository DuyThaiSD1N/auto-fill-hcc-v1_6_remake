"""[Bộ VHTTDL] Cấp Giấy chứng nhận đủ điều kiện kinh doanh hoạt động thể thao (mã 1.002396, QT-58).

Khóa theo file mapping "Mapping QT-58 Cap GCN du dieu kien KD the thao - Lai Chau" + ảnh ánh xạ đính kèm:
  - process: Ghi chú; người nộp = người đại diện theo pháp luật (số điện thoại / email cá nhân không lấy của doanh nghiệp);
    người được giải quyết = doanh nghiệp; khối doanh nghiệp theo GCN ĐKDN; khối tóm tắt theo Bản tóm tắt Mẫu 3; khối đề
    nghị theo Đơn Mẫu 02; biên lai đủ 5 ô; bảng phí hai dòng "Số lượng" = 1;
  - attach: bảng 3 dòng — Thông tin GCN ĐKDN (dòng 1) / Đơn Mẫu 02 (dòng 2) / Bản tóm tắt Mẫu 3 (dòng 3, Bản sao, không
    tách); tách giấy tờ khoá ở test_vhttdl_tach_giay_to.py.

Dữ liệu trong test là PLACEHOLDER, không phải hồ sơ thật.
"""

import base64

from app.attachments.schemas import AttachmentPlanResp
from app.pipelines.cap_giay_chung_nhan_du_dieu_kien_kinh_doanh_hoat_dong_the_thao.attach.dinh_kem_khong_tach import (
    planner,
)
from app.pipelines.cap_giay_chung_nhan_du_dieu_kien_kinh_doanh_hoat_dong_the_thao.process import mapper
from app.pipelines.cap_giay_chung_nhan_du_dieu_kien_kinh_doanh_hoat_dong_the_thao.process.prompt import EXTRA_RULES
from app.pipelines.cap_giay_chung_nhan_du_dieu_kien_kinh_doanh_hoat_dong_the_thao.process.schema import (
    ALLOWED,
    LABEL_GHI_CHU,
    LABEL_SO_LUONG,
    S_BL,
    S_CHUNG,
    S_DE_NGHI,
    S_DN,
    S_GQ,
    S_NOP,
    S_TT,
    UI,
)
from app.procedures.ke_khai_links import KE_KHAI_LINKS
from app.procedures.registry import get_attach_pipeline, get_pipeline, get_procedure

KEY = "cap-giay-chung-nhan-du-dieu-kien-kinh-doanh-hoat-dong-the-thao"
DD_ID = "001090000009"
MST = "0100000009"
TEN_DN = "CÔNG TY TNHH THỂ THAO MẪU"
TRU_SO = "Số 1, ngõ 2 phố Mẫu, phường Cầu Giấy, thành phố Hà Nội"
THUONG_TRU = "Số 3, ngõ 4 đường Mẫu, phường Nghĩa Đô, thành phố Hà Nội"


def _facts(**extra) -> list[dict]:
    base = {
        "DN_Ten": TEN_DN,
        "DN_TenNuocNgoai": "MAU SPORTS COMPANY LIMITED",
        "DN_TenVietTat": "MAU SPORTS CO., LTD",
        "DN_MaSo": MST,
        "DN_CoQuanCap": "Phòng Đăng ký kinh doanh – Sở Tài chính thành phố Hà Nội",
        "DN_NgayDangKyLanDau": "12/03/2024",
        "DN_LanThayDoi": "01",
        "DN_NgayThayDoi": "05/08/2025",
        "DN_TruSo": {"tinh": "Thành phố Hà Nội", "xa": "Phường Cầu Giấy", "chiTietDuoiXa": "Số 1, ngõ 2 phố Mẫu"},
        "DN_TruSoNguyenVan": TRU_SO + ".",
        "DN_DienThoai": "024 3000 0009",
        "DN_Fax": "024 3000 0010",
        "DN_Email": "lienhe@thethaomau.vn",
        "DN_Website": "https://thethaomau.vn",
        "DaiDien_HoTen": "VŨ VĂN MẪU",
        "DaiDien_GioiTinh": "Nam",
        "DaiDien_ChucDanh": "Giám đốc",
        "DaiDien_NgaySinh": "15/06/1988",
        "DaiDien_QuocTich": "Việt Nam",
        "DaiDien_SoDinhDanh": DD_ID,
        "DaiDien_ThuongTru": {"tinh": "Thành phố Hà Nội", "xa": "Phường Nghĩa Đô", "chiTietDuoiXa": "Số 3, ngõ 4 đường Mẫu"},
        "DaiDien_ThuongTruNguyenVan": THUONG_TRU,
        "HoatDong": "Hoạt động thể thao chuyên nghiệp môn Bóng chuyền.",
        "DiaDiemKinhDoanh": "Nhà thi đấu Mẫu, phường Cầu Giấy, thành phố Hà Nội",
        "TomTat": "Công ty đã chuẩn bị đầy đủ các điều kiện, gồm: (1) 05 nhân viên chuyên môn; (2) 16 vận động viên.",
        "NhanVien_SoLuong": "05",
        "NhanVien_TrinhDo": "01 Huấn luyện viên trưởng – Cử nhân Giáo dục thể chất; 01 Bác sĩ thể thao",
        "NguonTaiChinh": "Vốn điều lệ 5.000.000.000 đồng",
        "CoSoVatChat": "Nhà thi đấu Mẫu, diện tích sàn 2.400 m²; 01 sân bóng chuyền 18 m x 9 m",
        "KinhGui": "Sở Văn hóa và Thể thao thành phố Hà Nội",
    }
    base.update(extra)
    return [{"name": k, "value": v} for k, v in base.items() if v is not None]


def _ctx(identity=DD_ID, name="VŨ VĂN MẪU") -> dict:
    return {"formContext": {"identityNumber": identity, "applicantFullname": name}}


def _by(fields: list[dict]) -> dict:
    return {(f["section"], f["name"], f.get("occurrence", 0)): f["value"] for f in fields}


def _get(fields: list[dict], ui_id: str):
    spec = UI[ui_id]
    return _by(fields).get((spec["section"], spec["name"], spec.get("occurrence", 0)))


def test_ui_khong_trung_va_bo_o_cong_khoa():
    keys = [(s["section"], s["name"], s.get("occurrence", 0)) for s in UI.values()]
    assert len(keys) == len(set(keys))
    labels = [s["name"] for s in UI.values()]
    assert "Tên người nộp / Tên đơn vị" not in labels
    assert not any("tư vấn" in label for label in labels)  # mapping: để trống
    assert (S_GQ, "Ngày sinh") not in {(s["section"], s["name"]) for s in UI.values()}  # chủ hồ sơ là doanh nghiệp
    # Khối tóm tắt / đề nghị: nhãn gốc chưa chắc → mỗi ô có cụm chữ dự phòng cho engine.
    for spec in UI.values():
        if spec["section"] in (S_TT, S_DE_NGHI):
            assert spec.get("labelHas"), spec["name"]
    assert UI["dn2_ngay_cap_ho_chieu"]["occurrence"] == 1 and UI["so_luong_2"]["occurrence"] == 1


def test_ho_so_mau_dai_dien_nop_thay_doanh_nghiep():
    fields, warnings = mapper.enrich(_facts(), _ctx())
    assert _get(fields, "ghi_chu") == (
        "Hồ sơ đề nghị cấp Giấy chứng nhận đủ điều kiện kinh doanh hoạt động thể thao chuyên nghiệp môn Bóng chuyền.")
    assert _get(fields, "so_luong_1") == "1" and _get(fields, "so_luong_2") == "1"
    assert UI["ghi_chu"]["name"] == LABEL_GHI_CHU and UI["so_luong_1"]["name"] == LABEL_SO_LUONG
    assert UI["ghi_chu"]["section"] == S_CHUNG

    # Người nộp = người đại diện; không có CCCD → không có Ngày cấp / Nơi cấp; liên hệ cá nhân để trống.
    assert _get(fields, "nop_ngay_sinh") == "15/06/1988"
    assert _get(fields, "nop_dia_chi") == THUONG_TRU
    assert _get(fields, "nop_hanh_chinh") == "Phường Nghĩa Đô, Thành phố Hà Nội"
    for ui_id in ("nop_ngay_cap", "nop_noi_cap", "nop_dien_thoai", "nop_email"):
        assert _get(fields, ui_id) is None, ui_id
    assert any("Ngày cấp" in w and "CCCD" in w for w in warnings)
    assert any("liên hệ CÁ NHÂN" in w for w in warnings)

    # Người được giải quyết = doanh nghiệp.
    assert _get(fields, "gq_ten") == TEN_DN and _get(fields, "gq_ma_so") == MST
    assert _get(fields, "gq_dien_thoai") == "02430000009" and _get(fields, "gq_email") == "lienhe@thethaomau.vn"
    assert _get(fields, "gq_ngay_cap") == "12/03/2024"
    assert _get(fields, "gq_noi_cap") == "Phòng Đăng ký kinh doanh – Sở Tài chính thành phố Hà Nội"
    assert _get(fields, "gq_dia_chi") == TRU_SO
    assert _get(fields, "gq_hanh_chinh") == "Phường Cầu Giấy, Thành phố Hà Nội"

    # Thông tin doanh nghiệp.
    assert _get(fields, "dn_ma_so") == MST and _get(fields, "dn_lan_dau") == "12/03/2024"
    assert _get(fields, "dn_ngay_thay_doi") == "05/08/2025"
    assert _get(fields, "dn_ten") == TEN_DN and _get(fields, "dn_ten_viet_tat") == "MAU SPORTS CO., LTD"
    assert _get(fields, "dn_fax") == "024 3000 0010" and _get(fields, "dn_website") == "https://thethaomau.vn"
    assert _get(fields, "dn_tinh") == "Thành phố Hà Nội" and _get(fields, "dn_xa") == "Phường Cầu Giấy"
    assert _get(fields, "dn_chi_tiet") == "Số 1, ngõ 2 phố Mẫu"
    assert _get(fields, "dn_dd_cccd") == DD_ID and _get(fields, "dn_dd_ten") == "VŨ VĂN MẪU"
    assert _get(fields, "dn_dd_dia_chi") == THUONG_TRU

    # Tóm tắt (Bản tóm tắt Mẫu 3).
    assert _get(fields, "tt_hoat_dong") == "Hoạt động thể thao chuyên nghiệp môn Bóng chuyền"
    assert _get(fields, "tt_tom_tat").startswith("Công ty đã chuẩn bị")
    assert _get(fields, "tt_so_nhan_vien") == "5"
    assert _get(fields, "tt_trinh_do").startswith("01 Huấn luyện viên trưởng")
    assert _get(fields, "tt_tai_chinh") == "Vốn điều lệ 5.000.000.000 đồng"
    assert _get(fields, "tt_co_so_vat_chat").startswith("Nhà thi đấu Mẫu")

    # Đề nghị (Đơn Mẫu 02).
    assert _get(fields, "dn2_so_gcn") == MST and _get(fields, "dn2_ngay_cap") == "12/03/2024"
    assert _get(fields, "dn2_lan_thay_doi") == "1" and _get(fields, "dn2_ngay_thay_doi") == "05/08/2025"
    assert _get(fields, "dn2_ngay_sinh") == "15/06/1988" and _get(fields, "dn2_gioi_tinh") == "Nam"
    assert _get(fields, "dn2_chuc_danh") == "Giám đốc" and _get(fields, "dn2_quoc_tich") == "Việt Nam"
    assert _get(fields, "dn2_so_ho_chieu") is None and _get(fields, "dn2_ngay_cap_ho_chieu") is None
    assert _get(fields, "dn2_dia_chi") == THUONG_TRU
    assert _get(fields, "dn2_dia_diem") == "Nhà thi đấu Mẫu, phường Cầu Giấy, thành phố Hà Nội"

    # Biên lai đủ 5 ô theo doanh nghiệp.
    bl = {f["name"]: f["value"] for f in fields if f["section"] == S_BL}
    assert bl == {"Tên khách hàng/đơn vị": TEN_DN, "MST/Số CCCD": MST, "Địa chỉ": TRU_SO,
                  "Số điện thoại": "02430000009", "Email": "lienhe@thethaomau.vn"}

    assert any("Kính gửi" in w or "kính gửi" in w for w in warnings)
    assert any("ô cam kết" in w for w in warnings)
    # Không tích "Thông tin người ủy quyền" (mapping: để trống).
    assert not any(f["comp"] == "liz-checkbox" for f in fields)
    assert {f["section"] for f in fields} <= {S_CHUNG, S_NOP, S_GQ, S_DN, S_TT, S_DE_NGHI, S_BL}


def test_cccd_cua_dai_dien_dien_ngay_cap_noi_cap_va_dia_chi_theo_the():
    fields, warnings = mapper.enrich(_facts(
        Cccd_HoTen="VŨ VĂN MẪU", Cccd_SoDinhDanh=DD_ID, Cccd_NgaySinh="15/06/1988", Cccd_NgayCap="18/09/2025",
        Cccd_NoiCap="BỘ CÔNG AN", Cccd_GioiTinh="Nam",
        Cccd_NoiCuTru={"tinh": "Thành phố Hà Nội", "xa": "Phường Nghĩa Đô", "chiTietDuoiXa": "số 3, ngõ 4 đường Mẫu"},
    ), _ctx())
    assert _get(fields, "nop_ngay_cap") == "18/09/2025"
    assert _get(fields, "nop_noi_cap") == "Bộ Công an"
    assert _get(fields, "nop_hanh_chinh") == "Phường Nghĩa Đô, Thành phố Hà Nội"
    assert not any("Ngày cấp\" (bắt buộc)" in w for w in warnings)


def test_co_dien_thoai_di_dong_rieng_cua_dai_dien_thi_dien_nguoi_nop():
    fields, warnings = mapper.enrich(
        _facts(DaiDien_DienThoai="0912 000 009", DaiDien_Email="vuvanmau@thethaomau.vn"), _ctx())
    assert _get(fields, "nop_dien_thoai") == "0912000009"
    assert _get(fields, "nop_email") == "vuvanmau@thethaomau.vn"
    assert not any("liên hệ CÁ NHÂN" in w for w in warnings)


def test_nguoi_nop_la_nguoi_khac_de_trong_khoi_nguoi_nop():
    fields, warnings = mapper.enrich(_facts(), _ctx(identity="001090000088", name="HOÀNG VĂN NỘP"))
    assert not any(f["section"] == S_NOP for f in fields)
    assert any("không phải người đại diện" in w for w in warnings)
    assert _get(fields, "gq_ten") == TEN_DN  # chủ hồ sơ vẫn là doanh nghiệp


def test_khong_co_moc_tai_khoan_theo_gia_dinh_mapping():
    fields, warnings = mapper.enrich(_facts(), {})
    assert _get(fields, "nop_ngay_sinh") == "15/06/1988"
    assert any("Chưa đọc được tài khoản" in w for w in warnings)


def test_ho_chieu_nguoi_nuoc_ngoai_dien_o_ngay_cap_thu_hai():
    fields, _ = mapper.enrich(_facts(HoChieu_So="C0000009", HoChieu_NgayCap="22/04/2021",
                                     HoChieu_NoiCap="Cục Quản lý xuất nhập cảnh"), _ctx())
    assert _get(fields, "dn2_so_ho_chieu") == "C0000009"
    assert _get(fields, "dn2_ngay_cap_ho_chieu") == "22/04/2021"
    assert _get(fields, "dn2_ngay_cap") == "12/03/2024"
    assert _get(fields, "dn2_noi_cap_ho_chieu") == "Cục Quản lý xuất nhập cảnh"


def test_thieu_email_doanh_nghiep_khong_dien_bien_lai():
    fields, warnings = mapper.enrich(_facts(DN_Email=None), _ctx())
    assert not any(f["section"] == S_BL for f in fields)
    assert any("Thông tin biên lai" in w and "Email" in w for w in warnings)


def test_thieu_hoat_dong_ghi_chu_cau_chung():
    fields, warnings = mapper.enrich(_facts(HoatDong=None), _ctx())
    assert _get(fields, "ghi_chu") == "Hồ sơ đề nghị cấp Giấy chứng nhận đủ điều kiện kinh doanh hoạt động thể thao."
    assert any("Đơn mục 6" in w for w in warnings)


def test_prompt_va_schema():
    assert {"DN_Ten", "DN_MaSo", "DaiDien_HoTen", "TomTat", "CoSoVatChat", "DiaDiemKinhDoanh"} <= ALLOWED
    assert "NGƯỜI ĐẠI DIỆN THEO PHÁP LUẬT" in EXTRA_RULES and "TOÀN VĂN" in EXTRA_RULES


_TEXTS = {
    "gcn.pdf": "THÔNG TIN GIẤY CHỨNG NHẬN ĐĂNG KÝ DOANH NGHIỆP\nThành phần hồ sơ (3) – thủ tục QT-58 Cấp Giấy chứng nhận đủ "
               "điều kiện kinh doanh hoạt động thể thao\nMã số doanh nghiệp 0100000009",
    "don.pdf": "CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM\nĐƠN ĐỀ NGHỊ CẤP GIẤY CHỨNG NHẬN ĐỦ ĐIỀU KIỆN KINH DOANH HOẠT ĐỘNG THỂ THAO\n"
               "Kính gửi … 2. Giấy chứng nhận đăng ký doanh nghiệp số 0100000009 … 6. đã chuẩn bị đầy đủ các điều kiện",
    "tom-tat.pdf": "TÊN DOANH NGHIỆP\nTÌNH HÌNH CHUẨN BỊ CÁC ĐIỀU KIỆN KINH DOANH HOẠT ĐỘNG THỂ THAO\n1. Tên doanh nghiệp …",
    "chi-tiet.pdf": "CHI TIẾT THỦ TỤC HÀNH CHÍNH Mã thủ tục 1.002396",
    "gop.pdf": "ĐƠN ĐỀ NGHỊ CẤP GIẤY CHỨNG NHẬN ĐỦ ĐIỀU KIỆN KINH DOANH HOẠT ĐỘNG THỂ THAO … Giấy chứng nhận đăng ký doanh "
               "nghiệp số …\nTÌNH HÌNH CHUẨN BỊ CÁC ĐIỀU KIỆN KINH DOANH\n1. …\nTHÔNG TIN GIẤY CHỨNG NHẬN ĐĂNG KÝ DOANH NGHIỆP\n…",
}


def _files(names: list[str]) -> list[dict]:
    return [{"name": n, "type": "application/pdf",
             "dataUrl": "data:application/pdf;base64," + base64.b64encode(n.encode()).decode()} for n in names]


def _rows(attachments: list[dict]) -> dict[int, list[str]]:
    rows: dict[int, list[str]] = {}
    for item in attachments:
        rows.setdefault(item["slotIndex"], []).append(item["fileName"])
    return rows


def test_bang_3_dong_theo_anh_xa():
    assert planner.SLOT_TEXTS[0].startswith("(3) Thông tin giấy chứng nhận đăng ký doanh nghiệp")
    assert planner.SLOT_TEXTS[1].startswith("(1) Đơn đề nghị cấp giấy chứng nhận đủ điều kiện")
    assert planner.SLOT_TEXTS[2].startswith("(2) Bản tóm tắt tình hình chuẩn bị")
    assert planner.ROW_LOAI_BAN == {0: "Bản chính", 1: "Bản chính", 2: "Bản sao"}


def test_moi_tep_mot_dong_theo_tieu_de_ocr():
    names = ["gcn.pdf", "don.pdf", "tom-tat.pdf", "chi-tiet.pdf"]
    attachments, warnings, classified = planner.build_plan_items(
        _files(names), {i: _TEXTS[n] for i, n in enumerate(names)})
    assert _rows(attachments) == {0: ["gcn.pdf"], 1: ["don.pdf"], 2: ["tom-tat.pdf"]}
    assert [c["docType"] for c in classified[:3]] == ["gcn_dkdn", "don_de_nghi", "ban_tom_tat"]
    assert any("Không đính 'chi-tiet.pdf'" in w for w in warnings)
    # Đơn nhắc "Giấy chứng nhận đăng ký doanh nghiệp số" ở mục 2 bằng chữ thường → không đính chung vào dòng 1.
    assert not any("Thiếu" in w or "đính chung" in w for w in warnings)
    AttachmentPlanResp(attachments=attachments)


def test_ocr_rong_theo_ten_tep_mapping():
    files = _files(["Thong tin GCN dang ky doanh nghiep - 0100000009.pdf",
                    "Don de nghi cap GCN du dieu kien KD the thao - Mau 02.pdf",
                    "Ban tom tat dieu kien kinh doanh - Mau 03.pdf"])
    attachments, warnings, classified = planner.build_plan_items(files, {})
    assert [c["source"] for c in classified] == ["filename"] * 3
    assert _rows(attachments) == {0: [files[0]["name"]], 1: [files[1]["name"]], 2: [files[2]["name"]]}
    assert not any("Thiếu" in w for w in warnings)


def test_mot_tep_gop_ca_3_giay_dinh_chung_khi_tat_tach():
    attachments, warnings, _ = planner.build_plan_items(_files(["gop.pdf"]), {0: _TEXTS["gop.pdf"]})
    assert _rows(attachments) == {1: ["gop.pdf"], 0: ["gop.pdf"], 2: ["gop.pdf"]}
    assert sum("đính chung" in w for w in warnings) == 2
    # Dòng đã có tệp riêng thì tệp gộp không đính chồng.
    attachments, _, _ = planner.build_plan_items(
        _files(["gop.pdf", "gcn.pdf"]), {}, {0: ("don_de_nghi", ["ban_tom_tat", "gcn_dkdn"]), 1: ("gcn_dkdn", [])})
    assert _rows(attachments) == {1: ["gop.pdf"], 2: ["gop.pdf"], 0: ["gcn.pdf"]}


def test_cccd_va_giay_ngoai_danh_muc_vao_dong_don():
    attachments, warnings, _ = planner.build_plan_items(
        _files(["a.pdf", "b.pdf"]), {}, {0: ("other", []), 1: ("cccd", [])}, {0: "Hợp đồng vận động viên"})
    by_row = {(i["fileName"], i["slotIndex"], i["documentName"]) for i in attachments}
    assert ("a.pdf", 1, "Hợp đồng vận động viên") in by_row and ("b.pdf", 1, "Căn cước công dân") in by_row
    assert any("không thuộc 3 thành phần" in w for w in warnings)
    assert any("Thiếu Đơn đề nghị" in w for w in warnings)


def test_registry_va_ke_khai_links_cung_key():
    procedure = get_procedure(KEY)
    assert procedure["detect"]["urlIncludes"] == ["matthc=1.002396"]
    assert procedure["hasAttachmentStep"] is True and procedure["supportsSplitDocuments"] is True
    assert procedure["collectFormContext"] is True
    assert callable(get_pipeline(KEY)) and callable(get_attach_pipeline(KEY))
    link = next(item for item in KE_KHAI_LINKS if item["key"] == KEY)
    assert link["code"] == "1.002396" and link["selectSo"] is True and link["needsAgencySelect"] is True


def test_tro_ly_cung_key_tich_so_va_dung_pipeline_loi():
    from app.channels.handfree import procedure_registry as handfree
    from app.channels.handfree.chat.procedure_picker.prompt import PROCEDURE_HINTS
    from app.channels.handfree.chat.script_mong import PROCEDURE_HMONG

    procedure = handfree.get_procedure(KEY)
    assert "provinceOnly" not in procedure  # mặc định toàn quốc
    assert handfree._HOAN_THIEN_THEO_TINH[KEY] is handfree._TAT_CA
    assert procedure["agencyProvinceOnly"] is True and procedure["agencySoFirst"] is True
    assert procedure["agencyDeptLabel"] == "Sở Văn hóa, Thể thao và Du lịch"
    assert procedure["supportsSplitDocuments"] is True
    assert procedure["keKhaiUrl"] == next(item["url"] for item in KE_KHAI_LINKS if item["key"] == KEY)
    assert procedure["detect"]["urlIncludes"][1] in procedure["keKhaiUrl"]
    assert handfree.get_pipeline(KEY) is get_pipeline(KEY)
    assert handfree.get_attach_pipeline(KEY) is get_attach_pipeline(KEY)
    assert PROCEDURE_HMONG[KEY] and PROCEDURE_HINTS[KEY]
