"""Map facts nguồn sang Form.io bước 1 cổng iGate Khánh Hòa (đăng ký thay đổi biện pháp bảo đảm bằng QSDĐ, 1.011442).

Ba khối người nộp / chủ hồ sơ / thửa đất giống đăng ký tài sản Khánh Hòa nên bọc mapper đó
(dang_ky_tai_san_gan_lien_thua_dat_da_cap_gcn_khanh_hoa.process.mapper), như đăng ký / xóa biện pháp bảo đảm Khánh Hòa: có
ủy quyền thì Phần I là bên được ủy quyền, không thì Phần I = Phần II = bên bảo đảm; ô cổng đổ sẵn theo tài khoản mà giấy
không có thì trả trống. Theo file mapping (hồ sơ mẫu Nguyễn Thị Tính):
- Phường/xã theo địa danh hiện hành (Phiếu "xã Liên Bão"; CCCD / Giấy chứng nhận "Việt Đoàn" tự đổi sang Xã Liên Bão);
  data[address] = phần dưới xã ("Xóm 2, Thôn Liên Ấp").
- data[diaChiThuaDat] = địa chỉ thửa nguyên văn Giấy chứng nhận; data[SoThuaDat]/[SoToBanDo] theo Giấy chứng nhận (hồ sơ kỹ
  thuật thửa đất lập theo bản đồ cũ, không lấy).
- data[noidungyeucaugiaiquyet] = NGUYÊN VĂN Phiếu mục 3; Phiếu không đọc được thì câu mặc định (kèm văn bản căn cứ nếu có)
  và nhắc cán bộ.
- Người yêu cầu đăng ký ở Phiếu mục 1 là ngân hàng (bên nhận bảo đảm) thì số điện thoại mục đó không vào ô của người nào.
"""

from __future__ import annotations

from typing import Any

from app.pipelines._shared import fold as _fold
from app.pipelines.dang_ky_dat_dai_lan_dau_khanh_hoa.process.mapper import _by_name, _phone, _text
from app.pipelines.dang_ky_tai_san_gan_lien_thua_dat_da_cap_gcn_khanh_hoa.process import mapper as tai_san

from .schema import UI_COMP_BY_NAME

NOI_DUNG_MAC_DINH = "Đăng ký thay đổi nội dung biện pháp bảo đảm bằng quyền sử dụng đất, tài sản gắn liền với đất"
_NOI_DUNG = "data[noidungyeucaugiaiquyet]"
_PHONE_FACTS = ("ChuHoSo_DienThoai", "NguoiNop_DienThoai")


def requester_is_bank(values: dict) -> bool:
    """Phiếu mục 1 đánh dấu "Bên nhận bảo đảm" (ngân hàng đứng tên người yêu cầu đăng ký)."""
    return "nhan bao dam" in _fold(_text(values.get("NguoiYeuCau_Vai")) or "")


def noi_dung(values: dict) -> tuple[str, bool]:
    """(nội dung, là câu mặc định). Nguyên văn Phiếu mục 3; thiếu thì câu mặc định kèm văn bản căn cứ."""
    verbatim = tai_san._multiline(values.get("Phieu_NoiDungThayDoi"))
    if verbatim:
        return verbatim, False
    basis = (_text(values.get("ThayDoi_CanCu")) or "").strip(" .;,")
    return NOI_DUNG_MAC_DINH + (f" theo {basis}" if basis else ""), True


def _without_bank_phone(fields: list[dict], values: dict) -> tuple[list[dict], bool]:
    """Bỏ số điện thoại của ngân hàng (người yêu cầu ở Phiếu mục 1) khỏi facts của người nộp / chủ hồ sơ."""
    bank_phone = _phone(values.get("NguoiYeuCau_DienThoai")) if requester_is_bank(values) else None
    if not bank_phone:
        return fields, False
    kept = [item for item in fields
            if not (item.get("name") in _PHONE_FACTS and _phone(item.get("value")) == bank_phone)]
    return kept, len(kept) != len(fields)


def enrich(fields: list[dict], options: dict | None = None) -> tuple[list[dict], list[str]]:
    values = _by_name(fields)
    fields, dropped_bank_phone = _without_bank_phone(fields, values)
    out, warnings = tai_san.enrich(fields, options)
    out = [item for item in out if item["name"] != _NOI_DUNG]
    text, is_default = noi_dung(values)
    item: dict[str, Any] = {"name": _NOI_DUNG, "comp": UI_COMP_BY_NAME[_NOI_DUNG], "value": text}
    if is_default:
        item["default"] = True
        warnings.append("Chưa đọc được Phiếu yêu cầu Mẫu 02a mục 3 (nội dung yêu cầu đăng ký thay đổi) — ô 'Nội dung yêu "
                        "cầu giải quyết' đang để câu chung, cán bộ ghi lại đúng nội dung thay đổi.")
    out.append(item)
    warnings = [text.replace("người đứng Đơn đăng ký biến động", "bên bảo đảm ở Phiếu yêu cầu Mẫu 02a")
                for text in warnings]
    if dropped_bank_phone:
        warnings.append("Số điện thoại ở Phiếu mục 1 là của ngân hàng (bên nhận bảo đảm) — không điền vào ô của người nộp "
                        "/ chủ hồ sơ; hỏi số của bên bảo đảm.")
    return out, warnings
