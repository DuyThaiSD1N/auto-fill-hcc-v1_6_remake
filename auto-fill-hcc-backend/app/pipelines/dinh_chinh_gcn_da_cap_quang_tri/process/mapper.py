"""Map facts nguồn sang Form.io bước 1 cổng iGate Quảng Trị (đính chính Giấy chứng nhận đã cấp, 1.012790).

Cùng template và cùng bộ ô với đính chính GCN lần đầu Quảng Trị (1.012796) nên bọc mapper đó: giới tính suy từ số định
danh khi giấy không ghi, data[isCheckPostOfficerQBH] luôn tích, không ủy quyền thì người nộp = chủ hồ sơ và tích
data[isOwnerDossier], data[noidungyeucaugiaiquyet] = nguyên văn mục II của Đơn, ô cổng đổ sẵn theo tài khoản (Nhâm Đắc Đạt
034203010212 trong file mapping) mà thiếu nguồn thì trả trống. Thêm theo file mapping của thủ tục này:
- Họ tên viết tay viết thường ("Vũ văn Nam") → hoa chữ đầu mỗi tiếng; tên IN HOA như thẻ giữ nguyên.
- data[address] / data[ownerAddress] viết hoa chữ đầu.
- Cảnh báo khi thiếu nội dung biến động, số điện thoại (ô bắt buộc), ngày cấp CCCD (mặt sau mờ), số tờ / số thửa.
"""

from __future__ import annotations

from app.pipelines.cap_doi_gcn_quyen_su_dung_dat_quang_tri.process.mapper import name_case
from app.pipelines.dinh_chinh_gcn_cap_lan_dau_sai_sot_quang_tri.process import mapper as dinh_chinh_lan_dau

_ADDRESS = ("data[address]", "data[ownerAddress]")
_NAMES = ("data[fullname]", "data[ownerFullname]", "data[test2]")
_PARCEL = ("data[test4]", "data[test5]", "data[diaChiThuaDat]")


def enrich(fields: list[dict], options: dict | None = None) -> tuple[list[dict], list[str]]:
    out, warnings = dinh_chinh_lan_dau.enrich(fields, options)
    for item in out:
        value = item.get("value")
        if item.get("clear") or not isinstance(value, str) or not value:
            continue
        if item["name"] in _ADDRESS:
            item["value"] = value[:1].upper() + value[1:]
        elif item["name"] in _NAMES:
            item["value"] = name_case(value)
        elif item["name"] in ("data[email]", "data[ownerEmail]"):
            item["value"] = value.strip().lower()

    filled = {item["name"] for item in out if item.get("value") not in (None, "", False) and not item.get("clear")}
    if "data[noidungyeucaugiaiquyet]" not in filled:
        warnings.append("Đơn không ghi mục 'II. Nội dung biến động' — ô 'Nội dung giải quyết' để trống, nhập nội dung đề "
                        "nghị đính chính của người dân (vd 'Đính chính nguồn gốc sử dụng đất …').")
    if "data[phoneNumber]" not in filled and not any("điện thoại" in text for text in warnings):
        warnings.append("Đơn không ghi số điện thoại — ô 'Điện thoại liên hệ' (bắt buộc) để trống, hỏi người dân trước khi "
                        "nộp.")
    if "data[ownerIdentityNumber]" in filled and "data[ownerIdentityDate]" not in filled:
        warnings.append("Chưa đọc được ngày cấp CCCD (mặt sau thẻ mờ hoặc chưa tải lên) — ô 'Ngày cấp' để trống; đối chiếu "
                        "thẻ gốc / VNeID rồi nhập trước khi nộp.")
    if not filled & set(_PARCEL):
        warnings.append("Chưa có số tờ, số thửa, địa chỉ thửa đất (bản gốc Giấy chứng nhận chưa có trong hồ sơ) — các ô thửa "
                        "đất để trống; bổ sung theo Giấy chứng nhận trước khi nộp.")
    return out, warnings
