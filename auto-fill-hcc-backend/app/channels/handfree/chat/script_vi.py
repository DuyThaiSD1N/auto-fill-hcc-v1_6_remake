"""Lời thoại tiếng Việt của bot — TÁCH KHỎI logic (docs/03a §3, giọng theo prototype).

Quy ước: mỗi mục có `md` (hiện trong chat, được dùng markdown) và `tts` (đọc loa —
KHÔNG markdown, câu ngắn, số/tên đọc được). Sửa giọng điệu chỉ sửa file này.
{Chỗ trống} được flow.format() điền bằng str.format — đừng đổi tên biến trong ngoặc.
"""
# Card đánh giá dùng CHUNG với Auto Fill: phiếu gắn vào HỒ SƠ chứ không gắn vào hội thoại.
# Để mỗi kênh một bản là hai kênh hỏi khác câu rồi cộng chung vào một con số.
from app.dossiers.rating_card import RATING_CARD  # noqa: F401  (re-export cho flow.py)

GREET = {
    "md": (
        "**Xin chào công dân!** Tôi là Trợ lý nhân dân.\n\n"
        "Công dân kiểm tra **nơi làm thủ tục**, rồi **chọn thủ tục** bên dưới (bấm thẻ hoặc nói tên) ạ."
    ),
    "tts": "Xin chào công dân, tôi là Trợ lý nhân dân. Công dân bấm chọn, hoặc nói tên thủ tục cần làm ạ.",
}

# Thứ tự MỚI: chọn thủ tục trước, chọn nơi sau. Màn chào không còn card chọn nơi nên câu chào
# cũng không được bảo công dân "kiểm tra nơi làm thủ tục bên dưới".
# Công dân chỉ nói "bắt đầu" (chưa nêu thủ tục) ở màn chào.
GREET_START_ONLY = {
    "md": "Dạ, công dân **chọn thủ tục** bên dưới hoặc nói tên thủ tục cần làm ạ.",
    "tts": "Dạ, công dân chọn thủ tục bên dưới hoặc nói tên thủ tục cần làm ạ.",
}
GREET_PROCEDURE_FIRST = {
    "md": (
        "**Xin chào công dân!** Tôi là Trợ lý nhân dân.\n\n"
        "Công dân **chọn thủ tục** bên dưới (bấm thẻ hoặc nói tên) ạ."
    ),
    "tts": "Xin chào công dân, tôi là Trợ lý nhân dân. Công dân bấm chọn, hoặc nói tên thủ tục cần làm ạ.",
}

# Kiosk tự phục vụ: thủ tục chọn trên app kiosk (app chỉ ghi nhận hồ sơ đi qua màn chọn của nó), trợ lý đi tiếp khi hồ
# sơ mở ra. Màn chào chỉ có lời chào cạnh robot nên câu đọc gánh luôn lời dặn đổi thủ tục bằng nút Trang chủ của kiosk.
KIOSK_GREET = {
    "md": (
        "**Xin chào công dân!** Tôi là Trợ lý nhân dân.\n\n"
        "Công dân **chọn thủ tục trên màn hình kiosk**, khi hồ sơ mở ra tôi sẽ hỗ trợ tiếp ạ."
    ),
    "tts": (
        "Xin chào công dân, tôi là Trợ lý nhân dân. Công dân chọn thủ tục trên màn hình kiosk, khi hồ sơ mở ra tôi sẽ "
        "hỗ trợ tiếp ạ. Muốn làm thủ tục khác, công dân bấm nút Trang chủ của kiosk."
    ),
}
KIOSK_CHOOSE_ON_APP = {
    "md": "Dạ, công dân **chọn thủ tục trên màn hình kiosk** ạ. Khi hồ sơ mở ra, tôi sẽ hỗ trợ tiếp.",
    "tts": "Dạ, công dân chọn thủ tục trên màn hình kiosk ạ. Khi hồ sơ mở ra, tôi sẽ hỗ trợ tiếp.",
}
# Kiosk: bấm "Không phải" / nói không ở thẻ xác nhận thủ tục (hồ sơ mở từ app kiosk không đúng thủ tục cần làm).
KIOSK_NOT_THIS = {
    "md": "Dạ, công dân bấm nút **Trang chủ** của kiosk để chọn lại thủ tục ạ.",
    "tts": "Dạ, công dân bấm nút Trang chủ của kiosk để chọn lại thủ tục ạ.",
}
# Dòng nhắc dưới lời chào sau khi bấm "Trò chuyện mới" trên kiosk (trang cổng giữ nguyên, không về trang chủ DVC).
KIOSK_HOME_HINT = {
    "md": "Muốn làm thủ tục khác, công dân bấm nút **Trang chủ** của kiosk.",
    "tts": "Muốn làm thủ tục khác, công dân bấm nút Trang chủ của kiosk.",
}

# Nơi làm thủ tục giờ hiện NGAY TRONG lượt xác nhận → mời công dân soát nó trước khi đồng ý.
# Hỏi thẳng cả ba thứ trong MỘT câu (thủ tục + nơi làm + đối tượng) thay vì bảo "kiểm tra bên
# dưới": người lớn tuổi đọc câu hỏi có/không nhanh hơn là tự đối chiếu ba dòng trong card.
CONFIRM_PROCEDURE_WITH_LOCATION = {
    "md": (
        "Dạ, công dân làm **{procedure}** · tại **{place}** · **{subject}** — đúng không ạ?\n\n"
        "Đúng → bấm **Đồng ý**. Chưa đúng → chọn lại bên dưới → bấm **Đồng ý**."
    ),
    "tts": (
        # Chỉ đọc vế "đúng thì bấm Đồng ý"; vế chọn lại khi chưa đúng đã có trên màn hình, đọc thêm thì dài.
        # Thêm "Nếu": "…đúng không ạ? Đúng thì…" hai chữ "đúng" sát nhau làm giọng đọc nghe như bị lắp.
        "Dạ, công dân làm thủ tục {procedure}, tại {place}, {subject}, đúng không ạ? "
        "Nếu đúng thì bấm Đồng ý."
    ),
}

# Tab đang mở sẵn hồ sơ của thủ tục (chat/page_resume.py): cơ quan + đối tượng đã chọn trên cổng nên không hỏi nơi làm.
# Chỉ tiếng Việt — chế độ Mông hỏi bằng CONFIRM_PROCEDURE (nợ dịch).
PAGE_RESUME_CONFIRM = {
    "md": (
        "Dạ, công dân đã mở sẵn **{procedure}** trên cổng, đang ở bước **{step}**. "
        "Tôi đi tiếp từ bước này, tại nơi công dân đã chọn trên cổng — đúng không ạ?\n\n"
        "Đúng → bấm **Đồng ý**. Muốn làm thủ tục khác → bấm **Chọn thủ tục khác**."
    ),
    "tts": (
        "Dạ, công dân đã mở sẵn thủ tục {procedure} trên cổng, đang ở bước {step}. "
        "Nếu đúng thì bấm Đồng ý, tôi đi tiếp từ bước này ạ."
    ),
}

PAGE_RESUME_GO = {
    "md": "Dạ, trang **{procedure}** đã mở sẵn nên tôi không mở lại trang, đi tiếp từ bước **{step}** ạ.",
    "tts": "Dạ, trang đã mở sẵn, tôi đi tiếp từ bước {step} ạ.",
}

GREET_RETURNING = {
    "md": (
        "Công dân đang làm dở **{procedure}** (bước: {step_label}). "
        "**Tiếp tục** hay **làm thủ tục khác** ạ?"
    ),
    "tts": "Dạ, công dân đang làm dở thủ tục {procedure}. Làm tiếp, hay làm thủ tục khác ạ?",
}

CONFIRM_PROCEDURE = {
    "md": "Dạ, công dân làm **{procedure}** tại **{place}**, đúng không ạ?",
    "tts": "Dạ, công dân làm thủ tục {procedure}, tại {place}, đúng không ạ?",
}

PROCEDURE_NOT_RECOGNIZED = {
    "md": (
        "Dạ tôi chưa nhận ra thủ tục ạ. "
        "Công dân **chọn 1 trong {count} thủ tục** bên dưới, hoặc nói lại tên."
    ),
    "tts": "Dạ, tôi chưa nhận ra thủ tục. Công dân chọn trong danh sách, hoặc nói lại tên ạ.",
}

# Câu gõ/nói hợp với nhiều thủ tục → hỏi lại kèm nút gợi ý. options_* là tên thủ tục lấy từ registry.
PROCEDURE_UNCLEAR = {
    "md": "Dạ, công dân cần thủ tục nào ạ?\n\n{options_md}",
    "tts": "Dạ, có phải {options_tts} không ạ? Công dân bấm chọn giúp tôi.",
}

# Thủ tục đặc thù tỉnh (provinceOnly) mà tài khoản đang đăng nhập ở tỉnh khác → không mở được.
PROCEDURE_PROVINCE_LOCKED = {
    "md": "Dạ, **{procedure}** chỉ làm được ở **{provinces}** ạ. Công dân chọn thủ tục khác bên dưới.",
    "tts": "Dạ, thủ tục này chỉ làm được ở {provinces}. Công dân chọn thủ tục khác ạ.",
}

# Tỉnh của tài khoản chưa "Hoàn thiện phần mềm" thủ tục này (bảng _HOAN_THIEN_THEO_TINH ở procedure_registry).
PROCEDURE_NOT_READY_IN_PROVINCE = {
    "md": "Dạ, **{procedure}** hiện chưa làm được ở **{province}** ạ. Công dân chọn thủ tục khác bên dưới.",
    "tts": "Dạ, thủ tục này hiện chưa làm được ở {province}. Công dân chọn thủ tục khác ạ.",
}

GUIDE_LOGIN = {
    "md": "Nếu trang hiện mã đăng nhập: mở app **VNeID** → **Quét QR** → quét mã trên màn hình ạ.",
    # [TTS-TẠM 17/09/2026] đọc VNeID→"vi en ai đi", QR→"quy rờ", bỏ CON SỐ tài liệu (để thu âm/cache tiếng Mông). Gỡ mốc này + bỏ comment khối dưới là về bản cũ.
    # "tts": (
    # "Công dân mở app VNeID trên điện thoại chọn Quét QR, rồi quét mã trên màn hình để đăng nhập. "
    # "Đăng nhập xong em sẽ hướng dẫn tiếp ạ."
    # ),
    "tts": "Nếu trang hiện mã, công dân mở ứng dụng vi en ai đi, chọn Quét quy rờ, rồi quét mã ạ.",
}

# Hệ thống Đăng ký hộ kinh doanh (hokinhdoanh.dkkd.gov.vn): chưa đăng nhập thì cổng mở trang chào
# HkdLogOn.aspx, KHÔNG có mã QR — phải bấm nút "ĐĂNG NHẬP" ở góc trên bên phải mới sang VNeID.
HKD_GUIDE_LOGIN = {
    "md": (
        "Nếu trang chưa đăng nhập: công dân bấm nút **ĐĂNG NHẬP** ở **góc trên bên phải** màn hình "
        "→ đăng nhập bằng **VNeID** ạ."
    ),
    "tts": (
        "Nếu trang chưa đăng nhập, công dân bấm nút Đăng nhập ở góc trên bên phải màn hình, "
        "rồi đăng nhập bằng vi en ai đi ạ."
    ),
}

# Máy quét / chọn tệp từ máy: công dân chủ động bấm "Đã đưa đủ" khi xong. Câu này NỐI vào SCAN_PICK.
SCAN_AUTO_RUN_NOTE = {
    "md": " Xong hết → bấm **Đã đưa đủ giấy tờ** ạ.",
    "tts": " Xong hết thì bấm Đã đưa đủ giấy tờ ạ.",
}

GUIDE_AGENCY_SELECT = {
    "md": (
        "Tôi đang mở **{procedure}**, tự chọn **{ward}, {province}** và bấm **Nộp trực tuyến**. "
        "Công dân chờ chút ạ."
    ),
    "tts": "Tôi đang mở trang và tự chọn cơ quan. Công dân chờ tôi chút ạ.",
}

# Thủ tục nộp thẳng (agencyDirectSubmit, vd cấp thị thực 1.001194): trang DVCQG không cần chọn tỉnh/xã — trợ lý bấm
# Nộp hồ sơ → Nộp trực tuyến, sang Cổng DVC Bộ Công an bấm tiếp Nộp hồ sơ.
GUIDE_AGENCY_DIRECT = {
    "md": (
        "Tôi đang mở **{procedure}**, tự bấm **Nộp hồ sơ** → **Nộp trực tuyến**, rồi bấm **Nộp hồ sơ** trên Cổng dịch "
        "vụ công Bộ Công an. Công dân chờ chút ạ."
    ),
    "tts": "Tôi đang mở trang và tự bấm nộp hồ sơ. Công dân chờ tôi chút ạ.",
}

# Trang DVCQG của thủ tục nộp thẳng: không bấm được "Nộp hồ sơ" / "Nộp trực tuyến" → công dân bấm tay (KHÔNG chọn tỉnh/xã).
AGENCY_DIRECT_FAILED = {
    "md": (
        "⚠️ Tôi chưa tự bấm được (*{error}*).\n\n"
        "Công dân bấm **Nộp hồ sơ** (không cần chọn tỉnh, xã) → **Nộp trực tuyến** ạ."
    ),
    "tts": "Dạ, tôi chưa tự bấm được. Công dân bấm Nộp hồ sơ, rồi Nộp trực tuyến ạ.",
}

# Trang thủ tục của cổng Bộ Công an: không bấm được "Nộp hồ sơ" → công dân bấm tay.
BCA_TTHC_FAILED = {
    "md": (
        "Tôi chưa bấm được **Nộp hồ sơ** trên trang thủ tục của Cổng dịch vụ công Bộ Công an ({error}). "
        "Công dân bấm nút **Nộp hồ sơ** trên trang giúp tôi ạ."
    ),
    "tts": "Tôi chưa bấm được nút nộp hồ sơ. Công dân bấm nút Nộp hồ sơ trên trang giúp tôi ạ.",
}

# Thủ tục cổng Bộ NN&MT (agencyProvinceOnly): trang DVCQG chỉ cần chọn TỈNH rồi Đồng ý;
# kết quả đầu tiên "Nộp trực tuyến" chính là Sở chuyên ngành.
GUIDE_AGENCY_SELECT_PROVINCE = {
    "md": (
        "Tôi đang mở **{procedure}**, tự chọn **tỉnh {province}** → **{agency}** → **Nộp trực tuyến**. "
        "Công dân chờ chút ạ."
    ),
    "tts": "Tôi đang mở trang và tự chọn cơ quan. Công dân chờ tôi chút ạ.",
}

# Hỏi "Trường hợp giải quyết" (cấp mới / cấp lại) NGAY sau khi xác nhận thủ tục — lựa chọn
# này quyết định option trên cổng MAE nên phải chốt trước khi mở trang.
# Danh sách trường hợp do REGISTRY của từng thủ tục quyết định (variants.options) — dựng sẵn
# thành {options_md}/{options_tts} rồi mới nhét vào đây, nên câu này dùng chung cho mọi thủ tục
# có bước "Chọn trường hợp giải quyết", không riêng cấp mới/cấp lại.
CHOOSE_VARIANT = {
    "md": "Dạ, **{procedure}** có {count} trường hợp, công dân chọn 1 ạ:\n\n{options_md}",
    "tts": "Dạ, có {count} trường hợp: {options_tts}. Công dân chọn trường hợp nào ạ?",
}

CHOOSE_VARIANT_REMIND = {
    "md": "Dạ, công dân chọn 1 trường hợp ạ:\n\n{options_md}",
    "tts": "Dạ, công dân chọn một trường hợp: {options_tts} ạ.",
}

# Bước "Chọn trường hợp giải quyết" ở dạng HỘP THOẠI chỉ có Đơn vị thực hiện + Trường hợp giải
# quyết (cổng Bộ Xây dựng) — không có ô Tỉnh/radio Sở như trang MAE nên không nhắc tới chúng.
VARIANT_DIALOG_AUTOFILL_GUIDE = {
    "md": "Tôi chọn **{variant_label}** → bấm **Đồng ý** để sang trang kê khai ạ.",
    "tts": "Dạ, tôi chọn trường hợp {variant_label}, rồi bấm Đồng ý ạ.",
}

# Hộp thoại "Chọn trường hợp giải quyết" của cổng Bộ Xây dựng — danh sách lựa chọn ĐỌC TỪ CỔNG
# (ô Đơn vị thực hiện = nơi xử lý, ô Trường hợp giải quyết = trường hợp kèm thời gian). Chỉ hỏi
# những ô có từ 2 lựa chọn; {questions} = "nơi xử lý" / "trường hợp giải quyết" / cả hai.
CHOOSE_MAE_DIALOG = {
    "md": (
        "Dạ, thủ tục **{procedure}** cần chọn **{questions}** ạ.\n\n{options_md}\n\n"
        "Công dân chọn ở thẻ bên dưới rồi bấm **Xác nhận**, hoặc nói tên lựa chọn giúp tôi nhé ạ."
    ),
    "tts": (
        "Dạ, thủ tục này cần chọn {questions}. {options_tts}. Công dân chọn ở thẻ bên dưới, "
        "hoặc nói tên lựa chọn giúp tôi nhé ạ."
    ),
}

# Trường hợp giải quyết chia thành vài ý ngắn (maeDialogChoice.facets): chọn trên thẻ, không đọc tên từng lựa chọn.
CHOOSE_MAE_DIALOG_FACETS = {
    "md": (
        "Dạ, thủ tục **{procedure}** cần chọn **{questions}** ạ.\n\n{options_md}\n\n"
        "Công dân chọn ở thẻ bên dưới rồi bấm **Xác nhận**, tôi sẽ chọn đúng trường hợp trên cổng giúp nhé ạ."
    ),
    "tts": (
        "Dạ, thủ tục này cần chọn {questions}. {options_tts}. Công dân chọn ở thẻ bên dưới rồi bấm xác nhận "
        "giúp tôi nhé ạ."
    ),
}

MAE_DIALOG_FACETS_NO_MATCH = {
    "md": (
        "Dạ, cổng không có trường hợp **{choice}** ạ. Công dân chọn lại giúp tôi ở thẻ bên dưới rồi bấm "
        "**Xác nhận** nhé ạ."
    ),
    "tts": "Dạ, cổng không có trường hợp ghép như vậy. Công dân chọn lại giúp tôi ở thẻ bên dưới nhé ạ.",
}

CHOOSE_MAE_DIALOG_REMIND = {
    "md": (
        "Dạ, công dân chọn giúp tôi **{questions}** ở thẻ bên dưới rồi bấm **Xác nhận** để tôi "
        "làm tiếp ạ."
    ),
    "tts": "Dạ, công dân chọn giúp tôi {questions} ở thẻ bên dưới rồi bấm xác nhận để tôi làm tiếp ạ.",
}

MAE_DIALOG_FAILED = {
    "md": (
        "⚠️ Tôi chưa chọn tự động được trên trang: *{error}*\n\n"
        "Công dân chọn tay giúp tôi ở hộp thoại **Chọn trường hợp giải quyết**: Đơn vị thực hiện "
        "**{agency}**, Trường hợp giải quyết **{process}**, rồi bấm **Đồng ý** ạ."
    ),
    "tts": (
        "Tôi chưa chọn tự động được ạ. Công dân chọn tay giúp tôi đơn vị thực hiện và trường hợp "
        "giải quyết ở hộp thoại trên trang, rồi bấm đồng ý ạ."
    ),
}

MAE_DIALOG_AUTOFILL_GUIDE = {
    "md": "Dạ, tôi chọn {choice_md} rồi ấn **Đồng ý** để sang trang kê khai nhé ạ.",
    "tts": "Dạ, tôi chọn {choice_tts} rồi ấn đồng ý để sang trang kê khai nhé ạ.",
}

# Trang MAE "chọn nơi và loại": bot tự điền Tỉnh + Sở + Trường hợp giải quyết rồi bấm
# "Đồng ý và tiếp tục" — câu hướng dẫn theo yêu cầu nghiệp vụ.
MAE_AGENCY_AUTOFILL_GUIDE = {
    "md": "Tôi chọn **tỉnh {province}** · **{agency}** · **{variant_label}** → bấm **Đồng ý và tiếp tục** ạ.",
    "tts": "Dạ, tôi chọn tỉnh {province}, {agency}, trường hợp {variant_label}, rồi bấm Đồng ý và tiếp tục ạ.",
}

# Hộp thoại chọn cơ quan của cổng bộ KHÔNG có ô "Trường hợp giải quyết" (vd Bộ Nội vụ: UBND tỉnh →
# Sở/Ban ngành → Sở Nội vụ). Câu của MAE nhắc tên trường hợp nên dùng lại sẽ ra câu cụt.
AGENCY_DEPT_DIALOG_AUTOFILL_GUIDE = {
    "md": "Tôi chọn **UBND {province}** · **{agency}** → bấm **Đồng ý và tiếp tục** ạ.",
    "tts": "Dạ, tôi chọn ủy ban nhân dân {province}, {agency}, rồi bấm Đồng ý và tiếp tục ạ.",
}

# Cùng hộp thoại đó nhưng thủ tục giải quyết ở CẤP XÃ (Bộ Nội vụ, người có công từ trần): chọn
# Tỉnh + Phường/Xã chứ không phải Sở, nên câu trên dùng lại sẽ đọc sai cấp cơ quan.
AGENCY_WARD_DIALOG_AUTOFILL_GUIDE = {
    "md": "Tôi chọn **{province}** · **{ward}** → bấm **Đồng ý và tiếp tục** ạ.",
    "tts": "Dạ, tôi chọn {province}, {ward}, rồi bấm Đồng ý và tiếp tục ạ.",
}

MAE_AGENCY_FAILED = {
    "md": (
        "⚠️ Tôi chưa tự chọn được (*{error}*).\n\n"
        "Công dân chọn tay: "
        "**Tỉnh {province}** → **Sở/Ban ngành** → **{agency}** → **{variant_label}** → bấm "
        "**Đồng ý và tiếp tục** ạ."
    ),
    "tts": (
        "Dạ, tôi chưa tự chọn được. "
        "Công dân chọn tỉnh {province}, {agency}, trường hợp {variant_label}, "
        "rồi bấm Đồng ý và tiếp tục ạ."
    ),
}

MAE_AGENCY_WARD_FAILED = {
    "md": (
        "⚠️ Tôi chưa tự chọn được (*{error}*).\n\n"
        "Công dân chọn tay: **{province}** → **Phường/Xã** → **{ward}** → bấm **Đồng ý và tiếp tục** ạ."
    ),
    "tts": (
        "Dạ, tôi chưa tự chọn được. "
        "Công dân chọn {province}, phường xã {ward}, rồi bấm Đồng ý và tiếp tục ạ."
    ),
}

# Liên thông: trang "Chọn cơ quan thực hiện" (Angular, KHÔNG có needsAgencySelect nên bot không
# tự chọn) → dặn người dân chọn tỉnh/xã + bấm tiếp, nói 1 lần; sang trang kê khai thì thôi.
AGENCY_MANUAL_GUIDE = {
    "md": "Công dân chọn **tỉnh, xã** trên trang → bấm **Chuyển bước tiếp theo** ạ.",
    "tts": "Công dân chọn tỉnh và xã trên trang, rồi bấm Chuyển bước tiếp theo ạ.",
}

# Trợ lý ĐIỀN HỘ bước chọn cơ quan (liên thông khai sinh): loại khai sinh, tỉnh/xã theo nơi ở,
# trường hợp khai sinh/ĐKTT, tick "Cùng địa bàn". Điền xong người dân tự bấm "Chuyển bước tiếp theo".
AGENCY_AUTOFILL_GUIDE = {
    "md": (
        "Tôi đang chọn **cơ quan thực hiện** theo nơi ở **{ward}, {province}**. "
        "Xong → công dân bấm **Chuyển bước tiếp theo** ạ."
    ),
    "tts": "Tôi đang chọn cơ quan cho công dân. Xong thì công dân bấm Chuyển bước tiếp theo ạ.",
}

# MỘT CÂU duy nhất đọc TRÊN chính trang login SSO (Hướng A): xác nhận cơ quan + dặn VNeID/Quét QR
# gộp lại (không tách 2 bong bóng). Panel còn hiện → đọc đủ → đọc xong FE thu gọn
# (action collapse_after_tts ở flow) để lộ mã QR cho công dân quét.
# Trang đăng nhập VNeID lỗi không dựng mã QR (khung QR trống).
LOGIN_QR_MISSING = {
    "md": ("⚠️ Trang VNeID chưa hiện **mã QR** ạ.\n\n"
           "Công dân bấm **Tải lại trang** bên dưới để hiện mã QR, hoặc đăng nhập bằng số định danh và mật khẩu."),
    "tts": ("Trang VNeID chưa hiện mã QR ạ. Công dân bấm tải lại trang bên dưới để hiện mã QR "
            "hoặc đăng nhập bằng số định danh và mật khẩu."),
}
# Extension cũ chưa có nút tải lại trang.
LOGIN_QR_MISSING_F5 = {
    "md": ("⚠️ Trang VNeID chưa hiện **mã QR** ạ.\n\n"
           "Công dân bấm phím **F5** để tải lại trang, hoặc đăng nhập bằng số định danh và mật khẩu."),
    "tts": ("Trang VNeID chưa hiện mã QR ạ. Công dân bấm phím F5 để tải lại trang "
            "hoặc đăng nhập bằng số định danh và mật khẩu."),
}
QR_LOGIN_GUIDE = {
    "md": (
        "✓ Đã chọn **{ward}, {province}**.\n\n"
        "Công dân mở app **VNeID** → **Quét QR** → quét mã trên màn hình ạ."
    ),
    # [TTS-TẠM 17/09/2026] đọc VNeID→"vi en ai đi", QR→"quy rờ", bỏ CON SỐ tài liệu (để thu âm/cache tiếng Mông). Gỡ mốc này + bỏ comment khối dưới là về bản cũ.
    # "tts": (
    # "Em đã chọn cơ quan {ward}, {province} và mở bước đăng nhập ạ. "
    # "Công dân mở app VNeID chọn Quét QR rồi quét mã trên màn hình để đăng nhập. Xong em hướng dẫn tiếp ạ."
    # ),
    "tts": (
        "Tôi đã chọn cơ quan. "
        "Công dân mở ứng dụng vi en ai đi, chọn Quét quy rờ, rồi quét mã trên màn hình ạ."
    ),
}

# Các modal xác thực nối tiếp dùng chung URL SSO. Extension chỉ nhận diện trạng thái trang;
# toàn bộ lời hướng dẫn vẫn do backend quản lý.
VNEID_LOGIN_CODE_GUIDE = {
    "md": "Công dân nhập **mã xác nhận** → bấm **Xác nhận** ạ.",
    "tts": "Công dân nhập mã xác nhận, rồi bấm Xác nhận ạ.",
}

VNEID_DATA_SHARING_GUIDE = {
    "md": (
        "Công dân tích ô **“Tôi đã đọc và hiểu rõ…”** → bấm **Xác nhận chia sẻ** → nhập "
        "**passcode VNeID** (6 số) ạ."
    ),
    # [TTS-TẠM 17/09/2026] đọc VNeID→"vi en ai đi", QR→"quy rờ", bỏ CON SỐ tài liệu (để thu âm/cache tiếng Mông). Gỡ mốc này + bỏ comment khối dưới là về bản cũ.
    # "tts": (
    # "Công dân tích vào ô Tôi đã đọc và hiểu rõ nội dung mục đích, quyền và nghĩa vụ "
    # "của chủ thể dữ liệu, và đồng ý với các nội dung này. Sau đó bấm Xác nhận chia sẻ "
    # "rồi nhập passcode 6 số của ứng dụng VNeID để tiếp tục ạ."
    # ),
    "tts": (
        "Công dân tích ô Tôi đã đọc và hiểu rõ, bấm Xác nhận chia sẻ, "
        "rồi nhập mật mã sáu số của vi en ai đi ạ."
    ),
}

VNEID_PASSCODE_GUIDE = {
    "md": "Công dân nhập **passcode VNeID** (6 số) → bấm **Xác nhận** ạ.",
    # [TTS-TẠM 17/09/2026] đọc VNeID→"vi en ai đi", QR→"quy rờ", bỏ CON SỐ tài liệu (để thu âm/cache tiếng Mông). Gỡ mốc này + bỏ comment khối dưới là về bản cũ.
    # "tts": (
    # "Công dân vui lòng nhập passcode VNeID gồm 6 chữ số vào màn hình, "
    # "sau đó bấm Xác nhận để tiếp tục ạ."
    # ),
    "tts": "Công dân nhập mật mã sáu số, rồi bấm Xác nhận ạ.",
}

# Người dân gõ/nói giữa lúc chờ — nhắc NGẮN theo đúng việc đang chờ, kèm nút phao.
WAIT_LOGIN_REMIND = {
    "md": (
        "Tôi đang chờ công dân **đăng nhập VNeID** ạ. "
        "Đã vào trang kê khai mà tôi chưa nhận ra → bấm nút dưới."
    ),
    "tts": "Dạ, tôi đang chờ công dân đăng nhập. Đã vào trang kê khai thì bấm nút bên dưới ạ.",
}

# Nút phao chỉ yêu cầu extension kiểm tra lại DOM, không phải lời xác nhận đã đăng nhập.
# Hai câu này được dùng khi chính lần kiểm tra tay cho thấy trang vẫn chưa sẵn sàng.
LOGIN_STILL_REQUIRED = {
    "md": "Trang vẫn ở bước **đăng nhập VNeID**. Công dân đăng nhập xong, tôi tự làm tiếp ạ.",
    # [TTS-TẠM 17/09/2026] đọc VNeID→"vi en ai đi", QR→"quy rờ", bỏ CON SỐ tài liệu (để thu âm/cache tiếng Mông). Gỡ mốc này + bỏ comment khối dưới là về bản cũ.
    # "tts": (
    # "Trang hiện tại vẫn đang ở bước đăng nhập VNeID. Công dân hoàn tất đăng nhập "
    # "giúp em. Khi vào trang làm hồ sơ em sẽ tự nhận ra ạ."
    # ),
    "tts": "Dạ, trang vẫn ở bước đăng nhập. Công dân đăng nhập xong, tôi tự làm tiếp ạ.",
}

PORTAL_NOT_READY = {
    "md": "Trang **chưa vào phần làm hồ sơ**. Công dân làm tiếp trên cổng, tới nơi tôi tự nhận ra ạ.",
    "tts": "Dạ, trang chưa vào phần làm hồ sơ. Công dân làm tiếp trên trang ạ.",
}

WAIT_PORTAL_REMIND = {
    "md": "Tôi đang chờ trang sang **bước kê khai** ạ. Đã thấy tờ khai mà tôi chưa nhận ra → bấm nút dưới.",
    "tts": "Dạ, tôi đang chờ trang kê khai. Đã thấy tờ khai thì công dân bấm nút bên dưới ạ.",
}

WAIT_ATTACH_PORTAL_REMIND = {
    "md": (
        "Tôi đang chờ trang sang **Thành phần hồ sơ** ạ. "
        "Đã thấy bảng đính kèm mà tôi chưa nhận ra → bấm nút dưới."
    ),
    "tts": "Dạ, tôi đang chờ trang thành phần hồ sơ. Đã thấy bảng đính kèm thì công dân bấm nút bên dưới ạ.",
}

AGENCY_SELECT_FAILED = {
    "md": (
        "⚠️ Tôi chưa tự chọn được cơ quan (*{error}*).\n\n"
        "Công dân chọn **{ward}, {province}** → bấm **Đồng ý** ạ."
    ),
    "tts": "Dạ, tôi chưa tự chọn được. Công dân chọn {ward}, {province}, rồi bấm Đồng ý ạ.",
}

# Thủ tục mà trang kết quả DVCQG ra NHIỀU thẻ (Sở lẫn UBND xã cùng tiếp nhận) và thẻ đầu KHÔNG
# phải thẻ đúng. Bản trợ lý chưa biết chọn thẻ theo chữ → dặn công dân làm tay cả bước, không để
# nó bấm thẻ đầu.
AGENCY_CARD_MANUAL_GUIDE = {
    "md": (
        "Công dân chọn **{area}** → **Đồng ý** → bấm **Nộp trực tuyến** ở thẻ có dòng "
        "**{card}** ạ.\n\n"
        "⚠️ Không bấm thẻ đầu tiên (thẻ của Sở)."
    ),
    "tts": (
        "Dạ, công dân chọn {area}, bấm Đồng ý. "
        "Rồi bấm Nộp trực tuyến ở thẻ có dòng {card}, không bấm thẻ đầu tiên ạ."
    ),
}

# Gạt "Sở" xong cổng điền sẵn Sở đầu danh sách, nhưng tỉnh này tiếp nhận ở cơ quan khác (agencySoByProvince).
# Bản trợ lý chưa biết chọn cơ quan theo tên → dặn công dân chọn tay, không để nó nộp vào Sở điền sẵn.
SO_AGENCY_MANUAL_GUIDE = {
    "md": (
        "Công dân chọn **{province}** → tích **Sở** → ở ô bên dưới chọn **{agency}** → bấm **Nộp hồ sơ** "
        "(hoặc **Đồng ý**) rồi **Nộp trực tuyến** ạ."
    ),
    "tts": (
        "Dạ, công dân chọn {province}, tích ô Sở, rồi ở ô bên dưới chọn {agency}. "
        "Xong bấm Nộp hồ sơ, rồi Nộp trực tuyến ạ."
    ),
}

# Đã chọn xong tỉnh/xã + Đồng ý nhưng không thấy thẻ đúng cơ quan để bấm "Nộp trực tuyến".
# Chặng cổng tỉnh (registry provincePortalFlow, vd Quảng Ninh): sau "Nộp trực tuyến" cổng quốc gia ném sang cổng
# tỉnh — bảng thủ tục, đăng nhập VNeID riêng của cổng tỉnh, modal "Thông tin chung".
PROVINCE_PORTAL_LOGIN = {
    "md": (
        "Cổng dịch vụ công **{province}** cần đăng nhập riêng ạ.\n\n"
        "Công dân bấm **Đăng nhập bằng VNeID** rồi quét mã QR như lúc nãy. Đăng nhập xong tôi chọn tiếp thủ tục."
    ),
    "tts": (
        "Dạ, cổng dịch vụ công {province} cần đăng nhập riêng. Công dân bấm Đăng nhập bằng VNeID, "
        "quét mã QR như lúc nãy. Xong tôi chọn tiếp thủ tục ạ."
    ),
}
PROVINCE_ROW_MANUAL = {
    "md": "Công dân bấm **Nộp hồ sơ** ở {row} trong danh sách thủ tục giúp tôi ạ.",
    "tts": "Dạ, công dân bấm Nộp hồ sơ ở {row} trong danh sách thủ tục giúp tôi ạ.",
}
PROVINCE_ROW_FAILED = {
    "md": (
        "⚠️ Tôi chưa tự chọn được dòng thủ tục ({error}).\n\n"
        "Công dân bấm **Nộp hồ sơ** ở {row} giúp tôi ạ."
    ),
    "tts": "Dạ, tôi chưa tự chọn được dòng thủ tục. Công dân bấm Nộp hồ sơ ở {row} giúp tôi ạ.",
}
PROVINCE_INFO_MANUAL = {
    "md": (
        "Ở ô **Thông tin chung**, công dân chọn Cơ quan thực hiện **{agency}**, chọn nốt các ô còn trống "
        "rồi bấm **Xác nhận** giúp tôi ạ."
    ),
    "tts": (
        "Dạ, ở ô Thông tin chung, công dân chọn cơ quan thực hiện {agency}, chọn nốt các ô còn trống "
        "rồi bấm Xác nhận giúp tôi ạ."
    ),
}
AGENCY_CARD_MISSING = {
    "md": (
        "⚠️ Tôi chưa thấy thẻ có dòng **{card}** ạ.\n\n"
        "Công dân tìm thẻ đó → bấm **Nộp trực tuyến**. Không bấm thẻ đầu tiên (thẻ của Sở)."
    ),
    "tts": (
        "Dạ, tôi chưa thấy thẻ có dòng {card}. "
        "Công dân tìm thẻ đó, bấm Nộp trực tuyến, không bấm thẻ đầu tiên ạ."
    ),
}

# Cổng DVC Bộ Công an (registry `bcaPortal`). Câu mở trang chỉ báo đang chuyển; hướng dẫn chọn cơ
# quan nói khi trang đã hiện khối "Cơ quan thực hiện".
BCA_PORTAL_OPEN = {
    "md": "Dạ, tôi đang mở trang **{procedure}** trên Cổng dịch vụ công Bộ Công an ạ.",
    "tts": "Dạ, tôi đang mở trang {procedure} ạ.",
}

# Hỏi nơi đăng ký tạm trú để chọn hộ khối "Cơ quan thực hiện" (đi kèm thẻ chọn Tỉnh → Xã, chọn xong mới có nút điền).
BCA_AGENCY_ASK = {
    "md": (
        "Dạ, công dân đăng ký tạm trú ở **tỉnh/thành phố** và **xã/phường** nào ạ?\n\n"
        "Công dân chọn **Tỉnh/Thành phố** rồi **Phường/Xã** ở thẻ bên dưới, xong bấm **Điền cơ quan thực hiện** "
        "để tôi chọn giúp trên trang. Chọn xong trang mới hiện các mục tiếp theo."
    ),
    "tts": (
        "Dạ, công dân chọn tỉnh, thành phố rồi xã, phường nơi đăng ký tạm trú ở bên dưới, "
        "xong bấm Điền cơ quan thực hiện giúp tôi ạ."
    ),
}

BCA_AGENCY_ASK_PREFILLED = {
    "md": (
        "Dạ, công dân đăng ký tạm trú ở **{ward}, {province}** phải không ạ?\n\n"
        "Nếu đúng, công dân bấm **Điền cơ quan thực hiện** là tôi chọn giúp trên trang. "
        "Nếu ở nơi khác, công dân chọn lại ở thẻ bên dưới nhé."
    ),
    "tts": (
        "Dạ, công dân đăng ký tạm trú ở {ward}, {province} phải không ạ? Nếu đúng, công dân bấm "
        "Điền cơ quan thực hiện là tôi chọn giúp trên trang."
    ),
}

# Cổng Bộ Công an, thủ tục khai `bcaAgencyPlace` (Thông báo lưu trú: "nơi lưu trú", Đăng ký thường trú: "nơi đăng ký
# thường trú"): cơ quan thực hiện là công an xã/phường của nơi đó. Câu tạm trú (BCA_AGENCY_ASK*) giữ nguyên vì đã có
# bản Mông.
BCA_STAY_AGENCY_ASK = {
    "md": (
        "Dạ, {place} ở **tỉnh/thành phố** và **xã/phường** nào ạ?\n\n"
        "Công dân chọn **Tỉnh/Thành phố** rồi **Phường/Xã** ở thẻ bên dưới, xong bấm **Điền cơ quan thực hiện** "
        "để tôi chọn giúp trên trang."
    ),
    "tts": (
        "Dạ, công dân chọn tỉnh, thành phố rồi xã, phường {place} ở bên dưới, "
        "xong bấm Điền cơ quan thực hiện giúp tôi ạ."
    ),
}

BCA_STAY_AGENCY_ASK_PREFILLED = {
    "md": (
        "Dạ, {place} ở **{ward}, {province}** phải không ạ?\n\n"
        "Nếu đúng, công dân bấm **Điền cơ quan thực hiện** là tôi chọn giúp trên trang. "
        "Nếu ở nơi khác, công dân chọn lại ở thẻ bên dưới nhé."
    ),
    "tts": (
        "Dạ, {place} ở {ward}, {province} phải không ạ? Nếu đúng, công dân bấm "
        "Điền cơ quan thực hiện là tôi chọn giúp trên trang."
    ),
}

# Điền xong Thông báo lưu trú: trang không có mục đính kèm → rà danh sách người lưu trú, tích cam kết rồi nộp.
BCA_STAY_SUBMIT_HINT = {
    "md": (
        "\n\nCông dân xem lại bảng **Thông tin về người lưu trú** (đủ người, đúng thông tin), rồi bấm ô "
        "**\"{commit}\"** và bấm **Nộp hồ sơ** ạ."
    ),
    "tts": " Công dân xem lại danh sách người lưu trú, rồi bấm ô cam kết và bấm Nộp hồ sơ ạ.",
}

# Điền xong Cấp đổi thẻ căn cước: trang không có mục đính kèm; Bước 1 tích cam đoan rồi "Lưu và Tiếp tục" sang Bước 2
# đặt lịch thu nhận sinh trắc học (công dân tự chọn ngày, giờ).
BCA_CCCD_SUBMIT_HINT = {
    "md": (
        "\n\nCông dân xem lại thông tin (cha/mẹ kê khai thay thì bấm **Kiểm tra thông tin trong CSDL Quốc Gia về Dân "
        "cư** trước), bấm ô **\"Tôi xin cam đoan những thông tin kê khai trên là đúng sự thật\"**, rồi bấm **Lưu và "
        "Tiếp tục** để chọn lịch thu nhận sinh trắc học ạ."
    ),
    "tts": " Công dân xem lại thông tin, bấm ô cam đoan, rồi bấm Lưu và tiếp tục để chọn lịch thu nhận sinh trắc học ạ.",
}

# Bản Trợ lý trên máy chưa có engine cho trang của thủ tục (registry `requiresCapability`) — dẫn vào là kẹt ở trang.
BCA_UPDATE_REQUIRED = {
    "md": (
        "⚠️ Trợ lý bản này chưa hỗ trợ **{procedure}**.\n\n"
        "Cán bộ cập nhật Trợ lý rồi mở lại ạ. Trong lúc chờ, công dân có thể chọn thủ tục khác."
    ),
    "tts": "Dạ, trợ lý bản này chưa làm được thủ tục này. Nhờ cán bộ cập nhật trợ lý ạ.",
}

BCA_AGENCY_READY = {
    "md": "Đã chọn **{ward}, {province}**. Bấm **Điền cơ quan thực hiện** để tôi chọn trên trang ạ.",
    "tts": "Dạ, công dân bấm Điền cơ quan thực hiện để tôi chọn trên trang ạ.",
}

BCA_AGENCY_REMIND = {
    "md": "Dạ, công dân chọn **Tỉnh/Thành phố** và **Phường/Xã** ở thẻ **Nơi làm thủ tục** phía trên, "
          "rồi bấm **Điền cơ quan thực hiện** giúp tôi ạ.",
    "tts": "Dạ, công dân chọn tỉnh và phường xã ở thẻ phía trên, rồi bấm Điền cơ quan thực hiện giúp tôi ạ.",
}

BCA_AGENCY_NEED_WARD = {
    "md": "Dạ, công dân chọn tiếp **xã/phường** thuộc **{province}** ạ.",
    "tts": "Dạ, công dân chọn tiếp xã, phường thuộc {province} ạ.",
}

BCA_AGENCY_FILLING = {
    "md": "Tôi đang chọn **{ward}, {province}** ở mục Cơ quan thực hiện ạ.",
    "tts": "Dạ, tôi đang chọn {ward}, {province} ạ.",
}

BCA_AGENCY_FILLED = {
    "md": "✓ Đã chọn Cơ quan thực hiện: **{ward}, {province}**.",
    "tts": "Dạ, tôi đã chọn xong cơ quan thực hiện ạ.",
}

# Cổng DVC Bộ Công an: thủ tục mà chọn xong Cơ quan thực hiện còn phải chọn ô "Trường hợp" thì cổng mới hiện form
# (registry `bcaCase`, vd xóa đăng ký tạm trú 1.010028). {cases} = danh sách đánh số.
BCA_CASE_ASK = {
    "md": "Công dân chọn **Trường hợp** đúng hồ sơ của mình ở nút bên dưới (cổng bắt buộc chọn thì mới hiện "
          "tờ khai):\n\n{cases}",
    "tts": "Dạ, công dân chọn trường hợp đúng hồ sơ của mình ở các nút bên dưới giúp tôi ạ.",
}

BCA_CASE_REMIND = {
    "md": "Dạ, công dân chọn **Trường hợp** ở các nút bên dưới giúp tôi ạ.",
    "tts": "Dạ, công dân chọn trường hợp ở các nút bên dưới giúp tôi ạ.",
}

BCA_CASE_FILLING = {
    "md": "Tôi đang chọn Trường hợp **{case}** trên trang ạ.",
    "tts": "Dạ, tôi đang chọn trường hợp trên trang ạ.",
}

BCA_CASE_FILLED = {
    "md": "✓ Đã chọn Trường hợp: **{case}**.",
    "tts": "Dạ, tôi đã chọn xong trường hợp ạ.",
}

# Extension chưa có lệnh chọn Trường hợp, hoặc chọn hộ không được → công dân chọn tay; lúc điền tờ khai trợ lý chọn lại.
BCA_CASE_MANUAL = {
    "md": "⚠️ Công dân chọn giúp tôi ô **Trường hợp** trên trang: **{case}** ạ.",
    "tts": "Dạ, công dân chọn giúp tôi ô trường hợp trên trang ạ.",
}

BCA_AGENCY_FILL_FAILED = {
    "md": (
        "⚠️ Tôi chưa chọn được **{missing}** trên trang cho **{place}** ạ.\n\n"
        "Công dân chọn lại ở thẻ bên dưới, hoặc tự chọn ở mục **Cơ quan thực hiện** trên trang."
    ),
    "tts": "Dạ, tôi chưa chọn được trên trang. Công dân chọn lại bên dưới, hoặc tự chọn trên trang giúp tôi ạ.",
}

BCA_QR_LOGIN_GUIDE = {
    "md": "Công dân mở app **VNeID** → **Quét QR** → quét mã trên màn hình để đăng nhập ạ.",
    "tts": "Dạ, công dân mở ứng dụng vi en ai đi, chọn Quét quy rờ, rồi quét mã trên màn hình ạ.",
}

# ── Cổng DVC Bộ Công an, luồng có vòng bổ sung ô (extension cờ supportsBcaFlow, flow.py nhánh _bca_*) ──
# Sau khi điền: ô tô xanh / cam / đỏ, còn ô bắt buộc trống thì mời "Bổ sung các thông tin còn thiếu"; đủ thì nút đi
# tiếp (Đính kèm giấy tờ, hoặc ô cam kết + Nộp hồ sơ). {next_md}: "bấm **A** rồi **B**" dựng từ chính các nút đó.
BCA_NEXT_NONE = {"md": "bấm nút nộp hồ sơ cuối trang", "tts": "bấm nút nộp hồ sơ cuối trang"}
BCA_NEXT_COMMIT = {
    "md": "bấm nút **☑️ {label}** để tôi tích ô cam đoan; tích xong tôi hiện nút **Nộp hồ sơ**",
    "tts": "bấm nút tích ô cam đoan để tôi tích, tích xong tôi hiện nút Nộp hồ sơ",
}
BCA_FILL_READY = {
    "md": "✓ Tờ khai đã đủ các ô bắt buộc{optional_md}.\n\nCông dân rà lại thông tin trên trang rồi {next_md} ạ.",
    "tts": " Tờ khai đã đủ các ô bắt buộc{optional_tts}. Công dân rà lại thông tin rồi {next_tts} ạ.",
}
BCA_OPTIONAL_ONLY = {
    "md": ("✓ Tờ khai đã đủ các ô bắt buộc, còn **{optional} ô không bắt buộc** để trống (viền cam).\n\nCông dân muốn "
           "bổ sung thì bấm **Bổ sung các thông tin còn thiếu**; không thì {next_md} ạ."),
    "tts": (" Tờ khai đã đủ các ô bắt buộc, còn {optional} ô không bắt buộc để trống. Công dân muốn bổ sung thì bấm Bổ "
            "sung các thông tin còn thiếu, không thì {next_tts} ạ."),
}
BCA_OPTIONAL_PHASE = {
    "md": ("✓ Đã đủ các ô bắt buộc. Tôi hỏi tiếp **{optional} ô không bắt buộc**; công dân muốn đi tiếp luôn thì bấm "
           "nút bên dưới ạ."),
    "tts": ("Dạ đã đủ các ô bắt buộc. Tôi hỏi tiếp các ô không bắt buộc, công dân muốn đi tiếp luôn thì bấm nút bên "
            "dưới ạ. "),
}
BCA_SUBMIT_CHIP = "📨 Nộp hồ sơ"
# eForm Nth cổng dichvucong.bocongan.gov.vn (hộ chiếu, mẫu con dấu, thị thực, thẻ tạm trú — cờ supportsBcaNthReview): nút đi
# tiếp là "Đồng ý và tiếp tục" của cổng; chưa có nút trợ lý bấm hộ (trang đính kèm ở bước sau) thì công dân tự bấm.
BCA_NTH_NEXT_NONE = {"md": "bấm **Đồng ý và tiếp tục** cuối trang",
                     "tts": "bấm Đồng ý và tiếp tục cuối trang"}
BCA_NTH_REFILL_CHIP = "🔁 Điền lại tờ khai"
# Điền xong (trang không có mục đính kèm) mà trang không trả số ô tô màu: vẫn dẫn bằng nút tích cam đoan rồi Nộp hồ sơ.
BCA_COMMIT_SUBMIT_HINT = {
    "md": ("\n\nCông dân rà lại thông tin, rồi bấm nút **☑️ tích ô cam đoan** bên dưới để tôi tích; tích xong tôi hiện "
           "nút **Nộp hồ sơ** ạ."),
    "tts": " Công dân rà lại thông tin, rồi bấm nút tích ô cam đoan bên dưới, tích xong tôi hiện nút Nộp hồ sơ ạ.",
}
BCA_COMMIT_SUBMIT_HINT_RELOAD = {
    "md": (BCA_COMMIT_SUBMIT_HINT["md"] + "\n\n⚠️ Trợ lý chưa tô được ô trống trên trang: cán bộ vào "
           "**chrome://extensions** bấm **Tải lại** Trợ lý nhân dân rồi **F5** trang này để có tô ô và nút **Bổ sung các "
           "thông tin còn thiếu**."),
    "tts": BCA_COMMIT_SUBMIT_HINT["tts"],
}
BCA_SUBMIT_RELOAD = {
    "md": ("⚠️ Trợ lý chưa bấm được nút nộp: phần điều khiển trang chưa nạp. Cán bộ vào **chrome://extensions** bấm "
           "**Tải lại** Trợ lý nhân dân rồi **F5** trang; hoặc công dân tự bấm **Lưu và nộp hồ sơ** cuối trang ạ."),
    "tts": "Dạ trợ lý chưa bấm được nút nộp. Công dân tự bấm Lưu và nộp hồ sơ cuối trang giúp tôi ạ.",
}
BCA_SUBMITTING = {
    "md": "Dạ tôi soát lại tờ khai rồi bấm nút nộp trên trang ạ.",
    "tts": "Dạ tôi soát lại tờ khai rồi bấm nút nộp trên trang ạ.",
}
BCA_SUBMIT_REQUIRED = {
    "md": ("⚠️ Tôi **chưa nộp**: tờ khai còn **{required} ô bắt buộc** (viền đỏ) chưa có thông tin.\n\nCông dân điền "
           "thẳng trên trang, hoặc bấm **Bổ sung các thông tin còn thiếu** để tôi hỏi từng ô ạ."),
    "tts": ("Dạ tôi chưa nộp, tờ khai còn {required} ô bắt buộc chưa có thông tin. Công dân bấm Bổ sung các thông tin "
            "còn thiếu để tôi hỏi từng ô ạ."),
}
BCA_SUBMIT_COMMIT = {
    "md": ("⚠️ Tôi **chưa nộp**: công dân chưa tích ô **\"{commit}\"** cuối trang.\n\nCông dân tích ô đó trên trang "
           "(hoặc bấm nút cam kết bên dưới để tôi tích), rồi bấm **Nộp hồ sơ** lại ạ."),
    "tts": "Dạ tôi chưa nộp, công dân chưa tích ô cam kết cuối trang. Công dân tích ô đó rồi bấm Nộp hồ sơ lại ạ.",
}
BCA_SUBMIT_NO_BUTTON = {
    "md": "⚠️ Tôi chưa thấy nút nộp hồ sơ trên trang. Công dân kéo xuống cuối trang và bấm nút nộp giúp tôi ạ.",
    "tts": "Dạ tôi chưa thấy nút nộp hồ sơ trên trang. Công dân bấm nút nộp ở cuối trang giúp tôi ạ.",
}
BCA_SUBMIT_CONFIRM_ON_PAGE = {
    "md": "Cổng đang hỏi xác nhận nộp hồ sơ. Công dân đọc lại rồi tự bấm **Đồng ý** trên trang để nộp ạ.",
    "tts": "Dạ cổng đang hỏi xác nhận nộp hồ sơ. Công dân đọc lại rồi tự bấm Đồng ý trên trang để nộp ạ.",
}
BCA_SUBMIT_FAILED = {
    "md": ("⚠️ Hồ sơ **chưa nộp được**{message}.\n\nCông dân sửa theo lời cổng báo (ô viền đỏ trên trang) rồi bấm "
           "**Nộp hồ sơ** lại ạ."),
    "tts": "Dạ hồ sơ chưa nộp được. Công dân sửa theo lời cổng báo trên trang rồi bấm Nộp hồ sơ lại ạ.",
}
# Cổng chặn nộp và báo lỗi dưới các ô bắt buộc còn trống (trợ lý tô đỏ các ô đó).
BCA_SUBMIT_FAILED_REQUIRED = {
    "md": ("⚠️ Hồ sơ **chưa nộp được**{message}.\n\nTờ khai còn **{required} ô bắt buộc** (tô đỏ trên trang) chưa có "
           "thông tin. Công dân xem lại các ô tô đỏ và điền thẳng trên trang, hoặc bấm **Bổ sung các thông tin còn "
           "thiếu** để tôi hỏi từng ô, rồi bấm **Nộp hồ sơ** lại ạ."),
    "tts": ("Dạ hồ sơ chưa nộp được, tờ khai còn {required} ô bắt buộc tô đỏ chưa có thông tin. Công dân xem lại các ô "
            "tô đỏ, hoặc bấm Bổ sung các thông tin còn thiếu để tôi hỏi từng ô ạ."),
}
# Trang căn cước: nút cuối Bước 1 là "Lưu và Tiếp tục" sang Bước 2 đặt lịch thu nhận sinh trắc học (chưa phải nộp).
BCA_SUBMIT_NEXT_PAGE = {
    "md": ("✓ Tôi đã bấm **{button}**.\n\nCông dân chọn **ngày, giờ thu nhận sinh trắc học** trên trang, xong bấm "
           "**Nộp hồ sơ** để tôi nộp ạ."),
    "tts": "Dạ tôi đã bấm {button}. Công dân chọn ngày giờ thu nhận sinh trắc học trên trang, xong bấm Nộp hồ sơ ạ.",
}
BCA_COMMIT_TICKED_SELF = {
    "md": "✓ Công dân đã tích ô **\"{commit}\"**. Công dân rà lại lần cuối rồi bấm **Nộp hồ sơ** ạ.",
    "tts": "Dạ công dân đã tích ô cam đoan. Công dân rà lại lần cuối rồi bấm Nộp hồ sơ ạ.",
}
BCA_COMMIT_UNTICKED = {
    "md": "Công dân vừa bỏ tích ô **\"{commit}\"**. Tích lại ô này thì mới nộp hồ sơ được ạ.",
    "tts": "Dạ công dân vừa bỏ tích ô cam đoan. Tích lại ô này thì mới nộp hồ sơ được ạ.",
}
BCA_COMMIT_TICKED = {
    "md": "✓ Đã tích ô **\"{commit}\"**. Công dân rà lại lần cuối rồi bấm **Nộp hồ sơ** ạ.",
    "tts": "Dạ, tôi tích xong rồi. Công dân rà lại lần cuối rồi bấm Nộp hồ sơ ạ.",
}

GUIDE_LOGIN_NO_URL = {
    "md": (
        "Dạ, tôi chưa có đường dẫn **{procedure}**. "
        "Công dân mở trang thủ tục trên Cổng dịch vụ công, tôi hỗ trợ tiếp ạ."
    ),
    "tts": "Dạ, công dân mở trang thủ tục trên Cổng dịch vụ công giúp tôi ạ.",
}

# Intro chỉ nêu bước trên cổng đã tới; không lặp lại trạng thái đăng nhập.
ASK_DOC_METHOD = {
    "md": (
        "{intro_md} Để làm **{procedure}**, công dân cần:\n\n"
        "{doc_list}\n\n"
        "**Công dân gửi giấy tờ bằng cách nào ạ?**"
    ),
    # Chữ liệt kê đủ giấy tờ; lời đọc chỉ trỏ xuống danh sách — đọc từng tên giấy mất gần 20 giây.
    "tts": "{intro_tts} Giấy tờ cần chuẩn bị có ở bên dưới. Công dân muốn chụp bằng điện thoại, hay quét tại quầy ạ?",
}

# Chưa nhận ra công dân chọn cách nào: hỏi lại NGẮN (danh sách giấy tờ đã ở lượt trước), thẻ 2 cách hiện lại bên dưới.
ASK_DOC_METHOD_AGAIN = {
    "md": "Dạ, công dân chọn giúp tôi: **📱 Chụp bằng điện thoại** hoặc **🖨️ Scan tại quầy** ạ.",
    "tts": "Dạ, công dân chọn chụp bằng điện thoại, hay quét tại quầy ạ?",
}

# Công dân chưa nghe rõ ("sao cơ", "gì cơ"…): đọc lại lời lượt trước; khung chat chỉ thêm dòng ngắn này.
REPEAT_LAST = {
    "md": "Dạ, tôi nhắc lại ạ.",
    "tts": "Dạ, tôi nhắc lại ạ. ",
}

INTRO_LOGIN_OK = {"md": "", "tts": ""}
INTRO_FORM_REACHED = {"md": "Đã vào trang kê khai ✓", "tts": "Đã vào trang kê khai."}
INTRO_OWNER_REACHED = {
    "md": "Đã vào bước Thông tin chủ hồ sơ ✓",
    "tts": "Đã vào bước thông tin chủ hồ sơ.",
}
# Quét sớm: công dân đang đứng ở trang có FORM, đưa giấy tờ ra mà không biết để làm gì thì
# tưởng đã sang bước đính kèm. Nói thẳng việc sắp làm.
INTRO_OWNER_SCAN_REACHED = {
    "md": "✓ Đã vào **Thông tin chủ hồ sơ**. Tôi điền phần này trước ạ.",
    "tts": "Đã vào bước chủ hồ sơ. Tôi điền phần này trước ạ.",
}
# Nhánh ỦY QUYỀN: trang đổi nhãn khối thành "Thông tin người nộp hồ sơ" và mọc thêm khối
# "Thông tin ủy quyền cá nhân" → nói thẳng là sẽ điền HAI khối, và vì sao.
INTRO_AUTHORIZATION_SCAN_REACHED = {
    "md": (
        "✓ Đã vào **Người nộp hồ sơ và ủy quyền**. Vì là **ủy quyền**, tôi điền 2 phần: "
        "**Người nộp hồ sơ** và **Thông tin ủy quyền cá nhân** ạ."
    ),
    "tts": "Đã vào bước ủy quyền. Tôi sẽ điền hai phần: người nộp hồ sơ và thông tin ủy quyền ạ.",
}

INTRO_ATTACH_REACHED = {
    "md": "Đã vào bước Thành phần hồ sơ ✓",
    "tts": "Đã vào bước thành phần hồ sơ.",
}

# Wizard hồ sơ cổng React (kết hôn): modal "Thông tin chung" → bước Thông tin chủ hồ sơ
# → bước Kê khai. Modal đã điền sẵn đúng cơ quan → bot bấm Xác nhận hộ LẶNG LẼ (không báo câu —
# đã bỏ CONFIRM_INFO_MODAL khỏi luồng theo yêu cầu; hành động confirm_info_modal vẫn chạy ở flow).

OWNER_INFO_GUIDE = {
    "md": "Công dân điền **Thông tin chủ hồ sơ** (SĐT, email, địa chỉ) → bấm nút tiếp tục trên trang ạ.",
    "tts": "Công dân điền số điện thoại, thư điện tử, địa chỉ, rồi bấm nút tiếp tục trên trang ạ.",
}

OWNER_INFO_ATTACH_GUIDE = {
    "md": "Công dân điền **Thông tin chủ hồ sơ** (SĐT, email, địa chỉ) → bấm nút tiếp tục trên trang ạ.",
    "tts": "Công dân điền số điện thoại, thư điện tử, địa chỉ, rồi bấm nút tiếp tục trên trang ạ.",
}

DOCS_COMPLETE_OWNER = {
    "md": "✓ Đã nhận **{files_count} tệp**. Tôi đang tìm thông tin chủ hồ sơ…",
    "tts": "Dạ, tôi đã nhận giấy tờ. Công dân chờ tôi chút ạ.",
}
OWNER_PROCESSING = {
    "md": "Tôi đang đối chiếu chủ hồ sơ, sắp xong ạ…",
    "tts": "Dạ, tôi đang đối chiếu, sắp xong rồi ạ.",
}
OWNER_FIELDS_READY = {
    "md": "✓ Đã xác định chủ hồ sơ, tìm thấy **{count} thông tin**. Tôi điền ngay ạ.",
    "tts": "Dạ, tôi điền thông tin chủ hồ sơ ngay ạ.",
}
OWNER_FIELDS_UNMATCHED = {
    "md": "Giấy tờ **chưa có thông tin chủ hồ sơ** ạ. Công dân điền các ô còn thiếu giúp tôi.",
    "tts": "Dạ, giấy tờ chưa có thông tin chủ hồ sơ. Công dân điền giúp tôi ạ.",
}
OWNER_FIELDS_EMPTY = {
    "md": (
        "Tôi chưa chắc ai là chủ hồ sơ nên **không tự điền** ạ. "
        "Công dân điền ô còn thiếu → bấm **Bước tiếp theo**."
    ),
    "tts": "Dạ, tôi chưa chắc chủ hồ sơ nên chưa điền. Công dân điền, rồi bấm Bước tiếp theo ạ.",
}
OWNER_PIPELINE_ERROR = {
    "md": "⚠️ Tôi chưa đọc được chủ hồ sơ ({error}). Công dân điền ô còn thiếu → bấm **Bước tiếp theo** ạ.",
    "tts": "Dạ, tôi chưa đọc được. Công dân điền, rồi bấm Bước tiếp theo ạ.",
}
OWNER_FILL_DONE = {
    "md": "✓ Đã điền **{completed}**.{missing_note}\n\nCông dân kiểm tra → bấm **Bước tiếp theo** ạ.",
    "tts": "Dạ, tôi đã điền {completed}.{missing_tts} Công dân kiểm tra, rồi bấm Bước tiếp theo ạ.",
}
OWNER_FILL_NOT_APPLIED = {
    "md": (
        "⚠️ Trang chưa nhận lệnh điền ({error}). "
        "Công dân giữ nguyên trang → bấm **Điền lại thông tin chủ hồ sơ** ạ."
    ),
    "tts": "Dạ, trang chưa nhận. Công dân bấm Điền lại thông tin chủ hồ sơ ạ.",
}
MAIN_FORM_PROCESSING = {
    "md": "Giờ tôi **điền tờ khai** giúp công dân ạ.",
    "tts": "Giờ tôi điền tờ khai ạ.",
}
WAIT_ATTACHMENT_PAGE = {
    "md": "\n\nKiểm tra xong → chuyển sang **Thành phần hồ sơ**, tôi tự đính kèm ạ.",
    "tts": " Kiểm tra xong công dân sang bước thành phần hồ sơ rồi tôi sẽ tự đính kèm ạ.",
}
# Cổng 2 tab cùng trang (Bắc Ninh): công dân KHÔNG phải chuyển bước — bot tự mở tab
# "Tải thành phần hồ sơ" và đính kèm ngay sau khi điền xong đơn.
WAIT_ATTACHMENT_SAME_PAGE = {
    "md": "\n\nGiờ tôi sang **Tải thành phần hồ sơ** và tự đính kèm, công dân chờ chút ạ…",
    "tts": " Giờ tôi tự đính kèm giấy tờ, công dân chờ chút ạ.",
}
# Chốt kết quả CẢ HAI bước (điền đơn + đính kèm) sau khi luồng cùng-trang chạy liền mạch.
# eForm Nth cổng DVC Bộ Công an có bảng Thành phần hồ sơ NGAY DƯỚI form kê khai (thị thực 1.001194): điền xong tự đính
# luôn vào bảng trên chính trang này, không chờ sang trang khác.
WAIT_ATTACHMENT_SAME_PAGE_BCA = {
    "md": "\n\nGiờ tôi đính kèm giấy tờ vào mục **Thành phần hồ sơ** ngay bên dưới trên trang này, công dân chờ chút ạ…",
    "tts": " Giờ tôi đính kèm giấy tờ vào mục thành phần hồ sơ ngay bên dưới, công dân chờ chút ạ.",
}
# Đính xong trên trang đó: còn chọn Nơi nhận (ngay trên bảng) rồi bấm "Đồng ý và tiếp tục" của cổng.
ATTACH_DONE_SAME_PAGE_BCA = {
    "md": (
        "✓ Đã đính **{attached} tệp** vào mục **Thành phần hồ sơ**.\n\n"
        "👉 Công dân rà lại cả trang, chọn **Nơi nhận** (Nhận trực tiếp hoặc Nhận qua bưu chính — chọn bưu chính thì "
        "nhập địa chỉ nhận). Ô tải ảnh ở **đầu trang** (Ảnh chân dung 4x6, ảnh trang nhân thân hộ chiếu) chưa có thì tải "
        "trước — cổng bắt buộc. Xong bấm **Đồng ý và tiếp tục** ạ."
    ),
    "tts": ("Dạ, tôi đính kèm xong. Công dân xem lại, chọn nơi nhận, tải ảnh ở đầu trang nếu chưa có, rồi bấm Đồng ý và "
            "tiếp tục ạ."),
}

# Trang "xác nhận thông tin nộp" eForm Nth Bộ Công an (sau "Đồng ý và tiếp tục"): công dân tự nhập Mã xác nhận + tích ô
# chịu trách nhiệm, trợ lý hiện nút Nộp hồ sơ (user 18/11).
BCA_NTH_CONFIRM_GUIDE = {
    "md": (
        "Đã sang trang **xác nhận thông tin** ạ.\n\n"
        "👉 Công dân rà lại thông tin, nhập **Mã xác nhận** (đúng chữ trong ảnh) rồi tích ô **Tôi xin chịu trách nhiệm "
        "trước pháp luật về lời khai trên**. Xong bấm nút **Nộp hồ sơ** bên dưới, tôi nộp giúp ạ."
    ),
    "tts": "Công dân nhập mã xác nhận, tích ô tôi xin chịu trách nhiệm, rồi bấm nút Nộp hồ sơ bên dưới ạ.",
}
BCA_NTH_CONFIRM_MANUAL = {
    "md": (
        "Đã sang trang **xác nhận thông tin** ạ.\n\n"
        "👉 Công dân rà lại thông tin, nhập **Mã xác nhận** (đúng chữ trong ảnh), tích ô **Tôi xin chịu trách nhiệm "
        "trước pháp luật về lời khai trên** rồi bấm **Nộp hồ sơ** cuối trang ạ."
    ),
    "tts": "Công dân nhập mã xác nhận, tích ô tôi xin chịu trách nhiệm, rồi bấm Nộp hồ sơ cuối trang ạ.",
}
BCA_NTH_SUBMITTING = {
    "md": "Dạ tôi bấm **Nộp hồ sơ** trên trang ạ…",
    "tts": "Dạ tôi bấm nộp hồ sơ trên trang ạ.",
}
BCA_NTH_MISSING_CAPTCHA = {
    "md": "Công dân chưa nhập **Mã xác nhận** — nhập đúng chữ trong ảnh rồi bấm **Nộp hồ sơ** lại ạ.",
    "tts": "Công dân chưa nhập mã xác nhận. Nhập đúng chữ trong ảnh rồi bấm nộp hồ sơ lại ạ.",
}
BCA_NTH_MISSING_COMMIT = {
    "md": ("Công dân chưa tích ô **Tôi xin chịu trách nhiệm trước pháp luật về lời khai trên** — tích xong bấm "
           "**Nộp hồ sơ** lại ạ."),
    "tts": "Công dân chưa tích ô tôi xin chịu trách nhiệm. Tích xong bấm nộp hồ sơ lại ạ.",
}
BCA_NTH_CONFIRM_ASK = {
    "md": "Cổng hỏi xác nhận nộp hồ sơ — công dân bấm **Đồng ý** trên trang ạ.",
    "tts": "Cổng hỏi xác nhận nộp hồ sơ, công dân bấm Đồng ý trên trang ạ.",
}
BCA_NTH_SUBMIT_BLOCKED = {
    "md": ("⚠️ Cổng chưa nhận hồ sơ: *{message}*\n\nCông dân sửa theo lời cổng (vd nhập lại **Mã xác nhận**) rồi bấm "
           "**Nộp hồ sơ** lại ạ."),
    "tts": "Cổng chưa nhận hồ sơ. Công dân sửa theo lời cổng, rồi bấm nộp hồ sơ lại ạ.",
}
BCA_NTH_NO_BUTTON = {
    "md": "Tôi chưa thấy nút **Nộp hồ sơ** trên trang — công dân kéo xuống cuối trang rồi bấm lại giúp tôi ạ.",
    "tts": "Tôi chưa thấy nút nộp hồ sơ trên trang. Công dân kéo xuống cuối trang rồi bấm lại ạ.",
}
BCA_NTH_NO_ENGINE = {
    "md": "Trang chưa nhận lệnh nộp của tôi — công dân bấm **Nộp hồ sơ** cuối trang giúp tôi ạ.",
    "tts": "Trang chưa nhận lệnh của tôi. Công dân bấm nộp hồ sơ cuối trang giúp tôi ạ.",
}

SAME_PAGE_TWO_STEP_SUMMARY = {
    "md": "\n\n📋 **Đơn đăng ký**: {filled} ô ✓ · **Thành phần hồ sơ**: {attached} tệp ✓",
    # [TTS-TẠM 17/09/2026] đọc VNeID→"vi en ai đi", QR→"quy rờ", bỏ CON SỐ tài liệu (để thu âm/cache tiếng Mông). Gỡ mốc này + bỏ comment khối dưới là về bản cũ.
    # "tts": (
    # " Tóm tắt lại: phần nhập đơn đăng ký em đã điền {filled} ô, phần thành phần hồ sơ "
    # "em đã đính kèm {attached} tệp ạ."
    # ),
    "tts": " Tôi đã điền đơn và đính kèm xong ạ.",
}
REFILL_PROCESSING = {
    "md": "🔁 Tôi đang **điền lại tờ khai**. Công dân giữ nguyên trang, chờ chút ạ…",
    "tts": "Dạ, tôi đang điền lại. Công dân giữ nguyên trang ạ.",
}
REFILL_ALREADY_RUNNING = {
    "md": "Tôi đang điền lại rồi, công dân chờ chút ạ.",
    "tts": "Dạ, tôi đang điền lại, công dân chờ chút ạ.",
}
REFILL_WRONG_PAGE = {
    "md": "Mình chưa ở trang **Kê khai** ạ. Công dân quay lại trang Kê khai → bấm **Điền lại thông tin**.",
    "tts": "Dạ, công dân quay lại trang kê khai, rồi bấm Điền lại thông tin ạ.",
}
# Cổng đính kèm CÙNG TRANG kê khai (samePageAttach) mà điền xong không tự đính (askBeforeAttach).
REVIEW_ATTACHMENT_SAME_PAGE = {
    "md": "\n\nKiểm tra xong → bấm **Đính kèm giấy tờ**, tôi đính kèm ngay ở mục **Hồ sơ đính kèm** trên trang này ạ.",
    "tts": " Kiểm tra xong, công dân bấm Đính kèm giấy tờ, tôi đính kèm ngay trên trang này ạ.",
}
# eForm Nth cổng DVC Bộ Công an (hộ chiếu 1.001456, thị thực 1.001194, thẻ tạm trú 1.003460 — askBeforeAttach): bảng Thành
# phần hồ sơ ngay dưới form nhưng điền xong KHÔNG tự đính, hỏi trước; form chưa đúng thì công dân nói "điền lại tờ khai".
REVIEW_ATTACHMENT_SAME_PAGE_BCA = {
    "md": (
        "\n\nCông dân rà lại tờ khai trên trang. Đúng rồi thì bấm **Đính kèm giấy tờ**, tôi đính vào mục "
        "**Thành phần hồ sơ** ngay bên dưới; chưa đúng thì nói **«điền lại tờ khai»** ạ."
    ),
    "tts": (
        " Công dân rà lại tờ khai. Đúng rồi thì bấm Đính kèm giấy tờ, tôi đính vào mục thành phần hồ sơ ngay bên dưới. "
        "Chưa đúng thì nói điền lại tờ khai ạ."
    ),
}
# Đăng ký xe lần đầu 1.013066 + 1.012575 (registry bcaPagePhotos, user 24/11): phần đính kèm là ba ô tải ảnh ĐẦU trang
# kê khai,
# không có bảng Thành phần hồ sơ; đính xong bấm "Đồng ý và tiếp tục" là sang thẳng trang Xác nhận.
REVIEW_ATTACHMENT_PAGE_PHOTOS_BCA = {
    "md": (
        "\n\nCông dân rà lại tờ khai trên trang. Đúng rồi thì bấm **Đính kèm giấy tờ**, tôi gắn **ảnh phương tiện** và "
        "**ảnh hai mặt chứng từ nguồn gốc** vào các ô tải ảnh **đầu trang**; chưa đúng thì nói **«điền lại tờ khai»** ạ."
    ),
    "tts": (
        " Công dân rà lại tờ khai. Đúng rồi thì bấm Đính kèm giấy tờ, tôi gắn ảnh phương tiện và ảnh hai mặt chứng từ "
        "nguồn gốc vào các ô tải ảnh đầu trang. Chưa đúng thì nói điền lại tờ khai ạ."
    ),
}
ATTACH_DONE_PAGE_PHOTOS_BCA = {
    "md": (
        "✓ Đã gắn **{attached} ảnh** vào các ô tải ảnh **đầu trang** (Ảnh phương tiện, Ảnh chứng từ nguồn gốc mặt trước / "
        "mặt sau).\n\n👉 Công dân kiểm tra đúng ảnh; chưa bấm **Tra cứu** thì nhập Mã bảo mật rồi bấm **Tra cứu** để cổng "
        "lấy dữ liệu lệ phí trước bạ, hóa đơn, thông tin xe. Xong bấm **Đồng ý và tiếp tục** sang trang Xác nhận ạ."
    ),
    "tts": ("Dạ, tôi gắn ảnh xong. Công dân kiểm tra ảnh, nhập mã bảo mật rồi bấm Tra cứu nếu chưa làm, xong bấm Đồng ý "
            "và tiếp tục ạ."),
}

# Trang kê khai có mục Nhận kết quả để công dân tự chọn (registry resultMethodHint, vd đăng ký mẫu con dấu — cổng DVC
# Bộ Công an): nhắc chọn trước khi bấm "Đồng ý và tiếp tục" sang trang đính kèm.
_RESULT_METHOD_PICK_MD = ("\n\n👉 Kiểm tra xong, công dân chọn **Hình thức nhận kết quả** ở mục **Nhận kết quả** cuối "
                          "trang: **Trực tiếp** hoặc **Qua dịch vụ bưu chính công ích**. Chọn bưu chính thì nhập **Địa "
                          "chỉ nhận kết quả**.")
_RESULT_METHOD_PICK_TTS = (" Kiểm tra xong, công dân chọn hình thức nhận kết quả ở cuối trang, trực tiếp hoặc qua bưu "
                           "chính. Chọn bưu chính thì nhập địa chỉ nhận kết quả")
_RESULT_METHOD_MD = _RESULT_METHOD_PICK_MD + " Xong bấm **Đồng ý và tiếp tục** sang **Thành phần hồ sơ**"
_RESULT_METHOD_TTS = _RESULT_METHOD_PICK_TTS + ", xong bấm Đồng ý và tiếp tục sang thành phần hồ sơ"
WAIT_ATTACHMENT_RESULT_METHOD = {
    "md": _RESULT_METHOD_MD + ", tôi tự đính kèm ạ.",
    "tts": _RESULT_METHOD_TTS + ", tôi tự đính kèm ạ.",
}
REVIEW_RESULT_METHOD = {
    "md": _RESULT_METHOD_MD + " → bấm **Đính kèm giấy tờ** trong Trợ lý ạ.",
    "tts": _RESULT_METHOD_TTS + ", rồi bấm Đính kèm giấy tờ ạ.",
}

REVIEW_ATTACHMENT_ACTION = {
    "md": "\n\nKiểm tra xong → sang **Thành phần hồ sơ** → bấm **Đính kèm giấy tờ** trong Trợ lý ạ.",
    "tts": " Kiểm tra xong, công dân sang bước thành phần hồ sơ, rồi bấm Đính kèm giấy tờ ạ.",
}

# eForm Nth cổng DVC Bộ Công an, bảng Thành phần hồ sơ ở TRANG SAU: bấm "Đính kèm giấy tờ" thì trợ lý tự bấm "Đồng ý và
# tiếp tục" của cổng, sang tới trang Thành phần hồ sơ là tự đính (user 20/11/2026: "giống các thủ tục tư pháp").
# Ở bước Kê khai nút đi tiếp mang tên "Sang Thành phần hồ sơ", không phải "Đính kèm giấy tờ" (user 24/11/2026, 2.001428).
BCA_NTH_TO_ATTACH_CHIP = "📎 Sang Thành phần hồ sơ ▶"
_NEXT_TO_ATTACH_MD = ("bấm **Sang Thành phần hồ sơ**: tôi bấm **Đồng ý và tiếp tục** của cổng, sang tới nơi là tôi tự "
                      "đính kèm ạ.")
_NEXT_TO_ATTACH_TTS = ("bấm Sang Thành phần hồ sơ, tôi bấm Đồng ý và tiếp tục của cổng, sang tới nơi là tôi tự đính "
                       "kèm ạ.")
REVIEW_ATTACHMENT_NEXT_BCA = {
    "md": "\n\nKiểm tra xong → " + _NEXT_TO_ATTACH_MD,
    "tts": " Kiểm tra xong, công dân " + _NEXT_TO_ATTACH_TTS,
}
REVIEW_RESULT_METHOD_NEXT_BCA = {
    "md": _RESULT_METHOD_PICK_MD + " Xong " + _NEXT_TO_ATTACH_MD,
    "tts": _RESULT_METHOD_PICK_TTS + ", xong " + _NEXT_TO_ATTACH_TTS,
}
BCA_NTH_NEXT_TO_ATTACH = {
    "md": ("Tôi bấm **Đồng ý và tiếp tục** sang trang **Thành phần hồ sơ**, sang tới nơi là tôi tự đính kèm ạ. Cổng "
           "báo còn thiếu gì thì tôi nói lại ngay."),
    "tts": "Dạ, tôi bấm Đồng ý và tiếp tục sang thành phần hồ sơ, sang tới nơi là tôi tự đính kèm ạ.",
}

# Tờ khai điện tử mở bằng nút "Khai tờ khai" trong bảng Thành phần hồ sơ (registry declarationEforms,
# vd khai sinh kết hợp nhận cha, mẹ, con): trợ lý chỉ điền được khi công dân đã tự mở tờ khai.
EFORM_DOCS_READY = {
    "md": (
        "✓ Đã nhận **{files_count} tệp**.\n\n"
        "Thủ tục này điền tờ khai ngay ở bước **Thành phần hồ sơ**: công dân nhấn nút **Khai tờ khai** "
        "ở dòng {row} (*{label}*), đợi tờ khai mở ra rồi bấm **✍️ Điền tờ khai** để tôi điền ạ."
    ),
    "tts": (
        "Dạ, tôi đã nhận giấy tờ. Công dân nhấn nút Khai tờ khai ở dòng {row} trên cổng, "
        "tờ khai mở ra thì bấm Điền tờ khai để tôi điền ạ."
    ),
}
EFORM_OPEN_GUIDE = {
    "md": (
        "Thủ tục này điền tờ khai ở bước **Thành phần hồ sơ**: công dân sang bước đó, nhấn nút "
        "**Khai tờ khai** ở dòng {row} (*{label}*), đợi tờ khai mở ra rồi bấm **✍️ Điền tờ khai** ạ."
    ),
    "tts": (
        "Công dân sang bước thành phần hồ sơ, nhấn nút Khai tờ khai ở dòng {row}, "
        "tờ khai mở ra thì bấm Điền tờ khai ạ."
    ),
}
EFORM_NOT_OPEN = {
    "md": (
        "Tôi chưa thấy tờ khai nào đang mở. Công dân nhấn nút **Khai tờ khai** ở dòng {row} "
        "(*{label}*) trên cổng, đợi tờ khai hiện ra rồi bấm lại **✍️ Điền tờ khai** ạ."
    ),
    "tts": (
        "Tôi chưa thấy tờ khai đang mở. Công dân nhấn nút Khai tờ khai ở dòng {row}, "
        "tờ khai hiện ra rồi bấm lại Điền tờ khai ạ."
    ),
}
# Extension tự bấm "Khai tờ khai" (cờ supportsOpenEform): tờ khai mở ra thì điền luôn, công dân không phải bấm gì.
EFORM_OPENING = {
    "md": "Tôi đang mở **{label}** (dòng {row} của Thành phần hồ sơ) để điền, công dân chờ chút ạ…",
    "tts": "Dạ, tôi đang mở tờ khai để điền, công dân chờ chút ạ.",
}
EFORM_FILLING = {
    "md": "Tôi đang điền **{label}**. Công dân giữ nguyên tờ khai đang mở, chờ chút ạ…",
    "tts": "Dạ, tôi đang điền tờ khai. Công dân giữ nguyên tờ khai, chờ chút ạ.",
}
EFORM_NEXT = {
    "md": (
        "\n\nRà xong công dân lưu tờ khai này, rồi nhấn **Khai tờ khai** ở dòng {row} (*{label}*) "
        "và bấm **✍️ Điền tờ khai** ạ."
    ),
    "tts": " Rà xong công dân lưu tờ khai, rồi mở tờ khai ở dòng {row} và bấm Điền tờ khai ạ.",
}
EFORM_ALL_FILLED = {
    "md": (
        "\n\nĐã điền xong các tờ khai. Rà xong công dân lưu tờ khai, đóng lại rồi bấm "
        "**📎 Đính kèm giấy tờ** để tôi đính kèm ạ."
    ),
    "tts": " Đã điền xong các tờ khai. Công dân lưu tờ khai, đóng lại rồi bấm Đính kèm giấy tờ ạ.",
}

# ── Xin phép xử lý dữ liệu cá nhân (Luật 91/2025/QH15) — TRƯỚC khi nhận/đọc giấy tờ ──
# Intro nối mốc trang hiện tại như ASK_DOC_METHOD; không đọc lại trạng thái đăng nhập.
CONSENT_INTRO = {
    "md": (
        "{intro_md} Trước khi đọc giấy tờ, tôi cần **công dân cho phép xử lý dữ liệu cá nhân** ạ.\n\n"
        "- Đồng ý → tích đủ **2 ô** (nếu chưa tích sẵn) → bấm **Đồng ý và tự động điền**\n- Không đồng ý → bấm "
        "**Không đồng ý · Tự nhập** (tôi không đọc giấy tờ)"
    ),
    # Danh sách giấy tờ đã nằm trong thẻ xin phép → không đọc (dài, và lượt sau còn hiện lại). Bản extension
    # mới tích sẵn 2 ô nên lời đọc không bảo tích; chữ ở trên vẫn nhắc cho bản cũ.
    "tts": (
        "{intro_tts} Trước khi đọc giấy tờ, tôi cần công dân cho phép xử lý dữ liệu cá nhân. "
        "Tôi chỉ đọc các giấy tờ trên màn hình để điền tờ khai và đính kèm hồ sơ. "
        "Công dân đồng ý thì bấm Đồng ý và tự động điền ạ."
    ),
}

CONSENT_ATTACH_INTRO = {
    "md": (
        "{intro_md} Trước khi đính kèm giấy tờ, "
        "tôi cần **công dân cho phép xử lý dữ liệu cá nhân** ạ.\n\n"
        "Đồng ý → tích **2 ô** → bấm **Đồng ý và tự động đính kèm**."
    ),
    "tts": (
        "{intro_tts} Tôi cần công dân cho phép xử lý dữ liệu để đính kèm {doc_list_tts} ạ. "
        "Công dân tích hai ô, rồi bấm Đồng ý và tự động đính kèm."
    ),
}

# Nội dung hiển thị TRONG card consent_form — server-driven, FE chỉ render.
CONSENT_CARD_TEXT = {
    "intro_md": (
        "Chỉ khi công dân bấm **Đồng ý và tự động điền**, tôi mới đọc, trích xuất và xử lý "
        "thông tin cần thiết từ các giấy tờ dưới đây, rồi tự động điền vào biểu mẫu trên trang."
    ),
    "scope_md": (
        "Tôi chỉ đọc thông tin cần thiết từ giấy tờ **công dân chủ động cung cấp** cho thủ tục này. "
        "Công dân kiểm tra và sửa được toàn bộ dữ liệu trước khi nộp hồ sơ."
    ),
    "purpose_md": (
        "**Mục đích chia sẻ, xử lý dữ liệu:** đọc chữ trên ảnh (OCR), chuẩn hoá thông tin, "
        "đối chiếu đúng chủ hồ sơ, tự động điền thông tin chủ hồ sơ, biểu mẫu kê khai và "
        "chuẩn bị tệp đính kèm; dữ liệu chỉ được **chia sẻ lên "
        "Cổng Dịch vụ công** để nộp hồ sơ theo yêu cầu của công dân.\n\n"
        "**Xử lý tự động bằng trí tuệ nhân tạo (AI):**\n"
        "- Dữ liệu được xử lý trên hệ thống một cách tự động.\n"
        "- **Nguyên tắc hoạt động:** Trợ lý dùng công nghệ nhận dạng chữ (OCR) để đọc giấy tờ công dân cung cấp. "
        "Sau đó mô hình trí tuệ nhân tạo trích ra những thông tin biểu mẫu của thủ tục cần và tự điền sẵn vào "
        "biểu mẫu trên Cổng Dịch vụ công. Trợ lý chỉ điền sẵn, không quyết định kết quả hồ sơ. Cán bộ và người "
        "dân kiểm tra, sửa trước khi nộp; việc giải quyết hồ sơ do cơ quan có thẩm quyền thực hiện.\n"
        "- **Ảnh hưởng đối với quyền và lợi ích hợp pháp của chủ thể dữ liệu:** việc xử lý tự động không làm "
        "thay đổi quyền, lợi ích hợp pháp của công dân; kết quả đọc tự động có thể sai sót nên cần kiểm tra "
        "trước khi nộp.\n"
        "- **Quyền lựa chọn:** công dân có thể chọn dùng hoặc không dùng Trợ lý nhân dân; không dùng thì bấm "
        "**Không đồng ý · Tự nhập** và tự nhập trên Cổng Dịch vụ công như bình thường.\n"
        "- **Chỉnh sửa, ẩn danh, xoá dữ liệu:** công dân có quyền yêu cầu chỉnh sửa, ẩn danh hoặc xoá hồ sơ "
        "nhận dạng của mình đã lưu trên hệ thống, kể cả lịch sử xử lý, bằng cách đề nghị cán bộ tiếp nhận."
    ),
    "checks": [
        "Tôi đã đọc, hiểu phạm vi giấy tờ, thông tin được xử lý và mục đích nêu trên; "
        "đồng ý cho Trợ lý nhân dân đọc, xử lý và tự động điền dữ liệu vào biểu mẫu.",
        "Tôi xác nhận tự chịu trách nhiệm về tính chính xác, hợp pháp của các thông tin "
        "nêu trên và về việc thực hiện thủ tục hành chính của mình.",
    ],
    "accept_label": "Đồng ý và tự động điền",
    "decline_label": "Không đồng ý · Tự nhập",
}

CONSENT_ATTACH_CARD_TEXT = {
    "intro_md": (
        "Chỉ khi công dân bấm **Đồng ý và tự động đính kèm**, tôi mới nhận các tệp công dân chủ động "
        "cung cấp và gắn chúng vào hồ sơ trên Cổng Dịch vụ công."
    ),
    "scope_md": (
        "Thủ tục này chỉ dùng **một loại giấy tờ** và không phân loại nội dung. Công dân có thể gửi "
        "nhiều tệp; tất cả được xử lý trong cùng một hồ sơ."
    ),
    "purpose_md": (
        "**Mục đích xử lý dữ liệu:** lưu tạm các tệp trong phiên làm thủ tục và tự động đính kèm "
        "chúng lên Cổng Dịch vụ công theo yêu cầu của công dân; không trích xuất dữ liệu để điền biểu mẫu.\n\n"
        "**Xử lý tự động:**\n"
        "- Dữ liệu được xử lý trên hệ thống một cách tự động.\n"
        "- **Nguyên tắc hoạt động:** Trợ lý nhận các tệp công dân cung cấp và tự động đính kèm vào hồ sơ trên "
        "Cổng Dịch vụ công; không đọc nội dung để điền biểu mẫu. Trợ lý không quyết định kết quả hồ sơ. Cán bộ và "
        "người dân kiểm tra trước khi nộp; việc giải quyết hồ sơ do cơ quan có thẩm quyền thực hiện.\n"
        "- **Ảnh hưởng đối với quyền và lợi ích hợp pháp của chủ thể dữ liệu:** việc xử lý tự động không làm "
        "thay đổi quyền, lợi ích hợp pháp của công dân; cần kiểm tra tệp đã đính kèm trước khi nộp.\n"
        "- **Quyền lựa chọn:** công dân có thể chọn dùng hoặc không dùng Trợ lý nhân dân; không dùng thì bấm "
        "**Không đồng ý · Tự đính kèm** và tự đính kèm trên Cổng Dịch vụ công như bình thường.\n"
        "- **Chỉnh sửa, ẩn danh, xoá dữ liệu:** công dân có quyền yêu cầu chỉnh sửa, ẩn danh hoặc xoá hồ sơ "
        "nhận dạng của mình đã lưu trên hệ thống, kể cả lịch sử xử lý, bằng cách đề nghị cán bộ tiếp nhận."
    ),
    "checks": [
        "Tôi đã đọc, hiểu phạm vi giấy tờ và mục đích xử lý nêu trên; đồng ý cho Trợ lý nhân dân "
        "nhận, lưu tạm và tự động đính kèm các tệp tôi cung cấp vào hồ sơ.",
        "Tôi xác nhận tự chịu trách nhiệm về tính chính xác, hợp pháp của các giấy tờ đã cung cấp "
        "và về việc thực hiện thủ tục hành chính của mình.",
    ],
    "accept_label": "Đồng ý và tự động đính kèm",
    "decline_label": "Không đồng ý · Tự đính kèm",
}

# Toàn văn Điều 4 Luật 91/2025/QH15 — FE để trong khối mở rộng (details).
CONSENT_LEGAL_MD = """*Theo Luật số 91/2025/QH15 ngày 26/6/2025 — Luật Bảo vệ dữ liệu cá nhân*

**Điều 4. Quyền và nghĩa vụ của chủ thể dữ liệu cá nhân**

**1. Quyền của chủ thể dữ liệu cá nhân bao gồm:**

- a) Được biết về hoạt động xử lý dữ liệu cá nhân;
- b) Đồng ý hoặc không đồng ý, yêu cầu rút lại sự đồng ý cho phép xử lý dữ liệu cá nhân;
- c) Xem, chỉnh sửa hoặc yêu cầu chỉnh sửa dữ liệu cá nhân;
- d) Yêu cầu cung cấp, xóa, hạn chế xử lý dữ liệu cá nhân; gửi yêu cầu phản đối xử lý dữ liệu cá nhân;
- đ) Khiếu nại, tố cáo, khởi kiện, yêu cầu bồi thường thiệt hại theo quy định của pháp luật;
- e) Yêu cầu cơ quan có thẩm quyền hoặc cơ quan, tổ chức, cá nhân liên quan đến xử lý dữ liệu cá nhân thực hiện các biện pháp, giải pháp bảo vệ dữ liệu cá nhân của mình theo quy định của pháp luật.

**2. Nghĩa vụ của chủ thể dữ liệu cá nhân bao gồm:**

- a) Tự bảo vệ dữ liệu cá nhân của mình;
- b) Tôn trọng, bảo vệ dữ liệu cá nhân của người khác;
- c) Cung cấp đầy đủ, chính xác dữ liệu cá nhân của mình theo quy định của pháp luật, theo hợp đồng hoặc khi đồng ý cho phép xử lý dữ liệu cá nhân của mình;
- d) Chấp hành pháp luật về bảo vệ dữ liệu cá nhân và tham gia phòng, chống hoạt động xâm phạm dữ liệu cá nhân.

**3. Chủ thể dữ liệu cá nhân khi thực hiện quyền và nghĩa vụ của mình phải tuân thủ đầy đủ các nguyên tắc sau đây:**

- a) Thực hiện theo quy định của pháp luật; tuân thủ nghĩa vụ của chủ thể dữ liệu cá nhân theo hợp đồng. Việc thực hiện quyền và nghĩa vụ của chủ thể dữ liệu cá nhân phải nhằm mục đích bảo vệ quyền, lợi ích hợp pháp của chính chủ thể dữ liệu cá nhân đó;
- b) Không được gây khó khăn, cản trở việc thực hiện quyền, nghĩa vụ pháp lý của bên kiểm soát dữ liệu cá nhân, bên kiểm soát và xử lý dữ liệu cá nhân, bên xử lý dữ liệu cá nhân;
- c) Không được xâm phạm đến quyền, lợi ích hợp pháp của Nhà nước, cơ quan, tổ chức và cá nhân khác.

**4.** Cơ quan, tổ chức, cá nhân có trách nhiệm tạo điều kiện thuận lợi, không được gây khó khăn, cản trở việc thực hiện quyền và nghĩa vụ của chủ thể dữ liệu cá nhân theo quy định của pháp luật.

**5.** Khi nhận được yêu cầu của chủ thể dữ liệu cá nhân để thực hiện quyền của chủ thể dữ liệu cá nhân quy định tại khoản 1 Điều này, bên kiểm soát dữ liệu cá nhân, bên kiểm soát và xử lý dữ liệu cá nhân phải kịp thời thực hiện trong thời hạn theo quy định của pháp luật."""

CONSENT_ACCEPTED = {
    # Phiên bản nội dung chỉ lưu ở nhật ký đồng ý + PDF biên bản, không hiện cho công dân.
    "md": "✓ Đã ghi nhận đồng ý — mã **{log_id}**, {time}.",
    "tts": "Dạ, tôi đã ghi nhận.",
}

CONSENT_DECLINED = {
    "md": (
        "✓ Tôi sẽ **không đọc** giấy tờ nào. Công dân tự điền trên trang ạ.\n\n"
        "Cần tôi hỗ trợ → bấm **Xem lại và đồng ý**."
    ),
    "tts": "Dạ, tôi sẽ không đọc giấy tờ. Công dân tự điền trên trang ạ.",
}

CONSENT_RESHOW = {
    "md": "Dạ, công dân đọc lại và xác nhận giúp tôi ạ:",
    "tts": "Dạ, công dân đọc lại và xác nhận giúp tôi ạ.",
}

CONSENT_REMIND = {
    "md": (
        "Công dân xác nhận **thẻ xin phép** bên trên ạ:\n\n"
        "- Đồng ý → tích **2 ô** → **Đồng ý và tự động điền**\n- Không → **Không đồng ý · Tự nhập**"
    ),
    "tts": (
        "Dạ, công dân xác nhận thẻ xin phép bên trên ạ. "
        "Đồng ý thì tích hai ô, rồi bấm Đồng ý và tự động điền."
    ),
}

QR_WAITING = {
    "md": "✓ **Chụp bằng điện thoại**\n\nCông dân mở **camera điện thoại** → quét **mã QR** dưới đây ạ.",
    # [TTS-TẠM 17/09/2026] đọc VNeID→"vi en ai đi", QR→"quy rờ", bỏ CON SỐ tài liệu (để thu âm/cache tiếng Mông). Gỡ mốc này + bỏ comment khối dưới là về bản cũ.
    # "tts": "Mời công dân mở camera điện thoại rồi quét mã QR trên màn hình để tải ảnh giấy tờ lên ạ.",
    "tts": "Dạ, công dân mở camera điện thoại, quét mã quy rờ trên màn hình ạ.",
}

MOBILE_CONNECTED = {
    "md": (
        "📱 ✓ Điện thoại đã kết nối.\n\n"
        "Công dân chụp lần lượt theo danh sách (**CCCD chụp 2 mặt**), hoặc chọn ảnh có sẵn ạ."
    ),
    "tts": "Dạ, điện thoại đã kết nối. Công dân chụp từng giấy tờ, căn cước chụp hai mặt ạ.",
}

MOBILE_CONNECTED_ATTACH = {
    "md": (
        "📱 ✓ Điện thoại đã kết nối.\n\n"
        "Công dân chụp/chọn tất cả **giấy tờ cần chứng thực bản sao** → bấm **Gửi tất cả** ạ."
    ),
    "tts": "Dạ, điện thoại đã kết nối. Công dân chụp hết giấy cần chứng thực, rồi bấm Gửi tất cả ạ.",
}

# Chỉ nói SỐ ĐÃ NHẬN, không "x/y" — tổng gồm slot tuỳ chọn dễ làm công dân tưởng còn thiếu.
DOCS_COMPLETE_NEXT_STEP = {
    "md": "✓ Đã nhận **{files_count} tệp**.\n\nTôi đang đọc và điền tờ khai, khoảng **30 giây** ạ…",
    # [TTS-TẠM 17/09/2026] đọc VNeID→"vi en ai đi", QR→"quy rờ", bỏ CON SỐ tài liệu (để thu âm/cache tiếng Mông). Gỡ mốc này + bỏ comment khối dưới là về bản cũ.
    # "tts": (
    # "Em đã nhận {files_count} tệp giấy tờ. "
    # "Em đang tự đọc và chuẩn bị điền vào form bên trái, khoảng nửa phút, công dân chờ em chút nhé."
    # ),
    "tts": "Dạ, tôi đã nhận giấy tờ. Công dân chờ tôi khoảng nửa phút ạ.",
}

DOCS_COMPLETE_ATTACH = {
    "md": "✓ Đã nhận **{files_count} tệp**.\n\nTôi đang đính tất cả vào **một hồ sơ**, công dân chờ chút ạ…",
    # [TTS-TẠM 17/09/2026] đọc VNeID→"vi en ai đi", QR→"quy rờ", bỏ CON SỐ tài liệu (để thu âm/cache tiếng Mông). Gỡ mốc này + bỏ comment khối dưới là về bản cũ.
    # "tts": (
    # "Em đã nhận {files_count} tệp giấy tờ. Em đang chuẩn bị đính tất cả tệp vào cùng một hồ sơ, "
    # "công dân chờ em chút ạ."
    # ),
    "tts": "Dạ, tôi đã nhận giấy tờ. Công dân chờ tôi chút ạ.",
}

DOCS_TARGET_UNKNOWN = {
    "md": (
        "Tôi chưa biết trang đang ở bước nào ạ. Giấy tờ vẫn được giữ.\n\n"
        "Công dân mở đúng trang cần làm → bấm lại nút dưới."
    ),
    "tts": "Dạ, tôi chưa biết trang đang ở bước nào. Công dân mở đúng trang, rồi bấm lại nút bên dưới ạ.",
}

BUSINESS_PREPARING = {
    "md": "Tôi đang mở trang **Thành lập mới hộ kinh doanh**. Công dân chờ chút, **chưa cần bấm gì** ạ.",
    "tts": "Tôi đang mở trang kê khai. Công dân chờ chút, chưa cần bấm gì ạ.",
}

# Luồng THAY ĐỔI nội dung ĐK hộ kinh doanh — bootstrap pha 1 chỉ tới màn tra cứu hộ KD.
BUSINESS_PREPARING_CHANGE = {
    "md": "Tôi đang mở trang **Đăng ký thay đổi hộ kinh doanh**. Công dân chờ chút, **chưa cần bấm gì** ạ.",
    "tts": "Tôi đang mở trang kê khai. Công dân chờ chút, chưa cần bấm gì ạ.",
}

BUSINESS_DOCS_COMPLETE_CHANGE = {
    "md": (
        "✓ Đã nhận **{files_count} tệp**.\n\n"
        "Tôi đang lấy **mã số hộ kinh doanh** và nội dung thay đổi, công dân chờ chút ạ…"
    ),
    # [TTS-TẠM 17/09/2026] đọc VNeID→"vi en ai đi", QR→"quy rờ", bỏ CON SỐ tài liệu (để thu âm/cache tiếng Mông). Gỡ mốc này + bỏ comment khối dưới là về bản cũ.
    # "tts": (
    # "Em đã nhận {files_count} tệp giấy tờ. Em đang đọc hồ sơ để lấy mã số hộ kinh doanh "
    # "và so sánh nội dung thay đổi. Công dân chờ em chút ạ."
    # ),
    "tts": "Dạ, tôi đã nhận giấy tờ. Công dân chờ tôi chút ạ.",
}

BUSINESS_READY_CHANGE = {
    "md": (
        "✓ Đã đọc xong giấy tờ. Tôi đang tra cứu, điền phần **cần thay đổi** và đính kèm.\n\n"
        "Công dân **chưa bấm gì** trên trang giúp tôi ạ."
    ),
    "tts": "Dạ, tôi đang tự điền. Công dân chờ, chưa bấm gì trên trang ạ.",
}

BUSINESS_DOCS_COMPLETE = {
    "md": "✓ Đã nhận **{files_count} tệp**.\n\nTôi đang đọc và chuẩn bị điền, công dân chờ chút ạ…",
    # [TTS-TẠM 17/09/2026] đọc VNeID→"vi en ai đi", QR→"quy rờ", bỏ CON SỐ tài liệu (để thu âm/cache tiếng Mông). Gỡ mốc này + bỏ comment khối dưới là về bản cũ.
    # "tts": (
    # "Em đã nhận {files_count} tệp giấy tờ. Em đang chuẩn bị dữ liệu cho tám khối thông tin "
    # "và phân loại giấy tờ đính kèm. Công dân chờ em chút ạ."
    # ),
    "tts": "Dạ, tôi đã nhận giấy tờ. Công dân chờ tôi chút ạ.",
}

BUSINESS_READY = {
    "md": (
        "✓ Đã đọc xong giấy tờ. Tôi đang điền **8 khối dữ liệu** và đính kèm.\n\n"
        "Công dân **chưa bấm gì** trên trang giúp tôi ạ."
    ),
    "tts": "Dạ, tôi đang tự điền. Công dân chờ, chưa bấm gì trên trang ạ.",
}

BUSINESS_DONE = {
    "md": (
        "✓ Đã điền **{filled_pages}/{total_pages} khối** · đính **{attached} tệp**.\n\n"
        "Công dân rà lại → bấm **Chuẩn bị** trên trang (sang Trang xác nhận) → **Nộp hồ sơ vào Cơ quan ĐKKD** ạ."
    ),
    # [TTS-TẠM 17/09/2026] đọc VNeID→"vi en ai đi", QR→"quy rờ", bỏ CON SỐ tài liệu (để thu âm/cache tiếng Mông). Gỡ mốc này + bỏ comment khối dưới là về bản cũ.
    # "tts": (
    # "Em đã điền đủ {filled_pages} trên {total_pages} khối dữ liệu và đính kèm {attached} tệp. "
    # "Công dân rà soát các thông tin đã điền ở từng khối và các tệp đã đính kèm giúp em nhé ạ. "
    # "Sau khi kiểm tra xong, công dân tự bấm nộp hồ sơ trên trang giúp em."
    # ),
    "tts": "Dạ, tôi đã điền và đính kèm xong. Công dân xem lại, bấm Chuẩn bị, rồi bấm Nộp hồ sơ ạ.",
}

# Thành lập công ty trên Cổng đăng ký doanh nghiệp qua mạng (dangkyquamang, registry enterpriseFlow — 14/12/2026). Cùng luồng
# business_* với hộ kinh doanh nhưng cổng khác: không có "8 khối" / nút Chuẩn bị của HkdOnline.
ENTERPRISE_GUIDE_LOGIN = {
    "md": (
        "Công dân **đăng nhập** Cổng đăng ký doanh nghiệp qua mạng, rồi mở **đăng ký trực tuyến** để tạo hồ sơ mới. "
        "Tới màn **Chọn loại đăng ký**, tôi tự chọn **Thành lập mới** và loại hình công ty giúp công dân ạ."
    ),
    "tts": (
        "Công dân đăng nhập cổng đăng ký doanh nghiệp, rồi mở đăng ký trực tuyến để tạo hồ sơ mới. "
        "Tới màn chọn loại đăng ký, tôi tự chọn tiếp giúp công dân ạ."
    ),
}

ENTERPRISE_PREPARING = {
    "md": "Tôi đang mở hồ sơ **Thành lập mới doanh nghiệp**. Công dân chờ chút, **chưa cần bấm gì** ạ.",
    "tts": "Tôi đang mở hồ sơ thành lập doanh nghiệp. Công dân chờ chút, chưa cần bấm gì ạ.",
}

ENTERPRISE_READY = {
    "md": (
        "✓ Đã đọc xong giấy tờ. Tôi đang điền **các khối dữ liệu** của hồ sơ doanh nghiệp và đính kèm.\n\n"
        "Công dân **chưa bấm gì** trên trang giúp tôi ạ."
    ),
    "tts": "Dạ, tôi đang tự điền. Công dân chờ, chưa bấm gì trên trang ạ.",
}

ENTERPRISE_DONE = {
    "md": (
        "✓ Đã điền **{filled_pages}/{total_pages} khối** · đính **{attached} tệp**.\n\n"
        "Công dân rà lại từng khối (ô tô đỏ là ô cổng chưa nhận) và các tệp đính kèm, rồi tự nộp hồ sơ trên trang ạ."
    ),
    "tts": "Dạ, tôi đã điền và đính kèm xong. Công dân xem lại các khối, rồi tự nộp hồ sơ trên trang ạ.",
}

# Hồ sơ doanh nghiệp đã điền xong: máy điền không chạy lại được trên hồ sơ đang mở (trang thành viên / người đại diện là
# danh sách — điền lại là thêm bản ghi trùng) → bổ sung, sửa giấy tờ thì công dân làm trực tiếp trên trang.
ENTERPRISE_NO_REDO = {
    "md": (
        "Dạ, hồ sơ doanh nghiệp đã điền xong nên tôi không điền lại để tránh trùng thành viên, người đại diện. "
        "Công dân sửa hoặc đính thêm giấy tờ trực tiếp ở mục **Văn bản đính kèm** trên trang ạ."
    ),
    "tts": "Dạ, hồ sơ đã điền xong. Công dân sửa hoặc đính thêm giấy tờ trực tiếp trên trang ạ.",
}

# Đính kèm bổ sung (luồng thay đổi nội dung hộ kinh doanh): chỉ đính tệp mới vào hồ sơ đang mở, không điền lại.
BUSINESS_ATTACH_MORE_DOCS_COMPLETE = {
    "md": "✓ Đã nhận **{files_count} tệp**.\n\nTôi đang phân loại giấy tờ để đính kèm bổ sung, công dân chờ chút ạ…",
    "tts": "Dạ, tôi đã nhận giấy tờ. Công dân chờ tôi chút ạ.",
}

BUSINESS_ATTACH_MORE_READY = {
    "md": (
        "✓ Tôi đang đính kèm bổ sung **{count} tệp mới** vào hồ sơ.\n\n"
        "Công dân **chưa bấm gì** trên trang giúp tôi ạ."
    ),
    "tts": "Dạ, tôi đang đính kèm bổ sung. Công dân chờ, chưa bấm gì trên trang ạ.",
}

BUSINESS_ATTACH_MORE_NOTHING = {
    "md": "Không có tệp mới nào cần đính kèm, hồ sơ giữ nguyên các tệp đã đính ạ.",
    "tts": "Dạ, không có tệp mới nào cần đính kèm ạ.",
}

BUSINESS_ATTACH_MORE_DONE = {
    "md": (
        "✓ Đã đính kèm bổ sung **{added} tệp** · hồ sơ có **{attached} tệp** đính kèm.\n\n"
        "Công dân rà lại → bấm **Chuẩn bị** trên trang (sang Trang xác nhận) → **Nộp hồ sơ vào Cơ quan ĐKKD** ạ."
    ),
    "tts": "Dạ, tôi đã đính kèm bổ sung xong. Công dân xem lại, bấm Chuẩn bị, rồi bấm Nộp hồ sơ ạ.",
}

BUSINESS_STOPPED = {
    "md": (
        "⏹️ Đã dừng theo yêu cầu.\n\n"
        "**Tiến độ:** {fill_status}\n\n"
        "**Đính kèm:** {attachment_status}\n\n"
        "Thông tin đã lưu trên cổng vẫn được giữ."
    ),
    "tts": "Dạ, tôi đã dừng. {fill_status_tts}. {attachment_status_tts}. Thông tin đã lưu vẫn còn ạ.",
}

BUSINESS_FAILED_PROGRESS = {
    "md": (
        "⚠️ Tự điền đang dừng (*{error}*).\n\n"
        "**Tiến độ:** {fill_status}\n\n"
        "**Đính kèm:** {attachment_status}\n\n"
        "Thông tin đã lưu vẫn được giữ. Công dân bấm **Thử lại** ạ."
    ),
    "tts": "Dạ, việc tự điền đang dừng. {fill_status_tts}. {attachment_status_tts}. Công dân bấm Thử lại ạ.",
}

BUSINESS_FAILED = {
    "md": "⚠️ Tự điền đang dừng (*{error}*). Dữ liệu vẫn được giữ.\n\nCông dân bấm **Thử lại** ạ.",
    "tts": "Dạ, việc tự điền đang dừng. Công dân bấm Thử lại ạ.",
}

DOCS_FORCED_MISSING = {
    "md": "Dạ, tôi làm tiếp với **{files_count} tệp** hiện có. Thiếu gì tôi sẽ hỏi lại ạ…",
    # [TTS-TẠM 17/09/2026] đọc VNeID→"vi en ai đi", QR→"quy rờ", bỏ CON SỐ tài liệu (để thu âm/cache tiếng Mông). Gỡ mốc này + bỏ comment khối dưới là về bản cũ.
    # "tts": (
    # "Dạ công dân chốt gửi với {files_count} tệp. Em vẫn đọc và điền phần có được, "
    # "thiếu thông tin nào em sẽ hỏi lại ạ. Đang xử lý công dân chờ chút nhé."
    # ),
    "tts": "Dạ, tôi làm tiếp với giấy tờ hiện có. Thiếu gì tôi sẽ hỏi lại ạ.",
}

FILL_READY = {
    "md": (
        "✓ Đã đọc **{count} thông tin**, đang điền vào tờ khai bên trái.\n\n"
        "Công dân kiểm tra lại: ô **vàng** = tôi điền mặc định, ô **đỏ** = còn thiếu ạ."
    ),
    # [TTS-TẠM 17/09/2026] đọc VNeID→"vi en ai đi", QR→"quy rờ", bỏ CON SỐ tài liệu (để thu âm/cache tiếng Mông). Gỡ mốc này + bỏ comment khối dưới là về bản cũ.
    # "tts": (
    # "Em đã đọc được {count} trường thông tin và đang điền vào form bên trái. "
    # "Công dân nhìn sang form kiểm tra lại giúp em nhé. Ô viền vàng là em đặt mặc định, "
    # "ô viền đỏ là còn thiếu ạ."
    # ),
    "tts": "Dạ xong rồi ạ. Công dân kiểm tra thông tin tờ khai. Ô vàng là điền sẵn và ô đỏ là còn thiếu.",
}

FILL_REPORT_REVIEW = {
    "md": "Tôi điền được **{filled} ô** ✓{missing_note}\n\nCông dân rà lại, ô nào sai thì sửa trực tiếp ạ.",
    # [TTS-TẠM 17/09/2026] đọc VNeID→"vi en ai đi", QR→"quy rờ", bỏ CON SỐ tài liệu (để thu âm/cache tiếng Mông). Gỡ mốc này + bỏ comment khối dưới là về bản cũ.
    # "tts": (
    # "Em điền xong {filled} ô rồi ạ. Công dân rà lại trên form và sửa trực tiếp "
    # "ô nào chưa đúng giúp em ạ."
    # ),
    "tts": "Dạ tôi điền xong rồi. Ô nào sai công dân sửa trực tiếp ạ.",
}

# Pipeline cố ý không điền vì giấy tờ là của người khác chủ tài khoản VNeID (result["blocked"], vd hộ chiếu 1.001456).
ACCOUNT_MISMATCH = {
    "md": "⚠️ **Giấy tờ chưa đúng người, tôi chưa điền ô nào.**\n\n"
          "Giấy tờ công dân gửi là của **{document}**, còn tài khoản VNeID đang đăng nhập là của **{account}**.\n\n"
          "Công dân vui lòng gửi giấy tờ đúng của **{account}** (chủ tài khoản VNeID), hoặc đăng nhập VNeID của "
          "**{document}** rồi làm lại ạ.",
    "tts": "Dạ, giấy tờ là của {document}, không phải của chủ tài khoản {account}. Công dân gửi giấy tờ đúng của "
           "{account}, hoặc đăng nhập tài khoản của {document} rồi làm lại ạ.",
}

PIPELINE_ERROR = {
    "md": "⚠️ Tôi chưa đọc được giấy tờ (*{error}*).\n\nCông dân bấm **Thử lại**, hoặc chụp lại rõ hơn ạ.",
    "tts": "Dạ, tôi chưa đọc được. Công dân bấm Thử lại, hoặc chụp lại rõ hơn ạ.",
}

ATTACH_PIPELINE_ERROR = {
    "md": "⚠️ Lỗi khi chuẩn bị đính kèm (*{error}*). Tệp vẫn được giữ.\n\nCông dân bấm **Thử lại** ạ.",
    "tts": "Dạ, tôi gặp lỗi. Công dân bấm Thử lại ạ.",
}

ATTACH_PLANNING = {
    "md": "Tôi đang xếp giấy tờ để đính kèm, chờ chút ạ…",
    "tts": "Dạ, công dân chờ tôi chút ạ.",
}

ATTACH_RUNNING = {
    "md": "Tôi đang đính kèm, công dân chờ chút ạ…",
    "tts": "Dạ, tôi đang đính kèm, công dân chờ chút ạ.",
}

# Thủ tục tắt đính kèm theo phường của tài khoản (registry.ATTACH_OFF_BY_WARD, vd phường Nha Trang 1.012783 / 1.013831):
# công dân bấm / nói "đính kèm" → trợ lý không đính, nhắc cán bộ tự đính trên trang.
ATTACH_OFF_ACCOUNT = {
    "md": ("Thủ tục này đơn vị **tự đính kèm giấy tờ** trên trang, tôi không đính kèm tự động. Cán bộ đính kèm ở bước "
           "**Thành phần hồ sơ** rồi đi tiếp ạ."),
    "tts": "Thủ tục này đơn vị tự đính kèm giấy tờ trên trang. Cán bộ đính kèm ở bước thành phần hồ sơ rồi đi tiếp ạ.",
}
ATTACH_REQUEST_ON_DECLARATION = {
    "md": (
        "Mình đang ở trang **Kê khai**. "
        "Công dân xem lại → chuyển sang **Thành phần hồ sơ**, tôi tự đính kèm ạ."
    ),
    "tts": "Mình đang ở trang kê khai. Công dân xem lại, rồi sang bước thành phần hồ sơ ạ.",
}

ATTACH_REQUEST_UNKNOWN = {
    "md": "Tôi chưa rõ ý ạ. Công dân nói ngắn gọn, ví dụ **“đính kèm giấy tờ”**.",
    "tts": "Dạ, tôi chưa rõ. Công dân nói ngắn gọn, ví dụ: đính kèm giấy tờ ạ.",
}

# Máy quầy đã chọn "mỗi tài liệu một hồ sơ riêng" trong Cài đặt → không hỏi giữa luồng,
# nhưng phải BÁO vì tách hồ sơ mở nhiều tab (câu này nối vào sau DOCS_COMPLETE_ATTACH).
ATTACH_MODE_PRESET_SPLIT = {
    "md": "\n\nTheo cài đặt quầy: **mỗi tài liệu một hồ sơ riêng** ạ.",
    "tts": " Theo cài đặt quầy, mỗi tài liệu một hồ sơ riêng ạ.",
}

ATTACH_MODE_ASK = {
    "md": (
        "✓ Đã nhận **{files_count} tệp**. "
        "Công dân muốn **gộp một hồ sơ** hay **mỗi tài liệu một hồ sơ** ạ?"
    ),
    "tts": "Dạ, công dân muốn gộp một hồ sơ, hay mỗi tài liệu một hồ sơ ạ?",
}

# Kiosk: chỉ một khung web, app kiosk kết thúc lượt (xoá đăng nhập) ngay khi một hồ sơ nộp xong → không đính
# chứng thực nhiều hồ sơ trên nhiều tab được. Hiện khi cài đặt máy đang để tách, hoặc công dân chọn nhiều hồ sơ.
KIOSK_SPLIT_WARN = {
    "md": (
        "⚠️ Trên kiosk **không thực hiện được chứng thực nhiều bộ hồ sơ trên nhiều tab**. "
        "Công dân có muốn **đính kèm trên 1 tab** không ạ?"
    ),
    "tts": (
        "Trên kiosk không thực hiện được chứng thực nhiều bộ hồ sơ trên nhiều tab. "
        "Công dân có muốn đính kèm trên một tab không ạ?"
    ),
}

KIOSK_ATTACH_LATER = {
    "md": "Dạ, tôi **tạm chưa đính kèm**. Khi sẵn sàng, công dân bấm **Trên 1 tab** để tôi đính kèm ạ.",
    "tts": "Dạ, tôi tạm chưa đính kèm. Khi sẵn sàng, công dân bấm trên một tab để tôi đính kèm ạ.",
}

ATTACH_MODE_SELECTED = {
    "md": "✓ **{mode}**. Tôi đang chuẩn bị, công dân chờ chút ạ…",
    "tts": "Dạ, đã chọn {mode}. Công dân chờ tôi chút ạ.",
}

ATTACH_PLAN_READY = {
    "md": "📎 Đã xếp xong **{count} mục**:\n\n{plan_list}\n\nTôi đang đính từng tệp, chờ chút ạ…",
    # [TTS-TẠM 17/09/2026] đọc VNeID→"vi en ai đi", QR→"quy rờ", bỏ CON SỐ tài liệu (để thu âm/cache tiếng Mông). Gỡ mốc này + bỏ comment khối dưới là về bản cũ.
    # "tts": "Kế hoạch đính kèm xong rồi, {count} mục. Em đang tự đính từng tệp vào hồ sơ, công dân chờ chút ạ.",
    "tts": "Dạ, tôi đang đính từng tệp, công dân chờ chút ạ.",
}

ATTACH_PLAN_READY_SPLIT = {
    "md": (
        "📎 Đã xếp xong **{count} tài liệu**:\n\n"
        "{plan_list}\n\n"
        "Mỗi tài liệu **một hồ sơ riêng**, tôi làm lần lượt từng tab ạ…"
    ),
    # [TTS-TẠM 17/09/2026] đọc VNeID→"vi en ai đi", QR→"quy rờ", bỏ CON SỐ tài liệu (để thu âm/cache tiếng Mông). Gỡ mốc này + bỏ comment khối dưới là về bản cũ.
    # "tts": (
    # "Kế hoạch đính kèm xong rồi, {count} tài liệu. "
    # "Em sẽ đưa mỗi tài liệu vào một hồ sơ riêng và xử lý lần lượt từng tab ạ."
    # ),
    "tts": "Dạ, mỗi tài liệu một hồ sơ riêng. Tôi làm lần lượt ạ.",
}

ATTACH_PLAN_READY_SIGNATURE_SPLIT = {
    "md": (
        "📎 Đã xếp xong **{count} hồ sơ**:\n\n"
        "{plan_list}\n\n"
        "Mỗi hồ sơ: **giấy cần chứng thực chữ ký** ở STT 1; "
        "hồ sơ đầu có thêm **giấy tùy thân** ở STT 2. Tôi làm lần lượt từng tab ạ…"
    ),
    # [TTS-TẠM 17/09/2026] đọc VNeID→"vi en ai đi", QR→"quy rờ", bỏ CON SỐ tài liệu (để thu âm/cache tiếng Mông). Gỡ mốc này + bỏ comment khối dưới là về bản cũ.
    # "tts": (
    # "Kế hoạch đính kèm xong rồi, {count} hồ sơ. Mỗi hồ sơ có một giấy tờ cần chứng thực "
    # "chữ ký ở mục một; hồ sơ đầu tiên có thêm giấy tờ tùy thân ở mục hai. "
    # "Em sẽ xử lý lần lượt từng tab ạ."
    # ),
    "tts": "Dạ, tôi đã xếp xong. Tôi làm lần lượt từng hồ sơ ạ.",
}

# Đòi đính kèm khi trang còn ở bước kê khai (wizard chưa sang "Thành phần hồ sơ") —
# chạy engine lúc này sẽ ra "0 tệp" vô nghĩa → dặn chuyển bước, sang đến nơi tự đính.
ATTACH_WRONG_PAGE = {
    "md": (
        "Đang ở bước **Kê khai** ạ. "
        "Công dân bấm tiếp tục trên trang để sang **Thành phần hồ sơ**, tôi tự đính kèm ngay."
    ),
    "tts": "Dạ, công dân bấm tiếp tục để sang bước thành phần hồ sơ ạ.",
}

ATTACH_PAGE_REACHED = {
    "md": "✓ Đã sang **Thành phần hồ sơ**. Tôi đính kèm ngay ạ…",
    "tts": "Dạ, tôi đính kèm ngay ạ.",
}

ATTACH_NONE = {
    "md": (
        "⚠️ Chưa đính được tệp nào{error_note}.\n\n"
        "Công dân kiểm tra trang đang ở **Thành phần hồ sơ** → bấm **Đính kèm lại** ạ."
    ),
    "tts": "Dạ, tôi chưa đính được. Công dân kiểm tra trang, rồi bấm Đính kèm lại ạ.",
}

# Kế hoạch có tệp KHÔNG xếp được vào hồ sơ nào (vd giấy tùy thân không khớp người ký của văn bản
# nào). Nói NGAY ở bước báo kế hoạch để cán bộ biết trước tệp nào sẽ không được đính.
ATTACH_PLAN_EMPTY = {
    "md": "📎 Không có tệp nào để đính kèm.\n\n⚠️ {skipped_note}\n\nCán bộ kiểm tra lại giấy tờ — cần thì bấm **Điều chỉnh "
          "giấy tờ** hoặc đính tay trên trang ạ.",
    "tts": "Dạ, không có tệp nào để đính kèm. Cán bộ kiểm tra lại giấy tờ giúp tôi ạ.",
}

ATTACH_PLAN_SKIPPED_NOTE = {
    "md": "\n\n⚠️ {skipped_note}",
    "tts": " Có giấy tờ tôi chưa xếp được, sẽ bỏ qua ạ.",
}

# Thử lại mà vẫn 0 tệp: KHÔNG mời bấm lại nữa (kế hoạch cũ được phát lại y nguyên nên kết quả y
# nguyên). Chỉ đường thoát thật: sửa giấy tờ rồi lập kế hoạch mới.
ATTACH_NONE_REPEAT = {
    "md": (
        "⚠️ Vẫn chưa đính được tệp nào{error_note}.\n\n"
        "Bấm lại cũng không đổi kết quả. "
        "Công dân bấm **🗂️ Điều chỉnh giấy tờ** để bỏ hoặc chụp lại giấy chưa đúng ạ."
    ),
    "tts": "Dạ, vẫn chưa đính được. Công dân bấm Điều chỉnh giấy tờ, chụp lại giấy chưa đúng ạ.",
}

# Extension từ chối lượt tách ngay từ đầu vì hàng đợi tách của lượt trước còn treo ở tab hồ sơ tách cũ. Giấy tờ và
# kế hoạch không sai → không bảo sửa giấy; chỉ đường thoát thật là đóng tab cũ.
ATTACH_SPLIT_BUSY = {
    "md": (
        "⚠️ Chưa đính được: lượt tách hồ sơ trước vẫn đang mở ở **tab hồ sơ khác**.\n\n"
        "Cán bộ đóng các tab hồ sơ tách cũ, rồi bấm **Đính kèm lại** ạ."
    ),
    "tts": "Dạ, lượt tách hồ sơ trước vẫn đang mở ở tab khác. Cán bộ đóng tab đó, rồi bấm Đính kèm lại ạ.",
}

ATTACH_DONE = {
    "md": "✓ Đã đính **{attached} tệp**.\n\nCông dân rà lại lần cuối → tự bấm **Nộp hồ sơ / Gửi hồ sơ** ạ.",
    # [TTS-TẠM 17/09/2026] đọc VNeID→"vi en ai đi", QR→"quy rờ", bỏ CON SỐ tài liệu (để thu âm/cache tiếng Mông). Gỡ mốc này + bỏ comment khối dưới là về bản cũ.
    # "tts": (
    # "Em đã đính xong {attached} tệp vào hồ sơ rồi ạ. "
    # "Công dân rà lại lần cuối rồi bấm nộp hồ sơ giúp em nhé."
    # ),
    "tts": "Dạ, tôi đính kèm xong. Công dân xem lại, rồi tự bấm Nộp hồ sơ ạ.",
}

# Cổng bắt tích ô cam kết trước khi nộp (registry submitCommitLabel = nhãn ô trên trang, vd Cổng DVC Bộ Công an).
ATTACH_DONE_COMMIT = {
    "md": (
        "✓ Đã đính **{attached} tệp**.\n\nCông dân rà lại lần cuối, rồi bấm ô **\"{commit}\"**, "
        "rồi bấm **Nộp hồ sơ** ạ."
    ),
    "tts": "Dạ, tôi đính kèm xong. Công dân rà lại lần cuối, rồi bấm ô {commit}, rồi bấm Nộp hồ sơ ạ.",
}

COMMIT_TICKED = {
    "md": "✓ Đã tích ô **\"{commit}\"**. Công dân bấm **Nộp hồ sơ** ạ.",
    "tts": "Dạ, tôi tích xong rồi. Công dân bấm Nộp hồ sơ ạ.",
}

COMMIT_TICK_FAILED = {
    "md": "Tôi chưa tích được ô **\"{commit}\"**. Công dân tích giúp tôi ô này ở cuối trang, rồi bấm **Nộp hồ sơ** ạ.",
    "tts": "Dạ, tôi chưa tích được. Công dân tích giúp tôi ô cam kết ở cuối trang, rồi bấm Nộp hồ sơ ạ.",
}

ATTACH_DONE_WITH_ERRORS = {
    "md": (
        "⚠️ Đính được **{attached} tệp**, còn lỗi:\n\n"
        "{error_list}\n\n"
        "Công dân đính tay (*Chọn tệp đính kèm*) → bấm **Nộp hồ sơ** ạ."
    ),
    # [TTS-TẠM 17/09/2026] đọc VNeID→"vi en ai đi", QR→"quy rờ", bỏ CON SỐ tài liệu (để thu âm/cache tiếng Mông). Gỡ mốc này + bỏ comment khối dưới là về bản cũ.
    # "tts": "Em đính được {attached} tệp, còn vài mục lỗi. Công dân đính tay phần còn thiếu rồi nộp hồ sơ giúp em ạ.",
    "tts": "Dạ, còn vài tệp lỗi. Công dân đính tay, rồi bấm Nộp hồ sơ ạ.",
}

ATTACH_SUPPLEMENT_ASK = {
    "md": (
        "Tôi đã mở lại danh sách giấy tờ. "
        "Bấm từng loại để **xem/xoá**, hoặc thêm bằng **Chụp bằng điện thoại** / **Scan tại quầy**.\n\n"
        "Xong → bấm **{finish_action}**; {finish_detail} ạ."
    ),
    # [TTS-TẠM 17/09/2026] đọc VNeID→"vi en ai đi", QR→"quy rờ", bỏ CON SỐ tài liệu (để thu âm/cache tiếng Mông). Gỡ mốc này + bỏ comment khối dưới là về bản cũ.
    # "tts": (
    # "Dạ, em đã mở lại toàn bộ danh sách giấy tờ. Công dân có thể xem, xóa hoặc thêm "
    # "tệp nếu cần, rồi bấm {finish_action} ạ."
    # ),
    "tts": "Dạ, công dân xem, xoá hoặc thêm tệp. Xong thì bấm nút xác nhận bên dưới ạ.",
}

ATTACH_SUPPLEMENT_SESSION_EXPIRED = {
    "md": "⚠️ Danh sách giấy tờ cũ đã hết hạn. Công dân chọn cách gửi để gửi lại ạ.",
    "tts": "Dạ, danh sách cũ đã hết hạn. Công dân gửi lại giấy tờ ạ.",
}

DOCUMENT_ADJUSTMENT_WRONG_PAGE = {
    "md": (
        "Mình chưa ở trang **Kê khai** ạ. Giấy tờ vẫn được giữ.\n\n"
        "Công dân quay lại trang Kê khai → bấm **Hoàn tất điều chỉnh, điền lại tờ khai**."
    ),
    "tts": "Dạ, công dân quay lại trang kê khai, rồi bấm Hoàn tất điều chỉnh ạ.",
}

ATTACH_SUPPLEMENT_AFTER_SUBMIT = {
    "md": "Hồ sơ đã **nộp thành công**, không sửa giấy tờ được nữa ạ.",
    "tts": "Dạ, hồ sơ đã nộp, không sửa được nữa ạ.",
}

ATTACH_ALL_FILES_EXIST = {
    "md": (
        "✓ Các tệp đã có sẵn trên hồ sơ, tôi không đính trùng.\n\n"
        "Công dân rà lại → bấm **Nộp hồ sơ / Gửi hồ sơ** ạ."
    ),
    "tts": "Dạ, tệp đã có đủ. Công dân xem lại, rồi bấm Nộp hồ sơ ạ.",
}
# Như trên, cổng bắt tích ô cam kết trước khi nộp (registry submitCommitLabel, vd Cổng DVC Bộ Công an).
ATTACH_ALL_FILES_EXIST_COMMIT = {
    "md": (
        "✓ Các tệp đã có sẵn trên hồ sơ, tôi không đính trùng.\n\n"
        "Công dân rà lại lần cuối, rồi bấm ô **\"{commit}\"**, rồi bấm **Nộp hồ sơ** ạ."
    ),
    "tts": "Dạ, tệp đã có đủ. Công dân rà lại lần cuối, rồi bấm ô {commit}, rồi bấm Nộp hồ sơ ạ.",
}

ATTACH_SPLIT_DONE = {
    "md": (
        "✓ Đã đính **{succeeded}/{total} hồ sơ** (mỗi tài liệu một hồ sơ).\n\n"
        "Công dân rà từng tab → tự bấm **Nộp hồ sơ / Gửi hồ sơ** ạ."
    ),
    "tts": "Dạ, tôi đính xong {succeeded} trên {total} hồ sơ. Công dân xem từng hồ sơ, rồi bấm Nộp ạ.",
}

ATTACH_SPLIT_DONE_WITH_ERRORS = {
    "md": (
        "⚠️ Đính được **{succeeded}/{total} hồ sơ**, còn lỗi:\n\n"
        "{error_list}\n\n"
        "Công dân kiểm tra tab còn thiếu và đính tay ạ."
    ),
    "tts": "Dạ, tôi đính được {succeeded} trên {total} hồ sơ. Công dân đính tay phần còn thiếu ạ.",
}

SCAN_PICK = {
    "md": (
        "✓ **Scan tại quầy**\n\n"
        "Công dân đặt giấy lên máy quét → bấm **Scan**. Quét tờ nào tôi tự nhận tờ đó ạ."
    ),
    "tts": "Dạ, công dân đặt giấy lên máy, rồi bấm nút quét. Tôi tự nhận từng tờ ạ.",
}

# Checklist CHỈ MỘT ô (chứng thực bản sao, chữ ký người dịch): tên ô lấy từ chính checklist,
# không ghi cứng — thủ tục khác đọc "giấy tờ cần chứng thực bản sao" là nói sai thủ tục.
SCAN_PICK_ATTACH = {
    "md": (
        "✓ **Scan tại quầy**\n\n"
        "Công dân đặt giấy lên máy quét → bấm **Scan**. Tất cả nhận là **{doc_name}** ạ."
    ),
    "tts": "Dạ, công dân đặt giấy lên máy, rồi bấm nút quét. Tôi nhận tất cả là {doc_name} ạ.",
}

# Bước chủ hồ sơ nhận HAI loại giấy dùng vào hai việc khác nhau → ở đây trợ lý CÓ phân loại,
# không được đọc câu "tất cả nhận thẳng là giấy tờ cần chứng thực" của bước đính kèm.
SCAN_PICK_OWNER = {
    "md": (
        "✓ **Scan tại quầy**\n\n"
        "Công dân quét lần lượt **CCCD chủ hồ sơ** và **giấy tờ cần chứng thực** → bấm **Scan**. "
        "Tôi tự nhận và xếp loại ạ."
    ),
    "tts": "Dạ, công dân lần lượt quét căn cước chủ hồ sơ và giấy cần chứng thực. Tôi tự nhận và xếp loại ạ.",
}

PROFILE_ASK_PHONE = {
    "md": "✓ **Lấy dữ liệu đã lưu**\n\nCông dân đọc hoặc nhập **số điện thoại** đã lưu lần trước ạ.",
    "tts": "Dạ, công dân đọc số điện thoại đã lưu lần trước ạ.",
}

PROFILE_NOT_FOUND = {
    "md": "Tôi chưa tìm thấy hồ sơ với số **{phone}** ạ. Công dân kiểm tra lại số, hoặc chọn cách khác:",
    "tts": "Dạ, tôi chưa tìm thấy hồ sơ với số này. Công dân kiểm tra lại số ạ.",
}

PROFILE_APPLIED = {
    "md": (
        "✓ Đã tìm thấy hồ sơ đã lưu ({count} giấy tờ), không cần chụp lại.\n\n"
        "Tôi đang điền, công dân chờ chút ạ…"
    ),
    "tts": "Dạ, tôi tìm thấy hồ sơ đã lưu, không cần chụp lại. Công dân chờ tôi chút ạ.",
}

DONE_SUBMITTED = {
    "md": (
        "✓ Đã nộp hồ sơ lên **Cổng Dịch vụ công**.\n\n"
        "Công dân có muốn **đăng xuất VNeID** luôn không ạ? Sau **2 phút** tôi tự đăng xuất."
    ),
    # [TTS-TẠM 17/09/2026] đọc VNeID→"vi en ai đi", QR→"quy rờ", bỏ CON SỐ tài liệu (để thu âm/cache tiếng Mông). Gỡ mốc này + bỏ comment khối dưới là về bản cũ.
    # "tts": (
    # "Công dân đã hoàn thành việc nộp hồ sơ lên Cổng Dịch vụ công. Công dân có muốn "
    # "em đăng xuất tài khoản VNeID giúp mình luôn không ạ? Nếu chưa chọn, em sẽ tự "
    # "đăng xuất sau hai phút để bảo vệ tài khoản."
    # ),
    "tts": (
        "Dạ, công dân đã nộp xong. Có đăng xuất vi en ai đi luôn không ạ? "
        "Sau hai phút tôi sẽ tự đăng xuất."
    ),
}

# Hộp đếm ngược hiện khi đồng hồ tự đăng xuất còn 30 giây (kể cả lúc card đánh giá đang mở). {s} = số giây còn
# lại, extension tự thay mỗi giây; lời đọc không có con số (đọc một lần lúc hộp hiện).
LOGOUT_WARNING = {
    "md": "Hồ sơ đã nộp thành công, trợ lý sẽ đăng xuất sau {s} giây",
    "tts": "Hồ sơ đã nộp thành công, trợ lý sẽ đăng xuất sau ba mươi giây ạ.",
    "ok": "Đã hiểu",
    "stay": "Không đăng xuất, nộp thêm hồ sơ",
}

# Lời mời đánh giá (đọc khi hiện card đánh giá NGAY sau nộp thành công, trước 2 nút đăng xuất).
RATE_INVITE = {
    "md": (
        "🎉 Nộp hồ sơ thành công!\n\n"
        "Công dân **chạm 1 dòng** để đánh giá Trợ lý hôm nay ạ (không bắt buộc)."
    ),
    "tts": "Dạ, nộp hồ sơ thành công. Công dân chạm một dòng để đánh giá giúp tôi ạ.",
}

# Lời mời điền phiếu đánh giá Mẫu 01 (tài khoản Ninh Bình, app/citizen_survey) thay cho RATE_INVITE.
SURVEY_MAU01_INVITE = {
    "md": (
        "🎉 Nộp hồ sơ thành công!\n\n"
        "Mời Ông/Bà dành **1 phút** điền phiếu đánh giá Trợ lý bên dưới ạ."
    ),
    "tts": "Dạ, nộp hồ sơ thành công. Mời Ông Bà dành một phút điền phiếu đánh giá Trợ lý bên dưới ạ.",
}

# Phiếu Mẫu 01 gửi lên thiếu họ tên (bắt buộc từ 03/12/2026) — chỉ gặp ở extension cũ chưa chặn trên card:
# BE không lưu phiếu, hiện lại phiếu kèm câu này.
SURVEY_MAU01_NEED_NAME = {
    "md": (
        "Phiếu đánh giá chưa có **họ và tên người đánh giá**. Ông/Bà vui lòng nhập họ tên vào phiếu bên dưới "
        "rồi bấm **Gửi đánh giá** ạ."
    ),
    "tts": "Dạ, phiếu đánh giá chưa có họ tên. Ông Bà vui lòng nhập họ tên vào phiếu bên dưới rồi gửi lại ạ.",
}

# Đính tách nhiều tab: tab gốc nộp xong mà còn tab tách chưa nộp → chưa mời đánh giá.
SPLIT_SUBMIT_WAITING = {
    "md": (
        "✓ Đã nộp **{done}/{total} hồ sơ**. Còn **{left} tab** chưa nộp — công dân nộp nốt ở "
        "các tab đó, xong tôi mời đánh giá ạ.\n\n"
        "Đã nộp hết rồi thì bấm **Đã nộp hết, đánh giá** ạ."
    ),
    "tts": "Dạ, tôi ghi nhận {done} trên {total} hồ sơ đã nộp. Công dân nộp nốt các tab còn lại ạ.",
}

PHONE_SUBSCRIBED = {
    "md": "✓ Đã lưu số **{phone}**. Có tiến độ mới tôi nhắn ngay ạ.",
    "tts": "Dạ, tôi đã lưu số. Có tiến độ tôi sẽ nhắn ạ.",
}

PHONE_INVALID = {
    "md": "Số **{phone}** chưa đúng ạ. Công dân đọc lại **10 số, bắt đầu bằng 0**.",
    "tts": "Dạ, số chưa đúng. Công dân đọc lại mười số, bắt đầu bằng số không ạ.",
}


PROFILE_NEED_PHONE = {
    "md": "Để **lưu hồ sơ**, công dân cho tôi xin **số điện thoại** ạ.",
    "tts": "Dạ, công dân cho tôi xin số điện thoại để lưu hồ sơ ạ.",
}

PROFILE_SAVED = {
    "md": (
        "💾 Đã lưu hồ sơ theo số **{phone}** ({count} giấy tờ).\n\n"
        "Lần sau: chọn **📁 Lấy dữ liệu đã lưu** + đọc số này.\n\n"
        "🔒 Muốn xoá: bấm **🗑️ Xóa dữ liệu**."
    ),
    "tts": "Dạ, tôi đã lưu hồ sơ. Lần sau công dân chỉ cần đọc số điện thoại này ạ.",
}

DATA_DELETED = {
    "md": "🗑️ Đã xoá toàn bộ dữ liệu (hồ sơ, ảnh giấy tờ, phiên). Cảm ơn công dân ạ!",
    "tts": "Dạ, tôi đã xoá hết dữ liệu. Cảm ơn công dân ạ.",
}

CHANGED_LOCATION = {
    "md": "✓ Đã đổi nơi làm: **{ward}, {province}**",
    "tts": "Dạ, tôi đã đổi sang {ward}, {province} ạ.",
}

CHANGED_PROCEDURE_RESET = {
    "md": "Dạ, công dân chọn thủ tục khác bên dưới ạ:",
    "tts": "Dạ, công dân chọn thủ tục khác ạ.",
}

OFF_SCOPE = {
    "md": (
        "Dạ, việc này tôi chưa hỗ trợ ạ 🙏 Tôi làm được **{count} thủ tục**: {procedures}.\n\n"
        "Công dân cần thủ tục nào ạ?"
    ),
    "tts": "Dạ, việc này tôi chưa hỗ trợ. Công dân cần làm thủ tục nào ạ?",
}

FALLBACK_CLARIFY = {
    "md": "Dạ, có phải công dân muốn **{hint}** không ạ?",
    "tts": "Dạ, có phải công dân muốn {hint} không ạ?",
}

# Thẻ hướng dẫn đặt giấy lên máy quét (ảnh + lời), extension DỰNG như SCAN_FEEDBACK.
# TEXT THUẦN, không thẻ HTML: extension escape trước rồi mới đổi **…** thành in đậm, nên chữ
# ở đây không chèn được markup vào trang. "alt" là mô tả ảnh cho trình đọc màn hình.
SCAN_GUIDE = {
    "heading": "🖨️ Đặt giấy tờ lên máy quét ở quầy",
    "body": "Công dân đặt giấy lên máy scan **theo hướng dẫn trong hình** rồi ấn nút **Scan** ạ.",
    "alt": "Hướng dẫn scan: đặt giấy úp mặt cần scan xuống rồi ấn nút Scan",
    "zoom": "🔍 Bấm để xem hình to",
    "note": ("Chỉ đặt **từng tờ một** — máy tự kéo giấy vào. "
             "Xong hết thì bấm **\"Đã đưa đủ\"** giúp tôi."),
}

# Thẻ phản hồi máy quét — extension DỰNG, không đi qua handle_turn (sự kiện scan là của máy
# quầy, không phải một lượt chat). Chữ vẫn để ở đây để bản Mông nằm cùng chỗ với lời thoại
# còn lại; /voice/config đẩy cả cụm xuống extension.
# {count} là số tệp đã nhận. "tts" đọc ở tệp ĐẦU (nói đủ hướng dẫn), "ttsMore" cho các tệp sau.
SCAN_FEEDBACK = {
    "md": (
        "🖨️ ✓ Đã nhận **{count} tệp**.\n\n"
        "- Còn giấy → đặt tiếp vào máy\n- Đủ rồi → bấm **Đã đưa đủ giấy tờ**"
    ),
    "tts": "Dạ, tôi đã nhận một tệp. Còn giấy thì quét tiếp, đủ rồi thì bấm Đã đưa đủ giấy tờ ạ.",
    "ttsMore": ("Tôi đã nhận thêm một tệp, tổng cộng {count} tệp. Còn nữa thì công dân đặt tiếp "
                "vào máy scan, đủ rồi bấm nút Đã đưa đủ giấy tờ để tôi thực hiện xử lý ạ."),
}

# Xác nhận đổi ngôn ngữ. LANG_OFF cố tình CHỈ có tiếng Việt: lượt này _TURN_LANG đã là "vi".
LANG_ON = {
    "md": "✓ Đã bật **tiếng Mông**.",
    "tts": "Dạ, tôi đã bật tiếng Mông ạ.",
}

LANG_OFF = {
    "md": "✓ Đã chuyển về **tiếng Việt**.",
    "tts": "Dạ, tôi đã chuyển về tiếng Việt ạ.",
}

# Câu trả lời hỏi-tự-do và các câu trấn an. Trước đây dựng thẳng bằng f-string trong flow.py
# nên KHÔNG có bản Mông nào — quầy Lai Châu bật tiếng Mông vẫn nghe tiếng phổ thông.
PROCEDURE_IN_PROGRESS = {
    "md": "Mình đang làm **{procedure}**, bước **{step}** ạ. Công dân cứ làm theo hướng dẫn nhé.",
    "tts": "Dạ, mình đang làm thủ tục {procedure}. Công dân cứ làm theo hướng dẫn ạ.",
}

DOC_LIST_ANSWER = {
    "md": "Dạ, để làm **{procedure}** công dân cần:\n\n{documents_md}",
    "tts": "Dạ, công dân cần: {documents_tts}.",
}

ANSWER_ONLY_DOCS_AND_STEPS = {
    "md": (
        "Dạ, tôi chỉ nắm phần **giấy tờ** và **các bước nộp**. "
        "Lệ phí, thời hạn công dân xem trên trang thủ tục ạ."
    ),
    "tts": "Dạ, phần này công dân xem trên trang thủ tục ạ.",
}

# Nói "chọn thêm tệp": trình duyệt chỉ mở cửa sổ chọn tệp khi BẤM thật → mời bấm nút ngay dưới câu này.
PICK_FILES_BY_HAND = {
    "md": "Cửa sổ chọn tệp chỉ mở được khi bấm tay ạ. Công dân bấm nút **📁 Chọn thêm tệp từ máy** "
          "ngay bên dưới giúp tôi.",
    "tts": "Cửa sổ chọn tệp chỉ mở được khi bấm tay ạ. Công dân bấm nút chọn thêm tệp từ máy ngay bên dưới giúp tôi.",
}
PICK_FILES_AGAIN = {
    "md": "Công dân chọn thêm tệp trong cửa sổ vừa mở ạ.",
    "tts": "Dạ, công dân chọn thêm tệp ạ.",
}

BUSINESS_STILL_PROCESSING = {
    "md": "Tôi vẫn đang xử lý, công dân chờ chút ạ…",
    "tts": "Dạ, tôi vẫn đang xử lý, công dân chờ chút ạ.",
}

STILL_READING_DOCUMENTS = {
    "md": "Tôi vẫn đang đọc giấy tờ, sắp xong ạ…",
    "tts": "Dạ, tôi sắp xong rồi ạ.",
}

# ── Dẫn từng bước wizard (guidedSteps) ────────────────────────────────────────────────────
# Công dân lớn tuổi không tìm ra nút "Bước tiếp theo" nằm cuối trang cổng → trợ lý đặt NÚT
# CHUYỂN BƯỚC ngay trong khung chat và tự bấm hộ. Nhãn bước ({attachment_step},
# {result_step}, {submit_label}) lấy từ registry để đọc ĐÚNG CHỮ đang hiện trên cổng.

GUIDED_OWNER_STEP = {
    "md": (
        "Công dân điền/sửa **Thông tin chủ hồ sơ**: ngày cấp, nơi cấp CCCD, SĐT, địa chỉ.\n\n"
        "Xong → bấm nút dưới để sang **{attachment_step}** ạ."
    ),
    "tts": "Công dân điền ngày cấp, nơi cấp căn cước, số điện thoại, địa chỉ. Xong thì bấm nút bên dưới ạ.",
}

# Chặn TRƯỚC khi bấm nút của cổng: cổng chỉ tô đỏ ô thiếu ở cuối trang, công dân không thấy.
GUIDED_OWNER_MISSING = {
    "md": "Trang còn thiếu **{missing_note}** ạ. Công dân điền nốt → bấm lại nút dưới.",
    "tts": "Dạ, còn thiếu {missing_tts}. Công dân điền nốt, rồi bấm lại nút bên dưới ạ.",
}

GUIDED_ATTACH_DONE = {
    "md": ("✓ Đã đính **{attached} tệp**.\n\n"
           "Công dân rà lại → bấm nút dưới (hoặc nói **“bước tiếp theo”**) để sang **{result_step}** ạ."),
    "tts": "Dạ, tôi đính kèm xong. Công dân xem lại, rồi bấm nút bên dưới để sang bước {result_step} ạ.",
}

# Bước Thông tin nhận kết quả của thủ tục KHÔNG khai cách mặc định: hiện thẻ, không chọn sẵn.
GUIDED_RESULT_CHOOSE = {
    "md": "✓ Đã vào **{result_step}**. Công dân chọn **một** cách nhận kết quả bên dưới (bấm hoặc nói tên) ạ.",
    "tts": "Dạ, đã sang bước {result_step}. Công dân chọn một cách nhận kết quả bên dưới ạ.",
}

# Công dân NÓI "sang bước tiếp theo / bước nhận kết quả" ở trang Thành phần hồ sơ → trợ lý bấm hộ
# "Bước tiếp theo" (báo cáo cú bấm đi đường guided_step_report như nút).
VOICE_NEXT_STEP = {
    "md": "Tôi bấm **{next_label}** sang **{result_step}** ạ…",
    "tts": "Dạ, tôi chuyển sang bước {result_step} ạ.",
}
# Công dân NÓI "gửi hồ sơ" ở bước Thông tin nhận kết quả: nộp hồ sơ không chạy bằng lời → nhắc tự bấm.
VOICE_SUBMIT_SELF = {
    "md": "Dạ, công dân kiểm tra lại rồi tự bấm **{submit_label}** giúp tôi ạ.",
    "tts": "Dạ, công dân kiểm tra lại, rồi tự bấm {submit_label} giúp tôi ạ.",
}

# Cổng chặn bằng toast/thông báo đỏ (vd "Vui lòng đính kèm đủ Hồ sơ bắt buộc"). Toast tự tắt
# sau vài giây và nằm ở góc màn hình — đọc lại nguyên văn cho công dân biết vì sao chưa qua bước.
GUIDED_STEP_BLOCKED = {
    "md": "⚠️ Trang báo: *{portal_message}*\n\nCông dân xử lý xong → bấm lại nút dưới ạ.",
    "tts": "Dạ, trang báo: {portal_message}. Công dân sửa xong, rồi bấm lại nút bên dưới ạ.",
}

# Dùng chung cho cả nút chuyển bước lẫn nút gửi hồ sơ → không nêu tên nút cụ thể; dùng chung cho thủ tục chỉ
# đính kèm (chứng thực: không có ô tờ khai) → không nói "ô báo đỏ".
GUIDED_STEP_STUCK = {
    "md": "⚠️ Trang chưa sang bước tiếp theo. Công dân xem lại trang giúp tôi, xử lý xong thì bấm lại nút dưới ạ.",
    "tts": "Dạ, trang chưa sang bước tiếp theo. Công dân xem lại trang giúp tôi, xong thì bấm lại nút bên dưới ạ.",
}

# Bấm sang bước từ Thành phần hồ sơ mà cổng không nháy lời nào: lý do hay gặp nhất là còn dòng giấy tờ bắt buộc
# chưa có tệp.
GUIDED_ATTACH_STEP_STUCK = {
    "md": "⚠️ Trang chưa sang bước tiếp theo. Công dân xem giúp tôi còn **giấy tờ bắt buộc** nào chưa đính kèm không, "
          "đính đủ rồi bấm lại nút dưới ạ.",
    "tts": "Dạ, trang chưa sang bước tiếp theo. Công dân xem còn giấy tờ bắt buộc nào chưa đính kèm không, "
           "đính đủ rồi bấm lại nút bên dưới ạ.",
}

# Bước cuối: trợ lý KHÔNG tự chọn hộ (phương thức nhận kết quả là ý muốn của công dân, chọn
# sai là phải làm lại hồ sơ) — chỉ nói kỹ từng lựa chọn và các ô đi kèm.
GUIDED_RESULT_STEP = {
    "md": (
        "✓ Đã vào **{result_step}**. Công dân chọn **1** cách nhận kết quả ạ:\n\n"
        "1. **Bản giấy có đóng dấu** — chọn thêm nơi đến lấy.\n2. "
        "**Trực tuyến** — nhận bản điện tử, không phải đến quầy.\n3. "
        "**Bưu chính công ích** — điền đơn vị bưu chính, người nhận, SĐT, địa chỉ.\n\n"
        "Chọn xong → bấm nút dưới hoặc **{submit_label}** ạ."
    ),
    "tts": (
        "Dạ, công dân chọn một cách nhận kết quả: "
        "nhận bản giấy tại quầy, nhận bản điện tử, hoặc gửi qua bưu điện. "
        "Chọn bưu điện thì điền thêm địa chỉ người nhận. Chọn xong thì bấm nút bên dưới ạ."
    ),
}

GUIDED_SUBMIT_SENT = {
    "md": "Tôi đã bấm **{submit_label}**, chờ trang xác nhận chút ạ…",
    "tts": "Dạ, tôi đã gửi hồ sơ. Công dân chờ chút ạ.",
}

# Trang đã điền đủ mọi ô bắt buộc → không bắt công dân quét giấy tờ ở bước này nữa, giấy tờ
# để sang bước Thành phần hồ sơ nhận một thể.
GUIDED_OWNER_READY = {
    "md": (
        "✓ **Thông tin chủ hồ sơ** đã đủ.\n\n"
        "Công dân đọc lại → bấm nút dưới để sang **{attachment_step}** ạ."
    ),
    "tts": "Dạ, thông tin chủ hồ sơ đã đủ. Công dân đọc lại, rồi bấm nút bên dưới ạ.",
}

# Hỏi RIÊNG thẻ căn cước: nó được quét để lấy ngày cấp/nơi cấp điền form, nhưng chưa chắc
# công dân muốn chứng thực chính thẻ đó. Các giấy còn lại mặc định là giấy đem đi chứng thực.
# Phiên có thể có 2 thẻ (người đi làm hộ + người cần chứng thực): câu hỏi phải nói rõ là thẻ của CHỦ HỒ SƠ, thẻ
# người khác vẫn là giấy cần chứng thực — không thì cán bộ hiểu "thẻ này" là thẻ đem chứng thực và trả lời Có.
GUIDED_CERTIFY_ASK = {
    "md": (
        "Thẻ **Căn cước công dân của chủ hồ sơ** (người đăng nhập VNeID) tôi đã dùng để điền thông tin. "
        "Công dân có **chứng thực bản sao** cả thẻ của chủ hồ sơ không ạ?\n\n"
        "Thẻ Căn cước của người khác trong giấy tờ vẫn được chứng thực như thường."
    ),
    "tts": "Dạ, thẻ căn cước của chủ hồ sơ tôi đã dùng để điền thông tin. Công dân có chứng thực luôn thẻ của chủ hồ sơ không ạ?",
}

# Công dân tự điền xong rồi tự bấm sang bước Thành phần hồ sơ trong lúc trợ lý còn đang chờ
# giấy tờ. Checklist của bước chủ hồ sơ hết nghĩa ở đây → phải nói đã sang bước nào.
GUIDED_DOCS_STEP_SWITCHED = {
    "md": (
        "✓ Đã sang **Thành phần hồ sơ**. Từ đây tôi chỉ nhận **giấy cần chứng thực**.\n\n"
        "Công dân đưa nốt giấy tờ → bấm nút dưới ạ."
    ),
    "tts": "Dạ, đã sang bước thành phần hồ sơ. Công dân đưa nốt giấy cần chứng thực, rồi bấm nút bên dưới ạ.",
}

# Thẻ căn cước đã quét ở bước trước: trợ lý KHÔNG chạy pipeline chủ hồ sơ (công dân tự điền)
# nên không có bằng chứng nào nói thẻ đó đưa ra để làm gì. Không đoán — chuyển sang giấy cần
# chứng thực cho công dân NHÌN THẤY và tự quyết; giấu tệp đi mà vẫn đính là tệ nhất.
GUIDED_IDENTITY_MOVED_NOTE = {
    "md": (
        "\n\n"
        "Thẻ **Căn cước** tôi xếp vào **giấy cần chứng thực**. "
        "Không cần chứng thực thì bấm vào mục đó để xoá ạ."
    ),
    "tts": " Thẻ căn cước tôi xếp vào giấy cần chứng thực. Không cần thì công dân xoá ạ.",
}

GUIDED_AUTHORIZATION_ATTACHED = {
    "md": "📎 ✓ Đã đính **giấy ủy quyền**.",
    "tts": "Dạ, tôi đã đính giấy ủy quyền ạ.",
}

GUIDED_AUTHORIZATION_ATTACH_FAILED = {
    "md": (
        "⚠️ Chưa đính được **giấy ủy quyền** ({error}).\n\n"
        "Công dân bấm **Chọn tệp đính kèm** ở dòng giấy ủy quyền ạ."
    ),
    "tts": "Dạ, tôi chưa đính được giấy ủy quyền. Công dân bấm Chọn tệp đính kèm ở dòng đó ạ.",
}

GUIDED_CERTIFY_YES = {
    "md": "✓ Tôi chứng thực cả **thẻ Căn cước** ạ.",
    "tts": "Dạ, tôi chứng thực cả thẻ căn cước ạ.",
}

GUIDED_CERTIFY_NO = {
    "md": "✓ Thẻ **Căn cước** chỉ dùng để điền, **không** đính vào hồ sơ ạ.",
    "tts": "Dạ, thẻ căn cước chỉ dùng để điền thông tin ạ.",
}

# Nhãn nút trong khung chat: ngắn, đọc là hiểu bấm xong đi đâu.
GUIDED_CERTIFY_YES_CTA = "✅ Có, chứng thực luôn"
GUIDED_CERTIFY_NO_CTA = "❌ Không chứng thực thẻ này"
# Đổi ý sau khi đã đính (đã trả lời Có): bỏ thẻ của chủ hồ sơ rồi đính lại, thẻ còn lại tự lên dòng STT 1.
GUIDED_CERTIFY_DROP_CTA = "❌ Bỏ thẻ chủ hồ sơ, đính kèm lại"
GUIDED_OWNER_CTA = "Xong, sang bước đính kèm →"
# Trợ lý gạt sẵn công tắc "bản giấy" — cách đại đa số công dân ra quầy đang chọn. Vẫn nói rõ
# đây là ĐỀ XUẤT và đổi được trong một chạm.
GUIDED_RESULT_PICK = {
    "md": "✓ Đã vào **{result_step}**.\n\nTôi đang chọn **{label}**. Muốn đổi → bấm cách khác ạ.",
    "tts": "Dạ, tôi chọn sẵn {label}. Muốn đổi, công dân bấm cách khác ạ.",
}

# Câu chốt đi kèm MỌI lượt chọn cách nhận kết quả — dùng qua note= của _fmt để bản Mông cũng
# nối đúng khối của nó, không lẫn Việt vào lời đọc Mông.
GUIDED_RESULT_SUBMIT_HINT = {
    "md": "\n\nKiểm tra xong → bấm **{submit_label}** để nộp ạ.",
    "tts": " Kiểm tra xong, công dân bấm {submit_label} ạ.",
}

# Cổng Bộ Y tế (guidedSteps.selfSubmit): dưới ô nhận kết quả còn ô cam đoan + Mã xác nhận — lời cam đoan
# và mã kiểm tra là việc của CHÍNH công dân, trợ lý chỉ nhắc, không tích/gõ hộ.
GUIDED_RESULT_CAPTCHA_HINT = {
    "md": ("\n\nCông dân tích ô **“Tôi chắc chắn rằng các thông tin khai báo trên là đúng sự thật…”**, "
           "nhập **Mã xác nhận** theo chữ trong ảnh bên cạnh (khó đọc thì bấm nút làm mới), "
           "rồi bấm **{submit_label}** để nộp hồ sơ ạ."),
    "tts": " Công dân tích ô cam đoan, nhập mã xác nhận theo chữ trong ảnh, rồi bấm {submit_label} để nộp hồ sơ ạ.",
}

# Nói "lưu và nộp hồ sơ / gửi hồ sơ": nộp không rút lại được → hỏi lại một lần. {label} = tên nút nộp (bỏ biểu tượng).
VOICE_SUBMIT_CONFIRM = {
    "md": "Công dân chắc chắn **nộp hồ sơ** chứ ạ? Nói **Có** hoặc bấm **{label}** để tôi nộp ạ.",
    "tts": "Công dân chắc chắn nộp hồ sơ chứ ạ? Công dân nói Có, hoặc bấm {label} để tôi nộp ạ.",
}
VOICE_SUBMIT_CANCELLED = {
    "md": "Dạ, tôi chưa nộp. Công dân kiểm tra lại, sẵn sàng thì nói hoặc bấm **{label}** ạ.",
    "tts": "Dạ tôi chưa nộp. Công dân kiểm tra lại, sẵn sàng thì nói hoặc bấm {label} ạ.",
}

GUIDED_RESULT_PICKED = {
    "md": "✓ Đã chọn **{label}**.",
    "tts": "Dạ, tôi đã chọn {label} ạ.",
}

# CHỈ dịch vụ bưu chính mới đòi thêm thông tin. Địa chỉ/người nhận là dữ liệu riêng của công
# dân, điền hộ mà sai là kết quả đi lạc chỗ.
GUIDED_RESULT_NEEDS_INPUT = {
    "md": "✓ Đã chọn **{label}**.\n\nCông dân **tự điền** tên, địa chỉ người nhận trên trang ạ.",
    "tts": "Dạ, tôi đã chọn {label}. Công dân tự điền tên và địa chỉ người nhận ạ.",
}

GUIDED_RESULT_MISSING = {
    "md": "✓ Đã chọn **{label}**.\n\nCòn thiếu **{missing_note}**, công dân điền nốt ạ.",
    "tts": "Dạ, tôi đã chọn {label}. Còn thiếu {missing_tts}, công dân điền nốt ạ.",
}

GUIDED_RESULT_FAILED = {
    "md": "⚠️ Tôi chưa gạt được **{label}**. Công dân gạt trên trang → bấm **{submit_label}** ạ.",
    "tts": "Dạ, tôi chưa chọn được {label}. Công dân gạt trên trang, rồi bấm {submit_label} ạ.",
}

# Cổng Bộ Y tế: cách nhận kết quả là ô chọn thả xuống, không phải công tắc. Câu chốt cam đoan/mã đi qua note=.
GUIDED_RESULT_SELECT_FAILED = {
    "md": "⚠️ Tôi chưa chọn được **{label}**. Công dân chọn ở ô **{result_step}** trên trang ạ.",
    "tts": "Dạ, tôi chưa chọn được {label}. Công dân chọn ở ô {result_step} trên trang ạ.",
}

# Cổng Bộ Y tế, "Nhận trực tiếp tại nhà qua bưu điện": cổng mọc hai ô tích (không bắt buộc) — trợ lý không tích
# hộ vì đó là đăng ký dịch vụ bưu chính có phí của công dân.
GUIDED_RESULT_HOME_POSTAL = {
    "md": ("✓ Đã chọn **{label}**.\n\nCông dân tích **Đăng ký nhận kết quả tại nhà** (muốn bưu điện đến lấy hồ "
           "sơ thì tích thêm **Đăng ký nộp hồ sơ tại nhà**). Phí bưu chính trả trực tiếp cho nhân viên bưu điện ạ."),
    "tts": ("Dạ, tôi đã chọn {label}. Công dân tích ô đăng ký nhận kết quả tại nhà. Phí bưu chính trả trực tiếp "
            "cho nhân viên bưu điện ạ."),
}

GUIDED_ATTACH_SPLIT_DONE = {
    "md": (
        "✓ Đã đính **{succeeded}/{total} hồ sơ**.\n\n"
        "- Tab này: bấm nút dưới để sang **{result_step}**\n- Tab khác: "
        "mở từng tab → bấm **Nộp hồ sơ / Gửi hồ sơ**"
    ),
    "tts": (
        "Dạ, tôi đính xong {succeeded} trên {total} hồ sơ. Hồ sơ này, công dân bấm nút bên dưới. "
        "Hồ sơ khác, công dân mở ra rồi bấm Nộp ạ."
    ),
}

GUIDED_ATTACH_CTA = "Xong, sang bước nhận kết quả →"
GUIDED_SUBMIT_CTA = "📨 Gửi hồ sơ"

# ── Tư pháp luồng mới: trang nộp MỘT TRANG của Cổng DVC quốc gia (chat/tu_phap_moi.py) ──
# Form, thành phần hồ sơ và hình thức nhận kết quả nằm cùng một trang: không có câu "chuyển
# sang bước…"; nút trong khung chat đặt đúng tên nút/ô trên trang để công dân đối chiếu.
TPM_ATTACH_CTA = "📎 Đính kèm thành phần hồ sơ"
TPM_RESULT_CTA = "📮 Chọn hình thức nhận kết quả"
TPM_SUBMIT_CTA = "💾 Lưu và nộp hồ sơ"

# Extension trên máy quầy chưa có engine cho trang mới — dẫn vào là kẹt ở trang không điền được.
TPM_UPDATE_REQUIRED = {
    "md": (
        "⚠️ Cổng đã đổi **mẫu mới** cho **{procedure}**, Trợ lý bản này chưa hỗ trợ.\n\n"
        "Cán bộ cập nhật Trợ lý rồi mở lại ạ. Trong lúc chờ, công dân có thể chọn thủ tục khác."
    ),
    "tts": "Dạ, cổng đã đổi mẫu mới, tôi chưa làm được thủ tục này. Nhờ cán bộ cập nhật trợ lý ạ.",
}

# Câu đuôi sau báo cáo điền (note= của FILL_REPORT_REVIEW): planner đính kèm chạy nền ngay lúc này.
TPM_FILL_NEXT = {
    "md": "\n\nTôi đang xếp sẵn giấy tờ. Rà xong → bấm **Đính kèm thành phần hồ sơ** ạ.",
    "tts": " Xem xong, công dân bấm Đính kèm thành phần hồ sơ ạ.",
}

TPM_ATTACH_WAIT_PLAN = {
    "md": "Tôi đang xếp giấy tờ, xong là đính ngay, chờ chút ạ…",
    "tts": "Dạ, công dân chờ tôi chút ạ.",
}

TPM_ATTACH_DONE = {
    "md": "✓ Đã đính **{attached} tệp**.\n\nCông dân rà lại → bấm **Chọn hình thức nhận kết quả** ạ.",
    "tts": "Dạ, tôi đính kèm xong. Công dân xem lại, rồi bấm Chọn hình thức nhận kết quả ạ.",
}

TPM_ATTACH_ALL_EXIST = {
    "md": "✓ Các tệp đã có sẵn, tôi không đính trùng.\n\nCông dân bấm **Chọn hình thức nhận kết quả** ạ.",
    "tts": "Dạ, tệp đã có đủ. Công dân bấm Chọn hình thức nhận kết quả ạ.",
}

TPM_ATTACH_DONE_WITH_ERRORS = {
    "md": (
        "⚠️ Đính được **{attached} tệp**, còn lỗi:\n\n"
        "{error_list}\n\n"
        "Bấm **Đính kèm lại** để thử lần nữa, hoặc **Điều chỉnh giấy tờ** nếu tệp chưa đúng ạ."
    ),
    "tts": "Dạ, còn vài tệp lỗi. Công dân bấm Đính kèm lại, hoặc Điều chỉnh giấy tờ ạ.",
}

TPM_ATTACH_NONE = {
    "md": (
        "⚠️ Chưa đính được tệp nào{error_note}.\n\n"
        "Bấm **Đính kèm lại** để thử lần nữa, hoặc **Điều chỉnh giấy tờ** nếu tệp chưa đúng ạ."
    ),
    "tts": "Dạ, tôi chưa đính được. Công dân bấm Đính kèm lại, hoặc Điều chỉnh giấy tờ ạ.",
}

TPM_RESULT_PICK = {
    "md": "Tôi đang chọn **{label}**. Muốn đổi → bấm cách khác ạ.",
    "tts": "Dạ, tôi chọn sẵn {label}. Muốn đổi, công dân bấm cách khác ạ.",
}

# Câu chốt đi kèm mọi lượt chọn cách nhận (note=).
TPM_SUBMIT_HINT = {
    "md": "\n\nKiểm tra xong → bấm **Lưu và nộp hồ sơ** ạ.",
    "tts": " Kiểm tra xong, công dân bấm Lưu và nộp hồ sơ ạ.",
}
# Trang một trang, tài khoản phường tắt đính kèm (registry.ATTACH_OFF_BY_WARD / ASSISTANT_ATTACH_OFF_WARDS): điền xong
# không tự đính — cán bộ tự đính ở bảng Thành phần hồ sơ trên trang.
TPM_ATTACH_OFF_NOTE = {
    "md": ("\n\n📎 Thủ tục này đơn vị **tự đính kèm giấy tờ**: cán bộ đính kèm ở bảng **Thành phần hồ sơ** trên trang, "
           "kiểm tra xong bấm **Lưu và nộp hồ sơ** ạ."),
    "tts": (" Thủ tục này đơn vị tự đính kèm giấy tờ, cán bộ đính kèm ở bảng thành phần hồ sơ trên trang, kiểm tra xong "
            "bấm Lưu và nộp hồ sơ ạ."),
}

# Bưu điện trên trang một trang: FE điền khối người nhận theo NGƯỜI YÊU CẦU trên tờ khai.
TPM_RESULT_RECIPIENT_FILLED = {
    "md": ("✓ Đã chọn **{label}**.\n\nTôi đã điền **{filled_note}** của người nhận theo người yêu cầu "
           "trên tờ khai, công dân kiểm tra lại ạ."),
    "tts": "Dạ, tôi đã chọn {label} và điền thông tin người nhận theo người yêu cầu trên tờ khai. "
           "Công dân kiểm tra lại ạ.",
}

TPM_RESULT_RECIPIENT_PARTIAL = {
    "md": ("✓ Đã chọn **{label}**.\n\nTôi đã điền **{filled_note}** theo người yêu cầu trên tờ khai. "
           "Còn thiếu **{missing_note}**, công dân điền nốt ạ."),
    "tts": "Dạ, tôi đã chọn {label} và điền thông tin người nhận theo tờ khai. "
           "Còn thiếu {missing_tts}, công dân điền nốt ạ.",
}

TPM_RESULT_FAILED = {
    "md": (
        "⚠️ Tôi chưa chọn được **{label}**. "
        "Công dân chọn ở ô **Hình thức nhận kết quả** → bấm **Lưu và nộp hồ sơ** ạ."
    ),
    "tts": "Dạ, tôi chưa chọn được {label}. Công dân chọn trên trang, rồi bấm Lưu và nộp hồ sơ ạ.",
}

# Ô thiếu do FE đọc THẲNG trên trang (ô bắt buộc của form + khối nhận kết quả qua bưu điện).
TPM_SUBMIT_MISSING = {
    "md": (
        "⚠️ Chưa nộp, còn thiếu: **{missing_note}** (đã tô đỏ).\n\n"
        "Công dân điền nốt → bấm lại **Lưu và nộp hồ sơ** ạ."
    ),
    "tts": "Dạ, còn thiếu {missing_tts}. Công dân điền ô tô đỏ, rồi bấm lại Lưu và nộp hồ sơ ạ.",
}

TPM_SUBMIT_BLOCKED = {
    "md": "⚠️ Trang báo: *{portal_message}*\n\nCông dân xử lý xong → bấm lại **Lưu và nộp hồ sơ** ạ.",
    "tts": "Dạ, trang báo: {portal_message}. Công dân sửa xong, rồi bấm lại Lưu và nộp hồ sơ ạ.",
}

TPM_SUBMIT_STUCK = {
    "md": "⚠️ Tôi chưa bấm được **Lưu và nộp hồ sơ**. Công dân bấm nút đó ở cuối trang ạ.",
    "tts": "Dạ, công dân bấm nút Lưu và nộp hồ sơ ở cuối trang ạ.",
}

# ── Luồng TỰ ĐỘNG (tu_phap_moi.auto_flow): điền xong tự đính kèm, xong hiện luôn nút nộp ──
# Câu đuôi sau báo cáo điền (note= của FILL_REPORT_REVIEW). TTS ngắn: câu "đính xong" về ngay sau.
TPM_AUTO_ATTACH_WAIT = {
    "md": "\n\nChuẩn bị xong tôi đính kèm ngay ạ…",
    "tts": " Chuẩn bị xong tôi đính kèm ngay ạ.",
}

TPM_AUTO_ATTACH_DONE = {
    "md": "✓ Đã đính **{attached} tệp**.",
    "tts": "Dạ, tôi đính kèm xong.",
}

TPM_AUTO_ALL_EXIST = {
    "md": "✓ Các tệp đã có sẵn, tôi không đính trùng.",
    "tts": "Dạ, tệp đã có đủ.",
}

# Cổng chọn sẵn một cách nhận kết quả; {label} = cách mặc định khai trong registry thủ tục.
TPM_AUTO_RESULT_DEFAULT = {
    "md": (
        "\n\n"
        "Hình thức nhận kết quả đang để mặc định **{label}**; "
        "công dân muốn đổi thì bấm **Chọn hình thức nhận kết quả** rồi chọn hình thức tương ứng ạ. "
        "Rà xong → bấm **Lưu và nộp hồ sơ** ạ."
    ),
    "tts": (
        " Hình thức nhận kết quả đang để mặc định {label}; "
        "công dân muốn đổi thì bấm chọn hình thức nhận kết quả rồi chọn hình thức tương ứng ạ. "
        "Rà xong, công dân bấm Lưu và nộp hồ sơ ạ."
    ),
}

TPM_DONE_REMIND = {
    "md": "Công dân bấm nút dưới để đi tiếp ạ.",
    "tts": "Dạ, công dân bấm nút bên dưới ạ.",
}

# ── Trang nộp một trang, luồng bản 2 (extension khai supportsFlowV2; chế độ Mông chỉ ở thủ tục khai HMONG_LABELS) ──
# Mỗi khung một việc: nhận tệp → thẻ tiến trình 3 bước → kết quả điền → kết quả đính kèm → kết luận. Nút đi tiếp
# (chọn hình thức nhận kết quả, nộp) chỉ hiện khi tờ khai đủ ô bắt buộc.
FLOW2_STEPS = ("Bóc tách thông tin từ giấy tờ", "Điền tờ khai", "Đính kèm giấy tờ")
FLOW2_DOCS_RECEIVED = {
    "md": "✓ Đã nhận **{files_count} tệp**.\n\nTôi đang đọc giấy tờ để điền tờ khai và đính kèm, công dân chờ chút ạ…",
    "tts": "Dạ tôi đã nhận giấy tờ. Tôi đang đọc để điền tờ khai và đính kèm, công dân chờ chút ạ.",
}
FLOW2_REFILL = {
    "md": "Tôi đang đọc lại giấy tờ để điền lại tờ khai, công dân chờ chút ạ…",
    "tts": "Dạ tôi đang đọc lại giấy tờ để điền lại tờ khai, công dân chờ chút ạ.",
}
FLOW2_FILL_RESULT = {
    "md": "🟩 Tôi đã điền **{filled} ô** vào tờ khai.{default_md}{not_found_md}",
    "tts": "Dạ tôi đã điền {filled} ô vào tờ khai.{default_tts}",
}
FLOW2_FILL_DEFAULT = {
    "md": "\n\n🟨 **{count} ô** tôi điền mặc định (viền vàng), công dân kiểm tra lại giúp tôi ạ.",
    "tts": " Có {count} ô tôi điền mặc định, công dân kiểm tra lại giúp tôi ạ.",
}
FLOW2_FILL_NOT_FOUND = "\n\n⚠️ **{count} ô** chưa khớp được trên tờ khai: {labels}."
FLOW2_ATTACH_RESULT = {
    "md": "📎 Tôi đã đính kèm **{attached} tệp**:\n\n{plan_list}\n\nCông dân rà soát lại các tệp đã đính trên trang ạ.",
    "tts": "Dạ tôi đã đính kèm xong. Công dân rà soát lại các tệp đã đính trên trang ạ.",
}
FLOW2_ATTACH_ALL_EXIST = {
    "md": "📎 Các tệp đã có sẵn trên trang, tôi không đính trùng ạ.",
    "tts": "Dạ các tệp đã có sẵn trên trang, tôi không đính trùng ạ.",
}
FLOW2_ATTACH_ERRORS = {
    "md": "⚠️ Tôi đính được **{attached} tệp**, còn lỗi:\n\n{error_list}\n\nCông dân bấm **Đính kèm lại** để thử lần nữa ạ.",
    "tts": "Dạ còn tệp đính chưa được. Công dân bấm Đính kèm lại để tôi thử lần nữa ạ.",
}
FLOW2_NEED_REQUIRED = {
    "md": ("🟥 **{required} ô bắt buộc** · 🟧 **{optional} ô không bắt buộc** còn trống.\n\nTờ khai còn **{required} ô "
           "bắt buộc** chưa có thông tin. Công dân có thể tự điền thẳng vào tờ khai, hoặc bấm **Bổ sung các thông tin "
           "còn thiếu** để tôi hỏi và điền lần lượt từng ô cho đầy đủ ạ."),
    "tts": (" Tờ khai còn {required} ô bắt buộc chưa có thông tin. Công dân có thể tự điền thẳng vào tờ khai, hoặc bấm "
            "Bổ sung các thông tin còn thiếu để tôi hỏi và điền lần lượt từng ô ạ."),
}
FLOW2_NEED_REQUIRED_ONLY = {
    "md": ("🟥 **{required} ô bắt buộc** còn trống.\n\nTờ khai còn **{required} ô bắt buộc** chưa có thông tin. Công dân "
           "có thể tự điền thẳng vào tờ khai, hoặc bấm **Bổ sung các thông tin còn thiếu** để tôi hỏi và điền lần lượt "
           "từng ô cho đầy đủ ạ."),
    "tts": FLOW2_NEED_REQUIRED["tts"],
}
FLOW2_OPTIONAL_ONLY = {
    "md": ("✓ Tờ khai đã đủ các ô bắt buộc, còn **{optional} ô không bắt buộc** để trống.\n\nCông dân muốn bổ sung thì "
           "bấm **Bổ sung các thông tin còn thiếu**; không thì bấm **Chọn hình thức nhận kết quả** để đổi cách nhận "
           "kết quả, hoặc **Lưu và nộp hồ sơ** ạ."),
    "tts": (" Tờ khai đã đủ các ô bắt buộc, còn {optional} ô không bắt buộc để trống. Công dân muốn bổ sung thì bấm Bổ "
            "sung các thông tin còn thiếu, không thì chọn hình thức nhận kết quả hoặc bấm Lưu và nộp hồ sơ ạ."),
}
# {done}: "điền và đính kèm đủ" | "điền đủ" (đính kèm còn lỗi thì không khẳng định đã đính đủ).
FLOW2_READY = {
    "md": ("✓ Công dân đã {done} các thông tin bắt buộc.\n\nHình thức nhận kết quả đang để **{label}**. Công dân bấm "
           "**Chọn hình thức nhận kết quả** để đổi, hoặc bấm **Lưu và nộp hồ sơ** để nộp luôn ạ."),
    "tts": (" Công dân đã {done} các thông tin bắt buộc. Hình thức nhận kết quả đang để {label}. Công dân bấm Chọn "
            "hình thức nhận kết quả để đổi, hoặc bấm Lưu và nộp hồ sơ để nộp luôn ạ."),
}
FLOW2_READY_NO_DEFAULT = {
    "md": ("✓ Công dân đã {done} các thông tin bắt buộc.\n\nCông dân bấm **Chọn hình thức nhận kết quả** rồi **Lưu và "
           "nộp hồ sơ** ạ."),
    "tts": " Công dân đã {done} các thông tin bắt buộc. Công dân bấm Chọn hình thức nhận kết quả rồi Lưu và nộp hồ sơ ạ.",
}
FLOW2_DONE_ATTACHED = "điền và đính kèm đủ"
FLOW2_DONE_FILLED = "điền đủ"
# ── Cổng Bộ VHTTDL (form liz, một trang, chat/tu_phap_moi.py): chặng cuối Tiếp tục → tích cam kết → hỏi bưu điện →
# nộp. Luồng này tắt ở chế độ Mông nên chỉ có bản tiếng Việt. ──
LIZ_NEXT_CTA = "➡️ Tiếp tục"
LIZ_OPTIONAL_ONLY = {
    "md": ("✓ Tờ khai đã đủ các ô bắt buộc, còn **{optional} ô không bắt buộc** để trống.\n\nCông dân muốn bổ sung thì "
           "bấm **Bổ sung các thông tin còn thiếu**; không thì bấm **Tiếp tục** ạ."),
    "tts": (" Tờ khai đã đủ các ô bắt buộc, còn {optional} ô không bắt buộc để trống. Công dân muốn bổ sung thì bấm Bổ "
            "sung các thông tin còn thiếu, không thì bấm Tiếp tục ạ."),
}
LIZ_READY = {
    "md": "✓ Công dân đã {done} các thông tin bắt buộc.\n\nCông dân bấm **Tiếp tục** để sang bước nộp hồ sơ ạ.",
    "tts": " Công dân đã {done} các thông tin bắt buộc. Công dân bấm Tiếp tục để sang bước nộp hồ sơ ạ.",
}
LIZ_READY_SUBMIT = {
    "md": "✓ Đã đủ thông tin người nhận.\n\nCông dân kiểm tra lại rồi bấm **Lưu và nộp hồ sơ** ạ.",
    "tts": " Đã đủ thông tin người nhận. Công dân kiểm tra lại rồi bấm Lưu và nộp hồ sơ ạ.",
}
LIZ_RESULT_ASK = {
    "md": ("✓ Tôi tích ô **Tôi cam kết chịu trách nhiệm trước pháp luật…** trên trang.\n\nCông dân có muốn **nhận kết "
           "quả bản giấy tại nhà qua bưu điện (VNPost)** không ạ? Tôi đang để nhận tại bộ phận một cửa; muốn qua bưu "
           "điện thì bấm thẻ 📮 bên dưới. Xong bấm **Lưu và nộp hồ sơ** ạ."),
    "tts": ("Dạ tôi tích ô cam kết trên trang. Công dân có muốn nhận kết quả bản giấy tại nhà qua bưu điện không ạ? "
            "Muốn qua bưu điện thì bấm thẻ bưu điện bên dưới, xong bấm Lưu và nộp hồ sơ ạ."),
}
LIZ_COMMIT_FAILED = {
    "md": ("✓ Đã chọn **{label}**.\n\n⚠️ Tôi chưa tích được ô **Tôi cam kết chịu trách nhiệm trước pháp luật…** — công "
           "dân tích giúp ô đó trên trang (nút nộp của cổng chỉ mở sau khi tích) rồi bấm **Lưu và nộp hồ sơ** ạ."),
    "tts": ("Dạ tôi đã chọn {label} nhưng chưa tích được ô cam kết. Công dân tích giúp ô cam kết trên trang rồi bấm Lưu "
            "và nộp hồ sơ ạ."),
}
# Ô cam kết cổng liz (extension khai supportsLizCommitSelf): điền + đính xong, trợ lý dặn cần tích ô cam kết + nút cam
# "Tích ô cam kết" (bấm thì trợ lý tích ô trên trang; công dân tự tích trên trang cũng được, extension báo lại) → câu nhấn
# Lưu và nộp hồ sơ + nút cam nộp. {commit} = nhãn ô cam kết nguyên văn (registry lizFlow.commitLabel).
LIZ_COMMIT_CHIP = "☑️ Tích ô cam kết"
_LIZ_COMMIT_HOW_MD = ("Để nộp hồ sơ cần tích ô **{commit}** ở cuối trang. Công dân bấm nút **Tích ô cam kết** bên dưới để "
                      "tôi tích giúp ạ.")
_LIZ_COMMIT_HOW_TTS = "Để nộp hồ sơ cần tích ô cam kết ở cuối trang, công dân bấm nút Tích ô cam kết để tôi tích giúp ạ."
LIZ_COMMIT_ASK = {
    "md": "✓ Công dân đã {done} các thông tin bắt buộc.\n\n" + _LIZ_COMMIT_HOW_MD,
    "tts": " Công dân đã {done} các thông tin bắt buộc. " + _LIZ_COMMIT_HOW_TTS,
}
LIZ_COMMIT_OPTIONAL_ONLY = {
    "md": ("✓ Tờ khai đã đủ các ô bắt buộc, còn **{optional} ô không bắt buộc** để trống; công dân muốn bổ sung thì bấm "
           "**Bổ sung các thông tin còn thiếu**.\n\n" + _LIZ_COMMIT_HOW_MD),
    "tts": " Tờ khai đã đủ các ô bắt buộc, còn {optional} ô không bắt buộc để trống. " + _LIZ_COMMIT_HOW_TTS,
}
# Đuôi câu "còn ô bắt buộc trống" (FLOW2_NEED_REQUIRED) của cổng liz: dặn tích ô cam kết luôn, không đợi đủ ô.
LIZ_COMMIT_ALSO = {
    "md": "\n\n" + _LIZ_COMMIT_HOW_MD,
    "tts": " " + _LIZ_COMMIT_HOW_TTS,
}
LIZ_COMMIT_REMIND = {
    "md": _LIZ_COMMIT_HOW_MD,
    "tts": "Dạ " + _LIZ_COMMIT_HOW_TTS[0].lower() + _LIZ_COMMIT_HOW_TTS[1:],
}
# Ô cam kết đã được tích (trợ lý tích hoặc công dân tự tích): chỉ còn nút nộp. {required_note}: tờ khai còn ô bắt buộc trống.
LIZ_COMMIT_OK = {
    "md": "✓ Đã tích ô cam kết.\n\nCông dân nhấn **Lưu và nộp hồ sơ** để nộp hồ sơ ạ.{required_note}",
    "tts": "Dạ đã tích ô cam kết. Công dân nhấn Lưu và nộp hồ sơ để nộp hồ sơ ạ.",
}
LIZ_COMMIT_REQUIRED_NOTE = "\n\n⚠️ Tờ khai còn **{required} ô bắt buộc** trống (tô đỏ) — công dân điền nốt trước khi nộp ạ."
# Tích xong ô cam kết → hỏi ô "Đề nghị nhận kết quả bản giấy tại nhà qua Bưu chính công ích (VNPost)" (user 13/11/2026).
# Không → nhấn Lưu và nộp hồ sơ; Có → trợ lý tích ô VNPost, công dân điền khối người nhận + chọn cách thanh toán lệ phí.
LIZ_POSTAL_LABEL = "Đề nghị nhận kết quả bản giấy tại nhà qua Bưu chính công ích (VNPost)"
LIZ_POSTAL_YES_CHIP = "📮 Có, nhận qua bưu điện"
LIZ_POSTAL_NO_CHIP = "🏢 Không, không nhận qua bưu điện"
_LIZ_POSTAL_Q_MD = ("Công dân có **" + LIZ_POSTAL_LABEL + "** không ạ? Có thì tôi tích ô đó trên trang; không thì công "
                    "dân nộp hồ sơ luôn.")
_LIZ_POSTAL_Q_TTS = "Công dân có đề nghị nhận kết quả bản giấy tại nhà qua bưu điện không ạ?"
LIZ_POSTAL_ASK = {
    "md": "✓ Đã tích ô cam kết.\n\n" + _LIZ_POSTAL_Q_MD + "{required_note}",
    "tts": "Dạ đã tích ô cam kết. " + _LIZ_POSTAL_Q_TTS,
}
LIZ_POSTAL_READY_ASK = {
    "md": "✓ Công dân đã {done} các thông tin bắt buộc và đã tích ô cam kết.\n\n" + _LIZ_POSTAL_Q_MD,
    "tts": " Công dân đã {done} các thông tin bắt buộc và đã tích ô cam kết. " + _LIZ_POSTAL_Q_TTS,
}
LIZ_COMMIT_NOT_FOUND_POSTAL = {
    "md": "Tôi chưa tìm thấy ô cam kết trên trang. Công dân tự tích ô **{commit}** ở cuối trang.\n\n" + _LIZ_POSTAL_Q_MD,
    "tts": "Dạ tôi chưa tìm thấy ô cam kết. Công dân tự tích ô cam kết ở cuối trang. " + _LIZ_POSTAL_Q_TTS,
}
LIZ_POSTAL_REASK = {
    "md": _LIZ_POSTAL_Q_MD + " Công dân bấm một trong hai nút bên dưới ạ.",
    "tts": "Dạ " + _LIZ_POSTAL_Q_TTS[0].lower() + _LIZ_POSTAL_Q_TTS[1:] + " Công dân bấm Có hoặc Không ạ.",
}
LIZ_POSTAL_NO = {
    "md": "✓ Không nhận kết quả qua bưu điện.\n\nCông dân nhấn **Lưu và nộp hồ sơ** để nộp hồ sơ ạ.{required_note}",
    "tts": "Dạ không nhận qua bưu điện. Công dân nhấn Lưu và nộp hồ sơ để nộp hồ sơ ạ.",
}
_LIZ_POSTAL_PAY_MD = ("chọn cách **Thanh toán lệ phí khi hồ sơ được giải quyết** (Nộp tại nơi nộp hồ sơ, Sử dụng dịch vụ "
                      "bưu chính công ích hoặc Thanh toán trực tuyến), xong nhấn **Lưu và nộp hồ sơ** ạ.")
LIZ_POSTAL_YES = {
    "md": ("✓ Tôi đã tích ô **" + LIZ_POSTAL_LABEL + "**.\n\nCông dân điền phần thông tin người nhận: **{missing}**, rồi "
           + _LIZ_POSTAL_PAY_MD),
    "tts": ("Dạ tôi đã tích ô nhận kết quả qua bưu điện. Công dân điền thông tin người nhận: {missing}, rồi chọn cách "
            "thanh toán lệ phí, xong nhấn Lưu và nộp hồ sơ ạ."),
}
# Tích ô VNPost xong trợ lý mở vòng hỏi từng ô còn trống (như "Bổ sung các thông tin còn thiếu"): câu mở đầu vòng.
LIZ_POSTAL_YES_ASK = {
    "md": ("✓ Tôi đã tích ô **" + LIZ_POSTAL_LABEL + "**.\n\nTôi hỏi lần lượt thông tin người nhận còn trống, công dân "
           "nói hoặc gõ giúp tôi (vd *tên người nhận: Nguyễn Văn A*). Ô nào không có thì nói **bỏ qua**. Trước khi nộp "
           "công dân chọn cách **Thanh toán lệ phí khi hồ sơ được giải quyết** trên trang ạ."),
    "tts": ("Dạ tôi đã tích ô nhận kết quả qua bưu điện. Tôi hỏi lần lượt thông tin người nhận, công dân nói hoặc gõ "
            "giúp tôi ạ. "),
}
# Hỏi xong ô người nhận, tờ khai đủ ô bắt buộc: nhắc chọn cách thanh toán lệ phí rồi nộp.
LIZ_POSTAL_READY_SUBMIT = {
    "md": ("✓ Công dân đã {done} các thông tin bắt buộc, đã tích ô cam kết và ô nhận kết quả qua bưu điện.\n\nCông dân "
           + _LIZ_POSTAL_PAY_MD),
    "tts": (" Công dân đã {done} các thông tin bắt buộc. Công dân chọn cách thanh toán lệ phí rồi nhấn Lưu và nộp hồ "
            "sơ ạ."),
}
# Bản extension cũ tự điền khối người nhận theo người nộp → không còn ô trống để kể tên.
LIZ_POSTAL_YES_FILLED = {
    "md": ("✓ Tôi đã tích ô **" + LIZ_POSTAL_LABEL + "**.\n\nCông dân kiểm tra phần thông tin người nhận (tên, số điện "
           "thoại, địa chỉ, đơn vị hành chính), rồi " + _LIZ_POSTAL_PAY_MD),
    "tts": ("Dạ tôi đã tích ô nhận kết quả qua bưu điện. Công dân kiểm tra thông tin người nhận, rồi chọn cách thanh "
            "toán lệ phí, xong nhấn Lưu và nộp hồ sơ ạ."),
}
LIZ_POSTAL_RECIPIENT_DEFAULT = "Tên người nhận, Số điện thoại người nhận, Địa chỉ người nhận, Đơn vị hành chính"
LIZ_POSTAL_FAILED = {
    "md": ("⚠️ Tôi chưa tích được ô **" + LIZ_POSTAL_LABEL + "**. Công dân tự tích ô đó trên trang, điền phần thông tin "
           "người nhận (" + LIZ_POSTAL_RECIPIENT_DEFAULT + "), rồi " + _LIZ_POSTAL_PAY_MD),
    "tts": ("Dạ tôi chưa tích được ô nhận kết quả qua bưu điện. Công dân tự tích ô đó trên trang, điền thông tin người "
            "nhận, chọn cách thanh toán lệ phí rồi nhấn Lưu và nộp hồ sơ ạ."),
}
LIZ_POSTAL_UNTICK_FAILED = {
    "md": ("⚠️ Tôi chưa bỏ tích được ô **" + LIZ_POSTAL_LABEL + "**. Công dân bỏ tích ô đó trên trang rồi nhấn **Lưu và "
           "nộp hồ sơ** ạ."),
    "tts": ("Dạ tôi chưa bỏ tích được ô nhận kết quả qua bưu điện. Công dân bỏ tích ô đó trên trang rồi nhấn Lưu và nộp "
            "hồ sơ ạ."),
}
LIZ_COMMIT_READY_SUBMIT = {
    "md": ("✓ Công dân đã {done} các thông tin bắt buộc và đã tích ô cam kết.\n\nCông dân nhấn **Lưu và nộp hồ sơ** để "
           "nộp hồ sơ ạ."),
    "tts": (" Công dân đã {done} các thông tin bắt buộc và đã tích ô cam kết. Công dân nhấn Lưu và nộp hồ sơ để nộp hồ "
            "sơ ạ."),
}
LIZ_COMMIT_NOT_TICKED = {
    "md": "⚠️ Ô **{commit}** chưa được tích.\n\nCông dân bấm nút **Tích ô cam kết** bên dưới để tôi tích giúp ạ.",
    "tts": "Dạ ô cam kết chưa được tích. Công dân bấm nút Tích ô cam kết để tôi tích giúp ạ.",
}
LIZ_COMMIT_TICK_FAILED = {
    "md": ("⚠️ Tôi chưa tích được ô **{commit}**. Công dân tích giúp ô đó ở cuối trang, hoặc bấm lại **Tích ô cam kết** "
           "ạ."),
    "tts": "Dạ tôi chưa tích được ô cam kết. Công dân tích giúp ô đó ở cuối trang, hoặc bấm lại nút Tích ô cam kết ạ.",
}
LIZ_COMMIT_UNTICKED = {
    "md": ("⚠️ Ô **{commit}** vừa bị bỏ tích. Nút **Lưu và nộp hồ sơ** của cổng chỉ mở khi ô này được tích — công dân bấm "
           "**Tích ô cam kết** để tôi tích lại ạ."),
    "tts": "Dạ ô cam kết vừa bị bỏ tích. Công dân bấm nút Tích ô cam kết để tôi tích lại thì mới nộp được ạ.",
}
LIZ_COMMIT_NOT_FOUND = {
    "md": ("Tôi chưa tìm thấy ô cam kết trên trang. Công dân tự tích ô **{commit}** ở cuối trang rồi nhấn **Lưu và nộp hồ "
           "sơ** ạ."),
    "tts": "Dạ tôi chưa tìm thấy ô cam kết. Công dân tự tích ô cam kết ở cuối trang rồi nhấn Lưu và nộp hồ sơ ạ.",
}
LIZ_SUBMIT_NEED_COMMIT = {
    "md": ("⚠️ Chưa nộp: ô **{commit}** chưa được tích.\n\nCông dân bấm nút **Tích ô cam kết** bên dưới để tôi tích giúp, "
           "rồi nhấn lại **Lưu và nộp hồ sơ** ạ."),
    "tts": "Dạ chưa nộp được vì ô cam kết chưa được tích. Công dân bấm nút Tích ô cam kết để tôi tích giúp ạ.",
}
# Hỏi xong vòng bổ sung mà vẫn còn ô bắt buộc trống: chưa có nút đi tiếp.
FLOW2_REVIEW_MISSING = {
    "md": ("{lead_md}Tờ khai còn **{required} ô bắt buộc** công dân cần điền. Công dân điền thẳng vào tờ khai, hoặc bấm "
           "**Bổ sung các thông tin còn thiếu** để tôi hỏi lại các ô đó ạ."),
    "tts": ("{lead_tts}Tờ khai còn {required} ô bắt buộc công dân cần điền. Công dân điền thẳng vào tờ khai, hoặc bấm "
            "Bổ sung các thông tin còn thiếu để tôi hỏi lại ạ."),
}
# ── Tư pháp form cũ (tờ khai eForm, profile "tu-phap"), luồng bản 2: hai thẻ tiến trình (điền; đính kèm) vì giữa
# hai chặng là Xem trước → Xác nhận trên cổng ──
FLOW2_FILL_STEPS = ("Bóc tách thông tin từ giấy tờ", "Điền tờ khai")
FLOW2_ATTACH_STEPS = ("Xếp giấy tờ vào thành phần hồ sơ", "Đính kèm giấy tờ")
# Sang Kê khai, điền tờ khai bằng giấy tờ đã nhận ở bước chủ hồ sơ (không nhận tệp mới).
FLOW2_MAIN_FORM = {
    "md": "✓ Đã sang **Kê khai thông tin**.\n\nTôi đang đọc giấy tờ để điền tờ khai, công dân chờ chút ạ…",
    "tts": "Dạ đã sang bước kê khai thông tin. Tôi đang đọc giấy tờ để điền tờ khai, công dân chờ chút ạ.",
}
FLOW2_DOCS_RECEIVED_FILL = {
    "md": "✓ Đã nhận **{files_count} tệp**.\n\nTôi đang đọc giấy tờ để điền tờ khai, công dân chờ chút ạ…",
    "tts": "Dạ tôi đã nhận giấy tờ. Tôi đang đọc để điền tờ khai, công dân chờ chút ạ.",
}
# Tờ khai đủ ô bắt buộc → bước kế tiếp là Xem trước (cổng chặn Xem trước khi còn ô bắt buộc trống).
FLOW2_PREVIEW_READY = {
    "md": ("✓ Tờ khai đã đủ các ô bắt buộc{optional_md}.\n\n{optional_hint_md}Công dân rà lại rồi bấm **Xem trước tờ "
           "khai** để tôi mở bản xem trước và xác nhận ạ."),
    "tts": (" Tờ khai đã đủ các ô bắt buộc{optional_tts}. {optional_hint_tts}Công dân rà lại rồi bấm Xem trước tờ khai "
            "để tôi mở bản xem trước và xác nhận ạ."),
}
FLOW2_OPTIONAL_LEFT = ", còn **{optional} ô không bắt buộc** để trống"
FLOW2_OPTIONAL_LEFT_TTS = ", còn {optional} ô không bắt buộc để trống"
FLOW2_OPTIONAL_HINT = {
    "md": "Công dân cần bổ sung thông tin còn thiếu thì bấm **Bổ sung các thông tin còn thiếu** để tôi hỏi từng ô. ",
    "tts": "Công dân cần bổ sung thông tin còn thiếu thì bấm Bổ sung các thông tin còn thiếu để tôi hỏi từng ô. ",
}
# ── Cổng liên thông (form Angular, chat/lien_thong.py): 6 bước, mỗi bước có nút + lệnh nói "bước tiếp theo".
# Chỉ bản tiếng Việt: luồng tắt ở chế độ Mông. ──
LT_STEP_NAMES = {2: "Kê khai", 3: "Xem lại các tờ khai chi tiết", 4: "Đính kèm thành phần hồ sơ",
                 5: "Lựa chọn hình thức nhận kết quả"}
LT_AGENCY_CHIP = "▶ Sang bước Kê khai"
LT_REVIEW_CHIP = "📄 Xem lại tờ khai ▶"
LT_ATTACH_CHIP = "📎 Sang bước đính kèm ▶"
LT_RESULT_CHIP = "📬 Chọn cách nhận kết quả ▶"
LT_BACK_CHIP = "✏️ Quay lại sửa tờ khai"
LT_RETRY_CHIP = "🔁 Thử chuyển bước lại"
LT_SUBMIT_CHIP = "📨 Nộp hồ sơ"
# Liên thông khai tử, bước 1: ô "Đối tượng hưởng trợ cấp mai táng phí" quyết định khối mai táng phí + cơ quan giải quyết.
LT_KT_AGENCY_ASK = {
    "md": ("Trước khi chọn cơ quan thực hiện, công dân cho tôi biết **người mất thuộc đối tượng hưởng trợ cấp mai táng "
           "phí nào** ạ? Công dân bấm một nút bên dưới hoặc nói tên đối tượng."),
    "tts": "Công dân cho tôi biết người mất thuộc đối tượng hưởng trợ cấp mai táng phí nào ạ?",
}

LT_AGENCY_FILLING = {
    "md": ("Tôi đang chọn **cơ quan thực hiện** theo nơi ở **{ward}, {province}**. Công dân rà lại rồi bấm "
           "**Sang bước Kê khai** hoặc nói **“bước tiếp theo”** ạ."),
    "tts": ("Tôi đang chọn cơ quan thực hiện cho công dân. Công dân rà lại rồi bấm Sang bước Kê khai, hoặc nói bước "
            "tiếp theo ạ."),
}
LT_MOVING = {
    "md": "Dạ tôi chuyển sang bước **{step}** ạ.",
    "tts": "Dạ tôi chuyển sang bước {step} ạ.",
}
LT_MOVING_BACK = {
    "md": "Dạ tôi quay lại bước **Kê khai** để công dân sửa tờ khai ạ.",
    "tts": "Dạ tôi quay lại bước Kê khai để công dân sửa tờ khai ạ.",
}
# Đủ ô bắt buộc ở Kê khai (cùng khoá với FLOW2_PREVIEW_READY: field_review._ready dùng chung bộ tham số).
LT_FILL_READY = {
    "md": ("✓ Tờ khai đã đủ các ô bắt buộc{optional_md}.\n\n{optional_hint_md}Công dân rà lại rồi bấm **Xem lại tờ "
           "khai** hoặc nói **“bước tiếp theo”** để sang bước xem lại các tờ khai chi tiết ạ."),
    "tts": (" Tờ khai đã đủ các ô bắt buộc{optional_tts}. {optional_hint_tts}Công dân rà lại rồi bấm Xem lại tờ khai, "
            "hoặc nói bước tiếp theo để sang bước xem lại các tờ khai chi tiết ạ."),
}
# Thủ tục liên thông chưa có vòng bổ sung ô (hoặc báo cáo điền không kèm số ô).
LT_FILL_NEXT = {
    "md": ("Công dân rà lại tờ khai, ô nào sai thì sửa thẳng trên trang, xong bấm **Xem lại tờ khai** hoặc nói "
           "**“bước tiếp theo”** ạ."),
    "tts": "Công dân rà lại tờ khai, xong bấm Xem lại tờ khai, hoặc nói bước tiếp theo ạ.",
}
LT_OPTIONAL_PHASE = {
    "md": ("✓ Đã đủ các ô bắt buộc. Tôi hỏi tiếp **{optional} ô không bắt buộc**; công dân muốn đi tiếp luôn thì bấm "
           "**Xem lại tờ khai** ạ."),
    "tts": ("Dạ đã đủ các ô bắt buộc. Tôi hỏi tiếp các ô không bắt buộc, công dân muốn đi tiếp luôn thì bấm Xem lại tờ "
            "khai ạ. "),
}
LT_PROCEED_STEP = "cổng chưa cho sang bước xem lại tờ khai"
LT_BLOCKED = {
    "md": "⚠️ Cổng chưa cho sang bước **{step}**{message}. Công dân xem lại trang rồi thử lại ạ.",
    "tts": "Dạ cổng chưa cho sang bước {step}. Công dân xem lại trang rồi thử lại ạ.",
}
LT_BLOCKED_FORM = {
    "md": ("⚠️ Cổng chưa cho sang bước xem lại{message}: tờ khai còn **{required} ô bắt buộc** trống (ô tô đỏ trên "
           "trang).\n\nCông dân bấm **Bổ sung các thông tin còn thiếu** để tôi hỏi từng ô, hoặc tự điền rồi bấm **Xem "
           "lại tờ khai** ạ."),
    "tts": ("Dạ cổng chưa cho sang bước xem lại, tờ khai còn {required} ô bắt buộc trống. Công dân bấm Bổ sung các "
            "thông tin còn thiếu để tôi hỏi từng ô, hoặc tự điền rồi bấm Xem lại tờ khai ạ."),
}
LT_REVIEW_STEP = {
    "md": ("📄 Đây là bước **Xem lại các tờ khai chi tiết**: cổng đã tạo các tờ khai ở các thẻ phía trên trang (khai "
           "sinh, thay đổi thông tin cư trú, BHYT…).\n\nCông dân bấm từng thẻ để rà lại; thấy sai thì bấm **Quay lại "
           "sửa tờ khai**, đúng hết thì bấm **Sang bước đính kèm** hoặc nói **“bước tiếp theo”** ạ."),
    "tts": ("Đây là bước xem lại các tờ khai chi tiết. Công dân bấm từng thẻ phía trên trang để rà lại, thấy sai thì "
            "bấm Quay lại sửa tờ khai, đúng hết thì bấm Sang bước đính kèm, hoặc nói bước tiếp theo ạ."),
}
LT_BACK_TO_FORM = {
    "md": ("✏️ Đã quay lại bước **Kê khai**. Công dân sửa xong thì bấm **Xem lại tờ khai** hoặc nói **“bước tiếp "
           "theo”** ạ."),
    "tts": "Đã quay lại bước Kê khai. Công dân sửa xong thì bấm Xem lại tờ khai, hoặc nói bước tiếp theo ạ.",
}
LT_ATTACH_NEXT = {
    "md": ("Tiếp theo là **Lựa chọn hình thức nhận kết quả**, công dân bấm nút dưới hoặc nói **“bước tiếp "
           "theo”** ạ."),
    "tts": " Tiếp theo là bước lựa chọn hình thức nhận kết quả, công dân bấm nút bên dưới hoặc nói bước tiếp theo ạ.",
}
LT_RESULT_READING = {
    "md": "📬 Đây là bước **Lựa chọn hình thức nhận kết quả**. Tôi đang đọc cách nhận của từng giấy tờ ạ…",
    "tts": "Đây là bước lựa chọn hình thức nhận kết quả. Tôi đang đọc cách nhận của từng giấy tờ ạ.",
}
LT_RESULT_SUMMARY = {
    "md": ("📬 **Cách nhận kết quả** đang chọn:\n\n{lines_md}\n\nMuốn đổi giấy nào thì bấm lựa chọn ở dòng của giấy "
           "đó bên dưới ạ."),
    "tts": "Cách nhận kết quả đang chọn: {lines_tts}. Muốn đổi giấy nào thì bấm lựa chọn ở dòng của giấy đó ạ.",
}
# Cổng chỉ có MỘT ô cách nhận kết quả (luồng 4 bước iGate các bộ): không nói "giấy nào", không lặp tên ô.
LT_RESULT_SUMMARY_ONE = {
    "md": "📬 **Cách nhận kết quả** đang chọn: **{value}**{place}.\n\nMuốn đổi thì bấm lựa chọn khác bên dưới ạ.",
    "tts": "Cách nhận kết quả đang chọn: {value}. Muốn đổi thì bấm lựa chọn khác bên dưới ạ.",
}
LT_RESULT_LINE = "- **{label}**: {value}{place}"
LT_RESULT_PLACE = " — tại {place}"
LT_RESULT_FIXED = " _(cổng đặt sẵn)_"
LT_RESULT_EMPTY = "chưa chọn"
LT_RESULT_CHANGED = {
    "md": "✓ Đã đổi **{label}** sang **{value}**.",
    "tts": "Dạ tôi đã đổi {label} sang {value}.",
}
LT_RESULT_FILL_HINT = {
    "md": "\n\n✍️ Công dân tự điền thêm ở mục **{label}** trên trang: **{fields}** ạ.",
    "tts": " Công dân tự điền thêm ở mục {label} trên trang các ô {fields} ạ.",
}
LT_RESULT_FAILED = {
    "md": "⚠️ Tôi chưa đổi được **{label}** sang **{value}**, công dân chọn tay ở ô đó trên trang giúp tôi ạ.",
    "tts": "Dạ tôi chưa đổi được {label}, công dân chọn tay ở ô đó trên trang giúp tôi ạ.",
}
LT_RESULT_UNREAD = {
    "md": "⚠️ Tôi chưa đọc được các ô cách nhận kết quả trên trang, công dân chọn tay giúp tôi ạ.",
    "tts": "Dạ tôi chưa đọc được các ô cách nhận kết quả, công dân chọn tay giúp tôi ạ.",
}
LT_SUBMIT_GUIDE = {
    "md": ("Cuối cùng công dân tích ô **Tôi cam đoan…**, nhập **mã kiểm tra** (chữ trong ảnh) rồi bấm **Hoàn thành** "
           "trên trang, hoặc bấm nút **Nộp hồ sơ** bên dưới để tôi bấm giúp ạ."),
    "tts": (" Cuối cùng công dân tích ô Tôi cam đoan, nhập mã kiểm tra trong ảnh, rồi bấm Hoàn thành trên trang, hoặc "
            "bấm nút Nộp hồ sơ để tôi bấm giúp ạ."),
}
LT_SUBMIT_MISSING = {
    "md": "Công dân còn thiếu: **{missing}**. Làm xong rồi bấm **Nộp hồ sơ** lại ạ.",
    "tts": "Công dân còn thiếu {missing}. Làm xong rồi bấm Nộp hồ sơ lại ạ.",
}
LT_MISSING_CAM_DOAN = "tích ô Tôi cam đoan"
LT_MISSING_CAPTCHA = "nhập mã kiểm tra"
LT_SUBMITTING = {
    "md": "Dạ tôi bấm **Hoàn thành** để nộp hồ sơ ạ.",
    "tts": "Dạ tôi bấm Hoàn thành để nộp hồ sơ ạ.",
}
LT_SUBMIT_FAILED = {
    "md": ("⚠️ Hồ sơ **chưa nộp được**{message}.\n\nCông dân kiểm tra lại (mã kiểm tra hay bị sai, bấm biểu tượng "
           "làm mới cạnh ảnh để lấy mã khác) rồi bấm **Nộp hồ sơ** lại ạ."),
    "tts": ("Dạ hồ sơ chưa nộp được. Công dân kiểm tra lại mã kiểm tra, nếu cần bấm làm mới để lấy mã khác, rồi bấm "
            "Nộp hồ sơ lại ạ."),
}
# ── Cổng Bộ Xây dựng (dvc.moc.gov.vn, wizard 4 bước, chat/bxd): mỗi bước có nút + lệnh nói "bước tiếp theo".
# Chỉ bản tiếng Việt: luồng tắt ở chế độ Mông. Thẻ cách nhận kết quả dùng chung câu LT_RESULT_*. ──
BXD_STEP_NAMES = {2: "Thành phần hồ sơ", 3: "Hình thức nhận kết quả"}
BXD_ATTACH_CHIP = "📎 Sang Thành phần hồ sơ ▶"
BXD_RESULT_CHIP = "📬 Sang hình thức nhận kết quả ▶"
BXD_RETRY_CHIP = "🔁 Thử chuyển bước lại"
BXD_SUBMIT_CHIP = "📨 Nộp hồ sơ"
BXD_MOVING = {
    "md": "Dạ tôi bấm **Tiếp tục** để sang **{step}** ạ.",
    "tts": "Dạ tôi bấm Tiếp tục để sang bước {step} ạ.",
}
# Đủ ô bắt buộc ở Thông tin hồ sơ (cùng khoá với FLOW2_PREVIEW_READY: field_review._ready dùng chung bộ tham số).
BXD_FILL_READY = {
    "md": ("✓ Tờ khai đã đủ các ô bắt buộc{optional_md}.\n\n{optional_hint_md}Công dân rà lại rồi bấm **Sang Thành "
           "phần hồ sơ** hoặc nói **“bước tiếp theo”** để tôi bấm Tiếp tục ạ."),
    "tts": (" Tờ khai đã đủ các ô bắt buộc{optional_tts}. {optional_hint_tts}Công dân rà lại rồi bấm Sang Thành phần "
            "hồ sơ, hoặc nói bước tiếp theo để tôi bấm Tiếp tục ạ."),
}
BXD_FILL_NEXT = {
    "md": ("Công dân rà lại tờ khai, ô nào sai thì sửa thẳng trên trang, xong bấm **Sang Thành phần hồ sơ** hoặc nói "
           "**“bước tiếp theo”** ạ."),
    "tts": "Công dân rà lại tờ khai, xong bấm Sang Thành phần hồ sơ, hoặc nói bước tiếp theo ạ.",
}
BXD_OPTIONAL_PHASE = {
    "md": ("✓ Đã đủ các ô bắt buộc. Tôi hỏi tiếp **{optional} ô không bắt buộc**; công dân muốn đi tiếp luôn thì bấm "
           "**Sang Thành phần hồ sơ** ạ."),
    "tts": ("Dạ đã đủ các ô bắt buộc. Tôi hỏi tiếp các ô không bắt buộc, công dân muốn đi tiếp luôn thì bấm Sang Thành "
            "phần hồ sơ ạ. "),
}
BXD_PROCEED_STEP = "cổng chưa cho sang Thành phần hồ sơ"
BXD_BLOCKED = {
    "md": "⚠️ Cổng chưa cho sang **{step}**{message}. Công dân xem lại trang rồi thử lại ạ.",
    "tts": "Dạ cổng chưa cho sang bước {step}. Công dân xem lại trang rồi thử lại ạ.",
}
BXD_BLOCKED_FORM = {
    "md": ("⚠️ Cổng chưa cho sang Thành phần hồ sơ{message}: tờ khai còn **{required} ô bắt buộc** trống (ô tô đỏ trên "
           "trang).\n\nCông dân bấm **Bổ sung các thông tin còn thiếu** để tôi hỏi từng ô, hoặc tự điền rồi bấm **Sang "
           "Thành phần hồ sơ** ạ."),
    "tts": ("Dạ cổng chưa cho sang Thành phần hồ sơ, tờ khai còn {required} ô bắt buộc trống. Công dân bấm Bổ sung các "
            "thông tin còn thiếu để tôi hỏi từng ô, hoặc tự điền rồi bấm Sang Thành phần hồ sơ ạ."),
}
BXD_BACK_TO_FORM = {
    "md": ("✏️ Đã quay lại **Thông tin hồ sơ**. Công dân sửa xong thì bấm **Sang Thành phần hồ sơ** hoặc nói **“bước "
           "tiếp theo”** ạ."),
    "tts": "Đã quay lại bước Thông tin hồ sơ. Công dân sửa xong thì bấm Sang Thành phần hồ sơ, hoặc nói bước tiếp theo ạ.",
}
# Tới bước Thành phần hồ sơ của thủ tục tắt đính kèm theo phường (registry.ATTACH_OFF_BY_WARD): cán bộ tự đính.
BXD_ATTACH_OFF = {
    "md": ("📎 Đây là bước **Thành phần hồ sơ**. Thủ tục này đơn vị tự đính kèm: cán bộ đính kèm giấy tờ trên trang, "
           "xong bấm **Sang hình thức nhận kết quả** hoặc nói **“bước tiếp theo”** ạ."),
    "tts": ("Đây là bước thành phần hồ sơ. Thủ tục này đơn vị tự đính kèm, cán bộ đính kèm giấy tờ trên trang, xong bấm "
            "sang hình thức nhận kết quả, hoặc nói bước tiếp theo ạ."),
}
BXD_ATTACH_NEXT = {
    "md": "Tiếp theo là **Hình thức nhận kết quả**, công dân bấm nút dưới hoặc nói **“bước tiếp theo”** ạ.",
    "tts": " Tiếp theo là bước hình thức nhận kết quả, công dân bấm nút bên dưới hoặc nói bước tiếp theo ạ.",
}
BXD_RESULT_READING = {
    "md": "📬 Đây là bước **Hình thức nhận kết quả**. Tôi đang đọc các cách nhận trên trang ạ…",
    "tts": "Đây là bước hình thức nhận kết quả. Tôi đang đọc các cách nhận trên trang ạ.",
}
# Lời cam đoan + mã xác nhận là việc của CHÍNH công dân: trợ lý nhắc nguyên văn ô cần tích, không tích / gõ hộ. Nói cả
# lúc đọc cách nhận lần đầu lẫn sau mỗi lần đổi cách nhận (câu cuối cùng trước khi nộp).
BXD_SUBMIT_GUIDE = {
    "md": ("Cuối cùng công dân tích ô **“Tôi chắc chắn rằng các thông tin khai báo trên là đúng sự thật và đồng ý chịu "
           "trách nhiệm trước pháp luật về lời khai trên”**, nhập **Mã xác nhận** theo chữ trong ảnh bên cạnh (khó đọc "
           "thì bấm nút làm mới cạnh ảnh để lấy mã khác), rồi bấm **Nộp hồ sơ** trên trang, hoặc bấm nút **Nộp hồ sơ** "
           "bên dưới để tôi bấm giúp ạ."),
    "tts": (" Cuối cùng công dân tích ô Tôi chắc chắn rằng các thông tin khai báo trên là đúng sự thật và đồng ý chịu "
            "trách nhiệm trước pháp luật về lời khai trên, nhập mã xác nhận theo chữ trong ảnh, rồi bấm Nộp hồ sơ trên "
            "trang, hoặc bấm nút Nộp hồ sơ để tôi bấm giúp ạ."),
}
# Cổng Quảng Trị (cách nhận là nút radio, bước "Đăng ký nhận kết quả và thanh toán phí, lệ phí"): nút nộp của trang chỉ
# hiện SAU khi tích ô cam đoan và mang chữ khác ("Tiếp tục" / "Thanh toán và nộp hồ sơ") → không bảo tìm nút "Nộp hồ sơ"
# trên trang, chỉ mời bấm nút trong khung chat.
BXD_SUBMIT_GUIDE_RADIO = {
    "md": ("Cuối cùng công dân tích ô **“Tôi chắc chắn rằng các thông tin khai báo trên là đúng sự thật và đồng ý chịu "
           "trách nhiệm trước pháp luật về lời khai trên”**, nhập **Mã xác nhận** theo chữ trong ảnh bên cạnh (khó đọc "
           "thì bấm nút làm mới cạnh ảnh để lấy mã khác), rồi bấm nút **Nộp hồ sơ** bên dưới để tôi nộp giúp ạ."),
    "tts": (" Cuối cùng công dân tích ô Tôi chắc chắn rằng các thông tin khai báo trên là đúng sự thật và đồng ý chịu "
            "trách nhiệm trước pháp luật về lời khai trên, nhập mã xác nhận theo chữ trong ảnh, rồi bấm nút Nộp hồ sơ "
            "để tôi nộp giúp ạ."),
}
BXD_RESULT_EMPTY = {
    "md": "📬 Trang **chưa chọn hình thức nhận kết quả**. Công dân bấm một cách nhận bên dưới để tôi chọn giúp ạ.",
    "tts": "Trang chưa chọn hình thức nhận kết quả. Công dân bấm một cách nhận bên dưới để tôi chọn giúp ạ.",
}
# Mục ô tích chọn nhiều ở bước nhận kết quả (Quảng Trị: "Đăng ký nhận thông báo về việc giải quyết hồ sơ" SMS / Zalo /
# Gmail, không bắt buộc): nói nối sau câu cách nhận; bấm một ô trên thẻ là tích / bỏ tích ô đó.
BXD_MULTI_NONE = {
    "md": ("\n\n🔔 **{label}**: chưa tích ô nào. Công dân muốn nhận tin báo qua **{options_md}** thì bấm ở dòng đó bên "
           "dưới (không bắt buộc) ạ."),
    "tts": " Công dân muốn nhận thông báo về việc giải quyết hồ sơ qua {options_tts} thì bấm ở dòng đó bên dưới ạ.",
}
BXD_MULTI_PICKED = {
    "md": "\n\n🔔 **{label}**: đang tích **{values}**. Bấm lại một ô ở dòng đó bên dưới để bỏ tích ạ.",
    "tts": " Đang đăng ký nhận thông báo qua {values}.",
}
BXD_MULTI_ON = {"md": "✓ Đã tích **{value}**.", "tts": "Dạ tôi đã tích {value}."}
BXD_MULTI_OFF = {"md": "✓ Đã bỏ tích **{value}**.", "tts": "Dạ tôi đã bỏ tích {value}."}
BXD_MULTI_FAILED = {
    "md": "⚠️ Tôi chưa tích được **{value}**, công dân tích tay ở mục **{label}** trên trang giúp tôi ạ.",
    "tts": "Dạ tôi chưa tích được ô đó, công dân tích tay trên trang giúp tôi ạ.",
}
# Nói rõ CHỖ cần làm trên trang: công dân bấm "Nộp hồ sơ" nhiều lần liền mà không biết ô thiếu nằm đâu.
BXD_MISSING_RECEIVING = "chọn hình thức nhận kết quả (bấm một cách nhận ở thẻ bên dưới)"
BXD_MISSING_FIELDS = "điền / chọn ô {fields} trên trang"
BXD_MISSING_FIELDS_ANY = "các ô bắt buộc còn trống"
BXD_MISSING_CAM_DOAN = "tích ô Tôi chắc chắn… ở cuối trang"
BXD_MISSING_CAPTCHA = "gõ mã xác nhận theo chữ trong ảnh cạnh ô mã"
BXD_SUBMIT_MISSING = {
    "md": "Công dân còn thiếu: **{missing}**. Làm xong rồi bấm **Nộp hồ sơ** lại ạ.",
    "tts": "Công dân còn thiếu {missing}. Làm xong rồi bấm Nộp hồ sơ lại ạ.",
}
BXD_SUBMITTING = {
    "md": "Dạ tôi bấm **Nộp hồ sơ** trên trang ạ.",
    "tts": "Dạ tôi bấm Nộp hồ sơ trên trang ạ.",
}
# Bấm được nút nộp mà trang vẫn đứng ở bước nộp, cổng không hiện lời nào (ô sai chỉ bị tô đỏ).
BXD_SUBMIT_NOT_MOVED = {
    "md": ("⚠️ Cổng **chưa nhận hồ sơ**, trang vẫn ở bước này{fields}.\n\nCông dân xem các ô đang **viền đỏ** trên trang, "
           "kiểm tra **mã xác nhận** (khó đọc thì bấm nút làm mới cạnh ảnh để lấy mã khác) rồi bấm **Nộp hồ sơ** lại ạ."),
    "tts": ("Dạ cổng chưa nhận hồ sơ. Công dân xem các ô đang viền đỏ trên trang, kiểm tra mã xác nhận, rồi bấm Nộp hồ "
            "sơ lại ạ."),
}
BXD_SUBMIT_NOT_MOVED_FIELDS = " — ô cần xem lại: **{fields}**"
BXD_SUBMIT_FAILED = {
    "md": ("⚠️ Hồ sơ **chưa nộp được**{message}.\n\nCông dân kiểm tra lại (mã xác nhận hay bị sai, bấm nút làm mới "
           "cạnh ảnh để lấy mã khác) rồi bấm **Nộp hồ sơ** lại ạ."),
    "tts": ("Dạ hồ sơ chưa nộp được. Công dân kiểm tra lại mã xác nhận, nếu cần bấm làm mới để lấy mã khác, rồi bấm "
            "Nộp hồ sơ lại ạ."),
}
# ── Cổng Lai Châu (eForm Nth, mỗi bước một trang, chat/lai_chau.py): trang chọn trường hợp, nút "Đồng ý và tiếp tục",
# bước "Lệ phí hồ sơ" sau khi đính kèm ──
LC_CONTINUE_CHIP = "Đồng ý và tiếp tục ▶"
LC_RETRY_CHIP = "🔁 Bấm Đồng ý và tiếp tục lại"
LC_SUMMARY = {
    "md": "📋 **Trên trang đang chọn:**\n{lines_md}",
    "tts": "Dạ trên trang đang chọn: {lines_tts}.",
}
LC_SUMMARY_LINE = "- **{label}**: {value}"
LC_CASE_READING = {
    "md": "📋 Đây là trang **Chọn trường hợp hồ sơ**. Tôi đang đọc các trường hợp giải quyết trên trang ạ…",
    "tts": "Đây là trang chọn trường hợp hồ sơ. Tôi đang đọc các trường hợp giải quyết trên trang ạ.",
}
LC_CASE_UNREAD = {
    "md": ("⚠️ Tôi chưa đọc được ô **Trường hợp giải quyết** trên trang, công dân chọn tay rồi bấm **Đồng ý và tiếp "
           "tục** giúp tôi ạ."),
    "tts": "Dạ tôi chưa đọc được ô trường hợp giải quyết, công dân chọn tay rồi bấm Đồng ý và tiếp tục giúp tôi ạ.",
}
# Thủ tục khai laiChauFeeStep.caseHint (đăng ký mẫu con dấu): nói rõ phải chọn gì ở trang chọn trường hợp.
LC_CASE_HINT = {
    "md": "\n\n👉 Ở trang này công dân chọn {hint_md}, rồi bấm **Đồng ý và tiếp tục** ạ.",
    "tts": " Ở trang này công dân chọn {hint_tts}, rồi bấm Đồng ý và tiếp tục ạ.",
}
LC_CASE_UNREAD_HINT = {
    "md": ("⚠️ Tôi chưa đọc được ô chọn trên trang **Chọn trường hợp hồ sơ**. Công dân chọn {hint_md} trực tiếp trên "
           "trang, rồi bấm **Đồng ý và tiếp tục** giúp tôi ạ."),
    "tts": ("Dạ tôi chưa đọc được ô chọn trên trang. Công dân chọn {hint_tts} trực tiếp trên trang, rồi bấm Đồng ý và "
            "tiếp tục giúp tôi ạ."),
}
# Trang chọn trường hợp tự dò ô (Cổng DVC Bộ Công an — đăng ký xe): nhãn ô lấy trên trang (Loại xe…).
LC_CASE_UNREAD_AUTO = {
    "md": ("⚠️ Tôi chưa đọc được ô chọn nào trên trang **Chọn trường hợp hồ sơ**, công dân chọn tay rồi bấm **Đồng ý "
           "và tiếp tục** giúp tôi ạ."),
    "tts": "Dạ tôi chưa đọc được ô chọn trên trang, công dân chọn tay rồi bấm Đồng ý và tiếp tục giúp tôi ạ.",
}
LC_CASE_ASK_AUTO = {
    "md": ("Công dân chọn {fields_md} ở thẻ trên (cổng bắt buộc chọn; chọn xong cổng có thể hiện thêm ô, tôi đọc lại "
           "ngay). "),
    "tts": " Công dân chọn {fields_tts} ở thẻ trên.",
}
# Còn ô bắt buộc chưa chọn thì nút cam ẩn (user 24/11) — nói ở cuối câu mời chọn.
LC_CASE_WAIT = {
    "md": "Chọn đủ các ô thì nút **Đồng ý và tiếp tục** mới hiện ạ.",
    "tts": " Chọn đủ các ô thì nút Đồng ý và tiếp tục mới hiện ạ.",
}
# Ô Điểm đăng ký (đăng ký xe): nút đăng ký tại Công an xã/phường của tài khoản (user 24/11).
LC_WARD_POINT_AT = "Đăng ký tại {ward}"
LC_WARD_POINT_ANY = "Đăng ký tại Công an xã/phường"
LC_WARD_POINT_MISSING = {
    "md": ("Danh sách **Điểm đăng ký** của cổng không có **Công an {ward}** (xã/phường của tài khoản): cổng chỉ liệt kê "
           "Công an xã/phường theo địa chỉ thường trú / tạm trú của công dân. Công dân chọn điểm của Phòng CSGT (PC08) ở thẻ trên, hoặc "
           "chọn Công an xã/phường trực tiếp trên trang giúp tôi ạ."),
    "tts": (" Danh sách điểm đăng ký của cổng không có Công an {ward} của tài khoản. Công dân chọn điểm của Phòng Cảnh sát giao thông ở thẻ trên, "
            "hoặc chọn Công an xã, phường trực tiếp trên trang giúp tôi ạ."),
}
LC_WARD_POINT_NO_ACCOUNT = {
    "md": ("Tài khoản chưa ghi xã/phường nên tôi chưa chọn được Công an xã/phường. Công dân chọn điểm của Phòng CSGT (PC08) ở thẻ trên, "
           "hoặc chọn Công an xã/phường trực tiếp trên trang giúp tôi ạ."),
    "tts": (" Tài khoản chưa ghi xã, phường nên tôi chưa chọn được. Công dân chọn điểm của Phòng Cảnh sát giao thông ở thẻ trên, hoặc chọn trực "
            "tiếp trên trang giúp tôi ạ."),
}
# Ô Phường/Xã của trang chọn trường hợp: trợ lý tự chọn theo xã/phường của tài khoản (user 24/11, lai_chau._ward_followup).
LC_WARD_PICKING = {
    "md": "\n\n⏳ Tôi đang chọn **{label}**: **{value}** theo xã/phường của tài khoản…",
    "tts": " Tôi đang chọn {label} {value} theo xã, phường của tài khoản.",
}
LC_WARD_PICKED = {
    "md": ("\n\n📌 Tôi đã chọn sẵn **{label}**: **{value}** theo xã/phường của tài khoản. Muốn nộp ở xã, phường khác thì "
           "chọn lại ở thẻ bên dưới hoặc trên trang."),
    "tts": " Tôi đã chọn sẵn {label} {value} theo xã, phường của tài khoản.",
}
LC_WARD_NOT_LISTED = {
    "md": ("\n\n⚠️ Danh sách **{label}** của cổng không có **{ward}** (xã/phường của tài khoản) nên tôi chưa chọn, công "
           "dân chọn nơi nộp ở thẻ bên dưới hoặc trực tiếp trên trang ạ."),
    "tts": (" Danh sách {label} của cổng không có {ward} của tài khoản nên tôi chưa chọn, công dân chọn nơi nộp ở thẻ "
            "bên dưới hoặc trên trang ạ."),
}
LC_CASE_STUCK = {
    "md": "Ô {fields_md} tôi chưa đọc được danh sách lựa chọn, công dân chọn trực tiếp trên trang giúp tôi. ",
    "tts": " Ô {fields_tts} tôi chưa đọc được danh sách, công dân chọn trực tiếp trên trang giúp tôi.",
}
LC_SINGLE_AUTO = {
    "md": "\n\n📌 Ô nào cổng chỉ cho một lựa chọn thì tôi đã chọn sẵn.",
    "tts": " Ô nào cổng chỉ cho một lựa chọn thì tôi đã chọn sẵn.",
}
# Trang chọn trường hợp: ô cơ quan trợ lý tự chọn theo tỉnh công dân chọn lúc đầu (laiChauFeeStep.caseAgencyByProvince).
LC_CASE_PRESET = {
    "md": "\n\n📌 Tôi đã chọn sẵn **{label}**: **{value}** theo tỉnh công dân chọn lúc đầu.",
    "tts": " Tôi đã chọn sẵn {label}: {value} theo tỉnh công dân chọn lúc đầu.",
}
# Ô cơ quan hiện SAU một lựa chọn (laiChauFeeStep.caseAgencyByProvince.afterPick, sang tên xe 2.000076): đang chọn theo tỉnh.
LC_CASE_PRESET_PICKING = {
    "md": "\n\n⏳ Tôi đang chọn **{label}** theo tỉnh công dân chọn lúc đầu…",
    "tts": " Tôi đang chọn {label} theo tỉnh công dân chọn lúc đầu.",
}
LC_CASE_AUTO = {
    "md": "\n\n📌 Cổng chỉ có một trường hợp giải quyết nên tôi đã chọn sẵn.",
    "tts": " Cổng chỉ có một trường hợp giải quyết nên tôi đã chọn sẵn.",
}
LC_CASE_ASK = {
    "md": ("Công dân chọn **Trường hợp giải quyết** đúng hồ sơ của mình ở thẻ trên (cổng bắt buộc chọn), rồi bấm "
           "**Đồng ý và tiếp tục** ạ."),
    "tts": " Công dân chọn trường hợp giải quyết đúng hồ sơ của mình ở thẻ trên, rồi bấm Đồng ý và tiếp tục ạ.",
}
LC_CASE_GUIDE = {
    "md": ("Muốn đổi thì bấm lựa chọn khác trên thẻ; xong thì bấm **Đồng ý và tiếp tục**, sang trang **Thông tin người "
           "nộp** tôi nhận giấy tờ để điền ạ."),
    "tts": (" Muốn đổi thì bấm lựa chọn khác trên thẻ, xong thì bấm Đồng ý và tiếp tục, sang trang thông tin người nộp "
            "tôi nhận giấy tờ để điền ạ."),
}
LC_ATTACH_NEXT = {
    "md": ("Tiếp theo là bước **Lệ phí hồ sơ**: công dân bấm **Đồng ý và tiếp tục** bên dưới (hoặc nói **“bước tiếp "
           "theo”**), tôi bấm nút đó trên trang rồi chọn giúp cách nhận kết quả và mức lệ phí ạ."),
    "tts": (" Tiếp theo là bước lệ phí hồ sơ, công dân bấm Đồng ý và tiếp tục bên dưới hoặc nói bước tiếp theo, tôi bấm "
            "nút đó trên trang rồi chọn giúp cách nhận kết quả và mức lệ phí ạ."),
}
LC_MOVING = {
    "md": "Dạ tôi bấm **Đồng ý và tiếp tục** trên trang, chờ cổng mở bước sau ạ…",
    "tts": "Dạ tôi bấm Đồng ý và tiếp tục trên trang, chờ cổng mở bước sau ạ.",
}
LC_BLOCKED = {
    "md": ("⚠️ Cổng **chưa cho đi tiếp**{message}.\n\nCông dân xem ô báo đỏ trên trang, sửa xong bấm nút dưới để tôi "
           "bấm lại ạ."),
    "tts": "Dạ cổng chưa cho đi tiếp. Công dân xem ô báo đỏ trên trang, sửa xong bấm nút để tôi bấm lại ạ.",
}
LC_RESULT_READING = {
    "md": "💰 Đây là bước **Lệ phí hồ sơ**. Tôi đang đọc cách nhận kết quả và mức lệ phí trên trang ạ…",
    "tts": "Đây là bước lệ phí hồ sơ. Tôi đang đọc cách nhận kết quả và mức lệ phí trên trang ạ.",
}
LC_RESULT_UNREAD = {
    "md": ("⚠️ Tôi chưa đọc được ô **Hình thức nhận kết quả** và **Mức lệ phí** trên trang, công dân chọn tay rồi bấm "
           "**Đồng ý và tiếp tục** giúp tôi ạ."),
    "tts": "Dạ tôi chưa đọc được các ô trên trang, công dân chọn tay rồi bấm Đồng ý và tiếp tục giúp tôi ạ.",
}
LC_ADDRESS_PULLED = {
    "md": "\n\n📍 Tôi đã lấy **địa chỉ nhận kết quả** theo địa chỉ người nộp ở bước trước.",
    "tts": " Tôi đã lấy địa chỉ nhận kết quả theo địa chỉ người nộp.",
}
LC_FEE_AUTO = {
    "md": "\n\n💵 Cổng chỉ có một mức lệ phí nên tôi đã chọn sẵn.",
    "tts": " Cổng chỉ có một mức lệ phí nên tôi đã chọn sẵn.",
}
LC_MISSING = {
    "md": "\n\n✍️ Còn trống: **{fields}**, công dân điền trên trang giúp tôi ạ.",
    "tts": " Còn trống {fields}, công dân điền trên trang giúp tôi ạ.",
}
LC_FEE_ASK = {
    "md": ("Công dân chọn **Mức lệ phí** đúng trường hợp của mình ở thẻ trên (cổng bắt buộc chọn), rồi bấm "
           "**Đồng ý và tiếp tục** ạ."),
    "tts": " Công dân chọn mức lệ phí đúng trường hợp của mình ở thẻ trên, rồi bấm Đồng ý và tiếp tục ạ.",
}
LC_CONTINUE_GUIDE = {
    "md": "Muốn đổi thì bấm lựa chọn khác trên thẻ; xong thì bấm **Đồng ý và tiếp tục** ạ.",
    "tts": " Muốn đổi thì bấm lựa chọn khác trên thẻ, xong thì bấm Đồng ý và tiếp tục ạ.",
}
LC_AFTER_FEE = {
    "md": ("✅ Đã qua bước **Lệ phí hồ sơ**. Công dân rà lại toàn bộ thông tin trên trang này rồi **tự bấm nộp hồ sơ** "
           "ạ."),
    "tts": "Dạ đã qua bước lệ phí hồ sơ. Công dân rà lại toàn bộ thông tin trên trang rồi tự bấm nộp hồ sơ ạ.",
}
# ── Cổng Bắc Ninh (Liferay, 4 tab cùng trang, chat/bac_ninh.py): câu hỏi điền người ủy quyền ở tab Chọn cơ quan tiếp
# nhận, nút + lệnh nói "bước tiếp theo" chuyển tab, nơi nhận kết quả, nút Nộp hồ sơ. Chỉ bản tiếng Việt: luồng tắt ở
# chế độ Mông. Thẻ nơi nhận kết quả dùng chung khuôn result_methods. ──
BN_TAB_LABELS = {1: "Chọn cơ quan tiếp nhận", 2: "Nhập đơn đăng ký", 3: "Tải thành phần hồ sơ",
                 4: "Thông tin đăng ký nhận kết quả"}
# Nút đi tiếp theo tab ĐÍCH - 1 (tab 2 / 3 / 4).
BN_NEXT_CHIPS = {1: "📝 Sang Nhập đơn đăng ký ▶", 2: "📎 Sang Thành phần hồ sơ ▶",
                 3: "📬 Sang Thông tin đăng ký nhận kết quả ▶"}
BN_WHO_DEFAULT = "người ủy quyền"
BN_NEXT_DESC = "đi tiếp, sang bước / phần tiếp theo, qua {step}, ok được rồi đi tiếp"
BN_AUTHORIZED_YES_CHIP = "✍️ Điền thông tin {who}"
BN_AUTHORIZED_NO_CHIP = "➡️ Không điền, sang {step}"
BN_AUTHORIZED_YES_DESC = "có, có điền, điền đi, có {who}, có giấy ủy quyền / giấy giới thiệu"
BN_AUTHORIZED_NO_DESC = "không, không điền, không cần, không có ủy quyền, bỏ qua, sang {step} luôn"
BN_RETRY_CHIP = "🔁 Thử chuyển lại"
BN_SUBMIT_CHIP = "📨 Nộp hồ sơ"
BN_ATTACH_RETRY_CHIP = "🔁 Đính kèm lại"
BN_ATTACH_RETRYING = {
    "md": "Dạ tôi đính kèm lại các tệp chưa lên trang ạ…",
    "tts": "Dạ tôi đính kèm lại các tệp chưa lên trang ạ.",
}
BN_AGENCY_ASK = {
    "md": ("Đây là phần **Chọn cơ quan tiếp nhận**. Công dân nộp hồ sơ tại **cơ quan nào** ạ?\n\nCông dân **nói tên chi "
           "nhánh** (tên địa danh là được), bấm gợi ý bên dưới nếu có, hoặc chọn thẳng ở ô **Cơ quan tiếp nhận, giải quyết "
           "hồ sơ** trên trang."),
    "tts": ("Đây là phần chọn cơ quan tiếp nhận. Công dân nộp hồ sơ tại cơ quan nào ạ? Công dân nói tên chi nhánh, hoặc "
            "chọn thẳng trên trang."),
}
BN_AGENCY_SELECTED = {
    "md": "✓ Đã chọn cơ quan tiếp nhận: **{agency}**.\n\n",
    "tts": "Dạ đã chọn cơ quan tiếp nhận {agency}. ",
}
BN_AGENCY_FAILED = {
    "md": ("⚠️ Tôi chưa chọn được cơ quan này trên trang. Công dân chọn thẳng ở ô **Cơ quan tiếp nhận, giải quyết hồ "
           "sơ** giúp tôi ạ."),
    "tts": "Dạ tôi chưa chọn được cơ quan này. Công dân chọn thẳng trên trang giúp tôi ạ.",
}
BN_AGENCY_UNREAD = {
    "md": ("⚠️ Tôi chưa đọc được danh sách cơ quan tiếp nhận. Công dân chọn ở ô **Cơ quan tiếp nhận, giải quyết hồ sơ** "
           "trên trang, chọn xong tôi hỏi tiếp ạ."),
    "tts": "Dạ tôi chưa đọc được danh sách cơ quan tiếp nhận. Công dân chọn trên trang, chọn xong tôi hỏi tiếp ạ.",
}
BN_AUTHORIZED_ASK = {
    "md": "Công dân có điền **thông tin {who}** (khối *Thông tin trong trường hợp được ủy quyền*) không ạ?",
    "tts": "Công dân có điền thông tin {who} không ạ?",
}
BN_PART_AUTHORIZED = "khối thông tin người ủy quyền"
BN_PART_ACCOUNT = "thông tin tài khoản"
BN_ACCOUNT_INTRO = {
    "md": ("🪪 Trước khi vào thủ tục, công dân cần **hoàn thiện thông tin tài khoản** trên cổng Bắc Ninh. Tôi xin phép và "
           "nhận **đủ giấy tờ của thủ tục một lần** (có căn cước của chủ tài khoản) — tôi điền tài khoản trước, sang thủ "
           "tục tôi điền luôn, không hỏi lại giấy tờ."),
    "tts": ("Trước khi vào thủ tục, công dân cần hoàn thiện thông tin tài khoản. Tôi xin phép và nhận đủ giấy tờ của thủ "
            "tục một lần, tôi điền tài khoản trước, sang thủ tục tôi điền luôn ạ. "),
}
BN_ACCOUNT_SAVE_CHIP = "💾 Lưu và sang bước tiếp theo"
BN_ACCOUNT_SAVE_DESC = "lưu, lưu lại, lưu thông tin tài khoản, sang bước tiếp theo, đi tiếp"
BN_ACCOUNT_SAVING = {
    "md": "Dạ tôi bấm **Lưu** thông tin tài khoản trên trang ạ.",
    "tts": "Dạ tôi bấm Lưu thông tin tài khoản ạ.",
}
BN_ACCOUNT_SAVED = {
    "md": "✓ Đã lưu thông tin tài khoản. Cổng đang chuyển sang trang thủ tục, công dân chờ chút ạ…",
    "tts": "Dạ đã lưu thông tin tài khoản. Cổng đang chuyển sang trang thủ tục, công dân chờ chút ạ.",
}
BN_ACCOUNT_SAVE_FAILED = {
    "md": ("⚠️ Cổng chưa cho lưu: *{message}*.\n\nCông dân bấm **Bổ sung các thông tin còn thiếu** để tôi hỏi từng ô, hoặc "
           "sửa trên trang rồi bấm **Lưu và sang bước tiếp theo** lại ạ."),
    "tts": ("Dạ cổng chưa cho lưu. Công dân bấm Bổ sung các thông tin còn thiếu để tôi hỏi từng ô, hoặc sửa trên trang rồi "
            "bấm Lưu lại ạ."),
}
BN_ACCOUNT_STILL_HERE = "trang vẫn đang ở bước hoàn thiện thông tin tài khoản"
BN_FILL_FROM_DOCS = {
    "md": "📝 Tôi điền luôn từ giấy tờ công dân đã đưa ở bước tài khoản, công dân chờ chút ạ…",
    "tts": "Dạ tôi điền luôn từ giấy tờ công dân đã đưa, công dân chờ chút ạ.",
}
BN_PART_FORM = "đơn đăng ký"
BN_FILL_RESULT = {
    "md": "🟩 Tôi đã điền **{filled} ô** vào {part}.{not_found_md}",
    "tts": "Dạ tôi đã điền {filled} ô vào {part}.",
}
BN_FILL_NOT_FOUND = "\n\n⚠️ **{count} ô** chưa khớp được trên trang."
# Cùng khoá với FLOW2_PREVIEW_READY: field_review._ready dùng chung bộ tham số.
BN_FILL_READY = {
    "md": ("✓ Tôi đã điền xong phần này{optional_md}.\n\n{optional_hint_md}Công dân rà lại rồi bấm nút đi tiếp bên "
           "dưới hoặc nói **“bước tiếp theo”** ạ."),
    "tts": (" Tôi đã điền xong phần này{optional_tts}. {optional_hint_tts}Công dân rà lại rồi bấm nút đi tiếp bên dưới, "
            "hoặc nói bước tiếp theo ạ."),
}
BN_FILL_NEXT = {
    "md": "Công dân rà lại, ô nào sai thì sửa thẳng trên trang, xong bấm nút đi tiếp hoặc nói **“bước tiếp theo”** ạ.",
    "tts": " Công dân rà lại, xong bấm nút đi tiếp, hoặc nói bước tiếp theo ạ.",
}
BN_OPTIONAL_PHASE = {
    "md": ("Tôi hỏi lần lượt **{optional} ô còn trống**; ô nào không có thì công dân nói **“bỏ qua”**, muốn đi tiếp "
           "luôn thì bấm nút đi tiếp ạ."),
    "tts": ("Dạ tôi hỏi lần lượt các ô còn trống, ô nào không có thì công dân nói bỏ qua, muốn đi tiếp luôn thì bấm nút "
            "đi tiếp ạ. "),
}
BN_MOVING = {
    "md": "Dạ tôi chuyển sang **{step}** ạ.",
    "tts": "Dạ tôi chuyển sang phần {step} ạ.",
}
BN_TAB_BLOCKED = {
    "md": "⚠️ Tôi chưa chuyển được sang **{step}**. Công dân bấm thẳng tab **{step}** trên trang hoặc bấm thử lại ạ.",
    "tts": "Dạ tôi chưa chuyển được sang phần {step}. Công dân bấm thẳng tab đó trên trang, hoặc bấm thử lại ạ.",
}
BN_FORM_FILLING = {
    "md": "📝 Đã sang **Nhập đơn đăng ký**. Tôi điền đơn luôn từ giấy tờ công dân đã đưa ạ.",
    "tts": "Đã sang phần nhập đơn đăng ký. Tôi điền đơn luôn từ giấy tờ công dân đã đưa ạ. ",
}
BN_BACK_TO_TAB = {
    "md": "✏️ Đã quay lại **{step}**. Công dân sửa xong thì bấm nút đi tiếp hoặc nói **“bước tiếp theo”** ạ.",
    "tts": "Đã quay lại phần {step}. Công dân sửa xong thì bấm nút đi tiếp, hoặc nói bước tiếp theo ạ.",
}
BN_ATTACHING = {
    "md": "📎 Đã sang **Tải thành phần hồ sơ**. Tôi đang xếp giấy tờ vào từng thành phần, công dân chờ chút ạ…",
    "tts": "Đã sang phần tải thành phần hồ sơ. Tôi đang xếp giấy tờ vào từng thành phần, công dân chờ chút ạ.",
}
BN_ATTACHED_ALREADY = {
    "md": "📎 Giấy tờ đã đính ở **Tải thành phần hồ sơ**. Công dân bấm nút dưới hoặc nói **“bước tiếp theo”** ạ.",
    "tts": "Dạ giấy tờ đã đính rồi. Công dân bấm nút bên dưới, hoặc nói bước tiếp theo ạ.",
}
BN_ATTACH_NEXT = {
    "md": "Tiếp theo là **Thông tin đăng ký nhận kết quả**, công dân bấm nút dưới hoặc nói **“bước tiếp theo”** ạ.",
    "tts": " Tiếp theo là phần thông tin đăng ký nhận kết quả, công dân bấm nút bên dưới hoặc nói bước tiếp theo ạ.",
}
BN_RESULT_READING = {
    "md": "📬 Đây là **Thông tin đăng ký nhận kết quả**. Tôi đang đọc nơi nhận kết quả trên trang ạ…",
    "tts": "Đây là phần thông tin đăng ký nhận kết quả. Tôi đang đọc nơi nhận kết quả trên trang ạ.",
}
BN_RESULT_SUMMARY = {
    "md": ("Nơi nhận kết quả đang là **{label}**. Công dân chọn nơi khác ở thẻ dưới nếu muốn, xong bấm **Nộp hồ sơ** "
           "để tôi bấm Nộp hồ sơ trên trang ạ."),
    "tts": (" Nơi nhận kết quả đang là {label}. Công dân chọn nơi khác nếu muốn, xong bấm Nộp hồ sơ để tôi nộp giúp "
            "ạ."),
}
BN_POINT_ASK = {
    "md": ("Nhận kết quả **Tại nơi nộp hồ sơ**: công dân chọn **điểm tiếp nhận** muốn đến nhận kết quả ở thẻ dưới (nói "
           "tên điểm hoặc chọn thẳng trên trang), xong bấm **Nộp hồ sơ** ạ."),
    "tts": ("Nhận kết quả tại nơi nộp hồ sơ, công dân chọn điểm tiếp nhận muốn đến nhận kết quả, nói tên điểm hoặc chọn "
            "trên trang, xong bấm Nộp hồ sơ ạ."),
}
BN_POSTAL_STEP = "gửi hồ sơ / nhận kết quả qua bưu chính công ích"
BN_POSTAL_STEP_CHIP = "📬 Chọn gửi / nhận kết quả qua bưu điện ▶"
BN_TWO_TAB_ATTACH_NEXT = {
    "md": ("Tiếp theo là **gửi hồ sơ / nhận kết quả qua bưu chính công ích** (ở phần Chọn cơ quan tiếp nhận), công dân "
           "bấm nút dưới hoặc nói **“bước tiếp theo”** ạ."),
    "tts": " Tiếp theo là phần gửi hồ sơ và nhận kết quả qua bưu chính, công dân bấm nút bên dưới hoặc nói bước tiếp theo ạ.",
}
BN_POSTAL_READING = {
    "md": "📬 Đây là phần **gửi hồ sơ và nhận kết quả qua bưu chính công ích**. Tôi đang đọc trên trang ạ…",
    "tts": "Đây là phần gửi hồ sơ và nhận kết quả qua bưu chính. Tôi đang đọc trên trang ạ.",
}
BN_POSTAL_BOTH_CHIP = "Cả hai"
BN_POSTAL_BOTH_DESC = "cả hai, gửi hồ sơ và nhận kết quả đều qua bưu điện"
BN_POSTAL_ASK = {
    "md": ("Công dân muốn **gửi hồ sơ** qua bưu điện, **nhận kết quả** qua bưu điện, hay **cả hai** ạ? Công dân chọn ở "
           "nút dưới hoặc nói giúp tôi."),
    "tts": "Công dân muốn gửi hồ sơ qua bưu điện, nhận kết quả qua bưu điện, hay cả hai ạ?",
}
BN_POSTAL_DONE = {
    "md": ("✓ Đã chọn **{labels}**. Công dân điền thông tin ở khối tương ứng trên trang (họ tên, số điện thoại, tỉnh, "
           "phường/xã, địa chỉ liên hệ) rồi bấm **Nộp hồ sơ** ạ."),
    "tts": ("Dạ đã chọn {labels}. Công dân điền họ tên, số điện thoại, tỉnh, phường xã và địa chỉ liên hệ trên trang, "
            "rồi bấm Nộp hồ sơ ạ."),
}
BN_POSTAL_MISSING = {
    "md": ("⚠️ Công dân chưa chọn **gửi hồ sơ** hay **nhận kết quả** qua bưu điện. Công dân chọn ở nút dưới, điền thông "
           "tin trên trang rồi bấm **Nộp hồ sơ** lại ạ."),
    "tts": ("Dạ công dân chưa chọn gửi hồ sơ hay nhận kết quả qua bưu điện. Công dân chọn xong, điền thông tin rồi bấm "
            "Nộp hồ sơ lại ạ."),
}
BN_POSTAL_FAILED = {
    "md": ("⚠️ Tôi chưa tích được trên trang. Công dân tích thẳng ô **Gửi hồ sơ qua bưu điện** / **Nhận kết quả qua bưu "
           "điện** giúp tôi ạ."),
    "tts": "Dạ tôi chưa tích được trên trang. Công dân tích thẳng ô gửi hồ sơ hoặc nhận kết quả qua bưu điện giúp tôi ạ.",
}
BN_POINT_MISSING = {
    "md": ("⚠️ Công dân chưa chọn **điểm tiếp nhận** để nhận kết quả. Công dân chọn ở thẻ dưới hoặc trên trang rồi bấm "
           "**Nộp hồ sơ** lại ạ."),
    "tts": "Dạ công dân chưa chọn điểm tiếp nhận để nhận kết quả. Công dân chọn xong rồi bấm Nộp hồ sơ lại ạ.",
}
BN_RESULT_UNREAD = {
    "md": "⚠️ Tôi chưa đọc được nơi nhận kết quả trên trang. Công dân chọn tay trên trang rồi bấm **Nộp hồ sơ** ạ.",
    "tts": "Dạ tôi chưa đọc được nơi nhận kết quả. Công dân chọn tay trên trang rồi bấm Nộp hồ sơ ạ.",
}
BN_RESULT_CHANGED = {
    "md": "✓ Đã chọn nhận kết quả **{label}**. ",
    "tts": "Dạ đã chọn nhận kết quả {label}. ",
}
BN_RESULT_ADDRESS_HINT = {
    "md": " Công dân điền **địa chỉ nhận** (họ tên, số điện thoại, tỉnh, xã, địa chỉ) ngay trên trang rồi bấm **Nộp hồ sơ** ạ.",
    "tts": " Công dân điền địa chỉ nhận ngay trên trang rồi bấm Nộp hồ sơ ạ.",
}
BN_RESULT_FAILED = {
    "md": "⚠️ Tôi chưa chọn được **{label}**. Công dân bấm chọn thẳng trên trang giúp tôi ạ.",
    "tts": "Dạ tôi chưa chọn được {label}. Công dân bấm chọn thẳng trên trang giúp tôi ạ.",
}
BN_SUBMITTING = {
    "md": "Dạ tôi bấm **Nộp hồ sơ** trên trang ạ.",
    "tts": "Dạ tôi bấm Nộp hồ sơ trên trang ạ.",
}
BN_SUBMIT_SENT = {
    "md": "📨 Tôi đã bấm **Nộp hồ sơ**. Công dân chờ cổng chuyển sang trang hồ sơ đã nộp ạ.",
    "tts": "Dạ tôi đã bấm Nộp hồ sơ. Công dân chờ cổng chuyển sang trang hồ sơ đã nộp ạ.",
}
BN_SUBMIT_FAILED = {
    "md": "⚠️ Hồ sơ **chưa nộp được**{message}.\n\nCông dân xem lại các phần trên trang rồi bấm **Nộp hồ sơ** lại ạ.",
    "tts": "Dạ hồ sơ chưa nộp được. Công dân xem lại các phần trên trang rồi bấm Nộp hồ sơ lại ạ.",
}
FLOW2_NEXT_RESULT_STEP = {
    "md": "Tiếp theo là **{result_step}**, công dân bấm nút dưới hoặc nói **“bước tiếp theo”** ạ.",
    "tts": " Tiếp theo là bước {result_step}, công dân bấm nút bên dưới hoặc nói bước tiếp theo ạ.",
}
FLOW2_NEXT_SUBMIT = {
    "md": "Công dân rà lại lần cuối rồi tự bấm **Nộp hồ sơ / Gửi hồ sơ** trên trang ạ.",
    "tts": " Công dân rà lại lần cuối rồi tự bấm nộp hồ sơ trên trang ạ.",
}
FLOW2_REVIEW_DONE_LEAD = ("✓ Tôi đã hỏi hết các ô còn trống. ", "Dạ tôi đã hỏi hết các ô còn trống. ")
# Vòng chỉ hỏi ô bắt buộc (bản 2) dừng khi tới ô không bắt buộc, dù công dân đã bỏ qua vài ô bắt buộc.
FLOW2_REVIEW_RED_DONE_LEAD = ("✓ Tôi đã hỏi qua các ô bắt buộc. ", "Dạ tôi đã hỏi qua các ô bắt buộc. ")
FLOW2_REVIEW_STOP_LEAD = ("Dạ, tôi dừng hỏi. ", "Dạ tôi dừng hỏi. ")

# Nhãn bước hiển thị trên thanh tiến trình (progress.label) — khớp docs/03a §3.
STEP_LABELS = {
    "greet": "Chọn thủ tục",
    "confirm_procedure": "Xác nhận thủ tục",
    "choose_variant": "Chọn trường hợp",
    "guide_login": "Đăng nhập VNeID",
    "choose_mae_dialog": "Chọn nơi xử lý, trường hợp",
    "consent": "Xin phép xử lý dữ liệu",
    "ask_doc_method": "Cách cung cấp giấy tờ",
    "qr_waiting": "Quét mã QR",
    "collecting_docs": "Gửi giấy tờ",
    "owner_filling": "Điền chủ hồ sơ",
    "owner_waiting_next": "Kiểm tra chủ hồ sơ",
    "choosing_attach_mode": "Cách đính kèm",
    "wallet_reuse": "Dùng lại giấy tờ trên cổng",
    "filling": "Điền hồ sơ",
    "reviewing": "Rà soát",
    "attaching": "Đính kèm",
    "done": "Hoàn thành",
}

BCA_AGENCY_STEP_LABEL = "Chọn cơ quan thực hiện"
BCA_CASE_STEP_LABEL = "Chọn trường hợp"

# Thứ tự bước cho progress.step (1-based).
STEP_ORDER = [
    "greet", "confirm_procedure", "choose_variant", "guide_login", "choose_mae_dialog", "consent",
    "ask_doc_method", "qr_waiting", "collecting_docs", "choosing_attach_mode", "owner_filling",
    "owner_waiting_next", "filling", "reviewing", "attaching", "done",
]
# Số "Bước X/Y" công dân thấy tính theo chặng, không theo STEP_ORDER: mỗi thủ tục chỉ đi qua một phần
# của 16 trạng thái nên đếm theo trạng thái sẽ nhảy cóc (4/16 → 13/16). Nhãn vẫn là tên trạng thái.
STEP_PHASES = [
    ("greet", "confirm_procedure", "choose_variant"),
    ("guide_login", "choose_mae_dialog"),
    ("consent", "ask_doc_method", "qr_waiting", "collecting_docs", "choosing_attach_mode"),
    ("owner_filling", "owner_waiting_next", "filling", "reviewing"),
    ("attaching", "done"),
]


# ── Giọng nói toàn trình ─────────────────────────────────────────────────────────────────────
# Nhãn cho các nút TRÊN CARD khi đưa vào danh sách "nút đang hiện" của bộ phân loại (chip thì dùng
# chính nhãn chip). Chỉ dành cho LLM + câu "nói được gì", không hiển thị thành nút.
VOICE_CONSENT_AGREE = "Đồng ý cho xử lý dữ liệu và tự động điền"
VOICE_CONSENT_DECLINE = "Không đồng ý, tự nhập"
VOICE_DOC_OPTION = {
    "qr": "Chụp giấy tờ bằng điện thoại (quét mã QR)",
    "scan": "Scan tại quầy hoặc chọn tệp có sẵn trong máy",
}

OWNER_RESEND_DOCS_CTA = "📷 Gửi lại giấy tờ"

# Câu gõ/nói không ra việc gì ở bước đang làm. options_* là nhãn các nút đang hiện.
VOICE_NOT_UNDERSTOOD = {
    "md": "Tôi chưa hiểu ý ạ. Công dân nói lại ngắn gọn, hoặc bấm nút trên màn hình.",
    "tts": "Dạ, tôi chưa hiểu. Công dân nói lại ngắn gọn, hoặc bấm nút trên màn hình ạ.",
}
VOICE_NOT_UNDERSTOOD_OPTIONS = {
    "md": "Tôi chưa hiểu ý ạ. Ở bước này công dân có thể nói: {options_md}.",
    "tts": "Dạ, tôi chưa hiểu. Công dân có thể nói: {options_tts}.",
}

# Sửa nơi làm bằng lời: tên xã nghe được khớp nhiều xã / không trọn tên. options_* là tên xã.
PLACE_WARD_UNCLEAR = {
    "md": "Dạ, phường/xã nào ạ?\n\n{options_md}",
    "tts": "Dạ, có phải {options_tts} không ạ? Công dân bấm chọn, hoặc nói lại tên xã.",
}
PLACE_ASK_WARD = {
    "md": "Dạ, công dân muốn làm ở **phường/xã nào** ạ? Công dân nói tên phường/xã, hoặc chọn trên thẻ bên dưới.",
    "tts": "Dạ, công dân muốn làm ở phường xã nào ạ? Công dân nói tên phường xã, hoặc chọn trên thẻ bên dưới.",
}
PLACE_NOT_HEARD = {
    "md": "Dạ tôi chưa nghe rõ ạ. Công dân nói lại **tên phường/xã** hoặc **làm cho ai**, hoặc chọn bên dưới.",
    "tts": "Dạ, tôi chưa nghe rõ. Công dân nói lại tên phường xã, hoặc làm thủ tục cho ai ạ.",
}

# ── Bổ sung ô còn trống ngay trên tờ khai eForm (chat/field_review) ──
# Nhãn ô lấy NGUYÊN VĂN từ tờ khai. Chế độ Mông chỉ chạy ở thủ tục khai HMONG_LABELS (nhãn ô tiếng Mông theo tên ô).
# Lời đọc KHÔNG ngắt dấu phẩy thành mẩu quá ngắn (TTS dễ đọc vấp); *_tts của nhãn đã bỏ dấu phẩy và "/".
# Mỗi bong bóng một thông tin: kết quả ô trước / lời mở đầu / câu hỏi ô kế tiếp hiện riêng.
FR_CHIP = "📝 Bổ sung các thông tin còn thiếu"
# Mô tả cho bộ phân loại câu nói (không hiện, không đọc): nút này cũng là đường SỬA ô đã điền.
FR_CHIP_DESC = "sửa / chỉnh / bổ sung thông tin trên tờ khai, sửa lại tờ khai, hỏi và điền từng ô"
FR_SKIP_CHIP = "⏭️ Bỏ qua ô này"
FR_STOP_CHIP = "⏹️ Dừng bổ sung"
FR_BACK_CHIP = "↩️ Sửa ô vừa điền"
FR_RELOAD_CHIP = "🔄 Tải lại danh sách xã"
# Bước Thông tin chủ hồ sơ đã đủ ô bắt buộc (cổng đổ sẵn từ tài khoản): chưa xin giấy tờ ở đây, sang Kê khai trước.
FR_OWNER_CTA = "Xong, sang bước điền tờ khai →"
# Bước cuối của Kê khai: trợ lý bấm "Xem trước" rồi "Xác nhận" trên cổng thay công dân.
FR_PREVIEW_CHIP = "👁 Xem trước tờ khai"
FR_CONFIRM_CTA = "Xác nhận, sang Thành phần hồ sơ →"
FR_PREVIEW_CLOSE_CHIP = "✏️ Sửa lại tờ khai"
# Vòng hỏi (luồng bản 2) hỏi ô bắt buộc trước; hết ô bắt buộc, sang ô không bắt buộc → báo một lần + nút đi tiếp.
# Quay lại bước trước trên wizard tư pháp (chat/step_back.py, chỉ tiếng Việt — nợ dịch tiếng Mông).
STEP_BACK_CLICK = {
    "md": "↩️ Tôi bấm **Quay lại** bước trước trên cổng ạ.",
    "tts": "Dạ, tôi quay lại bước trước ạ. ",
}
STEP_BACK_NO_BUTTON = {
    "md": "Tôi không thấy nút **Quay lại** trên trang. Công dân bấm giúp nút **Quay lại** ở cuối trang ạ.",
    "tts": "Tôi không thấy nút Quay lại trên trang, công dân bấm giúp nút Quay lại ở cuối trang ạ. ",
}
STEP_BACK_DECLARATION = {
    "md": "↩️ Đã quay lại bước **Kê khai thông tin**. Tôi kiểm tra lại tờ khai…",
    "tts": "Đã quay lại bước kê khai thông tin. ",
}
STEP_BACK_REFILL = {
    "md": "Tờ khai đang trống, tôi điền lại từ giấy tờ đã đọc ạ.",
    "tts": "Tờ khai đang trống, tôi điền lại ạ. ",
}
STEP_BACK_FORM_KEPT = {
    "md": "Tờ khai vẫn giữ thông tin đã điền.",
    "tts": "Tờ khai vẫn giữ thông tin đã điền. ",
}
STEP_BACK_NO_FORM = {
    "md": ("Tôi chưa đọc được tờ khai trên trang. Công dân rà lại rồi bấm **Xem trước tờ khai**, tờ khai bị trống thì "
           "bấm **Điền lại thông tin** ạ."),
    "tts": "Tôi chưa đọc được tờ khai. Công dân rà lại rồi bấm Xem trước tờ khai, tờ khai trống thì bấm Điền lại ạ. ",
}
STEP_BACK_OWNER = {
    "md": ("↩️ Đã quay lại bước **Thông tin chủ hồ sơ**. Công dân sửa nếu cần rồi bấm **Bước tiếp theo** để về Kê khai "
           "ạ."),
    "tts": "Đã quay lại bước thông tin chủ hồ sơ. Công dân sửa nếu cần rồi bấm Bước tiếp theo ạ. ",
}
STEP_BACK_ATTACHMENT = {
    "md": ("↩️ Đã quay lại bước **Thành phần hồ sơ**. Công dân xem lại các giấy tờ đã đính; thiếu tệp thì bấm **Đính kèm "
           "lại**, đủ rồi thì bấm **Bước tiếp theo** ạ."),
    "tts": ("Đã quay lại bước thành phần hồ sơ. Công dân xem lại giấy tờ đã đính, thiếu thì bấm Đính kèm lại, đủ thì bấm "
            "Bước tiếp theo ạ. "),
}
STEP_BACK_ATTACHED_BEFORE = {
    "md": ("Tới bước **Thành phần hồ sơ**. Giấy tờ đã đính ở lượt trước nên tôi không đính lần nữa (tránh trùng tệp). "
           "Thiếu tệp thì bấm **Đính kèm lại**, đủ rồi thì bấm **Bước tiếp theo** ạ."),
    "tts": ("Tới bước thành phần hồ sơ. Giấy tờ đã đính ở lượt trước, thiếu tệp thì bấm Đính kèm lại, đủ thì bấm Bước "
            "tiếp theo ạ. "),
}
STEP_BACK_REATTACH_CHIP = "🔁 Đính kèm lại"
STEP_BACK_REFILL_CHIP = "🔁 Điền lại thông tin"
# Lời cổng nháy ở toast (thiếu dữ liệu, lỗi) khi công dân / cán bộ tự bấm: toast tắt sau vài giây, hay nằm dưới khung
# Trợ lý. {text} là nguyên lời cổng. Chỉ tiếng Việt (portal_alert.py).
PORTAL_ALERT = {
    "md": "⚠️ Cổng báo: **{text}**\n\nCông dân xem lại trên trang giúp tôi ạ.",
    "tts": "Cổng báo: {text}. Công dân xem lại trên trang giúp tôi ạ.",
}
FR_OPTIONAL_PHASE_LEGACY = {
    "md": ("✓ Đã đủ các ô bắt buộc. Tôi hỏi tiếp **{optional} ô không bắt buộc**; công dân muốn xem luôn thì bấm "
           "**Xem trước tờ khai** ạ."),
    "tts": ("Dạ đã đủ các ô bắt buộc. Tôi hỏi tiếp các ô không bắt buộc, công dân muốn xem luôn thì bấm Xem trước tờ "
            "khai ạ. "),
}
FR_OPTIONAL_PHASE_SINGLE = {
    "md": ("✓ Đã đủ các ô bắt buộc. Tôi hỏi tiếp **{optional} ô không bắt buộc**; công dân muốn đi tiếp luôn thì bấm "
           "**Chọn hình thức nhận kết quả** hoặc **Lưu và nộp hồ sơ** ạ."),
    "tts": ("Dạ đã đủ các ô bắt buộc. Tôi hỏi tiếp các ô không bắt buộc, công dân muốn đi tiếp luôn thì bấm Chọn hình "
            "thức nhận kết quả hoặc Lưu và nộp hồ sơ ạ. "),
}
# Giữa vòng hỏi công dân đòi xem trước / sang bước tiếp mà còn ô bắt buộc trống → báo rồi hỏi tiếp ô đang dở.
FR_PROCEED_BLOCKED = {
    "md": ("Tờ khai còn **{required} ô bắt buộc** chưa có thông tin nên {step_md} ạ. Tôi hỏi tiếp ô **{label}** nhé, "
           "công dân muốn tự điền trên tờ khai thì nói **dừng**."),
    "tts": ("Dạ tờ khai còn {required} ô bắt buộc chưa có thông tin nên {step_md} ạ. Tôi hỏi tiếp ô {label_tts} nhé, "
            "công dân muốn tự điền trên tờ khai thì nói dừng."),
}
FR_PROCEED_STEP_LEGACY = "cổng chưa cho xem trước"
FR_PROCEED_STEP_SINGLE = "chưa sang bước nhận kết quả được"
FR_PREVIEW_OPENING = {
    "md": "Dạ tôi bấm **Xem trước** để mở tờ khai ạ.",
    "tts": "Dạ tôi bấm Xem trước để mở tờ khai ạ.",
}
FR_PREVIEW_OPEN = {
    "md": ("👁 Tờ khai đang mở để công dân xem lại.\n\nĐúng hết rồi thì bấm **Xác nhận, sang Thành phần hồ sơ**, "
           "qua trang đó tôi tự đính kèm ạ. Cần sửa thì bấm **Sửa lại tờ khai**."),
    "tts": ("Tờ khai đang mở để công dân xem lại. Đúng hết rồi thì công dân bấm xác nhận để sang thành phần hồ sơ "
            "và tôi sẽ tự đính kèm. Cần sửa thì công dân bấm sửa lại tờ khai ạ."),
}
FR_PREVIEW_MISSING = {
    "md": ("⚠️ Cổng chưa cho xem trước vì còn **{count} ô bắt buộc** chưa điền (ô đỏ trên tờ khai).\n\n"
           "Công dân bấm **Bổ sung các thông tin còn thiếu** để tôi hỏi từng ô ạ."),
    "tts": ("Cổng chưa cho xem trước vì còn {count} ô bắt buộc chưa điền. "
            "Công dân bấm bổ sung các thông tin còn thiếu để tôi hỏi từng ô ạ."),
}
FR_PREVIEW_FAILED = {
    "md": "⚠️ Tôi chưa mở được bản xem trước{message}. Công dân bấm thử lại hoặc bấm **Xem trước** ngay trên trang giúp tôi.",
    "tts": "Tôi chưa mở được bản xem trước. Công dân bấm thử lại hoặc bấm Xem trước ngay trên trang giúp tôi ạ.",
}
FR_CONFIRMING = {
    "md": "Dạ tôi bấm **Xác nhận** để sang **Thành phần hồ sơ** ạ.",
    "tts": "Dạ tôi bấm xác nhận để sang thành phần hồ sơ ạ.",
}
FR_CONFIRM_FAILED = {
    "md": "⚠️ Trang chưa chuyển sang Thành phần hồ sơ{message}. Công dân bấm thử lại giúp tôi ạ.",
    "tts": "Trang chưa chuyển sang thành phần hồ sơ. Công dân bấm thử lại giúp tôi ạ.",
}
# Nút / câu nói lệnh của vòng hỏi từng ô tới khi vòng đã dừng.
FR_LOOP_ENDED = {
    "md": "Vòng hỏi bổ sung đã dừng ạ. Công dân bấm **Bổ sung các thông tin còn thiếu** để tôi hỏi tiếp các ô còn trống.",
    "tts": "Dạ vòng hỏi bổ sung đã dừng. Công dân bấm Bổ sung các thông tin còn thiếu để tôi hỏi tiếp ạ.",
}
FR_PREVIEW_CLOSED = {
    "md": "Dạ tôi đã đóng bản xem trước. Công dân sửa trực tiếp trên tờ khai{review_md}, xong bấm **Xem trước tờ khai** ạ.",
    "tts": "Dạ tôi đã đóng bản xem trước. Công dân sửa trực tiếp trên tờ khai{review_tts}, rồi bấm xem trước tờ khai ạ.",
}
# Tờ khai còn ô trống: sửa xong bản xem trước vẫn quay lại được vòng hỏi từng ô.
FR_PREVIEW_CLOSED_REVIEW = {
    "md": " hoặc bấm **Bổ sung các thông tin còn thiếu** để tôi hỏi từng ô",
    "tts": " hoặc bấm bổ sung các thông tin còn thiếu để tôi hỏi từng ô",
}
FR_OWNER_READY = {
    "md": ("✓ **Thông tin chủ hồ sơ** đã đủ.\n\nCông dân đọc và sửa lại nếu cần, sau đó bấm **\"Bước tiếp theo\"** "
           "hoặc bấm nút bên dưới để sang **Kê khai thông tin** ạ."),
    "tts": ("Dạ thông tin chủ hồ sơ đã đủ. Công dân đọc và sửa lại nếu cần rồi bấm Bước tiếp theo "
            "hoặc bấm nút bên dưới để sang bước kê khai thông tin ạ."),
}
# Nối sau OWNER_FILL_DONE (note=) khi bước chủ hồ sơ có nút sang Kê khai.
FR_OWNER_FILLED_NOTE = {
    "md": "\n\nHoặc bấm nút bên dưới, tôi chuyển sang **Kê khai thông tin** giúp ạ.",
    "tts": " Hoặc bấm nút bên dưới để tôi chuyển sang bước kê khai thông tin ạ.",
}
FR_OWNER_BLOCKED = {
    "md": "⚠️ Trang chưa cho sang bước kê khai{message}.\n\nCông dân kiểm tra các ô có dấu ***** rồi bấm lại nút dưới ạ.",
    "tts": "Dạ trang chưa cho sang bước kê khai. Công dân kiểm tra các ô có dấu sao rồi bấm lại nút bên dưới ạ.",
}
# Câu khi dữ liệu điền về (thay FILL_READY): màu ô là xanh / cam / đỏ, không còn ô vàng.
FR_FILL_READY = {
    "md": "✓ Đã đọc **{count} thông tin**, đang điền vào tờ khai bên trái.",
    "tts": "Dạ tôi đã đọc xong giấy tờ và đang điền vào tờ khai. Công dân chờ tôi một chút ạ.",
}
# Bong bóng riêng sau báo cáo điền khi tờ khai còn ô trống.
FR_FILL_STATS = {
    "md": ("🟩 **{filled}** ô đã điền · 🟧 **{optional}** ô không bắt buộc còn trống · 🟥 **{required}** ô bắt buộc "
           "còn trống\n\nCòn **{empty} ô trống** → bấm **Bổ sung các thông tin còn thiếu** để tôi hỏi từng ô ạ."),
    "tts": " Trên tờ khai còn {empty} ô trống. Công dân bấm nút Bổ sung các thông tin còn thiếu để tôi hỏi lần lượt từng ô ạ.",
}
# Trang nộp một trang (tư pháp mới): điền xong là tự đính kèm → báo số ô trước, mời bổ sung khi đính xong.
FR_FILL_STATS_WAIT = {
    "md": ("🟩 **{filled}** ô đã điền · 🟧 **{optional}** ô không bắt buộc còn trống · 🟥 **{required}** ô bắt buộc "
           "còn trống\n\nĐính kèm xong tôi mời công dân bổ sung các ô trống ạ."),
    "tts": " Trên tờ khai còn {empty} ô trống, đính kèm xong tôi sẽ mời công dân bổ sung ạ.",
}
# Thủ tục chỉ bổ sung ô bắt buộc (registry REQUIRED_ONLY): không đếm / không nhắc ô không bắt buộc.
FR_FILL_STATS_REQUIRED_ONLY = {
    "md": ("🟩 **{filled}** ô đã điền · 🟥 **{required}** ô bắt buộc còn trống\n\nBấm **Bổ sung các thông tin còn "
           "thiếu** để tôi hỏi từng ô ạ."),
    "tts": (" Trên tờ khai còn {required} ô bắt buộc còn trống. Công dân bấm nút Bổ sung các thông tin còn thiếu để tôi "
            "hỏi lần lượt từng ô ạ."),
}
FR_FILL_STATS_WAIT_REQUIRED_ONLY = {
    "md": ("🟩 **{filled}** ô đã điền · 🟥 **{required}** ô bắt buộc còn trống\n\nĐính kèm xong tôi mời công dân bổ "
           "sung các ô bắt buộc ạ."),
    "tts": " Trên tờ khai còn {required} ô bắt buộc còn trống, đính kèm xong tôi sẽ mời công dân bổ sung ạ.",
}
FR_OFFER_AFTER_ATTACH = {
    "md": ("📝 Tờ khai còn **{empty} ô trống** ({required} ô bắt buộc) → bấm **Bổ sung các thông tin còn thiếu** để "
           "tôi hỏi từng ô ạ."),
    "tts": " Tờ khai còn {empty} ô trống, công dân bấm Bổ sung các thông tin còn thiếu để tôi hỏi từng ô ạ.",
}
FR_START = {
    "md": "Tôi hỏi lần lượt từng ô còn trống ạ.",
    "tts": "Tôi sẽ hỏi lần lượt từng ô còn trống ạ. ",
}
# Câu hỏi ô kế tiếp. head_*: dòng mở đầu FR_HEAD (hoặc FR_HEAD_NO_PART cho ô không thuộc phần nào trên tờ khai).
FR_ASK = {
    "md": "{head_md}Ô: **{label}**{where_md}{current_md}{how_md}",
    "tts": "{head_tts}{how_tts}",
}
# Cách trả lời chỉ nhắc ở ô gõ chữ đầu tiên của vòng: nhắc lại mỗi ô thành điệp khúc, nghe dài mà không thêm ý.
FR_ASK_HOW = {"md": "\n\nCông dân nói hoặc gõ giúp tôi ạ.", "tts": "Công dân nói hoặc gõ giúp tôi ạ."}
# lead: "Đầu tiên là" (ô đầu của vòng) / "Tiếp theo đến" (các ô sau).
# Dấu phẩy sau tên phần: tên phần dài nối thẳng vào "ô …" nghe liền một cụm, khó tách phần với ô.
FR_HEAD = {"md": "{lead} ", "tts": "{lead} phần {where_tts}, ô {label_tts}. "}
FR_HEAD_NO_PART = {"md": "{lead} ", "tts": "{lead} ô {label_tts}. "}
# Quay lại sửa một ô: bong bóng trên đã nói "Quay lại ô … để sửa" → không nhắc lại phần / tên ô.
FR_HEAD_BACK = {"md": "", "tts": ""}
FR_LEAD_FIRST = "Đầu tiên là"
FR_LEAD_NEXT = "Tiếp theo đến"
# Chữ hiển thị một dòng "Tiếp theo đến Ô: <ô> (<phần>)"; tên phần chỉ đọc khi sang phần mới.
FR_WHERE_MD = " ({where})"
FR_CURRENT_MD = "\n\nĐang điền: **{value}**"
# Ô ít lựa chọn (≤ 6): đọc luôn các lựa chọn và hiện nút bấm chọn. choices_* là nhãn NGUYÊN VĂN trên tờ khai.
FR_ASK_CHOICES = {
    "md": ("{head_md}Ô: **{label}**{where_md}{current_md}\n\n{choices_md}\n\n"
           "Công dân bấm chọn bên dưới, hoặc nói / gõ giúp tôi ạ.{extra_md}"),
    "tts": ("{head_tts}Công dân chọn {choices_tts} ạ. "
            "Công dân bấm chọn bên dưới hoặc nói hoặc gõ giúp tôi.{extra_tts}"),
}
# Ô Quốc gia / Quốc tịch (danh sách cả trăm nước): hỏi Việt Nam hay nước khác.
FR_ASK_COUNTRY = {
    "md": "{head_md}Ô: **{label}**{where_md}{current_md}\n\nCông dân nói hoặc gõ tên nước giúp tôi ạ.",
    "tts": "{head_tts}Công dân nói hoặc gõ tên nước giúp tôi ạ.",
}
# Ô Xã: Tỉnh đã có nhưng cổng không nạp danh sách xã (extension đã tự chọn lại tỉnh mà vẫn rỗng).
FR_ASK_WARDS_FAILED = {
    "md": ("{head_md}Ô: **{label}**{where_md}\n\n⚠️ Cổng chưa tải được danh sách xã của **{province}**. "
           "Công dân bấm **Tải lại danh sách xã** hoặc bỏ qua ô này ạ."),
    "tts": ("{head_tts}Cổng chưa tải được danh sách xã của {province_tts}. "
            "Công dân bấm tải lại danh sách xã hoặc bỏ qua ô này giúp tôi."),
}
FR_APPLIED = {
    "md": "✓ Đã điền **{label}** · *{where}*: {value}",
    # Chữ đã ghi tên ô + giá trị; đọc lại cả phần lẫn ô trước câu hỏi ô kế tiếp thì quá dài.
    "tts": "Dạ tôi đã điền xong. ",
}
FR_APPLIED_NO_PART = {
    "md": "✓ Đã điền **{label}**: {value}",
    "tts": "Dạ tôi đã điền xong. ",
}
# Ô Đề nghị cấp bản sao: nói kèm số bản thì chọn Có rồi điền luôn ô số lượng (hiện sau khi chọn Có).
FR_COPY_COUNT_HINT = {
    "md": "\n\nCần bản sao thì nói luôn số bản, vd **\"có, 2 bản\"** ạ.",
    "tts": " Cần bản sao thì công dân nói luôn số bản, ví dụ có, hai bản ạ.",
}
FR_COPY_VALUE = "{choice}, {count} bản"
# Ô tích có lựa chọn "Khác" kèm ô ghi chữ: ô ghi chữ chỉ hiện sau khi tích nên phải nghe luôn phần cụ thể.
FR_OTHER_TEXT_HINT = {
    "md": "\n\nNếu là **{option}** thì công dân nói rõ luôn cụ thể là gì giúp tôi ạ.",
    "tts": " Nếu là {option_tts} thì công dân nói rõ luôn cụ thể là gì giúp tôi ạ.",
}
FR_OTHER_VALUE = "{choice}: {text}"
FR_COPY_COUNT_FAILED = {
    "md": "✓ Đã điền **{label}**: {choice} · ⚠️ chưa điền được số lượng bản sao, tôi sẽ hỏi lại ô số lượng ạ.",
    "tts": "Dạ tôi đã chọn {choice} nhưng chưa điền được số lượng bản sao, tôi sẽ hỏi lại ô số lượng ạ. ",
}
FR_APPLY_FAILED = {
    "md": "⚠️ Tôi chưa điền được ô **{label}**, công dân điền tay trên trang giúp tôi.",
    "tts": "Tôi chưa điền được ô {label_tts} nên công dân điền tay trên trang giúp tôi. ",
}
FR_SKIPPED = {
    "md": "↷ Bỏ qua ô **{label}**.",
    "tts": "Dạ tôi bỏ qua ô {label_tts}. ",
}
FR_BACK = {
    "md": "↩️ Quay lại ô **{label}** để sửa.",
    "tts": "Dạ tôi quay lại ô {label_tts} để công dân sửa. ",
}
FR_NO_BACK = {
    "md": "Chưa có ô nào vừa điền để sửa ạ.",
    "tts": "Dạ hiện chưa có ô nào vừa điền để sửa. ",
}
FR_UNCLEAR = {
    "md": "Tôi chưa nghe rõ ạ. Công dân nói lại **{label}**{hint} giúp tôi.",
    "tts": "Dạ tôi chưa nghe rõ. Công dân nói lại ô {label_tts} giúp tôi ạ.",
}
# ── Vòng bổ sung bản 2 (agent điều phối + agent chuyên môn) — chỉ chạy tiếng Việt ──
# Đọc lại giá trị vừa điền ngay trong lời nói để công dân nghe thấy và sửa được liền ("sai rồi, là …").
# Chỉ hiện, không đọc: cả lượt điền đọc một câu FR2_APPLIED_DONE.
FR2_APPLIED = {"md": "✓ Đã điền **{label}**{where_md}: {value}", "tts": ""}
FR2_CONFIRM = {
    "md": "Tôi nghe là:\n{lines_md}\n\nĐúng không ạ?",
    "tts": "Tôi nghe là {lines_tts}. Đúng không ạ?",
}
# Một câu có ô nghe được và ô còn thiếu: đọc lại phần đã nghe (chưa điền) kèm câu hỏi phần còn thiếu.
FR2_HEARD_ASK = {
    "md": "Tôi nghe là:\n{lines_md}\n\n{question_md}",
    "tts": "Tôi nghe là {lines_tts}. {question_tts}",
}
FR2_CONFIRM_LINE_MD = "- **{label}**{where_md}: {value}"
FR2_COPY_COUNT_LABEL = "Số lượng bản sao"
# Tới ô mà công dân đã nói trước thông tin (lúc trả lời ô khác): gợi ý giá trị đã nghe, chờ xác nhận.
FR2_SUGGEST = {
    "md": "💡 Tôi thấy công dân đã nói thông tin là \"**{value}**\", đúng không ạ?",
    "tts": "Tôi thấy công dân đã nói thông tin là {value_tts}, đúng không ạ?",
}
# Đọc một lần sau cả lượt điền thay cho đọc lại từng ô (màn hình vẫn hiện từng ô kèm giá trị).
FR2_APPLIED_DONE = {"md": "", "tts": "Đã điền xong. "}
FR2_CONFIRM_YES_CHIP = "✓ Đúng rồi"
FR2_CONFIRM_NO_CHIP = "✗ Chưa đúng"
FR2_SAY_AGAIN = {
    "md": "Dạ, công dân nói lại **{label}** giúp tôi ạ.",
    "tts": "Dạ, công dân nói lại {label_tts} giúp tôi ạ.",
}
FR2_UNCLEAR = {
    "md": "Tôi chưa rõ ý công dân ạ. Công dân nói lại giúp tôi, hoặc bấm nút bên dưới.",
    "tts": "Dạ tôi chưa rõ ý. Công dân nói lại giúp tôi ạ.",
}
# Ngày đọc liền chia được nhiều cách ("hai mươi một một hai không không hai" → 21/01/2002 hay 20/11/2002).
FR2_DATE_WHICH = "Công dân nói {dates} ạ?"
FR2_RESTORE_EMPTY = {
    "md": "Ô **{label}** trước đó còn trống. Công dân nói giá trị đúng, hoặc sửa thẳng trên tờ khai giúp tôi ạ.",
    "tts": "Ô {label_tts} trước đó còn trống. Công dân nói giá trị đúng giúp tôi ạ.",
}
FR2_LIST_NOT_LOADED = {
    "md": ("Danh sách của ô **{label}** trên tờ khai chưa tải được nên tôi chưa chọn được \"**{value}**\". Công dân chọn "
           "tay trên tờ khai, hoặc bấm **Bỏ qua ô này** ạ."),
    "tts": ("Danh sách của ô {label_tts} trên tờ khai chưa tải được nên tôi chưa chọn được {value_tts}. Công dân chọn tay "
            "trên tờ khai, hoặc bấm Bỏ qua ô này ạ."),
}
FR2_CHOICE_MISSING = {
    "md": "Tôi chưa thấy lựa chọn công dân nói trong danh sách của ô **{label}**. Công dân nói lại giúp tôi ạ.",
    "tts": "Tôi chưa thấy lựa chọn đó trong danh sách của ô {label_tts}. Công dân nói lại giúp tôi ạ.",
}
# ── Sửa tự do ô bất kỳ trên tờ khai bằng lời / gõ (field_review FREE_EDIT) — chỉ tiếng Việt ──
# Mỗi ô vừa sửa: hiện và đọc lại giá trị mới để công dân nghe thấy, sai thì nói sửa tiếp.
FR_EDIT_APPLIED = {
    "md": "✏️ Đã sửa **{label}**{where_md}: {value}",
    "tts": "Đã sửa {label_tts} thành {value_tts}. ",
}
FR_EDIT_MORE = {
    "md": "Công dân cần sửa ô nào nữa thì cứ nói hoặc gõ tên ô và thông tin đúng ạ.",
    "tts": "Cần sửa ô nào nữa, công dân cứ nói tên ô và thông tin đúng ạ.",
}
FR_EDIT_HOW = {
    "md": ("Công dân nói hoặc gõ **tên ô** cần sửa và **thông tin đúng**, ví dụ: *“sửa ngày sinh của người mẹ là ngày 11 "
           "tháng 12 năm 1999”* ạ."),
    "tts": "Công dân nói tên ô cần sửa và thông tin đúng, ví dụ sửa ngày sinh của người mẹ là ngày 11 tháng 12 năm 1999 ạ.",
}
# Nhắc một lần ở khung kết luận sau điền + đính.
FR_EDIT_HINT = {
    "md": ("✏️ Thấy ô nào chưa đúng, công dân cứ **nói hoặc gõ** để tôi sửa, ví dụ: *“sửa ô ngày sinh thành ngày 11 tháng "
           "12 năm 1999”*."),
    "tts": "Thấy ô nào chưa đúng, công dân cứ nói tên ô và thông tin đúng để tôi sửa ạ.",
}
FR_EDIT_STOP_CHIP = "⏹️ Thôi, không sửa nữa"
# Ô cổng khoá (thông tin người nộp lấy theo tài khoản VNeID, ô cổng tự tra CSDL…): trợ lý không sửa được, không sửa ô
# khác thay.
FR_EDIT_LOCKED = {
    "md": ("🔒 Ô **{label}**{where_md} đã bị cổng khoá (cổng tự lấy thông tin này), tôi không sửa được ạ. Nếu thông tin "
           "chưa đúng, công dân kiểm tra lại tài khoản đăng nhập hoặc liên hệ cán bộ tiếp nhận ạ."),
    "tts": ("Ô {label_tts} đã bị cổng khoá nên tôi không sửa được ạ. Nếu thông tin chưa đúng, công dân kiểm tra lại tài "
            "khoản đăng nhập hoặc liên hệ cán bộ tiếp nhận ạ. "),
}
# Ô số (điện thoại, số định danh, số giấy tờ): nghe được dãy số nhưng thiếu / thừa chữ số.
FR_DIGITS_SHORT = {
    "md": "Tôi nghe được **{count} số** ({heard}), ô **{label}** cần đủ **{need} số** ạ. Công dân đọc lại chậm "
          "từng số giúp tôi.",
    "tts": "Dạ tôi mới nghe được {count} số, ô {label_tts} cần đủ {need} số. Công dân đọc lại chậm từng số giúp tôi ạ.",
}
# Ô số điện thoại: đọc đủ số chữ số nhưng không bắt đầu bằng số 0 → sai dạng, không phải thiếu số.
FR_PHONE_FORMAT = {
    "md": "Tôi nghe được **{heard}**, nhưng **{label}** phải **bắt đầu bằng số 0** ạ. Công dân đọc lại cả số, bắt đầu "
          "từ số 0 giúp tôi.",
    "tts": "Dạ tôi nghe được số này, nhưng {label_tts} phải bắt đầu bằng số không. Công dân đọc lại cả số, bắt đầu từ số "
           "không giúp tôi ạ.",
}
FR_DATE_HINT = " (đủ ngày, tháng, năm, vd 12/04/1978)"
FR_YEAR_HINT = " (ngày, tháng, năm, hoặc chỉ năm, vd 1978)"
FR_PARTIAL_DATE_HINT = " (ngày tháng năm, tháng năm, hoặc chỉ năm, vd 05/03/1978, 03/1978 hoặc 1978)"
FR_OPTION_HINT = " (đúng một lựa chọn trong danh sách của ô)"
# Hết ô trống / công dân dừng. missing_note: còn ô bắt buộc chưa có thông tin.
FR_DONE = {
    "md": ("✓ Tôi đã hỏi hết các ô còn trống.{missing_note}\n\nCông dân kiểm tra lại tờ khai, sau đó bấm **Xem trước** để xem trước tờ khai đã điền, nếu đúng rồi thì "
           "bấm **Xác nhận** để chuyển sang **Thành phần hồ sơ**, qua trang đó tôi tự đính kèm ạ."),
    "tts": ("Dạ tôi đã hỏi xong các ô còn trống. Công dân kiểm tra lại tờ khai rồi bấm Xem trước để xem tờ khai đã điền. "
            "Nếu đúng rồi thì công dân bấm Xác nhận để chuyển sang thành phần hồ sơ và tôi sẽ tự đính kèm ạ."),
}
FR_STOPPED = {
    "md": ("Dạ, tôi dừng hỏi các ô còn lại.{missing_note}\n\nCông dân kiểm tra lại tờ khai, sau đó bấm **Xem trước** để xem trước tờ khai đã điền, nếu đúng rồi thì "
           "bấm **Xác nhận** để chuyển sang **Thành phần hồ sơ**, qua trang đó tôi tự đính kèm ạ."),
    "tts": ("Dạ tôi dừng hỏi các ô còn lại. Công dân kiểm tra lại tờ khai rồi bấm Xem trước để xem tờ khai đã điền. "
            "Nếu đúng rồi thì công dân bấm Xác nhận để chuyển sang thành phần hồ sơ và tôi sẽ tự đính kèm ạ."),
}
FR_DONE_SINGLE_PAGE = {
    "md": ("✓ Tôi đã hỏi hết các ô còn trống.{missing_note}\n\nCông dân kiểm tra lại tờ khai, sau đó bấm **Chọn hình "
           "thức nhận kết quả** để chọn cách nhận kết quả rồi **Lưu và nộp hồ sơ** ạ."),
    "tts": ("Dạ tôi đã hỏi xong các ô còn trống. Công dân kiểm tra lại tờ khai, sau đó bấm Chọn hình thức nhận kết quả "
            "rồi Lưu và nộp hồ sơ ạ."),
}
FR_STOPPED_SINGLE_PAGE = {
    "md": ("Dạ, tôi dừng hỏi các ô còn lại.{missing_note}\n\nCông dân kiểm tra lại tờ khai, sau đó bấm **Chọn hình "
           "thức nhận kết quả** để chọn cách nhận kết quả rồi **Lưu và nộp hồ sơ** ạ."),
    "tts": ("Dạ tôi dừng hỏi các ô còn lại. Công dân kiểm tra lại tờ khai, sau đó bấm Chọn hình thức nhận kết quả "
            "rồi Lưu và nộp hồ sơ ạ."),
}
FR_MISSING_NOTE = " Còn **{count} ô bắt buộc** chưa có thông tin."

# ── Hỏi bổ sung ô còn trống ở bước Thông tin chủ hồ sơ (chat/owner_review.py) ──────────────────────────────
# Chỉ bật ở tiếng Việt (chế độ Mông giữ câu "công dân tự điền" cũ) nên chưa có twin bên script_mong.
OR_FILLED = {"md": "✓ Đã điền **{completed}** từ giấy tờ.", "tts": "Dạ, tôi đã điền {completed}. "}
OR_START = {
    "md": "Còn **{count} thông tin** giấy tờ không ghi, tôi hỏi nhanh ạ. Không có thì công dân nói **bỏ qua**.",
    "tts": "Còn {count} thông tin giấy tờ không ghi, tôi hỏi nhanh ạ. ",
}
OR_QUESTIONS = {
    "issueDate": {"md": "**Ngày cấp** căn cước là ngày nào ạ?", "tts": "Ngày cấp căn cước là ngày nào ạ?"},
    "issuePlace": {"md": "**Nơi cấp** căn cước là cơ quan nào ạ?", "tts": "Nơi cấp căn cước là cơ quan nào ạ?"},
    "phoneNumber": {"md": "**Số điện thoại** của công dân là số nào ạ?",
                    "tts": "Số điện thoại của công dân là số nào ạ?"},
    "detailedAddress": {"md": "**Địa chỉ chi tiết** (số nhà, đường, thôn/tổ…) của công dân là gì ạ?",
                        "tts": "Địa chỉ chi tiết của công dân là gì ạ?"},
}
OR_ASK = {"md": "📝 {question_md}\n\nCông dân nói hoặc gõ giúp tôi ạ.", "tts": "{question_tts} Công dân nói hoặc gõ giúp tôi."}
# Nhãn ngắn trên nút, cùng thứ tự với ISSUE_PLACE_OPTIONS (owner_info/schema.py) — nút gửi số thứ tự, không gửi chữ.
OR_ISSUE_PLACE_CHIPS = (
    "Cục CS ĐKQL cư trú và DLQG về dân cư",
    "Cục CS QLHC về TTXH",
    "Bộ Công an",
    "Cục Quản lý xuất nhập cảnh",
)
OR_STOP_CHIP = "⏹️ Để công dân tự điền trên trang"
OR_APPLYING = {"md": "✓ **{label}**: {value}", "tts": "Dạ, tôi điền {label}. "}
OR_ISSUE_PLACE_DERIVED = {
    "md": "\n\n✓ **Nơi cấp** theo ngày cấp: {place} — sai thì công dân sửa trên trang giúp tôi.",
    "tts": "Nơi cấp tôi điền theo ngày cấp, sai thì công dân sửa trên trang giúp tôi. ",
}
OR_COMPLETE = {"md": "✓ **Thông tin chủ hồ sơ** đã đủ.", "tts": "Dạ, thông tin chủ hồ sơ đã đủ."}
OR_LEFT = {
    "md": "Còn thiếu **{missing}**, công dân tự điền trên trang giúp tôi.",
    "tts": "Dạ, còn thiếu {missing}, công dân tự điền trên trang giúp tôi.",
}
OR_NEXT_HINT = {
    "md": "\n\nCông dân đọc lại, còn sửa gì cứ sửa trên trang → bấm nút dưới để sang **{attachment_step}** ạ.",
    "tts": " Công dân đọc lại, còn sửa gì cứ sửa, rồi bấm nút bên dưới ạ.",
}
# Thủ tục tư pháp form cũ: bước sau chủ hồ sơ là Kê khai (tên bước đúng chữ trên cổng).
OR_DECLARATION_STEP = "Kê khai thông tin"
OR_SAVE_CHIP = "💾 Lưu vào Thông tin định danh của công dân"
OR_SAVED = {
    "md": "✓ Đã lưu vào **Thông tin định danh** của công dân — lần sau cổng tự điền sẵn.\n\nBấm nút dưới để sang bước tiếp ạ.",
    "tts": "Dạ, tôi đã lưu vào thông tin định danh của công dân. Bấm nút bên dưới để sang bước tiếp ạ.",
}
OR_SAVE_FAILED = {
    "md": ("⚠️ Tôi chưa lưu được ({error}). Công dân tick ô **Lưu thông tin mới sửa đổi…** trên trang rồi bấm "
           "**Xác nhận** giúp tôi, hoặc bỏ qua và bấm nút dưới ạ."),
    "tts": "Dạ, tôi chưa lưu được. Công dân tự tick ô lưu thông tin trên trang rồi bấm xác nhận, hoặc bấm nút bên dưới ạ.",
}

# ── Kết quả đính kèm theo từng tệp (chat/attach_files.py, extension khai supportsAttachFileReport) ──
# Chỉ bản tiếng Việt: chế độ tiếng Mông giữ câu báo cũ (attach_files.enabled tắt khi lang=hmong).
ATTACH_FILES_DONE = {
    "md": "✅ Đã đính kèm thành công **{attached}/{total} tệp** vào hồ sơ.",
    "tts": "Dạ, tôi đã đính kèm được {attached} trên {total} tệp. Còn {failed} tệp chưa đính được, công dân xem danh sách "
           "bên dưới ạ.",
}
ATTACH_FILES_FAILED_TITLE = "❗ Có {failed} tệp chưa đính kèm được:"
ATTACH_FILES_HINT_RETRY = ("Công dân bấm **🔁 Đính lại các tệp lỗi** — tệp đã đính tôi giữ nguyên, hoặc tự đính các tệp "
                           "này trên trang ạ.")
ATTACH_FILES_HINT_AGAIN = "Công dân bấm **Đính kèm lại** để tôi thử lần nữa, hoặc tự đính các tệp này trên trang ạ."
ATTACH_FILES_HINT_SPLIT = "Công dân mở đúng hồ sơ ở tab tương ứng và tự đính các tệp này ạ."
ATTACH_FILES_CARD = {
    "viewAttachedLabel": "📄 Xem các tệp đã đính kèm",
    "attachedListTitle": "Tệp đã đính kèm thành công",
    "failedListTitle": "Tệp chưa đính kèm được",
    "viewAllLabel": "Xem tất cả",
    "dossierLabel": "Hồ sơ",
    "countUnit": "tệp",
    "maxLines": 5,
}
# Nhóm lý do do extension xếp từ lỗi kỹ thuật — người dân chỉ thấy câu dưới đây, không thấy mã lỗi.
ATTACH_FILES_REASONS = {
    "too_large": "Tệp vượt dung lượng cổng cho phép",
    "corrupt": "Tệp bị hỏng, không mở được",
    "portal": "Cổng chưa nhận tệp, vui lòng thử lại",
    "network": "Mạng chập, chưa gửi được",
    "no_slot": "Chưa tìm thấy mục phù hợp trên cổng",
    "other": "Chưa đính kèm được, vui lòng thử lại",
}
ATTACH_FILES_RETRY_LABEL = "🔁 Đính lại các tệp lỗi"
ATTACH_FILES_RETRY = {
    "md": "📎 Tôi đính lại các tệp còn lỗi, tệp đã có trên hồ sơ tôi giữ nguyên ạ.",
    "tts": "Dạ, tôi đính lại các tệp còn lỗi ạ.",
}

# ── Trợ lý hộ kinh doanh (chat/hkd_tro_ly): thành lập hộ kinh doanh bằng hỏi đáp, đi theo từng khối trên cổng ──
# Luồng chỉ chạy tiếng Việt (tắt ở chế độ Mông) nên chưa có twin trong script_mong.
HKD_NO_DOCS_LABEL = "🗣️ Không có giấy tờ · Đăng ký bằng lời với trợ lý"
HKD_START = {
    "md": ("Dạ, tôi sẽ đi lần lượt từng khối trên trang, trỏ vào từng ô và hỏi; công dân trả lời bằng lời nói hoặc gõ, "
           "tôi điền ngay. Câu nào không bắt buộc, không muốn trả lời cứ nói \"bỏ qua\" ạ.\n\n"),
    "tts": "Dạ, tôi sẽ đi lần lượt từng khối trên trang, hỏi đến ô nào tôi điền ngay ô đó ạ. ",
}
HKD_REVIEW_START = {
    "md": ("Tôi đã đọc giấy tờ. 💾 Tôi điền và lưu luôn các khối theo giấy tờ, xong tôi báo những ô còn thiếu; công dân "
           "chưa bấm gì trên trang ạ."),
    "tts": "Dạ, tôi đã đọc giấy tờ. Tôi điền luôn các khối theo giấy tờ, xong tôi báo những ô còn thiếu ạ.",
}
HKD_MISSING_LIST = {
    "md": ("✓ Tôi đã điền và lưu các khối theo giấy tờ. Còn thiếu một số thông tin, công dân xem chi tiết bên dưới ạ:"
           "\n\n{rows}\n\nCông dân nói **\"bổ sung thông tin\"** hoặc bấm **Bổ sung các thông tin còn thiếu**, tôi hỏi lần "
           "lượt từng ô ạ."),
    "tts": ("Tôi đã điền các khối theo giấy tờ. Còn thiếu một số thông tin, công dân xem chi tiết trên màn hình. Công dân "
            "nói bổ sung thông tin, hoặc bấm Bổ sung các thông tin còn thiếu, tôi hỏi lần lượt từng ô ạ."),
}
HKD_FILL_ALL_PARTIAL = {"md": "⚠️ Có khối chưa lưu được ({error}). ", "tts": "Có khối chưa lưu được. "}
HKD_BLOCK_OPEN = {
    "md": "📂 Đã vào khối **{label}**. Ở khối này công dân cung cấp cho tôi {items} ạ.\n\n",
    "tts": "Đã vào khối {label}. Ở khối này công dân cung cấp cho tôi {items} ạ. ",
}
HKD_BLOCK_OPEN_PLAIN = {"md": "📂 Đã vào khối **{label}**.\n\n", "tts": "Đã vào khối {label}. "}
# Câu mở khối: khối còn nhiều mục phải hỏi → nói gọn theo khối; còn đúng một mục → nói tên mục đó.
HKD_INTRO_BLOCKS = {
    "dia-chi": "địa chỉ kinh doanh và các thông tin liên quan",
    "ten-ho-kinh-doanh": "tên hộ kinh doanh và các thông tin liên quan",
    "chu-ho-kinh-doanh": "thông tin về chủ hộ kinh doanh",
    "thong-tin-ve-thue": "thông tin về thuế",
}
HKD_INTRO_ITEMS = {
    "dia_chi_kd": "địa chỉ kinh doanh", "dien_thoai": "số điện thoại", "email": "email", "fax": "số fax",
    "website": "website", "khong_kd_tru_so": "có kinh doanh tại địa chỉ đó không",
    "nganh-nghe-kinh-doanh": "các ngành nghề kinh doanh", "ten_ho": "tên hộ kinh doanh",
    "ten_nuoc_ngoai": "tên tiếng nước ngoài", "ten_viet_tat": "tên viết tắt", "chu_ho_la_ban": "ai là chủ hộ",
    "chu_ho_ho_ten": "họ tên chủ hộ", "chu_ho_gioi_tinh": "giới tính", "chu_ho_ngay_sinh": "ngày sinh",
    "chu_ho_so_dinh_danh": "số định danh", "chu_the": "hộ do một mình chủ hộ hay cả gia đình thành lập",
    "noi_o": "nơi ở hiện tại của chủ hộ",
    "thong-tin-ve-thanh-vien": "thông tin các thành viên hộ gia đình",
    "von": "vốn kinh doanh", "dia_chi_thue": "địa chỉ nhận thông báo thuế",
    "dia_chi_thue_khac": "địa chỉ nhận thông báo thuế", "ngay_bat_dau": "ngày bắt đầu kinh doanh",
    "so_lao_dong": "số lao động", "nguoi_nop_noi_o": "nơi ở của người nộp",
    "kiem_tra_ten": "kiểm tra trùng tên hộ kinh doanh", "nguoi-nop-ho-so": "chọn người nộp (sao chép thông tin tài khoản)",
    "thong-tin-uy-quyen": "lưu thông tin ủy quyền", "ten_ho_giu": "giữ hay đổi tên hộ kinh doanh",
    "ten_nuoc_ngoai_giu": "giữ hay đổi tên tiếng nước ngoài",
}
HKD_BLOCK_SAVING = {"md": "💾 Tôi đang lưu khối **{label}**, công dân chưa bấm gì trên trang ạ.",
                    "tts": "Tôi đang lưu khối {label}, công dân chưa bấm gì trên trang ạ."}
HKD_BLOCK_SAVED = {"md": "✓ Đã lưu khối **{label}**.\n\n", "tts": "Đã lưu khối {label}. "}
HKD_BLOCK_CONFIRM = {
    "md": ("Khối **{label}** tôi đã điền:\n\n{rows}\n\nĐúng thì bấm **Lưu khối này**; sai chỗ nào cứ nói, ví dụ "
           "\"sửa số điện thoại thành …\", tôi sửa ngay ạ."),
    "tts": "Tôi đã điền xong khối {label}. Công dân xem lại trên trang, đúng thì bấm Lưu khối này, sai chỗ nào cứ nói ạ.",
}
HKD_BLOCK_SAVE_LABEL = "✅ Lưu khối này"
HKD_DOCX_LABEL = "📄 Tải tờ khai bản giấy (docx)"
HKD_ATTACH_DOCS_LABEL = "📎 Đính kèm giấy tờ (gồm tờ khai đã ký)"
HKD_ATTACH_DOCS_DONE_LABEL = "📎 Đính kèm giấy tờ"
HKD_ATTACH_DOCS_INTRO = {
    "md": "📎 Công dân **ký tờ khai bản giấy**, rồi gửi tờ khai đã ký cùng các giấy tờ kèm theo để tôi đính vào hồ sơ ạ.\n\n",
    "tts": "Công dân ký tờ khai bản giấy, rồi gửi tờ khai đã ký cùng các giấy tờ kèm theo để tôi đính vào hồ sơ ạ. ",
}
# Chưa tải tờ khai bản giấy: chỉ đính giấy tờ kèm theo (căn cước, hợp đồng thuê nhà…).
HKD_WAIT_BLOCK = "lưu khối **{label}**"
HKD_WAIT_ALL = "điền các khối lên trang"
HKD_WAIT_PREPARE = "chuẩn bị hồ sơ"
HKD_RETRY_LABEL = "🔁 Thử lại"
HKD_STILL_WAITING = {"md": "⏳ Tôi đang {what}, công dân chờ chút ạ.",
                     "tts": "Dạ, tôi đang làm, công dân chờ chút ạ."}
HKD_STUCK = {
    "md": "⏳ Trang chưa báo lại kết quả {what}. Công dân bấm **Thử lại** để tôi làm lại bước này ạ.",
    "tts": "Dạ, trang chưa báo lại kết quả. Công dân bấm Thử lại để tôi làm lại bước này ạ.",
}
HKD_REFILLING = {
    "md": "🔁 Tôi điền lại các khối lên trang theo thông tin đã có, công dân chờ chút ạ…",
    "tts": "Dạ, tôi điền lại các khối lên trang, công dân chờ chút ạ.",
}
HKD_ATTACH_DOCS_INTRO_PLAIN = {
    "md": "📎 Công dân gửi các giấy tờ kèm theo để tôi đính vào hồ sơ ạ.\n\n",
    "tts": "Công dân gửi các giấy tờ kèm theo để tôi đính vào hồ sơ ạ. ",
}
HKD_ATTACH_DOCS_RECEIVED = {
    "md": "✓ Đã nhận **{files_count} tệp**. Tôi đang phân loại giấy tờ để đính kèm, công dân chờ chút ạ…",
    "tts": "Dạ, tôi đã nhận giấy tờ, đang phân loại để đính kèm. Công dân chờ chút ạ.",
}
HKD_ATTACH_DOCS_ATTACHING = {
    "md": "📎 Tôi đang đính giấy tờ vào hồ sơ, công dân **chưa bấm gì** trên trang ạ.",
    "tts": "Tôi đang đính giấy tờ vào hồ sơ, công dân chưa bấm gì trên trang ạ.",
}
HKD_ATTACH_DOCS_DONE = {
    "md": "✓ Đã đính **{n} tệp** vào hồ sơ. Công dân kiểm tra ở mục **Văn bản đính kèm** trên trang ạ.\n\n",
    "tts": "Tôi đã đính giấy tờ vào hồ sơ. ",
}
HKD_ATTACH_DOCS_FAILED = {
    "md": "⚠️ Chưa đính được giấy tờ ({error}). Công dân bấm **Đính kèm giấy tờ** để thử lại ạ.\n\n",
    "tts": "Tôi chưa đính được giấy tờ. Công dân bấm Đính kèm giấy tờ để thử lại ạ. ",
}
HKD_DOCX_READY = {
    "md": "📄 Tôi đang tải **tờ khai bản giấy (docx)** về máy. Công dân mở ra kiểm tra, in rồi ký vào cuối tờ khai ạ.",
    "tts": "Tôi đang tải tờ khai bản giấy về máy. Công dân mở ra kiểm tra, in rồi ký vào cuối tờ khai ạ.",
}
HKD_REG_TYPE_DEFAULT = {
    "md": "📂 Khối **Hình thức đăng ký**: tôi chọn mặc định **Thành lập mới hộ kinh doanh** rồi lưu.\n\n",
    "tts": "Khối Hình thức đăng ký, tôi chọn mặc định Thành lập mới hộ kinh doanh rồi lưu. ",
}
HKD_OWNER_IS_ACCOUNT = {
    "md": "Chủ hộ kinh doanh có phải là **{name}**, người đang đăng nhập tài khoản trên cổng, không ạ?",
    "tts": "Chủ hộ kinh doanh có phải là {name}, người đang đăng nhập tài khoản trên cổng, không ạ?",
}
HKD_OWNER_COPY = {
    "md": ("Dạ, tôi bấm **Sao chép thông tin đăng ký tài khoản** để điền họ tên, giới tính, ngày sinh, số định danh và "
           "liên hệ của chủ hộ; tôi chỉ hỏi thêm nơi ở ạ. Công dân chờ chút."),
    "tts": "Dạ, tôi sao chép thông tin đăng ký tài khoản cho chủ hộ, tôi chỉ hỏi thêm nơi ở ạ. Công dân chờ chút.",
}
HKD_OWNER_COPIED = {"md": "✓ Đã sao chép thông tin tài khoản vào khối chủ hộ.\n\n",
                    "tts": "Đã sao chép thông tin tài khoản. "}
HKD_OWNER_COPY_FAILED = {
    "md": "⚠️ Tôi chưa sao chép được, công dân bấm **Sao chép thông tin đăng ký tài khoản** ở khối chủ hộ giúp tôi ạ.\n\n",
    "tts": "Tôi chưa sao chép được, công dân bấm nút sao chép ở khối chủ hộ giúp tôi ạ. ",
}
HKD_NAME_CHECKING = {"md": "🔎 Tôi kiểm tra trùng tên **{name}** trên cổng, công dân chờ chút ạ.",
                     "tts": "Tôi kiểm tra trùng tên trên cổng, công dân chờ chút ạ."}
HKD_NAME_FREE = {"md": "✓ Cổng không có hộ kinh doanh nào trùng hoặc tương tự tên **{name}**.\n\n",
                 "tts": "Cổng không có hộ kinh doanh nào trùng tên. "}
HKD_NAME_TAKEN = {
    "md": "⛔ Cổng có **{n} hộ kinh doanh** trùng hoặc tương tự tên **{name}**{exact}: {names}\n\n",
    "tts": "Cổng có {n} hộ kinh doanh trùng hoặc tương tự tên này{exact}. ",
}
HKD_NAME_EXACT = ", trong đó {n} hộ trùng hẳn tên"
HKD_NAME_CHECK_FAILED = {"md": "⚠️ Tôi chưa kiểm được trùng tên, công dân bấm **Kiểm tra trùng tên** trên trang giúp tôi ạ.\n\n",
                         "tts": "Tôi chưa kiểm được trùng tên, công dân bấm Kiểm tra trùng tên trên trang giúp tôi ạ. "}
HKD_NAME_KEEP_LABEL = "Giữ tên này"
HKD_NAME_CHANGE_LABEL = "Đổi tên khác"
HKD_SUBMITTER_COPY = {
    "md": ("Thông tin người nộp mặc định là thông tin tài khoản đăng nhập, nên tôi bấm **Sao chép thông tin đăng ký tài "
           "khoản** (họ tên, giới tính, ngày sinh, số định danh, điện thoại, email). Công dân chờ chút ạ."),
    "tts": ("Thông tin người nộp mặc định là thông tin tài khoản đăng nhập, nên tôi bấm Sao chép thông tin đăng ký tài "
            "khoản. Công dân chờ chút ạ."),
}
HKD_SUBMITTER_COPY_FAILED = {
    "md": "⚠️ Tôi chưa sao chép được thông tin tài khoản, công dân bấm **Sao chép thông tin đăng ký tài khoản** giúp tôi ạ. ",
    "tts": "Tôi chưa sao chép được thông tin tài khoản, công dân bấm nút sao chép giúp tôi ạ. ",
}
HKD_SUBMITTER_OWNER = {
    "md": ("✓ Đã sao chép. Người đăng nhập **chính là chủ hộ**, nên tôi chọn **Người có thẩm quyền ký Giấy đề nghị** và "
           "điền nơi ở của chủ hộ vào khối người nộp.\n\n"),
    "tts": ("Đã sao chép. Người đăng nhập chính là chủ hộ, nên tôi chọn Người có thẩm quyền ký và điền nơi ở của chủ hộ. "),
}
HKD_SUBMITTER_OWNER_ASK = {
    "md": ("✓ Đã sao chép. Người đăng nhập **chính là chủ hộ**, nên tôi chọn **Người có thẩm quyền ký Giấy đề nghị**. "
           "Chưa có nơi ở hiện tại (cổng không sao chép nơi ở), tôi hỏi nơi ở ạ.\n\n"),
    "tts": ("Đã sao chép. Người đăng nhập chính là chủ hộ, nên tôi chọn Người có thẩm quyền ký. Chưa có nơi ở hiện tại, "
            "tôi hỏi nơi ở ạ. "),
}
HKD_SUBMITTER_OTHER = {
    "md": ("✓ Đã sao chép. Người đăng nhập **khác chủ hộ**, nên tôi chọn **Người được ủy quyền** (sau khối này tôi lưu "
           "thêm khối Thông tin Ủy quyền). Cổng không sao chép nơi ở, tôi hỏi nơi ở của người nộp ạ.\n\n"),
    "tts": ("Đã sao chép. Người đăng nhập khác chủ hộ, nên tôi chọn Người được ủy quyền. Tôi hỏi nơi ở của người nộp "
            "ạ. "),
}
HKD_SUBMITTER_OTHER_FORCED = {
    "md": ("✓ Đã sao chép. Người đăng nhập **khác chủ hộ**; địa bàn này giữ vai trò **Người có thẩm quyền ký Giấy đề "
           "nghị**. Cổng không sao chép nơi ở, tôi hỏi nơi ở của người nộp ạ.\n\n"),
    "tts": "Đã sao chép. Người đăng nhập khác chủ hộ. Tôi hỏi nơi ở của người nộp ạ. ",
}
HKD_AUTH_SAVE = {
    "md": "Người nộp là người được ủy quyền, nên tôi lưu khối **Thông tin Ủy quyền**.\n\n",
    "tts": "Người nộp là người được ủy quyền, nên tôi lưu khối Thông tin Ủy quyền. ",
}
# Khối thêm dòng vào bảng trên cổng (Ngành nghề, Thành viên): xác nhận danh sách → điền lên trang → xác nhận lưu.
HKD_LIST_CONFIRM = {
    "md": ("Danh sách **{label}** sẽ điền lên trang:\n\n{rows}\n\nĐúng thì bấm **Điền lên trang**; muốn thêm, bỏ hay "
           "đổi gì cứ nói ạ."),
    "tts": "Công dân xem lại danh sách trên màn hình, đúng thì bấm Điền lên trang, muốn thêm bỏ gì cứ nói ạ.",
}
HKD_LIST_FILL_LABEL = "✅ Đúng rồi, điền lên trang"
HKD_LIST_FILLING = {"md": "✍️ Tôi đang điền **{label}** lên trang, công dân chưa bấm gì ạ.",
                    "tts": "Tôi đang điền lên trang, công dân chưa bấm gì ạ."}
HKD_LIST_FILLED = {
    "md": "Tôi đã điền **{label}** lên trang. Công dân xem lại trên trang, đúng thì bấm **Lưu khối này** ạ.",
    "tts": "Tôi đã điền lên trang. Công dân xem lại, đúng thì bấm Lưu khối này ạ.",
}
HKD_NO_MORE_LABEL = "Không, chỉ vậy thôi"
HKD_BLOCK_SAVE_FAILED = {
    "md": "⚠️ Khối **{label}** chưa lưu được ({error}). Công dân bấm **Lưu lại** hoặc tự bấm Lưu trên trang ạ.",
    "tts": "Khối {label} chưa lưu được. Công dân bấm Lưu lại hoặc tự bấm Lưu trên trang ạ.",
}
HKD_BLOCK_RETRY_LABEL = "🔁 Lưu lại"
HKD_BLOCK_OPEN_FAILED = {
    "md": "Tôi chưa mở được khối **{label}**. Công dân bấm vào **{label}** ở menu bên trái trang giúp tôi ạ.",
    "tts": "Tôi chưa mở được khối {label}. Công dân bấm vào khối đó ở menu bên trái trang giúp tôi ạ.",
}
HKD_DONE = {
    "md": ("✓ Đã điền và lưu đủ các khối dữ liệu{attached}. Công dân rà lại trên trang, rồi tự bấm **Chuẩn bị** → "
           "**Nộp hồ sơ vào Cơ quan ĐKKD** ạ."),
    "tts": "Dạ, tôi đã điền và lưu đủ các khối dữ liệu. Công dân rà lại, rồi tự bấm Chuẩn bị và Nộp hồ sơ ạ.",
}
HKD_DONE_ATTACHED = ", đính kèm {n} tệp"
HKD_READY_PREPARE = {
    "md": ("✓ Đã lưu đủ các khối dữ liệu{attached}. Công dân xem lại trên trang còn thiếu gì thì sửa nốt, rồi nói "
           "**\"chuẩn bị hồ sơ\"** hoặc bấm **Chuẩn bị hồ sơ** để cổng kiểm tra cả hồ sơ ạ."),
    "tts": ("Tôi đã lưu đủ các khối dữ liệu. Công dân xem lại còn thiếu gì thì sửa nốt, rồi bấm Chuẩn bị hồ sơ để cổng "
            "kiểm tra ạ."),
}
HKD_PREPARE_LABEL = "📋 Chuẩn bị hồ sơ"
HKD_PREPARING = {"md": "Tôi bấm **Chuẩn bị** trên cổng, công dân chờ chút, chưa bấm gì trên trang ạ.",
                 "tts": "Tôi bấm Chuẩn bị trên cổng, công dân chờ chút ạ."}
HKD_PREPARED = {
    "md": ("✓ Cổng đã chuẩn bị xong hồ sơ (Trang xác nhận). Công dân rà lại trên trang, rồi **tự bấm Nộp hồ sơ vào Cơ "
           "quan ĐKKD** ạ."),
    "tts": "Cổng đã chuẩn bị xong hồ sơ. Công dân rà lại, rồi tự bấm Nộp hồ sơ vào Cơ quan đăng ký kinh doanh ạ.",
}
HKD_PREPARED_SUBMIT = {
    "md": ("✓ Cổng đã chuẩn bị xong hồ sơ (Trang xác nhận). Công dân rà lại trên trang, đúng thì nói **\"nộp hồ sơ\"** "
           "hoặc bấm **Nộp hồ sơ**; cổng hỏi xác nhận thì công dân bấm **OK** ạ."),
    "tts": ("Cổng đã chuẩn bị xong hồ sơ. Công dân rà lại, đúng thì bấm Nộp hồ sơ, cổng hỏi xác nhận thì bấm OK ạ."),
}
HKD_SUBMIT_LABEL = "📨 Nộp hồ sơ"
HKD_SUBMITTING = {
    "md": "📨 Tôi bấm **Nộp hồ sơ vào Cơ quan ĐKKD**. Cổng hỏi \"Bạn có chắc chắn…\" thì công dân bấm **OK** ạ.",
    "tts": "Tôi bấm Nộp hồ sơ. Cổng hỏi xác nhận thì công dân bấm OK ạ.",
}
HKD_SUBMIT_FAILED = {
    "md": "⚠️ Tôi chưa thấy nút **Nộp hồ sơ vào Cơ quan ĐKKD** trên trang. Công dân bấm **Chuẩn bị** lại hoặc tự bấm Nộp ạ.",
    "tts": "Tôi chưa thấy nút Nộp hồ sơ trên trang. Công dân bấm Chuẩn bị lại hoặc tự bấm Nộp ạ.",
}
HKD_PREPARE_ERRORS = {
    "md": ("⚠️ Cổng chưa cho chuẩn bị, còn **{n} lỗi**:\n\n{rows}\n\nCông dân bấm vào dòng lỗi trên trang để mở đúng khối, "
           "sửa và Lưu, rồi bấm **Chuẩn bị lại** ạ."),
    "tts": ("Cổng chưa cho chuẩn bị, còn {n} lỗi, công dân xem trên màn hình. Sửa xong thì bấm Chuẩn bị lại ạ."),
}
HKD_PREPARE_FIX = {
    "md": ("⚠️ Cổng chưa cho chuẩn bị, còn **{n} lỗi**:\n\n{rows}\n\nTôi mở lại khối **{blocks}** để hỏi lại các ô bị "
           "lỗi ạ.{other}"),
    "tts": ("Cổng chưa cho chuẩn bị, còn {n} lỗi, công dân xem trên màn hình. Tôi mở lại khối {blocks} để hỏi lại các "
            "ô bị lỗi ạ."),
}
HKD_PREPARE_FIX_OTHER = " Lỗi còn lại công dân sửa trực tiếp trên trang rồi Lưu, xong tôi chuẩn bị lại ạ."
HKD_PREPARE_UNKNOWN = "Tôi chưa đọc được kết quả trên trang, công dân xem phần Thông tin về hồ sơ giúp tôi"
HKD_PREPARE_RETRY_LABEL = "🔁 Chuẩn bị lại"
HKD_BLOCK_LABELS = {
    "hinh-thuc-dang-ky": "Hình thức đăng ký", "dia-chi": "Địa chỉ", "nganh-nghe-kinh-doanh": "Ngành nghề kinh doanh",
    "ten-ho-kinh-doanh": "Tên hộ kinh doanh", "chu-ho-kinh-doanh": "Thông tin về chủ hộ kinh doanh",
    "thong-tin-ve-thanh-vien": "Thông tin về thành viên", "thong-tin-ve-von": "Thông tin về vốn",
    "thong-tin-ve-thue": "Thông tin về thuế", "nguoi-nop-ho-so": "Người nộp hồ sơ",
    "thong-tin-uy-quyen": "Thông tin Ủy quyền",
}
HKD_QUESTIONS = {
    "nganh": {"md": "Công dân **kinh doanh gì** ạ? Ví dụ bán mặt hàng gì, mở quán gì hay làm dịch vụ gì.",
              "tts": "Công dân kinh doanh gì ạ? Ví dụ bán mặt hàng gì, mở quán gì hay làm dịch vụ gì."},
    "nganh_chon": {"md": "Với **{hoat_dong}**, tôi thấy có thể là một trong các ngành dưới đây. Công dân chọn giúp tôi ạ.",
                   "tts": "Với {hoat_dong}, tôi thấy có vài ngành phù hợp. Công dân chọn giúp tôi ngành đúng nhất ạ."},
    # Agent tra mã chỉ ra MỘT mã nhưng chưa chắc → hỏi xác nhận mã đó, không phải "chọn một trong các ngành".
    "nganh_chon_mot": {"md": ("Với **{hoat_dong}**, tôi thấy hợp nhất là ngành **{nganh}**. Đúng thì công dân bấm "
                              "ngành đó; chưa đúng thì nói rõ hơn kinh doanh gì ạ."),
                       # Lời đọc chỉ đọc tên ngành: mã bốn số đọc thành "bốn nghìn bảy trăm…" không giúp công dân.
                       "tts": "Với {hoat_dong}, tôi thấy hợp nhất là ngành {ten}. Công dân xác nhận giúp tôi, đúng không ạ?"},
    "nganh_ro": {"md": ("Hoạt động **{hoat_dong}** tôi chưa tìm được mã ngành. Công dân nói rõ hơn bán gì, làm gì, "
                        "hoặc bấm bỏ hoạt động này ạ."),
                 "tts": "Hoạt động {hoat_dong} tôi chưa tìm được mã ngành. Công dân nói rõ hơn, hoặc bỏ hoạt động này ạ."},
    # Danh sách ngành đã hiện từng dòng ngay phía trên (HKD_NOTED_LIST) → khung chat không lặp lại; giọng đọc vẫn nêu.
    "nganh_them": {"md": "Ngoài các ngành trên, công dân còn kinh doanh **ngành nào khác** không ạ?",
                   "tts": "Ngoài {list}, công dân còn kinh doanh ngành nào khác không ạ?"},
    "nganh_them_gi": {"md": "Công dân kinh doanh thêm **gì** ạ?", "tts": "Công dân kinh doanh thêm gì ạ?"},
    "nganh_chinh": {"md": "Công dân đăng ký **{n} ngành**. Ngành nào là **ngành kinh doanh chính** ạ?",
                    "tts": "Công dân đăng ký {n} ngành. Ngành nào là ngành kinh doanh chính ạ?"},
    "dia_chi_kd": {"md": "**Địa chỉ kinh doanh** ở **tỉnh, thành phố** nào ạ?",
                   "tts": "Địa chỉ kinh doanh ở tỉnh, thành phố nào ạ?"},
    "dien_thoai": {"md": "**Số điện thoại** liên hệ của hộ kinh doanh là số nào ạ?",
                   "tts": "Số điện thoại liên hệ của hộ kinh doanh là số nào ạ?"},
    "email": {"md": "Hộ kinh doanh có **email** không ạ? Không có thì bỏ qua ạ.",
              "tts": "Hộ kinh doanh có email không ạ? Không có thì bỏ qua ạ."},
    "fax": {"md": "Có số **fax** không ạ? Không có thì bỏ qua ạ.",
            "tts": "Có số fax không ạ? Không có thì bỏ qua ạ."},
    "website": {"md": "Có **website** không ạ? Không có thì bỏ qua ạ.",
                "tts": "Có website không ạ? Không có thì bỏ qua ạ."},
    "khong_kd_tru_so": {"md": ("Hộ có **kinh doanh ngay tại địa chỉ** vừa khai không ạ? Nếu không (ví dụ chỉ bán hàng lưu "
                                "động), tôi tích ô **Không kinh doanh tại trụ sở** trên trang."),
                        "tts": ("Hộ có kinh doanh ngay tại địa chỉ vừa khai không ạ? Nếu không, tôi tích ô Không kinh "
                                "doanh tại trụ sở.")},
    "ten_ho": {"md": "**Tên hộ kinh doanh** là gì ạ? Giấy chứng nhận sẽ ghi \"HỘ KINH DOANH\" kèm tên này.",
               "tts": "Tên hộ kinh doanh là gì ạ?"},
    "ten_nuoc_ngoai": {"md": "Có **tên bằng tiếng nước ngoài** không ạ? Không có thì bỏ qua ạ.",
                       "tts": "Có tên bằng tiếng nước ngoài không ạ? Không có thì bỏ qua ạ."},
    "ten_viet_tat": {"md": "Có **tên viết tắt** không ạ? Không có thì bỏ qua ạ.",
                     "tts": "Có tên viết tắt không ạ? Không có thì bỏ qua ạ."},
    "von": {"md": "**Vốn kinh doanh** bao nhiêu tiền ạ?", "tts": "Vốn kinh doanh bao nhiêu tiền ạ?"},
    "ngay_bat_dau": {"md": "Dự kiến **bắt đầu kinh doanh từ ngày nào** ạ?",
                     "tts": "Dự kiến bắt đầu kinh doanh từ ngày nào ạ?"},
    "so_lao_dong": {"md": "Dự kiến có **bao nhiêu người lao động**, tính cả chủ hộ ạ?",
                    "tts": "Dự kiến có bao nhiêu người lao động, tính cả chủ hộ ạ?"},
    "dia_chi_thue": {"md": "Địa chỉ **nhận thông báo thuế** có giống địa chỉ kinh doanh không ạ?",
                     "tts": "Địa chỉ nhận thông báo thuế có giống địa chỉ kinh doanh không ạ?"},
    "dia_chi_thue_khac": {"md": "Địa chỉ **nhận thông báo thuế** ở **tỉnh, thành phố** nào ạ?",
                          "tts": "Địa chỉ nhận thông báo thuế ở tỉnh, thành phố nào ạ?"},
    "chu_ho_la_ban": {"md": "Chủ hộ kinh doanh có phải là **người đang đăng nhập tài khoản** trên cổng không ạ?",
                      "tts": "Chủ hộ kinh doanh có phải là người đang đăng nhập tài khoản trên cổng không ạ?"},
    "chu_ho_ho_ten": {"md": "**Họ tên chủ hộ** là gì ạ?", "tts": "Họ tên chủ hộ là gì ạ?"},
    "chu_ho_gioi_tinh": {"md": "Chủ hộ là **nam hay nữ** ạ?", "tts": "Chủ hộ là nam hay nữ ạ?"},
    "chu_ho_ngay_sinh": {"md": "**Ngày sinh** của chủ hộ ạ?", "tts": "Ngày sinh của chủ hộ ạ?"},
    "chu_ho_so_dinh_danh": {"md": "**Số định danh cá nhân** của chủ hộ (12 số trên căn cước) ạ?",
                            "tts": "Số định danh cá nhân của chủ hộ, mười hai số trên căn cước, ạ?"},
    "noi_o": {"md": ("**Nơi ở hiện tại** của chủ hộ ở **tỉnh, thành phố** nào ạ? Trùng địa chỉ kinh doanh thì nói "
                     "\"giống địa chỉ kinh doanh\"."),
              "tts": ("Nơi ở hiện tại của chủ hộ ở tỉnh, thành phố nào ạ? Trùng địa chỉ kinh doanh thì nói giống địa "
                      "chỉ kinh doanh.")},
    "chu_the": {"md": ("Hộ kinh doanh do **một mình** chủ hộ thành lập, hay **các thành viên hộ gia đình** cùng thành "
                       "lập ạ?"),
                "tts": "Hộ kinh doanh do một mình chủ hộ thành lập, hay các thành viên hộ gia đình cùng thành lập ạ?"},
    "tv_ho_ten": {"md": "**Thành viên thứ {i}** (ngoài chủ hộ): họ tên là gì ạ?",
                  "tts": "Thành viên thứ {i}, ngoài chủ hộ, họ tên là gì ạ?"},
    "tv_gioi_tinh": {"md": "{name} là **nam hay nữ** ạ?", "tts": "{name} là nam hay nữ ạ?"},
    "tv_ngay_sinh": {"md": "**Ngày sinh** của {name} ạ?", "tts": "Ngày sinh của {name} ạ?"},
    "tv_so_dinh_danh": {"md": "**Số định danh cá nhân** của {name} (12 số) ạ?",
                        "tts": "Số định danh cá nhân của {name}, mười hai số, ạ?"},
    "tv_noi_o": {"md": "**Nơi ở hiện tại** của {name} ở **tỉnh, thành phố** nào ạ? Ở cùng chủ hộ thì nói \"giống chủ hộ\".",
                 "tts": "Nơi ở hiện tại của {name} ở tỉnh, thành phố nào ạ? Ở cùng chủ hộ thì nói giống chủ hộ."},
    "ten_giu": {"md": "Công dân **giữ tên này** hay **đổi tên khác** ạ?", "tts": "Công dân giữ tên này hay đổi tên khác ạ?"},
    "nguoi_nop_noi_o": {"md": "**Nơi ở hiện tại** của người nộp hồ sơ ở **tỉnh, thành phố** nào ạ?",
                        "tts": "Nơi ở hiện tại của người nộp hồ sơ ở tỉnh, thành phố nào ạ?"},
    "tv_them": {"md": "Còn **thành viên nào khác** trong hộ gia đình cùng thành lập không ạ?",
                "tts": "Còn thành viên nào khác trong hộ gia đình cùng thành lập không ạ?"},
}
# Địa chỉ hỏi lần lượt: câu tỉnh nằm ở HKD_QUESTIONS, hai câu sau dùng chung cho mọi mục địa chỉ.
HKD_ADDR_QUESTIONS = {
    "xa": {"md": "{what} thuộc **xã, phường** nào ạ?", "tts": "{what} thuộc xã, phường nào ạ?"},
    "diaChi": {"md": "{what} ở **số nhà, đường** nào, hoặc **thôn, ấp, tổ** nào ạ?",
               "tts": "{what} ở số nhà, đường nào, hoặc thôn, ấp, tổ nào ạ?"},
}
HKD_ADDR_WHAT = {"dia_chi_kd": "Địa chỉ kinh doanh", "noi_o": "Nơi ở của chủ hộ",
                 "dia_chi_thue_khac": "Địa chỉ nhận thông báo thuế", "tv_noi_o": "Nơi ở của {name}",
                 "nguoi_nop_noi_o": "Nơi ở của người nộp"}
HKD_LABELS = {
    "nganh": "Ngành nghề", "ten_ho": "Tên hộ kinh doanh", "ten_nuoc_ngoai": "Tên tiếng nước ngoài",
    "ten_viet_tat": "Tên viết tắt", "dia_chi_kd": "Địa chỉ kinh doanh", "dien_thoai": "Điện thoại", "email": "Email",
    "fax": "Fax", "website": "Website", "khong_kd_tru_so": "Kinh doanh tại địa chỉ này", "von": "Vốn kinh doanh",
    "ngay_bat_dau": "Ngày bắt đầu kinh doanh", "so_lao_dong": "Số lao động", "dia_chi_thue": "Nhận thông báo thuế",
    "dia_chi_thue_khac": "Địa chỉ nhận thông báo thuế", "chu_ho_la_ban": "Chủ hộ", "chu_ho_ho_ten": "Họ tên chủ hộ",
    "chu_ho_gioi_tinh": "Giới tính", "chu_ho_ngay_sinh": "Ngày sinh", "chu_ho_so_dinh_danh": "Số định danh",
    "noi_o": "Nơi ở hiện tại", "chu_the": "Chủ thể thành lập", "thanh_vien": "Thành viên",
    "tv_ho_ten": "Họ tên", "tv_gioi_tinh": "Giới tính", "tv_ngay_sinh": "Ngày sinh", "tv_so_dinh_danh": "Số định danh",
    "tv_noi_o": "Nơi ở", "tv_them": "Thêm thành viên", "chi_tiet": "chi tiết",
    "nguoi_nop_noi_o": "Nơi ở của người nộp", "vai_tro": "Vai trò người nộp",
    "ten_ho_giu": "Tên hộ kinh doanh", "ten_nuoc_ngoai_giu": "Tên tiếng nước ngoài",
}
HKD_VALUE_TEXT = {
    "account_owner": "người đang đăng nhập (cổng tự sao chép họ tên, ngày sinh, số định danh)",
    "other_person": "người khác (khai nhân thân bên dưới)",
    "same_head_office": "giống địa chỉ kinh doanh",
    "owner_address": "nơi ở của chủ hộ",
    "at_head_office": "Có — để trống ô \"Không kinh doanh tại trụ sở\"",
    "not_at_head_office": "Không — tích ô \"Không kinh doanh tại trụ sở\"",
    "same_owner": "giống nơi ở chủ hộ",
    "other_address": "địa chỉ khác",
    "individual": "cá nhân",
    "household": "các thành viên hộ gia đình",
    "skipped": "bỏ qua",
    "main": " (ngành chính)",
    "from_docs": "Các ô còn lại tôi điền theo giấy tờ.",
}
# Nghĩa của mục cho LLM hiểu câu trả lời (câu có/không phải nói rõ true là gì — nhãn hiển thị ngắn dễ bị hiểu ngược).
HKD_PROMPT_LABELS = {
    "dia_chi_thue": "Địa chỉ nhận thông báo thuế có GIỐNG địa chỉ kinh doanh không (true = giống, false = địa chỉ khác)",
    "chu_ho_la_ban": "Chủ hộ kinh doanh có phải là người đang đăng nhập tài khoản không (true = đúng là người đó)",
    "khong_kd_tru_so": "Hộ có kinh doanh ngay tại địa chỉ kinh doanh đã khai không (true = có)",
    "noi_o": "Nơi ở hiện tại của CHỦ HỘ",
    "nguoi_nop_noi_o": "Nơi ở hiện tại của NGƯỜI NỘP hồ sơ (người đang đăng nhập, khác chủ hộ)",
    "ten_ho_giu": "Cổng báo tên hộ kinh doanh bị trùng / tương tự: GIỮ tên này không (true = giữ, false = đổi tên khác)",
    "ten_nuoc_ngoai_giu": "Cổng báo tên tiếng nước ngoài bị trùng / tương tự: GIỮ tên này không (true = giữ, false = đổi)",
    "tv_ho_ten": "Họ tên thành viên đang khai", "tv_gioi_tinh": "Giới tính thành viên đang khai",
    "tv_ngay_sinh": "Ngày sinh thành viên đang khai", "tv_so_dinh_danh": "Số định danh thành viên đang khai",
    "tv_noi_o": "Nơi ở hiện tại của thành viên đang khai (ở cùng chủ hộ → \"giong\")",
    "tv_them": "Còn thành viên khác nữa không (true = còn)",
}
# Hiện từng mục đã ghi kèm giá trị, chỉ đọc một câu ngắn (nhiều mục cùng lượt gộp thành một câu — xem hkd _join).
HKD_NOTED = {"md": "✓ {label}: **{value}**\n\n", "tts": "Đã ghi xong. "}
HKD_NOTED_LIST = {"md": "✓ {label}:\n\n{rows}\n\n", "tts": "Đã ghi xong. "}
# Mục thuộc khối khác: khối đã lưu → lưu lại sau khối đang làm; khối chưa tới → tới đó điền sẵn.
HKD_EDIT_SAVED_BLOCK = {"md": "_(khối **{label}** đã lưu — tôi sẽ lưu lại khối đó sau khối này)_\n\n",
                        "tts": "Tôi sẽ lưu lại khối {label} sau khối này. "}
HKD_NOTED_LATER = {"md": "_(thuộc khối **{label}** — tới khối đó tôi điền sẵn)_\n\n", "tts": ""}
HKD_RESAVE = {"md": "Lưu lại khối **{label}** với thông tin vừa sửa.\n\n", "tts": "Tôi lưu lại khối {label}. "}
HKD_UNCLEAR = {"md": "Tôi chưa nghe rõ ạ. ", "tts": "Tôi chưa nghe rõ ạ. "}
HKD_DIGITS_WRONG = {
    "md": "Tôi nghe được **{n} số** ({digits}), chưa đúng dạng {what}. Công dân đọc lại giúp tôi ạ. ",
    "tts": "Tôi mới nghe được {n} số, chưa đúng dạng {what}. Công dân đọc lại giúp tôi ạ. ",
}
HKD_DIGITS_WHAT = {"phone": "số điện thoại", "id12": "số định danh mười hai số"}
HKD_REQUIRED = {"md": "Thông tin này cổng bắt buộc nên tôi chưa bỏ qua được ạ. ",
                "tts": "Thông tin này cổng bắt buộc nên tôi chưa bỏ qua được ạ. "}
HKD_NGANH_FAILED = {
    "md": "Tôi chưa tra được mã ngành, công dân nói lại rõ hơn giúp tôi ạ.",
    "tts": "Tôi chưa tra được mã ngành, công dân nói lại rõ hơn giúp tôi ạ.",
}
HKD_PAUSED = {"md": "Dạ, tôi tạm dừng hỏi. Khi nào sẵn sàng công dân bấm **Hỏi tiếp** ạ.",
              "tts": "Dạ, tôi tạm dừng hỏi. Khi nào sẵn sàng công dân bấm Hỏi tiếp ạ."}
HKD_RESUME_LABEL = "▶️ Hỏi tiếp"
HKD_YES_LABEL = "Có"
HKD_NO_LABEL = "Không"
HKD_SKIP_LABEL = "⏭️ Bỏ qua"
HKD_DROP_ACTIVITY_LABEL = "🗑️ Bỏ hoạt động này"
HKD_NGANH_CONFIRM_LABEL = "✓ Đúng: {nganh}"
HKD_INDIVIDUAL_LABEL = "Một mình chủ hộ"
HKD_HOUSEHOLD_LABEL = "Các thành viên hộ gia đình"
HKD_SAME_HEAD_OFFICE_LABEL = "Giống địa chỉ kinh doanh"
HKD_SAME_OWNER_LABEL = "Giống nơi ở chủ hộ"
HKD_MALE_LABEL = "Nam"
HKD_FEMALE_LABEL = "Nữ"

# ── Trợ lý hộ kinh doanh, bản Cổng DVC quốc gia (dang-ky-thanh-lap-ho-kinh-doanh, trang nộp một trang SurveyJS) ──
# Cùng vòng hỏi đáp không giấy tờ, chỉ khác: cổng hỏi NGƯỜI NỘP đầu tiên (radio "Người có thẩm quyền ký giấy đề nghị" /
# "Người được ủy quyền") nên trợ lý hỏi câu đó trước; một trang nên không mở / lưu khối — hỏi tới ô nào điền ngay ô đó,
# hết thì điền lại cả tờ khai rồi đi tiếp như luồng một trang (bổ sung ô, cách nhận kết quả, đính kèm, nộp).
HKD_DV_START = {
    "md": ("Dạ, tôi hỏi lần lượt từng phần của tờ khai trên trang, trỏ vào từng ô; công dân trả lời bằng lời nói hoặc gõ, "
           "tôi điền ngay. Câu nào không bắt buộc, không muốn trả lời cứ nói \"bỏ qua\" ạ.\n\n"),
    "tts": "Dạ, tôi hỏi lần lượt từng phần của tờ khai, hỏi đến ô nào tôi điền ngay ô đó ạ. ",
}
HKD_DV_SECTION = {
    "md": "📂 Phần **{label}**. Ở phần này công dân cung cấp cho tôi {items} ạ.\n\n",
    "tts": "Phần {label}. Ở phần này công dân cung cấp cho tôi {items} ạ. ",
}
HKD_DV_SECTION_PLAIN = {"md": "📂 Phần **{label}**.\n\n", "tts": "Phần {label}. "}
HKD_DV_BLOCK_LABELS = {
    "dv-nguoi-nop": "Người nộp hồ sơ", "dv-chu-ho": "Thông tin chủ hộ kinh doanh", "dv-ten-ho": "Tên hộ kinh doanh",
    "dv-tru-so": "Trụ sở hộ kinh doanh", "dv-von": "Vốn kinh doanh", "dv-thue": "Thông tin đăng ký thuế",
    "dv-chu-the": "Chủ thể thành lập hộ kinh doanh", "thong-tin-ve-thanh-vien": "Thành viên hộ gia đình",
}
HKD_DV_INTRO_BLOCKS = {
    "dv-nguoi-nop": "người nộp hồ sơ và thông tin liên hệ",
    "dv-chu-ho": "thông tin về chủ hộ kinh doanh",
    "dv-ten-ho": "tên hộ kinh doanh",
    "dv-tru-so": "địa chỉ trụ sở và thông tin liên hệ của hộ",
    "dv-thue": "thông tin về thuế",
}
HKD_DV_INTRO_ITEMS = {
    "chu_ho_la_ban": "ai là người nộp hồ sơ", "nn_dien_thoai": "số điện thoại", "nn_email": "email",
    "nn_noi_o": "nơi ở hiện tại", "chu_ho_dien_thoai": "số điện thoại của chủ hộ", "chu_ho_dan_toc": "dân tộc",
    "chu_ho_thuong_tru": "nơi thường trú", "chu_ho_noi_o_dv": "nơi ở hiện tại của chủ hộ",
    "dia_chi_kd": "số nhà, đường của trụ sở",
    # Dòng chủ hộ của bảng thành viên lấy theo phần chủ hộ trên biểu mẫu → chỉ hỏi các thành viên khác.
    "thong-tin-ve-thanh-vien": ("họ tên, giới tính, ngày sinh, số định danh của từng thành viên khác cùng thành lập "
                                "(dòng chủ hộ tôi lấy theo phần chủ hộ)"),
}
HKD_DV_ROLE_OWNER_LABEL = "Người có thẩm quyền ký giấy đề nghị"
HKD_DV_ROLE_PROXY_LABEL = "Người được ủy quyền"
HKD_DV_ACCOUNT = " (tài khoản đang đăng nhập: **{name}**)"
HKD_DV_QUESTIONS = {
    "chu_ho_la_ban": {
        "md": ("Cổng hỏi trước **người nộp hồ sơ** là ai ạ{account}:\n\n"
               "- **Người có thẩm quyền ký giấy đề nghị**: chính chủ hộ kinh doanh nộp bằng tài khoản của mình;\n"
               "- **Người được ủy quyền**: người khác nộp thay chủ hộ (có giấy ủy quyền)."),
        "tts": ("Cổng hỏi trước người nộp hồ sơ là ai ạ: người có thẩm quyền ký giấy đề nghị, tức chính chủ hộ tự nộp, hay "
                "người được ủy quyền nộp thay chủ hộ?"),
    },
    "nn_dien_thoai": {"md": "**Số điện thoại** {who} là số nào ạ?", "tts": "Số điện thoại {who} là số nào ạ?"},
    "nn_email": {"md": "**Email (thư điện tử)** {who} là gì ạ? Cổng bắt buộc ô này.",
                 "tts": "Email {who} là gì ạ? Cổng bắt buộc ô này."},
    "nn_noi_o": {"md": "**Nơi ở hiện tại** {who} ở **tỉnh, thành phố** nào ạ?",
                 "tts": "Nơi ở hiện tại {who} ở tỉnh, thành phố nào ạ?"},
    "chu_ho_dien_thoai": {"md": "**Số điện thoại** của chủ hộ là số nào ạ? Không có thì bỏ qua ạ.",
                          "tts": "Số điện thoại của chủ hộ là số nào ạ? Không có thì bỏ qua ạ."},
    "chu_ho_dan_toc": {"md": "Chủ hộ là **dân tộc** gì ạ?", "tts": "Chủ hộ là dân tộc gì ạ?"},
    # Cổng DVCQG không bắt buộc số điện thoại trụ sở (bản HkdOnline bắt buộc).
    "dien_thoai": {"md": "**Số điện thoại** liên hệ của hộ kinh doanh là số nào ạ? Không có thì bỏ qua ạ.",
                   "tts": "Số điện thoại liên hệ của hộ kinh doanh là số nào ạ? Không có thì bỏ qua ạ."},
    "chu_ho_thuong_tru": {"md": "**Nơi thường trú** của chủ hộ ở **tỉnh, thành phố** nào ạ?",
                          "tts": "Nơi thường trú của chủ hộ ở tỉnh, thành phố nào ạ?"},
    "chu_ho_noi_o_dv": {"md": ("**Nơi ở hiện tại** của chủ hộ ở **tỉnh, thành phố** nào ạ? Trùng nơi thường trú thì nói "
                               "\"giống nơi thường trú\"."),
                        "tts": ("Nơi ở hiện tại của chủ hộ ở tỉnh, thành phố nào ạ? Trùng nơi thường trú thì nói giống "
                                "nơi thường trú.")},
}
# "{who}" của các câu hỏi người nộp: theo câu trả lời người nộp (true = chủ hộ tự nộp).
HKD_DV_WHO = {True: "của chủ hộ (người đang đăng nhập)", False: "của người được ủy quyền (người đang đăng nhập)"}
HKD_DV_ADDR_WHAT = {"nn_noi_o": "Nơi ở hiện tại {who}", "chu_ho_thuong_tru": "Nơi thường trú của chủ hộ",
                    "chu_ho_noi_o_dv": "Nơi ở hiện tại của chủ hộ", "dia_chi_kd": "Trụ sở hộ kinh doanh"}
HKD_DV_LABELS = {
    "chu_ho_la_ban": "Người nộp hồ sơ", "nn_dien_thoai": "Điện thoại người nộp", "nn_email": "Email người nộp",
    "nn_noi_o": "Nơi ở hiện tại của người nộp", "chu_ho_dien_thoai": "Điện thoại chủ hộ", "chu_ho_dan_toc": "Dân tộc",
    "chu_ho_thuong_tru": "Nơi thường trú", "chu_ho_noi_o_dv": "Nơi ở hiện tại của chủ hộ", "dia_chi_kd": "Trụ sở",
    "dien_thoai": "Điện thoại trụ sở", "email": "Email trụ sở",
}
# Nghĩa của mục cho LLM (bản DVCQG): người nộp là người ĐANG ĐĂNG NHẬP, chủ hộ có thể là người khác.
HKD_DV_PROMPT_LABELS = {
    "chu_ho_la_ban": ("Người nộp hồ sơ trên cổng (true = \"Người có thẩm quyền ký giấy đề nghị\": chính chủ hộ đang đăng "
                      "nhập tự nộp; false = \"Người được ủy quyền\": người đăng nhập nộp thay chủ hộ)"),
    "nn_dien_thoai": "Số điện thoại của NGƯỜI NỘP hồ sơ (người đang đăng nhập)",
    "nn_email": "Email của NGƯỜI NỘP hồ sơ (người đang đăng nhập)",
    "nn_noi_o": "Nơi ở hiện tại của NGƯỜI NỘP hồ sơ (người đang đăng nhập)",
    "chu_ho_dien_thoai": "Số điện thoại của CHỦ HỘ kinh doanh (khác người nộp)",
    "chu_ho_dan_toc": "Dân tộc của CHỦ HỘ kinh doanh",
    "chu_ho_thuong_tru": "Nơi thường trú của CHỦ HỘ kinh doanh",
    "chu_ho_noi_o_dv": "Nơi ở hiện tại của CHỦ HỘ kinh doanh (giống nơi thường trú → \"giong\")",
    "dia_chi_kd": "Địa chỉ trụ sở hộ kinh doanh (số nhà, đường — tỉnh, xã cổng khoá theo cơ quan đã chọn)",
    "dien_thoai": "Số điện thoại của trụ sở hộ kinh doanh",
    "email": "Email của trụ sở hộ kinh doanh",
}
HKD_DV_SAME_RESIDENCE_LABEL = "Giống nơi thường trú"
HKD_DV_VALUE_SAME_RESIDENCE = "giống nơi thường trú"
HKD_DV_NOTED_LATER = {"md": "_(thuộc phần **{label}** — tới phần đó tôi không hỏi lại)_\n\n", "tts": ""}
HKD_DV_DONE = {
    "md": "✓ Tôi đã hỏi xong các phần của tờ khai. Giờ tôi điền lại cả tờ khai một lượt cho đủ.{notes}\n\n",
    "tts": "Dạ, tôi đã hỏi xong. Giờ tôi điền lại cả tờ khai một lượt cho đủ ạ. ",
}
HKD_DV_NOTE = "\n\n⚠️ {note}"
HKD_DV_ATTACH_LABEL = "📎 Đính kèm giấy tờ (giấy đề nghị đã ký, giấy ủy quyền…)"
HKD_DV_ATTACH_DESC = "đính kèm giấy tờ, giấy đề nghị đã ký, giấy ủy quyền, gửi / chụp / scan giấy tờ"
HKD_DV_ATTACH_INTRO = {
    "md": ("Cổng bắt buộc đính kèm **Giấy đề nghị đăng ký hộ kinh doanh** có chữ ký của chủ hộ (in từ nút **Tải tờ "
           "khai bản giấy**), nộp thay thì kèm cả **giấy ủy quyền**. Công dân đưa giấy tờ, tôi chỉ đính vào đúng dòng, "
           "không điền lại tờ khai.\n\n"),
    "tts": ("Cổng bắt buộc đính kèm giấy đề nghị đăng ký hộ kinh doanh có chữ ký của chủ hộ, nộp thay thì kèm cả giấy ủy "
            "quyền. Công dân đưa giấy tờ, tôi chỉ đính kèm, không điền lại tờ khai. "),
}
HKD_DV_REFILLING = {"md": "🔁 Tôi điền lại tờ khai theo các câu trả lời đã có, công dân chờ chút ạ.",
                    "tts": "Tôi điền lại tờ khai theo các câu trả lời đã có, công dân chờ chút ạ."}
# Danh mục ngành của cổng ít ngành hơn danh mục cấp 4 đầy đủ: chốt danh sách ngành thì điền bảng lên trang, extension
# báo lại mã cổng không có → báo công dân, hỏi ngành thay thế.
HKD_DV_NGANH_FILLING = {
    "md": "✍️ Tôi đang điền **ngành nghề** lên trang và kiểm danh mục ngành của cổng, công dân chờ chút ạ.",
    "tts": "Tôi đang điền ngành nghề lên trang và kiểm danh mục ngành của cổng, công dân chờ chút ạ.",
}
HKD_DV_WAIT_NGANH = "điền ngành nghề lên trang"
HKD_DV_NGANH_FILLED = {"md": "✓ Đã điền ngành nghề lên trang.\n\n", "tts": "Đã điền ngành nghề lên trang. "}
HKD_DV_NGANH_FILL_FAILED = {
    "md": "⚠️ Tôi chưa điền được bảng ngành nghề lên trang; hỏi xong các phần tôi điền lại cả tờ khai.\n\n",
    "tts": "Tôi chưa điền được bảng ngành nghề lên trang, hỏi xong tôi điền lại cả tờ khai. ",
}
HKD_DV_NGANH_MISSING = {
    "md": ("⚠️ Danh mục ngành của Cổng Dịch vụ công quốc gia **chưa có** ngành:\n\n{rows}\n\nCổng dùng danh mục ít ngành "
           "hơn nên tôi chưa điền được ngành này. Công dân nói rõ hơn mặt hàng, dịch vụ để tôi tìm ngành gần nhất có "
           "trên cổng ạ.\n\n"),
    "tts": ("Danh mục ngành của cổng chưa có ngành {names}. Công dân nói rõ hơn mặt hàng, dịch vụ để tôi tìm ngành gần "
            "nhất có trên cổng ạ. "),
}
HKD_DV_NGANH_STILL_MISSING = {
    "md": "⚠️ Cổng cũng chưa có ngành **{nganh}**, tôi không chọn lại ngành này ạ.\n\n",
    "tts": "Cổng cũng chưa có ngành {ten}, tôi không chọn lại ngành này ạ. ",
}
HKD_DV_NGANH_THAY = {
    "md": "Công dân thay ngành **{nganh}** bằng ngành nào ạ? Không cần nữa thì nói **không**.",
    "tts": "Công dân thay ngành {ten} bằng ngành nào ạ? Không cần nữa thì nói không.",
}

# ── Khôi phục hồ sơ đang làm dở (chat/resume/) ──
RESUME_OFFER = {
    "md": ("📂 Tài khoản này có hồ sơ **{procedure}** của công dân **{citizen}** đang làm dở, dừng lúc **{stopped_at}**"
           " ({progress}). Hồ sơ còn được giữ thêm **{minutes} phút**.\n\n"
           "Công dân muốn **khôi phục hồ sơ dở** hay **làm mới hoàn toàn** ạ?"),
    "tts": ("Tài khoản này có hồ sơ {procedure} của công dân {citizen} đang làm dở. "
            "Công dân muốn khôi phục hồ sơ dở hay làm mới hoàn toàn ạ?"),
}
RESUME_CITIZEN_UNKNOWN = "chưa rõ tên"
RESUME_PROGRESS = {
    "docs": "đã nhận giấy tờ",
    "owner": "đã điền chủ hồ sơ",
    "declaration": "đã điền tờ khai",
    "attach": "đã lập kế hoạch đính kèm",
}
RESUME_ACCEPT_LABEL = "🔁 Khôi phục hồ sơ dở"
RESUME_DECLINE_LABEL = "🆕 Làm mới hoàn toàn"
RESUME_ACCEPTED = {
    "md": ("✓ Tôi khôi phục hồ sơ dở. Công dân vẫn đi lần lượt từng bước trên cổng; tới bước nào tôi đưa lại "
           "dữ liệu đã làm của bước đó ạ."),
    "tts": "Dạ, tôi khôi phục hồ sơ dở. Tới bước nào tôi đưa lại dữ liệu đã làm của bước đó ạ.",
}
RESUME_EXPIRED = {
    "md": "Hồ sơ dở đã hết thời gian giữ nên tôi làm mới từ đầu ạ.",
    "tts": "Hồ sơ dở đã hết thời gian giữ nên tôi làm mới từ đầu ạ.",
}
RESUME_DOCS_RESTORED = {
    "md": "🔁 Đã khôi phục **{files_count} tệp** giấy tờ của hồ sơ dở — công dân không cần đưa lại giấy tờ ạ.",
    "tts": "Tôi đã khôi phục {files_count} tệp giấy tờ của hồ sơ dở.",
}
RESUME_DOCS_GONE = {
    "md": "Giấy tờ của hồ sơ dở không còn nữa nên tôi nhận giấy tờ lại từ đầu ạ.",
    "tts": "Giấy tờ của hồ sơ dở không còn nữa nên tôi nhận giấy tờ lại từ đầu ạ.",
}
RESUME_OTHER_CITIZEN = {
    "md": "⚠️ Công dân đang đăng nhập không phải người của hồ sơ dở, nên tôi không khôi phục mà làm mới từ đầu ạ.",
    "tts": "Công dân đang đăng nhập không phải người của hồ sơ dở, nên tôi làm mới từ đầu ạ.",
}
RESUME_STEP_REPLAYED = {
    "owner": {"md": "🔁 Tôi điền lại thông tin chủ hồ sơ như lần trước (ô cổng đã có sẵn thì giữ nguyên) ạ.",
              "tts": "Tôi điền lại thông tin chủ hồ sơ như lần trước ạ."},
    "declaration": {"md": "🔁 Tôi điền lại tờ khai đúng như lần trước, ưu tiên phần cán bộ đã sửa ạ.",
                    "tts": "Tôi điền lại tờ khai đúng như lần trước ạ."},
    "attach": {"md": "🔁 Tôi dùng lại kế hoạch đính kèm của lần trước ạ.",
               "tts": "Tôi dùng lại kế hoạch đính kèm của lần trước ạ."},
}

# ── Bảng chính sách cách nói (cach_noi/policy.py) — chỉ tiếng Việt; chế độ Mông đi luồng cũ (nợ dịch) ──
# Câu nhắc việc của bước, nối vào các câu dưới qua {nhac_md} / {nhac_tts}.
CN_NHAC_BUOC = {
    "chao": {"md": "Công dân chọn thủ tục bên dưới hoặc nói tên thủ tục giúp tôi ạ.",
             "tts": "Công dân chọn thủ tục bên dưới hoặc nói tên thủ tục giúp tôi ạ."},
    "chon_truong_hop": {"md": "Công dân chọn trường hợp giải quyết bên dưới, hoặc nói số thứ tự ạ.",
                        "tts": "Công dân chọn trường hợp giải quyết bên dưới, hoặc nói số thứ tự ạ."},
    "dang_nhap": {"md": "Mình đang ở bước **đăng nhập VNeID** — đăng nhập xong công dân nói *đã đăng nhập* hoặc bấm nút dưới ạ.",
                  "tts": "Mình đang ở bước đăng nhập VNeID. Đăng nhập xong công dân nói đã đăng nhập, hoặc bấm nút dưới ạ."},
    "dong_y": {"md": "Công dân cho tôi biết **có đồng ý** để tôi đọc giấy tờ và tự điền không ạ.",
               "tts": "Công dân cho tôi biết có đồng ý để tôi đọc giấy tờ và tự điền không ạ."},
    "cach_gui": {"md": "Công dân chọn gửi giấy tờ bằng **điện thoại** hay **scan tại quầy** ạ.",
                 "tts": "Công dân chọn gửi giấy tờ bằng điện thoại, hay scan tại quầy ạ."},
    "gui_giay": {"md": "Mình đang nhận giấy tờ — đưa đủ rồi thì công dân nói *đủ rồi, điền đi* hoặc bấm nút dưới ạ.",
                 "tts": "Mình đang nhận giấy tờ. Đưa đủ rồi thì công dân nói đủ rồi, điền đi, hoặc bấm nút dưới ạ."},
    "dieu_chinh_giay": {"md": "Mình đang điều chỉnh giấy tờ — xong thì bấm **Hoàn tất điều chỉnh**, tôi đọc lại và điền lại tờ khai ạ.",
                        "tts": "Mình đang điều chỉnh giấy tờ. Xong thì công dân bấm Hoàn tất điều chỉnh, tôi đọc lại và điền lại tờ khai ạ."},
    "che_do_dinh": {"md": "Công dân chọn đính kèm vào **một hồ sơ** hay **tách nhiều hồ sơ** ạ.",
                    "tts": "Công dân chọn đính kèm vào một hồ sơ, hay tách nhiều hồ sơ ạ."},
    "dang_dien": {"md": "Tôi đang điền, công dân chờ tôi một chút ạ.", "tts": "Tôi đang điền, công dân chờ tôi một chút ạ."},
    "chu_ho_so": {"md": "Thông tin chủ hồ sơ đã điền — công dân kiểm tra rồi bấm **Xong, sang bước điền tờ khai** ạ.",
                  "tts": "Thông tin chủ hồ sơ đã điền. Công dân kiểm tra rồi bấm Xong, sang bước điền tờ khai ạ."},
    "ke_khai_xong": {"md": "Tờ khai đã điền xong — công dân bấm **Xem trước tờ khai** để kiểm tra; còn ô trống thì bấm **Bổ sung** ạ.",
                     "tts": "Tờ khai đã điền xong. Công dân bấm Xem trước tờ khai để kiểm tra, còn ô trống thì bấm Bổ sung ạ."},
    "dinh_kem": {"md": "Giấy tờ đã đính kèm — công dân rà lại rồi bấm **Bước tiếp theo** trên trang; cần sửa tờ khai thì nói *quay lại* ạ.",
                 "tts": "Giấy tờ đã đính kèm. Công dân rà lại rồi bấm Bước tiếp theo trên trang, cần sửa tờ khai thì nói quay lại ạ."},
    "nhan_ket_qua": {"md": "Công dân chọn cách nhận kết quả rồi tự bấm **Gửi hồ sơ** trên trang ạ.",
                     "tts": "Công dân chọn cách nhận kết quả rồi tự bấm Gửi hồ sơ trên trang ạ."},
    "sau_nop": {"md": "Hồ sơ đã nộp — công dân chọn **đăng xuất** hay **nộp thêm hồ sơ** ạ.",
                "tts": "Hồ sơ đã nộp. Công dân chọn đăng xuất, hay nộp thêm hồ sơ ạ."},
}
CN_XAC_NHAN_TRON = {"md": "Dạ. {nhac_md}", "tts": "Dạ. {nhac_tts}"}
CN_XA_GIAO = {"md": "Dạ, không có gì ạ. {nhac_md}", "tts": "Dạ, không có gì ạ. {nhac_tts}"}
CN_TU_CHOI_TRON = {"md": "Dạ, tôi chưa làm gì thêm ạ. {nhac_md}", "tts": "Dạ, tôi chưa làm gì thêm ạ. {nhac_tts}"}
CN_KHONG_BIET = {"md": "Dạ không sao ạ. {nhac_md}", "tts": "Dạ không sao ạ. {nhac_tts}"}
CN_NGOAI_LUONG_1 = {"md": "Dạ, việc đó tôi chưa hỗ trợ được ạ. {nhac_md}",
                    "tts": "Dạ, việc đó tôi chưa hỗ trợ được ạ. {nhac_tts}"}
CN_NGOAI_LUONG_2 = {"md": "Dạ, mình làm nốt hồ sơ này trước nhé. {nhac_md}", "tts": "Dạ, mình làm nốt hồ sơ này trước nhé. {nhac_tts}"}
# Không hiểu nấc 2 (nấc 1 dùng VOICE_NOT_UNDERSTOOD*), nấc 3 tạm không tự mở mic.
CN_KHONG_HIEU_2 = {"md": "Tôi vẫn chưa rõ ý ạ. Công dân bấm một nút bên dưới, hoặc nói ngắn gọn: {options_md}.",
                   "tts": "Tôi vẫn chưa rõ ý ạ. Công dân bấm một nút bên dưới, hoặc nói ngắn gọn: {options_tts}."}
CN_KHONG_HIEU_2_KHONG_NUT = {"md": "Tôi vẫn chưa rõ ý ạ. Công dân nói lại ngắn gọn, một việc thôi giúp tôi.",
                             "tts": "Tôi vẫn chưa rõ ý ạ. Công dân nói lại ngắn gọn, một việc thôi giúp tôi."}
CN_KHONG_HIEU_3 = {"md": "Tôi chưa hiểu được lời công dân ạ. Công dân **bấm nút trên màn hình**, hoặc nhờ cán bộ tại quầy giúp. "
                         "Tôi tạm không tự mở mic nữa.",
                   "tts": "Tôi chưa hiểu được lời công dân ạ. Công dân bấm nút trên màn hình, hoặc nhờ cán bộ tại quầy giúp. "
                          "Tôi tạm không tự mở mic nữa."}
CN_DI_TIEP_KHONG_CO = {"md": "Dạ, bước này chưa có việc để tôi đi tiếp tự động ạ. {nhac_md}",
                       "tts": "Dạ, bước này chưa có việc để tôi đi tiếp tự động ạ. {nhac_tts}"}
CN_DI_TIEP_THIEU_O = {"md": "Tờ khai còn **{required} ô bắt buộc** trống, cổng sẽ chặn Xem trước — công dân bấm **Bổ sung các thông "
                            "tin còn thiếu** để tôi hỏi từng ô ạ.",
                      "tts": "Tờ khai còn {required} ô bắt buộc trống, cổng sẽ chặn xem trước. Công dân bấm Bổ sung các thông tin "
                             "còn thiếu để tôi hỏi từng ô ạ."}
CN_QUAY_LAI_KHONG_CO = {"md": "Dạ, ở bước này không có bước trước để quay lại ạ. {nhac_md}",
                        "tts": "Dạ, ở bước này không có bước trước để quay lại ạ. {nhac_tts}"}
# Làm lại / xoá việc đã làm bằng lời: hỏi một câu, nói rõ hậu quả.
CN_LAM_LAI_HOI = {"md": "Công dân muốn **{label}** đúng không ạ? {hau_qua_md} Nói **Có** hoặc bấm nút để tôi làm; **Không** thì "
                        "tôi giữ nguyên.",
                  "tts": "Công dân muốn {label} đúng không ạ? {hau_qua_tts} Công dân nói Có hoặc bấm nút để tôi làm, nói Không thì "
                         "tôi giữ nguyên."}
CN_HUY_HOI = {"md": "Công dân muốn **bỏ hồ sơ đang làm** để làm thủ tục khác, đúng không ạ? {hau_qua_md} Nói **Có** để bỏ, "
                    "**Không** để tiếp tục.",
              "tts": "Công dân muốn bỏ hồ sơ đang làm để làm thủ tục khác, đúng không ạ? {hau_qua_tts} Công dân nói Có để bỏ, "
                     "nói Không để tiếp tục."}
CN_LAM_LAI_HUY = {"md": "Dạ, tôi giữ nguyên ạ.", "tts": "Dạ, tôi giữ nguyên ạ."}
CN_LAM_LAI_CHON = {"md": "Công dân muốn làm lại việc gì ạ? Bấm chọn bên dưới, hoặc nói rõ: *điền lại tờ khai*, hay *điều chỉnh giấy tờ*.",
                   "tts": "Công dân muốn làm lại việc gì ạ? Bấm chọn bên dưới, hoặc nói rõ: điền lại tờ khai, hay điều chỉnh giấy tờ."}
# Cùng câu, nêu đúng các việc làm lại đang có nút (bước cuối có thêm "đính kèm lại").
CN_LAM_LAI_CHON_VIEC = {"md": "Công dân muốn làm lại việc gì ạ? Bấm chọn bên dưới, hoặc nói rõ: {viec_md}.",
                        "tts": "Công dân muốn làm lại việc gì ạ? Bấm chọn bên dưới, hoặc nói rõ: {viec_tts}."}
CN_GIU_NGUYEN_CHIP = "Không, giữ nguyên"
# Đang điều chỉnh giấy tờ mà nói đi tiếp: bỏ điều chỉnh, giữ tờ khai, làm tiếp bước đang dở.
CN_DIEU_CHINH_HUY = {"md": "Dạ, tôi giữ nguyên tờ khai và giấy tờ đã có, không điền lại.",
                     "tts": "Dạ, tôi giữ nguyên tờ khai và giấy tờ đã có, không điền lại."}
# Bản xem trước tờ khai đang mở: chỉ có hai việc, câu không rõ thì hỏi đúng hai việc đó.
CN_XEM_TRUOC_HOI = {"md": "Tờ khai đang mở xem trước. Công dân muốn **Sửa lại tờ khai** hay **Xác nhận, sang Thành phần hồ sơ** ạ?",
                    "tts": "Tờ khai đang mở xem trước. Công dân muốn sửa lại tờ khai, hay xác nhận sang Thành phần hồ sơ ạ?"}
CN_LOGOUT_HOI = {"md": "Công dân muốn **đăng xuất** tài khoản, hay **nộp thêm hồ sơ** ạ?",
                 "tts": "Công dân muốn đăng xuất tài khoản, hay nộp thêm hồ sơ ạ?"}
CN_HAU_QUA = {
    "refill": {"md": "Tôi sẽ đọc lại giấy tờ và điền lại **cả tờ khai**; phần đã bổ sung sẽ bị ghi đè.",
               "tts": "Tôi sẽ đọc lại giấy tờ và điền lại cả tờ khai, phần đã bổ sung sẽ bị ghi đè."},
    "add_documents": {"md": "Tôi sẽ mở lại danh sách giấy tờ; chốt xong tôi điền lại cả tờ khai.",
                      "tts": "Tôi sẽ mở lại danh sách giấy tờ, chốt xong tôi điền lại cả tờ khai."},
    "docs_done": {"md": "Tôi sẽ đọc lại toàn bộ giấy tờ và điền lại **cả tờ khai**.",
                  "tts": "Tôi sẽ đọc lại toàn bộ giấy tờ và điền lại cả tờ khai."},
    "pick_files_again": {"md": "Tôi sẽ mở cửa sổ chọn tệp để công dân chọn lại.", "tts": "Tôi sẽ mở cửa sổ chọn tệp để công dân chọn lại."},
    "retry_owner_fill": {"md": "Tôi sẽ điền lại khối thông tin chủ hồ sơ.", "tts": "Tôi sẽ điền lại khối thông tin chủ hồ sơ."},
    "business_refill": {"md": "Tôi sẽ chạy lại phần điền với dữ liệu đã đọc.", "tts": "Tôi sẽ chạy lại phần điền với dữ liệu đã đọc."},
    "new_procedure": {"md": "Những gì đã điền, đã đính của hồ sơ này sẽ không giữ lại.",
                      "tts": "Những gì đã điền, đã đính của hồ sơ này sẽ không giữ lại."},
    "khac": {"md": "", "tts": ""},
}
# Nhãn mặc định khi lệnh làm lại đến bằng lời mà không có nút tương ứng trên màn hình.
CN_NHAN_LAM_LAI = {"refill": "Điền lại thông tin", "add_documents": "Điều chỉnh giấy tờ", "pick_files_again": "Chọn lại tệp",
                   "retry_owner_fill": "Điền lại thông tin chủ hồ sơ", "business_refill": "Điền lại",
                   "new_procedure": "Làm thủ tục khác", "docs_done": "Hoàn tất điều chỉnh", "step_back": "Quay lại bước trước"}
# Đi tiếp / quay lại nghe chưa chắc (câu lẫn nhiễu, bỏ lửng): hỏi một câu kèm đúng nút đó, không bấm.
CN_DI_TIEP_HOI = {"md": "Công dân muốn **{label}** phải không ạ? Nói **Có** hoặc bấm nút để tôi làm; **Không** thì tôi giữ nguyên.",
                  "tts": "Công dân muốn {label} phải không ạ? Công dân nói Có hoặc bấm nút để tôi làm, nói Không thì tôi giữ nguyên."}
CN_QUAY_LAI_HOI = {"md": "Công dân muốn **{label}** phải không ạ? Nói **Có** hoặc bấm nút để tôi quay lại; **Không** thì tôi giữ nguyên.",
                   "tts": "Công dân muốn {label} phải không ạ? Công dân nói Có hoặc bấm nút để tôi quay lại, nói Không thì tôi giữ nguyên."}


# ── Dùng lại giấy tờ trong Ví cá nhân của cổng (chat/wallet_reuse.py, chứng thực bản sao) ──
# Chỉ bản tiếng Việt: wallet_reuse.enabled tắt ở chế độ tiếng Mông vì các câu này chưa có bản dịch.
WALLET_CHECKING = {
    "md": "🔎 Tôi xem nhanh **Ví cá nhân** trên cổng xem công dân có giấy tờ đã tải lên ở các hồ sơ trước không ạ…",
    "tts": "Dạ, tôi xem nhanh ví cá nhân trên cổng, công dân chờ chút ạ.",
}
WALLET_ASK = {
    "md": "📂 Ngoài giấy tờ vừa nhận, **Ví cá nhân** trên cổng còn giấy tờ công dân đã tải lên ở các hồ sơ trước"
          "{more}.\n\n**Công dân có muốn chọn thêm giấy tờ nào trong đó không ạ?**",
    "tts": "Dạ, ví cá nhân trên cổng còn giấy tờ công dân đã tải lên ở các hồ sơ trước. Công dân có muốn chọn thêm "
           "không ạ?",
}
WALLET_ASK_MORE = " — tôi đọc **{count} tệp mới nhất**"
WALLET_YES_LABEL = "📂 Có, chọn thêm từ Ví cá nhân"
WALLET_NO_LABEL = "✅ Không, chỉ dùng giấy tờ vừa nhận"
WALLET_FETCHING = {
    "md": "📥 Tôi đang tải **{count} giấy tờ** đã chọn từ Ví cá nhân vào hồ sơ, công dân chờ chút ạ…",
    "tts": "Dạ, tôi đang tải các giấy tờ đã chọn từ ví cá nhân, công dân chờ chút ạ.",
}
WALLET_LIST_READY = {
    "md": "📂 Đây là **{docs} tệp mới nhất** trong Ví cá nhân (tên gốc trên cổng, mới nhất ở trên). Công dân **bấm vào "
          "giấy cần dùng** hoặc nói số, ví dụ “chọn số 2 và 4”, rồi bấm **Dùng các giấy đã chọn** ạ.",
    "tts": "Dạ, đây là các tệp mới nhất trong ví cá nhân. Công dân bấm chọn giấy cần dùng, hoặc nói số thứ tự, ví dụ "
           "chọn số 2 và 4 ạ.",
}
WALLET_PICKED_VOICE = {
    "md": "Đã chọn số **{numbers}**. Công dân nói “xong” hoặc bấm **Dùng các giấy đã chọn** để tôi đính kèm ạ.",
    "tts": "Dạ, đã chọn số {numbers}. Công dân nói xong để tôi đính kèm ạ.",
}
WALLET_PICK_NONE_VOICE = {
    "md": "Tôi chưa nghe ra số nào ạ. Công dân nói số thứ tự trong danh sách, ví dụ “chọn số 2 và 4”, hoặc “bỏ qua”.",
    "tts": "Dạ, tôi chưa nghe ra số nào. Công dân nói số thứ tự, ví dụ chọn số 2 và 4, hoặc nói bỏ qua ạ.",
}
WALLET_IMPORTED = {
    "md": "✓ Đã thêm **{count} giấy tờ** từ Ví cá nhân vào hồ sơ.",
    "tts": "Dạ, tôi đã thêm {count} giấy tờ từ ví cá nhân.",
}
WALLET_UNAVAILABLE = {
    "md": "⚠️ Tôi chưa đọc được Ví cá nhân trên cổng, tôi đính kèm giấy tờ vừa nhận ạ.",
    "tts": "Dạ, tôi chưa đọc được ví cá nhân, tôi đính kèm giấy tờ vừa nhận ạ.",
}
WALLET_ONLY_LABEL = "📂 Chỉ chọn giấy tờ trong Ví cá nhân"
WALLET_ONLY_BACK_LABEL = "↩️ Gửi giấy tờ cách khác"
WALLET_ONLY_EMPTY = {
    "md": "Ví cá nhân trên cổng chưa có giấy tờ nào công dân đã tải lên. Công dân gửi giấy tờ bằng một trong các cách "
          "dưới đây ạ.",
    "tts": "Dạ, ví cá nhân chưa có giấy tờ nào. Công dân gửi giấy tờ bằng một trong các cách dưới đây ạ.",
}
WALLET_ONLY_UNAVAILABLE = {
    "md": "⚠️ Tôi chưa đọc được Ví cá nhân trên cổng. Công dân gửi giấy tờ bằng một trong các cách dưới đây ạ.",
    "tts": "Dạ, tôi chưa đọc được ví cá nhân. Công dân gửi giấy tờ bằng một trong các cách dưới đây ạ.",
}
WALLET_ONLY_NONE_PICKED = {
    "md": "Công dân chưa chọn giấy nào trong Ví cá nhân. Công dân gửi giấy tờ bằng một trong các cách dưới đây ạ.",
    "tts": "Dạ, công dân chưa chọn giấy nào trong ví. Công dân gửi giấy tờ bằng một trong các cách dưới đây ạ.",
}
# Bản có supportsWalletPick: giấy tờ đã ký số (cột "Đã ký số" của ví trên cổng) xếp lên đầu mỗi mục.
WALLET_CHECKING_SIGNED = {
    "md": "🔎 Tôi kiểm tra nhanh **Ví cá nhân** trên Cổng DVC xem công dân có giấy tờ dùng lại được không ạ — chỉ xem "
          "danh sách, chưa mở tệp nào…",
    "tts": "Dạ, tôi kiểm tra nhanh ví cá nhân trên cổng dịch vụ công, công dân chờ chút ạ.",
}
WALLET_ASK_SIGNED = {
    "md": "📂 Ngoài giấy tờ vừa nhận, công dân còn **{docs} giấy tờ** trên Cổng Dịch vụ công: {parts}.{note}"
          "\n\n**Công dân có muốn dùng thêm giấy tờ nào trong đó không ạ?**",
    "tts": "Dạ, ngoài giấy tờ vừa nhận, công dân còn {docs} giấy tờ trên cổng dịch vụ công. Công dân có muốn dùng thêm "
           "không ạ?",
}
WALLET_SIGNED_UPLOADED_PART = "**{count}** tài liệu tải lên ở các hồ sơ trước"
WALLET_SIGNED_ISSUED_PART = "**{count}** tài liệu được cấp"
WALLET_SIGNED_PARTS_JOIN = " và "
WALLET_SIGNED_FIRST_NOTE = " ✍️ **{signed} giấy tờ đã ký số** tôi xếp lên đầu mỗi mục."
WALLET_YES_SIGNED_LABEL = "📂 Có, chọn thêm từ Cổng DVC"
WALLET_LIST_READY_SIGNED = {
    "md": "✓ Tôi tìm thấy **{docs} giấy tờ** trên Cổng DVC, chia 2 mục giống trên cổng: tài liệu tải lên và tài liệu "
          "được cấp.{note}\n\nCông dân **bấm vào giấy cần dùng** hoặc nói số, ví dụ “chọn số 2 và 4”, rồi bấm **Dùng "
          "các giấy đã chọn** ạ.",
    "tts": "Dạ, tôi tìm thấy {docs} giấy tờ, chia hai mục: tài liệu tải lên và tài liệu được cấp. Công dân bấm vào ô, "
           "hoặc nói số thứ tự, ví dụ chọn số hai ạ.",
}


# ── Đánh giá hồ sơ trên Cổng DVC quốc gia ("Dịch vụ công của tôi") — tài khoản Bắc Ninh (chat/dvc_rating.py). Chỉ chạy ở
# tiếng Việt nên chưa có bản Mông.
DVC_RATING_CHIP = "⭐ Đánh giá hồ sơ trên dịch vụ công"
# Mục trên màn danh sách thủ tục (thẻ service_list, khoá dvcRating).
DVC_RATING_LIST_ENTRY = {"title": "Đánh giá hồ sơ trên dịch vụ công", "subtitle": "Hồ sơ đã nộp trên Cổng Dịch vụ công quốc gia", "icon": "⭐"}
DVC_RATING_OPEN = {
    "md": "⭐ **Đánh giá của công dân trên Cổng dịch vụ công**\n\nTôi mở **Dịch vụ công của tôi** để kiểm tra hồ sơ nào "
          "công dân **chưa đánh giá** nhé ạ. Công dân không cần thao tác gì.",
    "tts": "Dạ, tôi mở Dịch vụ công của tôi để kiểm tra hồ sơ nào công dân chưa đánh giá nhé ạ.",
}
DVC_RATING_FOUND = {
    "md": "Tôi đã kiểm tra **{total} hồ sơ đã nộp**: có **{need} hồ sơ chưa đánh giá** ạ.\n\nCông dân chọn mức đánh giá "
          "cho từng hồ sơ, tôi sẽ **bấm đánh giá ngay trên trang** Dịch vụ công của tôi.",
    "tts": "Dạ, có {need} hồ sơ chưa đánh giá ạ. Công dân chọn mức đánh giá, tôi sẽ bấm đánh giá ngay trên trang.",
}
DVC_RATING_NONE = {
    "md": "Tôi đã kiểm tra **{total} hồ sơ đã nộp**: tất cả đều **đã được đánh giá** rồi ạ 👍{draft_note}",
    "tts": "Dạ, tất cả hồ sơ đã nộp đều đã được đánh giá rồi ạ.",
}
DVC_RATING_NONE_DRAFT_NOTE = "\n\nCòn **{drafts} hồ sơ chờ nộp** — chưa nộp nên chưa đánh giá được."
DVC_RATING_LOGIN = {
    "md": "🔐 Để xem hồ sơ, công dân cần **đăng nhập Cổng dịch vụ công** bằng tài khoản VNeID trên trang bên trái ạ.\n\n"
          "Đăng nhập xong tôi tự mở **Dịch vụ công của tôi** và kiểm tra tiếp.",
    "tts": "Dạ, công dân đăng nhập Cổng dịch vụ công bằng VNeID giúp tôi. Đăng nhập xong tôi tự kiểm tra tiếp ạ.",
}
DVC_RATING_SCAN_FAILED = {
    "md": "⚠️ Tôi chưa đọc được danh sách hồ sơ trên trang **Dịch vụ công của tôi** ạ. Công dân bấm **Kiểm tra lại** "
          "giúp tôi, hoặc đánh giá trực tiếp trên trang.",
    "tts": "Dạ, tôi chưa đọc được danh sách hồ sơ. Công dân bấm kiểm tra lại giúp tôi ạ.",
}
DVC_RATING_RETRY_CHIP = "🔄 Kiểm tra lại"
DVC_RATING_LATER_CHIP = "Để sau"
DVC_RATING_APPLY_ALL = {
    "md": "Dạ, tôi bấm **{level}** lần lượt cho **{count} hồ sơ** trên trang ạ.",
    "tts": "Dạ, tôi bấm {level} lần lượt cho {count} hồ sơ ạ.",
}
DVC_RATING_APPLY_ONE = {
    "md": "Dạ, tôi đánh giá **{level}** cho hồ sơ **{name}** (mã {no}) ạ.",
    "tts": "Dạ, tôi đánh giá {level} cho hồ sơ {name} ạ.",
}
DVC_RATING_CLICK_FAILED = {
    "md": "⚠️ Tôi chưa bấm được đánh giá cho hồ sơ **{name}** (mã {no}). Công dân chọn lại trên thẻ, hoặc bấm trực tiếp "
          "trên trang giúp tôi ạ.",
    "tts": "Dạ, tôi chưa bấm được đánh giá cho hồ sơ {name}. Công dân chọn lại giúp tôi ạ.",
}
DVC_RATING_DONE = {
    "md": "🎉 Đã đánh giá xong **{count}/{count} hồ sơ** trên Cổng dịch vụ công. Cảm ơn công dân đã góp ý về chất lượng "
          "phục vụ ạ!",
    "tts": "Dạ, đã đánh giá xong. Cảm ơn công dân đã góp ý về chất lượng phục vụ ạ.",
}
DVC_RATING_LATER = {
    "md": "Dạ, công dân đánh giá sau cũng được ạ. Còn **{left} hồ sơ** chưa đánh giá trên trang **Dịch vụ công của tôi**.",
    "tts": "Dạ, công dân đánh giá sau cũng được ạ.",
}
DVC_RATING_ASK_LOGOUT = {
    "md": "Công dân có muốn **đăng xuất VNeID** luôn không ạ?",
    "tts": "Công dân có muốn đăng xuất vi en ai đi luôn không ạ?",
}
DVC_RATING_ASK_LOGOUT_TIMER = {
    "md": "Công dân có muốn **đăng xuất VNeID** luôn không ạ? Sau **2 phút** tôi tự đăng xuất.",
    "tts": "Công dân có muốn đăng xuất vi en ai đi luôn không ạ? Sau hai phút tôi sẽ tự đăng xuất.",
}
DVC_RATING_BUSY = {
    "md": "Tôi đang kiểm tra hồ sơ trên Cổng DVC, công dân chờ tôi một chút ạ 🙏",
    "tts": "Dạ, công dân chờ tôi một chút ạ.",
}
DVC_RATING_HELP = {
    "md": "Công dân bấm mức đánh giá trên thẻ, hoặc nói **“rất hài lòng cho tất cả”**, **“hài lòng cho tất cả”**, "
          "hoặc **“để sau”** ạ.",
    "tts": "Dạ, công dân bấm mức đánh giá trên thẻ, hoặc nói rất hài lòng cho tất cả, hoặc để sau ạ.",
}
DVC_RATING_LEVELS = {"rat": "Rất hài lòng", "hai": "Hài lòng", "khong": "Không hài lòng"}
DVC_RATING_CARD = {
    "title": "⭐ ĐÁNH GIÁ CỦA CÔNG DÂN TRÊN CỔNG DVC",
    "sub": "Đánh giá chất lượng phục vụ của cơ quan xử lý hồ sơ. Đánh giá được gửi ngay khi công dân chọn.",
    "allLabel": "😊 Rất hài lòng cho tất cả",
    "laterLabel": "Để sau",
    "busyLabel": "Đang bấm “{level}” trên trang…",
    "ratedLabel": "✓ Đã đánh giá: {level}",
    "failedLabel": "⚠️ Chưa bấm được — chọn lại",
    "seeLabel": "Xem hồ sơ này trên trang ›",
    "countLeft": "Còn {left}/{all}",
    "countDone": "Đã xong {all}/{all}",
    "nosLabel": "Mã {no}",
    "submittedLabel": "Nộp {date}",
    "draftNote": "📝 {drafts} hồ sơ chờ nộp chưa nộp nên chưa đánh giá được.",
    "pickedUser": "{level} · {name}",
    "allUser": "{level} cho tất cả",
}
DVC_RATING_VOICE_ALL = "{level} cho tất cả hồ sơ"
DVC_RATING_VOICE_ONE = "{level} cho hồ sơ {name}"

# Câu sidebar TỰ ĐỌC ngoài lượt chat (voice/config "localSpeech"): cổng lỗi giữa lúc đính kèm, vừa nhận thêm tệp.
LOCAL_SPEECH = {
    "attachRetry": "Dạ dịch vụ công đang lỗi, công dân chờ chút tôi đính kèm lại ạ.",
    "filesReceived": "Tôi đã nhận {count} tệp mà công dân gửi lên nhé.",
}
