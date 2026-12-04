"""Kết hôn có yếu tố nước ngoài: hồ sơ chỉ có tờ khai mà LLM chỉ trả cột tờ khai → vẫn điền nhân thân theo tờ khai."""
from app.pipelines.ket_hon_nuoc_ngoai.process import mapper


def _fields(**kw):
    return [{"name": k, "comp": "x-input", "value": v} for k, v in kw.items()]


def test_chi_co_cot_to_khai_van_dien_ho_ten_so_giay_to_ngay_sinh():
    out = {f["name"]: f["value"] for f in mapper.enrich(_fields(
        ToKhaiNam_HoTen="Li Wei", ToKhaiNam_SoGiayTo="E12345678", ToKhaiNam_NgaySinh="01/02/1985",
        ToKhaiNu_HoTen="Nguyễn Thị A", ToKhaiNu_SoGiayTo="001190000123", ToKhaiNu_NgaySinh="03/04/1990",
        Nam_SoLanKetHon=2, Nu_SoLanKetHon=1), {})}
    assert out["HoTenBenNam"] == "LI WEI" and out["SoGiayToDinhDanh_BenNam"] == "E12345678"
    assert out["NgaySinhBenNam"] == "01/02/1985" and out["SoLanKetHon_BenNam"] == "2"
    assert out["HoTenBenNu"] == "NGUYỄN THỊ A" and out["SoLanKetHon_BenNu"] == "1"
    # Không có căn cứ quốc tịch / loại giấy tờ → không đoán (người nước ngoài không bị gán "Việt Nam", "Căn cước").
    assert "QuocTichBenNam" not in out and "LoaiGiayToDinhDanh_BenNam" not in out


def test_khong_co_gi_cua_nguoi_do_thi_bo_trong():
    assert mapper.enrich(_fields(Nam_SoLanKetHon=1), {}) == []


# req_62e9d515c2b7: hồ sơ có CCCD bên nữ + tờ khai; bên nam người Hàn Quốc chỉ có cột tờ khai. LLM bỏ trống cả nhóm Nam_*
# → trước đây chỉ điền họ tên / số / ngày sinh, quốc tịch / giấy tờ / nơi cư trú / số lần kết hôn bỏ trống.
_TO_KHAI_NAM_HAN_QUOC = dict(
    ToKhaiNam_HoTen="KIM MIN JUN", ToKhaiNam_SoGiayTo="M12345678", ToKhaiNam_NgaySinh="15/05/1990",
    ToKhaiNam_QuocTich="REPUBLIC OF KOREA",
    ToKhaiNam_NoiCuTru={"quocGia": "South Korea", "diaChi": "12, Thu-ro 1-gil, Anyang-si"},
    ToKhaiNam_TenGiayTo="Hộ chiếu", ToKhaiNam_NgayCap="20/01/2025", ToKhaiNam_NoiCap="MINISTRY OF FOREIGN AFFAIRS",
    ToKhaiNam_SoLanKetHon=1,
)
_ACCOUNT_NAM = {"formContext": {"applicantFullname": "NGUYỄN DUY THÁI", "applicantIdentityNumber": "001204018566",
                                "applicantBirthday": "11/08/2004", "applicantGender": "1", "applicantEthnicity": "63001",
                                "applicantIdDate": "10/04/2021", "applicantIdIssuer": "Bộ công an"}}


def test_ben_nuoc_ngoai_chi_co_to_khai_bu_ca_nhom_nhan_than_theo_to_khai():
    out = {f["name"]: f["value"] for f in mapper.enrich(_fields(**_TO_KHAI_NAM_HAN_QUOC), {})}
    assert out["HoTenBenNam"] == "KIM MIN JUN"
    assert out["SoDinhDanh_BenNam"] == out["SoGiayToDinhDanh_BenNam"] == "M12345678"
    assert out["QuocTichBenNam"] == "Hàn Quốc"
    assert out["LoaiGiayToDinhDanh_BenNam"] == "Hộ chiếu"
    assert out["NgayCapDD_BenNam"] == "20/01/2025"
    assert out["NoiCapDD_BenNam"] == "MINISTRY OF FOREIGN AFFAIRS"
    assert out["NoiCuTru_BenNam"] == "2"
    assert out["NoiCuTru_BenNam_NuocNgoai"]["quocGia"] == "Hàn Quốc"
    assert out["NoiCuTru_BenNam_NuocNgoai"]["diaChi"].startswith("12, Thu-ro")
    assert out["SoLanKetHon_BenNam"] == "1"
    assert out["LoaiTinhTrangHonNhan_BenNam"] == mapper._MARITAL_STATUS["chua_ket_hon"]
    # Tờ khai không ghi dân tộc bên nam → không chọn gì (không gán "Kinh").
    assert "DanTocBenNam" not in out


def test_so_giay_to_lay_tu_ca_dong_giay_to_tuy_than_cua_to_khai():
    values = {**_TO_KHAI_NAM_HAN_QUOC, "ToKhaiNam_SoGiayTo": "Hộ chiếu : M12345678 Ngày cấp: 20/01/2025"}
    out = {f["name"]: f["value"] for f in mapper.enrich(_fields(**values), {})}
    assert out["SoDinhDanh_BenNam"] == out["SoGiayToDinhDanh_BenNam"] == "M12345678"
    assert mapper._id_number("CC/CCcd: 052302000305 Ngày cấp: 11/8/2021") == "052302000305"


def test_co_giay_to_tuy_than_chi_bu_dong_giay_to_khong_ghi():
    out = {f["name"]: f["value"] for f in mapper.enrich(_fields(
        Nam_HoTen="KIM MIN JUN", Nam_SoDinhDanh="M12345678", Nam_TenGiayTo="Hộ chiếu",
        Nam_NgayCap="21/01/2025", Nam_NoiCap="Ministry of Foreign Affairs", **_TO_KHAI_NAM_HAN_QUOC), {})}
    # Ngày cấp / cơ quan cấp theo giấy tờ; quốc tịch, nơi cư trú, số lần kết hôn giấy tờ không ghi → theo tờ khai.
    assert out["NgayCapDD_BenNam"] == "21/01/2025" and out["NoiCapDD_BenNam"] == "Ministry of Foreign Affairs"
    assert out["QuocTichBenNam"] == "Hàn Quốc" and out["NoiCuTru_BenNam"] == "2"
    assert out["SoLanKetHon_BenNam"] == "1"


def test_ben_nuoc_ngoai_trong_khoi_cong_do_san_tai_khoan_thi_xoa_o_tai_khoan():
    # Tài khoản đăng nhập là người Việt giới tính nam → cổng đổ dân tộc "Kinh", ngày cấp, cơ quan cấp của tài khoản
    # vào khối bên nam. Bên nam là người Hàn Quốc tờ khai không ghi dân tộc → xoá ô dân tộc cho trống.
    out = mapper.enrich(_fields(**_TO_KHAI_NAM_HAN_QUOC), _ACCOUNT_NAM)
    clears = {f["name"] for f in out if f.get("clear")}
    assert clears == {"DanTocBenNam"}
    values = {**_TO_KHAI_NAM_HAN_QUOC}
    for key in ("ToKhaiNam_NgayCap", "ToKhaiNam_NoiCap"):
        values.pop(key)
    clears = {f["name"] for f in mapper.enrich(_fields(**values), _ACCOUNT_NAM) if f.get("clear")}
    assert clears == {"DanTocBenNam", "NgayCapDD_BenNam", "NoiCapDD_BenNam"}


def test_ben_cung_gioi_la_chu_tai_khoan_thi_khong_xoa():
    out = mapper.enrich(_fields(
        ToKhaiNam_HoTen="Nguyễn Duy Thái", ToKhaiNam_SoGiayTo="001204018566", ToKhaiNam_NgaySinh="11/08/2004",
        ToKhaiNam_QuocTich="Việt Nam", ToKhaiNam_SoLanKetHon=1), _ACCOUNT_NAM)
    assert not any(f.get("clear") for f in out)
