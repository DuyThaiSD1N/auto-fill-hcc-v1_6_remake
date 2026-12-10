"""[Bộ VHTTDL] Chấp thuận thay đổi nội dung ghi trong giấy phép xuất bản bản tin (mã 1.009386, QT-90).

Khóa theo file mapping "Mapping QT-90 Thay doi giay phep ban tin - Lai Chau" + ảnh ánh xạ đính kèm:
  - process: "Ghi chú" = tóm tắt mục 3 Văn bản đề nghị + số, ngày giấy phép; khối người nộp lấy từ CCCD của người nộp hoặc
    mục 5 (người chịu trách nhiệm xuất bản mới) khi người đó là chủ tài khoản; số điện thoại (chỉ DI ĐỘNG) + email theo
    mục 5; tổ chức → tích "Thông tin người ủy quyền" (MST, ngày đăng ký lần đầu, trụ sở); biên lai đủ 5 ô mới điền;
  - attach: bảng 3 dòng Bản chính — Văn bản đề nghị / Mẫu trình bày tên gọi bản tin / Tài liệu chứng minh điều kiện (tệp
    gộp danh mục + quyết định + văn bằng đính nguyên vào dòng 3); tách giấy tờ khoá ở test_vhttdl_tach_giay_to.py.

Dữ liệu trong test là PLACEHOLDER, không phải hồ sơ thật.
"""

import base64

from app.attachments.schemas import AttachmentPlanResp
from app.pipelines.chap_thuan_thay_doi_noi_dung_giay_phep_xuat_ban_ban_tin.attach.dinh_kem_khong_tach import planner
from app.pipelines.chap_thuan_thay_doi_noi_dung_giay_phep_xuat_ban_ban_tin.process import mapper
from app.pipelines.chap_thuan_thay_doi_noi_dung_giay_phep_xuat_ban_ban_tin.process.prompt import EXTRA_RULES
from app.pipelines.chap_thuan_thay_doi_noi_dung_giay_phep_xuat_ban_ban_tin.process.schema import (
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

KEY = "chap-thuan-thay-doi-noi-dung-giay-phep-xuat-ban-ban-tin"
TN_ID = "001087000009"
MST = "6200000009"


def _facts(**extra) -> list[dict]:
    base = {
        "ToChuc_Ten": "Công ty Cổ phần Bản tin Mẫu",
        "ToChuc_TruSo": {"tinh": "Tỉnh Lai Châu", "xa": "Phường Tân Phong", "chiTietDuoiXa": "Số 1 đại lộ Mẫu"},
        "ToChuc_TruSoNguyenVan": "Số 1 đại lộ Mẫu, phường Tân Phong, tỉnh Lai Châu",
        "ToChuc_DienThoai": "0213 3000 001",
        "ToChuc_Email": "lienhe@banmau.vn",
        "ToChuc_MaSo": MST,
        "ToChuc_NgayCapLanDau": "18/5/2021",
        "ToChuc_CoQuanCap": "Phòng Đăng ký kinh doanh, Sở Tài chính tỉnh Lai Châu",
        "GiayPhep_So": "01/GP-STTTT",
        "GiayPhep_Ngay": "12/4/2024",
        "NoiDungDeNghi": "Đề nghị chấp thuận thay đổi tên bản tin “TIN CŨ” thành “TIN MỚI” và thay đổi người chịu trách "
                         "nhiệm xuất bản bản tin từ ông Trần Văn Cũ sang ông Nguyễn Văn Mới.",
        "NguoiTN_HoTen": "NGUYỄN VĂN MỚI",
        "NguoiTN_NgaySinh": "14/08/1987",
        "NguoiTN_SoDinhDanh": TN_ID,
        "NguoiTN_NgayCap": "22/12/2021",
        "NguoiTN_NoiCap": "Cục Cảnh sát quản lý hành chính về trật tự xã hội",
        "NguoiTN_NoiCuTru": {"tinh": "Thành phố Hà Nội", "xa": "Phường Hoàn Kiếm", "chiTietDuoiXa": "số 1 phố Mẫu"},
        "NguoiTN_DienThoai": "0912 000 001",
        "NguoiTN_Email": "moi.nv@banmau.vn",
        "KinhGui": "Sở Văn hóa, Thể thao và Du lịch tỉnh Lai Châu",
    }
    base.update(extra)
    return [{"name": k, "value": v} for k, v in base.items() if v is not None]


def _ctx(identity=TN_ID, name="NGUYỄN VĂN MỚI") -> dict:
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
    assert (S_UQ, "Ngày sinh") not in keys  # bên ủy quyền là tổ chức


def test_ho_so_mau_nguoi_chiu_trach_nhiem_moi_nop_thay_to_chuc():
    fields, warnings = mapper.enrich(_facts(), _ctx())
    got = _by(fields)
    assert got[(S_CHUNG, LABEL_GHI_CHU)] == (
        "Đề nghị chấp thuận thay đổi tên bản tin “TIN CŨ” thành “TIN MỚI” và thay đổi người chịu trách nhiệm xuất bản "
        "bản tin từ ông Trần Văn Cũ sang ông Nguyễn Văn Mới (Giấy phép xuất bản bản tin số 01/GP-STTTT ngày 12/04/2024)."
    )
    # Không có CCCD → khối người nộp theo mục 5 (số định danh trùng tài khoản).
    assert got[(S_NOP, "Ngày sinh")] == "14/08/1987"
    assert got[(S_NOP, "Ngày cấp")] == "22/12/2021"
    assert "Cảnh sát quản lý hành chính" in got[(S_NOP, "Nơi cấp")]
    assert got[(S_NOP, "Địa chỉ hành chính")] == "Phường Hoàn Kiếm, Thành phố Hà Nội"
    assert got[(S_NOP, "Địa chỉ chi tiết")] == "Số 1 phố Mẫu"
    assert got[(S_NOP, "Số điện thoại")] == "0912000001"
    assert got[(S_NOP, "Email")] == "moi.nv@banmau.vn"

    names = [f["name"] for f in fields]
    assert names.index(UY_QUYEN_CHECKBOX) < names.index("Tên người / Tên đơn vị ủy quyền")
    assert got[(S_UQ, "Tên người / Tên đơn vị ủy quyền")] == "Công ty Cổ phần Bản tin Mẫu"
    assert got[(S_UQ, "CMND/Hộ chiếu/MST Doanh nghiệp")] == MST
    assert got[(S_UQ, "Ngày cấp")] == "18/05/2021"
    assert got[(S_UQ, "Nơi cấp")] == "Phòng Đăng ký kinh doanh, Sở Tài chính tỉnh Lai Châu"
    assert got[(S_UQ, "Email")] == "lienhe@banmau.vn"
    assert got[(S_UQ, "Địa chỉ hành chính")] == "Phường Tân Phong, Tỉnh Lai Châu"
    assert got[(S_UQ, "Địa chỉ chi tiết")] == "Số 1 đại lộ Mẫu"
    assert (S_UQ, "Số điện thoại") not in got  # số máy bàn không vào ô số điện thoại

    assert got[(S_BL, "Tên khách hàng/đơn vị")] == "Công ty Cổ phần Bản tin Mẫu"
    assert got[(S_BL, "MST/Số CCCD")] == MST
    assert got[(S_BL, "Địa chỉ")] == "Số 1 đại lộ Mẫu, phường Tân Phong, tỉnh Lai Châu"
    assert got[(S_BL, "Số điện thoại")] == "02133000001"
    assert got[(S_BL, "Email")] == "lienhe@banmau.vn"
    assert any("Lai Châu" in w and "Cơ quan giải quyết" in w for w in warnings)
    assert any("ô cam kết" in w for w in warnings)
    assert not any("chỉ nhận số DI ĐỘNG" in w and "người nộp" in w for w in warnings)


def test_ghi_chu_khong_lap_so_giay_phep():
    fields, _ = mapper.enrich(_facts(NoiDungDeNghi="Đề nghị chấp thuận thay đổi khuôn khổ Giấy phép số 01/GP-STTTT."),
                              _ctx())
    assert _by(fields)[(S_CHUNG, LABEL_GHI_CHU)] == "Đề nghị chấp thuận thay đổi khuôn khổ Giấy phép số 01/GP-STTTT."


def test_khong_co_moc_tai_khoan_theo_gia_dinh_mapping():
    fields, warnings = mapper.enrich(_facts(), {})
    got = _by(fields)
    assert got[(S_NOP, "Ngày sinh")] == "14/08/1987" and got[(S_NOP, "Số điện thoại")] == "0912000001"
    assert any("Chưa đọc được tài khoản" in w for w in warnings)


def test_cccd_cua_nguoi_nop_uu_tien_hon_muc_5():
    fields, _ = mapper.enrich(_facts(
        Cccd_HoTen="NGUYỄN VĂN MỚI", Cccd_SoDinhDanh=TN_ID, Cccd_NgaySinh="14/08/1987", Cccd_NgayCap="01/01/2024",
        Cccd_NoiCap="BỘ CÔNG AN",
        Cccd_NoiCuTru={"tinh": "Tỉnh Lai Châu", "xa": "Phường Đoàn Kết", "chiTietDuoiXa": "Tổ 2"},
    ), _ctx())
    got = _by(fields)
    assert got[(S_NOP, "Ngày cấp")] == "01/01/2024"
    assert got[(S_NOP, "Địa chỉ chi tiết")] == "Tổ 2"
    assert got[(S_NOP, "Số điện thoại")] == "0912000001"  # di động vẫn theo mục 5


def test_nguoi_nop_la_nguoi_khac_khong_lay_muc_5():
    fields, warnings = mapper.enrich(_facts(), _ctx(identity="001090000088", name="HOÀNG VĂN NỘP"))
    got = _by(fields)
    assert (S_NOP, "Ngày sinh") not in got and (S_NOP, "Số điện thoại") not in got
    assert got[(S_NOP, "Email")] == "lienhe@banmau.vn"  # không có email riêng → email tổ chức
    assert any("chỉ nhận số DI ĐỘNG" in w for w in warnings)
    assert any("không trùng người chịu trách nhiệm" in w for w in warnings)
    assert UY_QUYEN_CHECKBOX in [f["name"] for f in fields]


def test_khong_tich_uy_quyen_khi_dang_nhap_tai_khoan_to_chuc_hoac_thieu_ma_so():
    fields, _ = mapper.enrich(_facts(), _ctx(identity=MST, name="CÔNG TY CỔ PHẦN BẢN TIN MẪU"))
    assert UY_QUYEN_CHECKBOX not in [f["name"] for f in fields]
    fields, warnings = mapper.enrich(_facts(ToChuc_MaSo=None), _ctx())
    assert UY_QUYEN_CHECKBOX not in [f["name"] for f in fields]
    assert any("Không tích" in w and "mã số doanh nghiệp" in w for w in warnings)
    assert not any(f["section"] == S_BL for f in fields)
    assert any("Thông tin biên lai" in w for w in warnings)


def test_prompt_va_schema():
    assert {"ToChuc_Ten", "ToChuc_MaSo", "NoiDungDeNghi", "GiayPhep_So", "NguoiTN_SoDinhDanh", "NguoiTN_DienThoai"} <= ALLOWED
    assert "đăng ký lần đầu" in EXTRA_RULES and "CŨ" in EXTRA_RULES


_TEXTS = {
    "vb.pdf": "CÔNG TY CỔ PHẦN BẢN TIN MẪU Số: 01/CV-BT V/v đề nghị chấp thuận thay đổi nội dung ghi trong giấy phép xuất "
              "bản bản tin Kính gửi: Sở Văn hóa … 6. Hồ sơ kèm theo - Tài liệu chứng minh đáp ứng điều kiện … - Mẫu "
              "trình bày tên gọi bản tin",
    "mau.pdf": "Số: 02/BT MẪU TRÌNH BÀY TÊN GỌI BẢN TIN (Kèm theo Công văn số 01/CV-BT đề nghị chấp thuận thay đổi nội "
               "dung ghi trong giấy phép xuất bản bản tin) BẢN TIN TIN MỚI",
    "cm.pdf": "Số: 03/BT DANH MỤC TÀI LIỆU CHỨNG MINH ĐÁP ỨNG ĐIỀU KIỆN QUY ĐỊNH TẠI KHOẢN 1 ĐIỀU 14 (Kèm theo Công văn "
              "số 01/CV-BT) … QUYẾT ĐỊNH Về việc giao nhiệm vụ chịu trách nhiệm xuất bản bản tin … BẰNG THẠC SĨ",
    "chi-tiet.pdf": "CHI TIẾT THỦ TỤC HÀNH CHÍNH Mã thủ tục 1.009386",
    "gop.pdf": "V/v đề nghị chấp thuận thay đổi nội dung ghi trong giấy phép xuất bản bản tin … MẪU TRÌNH BÀY TÊN GỌI BẢN "
               "TIN … DANH MỤC TÀI LIỆU CHỨNG MINH",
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
    assert planner.SLOT_TEXTS[0] == "Văn bản đề nghị thay đổi của cơ quan, tổ chức"
    assert planner.SLOT_TEXTS[1].startswith("Mẫu trình bày tên gọi bản tin (bản màu)")
    assert planner.SLOT_TEXTS[2].startswith("Tài liệu chứng minh đáp ứng điều kiện quy định tại khoản 1 Điều 14")
    assert set(planner.ROW_LOAI_BAN.values()) == {"Bản chính"}


def test_moi_tep_mot_dong_theo_tieu_de_ocr():
    names = ["vb.pdf", "mau.pdf", "cm.pdf", "chi-tiet.pdf"]
    attachments, warnings, classified = planner.build_plan_items(
        _files(names), {i: _TEXTS[n] for i, n in enumerate(names)})
    assert _rows(attachments) == {0: ["vb.pdf"], 1: ["mau.pdf"], 2: ["cm.pdf"]}
    assert [c["docType"] for c in classified[:3]] == ["van_ban_de_nghi", "mau_trinh_bay", "chung_minh_dieu_kien"]
    assert any("Không đính 'chi-tiet.pdf'" in w for w in warnings)
    assert not any("Thiếu" in w or "đính chung" in w for w in warnings)
    AttachmentPlanResp(attachments=attachments)


def test_ocr_rong_theo_ten_tep_mapping():
    files = _files(["Van ban de nghi thay doi giay phep ban tin.pdf",
                    "Mau trinh bay ten goi ban tin - TIN MOI.pdf",
                    "Tai lieu chung minh dieu kien - Nguyen Van Moi.pdf"])
    attachments, warnings, classified = planner.build_plan_items(files, {})
    assert [c["source"] for c in classified] == ["filename"] * 3
    assert _rows(attachments) == {0: [files[0]["name"]], 1: [files[1]["name"]], 2: [files[2]["name"]]}
    assert [a["documentName"] for a in attachments] == [
        "Văn bản đề nghị thay đổi", "Mẫu trình bày tên gọi bản tin", "Tài liệu chứng minh điều kiện"]
    assert not any("Thiếu" in w for w in warnings)


def test_van_ban_gop_ca_bo_ho_so_dinh_them_cac_dong_con_trong():
    attachments, warnings, _ = planner.build_plan_items(_files(["gop.pdf"]), {0: _TEXTS["gop.pdf"]})
    assert _rows(attachments) == {0: ["gop.pdf"], 1: ["gop.pdf"], 2: ["gop.pdf"]}
    assert sum("đính chung" in w for w in warnings) == 2
    # Văn bản chỉ NHẮC thành phần khác ở mục "Hồ sơ kèm theo" → không lấp dòng 2, 3.
    attachments, warnings, _ = planner.build_plan_items(_files(["vb.pdf"]), {0: _TEXTS["vb.pdf"]})
    assert _rows(attachments) == {0: ["vb.pdf"]}
    assert any("Thiếu Mẫu trình bày" in w for w in warnings) and any("Thiếu Tài liệu chứng minh" in w for w in warnings)
    # Dòng đã có tệp riêng thì tệp gộp không đính chồng.
    attachments, _, _ = planner.build_plan_items(
        _files(["gop.pdf", "mau.pdf"]), {}, {0: ("van_ban_de_nghi", ["mau_trinh_bay", "chung_minh_dieu_kien"]),
                                             1: ("mau_trinh_bay", [])})
    assert _rows(attachments) == {0: ["gop.pdf"], 2: ["gop.pdf"], 1: ["mau.pdf"]}


def test_cccd_vao_dong_3_giay_ngoai_danh_muc_vao_dong_1():
    attachments, warnings, _ = planner.build_plan_items(
        _files(["a.pdf", "b.pdf"]), {}, {0: ("other", []), 1: ("cccd", [])}, {0: "Giấy ủy quyền"})
    by_row = {(i["fileName"], i["slotIndex"], i["documentName"]) for i in attachments}
    assert ("a.pdf", 0, "Giấy ủy quyền") in by_row and ("b.pdf", 2, "Căn cước công dân") in by_row
    assert any("không thuộc 3 thành phần" in w for w in warnings)
    assert any("Thiếu Văn bản đề nghị" in w for w in warnings)  # giấy ngoài danh mục không thay Văn bản


def test_registry_va_ke_khai_links_cung_key():
    procedure = get_procedure(KEY)
    assert procedure["detect"]["urlIncludes"] == ["matthc=1.009386"]
    assert procedure["hasAttachmentStep"] is True and procedure["supportsSplitDocuments"] is True
    assert procedure["collectFormContext"] is True
    assert callable(get_pipeline(KEY)) and callable(get_attach_pipeline(KEY))
    link = next(item for item in KE_KHAI_LINKS if item["key"] == KEY)
    assert link["code"] == "1.009386" and link["selectSo"] is True and link["needsAgencySelect"] is True


def test_tro_ly_cung_key_va_dung_pipeline_loi():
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
