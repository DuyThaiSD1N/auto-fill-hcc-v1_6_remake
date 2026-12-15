import asyncio
import base64
import re
from types import SimpleNamespace

import fitz

from app.pipelines._shared import fold
from app.pipelines.giao_thue_chuyen_muc_dich_dat_quang_tri import attach
from app.pipelines.giao_thue_chuyen_muc_dich_dat_quang_tri.attach import planner as dispatcher
from app.pipelines.giao_thue_chuyen_muc_dich_dat_quang_tri.attach.dinh_kem_khong_tach import planner
from app.pipelines.giao_thue_chuyen_muc_dich_dat_quang_tri.attach.dinh_kem_khong_tach.prompt import SYSTEM_PROMPT
from app.pipelines.giao_thue_chuyen_muc_dich_dat_quang_tri.attach.dinh_kem_tach import planner as tach
from app.pipelines.giao_thue_chuyen_muc_dich_dat_quang_tri.attach.dinh_kem_tach.prompt import (
    SYSTEM_PROMPT as TACH_PROMPT,
)
from app.pipelines.giao_thue_chuyen_muc_dich_dat_quang_tri.process import mapper
from app.pipelines.giao_thue_chuyen_muc_dich_dat_quang_tri.process.schema import ALLOWED, UI_COMP_BY_NAME
from app.procedures.ke_khai_links import KE_KHAI_LINKS, procedure_province_slugs
from app.procedures.registry import PROCEDURES, get_attach_pipeline, get_pipeline, get_procedure

_KEY = "giao-thue-chuyen-muc-dich-dat-quang-tri"

_GCN_ROW = (
    "Một trong các giấy tờ sau: + Bản sao một trong các giấy chứng nhận: Giấy chứng nhận quyền sử dụng đất, quyền sở "
    "hữu tài sản gắn liền với đất, Giấy chứng nhận quyền sử dụng đất, Giấy chứng nhận quyền sở hữu nhà ở và quyền sử "
    "dụng đất ở … + Quyết định giao đất, quyết định cho thuê đất, quyết định cho phép chuyển mục đích sử dụng đất …"
)
_DAU_TU_ROW = (
    "Một trong các loại giấy tờ sau: + Bản sao văn bản phê duyệt dự án đầu tư, quyết định chấp thuận chủ trương đầu tư, "
    "quyết định chấp thuận chủ trương đầu tư đồng thời chấp thuận nhà đầu tư theo quy định của pháp luật về đầu tư công, "
    "pháp luật về đầu tư; văn bản phê duyệt kết quả lựa chọn nhà đầu tư đối với dự án đầu tư theo phương thức đối tác "
    "công tư (nếu có); + Bản sao văn bản của cơ quan nhà nước có thẩm quyền chấp thuận nhà đầu tư …"
)
_TANG_DAT_MAT = (
    "Phương án sử dụng tầng đất mặt theo Mẫu số 26 ban hành kèm theo Nghị định số 151/2025/NĐ-CP (đối với trường hợp "
    "chuyển mục đích sử dụng đất chuyên trồng lúa)"
)
# Cột "Tên giấy tờ" của 15 dòng thành phần hồ sơ trên cổng Quảng Trị, đúng thứ tự DOM (ảnh ánh xạ).
_ROWS = [
    "Đơn theo Mẫu số 01",
    _TANG_DAT_MAT + ".",
    "Kết quả đấu giá thuê rừng; biên bản đấu giá cho thuê rừng; danh sách người trúng đấu giá thuê rừng; thông báo "
    "hoàn thành nghĩa vụ tài chính đối với người trúng đấu giá thuê rừng (đối với trường hợp cho thuê đất và cho thuê "
    "rừng).",
    "Dự án đầu tư đối với khu rừng đề nghị giao; báo cáo điều tra, đánh giá hiện trạng rừng và bản đồ hiện trạng rừng "
    "theo quy định của pháp luật về lâm nghiệp (đối với trường hợp đề nghị giao đất và giao rừng);",
    "Đơn theo Mẫu số 04",
    _GCN_ROW,
    _DAU_TU_ROW,
    "Bản sao Phương án sử dụng đất đã được cơ quan, tổ chức có thẩm quyền phê duyệt đối với tổ chức kinh tế, đơn vị sự "
    "nghiệp công lập đã được Nhà nước giao đất, cho thuê đất trước ngày Luật Đất đai có hiệu lực thi hành;",
    _DAU_TU_ROW,
    "Bản sao Phương án sử dụng đất đã được cơ quan, tổ chức có thẩm quyền phê duyệt đối với diện tích đất thu hồi của "
    "công ty nông, lâm nghiệp quản lý, sử dụng để giao đất, cho thuê đất quy định tại các điểm c, d và đ khoản 2 Điều "
    "181 Luật Đất đai;",
    "Bản sao Phương án sử dụng đất của công ty nông, lâm nghiệp tại địa phương đã được cơ quan, tổ chức có thẩm quyền "
    "phê duyệt",
    "Bản sao văn bản phê duyệt dự án đầu tư, quyết định chấp thuận chủ trương đầu tư, quyết định chấp thuận chủ trương "
    "đầu tư đồng thời chấp thuận nhà đầu tư theo quy định của pháp luật về đầu tư; văn bản phê duyệt kết quả lựa chọn "
    "nhà đầu tư đối với dự án đầu tư theo phương thức đối tác công tư (nếu có).",
    "- " + _TANG_DAT_MAT + ";",
    "Bản sao văn bản phê duyệt kết quả lựa chọn nhà đầu tư của cơ quan nhà nước có thẩm quyền đối với trường hợp quy "
    "định tại khoản 2 Điều 116 Luật Đất đai.",
    "Một trong các giấy chứng nhận quy định tại khoản 21 Điều 3, khoản 3 Điều 256 Luật Đất đai hoặc một trong các loại "
    "giấy tờ quy định tại Điều 137 Luật Đất đai hoặc quyết định giao đất, quyết định cho thuê đất, quyết định cho phép "
    "chuyển mục đích sử dụng đất của cơ quan nhà nước có thẩm quyền theo quy định của pháp luật về đất đai qua các thời "
    "kỳ.",
]
_ALL_TYPES = ["don_de_nghi", "don_bien_dong", "to_khai_thue", "trich_luc", "gcn", "identity"]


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


def _place(item: dict) -> int | str:
    return item.get("componentIndex") or item["componentName"]


# --------------------------------------------------------------------------------------
# ĐÍNH KÈM — KHÔNG TÁCH
# --------------------------------------------------------------------------------------
def test_bundle_goes_whole_to_every_place_of_its_documents():
    """Ảnh ánh xạ: một PDF gộp cả bộ → dòng 1, 5, 6, 15 và ba lần Thêm giấy tờ, cùng tệp gốc."""
    attachments, warnings, _ = planner.build_plan_items(_files(["ho-so.pdf"]), None, {0: _ALL_TYPES})

    assert [(_place(item), item["loaiBan"]) for item in attachments] == [
        (1, "Bản chính"), (5, "Bản chính"), (6, "Bản sao"), (15, "Bản sao"),
        ("Giấy tờ nhân thân", "Bản sao"), ("Trích lục bản đồ địa chính", "Bản chính"),
        ("Tờ khai thuế, lệ phí", "Bản chính")]
    assert {item["documentName"] for item in attachments} == {"ho-so.pdf"}
    assert {item["fileIndex"] for item in attachments} == {0}
    rows = [item for item in attachments if item["target"] == "attp-row"]
    added = [item for item in attachments if item["target"] == "add-document-dialog"]
    assert all(item["untickUnplannedRows"] is True for item in rows)
    # Dòng thêm qua modal không được bỏ tick lại các dòng vừa đính; modal lỗi thì đính chung dòng 1.
    assert all("untickUnplannedRows" not in item and item["needsAddComponent"] is True for item in added)
    assert {item["fallbackComponentName"] for item in added} == {"Đơn theo Mẫu số 01"}
    assert len(warnings) == 1 and "gộp nhiều giấy tờ" in warnings[0]


def test_separate_files_each_go_to_their_own_place():
    attachments, warnings, _ = planner.build_plan_items(
        _files(["don.pdf", "gcn.pdf", "cccd.jpg", "uy-quyen.pdf"]), None,
        {0: ["don_de_nghi"], 1: ["gcn"], 2: ["identity"], 3: ["authorization"]})
    assert [(item["fileIndex"], _place(item), item["documentName"]) for item in attachments] == [
        (0, 1, "Đơn đề nghị giao, thuê, chuyển mục đích đất"),
        (1, 6, "Giấy chứng nhận quyền sử dụng đất"), (1, 15, "Giấy chứng nhận quyền sử dụng đất"),
        (2, "Giấy tờ nhân thân", "Giấy tờ nhân thân"), (3, "Văn bản ủy quyền", "Văn bản ủy quyền")]
    assert warnings == []


def test_unknown_goes_to_don_row_with_original_name_and_missing_don_warns():
    attachments, warnings, _ = planner.build_plan_items(_files(["la.pdf"]), None, {0: ["other"]})
    assert [(_place(item), item["documentName"]) for item in attachments] == [(1, "la")]
    assert "la.pdf" in warnings[0] and "Không thấy Đơn" in warnings[1]


def test_gia_han_and_project_documents_go_to_their_rows():
    attachments, _, _ = planner.build_plan_items(
        _files(["a.pdf", "b.pdf", "c.pdf", "d.pdf"]), None,
        {0: ["don_gia_han"], 1: ["phuong_an_tang_dat_mat"], 2: ["giay_to_dau_tu_tong_hop"], 3: ["ket_qua_lua_chon_nha_dau_tu"]})
    assert [_place(item) for item in attachments] == [2, 5, 7, 14]


def test_component_names_resolve_to_their_own_row_on_fe():
    for row, name in planner._ROWS.items():
        assert _fe_find_row(name, row) == row, row
    assert 9 not in planner._ROWS and 13 not in planner._ROWS  # dòng trùng dòng 7, dòng 2
    assert len({_fe_fold(name) for name in planner._ROWS.values()}) == len(planner._ROWS)


def test_attach_prompts_list_every_type():
    for doc_type in list(planner._ROUTES) + ["other"]:
        assert doc_type in SYSTEM_PROMPT and doc_type in TACH_PROMPT
    assert '"docTypes"' in SYSTEM_PROMPT and '"trangDau"' in TACH_PROMPT


# --------------------------------------------------------------------------------------
# ĐÍNH KÈM — TÁCH
# --------------------------------------------------------------------------------------
_PAGE = "Nội dung trang đủ dài để không bị coi là trang trắng của bản scan hồ sơ chuyển mục đích sử dụng đất. " * 2


def _pdf_data_url(pages: int) -> str:
    with fitz.open() as doc:
        for _ in range(pages):
            doc.new_page()
        return "data:application/pdf;base64," + base64.b64encode(doc.tobytes()).decode()


def test_dispatcher_picks_mode_from_split_setting(monkeypatch):
    calls = []

    async def fake_tach(files, options, session):
        calls.append("tach")
        return {}

    async def fake_khong_tach(files, options, session):
        calls.append("khong_tach")
        return {}

    monkeypatch.setattr(dispatcher, "plan_with_split", fake_tach)
    monkeypatch.setattr(dispatcher, "plan_without_split", fake_khong_tach)
    for options in ({"splitDocuments": True}, {}, None, {"splitDocuments": "true"}):
        asyncio.run(attach.plan([], options))
    assert calls == ["tach", "khong_tach", "khong_tach", "khong_tach"]


def test_split_sample_bundle_follows_attachment_mapping():
    """Bộ 20 trang như ảnh ánh xạ: tr.1–2 Đơn đề nghị, tr.3 Đơn biến động (tr.4 trắng), tr.5–10 ba tờ khai, tr.11 trích
    lục (tr.12 trắng), tr.13–14 GCN photo, tr.15 CCCD vợ (tr.16 trắng), tr.17 CCCD chồng (tr.18 trắng), tr.19–20 GCN màu."""
    pages = [_PAGE] * 20
    for blank in (3, 11, 15, 17):
        pages[blank] = ""
    documents = {0: [(0, "don_de_nghi", "Đơn đề nghị chuyển mục đích sử dụng đất"),
                     (2, "don_bien_dong", "Đơn đăng ký biến động đất đai"),
                     (4, "to_khai_thue", "Tờ khai thuế sử dụng đất phi nông nghiệp"),
                     (6, "to_khai_thue", "Tờ khai lệ phí trước bạ"),
                     (8, "to_khai_thue", "Tờ khai thuế sử dụng đất nông nghiệp"),
                     (10, "trich_luc", "Trích lục bản đồ địa chính"),
                     (12, "gcn", "Giấy chứng nhận quyền sử dụng đất"),
                     (14, "identity", "Căn cước"), (16, "identity", "Căn cước công dân"),
                     (18, "gcn", "Giấy chứng nhận quyền sử dụng đất")]}
    attachments, warnings, _ = tach.build_plan_items(_files(["ho-so.pdf"]), {0: pages}, documents)

    pages_of = [(_place(item), [p + 1 for p in item["sourceSegments"][0]["pageIndexes"]]) for item in attachments]
    assert pages_of == [
        (1, [1, 2]), (5, [3]), (6, [13, 14, 19, 20]), (15, [13, 14, 19, 20]),
        ("Giấy tờ nhân thân", [15, 17]), ("Trích lục bản đồ địa chính", [11]),
        ("Tờ khai thuế, lệ phí", [5, 6, 7, 8, 9, 10])]
    names = {_place(item): item["documentName"] for item in attachments}
    assert names[1] == "Đơn đề nghị chuyển mục đích sử dụng đất"
    assert names[6] == "Giấy chứng nhận quyền sử dụng đất" and names["Tờ khai thuế, lệ phí"] == "Tờ khai thuế, lệ phí"
    covered = {p for item in attachments for p in item["sourceSegments"][0]["pageIndexes"]}
    assert covered == {p for p in range(20) if pages[p]}  # không sót trang có chữ
    assert warnings == []


def test_split_unsplittable_bundle_goes_whole_like_no_split():
    attachments, warnings, _ = tach.build_plan_items(
        _files(["gop.jpg"]), {0: ["trích đoạn"]}, {0: [(0, "gcn", ""), (0, "don_de_nghi", "")]})
    assert [(_place(item), "sourceSegments" in item) for item in attachments] == [(1, False), (6, False), (15, False)]
    assert {item["documentName"] for item in attachments} == {"gop.jpg"}
    assert len(warnings) == 1


def test_split_plan_cuts_real_pdf_pages(monkeypatch):
    from app.services import ocr

    text = "\n".join(f"───── Trang {n}/3 ─────\n{_PAGE}" for n in range(1, 4))

    async def fake_ocr(files):
        return [{"name": item["name"], "type": item["type"], "text": text} for item in files]

    async def fake_chat(messages, **kwargs):
        return ('{"tep":[{"fileIndex":0,"giayTo":[{"trangDau":1,"docType":"don_de_nghi","ten":"Đơn"},'
                '{"trangDau":2,"docType":"gcn","ten":"Giấy chứng nhận"}]}]}')

    monkeypatch.setattr(ocr, "ocr_per_file", fake_ocr)
    monkeypatch.setattr(tach.client, "chat", fake_chat)
    files = [SimpleNamespace(name="ho-so.pdf", type="application/pdf", dataUrl=_pdf_data_url(3))]

    result = asyncio.run(attach.plan(files, {"splitDocuments": True}))

    assert [(item["componentIndex"], item["sourceSegments"]) for item in result["attachments"]] == [
        (1, [{"fileIndex": 0, "pageIndexes": [0]}]), (6, [{"fileIndex": 0, "pageIndexes": [1, 2]}]),
        (15, [{"fileIndex": 0, "pageIndexes": [1, 2]}])]


def test_split_falls_back_to_no_split_mode(monkeypatch):
    from app.services import ocr

    async def fake_ocr(files):
        return [{"name": item["name"], "type": item["type"], "text": "ocr"} for item in files]

    async def broken_segment(units):
        raise ValueError("JSON hỏng")

    async def fake_chat(messages, **kwargs):
        return '{"documents":[{"index":0,"docTypes":["don_de_nghi"]}]}'

    monkeypatch.setattr(ocr, "ocr_per_file", fake_ocr)
    monkeypatch.setattr(planner, "_ocr_for_classify", fake_ocr)
    monkeypatch.setattr(tach, "_segment", broken_segment)
    monkeypatch.setattr(planner.client, "chat", fake_chat)
    files = [SimpleNamespace(name="ho-so.pdf", type="application/pdf", dataUrl="x")]

    result = asyncio.run(attach.plan(files, {"splitDocuments": True}))

    assert [(item["componentIndex"], "sourceSegments" in item) for item in result["attachments"]] == [(1, False)]
    assert result["errors"][0].startswith("Tách giấy tờ: JSON hỏng")


# --------------------------------------------------------------------------------------
# ĐIỀN
# --------------------------------------------------------------------------------------
_AREA = {"tinh": "Quảng Trị", "xa": "Phường Đông Hà", "chiTietDuoiXa": "Khu phố 3"}
_OWNER = dict(
    ChuHoSo_HoTen="NGUYỄN VĂN AN",
    ChuHoSo_NgaySinh="02.03.1975",
    ChuHoSo_GioiTinh="Nam",
    ChuHoSo_SoDinhDanh="0450 7500 0001",
    ChuHoSo_NgayCap="01/02/2024",
    ChuHoSo_NoiCap="Cục Cảnh sát QLHC về TTXH",
    ChuHoSo_NoiCuTru=_AREA,
    ChuHoSo_DienThoai="0912.000.111",
    VoChong_HoTen="Lê Thị Bình",
    VoChong_SoDinhDanh="045177000002",
    Don_NoiDungDeNghi="Chuyển mục đích sử dụng đất tại thửa đất số 12, tờ bản đồ số 5, diện tích: 40 m2 đất đất trồng "
                      "cây lâu năm sang đất ở tại đô thị",
    ThuaDat_SoThua="12",
    ThuaDat_SoTo="5",
    ThuaDat_DiaChi=_AREA,
)
_AGENT = dict(
    NguoiNop_HoTen="Trần Văn Cường",
    NguoiNop_SoDinhDanh="045180000003",
    NguoiNop_NgayCap="05/06/2025",
    NguoiNop_NoiCap="Bộ Công an",
    NguoiNop_NoiCuTru={"tinh": "Quảng Trị", "xa": "Phường Đồng Hới", "chiTietDuoiXa": "Tổ 1"},
)


def _facts(**values) -> list[dict]:
    return [{"name": name, "value": value} for name, value in values.items()]


def _values(fields: list[dict]) -> dict:
    return {item["name"]: item["value"] for item in fields if not item.get("clear")}


def _cleared(fields: list[dict]) -> set[str]:
    return {item["name"] for item in fields if item.get("clear")}


def test_self_submit_fills_both_blocks_with_owner_and_eform():
    fields, warnings = mapper.enrich(_facts(**_OWNER))
    values = _values(fields)
    for prefix in ("", "owner"):
        name = (lambda key: f"data[{prefix}{key[0].upper()}{key[1:]}]") if prefix else (lambda key: f"data[{key}]")
        assert values[name("fullname")] == "Nguyễn Văn An"
        assert values[name("identityNumber")] == "045075000001"
        assert values[name("identityDate")] == "01/02/2024"
        assert values[name("identityAgency")] == "Cục Cảnh sát quản lý hành chính về trật tự xã hội"
        assert values[name("birthday")] == "02/03/1975"
        assert values[name("gender")] == "Nam"
        assert values[name("phoneNumber")] == "0912000111"
    assert values["data[address]"] == values["data[ownerAddress]"] == "Khu phố 3"
    assert values["data[province]"] == values["data[province1]"] == "Tỉnh Quảng Trị"
    assert values["data[district]"] == values["data[district1]"] == "Phường Đông Hà"
    assert values["data[isOwnerDossier]"] is True and values["data[isCheckPostOfficerQBH]"] is True
    assert values["data[noidungyeucaugiaiquyet]"] == (
        "Chuyển mục đích sử dụng đất tại thửa đất số 12, tờ bản đồ số 5, diện tích: 40 m2 đất trồng cây lâu năm sang "
        "đất ở tại đô thị")
    assert (values["data[test1]"], values["data[test2]"]) == ("045177000002", "Lê Thị Bình")
    assert (values["data[test4]"], values["data[test5]"]) == ("5", "12")
    assert values["data[diaChiThuaDat]"] == "Khu phố 3, phường Đông Hà, tỉnh Quảng Trị"
    # Không có email → xoá ô cổng đổ sẵn theo tài khoản; dân tộc giữ mặc định của cổng.
    assert _cleared(fields) == {"data[email]", "data[ownerEmail]"}
    assert not {"data[ndkethnicId]", "data[ethnicId1]"} & set(values)
    assert warnings == []


def test_authorized_submitter_in_part_one_owner_in_part_two():
    fields, warnings = mapper.enrich(_facts(**_OWNER, **_AGENT))
    values = _values(fields)
    assert values["data[fullname]"] == "Trần Văn Cường" and values["data[ownerFullname]"] == "Nguyễn Văn An"
    assert values["data[identityNumber]"] == "045180000003" and values["data[identityAgency]"] == "Bộ Công an"
    assert values["data[district]"] == "Phường Đồng Hới" and values["data[district1]"] == "Phường Đông Hà"
    assert values["data[isOwnerDossier]"] is False and "data[isCheckPostOfficerQBH]" not in values
    # Bên được ủy quyền không ghi số điện thoại → dùng số liên hệ trên Đơn, kèm cảnh báo.
    assert values["data[phoneNumber]"] == "0912000111" and len(warnings) == 1
    # Ngày sinh người nộp không có nguồn → xoá ngày sinh của tài khoản cổng đổ sẵn.
    assert "data[birthday]" in _cleared(fields) and "data[ownerBirthday]" not in _cleared(fields)


def test_submitter_mode_keeps_owner_as_submitter():
    fields, _ = mapper.enrich(_facts(**_OWNER, **_AGENT), {"submitterMode": "owner_as_submitter"})
    values = _values(fields)
    assert values["data[fullname]"] == "Nguyễn Văn An" and values["data[isOwnerDossier]"] is True


def test_missing_documents_clear_account_prefill_and_mark_required():
    fields, warnings = mapper.enrich(_facts(ThuaDat_SoThua="12", ThuaDat_SoTo="5"))
    cleared = {item["name"]: item for item in fields if item.get("clear")}
    assert set(cleared) == set(mapper.BLANK_PART_ONE + mapper.BLANK_PART_TWO)
    assert {name for name, item in cleared.items() if item.get("markEmpty")} == set(mapper.REQUIRED_BLANK)
    assert _values(fields)["data[noidungyeucaugiaiquyet]"] == (
        "Giao đất, cho thuê đất, chuyển mục đích sử dụng đất tại thửa đất số 12, tờ bản đồ số 5")
    assert warnings == ["Thiếu tên chủ hồ sơ (người sử dụng đất/người đề nghị)."]


def test_account_is_applicant_keeps_portal_part_one():
    options = {"formContext": {"applicantIdentityNumber": "045075000001"}}
    fields, _ = mapper.enrich(_facts(ChuHoSo_HoTen="Nguyễn Văn An", ChuHoSo_SoDinhDanh="045075000001"), options)
    assert not set(mapper.BLANK_PART_ONE) & _cleared(fields)
    assert "data[ownerBirthday]" in _cleared(fields)


def test_schema_fields_and_ui_names():
    assert {"VoChong_HoTen", "Don_NoiDungDeNghi", "ThuaDat_SoThua", "NguoiNop_HoTen"} <= ALLOWED
    assert {"data[test1]", "data[test2]", "data[test4]", "data[test5]", "data[diaChiThuaDat]",
            "data[isCheckPostOfficerQBH]", "data[province1]", "data[district1]"} <= set(UI_COMP_BY_NAME)


# --------------------------------------------------------------------------------------
# REGISTRY + NHẬN DIỆN + LINK KÊ KHAI
# --------------------------------------------------------------------------------------
def _detect(url: str, body: str) -> str:
    """Như bước 0 của detectProcedureKeyFromSignals (popup.js): entry textPriority đúng cổng, đủ mọi cụm, tổng dài nhất."""
    text = fold(body)
    best, best_score = "", 0
    for procedure in PROCEDURES:
        detect = procedure.get("detect") or {}
        if not detect.get("textPriority"):
            continue
        if detect.get("urlScope") and not any(scope.lower() in url for scope in detect["urlScope"]):
            continue
        phrases = [fold(phrase) for phrase in detect.get("textIncludes") or []]
        if phrases and all(phrase in text for phrase in phrases) and sum(map(len, phrases)) > best_score:
            best, best_score = procedure["key"], sum(map(len, phrases))
    return best


def test_detect_by_province_domain():
    title = get_procedure(_KEY)["label"].removeprefix("Quảng Trị - ")
    assert _detect("https://dichvucong.quangtri.gov.vn/vi/padsvc/apply-online/abc", title) == _KEY
    assert _detect("https://dichvucong.tuyenquang.gov.vn/vi/padsvc/apply-online/abc", title) != _KEY


def test_registry_wires_pipelines_and_split_support():
    procedure = get_procedure(_KEY)
    assert procedure["detect"]["urlScope"] == ["quangtri.gov.vn"]
    assert procedure["supportsSplitDocuments"] is True and procedure["hasAttachmentStep"] is True
    assert procedure_province_slugs(procedure) == ["quangtri"]
    assert get_pipeline(_KEY).__module__.startswith("app.pipelines.giao_thue_chuyen_muc_dich_dat_quang_tri.process")
    assert get_attach_pipeline(_KEY).__module__.startswith("app.pipelines.giao_thue_chuyen_muc_dich_dat_quang_tri.attach")


def test_ke_khai_link_shares_registry_key():
    links = [link for link in KE_KHAI_LINKS if link["key"] == _KEY]
    assert len(links) == 1
    # 04/12/2026: cổng đổi mã 1.013949 → 1.117088 và link DVCQG mới.
    assert links[0]["code"] == "1.117088"
    assert links[0]["url"] == "https://dichvucong.gov.vn/thu-tuc-hanh-chinh/01a0d65f-f067-743c-8f87-4073160ccb29"
    assert links[0]["label"] == get_procedure(_KEY)["label"]


def test_tro_ly_chi_tai_khoan_quang_tri_dung_pipeline_loi():
    """29/11/2026: thủ tục đưa lên trợ lý người dân, cùng key với lõi, chỉ tài khoản Quảng Trị thấy."""
    from app.channels.handfree import procedure_registry as handfree
    from app.channels.handfree.chat.field_review import registry as field_review_registry
    from app.channels.handfree.chat.procedure_picker.prompt import PROCEDURE_HINTS
    from app.channels.handfree.chat.script_mong import PROCEDURE_HMONG
    from app.procedures.portal_submit import PORTAL_SUBMIT

    procedure = handfree.get_procedure(_KEY)
    core = get_procedure(_KEY)
    link = next(link for link in KE_KHAI_LINKS if link["key"] == _KEY)
    assert "Quảng Trị - " + procedure["label"] == core["label"] == link["label"]
    assert "Quảng Trị" not in procedure["shortLabel"]
    assert procedure["detect"] == core["detect"]
    assert procedure["keKhaiUrl"] == link["url"] and handfree.procedure_code(procedure) == "1.117088"
    assert procedure["flowProfile"] == "xay-dung" and procedure["maePortal"] is True
    assert procedure["bxdFlow"]["capability"] == "supportsBxdFlowQuangTri"
    assert procedure["agencyProvince"] == "Quảng Trị" and "agencyProvinceOnly" not in procedure
    assert procedure["supportsSplitDocuments"] is True
    assert field_review_registry.get(_KEY)["required"] == ()
    assert handfree.is_allowed_in_province(procedure, "quangtri")
    assert not handfree.is_allowed_in_province(procedure, "tuyenquang")
    assert handfree.get_pipeline(_KEY) is get_pipeline(_KEY)
    assert handfree.get_attach_pipeline(_KEY) is get_attach_pipeline(_KEY)
    assert PROCEDURE_HMONG[_KEY] and PROCEDURE_HINTS[_KEY]
    assert "dichvucong.quangtri.gov.vn" in PORTAL_SUBMIT


def test_tro_ly_xa_phu_trach_thay_ma_cu_1013949():
    """15/12/2026: Xã Phú Trạch còn nộp theo mã cũ 1.013949 → trợ lý hiện mã cũ, mở link DVCQG cũ, gõ mã cũ ra thủ tục;
    tài khoản xã khác của Quảng Trị giữ 1.117088."""
    import asyncio as _asyncio

    from app.channels.handfree import procedure_registry as handfree
    from app.channels.handfree.chat import flow, intents

    link_cu = "https://dichvucong.gov.vn/thu-tuc-hanh-chinh/019d2bfa-867b-703e-a311-18fc1df76fc8"
    link_moi = "https://dichvucong.gov.vn/thu-tuc-hanh-chinh/01a0d65f-f067-743c-8f87-4073160ccb29"
    procedure = handfree.get_procedure(_KEY)
    phu_trach = {"province_slug": "quangtri", "role": "commune", "tinh": "Tỉnh Quảng Trị", "xa": "Xã Phú Trạch"}
    xa_khac = {**phu_trach, "xa": "Phường Đồng Hới"}

    ban_xa = handfree.for_account(procedure, phu_trach)
    assert handfree.procedure_code(ban_xa) == "1.013949" and ban_xa["keKhaiUrl"] == link_cu
    assert handfree.for_account(procedure, xa_khac) is procedure
    assert handfree.procedure_code(procedure) == "1.117088" and procedure["keKhaiUrl"] == link_moi

    def ma_tren_the(user):
        items = flow._service_list_card({"auth_user": user})["items"]
        return next(it["code"] for it in items if it["key"] == _KEY)

    assert ma_tren_the(phu_trach) == "1.013949"
    assert ma_tren_the(xa_khac) == "1.117088"

    conv = {"auth_user": phu_trach, "location": {"province": "Tỉnh Quảng Trị", "ward": "Xã Phú Trạch"}}
    assert flow._agency_level_proc(conv, procedure)["keKhaiUrl"] == link_cu
    assert flow._agency_level_proc({**conv, "auth_user": xa_khac}, procedure)["keKhaiUrl"] == link_moi

    picked = _asyncio.run(intents.resolve("1.013949", "greet", {"auth_user": phu_trach}))
    assert (picked.kind, picked.value) == ("pick_procedure", _KEY)
    picked = _asyncio.run(intents.resolve("1.117088", "greet", {"auth_user": xa_khac}))
    assert (picked.kind, picked.value) == ("pick_procedure", _KEY)

# ── Trợ lý: ô "Trường hợp giải quyết" của cổng có ~44 nhãn dài → thẻ hỏi 3 ý ngắn, BE ghép lại nhãn nguyên văn ──
_TH = "2043/QĐ-UBND ngày 15/10/2025 -[05-ĐĐ-CX]-Trường hợp "
_CTDT = "chấp thuận chủ trương đầu tư, chấp thuận nhà đầu tư theo pháp luật về đầu tư"
_NOP = " - Trường hợp người sử dụng đất phải nộp tiền sử dụng đất, tiền thuê đất tính theo "
_KHONG_NOP = " - Trường hợp người sử dụng đất không phải nộp tiền sử dụng đất, tiền thuê đất"
_CASES = [
    _TH + "chuyển mục đích sử dụng đất thuộc diện " + _CTDT + _NOP + "giá đất trong bảng giá đất",
    _TH + "chuyển mục đích sử dụng đất thuộc diện không " + _CTDT + _KHONG_NOP,
    _TH + "gia hạn sử dụng đất" + _NOP + "giá đất cụ thể(Miền núi)",
    _TH + "giao đất, cho thuê đất thông qua đấu thầu lựa chọn nhà đầu tư thực hiện dự án có sử dụng đất" + _NOP
    + "giá đất cụ thể",
    # Mã "Nui" mà nhãn thiếu "(Miền núi)" vẫn là miền núi; mã chen giữa nhãn (.1b) vẫn xếp đúng loại.
    _TH + "giao đất, cho thuê đất không thông qua hình thức đấu giá quyền sử dụng đất, không đấu thầu lựa chọn nhà đầu "
    "tư thực hiện dự án có sử dụng đất thuộc diện " + _CTDT + _NOP + "giá đất cụ thể-SNNMT2043Nui.05-ĐĐ-CX.1c",
    _TH + "giao đất, cho thuê đất-SNNMT2043.05-ĐĐ-CX.1b không thông qua hình thức đấu giá quyền sử dụng đất, không đấu "
    "thầu lựa chọn nhà đầu tư thực hiện dự án có sử dụng đất thuộc diện " + _CTDT + _NOP + "giá đất trong bảng giá đất",
]


def _tro_ly_conv(monkeypatch, cases=_CASES):
    from unittest.mock import AsyncMock

    from app.channels.handfree.chat import flow, store

    monkeypatch.setattr(flow.conv_store, "save", AsyncMock())
    conv = store.new_conversation()
    conv.update({"procedure_key": _KEY, "state": "guide_login", "auth_user": {"id": "u1"},
                 "client_capabilities": {"supportsMaeDialogChoice": True},
                 "mae_dialog_options": {"agency": {"options": ["UBND Phường A"], "current": "UBND Phường A"},
                                        "process": {"options": list(cases), "current": cases[0]}}})
    return flow, conv


def test_tro_ly_truong_hop_giai_quyet_hoi_ba_y_ngan(monkeypatch):
    flow, conv = _tro_ly_conv(monkeypatch)
    reply = flow._to_choose_mae_dialog(conv)
    groups = reply.cards[0]["groups"]
    assert [g["key"] for g in groups] == ["loaiHoSo", "tienDat", "khuVuc"]
    assert all(len(o["label"]) <= 110 for g in groups for o in g["options"])
    assert [g["selected"] for g in groups] == [5, 1, 0]  # lựa chọn cổng đang để
    assert "2043/QĐ-UBND" not in reply.display_md and "2043" not in reply.tts_text
    facets = flow._mae_process_facets(conv)
    assert [tuple(flow._mae_facet_pick(f, label) for f in facets) for label in _CASES] == [
        (5, 1, 0), (6, 0, 0), (7, 2, 1), (2, 2, 0), (0, 2, 1), (0, 1, 0)]


def test_tro_ly_chon_ba_y_thi_dien_dung_nhan_cong(monkeypatch):
    from app.channels.handfree.chat.intents import Intent

    flow, conv = _tro_ly_conv(monkeypatch)
    flow._to_choose_mae_dialog(conv)
    conv["state"] = "choose_mae_dialog"
    reply = asyncio.run(flow.handle_turn(conv, Intent("action", "set_mae_dialog",
                                                      {"loaiHoSo": 7, "tienDat": 2, "khuVuc": 1})))
    action = next(a for a in reply.actions if a["type"] == "fill_mae_agency")
    assert action["processExact"] == _CASES[2]
    assert "Gia hạn sử dụng đất · Nộp theo giá đất cụ thể · Miền núi" in reply.display_md


def test_tro_ly_to_hop_cong_khong_co_thi_hoi_lai(monkeypatch):
    from app.channels.handfree.chat.intents import Intent

    flow, conv = _tro_ly_conv(monkeypatch)
    conv["state"] = "choose_mae_dialog"
    reply = asyncio.run(flow.handle_turn(conv, Intent("action", "set_mae_dialog",
                                                      {"loaiHoSo": 2, "tienDat": 0, "khuVuc": 0})))
    assert conv["state"] == "choose_mae_dialog" and not reply.actions
    assert "cổng không có trường hợp" in reply.display_md and reply.cards[0]["kind"] == "mae_dialog_choice"


def test_tro_ly_cong_doi_nhan_thi_hien_danh_sach_nguyen_van(monkeypatch):
    flow, conv = _tro_ly_conv(monkeypatch, _CASES + ["Trường hợp khác chưa từng có"])
    assert flow._mae_process_facets(conv) == []
    (group,) = flow._mae_dialog_card(conv)["groups"]
    assert group["key"] == "process" and group["options"][-1]["label"] == "Trường hợp khác chưa từng có"


# ── Trợ lý: mọi tài khoản Quảng Trị thấy tên ĐẦY ĐỦ các thủ tục đất đai (người dùng chốt 01/12/2026: ban đầu chỉ xã Hướng
# Phùng, rồi mở cho cả tỉnh) ──
def _qt_conv(slug="quangtri", xa="Xã Hướng Phùng"):
    return {"auth_user": {"id": "u1", "province_slug": slug, "tinh": "Tỉnh Quảng Trị", "xa": xa},
            "client_capabilities": {}}


def test_tro_ly_quang_tri_hien_ten_day_du_thu_tuc_dat_dai():
    from app.channels.handfree import procedure_registry as handfree
    from app.channels.handfree.chat import flow

    dat_dai = handfree._TEN_DAY_DU_THEO_TINH["quangtri"]
    assert _KEY in dat_dai and "xac-nhan-dieu-kien-dien-tich-nha-o-dang-ky-thuong-tru-quang-tri" not in dat_dai
    for key in dat_dai:  # mọi key là thủ tục riêng Quảng Trị, có tên ngắn khác tên đầy đủ
        proc = handfree.get_procedure(key)
        assert proc["provinceOnly"] == ["quangtri"] and proc["shortLabel"] != proc["label"], key
    for xa in ("Xã Hướng Phùng", "Phường Đông Hà", ""):  # mọi xã của tỉnh, kể cả tài khoản không ghi xã
        items = {item["key"]: item for item in flow._service_list_card(_qt_conv(xa=xa))["items"]}
        for key in dat_dai:
            assert items[key]["title"] == handfree.get_procedure(key)["label"] and "label" not in items[key], (xa, key)
        # thủ tục không phải đất đai giữ tên ngắn
        nha_o = handfree.get_procedure("xac-nhan-dieu-kien-dien-tich-nha-o-dang-ky-thuong-tru-quang-tri")
        assert items[nha_o["key"]]["title"] == nha_o["shortLabel"]
        assert items["ket-hon"]["title"] == handfree.get_procedure("ket-hon")["shortLabel"]
    assert flow._proc_label({**_qt_conv(), "procedure_key": _KEY}) == handfree.get_procedure(_KEY)["label"]


def test_tro_ly_tinh_khac_giu_ten_ngan():
    from app.channels.handfree import procedure_registry as handfree
    from app.channels.handfree.chat import flow

    proc = handfree.get_procedure(_KEY)
    # Tài khoản thiếu tỉnh vẫn thấy thủ tục (không khóa tỉnh) nhưng giữ tên ngắn.
    for conv in (_qt_conv(slug=""), {}):
        items = {item["key"]: item for item in flow._service_list_card(conv)["items"]}
        assert items[_KEY]["title"] == proc["shortLabel"] and items[_KEY]["label"] == proc["label"]
    assert handfree.display_label(proc, "laichau") == proc["shortLabel"]
    assert handfree.display_label(proc, "quangtri") == proc["label"]


def test_tro_ly_quang_tri_cau_xac_nhan_dung_ten_day_du_va_gui_ten_cho_sidebar(monkeypatch):
    from unittest.mock import AsyncMock

    from app.channels.handfree import procedure_registry as handfree
    from app.channels.handfree.chat import flow, router, store
    from app.channels.handfree.chat.intents import Intent

    monkeypatch.setattr(flow.conv_store, "save", AsyncMock())
    conv = store.new_conversation()
    conv.update(_qt_conv(xa="Phường Đông Hà"))
    reply = asyncio.run(flow.handle_turn(conv, Intent("action", "pick_procedure", {"key": _KEY})))
    label = handfree.get_procedure(_KEY)["label"]
    # Chữ đậm trong câu đúng bằng tên sidebar nhận (sidebar gọn 2 dòng + "Xem thêm"); lời đọc đủ tên.
    assert f"**{label}**" in reply.display_md and label in reply.tts_text
    assert router._serialize(conv, reply)["procedure_title"] == label
    conv["last_reply"] = {"display_md": reply.display_md, "cards": [], "chips": []}
    assert router._last_reply_for_restore(conv)["procedure_title"] == label


# ── Nút gạt "Phường/Xã | Sở" trên thẻ nơi làm (người dùng chốt 02/12/2026) ──
_SO_CAPS = {"supportsAgencySoToggle": True, "supportsAgencyCard": True, "supportsSoAgency": True,
            "supportsReplaceLast": True, "supportsProcedureFirst": True}


def _qt_xa_conv(xa="Phường Đồng Hới", role="commune", slug="quangtri", caps=None):
    conv = _qt_conv(slug=slug, xa=xa)
    conv["auth_user"]["role"] = role
    conv["client_capabilities"] = dict(_SO_CAPS if caps is None else caps)
    conv["location"] = {"province": "Tỉnh Quảng Trị", "province_slug": "quangtri", "ward": xa}
    return conv


def test_tro_ly_quang_tri_bang_khu_vuc_vpdk_khop_danh_muc_xa():
    from app.channels.handfree import procedure_registry as handfree
    from app.locations.catalog import WARDS_BY_SLUG

    by_ward = handfree._QT_THE_CHI_NHANH_THEO_XA
    communes = set(WARDS_BY_SLUG["quangtri"]["communes"])
    # 77 xã/phường của file khu vực đều đúng chữ danh mục; chỉ Đặc khu Cồn Cỏ vắng (bấm thẻ đầu như luồng Sở chung).
    assert len(by_ward) == 77 and set(by_ward) <= communes, set(by_ward) - communes
    assert communes - set(by_ward) == {"Đặc khu Cồn Cỏ"}
    assert len(set(by_ward.values())) == 17
    assert by_ward["Phường Đồng Hới"] == "Chi nhánh Văn phòng Đăng ký đất đai khu vực VI - tỉnh Quảng Trị"
    assert by_ward["Xã Nam Gianh"] == "Chi nhánh Văn phòng Đăng ký đất đai khu vực II - tỉnh Quảng Trị"
    assert by_ward["Xã Hướng Phùng"] == "Chi nhánh Văn phòng Đăng ký đất đai khu vực XVII - tỉnh Quảng Trị"
    assert by_ward["Phường Quảng Trị"] == "Chi nhánh Văn phòng Đăng ký đất đai khu vực XIII - tỉnh Quảng Trị"
    # Chuỗi chốt thẻ của khu vực này không nằm trong thẻ khu vực khác (I ⊄ II, XI…).
    for card in set(by_ward.values()):
        assert [other for other in set(by_ward.values()) if fold(card) in fold(other)] == [card]
    # Thủ tục đất đai Quảng Trị CẤP TỈNH (chỉ chọn Tỉnh) có nút gạt (chỉ cho tài khoản Quảng Trị); thủ tục cấp xã thì không.
    co_nut = {key for key in handfree._DAT_DAI_QUANG_TRI if "agencySoToggle" in handfree.get_procedure(key)}
    # 17 thủ tục: 11 cũ + 1.012791 thu hồi GCN đã cấp không đúng quy định (03/12/2026) + 1.012781 diện tích tăng thêm do
    # thay đổi ranh giới, 1.013980 biến động theo thỏa thuận hộ gia đình, 1.014367 cấp đổi GCN + đăng ký tài sản, 1.014366
    # cấp đổi GCN + biến động đổi tên / thay đổi thông tin, 1.014365 tách / hợp thửa đồng thời chuyển quyền (05/12/2026) +
    # 1.117058 cấp đổi GCN do đo đạc lại (08/12/2026).
    assert _TINH_KEY in co_nut and _KEY not in co_nut and len(co_nut) == 18
    for key in handfree._DAT_DAI_QUANG_TRI:
        proc = handfree.get_procedure(key)
        assert (key in co_nut) is bool(proc.get("agencyProvinceOnly")), key
        if key in co_nut:
            toggle = proc["agencySoToggle"]
            assert toggle["accountProvince"] == "quangtri" and toggle["so"]["agencyCardIncludesByWard"] == by_ward, key


# Thủ tục cấp tỉnh (luồng thường chỉ chọn Tỉnh) dùng để thử nút gạt.
_TINH_KEY = "tach-thua-hop-thua-dat-quang-tri"


def test_tro_ly_quang_tri_thu_tuc_cap_tinh_mac_dinh_so_va_bam_the_chi_nhanh_theo_phuong(monkeypatch):
    from unittest.mock import AsyncMock

    from app.channels.handfree.chat import flow, store
    from app.channels.handfree.chat.intents import Intent

    monkeypatch.setattr(flow.conv_store, "save", AsyncMock())
    conv = store.new_conversation()
    conv.update(_qt_xa_conv())
    reply = asyncio.run(flow.handle_turn(conv, Intent("action", "pick_procedure", {"key": _TINH_KEY})))
    card = next(c for c in reply.cards if c["kind"] == "location_picker")
    # Người dùng đổi chữ ô thứ hai "Sở" → "Văn phòng đất đai" (03/12/2026); câu xác nhận đọc tên chi nhánh theo phường.
    toggle = card["agencySoToggle"]
    assert {k: toggle[k] for k in ("current", "soLabel", "soText")} == {
        "current": "so", "soLabel": "Văn phòng Đăng ký đất đai - tỉnh Quảng Trị", "soText": "Văn phòng đất đai"}
    assert "tại **Chi nhánh Văn phòng Đăng ký đất đai khu vực VI - tỉnh Quảng Trị**" in reply.display_md

    proc = flow._agency_level_proc(conv, flow.get_procedure(_TINH_KEY))  # noqa: SLF001
    loc = conv["location"]
    r = flow._guide_login_on_page(conv, proc, dict(loc), {"agencyBlock": True})  # noqa: SLF001
    assert r.actions == [{"type": "select_agency", "province": r.actions[0]["province"], "ward": "",
                          "soMode": True,
                          "soAgency": "Sở Nông nghiệp và Môi trường",
                          "cardIncludes": "Chi nhánh Văn phòng Đăng ký đất đai khu vực VI - tỉnh Quảng Trị"}]
    assert "Quảng Trị" in r.actions[0]["province"]
    # Không thấy thẻ (lệnh chọn chạy lại khi khối cơ quan còn trên trang) → chỉ dặn một lần.
    conv["state"] = "guide_login"
    missing = Intent("event", "agency_card_missing", {"value": "x"})
    assert "khu vực VI - tỉnh Quảng Trị" in asyncio.run(flow.handle_turn(conv, missing)).display_md
    assert asyncio.run(flow.handle_turn(conv, missing)).display_md == ""
    conv["state"] = "confirm_procedure"

    # Chọn phường khác trên thẻ (vẫn đang gạt Sở) → chi nhánh theo phường vừa chọn.
    reply = asyncio.run(flow.handle_turn(conv, Intent("action", "set_location",
                                                      {"province_slug": "quangtri", "ward": "Xã Hướng Phùng"})))
    assert "Chi nhánh Văn phòng Đăng ký đất đai khu vực XVII - tỉnh Quảng Trị**" in reply.display_md
    proc = flow._agency_level_proc(conv, flow.get_procedure(_TINH_KEY))  # noqa: SLF001
    conv["agency_dispatched_at"] = 0
    r = flow._guide_login_on_page(conv, proc, dict(conv["location"]), {"agencyBlock": True})  # noqa: SLF001
    assert r.actions[0]["cardIncludes"] == "Chi nhánh Văn phòng Đăng ký đất đai khu vực XVII - tỉnh Quảng Trị"
    # Người dùng chốt 03/12/2026: ô thứ hai trên cổng LUÔN là Sở NN&MT, chi nhánh chỉ chốt thẻ "Nộp trực tuyến".
    assert r.actions[0]["soAgency"] == "Sở Nông nghiệp và Môi trường"
    # Xã vắng bảng khu vực (Đặc khu Cồn Cỏ) → giữ Sở NN&MT, không chốt thẻ.
    cc = dict(conv["location"], ward="Đặc khu Cồn Cỏ")
    assert flow._so_agency(proc, cc) == "Sở Nông nghiệp và Môi trường"  # noqa: SLF001
    assert flow._agency_card(proc, cc) == ""  # noqa: SLF001

    # Gạt về "Phường/Xã" → câu xác nhận sửa tại chỗ, luồng chọn cơ quan như cũ (chỉ Tỉnh, không gạt Sở).
    reply = asyncio.run(flow.handle_turn(conv, Intent("action", "set_agency_level", {"level": "xa"})))
    assert reply.replace_last and "tại **Xã Hướng Phùng, Tỉnh Quảng Trị**" in reply.display_md
    assert next(c for c in reply.cards if c["kind"] == "location_picker")["agencySoToggle"]["current"] == "xa"
    proc = flow._agency_level_proc(conv, flow.get_procedure(_TINH_KEY))  # noqa: SLF001
    conv["agency_dispatched_at"] = 0
    r = flow._guide_login_on_page(conv, proc, dict(conv["location"]), {"agencyBlock": True})  # noqa: SLF001
    action = r.actions[0]
    assert action["ward"] == "" and "soMode" not in action and "cardIncludes" not in action

    # Chọn thủ tục khác rồi quay lại → về mặc định "Sở".
    asyncio.run(flow.handle_turn(conv, Intent("action", "pick_procedure",
                                              {"key": "cap-doi-gcn-quyen-su-dung-dat-quang-tri"})))
    assert conv["agency_so_toggle"] == ""


def test_tro_ly_quang_tri_chon_van_phong_dat_dai_trong_list(monkeypatch):
    """Người dùng chốt 03/12/2026: tích "Văn phòng đất đai" thì thẻ có list 17 chi nhánh để chọn (không khoá theo xã);
    mặc định chi nhánh của phường đang chọn, chọn chi nhánh khác thì cổng chọn đúng văn phòng đó."""
    from unittest.mock import AsyncMock

    from app.channels.handfree.chat import flow, store
    from app.channels.handfree.chat.intents import Intent

    monkeypatch.setattr(flow.conv_store, "save", AsyncMock())
    conv = store.new_conversation()
    conv.update(_qt_xa_conv())
    vi = "Chi nhánh Văn phòng Đăng ký đất đai khu vực VI - tỉnh Quảng Trị"
    xi = "Chi nhánh Văn phòng Đăng ký đất đai khu vực XI - tỉnh Quảng Trị"
    reply = asyncio.run(flow.handle_turn(conv, Intent("action", "pick_procedure", {"key": _TINH_KEY})))
    toggle = next(c for c in reply.cards if c["kind"] == "location_picker")["agencySoToggle"]
    assert len(toggle["options"]) == 17 and toggle["options"][5]["name"] == vi
    assert "Phường Đồng Hới" in toggle["options"][5]["wards"]
    assert toggle["office"] == toggle["wardOffice"] == vi

    # Chọn khu vực XI trong list → thẻ nơi làm, câu xác nhận và thẻ "Nộp trực tuyến" theo XI; ô thứ hai vẫn Sở NN&MT.
    reply = asyncio.run(flow.handle_turn(conv, Intent("action", "set_agency_level", {"level": "so", "office": xi})))
    toggle = next(c for c in reply.cards if c["kind"] == "location_picker")["agencySoToggle"]
    assert toggle["office"] == xi and toggle["wardOffice"] == vi
    assert f"tại **{xi}**" in reply.display_md
    proc = flow._agency_level_proc(conv, flow.get_procedure(_TINH_KEY))  # noqa: SLF001
    r = flow._guide_login_on_page(conv, proc, dict(conv["location"]), {"agencyBlock": True})  # noqa: SLF001
    assert r.actions[0]["soAgency"] == "Sở Nông nghiệp và Môi trường" and r.actions[0]["cardIncludes"] == xi

    # Tên lạ không nhận; đổi phường → về chi nhánh của phường mới.
    flow._apply_agency_level(conv, {"level": "so", "office": "Văn phòng bịa"})  # noqa: SLF001
    assert conv["agency_so_office"]["name"] == xi
    reply = asyncio.run(flow.handle_turn(conv, Intent("action", "set_location",
                                                      {"province_slug": "quangtri", "ward": "Xã Hướng Phùng"})))
    toggle = next(c for c in reply.cards if c["kind"] == "location_picker")["agencySoToggle"]
    assert toggle["office"] == toggle["wardOffice"] == "Chi nhánh Văn phòng Đăng ký đất đai khu vực XVII - tỉnh Quảng Trị"

    # Đặc khu Cồn Cỏ (vắng bảng) vẫn chọn được văn phòng trong list.
    conv["location"]["ward"] = "Đặc khu Cồn Cỏ"
    flow._apply_agency_level(conv, {"level": "so", "office": xi})  # noqa: SLF001
    proc = flow._agency_level_proc(conv, flow.get_procedure(_TINH_KEY))  # noqa: SLF001
    assert flow._so_agency(proc, conv["location"]) == "Sở Nông nghiệp và Môi trường"  # noqa: SLF001
    assert flow._agency_card(proc, conv["location"]) == xi  # noqa: SLF001

    # Chọn thủ tục khác → bỏ lựa chọn văn phòng.
    asyncio.run(flow.handle_turn(conv, Intent("action", "pick_procedure",
                                              {"key": "cap-doi-gcn-quyen-su-dung-dat-quang-tri"})))
    assert conv["agency_so_office"] == {}


def test_tro_ly_quang_tri_noi_doi_phuong_xa_hoac_so_tren_the_noi_lam(monkeypatch):
    """Người dùng chốt 02/12/2026: ở thẻ nơi làm đất đai Quảng Trị, nói "làm ở Sở" / "làm ở phường (tên)" là trợ lý đổi
    lại như bấm trên thẻ — đang tích Sở mà nói làm ở phường thì gạt sang Phường/ Xã; "phường khác" thì hỏi tên."""
    import json
    from unittest.mock import AsyncMock

    from app.channels.handfree.chat import flow, intents, store
    from app.channels.handfree.chat.intents import Intent
    from app.channels.handfree.chat.place_picker import agent

    monkeypatch.setattr(flow.conv_store, "save", AsyncMock())
    conv = store.new_conversation()
    conv.update(_qt_xa_conv())
    asyncio.run(flow.handle_turn(conv, Intent("action", "pick_procedure", {"key": _TINH_KEY})))
    prompts = []

    def tra_loi(data):
        async def _chat(messages, **_):
            prompts.append(messages[0]["content"])
            return json.dumps(data, ensure_ascii=False)
        monkeypatch.setattr(agent, "llm_chat", _chat)

    def noi(data, cau="x"):
        tra_loi(data)
        return asyncio.run(flow.handle_turn(conv, asyncio.run(intents._pick_place(cau, conv))))  # noqa: SLF001

    # "Chuyển sang làm ở phường" → ô "Phường/ Xã"; prompt có khoá agency_level với lựa chọn đang có.
    reply = noi({"ward_name": "", "agency_level": "xa"})
    assert '"agency_level"' in prompts[-1] and "đang chọn Văn phòng đất đai" in prompts[-1]
    assert conv["agency_so_toggle"] == "xa"
    assert "tại **Phường Đồng Hới, Tỉnh Quảng Trị**" in reply.display_md
    assert next(c for c in reply.cards if c["kind"] == "location_picker")["agencySoToggle"]["current"] == "xa"
    # "Làm ở Sở" → về ô Sở, chi nhánh theo phường đang chọn.
    reply = noi({"agency_level": "so"})
    assert "đang chọn Phường/ Xã" in prompts[-1] and conv["agency_so_toggle"] == "so"
    assert '"Phường/ Xã | Văn phòng đất đai"' in prompts[-1]
    assert "Chi nhánh Văn phòng Đăng ký đất đai khu vực VI - tỉnh Quảng Trị**" in reply.display_md
    # Đang tích Sở mà nói làm ở phường CÓ TÊN → đổi phường VÀ gạt ô Phường/ Xã, kể cả khi LLM (có lịch sử) trả rỗng.
    reply = noi({"ward_name": "Xã Hướng Phùng", "agency_level": ""}, "tôi muốn làm ở xã Hướng Phùng")
    assert conv["location"]["ward"] == "Xã Hướng Phùng" and conv["agency_so_toggle"] == "xa"
    assert "tại **Xã Hướng Phùng, Tỉnh Quảng Trị**" in reply.display_md
    # Không tên, LLM trả rỗng (ca thật req c-0379ef087cb5433b9e53: câu trước đã nêu phường) → vẫn gạt ô.
    noi({"agency_level": "so"})
    reply = noi({"ward_name": "", "agency_level": ""}, "tôi muốn làm ở phường")
    assert conv["agency_so_toggle"] == "xa" and "phường/xã nào" not in reply.display_md
    # "Làm ở phường khác" chưa nêu tên → gạt ô và hỏi phường/xã nào, giữ phường cũ.
    noi({"agency_level": "so"})
    reply = noi({"ward_name": "", "agency_level": ""}, "chuyển sang làm ở phuong khac")
    assert "phường/xã nào" in reply.display_md and conv["location"]["ward"] == "Xã Hướng Phùng"
    assert conv["agency_so_toggle"] == "xa"
    assert next(c for c in reply.cards if c["kind"] == "location_picker")["agencySoToggle"]["current"] == "xa"
    # Nói rõ Sở dù câu có chữ "xã" (LLM trả "so") → giữ Sở, chi nhánh theo xã nêu tên.
    reply = noi({"ward_name": "Phường Đông Hà", "agency_level": "so"}, "làm ở Sở, chi nhánh phường Đông Hà")
    assert conv["agency_so_toggle"] == "so" and conv["location"]["ward"] == "Phường Đông Hà"
    assert "Chi nhánh Văn phòng Đăng ký đất đai khu vực XI - tỉnh Quảng Trị**" in reply.display_md

    # Nói "văn phòng đất đai" mà LLM trả rỗng → vẫn tích ô "Văn phòng đất đai", chi nhánh theo phường đang chọn.
    noi({"agency_level": "xa"})
    reply = noi({"ward_name": "", "agency_level": ""}, "tôi muốn nộp ở văn phòng đất đai")
    assert conv["agency_so_toggle"] == "so"
    assert "Chi nhánh Văn phòng Đăng ký đất đai khu vực XI - tỉnh Quảng Trị**" in reply.display_md

    # Thủ tục không có lựa chọn Sở: prompt không có khoá, model lỡ trả agency_level cũng bỏ qua.
    conv2 = store.new_conversation()
    conv2.update(_qt_xa_conv())
    asyncio.run(flow.handle_turn(conv2, Intent("action", "pick_procedure", {"key": _KEY})))
    tra_loi({"agency_level": "xa"})
    intent = asyncio.run(intents._pick_place("x", conv2))  # noqa: SLF001
    assert '"agency_level"' not in prompts[-1] and intent.payload["agency_level"] == ""
    assert "agency_so_toggle" not in conv2 or not conv2["agency_so_toggle"]


def test_auto_fill_lua_chon_phuong_xa_so_dat_dai_quang_tri():
    """Người dùng chốt 02/12/2026: Auto Fill chọn văn phòng như trợ lý — link đất đai Quảng Trị cấp tỉnh khai
    agencySoToggle, API chỉ gửi cho tài khoản cấp xã Quảng Trị kèm bảng Sở + thẻ chi nhánh theo xã (chung bảng với trợ lý)."""
    from app.channels.handfree import procedure_registry as handfree
    from app.procedures import router
    from app.procedures.ke_khai_links import AGENCY_SO_TOGGLES, KE_KHAI_LINKS

    # Đúng 18 thủ tục có nút gạt bên trợ lý, link Auto Fill cùng key khai đủ. Link cấp tỉnh mới khai trước khi làm pipeline
    # (trợ lý chưa có thủ tục cùng key) đã có lựa chọn ở Auto Fill — làm pipeline + đưa lên trợ lý thì phải thêm key vào
    # _DAT_DAI_QUANG_TRI để hai bên khớp (1.012791 đã thêm ngày 03/12/2026; 1.012781, 1.013980, 1.014367, 1.014366
    # và 1.014365 ngày 05/12/2026; 1.117058 ngày 08/12/2026).
    co_nut = {key for key in handfree._DAT_DAI_QUANG_TRI if "agencySoToggle" in handfree.get_procedure(key)}
    link_co_nut = {link["key"] for link in KE_KHAI_LINKS if link.get("agencySoToggle") == "quangtri"}
    assert {key for key in link_co_nut if handfree.get_procedure(key)} == co_nut
    assert "thu-hoi-gcn-da-cap-khong-dung-quy-dinh-quang-tri" in co_nut
    so = AGENCY_SO_TOGGLES["quangtri"]["so"]
    assert so["submitCardIncludesByWard"] is handfree._QT_THE_CHI_NHANH_THEO_XA  # một bảng cho cả hai kênh
    assert so["selectSo"] is True and so["submitCardRequired"] is True
    assert so["soAgencyByProvince"] == {"quangtri": "Sở Nông nghiệp và Môi trường"}
    # Ô thứ hai trên cổng luôn Sở NN&MT (người dùng chốt 03/12/2026) — không có bảng chọn chi nhánh ở ô đó.
    assert "soAgencyByWard" not in so
    # List văn phòng đủ 17 chi nhánh của bảng khu vực.
    assert {o["name"] for o in AGENCY_SO_TOGGLES["quangtri"]["soOptions"]} == set(handfree._QT_THE_CHI_NHANH_THEO_XA.values())
    assert AGENCY_SO_TOGGLES["quangtri"]["soText"] == "Văn phòng đất đai"
    toggle = handfree.get_procedure(_TINH_KEY)["agencySoToggle"]
    assert toggle["soLabel"] == AGENCY_SO_TOGGLES["quangtri"]["soLabel"]
    assert toggle["soText"] == "Văn phòng đất đai"
    assert "agencySoByWard" not in toggle["so"]
    assert toggle["so"]["agencySoByProvince"] == {"quangtri": "Sở Nông nghiệp và Môi trường"}

    def goi(user):
        res = asyncio.run(router.ke_khai_links(user))
        return {link["key"]: link for link in res["links"]}, res.get("agencySoToggles")

    links, toggles = goi({"role": "commune", "tinh": "Tỉnh Quảng Trị", "xa": "Phường Đồng Hới"})
    assert links[_TINH_KEY]["agencySoToggle"] == "quangtri" and toggles == {"quangtri": AGENCY_SO_TOGGLES["quangtri"]}
    assert "agencySoToggle" not in links[_KEY]  # thủ tục cấp xã không có lựa chọn
    # Tài khoản Auto Fill role "user" gắn xã Quảng Trị (vd donghatest) cũng có lựa chọn.
    links, toggles = goi({"role": "user", "tinh": "Tỉnh Quảng Trị", "xa": "Phường Đông Hà"})
    assert links[_TINH_KEY]["agencySoToggle"] == "quangtri" and "quangtri" in toggles
    # Tài khoản tỉnh, tài khoản tỉnh khác (không thấy thủ tục Quảng Trị), khách → không lựa chọn, không bảng.
    for user in ({"role": "province", "tinh": "Tỉnh Quảng Trị"}, {"role": "commune", "tinh": "Tỉnh Khánh Hòa"}):
        links, toggles = goi(user)
        assert toggles == {} and not any("agencySoToggle" in link for link in links.values())
    res = asyncio.run(router.ke_khai_links(None))
    assert "agencySoToggles" not in res and not any("agencySoToggle" in link for link in res["links"])


def test_tro_ly_nut_gat_so_chi_cho_tai_khoan_xa_quang_tri_ban_moi():
    from app.channels.handfree.chat import flow

    proc = flow.get_procedure(_TINH_KEY)
    assert flow._agency_so_level(_qt_xa_conv(), proc) == "so"  # noqa: SLF001
    # Tài khoản tỉnh, tài khoản tỉnh khác, extension cũ chưa có nút gạt, thủ tục không khai nút → luồng cũ.
    assert flow._agency_so_level(_qt_xa_conv(role="province"), proc) == ""  # noqa: SLF001
    assert flow._agency_so_level(_qt_xa_conv(slug="khanhhoa"), proc) == ""  # noqa: SLF001
    assert flow._agency_so_level(_qt_xa_conv(caps={"supportsAgencyCard": True}), proc) == ""  # noqa: SLF001
    assert flow._agency_so_level(_qt_xa_conv(), flow.get_procedure("ket-hon")) == ""  # noqa: SLF001
    # Thủ tục đất đai Quảng Trị cấp xã (chọn Tỉnh + Xã) không có nút gạt.
    assert flow._agency_so_level(_qt_xa_conv(), flow.get_procedure(_KEY)) == ""  # noqa: SLF001
    conv = {**_qt_xa_conv(role="province"), "state": "confirm_procedure", "procedure_key": _TINH_KEY}
    assert "agencySoToggle" not in flow._location_card(conv)  # noqa: SLF001
    assert flow._apply_agency_level(conv, {"level": "xa"}).display_md == ""  # noqa: SLF001
    assert "agency_so_toggle" not in conv
