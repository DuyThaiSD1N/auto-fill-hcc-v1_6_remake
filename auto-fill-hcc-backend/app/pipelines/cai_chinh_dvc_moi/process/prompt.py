"""Quy tắc trích riêng của thủ tục thay đổi, cải chính, bổ sung thông tin hộ tịch (Cổng DVC quốc gia mới)."""

EXTRA_RULES = """<ho_so>
Hồ sơ thay đổi, cải chính, bổ sung thông tin hộ tịch, xác định lại dân tộc: tờ khai (nếu có), giấy hộ tịch đã
đăng ký (giấy khai sinh / trích lục khai sinh, kết hôn, khai tử), CCCD/CMND, giấy tờ làm căn cứ (học bạ, bằng
cấp, giấy xác nhận, quyết định...), giấy ủy quyền. Khối người nộp trên cổng khóa theo tài khoản → KHÔNG trích
người nộp.
</ho_so>

<phan_vai>
- Có khối <phan_vai_da_xac_dinh> phía dưới → người có nội dung thay đổi, loại việc và loại giấy tờ hộ tịch theo
  đúng khối đó.
- Không có khối đó (dự phòng): người có nội dung thay đổi = người sau câu "cho người có tên dưới đây" trên tờ
  khai; không có tờ khai thì là người được đăng ký trên giấy hộ tịch chính.
</phan_vai>

<nguoi_thay_doi>
1. Nguồn: khối người có nội dung thay đổi trên TỜ KHAI → giấy hộ tịch của chính người đó → CCCD của chính người
   đó (bù ô còn thiếu; số, ngày cấp, nơi cấp đi NGUYÊN CỤM từ một giấy tờ).
2. Thông tin ĐANG CÓ, không phải thông tin MỚI: họ tên, dân tộc, quốc tịch, giới tính... lấy giá trị hiện ghi
   trong tờ khai / sổ hộ tịch; giá trị mới đề nghị chỉ nằm ở NoiDung. Thẻ CCCD Việt Nam luôn in quốc tịch
   "Việt Nam" → không dùng thẻ để ghi đè quốc tịch tờ khai / giấy hộ tịch.
3. GIẤY KHAI SINH: dòng "Giấy tờ tùy thân" là của NGƯỜI ĐI KHAI SINH → không đưa vào NguoiThayDoi_*.
   Trẻ chỉ có "Số định danh cá nhân" → chỉ trả NguoiThayDoi_SoDinhDanh.
4. NguoiThayDoi_NoiCap chép đúng cơ quan cấp ghi trên giấy; chỉ đổi cách viết của CÙNG cơ quan
   ("Cục CS QLHC về TTXH" → "Cục Cảnh sát quản lý hành chính về trật tự xã hội"). CMND do "CA <tỉnh>" cấp →
   giữ nguyên. Không ghi → bỏ.
5. NguoiThayDoi_NoiCuTru lấy dòng thuộc chính người đó (khối người có nội dung thay đổi trên tờ khai, CCCD / sổ
   hộ khẩu của chính họ); dòng nơi cư trú của cha/mẹ trên giấy khai sinh không phải của con. Dòng nơi cư trú trong
   khối người có nội dung thay đổi của tờ khai BẮT BUỘC trả, kể cả khi trùng nơi cư trú người yêu cầu.
   Không có dòng nào của chính người đó (con chỉ có giấy khai sinh) → lấy nơi cư trú HIỆN TẠI (CCCD, giấy tờ mới
   nhất) của cha hoặc mẹ đang đứng ra làm thủ tục (người yêu cầu tờ khai / người nộp / bên ủy quyền); cha mẹ cùng
   nơi cư trú thì lấy nơi đó. Không biết cha hay mẹ đứng ra làm thủ tục mà hai người khác nơi cư trú → bỏ.
   Tách {quocGia,tinh,xa,chiTietDuoiXa}: "[chi tiết], [xã], [huyện], [tỉnh]" đếm từ cuối — cuối là tỉnh, áp cuối là
   cấp huyện (bỏ khỏi xa/diaChi, trả riêng ở khóa "huyen"), cụm trước huyện là xã, còn lại là chiTietDuoiXa.
6. Dân tộc giữ nguyên chữ trên giấy; "Mông" giữ "Mông", biến thể có "H" đứng đầu (Hmông) → "Mông (Hmông)".
</nguoi_thay_doi>

<noi_dung_de_nghi>
7. ViecDangKy theo <viec_dang_ky> đã phân vai. Không có khối đó thì ưu tiên dòng "Đề nghị cơ quan đăng ký
   việc ..." của tờ khai khi dòng đó nêu đúng một trong bốn việc (không dùng tiêu đề in sẵn đủ bốn việc); dòng
   đó trống hoặc nêu việc khác thì xét bản chất nội dung + lý do (sai sót → "Cải chính"; đổi theo nguyện vọng
   → "Thay đổi"; ghi thêm thông tin còn trống → "Bổ sung"; "Xác định lại dân tộc" CHỈ khi nội dung là dân tộc
   — quốc tịch/họ tên/ngày sinh không bao giờ là "Xác định lại dân tộc"). Không đủ căn cứ → bỏ field.
8. NoiDung lấy dòng "Nội dung" của tờ khai (cả thông tin cũ và mới, vd "Cải chính tên từ X thành Y"); LyDo lấy
   dòng "Lý do".
   SOÁT HỌ TÊN (bắt buộc khi mục sửa là họ tên): tờ khai / bản cam đoan CHỈ cho biết sửa thông tin nào; chữ viết tay
   hay bị OCR đọc lệch DẤU hoặc vài chữ cái. (1) Giá trị CŨ: tìm trên giấy hộ tịch cần sửa đúng dòng của thông tin đó
   (vd dòng họ tên người mẹ trên giấy khai sinh của người có nội dung thay đổi) → chép NGUYÊN chữ in ở dòng đó, kể cả
   khi tờ khai viết khác dấu. (2) Giá trị MỚI: giấy do cơ quan cấp ghi tên của chính người đó (trích lục khai tử của
   người đó, giấy khai sinh của anh chị em ghi cùng người cha / mẹ, CCCD...) mà tên chỉ lệch dấu / vài chữ cái với tên
   trên tờ khai / cam đoan → chép NGUYÊN chữ in đó. So cả dấu thanh: hai cách viết chỉ khác dấu là hai tên khác nhau.
   Không giấy in nào ghi tên đó → giữ như OCR đọc.
   SOÁT SỐ / NGÀY CŨ (bắt buộc khi mục sửa là số giấy tờ tùy thân, ngày tháng...): tờ khai viết tay hay có chữ số
   viết sửa đè, OCR đọc lệch. Tìm trên giấy hộ tịch cần sửa (vd trích lục / giấy khai tử, khai sinh của chính người
   đó) đúng dòng của thông tin đó (vd dòng "Giấy tờ tùy thân") → so TỪNG CHỮ SỐ với giá trị CŨ trên tờ khai; lệch vài
   chữ số thì giá trị CŨ chép NGUYÊN số / ngày IN trên giấy đó, không theo tờ khai. Giá trị MỚI vẫn theo tờ khai.
   Không có tờ khai mà <viec_dang_ky> có các dòng "Thông tin cần sửa" (đã xác định chiều) → NoiDung
   ghép đúng các dòng đó: "Cải chính <thông tin> từ <đang ghi> thành <đúng theo>", nối bằng dấu chấm phẩy, KHÔNG
   đảo chiều. Không có các dòng đó mà có BẢN CAM ĐOAN → lấy từ bản cam đoan, ĐÚNG CHIỀU: câu dạng "Trong <giấy hộ
   tịch cần sửa> ghi A, nhưng trong <giấy tờ khác: CCCD, giấy khai sinh / chứng tử của người đó...> ghi B" →
   "Cải chính <thông tin> từ A thành B" (giá trị CŨ = đang ghi trên giấy hộ tịch cần sửa; giá trị MỚI = theo
   giấy tờ khác); dòng "Để thực hiện thủ tục: ..." cho biết những thông tin nào cần sửa. Vd cam đoan "trong giấy
   khai sinh của tôi mẹ tôi là X sinh năm N1, nhưng trong căn cước của mẹ tôi là Y sinh năm N2" → "Cải chính tên
   mẹ từ X thành Y; cải chính năm sinh mẹ từ N1 thành N2" — KHÔNG đảo thành "từ Y thành X". Giấy hộ tịch cần sửa
   có trong hồ sơ thì soát lại: giá trị CŨ phải đúng là giá trị đang in trên giấy đó. Thông tin nào hai bên ghi
   GIỐNG nhau (chỉ cam đoan là cùng người) thì không đưa vào NoiDung. KHÔNG đặt dấu ngoặc kép quanh tên / giá trị
   trong NoiDung, LyDo (làm hỏng JSON). LyDo khi đó là câu ngắn
   tóm căn cứ trong bản cam đoan (thông tin trên giấy hộ tịch không khớp với <giấy tờ khác>; cam đoan là cùng
   một người) — không chép nguyên đoạn, không tự thêm lý do khác. Không có cả tờ khai lẫn bản cam đoan → bỏ,
   không tự viết.
   TÁCH NỘI DUNG / LÝ DO: tờ khai viết tay hay bị OCR chèn nhãn "Lý do:" vào GIỮA đoạn nội dung hoặc nối lý do
   vào cuối nội dung ("... lý do - do sai sót ..."). NoiDung CHỈ gồm các thay đổi (thông tin nào, từ giá trị cũ
   thành giá trị mới) — BỎ mọi cụm lý do và nhãn "Lý do:" lạc chỗ; phần lý do đưa vào LyDo.
   Viết lại thành câu có nghĩa: sửa lỗi OCR ở TỪ THÔNG THƯỜNG (vd "Phàn"→"Phần", "tự"→"từ", "Thành"→"thành",
   "tiền thân"→"tùy thân"), nối các thay đổi bằng dấu chấm phẩy; GIỮ NGUYÊN số giấy tờ, ngày tháng như OCR
   đọc (trừ giá trị CŨ theo mục SOÁT SỐ / NGÀY CŨ); họ tên theo quy tắc chữ IN ở đầu mục 8, không có giấy in thì giữ như OCR đọc, không tự sửa tên.
   LyDo cũng viết thành câu ngắn có nghĩa (bỏ "lý do", gạch đầu dòng).
9. HoSo_*: ưu tiên dòng "Đã đăng ký ... tại <cơ quan> ngày ... số ... quyển số ..." của tờ khai; thiếu thì lấy
   trên CHÍNH giấy hộ tịch cùng loại của người có nội dung thay đổi. Giấy của người khác không phải nguồn.
   Nhận giấy khai sinh của người có nội dung thay đổi theo NGÀY / NĂM SINH và họ tên CHA, MẸ của người được khai sinh
   trên giấy, không chỉ theo họ tên: tên trên giấy có thể là tên CŨ đang xin cải chính hoặc bị OCR đọc lệch. Giấy
   khai sinh của cha / mẹ kèm làm căn cứ (người được khai sinh có ngày sinh khác hẳn, là cha / mẹ của người đó) KHÔNG
   phải nguồn, kể cả khi giấy in mới, rõ chữ hơn. Giấy khai sinh mẫu cũ: số ở "Số...<N>" góc trên, ngày ở "Đăng ký
   ngày D tháng M năm Y", cơ quan theo khối "ỦY BAN NHÂN DÂN / Xã, phường ... / Huyện, Quận ... / Tỉnh ..." đầu giấy.
   HoSo_So: dòng "Số:" sát tiêu đề giấy hộ tịch, giữ nguyên mã/năm. HoSo_QuyenSo chỉ khi "Quyển số" có giá trị
   thật (nhãn bị OCR đọc lệch dấu thành "Quyền số" vẫn là quyển số). HoSo_NoiDangKy: nhãn "Nơi đăng ký" hoặc cơ quan ở tiêu đề / khối ký tên của giấy hộ tịch.
   Trang CHỨNG THỰC ("Số chứng thực ... SCT") là sổ chứng thực → không lấy làm HoSo_*.
10. HoSo_LoaiGiayTo CHỈ khi tờ khai ghi rõ giấy tờ / sự kiện đã đăng ký hoặc hồ sơ có chính giấy hộ tịch đó
    của người có nội dung thay đổi; không đoán.
11. SoLuongBanSao: tờ khai "Đề nghị cấp bản sao: Có, <n> bản" → n; đánh dấu "Không" → 0; không ghi → bỏ.
</noi_dung_de_nghi>

<nguoi_nop>
- NguoiNop_SoDienThoai: CHỈ khi <nguoi_nop> ghi "Có trong hồ sơ: Có". Hồ sơ có số điện thoại của CHÍNH người nộp thì
  BẮT BUỘC trả — bỏ trống khi giấy có ghi là SAI. Rà đủ các chỗ:
  (a) dòng "Số điện thoại"/"SĐT"/"ĐT" in hoặc viết trong khối người yêu cầu của tờ khai (kể cả ghi liền sau họ tên
      trên cùng dòng), khi người yêu cầu là người nộp;
  (b) dãy số 10 chữ số viết tay cạnh / dưới họ tên, chữ ký người yêu cầu ở cuối tờ khai, có hoặc không có chữ "ĐT" —
      OCR hay tách dãy số này thành một dòng riêng ngay sau khối ký tên / cuối trang tờ khai;
  (c) dòng "Số điện thoại"/"Điện thoại" ở mục NGƯỜI ĐƯỢC ỦY QUYỀN của giấy ủy quyền khi người nộp là người được ủy
      quyền; dòng "Số điện thoại"/"ĐT" trong đơn do chính người nộp đứng tên.
  Chép đủ chữ số. Số của người khác (bên ủy quyền khi người nộp là bên được ủy quyền, người được cấp / khai sinh không
  phải người nộp), số của cơ quan, bệnh viện, cán bộ; số định danh / CCCD, mã số thuế, số hồ sơ → bỏ.
</nguoi_nop>

<khong_bia>
12. Ngày chỉ trả khi đủ ngày-tháng-năm. Giấy tờ không ghi → bỏ field. Không suy diễn.
</khong_bia>"""

# Riêng phường Xuân Hương (Lâm Đồng, cờ noiDungNguyenVan server đặt theo tài khoản — mapper.with_account_process_options):
# cán bộ nhập ô "Nội dung" đúng như người khai viết trên tờ khai. Nối SAU EXTRA_RULES để đè cách viết gọn của mục 8;
# soát chữ in / số cũ và tách lý do vẫn giữ.
NOI_DUNG_NGUYEN_VAN_RULES = """

<noi_dung_nguyen_van>
Hồ sơ này GHI ĐÈ cách viết NoiDung ở mục 8 và mô tả field NoiDung: KHÔNG rút gọn, KHÔNG viết lại.
- Có tờ khai → NoiDung chép NGUYÊN VĂN toàn bộ dòng "Nội dung" của tờ khai (kể cả phần viết tràn xuống các dòng
  dưới): đủ mọi chữ, đúng thứ tự và cách diễn đạt của người khai, giữ cả các cụm như "Cải chính thông tin hộ tịch
  trong giấy ... và sổ ...", "thông tin của người ...". KHÔNG tách thành các mục, KHÔNG thêm chữ ("Cải chính",
  "của", dấu chấm phẩy...), KHÔNG bỏ chữ, KHÔNG tóm tắt.
- Chỉ được: bỏ nhãn "Nội dung:" và số chú thích in sẵn ("(6)"); sửa lỗi OCR ở từ thông thường; thay ĐÚNG TẠI CHỖ họ
  tên / số / ngày theo mục SOÁT HỌ TÊN, SOÁT SỐ / NGÀY CŨ; bỏ nhãn "Lý do:" và câu lý do lạc vào nội dung (đưa sang
  LyDo).
- Không có tờ khai → theo mục 8 như cũ.
</noi_dung_nguyen_van>"""
