"""Map facts nguồn sang Form.io bước 1 cổng iGate Quảng Trị (cấp đổi Giấy chứng nhận do đo đạc lại, 1.117058).

Phần I/II cùng bộ ô với các thủ tục đất đai Quảng Trị nên bọc mapper đính chính GCN Quảng Trị
(dinh_chinh_gcn_cap_lan_dau_sai_sot_quang_tri.process.mapper: họ tên đúng chữ trên giấy, giới tính suy từ số định danh khi
giấy không ghi, data[isOwnerDossier] tích khi tự nộp, data[isCheckPostOfficerQBH] luôn tích, có ủy quyền thì không mượn số
điện thoại chủ hồ sơ, xoá ô cổng đổ sẵn theo tài khoản). Khác theo file mapping của thủ tục này:
- Form KHÔNG có khối eform vợ/chồng + thửa đất → bỏ data[test1] / [test2] / [diaChiThuaDat] / [test4] / [test5].
- data[noidungyeucaugiaiquyet]: nguyên văn mục "II. Nội dung biến động" của Đơn Mẫu 16; Đơn thiếu thì ghép câu cấp đổi + số
  thửa / số tờ (cảnh báo).
- data[address] / data[ownerAddress] viết hoa chữ đầu; họ tên viết tay không hoa ("Phạm thị Lan" → "Phạm Thị Lan"), tên IN
  HOA như thẻ giữ nguyên (như bản 1.012783).
"""

from __future__ import annotations

from app.pipelines.cap_doi_gcn_quyen_su_dung_dat_quang_tri.process.mapper import _ADDRESS, _NAMES, name_case
from app.pipelines.dang_ky_dat_dai_lan_dau_khanh_hoa.process.mapper import _by_name, _parcel_number
from app.pipelines.dinh_chinh_gcn_cap_lan_dau_sai_sot_quang_tri.process import mapper as dinh_chinh

from .schema import EFORM_KHONG_CO, UI_COMP_BY_NAME

NOI_DUNG_THU_TUC = (
    "Đề nghị cấp đổi Giấy chứng nhận do có nhu cầu đo đạc xác định lại kích thước các cạnh, diện tích thửa đất"
)
_NOI_DUNG = "data[noidungyeucaugiaiquyet]"


def noi_dung(values: dict) -> str:
    text = dinh_chinh.noi_dung(values)
    if text:
        return text.rstrip(";, ")
    so_thua, so_to = _parcel_number(values.get("ThuaDat_SoThua")), _parcel_number(values.get("ThuaDat_SoTo"))
    where = ", ".join(part for part in (f"số {so_thua}" if so_thua else "", f"tờ bản đồ số {so_to}" if so_to else "")
                      if part)
    return f"{NOI_DUNG_THU_TUC} {where}" if where else NOI_DUNG_THU_TUC


def enrich(fields: list[dict], options: dict | None = None) -> tuple[list[dict], list[str]]:
    out, warnings = dinh_chinh.enrich(fields, options)
    values = _by_name(fields)
    out = [item for item in out if item["name"] not in EFORM_KHONG_CO and item["name"] != _NOI_DUNG]
    out.append({"name": _NOI_DUNG, "comp": UI_COMP_BY_NAME[_NOI_DUNG], "value": noi_dung(values)})
    for item in out:
        value = item.get("value")
        if item.get("clear") or not isinstance(value, str) or not value:
            continue
        if item["name"] in _ADDRESS:
            item["value"] = value[:1].upper() + value[1:]
        elif item["name"] in _NAMES:
            item["value"] = name_case(value)

    warnings = [text.replace("người sử dụng đất đứng đầu trên Đơn đăng ký biến động",
                             "người sử dụng đất ở mục I Đơn đăng ký biến động Mẫu số 16") for text in warnings]
    filled = {item["name"] for item in out if item.get("value") not in (None, "", False) and not item.get("clear")}
    if not dinh_chinh.noi_dung(values):
        warnings.append("Đơn không ghi mục 'II. Nội dung biến động' — ô 'Nội dung giải quyết' tạm ghi câu đề nghị cấp đổi do "
                        "đo đạc lại; sửa theo Đơn của người dân trước khi nộp.")
    if "data[phoneNumber]" not in filled and not any("điện thoại" in text for text in warnings):
        warnings.append("Đơn không ghi số điện thoại — ô 'Điện thoại liên hệ' (bắt buộc) để trống, hỏi người dân trước khi "
                        "nộp.")
    return out, warnings
