"""Tờ khai cấp bản sao khai sinh ghi giấy tờ tùy thân của trẻ là GIẤY KHAI SINH (req_afd3c5fc0d63).

Trẻ chưa có thẻ căn cước nên cha mẹ ghi "Giấy tờ tùy thân: Giấy Khai Sinh Số 316 Do Ủy ban phường 3 …".
Dropdown mục II của eForm có option "Giấy khai sinh" → điền đủ loại, số, ngày cấp, nơi cấp.
Dữ liệu dưới đây là số bịa, chỉ giữ khuôn của hồ sơ thật.
"""

from app.pipelines.trich_luc.process.mapper import enrich
from app.pipelines.trich_luc.process.runner import _compact_field_fallback

_TO_KHAI = """CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM
TỜ KHAI
CẤP BẢN SAO TRÍCH LỤC HỘ TỊCH
Họ, chữ đệm, tên người yêu cầu: Trần Thị Mai
Ngày, tháng, năm sinh: 12/3/1994
Giấy tờ tùy thân: (3) CCCD 001194000111 Do Cục Cảnh Sát Quản lý hành chính về trật tự xã hội Cấp ngày 1/2/2022
Quan hệ với người được cấp bản sao Trích lục hộ tịch: Mẹ
Đề nghị cơ quan cấp bản sao trích lục(4) Khai Sinh
cho người có tên dưới đây:
Họ, chữ đệm, tên: Lê Minh Khang
Ngày, tháng, năm sinh: 05/06/2021
Giấy tờ tùy thân: (3) Giấy Khai Sinh Số 425 Do Ủy ban phường 3 Thành phố Đà Lạt tỉnh Lâm Đồng
Đã đăng ký tại: (5) Ủy ban nhân dân phường 3, thành phố Đà Lạt, tỉnh Lâm Đồng
ngày 20 tháng 7 năm 2021 số 425 Quyền số: 01/2021
"""

# Agent dựng nhầm "Căn cước" + số định danh cho dòng giấy khai sinh — đúng lỗi của hồ sơ thật.
_LLM = {
    "Nyc_HoTen": "TRẦN THỊ MAI",
    "Nyc_SoDinhDanh": "001194000111",
    "TkNyc_HoTen": "Trần Thị Mai",
    "TkNyc_LoaiGiayToTuyThan": "CCCD",
    "TkNyc_SoGiayToTuyThan": "001194000111",
    "ToKhai_LoaiSuKien": "birth",
    "ToKhai_TenGiayTo": "Khai Sinh",
    "ToKhai_HoTenNguoiDuocCap": "Lê Minh Khang",
    "ToKhai_NgaySinh": "05/06/2021",
    "ToKhai_SoDinhDanh": "068221000222",
    "ToKhai_LoaiGiayToTuyThan": "Căn cước",
    "ToKhai_SoGiayToTuyThan": "068221000222",
    "ToKhai_CoQuanDangKy": "Ủy ban nhân dân phường 3, thành phố Đà Lạt, tỉnh Lâm Đồng",
    "ToKhai_So": "425",
    "ToKhai_QuyenSo": "01/2021",
    "ToKhai_NgayDangKy": "20/07/2021",
    "CopyRequest_QuanHe": "Mẹ",
}


def _by_name(fields: list[dict]) -> dict:
    return {field["name"]: field["value"] for field in fields}


def _as_fields(values: dict) -> list[dict]:
    return [{"name": name, "value": value} for name, value in values.items()]


def test_fallback_doc_dong_giay_khai_sinh_cua_nguoi_duoc_cap():
    fixed = _compact_field_fallback(dict(_LLM), [{"text": _TO_KHAI}])

    assert fixed["ToKhai_LoaiGiayToTuyThan"] == "Giấy khai sinh"
    assert fixed["ToKhai_SoGiayToTuyThan"] == "425"
    assert fixed["ToKhai_NoiCapGiayToTuyThan"] == "Ủy ban phường 3 Thành phố Đà Lạt tỉnh Lâm Đồng"
    assert "ToKhai_NgayCapGiayToTuyThan" not in fixed
    # Số định danh vẫn giữ, khối người yêu cầu không bị đụng.
    assert fixed["ToKhai_SoDinhDanh"] == "068221000222"
    assert fixed["TkNyc_SoGiayToTuyThan"] == "001194000111"


def test_tre_duoi_14_khai_bang_giay_khai_sinh_dien_du_cum_giay_to():
    fixed = _compact_field_fallback(dict(_LLM), [{"text": _TO_KHAI}])
    result = _by_name(enrich(_as_fields(fixed)))

    assert result["NDK_LoaiGiayToTuyThan"] == "Giấy khai sinh"
    assert result["NDK_SoGiayToTuyThan"] == "425"
    assert result["NDK_NgayCap"] == "20/07/2021"
    assert result["NDK_NoiCap"] == "Ủy ban nhân dân phường 3, thành phố Đà Lạt, tỉnh Lâm Đồng"
    assert result["NDK_SoDinhDanh"] == "068221000222"


def test_agent_tra_dung_giay_khai_sinh_thi_mapper_dien_khong_can_ocr():
    values = dict(_LLM, ToKhai_LoaiGiayToTuyThan="Giấy khai sinh", ToKhai_SoGiayToTuyThan="425")
    result = _by_name(enrich(_as_fields(values)))

    assert result["NDK_LoaiGiayToTuyThan"] == "Giấy khai sinh"
    assert result["NDK_SoGiayToTuyThan"] == "425"
    assert result["NDK_NgayCap"] == "20/07/2021"


def test_giay_khai_sinh_chi_ghi_loai_thi_so_lay_theo_so_dang_ky():
    values = dict(_LLM, ToKhai_LoaiGiayToTuyThan="Giấy khai sinh")
    values.pop("ToKhai_SoGiayToTuyThan")
    result = _by_name(enrich(_as_fields(values)))

    assert result["NDK_SoGiayToTuyThan"] == "425"
    assert result["NDK_NgayCap"] == "20/07/2021"


def test_tre_duoi_14_khong_ghi_giay_to_van_bo_trong_cum():
    text = _TO_KHAI.replace(
        "Giấy tờ tùy thân: (3) Giấy Khai Sinh Số 425 Do Ủy ban phường 3 Thành phố Đà Lạt tỉnh Lâm Đồng\n", "")
    fixed = _compact_field_fallback(dict(_LLM), [{"text": text}])
    result = _by_name(enrich(_as_fields(fixed)))

    assert "NDK_LoaiGiayToTuyThan" not in result
    assert "NDK_SoGiayToTuyThan" not in result
    assert result["NDK_SoDinhDanh"] == "068221000222"
