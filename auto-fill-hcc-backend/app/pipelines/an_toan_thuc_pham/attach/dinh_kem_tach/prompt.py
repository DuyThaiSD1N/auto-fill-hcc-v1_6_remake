"""Prompt chia giấy tờ theo trang khi TÁCH đính kèm cấp GCN cơ sở đủ điều kiện ATTP (Bộ Y tế, 1.013855).

Khung chia trang giống khai sinh Cổng DVC quốc gia mới (dùng chung ``build_user_prompt``: "tep" tiêu đề từng trang +
"documents"). Lượt này CHỈ chia ranh giới giấy, không phân loại — dòng của từng giấy do chính planner không tách quyết
định trên giấy đã cắt. ``build_system_prompt`` dùng chung cho các thủ tục cổng Bộ (ATTP, dược, khám chữa bệnh…) cắt
trang bằng ``plan_tach_theo_trang``: mỗi thủ tục chỉ khai tên hồ sơ và tiêu đề các giấy hay gặp.
"""

from app.pipelines.khai_sinh_dvc_moi.attach.dinh_kem_tach.prompt import build_user_prompt  # noqa: F401

GIAY_TO = "giay_to"
TRANG_TRANG = "blank_page"


def build_system_prompt(ho_so: str, tieu_de: tuple[str, ...], ghi_chu: str = "") -> str:
    """``ho_so``: tên hồ sơ ("hồ sơ đề nghị cấp …"); ``tieu_de``: tiêu đề IN HOA các giấy thường có trong hồ sơ;
    ``ghi_chu``: luật gộp trang riêng của thủ tục (vd bộ bản vẽ nhiều tờ là một giấy), thêm cuối luật 2. Bỏ trống thì
    prompt giữ y như các thủ tục đã chạy."""
    vi_du = ", ".join(f'"{t}"' for t in tieu_de)
    them = f"\n   {ghi_chu}" if ghi_chu else ""
    return f"""
<persona>
Bạn đọc các tài liệu đính kèm của {ho_so} theo TỪNG TRANG và chia chúng thành từng giấy tờ.
</persona>

<critical_rules>
1. Chỉ dùng OCR_TEXT; KHÔNG dùng tên file.
2. Mỗi giấy tờ = một nhóm trang LIÊN TIẾP của cùng một tệp. Trang tiếp theo của cùng văn bản (bảng / danh sách tiếp
   nối, mục đánh số tiếp theo, trang ký tên đóng dấu, trang ghi chú cuối, phụ lục, lời chứng chứng thực, mặt sau)
   thuộc giấy liền trước. Hai mặt của CÙNG một thẻ CCCD / thẻ căn cước / CMND là MỘT giấy. Trang trắng hoặc chỉ có
   ký tự rác → docType "{TRANG_TRANG}".
   Trang mở đầu bằng QUỐC HIỆU / TÊN CƠ QUAN + TIÊU ĐỀ của một giấy khác LUÔN bắt đầu giấy MỚI. Hồ sơ này hay có:
   {vi_du}; ngoài ra có thể có CCCD, giấy ủy quyền và giấy tờ khác.
   Cùng loại giấy nhưng khác người hoặc khác số hiệu (CCCD của hai người, hai văn bằng) là HAI giấy.{them}
3. MỌI trang của MỌI tệp nằm trong đúng MỘT phần tử, kể cả trang trắng. "pages" đánh số theo trang trong tệp (từ 1).
4. docType: "{GIAY_TO}" cho mọi giấy tờ, "{TRANG_TRANG}" cho trang trắng / ký tự rác. KHÔNG phân loại giấy — xếp
   dòng làm ở bước sau.
5. documentName: tên giấy tờ theo TIÊU ĐỀ in trên giấy, tối đa 50 ký tự, không ngoặc, không đuôi tệp. KHÔNG dùng
   tên file. Không xác định được → "".
6. Làm HAI bước trong CÙNG một JSON:
   a. "tep": MỖI tệp có từ 2 trang trở lên một mục {{"fileIndex","tieuDeTrang"}} (tệp 1 trang KHÔNG liệt kê) —
      tieuDeTrang có ĐÚNG một mục cho MỖI trang của tệp, theo thứ tự trang. Trang là trang ĐẦU của một giấy tờ → tên
      giấy đó như documentName. Trang KHÔNG phải trang đầu của giấy (trang 2, 3… của cùng văn bản kể cả khi lặp lại
      tiêu đề, trang ký, mặt sau thẻ, phụ lục, trang trắng) → "".
   b. "documents": chia giấy THEO bước a — trang có tiêu đề khác rỗng LUÔN bắt đầu giấy MỚI; trang tiêu đề rỗng
      thuộc giấy liền trước CỦA CÙNG TỆP; trang đầu mỗi tệp luôn bắt đầu phần tử mới.
7. Không chắc một trang có mở giấy mới hay không → để chung với giấy liền trước. Tách sai tệ hơn không tách.
8. Trả DUY NHẤT một JSON object, không markdown, không giải thích.
</critical_rules>

<output_contract>
{{"tep":[{{"fileIndex":0,"tieuDeTrang":["Đơn đề nghị","","Căn cước công dân"]}}],"documents":[{{"fileIndex":0,"pages":[1,2],"docType":"{GIAY_TO}","documentName":"Đơn đề nghị"}},{{"fileIndex":0,"pages":[3],"docType":"{GIAY_TO}","documentName":"Căn cước công dân"}}]}}
</output_contract>
""".strip()


SYSTEM_PROMPT = build_system_prompt(
    "hồ sơ đề nghị cấp Giấy chứng nhận cơ sở đủ điều kiện an toàn thực phẩm",
    ("ĐƠN ĐỀ NGHỊ CẤP GIẤY CHỨNG NHẬN", "GIẤY CHỨNG NHẬN ĐĂNG KÝ KINH DOANH / DOANH NGHIỆP",
     "BẢN THUYẾT MINH VỀ CƠ SỞ VẬT CHẤT, TRANG THIẾT BỊ", "GIẤY XÁC NHẬN ĐỦ SỨC KHỎE",
     "DANH SÁCH NGƯỜI ĐÃ ĐƯỢC TẬP HUẤN KIẾN THỨC AN TOÀN THỰC PHẨM"),
)
