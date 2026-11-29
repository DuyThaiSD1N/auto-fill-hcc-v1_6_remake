"""Map facts nguồn sang Form.io bước 1 cổng iGate Quảng Trị (đăng ký đất đai, cấp GCN lần đầu đối với tổ chức, 1.012753).

Phần I–III và eform "không phải nộp tiền" trùng 1.013978 Quảng Trị nên bọc mapper đó
(dang_ky_dat_dai_lan_dau_quang_tri.process.mapper: chia vai, họ tên đúng chữ trên giấy, giới tính suy từ số định danh,
test1/test2 = người cùng sử dụng đất, diaChiThuaDat, test4/test5, xoá ô cổng đổ sẵn theo tài khoản). Khác theo file
mapping của thủ tục này:
- data[noidungyeucaugiaiquyet]: "<các đề nghị đánh dấu ở mục 4 Đơn> – thửa đất số …, tờ bản đồ số …, <địa chỉ thửa>"
  (vd "Đề nghị cấp Giấy chứng nhận – thửa đất số 12, tờ bản đồ số 5, Thôn Đông, xã Hòa Bình, tỉnh Quảng Trị").
- Eform "phải nộp tiền" (bố cục Đơn đăng ký biến động): Kính gửi, 1.1 Tên (in hoa), 1.2 Địa chỉ, 3. Nội dung = đề nghị,
  3.2 = thông tin thửa đất ghép từ Đơn mục 2, 4. Lý do = tên thủ tục, 5. nghĩa vụ tài chính theo ô ghi nợ ở mục 4.c,
  6. giấy tờ nộp kèm = Đơn mục 5, ô "có / không có nhu cầu cấp GCN mới" theo mục 4.b. Cổng chỉ hiện một trong hai eform;
  ô của eform kia không có trên trang thì engine bỏ qua.
"""

from __future__ import annotations

import re
from typing import Any

from app.pipelines._shared import fold as _fold
from app.pipelines.dang_ky_dat_dai_lan_dau_khanh_hoa.process.mapper import _area, _by_name, _parcel_number, _text
from app.pipelines.dang_ky_dat_dai_lan_dau_quang_tri.process import mapper as lan_dau
from app.pipelines.dang_ky_dat_dai_lan_dau_quang_tri.process.mapper import _area_m2, parcel_address, person_as_written
from app.pipelines.giao_thue_chuyen_muc_dich_dat_giao_rung_gia_han_tuyen_quang.process.mapper import place_text

from .schema import UI_COMP_BY_NAME

NOI_DUNG_THU_TUC = "Đăng ký đất đai, cấp Giấy chứng nhận quyền sử dụng đất lần đầu"
LY_DO = "Đăng ký đất đai, cấp Giấy chứng nhận lần đầu"
_NOI_DUNG = "data[noidungyeucaugiaiquyet]"
# "a) Đề nghị …", "☑ Đề nghị …", "- Đề nghị …" -> "Đề nghị …".
_LEAD = re.compile(r"^\s*(?:[a-dđ]\)\s*|[-–•☑☒✓✔xX]\s+)+")
_TRAILING_BOX = re.compile(r"\s*[☐☑☒✓✔]+\s*$")


def _joined(value: Any) -> str | None:
    """Chuỗi, hoặc list LLM trả theo từng dòng -> nối '; ' (bỏ gạch đầu dòng)."""
    items = value if isinstance(value, list) else [value]
    parts = [re.sub(r"^\s*[-–•]\s*", "", _text(item) or "").strip(" ;") for item in items]
    return "; ".join(part for part in parts if part) or None


def de_nghi(values: dict) -> list[str]:
    """Các đề nghị được đánh dấu ở mục 4 Đơn (LLM trả list hoặc chuỗi nối '; ')."""
    raw = values.get("Don_DeNghi")
    items = raw if isinstance(raw, list) else re.split(r"\s*[;\n]\s*", _text(raw) or "")
    out: list[str] = []
    for item in items:
        text = _TRAILING_BOX.sub("", _LEAD.sub("", _text(item) or "")).strip(" .;,")
        if text and _fold(text) not in {_fold(seen) for seen in out}:
            out.append(text[:1].upper() + text[1:])
    return out


def _wants(requests: list[str], phrase: str) -> bool:
    return any(phrase in _fold(item) for item in requests)


def noi_dung(values: dict, requests: list[str]) -> str:
    head = "; ".join(requests) or NOI_DUNG_THU_TUC
    parts = []
    so_thua, so_to = _parcel_number(values.get("ThuaDat_SoThua")), _parcel_number(values.get("ThuaDat_SoTo"))
    if so_thua:
        parts.append(f"thửa đất số {so_thua}")
    if so_to:
        parts.append(f"tờ bản đồ số {so_to}")
    address = parcel_address(values, with_old=False)
    if address:
        parts.append(address)
    return head + (" – " + ", ".join(parts) if parts else "")


def thua_dat_text(values: dict) -> str | None:
    """3.2 "Nội dung sau khi biến động": thông tin thửa đất theo Đơn mục 2, mỗi ý một cụm, nối '; '."""
    so_thua, so_to = _parcel_number(values.get("ThuaDat_SoThua")), _parcel_number(values.get("ThuaDat_SoTo"))
    area, shared, own = (_area_m2(values.get(name)) for name in
                         ("ThuaDat_DienTich", "ThuaDat_SuDungChung", "ThuaDat_SuDungRieng"))
    purpose, since = _text(values.get("ThuaDat_LoaiDat")), _text(values.get("ThuaDat_ThoiDiemSuDung"))
    term = _text(values.get("ThuaDat_ThoiHan"))
    parts = [
        f"Thửa đất số: {so_thua}" if so_thua else "",
        f"Tờ bản đồ số: {so_to}" if so_to else "",
        f"Địa chỉ: {address}" if (address := parcel_address(values, with_old=True)) else "",
        ", ".join(part for part in (f"Diện tích: {area} m²" if area else "",
                                    f"sử dụng chung: {shared} m²" if shared else "",
                                    f"sử dụng riêng: {own} m²" if own else "") if part),
        ", ".join(part for part in (f"Mục đích sử dụng: {purpose}" if purpose else "",
                                    f"từ thời điểm: {since}" if since else "") if part),
        f"Thời hạn sử dụng: {term}" if term else "",
    ]
    return "; ".join(part for part in parts if part) or None


def enrich(fields: list[dict], options: dict | None = None) -> tuple[list[dict], list[str]]:
    out, warnings = lan_dau.enrich(fields, options)
    values = _by_name(fields)
    requests = de_nghi(values)
    for item in out:
        if item["name"] == _NOI_DUNG:
            item["value"] = noi_dung(values, requests)
    seen = {item["name"] for item in out}

    def add(name: str, value: Any) -> None:
        if name in seen or value in (None, "", {}, []):
            return
        out.append({"name": name, "comp": UI_COMP_BY_NAME[name], "value": value})
        seen.add(name)

    # --- Eform "phải nộp tiền" (bố cục Đơn đăng ký biến động) ---
    owner = person_as_written(values, "ChuHoSo")
    add("data[textField]", _joined(values.get("Don_KinhGui")))
    add("data[textField3]", owner["name"].upper() if owner["name"] else None)
    add("data[textField4]", place_text(_area(values.get("ChuHoSo_NoiCuTru"))))
    add("data[textArea1]", "; ".join(requests))
    add("data[textArea2]", thua_dat_text(values))
    add("data[textField8]", LY_DO)
    if requests:
        ghi_no = _wants(requests, "ghi no tien su dung dat")
        add("data[textArea3]", "Đề nghị ghi nợ tiền sử dụng đất" if ghi_no else "Không đề nghị ghi nợ tiền sử dụng đất")
        cap_gcn = _wants(requests, "cap giay chung nhan")
        add("data[checkbox]", cap_gcn)
        add("data[checkbox1]", not cap_gcn)
    add("data[textArea4]", _joined(values.get("Don_GiayToKem")))
    return out, warnings
