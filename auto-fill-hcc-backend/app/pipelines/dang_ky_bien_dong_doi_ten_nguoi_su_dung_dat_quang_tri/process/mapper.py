"""Map facts nguồn sang Form.io bước 1 cổng iGate Quảng Trị (đăng ký biến động đổi tên / thay đổi thông tin người sử dụng
đất, 1.013833).

Cùng nguồn (Đơn đăng ký biến động Mẫu 18) và cùng bộ ô với đính chính GCN Quảng Trị nên bọc mapper đó
(dinh_chinh_gcn_cap_lan_dau_sai_sot_quang_tri.process.mapper): họ tên đúng chữ trên giấy (in hoa giữ in hoa), giới tính suy
từ số định danh, data[isCheckPostOfficerQBH] luôn tích, không ủy quyền thì người nộp = chủ hồ sơ và tích
data[isOwnerDossier], data[noidungyeucaugiaiquyet] = nguyên văn mục II, ô cổng đổ sẵn theo tài khoản mà thiếu nguồn thì trả
trống. Thêm theo file mapping của thủ tục này:
- data[address] / data[ownerAddress] viết hoa chữ đầu ("thôn Đông" → "Thôn Đông", khớp mẫu).
- Vợ/chồng không có tên trên Đơn (Đơn chỉ ghi "Hộ ông …", vợ/chồng suy từ CCCD trong hồ sơ) → cảnh báo xác nhận quan hệ.
- Cảnh báo khi thiếu nội dung biến động, số điện thoại (ô bắt buộc), số tờ / số thửa (hồ sơ chưa có Giấy chứng nhận).
"""

from __future__ import annotations

from app.pipelines.dang_ky_dat_dai_lan_dau_khanh_hoa.process.mapper import _by_name, _fold, _text
from app.pipelines.dinh_chinh_gcn_cap_lan_dau_sai_sot_quang_tri.process import mapper as dinh_chinh

_ADDRESS = ("data[address]", "data[ownerAddress]")
_SPOUSE = ("data[test1]", "data[test2]")


def spouse_not_on_don(values: dict) -> str | None:
    """Tên vợ/chồng khi Đơn mục I có dòng tên mà không nhắc người này (vợ/chồng suy từ CCCD); còn lại None."""
    spouse, line = _text(values.get("VoChong_HoTen")), _text(values.get("Don_NguoiSuDungDat"))
    if not spouse or not line:
        return None
    return None if _fold(spouse) in _fold(line) else spouse


def enrich(fields: list[dict], options: dict | None = None) -> tuple[list[dict], list[str]]:
    out, warnings = dinh_chinh.enrich(fields, options)
    values = _by_name(fields)
    for item in out:
        value = item.get("value")
        if item["name"] in _ADDRESS and isinstance(value, str) and value:
            item["value"] = value[:1].upper() + value[1:]

    filled = {item["name"] for item in out if item.get("value") not in (None, "", False) and not item.get("clear")}
    spouse = spouse_not_on_don(values)
    if spouse and filled & set(_SPOUSE):
        warnings.append(f"Đơn đăng ký biến động không ghi vợ/chồng — ô 'Thông tin vợ(chồng)' đang lấy theo căn cước của "
                        f"{spouse} có trong hồ sơ; xác nhận quan hệ với người dân, không phải vợ/chồng thì xoá hai ô này "
                        "trước khi nộp.")
    if "data[noidungyeucaugiaiquyet]" not in filled:
        warnings.append("Đơn không ghi mục 'II. Nội dung biến động' — ô 'Nội dung giải quyết' để trống, nhập theo yêu cầu "
                        "của người dân.")
    if "data[phoneNumber]" not in filled and not any("điện thoại" in text for text in warnings):
        warnings.append("Đơn không ghi số điện thoại — ô 'Điện thoại liên hệ' (bắt buộc) để trống, hỏi người dân trước khi "
                        "nộp.")
    if not filled & {"data[test4]", "data[test5]"}:
        warnings.append("Chưa có số tờ, số thửa, địa chỉ thửa đất (Giấy chứng nhận chưa có trong hồ sơ) — các ô thửa đất để "
                        "trống; bổ sung theo Giấy chứng nhận trước khi nộp.")
    return out, warnings
