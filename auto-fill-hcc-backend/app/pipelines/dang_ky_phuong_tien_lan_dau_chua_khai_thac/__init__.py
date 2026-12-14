"""Pipeline "Đăng ký phương tiện lần đầu đối với phương tiện chưa khai thác trên đường thủy nội địa" (TTHC 1.004088) —
cổng DVC Bộ Xây dựng dvc.moc.gov.vn (Form.io, engine fillFormStandard dom-* + đính kèm attp-row), nộp tại UBND cấp xã
(ke_khai_links chọn Tỉnh + Phường/Xã như bình thường).

Theo file Mapping_DangKyPhuongTienThuyNoiDia_LanDau_ChuaKhaiThac (DOM thật):
  Phần I     Người nộp (Form.io #1)           → data[chonDoiTuong / fullname / identityNumber / province …] occurrence 0.
  Phần II    eForm Đơn + Bản kê khai (Form.io #2, CÙNG field-key với Phần I) → occurrence 1 cho ô trùng key; panel cá nhân
             / tổ chức, thông tin phương tiện, xác nhận UBND xã, nơi ký.
  Bước 2     Bảng 9 dòng attp-row, cổng tick sẵn cả 9: HĐ mua bán / đóng mới → dòng 4, biên lai lệ phí trước bạ → dòng 5,
             Đơn (+ CCCD, không có dòng riêng) → dòng 6, Bản kê khai điều kiện an toàn → dòng 9; dòng 1, 2, 3, 7, 8 chỉ
             nhận giấy của chính dòng đó, không có thì bỏ tick (``untickUnplannedRows``).
Hỗ trợ cài đặt "Lấy người nộp theo tờ khai" (options.submitterMode="owner_as_submitter"): Phần I = chủ phương tiện (cá
nhân) / người đại diện (tổ chức), khác tài khoản thì mở khoá ô cổng khoá theo VNeID.
"""
