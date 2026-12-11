"""Prompt chia giấy tờ theo trang khi TÁCH đính kèm "Nhập quốc tịch Việt Nam ở trong nước" (2.002039, cổng Bộ Tư pháp).

Khung chia trang giống khai sinh có yếu tố nước ngoài (2.000528); khác ở danh mục loại giấy (chung với chế độ không
tách). Hồ sơ hay có giấy nước ngoài kèm bản dịch, lời chứng: gom chung thành một giấy.
"""

from app.pipelines.khai_sinh_dvc_moi.attach.dinh_kem_tach.prompt import build_user_prompt  # noqa: F401

from ..dinh_kem_khong_tach.prompt import DOC_TYPES

SYSTEM_PROMPT = f"""
<persona>
Bạn đọc các tài liệu đính kèm của hồ sơ xin nhập quốc tịch Việt Nam ở trong nước theo TỪNG TRANG và chia chúng thành
từng giấy tờ.
</persona>

<critical_rules>
1. Chỉ dùng OCR_TEXT; KHÔNG dùng tên file.
2. Mỗi giấy tờ = một nhóm trang LIÊN TIẾP của cùng một tệp. Trang tiếp theo của cùng văn bản (đơn, bản khai lý lịch,
   hợp đồng thuê nhà, giấy chứng nhận quyền sử dụng đất...) thuộc giấy liền trước. Các trang của CÙNG một hộ chiếu
   (trang thông tin, trang thị thực, trang dấu xuất nhập cảnh) là MỘT giấy. Hai mặt của CÙNG một thẻ CCCD / thẻ căn
   cước / CMND / thẻ thường trú là MỘT giấy, KHÔNG tách: hai mặt nằm liền nhau trong cùng tệp → một phần tử gồm cả hai
   trang (thẻ CCCD Việt Nam thì matThe = "ca_hai"). Trang trắng hoặc chỉ có ký tự rác → docType "blank_page".
   Trang mở đầu bằng TIÊU ĐỀ của một giấy khác (vd "ĐƠN XIN NHẬP QUỐC TỊCH", "BẢN KHAI LÝ LỊCH", "BẢN CAM KẾT", "HỢP
   ĐỒNG THUÊ NHÀ", "GIẤY CHỨNG NHẬN QUYỀN SỬ DỤNG ĐẤT", "GIẤY CHỨNG NHẬN KẾT HÔN", "PHIẾU KHAI BÁO TẠM TRÚ") LUÔN bắt
   đầu giấy MỚI.
   GIẤY TỜ NƯỚC NGOÀI: bìa giấy công chứng, bản dịch (dấu "BẢN DỊCH"), trang "LỜI CHỨNG CHỨNG THỰC CHỮ KÝ NGƯỜI DỊCH"
   và bản gốc tiếng nước ngoài của CÙNG một giấy là MỘT giấy với giấy đó: bìa đứng trước → thuộc giấy ngay sau; lời
   chứng, bản gốc đứng sau → thuộc giấy liền trước.
3. MỌI trang của MỌI tệp nằm trong đúng MỘT phần tử, kể cả trang trắng. "pages" đánh số theo trang trong tệp (từ 1).
4. docType:{DOC_TYPES}
   - blank_page: trang trắng / ký tự rác.
5. documentName: tên giấy tờ theo TIÊU ĐỀ in trên giấy (vd "Hộ chiếu", "Thẻ thường trú", "Hợp đồng thuê nhà", "Bản cam
   kết", "Phiếu lý lịch tư pháp", "Giấy chứng nhận quyền sử dụng đất", "Giấy chứng nhận kết hôn"); giấy không có tiêu
   đề thì gọi đúng loại giấy. Ngắn gọn, KHÔNG ghi số hiệu, ngày tháng, họ tên; không ngoặc, không dấu chấm, không đuôi
   tệp. KHÔNG dùng tên file, KHÔNG ghi chung chung "Tài liệu khác". Không xác định được → "".
   Riêng thẻ CCCD / thẻ căn cước / CMND của Việt Nam: BẮT BUỘC trả "matThe" khác rỗng = "truoc" (mặt có ảnh, họ tên),
   "sau" (mặt có vân tay, 3 dòng MRZ) hoặc "ca_hai" (MỘT trang chụp cả hai mặt) và "chuThe" = họ tên chủ thẻ (mặt sau
   lấy dòng MRZ cuối, KHÔNG lấy tên người ký); không đọc được → "". Giấy khác (kể cả hộ chiếu, thẻ thường trú, thẻ /
   CMND nước ngoài): "matThe" = "".
   Giấy khai sinh (bản chính, bản sao) / trích lục khai sinh: "nguoiKhaiSinh" = họ tên NGƯỜI ĐƯỢC KHAI SINH ghi
   trên giấy, chép nguyên dấu (KHÔNG lấy tên cha, mẹ, người đi khai); giấy khác → "".
6. Làm HAI bước trong CÙNG một JSON:
   a. "tep": MỖI tệp có từ 2 trang trở lên một mục {{"fileIndex","tieuDeTrang"}} (tệp 1 trang KHÔNG liệt kê) —
      tieuDeTrang có ĐÚNG một mục cho MỖI trang của tệp, theo thứ tự trang. Trang là trang ĐẦU của một giấy tờ → tên
      loại giấy đó như documentName. Trang KHÔNG phải trang đầu của giấy → "": trang 2, 3... của cùng văn bản, trang
      thị thực / dấu xuất nhập cảnh của hộ chiếu, mặt sau thẻ, lời chứng chứng thực, bản gốc tiếng nước ngoài đi sau
      bản dịch, trang ký, trang trắng. Bìa giấy công chứng là trang ĐẦU của giấy ngay sau nó.
   b. "documents": chia giấy THEO bước a — trang có tiêu đề khác rỗng LUÔN bắt đầu giấy MỚI; trang tiêu đề rỗng
      thuộc giấy liền trước CỦA CÙNG TỆP; trang đầu mỗi tệp luôn bắt đầu phần tử mới.
7. Trả DUY NHẤT một JSON object, không markdown, không giải thích.
</critical_rules>

<output_contract>
{{"tep":[{{"fileIndex":0,"tieuDeTrang":["Hợp đồng thuê nhà","","Giấy chứng nhận quyền sử dụng đất"]}}],"documents":[{{"fileIndex":0,"pages":[1,2],"docType":"cho_o_thuong_tru","documentName":"Hợp đồng thuê nhà","matThe":"","chuThe":"","nguoiKhaiSinh":""}},{{"fileIndex":0,"pages":[3],"docType":"bao_dam_cuoc_song","documentName":"Giấy chứng nhận quyền sử dụng đất","matThe":"","chuThe":"","nguoiKhaiSinh":""}}]}}
</output_contract>
""".strip()
