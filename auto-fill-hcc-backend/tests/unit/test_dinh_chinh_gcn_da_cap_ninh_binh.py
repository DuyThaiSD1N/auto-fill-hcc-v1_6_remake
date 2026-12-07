from app.pipelines.dinh_chinh_gcn_da_cap_ninh_binh.attach.dinh_kem_khong_tach import planner
from app.pipelines.dinh_chinh_gcn_da_cap_ninh_binh.process import mapper
from app.pipelines.dinh_chinh_gcn_da_cap_ninh_binh.process.prompt import EXTRA_RULES
from app.pipelines.dinh_chinh_gcn_da_cap_ninh_binh.process.schema import FIELDS
from app.procedures.registry import get_attach_pipeline, get_pipeline, get_procedure


def _values(fields: list[dict]) -> dict:
    return {item["name"]: item["value"] for item in fields}


def test_mapper_self_filing_uses_complete_owner_facts_for_applicant_and_receiver():
    source = [
        {"name": "ChuHoSo_HoTen", "value": "NGUYỄN VĂN A"},
        {"name": "ChuHoSo_NgaySinh", "value": "09/04/1965"},
        {"name": "ChuHoSo_GioiTinh", "value": "Nam"},
        {"name": "ChuHoSo_SoDinhDanh", "value": "034 065 010 368"},
        {"name": "ChuHoSo_NgayCap", "value": "31/05/2023"},
        {"name": "ChuHoSo_NoiCap", "value": "Cục CS QLHC về TTXH"},
        {
            "name": "ChuHoSo_NoiCuTru",
            "value": {"quocGia": "Việt Nam", "tinh": "Lâm Đồng", "xa": "Phường 9", "diaChi": "10 Ngõ Văn Sở"},
        },
        {"name": "ChuHoSo_DienThoai", "value": "0982 094 963"},
        {"name": "Don_NoiDungDeNghi", "value": "Đính chính năm sinh trên Giấy chứng nhận"},
    ]

    fields, errors = mapper.enrich(source)
    values = _values(fields)

    assert errors == []
    assert values["data[ownerFullname]"] == "NGUYỄN VĂN A"
    assert values["data[isOwnerDossier]"] is True
    assert values["data[fullname]"] == "NGUYỄN VĂN A"
    assert values["data[birthday]"] == "09/04/1965"
    assert values["data[identityNumber]"] == "034065010368"
    assert values["data[province]"] == "Tỉnh Lâm Đồng"
    assert values["data[district]"] == "Phường Lâm Viên - Đà Lạt"
    assert values["data[address]"] == "10 Ngõ Văn Sở"
    assert values["data[hoTen]"] == "NGUYỄN VĂN A"
    assert values["data[soCCCD]"] == "034065010368"
    assert values["data[diaChi]"] == "10 Ngõ Văn Sở, Phường Lâm Viên - Đà Lạt, Lâm Đồng"
    assert "data[organization]" not in values


def test_mapper_authorized_applicant_does_not_replace_owner():
    source = [
        {"name": "ChuHoSo_HoTen", "value": "NGƯỜI ỦY QUYỀN"},
        {"name": "ChuHoSo_SoDinhDanh", "value": "001111111111"},
        {"name": "NguoiNop_HoTen", "value": "NGƯỜI ĐƯỢC ỦY QUYỀN"},
        {"name": "NguoiNop_NgaySinh", "value": "01/02/1980"},
        {"name": "NguoiNop_GioiTinh", "value": "Nam"},
        {"name": "NguoiNop_SoDinhDanh", "value": "002222222222"},
        {"name": "NguoiNop_NgayCap", "value": "03/04/2022"},
        {
            "name": "NguoiNop_NoiCuTru",
            "value": {"quocGia": "Việt Nam", "tinh": "Ninh Bình", "xa": "Xã Nghĩa Hưng", "diaChi": "Thôn Nam Phú"},
        },
    ]

    fields, _ = mapper.enrich(source)
    values = _values(fields)

    assert values["data[ownerFullname]"] == "NGƯỜI ỦY QUYỀN"
    assert values["data[isOwnerDossier]"] is False
    assert values["data[fullname]"] == "NGƯỜI ĐƯỢC ỦY QUYỀN"
    assert values["data[identityNumber]"] == "002222222222"
    assert values["data[address]"] == "Thôn Nam Phú"


def test_attachment_routes_match_real_html_order_without_duplicate_files():
    files = [
        {"name": "don.pdf", "type": "application/pdf"},
        {"name": "uy-quyen.pdf", "type": "application/pdf"},
        {"name": "khai-sinh.pdf", "type": "application/pdf"},
        {"name": "gcn.pdf", "type": "application/pdf"},
    ]
    ocr = [{"name": item["name"], "text": "ocr"} for item in files]

    attachments, warnings, classified = planner.build_plan_items(
        files,
        ocr,
        {0: "application", 1: "authorization", 2: "error_proof", 3: "land_certificate"},
    )

    assert warnings == []
    assert len(attachments) == len(files)
    assert [item["fileIndex"] for item in attachments] == [0, 1, 2, 3]
    assert [item["componentIndex"] for item in attachments] == [0, 1, 2, 3]
    assert all(item["target"] == "attp-row" for item in attachments)
    assert all(item["loaiBan"] == "Bản chính" for item in attachments)
    assert [item["docType"] for item in classified] == [
        "application",
        "authorization",
        "error_proof",
        "land_certificate",
    ]


def test_identity_is_attached_once_with_application_component():
    files = [{"name": "cccd.pdf", "type": "application/pdf"}]
    ocr = [{"name": "cccd.pdf", "text": "CĂN CƯỚC CÔNG DÂN Citizen Identity Card"}]

    attachments, warnings, _ = planner.build_plan_items(files, ocr, {0: "identity"})

    assert warnings == []
    assert len(attachments) == 1
    assert attachments[0]["componentIndex"] == 0
    assert "Đơn đăng ký biến động" in attachments[0]["componentName"]


def test_llm_classification_is_used_before_rule_fallback():
    files = [{"name": "tai-lieu.pdf", "type": "application/pdf"}]
    ocr = [{"name": "tai-lieu.pdf", "text": "GIẤY KHAI SINH"}]

    attachments, _, classified = planner.build_plan_items(files, ocr, {0: "authorization"})

    assert attachments[0]["componentIndex"] == 1
    assert classified[0]["source"] == "llm"


def test_rules_cover_the_four_sample_document_families():
    assert planner._rule_doc_type("Mẫu số 18 ĐƠN ĐĂNG KÝ BIẾN ĐỘNG ĐẤT ĐAI") == "application"
    assert planner._rule_doc_type("GIẤY ỦY QUYỀN BÊN ĐƯỢC ỦY QUYỀN") == "authorization"
    assert planner._rule_doc_type("GIẤY KHAI SINH") == "error_proof"
    assert planner._rule_doc_type("GIẤY CHỨNG NHẬN QUYỀN SỬ DỤNG ĐẤT Thửa đất số 10") == "land_certificate"


def test_schema_and_prompt_define_owner_applicant_and_mau_18_content():
    names = {field["name"] for field in FIELDS}
    assert "ChuHoSo_HoTen" in names
    assert "NguoiNop_HoTen" in names
    assert "Don_NoiDungDeNghi" in names
    assert "BÊN ĐƯỢC ỦY QUYỀN" in EXTRA_RULES
    assert "Nội dung biến động" in EXTRA_RULES
    assert "DỪNG TRƯỚC" in EXTRA_RULES


def test_registry_has_scoped_ninh_binh_procedure_and_both_pipelines():
    key = "dinh-chinh-gcn-da-cap-ninh-binh"
    procedure = get_procedure(key)

    assert procedure is not None
    assert procedure["label"].startswith("[Tỉnh Ninh Bình]")
    assert procedure["mode"] == "agent"
    assert procedure["hasAttachmentStep"] is True
    assert procedure["detect"]["urlScope"] == ["dichvucong.ninhbinh.gov.vn"]
    assert procedure["detect"]["textIncludes"] == ["Đính chính Giấy chứng nhận đã cấp lần đầu có sai sót"]
    assert get_pipeline(key) is not None
    assert get_attach_pipeline(key) is not None


def test_attach_other_vao_dong_don_mau_18_khong_bo_sot():
    files = [{"name": "la.pdf", "type": "application/pdf"}]
    ocr = [{"name": "la.pdf", "text": "GIẤY CHỨNG NHẬN KẾT HÔN"}]

    attachments, warnings, classified = planner.build_plan_items(files, ocr, {0: "other"})

    assert len(attachments) == 1 and attachments[0]["componentIndex"] == 0
    assert attachments[0]["documentName"] == "la"  # LLM không đọc được tiêu đề → tên tệp bỏ đuôi
    assert len(warnings) == 1 and "la.pdf" in warnings[0]
    assert "skipped" not in classified[0]


def test_attach_rule_khong_de_llm_other_chi_dung_khi_llm_khong_tra():
    files = [{"name": "uq.pdf", "type": "application/pdf"}]
    ocr = [{"name": "uq.pdf", "text": "GIẤY ỦY QUYỀN"}]

    _, _, classified = planner.build_plan_items(files, ocr, {0: "other"})
    assert classified[0]["docType"] == "other" and classified[0]["source"] == "llm"

    _, _, classified = planner.build_plan_items(files, ocr, {})
    assert classified[0]["docType"] == "authorization" and classified[0]["source"] == "rule"


def test_tro_ly_chi_tai_khoan_ninh_binh_dung_pipeline_loi():
    """26/11/2026: thủ tục đưa lên trợ lý người dân, cùng key với lõi, chỉ tài khoản Ninh Bình thấy."""
    from app.channels.handfree import procedure_registry as handfree
    from app.channels.handfree.chat.field_review import registry as field_review_registry
    from app.channels.handfree.chat.procedure_picker.prompt import PROCEDURE_HINTS
    from app.channels.handfree.chat.script_mong import PROCEDURE_HMONG
    from app.procedures.ke_khai_links import KE_KHAI_LINKS

    key = "dinh-chinh-gcn-da-cap-ninh-binh"
    procedure = handfree.get_procedure(key)
    core = get_procedure(key)
    link = next(link for link in KE_KHAI_LINKS if link["key"] == key)
    assert "[Tỉnh Ninh Bình] " + procedure["label"] == core["label"] == link["label"]
    assert "Ninh Bình" not in procedure["shortLabel"]
    assert procedure["detect"] == core["detect"]
    assert procedure["keKhaiUrl"] == link["url"] and link["code"] == "1.012796"
    assert handfree.procedure_code(procedure) == "1.012796"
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


def test_giay_la_mang_tieu_de_llm_da_lam_sach_va_khu_trung():
    files = [{"name": "a.pdf"}, {"name": "b.pdf"}]
    attachments, _, _ = planner.build_plan_items(files, [], {0: "other", 1: "other"},
                                                 {0: "Biên bản xác minh (lần 1).pdf", 1: "Biên bản xác minh lần 1"})
    assert [item["documentName"] for item in attachments] == ["Biên bản xác minh lần 1", "Biên bản xác minh lần 1 2"]
