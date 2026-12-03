EXTRA_RULES = """
<source_and_role_rules>
1. Hồ sơ thường gồm: Văn bản kiến nghị việc cấp Giấy chứng nhận không đúng quy định (Đơn đề nghị thu hồi Giấy chứng nhận)
   do người sử dụng đất ký, kèm tài liệu chứng cứ (Mảnh trích đo địa chính, Biên bản xác định ranh giới, mốc giới thửa
   đất); Giấy chứng nhận đã cấp (bản gốc); có thể có CCCD, giấy ủy quyền. Đọc hết các trang trước khi chốt vai.
2. Các vai, tách tuyệt đối:
   - CHỦ HỒ SƠ: NGƯỜI KIẾN NGHỊ — người viết và ký Văn bản kiến nghị ('Thông tin người kiến nghị', 'Người kiến nghị' ký
     tên), là người sử dụng đất đứng tên trên Giấy chứng nhận.
   - VỢ/CHỒNG (VoChong_*): người CÒN LẠI cùng đứng tên ở mục 'Người sử dụng đất' của Giấy chứng nhận (không phải chủ hồ
     sơ).
   - KHÔNG giữ vai nào: chủ thửa liền kề / chủ Giấy chứng nhận bị cấp chồng lấn được nhắc trong văn bản, các hộ giáp ranh và
     tổ trưởng ký Biên bản xác định ranh giới, cán bộ đo đạc, người ký Mảnh trích đo / Giấy chứng nhận.
   - NGƯỜI NỘP (NguoiNop_*): CHỈ khi có giấy ủy quyền — là BÊN ĐƯỢC ỦY QUYỀN. Văn bản ghi 'Không ủy quyền', tự nộp thì bỏ
     toàn bộ NguoiNop_*.
   Không lấy tài khoản dịch vụ công đang đăng nhập cho vai nào.
3. Thông tin cá nhân của chủ hồ sơ: CCCD → Văn bản kiến nghị → Giấy chứng nhận (Giấy chứng nhận thường chỉ ghi 'sinh năm',
   địa chỉ thường trú theo địa danh cũ: chỉ để đối chiếu, KHÔNG lấy ngày sinh / địa chỉ cũ trên đó).
4. Thửa đất: số thửa, số tờ theo Giấy chứng nhận → Văn bản kiến nghị → Mảnh trích đo. Địa chỉ thửa theo địa danh MỚI của
   Văn bản kiến nghị / Mảnh trích đo / Biên bản (ThuaDat_DiaChi); địa chỉ in trên Giấy chứng nhận chép riêng vào
   ThuaDat_DiaChiTrenGcn.
5. Mọi thuộc tính đi theo ĐÚNG người. Thà bỏ trống còn hơn ghép chéo.
</source_and_role_rules>

<missing_and_normalization_rules>
6. Chỉ trả ngày khi đủ ngày-tháng-năm (nhãn 'Năm sinh' ghi đủ '03/12/2003' vẫn là ngày đủ); chỉ có năm → bỏ field.
7. Số CCCD / CMND, số điện thoại bỏ dấu cách, dấu chấm. Ngày cấp, nơi cấp đi CÙNG số đó; giấy không ghi nơi cấp thì bỏ
   field.
8. Nơi cư trú trả object {quocGia,tinh,xa,chiTietDuoiXa}; bỏ cấp huyện cũ; giữ tổ/thôn trong chiTietDuoiXa.
9. Chỉ trả các key trong schema, không trả tên control UI data[...]. Field không có chứng cứ thì bỏ, không bịa.
</missing_and_normalization_rules>
""".strip()
