"""Compact schema cho "Cấp mới chứng chỉ hành nghề hoạt động xây dựng" (1.013237) — cổng DVC Bộ Xây dựng (Form.io).
LLM chỉ trả FACT nguồn; ``mapper.enrich`` suy ra tất định các ô data[...].

- NguoiDeNghi_* : NGƯỜI ĐỀ NGHỊ cấp chứng chỉ (đứng tên Đơn Mẫu 01) — Phần I khi tự nộp, toàn bộ Phần II.
- NguoiNop_*    : NGƯỜI NỘP = tài khoản đăng nhập, CHỈ từ thẻ CCCD khớp tài khoản (nộp thay).
- CCHNCu_*      : chứng chỉ hành nghề ĐÃ được cấp (Đơn mục 10 / bản gốc chứng chỉ) — trường hợp cấp lại.
- QuaTrinh      : MẢNG quá trình hoạt động chuyên môn (Đơn mục 11) — chỉ cấp mới.
- DeNghi_*      : dòng địa danh / ngày, lĩnh vực + hạng đề nghị, cấp mới / cấp lại, lý do cấp lại.
- ToChuc_*      : TỔ CHỨC nộp hồ sơ cho cán bộ (công văn đề nghị của tổ chức) — panel doanh nghiệp.

Field-key UI lấy nguyên từ DOM thật trong file mapping (sheet Mapping_CaNhan_CapMoi / Mapping_ToChuc_CapLai).
"""

_ID_NOTE = ("Chép NGUYÊN VĂN cơ quan cấp như in trên thẻ / Đơn (vd 'Cục Cảnh sát đăng ký, quản lý cư trú và dữ liệu quốc "
            "gia về dân cư – Bộ Công an', 'Bộ Công an', 'Cục Cảnh sát quản lý hành chính về trật tự xã hội')")

FIELDS: list[dict] = [
    # --- Người đề nghị cấp chứng chỉ ---
    {"name": "NguoiDeNghi_HoTen", "desc": "Họ tên NGƯỜI ĐỀ NGHỊ cấp chứng chỉ: Đơn mục '1. Họ và tên' → CCCD của chính người "
     "này → bằng tốt nghiệp / QĐ phân công / bản gốc chứng chỉ. IN HOA như CCCD/Đơn. Bỏ 'Ông/Bà'."},
    {"name": "NguoiDeNghi_NgaySinh", "desc": "Ngày sinh người đề nghị, dd/mm/yyyy (CCCD → Đơn mục 2)."},
    {"name": "NguoiDeNghi_GioiTinh", "desc": 'Giới tính người đề nghị theo CCCD: "Nam"/"Nữ". Không có CCCD → bỏ.'},
    {"name": "NguoiDeNghi_QuocTich", "desc": "Quốc tịch người đề nghị (Đơn mục 3 / CCCD), vd 'Việt Nam'."},
    {"name": "NguoiDeNghi_SoDinhDanh", "desc": "Số định danh cá nhân / số căn cước / số hộ chiếu của người đề nghị (CCCD → Đơn "
     "mục 4). Chỉ chữ số (hộ chiếu giữ nguyên chữ). KHÔNG lấy mã số thuế của tổ chức, KHÔNG lấy số chứng chỉ."},
    {"name": "NguoiDeNghi_NgayCap", "desc": "Ngày cấp CCCD / căn cước của người đề nghị, dd/mm/yyyy (mặt sau CCCD → Đơn mục 4 "
     "'Ngày cấp'). KHÔNG lấy ngày cấp chứng chỉ hành nghề, ngày hết hạn."},
    {"name": "NguoiDeNghi_NoiCap", "desc": f"Nơi cấp CCCD / căn cước của người đề nghị (Đơn mục 4 'Nơi cấp' / CCCD). {_ID_NOTE}."},
    {"name": "NguoiDeNghi_DiaChi", "desc": "Địa chỉ THƯỜNG TRÚ người đề nghị, object {quocGia,tinh,xa,chiTietDuoiXa} theo địa "
     "danh HIỆN HÀNH (Đơn mục 5 → CCCD). tinh='Tỉnh/Thành phố …', xa='Xã/Phường …', chiTietDuoiXa = thôn / số nhà (KHÔNG kèm "
     "xã/tỉnh)."},
    {"name": "NguoiDeNghi_DiaChiDayDu", "desc": "Địa chỉ thường trú ghi MỘT DÒNG nguyên văn như Đơn mục 5 (vd 'Thôn Trưng Trắc B, "
     "xã Đông Quan, tỉnh Hưng Yên'); Đơn không ghi thì theo CCCD."},
    {"name": "NguoiDeNghi_DienThoai", "desc": "Số điện thoại của chính người đề nghị (Đơn mục 6). Chỉ chữ số."},
    {"name": "NguoiDeNghi_Email", "desc": "Địa chỉ hòm thư điện tử của người đề nghị (Đơn mục 6)."},
    {"name": "NguoiDeNghi_DonViCongTac", "desc": "Đơn mục '7. Đơn vị công tác' — chép NGUYÊN VĂN cả tên và địa chỉ đơn vị nếu "
     "Đơn ghi (vd 'Công ty Cổ phần … – Số 18 Lê Quý Đôn, phường …, tỉnh …'). Không lấy đơn vị cũ trong QĐ phân công trước đây."},
    {"name": "NguoiDeNghi_TrinhDo", "desc": "Đơn mục '8. Trình độ chuyên môn (ghi rõ cơ sở đào tạo, chuyên ngành đào tạo)' — chép "
     "NGUYÊN VĂN; Đơn không ghi thì ghép từ văn bằng: trình độ, ngành, trường, năm tốt nghiệp, số hiệu bằng."},
    {"name": "NguoiDeNghi_KinhNghiem", "desc": "Đơn mục '9. Thời gian kinh nghiệm liên quan đến lĩnh vực đề nghị' — SỐ NĂM (vd "
     "'03 năm (từ tháng 09/2023 đến tháng 11/2026)' → '3'). Không ghi → bỏ."},
    # --- Người nộp (tài khoản đăng nhập) ---
    {"name": "NguoiNop_HoTen", "desc": "Họ và tên in trên thẻ CCCD của NGƯỜI NỘP (xem nguoi_nop_context) — không có thẻ thì "
     "bỏ. Người nộp chính là người đề nghị thì vẫn trích (trùng NguoiDeNghi_*)."},
    {"name": "NguoiNop_SoDinhDanh", "desc": "Số định danh 12 số trên CHÍNH thẻ CCCD người nộp."},
    {"name": "NguoiNop_NgaySinh", "desc": "Ngày sinh trên thẻ CCCD người nộp, dd/mm/yyyy."},
    {"name": "NguoiNop_GioiTinh", "desc": 'Giới tính trên thẻ CCCD người nộp: "Nam"/"Nữ".'},
    {"name": "NguoiNop_NgayCap", "desc": "Ngày cấp CHÍNH thẻ CCCD người nộp, dd/mm/yyyy. KHÔNG lấy ngày hết hạn."},
    {"name": "NguoiNop_NoiCap", "desc": f"Cơ quan cấp thẻ CCCD người nộp. {_ID_NOTE}."},
    {"name": "NguoiNop_DiaChi", "desc": "Nơi thường trú trên thẻ CCCD người nộp, object {quocGia,tinh,xa,chiTietDuoiXa}."},
    {"name": "NguoiNop_DienThoai", "desc": "Số điện thoại của NGƯỜI NỘP nếu hồ sơ ghi cạnh đúng tên người đó."},
    # --- Chứng chỉ hành nghề đã được cấp ---
    {"name": "CCHNCu_So", "desc": "Số / mã số CHỨNG CHỈ HÀNH NGHỀ hoạt động xây dựng ĐÃ được cấp (Đơn mục 10 'Chứng chỉ hành "
     "nghề số' → bản gốc chứng chỉ 'Mã số chứng chỉ' → công văn của tổ chức), giữ nguyên dạng (vd 'HUY-00085217', "
     "'BXD-00012703'). Đơn ghi 'Chưa được cấp' / 'Không có' → bỏ."},
    {"name": "CCHNCu_NgayCap", "desc": "Ngày cấp chứng chỉ đã có, dd/mm/yyyy (Đơn mục 10 → dòng ngày ký trên chứng chỉ)."},
    {"name": "CCHNCu_NoiCap", "desc": "Nơi cấp chứng chỉ đã có (vd 'Sở Xây dựng tỉnh Hưng Yên', 'Bộ Xây dựng')."},
    {"name": "CCHNCu_LinhVuc", "desc": "Đơn mục 10 'Lĩnh vực hoạt động xây dựng' của chứng chỉ đã có — chép NGUYÊN VĂN (gồm hạng "
     "và thời hạn nếu Đơn ghi)."},
    # --- Quá trình hoạt động chuyên môn ---
    {"name": "QuaTrinh", "desc": "MẢNG các dòng bảng Đơn mục '11. Quá trình hoạt động chuyên môn trong xây dựng', đúng thứ tự "
     "bảng. Mỗi dòng một object: \"thoiGian\" (cột Thời gian công tác, nguyên văn vd '09/2023 – 07/2024'), \"donVi\" (cột Đơn "
     "vị công tác / Hoạt động độc lập, nguyên văn), \"kinhNghiem\" (cột Kê khai kinh nghiệm thực hiện công việc tiêu biểu — "
     "chép NGUYÊN VĂN mọi ý, giữ xuống dòng '\\n' giữa các ý 'Tên Dự án…', 'Nhóm dự án…', 'Loại công trình…', 'Địa "
     "điểm…', 'Chủ đầu tư…', 'Chức danh…'), \"ghiChu\" (cột Ghi chú). Bảng ghi 'Không kê khai' (cấp lại) → bỏ field."},
    # --- Nội dung đề nghị ---
    {"name": "DeNghi_DiaDanh", "desc": "Địa danh dòng '<Địa danh>, ngày … tháng … năm …' của Đơn — chỉ TÊN TỈNH/THÀNH PHỐ "
     "(vd 'Hưng Yên')."},
    {"name": "DeNghi_NgayLap", "desc": "Ngày làm Đơn, dd/mm/yyyy."},
    {"name": "DeNghi_LinhVuc", "desc": "'Lĩnh vực hành nghề' đề nghị cấp (phần 'Đề nghị cấp chứng chỉ hành nghề … với nội dung "
     "như sau') — chép NGUYÊN VĂN."},
    {"name": "DeNghi_Hang", "desc": "Hạng chứng chỉ đề nghị: 'I', 'II' hoặc 'III' (chữ số La Mã như Đơn)."},
    {"name": "DeNghi_LoaiDeNghi", "desc": '"cap_moi" khi Đơn đánh dấu ☒ Cấp mới; "cap_lai" khi đánh dấu ☒ Cấp lại (chứng chỉ '
     'hết hạn, hư hỏng, bị mất, ghi sai thông tin). Ô nào có dấu X / ☒ / ✓ thì chọn ô đó; không rõ → bỏ.'},
    {"name": "DeNghi_LyDoCapLai", "desc": "Đơn 'Lý do đề nghị cấp lại chứng chỉ' — chép NGUYÊN VĂN. Cấp mới / ghi 'Không áp "
     "dụng' → bỏ."},
    # --- Tổ chức nộp hồ sơ ---
    {"name": "ToChuc_Ten", "desc": "Tên TỔ CHỨC đứng ra đề nghị / nộp hồ sơ cho cán bộ — CHỈ khi hồ sơ có văn bản / công văn "
     "của chính tổ chức đề nghị cấp (cấp lại) chứng chỉ cho cán bộ ('1. Tên tổ chức', tên cơ quan ban hành). Đơn vị công tác "
     "ghi trong Đơn hay QĐ phân công công việc KHÔNG phải tổ chức nộp → bỏ. Giữ chữ HOA như giấy."},
    {"name": "ToChuc_MaSoThue", "desc": "Mã số doanh nghiệp / mã số thuế của tổ chức nộp (công văn mục 'Mã số doanh nghiệp/Mã "
     "số thuế'). Chỉ chữ số."},
    {"name": "ToChuc_NgayDangKy", "desc": "Ngày đăng ký LẦN ĐẦU Giấy chứng nhận đăng ký doanh nghiệp của tổ chức, dd/mm/yyyy."},
    {"name": "ToChuc_NoiDangKy", "desc": "Cơ quan cấp đăng ký lần đầu (vd 'Phòng Đăng ký kinh doanh – Sở Kế hoạch và Đầu tư "
     "tỉnh Thái Bình'), nguyên văn."},
    {"name": "ToChuc_DiaChi", "desc": "Địa chỉ TRỤ SỞ tổ chức, object {quocGia,tinh,xa,chiTietDuoiXa}: tinh='Tỉnh/Thành phố …', "
     "xa='Phường/Xã …', chiTietDuoiXa = số nhà, đường."},
    {"name": "ToChuc_DienThoai", "desc": "Số điện thoại của tổ chức (công văn mục 'Điện thoại'). Chỉ chữ số."},
]

ALLOWED = {f["name"] for f in FIELDS}
ALIASES: dict[str, list[str]] = {}
COMPACT_COMP_BY_NAME = {name: "x-input" for name in ALLOWED}
for _n in ("NguoiDeNghi_NgaySinh", "NguoiDeNghi_NgayCap", "NguoiNop_NgaySinh", "NguoiNop_NgayCap", "CCHNCu_NgayCap",
           "DeNghi_NgayLap", "ToChuc_NgayDangKy"):
    COMPACT_COMP_BY_NAME[_n] = "x-date"
for _n in ("NguoiDeNghi_DiaChi", "NguoiNop_DiaChi", "ToChuc_DiaChi"):
    COMPACT_COMP_BY_NAME[_n] = "x-select-area"
COMPACT_COMP_BY_NAME["QuaTrinh"] = "x-array"

# ---- UI Form.io (data[...]) — comp dom-*. Field-key nguyên văn DOM của file mapping.
C = "data[container]"
QUA_TRINH = f"{C}[danhSachQuaTrinh][{{i}}][{{field}}]"
QUA_TRINH_FIELDS = ("thoiGianCongTac", "donViCongTac", "kinhNghiemThucHien", "ghiChu")
# Bảng quá trình: dòng [0] có sẵn, dòng sau FE bấm "Add Another" (nhánh datagrid chung của fill-core).
MAX_QUA_TRINH = 10

UI_COMP_BY_NAME: dict[str, str] = {
    # Phần I: người nộp
    "data[chonDoiTuong]": "dom-select",
    "data[fullname]": "dom-input",
    "data[birthday]": "dom-date",
    "data[gender]": "dom-select",
    "data[email]": "dom-input",
    "data[tenHoSo]": "dom-input",          # nhãn hiển thị "Ghi chú"
    "data[identityNumber]": "dom-input",   # "CCCD/CMND/MST"
    "data[identityDate]": "dom-date",
    "data[identityAgency]": "dom-select",
    "data[phoneNumber]": "dom-input",
    "data[nation]": "dom-select",
    "data[province]": "dom-select",
    "data[district]": "dom-select",        # nhãn "Phường/xã"
    "data[address]": "dom-input",
    # Phần I-b: panel thông tin doanh nghiệp (hiện khi chonDoiTuong = Tổ chức)
    "data[organization]": "dom-input",
    "data[nation1]": "dom-select",
    "data[taxCode]": "dom-input",
    "data[province1]": "dom-select",
    "data[district1]": "dom-select",
    "data[address1]": "dom-input",
    "data[organizationPhoneNumber]": "dom-input",
    # Phần II: Đơn đề nghị Mẫu 01 (eForm)
    f"{C}[tinhThanh]": "dom-select",       # "Tại" — cổng chọn sẵn một tỉnh khác
    f"{C}[ngayThangNam]": "dom-date",
    f"{C}[hoVaTen]": "dom-input",
    f"{C}[ngaySinh]": "dom-date",
    f"{C}[quocTich]": "dom-input",
    f"{C}[soCCCD]": "dom-input",
    f"{C}[ngayCapCCCD]": "dom-date",
    f"{C}[noiCapCCCD]": "dom-input",
    f"{C}[diaChiThuongTru]": "dom-input",
    f"{C}[soDienThoai]": "dom-input",
    f"{C}[email]": "dom-input",
    f"{C}[donViCongTac]": "dom-input",
    f"{C}[trinhDoChuyenMon]": "dom-input",
    f"{C}[thoiGianKinhNghiem]": "dom-input",  # number, chỉ nhận chữ số
    f"{C}[soChungChi]": "dom-input",
    f"{C}[ngayCapChungChi]": "dom-date",
    f"{C}[noiCapChungChi]": "dom-input",
    f"{C}[linhVucHoatDong]": "dom-input",
    f"{C}[linhVucHanhNghe]": "dom-input",
    f"{C}[hang]": "dom-input",
    f"{C}[loaiDeNghi]": "dom-radio",       # value capMoi / capLai
    f"{C}[lyDoCapLai]": "dom-input",       # textarea, hiện khi chọn Cấp lại
}
for _i in range(MAX_QUA_TRINH):
    for _f in QUA_TRINH_FIELDS:
        UI_COMP_BY_NAME[QUA_TRINH.format(i=_i, field=_f)] = "dom-input"
