"""Pipeline "Thẩm định điều kiện về cơ sở vật chất kỹ thuật, nhân sự và đánh giá đáp ứng thực hành tốt đối với cơ sở có
hoạt động phân phối thuốc, nguyên liệu làm thuốc không vì mục đích thương mại (trường hợp cơ sở có đề nghị); Đánh giá
định kỳ, đánh giá kiểm soát thay đổi …" (mã TTHC 1.014203) — cổng Bộ Y tế (Form.io + bảng thành phần attp-row), nộp tại
SỞ Y tế (ke_khai_links đặt selectSo). Theo bảng mapping Mapping_TTHC_1.014203_DanhGia_GDP_DVC_BoYTe.xlsx (02/12/2026).

CÙNG nền tảng + field-key data[...] với cap_gcn_du_dieu_kien_kinh_doanh_duoc_so_y_te (1.014076). Ba trường hợp (quy
trình chọn trên trang thủ tục trước khi bấm Nộp), mỗi trường hợp một nhóm dòng đính kèm:
  A  Cơ sở phân phối KHÔNG vì mục đích thương mại (CDC, trung tâm y tế…) — dòng 1–3: Hồ sơ tổng thể Mẫu 05/GDP, tài liệu
     pháp lý thành lập cơ sở (QĐ thành lập), văn bản đề nghị cấp GCN GDP. Chủ hồ sơ = người đứng đầu cơ sở, người nộp
     thường là người liên hệ (cán bộ được giao) → nộp thay.
  B  Đánh giá ĐỊNH KỲ — dòng 4–6: văn bản đề nghị cấp GCN GDP/GPP, tài liệu kỹ thuật cập nhật (Hồ sơ tổng thể), báo cáo
     hoạt động 03 năm và duy trì GDP/GPP.
  C  KIỂM SOÁT THAY ĐỔI — dòng 7–8: Báo cáo thay đổi (Mẫu 06/GDP), tài liệu kỹ thuật tương ứng với sự thay đổi (kèm Hồ
     sơ tổng thể đã cập nhật).
Form không có ô riêng cho thông tin cơ sở → tóm tắt vào data[ghiChu] theo trường hợp.

Cấu trúc form:
  Phần I   Người nộp  → data[birthday/gender/identityDate/idIssuePlace/province/district/address/phoneNumber/email/fax]
  Phần II  Chủ hồ sơ  → LUÔN bỏ tích data[isOwnerDossierCheck] rồi điền data[owner*] + data[ghiChu].
  Phần III Thành phần hồ sơ → bảng attp-row 8 dòng (xem attach/).
  Phần IV  receivingKind / lệ phí / cam kết / captcha / hoàn tiền → cổng tự lo hoặc người dùng tự nhập, KHÔNG điền.
"""
from .process import run  # noqa: F401
