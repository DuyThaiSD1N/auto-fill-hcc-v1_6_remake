"""Prompt của agent CHỌN THỦ TỤC (tách khỏi bộ phân loại ý định chung).

Danh sách thủ tục chỉ nằm ở đây: bộ phân loại ý định (intents.py) không còn mang danh sách nên
prompt của các bước giữa luồng gọn, còn agent này chỉ lo một việc — chọn đúng thủ tục.
"""

# Gợi ý cách người dân hay gọi từng thủ tục — CHỈ dùng làm ngữ cảnh cho LLM (không phải bộ
# khớp keyword). Giúp LLM chọn đúng thủ tục cho các cách nói dân dã ("lấy vợ nước ngoài"...).
PROCEDURE_HINTS: dict[str, list[str]] = {
    # Hai bản khai sinh chỉ khác phần KÈM THEO (thường trú + BHYT cho trẻ dưới 6 tuổi). Cụm "đăng ký
    # khai sinh"/"làm khai sinh cho con" trơn KHÔNG thuộc bên nào — để agent hỏi lại giữa hai bản;
    # nhét vào một bên là bên kia không bao giờ được chọn khi công dân nói ngắn.
    "khai-sinh-dang-ky": ["khai sinh liên thông", "làm khai sinh kèm đăng ký thường trú và thẻ bảo hiểm y tế",
                          "khai sinh và nhập hộ khẩu cho trẻ sơ sinh", "liên thông đăng ký khai sinh",
                          "làm khai sinh, hộ khẩu, thẻ bảo hiểm cho con một lần"],
    "khai-sinh-dang-ky-thuong": ["chỉ làm giấy khai sinh, không làm thường trú hay thẻ bảo hiểm",
                                 "đăng ký khai sinh quá hạn",
                                 "khai sinh cho người đã lớn chưa từng đăng ký khai sinh",
                                 "khai sinh cho trẻ từ 6 tuổi trở lên"],
    # Cha hoặc mẹ là người nước ngoài / con sinh ở nước ngoài. Cha mẹ CHƯA kết hôn mà cha nước ngoài nhận con
    # cùng lúc khai sinh → "khai-sinh-ket-hop-nhan-cha-me-con"; cả cha mẹ người Việt sinh con trong nước → khai sinh thường.
    "khai-sinh-nuoc-ngoai": ["khai sinh có yếu tố nước ngoài", "làm giấy khai sinh cho con có bố là người nước ngoài",
                             "khai sinh cho con có mẹ là người nước ngoài", "con lai cần làm giấy khai sinh",
                             "khai sinh cho con sinh ở nước ngoài về Việt Nam",
                             "làm khai sinh và chọn quốc tịch nước ngoài cho con"],
    # 1.009374: cơ quan, tổ chức xin giấy phép xuất bản BẢN TIN (tập san, thông tin nội bộ / chuyên ngành định kỳ). KHÁC
    # xuất bản tài liệu không kinh doanh (tờ gấp, sách in một lần).
    "cap-giay-phep-ban-tin": ["xin giấy phép xuất bản bản tin", "cấp phép bản tin", "làm bản tin của cơ quan",
                              "giấy phép ra bản tin nội bộ", "xin phép xuất bản tập san định kỳ"],
    # 1.004594: doanh nghiệp xin xếp hạng 1–3 SAO cho khách sạn / biệt thự / căn hộ du lịch. KHÁC thông báo lưu trú
    # (công an, khách đến ở) và công nhận điểm du lịch.
    "cong-nhan-hang-co-so-luu-tru-du-lich": ["xin công nhận khách sạn 3 sao", "xếp hạng sao cho khách sạn",
                                            "công nhận hạng cơ sở lưu trú du lịch", "đề nghị xếp hạng khách sạn 2 sao",
                                            "thẩm định hạng sao biệt thự du lịch"],
    # 1.004528: tổ chức / cá nhân quản lý một ĐIỂM du lịch (khu sinh thái, làng nghề…) xin công nhận. KHÁC công nhận hạng
    # sao khách sạn (cơ sở lưu trú) và thẻ hướng dẫn viên.
    "cong-nhan-diem-du-lich": ["xin công nhận điểm du lịch", "công nhận khu sinh thái là điểm du lịch",
                               "đề nghị công nhận điểm du lịch cộng đồng", "hồ sơ công nhận điểm du lịch"],
    # 2.001098: doanh nghiệp xin giấy phép LẦN ĐẦU cho trang tin điện tử tổng hợp (báo điện tử tổng hợp tin). KHÁC sửa
    # đổi, bổ sung giấy phép đã có và giấy phép xuất bản bản tin.
    "cap-giay-phep-thiet-lap-trang-thong-tin-dien-tu-tong-hop": ["xin giấy phép trang thông tin điện tử tổng hợp",
                                                                 "cấp phép website tin tức tổng hợp",
                                                                 "xin phép mở trang tin tổng hợp",
                                                                 "giấy phép trang TTĐT tổng hợp"],
    # 1.005452: doanh nghiệp ĐÃ CÓ giấy phép trang tin tổng hợp xin sửa đổi / bổ sung (đổi trụ sở, thêm ứng dụng, đổi tên
    # miền…). KHÁC xin cấp giấy phép lần đầu (2.001098).
    "sua-doi-bo-sung-giay-phep-thiet-lap-trang-thong-tin-dien-tu-tong-hop": [
        "sửa đổi giấy phép trang thông tin điện tử tổng hợp", "bổ sung giấy phép trang tin tổng hợp",
        "đổi địa chỉ trên giấy phép trang tin điện tử", "bổ sung ứng dụng vào giấy phép trang tin tổng hợp"],
    # 1.009386: cơ quan ĐÃ CÓ giấy phép xuất bản bản tin xin đổi nội dung ghi trong giấy phép (tên bản tin, người chịu trách
    # nhiệm xuất bản, kỳ hạn, khuôn khổ…). KHÁC xin cấp giấy phép bản tin lần đầu (1.009374).
    "chap-thuan-thay-doi-noi-dung-giay-phep-xuat-ban-ban-tin": [
        "thay đổi nội dung giấy phép xuất bản bản tin", "đổi tên bản tin", "đổi người chịu trách nhiệm xuất bản bản tin",
        "sửa giấy phép bản tin đã cấp"],
    "dang-cai-to-chuc-giai-thi-dau-vo-dich-tung-mon-the-thao-cap-tinh": [
        "đăng cai giải thể thao", "xin tổ chức giải bóng đá của tỉnh", "đăng cai giải vô địch tỉnh",
        "liên đoàn xin tổ chức giải thi đấu"],
    # 1.002396: DOANH NGHIỆP xin giấy chứng nhận đủ điều kiện để KINH DOANH hoạt động thể thao (câu lạc bộ chuyên nghiệp,
    # phòng tập, bể bơi…). KHÁC xin đăng cai một giải thi đấu (1.001782).
    "cap-giay-chung-nhan-du-dieu-kien-kinh-doanh-hoat-dong-the-thao": [
        "giấy chứng nhận đủ điều kiện kinh doanh thể thao", "xin phép kinh doanh hoạt động thể thao",
        "mở câu lạc bộ thể thao chuyên nghiệp", "doanh nghiệp kinh doanh phòng tập, bể bơi"],
    "ket-hon": ["đăng ký kết hôn trong nước", "làm giấy đăng ký kết hôn", "lấy giấy kết hôn", "cưới"],
    "khai-tu": ["làm giấy khai tử", "làm giấy chứng tử", "báo tử cho người nhà mới mất",
                "người nhà mất cần đăng ký khai tử"],
    "khai-tu-lien-thong": ["khai tử liên thông", "liên thông đăng ký khai tử",
                           "làm khai tử kèm xóa hộ khẩu cho người mất",
                           "khai tử, xóa đăng ký thường trú và nhận tiền mai táng phí một lần"],
    "ket-hon-nuoc-ngoai": ["kết hôn với người nước ngoài", "lấy chồng/vợ nước ngoài",
                           "chồng/vợ là người nước ngoài", "kết hôn với Việt kiều",
                           "kết hôn với người Việt Nam định cư ở nước ngoài"],
    # "Mất giấy kết hôn" trơn không thuộc đây: sổ gốc còn thì chỉ xin bản sao trích lục.
    "dang-ky-lai-ket-hon": ["đăng ký lại kết hôn", "đăng ký lại kết hôn do sổ hộ tịch gốc bị mất",
                            "đã kết hôn trước đây nhưng cơ quan không còn lưu sổ"],
    "dang-ky-nhan-cha-me-con": ["nhận cha/mẹ/con", "cha nhận con", "con nhận cha/mẹ",
                                "nhận con ngoài giá thú", "nhận cha cho con chưa có tên bố trong giấy khai sinh"],
    # Con CHƯA có giấy khai sinh: khai sinh và nhận cha/mẹ cùng một hồ sơ. Con đã có giấy khai sinh,
    # chỉ bổ sung cha/mẹ → "dang-ky-nhan-cha-me-con"; khai sinh có đủ cha mẹ đã kết hôn → khai sinh thường.
    "khai-sinh-ket-hop-nhan-cha-me-con": ["khai sinh kết hợp nhận cha, mẹ, con",
                                          "làm giấy khai sinh cho con và nhận cha cùng lúc",
                                          "bố mẹ chưa đăng ký kết hôn, làm khai sinh có tên bố cho con",
                                          "khai sinh cho con ngoài giá thú có cha nhận con",
                                          "khai sinh và nhận con chung một hồ sơ"],
    # NHẬN CON NUÔI (quan hệ cha mẹ – con theo pháp luật) — KHÁC giám hộ và KHÁC trợ cấp nhận chăm sóc,
    # nuôi dưỡng đối tượng bảo trợ xã hội (chỉ xin hỗ trợ kinh phí, không đổi quan hệ nhân thân).
    "dang-ky-nuoi-con-nuoi-trong-nuoc": ["đăng ký nuôi con nuôi", "xin nhận con nuôi",
                                         "nhận cháu ruột làm con nuôi", "nhận con riêng của vợ/chồng làm con nuôi",
                                         "nhận trẻ bị bỏ rơi làm con nuôi", "đơn xin nhận con nuôi trong nước"],
    "dang-ky-giam-ho": ["đăng ký giám hộ", "làm người giám hộ cho trẻ mồ côi",
                        "giám hộ cho người mất năng lực hành vi dân sự"],
    # THÔI/KẾT THÚC việc giám hộ đã đăng ký — KHÁC đăng ký giám hộ (bắt đầu làm người giám hộ).
    "dang-ky-cham-dut-giam-ho": ["chấm dứt giám hộ", "thôi làm người giám hộ",
                                 "cháu đã đủ 18 tuổi, chấm dứt việc giám hộ",
                                 "người được giám hộ đã có cha mẹ nhận lại / đã mất",
                                 "người giám hộ mất, xin chấm dứt giám hộ"],
    # Cử NGƯỜI GIÁM SÁT cho việc giám hộ đã đăng ký — KHÁC đăng ký giám hộ (cử người giám hộ) và chấm dứt giám hộ.
    "dang-ky-giam-sat-viec-giam-ho": ["đăng ký giám sát việc giám hộ", "đăng ký người giám sát việc giám hộ",
                                      "cử người giám sát việc giám hộ cho cháu",
                                      "gia đình thỏa thuận chọn người giám sát người giám hộ"],
    "trich-luc-ks": ["cấp bản sao giấy khai sinh", "bản sao trích lục hộ tịch", "xin bản sao giấy khai sinh",
                     "trích lục khai sinh", "xin bản sao giấy chứng nhận kết hôn", "trích lục khai tử"],
    "xac-nhan-tinh-trang-hon-nhan": ["xác nhận độc thân", "xác nhận tình trạng hôn nhân",
                                     "giấy độc thân để đi đăng ký kết hôn",
                                     "giấy xác nhận độc thân để vay ngân hàng, mua bán nhà đất"],
    # Xác nhận nội dung hộ tịch ĐÃ đăng ký (vd ngày sinh, cha mẹ); xin bản sao giấy tờ là trích lục.
    "xac-nhan-thong-tin-ho-tich": ["xác nhận thông tin hộ tịch", "xác nhận tình trạng hộ tịch",
                                   "xin giấy xác nhận thông tin khai sinh",
                                   "xác nhận thông tin hộ tịch của bố mẹ để làm chế độ, hưởng thừa kế"],
    "thay-doi-cai-chinh-ho-tich": ["cải chính hộ tịch", "thay đổi thông tin hộ tịch",
                                   "sửa thông tin trên giấy khai sinh", "cải chính giấy khai sinh",
                                   "đổi tên trong giấy khai sinh", "đổi họ cho con",
                                   "sửa ngày sinh trong giấy khai sinh", "họ tên bị viết sai trong giấy khai sinh",
                                   "xác định lại dân tộc",
                                   "bổ sung thông tin hộ tịch"],
    "dang-ky-kinh-doanh": ["đăng ký thành lập hộ kinh doanh", "mở hộ kinh doanh",
                            "thành lập hộ kinh doanh", "đăng ký kinh doanh hộ gia đình",
                            "làm giấy phép kinh doanh cho cửa hàng, quán"],
    # Bản Cổng Dịch vụ công quốc gia của cùng thủ tục 1.001612 (khác "dang-ky-kinh-doanh" là cổng hộ kinh doanh riêng):
    # dân nói rõ nộp trên Cổng Dịch vụ công quốc gia / dichvucong.gov.vn thì chọn bản này.
    "dang-ky-thanh-lap-ho-kinh-doanh": ["đăng ký thành lập hộ kinh doanh trên cổng dịch vụ công quốc gia",
                                        "mở hộ kinh doanh trên dịch vụ công quốc gia",
                                        "đăng ký hộ kinh doanh qua dichvucong.gov.vn"],
    # Thành lập DOANH NGHIỆP (công ty) trên Cổng đăng ký doanh nghiệp qua mạng — KHÁC hộ kinh doanh (cửa hàng, quán do cá
    # nhân / hộ gia đình đứng tên, không phải công ty). Ba loại hình phân biệt theo số chủ: MỘT chủ sở hữu (một người /
    # một tổ chức) → TNHH một thành viên; từ HAI đến 50 thành viên góp vốn → TNHH hai thành viên; có CỔ ĐÔNG / cổ phần
    # (từ 3 cổ đông) → công ty cổ phần. Chỉ nói "thành lập công ty" chưa rõ loại thì hỏi lại, không đoán.
    "thanh-lap-cong-ty-tnhh-mot-thanh-vien": ["thành lập công ty TNHH một thành viên", "mở công ty một chủ sở hữu",
                                              "đăng ký doanh nghiệp một mình làm chủ",
                                              "thành lập công ty trách nhiệm hữu hạn 1 thành viên"],
    "thanh-lap-cong-ty-tnhh-hai-thanh-vien": ["thành lập công ty TNHH hai thành viên trở lên",
                                              "mở công ty với mấy người góp vốn",
                                              "thành lập công ty trách nhiệm hữu hạn 2 thành viên",
                                              "góp vốn chung mở công ty TNHH"],
    "thanh-lap-cong-ty-co-phan": ["thành lập công ty cổ phần", "mở công ty cổ phần", "đăng ký công ty có cổ đông",
                                  "thành lập doanh nghiệp cổ phần"],
    # Dân hay gọi "công chứng" thay cho "chứng thực" + gọi kèm tên giấy tờ cụ thể.
    "chung-thuc-ban-sao": ["công chứng căn cước công dân", "công chứng giấy tờ",
                           "chứng thực bản sao căn cước công dân từ bản chính",
                           "photo công chứng", "sao y bản chính",
                           "công chứng sổ đỏ / bằng cấp / giấy khai sinh"],
    # Giấy tờ do CHÍNH công dân viết/ký (sơ yếu lý lịch, giấy ủy quyền, đơn) → chứng thực chữ ký,
    # dù dân hay nói "công chứng sơ yếu lý lịch". Hợp đồng ủy quyền thì là giao dịch.
    "chung-thuc-chu-ky": ["công chứng chữ ký", "xác nhận chữ ký", "chứng thực điểm chỉ",
                          "chứng thực sơ yếu lý lịch", "công chứng sơ yếu lý lịch đi xin việc",
                          "chứng thực giấy ủy quyền", "xác nhận chữ ký trên giấy ủy quyền",
                          "chứng thực chữ ký trên đơn, tờ khai, bản cam kết"],
    # Chữ ký NGƯỜI DỊCH (bản dịch giấy tờ) — KHÁC chứng thực chữ ký thường của chính công dân.
    "chung-thuc-chu-ky-nguoi-dich-ctv": ["chứng thực chữ ký người dịch", "chứng thực bản dịch",
                                         "công chứng bản dịch", "dịch thuật công chứng",
                                         "chứng thực giấy tờ đã dịch", "cộng tác viên dịch thuật"],
    # Người dịch KHÔNG phải cộng tác viên (tự dịch / dịch tự do). Dân nói "chứng thực bản dịch" trơn
    # thì vẫn là bản CTV ở trên; chỉ chọn bản này khi nghe rõ người dịch không phải CTV.
    "chung-thuc-chu-ky-nguoi-dich-khong-ctv": ["người dịch không phải cộng tác viên",
                                               "tự dịch rồi chứng thực chữ ký",
                                               "chứng thực chữ ký người dịch tự do",
                                               "chứng thực bản dịch do mình tự dịch"],
    "chung-thuc-giao-dich-tai-san": ["chứng thực hợp đồng", "chứng thực giao dịch",
                                     "công chứng hợp đồng mua bán", "công chứng hợp đồng tặng cho",
                                     "công chứng hợp đồng thế chấp", "chứng thực hợp đồng mua bán nhà đất",
                                     "chứng thực giao dịch mua bán xe / nhà / đất",
                                     "chứng thực hợp đồng ủy quyền", "chứng thực hợp đồng thuê nhà"],
    # SỬA / BỔ SUNG / HỦY một hợp đồng, giao dịch ĐÃ chứng thực trước đó — KHÁC giao dịch tài sản
    # (chứng thực một hợp đồng MỚI). Cụm "chứng thực hợp đồng" trơn không thuộc thủ tục này.
    "chung-thuc-sua-doi-bo-sung-huy-bo-giao-dich": [
        "chứng thực sửa đổi hợp đồng", "chứng thực hủy bỏ hợp đồng", "hủy hợp đồng đã chứng thực",
        "bổ sung phụ lục hợp đồng đã chứng thực", "sửa đổi, bổ sung, hủy bỏ giao dịch",
        "chứng thực việc hủy giao dịch mua bán",
    ],
    # XIN BẢN SAO của hợp đồng/giao dịch ĐÃ chứng thực trước đây (bản chính lưu ở UBND) — KHÁC chứng thực bản sao
    # (đem bản chính giấy tờ của mình tới để sao) và KHÁC giao dịch tài sản (chứng thực một hợp đồng MỚI).
    "cap-ban-sao-chung-thuc-tu-ban-chinh-hop-dong-giao-dich": [
        "xin bản sao hợp đồng đã chứng thực", "làm lại bản sao hợp đồng mua bán đất đã chứng thực",
        "mất hợp đồng đã chứng thực ở xã muốn xin bản sao", "cấp bản sao hợp đồng, giao dịch đã chứng thực",
        "lấy bản sao hợp đồng tặng cho đã chứng thực ở ủy ban",
    ],
    # Chia DI SẢN THỪA KẾ của người đã mất — KHÁC giao dịch tài sản ngay trên (mua bán, tặng cho,
    # thế chấp giữa người còn sống). Cụm "hợp đồng"/"nhà đất" trơn không thuộc thủ tục này.
    "chung-thuc-phan-chia-di-san": ["chứng thực văn bản phân chia di sản",
                                    "chứng thực thỏa thuận phân chia di sản", "chia di sản thừa kế",
                                    "chia thừa kế nhà đất", "làm giấy chia thừa kế",
                                    "phân chia tài sản thừa kế của bố mẹ đã mất"],
    # TỪ CHỐI phần di sản mình được hưởng — KHÁC phân chia di sản ngay trên (các bên thỏa thuận chia).
    "chung-thuc-tu-choi-nhan-di-san": ["chứng thực văn bản từ chối nhận di sản",
                                       "từ chối nhận thừa kế", "không nhận phần thừa kế",
                                       "nhường phần thừa kế cho anh chị em",
                                       "làm giấy từ chối di sản của bố mẹ"],
    # Người CÒN SỐNG lập di chúc để lại tài sản — KHÁC phân chia / từ chối di sản ngay trên (việc
    # của người thừa kế sau khi người để lại di sản đã mất).
    "chung-thuc-di-chuc": ["chứng thực di chúc", "làm di chúc", "lập di chúc để lại nhà đất",
                           "viết di chúc cho con cháu", "chứng thực giấy di chúc"],
    # Bản sao giấy tờ KHÔNG phải hộ tịch (hộ tịch là trích lục) và không phải văn bằng (Bộ GD&ĐT),
    # do cơ quan đang giữ sổ gốc cấp.
    "cap-ban-sao-so-goc": ["cấp bản sao từ sổ gốc", "xin bản sao từ sổ gốc",
                           "mất bản chính, xin bản sao từ sổ gốc ở cơ quan đã cấp",
                           "xin lại bản sao giấy tờ cơ quan còn lưu sổ gốc"],
    # Việc của thôn/tổ dân phố (trưởng ban công tác Mặt trận) sau khi bầu tổ trưởng tổ hòa giải —
    # KHÁC hòa giải tranh chấp đất đai (người dân xin hòa giải một vụ tranh chấp).
    "bau-to-truong-to-hoa-giai": ["bầu tổ trưởng tổ hòa giải", "công nhận tổ trưởng tổ hòa giải",
                                  "đề nghị công nhận tổ trưởng hòa giải ở thôn",
                                  "nộp biên bản bầu tổ trưởng tổ hòa giải"],
    # Người dân có TRANH CHẤP ĐẤT với người khác (lấn ranh, chồng lấn, ai có quyền sử dụng) xin UBND xã/phường hòa
    # giải — KHÁC bầu tổ trưởng tổ hòa giải ngay trên (việc của thôn) và trợ giúp pháp lý (xin luật sư).
    "hoa-giai-tranh-chap-dat-dai": ["hòa giải tranh chấp đất đai", "tranh chấp đất với hàng xóm",
                                    "nhà bên cạnh lấn ranh giới đất", "chồng lấn ranh giới thửa đất",
                                    "xin xã hòa giải tranh chấp đất", "làm đơn tranh chấp đất đai"],
    # Người dân xin luật sư/trợ giúp viên MIỄN PHÍ (hộ nghèo, khuyết tật, người bị buộc tội…) —
    # KHÁC hòa giải tranh chấp và chứng thực.
    "yeu-cau-tro-giup-phap-ly": ["trợ giúp pháp lý", "yêu cầu trợ giúp pháp lý",
                                 "xin luật sư miễn phí", "nhờ luật sư bào chữa miễn phí",
                                 "hộ nghèo cần tư vấn pháp luật miễn phí",
                                 "xin trợ giúp viên pháp lý"],
    # Người TỪNG là thẩm phán/kiểm sát viên/điều tra viên… xin CHỨNG CHỈ hành nghề luật sư — KHÁC
    # trợ giúp pháp lý (người dân xin luật sư giúp mình).
    "cap-chung-chi-hanh-nghe-luat-su-mien-dao-tao-tap-su": [
        "cấp chứng chỉ hành nghề luật sư", "xin chứng chỉ luật sư",
        "miễn đào tạo nghề luật sư, miễn tập sự",
        "nguyên thẩm phán, kiểm sát viên xin hành nghề luật sư",
        "nghỉ hưu muốn làm luật sư"],
    # Người ĐANG/VỪA tập sự hành nghề CÔNG CHỨNG (đã có quyết định hoàn thành tập sự) đăng ký dự kỳ kiểm tra — KHÁC
    # chứng chỉ luật sư ngay trên và các thủ tục chứng thực (người dân xin chứng thực giấy tờ).
    "dang-ky-tham-du-kiem-tra-ket-qua-tap-su-hanh-nghe-cong-chung": [
        "đăng ký kiểm tra kết quả tập sự hành nghề công chứng", "đăng ký thi tập sự công chứng",
        "hoàn thành tập sự công chứng muốn dự kiểm tra", "nộp hồ sơ dự kiểm tra tập sự công chứng",
        "đăng ký dự kỳ kiểm tra công chứng viên tập sự"],
    # TỔ CHỨC (hội luật gia, tổ chức xã hội - nghề nghiệp) vừa lập Trung tâm tư vấn pháp luật, đăng ký cho Trung tâm
    # được hoạt động — KHÁC trợ giúp pháp lý (người dân xin tư vấn/luật sư giúp mình) và chứng chỉ luật sư (cá nhân).
    "dang-ky-hoat-dong-trung-tam-tu-van-phap-luat": [
        "đăng ký hoạt động trung tâm tư vấn pháp luật", "trung tâm tư vấn pháp luật mới thành lập",
        "xin giấy đăng ký hoạt động cho trung tâm tư vấn pháp luật",
        "hội luật gia lập trung tâm tư vấn pháp luật muốn đăng ký"],
    # LUẬT SƯ ĐÃ CÓ THẺ, làm theo hợp đồng lao động cho một công ty / cơ quan (không qua văn phòng, công ty luật), đăng
    # ký hành nghề với tư cách cá nhân tại Sở Tư pháp — KHÁC xin chứng chỉ hành nghề luật sư (chưa có chứng chỉ) và
    # trợ giúp pháp lý (người dân xin luật sư giúp mình).
    "dang-ky-hanh-nghe-luat-su-voi-tu-cach-ca-nhan": [
        "đăng ký hành nghề luật sư với tư cách cá nhân", "luật sư đăng ký hành nghề cá nhân",
        "luật sư làm pháp chế theo hợp đồng lao động cho công ty muốn đăng ký hành nghề",
        "có thẻ luật sư rồi đăng ký hành nghề tại Sở Tư pháp"],
    # NGƯỜI NƯỚC NGOÀI / người không quốc tịch đang thường trú ở Việt Nam xin TRỞ THÀNH công dân Việt Nam (nộp Sở Tư pháp)
    # — KHÁC khai sinh có yếu tố nước ngoài (cha mẹ thỏa thuận chọn quốc tịch cho con mới sinh) và kết hôn có yếu tố
    # nước ngoài (lấy vợ/chồng người nước ngoài, không đổi quốc tịch).
    "nhap-quoc-tich-viet-nam-o-trong-nuoc": [
        "nhập quốc tịch Việt Nam", "xin nhập quốc tịch Việt Nam", "người nước ngoài muốn làm công dân Việt Nam",
        "vợ người nước ngoài sống ở Việt Nam lâu năm muốn có quốc tịch Việt Nam",
        "có thẻ thường trú muốn xin quốc tịch Việt Nam", "người không quốc tịch xin nhập quốc tịch"],
    # Hướng dẫn viên ĐÃ CÓ THẺ (nội địa/quốc tế) đăng ký học lớp cập nhật kiến thức do Sở VHTTDL mở theo thông báo —
    # KHÁC cấp thẻ hướng dẫn viên lần đầu (chưa có thẻ) và cấp đổi/cấp lại thẻ (thẻ hết hạn, mất, hỏng).
    "cap-giay-chung-nhan-khoa-cap-nhat-kien-thuc-huong-dan-vien-du-lich": [
        "đăng ký khóa cập nhật kiến thức hướng dẫn viên du lịch", "học lớp cập nhật kiến thức hướng dẫn viên",
        "hướng dẫn viên đăng ký lớp bồi dưỡng cập nhật kiến thức",
        "xin giấy chứng nhận khóa cập nhật kiến thức du lịch",
        "đăng ký tham dự khóa cập nhật kiến thức theo thông báo của Sở"],
    # Chưa có thẻ, xin thẻ hướng dẫn viên QUỐC TẾ lần đầu (dẫn khách nước ngoài, cần chứng chỉ ngoại ngữ) — KHÁC thẻ nội
    # địa, thẻ tại điểm và cấp đổi/cấp lại thẻ đã có.
    "cap-the-huong-dan-vien-du-lich-quoc-te": [
        "cấp thẻ hướng dẫn viên du lịch quốc tế", "xin thẻ hướng dẫn viên quốc tế",
        "làm hướng dẫn viên dẫn khách nước ngoài cần thẻ", "có IELTS muốn làm hướng dẫn viên quốc tế",
        "thẻ HDV quốc tế lần đầu"],
    # Thẻ hướng dẫn viên TẠI ĐIỂM (chỉ dẫn khách trong một khu, điểm du lịch) — KHÁC thẻ nội địa / quốc tế. Cụm "tại
    # điểm" hoặc tên khu, điểm du lịch là dấu hiệu riêng.
    "cap-the-huong-dan-vien-du-lich-tai-diem-da-nang": [
        "cấp thẻ hướng dẫn viên du lịch tại điểm", "xin thẻ hướng dẫn viên tại điểm du lịch",
        "làm thuyết minh viên ở khu du lịch cần thẻ", "hướng dẫn khách trong khu di tích cần thẻ gì"],
    # Đã có thẻ hướng dẫn viên NỘI ĐỊA/QUỐC TẾ, thẻ sắp HẾT HẠN → cấp ĐỔI. KHÁC cấp lại (mất, hỏng, sai thông tin) và
    # khác cấp thẻ lần đầu.
    "cap-doi-the-huong-dan-vien-du-lich-da-nang": [
        "cấp đổi thẻ hướng dẫn viên du lịch", "thẻ hướng dẫn viên sắp hết hạn",
        "đổi thẻ hướng dẫn viên du lịch quốc tế", "gia hạn thẻ hướng dẫn viên du lịch"],
    # Thẻ hướng dẫn viên bị MẤT, HỎNG hoặc cần THAY ĐỔI thông tin → cấp LẠI. KHÁC cấp đổi (thẻ hết hạn).
    "cap-lai-the-huong-dan-vien-du-lich-da-nang": [
        "cấp lại thẻ hướng dẫn viên du lịch", "mất thẻ hướng dẫn viên du lịch",
        "thẻ hướng dẫn viên bị hỏng", "đổi thông tin trên thẻ hướng dẫn viên"],
    "cap-giay-phep-khai-thac-thuy-san": ["giấy phép khai thác thủy sản", "giấy phép đánh bắt cá",
                                         "cấp lại giấy phép khai thác", "giấy phép tàu cá",
                                         "giấy phép đánh bắt hải sản"],
    # ĐĂNG KÝ tàu (giấy chứng nhận đăng ký, sang tên chủ tàu) — KHÁC giấy phép khai thác ngay trên.
    "cap-gcn-dang-ky-tau-ca": ["đăng ký tàu cá", "giấy chứng nhận đăng ký tàu cá",
                               "đăng ký tàu cá mới đóng", "mua tàu cá đăng ký sang tên",
                               "đăng ký tàu phục vụ nuôi trồng thủy sản", "đăng ký thuyền đánh cá"],
    # Xin phép TRƯỚC khi đóng mới / cải hoán / thuê / mua tàu cá — KHÁC đăng ký tàu ngay trên (đăng ký sau khi
    # đã có tàu) và khác giấy phép khai thác.
    "cap-van-ban-chap-thuan-tau-ca": ["xin phép đóng mới tàu cá", "chấp thuận đóng tàu cá",
                                      "cải hoán tàu cá cần xin phép", "xin chấp thuận mua tàu cá",
                                      "thuê tàu cá cần văn bản chấp thuận"],
    # Bác sĩ thú y đã có chứng chỉ, nay mất / hỏng / sai thông tin → cấp LẠI. KHÁC gia hạn chứng chỉ (hết hạn).
    "cap-lai-chung-chi-hanh-nghe-thu-y": ["cấp lại chứng chỉ hành nghề thú y", "mất chứng chỉ hành nghề thú y",
                                          "chứng chỉ thú y bị hỏng xin cấp lại", "bác sĩ thú y xin cấp lại chứng chỉ"],
    # Chủ hộ chăn nuôi có vật nuôi bị TIÊU HỦY do dịch bệnh xin tiền hỗ trợ. Cụm "dịch bệnh" + vật nuôi là dấu hiệu riêng.
    "ho-tro-co-so-san-xuat-thiet-hai-dich-benh-dong-vat": [
        "hỗ trợ thiệt hại dịch tả lợn châu Phi", "lợn bị tiêu hủy do dịch xin hỗ trợ",
        "gà vịt chết vì cúm gia cầm xin tiền hỗ trợ", "hỗ trợ chăn nuôi bị thiệt hại do dịch bệnh",
        "xin hỗ trợ khi vật nuôi bị tiêu hủy",
    ],
    "cap-giay-phep-xay-dung-moi-nha-o-rieng-le": ["cấp phép xây dựng", "xin giấy phép xây dựng",
                                                  "xin phép xây nhà", "giấy phép xây nhà ở riêng lẻ",
                                                  "xin phép xây dựng công trình cấp 3 cấp 4",
                                                  "xin giấy phép xây mới"],
    "dieu-chinh-huu-tri-xa-hoi": ["trợ cấp hưu trí xã hội", "hưởng trợ cấp hưu trí",
                                  "xin trợ cấp hưu trí cho người già", "điều chỉnh trợ cấp hưu trí",
                                  "thôi hưởng trợ cấp hưu trí", "chế độ hưu trí xã hội",
                                  "trợ cấp cho người cao tuổi không có lương hưu"],
    # Nhãn dùng chung cụm "trợ cấp hưu trí xã hội" với thủ tục hưu trí → hint chỉ nhận cụm có
    # "mai táng"/"chôn cất", không bao giờ để lọt cụm trợ cấp trơn.
    "ho-tro-mai-tang-huu-tri-xa-hoi": ["hỗ trợ mai táng cho người hưởng trợ cấp hưu trí",
                                       "mai táng cho người hưởng hưu trí xã hội",
                                       "chi phí mai táng người cao tuổi hưởng trợ cấp hưu trí"],
    # Người có công (Bộ Nội vụ) chuyển chỗ ở → chuyển hồ sơ hưởng ưu đãi theo. KHÔNG nhận "chuyển hộ
    # khẩu"/"đổi nơi thường trú" trơn: đó là thủ tục cư trú của công an, không phải thủ tục này.
    "di-chuyen-ho-so-nguoi-huong-tro-cap": ["di chuyển hồ sơ người có công",
                                            "chuyển hồ sơ hưởng trợ cấp ưu đãi",
                                            "chuyển hồ sơ liệt sĩ về nơi ở mới",
                                            "người có công chuyển nơi thường trú",
                                            "di chuyển hồ sơ trợ cấp ưu đãi"],
    # Giấy chứng nhận ATTP cho quán ăn / cơ sở sản xuất thực phẩm (Bộ Y tế). Người dân thường gọi
    # theo việc mở quán chứ không theo tên giấy.
    "cap-giay-chung-nhan-co-so-du-dieu-kien-an-toan-thuc-pham": [
        "giấy chứng nhận an toàn thực phẩm", "giấy chứng nhận vệ sinh an toàn thực phẩm",
        "xin giấy an toàn thực phẩm cho quán ăn", "mở nhà hàng cần giấy an toàn thực phẩm",
        "giấy phép vệ sinh thực phẩm cho bếp ăn", "cơ sở đủ điều kiện an toàn thực phẩm",
    ],
    # CÙNG tên giấy ATTP nhưng cho cơ sở sản xuất, kinh doanh NÔNG, LÂM, THỦY SẢN (Bộ NN&MT, cấp xã):
    # rau, thịt, cá, giết mổ, sơ chế, chế biến nông thủy sản. Quán ăn / nhà hàng / bếp ăn vẫn là Bộ Y tế
    # ở trên — chỉ nhận cụm có dấu hiệu nông, lâm, thủy sản.
    "cap-gcn-attp-nong-lam-thuy-san": [
        "giấy chứng nhận an toàn thực phẩm nông lâm thủy sản", "an toàn thực phẩm cho cơ sở sản xuất nông sản",
        "xin giấy an toàn thực phẩm cho cơ sở chế biến thủy sản", "cơ sở giết mổ gia súc gia cầm xin giấy ATTP",
        "kinh doanh rau, thịt, cá cần giấy an toàn thực phẩm", "sơ chế nông sản xin giấy an toàn thực phẩm",
    ],
    # Nhà thuốc / quầy thuốc đã có GCN đủ điều kiện kinh doanh dược, nay đổi tên, địa chỉ, người phụ
    # trách hoặc GCN bị ghi sai. Xin cấp GCN dược LẦN ĐẦU không thuộc thủ tục này.
    "cap-lai-dieu-chinh-gcn-du-dieu-kien-kinh-doanh-duoc-so-y-te": [
        "điều chỉnh giấy chứng nhận đủ điều kiện kinh doanh dược", "cấp lại giấy chứng nhận kinh doanh dược",
        "nhà thuốc đổi tên, đổi địa chỉ", "quầy thuốc thay đổi người phụ trách chuyên môn",
        "giấy chứng nhận kinh doanh dược bị ghi sai", "điều chỉnh giấy phép nhà thuốc",
    ],
    # Cơ sở xin GCN đủ điều kiện kinh doanh dược LẦN ĐẦU (mở nhà thuốc, quầy thuốc, công ty bán buôn thuốc). Đã có GCN, nay
    # đổi tên / địa chỉ / người phụ trách → "cap-lai-dieu-chinh-…"; dược sĩ xin chứng chỉ → "cap-chung-chi-hanh-nghe-duoc".
    "cap-gcn-du-dieu-kien-kinh-doanh-duoc-so-y-te": [
        "xin giấy chứng nhận đủ điều kiện kinh doanh dược", "mở nhà thuốc cần giấy phép kinh doanh dược",
        "mở quầy thuốc xin giấy chứng nhận", "công ty bán buôn thuốc xin giấy đủ điều kiện kinh doanh dược",
        "cấp giấy đủ điều kiện kinh doanh thuốc lần đầu", "xin giấy phép kinh doanh dược cho cơ sở mới",
    ],
    # Sở Y tế ĐÁNH GIÁ đáp ứng thực hành tốt phân phối thuốc (GDP) / bán lẻ (GPP): trung tâm kiểm soát bệnh tật xin
    # chứng nhận GDP, công ty dược đánh giá định kỳ 3 năm, báo cáo thay đổi kho / xe. KHÁC xin GCN đủ điều kiện kinh
    # doanh dược lần đầu ("cap-gcn-…") và cấp lại / điều chỉnh GCN đó ("cap-lai-dieu-chinh-…").
    "tham-dinh-danh-gia-thuc-hanh-tot-co-so-phan-phoi-thuoc": [
        "đánh giá định kỳ thực hành tốt phân phối thuốc", "xin giấy chứng nhận GDP",
        "báo cáo thay đổi kho thuốc với Sở Y tế", "kiểm soát thay đổi GDP mở rộng kho, thêm xe chở thuốc",
        "trung tâm kiểm soát bệnh tật xin đánh giá GDP", "đánh giá lại GPP nhà thuốc sau 3 năm",
    ],
    # Cơ sở khám bệnh, chữa bệnh (phòng khám, nha khoa…) báo Sở Y tế danh sách người hành nghề. KHÁC
    # xin giấy phép / chứng chỉ hành nghề cho MỘT cá nhân và khác hành nghề luật sư, công chứng.
    "dang-ky-hanh-nghe": [
        "đăng ký người hành nghề khám bệnh, chữa bệnh", "nộp danh sách người hành nghề cho Sở Y tế",
        "phòng khám đăng ký danh sách bác sĩ", "nha khoa đăng ký người hành nghề",
        "bổ sung bác sĩ vào danh sách hành nghề của phòng khám",
    ],
    # MỘT người hành nghề (bác sĩ, y sĩ, điều dưỡng…) đã có giấy phép hành nghề, nay đổi / bổ sung
    # phạm vi hành nghề. KHÁC xin giấy phép hành nghề LẦN ĐẦU và khác cơ sở đăng ký danh sách người
    # hành nghề ("dang-ky-hanh-nghe").
    "dieu-chinh-giay-phep-hanh-nghe-chuyen-tiep": [
        "điều chỉnh giấy phép hành nghề khám bệnh, chữa bệnh", "bổ sung phạm vi hành nghề",
        "bác sĩ thay đổi phạm vi hành nghề", "điều chỉnh chứng chỉ hành nghề y",
        "điều dưỡng điều chỉnh giấy phép hành nghề", "thêm chuyên khoa vào giấy phép hành nghề",
    ],
    # MỘT người hành nghề xin giấy phép hành nghề LẦN ĐẦU (chưa có GPHN). KHÁC điều chỉnh phạm vi
    # giấy phép đã có ("dieu-chinh-…") và khác cơ sở đăng ký danh sách người hành nghề.
    "cap-moi-giay-phep-hanh-nghe-chuyen-tiep": [
        "xin cấp giấy phép hành nghề lần đầu", "cấp mới giấy phép hành nghề khám bệnh, chữa bệnh",
        "bác sĩ mới ra trường xin giấy phép hành nghề", "điều dưỡng mới ra trường xin giấy phép hành nghề",
        "xin chứng chỉ hành nghề y lần đầu", "hộ sinh, kỹ thuật y xin giấy phép hành nghề",
    ],
    # CƠ SỞ (phòng khám, nha khoa…) xin giấy phép HOẠT ĐỘNG lần đầu. KHÁC giấy phép HÀNH NGHỀ của một
    # người (hai entry ngay trên) và khác cơ sở báo danh sách người hành nghề ("dang-ky-hanh-nghe").
    "cap-moi-giay-phep-hoat-dong-kham-benh-chua-benh": [
        "xin giấy phép hoạt động phòng khám", "mở phòng khám tư xin giấy phép",
        "cấp mới giấy phép hoạt động khám bệnh, chữa bệnh", "mở nha khoa cần giấy phép hoạt động",
        "giấy phép hoạt động cơ sở khám chữa bệnh", "xin phép mở phòng khám đa khoa",
    ],
    # MỘT người hành nghề có giấy phép cấp TRƯỚC 01/01/2024, nay mất / hỏng / sai thông tin → xin cấp LẠI.
    # KHÁC cấp mới (chưa từng có) và điều chỉnh phạm vi ("…-chuyen-tiep" ở trên).
    "cap-lai-giay-phep-hanh-nghe-truoc-2024": [
        "cấp lại giấy phép hành nghề", "mất chứng chỉ hành nghề y xin cấp lại",
        "chứng chỉ hành nghề bị hỏng, rách", "cấp lại chứng chỉ hành nghề bác sĩ cấp trước 2024",
        "giấy phép hành nghề ghi sai thông tin xin cấp lại",
    ],
    # CƠ SỞ đã có giấy phép HOẠT ĐỘNG, nay đổi tên, quy mô, phạm vi, danh mục kỹ thuật. KHÁC xin giấy phép
    # hoạt động lần đầu ngay trên.
    "dieu-chinh-giay-phep-hoat-dong-kcb": [
        "điều chỉnh giấy phép hoạt động phòng khám", "phòng khám đổi tên xin điều chỉnh giấy phép",
        "bổ sung danh mục kỹ thuật cho phòng khám", "thay đổi quy mô cơ sở khám chữa bệnh",
        "điều chỉnh giấy phép hoạt động khám bệnh, chữa bệnh",
    ],
    # DƯỢC SĨ xin chứng chỉ hành nghề dược. KHÁC giấy chứng nhận đủ điều kiện kinh doanh dược của nhà thuốc
    # ("cap-lai-dieu-chinh-gcn-du-dieu-kien-kinh-doanh-duoc-so-y-te").
    "cap-chung-chi-hanh-nghe-duoc": ["cấp chứng chỉ hành nghề dược", "dược sĩ xin chứng chỉ hành nghề",
                                     "xin chứng chỉ hành nghề dược để mở nhà thuốc",
                                     "làm chứng chỉ hành nghề dược", "bị thu hồi chứng chỉ dược xin cấp lại"],
    # DƯỢC SĨ đã có chứng chỉ, chứng chỉ bị HƯ HỎNG / MẤT xin cấp lại (1.014100). Bị THU HỒI rồi xin cấp lại vẫn là
    # "cap-chung-chi-hanh-nghe-duoc".
    "cap-lai-chung-chi-hanh-nghe-duoc": ["cấp lại chứng chỉ hành nghề dược bị mất", "làm mất chứng chỉ hành nghề dược",
                                         "chứng chỉ hành nghề dược bị hỏng, rách, nhòe",
                                         "xin cấp lại chứng chỉ dược do hư hỏng"],
    # CƠ SỞ y tế công bố đủ điều kiện TIÊM CHỦNG. Cụm "tiêm chủng" là dấu hiệu riêng.
    "cong-bo-co-so-du-dieu-kien-tiem-chung": ["công bố cơ sở đủ điều kiện tiêm chủng",
                                              "phòng khám muốn được tiêm chủng vắc xin",
                                              "đăng ký điểm tiêm chủng dịch vụ", "mở điểm tiêm vắc xin"],
    # Người được giao THỜ CÚNG liệt sĩ (liệt sĩ không còn thân nhân hưởng trợ cấp hằng tháng).
    # Cụm "thờ cúng" là dấu hiệu riêng, không đụng thủ tục nào khác trong danh mục.
    "tro-cap-tho-cung-liet-si": ["trợ cấp thờ cúng liệt sĩ", "chế độ thờ cúng liệt sĩ",
                                 "tôi đang thờ cúng liệt sĩ muốn hưởng trợ cấp",
                                 "xin tiền thờ cúng liệt sĩ hằng năm",
                                 "người thờ cúng liệt sĩ"],
    # Xin LẠI tấm Bằng "Tổ quốc ghi công" (mất, rách, hư hỏng). KHÁC thờ cúng liệt sĩ ngay trên
    # (tiền trợ cấp) và khác cấp lại GIẤY CHỨNG NHẬN người có công / thân nhân liệt sĩ.
    "cap-lai-to-quoc-ghi-cong": ["cấp lại bằng tổ quốc ghi công", "mất bằng tổ quốc ghi công",
                                 "bằng tổ quốc ghi công bị rách, hư hỏng",
                                 "xin lại bằng liệt sĩ", "đổi bằng tổ quốc ghi công mới"],
    # GIẤY CHỨNG NHẬN người có công / thân nhân liệt sĩ bị mất, hư hỏng, cần thêm thông tin. KHÁC Bằng
    # "Tổ quốc ghi công" ngay trên (tấm bằng, không phải giấy chứng nhận).
    "cap-bo-sung-cap-lai-giay-chung-nhan-nguoi-co-cong": [
        "cấp lại giấy chứng nhận người có công", "mất giấy chứng nhận thân nhân liệt sĩ",
        "cấp bổ sung giấy chứng nhận người có công", "giấy chứng nhận thương binh bị rách, hư hỏng",
        "làm lại thẻ thương binh, bệnh binh",
    ],
    # Thêm / cập nhật THÂN NHÂN vào hồ sơ LIỆT SĨ. KHÁC sửa thông tin cá nhân của người có công ngay dưới
    # (dù cùng đơn Mẫu 26): ở đây là danh sách thân nhân của liệt sĩ.
    "bo-sung-than-nhan-liet-si": ["bổ sung thân nhân liệt sĩ", "thêm thân nhân vào hồ sơ liệt sĩ",
                                  "bổ sung tình hình thân nhân trong hồ sơ liệt sĩ",
                                  "hồ sơ liệt sĩ còn thiếu tên vợ, con", "khai thêm bố mẹ, vợ con của liệt sĩ"],
    # Sửa SAI SÓT thông tin CÁ NHÂN (họ tên, ngày sinh, quê quán) trong hồ sơ người có công đã có.
    "sua-doi-thong-tin-ho-so-nguoi-co-cong": [
        "sửa thông tin trong hồ sơ người có công", "hồ sơ người có công ghi sai họ tên",
        "đính chính ngày sinh trong hồ sơ thương binh", "sửa quê quán trong hồ sơ liệt sĩ",
        "sửa đổi, bổ sung thông tin cá nhân người có công",
    ],
    # Đi THĂM VIẾNG MỘ liệt sĩ (giấy giới thiệu, hỗ trợ tiền đi lại). Cụm "thăm viếng mộ" là dấu hiệu riêng.
    "tham-vieng-mo-liet-si": ["thăm viếng mộ liệt sĩ", "đi thăm mộ liệt sĩ", "xin giấy giới thiệu thăm mộ liệt sĩ",
                              "hỗ trợ tiền đi thăm mộ liệt sĩ", "viếng mộ liệt sĩ ở tỉnh khác"],
    # Người TỪNG THAM GIA kháng chiến (còn sống, hoặc thân nhân khai thay) xin hưởng chế độ, có Huân/Huy
    # chương kháng chiến. KHÁC mai táng phí dân công hỏa tuyến ngay dưới.
    "giai-quyet-che-do-khang-chien": [
        "chế độ người hoạt động kháng chiến", "tham gia kháng chiến có huân chương xin hưởng chế độ",
        "người có huy chương kháng chiến xin trợ cấp", "chế độ cho người tham gia bảo vệ Tổ quốc",
        "làm nghĩa vụ quốc tế xin hưởng chế độ",
    ],
    # Người hoạt động kháng chiến BỊ NHIỄM CHẤT ĐỘC HÓA HỌC (chất độc da cam) xin công nhận, hưởng chế độ. KHÁC
    # "giai-quyet-che-do-khang-chien" ngay trên: chỉ khi có nhắc chất độc hóa học / da cam / dioxin.
    "cong-nhan-che-do-khang-chien-nhiem-chat-doc-hoa-hoc": [
        "chế độ người bị nhiễm chất độc da cam", "bố tôi bị nhiễm chất độc hóa học trong kháng chiến",
        "xin hưởng chế độ nhiễm chất độc hóa học", "công nhận người hoạt động kháng chiến nhiễm dioxin",
        "trợ cấp chất độc da cam",
    ],
    # DÂN CÔNG HỎA TUYẾN đã mất, thân nhân xin tiền MAI TÁNG. KHÁC các thủ tục mai táng của Bộ Y tế
    # ("ho-tro-mai-tang-1116910", "ho-tro-mai-tang-huu-tri-xa-hoi"): chỉ khi người mất là dân công hỏa tuyến.
    "mai-tang-dan-cong-hoa-tuyen": [
        "mai táng phí dân công hỏa tuyến", "bố tôi là dân công hỏa tuyến vừa mất",
        "dân công hỏa tuyến qua đời xin tiền mai táng", "chế độ mai táng cho dân công hỏa tuyến",
    ],
    # CỰU CHIẾN BINH đã mất, người lo mai táng xin tiền mai táng (Mẫu 01 TT 21/2026/TT-BNV). KHÁC "mai-tang-dan-cong-
    # hoa-tuyen" (người mất là dân công hỏa tuyến) và các thủ tục mai táng Bộ Y tế ("ho-tro-mai-tang-1116910", hưu trí
    # xã hội): chỉ khi người mất là cựu chiến binh / bộ đội phục viên, xuất ngũ.
    # THÂN NHÂN (con, vợ/chồng, cha mẹ) xin GIẤY XÁC NHẬN là thân nhân của người có công còn sống hoặc đã mất (Mẫu 03).
    # KHÁC "bo-sung-than-nhan-liet-si" (bổ sung thân nhân vào hồ sơ liệt sĩ) và "uu-dai-ncc-tu-tran" (hưởng chế độ khi
    # người có công mất).
    "cap-giay-xac-nhan-than-nhan-nguoi-co-cong": [
        "xin giấy xác nhận thân nhân người có công", "xác nhận tôi là con thương binh",
        "giấy xác nhận con của người có công với cách mạng", "xác nhận thân nhân liệt sĩ, thương binh",
    ],
    # THÂN NHÂN liệt sĩ (cha mẹ, vợ/chồng, con, người có công nuôi) xin HƯỞNG trợ cấp ưu đãi (Bản khai Mẫu 05) — KHÁC
    # "bo-sung-than-nhan-liet-si" (sửa, bổ sung thân nhân trong hồ sơ liệt sĩ), "tro-cap-tho-cung-liet-si" (trợ cấp thờ
    # cúng) và giấy xác nhận thân nhân ngay trên (chỉ xin giấy xác nhận).
    "giai-quyet-che-do-tro-cap-uu-dai-than-nhan-liet-si": [
        "xin trợ cấp cho thân nhân liệt sĩ", "con liệt sĩ xin hưởng trợ cấp hằng tháng",
        "vợ liệt sĩ xin chế độ ưu đãi", "bản khai tình hình thân nhân liệt sĩ mẫu 05",
        "người có công nuôi liệt sĩ xin trợ cấp",
    ],
    # Người có công / con người có công đang ĐI HỌC xin chế độ ưu đãi giáo dục, hỗ trợ theo học đến đại học (Đơn Mẫu 20
    # + Giấy xác nhận Mẫu 41, cổng Bộ Nội vụ) — KHÁC "mien-giam-hoc-phi-gdnn-dai-hoc-tu-thuc" (miễn, giảm học phí NĐ
    # 238 nộp ở cổng Bộ GD&ĐT, không cần là người có công). Câu chỉ nói "miễn giảm học phí" trơn thuộc thủ tục kia.
    "giai-quyet-che-do-ho-tro-theo-hoc-dai-hoc": [
        "con thương binh xin hỗ trợ đi học đại học", "chế độ ưu đãi giáo dục cho con người có công",
        "hỗ trợ theo học đến trình độ đại học", "đơn mẫu 20 ưu đãi giáo dục đào tạo",
        "con liệt sĩ đang học đại học xin hỗ trợ học phí",
    ],
    "giai-quyet-che-do-mai-tang-cuu-chien-binh-2002307": [
        "mai táng phí cựu chiến binh", "ông tôi là cựu chiến binh vừa mất xin tiền mai táng",
        "bố tôi là bộ đội phục viên đã qua đời xin chế độ mai táng", "trợ cấp mai táng cho cựu chiến binh",
    ],
    # Thanh niên xung phong THỜI KỲ CHỐNG PHÁP (2.002308) — khác cựu chiến binh (bộ đội) ngay trên và mai táng dân công
    # hỏa tuyến; "thanh niên xung phong" trơn không kèm mai táng / qua đời thì chưa đủ.
    "giai-quyet-che-do-mai-tang-thanh-nien-xung-phong-thoi-ky-chong-phap": [
        "mai táng phí thanh niên xung phong", "bố tôi là thanh niên xung phong chống Pháp vừa mất xin tiền mai táng",
        "trợ cấp mai táng cho thanh niên xung phong đã chết", "ông tôi đi thanh niên xung phong thời kháng chiến chống "
        "Pháp đã qua đời", "bản khai mẫu 03 mẫu 04 thanh niên xung phong",
    ],
    # CÙNG cụm "trợ cấp ưu đãi" với thủ tục di chuyển hồ sơ người có công, chỉ khác ở chỗ NGƯỜI CÓ
    # CÔNG ĐÃ MẤT và thân nhân đứng ra hưởng chế độ → hint chỉ nhận cụm có người có công qua
    # đời; cụm "trợ cấp ưu đãi" trơn không thuộc bên nào.
    "uu-dai-ncc-tu-tran": ["người có công từ trần", "người có công mất hưởng trợ cấp",
                           "chế độ khi người có công qua đời",
                           "trợ cấp tuất cho thân nhân người có công",
                           "trợ cấp mai táng người có công đang hưởng trợ cấp ưu đãi",
                           "thương binh, bệnh binh, người hoạt động kháng chiến đang hưởng trợ cấp đã mất"],
    # Giấy XÁC NHẬN khuyết tật — KHÁC "trợ cấp cho người khuyết tật" (tiền hàng tháng) ở trên:
    # cái này là đi giám định để được công nhận mức độ khuyết tật.
    "xac-dinh-muc-do-khuyet-tat": ["xác định mức độ khuyết tật", "xác định lại mức độ khuyết tật",
                                   "cấp giấy xác nhận khuyết tật", "làm giấy khuyết tật",
                                   "giám định mức độ khuyết tật", "xin giấy chứng nhận khuyết tật"],
    # ĐÃ CÓ giấy xác nhận khuyết tật, chỉ xin lại/đổi giấy (mất, hư hỏng) — không giám định lại mức
    # độ. Muốn xác định lại mức độ thì vẫn thuộc "xac-dinh-muc-do-khuyet-tat" ở trên.
    "doi-cap-lai-giay-xac-nhan-khuyet-tat": ["cấp lại giấy xác nhận khuyết tật",
                                             "đổi giấy xác nhận khuyết tật",
                                             "mất giấy xác nhận khuyết tật",
                                             "giấy khuyết tật bị rách, hư hỏng muốn làm lại",
                                             "cấp đổi giấy chứng nhận khuyết tật"],
    # Hai thủ tục mai táng chỉ khác NHÓM ĐỐI TƯỢNG → cụm "mai táng" trơn KHÔNG thuộc bên nào; để
    # LLM đọc cả câu rồi quyết, hoặc hỏi lại. Nhét vào một bên là bên kia không bao giờ được chọn.
    "ho-tro-mai-tang-1116910": ["hỗ trợ mai táng cho đối tượng bảo trợ xã hội",
                        "mai táng cho người hưởng trợ cấp bảo trợ xã hội",
                        "chi phí mai táng người khuyết tật",
                        "mai táng cho trẻ mồ côi đang hưởng trợ cấp"],
    # CÙNG cổng Bộ Y tế và tên gần trùng với hưu trí xã hội ở trên: chỉ nhận những cụm gắn với
    # ĐỐI TƯỢNG bảo trợ xã hội (khuyết tật, mồ côi, đơn thân, HIV) hoặc khoản chăm sóc/nuôi dưỡng.
    # Cụm "trợ cấp xã hội" trơn để LLM quyết theo cả câu, không nhét vào đây kẻo nuốt của hưu trí.
    "tro-cap-xa-hoi-hang-thang": ["trợ cấp xã hội hàng tháng", "trợ cấp bảo trợ xã hội",
                                  "hỗ trợ kinh phí chăm sóc nuôi dưỡng",
                                  "trợ cấp cho người khuyết tật", "trợ cấp cho trẻ mồ côi",
                                  "trợ cấp mẹ đơn thân nuôi con nhỏ",
                                  "trợ cấp cho người nhiễm HIV",
                                  "điều chỉnh trợ cấp xã hội hàng tháng",
                                  "thôi hưởng trợ cấp xã hội hàng tháng"],
    # Bản MỚI theo NĐ 335/2026 (mã 1.116909) của thủ tục trên — cùng nhóm đối tượng. Chỉ nhận cụm
    # gắn với NĐ 335, tờ khai Mẫu số 01/02 mới hoặc việc NHẬN chăm sóc, nuôi dưỡng; "trợ cấp xã hội"
    # trơn để LLM đọc cả câu hoặc hỏi lại, nhét vào một bên là bên kia không bao giờ được chọn.
    "thuc-hien-tro-cap-xa-hoi-nhan-cham-soc-nuoi-duong-hang-thang": [
        "trợ cấp xã hội theo Nghị định 335",
        "trợ cấp xã hội và nhận chăm sóc, nuôi dưỡng",
        "nhận chăm sóc, nuôi dưỡng đối tượng bảo trợ xã hội tại gia đình",
        "nhận nuôi dưỡng trẻ mồ côi tại nhà, xin hỗ trợ kinh phí",
        "hỗ trợ kinh phí nhận chăm sóc, nuôi dưỡng hằng tháng",
        "tờ khai trợ cấp xã hội mẫu số 01 mới"],
    # Đưa người cần bảo vệ KHẨN CẤP (nạn nhân bạo lực gia đình, bị xâm hại, bị mua bán, trẻ bị bỏ rơi, người lang
    # thang) VÀO cơ sở trợ giúp xã hội (mã 1.116908). Khác thủ tục trên: không xin trợ cấp hay nhận nuôi tại nhà
    # mà đưa đối tượng vào trung tâm/cơ sở. Cụm "vào trung tâm bảo trợ xã hội" trơn để LLM đọc cả câu, vì thủ tục
    # anh em 1.116907 (đối tượng bảo trợ xã hội có hoàn cảnh đặc biệt khó khăn) cũng đưa người vào cơ sở.
    "tiep-nhan-doi-tuong-can-bao-ve-khan-cap-vao-co-so-tro-giup-xa-hoi": [
        "tiếp nhận đối tượng cần bảo vệ khẩn cấp",
        "đưa nạn nhân bạo lực gia đình vào cơ sở trợ giúp xã hội",
        "đưa trẻ bị bỏ rơi vào trung tâm công tác xã hội",
        "gửi người lang thang vào cơ sở bảo trợ khẩn cấp",
        "nạn nhân bị mua bán cần nơi tạm lánh tại cơ sở trợ giúp xã hội",
        "tờ khai mẫu số 04 chăm sóc nuôi dưỡng tại cơ sở khẩn cấp"],
    # Đưa đối tượng BẢO TRỢ xã hội có hoàn cảnh đặc biệt khó khăn (trẻ mồ côi không nơi nương tựa, người già neo
    # đơn, người khuyết tật nặng không người chăm sóc, người nhiễm HIV) VÀO cơ sở trợ giúp xã hội (mã 1.116907).
    # Khác thủ tục ngay trên: không khẩn cấp (không bạo lực, bỏ rơi, mua bán); khác trợ cấp hằng tháng: không xin
    # tiền hay nhận nuôi tại nhà mà vào ở hẳn trung tâm.
    "tiep-nhan-doi-tuong-bao-tro-xa-hoi-co-hoan-canh-dac-biet-kho-khan-vao-co-so-tro-giup-xa-hoi": [
        "tiếp nhận đối tượng bảo trợ xã hội có hoàn cảnh đặc biệt khó khăn",
        "xin cho người già neo đơn vào trung tâm bảo trợ xã hội",
        "đưa trẻ mồ côi không nơi nương tựa vào cơ sở nuôi dưỡng",
        "người khuyết tật nặng không ai chăm sóc xin vào trung tâm",
        "xin vào ở cơ sở trợ giúp xã hội vì hoàn cảnh khó khăn"],
    # Sinh viên trường NGHỀ / ĐẠI HỌC TƯ THỤC thuộc diện chính sách xin miễn, giảm học phí. Cụm "học phí" là dấu
    # hiệu riêng, không đụng bản sao văn bằng ngay dưới.
    "mien-giam-hoc-phi-gdnn-dai-hoc-tu-thuc": ["miễn giảm học phí đại học tư thục", "xin miễn học phí cho con học cao đẳng",
                                               "con thương binh học trường tư xin giảm học phí",
                                               "sinh viên hộ nghèo xin miễn học phí", "cấp bù tiền miễn giảm học phí"],
    "cap-ban-sao-van-bang-so-goc": ["bản sao văn bằng", "bản sao chứng chỉ", "bản sao bằng tốt nghiệp",
                                    "mất bằng tốt nghiệp", "xin lại bằng cấp ba", "trích lục văn bằng"],
    "cho-thue-thue-mua-nha-o-xa-hoi": ["thuê nhà ở xã hội", "thuê mua nhà ở xã hội",
                                       "đăng ký nhà ở xã hội", "xin thuê nhà xã hội",
                                       "mua nhà ở xã hội của nhà nước"],
    "cham-dut-hoat-dong-ho-kinh-doanh": ["chấm dứt hoạt động hộ kinh doanh", "đóng hộ kinh doanh",
                                         "giải thể hộ kinh doanh", "nghỉ kinh doanh hẳn",
                                         "bỏ hộ kinh doanh", "trả giấy phép kinh doanh",
                                         "không kinh doanh nữa"],
    "tam-ngung-kinh-doanh": ["tạm ngừng kinh doanh", "tạm ngừng hoạt động hộ kinh doanh",
                             "tạm nghỉ kinh doanh một thời gian", "tạm đóng cửa hàng vài tháng",
                             "xin nghỉ kinh doanh có thời hạn rồi mở lại"],
    "cap-doi-the-can-cuoc": ["đổi thẻ căn cước", "đổi căn cước công dân", "căn cước hết hạn",
                             "đủ 25 tuổi phải đổi căn cước", "làm lại căn cước khi đủ 40 tuổi",
                             "thẻ căn cước bị hỏng, gãy chíp", "đổi căn cước vì đổi tên",
                             "cấp đổi CCCD", "đổi căn cước gắn chíp sang thẻ căn cước mới"],
    # Phân biệt "cap-doi-the-can-cuoc": thẻ MẤT / thất lạc, hoặc được trở lại quốc tịch Việt Nam → cấp lại; thẻ vẫn còn
    # mà đến tuổi đổi / đổi thông tin → cấp đổi. Thẻ hư hỏng: cổng có ở cả hai, người dân nói "làm lại" thì cấp lại.
    "cap-lai-the-can-cuoc": ["mất thẻ căn cước", "làm lại căn cước bị mất", "đánh rơi căn cước",
                             "thất lạc thẻ căn cước", "cấp lại CCCD", "căn cước bị mất cắp",
                             "làm lại thẻ căn cước bị hỏng", "trở lại quốc tịch Việt Nam làm căn cước"],
    # Phân biệt "cap-doi-the-can-cuoc": trẻ CHƯA có thẻ, làm lần đầu → thủ tục này; con đủ 14 tuổi đổi thẻ cũ → cấp đổi.
    "cap-the-can-cuoc-duoi-14-tuoi": ["làm căn cước cho con", "làm căn cước cho bé", "cấp căn cước cho trẻ em",
                                      "con dưới 14 tuổi làm thẻ căn cước", "làm CCCD cho con lần đầu",
                                      "làm căn cước cho cháu học sinh", "bé chưa có căn cước"],
    # Phân biệt "dang-ky-thuong-tru" (chuyển đến ở / nhập hộ mới) và "dang-ky-thay-doi-noi-dung-ho-kinh-doanh" (chủ hộ
    # KINH DOANH): thủ tục này đổi CHỦ HỘ gia đình trong sổ cư trú, không đổi nơi ở (chủ hộ mất, chuyển đi…).
    "dieu-chinh-thong-tin-ve-cu-tru": ["đổi chủ hộ", "thay đổi chủ hộ", "bố mất muốn đứng tên chủ hộ",
                                       "chủ hộ qua đời đổi người làm chủ hộ", "điều chỉnh thông tin cư trú",
                                       "sửa thông tin chủ hộ trong hộ khẩu"],
    # Phân biệt "dieu-chinh-thong-tin-ve-cu-tru" (SỬA thông tin / đổi chủ hộ) và "dang-ky-thuong-tru" (chuyển đến ở):
    # thủ tục này chỉ XIN GIẤY xác nhận nơi thường trú / thông tin cư trú (thay sổ hộ khẩu), không thay đổi gì.
    "xac-nhan-thong-tin-ve-cu-tru": ["xin giấy xác nhận cư trú", "xác nhận nơi thường trú", "xin xác nhận cư trú",
                                     "giấy xác nhận thông tin về cư trú", "xin giấy CT07",
                                     "cần giấy xác nhận hộ khẩu để nộp hồ sơ đi học", "xác nhận thường trú"],
    # Phân biệt "tach-ho" với "dieu-chinh-thong-tin-ve-cu-tru" (đổi chủ hộ, hộ giữ nguyên) và "dang-ky-thuong-tru" (chuyển
    # đến chỗ ở khác): tách hộ là TÁCH một phần thành viên ra khỏi hộ đang ở để lập hộ mới (thường ngay trên cùng chỗ ở).
    "tach-ho": ["tách hộ", "tách khẩu", "tách hộ khẩu ra riêng", "lập hộ mới trên nhà bố mẹ",
                "vợ chồng con cái muốn tách ra hộ riêng", "tách hộ trên cùng một chỗ ở hợp pháp",
                "làm chủ hộ mới tách khỏi hộ bố mẹ"],
    # Phân biệt "xoa-dang-ky-tam-tru" (BỎ tạm trú đang có) với "dang-ky-tam-tru" (đăng ký MỚI nơi tạm trú).
    "xoa-dang-ky-tam-tru": ["xóa đăng ký tạm trú", "xóa tạm trú", "hủy tạm trú", "cắt tạm trú",
                            "đã nhập hộ khẩu thường trú rồi giờ xóa tạm trú", "hết thuê trọ muốn xóa tạm trú",
                            "chuyển đi nơi khác xóa tạm trú chỗ cũ"],
    # Phân biệt "xoa-dang-ky-thuong-tru" (BỎ hộ khẩu thường trú đang có: bán nhà, vắng mặt lâu, định cư nước ngoài) với
    # "xoa-dang-ky-tam-tru" (bỏ TẠM trú) và "dang-ky-thuong-tru" (đăng ký MỚI nơi thường trú).
    "xoa-dang-ky-thuong-tru": ["xóa đăng ký thường trú", "xóa hộ khẩu", "cắt hộ khẩu", "xóa thường trú",
                               "bán nhà rồi muốn xóa hộ khẩu", "cả nhà đi định cư nước ngoài xóa thường trú",
                               "không ở đó nữa xóa tên khỏi hộ khẩu"],
    # Phân biệt "cap-the-can-cuoc-duoi-14-tuoi" (trẻ dưới 14) và "cap-doi-the-can-cuoc" (đã có thẻ, đổi thẻ): người từ
    # đủ 14 tuổi CHƯA từng có thẻ căn cước (làm lần đầu, hoặc chỉ có CMND cũ) → thủ tục này.
    "cap-the-can-cuoc-tu-du-14-tuoi": ["con vừa đủ 14 tuổi làm căn cước lần đầu", "làm căn cước lần đầu",
                                       "15 tuổi chưa có căn cước", "chưa có thẻ căn cước bao giờ",
                                       "làm căn cước từ chứng minh nhân dân 9 số", "cấp mới thẻ căn cước"],
    # Phân biệt thủ tục phương tiện THỦY / xe tập lái / phù hiệu xe / lưu hành phương tiện Lào (cổng Bộ Xây dựng) và
    # đăng ký lại khi mua xe cũ: thủ tục này chỉ cho xe máy / ô tô MỚI mua, sản xuất lắp ráp trong nước, đăng ký lần đầu.
    "dang-ky-xe-lan-dau-san-xuat-lap-rap-trong-nuoc": ["đăng ký xe máy mới mua", "làm biển số xe mới",
                                                       "đăng ký xe lần đầu", "bấm biển số xe máy mới",
                                                       "đăng ký ô tô mới mua lắp ráp trong nước",
                                                       "mua xe mới cần đăng ký cấp biển"],
    # Cùng là đăng ký LẦN ĐẦU nhưng xe NHẬP KHẨU (xe ngoại, có tờ khai hải quan). Xe lắp ráp trong nước → thủ tục trên.
    "dang-ky-xe-lan-dau-nhap-khau": ["đăng ký xe nhập khẩu", "làm biển số xe nhập khẩu mới mua",
                                     "đăng ký ô tô nhập khẩu lần đầu", "xe nhập về chưa có biển số",
                                     "đăng ký xe máy nhập khẩu"],
    # Xe ĐÃ có biển số, mua lại / được cho tặng của người khác (sang tên), hoặc chủ xe chuyển về tỉnh khác (di chuyển).
    # Xe mới mua lần đầu chưa có biển → hai thủ tục đăng ký lần đầu ở trên.
    "dang-ky-sang-ten-di-chuyen-xe-cap-tinh": ["sang tên xe", "mua xe cũ cần sang tên", "sang tên ô tô mua lại",
                                               "làm giấy tờ xe mua lại của người khác", "đổi chủ xe ô tô",
                                               "được cho tặng xe muốn đứng tên", "di chuyển xe về tỉnh khác"],
    # Chủ xe (người ĐANG đứng tên, thường là người BÁN / cho xe) xin rút giấy đăng ký + biển số trước khi bên mua sang tên,
    # hoặc khi xe hỏng / hết niên hạn / chuyển xe đi tỉnh khác. Bên mua làm giấy tờ đứng tên mình → sang tên xe ở trên.
    "thu-hoi-chung-nhan-dang-ky-bien-so-xe-cap-tinh": ["thu hồi đăng ký xe", "thu hồi biển số xe", "rút hồ sơ gốc xe",
                                                       "bán xe rồi cần thu hồi cà vẹt", "nộp lại giấy đăng ký xe",
                                                       "xe hỏng muốn hủy đăng ký", "chuyển xe đi tỉnh khác rút biển",
                                                       "giấy đăng ký xe do công an tỉnh cấp"],
    # Cùng việc thu hồi nhưng phân theo NƠI ĐÃ CẤP đăng ký xe: Công an xã/phường (được phân cấp) hoặc Cục Cảnh sát giao
    # thông. Người dân không nói rõ nơi cấp → hỏi lại giữa ba thủ tục thu hồi.
    "thu-hoi-chung-nhan-dang-ky-bien-so-xe-cap-xa": ["thu hồi đăng ký xe máy ở công an xã",
                                                     "thu hồi biển số xe đăng ký ở công an phường",
                                                     "bán xe máy rồi cần thu hồi cà vẹt",
                                                     "giấy đăng ký xe do công an xã cấp"],
    "thu-hoi-chung-nhan-dang-ky-bien-so-xe-tai-cuc": ["thu hồi đăng ký xe ở Cục Cảnh sát giao thông",
                                                      "giấy đăng ký xe do Cục CSGT cấp",
                                                      "thu hồi biển số xe đăng ký tại Cục"],
    # Thủ tục của CƠ QUAN, TỔ CHỨC (không phải cá nhân) xin khắc / đăng ký con dấu lần đầu. Phân biệt chứng thực chữ ký,
    # chứng thực bản sao (đóng dấu sao y) — những việc đó không đăng ký con dấu.
    "dang-ky-mau-con-dau": ["đăng ký mẫu con dấu", "khắc con dấu mới cho cơ quan", "làm con dấu cho đảng ủy mới thành lập",
                            "xin khắc dấu cho chi bộ, đảng bộ", "đăng ký con dấu cho tổ chức mới thành lập",
                            "đăng ký mẫu dấu ở công an tỉnh"],
    # Hộ chiếu phổ thông (đi nước ngoài) — phân biệt thẻ căn cước (cấp đổi / cấp lại căn cước) và đăng ký xe. Câu "đổi
    # từ CMND sang căn cước" trong tờ khai hộ chiếu vẫn là xin HỘ CHIẾU, không phải cấp đổi thẻ căn cước.
    "cap-ho-chieu-pho-thong-o-trong-nuoc": ["làm hộ chiếu", "xin cấp hộ chiếu đi nước ngoài", "làm passport",
                                            "hộ chiếu hết hạn cần làm lại", "mất hộ chiếu, xin cấp lại",
                                            "làm hộ chiếu gắn chip", "cấp hộ chiếu phổ thông"],
    # Chỉ BÁO MẤT hộ chiếu với Công an xã, phường (nộp đơn trình báo mẫu TK05). Người dân nói muốn làm / xin cấp lại
    # cuốn hộ chiếu mới thì chọn cấp hộ chiếu phổ thông ở trên, không phải thủ tục này.
    "trinh-bao-mat-ho-chieu-pho-thong-cap-xa": ["báo mất hộ chiếu", "trình báo mất hộ chiếu ở công an xã",
                                                "làm đơn trình báo mất hộ chiếu", "tôi đánh rơi hộ chiếu, muốn báo công an",
                                                "nộp đơn báo mất passport", "hộ chiếu bị mất cắp, đi trình báo"],
    # Cùng việc BÁO MẤT hộ chiếu nhưng nộp ở Phòng Quản lý xuất nhập cảnh Công an TỈNH (đơn kính gửi Phòng QLXNC, hoặc
    # trình báo thay cho con dưới 14 tuổi). Người dân chỉ nói "báo mất hộ chiếu", không nói nơi nộp → chọn bản cấp xã ở trên.
    "trinh-bao-mat-ho-chieu-pho-thong-cap-tinh": ["báo mất hộ chiếu ở phòng xuất nhập cảnh",
                                                  "trình báo mất hộ chiếu ở công an tỉnh",
                                                  "nộp đơn báo mất hộ chiếu cho phòng quản lý xuất nhập cảnh",
                                                  "báo mất hộ chiếu cho con dưới 14 tuổi ở công an tỉnh"],
    # Thị thực (visa) cho NGƯỜI NƯỚC NGOÀI đang ở Việt Nam, người thân / cơ quan ở Việt Nam đứng ra bảo lãnh — phân biệt
    # hộ chiếu (công dân Việt Nam đi nước ngoài) và thẻ căn cước. "Gia hạn visa" vẫn chọn ở đây khi người dân nói xin visa.
    "cap-thi-thuc-cho-nguoi-nuoc-ngoai-tai-viet-nam": ["xin visa cho chồng người nước ngoài", "làm visa cho vợ nước ngoài",
                                                       "cấp thị thực cho người nước ngoài", "bảo lãnh visa thăm thân",
                                                       "xin thị thực nhiều lần cho người nước ngoài",
                                                       "người nước ngoài sắp hết hạn visa, xin cấp visa mới"],
    # Thẻ tạm trú (giấy cư trú dài hạn có thời hạn 1–10 năm) cho người nước ngoài — thường do công ty / cơ quan bảo lãnh
    # người lao động có giấy phép lao động. Khác thị thực (visa) ở trên: xin thẻ, không xin visa.
    "cap-the-tam-tru-cho-nguoi-nuoc-ngoai-tai-viet-nam": ["xin thẻ tạm trú cho người nước ngoài",
                                                          "làm thẻ tạm trú cho chuyên gia nước ngoài",
                                                          "công ty bảo lãnh thẻ tạm trú cho lao động nước ngoài",
                                                          "cấp thẻ tạm trú LĐ2", "thẻ cư trú cho chồng người nước ngoài",
                                                          "người nước ngoài có giấy phép lao động xin thẻ tạm trú"],
    "cap-lai-cap-doi-gcn-ho-kinh-doanh": ["cấp lại giấy chứng nhận hộ kinh doanh",
                                          "mất giấy phép kinh doanh hộ gia đình", "làm lại giấy phép kinh doanh",
                                          "giấy đăng ký kinh doanh bị rách, hỏng",
                                          "cấp đổi giấy chứng nhận đăng ký hộ kinh doanh sang mẫu mới"],
    "dang-ky-thay-doi-noi-dung-ho-kinh-doanh": ["thay đổi nội dung đăng ký kinh doanh",
                                                "đổi ngành nghề kinh doanh", "đổi tên hộ kinh doanh",
                                                "thay đổi chủ hộ kinh doanh", "đổi địa chỉ hộ kinh doanh",
                                                "sửa thông tin hộ kinh doanh"],
    "dang-ky-bien-phap-bao-dam-bac-ninh": ["đăng ký biện pháp bảo đảm", "đăng ký thế chấp sổ đỏ",
                                           "thế chấp quyền sử dụng đất", "thế chấp đất vay ngân hàng",
                                           "đăng ký giao dịch bảo đảm đất đai",
                                           "thế chấp nhà đất ở bắc ninh"],
    "xoa-dang-ky-bien-phap-bao-dam-bac-ninh": ["xóa đăng ký biện pháp bảo đảm", "xóa thế chấp sổ đỏ",
                                               "giải chấp quyền sử dụng đất", "xóa thế chấp đất đai",
                                               "xóa đăng ký giao dịch bảo đảm",
                                               "giải chấp sổ đỏ ngân hàng"],
    # Khác "đăng ký biện pháp bảo đảm" (thế chấp lần đầu) và "xóa đăng ký" (giải chấp): ở đây thế chấp ĐANG có, chỉ
    # đổi nội dung (đổi tên/địa chỉ ngân hàng nhận thế chấp, sửa đổi hợp đồng thế chấp, rút bớt/bổ sung tài sản).
    "dang-ky-thay-doi-bien-phap-bao-dam-bac-ninh": ["đăng ký thay đổi biện pháp bảo đảm",
                                                    "thay đổi nội dung thế chấp sổ đỏ",
                                                    "sửa đổi hợp đồng thế chấp đất",
                                                    "ngân hàng đổi tên bên nhận thế chấp",
                                                    "bổ sung, rút bớt tài sản thế chấp",
                                                    "đăng ký thay đổi giao dịch bảo đảm đất đai ở bắc ninh"],
    "dinh-chinh-gcn-da-cap-bac-ninh": ["đính chính giấy chứng nhận đã cấp", "sửa thông tin sai trên sổ đỏ",
                                       "sổ đỏ ghi sai tên", "sổ đỏ ghi sai ngày sinh, số căn cước",
                                       "đính chính sổ hồng", "sổ đỏ in sai thông tin ở bắc ninh"],
    # Trường hợp GCN đã đăng ký biến động có sai sót; nói tên trơn "đính chính giấy chứng nhận đã cấp" vẫn về thẻ 1.115436.
    "dinh-chinh-gcn-da-cap-1115476-bac-ninh": ["đính chính giấy chứng nhận mã 1.115476", "thủ tục 1.115476",
                                               "mã 1115476",
                                               "đính chính giấy chứng nhận đã đăng ký biến động có sai sót"],
    "dang-ky-bien-dong-thoa-thuan-bac-ninh": ["sang tên sổ đỏ theo thỏa thuận vợ chồng",
                                              "chia đất theo thỏa thuận hộ gia đình",
                                              "nhận đất theo bản án của tòa án",
                                              "nhận đất do xử lý tài sản thế chấp",
                                              "đăng ký biến động đất theo kết quả giải quyết tranh chấp ở bắc ninh"],
    "dang-ky-bien-dong-dat-dai-bac-ninh": ["sang tên sổ đỏ khi mua bán đất", "chuyển nhượng quyền sử dụng đất",
                                           "nhận thừa kế đất đai", "bố mẹ tặng cho đất cho con",
                                           "góp vốn bằng quyền sử dụng đất",
                                           "cho thuê quyền sử dụng đất", "cho thuê lại quyền sử dụng đất",
                                           "đăng ký biến động: chuyển nhượng, thừa kế, tặng cho, góp vốn; cho "
                                           "thuê, cho thuê lại",
                                           "đăng ký biến động đất đai chuyển nhượng tặng cho ở bắc ninh"],
    "tach-hop-thua-dat-bac-ninh": ["tách thửa đất", "hợp thửa đất", "chia sổ đỏ cho các con",
                                   "tách sổ đỏ thành nhiều sổ", "gộp hai thửa đất thành một sổ",
                                   "tách thửa đất ở bắc ninh"],
    "cap-doi-gcn-bac-ninh": ["cấp đổi sổ đỏ", "đổi sổ đỏ cũ sang mẫu mới", "sổ đỏ bị rách, nhòe, hư hỏng",
                             "đổi sổ đỏ sau khi đo đạc lại diện tích", "cấp đổi giấy chứng nhận quyền sử dụng đất",
                             "cấp đổi sổ hồng ở bắc ninh"],
    # Bản Khánh Hòa (provinceOnly) của cùng nghiệp vụ: một tài khoản không thấy cả hai. Vẫn ĐỔI sổ đã có — KHÁC đăng ký
    # đất đai lần đầu (chưa có sổ) và đăng ký biến động chuyển nhượng (sang tên người khác).
    "cap-doi-gcn-khanh-hoa": ["cấp đổi sổ đỏ", "đổi sổ đỏ cũ sang sổ mới", "sổ đỏ bị rách, nhòe, hư hỏng",
                              "đổi lại sổ mới", "cấp đổi giấy chứng nhận quyền sử dụng đất",
                              "cấp đổi sổ đỏ ở khánh hòa"],
    # Bản Khánh Hòa (provinceOnly) của đăng ký biến động chuyển nhượng/thừa kế/tặng cho: SANG TÊN cho người khác — KHÁC
    # cấp đổi ngay trên (giữ nguyên chủ, chỉ đổi sổ). Một tài khoản không thấy bản Bắc Ninh cùng nghiệp vụ.
    "dang-ky-bien-dong-chuyen-nhuong-thua-ke-tang-cho-khanh-hoa": [
        "sang tên sổ đỏ khi mua bán đất", "chuyển nhượng quyền sử dụng đất", "nhận thừa kế đất đai",
        "bố mẹ tặng cho đất cho con", "góp vốn bằng quyền sử dụng đất",
        "đăng ký biến động chuyển nhượng, thừa kế, tặng cho ở khánh hòa"],
    # Bản Khánh Hòa (provinceOnly): đất ĐÃ có sổ, nay ghi thêm NHÀ/CÔNG TRÌNH mới xây (hoặc sửa thông tin nhà đã ghi) vào
    # sổ — KHÁC cấp đổi (chỉ đổi sổ, không thêm tài sản), đăng ký biến động (sang tên) và đăng ký đất đai lần đầu (chưa có
    # sổ).
    "dang-ky-tai-san-gan-lien-thua-dat-da-cap-gcn-khanh-hoa": [
        "đăng ký nhà mới xây vào sổ đỏ", "bổ sung tài sản gắn liền với đất", "ghi thêm nhà vào sổ hồng",
        "xây nhà xong muốn cập nhật nhà lên sổ đỏ", "đăng ký thay đổi nhà ở, công trình đã ghi trên sổ",
        "đăng ký tài sản gắn liền với thửa đất đã được cấp giấy chứng nhận ở khánh hòa"],
    # Bản Quảng Trị (provinceOnly) 1.013995, cùng nghiệp vụ bản Khánh Hòa ngay trên: ghi thêm NHÀ/CÔNG TRÌNH mới xây vào sổ
    # — KHÁC cấp đổi, đăng ký biến động sang tên, đăng ký đất đai lần đầu Quảng Trị.
    "dang-ky-tai-san-gan-lien-thua-dat-da-cap-gcn-quang-tri": [
        "đăng ký nhà mới xây vào sổ đỏ", "bổ sung tài sản gắn liền với đất", "ghi thêm nhà vào sổ hồng",
        "xây nhà xong muốn cập nhật nhà lên sổ đỏ", "đăng ký thay đổi nhà ở, công trình đã ghi trên sổ",
        "đăng ký tài sản gắn liền với thửa đất đã được cấp giấy chứng nhận ở quảng trị"],
    # Bản Khánh Hòa (provinceOnly): đất NÔNG NGHIỆP trên sổ đã HẾT HẠN sử dụng, xin xác nhận được dùng tiếp — KHÁC cấp đổi
    # (đổi sổ) và giao/thuê đất, gia hạn đất dự án (giao-thue-chuyen-muc-dich-dat-khanh-hoa).
    "xac-nhan-tiep-tuc-su-dung-dat-nong-nghiep-khanh-hoa": [
        "đất nông nghiệp trên sổ đỏ hết hạn sử dụng", "xin xác nhận tiếp tục sử dụng đất nông nghiệp",
        "gia hạn đất trồng cây hàng năm hết thời hạn", "xác nhận lại thời hạn sử dụng đất nông nghiệp",
        "xác nhận tiếp tục sử dụng đất nông nghiệp ở khánh hòa"],
    # Bản Khánh Hòa (provinceOnly) của đính chính GCN đã cấp: GIỮ sổ cũ, chỉ sửa thông tin ghi sai/đã đổi (CMND sang
    # CCCD, địa chỉ sau sắp xếp, sai tên, sai nguồn gốc) — KHÁC cấp đổi (đổi sang sổ mới do rách, hỏng) và đăng ký biến
    # động (sang tên người khác).
    "dinh-chinh-gcn-da-cap-khanh-hoa": [
        "đính chính giấy chứng nhận đã cấp", "sửa thông tin sai trên sổ đỏ", "sổ đỏ ghi sai tên, sai năm sinh",
        "cập nhật số căn cước thay chứng minh thư trên sổ đỏ", "sổ đỏ ghi sai nguồn gốc sử dụng đất",
        "đính chính sổ đỏ ở khánh hòa"],
    # Bản Khánh Hòa (provinceOnly) 1.012796, cấp xã: sổ ghi SAI ngay từ lúc cấp lần đầu (năm sinh, tên, số thửa) so với
    # giấy khai sinh / căn cước — KHÁC 1.012790 ngay trên (thông tin đã THAY ĐỔI sau khi cấp: CMND sang CCCD, địa chỉ sau
    # sắp xếp) và cấp đổi (đổi sang sổ mới).
    "dinh-chinh-gcn-cap-lan-dau-sai-sot-khanh-hoa": [
        "sổ đỏ ghi sai năm sinh so với giấy khai sinh", "sổ đỏ cấp lần đầu bị ghi sai thông tin",
        "đính chính giấy chứng nhận đã cấp lần đầu có sai sót", "sửa năm sinh trên sổ đỏ cho đúng căn cước",
        "sổ đỏ in sai tên người sử dụng đất", "đính chính sổ đỏ ghi sai ở khánh hòa"],
    # Bản Quảng Trị (provinceOnly) 1.012796: sổ ghi SAI ngay từ lúc cấp lần đầu (tên đệm, chữ "hộ", năm sinh) — KHÁC đăng ký
    # biến động sang tên dù hồ sơ dùng Đơn đăng ký biến động.
    "dinh-chinh-gcn-cap-lan-dau-sai-sot-quang-tri": [
        "sổ đỏ ghi sai tên đệm", "sổ đỏ cấp lần đầu bị ghi sai thông tin", "bỏ chữ hộ trên sổ đỏ",
        "đính chính giấy chứng nhận đã cấp lần đầu có sai sót", "sổ đỏ in sai tên người sử dụng đất",
        "đính chính sổ đỏ ghi sai ở quảng trị"],
    # 6 bản Ninh Bình (provinceOnly) cùng nghiệp vụ với 6 thẻ Khánh Hòa ngay trên — một tài khoản không thấy cả hai bản.
    # Phân biệt như bản Khánh Hòa: lần đầu = CHƯA có sổ; cấp đổi = giữ chủ, đổi sổ mới; biến động = SANG TÊN người khác;
    # đính chính đã cấp (1.012790) = thông tin đã THAY ĐỔI sau khi cấp; đính chính lần đầu sai sót (1.012796) = sổ ghi
    # SAI ngay từ lúc cấp lần đầu; giao/thuê đất = xin giao, thuê, chuyển mục đích hoặc gia hạn đất.
    "dang-ky-dat-dai-lan-dau-ninh-binh": ["làm sổ đỏ lần đầu", "đất chưa có sổ đỏ muốn xin cấp sổ",
                                          "cấp giấy chứng nhận quyền sử dụng đất lần đầu",
                                          "đăng ký đất đai lần đầu", "cấp sổ đỏ lần đầu ở ninh bình"],
    "giao-thue-chuyen-muc-dich-dat-ninh-binh": ["xin chuyển đất vườn sang đất ở", "chuyển mục đích sử dụng đất",
                                                "xin giao đất, thuê đất", "gia hạn sử dụng đất hết thời hạn",
                                                "chuyển mục đích sử dụng đất ở ninh bình"],
    # Bản Quảng Trị (provinceOnly) cùng nghiệp vụ: xin giao, thuê, chuyển mục đích hoặc gia hạn đất — KHÁC đăng ký biến
    # động sang tên (mua bán, thừa kế, tặng cho) dù hồ sơ chuyển mục đích có kèm Đơn đăng ký biến động.
    "giao-thue-chuyen-muc-dich-dat-quang-tri": ["xin chuyển đất vườn sang đất ở", "chuyển mục đích sử dụng đất",
                                                "chuyển đất trồng cây lâu năm sang đất ở", "xin giao đất, thuê đất",
                                                "gia hạn sử dụng đất hết thời hạn",
                                                "chuyển mục đích sử dụng đất ở quảng trị"],
    # Bản Quảng Trị: đất CHƯA có sổ, xin cấp lần đầu (kể cả đất mua giấy tay, nhận thừa kế chưa có sổ) — KHÁC thẻ chuyển
    # mục đích ngay trên (đã có sổ, xin đổi loại đất).
    "dang-ky-dat-dai-lan-dau-quang-tri": ["làm sổ đỏ lần đầu", "đất chưa có sổ đỏ muốn xin cấp sổ",
                                          "đất mua giấy tay chưa có sổ", "nhận thừa kế đất chưa có sổ đỏ",
                                          "cấp giấy chứng nhận quyền sử dụng đất lần đầu",
                                          "cấp sổ đỏ lần đầu ở quảng trị"],
    # Bản Quảng Trị cho TỔ CHỨC (công ty, hợp tác xã, cơ quan, đơn vị) đang sử dụng đất xin sổ lần đầu — KHÁC thẻ ngay trên
    # (hộ gia đình, cá nhân). Người dân tự khai cho mình thì chọn thẻ trên.
    "dang-ky-dat-dai-lan-dau-to-chuc-quang-tri": ["công ty xin cấp sổ đỏ lần đầu", "tổ chức đang sử dụng đất chưa có sổ",
                                                  "hợp tác xã xin cấp giấy chứng nhận quyền sử dụng đất",
                                                  "đăng ký đất đai lần đầu cho tổ chức",
                                                  "cấp sổ đỏ lần đầu cho tổ chức ở quảng trị"],
    # Bản Quảng Trị: sổ đỏ ĐÃ CẤP nhưng cấp sai quy định (cấp trùng thửa, cấp nhầm) do chính người dân phát hiện, xin thu
    # hồi / hủy sổ — KHÁC đính chính (sổ chỉ sai chữ, giữ sổ) và cấp lại do mất sổ.
    "thu-hoi-gcn-cap-lan-dau-khong-dung-quy-dinh-quang-tri": ["sổ đỏ cấp sai muốn thu hồi", "hủy sổ đỏ cấp trùng thửa",
                                                              "đề nghị thu hồi giấy chứng nhận quyền sử dụng đất",
                                                              "sổ đỏ bị cấp trùng với nhà khác",
                                                              "thu hồi sổ đỏ cấp không đúng ở quảng trị"],
    # Bản Quảng Trị (provinceOnly) 1.012791, nộp ở VĂN PHÒNG ĐĂNG KÝ ĐẤT ĐAI (cấp tỉnh): sổ đỏ ĐÃ CẤP (thường là sổ cấp
    # đổi, cấp lại, cấp khi đăng ký biến động) bị cấp sai quy định — chồng lấn ranh giới sang thửa nhà bên, diện tích trên
    # sổ lớn hơn thực tế — chính người dân phát hiện, viết văn bản kiến nghị xin thu hồi và cấp lại sổ đúng. KHÁC 1.012818
    # (sổ cấp LẦN ĐẦU, nộp ở UBND phường/xã), KHÁC đính chính (giữ sổ cũ, chỉ sửa chữ), KHÁC cấp lại do mất sổ.
    "thu-hoi-gcn-da-cap-khong-dung-quy-dinh-quang-tri": ["sổ đỏ cấp chồng lấn sang đất nhà bên",
                                                         "kiến nghị thu hồi sổ đỏ đã cấp sai và cấp lại sổ mới",
                                                         "diện tích trên sổ đỏ lớn hơn thực tế, xin thu hồi cấp lại",
                                                         "thu hồi giấy chứng nhận đã cấp không đúng quy định",
                                                         "thu hồi sổ đỏ cấp sai ở văn phòng đăng ký đất đai quảng trị"],
    # Bản Quảng Trị (provinceOnly) 1.009645, nộp ở SỞ TÀI CHÍNH: nhà đầu tư (cá nhân, doanh nghiệp) có dự án mới — xưởng
    # sản xuất, nhà máy, cơ sở kinh doanh dùng đất — xin UBND tỉnh chấp thuận chủ trương đầu tư (thường đồng thời chấp thuận
    # nhà đầu tư). KHÁC giao / thuê / chuyển mục đích đất (giao-thue-chuyen-muc-dich-dat-quang-tri: làm SAU khi đã có chủ
    # trương), KHÁC đăng ký kinh doanh (thành lập doanh nghiệp, hộ kinh doanh).
    # Bản Quảng Trị (provinceOnly) 1.012781, nộp ở VĂN PHÒNG ĐĂNG KÝ ĐẤT ĐAI: thửa ĐÃ CÓ sổ đỏ được TĂNG DIỆN TÍCH do
    # ranh giới thay đổi — mua / được cho thêm một phần thửa đất nhà bên rồi nhập vào thửa mình, hoặc phần đất tăng thêm
    # đang dùng chưa có sổ — xin đăng ký và cấp sổ mới cho cả thửa. KHÁC tách / hợp thửa (tach-thua-hop-thua-dat-quang-tri:
    # chia hoặc gộp các thửa đã có sổ), KHÁC chuyển nhượng cả thửa (đăng ký biến động chuyển nhượng), KHÁC cấp đổi sổ.
    # Bản Quảng Trị (provinceOnly) 1.013980, nộp ở VĂN PHÒNG ĐĂNG KÝ ĐẤT ĐAI: đất đang đứng tên HỘ GIA ĐÌNH / hai vợ chồng
    # được chia lại theo văn bản thỏa thuận (mẹ và các con chia tài sản chung, vợ chồng chia tài sản), hoặc nhận đất theo bản
    # án, quyết định của Tòa, hòa giải tranh chấp, xử lý tài sản thế chấp của ngân hàng → đăng ký biến động, cấp sổ mới. KHÁC
    # chuyển nhượng / tặng cho / thừa kế (dang-ky-bien-dong-chuyen-nhuong-thua-ke-tang-cho-quang-tri), KHÁC đổi tên.
    # Bản Quảng Trị (provinceOnly) 1.014367, nộp ở VĂN PHÒNG ĐĂNG KÝ ĐẤT ĐAI: đất ĐÃ CÓ sổ đỏ, nay đã XÂY NHÀ / công trình
    # (có giấy phép xây dựng) → đăng ký bổ sung nhà ở vào sổ và cấp đổi sổ mới. KHÁC đăng ký tài sản không cấp đổi sổ
    # (dang-ky-tai-san-gan-lien-thua-dat-da-cap-gcn-quang-tri), KHÁC cấp đổi sổ đơn thuần (cap-doi-gcn-quyen-su-dung-dat-
    # quang-tri: sổ cũ, rách, đo đạc lại), KHÁC xin giấy phép xây dựng.
    "cap-doi-gcn-va-dang-ky-tai-san-gan-lien-thua-dat-quang-tri": [
        "xây nhà xong muốn đăng ký nhà vào sổ đỏ và đổi sổ mới", "bổ sung nhà ở vào giấy chứng nhận đã cấp",
        "cấp đổi sổ đỏ đồng thời đăng ký tài sản gắn liền với đất", "đưa nhà mới xây vào sổ hồng",
        "đăng ký quyền sở hữu nhà ở trên đất đã có sổ, cấp sổ mới"],
    # Bản Quảng Trị (provinceOnly) 1.014366, nộp ở VĂN PHÒNG ĐĂNG KÝ ĐẤT ĐAI: người đứng tên sổ ĐỔI TÊN / đổi địa chỉ
    # (sáp nhập tỉnh, xã) / đổi số giấy tờ VÀ muốn CẤP ĐỔI SỔ MỚI (thường kèm đo lại diện tích). KHÁC chỉ chỉnh lý thông
    # tin trên sổ cũ không cấp sổ mới (dang-ky-bien-dong-doi-ten-nguoi-su-dung-dat-quang-tri), KHÁC cấp đổi sổ đơn thuần
    # (cap-doi-gcn-quyen-su-dung-dat-quang-tri: sổ cũ, rách), KHÁC chuyển nhượng / tặng cho (đổi người).
    "cap-doi-gcn-va-dang-ky-bien-dong-doi-ten-quang-tri": [
        "đổi địa chỉ trên sổ đỏ do sáp nhập tỉnh và xin cấp sổ mới", "thay đổi thông tin người đứng tên và cấp đổi sổ đỏ",
        "đổi tên trên sổ đỏ đồng thời cấp đổi giấy chứng nhận mới", "sổ đỏ ghi địa chỉ cũ muốn đổi sổ mới",
        "đăng ký biến động thay đổi thông tin người sử dụng đất kèm cấp đổi giấy chứng nhận"],
    # Bản Quảng Trị (provinceOnly) 1.014365, nộp ở VĂN PHÒNG ĐĂNG KÝ ĐẤT ĐAI: TÁCH (hoặc hợp) thửa VÀ CÙNG LÚC bán / cho
    # / để thừa kế phần đất tách ra cho người khác (có hợp đồng công chứng, bên nhận làm Đơn Mẫu 18). KHÁC chỉ tách / hợp
    # thửa không sang tên (tach-thua-hop-thua-dat-quang-tri), KHÁC chuyển nhượng nguyên thửa không tách
    # (dang-ky-bien-dong-chuyen-nhuong-thua-ke-tang-cho-quang-tri).
    "tach-thua-hop-thua-dong-thoi-chuyen-quyen-su-dung-dat-quang-tri": [
        "tách một phần đất để bán cho người khác", "tách thửa đồng thời chuyển nhượng quyền sử dụng đất",
        "cắt một nửa mảnh đất sang tên cho người mua", "tách sổ đỏ để tặng cho con một phần đất",
        "tách thửa và sang tên phần đất đã bán theo hợp đồng công chứng"],
    "dang-ky-bien-dong-thoa-thuan-thanh-vien-ho-gia-dinh-quang-tri": [
        "hộ gia đình thỏa thuận chia tài sản chung là đất", "mẹ và các con chia lại sổ đỏ đứng tên hộ",
        "vợ chồng thỏa thuận chia quyền sử dụng đất", "nhận đất theo bản án của tòa án",
        "nhận đất do ngân hàng xử lý tài sản thế chấp"],
    "dang-ky-cap-gcn-dien-tich-tang-them-thay-doi-ranh-gioi-quang-tri": ["mua thêm một phần đất nhà bên nhập vào thửa của mình",
                                                                        "diện tích đất tăng thêm so với sổ đỏ",
                                                                        "phần đất tăng thêm chưa có sổ xin cấp chung",
                                                                        "đăng ký diện tích tăng thêm do thay đổi ranh giới",
                                                                        "nhận chuyển nhượng một phần thửa liền kề hợp vào "
                                                                        "thửa đã có sổ"],
    "chap-thuan-chu-truong-dau-tu-ubnd-tinh-quang-tri": ["xin chấp thuận chủ trương đầu tư dự án",
                                                         "nhà đầu tư đề xuất dự án xin ủy ban tỉnh chấp thuận",
                                                         "xin chủ trương đầu tư xây xưởng sản xuất",
                                                         "chấp thuận chủ trương đầu tư đồng thời chấp thuận nhà đầu tư",
                                                         "nộp hồ sơ dự án đầu tư ở sở tài chính quảng trị"],
    # Bản Quảng Trị 1.009759: dự án ĐÃ được chấp thuận chủ trương, nay xin ĐIỀU CHỈNH (vốn, quy mô, tiến độ, chuyển nhượng,
    # góp vốn, hợp tác kinh doanh, theo bản án) — nộp Ban quản lý khu kinh tế. KHÁC thẻ chấp thuận chủ trương đầu tư lần
    # đầu (chap-thuan-chu-truong-dau-tu-ubnd-tinh-quang-tri: dự án mới, chưa có quyết định chủ trương).
    "dieu-chinh-du-an-dau-tu-bql-quang-tri": ["xin điều chỉnh dự án đầu tư đã được chấp thuận chủ trương",
                                              "tăng vốn đầu tư nâng công suất dự án",
                                              "chuyển nhượng một phần dự án đầu tư cho công ty khác",
                                              "giãn tiến độ dự án do chậm bàn giao đất",
                                              "điều chỉnh dự án ở ban quản lý khu kinh tế quảng trị"],
    # Bản Quảng Trị 1.009646: dự án do CHỦ TỊCH UBND TỈNH chấp thuận chủ trương, nay xin chấp thuận ĐIỀU CHỈNH chủ trương
    # (cùng hồ sơ, cùng cách nộp với 1.009759). KHÁC 1.009759 (dự án thuộc thẩm quyền Ban quản lý khu kinh tế) và 1.009645
    # (chấp thuận chủ trương lần đầu, dự án mới).
    "chap-thuan-dieu-chinh-chu-truong-dau-tu-ubnd-tinh-quang-tri": ["xin chấp thuận điều chỉnh chủ trương đầu tư",
                                                                    "dự án ủy ban tỉnh đã chấp thuận chủ trương nay xin "
                                                                    "điều chỉnh",
                                                                    "điều chỉnh quyết định chấp thuận chủ trương đầu tư của "
                                                                    "chủ tịch ủy ban tỉnh",
                                                                    "tăng vốn dự án đã có quyết định chủ trương của tỉnh"],
    # Bản Quảng Trị 1.009748: dự án MỚI xin Ban quản lý khu kinh tế chấp thuận chủ trương đầu tư (lần đầu). KHÁC 1.009645 (Chủ
    # tịch UBND tỉnh chấp thuận, nộp Sở Tài chính) và hai thẻ điều chỉnh 1.009759 / 1.009646 (dự án đã có chủ trương).
    "chap-thuan-chu-truong-dau-tu-bql-quang-tri": ["xin ban quản lý khu kinh tế chấp thuận chủ trương đầu tư",
                                                   "dự án mới trong khu kinh tế xin chủ trương đầu tư",
                                                   "chấp thuận chủ trương đầu tư đồng thời chấp thuận nhà đầu tư ở ban quản "
                                                   "lý",
                                                   "nộp hồ sơ đề xuất dự án đầu tư ở ban quản lý khu kinh tế quảng trị"],
    # Bản Quảng Trị: CÁ NHÂN xin được Nhà nước GIAO ĐẤT Ở có thu tiền, không qua đấu giá — giao lô tái định cư khi bị thu
    # hồi đất, cán bộ / giáo viên / nhân viên y tế chưa có đất ở, người thường trú chưa có đất ở. KHÁC thẻ giao / thuê /
    # chuyển mục đích (giao-thue-chuyen-muc-dich-dat-quang-tri: đổi loại đất đang dùng, thuê đất, gia hạn).
    "giao-dat-o-khong-dau-gia-quang-tri": ["xin giao đất ở tái định cư", "được bố trí lô đất tái định cư",
                                           "cán bộ chưa có đất ở xin giao đất", "xin giao đất ở không qua đấu giá",
                                           "nhận đất tái định cư sau khi bị thu hồi đất",
                                           "giao đất ở có thu tiền sử dụng đất ở quảng trị"],
    # Bản Quảng Trị: SANG TÊN sổ đỏ khi mua bán (nhận chuyển nhượng), tặng cho, thừa kế, góp vốn — KHÁC đăng ký lần đầu
    # (đất chưa có sổ) và đổi tên / thay đổi thông tin người sử dụng đất.
    "dang-ky-bien-dong-chuyen-nhuong-thua-ke-tang-cho-quang-tri": ["sang tên sổ đỏ", "mua đất xong muốn sang tên",
                                                                   "nhận chuyển nhượng quyền sử dụng đất",
                                                                   "được tặng cho đất muốn đứng tên",
                                                                   "nhận thừa kế đất đã có sổ đỏ",
                                                                   "sang tên sổ đỏ ở quảng trị"],
    # Bản Quảng Trị: trả xong nợ ngân hàng, xin XÓA ĐĂNG KÝ THẾ CHẤP (giải chấp) sổ đỏ — KHÁC đăng ký thế chấp mới.
    "xoa-dang-ky-bien-phap-bao-dam-quang-tri": ["xóa thế chấp sổ đỏ", "giải chấp sổ đỏ", "trả nợ ngân hàng xong muốn xóa thế chấp",
                                                "xóa đăng ký thế chấp quyền sử dụng đất",
                                                "xóa thế chấp sổ đỏ ở quảng trị"],
    # Bản Quảng Trị: đất nông nghiệp (đất ruộng, đất trồng lúa) HẾT THỜI HẠN, xin xác nhận lại thời hạn / tiếp tục sử dụng
    # (Đơn Mẫu 09) — KHÁC gia hạn sử dụng đất của tổ chức, chuyển mục đích sử dụng đất.
    "xac-nhan-tiep-tuc-su-dung-dat-nong-nghiep-quang-tri": ["đất ruộng hết hạn sử dụng", "xác nhận lại thời hạn sử dụng đất nông nghiệp",
                                                            "xin tiếp tục sử dụng đất nông nghiệp",
                                                            "sổ đỏ đất ruộng hết hạn muốn gia hạn",
                                                            "đơn mẫu 09 xác nhận thời hạn đất nông nghiệp",
                                                            "đất nông nghiệp hết hạn ở quảng trị"],
    # Bản Quảng Trị: sổ đỏ ghi SAI / CŨ thông tin người đứng tên (đổi số CCCD, số định danh bị hủy cấp lại, đổi tên) —
    # KHÁC đính chính GCN cấp lần đầu có sai sót (lỗi của cơ quan cấp), KHÁC chuyển nhượng / tặng cho (đổi người).
    "dang-ky-bien-dong-doi-ten-nguoi-su-dung-dat-quang-tri": ["sổ đỏ ghi số căn cước cũ muốn đổi sang số mới",
                                                              "thay đổi thông tin người đứng tên sổ đỏ",
                                                              "đổi tên trên giấy chứng nhận quyền sử dụng đất",
                                                              "số định danh bị hủy cấp số mới cần chỉnh lý sổ đỏ",
                                                              "đăng ký biến động đổi tên người sử dụng đất",
                                                              "chỉnh lý số cccd trên sổ đỏ ở quảng trị"],
    # Bản Quảng Trị: THẾ CHẤP sổ đỏ để vay ngân hàng (đăng ký mới) — KHÁC xóa đăng ký thế chấp ngay trên.
    "dang-ky-bien-phap-bao-dam-quang-tri": ["thế chấp sổ đỏ vay ngân hàng", "đăng ký thế chấp quyền sử dụng đất",
                                            "đăng ký biện pháp bảo đảm bằng quyền sử dụng đất",
                                            "thế chấp sổ đỏ ở quảng trị"],
    # 1.000703 (Bộ Xây dựng, Sở Xây dựng): đơn vị (doanh nghiệp, HTX, hộ kinh doanh) xin GIẤY PHÉP kinh doanh vận tải
    # bằng xe ô tô — KHÁC cấp phù hiệu cho từng xe (cap-cap-lai-phu-hieu-xe-kinh-doanh-van-tai).
    "cap-giay-phep-kinh-doanh-van-tai-bang-xe-o-to": ["xin giấy phép kinh doanh vận tải", "giấy phép kinh doanh vận tải "
                                                      "bằng xe ô tô", "mở hộ kinh doanh vận tải hàng hóa xin giấy phép",
                                                      "công ty vận tải xin giấy phép kinh doanh",
                                                      "cấp mới giấy phép kinh doanh vận tải"],
    # Bản Khánh Hòa (provinceOnly) 1.011443: đã trả xong nợ, xin XÓA thế chấp (giải chấp) sổ đỏ — KHÁC đăng ký thế chấp mới
    # ngay dưới.
    "xoa-dang-ky-bien-phap-bao-dam-khanh-hoa": ["xóa thế chấp sổ đỏ", "giải chấp sổ đỏ",
                                                "trả nợ ngân hàng xong muốn xóa thế chấp",
                                                "xóa đăng ký biện pháp bảo đảm bằng quyền sử dụng đất",
                                                "giải chấp sổ đỏ ở khánh hòa"],
    # Bản Khánh Hòa (provinceOnly) 1.011441: THẾ CHẤP sổ đỏ để vay ngân hàng (đăng ký mới) — KHÁC đăng ký tài sản gắn liền
    # với đất (ghi thêm nhà lên sổ) và các thủ tục sang tên, cấp đổi sổ Khánh Hòa.
    "dang-ky-bien-phap-bao-dam-khanh-hoa": ["thế chấp sổ đỏ vay ngân hàng", "đăng ký thế chấp quyền sử dụng đất",
                                            "đăng ký biện pháp bảo đảm bằng quyền sử dụng đất",
                                            "thế chấp sổ đỏ ở khánh hòa"],
    # Bản Khánh Hòa (provinceOnly) 1.011442: sổ đỏ ĐANG thế chấp, chỉ đổi NỘI DUNG đã đăng ký (ngân hàng nhận thế chấp đổi
    # tên / phòng giao dịch, sửa đổi hợp đồng thế chấp) — KHÁC đăng ký thế chấp mới và xóa thế chấp (giải chấp) ngay trên.
    "dang-ky-thay-doi-bien-phap-bao-dam-khanh-hoa": ["đăng ký thay đổi biện pháp bảo đảm",
                                                     "thay đổi nội dung thế chấp sổ đỏ",
                                                     "ngân hàng đổi tên bên nhận thế chấp",
                                                     "sửa đổi hợp đồng thế chấp đất",
                                                     "đổi phòng giao dịch nhận thế chấp ở khánh hòa"],
    # Bản Khánh Hòa (provinceOnly) 1.117032 (trước 1.012784, đổi 14/12/2026): chia một thửa thành nhiều thửa (chia sổ đỏ cho con) hoặc gộp các thửa liền kề
    # — KHÁC cấp đổi GCN (đổi sổ cũ sang sổ mới, cùng thửa), KHÁC đăng ký biến động chuyển nhượng / tặng cho (đổi người).
    "tach-thua-hop-thua-dat-khanh-hoa": ["tách thửa đất", "hợp thửa đất", "chia sổ đỏ cho các con",
                                         "tách sổ đỏ thành nhiều sổ", "gộp hai thửa đất thành một sổ",
                                         "đơn đề nghị tách thửa mẫu 21", "tách thửa đất ở khánh hòa"],
    # Bản Quảng Trị (provinceOnly) 1.011442: sổ đỏ ĐANG thế chấp, chỉ đổi NỘI DUNG đã đăng ký (ngân hàng nhận thế chấp đổi
    # tên / chi nhánh quản lý, sửa đổi hợp đồng thế chấp, bổ sung hoặc rút bớt tài sản) — KHÁC đăng ký thế chấp mới, KHÁC
    # xóa thế chấp (giải chấp) ngay trên.
    "dang-ky-thay-doi-bien-phap-bao-dam-quang-tri": ["đăng ký thay đổi biện pháp bảo đảm", "thay đổi nội dung thế chấp sổ đỏ",
                                                     "ngân hàng đổi tên bên nhận thế chấp", "sửa đổi hợp đồng thế chấp đất",
                                                     "bổ sung, rút bớt tài sản thế chấp",
                                                     "đăng ký thay đổi thế chấp sổ đỏ ở quảng trị"],
    # Bản Quảng Trị (provinceOnly) 1.012784: CHIA một thửa thành nhiều thửa / GỘP thửa liền kề của CHÍNH chủ đất — KHÁC
    # đăng ký biến động (mua bán, tặng cho sang tên người khác), đổi tên người sử dụng đất, cấp đổi sổ.
    "tach-thua-hop-thua-dat-quang-tri": ["tách thửa đất", "hợp thửa đất", "chia sổ đỏ cho các con",
                                         "tách sổ đỏ thành nhiều sổ", "gộp hai thửa đất thành một sổ",
                                         "đơn đề nghị tách thửa mẫu 21", "tách thửa đất ở quảng trị"],
    # Bản Quảng Trị (provinceOnly) 1.012783: đổi sổ đỏ CŨ sang sổ MỚI (sổ rách, nhòe, sổ ghi CMND cũ muốn cấp sổ mới ghi
    # căn cước) — KHÁC đăng ký biến động đổi tên / thay đổi thông tin (chỉnh lý trên sổ cũ, không cấp sổ mới), KHÁC đính
    # chính GCN (lỗi của cơ quan cấp), KHÁC cấp lại sổ bị mất.
    "cap-doi-gcn-quyen-su-dung-dat-quang-tri": ["cấp đổi sổ đỏ", "đổi sổ đỏ cũ sang sổ mới",
                                                "sổ đỏ bị rách, nhòe, hư hỏng", "sổ đỏ ghi chứng minh thư cũ muốn cấp "
                                                "sổ mới ghi căn cước", "cấp đổi giấy chứng nhận quyền sử dụng đất",
                                                "cấp đổi sổ đỏ ở quảng trị"],
    # Bản Quảng Trị (provinceOnly) 1.117058, nộp ở VĂN PHÒNG ĐĂNG KÝ ĐẤT ĐAI: đã ĐO ĐẠC LẠI thửa đất (có mảnh trích đo), kích
    # thước cạnh / diện tích khác sổ nhưng RANH GIỚI KHÔNG ĐỔI, xin cấp đổi sổ mới theo số đo mới (Đơn Mẫu 16). KHÁC cấp đổi
    # sổ cũ / rách / ghi CMND cũ (cap-doi-gcn-quyen-su-dung-dat-quang-tri), KHÁC diện tích tăng thêm do thay đổi ranh giới
    # (dang-ky-cap-gcn-dien-tich-tang-them-thay-doi-ranh-gioi-quang-tri), KHÁC tách / hợp thửa.
    "cap-doi-gcn-do-dac-lai-quang-tri": ["đo đạc lại đất muốn cấp đổi sổ đỏ theo diện tích mới",
                                         "diện tích đo thực tế khác sổ đỏ, ranh giới không thay đổi",
                                         "cấp đổi giấy chứng nhận theo mảnh trích đo mới",
                                         "đo lại kích thước các cạnh thửa đất và đổi sổ mới",
                                         "sổ đỏ ghi sai diện tích so với đo đạc, xin cấp sổ mới"],
    # Bản Quảng Trị (provinceOnly) 1.012790: GIỮ sổ cũ, chỉ sửa thông tin trên sổ đã THAY ĐỔI / ghi sai (CMND sang CCCD,
    # địa chỉ sau sắp xếp, sai nguồn gốc sử dụng đất trên mã QR) — KHÁC 1.012796 (sổ ghi sai ngay từ lúc cấp lần đầu), KHÁC
    # cấp đổi (đổi sang sổ mới), KHÁC đăng ký biến động sang tên người khác.
    "dinh-chinh-gcn-da-cap-quang-tri": ["đính chính giấy chứng nhận đã cấp", "sửa thông tin sai trên sổ đỏ",
                                        "cập nhật số căn cước thay chứng minh thư trên sổ đỏ",
                                        "sổ đỏ ghi sai nguồn gốc sử dụng đất", "thông tin trên mã QR sổ đỏ bị sai",
                                        "đính chính sổ đỏ ở quảng trị"],
    # Bản Quảng Trị (provinceOnly) 1.013992: ĐÃ có sổ, đổi loại đất thuộc diện KHÔNG phải xin phép (vd đất ở sang đất
    # thương mại, dịch vụ) — chỉ đăng ký biến động bằng Đơn Mẫu 18, người sử dụng đất hay là tổ chức (ngân hàng, công ty) cử
    # người nộp theo giấy giới thiệu. KHÁC 1.013949 (xin phép chuyển mục đích, vd đất vườn sang đất ở; xin giao, thuê đất).
    "dang-ky-bien-dong-chuyen-muc-dich-sdd-khong-xin-phep-quang-tri": [
        "chuyển mục đích sử dụng đất không phải xin phép", "đăng ký chuyển đất ở sang đất thương mại dịch vụ",
        "đăng ký biến động chuyển mục đích sử dụng đất", "ngân hàng, công ty đăng ký đổi mục đích đất trên sổ",
        "chuyển mục đích không cần xin phép ở quảng trị"],
    "cap-doi-gcn-ninh-binh": ["cấp đổi sổ đỏ", "đổi sổ đỏ cũ sang sổ mới", "sổ đỏ bị rách, nhòe, hư hỏng",
                              "đổi lại sổ mới", "cấp đổi giấy chứng nhận quyền sử dụng đất",
                              "cấp đổi sổ đỏ ở ninh bình"],
    "dang-ky-bien-dong-dat-dai-ninh-binh": [
        "sang tên sổ đỏ khi mua bán đất", "chuyển nhượng quyền sử dụng đất", "nhận thừa kế đất đai",
        "bố mẹ tặng cho đất cho con", "góp vốn bằng quyền sử dụng đất",
        "đăng ký biến động chuyển nhượng, thừa kế, tặng cho ở ninh bình"],
    "dinh-chinh-da-cap-ninh-binh": [
        "đính chính giấy chứng nhận đã cấp", "sửa thông tin sai trên sổ đỏ",
        "cập nhật số căn cước thay chứng minh thư trên sổ đỏ", "sổ đỏ ghi địa chỉ cũ trước sắp xếp",
        "đính chính sổ đỏ ở ninh bình"],
    "dinh-chinh-gcn-da-cap-ninh-binh": [
        "sổ đỏ ghi sai năm sinh so với giấy khai sinh", "sổ đỏ cấp lần đầu bị ghi sai thông tin",
        "đính chính giấy chứng nhận đã cấp lần đầu có sai sót", "sổ đỏ in sai tên người sử dụng đất",
        "đính chính sổ đỏ ghi sai ở ninh bình"],
    # Bản Ninh Bình (provinceOnly) 1.012784: CHIA một thửa thành nhiều thửa / GỘP thửa liền kề của CHÍNH chủ đất — KHÁC
    # đăng ký biến động (mua bán, tặng cho sang tên người khác) và cấp đổi sổ (đổi sổ cũ, thửa giữ nguyên).
    "tach-thua-hop-thua-dat-ninh-binh": ["tách thửa đất", "hợp thửa đất", "chia sổ đỏ cho các con",
                                         "tách sổ đỏ thành nhiều sổ", "gộp hai thửa đất thành một sổ",
                                         "tách thửa đất ở ninh bình"],
    # Bản Lâm Đồng (provinceOnly): đất CHƯA có sổ, xin cấp lần đầu — KHÁC thẻ diện tích tăng thêm ngay dưới (đã có sổ,
    # chỉ xin cấp cho phần đất tăng thêm do ranh giới thay đổi).
    "dang-ky-dat-dai-lan-dau-lam-dong": ["làm sổ đỏ lần đầu", "đất chưa có sổ đỏ muốn xin cấp sổ",
                                         "cấp giấy chứng nhận quyền sử dụng đất lần đầu",
                                         "đăng ký đất đai lần đầu", "cấp sổ đỏ lần đầu ở lâm đồng"],
    # Bản Lâm Đồng (provinceOnly): ĐÃ có sổ nhưng đo lại thấy đất rộng hơn do ranh giới thay đổi, xin cấp sổ cho phần
    # tăng thêm / cả thửa đang dùng — KHÁC đăng ký lần đầu (chưa có sổ) và tách/hợp thửa.
    "dang-ky-dien-tich-tang-them-lam-dong": ["đo lại đất rộng hơn trên sổ đỏ", "diện tích đất tăng thêm so với sổ",
                                             "xin cấp sổ cho phần đất tăng thêm", "ranh giới thửa đất thay đổi",
                                             "cấp giấy chứng nhận cho toàn bộ diện tích đất đang sử dụng",
                                             "đăng ký diện tích tăng thêm ở lâm đồng"],
    # Bản Lâm Đồng (provinceOnly) 1.116366: xin GIAO đất / THUÊ đất / cho phép CHUYỂN MỤC ĐÍCH (vd đất vườn lên đất ở) /
    # giao rừng, thuê rừng / gia hạn đất hết hạn — KHÁC đăng ký lần đầu (chưa có sổ) và diện tích tăng thêm (đo lại rộng hơn).
    "giao-thue-dat-giao-rung-gia-han-su-dung-dat": ["chuyển mục đích sử dụng đất", "chuyển đất vườn lên đất ở",
                                                    "xin chuyển đất trồng cây lâu năm sang đất ở", "xin giao đất",
                                                    "xin thuê đất", "gia hạn sử dụng đất hết thời hạn",
                                                    "giao đất giao rừng, thuê đất thuê rừng",
                                                    "chuyển mục đích sử dụng đất ở lâm đồng"],
    # Bản Lâm Đồng (provinceOnly) 1.115148: đất ĐÃ được giao / chuyển mục đích, nay xin cơ quan TÍNH hoặc TÍNH LẠI số
    # tiền sử dụng đất phải nộp (NĐ 50/2026) — KHÁC xin giao đất / chuyển mục đích (1.116366) và miễn giảm tiền thuê đất.
    "tinh-tien-su-dung-dat-nd-50-2026-lam-dong": ["tính lại tiền sử dụng đất", "xin tính tiền sử dụng đất",
                                                  "tiền sử dụng đất tính sai muốn tính lại",
                                                  "đề nghị tính lại tiền sử dụng đất theo nghị định 50",
                                                  "tính tiền sử dụng đất ở lâm đồng"],
    # Bản Khánh Hòa (provinceOnly) 1.115148: cùng nghiệp vụ bản Lâm Đồng ngay trên — một tài khoản không thấy cả hai.
    "tinh-tien-su-dung-dat-nd-50-2026-khanh-hoa": ["tính lại tiền sử dụng đất", "xin tính tiền sử dụng đất",
                                                   "tiền sử dụng đất tính sai muốn tính lại",
                                                   "đề nghị tính lại tiền sử dụng đất theo nghị định 50",
                                                   "tính tiền sử dụng đất ở khánh hòa"],
    # Bản Quảng Trị (provinceOnly) 1.115148: cùng nghiệp vụ hai bản ngay trên — một tài khoản không thấy hai bản cùng lúc.
    "tinh-tien-su-dung-dat-nd-50-2026-quang-tri": ["tính lại tiền sử dụng đất", "xin tính tiền sử dụng đất",
                                                   "tiền sử dụng đất tính sai muốn tính lại",
                                                   "đề nghị tính lại tiền sử dụng đất theo nghị định 50",
                                                   "tính tiền sử dụng đất ở quảng trị"],
    # Bản Bắc Ninh (provinceOnly) 1.115148: cùng nghiệp vụ các bản ngay trên — một tài khoản không thấy hai bản cùng lúc.
    "tinh-tien-su-dung-dat-nd-50-2026-bac-ninh": ["tính lại tiền sử dụng đất", "xin tính tiền sử dụng đất",
                                                  "tiền sử dụng đất tính sai muốn tính lại",
                                                  "đề nghị tính lại tiền sử dụng đất theo nghị định 50",
                                                  "tính tiền sử dụng đất ở bắc ninh"],
    # Bản Khánh Hòa (provinceOnly) 1.013314: xin UBND xã XÁC NHẬN chỗ ở thuê / mượn / ở nhờ hợp pháp, đủ diện tích để
    # sau đó đăng ký thường trú (Tờ khai Mẫu 02) — KHÁC chính thủ tục đăng ký thường trú / tạm trú của Bộ Công an.
    "xac-nhan-dieu-kien-dien-tich-nha-o-dang-ky-thuong-tru-khanh-hoa": [
        "xác nhận chỗ ở hợp pháp", "xin xác nhận nhà thuê đủ diện tích để nhập hộ khẩu",
        "ở nhờ nhà người quen muốn xác nhận để đăng ký thường trú", "xác nhận diện tích nhà ở tối thiểu",
        "tờ khai mẫu 02 xác nhận chỗ ở", "xác nhận chỗ ở hợp pháp ở khánh hòa"],
    # Bản Quảng Trị (provinceOnly) 1.013314: cùng nghiệp vụ bản Khánh Hòa ngay trên — một tài khoản không thấy cả hai bản.
    "xac-nhan-dieu-kien-dien-tich-nha-o-dang-ky-thuong-tru-quang-tri": [
        "xác nhận chỗ ở hợp pháp", "xin xác nhận nhà thuê đủ diện tích để nhập hộ khẩu",
        "ở nhờ nhà người quen muốn xác nhận để đăng ký thường trú", "xác nhận diện tích nhà ở tối thiểu",
        "tờ khai mẫu 02 xác nhận chỗ ở", "xác nhận chỗ ở hợp pháp ở quảng trị"],
    "dang-ky-dat-dai-lan-dau-bac-ninh": ["làm sổ đỏ lần đầu", "đất chưa có sổ đỏ muốn xin cấp sổ",
                                         "cấp giấy chứng nhận quyền sử dụng đất lần đầu",
                                         "đăng ký đất đai lần đầu", "xin cấp sổ đỏ cho đất ông bà để lại",
                                         "cấp sổ đỏ lần đầu ở bắc ninh"],
    "thu-hoi-gcn-cap-sai-bac-ninh": ["thu hồi sổ đỏ cấp sai", "sổ đỏ cấp lần đầu không đúng quy định",
                                     "đề nghị thu hồi giấy chứng nhận và cấp lại",
                                     "gia đình họp phát hiện sổ đỏ cấp sai",
                                     "thu hồi sổ đỏ cấp sai ở bắc ninh"],
    "dinh-chinh-sai-sot-bac-ninh": ["đính chính giấy chứng nhận cấp lần đầu có sai sót",
                                    "sổ đỏ mới cấp lần đầu bị ghi sai", "sổ đỏ cấp lần đầu sai tên, sai diện tích",
                                    "sửa sai sót trên sổ đỏ cấp lần đầu ở bắc ninh"],
    "giao-thue-chuyen-muc-dich-dat-bac-ninh": ["chuyển mục đích sử dụng đất", "chuyển đất vườn lên đất ở",
                                               "chuyển đất nông nghiệp sang đất ở", "xin thuê đất",
                                               "xin giao đất", "gia hạn sử dụng đất khi hết hạn",
                                               "chuyển mục đích sử dụng đất ở bắc ninh"],
    # Mã cũ 1.013831: cùng nghiệp vụ với dang-ky-bien-dong-dat-dai-bac-ninh (1.115468, phạm vi rộng hơn, kể
    # cả cho thuê / cho thuê lại) → chỉ gọi theo MÃ hoặc "thủ tục cũ"; nói tên trơn thì về 1.115468.
    "dang-ky-bien-dong-chuyen-nhuong-bac-ninh": ["đăng ký biến động chuyển nhượng mã 1.013831",
                                                 "thủ tục 1.013831", "mã 1013831",
                                                 "đăng ký biến động thừa kế, tặng cho, góp vốn theo thủ tục cũ"],
    # Chế độ RIÊNG của Bắc Ninh (NQ 103/2025/NQ-HĐND) cho người 70–dưới 75 tuổi hoặc đảng viên huy hiệu
    # 40 năm tuổi đảng. Chỉ nhận cụm có mốc tuổi 70–75, huy hiệu đảng hoặc Bắc Ninh; "trợ cấp người
    # cao tuổi" trơn vẫn để LLM đọc cả câu (hưu trí xã hội / trợ cấp xã hội hàng tháng cũng nhận).
    "ho-tro-nguoi-cao-tuoi-bac-ninh": ["hỗ trợ người cao tuổi từ 70 đến dưới 75 tuổi",
                                       "người già 70 tuổi chưa có lương hưu xin hỗ trợ",
                                       "đảng viên huy hiệu 40 năm tuổi đảng xin hỗ trợ",
                                       "hỗ trợ đảng viên cao tuổi không có lương hưu",
                                       "hỗ trợ người cao tuổi ở bắc ninh"],
    # Chế độ RIÊNG của Bắc Ninh cho người mất được HỎA TÁNG / ĐIỆN TÁNG. Chỉ nhận cụm có "hỏa táng" /
    # "điện táng"; "mai táng" / "chôn cất" trơn vẫn thuộc hai thủ tục mai táng (theo nhóm đối tượng).
    "ho-tro-chi-phi-hoa-tang-bac-ninh": ["hỗ trợ chi phí hỏa táng",
                                         "xin tiền hỗ trợ hỏa táng cho người nhà mới mất",
                                         "hỗ trợ chi phí điện táng",
                                         "hỗ trợ hỏa táng ở bắc ninh"],
    # Bản Bắc Ninh (1.014632, Mẫu 02 xác nhận điều kiện nhà ở). Account Bắc Ninh thấy cả bản Bộ Xây dựng
    # "cho-thue-thue-mua-nha-o-xa-hoi" → SYSTEM có quy tắc phân biệt hai thủ tục nhà ở xã hội.
    "dang-ky-nha-o-xa-hoi-bac-ninh": ["đăng ký mua nhà ở xã hội", "đăng ký thuê nhà ở xã hội ở bắc ninh",
                                      "xin giấy xác nhận điều kiện nhà ở để mua nhà xã hội",
                                      "vay vốn tự xây hoặc sửa chữa nhà ở theo chính sách nhà ở xã hội",
                                      "đăng ký nhà ở xã hội ở bắc ninh"],
    "dang-ky-nha-o-xa-hoi-tuyen-quang": ["đăng ký mua nhà ở xã hội ở tuyên quang",
                                         "đăng ký thuê mua nhà ở xã hội tại tuyên quang",
                                         "xin giấy xác nhận điều kiện nhà ở ở tuyên quang",
                                         "vay vốn tự xây hoặc sửa chữa nhà ở xã hội ở tuyên quang",
                                         "đăng ký nhà ở xã hội tuyên quang"],
    # "Đăng ký lại" = sổ hộ tịch GỐC ở cơ quan đã mất/hư hỏng; sổ còn mà chỉ cần bản sao là trích lục.
    "khai-sinh-dang-ky-lai": ["đăng ký lại khai sinh", "mất giấy khai sinh muốn làm lại", "làm lại giấy khai sinh",
                              "khai sinh lại vì sổ hộ tịch gốc bị mất",
                              "đã đăng ký khai sinh trước đây nhưng cơ quan không còn lưu sổ",
                              "làm lại khai sinh do cả bản chính lẫn sổ gốc đều mất"],
    # CHƯA TỪNG đăng ký khai sinh nhưng đã có giấy tờ cá nhân; từng đăng ký mà mất sổ gốc là đăng ký lại.
    "khai-sinh-da-co-ho-so": ["khai sinh cho người đã có căn cước nhưng chưa có giấy khai sinh",
                              "chưa từng đăng ký khai sinh nhưng đã có học bạ, bằng cấp, CCCD",
                              "người lớn chưa có giấy khai sinh, đã có hồ sơ giấy tờ cá nhân"],
    "khai-tu-dang-ky-lai": ["đăng ký lại khai tử", "làm lại khai tử do sổ hộ tịch gốc bị mất",
                            "đã khai tử trước đây nhưng sổ hộ tịch bị mất, hư hỏng"],
    # Người chết là NGƯỜI NƯỚC NGOÀI (hoặc chết ở nước ngoài). Người Việt Nam mất trong nước → "khai-tu" thường.
    "khai-tu-nuoc-ngoai": ["khai tử có yếu tố nước ngoài", "khai tử cho người nước ngoài mất ở Việt Nam",
                           "làm giấy khai tử cho chồng người Trung Quốc", "người nước ngoài chết cần đăng ký khai tử",
                           "khai tử cho người thân mất ở nước ngoài"],
    # Sửa / bổ sung giấy hộ tịch có YẾU TỐ NƯỚC NGOÀI (người nước ngoài, giấy đăng ký ở cơ quan đại diện, đã nhận cha
    # mẹ con có yếu tố nước ngoài). Hộ tịch trong nước thuần → "thay-doi-cai-chinh-ho-tich".
    "thay-doi-cai-chinh-ho-tich-nuoc-ngoai": ["cải chính hộ tịch có yếu tố nước ngoài",
                                              "thay đổi, bổ sung thông tin hộ tịch có yếu tố nước ngoài",
                                              "bổ sung tên cha người nước ngoài vào giấy khai sinh của con",
                                              "sửa giấy khai sinh cho con lai, cha mẹ là người nước ngoài"],
    # Cán bộ hộ tịch đến tận nhà / thôn để khai tử (người già yếu, vùng xa). Tự đi lên UBND khai tử → "khai-tu" thường.
    "khai-tu-luu-dong": ["khai tử lưu động", "đăng ký khai tử lưu động", "cán bộ xuống tận nhà làm khai tử",
                         "nhà ở xa, già yếu không lên xã khai tử được", "khai tử tại nhà cho bố mất từ lâu"],
    # Phiếu lý lịch tư pháp (xác nhận có / không có án tích) nộp ở Công an tỉnh — không phải trích lục hộ tịch,
    # không phải xác nhận tình trạng hôn nhân.
    "cap-phieu-ly-lich-tu-phap-cong-an-cap-tinh": ["lý lịch tư pháp", "xin phiếu lý lịch tư pháp",
                                                   "làm lý lịch tư pháp số 1", "xin giấy xác nhận không có tiền án",
                                                   "lý lịch tư pháp để đi xuất khẩu lao động",
                                                   "làm lý lịch tư pháp cho con"],
    # ── Cổng Bộ Xây dựng (luồng chung "xay-dung") ──
    "dieu-chinh-giay-phep-xay-dung": ["điều chỉnh giấy phép xây dựng", "sửa giấy phép xây dựng",
                                      "thay đổi thiết kế đã được cấp phép",
                                      "xin điều chỉnh giấy phép xây nhà"],
    "sua-chua-cai-tao-gpxd-nha-o-rieng-le": ["xin phép sửa nhà", "giấy phép sửa chữa cải tạo nhà ở",
                                             "cải tạo nhà ở", "xin phép cơi nới nhà"],
    # Cùng thủ tục 1.013229, nhánh công trình cấp III, cấp IV (không phải nhà ở riêng lẻ).
    "sua-chua-cai-tao-gpxd-cong-trinh": ["giấy phép sửa chữa công trình", "cải tạo công trình cấp III, cấp IV",
                                         "xin phép sửa chữa nhà xưởng, cửa hàng, trụ sở",
                                         "cải tạo công trình tín ngưỡng, tôn giáo, tượng đài"],
    "cung-cap-thong-tin-quy-hoach": ["cung cấp thông tin quy hoạch", "xem quy hoạch đất",
                                     "tra cứu quy hoạch thửa đất", "đất có dính quy hoạch không",
                                     "xin thông tin quy hoạch"],
    "cap-phep-long-duong-via-he": ["xin phép sử dụng vỉa hè", "sử dụng tạm lòng đường",
                                   "giấy phép dùng vỉa hè", "xin phép tổ chức sự kiện trên vỉa hè",
                                   "tập kết vật liệu trên vỉa hè"],
    "cap-giay-phep-lien-van-viet-lao": ["giấy phép liên vận Lào", "xin giấy phép cho xe đi Lào",
                                        "cấp lại giấy phép liên vận Việt Lào",
                                        "xe ô tô sang Lào"],
    # Liên vận BA nước, xe đi CAMPUCHIA (hoặc Lào + Campuchia). KHÁC "cap-giay-phep-lien-van-viet-lao" ngay trên: chỉ
    # khi có nhắc Campuchia.
    "cap-giay-phep-lien-van-viet-lao-campuchia": ["giấy phép liên vận Campuchia", "xin giấy phép cho xe đi Campuchia",
                                                  "giấy phép liên vận Việt Nam Lào Campuchia",
                                                  "cấp lại giấy phép liên vận Campuchia", "xe công ty sang Campuchia"],
    # Cây xanh đô thị (chặt hạ / di dời). KHÁC cấp phép xây dựng và khác dùng tạm lòng đường, vỉa hè:
    # chỉ nhận cụm có "cây".
    "cap-giay-phep-chat-ha-cay-xanh": ["xin phép chặt cây xanh", "chặt hạ cây trước nhà",
                                       "di dời cây xanh", "dịch chuyển cây xanh",
                                       "cây trên vỉa hè sắp đổ muốn chặt",
                                       "giấy phép chặt hạ cây xanh đô thị"],
    # Mở lối ra vào TẠM từ công trường/dự án vào đường đang khai thác. KHÁC dùng tạm lòng đường, vỉa hè
    # ("cap-phep-long-duong-via-he"): ở đây là nút giao đấu nối vào đường, không phải chiếm lòng đường.
    "chap-thuan-dau-noi-tam": ["chấp thuận đấu nối tạm", "xin đấu nối tạm vào quốc lộ",
                               "mở đường tạm từ công trường ra đường chính",
                               "đấu nối tạm vào đường bộ đang khai thác",
                               "xin vị trí đấu nối tạm cho xe công trình"],
    # Xin phép THI CÔNG công trình (ống nước, cáp, đường dây…) trên / dưới / dọc đường bộ đang khai thác. KHÁC
    # "chap-thuan-dau-noi-tam" (xin mở lối ra vào tạm nối vào đường) — chỉ nhận cụm có "thi công" / "đặt ống,
    # cáp" / "lắp lên cầu".
    "cap-giay-phep-thi-cong-cong-trinh-tren-duong-bo-dang-khai-thac": ["xin giấy phép thi công trên quốc lộ", "cấp phép thi công công trình trên đường bộ",
        "xin phép đặt ống nước băng qua quốc lộ", "khoan ngầm ống qua đường quốc lộ",
        "xin phép lắp đường ống lên cầu", "xin phép kéo cáp dọc quốc lộ"],
    # Xe LÀO đã vào Việt Nam, xin ở thêm. KHÁC "cap-giay-phep-lien-van-viet-lao" (xin giấy phép liên vận để
    # đi lại hai nước) — chỉ nhận cụm có "gia hạn" / "ở lại".
    "gia-han-luu-hanh-phuong-tien-lao": ["gia hạn lưu hành xe Lào", "xe Lào hết hạn ở Việt Nam",
                                         "xin gia hạn cho xe Lào ở lại Việt Nam",
                                         "xe biển Lào bị hỏng cần ở lại sửa"],
    # Phương tiện THỦY nội địa (tàu, thuyền, sà lan) đổi CHỦ, cùng cơ quan đăng ký. KHÁC đăng ký tàu cá
    # ("cap-gcn-dang-ky-tau-ca", Bộ NN&MT) và không phải xe ô tô, xe máy.
    "dang-ky-lai-phuong-tien-chuyen-quyen-so-huu-khong-doi-co-quan": [
        "sang tên tàu thuyền", "mua lại sà lan cần đăng ký lại",
        "đăng ký lại phương tiện thủy nội địa", "chuyển quyền sở hữu phương tiện thủy",
        "đổi chủ tàu chở hàng đường sông",
    ],
    # XÓA đăng ký phương tiện THỦY nội địa (đã bán, hư hỏng, không dùng). KHÁC đăng ký lại khi đổi chủ ngay trên và
    # xóa đăng ký tàu cá ("xoa-dang-ky-tau-ca", Bộ NN&MT).
    "xoa-dang-ky-phuong-tien-thuy": [
        "xóa đăng ký phương tiện thủy nội địa", "xóa đăng ký tàu thuyền chở hàng",
        "sà lan hỏng không dùng nữa xin xóa đăng ký", "đã bán thuyền xin xóa tên đăng ký",
    ],
    # Đăng ký LẦN ĐẦU phương tiện THỦY nội địa mới đóng / mới mua, CHƯA khai thác (1.004088). KHÁC đăng ký lại khi đổi
    # chủ (phương tiện đã có đăng ký), xóa đăng ký ngay trên và đăng ký tàu cá ("cap-gcn-dang-ky-tau-ca", Bộ NN&MT).
    "dang-ky-phuong-tien-lan-dau-chua-khai-thac": [
        "đăng ký thuyền máy mới đóng", "đăng ký lần đầu phương tiện thủy nội địa",
        "mới mua thuyền chở hàng chưa có đăng ký", "xin cấp giấy đăng ký cho tàu mới đóng chưa hoạt động",
    ],
    # DOANH NGHIỆP đăng ký chương trình khuyến mại MAY RỦI (bốc thăm, quay số, cào trúng thưởng) trong 01 tỉnh với
    # Sở Công Thương. KHÁC "thong-bao-sua-doi-bo-sung-noi-dung-chuong-trinh-khuyen-mai" (sửa chương trình đã đăng ký).
    "dang-ky-khuyen-mai-may-rui-mot-tinh": [
        "đăng ký khuyến mại may rủi", "đăng ký chương trình bốc thăm trúng thưởng",
        "công ty tổ chức quay số trúng thưởng cho khách", "đăng ký khuyến mại cào trúng thưởng với Sở Công Thương",
    ],
    # 1.116659 (Sở Công Thương): DOANH NGHIỆP xin CẤP LẠI giấy phép khai thác khoáng sản (mỏ đá, cát, sỏi…) đã hết hạn
    # mà còn trữ lượng. KHÁC "đăng ký biến động … chuyển quyền khai thác khoáng sản" (thủ tục đất đai).
    "cap-lai-giay-phep-khai-thac-khoang-san": [
        "cấp lại giấy phép khai thác khoáng sản", "giấy phép khai thác mỏ đá hết hạn xin cấp lại",
        "công ty xin tiếp tục khai thác mỏ còn trữ lượng", "gia hạn khai thác mỏ đá vôi với Sở Công Thương",
    ],
    # Xin chứng chỉ hành nghề MÔI GIỚI bất động sản (đăng ký thi sát hạch). Cụm "môi giới" là dấu hiệu riêng.
    "cap-moi-chung-chi-hanh-nghe-moi-gioi-bat-dong-san": [
        "xin chứng chỉ môi giới bất động sản", "đăng ký thi chứng chỉ môi giới nhà đất",
        "làm môi giới bất động sản cần chứng chỉ gì", "cấp chứng chỉ hành nghề môi giới bất động sản",
    ],
    # 1.013237 (Bộ Xây dựng, Sở Xây dựng): chứng chỉ hành nghề HOẠT ĐỘNG XÂY DỰNG của cá nhân (giám sát, thiết kế, khảo
    # sát, định giá…), cả cấp mới lẫn cấp lại khi hư hỏng / mất — KHÁC môi giới bất động sản ngay trên, KHÁC giấy phép xây
    # dựng nhà (cap-giay-phep-xay-dung-*).
    "cap-moi-chung-chi-hanh-nghe-xay-dung": [
        "xin chứng chỉ hành nghề xây dựng", "cấp chứng chỉ hành nghề giám sát thi công xây dựng",
        "làm chứng chỉ hành nghề thiết kế xây dựng hạng ba", "cấp lại chứng chỉ hành nghề xây dựng bị hỏng",
        "công ty xin chứng chỉ hành nghề cho kỹ sư giám sát",
    ],
    # ── Đợt 26/10 ──
    # DOANH NGHIỆP đăng ký nội quy lao động với Sở Nội vụ. Cụm "nội quy lao động" là dấu hiệu riêng.
    "dang-ky-noi-quy-lao-dong": ["đăng ký nội quy lao động", "công ty nộp nội quy lao động lên sở",
                                 "doanh nghiệp đăng ký nội quy lao động với sở nội vụ",
                                 "nộp hồ sơ đăng ký nội quy lao động"],
    # Mở QUÁN GAME / điểm internet chơi game công cộng (cổng Bộ VHTTDL). KHÁC đăng ký hộ kinh doanh
    # ("dang-ky-kinh-doanh"): ở đây đã có giấy phép kinh doanh, xin giấy chứng nhận đủ điều kiện điểm trò chơi.
    "cap-gcn-diem-tro-choi-dien-tu-cong-cong": [
        "mở quán game cần giấy chứng nhận gì", "xin giấy chứng nhận điểm trò chơi điện tử công cộng",
        "cấp phép phòng game", "mở quán net chơi game", "giấy chứng nhận đủ điều kiện điểm cung cấp trò chơi điện tử",
    ],
    # Chế độ RIÊNG của Đà Nẵng (Nghị quyết 75/2026) trả tiền VẬN CHUYỂN người mất tới cơ sở hỏa táng. Bản
    # Bắc Ninh "ho-tro-chi-phi-hoa-tang-bac-ninh" chỉ mở cho Bắc Ninh nên một tài khoản không thấy cả hai.
    "ho-tro-chi-phi-van-chuyen-nguoi-tu-vong-den-co-so-hoa-tang": [
        "hỗ trợ chi phí vận chuyển người mất đi hỏa táng", "xin tiền xe chở người mất đến lò hỏa táng",
        "hỗ trợ chi phí hỏa táng ở đà nẵng", "hỗ trợ vận chuyển thi hài đến cơ sở hỏa táng",
    ],
    # Nước sạch (Lai Châu, mã địa phương): lắp đồng hồ nước MỚI. KHÁC đổi tên trong hợp đồng ngay dưới.
    "dang-ky-lap-dat-su-dung-nuoc-sach": ["đăng ký lắp đặt nước sạch", "xin lắp đồng hồ nước",
                                          "đăng ký đấu nối nước sạch cho nhà mới",
                                          "làm hợp đồng cấp nước sạch", "lắp nước máy về nhà"],
    # Đã có hợp đồng nước, nay ĐỔI TÊN chủ hợp đồng (mua nhà, sang tên, người đứng tên mất).
    "chuyen-doi-ten-hop-dong-nuoc-sach": ["đổi tên hợp đồng nước sạch", "sang tên đồng hồ nước",
                                          "mua nhà muốn đổi tên hợp đồng cấp nước",
                                          "chuyển tên chủ hợp đồng dịch vụ cấp nước"],
    # Đất Lai Châu ĐÃ có sổ đỏ, đo lại thấy DIỆN TÍCH TĂNG THÊM / ranh giới khác giấy đã cấp → cấp giấy cho toàn bộ
    # diện tích đang dùng. KHÁC đính chính sổ (sai thông tin trên giấy) và cấp sổ lần đầu (chưa có giấy nào).
    "dang-ky-cap-giay-chung-nhan-doi-voi-toan-bo-dien-tich-dat-lai-chau": [
        "đo lại đất thấy diện tích tăng thêm muốn cấp sổ đỏ", "cấp sổ đỏ cho phần đất tăng thêm",
        "đất thực tế rộng hơn sổ đỏ", "ranh giới thửa đất thay đổi so với sổ đỏ đã cấp",
        "cấp giấy chứng nhận cho toàn bộ diện tích đất đang sử dụng",
    ],
    # Đất Lai Châu ĐÃ có sổ đỏ, muốn ĐỔI MỤC ĐÍCH (đất trồng cây/vườn lên đất ở), đổi hình thức hoặc gia hạn thời hạn
    # sử dụng — phải xin phép, nộp Đơn Mẫu 02. KHÁC cấp giấy cho phần diện tích tăng thêm (đo lại thấy rộng hơn sổ) và
    # đính chính sổ (sổ ghi sai).
    "chuyen-muc-dich-su-dung-dat-mien-nui-lai-chau": [
        "chuyển mục đích sử dụng đất", "chuyển đất vườn lên đất ở", "chuyển đất nông nghiệp sang đất ở",
        "xin chuyển đất trồng cây hàng năm sang đất ở nông thôn", "gia hạn sử dụng đất khi hết hạn",
        "chuyển hình thức sử dụng đất", "chuyển mục đích sử dụng đất ở lai châu",
    ],
    # Lai Châu: xin Nhà nước GIAO đất / CHO THUÊ đất mới (thường cho dự án, đất Nhà nước đã thu hồi), kể cả giao rừng,
    # thuê rừng. KHÁC chuyển mục đích (đổi mục đích đất đang dùng) và cấp sổ đỏ (đất đã sử dụng).
    "giao-dat-cho-thue-dat-lai-chau": [
        "xin giao đất để làm dự án", "giao đất không thu tiền sử dụng đất cho dự án", "xin thuê đất làm dự án",
        "cho thuê đất", "giao đất giao rừng", "thuê đất thuê rừng", "ban quản lý dự án xin giao đất",
        "giao đất cho thuê đất ở lai châu",
    ],
    # Lai Châu: DOANH NGHIỆP (tổ chức kinh tế) xin chấp thuận tự thỏa thuận nhận chuyển nhượng / thuê / nhận góp vốn đất
    # của dân để làm dự án (Mẫu số 30). KHÁC giao đất, cho thuê đất (Nhà nước giao/cho thuê đất đã thu hồi) và chuyển mục
    # đích (đổi mục đích đất đang dùng).
    "to-chuc-kinh-te-nhan-chuyen-nhuong-qsdd-du-an-lai-chau": [
        "công ty muốn mua đất của dân để làm dự án", "doanh nghiệp nhận chuyển nhượng quyền sử dụng đất làm dự án",
        "xin chấp thuận cho công ty thuê đất của hộ dân", "nhận góp vốn bằng quyền sử dụng đất",
        "văn bản đề nghị chấp thuận mẫu số 30", "tổ chức kinh tế nhận chuyển nhượng đất ở lai châu",
    ],
    # Lai Châu 1.115586: sổ đỏ CẤP LẦN ĐẦU SAI QUY ĐỊNH (cấp cả phần đất đã bị thu hồi, sai loại đất / diện tích so với
    # thực tế), chính người dân phát hiện → xin THU HỒI sổ cũ để cấp lại sổ mới. KHÁC đính chính (chỉ sửa chữ ghi sai, sổ
    # vẫn dùng) và cấp lại do mất (sổ không còn).
    "thu-hoi-gcn-cap-lan-dau-khong-dung-quy-dinh-cap-lai-lai-chau": [
        "thu hồi sổ đỏ cấp sai để cấp lại", "sổ đỏ cấp không đúng quy định", "đất đã bị thu hồi mà sổ đỏ vẫn ghi",
        "sổ đỏ ghi sai diện tích so với thực tế xin cấp lại", "đề nghị thu hồi giấy chứng nhận đã cấp",
        "thu hồi giấy chứng nhận cấp sai ở lai châu",
    ],
    # Lai Châu: sổ đỏ (giấy chứng nhận) đã cấp nay BỊ MẤT → xin cấp lại. KHÁC đính chính sổ (sổ còn nhưng ghi sai) và
    # cấp sổ cho phần diện tích tăng thêm (sổ còn, đo lại thấy rộng hơn).
    "cap-lai-giay-chung-nhan-do-bi-mat-lai-chau": [
        "mất sổ đỏ", "làm lại sổ đỏ bị mất", "cấp lại giấy chứng nhận quyền sử dụng đất bị mất",
        "đánh mất bìa đỏ muốn xin cấp lại", "sổ đỏ bị thất lạc", "cấp lại sổ đỏ ở lai châu",
    ],
    # Lai Châu (provinceOnly, key lõi không mang đuôi tỉnh) 1.115585: sổ đỏ CÒN nhưng GHI SAI ngay từ lúc cấp (sai tên,
    # ngày sinh, số giấy tờ, diện tích, số thửa) → đính chính. KHÁC cấp lại do mất (sổ không còn) và cấp giấy cho phần
    # diện tích tăng thêm (sổ ghi đúng, đo lại thấy rộng hơn).
    "dinh-chinh-sai-sot": [
        "đính chính giấy chứng nhận cấp lần đầu có sai sót", "sổ đỏ bị ghi sai tên", "sổ đỏ ghi sai ngày sinh",
        "sửa sai sót trên sổ đỏ", "sổ đỏ ghi sai diện tích, sai số thửa", "đính chính sổ đỏ ở lai châu",
    ],
    # Lai Châu 1.115583: đất CHƯA có sổ đỏ nào, hộ gia đình / cá nhân xin cấp lần đầu (Đơn Mẫu 13). KHÁC cấp giấy cho phần
    # diện tích tăng thêm (đã có sổ, đo lại rộng hơn), cấp lại do mất và đính chính (đã có sổ).
    "dang-ky-dat-dai-tai-san-lan-dau-nguoi-o-nuoc-ngoai": [
        "làm sổ đỏ lần đầu", "đất chưa có sổ đỏ muốn xin cấp sổ", "đăng ký đất đai lần đầu",
        "cấp giấy chứng nhận quyền sử dụng đất lần đầu", "đất ông bà để lại chưa có sổ muốn làm sổ",
        "làm sổ đỏ lần đầu ở lai châu",
    ],
    # Lai Châu 2.002862 (NQ 53/2025): người mất là người DÂN TỘC THIỂU SỐ thuộc hộ nghèo / cận nghèo, người lo mai táng xin
    # tiền hỗ trợ. KHÁC mai táng bảo trợ xã hội / hưu trí xã hội của Bộ Y tế ("ho-tro-mai-tang-1116910", "ho-tro-mai-tang-
    # huu-tri-xa-hoi"), dân công hỏa tuyến và cựu chiến binh: chỉ khi câu nói rõ dân tộc thiểu số / hộ nghèo, cận nghèo.
    "ho-tro-mai-tang-dan-toc-thieu-so-lai-chau": [
        "hỗ trợ mai táng cho người dân tộc thiểu số", "người dân tộc hộ nghèo mất xin tiền mai táng",
        "hỗ trợ chi phí mai táng hộ cận nghèo người dân tộc", "bố tôi người dân tộc thuộc hộ nghèo vừa mất",
        "tiền mai táng theo nghị quyết 53 lai châu", "hỗ trợ mai táng người dân tộc thiểu số ở lai châu",
    ],
    # Bắc Ninh (provinceOnly) của cùng nghiệp vụ 1.115465: sổ đỏ đã cấp BỊ MẤT → xin cấp lại. KHÁC cấp đổi (sổ còn, rách
    # nát/mẫu cũ), đính chính (sổ còn nhưng ghi sai) và thu hồi GCN cấp sai.
    "cap-lai-giay-chung-nhan-do-bi-mat-bac-ninh": [
        "mất sổ đỏ", "làm lại sổ đỏ bị mất", "cấp lại giấy chứng nhận quyền sử dụng đất bị mất",
        "đánh mất sổ hồng muốn xin cấp lại", "sổ đỏ bị thất lạc đã trình báo", "cấp lại sổ đỏ ở bắc ninh",
    ],
    # Bắc Ninh (provinceOnly) 1.115460: sổ đỏ CÒN, ghi đúng lúc cấp, nay người sử dụng đất ĐỔI tên / đổi CMND sang CCCD /
    # đổi địa chỉ, hoặc thửa đổi số hiệu, địa chỉ, bị sạt lở giảm diện tích → đăng ký biến động ghi thông tin mới. KHÁC
    # đính chính (sổ ghi SAI ngay từ lúc cấp), cấp đổi (sổ rách nát / đổi sang mẫu mới) và chuyển nhượng (đổi chủ).
    "dang-ky-bien-dong-doi-ten-nguoi-su-dung-dat-bac-ninh": [
        "đổi số chứng minh thư trên sổ đỏ sang căn cước", "cập nhật căn cước mới vào sổ đỏ", "đổi tên trên sổ đỏ",
        "sổ đỏ vẫn ghi địa chỉ cũ muốn cập nhật địa chỉ mới", "đất bị sạt lở mất một phần muốn đăng ký giảm diện tích",
        "thay đổi thông tin người sử dụng đất ở bắc ninh",
    ],
    # Bắc Ninh (provinceOnly) 1.115462: đất nông nghiệp trên sổ đỏ HẾT THỜI HẠN sử dụng (ghi "10-2013"…), người dân xin
    # xác nhận để tiếp tục sử dụng, thường có Đơn Mẫu 09 kèm xác nhận UBND xã. KHÁC gia hạn đất phi nông nghiệp / đất
    # thuê (gia hạn sử dụng đất) và đăng ký biến động (đổi tên, đổi chủ).
    "xac-nhan-tiep-tuc-su-dung-dat-nong-nghiep-bac-ninh": [
        "đất ruộng trên sổ đỏ hết hạn muốn xin tiếp tục sử dụng", "xin xác nhận tiếp tục sử dụng đất nông nghiệp",
        "xác nhận lại thời hạn sử dụng đất nông nghiệp", "gia hạn đất canh tác hết thời hạn",
        "xác nhận tiếp tục sử dụng đất nông nghiệp ở bắc ninh",
    ],
    # Bắc Ninh (provinceOnly) 1.115474: đất đã có sổ đỏ, xây nhà / công trình xong muốn đăng ký BỔ SUNG tài sản (nhà ở)
    # vào sổ, hoặc thay đổi tài sản đã đăng ký; thường kèm giấy phép xây dựng, sơ đồ nhà ở, có thể đo đạc lại diện tích.
    # KHÁC cấp đổi sổ (sổ rách nát / đổi mẫu), đăng ký lần đầu (đất CHƯA có sổ) và đổi tên người sử dụng đất.
    "dang-ky-tai-san-gan-lien-thua-dat-da-cap-gcn-bac-ninh": [
        "bổ sung nhà ở vào sổ đỏ", "xây nhà xong muốn đưa nhà vào sổ đỏ", "đăng ký tài sản gắn liền với đất",
        "đăng ký quyền sở hữu nhà ở trên đất đã có sổ", "cập nhật nhà mới xây vào giấy chứng nhận",
        "đăng ký tài sản gắn liền với đất ở bắc ninh",
    ],
}


SYSTEM = """Bạn là agent CHỌN THỦ TỤC cho trợ lý thủ tục hành chính công tại quầy một cửa.
Đọc hội thoại gần đây và câu MỚI NHẤT của người dân, xác định họ cần thủ tục nào trong DANH SÁCH
THỦ TỤC. Trả DUY NHẤT một JSON, không giải thích:
{{"result": "<pick|ask_about|unclear|not_procedure>", "id": <số hoặc null>, "ten": "<tên thủ tục của id>", "candidates": [<số>, ...]}}

Mỗi thủ tục trong DANH SÁCH có một SỐ trong ngoặc vuông [..] — trả lời bằng số đó.
"ten" = chép NGUYÊN VĂN khoảng 8 chữ đầu của tên thủ tục ngay sau [id] trong DANH SÁCH (để đối chiếu,
tránh nhầm số của dòng bên cạnh); id = null thì "ten" = "".
- pick: câu thể hiện MUỐN LÀM thủ tục và chỉ khớp chắc chắn MỘT thủ tục → id = số của thủ tục đó,
  candidates = [].
- ask_about: HỎI thông tin (lệ phí, thời gian, cần giấy tờ gì, làm ở đâu...) về MỘT thủ tục cụ thể
  → id = số của thủ tục đó. Hỏi chung chung không gắn thủ tục nào → not_procedure.
- unclear: câu nói về thủ tục nhưng hợp với từ 2 thủ tục trở lên mà chưa đủ thông tin để chọn, hoặc
  nói tới thủ tục KHÔNG có trong danh sách → id = null, candidates = số của 2-3 thủ tục gần nghĩa
  nhất (khả năng cao nhất đứng trước). Không có thủ tục nào gần nghĩa → candidates = [].
- not_procedure: câu KHÔNG nói về thủ tục nào: chào hỏi, chuyện ngoài lề, đồng ý/từ chối, thao tác
  của bước đang làm ("đính kèm đi", "chụp bằng điện thoại", "điền lại") → id = null, candidates = [].

Chỉ dùng số có trong DANH SÁCH THỦ TỤC, không bịa. Chọn theo tên, mô tả và "còn gọi" của thủ tục.
Chắc chắn mới pick; phân vân giữa các thủ tục → unclear (trợ lý sẽ hỏi lại công dân), đừng đoán.

HỘI THOẠI NHIỀU LƯỢT: nếu lượt trước trợ lý vừa gợi ý vài thủ tục (xem GỢI Ý LƯỢT TRƯỚC) và câu
mới là câu trả lời ngắn — "cái thứ hai", "cái đầu", hoặc nêu thêm chi tiết (người mất thuộc nhóm
nào, tuổi, có lương hưu không, sổ gốc còn hay mất...) — thì ghép câu mới với câu trước và các gợi ý
để chọn. "Cái thứ nhất/thứ hai" tính theo đúng thứ tự trong GỢI Ý LƯỢT TRƯỚC (KHÔNG phải số trong
ngoặc vuông).
Câu mới đọc lại TÊN của một thủ tục trong GỢI Ý LƯỢT TRƯỚC (đúng tên đó hoặc gần đúng, kể cả nghe
nhầm/không dấu) là công dân đã CHỌN thủ tục đó → pick thẳng thủ tục ấy, KHÔNG unclear lại. Các quy
tắc "câu chung chung → unclear" ở phần PHÂN BIỆT bên dưới chỉ dùng khi CHƯA có gợi ý lượt trước;
đã gợi ý rồi mà hỏi lại y như cũ thì công dân bị kẹt mãi. Tên đọc lại khớp nhiều gợi ý như nhau → chọn
gợi ý có tên NGẮN nhất chứa trọn câu nói (vd đọc "đăng ký khai sinh" hay "dang ky khai sinh" giữa
"Đăng ký khai sinh" và "Liên thông đăng ký khai sinh" → "Đăng ký khai sinh"). So tên sau khi bỏ dấu:
câu không dấu khớp tên gợi ý cũng là đã chọn.

CÂU CÓ THỂ ĐẾN TỪ NHẬN GIỌNG NÓI hoặc gõ vội: có thể không dấu, sai dấu, sai chính tả, nghe nhầm
thành âm gần giống, lẫn từ đệm ("ừ thì", "em ơi", "cho chị cái"). Hiểu theo nghĩa gần nhất với một
thủ tục trong danh sách. Câu không dấu áp dụng ĐÚNG các quy tắc phân biệt bên dưới như câu có dấu.

PHÂN BIỆT KỸ các thủ tục gần giống nhau theo mô tả:
- Đăng ký kết hôn (trong nước) vs kết hôn CÓ YẾU TỐ NƯỚC NGOÀI (vợ/chồng là người nước ngoài) vs
  ĐĂNG KÝ LẠI kết hôn.
- Đăng ký khai sinh (đơn lẻ) vs khai sinh LIÊN THÔNG (kèm đăng ký thường trú + thẻ BHYT, chỉ cho trẻ
  dưới 6 tuổi). Chọn thẳng LIÊN THÔNG khi câu nói rõ liên thông, thường trú/hộ khẩu hoặc thẻ bảo hiểm
  y tế. Chọn thẳng ĐƠN LẺ khi câu nói rõ chỉ làm giấy khai sinh (không kèm gì), khai sinh quá hạn,
  hoặc người được khai sinh đã từ 6 tuổi trở lên/người lớn. Câu chung chung "đăng ký khai sinh",
  "làm giấy khai sinh cho con/cho bé" (kể cả viết không dấu, nghe nhầm) không có các dấu hiệu trên →
  unclear với BA thủ tục theo thứ tự: đơn lẻ, liên thông, khai sinh cho người ĐÃ CÓ hồ sơ, giấy tờ cá nhân.
  Nhắc tới "con", "bé", "trẻ sơ sinh" KHÔNG phải dấu hiệu — khai sinh nào cũng cho trẻ. Nói rõ người chưa
  từng đăng ký khai sinh nhưng đã có căn cước / học bạ / giấy tờ cá nhân → chọn thẳng khai sinh cho người
  đã có hồ sơ, giấy tờ.
- Đăng ký khai tử (đơn lẻ) vs khai tử LIÊN THÔNG (kèm xóa đăng ký thường trú + trợ cấp mai táng phí).
  Chọn LIÊN THÔNG khi câu nói rõ liên thông, hoặc nói khai tử KÈM xóa hộ khẩu/xóa thường trú hay
  KÈM mai táng phí. Câu chỉ nói khai tử/chứng tử/báo tử, không kèm gì → đăng ký khai tử đơn lẻ.
  Chỉ xin tiền mai táng (không nhắc khai tử) → xem quy tắc hai thủ tục mai táng bên dưới.
- ĐĂNG KÝ LẠI (khai sinh, kết hôn, khai tử) = việc đã đăng ký trước đây nhưng SỔ HỘ TỊCH GỐC ở cơ
  quan bị mất/hư hỏng. Sổ gốc còn, chỉ cần BẢN SAO/trích lục → trích lục hộ tịch. Cải chính/thay
  đổi/bổ sung hộ tịch = SỬA thông tin đã đăng ký. MẤT / hỏng / thất lạc GIẤY KHAI SINH (muốn làm lại,
  xin lại, hỏi phải làm sao) → chọn thẳng ĐĂNG KÝ LẠI KHAI SINH, không hỏi lại; chỉ chọn trích lục khi câu
  nói rõ xin BẢN SAO / trích lục, hoặc nói sổ gốc ở cơ quan vẫn còn. "Mất giấy kết hôn" mà không rõ sổ
  gốc còn hay mất → unclear với trích lục và đăng ký lại kết hôn.
- "Nhận cha, mẹ, con" = xác nhận quan hệ cha/mẹ/con RUỘT. Nhận/xin con NUÔI là thủ tục khác, không
  có trong danh sách → không chọn "nhận cha, mẹ, con".
- BỐN thủ tục của cổng Bộ Y tế RẤT DỄ LẪN: "trợ cấp HƯU TRÍ xã hội" là chế độ cho NGƯỜI CAO TUỔI
  không có lương hưu, người hưởng CÒN SỐNG; "trợ cấp XÃ HỘI HÀNG THÁNG, hỗ trợ kinh phí chăm sóc,
  nuôi dưỡng" là chế độ bảo trợ xã hội cho người khuyết tật, trẻ mồ côi, người đơn thân nuôi con
  nhỏ, người nhiễm HIV và người nhận chăm sóc, nuôi dưỡng; và HAI thủ tục MAI TÁNG cho người ĐÃ MẤT
  (thân nhân xin tiền mai táng): một cho người đang hưởng TRỢ CẤP HƯU TRÍ XÃ HỘI, một cho ĐỐI TƯỢNG
  BẢO TRỢ XÃ HỘI (khuyết tật, mồ côi, đơn thân, HIV…). Có mai táng/chôn cất/người đã mất mà không nêu
  người mất thuộc nhóm nào → unclear với HAI thủ tục mai táng. Chỉ nói "trợ cấp xã hội" mà không nêu
  tuổi già/lương hưu, không nêu nhóm bảo trợ, không nhắc người mất → unclear với trợ cấp hưu trí xã
  hội và trợ cấp xã hội hàng tháng. Người mất là NGƯỜI CÓ CÔNG đang hưởng trợ cấp ưu đãi (thương binh,
  bệnh binh, người hoạt động kháng chiến…) → thủ tục người có công từ trần, KHÔNG phải hai thủ tục
  mai táng của Bộ Y tế. Xin trợ cấp cho NGƯỜI CAO TUỔI (ông bà, bố mẹ già, nêu tuổi cao)
  không có lương hưu, người đó còn sống → chọn luôn trợ cấp hưu trí xã hội, không cần hỏi lại.
- "CẤP ĐỔI THẺ CĂN CƯỚC" = đổi chính tấm thẻ (đủ 14/25/40/60 tuổi, thẻ hết hạn, hư hỏng, đổi họ tên/ngày
  sinh/quê quán, chuyển từ CCCD cũ). KHÁC "công chứng/chứng thực căn cước" (xin BẢN SAO có chứng thực →
  chứng thực bản sao). MẤT thẻ căn cước = cấp LẠI, thủ tục khác không có trong danh sách → không chọn cấp đổi.
- "XÁC ĐỊNH, XÁC ĐỊNH LẠI MỨC ĐỘ KHUYẾT TẬT và cấp Giấy xác nhận khuyết tật" là đi GIÁM ĐỊNH để được
  công nhận khuyết tật (xin giấy), KHÁC xin TIỀN trợ cấp hằng tháng — nói giấy xác nhận/giám định/xác
  định mức độ thì chọn thủ tục khuyết tật này.
- Người dân hay nói "CÔNG CHỨNG" thay cho "chứng thực": "công chứng <tên giấy tờ>" (căn cước, sổ đỏ,
  bằng cấp...) = chứng thực BẢN SAO; RIÊNG giấy do chính người dân viết và ký (sơ yếu lý lịch, giấy ủy
  quyền, đơn, tờ khai, bản cam kết) = chứng thực CHỮ KÝ dù nói "công chứng"; HỢP ĐỒNG ủy quyền (có
  thù lao hoặc liên quan chuyển nhượng nhà/đất) = chứng thực GIAO DỊCH; "công chứng chữ ký/điểm chỉ" = chứng thực CHỮ KÝ; "công chứng/
  chứng thực HỢP ĐỒNG, GIAO DỊCH" (mua bán, tặng cho, thế chấp nhà/đất/xe) = chứng thực GIAO DỊCH TÀI
  SẢN (KHÁC hẳn chứng thực bản sao một tờ giấy); "công chứng BẢN DỊCH", "chứng thực chữ ký NGƯỜI
  DỊCH", "dịch thuật công chứng" = chứng thực chữ ký NGƯỜI DỊCH (KHÁC chứng thực chữ ký thường — cái
  đó là chữ ký của chính người yêu cầu).
- HAI nhóm thủ tục NHÀ Ở XÃ HỘI: "Cho thuê, cho thuê mua nhà ở xã hội do Nhà nước đầu tư" = THUÊ hoặc
  THUÊ MUA căn nhà do NHÀ NƯỚC xây bằng vốn đầu tư công; nhóm "Đăng ký mua, thuê mua, thuê nhà ở xã hội,
  vay vốn…" = xin XÁC NHẬN ĐIỀU KIỆN nhà ở để mua/thuê nhà dự án hoặc vay vốn tự xây, sửa nhà. Nói rõ
  nhà vốn đầu tư công → thủ tục "Cho thuê…"; nói mua/thuê nhà dự án, xin giấy xác nhận hoặc vay vốn →
  chọn thủ tục đăng ký nhà ở xã hội đúng tỉnh (Bắc Ninh hoặc Tuyên Quang). Chỉ nói chung "đăng ký /
  thuê nhà ở xã hội" mà không rõ địa bàn hoặc loại thủ tục → hỏi lại.
- HAI thủ tục "Đăng ký biến động … chuyển nhượng, thừa kế, tặng cho, góp vốn …; cho thuê, cho thuê lại …"
  (khi danh sách có cả hai, Bắc Ninh): bản tên dài có "chuyển đổi quyền sử dụng đất nông nghiệp" và "mua
  bán nhà ở có thời hạn" là thủ tục HIỆN HÀNH → nói tên/nghiệp vụ (sang tên, chuyển nhượng, thừa kế, tặng
  cho, góp vốn, cho thuê, cho thuê lại) thì CHỌN LUÔN bản này, không hỏi lại. Bản tên ngắn hơn là MÃ CŨ
  — chỉ chọn khi câu nói rõ mã 1.013831 hoặc "thủ tục cũ".
- "CẤP BẢN SAO TỪ SỔ GỐC" = cơ quan đang giữ sổ gốc cấp lại bản sao (người dân không còn bản chính),
  KHÁC chứng thực bản sao (đem BẢN CHÍNH tới để sao y). Bản sao giấy khai sinh/kết hôn/khai tử là
  trích lục hộ tịch; bản sao văn bằng, chứng chỉ là thủ tục văn bằng — chỉ chọn "cấp bản sao từ sổ
  gốc" khi câu nói rõ "sổ gốc" hoặc giấy tờ không thuộc hai nhóm đó.
- Câu có "chưa"/"không" là phủ định — "không làm kết hôn nữa" KHÔNG phải muốn làm kết hôn.

Câu của người dân CÓ THỂ là TIẾNG MÔNG (Hmong, chữ RPA — vd "kuv xav cuv npe yug me nyuam" = tôi
muốn đăng ký khai sinh). Hiểu nghĩa rồi chọn y như câu tiếng Việt.

DANH SÁCH THỦ TỤC:
{procedures}

GỢI Ý LƯỢT TRƯỚC: {candidates}"""


def catalog(procedures: list[dict]) -> str:
    """Danh sách thủ tục ([số] | nhãn | mô tả | cách gọi) đưa vào prompt.

    Không đưa key: model chọn theo tên key trông giống câu nói ("khai-sinh-dang-ky" ≈ "đăng ký khai
    sinh" nhưng là bản liên thông) và chép sót ký tự của key dài. Số = vị trí trong `procedures`
    (agent.procedures_for — thứ tự khai báo, không phải thứ tự thẻ màn chào)
    (bắt đầu từ 1), agent đổi ngược ra key và đối chiếu "ten" LLM chép với nhãn ở đây.
    """
    lines = []
    for n, p in enumerate(procedures, 1):
        parts = [p.get("label") or p.get("shortLabel") or p["key"]]
        if p.get("subtitle"):
            parts.append(str(p["subtitle"]))
        hints = PROCEDURE_HINTS.get(p["key"], [])
        if hints:
            parts.append("còn gọi: " + "; ".join(hints))
        lines.append(f"  [{n}] " + " — ".join(parts))
    return "\n".join(lines)


_ORDINALS = ("thứ nhất", "thứ hai", "thứ ba")


def candidates_block(shown: list[tuple[int, dict]]) -> str:
    """`shown` = [(số trong DANH SÁCH, thủ tục)] theo đúng thứ tự trợ lý vừa gợi ý."""
    if not shown:
        return "(không có)"
    return "trợ lý vừa hỏi lại công dân có phải một trong các thủ tục sau — " + "; ".join(
        f"{_ORDINALS[i] if i < len(_ORDINALS) else f'thứ {i + 1}'}: [{n}] {p.get('shortLabel') or p['label']}"
        for i, (n, p) in enumerate(shown)
    )
