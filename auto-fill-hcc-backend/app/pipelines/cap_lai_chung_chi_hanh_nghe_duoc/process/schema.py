"""Compact schema cho "Cấp lại Chứng chỉ hành nghề dược theo hình thức xét hồ sơ (bị hư hỏng hoặc bị mất)" (1.014100,
cổng Bộ Y tế — Form.io). Field-key data[...] TRÙNG KHÍT cấp CCHN dược 1.014092 (`cap_chung_chi_hanh_nghe_duoc`), thêm
data[ghiChu] (Phần II) = lý do cấp lại theo Đơn mục 11 (file mapping "Mapping Cap lai CCHN duoc - Bo Y te").

HAI vai (thường trùng, có thể NỘP THAY) — giữ tên field như bản 1.014092 để dùng lại mapper:
- NGƯỜI ĐỀ NGHỊ (NguoiDeNghi_*) = CHỦ HỒ SƠ = dược sĩ đề nghị cấp lại → Phần II data[owner*].
- NGƯỜI NỘP (NguoiNop_*) = tài khoản đứng nộp. Tự nộp → TRÙNG người đề nghị.

Nguồn theo mapping (ưu tiên CCCD > Đơn Mẫu 04 > CCHN dược đã cấp): CCHN cũ ghi số / ngày cấp CCCD cũ và địa giới cũ →
chỉ dùng khi hai nguồn kia không có. Giới tính chỉ có trên CCCD.
"""

from app.pipelines.cap_chung_chi_hanh_nghe_duoc.process.schema import UI_COMP_BY_NAME as _UI_CAP

_DON = "Đơn đề nghị cấp lại CCHN dược (Mẫu số 04)"
_CCHN = "Chứng chỉ hành nghề dược đã cấp"

_PERSON_FIELDS = [
    ("HoTen", f"Họ và tên {{who}}. Lấy từ {{src}} (Đơn mục 1 / CCCD / '{_CCHN}' dòng 'Ông/Bà'). IN HOA đúng như giấy."),
    ("NgaySinh", f"Ngày sinh {{who}}, dd/mm/yyyy — CCCD / {_DON} mục 2."),
    ("GioiTinh", 'Giới tính {who}: "Nam" hoặc "Nữ" — CHỈ lấy trên CCCD. Đơn Mẫu 04 và chứng chỉ KHÔNG có giới tính; '
        "không có CCCD thì BỎ field, KHÔNG đoán theo tên hay 'Ông/Bà'."),
    ("SoDinhDanh", f"Số CCCD/căn cước/định danh {{who}} — CCCD hoặc {_DON} mục 5 'Số Thẻ căn cước/Hộ chiếu…'. Chỉ chữ "
        "số; ưu tiên số 12 chữ số."),
    ("NgayCap", f"Ngày cấp thẻ căn cước {{who}} — CCCD (mặt sau) hoặc {_DON} mục 5 'Ngày cấp', dd/mm/yyyy. KHÔNG lấy "
        f"ngày cấp CCCD ghi trên {_CCHN} (thẻ cũ)."),
    ("NoiCap", f'Nơi cấp thẻ {{who}} — {_DON} mục 5 "Nơi cấp" (thẻ CĂN CƯỚC mới: "Bộ Công an"; "CỤC TRƯỞNG CỤC '
        'CẢNH SÁT QUẢN LÝ HÀNH CHÍNH VỀ TRẬT TỰ XÃ HỘI" → "Cục Cảnh sát quản lý hành chính về trật tự xã hội"). KHÔNG '
        f"lấy nơi cấp ghi trên {_CCHN} (thẻ cũ)."),
    ("ThuongTru", f"NƠI THƯỜNG TRÚ {{who}}, object {{{{quocGia,tinh,xa,chiTietDuoiXa}}}} — CCCD (Nơi cư trú / thường trú) "
        f"hoặc {_DON} mục 4 'Nơi đăng ký hộ khẩu thường trú' (KHÔNG lấy mục 3 'Chỗ ở hiện nay'); {_CCHN} ghi địa giới "
        "CŨ (quận, phường cũ) chỉ dùng khi không có hai nguồn kia. chiTietDuoiXa = số nhà / ngõ / đường / tổ / thôn "
        "(KHÔNG kèm phường/xã/huyện/tỉnh)."),
    ("DienThoai", f"Số điện thoại DI ĐỘNG {{who}} — {_DON} mục 6 'Điện thoại'. Chỉ chữ số; KHÔNG lấy số bàn."),
    ("Email", f"Email {{who}} — {_DON} mục 6 'Email (nếu có)'. Không có thì bỏ."),
]

_DENGHI_SRC = f"CCCD / {_DON} / {_CCHN} của NGƯỜI ĐỀ NGHỊ"

FIELDS: list[dict] = []
for _name, _tmpl in _PERSON_FIELDS:
    FIELDS.append({
        "name": f"NguoiDeNghi_{_name}",
        "desc": _tmpl.format(who="NGƯỜI ĐỀ NGHỊ cấp lại CCHN dược (dược sĩ)", src=_DENGHI_SRC),
    })
for _name, _tmpl in _PERSON_FIELDS:
    FIELDS.append({
        "name": f"NguoiNop_{_name}",
        "desc": _tmpl.format(who="NGƯỜI NỘP (chỉ khi nộp thay & có CCCD người nộp)", src="CCCD của NGƯỜI NỘP"),
    })
FIELDS.append({
    "name": "LyDoCapLai",
    "desc": f"Mục 11 'Lý do (mất, hư hỏng)' của {_DON}, chép NGUYÊN VĂN (vd 'Hư hỏng – Chứng chỉ bị ngấm nước, nhòe "
            "mực…'). Không có thì bỏ.",
})

ALLOWED = {f["name"] for f in FIELDS}
ALIASES: dict[str, list[str]] = {}

COMPACT_COMP_BY_NAME = {name: "x-input" for name in ALLOWED}
for _p in ("NguoiDeNghi_", "NguoiNop_"):
    COMPACT_COMP_BY_NAME[f"{_p}NgaySinh"] = "x-date"
    COMPACT_COMP_BY_NAME[f"{_p}NgayCap"] = "x-date"
    COMPACT_COMP_BY_NAME[f"{_p}ThuongTru"] = "x-select-area"

# ---- UI Form.io fields (data[...]) — như 1.014092 + ô Ghi chú của Phần II (chủ hồ sơ). ----
UI_COMP_BY_NAME = {**_UI_CAP, "data[ghiChu]": "dom-input"}
