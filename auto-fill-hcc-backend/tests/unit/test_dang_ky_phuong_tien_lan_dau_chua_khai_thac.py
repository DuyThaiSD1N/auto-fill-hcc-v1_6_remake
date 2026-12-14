"""1.004088 Đăng ký phương tiện lần đầu đối với phương tiện chưa khai thác trên đường thủy nội địa (cổng Bộ Xây dựng
dvc.moc.gov.vn, Form.io hai form: Phần I người nộp = occurrence 0, eForm Đơn = occurrence 1).

Dữ liệu dưới đây là bịa. Ca tách giấy tờ (bật tách chia đúng dòng không sót trang, tắt tách đính nguyên tệp, chia lỗi
quay về không tách) chạy chung ở ``tests/unit/test_xay_dung_cong_thuong_tach_giay_to.py``.
"""

import asyncio

from app.pipelines.dang_ky_phuong_tien_lan_dau_chua_khai_thac import attach
from app.pipelines.dang_ky_phuong_tien_lan_dau_chua_khai_thac.attach import planner as dispatcher
from app.pipelines.dang_ky_phuong_tien_lan_dau_chua_khai_thac.attach.dinh_kem_khong_tach import planner
from app.pipelines.dang_ky_phuong_tien_lan_dau_chua_khai_thac.process import mapper, runner
from app.pipelines.dang_ky_phuong_tien_lan_dau_chua_khai_thac.process.schema import ALLOWED, COMPACT_COMP_BY_NAME
from app.procedures.ke_khai_links import KE_KHAI_LINKS
from app.procedures.registry import get_attach_pipeline, get_pipeline, get_procedure

_KEY = "dang-ky-phuong-tien-lan-dau-chua-khai-thac"
_KHAC = {"formContext": {"applicantFullname": "LÊ VĂN KHÁC", "applicantIdentityNumber": "034199999999"}}

_CA_NHAN = {
    "ChuPT_LoaiDoiTuong": "Cá nhân", "ChuPT_Ten": "TRẦN VĂN BÌNH",
    "ChuPT_DaiDienDongSoHuu": "Không có (chủ sở hữu duy nhất)",
    "ChuPT_TruSo": {"tinh": "Tỉnh Hưng Yên", "xa": "Xã Hòa Bình", "chiTietDuoiXa": "Thôn Đông"},
    "ChuPT_DienThoai": "0912 000 111", "ChuPT_Email": "binh@example.com",
    "NguoiDeNghi_HoTen": "TRẦN VĂN BÌNH", "NguoiDeNghi_SoDinhDanh": "034200000001", "NguoiDeNghi_NgaySinh": "01/02/2000",
    "NguoiDeNghi_GioiTinh": "Nam", "NguoiDeNghi_NgayCap": "01/07/2026", "NguoiDeNghi_NoiCap": "Bộ Công an",
    "NguoiDeNghi_DiaChi": {"tinh": "Tỉnh Hưng Yên", "xa": "Xã Hòa Bình", "chiTietDuoiXa": "Thôn Đông"},
    "PhuongTien_Ten": "HÒA BÌNH 01", "PhuongTien_Loai": "Thuyền máy chở hàng", "PhuongTien_ChieuDai": "7,20 (m)",
    "PhuongTien_ChieuRong": "1,80 m", "PhuongTien_ChieuCaoMan": "0,75", "PhuongTien_ChieuChim": "0,40 m",
    "PhuongTien_TrongTai": "1,5 tấn", "PhuongTien_SucChoNguoi": "04 người", "PhuongTien_ManKho": "350 mm",
    "PhuongTien_NamDong": "Năm 2026", "PhuongTien_DangKiem": "Không",
    "NguonGoc_SoChungTu": "0001234", "NguonGoc_LoaiChungTu": "Giấy nộp tiền vào NSNN", "NguonGoc_SoThamChieu": "HY1",
    "NguonGoc_ThoiGian": "05/12/2026", "NguonGoc_NgayChungTu": "10/12/2026",
    "XacNhan_NoiDung": "Xác nhận ông Trần Văn Bình thường trú tại Thôn Đông, xã Hòa Bình.",
    "XacNhan_NguoiKy": "KT. CHỦ TỊCH – Lê Thị Cúc",
    "Don_KinhGui": "Ủy ban nhân dân xã Hòa Bình, tỉnh Hưng Yên", "Don_DiaDanh": "Hòa Bình", "Don_NgayLap": "14/12/2026",
    "Don_NguoiKy": "Trần Văn Bình",
}


def _fields(values: dict) -> list[dict]:
    return [{"name": name, "value": value} for name, value in values.items()]


def _value(out: list[dict], name: str, occ: int | None = None):
    hits = [f for f in out if f["name"] == f"data[{name}]" and f.get("occurrence") == occ]
    assert len(hits) <= 1, hits
    return hits[0]["value"] if hits else None


def _field(out: list[dict], name: str, occ: int | None = None) -> dict:
    return next(f for f in out if f["name"] == f"data[{name}]" and f.get("occurrence") == occ)


# --------------------------------------------------------------------------------------
# ĐIỀN (process)
# --------------------------------------------------------------------------------------
def test_ca_nhan_tu_nop_dien_ca_hai_form_dung_occurrence():
    out, warnings = mapper.enrich(_fields(_CA_NHAN), {})
    assert out[0]["name"] == out[1]["name"] == "data[chonDoiTuong]"
    assert [out[0].get("occurrence"), out[1].get("occurrence")] == [0, 1] and out[0]["value"] == "Cá nhân"
    # Phần I người nộp (occ 0) và eForm Đơn (occ 1) trùng key → mỗi bên một bản.
    for occ in (0, 1):
        assert _value(out, "fullname", occ) == "TRẦN VĂN BÌNH"
        assert _value(out, "identityNumber", occ) == "034200000001"
        assert _value(out, "province", occ) == "Tỉnh Hưng Yên" and _value(out, "district", occ) == "Xã Hòa Bình"
        assert _value(out, "phoneNumber", occ) == "0912000111"
    assert _value(out, "identityAgency", 0) == "Bộ Công an"
    assert _field(out, "identityAgency")["comp"] == "dom-input"  # eForm: ô chữ, chỉ một ô mang key này
    assert _value(out, "nation") == "Việt Nam"
    # Số đo: bỏ đơn vị, dấu phẩy thập phân; mạn khô mm → m.
    assert (_value(out, "Lmax"), _value(out, "Bmax"), _value(out, "D"), _value(out, "d")) == ("7,20", "1,80", "0,75",
                                                                                              "0,40")
    assert _value(out, "trongTaiToanPhan") == "1,5" and _value(out, "sucChoNguoi") == "04"
    assert _value(out, "manKho") == "0,35" and _value(out, "namDong") == "2026"
    assert _value(out, "soHoaDon") == "0001234 (Giấy nộp tiền vào NSNN, số tham chiếu HY1)"
    assert _value(out, "thoiGianMua") == "05/12/2026" and _value(out, "ngayHoaDon") == "10/12/2026"
    assert _value(out, "camDoan") is True and _value(out, "daiDien") == "Không có (chủ sở hữu duy nhất)"
    # Tỉnh nơi làm Đơn lấy theo "Kính gửi"; người làm đơn viết hoa đầu chữ.
    assert _value(out, "TinTTTe") == "Tỉnh Hưng Yên" and _value(out, "TDTTK") == "14/12/2026"
    assert _value(out, "nguoiLamDon") == "Trần Văn Bình"
    assert "HÒA BÌNH 01" in _value(out, "tenHoSo")
    assert not any(f.get("enableInput") for f in out) and not warnings


def test_tai_khoan_khac_khong_co_cccd_nguoi_nop_giu_tai_khoan():
    out, warnings = mapper.enrich(_fields(_CA_NHAN), _KHAC)
    assert _value(out, "fullname", 0) == "LÊ VĂN KHÁC" and _value(out, "identityNumber", 0) == "034199999999"
    assert _value(out, "birthday", 0) is None and _value(out, "phoneNumber", 0) is None
    # Đơn (eForm) vẫn theo chủ phương tiện.
    assert _value(out, "fullname", 1) == "TRẦN VĂN BÌNH"
    assert any("Lấy người nộp theo tờ khai" in w for w in warnings)


def test_tai_khoan_khac_co_cccd_nguoi_nop_dien_theo_the():
    values = {**_CA_NHAN, "NguoiNop_HoTen": "LÊ VĂN KHÁC", "NguoiNop_SoDinhDanh": "034199999999",
              "NguoiNop_NgaySinh": "03/04/1999", "NguoiNop_NgayCap": "02/02/2025", "NguoiNop_NoiCap": "Bộ Công an",
              "NguoiNop_DiaChi": {"tinh": "Tỉnh Hưng Yên", "xa": "Xã Hòa Bình", "chiTietDuoiXa": "Thôn Tây"}}
    out, warnings = mapper.enrich(_fields(values), _KHAC)
    assert _value(out, "fullname", 0) == "LÊ VĂN KHÁC" and _value(out, "birthday", 0) == "03/04/1999"
    assert _value(out, "address", 0) == "Thôn Tây" and _value(out, "phoneNumber", 0) == "0912000111"
    assert _value(out, "address", 1) == "Thôn Đông" and not warnings


def test_lay_nguoi_nop_theo_to_khai_mo_khoa_va_ghi_chu_phuong_tien():
    out, warnings = mapper.enrich(_fields(_CA_NHAN), {**_KHAC, "submitterMode": "owner_as_submitter"})
    for name in ("fullname", "identityNumber", "birthday"):
        assert _field(out, name, 0)["enableInput"] is True
    assert _value(out, "fullname", 0) == "TRẦN VĂN BÌNH" and _value(out, "phoneNumber", 0) == "0912000111"
    assert len(warnings) == 1 and "Lấy người nộp theo tờ khai" in warnings[0]
    # Hồ sơ không có ngày sinh → xoá ngày sinh tài khoản đổ sẵn.
    no_birth = {k: v for k, v in _CA_NHAN.items() if k != "NguoiDeNghi_NgaySinh"}
    out, _ = mapper.enrich(_fields(no_birth), {**_KHAC, "submitterMode": "owner_as_submitter"})
    cleared = _field(out, "birthday", 0)
    assert cleared["clear"] is True and cleared["markEmpty"] is True and cleared["value"] == ""


def test_to_chuc_dien_panel_doanh_nghiep_va_ma_so_thue_cho_o_cccd():
    values = {**{k: v for k, v in _CA_NHAN.items() if not k.startswith("NguoiDeNghi_")},
              "ChuPT_LoaiDoiTuong": "Tổ chức", "ChuPT_Ten": "CÔNG TY TNHH VẬN TẢI THỦY SÔNG XANH",
              "ChuPT_MaDinhDanhToChuc": "0900000001", "ChuPT_NguoiDaiDien": "Giám đốc Nguyễn Văn Đức",
              "Don_NguoiKy": "Nguyễn Văn Đức"}
    out, _ = mapper.enrich(_fields(values), {})
    assert _value(out, "chonDoiTuong", 0) == _value(out, "chonDoiTuong", 1) == "Tổ chức"
    assert _value(out, "identityNumber", 0) == "0900000001"
    assert _value(out, "organization", 0) == _value(out, "organization", 1) == "CÔNG TY TNHH VẬN TẢI THỦY SÔNG XANH"
    assert _value(out, "taxCode") == "0900000001" and _value(out, "maDinhDanhToChuc") == "0900000001"
    assert _value(out, "phoneNumber1") == "0912000111" and _value(out, "district1", 1) == "Xã Hòa Bình"
    assert _value(out, "fullname", 1) is None  # panel cá nhân của eForm không điền


def test_ham_chuan_hoa_so_do():
    assert mapper.so_do("7,2 m") == "7,2" and mapper.so_do("12 (tấn)") == "12"
    assert mapper.man_kho("35 cm") == "0,35" and mapper.man_kho("0,35 m") == "0,35"
    assert mapper.nam("Năm 2026") == "2026"
    assert mapper.so_hoa_don("0001234", None, None) == "0001234"


def test_schema_va_runner_context():
    assert {"ChuPT_Ten", "NguoiDeNghi_HoTen", "NguoiNop_HoTen", "PhuongTien_ManKho", "NguonGoc_SoChungTu",
            "Don_KinhGui"} <= ALLOWED
    assert COMPACT_COMP_BY_NAME["ChuPT_TruSo"] == "x-select-area"
    context = asyncio.run(runner._context([], {"submitterMode": "owner_as_submitter"}))
    assert "theo_to_khai" in context and "KHÔNG trả NguoiNop_*" in context


# --------------------------------------------------------------------------------------
# ĐÍNH KÈM
# --------------------------------------------------------------------------------------
def _files(names: list[str]) -> list[dict]:
    return [{"name": name} for name in names]


def test_moi_giay_vao_dung_dong_va_bo_tick_dong_trong():
    attachments, warnings, _ = planner.build_plan_items(
        _files(["don.pdf", "kekhai.pdf", "hopdong.pdf", "bienlai.pdf", "cccd.jpg"]), None,
        {0: ["don_de_nghi"], 1: ["ban_ke_khai"], 2: ["hop_dong"], 3: ["bien_lai_le_phi"], 4: ["identity"]})
    assert [(a["componentIndex"], a["fileIndex"]) for a in attachments] == [(4, 2), (5, 3), (6, 0), (6, 4), (9, 1)]
    assert all(a["untickUnplannedRows"] is True and a["loaiBan"] == "Bản chính" for a in attachments)
    assert all(a["target"] == "attp-row" for a in attachments)
    assert attachments[3]["documentName"] == "Căn cước công dân"
    assert not warnings


def test_tep_gop_ca_bo_dinh_vao_moi_dong_cua_giay_no_chua():
    attachments, warnings, _ = planner.build_plan_items(
        _files(["tronbo.pdf", "bienlai.pdf"]), None,
        {0: ["bien_lai_le_phi", "ban_ke_khai", "don_de_nghi", "hop_dong", "identity"], 1: ["bien_lai_le_phi"]})
    # Biên lai có tệp riêng → tệp gộp không đính lại dòng 5.
    assert [(a["componentIndex"], a["fileIndex"]) for a in attachments] == [(4, 0), (5, 1), (6, 0), (9, 0)]
    assert any("Tách giấy tờ" in w for w in warnings)


def test_thieu_giay_bat_buoc_va_giay_la():
    attachments, warnings, _ = planner.build_plan_items(_files(["la.pdf"]), None, {0: ["other"]}, {0: "Giấy xác nhận"})
    assert attachments[0]["componentIndex"] == 6 and attachments[0]["documentName"] == "Giấy xác nhận"
    assert any("Đơn đề nghị" in w for w in warnings) and any("lệ phí trước bạ" in w for w in warnings)


def test_dieu_phoi_theo_cai_dat_tach(monkeypatch):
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


# --------------------------------------------------------------------------------------
# REGISTRY + LINK KÊ KHAI + TRỢ LÝ
# --------------------------------------------------------------------------------------
def test_registry_va_link_ke_khai():
    procedure = get_procedure(_KEY)
    assert procedure["supportsSplitDocuments"] is True and procedure["collectFormContext"] is True
    assert get_pipeline(_KEY).__module__.startswith("app.pipelines.dang_ky_phuong_tien_lan_dau_chua_khai_thac.process")
    assert get_attach_pipeline(_KEY).__module__.startswith(
        "app.pipelines.dang_ky_phuong_tien_lan_dau_chua_khai_thac.attach")
    link = next(link for link in KE_KHAI_LINKS if link["key"] == _KEY)
    assert link["code"] == "1.004088" and not link.get("selectSo")


def test_tro_ly_toan_quoc():
    from app.channels.handfree import procedure_registry as handfree
    from app.channels.handfree.chat.field_review import registry as field_review_registry
    from app.channels.handfree.chat.procedure_picker.prompt import PROCEDURE_HINTS
    from app.channels.handfree.chat.script_mong import PROCEDURE_HMONG
    from app.dashboard.categories import BY_CODE

    procedure = handfree.get_procedure(_KEY)
    link = next(link for link in KE_KHAI_LINKS if link["key"] == _KEY)
    assert procedure["label"] == get_procedure(_KEY)["label"] and procedure["supportsSplitDocuments"] is True
    assert procedure["keKhaiUrl"] == link["url"] and handfree.procedure_code(procedure) == "1.004088"
    assert not procedure.get("agencySoFirst") and not procedure.get("provinceOnly")
    assert field_review_registry.get(_KEY)["required"] == ()
    assert all(handfree.is_allowed_in_province(procedure, slug) for slug in ("laocai", "quangtri", "khanhhoa"))
    assert handfree.get_pipeline(_KEY) is get_pipeline(_KEY)
    assert PROCEDURE_HMONG[_KEY] and PROCEDURE_HINTS[_KEY]
    assert BY_CODE["1.004088"] == "xay-dung"
