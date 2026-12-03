"""Map facts nguồn sang Form.io bước 1 cổng iGate Quảng Trị (thu hồi GCN đã cấp không đúng quy định, 1.012791).

Phần I/II, khối vợ/chồng, số tờ/số thửa giống đính chính GCN Quảng Trị nên bọc mapper đó
(dinh_chinh_gcn_cap_lan_dau_sai_sot_quang_tri.process.mapper: họ tên đúng chữ trên giấy, giới tính suy từ số định danh,
data[isOwnerDossier] tích khi tự nộp, data[isCheckPostOfficerQBH] luôn tích, có ủy quyền thì không mượn số điện thoại chủ
hồ sơ, xoá ô cổng đổ sẵn theo tài khoản). Khác theo file mapping của thủ tục này:
- data[noidungyeucaugiaiquyet]: nguyên văn mục "Đề nghị cơ quan có thẩm quyền" của Văn bản kiến nghị; không có đoạn đó thì
  ghép tên thủ tục + thửa đất.
- data[diaChiThuaDat]: địa chỉ thửa theo địa danh MỚI (Văn bản kiến nghị / Mảnh trích đo), bỏ phần "(địa chỉ ghi trên Giấy
  chứng nhận: …)"; chỉ có Giấy chứng nhận thì chép nguyên văn địa chỉ trên đó.
"""

from __future__ import annotations

import re
from typing import Any

from app.pipelines.dang_ky_dat_dai_lan_dau_khanh_hoa.process.mapper import _area, _by_name, _parcel_number, _text
from app.pipelines.dinh_chinh_gcn_cap_lan_dau_sai_sot_quang_tri.process import mapper as dinh_chinh
from app.pipelines.giao_thue_chuyen_muc_dich_dat_giao_rung_gia_han_tuyen_quang.process.mapper import place_text

from .schema import UI_COMP_BY_NAME

NOI_DUNG_THU_TUC = (
    "Đề nghị thu hồi Giấy chứng nhận đã cấp không đúng quy định của pháp luật đất đai và cấp lại Giấy chứng nhận"
)
_NOI_DUNG = "data[noidungyeucaugiaiquyet]"
_DIA_CHI_THUA = "data[diaChiThuaDat]"
# "(địa chỉ ghi trên Giấy chứng nhận: …)" Văn bản kiến nghị ghi kèm địa chỉ mới.
_GHI_TREN_GCN = re.compile(r"\s*\([^()]*(?:gi[aấ]y ch[uứ]ng nh[aậ]n|\bgcn\b)[^()]*\)", re.IGNORECASE)
# "A (nay là B)" → B.
_NAY_LA = re.compile(r"\(\s*nay\s+(?:là|thuộc)\s+([^()]+?)\s*\)", re.IGNORECASE)


def _place(value: Any) -> str | None:
    """Chữ nguyên văn, hoặc object địa chỉ (LLM trả theo khuôn chung) -> một dòng."""
    if isinstance(value, dict):
        return place_text(_area(value))
    return (_text(value) or "").strip(" .;,") or None


def _current(value: Any) -> str | None:
    text = _place(value)
    if not text:
        return None
    match = _NAY_LA.search(text)
    if match:
        return match.group(1).strip(" .;,") or None
    return _GHI_TREN_GCN.sub("", text).strip(" .;,") or None


def parcel_address(values: dict) -> str | None:
    """Địa danh mới của Văn bản kiến nghị / Mảnh trích đo; không có thì nguyên văn Giấy chứng nhận."""
    return _current(values.get("ThuaDat_DiaChi")) or _current(values.get("ThuaDat_DiaChiTrenGcn"))


def noi_dung(values: dict) -> str:
    text = dinh_chinh.noi_dung(values)
    if text:
        return text.rstrip(";, ")
    so_thua, so_to = _parcel_number(values.get("ThuaDat_SoThua")), _parcel_number(values.get("ThuaDat_SoTo"))
    where = ", ".join(part for part in (f"thửa đất số {so_thua}" if so_thua else "",
                                         f"tờ bản đồ số {so_to}" if so_to else "") if part)
    return f"{NOI_DUNG_THU_TUC} – {where}" if where else NOI_DUNG_THU_TUC


def enrich(fields: list[dict], options: dict | None = None) -> tuple[list[dict], list[str]]:
    out, warnings = dinh_chinh.enrich(fields, options)
    values = _by_name(fields)
    patched = {_NOI_DUNG: noi_dung(values), _DIA_CHI_THUA: parcel_address(values)}
    out = [item for item in out if item["name"] not in patched]
    for name, value in patched.items():
        if value:
            out.append({"name": name, "comp": UI_COMP_BY_NAME[name], "value": value})
    warnings = [text.replace("người sử dụng đất đứng đầu trên Đơn đăng ký biến động", "người ký Văn bản kiến nghị")
                for text in warnings]
    return out, warnings
