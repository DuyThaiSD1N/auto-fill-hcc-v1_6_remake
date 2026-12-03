"""Map facts nguồn sang Form.io bước 1 cổng iGate Khánh Hòa (xóa đăng ký biện pháp bảo đảm bằng QSDĐ, 1.011443).

Ba khối người nộp / chủ hồ sơ / thửa đất giống đăng ký tài sản Khánh Hòa nên bọc mapper đó
(dang_ky_tai_san_gan_lien_thua_dat_da_cap_gcn_khanh_hoa.process.mapper): có ủy quyền thì Phần I là bên được ủy quyền,
không thì Phần I = Phần II = bên bảo đảm; ô bắt buộc giấy tờ không có (Phiếu thường không ghi số điện thoại) để trống và
nhắc cán bộ; data[diaChiThuaDat] = địa chỉ thửa nguyên văn Phiếu mục 2.2 (kèm "(nay là …)"), data[province2]/[village2]
theo địa danh hiện hành. Khác theo file mapping:
- data[noidungyeucaugiaiquyet]: "Xóa đăng ký biện pháp bảo đảm (thế chấp) bằng quyền sử dụng đất đối với thửa đất số …,
  tờ bản đồ số …, địa chỉ thửa đất: … (nay là …), diện tích đất thế chấp …; <Giấy chứng nhận …>; đã đăng ký thế chấp ngày
  … với <bên nhận bảo đảm> theo hồ sơ số …. Người yêu cầu: <ông/bà> <tên> (<vai>)." — câu ghép của bản Quảng Trị cùng mã.
"""

from __future__ import annotations

from app.pipelines.dang_ky_dat_dai_lan_dau_khanh_hoa.process.mapper import _by_name
from app.pipelines.dang_ky_dat_dai_lan_dau_quang_tri.process.mapper import person_as_written
from app.pipelines.dang_ky_tai_san_gan_lien_thua_dat_da_cap_gcn_khanh_hoa.process import mapper as tai_san
from app.pipelines.xoa_dang_ky_bien_phap_bao_dam_quang_tri.process.mapper import noi_dung as _noi_dung_quang_tri

from .schema import UI_COMP_BY_NAME

_NOI_DUNG = "data[noidungyeucaugiaiquyet]"


def noi_dung(values: dict) -> str:
    """Câu ghép Quảng Trị; địa chỉ thửa là chữ nguyên văn Phiếu (đã gồm "(nay là …)"), thiếu thì object địa chỉ."""
    address = values.get("ThuaDat_DiaChiDayDu") or values.get("ThuaDat_DiaChi")
    patched = {**values, "ThuaDat_DiaChi": address, "ThuaDat_DiaChiHienNay": None}
    return _noi_dung_quang_tri(patched, person_as_written(values, "ChuHoSo"))


def enrich(fields: list[dict], options: dict | None = None) -> tuple[list[dict], list[str]]:
    out, warnings = tai_san.enrich(fields, options)
    values = _by_name(fields)
    out = [item for item in out if item["name"] != _NOI_DUNG]
    out.append({"name": _NOI_DUNG, "comp": UI_COMP_BY_NAME[_NOI_DUNG], "value": noi_dung(values)})
    warnings = [text.replace("người đứng Đơn đăng ký biến động", "bên bảo đảm ở Phiếu yêu cầu xóa đăng ký Mẫu 03a")
                for text in warnings]
    return out, warnings
