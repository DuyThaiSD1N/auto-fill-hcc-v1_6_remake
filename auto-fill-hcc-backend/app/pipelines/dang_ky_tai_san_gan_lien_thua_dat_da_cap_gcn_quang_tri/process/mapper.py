"""Map facts nguồn sang Form.io bước 1 cổng iGate Quảng Trị (đăng ký tài sản gắn liền với thửa đất đã cấp GCN, 1.013995).

Cùng nguồn (Đơn đăng ký biến động Mẫu 18) và cùng bộ ô với cấp đổi GCN Quảng Trị nên dùng lại bước chuẩn hóa của mapper
đó trên kết quả của đính chính GCN Quảng Trị (dinh_chinh_gcn_cap_lan_dau_sai_sot_quang_tri.process.mapper): giới tính suy từ
số định danh, data[isCheckPostOfficerQBH] luôn tích, không ủy quyền thì người nộp = chủ hồ sơ và tích data[isOwnerDossier],
ô cổng đổ sẵn theo tài khoản mà thiếu nguồn thì trả trống, họ tên viết tay hoa chữ đầu mỗi tiếng, địa chỉ chi tiết hoa chữ
đầu. Khác theo file mapping của thủ tục này:
- data[noidungyeucaugiaiquyet] = câu nội dung ở Đơn mục "3. Nội dung biến động" ("Bổ sung tài sản gắn liền với đất.");
  Đơn không ghi thì điền câu mặc định theo trường hợp giải quyết đã chọn trên cổng (trợ lý truyền options.truongHop =
  "thay_doi" cho quy trình "đăng ký thay đổi về tài sản") và nhắc cán bộ.
- Form "Thông tin chi tiết" (test1/test2/diaChiThuaDat/test4/test5) chỉ có ở quy trình thay đổi tài sản; quy trình đăng
  ký quyền sở hữu không có các ô đó, extension bỏ qua.
"""

from __future__ import annotations

from app.pipelines.cap_doi_gcn_quyen_su_dung_dat_quang_tri.process.mapper import _ADDRESS, _NAMES, name_case
from app.pipelines.dinh_chinh_gcn_cap_lan_dau_sai_sot_quang_tri.process import mapper as dinh_chinh

from .schema import UI_COMP_BY_NAME

DEFAULT_REQUEST = "Bổ sung tài sản gắn liền với đất"
DEFAULT_REQUEST_THAY_DOI = "Đăng ký thay đổi về tài sản gắn liền với đất so với nội dung đã đăng ký"
_NOI_DUNG = "data[noidungyeucaugiaiquyet]"
_PARCEL = ("data[test4]", "data[test5]", "data[diaChiThuaDat]")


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
    if _NOI_DUNG not in filled:
        thay_doi = (options or {}).get("truongHop") == "thay_doi"
        out.append({"name": _NOI_DUNG, "comp": UI_COMP_BY_NAME[_NOI_DUNG],
                    "value": DEFAULT_REQUEST_THAY_DOI if thay_doi else DEFAULT_REQUEST, "default": True})
        warnings.append("Đơn không ghi mục 'Nội dung biến động' — ô 'Nội dung giải quyết' điền câu mặc định, cán bộ sửa "
                        "theo nội dung đăng ký của người dân.")
    if "data[phoneNumber]" not in filled and not any("điện thoại" in text for text in warnings):
        warnings.append("Đơn không ghi số điện thoại — ô 'Điện thoại liên hệ' (bắt buộc) để trống, hỏi người dân trước khi "
                        "nộp.")
    if not filled & set(_PARCEL):
        warnings.append("Chưa có số tờ, số thửa, địa chỉ thửa đất (Giấy chứng nhận / tờ khai lệ phí trước bạ chưa có trong "
                        "hồ sơ) — các ô thửa đất để trống; bổ sung trước khi nộp.")
    warnings = [text.replace("người sử dụng đất đứng đầu trên Đơn đăng ký biến động",
                             "người thứ nhất đứng Đơn đăng ký biến động") for text in warnings]
    return out, warnings
