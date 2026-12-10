"""[Bộ VHTTDL] Đăng cai tổ chức giải thi đấu vô địch từng môn thể thao cấp tỉnh (mã 1.001782, QT-56).

Khóa theo file mapping "Mapping_Dang_cai_giai_the_thao_S1_Nop_ho_so" + ảnh ánh xạ đính kèm:
  - process: "Ghi chú" = đơn vị + tên giải + thời gian dự kiến + hồ sơ gồm; khối người nộp lấy CCCD của người nộp (không có
    thẻ thì địa chỉ theo trụ sở đơn vị); số điện thoại (chỉ DI ĐỘNG) + email theo dòng liên hệ của người đại diện; đơn vị
    → tích "Thông tin người ủy quyền"; biên lai đủ 5 ô mới điền; bảng phí "Số lượng" = 1;
  - attach: bảng 3 dòng Bản chính — Điều lệ / Đơn xin đăng cai / Chương trình thi đấu (Đơn ở dòng 2); MỘT tệp gộp cả 3
    giấy đính chung vào cả 3 dòng; tách giấy tờ khoá ở test_vhttdl_tach_giay_to.py.

Dữ liệu trong test là PLACEHOLDER, không phải hồ sơ thật.
"""

import base64

from app.attachments.schemas import AttachmentPlanResp
from app.pipelines.dang_cai_to_chuc_giai_thi_dau_vo_dich_tung_mon_the_thao_cap_tinh.attach.dinh_kem_khong_tach import (
    planner,
)
from app.pipelines.dang_cai_to_chuc_giai_thi_dau_vo_dich_tung_mon_the_thao_cap_tinh.process import mapper
from app.pipelines.dang_cai_to_chuc_giai_thi_dau_vo_dich_tung_mon_the_thao_cap_tinh.process.prompt import EXTRA_RULES
from app.pipelines.dang_cai_to_chuc_giai_thi_dau_vo_dich_tung_mon_the_thao_cap_tinh.process.schema import (
    ALLOWED,
    LABEL_GHI_CHU,
    LABEL_SO_LUONG,
    S_BL,
    S_CHUNG,
    S_NOP,
    S_UQ,
    UI_FIELDS,
    UY_QUYEN_CHECKBOX,
)
from app.procedures.ke_khai_links import KE_KHAI_LINKS
from app.procedures.registry import get_attach_pipeline, get_pipeline, get_procedure

KEY = "dang-cai-to-chuc-giai-thi-dau-vo-dich-tung-mon-the-thao-cap-tinh"
DD_ID = "019090000007"
MST = "4600000007"
TEN_GIAI = "Giải Vô địch Cầu lông tỉnh Mẫu năm 2027 – Tranh Cúp “Mẫu” lần thứ I"


def _facts(**extra) -> list[dict]:
    base = {
        "DonVi_Ten": "Liên đoàn Cầu lông tỉnh Mẫu",
        "DonVi_TruSo": {"tinh": "Tỉnh Thái Nguyên", "xa": "Phường Phan Đình Phùng", "chiTietDuoiXa": "Tầng 2, nhà thi đấu Mẫu"},
        "DonVi_TruSoNguyenVan": "Tầng 2, nhà thi đấu Mẫu, phường Phan Đình Phùng, tỉnh Thái Nguyên",
        "DonVi_DienThoai": "0208 3000 007",
        "DonVi_Email": "lienhe@caulongmau.vn",
        "DaiDien_HoTen": "Trần Văn Mẫu",
        "DaiDien_DienThoai": "0912 000 007",
        "DaiDien_Email": "tranvanmau@caulongmau.vn",
        "TenGiai": TEN_GIAI + ".",
        "ThoiGian_TuNgay": "06/3/2027",
        "ThoiGian_DenNgay": "ngày 27/3/2027",
        "KinhGui": "Chủ tịch Ủy ban nhân dân tỉnh Thái Nguyên; Sở Văn hóa, Thể thao và Du lịch tỉnh Thái Nguyên",
    }
    base.update(extra)
    return [{"name": k, "value": v} for k, v in base.items() if v is not None]


def _ctx(identity=DD_ID, name="TRẦN VĂN MẪU") -> dict:
    return {"formContext": {"identityNumber": identity, "applicantFullname": name}}


def _by(fields: list[dict]) -> dict:
    return {(f["section"], f["name"]): f["value"] for f in fields}


def test_ui_fields_khong_trung_va_bo_o_cong_khoa():
    keys = [(s, l) for s, l, *_ in UI_FIELDS]
    assert len(keys) == len(set(keys))
    labels = [l for _s, l, *_ in UI_FIELDS]
    assert "Tên người nộp / Tên đơn vị" not in labels
    assert not any("tư vấn" in l for l in labels)  # mapping: để trống
    assert (S_UQ, "Ngày sinh") not in keys and (S_UQ, "Ngày cấp") not in keys  # bên ủy quyền là đơn vị


def test_ho_so_mau_nguoi_dai_dien_nop_thay_don_vi():
    fields, warnings = mapper.enrich(_facts(), _ctx())
    got = _by(fields)
    assert got[(S_CHUNG, LABEL_GHI_CHU)] == (
        f"Liên đoàn Cầu lông tỉnh Mẫu nộp hồ sơ đề nghị đăng cai {TEN_GIAI}; thời gian dự kiến từ ngày 06/3/2027 đến ngày "
        "27/3/2027; hồ sơ gồm: Đơn xin đăng cai tổ chức giải thi đấu, Điều lệ giải, Chương trình thi đấu (mỗi loại 01 bản "
        "chính)."
    )
    assert got[(S_CHUNG, LABEL_SO_LUONG)] == "1"
    # Không có CCCD → không có ngày sinh / ngày cấp; địa chỉ theo trụ sở đơn vị.
    assert (S_NOP, "Ngày sinh") not in got and (S_NOP, "Ngày cấp") not in got
    assert got[(S_NOP, "Địa chỉ hành chính")] == "Phường Phan Đình Phùng, Tỉnh Thái Nguyên"
    assert got[(S_NOP, "Địa chỉ chi tiết")] == "Tầng 2, nhà thi đấu Mẫu"
    assert got[(S_NOP, "Số điện thoại")] == "0912000007"
    assert got[(S_NOP, "Email")] == "tranvanmau@caulongmau.vn"
    assert any("theo trụ sở đơn vị" in w for w in warnings)

    names = [f["name"] for f in fields]
    assert names.index(UY_QUYEN_CHECKBOX) < names.index("Tên người / Tên đơn vị ủy quyền")
    assert got[(S_UQ, "Tên người / Tên đơn vị ủy quyền")] == "Liên đoàn Cầu lông tỉnh Mẫu"
    assert (S_UQ, "CMND/Hộ chiếu/MST Doanh nghiệp") not in got  # hồ sơ không ghi MST
    assert (S_UQ, "Số điện thoại") not in got  # số máy bàn không vào ô số điện thoại
    assert got[(S_UQ, "Email")] == "lienhe@caulongmau.vn"
    assert got[(S_UQ, "Địa chỉ hành chính")] == "Phường Phan Đình Phùng, Tỉnh Thái Nguyên"
    assert got[(S_UQ, "Địa chỉ chi tiết")] == "Tầng 2, nhà thi đấu Mẫu"
    assert any("không ghi mã số thuế" in w for w in warnings)

    # Biên lai thiếu MST → không điền ô nào.
    assert not any(f["section"] == S_BL for f in fields)
    assert any("Thông tin biên lai" in w and "MST/Số CCCD" in w for w in warnings)
    assert any("Thái Nguyên" in w and "Cơ quan giải quyết" in w for w in warnings)
    assert any("ô cam kết" in w for w in warnings)
    assert not any("chỉ nhận số DI ĐỘNG" in w for w in warnings)


def test_co_ma_so_thue_thi_dien_bien_lai_du_5_o():
    fields, _ = mapper.enrich(_facts(DonVi_MaSo=MST), _ctx())
    got = _by(fields)
    assert got[(S_UQ, "CMND/Hộ chiếu/MST Doanh nghiệp")] == MST
    assert got[(S_BL, "Tên khách hàng/đơn vị")] == "Liên đoàn Cầu lông tỉnh Mẫu"
    assert got[(S_BL, "MST/Số CCCD")] == MST
    assert got[(S_BL, "Địa chỉ")] == "Tầng 2, nhà thi đấu Mẫu, phường Phan Đình Phùng, tỉnh Thái Nguyên"
    assert got[(S_BL, "Số điện thoại")] == "02083000007"
    assert got[(S_BL, "Email")] == "lienhe@caulongmau.vn"


def test_cccd_cua_nguoi_nop_dien_ngay_sinh_va_dia_chi_theo_the():
    fields, warnings = mapper.enrich(_facts(
        Cccd_HoTen="TRẦN VĂN MẪU", Cccd_SoDinhDanh=DD_ID, Cccd_NgaySinh="12/05/1988", Cccd_NgayCap="15/08/2021",
        Cccd_NoiCap="CỤC TRƯỞNG CỤC CẢNH SÁT QUẢN LÝ HÀNH CHÍNH VỀ TRẬT TỰ XÃ HỘI",
        Cccd_NoiCuTru={"tinh": "Tỉnh Thái Nguyên", "xa": "Phường Phan Đình Phùng", "chiTietDuoiXa": "số nhà 1, tổ 1"},
    ), _ctx())
    got = _by(fields)
    assert got[(S_NOP, "Ngày sinh")] == "12/05/1988" and got[(S_NOP, "Ngày cấp")] == "15/08/2021"
    assert "Cảnh sát quản lý hành chính" in got[(S_NOP, "Nơi cấp")]
    assert got[(S_NOP, "Địa chỉ chi tiết")] == "Số nhà 1, tổ 1"
    assert got[(S_NOP, "Số điện thoại")] == "0912000007"
    assert not any("theo trụ sở đơn vị" in w for w in warnings)


def test_khong_co_moc_tai_khoan_theo_gia_dinh_mapping():
    fields, warnings = mapper.enrich(_facts(), {})
    assert _by(fields)[(S_NOP, "Số điện thoại")] == "0912000007"
    assert any("Chưa đọc được tài khoản" in w for w in warnings)


def test_nguoi_nop_la_nguoi_khac_khong_lay_lien_he_nguoi_dai_dien():
    fields, warnings = mapper.enrich(_facts(), _ctx(identity="001090000088", name="HOÀNG VĂN NỘP"))
    got = _by(fields)
    assert (S_NOP, "Số điện thoại") not in got
    assert got[(S_NOP, "Email")] == "lienhe@caulongmau.vn"  # email đơn vị
    assert any("chỉ nhận số DI ĐỘNG" in w for w in warnings)
    assert UY_QUYEN_CHECKBOX in [f["name"] for f in fields]


def test_khong_tich_uy_quyen_khi_dang_nhap_tai_khoan_don_vi():
    fields, _ = mapper.enrich(_facts(DonVi_MaSo=MST), _ctx(identity=MST, name="LIÊN ĐOÀN CẦU LÔNG TỈNH MẪU"))
    assert UY_QUYEN_CHECKBOX not in [f["name"] for f in fields]


def test_thieu_ten_giai_khong_dien_ghi_chu():
    fields, warnings = mapper.enrich(_facts(TenGiai=None), _ctx())
    assert (S_CHUNG, LABEL_GHI_CHU) not in _by(fields)
    assert any("tên giải thi đấu" in w for w in warnings)


def test_prompt_va_schema():
    assert {"DonVi_Ten", "DonVi_TruSo", "DaiDien_HoTen", "DaiDien_DienThoai", "TenGiai", "ThoiGian_TuNgay"} <= ALLOWED
    assert "NGƯỜI ĐẠI DIỆN" in EXTRA_RULES and "Tranh Cúp" in EXTRA_RULES


_TEXTS = {
    "don.pdf": "LIÊN ĐOÀN CẦU LÔNG TỈNH MẪU Số: 01/ĐN ĐƠN XIN ĐĂNG CAI TỔ CHỨC GIẢI THI ĐẤU Kính gửi … III. HỒ SƠ KÈM "
               "THEO 1. Điều lệ Giải …: 01 bản chính; 2. Chương trình thi đấu Giải …: 01 bản chính.",
    "dieu-le.pdf": "LIÊN ĐOÀN CẦU LÔNG TỈNH MẪU\nĐIỀU LỆ\nGiải Vô địch Cầu lông tỉnh Mẫu năm 2027\nChương I QUY ĐỊNH CHUNG",
    "ct.pdf": "LIÊN ĐOÀN CẦU LÔNG TỈNH MẪU\nCHƯƠNG TRÌNH THI ĐẤU\nGiải Vô địch Cầu lông … II. CÁC HOẠT ĐỘNG CỦA GIẢI "
              "Thông báo Điều lệ, nhận hồ sơ đăng ký",
    "chi-tiet.pdf": "CHI TIẾT THỦ TỤC HÀNH CHÍNH Mã thủ tục 1.001782",
    "gop.pdf": "ĐƠN XIN ĐĂNG CAI TỔ CHỨC GIẢI THI ĐẤU … III. HỒ SƠ KÈM THEO 1. Điều lệ Giải …\nĐIỀU LỆ\nGiải Vô địch … "
               "Chương I …\nCHƯƠNG TRÌNH THI ĐẤU\nGiải Vô địch …",
}


def _files(names: list[str]) -> list[dict]:
    return [{"name": n, "type": "application/pdf",
             "dataUrl": "data:application/pdf;base64," + base64.b64encode(n.encode()).decode()} for n in names]


def _rows(attachments: list[dict]) -> dict[int, list[str]]:
    rows: dict[int, list[str]] = {}
    for item in attachments:
        rows.setdefault(item["slotIndex"], []).append(item["fileName"])
    return rows


def test_bang_3_dong_ban_chinh_theo_anh_xa():
    assert planner.SLOT_TEXTS[0] == "Điều lệ giải thể thao"
    assert planner.SLOT_TEXTS[1].startswith("Đơn xin đăng cai tổ chức, trong đó nêu rõ tên giải thi đấu")
    assert planner.SLOT_TEXTS[2] == "Chương trình thi đấu"
    assert set(planner.ROW_LOAI_BAN.values()) == {"Bản chính"}


def test_moi_tep_mot_dong_theo_tieu_de_ocr():
    names = ["don.pdf", "dieu-le.pdf", "ct.pdf", "chi-tiet.pdf"]
    attachments, warnings, classified = planner.build_plan_items(
        _files(names), {i: _TEXTS[n] for i, n in enumerate(names)})
    assert _rows(attachments) == {1: ["don.pdf"], 0: ["dieu-le.pdf"], 2: ["ct.pdf"]}
    assert [c["docType"] for c in classified[:3]] == ["don_dang_cai", "dieu_le", "chuong_trinh_thi_dau"]
    assert any("Không đính 'chi-tiet.pdf'" in w for w in warnings)
    assert not any("Thiếu" in w or "đính chung" in w for w in warnings)
    AttachmentPlanResp(attachments=attachments)


def test_ocr_rong_theo_ten_tep_mapping():
    files = _files(["1_Don_xin_dang_cai_to_chuc_giai_thi_dau.pdf", "2_Dieu_le_giai_Cau_long_2027.pdf",
                    "3_Chuong_trinh_thi_dau.pdf"])
    attachments, warnings, classified = planner.build_plan_items(files, {})
    assert [c["source"] for c in classified] == ["filename"] * 3
    assert _rows(attachments) == {1: [files[0]["name"]], 0: [files[1]["name"]], 2: [files[2]["name"]]}
    assert [a["documentName"] for a in attachments] == [
        "Đơn xin đăng cai tổ chức giải thi đấu", "Điều lệ giải thể thao", "Chương trình thi đấu"]
    assert not any("Thiếu" in w for w in warnings)


def test_mot_tep_gop_ca_3_giay_dinh_chung_ca_3_dong():
    # Ảnh ánh xạ: một tệp 12 trang (Đơn 1–4, Điều lệ 5–9, Chương trình 10–12) đính chung vào cả 3 dòng.
    attachments, warnings, _ = planner.build_plan_items(_files(["gop.pdf"]), {0: _TEXTS["gop.pdf"]})
    assert _rows(attachments) == {1: ["gop.pdf"], 0: ["gop.pdf"], 2: ["gop.pdf"]}
    assert sum("đính chung" in w for w in warnings) == 2
    assert not any("Thiếu" in w for w in warnings)
    # LLM trả alsoTypes cho cùng tệp → cùng kết quả.
    attachments, _, _ = planner.build_plan_items(
        _files(["gop.pdf"]), {}, {0: ("don_dang_cai", ["dieu_le", "chuong_trinh_thi_dau"])})
    assert _rows(attachments) == {1: ["gop.pdf"], 0: ["gop.pdf"], 2: ["gop.pdf"]}
    # LLM chỉ đọc 14.000 ký tự đầu nên bỏ sót giấy cuối → tiêu đề IN HOA trên toàn bộ chữ OCR vẫn lấp dòng đó.
    attachments, _, _ = planner.build_plan_items(
        _files(["gop.pdf"]), {0: _TEXTS["gop.pdf"]}, {0: ("don_dang_cai", ["dieu_le"])})
    assert _rows(attachments) == {1: ["gop.pdf"], 0: ["gop.pdf"], 2: ["gop.pdf"]}
    # Đơn chỉ NHẮC Điều lệ / Chương trình ở mục "Hồ sơ kèm theo" → không lấp dòng 1, 3.
    attachments, warnings, _ = planner.build_plan_items(_files(["don.pdf"]), {0: _TEXTS["don.pdf"]})
    assert _rows(attachments) == {1: ["don.pdf"]}
    assert any("Thiếu Điều lệ" in w for w in warnings) and any("Thiếu Chương trình" in w for w in warnings)
    # Dòng đã có tệp riêng thì tệp gộp không đính chồng.
    attachments, _, _ = planner.build_plan_items(
        _files(["gop.pdf", "ct.pdf"]), {}, {0: ("don_dang_cai", ["dieu_le", "chuong_trinh_thi_dau"]),
                                            1: ("chuong_trinh_thi_dau", [])})
    assert _rows(attachments) == {1: ["gop.pdf"], 0: ["gop.pdf"], 2: ["ct.pdf"]}


def test_cccd_va_giay_ngoai_danh_muc_vao_dong_don():
    attachments, warnings, _ = planner.build_plan_items(
        _files(["a.pdf", "b.pdf"]), {}, {0: ("other", []), 1: ("cccd", [])}, {0: "Quyết định thành lập"})
    by_row = {(i["fileName"], i["slotIndex"], i["documentName"]) for i in attachments}
    assert ("a.pdf", 1, "Quyết định thành lập") in by_row and ("b.pdf", 1, "Căn cước công dân") in by_row
    assert any("không thuộc 3 thành phần" in w for w in warnings)
    assert any("Thiếu Đơn xin đăng cai" in w for w in warnings)  # giấy ngoài danh mục / CCCD không thay Đơn


def test_registry_va_ke_khai_links_cung_key():
    procedure = get_procedure(KEY)
    assert procedure["detect"]["urlIncludes"] == ["matthc=1.001782"]
    assert procedure["hasAttachmentStep"] is True and procedure["supportsSplitDocuments"] is True
    assert procedure["collectFormContext"] is True
    assert callable(get_pipeline(KEY)) and callable(get_attach_pipeline(KEY))
    link = next(item for item in KE_KHAI_LINKS if item["key"] == KEY)
    assert link["code"] == "1.001782" and link["selectSo"] is True and link["needsAgencySelect"] is True


def test_tro_ly_cung_key_tich_so_va_dung_pipeline_loi():
    from app.channels.handfree import procedure_registry as handfree
    from app.channels.handfree.chat.procedure_picker.prompt import PROCEDURE_HINTS
    from app.channels.handfree.chat.script_mong import PROCEDURE_HMONG

    procedure = handfree.get_procedure(KEY)
    assert "provinceOnly" not in procedure  # mặc định toàn quốc
    assert handfree._HOAN_THIEN_THEO_TINH[KEY] is handfree._TAT_CA
    # Nộp về Sở VHTTDL: DVCQG chọn Tỉnh, tích "Sở", bấm kết quả đầu tiên.
    assert procedure["agencyProvinceOnly"] is True and procedure["agencySoFirst"] is True
    assert procedure["agencyDeptLabel"] == "Sở Văn hóa, Thể thao và Du lịch"
    assert procedure["supportsSplitDocuments"] is True
    assert procedure["keKhaiUrl"] == next(item["url"] for item in KE_KHAI_LINKS if item["key"] == KEY)
    assert procedure["detect"]["urlIncludes"][1] in procedure["keKhaiUrl"]
    assert handfree.get_pipeline(KEY) is get_pipeline(KEY)
    assert handfree.get_attach_pipeline(KEY) is get_attach_pipeline(KEY)
    assert PROCEDURE_HMONG[KEY] and PROCEDURE_HINTS[KEY]
