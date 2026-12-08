"""Pipeline "Cấp lại Chứng chỉ hành nghề dược theo hình thức xét hồ sơ (trường hợp bị hư hỏng hoặc bị mất)" — mã
1.014100, cổng Bộ Y tế dichvucongbyt.moh.gov.vn (Form.io), nộp tại Sở Y tế.

CÙNG nền tảng, field-key data[...] và engine (fillFormStandard dom-* + attach attp-row) với cấp CCHN dược 1.014092
(`cap_chung_chi_hanh_nghe_duoc`): process dùng lại mapper tự nộp / nộp thay của bản đó, chỉ đổi nguồn (Đơn đề nghị
cấp lại Mẫu số 04 + Chứng chỉ hành nghề dược đã cấp + CCCD) và thêm ô "Ghi chú" = lý do cấp lại (Đơn mục 11). Bảng
thành phần hồ sơ 2 dòng: Đơn có ảnh chân dung / Chứng chỉ đã được cấp (trừ trường hợp bị mất).
"""
