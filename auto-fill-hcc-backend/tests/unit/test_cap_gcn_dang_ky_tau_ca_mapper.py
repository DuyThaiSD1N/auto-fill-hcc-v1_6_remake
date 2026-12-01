"""Mapper cấp GCN đăng ký tàu cá: ô ngày Form.io chỉ nhận đủ dd/mm/yyyy."""
from app.pipelines.cap_gcn_dang_ky_tau_ca.process.mapper import enrich

_CTX = {"formContext": {"applicantFullname": "Trần Thị Nộp", "applicantIdentityNumber": "001090000001",
                        "ownerDossierChecked": False}}


def _values(fields):
    return {f["name"]: f["value"] for f in fields}


def test_ngay_sinh_chi_co_nam_thi_bo_trong():
    fields, _ = enrich([{"name": "NguoiDeNghi_HoTen", "value": "NGUYỄN VĂN A"},
                        {"name": "NguoiDeNghi_SoDinhDanh", "value": "001086000001"},
                        {"name": "NguoiDeNghi_NgaySinh", "value": "1986"}], _CTX)
    out = _values(fields)
    assert out["data[ownerFullname]"] == "NGUYỄN VĂN A"
    assert "data[ownerBirthday]" not in out


def test_ngay_sinh_du_ngay_thang_nam_van_dien():
    fields, _ = enrich([{"name": "NguoiDeNghi_HoTen", "value": "NGUYỄN VĂN A"},
                        {"name": "NguoiDeNghi_NgaySinh", "value": "5/3/1986"}], _CTX)
    assert _values(fields)["data[ownerBirthday]"] == "05/03/1986"
