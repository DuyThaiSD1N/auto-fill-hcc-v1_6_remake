"""Pipeline "[Tỉnh Bắc Ninh] Đăng ký tài sản gắn liền với thửa đất đã được cấp Giấy chứng nhận hoặc đăng ký thay đổi về
tài sản gắn liền với đất…" (mã TTHC 1.115474, link kê khai tích Sở).

Cổng dichvucong.bacninh.gov.vn (Liferay + select2, engine content/fill-bacninh.js), trang nộp 4 tab cùng trang
(thuTucHanhChinhId 3848, eformId 2881). Theo file mapping Excel + ảnh ánh xạ đính kèm của người dùng ngày 14/12/2026:

1. ĐƠN (purpose "registration_form"): Đơn đăng ký biến động Mẫu số 18 — ô thân đơn khớp CLASS eform-element-<Key>
   (cùng bộ khoá Mẫu 18 với 1.115460); nơi / ngày khai khớp NAME element_77741/77742 (class trùng phần UBND xác nhận).
   Ô "- Tên" = họ tên + ", sinh năm YYYY"; giấy tờ nhân thân / địa chỉ chép nguyên văn Đơn; mục IV Đơn có (2)(3)(4)…
   mà eForm chỉ có ô (2), (3) → gộp (4) trở đi vào ô (3).
2. ỦY QUYỀN (purpose "authorized_person"): khối doiTuongKhac* = chủ hồ sơ (người đứng Đơn / bên ủy quyền), dùng chung
   mapper của 1.115460; từ 60 tuổi → loại "Người cao tuổi".
3. ĐÍNH KÈM: 8 thành phần TP-H05.* (Đơn, GCN, giấy tờ Điều 148/149, sơ đồ nhà ở, thiết kế công trình trên đất nông
   nghiệp, văn bản gia hạn sở hữu nhà ở nước ngoài, mảnh trích đo, văn bản đại diện) + "File đính kèm khác"; hỗ trợ
   tách giấy theo trang (attach/planner.py).
"""
