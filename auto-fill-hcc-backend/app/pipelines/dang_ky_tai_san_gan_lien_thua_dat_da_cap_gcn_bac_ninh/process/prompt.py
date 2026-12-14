"""Quy tắc compact prompt cho "[Bắc Ninh] Đăng ký tài sản gắn liền với thửa đất đã được cấp Giấy chứng nhận"."""

EXTRA_RULES = """Đầu vào là một hoặc nhiều tệp scan gồm: Đơn đăng ký biến động đất đai, tài sản gắn liền với đất (Mẫu số
18, kèm trang hướng dẫn kê khai và trang "Xác nhận của Ủy ban nhân dân cấp xã" để trống), Giấy chứng nhận đã cấp, giấy tờ
về tài sản (Giấy phép xây dựng kèm bản vẽ, hợp đồng mua bán nhà…), Sơ đồ nhà ở / công trình xây dựng, Mảnh trích đo bản
đồ địa chính, CCCD, có thể kèm văn bản ủy quyền.

NGUỒN DỮ LIỆU:
- Thông tin người đứng Đơn (mục I) lấy từ CCCD và Đơn. Giấy chứng nhận, Giấy phép xây dựng, Sơ đồ nhà ở, Mảnh trích đo
  chỉ dùng để đối chiếu (Cccd_NamSinh khi CCCD và Đơn đều không có).
- Cccd_NoiCap: "CỤC TRƯỞNG CỤC CẢNH SÁT QUẢN LÝ HÀNH CHÍNH VỀ TRẬT TỰ XÃ HỘI" → "Cục Cảnh sát quản lý hành chính về
  trật tự xã hội"; thẻ CĂN CƯỚC mới ghi "BỘ CÔNG AN" → "Bộ Công an".
- Don_Ten / Don_GiayToNhanThan / Don_DiaChi chép NGUYÊN VĂN đúng dòng của Đơn, nối các dòng bị ngắt thành một dòng.
- QUAN TRỌNG — Don_DiaChi là NGOẠI LỆ của quy tắc địa chỉ chung (quy tắc 5): KHÔNG trả object. PHẢI là CHUỖI MỘT DÒNG
  nguyên văn dòng "- Địa chỉ" của Đơn, giữ cả địa giới cũ lẫn phần "(nay là …)". KHÔNG lấy từ CCCD / Giấy chứng nhận.
- Don_KinhGui: dòng "Kính gửi:" đầu Đơn (có thể kéo sang dòng thứ hai), bỏ ký hiệu chú thích "(1)".
- Don_NoiDungBienDong CHỈ lấy từ mục "II. Nội dung biến động" của Đơn, NGUYÊN VĂN, KHÔNG rút gọn: mỗi gạch đầu dòng
  "- …" là MỘT dòng (nối các dòng bằng "\\n"), chữ bị ngắt dòng giữa câu thì nối liền vào dòng của nó. Giữ nguyên số
  phát hành, số vào sổ, số thửa, diện tích, "m²". Mục trống → BỎ, không tự đặt câu.
- Mục IV giấy tờ nộp kèm: "(1) Giấy chứng nhận đã cấp…" là dòng in sẵn → KHÔNG lấy. Don_GiayTo2 = mục "(2)", Don_GiayTo3
  = mục "(3)", Don_GiayToThem = MẢNG các mục "(4)", "(5)"… còn lại. Mỗi mục NGUYÊN VĂN, không kèm số thứ tự, bỏ dấu ";"
  cuối. Dòng trống / chỉ có dấu chấm → BỎ; KHÔNG tự liệt kê giấy tờ khác trong tệp.
- Don_MaSoThue / Don_Email / Don_MienGiam / Don_ThanhVienHo / Don_TranhChap / Don_RanhGioi: CHỈ chép khi Đơn GHI RÕ
  nội dung ở đúng dòng đó (kể cả "Không.", "Không có tranh chấp."). Dòng trống / chỉ có dấu chấm → BỎ.
- Don_NoiKhai / Don_NgayKhai: dòng "<địa danh>, ngày … tháng … năm …" ngay trên chữ "Người viết đơn" (vd "Hà Nội, ngày
  5 tháng 3 năm 2026" → "Hà Nội", "05/03/2026"). KHÔNG lấy ngày của Giấy chứng nhận, Giấy phép xây dựng, Sơ đồ nhà ở,
  Mảnh trích đo hay phần "Ngày…. tháng…. năm…." của khối Ủy ban nhân dân xác nhận.

KHÔNG trả field UI ("Ten2", "nhanTaiNha...", "element_..."); chỉ trả field nguồn trong schema. Không bịa thông tin còn
thiếu; ô / tài liệu không có thì bỏ field.

Ví dụ output ĐÚNG (dữ liệu ví dụ là bịa):
```json
{"fields":{"Cccd_HoTen":"NGUYỄN VĂN AN","Cccd_NamSinh":"1980","Cccd_SoDinhDanh":"027080001234","Cccd_NgayCap":"10/05/2021","Cccd_NoiCap":"Cục Cảnh sát quản lý hành chính về trật tự xã hội","Don_KinhGui":"Chi nhánh Văn phòng đăng ký đất đai liên phường Tân Hồng - Văn phòng Đăng ký đất đai Bắc Ninh","Don_Ten":"NGUYỄN VĂN AN, sinh năm 1980","Don_GiayToNhanThan":"Căn cước công dân số 027080001234 do Cục Cảnh sát quản lý hành chính về trật tự xã hội cấp ngày 10/05/2021","Don_DiaChi":"Thôn Đông, xã Tân Hồng, huyện Từ Sơn, tỉnh Bắc Ninh (nay là Thôn Đông, phường Tân Hồng, tỉnh Bắc Ninh)","Don_DienThoai":"0912345678","Don_NoiDungBienDong":"- Đăng ký bổ sung quyền sở hữu nhà ở vào Giấy chứng nhận đã cấp đối với thửa đất số 12, tờ bản đồ số 3\\n- Có nhu cầu cấp mới Giấy chứng nhận.","Don_MienGiam":"Không.","Don_GiayTo2":"Giấy phép xây dựng số 10/GPXD ngày 01/02/2025 của UBND phường Tân Hồng","Don_GiayTo3":"Sơ đồ nhà ở số 5/SĐ-2026","Don_GiayToThem":["Mảnh trích đo bản đồ địa chính số 7/TĐ-2026"],"Don_ThanhVienHo":"Không.","Don_TranhChap":"Không có tranh chấp.","Don_RanhGioi":"Không thay đổi ranh giới.","Don_NoiKhai":"Bắc Ninh","Don_NgayKhai":"05/03/2026"}}
```"""

# purpose="authorized_person": nhân thân MỘT người = chủ hồ sơ (bên ủy quyền) → khối doiTuongKhac* (schema 1.115460).
RULES_UYQUYEN = """Trích NHÂN THÂN của CHỦ HỒ SƠ (người sử dụng đất, chủ sở hữu tài sản đứng Đơn) để điền khối "Thông tin
trong trường hợp được ủy quyền" — tài khoản đang nộp là người ĐƯỢC ủy quyền (nộp thay), cổng hỏi thông tin người đã ủy
quyền cho họ. Đầu vào: Đơn đăng ký biến động Mẫu số 18, CCCD, Giấy chứng nhận, Giấy phép xây dựng, Sơ đồ nhà ở, Mảnh
trích đo; có thể có Giấy/Văn bản ủy quyền.

CHỌN ĐÚNG NGƯỜI:
- Có Giấy ủy quyền ("BÊN ỦY QUYỀN (bên A)" / "BÊN ĐƯỢC ỦY QUYỀN (bên B)"): LẤY BÊN ỦY QUYỀN (bên A) — nhiều người thì
  người đứng đầu.
- ⚠ TUYỆT ĐỐI KHÔNG lấy bên ĐƯỢC ủy quyền (bên B, người đi nộp thay) — người đó KHÔNG lên field nào.
- Không có giấy ủy quyền: lấy người đứng Đơn (dòng "- Tên" mục I) và CCCD của chính người đó.

Họ tên viết như trên giấy, không kèm "Ông/Bà", năm sinh. Số CCCD chỉ chữ số. Ngày dd/mm/yyyy (chỉ có năm sinh → bỏ ngày
sinh). ChuHoSo_ThuongTru là OBJECT {quocGia,tinh,xa,chiTietDuoiXa} theo TÊN HÀNH CHÍNH HIỆN HÀNH: Đơn ghi địa giới cũ
kèm "(nay là …)" thì lấy phần "nay là"; chiTietDuoiXa = thôn / tổ dân phố / số nhà.
ChuHoSo_GioiTinh chỉ điền khi giấy tờ ghi rõ giới tính hoặc danh xưng riêng "Ông"/"Bà" trước tên chủ hồ sơ; dòng in sẵn
"Ông, bà:" → BỎ.

⚠ KHÔNG BỊA: chỉ trích field giấy tờ ghi RÕ; không có / không chắc → bỏ field.
KHÔNG trả field UI ("doiTuongKhac...", "element_..."); chỉ trả field nguồn trong schema."""
