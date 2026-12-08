"""Map compact source facts → Form.io data[...] cho "Cấp lại Chứng chỉ hành nghề dược" (1.014100).

Phần I / II (tự nộp giữ tích "Người nộp hồ sơ là chủ hồ sơ", nộp thay bỏ tích và điền owner_*; cài đặt "Lấy người
nộp theo tờ khai") dùng NGUYÊN mapper của cấp CCHN dược 1.014092 — field-key và field nguồn trùng khít. Bản này thêm:
  - data[ghiChu] (Phần II) = lý do cấp lại, chép nguyên văn Đơn Mẫu 04 mục 11 (mapping: "nên ghi lý do cấp lại");
  - cảnh báo thiếu giới tính (ô bắt buộc, chỉ CCCD có).
"""

from __future__ import annotations

from app.pipelines.cap_chung_chi_hanh_nghe_duoc.process import mapper as _cap
from app.pipelines.cap_lai_chung_chi_hanh_nghe_duoc.process.schema import UI_COMP_BY_NAME


def enrich(fields: list[dict], options: dict | None = None) -> tuple[list[dict], list[str]]:
    out, warnings = _cap.enrich(fields, options)
    warnings = [w.replace("CCCD/Đơn Mẫu 02/Phiếu LLTP", "CCCD/Đơn Mẫu 04/Chứng chỉ hành nghề dược đã cấp")
                for w in warnings]
    values = _cap._by_name(fields)

    if ly_do := _cap._text(values.get("LyDoCapLai")):
        out.append({"name": "data[ghiChu]", "comp": UI_COMP_BY_NAME["data[ghiChu]"], "value": ly_do})
    else:
        warnings.append("Chưa đọc được lý do cấp lại (Đơn Mẫu 04 mục 11: mất / hư hỏng) — ô \"Ghi chú\" để trống.")

    names = {f["name"] for f in out}
    if not ({"data[gender]", "data[ownerGender]"} & names):
        warnings.append(
            "Ô \"Giới tính\" bắt buộc nhưng Đơn Mẫu 04 và chứng chỉ không ghi giới tính (chỉ CCCD có) — cán bộ chọn tay."
        )
    return out, warnings
