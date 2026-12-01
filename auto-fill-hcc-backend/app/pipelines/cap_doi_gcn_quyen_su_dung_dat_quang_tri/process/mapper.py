"""Map facts nguồn sang Form.io bước 1 cổng iGate Quảng Trị (cấp đổi Giấy chứng nhận, 1.012783).

Cùng nguồn (Đơn đăng ký biến động Mẫu 18) và cùng bộ ô với đính chính GCN Quảng Trị nên bọc mapper đó
(dinh_chinh_gcn_cap_lan_dau_sai_sot_quang_tri.process.mapper): giới tính suy từ số định danh, data[isCheckPostOfficerQBH] luôn
tích, không ủy quyền thì người nộp = chủ hồ sơ và tích data[isOwnerDossier], data[noidungyeucaugiaiquyet] = nguyên văn mục II,
ô cổng đổ sẵn theo tài khoản mà thiếu nguồn thì trả trống. Thêm theo file mapping của thủ tục này:
- Họ tên viết tay không hoa chữ "thị" ("Phạm thị Lan") → hoa chữ đầu mỗi tiếng ("Phạm Thị Lan"); tên IN HOA như thẻ
  giữ nguyên.
- data[address] / data[ownerAddress] viết hoa chữ đầu ("khu 3" → "Khu 3").
- Cảnh báo khi thiếu nội dung biến động, số điện thoại (ô bắt buộc), số tờ / số thửa (hồ sơ chưa có Giấy chứng nhận).
"""

from __future__ import annotations

from typing import Any

from app.pipelines.dinh_chinh_gcn_cap_lan_dau_sai_sot_quang_tri.process import mapper as dinh_chinh

_ADDRESS = ("data[address]", "data[ownerAddress]")
_NAMES = ("data[fullname]", "data[ownerFullname]", "data[test2]")
_PARCEL = ("data[test4]", "data[test5]", "data[diaChiThuaDat]")


def name_case(value: Any) -> Any:
    """"Phạm thị Lan" -> "Phạm Thị Lan"; tên IN HOA như thẻ CCCD giữ nguyên."""
    if not isinstance(value, str) or not value or value.isupper():
        return value
    return " ".join(word[:1].upper() + word[1:] for word in value.split())


def enrich(fields: list[dict], options: dict | None = None) -> tuple[list[dict], list[str]]:
    out, warnings = dinh_chinh.enrich(fields, options)
    for item in out:
        value = item.get("value")
        if item.get("clear") or not isinstance(value, str) or not value:
            continue
        if item["name"] in _ADDRESS:
            item["value"] = value[:1].upper() + value[1:]
        elif item["name"] in _NAMES:
            item["value"] = name_case(value)

    filled = {item["name"] for item in out if item.get("value") not in (None, "", False) and not item.get("clear")}
    if "data[noidungyeucaugiaiquyet]" not in filled:
        warnings.append("Đơn không ghi mục 'II. Nội dung biến động' — ô 'Nội dung giải quyết' để trống, nhập theo yêu cầu "
                        "cấp đổi của người dân (vd 'có nhu cầu cấp đổi Giấy chứng nhận …').")
    if "data[phoneNumber]" not in filled and not any("điện thoại" in text for text in warnings):
        warnings.append("Đơn không ghi số điện thoại — ô 'Điện thoại liên hệ' (bắt buộc) để trống, hỏi người dân trước khi "
                        "nộp.")
    if not filled & set(_PARCEL):
        warnings.append("Chưa có số tờ, số thửa, địa chỉ thửa đất (bản gốc Giấy chứng nhận chưa có trong hồ sơ) — các ô thửa "
                        "đất để trống; bổ sung theo Giấy chứng nhận trước khi nộp.")
    return out, warnings
