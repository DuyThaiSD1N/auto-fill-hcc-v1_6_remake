"""Cấp lại giấy phép khai thác khoáng sản thuộc thẩm quyền của Chủ tịch UBND cấp tỉnh (Bộ Công Thương, 1.116659).

Field-key theo file mapping người dùng gửi 11/12/2026; bảng đính kèm 4 dòng theo ảnh ánh xạ. Dữ liệu dưới đây là số bịa.
Ca tách giấy tờ (bật / tắt / chia lỗi) nằm chung ở test_xay_dung_cong_thuong_tach_giay_to.py.
"""

import pytest

from app.pipelines.cap_lai_giay_phep_khai_thac_khoang_san.attach.dinh_kem_khong_tach import planner
from app.pipelines.cap_lai_giay_phep_khai_thac_khoang_san.process import mapper
from app.pipelines.cap_lai_giay_phep_khai_thac_khoang_san.process.prompt import EXTRA_RULES
from app.pipelines.cap_lai_giay_phep_khai_thac_khoang_san.process.schema import ALLOWED, UI_COMP_BY_NAME
from app.procedures.registry import get_attach_pipeline, get_pipeline, get_procedure

KEY = "cap-lai-giay-phep-khai-thac-khoang-san"
_ACCOUNT = {"formContext": {"applicantFullname": "Nguyễn Văn A", "applicantIdentityNumber": "001099000001"}}


def _van_ban(**over):
    return {
        "DeNghi_DoiTuong": "Tổ chức",
        "DeNghi_Ten": "Công ty Cổ phần Khoáng sản Mẫu",
        "DeNghi_DiaChi": {
            "tinh": "Tỉnh Thái Nguyên", "xa": "Phường Phan Đình Phùng", "diaChi": "Số 1, đường Mẫu",
            "fullText": "Số 1, đường Mẫu, phường Phan Đình Phùng, tỉnh Thái Nguyên",
        },
        "DeNghi_DienThoai": "0208 3 000 001",
        "DeNghi_Fax": "0208 3 000 002",
        "DeNghi_Email": "lienhe@mau.vn",
        "DeNghi_SoDKDN": "0100000001",
        "DeNghi_NgayCapDKDN": "12/03/2012",
        "DeNghi_NoiCapDKDN": "Phòng Đăng ký kinh doanh – Sở Kế hoạch và Đầu tư tỉnh Thái Nguyên",
        "DeNghi_NguoiKy": "Trần Văn B",
        "VanBan_DiaDanh": "Thái Nguyên",
        "VanBan_NgayLap": "11/12/2026",
        "KhoangSan_Ten": "đá vôi làm vật liệu xây dựng thông thường",
        "KhoangSan_KhuVuc": "mỏ đá vôi Mẫu",
        "KhoangSan_DiaBan": {"tinh": "Tỉnh Thái Nguyên", "xa": "Xã Phú Lạc"},
        "GiayPhep_So": "100/GP-UBND",
        "GiayPhep_Ngay": "25/11/2016",
        "TruLuong_CongNhan": "2.465.000 m³",
        "TruLuong_DaKhaiThac": "1.376.000 m³",
        "TruLuong_ConLai": "1.089.000 m³",
        "TruLuong_DuocPhep": "1.034.550 m³",
        "PhuongPhap": "lộ thiên",
        "CongSuat": "110.000 m³/năm",
        "DienTich": "11,34 ha",
        "MucSau_Tu": "+291",
        "MucSau_Den": "+130",
        "ThoiHan": "10 năm",
        "ThoiGianXDCB": "06 tháng",
        "LyDoCapDoi": "Không áp dụng",
        "ThoiGianGiaHan": "Không đề nghị gia hạn",
        "LyDoGiaHan": "Giấy phép đã hết thời hạn khai thác.",
        **over,
    }


def _cccd(**over):
    return {
        "NguoiNop_HoTen": "NGUYỄN VĂN A",
        "NguoiNop_SoDinhDanh": "001099000001",
        "NguoiNop_NgaySinh": "01/02/1990",
        "NguoiNop_GioiTinh": "Nam",
        "NguoiNop_NgayCap": "03/04/2022",
        "NguoiNop_NoiCap": "Cục trưởng Cục Cảnh sát quản lý hành chính về trật tự xã hội",
        "NguoiNop_NoiCuTru": {"tinh": "Tỉnh Thái Nguyên", "xa": "Phường Phan Đình Phùng", "diaChi": "Tổ 1"},
        **over,
    }


def _run(values, options=None):
    fields, warnings = mapper.enrich([{"name": k, "value": v} for k, v in values.items()], options)
    by_key = {(f["name"], f.get("occurrence")): f for f in fields}
    return by_key, warnings


def _v(fields, name, occurrence=None):
    return fields[(name, occurrence)]["value"]


def test_registry_detect_theo_ma_ten_va_host():
    proc = get_procedure(KEY)
    assert proc["detect"]["urlScope"] == ["dichvucong-tthc.moit.gov.vn"]
    assert proc["detect"]["textIncludes"][0] == "1.116659"
    assert proc["hasAttachmentStep"] is True and proc["supportsSplitDocuments"] is True
    assert proc["collectFormContext"] is True
    assert get_pipeline(KEY) is not None and get_attach_pipeline(KEY) is not None


def test_schema_prompt_khong_tra_field_ui():
    assert all(not name.startswith("data[") for name in ALLOWED)
    assert "KHÔNG trả field UI" in EXTRA_RULES and "Mẫu 03 là nguồn chính" in EXTRA_RULES


@pytest.mark.parametrize("raw, expected", [
    ("2.465.000 m³", ("2465000", "m³")),
    ("1.034.550 m3 (đá vôi nguyên khối)", ("1034550", "m³")),
    ("250.000 tấn", ("250000", "tấn")),
    ("11,34 ha (113.350 m²)", ("11.34", "ha")),
    ("0,5 km2", ("0.5", "km²")),
    ("06 tháng", ("6", "tháng")),
    ("10 năm", ("10", "năm")),
])
def test_doi_so_luong_ve_o_number_va_don_vi(raw, expected):
    table = mapper._AREA_UNITS if "ha" in raw or "km" in raw else (
        mapper._TIME_UNITS if "năm" in raw or "tháng" in raw else mapper._VOLUME_UNITS)
    assert mapper._quantity(raw, table) == expected


def test_to_khai_to_chuc_du_cac_phan():
    fields, warnings = _run(_van_ban())
    # Phần III: occurrence 1 cho key trùng với khối tài khoản.
    assert _v(fields, "data[chonDoiTuong]", 1) == "Tổ chức"
    assert ("data[chonDoiTuong]", 0) not in fields, "ô Đối tượng của tài khoản khoá theo đăng nhập"
    assert _v(fields, "data[organization]") == "CÔNG TY CỔ PHẦN KHOÁNG SẢN MẪU"
    assert _v(fields, "data[giayPhep]") == "0100000001"
    assert _v(fields, "data[ngayCap]") == "12/03/2012"
    assert _v(fields, "data[address]", 1) == "Số 1, đường Mẫu, phường Phan Đình Phùng, tỉnh Thái Nguyên"
    assert _v(fields, "data[phoneNumber]", 1) == "02083000001"
    assert _v(fields, "data[fax]") == "02083000002"
    assert ("data[fullname]", 1) not in fields, "panel Cá nhân ẩn khi chọn Tổ chức"
    assert _v(fields, "data[diaD]") == "Thái Nguyên" and _v(fields, "data[NgayLD]") == "11/12/2026"
    # Phần IV.
    assert _v(fields, "data[tenKS]") == "Đá vôi làm vật liệu xây dựng thông thường"
    assert _v(fields, "data[taiKT]") == "Mỏ đá vôi Mẫu"
    assert _v(fields, "data[province1]") == "Thái Nguyên" and _v(fields, "data[district1]") == "Phú Lạc"
    assert _v(fields, "data[soGP]") == "100/GP-UBND" and _v(fields, "data[ngayGP]") == "25/11/2016"
    assert (_v(fields, "data[trLKS]"), _v(fields, "data[dVi]")) == ("2465000", "m³")
    assert (_v(fields, "data[khLuong1]"), _v(fields, "data[dViT1]")) == ("1376000", "m³")
    assert (_v(fields, "data[khLuong2]"), _v(fields, "data[dViT2]")) == ("1089000", "m³")
    assert (_v(fields, "data[khLuong3]"), _v(fields, "data[dViT3]")) == ("1034550", "m³")
    assert (_v(fields, "data[khLuong4]"), _v(fields, "data[dViT4]")) == ("110000", "m³/năm")
    assert (_v(fields, "data[dTichKT]"), _v(fields, "data[dViT5]")) == ("11.34", "ha")
    assert (_v(fields, "data[tuCS]"), _v(fields, "data[denCS]")) == ("291", "130")
    assert (_v(fields, "data[thGiKT]"), _v(fields, "data[dViKT]")) == ("10", "năm")
    assert (_v(fields, "data[thGianXD]"), _v(fields, "data[dViXD]")) == ("6", "tháng")
    assert _v(fields, "data[phPKT]") == "Lộ thiên"
    assert _v(fields, "data[lyDoGH]") == "Giấy phép đã hết thời hạn khai thác."
    # Phần V.
    assert _v(fields, "data[hoTenNguoiKy]") == "Trần Văn B"
    assert not [w for w in warnings if "khớp" not in w and "tài khoản" not in w]
    assert all(name in UI_COMP_BY_NAME for name, _ in fields)


def test_noi_dung_yeu_cau_ghep_giay_phep_cu_va_khu_vuc():
    fields, _ = _run(_van_ban())
    request = fields[("data[noidungyeucaugiaiquyet]", None)]
    assert request["value"] == (
        "Đề nghị cấp lại Giấy phép khai thác khoáng sản số 100/GP-UBND ngày 25/11/2016 khai thác đá vôi làm vật liệu xây "
        "dựng thông thường tại mỏ đá vôi Mẫu, xã Phú Lạc, tỉnh Thái Nguyên (Văn bản đề nghị ngày 11/12/2026)"
    )
    assert "default" not in request


def test_chu_ho_so_la_to_chuc_xoa_cccd_cong_do_san():
    fields, _ = _run({**_van_ban(), **_cccd()}, _ACCOUNT)
    assert _v(fields, "data[isOwnerDossier]") is False
    assert _v(fields, "data[ownerFullname]") == "CÔNG TY CỔ PHẦN KHOÁNG SẢN MẪU"
    assert _v(fields, "data[ownerIdentityNumber]") == ""
    assert _v(fields, "data[ownertaxCode]") == "0100000001"
    assert _v(fields, "data[ownerPhoneNumber]") == "02083000001"
    assert _v(fields, "data[ownerAddress]") == "Số 1, đường Mẫu, phường Phan Đình Phùng, tỉnh Thái Nguyên"


def test_khoi_tai_khoan_tu_cccd_khop_dang_nhap():
    fields, _ = _run({**_van_ban(), **_cccd()}, _ACCOUNT)
    assert _v(fields, "data[fullname]", 0) == "NGUYỄN VĂN A"
    assert _v(fields, "data[identityNumber]") == "001099000001"
    assert _v(fields, "data[identityDate]") == "03/04/2022" and _v(fields, "data[birthday]") == "01/02/1990"
    assert _v(fields, "data[gender]") == "Nam"
    assert "Cục Cảnh sát" in _v(fields, "data[idIssuePlace]")
    assert _v(fields, "data[province]", 0) == "Thái Nguyên" and _v(fields, "data[district]") == "Phan Đình Phùng"
    assert _v(fields, "data[address]", 0) == "Tổ 1"
    # Điện thoại / email tài khoản = đầu mối liên hệ hồ sơ → của tổ chức (file mapping).
    assert _v(fields, "data[phoneNumber]", 0) == "02083000001" and _v(fields, "data[email]") == "lienhe@mau.vn"


@pytest.mark.parametrize("options, warn", [
    (_ACCOUNT, "không khớp tài khoản"),
    (None, "Chưa đọc được tài khoản"),
])
def test_cccd_khong_khop_hoac_thieu_moc_thi_khong_dien_nhan_than_tai_khoan(options, warn):
    values = {**_van_ban(), **_cccd(NguoiNop_SoDinhDanh="001099000009")} if options else {**_van_ban(), **_cccd()}
    fields, warnings = _run(values, options)
    assert ("data[fullname]", 0) not in fields and ("data[identityNumber]", None) not in fields
    assert any(warn in w for w in warnings)
    assert _v(fields, "data[phoneNumber]", 0) == "02083000001", "SĐT đầu mối vẫn điền theo tổ chức"


def test_ca_nhan_de_nghi_dien_panel_ca_nhan():
    values = _van_ban(DeNghi_DoiTuong="", DeNghi_Ten="Nguyễn Văn A", DeNghi_SoDKDN="", DeNghi_NgayCapDKDN="",
                      DeNghi_NoiCapDKDN="")
    fields, _ = _run({**values, **_cccd()}, _ACCOUNT)
    assert _v(fields, "data[chonDoiTuong]", 1) == "Cá nhân"
    assert _v(fields, "data[fullname]", 1) == "NGUYỄN VĂN A"
    assert ("data[organization]", None) not in fields and ("data[ownertaxCode]", None) not in fields
    assert _v(fields, "data[ownerIdentityNumber]") == "001099000001", "cá nhân đề nghị = chủ CCCD → điền số CCCD"


def test_muc_sau_am_khong_dien_va_canh_bao():
    fields, warnings = _run(_van_ban(MucSau_Den="-50"))
    assert ("data[denCS]", None) not in fields
    assert any("số âm" in w for w in warnings)


def test_planner_4_dong_va_dinh_chung():
    files = [{"name": n} for n in ("vb.pdf", "bd.pdf", "kq.pdf", "dtm.pdf", "qd.pdf", "cccd.jpg", "gp.pdf")]
    llm = {0: "van_ban_de_nghi", 1: "ban_do", 2: "bao_cao_ket_qua", 3: "bao_cao_dtm", 4: "phe_duyet_moi_truong",
           5: "cccd", 6: "other"}
    items, warnings, classified = planner.build_plan_items(files, llm, {6: "Giấy phép khai thác khoáng sản"})
    assert [i["fileIndex"] for i in items] == list(range(7))
    assert all(i["target"] == "attp-row" and i["loaiBan"] == "Bản chính" for i in items)
    comp = {i["fileName"]: i["componentName"] for i in items}
    rows = {k: v["componentName"] for k, v in planner._ROWS.items()}
    assert comp["vb.pdf"] == comp["cccd.jpg"] == comp["gp.pdf"] == rows["van_ban_de_nghi"]
    assert comp["bd.pdf"] == rows["ban_do"] and comp["kq.pdf"] == rows["bao_cao_ket_qua"]
    assert comp["dtm.pdf"] == comp["qd.pdf"] == rows["bao_cao_dtm"], "quyết định phê duyệt ĐTM đính chung dòng 4"
    names = {i["fileName"]: i["documentName"] for i in items}
    assert names["gp.pdf"] == "Giấy phép khai thác khoáng sản" and names["cccd.jpg"] == "Căn cước công dân"
    assert all(len(n) <= 45 for n in names.values())
    assert warnings == []
    assert next(c for c in classified if c["fileName"] == "qd.pdf")["routedTo"] == "bao_cao_dtm"


def test_ten_dong_khong_chong_nhau():
    """FE khớp dòng theo substring đã fold: tên dòng này không được nằm trong tên dòng khác."""
    names = [mapper._fold(r["componentName"]) for r in planner._ROWS.values()]
    for a in names:
        assert sum(a in b for b in names) == 1, a


def test_planner_llm_chet_do_tieu_de_tat_dinh():
    files = [{"name": f"{i}.pdf"} for i in range(5)]
    texts = {
        0: "VĂN BẢN ĐỀ NGHỊ CẤP LẠI GIẤY PHÉP KHAI THÁC KHOÁNG SẢN Kính gửi",
        1: "Mẫu số 19 BẢN ĐỒ KHU VỰC KHAI THÁC KHOÁNG SẢN Tỷ lệ 1:5.000",
        2: "BÁO CÁO Kết quả hoạt động khai thác khoáng sản … Bảng 4. Tọa độ … Sơ đồ hiện trạng",
        3: "BÁO CÁO ĐÁNH GIÁ TÁC ĐỘNG MÔI TRƯỜNG của dự án khai thác",
        4: "ảnh chụp không rõ chữ",
    }
    items, warnings, _ = planner.build_plan_items(files, {}, {}, texts)
    assert [i["detectedType"] for i in items] == [
        "van_ban_de_nghi", "ban_do", "bao_cao_ket_qua", "bao_cao_dtm", "other"]
    assert items[4]["componentName"] == planner._ROWS["van_ban_de_nghi"]["componentName"]
    assert warnings == []


def test_planner_thieu_giay_bat_buoc_thi_canh_bao():
    items, warnings, _ = planner.build_plan_items([{"name": "vb.pdf"}], {0: "van_ban_de_nghi"})
    assert len(items) == 1 and len(warnings) == 1
    assert "Bản đồ khu vực khai thác" in warnings[0] and "đánh giá tác động môi trường" in warnings[0]


def test_len_tro_ly_cung_key_va_link_dvcqg_tich_so():
    from app.channels.handfree.chat.field_review import registry as field_review_registry
    from app.channels.handfree.chat.procedure_picker.prompt import PROCEDURE_HINTS
    from app.channels.handfree.chat.script_mong import PROCEDURE_HMONG
    from app.channels.handfree.procedure_registry import PROCEDURES, procedure_code
    from app.dashboard.categories import BY_CODE
    from app.procedures.ke_khai_links import KE_KHAI_LINKS

    uuid = "01a0c31b-462f-72de-b30d-b6db0e19b3d0"
    link = next(item for item in KE_KHAI_LINKS if item["key"] == KEY)
    assert link["code"] == "1.116659" and link["url"].endswith(uuid) and link["selectSo"] is True
    handfree = next(p for p in PROCEDURES if p["key"] == KEY)
    assert handfree["label"] == get_procedure(KEY)["label"] and procedure_code(handfree) == "1.116659"
    assert handfree["keKhaiUrl"] == link["url"] and uuid in handfree["detect"]["urlIncludes"]
    assert handfree["agencyDeptLabel"] == "Sở Công Thương" and handfree["bxdFlow"]["capability"] == "supportsBxdFlowMoit"
    assert handfree["supportsSplitDocuments"] is True and "provinceOnly" not in handfree
    assert field_review_registry.get(KEY)["required"] == ()
    assert PROCEDURE_HMONG[KEY] and PROCEDURE_HINTS[KEY]
    assert BY_CODE["1.116659"] == "cong-thuong"
