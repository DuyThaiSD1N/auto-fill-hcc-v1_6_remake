"""Pipeline "Cấp mới chứng chỉ hành nghề hoạt động xây dựng" (TTHC 1.013237) — cổng DVC Bộ Xây dựng dvc.moc.gov.vn
(Form.io, engine fillFormStandard dom-* + đính kèm attp-row 6 dòng), nộp tại Sở Xây dựng tỉnh.

Theo file Mapping_TTHC_CCHN_XayDung_G17.000149 (hai trường hợp cùng một eForm G17.000149):
  TH A  Cá nhân, cấp mới : chonDoiTuong = Cá nhân, bảng quá trình hoạt động chuyên môn (datagrid), đính TP1/2/3/5.
  TH B  Tổ chức, cấp lại : chonDoiTuong = Tổ chức (panel doanh nghiệp theo công văn của tổ chức), mục 10 chứng chỉ cũ +
                           lý do cấp lại, không kê khai quá trình; đính TP1 (Đơn + công văn) / TP2 / TP4 (bản gốc CCHN).
  Phần I    Người nộp            → data[...] phẳng (fullname, identityNumber, province/district/address…).
  Phần I-b  Tổ chức nộp hồ sơ    → data[organization/taxCode/province1/…] khi có công văn của tổ chức.
  Phần II   Đơn đề nghị Mẫu 01   → data[container][...] (NĐ 212/2026/NĐ-CP).
  Bước 2    Bảng 6 dòng attp-row; cổng tick sẵn cả 6 dòng → bỏ tick dòng không có giấy.
"""
