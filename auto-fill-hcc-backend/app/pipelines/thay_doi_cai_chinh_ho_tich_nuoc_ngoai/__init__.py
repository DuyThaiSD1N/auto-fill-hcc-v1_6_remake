"""Thay đổi, cải chính, bổ sung thông tin hộ tịch, xác định lại dân tộc có yếu tố nước ngoài (2.000748).

Trang chi tiết DVCQG chọn cơ quan xong chuyển sang cổng Bộ Tư pháp dichvucongnganhtuphap.moj.gov.vn/nop-ho-so/<id>?
maThuTuc=2.000748 (wizard 4 bước như khai tử có yếu tố nước ngoài 1.001766). Bước "Kê khai thông tin" là eForm hộ tịch
cùng bộ ô với form cũ của 1.004859 (HoVaTenC, nycQuanHe, ntdHoTen, viecDangKy, noiDungDK… — theo Mapping_BoSungHoTich của
BA) nên process dùng lại lõi `thay_doi_ho_tich`, chỉ thêm ô ghi quan hệ "Khác", số lượng bản sao và luật chép nguyên văn.
Bước "Thành phần hồ sơ": dòng 1 mẫu hộ tịch điện tử cổng tự sinh, dòng 2 giấy tờ làm căn cứ, dòng 3 văn bản ủy quyền.
"""
