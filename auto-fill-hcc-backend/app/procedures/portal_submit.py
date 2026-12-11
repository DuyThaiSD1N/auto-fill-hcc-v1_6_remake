"""Nhận diện thao tác NỘP HỒ SƠ trên cổng — khoá theo CỔNG, không theo thủ tục.

Dùng để chấm mốc "công dân đã bấm Gửi hồ sơ": căn cứ phân biệt hồ sơ THẬT với hồ sơ làm
dở/thử, và là mốc kết thúc để tính thời gian làm hồ sơ (xem app/dossiers/repo.py).

Tách khỏi registry.py vì đây là đặc tính NỀN TẢNG của cổng, không phải metadata thủ tục:
một luật phục vụ mọi thủ tục chạy trên cùng cổng đó.

Khai ở BE để thêm cổng mới KHÔNG phải phát hành lại extension — content script nhận luật
qua action `arm_submit_watch`.

Đã đối chiếu 15 snapshot thật của cổng tư pháp (8 thủ tục, đủ 4 bước):
    bước 1  id=kt_buoc-tiep-theo-cho-ban-than  "Bước tiếp theo"
    bước 2  id=xem-truoc-to-khai               "Xem trước"
    bước 3  (không có nút btn-next trong snapshot)
    bước 4  id=kt_gui-ho-so                    "Gửi hồ sơ"   ← chỉ bước cuối mới có

BẪY 1: data-e2e="btn-next" DÙNG CHUNG mọi bước → tuyệt đối không khớp theo thuộc tính đó,
       bấm "Bước tiếp theo" ở bước 1 sẽ bị tính là đã nộp.
BẪY 2: id sinh từ nhãn nút (kt_ + slug) nên đổi nhãn là đổi CẢ id lẫn text, không cái nào
       cứu cái nào → giữ sẵn cả hai biến thể "gửi/nộp hồ sơ" trong buttonText.

Cách khớp ở content script: URL đúng VÀ (id trùng HOẶC nhãn trùng).
"""

# urlPattern khớp NGUYÊN pathname (không phải "contains"): trang chủ, hồ sơ của tôi,
# tra cứu… đều bị loại. Group 1 = mã hồ sơ nháp của cổng, lưu để đối chiếu về sau.
#
# Sai kiểu "thiếu" (cổng đổi nhãn → ngừng ghi) chấp nhận được vì vá là sửa 1 dòng ở đây;
# sai kiểu "thừa" (tính nhầm cú bấm khác thành nộp) thì làm hỏng báo cáo mà không ai biết.
# urlPattern khớp `pathname + hash` (KHÔNG có query): cổng SPA như liên thông để đường dẫn
# trong hash, bỏ hash là không phân biệt được trang nào.
#
# Khớp = URL đúng VÀ (buttonSelector khớp HOẶC id trùng HOẶC nhãn trùng).
#
# `successText` (tùy chọn) — LƯỚI ĐỠ khi cú bấm rớt: dò chữ trên MÀN KẾT QUẢ sau khi nộp.
# Danh sách các NHÓM cụm đã bỏ dấu; trang khớp khi chứa ĐỦ mọi cụm của ÍT NHẤT một nhóm, và
# vẫn phải qua urlPattern. Chỉ khai cho cổng mà màn kết quả không có câu "nộp/gửi hồ sơ thành
# công" (extension đã dò sẵn câu đó cho mọi cổng). Mỗi cụm phải là câu RIÊNG của màn kết quả —
# "thành công" hay "mã hồ sơ" trơn thì màn tra cứu cũng có.
_FORMIO = {
    # Nền tảng Form.io/Angular dùng chung ở 10 cổng (xem danh sách cuối file): nút cuối KHÔNG có
    # id, và NHÃN đổi theo từng cổng/thủ tục — đã gặp đủ ba biến thể "Nộp hồ sơ", "Tiếp tục",
    # "Thanh toán" (có phí). Thứ ổn định duy nhất là form="captchaForm"; đã kiểm snapshot màn cuối
    # của CẢ MƯỜI cổng: mỗi trang đúng MỘT phần tử mang thuộc tính này, và nó luôn nằm trong khối
    # captcha của bước cuối.
    # KHÔNG khớp theo class btn_next — class đó dùng chung với nút "Tiếp tục" của các bước trước
    # (snapshot Bộ Y tế/MAE có tới 4 nút btn_next, chỉ 1 nút mang form="captchaForm").
    #
    # BẪY TÊN BƯỚC — đừng "sửa" luật cho khớp muộn hơn. Stepper 4 bước:
    #     1 Thông tin hồ sơ · 2 Thành phần hồ sơ
    #     3 Phí, lệ phí / Hình thức nhận kết quả  ← captcha + NÚT NỘP nằm ở ĐÂY
    #     4 "Nộp hồ sơ"                           ← màn BÁO KẾT QUẢ, KHÔNG có nút nào
    # Bước 4 mang tên "Nộp hồ sơ" nhưng là bước ĐÃ nộp xong, không phải bước ĐỂ nộp: đã soi
    # panel cdk-step-content-0-3 của cả 10 snapshot — 0 nút, nội dung là "Nộp hồ sơ thành công
    # / Hồ sơ đang chờ tiếp nhận". Nút captchaForm nằm ở panel bước 3 và KHÔNG bị ẩn.
    "urlPattern": r"^/vi/padsvc/apply-online/[0-9a-f]{24}$",
    "buttonSelector": 'button[form="captchaForm"]',
    # LƯỚI THỨ HAI cho ngày cổng nâng cấp Angular và bỏ mất thuộc tính form= — mất nó là
    # MƯỜI cổng tắt tiếng cùng lúc. Đã đếm trên toàn bộ snapshot Form.io (10 cổng, cả bước
    # giữa lẫn màn cuối): hai nhãn này xuất hiện ĐÚNG ở nút cuối và không ở đâu khác.
    # TUYỆT ĐỐI KHÔNG thêm "tiep tuc": nhãn đó có 206 lần ở các BƯỚC GIỮA — thêm vào là mỗi
    # hồ sơ bị đếm thành cả chục lần nộp.
    "buttonText": ["nop ho so", "thanh toan"],
}

# Nền eForm "nộp hồ sơ theo mã" — cổng ngành tư pháp và Quảng Ninh dùng CHUNG: cùng dạng URL
# /nop-ho-so/<số>, cùng id nút cuối kt_gui-ho-so (id sinh từ nhãn: kt_ + slug).
# BẪY: data-e2e="btn-next" có mặt ở MỌI bước nên tuyệt đối không khớp theo thuộc tính đó —
# snapshot Quảng Ninh cho thấy chính nút "Gửi hồ sơ" cũng mang data-e2e="btn-next".
_NOP_HO_SO = {
    "urlPattern": r"^/nop-ho-so/(\d+)$",
    "buttonIds": ["kt_gui-ho-so"],
    "buttonText": ["gui ho so", "nop ho so"],
}

PORTAL_SUBMIT: dict[str, dict] = {
    # Cổng ngành tư pháp — wizard 4 bước cùng một URL; id nút đổi theo từng bước.
    "dichvucongnganhtuphap.moj.gov.vn": _NOP_HO_SO,
    # Quảng Ninh — cùng nền eForm với cổng tư pháp, đã đối chiếu snapshot màn cuối
    # (/nop-ho-so/145156): <button id="kt_gui-ho-so">Gửi hồ sơ</button>.
    "dichvucong.quangninh.gov.vn": _NOP_HO_SO,
    # Lai Châu — nền RIÊNG, wizard 4 bước mỗi bước một pathname.
    # BẪY: id="btn-next" và nhãn "Đồng ý và tiếp tục" DÙNG CHUNG với bước 2 (nhap-thong-tin-ho-so),
    # nên pathname là thứ DUY NHẤT tách được bước cuối — bỏ urlPattern là bước 2 bị tính thành nộp.
    "dichvucong.laichau.gov.vn": {
        "urlPattern": r"^/dich-vu-cong/tiep-nhan-online/nhap-le-phi-ho-so$",
        "buttonIds": ["btn-next"],
        "buttonText": ["dong y va tiep tuc"],
    },
    # Liên thông khai sinh (Angular, định tuyến bằng hash). id="next" DÙNG CHUNG mọi bước nên
    # tuyệt đối không khai buttonIds — chỉ bước cuối mới đổi nhãn thành "Hoàn thành".
    "lienthong.dichvucong.gov.vn": {
        "urlPattern": r"^/#/ke-khai/([\d.]+)$",
        "buttonText": ["hoan thanh"],
        # Màn kết quả KHÔNG có chữ "thành công" nên câu dò chung của extension trượt hẳn —
        # cú bấm mà rớt là mất dấu hồ sơ. Màn này giữ nguyên URL /#/ke-khai/<mã> và chỉ hiện:
        #   "Vui lòng ghi nhớ các thông tin bên dưới để theo dõi tình hình xử lý…
        #    Số hồ sơ: G22.99.08-… · Ngày hẹn trả dự kiến: dd/mm/yyyy"
        # Đã soát cả 10 snapshot bước 1→5: không bước nào chứa cụm nào trong ba cụm này.
        # Bắt buộc ĐỦ cả ba. "Ngày hẹn trả dự kiến" là mỏ neo chặt nhất: chỉ hồ sơ ĐÃ tiếp nhận
        # mới có ngày hẹn trả — lưu nháp nếu có hiện "ghi nhớ… số hồ sơ" cũng không có dòng này.
        # Nhóm 2: bấm "Hoàn thành" xong cổng có lúc không hiện màn số hồ sơ mà quay về khung 6 bước kèm câu
        # "Hồ sơ được lưu trữ tại mục Hồ sơ của tôi nhưng chưa gửi đi các cơ quan khác…" — vẫn là đã nộp xong.
        # Snapshot bước 1, kê khai, đính kèm, bước 5 đều không có câu này.
        "successText": [
            [
                "vui long ghi nho cac thong tin ben duoi",
                "so ho so",
                "ngay hen tra du kien",
            ],
            [
                "ho so duoc luu tru tai muc ho so cua toi",
                "chua gui di cac co quan khac",
            ],
        ],
    },
    # Bắc Ninh (Liferay portlet). Cả 4 tab nằm sẵn trong DOM, chỉ ẩn/hiện — nhưng ta bắt CLICK
    # nên tab ẩn không bấm được, không cần gác thêm bước.
    # Nộp xong cổng chuyển sang trang chi tiết /web/guest/ho-so-da-nop: không có câu "nộp hồ sơ thành
    # công", chỉ có Mã hồ sơ / Mã biên nhận / Ngày nộp hồ sơ / Ngày hẹn trả → urlPattern mở thêm trang đó
    # để successText dò được. Trang này cũng là màn xem chi tiết hồ sơ CŨ (menu "Hồ sơ đã nộp") nên chữ
    # trên trang không chứng minh vừa nộp: needsSubmitClick buộc BE chỉ tin khi đã bắt được cú bấm nút nộp.
    "dichvucong.bacninh.gov.vn": {
        "urlPattern": r"^/web/guest/(?:eform|ho-so-da-nop)$",
        "buttonIds": ["_org_bn_hoso_noptructuyen_nopTrucTuyen"],
        "buttonText": ["nop ho so"],
        "successText": [["ma bien nhan", "ngay nop ho so"]],
        "needsSubmitClick": True,
    },
    # Đăng ký hộ kinh doanh (HkdOnline, ASP.NET WebForms). Mỗi bước là MỘT trang .aspx riêng
    # nên pathname đủ khoá bước cuối: ConfirmPrepare.aspx chỉ xuất hiện ở màn xác nhận nộp.
    # Nút là <input type="submit"> — không phải <button>/<a> — và nhãn nằm ở value.
    # LƯU Ý: nút này bung confirm() của trình duyệt. Ta bắt ở pha capture nên vẫn ghi kể cả khi
    # cán bộ bấm Cancel → đếm THỪA ở cổng này. Chấp nhận: bấm rồi huỷ là chuyện hiếm.
    # Nộp xong cổng quay về trang tổng quan "Khối dữ liệu" (DW_DOCUMENTEdit.aspx): không có câu
    # "nộp hồ sơ thành công", chỉ đổi "Trạng thái hồ sơ" từ "Đã lưu" sang "Đang nộp" và cấp
    # "Số hồ sơ" (OH-…). urlPattern mở thêm trang đó để successText dò được — trang Khối dữ liệu
    # chỉ có nút Chuẩn bị / Xóa hồ sơ / Trở về, không mang id hay nhãn nút nộp nên cú bấm không
    # khớp thừa ở đây. Thiếu successText thì sidebar không bao giờ nhận "đã nộp": không hỏi đánh
    # giá, không hiện nút đăng xuất.
    "hokinhdoanh.dkkd.gov.vn": {
        "urlPattern": r"^/HkdOnline/Forms/APP/(?:ConfirmPrepare|DW_DOCUMENTEdit)\.aspx$",
        "buttonIds": ["ctl00_C_BtnSave"],
        "buttonText": ["nop ho so vao co quan dkkd"],
        "successText": [["trang thai ho so", "dang nop", "so ho so"]],
    },
    # Bộ VHTTDL — nền RIÊNG (Angular Material liz-*), KHÔNG phải Form.io: không có captcha, và
    # pathname /nop-ho-so dùng chung cho mọi bước (bước nằm ở query + stepper) nên URL không tách
    # được bước. Mỏ neo duy nhất là NHÃN: cả trang chỉ có nút này mang chữ "nộp hồ sơ", không hề
    # có nút "Tiếp tục"/"Bước tiếp theo" để lẫn. Nút cũng không có id.
    # Bấm sớm không sợ đếm thừa: snapshot cho thấy nút ở trạng thái disabled="" khi chưa đủ điều
    # kiện, mà <button disabled> thì không phát sự kiện click.
    "dichvucong.bvhttdl.gov.vn": {
        "urlPattern": r"^/nop-ho-so$",
        "buttonText": ["luu va nop ho so"],
        # Lưới thứ hai phòng khi cổng đổi nhãn nút. Đã soi cả hai snapshot (bước điền và màn
        # cuối): class `style_btn` CHỈ có ở nút nộp — nút "Đóng" mang `style_btn_close`, là
        # token class khác nên selector không dính.
        "buttonSelector": "button.style_btn",
    },
    # Cổng DVC quốc gia — trang nộp một trang (React + SurveyJS) của các thủ tục hộ tịch mới:
    # form, thành phần hồ sơ và hình thức nhận kết quả cùng một trang /nop-ho-so (mã hồ sơ nằm ở
    # query nên không có ref). Nút không có id; khớp NGUYÊN VĂN nhãn để không tính nút
    # "Lưu hồ sơ" (chỉ lưu nháp) hay "Gửi Phản ánh kiến nghị" cùng trang.
    # blockedCheck: cổng validate SAU cú bấm — còn ô bắt buộc trống (SurveyJS đổi aria-invalid="true", hiện khung lỗi)
    # hoặc toast chặn ("Vui lòng nhập mã captcha") thì hồ sơ CHƯA nộp. Auto Fill (bản có hỗ trợ) chờ waitMs rồi soát,
    # bị chặn thì không ghi mốc nộp / không hỏi đánh giá; bản cũ bỏ qua khoá lạ → như cũ.
    "dichvucong.gov.vn": {
        "urlPattern": r"^/nop-ho-so$",
        "buttonText": ["luu va nop ho so"],
        "blockedCheck": {
            "waitMs": 2500,
            "fieldErrorSelector": '[aria-invalid="true"], .sd-question__erbox',
            "toastSelector": '.Toastify__toast, [role="alert"]',
            "okText": ["thanh cong"],
        },
    },
    # Cổng DVC Bộ Công an (jQuery/bootstrap): các thủ tục cư trú là trang /portal/p/home/dang-ky-<…>.html,
    # thong-bao-<…>.html, form + đính kèm + nộp cùng một trang. Nút nộp <button id="btn-save-send">Nộp hồ sơ</button>
    # (Thông báo lưu trú: id="btnSaveSend"; Đăng ký thường trú: id="btn_Save_Send"); cùng hàng có "Lưu nháp"
    # (btn-save / btnAdd / btn_Save), "In CT01", "Quay lại" —
    # khớp id/NGUYÊN nhãn "nộp hồ sơ" nên không dính các nút đó.
    # Các trang căn cước dvc-CCCD-*.html: Bước 1 "Lưu và Tiếp tục" (btnSaveNextToPage2, KHÔNG phải nộp — chỉ sang đặt
    # lịch sinh trắc học) và "Lưu và nộp hồ sơ" (btnFinishPage1) → chỉ khai nút nộp.
    "dichvucong.dancuquocgia.gov.vn": {
        "urlPattern": r"^/portal/p/home/(?:(?:dang-ky|thong-bao)-[a-z0-9-]+|dvc-CCCD-[A-Za-z0-9-]+)\.html$",
        "buttonIds": ["btn-save-send", "btnSaveSend", "btn_Save_Send", "btnFinishPage1"],
        "buttonText": ["nop ho so", "luu va nop ho so"],
    },
    # Mười cổng dưới đây chạy CÙNG nền Form.io/iGate, mỗi cổng đã đối chiếu snapshot màn cuối riêng.
    "dichvucong.danang.gov.vn": _FORMIO,
    "dvc.moc.gov.vn": _FORMIO,
    "dichvucong.ninhbinh.gov.vn": _FORMIO,      # nhãn nút cuối: "Thanh toán"
    "dichvucong.lamdong.gov.vn": _FORMIO,       # nhãn nút cuối: "Thanh toán"
    "dichvucongnnmt.mae.gov.vn": _FORMIO,       # nhãn nút cuối: "Tiếp tục"
    "dichvucongbyt.moh.gov.vn": _FORMIO,        # nhãn nút cuối: "Tiếp tục"
    "dichvucong.quangngai.gov.vn": _FORMIO,     # nhãn nút cuối: "Tiếp tục"
    "dichvucongbnv.moha.gov.vn": _FORMIO,       # nhãn nút cuối: "Tiếp tục"
    "dvc.moet.gov.vn": _FORMIO,                 # nhãn nút cuối: "Tiếp tục"
    "dichvucong-tthc.moit.gov.vn": _FORMIO,     # nhãn nút cuối: "Nộp hồ sơ"
    # Lào Cai chuyển sang nền iGate mới (cổng cũ dichvucong.laocai.gov.vn là eForm khác, không dùng luật này).
    # Nút cuối chỉ dựng sau khi tích cam đoan: <button form="captchaForm" class="… btn_next">Tiếp tục</button>.
    "dichvucongtest.laocai.gov.vn": _FORMIO,    # nhãn nút cuối: "Tiếp tục"
    # Khánh Hòa (các thủ tục đất đai cổng tỉnh): <button form="captchaForm" class="… btn_next">Đồng ý</button>.
    "dichvucong.khanhhoa.gov.vn": _FORMIO,      # nhãn nút cuối: "Đồng ý"
    # Tuyên Quang (các thủ tục đất đai cổng tỉnh) — cùng nền iGate, URL /vi/padsvc/apply-online/<id>.
    "dichvucong.tuyenquang.gov.vn": _FORMIO,
    # Quảng Trị (1.117088, trước 1.013949, cổng tỉnh) — cùng nền iGate, bước cuối có cam đoan + mã xác nhận; CHƯA đối chiếu snapshot màn
    # cuối như các cổng trên (file mapping chỉ có HTML bước 1-3).
    "dichvucong.quangtri.gov.vn": _FORMIO,
}


# Chỉ handfree: nộp xong Cổng DVC quốc gia có lúc chuyển sang "Dịch vụ công của tôi" trước khi watcher kịp thấy toast
# "Gửi hồ sơ thành công" → mở thêm trang đó cho successText. Trang này cũng là danh sách hồ sơ CŨ nên chữ trên trang
# không chứng minh vừa nộp: luồng hộ tịch mới chỉ tin khi vừa bắt được cú bấm nút nộp
# (tu_phap_moi.submitted_signal_trusted). Auto Fill không có chốt đó (dò chữ là ghi mốc nộp + hỏi đánh giá) → không nhận.
_HANDFREE_OVERRIDES: dict[str, dict] = {
    "dichvucong.gov.vn": {
        "urlPattern": r"^/(?:nop-ho-so|ho-so-cong-dan/dvc-dich-vu-cong-cua-toi)$",
        "successText": [["ho so dang xu ly", "ma ho so", "ngay nop"]],
    },
}


def portal_submit_rules(*, handfree: bool = False) -> dict[str, dict]:
    """Bộ luật nhận nút nộp: Auto Fill qua /procedures, handfree qua action arm_submit_watch."""
    if not handfree:
        return PORTAL_SUBMIT
    return {**PORTAL_SUBMIT, **{host: {**PORTAL_SUBMIT[host], **extra} for host, extra in _HANDFREE_OVERRIDES.items()}}


def needs_submit_click(hosts) -> bool:
    """Cổng Form.io dựng sẵn panel bước 4 ("Nộp hồ sơ thành công", đang ẩn) ngay từ bước đầu → chữ thành công
    dò được trong DOM KHÔNG chứng minh đã nộp; chỉ tin khi đã bắt được cú bấm nút nộp. Cổng khai needsSubmitClick
    (màn kết quả trùng màn xem hồ sơ cũ) cũng vậy."""
    rules = [PORTAL_SUBMIT.get(str(h or "").lower()) for h in hosts or ()]
    return any(rule is _FORMIO or (rule or {}).get("needsSubmitClick") for rule in rules)
