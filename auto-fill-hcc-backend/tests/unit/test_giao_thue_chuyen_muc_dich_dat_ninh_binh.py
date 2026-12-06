from app.pipelines.giao_thue_chuyen_muc_dich_dat_ninh_binh.attach.dinh_kem_khong_tach import planner
from app.pipelines.giao_thue_chuyen_muc_dich_dat_ninh_binh.process import mapper
from app.pipelines.giao_thue_chuyen_muc_dich_dat_ninh_binh.process.prompt import EXTRA_RULES
from app.pipelines.giao_thue_chuyen_muc_dich_dat_ninh_binh.process.schema import FIELDS
from app.procedures.registry import get_attach_pipeline, get_pipeline, get_procedure


def _values(fields):
    return {item["name"]: item["value"] for item in fields}


def test_authorized_applicant_is_separate_from_land_owner_and_year_only_birth_is_omitted():
    fields = [
        {"name": "ChuHoSo_HoTen", "value": "HOÀNG VĂN KHOA"},
        {"name": "ChuHoSo_SoDinhDanh", "value": "036067012107"},
        {"name": "ChuHoSo_DienThoai", "value": "0912099483"},
        {"name": "ChuHoSo_NoiCuTru", "value": {"quocGia": "Việt Nam", "tinh": "Ninh Bình", "xa": "Xã Nghĩa Hưng", "diaChi": "Thôn Nam Phú"}},
        {"name": "NguoiNop_HoTen", "value": "PHẠM THỊ HÒA"},
        {"name": "NguoiNop_NgaySinh", "value": "1985"},
        {"name": "NguoiNop_GioiTinh", "value": "Nữ"},
        {"name": "NguoiNop_SoDinhDanh", "value": "036 185 022 192"},
        {"name": "NguoiNop_NgayCap", "value": "31/03/2025"},
        {"name": "NguoiNop_NoiCap", "value": "Bộ Công an"},
        {"name": "NguoiNop_NoiCuTru", "value": {"quocGia": "Việt Nam", "tinh": "Ninh Bình", "xa": "Xã Nghĩa Hưng", "diaChi": "Thôn Nghĩa Hiệp"}},
        {"name": "Don_NoiDungDeNghi", "value": "Gia hạn thời hạn sử dụng đất"},
    ]

    out, warnings = mapper.enrich(fields)
    values = _values(out)

    assert values["data[ownerFullname]"] == "HOÀNG VĂN KHOA"
    assert values["data[isOwnerDossier]"] is False
    assert values["data[fullname]"] == "PHẠM THỊ HÒA"
    assert values["data[gender]"] == "Nữ"
    assert values["data[identityNumber]"] == "036185022192"
    assert values["data[identityDate]"] == "31/03/2025"
    assert values["data[identityAgency]"] == "Bộ Công an"
    assert values["data[province]"] == "Tỉnh Ninh Bình"
    assert values["data[district]"] == "Xã Nghĩa Hưng"
    assert values["data[address]"] == "Thôn Nghĩa Hiệp"
    assert values["data[hoTen]"] == "PHẠM THỊ HÒA"
    assert values["data[soCCCD]"] == "036185022192"
    assert "Thôn Nghĩa Hiệp" in values["data[diaChi]"]
    assert "data[birthday]" not in values
    assert "data[phoneNumber]" not in values
    assert "data[organization]" not in values
    assert warnings == []


def test_no_authorization_copies_owner_facts_to_applicant_and_checks_owner_box():
    fields = [
        {"name": "ChuHoSo_HoTen", "value": "NGUYỄN VĂN A"},
        {"name": "ChuHoSo_NgaySinh", "value": "02/03/1980"},
        {"name": "ChuHoSo_GioiTinh", "value": "Nam"},
        {"name": "ChuHoSo_SoDinhDanh", "value": "123456789012"},
        {"name": "ChuHoSo_NgayCap", "value": "04/05/2022"},
        {"name": "ChuHoSo_NoiCap", "value": "Cục CS QLHC về TTXH"},
        {"name": "ChuHoSo_NoiCuTru", "value": {"tinh": "Ninh Bình", "xa": "Xã Nghĩa Hưng", "diaChi": "Thôn A"}},
        {"name": "ChuHoSo_DienThoai", "value": "0912345678"},
    ]

    out, warnings = mapper.enrich(fields)
    values = _values(out)

    assert values["data[isOwnerDossier]"] is True
    assert values["data[fullname]"] == "NGUYỄN VĂN A"
    assert values["data[birthday]"] == "02/03/1980"
    assert values["data[identityNumber]"] == "123456789012"
    assert values["data[phoneNumber]"] == "0912345678"
    assert values["data[hoTen]"] == "NGUYỄN VĂN A"
    assert warnings == []


def test_address_prompt_prioritizes_numbered_address_over_shortened_certificate_address():
    descriptions = {field["name"]: field["desc"] for field in FIELDS}

    assert "dòng đánh số '2. Địa chỉ:'" in descriptions["ChuHoSo_NoiCuTru"]
    assert "GCN rút gọn không được ghi đè" in descriptions["ChuHoSo_NoiCuTru"]
    assert "giống NGUYÊN VẸN ChuHoSo_NoiCuTru" in EXTRA_RULES
    assert 'Dòng "3. Địa chỉ liên hệ:" là thông tin liên hệ riêng' in EXTRA_RULES


def test_attachment_gcn_uses_only_renewal_row_when_dossier_has_mau_04():
    files = [
        {"name": "gcn.pdf", "type": "application/pdf"},
        {"name": "don.pdf", "type": "application/pdf"},
        {"name": "uy-quyen.pdf", "type": "application/pdf"},
        {"name": "cccd.pdf", "type": "application/pdf"},
        {"name": "khac.pdf", "type": "application/pdf"},
    ]
    ocr = [{"name": item["name"], "text": "ocr"} for item in files]
    attachments, warnings, classified = planner.build_plan_items(
        files,
        ocr,
        {0: "gcn", 1: "don_mau_04", 2: "uy_quyen", 3: "cccd", 4: "other"},
    )

    # CCCD và giấy lạ không có dòng riêng → đi chung dòng Đơn Mẫu 04 của hồ sơ (không bỏ sót file).
    assert [(item["fileIndex"], item["componentIndex"]) for item in attachments] == [
        (0, 14), (1, 15), (2, 16), (3, 15), (4, 15)
    ]
    assert all(item["target"] == "attp-row" for item in attachments)
    assert all(item["loaiBan"] == "Bản chính" for item in attachments)
    assert all(item["needsAddComponent"] is False for item in attachments)
    assert attachments[3]["documentName"] == "Căn cước công dân"
    # Giấy lạ LLM không đọc được tiêu đề → tên tệp bỏ đuôi (cổng không nhận ".pdf" trong tên tài liệu).
    assert attachments[4]["documentName"] == "khac"
    assert len(warnings) == 1
    assert "khac.pdf" in warnings[0]
    assert not any(item.get("skipped") for item in classified)


def test_attachment_change_purpose_dossier_has_three_files_and_three_plan_items():
    files = [
        {"name": "don.pdf", "type": "application/pdf"},
        {"name": "gcn.pdf", "type": "application/pdf"},
        {"name": "uy-quyen.pdf", "type": "application/pdf"},
    ]
    ocr = [{"name": item["name"], "text": "ocr"} for item in files]

    attachments, warnings, classified = planner.build_plan_items(
        files,
        ocr,
        {0: "don_mau_01", 1: "gcn", 2: "uy_quyen"},
    )

    assert [(item["fileIndex"], item["componentIndex"]) for item in attachments] == [
        (0, 2), (1, 4), (2, 16)
    ]
    assert next(item for item in classified if item["docType"] == "gcn")["componentIndexes"] == [4]
    assert warnings == []


def test_attachment_gcn_unknown_branch_goes_to_don_mau_01_row_with_warning():
    files = [{"name": "gcn.pdf", "type": "application/pdf"}]
    ocr = [{"name": "gcn.pdf", "text": "ocr"}]

    attachments, warnings, classified = planner.build_plan_items(files, ocr, {0: "gcn"})

    # Không ép vào dòng GCN của nhánh nào; tạm đính dòng Đơn Mẫu 01 + cảnh báo để cán bộ chuyển.
    assert [item["componentIndex"] for item in attachments] == [2]
    assert len(warnings) == 1
    assert "không xác định được nhánh" in warnings[0]
    assert "skipped" not in classified[0]


def test_rule_chi_dung_khi_llm_khong_tra_khong_de_llm_other():
    files = [{"name": "uq.pdf", "type": "application/pdf"}]
    ocr = [{"name": "uq.pdf", "text": "GIẤY ỦY QUYỀN ... bên được ủy quyền"}]

    attachments, _, classified = planner.build_plan_items(files, ocr, {0: "other"})
    assert classified[0]["docType"] == "other" and classified[0]["source"] == "llm"

    attachments, _, classified = planner.build_plan_items(files, ocr, {})
    assert classified[0]["docType"] == "uy_quyen" and classified[0]["source"] == "rule"


def test_change_purpose_application_title_is_a_confident_mau_01_rule():
    assert planner._rule_doc_type("ĐƠN ĐỀ NGHỊ CHO PHÉP CHUYỂN MỤC ĐÍCH SỬ DỤNG ĐẤT") == "don_mau_01"


def test_registry_has_scoped_ninh_binh_process_and_attachment_pipeline():
    key = "giao-thue-chuyen-muc-dich-dat-ninh-binh"
    procedure = get_procedure(key)

    assert procedure is not None
    assert procedure["mode"] == "agent"
    assert procedure["hasAttachmentStep"] is True
    assert procedure["detect"]["urlScope"] == ["dichvucong.ninhbinh.gov.vn"]
    assert len(procedure["detect"]["textIncludes"]) == 2
    assert get_pipeline(key) is not None
    assert get_attach_pipeline(key) is not None


_NGHIA_HUNG_USER = {"tinh": "Tỉnh Ninh Bình", "xa": "Xã Nghĩa Hưng"}

# Đơn do vợ ký "Người làm đơn" + CCCD đính kèm của vợ, không có ủy quyền → model tách vợ thành người nộp.
_SPOUSE_SIGNED_FIELDS = [
    {"name": "ChuHoSo_HoTen", "value": "TRẦN VĂN BÌNH"},
    {"name": "ChuHoSo_NgaySinh", "value": "05/06/1962"},
    {"name": "ChuHoSo_GioiTinh", "value": "Nam"},
    {"name": "ChuHoSo_SoDinhDanh", "value": "036062001234"},
    {"name": "ChuHoSo_NgayCap", "value": "10/05/2023"},
    {"name": "ChuHoSo_NoiCap", "value": "Cục CS QLHC về TTXH"},
    {"name": "ChuHoSo_NoiCuTru", "value": {"tinh": "Ninh Bình", "xa": "Nghĩa Hưng", "diaChi": "Thôn Đông"}},
    {"name": "NguoiNop_HoTen", "value": "LÊ THỊ HOA"},
    {"name": "NguoiNop_NgaySinh", "value": "07/08/1965"},
    {"name": "NguoiNop_GioiTinh", "value": "Nữ"},
    {"name": "NguoiNop_SoDinhDanh", "value": "036165005678"},
    {"name": "NguoiNop_NgayCap", "value": "20/10/2024"},
    {"name": "NguoiNop_NoiCap", "value": "Bộ Công an"},
    {"name": "NguoiNop_NoiCuTru", "value": {"tinh": "Ninh Bình", "xa": "Nghĩa Hưng", "diaChi": "Thôn Đông"}},
    {"name": "Don_NoiDungDeNghi", "value": "Cho phép chuyển mục đích sử dụng đất"},
]


def test_nghia_hung_account_sets_submitter_as_owner_flag_only_for_this_procedure():
    key = "giao-thue-chuyen-muc-dich-dat-ninh-binh"

    assert mapper.submitter_as_owner(mapper.with_account_process_options({}, _NGHIA_HUNG_USER, key))
    assert not mapper.submitter_as_owner(
        mapper.with_account_process_options({}, _NGHIA_HUNG_USER, "giao-thue-chuyen-muc-dich-dat-quang-ngai")
    )
    assert not mapper.submitter_as_owner(
        mapper.with_account_process_options({}, {"tinh": "Tỉnh Ninh Bình", "xa": "Phường Hoa Lư"}, key)
    )
    # Client tự gửi cờ cũng bị server ghi đè theo tài khoản.
    assert not mapper.submitter_as_owner(
        mapper.with_account_process_options({"submitterAsOwner": True}, {"tinh": "Tỉnh Ninh Bình", "xa": "Phường Hoa Lư"}, key)
    )


def test_nghia_hung_authorized_submitter_fills_owner_applicant_and_receiver():
    options = mapper.with_account_process_options({}, _NGHIA_HUNG_USER, "giao-thue-chuyen-muc-dich-dat-ninh-binh")

    out, warnings = mapper.enrich(_SPOUSE_SIGNED_FIELDS, options)
    values = _values(out)

    assert values["data[ownerFullname]"] == "LÊ THỊ HOA"
    assert values["data[isOwnerDossier]"] is True
    assert values["data[fullname]"] == "LÊ THỊ HOA"
    assert values["data[birthday]"] == "07/08/1965"
    assert values["data[gender]"] == "Nữ"
    assert values["data[identityNumber]"] == "036165005678"
    assert values["data[identityDate]"] == "20/10/2024"
    assert values["data[hoTen]"] == "LÊ THỊ HOA"
    assert values["data[soCCCD]"] == "036165005678"
    assert "Thôn Đông" in values["data[diaChi]"]
    assert warnings == []


def test_nghia_hung_without_authorization_keeps_owner_in_every_part():
    options = mapper.with_account_process_options({}, _NGHIA_HUNG_USER, "giao-thue-chuyen-muc-dich-dat-ninh-binh")
    owner_only = [item for item in _SPOUSE_SIGNED_FIELDS if not item["name"].startswith("NguoiNop_")]

    out, _ = mapper.enrich(owner_only, options)
    values = _values(out)

    assert values["data[ownerFullname]"] == "TRẦN VĂN BÌNH"
    assert values["data[isOwnerDossier]"] is True
    assert values["data[fullname]"] == "TRẦN VĂN BÌNH"
    assert values["data[hoTen]"] == "TRẦN VĂN BÌNH"
    assert values["data[soCCCD]"] == "036062001234"


def test_other_wards_keep_separate_submitter():
    out, _ = mapper.enrich(_SPOUSE_SIGNED_FIELDS, {})
    values = _values(out)

    assert values["data[isOwnerDossier]"] is False
    assert values["data[fullname]"] == "LÊ THỊ HOA"
    assert values["data[identityNumber]"] == "036165005678"


def test_tro_ly_chi_tai_khoan_ninh_binh_dung_pipeline_loi():
    """26/11/2026: thủ tục đưa lên trợ lý người dân, cùng key với lõi, chỉ tài khoản Ninh Bình thấy."""
    from app.channels.handfree import procedure_registry as handfree
    from app.channels.handfree.chat.field_review import registry as field_review_registry
    from app.channels.handfree.chat.procedure_picker.prompt import PROCEDURE_HINTS
    from app.channels.handfree.chat.script_mong import PROCEDURE_HMONG
    from app.procedures.ke_khai_links import KE_KHAI_LINKS

    key = "giao-thue-chuyen-muc-dich-dat-ninh-binh"
    procedure = handfree.get_procedure(key)
    core = get_procedure(key)
    link = next(link for link in KE_KHAI_LINKS if link["key"] == key)
    assert "[Tỉnh Ninh Bình] " + procedure["label"] == core["label"] == link["label"]
    assert "Ninh Bình" not in procedure["shortLabel"]
    assert procedure["detect"] == core["detect"]
    assert procedure["keKhaiUrl"] == link["url"] and link["code"] == "1.013949"
    assert handfree.procedure_code(procedure) == "1.013949"
    assert procedure["flowProfile"] == "xay-dung" and procedure["maePortal"] is True
    assert procedure["bxdFlow"]["capability"] == "supportsBxdFlowNinhBinh"
    assert procedure["agencyProvince"] == "Ninh Bình"
    assert "agencyProvinceOnly" not in procedure and not link.get("provinceOnlyAgency")
    assert field_review_registry.get(key)["required"] == ()
    assert "district" not in field_review_registry.get(key)["noAsk"]
    assert handfree.is_allowed_in_province(procedure, "ninhbinh")
    assert not handfree.is_allowed_in_province(procedure, "khanhhoa")
    assert handfree.get_pipeline(key) is get_pipeline(key)
    assert handfree.get_attach_pipeline(key) is get_attach_pipeline(key)
    assert PROCEDURE_HMONG[key] and PROCEDURE_HINTS[key]


def test_giay_la_mang_tieu_de_llm_va_khu_trung_trong_dong():
    files = [{"name": n, "type": "application/pdf"} for n in ("don.pdf", "a.pdf", "b.pdf", "c.pdf")]
    attachments, _, _ = planner.build_plan_items(
        files, [], {0: "don_mau_01", 1: "other", 2: "other", 3: "cccd"},
        {1: "Biên bản (kiểm tra) hiện trạng sử dụng đất.pdf", 2: "Biên bản kiểm tra hiện trạng sử dụng đất"},
    )
    names = [item["documentName"] for item in attachments]
    assert names == ["Đơn theo Mẫu số 01", "Biên bản kiểm tra hiện trạng sử dụng đất",
                     "Biên bản kiểm tra hiện trạng sử dụng đất 2", "Căn cước công dân"]
    assert all(len(name) <= 45 for name in names)
