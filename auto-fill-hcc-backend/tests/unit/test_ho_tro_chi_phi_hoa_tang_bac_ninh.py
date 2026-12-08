"""Kiểm thử contract thủ tục hỗ trợ chi phí hỏa táng Bắc Ninh."""

from app.pipelines.ho_tro_chi_phi_hoa_tang_bac_ninh.attach.dinh_kem_khong_tach.planner import build_plan_items
from app.pipelines.ho_tro_chi_phi_hoa_tang_bac_ninh.process.mapper import enrich
from app.procedures.registry import get_attach_pipeline, get_pipeline, get_procedure


def _mapped(values: dict, purpose: str = "registration_form"):
    fields = [{"name": name, "value": value} for name, value in values.items()]
    mapped, warnings = enrich(fields, {"purpose": purpose})
    return {field["name"]: field for field in mapped}, warnings


def test_registration_mapper_separates_deceased_and_arranger_duplicate_labels():
    fields, warnings = _mapped({
        "Don_KinhGui": "Ủy ban nhân dân phường Song Liễu",
        "NguoiChet_HoTen": "NGUYỄN VĂN BÍNH",
        "NguoiChet_NgaySinh": "06/10/1958",
        "NguoiChet_SoDinhDanh": "027058003127",
        "NguoiChet_DiaChiThuongTru": "Song Liễu, Bắc Ninh",
        "NguoiChet_NgayChet": "16/06/2026",
        "KhaiTu_So": "73/2026/TLKT",
        "HoaTang_ThoiGian": "18/06/2026",
        "HoaTang_DiaDiem": "An Lạc Viên Thái Nguyên",
        "NguoiDungRa_HoTen": "NGUYỄN QUÝ KHANH",
        "NguoiDungRa_NgaySinh": "15/11/1984",
        "NguoiDungRa_SoDinhDanh": "027084015679",
        "NguoiDungRa_DiaChiThuongTru": "Song Liễu, Bắc Ninh",
        "NguoiDungRa_SoDienThoai": "0974362688",
        "NguoiDungRa_QuanHeVoiNguoiChet": "Con",
    })

    assert fields["element_75752"]["value"] == "NGUYỄN VĂN BÍNH"
    assert fields["element_75753"]["value"] == "06/10/1958"
    assert fields["element_75756"]["value"] == "027058003127"
    assert fields["element_75767"]["value"] == "NGUYỄN QUÝ KHANH"
    assert fields["element_75768"]["value"] == "15/11/1984"
    assert fields["element_75769"]["value"] == "027084015679"
    assert fields["element_75773"]["value"] == "0974362688"
    assert all(field["comp"] == "bn-input" for field in fields.values())
    assert not warnings


def test_authorized_mapper_requires_real_authorization_document():
    fields, warnings = _mapped({
        "NguoiUyQuyen_HoTen": "PHẠM THỊ HỒNG",
        "NguoiUyQuyen_SoDinhDanh": "027194012345",
    }, "authorized_person")

    assert fields == {}
    assert "Không tìm thấy" in warnings[0]


def test_authorized_mapper_fills_only_authorized_person_block():
    fields, warnings = _mapped({
        "UyQuyen_CoBienBan": True,
        "NguoiUyQuyen_HoTen": "PHẠM THỊ HỒNG",
        "NguoiUyQuyen_NgaySinh": "02/03/1994",
        "NguoiUyQuyen_GioiTinh": "Nữ",
        "NguoiUyQuyen_SoDinhDanh": "027194012345",
        "NguoiUyQuyen_ThuongTru": {
            "quocGia": "Việt Nam",
            "tinh": "Bắc Ninh",
            "xa": "Phường Song Liễu",
            "diaChi": "Khu Thanh Lâm",
        },
        "NguoiDungRa_HoTen": "NGƯỜI KHÁC",
    }, "authorized_person")

    assert fields["doiTuongKhachoTen"]["value"] == "PHẠM THỊ HỒNG"
    assert fields["doiTuongKhacsoDinhDanh"]["value"] == "027194012345"
    assert fields["doiTuongKhactinhThanhId"]["comp"] == "bn-select"
    assert fields["doiTuongKhacphuongXaId"]["value"] == "Phường Song Liễu"
    assert "element_75767" not in fields
    assert not warnings


def test_combined_pdf_routes_once_to_declaration_row():
    raw_files = [{"name": "ho-so-gop.pdf", "type": "application/pdf", "dataUrl": "data:"}]
    ocr_results = [{
        "name": "ho-so-gop.pdf",
        "text": (
            "ĐƠN ĐỀ NGHỊ HỖ TRỢ KINH PHÍ HỎA TÁNG Mẫu số 01\n"
            "HỢP ĐỒNG DỊCH VỤ HỎA TÁNG tại cơ sở hỏa táng\n"
            "TRÍCH LỤC KHAI TỬ"
        ),
    }]

    attachments, classified = build_plan_items(raw_files, ocr_results)

    assert [item["componentName"] for item in attachments] == ["KQ001004"]
    assert [item["fileIndex"] for item in attachments] == [0]
    assert all(item["target"] == "existing" for item in attachments)
    assert classified[0]["labels"] == ["to_khai", "hop_dong_hoa_tang", "trich_luc_khai_tu"]
    assert classified[0]["routeLabel"] == "to_khai"


def test_standalone_authorization_routes_to_declaration_row_with_concrete_name():
    raw_files = [{"name": "uy-quyen.pdf", "type": "application/pdf", "dataUrl": "data:"}]
    ocr_results = [{"name": "uy-quyen.pdf", "text": "BIÊN BẢN ỦY QUYỀN nhận hỗ trợ chi phí hỏa táng"}]

    attachments, _ = build_plan_items(raw_files, ocr_results)

    assert attachments[0]["target"] == "existing"
    assert attachments[0]["componentName"] == "KQ001004"
    assert attachments[0]["documentName"] == "Biên bản ủy quyền nhận hỗ trợ hỏa táng"
    assert attachments[0]["documentName"] != "Tài liệu bổ sung"


def test_standalone_contract_routes_to_contract_row():
    raw_files = [{"name": "hop-dong.pdf", "type": "application/pdf", "dataUrl": "data:"}]
    ocr_results = [{
        "name": "hop-dong.pdf",
        "text": "HỢP ĐỒNG DỊCH VỤ HỎA TÁNG ký với cơ sở hỏa táng",
    }]

    attachments, classified = build_plan_items(raw_files, ocr_results)

    assert len(attachments) == 1
    assert attachments[0]["componentName"] == "KQ001005"
    assert attachments[0]["detectedType"] == "hop_dong_hoa_tang"
    assert classified[0]["routeLabel"] == "hop_dong_hoa_tang"


def test_contract_mixed_with_identity_document_routes_to_declaration_row():
    raw_files = [{"name": "hop-dong-va-cccd.pdf", "type": "application/pdf", "dataUrl": "data:"}]
    ocr_results = [{
        "name": "hop-dong-va-cccd.pdf",
        "text": "HỢP ĐỒNG DỊCH VỤ HỎA TÁNG\nCĂN CƯỚC CÔNG DÂN Citizen Identity Card",
    }]

    attachments, classified = build_plan_items(raw_files, ocr_results)

    assert len(attachments) == 1
    assert attachments[0]["componentName"] == "KQ001004"
    assert classified[0]["labels"] == ["hop_dong_hoa_tang", "cccd"]
    assert classified[0]["routeLabel"] == "to_khai"


def test_loose_documents_all_route_to_declaration_except_standalone_contract():
    raw_files = [
        {"name": "to-khai.pdf", "type": "application/pdf", "dataUrl": "data:"},
        {"name": "cccd.pdf", "type": "application/pdf", "dataUrl": "data:"},
        {"name": "khai-tu.pdf", "type": "application/pdf", "dataUrl": "data:"},
        {"name": "hoa-don.pdf", "type": "application/pdf", "dataUrl": "data:"},
        {"name": "hop-dong.pdf", "type": "application/pdf", "dataUrl": "data:"},
        {"name": "khong-ro.pdf", "type": "application/pdf", "dataUrl": "data:"},
    ]
    ocr_results = [
        {"name": "to-khai.pdf", "text": "ĐƠN ĐỀ NGHỊ HỖ TRỢ KINH PHÍ HỎA TÁNG Mẫu số 01"},
        {"name": "cccd.pdf", "text": "CĂN CƯỚC CÔNG DÂN Citizen Identity Card"},
        {"name": "khai-tu.pdf", "text": "TRÍCH LỤC KHAI TỬ"},
        {"name": "hoa-don.pdf", "text": "HÓA ĐƠN THANH TOÁN DỊCH VỤ HỎA TÁNG"},
        {"name": "hop-dong.pdf", "text": "HỢP ĐỒNG DỊCH VỤ HỎA TÁNG"},
        {"name": "khong-ro.pdf", "text": "Tài liệu kèm theo"},
    ]

    attachments, _ = build_plan_items(raw_files, ocr_results)

    assert len(attachments) == len(raw_files)
    assert [item["fileIndex"] for item in attachments] == list(range(len(raw_files)))
    assert [item["componentName"] for item in attachments] == [
        "KQ001004",
        "KQ001004",
        "KQ001004",
        "KQ001004",
        "KQ001005",
        "KQ001004",
    ]


def test_registry_exposes_complete_three_step_procedure_contract():
    key = "ho-tro-chi-phi-hoa-tang-bac-ninh"
    procedure = get_procedure(key)

    assert procedure is not None
    assert procedure["mode"] == "agent"
    assert procedure["hasAttachmentStep"] is True
    assert "maThuTucHanhChinh=1.014582" in procedure["detect"]["urlIncludes"]
    assert get_pipeline(key) is not None
    assert get_attach_pipeline(key) is not None


_UY_QUYEN = {
    "UyQuyen_CoBienBan": True,
    "NguoiUyQuyen_HoTen": "NGUYỄN THỊ LAN",
    "NguoiUyQuyen_NgaySinh": "05/06/1990",
    "NguoiUyQuyen_SoDinhDanh": "027190000011",
    "NguoiUyQuyen_NgayCap": "20/04/2021",
    "NguoiUyQuyen_NoiCap": "Cục Cảnh sát QLHC về TTXH",
    "NguoiUyQuyen_DiaChiThuongTru": "TDP Phúc Sơn, Vũ Ninh, Bắc Ninh",
    "NguoiUyQuyen_QuanHeVoiNguoiChet": "Con gái",
}
_HOP_DONG = {
    "NguoiChet_HoTen": "NGUYỄN VĂN BÌNH",
    "NguoiDungRa_HoTen": "Trần Văn Hải",
    "NguoiDungRa_SoDinhDanh": "027058000022",
    "NguoiDungRa_NgayCap": "10/04/2021",
    "NguoiDungRa_NoiCap": "Cục Cảnh sát QLHC về TTXH",
    "NguoiDungRa_DiaChiThuongTru": "phường Vũ Ninh, thành phố Bắc Ninh",
    "NguoiDungRa_SoDienThoai": "0912000333",
    "NguoiDungRa_QuanHeVoiNguoiChet": "Thân nhân",
    "NguoiDungRa_SoTaiKhoan": "109000000123",
    "NguoiDungRa_NganHang": "VietinBank",
}


def test_co_bien_ban_uy_quyen_thi_muc_ii_la_ben_uy_quyen():
    # req_d2dc3f07c0a6: hợp đồng / hóa đơn đứng tên Trần Văn Hải, Biên bản ủy quyền ghi bên ủy quyền là con gái.
    fields, warnings = _mapped({**_HOP_DONG, **_UY_QUYEN})

    assert fields["element_75752"]["value"] == "NGUYỄN VĂN BÌNH"
    assert fields["element_75767"]["value"] == "NGUYỄN THỊ LAN"
    assert fields["element_75768"]["value"] == "05/06/1990"
    assert fields["element_75769"]["value"] == "027190000011"
    assert fields["element_75770"]["value"] == "20/04/2021"
    assert fields["element_75772"]["value"] == "TDP Phúc Sơn, Vũ Ninh, Bắc Ninh"
    assert fields["element_75776"]["value"] == "Con gái"
    # Số điện thoại của người đứng tên hợp đồng không mượn cho bên ủy quyền; tài khoản vẫn theo nguồn cũ.
    assert "element_75773" not in fields
    assert fields["element_75774"]["value"] == "109000000123"
    assert not warnings


def test_bien_ban_chi_co_dia_chi_dang_object_thi_ghep_chuoi():
    values = {**_HOP_DONG, **_UY_QUYEN, "NguoiUyQuyen_DiaChiThuongTru": ""}
    values["NguoiUyQuyen_ThuongTru"] = {"quocGia": "Việt Nam", "tinh": "Bắc Ninh", "xa": "Phường Vũ Ninh",
                                        "diaChi": "TDP Phúc Sơn"}
    fields, _ = _mapped(values)

    assert fields["element_75772"]["value"] == "TDP Phúc Sơn, Phường Vũ Ninh, Bắc Ninh"


def test_khong_co_bien_ban_hoac_thieu_cccd_ben_uy_quyen_thi_giu_nguoi_dung_ra():
    fields, _ = _mapped({**_HOP_DONG, **_UY_QUYEN, "UyQuyen_CoBienBan": False})
    assert fields["element_75767"]["value"] == "Trần Văn Hải"
    assert fields["element_75773"]["value"] == "0912000333"

    fields, _ = _mapped({**_HOP_DONG, **_UY_QUYEN, "NguoiUyQuyen_SoDinhDanh": ""})
    assert fields["element_75767"]["value"] == "Trần Văn Hải"


def test_nut_nguoi_uy_quyen_van_dien_khoi_rieng():
    fields, warnings = _mapped({**_HOP_DONG, **_UY_QUYEN}, "authorized_person")

    assert fields["doiTuongKhachoTen"]["value"] == "NGUYỄN THỊ LAN"
    assert "element_75767" not in fields
    assert not warnings


_BANG_KET = (
    "BIÊN BẢN ỦY QUYỀN\n1. Bên ủy quyền:\n| TT | Họ và tên | Nơi cư trú |\n|---|---|---|\n"
    + "| | | |\n" * 20
)


def test_ocr_ket_lap_dong_bang_trong_thi_doc_lai_theo_dai(monkeypatch):
    import asyncio

    from app.services import ocr

    calls = {}

    async def fake_ocr_per_file(files, **_kw):
        return [{"name": f["name"], "text": _BANG_KET if "uy" in f["name"] else "TRÍCH LỤC KHAI TỬ",
                 "provider": "tiengnoi"} for f in files]

    def fake_render(raw, mime, pages):
        calls["render"] = (raw, mime, pages)
        return {0: [b"a", b"b", b"c"]}

    async def fake_uncached(files, *, classify):
        calls["strips"] = [f["name"] for f in files]
        return [
            {"text": "BIÊN BẢN ỦY QUYỀN\n| 1 | Nguyễn Thị Lan | TDP Phúc Sơn | 027190000011 |"},
            {"text": "2. Bên được ủy quyền: Trần Thị Mai"},
            {"text": "Bên ủy quyền (Ký, ghi rõ họ tên)"},
        ]

    monkeypatch.setattr(ocr, "ocr_per_file", fake_ocr_per_file)
    monkeypatch.setattr(ocr, "_render_strips", fake_render)
    monkeypatch.setattr(ocr, "_run_uncached", fake_uncached)
    files = [
        {"name": "uy quyen.pdf", "type": "application/pdf", "dataUrl": "data:application/pdf;base64,JVBERg=="},
        {"name": "tlkt.pdf", "type": "application/pdf", "dataUrl": "data:application/pdf;base64,JVBERg=="},
    ]
    results = asyncio.run(ocr.ocr_per_file_doc_lai_bang_lap(files))

    assert calls["render"] == (b"%PDF", "application/pdf", [0])
    assert len(calls["strips"]) == 3
    assert "Nguyễn Thị Lan" in results[0]["text"]
    assert "Trần Thị Mai" in results[0]["text"]
    assert not ocr.stuck_on_empty_rows(results[0]["text"])
    assert results[1]["text"] == "TRÍCH LỤC KHAI TỬ"


def test_ocr_nhieu_trang_chi_doc_lai_trang_ket(monkeypatch):
    import asyncio

    from app.services import ocr

    text = "───── Trang 1/2 ─────\nCĂN CƯỚC\n\n───── Trang 2/2 ─────\n" + _BANG_KET
    seen = {}

    async def fake_ocr_per_file(files, **_kw):
        return [{"name": "x.pdf", "text": text, "provider": "tiengnoi"}]

    def fake_render(raw, mime, pages):
        seen["pages"] = pages
        return {1: [b"a", b"b", b"c"]}

    async def fake_uncached(files, *, classify):
        return [{"text": "| 1 | Nguyễn Thị Lan |"}, {"text": "Bên được ủy quyền"}, {"text": ""}]

    monkeypatch.setattr(ocr, "ocr_per_file", fake_ocr_per_file)
    monkeypatch.setattr(ocr, "_render_strips", fake_render)
    monkeypatch.setattr(ocr, "_run_uncached", fake_uncached)
    out = asyncio.run(ocr.ocr_per_file_doc_lai_bang_lap(
        [{"name": "x.pdf", "type": "application/pdf", "dataUrl": "data:application/pdf;base64,JVBERg=="}]))[0]["text"]

    assert seen["pages"] == [1]
    assert out.startswith("───── Trang 1/2 ─────\nCĂN CƯỚC")
    assert "───── Trang 2/2 ─────\n| 1 | Nguyễn Thị Lan |" in out


def test_bang_trong_it_dong_khong_coi_la_ket():
    from app.services import ocr

    assert not ocr.stuck_on_empty_rows("| TT | Họ tên |\n" + "| | |\n" * 5)
    assert ocr.stuck_on_empty_rows("| TT | Họ tên |\n" + "| | |\n\n" * 12)


def test_duong_cat_dai_roi_vao_khe_trang_khong_cat_doi_dong_chu():
    from types import SimpleNamespace

    from app.services import ocr

    width, height = 50, 300
    rows = []
    for y in range(height):
        # Dòng chữ tối kín 85..115 và 180..215 (đè lên mốc 1/3 = 100 và 2/3 = 200); còn lại chỉ có một vạch dọc.
        dark = 85 <= y <= 115 or 180 <= y <= 215
        rows.append(bytes([0] * width) if dark else bytes([0] + [255] * (width - 1)))
    gray = SimpleNamespace(width=width, height=height, stride=width, samples=b"".join(rows))

    cuts = [round(c * height) for c in ocr._cut_rows(gray, window=0.08)]

    assert not (85 <= cuts[0] <= 115) and abs(cuts[0] - 100) <= 24
    assert not (180 <= cuts[1] <= 215) and abs(cuts[1] - 200) <= 24


def test_dia_chi_muc_ii_theo_o_noi_cu_tru_bien_ban_khong_theo_cccd_cu():
    # LLM thay nơi cư trú trên biên bản bằng nơi thường trú in trên CCCD 2021.
    values = {
        **_HOP_DONG, **_UY_QUYEN,
        "NguoiUyQuyen_NoiCuTruBienBan": "TDP Phúc Sơn",
        "NguoiUyQuyen_DiaChiThuongTru": "Khu Công Bình, Vũ Ninh, Thành phố Bắc Ninh, Bắc Ninh",
        "NguoiUyQuyen_ThuongTru": {"quocGia": "Việt Nam", "tinh": "Bắc Ninh", "xa": "Phường Vũ Ninh",
                                   "diaChi": "Khu Công Bình"},
    }
    fields, _ = _mapped(values)
    assert fields["element_75772"]["value"] == "TDP Phúc Sơn, Phường Vũ Ninh, Bắc Ninh"

    fields, _ = _mapped(values, "authorized_person")
    assert fields["doiTuongKhacdiaChiChiTiet"]["value"] == "TDP Phúc Sơn"

    # Không có object xã / tỉnh: lấy phần sau dấu phẩy đầu của chuỗi cũ.
    fields, _ = _mapped({**values, "NguoiUyQuyen_ThuongTru": None})
    assert fields["element_75772"]["value"] == "TDP Phúc Sơn, Vũ Ninh, Thành phố Bắc Ninh, Bắc Ninh"

    # Chuỗi đã chứa ô biên bản thì giữ nguyên.
    fields, _ = _mapped({**values, "NguoiUyQuyen_DiaChiThuongTru": "TDP Phúc Sơn, phường Vũ Ninh, tỉnh Bắc Ninh"})
    assert fields["element_75772"]["value"] == "TDP Phúc Sơn, phường Vũ Ninh, tỉnh Bắc Ninh"
