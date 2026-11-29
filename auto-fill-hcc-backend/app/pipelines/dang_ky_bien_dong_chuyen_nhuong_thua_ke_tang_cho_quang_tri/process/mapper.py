"""Map facts nguồn sang Form.io bước 1 cổng iGate Quảng Trị (đăng ký biến động chuyển nhượng, thừa kế, tặng cho, 1.013831).

Cùng template với giao đất, chuyển mục đích Quảng Trị nên bọc mapper đó
(giao_thue_chuyen_muc_dich_dat_quang_tri.process.mapper): chia vai người nộp (bên được ủy quyền) / chủ hồ sơ, họ tên in hoa
viết lại dạng thường, bên được ủy quyền không ghi số điện thoại thì dùng số mục 1.7 Đơn (cảnh báo), nội dung yêu cầu =
nguyên văn mục 2 Đơn, khối vợ/chồng + địa chỉ thửa + số tờ / số thửa, xoá ô cổng đổ sẵn theo tài khoản. Khác theo file
mapping của thủ tục này:
- data[isCheckPostOfficerQBH] ("Người nộp không phải là cán bộ được ủy quyền nộp hồ sơ") LUÔN tích: bên được ủy quyền là
  công dân theo giấy ủy quyền công chứng, không phải cán bộ.
- Hồ sơ nhiều thửa: form điền theo thửa đầu, cảnh báo các thửa còn lại.
"""

from __future__ import annotations

from app.pipelines.dang_ky_dat_dai_lan_dau_khanh_hoa.process.mapper import _by_name, _text
from app.pipelines.giao_thue_chuyen_muc_dich_dat_quang_tri.process import mapper as qt

from .schema import UI_COMP_BY_NAME

_POST_OFFICER = "data[isCheckPostOfficerQBH]"


def enrich(fields: list[dict], options: dict | None = None) -> tuple[list[dict], list[str]]:
    out, warnings = qt.enrich(fields, options)
    if not any(item["name"] == _POST_OFFICER for item in out):
        out.append({"name": _POST_OFFICER, "comp": UI_COMP_BY_NAME[_POST_OFFICER], "value": True})
    others = _text(_by_name(fields).get("ThuaDat_ThuaKhac"))
    if others:
        warnings.append(f"Hồ sơ có nhiều thửa — form điền theo thửa của Đơn đầu tiên; còn: {others}. Cán bộ kiểm tra "
                        "nội dung yêu cầu / thông tin thửa đất, nộp chung hay tách hồ sơ theo hướng dẫn của cơ quan.")
    return out, warnings
