"""Lời thoại TIẾNG MÔNG (Hmong Trắng, chữ RPA) — bật khi conv["lang"] == "hmong".

⚠️ BẢN NHÁP MÁY DỊCH — cần người bản ngữ tiếng Mông (Lai Châu) soát lại trước khi
triển khai rộng. Thuật ngữ lấy theo mockup (mockup/Mookup full màn.html):
  pej xeem = công dân · qhov chaw ua ntaub ntawv = nơi làm thủ tục · xeev = tỉnh ·
  zos = xã/phường · daim npav = thẻ · ntaus/hais lus = gõ/nói · cuv npe = đăng ký ·
  daim ntawv theej = bản sao · thaij duab = chụp ảnh · xov tooj = điện thoại.

Cách dùng (flow._fmt): mỗi mục CÙNG TÊN với script_vi; khi bật tiếng Mông thì
  - display_md = bản Việt + dòng Mông *in nghiêng* (song ngữ như mockup),
  - tts       = ĐỌC bản Mông thay bản Việt (thiếu mục nào fallback đọc tiếng Việt).
Quy ước:
  - "md" 1 ĐOẠN NGẮN (không xuống dòng kép) — flow bọc *nghiêng* nguyên đoạn.
  - {placeholder} chỉ dùng đúng tên có trong bản Việt tương ứng. Placeholder chứa
    sẵn text tiếng Việt ({doc_list_tts}, {intro_tts}, {missing_note}…) KHÔNG đưa vào
    bản Mông — nói chung chung "theo danh sách trên màn hình" để TTS không trộn 2 thứ tiếng.
"""

# ── Tên thủ tục tiếng Mông — hiện thành dòng nghiêng dưới tên tiếng Việt trên thẻ
# service_list (mockup: "Đăng ký Kết hôn" / *Cuv npe Yuav txiv...*). Key = registry key.
PROCEDURE_HMONG = {
    "ket-hon": "Cuv npe yuav txiv yuav poj niam",
    "khai-sinh-dang-ky": "Cuv npe yug me nyuam (txuas ntxiv)",
    "trich-luc-ks": "Daim ntawv theej ntawv xeeb yug",
    "xac-nhan-tinh-trang-hon-nhan": "Ntawv lees paub tsis tau muaj txij nkawm",
    "khai-sinh-dang-ky-lai": "Cuv npe yug me nyuam dua tshiab",
    "khai-tu": "Cuv npe tuag",
    # BẢN NHÁP chờ anh Dư soát (theo mẫu "khai-sinh-dang-ky": thêm "(txuas ntxiv)" = liên thông).
    "khai-tu-lien-thong": "Cuv npe tuag (txuas ntxiv)",
    "dang-ky-kinh-doanh": "Cuv npe tsim lag luam tsev neeg",
    # BẢN NHÁP chờ anh Dư soát — như "dang-ky-kinh-doanh" (bản Cổng Dịch vụ công quốc gia, cùng thủ tục).
    "dang-ky-thanh-lap-ho-kinh-doanh": "Cuv npe tsim lag luam tsev neeg",
    # BẢN NHÁP chờ anh Dư soát (14/12/2026) — ghép "Cuv npe tsim lag luam" (đăng ký thành lập kinh doanh) + "tuam txhab"
    # (công ty, TỪ MỚI); phần loại hình giữ tiếng Việt viết tắt như tên trên cổng.
    "thanh-lap-cong-ty-tnhh-mot-thanh-vien": "Cuv npe tsim tuam txhab TNHH ib tus tswv",
    # "ob tus tswv" = hai chủ; chưa có từ cho "trở lên" — chờ anh Dư bổ sung.
    "thanh-lap-cong-ty-tnhh-hai-thanh-vien": "Cuv npe tsim tuam txhab TNHH ob tus tswv",
    "thanh-lap-cong-ty-co-phan": "Cuv npe tsim tuam txhab cổ phần",
    "dang-ky-giam-ho":"Cuv npe saib xyuas tus neeg",
    # BẢN NHÁP chờ anh Dư soát — ghép từ "Cuv npe saib xyuas tus neeg" (đăng ký giám hộ); "xaus kev"
    # (chấm dứt việc) là TỪ MỚI.
    "dang-ky-cham-dut-giam-ho": "Cuv npe xaus kev saib xyuas tus neeg",
    # BẢN NHÁP chờ anh Dư soát — ghép từ "Cuv npe saib xyuas tus neeg" (đăng ký giám hộ); "tshuaj xyuas" (giám sát,
    # kiểm tra) là TỪ MỚI.
    "dang-ky-giam-sat-viec-giam-ho": "Cuv npe tshuaj xyuas kev saib xyuas tus neeg",
    "ket-hon-nuoc-ngoai": "Cuv npe yuav txiv/poj niam nrog neeg txawv teb chaws",
    "dang-ky-lai-ket-hon": "Cuv npe yuav txiv yuav poj niam dua tshiab",
    "khai-tu-dang-ky-lai": "Cuv npe tuag dua tshiab",
    # BẢN NHÁP chờ anh Dư soát — ghép "Cuv npe tuag" (khai tử) + "nrog neeg txawv teb chaws" (với người nước ngoài, như
    # "ket-hon-nuoc-ngoai").
    "khai-tu-nuoc-ngoai": "Cuv npe tuag nrog neeg txawv teb chaws",
    # BẢN NHÁP chờ anh Dư soát — ghép tên Mông của "thay-doi-cai-chinh-ho-tich" + "nrog neeg txawv teb chaws" (với người
    # nước ngoài, như "ket-hon-nuoc-ngoai").
    "thay-doi-cai-chinh-ho-tich-nuoc-ngoai": "Hloov / kho ntaub ntawv hộ tịch nrog neeg txawv teb chaws",
    # BẢN NHÁP chờ anh Dư soát — ghép "Cuv npe tuag" (khai tử) + "txawv chaw" (lưu động, đi tới nơi).
    "khai-tu-luu-dong": "Cuv npe tuag txawv chaw",
    # BẢN NHÁP chờ anh Dư soát — "daim ntawv keeb kwm" (giấy lý lịch) + "kev cai lij choj" (tư pháp) là TỪ MỚI.
    "cap-phieu-ly-lich-tu-phap-cong-an-cap-tinh": "Thov daim ntawv keeb kwm kev cai lij choj",
    "dang-ky-nhan-cha-me-con": "Cuv npe lees txiv, niam, me nyuam",
    # BẢN NHÁP chờ anh Dư soát — ghép "Cuv npe yug me nyuam" (khai sinh) + "lees txiv, niam, me nyuam"
    # (nhận cha, mẹ, con); "thiab" = và.
    "khai-sinh-ket-hop-nhan-cha-me-con": "Cuv npe yug me nyuam thiab lees txiv, niam, me nyuam",
    # BẢN NHÁP chờ anh Dư soát — "tu me nyuam" (nhận nuôi con) và "hauv teb chaws" (trong nước) là TỪ MỚI.
    "dang-ky-nuoi-con-nuoi-trong-nuoc": "Cuv npe tu me nyuam (hauv teb chaws)",
    "chung-thuc-ban-sao": "Lees paub daim ntawv theej",
    "chung-thuc-chu-ky": "Lees paub kos npe",
    # BẢN NHÁP chờ anh Dư soát (thủ tục Bộ NN&MT — cấp/cấp lại giấy phép đánh bắt cá).
    "cap-giay-phep-khai-thac-thuy-san": "Ntawv tso cai nuv ntses (muab tshiab / muab dua)",
    # BẢN NHÁP chờ anh Dư soát — ghép "ntawv lees paub" + "cuv npe" + "nuv ntses" đã có; TỪ MỚI "nkoj" (tàu).
    "cap-gcn-dang-ky-tau-ca": "Ntawv lees paub cuv npe nkoj nuv ntses",
    # BẢN NHÁP chờ anh Dư soát — "nkoj nuv ntses" (tàu cá), "tso cai" (cho phép), "ua" (làm = đóng mới), "kho"
    # (sửa = cải hoán), "yuav" (mua) đã có; TỪ MỚI "xauj" (thuê).
    "cap-van-ban-chap-thuan-tau-ca": "Ntawv tso cai ua, kho, xauj los yog yuav nkoj nuv ntses",
    # BẢN NHÁP chờ anh Dư soát — 4 thẻ đợt 4 (25/10). Chữ đã có: "muab … dua tshiab" (cấp lại), "ntawv tso cai"
    # (giấy phép), "kawm ntawv" (học), "txo" (giảm), "av tsev" (nhà đất), "muag" (bán), "pab" (hỗ trợ).
    # TỪ MỚI: "tsiaj" (vật nuôi), "kab mob" (dịch bệnh), "kho tsiaj" (thú y), "nyiaj kawm ntawv" (học phí),
    # "zam" (miễn), "neeg nruab nrab" (người môi giới).
    "cap-lai-chung-chi-hanh-nghe-thu-y": "Muab ntawv tso cai ua haujlwm kho tsiaj dua tshiab",
    "ho-tro-co-so-san-xuat-thiet-hai-dich-benh-dong-vat": "Nyiaj pab tsev neeg yug tsiaj raug kab mob",
    "mien-giam-hoc-phi-gdnn-dai-hoc-tu-thuc": "Zam los yog txo nyiaj kawm ntawv",
    "cap-moi-chung-chi-hanh-nghe-moi-gioi-bat-dong-san": "Ntawv tso cai ua neeg nruab nrab muag av tsev",
    # BẢN NHÁP chờ anh Dư soát — 5 thẻ đợt 26/10. Chữ đã có: "cuv npe" (đăng ký), "ntawv lees paub" (giấy chứng
    # nhận), "hlawv neeg tuag" (hỏa táng), "tsheb" (xe), "hloov" (đổi), "npe" (tên), "lag luam" (kinh doanh).
    # TỪ MỚI: "kev cai ua haujlwm" (nội quy lao động), "tuam txhab" (doanh nghiệp), "ua si hauv computer"
    # (trò chơi điện tử), "dej huv" (nước sạch), "ntsuas dej" (đồng hồ nước), "daim ntawv cog lus" (hợp đồng).
    "dang-ky-noi-quy-lao-dong": "Cuv npe kev cai ua haujlwm ntawm tuam txhab",
    "cap-gcn-diem-tro-choi-dien-tu-cong-cong": "Ntawv lees paub chaw ua si hauv computer",
    "ho-tro-chi-phi-van-chuyen-nguoi-tu-vong-den-co-so-hoa-tang": "Nyiaj pab tsheb thauj neeg tuag mus hlawv (Đà Nẵng)",
    "dang-ky-lap-dat-su-dung-nuoc-sach": "Cuv npe txuas dej huv thiab ntsuas dej (Lai Châu)",
    "chuyen-doi-ten-hop-dong-nuoc-sach": "Hloov npe hauv daim ntawv cog lus siv dej huv (Lai Châu)",
    "dang-ky-dat-dai-lan-dau-khanh-hoa": "Cuv npe av, muab daim ntawv av thawj zaug (Khánh Hòa)",
    "giao-thue-chuyen-muc-dich-dat-khanh-hoa": "Hloov daim av (Khánh Hòa)",
    # BẢN NHÁP chờ anh Dư soát — chép thẻ đăng ký đất đai lần đầu Khánh Hòa, đổi tỉnh; diện tích tăng thêm: TỪ MỚI
    # "loj ntxiv" (rộng thêm).
    "dang-ky-dat-dai-lan-dau-lam-dong": "Cuv npe av, muab daim ntawv av thawj zaug (Lâm Đồng)",
    "dang-ky-dien-tich-tang-them-lam-dong": "Cuv npe daim av loj ntxiv, muab daim ntawv av (Lâm Đồng)",
    # BẢN NHÁP chờ anh Dư soát — chép thẻ giao đất, chuyển mục đích Khánh Hòa / Tuyên Quang ("hloov daim av"), đổi tỉnh.
    "giao-thue-dat-giao-rung-gia-han-su-dung-dat": "Hloov daim av (Lâm Đồng)",
    # BẢN NHÁP chờ anh Dư soát — chép thẻ tính lại tiền sử dụng đất Quảng Ninh, đổi tên tỉnh.
    "tinh-tien-su-dung-dat-nd-50-2026-lam-dong": "Suav nyiaj siv av dua tshiab (Lâm Đồng)",
    # BẢN NHÁP chờ anh Dư soát — chép thẻ tính lại tiền sử dụng đất Lâm Đồng, đổi tên tỉnh.
    "tinh-tien-su-dung-dat-nd-50-2026-khanh-hoa": "Suav nyiaj siv av dua tshiab (Khánh Hòa)",
    # BẢN NHÁP chờ anh Dư soát — chép thẻ tính lại tiền sử dụng đất Khánh Hòa, đổi tên tỉnh (29/11/2026).
    "tinh-tien-su-dung-dat-nd-50-2026-quang-tri": "Suav nyiaj siv av dua tshiab (Quảng Trị)",
    # BẢN NHÁP chờ anh Dư soát — chép thẻ tính lại tiền sử dụng đất Quảng Trị, đổi tên tỉnh (11/12/2026).
    "tinh-tien-su-dung-dat-nd-50-2026-bac-ninh": "Suav nyiaj siv av dua tshiab (Bắc Ninh)",
    # BẢN NHÁP chờ anh Dư soát — chép thẻ bản chung 1.013314 ("lees paub qhov loj ntawm tsev nyob"), thêm tên tỉnh.
    "xac-nhan-dieu-kien-dien-tich-nha-o-dang-ky-thuong-tru-khanh-hoa":
        "Lees paub qhov loj ntawm tsev nyob kom cuv npe nyob mus ib txhis (Khánh Hòa)",
    # BẢN NHÁP chờ anh Dư soát — chép thẻ Khánh Hòa ngay trên, đổi tên tỉnh (29/11/2026).
    "xac-nhan-dieu-kien-dien-tich-nha-o-dang-ky-thuong-tru-quang-tri":
        "Lees paub qhov loj ntawm tsev nyob kom cuv npe nyob mus ib txhis (Quảng Trị)",
    # BẢN NHÁP chờ anh Dư soát — chép thẻ cấp đổi GCN Bắc Ninh ("pauv daim ntawv av tshiab"), đổi tên tỉnh.
    "cap-doi-gcn-khanh-hoa": "Pauv daim ntawv av tshiab (Khánh Hòa)",
    # BẢN NHÁP chờ anh Dư soát — chép thẻ đăng ký biến động Bắc Ninh ("cuv npe hloov daim av, muag daim av"), đổi tỉnh.
    "dang-ky-bien-dong-chuyen-nhuong-thua-ke-tang-cho-khanh-hoa": "Cuv npe hloov daim av, muag daim av (Khánh Hòa)",
    # BẢN NHÁP chờ anh Dư soát — "cuv npe" (đăng ký), "tsev" (nhà, như thẻ môi giới "muag av tsev"), "daim av" (thửa đất)
    # đã có; TỪ MỚI: "ntawm" (trên, thuộc).
    "dang-ky-tai-san-gan-lien-thua-dat-da-cap-gcn-khanh-hoa": "Cuv npe tsev ntawm daim av (Khánh Hòa)",
    # BẢN NHÁP chờ anh Dư soát — chép thẻ Khánh Hòa cùng mã ngay trên, đổi tỉnh, 1.013995 (01/12/2026).
    "dang-ky-tai-san-gan-lien-thua-dat-da-cap-gcn-quang-tri": "Cuv npe tsev ntawm daim av (Quảng Trị)",
    # BẢN NHÁP chờ anh Dư soát — "daim av" (thửa đất) đã có; TỪ MỚI: "teb" (ruộng/đất nông nghiệp), "siv ntxiv" (dùng
    # tiếp), "lees paub" (xác nhận, như "ntawv lees paub").
    "xac-nhan-tiep-tuc-su-dung-dat-nong-nghiep-khanh-hoa": "Lees paub siv ntxiv daim av teb (Khánh Hòa)",
    # BẢN NHÁP chờ anh Dư soát — chép thẻ đính chính GCN đã cấp Bắc Ninh ("kho daim ntawv av"), đổi tên tỉnh.
    "dinh-chinh-gcn-da-cap-khanh-hoa": "Kho daim ntawv av (Khánh Hòa)",
    "dinh-chinh-gcn-cap-lan-dau-sai-sot-khanh-hoa": "Kho daim ntawv av sau yuam kev (Khánh Hòa)",
    # BẢN NHÁP chờ anh Dư soát — chép thẻ Khánh Hòa cùng nghiệp vụ, đổi tên tỉnh (29/11/2026).
    "dinh-chinh-gcn-cap-lan-dau-sai-sot-quang-tri": "Kho daim ntawv av sau yuam kev (Quảng Trị)",
    # BẢN NHÁP chờ anh Dư soát — chép 6 thẻ đất đai Khánh Hòa cùng nghiệp vụ ngay trên, đổi tên tỉnh (26/11/2026).
    "dang-ky-dat-dai-lan-dau-ninh-binh": "Cuv npe av, muab daim ntawv av thawj zaug (Ninh Bình)",
    "giao-thue-chuyen-muc-dich-dat-ninh-binh": "Hloov daim av (Ninh Bình)",
    "cap-doi-gcn-ninh-binh": "Pauv daim ntawv av tshiab (Ninh Bình)",
    "dang-ky-bien-dong-dat-dai-ninh-binh": "Cuv npe hloov daim av, muag daim av (Ninh Bình)",
    "dinh-chinh-da-cap-ninh-binh": "Kho daim ntawv av (Ninh Bình)",
    "dinh-chinh-gcn-da-cap-ninh-binh": "Kho daim ntawv av sau yuam kev (Ninh Bình)",
    # BẢN NHÁP chờ anh Dư soát — chép thẻ Ninh Bình cùng nghiệp vụ ngay trên, đổi tên tỉnh (29/11/2026).
    "giao-thue-chuyen-muc-dich-dat-quang-tri": "Hloov daim av (Quảng Trị)",
    "dang-ky-dat-dai-lan-dau-quang-tri": "Cuv npe av, muab daim ntawv av thawj zaug (Quảng Trị)",
    # BẢN NHÁP chờ anh Dư soát — thẻ trên + "rau koom haum" (cho tổ chức), 1.012753 (29/11/2026).
    "dang-ky-dat-dai-lan-dau-to-chuc-quang-tri": "Cuv npe av, muab daim ntawv av thawj zaug rau koom haum (Quảng Trị)",
    # BẢN NHÁP chờ anh Dư soát — "rho daim ntawv av" (thu hồi sổ đỏ) + "muab dua" (cấp lại), 1.012818 (29/11/2026).
    "thu-hoi-gcn-cap-lan-dau-khong-dung-quy-dinh-quang-tri": "Rho daim ntawv av muab tsis raug, muab dua (Quảng Trị)",
    # BẢN NHÁP chờ anh Dư soát — chép thẻ thu hồi sổ đỏ cấp sai 1.012818 trên, thêm "twb" (đã cấp) để hai thẻ khác chữ,
    # 1.012791 (03/12/2026).
    "thu-hoi-gcn-da-cap-khong-dung-quy-dinh-quang-tri": "Rho daim ntawv av twb muab tsis raug, muab dua (Quảng Trị)",
    # BẢN NHÁP chờ anh Dư soát — "pom zoo" (chấp thuận), "nqis peev" (bỏ vốn, đầu tư), "qhov project"; ghép như thẻ giấy phép
    # "ua lag luam", 1.009645 (05/12/2026).
    "chap-thuan-chu-truong-dau-tu-ubnd-tinh-quang-tri": "Pom zoo txoj kev nqis peev ua qhov project (Quảng Trị)",
    # BẢN NHÁP chờ anh Dư soát — "hloov kho" (sửa đổi, điều chỉnh) + "qhov project nqis peev" (dự án đầu tư), ghép như thẻ
    # 1.009645 trên, 1.009759 (07/12/2026).
    "dieu-chinh-du-an-dau-tu-bql-quang-tri": "Hloov kho qhov project nqis peev (Quảng Trị)",
    # BẢN NHÁP chờ anh Dư soát — "pom zoo" (chấp thuận) + "hloov kho" (điều chỉnh) + "txoj kev nqis peev" (chủ trương đầu
    # tư), ghép từ hai thẻ 1.009645 / 1.009759 trên, 1.009646 (07/12/2026).
    "chap-thuan-dieu-chinh-chu-truong-dau-tu-ubnd-tinh-quang-tri": "Pom zoo hloov kho txoj kev nqis peev (Quảng Trị)",
    # BẢN NHÁP chờ anh Dư soát — như thẻ 1.009645, thêm "pawg tswj" (ban quản lý) + "cheeb tsam lag luam" (khu kinh tế),
    # 1.009748 (07/12/2026).
    "chap-thuan-chu-truong-dau-tu-bql-quang-tri": "Pawg tswj cheeb tsam lag luam pom zoo txoj kev nqis peev (Quảng Trị)",
    # BẢN NHÁP chờ anh Dư soát — "cuv npe" (đăng ký) + "daim av" (thửa đất) + "loj ntxiv" (to thêm, tăng thêm), 1.012781
    # (05/12/2026).
    "dang-ky-cap-gcn-dien-tich-tang-them-thay-doi-ranh-gioi-quang-tri": "Cuv npe daim av loj ntxiv (Quảng Trị)",
    # BẢN NHÁP chờ anh Dư soát — "cuv npe hloov" (đăng ký biến động, như thẻ biến động Quảng Trị) + "tsev neeg sib
    # faib" (hộ gia đình chia nhau), 1.013980 (05/12/2026).
    "dang-ky-bien-dong-thoa-thuan-thanh-vien-ho-gia-dinh-quang-tri": "Cuv npe hloov daim av, tsev neeg sib faib (Quảng Trị)",
    # BẢN NHÁP chờ anh Dư soát — "pauv daim ntawv av" (đổi sổ đỏ) + "cuv npe tsev" (đăng ký nhà), 1.014367
    # (05/12/2026).
    "cap-doi-gcn-va-dang-ky-tai-san-gan-lien-thua-dat-quang-tri": "Pauv daim ntawv av, cuv npe tsev ntxiv (Quảng Trị)",
    # BẢN NHÁP chờ anh Dư soát — "pauv daim ntawv av" (đổi sổ đỏ) + "hloov npe tus tswv" (đổi tên người đứng
    # tên, chép thẻ 1.013833), 1.014366 (05/12/2026).
    "cap-doi-gcn-va-dang-ky-bien-dong-doi-ten-quang-tri": "Pauv daim ntawv av, hloov npe tus tswv (Quảng Trị)",
    # BẢN NHÁP chờ anh Dư soát — "faib daim av" (tách thửa, như thẻ 1.012784) + "muag rau lwm tus" (bán / sang
    # tên cho người khác), 1.014365 (05/12/2026).
    "tach-thua-hop-thua-dong-thoi-chuyen-quyen-su-dung-dat-quang-tri": "Faib daim av thiab muag rau lwm tus (Quảng Trị)",
    # BẢN NHÁP chờ anh Dư soát — "muab" (giao, cấp) + "av tsev" (đất ở, như thẻ môi giới "muag av tsev"), 1.013962
    # (03/12/2026).
    "giao-dat-o-khong-dau-gia-quang-tri": "Muab av tsev (Quảng Trị)",
    # BẢN NHÁP chờ anh Dư soát — chép thẻ biến động Ninh Bình / Khánh Hòa cùng mã, đổi tỉnh, 1.013831 (29/11/2026).
    "dang-ky-bien-dong-chuyen-nhuong-thua-ke-tang-cho-quang-tri": "Cuv npe hloov daim av, muag daim av (Quảng Trị)",
    # BẢN NHÁP chờ anh Dư soát — chép thẻ Bắc Ninh / Quảng Ninh cùng nghiệp vụ, đổi tỉnh, 1.011443 (29/11/2026).
    "xoa-dang-ky-bien-phap-bao-dam-quang-tri": "Rho npe siv daim av ua puav pheej (Quảng Trị)",
    # BẢN NHÁP chờ anh Dư soát — chép thẻ Khánh Hòa / Bắc Ninh cùng mã, đổi tỉnh, 1.013947 (30/11/2026).
    "xac-nhan-tiep-tuc-su-dung-dat-nong-nghiep-quang-tri": "Lees paub siv ntxiv daim av teb (Quảng Trị)",
    # BẢN NHÁP chờ anh Dư soát — chép thẻ Bắc Ninh / Quảng Ninh cùng nghiệp vụ, đổi tỉnh, 1.013833 (30/11/2026).
    "dang-ky-bien-dong-doi-ten-nguoi-su-dung-dat-quang-tri": "Cuv npe hloov npe tus tswv daim av (Quảng Trị)",
    # BẢN NHÁP chờ anh Dư soát — chép thẻ tách/hợp thửa Ninh Bình cùng mã ("faib los yog muab daim av ua ke"), đổi tỉnh,
    # 1.012784 (30/11/2026).
    "tach-thua-hop-thua-dat-quang-tri": "Faib los yog muab daim av ua ke (Quảng Trị)",
    # BẢN NHÁP chờ anh Dư soát — chép thẻ cấp đổi GCN Khánh Hòa / Ninh Bình cùng mã ("pauv daim ntawv av tshiab"), đổi tỉnh,
    # 1.012783 (01/12/2026).
    "cap-doi-gcn-quyen-su-dung-dat-quang-tri": "Pauv daim ntawv av tshiab (Quảng Trị)",
    # BẢN NHÁP chờ anh Dư soát — "pauv daim ntawv av tshiab" (đổi sổ đỏ mới, như thẻ 1.012783) + "ntsuas av dua" (đo lại
    # đất), 1.117058 (08/12/2026).
    "cap-doi-gcn-do-dac-lai-quang-tri": "Ntsuas av dua thiab pauv daim ntawv av tshiab (Quảng Trị)",
    # BẢN NHÁP chờ anh Dư soát — chép thẻ đính chính GCN đã cấp Khánh Hòa cùng mã ("kho daim ntawv av"), đổi tỉnh,
    # 1.012790 (01/12/2026).
    "dinh-chinh-gcn-da-cap-quang-tri": "Kho daim ntawv av (Quảng Trị)",
    # BẢN NHÁP chờ anh Dư soát — chép thẻ đăng ký biến động chuyển mục đích không phải xin phép Quảng Ninh cùng nghiệp vụ
    # ("cuv npe hloov daim av, tsis tas thov"), đổi tỉnh, 1.013992 (01/12/2026).
    "dang-ky-bien-dong-chuyen-muc-dich-sdd-khong-xin-phep-quang-tri": "Cuv npe hloov daim av, tsis tas thov (Quảng Trị)",
    # BẢN NHÁP chờ anh Dư soát — chép thẻ đăng ký thay đổi biện pháp bảo đảm Bắc Ninh cùng mã ("hloov npe siv daim av ua
    # puav pheej"), đổi tỉnh, 1.011442 (01/12/2026).
    "dang-ky-thay-doi-bien-phap-bao-dam-quang-tri": "Hloov npe siv daim av ua puav pheej (Quảng Trị)",
    # BẢN NHÁP chờ anh Dư soát — chép thẻ Bắc Ninh / Quảng Ninh cùng nghiệp vụ, đổi tỉnh, 1.011441 (29/11/2026).
    "dang-ky-bien-phap-bao-dam-quang-tri": "Cuv npe siv daim av ua puav pheej (Quảng Trị)",
    # BẢN NHÁP chờ anh Dư soát — chép thẻ Quảng Trị cùng mã ngay trên, đổi tỉnh, 1.011441 (01/12/2026).
    "dang-ky-bien-phap-bao-dam-khanh-hoa": "Cuv npe siv daim av ua puav pheej (Khánh Hòa)",
    # BẢN NHÁP chờ anh Dư soát — chép thẻ Quảng Trị cùng mã, đổi tỉnh, 1.011443 (01/12/2026).
    "xoa-dang-ky-bien-phap-bao-dam-khanh-hoa": "Rho npe siv daim av ua puav pheej (Khánh Hòa)",
    # BẢN NHÁP chờ anh Dư soát — chép thẻ Quảng Trị cùng mã, đổi tỉnh, 1.011442 (02/12/2026).
    "dang-ky-thay-doi-bien-phap-bao-dam-khanh-hoa": "Hloov npe siv daim av ua puav pheej (Khánh Hòa)",
    # BẢN NHÁP chờ anh Dư soát — chép thẻ Quảng Trị cùng mã, đổi tỉnh, 1.012784 (03/12/2026).
    "tach-thua-hop-thua-dat-khanh-hoa": "Faib los yog muab daim av ua ke (Khánh Hòa)",
    # BẢN NHÁP chờ anh Dư soát — "ntawv tso cai" (giấy phép), "ua lag luam" (kinh doanh), "tsheb" (xe); 1.000703.
    "cap-giay-phep-kinh-doanh-van-tai-bang-xe-o-to": "Ntawv tso cai ua lag luam thauj khoom tsheb",
    # BẢN NHÁP chờ anh Dư soát — ghép "ntawv tso cai ua haujlwm" (chứng chỉ hành nghề, thẻ thú y / dược) + "ua tsev"
    # (xây dựng, thẻ giấy phép xây dựng); 1.013237 (02/12/2026).
    "cap-moi-chung-chi-hanh-nghe-xay-dung": "Ntawv tso cai ua haujlwm ua tsev",
    # BẢN NHÁP chờ anh Dư soát — chép thẻ tách/hợp thửa Bắc Ninh, Quảng Ninh ("faib los yog muab daim av ua ke"), đổi tỉnh.
    "tach-thua-hop-thua-dat-ninh-binh": "Faib los yog muab daim av ua ke (Ninh Bình)",
    # BẢN NHÁP ghép từ chữ đã có của hai thẻ Khánh Hòa ngay trên + "kho" (sửa) — chờ anh Dư soát.
    "dang-ky-dat-dai-lan-dau-tuyen-quang": "Cuv npe av, muab daim ntawv av thawj zaug (Tuyên Quang)",
    "dinh-chinh-gcn-cap-lan-dau-sai-sot-tuyen-quang": "Kho daim ntawv av sau yuam kev (Tuyên Quang)",
    "giao-thue-chuyen-muc-dich-dat-giao-rung-gia-han-tuyen-quang": "Hloov daim av (Tuyên Quang)",
    # BẢN NHÁP chờ anh Dư soát — "sib haum xeeb" (hòa giải, như thẻ tổ hòa giải) và "av" (đất) đã có; TỪ MỚI
    # "sib cav" (tranh chấp), "txog" (về).
    "hoa-giai-tranh-chap-dat-dai": "Sib haum xeeb kev sib cav txog av",
    # BẢN NHÁP ghép từ chữ đã có ("cuv npe" = đăng ký, "nyob" = ở, "ib ntus" = tạm thời) — chờ người bản ngữ soát.
    "dang-ky-tam-tru": "Cuv npe nyob ib ntus",
    # BẢN NHÁP chờ anh Dư soát — "hloov" (thay đổi) đã có; TỪ MỚI "tus tswv tsev" (chủ hộ). Thủ tục điều chỉnh
    # thông tin cư trú, trường hợp thay đổi chủ hộ.
    "dieu-chinh-thong-tin-ve-cu-tru": "Hloov tus tswv tsev",
    # BẢN NHÁP chờ anh Dư soát — "lees paub" (xác nhận) + "qhov chaw nyob" (chỗ ở) đã có; TỪ MỚI "ruaj" (cố định, thường trú).
    "xac-nhan-thong-tin-ve-cu-tru": "Lees paub qhov chaw nyob ruaj",
    # BẢN NHÁP chờ anh Dư soát — ghép "faib" (tách, như "Faib los yog muab daim av ua ke") + "tsev" (hộ, như "tus tswv
    # tsev" chủ hộ) đã có trong file, không thêm từ mới.
    "tach-ho": "Faib tsev",
    # BẢN NHÁP chờ anh Dư soát — "Cuv npe nyob ib ntus" (đăng ký tạm trú) đã có trong file; chưa có từ Mông cho "xóa"
    # → giữ chữ tiếng Việt "Xóa" như các nhãn ghép tiếng Việt khác.
    "xoa-dang-ky-tam-tru": "Xóa cuv npe nyob ib ntus",
    # BẢN NHÁP chờ anh Dư soát — "cuv npe" (đăng ký) + "qhov chaw nyob ruaj" (chỗ ở thường trú, như xác nhận cư trú) đã
    # có; giữ chữ "Xóa" tiếng Việt như nhãn xóa tạm trú.
    "xoa-dang-ky-thuong-tru": "Xóa cuv npe qhov chaw nyob ruaj",
    # BẢN NHÁP chờ anh Dư soát — ghép "hloov" (thay đổi) + "daim npav" (thẻ) đã có; "Căn cước" giữ tiếng Việt như câu
    # "daim Căn cước công dân" sẵn trong file.
    "cap-doi-the-can-cuoc": "Hloov daim npav Căn cước",
    # BẢN NHÁP chờ anh Dư soát — chép khuôn cấp lại sẵn có "Muab … dua tshiab" + "daim npav Căn cước", không thêm từ mới.
    "cap-lai-the-can-cuoc": "Muab daim npav Căn cước dua tshiab",
    # BẢN NHÁP chờ anh Dư soát — "ua" (làm) + "daim npav Căn cước" (thẻ căn cước) + "rau me nyuam yaus" (cho trẻ
    # nhỏ) + "hnub nyoog qis dua 14 xyoo" (dưới 14 tuổi).
    "cap-the-can-cuoc-duoi-14-tuoi": "Ua daim npav Căn cước rau me nyuam yaus hnub nyoog qis dua 14 xyoo",
    # BẢN NHÁP chờ anh Dư soát — "ua daim npav Căn cước" như trên + "rau neeg" (cho người) + "hnub nyoog 14 xyoo" (14
    # tuổi); TỪ MỚI "rov saum toj" (trở lên).
    "cap-the-can-cuoc-tu-du-14-tuoi": "Ua daim npav Căn cước rau neeg hnub nyoog 14 xyoo rov saum toj",
    # BẢN NHÁP chờ anh Dư soát — "cuv npe" (đăng ký) + "tsheb" (xe) + "thawj zaug" (lần đầu).
    "dang-ky-xe-lan-dau-san-xuat-lap-rap-trong-nuoc": "Cuv npe tsheb thawj zaug",
    # BẢN NHÁP chờ anh Dư soát — như trên + TỪ MỚI "txawv teb chaws" (nước ngoài) cho "nhập khẩu".
    "dang-ky-xe-lan-dau-nhap-khau": "Cuv npe tsheb txawv teb chaws thawj zaug",
    # BẢN NHÁP chờ anh Dư soát — "cuv npe" (đăng ký) + "hloov npe" (đổi tên, sang tên) + "tsheb" (xe); TỪ MỚI "hloov npe".
    "dang-ky-sang-ten-di-chuyen-xe-cap-tinh": "Cuv npe hloov npe tsheb",
    # BẢN NHÁP chờ anh Dư soát — "rho" (thu hồi, như thu-hoi-gcn-cap-sai-bac-ninh) + "daim ntawv cuv npe tsheb" (giấy
    # đăng ký xe) + "thiab" (và) + TỪ MỚI "phaj tsheb" (biển số xe) + "rau tub ceev xwm xeev" (cho công an tỉnh).
    "thu-hoi-chung-nhan-dang-ky-bien-so-xe-cap-tinh": "Rho daim ntawv cuv npe tsheb thiab phaj tsheb rau tub ceev xwm xeev",
    # BẢN NHÁP chờ anh Dư soát — như bản cấp tỉnh, đổi "xeev" (tỉnh) thành "zos" (xã).
    "thu-hoi-chung-nhan-dang-ky-bien-so-xe-cap-xa": "Rho daim ntawv cuv npe tsheb thiab phaj tsheb rau tub ceev xwm zos",
    # BẢN NHÁP chờ anh Dư soát — như bản cấp tỉnh, giữ nguyên tên "Cục Cảnh sát giao thông".
    "thu-hoi-chung-nhan-dang-ky-bien-so-xe-tai-cuc": "Rho daim ntawv cuv npe tsheb thiab phaj tsheb rau Cục Cảnh sát giao thông",
    # BẢN NHÁP chờ anh Dư soát — "cuv npe" (đăng ký) + "qauv" (mẫu) + "foob" (con dấu) + "tshiab" (mới).
    "dang-ky-mau-con-dau": "Cuv npe qauv foob tshiab",
    # BẢN NHÁP chờ anh Dư soát — "ua" (làm) + "phau ntawv hla teb chaws" (hộ chiếu, nghĩa đen: sổ đi qua nước).
    "cap-ho-chieu-pho-thong-o-trong-nuoc": "Ua phau ntawv hla teb chaws",
    # BẢN NHÁP chờ anh Dư soát — "qhia" (báo) + "poob" (mất) + "phau ntawv hla teb chaws" (hộ chiếu).
    "trinh-bao-mat-ho-chieu-pho-thong-cap-xa": "Qhia poob phau ntawv hla teb chaws",
    # BẢN NHÁP chờ anh Dư soát — như bản cấp xã + "rau tub ceev xwm xeev" (cho công an tỉnh).
    "trinh-bao-mat-ho-chieu-pho-thong-cap-tinh": "Qhia poob phau ntawv hla teb chaws rau tub ceev xwm xeev",
    # BẢN NHÁP chờ anh Dư soát — "ua" (làm) + "ntawv tso cai nkag teb chaws" (thị thực, nghĩa đen: giấy cho phép vào
    # nước) + "rau neeg txawv teb chaws" (cho người nước ngoài).
    "cap-thi-thuc-cho-nguoi-nuoc-ngoai-tai-viet-nam": "Ua ntawv tso cai nkag teb chaws rau neeg txawv teb chaws",
    # BẢN NHÁP chờ anh Dư soát — "ua daim npav" (làm thẻ) + "nyob ib ntus" (tạm trú) + "rau neeg txawv teb chaws" (cho
    # người nước ngoài).
    "cap-the-tam-tru-cho-nguoi-nuoc-ngoai-tai-viet-nam": "Ua daim npav nyob ib ntus rau neeg txawv teb chaws",
    # BẢN NHÁP chờ anh Dư soát (Bộ GD&ĐT — bản sao văn bằng/chứng chỉ từ sổ gốc).
    "cap-ban-sao-van-bang-so-goc": "Daim ntawv theej ntawv pov thawj kawm ntawv",
    # BẢN NHÁP chờ anh Dư soát (Bộ Xây dựng — thuê/thuê mua nhà ở xã hội).
    "cho-thue-thue-mua-nha-o-xa-hoi": "Cuv npe xauj / xauj yuav tsev nyob pab pej xeem",
    # BẢN NHÁP chờ anh Dư soát (thay đổi nội dung đăng ký hộ kinh doanh).
    "dang-ky-thay-doi-noi-dung-ho-kinh-doanh": "Hloov lub ntsiab lus lag luam tsev neeg",
    # BẢN NHÁP chờ anh Dư soát (Bắc Ninh — đăng ký biện pháp bảo đảm bằng QSDĐ/thế chấp đất).
    "dang-ky-bien-phap-bao-dam-bac-ninh": "Cuv npe siv daim av ua puav pheej (Bắc Ninh)",
    # BẢN NHÁP chờ anh Dư soát (Bắc Ninh — xóa đăng ký biện pháp bảo đảm/giải chấp đất).
    "xoa-dang-ky-bien-phap-bao-dam-bac-ninh": "Rho npe siv daim av ua puav pheej (Bắc Ninh)",
    # BẢN NHÁP chờ anh Dư soát (Bắc Ninh — đăng ký THAY ĐỔI biện pháp bảo đảm); "hloov" = thay đổi, đã có trong file.
    "dang-ky-thay-doi-bien-phap-bao-dam-bac-ninh": "Hloov npe siv daim av ua puav pheej (Bắc Ninh)",
    # BẢN NHÁP chờ anh Dư soát (Bắc Ninh — đính chính GCN đã cấp); "kho" = sửa, đã có trong file.
    "dinh-chinh-gcn-da-cap-bac-ninh": "Kho daim ntawv av (Bắc Ninh)",
    "dinh-chinh-gcn-da-cap-1115476-bac-ninh": "Kho daim ntawv av (Bắc Ninh, 1.115476)",
    # BẢN NHÁP chờ anh Dư soát (Bắc Ninh — đăng ký biến động theo thỏa thuận/bản án); ghép
    # "cuv npe" + "hloov" + "daim av" đã có trong file.
    "dang-ky-bien-dong-thoa-thuan-bac-ninh": "Cuv npe hloov daim av (Bắc Ninh)",
    # BẢN NHÁP chờ anh Dư soát (Bắc Ninh — đăng ký biến động chuyển nhượng/thừa kế/tặng cho 1.115468);
    # cùng ghép chữ như thủ tục thỏa thuận ở trên, thêm "muag" (bán/chuyển nhượng) để phân biệt.
    "dang-ky-bien-dong-dat-dai-bac-ninh": "Cuv npe hloov daim av, muag daim av (Bắc Ninh)",
    # BẢN NHÁP chờ anh Dư soát (Bắc Ninh — tách thửa/hợp thửa 1.115458); "faib" = chia, "muab ua ke"
    # = gộp, ghép với "daim av" đã có trong file.
    "tach-hop-thua-dat-bac-ninh": "Faib los yog muab daim av ua ke (Bắc Ninh)",
    # BẢN NHÁP chờ anh Dư soát (Bắc Ninh — cấp đổi GCN 1.115464); "pauv" (đổi) + "daim ntawv av"
    # + "tshiab" (mới) đã có trong file.
    "cap-doi-gcn-bac-ninh": "Pauv daim ntawv av tshiab (Bắc Ninh)",
    # BẢN NHÁP chờ anh Dư soát (Bắc Ninh — đăng ký đất đai, cấp GCN lần đầu 1.115443); "cuv npe" +
    # "daim ntawv av" đã có trong file, "thawj zaug" (lần đầu) là chữ MỚI.
    "dang-ky-dat-dai-lan-dau-bac-ninh": "Cuv npe av, muab daim ntawv av thawj zaug (Bắc Ninh)",
    # BẢN NHÁP chờ anh Dư soát (Bắc Ninh — thu hồi GCN cấp sai & cấp lại 1.115447); "rho" (thu hồi/xóa)
    # + "daim ntawv av" + "tshiab" (mới) đã có trong file.
    "thu-hoi-gcn-cap-sai-bac-ninh": "Rho daim ntawv av, muab daim tshiab (Bắc Ninh)",
    # BẢN NHÁP chờ anh Dư soát (Bắc Ninh — đính chính GCN cấp lần đầu có sai sót 1.115446); "kho" +
    # "daim ntawv av" + "thawj zaug" (lần đầu) đã có trong file, khác thẻ đính chính GCN đã cấp.
    "dinh-chinh-sai-sot-bac-ninh": "Kho daim ntawv av thawj zaug (Bắc Ninh)",
    # BẢN NHÁP chờ anh Dư soát (Bắc Ninh — giao/thuê/chuyển mục đích/gia hạn SDĐ 1.115438); "hloov"
    # (đổi) + "daim av" đã có trong file.
    "giao-thue-chuyen-muc-dich-dat-bac-ninh": "Hloov daim av (Bắc Ninh)",
    # BẢN NHÁP chờ anh Dư soát (Bắc Ninh — đăng ký biến động chuyển nhượng/cho thuê 1.013831); ghép như
    # 1.115468, thêm "los yog xauj" (hoặc thuê, đã có trong file) để khác thẻ kia.
    "dang-ky-bien-dong-chuyen-nhuong-bac-ninh": "Cuv npe hloov daim av, muag los yog xauj daim av (Bắc Ninh)",
    # BẢN NHÁP chờ anh Dư soát (Bắc Ninh — hỗ trợ người cao tuổi 70–dưới 75 / đảng viên 40 năm tuổi
    # đảng 1.014589); "nyiaj pab" đã có trong file, "neeg laus" (người già) là TỪ MỚI.
    "ho-tro-nguoi-cao-tuoi-bac-ninh": "Nyiaj pab neeg laus (Bắc Ninh)",
    # BẢN NHÁP chờ anh Dư soát (Bắc Ninh — hỗ trợ chi phí hỏa táng 1.014582); "nyiaj pab", "neeg
    # tuag" đã có trong file (mai táng 1116910), "hlawv" (đốt/hỏa táng) là TỪ MỚI.
    "ho-tro-chi-phi-hoa-tang-bac-ninh": "Nyiaj pab hlawv neeg tuag (Bắc Ninh)",
    # BẢN NHÁP chờ anh Dư soát (Bắc Ninh — đăng ký mua/thuê/thuê mua nhà ở xã hội 1.014632); ghép từ
    # "cho-thue-thue-mua-nha-o-xa-hoi" đã có trong file, thêm "yuav" (mua) đứng trước.
    "dang-ky-nha-o-xa-hoi-bac-ninh": "Cuv npe yuav / xauj tsev nyob pab pej xeem (Bắc Ninh)",
    # BẢN NHÁP chờ anh Dư soát (Tuyên Quang — đăng ký mua/thuê/thuê mua nhà ở xã hội 1.014632).
    "dang-ky-nha-o-xa-hoi-tuyen-quang": "Cuv npe yuav / xauj tsev nyob pab pej xeem (Tuyên Quang)",
    # BẢN NHÁP chờ anh Dư soát — 14 thẻ Quảng Ninh (01/11): ghép y như thẻ Bắc Ninh cùng loại. TỪ MỚI: "ntsuas av"
    # (đo đạc đất), "tsev" + "saum" (nhà trên đất), "tus tswv" (chủ), "suav nyiaj" (tính tiền), "ploj" (mất),
    # "tsis tas thov" (không phải xin).
    "dang-ky-dat-dai-lan-dau-quang-ninh-mien-nui-hai-dao": "Cuv npe av, muab daim ntawv av thawj zaug (Quảng Ninh)",
    "dang-ky-bien-dong-chuyen-nhuong-quang-ninh-mien-nui-hai-dao": "Cuv npe hloov daim av, muag daim av (Quảng Ninh)",
    "chuyen-muc-dich-su-dung-dat-quang-ninh-mien-nui-hai-dao": "Hloov daim av (Quảng Ninh)",
    "cap-doi-gcn-quang-ninh-mien-nui-hai-dao": "Pauv daim ntawv av tshiab (Quảng Ninh)",
    "cap-doi-gcn-do-do-dac-khong-nvtc-quang-ninh-mien-nui-hai-dao": "Pauv daim ntawv av tshiab vim ntsuas av (Quảng Ninh)",
    "tach-hop-thua-dat-quang-ninh-mien-nui-hai-dao": "Faib los yog muab daim av ua ke (Quảng Ninh)",
    "dang-ky-tai-san-dat-quang-ninh-mien-nui-hai-dao": "Cuv npe tsev saum daim av (Quảng Ninh)",
    "dang-ky-bien-dong-doi-ten-quang-ninh-mien-nui-hai-dao": "Cuv npe hloov npe tus tswv daim av (Quảng Ninh)",
    "dang-ky-cap-gcn-toan-bo-dien-tich-dang-su-dung-quang-ninh": "Cuv npe av, muab daim ntawv av (Quảng Ninh)",
    "tinh-tien-su-dung-dat-nd-50-2026-quang-ninh": "Suav nyiaj siv av dua tshiab (Quảng Ninh)",
    "cap-lai-gcn-do-bi-mat-quang-ninh": "Muab daim ntawv av dua tshiab vim ploj (Quảng Ninh)",
    "dang-ky-bien-dong-chuyen-muc-dich-sdd-khong-xin-phep-quang-ninh": "Cuv npe hloov daim av, tsis tas thov (Quảng Ninh)",
    "xoa-dang-ky-bien-phap-bao-dam-quang-ninh": "Rho npe siv daim av ua puav pheej (Quảng Ninh)",
    "dang-ky-bien-phap-bao-dam-quang-ninh": "Cuv npe siv daim av ua puav pheej (Quảng Ninh)",
    # BẢN NHÁP chờ anh Dư soát — ghép từ chữ đã có trong file (khai sinh thường, thay đổi cải chính
    # hộ tịch, cấp phép xây dựng nhà ở riêng lẻ, chấm dứt hộ kinh doanh).
    "khai-sinh-dang-ky-thuong": "Cuv npe yug me nyuam",
    # BẢN NHÁP chờ anh Dư soát — ghép "Cuv npe yug me nyuam" (khai sinh) + "nrog neeg txawv teb chaws" (với người
    # nước ngoài, như "ket-hon-nuoc-ngoai").
    "khai-sinh-nuoc-ngoai": "Cuv npe yug me nyuam nrog neeg txawv teb chaws",
    # BẢN NHÁP chờ anh Dư soát — ghép từ chữ đã có (khai sinh + ntaub ntawv = giấy tờ).
    "khai-sinh-da-co-ho-so": "Cuv npe yug me nyuam rau tus neeg twb muaj ntaub ntawv",
    "thay-doi-cai-chinh-ho-tich": "Hloov / kho ntaub ntawv hộ tịch",
    # BẢN NHÁP chờ anh Dư soát — ghép từ chữ đã có ("lees paub" = xác nhận, "ntaub ntawv hộ tịch").
    "xac-nhan-thong-tin-ho-tich": "Lees paub ntaub ntawv hộ tịch",
    "cap-giay-phep-xay-dung-moi-nha-o-rieng-le": "Ntawv tso cai ua tsev nyob tshiab",
    "cham-dut-hoat-dong-ho-kinh-doanh": "Kaw lag luam tsev neeg",
    # BẢN NHÁP chờ anh Dư soát — ghép từ chữ đã có ("dua tshiab" = lại, "lag luam tsev neeg").
    "cap-lai-cap-doi-gcn-ho-kinh-doanh": "Daim ntawv lag luam tsev neeg dua tshiab",
    # BẢN NHÁP chờ anh Dư soát — ghép từ chữ đã có: "Kaw lag luam tsev neeg" (chấm dứt HKD) +
    # "ib ntus" (tạm thời, như "cap-phep-long-duong-via-he").
    "tam-ngung-kinh-doanh": "Kaw lag luam tsev neeg ib ntus",
    # BẢN NHÁP chờ anh Dư soát — có TỪ MỚI chưa xuất hiện ở bản dịch nào trong file (nyiaj, faus,
    # xiam oob qhab, zaub mov, txhais lus, cog lus, qub txeeg qub teg, nyiaj laus…): soát kỹ hơn.
    "chung-thuc-giao-dich-tai-san": "Lees paub daim ntawv cog lus txog khoom vaj khoom tsev",
    "chung-thuc-phan-chia-di-san": "Lees paub daim ntawv faib qub txeeg qub teg",
    # BẢN NHÁP chờ anh Dư soát — "tsis kam txais" (từ chối nhận) là TỪ MỚI.
    "chung-thuc-tu-choi-nhan-di-san": "Lees paub daim ntawv tsis kam txais qub txeeg qub teg",
    # BẢN NHÁP chờ anh Dư soát — "lus nauj tshwm" (di chúc) là TỪ MỚI.
    "chung-thuc-di-chuc": "Lees paub daim ntawv lus nauj tshwm",
    # BẢN NHÁP chờ anh Dư soát — "phau qub" (sổ gốc) là TỪ MỚI.
    "cap-ban-sao-so-goc": "Daim ntawv theej los ntawm phau qub",
    # BẢN NHÁP chờ anh Dư soát — "pab neeg sib haum xeeb" (tổ hòa giải) là TỪ MỚI.
    "bau-to-truong-to-hoa-giai": "Xaiv thawj coj pab neeg sib haum xeeb",
    # BẢN NHÁP chờ anh Dư soát — "kev pab txog kev cai lij choj" (trợ giúp pháp lý) là TỪ MỚI.
    "yeu-cau-tro-giup-phap-ly": "Thov kev pab txog kev cai lij choj",
    # BẢN NHÁP chờ anh Dư soát — ghép từ chữ đã có ("daim ntawv", "kev cai lij choj"); "kws lij
    # choj" (luật sư) là TỪ MỚI.
    "cap-chung-chi-hanh-nghe-luat-su-mien-dao-tao-tap-su": "Daim ntawv tso cai ua kws lij choj",
    # BẢN NHÁP chờ anh Dư soát — "cuv npe" (đăng ký) và "lees paub" (chứng thực/công chứng) đã có; TỪ MỚI "xeem"
    # (kiểm tra), "kawm ua haujlwm" (tập sự).
    "dang-ky-tham-du-kiem-tra-ket-qua-tap-su-hanh-nghe-cong-chung": "Cuv npe xeem kev kawm ua haujlwm lees paub",
    # BẢN NHÁP chờ anh Dư soát — ghép từ chữ đã có ("cuv npe", "kev cai lij choj"); TỪ MỚI "chaw" (nơi/trung tâm),
    # "sab laj" (tư vấn).
    "dang-ky-hoat-dong-trung-tam-tu-van-phap-luat": "Cuv npe chaw sab laj txog kev cai lij choj",
    # BẢN NHÁP chờ anh Dư soát — ghép từ chữ đã có ("cuv npe", "ua kws lij choj"); TỪ MỚI "ib leeg" (cá nhân).
    "dang-ky-hanh-nghe-luat-su-voi-tu-cach-ca-nhan": "Cuv npe ua kws lij choj ib leeg",
    "chung-thuc-sua-doi-bo-sung-huy-bo-giao-dich": "Lees paub kho, ntxiv, rho daim ntawv cog lus",
    # BẢN NHÁP chờ anh Dư soát — ghép từ chữ đã có ("daim ntawv theej", "daim ntawv cog lus"); "uas twb lees paub lawm"
    # (đã được chứng thực).
    "cap-ban-sao-chung-thuc-tu-ban-chinh-hop-dong-giao-dich": "Muab daim ntawv theej ntawm daim ntawv cog lus uas twb lees paub lawm",
    # BẢN NHÁP chờ anh Dư soát (14/12/2026) — "hauv teb chaws" (trong nước) đã có; TỪ MỚI "thov" (xin), "ua pej xeem"
    # (làm công dân), "Nyab Laj" (Việt Nam).
    "nhap-quoc-tich-viet-nam-o-trong-nuoc": "Thov ua pej xeem Nyab Laj (hauv teb chaws)",
    "chung-thuc-chu-ky-nguoi-dich-ctv": "Lees paub kos npe tus neeg txhais lus",
    # BẢN NHÁP chờ anh Dư soát — ghép từ chữ đã có; "tsis yog" (không phải) để tách khỏi bản CTV.
    "chung-thuc-chu-ky-nguoi-dich-khong-ctv": "Lees paub kos npe tus neeg txhais lus (tsis yog CTV)",
    "xac-dinh-muc-do-khuyet-tat": "Txiav txim qib xiam oob qhab",
    # BẢN NHÁP chờ anh Dư soát — "pauv" (đổi) là TỪ MỚI.
    "doi-cap-lai-giay-xac-nhan-khuyet-tat": "Pauv, muab daim ntawv lees paub xiam oob qhab dua tshiab",
    "tro-cap-xa-hoi-hang-thang": "Nyiaj pab pej xeem txhua hli",
    # BẢN NHÁP chờ anh Dư soát — ghép từ chữ đã có ("nyiaj pab pej xeem", "saib xyuas", "txhua hli").
    "thuc-hien-tro-cap-xa-hoi-nhan-cham-soc-nuoi-duong-hang-thang":
        "Nyiaj pab pej xeem thiab txais saib xyuas, yug txhua hli",
    # BẢN NHÁP chờ anh Dư soát — ghép "txais" (nhận), "tiv thaiv" (bảo vệ), "chaw" (cơ sở), "saib xyuas, yug" (chăm
    # sóc, nuôi dưỡng) đã có; TỪ MỚI "ceev" (khẩn cấp).
    "tiep-nhan-doi-tuong-can-bao-ve-khan-cap-vao-co-so-tro-giup-xa-hoi":
        "Txais neeg xav tau kev tiv thaiv ceev mus saib xyuas, yug ntawm chaw pab pej xeem",
    # BẢN NHÁP chờ anh Dư soát — ghép như bản ngay trên; TỪ MỚI "nyob nyuaj heev" (sống rất khó khăn).
    "tiep-nhan-doi-tuong-bao-tro-xa-hoi-co-hoan-canh-dac-biet-kho-khan-vao-co-so-tro-giup-xa-hoi":
        "Txais neeg nyob nyuaj heev mus saib xyuas, yug ntawm chaw pab pej xeem",
    "ho-tro-mai-tang-1116910": "Nyiaj pab faus neeg tuag",
    "ho-tro-mai-tang-huu-tri-xa-hoi": "Nyiaj pab faus neeg tau nyiaj laus pab pej xeem",
    "dieu-chinh-huu-tri-xa-hoi": "Kho nyiaj laus pab pej xeem",
    "tro-cap-tho-cung-liet-si": "Nyiaj pab teev hawm neeg tuag rau lub teb chaws",
    # BẢN NHÁP chờ anh Dư soát — ghép từ chữ đã có ("daim ntawv", "dua tshiab" = lại,
    # "neeg tuag rau lub teb chaws" = liệt sĩ ở thẻ thờ cúng ngay trên).
    "cap-lai-to-quoc-ghi-cong": "Muab daim ntawv neeg tuag rau lub teb chaws dua tshiab",
    # BẢN NHÁP chờ anh Dư soát — 6 thẻ Sở Nội vụ dưới đây ghép từ chữ đã có ("neeg muaj nuj nqi rau teb
    # chaws" = người có công, "neeg tuag rau lub teb chaws" = liệt sĩ, "ntxiv" = bổ sung, "kho" = sửa,
    # "faus neeg tuag" = mai táng). TỪ MỚI: "ntxa" (mộ), "tsov rog" (chiến tranh), "tub rog" (bộ đội).
    "cap-bo-sung-cap-lai-giay-chung-nhan-nguoi-co-cong":
        "Muab daim ntawv lees paub neeg muaj nuj nqi rau teb chaws dua tshiab",
    "bo-sung-than-nhan-liet-si": "Ntxiv tsev neeg rau ntaub ntawv neeg tuag rau lub teb chaws",
    "tham-vieng-mo-liet-si": "Mus xyuas ntxa neeg tuag rau lub teb chaws",
    "giai-quyet-che-do-khang-chien": "Nyiaj pab neeg tau koom tsov rog tiv thaiv teb chaws",
    # BẢN NHÁP chờ anh Dư soát — ghép từ "giai-quyet-che-do-khang-chien"; "raug tshuaj lom" (bị nhiễm chất độc) là
    # TỪ MỚI.
    "cong-nhan-che-do-khang-chien-nhiem-chat-doc-hoa-hoc": "Nyiaj pab neeg tau koom tsov rog raug tshuaj lom",
    "sua-doi-thong-tin-ho-so-nguoi-co-cong": "Kho ntaub ntawv tus neeg muaj nuj nqi rau teb chaws",
    "mai-tang-dan-cong-hoa-tuyen": "Nyiaj pab faus neeg tau pab tub rog thaum tsov rog",
    # BẢN NHÁP chờ anh Dư soát — ghép "Nyiaj pab faus" (mai táng phí) của "mai-tang-dan-cong-hoa-tuyen" với "tub rog
    # qub" (cựu chiến binh = lính cũ) là TỪ MỚI.
    "giai-quyet-che-do-mai-tang-cuu-chien-binh-2002307": "Nyiaj pab faus tub rog qub",
    # BẢN NHÁP chờ anh Dư soát — "Nyiaj pab faus" (mai táng phí) + "tub ntxhais hluas pab teb chaws" (thanh niên xung
    # phong, TỪ MỚI) + "thaum tawm tsam Fab Kis" (thời chống Pháp, TỪ MỚI), 2.002308 (11/12/2026).
    "giai-quyet-che-do-mai-tang-thanh-nien-xung-phong-thoi-ky-chong-phap":
        "Nyiaj pab faus tub ntxhais hluas pab teb chaws thaum tawm tsam Fab Kis",
    # BẢN NHÁP chờ anh Dư soát — "Daim ntawv lees paub" (giấy xác nhận) + "tsev neeg ntawm neeg muaj nuj nqi rau teb
    # chaws" (thân nhân người có công, chữ của "uu-dai-ncc-tu-tran"), 1.010833 (29/11/2026).
    "cap-giay-xac-nhan-than-nhan-nguoi-co-cong": "Daim ntawv lees paub tsev neeg ntawm neeg muaj nuj nqi rau teb chaws",
    # BẢN NHÁP chờ anh Dư soát — "Nyiaj pab" (trợ cấp) + "tsev neeg" (thân nhân) + "neeg tuag rau lub teb chaws" (liệt sĩ,
    # chữ của thẻ thờ cúng liệt sĩ), 1.010801 (30/11/2026).
    "giai-quyet-che-do-tro-cap-uu-dai-than-nhan-liet-si": "Nyiaj pab tsev neeg ntawm neeg tuag rau lub teb chaws",
    # BẢN NHÁP chờ anh Dư soát — "Nyiaj pab" (trợ cấp / hỗ trợ) + "kawm ntawv" (đi học) + "mus txog qib siab" (lên tới
    # bậc cao — đại học), 1.010821 (08/12/2026).
    "giai-quyet-che-do-ho-tro-theo-hoc-dai-hoc": "Nyiaj pab kawm ntawv mus txog qib siab",
    "uu-dai-ncc-tu-tran": "Pab tsev neeg ntawm neeg muaj nuj nqi rau teb chaws uas tuag lawm",
    "di-chuyen-ho-so-nguoi-huong-tro-cap": "Tsiv ntaub ntawv tus neeg tau nyiaj pab",
    "cap-giay-chung-nhan-co-so-du-dieu-kien-an-toan-thuc-pham": "Ntawv lees paub chaw ua zaub mov huv si",
    # BẢN NHÁP chờ anh Dư soát — ghép tên ATTP ngay trên + "ntses" (cá, đã có ở khai thác thủy sản);
    # TỪ MỚI "ua liaj ua teb" (nông nghiệp) + "hav zoov" (rừng).
    "cap-gcn-attp-nong-lam-thuy-san":
        "Ntawv lees paub chaw ua zaub mov huv si (ua liaj ua teb, hav zoov, ntses)",
    # BẢN NHÁP chờ anh Dư soát — "khw muag tshuaj" = nhà thuốc, ghép với "kho ... dua tshiab" đã có.
    "cap-lai-dieu-chinh-gcn-du-dieu-kien-kinh-doanh-duoc-so-y-te":
        "Kho, muab ntawv lees paub khw muag tshuaj dua tshiab",
    # BẢN NHÁP chờ anh Dư soát — "thov" (xin, đã có ở trợ giúp pháp lý) + "ntawv lees paub khw muag tshuaj" (giấy chứng
    # nhận nhà thuốc, ghép từ dòng cấp lại / điều chỉnh ngay trên).
    "cap-gcn-du-dieu-kien-kinh-doanh-duoc-so-y-te": "Thov ntawv lees paub khw muag tshuaj",
    # BẢN NHÁP chờ anh Dư soát — "kuaj xyuas" (kiểm tra, đánh giá) + "chaw faib tshuaj" (cơ sở phân phối thuốc, TỪ MỚI
    # "faib" = chia, phân phối): soát kỹ hơn.
    "tham-dinh-danh-gia-thuc-hanh-tot-co-so-phan-phoi-thuoc": "Kuaj xyuas chaw faib tshuaj (GDP)",
    # BẢN NHÁP chờ anh Dư soát — "cuv npe" = đăng ký đã có; TỪ MỚI "ua haujlwm kho mob" = làm nghề
    # khám chữa bệnh: soát kỹ hơn.
    "dang-ky-hanh-nghe": "Cuv npe ua haujlwm kho mob",
    # BẢN NHÁP chờ anh Dư soát — ghép "kho" (điều chỉnh) + "ntawv tso cai" (giấy phép) + "ua haujlwm
    # kho mob" (hành nghề khám chữa bệnh, từ mới của dang-ky-hanh-nghe).
    "dieu-chinh-giay-phep-hanh-nghe-chuyen-tiep": "Kho ntawv tso cai ua haujlwm kho mob",
    # BẢN NHÁP chờ anh Dư soát — ghép "muab … thawj zaug" (cấp lần đầu, như dang-ky-dat-dai-lan-dau-bac-ninh)
    # + "ntawv tso cai ua haujlwm kho mob" của bản điều chỉnh ngay trên.
    "cap-moi-giay-phep-hanh-nghe-chuyen-tiep": "Muab ntawv tso cai ua haujlwm kho mob thawj zaug",
    # BẢN NHÁP chờ anh Dư soát — "muab ntawv tso cai … thawj zaug" như bản ngay trên + "rau chaw kho mob"
    # (cho cơ sở khám chữa bệnh: "chaw" = cơ sở như cap-giay-chung-nhan-co-so-…, ghép "kho mob").
    "cap-moi-giay-phep-hoat-dong-kham-benh-chua-benh": "Muab ntawv tso cai rau chaw kho mob thawj zaug",
    # BẢN NHÁP chờ anh Dư soát — 4 thẻ Y tế ghép từ chữ đã có ("ntawv tso cai ua haujlwm kho mob" = giấy phép
    # hành nghề, "chaw kho mob" = cơ sở khám chữa bệnh, "dua tshiab" = lại, "kho" = điều chỉnh, "tshuaj" =
    # thuốc). TỪ MỚI: "txhaj tshuaj" (tiêm), "tshaj tawm" (công bố).
    "cap-lai-giay-phep-hanh-nghe-truoc-2024": "Muab ntawv tso cai ua haujlwm kho mob dua tshiab",
    "dieu-chinh-giay-phep-hoat-dong-kcb": "Kho ntawv tso cai rau chaw kho mob",
    "cap-chung-chi-hanh-nghe-duoc": "Muab ntawv tso cai ua haujlwm tshuaj",
    # BẢN NHÁP chờ anh Dư soát — "muab dua" (cấp lại) + giấy phép hành nghề dược như dòng trên.
    "cap-lai-chung-chi-hanh-nghe-duoc": "Muab dua ntawv tso cai ua haujlwm tshuaj",
    "cong-bo-co-so-du-dieu-kien-tiem-chung": "Tshaj tawm chaw txhaj tshuaj",
    # BẢN NHÁP chờ anh Dư soát (Bộ Xây dựng — luồng chung "xay-dung"). Có TỪ MỚI (npaj = quy
    # hoạch, ntug kev = vỉa hè, ib ntus = tạm thời, Nyab Laj = Việt Nam, Nplog = Lào): soát kỹ hơn.
    "dieu-chinh-giay-phep-xay-dung": "Kho ntawv tso cai ua tsev",
    "sua-chua-cai-tao-gpxd-nha-o-rieng-le": "Ntawv tso cai kho thiab txhim kho tsev",
    # BẢN NHÁP chờ anh Dư soát — như bản nhà ở ngay trên + TỪ MỚI "tsev loj" (công trình lớn).
    "sua-chua-cai-tao-gpxd-cong-trinh": "Ntawv tso cai kho thiab txhim kho tsev loj",
    "cung-cap-thong-tin-quy-hoach": "Muab ntaub ntawv npaj nroog thiab zos",
    "cap-phep-long-duong-via-he": "Ntawv tso cai siv txoj kev, ntug kev ib ntus",
    "cap-giay-phep-lien-van-viet-lao": "Ntawv tso cai tsheb mus los Nyab Laj thiab Nplog",
    # BẢN NHÁP chờ anh Dư soát — ghép từ "cap-giay-phep-lien-van-viet-lao"; "Kas Pus Cias" (Campuchia) là TỪ MỚI.
    "cap-giay-phep-lien-van-viet-lao-campuchia": "Ntawv tso cai tsheb mus los Nyab Laj, Nplog thiab Kas Pus Cias",
    # BẢN NHÁP chờ anh Dư soát (Bộ Xây dựng — chặt hạ, dịch chuyển cây xanh 1.002693); "ntawv tso cai",
    # "los yog", "tsiv" đã có trong file, TỪ MỚI "txiav" (chặt) + "ntoo" (cây).
    "cap-giay-phep-chat-ha-cay-xanh": "Ntawv tso cai txiav los yog tsiv ntoo",
    # BẢN NHÁP chờ anh Dư soát (Bộ Xây dựng) — ghép từ chữ đã có ("txuas" = nối, "ib ntus" = tạm, "Nplog" =
    # Lào, "Nyab Laj" = Việt Nam, "sij hawm" = thời gian, "nkoj" = tàu, "muag" = bán, "tswv" = chủ).
    "chap-thuan-dau-noi-tam": "Ntawv tso cai txuas kev ib ntus",
    # BẢN NHÁP chờ anh Dư soát (Bộ Xây dựng, 1.013061) — ghép từ chữ đã có ("ntawv tso cai", "kev"); TỪ MỚI
    # "ua hauj lwm" (làm việc / thi công), "loj" (lớn).
    "cap-giay-phep-thi-cong-cong-trinh-tren-duong-bo-dang-khai-thac": "Ntawv tso cai ua hauj lwm saum txoj kev loj",
    "gia-han-luu-hanh-phuong-tien-lao": "Ntxiv sij hawm rau tsheb Nplog nyob Nyab Laj",
    "dang-ky-lai-phuong-tien-chuyen-quyen-so-huu-khong-doi-co-quan":
        "Cuv npe nkoj dua tshiab thaum muag rau tus tswv tshiab",
    # BẢN NHÁP chờ anh Dư soát — 19 thẻ đợt 01/11. Ghép từ chữ đã có trong file: "ntxiv sij hawm" (gia hạn),
    # "ntawv tso cai" (giấy phép), "ntawv tso cai ua haujlwm kho tsiaj" (CCHN thú y), "rho npe" (xóa đăng ký),
    # "nkoj nuv ntses" (tàu cá), "muab … dua tshiab" (cấp lại), "chaw ua zaub mov huv si" (cơ sở ATTP), "kho, ntxiv"
    # (sửa đổi, bổ sung), "txo" (giảm), "tshaj tawm" (công bố), "txuas" (nối/lắp), "faib los yog muab … ua ke"
    # (chia/hợp), "kev cai" (quy định), "lees paub" (xác nhận), "tsev nyob", "cuv npe nyob", "daim npav" (thẻ),
    # "tsheb thauj" (xe chở), "lag luam", "kawm", "tsis yog", "hauv teb chaws", "xaiv", "tsev loj", "npaj".
    # TỪ MỚI cần soát kỹ: "kev tshaj tawm khoom muag" (quảng cáo), "luam ntawv" (xuất bản), "neeg coj kev mus ncig"
    # (hướng dẫn viên du lịch), "nqi" (giá), "hluav taws xob hnub ci" (điện mặt trời), "ru tsev" (mái nhà),
    # "neeg ua haujlwm pej xeem" (viên chức), "neeg ua haujlwm tsoom fwv" (công chức), "xeem" (thi), "koom haum"
    # (hội), "qhia" (báo cáo), "kev sib tham loj" (đại hội), "qhov tshwm sim" (kết quả), "kuaj xyuas" (thẩm định),
    # "tsav" (lái), "qhov loj" (diện tích), "mus ib txhis" (lâu dài = thường trú).
    "thong-bao-san-pham-quang-cao-bang-ron": "Tshaj tawm kev tshaj tawm khoom muag",
    "cap-giay-phep-xuat-ban-tai-lieu-khong-kinh-doanh": "Ntawv tso cai luam ntawv tsis yog lag luam",
    # BẢN NHÁP chờ anh Dư soát — ghép "ntawv tso cai luam ntawv" (giấy phép xuất bản) của thẻ xuất bản tài liệu ngay
    # trên + TỪ MỚI "xov xwm" (tin tức) làm "bản tin".
    "cap-giay-phep-ban-tin": "Ntawv tso cai luam ntawv xov xwm",
    # BẢN NHÁP chờ anh Dư soát — "lees paub qib" (công nhận hạng) + "tsev so qhua" (nhà nghỉ cho khách = cơ sở lưu
    # trú) + "mus ncig" (du lịch, như thẻ hướng dẫn viên).
    "cong-nhan-hang-co-so-luu-tru-du-lich": "Lees paub qib tsev so qhua mus ncig",
    # BẢN NHÁP chờ anh Dư soát — "lees paub" (công nhận) + "qhov chaw mus ncig" (nơi đi chơi = điểm du lịch).
    "cong-nhan-diem-du-lich": "Lees paub qhov chaw mus ncig",
    # BẢN NHÁP chờ anh Dư soát — "daim ntawv tso cai" (giấy phép) + "teeb tsa nplooj xov xwm hauv online" (lập trang tin).
    "cap-giay-phep-thiet-lap-trang-thong-tin-dien-tu-tong-hop": "Daim ntawv tso cai teeb tsa nplooj xov xwm hauv online",
    # BẢN NHÁP chờ anh Dư soát — "kho thiab ntxiv" (sửa đổi, bổ sung) + giấy phép lập trang tin như dòng trên.
    "sua-doi-bo-sung-giay-phep-thiet-lap-trang-thong-tin-dien-tu-tong-hop": "Kho thiab ntxiv daim ntawv tso cai teeb tsa nplooj xov xwm hauv online",
    # BẢN NHÁP chờ anh Dư soát — "hloov" (thay đổi) + "ntawv tso cai luam ntawv xov xwm" (giấy phép bản tin, như dòng 1.009374).
    "chap-thuan-thay-doi-noi-dung-giay-phep-xuat-ban-ban-tin": "Hloov cov ntsiab lus hauv ntawv tso cai luam ntawv xov xwm",
    # BẢN NHÁP chờ anh Dư soát — "thov ua tus tuav" (xin đăng cai) + "kev sib tw ua si" (giải thi đấu) + "hauv xeev"
    # (của tỉnh); TỪ MỚI cần soát.
    "dang-cai-to-chuc-giai-thi-dau-vo-dich-tung-mon-the-thao-cap-tinh": "Thov ua tus tuav kev sib tw ua si hauv xeev",
    # BẢN NHÁP chờ anh Dư soát — "daim ntawv pov thawj" (giấy chứng nhận) + "txaus cai" (đủ điều kiện) + "ua lag luam"
    # (kinh doanh) + "kev ua si" (thể thao, như dòng 1.001782); TỪ MỚI cần soát.
    "cap-giay-chung-nhan-du-dieu-kien-kinh-doanh-hoat-dong-the-thao": "Daim ntawv pov thawj txaus cai ua lag luam kev ua si",
    "cap-the-huong-dan-vien-du-lich-noi-dia": "Daim npav neeg coj kev mus ncig (hauv teb chaws)",
    # BẢN NHÁP chờ anh Dư soát (Bộ VHTTDL 1.004628) — ghép từ bản nội địa ngay trên; TỪ MỚI "thoob ntiaj teb" (quốc tế).
    "cap-the-huong-dan-vien-du-lich-quoc-te": "Daim npav neeg coj kev mus ncig (thoob ntiaj teb)",
    # BẢN NHÁP chờ anh Dư soát (Bộ VHTTDL 1.001822) — "ntawv tso cai ua haujlwm" (chứng chỉ hành nghề), "kho" (sửa,
    # tu bổ) đã có; TỪ MỚI "chaw keeb kwm" (di tích).
    "cap-chung-chi-hanh-nghe-bao-quan-tu-bo-phuc-hoi-di-tich": "Ntawv tso cai ua haujlwm kho chaw keeb kwm",
    # BẢN NHÁP chờ anh Dư soát (Bộ VHTTDL 1.002003, cấp lại) — ghép từ bản cấp mới ngay trên + "muab … dua tshiab"
    # (cấp lại) như cấp lại GCN ATTP.
    "cap-lai-chung-chi-hanh-nghe-bao-quan-tu-bo-phuc-hoi-di-tich": "Muab ntawv tso cai ua haujlwm kho chaw keeb kwm dua tshiab",
    # BẢN NHÁP chờ anh Dư soát (Bộ VHTTDL 1.009397) — "npaj" (tổ chức, chuẩn bị) đã có; TỪ MỚI "ua yeeb yam" (biểu
    # diễn nghệ thuật).
    "to-chuc-bieu-dien-nghe-thuat": "Npaj ua yeeb yam",
    # BẢN NHÁP chờ anh Dư soát (Bộ VHTTDL 1.004605) — "neeg coj kev mus ncig" (hướng dẫn viên du lịch), "ntawv lees
    # paub" (giấy chứng nhận), "kawm" (học) đã có; TỪ MỚI "kev paub tshiab" (kiến thức mới = cập nhật kiến thức).
    "cap-giay-chung-nhan-khoa-cap-nhat-kien-thuc-huong-dan-vien-du-lich":
        "Ntawv lees paub kawm kev paub tshiab rau neeg coj kev mus ncig",
    # BẢN NHÁP chờ anh Dư soát (Bộ VHTTDL 1.001440, 1.001432, 1.004614) — ghép từ "daim npav neeg coj kev mus ncig"
    # (thẻ hướng dẫn viên du lịch), "muab … dua tshiab" (cấp lại); TỪ MỚI "ib qho chaw" (tại một điểm), "pauv" (đổi).
    "cap-the-huong-dan-vien-du-lich-tai-diem-da-nang": "Daim npav neeg coj kev mus ncig (ib qho chaw)",
    "cap-doi-the-huong-dan-vien-du-lich-da-nang": "Pauv daim npav neeg coj kev mus ncig",
    "cap-lai-the-huong-dan-vien-du-lich-da-nang": "Muab daim npav neeg coj kev mus ncig dua tshiab",
    # BẢN NHÁP chờ anh Dư soát (Bộ Công Thương 2.000004) — "cuv npe" (đăng ký), "kev txo nqi khoom muag" (khuyến mại)
    # đã có; TỪ MỚI "rho xyaum hmoov" (may rủi, bốc thăm).
    "dang-ky-khuyen-mai-may-rui-mot-tinh": "Cuv npe kev txo nqi khoom muag rho xyaum hmoov",
    # BẢN NHÁP chờ anh Dư soát (Bộ Công Thương 1.116659) — "muab … dua tshiab" (cấp lại), "ntawv tso cai" (giấy phép) đã
    # có; TỪ MỚI "khawb av" (khai thác mỏ, đào đất đá).
    "cap-lai-giay-phep-khai-thac-khoang-san": "Muab ntawv tso cai khawb av dua tshiab",
    # BẢN NHÁP chờ anh Dư soát (Bộ Xây dựng 2.001659) — "rho npe" (xóa đăng ký), "nkoj" (tàu) đã có.
    "xoa-dang-ky-phuong-tien-thuy": "Rho npe nkoj",
    # BẢN NHÁP chờ anh Dư soát (Bộ Xây dựng 1.004088) — "cuv npe" (đăng ký), "nkoj" (tàu), "thawj zaug" (lần đầu),
    # "tshiab" (mới) đã có trong file.
    "dang-ky-phuong-tien-lan-dau-chua-khai-thac": "Cuv npe nkoj tshiab thawj zaug",
    "gia-han-giay-phep-xay-dung": "Ntxiv sij hawm rau ntawv tso cai ua tsev",
    "cap-lai-giay-chung-nhan-du-dieu-kien-an-toan-thuc-pham": "Muab ntawv lees paub chaw ua zaub mov huv si dua tshiab",
    # BẢN NHÁP chờ anh Dư soát (Bộ Công Thương 2.000591, cấp lần đầu) — ghép từ đã có: "muab" (cấp), "chaw ua zaub
    # mov huv si" (cơ sở ATTP), "lag luam" (thương mại → phân biệt với bản Bộ Y tế / NN&MT).
    "cap-gcn-attp-cong-thuong": "Muab ntawv lees paub chaw ua zaub mov huv si (lag luam)",
    "thong-bao-sua-doi-bo-sung-noi-dung-chuong-trinh-khuyen-mai": "Kho, ntxiv kev txo nqi khoom muag",
    "thong-bao-phat-trien-nguon-dien-mat-troi-mai-nha": "Tshaj tawm txuas hluav taws xob hnub ci saum ru tsev",
    "xet-tuyen-vien-chuc": "Xaiv neeg ua haujlwm pej xeem",
    "xet-tuyen-cong-chuc": "Xaiv neeg ua haujlwm tsoom fwv",
    "thi-tuyen-cong-chuc": "Xeem xaiv neeg ua haujlwm tsoom fwv",
    "gia-han-chung-chi-hanh-nghe-thu-y": "Ntxiv sij hawm rau ntawv tso cai ua haujlwm kho tsiaj",
    "xoa-dang-ky-tau-ca": "Rho npe nkoj nuv ntses",
    "chia-tach-sap-nhap-hop-nhat-hoi-cap-tinh": "Faib los yog muab koom haum ua ke",
    "bao-cao-to-chuc-dai-hoi-hoi-cap-tinh": "Qhia txog kev sib tham loj ntawm koom haum",
    "thong-bao-ket-qua-dai-hoi-phe-duyet-dieu-le-hoi-cap-tinh":
        "Tshaj tawm qhov tshwm sim kev sib tham loj thiab lees paub kev cai ntawm koom haum",
    "tham-dinh-bcnckt": "Kuaj xyuas daim ntawv npaj ua tsev loj",
    "cap-bo-sung-xe-tap-lai-cap-lai-giay-phep-xe-tap-lai":
        "Ntxiv los yog muab ntawv tso cai tsheb kawm tsav dua tshiab",
    "cap-cap-lai-phu-hieu-xe-kinh-doanh-van-tai": "Daim npav tsheb thauj lag luam (muab tshiab / muab dua)",
    "xac-nhan-dieu-kien-dien-tich-nha-o-dang-ky-thuong-tru":
        "Lees paub qhov loj ntawm tsev nyob kom cuv npe nyob mus ib txhis",
    # BẢN NHÁP chờ anh Dư soát — "cuv npe" (đăng ký), "daim ntawv av" (giấy chứng nhận đất), "daim av" (thửa đất),
    # "siv" (sử dụng) đã có; TỪ MỚI: "tag nrho" (toàn bộ).
    "dang-ky-cap-giay-chung-nhan-doi-voi-toan-bo-dien-tich-dat-lai-chau":
        "Cuv npe, muab daim ntawv av rau tag nrho daim av siv (Lai Châu)",
    # BẢN NHÁP chờ anh Dư soát — ghép y như thẻ chuyển mục đích Quảng Ninh/Bắc Ninh ("Hloov daim av"), không thêm từ mới.
    "chuyen-muc-dich-su-dung-dat-mien-nui-lai-chau": "Hloov daim av (Lai Châu)",
    # BẢN NHÁP chờ anh Dư soát — ghép từ chữ đã có: "muab" (cấp/giao), "xauj" (thuê), "daim av" (thửa đất).
    "giao-dat-cho-thue-dat-lai-chau": "Muab daim av, xauj daim av (Lai Châu)",
    # BẢN NHÁP chờ anh Dư soát — ghép từ chữ đã có: "xauj daim av" (thuê thửa đất), "ua" (làm); TỪ MỚI: "lub tuam txhab"
    # (công ty), "yuav" (mua/nhận), "qhov project" (dự án).
    "to-chuc-kinh-te-nhan-chuyen-nhuong-qsdd-du-an-lai-chau":
        "Lub tuam txhab yuav, xauj daim av los ua qhov project (Lai Châu)",
    # BẢN NHÁP chờ anh Dư soát — chép y câu thẻ thu hồi sổ đỏ cấp sai Quảng Trị 1.012818, chỉ đổi tên tỉnh, không thêm
    # từ mới.
    "thu-hoi-gcn-cap-lan-dau-khong-dung-quy-dinh-cap-lai-lai-chau": "Rho daim ntawv av muab tsis raug, muab dua (Lai Châu)",
    # BẢN NHÁP chờ anh Dư soát — chép y câu thẻ cấp lại GCN bị mất Quảng Ninh ("dua tshiab vim ploj"), không thêm từ mới.
    "cap-lai-giay-chung-nhan-do-bi-mat-lai-chau": "Muab daim ntawv av dua tshiab vim ploj (Lai Châu)",
    # BẢN NHÁP chờ anh Dư soát — chép y câu thẻ đính chính sai sót Khánh Hòa/Tuyên Quang, chỉ đổi tên tỉnh, không thêm
    # từ mới.
    "dinh-chinh-sai-sot": "Kho daim ntawv av sau yuam kev (Lai Châu)",
    # BẢN NHÁP chờ anh Dư soát — chép y câu thẻ đăng ký đất đai lần đầu Khánh Hòa/Ninh Bình, chỉ đổi tên tỉnh, không thêm
    # từ mới.
    "dang-ky-dat-dai-tai-san-lan-dau-nguoi-o-nuoc-ngoai": "Cuv npe av, muab daim ntawv av thawj zaug (Lai Châu)",
    # BẢN NHÁP chờ anh Dư soát — ghép "Nyiaj pab faus neeg tuag" (hỗ trợ mai táng) của "ho-tro-mai-tang-1116910"; TỪ MỚI:
    # "haiv neeg tsawg" (dân tộc thiểu số).
    "ho-tro-mai-tang-dan-toc-thieu-so-lai-chau": "Nyiaj pab faus neeg tuag haiv neeg tsawg (Lai Châu)",
    # BẢN NHÁP chờ anh Dư soát — chép y câu thẻ cấp lại GCN bị mất Lai Châu, chỉ đổi tên tỉnh, không thêm từ mới.
    "cap-lai-giay-chung-nhan-do-bi-mat-bac-ninh": "Muab daim ntawv av dua tshiab vim ploj (Bắc Ninh)",
    # BẢN NHÁP chờ anh Dư soát — chép y câu thẻ đổi tên Quảng Ninh, chỉ đổi tên tỉnh, không thêm từ mới.
    "dang-ky-bien-dong-doi-ten-nguoi-su-dung-dat-bac-ninh": "Cuv npe hloov npe tus tswv daim av (Bắc Ninh)",
    # BẢN NHÁP chờ anh Dư soát — chép y câu thẻ Khánh Hòa cùng thủ tục, chỉ đổi tên tỉnh, không thêm từ mới.
    "xac-nhan-tiep-tuc-su-dung-dat-nong-nghiep-bac-ninh": "Lees paub siv ntxiv daim av teb (Bắc Ninh)",
    # BẢN NHÁP chờ anh Dư soát — chép y câu thẻ Khánh Hòa / Quảng Trị cùng thủ tục, chỉ đổi tên tỉnh, không thêm từ mới.
    "dang-ky-tai-san-gan-lien-thua-dat-da-cap-gcn-bac-ninh": "Cuv npe tsev ntawm daim av (Bắc Ninh)",
}

# Nhãn card "Nơi làm thủ tục" (mockup: Qhov chaw ua ntaub ntawv / Xeev / Zos / Tus neeg ua).
# subject_options theo key executionSubject trong registry.
LOCATION_CARD_HMONG = {
    "title": "Qhov chaw ua ntaub ntawv",
    "province": "Xeev/Lub nroog",
    "ward": "Zos/Moos",
    "subject": "Tus neeg ua",
    "subject_options": {
        "self": "Ua rau tus kheej",
        "authorized_person": "Lwm tus muab cai",
        "enterprise_authorized": "Lag luam muab cai",
        "other_person": "Ua pab lwm tus",
        "organization_representative": "Sawv cev koom haum",
    },
}

# ── Nhãn CHIP (nút bấm dưới câu chat) — key = nhãn tiếng Việt NGUYÊN VĂN trong flow.py
# (gồm cả emoji). flow._localize_reply gắn labelHmong; FE hiện dòng nghiêng dưới nhãn Việt.
# Test đối chiếu source flow.py đảm bảo không bỏ sót nhãn nào.
CHIP_HMONG = {
    "Đúng rồi": "Yog lawm",
    "Đồng ý": "Pom zoo",
    "Chọn thủ tục khác": "Xaiv lwm yam",
    # Kiosk: thẻ hồ sơ mở sẵn không đúng thủ tục cần làm. "tsis yog" (không phải) đã dùng ở tên thủ tục.
    "Không phải": "Tsis yog",
    "🆕 Làm thủ tục khác": "Ua lwm yam",
    "Có, hãy đăng xuất": "Yog, tawm mus",
    "Không, nộp thêm hồ sơ": "Tsis, xa ntxiv",
    "✅ Xem lại và đồng ý": "Saib dua thiab pom zoo",
    "📁 Chọn thêm tệp từ máy": "Xaiv ntxiv file",
    "📎 Đính kèm giấy tờ ▶": "Muab ntaub ntawv tso",
    "📎 Đính kèm trong 1 hồ sơ": "Tso rau ib phau",
    "🗂️ Đính kèm nhiều hồ sơ": "Tso rau ntau phau",
    "Trên 1 tab": "Tso rau ib phau",
    "Tạm thời chưa đính kèm": "Tseem tsis tau tso",
    "📱 Chụp lại giấy tờ": "Thaij dua",
    "📱 Gửi lại giấy tờ": "Xa ntaub ntawv dua",  # BẢN NHÁP chờ anh Dư soát ("xa" = gửi, như "xa ntxiv")
    "📱 Mở lại màn hình điện thoại": "Qhib dua xov tooj",
    "📱 Đổi sang chụp điện thoại": "Hloov mus thaij xov tooj",
    "🖨️ Đổi sang Scan tại quầy": "Hloov mus scan",
    "🔁 Thử lại": "Ua dua",
    "🔁 Thử lập kế hoạch lại": "Npaj dua",
    "🔁 Thử tạo hồ sơ lại": "Tsim phau dua",
    "🔁 Điền lại thông tin chủ hồ sơ": "Sau dua tus tswv",
    "🔁 Điền lại": "Sau dua",
    "🔁 Điền lại thông tin": "Sau dua cov ntaub ntawv",
    "🔁 Đính kèm lại": "Muab tso dua",
    "📎 Đính kèm lại": "Muab tso dua",
    # Luồng tự động trang hộ tịch mới — ghép từ các nhãn "Hoàn tất điều chỉnh…" đã dịch.
    "✅ Đủ giấy tờ — điền & đính kèm lại": "Muab txaus lawm, sau daim foos dua, muab tso dua",
    "🔁 Đã đủ giấy tờ - Điền lại tờ khai": "Muab txaus lawm, sau daim foos dua",
    "📎 Đã đủ giấy tờ - Đính kèm lại": "Muab txaus lawm, muab tso dua",
    "🗂️ Điều chỉnh giấy tờ": "Kho cov ntaub ntawv",
    # Vòng hỏi từng ô của toàn trình (field_review). BẢN NHÁP chờ người soát — "sau ntxiv" (điền thêm), "hla" (bỏ qua),
    # "tsum" (dừng), "kho" (sửa), "lub thawv" (ô, như FILL_REPORT_REVIEW).
    "📝 Bổ sung các thông tin còn thiếu": "Sau ntxiv cov uas tshuav",
    "⏭️ Bỏ qua ô này": "Hla lub thawv no",
    "⏹️ Dừng bổ sung": "Tsum nug",
    "↩️ Sửa ô vừa điền": "Kho lub thawv tas los",
    "🔄 Tải lại danh sách xã": "Ua dua cov npe zos",
    # Nút chuyển bước / gửi hồ sơ của luồng dẫn từng bước (guidedSteps).
    "Xong, sang bước đính kèm →": "Tiav lawm, mus muab tso",
    "✅ Có, chứng thực luôn": "Yog, ua pov thawj",
    "❌ Không chứng thực thẻ này": "Tsis ua pov thawj daim no",
    # BẢN NHÁP chờ anh Dư soát — ghép "Tsis ua pov thawj" + "ntawm tus tswv ntaub ntawv" + "muab tso dua".
    "❌ Bỏ thẻ chủ hồ sơ, đính kèm lại": "Tsis ua pov thawj daim ntawm tus tswv ntaub ntawv, muab tso dua",
    "Xong, sang bước nhận kết quả →": "Tiav lawm, mus txais",
    "📨 Gửi hồ sơ": "Xa ntaub ntawv",
    # Nút của luồng tư pháp mới (trang nộp một trang).
    "📎 Đính kèm thành phần hồ sơ": "Muab ntaub ntawv tso",
    "📮 Chọn hình thức nhận kết quả": "Xaiv txoj kev txais txiaj ntsig",
    "💾 Lưu và nộp hồ sơ": "Xa ntaub ntawv",
    "🗑️ Xóa dữ liệu": "Rho tawm",
    # Tờ khai điện tử mở bằng nút "Khai tờ khai" (declarationEforms).
    "✍️ Điền tờ khai": "Sau daim foos",
    "✍️ Điền cơ quan thực hiện": "Sau qhov chaw ua",
    "🔁 Điền lại tờ khai đang mở": "Sau dua daim foos tab tom qhib",
    # Nhãn động (không nằm trong literal "label": ... của flow):
    "Kiểm tra lại trang hiện tại": "Xyuas dua nplooj no",
    # NỢ DỊCH: ghép "Ua dua" (thử lại) + "nplooj no" (trang này), chờ người soát.
    "🔄 Tải lại trang": "Ua dua nplooj no",
    "✅ Đã đưa đủ giấy tờ, xử lý đi": "Muab txaus lawm, ua mus",
    "✅ Đã đưa đủ giấy tờ, điền chủ hồ sơ đi": "Muab txaus lawm, sau tus tswv",
    "✅ Đã đưa đủ giấy tờ, điền tờ khai đi": "Muab txaus lawm, sau daim foos",
    "✅ Đã đưa đủ giấy tờ, đính kèm đi": "Muab txaus lawm, muab tso",
    "✅ Hoàn tất điều chỉnh, điền lại tờ khai": "Kho tiav lawm, sau daim foos dua",
    "✅ Hoàn tất điều chỉnh, đính kèm lại": "Kho tiav lawm, muab tso dua",
    # Ghép "Kho tiav lawm," + "Sau dua tus tswv" (Điền lại thông tin chủ hồ sơ) — cần người dịch soát.
    "✅ Hoàn tất điều chỉnh, điền lại thông tin chủ hồ sơ": "Kho tiav lawm, sau dua tus tswv",
    # Ghép "Kho tiav lawm," + "Sau dua" (Điền lại) + "muab tso dua" (Đính kèm lại) — cần người dịch soát.
    "✅ Hoàn tất điều chỉnh, điền và đính kèm lại": "Kho tiav lawm, sau dua, muab tso dua",
    # Đính kèm bổ sung hộ kinh doanh (30/11/2026) — BẢN NHÁP chờ anh Dư soát: "muab tso" (đính kèm) + "ntxiv" (thêm).
    "📎 Đính kèm bổ sung": "Muab tso ntxiv",
    "✅ Hoàn tất, đính kèm bổ sung": "Tiav lawm, muab tso ntxiv",
}

# ── Card CONSENT (xin phép xử lý dữ liệu) — bản Mông chỉ HỖ TRỢ HIỂU, bản tiếng Việt
# vẫn là bản pháp lý chính (Luật 91/2025/QH15); toàn văn Điều 4 giữ nguyên tiếng Việt.
# Khung card dùng chung 2 chế độ (điền / đính kèm):
CONSENT_UI_HMONG = {
    "title": "Tso cai kuv nyeem ntaub ntawv thiab sau daim ntawv qhia ua ntej",
    "docs_title": "Cov ntaub ntawv kuv yuav nyeem",
    "select_all": "Xaiv tag nrho",
    "legal_title": "Cai thiab luag hauj lwm ntawm tus tswv ntaub ntawv",
    "ver_note": "Qhov pom zoo raug sau tseg; pej xeem thim rov tau txhua lub sij hawm.",
}

# Nội dung theo chế độ ĐIỀN (cùng tên key với CONSENT_CARD_TEXT bản Việt):
CONSENT_CARD_HMONG = {
    "intro_md": (
        "Thaum pej xeem nias Pom zoo lawm, kuv li nyeem, muab thiab siv cov ntaub ntawv "
        "hauv qab no, sau kiag rau ntawm cov chaw nplooj ntawv qhib."
    ),
    "scope_md": (
        "Kuv tsuas nyeem cov ntaub ntawv uas pej xeem muab rau yam no xwb. "
        "Pej xeem xyuas thiab kho tau tag nrho ua ntej xa."
    ),
    "purpose_md": (
        "Lub hom phiaj: nyeem ntawv ntawm duab (OCR), kho kom raug, piv tus tswv ntaub ntawv, "
        "sau kiag daim foos thiab npaj cov file tso. Cov ntaub ntawv tsuas xa mus rau "
        "Cổng Dịch vụ công raws yam pej xeem thov xwb."
    ),
    "checks": [
        "Kuv nyeem thiab nkag siab lawm; kuv pom zoo cia Tus pab pej xeem nyeem, siv thiab "
        "sau kiag cov ntaub ntawv rau daim foos.",
        "Kuv lees tias kuv ris feem rau qhov tseeb thiab raug cai ntawm cov ntaub ntawv no.",
    ],
    "accept_label": "Pom zoo thiab sau kiag",
    "decline_label": "Tsis pom zoo · Sau tus kheej",
}

# Nội dung theo chế độ ĐÍNH KÈM (cùng tên key với CONSENT_ATTACH_CARD_TEXT bản Việt):
CONSENT_ATTACH_CARD_HMONG = {
    "intro_md": (
        "Thaum pej xeem nias Pom zoo xwb, kuv thiaj txais cov file pej xeem muab "
        "thiab muab tso rau phau ntaub ntawv ntawm Cổng Dịch vụ công."
    ),
    "scope_md": (
        "Yam no tsuas siv ib hom ntaub ntawv, tsis faib. Pej xeem xa tau ntau daim; "
        "tag nrho nyob hauv tib phau."
    ),
    "purpose_md": (
        "Lub hom phiaj: khaws ib pliag cov file hauv phiên thiab muab tso kiag rau "
        "Cổng Dịch vụ công raws pej xeem qhov thov; tsis nyeem los sau daim foos."
    ),
    "checks": [
        "Kuv nyeem thiab nkag siab lawm; kuv pom zoo cia Tus pab pej xeem txais, khaws ib pliag "
        "thiab muab tso kiag cov file kuv muab.",
        "Kuv lees tias kuv ris feem rau qhov tseeb thiab raug cai ntawm cov ntaub ntawv no.",
    ],
    "accept_label": "Pom zoo thiab muab tso kiag",
    "decline_label": "Tsis pom zoo · Muab tso tus kheej",
}

# Card "chọn cách cung cấp giấy tờ" — theo key option (qr/scan/profile).
DOC_OPTION_HMONG = {
    "qr": {"title": "Thaij duab ntawm xov tooj (luam QR)",
           "desc": "Luam QR, thaij los yog xaiv duab ntawm xov tooj"},
    "scan": {"title": "Scan ntawm chaw ua hauj lwm",
             "desc": "Muab ntaub ntawv tso rau lub tshuab scan"},
    "profile": {"title": "Siv cov khaws tseg",
                "desc": "Ua dhau lawm, tsis tas muab dua"},
}

# Nhãn bước trên thanh tiến độ — cùng key STEP_LABELS của script_vi.
STEP_LABELS_HMONG = {
    "greet": "Xaiv ntaub ntawv",
    "confirm_procedure": "Lees paub",
    "guide_login": "Nkag VNeID",
    "consent": "Tso cai siv ntaub ntawv",
    "ask_doc_method": "Xaiv kev muab",
    "qr_waiting": "Luam QR",
    "collecting_docs": "Xa ntaub ntawv",
    "owner_filling": "Sau tus tswv",
    "owner_waiting_next": "Xyuas tus tswv",
    "choosing_attach_mode": "Xaiv kev tso",
    "filling": "Sau phau ntawv",
    "reviewing": "Xyuas dua",
    "attaching": "Muab tso",
    "done": "Tiav lawm",
}

# Tên giấy tờ trong checklist phiên tải lên — theo SLOT KEY của registry.requiredDocs
# (dùng chung mọi thủ tục; thuật ngữ hành chính giữ tiếng Việt như mockup "theej Hộ tịch").
DOC_SLOT_HMONG = {
    "cccd": "Daim npav CCCD",
    "cccd_chu_ho_so": "Daim CCCD tus tswv ntaub ntawv",
    "giay_uy_quyen": "Daim ntawv tso cai (ủy quyền)",
    "cccd_nam": "CCCD tus txiv (bên nam)",
    "cccd_nu": "CCCD tus poj niam (bên nữ)",
    "cccd_cha": "CCCD leej txiv",
    "cccd_me": "CCCD leej niam",
    "to_khai": "Daim ntawv qhia",
    "khac": "Lwm yam ntaub ntawv",
    "ho_tich": "Ntawv hộ tịch qub",
    "bao_tu": "Ntawv báo tử",
    "uy_quyen": "Ntawv ủy quyền",
    "ket_hon_cha_me": "Ntawv kết hôn niam txiv",
    "giay_de_nghi": "Ntawv thov",
    "chung_sinh": "Ntawv chứng sinh",
    # BẢN NHÁP chờ anh Dư soát — "rau me nyuam" (cho con) ghép từ chữ đã có; giữ thuật ngữ "thỏa thuận quốc tịch".
    "thoa_thuan_quoc_tich": "Ntawv thỏa thuận quốc tịch rau me nyuam",
    "chung_minh_tthn": "Ntawv pov thawj hôn nhân",
    # BẢN NHÁP chờ anh Dư soát — "kuaj mob" (khám bệnh) là TỪ MỚI.
    "suc_khoe": "Ntawv kuaj mob (sức khỏe)",
    "bien_ban": "Biên bản",
}

# "Xin chào công dân!" — bong bóng cạnh robot ở màn chọn thủ tục; cắt từ câu đầu của GREET.
GREET_HELLO = "Nyob zoo pej xeem!"

GREET = {
    "md": (
        "Nyob zoo pej xeem! Kuv yog Tus pab pej xeem, pab ua cov ntaub ntawv hauv nom tswv. "
        "Pej xeem xyuas qhov chaw ua ntaub ntawv hauv qab no ces xaiv cov ntaub ntawv xav ua — "
        "nias rau daim ntawv los yog ntaus/hais lub npe."
    ),
    "tts": (
        "Nyob zoo pej xeem, kuv yog tus pab pej xeem. "
        "Pej xeem xaiv cov ntaub ntawv xav ua, nias rau daim ntawv los yog hais lub npe."
    ),
}

GREET_RETURNING = {
    "md": "Pej xeem tseem ua {procedure} tsis tau tiav. Pej xeem xav ua ntxiv los yog ua lwm yam?",
    "tts": "Pej xeem tseem ua tsis tau tiav. Pej xeem xav ua ntxiv los yog ua lwm yam?",
}

CONFIRM_PROCEDURE = {
    "md": "Pej xeem xav ua {procedure} ntawm {place}, puas yog?",
    "tts": "Pej xeem xav ua {procedure} ntawm {place}, puas yog?",
}

# NỢ DỊCH: cắt từ GREET_PROCEDURE_FIRST, chờ người soát.
GREET_START_ONLY = {
    "md": "Pej xeem xaiv cov ntaub ntawv xav ua hauv qab no — nias rau daim ntawv los yog hais lub npe.",
    "tts": "Pej xeem xaiv cov ntaub ntawv xav ua hauv qab no, nias rau daim ntawv los yog hais lub npe.",
}
GREET_PROCEDURE_FIRST = {
    "md": (
        "Nyob zoo pej xeem! Kuv yog Tus pab pej xeem, pab ua cov ntaub ntawv hauv nom tswv. "
        "Pej xeem xaiv cov ntaub ntawv xav ua hauv qab no — nias rau daim ntawv los yog "
        "ntaus/hais lub npe."
    ),
    "tts": (
        "Nyob zoo pej xeem, kuv yog tus pab pej xeem. "
        "Pej xeem xaiv cov ntaub ntawv xav ua, nias rau daim ntawv los yog hais lub npe."
    ),
}

# BẢN NHÁP tự dịch, chờ anh Dư soát — ghép từ GREET ("Nyob zoo pej xeem", "xaiv cov ntaub ntawv xav ua"), "lub pob"
# (nút), "lwm yam" (khác) đã có; "qhib" (mở), "mam pab ntxiv" (sẽ giúp tiếp), "xaiv dua" (chọn lại) là từ mới. Lời đọc không được có chữ Việt
# nên nút Trang chủ của app (biểu tượng ngôi nhà) đọc là "lub pob duab tsev" (nút hình ngôi nhà); md giữ "Trang chủ".
KIOSK_GREET = {
    "md": (
        "Nyob zoo pej xeem! Kuv yog Tus pab pej xeem. "
        "Pej xeem xaiv cov ntaub ntawv xav ua ntawm lub kiosk, thaum daim foos qhib lawm kuv mam pab ntxiv."
    ),
    "tts": (
        "Nyob zoo pej xeem, kuv yog tus pab pej xeem. "
        "Pej xeem xaiv cov ntaub ntawv xav ua ntawm lub kiosk, thaum daim foos qhib lawm kuv mam pab ntxiv. "
        "Xav ua lwm yam, pej xeem nias lub pob duab tsev ntawm lub kiosk."
    ),
}
KIOSK_CHOOSE_ON_APP = {
    "md": "Pej xeem xaiv cov ntaub ntawv xav ua ntawm lub kiosk. Thaum daim foos qhib lawm, kuv mam pab ntxiv.",
    "tts": "Pej xeem xaiv cov ntaub ntawv xav ua ntawm lub kiosk. Thaum daim foos qhib lawm, kuv mam pab ntxiv.",
}
KIOSK_NOT_THIS = {
    "md": "Pej xeem nias lub pob Trang chủ ntawm lub kiosk los xaiv dua cov ntaub ntawv xav ua.",
    "tts": "Pej xeem nias lub pob duab tsev ntawm lub kiosk los xaiv dua cov ntaub ntawv xav ua.",
}
KIOSK_HOME_HINT = {
    "md": "Xav ua lwm yam, pej xeem nias lub pob Trang chủ ntawm lub kiosk.",
    "tts": "Xav ua lwm yam, pej xeem nias lub pob duab tsev ntawm lub kiosk.",
}

CONFIRM_PROCEDURE_WITH_LOCATION = {
    "md": (
        "Pej xeem ua {procedure} ntawm {place} — puas yog? Yog lawm ces nias "
        "Đồng ý; tsis yog ces xaiv dua hauv qab no ces nias Đồng ý."
    ),
    "tts": "Pej xeem ua {procedure} ntawm {place} — puas yog? Yog lawm ces nias lub pob Pom zoo.",
}

PROCEDURE_NOT_RECOGNIZED = {
    "md": "Kuv tsis paub yam pej xeem xav ua. Pej xeem nias xaiv hauv qab no los yog hais dua lub npe.",
    "tts": "Kuv tsis paub yam pej xeem xav ua. Pej xeem xaiv hauv qab no los yog hais dua lub npe.",
}

# Dùng lại câu "chưa nhận ra thủ tục, chọn bên dưới hoặc nói lại" — các nút gợi ý nằm ngay dưới.
PROCEDURE_UNCLEAR = {
    "md": "Kuv tsis paub yam pej xeem xav ua. Pej xeem nias xaiv hauv qab no los yog hais dua lub npe.",
    "tts": "Kuv tsis paub yam pej xeem xav ua. Pej xeem xaiv hauv qab no los yog hais dua lub npe.",
}

# Câu chưa hiểu / chưa chắc nơi làm: ghép từ các câu đã dịch ("Kuv tsis nkag siab." + "Pej xeem nias
# xaiv hauv qab no los yog hais dua"). Phần liệt kê nút/xã là chữ Việt nên chỉ hiện ở khối tiếng Việt.
VOICE_NOT_UNDERSTOOD = {
    "md": "Kuv tsis nkag siab. Pej xeem nias xaiv hauv qab no los yog hais dua.",
    "tts": "Kuv tsis nkag siab. Pej xeem xaiv hauv qab no los yog hais dua.",
}
VOICE_NOT_UNDERSTOOD_OPTIONS = VOICE_NOT_UNDERSTOOD
PLACE_WARD_UNCLEAR = VOICE_NOT_UNDERSTOOD
PLACE_NOT_HEARD = VOICE_NOT_UNDERSTOOD
PLACE_ASK_WARD = VOICE_NOT_UNDERSTOOD  # "làm ở phường khác" chưa nêu tên — BẢN NHÁP chờ anh Dư soát

GUIDE_LOGIN = {
    "md": (
        "Kuv tab tom coj pej xeem mus rau nplooj ntawv. Yog nplooj ntawv nug kev nkag, "
        "pej xeem qhib app VNeID hauv xov tooj, xaiv Quét QR, ces luam tus QR ntawm npo. "
        "Nkag tau lawm kuv qhia ntxiv."
    ),
    "tts": (
        "Pej xeem qhib app VNeID hauv xov tooj, xaiv luam QR, ces luam tus QR ntawm npo kom nkag tau. "
        "Nkag tau lawm kuv qhia ntxiv."
    ),
}

# BẢN NHÁP chờ anh Dư soát: cổng hộ kinh doanh chưa đăng nhập → bấm nút ĐĂNG NHẬP góc trên bên phải.
HKD_GUIDE_LOGIN = {
    "md": (
        "Yog nplooj ntawv tseem tsis tau nkag, pej xeem nias lub khawm ĐĂNG NHẬP nyob ces kaum sab xis "
        "saum npo, ces nkag nrog VNeID."
    ),
    "tts": (
        "Yog nplooj ntawv tseem tsis tau nkag, pej xeem nias lub khawm nkag nyob ces kaum sab xis "
        "saum npo, ces nkag nrog vi en ai di."
    ),
}

GUIDE_AGENCY_SELECT = {
    "md": (
        "Kuv tab tom qhib nplooj ntawv {procedure}. Kuv yuav xaiv qhov chaw ua "
        "({ward}, {province}) thiab nias Nộp trực tuyến pab pej xeem."
    ),
    "tts": "Kuv yuav xaiv qhov chaw ua {ward} {province} thiab xa online pab pej xeem.",
}

# BẢN NHÁP chờ anh Dư soát — câu ghép từ GUIDE_AGENCY_SELECT ngay trên (bỏ phần chọn xã, tỉnh).
GUIDE_AGENCY_DIRECT = {
    "md": (
        "Kuv tab tom qhib nplooj ntawv {procedure}. Kuv yuav nias Nộp hồ sơ, Nộp trực tuyến thiab Nộp hồ sơ "
        "ntawm Cổng dịch vụ công Bộ Công an pab pej xeem."
    ),
    "tts": "Kuv yuav nias xa ntaub ntawv online pab pej xeem.",
}

# BẢN NHÁP chờ anh Dư soát — đính kèm cùng trang eForm Bộ Công an (thị thực 1.001194).
WAIT_ATTACHMENT_SAME_PAGE_BCA = {
    "md": "Tam sim no kuv muab cov ntaub ntawv txuas rau Thành phần hồ sơ hauv qab no, pej xeem tos me ntsis.",
    "tts": "Tam sim no kuv muab cov ntaub ntawv txuas rau hauv qab no, pej xeem tos me ntsis.",
}

# BẢN NHÁP chờ anh Dư soát — điền xong hỏi trước khi đính cùng trang (askBeforeAttach), ghép từ REVIEW_ATTACHMENT_ACTION.
REVIEW_ATTACHMENT_SAME_PAGE_BCA = {
    "md": "Xyuas tiav lawm, ces nias Đính kèm giấy tờ kom kuv txuas rau Thành phần hồ sơ hauv qab no. Tsis yog ces hais "
          "Điền lại tờ khai.",
    "tts": " Xyuas tiav lawm ces nias lub pob muab ntaub ntawv tso kom kuv ua.",
}

# BẢN NHÁP chờ anh Dư soát.
ATTACH_DONE_SAME_PAGE_BCA = {
    "md": "Kuv txuas tiav {attached} daim ntawv lawm. Pej xeem xaiv qhov chaw txais ntawv, ces nias Đồng ý và tiếp tục.",
    "tts": "Kuv txuas tiav lawm. Pej xeem xaiv qhov chaw txais ntawv, ces nias lub pob Pom zoo.",
}

# BẢN NHÁP chờ anh Dư soát — trang xác nhận + nút Nộp hồ sơ eForm Bộ Công an (thị thực 1.001194).
BCA_NTH_CONFIRM_GUIDE = {
    "md": "Pej xeem sau Mã xác nhận, nias lub npov Tôi xin chịu trách nhiệm, ces nias Nộp hồ sơ hauv qab no.",
    "tts": "Pej xeem sau tus lej, nias lub npov, ces nias lub pob Xa ntaub ntawv hauv qab no.",
}
BCA_NTH_CONFIRM_MANUAL = {
    "md": "Pej xeem sau Mã xác nhận, nias lub npov Tôi xin chịu trách nhiệm, ces nias Nộp hồ sơ hauv qab nplooj ntawv.",
    "tts": "Pej xeem sau tus lej, nias lub npov, ces nias lub pob Xa ntaub ntawv.",
}
BCA_NTH_SUBMITTING = {
    "md": "Kuv tab tom nias Nộp hồ sơ.",
    "tts": "Kuv tab tom nias lub pob Xa ntaub ntawv.",
}
BCA_NTH_MISSING_CAPTCHA = {
    "md": "Pej xeem tseem tsis tau sau Mã xác nhận. Sau tas ces nias Nộp hồ sơ dua.",
    "tts": "Pej xeem tseem tsis tau sau tus lej. Sau tas ces nias dua.",
}
BCA_NTH_MISSING_COMMIT = {
    "md": "Pej xeem tseem tsis tau nias lub npov Tôi xin chịu trách nhiệm. Nias tas ces nias Nộp hồ sơ dua.",
    "tts": "Pej xeem tseem tsis tau nias lub npov. Nias tas ces nias dua.",
}
BCA_NTH_CONFIRM_ASK = {
    "md": "Lub vev xaib nug dua — pej xeem nias Đồng ý.",
    "tts": "Lub vev xaib nug dua, pej xeem nias lub pob Pom zoo.",
}
BCA_NTH_SUBMIT_BLOCKED = {
    "md": "⚠️ Lub vev xaib tseem tsis tau txais. Pej xeem kho ces nias Nộp hồ sơ dua.",
    "tts": "Lub vev xaib tseem tsis tau txais. Pej xeem kho ces nias dua.",
}
BCA_NTH_NO_BUTTON = {
    "md": "Kuv tsis pom Nộp hồ sơ. Pej xeem nqes mus hauv qab ces nias dua.",
    "tts": "Kuv tsis pom lub pob. Pej xeem nqes mus hauv qab ces nias dua.",
}
BCA_NTH_NO_ENGINE = {
    "md": "Nplooj ntawv tsis txais kuv cov lus. Pej xeem nias Nộp hồ sơ hauv qab.",
    "tts": "Pej xeem nias lub pob Xa ntaub ntawv hauv qab.",
}

# BẢN NHÁP chờ anh Dư soát.
AGENCY_DIRECT_FAILED = {
    "md": "⚠️ Kuv nias tsis tau. Pej xeem nias Nộp hồ sơ, ces nias Nộp trực tuyến.",
    "tts": "Kuv nias tsis tau. Pej xeem nias lub pob Xa ntaub ntawv, ces nias lub pob Xa ntaub ntawv.",
}

# BẢN NHÁP chờ anh Dư soát.
BCA_TTHC_FAILED = {
    "md": "Kuv nias tsis tau Nộp hồ sơ. Pej xeem nias Nộp hồ sơ ntawm nplooj ntawv pab kuv.",
    "tts": "Kuv nias tsis tau. Pej xeem nias lub pob Xa ntaub ntawv ntawm nplooj ntawv pab kuv.",
}

AGENCY_MANUAL_GUIDE = {
    "md": (
        "Pej xeem xaiv qhov chaw ua (xeev/zos) ntawm nplooj ntawv ces nias mus ntxiv. "
        "Txog kauj ruam sau ntawv kuv qhia ntxiv tam sim."
    ),
    "tts": "Pej xeem xaiv xeev thiab zos ntawm nplooj ntawv ces nias mus ntxiv. Txog kauj ruam sau ntawv kuv qhia ntxiv.",
}

AGENCY_AUTOFILL_GUIDE = {
    "md": (
        "Kuv xaiv qhov chaw ua pab pej xeem raws qhov chaw nyob {ward}, {province}. "
        "Tiav lawm pej xeem nias Chuyển bước tiếp theo."
    ),
    "tts": "Kuv xaiv qhov chaw ua pab pej xeem raws qhov chaw nyob. Tiav lawm pej xeem nias mus kauj ruam tom ntej.",
}

# NỢ DỊCH: chưa có bản dịch câu "trang VNeID chưa hiện mã QR, tải lại trang" — tạm dùng câu nhắc nhập
# VNeID có sẵn (LOGIN_STILL_REQUIRED) + "F5"; chờ người dịch.
LOGIN_QR_MISSING = {
    "md": "Nplooj ntawv tseem nyob kauj ruam nkag VNeID. Pej xeem nias F5 los yog nkag kom tiav.",
    "tts": "Nplooj ntawv tseem nyob kauj ruam nkag. Pej xeem nias F5 los yog nkag kom tiav.",
}
LOGIN_QR_MISSING_F5 = LOGIN_QR_MISSING
QR_LOGIN_GUIDE = {
    "md": (
        "Kuv xaiv qhov chaw {ward}, {province} tiav thiab qhib kauj ruam nkag lawm. "
        "Pej xeem qhib app VNeID hauv xov tooj, xaiv Quét QR, luam tus QR ntawm npo kom nkag. "
        "Tiav lawm kuv qhia ntxiv."
    ),
    "tts": (
        "Pej xeem qhib app VNeID, xaiv luam QR, ces luam tus QR ntawm npo kom nkag tau. "
        "Tiav lawm kuv qhia ntxiv."
    ),
}

VNEID_LOGIN_CODE_GUIDE = {
    "md": "Pej xeem ntaus tus lej lees paub raws npo, ces nias Xác nhận mus ntxiv.",
    "tts": "Pej xeem ntaus tus lej lees paub raws npo, ces nias lees paub mus ntxiv.",
}

VNEID_DATA_SHARING_GUIDE = {
    "md": (
        "Pej xeem kos lub thawv lees paub, nias Xác nhận chia sẻ, "
        "ces ntaus 6 tus lej passcode ntawm app VNeID mus ntxiv."
    ),
    "tts": (
        "Pej xeem kos lub thawv lees paub, nias lees paub sib qhia, "
        "ces ntaus rau tus lej passcode ntawm app VNeID."
    ),
}

VNEID_PASSCODE_GUIDE = {
    "md": "Pej xeem ntaus 6 tus lej passcode VNeID rau npo, ces nias Xác nhận mus ntxiv.",
    "tts": "Pej xeem ntaus rau tus lej passcode VNeID, ces nias lees paub mus ntxiv.",
}

WAIT_LOGIN_REMIND = {
    "md": (
        "Kuv tos pej xeem nkag VNeID — qhib app ces luam QR. "
        "Yog nkag tau lawm tab sis kuv tsis pom, pej xeem nias lub pob hauv qab."
    ),
    "tts": "Kuv tos pej xeem nkag. Yog nkag tau lawm, pej xeem nias lub pob ntawm npo.",
}

LOGIN_STILL_REQUIRED = {
    "md": "Nplooj ntawv tseem nyob kauj ruam nkag VNeID. Pej xeem nkag kom tiav; nkag tau lawm kuv paub tam sim.",
    "tts": "Nplooj ntawv tseem nyob kauj ruam nkag. Pej xeem nkag kom tiav, kuv yuav paub tam sim.",
}

PORTAL_NOT_READY = {
    "md": "Nplooj ntawv tseem tsis tau txog qhov ua ntaub ntawv. Pej xeem ua raws cov kauj ruam; txog lawm kuv paub tam sim.",
    "tts": "Nplooj ntawv tseem tsis tau txog. Pej xeem ua mus ntxiv, txog lawm kuv paub tam sim.",
}

WAIT_PORTAL_REMIND = {
    "md": "Kuv tos nplooj ntawv hloov mus rau kauj ruam sau ntawv. Yog pom daim foos lawm tab sis kuv tsis pom, nias lub pob hauv qab.",
    "tts": "Kuv tos nplooj ntawv hloov mus rau kauj ruam sau ntawv. Yog pom lawm, pej xeem nias lub pob ntawm npo.",
}

WAIT_ATTACH_PORTAL_REMIND = {
    "md": "Kuv tos nplooj ntawv hloov mus rau Thành phần hồ sơ. Yog pom lawm tab sis kuv tsis pom, nias lub pob hauv qab.",
    "tts": "Kuv tos nplooj ntawv hloov mus. Yog pom lawm, pej xeem nias lub pob ntawm npo.",
}

AGENCY_SELECT_FAILED = {
    "md": "Kuv xaiv tsis tau qhov chaw. Pej xeem xaiv {ward}, {province} kiag ces nias Đồng ý.",
    "tts": "Kuv xaiv tsis tau. Pej xeem xaiv kiag ces nias pom zoo.",
}

# Nợ dịch: câu Việt còn nói "đúng thẻ có dòng {card}, thẻ đầu là của Sở" — chưa có bản dịch câu
# đó; tên thẻ là chữ Việt nên không được nhúng placeholder vào đây. Tạm ghép từ câu có sẵn.
AGENCY_CARD_MANUAL_GUIDE = {
    "md": "Pej xeem xaiv {area} kiag ces nias Đồng ý, ces nias Nộp trực tuyến.",
    "tts": "Pej xeem xaiv kiag ces nias pom zoo, ces nias lub pob Xa ntaub ntawv.",
}

AGENCY_CARD_MISSING = {
    "md": "Kuv xaiv tsis tau. Pej xeem nias Nộp trực tuyến kiag.",
    "tts": "Kuv xaiv tsis tau. Pej xeem nias lub pob Xa ntaub ntawv kiag.",
}

# BẢN NHÁP ghép từ chữ đã có (kos lub thawv = tích ô, hauv qab = bên dưới, los yog = hoặc, qhov chaw ua = cơ quan
# thực hiện) — chờ người bản ngữ soát. Tên cơ quan là chữ Việt nên lời đọc không nhúng {agency}.
SO_AGENCY_MANUAL_GUIDE = {
    "md": ("Pej xeem xaiv {province}, kos lub thawv Sở, ces xaiv {agency} hauv qab, ces nias Nộp hồ sơ "
           "(los yog Đồng ý), ces nias Nộp trực tuyến."),
    "tts": ("Pej xeem xaiv xeev, kos lub thawv xeev, ces xaiv qhov chaw ua hauv qab, ces nias lub pob Xa ntaub ntawv, "
            "ces nias lub pob Xa ntaub ntawv."),
}

# BẢN NHÁP chờ anh Dư soát — chặng cổng tỉnh (Quảng Ninh), ghép từ câu đã có (nkag VNeID, xaiv tsis tau, nias kiag).
PROVINCE_PORTAL_LOGIN = {
    "md": "Cổng dịch vụ công {province} kom nkag dua. Pej xeem nias Đăng nhập bằng VNeID ces luam QR kom nkag. "
          "Tiav lawm kuv pab ntxiv.",
    "tts": "Pej xeem nias lub pob nkag ces luam QR kom nkag. Tiav lawm kuv pab ntxiv.",
}

PROVINCE_ROW_MANUAL = {
    "md": "Pej xeem nias Nộp hồ sơ ntawm {row}.",
    "tts": "Pej xeem nias lub pob Xa ntaub ntawv kiag.",
}

PROVINCE_ROW_FAILED = {
    "md": "Kuv xaiv tsis tau. Pej xeem nias Nộp hồ sơ ntawm {row}.",
    "tts": "Kuv xaiv tsis tau. Pej xeem nias lub pob Xa ntaub ntawv kiag.",
}

PROVINCE_INFO_MANUAL = {
    "md": "Pej xeem xaiv {agency} ces nias Xác nhận.",
    "tts": "Pej xeem xaiv kiag ces nias lub pob lees paub.",
}

GUIDE_LOGIN_NO_URL = {
    "md": "Kuv tsis muaj txoj kev mus rau nplooj ntawv {procedure}. Pej xeem qhib nplooj ntawv ntawm cổng dịch vụ công; kuv pom lawm yuav pab ntxiv.",
    "tts": "Pej xeem qhib nplooj ntawv ntawm lub vev xaib, kuv pom lawm yuav pab ntxiv.",
}

# NỢ DỊCH: ghép "Kuv" (em) + "hais dua" (nói lại) từ các câu đã dịch, chờ người soát.
REPEAT_LAST = {
    "md": "Kuv hais dua.",
    "tts": "Kuv hais dua. ",
}

# NỢ DỊCH: cắt phần hỏi cách gửi của ASK_DOC_METHOD, chờ người soát.
ASK_DOC_METHOD_AGAIN = {
    "md": "Pej xeem xav muab ntaub ntawv li cas? Xaiv ib txoj hauv qab no:",
    "tts": "Pej xeem xav muab li cas? Thaij duab ntawm xov tooj los yog scan ntawm chaw?",
}

ASK_DOC_METHOD = {
    "md": (
        "Ua {procedure} pej xeem npaj cov ntaub ntawv raws daim ntawv teev saum npo. "
        "Pej xeem xav muab ntaub ntawv li cas? Xaiv ib txoj hauv qab no:"
    ),
    "tts": (
        "Pej xeem npaj cov ntaub ntawv raws daim ntawv teev saum npo. "
        "Pej xeem xav muab li cas? Thaij duab ntawm xov tooj los yog scan ntawm chaw?"
    ),
}

INTRO_FORM_REACHED = {"md": "Txog nplooj sau ntawv lawm.", "tts": "Txog nplooj sau ntawv lawm."}
INTRO_OWNER_REACHED = {"md": "Txog kauj ruam tus tswv ntaub ntawv lawm.", "tts": "Txog kauj ruam tus tswv ntaub ntawv lawm."}
INTRO_AUTHORIZATION_SCAN_REACHED = {
    "md": (
        "Txog kauj ruam Thông tin người nộp hồ sơ thiab ủy quyền lawm. Vim Đối tượng thực hiện "
        "yog Người khác ủy quyền, kuv yuav sau ob pawg: Thông tin người nộp hồ sơ thiab "
        "Thông tin ủy quyền cá nhân."
    ),
    "tts": (
        "Txog kauj ruam sau tus neeg xa ntaub ntawv thiab daim ntawv tso cai lawm. Kuv yuav sau ob pawg: tus neeg xa ntaub ntawv thiab daim ntawv tso cai."
    ),
}

INTRO_OWNER_SCAN_REACHED = {
    "md": "Txog kauj ruam tus tswv ntaub ntawv lawm. Kuv yuav sau tus tswv ntaub ntawv ua ntej.",
    "tts": "Txog kauj ruam tus tswv ntaub ntawv lawm. Kuv yuav sau tus tswv ntaub ntawv ua ntej.",
}
INTRO_ATTACH_REACHED = {"md": "Txog kauj ruam Thành phần hồ sơ lawm.", "tts": "Txog kauj ruam muab ntaub ntawv tso lawm."}

OWNER_INFO_GUIDE = {
    "md": (
        "Pej xeem sau tus tswv ntaub ntawv (xov tooj, email, chaw nyob) ces nias mus ntxiv "
        "kom mus kauj ruam sau ntawv. Txog lawm kuv qhia ntxiv tam sim."
    ),
    "tts": "Pej xeem sau xov tooj, email, chaw nyob, ces nias mus ntxiv. Txog lawm kuv qhia ntxiv.",
}

OWNER_INFO_ATTACH_GUIDE = {
    "md": (
        "Pej xeem sau tus tswv ntaub ntawv (xov tooj, email, chaw nyob) ces nias mus ntxiv. "
        "Nplooj ntawv yuav mus rau Thành phần hồ sơ, kuv qhia muab ntaub ntawv tso tam sim."
    ),
    "tts": "Pej xeem sau xov tooj, email, chaw nyob ces nias mus ntxiv. Kuv qhia muab ntaub ntawv tso tam sim.",
}

DOCS_COMPLETE_OWNER = {
    "md": "Kuv txais tau {files_count} daim lawm, tab tom nrhiav tus tswv ntaub ntawv…",
    "tts": "Kuv txais tau ntaub ntawv lawm, tab tom nrhiav tus tswv ntaub ntawv.",
}
OWNER_PROCESSING = {
    "md": "Kuv tab tom piv lub npe thiab tus lej ntawm tus tswv ntaub ntawv, tos ib pliag…",
    "tts": "Kuv tab tom piv tus tswv ntaub ntawv, tos ib pliag.",
}
OWNER_FIELDS_READY = {
    "md": "Kuv pom tus tswv ntaub ntawv lawm thiab nrhiav tau {count} qhov. Kuv sau rau nplooj ntawv tam sim.",
    "tts": "Kuv pom tus tswv ntaub ntawv lawm, kuv sau rau tam sim.",
}
OWNER_FIELDS_UNMATCHED = {
    "md": "Cov ntaub ntawv tsis muaj qhov phim tus tswv ntaub ntawv. Pej xeem sau cov thawv tseem khoob.",
    "tts": "Cov ntaub ntawv tsis muaj qhov phim. Pej xeem sau cov thawv tseem khoob.",
}
OWNER_FIELDS_EMPTY = {
    "md": "Kuv tsis paub meej tus tswv ntaub ntawv, kuv tsis sau. Pej xeem sau ntxiv ces nias mus kauj ruam tom ntej.",
    "tts": "Kuv tsis paub meej tus tswv, kuv tsis sau. Pej xeem sau ntxiv ces nias mus kauj ruam tom ntej.",
}
OWNER_PIPELINE_ERROR = {
    "md": "Kuv nyeem tsis tau tus tswv ntaub ntawv. Pej xeem sau qhov tseem khoob ces nias mus kauj ruam tom ntej.",
    "tts": "Kuv nyeem tsis tau. Pej xeem sau qhov tseem khoob ces nias mus kauj ruam tom ntej.",
}
OWNER_FILL_DONE = {
    "md": "Kuv sau tiav lawm. Pej xeem xyuas ces nias mus kauj ruam tom ntej.",
    "tts": "Kuv sau tiav lawm. Pej xeem xyuas ces nias mus kauj ruam tom ntej.",
}
OWNER_FILL_NOT_APPLIED = {
    "md": "Kuv nyeem tau lawm tab sis nplooj ntawv tsis txais. Pej xeem nyob nplooj no thiab xaiv sau dua tus tswv ntaub ntawv.",
    "tts": "Nplooj ntawv tsis txais. Pej xeem nyob nplooj no thiab xaiv sau dua.",
}
MAIN_FORM_PROCESSING = {
    "md": "Tam sim no kuv yuav sau daim foos pab pej xeem.",
    "tts": "Tam sim no kuv yuav sau daim foos pab pej xeem.",
}
WAIT_ATTACHMENT_PAGE = {
    "md": "Xyuas tiav lawm, pej xeem hloov mus Thành phần hồ sơ; nplooj qhib kuv muab ntaub ntawv tso tam sim.",
    "tts": " Xyuas tiav lawm pej xeem hloov mus rau qhov muab ntaub ntawv tso. Nplooj qhib kuv ua tam sim.",
}
REVIEW_ATTACHMENT_ACTION = {
    "md": "Xyuas tiav lawm, pej xeem hloov mus Thành phần hồ sơ, ces nias Đính kèm giấy tờ hauv Tus pab kom kuv ua.",
    "tts": " Xyuas tiav lawm pej xeem hloov mus, ces nias lub pob muab ntaub ntawv tso kom kuv ua.",
}

CONSENT_INTRO = {
    "md": (
        "Ua ntej txais thiab nyeem ntaub ntawv, kuv xav tau pej xeem tso cai siv cov ntaub ntawv. "
        "Pej xeem nyeem daim npav hauv qab, kos 2 lub thawv, ces nias Đồng ý. "
        "Tsis pom zoo ces xaiv Tự nhập — kuv yuav tsis nyeem."
    ),
    "tts": (
        "Ua ntej txais thiab nyeem ntaub ntawv, kuv xav tau pej xeem tso cai. "
        "Pej xeem nyeem daim npav, kos ob lub thawv, ces nias pom zoo. "
        "Tsis pom zoo ces xaiv sau kiag, kuv yuav tsis nyeem."
    ),
}

CONSENT_ATTACH_INTRO = {
    "md": (
        "Ua ntej txais thiab muab ntaub ntawv tso, kuv xav tau pej xeem tso cai siv cov ntaub ntawv. "
        "Pej xeem nyeem daim npav hauv qab, kos 2 lub thawv, ces nias Đồng ý."
    ),
    "tts": "Ua ntej txais ntaub ntawv, kuv xav tau pej xeem tso cai. Pej xeem nyeem daim npav, kos ob lub thawv, ces nias pom zoo.",
}

CONSENT_ACCEPTED = {
    "md": "Kuv khaws pej xeem qhov pom zoo lawm.",
    "tts": "Kuv khaws pej xeem qhov pom zoo lawm.",
}

CONSENT_DECLINED = {
    "md": (
        "Kuv hwm pej xeem qhov txiav txim. Kuv yuav tsis nyeem tsis siv ib daim ntawv twg. "
        "Pej xeem sau daim foos kiag; thaum twg xav tau kuv pab, nias Xem lại và đồng ý."
    ),
    "tts": "Kuv hwm pej xeem qhov txiav txim, kuv yuav tsis nyeem ib daim twg. Xav tau kuv pab, nias saib dua thiab pom zoo.",
}

CONSENT_RESHOW = {
    "md": "Pej xeem nyeem dua daim ntawv tso cai hauv qab ces lees paub.",
    "tts": "Pej xeem nyeem dua daim ntawv tso cai ces lees paub.",
}

CONSENT_REMIND = {
    "md": "Pej xeem lees paub daim npav tso cai saum toj — pom zoo ces kos 2 lub thawv ces nias Đồng ý, tsis pom zoo ces xaiv Tự nhập.",
    "tts": "Pej xeem lees paub daim npav tso cai. Pom zoo ces kos ob lub thawv ces nias pom zoo, tsis pom zoo ces xaiv sau kiag.",
}

QR_WAITING = {
    "md": "Pej xeem qhib lub koob thaij duab ntawm xov tooj, luam tus QR hauv qab — xov tooj yuav qhib nplooj thaij duab ntaub ntawv.",
    "tts": "Pej xeem qhib lub koob thaij duab ntawm xov tooj, luam tus QR ntawm npo kom xa duab tau.",
}

MOBILE_CONNECTED = {
    "md": (
        "Xov tooj txuas tau lawm. Pej xeem thaij ib daim zuj zus raws daim ntawv teev "
        "(CCCD thaij ob sab), los yog xaiv duab muaj lawm — kuv paub thiab qhia tam sim."
    ),
    "tts": "Xov tooj txuas tau lawm. Pej xeem thaij ib daim zuj zus, daim CCCD thaij ob sab. Kuv txais tau kuv qhia tam sim.",
}

MOBILE_CONNECTED_ATTACH = {
    "md": "Xov tooj txuas tau lawm. Pej xeem thaij los yog xaiv tag nrho cov ntaub ntawv, tiav ces nias Gửi tất cả ntawm xov tooj.",
    "tts": "Xov tooj txuas tau lawm. Pej xeem thaij los yog xaiv tag nrho, tiav ces nias xa tag nrho.",
}

DOCS_COMPLETE_NEXT_STEP = {
    "md": "Kuv txais tau {files_count} daim lawm. Kuv tab tom nyeem thiab npaj sau rau daim foos — li ib nrab feeb, tos kuv ib pliag…",
    "tts": "Kuv txais tau ntaub ntawv lawm. Kuv tab tom nyeem thiab npaj sau rau daim foos, tos kuv ib pliag.",
}

ATTACH_MODE_PRESET_SPLIT = {
    "md": "\n\nRaws li **Cài đặt**, kuv yuav faib **ib daim ib phau** ntaub ntawv.",
    "tts": " Kuv yuav faib ib daim ib phau ntaub ntawv.",
}

WAIT_ATTACHMENT_SAME_PAGE = {
    "md": ("\n\nTam sim no kuv hloov mus rau **Thành phần hồ sơ** ces muab ntaub ntawv "
           "tso rau phau ntaub ntawv — pej xeem tos ib pliag."),
    "tts": " Tam sim no kuv hloov mus rau kauj ruam muab ntaub ntawv ces muab ntaub ntawv tso. Pej xeem tos ib pliag.",
}

# NỢ DỊCH (20/11/2026): ghép từ cụm đã dịch ("nias … kom mus rau", ATTACH_REQUEST_ON_DECLARATION "txog lawm kuv muab
# tso kiag"), bỏ vế "cổng báo thiếu gì thì nói lại"; chờ người soát. eForm Nth Bộ Công an, bấm "Đính kèm giấy tờ".
BCA_NTH_NEXT_TO_ATTACH = {
    "md": "Kuv nias **Đồng ý và tiếp tục** kom mus rau **Thành phần hồ sơ**, txog lawm kuv muab ntaub ntawv tso kiag.",
    "tts": "Kuv nias lub pob Pom zoo kom mus rau kauj ruam muab ntaub ntawv, txog lawm kuv muab ntaub ntawv tso kiag.",
}

DOCS_COMPLETE_ATTACH = {
    "md": "Kuv txais tau {files_count} daim lawm. Kuv tab tom npaj muab tag nrho tso rau tib phau ntaub ntawv, tos ib pliag…",
    "tts": "Kuv txais tau ntaub ntawv lawm. Kuv npaj muab tso rau tib phau, tos ib pliag.",
}

DOCS_TARGET_UNKNOWN = {
    "md": "Kuv tsis paub pej xeem nyob kauj ruam twg. Cov ntawv txais lawm tseem nyob; pej xeem nyob nplooj yog ces nias dua lub pob hauv qab.",
    "tts": "Kuv tsis paub pej xeem nyob kauj ruam twg. Pej xeem nyob nplooj yog ces nias dua lub pob.",
}

DOCS_FORCED_MISSING = {
    "md": "Pej xeem xa {files_count} daim. Kuv nyeem thiab sau qhov muaj; tshuav dab tsi kuv nug dua. Tab tom ua, tos ib pliag…",
    "tts": "Kuv nyeem thiab sau qhov muaj, tshuav dab tsi kuv nug dua. Tos ib pliag.",
}

BUSINESS_PREPARING = {
    "md": "Kuv nkag lub vev đăng ký hộ kinh doanh lawm. Kuv yuav mus nplooj sau ntawv tam sim; pej xeem tos, tsis tas ua dab tsi.",
    "tts": "Kuv yuav mus nplooj sau ntawv tam sim, pej xeem tos ib pliag, tsis tas ua dab tsi.",
}

BUSINESS_DOCS_COMPLETE = {
    "md": "Kuv txais tau {files_count} daim lawm. Kuv tab tom nyeem thiab npaj 8 pawg ntaub ntawv, tos ib pliag…",
    "tts": "Kuv txais tau ntaub ntawv lawm, tab tom npaj yim pawg, tos ib pliag.",
}

BUSINESS_READY = {
    "md": "Kuv nyeem tiav lawm. Kuv yuav sau thiab khaws 8 pawg ib pawg zuj zus, ces muab ntaub ntawv tso. Thaum ua, pej xeem tsis txhob kov nplooj ntawv.",
    "tts": "Kuv yuav sau thiab khaws yim pawg ib pawg zuj zus. Thaum ua pej xeem tsis txhob kov nplooj ntawv.",
}

BUSINESS_DONE = {
    "md": "Kuv sau tiav {filled_pages}/{total_pages} pawg thiab tso {attached} daim lawm. Pej xeem xyuas ces nias Chuẩn bị, ces nias Nộp hồ sơ ntawm nplooj ntawv.",
    "tts": "Kuv sau tiav thiab tso ntaub ntawv lawm. Pej xeem xyuas ces nias xa ntaub ntawv.",
}

# Thành lập công ty cổng ĐKKD qua mạng (14/12/2026) — BẢN NHÁP chờ anh Dư soát, ghép từ BUSINESS_PREPARING / READY / DONE
# (bỏ "8 pawg" và nút Chuẩn bị của HkdOnline). ENTERPRISE_GUIDE_LOGIN / ENTERPRISE_NO_REDO còn nợ dịch.
ENTERPRISE_PREPARING = {
    "md": "Kuv yuav mus nplooj sau ntawv tam sim; pej xeem tos, tsis tas ua dab tsi.",
    "tts": "Kuv yuav mus nplooj sau ntawv tam sim, pej xeem tos ib pliag, tsis tas ua dab tsi.",
}

ENTERPRISE_READY = {
    "md": "Kuv nyeem tiav lawm. Kuv yuav sau thiab khaws ib pawg zuj zus, ces muab ntaub ntawv tso. Thaum ua, pej xeem tsis txhob kov nplooj ntawv.",
    "tts": "Kuv yuav sau thiab khaws ib pawg zuj zus. Thaum ua pej xeem tsis txhob kov nplooj ntawv.",
}

ENTERPRISE_DONE = {
    "md": "Kuv sau tiav {filled_pages}/{total_pages} pawg thiab tso {attached} daim lawm. Pej xeem xyuas ces nias xa ntaub ntawv ntawm nplooj ntawv.",
    "tts": "Kuv sau tiav thiab tso ntaub ntawv lawm. Pej xeem xyuas ces nias xa ntaub ntawv.",
}

# Đính kèm bổ sung hộ kinh doanh (30/11/2026) — BẢN NHÁP chờ anh Dư soát, ghép từ BUSINESS_DONE / BUSINESS_READY.
BUSINESS_ATTACH_MORE_DOCS_COMPLETE = {
    "md": "Kuv tau txais {files_count} daim lawm. Kuv tab tom cais ntaub ntawv kom muab tso ntxiv, pej xeem tos me ntsis.",
    "tts": "Kuv tau txais ntaub ntawv lawm. Pej xeem tos me ntsis.",
}

BUSINESS_ATTACH_MORE_READY = {
    "md": "Kuv tab tom muab {count} daim tshiab tso ntxiv. Thaum ua, pej xeem tsis txhob kov nplooj ntawv.",
    "tts": "Kuv tab tom muab tso ntxiv. Pej xeem tsis txhob kov nplooj ntawv.",
}

BUSINESS_ATTACH_MORE_NOTHING = {
    "md": "Tsis muaj daim tshiab twg yuav muab tso, cov twb tso lawm tseem nyob.",
    "tts": "Tsis muaj daim tshiab twg yuav muab tso.",
}

BUSINESS_ATTACH_MORE_DONE = {
    "md": "Kuv muab tso ntxiv {added} daim lawm, tag nrho muaj {attached} daim. Pej xeem xyuas ces nias Chuẩn bị, ces nias Nộp hồ sơ ntawm nplooj ntawv.",
    "tts": "Kuv muab tso ntxiv tiav lawm. Pej xeem xyuas ces nias xa ntaub ntawv.",
}

BUSINESS_STOPPED = {
    "md": "Kuv nres qhov ua kiag lawm raws pej xeem hais. Cov khaws ntawm cổng tseem nyob.",
    "tts": "Kuv nres lawm. Cov khaws tseem nyob.",
}

BUSINESS_FAILED_PROGRESS = {
    "md": "Qhov ua kiag nres ntawm ib kauj ruam. Cov khaws tseem nyob. Pej xeem nias Thử lại kom kuv ua dua.",
    "tts": "Qhov ua kiag nres lawm. Pej xeem nias ua dua kom kuv ua ntxiv.",
}

BUSINESS_FAILED = {
    "md": "Qhov sau kiag nres ntawm ib kauj ruam. Ntaub ntawv tseem nyob. Pej xeem nias Thử lại kom kuv ua ntxiv.",
    "tts": "Qhov sau kiag nres lawm. Pej xeem nias ua dua kom kuv ua ntxiv.",
}

# Ghép từ EFORM_FILLING ("Kuv tab tom …", "qhib daim foos", "tos ib pliag") — cần người dịch soát.
EFORM_OPENING = {
    "md": "Kuv tab tom qhib daim foos. Pej xeem tos ib pliag…",
    "tts": "Kuv tab tom qhib daim foos. Pej xeem tos ib pliag.",
}
EFORM_FILLING = {
    "md": "Kuv tab tom sau daim foos. Pej xeem cia daim foos qhib li qub, tos ib pliag…",
    "tts": "Kuv tab tom sau daim foos. Pej xeem cia daim foos qhib li qub, tos ib pliag.",
}
FILL_READY = {
    "md": (
        "Tiav lawm! Kuv nyeem tau {count} qhov thiab tab tom sau rau daim foos sab laug. "
        "Pej xeem xyuas — thawv daj yog kuv teeb, thawv liab yog tseem tshuav."
    ),
    "tts": "Kuv nyeem tau lawm thiab tab tom sau rau daim foos. Pej xeem xyuas, thawv daj yog kuv teeb, thawv liab yog tshuav.",
}

FILL_REPORT_REVIEW = {
    "md": "Kuv sau tau {filled} lub thawv. Pej xeem xyuas dua ces kho kiag lub twg tsis yog.",
    "tts": "Kuv sau tiav lawm. Pej xeem xyuas dua ces kho lub twg tsis yog.",
}

# BẢN NHÁP chờ anh Dư soát — giấy tờ của người khác chủ tài khoản VNeID (vi.ACCOUNT_MISMATCH).
ACCOUNT_MISMATCH = {
    "md": "⚠️ **Ntaub ntawv tsis yog ntawm tus tswv account, kuv tseem tsis tau sau.**\n\n"
          "Ntaub ntawv yog ntawm **{document}**, account VNeID yog ntawm **{account}**.\n\n"
          "Pej xeem xa ntaub ntawv ntawm **{account}**, los yog nkag VNeID ntawm **{document}** ces ua dua.",
    "tts": "Ntaub ntawv yog ntawm {document}, tsis yog ntawm {account}. Pej xeem xa ntaub ntawv ntawm {account}, los yog "
           "nkag VNeID ntawm {document} ces ua dua.",
}
PIPELINE_ERROR = {
    "md": "Kuv nyeem ntaub ntawv tsis tau. Pej xeem nias ua dua, los yog thaij duab kom pom meej dua.",
    "tts": "Kuv nyeem tsis tau. Pej xeem nias ua dua los yog thaij dua kom meej.",
}

ATTACH_PIPELINE_ERROR = {
    "md": "Kuv npaj muab ntaub ntawv tso tsis tau. Cov ntawv tseem nyob; pej xeem nias ua dua.",
    "tts": "Kuv npaj tsis tau. Cov ntawv tseem nyob, pej xeem nias ua dua.",
}

ATTACH_PLANNING = {
    "md": "Kuv tab tom npaj txoj kev muab ntaub ntawv tso, tos ib pliag…",
    "tts": "Kuv tab tom npaj, tos ib pliag.",
}

ATTACH_RUNNING = {
    "md": "Kuv tab tom muab ntaub ntawv tso rau phau ntaub ntawv. Pej xeem tos kuv ua tiav.",
    "tts": "Kuv tab tom muab ntaub ntawv tso. Pej xeem tos kuv ua tiav.",
}

ATTACH_REQUEST_ON_DECLARATION = {
    "md": "Tseem nyob nplooj sau ntawv. Pej xeem xyuas daim foos ces hloov mus Thành phần hồ sơ; mus txog kuv muab tso kiag.",
    "tts": "Tseem nyob nplooj sau ntawv. Pej xeem xyuas ces hloov mus, txog lawm kuv muab tso kiag.",
}

ATTACH_REQUEST_UNKNOWN = {
    "md": "Kuv tsis nkag siab. Pej xeem hais luv luv, piv txwv: muab ntaub ntawv tso.",
    "tts": "Kuv tsis nkag siab. Pej xeem hais luv luv, piv txwv muab ntaub ntawv tso.",
}

ATTACH_MODE_ASK = {
    "md": "Kuv txais tau {files_count} daim. Pej xeem xav muab tag nrho rau ib phau, los yog ib daim ib phau?",
    "tts": "Pej xeem xav muab tag nrho rau ib phau, los yog ib daim ib phau?",
}

# BẢN NHÁP chờ anh Dư soát — ghép từ ATTACH_MODE_ASK ("muab tag nrho rau ib phau"), nút "Tso rau ntau phau",
# KIOSK_* ("ntawm lub kiosk"); "tsis tau ua" / "tseem tsis tau tso" là bản tự dịch.
KIOSK_SPLIT_WARN = {
    "md": "Ntawm lub kiosk tsis tau ua ntau phau ntaub ntawv. Pej xeem puas xav muab tag nrho rau ib phau?",
    "tts": "Ntawm lub kiosk tsis tau ua ntau phau ntaub ntawv. Pej xeem puas xav muab tag nrho rau ib phau?",
}

KIOSK_ATTACH_LATER = {
    "md": "Kuv tseem tsis tau tso. Thaum npaj tau, pej xeem nias Trên 1 tab.",
    "tts": "Kuv tseem tsis tau tso. Thaum npaj tau, pej xeem nias lub pob tso rau ib phau.",
}

ATTACH_MODE_SELECTED = {
    "md": "Pej xeem xaiv lawm. Kuv tab tom nyeem thiab npaj, tos ib pliag…",
    "tts": "Kuv tab tom nyeem thiab npaj, tos ib pliag.",
}

ATTACH_PLAN_READY = {
    "md": "Txoj kev npaj tiav lawm — {count} qhov. Kuv tab tom muab ib daim zuj zus tso rau, tos ib pliag…",
    "tts": "Npaj tiav lawm. Kuv tab tom muab tso, tos ib pliag.",
}

ATTACH_PLAN_READY_SPLIT = {
    "md": "Txoj kev npaj tiav lawm — {count} daim. Kuv yuav muab ib daim ib phau thiab ua ib lub tab zuj zus…",
    "tts": "Npaj tiav lawm. Kuv muab ib daim ib phau, ua ib lub tab zuj zus.",
}

ATTACH_PLAN_READY_SIGNATURE_SPLIT = {
    "md": "Txoj kev npaj tiav lawm — {count} phau. Ib phau muaj ib daim ntawv ntawm STT 1; phau thib ib muaj ntxiv daim npav tus kheej ntawm STT 2.",
    "tts": "Npaj tiav lawm. Kuv ua ib phau zuj zus.",
}

ATTACH_WRONG_PAGE = {
    "md": "Pej xeem tseem nyob kauj ruam sau ntawv. Nias mus ntxiv kom mus Thành phần hồ sơ — txog lawm kuv muab ntaub ntawv tso kiag.",
    "tts": "Pej xeem nias mus ntxiv kom mus rau qhov muab ntaub ntawv tso. Txog lawm kuv ua kiag.",
}

ATTACH_PAGE_REACHED = {
    "md": "Pom kauj ruam Thành phần hồ sơ lawm. Kuv muab ntaub ntawv tso tam sim…",
    "tts": "Pom lawm. Kuv muab ntaub ntawv tso tam sim.",
}

ATTACH_NONE = {
    "md": "Kuv muab tsis tau ib daim twg. Pej xeem xyuas nplooj nyob Thành phần hồ sơ, ces nias muab tso dua.",
    "tts": "Kuv muab tsis tau. Pej xeem xyuas nplooj ces nias muab tso dua.",
}

# CHƯA CÓ BẢN DỊCH RIÊNG cho vế "bấm lại cũng vô ích, hãy sửa giấy tờ" — chỉ CẮT LẠI đúng vế đã
# được dịch ở ATTACH_NONE, không tự đặt câu Mông mới. Khối tiếng Việt phía trên vẫn nói đủ, và thà
# nói ít hơn là nói thứ công dân nghe không ra. Có bản dịch thật thì thay nguyên khối này.
ATTACH_NONE_REPEAT = {
    "md": "Kuv muab tsis tau ib daim twg.",
    "tts": "Kuv muab tsis tau.",
}

# CHƯA CÓ BẢN DỊCH RIÊNG cho câu "lượt tách hồ sơ trước còn mở ở tab khác, đóng tab đó" — cắt lại đúng vế đã dịch ở
# ATTACH_NONE (như ATTACH_NONE_REPEAT), không tự đặt câu Mông mới. Có bản dịch thật thì thay.
ATTACH_SPLIT_BUSY = {
    "md": "Kuv muab tsis tau ib daim twg.",
    "tts": "Kuv muab tsis tau.",
}

# CHƯA CÓ BẢN DỊCH RIÊNG cho câu "không có tệp nào để đính kèm, cán bộ kiểm tra giấy tờ" — cắt lại đúng vế đã dịch ở
# ATTACH_NONE (như ATTACH_NONE_REPEAT), không tự đặt câu Mông mới. Có bản dịch thật thì thay.
ATTACH_PLAN_EMPTY = {
    "md": "Kuv muab tsis tau ib daim twg.",
    "tts": "Kuv muab tsis tau.",
}

# Xác nhận nộp hồ sơ khi công dân NÓI chọn nút nộp — ghép các vế đã dịch sẵn trong file này ("xa ntaub ntawv" = gửi hồ
# sơ, "nias lub pob" = bấm nút, "hais" = nói, "yog" = đúng, "Kuv tseem tsis tau xa" = tôi chưa gửi, "Pej xeem xyuas cov
# ntaub ntawv, zoo lawm ces nias…" = công dân kiểm tra, xong thì bấm…). Không nhúng {label} (nhãn Việt) vào lời Mông.
VOICE_SUBMIT_CONFIRM = {
    "md": "Pej xeem puas xav xa ntaub ntawv? Hais yog, los yog nias lub pob Xa ntaub ntawv.",
    "tts": "Pej xeem puas xav xa ntaub ntawv? Hais yog, los yog nias lub pob Xa ntaub ntawv.",
}

VOICE_SUBMIT_CANCELLED = {
    "md": "Kuv tseem tsis tau xa. Pej xeem xyuas cov ntaub ntawv, zoo lawm ces nias Xa ntaub ntawv.",
    "tts": "Kuv tseem tsis tau xa. Pej xeem xyuas cov ntaub ntawv, zoo lawm ces nias Xa ntaub ntawv.",
}

SAME_PAGE_TWO_STEP_SUMMARY = {
    "md": ("\n\n📋 **Nhập đơn đăng ký** — sau tau {filled} lub thawv ✓ · "
           "**Tải thành phần hồ sơ** — muab tau {attached} daim ✓"),
    "tts": " Kuv sau tau cov thawv ntawm daim foos, thiab muab tau cov daim ntaub ntawv tso.",
}

ATTACH_DONE = {
    "md": "Kuv muab {attached} daim tso tiav lawm. Pej xeem xyuas zaum kawg ces nias Nộp hồ sơ — kauj ruam xa kuv cia pej xeem nias.",
    "tts": "Kuv muab tso tiav lawm. Pej xeem xyuas zaum kawg ces nias xa ntaub ntawv.",
}

ATTACH_DONE_WITH_ERRORS = {
    "md": "Kuv muab tau {attached} daim, tshuav qee daim tsis tau. Pej xeem muab kiag qhov tshuav ces nias Nộp hồ sơ.",
    "tts": "Kuv muab tau ib txhia, tshuav qee daim. Pej xeem muab kiag qhov tshuav ces xa ntaub ntawv.",
}

ATTACH_SUPPLEMENT_ASK = {
    "md": (
        "Kuv qhib dua session **{session_id}** thiab tag nrho cov ntaub ntawv qub lawm. "
        "Pej xeem saib, rho tawm los yog ntxiv file tshiab tau, ces nias kho tiav."
    ),
    "tts": "Kuv qhib dua cov ntaub ntawv lawm. Pej xeem saib, rho tawm los yog ntxiv file tshiab tau.",
}

DOCUMENT_ADJUSTMENT_WRONG_PAGE = {
    "md": "Nplooj no tsis yog Kê khai thông tin. Rov mus nplooj kê khai ces nias kho tiav.",
    "tts": "Rov mus nplooj sau ntawv ces nias kho tiav.",
}

ATTACH_SUPPLEMENT_SESSION_EXPIRED = {
    "md": "Session ntaub ntawv qub tas lawm. Pej xeem xaiv txoj kev xa thiab muab file dua.",
    "tts": "Session qub tas lawm. Pej xeem xaiv txoj kev xa file dua.",
}

ATTACH_SUPPLEMENT_AFTER_SUBMIT = {
    "md": "Cov ntaub ntawv twb xa tiav lawm, kuv hloov daim ntawv hauv phau no tsis tau lawm.",
    "tts": "Cov ntaub ntawv twb xa tiav lawm, hloov tsis tau lawm.",
}

ATTACH_ALL_FILES_EXIST = {
    "md": "Kuv xyuas tag lawm. Cov file tseem tshuav twb nyob hauv phau lawm, kuv tsis muab rov ntxiv.",
    "tts": "Cov file twb nyob hauv phau lawm, kuv tsis muab rov ntxiv.",
}
# BẢN NHÁP chờ anh Dư soát — như trên + nhắc tích ô cam kết rồi nộp (kos lub thawv = tích ô, như BCA_AGENCY_*);
# {commit} là chữ Việt nên không nhúng.
ATTACH_ALL_FILES_EXIST_COMMIT = {
    "md": ("Kuv xyuas tag lawm. Cov file tseem tshuav twb nyob hauv phau lawm, kuv tsis muab rov ntxiv. Pej xeem "
           "kos lub thawv cog lus ntawm nplooj ntawv, ces nias Nộp hồ sơ."),
    "tts": "Cov file twb nyob hauv phau lawm. Pej xeem kos lub thawv cog lus, ces nias lub pob Xa ntaub ntawv.",
}

ATTACH_SPLIT_DONE = {
    "md": "Kuv muab tiav {succeeded}/{total} phau, ib daim ib phau. Pej xeem xyuas ib lub tab zuj zus ces nias Nộp hồ sơ.",
    "tts": "Kuv muab tiav lawm, ib daim ib phau. Pej xeem xyuas ib lub tab zuj zus ces xa ntaub ntawv.",
}

ATTACH_SPLIT_DONE_WITH_ERRORS = {
    "md": "Kuv muab tau {succeeded}/{total} phau, tshuav qee phau tsis tau. Pej xeem xyuas cov tab tshuav ces muab kiag.",
    "tts": "Tshuav qee phau tsis tau. Pej xeem xyuas cov tab tshuav ces muab kiag.",
}

SCAN_PICK = {
    "md": (
        "Pej xeem muab ntaub ntawv tso rau lub maiv scan (los sis muab cov duab twb muaj/PDF "
        "hauv maiv teev), li xaiv chaw qhib file ntawm qhov chaw qhib — xaiv ntau daim ib zaug "
        "los tau, kuv paub thiab faib tsheej yam."
    ),
    "tts": "Pej xeem muab ntaub ntawv tso rau lub maiv scan los sis xaiv file hauv maiv teev. Xaiv ntau daim ib zaug los tau, kuv paub thiab faib tsheej yam.",
}

# Nối vào cuối SCAN_PICK (xem vi.SCAN_AUTO_RUN_NOTE). Trích ĐÚNG nhãn chip tiếng Mông
# "Muab txaus lawm, ua mus" để công dân dò ra nút trên màn hình.
SCAN_AUTO_RUN_NOTE = {
    "md": " Muab tag lawm, pej xeem nias **\"Muab txaus lawm, ua mus\"** hauv qab kom kuv pib ua.",
    "tts": " Muab tag lawm ces pej xeem nias lub pob Muab txaus lawm ua mus, kuv pib ua kiag.",
}

SCAN_PICK_ATTACH = {
    "md": (
        "Pej xeem muab ntaub ntawv tso rau lub tshuab scan los yog xaiv duab/PDF hauv computer. "
        "Xaiv ntau daim ib zaug los tau; tag nrho suav ua ntaub ntawv theej, tsis faib."
    ),
    "tts": "Pej xeem xaiv ib daim los ntau daim hauv computer.",
}

SCAN_PICK_OWNER = {
    "md": (
        "Pej xeem muab ib daim ib zaug tso rau lub tshuab scan ces nias lub pob Scan — muaj "
        "daim Căn cước công dân tus tswv ntaub ntawv thiab cov ntaub ntawv yuav theej. Kuv "
        "txais thiab faib raws hom pab pej xeem."
    ),
    "tts": (
        "Pej xeem muab ib daim ib zaug tso rau lub tshuab scan ces nias lub pob Scan, muaj daim "
        "daim npav tus tswv ntaub ntawv thiab cov ntaub ntawv yuav theej. Kuv txais "
        "thiab faib raws hom pab pej xeem."
    ),
}

# BẢN NHÁP chờ anh Dư soát — ghép từ DONE_SUBMITTED ("Xa tiav lawm", "thoob khiav VNeID") + nút "Tsis, xa ntxiv";
# "Paub lawm" (đã hiểu) là bản tự dịch. Con số giây hiện to trên hộp nên câu Mông không nhắc số.
LOGOUT_WARNING = {
    "md": "Xa tiav lawm. Kuv yuav thoob khiav (đăng xuất) VNeID.",
    "tts": "Xa tiav lawm. Kuv yuav thoob khiav VNeID.",
    "ok": "Paub lawm",
    "stay": "Tsis, xa ntxiv",
}

DONE_SUBMITTED = {
    "md": (
        "Pej xeem xa ntaub ntawv rau Cổng Dịch vụ công tiav lawm. "
        "Pej xeem puas xav kom kuv thoob khiav (đăng xuất) VNeID? Tsis xaiv, 2 feeb kuv thoob khiav kiag kom tiv thaiv account."
    ),
    "tts": "Xa tiav lawm. Pej xeem puas xav kom kuv thoob khiav VNeID? Tsis xaiv, ob feeb kuv thoob khiav kiag.",
}

PHONE_SUBSCRIBED = {
    "md": "Kuv khaws tus lej {phone} lawm — muaj xov tshiab kuv hu tam sim.",
    "tts": "Kuv khaws tus lej lawm, muaj xov tshiab kuv hu tam sim.",
}

PHONE_INVALID = {
    "md": "Tus lej {phone} tsis yog. Pej xeem hais dua 10 tus lej pib ntawm 0.",
    "tts": "Tus lej tsis yog. Pej xeem hais dua kaum tus lej pib ntawm xoom.",
}

DATA_DELETED = {
    "md": "Kuv rho tawm tag nrho pej xeem cov ntaub ntawv lawm. Ua tsaug uas siv!",
    "tts": "Kuv rho tawm tag nrho lawm. Ua tsaug uas siv.",
}

CHANGED_LOCATION = {
    "md": "Kuv hloov qhov chaw ua ntaub ntawv mus {ward}, {province} lawm.",
    "tts": "Kuv hloov qhov chaw ua mus {ward} {province} lawm.",
}

CHANGED_PROCEDURE_RESET = {
    "md": "Hloov mus ua lwm yam. Pej xeem xaiv cov ntaub ntawv hauv qab no:",
    "tts": "Hloov mus ua lwm yam. Pej xeem xaiv hauv qab no.",
}

OFF_SCOPE = {
    "md": "Lo lus no dhau kuv qhov paub lawm. Pej xeem xav ua yam twg hauv daim ntawv teev?",
    "tts": "Lo lus no dhau kuv qhov paub. Pej xeem xav ua yam twg hauv daim ntawv teev?",
}

FALLBACK_CLARIFY = {
    "md": "Pej xeem hais meej me ntsis — pej xeem xav {hint}, puas yog?",
    "tts": "Pej xeem hais meej me ntsis.",
}

# BẢN NHÁP chờ anh Dư soát. Hiện thành dòng nghiêng ngay dưới từng dòng tiếng Việt của thẻ.
# Nút chốt giấy tờ gọi đúng nhãn Mông trong CHIP_HMONG để công dân dò khớp chữ trên nút thật.
SCAN_GUIDE = {
    "heading": "Muab ntaub ntawv tso rau lub maiv scan",
    "body": ("Pej xeem muab ntawv tso rau lub maiv scan raws li daim duab qhia, ces nias "
             "lub pob **Scan**."),
    "alt": "Qhia scan: muab sab ntawv yuav scan tso rau hauv qab ces nias lub pob Scan.",
    "zoom": "🔍 Nias saib daim duab",
    "note": ("Muab **ib daim ib zaug** xwb — lub maiv txais kiag. Muab tag lawm ces nias "
             "**\"Muab txaus lawm, ua mus\"**."),
}

# BẢN NHÁP chờ anh Dư soát. "md" phải là MỘT đoạn (không gạch đầu dòng, không xuống dòng
# kép): extension bọc *nghiêng* nguyên đoạn như khối Mông của câu chat, mà markdown không
# in nghiêng qua nhiều dòng. Emoji để ở dòng Việt phía trên, không lặp lại.
SCAN_FEEDBACK = {
    "md": ("Kuv txais tau {count} daim ntawm lub maiv scan. Tseem muaj ntaub ntawv ces pej xeem "
           "muab ib daim ntxiv rau lub maiv, kuv txais kiag. Txaus lawm ces nias "
           "\"Muab txaus lawm, ua mus\" hauv qab kom kuv pib ua."),
    "tts": ("Kuv txais tau ib daim lawm. Tseem muaj ntaub ntawv ces pej xeem muab ntxiv rau lub "
            "maiv scan, kuv txais kiag. Txaus lawm ces nias lub pob Muab txaus lawm ua mus."),
    "ttsMore": ("Kuv txais tau ib daim ntxiv, tag nrho {count} daim. Tseem muaj ces muab ntxiv rau "
                "lub maiv scan; txaus lawm ces nias lub pob Muab txaus lawm ua mus kom kuv pib ua."),
}

# Không có LANG_OFF: chuyển VỀ tiếng Việt thì câu xác nhận phải bằng tiếng Việt.
LANG_ON = {
    "md": "Kuv qhib hais lus Hmoob lawm — kuv yuav hais thiab mloog lus Hmoob.",
    "tts": "Kuv qhib hais lus Hmoob lawm. Kuv yuav hais thiab mloog lus Hmoob.",
}

# Tên thủ tục và tên giấy tờ GIỮ NGUYÊN tiếng Việt: đó là chữ in trên giấy và trên cổng,
# công dân phải đối chiếu được. Chỉ phần dẫn dắt dịch sang tiếng Mông.
# KHÔNG nhắc lại {step}: nhãn bước có hai bản (STEP_LABELS / STEP_LABELS_HMONG) nhưng _fmt
# format md Việt và md Mông bằng CÙNG một bộ kwargs, nên nhét vào là một trong hai bản sai
# ngôn ngữ. Thanh tiến độ phía trên đã hiện cả hai bản rồi.
PROCEDURE_IN_PROGRESS = {
    "md": "Peb tab tom ua {procedure} lawm. Pej xeem ua raws kuv qhia mus ntxiv.",
    "tts": "Peb tab tom ua {procedure} lawm. Pej xeem ua raws kuv qhia mus ntxiv.",
}

# {documents_md}/{documents_tts} là tên giấy tờ tiếng Việt lấy từ registry — theo quy ước đầu
# file KHÔNG nhét vào bản Mông (đọc bằng giọng Mông thì công dân nghe không ra). Khối tiếng
# Việt ngay phía trên đã liệt kê đủ, bản Mông chỉ trỏ lên đó.
DOC_LIST_ANSWER = {
    "md": "Ua {procedure} pej xeem npaj cov ntaub ntawv teev saum npo.",
    "tts": "Pej xeem npaj cov ntaub ntawv teev saum npo.",
}

ANSWER_ONLY_DOCS_AND_STEPS = {
    "md": ("Txog {procedure}: kuv paub cov ntaub ntawv npaj thiab cov kauj ruam xa ntaub ntawv. "
           "Lwm yam pej xeem saib hauv nplooj ntawv."),
    "tts": "Lwm yam pej xeem saib hauv nplooj ntawv.",
}

# NỢ DỊCH: ghép từ cụm có sẵn ("nias lub pob hauv qab", nhãn nút "Xaiv ntxiv file"), chờ người soát.
PICK_FILES_BY_HAND = {
    "md": "Pej xeem nias lub pob **📁 Xaiv ntxiv file** hauv qab.",
    "tts": "Pej xeem nias lub pob Xaiv ntxiv file hauv qab.",
}
PICK_FILES_AGAIN = {
    "md": "Kuv qhib qhov xaiv ntaub ntawv lawm. Pej xeem xaiv ntaub ntawv ntxiv.",
    "tts": "Kuv qhib qhov xaiv ntaub ntawv lawm. Pej xeem xaiv ntxiv.",
}

BUSINESS_STILL_PROCESSING = {
    "md": "Kuv tab tom ua phau ntaub ntawv lag luam, tos ib pliag…",
    "tts": "Kuv tab tom ua phau ntaub ntawv lag luam, tos ib pliag.",
}

STILL_READING_DOCUMENTS = {
    "md": "Kuv tab tom nyeem ntaub ntawv, yuav tas lawm, tos ib pliag…",
    "tts": "Kuv tab tom nyeem ntaub ntawv, yuav tas lawm, tos ib pliag.",
}

# ── BẢN NHÁP chờ anh Dư soát ────────────────────────────────────────────────────────────
# Các template flow.py đang gọi qua _fmt nhưng trước đây thiếu twin → _fmt rơi về tiếng Việt
# và đọc bằng giọng Việt giữa phiên tiếng Mông.
#
# {options_md}/{options_tts}/{error} chứa sẵn chữ tiếng Việt lấy từ registry và từ cổng, nên
# theo quy ước đầu file KHÔNG nhét vào bản Mông — chỉ trỏ "nyob saum npo" (trên màn hình),
# nơi khối tiếng Việt ngay phía trên đã liệt kê đầy đủ. Nhãn nút của cổng (Đồng ý, Kê khai
# thông tin…) giữ nguyên tiếng Việt: công dân phải dò đúng chữ trên nút.
CHOOSE_VARIANT = {
    "md": "{procedure} txog kauj ruam xaiv qhov ua. Muaj {count} qho nyob saum npo — pej xeem xaiv ib qho.",
    "tts": "Muaj {count} qho ua. Pej xeem xaiv ib qho nyob saum npo.",
}

CHOOSE_VARIANT_REMIND = {
    "md": "Pej xeem xaiv ib qho nyob saum npo kom kuv ua tau ntxiv.",
    "tts": "Pej xeem xaiv ib qho nyob saum npo kom kuv ua tau ntxiv.",
}

VARIANT_DIALOG_AUTOFILL_GUIDE = {
    "md": "Kuv xaiv qhov {variant_label} ces nias Đồng ý kom mus rau nplooj sau ntawv.",
    "tts": "Kuv xaiv qhov {variant_label} ces nias lub pob Pom zoo kom mus rau nplooj sau ntawv.",
}

GUIDE_AGENCY_SELECT_PROVINCE = {
    "md": ("Kuv tab tom qhib nplooj ntawv {procedure}. Kuv yuav xaiv xeev {province}, "
           "nias Đồng ý ces xaiv {agency} kom xa tau ntaub ntawv."),
    "tts": ("Kuv tab tom qhib nplooj ntawv. Kuv yuav xaiv xeev {province} ces xaiv {agency} "
            "kom xa tau ntaub ntawv."),
}

# CHƯA CÓ BẢN DỊCH RIÊNG: bỏ đúng vế "kuv xaiv qhov {variant_label}" khỏi bản dịch đã có của
# MAE_AGENCY_AUTOFILL_GUIDE (hộp thoại này không có trường hợp giải quyết), không tự đặt câu Mông
# mới. Có bản dịch thật thì thay nguyên khối.
AGENCY_DEPT_DIALOG_AUTOFILL_GUIDE = {
    "md": ("Kuv xaiv xeev {province} thiab {agency}, ces nias "
           "Đồng ý và tiếp tục kom mus rau nplooj sau ntawv."),
    "tts": ("Kuv xaiv xeev {province} thiab {agency}, ces nias "
            "lub pob Pom zoo kom mus rau nplooj sau ntawv."),
}

AGENCY_WARD_DIALOG_AUTOFILL_GUIDE = {
    "md": ("Kuv xaiv {province} thiab {ward}, ces nias "
           "Đồng ý và tiếp tục kom mus rau nplooj sau ntawv."),
    "tts": ("Kuv xaiv {province} thiab {ward}, ces nias "
            "lub pob Pom zoo kom mus rau nplooj sau ntawv."),
}

MAE_AGENCY_AUTOFILL_GUIDE = {
    "md": ("Kuv xaiv xeev {province} thiab {agency}, kuv xaiv qhov {variant_label} ces nias "
           "Đồng ý và tiếp tục kom mus rau nplooj sau ntawv."),
    "tts": ("Kuv xaiv xeev {province} thiab {agency}, xaiv qhov {variant_label} ces nias "
            "lub pob Pom zoo kom mus rau nplooj sau ntawv."),
}

# Hộp thoại "Chọn trường hợp giải quyết" (cổng Bộ Xây dựng). CHƯA CÓ BẢN DỊCH RIÊNG: ghép từ các
# vế đã dịch của CHOOSE_VARIANT / CHOOSE_VARIANT_REMIND / VARIANT_DIALOG_AUTOFILL_GUIDE /
# MAE_AGENCY_FAILED, không tự đặt câu Mông mới. Lựa chọn đọc từ cổng là chữ Việt → không nhúng
# vào bản Mông (danh sách vẫn hiện ở khối Việt và trên thẻ). Có bản dịch thật thì thay nguyên khối.
CHOOSE_MAE_DIALOG = {
    "md": "{procedure} txog kauj ruam xaiv qhov ua. Pej xeem xaiv ib qho nyob saum npo kom kuv ua tau ntxiv.",
    "tts": "Pej xeem xaiv ib qho nyob saum npo kom kuv ua tau ntxiv.",
}

CHOOSE_MAE_DIALOG_REMIND = {
    "md": "Pej xeem xaiv ib qho nyob saum npo kom kuv ua tau ntxiv.",
    "tts": "Pej xeem xaiv ib qho nyob saum npo kom kuv ua tau ntxiv.",
}

# Trường hợp chia thành vài ý (maeDialogChoice.facets) và tổ hợp cổng không có: dùng lại đúng câu đã dịch ở trên.
CHOOSE_MAE_DIALOG_FACETS = CHOOSE_MAE_DIALOG
MAE_DIALOG_FACETS_NO_MATCH = CHOOSE_MAE_DIALOG_REMIND

MAE_DIALOG_AUTOFILL_GUIDE = {
    "md": "Kuv xaiv ces nias Đồng ý kom mus rau nplooj sau ntawv.",
    "tts": "Kuv xaiv ces nias lub pob Pom zoo kom mus rau nplooj sau ntawv.",
}

MAE_DIALOG_FAILED = {
    "md": ("Kuv xaiv tsis tau ntawm nplooj ntawv. Pej xeem xaiv Đơn vị thực hiện thiab "
           "Trường hợp giải quyết, ces nias Đồng ý."),
    "tts": ("Kuv xaiv tsis tau. Pej xeem xaiv qhov chaw ua thiab qhov, "
            "ces nias lub pob Pom zoo."),
}

MAE_AGENCY_FAILED = {
    "md": ("Kuv xaiv tsis tau ntawm nplooj ntawv. Pej xeem xaiv: Xeev {province}, ces Sở/Ban ngành "
           "xaiv {agency}, ces qhov {variant_label}, ces nias Đồng ý và tiếp tục."),
    "tts": ("Kuv xaiv tsis tau. Pej xeem xaiv xeev {province}, xaiv {agency}, xaiv qhov "
            "{variant_label}, ces nias lub pob Pom zoo."),
}

MAE_AGENCY_WARD_FAILED = {
    "md": ("Kuv xaiv tsis tau ntawm nplooj ntawv. Pej xeem xaiv: {province}, ces Phường/Xã "
           "xaiv {ward}, ces nias Đồng ý và tiếp tục."),
    "tts": ("Kuv xaiv tsis tau. Pej xeem xaiv {province}, xaiv {ward}, ces nias "
            "lub pob Pom zoo."),
}

PROCEDURE_PROVINCE_LOCKED = {
    "md": ("{procedure} tsuas ua tau nyob {provinces} xwb. Pej xeem nyob lwm xeev, ua tsis tau "
           "yam no. Pej xeem xaiv lwm yam hauv qab no."),
    "tts": ("{procedure} tsuas ua tau nyob {provinces} xwb. Pej xeem nyob lwm xeev, ua tsis tau "
            "yam no. Pej xeem xaiv lwm yam hauv qab no."),
}

# BẢN NHÁP chờ anh Dư soát — ghép từ PROCEDURE_PROVINCE_LOCKED ở trên; "tseem ... tsis tau" = "vẫn chưa".
PROCEDURE_NOT_READY_IN_PROVINCE = {
    "md": "{procedure} tseem ua tsis tau nyob {province}. Pej xeem xaiv lwm yam hauv qab no.",
    "tts": "{procedure} tseem ua tsis tau nyob {province}. Pej xeem xaiv lwm yam hauv qab no.",
}

RATE_INVITE = {
    "md": ("Pej xeem xa tau ntaub ntawv lawm. Ua ntej tas, pej xeem qhia kuv hnub no kuv pab "
           "zoo li cas? Nias ib qho xwb, tsis yuam."),
    "tts": ("Pej xeem xa tau ntaub ntawv lawm. Ua ntej tas, pej xeem qhia kuv hnub no kuv pab "
            "zoo li cas? Nias ib qho xwb, tsis yuam."),
}

SPLIT_SUBMIT_WAITING = {
    "md": "Pej xeem xa tau {done}/{total} phau lawm. Pej xeem xyuas cov tab tshuav ces xa ntaub ntawv.",
    "tts": "Pej xeem xyuas cov tab tshuav ces xa ntaub ntawv.",
}

REFILL_ALREADY_RUNNING = {
    "md": "Kuv tab tom sau dua cov ntaub ntawv lawm. Pej xeem tos ib pliag.",
    "tts": "Kuv tab tom sau dua cov ntaub ntawv lawm. Pej xeem tos ib pliag.",
}

REFILL_PROCESSING = {
    "md": ("Kuv tab tom nyeem dua ntaub ntawv thiab sau dua daim foos. Pej xeem nyob hauv nplooj "
           "no, tos ib pliag…"),
    "tts": ("Kuv tab tom nyeem dua ntaub ntawv thiab sau dua daim foos. Pej xeem nyob hauv nplooj "
            "no, tos ib pliag."),
}

REFILL_WRONG_PAGE = {
    "md": ("Nplooj ntawv tsis yog nplooj Kê khai thông tin. Pej xeem rov mus rau nplooj Kê khai "
           "ces nias Điền lại thông tin."),
    "tts": ("Nplooj ntawv tsis yog nplooj sau ntawv. Pej xeem rov mus rau nplooj sau ntawv "
            "ces nias lub pob Sau dua."),
}

# ── Dẫn từng bước wizard (guidedSteps) ────────────────────────────────────────────────────
# NỢ DỊCH: các câu dưới ghép lại từ vế đã dịch sẵn của OWNER_INFO_ATTACH_GUIDE / ATTACH_DONE /
# OWNER_FIELDS_EMPTY, KHÔNG tự đặt từ mới. Riêng GUIDED_RESULT_STEP chỉ giữ được ý chính
# ("chọn một cách nhận kết quả trên trang rồi bấm nút") — ba lựa chọn và các ô của dịch vụ bưu
# chính chưa có bản Mông, cần người dịch bổ sung. Nhãn bước giữ nguyên tiếng Việt như các câu
# Mông khác, để công dân dò khớp đúng chữ trên màn hình cổng.

GUIDED_OWNER_STEP = {
    "md": (
        "Pej xeem sau los yog kho tus tswv ntaub ntawv (xov tooj, email, chaw nyob). "
        "Sau tiav ces nias lub pob hauv qab no, kuv pab hloov mus rau Thành phần hồ sơ."
    ),
    "tts": (
        "Pej xeem sau los yog kho tus tswv ntaub ntawv. Sau tiav ces nias lub pob hauv qab no, "
        "kuv pab hloov mus rau kauj ruam muab ntaub ntawv."
    ),
}

GUIDED_OWNER_MISSING = {
    "md": (
        "Nplooj ntawv tseem tshuav qhov khoob. Pej xeem sau qhov tseem khoob ces nias dua "
        "lub pob hauv qab no."
    ),
    "tts": (
        "Nplooj ntawv tseem tshuav qhov khoob. Pej xeem sau qhov tseem khoob ces nias dua "
        "lub pob hauv qab no."
    ),
}

GUIDED_ATTACH_DONE = {
    "md": (
        "Kuv muab {attached} daim tso tiav lawm. Pej xeem xyuas zaum kawg ces nias lub pob "
        "hauv qab no, kuv pab hloov mus rau Thông tin nhận kết quả."
    ),
    "tts": (
        "Kuv muab tso tiav lawm. Pej xeem xyuas zaum kawg ces nias lub pob hauv qab no, "
        "kuv pab hloov mus rau kauj ruam txais txiaj ntsig."
    ),
}

# Tên cách nhận kết quả là chữ Việt in trên cổng. Theo lối của GUIDED_OWNER_MISSING: bản Mông
# nói chung chung, KHÔNG nhúng chữ Việt qua placeholder (test khoá {label}/{missing_*}).
GUIDED_RESULT_PICK = {
    "md": (
        "Twb nkag rau kauj ruam Thông tin nhận kết quả lawm. Pej xeem xav txais txiaj ntsig li "
        "cas ne? Kuv xaiv txoj kev ib, txais daim ntawv muaj hom thawj. Xav hloov txoj twg ces "
        "nias txoj ntawd."
    ),
    "tts": (
        "Twb nkag rau kauj ruam txais txiaj ntsig lawm. Pej xeem xav txais txiaj ntsig li "
        "cas ne? Kuv xaiv txoj kev ib, txais daim ntawv muaj hom thawj. Xav hloov txoj twg ces "
        "nias txoj ntawd."
    ),
}

GUIDED_RESULT_SUBMIT_HINT = {
    "md": "\n\nPej xeem xyuas cov ntaub ntawv, zoo lawm ces nias Gửi hồ sơ kuv xa ntaub ntawv.",
    "tts": " Pej xeem xyuas cov ntaub ntawv, zoo lawm ces nias lub pob Xa ntaub ntawv kuv xa ntaub ntawv.",
}

# Ghép từ các câu Mông đã dùng ở trên (GUIDED_ATTACH_DONE, GUIDED_RESULT_PICK, GUIDED_RESULT_SUBMIT_HINT),
# tên bước / tên nút viết thẳng trong câu, không nhúng placeholder chữ Việt.
GUIDED_RESULT_CHOOSE = {
    "md": "Twb nkag rau kauj ruam Thông tin nhận kết quả lawm. Pej xeem xav txais txiaj ntsig li cas ne?",
    "tts": "Twb nkag rau kauj ruam txais txiaj ntsig lawm. Pej xeem xav txais txiaj ntsig li cas ne?",
}
VOICE_NEXT_STEP = {
    "md": "Kuv pab hloov mus rau Thông tin nhận kết quả.",
    "tts": "Kuv pab hloov mus rau kauj ruam txais txiaj ntsig.",
}
VOICE_SUBMIT_SELF = {
    "md": "Pej xeem xyuas cov ntaub ntawv, zoo lawm ces nias Gửi hồ sơ.",
    "tts": "Pej xeem xyuas cov ntaub ntawv, zoo lawm ces nias lub pob Xa ntaub ntawv.",
}

# Cổng Bộ Y tế (ô chọn thả xuống). Ghép từ GUIDED_RESULT_FAILED / GUIDED_RESULT_PICK ở dưới, bỏ vế "Gửi hồ sơ".
# Luồng này đang tắt ở chế độ Mông (guided.result_flow_enabled), bản này chỉ để _fmt không rơi về tiếng Việt.
GUIDED_RESULT_SELECT_FAILED = {
    "md": "Kuv tsis tau xaiv tau txoj kev txais txiaj ntsig. Pej xeem xaiv pab kuv ntawm nplooj ntawv.",
    "tts": "Kuv tsis tau xaiv tau txoj kev txais txiaj ntsig. Pej xeem xaiv pab kuv ntawm nplooj ntawv.",
}

GUIDED_RESULT_PICKED = {
    "md": "Kuv twb xaiv txoj kev txais txiaj ntsig rau saum nplooj ntawv lawm.",
    "tts": "Kuv twb xaiv txoj kev txais txiaj ntsig rau saum nplooj ntawv lawm.",
}

GUIDED_RESULT_NEEDS_INPUT = {
    "md": (
        "Kuv twb xaiv txoj kev ntawd rau saum nplooj ntawv. Txoj kev no tseem xav tau cov "
        "ntaub ntawv tus neeg txais — pej xeem sau ncaj qha rau saum nplooj ntawv, kuv tsis "
        "sau chaw nyob los sis npe tus neeg txais hloov pej xeem."
    ),
    "tts": (
        "Kuv twb xaiv txoj kev ntawd rau saum nplooj ntawv. Txoj kev no tseem xav tau cov "
        "ntaub ntawv tus neeg txais, pej xeem sau ncaj qha rau saum nplooj ntawv, kuv tsis sau "
        "chaw nyob los sis npe tus neeg txais hloov pej xeem."
    ),
}

GUIDED_RESULT_MISSING = {
    "md": (
        "Kuv twb xaiv txoj kev ntawd rau saum nplooj ntawv. Nplooj ntawv tseem tshuav qhov "
        "khoob — pej xeem sau ntxiv rau saum nplooj ntawv."
    ),
    "tts": (
        "Kuv twb xaiv txoj kev ntawd rau saum nplooj ntawv. Nplooj ntawv tseem tshuav qhov "
        "khoob, pej xeem sau ntxiv rau saum nplooj ntawv."
    ),
}

GUIDED_RESULT_FAILED = {
    "md": (
        "Kuv tsis tau hloov tau lub pob txoj kev txais txiaj ntsig. Pej xeem hloov pab kuv "
        "ntawm nplooj ntawv ces nias Gửi hồ sơ."
    ),
    "tts": (
        "Kuv tsis tau hloov tau lub pob txoj kev txais txiaj ntsig. Pej xeem hloov pab kuv "
        "ntawm nplooj ntawv ces nias lub pob Xa ntaub ntawv."
    ),
}

GUIDED_ATTACH_SPLIT_DONE = {
    "md": (
        "Kuv muab tiav {succeeded}/{total} phau, ib daim ib phau. Nias lub pob hauv qab no kuv "
        "pab hloov phau hauv lub tab no mus rau Thông tin nhận kết quả. Cov phau tshuav, pej "
        "xeem qhib ib lub tab zuj zus ces nias Nộp hồ sơ."
    ),
    "tts": (
        "Kuv muab tiav lawm, ib daim ib phau. Nias lub pob hauv qab no kuv pab hloov phau hauv "
        "lub tab no mus rau kauj ruam txais txiaj ntsig. Cov phau tshuav, pej xeem qhib ib lub tab "
        "zuj zus ces nias lub pob Xa ntaub ntawv."
    ),
}

GUIDED_STEP_BLOCKED = {
    "md": (
        "Nplooj ntawv tsis txais, kuv hloov tsis tau kauj ruam. Pej xeem xyuas nplooj ntawv "
        "ces nias dua lub pob hauv qab no."
    ),
    "tts": (
        "Nplooj ntawv tsis txais, kuv hloov tsis tau kauj ruam. Pej xeem xyuas nplooj ntawv "
        "ces nias dua lub pob hauv qab no."
    ),
}

GUIDED_STEP_STUCK = {
    "md": (
        "Kuv nias lub pob hauv nplooj ntawv lawm tab sis nplooj ntawv tsis hloov. Pej xeem "
        "xyuas nplooj ntawv, kho tiav ces nias dua lub pob hauv qab no."
    ),
    "tts": (
        "Kuv nias lub pob hauv nplooj ntawv lawm tab sis nplooj ntawv tsis hloov. Pej xeem "
        "xyuas nplooj ntawv, kho tiav ces nias dua lub pob hauv qab no."
    ),
}

# Nợ dịch ý "còn giấy tờ bắt buộc chưa đính kèm" → tạm dùng câu chung (xem lại trang rồi bấm lại), vẫn đúng nghĩa.
GUIDED_ATTACH_STEP_STUCK = GUIDED_STEP_STUCK

GUIDED_RESULT_STEP = {
    "md": (
        "Txog kauj ruam Thông tin nhận kết quả lawm. Pej xeem xaiv ib txoj kev txais ntaub "
        "ntawv nyob hauv nplooj ntawv. Xaiv tiav ces nias lub pob hauv qab no los yog nias "
        "Gửi hồ sơ nyob hauv nplooj ntawv."
    ),
    "tts": (
        "Txog kauj ruam txais txiaj ntsig lawm. Pej xeem xaiv ib txoj kev txais ntaub "
        "ntawv nyob hauv nplooj ntawv. Xaiv tiav ces nias lub pob hauv qab no los yog nias "
        "lub pob Xa ntaub ntawv nyob hauv nplooj ntawv."
    ),
}

GUIDED_SUBMIT_SENT = {
    "md": "Kuv nias Gửi hồ sơ pab pej xeem lawm. Pej xeem tos nplooj ntawv teb ib pliag.",
    "tts": "Kuv nias lub pob Xa ntaub ntawv pab pej xeem lawm. Pej xeem tos nplooj ntawv teb ib pliag.",
}

GUIDED_OWNER_READY = {
    "md": (
        "Kuv xyuas tus tswv ntaub ntawv hauv nplooj ntawv txaus lawm. Pej xeem nyeem dua ib "
        "zaug, ces nias lub pob hauv qab no, kuv pab hloov mus rau Thành phần hồ sơ."
    ),
    "tts": (
        "Kuv xyuas tus tswv ntaub ntawv hauv nplooj ntawv txaus lawm. Pej xeem nyeem dua ib "
        "zaug, ces nias lub pob hauv qab no, kuv pab hloov mus rau kauj ruam muab ntaub ntawv."
    ),
}

# BẢN NHÁP chờ anh Dư soát — ghép "daim Căn cước công dân" + "ntawm tus tswv ntaub ntawv" (của chủ hồ sơ) +
# "kuv siv los sau ntaub ntawv" (GUIDED_CERTIFY_NO) + câu hỏi cũ.
GUIDED_CERTIFY_ASK = {
    "md": (
        "Daim Căn cước công dân ntawm tus tswv ntaub ntawv kuv siv los sau ntaub ntawv lawm. Pej xeem puas "
        "xav ua ntawv pov thawj daim no thiab?"
    ),
    "tts": (
        "Daim npav ntawm tus tswv ntaub ntawv kuv siv los sau ntaub ntawv lawm. Pej xeem puas "
        "xav ua ntawv pov thawj daim no thiab?"
    ),
}

GUIDED_CERTIFY_YES = {
    "md": "Kuv yuav ua ntawv pov thawj daim Căn cước công dân thiab.",
    "tts": "Kuv yuav ua ntawv pov thawj daim npav thiab.",
}

GUIDED_CERTIFY_NO = {
    "md": (
        "Kuv siv daim Căn cước công dân los sau ntaub ntawv xwb, tsis muab tso rau hauv phau "
        "ntawv pov thawj."
    ),
    "tts": (
        "Kuv siv daim npav los sau ntaub ntawv xwb, tsis muab tso rau hauv phau "
        "ntawv pov thawj."
    ),
}

GUIDED_DOCS_STEP_SWITCHED = {
    "md": (
        "Txog kauj ruam Thành phần hồ sơ lawm. Txij no kuv tsuas txais cov ntaub ntawv yuav "
        "theej xwb. Pej xeem muab cov seem ces nias lub pob hauv qab no."
    ),
    "tts": (
        "Txog kauj ruam muab ntaub ntawv lawm. Txij no kuv tsuas txais cov ntaub ntawv yuav "
        "theej xwb. Pej xeem muab cov seem ces nias lub pob hauv qab no."
    ),
}

GUIDED_IDENTITY_MOVED_NOTE = {
    "md": (
        " Daim Căn cước công dân pej xeem muab, kuv tso rau hauv cov ntaub ntawv yuav theej. "
        "Yog tsis xav theej daim ntawd, pej xeem nias rho tawm."
    ),
    "tts": (
        " Daim daim npav pej xeem muab, kuv tso rau hauv cov ntaub ntawv yuav theej. "
        "Yog tsis xav theej daim ntawd, pej xeem nias rho tawm."
    ),
}


GUIDED_AUTHORIZATION_ATTACHED = {
    "md": "Kuv muab daim ntawv tso cai (ủy quyền) tso rau hauv phau ntaub ntawv lawm.",
    "tts": "Kuv muab daim ntawv tso cai tso rau hauv phau ntaub ntawv lawm.",
}

GUIDED_AUTHORIZATION_ATTACH_FAILED = {
    "md": (
        "Kuv muab tsis tau daim ntawv tso cai (ủy quyền). Pej xeem nias Chọn tệp đính kèm "
        "ntawm kab giấy ủy quyền hauv nplooj ntawv."
    ),
    "tts": (
        "Kuv muab tsis tau daim ntawv tso cai. Pej xeem nias lub pob xaiv ntaub ntawv ntawm kab daim ntawv tso cai hauv nplooj ntawv."
    ),
}


# ── Tư pháp luồng mới: trang nộp một trang của Cổng DVC quốc gia ──
# Ghép từ các câu đã dịch ở trên (muab ntaub ntawv tso, txoj kev txais txiaj ntsig, xa ntaub
# ntawv, thawv liab). Theo lối GUIDED_RESULT_*: KHÔNG nhúng chữ Việt qua placeholder.
TPM_UPDATE_REQUIRED = {
    "md": "Tus pab no tseem ua tsis tau daim foos tshiab. Cán bộ hloov tus pab tshiab ces qhib dua; tam sim no pej xeem xaiv tau lwm yam.",
    "tts": "Tus pab no tseem ua tsis tau daim foos tshiab. Tus neeg ua hauj lwm hloov tus pab tshiab ces qhib dua.",
}

TPM_FILL_NEXT = {
    "md": "\n\nThaum pej xeem xyuas, kuv npaj cov ntaub ntawv tos. Xyuas tiav ces nias Muab ntaub ntawv tso.",
    "tts": " Thaum pej xeem xyuas, kuv npaj cov ntaub ntawv tos. Xyuas tiav ces nias lub pob muab ntaub ntawv tso.",
}

TPM_ATTACH_WAIT_PLAN = {
    "md": "Kuv tab tom npaj, tiav ces kuv muab ntaub ntawv tso kiag. Tos ib pliag…",
    "tts": "Kuv tab tom npaj, tiav ces kuv muab ntaub ntawv tso kiag. Tos ib pliag.",
}

TPM_ATTACH_DONE = {
    "md": "Kuv muab {attached} daim tso tiav lawm. Pej xeem xyuas ces nias Xaiv txoj kev txais txiaj ntsig.",
    "tts": "Kuv muab tso tiav lawm. Pej xeem xyuas ces nias lub pob xaiv txoj kev txais txiaj ntsig.",
}

TPM_ATTACH_ALL_EXIST = {
    "md": "Cov ntaub ntawv twb muaj lawm, kuv tsis muab tso dua. Pej xeem nias Xaiv txoj kev txais txiaj ntsig.",
    "tts": "Cov ntaub ntawv twb muaj lawm, kuv tsis muab tso dua. Pej xeem nias lub pob xaiv txoj kev txais txiaj ntsig.",
}

TPM_ATTACH_DONE_WITH_ERRORS = {
    "md": "Kuv muab tau {attached} daim, tshuav qee daim tsis tau. Pej xeem nias muab tso dua, los yog kho cov ntaub ntawv.",
    "tts": "Kuv muab tau ib txhia, tshuav qee daim. Pej xeem nias muab tso dua, los yog kho cov ntaub ntawv.",
}

TPM_ATTACH_NONE = {
    "md": "Kuv muab tsis tau ib daim twg. Pej xeem nias muab tso dua, los yog kho cov ntaub ntawv.",
    "tts": "Kuv muab tsis tau. Pej xeem nias muab tso dua, los yog kho cov ntaub ntawv.",
}

TPM_RESULT_PICK = {
    "md": "Pej xeem xav txais txiaj ntsig li cas ne? Kuv twb xaiv ib txoj kev. Xav hloov txoj twg ces nias txoj ntawd.",
    "tts": "Pej xeem xav txais txiaj ntsig li cas ne? Kuv twb xaiv ib txoj kev. Xav hloov txoj twg ces nias txoj ntawd.",
}

TPM_SUBMIT_HINT = {
    "md": "\n\nPej xeem xyuas cov ntaub ntawv, zoo lawm ces nias Lưu và nộp hồ sơ kuv xa ntaub ntawv.",
    "tts": " Pej xeem xyuas cov ntaub ntawv, zoo lawm ces nias lub pob xa ntaub ntawv.",
}

TPM_RESULT_FAILED = {
    "md": "Kuv xaiv tsis tau txoj kev txais txiaj ntsig. Pej xeem xaiv pab kuv ntawm nplooj ntawv ces nias Lưu và nộp hồ sơ.",
    "tts": "Kuv xaiv tsis tau txoj kev txais txiaj ntsig. Pej xeem xaiv pab kuv ntawm nplooj ntawv ces nias lub pob xa ntaub ntawv.",
}

# Bưu điện, đã điền người nhận theo tờ khai — cắt ghép từ GUIDED_RESULT_PICKED / GUIDED_RESULT_MISSING đã
# dịch (khối Việt vẫn nói rõ ô nào đã điền), không thêm câu mới.
TPM_RESULT_RECIPIENT_FILLED = {
    "md": "Kuv twb xaiv txoj kev ntawd rau saum nplooj ntawv.",
    "tts": "Kuv twb xaiv txoj kev ntawd rau saum nplooj ntawv.",
}

TPM_RESULT_RECIPIENT_PARTIAL = {
    "md": (
        "Kuv twb xaiv txoj kev ntawd rau saum nplooj ntawv. Nplooj ntawv tseem tshuav qhov "
        "khoob — pej xeem sau ntxiv rau saum nplooj ntawv."
    ),
    "tts": (
        "Kuv twb xaiv txoj kev ntawd rau saum nplooj ntawv. Nplooj ntawv tseem tshuav qhov "
        "khoob, pej xeem sau ntxiv rau saum nplooj ntawv."
    ),
}

TPM_SUBMIT_MISSING = {
    "md": "Kuv tseem tsis tau xa vim nplooj ntawv tseem tshuav qhov khoob, kuv cim thawv liab. Pej xeem sau ntxiv ces nias Lưu và nộp hồ sơ dua.",
    "tts": "Kuv tseem tsis tau xa vim nplooj ntawv tseem tshuav qhov khoob, kuv cim thawv liab. Pej xeem sau ntxiv ces nias lub pob xa ntaub ntawv dua.",
}

TPM_SUBMIT_BLOCKED = {
    "md": "Nplooj ntawv tsis txais. Pej xeem xyuas nplooj ntawv ces nias Lưu và nộp hồ sơ dua.",
    "tts": "Nplooj ntawv tsis txais. Pej xeem xyuas nplooj ntawv ces nias lub pob xa ntaub ntawv dua.",
}

TPM_SUBMIT_STUCK = {
    "md": "Kuv nias tsis tau lub pob xa ntaub ntawv. Pej xeem nias ncaj qha lub pob Lưu và nộp hồ sơ hauv qab nplooj ntawv.",
    "tts": "Kuv nias tsis tau lub pob xa ntaub ntawv. Pej xeem nias ncaj qha lub pob xa ntaub ntawv hauv qab nplooj ntawv.",
}

# Luồng tự động — cắt ghép từ TPM_ATTACH_WAIT_PLAN / TPM_ATTACH_DONE / TPM_ATTACH_ALL_EXIST /
# TPM_RESULT_PICK / TPM_SUBMIT_HINT đã dịch, không thêm câu mới.
TPM_AUTO_ATTACH_WAIT = {
    "md": " Kuv tab tom npaj, tiav ces kuv muab ntaub ntawv tso kiag.",
    "tts": " Kuv tab tom npaj, tiav ces kuv muab ntaub ntawv tso kiag.",
}

TPM_AUTO_ATTACH_DONE = {
    "md": "Kuv muab {attached} daim tso tiav lawm.",
    "tts": "Kuv muab tso tiav lawm.",
}

TPM_AUTO_ALL_EXIST = {
    "md": "Cov ntaub ntawv twb muaj lawm, kuv tsis muab tso dua.",
    "tts": "Cov ntaub ntawv twb muaj lawm, kuv tsis muab tso dua.",
}

TPM_AUTO_RESULT_DEFAULT = {
    "md": " Kuv twb xaiv ib txoj kev. Xav hloov txoj twg ces nias txoj ntawd. Pej xeem xyuas cov ntaub ntawv, zoo lawm ces nias Lưu và nộp hồ sơ kuv xa ntaub ntawv.",
    "tts": " Kuv twb xaiv ib txoj kev. Xav hloov txoj twg ces nias txoj ntawd. Pej xeem xyuas cov ntaub ntawv, zoo lawm ces nias lub pob xa ntaub ntawv.",
}

TPM_DONE_REMIND = {
    "md": "Pej xeem nias lub pob hauv qab no mus ntxiv.",
    "tts": "Pej xeem nias lub pob hauv qab no mus ntxiv.",
}

# Trang một trang, tài khoản phường tắt đính kèm (script_vi.TPM_ATTACH_OFF_NOTE). BẢN NHÁP chờ anh Dư soát — ghép từ
# chữ đã có trong file (muab ntaub ntawv tso = đính kèm, neeg ua haujlwm = cán bộ, xyuas = kiểm tra).
TPM_ATTACH_OFF_NOTE = {
    "md": ("\n\n📎 Txoj haujlwm no, neeg ua haujlwm muab ntaub ntawv tso nws tus kheej rau **Thành phần hồ sơ** hauv "
           "nplooj ntawv, xyuas tiav lawm ces nias **Lưu và nộp hồ sơ**."),
    "tts": (" Txoj haujlwm no, neeg ua haujlwm muab ntaub ntawv tso nws tus kheej hauv nplooj ntawv, xyuas tiav lawm ces "
            "nias lub pob xa ntaub ntawv."),
}


# ── Cổng DVC Bộ Công an (đăng ký tạm trú) ──
# BẢN NHÁP ghép từ chữ đã có trong file (xaiv = chọn, xeev = tỉnh, zos = xã/phường, qhov chaw ua = nơi làm thủ tục /
# cơ quan thực hiện, nyob ib ntus = ở tạm, kos lub thawv = tích ô, los yog = hoặc) — chờ người bản ngữ soát. Tên nút
# trên trang / thẻ giữ chữ Việt như các câu Mông khác; {missing}, {commit} là chữ Việt nên không nhúng.
BCA_AGENCY_ASK = {
    "md": ("Pej xeem cuv npe nyob ib ntus ntawm xeev thiab zos twg? Pej xeem xaiv xeev ces xaiv zos hauv daim "
           "npav hauv qab, ces nias Điền cơ quan thực hiện kom kuv xaiv pab ntawm nplooj ntawv."),
    "tts": "Pej xeem xaiv xeev thiab zos qhov chaw cuv npe nyob ib ntus hauv qab, ces nias Sau qhov chaw ua.",
}
BCA_AGENCY_ASK_PREFILLED = {
    "md": ("Pej xeem cuv npe nyob ib ntus ntawm {ward}, {province} — puas yog? Yog lawm ces nias Điền cơ quan "
           "thực hiện kom kuv xaiv pab ntawm nplooj ntawv; tsis yog ces xaiv dua hauv daim npav hauv qab no."),
    "tts": ("Pej xeem cuv npe nyob ib ntus ntawm {ward}, {province} — puas yog? Yog lawm ces nias Sau qhov chaw "
            "ua kom kuv xaiv pab."),
}
BCA_AGENCY_FILLED = {
    "md": "Kuv xaiv qhov chaw ua {ward}, {province} tiav lawm.",
    "tts": "Kuv xaiv qhov chaw ua tiav lawm.",
}
BCA_AGENCY_FILLING = {
    "md": "Kuv tab tom xaiv {ward}, {province} rau qhov chaw ua.",
    "tts": "Kuv tab tom xaiv {ward}, {province}.",
}
BCA_AGENCY_FILL_FAILED = {
    "md": ("Kuv xaiv tsis tau ntawm nplooj ntawv rau {place}. Pej xeem xaiv dua hauv daim npav hauv qab, los yog "
           "xaiv kiag ntawm qhov chaw ua hauv nplooj ntawv."),
    "tts": "Kuv xaiv tsis tau. Pej xeem xaiv dua hauv qab, los yog xaiv kiag ntawm nplooj ntawv.",
}
BCA_AGENCY_NEED_WARD = {
    "md": "Pej xeem xaiv ntxiv zos hauv {province}.",
    "tts": "Pej xeem xaiv ntxiv zos hauv {province}.",
}
# BẢN NHÁP chờ anh Dư soát — bước chọn "Trường hợp" sau cơ quan (xóa đăng ký tạm trú), ghép từ câu BCA_AGENCY_* sẵn có
# ("xaiv" chọn, "nplooj ntawv" trang, "hauv qab" bên dưới, "tiav lawm" xong); "Trường hợp" giữ chữ Việt như trên cổng.
BCA_CASE_ASK = {
    "md": "Pej xeem xaiv Trường hợp raws li cov ntaub ntawv ntawm koj hauv qab no (yuav tsum xaiv ces nplooj ntawv "
          "thiaj qhib daim ntawv tshaj tawm):\n\n{cases}",
    "tts": "Pej xeem xaiv qhov hauv qab no.",
}
BCA_CASE_REMIND = {
    "md": "Pej xeem xaiv Trường hợp hauv qab no.",
    "tts": "Pej xeem xaiv qhov hauv qab no.",
}
BCA_CASE_FILLING = {
    "md": "Kuv tab tom xaiv Trường hợp {case} ntawm nplooj ntawv.",
    "tts": "Kuv tab tom xaiv qhov ntawm nplooj ntawv.",
}
BCA_CASE_FILLED = {
    "md": "Kuv xaiv Trường hợp {case} tiav lawm.",
    "tts": "Kuv xaiv qhov tiav lawm.",
}
BCA_CASE_MANUAL = {
    "md": "Pej xeem xaiv Trường hợp {case} ntawm nplooj ntawv.",
    "tts": "Pej xeem xaiv qhov ntawm nplooj ntawv.",
}
BCA_AGENCY_READY = {
    "md": "Xaiv {ward}, {province} lawm. Nias Điền cơ quan thực hiện kom kuv xaiv ntawm nplooj ntawv.",
    "tts": "Pej xeem nias Sau qhov chaw ua kom kuv xaiv ntawm nplooj ntawv.",
}
BCA_AGENCY_REMIND = {
    "md": "Pej xeem xaiv xeev thiab zos hauv daim npav Nơi làm thủ tục saum toj, ces nias Điền cơ quan thực hiện.",
    "tts": "Pej xeem xaiv xeev thiab zos hauv daim npav saum toj, ces nias Sau qhov chaw ua.",
}
BCA_PORTAL_OPEN = {
    "md": "Kuv tab tom qhib nplooj ntawv {procedure} ntawm Cổng dịch vụ công Bộ Công an.",
    "tts": "Kuv tab tom qhib nplooj ntawv.",
}
BCA_QR_LOGIN_GUIDE = {
    "md": "Pej xeem qhib app VNeID hauv xov tooj, xaiv Quét QR, luam tus QR ntawm npo kom nkag.",
    "tts": "Pej xeem qhib app VNeID, xaiv luam QR, ces luam tus QR ntawm npo kom nkag tau.",
}
COMMIT_TICKED = {
    "md": "Kuv kos lub thawv lees paub lawm. Pej xeem nias Nộp hồ sơ.",
    "tts": "Kuv kos tiav lawm. Pej xeem nias lub pob Xa ntaub ntawv.",
}
COMMIT_TICK_FAILED = {
    "md": "Kuv kos tsis tau lub thawv lees paub. Pej xeem kos lub thawv no hauv qab nplooj ntawv, ces nias Nộp hồ sơ.",
    "tts": "Kuv kos tsis tau. Pej xeem kos lub thawv lees paub hauv qab nplooj ntawv, ces nias lub pob Xa ntaub ntawv.",
}
# BẢN NHÁP chờ anh Dư soát — ghép từ chữ đã có ("xyuas dua" xem lại, "kos lub thawv lees paub" tích ô cam kết, "nias"
# bấm); tên nút giữ tiếng Việt như "Nộp hồ sơ". Bỏ vế "chọn lịch thu nhận sinh trắc học" (chưa có chữ).
BCA_CCCD_SUBMIT_HINT = {
    "md": " Pej xeem xyuas dua, kos lub thawv lees paub, ces nias Lưu và Tiếp tục.",
    "tts": " Pej xeem xyuas dua, kos lub thawv lees paub, ces nias lub pob mus ntxiv.",
}


# Câu sidebar TỰ ĐỌC (voice/config "localSpeech") — ghép từ các vế đã dịch: "tab tom" = đang, "muab tso dua" = đính lại,
# "tos ib pliag" = chờ chút, "txais" = nhận, "daim" = tờ/tệp, "lawm" = rồi.
LOCAL_SPEECH = {
    "attachRetry": "Kuv tab tom muab tso dua, pej xeem tos ib pliag.",
    "filesReceived": "Kuv txais tau {count} daim ntaub ntawv lawm.",
}


# ── Toàn trình: vòng hỏi từng ô + luồng bản 2 trang một trang (field_review, tu_phap_moi) ──
# BẢN NHÁP chờ người soát. Ghép từ chữ đã có: "lub thawv" (ô, FILL_REPORT_REVIEW), "daim foos" (tờ khai), "sau" (điền),
# "muab tso" (đính kèm), "kuv teeb" (điền mặc định, FILL_READY), "kauj ruam txais txiaj ntsig" (bước nhận kết quả),
# "lub pob Xa ntaub ntawv" (nút nộp), "tos ib pliag" (chờ chút). TỪ MỚI: "nug" (hỏi), "zuj zus" (lần lượt), "hla" (bỏ
# qua), "tsum" (dừng), "yuav tsum" (bắt buộc), "tshuav" (còn lại), "hnov meej" (nghe rõ), "tus lej" (số), "ntu" (phần),
# "rov qab" (quay lại), "pes tsawg" (bao nhiêu), "teb chaws" (quốc gia).
# Không chèn {label}/{missing_note}/{plan_list}/{error_list}: nhãn và danh sách tiếng Việt chỉ ở khối Việt; nhãn ô
# tiếng Mông đi qua {label_tts} (HMONG_LABELS của thủ tục).
FR_FIELD_GENERIC = "no"  # ô chưa có tên Mông: "lub thawv no" = ô này
FR_CHOICES_ANY = "ib qho"  # lựa chọn chưa có tên Mông: "xaiv ib qho" = chọn một cái
FR_LEAD_FIRST = "Thawj yog"
FR_LEAD_NEXT = "Tom ntej yog"
FR_PROCEED_STEP_SINGLE = "tseem mus tsis tau rau kauj ruam txais txiaj ntsig"
FR_MISSING_NOTE = " Tseem tshuav {count} lub thawv yuav tsum sau."
FLOW2_DONE_ATTACHED = "sau txaus cov thawv yuav tsum sau thiab muab ntaub ntawv tso txaus"
FLOW2_DONE_FILLED = "sau txaus cov thawv yuav tsum sau"
FLOW2_REVIEW_DONE_LEAD = ("Kuv nug tag cov thawv tsis tau sau lawm. ", "Kuv nug tag cov thawv tsis tau sau lawm. ")
FLOW2_REVIEW_RED_DONE_LEAD = ("Kuv nug tag cov thawv yuav tsum sau lawm. ", "Kuv nug tag cov thawv yuav tsum sau lawm. ")
FLOW2_REVIEW_STOP_LEAD = ("Kuv tsum nug lawm. ", "Kuv tsum nug lawm. ")
# Nhãn lựa chọn hay gặp trên tờ khai (khoá = nhãn Việt nguyên văn) — nút chọn + câu hỏi đọc tên Mông.
FR_OPTION_HMONG = {
    "Có": "Yog",
    "Không": "Tsis yog",
    "Nam": "Txiv neej",
    "Nữ": "Poj niam",
    "Thường trú": "Nyob ruaj",
    "Tạm trú": "Nyob ib ntus",
    "Nơi ở hiện tại": "Qhov chaw nyob tam sim no",
    "Trong nước": "Hauv teb chaws",
    "Nước ngoài": "Txawv teb chaws",
    "Việt Nam": "Nyab Laj",
    "Bản thân": "Tus kheej",
    "Khác": "Lwm yam",
}

FR_FILL_STATS = {
    "md": ("Daim foos tseem tshuav {empty} lub thawv tsis tau sau ({required} lub yuav tsum sau). Pej xeem nias lub pob "
           "Sau ntxiv cov uas tshuav kom kuv nug ib lub zuj zus."),
    "tts": (" Daim foos tseem tshuav {empty} lub thawv tsis tau sau. Pej xeem nias lub pob Sau ntxiv cov uas tshuav kom "
            "kuv nug ib lub zuj zus."),
}
FR_FILL_STATS_WAIT = {
    "md": "Daim foos tseem tshuav {empty} lub thawv tsis tau sau. Muab ntaub ntawv tso tiav, kuv mam nug pej xeem sau ntxiv.",
    "tts": " Daim foos tseem tshuav {empty} lub thawv tsis tau sau. Muab ntaub ntawv tso tiav, kuv mam nug pej xeem sau ntxiv.",
}
# Bản Mông của hai câu đếm ô không nhắc ô không bắt buộc → dùng chung cho thủ tục chỉ bổ sung ô bắt buộc.
FR_FILL_STATS_REQUIRED_ONLY = FR_FILL_STATS
FR_FILL_STATS_WAIT_REQUIRED_ONLY = FR_FILL_STATS_WAIT
FR_OFFER_AFTER_ATTACH = {
    "md": ("Daim foos tseem tshuav {empty} lub thawv tsis tau sau ({required} lub yuav tsum sau). Pej xeem nias lub pob "
           "Sau ntxiv cov uas tshuav kom kuv nug ib lub zuj zus."),
    "tts": (" Daim foos tseem tshuav {empty} lub thawv tsis tau sau. Pej xeem nias lub pob Sau ntxiv cov uas tshuav kom "
            "kuv nug ib lub zuj zus."),
}
FR_START = {
    "md": "Kuv yuav nug ib lub thawv zuj zus.",
    "tts": "Kuv yuav nug ib lub thawv zuj zus. ",
}
FR_HEAD = {"md": "{lead} ", "tts": "{lead} ntu {where_tts}, lub thawv {label_tts}. "}
FR_HEAD_NO_PART = {"md": "{lead} ", "tts": "{lead} lub thawv {label_tts}. "}
FR_ASK = {
    "md": "{head_md}lub thawv {label_tts}.{how_md}",
    "tts": "{head_tts}{how_tts}",
}
FR_ASK_HOW = {"md": " Pej xeem hais los yog ntaus rau kuv.", "tts": "Pej xeem hais los yog ntaus rau kuv."}
FR_ASK_CHOICES = {
    "md": "{head_md}lub thawv {label_tts}. Pej xeem nias xaiv hauv qab no, los yog hais los yog ntaus.{extra_md}",
    "tts": "{head_tts}Pej xeem xaiv {choices_tts}. Nias xaiv hauv qab no, los yog hais los yog ntaus.{extra_tts}",
}
FR_ASK_COUNTRY = {
    "md": "{head_md}lub thawv {label_tts}. Pej xeem hais los yog ntaus lub npe teb chaws.",
    "tts": "{head_tts}Pej xeem hais los yog ntaus lub npe teb chaws.",
}
FR_ASK_WARDS_FAILED = {
    "md": ("{head_md}lub thawv {label_tts}. Nplooj ntawv tsis tau qhib cov npe zos. Pej xeem nias lub pob Ua dua cov npe "
           "zos, los yog hla lub thawv no."),
    "tts": ("{head_tts}Nplooj ntawv tsis tau qhib cov npe zos. Pej xeem nias lub pob Ua dua cov npe zos, los yog hla lub "
            "thawv no."),
}
FR_COPY_COUNT_HINT = {
    "md": " Xav tau daim ntawv theej ces hais pes tsawg daim, piv txwv: yog, ob daim.",
    "tts": " Xav tau daim ntawv theej ces pej xeem hais pes tsawg daim, piv txwv yog, ob daim.",
}
FR_OTHER_TEXT_HINT = {
    "md": " Yog {option_tts} ces pej xeem hais kom meej tias yog dab tsi.",
    "tts": " Yog {option_tts} ces pej xeem hais kom meej tias yog dab tsi.",
}
FR_APPLIED = {"md": "Kuv sau lub thawv {label_tts} lawm: {value}", "tts": "Kuv sau tiav lawm. "}
FR_APPLIED_NO_PART = {"md": "Kuv sau lub thawv {label_tts} lawm: {value}", "tts": "Kuv sau tiav lawm. "}
FR_COPY_COUNT_FAILED = {
    "md": "Kuv xaiv lawm, tab sis tsis tau sau pes tsawg daim ntawv theej. Kuv yuav nug dua lub thawv ntawd.",
    "tts": "Kuv xaiv lawm, tab sis tsis tau sau pes tsawg daim ntawv theej. Kuv yuav nug dua. ",
}
FR_APPLY_FAILED = {
    "md": "Kuv sau tsis tau lub thawv {label_tts}, pej xeem sau ntawm nplooj ntawv.",
    "tts": "Kuv sau tsis tau lub thawv {label_tts}, pej xeem sau ntawm nplooj ntawv. ",
}
FR_SKIPPED = {"md": "Hla lub thawv {label_tts}.", "tts": "Kuv hla lub thawv {label_tts}. "}
FR_BACK = {
    "md": "Rov qab mus rau lub thawv {label_tts} kom kho.",
    "tts": "Kuv rov qab mus rau lub thawv {label_tts} kom pej xeem kho. ",
}
FR_NO_BACK = {
    "md": "Tseem tsis tau muaj lub thawv twg sau tas los kom kho.",
    "tts": "Tseem tsis tau muaj lub thawv twg sau tas los kom kho. ",
}
FR_UNCLEAR = {
    "md": "Kuv tsis tau hnov meej. Pej xeem hais dua lub thawv {label_tts}.",
    "tts": "Kuv tsis tau hnov meej. Pej xeem hais dua lub thawv {label_tts}.",
}
FR_DIGITS_SHORT = {
    "md": "Kuv mam li hnov {count} tus lej, lub thawv {label_tts} yuav tsum muaj {need} tus lej. Pej xeem nyeem dua maj mam.",
    "tts": ("Kuv mam li hnov {count} tus lej, lub thawv {label_tts} yuav tsum muaj {need} tus lej. Pej xeem nyeem dua maj "
            "mam ib tus zuj zus."),
}
FR_PHONE_FORMAT = {
    "md": "Lub thawv {label_tts} yuav tsum pib ntawm tus lej xoom. Pej xeem nyeem dua tag nrho, pib ntawm xoom.",
    "tts": "Kuv hnov tus lej no, tab sis lub thawv {label_tts} yuav tsum pib ntawm tus lej xoom. Pej xeem nyeem dua tag nrho, pib ntawm xoom.",
}
FR_PROCEED_BLOCKED = {
    "md": ("Daim foos tseem tshuav {required} lub thawv yuav tsum sau, {step_md}. Kuv nug ntxiv lub thawv {label_tts}; "
           "hais tsum kom pej xeem sau ntawm daim foos."),
    "tts": ("Daim foos tseem tshuav {required} lub thawv yuav tsum sau, {step_md}. Kuv nug ntxiv lub thawv {label_tts}, "
            "hais tsum kom pej xeem sau ntawm daim foos."),
}
FR_OPTIONAL_PHASE_SINGLE = {
    "md": ("Cov thawv yuav tsum sau puv lawm. Kuv nug ntxiv {optional} lub thawv tsis yuav tsum sau; xav mus ntxiv ces "
           "nias lub pob Xaiv txoj kev txais txiaj ntsig los yog lub pob Xa ntaub ntawv."),
    "tts": ("Cov thawv yuav tsum sau puv lawm. Kuv nug ntxiv cov thawv tsis yuav tsum sau, xav mus ntxiv ces nias lub pob "
            "Xaiv txoj kev txais txiaj ntsig los yog lub pob Xa ntaub ntawv. "),
}
FR_DONE_SINGLE_PAGE = {
    "md": ("Kuv nug tag cov thawv tsis tau sau lawm.{required_note} Pej xeem xyuas dua daim foos, ces nias lub pob Xaiv "
           "txoj kev txais txiaj ntsig thiab lub pob Xa ntaub ntawv."),
    "tts": ("Kuv nug tag cov thawv tsis tau sau lawm. Pej xeem xyuas dua daim foos, ces nias lub pob Xaiv txoj kev txais "
            "txiaj ntsig thiab lub pob Xa ntaub ntawv."),
}
FR_STOPPED_SINGLE_PAGE = {
    "md": ("Kuv tsum nug lawm.{required_note} Pej xeem xyuas dua daim foos, ces nias lub pob Xaiv txoj kev txais txiaj "
           "ntsig thiab lub pob Xa ntaub ntawv."),
    "tts": ("Kuv tsum nug lawm. Pej xeem xyuas dua daim foos, ces nias lub pob Xaiv txoj kev txais txiaj ntsig thiab lub "
            "pob Xa ntaub ntawv."),
}
FR_LOOP_ENDED = {
    "md": "Kuv tsum nug lawm. Pej xeem nias lub pob Sau ntxiv cov uas tshuav kom kuv nug ntxiv.",
    "tts": "Kuv tsum nug lawm. Pej xeem nias lub pob Sau ntxiv cov uas tshuav kom kuv nug ntxiv.",
}
FLOW2_NEED_REQUIRED = {
    "md": ("Daim foos tseem tshuav {required} lub thawv yuav tsum sau. Pej xeem sau kiag rau daim foos, los yog nias lub "
           "pob Sau ntxiv cov uas tshuav kom kuv nug thiab sau ib lub zuj zus."),
    "tts": (" Daim foos tseem tshuav {required} lub thawv yuav tsum sau. Pej xeem sau kiag rau daim foos, los yog nias "
            "lub pob Sau ntxiv cov uas tshuav kom kuv nug thiab sau ib lub zuj zus."),
}
FLOW2_NEED_REQUIRED_ONLY = FLOW2_NEED_REQUIRED
FLOW2_OPTIONAL_ONLY = {
    "md": ("Cov thawv yuav tsum sau puv lawm, tshuav {optional} lub thawv tsis yuav tsum sau. Xav sau ntxiv ces nias lub "
           "pob Sau ntxiv cov uas tshuav; tsis xav ces nias lub pob Xaiv txoj kev txais txiaj ntsig, los yog lub pob Xa "
           "ntaub ntawv."),
    "tts": (" Cov thawv yuav tsum sau puv lawm, tshuav {optional} lub thawv tsis yuav tsum sau. Xav sau ntxiv ces nias "
            "lub pob Sau ntxiv cov uas tshuav, tsis xav ces nias lub pob Xaiv txoj kev txais txiaj ntsig, los yog lub pob "
            "Xa ntaub ntawv."),
}
FLOW2_READY = {
    "md": ("Pej xeem {done} lawm. Kuv twb xaiv ib txoj kev txais txiaj ntsig. Xav hloov ces nias lub pob Xaiv txoj kev "
           "txais txiaj ntsig, los yog nias lub pob Xa ntaub ntawv kom xa kiag."),
    "tts": (" Pej xeem {done} lawm. Kuv twb xaiv ib txoj kev txais txiaj ntsig. Xav hloov ces nias lub pob Xaiv txoj kev "
            "txais txiaj ntsig, los yog nias lub pob Xa ntaub ntawv kom xa kiag."),
}
FLOW2_READY_NO_DEFAULT = {
    "md": "Pej xeem {done} lawm. Pej xeem nias lub pob Xaiv txoj kev txais txiaj ntsig, ces nias lub pob Xa ntaub ntawv.",
    "tts": " Pej xeem {done} lawm. Pej xeem nias lub pob Xaiv txoj kev txais txiaj ntsig, ces nias lub pob Xa ntaub ntawv.",
}
FLOW2_REVIEW_MISSING = {
    "md": ("{lead_md}Daim foos tseem tshuav {required} lub thawv yuav tsum sau. Pej xeem sau kiag rau daim foos, los yog "
           "nias lub pob Sau ntxiv cov uas tshuav kom kuv nug dua."),
    "tts": ("{lead_tts}Daim foos tseem tshuav {required} lub thawv yuav tsum sau. Pej xeem sau kiag rau daim foos, los yog "
            "nias lub pob Sau ntxiv cov uas tshuav kom kuv nug dua."),
}
FLOW2_DOCS_RECEIVED = {
    "md": ("Kuv txais tau {files_count} daim lawm. Kuv tab tom nyeem cov ntaub ntawv los sau daim foos thiab muab tso, "
           "pej xeem tos ib pliag."),
    "tts": "Kuv txais tau cov ntaub ntawv lawm. Kuv tab tom nyeem los sau daim foos thiab muab tso, pej xeem tos ib pliag.",
}
FLOW2_REFILL = {
    "md": "Kuv tab tom nyeem cov ntaub ntawv dua los sau daim foos dua, pej xeem tos ib pliag.",
    "tts": "Kuv tab tom nyeem cov ntaub ntawv dua los sau daim foos dua, pej xeem tos ib pliag.",
}
FLOW2_FILL_RESULT = {
    "md": "Kuv sau tau {filled} lub thawv rau daim foos.{default_md}",
    "tts": "Kuv sau tau {filled} lub thawv rau daim foos.{default_tts}",
}
FLOW2_FILL_DEFAULT = {
    "md": " Muaj {count} lub thawv kuv teeb (ciam daj), pej xeem xyuas dua.",
    "tts": " Muaj {count} lub thawv kuv teeb, pej xeem xyuas dua.",
}
FLOW2_ATTACH_RESULT = {
    "md": "Kuv muab {attached} daim tso lawm. Pej xeem xyuas dua cov daim muab tso ntawm nplooj ntawv.",
    "tts": "Kuv muab tso tiav lawm. Pej xeem xyuas dua cov daim muab tso ntawm nplooj ntawv.",
}
FLOW2_ATTACH_ALL_EXIST = {
    "md": "Cov ntaub ntawv twb muaj lawm, kuv tsis muab tso dua.",
    "tts": "Cov ntaub ntawv twb muaj lawm, kuv tsis muab tso dua.",
}
FLOW2_ATTACH_ERRORS = {
    "md": "Kuv muab tau {attached} daim, tshuav qee daim tsis tau. Pej xeem nias lub pob Muab tso dua kom kuv ua dua.",
    "tts": "Kuv muab tau ib txhia, tshuav qee daim tsis tau. Pej xeem nias lub pob Muab tso dua kom kuv ua dua.",
}
