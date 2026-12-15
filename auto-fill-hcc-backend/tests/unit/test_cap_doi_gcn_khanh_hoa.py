import asyncio
import re
from types import SimpleNamespace

import pytest

from app.pipelines._shared import fold
from app.pipelines.cap_doi_gcn_khanh_hoa.attach import planner
from app.pipelines.cap_doi_gcn_khanh_hoa.attach.prompt import SYSTEM_PROMPT
from app.pipelines.cap_doi_gcn_khanh_hoa.process import mapper
from app.pipelines.cap_doi_gcn_khanh_hoa.process.prompt import EXTRA_RULES
from app.pipelines.cap_doi_gcn_khanh_hoa.process.runner import apply_printed_fallback
from app.pipelines.cap_doi_gcn_khanh_hoa.process.schema import ALLOWED
from app.procedures.ke_khai_links import KE_KHAI_LINKS, procedure_province_slugs
from app.procedures.registry import PROCEDURES, get_attach_pipeline, get_pipeline, get_procedure

_KEY = "cap-doi-gcn-khanh-hoa"

# Cột "Tên giấy tờ" của 4 dòng thành phần hồ sơ trên cổng Khánh Hòa, đúng thứ tự DOM (file mapping, Phần IV).
_ROWS = [
    "(2) Bản gốc Giấy chứng nhận đã cấp.",
    "Giấy chứng nhận quyền sử dụng đất; Giấy chứng nhận quyền sở hữu nhà ở và quyền sử dụng đất ở; Giấy chứng nhận "
    "quyền sở hữu nhà ở; Giấy chứng nhận quyền sở hữu công trình xây dựng; Giấy chứng nhận quyền sử dụng đất, quyền sở "
    "hữu nhà ở và tài sản khác gắn liền với đất; Giấy chứng nhận quyền sử dụng đất, quyền sở hữu tài sản gắn liền với "
    "đất",
    "(3) Mảnh trích đo bản đồ địa chính thửa đất đối với trường hợp trích đo địa chính thửa đất mà ranh giới thửa đất "
    "không thay đổi hoặc trường hợp cấp đổi Giấy chứng nhận mà người sử dụng đất có nhu cầu đo đạc để xác định lại "
    "kích thước các cạnh, diện tích của thửa đất.",
    "(1) Đơn đăng ký biến động đất đai, tài sản gắn liền với đất theo Mẫu số 18 ban hành kèm theo Nghị định số "
    "151/2025/NĐ-CP. Trường hợp hộ gia đình có yêu cầu ghi đầy đủ tên thành viên có chung quyền sử dụng đất của hộ gia "
    "đình thì trong Đơn đăng ký biến động đất đai, tài sản gắn liền với đất phải thể hiện thông tin các thành viên có "
    "chung quyền sử dụng đất của hộ gia đình.",
]
_PAGE_TITLE = (
    "Cấp đổi Giấy chứng nhận quyền sử dụng đất, quyền sở hữu tài sản gắn liền với đất. Quy trình: 1.012783-1.1 - Cấp "
    "đổi Giấy chứng nhận quyền sử dụng đất, quyền sở hữu tài sản gắn liền với đất - Đối với trường hợp còn lại."
)


def _fe_fold(value: str) -> str:
    """Như foldChoiceText của FE: bỏ dấu, gộp mọi dấu gạch cùng khoảng trắng quanh nó thành một khoảng trắng."""
    return re.sub(r"\s+", " ", re.sub(r"\s*[-–—]+\s*", " ", fold(value))).strip()


def _fe_matches(row_text: str, name: str) -> bool:
    row, want = _fe_fold(row_text), _fe_fold(name)
    return row == want or want in row or row in want


def _fe_find_row(name: str, index: int) -> int | None:
    """Như findAttachmentRowByComponent của FE: dòng theo STT trước, không khớp tên mới dò dòng khớp đầu tiên."""
    if 1 <= index <= len(_ROWS) and _fe_matches(_ROWS[index - 1], name):
        return index
    return next((stt for stt, row in enumerate(_ROWS, start=1) if _fe_matches(row, name)), None)


def _files(names: list[str]) -> list[dict]:
    return [{"name": name, "type": "application/pdf"} for name in names]


def _facts(**values) -> list[dict]:
    return [{"name": name, "value": value} for name, value in values.items()]


def _values(fields: list[dict]) -> dict:
    return {item["name"]: item["value"] for item in fields}


# --------------------------------------------------------------------------------------
# ĐÍNH KÈM (attp-row 4 dòng + nút Thêm giấy tờ)
# --------------------------------------------------------------------------------------
def test_sample_bundle_routes_like_attachment_mapping():
    """Ánh xạ hồ sơ: file GCN (bìa + thửa + trang bổ sung) nguyên khối -> dòng 1, Đơn -> dòng 4, dòng 2 bỏ trống,
    dòng 3 tick sẵn mà hồ sơ không có trích đo -> nhắc cán bộ."""
    attachments, warnings, classified = planner.build_plan_items(
        _files(["gcn.pdf", "don.pdf"]), None, {0: ["gcn"], 1: ["don_bien_dong"]}
    )
    assert [(item["componentIndex"], item["fileName"]) for item in attachments] == [(1, "gcn.pdf"), (4, "don.pdf")]
    assert all(item["target"] == "attp-row" and "loaiBan" not in item for item in attachments)
    assert [_fe_find_row(item["componentName"], item["componentIndex"]) for item in attachments] == [1, 4]
    assert [item["componentIndex"] for item in classified] == [1, 4]
    assert len(warnings) == 1 and "Dòng 3" in warnings[0] and "bỏ tick" in warnings[0]


def test_component_name_resolves_to_its_own_row_on_fe():
    rows = {route["row"] for route in planner._ROUTES.values()}
    assert rows == {1, 3, 4}  # dòng 2 cùng loại GCN với dòng 1: không đính
    for doc_type, route in planner._ROUTES.items():
        assert _fe_find_row(route["name"], route["row"]) == route["row"], doc_type
        # Dò theo tên (khi FE lệch STT) cũng ra đúng dòng.
        assert _fe_find_row(route["name"], 99) == route["row"], doc_type
    assert _fe_find_row(planner._ADD_DOCUMENT["componentName"], 99) is None


def test_trich_do_file_goes_to_row_three_and_silences_reminder():
    attachments, warnings, _classified = planner.build_plan_items(
        _files(["gcn.pdf", "trich-do.pdf", "don.pdf"]), None,
        {0: ["gcn"], 1: ["manh_trich_do"], 2: ["don_bien_dong"]},
    )
    assert [item["componentIndex"] for item in attachments] == [1, 3, 4]
    assert warnings == []


def test_bundle_file_stays_whole_on_highest_priority_place():
    attachments, warnings, classified = planner.build_plan_items(
        _files(["tat-ca.pdf"]), None, {0: ["gcn", "don_bien_dong", "identity", "manh_trich_do"]}
    )
    assert [item["componentIndex"] for item in attachments] == [4]
    assert classified[0]["docTypes"] == ["gcn", "don_bien_dong", "identity", "manh_trich_do"]
    assert len(warnings) == 1
    assert "dòng 1" in warnings[0] and "dòng 3" in warnings[0] and "nhân thân" not in warnings[0]


def test_authorization_goes_to_add_dialog_with_don_row_fallback():
    attachments, warnings, _classified = planner.build_plan_items(
        _files(["gcn.pdf", "don.pdf", "uq.pdf"]), None,
        {0: ["gcn"], 1: ["don_bien_dong"], 2: ["authorization", "identity"]},
    )
    uq = attachments[2]
    assert uq["target"] == "add-document-dialog" and uq["needsAddComponent"] is True
    assert "componentIndex" not in uq
    assert _fe_find_row(uq["fallbackComponentName"], 4) == 4
    assert uq["formOptionHints"][0] == uq["componentName"] == "Giấy ủy quyền"
    assert not any("uq.pdf" in warning for warning in warnings)


def test_missing_gcn_and_don_are_reminded_but_empty_upload_is_silent():
    _attachments, warnings, _classified = planner.build_plan_items(_files(["cccd.pdf"]), None, {0: ["identity"]})
    assert len(warnings) == 3
    assert "Bản gốc Giấy chứng nhận" in warnings[0] and "Đơn đăng ký biến động" in warnings[2]
    assert planner.build_plan_items([], None, {}) == ([], [], [])


def test_unknown_routed_to_don_row_named_by_file_stem_without_llm_title():
    attachments, warnings, classified = planner.build_plan_items(
        _files(["gcn.pdf", "la.pdf", "trong.pdf"]), None, {0: ["gcn"], 1: "abc"}
    )
    assert [item["componentIndex"] for item in attachments] == [1, 4, 4]
    assert [item["documentName"] for item in attachments[1:]] == ["la", "trong"]
    assert sum("Chưa nhận diện chắc" in warning for warning in warnings) == 2
    assert [item["source"] for item in classified] == ["llm", "llm", "unknown"]


def test_attach_prompt_lists_every_type():
    for doc_type in list(planner._ROUTES) + ["authorization", "other"]:
        assert doc_type in SYSTEM_PROMPT
    assert '"docTypes"' in SYSTEM_PROMPT and "III. Sơ đồ thửa đất" in SYSTEM_PROMPT
    # Chữ ký thay của cơ quan trên GCN từng bị LLM gắn nhầm "authorization".
    assert "KT. CHỦ TỊCH" in SYSTEM_PROMPT and "TM. ỦY BAN" in SYSTEM_PROMPT


def test_plan_parses_llm_doc_type_lists(monkeypatch):
    async def fake_ocr(files):
        return [{"name": item["name"], "type": item["type"], "text": "ocr"} for item in files]

    async def fake_chat(messages, **kwargs):
        return '{"documents":[{"index":0,"docTypes":["gcn"]},{"index":1,"docType":"don_bien_dong"}]}'

    monkeypatch.setattr(planner, "_ocr_for_classify", fake_ocr)
    monkeypatch.setattr(planner.client, "chat", fake_chat)
    files = [SimpleNamespace(name=name, type="application/pdf", dataUrl="x") for name in ("gcn.pdf", "don.pdf")]

    result = asyncio.run(planner.plan(files))

    assert [item["componentIndex"] for item in result["attachments"]] == [1, 4]
    assert any("Dòng 3" in error for error in result["errors"])


# --------------------------------------------------------------------------------------
# ĐIỀN (Form.io ba khối, cùng template đăng ký đất đai lần đầu Khánh Hòa)
# --------------------------------------------------------------------------------------
_OWNER = dict(
    ChuHoSo_HoTen="LÊ THỊ HOA",
    ChuHoSo_NgaySinh="5 - 3 - 1965",
    ChuHoSo_SoDinhDanh="056 165 012 345",
    ChuHoSo_DienThoai="0905.123.456",
    # Đơn viết tay chỉ ghi tổ dân phố + phường, không ghi tỉnh.
    ChuHoSo_DiaChi={"xa": "phường Nam Nha Trang", "chiTietDuoiXa": "Tổ dân phố 3"},
    Don_NoiDungBienDong="Cấp đổi sổ do bị rách",
)
_PARCEL = dict(
    ThuaDat_DiaChi={"tinh": "Khánh Hòa", "xa": "Xã Phước Đồng", "chiTietDuoiXa": "Thôn A"},
    ThuaDat_DiaChiDayDu="Thôn A - Xã Phước Đồng - Nha Trang - Khánh Hòa.",
    ThuaDat_SoThua="Thửa đất số: 12",
    ThuaDat_SoTo="3",
)


def test_self_submit_fills_all_three_blocks():
    fields, warnings = mapper.enrich(_facts(**_OWNER, NguoiNop_HoTen="Lê Thị Hoa", **_PARCEL))
    values = _values(fields)

    assert values["data[fullname]"] == values["data[ownerFullname]"] == "LÊ THỊ HOA"
    assert values["data[birthday]"] == values["data[ownerBirthday]"] == "05/03/1965"
    assert values["data[identityNumber]"] == values["data[ownerIdentityNumber]"] == "056165012345"
    assert values["data[phoneNumber]"] == values["data[ownerPhoneNumber]"] == "0905123456"
    # Tỉnh bù từ tỉnh thửa đất vì phường thuộc đúng tỉnh đó.
    assert (values["data[province]"], values["data[village]"], values["data[address]"]) == (
        "Tỉnh Khánh Hòa", "Phường Nam Nha Trang", "Tổ dân phố 3")
    assert (values["data[province1]"], values["data[village1]"], values["data[ownerAddress]"]) == (
        "Tỉnh Khánh Hòa", "Phường Nam Nha Trang", "Tổ dân phố 3")
    assert values["data[noidungyeucaugiaiquyet]"] == "Cấp đổi sổ do bị rách"
    assert values["data[chonDoiTuong]"] == "Cá nhân"
    # Thửa đất: chữ nguyên văn GCN, phường/xã cũ đổi sang đơn vị sau sắp xếp để khớp danh sách của cổng.
    assert values["data[diaChiThuaDat]"] == "Thôn A - Xã Phước Đồng - Nha Trang - Khánh Hòa."
    assert (values["data[SoThuaDat]"], values["data[SoToBanDo]"]) == ("12", "3")
    assert (values["data[province2]"], values["data[village2]"]) == ("Tỉnh Khánh Hòa", "Phường Nam Nha Trang")
    defaults = {item["name"] for item in fields if item.get("default")}
    assert defaults == {"data[chonDoiTuong]", "data[nation2]"}
    assert warnings == []


def test_authorized_submitter_keeps_roles_apart():
    fields, warnings = mapper.enrich(_facts(
        **_OWNER,
        NguoiNop_HoTen="Trần Văn Bình",
        NguoiNop_SoDinhDanh="056 090 012 345",
        NguoiNop_NgaySinh="20/10/1990",
        NguoiNop_DiaChi={"tinh": "Gia Lai", "xa": "xã Bình Hiệp", "chiTietDuoiXa": "Thôn B"},
        **_PARCEL,
    ))
    values = _values(fields)

    assert values["data[fullname]"] == "Trần Văn Bình"
    assert values["data[identityNumber]"] == "056090012345"
    assert (values["data[province]"], values["data[village]"]) == ("Tỉnh Gia Lai", "Xã Bình Hiệp")
    # Số ở Đơn mục 1d là của chủ hồ sơ: không gán cho người được ủy quyền — trả về trống, không để số tài khoản.
    assert values["data[phoneNumber]"] == ""
    assert values["data[ownerFullname]"] == "LÊ THỊ HOA"
    assert values["data[ownerPhoneNumber]"] == "0905123456"
    assert len(warnings) == 1 and "Số điện thoại người nộp" in warnings[0]


def test_ward_outside_portal_province_is_not_given_a_wrong_province():
    owner = dict(_OWNER, ChuHoSo_DiaChi={"xa": "Phường Hải Châu", "chiTietDuoiXa": "K15 Lê Lợi"})
    values = _values(mapper.enrich(_facts(**owner, **_PARCEL))[0])
    assert "data[province1]" not in values
    assert values["data[ownerAddress]"] == "K15 Lê Lợi"


def test_missing_required_fields_are_returned_blank_and_reminded():
    fields, warnings = mapper.enrich(_facts(ChuHoSo_HoTen="LÊ THỊ HOA", ChuHoSo_NgaySinh="1965"))
    values = _values(fields)
    # Không có ngày sinh đầy đủ: trả về TRỐNG (xoá ngày sinh cổng đổ theo tài khoản) + tô đỏ, không bỏ qua ô.
    cleared = {item["name"]: item for item in fields if item.get("clear")}
    assert values["data[birthday]"] == values["data[ownerBirthday]"] == ""
    assert cleared["data[birthday]"]["markEmpty"] is True and cleared["data[ownerBirthday]"]["markEmpty"] is True
    assert len(warnings) == 1
    for label in ("Số điện thoại người nộp", "Ngày sinh người nộp", "CMND/CCCD chủ hồ sơ", "Phường/xã của thửa đất"):
        assert label in warnings[0]
    assert "Họ tên" not in warnings[0] and "đã để trống" in warnings[0]


def test_request_falls_back_to_procedure_name_with_serial():
    owner = {key: value for key, value in _OWNER.items() if key != "Don_NoiDungBienDong"}
    fields, _warnings = mapper.enrich(_facts(**owner, GCN_SoPhatHanh="AB 123456", **_PARCEL))
    item = next(item for item in fields if item["name"] == "data[noidungyeucaugiaiquyet]")
    assert item["value"] == mapper.DEFAULT_REQUEST + " số phát hành AB 123456"
    assert item["default"] is True


def test_co_user_and_organisation_owner():
    fields, warnings = mapper.enrich(_facts(**_OWNER, ChuHoSo_NguoiCungSuDung="Nguyễn Văn Nam", **_PARCEL))
    assert len(warnings) == 1 and "Nguyễn Văn Nam" in warnings[0] and "LÊ THỊ HOA" in warnings[0]

    fields, _warnings = mapper.enrich(_facts(ChuHoSo_HoTen="Công ty TNHH Ví Dụ", **_PARCEL))
    assert _values(fields)["data[chonDoiTuong]"] == "Tổ chức"


def test_printed_fallback_fills_parcel_numbers_only_when_unambiguous():
    documents = [
        {"text": "II. Thửa đất\na) Thửa đất số:      12 , tờ bản đồ số:   3;\nPhần còn lại thửa 233"},
        {"text": "TRANG BỔ SUNG GIẤY CHỨNG NHẬN\nThửa đất số: 12      Tờ bản đồ số: 03"},
    ]
    assert apply_printed_fallback([], documents) == {"ThuaDat_SoThua": "12", "ThuaDat_SoTo": "3"}
    # LLM đã có số thì giữ.
    assert apply_printed_fallback({"ThuaDat_SoThua": "15"}, documents)["ThuaDat_SoThua"] == "15"
    # Hai số thửa khác nhau (vd tách thửa) -> không bù.
    documents.append({"text": "tách từ thửa đất số 9"})
    assert "ThuaDat_SoThua" not in apply_printed_fallback([], documents)


_DON_TEXT = (
    "ĐƠN ĐĂNG KÝ BIẾN ĐỘNG ĐẤT ĐAI, TÀI SẢN GẮN LIỀN VỚI ĐẤT\n1. Người sử dụng đất…\na) Tên(2):\nLÊ THỊ HOA\n"
    "c) Địa chỉ(2):\nTổ dân phố Hòa Bình, Hòn Rớ 2 phường Nam nha trang\nd) Điện thoại liên hệ (nếu có): 0905123456"
)


def test_don_ward_replaces_hamlet_name_llm_took_as_ward():
    """LLM áp quy tắc CCCD (bỏ cụm sát trước tỉnh) cho dòng Đơn: lấy tên tổ dân phố làm phường. Phường đó không có
    trong danh mục tỉnh -> lấy phường ghi rõ sau chữ "phường" trên Đơn, cho cả hai khối khi tự nộp."""
    wrong = {"tinh": "Khánh Hòa", "xa": "Phường Hòa Bình", "chiTietDuoiXa": "Tổ dân phố Hòa Bình, Hòn Rớ 2"}
    raw = {"ChuHoSo_HoTen": "LÊ THỊ HOA", "ChuHoSo_DiaChi": dict(wrong),
           "NguoiNop_HoTen": "Lê Thị Hoa", "NguoiNop_DiaChi": dict(wrong)}
    fields = apply_printed_fallback(raw, [{"text": _DON_TEXT}])
    for name in ("ChuHoSo_DiaChi", "NguoiNop_DiaChi"):
        assert fields[name]["xa"] == "Phường Nam Nha Trang", name
        assert fields[name]["chiTietDuoiXa"] == "Tổ dân phố Hòa Bình, Hòn Rớ 2", name


def test_don_ward_keeps_valid_llm_ward_and_authorized_submitter():
    raw = {
        "ChuHoSo_HoTen": "LÊ THỊ HOA",
        # Phường hợp lệ (vd đọc từ CCCD, nguồn ưu tiên) -> giữ.
        "ChuHoSo_DiaChi": {"tinh": "Khánh Hòa", "xa": "Phường Bắc Nha Trang", "chiTietDuoiXa": "Tổ 1"},
        # Người được ủy quyền: địa chỉ ở Đơn không phải của họ -> không đụng.
        "NguoiNop_HoTen": "Trần Văn Bình",
        "NguoiNop_DiaChi": {"tinh": "Khánh Hòa", "xa": "Phường Hòa Bình", "chiTietDuoiXa": "Tổ 2"},
    }
    fields = apply_printed_fallback(raw, [{"text": _DON_TEXT}])
    assert fields["ChuHoSo_DiaChi"]["xa"] == "Phường Bắc Nha Trang"
    assert fields["NguoiNop_DiaChi"]["xa"] == "Phường Hòa Bình"
    # Không có dòng "c) Địa chỉ" -> không bù gì.
    assert apply_printed_fallback({"ChuHoSo_DiaChi": raw["NguoiNop_DiaChi"]}, [{"text": "Tổ 2 phường Nam Nha Trang"}])[
        "ChuHoSo_DiaChi"]["xa"] == "Phường Hòa Bình"


def test_don_ward_reads_new_form_18_layout_and_skips_signature_block():
    """Mẫu 18 mới ghi "- Địa chỉ(4): <chi tiết> - phường X - Tỉnh Y"; khối chữ ký số in "Địa chỉ: CƠ QUAN …" ngay dưới
    tiêu đề không được coi là địa chỉ người sử dụng đất."""
    text = (
        "Mẫu số 18. Đơn đăng ký biến động đất đai, tài sản gắn liền với đất\nĐịa chỉ: CƠ QUAN VĂN PHÒNG ĐĂNG KÝ\n"
        "I. Người sử dụng đất, chủ sở hữu tài sản gắn liền với đất:\n- Tên(2): LÊ THỊ HOA\n"
        "- Địa chỉ(4): Đường Số 5 - Tổ dân phố Hòa Bình -\n- phường Nam Nha Trang - Tỉnh Khánh Hòa.\n"
        "- Mã số thuế (nếu có):\nII. Nội dung biến động(5): nhận tặng cho\n"
        "Tờ khai\n[08] Địa chỉ: TDP Hòa Bình, phường Bắc Nha Trang"
    )
    raw = {"ChuHoSo_HoTen": "LÊ THỊ HOA",
           "ChuHoSo_DiaChi": {"tinh": "Khánh Hòa", "xa": "Phường Hòa Bình", "chiTietDuoiXa": "Đường Số 5"}}
    assert apply_printed_fallback(raw, [{"text": text}])["ChuHoSo_DiaChi"]["xa"] == "Phường Nam Nha Trang"


def test_ward_missing_from_catalog_is_warned():
    owner = dict(_OWNER, ChuHoSo_DiaChi={"tinh": "Khánh Hòa", "xa": "Phường Hòa Bình", "chiTietDuoiXa": "Tổ 2"})
    fields, warnings = mapper.enrich(_facts(**owner, **_PARCEL))
    assert _values(fields)["data[village1]"] == "Phường Hòa Bình"
    assert [warning for warning in warnings if "không có trong danh mục" in warning] == [
        "Phường/xã 'Phường Hòa Bình' (người nộp) không có trong danh mục Tỉnh Khánh Hòa — cán bộ chọn lại.",
        "Phường/xã 'Phường Hòa Bình' (chủ hồ sơ) không có trong danh mục Tỉnh Khánh Hòa — cán bộ chọn lại.",
    ]


def test_schema_and_prompt_cover_transfer_chain_traps():
    assert {"ChuHoSo_NguoiCungSuDung", "Don_NoiDungBienDong", "GCN_SoPhatHanh", "ThuaDat_DiaChiDayDu"} <= ALLOWED
    assert "MUỘN NHẤT" in EXTRA_RULES and "Thế chấp" in EXTRA_RULES and "Người ký" in EXTRA_RULES


# --------------------------------------------------------------------------------------
# REGISTRY + LINK KÊ KHAI + TRỢ LÝ
# --------------------------------------------------------------------------------------
def test_registry_wires_both_pipelines_and_locks_khanh_hoa():
    procedure = get_procedure(_KEY)
    assert procedure["label"] == (
        "Khánh Hòa - Cấp đổi Giấy chứng nhận quyền sử dụng đất, quyền sở hữu tài sản gắn liền với đất")
    assert procedure["detect"]["urlScope"] == ["khanhhoa.gov.vn"]
    assert procedure_province_slugs(procedure) == ["khanhhoa"]
    assert get_pipeline(_KEY).__module__.startswith("app.pipelines.cap_doi_gcn_khanh_hoa.")
    assert get_attach_pipeline(_KEY).__module__.startswith("app.pipelines.cap_doi_gcn_khanh_hoa.")


def test_khanh_hoa_pages_do_not_cross_detect():
    """Trên cổng Khánh Hòa: trang cấp đổi chỉ khớp cụm của thủ tục này; dòng "cấp đổi sang Giấy chứng nhận" của thủ
    tục giao đất không khớp cụm cấp đổi."""
    page = fold(_PAGE_TITLE + " " + " ".join(_ROWS))
    khanh_hoa = [p for p in PROCEDURES if "khanhhoa.gov.vn" in (p.get("detect") or {}).get("urlScope", [])]
    assert _KEY in {p["key"] for p in khanh_hoa}
    for procedure in khanh_hoa:
        hits = all(fold(text) in page for text in procedure["detect"]["textIncludes"])
        assert hits == (procedure["key"] == _KEY), procedure["key"]
    giao_dat_row = ("không phải cấp đổi sang Giấy chứng nhận quyền sử dụng đất, quyền sở hữu tài sản gắn liền với đất")
    assert fold(get_procedure(_KEY)["detect"]["textIncludes"][0]) not in fold(giao_dat_row)


def test_ke_khai_link_shares_registry_key():
    links = [link for link in KE_KHAI_LINKS if link["key"] == _KEY]
    assert len(links) == 1
    assert links[0]["code"] == "1.117036"
    assert links[0]["label"] == get_procedure(_KEY)["label"]


def test_tro_ly_chi_tai_khoan_khanh_hoa_dung_pipeline_loi():
    from app.channels.handfree import procedure_registry as handfree
    from app.channels.handfree.chat.procedure_picker.prompt import PROCEDURE_HINTS
    from app.channels.handfree.chat.script_mong import PROCEDURE_HMONG

    procedure = handfree.get_procedure(_KEY)
    core = get_procedure(_KEY)
    link = next(link for link in KE_KHAI_LINKS if link["key"] == _KEY)
    assert "Khánh Hòa - " + procedure["label"] == core["label"]
    assert "Khánh Hòa" not in procedure["shortLabel"]
    assert procedure["detect"] == core["detect"]
    assert procedure["keKhaiUrl"] == link["url"]
    assert handfree.procedure_code(procedure) == "1.117036"
    # Luồng chung "xay-dung" + bxdFlow như Tuyên Quang (09/11/2026): đọc trang "Chọn trường hợp giải quyết", bổ sung ô,
    # nút sang Thành phần hồ sơ / Hình thức nhận kết quả, nộp hồ sơ.
    from app.channels.handfree.chat.field_review import registry as field_review_registry

    assert procedure["flowProfile"] == "xay-dung" and procedure["maePortal"] is True
    assert procedure["maeDialogChoice"] == {"enabled": True}
    assert procedure["bxdFlow"]["capability"] == "supportsBxdFlowKhanhHoa"
    assert field_review_registry.get(_KEY)["required"] == ()
    assert procedure["agencyProvince"] == "Khánh Hòa"
    # DVCQG trang riêng Khánh Hòa 1.117036 (14/12/2026): chọn Tỉnh, gạt "Sở", giữ Văn phòng Đăng ký đất đai Khánh Hòa cổng
    # điền sẵn; 15/12/2026 bấm thẻ Sở NN&MT tỉnh Khánh Hòa (lật "Sau" khi trang 1 không có) — khớp cờ của link kê khai.
    assert link.get("provinceOnlyAgency") is True and link.get("selectSo") is True
    assert procedure["agencyProvinceOnly"] is True and procedure["agencySoFirst"] is True
    assert handfree.is_allowed_in_province(procedure, "khanhhoa")
    assert not handfree.is_allowed_in_province(procedure, "bacninh")
    assert handfree.get_pipeline(_KEY) is get_pipeline(_KEY)
    assert handfree.get_attach_pipeline(_KEY) is get_attach_pipeline(_KEY)
    assert {doc["key"] for doc in procedure["requiredDocs"] if not doc.get("optional")} == {"don", "gcn"}
    assert PROCEDURE_HMONG[_KEY] and PROCEDURE_HINTS[_KEY]
    assert procedure["agencyCardIncludes"] == link["submitCardIncludes"] == _KH_SO and link["submitCardRequired"] is True
    assert "agencySoByProvince" not in procedure and "soAgencyByProvince" not in link
    assert "agencyCardIncludesByWard" not in procedure


_KH_SO = "Sở Nông nghiệp và Môi trường - tỉnh Khánh Hòa"
# Thủ tục Khánh Hòa còn đi trang DVCQG mã cũ (chỉ 3 thủ tục biện pháp bảo đảm), đã chuyển về Sở (07/12/2026): gạt "Sở", ô thứ hai chọn Sở NN&MT,
# bấm thẻ "Cơ quan thực hiện: Sở NN&MT - tỉnh Khánh Hòa" (thẻ thứ 2, sau thẻ Văn phòng Đăng ký đất đai Khánh Hòa).
_KH_SO_KEYS = {
    "dang-ky-bien-phap-bao-dam-khanh-hoa": "1.011441",
    "dang-ky-thay-doi-bien-phap-bao-dam-khanh-hoa": "1.011442",
    "xoa-dang-ky-bien-phap-bao-dam-khanh-hoa": "1.011443",
}


def test_tam_link_khanh_hoa_gat_so_chon_so_nnmt_va_bam_the_so():
    """Auto Fill và trợ lý cùng cấu hình: Tỉnh → "Sở" → Sở NN&MT → thẻ Sở NN&MT, không còn thẻ chi nhánh theo xã."""
    from app.channels.handfree.procedure_registry import get_procedure as get_tro_ly

    links = {link["key"]: link for link in KE_KHAI_LINKS if link["key"] in _KH_SO_KEYS}
    assert {key: link["code"] for key, link in links.items()} == _KH_SO_KEYS
    for key, link in links.items():
        assert link["needsAgencySelect"] is True and link["provinceOnlyAgency"] is True, key
        assert link["selectSo"] is True and link["soAgencyByProvince"] == {"khanhhoa": _KH_SO}, key
        assert link["submitCardIncludes"] == _KH_SO and "submitCardIncludesByWard" not in link, key
        assert link["submitCardRequired"] is True, key  # thẻ Sở NN&MT nằm trang 2 → lật "Sau", không lùi về thẻ đầu
        assert "submitCardIndex" not in link, key  # chốt theo chữ trên thẻ, không theo vị trí
        proc = get_tro_ly(key)
        assert proc["agencyProvinceOnly"] is True and proc["agencySoFirst"] is True, key
        assert proc["agencySoByProvince"] == {"khanhhoa": _KH_SO} and proc["agencyCardIncludes"] == _KH_SO, key
        assert "agencyCardIncludesByWard" not in proc, key
    # Tách thửa / hợp thửa (1.117032): thẻ mặc định Sở NN&MT, bảng chi nhánh chỉ ở nhánh tài khoản xã (agencyLevelByAccount).
    tach = next(link for link in KE_KHAI_LINKS if link["key"] == "tach-thua-hop-thua-dat-khanh-hoa")
    assert tach["selectSo"] is True and "submitCardIncludesByWard" not in tach


# 14/12/2026 (QĐ 4365/QĐ-UBND Khánh Hòa, Phụ lục II): 6 thủ tục sang trang DVCQG riêng Khánh Hòa, cơ quan duy nhất "Văn
# phòng Đăng ký đất đai Khánh Hòa" → gạt "Sở", giữ cơ quan cổng điền sẵn (không chọn lại Sở NN&MT); trang iGate in mã mới →
# detect.codeOnPage. 15/12/2026: cả 6 (kể cả tách thửa, bỏ bảng chi nhánh theo xã) bấm thẻ Sở NN&MT tỉnh Khánh Hòa.
_KH_VPDK_KEYS = {
    "cap-doi-gcn-khanh-hoa": ("1.117036", "01a1157a-446b-74df-a5e9-3b4a5443f367"),
    "tach-thua-hop-thua-dat-khanh-hoa": ("1.117032", "01a11565-2c1c-76cb-a403-d150b320ff60"),
    "xac-nhan-tiep-tuc-su-dung-dat-nong-nghiep-khanh-hoa": ("1.117026", "01a11556-a2bc-7531-a9df-b57c1edb44a0"),
    "dang-ky-tai-san-gan-lien-thua-dat-da-cap-gcn-khanh-hoa": ("1.117021", "01a1154a-afe7-74f9-be8d-dfd51e8aacd0"),
    "dang-ky-bien-dong-chuyen-nhuong-thua-ke-tang-cho-khanh-hoa": ("1.117028", "01a1155b-a058-708a-b464-433eb5178726"),
    "dinh-chinh-gcn-da-cap-khanh-hoa": ("1.117034", "01a11569-bd4a-704b-99d1-adecc4252bc5"),
}


def test_sau_thu_tuc_khanh_hoa_doi_ma_theo_qd_4365_va_tu_nhan_theo_ma_tren_trang():
    from app.channels.handfree.procedure_registry import get_procedure as get_tro_ly

    links = {link["key"]: link for link in KE_KHAI_LINKS if link["key"] in _KH_VPDK_KEYS}
    assert set(links) == set(_KH_VPDK_KEYS)
    for key, (code, uuid) in _KH_VPDK_KEYS.items():
        link = links[key]
        assert link["code"] == code and link["url"] == "https://dichvucong.gov.vn/thu-tuc-hanh-chinh/" + uuid, key
        assert link["needsAgencySelect"] is True and link["provinceOnlyAgency"] is True and link["selectSo"] is True, key
        # 15/12/2026 (người dùng chốt theo ảnh cổng): không chọn lại ô thứ hai, nhưng bấm thẻ Sở NN&MT tỉnh Khánh Hòa —
        # danh sách 16 thẻ (chi nhánh + Sở NN&MT, 10 thẻ/trang), trang 1 không có thì lật "Sau".
        assert "soAgencyByProvince" not in link and "submitCardIncludesByWard" not in link, key
        assert link["submitCardIncludes"] == _KH_SO and link["submitCardRequired"] is True, key
        core = get_procedure(key)
        assert core["detect"]["codeOnPage"] is True and core["detect"]["urlScope"] == ["khanhhoa.gov.vn"], key
        proc = get_tro_ly(key)
        assert proc["detect"] == core["detect"] and proc["keKhaiUrl"] == link["url"], key
        assert proc["agencyProvinceOnly"] is True and proc["agencySoFirst"] is True, key
        assert "agencySoByProvince" not in proc and proc["agencyCardIncludes"] == _KH_SO, key
        assert "agencyCardIncludesByWard" not in proc, key


def test_bon_thu_tuc_khanh_hoa_cum_nhan_dien_khop_ca_ten_cu_lan_ten_moi():
    """Tên thủ tục trên DVCQG mã mới (QĐ 3377/QĐ-UBND) vẫn chứa đủ cụm textIncludes như tên cũ."""
    ten_moi = {
        "cap-doi-gcn-khanh-hoa": "Cấp đổi Giấy chứng nhận quyền sử dụng đất, quyền sở hữu tài sản gắn liền với đất",
        "tach-thua-hop-thua-dat-khanh-hoa": "Tách thửa hoặc hợp thửa đất",
        "xac-nhan-tiep-tuc-su-dung-dat-nong-nghiep-khanh-hoa": "Xác nhận tiếp tục sử dụng đất nông nghiệp",
        "dang-ky-tai-san-gan-lien-thua-dat-da-cap-gcn-khanh-hoa": (
            "Đăng ký tài sản gắn liền với thửa đất đã được cấp Giấy chứng nhận hoặc đăng ký thay đổi về tài sản gắn liền "
            "với đất so với nội dung đã đăng ký, gia hạn thời hạn sở hữu nhà ở của tổ chức nước ngoài, cá nhân nước ngoài "
            "theo quy định của pháp luật về nhà ở nội dung đã đăng ký"),
    }
    for key, ten in ten_moi.items():
        procedure = get_procedure(key)
        for text in procedure["detect"]["textIncludes"]:
            assert fold(text) in fold(ten), key
            assert fold(text) in fold(procedure["label"]), key


def test_tro_ly_cap_doi_khanh_hoa_gat_so_giu_van_phong_dang_ky_dat_dai():
    from app.channels.handfree.chat import flow

    proc = flow.get_procedure(_KEY)
    loc = {"province": "Tỉnh Khánh Hòa", "province_slug": "khanhhoa", "ward": "Phường Nam Nha Trang"}
    conv = {"_id": "t-kh-vpdk", "state": "guide_login", "history": [], "milestones": [], "procedure_key": _KEY,
            "client_capabilities": {"supportsAgencyCard": True, "supportsSoAgency": True}, "location": dict(loc)}
    r = flow._guide_login_on_page(conv, proc, dict(loc), {"agencyBlock": True})  # noqa: SLF001
    assert len(r.actions) == 1 and r.actions[0]["type"] == "select_agency", r.actions
    assert r.actions[0]["soMode"] is True and "Khánh Hòa" in r.actions[0]["province"]
    # Không chọn lại ô thứ hai; 15/12/2026 bấm thẻ Sở NN&MT (portal-dvc.js lật "Sau" khi trang 1 không có).
    assert not r.actions[0].get("soAgency") and r.actions[0]["cardIncludes"] == _KH_SO


def test_tro_ly_khanh_hoa_gat_so_chon_so_nnmt_va_bam_the_so():
    from app.channels.handfree.chat import flow
    from app.channels.handfree.chat.flow import Intent

    _KEY_SO = "dang-ky-bien-phap-bao-dam-khanh-hoa"  # còn đi trang DVCQG mã cũ, thẻ Sở NN&MT
    proc = flow.get_procedure(_KEY_SO)
    loc = {"province": "Tỉnh Khánh Hòa", "province_slug": "khanhhoa", "ward": "Phường Nam Nha Trang"}
    tinh = {"role": "province"}
    conv = {"_id": "t-kh-so", "state": "guide_login", "history": [], "milestones": [], "procedure_key": _KEY_SO,
            "client_capabilities": {"supportsAgencyCard": True, "supportsSoAgency": True}, "location": dict(loc),
            "auth_user": tinh}
    r = flow._guide_login_on_page(conv, proc, dict(loc), {"agencyBlock": True})  # noqa: SLF001
    assert r.actions == [{"type": "select_agency", "province": r.actions[0]["province"], "ward": "",
                          "soMode": True, "soAgency": _KH_SO, "cardIncludes": _KH_SO}]
    assert "Khánh Hòa" in r.actions[0]["province"]
    # Cấu hình gốc (HCC tỉnh) vào thẻ Sở NN&MT với mọi xã; chi nhánh theo xã chỉ ở nhánh tài khoản xã.
    for ward in ("Xã Bắc Ninh Hoà", "Phường Phan Rang", "Đặc khu Trường Sa", ""):
        assert flow._agency_card(proc, {"ward": ward}) == _KH_SO  # noqa: SLF001
    missing = flow._handle_guide_login(conv, Intent("event", "agency_card_missing", {"value": "x"}))  # noqa: SLF001
    assert _KH_SO in missing.display_md
    # 15/12/2026: tài khoản phường/xã vẫn gạt "Sở", chọn Sở NN&MT ở ô thứ hai, nhưng bấm thẻ Chi nhánh VPĐK của xã.
    xa = {"_id": "t-kh-so-xa", "state": "guide_login", "history": [], "milestones": [], "procedure_key": _KEY_SO,
          "client_capabilities": {"supportsAgencyCard": True, "supportsSoAgency": True}, "location": dict(loc),
          "auth_user": {"role": "commune"}}
    leveled = flow._agency_level_proc(xa, proc)  # noqa: SLF001 — như _handle_guide_login
    r = flow._guide_login_on_page(xa, leveled, dict(loc), {"agencyBlock": True})  # noqa: SLF001
    assert r.actions[0]["soMode"] is True and r.actions[0]["soAgency"] == _KH_SO
    assert r.actions[0]["cardIncludes"] == "Chi nhánh Văn phòng Đăng ký đất đai Nha Trang"
    # Trợ lý bản cũ chưa biết chọn cơ quan ở ô thứ hai: dặn chọn tay Sở NN&MT, không bắn lệnh nộp nhầm Sở điền sẵn.
    old = {"_id": "t-kh-so-old", "state": "guide_login", "history": [], "milestones": [], "procedure_key": _KEY_SO,
           "client_capabilities": {"supportsAgencyCard": True}, "location": dict(loc), "auth_user": tinh}
    manual = flow._guide_login_on_page(old, proc, dict(loc), {"agencyBlock": True})  # noqa: SLF001
    assert manual.actions == [] and _KH_SO in manual.display_md


# ── Tắt đính kèm cho tài khoản phường Nha Trang (người dùng yêu cầu 09/12/2026, registry.ATTACH_OFF_BY_WARD) ──
_ATTACH_OFF_KEYS = (_KEY, "dang-ky-bien-dong-chuyen-nhuong-thua-ke-tang-cho-khanh-hoa")
_NHA_TRANG = {"id": "u-nt", "username": "nt", "role": "user", "tinh": "Tỉnh Khánh Hòa", "xa": "Phường Nha Trang"}


def test_tat_dinh_kem_chi_phuong_nha_trang_va_hai_thu_tuc():
    from app.procedures.registry import attach_off_for_account

    for key in _ATTACH_OFF_KEYS:
        assert attach_off_for_account(key, _NHA_TRANG), key
        assert attach_off_for_account(key, {"tinh": "Khánh Hoà", "xa": "phường nha trang"}), key
        # Khớp ĐÚNG tên phường: Bắc / Nam / Tây Nha Trang, tài khoản cấp tỉnh (không xã), tỉnh khác giữ đính kèm.
        for xa in ("Phường Bắc Nha Trang", "Phường Nam Nha Trang", "Phường Tây Nha Trang", ""):
            assert not attach_off_for_account(key, {**_NHA_TRANG, "xa": xa}), (key, xa)
        assert not attach_off_for_account(key, {**_NHA_TRANG, "tinh": "Tỉnh Lâm Đồng"}), key
        assert not attach_off_for_account(key, None), key
    # Thủ tục Khánh Hòa khác của cùng phường vẫn đính kèm.
    assert not attach_off_for_account("dang-ky-dat-dai-lan-dau-khanh-hoa", _NHA_TRANG)


def test_auto_fill_phuong_nha_trang_khong_co_buoc_dinh_kem():
    from app.attachments import router as attach_router
    from app.core.errors import AppError
    from app.procedures import router as proc_router

    def listed(user):
        return {p["key"]: p for p in asyncio.run(proc_router.procedures(user=user))["procedures"]}

    mine = listed(_NHA_TRANG)
    other = listed({**_NHA_TRANG, "xa": "Phường Nam Nha Trang"})
    for key in _ATTACH_OFF_KEYS:
        assert mine[key]["hasAttachmentStep"] is False, key  # popup ẩn nút "Đính kèm"
        assert other[key]["hasAttachmentStep"] is True, key
        assert get_procedure(key)["hasAttachmentStep"] is True, key  # registry dùng chung không bị sửa
    assert mine["dang-ky-dat-dai-lan-dau-khanh-hoa"]["hasAttachmentStep"] is True
    # Extension cũ / gọi thẳng API lập kế hoạch đính kèm cũng bị từ chối.
    body = SimpleNamespace(procedure=_KEY, files=[SimpleNamespace(name="a.pdf", type="application/pdf", dataUrl="")])
    try:
        asyncio.run(attach_router._prepare_attach(body, _NHA_TRANG))  # noqa: SLF001
    except AppError as err:
        assert err.error == "ATTACH_OFF_FOR_ACCOUNT"
    else:
        raise AssertionError("phải từ chối đính kèm")


def _attach_off_conv(xa: str = "Phường Nha Trang", key: str = _KEY) -> dict:
    return {"_id": "t-kh-off", "state": "reviewing", "history": [], "milestones": [], "procedure_key": key,
            "client_capabilities": {"supportsBxdFlow": True, "supportsBxdFlowKhanhHoa": True},
            "auth_user": {"id": "u-nt", "username": "nt", "province_slug": "khanhhoa", "tinh": "Tỉnh Khánh Hòa",
                          "xa": xa, "role": "user"},
            "docs_target": "declaration", "upload_session_id": "sid"}


def test_tro_ly_phuong_nha_trang_khong_tu_dinh_kem(monkeypatch):
    from app.channels.handfree.chat import bxd, flow, pipeline_runner
    from app.channels.handfree.chat import script_vi as vi
    from app.channels.handfree.chat.flow import Intent

    spawned = []
    monkeypatch.setattr(pipeline_runner, "spawn", lambda coro: (spawned.append(coro), coro.close()))
    for key in _ATTACH_OFF_KEYS:
        proc = flow.get_procedure(key)
        step2 = {"wizardStep": flow._wizard_step(proc, "attachmentStep", 3)}  # noqa: SLF001
        conv = _attach_off_conv(key=key)
        assert flow.attach_off(conv)
        # Trang tới bước Thành phần hồ sơ: không coi là chỗ tự đính, giấy tờ nhận ở đó không để đính.
        assert not flow._attachment_page_reached(conv, proc, step2)  # noqa: SLF001
        assert flow._resolve_docs_target(proc, {**step2, "attachmentTarget": True}, conv) == ""  # noqa: SLF001
        # Luồng iGate: sang bước 2 thì nhắc cán bộ tự đính + nút sang hình thức nhận kết quả.
        assert bxd.enabled(conv, proc)
        arrived = bxd._arrive(conv, proc, bxd.ATTACHMENT)  # noqa: SLF001
        assert arrived is not None and "tự đính kèm" in arrived.display_md
        assert [c["send"] for c in arrived.chips] == ["__action:bxd_next"]
        # Bấm / nói "đính kèm" ở bước rà soát: không lập kế hoạch đính kèm.
        r = asyncio.run(flow._handle_reviewing(conv, Intent("action", "request_attach", {})))  # noqa: SLF001
        assert conv["state"] == "reviewing" and vi.ATTACH_OFF_ACCOUNT["md"] in r.display_md
        conv["state"] = "attaching"
        r = asyncio.run(flow._handle_attaching(conv, Intent("action", "request_attach", {})))  # noqa: SLF001
        assert conv["state"] == "reviewing" and vi.ATTACH_OFF_ACCOUNT["md"] in r.display_md
        assert spawned == []
        # Phường khác vẫn tự đính như mọi khi.
        other = _attach_off_conv("Phường Nam Nha Trang", key)
        assert not flow.attach_off(other)
        assert flow._attachment_page_reached(other, proc, step2)  # noqa: SLF001
        assert bxd._arrive(other, proc, bxd.ATTACHMENT) is None  # noqa: SLF001


# ── Trợ lý không tự đính kèm MỌI thủ tục cho tài khoản phường Nghĩa Lộ, Quảng Ngãi (người dùng yêu cầu 11/12/2026,
# registry.ASSISTANT_ATTACH_OFF_WARDS) — chỉ trợ lý, Auto Fill giữ nút "Đính kèm" ──
_NGHIA_LO = {"id": "u-nl", "username": "nl", "role": "user", "tinh": "Tỉnh Quảng Ngãi", "xa": "Phường Nghĩa Lộ"}
_NGHIA_LO_KEYS = ("khai-sinh-dang-ky", "khai-sinh-dang-ky-thuong", "khai-tu", _KEY, "thong-bao-san-pham-quang-cao-bang-ron")


def test_nghia_lo_quang_ngai_tro_ly_tat_dinh_kem_moi_thu_tuc_auto_fill_giu_nguyen():
    from app.procedures import router as proc_router
    from app.procedures.registry import assistant_attach_off_for_account, attach_off_for_account

    for key in _NGHIA_LO_KEYS:
        assert get_procedure(key), key
        assert assistant_attach_off_for_account(key, _NGHIA_LO), key
        assert assistant_attach_off_for_account(key, {"tinh": "Quảng Ngãi", "xa": "phường nghĩa lộ"}), key
        # Lào Cai cũng có Phường Nghĩa Lộ; phường khác của Quảng Ngãi, tài khoản cấp tỉnh: trợ lý vẫn đính.
        assert not assistant_attach_off_for_account(key, {**_NGHIA_LO, "tinh": "Tỉnh Lào Cai"}), key
        for xa in ("Phường Trương Quang Trọng", ""):
            assert not assistant_attach_off_for_account(key, {**_NGHIA_LO, "xa": xa}), (key, xa)
        # Auto Fill không đổi: API đính kèm không từ chối.
        assert not attach_off_for_account(key, _NGHIA_LO), key
    assert not assistant_attach_off_for_account("", _NGHIA_LO)
    assert not assistant_attach_off_for_account(_KEY, None)
    # Bảng theo thủ tục của Nha Trang vẫn tắt trên trợ lý như cũ.
    assert assistant_attach_off_for_account(_KEY, _NHA_TRANG)
    listed = {p["key"]: p for p in asyncio.run(proc_router.procedures(user=_NGHIA_LO))["procedures"]}
    for key in _NGHIA_LO_KEYS:
        if key in listed:
            assert listed[key]["hasAttachmentStep"] == get_procedure(key)["hasAttachmentStep"], key


def test_nghia_lo_quang_ngai_tro_ly_luong_chung_khong_tu_dinh(monkeypatch):
    from app.channels.handfree.chat import flow, pipeline_runner
    from app.channels.handfree.chat import script_vi as vi
    from app.channels.handfree.chat.flow import Intent

    spawned = []
    monkeypatch.setattr(pipeline_runner, "spawn", lambda coro: (spawned.append(coro), coro.close()))
    for key in ("khai-sinh-dang-ky", _KEY):
        proc = flow.get_procedure(key)
        step = {"wizardStep": flow._wizard_step(proc, "attachmentStep", 3)}  # noqa: SLF001
        conv = {**_attach_off_conv(key=key), "auth_user": {**_NGHIA_LO, "province_slug": "quangngai"}}
        assert flow.attach_off(conv), key
        assert not flow._attachment_page_reached(conv, proc, step)  # noqa: SLF001
        assert flow._resolve_docs_target(proc, {**step, "attachmentTarget": True}, conv) == ""  # noqa: SLF001
        r = asyncio.run(flow._handle_reviewing(conv, Intent("action", "request_attach", {})))  # noqa: SLF001
        assert vi.ATTACH_OFF_ACCOUNT["md"] in r.display_md, key
    assert spawned == []


def test_nghia_lo_quang_ngai_trang_mot_trang_van_nhan_giay_de_dien():
    """Cổng liz (form + bảng đính kèm chung trang, luôn báo attachmentTarget): tắt đính kèm không được làm mất chỗ nhận
    giấy tờ để điền tờ khai."""
    from app.channels.handfree.chat import flow

    key = "thong-bao-san-pham-quang-cao-bang-ron"
    proc = flow.get_procedure(key)
    conv = {**_attach_off_conv(key=key), "auth_user": {**_NGHIA_LO, "province_slug": "quangngai"},
            "client_capabilities": {"supportsTuPhapMoi": True, "supportsLizFlow": True}}
    assert flow.attach_off(conv)
    page = {"wizardStep": 0, "attachmentTarget": True}
    assert flow._resolve_docs_target(proc, page, conv) == "declaration"  # noqa: SLF001


# ── Trợ lý chọn sẵn "nhận kết quả trực tuyến" cho tài khoản phường Hạp Lĩnh, Bắc Ninh (người dùng yêu cầu 11/12/2026,
# registry.ASSISTANT_RESULT_ONLINE_WARDS) — mọi thủ tục có cách trực tuyến, thẻ vẫn cho đổi cách khác ──
_HAP_LINH = {"id": "u-hl", "username": "hl", "role": "user", "tinh": "Tỉnh Bắc Ninh", "xa": "Phường Hạp Lĩnh",
             "province_slug": "bacninh"}
_BXD_GROUP = {"name": "receivingKind", "value": "Nhận trực tiếp",
              "options": ["Nhận trực tuyến", "Nhận trực tiếp", "Nhận trực tiếp tại nhà qua bưu điện"]}


def test_hap_linh_bac_ninh_chon_san_truc_tuyen_chi_dung_phuong():
    from app.channels.handfree.procedure_registry import is_online_result_label
    from app.procedures.registry import assistant_result_online_for_account

    assert assistant_result_online_for_account(_HAP_LINH)
    assert assistant_result_online_for_account({"tinh": "Bắc Ninh", "xa": "phường hạp lĩnh"})
    for user in ({**_HAP_LINH, "xa": "Phường Kinh Bắc"}, {**_HAP_LINH, "tinh": "Tỉnh Lào Cai"}, {**_HAP_LINH, "xa": ""},
                 None):
        assert not assistant_result_online_for_account(user), user
    for label in ("Nhận trực tuyến", "Nhận kết quả trực tuyến", "Trả kết quả trên môi trường mạng (kết quả có ký số)"):
        assert is_online_result_label(label), label
    for label in ("Nhận trực tiếp", "Nhận trực tiếp tại nhà qua bưu điện", "Nhận kết quả bản giấy có đóng dấu",
                  "Trả kết quả tại bộ phận tiếp nhận và trả kết quả", ""):
        assert not is_online_result_label(label), label


def test_hap_linh_tu_phap_buoc_nhan_ket_qua_gat_san_truc_tuyen_van_doi_duoc():
    from app.channels.handfree.chat import flow
    from app.channels.handfree.chat import guided_steps as guided
    from app.channels.handfree.chat.flow import Intent

    caps = {"supportsResultMethod": True}
    for key in ("ket-hon", "chung-thuc-ban-sao"):
        proc = flow.get_procedure(key)
        conv = {"procedure_key": key, "client_capabilities": dict(caps), "auth_user": dict(_HAP_LINH)}
        r = flow._guided_result_step_reply(conv, proc)  # noqa: SLF001
        assert conv["result_method"] == "online", key
        assert [a["method"] for a in r.actions if a.get("type") == "select_result_method"] == ["online"], key
        assert r.cards[0]["selected"] == "online" and len(r.cards[0]["options"]) == 3, key
        # Báo cáo gạt sẵn im lặng; công dân bấm cách khác thì trợ lý gạt đúng cách đó.
        assert flow._result_method_report_reply(  # noqa: SLF001
            conv, proc, Intent("action", "result_method_report", {"ok": True, "method": "online"})).display_md == ""
        r = flow._pick_result_method_reply(conv, proc, Intent("action", "pick_result_method", {"method": "paper"}))  # noqa: SLF001
        assert conv["result_method"] == "paper" and r.actions[0]["method"] == "paper", key
        # Phường khác giữ cách mặc định của registry (bản giấy).
        other = {"procedure_key": key, "client_capabilities": dict(caps), "auth_user": {**_HAP_LINH, "xa": "Phường Kinh Bắc"}}
        flow._guided_result_step_reply(other, proc)  # noqa: SLF001
        assert other["result_method"] == "paper", key
        assert guided.preferred_result_method(other, proc)["key"] == "paper"
    # Thủ tục không có cách trực tuyến (cổng liz Bộ VHTTDL) → giữ cách mặc định.
    liz = flow.get_procedure("thong-bao-san-pham-quang-cao-bang-ron")
    assert guided.online_result_method({"auth_user": dict(_HAP_LINH)}, liz) is None
    assert guided.preferred_result_method({"auth_user": dict(_HAP_LINH)}, liz) == guided.default_result_method(liz)


def test_hap_linh_igate_cac_bo_gat_san_nhan_truc_tuyen_cong_dan_doi_thi_thoi():
    from app.channels.handfree.chat import bxd, flow

    proc = flow.get_procedure(_KEY)
    assert bxd._result_groups(proc)  # noqa: SLF001
    conv = {"procedure_key": _KEY, "auth_user": dict(_HAP_LINH)}
    r = bxd._result_report(conv, proc, {"groups": [dict(_BXD_GROUP)]})  # noqa: SLF001
    (action,) = r.actions
    assert action["type"] == "bxd_result_set" and action["value"] == "Nhận trực tuyến"
    # Trang báo đã đổi → câu "Đã đổi" + thẻ + hướng dẫn nộp, không gạt thêm.
    done = bxd._result_report(conv, proc, {  # noqa: SLF001
        "groups": [{**_BXD_GROUP, "value": "Nhận trực tuyến"}],
        "changed": {"name": "receivingKind", "value": "Nhận trực tuyến", "ok": True}})
    assert "Nhận trực tuyến" in done.display_md and done.cards
    assert not [a for a in done.actions if a.get("type") == "bxd_result_set"]
    # Công dân bấm "Nhận trực tiếp" → gạt theo; đọc lại trang sau đó không tự gạt về trực tuyến nữa.
    pick = bxd._result_pick(conv, proc, {"name": "receivingKind", "value": "Nhận trực tiếp"})  # noqa: SLF001
    assert pick.actions[0]["value"] == "Nhận trực tiếp"
    again = bxd._result_report(conv, proc, {"groups": [dict(_BXD_GROUP)]})  # noqa: SLF001
    assert not [a for a in again.actions if a.get("type") == "bxd_result_set"]
    # Đổi thủ tục → thủ tục mới lại chọn sẵn trực tuyến.
    flow._reset_for_new_procedure(conv)  # noqa: SLF001
    conv["procedure_key"] = _KEY
    assert bxd._result_report(conv, proc, {"groups": [dict(_BXD_GROUP)]}).actions[0]["type"] == "bxd_result_set"  # noqa: SLF001
    # Phường khác: chỉ đọc, không gạt.
    other = {"procedure_key": _KEY, "auth_user": {**_HAP_LINH, "xa": "Phường Kinh Bắc"}}
    r = bxd._result_report(other, proc, {"groups": [dict(_BXD_GROUP)]})  # noqa: SLF001
    assert not [a for a in r.actions if a.get("type") == "bxd_result_set"] and r.cards


def test_hap_linh_lien_thong_gat_tung_giay_sang_truc_tuyen():
    from app.channels.handfree.chat import flow, lien_thong

    key = "khai-sinh-dang-ky"
    proc = flow.get_procedure(key)
    opts = ["Trực tiếp", "Trực tuyến", "Qua bưu chính"]
    groups = [{"name": "DkksNkqHinhThuc", "value": "Trực tiếp", "options": opts},
              {"name": "BhytNkqHinhThuc", "value": "Trực tiếp", "options": opts},
              {"name": "DkttNkqHinhThuc", "value": "Trực tiếp", "options": opts, "fixed": True}]
    conv = {"procedure_key": key, "auth_user": dict(_HAP_LINH)}
    r = lien_thong._result_report(conv, proc, {"groups": groups})  # noqa: SLF001
    assert r.actions == [{"type": "lien_thong_result_set", "name": "DkksNkqHinhThuc", "value": "Trực tuyến",
                          "groups": lien_thong._result_groups(proc)}]  # noqa: SLF001
    groups[0]["value"] = "Trực tuyến"
    r = lien_thong._result_report(conv, proc, {  # noqa: SLF001
        "groups": groups, "changed": {"name": "DkksNkqHinhThuc", "value": "Trực tuyến", "ok": True}})
    assert "Giấy khai sinh" in r.display_md
    assert [(a["name"], a["value"]) for a in r.actions] == [("BhytNkqHinhThuc", "Trực tuyến")]
    groups[1]["value"] = "Trực tuyến"
    r = lien_thong._result_report(conv, proc, {  # noqa: SLF001
        "groups": groups, "changed": {"name": "BhytNkqHinhThuc", "value": "Trực tuyến", "ok": True}})
    assert not [a for a in r.actions if a.get("type") == "lien_thong_result_set"]  # ô cổng đặt sẵn không đụng


# 14/12/2026: tên thủ tục tự nhận diện theo tên trên trang DVCQG mới (QĐ 4365/QĐ-UBND Khánh Hòa), cùng một tên ở
# ke_khai_links, Auto Fill và trợ lý.
_KH_TEN_MOI = {
    "dang-ky-bien-dong-chuyen-nhuong-thua-ke-tang-cho-khanh-hoa": "Đăng ký biến động các trường hợp chuyển đổi",
    "dinh-chinh-gcn-da-cap-khanh-hoa": "Đính chính Giấy chứng nhận quyền sử dụng đất, quyền sở hữu tài sản",
    "dinh-chinh-gcn-cap-lan-dau-sai-sot-khanh-hoa": "Thu hồi Giấy chứng nhận đã cấp lần đầu không đúng quy định",
    "giao-thue-chuyen-muc-dich-dat-khanh-hoa": "Giao đất, cho thuê đất đối với trường hợp giao đất",
    "dang-ky-dat-dai-lan-dau-khanh-hoa": "Đăng ký đất đai, tài sản gắn liền với đất, cấp Giấy chứng nhận",
}


def test_ten_tu_nhan_dien_khanh_hoa_theo_trang_dvcqg_moi():
    from app.channels.handfree import procedure_registry as tro_ly

    links = {link["key"]: link for link in KE_KHAI_LINKS}
    tl = {p["key"]: p for p in tro_ly.PROCEDURES}
    for key, dau in _KH_TEN_MOI.items():
        ten = links[key]["label"]
        assert ten.startswith("Khánh Hòa - " + dau), key
        assert get_procedure(key)["label"] == ten, key
        assert tl[key]["label"] == ten.removeprefix("Khánh Hòa - "), key
    assert links["dang-ky-dat-dai-lan-dau-khanh-hoa"]["label"].endswith("lần đầu")
    assert "gia hạn" not in links["giao-thue-chuyen-muc-dich-dat-khanh-hoa"]["label"]


_KH_GAT_SO_KEYS = set(_KH_SO_KEYS) | set(_KH_VPDK_KEYS)


def _kh_wards():
    import json
    from pathlib import Path

    import app.locations.catalog as catalog

    data = json.loads((Path(catalog.__file__).parent / "data" / "vn_provinces_wards.json").read_text(encoding="utf-8"))
    return [w["full_name"] for w in next(p for p in data["provinces"] if p["code_name"] == "khanh_hoa")["wards"]]


def test_chin_thu_tuc_gat_so_khanh_hoa_chon_the_theo_cap_tai_khoan():
    """15/12/2026 người dùng chốt: tài khoản HCC tỉnh bấm thẻ Sở NN&MT; tài khoản phường/xã bấm thẻ Chi nhánh VPĐK đất đai
    của xã, xã không có chi nhánh (Đặc khu Trường Sa) về thẻ Sở NN&MT. Bảng xã ghi đúng tên danh mục ("Ninh Hoà") vì popup
    Auto Fill so tên xã nguyên chữ."""
    from app.channels.handfree.procedure_registry import get_procedure as get_tro_ly

    links = {link["key"]: link for link in KE_KHAI_LINKS if link["key"] in _KH_GAT_SO_KEYS}
    assert len(links) == 9
    tables = [link["agencyLevelByAccount"]["xa"]["submitCardIncludesByWard"] for link in links.values()]
    assert all(table == tables[0] for table in tables)
    table = tables[0]
    assert set(table) == set(_kh_wards()) - {"Đặc khu Trường Sa"}
    assert len(set(table.values())) == 15
    assert all(value.startswith("Chi nhánh Văn phòng Đăng ký đất đai ") for value in table.values())
    for key, link in links.items():
        assert link["submitCardIncludes"] == _KH_SO and link["submitCardRequired"] is True, key
        assert link["agencyLevelByAccount"]["so"] == {"submitCardIncludesByWard": {}}, key
        proc = get_tro_ly(key)
        assert proc["agencyCardIncludes"] == _KH_SO, key
        assert proc["agencyLevelByAccount"] == {
            "so": {"agencyCardIncludesByWard": {}}, "xa": {"agencyCardIncludesByWard": table}}, key


@pytest.mark.parametrize(("role", "ward", "card"), [
    ("province", "Phường Nha Trang", _KH_SO),
    ("province", "", _KH_SO),
    ("commune", "Phường Nha Trang", "Chi nhánh Văn phòng Đăng ký đất đai Nha Trang"),
    ("commune", "Xã Bác Ái Đông", "Chi nhánh Văn phòng Đăng ký đất đai Bác Ái"),
    ("commune", "Phường Ninh Hoà", "Chi nhánh Văn phòng Đăng ký đất đai Ninh Hòa"),
    ("user", "Xã Cà Ná", "Chi nhánh Văn phòng Đăng ký đất đai Thuận Nam"),
    ("commune", "Đặc khu Trường Sa", _KH_SO),
    ("commune", "", _KH_SO),
])
def test_the_nop_truc_tuyen_khanh_hoa_theo_cap_va_xa(role, ward, card):
    from app.channels.handfree.chat import flow
    from app.channels.handfree.procedure_registry import get_procedure as get_tro_ly
    from app.procedures.agency_level import with_agency_level

    loc = {"province": "Tỉnh Khánh Hòa", "ward": ward}
    for key in _KH_GAT_SO_KEYS:
        link = with_agency_level(next(item for item in KE_KHAI_LINKS if item["key"] == key), role, ward)
        # Cùng cách popup.js:submitCardIncludesFor chọn: xã có trong bảng thì lấy bảng, không thì submitCardIncludes.
        assert ((link.get("submitCardIncludesByWard") or {}).get(ward) or link["submitCardIncludes"]) == card, key
        assert link["selectSo"] is True and link["submitCardRequired"] is True, key
        conv = {"auth_user": {"role": role}, "location": loc}
        assert flow._agency_card(flow._agency_level_proc(conv, get_tro_ly(key)), loc) == card, key


def test_chuoi_the_chi_nhanh_khanh_hoa_khong_bat_nham_the_khac():
    table = next(link for link in KE_KHAI_LINKS if link["key"] == "cap-doi-gcn-khanh-hoa")["agencyLevelByAccount"]["xa"]
    names = set(table["submitCardIncludesByWard"].values())
    for wanted in names:
        assert fold(wanted) not in fold("Cơ quan thực hiện: " + _KH_SO)
        for other in names - {wanted}:
            assert fold(wanted) not in fold("Cơ quan thực hiện: " + other), (wanted, other)
