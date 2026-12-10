"""Regression tests for the two-subject social-pension contract."""

import asyncio

from app.pipelines.dieu_chinh_huu_tri_xa_hoi.process import mapper, runner, schema


def _fields(values: dict) -> list[dict]:
    return [{"name": name, "value": value} for name, value in values.items()]


def _run(values: dict, options: dict | None = None):
    fields, warnings = mapper.enrich(_fields(values), options or {})
    return {field["name"]: field["value"] for field in fields}, warnings


def _context(name: str, identity: str) -> dict:
    return {
        "formContext": {
            "applicantFullname": name,
            "applicantIdentityNumber": identity,
        }
    }


def _run_owner_mode(values: dict, form_context: dict | None = None):
    options = {"submitterMode": "owner_as_submitter"}
    if form_context is not None:
        options["formContext"] = form_context
    fields, warnings = mapper.enrich(_fields(values), options)
    return {field["name"]: field["value"] for field in fields}, warnings


def test_owner_mode_submitter_is_owner_and_ticks():
    """Toggle owner_as_submitter, bỏ mỏ neo UI → người nộp = chủ hồ sơ + tick; không lặp khối chủ hồ sơ."""
    data, warnings = _run_owner_mode({
        "ChuHoSo_HoTen": "HOÀNG THỊ A",
        "ChuHoSo_SoDinhDanh": "031050000001",
        "ChuHoSo_NgaySinh": "20/10/1950",
        "ChuHoSo_NoiCuTru": {"tinh": "Lai Châu", "xa": "Phường Đoàn Kết", "diaChi": "Tổ 2"},
        "ChuHoSo_DienThoai": "0367000001",
    })
    assert data["data[isOwnerDossierCheck]"] is True
    assert data["data[fullname]"] == "HOÀNG THỊ A"
    assert data["data[identityNumber]"] == "031050000001"
    assert data["data[province]"] == "Lai Châu"
    assert "data[ownerFullname]" not in data
    # Cổng chép khối người nộp sang chủ hồ sơ khi tích nhưng bỏ sót ngày sinh.
    assert data["data[ownerBirthday]"] == data["data[birthday]"]
    assert not warnings


def test_owner_mode_ignores_ui_anchor_even_if_other_person():
    """Owner mode bỏ mỏ neo UI: dù form có người KHÁC vẫn chủ hồ sơ = người nộp, không cảnh báo."""
    data, warnings = _run_owner_mode(
        {"ChuHoSo_HoTen": "HOÀNG THỊ A", "ChuHoSo_SoDinhDanh": "031050000001"},
        {"applicantFullname": "Người Khác", "applicantIdentityNumber": "999999999999"},
    )
    assert data["data[isOwnerDossierCheck]"] is True
    assert data["data[fullname]"] == "HOÀNG THỊ A"
    assert not any("người nộp" in w for w in warnings)


def test_owner_mode_falls_back_to_requester_when_owner_absent():
    """Chỉ đọc được NguoiNop (không có ChuHoSo) → vẫn lấy người đó làm người nộp + tick."""
    data, _ = _run_owner_mode({
        "NguoiNop_HoTen": "LÙ LÝ TÀI",
        "NguoiNop_SoDinhDanh": "012053002962",
    })
    assert data["data[isOwnerDossierCheck]"] is True
    assert data["data[fullname]"] == "LÙ LÝ TÀI"


def test_owner_only_context_marks_missing_ui_anchor_and_keeps_owner_scope():
    form_text = """Mẫu số 01
I. Thông tin người đề nghị trợ cấp hưu trí xã hội
1. Họ tên: PHÀN A TỎN
4. Nơi cư trú: Bản Sì Thàng, xã Tả Lèng, tỉnh Lai Châu
5. Địa chỉ liên lạc: Bản Sì Thàng, xã Tả Lèng, tỉnh Lai Châu
7. Chế độ đang hưởng: Không
II. Thông tin người giám hộ, người được ủy quyền
Tôi xin cam đoan nội dung đúng."""
    context = asyncio.run(runner._owner_only_context([{"text": form_text}], {}))
    assert 'result="missing_ui_anchor"' in context
    assert "Không trả bất kỳ NguoiNop_*" in context
    assert "<owner_primary_ocr>" in context
    assert "Bản Sì Thàng, xã Tả Lèng, tỉnh Lai Châu" in context


def test_schema_has_exactly_two_subject_namespaces():
    assert schema.ALLOWED
    assert all(
        name.startswith(("ChuHoSo_", "NguoiNop_", "UyQuyen_"))
        for name in schema.ALLOWED
    )
    assert not any(
        name.startswith(("Person", "VanBan_"))
        for name in schema.ALLOWED
    )


def test_owner_matching_ui_is_self_submission_without_duplicate_owner_block():
    data, warnings = _run(
        {
            "ChuHoSo_HoTen": "HOÀNG THỊ A",
            "ChuHoSo_SoDinhDanh": "031050000001",
            "ChuHoSo_NgaySinh": "20/10/1950",
            "ChuHoSo_GioiTinh": "Nữ",
            "ChuHoSo_NgayCap": "11/11/2021",
            # Mô phỏng đúng lỗi LLM chọn nhầm chữ trên dấu/logo.
            "ChuHoSo_NoiCap": "BỘ CÔNG AN",
            "ChuHoSo_NoiCuTru": {
                "tinh": "Tỉnh Lai Châu",
                "xa": "Phường Đoàn Kết",
                "diaChi": "Tổ 2",
            },
            "ChuHoSo_DienThoai": "0367000001",
        },
        {
            **_context("Hoàng Thị A", "031050000001"),
            "_ocr_text": (
                "Họ tên: HOÀNG THỊ A; số: 031050000001; "
                "Ngày, tháng, năm: 11/11/2021; "
                "Số điện thoại: 0367000001"
            ),
        },
    )

    assert data["data[isOwnerDossierCheck]"] is True
    assert data["data[fullname]"] == "HOÀNG THỊ A"
    assert data["data[identityNumber]"] == "031050000001"
    assert data["data[identityDate]"] == "11/11/2021"
    assert data["data[phoneNumber]"] == "0367000001"
    assert data["data[province]"] == "Lai Châu"
    assert data["data[district]"] == "Đoàn Kết"
    assert "data[ownerFullname]" not in data
    assert not warnings


def test_different_requester_and_owner_fill_both_with_requester_phone():
    data, warnings = _run(
        {
            "ChuHoSo_HoTen": "PHÀN A TỎN",
            "ChuHoSo_SoDinhDanh": "012046001677",
            "ChuHoSo_NgaySinh": "01/01/1946",
            "ChuHoSo_GioiTinh": "Nam",
            "ChuHoSo_NgayCap": "24/06/2021",
            "ChuHoSo_NoiCap": (
                "Cục Cảnh sát quản lý hành chính về trật tự xã hội"
            ),
            "ChuHoSo_NoiCuTru": {
                "tinh": "Lai Châu",
                "xa": "Tả Lèng",
                "diaChi": "Bản Sì Thàng",
            },
            "NguoiNop_HoTen": "Vũ Đình Thiết",
            "NguoiNop_SoDinhDanh": "040203015844",
            "NguoiNop_NgaySinh": "26/04/2003",
            "NguoiNop_NgayCap": "02/07/2021",
            "NguoiNop_NoiCuTru": {
                "tinh": "Nghệ An",
                "xa": "Tam Hợp",
                "diaChi": "xóm Long Thành",
            },
            "NguoiNop_DienThoai": "0976134251",
        },
        {
            **_context("Vũ Đình Thiết", "040203015844"),
            "_ocr_text": (
                "PHÀN A TỎN, 012046001677, Giới tính: Nam, "
                "cấp ngày 24/6/2021, Cục Cảnh sát quản lý hành chính "
                "về trật tự xã hội; "
                "Vũ Đình Thiết, 040203015844, cấp ngày 2/7/2021, "
                "số điện thoại 0976134251"
            ),
        },
    )

    assert data["data[isOwnerDossierCheck]"] is False
    assert data["data[fullname]"] == "Vũ Đình Thiết"
    assert data["data[identityNumber]"] == "040203015844"
    assert data["data[identityDate]"] == "02/07/2021"
    assert data["data[phoneNumber]"] == "0976134251"
    assert data["data[ownerFullname]"] == "PHÀN A TỎN"
    assert data["data[ownerGender]"] == "Nam"
    assert data["data[ownerIdentityDate]"] == "24/06/2021"
    # Mục II không có giới tính: không suy đoán. Nơi cấp không ghi nhưng thẻ 12 số có ngày cấp → suy theo ngày cấp.
    assert "data[gender]" not in data
    assert data["data[idIssuePlace]"] == "Cục Cảnh sát quản lý hành chính về trật tự xã hội"
    assert not warnings


def test_owner_and_requester_addresses_use_shared_administrative_remap():
    data, warnings = _run(
        {
            "ChuHoSo_HoTen": "NGƯỜI HƯỞNG A",
            "ChuHoSo_SoDinhDanh": "012050000001",
            "ChuHoSo_NoiCuTru": {
                "tinh": "Lai Châu",
                "xa": "Tam Đường",
                "diaChi": "Tổ 2",
            },
            "NguoiNop_HoTen": "NGƯỜI NỘP B",
            "NguoiNop_SoDinhDanh": "012080000002",
            "NguoiNop_NoiCuTru": {
                "tinh": "Lai Châu",
                "xa": "Quyết Thắng",
                "diaChi": "Tổ 5",
            },
        },
        _context("Người Nộp B", "012080000002"),
    )

    assert data["data[province]"] == "Lai Châu"
    assert data["data[district]"] == "Đoàn Kết"
    assert data["data[address]"] == "Tổ 5"
    assert data["data[ownerProvince]"] == "Lai Châu"
    assert data["data[ownerDistrict]"] == "Bình Lư"
    assert not warnings


def test_address_not_present_in_shared_remap_is_kept_unchanged():
    data, warnings = _run(
        {
            "ChuHoSo_HoTen": "NGƯỜI HƯỞNG A",
            "ChuHoSo_SoDinhDanh": "012050000001",
            "ChuHoSo_NoiCuTru": {
                "tinh": "Lai Châu",
                "xa": "Phường Đoàn Kết",
            },
            "NguoiNop_HoTen": "NGƯỜI NỘP B",
            "NguoiNop_SoDinhDanh": "012080000002",
            "NguoiNop_NoiCuTru": {
                "tinh": "Điện Biên",
                "xa": "Phường Chưa Có Trong Bảng",
            },
        },
        _context("Người Nộp B", "012080000002"),
    )

    assert data["data[province]"] == "Điện Biên"
    assert data["data[district]"] == "Chưa Có Trong Bảng"
    assert data["data[ownerProvince]"] == "Lai Châu"
    assert not warnings


def test_unmatched_requester_is_ignored_but_owner_is_still_filled():
    data, warnings = _run(
        {
            "ChuHoSo_HoTen": "TÀN THỊ SAM",
            "ChuHoSo_NgaySinh": "25/03/1951",
            "ChuHoSo_GioiTinh": "Nữ",
            "ChuHoSo_SoDinhDanh": "012151002007",
            "ChuHoSo_NoiCuTru": {
                "tinh": "Lai Châu",
                "xa": "Tả Leng",
                "diaChi": "Bản Hồ Thầu",
            },
            "ChuHoSo_DienThoai": "0367251365",
            "NguoiNop_HoTen": "LÙ LÝ TÀI",
            "NguoiNop_SoDinhDanh": "012053002962",
            "NguoiNop_DienThoai": "0368251365",
        },
        _context("Vũ Đình Thiết", "040203015844"),
    )

    assert data["data[isOwnerDossierCheck]"] is False
    assert "data[fullname]" not in data
    assert "data[phoneNumber]" not in data
    assert data["data[ownerFullname]"] == "TÀN THỊ SAM"
    assert data["data[ownerGender]"] == "Nữ"
    assert data["data[ownerPhoneNumber]"] == "0367251365"
    assert warnings == [
        "Không xác định được người nộp khớp thông tin trên form "
        "(040203015844); không điền phần người nộp."
    ]


def test_both_ui_anchors_must_match_requester():
    data, warnings = _run(
        {
            "ChuHoSo_HoTen": "PHÀN A TỎN",
            "ChuHoSo_SoDinhDanh": "012046001677",
            "NguoiNop_HoTen": "Vũ Đình Thiết",
            "NguoiNop_SoDinhDanh": "999999999999",
        },
        _context("Vũ Đình Thiết", "040203015844"),
    )

    assert "data[fullname]" not in data
    assert data["data[ownerFullname]"] == "PHÀN A TỎN"
    assert warnings


def test_issue_date_requires_literal_ocr_evidence():
    values = {
        "ChuHoSo_HoTen": "TÀN THỊ SAM",
        "ChuHoSo_SoDinhDanh": "012151002007",
        "ChuHoSo_NgayCap": "31/03/2023",
    }
    options = {
        **_context("Vũ Đình Thiết", "040203015844"),
        "_ocr_text": (
            "Thẻ Căn cước hoặc số định danh cá nhân: "
            "012151002007, cấp ngày 07/31 2023"
        ),
    }

    data, _ = _run(values, options)
    assert "data[ownerIdentityDate]" not in data

    values["ChuHoSo_NgayCap"] = "07/03/2023"
    options["_ocr_text"] = "Thẻ Căn cước: 012151002007, cấp ngày 07/03/2023"
    data, _ = _run(values, options)
    assert data["data[ownerIdentityDate]"] == "07/03/2023"


def _issuer_for(identity: str, issue_date: str):
    data, _ = _run(
        {"ChuHoSo_HoTen": "Người Hưởng", "ChuHoSo_SoDinhDanh": identity, "ChuHoSo_NgayCap": issue_date},
        {**_context("Người Nộp Khác", "040203015844"), "_ocr_text": f"cấp ngày {issue_date}"},
    )
    assert data["data[ownerIdentityDate]"] == issue_date
    return data.get("data[ownerIdIssuePlace]")


def test_noi_cap_khong_doc_duoc_thi_suy_theo_ngay_cap():
    assert _issuer_for("012046001677", "24/06/2021") == "Cục Cảnh sát quản lý hành chính về trật tự xã hội"
    assert _issuer_for("012046001677", "15/08/2024") == "Bộ Công an"
    # CMND 9 số: cơ quan cấp là công an tỉnh, không suy được.
    assert _issuer_for("012046001", "24/06/2011") is None


def test_owner_identity_fields_prefer_unique_exact_name_cccd_over_form_conflict():
    data, warnings = _run(
        {
            "ChuHoSo_HoTen": "VÕ THỊ HAI",
            "ChuHoSo_NgaySinh": "01/01/1951",
            "ChuHoSo_GioiTinh": "Nữ",
            "ChuHoSo_SoDinhDanh": "089151007093",
            "ChuHoSo_NgayCap": "16/08/2022",
            "ChuHoSo_NoiCap": (
                "Cục Cảnh sát quản lý hành chính về trật tự xã hội"
            ),
            "ChuHoSo_NoiCuTru": {
                "tinh": "Lâm Đồng",
                "xa": "Tu Tra",
                "diaChi": "Thôn Kambutte",
            },
            "ChuHoSo_DienThoai": "0358230832",
            "ChuHoSo_QuocTich": "Việt Nam",
        },
        {
            **_context("Vũ Đình Thiết", "040203015844"),
            "_ocr_text": """Mẫu số 01
I. Thông tin người đề nghị trợ cấp hưu trí xã hội
Họ tên: VÕ THỊ HAI
Ngày sinh: 04/10/1956
Số định danh: 089154007093
Nơi cư trú: Thôn Kambutte, Tu Tra, Đơn Dương, Lâm Đồng
Số điện thoại: 0358230832
II. Thông tin người giám hộ, người được ủy quyền
---
CĂN CƯỚC CÔNG DÂN
Số: 089151007093
Họ và tên: VÕ THỊ HAI
Ngày sinh: 01/01/1951
Giới tính: Nữ Quốc tịch: Việt Nam
Ngày, tháng, năm: 16/08/2022
CỤC CẢNH SÁT QUẢN LÝ HÀNH CHÍNH VỀ TRẬT TỰ XÃ HỘI
BỘ CÔNG AN""",
        },
    )

    assert data["data[ownerFullname]"] == "VÕ THỊ HAI"
    assert data["data[ownerBirthday]"] == "01/01/1951"
    assert data["data[ownerIdentityNumber]"] == "089151007093"
    assert data["data[ownerIdentityDate]"] == "16/08/2022"
    assert data["data[ownerIdIssuePlace]"] == (
        "Cục Cảnh sát quản lý hành chính về trật tự xã hội"
    )
    assert data["data[ownerPhoneNumber]"] == "0358230832"
    assert data["data[ownerDistrict]"] == "Đơn Dương"
    assert warnings


def test_new_identity_card_keeps_ministry_of_public_security_as_issuer():
    data, _ = _run(
        {
            "ChuHoSo_HoTen": "NGƯỜI HƯỞNG A",
            "ChuHoSo_SoDinhDanh": "012050000001",
            "ChuHoSo_NoiCap": "Bộ Công an",
        },
        {
            **_context("Người Nộp Khác", "040203015844"),
            "_ocr_text": """CĂN CƯỚC
IDENTITY CARD
Số định danh cá nhân: 012050000001
Họ, chữ đệm và tên khai sinh: NGƯỜI HƯỞNG A
BỘ CÔNG AN / MINISTRY OF PUBLIC SECURITY""",
        },
    )

    assert data["data[ownerIdIssuePlace]"] == "Bộ Công an"


def test_requester_context_includes_only_matched_ocr_scope():
    context = asyncio.run(
        runner._requester_context(
            [{
                "text": (
                    "Họ tên: Vũ Đình Thiết\n"
                    "Thẻ Căn cước: 040203015844"
                )
            }],
            _context("Vũ Đình Thiết", "0402 0301 5844"),
        )
    )

    assert 'result="document_match"' in context
    assert 'document="1"' in context
    assert 'section="document"' in context
    assert "Vũ Đình Thiết" in context
    assert "040203015844" in context


def test_requester_context_forbids_requester_when_ocr_has_no_anchor():
    context = asyncio.run(
        runner._requester_context(
            [{"text": "Họ tên: Người khác\nSố: 012345678901"}],
            _context("Vũ Đình Thiết", "040203015844"),
        )
    )

    assert 'result="no_document_match"' in context
    assert "bỏ trống toàn bộ NguoiNop_*" in context


def test_requester_context_focuses_section_two_and_owner_form_address():
    form_text = """Mẫu số 01
I. Thông tin người đề nghị trợ cấp hưu trí xã hội
1. Họ tên: PHÀN A TỎN
3. Số định danh: 012046001677
4. Nơi cư trú: Bản Sì Thàng, xã Tả Lèng, tỉnh Lai Châu
5. Địa chỉ liên lạc: Bản Sì Thàng, xã Tả Lèng, tỉnh Lai Châu
7. Chế độ đang hưởng: Không
II. Thông tin người giám hộ, người được ủy quyền
1. Họ tên: Vũ Đình Thiết
2. Ngày sinh: 26/04/2003
3. Số định danh: 040203015844, cấp ngày 2/7/2021
4. Địa chỉ liên hệ: xóm Long Thành, xã Tam Hợp, tỉnh Nghệ An
5. Số điện thoại: 0976134251
Tôi xin cam đoan nội dung đúng."""
    cccd_text = """CĂN CƯỚC CÔNG DÂN
Số: 012046001677
Họ tên: PHÀN A TỎN
Nơi thường trú: Bản Tả Chải, Hồ Thầu, Tam Đường, Lai Châu"""

    context = asyncio.run(
        runner._requester_context(
            [
                {"text": form_text},
                {"text": cccd_text},
            ],
            _context("Vũ Đình Thiết", "040203015844"),
        )
    )

    assert 'section="II"' in context
    assert "Vũ Đình Thiết" in context
    assert "0976134251" in context
    assert "<owner_primary_ocr>" in context
    assert "Bản Sì Thàng, xã Tả Lèng, tỉnh Lai Châu" in context
    assert "PHÀN A TỎN" not in context
    assert "012046001677" not in context
    assert "Bản Tả Chải" not in context


def test_mapper_rejects_requester_copied_only_from_ui_context():
    data, warnings = _run(
        {
            "ChuHoSo_HoTen": "TÀN THỊ SAM",
            "ChuHoSo_SoDinhDanh": "012151002007",
            "NguoiNop_HoTen": "Vũ Đình Thiết",
            "NguoiNop_SoDinhDanh": "040203015844",
        },
        {
            **_context("Vũ Đình Thiết", "040203015844"),
            "_ocr_text": (
                "Thông tin người đề nghị: TÀN THỊ SAM, "
                "số định danh 012151002007"
            ),
        },
    )

    assert "data[fullname]" not in data
    assert data["data[ownerFullname]"] == "TÀN THỊ SAM"
    assert warnings


def test_requester_optional_fields_must_exist_in_requester_evidence_block():
    data, warnings = _run(
        {
            "ChuHoSo_HoTen": "PHÀN A TỎN",
            "ChuHoSo_SoDinhDanh": "012046001677",
            "ChuHoSo_GioiTinh": "Nam",
            "ChuHoSo_NoiCap": (
                "Cục Cảnh sát quản lý hành chính về trật tự xã hội"
            ),
            "NguoiNop_HoTen": "Vũ Đình Thiết",
            "NguoiNop_SoDinhDanh": "040203015844",
            "NguoiNop_NgaySinh": "26/04/2003",
            # Hai field này là hallucination lấy từ chủ hồ sơ.
            "NguoiNop_GioiTinh": "Nam",
            "NguoiNop_NoiCap": (
                "Cục Cảnh sát quản lý hành chính về trật tự xã hội"
            ),
            "NguoiNop_DienThoai": "0976134251",
        },
        {
            **_context("Vũ Đình Thiết", "040203015844"),
            "_ocr_text": """CĂN CƯỚC CÔNG DÂN
Số: 012046001677
Họ tên: PHÀN A TỎN
Giới tính: Nam
CỤC CẢNH SÁT QUẢN LÝ HÀNH CHÍNH VỀ TRẬT TỰ XÃ HỘI
---
Mẫu số 01
I. Thông tin người đề nghị trợ cấp hưu trí xã hội
Họ tên: PHÀN A TỎN
Số định danh: 012046001677
II. Thông tin người giám hộ, người được ủy quyền
Họ tên: Vũ Đình Thiết
Ngày sinh: 26/04/2003
Số định danh: 040203015844
Số điện thoại: 0976134251""",
        },
    )

    assert data["data[fullname]"] == "Vũ Đình Thiết"
    assert data["data[birthday]"] == "26/04/2003"
    assert data["data[phoneNumber]"] == "0976134251"
    assert "data[gender]" not in data
    assert "data[idIssuePlace]" not in data
    assert not warnings


def test_so_dien_thoai_chi_giu_chu_so_ca_khi_co_va_khong_co_ocr():
    values = {
        "ChuHoSo_HoTen": "HOÀNG THỊ A",
        "ChuHoSo_SoDinhDanh": "031050000001",
        "ChuHoSo_DienThoai": "0367.000.001",
    }
    data, _ = _run_owner_mode(values)
    assert data["data[phoneNumber]"] == "0367000001"

    ocr = "1. Họ và tên: HOÀNG THỊ A\n2. Số định danh: 031050000001\n6. Số điện thoại: 0367.000.001"
    fields, _ = mapper.enrich(_fields(values), {"submitterMode": "owner_as_submitter", "_ocr_text": ocr})
    data = {f["name"]: f["value"] for f in fields}
    assert data["data[phoneNumber]"] == "0367000001"


# Mẫu số 01 NĐ 176/2025: "I. Thông tin chung" → "1. Đối tượng hưởng" (chủ hồ sơ) +
# "2. Thông tin người giám hộ"; giới tính + SĐT chỉ có trên tờ khai, giấy ủy quyền không có.
_TO_KHAI_MAU_MOI = """Mẫu số 01
TỜ KHAI ĐỀ NGHỊ TRỢ CẤP XÃ HỘI, TRỢ CẤP HƯU TRÍ XÃ HỘI
☑ Người cao tuổi đề nghị hưởng trợ cấp hưu trí xã hội khai mục I, mục II.2 và mục III.
I. Thông tin chung
1. Đối tượng hưởng trợ cấp xã hội, trợ cấp hưu trí xã hội
1.1. Họ và tên: Trần Thị Mẫu
Số căn cước/Số định danh cá nhân: 056150000111 ngày cấp 01/02/2022
Nơi cấp: Cục trưởng cục cảnh sát quản lý hành chính về trật tự xã hội
Ngày sinh: 03/04/1950 Giới tính: Nữ Dân tộc: Kinh
1.2. Nơi cư trú: 12 Lê Lợi, Nha Trang - Khánh Hòa
1.3. Nơi ở hiện nay (Ghi cụ thể): 12 Lê Lợi - Nha Trang - KH
1.4. Số điện thoại: 0905111222
1.5. Thẻ BHYT: □ Không ☑ Có
1.6. Chính sách đang hưởng hằng tháng (nếu có):
□ Lương hưu (Mức 0 đồng/tháng. Hưởng từ tháng / )
2. Thông tin người giám hộ
2.1. Họ và tên: Lê Văn Giám
Số căn cước/Số định danh cá nhân: 056085000222 ngày cấp 10/05/2025
Nơi cấp: Bộ Công an
Ngày sinh: 07/08/1985 Giới tính: Nam Dân tộc: Kinh
2.2. Nơi cư trú: 12 Lê Lợi - Nha Trang - Khánh Hòa

───── Trang 2/4 ─────
2.4. Số điện thoại:...0905333444....
2.5. Mối quan hệ với người đề nghị hưởng chính sách: con trai
II. Thông tin đề nghị hưởng trợ cấp xã hội, trợ cấp hưu trí xã hội
- Ngày sinh: .... / .... / .... Giới tính: .... Dân tộc: ....
III. Phương thức nhận kinh phí trợ cấp
- Họ và tên: Lê Văn Giám
- Ngày sinh: 07/08/1985 Giới tính: Nữ Dân tộc: Kinh"""

_GIAY_UY_QUYEN = """GIẤY ỦY QUYỀN
I. NGƯỜI ỦY QUYỀN:
Tôi tên là : Trần Thị Mẫu - Sinh ngày 03/04/1950
Số CCCD : 056150000111 cấp ngày 01/02/2022 tại Cục cảnh sát quản lý hành chính về trật tự xã hội.
II. NGƯỜI ĐƯỢC ỦY QUYỀN:
Ông : Lê Văn Giám - Sinh ngày 07/08/1985
Số căn cước: 056085000222 cấp ngày 10/05/2025 tại Bộ công an."""

_OCR_MAU_MOI = _GIAY_UY_QUYEN + "\n\n---\n\n" + _TO_KHAI_MAU_MOI

_CHU_HO_SO_MAU_MOI = {
    "ChuHoSo_HoTen": "Trần Thị Mẫu",
    "ChuHoSo_SoDinhDanh": "056150000111",
    "ChuHoSo_NgaySinh": "03/04/1950",
    "ChuHoSo_GioiTinh": "Nữ",
    "ChuHoSo_DienThoai": "0905111222",
    "ChuHoSo_NoiCap": "Cục Cảnh sát quản lý hành chính về trật tự xã hội",
}
_NGUOI_NOP_MAU_MOI = {
    "NguoiNop_HoTen": "Lê Văn Giám",
    "NguoiNop_SoDinhDanh": "056085000222",
    "NguoiNop_GioiTinh": "Nam",
    "NguoiNop_DienThoai": "0905333444",
    "NguoiNop_NoiCap": "Bộ Công an",
}


def test_mau_moi_owner_mode_dien_gioi_tinh_va_sdt_nguoi_nop():
    fields, _ = mapper.enrich(
        _fields(_CHU_HO_SO_MAU_MOI),
        {"submitterMode": "owner_as_submitter", "_ocr_text": _OCR_MAU_MOI},
    )
    data = {f["name"]: f["value"] for f in fields}
    assert data["data[fullname]"] == "TRẦN THỊ MẪU"  # theo tờ khai: người trên giấy → in hoa
    assert data["data[gender]"] == "Nữ"
    assert data["data[phoneNumber]"] == "0905111222"


def test_mau_moi_nguoi_nop_khong_khop_van_dien_gioi_tinh_sdt_chu_ho_so():
    data, warnings = _run(
        {**_CHU_HO_SO_MAU_MOI, **_NGUOI_NOP_MAU_MOI},
        {**_context("Người Khác", "001200000999"), "_ocr_text": _OCR_MAU_MOI},
    )
    assert data["data[isOwnerDossierCheck]"] is False
    assert data["data[ownerGender]"] == "Nữ"
    assert data["data[ownerPhoneNumber]"] == "0905111222"
    # Giấy ủy quyền có "Số căn cước … tại Bộ công an" của người được ủy quyền: không ép nơi cấp chủ hồ sơ.
    assert data["data[ownerIdIssuePlace]"] == "Cục Cảnh sát quản lý hành chính về trật tự xã hội"
    assert "data[fullname]" not in data
    assert warnings


def test_mau_moi_nguoi_giam_ho_khop_ui_lay_gioi_tinh_sdt_dung_khoi_2():
    data, warnings = _run(
        {**_CHU_HO_SO_MAU_MOI, **_NGUOI_NOP_MAU_MOI},
        {**_context("Lê Văn Giám", "056085000222"), "_ocr_text": _OCR_MAU_MOI},
    )
    assert data["data[fullname]"] == "Lê Văn Giám"
    assert data["data[gender]"] == "Nam"
    assert data["data[phoneNumber]"] == "0905333444"
    assert data["data[idIssuePlace]"] == "Bộ Công an"
    assert data["data[ownerGender]"] == "Nữ"
    assert data["data[ownerPhoneNumber]"] == "0905111222"
    assert not warnings

    # Giới tính "Nữ" ở mục III (người nhận tiền) không được tính là bằng chứng của người giám hộ.
    data, _ = _run(
        {**_CHU_HO_SO_MAU_MOI, **_NGUOI_NOP_MAU_MOI, "NguoiNop_GioiTinh": "Nữ"},
        {**_context("Lê Văn Giám", "056085000222"), "_ocr_text": _OCR_MAU_MOI},
    )
    assert "data[gender]" not in data


def test_mau_moi_requester_context_khoanh_khoi_giam_ho_va_lien_he_chu_ho_so():
    context = asyncio.run(
        runner._requester_context(
            [{"text": _GIAY_UY_QUYEN}, {"text": _TO_KHAI_MAU_MOI}],
            _context("Lê Văn Giám", "056085000222"),
        )
    )
    assert 'document="2" section="II"' in context
    assert "2.4. Số điện thoại:...0905333444" in context
    assert "<owner_primary_ocr>" in context
    assert "1.2. Nơi cư trú: 12 Lê Lợi, Nha Trang - Khánh Hòa" in context
    assert "1.4. Số điện thoại: 0905111222" in context
    assert "Phương thức nhận kinh phí" not in context
    assert "Lương hưu" not in context


_OWNER_FORM_OCR = """Mẫu số 01
TỜ KHAI ĐỀ NGHỊ TRỢ CẤP XÃ HỘI, TRỢ CẤP HƯU TRÍ XÃ HỘI
I. Thông tin chung
1. Đối tượng hưởng trợ cấp xã hội, trợ cấp hưu trí xã hội
1.1. Họ và tên: NGƯỜI HƯỞNG B
Số căn cước/Số định danh cá nhân: 012050000002, ngày cấp 01/02/2022
Ngày sinh: 03/04/1948 Giới tính: Nam
II. Thông tin đề nghị hưởng trợ cấp xã hội, trợ cấp hưu trí xã hội"""

_REQUESTER_FRONT = """CĂN CƯỚC CÔNG DÂN
Citizen Identity Card
Số / No : 001200000123
Họ và tên / Full name
NGƯỜI NỘP C
Ngày sinh / Date of birth: 05/06/2000
Giới tính / Sex: Nam Quốc tịch / Nationality: Việt Nam"""

_REQUESTER_BACK = """Đặc điểm nhận dạng / Personal identification
Nốt ruồi dưới mắt phải
Ngày, tháng, năm / Date, month, year 07/08/2021
CỤC TRƯỞNG CỤC CẢNH SÁT
QUẢN LÝ HÀNH CHÍNH VỀ TRẬT TỰ XÃ HỘI
IDVNM2000001237001200000123<<9
0006052M3006059VNM<<<<<<<<<<<<4"""


def _nop_thay_values() -> dict:
    return {
        "ChuHoSo_HoTen": "NGƯỜI HƯỞNG B",
        "ChuHoSo_SoDinhDanh": "012050000002",
        "NguoiNop_HoTen": "NGƯỜI NỘP C",
        "NguoiNop_SoDinhDanh": "001200000123",
        "NguoiNop_NgayCap": "07/08/2021",
        "NguoiNop_NoiCap": "Cục Cảnh sát quản lý hành chính về trật tự xã hội",
    }


def test_mat_sau_cccd_nguoi_nop_cho_ngay_cap_va_noi_cap():
    data, _ = _run(
        _nop_thay_values(),
        {
            **_context("Người Nộp C", "001200000123"),
            "_ocr_text": "\n---\n".join(
                [_REQUESTER_FRONT, _REQUESTER_BACK, _OWNER_FORM_OCR]
            ),
        },
    )

    assert data["data[isOwnerDossierCheck]"] is False
    assert data["data[identityDate]"] == "07/08/2021"
    assert data["data[idIssuePlace]"] == (
        "Cục Cảnh sát quản lý hành chính về trật tự xã hội"
    )
    assert "data[ownerIdentityDate]" not in data or (
        data["data[ownerIdentityDate]"] != "07/08/2021"
    )


def test_mat_sau_cccd_mrz_nguoi_khac_khong_cho_ngay_cap():
    back_nguoi_khac = _REQUESTER_BACK.replace(
        "IDVNM2000001237001200000123<<9",
        "IDVNM2000009997001200000999<<9",
    )
    data, _ = _run(
        _nop_thay_values(),
        {
            **_context("Người Nộp C", "001200000123"),
            "_ocr_text": "\n---\n".join(
                [_REQUESTER_FRONT, back_nguoi_khac, _OWNER_FORM_OCR]
            ),
        },
    )

    assert "data[identityDate]" not in data
    assert "data[idIssuePlace]" not in data


def test_mat_sau_cccd_mrz_roi_nhan_khi_ngay_sau_mat_truoc():
    back_khong_mrz = "\n".join(
        line for line in _REQUESTER_BACK.splitlines()
        if not line.startswith(("IDVNM", "0006"))
    )
    data, _ = _run(
        _nop_thay_values(),
        {
            **_context("Người Nộp C", "001200000123"),
            "_ocr_text": "\n---\n".join(
                [_REQUESTER_FRONT, back_khong_mrz, _OWNER_FORM_OCR]
            ),
        },
    )

    assert data["data[identityDate]"] == "07/08/2021"


def test_noi_cap_viet_tat_tren_to_khai_van_nhan_ten_day_du():
    ocr = _OWNER_FORM_OCR.replace(
        "Ngày sinh: 03/04/1948",
        "Nơi cấp: Cục CSQLHC về TT.XH\nNgày sinh: 03/04/1948",
    )
    data, _ = _run(
        {
            "ChuHoSo_HoTen": "NGƯỜI HƯỞNG B",
            "ChuHoSo_SoDinhDanh": "012050000002",
            "ChuHoSo_NgayCap": "01/02/2022",
            "ChuHoSo_NoiCap": "Cục Cảnh sát quản lý hành chính về trật tự xã hội",
        },
        {"submitterMode": "owner_as_submitter", "_ocr_text": ocr},
    )

    assert data["data[identityDate]"] == "01/02/2022"
    assert data["data[idIssuePlace]"] == (
        "Cục Cảnh sát quản lý hành chính về trật tự xã hội"
    )


def test_noi_cap_ocr_doc_cuc_thanh_cap_van_nhan_csqlhc():
    ocr = _OWNER_FORM_OCR.replace(
        "Ngày sinh: 03/04/1948",
        "Nơi cấp: ...Cấp CSQL HC về TT XH\nNgày sinh: 03/04/1948",
    )
    data, _ = _run(
        {
            "ChuHoSo_HoTen": "NGƯỜI HƯỞNG B",
            "ChuHoSo_SoDinhDanh": "012050000002",
            "ChuHoSo_NoiCap": "Cục Cảnh sát quản lý hành chính về trật tự xã hội",
        },
        {"submitterMode": "owner_as_submitter", "_ocr_text": ocr},
    )

    assert data["data[idIssuePlace]"] == (
        "Cục Cảnh sát quản lý hành chính về trật tự xã hội"
    )


def test_noi_cap_khong_co_dong_noi_cap_thi_khong_tu_dien():
    data, _ = _run(
        {
            "ChuHoSo_HoTen": "NGƯỜI HƯỞNG B",
            "ChuHoSo_SoDinhDanh": "012050000002",
            "ChuHoSo_NoiCap": "Cục Cảnh sát quản lý hành chính về trật tự xã hội",
        },
        {"submitterMode": "owner_as_submitter", "_ocr_text": _OWNER_FORM_OCR},
    )

    assert "data[idIssuePlace]" not in data


def test_to_khai_co_giay_uy_quyen_thi_nguoi_nop_la_ben_duoc_uy_quyen_bo_tich():
    """Hồ sơ kèm giấy ủy quyền: cán bộ lấy bên được ủy quyền làm người nộp, bỏ tích; chủ hồ sơ vẫn là người hưởng."""
    proxy = {"UyQuyen_HoTen": "Lý Thị Hiệp", "UyQuyen_SoDinhDanh": "008187000123"}
    fields, _ = mapper.enrich(_fields({**_CHU_HO_SO_MAU_MOI, **proxy}), {"submitterMode": "owner_as_submitter"})
    data = {f["name"]: f["value"] for f in fields}
    assert data["data[isOwnerDossierCheck]"] is False
    assert data["data[fullname]"] == "LÝ THỊ HIỆP" and data["data[identityNumber]"] == "008187000123"
    assert data["data[ownerFullname]"] == "TRẦN THỊ MẪU"
    # Không có giấy ủy quyền → giữ người hưởng làm người nộp + tích.
    fields, _ = mapper.enrich(_fields(_CHU_HO_SO_MAU_MOI), {"submitterMode": "owner_as_submitter"})
    assert {f["name"]: f["value"] for f in fields}["data[isOwnerDossierCheck]"] is True


def test_so_dinh_danh_chi_giu_chu_so_va_ngay_sinh_o_tuong_lai_bi_bo():
    fields, _ = mapper.enrich(_fields({**_CHU_HO_SO_MAU_MOI, "ChuHoSo_SoDinhDanh": "001150000111nbg",
                                       "ChuHoSo_NgaySinh": "20/08/2999"}), {"submitterMode": "owner_as_submitter"})
    data = {f["name"]: f["value"] for f in fields}
    assert data["data[identityNumber]"] == "001150000111"
    assert "data[birthday]" not in data


def test_tai_khoan_khop_gan_thi_lay_ten_so_theo_vneid():
    """Tên trên giấy lệch 1 chữ so với tài khoản, số trùng hẳn → vẫn là chủ tài khoản, họ tên theo VNeID."""
    owner = {**_CHU_HO_SO_MAU_MOI, "ChuHoSo_HoTen": "Trần Thị Mầu"}
    account = _context("TRẦN THỊ MẪU", owner["ChuHoSo_SoDinhDanh"])
    fields, _ = mapper.enrich(_fields(owner), account)
    data = {f["name"]: f["value"] for f in fields}
    assert data["data[isOwnerDossierCheck]"] is True and data["data[fullname]"] == "TRẦN THỊ MẪU"


def test_tieu_de_muc_doc_lech_van_giu_gioi_tinh():
    ocr = ("Mẫu số 01\nV. Thông tin chung\n1. Đối tượng hưởng trợ cấp xã hội, trợ cấp hưu trí xã hội\n"
           "1.1. Họ và tên: Hoàng Văn A\nSố căn cước/Số định danh cá nhân: 031050000001\n"
           "Ngày sinh: 20/10/1950 Giới tính: ...Nam...\n2. Thông tin người giám hộ\n")
    data, _ = _run(
        {"ChuHoSo_HoTen": "Hoàng Văn A", "ChuHoSo_SoDinhDanh": "031050000001", "ChuHoSo_GioiTinh": "Nam"},
        {**_context("Người Nộp Khác", "040203015844"), "submitterMode": "owner_as_submitter", "_ocr_text": ocr},
    )
    assert data["data[gender]"] == "Nam"


def test_ngay_viet_tren_dong_cham_van_la_bang_chung():
    assert mapper._date_with_ocr_evidence("13/08/1951", "Ngày sinh: ..13../8../1951 Giới tính") == "13/08/1951"
    assert mapper._date_with_ocr_evidence("13/08/1951", "Ngày sinh: 13/06/1951") is None


_OCR_THON_DOC_THANH_PHUONG = """TỜ KHAI ĐỀ NGHỊ TRỢ CẤP XÃ HỘI, TRỢ CẤP HƯU TRÍ XÃ HỘI
Kính gửi: Chủ tịch UBND xã -Triệu Cơ
I. Thông tin chung
1. Đối tượng hưởng trợ cấp xã hội, trợ cấp hưu trí xã hội
1.1. Họ và tên: NGUYỄN THỊ HOA
Số căn cước/Số định danh cá nhân: 045151000123, ngày cấp 01/01/2023
1.2. Nơi cư trú: Thượng an phường, Triệu Cơ, Quảng Trị
1.3. Nơi ở hiện nay (Ghi cụ thể): Thượng An Phường, Triệu Lô, Quảng Trị
1.4. Số điện thoại: 0900000123
"""


def test_ten_thon_co_chu_phuong_bi_dua_vao_o_xa_thi_doi_ve_chi_tiet():
    """req_4fe6dd868898: thôn Thượng An Phương bị OCR đọc thành "Thượng an phường", model đưa vào ô xã (không có trong
    danh mục) và bỏ trống chi tiết → mapper lấy xã đứng sau trên dòng nơi cư trú, tên thôn xuống ô địa chỉ."""
    data, _ = _run({
        "ChuHoSo_HoTen": "NGUYỄN THỊ HOA",
        "ChuHoSo_SoDinhDanh": "045151000123",
        "ChuHoSo_NoiCuTru": {"quocGia": "Việt Nam", "tinh": "Quảng Trị", "xa": "Thượng An Phường", "diaChi": ""},
    }, {"_ocr_text": _OCR_THON_DOC_THANH_PHUONG})
    assert data["data[ownerProvince]"] == "Quảng Trị"
    assert data["data[ownerDistrict]"] == "Triệu Cơ"
    assert data["data[ownerAddress]"] == "Thượng an phường"


def test_xa_hop_le_thi_khong_doi_cho_theo_dong_ocr():
    data, _ = _run({
        "ChuHoSo_HoTen": "NGUYỄN THỊ HOA",
        "ChuHoSo_SoDinhDanh": "045151000123",
        "ChuHoSo_NoiCuTru": {"tinh": "Quảng Trị", "xa": "Triệu Cơ", "diaChi": "Thôn Thượng An Phương"},
    }, {"_ocr_text": _OCR_THON_DOC_THANH_PHUONG})
    assert data["data[ownerDistrict]"] == "Triệu Cơ"
    assert data["data[ownerAddress]"] == "Thôn Thượng An Phương"


def test_so_cccd_lech_gioi_tinh_nam_sinh_thi_canh_bao_khong_sua_so():
    """Chữ số 4 mã hoá giới tính + thế kỷ, 5–6 là năm sinh: số OCR chèn / mất một chữ số thì lệch cả hai → cảnh báo."""
    base = {"ChuHoSo_HoTen": "NGUYEN THI A", "ChuHoSo_GioiTinh": "Nữ", "ChuHoSo_NgaySinh": "03/11/1951"}
    data, warnings = _run_owner_mode({**base, "ChuHoSo_SoDinhDanh": "001015100001"})
    assert data["data[identityNumber]"] == "001015100001"
    assert any("không khớp giới tính và năm sinh" in w for w in warnings)

    _, warnings = _run_owner_mode({**base, "ChuHoSo_SoDinhDanh": "001151000001"})
    assert not any("Số CCCD" in w for w in warnings)
