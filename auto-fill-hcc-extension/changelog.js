// Lịch sử cập nhật extension — SỬA TAY khi phát hành bản mới:
//   thêm 1 mục lên ĐẦU mảng, đổi "version" cho khớp manifest.json (version mới nhất = đang dùng).
// Chỉ dữ liệu, không logic. Được nạp trước popup.js (biến toàn cục APP_RELEASES).
const APP_RELEASES = [
  {
    version: "1.32.4",
    date: "15/12/2026",
    items: [
      "Bỏ mục \"Theo dõi ca sửa lỗi\" trong Cài đặt: không cần bật gì nữa, trang cổng ở các bước làm hồ sơ vẫn được ghi tự động (chỉ nội dung trang, không chụp ảnh màn hình) để đội hỗ trợ tra lỗi.",
    ],
  },
  {
    version: "1.32.3",
    date: "14/12/2026",
    items: [
      "Thêm nút \"Đăng xuất khỏi dịch vụ công\" ở chân panel: xoá dữ liệu đăng nhập cũ của VNeID, Dịch vụ công, Bộ Công an rồi mở lại trang chủ Dịch vụ công khi đăng nhập bị chặn hoặc xoay mãi (bấm hai lần để xác nhận).",
      "Thêm thủ tục đăng ký giám sát việc giám hộ (3.000323), đăng ký phương tiện thủy nội địa lần đầu chưa khai thác (1.004088); Bắc Ninh thêm đăng ký tài sản gắn liền với thửa đất đã cấp Giấy chứng nhận (1.115474).",
      "Trích lục hộ tịch: hồ sơ chỉ có tờ khai đăng ký sự kiện thì chọn đúng loại trích lục và cơ quan đăng ký theo tờ khai.",
    ],
  },
  {
    version: "1.32.2",
    date: "14/12/2026",
    items: [
      "Ghi lại trang cổng ở các bước làm hồ sơ (điền, đính kèm, thông báo lỗi của cổng, nộp) để đội hỗ trợ tra nhanh khi cán bộ báo lỗi.",
    ],
  },
  {
    version: "1.32.1",
    date: "14/12/2026",
    items: [
      "Tách hồ sơ chứng thực nhiều bản: máy tự giữ nhịp mở hồ sơ kế để cổng tư pháp không đá phiên VNeID; bị đá thì dừng ngay tại hồ sơ đó, đăng nhập lại là tự làm tiếp.",
      "Khánh Hòa: các thủ tục đất đai đổi mã theo Quyết định 4365/QĐ-UBND nhận đúng trên trang Cổng DVC quốc gia mới.",
      "Nơi sinh: thêm bệnh viện 8 tỉnh miền Bắc, đủ bệnh viện Ninh Bình và Hưng Yên sau sáp nhập; tên thôn, khu phố Quảng Trị sau sắp xếp.",
    ],
  },
  {
    version: "1.32",
    date: "14/12/2026",
    items: [
      "Thêm thủ tục thành lập công ty TNHH một thành viên (2.001583): điền các trang trên cổng đăng ký doanh nghiệp, một tệp gộp cả bộ hồ sơ tự đính đúng từng loại tài liệu.",
      "Thêm 6 thủ tục toàn quốc (bản tin, du lịch, trang thông tin điện tử, chứng chỉ hành nghề dược); Lào Cai thêm 3 thủ tục biện pháp bảo đảm; Quảng Trị thêm 3 thủ tục đầu tư; Lai Châu thêm 1 thủ tục cấp lại Giấy chứng nhận.",
      "Bắc Ninh: nút điền người được ủy quyền cho đăng ký đất đai lần đầu (1.115443) và tính / tính lại tiền sử dụng đất (1.115148).",
      "Đăng ký hộ kinh doanh: cổng đưa về Trang chủ hoặc màn đầu giữa chừng thì tự làm lại hồ sơ từ đầu; chấm dứt hoạt động không còn trống ô lý do giải thể.",
      "Cấp bản sao trích lục hộ tịch (form cũ): điền theo mẫu mới của cổng (họ tên vợ / chồng, cha / mẹ), tick đúng \"Bản thân\", \"Bố đẻ\".",
      "Đính kèm: cổng chưa nhận tệp thì báo rõ tệp nào chưa đính được; tự dọn tệp tạm, báo rõ khi ổ đĩa máy đầy.",
      "Dân tộc Bru - Vân Kiều chọn đúng trên mọi cổng; cổng Bộ VHTTDL điền đúng ô có nhãn lặp; iGate Khánh Hòa nhận đúng thủ tục có số quy trình.",
    ],
  },
  {
    version: "1.31.10",
    date: "13/12/2026",
    items: [
      "Đăng ký thành lập công ty TNHH một thành viên (2.001583): điền các khối dữ liệu trên cổng đăng ký doanh nghiệp, có trang \"Thông tin về chủ sở hữu\".",
      "Đính kèm hồ sơ công ty: một tệp gộp cả bộ (Giấy đề nghị, Điều lệ, Danh sách chủ sở hữu hưởng lợi) tự tải lên đúng từng loại tài liệu, tệp lẻ trùng nội dung không tải thêm.",
    ],
  },
  {
    version: "1.31.9",
    date: "11/12/2026",
    items: [
      "Dân tộc Bru - Vân Kiều: giấy tờ ghi \"Bru\", \"Bru Vân Kiều\", \"Bru-Vân Kiều\" hay \"Vân Kiều\" đều chọn đúng dân tộc trên mọi cổng, không còn rơi vào \"Khác\".",
      "Cổng Bộ Văn hóa, Thể thao và Du lịch: điền được ô có nhãn lặp trong cùng một khối và ô có nhãn in khác bản mẫu (cấp Giấy chứng nhận đủ điều kiện kinh doanh hoạt động thể thao).",
      "Nhận đúng thủ tục trên iGate Khánh Hòa khi trang ghi mã kèm số quy trình (vd \"Quy trình: 1.117042.01\").",
      "Đăng ký đất đai lần đầu Bắc Ninh (1.115443): thêm nút điền khối \"Thông tin trong trường hợp được ủy quyền\" theo chủ hồ sơ.",
    ],
  },
  {
    version: "1.31.8",
    date: "10/12/2026",
    items: [
      "Đăng ký hộ kinh doanh: cổng đưa ra khỏi hồ sơ, về màn \"Chọn loại đăng ký trực tuyến\" hoặc \"Tìm kiếm Hộ kinh doanh\" giữa chừng (kể cả lúc đang đính kèm) thì cũng tự làm lại hồ sơ mới từ đầu như khi bị đưa về Trang chủ, không còn đứng im ở \"Đang khai loại tài liệu…\".",
    ],
  },
  {
    version: "1.31.7",
    date: "10/12/2026",
    items: [
      "Đính kèm: cổng chưa nhận tệp (vd cổng Nông nghiệp và Môi trường) thì báo rõ tệp nào chưa đính kèm được, không còn báo đã đính đủ trong khi trên cổng chưa có tệp.",
    ],
  },
  {
    version: "1.31.6",
    date: "10/12/2026",
    items: [
      "Đăng ký hộ kinh doanh: cổng đưa về Trang chủ giữa chừng thì tự vào lại \"Đăng ký Hộ kinh doanh\" và làm lại hồ sơ mới từ đầu (tối đa 3 lần), không còn đứng im.",
    ],
  },
  {
    version: "1.31.5",
    date: "10/12/2026",
    items: [
      "Đính kèm tách nhiều tab: tự dọn các tệp tạm còn sót lại sau những lần đính kèm dở dang, tránh làm đầy ổ đĩa máy tính.",
      "Khi ổ đĩa máy tính đầy, trợ lý báo rõ bằng tiếng Việt và hướng dẫn cán bộ dọn bớt tệp rồi đính kèm lại.",
    ],
  },
  {
    version: "1.31.4",
    date: "9/12/2026",
    items: [
      "Chấm dứt hoạt động hộ kinh doanh: chọn “Loại hình chấm dứt hoạt động” xong, chờ cổng xử lý rồi mới điền “Lý do giải thể”, đọc lại cả hai ô trước khi Lưu — máy chậm không còn bị trống ô lý do và bỏ sang trang kế.",
    ],
  },
  {
    version: "1.31.3",
    date: "9/12/2026",
    items: [
      "Lào Cai (cổng iGate mới): thêm 3 thủ tục biện pháp bảo đảm bằng quyền sử dụng đất, tài sản gắn liền với đất — đăng ký (1.011441), đăng ký thay đổi nội dung (1.011442), xóa đăng ký (1.011443); hỗ trợ “Lấy người nộp theo tờ khai”, đính kèm được khi bật “Tách giấy tờ”.",
      "Khánh Hòa: xác nhận điều kiện diện tích nhà ở để đăng ký thường trú (1.013314) — nội dung yêu cầu luôn lấy địa chỉ chỗ ở hợp pháp ghi ở mục II của tờ khai.",
    ],
  },
  {
    version: "1.31.2",
    date: "8/12/2026",
    items: [
      "Thêm 6 thủ tục toàn quốc: cấp giấy phép xuất bản bản tin (1.009374); công nhận điểm du lịch (1.004528); công nhận hạng cơ sở lưu trú du lịch hạng 1, 2, 3 sao (1.004594); cấp giấy phép (2.001098) và sửa đổi, bổ sung giấy phép (1.005452) thiết lập trang thông tin điện tử tổng hợp; cấp lại Chứng chỉ hành nghề dược do bị hư hỏng hoặc bị mất (1.014100, cổng Bộ Y tế).",
      "Lai Châu: thêm thủ tục thu hồi Giấy chứng nhận đã cấp lần đầu không đúng quy định do người sử dụng đất phát hiện và cấp lại Giấy chứng nhận (1.115586).",
      "Các thủ tục mới đều đính kèm được khi bật “Tách giấy tờ”: mỗi giấy vào đúng dòng, không sót trang.",
      "Cổng Bộ Văn hóa, Thể thao và Du lịch: điền đúng ô khi tiêu đề khối trên trang khác với dự kiến (tìm ô theo nhãn duy nhất trên trang); giấy phép xuất bản tài liệu không kinh doanh điền đúng địa chỉ.",
    ],
  },
  {
    version: "1.31.1",
    date: "7/12/2026",
    items: [
      "Cấp bản sao trích lục hộ tịch (eForm Bộ Tư pháp - form cũ): theo mẫu mới của cổng, điền họ tên vợ / chồng (trích lục kết hôn) và họ tên cha / mẹ (bản sao giấy khai sinh); ngày sinh và ngày cấp giấy tờ của người yêu cầu lấy theo CCCD / tờ khai thay cho tài khoản VNeID đang đăng nhập.",
      "Cấp bản sao trích lục hộ tịch: người yêu cầu cũng là người được cấp (cùng số CCCD) thì tick “Bản thân”; tờ khai ghi “Ba” mà người yêu cầu trùng tên người cha thì tick “Bố đẻ”.",
      "Quảng Trị: thêm 3 thủ tục đầu tư — chấp thuận chủ trương đầu tư của Ban quản lý khu kinh tế, chấp thuận điều chỉnh chủ trương đầu tư của Chủ tịch UBND tỉnh, điều chỉnh dự án đầu tư thuộc thẩm quyền Ban quản lý.",
    ],
  },
  {
    version: "1.31",
    date: "7/12/2026",
    items: [
      "Đính kèm: tên giấy tờ lấy theo tiêu đề in trên giấy, gọn tối đa 45 ký tự, không trùng tên; không bỏ sót tệp — áp dụng cho hầu hết thủ tục (hộ tịch, chứng thực, các Bộ, các tỉnh, đăng ký kinh doanh).",
      "Lào Cai: tệp lớn hơn 6 MB được tự nén rồi đính kèm, không còn bị bỏ qua.",
      "Chứng thực bản sao: giấy nhiều trang chụp mỗi ảnh một trang được gộp lại thành một tài liệu khi đính kèm.",
      "Hộ tịch: sửa các lỗi cán bộ báo — quê quán của cha, tên phường có gạch nối, tên lệch dấu, cơ quan đăng ký mẫu cũ, nhận nhầm tờ khai, sổ hộ tịch nhiều trang; đăng ký lại khai sinh nhận đúng tờ khai và đúng người mẹ.",
      "Quảng Trị: thêm 6 thủ tục cấp tỉnh về đăng ký đất đai và chấp thuận chủ trương đầu tư.",
      "Hòa giải tranh chấp đất đai: điền thêm nơi cư trú và Phần II thông tin chủ hồ sơ.",
      "Điền và đính kèm nhanh hơn khi hồ sơ có nhiều tệp trùng nhau.",
    ],
  },
  {
    version: "1.30.29",
    date: "4/12/2026",
    items: [
      "Cài đặt có thêm nút “Gỡ chặn đăng nhập VNeID” ở cuối trang: dùng khi trang đăng nhập báo “URL được yêu cầu đã bị từ chối” hoặc VNeID xoay mãi — bấm hai lần, trợ lý xoá dữ liệu đăng nhập cũ trên máy và mở lại trang chủ Dịch vụ công. Bản này cần bật lại tiện ích và chấp nhận quyền mới sau khi cập nhật.",
    ],
  },
  {
    version: "1.30.28",
    date: "4/12/2026",
    items: [
      "Sửa lỗi nghiêm trọng: bấm “← Quay lại” trên panel ở bước Thông tin nhận kết quả (vd Thủ tục đăng ký kết hôn trên Cổng DVC quốc gia) lại NỘP LUÔN hồ sơ thay vì lùi về bước trước. Nay nút chỉ quay lại bước trước, không bao giờ gửi hồ sơ.",
    ],
  },
  {
    version: "1.30.27",
    date: "4/12/2026",
    items: [
      "Khai tử liên thông (khai tử – xóa thường trú – mai táng phí): khối người nhận mai táng phí điền theo tờ khai mai táng, không tick “Là người yêu cầu” (cổng chép tài khoản VNeID đang đăng nhập, thường là cán bộ); ô đã chọn đúng sẵn thì không bấm lại — trước đây trang nhánh chuyển BHXH xoá cả khối người nhận vừa điền; ô của nhánh không có trên trang không còn báo “không khớp”. Chủ hộ phần xóa đăng ký thường trú lấy theo giấy tờ.",
      "Khai tử: tờ khai để trống nơi cư trú người mất thì lấy theo thẻ CCCD của người mất; số giấy tờ người yêu cầu không có trên giấy tờ nào thì lấy theo thẻ in đúng họ tên; xã nơi chết sửa theo cơ quan cấp giấy báo tử khi chữ viết tay đọc sai.",
      "Quảng Trị — Giao đất, cho thuê đất, chuyển mục đích sử dụng đất chuyển sang mã thủ tục mới 1.117088 và link Cổng DVC mới.",
      "Địa chỉ thôn tự đổi sang tên thôn / tổ dân phố sau sáp nhập: thêm nhiều xã của Quảng Trị, Bắc Ninh, Lào Cai, Khánh Hòa và Lâm Đồng.",
    ],
  },
  {
    version: "1.30.26",
    date: "4/12/2026",
    items: [
      "Sửa lỗi đính kèm: hồ sơ có từ 2 giấy tờ phải “Thêm thành phần hồ sơ” (vd đăng ký lại khai sinh, chứng thực trên cổng Bộ Tư pháp) báo mọi tệp “Chưa tìm thấy mục phù hợp trên cổng” mà không đính được tệp nào.",
      "Bật “Tách giấy tờ” cho 6 thủ tục đất đai Lai Châu (đính chính GCN có sai sót, đăng ký lần đầu người ở nước ngoài, cấp GCN toàn bộ diện tích đang sử dụng, chuyển mục đích xã miền núi, giao đất / cho thuê đất, cấp lại GCN do bị mất) và 6 thủ tục đất đai Ninh Bình (giao / thuê / chuyển mục đích, đính chính GCN Mẫu 18 và Mẫu 11/ĐK, đăng ký lần đầu, cấp đổi GCN, đăng ký biến động): file scan chung được cắt theo từng giấy, mỗi giấy vào đúng dòng.",
      "Bật “Tách giấy tờ” cho các thủ tục đất đai còn lại của Quảng Ninh (14 thủ tục, gồm nhóm miền núi – hải đảo và biện pháp bảo đảm), Đà Nẵng (11 thủ tục), Quảng Ngãi (5 thủ tục) và Tuyên Quang (đăng ký lần đầu, cả ba form).",
    ],
  },
  {
    version: "1.30.24",
    date: "3/12/2026",
    items: [
      "Quảng Trị — thêm thủ tục Giao đất ở có thu tiền sử dụng đất không thông qua đấu giá (1.013962, cấp xã): điền tờ khai theo Đơn Mẫu số 01, quyết định giao đất và trích lục (nội dung yêu cầu ghép từ thửa được giao, diện tích, loại đất, thời hạn, quyết định căn cứ); Đơn vào dòng “Đơn theo Mẫu số 01”, quyết định, trích lục, bản vẽ vào “Thêm giấy tờ”.",
      "Bật “Tách giấy tờ” cho thêm: 12 thủ tục đất đai Bắc Ninh, 4 thủ tục đất đai Lâm Đồng (đăng ký lần đầu, diện tích tăng thêm, chuyển mục đích / gia hạn, đính chính sai sót), cấp bản sao văn bằng từ sổ gốc, miễn giảm học phí GDNN / đại học tư thục, 11 thủ tục Văn hóa – Thể thao – Du lịch (quảng cáo băng rôn, biểu diễn nghệ thuật, thẻ hướng dẫn viên…), đăng ký tạm trú, đăng ký thường trú.",
      "Thay đổi, cải chính hộ tịch: xã còn nộp trên eForm Bộ Tư pháp (vd Xuân Hương, Lâm Đồng) dùng lại form cũ.",
      "Quảng Trị: địa chỉ thôn ở Xã Quảng Trạch tự đổi sang tên thôn sau sáp nhập (Đông Dương, Tô Xá → Quảng Phương; Tú Loan 1–3 → Tú Loan; Đông Tiến → Hòa Bình).",
    ],
  },
  {
    version: "1.30.23",
    date: "3/12/2026",
    items: [
      "Dữ liệu tờ khai lưu tạm trên máy chỉ giữ trong phiên đăng nhập — đăng xuất hoặc hết phiên là tự xoá.",
    ],
  },
  {
    version: "1.30.22",
    date: "3/12/2026",
    items: [
      "Dịch vụ ghim theo máy: bật ở Cài đặt (⚙), ghim tối đa 8 thủ tục quầy hay làm (tìm theo tên/mã, lọc theo lĩnh vực quầy). Ở trang chủ Cổng DVC, mục “Đi đến thủ tục” hiện danh sách ghim — bấm 1 lần là mở trang thủ tục theo nơi đang chọn; ô chọn tỉnh, phường, thủ tục thu gọn dưới “Chọn thủ tục khác”.",
    ],
  },
  {
    version: "1.30.21",
    date: "3/12/2026",
    items: [
      "Tách giấy tờ có 2 giấy cùng loại (vd 2 căn cước): dòng thứ hai mang tên riêng (“… 2”), không còn trùng tên hồ sơ khiến cổng chặn chuyển tiếp.",
    ],
  },
  {
    version: "1.30.20",
    date: "3/12/2026",
    items: [
      "Quảng Trị — đất đai cấp tỉnh: lựa chọn nơi làm đổi thành “Phường/ Xã | Văn phòng đất đai”. Chọn Văn phòng đất đai thì danh sách 17 chi nhánh hiện thay chỗ ô Phường/Xã (mặc định chi nhánh của xã); trên cổng ô thứ hai luôn là Sở Nông nghiệp và Môi trường, chi nhánh đã chọn chỉ dùng để bấm đúng thẻ “Nộp trực tuyến”.",
      "“Tạo phiên mới” xoá tệp, kết quả, tiến độ tách và mã QR điện thoại của tab hiện tại rồi mới đưa tab về trang chủ Cổng Dịch vụ công quốc gia (vẫn giữ đăng nhập) — không còn mang tệp của người trước sang hồ sơ sau.",
      "Cổng DVC quốc gia mới: trang mở trước khi extension nạp lại vẫn điền được ô ngày và ô chọn tròn (extension tự nạp lại phần kết nối với form), ô bắt buộc còn trống được tô đỏ đúng.",
      "Đăng ký hộ kinh doanh: khối Người nộp hồ sơ tự tích “Sửa đổi dữ liệu” rồi ghi giới tính, ngày sinh, nơi ở theo CCCD hoặc tờ khai của chính người nộp — kể cả khi người nộp là chủ hộ.",
      "Bật “Tách giấy tờ” cho thêm nhiều thủ tục: 13 thủ tục Bộ Nội vụ (người có công, thi tuyển / xét tuyển công chức, viên chức…), hòa giải tranh chấp đất đai, 6 thủ tục Nông nghiệp và Môi trường (chứng chỉ hành nghề thú y, khai thác thủy sản, tàu cá), 13 thủ tục Bộ Tư pháp (chứng thực di chúc, phân chia di sản, trợ giúp pháp lý, khai tử liên thông…), thành lập công ty TNHH 2 thành viên / công ty cổ phần, chủ trương đầu tư Lào Cai, nước sạch.",
    ],
  },
  {
    version: "1.30.19",
    date: "2/12/2026",
    items: [
      "Chứng thực giao dịch tài sản (2.001035): bật “Tách giấy tờ” thì tệp gộp được chia theo trang, mỗi giấy vào đúng dòng (hợp đồng, giấy tờ tài sản, giấy tùy thân…); tắt thì đính nguyên tệp như cũ.",
      "Khai sinh liên thông: tờ khai và giấy chứng sinh cùng một cơ sở y tế thì nơi sinh lấy theo địa chỉ in trên giấy chứng sinh (số nhà, tên đường viết tay hay bị đọc sai); quê quán không lấy nhầm nơi cư trú của cha.",
      "Xác nhận tình trạng hôn nhân: ngày quyết định ly hôn không lấy nhầm ngày biên bản hoà giải, ngày thụ lý — lấy ngày ghi trên tờ khai.",
      "Đọc giấy tờ nhanh hơn khi máy chủ OCR bận: nhóm trang đọc chậm bất thường được gửi kèm sang máy khác, lấy bản về trước.",
    ],
  },
  {
    version: "1.30.18",
    date: "2/12/2026",
    items: [
      "Quảng Trị — 11 thủ tục đất đai cấp tỉnh: mục “Đi đến thủ tục” có thêm lựa chọn “Phường/ Xã | Sở” (mặc định Sở). Chọn Sở thì trợ lý tích “Sở”, chọn Sở Nông nghiệp và Môi trường rồi bấm “Nộp trực tuyến” đúng thẻ Chi nhánh Văn phòng Đăng ký đất đai khu vực theo phường/xã đang chọn (tự lật trang kết quả nếu thẻ ở trang sau; không thấy thẻ thì dừng để cán bộ bấm, không bấm nhầm chi nhánh khác).",
      "Cổng iGate (Quảng Trị…): tích “Chủ hồ sơ cũng là người nộp hồ sơ” xong ô Giới tính của chủ hồ sơ không còn hiện “2” — trợ lý chọn lại đúng giá trị.",
      "Hồ sơ nhiều tệp đọc lâu: extension chờ máy chủ tối đa 200 giây thay vì 100 giây — không còn báo lỗi kết nối giữa chừng khi máy chủ vẫn đang đọc giấy tờ.",
    ],
  },
  {
    version: "1.30.17",
    date: "2/12/2026",
    items: [
      "Panel thêm hàng nút “← Quay lại” | “Bước tiếp theo”: bấm hộ nút chuyển bước của cổng (vd đang ở Thành phần hồ sơ → về trang tờ khai) mà không tải lại trang; không bao giờ bấm Gửi / Nộp hồ sơ.",
      "“Tạo phiên mới” không xoá tệp đã tải và kết quả nữa, chỉ đưa tab về trang chủ Cổng Dịch vụ công quốc gia (giữ đăng nhập).",
      "Cấp lại Bằng Tổ quốc ghi công: Bằng cũ vào dòng 1, Đơn Mẫu 16 vào dòng 2 đúng như cổng hiển thị.",
      "Trích lục hộ tịch (Cổng DVC quốc gia mới): hồ sơ chỉ có giấy chứng nhận kết hôn của người khác thì người được cấp là người chồng (người nộp là vợ thì là bản thân).",
      "Khai sinh liên thông: OCR chép tên trẻ sang ô chủ hộ của tờ CT01 thì lấy lại tên chủ hộ ở khối chữ ký “Ý kiến của chủ hộ”, không điền tên trẻ.",
      "Quảng Trị: địa chỉ tổ dân phố ở Phường Đồng Sơn tự đổi sang tên tổ dân phố sau sáp nhập (NQ 13/NQ-HĐND).",
      "Tạm ẩn bản form mới Đăng ký thành lập hộ kinh doanh; dùng thủ tục Đăng ký kinh doanh như trước.",
    ],
  },
  {
    version: "1.30.16",
    date: "1/12/2026",
    items: [
      "Khánh Hòa — thủ tục mới Đăng ký biện pháp bảo đảm bằng quyền sử dụng đất, tài sản gắn liền với đất (1.011441): điền tờ khai từ Phiếu yêu cầu Mẫu 01a, hợp đồng thế chấp và Giấy chứng nhận; đính kèm Giấy chứng nhận → dòng 1, Phiếu → dòng 14 (và dòng 18 khi bên bảo đảm nhiều người), hợp đồng + lời chứng + biên bản định giá → dòng 15.",
      "Khánh Hòa — thủ tục mới Xóa đăng ký biện pháp bảo đảm bằng quyền sử dụng đất, tài sản gắn liền với đất (1.011443): điền tờ khai từ Phiếu yêu cầu Mẫu 03a và trang bổ sung Giấy chứng nhận; đính kèm Giấy chứng nhận → dòng 2, Phiếu → dòng 3, các dòng cổng tick sẵn mà không có giấy được bỏ tích.",
      "Quảng Trị — thủ tục mới Đăng ký tài sản gắn liền với thửa đất đã được cấp Giấy chứng nhận / đăng ký thay đổi tài sản (1.013995): điền tờ khai từ Đơn Mẫu 18, Giấy chứng nhận, tờ khai lệ phí trước bạ; giấy phép xây dựng kèm bản vẽ → dòng (3) và dòng (4) sơ đồ nhà, tờ khai lệ phí và giấy nộp tiền qua “Thêm giấy tờ”.",
      "Quảng Trị — điền và đính kèm cho Đăng ký biến động chuyển mục đích sử dụng đất không phải xin phép (1.013992) và Đăng ký thay đổi biện pháp bảo đảm bằng quyền sử dụng đất (1.011442).",
      "Thủ tục mới Cấp Giấy phép kinh doanh vận tải bằng xe ô tô, bằng xe bốn bánh có gắn động cơ (1.000703, Bộ Xây dựng — Sở Xây dựng): điền người nộp, thông tin doanh nghiệp và tờ khai điện tử (đơn vị kinh doanh, người điều hành, loại hình vận tải); hỗ trợ cài đặt “Lấy người nộp theo tờ khai”; đính kèm Giấy đề nghị → dòng 1, QĐ thành lập bộ phận quản lý an toàn → dòng 2, văn bằng → dòng 3, QĐ giao nhiệm vụ → dòng 4.",
      "Thêm link kê khai: 1.013995 Quảng Trị, 1.000703, 1.011441 và 1.011443 Khánh Hòa. Cả 6 thủ tục trên dùng được cài đặt “Tách giấy tờ”.",
    ],
  },
  {
    version: "1.30.15",
    date: "1/12/2026",
    items: [
      "Thủ tục mới: Cấp bản sao có chứng thực từ bản chính hợp đồng, giao dịch đã được chứng thực (2.000942, Bộ Tư pháp): tự đính kèm — giấy tùy thân của người yêu cầu vào dòng 1, bản chụp hợp đồng/giao dịch và giấy khác thêm thành phần hồ sơ mới; dùng được cài đặt “Tách giấy tờ”.",
      "Quảng Trị — thủ tục mới Cấp đổi Giấy chứng nhận quyền sử dụng đất, quyền sở hữu tài sản gắn liền với đất (1.012783): điền tờ khai từ Đơn Mẫu số 18, Giấy chứng nhận và căn cước; đính kèm Giấy chứng nhận → dòng 1, Đơn → dòng 2, mảnh trích đo → dòng 3, bản phô tô căn cước và giấy ủy quyền qua “Thêm giấy tờ”.",
      "Quảng Trị — thủ tục mới Đính chính Giấy chứng nhận đã cấp (1.012790): điền tờ khai (người sử dụng đất theo căn cước, nội dung đính chính, thửa đất theo Giấy chứng nhận); đính kèm Đơn → dòng 1, Giấy chứng nhận → dòng 2, giấy tờ chứng minh sai sót → dòng 3, ủy quyền → dòng 4, căn cước qua “Thêm giấy tờ”.",
      "Quảng Trị: thêm link kê khai cho Đăng ký biến động chuyển mục đích sử dụng đất không phải xin phép (1.013992) và Đăng ký thay đổi biện pháp bảo đảm bằng quyền sử dụng đất (1.011442).",
      "Xác định, xác định lại mức độ khuyết tật (1.001699): bật “Tách giấy tờ” thì tệp gộp được chia theo trang, mỗi giấy vào đúng ô (Đơn, giấy tờ liên quan, kết luận Hội đồng giám định y khoa).",
      "Bật “Tách giấy tờ” cho 10 thủ tục cổng Bộ: an toàn thực phẩm (1.013855, 2.000591, 2.001827, 2.000535), chứng chỉ hành nghề dược, cấp mới và điều chỉnh giấy phép hoạt động khám bệnh, chữa bệnh, cấp lại giấy phép hành nghề cấp trước 01/01/2024, đăng ký hành nghề, giấy chứng nhận khả năng chuyên môn / chứng chỉ chuyên môn.",
      "Đăng ký đất đai lần đầu (1.013978, Quảng Trị) khi tách giấy tờ: Đơn giữ đúng tên, không báo nhầm “gộp nhiều giấy”; các giấy khác vào dòng 19 mang đúng tên giấy.",
    ],
  },
  {
    version: "1.30.14",
    date: "1/12/2026",
    items: [
      "Cổng Dịch vụ công quốc gia: bấm Lưu và nộp hồ sơ mà cổng còn báo ô đỏ hoặc thiếu mã captcha thì không hiện phiếu đánh giá nữa — điền nốt rồi bấm nộp lại, nộp được mới hỏi đánh giá một lần.",
    ],
  },
  {
    version: "1.30.13",
    date: "1/12/2026",
    items: [
      "Đính kèm nhanh hơn: bước phân loại tài liệu gửi lên máy chủ bản đã nén (như bước điền), không phải tải lại tệp gốc nặng hàng chục MB; tệp đính lên cổng vẫn là bản gốc. Áp dụng cho các thủ tục máy chủ cho phép.",
    ],
  },
  {
    version: "1.30.12",
    date: "30/11/2026",
    items: [
      "Ghi nhận đúng giờ nộp hồ sơ kể cả khi đồng hồ máy tính tại quầy chạy nhanh/chậm — thời gian làm hồ sơ trên trang thống kê không còn bị lệch.",
    ],
  },
  {
    version: "1.30.11",
    date: "30/11/2026",
    items: [
      "Đăng ký biến động chuyển nhượng, thừa kế, tặng cho (1.013831, Quảng Trị): tờ khai thuế sử dụng đất phi nông nghiệp / nông nghiệp đính đúng tên, không còn thành “Tờ khai lệ phí trước bạ”; phiếu xác nhận kết quả đo đạc vào đúng dòng trích đo; khi tách giấy tờ, mặt sau gần trắng được gộp vào giấy liền trước thay vì thành tệp “chưa nhận diện”.",
      "Cổng iGate Quảng Trị: hộp “Thêm giấy tờ” chỉ có ô Giấy tờ (Số bản, Loại bản nằm trên dòng) không còn báo lỗi và dồn cả nhóm giấy về dòng Đơn.",
      "Trợ cấp xã hội hằng tháng (1.116909) chế độ “Lấy người nộp theo tờ khai”: người nhận thay không ghi số điện thoại thì dùng số của đối tượng cho ô bắt buộc.",
      "Lâm Đồng: địa chỉ ghi “Xã Lạc Dương” (xã mới) giữ nguyên, không còn bị đổi sang Phường Lang Biang.",
    ],
  },
  {
    version: "1.30.10",
    date: "30/11/2026",
    items: [
      "Ảnh và tệp PDF giấy tờ được nén gọn trước khi gửi lên để đọc (mỗi ảnh khoảng 300 KB, chữ vẫn rõ): gửi nhanh hơn trên mạng yếu. Tệp đính kèm lên cổng vẫn là bản gốc.",
      "Ảnh chụp giấy tờ trên bàn được tự cắt bỏ phần mặt bàn thừa khi nhận ra rõ mép giấy.",
    ],
  },
  {
    version: "1.30.9",
    date: "30/11/2026",
    items: [
      "Thêm 3 thủ tục cổng dịch vụ công Quảng Trị: xác nhận tiếp tục sử dụng đất nông nghiệp (1.013947); đăng ký biến động khi đổi tên, thay đổi thông tin người sử dụng đất (1.013833); tách thửa hoặc hợp thửa đất (1.012784) — điền biểu mẫu và đính kèm, có tách giấy tờ.",
      "Thêm thủ tục giải quyết chế độ trợ cấp ưu đãi đối với thân nhân liệt sĩ (1.010801, cổng Bộ Nội vụ): điền cả Bản khai Mẫu 05 (người khai, liệt sĩ, bảng thân nhân), hỗ trợ “Lấy người nộp theo tờ khai”.",
      "Chứng thực bản sao (cổng Bộ Tư pháp): tài khoản phường Lương Tài, Đa Mai, Kinh Bắc (Bắc Ninh) tự chọn “Chứng thực điện tử” ở cột Loại chứng thực sau khi đính kèm.",
      "Trợ lý người dân: thêm cả 4 thủ tục trên.",
    ],
  },
  {
    version: "1.30.8",
    date: "30/11/2026",
    items: [
      "Chứng thực bản sao, cấp bản sao từ sổ gốc: nút “📂 Lấy từ Cổng DVC (Ví cá nhân)” chỉ hiện khi bật “Dùng lại giấy tờ trong Ví cá nhân” trong Cài đặt (nút ⚙ dưới panel, mặc định tắt, lưu theo tài khoản). Bật xong nút hiện ngay ở bước Thành phần hồ sơ, không cần tải lại trang.",
      "Cách dùng: ở bước Thành phần hồ sơ bấm “Lấy từ Cổng DVC”, tích giấy cần dùng (giấy đã ký số có dấu ✓, xếp lên đầu), bấm “Thêm giấy tờ vào danh sách” rồi “Đính kèm vào hồ sơ” — Auto Fill bấm Chọn trên ví để cổng tính là dùng lại giấy tờ, giấy không còn trên ví thì tải lên như cũ.",
    ],
  },
  {
    version: "1.30.7",
    date: "29/11/2026",
    items: [
      "Thêm 5 thủ tục cổng dịch vụ công Quảng Trị: đăng ký đất đai, cấp Giấy chứng nhận lần đầu cho tổ chức (1.012753); thu hồi Giấy chứng nhận cấp lần đầu không đúng quy định (1.012818); đăng ký biến động khi chuyển nhượng, thừa kế, tặng cho (1.013831); xóa đăng ký và đăng ký biện pháp bảo đảm bằng quyền sử dụng đất (1.011443, 1.011441) — điền biểu mẫu và đính kèm, có tách giấy tờ.",
      "Thêm thủ tục cấp giấy xác nhận thân nhân của người có công (1.010833, cổng Bộ Nội vụ), hỗ trợ “Lấy người nộp theo tờ khai”.",
      "Đi từ Cổng Dịch vụ công quốc gia: các thủ tục Chi nhánh Văn phòng đăng ký đất đai Quảng Trị (1.013831, 1.011443, 1.011441, 1.013947, 1.013833) chỉ cần chọn tỉnh.",
      "Trợ lý người dân: thêm cả 6 thủ tục trên.",
    ],
  },
  {
    version: "1.30.6",
    date: "28/11/2026",
    items: [
      "Đăng ký thành lập hộ kinh doanh trên Cổng Dịch vụ công quốc gia: bảng ngành nghề không còn hiện mã ngành ở cột Tên ngành; ngành mà danh mục của cổng chưa có thì để trống dòng đó và báo trong “Xem chi tiết” để chọn ngành gần nhất có trên cổng.",
      "Chủ thể thành lập là các thành viên hộ gia đình: điền bảng thành viên hộ gia đình theo tờ khai / Giấy đề nghị, dòng đầu là chủ hộ.",
      "Trợ lý người dân (hộ kinh doanh trên Cổng Dịch vụ công quốc gia): ngành công dân nói mà cổng không có thì báo và hỏi ngành thay thế; chọn các thành viên hộ gia đình thì hỏi từng thành viên (họ tên, giới tính, ngày sinh, số định danh) rồi điền bảng thành viên.",
    ],
  },
  {
    version: "1.30.5",
    date: "28/11/2026",
    items: [
      "Đăng ký thành lập hộ kinh doanh trên Cổng Dịch vụ công quốc gia: có nút “📝 Tạo tờ khai đăng ký hộ kinh doanh” — tờ khai hỏi trước người nộp hồ sơ (Người có thẩm quyền ký giấy đề nghị / Người được ủy quyền), nhập xong bấm Lưu thì Auto Fill điền biểu mẫu theo tờ khai, không cần quét tờ khai; tệp chỉ còn dùng để đính kèm.",
      "Trợ lý người dân: đăng ký thành lập hộ kinh doanh trên Cổng Dịch vụ công quốc gia làm được khi không có giấy tờ — trợ lý hỏi trước người nộp hồ sơ, rồi hỏi lần lượt từng phần của tờ khai và điền ngay vào ô; hỏi xong điền cả tờ khai, có nút tải tờ khai bản giấy để ký và nút đính kèm giấy tờ.",
    ],
  },
  {
    version: "1.30.4",
    date: "27/11/2026",
    items: [
      "Thêm thủ tục tách thửa hoặc hợp thửa đất (Ninh Bình, cấp xã) và xác nhận điều kiện diện tích nhà ở để đăng ký thường trú (Khánh Hòa): quét đơn, giấy tờ để điền biểu mẫu và đính kèm đúng dòng, hỗ trợ cả chế độ tách giấy tờ.",
      "Trợ lý người dân (tài khoản Lai Châu): thêm đính chính Giấy chứng nhận có sai sót, đăng ký đất đai, tài sản lần đầu cho người Việt Nam ở nước ngoài và hỗ trợ mai táng người dân tộc thiểu số.",
      "Đính kèm: tên tệp bỏ ngoặc kép và ký tự cấm (vd Bằng “Tổ quốc ghi công”) để cổng nhận tệp, không còn hiện “%22”.",
      "Khai sinh liên thông: tờ khai viết tay ghi bệnh viện đa khoa tỉnh Lâm Đồng không còn bị nhận nhầm thành bệnh viện Sản Nhi, nơi sinh giữ cả số nhà, tên đường của tờ khai.",
    ],
  },
  {
    version: "1.30.3",
    date: "27/11/2026",
    items: [
      "Đăng ký thành lập hộ kinh doanh trên Cổng Dịch vụ công quốc gia: quét Giấy đề nghị (kèm giấy ủy quyền nếu người khác nộp thay) để điền biểu mẫu — tự chọn chủ hộ tự nộp / người được ủy quyền theo tài khoản, tên hộ bắt đầu bằng “HỘ KINH DOANH”, bảng ngành nghề, vốn, thông tin thuế; hình thức nhận kết quả mặc định nhận tại bộ phận tiếp nhận và trả kết quả.",
      "Đính kèm trên Cổng Dịch vụ công quốc gia: có giấy ủy quyền nộp hồ sơ thì tự chọn “Trường hợp ủy quyền thực hiện thủ tục” rồi đính vào đúng dòng văn bản ủy quyền.",
    ],
  },
  {
    version: "1.30.2",
    date: "27/11/2026",
    items: [
      "Chứng thực giao dịch tài sản: tick “Mỗi tài liệu 1 hồ sơ riêng (tách hồ sơ)” thì mỗi file là một hồ sơ riêng trên một tab, đính vào dòng Dự thảo giao dịch.",
    ],
  },
  {
    version: "1.30.1",
    date: "27/11/2026",
    items: [
      "Lấy từ Cổng DVC (chứng thực bản sao, cấp bản sao từ sổ gốc): hiện cả giấy tờ chưa ký số trong Ví cá nhân; giấy đã ký số có dấu ✓ và xếp lên đầu mỗi mục.",
      "Khai sinh liên thông: ô Số lượng bản sao gõ từng chữ số như người dùng nên cổng giữ đúng số, không còn trống, về 0 hay bị đúp số khi bấm vào ô.",
      "Kết hôn: địa chỉ ghi đủ xã, huyện cũ, tỉnh chọn đúng xã sau sáp nhập khi tên xã trùng ở nhiều huyện.",
      "Trợ lý người dân (tài khoản Ninh Bình): thêm 6 thủ tục đất đai trên Cổng DVC Ninh Bình — đăng ký đất đai lần đầu, giao/thuê/chuyển mục đích sử dụng đất, cấp đổi Giấy chứng nhận, đăng ký biến động chuyển nhượng/thừa kế/tặng cho, đính chính Giấy chứng nhận đã cấp và đã cấp lần đầu có sai sót.",
    ],
  },
  {
    version: "1.30",
    date: "26/11/2026",
    items: [
      "Chứng thực bản sao, cấp bản sao từ sổ gốc: thêm nút “Lấy từ Cổng DVC” ở bước Thành phần hồ sơ để chọn giấy tờ đã ký số có sẵn trong Ví cá nhân của công dân; khi đính kèm trợ lý bấm Chọn trên cổng để cổng ghi nhận dùng lại giấy tờ.",
      "Bật trong Cài đặt: “Dùng lại giấy tờ đã ký số trong Ví cá nhân” (theo tài khoản, mặc định tắt, dùng chung với trợ lý handfree).",
    ],
  },
  {
    version: "1.29.2",
    date: "26/11/2026",
    items: [
      "Khai tử (Cổng DVC quốc gia): giấy tờ tùy thân của người mất không ghi ngày cấp thì ô Ngày cấp để trống cho cán bộ nhập, không giữ ngày cổng tự đổ.",
      "Xác nhận tình trạng hôn nhân (Phường Tây Nha Trang): người đang có vợ/chồng điền theo lựa chọn khoảng thời gian chưa đăng ký kết hôn, kèm thông tin vợ/chồng và giấy chứng nhận kết hôn; ô còn thiếu tô đỏ.",
      "Chặt hạ, dịch chuyển cây xanh (1.002693): tài khoản cấp xã chọn đúng cơ quan UBND.",
    ],
  },
  {
    version: "1.29.1",
    date: "25/11/2026",
    items: [
      "Thêm thủ tục Lào Cai trên cổng mới: giao đất ở không qua đấu giá (1.115684), gia hạn phương án sử dụng đất kết hợp đa mục đích (1.115683), cấp Giấy chứng nhận cho phần diện tích còn lại (1.115692).",
      "Thêm thủ tục tổ chức kinh tế nhận chuyển nhượng quyền sử dụng đất để thực hiện dự án (Lai Châu, 1.115591).",
      "Đổi tên người sử dụng đất (Bắc Ninh, 1.115460): điền đơn cho cả hai người, đính kèm văn bản cam kết đúng dòng.",
      "Xác nhận tình trạng hôn nhân và trích lục khai sinh trên eForm cũ của Bộ Tư pháp điền được như trước.",
      "Đăng ký hộ kinh doanh: giấy tờ không ghi mã ngành thì ô \"Ngành, nghề chưa khớp mã\" vẫn ghi đúng câu ghi chú cố định của đơn vị (Xuân Hương, Lâm Đồng…), không ghi tên ngành đọc từ giấy.",
    ],
  },
  {
    version: "1.29",
    date: "24/11/2026",
    items: [
      "Thêm thủ tục Cấp Phiếu lý lịch tư pháp (3.000333, Công an cấp tỉnh): tự nhận biết tài khoản là người yêu cầu cấp phiếu (Cá nhân) hay người khai hộ; điền được ô Tỉnh/Xã nơi đăng ký khai sinh trong khối khai hộ.",
      "Thêm thủ tục khai tử có yếu tố nước ngoài (1.001766) và khai tử lưu động (1.000419); đọc thông tin tài khoản để nộp thay thì điền theo người yêu cầu trên hồ sơ.",
      "Thêm thủ tục tính tiền sử dụng đất (Khánh Hòa, 1.115148) và cấp giấy phép thi công công trình trên đường bộ đang khai thác (1.013061).",
      "Xác nhận tiếp tục sử dụng đất nông nghiệp (Bắc Ninh, 1.115462): điền khối người ủy quyền (chủ hồ sơ).",
      "Xác nhận thông tin về cư trú (Cổng DVC Bộ Công an): đính kèm đúng nhóm giấy tờ khi trang đánh số nhóm khác trang thường trú.",
      "Thống kê: hồ sơ tách nhiều tab nộp cách nhau lâu vẫn đếm đủ số hồ sơ, nhưng thời gian làm không còn cộng cả quãng tab nằm chờ.",
    ],
  },
  {
    version: "1.28.37",
    date: "24/11/2026",
    items: [
      "Đăng ký thành lập hộ kinh doanh: cảnh báo trùng tên hộ kinh doanh hiện màu đỏ đậm, dễ thấy hơn.",
    ],
  },
  {
    version: "1.28.36",
    date: "24/11/2026",
    items: [
      "Đăng ký hộ kinh doanh (thành lập, thay đổi nội dung): ô mô tả chi tiết ngành nghề chỉ ghi khi giấy tờ có mô tả khác tên ngành chuẩn, không ghi lặp tên ngành; cách ghi riêng của từng đơn vị giữ như cũ.",
    ],
  },
  {
    version: "1.28.35",
    date: "24/11/2026",
    items: [
      "Đăng ký xe lần đầu đối với xe nhập khẩu (1.013066): bấm Điền hoặc Đính kèm, hệ thống tự gắn Ảnh phương tiện và ảnh hai mặt chứng từ nguồn gốc (tờ khai hàng hóa nhập khẩu) vào ba ô tải ảnh đầu trang kê khai.",
      "Trang tạm trú Cổng DVC Bộ Công an: điền được ô Ghi chú của dòng giấy tờ đính kèm.",
    ],
  },
  {
    version: "1.28.34",
    date: "24/11/2026",
    items: [
      "Đăng ký thành lập hộ kinh doanh: sau khi điền trang Tên hộ kinh doanh, tự kiểm tra trùng tên trên cổng (tên tiếng Việt, tên nước ngoài, tên viết tắt) và cảnh báo nếu có hộ trùng hoặc tương tự.",
    ],
  },
  {
    version: "1.28.33",
    date: "24/11/2026",
    items: [
      "Đăng ký thành lập hộ kinh doanh: tự đính kèm hồ sơ trước, trong lúc đó hệ thống soát lại thông tin (xã/phường, tên thôn, số định danh, ngày sinh, mã ngành, dấu tên hộ) rồi mới điền 8 trang bằng thông tin đã soát.",
    ],
  },
  {
    version: "1.28.32",
    date: "24/11/2026",
    items: [
      "Thống kê thời gian làm hồ sơ: sau khi nộp, các lần bấm nộp tiếp theo trên cùng tab (bấm lại, hồ sơ làm tay không dùng trợ lý) không còn tính vào hồ sơ trước — thời gian làm và số lần nộp đúng với hồ sơ trợ lý đã làm.",
    ],
  },
  {
    version: "1.28.31",
    date: "23/11/2026",
    items: [
      "Đính kèm nhiều hồ sơ (tách tab) trong cửa sổ ẩn danh: các tab hồ sơ tiếp theo mở ngay trong cửa sổ ẩn danh đang làm, không còn nhảy sang trình duyệt chính.",
    ],
  },
  {
    version: "1.28.30",
    date: "23/11/2026",
    items: [
      "Đính kèm vào ô cố định (hỗ trợ mai táng, các thủ tục Bộ Y tế, khai sinh liên thông…): chỉ báo \"đã đính\" khi tệp hiện thật trên cổng, kèm dấu ✓ xanh ở tên tệp; cổng không nhận thì báo rõ tệp nào để đính tay.",
    ],
  },
  {
    version: "1.28.29",
    date: "22/11/2026",
    items: [
      "Đăng ký hộ kinh doanh: chủ hộ trên giấy đề nghị là chính người đang đăng nhập thì tự bấm \"Sao chép thông tin đăng ký tài khoản\" ở trang chủ hộ — nhân thân khớp CSDLQG về dân cư, không còn lấy số định danh viết tay sai.",
    ],
  },
  {
    version: "1.28.28",
    date: "21/11/2026",
    items: [
      "Cổng dịch vụ công quốc gia mới: chọn quan hệ \"Bản thân\" thì các ô cổng tự điền sẵn rồi khoá (giấy tờ tùy thân, nơi cư trú) không còn bị tô đỏ là chưa điền.",
    ],
  },
  {
    version: "1.28.27",
    date: "21/11/2026",
    items: [
      "Thêm thủ tục Bắc Ninh \"Đăng ký biến động đối với trường hợp đổi tên hoặc thay đổi thông tin về người sử dụng đất…\" (1.115460): điền Đơn đăng ký biến động Mẫu số 18, khối thông tin người ủy quyền (chủ hồ sơ), đính kèm vào đúng thành phần hồ sơ, có tách giấy tờ khi đính kèm.",
    ],
  },
  {
    version: "1.28.26",
    date: "20/11/2026",
    items: [
      "Đi đến thủ tục: thêm 5 thủ tục đăng ký xe của Bộ Công an (Đăng ký xe lần đầu đối với xe nhập khẩu; Đăng ký sang tên, di chuyển xe tại Công an cấp tỉnh; Thu hồi chứng nhận đăng ký xe, biển số xe tại Công an cấp tỉnh, cấp xã và tại Cục). Trợ lý mở trang thủ tục trên Cổng dịch vụ công Bộ Công an rồi tự bấm \"Nộp hồ sơ\".",
      "Thu hồi chứng nhận đăng ký xe, biển số xe (Bộ Công an): ba thủ tục cấp tỉnh, cấp xã và tại Cục dùng chung một mẫu kê khai — trang không in mã thủ tục thì giữ đúng thủ tục đang chọn, không tự đổi sang thủ tục khác cùng mẫu.",
    ],
  },
  {
    version: "1.28.25",
    date: "20/11/2026",
    items: [
      "Cổng dịch vụ công Bắc Ninh: sau khi điền, Trợ lý soát lại hồ sơ và tự ghi lại các ô cần sửa (ô cán bộ đã sửa tay thì giữ nguyên) — bật dần theo từng thủ tục.",
    ],
  },
  {
    version: "1.28.24",
    date: "20/11/2026",
    items: [
      "Thêm thủ tục Trình báo mất hộ chiếu phổ thông (thực hiện tại cấp tỉnh) trên Cổng dịch vụ công Bộ Công an; đơn trình báo và tờ khai đính chung dòng đơn trình báo, có tách giấy tờ khi đính kèm.",
      "Thủ tục Bộ Công an: số điện thoại, email của chủ tài khoản VNeID mà cổng đã điền sẵn thì giữ nguyên, không ghi đè bằng thông tin trên giấy tờ (vd cấp lại thẻ căn cước khi cha/mẹ khai thay).",
    ],
  },
  {
    version: "1.28.23",
    date: "19/11/2026",
    items: [
      "Cấp hộ chiếu phổ thông ở trong nước, Cấp thị thực và Cấp thẻ tạm trú cho người nước ngoài tại Việt Nam: tự chọn ô \"Cơ quan tiếp nhận\" (cơ quan đã chọn ở bước chọn trường hợp hồ sơ).",
      "Các thủ tục trên Cổng dịch vụ công Bộ Công an: email đọc từ giấy tờ được làm sạch trước khi điền (dấu phẩy, dấu cách, tên miền gmail đọc lệch).",
    ],
  },
  {
    version: "1.28.22",
    date: "19/11/2026",
    items: [
      "Thêm thủ tục Trình báo mất hộ chiếu phổ thông (thực hiện tại cấp xã) trên Cổng dịch vụ công Bộ Công an; có tách giấy tờ khi đính kèm. Cha mẹ khai thay cho con thì vẫn điền, chỉ bỏ ngày cấp, nơi cấp căn cước.",
      "Cấp thẻ tạm trú cho người nước ngoài tại Việt Nam: tự gắn ảnh trang nhân thân hộ chiếu vào ô tải ảnh đầu tờ khai; Cấp thị thực cho người nước ngoài tại Việt Nam: tự gắn ảnh chân dung và ảnh trang hộ chiếu như hộ chiếu, thẻ tạm trú.",
      "Cấp hộ chiếu phổ thông ở trong nước: bấm \"Đính kèm\" mà không điền lại vẫn gắn ảnh chân dung 4x6 vào ô đầu tờ khai.",
      "Đính kèm không được tệp nào thì báo lý do cụ thể trong \"Xem chi tiết\" thay cho câu chung \"Không thực hiện được thao tác\".",
    ],
  },
  {
    version: "1.28.21",
    date: "19/11/2026",
    items: [
      "Cấp hộ chiếu phổ thông ở trong nước và Cấp thẻ tạm trú cho người nước ngoài tại Việt Nam: tự gắn ảnh chân dung 4x6 vào ô \"Ảnh chân dung\" ở đầu tờ khai; ảnh .png, .heic, .webp được tự đổi sang .jpg dưới 2 MB theo yêu cầu của cổng.",
      "Cấp hộ chiếu phổ thông ở trong nước: giấy tờ của người khác chủ tài khoản VNeID đang đăng nhập thì báo rõ lý do, không điền.",
    ],
  },
  {
    version: "1.28.20",
    date: "19/11/2026",
    items: [
      "Thêm thủ tục Cấp, cấp lại Giấy phép liên vận giữa Việt Nam, Lào và Campuchia; Công nhận và giải quyết chế độ ưu đãi người hoạt động kháng chiến bị nhiễm chất độc hóa học; Tính hoặc tính lại tiền sử dụng đất theo Nghị định số 50/2026/NĐ-CP (Lâm Đồng); có tách giấy tờ khi đính kèm.",
      "Cấp hộ chiếu phổ thông ở trong nước: nhận diện đúng thủ tục theo mã in trên trang Cổng dịch vụ công Bộ Công an; họ tên, số căn cước và thông tin cha mẹ đã khoá theo tài khoản VNeID thì không điền đè khi giấy tờ là của người khác.",
    ],
  },
  {
    version: "1.28.19",
    date: "19/11/2026",
    items: [
      "Thêm thủ tục Cấp thị thực cho người nước ngoài tại Việt Nam (thực hiện tại cấp tỉnh) và Cấp thẻ tạm trú cho người nước ngoài tại Việt Nam (Cổng dịch vụ công Bộ Công an): trang thủ tục trên Cổng dịch vụ công quốc gia không cần chọn Tỉnh/Xã, extension tự bấm \"Nộp hồ sơ\", \"Nộp trực tuyến\" rồi bấm tiếp \"Nộp hồ sơ\" trên Cổng dịch vụ công Bộ Công an; có tách giấy tờ khi đính kèm.",
      "Cổng dịch vụ công Bộ Công an: điền được ô Tỉnh và Phường/Xã của địa chỉ tạm trú, địa chỉ thường trú và nơi tạm trú của người bảo lãnh trên form cấp thị thực.",
    ],
  },
  {
    version: "1.28.18",
    date: "18/11/2026",
    items: [
      "Thêm thủ tục Đăng ký mẫu con dấu và Cấp hộ chiếu phổ thông ở trong nước (Cổng dịch vụ công Bộ Công an): trang thủ tục trên Cổng dịch vụ công quốc gia không cần chọn Tỉnh/Xã, extension tự bấm \"Nộp hồ sơ\", \"Nộp trực tuyến\" rồi bấm tiếp \"Nộp hồ sơ\" trên Cổng dịch vụ công Bộ Công an; có tách giấy tờ khi đính kèm.",
      "Cổng dịch vụ công Bộ Công an: ô Phường/Xã dạng danh sách thả xuống được chọn như người dùng bấm; ô ngày chỉ ghi năm (năm sinh cha, mẹ) chọn định dạng \"Năm\" trước khi gõ; tích được ô loại hộ chiếu.",
      "Cấp giấy phép xây dựng nhà ở riêng lẻ: luôn chọn \"Cá nhân\" ở mục tổ chức/cá nhân lập thiết kế; lấy số căn cước 12 số thay cho số chứng minh 9 số của giấy chứng nhận cũ; người nộp khác tài khoản mà giấy không ghi đủ ngày sinh thì để trống ô ngày sinh để kiểm tra.",
      "Đính chính Giấy chứng nhận đã cấp (cổng dịch vụ công mới của Lào Cai): có tách giấy tờ khi đính kèm.",
      "Xác nhận điều kiện diện tích nhà ở để đăng ký thường trú: Giấy chứng nhận được đính vào dòng giấy tờ riêng.",
      "Đăng ký đất đai lần đầu tại Khánh Hòa: đơn ghi chung nhiều người sử dụng đất trên một dòng chỉ lấy đúng người đầu tiên.",
      "Điền lượt thứ hai: ô Phường/xã dạng Choices đang trống được ghi đúng; soát lại biểu mẫu cấp giấy phép xây dựng và cải chính hộ tịch.",
      "Mốc tài khoản người nộp nay bật theo cài đặt thủ tục từ máy chủ, thủ tục mới không cần chờ phát hành lại extension.",
    ],
  },
  {
    version: "1.28.12",
    date: "16/11/2026",
    items: [
      "Thêm thủ tục Cấp thẻ căn cước cho người từ đủ 14 tuổi (Cổng dịch vụ công Bộ Công an): ô \"Đối tượng kê khai\" chọn theo tài khoản VNeID đang đăng nhập so với người cần cấp; kê khai thay thì điền thêm thông tin người cần cấp và mối quan hệ; ô Lý do cấp chọn theo giấy tờ (lần đầu / chuyển từ Chứng minh nhân dân).",
      "Thêm thủ tục Điều chỉnh thông tin về cư trú (trường hợp thay đổi chủ hộ, Cổng dịch vụ công Bộ Công an): điền chủ hộ, thành viên hộ, và đính kèm vào đúng dòng giấy tờ kèm Loại giấy tờ, Số lượng, Ghi chú; có tách giấy tờ khi đính kèm.",
      "Đăng ký tạm trú, đăng ký thường trú: sửa lỗi không đính kèm được giấy tờ vào mục \"Hồ sơ đính kèm\".",
      "Thủ tục Tư pháp: chỉ thủ tục Cấp bản sao Trích lục hộ tịch, bản sao Giấy khai sinh chuyển sang Sở Tư pháp với tài khoản cấp tỉnh; các thủ tục tư pháp khác chọn cơ quan như trước.",
      "Khai sinh liên thông: nơi sinh tại Bệnh viện Sản Nhi Lâm Đồng ghi đúng tên và địa chỉ bệnh viện.",
    ],
  },
  {
    version: "1.28.11",
    date: "16/11/2026",
    items: [
      "Thêm thủ tục Cấp lại thẻ căn cước và Cấp thẻ căn cước cho người dưới 14 tuổi (Cổng dịch vụ công Bộ Công an): ô \"Mối quan hệ của người kê khai với người cần cấp căn cước\" chọn theo cha, mẹ ghi trên giấy tờ (không trùng ai thì chọn Người đại diện hợp pháp); điền ngày sinh xong cổng tự tính ô Loại hồ sơ.",
      "Thêm thủ tục Đăng ký xe lần đầu đối với xe sản xuất, lắp ráp trong nước (Cổng dịch vụ công Bộ Công an): điền thông tin chủ xe và chọn Tỉnh, Phường/xã nhận kết quả.",
      "Thêm thủ tục Đăng ký biến động đất đai trên cổng dịch vụ công mới của Lào Cai (1.115668), có tách giấy tờ khi đính kèm.",
      "Xác định mức độ khuyết tật: Căn cước công dân được đính vào thành phần \"Bản sao các giấy tờ liên quan đến khuyết tật\" thay vì đính chung với Đơn đề nghị.",
      "Đăng ký biến động chuyển nhượng, thừa kế, tặng cho tại Khánh Hòa: tờ khai thuế, giấy nộp tiền, quyết định xử phạt được đính vào thành phần hợp đồng chuyển quyền sử dụng đất.",
      "Khai sinh liên thông: điền xong, hệ thống soát lại biểu mẫu và tự ghi lại các ô cần sửa.",
    ],
  },
  {
    version: "1.28.9",
    date: "16/11/2026",
    items: [
      "Thêm thủ tục Cấp đổi thẻ căn cước (Cổng dịch vụ công Bộ Công an): điền thông tin theo Phiếu đề nghị Mẫu DC02 và chọn cơ quan Công an tỉnh, xã theo phiếu (phiếu không ghi thì lấy theo xã của tài khoản, tô vàng để kiểm tra); nộp tại cấp tỉnh thì chỉ chọn Tỉnh; ô địa chỉ cơ quan Công an tiếp nhận chỉ có một lựa chọn thì chọn luôn.",
      "Hộ kinh doanh: các thủ tục hộ kinh doanh mở thẳng trang chủ cổng đăng ký hộ kinh doanh, không còn qua bước chọn cơ quan trên Cổng dịch vụ công quốc gia.",
      "Khai sinh liên thông: chọn đúng cơ sở y tế nơi sinh ở Hà Nội theo địa chỉ mới; bệnh viện trùng tên ở nhiều tỉnh được chọn theo tỉnh ghi trên giấy.",
      "Biểu mẫu kiểu cũ của Bộ Tư pháp: ô đã được soát và ghi lại ở lượt điền thứ hai không còn bị ghi đè bằng giá trị lượt đầu hay bị tô đỏ.",
    ],
  },
  {
    version: "1.28.2",
    date: "16/11/2026",
    items: [
      "Thêm thủ tục Thông báo lưu trú (Cổng dịch vụ công Bộ Công an): điền cơ quan thực hiện, thông tin cơ sở lưu trú và tự thêm lần lượt từng người lưu trú vào danh sách.",
      "Thêm thủ tục Đăng ký thường trú (Cổng dịch vụ công Bộ Công an): điền cơ quan thực hiện, trường hợp đăng ký, người đề nghị, chủ hộ, thành viên cùng thay đổi và đính kèm vào đúng nhóm giấy tờ theo trường hợp chỗ ở.",
      "Cổng Bộ Công an: ô Cơ quan thực hiện lấy theo cơ quan ghi trên tờ khai, giấy không ghi thì lấy theo xã của tài khoản (tô vàng để kiểm tra); ô đã chọn sẵn được giữ nguyên.",
    ],
  },
  {
    version: "1.27.12",
    date: "14/11/2026",
    items: [
      "Điền xong, hệ thống soát lại biểu mẫu và tự ghi lại các ô cần sửa cả trên biểu mẫu kiểu cũ của Bộ Tư pháp; ô cán bộ đã sửa tay được giữ nguyên.",
      "Khối địa chỉ trên biểu mẫu kiểu cũ: phần lượt đầu chưa chọn được (tên xã không có trong danh sách của cổng) vẫn được ghi lại khi soát.",
    ],
  },
  {
    version: "1.27.11",
    date: "13/11/2026",
    items: [
      "Xác nhận tình trạng hôn nhân trên Cổng dịch vụ công quốc gia mới: điền xong, hệ thống soát lại biểu mẫu và tự ghi lại các ô cần sửa.",
      "Đính kèm theo cài đặt \"Có tách hồ sơ khi đính kèm\" cho thêm 16 thủ tục (hội cấp tỉnh; đất đai Đà Nẵng; môi giới bất động sản, đăng ký phương tiện của Bộ Xây dựng; nuôi con nuôi trong nước; kinh doanh dược; nội quy lao động; thẻ hướng dẫn viên du lịch; hỗ trợ cơ sở sản xuất bị thiệt hại do dịch bệnh động vật; hỗ trợ chi phí học tập): tắt cài đặt thì đính nguyên tệp vào đúng thành phần hồ sơ, bật thì tách theo trang như trước.",
      "Khai sinh liên thông: chọn đúng cơ sở y tế nơi sinh ở Quảng Trị và Đồng Nai, kể cả tên cơ sở trước khi sáp nhập tỉnh.",
      "Đăng ký biến động chuyển nhượng, thừa kế, tặng cho tại Khánh Hòa: Đơn đứng tên chung vợ chồng thì số điện thoại lấy đúng của chủ hồ sơ.",
    ],
  },
  {
    version: "1.27.10",
    date: "12/11/2026",
    items: [
      "Thêm thủ tục đăng ký thay đổi biện pháp bảo đảm bằng quyền sử dụng đất, tài sản gắn liền với đất tại Bắc Ninh (1.011442): điền Phiếu yêu cầu Mẫu 02a, điền khối thông tin người ủy quyền (tự chọn đúng loại doanh nghiệp / tổ chức / cá nhân), đính kèm vào đúng thành phần hồ sơ — tệp scan chung cả bộ đính được cả khi bật hoặc tắt \"Có tách hồ sơ khi đính kèm\".",
      "Nộp hồ sơ: một lần bấm Gửi hồ sơ không còn bị ghi thành nhiều mốc nộp khi trang được nạp lại tiện ích.",
      "Ô ngày có lịch chọn: đang mở sẵn lịch của ô khác thì đóng lại trước khi chọn, ngày sinh không còn bị xoá trắng.",
    ],
  },
  {
    version: "1.27.7",
    date: "11/11/2026",
    items: [
      "Thẻ xác nhận đồng ý xử lý dữ liệu: thêm mục \"Xử lý tự động bằng trí tuệ nhân tạo (AI)\"; nội dung thẻ lấy từ hệ thống nên cập nhật không cần nâng phiên bản.",
      "Thủ tục nộp tại Sở hoặc UBND xã: tài khoản Trung tâm phục vụ hành chính công tỉnh nộp Sở, tài khoản có xã nộp UBND xã đó.",
      "Kiểm tra kết quả tập sự hành nghề công chứng (1.013818): tự điền Giấy đăng ký tham dự (Mẫu TP-TSCC-10) từ giấy tờ đã tải lên.",
      "Trích lục hộ tịch, đăng ký khai sinh, thay đổi cải chính hộ tịch trên Cổng dịch vụ công quốc gia mới: nhận diện thủ tục ngay theo đường dẫn trang.",
      "Hộ kinh doanh: tài khoản Xã Đơn Dương (Lâm Đồng) và Phường Nam Nha Trang (Khánh Hòa) chỉ ghi phần chữ trong ngoặc của tên ngành vào ô mô tả; tên ngành không có ngoặc thì để trống.",
    ],
  },
  {
    version: "1.27.5",
    date: "10/11/2026",
    items: [
      "Thêm thủ tục cấp lại Giấy chứng nhận do bị mất tại Bắc Ninh (1.115465), đính chính Giấy chứng nhận đã cấp tại Khánh Hòa (1.012790) và cấp thẻ hướng dẫn viên du lịch quốc tế (1.004628).",
      "Đăng ký hộ kinh doanh: nút \"Tạo tờ khai đăng ký hộ kinh doanh\" mở tab soạn Giấy đề nghị (Mẫu số 1) để in cho công dân ký; đã có tờ khai thì điền thẳng các trang theo tờ khai, không cần quét lại.",
      "Đính chính Giấy chứng nhận lần đầu có sai sót tại Bắc Ninh (1.115446): khối thông tin trường hợp được ủy quyền điền theo người ủy quyền (chủ hồ sơ).",
      "Thủ tục đất đai Khánh Hòa: bật \"Có tách hồ sơ khi đính kèm\" thì tệp PDF gộp được tách thành từng giấy trước khi đính kèm vào đúng dòng.",
      "Đã tự nhận diện được thủ tục theo trang thì khóa ô chọn thủ tục, tránh đổi nhầm.",
    ],
  },
  {
    version: "1.27.4",
    date: "10/11/2026",
    items: [
      "Khánh Hòa: tài khoản Phường Bắc Nha Trang lập hộ kinh doanh để trống ô mô tả dưới tên ngành (chỉ giữ tên ngành cổng tự hiện theo mã), như Phường Yên Bái và Đắk Bla.",
    ],
  },
  {
    version: "1.27.3",
    date: "10/11/2026",
    items: [
      "Tư pháp trên Cổng dịch vụ công quốc gia mới: nhập số điện thoại người nộp không còn làm mất giấy tờ tùy thân, ngày cấp, nơi cấp, nơi cư trú của người nộp — cổng xoá thì extension tự ghi lại.",
    ],
  },
  {
    version: "1.27.2",
    date: "10/11/2026",
    items: [
      "Khánh Hòa: cổng dịch vụ công đang lỗi ở Phường Bắc Nha Trang (hiện hai dòng trùng tên) — tài khoản Phường Bắc Nha Trang tự chọn dòng trên rồi chọn lại dòng dưới cho đúng cơ quan.",
    ],
  },
  {
    version: "1.27.1",
    date: "9/11/2026",
    items: [
      "Lai Châu: thêm thủ tục chuyển mục đích sử dụng đất, gia hạn sử dụng đất đối với các xã miền núi, biên giới (1.115578); giao đất, cho thuê đất, giao rừng, cho thuê rừng (1.115577); đăng ký, cấp Giấy chứng nhận đối với toàn bộ diện tích đất đang sử dụng theo khoản 2 Điều 24 Nghị định 101/2024/NĐ-CP (1.115590).",
      "Thêm thủ tục tiếp nhận đối tượng cần bảo vệ khẩn cấp (1.116908) và tiếp nhận đối tượng bảo trợ xã hội có hoàn cảnh đặc biệt khó khăn (1.116907) vào cơ sở trợ giúp xã hội: đối tượng là chủ hồ sơ, người giám hộ là người nộp.",
      "Thêm thủ tục cấp Giấy chứng nhận khóa cập nhật kiến thức cho hướng dẫn viên du lịch (1.004605) và đăng ký mua, thuê mua, thuê nhà ở xã hội tại Tuyên Quang (1.014632).",
      "Đổi Tỉnh xong, ô Phường/Xã chờ cổng nạp xong danh sách xã của tỉnh mới rồi mới chọn, không còn bị bỏ trống.",
      "Khai sinh liên thông: cha/mẹ quốc tịch nước ngoài điền số hộ chiếu, ngày cấp, nơi cấp; phường Song Liễu chỉ đính kèm Giấy chứng sinh; phường Nha Trang ghi người giám hộ trên thẻ BHYT là mẹ. Đăng ký lại khai sinh: người được ủy quyền đi nộp không bị nhận nhầm là người được khai sinh.",
      "Trích lục hộ tịch: số đăng ký lấy đúng số in trên giấy; trích lục khai tử không lấy nơi chết làm nơi cư trú, ô cơ quan đăng ký giữ đủ tên.",
      "Khánh Hòa: giấy tờ ghi xã/phường cũ trước sáp nhập vẫn chọn đúng xã/phường mới; nơi sinh là bệnh viện trong tỉnh chọn đúng xã/phường; xác định mức độ khuyết tật ghi sẵn ô Ghi chú.",
    ],
  },
  {
    version: "1.27",
    date: "6/11/2026",
    items: [
      "Khánh Hòa: thêm thủ tục cấp đổi Giấy chứng nhận; đăng ký biến động khi chuyển nhượng, thừa kế, tặng cho quyền sử dụng đất; đăng ký tài sản gắn liền với thửa đất đã cấp Giấy chứng nhận; xác nhận tiếp tục sử dụng đất nông nghiệp.",
      "Tuyên Quang: thêm thủ tục đăng ký đất đai, cấp Giấy chứng nhận lần đầu cho hộ gia đình, cá nhân (quy trình VBDLIS và iLis).",
      "Thêm thủ tục hòa giải tranh chấp đất đai và đăng ký tham dự kiểm tra kết quả tập sự hành nghề công chứng.",
      "Hưng Yên, Tuyên Quang: giấy tờ ghi tỉnh mới nhưng xã cũ của tỉnh đã sáp nhập vẫn chọn đúng xã/phường.",
      "Đăng ký khai sinh cho người đã có hồ sơ, giấy tờ cá nhân (1.004772): khi tách giấy tờ, các giấy cùng loại được đánh số (Căn cước công dân 1, 2...).",
      "Thông báo của trợ lý xưng \"tôi\" thay cho \"em\".",
    ],
  },
  {
    version: "1.26.9",
    date: "4/11/2026",
    items: [
      "Tuyên Quang: thêm thủ tục đính chính Giấy chứng nhận đã cấp lần đầu có sai sót (1.012796) và giao đất, cho thuê đất, chuyển mục đích sử dụng đất, gia hạn sử dụng đất (1.013949); chọn quy trình VBDLIS hoặc iLis trên cổng vẫn giữ giấy tờ đã tải lên.",
      "Ô cổng tự chọn sẵn theo tài khoản đăng nhập (giới tính, tỉnh...) mà giấy tờ không có thông tin: xoá trắng và tô đỏ để cán bộ nhập tay.",
      "Cấp Giấy chứng nhận đủ điều kiện an toàn thực phẩm (2.000591) tại Đà Nẵng: tích Sở xong tự chọn Chi cục An toàn thực phẩm thành phố.",
      "Hỗ trợ chi phí mai táng đối tượng bảo trợ xã hội, phường Nha Trang: chủ hồ sơ là người đề nghị trên tờ khai.",
      "Đăng ký cấp Giấy chứng nhận nhận chuyển nhượng dự án bất động sản (Đà Nẵng): chỉ tách file theo trang khi bật \"Có tách hồ sơ khi đính kèm\".",
      "Phường Đắk Bla: để trống ô mô tả ngành nghề, địa chỉ nhận kết quả là nơi nhận trực tiếp của phường.",
    ],
  },
  {
    version: "1.26.7",
    date: "4/11/2026",
    items: [
      "Thêm thủ tục tổ chức biểu diễn nghệ thuật (cổng Bộ VHTTDL): điền theo văn bản đề nghị, nhận biết tài khoản đăng nhập có phải tổ chức đề nghị hay không.",
      "Khánh Hòa: thêm thủ tục đăng ký đất đai, cấp Giấy chứng nhận lần đầu (1.013978) và giao đất, cho thuê đất, chuyển mục đích sử dụng đất (1.013949).",
      "Cấp thẻ hướng dẫn viên du lịch tại điểm, cấp đổi và cấp lại thẻ hướng dẫn viên: dùng được cho tài khoản mọi tỉnh.",
      "Cấp bản sao văn bằng từ sổ gốc: bật \"Lấy người nộp theo tờ khai\" thì người nộp ghi theo chủ văn bằng.",
    ],
  },
  {
    version: "1.26.6",
    date: "3/11/2026",
    items: [
      "Thêm thủ tục cấp trích lục hoặc sao hồ sơ người có công với cách mạng (cổng Bộ Nội vụ): điền theo đơn đề nghị và CCCD, nhận biết tự nộp hay nộp thay theo tài khoản đăng nhập.",
      "Thêm thủ tục cấp lại Chứng chỉ hành nghề bảo quản, tu bổ, phục hồi di tích (cổng Bộ VHTTDL).",
    ],
  },
  {
    version: "1.26.5",
    date: "3/11/2026",
    items: [
      "Thêm thủ tục cấp Chứng chỉ hành nghề bảo quản, tu bổ, phục hồi di tích (cổng Bộ VHTTDL): tự nhận biết tự nộp hay nộp thay theo tài khoản đăng nhập.",
    ],
  },
  {
    version: "1.26.4",
    date: "2/11/2026",
    items: [
      "Đính kèm lại: dòng đã có tệp vẫn được nhận ra đúng thứ tự, chỉ gắn tệp chưa có trên dòng và báo số tệp bỏ qua; mục \"Giấy tờ khác\" (iGate) không thêm dòng trùng.",
      "Bắc Ninh: điền lại khối người được ủy quyền không làm cổng nạp đè form trống; đổi loại đối tượng thì chờ khối mới hiện ra rồi mới điền.",
    ],
  },
  {
    version: "1.26",
    date: "2/11/2026",
    items: [
      "Tệp quét lớn (trên 10 MB) được nén trước khi gửi đọc giấy tờ, mạng chậm vẫn gửi nhanh; tệp đính lên cổng vẫn là bản gốc.",
      "Bấm điền/đính kèm lại không phải tải lại tệp đã gửi ở lượt trước, đỡ chờ lâu ở bước đính kèm.",
      "Đính kèm tách nhiều tab: nộp xong một tab thì báo \"Đã nộp X/N hồ sơ\", nộp đủ các tab mới hỏi đánh giá.",
      "Trợ cấp thờ cúng liệt sĩ và trợ cấp khi người có công từ trần: bật \"Có tách hồ sơ khi đính kèm\" thì tệp PDF gộp được tách thành từng giấy tờ riêng, bỏ trang trắng.",
      "Mã hỗ trợ nằm cùng hàng nút ở chân panel, không bị thủ tục dài đẩy khuất.",
    ],
  },
  {
    version: "1.25.10",
    date: "29/10/2026",
    items: [
      "Lào Cai (cổng iGate mới): thêm 9 thủ tục đất đai — đăng ký GCN chuyển quyền trước 2024, đăng ký biến động chia tách tổ chức, xác nhận tiếp tục sử dụng đất nông nghiệp, đăng ký biến động theo thỏa thuận/bản án, chuyển mục đích sử dụng đất cấp phường/xã, tổ chức kinh tế nhận chuyển nhượng QSDĐ dự án, sử dụng đất kết hợp đa mục đích, xác định lại diện tích đất ở, đính chính Giấy chứng nhận — trợ lý xác định đúng người đi nộp theo tài khoản đăng nhập.",
    ],
  },
  {
    version: "1.25.9",
    date: "29/10/2026",
    items: [
      "Lào Cai (cổng iGate mới): giao đất/cho thuê đất, cho thuê đất sau trúng đấu giá, điều chỉnh quyết định giao đất, cấp GCN nhận chuyển nhượng dự án bất động sản, chuyển mục đích sử dụng đất — trợ lý xác định đúng người đi nộp (chủ hồ sơ hay người được ủy quyền) theo tài khoản đăng nhập.",
      "Đà Nẵng: thêm thủ tục đăng ký biến động theo thỏa thuận của thành viên hộ gia đình/vợ chồng (1.013980); khi kê khai, trợ lý chọn đúng thẻ Văn phòng Đăng ký đất đai.",
    ],
  },
  {
    version: "1.25.8",
    date: "28/10/2026",
    items: [
      "Đăng ký hộ kinh doanh và doanh nghiệp (cổng ĐKKD): trên máy chậm, trợ lý chờ trang ổn định và kiểm tra lại từng ô trước khi bấm Lưu, điền bù ô bị cổng xoá; sau khi Lưu kiểm tra lại rồi mới sang trang kế, trang nào chưa đủ sẽ được báo ở cuối.",
    ],
  },
  {
    version: "1.25.7",
    date: "28/10/2026",
    items: [
      "Mã hỗ trợ và các nút Hướng dẫn/Cài đặt luôn hiện ở đáy panel, kể cả khi cửa sổ trình duyệt thấp; phóng to cửa sổ lại thì panel giãn theo.",
      "Thủ tục hộ kinh doanh: tệp gồm nhiều giấy tờ được tách theo trang trước khi đính kèm.",
      "Bắc Ninh: eform cũ dùng mã thành phần hồ sơ cũ vẫn đính kèm được.",
    ],
  },
  {
    version: "1.25.3",
    date: "26/10/2026",
    items: [
      "Liên thông khai sinh: bù các ô còn trống của khối \"Thông tin người yêu cầu\" (giới tính, ngày cấp, nơi cấp, nơi cư trú) theo đúng người trong giấy tờ trùng người đăng nhập.",
    ],
  },
  {
    version: "1.25",
    date: "26/10/2026",
    items: [
      "Ghi lại các ô cán bộ sửa hoặc tự điền thêm sau khi trợ lý điền (lúc sửa và lúc sang bước đính kèm), để cải thiện độ chính xác đọc giấy tờ.",
      "Cổng Bộ Giáo dục và Đào tạo: bỏ tích đúng các dòng giấy tờ không đính kèm.",
    ],
  },
  {
    version: "1.24.3",
    date: "23/10/2026",
    items: [
      "Trang nộp hồ sơ mới (Cổng DVC quốc gia): chuyển sang hồ sơ khác trong cùng tab vẫn điền đúng biểu mẫu đang hiện, không còn ô báo xanh mà trống.",
      "Cấp giấy phép xây dựng (Bộ Xây dựng): bỏ tích các dòng giấy tờ không đính, chỉ tích lại dòng đã đính được; người đăng nhập VNeID là người nộp kiêm chủ hộ.",
      "Bắc Ninh: ô Số lượng của dòng Bản chính/Bản sao ghi đúng số tệp đã đính.",
      "Ô \"Thủ tục\" hiện số thủ tục trong danh mục và số kết quả khi tìm.",
    ],
  },
  {
    version: "1.24.2",
    date: "21/10/2026",
    items: [
      "Ô \"Đi đến thủ tục\" chỉ hiện thủ tục riêng của đúng tỉnh tài khoản; đổi tài khoản ngay trong panel thì danh sách tự nạp lại.",
      "Bắc Ninh: thêm thủ tục đăng ký biến động theo thỏa thuận (1.115470), đọc thông tin người được ủy quyền như đăng ký biến động đất đai.",
    ],
  },
  {
    version: "1.24",
    date: "21/10/2026",
    items: [
      "Gộp các bản sửa 1.23.1 – 1.23.10 thành bản ổn định.",
      "Trang nộp hồ sơ mới (Cổng DVC quốc gia): điền biểu mẫu và đính kèm một lần; hết lỗi đổi hồ sơ khác thì ô báo xanh mà trống; ô bị cổng xoá tô đỏ.",
      "Trang nộp hồ sơ cũ: Xã chưa vào thì chỉ chọn lại Xã, giữ nguyên Tỉnh và Địa chỉ.",
      "Thêm thủ tục form Quảng Ngãi; Lào Cai đối chiếu đúng người nộp thủ tục đất đai.",
      "Chạy nhẹ hơn trên máy cấu hình thấp.",
    ],
  },
  {
    version: "1.23.10",
    date: "19/10/2026",
    items: [
      "Trang nộp hồ sơ cũ: Tỉnh đã chọn đúng mà Xã chưa vào thì chỉ chọn lại Xã, không xoá Tỉnh và ô Địa chỉ đã điền.",
      "Thủ tục được cấu hình không cần đính kèm giấy tờ nào (vd chỉ đính văn bản ủy quyền mà hồ sơ không có) không còn báo lỗi.",
    ],
  },
  {
    version: "1.23.9",
    date: "19/10/2026",
    items: [
      "Trang nộp hồ sơ mới (Cổng DVC quốc gia): điền xong kiểm tra lại từng ô — ô bị cổng tự xoá sau khi điền giờ tô đỏ thay vì báo xanh.",
      "Chạy nhẹ hơn trên máy cấu hình thấp: không cuộn theo từng ô, chờ biểu mẫu lâu hơn trước khi báo lỗi.",
    ],
  },
  {
    version: "1.23.8",
    date: "17/10/2026",
    items: [
      "Hỗ trợ điền các thủ tục form của Quảng Ngãi.",
    ],
  },
  {
    version: "1.23.7",
    date: "16/10/2026",
    items: [
      "Lào Cai: đối chiếu đúng người nộp với tài khoản cho xác nhận tiếp tục sử dụng đất nông nghiệp, đăng ký biến động (chuyển nhượng, thừa kế, tặng cho; đổi tên người sử dụng đất) và đính chính giấy chứng nhận đã cấp.",
    ],
  },
  {
    version: "1.23.5",
    date: "14/10/2026",
    items: [
      "Cổng DVC quốc gia: ô \"Kính gửi\" / \"Tại\" lấy theo cơ quan đã chọn ở bước \"Chọn cơ quan thực hiện\" (nộp hộ về xã khác vẫn đúng nơi nhận).",
      "Trang nộp hồ sơ mới: trang tự cuộn theo ô đang điền và dòng đang đính kèm, xong thì về đầu trang.",
      "Không còn tự chọn nhầm thủ tục khi đang xem trang thông tin thủ tục trên Cổng DVC quốc gia.",
      "Hộ kinh doanh: chọn lại đúng Tỉnh khi hồ sơ cũ đang đứng ở tỉnh trước sáp nhập, không còn thiếu Phường/Xã.",
    ],
  },
  {
    version: "1.23.1",
    date: "13/10/2026",
    items: [
      "Trang nộp hồ sơ mới (Cổng DVC quốc gia): thêm nút \"Điền biểu mẫu và đính kèm hồ sơ\" làm cả hai việc một lần.",
      "Bộ Xây dựng: nhận đúng thủ tục gia hạn giấy phép xây dựng có tên dài.",
      "Điền đúng người nộp: miễn, giảm học phí (Bộ GD&ĐT); đăng ký nội quy lao động (Bộ Nội vụ).",
    ],
  },
  {
    version: "1.23",
    date: "12/10/2026",
    items: [
      "Ảnh từ điện thoại (QR): không còn mất ảnh khi trang chuyển bước; điện thoại gửi từng tệp, có % tiến độ.",
      "Trang hộ tịch mới (Cổng DVC quốc gia): xem trước tài liệu đã đính; không đính trùng, tự dọn tệp tải lỗi.",
      "Tệp lớn tự nén dưới 2MB theo yêu cầu cổng; ảnh iPhone (HEIC) tự đổi sang JPG.",
      "Bộ Xây dựng: tự bỏ tick các dòng không có giấy tờ, chuyển bước được ngay.",
      "Hộ kinh doanh: điền 8 trang gọn hơn, panel không nhấp nháy, tiêu đề không vỡ dòng.",
      "Điền đúng chủ hồ sơ: chia, tách, sáp nhập hội; người có công từ trần.",
      "Xã Bát Xát: gợi ý tệp đã quét gần đây để chọn đính kèm (tắt được trong Cài đặt).",
      "Máy quầy tự cập nhật lại bình thường sau khi Chrome bị tắt giữa lượt tách hồ sơ.",
    ],
  },
  {
    version: "1.22",
    date: "7/10/2026",
    items: [
      "Điền được trang nộp hồ sơ hộ tịch MỚI trên Cổng DVC quốc gia (khai tử, trích lục, cải chính…).",
      "Không mất thông tin đã điền khi đổi ô \"Quan hệ…\" (đăng ký lại khai sinh, trích lục, cải chính).",
      "Đăng ký hộ kinh doanh: ghi nhận \"đã nộp\" đầy đủ, không còn sót sau khi bấm nộp.",
      "Kết hôn: bên nam/nữ trùng chủ tài khoản được điền theo dữ liệu VNeID.",
      "Đà Nẵng: tự bấm đúng thẻ \"Nộp trực tuyến\" theo phường (vd Liên Chiểu → Khu vực 5); tệp hộ kinh doanh tự bỏ dấu tên.",
      "Cài đặt: đổi tên thành \"Lấy người nộp theo tờ khai\", mô tả rõ hơn.",
    ],
  },
  {
    version: "1.21",
    date: "5/10/2026",
    items: [
      "Không còn tự thoát ra màn đăng nhập khi mạng hoặc máy chủ chập chờn.",
      "Ghi nhận \"đã nộp hồ sơ\" ổn định hơn, kể cả khi mất mạng đúng lúc bấm nộp.",
      "Đính kèm cổng Tư pháp: tự thử lại khi cổng lỗi, không bỏ sót tệp.",
      "Chọn đúng Phường/Xã khi cổng ghi khác dấu hoặc khác tiền tố (vd Hiệp Hòa).",
      "Bắc Ninh: địa chỉ trong tờ khai ghi đúng \"Thành phố Bắc Ninh\".",
      "Bộ VHTTDL: điền đủ thẻ hướng dẫn viên (ngày cấp, nơi cấp, loại thẻ) và số lượng băng-rôn.",
      "Không giữ thông tin tài khoản đăng nhập điền nhầm cho người nộp khác.",
      "Thêm thủ tục mới: giấy phép khám chữa bệnh, hành nghề y; thi tuyển công chức; thủ tục Lào Cai, Đà Nẵng.",
    ],
  },
  {
    version: "1.20",
    date: "28/9/2026",
    items: [
      "Cấp phù hiệu xe (Bộ Xây dựng): điền đủ các ô chọn (Kính gửi, Dịch vụ, Loại phương tiện, Màu sơn, Nước sản xuất…) nhanh hơn, không còn trống, chọn nhầm hay hiện mã số.",
      "Cài đặt: thêm tuỳ chọn \"Đổi tên tệp theo loại giấy tờ khi đính kèm\" — tắt để giữ tên tệp gốc.",
      "Đính kèm xong vẫn giữ danh sách giấy tờ để rà soát hoặc đính lại.",
      "Máy quét: chỉ nhận giấy tờ quét trong lúc đang làm hồ sơ, không tự lấy tệp quét cũ trên máy.",
      "Bộ VHTTDL (thẻ hướng dẫn viên…): điền đúng ô của từng khối, không ghi nhầm sang người nộp; chọn được Phường/Xã, Tỉnh.",
      "Bắc Ninh: chọn đúng Tỉnh, Phường/Xã khi cổng ghi tên khác giấy tờ; điền đúng loại đất từng thửa.",
      "Đăng ký tàu cá: không còn ghi đè tên chủ tàu lên phần người nộp.",
    ],
  },
  {
    version: "1.19.8",
    date: "25/9/2026",
    items: [
      "Chứng thực bản sao: bật \"Có tách hồ sơ khi đính kèm\" trong Cài đặt để tách file gộp nhiều giấy tờ thành từng tài liệu; khi tách hồ sơ, căn cước được đính đúng dòng đầu của hồ sơ riêng.",
      "Đính kèm: nhận thêm thông báo \"Không tải được file hoặc lưu thất bại\" để đính tiếp tệp khác rồi tự đính lại; một tệp lỗi không còn làm hỏng cả lượt đính chứng thực chữ ký.",
      "Liên thông khai sinh: trợ lý điền hộ bước \"Chọn cơ quan thực hiện\".",
      "Thêm thủ tục: Thông báo sửa đổi, bổ sung nội dung chương trình khuyến mại (Bộ Công Thương), Gia hạn chứng chỉ hành nghề thú y và các thủ tục đất đai tỉnh Lào Cai.",
      "Đăng ký doanh nghiệp: tự nhận đúng loại hình công ty (TNHH, cổ phần…) để chọn thủ tục.",
      "Điền được tên dân tộc có dấu nháy (vd dân tộc Cơ Ho).",
      "Không còn lưu giấy tờ của hồ sơ trước trên máy; dữ liệu cũ tự được dọn khi cập nhật.",
    ],
  },
  {
    version: "1.19",
    date: "19/9/2026",
    items: [
      "Cổng dịch vụ công báo lỗi tải tệp (\"…thất bại\"): trợ lý không còn đứng chờ lâu mà đính tiếp các tệp khác rồi tự đính lại tệp lỗi, kèm thông báo \"Dịch vụ công đang lỗi — em đang đính kèm lại\".",
      "Hộ kinh doanh, đăng ký doanh nghiệp (dkkd.gov.vn): điền Tỉnh và Phường/Xã không còn bị hụt Phường/Xã khi cổng tải lại danh sách địa bàn; sửa điền địa chỉ kinh doanh.",
      "Liên thông khai sinh: ô Tỉnh, Phường/Xã không còn bị treo — trợ lý không chọn được thì trả ô lại để cán bộ chọn tay bình thường.",
    ],
  },
  {
    version: "1.18.8",
    date: "17/9/2026",
    items: [
      "Bảng thành phần hồ sơ chia nhánh (\"a) Đối với trường hợp…\"): trợ lý chỉ đính vào đúng nhánh của giấy tờ, không lẫn sang nhánh khác.",
      "Cổng iGate VNPT: tích được ô chọn giấy tờ ở từng dòng thành phần hồ sơ.",
    ],
  },
  {
    version: "1.18.7",
    date: "16/9/2026",
    items: [
      "Chuẩn bị cho thủ tục liên thông đăng ký khai tử: ô thời gian chết điền được cả giờ và phút, giấy tờ chỉ ghi tháng/năm hoặc năm cũng điền được.",
      "Những ô mà cổng đã có sẵn thông tin người yêu cầu thì lấy thẳng từ đó, không gõ lại từ giấy tờ.",
    ],
  },
  {
    version: "1.18.6",
    date: "16/9/2026",
    items: [
      "Panel có nút Chuyển thủ tục khác: chọn thủ tục là mở trang ngay, dùng tỉnh/xã đã lưu.",
      "Đính kèm: lỗi của một tệp không còn kéo theo tệp khác, và khớp đúng những tên tài liệu gần giống nhau.",
      "Biểu mẫu hộ tịch dựng lại khối sau khi điền (ô Khác, Tỉnh/Phường bị xoá trắng) nay được điền bù.",
      "Đăng ký hộ kinh doanh: bấm quét khi đang ở màn đăng ký thì trợ lý tự vào đúng luồng Thành lập mới rồi điền tiếp.",
      "Cổng tỉnh Quảng Ninh: bấm Chuyển thủ tục khác không còn làm mất lệnh mở thủ tục.",
    ],
  },
  {
    version: "1.18.5",
    date: "14/9/2026",
    items: [
      "Sửa lỗi đính kèm giấy tờ vào hồ sơ.",
    ],
  },
  {
    version: "1.18.4",
    date: "14/9/2026",
    items: [
      "Mở được thủ tục Đăng ký mua, thuê mua, thuê nhà ở xã hội (Bắc Ninh) từ ô Đi đến thủ tục: trợ lý đi qua cổng dịch vụ công quốc gia rồi tự chuyển sang đúng thủ tục trên cổng Bắc Ninh.",
    ],
  },
  {
    version: "1.18.3",
    date: "14/9/2026",
    items: [
      "Chỉ cần chọn Tỉnh/Thành phố là trợ lý tìm được cơ quan thực hiện; Phường/Xã không còn bắt buộc.",
      "Thẻ đánh giá sau khi gửi hồ sơ dễ đọc hơn khi rê chuột và khi đã chọn lý do.",
    ],
  },
  {
    version: "1.18.2",
    date: "14/9/2026",
    items: [
      "Sửa lỗi sau khi trợ lý tự cập nhật, bấm biểu tượng mở lại bảng thì các lần điền hồ sơ báo lỗi.",
    ],
  },
  {
    version: "1.18.1",
    date: "14/9/2026",
    items: [
      "Báo phiên bản đang chạy cho máy quét tại quầy để quản trị thấy từng máy dùng bản nào.",
    ],
  },
  {
    version: "1.18",
    date: "12/9/2026",
    items: [
      "Trợ lý đổi tên thành “Trợ lý nhân dân”.",
      "Thêm bước đánh giá trải nghiệm sau khi bấm Gửi hồ sơ; không bắt buộc.",
      "Ghi nhận thời điểm nộp hồ sơ: báo cáo hiện giờ nộp, số lần nộp và thời gian làm.",
      "Đính kèm: một tài liệu lỗi không còn chặn các tài liệu còn lại.",
      "Đính kèm chỉ báo thành công khi cổng thật sự ghi nhận; cổng lỗi thì hiện rõ lý do.",
      "Sửa lỗi một số ảnh chụp từ điện thoại không gộp được vào PDF.",
      "Khắc phục trường hợp điện thoại báo đã gửi ảnh nhưng máy tính không nhận được.",
      "Chứng thực chữ ký người dịch: tự đánh số thành phần hồ sơ trùng tên.",
      "Hỗ trợ thêm cổng Một cửa Bộ Nội vụ và cổng dịch vụ công Quảng Ninh.",
    ],
  },
  {
    version: "1.17",
    date: "8/9/2026",
    items: [
      "Thêm nút Xem báo cáo ở góc dưới trợ lý: mở thẳng bảng thống kê của đơn vị, tự đăng nhập bằng tài khoản đang dùng.",
    ],
  },
  {
    version: "1.16",
    date: "7/9/2026",
    items: [
      "Sửa lỗi ảnh giấy tờ chụp từ điện thoại qua mã QR không hiện lên máy tính; nay ảnh về đầy đủ.",
      "Nhận diện thủ tục: khi chuyển sang trang hoặc thủ tục chưa hỗ trợ nhận diện, tự bỏ chọn thủ tục cũ thay vì kẹt ở thủ tục trước.",
      "Đăng ký doanh nghiệp: hoàn thiện luồng điền cho thủ tục thành lập doanh nghiệp trên cổng đăng ký kinh doanh.",
      "Tự điền mô tả ngành nghề kinh doanh khi tờ khai chưa ghi mã ngành.",
      "Bắc Ninh: điền biểu mẫu ổn định hơn và tự điền nơi cấp giấy tờ tùy thân.",
      "Đi đến thủ tục và Chọn cơ quan thực hiện: chọn Tỉnh và Phường/Xã chính xác, ổn định hơn.",
    ],
  },
  {
    version: "1.15",
    date: "1/9/2026",
    items: [
      "Cập nhật kết nối máy chủ mới, giúp trợ lý hoạt động ổn định và liên tục.",
      "Hỗ trợ thêm nhiều thủ tục đất đai của thành phố Đà Nẵng: giao đất/cho thuê đất, chuyển mục đích sử dụng đất, tách/hợp thửa đất.",
      "Hỗ trợ thủ tục đăng ký đất đai và cấp Giấy chứng nhận quyền sử dụng đất lần đầu.",
      "Hỗ trợ thủ tục cấp đổi Giấy chứng nhận và xóa đăng ký biện pháp bảo đảm bằng quyền sử dụng đất.",
      "Nhận diện thủ tục chính xác và ổn định hơn theo tên hiển thị trên cổng dịch vụ công (ít bị nhận nhầm hơn).",
    ],
  },
  {
    version: "1.14",
    date: "23/8/2026",
    items: [
      "Thêm mục Đi đến thủ tục: mở đúng trang kê khai trên Cổng Dịch vụ công quốc gia, tự chọn Tỉnh và Phường/Xã ở bước Chọn cơ quan thực hiện, rồi bấm Nộp trực tuyến và xác nhận thông tin chung giúp cán bộ.",
      "Chọn nhanh tỉnh và phường/xã theo danh mục hành chính mới sau sáp nhập ngay trên trợ lý.",
      "Điền chính xác và đúng thứ tự thông tin Người nộp hồ sơ và Chủ hồ sơ ở các thủ tục có hai vai trò.",
      "Đăng ký hộ kinh doanh: hoàn thiện luồng điền cho thủ tục Thay đổi nội dung đăng ký và Chấm dứt hoạt động.",
      "Hỗ trợ đính kèm cho thủ tục Chứng thực bản sao từ bản chính và Chứng thực chữ ký người dịch là cộng tác viên: mỗi tài liệu được tách thành một hồ sơ riêng, xử lý tuần tự trên từng tab kèm hiển thị tiến độ.",
      "Ảnh giấy tờ khi đính kèm được chuyển sang PDF giữ nguyên chất lượng (không nén lại); gộp và tách nhiều tài liệu chính xác hơn.",
      "Cải thiện độ ổn định khi điền trên biểu mẫu eForm cũ và nhóm thủ tục chứng thực (tách/gộp hồ sơ).",
    ],
  },
  {
    version: "1.13",
    date: "16/8/2026",
    items: [
      "Giữ nguyên giấy tờ đã chọn khi tải lại hoặc chuyển bước trong cùng thủ tục; tự xóa giấy tờ cũ khi chuyển sang thủ tục khác để tránh dùng nhầm hồ sơ.",
      "Tự nhận diện lại thủ tục khi cổng dịch vụ công chuyển trang không tải lại; cho phép người dùng bấm chọn thủ tục khác nếu kết quả nhận diện chưa chính xác.",
      "Sau khi máy chủ trả dữ liệu, Trợ lý tự thu nhỏ trước khi điền để cán bộ dễ quan sát biểu mẫu; tự mở lại nếu không điền được hoặc khi đến bước đính kèm.",
      "Rút gọn thông báo kết quả điền, bổ sung nút Xem chi tiết khi có trường chưa khớp và không hiển thị lỗi kỹ thuật thô.",
      "Hiển thị thông báo hoàn tất ngay trên trang sau khi điền hoặc đính kèm hồ sơ; cải thiện màu hover, focus và khả năng đọc của ô chọn thủ tục.",
      "Giảm dung lượng gửi hồ sơ lên máy chủ bằng multipart binary; dùng chung một API cho quét điền và phân tích đính kèm.",
    ],
  },
  {
    version: "1.12",
    date: "13/8/2026",
    items: [
      "Chỉnh sửa để phù hợp với trình duyệt firefox",
      "Sửa một số lỗi về đăng ký hộ kinh doanh",
      "Bổ sung tùy chọn ghi nhớ đăng nhập: tự điền tài khoản và mật khẩu ở lần đăng nhập sau khi người dùng chủ động bật tính năng.",
      "Nhận ổn định các tệp PDF dung lượng lớn tải từ điện thoại về máy tính.",
      "Điền chính xác hơn phường/xã sau sáp nhập trên biểu mẫu (khắc phục trường hợp chọn nhầm đơn vị có tên gần giống).",
      "Tối ưu thêm về phần chứng thực tránh trường hợp các file quá lớn"
    ],
  },
  {
    version: "1.11",
    date: "9/8/2026",
    items: [
      "Cải tiến luồng đính kèm nhiều tab cho nhóm thủ tục chứng thực: mỗi bộ tài liệu được xử lý tuần tự trên từng tab, hạn chế nhầm lẫn và sai sót.",
      "Khắc phục lỗi không đính kèm được tệp Word (.docx).",
      "Thông báo lỗi rõ ràng, dễ hiểu hơn khi gặp sự cố: đính kèm sai định dạng tệp, hoặc tệp/tổng dung lượng vượt quá giới hạn cho phép.",
    ],
  },
  {
    version: "1.10",
    date: "6/8/2026",
    items: [
      "Bổ sung bước xác nhận đồng ý xử lý dữ liệu cá nhân trước khi tự động điền: hiển thị đầy đủ điều khoản, quyền và nghĩa vụ của chủ thể dữ liệu theo quy định về bảo vệ dữ liệu cá nhân.",
      "Tải tài liệu bằng điện thoại qua mã QR nay hỗ trợ thêm tệp PDF, không chỉ ảnh.",
      "Khắc phục một số lỗi khi đính kèm hồ sơ ở nhóm thủ tục chứng thực.",
      "Khắc phục một số lỗi nhận diện và điền ở nhóm thủ tục đất đai.",
    ],
  },
  {
    version: "1.9",
    date: "4/8/2026",
    items: [
      "Thêm tính năng tải ảnh giấy tờ bằng điện thoại qua mã QR: quét mã, chụp hoặc chọn ảnh trên điện thoại, ảnh tự về extension.",
    ],
  },
  {
    version: "1.8",
    date: "3/8/2026",
    items: [
      "Đăng ký hộ kinh doanh: hỗ trợ thêm thủ tục Thay đổi nội dung đăng ký và Chấm dứt hoạt động hộ kinh doanh.",
      "Hỗ trợ cổng dịch vụ công Bộ Nông nghiệp và Môi trường: điền và đính kèm hồ sơ.",
      "Hỗ trợ đính kèm hồ sơ cho thủ tục cấp Giấy chứng nhận an toàn thực phẩm.",
      "Đọc chính xác hơn số điện thoại và email trên giấy tờ.",
    ],
  },
  {
    version: "1.7",
    date: "30/7/2026",
    items: [
      "Thêm lịch sử cập nhật & nội dung thay đổi theo từng phiên bản.",
      "Đăng ký hộ kinh doanh: bổ sung mô tả ngành nghề chi tiết nếu có",
      "Đăng ký hộ kinh doanh: điền các thông tin đầy đủ hơn như: số lao động, phương pháp tính thuế",
      "Cải thiện việc điền các thông tin về tỉnh và phường/xã",
      "Cải thiện tốc độ quét và xử lý hồ sơ.",
    ],
  },
  {
    version: "1.6",
    date: "26/7/2026",
    items: [
      "Bổ sung nhận diện và điền nhanh thông tin hồ sơ.",
      "Cải thiện độ chính xác khi đọc giấy tờ viết tay.",
      "Tối ưu tốc độ quét và nhập dữ liệu lên biểu mẫu.",
    ],
  }
];
