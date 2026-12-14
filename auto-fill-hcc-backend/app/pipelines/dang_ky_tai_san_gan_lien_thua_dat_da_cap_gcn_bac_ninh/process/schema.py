"""Compact schema cho "[Bắc Ninh] Đăng ký tài sản gắn liền với thửa đất đã được cấp Giấy chứng nhận" (1.115474).

LLM chỉ trả FACT nguồn từ CCCD + Đơn đăng ký biến động Mẫu số 18. UI field điền vào e-form 2881 do `mapper.enrich`
suy ra tất định theo file mapping Excel 14/12/2026.

Ô đơn khớp CLASS eform-element-<Key> (trùng bộ khoá Mẫu 18 của 1.115460 / 1.115465); nơi / ngày khai khớp NAME
element_<id> của eform 2881; ô người nhận khớp NAME (id DOM _org_bn_hoso_noptructuyen_<name>). Khối ủy quyền dùng chung
schema của 1.115460 (``FIELDS_UYQUYEN``).
"""

from app.pipelines.dang_ky_bien_dong_doi_ten_nguoi_su_dung_dat_bac_ninh.process.schema import (  # noqa: F401
    ALLOWED_UYQUYEN,
    COMPACT_COMP_UYQUYEN,
    FIELDS_UYQUYEN,
)

FIELDS: list[dict] = [
    # CCCD của người đứng đơn (người sử dụng đất, chủ sở hữu tài sản).
    {"name": "Cccd_HoTen", "desc": "Họ và tên người đứng Đơn (mục I, dòng '- Tên') theo CCCD của chính người đó; không "
        "có CCCD thì theo Đơn. Chỉ họ tên, không kèm Ông/Bà, năm sinh."},
    {"name": "Cccd_NamSinh", "desc": "Năm sinh (4 chữ số) của người đứng Đơn: ngày sinh trên CCCD, hoặc 'sinh năm …' "
        "trên Đơn / Giấy chứng nhận."},
    {"name": "Cccd_SoDinhDanh", "desc": "Số định danh / CCCD của người đứng Đơn (CCCD, hoặc dòng 'Giấy tờ nhân thân/pháp "
        "nhân' của Đơn). Chỉ chữ số."},
    {"name": "Cccd_NgayCap", "desc": "Ngày cấp CCCD của người đứng Đơn (mặt sau CCCD hoặc câu 'cấp ngày …' trên Đơn), "
        "dd/mm/yyyy."},
    {"name": "Cccd_NoiCap",
     "desc": 'Nơi cấp CCCD. "CỤC TRƯỞNG CỤC CẢNH SÁT..." → "Cục Cảnh sát quản lý hành chính về trật tự xã hội"; thẻ '
             'CĂN CƯỚC mới ghi "BỘ CÔNG AN" → "Bộ Công an".'},

    # Đơn đăng ký biến động Mẫu số 18 — mục I.
    {"name": "Don_KinhGui",
     "desc": 'Cơ quan ghi ở dòng "Kính gửi:" đầu Đơn, NGUYÊN VĂN cả dòng nối tiếp (vd "Chi nhánh Văn phòng đăng ký đất '
             'đai liên phường X - Văn phòng Đăng ký đất đai Bắc Ninh"). Bỏ ký hiệu chú thích "(1)".'},
    {"name": "Don_Ten",
     "desc": 'Dòng "- Tên" mục I của Đơn, NGUYÊN VĂN sau dấu hai chấm (vd "NGUYỄN VĂN AN, sinh năm 1980"). Bỏ chú '
             'thích "(2)".'},
    {"name": "Don_GiayToNhanThan",
     "desc": 'Dòng "- Giấy tờ nhân thân/pháp nhân" của Đơn, NGUYÊN VĂN (vd "Thẻ căn cước số … do … cấp ngày …"), nối '
             "các dòng bị ngắt thành một dòng."},
    {"name": "Don_DiaChi",
     "desc": "Địa chỉ người đứng Đơn — CHUỖI MỘT DÒNG (string), chép NGUYÊN VĂN dòng '- Địa chỉ' của Đơn, GIỮ cả phần "
             "'(nay là …)'. KHÔNG trả object, KHÔNG bỏ phường/xã."},
    {"name": "Don_MaSoThue", "desc": "Mã số thuế ghi trên Đơn (dòng 'Mã số thuế (nếu có)'). Chỉ chữ số. Trống → bỏ."},
    {"name": "Don_DienThoai", "desc": "Số điện thoại trên Đơn (dòng 'Điện thoại liên hệ'). Chỉ chữ số; trống → bỏ."},
    {"name": "Don_Email", "desc": "Hộp thư điện tử trên Đơn. Trống → bỏ."},

    # Mục II–V.
    {"name": "Don_NoiDungBienDong",
     "desc": 'Mục "II. Nội dung biến động" của Đơn, NGUYÊN VĂN ĐỦ mọi gạch đầu dòng, mỗi gạch đầu dòng MỘT dòng (nối '
             'bằng "\\n"); dòng bị ngắt giữa câu thì nối liền. CHỈ lấy từ Đơn. Trống → bỏ.'},
    {"name": "Don_MienGiam",
     "desc": 'Mục "III. Thông tin về đối tượng được miễn, giảm nghĩa vụ tài chính" của Đơn, NGUYÊN VĂN (vd "Không.").'
             " Trống → bỏ."},
    {"name": "Don_GiayTo2",
     "desc": 'Giấy tờ nộp kèm "(2) …" ở mục IV của Đơn, NGUYÊN VĂN (không kèm số "(2)"). KHÔNG lấy dòng "(1) Giấy chứng '
             'nhận đã cấp". Trống → bỏ.'},
    {"name": "Don_GiayTo3", "desc": 'Giấy tờ nộp kèm "(3) …" ở mục IV của Đơn, NGUYÊN VĂN (không kèm số "(3)"). Trống '
        "→ bỏ."},
    {"name": "Don_GiayToThem",
     "desc": 'MẢNG các giấy tờ nộp kèm "(4) …", "(5) …"… tiếp theo ở mục IV của Đơn, đúng thứ tự, mỗi phần tử NGUYÊN VĂN '
             'một mục (không kèm số thứ tự). Đơn chỉ tới (3) → bỏ.'},
    {"name": "Don_ThanhVienHo", "desc": 'Mục V "(1) Thành viên hộ gia đình" của Đơn, NGUYÊN VĂN. Trống → bỏ.'},
    {"name": "Don_TranhChap", "desc": 'Mục V "(2) Tình trạng tranh chấp đất đai" của Đơn, NGUYÊN VĂN. Trống → bỏ.'},
    {"name": "Don_RanhGioi",
     "desc": 'Mục V "(3) Sự thay đổi ranh giới so với ranh giới được cấp Giấy chứng nhận" của Đơn, NGUYÊN VĂN. Trống → '
             "bỏ."},
    {"name": "Don_NoiKhai", "desc": 'Địa danh trước ", ngày … tháng … năm …" ở chỗ ký của Đơn (trên chữ "Người viết '
        'đơn"). Chỉ có dấu chấm → bỏ.'},
    {"name": "Don_NgayKhai", "desc": 'Ngày ký Đơn ở dòng ", ngày … tháng … năm …" trên chữ "Người viết đơn", dd/mm/yyyy.'
        " Thiếu ngày / tháng / năm → bỏ."},
]

ALLOWED = {f["name"] for f in FIELDS}
ALIASES: dict[str, list[str]] = {}

COMPACT_COMP_BY_NAME = {name: "x-input" for name in ALLOWED}
for _name in ("Cccd_NgayCap", "Don_NgayKhai"):
    COMPACT_COMP_BY_NAME[_name] = "x-date"

# ---- UI thân đơn Mẫu 18 — khớp CLASS eform-element-<Key> (mapping Excel 14/12/2026, eform 2881) ----
K_KINHGUI = "KinhGui"  # element_77754
K_TEN = "Ten2"  # element_77756
K_GIAYTO = "GiayToNhanThanphapNhan"  # element_77757
K_DIACHI = "DiaChi"  # element_77758
K_MST = "MaSoThueNeuCo"  # element_77759
K_DIENTHOAI = "DienThoaiLienHeNeuCo"  # element_77760
K_EMAIL = "HopThuDienTuNeuCo"  # element_77761
K_NOIDUNG = "IINoiDungBienDong3"  # element_77752 (textarea)
K_MIENGIAM = "IIIThongTinVeDoiTuongDuocMienGiamNghiaVuTaiChinhVe"  # element_77763
# Mục IV: eForm chỉ có ô (2) và (3) (class "2" / "3"); dòng (1) là nhãn tĩnh. Đơn có (4) trở đi → gộp vào ô (3).
K_GIAYTO2 = "2"  # element_77749
K_GIAYTO3 = "3"  # element_77748
K_THANHVIENHO = "1ThanhVienHoGiaDinh5"  # element_77746
K_TRANHCHAP = "2TinhTrangTranhChapDatDai"  # element_77745
K_RANHGIOI = "3SuThayDoiRanhGioiSoVoiRanhGioiDuocCapGiayChungNha"  # element_77744
# Nơi / ngày khai của người viết đơn: class NoiKhaiHoSo / NgayKhaiHoSo TRÙNG ô phần UBND cấp xã xác nhận → khớp NAME.
# Không phát: element_77765 (hiện trạng sử dụng đất), element_77767 / 77768 (nơi / ngày của khối UBND xác nhận).
E_NOI_KHAI = "element_77741"
E_NGAY_KHAI = "element_77742"

# ---- Người nhận kết quả (khớp NAME; mapping để dự phòng khối nkqChuHoSo) ----
N_HOTEN = "nhanTaiNhahoTen"
N_CCCD = "nhanTaiNhasoCCCD"
N_SDT = "nhanTaiNhasoDienThoai"
N_EMAIL = "nhanTaiNhaemail"
N_DIACHI = "nhanTaiNhadiaChi"

UI_COMP_BY_NAME = {
    K_KINHGUI: "bn-input",
    K_TEN: "bn-input",
    K_GIAYTO: "bn-input",
    K_DIACHI: "bn-input",
    K_MST: "bn-input",
    K_DIENTHOAI: "bn-input",
    K_EMAIL: "bn-input",
    K_NOIDUNG: "bn-textarea",
    K_MIENGIAM: "bn-input",
    K_GIAYTO2: "bn-input",
    K_GIAYTO3: "bn-input",
    K_THANHVIENHO: "bn-input",
    K_TRANHCHAP: "bn-input",
    K_RANHGIOI: "bn-input",
    E_NOI_KHAI: "bn-input",
    E_NGAY_KHAI: "bn-input",
    N_HOTEN: "bn-input",
    N_CCCD: "bn-input",
    N_SDT: "bn-input",
    N_EMAIL: "bn-input",
    N_DIACHI: "bn-input",
}
