"""Map facts nguồn sang Form.io bước 1 cổng iGate Khánh Hòa (đăng ký biện pháp bảo đảm bằng QSDĐ, 1.011441).

Ba khối người nộp / chủ hồ sơ / thửa đất giống đăng ký tài sản Khánh Hòa nên bọc mapper đó
(dang_ky_tai_san_gan_lien_thua_dat_da_cap_gcn_khanh_hoa.process.mapper): có ủy quyền thì Phần I là bên được ủy quyền,
không thì Phần I = Phần II = bên bảo đảm đứng đầu; ô cổng đổ sẵn theo tài khoản trả trống; data[diaChiThuaDat] = địa chỉ
thửa nguyên văn Phiếu (kèm "(Nay là …)"), data[province2]/data[village2] theo địa danh hiện hành. Khác theo file mapping:
- data[noidungyeucaugiaiquyet]: "Đăng ký biện pháp bảo đảm bằng quyền sử dụng đất (thế chấp quyền sử dụng đất thửa đất số
  …, tờ bản đồ số …, địa chỉ: …; Giấy chứng nhận số phát hành …, số vào sổ cấp GCN: …) theo Hợp đồng thế chấp quyền sử
  dụng đất số … ngày …; Bên bảo đảm: Ông A và Bà B; Bên nhận bảo đảm: …" (câu ghép của bản Quảng Trị cùng mã) — form không
  có khối vợ/chồng nên người thứ hai của bên bảo đảm chỉ xuất hiện ở đây.
"""

from __future__ import annotations

from app.pipelines.dang_ky_bien_phap_bao_dam_quang_tri.process.mapper import noi_dung as _noi_dung_quang_tri
from app.pipelines.dang_ky_dat_dai_lan_dau_khanh_hoa.process.mapper import _by_name
from app.pipelines.dang_ky_tai_san_gan_lien_thua_dat_da_cap_gcn_khanh_hoa.process import mapper as tai_san

from .schema import UI_COMP_BY_NAME

_NOI_DUNG = "data[noidungyeucaugiaiquyet]"


def noi_dung(values: dict) -> str:
    """Câu ghép Quảng Trị; địa chỉ thửa là chữ nguyên văn Phiếu (đã gồm "(Nay là …)"), thiếu thì object địa chỉ."""
    address = values.get("ThuaDat_DiaChiDayDu") or values.get("ThuaDat_DiaChi")
    return _noi_dung_quang_tri({**values, "ThuaDat_DiaChi": address, "ThuaDat_DiaChiHienNay": None})


def enrich(fields: list[dict], options: dict | None = None) -> tuple[list[dict], list[str]]:
    out, warnings = tai_san.enrich(fields, options)
    values = _by_name(fields)
    out = [item for item in out if item["name"] != _NOI_DUNG]
    out.append({"name": _NOI_DUNG, "comp": UI_COMP_BY_NAME[_NOI_DUNG], "value": noi_dung(values)})
    warnings = [text.replace("người đứng Đơn đăng ký biến động", "bên bảo đảm đứng đầu Phiếu yêu cầu Mẫu 01a")
                for text in warnings]
    return out, warnings
