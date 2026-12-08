import asyncio
import base64
from types import SimpleNamespace

import fitz

from app.pipelines._shared import fold
from app.pipelines._shared import khanh_hoa_tach_giay_to
from app.pipelines.xoa_dang_ky_bien_phap_bao_dam_khanh_hoa import attach
from app.pipelines.xoa_dang_ky_bien_phap_bao_dam_khanh_hoa.attach import planner as dispatcher
from app.pipelines.xoa_dang_ky_bien_phap_bao_dam_khanh_hoa.attach.dinh_kem_khong_tach import planner
from app.pipelines.xoa_dang_ky_bien_phap_bao_dam_khanh_hoa.process import mapper
from app.pipelines.xoa_dang_ky_bien_phap_bao_dam_khanh_hoa.process.schema import ALLOWED, COMPACT_COMP_BY_NAME
from app.procedures.ke_khai_links import KE_KHAI_LINKS, procedure_province_slugs
from app.procedures.registry import PROCEDURES, get_attach_pipeline, get_pipeline, get_procedure

_KEY = "xoa-dang-ky-bien-phap-bao-dam-khanh-hoa"

# Cột "Tên giấy tờ" của 13 dòng trên cổng Khánh Hòa (ảnh ánh xạ), rút gọn chữ dài nhưng giữ đoạn đặc trưng.
_ROWS = [
    "Văn bản có nội dung thể hiện việc bên nhận bảo đảm đồng ý xóa đăng ký hoặc xác nhận việc bảo đảm đã chấm dứt trong "
    "trường hợp người yêu cầu xóa đăng ký không phải là bên nhận bảo đảm",
    "Giấy chứng nhận (bản gốc) trong trường hợp tài sản bảo đảm có Giấy chứng nhận (khoản 2 Điều 33 Nghị định số "
    "99/2022/NĐ-CP). Bản gốc Giấy chứng nhận đối với quyền sử dụng đất",
    "Phiếu yêu cầu theo Mẫu số 03a tại Phụ lục (01 bản chính) (khoản 1 Điều 33 Nghị định số 99/2022/NĐ-CP).",
    "Hợp đồng hoặc văn bản khác đã có hiệu lực pháp luật chứng minh việc chuyển giao hợp pháp tài sản bảo đảm trong trường "
    "hợp người yêu cầu xóa đăng ký là người nhận chuyển giao hợp pháp tài sản bảo đảm",
    "Hợp đồng mua bán tài sản đấu giá đã có hiệu lực pháp luật hoặc Văn bản xác nhận kết quả thi hành án trong trường hợp "
    "người yêu cầu xóa đăng ký là cơ quan thi hành án dân sự",
    "Văn bản của cơ quan có thẩm quyền có nội dung về việc bên nhận bảo đảm là tổ chức kinh tế không phải là tổ chức tín "
    "dụng trong trường hợp trở thành doanh nghiệp có vốn đầu tư nước ngoài",
    "Văn bản xác nhận của cơ quan có thẩm quyền về việc giải thể pháp nhân trong trường hợp xóa đăng ký quy định tại điểm l "
    "khoản 1 Điều 20",
    "Trường hợp thực hiện thông qua người đại diện thì văn bản có nội dung về đại diện là tài liệu phải có trong hồ sơ "
    "đăng ký",
    "Trường hợp bên bảo đảm hoặc bên nhận bảo đảm gồm nhiều người thì phải có đầy đủ chữ ký, con dấu (nếu có) của các chủ "
    "thể này",
    "Trường hợp xóa đăng ký liên quan đến nhiều biện pháp bảo đảm đã được đăng ký mà các biện pháp bảo đảm này có cùng một "
    "bên nhận bảo đảm",
    "Trường hợp được miễn nghĩa vụ nộp phí, thanh toán giá dịch vụ, nghĩa vụ thanh toán khác",
    "Trường hợp chi nhánh của pháp nhân, chi nhánh hoặc phòng giao dịch của pháp nhân là tổ chức tín dụng (sau đây gọi là "
    "chi nhánh của pháp nhân)",
    "Trường hợp xóa đăng ký quy định tại điểm m khoản 1 Điều 20 Nghị định số 99/2022/NĐ-CP theo yêu cầu của người yêu cầu "
    "xóa đăng ký thì bản án, quyết định có hiệu lực của Tòa án",
]


def _fe_matches(row_text: str, name: str) -> bool:
    row, want = fold(row_text), fold(name)
    return row == want or want in row or row in want


def _fe_find_row(name: str, index: int) -> int | None:
    """Như findAttachmentRowByComponent của FE: dòng theo STT trước, không khớp tên mới dò dòng khớp đầu tiên."""
    if 1 <= index <= len(_ROWS) and _fe_matches(_ROWS[index - 1], name):
        return index
    return next((stt for stt, row in enumerate(_ROWS, start=1) if _fe_matches(row, name)), None)


def _files(names: list[str]) -> list[dict]:
    return [{"name": name, "type": "application/pdf"} for name in names]


# --------------------------------------------------------------------------------------
# ĐÍNH KÈM — KHÔNG TÁCH
# --------------------------------------------------------------------------------------
def test_sample_two_files_go_to_rows_2_and_3_and_untick_preticked_rows():
    """Ảnh ánh xạ: PYC.pdf (1 trang) → dòng 3; GCN.pdf (GCN + trang bổ sung, 3 trang) → dòng 2; dòng 4–7 cổng
    tick sẵn phải bỏ tick (untickUnplannedRows trên mọi mục)."""
    attachments, warnings, _ = planner.build_plan_items(
        _files(["PYC.pdf", "GCN.pdf"]), None, {0: ["phieu_yeu_cau"], 1: ["gcn"]})
    assert [(a["fileIndex"], a["componentIndex"], a["documentName"]) for a in attachments] == [
        (1, 2, "Giấy chứng nhận quyền sử dụng đất"),
        (0, 3, "Phiếu yêu cầu xóa đăng ký biện pháp bảo đảm"),
    ]
    assert all(a["untickUnplannedRows"] is True and a["target"] == "attp-row" for a in attachments)
    assert not any("loaiBan" in a for a in attachments)
    assert warnings == []


def test_bundle_and_many_parties():
    attachments, warnings, _ = planner.build_plan_items(_files(["ho-so.pdf"]), None, {0: ["phieu_yeu_cau", "gcn"]}, {0})
    assert [a["componentIndex"] for a in attachments] == [2, 3, 9]
    assert all(a["documentName"] == "ho-so.pdf" for a in attachments)
    assert len(warnings) == 1 and "dòng 2, 3, 9" in warnings[0]


def test_other_documents_go_to_their_rows():
    types = {0: ["phieu_yeu_cau"], 1: ["gcn"], 2: ["van_ban_dong_y_xoa"], 3: ["hop_dong_chuyen_giao"],
             4: ["van_ban_dau_gia_thi_hanh_an"], 5: ["van_ban_giai_the"], 6: ["authorization"],
             7: ["van_ban_phap_nhan"], 8: ["ban_an"], 9: ["identity"]}
    attachments, warnings, _ = planner.build_plan_items(_files([f"f{i}.pdf" for i in range(10)]), None, types)
    assert [(a["fileIndex"], a["componentIndex"]) for a in attachments] == [
        (2, 1), (1, 2), (0, 3), (9, 3), (3, 4), (4, 5), (5, 7), (6, 8), (7, 12), (8, 13)]
    assert warnings == []


def test_unknown_and_missing_documents_warn():
    attachments, warnings, _ = planner.build_plan_items(_files(["la.pdf"]), None, {0: ["other"]})
    assert [(a["componentIndex"], a["documentName"]) for a in attachments] == [(3, "la")]
    assert any("la.pdf" in w for w in warnings) and sum("Không thấy" in w for w in warnings) == 2


def test_component_names_resolve_to_their_own_row_on_fe():
    for stt, name in planner._ROWS.items():
        assert _fe_find_row(name, stt) == stt, stt


def test_llm_many_parties_flag_only_when_true(monkeypatch):
    async def fake_chat(messages, **kwargs):
        return '{"documents":[{"index":0,"docTypes":["phieu_yeu_cau"],"nhieuNguoi":true},{"index":1,"docTypes":"gcn"}]}'

    monkeypatch.setattr(planner.client, "chat", fake_chat)
    types, many = asyncio.run(planner._classify_with_llm([{"index": 0, "text": "a"}, {"index": 1, "text": "b"}]))
    assert types == {0: ["phieu_yeu_cau"], 1: ["gcn"]} and many == {0}


# --------------------------------------------------------------------------------------
# ĐÍNH KÈM — TÁCH
# --------------------------------------------------------------------------------------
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

    monkeypatch.setattr(dispatcher.tach, "plan", fake_tach)
    monkeypatch.setattr(dispatcher.khong_tach, "plan", fake_khong_tach)
    for options in ({"splitDocuments": True}, {}, None, {"splitDocuments": "true"}):
        asyncio.run(attach.plan([], options))
    assert calls == ["tach", "khong_tach", "khong_tach", "khong_tach"]


def _split_fixtures(monkeypatch, pages: int, starts: list[tuple[int, str]], types: dict[int, list[str]]):
    from app.services import ocr

    text = "\n".join(f"───── Trang {n}/{pages} ─────\nnội dung trang {n}" for n in range(1, pages + 1))

    async def fake_ocr(files):
        return [{"name": item["name"], "type": item["type"], "text": text} for item in files]

    async def fake_segment(pages_by_file):
        return {0: starts}

    async def fake_classify_ocr(files):
        return [{"name": item["name"], "text": "ocr"} for item in files]

    async def fake_classify(documents, titles=None):
        return {item["index"]: types[item["index"]] for item in documents}, set()

    monkeypatch.setattr(ocr, "ocr_per_file", fake_ocr)
    monkeypatch.setattr(khanh_hoa_tach_giay_to, "_segment", fake_segment)
    monkeypatch.setattr(planner, "_ocr_for_classify", fake_classify_ocr)
    monkeypatch.setattr(planner, "_classify_with_llm", fake_classify)
    return [SimpleNamespace(name="ho-so.pdf", type="application/pdf", dataUrl=_pdf_data_url(pages), role="ho_so")]


def test_split_bundle_to_rows_without_missing_pages(monkeypatch):
    """Một PDF gộp 4 trang: Phiếu (tr.1) + GCN và trang bổ sung (tr.2–4, một giấy)."""
    files = _split_fixtures(monkeypatch, 4, [(0, "Phiếu yêu cầu xóa đăng ký"), (1, "Giấy chứng nhận")],
                            {0: ["phieu_yeu_cau"], 1: ["gcn"]})

    result = asyncio.run(attach.plan(files, {"splitDocuments": True}))

    assert [(a["componentIndex"], a["sourceSegments"][0]["pageIndexes"]) for a in result["attachments"]] == [
        (2, [1, 2, 3]), (3, [0])]
    assert all(a["untickUnplannedRows"] is True for a in result["attachments"])


def test_split_failure_falls_back_to_whole_file(monkeypatch):
    files = _split_fixtures(monkeypatch, 4, [], {0: ["phieu_yeu_cau", "gcn"]})

    async def broken_segment(pages_by_file):
        raise RuntimeError("LLM lỗi")

    monkeypatch.setattr(khanh_hoa_tach_giay_to, "_segment", broken_segment)
    result = asyncio.run(attach.plan(files, {"splitDocuments": True}))
    assert [a["componentIndex"] for a in result["attachments"]] == [2, 3]
    assert all(a.get("sourceSegments") in (None, [])
               or a["sourceSegments"][0]["pageIndexes"] == [0, 1, 2, 3] for a in result["attachments"])
    assert any("Tách giấy tờ" in error for error in result["errors"])


# --------------------------------------------------------------------------------------
# ĐIỀN
# --------------------------------------------------------------------------------------
_HOME = {"quocGia": "Việt Nam", "tinh": "Bắc Ninh", "xa": "Xã Tam Đa", "chiTietDuoiXa": "Thôn Tây"}
_DIA_CHI_THUA = ("thôn Tây, xã Đông Phú, huyện Yên Phong, tỉnh Bắc Ninh (nay là thôn Tây, xã Tam Đa, thành "
                 "phố Bắc Ninh)")
_GCN = ("Giấy chứng nhận quyền sử dụng đất quyền sở hữu nhà ở và tài sản khác gắn liền với đất số DD 123456, số vào sổ cấp "
        "GCN: CS 01234 do Sở Tài nguyên và Môi trường tỉnh Bắc Ninh cấp ngày 01/12/2021")
_BANK = ("Ngân hàng Nông nghiệp và Phát triển nông thôn Việt Nam – Chi nhánh huyện Yên Phong – Phòng giao dịch Đông "
         "Phong")
# Hồ sơ mẫu của file mapping (số liệu bịa): bên bảo đảm (bên bảo đảm) tự nộp; CCCD mô phỏng có ngày sinh 12/08/1974.
_FACTS = dict(
    ChuHoSo_LoaiChuThe="Cá nhân", ChuHoSo_HoTen="PHẠM VĂN NAM", ChuHoSo_NgaySinh="12/08/1974",
    ChuHoSo_SoDinhDanh="027074001111", ChuHoSo_NgayCap="01/06/2021",
    ChuHoSo_NoiCap="Cục Cảnh sát quản lý hành chính về trật tự xã hội", ChuHoSo_DiaChi=_HOME,
    ThuaDat_DiaChi=_HOME, ThuaDat_DiaChiDayDu=_DIA_CHI_THUA, ThuaDat_SoThua="105", ThuaDat_SoTo="12",
    TheChap_DienTich="150,5 m² (bằng chữ: Một trăm năm mươi phẩy năm mét vuông)", TheChap_GiayChungNhan=_GCN,
    TheChap_NgayDangKy="10/12/2021", TheChap_BenNhanBaoDam=_BANK, TheChap_HoSoSo="01234.5678.TC",
)
_NOI_DUNG = (
    "Xóa đăng ký biện pháp bảo đảm (thế chấp) bằng quyền sử dụng đất đối với thửa đất số 105, tờ bản đồ số 12, địa chỉ "
    f"thửa đất: {_DIA_CHI_THUA}, diện tích đất thế chấp 150,5 m² (bằng chữ: Một trăm năm mươi phẩy năm mét vuông); "
    f"{_GCN}; đã đăng ký thế chấp ngày 10/12/2021 với {_BANK} theo hồ sơ số 01234.5678.TC. Người yêu cầu: ông Phạm Văn "
    "Nam (bên bảo đảm)."
)


def _facts(**values) -> list[dict]:
    return [{"name": name, "value": value} for name, value in values.items()]


def _values(fields: list[dict]) -> dict:
    return {item["name"]: item["value"] for item in fields if not item.get("clear")}


def test_self_submit_fills_like_mapping():
    fields, warnings = mapper.enrich(_facts(**_FACTS))
    values = _values(fields)
    assert values["data[fullname]"] == values["data[ownerFullname]"] == "PHẠM VĂN NAM"
    assert values["data[birthday]"] == values["data[ownerBirthday]"] == "12/08/1974"
    assert values["data[identityNumber]"] == values["data[ownerIdentityNumber]"] == "027074001111"
    assert values["data[identityDate]"] == values["data[ownerIdentityDate]"] == "01/06/2021"
    assert values["data[identityAgency_text]"] == values["data[ownerIdentityAgency]"] == (
        "Cục Cảnh sát quản lý hành chính về trật tự xã hội")
    assert values["data[village]"] == values["data[village1]"] == values["data[village2]"] == "Xã Tam Đa"
    assert values["data[address]"] == values["data[ownerAddress]"] == "Thôn Tây"
    assert (values["data[SoThuaDat]"], values["data[SoToBanDo]"]) == ("105", "12")
    assert values["data[diaChiThuaDat]"] == _DIA_CHI_THUA
    assert values["data[noidungyeucaugiaiquyet]"] == _NOI_DUNG
    # Phiếu không ghi số điện thoại: hai ô bắt buộc để trống, tô đỏ, nhắc cán bộ.
    blanks = {item["name"] for item in fields if item.get("clear") and item.get("markEmpty")}
    assert {"data[phoneNumber]", "data[ownerPhoneNumber]"} <= blanks
    assert len(warnings) == 1 and "Số điện thoại người nộp" in warnings[0]


def test_birth_year_only_leaves_birthday_blank():
    facts = {key: value for key, value in _FACTS.items() if key != "ChuHoSo_NgaySinh"}
    fields, warnings = mapper.enrich(_facts(**facts))
    assert "data[birthday]" not in _values(fields) and "Ngày sinh chủ hồ sơ" in warnings[0]


def test_schema_fields():
    assert {"TheChap_DienTich", "TheChap_GiayChungNhan", "TheChap_NgayDangKy", "TheChap_BenNhanBaoDam", "TheChap_HoSoSo",
            "NguoiYeuCau_Vai", "ThuaDat_DiaChiDayDu"} <= ALLOWED
    assert not {"HopDong_So", "BenNhanBaoDam", "GCN_SoPhatHanh"} & ALLOWED
    assert COMPACT_COMP_BY_NAME["ThuaDat_DiaChi"] == "x-select-area"
    assert COMPACT_COMP_BY_NAME["TheChap_NgayDangKy"] == "x-date"


# --------------------------------------------------------------------------------------
# REGISTRY + NHẬN DIỆN + LINK KÊ KHAI + TRỢ LÝ
# --------------------------------------------------------------------------------------
def _detect(url: str, body: str) -> str:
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


def test_detect_does_not_swap_with_dang_ky():
    url = "https://dichvucong.khanhhoa.gov.vn/vi/padsvc/apply-online/abc"
    title = get_procedure(_KEY)["label"].removeprefix("Khánh Hòa - ")
    assert _detect(url, title) == _KEY
    dang_ky = get_procedure("dang-ky-bien-phap-bao-dam-khanh-hoa")["label"].removeprefix("Khánh Hòa - ")
    assert _detect(url, dang_ky) == "dang-ky-bien-phap-bao-dam-khanh-hoa"
    assert _detect("https://dichvucong.quangtri.gov.vn/vi/padsvc/apply-online/abc", title) == (
        "xoa-dang-ky-bien-phap-bao-dam-quang-tri")


def test_registry_and_ke_khai_link_province_only():
    procedure = get_procedure(_KEY)
    assert procedure["supportsSplitDocuments"] is True and procedure_province_slugs(procedure) == ["khanhhoa"]
    assert get_pipeline(_KEY).__module__.startswith("app.pipelines.xoa_dang_ky_bien_phap_bao_dam_khanh_hoa.process")
    assert get_attach_pipeline(_KEY).__module__.startswith("app.pipelines.xoa_dang_ky_bien_phap_bao_dam_khanh_hoa.attach")
    link = next(link for link in KE_KHAI_LINKS if link["key"] == _KEY)
    assert link["code"] == "1.011443" and link["label"] == procedure["label"]
    # 07/12/2026: cổng chuyển về Sở — gạt "Sở", chọn Sở NN&MT, bấm thẻ Sở NN&MT (không còn chi nhánh theo xã).
    assert link["provinceOnlyAgency"] is True and link["selectSo"] is True
    assert link["soAgencyByProvince"] == {"khanhhoa": "Sở Nông nghiệp và Môi trường - tỉnh Khánh Hòa"}
    assert link["submitCardIncludes"] == "Sở Nông nghiệp và Môi trường - tỉnh Khánh Hòa" and "submitCardIncludesByWard" not in link


def test_tro_ly_chi_tai_khoan_khanh_hoa_chon_tinh():
    from app.channels.handfree import procedure_registry as handfree
    from app.channels.handfree.chat.field_review import registry as field_review_registry
    from app.channels.handfree.chat.procedure_picker.prompt import PROCEDURE_HINTS
    from app.channels.handfree.chat.script_mong import PROCEDURE_HMONG

    procedure = handfree.get_procedure(_KEY)
    core = get_procedure(_KEY)
    link = next(link for link in KE_KHAI_LINKS if link["key"] == _KEY)
    assert "Khánh Hòa - " + procedure["label"] == core["label"] and procedure["detect"] == core["detect"]
    assert procedure["keKhaiUrl"] == link["url"] and handfree.procedure_code(procedure) == "1.011443"
    assert procedure["agencyProvinceOnly"] is True and procedure["bxdFlow"]["capability"] == "supportsBxdFlowKhanhHoa"
    assert procedure["agencySoFirst"] is True and procedure["agencySoByProvince"] == link["soAgencyByProvince"]
    assert procedure["agencyCardIncludes"] == link["submitCardIncludes"] == "Sở Nông nghiệp và Môi trường - tỉnh Khánh Hòa"
    assert "agencyCardIncludesByWard" not in procedure
    assert procedure["supportsSplitDocuments"] is True
    assert field_review_registry.get(_KEY)["required"] == ()
    assert handfree.is_allowed_in_province(procedure, "khanhhoa")
    assert not handfree.is_allowed_in_province(procedure, "quangtri")
    assert handfree.get_pipeline(_KEY) is get_pipeline(_KEY)
    assert PROCEDURE_HMONG[_KEY] and PROCEDURE_HINTS[_KEY]


def test_tro_ly_hien_ten_dung_ten_thu_tuc():
    # Trợ lý hiện shortLabel ở danh sách và câu xác nhận: phải là tên thủ tục, không phải tên diễn giải.
    from app.channels.handfree import procedure_registry as handfree

    procedure = handfree.get_procedure(_KEY)
    ten = "Xóa đăng ký biện pháp bảo đảm bằng quyền sử dụng đất, tài sản gắn liền với đất"
    assert procedure["shortLabel"] == ten == procedure["label"]
    assert "sổ đỏ" not in procedure["shortLabel"]
