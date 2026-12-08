"""Schema trích xuất cho 2.000748: bộ field của eForm cũ 1.004859 (`thay_doi_ho_tich`) + hai field riêng.

eForm 2.000748 (Mapping_BoSungHoTich của BA) cùng tên ô với form cũ: Mục I người yêu cầu, Mục II người có nội dung thay
đổi, Mục III nội dung đề nghị. Khác form cũ:
- Quan hệ "Khác" có ô ghi chữ cổng chèn sau khi tích (vd "Cha đẻ") → `NguoiYeuCau_QuanHeCuThe` + ô `nycQuanHeKhac`.
- Chỉ có ô số lượng bản sao `SoLuong` (không có ô tích Có/Không), không có ô phương thức nhận kết quả `TraKQ`.
"""

from app.pipelines.thay_doi_ho_tich.process import schema as _cu

FIELDS: list[dict] = [
    *_cu.FIELDS,
    {"name": "NguoiYeuCau_QuanHeCuThe",
     "desc": "Quan hệ CỤ THỂ của người yêu cầu với người có nội dung thay đổi, chép đúng chữ ghi sau nhãn 'Quan hệ "
             "với người được thay đổi, cải chính, ...' của TỜ KHAI (vd 'Cha đẻ', 'Mẹ đẻ', 'Con', 'Vợ'), bỏ dấu chấm "
             "cuối. Tờ khai ghi 'Bản thân' hoặc không có tờ khai → bỏ field."},
    {"name": "SoLuongBanSao",
     "desc": "Số bản sao đề nghị cấp ở dòng 'Đề nghị cấp bản sao: Có ☒ Không ☐; số lượng: ... bản' của tờ khai: số "
             "nguyên (vd '02 bản' → 2). Tờ khai đánh dấu Không, hoặc không ghi số lượng → bỏ field."},
]

ALLOWED = {f["name"] for f in FIELDS}
ALIASES: dict[str, list[str]] = dict(_cu.ALIASES)

COMPACT_COMP_BY_NAME = {**_cu.COMPACT_COMP_BY_NAME, "NguoiYeuCau_QuanHeCuThe": "x-input", "SoLuongBanSao": "x-input"}

# Ô thật trên eForm 2.000748. Ô ghi quan hệ "Khác" không có tên riêng (cùng name nycQuanHe, engine chèn sau khi tích):
# extension tìm theo cấu trúc qua tên nycQuanHeKhac (fill-legacy LEGACY_OTHER_TEXT_DRIVERS).
UI_COMP_BY_NAME = {
    **{name: comp for name, comp in _cu.UI_COMP_BY_NAME.items() if name not in ("CapBanSao", "TraKQ")},
    "nycQuanHeKhac": "raw",
}
UI_ALIASES = dict(_cu.UI_ALIASES)
