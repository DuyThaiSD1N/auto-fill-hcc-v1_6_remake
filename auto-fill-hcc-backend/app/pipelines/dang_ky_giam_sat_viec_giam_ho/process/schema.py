"""Schema compact cho "Đăng ký giám sát việc giám hộ" (3.000323).

LLM chỉ trả dữ kiện đọc trên giấy (Requester_*, Supervisor_*, Org_*, Guardianship_*...); tên ô eForm (x-*) do
``mapper.enrich`` dựng tất định theo DOM của tờ khai điện tử trên cổng Bộ Tư pháp.
"""

_AREA_DESC = (
    "object {quocGia,tinh,xa,chiTietDuoiXa}; tinh/xa giữ loại đơn vị đầy đủ nếu giấy ghi, bung viết tắt "
    "(TP → Thành phố, P. → Phường)."
)

FIELDS: list[dict] = [
    # I. Người yêu cầu (cổng điền sẵn từ tài khoản định danh; hồ sơ dùng để sửa ô cổng điền sai).
    {"name": "Requester_FullName", "desc": "Họ, chữ đệm, tên người yêu cầu đăng ký giám sát việc giám hộ."},
    {"name": "Requester_BirthDate", "desc": "Ngày sinh người yêu cầu, dd/mm/yyyy."},
    {"name": "Requester_IdNumber", "desc": "Số định danh/CCCD/CMND của người yêu cầu."},
    {"name": "Requester_IdIssueDate", "desc": "Ngày cấp giấy tờ tùy thân người yêu cầu, dd/mm/yyyy."},
    {"name": "Requester_IdIssuePlace", "desc": "Nơi cấp giấy tờ tùy thân người yêu cầu."},
    {"name": "Requester_ResidenceDomestic", "desc": "Nơi cư trú người yêu cầu, " + _AREA_DESC},

    # II. Người giám sát việc giám hộ.
    {"name": "Supervisor_Type", "desc": '"Cá nhân" hoặc "Pháp nhân" theo mục tờ khai được khai (mục kia ghi '
                                        '"Không áp dụng" hoặc để trống).'},
    {"name": "Supervisor_FullName", "desc": "Họ, chữ đệm, tên người giám sát là cá nhân."},
    {"name": "Supervisor_BirthDate", "desc": "Ngày sinh người giám sát, dd/mm/yyyy."},
    {"name": "Supervisor_Gender", "desc": 'Giới tính người giám sát: "Nam" hoặc "Nữ".'},
    {"name": "Supervisor_Ethnicity", "desc": "Dân tộc người giám sát nếu giấy ghi rõ."},
    {"name": "Supervisor_Nationality", "desc": "Quốc tịch người giám sát nếu giấy ghi rõ."},
    {"name": "Supervisor_IdNumber", "desc": "Số định danh/CCCD/CMND của người giám sát."},
    {"name": "Supervisor_IdIssueDate", "desc": "Ngày cấp giấy tờ tùy thân người giám sát, dd/mm/yyyy."},
    {"name": "Supervisor_IdIssuePlace", "desc": "Nơi cấp giấy tờ tùy thân người giám sát."},
    {"name": "Supervisor_ResidenceDomestic", "desc": "Nơi cư trú người giám sát, " + _AREA_DESC},

    # II'. Người giám sát là pháp nhân.
    {"name": "Org_Name", "desc": "Tên pháp nhân giám sát việc giám hộ."},
    {"name": "Org_FoundedDate", "desc": "Ngày thành lập pháp nhân, dd/mm/yyyy."},
    {"name": "Org_LicenseNumber", "desc": "Số giấy phép thành lập / giấy chứng nhận đăng ký của pháp nhân."},
    {"name": "Org_LicenseIssueDate", "desc": "Ngày cấp giấy phép thành lập, dd/mm/yyyy, nếu ghi rõ."},
    {"name": "Org_LicenseIssuePlace", "desc": "Cơ quan cấp giấy phép thành lập, nếu ghi rõ."},
    {"name": "Org_HeadOffice", "desc": "Trụ sở pháp nhân, " + _AREA_DESC},
    {"name": "Org_RepresentativeName", "desc": "Họ, chữ đệm, tên người đại diện pháp nhân."},
    {"name": "Org_RepresentativePosition", "desc": "Chức vụ người đại diện pháp nhân."},
    {"name": "Org_RepresentativeIdNumber", "desc": "Số giấy tờ tùy thân người đại diện pháp nhân."},
    {"name": "Org_RepresentativeIdIssueDate", "desc": "Ngày cấp giấy tờ tùy thân người đại diện, dd/mm/yyyy."},
    {"name": "Org_RepresentativeIdIssuePlace", "desc": "Nơi cấp giấy tờ tùy thân người đại diện."},

    # III. Việc giám hộ được giám sát.
    {"name": "Guardianship_RegistrationNumber", "desc": "Số trích lục / số đăng ký giám hộ, giữ nguyên chuỗi "
                                                        "(vd 12/2025/TLGH)."},
    {"name": "Guardianship_RegistrationDate", "desc": "Ngày đăng ký giám hộ (ngày của trích lục), dd/mm/yyyy."},
    {"name": "Guardianship_RegistrationAgency", "desc": "Cơ quan đã đăng ký giám hộ (dòng \"Đăng ký tại\"), chỉ "
                                                        "tên cơ quan."},
    {"name": "Guardianship_BookNumber", "desc": "Quyển số sổ đăng ký giám hộ, chỉ trả nếu giấy ghi rõ."},
    {"name": "Supervision_Content", "desc": "Nguyên văn mục \"Nội dung giám sát việc giám hộ\" trên tờ khai."},
    {"name": "CopyRequest_WantsCopy", "desc": '"Có" nếu tờ khai tích đề nghị cấp bản sao, "Không" nếu tích không.'},
    {"name": "CopyRequest_Quantity", "desc": "Số lượng bản sao đề nghị cấp, chỉ trả số nếu tờ khai ghi rõ."},
]

ALLOWED = {f["name"] for f in FIELDS}
ALIASES: dict[str, list[str]] = {}

COMPACT_COMP_BY_NAME = {name: "x-input" for name in ALLOWED}
for _name in (
    "Requester_BirthDate",
    "Requester_IdIssueDate",
    "Supervisor_BirthDate",
    "Supervisor_IdIssueDate",
    "Org_FoundedDate",
    "Org_LicenseIssueDate",
    "Org_RepresentativeIdIssueDate",
    "Guardianship_RegistrationDate",
):
    COMPACT_COMP_BY_NAME[_name] = "x-date"
for _name in ("Requester_ResidenceDomestic", "Supervisor_ResidenceDomestic", "Org_HeadOffice"):
    COMPACT_COMP_BY_NAME[_name] = "x-select-area"

# Tên ô eForm theo DOM tờ khai điện tử (file mapping kèm hồ sơ mẫu). Ô "Bằng chữ" (NSChu) eForm tự sinh từ ngày sinh.
UI_COMP_BY_NAME = {
    # I. Người yêu cầu.
    "HoVaTenC": "x-input",
    "SoDinhDanhC": "x-input",
    "LoaiGiayToDinhDanhC": "x-select",
    "NgayCapDDC": "x-date",
    "NoiCapDDC": "x-input",
    "TT_SoNhaToDanPhoC": "x-input",
    "TT_TinhThanhC": "x-select",
    "TT_PhuongXaC": "x-select",

    # II. Người giám sát việc giám hộ. LoaiNguoiGiamSat: hai ô tích id "...-1" Cá nhân / "...-2" Pháp nhân; tích Pháp
    # nhân thì các ô dưới đổi nhãn (Tên pháp nhân, ngày thành lập, giấy phép, trụ sở) và hiện dòng người đại diện.
    "LoaiNguoiGiamSat": "x-radio",
    "Hoten": "x-input",
    "Ngaysinh": "x-date",
    "giotinh": "x-select",
    "dantoc": "x-select",
    "quoctich": "x-select",
    "Socc": "x-input",
    "loaigiaytocc": "x-select",
    "ngaycapcc": "x-date",
    "noicapcc": "x-input",
    "noicutru1": "x-select",
    "noicutru": "x-input",
    "tinhtp": "x-select",
    "xaphuong": "x-select",
    "hotendem": "x-input",
    "chucvu": "x-input",
    "loaigiaytocb": "x-select",
    "socccb": "x-input",
    "ngaycapcccb": "x-date",
    "noicapcccb": "x-input",

    # III. Việc giám hộ được giám sát.
    "coquandk": "x-input",
    "ngaydk": "x-date",
    "so": "x-input",
    "quyenso": "x-input",
    "noidung": "x-input",
    "spluong": "x-input-number",
}
