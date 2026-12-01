"""Compact schema cho "Cấp Giấy phép kinh doanh vận tải bằng xe ô tô, bằng xe bốn bánh có gắn động cơ" (1.000703) —
cổng DVC Bộ Xây dựng (Form.io). LLM chỉ trả FACT nguồn; ``mapper.enrich`` suy ra tất định các ô data[...].

- DaiDien_*     : NGƯỜI ĐẠI DIỆN THEO PHÁP LUẬT của đơn vị (chủ hộ / giám đốc ký Giấy đề nghị) — Phần I khi tự nộp
                  hoặc bật "Lấy người nộp theo tờ khai", tờ khai mục 7 + chữ ký.
- NguoiNop_*    : NGƯỜI NỘP = tài khoản đăng nhập, CHỈ từ thẻ CCCD khớp tài khoản (nộp thay).
- DonVi_*       : ĐƠN VỊ KINH DOANH VẬN TẢI (panel doanh nghiệp + tờ khai mục 1–4), GCNDK_* mục 5.
- DieuHanh      : MẢNG người trực tiếp điều hành hoạt động vận tải (tờ khai mục 6.1 / 6.2).
- DeNghi_*      : đầu Giấy đề nghị + loại hình đề nghị cấp (tờ khai mục 9) + lý do cấp.

Field-key UI lấy nguyên từ DOM thật trong file mapping (sheet "GPKD vận tải - Bộ Xây dựng").
"""

_ID_NOTE = ("CCCD gắn chip ký 'CỤC TRƯỞNG CỤC CẢNH SÁT QUẢN LÝ HÀNH CHÍNH VỀ TRẬT TỰ XÃ HỘI' → 'Cục Cảnh sát quản lý hành "
            "chính về trật tự xã hội'; thẻ căn cước mới ghi 'BỘ CÔNG AN' → 'Bộ Công an'")

FIELDS: list[dict] = [
    # --- Người đại diện theo pháp luật ---
    {"name": "DaiDien_HoTen", "desc": "Họ tên NGƯỜI ĐẠI DIỆN THEO PHÁP LUẬT của đơn vị: Giấy đề nghị mục 'Người đại diện "
     "theo pháp luật: Ông/Bà …' (mục 6 mẫu hộ kinh doanh / mục 7 mẫu Phụ lục I), tên dưới chữ ký 'ĐẠI DIỆN ĐƠN VỊ'. Theo "
     "CCCD của đúng người nếu có (IN HOA như thẻ). Bỏ 'Ông/Bà', bỏ chức vụ."},
    {"name": "DaiDien_NgaySinh", "desc": "Ngày sinh đầy đủ của người đại diện, dd/mm/yyyy: CCCD → QĐ giao nhiệm vụ ('Sinh "
     "ngày: …') khi người điều hành là chính người đại diện. Chỉ có 'năm sinh' → bỏ field."},
    {"name": "DaiDien_GioiTinh", "desc": 'Giới tính người đại diện: "Nam"/"Nữ" theo CCCD, rồi danh xưng "Ông/Bà".'},
    {"name": "DaiDien_SoDinhDanh", "desc": "Số CCCD / số định danh cá nhân 12 số của người đại diện: CCCD → Giấy đề nghị "
     "('Căn cước công dân: …', 'số định danh cá nhân: …') → QĐ giao nhiệm vụ. Chỉ chữ số. KHÔNG lấy mã số thuế / mã số hộ "
     "kinh doanh."},
    {"name": "DaiDien_NgayCap", "desc": "Ngày cấp CCCD của người đại diện, dd/mm/yyyy: mặt sau CCCD → cụm '… cấp ngày …' "
     "ngay sau số CCCD trên Giấy đề nghị. KHÔNG lấy ngày cấp GCN đăng ký kinh doanh."},
    {"name": "DaiDien_NoiCap", "desc": f"Cơ quan cấp CCCD của người đại diện, cùng số và ngày cấp. {_ID_NOTE}."},
    {"name": "DaiDien_DiaChi", "desc": "Nơi THƯỜNG TRÚ của người đại diện theo CCCD, object {quocGia,tinh,xa,chiTietDuoiXa} "
     "theo địa danh HIỆN HÀNH (CCCD cấp trước 07/2025 ghi xã/huyện cũ → đổi sang xã/phường mới). Không có CCCD → bỏ."},
    {"name": "DaiDien_DienThoai", "desc": "Số điện thoại của CHÍNH người đại diện nếu giấy tờ ghi riêng cho người đó. Số điện "
     "thoại của đơn vị đã ở DonVi_DienThoai → không chép lại."},
    {"name": "DaiDien_Email", "desc": "Email của chính người đại diện nếu có."},
    # --- Người nộp (tài khoản đăng nhập) ---
    {"name": "NguoiNop_HoTen", "desc": "Họ và tên in trên thẻ CCCD của NGƯỜI NỘP (xem nguoi_nop_context) — không có thẻ thì "
     "bỏ. Người nộp chính là người đại diện thì vẫn trích (trùng DaiDien_*)."},
    {"name": "NguoiNop_SoDinhDanh", "desc": "Số định danh 12 số trên CHÍNH thẻ CCCD người nộp."},
    {"name": "NguoiNop_NgaySinh", "desc": "Ngày sinh trên thẻ CCCD người nộp, dd/mm/yyyy."},
    {"name": "NguoiNop_GioiTinh", "desc": 'Giới tính trên thẻ CCCD người nộp: "Nam"/"Nữ".'},
    {"name": "NguoiNop_NgayCap", "desc": "Ngày cấp CHÍNH thẻ CCCD người nộp, dd/mm/yyyy. KHÔNG lấy ngày hết hạn."},
    {"name": "NguoiNop_NoiCap", "desc": f"Cơ quan cấp thẻ CCCD người nộp. {_ID_NOTE}."},
    {"name": "NguoiNop_DiaChi", "desc": "Nơi thường trú trên thẻ CCCD người nộp, object {quocGia,tinh,xa,chiTietDuoiXa}."},
    {"name": "NguoiNop_DienThoai", "desc": "Số điện thoại của NGƯỜI NỘP nếu hồ sơ ghi cạnh đúng tên người đó."},
    # --- Đơn vị kinh doanh vận tải ---
    {"name": "DonVi_Ten", "desc": "Tên ĐẦY ĐỦ của ĐƠN VỊ KINH DOANH VẬN TẢI: Giấy đề nghị '1. Tên đơn vị kinh doanh vận tải' "
     "→ GCN đăng ký doanh nghiệp / hộ kinh doanh → con dấu. Giữ chữ HOA như giấy."},
    {"name": "DonVi_LoaiHinh", "desc": 'Loại hình đơn vị — MỘT trong: "Hợp tác xã", "Công ty Cổ phần, TNHH, TNHH MTV", '
     '"Doanh nghiệp tư nhân", "Hộ kinh doanh", "Công ty liên doanh", "Doanh nghiệp nhà nước". Suy từ tên đơn vị / GCN '
     'đăng ký ("HỘ KINH DOANH …" → "Hộ kinh doanh").'},
    {"name": "DonVi_MaSoThue", "desc": "Mã số doanh nghiệp / mã số HTX / mã số hộ kinh doanh / mã số thuế của đơn vị (Giấy "
     "đề nghị mục 'Giấy chứng nhận đăng ký …', 'Mã số thuế', GCN đăng ký). Chỉ chữ số (và '-' mã chi nhánh)."},
    {"name": "DonVi_TenQuocTe", "desc": "Tên giao dịch quốc tế của đơn vị. Giấy ghi 'Không' / để trống → bỏ field."},
    {"name": "DonVi_DiaChi", "desc": "Địa chỉ TRỤ SỞ đơn vị, object {quocGia,tinh,xa,chiTietDuoiXa}: Giấy đề nghị 'Địa chỉ "
     "trụ sở' → GCN đăng ký. tinh='Tỉnh/Thành phố …', xa='Phường/Xã …', chiTietDuoiXa = số nhà / tổ / thôn (KHÔNG kèm "
     "phường/xã/tỉnh)."},
    {"name": "DonVi_DienThoai", "desc": "Số điện thoại của đơn vị: Giấy đề nghị 'Số điện thoại (Fax)'. Chỉ chữ số. Nhiều số "
     "→ số ĐẦU TIÊN."},
    {"name": "DonVi_Email", "desc": "Email của đơn vị nếu giấy ghi rõ 'Email' / 'Thư điện tử'."},
    {"name": "DonVi_Fax", "desc": "Số fax của đơn vị. Giấy ghi 'Fax: không' → bỏ field."},
    {"name": "GCNDK_SoGiay", "desc": "Số Giấy chứng nhận đăng ký doanh nghiệp / HTX / hộ kinh doanh (Giấy đề nghị mục 5 "
     "'Giấy chứng nhận đăng ký … số / mã số …', GCN đăng ký). Chỉ chữ số."},
    {"name": "GCNDK_CoQuanCap", "desc": "Cơ quan cấp GCN đăng ký (vd 'Phòng Kinh tế, Hạ tầng và Đô thị - UBND phường A', "
     "'Phòng Đăng ký kinh doanh - Sở Tài chính tỉnh B'). Chép nguyên văn."},
    {"name": "GCNDK_NgayCap", "desc": "Ngày đăng ký LẦN ĐẦU / ngày cấp GCN đăng ký, dd/mm/yyyy ('cấp ngày 15 tháng 10 năm "
     "2026' → '15/10/2026')."},
    # --- Người điều hành ---
    {"name": "DieuHanh", "desc": "MẢNG người TRỰC TIẾP ĐIỀU HÀNH hoạt động vận tải (tối đa 2), theo thứ tự Giấy đề nghị mục "
     "'Người điều hành hoạt động vận tải' / QĐ giao nhiệm vụ. Mỗi người một object, bỏ khoá không có: \"hoTen\" (IN HOA "
     "như CCCD/QĐ, bỏ Ông/Bà), \"ngaySinh\" (dd/mm/yyyy, QĐ 'Sinh ngày' / CCCD), \"gioiTinh\" (Nam/Nữ), \"soDinhDanh\" "
     "(12 số), \"ngayCap\" / \"noiCap\" (CCCD của người đó, chỉ khi giấy ghi), \"trinhDo\" (MỘT trong: Phổ thông, Sơ "
     "cấp, Trung cấp, Cao đẳng, Đại học, Thạc sĩ, Tiến sĩ — 'tốt nghiệp THPT', 'Phổ thông' → 'Phổ thông'), "
     "\"chuyenMon\" (chuyên ngành đào tạo nguyên văn, 'Không' giữ 'Không'), \"ngayBatDau\" (ngày bắt đầu điều hành = "
     "ngày ký QĐ giao nhiệm vụ, dd/mm/yyyy). Vd [{\"hoTen\":\"LÊ VĂN AN\",\"ngaySinh\":\"01/02/1980\",\"gioiTinh\":"
     "\"Nam\",\"soDinhDanh\":\"012345678901\",\"trinhDo\":\"Phổ thông\",\"chuyenMon\":\"Không\",\"ngayBatDau\":"
     "\"20/11/2026\"}]."},
    # --- Giấy đề nghị ---
    {"name": "DeNghi_SoVanBan", "desc": "Số văn bản của GIẤY ĐỀ NGHỊ — dòng 'Số: …' dưới tên đơn vị (vd '01/GĐN'). Chép "
     "NGUYÊN VĂN. KHÔNG lấy số của QĐ thành lập / QĐ giao nhiệm vụ."},
    {"name": "DeNghi_DiaDanh", "desc": "Địa danh dòng '<Địa danh>, ngày … tháng … năm …' của Giấy đề nghị — chỉ TÊN TỈNH/"
     "THÀNH PHỐ (vd 'Lào Cai')."},
    {"name": "DeNghi_NgayLap", "desc": "Ngày lập Giấy đề nghị, dd/mm/yyyy."},
    {"name": "DeNghi_KinhGui", "desc": "Dòng 'Kính gửi' của Giấy đề nghị (vd 'Sở Xây dựng tỉnh Lào Cai'). Chép nguyên văn."},
    {"name": "DeNghi_LoaiHinh", "desc": "Các loại hình vận tải đề nghị cấp phép (Giấy đề nghị mục 'Đề nghị cấp phép kinh "
     "doanh các loại hình vận tải'), chép nguyên văn, nhiều loại thì nối bằng '; ' (vd 'Kinh doanh vận tải hàng hóa "
     "bằng xe ô tô')."},
    {"name": "DeNghi_LoaiDeNghi", "desc": '"cap_moi" khi tiêu đề / nội dung là đề nghị CẤP Giấy phép lần đầu; "cap_lai" khi '
     'đề nghị CẤP LẠI (giấy phép hết hạn, bị thu hồi, thay đổi nội dung, bổ sung loại hình). Không rõ → bỏ.'},
]

ALLOWED = {f["name"] for f in FIELDS}
ALIASES: dict[str, list[str]] = {}
COMPACT_COMP_BY_NAME = {name: "x-input" for name in ALLOWED}
for _n in ("DaiDien_NgaySinh", "DaiDien_NgayCap", "NguoiNop_NgaySinh", "NguoiNop_NgayCap", "GCNDK_NgayCap",
           "DeNghi_NgayLap"):
    COMPACT_COMP_BY_NAME[_n] = "x-date"
for _n in ("DaiDien_DiaChi", "NguoiNop_DiaChi", "DonVi_DiaChi"):
    COMPACT_COMP_BY_NAME[_n] = "x-select-area"
COMPACT_COMP_BY_NAME["DieuHanh"] = "x-array"

# ---- UI Form.io (data[...]) — comp dom-*. Field-key nguyên văn DOM của file mapping.
DV = "data[T_DonViKinhDoanh]"
DIEU_HANH = (f"{DV}[NguoiDieuHanh]", f"{DV}[NguoiDieuHanh2]")
LOAI_HINH_KD = "data[ThamDinh][LoaiHinhKinhDoanh][{i}][LoaiHinhKinhDoanh]"

UI_COMP_BY_NAME: dict[str, str] = {
    # Phần I: người nộp
    "data[chonDoiTuong]": "dom-select",
    "data[fullname]": "dom-input",
    "data[birthday]": "dom-date",
    "data[gender]": "dom-select",
    "data[email]": "dom-input",
    "data[tenHoSo]": "dom-input",          # nhãn hiển thị "Ghi chú"
    "data[identityNumber]": "dom-input",
    "data[identityDate]": "dom-date",
    "data[identityAgency]": "dom-select",
    "data[phoneNumber]": "dom-input",
    "data[nation]": "dom-select",
    "data[province]": "dom-select",
    "data[district]": "dom-select",        # nhãn "Phường/xã"
    "data[address]": "dom-input",
    # Phần II: panel thông tin doanh nghiệp (hiện khi chonDoiTuong = Tổ chức)
    "data[organization]": "dom-input",
    "data[nation1]": "dom-select",
    "data[address1]": "dom-input",
    "data[taxCode]": "dom-input",
    "data[province1]": "dom-select",
    "data[organizationPhoneNumber]": "dom-input",
    "data[district1]": "dom-select",
    # Phần III: đầu tờ khai
    "data[SoVanBan]": "dom-input",
    "data[TinhThanh]": "dom-select",       # "Tại"
    "data[DT]": "dom-date",                # "Ngày tháng năm"
    "data[T_CoQuan]": "dom-select",        # "Kính gửi" — danh mục Sở Xây dựng
    # Phần IV: đơn vị KDVT
    f"{DV}[LoaiHinhDoanhNghiep]": "dom-select",
    f"{DV}[TenCoSoToChuc]": "dom-input",
    f"{DV}[MaSoDoanhNghiep]": "dom-input",
    f"{DV}[TenTiengAnh]": "dom-input",
    f"{DV}[DiaChiHoatDong][SoNhaChiTiet]": "dom-input",
    f"{DV}[DiaChiHoatDong][TinhThanh][TinhThanh]": "dom-select",
    f"{DV}[DiaChiHoatDong][XaPhuong][XaPhuong]": "dom-select",
    f"{DV}[DanhBaLienLac][SoDienThoai]": "dom-input",
    f"{DV}[DanhBaLienLac][ThuDienTu]": "dom-input",
    f"{DV}[DanhBaLienLac][Fax]": "dom-input",
    f"{DV}[GiayDangKyToChuc][SoGiay]": "dom-input",
    f"{DV}[GiayDangKyToChuc][CoQuanCap][TenCoSoToChuc]": "dom-input",
    f"{DV}[GiayDangKyToChuc][NgayCap]": "dom-date",
    # Phần VI: đại diện, loại hình, cam kết, chữ ký
    f"{DV}[NguoiDaiDien][HoVaTen]": "dom-input",
    "data[ThamDinh][LyDoCapGPKDT]": "dom-select",
    "data[xacNhanThongTin]": "dom-checkbox",
    "data[diadientheophap]": "dom-input",  # ô "(Ký, ghi rõ họ tên và đóng dấu)"
}
# Phần V: người điều hành 6.1 / 6.2 (nơi cấp là danh mục 34 tỉnh, không có cơ quan cấp CCCD → không điền).
for _p in DIEU_HANH:
    UI_COMP_BY_NAME.update({
        f"{_p}[HoVaTen]": "dom-input",
        f"{_p}[NgaySinh]": "dom-date",
        f"{_p}[GioiTinh]": "dom-select",
        f"{_p}[GiayToTuyThan][SoGiay]": "dom-input",
        f"{_p}[GiayToTuyThan][NgayCap]": "dom-date",
        f"{_p}[TrinhDoChuyenMon]": "dom-select",
        f"{_p}[ChuyenMonDaoTao]": "dom-input",
        f"{_p}[TrangThaiLamViec]": "dom-select",
        f"{_p}[QuaTrinhCongTac][ThoiGianBatDau]": "dom-date",
    })
# Mục 9: datagrid loại hình (thêm dòng khi nhiều loại hình).
for _i in range(7):
    UI_COMP_BY_NAME[LOAI_HINH_KD.format(i=_i)] = "dom-select"
