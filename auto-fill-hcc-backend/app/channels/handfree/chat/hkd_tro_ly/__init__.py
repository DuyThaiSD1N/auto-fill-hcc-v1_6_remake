"""Trợ lý hộ kinh doanh: thành lập hộ kinh doanh bằng hỏi đáp, đi lần lượt TỪNG KHỐI trên cổng HkdOnline.

Mỗi khối: mở khối (extension bấm menu) → điền sẵn ô đã biết → trỏ từng ô còn thiếu, hỏi, điền ngay ô đó → đọc lại
và chờ công dân xác nhận "Lưu khối này" (khối không phải hỏi gì thì tự lưu) → extension chạy máy điền HkdOnline cho
đúng MỘT trang (pageOrder 1 trang: thêm mã ngành, chọn địa chỉ tỉnh → xã, sao chép tài khoản, tạo thành viên… như
luồng có tờ khai) và báo business_report → sang khối kế. Cổng reload toàn trang sau mỗi postback nên BE giữ trạng thái
(khối nào, ô nào); extension chỉ làm từng thao tác nhỏ và báo trang đang đứng qua page_status (businessPageKey).

Hai mức, cùng một vòng:
- Không có giấy tờ (nút trên thẻ đồng ý): hỏi mọi ô, kể cả ô không bắt buộc (bỏ qua được).
- Có giấy tờ: pipeline đọc như cũ; mỗi khối điền sẵn từ giấy, chỉ hỏi ô bắt buộc còn thiếu; ngành chỉ có tên → agent
  tra mã. Tệp đính kèm chạy cùng lần lưu khối cuối.

Chỉ bật khi extension khai supportsHkdTroLy và không ở chế độ tiếng Mông (câu thoại mới chưa có bản dịch). Bản extension
cũ trên chợ không khai cờ → luồng tải tờ khai như trước.

Bản Cổng DVC quốc gia (dang-ky-thanh-lap-ho-kinh-doanh, trang nộp một trang SurveyJS, cờ supportsHkdTroLyDvcqg) — chỉ có
mức không giấy tờ, cùng vòng hỏi (mục, cách hiểu câu trả lời, tra mã ngành), khác ở chỗ:
- cổng hỏi NGƯỜI NỘP đầu tiên (radio "Người có thẩm quyền ký giấy đề nghị" / "Người được ủy quyền") → hỏi câu đó trước,
  ủy quyền thì thêm phần chủ hộ nhập tay;
- một trang: không mở / lưu khối — hỏi tới ô nào điền ngay ô đó (hkd_fill mang ô SurveyJS do mapper của pipeline
  dang_ky_thanh_lap_ho_kinh_doanh phát), sửa mục phần trước cũng điền ngay;
- hỏi xong: điền lại cả tờ khai (fill_fields) rồi giao luồng một trang (chat/tu_phap_moi): kết luận, bổ sung ô, cách nhận
  kết quả, nộp. Giấy tờ (giấy đề nghị đã ký, giấy ủy quyền) đính sau bằng nút riêng — chỉ đính, không đọc lại để điền.
"""
import asyncio
import json
import logging
import re
import time
import unicodedata
from datetime import datetime, timedelta, timezone

from app.channels.handfree.chat import script_vi as vi
from app.channels.handfree.chat import store
from app.channels.handfree.chat.hkd_tro_ly import agents, hoi_dap, nganh_nghe, to_khai
from app.channels.handfree.chat.intents import Intent, fold
from app.pipelines.dang_ky_kinh_doanh.process import mapper

logger = logging.getLogger(__name__)

CAPABILITY = "supportsHkdTroLy"
NAME_CHECK_CAPABILITY = "supportsHkdCheckName"
PREPARE_CAPABILITY = "supportsHkdPrepare"
SUBMIT_CAPABILITY = "supportsHkdSubmit"
SUBMIT_SEND = "__action:hkd_submit"
# Nút "Tải tờ khai bản giấy (docx)" (luồng không giấy tờ): extension biết lệnh download_file và gửi thông tin chủ hộ
# đọc lại sau khi sao chép tài khoản.
DOCX_CAPABILITY = "supportsHkdDeclarationDocx"
DOCX_SEND = "__action:hkd_docx"
ATTACH_DOCS_SEND = "__action:hkd_attach_docs"
# Đính giấy tờ (gồm tờ khai đã ký) sau khi lưu đủ khối: trước bước Chuẩn bị (đính sau Chuẩn bị thì phải chuẩn bị lại).
_ATTACH_PHASES = ("ready_prepare", "prepare_failed", "done")
# Lối vào "không có tờ khai, giấy tờ — làm cùng trợ lý" (nút thẻ đồng ý, nút chọn cách gửi giấy, ý định nói). False =
# công tắc tắt: ẩn mọi lối vào, công dân luôn phải đưa giấy tờ.
NO_DOCS_ENABLED = True
MEMBERS_PAGE = "thong-tin-ve-thanh-vien"
AUTH_PAGE = "thong-tin-uy-quyen"
_OWNER_PAGE = "chu-ho-kinh-doanh"
_REG_TYPE_PAGE = "hinh-thuc-dang-ky"
_SUBMITTER_PAGE = "nguoi-nop-ho-so"
_NGANH_PAGE = "nganh-nghe-kinh-doanh"
_CONFIRM = "__xac_nhan__"
_CONFIRM_LIST = "__xac_nhan_danh_sach__"
_ACTIONS = {"hkd_no_docs", "hkd_answer", "hkd_value", "hkd_pick", "hkd_skip", "hkd_save", "hkd_resume",
            "hkd_fill_block", "hkd_fill_missing", "hkd_prepare", "hkd_submit", "hkd_docx", "hkd_attach_docs",
            "hkd_refill", "hkd_retry"}
# Chờ máy điền / cổng báo lại quá lâu (trang đứng, tải lại giữa chừng): câu nói / nút bấm kế tiếp nhận nút Thử lại.
# Watcher chỉ báo khi trang đổi nên BE không tự hẹn giờ được — mốc này chỉ xét khi có lượt mới về.
_WAIT_LIMIT_S = {"block": 45, "all": 150, "prepare": 60, "nganh": 90}
REFILL_SEND = "__action:hkd_refill"
# Có giấy tờ: sau lượt điền theo giấy vẫn cho điều chỉnh giấy tờ (đọc lại, hỏi lại theo giấy mới) / điền lại các khối.
_REDO_PHASES = ("offer", "ready_prepare", "prepare_failed", "ready_submit", "done")
# Khối thêm dòng vào bảng của cổng (không điền ngay từng ô được): xác nhận danh sách → điền lên trang → xác nhận lưu.
_LIST_PAGES = (_NGANH_PAGE, MEMBERS_PAGE)
_SKIP_WORDS = {"khong", "khong co", "khong co a", "khong a", "bo qua", "khong co gi", "khong can"}
# Địa chỉ hỏi lần lượt từng phần (đúng thứ tự ô trên cổng: chọn tỉnh mới nạp danh sách xã). Tỉnh luôn hỏi dù cổng để
# sẵn tỉnh của tài khoản — hộ có thể kinh doanh / ở tỉnh khác.
_ADDR_PARTS = ("tinh", "xa", "diaChi")
_OPEN_RETRY_SECONDS = 8
_THREAD_KEEP = 4
_OPEN_MAX_TRIES = 3

# Thứ tự khối = menu "Khối dữ liệu" của cổng. "Hình thức đăng ký" không hỏi: chọn mặc định "Thành lập mới" rồi lưu.
# Khối thành viên chỉ có khi chủ thể là các thành viên hộ gia đình; khối ủy quyền chỉ có khi người nộp là người được ủy
# quyền.
_BLOCKS = [
    (_REG_TYPE_PAGE, []),
    ("dia-chi", ["dia_chi_kd", "dien_thoai", "email", "fax", "website", "khong_kd_tru_so"]),
    (_NGANH_PAGE, []),
    ("ten-ho-kinh-doanh", ["ten_ho", "ten_ho_giu", "ten_nuoc_ngoai", "ten_nuoc_ngoai_giu", "ten_viet_tat",
                           "ten_viet_tat_giu"]),
    (_OWNER_PAGE, ["chu_the", "chu_ho_la_ban", "chu_ho_ho_ten", "chu_ho_gioi_tinh", "chu_ho_ngay_sinh",
                   "chu_ho_so_dinh_danh", "noi_o"]),
    (MEMBERS_PAGE, []),
    ("thong-tin-ve-von", ["von"]),
    ("thong-tin-ve-thue", ["dia_chi_thue", "dia_chi_thue_khac", "ngay_bat_dau", "so_lao_dong"]),
    (_SUBMITTER_PAGE, ["nguoi_nop_noi_o"]),
    (AUTH_PAGE, []),
]

# Mục hỏi: loại giá trị (hoi_dap.check), "skip" = ô không bắt buộc (bỏ qua được), "optional" = chỉ hỏi khi không có
# giấy tờ (có tờ khai mà ô trống nghĩa là không kê khai), "same" = nhận "giống …".
_SLOTS = {
    "dia_chi_kd": {"kind": "address"},
    "dien_thoai": {"kind": "phone"},
    "email": {"kind": "email", "skip": True},
    "fax": {"kind": "text", "skip": True, "optional": True},
    "website": {"kind": "website", "skip": True, "optional": True},
    "khong_kd_tru_so": {"kind": "yesno", "skip": True, "optional": True},
    "ten_ho": {"kind": "text"},
    "ten_nuoc_ngoai": {"kind": "text", "skip": True, "optional": True},
    "ten_viet_tat": {"kind": "text", "skip": True, "optional": True},
    # Cổng báo có tên trùng / tương tự → hỏi giữ tên hay đổi (true = giữ).
    "ten_ho_giu": {"kind": "yesno"},
    "ten_nuoc_ngoai_giu": {"kind": "yesno"},
    "ten_viet_tat_giu": {"kind": "yesno"},
    "chu_ho_la_ban": {"kind": "yesno"},
    "chu_ho_ho_ten": {"kind": "text"},
    "chu_ho_gioi_tinh": {"kind": "gender"},
    "chu_ho_ngay_sinh": {"kind": "date"},
    "chu_ho_so_dinh_danh": {"kind": "id12"},
    "chu_the": {"kind": "chu_the"},
    "noi_o": {"kind": "address", "same": True},
    "von": {"kind": "money"},
    "dia_chi_thue": {"kind": "yesno"},
    "dia_chi_thue_khac": {"kind": "address"},
    "ngay_bat_dau": {"kind": "date", "skip": True},
    "so_lao_dong": {"kind": "int", "skip": True},
    "nguoi_nop_noi_o": {"kind": "address"},
}
_MEMBER_SLOTS = {
    "tv_ho_ten": {"kind": "text"},
    "tv_gioi_tinh": {"kind": "gender"},
    "tv_ngay_sinh": {"kind": "date"},
    "tv_so_dinh_danh": {"kind": "id12"},
    "tv_noi_o": {"kind": "address", "same": True},
    "tv_them": {"kind": "yesno"},
}
# Mục → field tờ khai (schema pipeline): có giấy tờ mà field đã có thì không hỏi.
_FROM_DOCS = {
    "dia_chi_kd": ("TruSo_DiaChi",),
    "dien_thoai": ("TruSo_DienThoai", "ChuHo_DienThoai"),
    "email": ("ChuHo_Email", "TruSo_Email"),
    "ten_ho": ("HoKinhDoanh_Ten",),
    "von": ("Von_SoTien",),
    "ngay_bat_dau": ("Thue_NgayBatDau",),
    "so_lao_dong": ("Thue_SoLaoDong",),
    "noi_o": ("ChuHo_DiaChi",),
    "fax": ("TruSo_Fax",),
    "website": ("TruSo_Website",),
    "ten_nuoc_ngoai": ("HoKinhDoanh_TenNuocNgoai",),
    "ten_viet_tat": ("HoKinhDoanh_TenVietTat",),
}
# Tên kiểm trùng bằng API của nút "Kiểm tra trùng tên" (extension gọi): mục tên → (loại API, field tờ khai).
# Tên viết tắt: nút kiểm của cổng gọi nhầm hàm kiểm tên tiếng Việt (đọc ô tên chính) → kiểm bằng API tên tiếng Việt với
# chính tên viết tắt.
_NAME_CHECK = {"ten_ho": ("vi", "HoKinhDoanh_Ten"), "ten_nuoc_ngoai": ("f", "HoKinhDoanh_TenNuocNgoai"),
               "ten_viet_tat": ("vi", "HoKinhDoanh_TenVietTat")}
# Tiền tố loại hình người dân hay nói / ghi kèm tên ("hộ kinh doanh …"): cổng đã có ô chọn "HỘ KINH DOANH" riêng, ô tên
# chỉ chứa phần sau (mapper cũng bỏ khi điền) — kiểm trùng phải theo đúng chữ trong ô.
_NAME_PREFIX_RE = re.compile(r"^(?:hộ\s+kinh\s+doanh|hộ\s+kd|hkd)\b[\s:.\-–]*", re.IGNORECASE)
# Có giấy tờ: hình thức đăng ký đã chọn lúc điền luôn → vòng bổ sung không mở lại. Người nộp vẫn đi đủ bước (sao chép
# tài khoản, so chủ hộ trên giấy, chọn vai trò, hỏi nơi ở người nộp thay), kéo theo khối Ủy quyền khi cần.
_NO_REVIEW_PAGES = (_REG_TYPE_PAGE,)
_P = "ctl00$C$"
_OWN = _P + "OWN_PCtl$PERSCtl$"
_TAX = _P + "UC_DW_TAXEditCtl$"
# Ô trên cổng của từng mục: trỏ (tô sáng) khi hỏi; mục không có _FILL_RE thì cũng là field điền ngay khi có câu trả lời.
_DOM = {
    "dia_chi_kd": [_P + "ADDRCtl$CITY_IDFld", _P + "ADDRCtl$WARD_IDFld", _P + "ADDRCtl$STREET_NUMBERFld"],
    "dien_thoai": [_P + "DCONTClt$HO_PHONEFld"],
    "email": [_P + "DCONTClt$HO_EMAILFld"],
    "fax": [_P + "DCONTClt$HO_FAXFld"],
    "website": [_P + "DCONTClt$HO_URLFld"],
    "khong_kd_tru_so": [_P + "NO_BUSINESS_HEADOFFICEld"],
    "ten_ho": [_P + "NAMEFld"],
    "ten_nuoc_ngoai": [_P + "NAME_FFld"],
    "ten_viet_tat": [_P + "SHORT_NAMEFld"],
    "chu_ho_la_ban": [_P + "OWN_PCtl$btnIS_SIGNER"],
    "chu_ho_ho_ten": [_OWN + "FULL_NAMEFld"],
    "chu_ho_gioi_tinh": [_OWN + "GENDER_IDFld"],
    "chu_ho_ngay_sinh": [_OWN + "DATE_OF_BIRTHFld"],
    "chu_ho_so_dinh_danh": [_OWN + "PERS_DOC_NOFld"],
    "chu_the": [_P + "OWNER_TYPE_RbBox"],
    "noi_o": [_OWN + "ADDRCCtl$CITY_IDFld", _OWN + "ADDRCCtl$WARD_IDFld", _OWN + "ADDRCCtl$STREET_NUMBERFld"],
    "von": [_P + "CPT_CHARTER_AMOUNTFld"],
    "dia_chi_thue": [_TAX + "REP_RECV_ADDR_TYPEFld"],
    "dia_chi_thue_khac": [_TAX + "ADDRCtl$CITY_IDFld", _TAX + "ADDRCtl$WARD_IDFld", _TAX + "ADDRCtl$STREET_NUMBERFld"],
    "ngay_bat_dau": [_TAX + "BUSINESS_START_DATEFld"],
    "so_lao_dong": [_TAX + "TOTAL_OF_LABORSFld"],
    "nguoi_nop_noi_o": [_P + "PERSCtl$ADDRCCtl$CITY_IDFld", _P + "PERSCtl$ADDRCCtl$WARD_IDFld",
                        _P + "PERSCtl$ADDRCCtl$STREET_NUMBERFld"],
}
# Mục gồm nhiều field (khối địa chỉ: quốc gia, tỉnh, xã, số nhà; nút sao chép tài khoản).
_FILL_RE = {
    "dia_chi_kd": re.compile(r"^ctl00\$C\$ADDRCtl\$"),
    "noi_o": re.compile(r"OWN_PCtl\$PERSCtl\$ADDRCCtl\$"),
    "dia_chi_thue": re.compile(r"UC_DW_TAXEditCtl\$(REP_RECV_ADDR_TYPEFld|ADDRCtl\$)"),
    "dia_chi_thue_khac": re.compile(r"UC_DW_TAXEditCtl\$(REP_RECV_ADDR_TYPEFld|ADDRCtl\$)"),
    "ten_ho": re.compile(r"\$(NAMEFld|DROP_NAME_TYPE)$"),
    "chu_ho_la_ban": re.compile(r"^__copyAccount$"),
    "nguoi_nop_noi_o": re.compile(r"^ctl00\$C\$PERSCtl\$ADDRCCtl\$"),
}


def _slot_of(name: str, key: str) -> bool:
    rx = _FILL_RE.get(key)
    return bool(rx.search(name)) if rx else name in _DOM.get(key, [])


# ── Bản Cổng DVC quốc gia (trang nộp một trang SurveyJS) ──
DVCQG_KEY = "dang-ky-thanh-lap-ho-kinh-doanh"
DVCQG_CAPABILITY = "supportsHkdTroLyDvcqg"
# Extension báo lại kết quả điền bảng ngành (hkd_filled: mã cổng không có trong danh mục). Danh mục ngành của cổng ít
# ngành hơn danh mục cấp 4 đầy đủ → chốt danh sách ngành thì điền lên trang, chờ báo, mã thiếu thì hỏi ngành thay thế.
# Không có cờ: điền bảng rồi đi tiếp như trước.
NGANH_CHECK_CAPABILITY = "supportsHkdNganhCheck"
_DV_NGUOI_NOP = "dv-nguoi-nop"
_DV_CHU_HO = "dv-chu-ho"
# Phần theo thứ tự trên biểu mẫu cổng. Người nộp đứng đầu (cổng hỏi trước); phần chủ hộ chỉ khi người được ủy quyền nộp
# thay (chủ hộ tự nộp thì cổng đổ nhân thân, thường trú theo tài khoản). Ngành dùng chung khoá trang với HkdOnline để
# đi chung các bước tra mã / chọn ngành chính.
_BLOCKS_DVCQG = [
    (_DV_NGUOI_NOP, ["chu_ho_la_ban", "nn_dien_thoai", "nn_email", "nn_noi_o"]),
    (_DV_CHU_HO, ["chu_ho_ho_ten", "chu_ho_gioi_tinh", "chu_ho_ngay_sinh", "chu_ho_so_dinh_danh", "chu_ho_dan_toc",
                  "chu_ho_thuong_tru", "chu_ho_noi_o_dv", "chu_ho_dien_thoai"]),
    ("dv-ten-ho", ["ten_ho", "ten_nuoc_ngoai", "ten_viet_tat"]),
    ("dv-tru-so", ["dia_chi_kd", "dien_thoai", "email", "fax", "website", "khong_kd_tru_so"]),
    (_NGANH_PAGE, []),
    ("dv-von", ["von"]),
    ("dv-thue", ["dia_chi_thue", "dia_chi_thue_khac", "ngay_bat_dau", "so_lao_dong"]),
    ("dv-chu-the", ["chu_the"]),
    # Bảng thành viên hộ gia đình: chỉ khi chủ thể là các thành viên hộ gia đình. Dòng chủ hộ extension lấy theo phần
    # chủ hộ trên biểu mẫu → chỉ hỏi các thành viên khác (họ tên, giới tính, ngày sinh, số định danh).
    (MEMBERS_PAGE, []),
]
# Mục riêng của bản DVCQG: liên hệ + nơi ở của NGƯỜI NỘP (người đăng nhập — chủ hộ hoặc người được ủy quyền), phần chủ hộ
# nhập tay khi nộp thay (dân tộc, thường trú, nơi ở hiện tại "giống thường trú", điện thoại không bắt buộc).
_SLOTS.update({
    "nn_dien_thoai": {"kind": "phone"},
    "nn_email": {"kind": "email"},
    "nn_noi_o": {"kind": "address"},
    "chu_ho_dien_thoai": {"kind": "phone", "skip": True},
    "chu_ho_dan_toc": {"kind": "text"},
    "chu_ho_thuong_tru": {"kind": "address"},
    "chu_ho_noi_o_dv": {"kind": "address", "same": True},
})
# Ô biểu mẫu DVCQG không bắt buộc (bản HkdOnline bắt buộc, giữ nguyên) → bỏ qua được ở bản DVCQG.
_DV_SKIP = {"dien_thoai"}
# Câu hỏi SurveyJS (tên như mapper pipeline phát) của từng mục: trỏ khi hỏi + lọc ô điền ngay khi có câu trả lời. Mục
# địa chỉ ghi đúng thứ tự tỉnh, xã, số nhà (trỏ đúng phần đang hỏi). Tỉnh / phường trụ sở cổng khoá theo cơ quan đã chọn
# — chỉ để trỏ, mapper không phát.
_DOM_DVCQG = {
    "chu_ho_la_ban": ["citizenloaitokhai"],
    "chu_ho_ho_ten": ["citizennguoidangkyhkd"],
    "chu_ho_gioi_tinh": ["citizengioitinhnguoidangky"],
    "chu_ho_ngay_sinh": ["citizenngaythang"],
    "chu_ho_so_dinh_danh": ["SoDinhdanhcanhanNDK"],
    "chu_ho_dien_thoai": ["câu hỏi5__1779097616381"],
    # Quốc tịch không hỏi: mapper ghi "Việt Nam" (ô vàng) khi có số định danh — điền cùng lượt với dân tộc.
    "chu_ho_dan_toc": ["citizenDantoc_NDK", "citizenQuocTich_NDK"],
    "chu_ho_thuong_tru": ["bảng3__1782890713158", "citizenxanguoidangky", "Diachichitietnoithuongtrunguoidangky"],
    "chu_ho_noi_o_dv": ["Noiohientaitinh", "Noiohientaiphuong", "Noiohientaichitiet"],
    "ten_ho": ["tenHoKinhDoanh"],
    "ten_nuoc_ngoai": ["tenNuocNgoai"],
    "ten_viet_tat": ["tenVietTat"],
    "dia_chi_kd": ["tinhThanhTruSo", "phuongXaTruSo", "diaChiChiTiet"],
    "dien_thoai": ["dienThoai"],
    "email": ["Thudientu"],
    "fax": ["fax"],
    "website": ["website"],
    "khong_kd_tru_so": ["khongHoatDongTaiTruSo"],
    "nganh": ["nganhNgheKinhDoanh"],
    "von": ["vonKinhDoanh"],
    # Cổng không có ô chọn "giống trụ sở": chỉ kê khai địa chỉ nhận thông báo thuế khi khác trụ sở.
    "dia_chi_thue": ["câu hỏi8__1782890713158"],
    "dia_chi_thue_khac": ["câu hỏi8__1782890713158", "câu hỏi9__1782890713158", "câu hỏi7__1782890713158"],
    "ngay_bat_dau": ["ngayBatDauHoatDong"],
    "so_lao_dong": ["soLuongLaoDong"],
    "chu_the": ["doiTuongThanhLap"],
    # = mapper.MEMBERS_FIELD của pipeline (tên thật trên cổng chưa biết, extension tìm bảng theo tiêu đề cột).
    "thanh_vien": ["thanhVienHoGiaDinh"],
}
# Ô của người nộp đổi theo lựa chọn người nộp (cổng hiện khối "chủ hộ tự nộp" hoặc khối "người được ủy quyền").
_DOM_DVCQG_ROLE = {
    "nn_dien_thoai": {True: ["citizenPhone1"], False: ["citizensdt"]},
    "nn_email": {True: ["citizenEmail1"], False: ["citizenEmail"]},
    "nn_noi_o": {True: ["tinhThanhhientai", "phuongXahientai", "câu hỏi1__1782221422172"],
                 False: ["câu hỏi4__1761724625529", "câu hỏi5__1761724625529", "câu hỏi3__1761724625529"]},
}


def _dvcqg(st: dict | None) -> bool:
    return bool((st or {}).get("dvcqg"))


def _table(st: dict) -> list:
    """Bảng khối → mục của luồng đang chạy (HkdOnline hay bản Cổng DVC quốc gia)."""
    return _BLOCKS_DVCQG if _dvcqg(st) else _BLOCKS


def _dom(st: dict, key: str) -> list[str]:
    """Ô trên cổng của một mục (để trỏ khi hỏi)."""
    if not _dvcqg(st):
        return _DOM.get(key) or []
    if key.startswith("nganh"):
        return _DOM_DVCQG["nganh"]
    if key.startswith("tv_"):
        return _DOM_DVCQG["thanh_vien"]
    role = st["values"].get("chu_ho_la_ban")
    if key in _DOM_DVCQG_ROLE:
        return _DOM_DVCQG_ROLE[key].get(role, []) if isinstance(role, bool) else []
    return _DOM_DVCQG.get(key) or []


# ── Bật / trạng thái ──

def active(conv: dict, proc: dict | None) -> bool:
    if not proc or (conv.get("lang") or "vi") == "hmong":
        return False
    if proc.get("enterpriseFlow"):
        # Thành lập công ty (cổng ĐKKD qua mạng): chỉ luồng đọc giấy → máy điền, không có vòng hỏi đáp từng khối HkdOnline.
        return False
    caps = conv.get("client_capabilities") or {}
    if proc.get("key") == DVCQG_KEY:
        # Bản Cổng DVC quốc gia: extension phải điền / trỏ được ô SurveyJS theo lệnh hkd_fill / hkd_focus.
        return bool(caps.get(DVCQG_CAPABILITY))
    return bool(proc.get("businessWorkflow") == "create" and caps.get(CAPABILITY))


def asking(conv: dict) -> bool:
    st = conv.get("hkd") or {}
    # check_name: đang chờ extension báo kết quả kiểm trùng tên — câu nói lúc đó vẫn thuộc vòng hỏi (xem handle).
    return ((st.get("phase") in ("ask", "confirm", "confirm_list", "check_name") or _waited_too_long(st))
            and not st.get("paused"))


def _wait_kind(st: dict) -> str:
    if st.get("phase") == "prepare":
        return "prepare"
    if st.get("phase") == "nganh_check":
        return "nganh"
    if st.get("phase") == "saving":
        return "all" if st.get("fill_all") else "block"
    return ""


def _wait_start(st: dict) -> float:
    return float((st.get("prepare_at") if _wait_kind(st) == "prepare" else st.get("saving_at")) or 0)


def _waited_too_long(st: dict) -> bool:
    kind = _wait_kind(st)
    return bool(kind) and time.time() - _wait_start(st) >= _WAIT_LIMIT_S[kind]


def _wait_what(st: dict) -> str:
    kind = _wait_kind(st)
    if kind == "prepare":
        return vi.HKD_WAIT_PREPARE
    if kind == "nganh":
        return vi.HKD_DV_WAIT_NGANH
    return vi.HKD_WAIT_ALL if kind == "all" else vi.HKD_WAIT_BLOCK.format(label=_label(_page(st)))


def _wait_reply(st: dict):
    """Lượt mới về giữa lúc chờ lưu / chuẩn bị: chưa quá mốc → báo đang làm; quá mốc → mời Thử lại."""
    if not _waited_too_long(st):
        return _reply(_say(vi.HKD_STILL_WAITING, what=_wait_what(st)))
    st["stuck_said"] = _wait_start(st)  # page_status chỉ nhắc một lần cho mỗi lượt chờ
    return _reply(_say(vi.HKD_STUCK, what=_wait_what(st)),
                  [{"label": vi.HKD_RETRY_LABEL, "send": "__action:hkd_retry", "solid": True}])


def _retry(conv: dict):
    """Thử lại đúng việc đang chờ: chuẩn bị hồ sơ, điền lại / điền cả hồ sơ, hoặc lưu (điền) lại khối đang mở."""
    st = conv["hkd"]
    if _wait_kind(st) == "prepare":
        st["prepare_at"] = time.time()
        return _reply(_say(vi.HKD_PREPARING), actions=[{"type": "hkd_prepare"}])
    if _wait_kind(st) == "nganh":
        return _dv_check_nganh(conv)
    if st.get("refilling"):
        return _refill(conv)
    if st.get("fill_all"):
        return _fill_all(conv)
    st["phase"] = "confirm_list" if st.get("fill_only") else "confirm"
    return _save(conv)


def no_docs_on(conv: dict, proc: dict | None) -> bool:
    return NO_DOCS_ENABLED and active(conv, proc)


def consent_card_extra(conv: dict, proc: dict | None) -> dict:
    """Nút "không có giấy tờ" trên thẻ đồng ý — extension cũ không biết khoá này nên không vẽ."""
    return {"no_docs_label": vi.HKD_NO_DOCS_LABEL} if no_docs_on(conv, proc) else {}


def no_docs_chip(conv: dict, proc: dict | None) -> dict | None:
    if not no_docs_on(conv, proc) or conv.get("hkd"):
        return None
    return {"label": vi.HKD_NO_DOCS_LABEL, "send": "__action:hkd_no_docs"}


def needs_review(conv: dict, proc: dict | None) -> bool:
    """Pipeline đọc giấy tờ xong (business_ready) mà chưa vào vòng đi từng khối."""
    return (active(conv, proc) and conv.get("pipeline_status") == "business_ready"
            and not conv.get("hkd_checked") and not conv.get("business_action_started"))


def _say(tpl: dict, **kw) -> tuple[str, str]:
    if "error" in kw:
        from app.channels.handfree.chat.flow import _short_error
        kw["error"] = _short_error(kw["error"])
    return tpl["md"].format(**kw), tpl["tts"].format(**kw)


def _join(*parts: tuple[str, str]) -> tuple[str, str]:
    # Nhiều mục ghi trong cùng một lượt chỉ đọc MỘT câu "Đã ghi xong" (không đọc lại từng giá trị — tốn thời gian).
    tts = re.sub(rf"(?:{re.escape(_NOTED_TTS)})+", _NOTED_TTS, "".join(p[1] for p in parts))
    return "".join(p[0] for p in parts), tts


def _reply(text: tuple[str, str], chips: list | None = None, actions: list | None = None):
    from app.channels.handfree.chat.flow import Reply
    r = Reply(text[0], text[1])
    r.actions = list(actions or [])
    r.chips = list(chips or [])
    return r


def _json(v) -> str:
    return json.dumps(v, ensure_ascii=False)


def _history(conv: dict) -> list[dict]:
    """Hội thoại gần (cùng cỡ agent chuyên môn) — để hiểu câu nói tiếp / sửa giá trị trợ lý vừa đọc lại."""
    return store.recent_dialogue(conv, agents.context.SPECIALIST_TURNS * 2)


def _location(conv: dict) -> str:
    loc = conv.get("location") or {}
    return ", ".join(x for x in (loc.get("ward"), loc.get("province")) if x)


def _has(value) -> bool:
    if isinstance(value, dict):
        return bool(value.get("xa") or value.get("tinh"))
    return value not in (None, "", [])


def _spec(key: str) -> dict:
    return _SLOTS.get(key) or _MEMBER_SLOTS.get(key) or {}


def _skippable(st: dict | None, key: str) -> bool:
    """Mục bỏ qua được (ô không bắt buộc của cổng đang chạy)."""
    return bool(_spec(key).get("skip")) or (_dvcqg(st) and key in _DV_SKIP)


def _current(st: dict, key: str):
    return (st.get("member") or {}).get(key) if key.startswith("tv_") else st["values"].get(key)


def _addr_part(value) -> str:
    """Phần địa chỉ còn phải hỏi ("" = đủ, "giống …", hoặc lấy theo giấy)."""
    if not isinstance(value, dict):
        return "" if value else "tinh"
    return next((p for p in _ADDR_PARTS if not value.get(p)), "")


def _merge_addr(old, new):
    """Ghép phần địa chỉ vừa nghe vào phần đã có; đổi sang tỉnh khác thì bỏ xã, số nhà cũ (không thuộc tỉnh mới)."""
    if not isinstance(new, dict) or not isinstance(old, dict):
        return new
    if new.get("tinh") and old.get("tinh") and fold(mapper._clean_city(new["tinh"])) != fold(
            mapper._clean_city(old["tinh"])):
        old = {}
    return {**old, **{k: v for k, v in new.items() if v}}


def _blocks(st: dict) -> list[str]:
    if _dvcqg(st):
        return [page for page, _ in _BLOCKS_DVCQG
                if (page != _DV_CHU_HO or st["values"].get("chu_ho_la_ban") is False)
                and (page != MEMBERS_PAGE or st["values"].get("chu_the") == "ho_gia_dinh")]
    return [page for page, _ in _BLOCKS
            if (page != MEMBERS_PAGE or st["values"].get("chu_the") == "ho_gia_dinh")
            and (page != AUTH_PAGE or _submitter_authorized(st))]


def _submitter_authorized(st: dict) -> bool:
    """Người nộp chọn "Người được ủy quyền": người đăng nhập khác chủ hộ (trừ địa bàn ép "Người có thẩm quyền ký")."""
    return st.get("submitter_owner") is False and not st.get("force_self")


def _page(st: dict) -> str:
    return _blocks(st)[st["block"]]


def _label(page: str) -> str:
    return vi.HKD_DV_BLOCK_LABELS.get(page) or vi.HKD_BLOCK_LABELS.get(page, page)


# ── Mục còn phải hỏi trong khối ──

def _needed(st: dict, key: str) -> bool:
    values, skipped = st["values"], set(st.get("skipped") or [])
    value = values.get(key)
    done = not _addr_part(value) if _SLOTS[key]["kind"] == "address" else _has(value)
    if key in skipped or done or value is False:
        return False
    if key in (st.get("fix_keys") or ()):
        return True  # cổng báo lỗi ô này khi Chuẩn bị → hỏi lại dù điều kiện thường cho là đã đủ
    if key == "dia_chi_thue_khac":
        return values.get("dia_chi_thue") is False
    if key.endswith("_giu"):
        check = (st.get("name_check") or {}).get(key[:-4]) or {}
        return bool(check.get("count")) and check.get("name") == _name_value(st, key[:-4])
    if key.startswith("nn_"):
        return isinstance(values.get("chu_ho_la_ban"), bool)  # liên hệ của người nộp: hỏi sau khi biết ai nộp
    if key == "nguoi_nop_noi_o":
        owner = st.get("submitter_owner")
        # Người nộp thay → luôn hỏi; chủ hộ tự nộp → lấy nơi ở chủ hộ, chỉ hỏi khi chưa có đủ (giấy không ghi nơi ở).
        return owner is False or (owner is True and _owner_address(st) is None)
    if key.startswith("chu_ho_") and key != "chu_ho_la_ban":
        return values.get("chu_ho_la_ban") is False
    if key == "chu_ho_la_ban":
        return st["mode"] == "khong_giay" or not st.get("owner_from_docs")
    if key == "chu_the":
        return st["mode"] == "khong_giay"
    if key == "ngay_bat_dau" and st.get("skip_start_date"):
        return False
    return True


def _nganh_step(st: dict) -> str:
    rows = st.get("nganh") or []
    if st.get("from_docs_codes"):
        return ""
    if not rows:
        return "nganh"
    if any(r.get("ma") and not r.get("chac") for r in rows):
        return "nganh_chon"
    if any(not r.get("ma") for r in rows):
        # Cổng chỉ nhận ngành theo mã (ghi chữ chỉ khi KHÔNG có mã nào) → dòng chưa có mã phải rõ mã hoặc bỏ.
        return "nganh_ro"
    if not st.get("nganh_done"):
        return "nganh_them"  # hỏi tới khi công dân nói hết ngành
    if len(rows) > 1 and not st.get("chinh"):
        return "nganh_chinh"  # ngành chính phải hỏi, không tự chọn (một ngành thì chính là ngành đó)
    return ""


def _member_slots(st: dict) -> dict:
    """Mục hỏi của mỗi thành viên. Bản DVCQG không hỏi nơi ở: có số định danh thì bảng thành viên không bắt buộc quốc
    tịch, dân tộc, thường trú, nơi ở (ghi chú mẫu giấy) — bớt câu hỏi cho từng người."""
    if _dvcqg(st):
        return {k: v for k, v in _MEMBER_SLOTS.items() if k != "tv_noi_o"}
    return _MEMBER_SLOTS


def _member_step(st: dict) -> str:
    if st.get("members_done"):
        return ""
    member = st.get("member") or {}
    for key in (k for k in _member_slots(st) if k != "tv_them"):
        value = member.get(key)
        if _addr_part(value) if key == "tv_noi_o" else not _has(value):
            return key
    return "tv_them"


def _next_field(st: dict) -> str:
    page = _page(st)
    if page == _NGANH_PAGE:
        return _nganh_step(st)
    if page == MEMBERS_PAGE:
        return _member_step(st)
    return next((k for k in dict(_table(st))[page] if _needed(st, k)), "")


# ── Câu hỏi + nút ──

def _dv_question(st: dict, key: str) -> tuple[str, str] | None:
    """Câu hỏi riêng của bản Cổng DVC quốc gia (None = dùng câu chung)."""
    who = vi.HKD_DV_WHO.get(st["values"].get("chu_ho_la_ban"), "")
    if key == "nganh_them" and st.get("nganh_thay"):
        label = st["nganh_thay"][0]
        return _say(vi.HKD_DV_NGANH_THAY, nganh=label, ten=label.split(" · ", 1)[-1])
    if key == "chu_ho_la_ban":
        name = str(st.get("account_name") or "").strip()
        return _say(vi.HKD_DV_QUESTIONS[key], account=vi.HKD_DV_ACCOUNT.format(name=name) if name else "")
    if _spec(key).get("kind") == "address" and key in vi.HKD_DV_ADDR_WHAT:
        part = _addr_part(_current(st, key))
        if part != "tinh":
            return _say(vi.HKD_ADDR_QUESTIONS[part], what=vi.HKD_DV_ADDR_WHAT[key].format(who=who))
    if key in vi.HKD_DV_QUESTIONS:
        return _say(vi.HKD_DV_QUESTIONS[key], who=who, account="")
    return None


def _question(st: dict, key: str) -> tuple[str, str]:
    if _dvcqg(st):
        asked = _dv_question(st, key)
        if asked:
            return asked
    if key == "nganh_chon":
        row = next(r for r in st["nganh"] if r.get("ma") and not r.get("chac"))
        if len(row["ma"]) == 1:
            return _say(vi.HKD_QUESTIONS["nganh_chon_mot"], hoat_dong=row.get("hoatDong") or "",
                        nganh=f"{row['ma'][0]} · {nganh_nghe.ten(row['ma'][0])}", ten=nganh_nghe.ten(row['ma'][0]))
        return _say(vi.HKD_QUESTIONS[key], hoat_dong=row.get("hoatDong") or "")
    if key == "nganh_ro":
        row = next(r for r in st["nganh"] if not r.get("ma"))
        return _say(vi.HKD_QUESTIONS[key], hoat_dong=row.get("hoatDong") or "")
    if key == "nganh_chinh":
        return _say(vi.HKD_QUESTIONS[key], n=len(st["nganh"]))
    if key == "nganh_them":
        names = [r.get("chiTiet") or nganh_nghe.ten(r["ma"][0]) for r in st["nganh"] if r.get("chac")]
        return _say(vi.HKD_QUESTIONS[key], list=", ".join(names))
    if key.endswith("_giu"):
        return _say(vi.HKD_QUESTIONS["ten_giu"])
    if key == "chu_ho_la_ban" and st.get("account_name"):
        return _say(vi.HKD_OWNER_IS_ACCOUNT, name=st["account_name"])
    name = (st.get("member") or {}).get("tv_ho_ten") or ""
    if _spec(key).get("kind") == "address":
        value = _current(st, key)
        part = _addr_part(value)
        if part != "tinh":
            return _say(vi.HKD_ADDR_QUESTIONS[part], what=vi.HKD_ADDR_WHAT[key].format(name=name))
    if key.startswith("tv_"):
        return _say(vi.HKD_QUESTIONS[key], i=len(st.get("members") or []) + 1, name=name)
    return _say(vi.HKD_QUESTIONS[key])


def _chips(st: dict, key: str, target: bool = False) -> list:
    def value(label, v):
        payload = f'"v":{_json(v)}' + (f',"k":{_json(key)}' if target else "")
        return {"label": label, "send": f'__action:hkd_value:{{{payload}}}'}

    if key == "chu_ho_la_ban" and _dvcqg(st):
        # Hai lựa chọn đúng chữ radio "Loại người nộp" của cổng (true = chủ hộ tự nộp).
        return [value(vi.HKD_DV_ROLE_OWNER_LABEL, True), value(vi.HKD_DV_ROLE_PROXY_LABEL, False)]
    if key == "nganh_chon":
        i, row = next((i, r) for i, r in enumerate(st["nganh"]) if r.get("ma") and not r.get("chac"))
        one = len(row["ma"]) == 1
        return [{"label": vi.HKD_NGANH_CONFIRM_LABEL.format(nganh=f"{ma} · {nganh_nghe.ten(ma)}") if one
                 else f"{ma} · {nganh_nghe.ten(ma)}", "send": f'__action:hkd_pick:{{"row":{i},"ma":"{ma}"}}'}
                for ma in row["ma"]]
    if key == "nganh_ro":
        i = next(i for i, r in enumerate(st["nganh"]) if not r.get("ma"))
        return [{"label": vi.HKD_DROP_ACTIVITY_LABEL, "send": f'__action:hkd_pick:{{"row":{i},"drop":true}}'}]
    if key == "nganh_them":
        return [value(vi.HKD_NO_MORE_LABEL, False)]
    if key == "nganh_chinh":
        return [{"label": f"{r['ma'][0]} · {nganh_nghe.ten(r['ma'][0])}",
                 "send": f'__action:hkd_pick:{{"chinh":"{r["ma"][0]}"}}'} for r in st["nganh"] if r.get("chac")]
    spec = _spec(key)
    chips = []
    if key.endswith("_giu"):
        chips = [value(vi.HKD_NAME_KEEP_LABEL, True), value(vi.HKD_NAME_CHANGE_LABEL, False)]
    elif spec.get("kind") == "yesno":
        chips = [value(vi.HKD_YES_LABEL, True), value(vi.HKD_NO_LABEL, False)]
    elif spec.get("kind") == "gender":
        chips = [value(vi.HKD_MALE_LABEL, "Nam"), value(vi.HKD_FEMALE_LABEL, "Nữ")]
    elif spec.get("kind") == "chu_the":
        chips = [value(vi.HKD_INDIVIDUAL_LABEL, "ca_nhan"), value(vi.HKD_HOUSEHOLD_LABEL, "ho_gia_dinh")]
    elif spec.get("kind") == "address":
        current, loc = _current(st, key), st.get("loc") or {}
        part = _addr_part(current)
        if part == "tinh":
            if key == "noi_o":
                chips.append(value(vi.HKD_SAME_HEAD_OFFICE_LABEL, "giong"))
            elif key == "tv_noi_o":
                chips.append(value(vi.HKD_SAME_OWNER_LABEL, "giong"))
            elif key == "chu_ho_noi_o_dv":
                chips.append(value(vi.HKD_DV_SAME_RESIDENCE_LABEL, "giong"))
            if loc.get("province"):
                chips.append(value(loc["province"], {"tinh": loc["province"]}))  # bấm nhanh tỉnh của quầy
        elif part == "xa" and loc.get("ward") and fold(mapper._clean_city(current.get("tinh"))) == fold(
                mapper._clean_city(loc.get("province"))):
            chips.append(value(loc["ward"], {"xa": loc["ward"]}))
    if _skippable(st, key):
        chips.append({"label": vi.HKD_SKIP_LABEL, "send": "__action:hkd_skip"})
    return chips


# ── Hiển thị giá trị ──

def _addr_text(value, key: str = "") -> str:
    if value == "giong":
        if key == "chu_ho_noi_o_dv":
            return vi.HKD_DV_VALUE_SAME_RESIDENCE
        return vi.HKD_VALUE_TEXT["same_owner" if key == "tv_noi_o" else "same_head_office"]
    if not isinstance(value, dict):
        return ""
    return ", ".join(v for v in (value.get("diaChi"), value.get("xa"), value.get("tinh")) if v)


def _show(key: str, value, dvcqg: bool = False) -> tuple[str, str]:
    """(chữ hiển thị, chữ đọc) của một giá trị đã ghi."""
    kind = _spec(key).get("kind")
    if dvcqg and key == "chu_ho_la_ban" and isinstance(value, bool):
        text = vi.HKD_DV_ROLE_OWNER_LABEL if value else vi.HKD_DV_ROLE_PROXY_LABEL
        return text, text
    if kind == "address":
        text = _addr_text(value, key)
        return text, text
    if kind in ("phone", "id12"):
        return str(value), " ".join(str(value))  # đọc từng chữ số để công dân soát
    if kind == "money":
        text = f"{int(value):,}".replace(",", ".") + " đồng"
        return text, text
    if kind == "yesno":
        if key == "chu_ho_la_ban":
            text = vi.HKD_VALUE_TEXT["account_owner" if value else "other_person"]
        elif key == "dia_chi_thue":
            text = vi.HKD_VALUE_TEXT["same_head_office" if value else "other_address"]
        elif key.endswith("_giu"):
            text = vi.HKD_NAME_KEEP_LABEL if value else vi.HKD_NAME_CHANGE_LABEL
        elif key == "khong_kd_tru_so":
            text = vi.HKD_VALUE_TEXT["at_head_office" if value else "not_at_head_office"]
        else:
            text = vi.HKD_YES_LABEL if value else vi.HKD_NO_LABEL
        return text, text
    if kind == "chu_the":
        text = vi.HKD_VALUE_TEXT["individual" if value == "ca_nhan" else "household"]
        return text, text
    return str(value), str(value)


def _noted_current(st: dict, key: str, value) -> tuple[str, str]:
    """Đọc lại giá trị sau khi ghi (địa chỉ: cả phần đã có, không chỉ phần vừa nghe)."""
    return _noted(key, _current(st, key) if _spec(key).get("kind") == "address" else value, st)


_NOTED_TTS = vi.HKD_NOTED["tts"]


def _item_label(st: dict | None, key: str) -> str:
    """Nhãn hiển thị của mục (bản DVCQG có nhãn riêng cho mục người nộp / trụ sở)."""
    return (vi.HKD_DV_LABELS.get(key) if _dvcqg(st) else None) or vi.HKD_LABELS.get(key, key)


def _prompt_label(st: dict, key: str) -> str:
    """Nghĩa của mục cho LLM hiểu câu trả lời."""
    if _dvcqg(st) and key in vi.HKD_DV_PROMPT_LABELS:
        return vi.HKD_DV_PROMPT_LABELS[key]
    return vi.HKD_PROMPT_LABELS.get(key) or vi.HKD_LABELS.get(key, key)


def _noted(key: str, value, st: dict | None = None) -> tuple[str, str]:
    shown, spoken = _show(key, value, _dvcqg(st))
    return _say(vi.HKD_NOTED, label=_item_label(st, key), value=shown, value_tts=spoken)


def _nganh_lines(st: dict) -> list[str]:
    out = []
    for r in st.get("nganh") or []:
        if not r.get("chac"):
            continue
        ma = r["ma"][0]
        main = vi.HKD_VALUE_TEXT["main"] if ma == st.get("chinh") or len(st["nganh"]) == 1 else ""
        detail = f" — {vi.HKD_LABELS['chi_tiet']}: {r['chiTiet']}" if r.get("chiTiet") else ""
        out.append(f"{ma} · {nganh_nghe.ten(ma)}{main}{detail}")
    return out


def _noted_nganh(st: dict) -> tuple[str, str]:
    sure = [r for r in st.get("nganh") or [] if r.get("chac")]
    if not sure:
        return "", ""
    return _say(vi.HKD_NOTED_LIST, label=vi.HKD_LABELS["nganh"], rows="\n".join(f"- {line}" for line in _nganh_lines(st)),
                value_tts="; ".join(r.get("chiTiet") or nganh_nghe.ten(r["ma"][0]) for r in sure))


def _block_rows(st: dict, page: str) -> list[str]:
    if page == _NGANH_PAGE:
        return [f"- {line}" for line in _nganh_lines(st)]
    if page == MEMBERS_PAGE:
        return [f"- **{vi.HKD_LABELS['thanh_vien']} {i}:** " + ", ".join(
            p for p in (m.get("tv_ho_ten"), m.get("tv_gioi_tinh"), m.get("tv_ngay_sinh"), m.get("tv_so_dinh_danh"),
                        _addr_text(m.get("tv_noi_o"), "tv_noi_o")) if p)
                for i, m in enumerate(st.get("members") or [], 1)]
    rows = []
    values, skipped = st["values"], set(st.get("skipped") or [])
    if page == _SUBMITTER_PAGE and st.get("submitter_owner") is not None:
        rows.append(f"- **{vi.HKD_LABELS['vai_tro']}:** " + (
            mapper._PERS_SUB_SELF_LABEL if st["submitter_owner"] or st.get("force_self")
            else mapper._PERS_SUB_AUTHORIZED_LABEL))
        if st["submitter_owner"] and not values.get("nguoi_nop_noi_o") and _owner_address(st):
            rows.append(f"- **{vi.HKD_LABELS['nguoi_nop_noi_o']}:** {_addr_text(_owner_address(st))} "
                        f"_({vi.HKD_VALUE_TEXT['owner_address']})_")
    for key in dict(_table(st))[page]:
        if key == "dia_chi_thue_khac" or key.endswith("_giu"):
            continue
        if key in skipped:
            rows.append(f"- **{_item_label(st, key)}:** _{vi.HKD_VALUE_TEXT['skipped']}_")
        elif values.get(key) not in (None, "__docs__") and (_has(values.get(key)) or values.get(key) is False):
            shown, _ = _show(key, values[key], _dvcqg(st))
            if key == "dia_chi_thue" and values[key] is False:
                shown = _addr_text(values.get("dia_chi_thue_khac"))
            rows.append(f"- **{_item_label(st, key)}:** {shown}")
    if st["mode"] == "bo_sung":
        rows.append(f"- _{vi.HKD_VALUE_TEXT['from_docs']}_")
    return rows


# ── Dựng field cho trang ──

def _schema_facts(st: dict) -> dict:
    facts = {k: v for k, v in (st.get("base") or {}).items() if v not in (None, "", [], {})}
    f = {k: v for k, v in st["values"].items() if v != "__docs__"}

    def put(name, value, *, only_if_empty=False):
        if value in (None, "", {}) or (only_if_empty and _has(facts.get(name))):
            return
        facts[name] = value

    put("HoKinhDoanh_Ten", f.get("ten_ho"))
    put("HoKinhDoanh_TenNuocNgoai", f.get("ten_nuoc_ngoai"))
    put("HoKinhDoanh_TenVietTat", f.get("ten_viet_tat"))
    put("TruSo_DiaChi", f.get("dia_chi_kd"))
    put("TruSo_DienThoai", f.get("dien_thoai"))
    put("TruSo_Email", f.get("email"))
    put("TruSo_Fax", f.get("fax"))
    put("TruSo_Website", f.get("website"))
    if f.get("von"):
        put("Von_SoTien", str(f["von"]))
    put("Thue_NgayBatDau", f.get("ngay_bat_dau"))
    if f.get("so_lao_dong") is not None:
        put("Thue_SoLaoDong", str(f["so_lao_dong"]))
    if f.get("dia_chi_thue") is True:
        facts.pop("Thue_DiaChiNhanThongBao", None)  # trống = giống trụ sở (mapper)
    elif f.get("dia_chi_thue") is False:
        put("Thue_DiaChiNhanThongBao", f.get("dia_chi_thue_khac"))
    put("ChuHo_HoTen", f.get("chu_ho_ho_ten"))
    put("ChuHo_GioiTinh", f.get("chu_ho_gioi_tinh"))
    put("ChuHo_NgaySinh", f.get("chu_ho_ngay_sinh"))
    put("ChuHo_SoDinhDanh", f.get("chu_ho_so_dinh_danh"))
    put("ChuHo_DiaChi", facts.get("TruSo_DiaChi") if f.get("noi_o") == "giong" else f.get("noi_o"))
    rows = [r for r in st.get("nganh") or [] if r.get("chac")]
    if rows and not st.get("from_docs_codes"):
        chinh = st.get("chinh") or (rows[0]["ma"][0] if len(rows) == 1 else "")
        # Tên gửi cho mapper = chữ ghi vào ô chi tiết của dòng ngành (extension ghi khi khác tên chuẩn của mã).
        facts["NganhNghe_DanhSach"] = [{"ma": r["ma"][0], "ten": r.get("chiTiet") or nganh_nghe.ten(r["ma"][0]),
                                        "chinh": r["ma"][0] == chinh} for r in rows]
        facts["NganhNghe_MaChinh"] = chinh
        facts.pop("NganhNghe_TenChinh", None)
    return facts


def _member_fields(member: dict, owner_address) -> list[dict]:
    prefix = "ctl00$C$MEM_PCtl$PERSCtl$"
    out = [
        {"name": f"{prefix}FULL_NAMEFld", "comp": "dom-input", "value": mapper._proper_name(member.get("tv_ho_ten"))},
        {"name": f"{prefix}GENDER_IDFld", "comp": "dom-radio", "value": mapper._gender_code(member.get("tv_gioi_tinh"))},
        {"name": f"{prefix}DATE_OF_BIRTHFld", "comp": "dom-date", "value": member.get("tv_ngay_sinh") or ""},
        {"name": f"{prefix}PERS_DOC_NOFld", "comp": "dom-input", "value": member.get("tv_so_dinh_danh") or ""},
    ]
    address = mapper._addr(owner_address if member.get("tv_noi_o") == "giong" else member.get("tv_noi_o"))
    if address:
        out += [
            {"name": f"{prefix}ADDRCCtl$COUNTRY_IDFld", "comp": "dom-select", "value": address.get("quocGia") or "Việt Nam"},
            {"name": f"{prefix}ADDRCCtl$CITY_IDFld", "comp": "dom-select", "value": address.get("tinh")},
            {"name": f"{prefix}ADDRCCtl$WARD_IDFld", "comp": "dom-select", "value": address.get("xa")},
            {"name": f"{prefix}ADDRCCtl$STREET_NUMBERFld", "comp": "dom-input", "value": address.get("diaChi")},
        ]
    return [f for f in out if f["value"]]


def page_fields(st: dict, page: str) -> list[dict]:
    """Field của một khối từ mọi giá trị đã có (mapper của pipeline + phần riêng của luồng hỏi đáp)."""
    if page == MEMBERS_PAGE:
        owner_address = _schema_facts(st).get("ChuHo_DiaChi")
        return [{"name": "__members", "comp": "raw",
                 "value": [_member_fields(m, owner_address) for m in st.get("members") or []]}]
    if page == AUTH_PAGE:
        return []
    facts = _schema_facts(st)
    fields = mapper.enrich([{"name": k, "value": v} for k, v in facts.items()], page=page,
                           skip_start_date=bool(st.get("skip_start_date")), line_mode=str(st.get("line_detail") or ""))
    values = st["values"]
    if page == "dia-chi" and isinstance(values.get("khong_kd_tru_so"), bool):
        # Ô cổng mang nghĩa NGƯỢC câu hỏi ("Không kinh doanh tại trụ sở"); gửi cả khi "có" để bỏ tích nếu vừa sửa lại.
        fields.append({"name": _P + "NO_BUSINESS_HEADOFFICEld", "comp": "dom-checkbox",
                       "value": values["khong_kd_tru_so"] is False})
    if page == _SUBMITTER_PAGE and st.get("submitter_owner") is not None:
        owner = st["submitter_owner"]
        role = mapper._PERS_SUB_SELF_LABEL if owner or st.get("force_self") else mapper._PERS_SUB_AUTHORIZED_LABEL
        prefix = _P + "PERSCtl$ADDRCCtl$"
        asked = values.get("nguoi_nop_noi_o")  # nơi ở người nộp vừa hỏi (người nộp thay / chủ hộ mà giấy thiếu nơi ở)
        fields = [{**f, "value": role} if f["name"] == _P + "PERS_SUBGroup" else f for f in fields
                  if not f["name"].startswith(prefix) or (owner and not asked)]  # người nộp thay: không lấy nơi ở chủ hộ
        plan = next((f["value"] for f in fields if f["name"] == "__applicantAddress"), None) or {}
        plan = {**plan, "role": "self" if owner else "authorized"}
        if asked:
            address = mapper._addr(asked)
            fields += _submitter_address_fields(asked)
            if address:
                # Máy điền lấy nơi ở người nộp từ đây: "other" (người nộp thay, không dò CCCD) / "self" (chủ hộ tự nộp).
                plan["other" if not owner else "self"] = address
        fields = [f for f in fields if f["name"] != "__applicantAddress"] + [
            {"name": "__applicantAddress", "comp": "raw", "value": plan}]
    if page == _OWNER_PAGE:
        if values.get("chu_ho_la_ban") is True:
            # Chủ hộ là người đang đăng nhập: nhân thân lấy bằng nút "Sao chép thông tin đăng ký tài khoản" (khớp CSDL
            # dân cư) thay vì hỏi bằng lời; nơi ở / điện thoại / email đã hỏi vẫn điền đè sau đó.
            fields.insert(0, {"name": "__copyAccount", "comp": "raw", "value": True})
        if values.get("chu_the") == "ho_gia_dinh":
            for f in fields:
                if f["name"] == _P + "OWNER_TYPE_RbBox":
                    f["value"] = "M"
    return fields


def _dv_facts(st: dict) -> dict:
    """Dữ kiện cho mapper của pipeline bản DVCQG (dang_ky_thanh_lap_ho_kinh_doanh) từ câu trả lời — cùng tên với dữ kiện
    LLM đọc giấy trả, thêm lựa chọn người nộp (mapper chọn radio theo đó, không đoán theo giấy ủy quyền)."""
    from app.pipelines.dang_ky_thanh_lap_ho_kinh_doanh.process import mapper as dv

    facts = _schema_facts(st)
    facts.pop("ChuHo_DiaChi", None)  # bản HkdOnline gộp nơi ở; biểu mẫu này tách thường trú / nơi ở hiện tại
    v = {k: val for k, val in st["values"].items() if val != "__docs__"}

    def put(name, value):
        if value not in (None, "", {}):
            facts[name] = value

    owner = v.get("chu_ho_la_ban")
    if isinstance(owner, bool):
        facts[dv.NGUOI_NOP_FACT] = dv.CHU_HO if owner else dv.UY_QUYEN
    if owner is True:
        put("ChuHo_DienThoai", v.get("nn_dien_thoai"))
        put("ChuHo_Email", v.get("nn_email"))
        put("ChuHo_NoiOHienTai", v.get("nn_noi_o"))
    elif owner is False:
        facts["UyQuyen_CoGiayUyQuyen"] = True
        put("UyQuyen_NguoiDuocUyQuyen_DienThoai", v.get("nn_dien_thoai"))
        put("UyQuyen_NguoiDuocUyQuyen_Email", v.get("nn_email"))
        put("UyQuyen_NguoiDuocUyQuyen_NoiOHienTai", v.get("nn_noi_o"))
        put("ChuHo_DienThoai", v.get("chu_ho_dien_thoai"))
        put("ChuHo_DanToc", v.get("chu_ho_dan_toc"))
        home = v.get("chu_ho_thuong_tru")
        put("ChuHo_NoiThuongTru", home)
        put("ChuHo_NoiOHienTai", home if v.get("chu_ho_noi_o_dv") == "giong" else v.get("chu_ho_noi_o_dv"))
    put("ChuTheThanhLap", {"ca_nhan": dv.CA_NHAN, "ho_gia_dinh": dv.HO_GIA_DINH}.get(v.get("chu_the")))
    if v.get("chu_the") == "ho_gia_dinh":
        # Thành viên ngoài chủ hộ đã khai xong (mapper thêm dòng chủ hộ, extension lấy theo phần chủ hộ trên biểu mẫu).
        put(dv.MEMBERS_FACT, [{"hoTen": m.get("tv_ho_ten") or "", "gioiTinh": m.get("tv_gioi_tinh") or "",
                               "ngaySinh": m.get("tv_ngay_sinh") or "", "soDinhDanh": m.get("tv_so_dinh_danh") or ""}
                              for m in st.get("members") or [] if m.get("tv_ho_ten") or m.get("tv_so_dinh_danh")] or None)
    if v.get("khong_kd_tru_so") is False:  # mục hỏi theo nghĩa NGƯỢC ô "Không kinh doanh tại trụ sở"
        facts["TruSo_KhongKinhDoanhTaiTruSo"] = True
    return facts


def _dv_fields(st: dict) -> tuple[list[dict], list[str]]:
    """(ô SurveyJS cả tờ khai, cảnh báo) — mapper của pipeline bản DVCQG, cờ theo địa bàn như lượt Auto Fill."""
    from app.pipelines.dang_ky_thanh_lap_ho_kinh_doanh.process import mapper as dv

    options: dict = {"formContext": dict(st.get("form_context") or {})}
    if st.get("skip_start_date"):
        options[dv.SKIP_START_DATE_OPTION] = True
    if st.get("line_detail"):
        options[dv.LINE_DETAIL_OPTION] = st["line_detail"]
    fields, warnings = dv.enrich([{"name": k, "value": v} for k, v in _dv_facts(st).items()], options)
    if st["values"].get("khong_kd_tru_so") is True:
        # Kinh doanh tại trụ sở: gửi cả ô bỏ tích — công dân vừa sửa lại câu trả lời thì ô đã tích phải bỏ.
        fields.append({"name": "khongHoatDongTaiTruSo", "comp": "sjs-boolean", "value": False})
    return fields, warnings


def _dv_fill_action(st: dict, keys: list[str]) -> list[dict]:
    """Điền NGAY ô của các mục vừa có câu trả lời — trang một trang nên mục của phần nào cũng điền được luôn."""
    if "chu_ho_la_ban" in keys:
        # Đổi người nộp: cổng hiện khối người nộp khác → điền lại liên hệ / nơi ở người nộp đã có vào khối mới.
        keys = [*keys, "nn_dien_thoai", "nn_email", "nn_noi_o"]
    if "chu_the" in keys or "chu_ho_la_ban" in keys:
        # Bảng thành viên hiện theo chủ thể, dòng chủ hộ lấy theo phần chủ hộ của người nộp → điền lại bảng đã có.
        keys = [*keys, "tv_them"]
    # Bảng thành viên điền lại cả bảng khi xong MỘT thành viên ("còn ai nữa không"), không điền theo từng câu.
    keys = [k for k in keys if not k.startswith("tv_") or k == "tv_them"]
    names = {n for k in keys for n in _dom(st, k)}
    fields = [f for f in _dv_fields(st)[0] if f["name"] in names] if names else []
    return [{"type": "hkd_fill", "page": _page(st), "fields": fields}] if fields else []


def _dv_check_nganh(conv: dict, lead: tuple[str, str] = ("", ""), actions: list | None = None):
    """Chốt danh sách ngành: điền bảng ngành nghề lên trang, extension báo lại (hkd_filled) mã cổng không có."""
    st = conv["hkd"]
    fill = _dv_fill_action(st, ["nganh"])
    if not fill:
        return _go_block(conv, st["block"] + 1, lead, actions=actions)
    fill[0]["report"] = True
    st.update(phase="nganh_check", field="", saving_at=time.time())
    st.pop("stuck_said", None)
    return _reply(_join(lead, _say(vi.HKD_DV_NGANH_FILLING)), actions=[*(actions or []), *fill])


def _dv_on_filled(conv: dict, payload: dict):
    """Extension đã điền bảng ngành: mã cổng không có → bỏ khỏi danh sách, không đề xuất lại, hỏi ngành thay thế; đủ
    thì sang phần kế."""
    st = conv["hkd"]
    st["phase"] = "ask"
    sure = {r["ma"][0]: r for r in st.get("nganh") or [] if r.get("chac") and r.get("ma")}
    missing = list(dict.fromkeys(str(m) for m in payload.get("missingCodes") or [] if str(m) in sure))
    if not missing:
        done = _say(vi.HKD_DV_NGANH_FILL_FAILED if payload.get("ok") is False and payload.get("error")
                    else vi.HKD_DV_NGANH_FILLED)
        return _go_block(conv, st["block"] + 1, done)
    excluded = st.setdefault("nganh_khong_co", [])
    labels = []
    for code in missing:
        if code not in excluded:
            excluded.append(code)
        st["nganh"].remove(sure[code])
        if st.get("chinh") == code:
            st["chinh"] = ""
        labels.append(f"{code} · {nganh_nghe.ten(code)}")
    st["nganh_done"] = False
    st["nganh_thay"] = labels  # câu hỏi kế: thay ngành thiếu bằng ngành nào (còn ngành khác thì hỏi kiểu "còn ngành nào")
    lead = _say(vi.HKD_DV_NGANH_MISSING, rows="\n".join(f"- {label}" for label in labels),
                names="; ".join(nganh_nghe.ten(code) for code in missing))
    return _ask_next(conv, lead)


def _fill_now(st: dict, keys: list[str]) -> list[dict]:
    """Lệnh điền NGAY các mục vừa có câu trả lời (chỉ mục thuộc khối đang mở; mục khối khác điền khi tới khối đó)."""
    if _dvcqg(st):
        return _dv_fill_action(st, keys)
    page = _page(st)
    own = dict(_BLOCKS).get(page) or []
    keys = [k for k in keys if k in own]
    fields = [f for f in page_fields(st, page) if any(_slot_of(f["name"], k) for k in keys)] if keys else []
    return [{"type": "hkd_fill", "page": page, "fields": fields}] if fields else []


def _prefill_fields(st: dict, page: str) -> list[dict]:
    """Điền sẵn lúc vào khối: mọi field đã có giá trị, trừ ô của mục còn phải hỏi (hỏi tới đâu điền tới đó)."""
    pending = [k for k in dict(_BLOCKS).get(page) or [] if _needed(st, k)]
    return [f for f in page_fields(st, page)
            if not f["name"].startswith("__") and not any(_slot_of(f["name"], k) for k in pending)]


# ── Chuyển khối ──

def _asking(st: dict, names: list | None = None) -> dict:
    """Lệnh trỏ ô kèm mọi câu hỏi: sidebar thấy hkd_focus mới thôi coi là "bot đang mở / lưu khối" và mở lại mic rảnh
    tay (câu hỏi không có nút như "kinh doanh gì" từng làm mic tắt mãi)."""
    return {"type": "hkd_focus", "page": _page(st), "names": names or []}


def _open_action(page: str) -> dict:
    return {"type": "hkd_open_block", "page": page, "label": _label(page)}


def _go_block(conv: dict, index: int, lead: tuple[str, str] = ("", ""), revisit: bool = False,
              actions: list | None = None):
    st = conv["hkd"]
    blocks = _blocks(st)
    if _dvcqg(st):
        # Trang một trang: không mở / lưu khối — sang phần kế là hỏi luôn mục đầu tiên còn thiếu của phần đó.
        if index >= len(blocks):
            return _dv_finish(conv, lead, actions)
        st.update(block=index, phase="ask", field="", asked=False)
        return _ask_next(conv, _join(lead, _block_intro(st, blocks[index])), actions)
    # revisit: lưu lại khối đã lưu có mục vừa sửa — không lọc theo lỗi / mục thiếu.
    if st.get("fix") and not revisit:
        # Sửa lỗi cổng báo khi Chuẩn bị: chỉ mở khối có lỗi.
        while index < len(blocks) and blocks[index] not in st["fix"]:
            index += 1
    if st.get("only_missing") and not revisit:
        # Vòng bổ sung sau khi đã điền luôn theo giấy tờ: chỉ mở khối còn thiếu.
        while index < len(blocks) and not _missing_items(st, blocks[index]):
            index += 1
    if index >= len(blocks):
        return _finish(conv, lead)
    st.update(block=index, phase="open", field="", asked=False, open_tries=1, opened_at=time.time(),
              open_failed_said=False, list_filled=False)
    page = blocks[index]
    if page == _SUBMITTER_PAGE and not st.get("copied"):
        st["submitter_owner"] = None  # vào khối mới sao chép tài khoản rồi so với chủ hộ
    if not _next_field(st) and (page != _SUBMITTER_PAGE or st.get("copied")) and not (
            page == "ten-ho-kinh-doanh" and _name_to_check(st)):
        # Khối không phải hỏi gì: lưu thẳng — máy điền tự mở khối, không tốn một lượt mở + chờ báo đã tới khối.
        if page == _REG_TYPE_PAGE:
            lead = _join(lead, _say(vi.HKD_REG_TYPE_DEFAULT))
        elif page == AUTH_PAGE:
            lead = _join(lead, _say(vi.HKD_AUTH_SAVE))
        r = _save(conv, lead)
        if page == _REG_TYPE_PAGE:
            # Lượt mở đầu đọc dài (giới thiệu + khối 1) mà máy lưu khối chạy ngay → câu "đã lưu" tới sau cắt ngang lời
            # đọc. Extension mới đọc xong câu này rồi mới thao tác trên trang; extension cũ bỏ qua cờ.
            for a in r.actions:
                if a.get("type") == "start_business_registration":
                    a["waitTts"] = True
        return r
    return _reply(lead, actions=[_open_action(blocks[index])])


def _arrive(conv: dict):
    """Extension báo đã đứng đúng khối: điền sẵn ô đã biết, rồi hỏi ô đầu tiên còn thiếu (hoặc tự lưu)."""
    st = conv["hkd"]
    page = _page(st)
    if page == _SUBMITTER_PAGE and not st.get("copied"):
        # Người nộp mặc định = tài khoản đăng nhập: bấm "Sao chép thông tin đăng ký tài khoản", extension so nhân thân
        # vừa sao chép với chủ hộ rồi báo hkd_copied → chọn vai trò người nộp.
        st["phase"] = "copy"
        copy = {"name": "__copySubmitter", "comp": "raw", "value": {"owner": _owner_identity(st)}}
        text = _join(_say(vi.HKD_BLOCK_OPEN_PLAIN, label=_label(page)), _say(vi.HKD_SUBMITTER_COPY))
        return _reply(text, actions=[{"type": "hkd_fill", "page": page, "fields": [copy]}])
    st["phase"] = "ask"
    prefill = _prefill_fields(st, page)
    actions = [{"type": "hkd_fill", "page": page, "fields": prefill}] if prefill else []
    return _ask_next(conv, _block_intro(st, page), actions)


def _block_intro(st: dict, page: str) -> tuple[str, str]:
    """"Đã vào khối X. Ở khối này công dân cung cấp cho em …" — nói gọn những gì sắp hỏi trong khối."""
    if page in _LIST_PAGES:
        keys = [page]
    else:
        keys = [k for k in dict(_table(st))[page] if _needed(st, k)]
    dv = _dvcqg(st)
    items = list(dict.fromkeys((vi.HKD_DV_INTRO_ITEMS.get(k) if dv else None) or vi.HKD_INTRO_ITEMS[k] for k in keys))
    if not items:
        if dv:
            return "", ""  # phần không còn gì phải hỏi (vd mục đã nói trước) → đi tiếp, không báo
        return _say(vi.HKD_BLOCK_OPEN_PLAIN, label=_label(page))
    intro_blocks = vi.HKD_DV_INTRO_BLOCKS if dv else vi.HKD_INTRO_BLOCKS
    text = items[0] if len(items) == 1 else intro_blocks.get(page) or items[0]
    return _say(vi.HKD_DV_SECTION if dv else vi.HKD_BLOCK_OPEN, label=_label(page), items=text)


def _submitter_address_fields(address) -> list[dict]:
    """Field nơi ở của khối người nộp (cổng không sao chép nơi ở khi bấm "Sao chép thông tin đăng ký tài khoản")."""
    address = mapper._addr(address)
    prefix = _P + "PERSCtl$ADDRCCtl$"
    return [{"name": prefix + suffix, "comp": comp, "value": address[part]}
            for suffix, comp, part in (("COUNTRY_IDFld", "dom-select", "quocGia"), ("CITY_IDFld", "dom-select", "tinh"),
                                       ("WARD_IDFld", "dom-select", "xa"), ("STREET_NUMBERFld", "dom-input", "diaChi"))
            if address.get(part)]


def _owner_address(st: dict) -> dict | None:
    """Nơi ở chủ hộ đủ tỉnh, xã, số nhà (từ giấy hoặc câu trả lời); thiếu phần nào → None."""
    address = _schema_facts(st).get("ChuHo_DiaChi")
    return address if isinstance(address, dict) and not _addr_part(address) else None


def _owner_identity(st: dict) -> dict | None:
    """Chủ hộ để so với tài khoản vừa sao chép. None = chủ hộ chính là người đăng nhập (đã nói) hoặc chưa biết."""
    if st["values"].get("chu_ho_la_ban") is True:
        return None
    facts = _schema_facts(st)
    name = str(facts.get("ChuHo_HoTen") or "").strip()
    number = re.sub(r"\D", "", str(facts.get("ChuHo_SoDinhDanh") or ""))
    return {"hoTen": name, "soDinhDanh": number} if name or number else None


def _copy_owner(conv: dict, lead: tuple[str, str], actions: list):
    """Chủ hộ là người đăng nhập: bấm "Sao chép thông tin đăng ký tài khoản" ở khối chủ hộ. Nút này reload cả trang →
    chưa hỏi gì thêm, chờ extension báo hkd_copied (trang mới đã có nhân thân) rồi mới hỏi nơi ở."""
    st = conv["hkd"]
    st["phase"] = "copy"
    return _reply(_join(lead, _say(vi.HKD_OWNER_COPY)), actions=actions)


def _on_owner_copied(conv: dict, payload: dict):
    st = conv["hkd"]
    st.update(phase="ask", owner_copied=True)
    info = payload.get("owner") if isinstance(payload.get("owner"), dict) else {}
    # Nhân thân cổng chép từ tài khoản (extension đọc lại các ô) — chỉ để in tờ khai bản giấy, BE không tự hỏi lại.
    st["owner_account"] = {k: re.sub(r"\s+", " ", str(info.get(k) or "")).strip()[:100]
                           for k in ("hoTen", "ngaySinh", "gioiTinh", "soDinhDanh")}
    lead = _say(vi.HKD_OWNER_COPIED if payload.get("copied") is not False else vi.HKD_OWNER_COPY_FAILED)
    return _ask_next(conv, lead)


def _on_copied(conv: dict, payload: dict):
    """Đã sao chép tài khoản vào khối người nộp: trùng chủ hộ → Người có thẩm quyền ký + nơi ở chủ hộ; khác → Người
    được ủy quyền, hỏi nơi ở người nộp (cổng không sao chép địa chỉ), lưu thêm khối Thông tin Ủy quyền."""
    st = conv["hkd"]
    same = payload.get("same")
    if st["values"].get("chu_ho_la_ban") is True:
        owner = True
    elif isinstance(same, bool):
        owner = same
    elif isinstance(st["values"].get("chu_ho_la_ban"), bool):
        owner = st["values"]["chu_ho_la_ban"]
    else:
        owner = True  # không có gì để so → giữ vai trò mặc định của cổng như máy điền
    st.update(copied=True, submitter_owner=owner, phase="ask", asked=False)
    if owner:
        lead = _say(vi.HKD_SUBMITTER_OWNER if _owner_address(st) else vi.HKD_SUBMITTER_OWNER_ASK)
    elif st.get("force_self"):
        lead = _say(vi.HKD_SUBMITTER_OTHER_FORCED)
    else:
        lead = _say(vi.HKD_SUBMITTER_OTHER)
    if payload.get("copied") is False:
        lead = _join(_say(vi.HKD_SUBMITTER_COPY_FAILED), lead)
    actions = []
    if not owner and not st.get("force_self"):
        role = {"name": _P + "PERS_SUBGroup", "comp": "dom-radio", "value": mapper._PERS_SUB_AUTHORIZED_LABEL}
        actions.append({"type": "hkd_fill", "page": _SUBMITTER_PAGE, "fields": [role]})
    if owner and _owner_address(st):
        # Điền NGAY nơi ở chủ hộ vào khối người nộp rồi chờ công dân xác nhận Lưu: để máy điền làm lúc Lưu thì các
        # postback (sao chép, chọn tỉnh → xã) hay trả khối về tỉnh của tài khoản, xã / số nhà trống mà vẫn lưu.
        actions.append({"type": "hkd_fill", "page": _SUBMITTER_PAGE,
                        "fields": _submitter_address_fields(_owner_address(st))})
        st["asked"] = True
    return _ask_next(conv, lead, actions)


def _ask_next(conv: dict, lead: tuple[str, str] = ("", ""), actions: list | None = None):
    st = conv["hkd"]
    page = _page(st)
    actions = list(actions or [])
    check = _name_to_check(st) if page == "ten-ho-kinh-doanh" else ""
    if check:
        # Vừa có tên (lời nói hoặc giấy) → kiểm trùng trên cổng trước khi hỏi tiếp; extension báo hkd_name_checked.
        st.update(phase="check_name", field="", asked=True)
        actions.append({"type": "hkd_check_name", "page": page, "slot": check, "kind": _NAME_CHECK[check][0],
                        "name": _name_value(st, check)})
        return _reply(_join(lead, _say(vi.HKD_NAME_CHECKING, name=_name_value(st, check))), actions=actions)
    key = _next_field(st)
    if key:
        st.update(phase="ask", field=key, asked=True)
        names = _dom(st, key)
        if _spec(key).get("kind") == "address" and len(names) == len(_ADDR_PARTS):
            names = [names[_ADDR_PARTS.index(_addr_part(_current(st, key)))]]  # trỏ đúng ô tỉnh / xã / số nhà
        actions.append(_asking(st, names))
        return _reply(_join(lead, _question(st, key)), _chips(st, key), actions)
    if _dvcqg(st):
        # Hết mục của phần này: danh sách ngành đã chốt thì điền bảng ngành nghề lên trang, rồi sang phần kế. Extension
        # báo lại được mã cổng không có → chờ báo rồi mới sang phần kế (_dv_on_filled).
        if page == _NGANH_PAGE and st.get("nganh_check_on"):
            return _dv_check_nganh(conv, lead, actions)
        if page == _NGANH_PAGE:
            actions += _dv_fill_action(st, ["nganh"])
        return _go_block(conv, st["block"] + 1, lead, actions=actions)
    if not st.get("asked"):
        return _save(conv, lead, actions)  # khối không phải hỏi gì → tự lưu
    if page in _LIST_PAGES and not st.get("list_filled"):
        # Bước 1: xác nhận danh sách trước khi thêm dòng vào bảng trên cổng.
        st.update(phase="confirm_list", field=_CONFIRM_LIST)
        if page == _NGANH_PAGE:
            lead = (lead[0].replace(_noted_nganh(st)[0], ""), lead[1])  # danh sách đọc ngay dưới — không in hai lần
        text = _say(vi.HKD_LIST_CONFIRM, label=_label(page), rows="\n".join(_block_rows(st, page)))
        return _reply(_join(lead, text), [{"label": vi.HKD_LIST_FILL_LABEL, "send": "__action:hkd_fill_block",
                                           "solid": True}], actions)
    st.update(phase="confirm", field=_CONFIRM)
    if page in _LIST_PAGES:
        # Bước 2: đã điền lên trang (máy điền đã thêm dòng) → công dân xem trên trang, đúng thì lưu.
        return _reply(_join(lead, _say(vi.HKD_LIST_FILLED, label=_label(page))),
                      [{"label": vi.HKD_BLOCK_SAVE_LABEL, "send": "__action:hkd_save", "solid": True}], actions)
    actions.append({"type": "hkd_focus", "page": page, "names": []})
    text = _say(vi.HKD_BLOCK_CONFIRM, label=_label(page), rows="\n".join(_block_rows(st, page)))
    return _reply(_join(lead, text), [{"label": vi.HKD_BLOCK_SAVE_LABEL, "send": "__action:hkd_save", "solid": True}],
                  actions)


def _tax_same_as_office(fields: list[dict]) -> bool:
    """Khối thuế chọn "Giống địa chỉ trụ sở chính": cổng không chép địa chỉ trụ sở ở lần lưu đầu (Chuẩn bị báo thiếu
    xã / số nhà). Gửi trang thuế HAI lần trong pageOrder → máy điền coi lần sau là lượt chốt: đảo radio Khác → Giống rồi
    Lưu (handleTaxAddressRetoggle) — sẵn có từ bản extension đang phát hành."""
    return any(str(f.get("name") or "").endswith("REP_RECV_ADDR_TYPEFld") and str(f.get("value")) == "1"
               for f in fields or [])


def _save(conv: dict, lead: tuple[str, str] = ("", ""), actions: list | None = None):
    """Lưu khối = máy điền HkdOnline chạy đúng một trang (điền lại toàn khối rồi bấm Lưu), báo business_report."""
    from app.channels.handfree.chat import flow
    st = conv["hkd"]
    page = _page(st)
    filling = st.get("phase") == "confirm_list"  # khối danh sách: lượt này là ĐIỀN lên trang, chưa sang khối kế
    st.update(phase="saving", field="", saving_at=time.time(), fill_only=filling)
    last = st["block"] == len(_blocks(st)) - 1
    fields = page_fields(st, page)
    action = {
        "type": "start_business_registration",
        "pages": {page: fields},
        # Tệp đính kèm (có giấy tờ) chạy cùng lần lưu khối cuối — máy điền đính sau khi xong trang cuối.
        "attachments": flow._business_attachments(conv) if last and not st.get("filled_all") else [],
        "session_id": (conv.get("upload_session_id") or "") if last and not st.get("filled_all") else "",
        "businessDefaults": flow._business_defaults(conv),
        "workflow": "create",
        "businessFlow": {"pageOrder": [page, page] if _tax_same_as_office(fields) else [page]},
        "hkd": True,  # lưu từng khối của vòng hỏi đáp — sidebar không dựng thẻ "Bóc tách thông tin" (không đọc giấy tờ)
    }
    owner = _owner_identity(st) if page == _SUBMITTER_PAGE else None
    if owner:
        # Máy điền tự đối chiếu tài khoản với chủ hộ ở trang người nộp — lưu từng khối nên trang chủ hộ không đi kèm.
        action["businessFlow"]["owner"] = owner
    text = _say(vi.HKD_LIST_FILLING if filling else vi.HKD_BLOCK_SAVING, label=_label(page))
    return _reply(_join(lead, text), actions=[*(actions or []), action])


def _missing_items(st: dict, page: str) -> list[str]:
    """Mục còn thiếu của một khối (khóa trong vi.HKD_INTRO_ITEMS)."""
    if page in _NO_REVIEW_PAGES:
        return []
    if page == _NGANH_PAGE:
        return [page] if _nganh_step(st) else []
    if page == MEMBERS_PAGE:
        return [page] if _member_step(st) else []
    if page == _SUBMITTER_PAGE and not st.get("copied"):
        return [page]
    if page == AUTH_PAGE:
        return [page]  # chỉ có trong danh sách khối khi người nộp là người được ủy quyền
    items = [k for k in dict(_BLOCKS)[page] if _needed(st, k)]
    if page == "ten-ho-kinh-doanh" and _name_to_check(st):
        items.append("kiem_tra_ten")  # tên lấy từ giấy chưa kiểm trùng trên cổng
    return items


def _clean_name(value) -> str:
    text = " ".join(unicodedata.normalize("NFC", str(value or "")).split())
    text = _NAME_PREFIX_RE.sub("", text).strip(" .,;:-–\"'“”")
    return text.upper()


def _name_value(st: dict, key: str) -> str:
    value = st["values"].get(key)
    if value == "__docs__":
        value = (st.get("base") or {}).get(_NAME_CHECK[key][1])
    # Dấu hiệu nội bộ (vd "__skip__" — công dân bỏ qua mục) không phải tên.
    return _clean_name(value) if isinstance(value, str) and not value.startswith("__") else ""


def _name_key(value) -> str:
    return " ".join(re.findall(r"[0-9a-z]+", fold(_clean_name(value))))


def _name_to_check(st: dict) -> str:
    """Mục tên đã có giá trị mà chưa kiểm trùng với đúng tên đó (chỉ khi extension khai biết gọi API kiểm)."""
    if not st.get("name_check_on"):
        return ""
    return next((k for k in _NAME_CHECK if _name_value(st, k)
                 and ((st.get("name_check") or {}).get(k) or {}).get("name") != _name_value(st, k)), "")


def _on_name_checked(conv: dict, payload: dict):
    """Kết quả "Kiểm tra trùng tên": không trùng → hỏi tiếp; có trùng / tương tự → đọc danh sách, hỏi giữ hay đổi."""
    st = conv["hkd"]
    key = str(payload.get("slot") or "")
    if key not in _NAME_CHECK:
        return _reply(("", ""))
    text = str(payload.get("text") or "")
    names = [str(n).strip() for n in payload.get("names") or [] if str(n).strip()][:50]
    m = re.search(r"\bCó\s+(\d+)\s+Hộ", text)
    # Danh sách có tên mà chữ đếm không đọc được (cổng đổi câu) vẫn là có trùng.
    count = max(int(m.group(1)) if m else 0, len(names))
    name = str(payload.get("name") or "")
    key_name = _name_key(name)
    exact = sum(1 for n in names if _name_key(n) == key_name)
    # Tên cổng chứa nguyên tên này (hoặc ngược lại) là trùng gần — đọc lên trước các tên chỉ tương tự.
    contains = [n for n in names if key_name and _name_key(n) and _name_key(n) != key_name
                and (f" {key_name} " in f" {_name_key(n)} " or f" {_name_key(n)} " in f" {key_name} ")]
    names = [n for n in names if _name_key(n) == key_name] + contains + [
        n for n in names if _name_key(n) != key_name and n not in contains]
    st.setdefault("name_check", {})[key] = {"name": name, "count": count if payload.get("ok") else 0,
                                           "names": names, "exact": exact}
    st["phase"] = "ask"
    if not payload.get("ok"):
        lead = _say(vi.HKD_NAME_CHECK_FAILED)
    elif not count:
        lead = _say(vi.HKD_NAME_FREE, name=name)
    else:
        # Nhiều hộ cùng một tên (đã đếm ở "trùng hẳn") → mỗi tên chỉ đọc một lần.
        unique = []
        for n in names:
            if all(" ".join(n.split()).casefold() != " ".join(u.split()).casefold() for u in unique):
                unique.append(n)
        shown = "; ".join(unique[:5]) + ("…" if len(unique) > 5 else "")
        exact_md = vi.HKD_NAME_EXACT.format(n=exact) if exact else ""
        lead = _say(vi.HKD_NAME_TAKEN, n=count, name=name, names=shown, exact=exact_md)
    if st.get("fill_all_check"):
        return _after_fill_name_checked(conv, key, lead)
    return _with_notes(_ask_next(conv), [lead])


def _with_notes(r, notes: list):
    """Kết quả kiểm trùng tên là bong bóng riêng (lead_message) đứng trước câu chính; lời đọc vẫn đọc trước."""
    notes = [(md.strip(), tts) for md, tts in notes if md.strip()]
    if notes:
        r.actions = [*({"type": "lead_message", "md": md} for md, _ in notes), *r.actions]
        r.tts_text = "".join(tts for _, tts in notes) + r.tts_text
    return r


def _after_fill_name_checked(conv: dict, key: str, lead: tuple[str, str]):
    """Kiểm trùng sau lượt điền luôn theo giấy: tên đã điền theo giấy nên chỉ cảnh báo, không hỏi giữ / đổi tên."""
    st = conv["hkd"]
    ((st.get("name_check") or {}).get(key) or {})["count"] = 0
    st.setdefault("fill_all_notes", []).append(list(lead))
    return _fill_all_name_check(conv)


def _fill_all(conv: dict):
    """Có giấy tờ: điền + lưu LUÔN mọi khối theo giấy (máy điền của luồng tờ khai), xong mới báo ô còn thiếu."""
    from app.channels.handfree.chat import flow
    st = conv["hkd"]
    pages = dict(conv.get("business_pages") or {}) or {p: page_fields(st, p) for p in _blocks(st)}
    if any(r.get("chac") for r in st.get("nganh") or []):
        pages[_NGANH_PAGE] = page_fields(st, _NGANH_PAGE)  # mã agent tra từ tên ngành ghi trên giấy
    st.update(block=0, phase="saving", field="", saving_at=time.time(), fill_all=True)
    action = {
        "type": "start_business_registration",
        "pages": pages,
        "attachments": flow._business_attachments(conv),  # lượt điều chỉnh giấy tờ: chỉ tệp chưa đính
        "session_id": conv.get("upload_session_id") or "",
        "businessDefaults": flow._business_defaults(conv),
        "workflow": "create",
        "businessFlow": conv.get("business_flow") or None,
    }
    return _reply(_say(vi.HKD_REVIEW_START), actions=[action])


def _after_fill_all(conv: dict, payload: dict):
    """Điền luôn xong: đọc danh sách ô còn thiếu theo khối, mời bổ sung (nói "bổ sung thông tin" hoặc bấm nút)."""
    from app.channels.handfree.chat import flow
    st = conv["hkd"]
    st["filled_all"] = True
    if not st.pop("refilling", False):  # điền lại không đính tệp → giữ số tệp đã đính của lượt đầu
        st["attached"] = max(0, int(payload.get("attached") or 0))
    if payload.get("ok") is True or payload.get("attachmentCompleted") is True:
        flow._business_attach_commit(conv)
    lead = ("", "")
    if payload.get("ok") is not True:
        errors = [str(e) for e in payload.get("errors") or [] if e]
        lead = _say(vi.HKD_FILL_ALL_PARTIAL, error=errors[0] if errors else "cổng chưa nhận hết")
    # Tên lấy từ giấy: kiểm trùng trên cổng ngay (chỉ cảnh báo), có kết quả mới đọc danh sách ô thiếu.
    st["fill_all_lead"] = list(lead)
    return _fill_all_name_check(conv)


def _fill_all_name_check(conv: dict):
    st = conv["hkd"]
    slot = _name_to_check(st)
    if slot:
        st.update(phase="check_name", field="", fill_all_check=True)
        name = _name_value(st, slot)
        return _reply(_say(vi.HKD_NAME_CHECKING, name=name), actions=[{
            "type": "hkd_check_name", "page": "ten-ho-kinh-doanh", "slot": slot, "kind": _NAME_CHECK[slot][0],
            "name": name}])
    st.pop("fill_all_check", None)
    notes = st.pop("fill_all_notes", None) or []
    return _with_notes(_missing_after_fill(conv, tuple(st.pop("fill_all_lead", None) or ("", ""))), notes)


def _missing_after_fill(conv: dict, lead: tuple[str, str]):
    st = conv["hkd"]
    rows, spoken = [], []
    for page in _blocks(st):
        items = list(dict.fromkeys(vi.HKD_INTRO_ITEMS[k] for k in _missing_items(st, page)))
        if items:
            rows.append(f"- **{_label(page)}:** " + ", ".join(items))
            spoken.append(f"khối {_label(page)} thiếu " + ", ".join(items))
    if not rows:
        return _finish(conv, lead)
    st.update(phase="offer", field="")
    text = _join(lead, _say(vi.HKD_MISSING_LIST, rows="\n".join(rows), items="; ".join(spoken)))
    return _reply(text, [{"label": vi.FR_CHIP, "send": "__action:hkd_fill_missing", "solid": True,
                          "desc": "bổ sung / điền các thông tin còn thiếu"},
                         # Đi tắt: cổng tự kiểm cả hồ sơ, thiếu ô bắt buộc thì báo lỗi → tự mở đúng khối để hỏi lại.
                         *([{**_prepare_chip(), "solid": False}] if st.get("prepare_on") else []),
                         *_redo_chips(conv)])


def _finish(conv: dict, lead: tuple[str, str]):
    st = conv["hkd"]
    st.pop("fix", None)
    st.pop("fix_keys", None)
    attached = int(st.get("attached") or 0)
    attached_md = vi.HKD_DONE_ATTACHED.format(n=attached) if attached else ""
    if st.get("prepare_on"):
        # Lưu đủ khối → công dân rà, sửa nốt rồi bấm "Chuẩn bị hồ sơ" (Khối dữ liệu → Chuẩn bị): cổng kiểm cả hồ sơ,
        # lỗi hiện thành danh sách.
        st.update(phase="ready_prepare", field="")
        return _reply(_join(lead, _say(vi.HKD_READY_PREPARE, attached=attached_md)), _phase_chips(conv))
    r = _done(conv, _join(lead, _say(vi.HKD_DONE, attached=attached_md)))
    r.chips = _phase_chips(conv)
    return r


# ── Bản Cổng DVC quốc gia: hỏi xong → giao luồng trang một trang ──

def _dv_notes(warnings: list[str]) -> str:
    """Cảnh báo mapper đáng nói với công dân sau vòng hỏi (bỏ câu kiểu "giấy tờ không ghi …" — mục đã hỏi bằng lời)."""
    from app.pipelines.dang_ky_thanh_lap_ho_kinh_doanh.process import mapper as dv

    keep = {dv.HO_GIA_DINH_WARNING, dv.HO_GIA_DINH_MEMBERS_WARNING, dv.CHU_HO_NOT_ACCOUNT_WARNING,
            dv.UY_QUYEN_IS_ACCOUNT_WARNING}
    notes = [w for w in warnings if w in keep or "chưa có mã ngành" in w]
    return "".join(vi.HKD_DV_NOTE.format(note=w) for w in dict.fromkeys(notes))


def _dv_dispatch(conv: dict) -> tuple:
    """Điền cả tờ khai theo các câu trả lời qua lệnh điền chung của trang một trang. Chưa có giấy tờ nên không lập kế
    hoạch đính kèm (tpm_auto_attach False): điền xong luồng một trang kết luận luôn — bổ sung ô, cách nhận kết quả, nộp."""
    from app.channels.handfree.chat import flow

    fields, warnings = _dv_fields(conv["hkd"])
    conv["fields"] = fields
    conv["fill_report"] = {}
    conv["tpm_auto_attach"] = False
    conv["state"] = "filling"
    conv["pipeline_status"] = "hkd_dv_filled"
    conv["dossier_has_activity"] = True  # không qua pipeline đọc giấy: đánh dấu hồ sơ đã có việc như bản HkdOnline
    return flow._fill_fields_reply(conv), warnings


def _dv_finish(conv: dict, lead: tuple[str, str], actions: list | None = None):
    st = conv["hkd"]
    st.update(phase="done", field="", dv_record=True)  # handle() ghi lượt điền (trace) sau khi trả lời
    conv["attach_plan"] = []
    r, warnings = _dv_dispatch(conv)
    md, tts = _join(lead, _say(vi.HKD_DV_DONE, notes=_dv_notes(warnings)))
    r.display_md = md + (r.display_md or "")
    r.tts_text = tts + (r.tts_text or "")
    r.actions = [*(actions or []), *r.actions]
    return r


def _dv_refill(conv: dict):
    """"Điền lại" sau vòng hỏi: không có phiên giấy tờ để chạy lại pipeline — điền lại theo các câu trả lời đã có."""
    r, _ = _dv_dispatch(conv)
    r.display_md, r.tts_text = _say(vi.HKD_DV_REFILLING)
    return r


def _dv_start_attach(conv: dict):
    """Nút "Đính kèm giấy tờ" sau vòng hỏi: về bước chọn cách gửi giấy tờ như luồng thường; chốt giấy tờ thì CHỈ lập kế
    hoạch đính kèm (attach_docs_complete) — không đọc giấy để điền lại đè câu trả lời."""
    from app.channels.handfree.chat import flow
    conv["hkd"]["phase"] = "attach_docs"
    conv["pipeline_status"] = ""
    return flow._to_ask_doc_method(conv, intro=_say(vi.HKD_DV_ATTACH_INTRO))


def final_chips(conv: dict | None, chips: list[dict]) -> list[dict]:
    """Nút cuối của luồng một trang (tu_phap_moi._final_chips) khi tờ khai đến từ vòng hỏi không giấy tờ: chưa có phiên
    giấy tờ nên "Điều chỉnh giấy tờ" / "Đính kèm lại" thành nút đính giấy tờ riêng (+ tải tờ khai bản giấy để ký)."""
    st = (conv or {}).get("hkd") or {}
    if not _dvcqg(st) or st.get("mode") != "khong_giay":
        return chips
    out = [c for c in chips if c.get("send") not in ("__action:add_documents", "__action:tpm_attach")]
    extra = [{"label": vi.HKD_DV_ATTACH_LABEL, "send": ATTACH_DOCS_SEND, "desc": vi.HKD_DV_ATTACH_DESC}]
    if _docx_on(conv):
        extra.append({"label": vi.HKD_DOCX_LABEL, "send": DOCX_SEND, "desc": "tải / in tờ khai bản giấy, file Word"})
    return [*extra, *out]


def _dv_chips(conv: dict) -> list[dict]:
    from app.channels.handfree.chat import tu_phap_moi
    from app.channels.handfree.procedure_registry import get_procedure
    return tu_phap_moi._final_chips(get_procedure(conv.get("procedure_key") or "") or {}, conv)


def _dv_after(conv: dict, intent: Intent):
    """Lệnh của bản DVCQG sau vòng hỏi (tải tờ khai bản giấy, đính giấy tờ, điền lại). None = luồng một trang lo."""
    st = conv["hkd"]
    if st.get("phase") == "attach_wait" and (conv.get("attach_done") or conv.get("state") != "attaching"):
        st["phase"] = "done"  # lượt đính đã xong (hoặc đã thôi) → nút đính giấy tờ dùng lại được
    if intent.kind != "action" or conv.get("submitted_completed"):
        return None
    if intent.value == "hkd_docx":
        return _docx_reply(conv) if _docx_on(conv) else _reply(("", ""))
    if intent.value in ("hkd_attach_docs", "add_documents") or (
            intent.value == "tpm_attach" and not conv.get("upload_session_id")):
        if st.get("phase") == "attach_wait":
            return None  # đang đính: lệnh "đính kèm lại" của luồng một trang lo
        return _dv_start_attach(conv)
    if intent.value == "refill" and st.get("phase") == "done":
        return _dv_refill(conv)
    return None


async def _dv_record(conv: dict) -> None:
    """Vòng hỏi không qua pipeline đọc giấy nên không tự sinh lượt điền: ghi một lượt điền 0 tệp mang các ô của tờ khai
    (Traces / Monitor có hồ sơ, fill_report ghi kết quả điền vào đúng lượt)."""
    from app.channels.handfree.chat import tracing
    from app.channels.handfree.procedure_registry import get_procedure
    key = conv.get("procedure_key") or ""
    rid = await tracing.record_process(conv, key, get_procedure(key) or {}, [], {"fields": conv.get("fields") or []}, 0,
                                       fill_page="Hỏi đáp không giấy tờ")
    if rid:
        conv["trace_request_id"] = rid


def _done(conv: dict, text: tuple[str, str]):
    st = conv["hkd"]
    st.update(phase="done", field="")
    conv["state"] = "done"
    conv["attach_done"] = True
    conv["pipeline_status"] = "business_done"
    return _reply(text)


def _prepare_chip() -> dict:
    return {"label": vi.HKD_PREPARE_LABEL, "send": "__action:hkd_prepare", "solid": True,
            "desc": "chuẩn bị hồ sơ / kiểm tra hồ sơ trên cổng"}


def _submit_chip() -> dict:
    return {"label": vi.HKD_SUBMIT_LABEL, "send": SUBMIT_SEND, "solid": True, "cta": True}


def _docx_on(conv: dict) -> bool:
    st = conv.get("hkd") or {}
    return st.get("mode") == "khong_giay" and bool((conv.get("client_capabilities") or {}).get(DOCX_CAPABILITY))


# ── Chuẩn bị / nộp sau luồng tờ khai (thay đổi nội dung, chấm dứt, tạm ngừng, cấp lại GCN…) ──
# Các luồng này điền + đính bằng máy rồi dừng ở Khối dữ liệu; nút "Nộp hồ sơ vào Cơ quan ĐKKD" chỉ hiện ở Trang xác nhận
# sau khi bấm "Chuẩn bị". Lệnh hkd_prepare / hkd_submit của extension không phân biệt luồng nên dùng lại; vòng hỏi đáp
# (active) tự lo bước này cho luồng của nó. Câu thoại chỉ có bản Việt → không bật ở chế độ tiếng Mông.

def nop_on(conv: dict, proc: dict | None) -> bool:
    caps = conv.get("client_capabilities") or {}
    return bool(proc and proc.get("businessWorkflow")
                and "hokinhdoanh.dkkd.gov.vn" in str(proc.get("keKhaiUrl") or "")
                and not active(conv, proc) and (conv.get("lang") or "vi") != "hmong"
                and caps.get(PREPARE_CAPABILITY) and not conv.get("submitted_completed"))


def nop_chips(conv: dict, proc: dict | None) -> list[dict]:
    if not nop_on(conv, proc):
        return []
    phase = (conv.get("hkd_nop") or {}).get("phase") or ""
    if phase == "ready_submit":
        return [_submit_chip()] if (conv.get("client_capabilities") or {}).get(SUBMIT_CAPABILITY) else []
    if phase == "failed":
        return [{**_prepare_chip(), "label": vi.HKD_PREPARE_RETRY_LABEL}]
    return [] if phase in ("prepare", "submitting", "prepared") else [_prepare_chip()]


def handle_nop(conv: dict, proc: dict | None, intent: Intent):
    """Lệnh Chuẩn bị / Nộp + kết quả trang của các luồng HkdOnline không có vòng hỏi đáp. None = không thuộc bước này."""
    if not nop_on(conv, proc) or not conv.get("attach_done"):
        return None
    from app.channels.handfree.chat import flow
    st = conv.setdefault("hkd_nop", {})
    phase = st.get("phase") or ""
    if intent.kind == "action" and intent.value == "hkd_prepare":
        # Trang reload giữa lúc chuẩn bị có thể làm mất kết quả → quá mốc chờ thì cho bấm lại.
        waiting = phase == "prepare" and time.time() - float(st.get("at") or 0) < _WAIT_LIMIT_S["prepare"]
        if phase == "submitting" or waiting:
            return _reply(("", ""))
        st.update(phase="prepare", at=time.time())
        return _reply(_say(vi.HKD_PREPARING), actions=[{"type": "hkd_prepare"}])
    if intent.kind == "event" and intent.value == "hkd_prepared":
        if phase != "prepare":
            return _reply(("", ""))
        if (intent.payload or {}).get("ok") is True:
            submit = bool((conv.get("client_capabilities") or {}).get(SUBMIT_CAPABILITY))
            st["phase"] = "ready_submit" if submit else "prepared"
            return _reply(_say(vi.HKD_PREPARED_SUBMIT if submit else vi.HKD_PREPARED), flow._business_done_chips(proc, conv))
        errors = [re.sub(r"\s+", " ", str(e)).strip() for e in (intent.payload or {}).get("errors") or []
                  if str(e).strip()][:20]
        st["phase"] = "failed"
        rows = "\n".join(f"- {e}" for e in errors) or f"- {vi.HKD_PREPARE_UNKNOWN}"
        return _reply(_say(vi.HKD_PREPARE_ERRORS, rows=rows, n=len(errors) or 1), flow._business_done_chips(proc, conv))
    if intent.kind == "action" and intent.value == "hkd_submit":
        if phase != "ready_submit":
            return _reply(("", ""))
        # Bấm nút = lệnh nộp; chọn bằng lời thì flow hỏi xác nhận trước (SUBMIT_SEND nằm trong _VOICE_CONFIRM_SENDS).
        st["phase"] = "submitting"
        return _reply(_say(vi.HKD_SUBMITTING), actions=[{"type": "hkd_submit"}])
    if intent.kind == "event" and intent.value == "hkd_submit_failed":
        if phase != "submitting":
            return _reply(("", ""))
        st["phase"] = "ready_submit"
        return _reply(_say(vi.HKD_SUBMIT_FAILED), flow._business_done_chips(proc, conv))
    return None


def _phase_chips(conv: dict) -> list[dict]:
    """Nút của bước sau khi đã lưu đủ khối (Chuẩn bị / Chuẩn bị lại / Nộp) + nút tải tờ khai bản giấy. Bấm một nút thì
    cả nhóm khoá → lượt tải tờ khai phải đưa lại đúng các nút này."""
    phase = (conv.get("hkd") or {}).get("phase")
    chips = ([_prepare_chip()] if phase == "ready_prepare"
             else [{**_prepare_chip(), "label": vi.HKD_PREPARE_RETRY_LABEL}] if phase == "prepare_failed"
             else [_submit_chip()] if phase == "ready_submit" else [])
    if _docx_on(conv):
        if _attach_docs_on(conv):
            signed = (conv.get("hkd") or {}).get("docx_downloaded")
            chips.append({"label": vi.HKD_ATTACH_DOCS_LABEL if signed else vi.HKD_ATTACH_DOCS_DONE_LABEL,
                          "send": ATTACH_DOCS_SEND,
                          "desc": "đính kèm giấy tờ, tờ khai đã ký, gửi / chụp / scan giấy tờ"})
        chips.append({"label": vi.HKD_DOCX_LABEL, "send": DOCX_SEND, "desc": "tải / in tờ khai bản giấy, file Word"})
    return [*chips, *_redo_chips(conv)]


def _redo_on(conv: dict) -> bool:
    st = conv.get("hkd") or {}
    return st.get("mode") == "bo_sung" and st.get("phase") in _REDO_PHASES and not conv.get("submitted_completed")


def _redo_chips(conv: dict) -> list[dict]:
    """Như luồng tờ khai: 🗂️ Điều chỉnh giấy tờ (flow mở lại phiên giấy tờ, đọc lại rồi hỏi lại theo giấy mới) và
    🔁 Điền lại (đẩy lại mọi khối từ giấy tờ + câu trả lời đã có, không đọc lại giấy, không đính lại)."""
    if not _redo_on(conv):
        return []
    from app.channels.handfree.chat import flow
    return [flow._supplement_documents_chip(),
            {"label": "🔁 Điền lại", "send": REFILL_SEND, "desc": "điền lại các khối lên trang"}]


def _refill(conv: dict):
    from app.channels.handfree.chat import flow
    st = conv["hkd"]
    # Khối thành viên / ủy quyền ở luồng có giấy chỉ có trong dữ liệu đọc từ giấy (vòng hỏi không giữ) → giữ bản đó.
    pages = dict(conv.get("business_pages") or {})
    for page in _blocks(st):
        if page == AUTH_PAGE or (page == MEMBERS_PAGE and not st.get("members")):
            continue
        pages[page] = page_fields(st, page)
    st.update(block=0, phase="saving", field="", saving_at=time.time(), fill_all=True, refilling=True)
    action = {
        "type": "start_business_registration",
        "pages": pages,
        "attachments": [],
        "session_id": "",
        "businessDefaults": flow._business_defaults(conv),
        "workflow": "create",
        "businessFlow": conv.get("business_flow") or None,
    }
    return _reply(_say(vi.HKD_REFILLING), actions=[action])


def _attach_docs_on(conv: dict) -> bool:
    st = conv.get("hkd") or {}
    return (_docx_on(conv) and st.get("phase") in _ATTACH_PHASES
            and not (st.get("phase") == "done" and st.get("prepare_on")))


def attaching_docs(conv: dict) -> bool:
    """Đang trong lượt đính giấy tờ của luồng không giấy tờ (gửi giấy tờ → phân loại → đính)."""
    return (conv.get("hkd") or {}).get("phase") in ("attach_docs", "attach_wait")


def _start_attach_docs(conv: dict):
    """Nút "Đính kèm giấy tờ": về bước chọn cách gửi giấy tờ như luồng thường (điện thoại / scan tại quầy)."""
    from app.channels.handfree.chat import flow
    st = conv["hkd"]
    intro = vi.HKD_ATTACH_DOCS_INTRO if st.get("docx_downloaded") else vi.HKD_ATTACH_DOCS_INTRO_PLAIN
    st.update(attach_back=st["phase"], attach_state=conv.get("state"), phase="attach_docs")
    conv["pipeline_status"] = ""
    return flow._to_ask_doc_method(conv, intro=_say(intro))


async def attach_docs_complete(conv: dict):
    """Chốt giấy tờ của lượt đính: CHỈ lập kế hoạch đính kèm — không đọc giấy để điền lại (dữ liệu luồng này lấy từ hỏi
    đáp, đọc giấy có thể đè câu trả lời)."""
    from app.channels.handfree.chat import flow, pipeline_runner
    sid = str(conv.get("upload_session_id") or "")
    prog = await flow.upload_service.progress_of(sid) or {}
    files_count = prog.get("files_count", prog.get("received", 0))
    if not files_count:
        return await flow._ask_docs_again(conv)
    if _dvcqg(conv["hkd"]):
        # Trang một trang: kế hoạch đính kèm chung của luồng một trang (planner của pipeline, dòng theo bảng Thành phần
        # hồ sơ), đính luôn khi có kế hoạch. Pha attach_wait giữ tới khi đính xong → lượt chốt trùng không chạy lại.
        if conv["hkd"].get("phase") == "attach_wait":
            return _reply(("", ""))
        from app.channels.handfree.chat import tu_phap_moi
        conv["hkd"]["phase"] = "attach_wait"
        conv.update(docs_target="attachment", owner_phase=False, state="attaching", attach_done=False,
                    tpm_attach_requested=True)
        tu_phap_moi._spawn_attach_planner(conv)
        return _reply(_say(vi.HKD_ATTACH_DOCS_RECEIVED, files_count=files_count))
    if conv.get("pipeline_status") == "hkd_attaching":
        return _reply(("", ""))  # nút chốt và WS "complete" tới sát nhau
    conv["state"] = "filling"
    conv["pipeline_status"] = "hkd_attaching"
    conv["hkd"]["phase"] = "attach_wait"
    pipeline_runner.spawn(pipeline_runner.run_hkd_attach(conv["_id"], sid, conv.get("procedure_key") or "",
                                                         flow._attachment_options(conv)))
    return _reply(_say(vi.HKD_ATTACH_DOCS_RECEIVED, files_count=files_count))


def _on_attach_ready(conv: dict):
    """Phân loại xong → lưu lại khối cuối kèm tệp: máy điền lưu khối rồi đính vào Văn bản đính kèm (chỉ tệp chưa đính)."""
    st = conv["hkd"]
    conv["pipeline_status"] = "business_done"
    st.update(block=len(_blocks(st)) - 1, attach_run=True)
    st.pop("filled_all", None)
    r = _save(conv)
    r.display_md, r.tts_text = _say(vi.HKD_ATTACH_DOCS_ATTACHING)
    return r


def _after_attach(conv: dict, payload: dict):
    from app.channels.handfree.chat import flow
    st = conv["hkd"]
    if payload.get("ok") is True:
        flow._business_attach_commit(conv)
        n = max(0, int(payload.get("attached") or 0))
        st["attached"] = int(st.get("attached") or 0) + n
        lead = _say(vi.HKD_ATTACH_DOCS_DONE, n=n)
    else:
        errors = [str(e) for e in payload.get("errors") or [] if e]
        lead = _say(vi.HKD_ATTACH_DOCS_FAILED, error=errors[0] if errors else "cổng chưa nhận")
    back = st.pop("attach_back", None) or "ready_prepare"
    conv["state"] = st.pop("attach_state", None) or conv.get("state")
    # Đính thêm giấy thì hồ sơ phải Chuẩn bị (lại) mới nộp được.
    st.update(phase="ready_prepare" if st.get("prepare_on") else back, field="")
    if st["phase"] == "ready_prepare":
        return _reply(_join(lead, _say(vi.HKD_READY_PREPARE, attached="")), _phase_chips(conv))
    return _reply(lead, _phase_chips(conv))


def _docx_reply(conv: dict):
    conv["hkd"]["docx_downloaded"] = True
    r = _reply(_say(vi.HKD_DOCX_READY), _dv_chips(conv) if _dvcqg(conv["hkd"]) else _phase_chips(conv))
    r.actions = [{"type": "download_file", "path": f"/api/v1/assistant/conversations/{conv['_id']}/hkd-to-khai.docx",
                  "filename": "giay-de-nghi-dang-ky-ho-kinh-doanh.docx"}]
    return r


def _ward_office(ward: str) -> str:
    """Kính gửi theo phường / xã đã chọn lúc chọn thủ tục: phường → Phòng Kinh tế, Hạ tầng và Đô thị; xã, đặc khu →
    Phòng Kinh tế."""
    ward = re.sub(r"\s+", " ", str(ward or "")).strip()
    if not ward:
        return ""
    return ("Phòng Kinh tế, Hạ tầng và Đô thị " if fold(ward).startswith("phuong") else "Phòng Kinh tế ") + ward


def _paper_addr(value) -> dict | None:
    return mapper._addr(value) if mapper._has_addr(value) else None  # _addr luôn có quốc gia → trống thì in dòng chấm


def to_khai_data(conv: dict) -> to_khai.ToKhai:
    """Dữ liệu tờ khai bản giấy từ chính các giá trị vòng hỏi đáp đã ghi (không thêm gì ngoài đó)."""
    st = conv["hkd"]
    dv = _dvcqg(st)
    facts = _dv_facts(st) if dv else _schema_facts(st)
    v = st["values"]
    if v.get("chu_ho_la_ban") is True:
        acc = st.get("owner_account") or {}
        # Bản DVCQG không sao chép tài khoản: họ tên / số định danh theo mốc tài khoản trên trang (form_context).
        ctx = st.get("form_context") or {}
        owner = to_khai.Person(acc.get("hoTen") or st.get("account_name") or "", acc.get("ngaySinh", ""),
                               acc.get("gioiTinh", ""),
                               acc.get("soDinhDanh") or re.sub(r"\D", "", str(ctx.get("applicantIdentityNumber") or "")))
    else:
        owner = to_khai.Person(facts.get("ChuHo_HoTen") or "", facts.get("ChuHo_NgaySinh") or "",
                               facts.get("ChuHo_GioiTinh") or "", facts.get("ChuHo_SoDinhDanh") or "")
    owner.noiO = _paper_addr(facts.get("ChuHo_NoiOHienTai" if dv else "ChuHo_DiaChi"))
    members = []
    for m in st.get("members") or []:
        place = facts.get("ChuHo_DiaChi") if m.get("tv_noi_o") == "giong" else m.get("tv_noi_o")
        members.append(to_khai.Person(m.get("tv_ho_ten") or "", m.get("tv_ngay_sinh") or "",
                                      m.get("tv_gioi_tinh") or "", m.get("tv_so_dinh_danh") or "",
                                      _paper_addr(place)))
    rows = [r for r in st.get("nganh") or [] if r.get("chac")]
    chinh = st.get("chinh") or (rows[0]["ma"][0] if len(rows) == 1 else "")
    nganh = []
    for r in rows:
        ten = nganh_nghe.ten(r["ma"][0])
        detail = r.get("chiTiet") or ""
        nganh.append((f"{ten} (chi tiết: {detail})" if detail and fold(detail) != fold(ten) else ten, r["ma"][0],
                      r["ma"][0] == chinh))
    tax = v.get("dia_chi_thue_khac") if v.get("dia_chi_thue") is False else None
    chu_the = v.get("chu_the")
    return to_khai.ToKhai(
        ngay=datetime.now(timezone(timedelta(hours=7))).date(),
        kinhGui=_ward_office((conv.get("location") or {}).get("ward")),
        chuHo=owner,
        ten=f"HỘ KINH DOANH {mapper._strip_household_prefix(facts.get('HoKinhDoanh_Ten') or '')}".strip()
        if facts.get("HoKinhDoanh_Ten") else "",
        tenNuocNgoai=facts.get("HoKinhDoanh_TenNuocNgoai") or "",
        tenVietTat=facts.get("HoKinhDoanh_TenVietTat") or "",
        truSo=_paper_addr(facts.get("TruSo_DiaChi")),
        dienThoai=facts.get("TruSo_DienThoai") or "",
        fax=facts.get("TruSo_Fax") or "",
        email=facts.get("TruSo_Email") or "",
        website=facts.get("TruSo_Website") or "",
        khongKdTruSo=v.get("khong_kd_tru_so") is True,
        nganh=nganh,
        von=int(v["von"]) if v.get("von") else None,
        thueDiaChi=_paper_addr(tax),
        ngayBatDau=v.get("ngay_bat_dau") or "",
        soLaoDong=str(v["so_lao_dong"]) if v.get("so_lao_dong") is not None else "",
        hoGiaDinh=None if chu_the not in ("ca_nhan", "ho_gia_dinh") else chu_the == "ho_gia_dinh",
        thanhVien=members,
    )


def _fix_slots(st: dict, page: str) -> list[dict]:
    # Chủ hộ là người đăng nhập: nhân thân do cổng sao chép từ tài khoản, không hỏi lại bằng lời.
    copied = st["values"].get("chu_ho_la_ban") is True
    return [{"key": k, "label": vi.HKD_PROMPT_LABELS.get(k) or vi.HKD_LABELS.get(k, k)}
            for k in dict(_BLOCKS)[page] if not k.endswith("_giu") and k != "chu_the"
            and not (copied and k.startswith("chu_ho_"))]


async def _plan_fix(st: dict, errors: list[str]) -> tuple[dict, int]:
    """Lỗi bước Chuẩn bị → ({khối: [mục hỏi lại]}, số lỗi không quy về mục nào). Khối đọc từ tiền tố "(Tên khối)" cổng
    ghi đầu mỗi lỗi; mục trong khối do LLM đọc nội dung lỗi mà chọn. Khối danh sách (ngành, thành viên) và lỗi không
    rõ khối → công dân sửa trên trang như cũ."""
    pages = {fold(_label(p)): p for p in _blocks(st)
             if p not in _LIST_PAGES and p not in _NO_REVIEW_PAGES and _fix_slots(st, p)}
    jobs = []
    for error in errors:
        m = re.match(r"\s*\(([^)]+)\)", error)
        page = pages.get(fold(m.group(1))) if m else None
        if page:
            jobs.append((page, hoi_dap.error_slots(error, _label(page), _fix_slots(st, page))))
    found = await asyncio.gather(*(job for _, job in jobs))
    fix: dict[str, list[str]] = {}
    for (page, _), keys in zip(jobs, found):
        if keys:
            fix[page] = list(dict.fromkeys([*fix.get(page, []), *keys]))
    mapped = sum(1 for keys in found if keys)
    return {p: fix[p] for p in _blocks(st) if p in fix}, len(errors) - mapped


def _start_fix(conv: dict, fix: dict, lead: tuple[str, str]):
    """Xoá giá trị cũ của mục bị lỗi (cổng không nhận) rồi đi lại đúng các khối đó: hỏi → điền → xác nhận Lưu."""
    st = conv["hkd"]
    keys = [k for page_keys in fix.values() for k in page_keys]
    for key in keys:
        st["values"].pop(key, None)
    st["skipped"] = [k for k in st.get("skipped") or [] if k not in keys]
    st.update(fix=fix, fix_keys=keys)
    return _go_block(conv, 0, lead)


async def _on_prepared(conv: dict, payload: dict):
    """Kết quả "Chuẩn bị": sang Trang xác nhận → xong (công dân tự bấm Nộp); cổng báo lỗi → tự mở khối có lỗi hỏi lại
    ô đó (lỗi không quy về ô nào thì đọc lỗi, mời công dân sửa trên trang rồi chuẩn bị lại)."""
    st = conv["hkd"]
    if payload.get("ok") is True:
        if not st.get("submit_on"):
            return _done(conv, _say(vi.HKD_PREPARED))
        r = _done(conv, _say(vi.HKD_PREPARED_SUBMIT))
        st["phase"] = "ready_submit"  # hội thoại xong (state done) nhưng còn nút Nộp hồ sơ của luồng này
        r.chips = _phase_chips(conv)
        return r
    errors = [re.sub(r"\s+", " ", str(e)).strip() for e in payload.get("errors") or [] if str(e).strip()][:20]
    st.update(phase="prepare_failed", field="")
    rows = "\n".join(f"- {e}" for e in errors) or f"- {vi.HKD_PREPARE_UNKNOWN}"
    fix, other = await _plan_fix(st, errors)
    if fix:
        lead = _say(vi.HKD_PREPARE_FIX, n=len(errors), rows=rows, blocks=", ".join(_label(p) for p in fix),
                    other=vi.HKD_PREPARE_FIX_OTHER if other else "")
        return _start_fix(conv, fix, lead)
    return _reply(_say(vi.HKD_PREPARE_ERRORS, rows=rows, n=len(errors) or 1), _phase_chips(conv))


async def _on_report(conv: dict, payload: dict):
    st = conv["hkd"]
    page = _page(st)
    if st.pop("fill_all", False):
        return _after_fill_all(conv, payload)
    if st.pop("attach_run", False):
        return _after_attach(conv, payload)
    if payload.get("ok") is True:
        from app.channels.handfree.chat import flow
        flow._business_attach_commit(conv)
        st["attached"] = int(st.get("attached") or 0) + max(0, int(payload.get("attached") or 0))
        # Khối danh sách (ngành, thành viên): lượt điền thật là lượt thêm dòng (cổng lưu từng dòng); xác nhận sau đó chỉ
        # sang khối kế, không báo lại → ghi ở đây cho cả hai loại khối.
        await _record_page_fill(conv, page)
        if st.pop("fill_only", False):
            st["list_filled"] = True
            return _ask_next(conv)  # đã điền danh sách lên trang → chờ công dân xác nhận lưu
        return _after_saved(conv, _say(vi.HKD_BLOCK_SAVED, label=_label(page)))
    retry = "hkd_fill_block" if st.pop("fill_only", False) else "hkd_save"
    st["phase"] = "confirm_list" if retry == "hkd_fill_block" else "confirm"
    errors = [str(e) for e in payload.get("errors") or [] if e]
    text = _say(vi.HKD_BLOCK_SAVE_FAILED, label=_label(page), error=errors[0] if errors else "cổng chưa nhận")
    return _reply(text, [{"label": vi.HKD_BLOCK_RETRY_LABEL, "send": f"__action:{retry}", "solid": True}])


async def _record_page_fill(conv: dict, page: str) -> None:
    """Lưu khối đi ngoài pipeline đọc giấy nên không tự sinh lượt điền: luồng không giấy tờ trước đây không có lượt nào
    (Traces/Monitor trống, hồ sơ không vào sổ, cú bấm nộp bị bỏ ở flow.dossier_has_real_work). Mỗi khối cổng nhận lưu
    là một lượt điền 0 tệp mang tên trang + các ô của khối đó; hồ sơ được đánh dấu đã có việc."""
    from app.channels.handfree.chat import tracing
    from app.channels.handfree.procedure_registry import get_procedure
    key = conv.get("procedure_key") or ""
    await tracing.record_process(conv, key, get_procedure(key) or {}, [], {"fields": page_fields(conv["hkd"], page)}, 0,
                                 fill_page=_label(page))
    conv["dossier_has_activity"] = True


def _after_saved(conv: dict, lead: tuple[str, str]):
    """Lưu xong một khối: còn khối đã lưu có mục công dân vừa sửa → lưu lại khối đó trước (máy điền mở khối, điền giá
    trị mới, Lưu), rồi mới về khối kế của chỗ đang làm."""
    st = conv["hkd"]
    blocks = _blocks(st)
    dirty = [p for p in st.get("dirty") or [] if p in blocks]
    if dirty:
        st["dirty"] = dirty[1:]
        st.setdefault("resume_block", st["block"] + 1)
        return _go_block(conv, blocks.index(dirty[0]), _join(lead, _say(vi.HKD_RESAVE, label=_label(dirty[0]))),
                         revisit=True)
    st.pop("dirty", None)
    resume = st.pop("resume_block", None)
    return _go_block(conv, resume if resume is not None else st["block"] + 1, lead)


def _on_page(conv: dict, here: str):
    """page_status trong lúc chờ mở khối: đúng khối → vào khối; sai khối quá lâu → mở lại (có trần)."""
    st = conv["hkd"]
    page = _page(st)
    if here == page:
        return _arrive(conv)
    if time.time() - float(st.get("opened_at") or 0) < _OPEN_RETRY_SECONDS:
        return _reply(("", ""))
    if int(st.get("open_tries") or 0) >= _OPEN_MAX_TRIES:
        if not st.get("open_failed_said"):
            st["open_failed_said"] = True
            return _reply(_say(vi.HKD_BLOCK_OPEN_FAILED, label=_label(page)), actions=[_asking(st)])
        return _reply(("", ""))
    st["open_tries"] = int(st.get("open_tries") or 0) + 1
    st["opened_at"] = time.time()
    return _reply(("", ""), actions=[_open_action(page)])


# ── Trả lời ──

def _open_slots(st: dict) -> list[dict]:
    def label(k):
        return _prompt_label(st, k)

    if _page(st) == MEMBERS_PAGE:
        # Khối thành viên: chỉ mục của thành viên — "ở cùng chủ hộ" không được rơi vào nơi ở của chủ hộ.
        return [{"key": k, "label": label(k), **spec} for k, spec in _member_slots(st).items()]
    # Chỉ mục của khối đang mở: câu "giống địa chỉ kinh doanh" ở ô nơi ở không được rơi sang mục địa chỉ thuế của
    # khối sau. Câu nhiều ý trong cùng khối (địa chỉ kèm điện thoại) vẫn ghi đủ; ý của khối khác tới khối đó mới hỏi.
    keys = [k for k in dict(_table(st)).get(_page(st)) or []
            if (k != "chu_the" or st["mode"] == "khong_giay") and (not k.endswith("_giu") or _needed(st, k))]
    return [{"key": k, "label": label(k), **_SLOTS[k], **({"skip": True} if _skippable(st, k) else {})} for k in keys]


_FORMAT_TEXT = {"address": "địa chỉ (tỉnh, xã/phường, số nhà/thôn)", "phone": "số điện thoại", "id12": "số định danh",
                "email": "email", "website": "website", "money": "số tiền", "int": "số", "date": "ngày",
                "yesno": "có/không", "gender": "giới tính", "chu_the": "chủ thể", "text": "chữ"}


def _value_text(st: dict, key: str) -> str:
    value = _current(st, key)
    if key in (st.get("skipped") or []):
        return "bỏ qua"
    if value == "__docs__":
        return "theo giấy tờ"
    if value is None or value == "" or value == {}:
        return "trống"
    if _spec(key).get("kind") == "address":
        return _addr_text(value, key) or "trống"
    return _show(key, value, _dvcqg(st))[0]


def _catalog(st: dict) -> list[dict]:
    """Bản đồ cho agent điều phối: mục của khối đang mở + mục của các khối khác (đã lưu → công dân sửa; chưa tới →
    công dân nói trước). Khối thành viên chỉ đưa mục thành viên ("ở cùng chủ hộ" không được rơi sang nơi ở chủ hộ)."""
    def item(key, page, status):
        spec = _spec(key)
        return {"key": key, "label": _prompt_label(st, key),
                "block": _label(page), "status": status, "kind": spec.get("kind"), "same": bool(spec.get("same")),
                "skip": _skippable(st, key), "format": _FORMAT_TEXT.get(spec.get("kind"), "chữ")
                + (" · nhận giống" if spec.get("same") else ""), "value": _value_text(st, key)}

    page = _page(st)
    if page == MEMBERS_PAGE:
        return [item(k, page, "dang_mo") for k in _member_slots(st) if k != "tv_them" or st.get("field") == "tv_them"]
    current = {s["key"] for s in _open_slots(st)}
    out = []
    for i, other in enumerate(_blocks(st)):
        if other in _LIST_PAGES:
            continue
        status = "dang_mo" if i == st["block"] else "da_luu" if i < st["block"] else "sap_toi"
        for key in dict(_table(st))[other]:
            if status == "dang_mo" and key in current:
                out.append(item(key, other, status))
            elif status != "dang_mo" and not key.endswith("_giu") and (
                    _needed(st, key) or _has(st["values"].get(key)) or st["values"].get(key) is False):
                out.append(item(key, other, status))
    return out


def _current_info(st: dict, key: str) -> dict:
    info = {"key": key, "question": _question(st, key)[0] if key and key != _CONFIRM else "",
            "block": _label(_page(st)), "confirm": key == _CONFIRM}
    if _spec(key).get("kind") == "address":
        info["part"] = _addr_part(_current(st, key))
    return info


def _apply(st: dict, key: str, value) -> None:
    if _dvcqg(st) and key == "chu_ho_la_ban":
        # Đổi người nộp thì phần chủ hộ hiện / ẩn → danh sách phần đổi: giữ đúng phần đang hỏi (phần đó vừa bị ẩn thì
        # đứng ở phần ngay sau nó); phần trước đó vừa có mục phải hỏi (đổi sang ủy quyền khi đã qua phần chủ hộ) thì
        # quay lại phần đó.
        here = _page(st)
        st["values"][key] = value
        blocks = _blocks(st)
        pos = blocks.index(here) if here in blocks else min(st["block"], len(blocks) - 1)
        table = dict(_table(st))
        st["block"] = next((i for i, p in enumerate(blocks[:pos]) if any(_needed(st, k) for k in table[p])), pos)
        return
    if _spec(key).get("kind") == "address":
        value = _merge_addr(_current(st, key), value)
    if key.startswith("tv_"):
        if key == "tv_them":
            # Chốt thành viên đang nhập; "còn nữa" → thành viên mới, "hết" → xong vòng thành viên.
            if st.get("member"):
                st.setdefault("members", []).append(dict(st["member"]))
            st["member"] = {}
            st["members_done"] = not value
            return
        st.setdefault("member", {})[key] = value
        return
    if key.endswith("_giu"):
        check = (st.get("name_check") or {}).get(key[:-4]) or {}
        if value:
            check["count"] = 0  # công dân giữ tên dù cổng báo trùng / tương tự
        else:
            st["values"].pop(key[:-4], None)  # đổi tên → hỏi lại tên, tên mới kiểm trùng lại
        return
    st["values"][key] = value
    if key in (st.get("skipped") or []):
        st["skipped"].remove(key)
    if _dvcqg(st) and key == "chu_the":
        # Đổi chủ thể làm phần thành viên (cuối danh sách) hiện / ẩn → không để chỉ số phần trỏ ra ngoài danh sách.
        st["block"] = min(st["block"], len(_blocks(st)) - 1)


async def _lookup(st: dict, text: str, conv: dict | None = None) -> tuple[str, str]:
    """Agent tra mã cập nhật danh sách ngành. Trả câu hỏi lại của agent / báo lỗi (nếu có)."""
    history = agents.context.dialogue_block(conv, agents.context.SPECIALIST_TURNS) if conv else ""
    res = await nganh_nghe.tra_cuu(text, st.get("nganh") or [], history)
    st.setdefault("trace", []).append({"text": text[:300], "steps": res.steps[-6:], "error": res.error})
    if res.error:
        return _say(vi.HKD_NGANH_FAILED)
    old_detail = {r["ma"][0]: r.get("chiTiet") for r in st.get("nganh") or [] if r.get("chac") and r.get("chiTiet")}
    rows = [n.to_dict() for n in res.nganh]
    # Bản DVCQG: mã cổng đã báo không có trong danh mục thì không đề xuất lại (dòng chỉ còn mã đó → bỏ, báo công dân).
    excluded = set(st.get("nganh_khong_co") or [])
    dropped = []
    if excluded:
        kept_rows = []
        for r in rows:
            codes = [m for m in r.get("ma") or [] if m not in excluded]
            if r.get("ma") and not codes:
                dropped.extend(m for m in r["ma"] if m not in dropped)
                continue
            r["ma"] = codes
            kept_rows.append(r)
        rows = kept_rows
    have = {c for r in rows for c in r.get("ma") or []}
    # Ngành đã chốt chỉ rời danh sách khi agent ghi rõ mã đó vào "bo" (công dân nói bỏ). Agent trả thiếu dòng (vd câu
    # chỉ nói ngành chính) thì giữ dòng cũ — mất ngành công dân đã xác nhận là lỗi nặng hơn giữ thừa.
    kept = [r for r in st.get("nganh") or [] if r.get("chac") and r.get("ma")
            and r["ma"][0] not in have and r["ma"][0] not in res.bo]
    st["nganh"] = kept + rows
    for r in st["nganh"]:
        # Dòng đã chốt từ trước giữ nguyên chi tiết công dân đã nói (model hay "chuẩn hoá" lại khi thêm ngành khác).
        if r.get("chac") and r["ma"][0] in old_detail:
            r["chiTiet"] = old_detail[r["ma"][0]]
    st.pop("from_docs_codes", None)
    sure = [r["ma"][0] for r in st["nganh"] if r.get("chac")]
    if res.chinh:
        st["chinh"] = res.chinh
    elif st.get("chinh") not in sure:
        st["chinh"] = ""  # ngành chính chỉ khi công dân nói rõ / chọn — không tự chọn
    if res.hoi_lai and not st["nganh"]:
        return res.hoi_lai, res.hoi_lai
    if dropped:
        return _say(vi.HKD_DV_NGANH_STILL_MISSING, nganh=", ".join(f"{m} · {nganh_nghe.ten(m)}" for m in dropped),
                    ten=", ".join(nganh_nghe.ten(m) for m in dropped))
    return "", ""


def _skip(conv: dict, lead: tuple[str, str] = ("", ""), actions: list | None = None):
    st = conv["hkd"]
    key = st.get("field") or ""
    if not _skippable(st, key):
        return _ask_next(conv, _join(lead, _say(vi.HKD_REQUIRED)), actions)
    if key not in st.setdefault("skipped", []):
        st["skipped"].append(key)
    if isinstance(st["values"].pop(key, None), str) and key in (dict(_table(st)).get(_page(st)) or []):
        # Bỏ qua mục đã nghe giá trị (vd tên vừa nói rồi đổi ý): ô trên trang đã được điền ngay lúc nghe → xoá trống.
        # Ô SurveyJS (bản DVCQG) xoá bằng cờ clear của máy điền.
        fields = ([{"name": n, "comp": "sjs-text", "value": "", "clear": True} for n in _dom(st, key)] if _dvcqg(st)
                  else [{"name": n, "value": ""} for n in _DOM.get(key) or []])
        actions = [*(actions or []), {"type": "hkd_fill", "page": _page(st), "fields": fields}]
    return _ask_next(conv, lead, actions)


async def _answer_nganh_them(conv: dict, text: str):
    """"Còn ngành nào khác không?": kể thêm → agent thêm dòng, hỏi tiếp; "không" → hết danh sách ngành."""
    st = conv["hkd"]
    slot = [{"key": "nganh_them", "label": "Còn kinh doanh ngành nào khác nữa không (true = còn)", "kind": "yesno"}]
    parsed = await hoi_dap.interpret(text, "nganh_them", _question(st, "nganh_them")[0], slot, {}, _location(conv),
                                     _history(conv))
    more = parsed.values.get("nganh_them")
    if more is False or parsed.action == "bo_qua":
        # "Không / hết rồi" trước: model đôi khi chép luôn câu đó vào nganhMoTa — không được tra thành ngành mới.
        st["nganh_done"] = True
        rows = [r for r in st["nganh"] if r.get("chac")]
        if parsed.nganh_text and len(rows) > 1:
            # "Thế thôi, X là ngành chính" → chọn X trong danh sách đang có; tra mã lại từng làm agent trả thiếu dòng.
            index, _ = await hoi_dap.pick(parsed.nganh_text, vi.HKD_QUESTIONS["nganh_chinh"]["md"].format(n=len(rows)),
                                          [f"{r['ma'][0]} · {nganh_nghe.ten(r['ma'][0])}"
                                           + (f" — chi tiết: {r['chiTiet']}" if r.get("chiTiet") else "") for r in rows],
                                          _history(conv))
            if index is not None:
                st["chinh"] = rows[index]["ma"][0]
                return _ask_next(conv, _noted_nganh(st))
        return _ask_next(conv)
    if parsed.nganh_text:
        lead = await _lookup(st, parsed.nganh_text, conv)
        if lead == _say(vi.HKD_NGANH_FAILED):
            return _reply(lead, actions=[_asking(st)])
        return _ask_next(conv, _join(lead, _noted_nganh(st)) if lead[0] else _noted_nganh(st))
    if parsed.action == "dong_y":
        st["nganh_done"] = True
        return _ask_next(conv)
    if more is True:
        return _reply(_say(vi.HKD_QUESTIONS["nganh_them_gi"]), actions=[_asking(st)])  # "có" mà chưa nói ngành gì → hỏi ngành gì
    return _ask_next(conv, _say(vi.HKD_UNCLEAR))


async def _answer(conv: dict, text: str):
    st = conv["hkd"]
    key = st["field"]
    if key.startswith("nganh"):
        st.pop("nganh_thay", None)  # câu "thay ngành cổng không có bằng ngành nào" chỉ hỏi một lần
    if key == "nganh_them":
        return await _answer_nganh_them(conv, text)
    if key == _CONFIRM_LIST and _page(st) == MEMBERS_PAGE:
        parsed = await hoi_dap.interpret(text, "tom_tat", hoi_dap.prompt.LIST_CONFIRM_QUESTION, [], {}, _location(conv),
                                         _history(conv))
        if parsed.action == "dong_y":
            return _save(conv)
        return _ask_next(conv, _say(vi.HKD_UNCLEAR))
    if key == "nganh_chon":
        # Một mã chưa chắc đang chờ xác nhận: "đúng / phải / ừ" = nhận mã đó; câu khác (kể thêm, nói rõ hơn) → tra lại.
        i, row = next((i, r) for i, r in enumerate(st["nganh"]) if r.get("ma") and not r.get("chac"))
        if len(row["ma"]) == 1:
            ma = row["ma"][0]
            index, _ = await hoi_dap.pick(text, _question(st, key)[0], [f"{ma} · {nganh_nghe.ten(ma)}"], _history(conv))
            if index == 0:
                row.update({"ma": [ma], "chac": True})
                return _ask_next(conv, _noted_nganh(st))
    if key == "nganh_chinh":
        # Chọn trong danh sách đang hiện (thứ tự / mã đọc bằng chữ / chi tiết nghe sai) — không đưa agent tra mã, agent
        # coi câu trả lời là ngành mới. Chỉ khi công dân muốn thêm / bỏ ngành mới đi tiếp nhánh tra mã bên dưới.
        rows = [r for r in st["nganh"] if r.get("chac")]
        options = [f"{r['ma'][0]} · {nganh_nghe.ten(r['ma'][0])}" + (f" — chi tiết: {r['chiTiet']}" if r.get("chiTiet")
                                                                      else "") for r in rows]
        index, change = await hoi_dap.pick(text, _question(st, key)[0], options, _history(conv))
        if index is not None:
            st["chinh"] = rows[index]["ma"][0]
            return _ask_next(conv, _noted_nganh(st))
        if not change:
            return _ask_next(conv, _say(vi.HKD_UNCLEAR))
    if key in ("nganh", "nganh_chon", "nganh_ro", "nganh_chinh") or (
            key in (_CONFIRM, _CONFIRM_LIST) and _page(st) == _NGANH_PAGE):
        if key in (_CONFIRM, _CONFIRM_LIST):
            question = hoi_dap.prompt.CONFIRM_QUESTION if key == _CONFIRM else hoi_dap.prompt.LIST_CONFIRM_QUESTION
            parsed = await hoi_dap.interpret(text, "tom_tat", question, [], {}, _location(conv), _history(conv))
            if parsed.action == "dong_y" and not parsed.nganh_text:
                return _save(conv) if key == _CONFIRM_LIST else _go_block(
                    conv, st["block"] + 1, _say(vi.HKD_BLOCK_SAVED, label=_label(_page(st))))
            if not parsed.nganh_text:
                # Không đồng ý mà cũng không nói gì về ngành → hỏi lại; đem câu đó đi tra mã thì danh sách có thể bị đổi.
                return _ask_next(conv, _say(vi.HKD_UNCLEAR))
            st["list_filled"] = False  # sửa danh sách sau khi đã điền → điền lại lên trang
        failed = _say(vi.HKD_NGANH_FAILED)
        lead = await _lookup(st, text, conv)
        if key == "nganh" and st.get("nganh"):
            st["nganh_done"] = False  # vừa có ngành đầu tiên → hỏi "còn ngành nào khác không"
        if lead == failed or (lead[0] and not st.get("nganh")):
            return _reply(lead, actions=[_asking(st)])  # agent lỗi / lời kể còn quá chung → hỏi lại, vẫn đứng ở mục ngành
        # lead còn lại (có dòng ngành) chỉ là câu báo cổng không có mã vừa tra (bản DVCQG) → đọc kèm danh sách.
        return _ask_next(conv, _join(lead, _noted_nganh(st)) if lead[0] else _noted_nganh(st))
    parsed = None
    if agents.ENABLED:
        try:
            parsed = await agents.understand(_catalog(st), _current_info(st, key), list(st.get("thread") or []), conv,
                                             text)
        except Exception as e:  # noqa: BLE001 — agent lỗi thì lùi về cách hiểu một lượt, vòng hỏi phải sống tiếp
            logger.warning("[hkd.agents] lỗi, dùng cách hiểu một lượt: %s", e)
    if parsed is None:
        question = _question(st, key)[0] if key != _CONFIRM else hoi_dap.prompt.CONFIRM_QUESTION
        parsed = await hoi_dap.interpret(text, key if key != _CONFIRM else "tom_tat", question, _open_slots(st),
                                         {**st["values"], **(st.get("member") or {})}, _location(conv), _history(conv))
    if parsed.action in ("hoi_ro", "di_toi") or getattr(parsed, "asking_key", ""):
        # Trợ lý hỏi lại để làm rõ: giữ câu vừa nói để lượt sau hai agent ghép với câu trả lời (công dân nói từng mẩu).
        st["thread"] = [*(st.get("thread") or []), text][-_THREAD_KEEP:]
    else:
        st.pop("thread", None)
    if parsed.action in ("hoi_ro", "di_toi"):
        text_q = (parsed.question, parsed.question) if parsed.question else _join(_say(vi.HKD_UNCLEAR),
                                                                                _question(st, key))
        chips = _chips(st, key) if key != _CONFIRM else []
        goal = getattr(parsed, "goal", "")
        if key == _CONFIRM and goal in (dict(_table(st)).get(_page(st)) or []):
            # Sửa một mục từ bảng tóm tắt: nút chọn nhanh của đúng mục đó (nút mang mã mục vì ô đang hỏi là bảng tóm
            # tắt); "Bỏ qua" ghi vào ô đang hỏi nên không đưa.
            chips = [c for c in _chips(st, goal, target=True) if c["send"] != "__action:hkd_skip"]
        return _reply(text_q, chips, [_asking(st)])
    if parsed.action == "lenh_khac":
        from app.channels.handfree.chat import field_review
        if await field_review.reroute(conv, text):
            return _reply(("", ""))  # flow chạy lệnh đó ngay trong lượt này (field_review.take_reroute)
        return _ask_next(conv, _say(vi.HKD_UNCLEAR))
    same = {}
    if key == _CONFIRM:
        # Model hay chép lại giá trị đang có khi công dân chỉ đồng ý → chỉ mục thực sự đổi mới là sửa.
        same = {k: v for k, v in parsed.values.items() if v == _current(st, k)}
        parsed.values = {k: v for k, v in parsed.values.items() if v != _current(st, k)}
    if parsed.action == "dong_y" and key == _CONFIRM and not parsed.values:
        return _save(conv)
    if parsed.action == "tam_dung":
        st["paused"] = True
        return _reply(_say(vi.HKD_PAUSED), [{"label": vi.HKD_RESUME_LABEL, "send": "__action:hkd_resume", "solid": True}])
    lead = ("", "")
    own = set(dict(_table(st)).get(_page(st)) or []) | (set(_member_slots(st)) if _page(st) == MEMBERS_PAGE else set())
    for k, v in parsed.values.items():
        _apply(st, k, v)
        if k == "chu_ho_la_ban" and v is True and not _dvcqg(st):
            continue
        lead = _join(lead, _noted_current(st, k, v))
        if k not in own:
            lead = _join(lead, _elsewhere(st, k))
    if isinstance(parsed, agents.Understood) and parsed.nganh_text and _page(st) != _NGANH_PAGE:
        # Công dân kể việc kinh doanh khi đang ở khối khác: agent ngành tra mã luôn, tới khối ngành chỉ hỏi phần còn lại.
        found = await _lookup(st, parsed.nganh_text, conv)
        lead = _join(lead, found if found[0] else _noted_nganh(st))
    # Bản DVCQG: trang một trang → mục của phần nào (kể cả phần trước) cũng điền ngay.
    actions = _fill_now(st, [k for k in parsed.values if k in own or _dvcqg(st)])
    if parsed.values.get("chu_ho_la_ban") is True and _page(st) == _OWNER_PAGE and not st.get("owner_copied"):
        return _copy_owner(conv, lead, actions)
    if (parsed.action == "khong_ro" and not parsed.values and _skippable(st, key)
            and fold(text).strip(" .!?") in _SKIP_WORDS):
        parsed.action = "bo_qua"  # dự phòng khi LLM không quyết được (dồn tải): câu trả lời CHỈ là "không có / bỏ qua"
    if parsed.action == "bo_qua" and key not in parsed.values and key != _CONFIRM:
        return _skip(conv, lead, actions)  # "không có email, vốn 50 triệu" → ghi vốn rồi bỏ qua email
    if key in parsed.bad_digits:
        digits = parsed.bad_digits[key]
        lead = _join(lead, _say(vi.HKD_DIGITS_WRONG, n=len(digits), digits=digits,
                                what=vi.HKD_DIGITS_WHAT[_spec(key)["kind"]]))
        # "Công dân đọc lại giúp tôi ạ" đã là lời hỏi lại đúng mục này — không nối thêm nguyên câu hỏi cũ.
        return _reply(lead, _chips(st, key), [*actions, _asking(st)])
    elif getattr(parsed, "asking_key", "") and (parsed.question and parsed.asking_key == key or key == _CONFIRM):
        # Chuyên môn thấy mục đang hỏi còn thiếu / mơ hồ: hỏi đúng phần đó (ô khác nghe được đã ghi ở trên). Ở bảng tóm
        # tắt mọi mục trong khối đều là mục công dân đang sửa; agent không đưa câu hỏi thì hỏi lại đúng mục đó thay vì
        # đọc lại cả bảng.
        ask = (parsed.question, parsed.question) if parsed.question else _join(_say(vi.HKD_UNCLEAR),
                                                                              _question(st, parsed.asking_key))
        return _reply(_join(lead, ask), _chips(st, key), [*actions, _asking(st)])
    elif not parsed.values and not (isinstance(parsed, agents.Understood) and parsed.nganh_text) and (
            parsed.action != "nhac_lai"):
        if same and parsed.action == "tra_loi":
            # Công dân nói lại đúng giá trị đã ghi (vd vừa đổi xong lại nhắc lại): đọc lại mục đó, không phải "chưa
            # nghe rõ".
            for k, v in same.items():
                lead = _join(lead, _noted_current(st, k, v))
        else:
            lead = _join(lead, _say(vi.HKD_UNCLEAR))
    return _ask_next(conv, lead, actions)


def _elsewhere(st: dict, key: str) -> tuple[str, str]:
    """Mục thuộc khối khác vừa được ghi: khối đã lưu → đánh dấu lưu lại sau khối đang làm; khối chưa tới → tới đó điền
    sẵn, không hỏi lại."""
    blocks = _blocks(st)
    page = next((p for p in blocks if key in dict(_table(st)).get(p, [])), "")
    if not page:
        return "", ""
    if _dvcqg(st):
        # Trang một trang: mục vừa ghi đã điền ngay (_fill_now) — phần trước không phải lưu lại; phần sau không hỏi lại.
        return ("", "") if blocks.index(page) < st["block"] else _say(vi.HKD_DV_NOTED_LATER, label=_label(page))
    if blocks.index(page) < st["block"]:
        dirty = st.setdefault("dirty", [])
        if page not in dirty:
            dirty.append(page)
        return _say(vi.HKD_EDIT_SAVED_BLOCK, label=_label(page))
    return _say(vi.HKD_NOTED_LATER, label=_label(page))


# ── Bắt đầu ──

async def _base_state(conv: dict, mode: str) -> dict:
    from app.channels.handfree.chat import pipeline_runner
    user = await pipeline_runner._load_owner_user(conv, None)
    from app.channels.handfree.chat import flow
    loc = conv.get("location") or {}
    force_self = bool((flow._business_defaults(conv) or {}).get("forceSelfSubmitter"))
    return {"mode": mode, "values": {}, "nganh": [], "chinh": "", "skipped": [], "members": [], "member": {},
            "force_self": force_self, "block": 0,
            "name_check_on": bool((conv.get("client_capabilities") or {}).get(NAME_CHECK_CAPABILITY)),
            "prepare_on": bool((conv.get("client_capabilities") or {}).get(PREPARE_CAPABILITY)),
            "submit_on": bool((conv.get("client_capabilities") or {}).get(SUBMIT_CAPABILITY)), "phase": "", "field": "", "skip_start_date": mapper.is_bac_ninh_phuong_lieu(user),
            "nganh_check_on": bool((conv.get("client_capabilities") or {}).get(NGANH_CHECK_CAPABILITY)),
            # Cách ghi ô mô tả dòng ngành theo địa bàn (mapper.line_detail_mode), như lượt điền Auto Fill.
            "line_detail": mapper.line_detail_mode(user),
            "loc": {"province": loc.get("province") or "", "ward": loc.get("ward") or ""}}


def _begin(conv: dict) -> None:
    conv["hkd_checked"] = True
    conv["state"] = "filling"
    conv["pipeline_status"] = "hkd_hoi"  # chặn nhánh điền cả 8 trang một lượt của luồng tờ khai
    conv["business_action_started"] = False


async def start_no_docs(conv: dict):
    """Công dân không có tờ khai/giấy tờ: đi từng khối, hỏi mọi ô (sau khi đã đồng ý xử lý dữ liệu)."""
    conv["hkd"] = await _base_state(conv, "khong_giay")
    conv["attach_plan"] = []
    if conv.get("procedure_key") == DVCQG_KEY:
        return _dv_listen(conv, _dv_start(conv))
    _begin(conv)
    return _go_block(conv, 0, _say(vi.HKD_START))


def _dv_start(conv: dict):
    """Bản Cổng DVC quốc gia: đang đứng ở trang nộp (thẻ đồng ý chỉ hiện khi đã tới form) → hỏi người nộp trước. Tỉnh /
    phường trụ sở cổng khoá theo cơ quan đã chọn → ghi sẵn, mục trụ sở chỉ còn hỏi số nhà, đường."""
    st = conv["hkd"]
    st["dvcqg"] = True
    ctx = {k: str(v or "").strip()[:100] for k, v in (conv.get("form_context") or {}).items()
           if k in ("applicantFullname", "applicantIdentityNumber")}
    st["form_context"] = ctx  # mốc tài khoản: mapper cảnh báo khi lựa chọn người nộp lệch tài khoản
    st["account_name"] = ctx.get("applicantFullname") or ""
    loc = st.get("loc") or {}
    if loc.get("province") and loc.get("ward"):
        st["values"]["dia_chi_kd"] = {"tinh": loc["province"], "xa": loc["ward"]}
    _begin(conv)
    return _go_block(conv, 0, _say(vi.HKD_DV_START))


async def start_review(conv: dict):
    """Pipeline đọc giấy tờ xong: điền luôn mọi khối theo giấy, rồi mời bổ sung các ô còn thiếu (từng khối)."""
    base = {f.get("name"): f.get("value") for f in conv.get("business_facts") or [] if f.get("name")}
    st = await _base_state(conv, "bo_sung")
    st["base"] = base
    st["owner_from_docs"] = bool(base.get("ChuHo_HoTen") and base.get("ChuHo_SoDinhDanh"))
    for key, names in _FROM_DOCS.items():
        found = next((base.get(n) for n in names if _has(base.get(n))), None)
        if found is None:
            continue
        if _SLOTS[key]["kind"] == "address" and isinstance(found, dict) and _addr_part(found):
            continue  # địa chỉ trên giấy thiếu xã / số nhà → vòng bổ sung hỏi lại từ tỉnh (cổng hay để sẵn tỉnh tài khoản)
        st["values"][key] = "__docs__"
    # Lượt điền theo giấy đã chọn ô địa chỉ nhận thông báo thuế (mapper: "Giống trụ sở" khi giấy không ghi riêng mà
    # có trụ sở, "Địa chỉ khác" khi giấy ghi riêng) → không hỏi lại. Giấy không có cả hai → mapper bỏ trống → hỏi.
    tax, head_office = base.get("Thue_DiaChiNhanThongBao"), base.get("TruSo_DiaChi")
    if mapper._has_addr(tax) or mapper._same_address(tax, head_office):
        st["values"]["dia_chi_thue"] = "__docs__"
    rows = [r for r in base.get("NganhNghe_DanhSach") or [] if isinstance(r, dict)]
    coded = [r for r in rows if mapper._clean_business_code(r.get("ma")) in nganh_nghe.catalog()]
    conv["hkd"] = st
    _begin(conv)
    st["nganh_done"] = True  # tờ khai là nguồn danh sách ngành — không hỏi "còn ngành nào khác"
    if coded:
        st["from_docs_codes"] = True
    elif rows:
        await _lookup(st, "; ".join(str(r.get("ten") or "") for r in rows if r.get("ten")))
    return _fill_all(conv)


# ── Lượt hội thoại ──

def _dv_listen(conv: dict, r):
    """Bản DVCQG: câu hỏi đang chờ công dân trả lời (có lệnh trỏ ô) → đọc xong tự mở mic một lượt (listen_after_tts),
    kể cả khi không bật Rảnh tay — như câu hỏi bổ sung ô của luồng một trang. Bản HkdOnline giữ như cũ."""
    st = conv.get("hkd") or {}
    if r is None or not _dvcqg(st) or st.get("phase") != "ask" or st.get("paused"):
        return r
    types = [a.get("type") for a in r.actions or []]
    if "hkd_focus" in types and "listen_after_tts" not in types:
        r.actions = [*r.actions, {"type": "listen_after_tts"}]
    return r


async def handle(conv: dict, proc: dict | None, intent: Intent):
    """Lệnh / câu trả lời / sự kiện trang của luồng đi từng khối. None = không thuộc luồng này."""
    r = await _handle(conv, proc, intent)
    if (conv.get("hkd") or {}).pop("dv_record", False):
        await _dv_record(conv)  # bản DVCQG vừa hỏi xong (lệnh điền cả tờ khai nằm trong r)
    return _dv_listen(conv, r)


async def _handle(conv: dict, proc: dict | None, intent: Intent):
    if not active(conv, proc):
        return None
    st = conv.get("hkd")
    if st and _dvcqg(st) and st.get("phase") not in ("ask", "nganh_check"):
        # Bản DVCQG sau vòng hỏi: luồng trang một trang lo tiếp (điền, bổ sung ô, nộp); chỉ giữ vài lệnh riêng.
        return _dv_after(conv, intent)
    if intent.kind == "action" and intent.value == "hkd_docx":
        # Sau khi lưu đủ khối (kể cả khi hội thoại đã xong) — tải bao nhiêu lần cũng được.
        return _docx_reply(conv) if st and _docx_on(conv) else _reply(("", ""))
    if intent.kind == "action" and intent.value == "hkd_attach_docs":
        return _start_attach_docs(conv) if st and _attach_docs_on(conv) else _reply(("", ""))
    if intent.kind == "action" and intent.value == "hkd_refill":
        return _refill(conv) if st and _redo_on(conv) else _reply(("", ""))
    if (intent.kind == "action" and intent.value == "add_documents" and st and _redo_on(conv)
            and st.get("phase") != "done"):
        from app.channels.handfree.chat import flow
        return await flow._start_documents_adjustment(conv, "business")  # pha done: flow._handle_done lo như cũ
    if (intent.kind == "event" and intent.value == "business_ready" and st and st.get("phase") == "attach_wait"
            and conv.get("pipeline_status") == "hkd_attach_ready"):
        return _on_attach_ready(conv)
    if intent.kind == "action" and intent.value == "hkd_no_docs":
        if st or not NO_DOCS_ENABLED or not (conv.get("consent") or {}).get("accepted"):
            return None
        return await start_no_docs(conv)
    if not st or st.get("phase") in ("", "done"):
        return None
    phase = st["phase"]
    # Sự kiện trang: chỉ luồng này điều khiển — không để nhánh tờ khai phát lệnh điền cả 8 trang.
    account = str(intent.payload.get("accountName") or "").strip()[:100] if intent.kind == "event" else ""
    if account:
        st["account_name"] = account  # tên người đăng nhập (góc trên cổng) — để hỏi "chủ hộ có phải là … không"
    if intent.kind == "event" and intent.value in ("page_status", "hkd_arrived"):
        result = intent.payload.get("businessResult")
        # Extension giữ kết quả lần chạy gần nhất ~30 phút và gửi kèm mọi page_status → chỉ nhận kết quả sinh SAU lúc
        # bắt đầu lưu khối này, không thì khối mới bị coi là đã lưu theo kết quả của khối trước.
        if (phase == "saving" and isinstance(result, dict) and result
                and float(result.get("createdAt") or 0) / 1000 >= float(st.get("saving_at") or 0) - 1):
            return await _on_report(conv, result)
        if _waited_too_long(st) and st.get("stuck_said") != _wait_start(st):
            return _wait_reply(st)
        if phase == "open":
            if intent.value == "hkd_arrived":
                if intent.payload.get("page") != _page(st):
                    return _reply(("", ""))
                if intent.payload.get("missing") is True:
                    if _page(st) == AUTH_PAGE:
                        return _go_block(conv, st["block"] + 1)  # không có khối ủy quyền = chủ hộ tự nộp
                    # Khối khác vắng trong menu là bất thường (vd khối thành viên khi lưu chủ hộ chưa nhận) → nhờ bấm tay.
                    st["open_failed_said"] = True
                    return _reply(_say(vi.HKD_BLOCK_OPEN_FAILED, label=_label(_page(st))), actions=[_asking(st)])
                return _arrive(conv)
            return _on_page(conv, str(intent.payload.get("businessPageKey") or ""))
        return _reply(("", ""))
    if intent.kind == "event" and intent.value == "hkd_submit_failed":
        if phase != "submitting":
            return _reply(("", ""))
        st["phase"] = "ready_submit"
        return _reply(_say(vi.HKD_SUBMIT_FAILED), [_submit_chip()])
    if intent.kind == "event" and intent.value == "hkd_prepared":
        if phase != "prepare":
            return _reply(("", ""))
        return await _on_prepared(conv, intent.payload)
    if intent.kind == "event" and intent.value == "hkd_name_checked":
        if phase != "check_name":
            return _reply(("", ""))
        return _on_name_checked(conv, intent.payload)
    if intent.kind == "event" and intent.value == "hkd_filled":
        # Bản DVCQG: extension báo kết quả điền bảng ngành (lượt khác / báo trùng thì bỏ qua).
        return _dv_on_filled(conv, intent.payload or {}) if phase == "nganh_check" else _reply(("", ""))
    if intent.kind == "event" and intent.value == "hkd_copied":
        if phase != "copy" or intent.payload.get("page") != _page(st):
            return _reply(("", ""))
        if _page(st) == _OWNER_PAGE:
            return _on_owner_copied(conv, intent.payload)
        return _on_copied(conv, intent.payload)
    if intent.kind == "action" and intent.value == "business_report":
        if phase != "saving":
            return _reply(("", ""))  # báo trùng (watcher + sidebar) của khối đã chuyển
        return await _on_report(conv, intent.payload)
    if intent.kind != "action" or intent.value not in _ACTIONS:
        return None
    if phase == "check_name" and intent.value in ("hkd_answer", "hkd_skip", "hkd_value"):
        # Kết quả kiểm trùng tên có thể không bao giờ về (API cổng treo, trang tải lại giữa chừng) → công dân đã nói /
        # bấm thì thôi chờ: coi tên đó là chưa kiểm được, câu vừa nói áp cho chính mục tên đó (sửa lại / bỏ qua).
        slot = _name_to_check(st)
        if not slot:
            st["phase"] = "ask"
            return _ask_next(conv)
        st.setdefault("name_check", {})[slot] = {"name": _name_value(st, slot), "count": 0, "names": [], "exact": 0}
        if st.get("fill_all_check"):
            return _after_fill_name_checked(conv, slot, _say(vi.HKD_NAME_CHECK_FAILED))
        st.update(phase="ask", field=slot)
        phase = "ask"
    if intent.value == "hkd_retry":
        return _retry(conv) if _wait_kind(st) and _waited_too_long(st) else _reply(("", ""))
    if _wait_kind(st) and intent.value in ("hkd_answer", "hkd_value", "hkd_skip", "hkd_save", "hkd_fill_block",
                                            "hkd_pick", "hkd_resume"):
        return _wait_reply(st)
    if intent.value == "hkd_prepare":
        if phase not in ("ready_prepare", "prepare_failed") and not (phase == "offer" and st.get("prepare_on")):
            return _reply(("", ""))
        st.update(phase="prepare", prepare_at=time.time())
        return _reply(_say(vi.HKD_PREPARING), actions=[{"type": "hkd_prepare"}])
    if intent.value == "hkd_submit":
        if phase != "ready_submit":
            return _reply(("", ""))
        # Bấm nút = lệnh nộp; chọn bằng lời thì flow hỏi xác nhận trước (SUBMIT_SEND nằm trong _VOICE_CONFIRM_SENDS).
        st["phase"] = "submitting"
        return _reply(_say(vi.HKD_SUBMITTING), actions=[{"type": "hkd_submit"}])
    if intent.value == "hkd_fill_missing":
        if phase != "offer":
            return _reply(("", ""))
        st["only_missing"] = True
        return _go_block(conv, 0)
    if intent.value == "hkd_resume":
        st["paused"] = False
        return _ask_next(conv)
    if intent.value == "hkd_save":
        if phase != "confirm":
            return _reply(("", ""))
        if _page(st) in _LIST_PAGES and st.get("list_filled"):
            # Khối danh sách: dòng đã được máy điền thêm (cổng lưu từng dòng) → xác nhận xong là sang khối kế.
            return _go_block(conv, st["block"] + 1, _say(vi.HKD_BLOCK_SAVED, label=_label(_page(st))))
        return _save(conv)
    if intent.value == "hkd_fill_block":
        return _save(conv) if phase == "confirm_list" else _reply(("", ""))
    if phase not in ("ask", "confirm", "confirm_list"):
        return _reply(("", ""))
    if intent.value == "hkd_skip":
        return _skip(conv)
    if intent.value == "hkd_value" and st["field"] == "nganh_them":
        st.pop("nganh_thay", None)
        if intent.payload.get("v") is False:
            st["nganh_done"] = True
        return _ask_next(conv)
    if intent.value == "hkd_value":
        key = st["field"]
        if key == _CONFIRM and intent.payload.get("k") in (dict(_table(st)).get(_page(st)) or []):
            key = intent.payload["k"]  # nút chọn nhanh khi sửa một mục từ bảng tóm tắt
        spec = _spec(key)
        value, _ = hoi_dap.check(spec["kind"], intent.payload.get("v"), "", False, bool(spec.get("same"))) \
            if spec else (None, "")
        if value is None:
            return _ask_next(conv)
        _apply(st, key, value)
        if key == "chu_ho_la_ban" and value is True and not st.get("owner_copied") and not _dvcqg(st):
            return _copy_owner(conv, ("", ""), _fill_now(st, [key]))
        return _ask_next(conv, _noted_current(st, key, value), _fill_now(st, [key]))
    if intent.value == "hkd_pick":
        chinh = str(intent.payload.get("chinh") or "")
        if chinh:
            st["chinh"] = chinh
            return _ask_next(conv, _noted_nganh(st))
        try:
            row = st["nganh"][int(intent.payload.get("row"))]
        except (TypeError, ValueError, IndexError):
            return _ask_next(conv)
        if intent.payload.get("drop") is True and not row.get("ma"):
            st["nganh"].remove(row)
        else:
            ma = str(intent.payload.get("ma") or "")
            if ma in row.get("ma") or []:
                row.update({"ma": [ma], "chac": True})
        return _ask_next(conv, _noted_nganh(st))
    text = str(intent.payload.get("text") or "").strip()
    if not text:
        return _ask_next(conv)
    return await _answer(conv, text)
