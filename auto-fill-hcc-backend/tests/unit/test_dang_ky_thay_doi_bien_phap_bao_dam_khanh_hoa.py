import asyncio
import base64
from types import SimpleNamespace

import fitz

from app.pipelines._shared import fold
from app.pipelines._shared import khanh_hoa_tach_giay_to
from app.pipelines.dang_ky_thay_doi_bien_phap_bao_dam_khanh_hoa import attach
from app.pipelines.dang_ky_thay_doi_bien_phap_bao_dam_khanh_hoa.attach import planner as dispatcher
from app.pipelines.dang_ky_thay_doi_bien_phap_bao_dam_khanh_hoa.attach.dinh_kem_khong_tach import planner
from app.pipelines.dang_ky_thay_doi_bien_phap_bao_dam_khanh_hoa.process import mapper
from app.pipelines.dang_ky_thay_doi_bien_phap_bao_dam_khanh_hoa.process.schema import ALLOWED, COMPACT_COMP_BY_NAME
from app.procedures.ke_khai_links import KE_KHAI_LINKS, procedure_province_slugs
from app.procedures.registry import PROCEDURES, get_attach_pipeline, get_pipeline, get_procedure

_KEY = "dang-ky-thay-doi-bien-phap-bao-dam-khanh-hoa"

# Cột "Tên giấy tờ" của bảng thành phần hồ sơ trên cổng Khánh Hòa (ảnh ánh xạ, quy trình 1.011442.02), rút gọn chữ dài.
_ROWS = [
    "Trường hợp đăng ký thay đổi quy định tại điểm b khoản 1 Điều 18 Nghị định số 99/2022/NĐ-CP thì ngoài giấy tờ quy định "
    "tại khoản 1 Điều 32 Nghị định số 99/2022/NĐ-CP, hồ sơ đăng ký còn có thêm Giấy chứng nhận đối với quyền sử dụng đất "
    "hoặc Giấy chứng nhận quyền sở hữu đối với nhà ở, công trình xây dựng, tài sản khác gắn liền với đất",
    "Văn bản khác chứng minh có căn cứ đăng ký thay đổi đối với trường hợp không thuộc điểm a và điểm b khoản 2 Điều 32 Nghị "
    "định số 99/2022/NĐ-CP (01 bản chính hoặc 01 bản sao có chứng thực) (điểm c khoản 2 Điều 32 Nghị định số "
    "99/2022/NĐ-CP).",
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
def test_sample_five_files_like_mapping_image():
    """Ảnh ánh xạ (hồ sơ Nguyễn Thị Hoa, 5 tệp, không tách): sổ đỏ + hồ sơ kỹ thuật thửa đất → dòng 1 (1 Bản chính);
    QĐ 865 + Phiếu 02a + CCCD → dòng 2 (đổi sang 1 Bản sao)."""
    names = ["hs_so_do.pdf", "hs_ban_do.pdf", "hs_qd.pdf", "hs_phieu_yc_thay_doi.pdf", "hs_cccd.pdf"]
    types = {0: ["gcn"], 1: ["ho_so_thua_dat"], 2: ["can_cu_khac"], 3: ["phieu_yeu_cau"], 4: ["identity"]}
    attachments, warnings, classified = planner.build_plan_items(_files(names), None, types)

    assert [(a["fileIndex"], a["componentIndex"], a["loaiBan"]) for a in attachments] == [
        (0, 1, "Bản chính"), (1, 1, "Bản chính"),
        (2, 2, "Bản sao"), (3, 2, "Bản sao"), (4, 2, "Bản sao"),
    ]
    assert [a["documentName"] for a in attachments] == [
        "Giấy chứng nhận quyền sử dụng đất", "Hồ sơ kỹ thuật thửa đất",
        "Văn bản chứng minh căn cứ đăng ký thay đổi",
        "Phiếu yêu cầu đăng ký thay đổi biện pháp", "Căn cước công dân",
    ]
    assert all(a["target"] == "attp-row" and a["untickUnplannedRows"] is True and not a["needsAddComponent"]
               for a in attachments)
    assert warnings == []
    assert [item["places"] for item in classified] == [[1], [1], [2], [2], [2]]


def test_every_row_uses_one_copy_type_for_the_fe_group():
    # FE gom mục theo componentName và đặt loại bản theo mục đầu → mọi mục cùng dòng phải cùng loại bản.
    types = {i: [doc_type] for i, doc_type in enumerate(planner._ROUTES)}
    attachments, _, _ = planner.build_plan_items(_files([f"f{i}.pdf" for i in range(len(types))]), None, types)
    by_row: dict[str, set[str]] = {}
    for item in attachments:
        by_row.setdefault(item["componentName"], set()).add(item["loaiBan"])
    assert all(len(kinds) == 1 for kinds in by_row.values())
    assert {item["componentIndex"] for item in attachments} == {1, 2}


def test_bundle_goes_whole_into_each_row_with_original_name():
    attachments, warnings, _ = planner.build_plan_items(
        _files(["ho-so.pdf"]), None, {0: ["phieu_yeu_cau", "gcn", "can_cu_khac", "identity"]})
    assert [(a["componentIndex"], a["documentName"]) for a in attachments] == [(1, "ho-so.pdf"), (2, "ho-so.pdf")]
    assert len(warnings) == 1 and "dòng 1, 2" in warnings[0]


def test_bundle_inside_one_row_does_not_warn():
    attachments, warnings, _ = planner.build_plan_items(
        _files(["so-do.pdf", "giay-to.pdf"]), None, {0: ["gcn"], 1: ["can_cu_khac", "phieu_yeu_cau", "identity"]})
    assert [(a["componentIndex"], a["documentName"]) for a in attachments] == [(1, "Giấy chứng nhận quyền sử dụng đất"),
                                                                               (2, "giay-to.pdf")]
    assert warnings == []


def test_unknown_and_missing_documents_warn():
    attachments, warnings, _ = planner.build_plan_items(_files(["la.pdf"]), None, {0: ["other"]})
    assert [(a["componentIndex"], a["documentName"], a["loaiBan"]) for a in attachments] == [(2, "la", "Bản sao")]
    assert any("la.pdf" in w for w in warnings)
    assert sum("Không thấy" in w for w in warnings) == 3


def test_component_names_resolve_to_their_own_row_on_fe():
    for stt, (name, _) in planner._ROWS.items():
        assert _fe_find_row(name, stt) == stt, stt


def test_llm_doc_types_are_normalized(monkeypatch):
    async def fake_chat(messages, **kwargs):
        return ('{"documents":[{"index":0,"docTypes":["gcn","ho_so_thua_dat"]},{"index":1,"docTypes":"CAN_CU_KHAC"},'
                '{"index":2,"docTypes":["la"]}]}')

    monkeypatch.setattr(planner.client, "chat", fake_chat)
    types = asyncio.run(planner._classify_with_llm([{"index": i, "text": "x"} for i in range(3)]))
    assert types == {0: ["gcn", "ho_so_thua_dat"], 1: ["can_cu_khac"], 2: ["other"]}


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
        return {item["index"]: types[item["index"]] for item in documents}

    monkeypatch.setattr(ocr, "ocr_per_file", fake_ocr)
    monkeypatch.setattr(khanh_hoa_tach_giay_to, "_segment", fake_segment)
    monkeypatch.setattr(planner, "_ocr_for_classify", fake_classify_ocr)
    monkeypatch.setattr(planner, "_classify_with_llm", fake_classify)
    return [SimpleNamespace(name="ho-so.pdf", type="application/pdf", dataUrl=_pdf_data_url(pages), role="ho_so")]


def test_split_bundle_to_rows_without_missing_pages(monkeypatch):
    """Một PDF gộp 9 trang: GCN + trang bổ sung (tr.1–3), quyết định (tr.4–5), Phiếu 02a (tr.6–7), CCCD + mặt sau trắng
    (tr.8–9) → GCN dòng 1 (Bản chính); quyết định, Phiếu, CCCD dòng 2 (Bản sao); không sót trang."""
    files = _split_fixtures(monkeypatch, 9, [(0, "Giấy chứng nhận"), (3, "Quyết định"), (5, "Phiếu yêu cầu"),
                                              (7, "Căn cước")],
                            {0: ["gcn"], 1: ["can_cu_khac"], 2: ["phieu_yeu_cau"], 3: ["identity"]})

    result = asyncio.run(attach.plan(files, {"splitDocuments": True}))

    placed = sorted((a["componentIndex"], a["loaiBan"], tuple(a["sourceSegments"][0]["pageIndexes"]))
                    for a in result["attachments"])
    assert placed == [(1, "Bản chính", (0, 1, 2)), (2, "Bản sao", (3, 4)), (2, "Bản sao", (5, 6)),
                      (2, "Bản sao", (7, 8))]
    assert sorted(page for *_, pages in placed for page in pages) == list(range(9))


def test_split_failure_falls_back_to_whole_file(monkeypatch):
    files = _split_fixtures(monkeypatch, 4, [], {0: ["gcn", "phieu_yeu_cau", "can_cu_khac"]})

    async def broken_segment(pages_by_file):
        raise RuntimeError("LLM lỗi")

    monkeypatch.setattr(khanh_hoa_tach_giay_to, "_segment", broken_segment)
    result = asyncio.run(attach.plan(files, {"splitDocuments": True}))
    assert [a["componentIndex"] for a in result["attachments"]] == [1, 2]
    assert all(a.get("sourceSegments") in (None, [])
               or a["sourceSegments"][0]["pageIndexes"] == [0, 1, 2, 3] for a in result["attachments"])
    assert any("Tách giấy tờ" in error for error in result["errors"])


# --------------------------------------------------------------------------------------
# ĐIỀN
# --------------------------------------------------------------------------------------
_NOI_DUNG = ("Thay đổi Bên nhận thế chấp từ Ngân hàng TMCP Ngoại thương Việt Nam - Chi nhánh Kinh Bắc – Phòng giao dịch Từ "
             "Sơn thành Ngân hàng TMCP Ngoại thương Việt Nam - Chi nhánh Kinh Bắc – Phòng giao dịch Nguyễn Trãi.")
# Hồ sơ mẫu của file mapping (Nguyễn Thị Hoa, Bắc Ninh): bên bảo đảm là người yêu cầu đăng ký, tự nộp.
_FACTS = dict(
    ChuHoSo_LoaiChuThe="Cá nhân", ChuHoSo_HoTen="NGUYỄN THỊ HOA", ChuHoSo_NgaySinh="15/06/1956",
    ChuHoSo_SoDinhDanh="027156000123", ChuHoSo_NgayCap="24/04/2021",
    ChuHoSo_NoiCap="Cục Cảnh sát quản lý hành chính về trật tự xã hội",
    ChuHoSo_DiaChi={"quocGia": "Việt Nam", "tinh": "Bắc Ninh", "xa": "Xã Liên Bão",
                    "chiTietDuoiXa": "Xóm 2, Thôn Liên Ấp"},
    ChuHoSo_DienThoai="0984000111", NguoiYeuCau_Vai="Bên bảo đảm", NguoiYeuCau_DienThoai="0984000111",
    ThuaDat_DiaChi={"quocGia": "Việt Nam", "tinh": "Bắc Ninh", "xa": "Việt Đoàn", "chiTietDuoiXa": ""},
    ThuaDat_DiaChiDayDu="xã Việt Đoàn, huyện Tiên Du, tỉnh Bắc Ninh", ThuaDat_SoThua="195", ThuaDat_SoTo="18",
    # Phiếu ngắt dòng do khổ giấy giữa câu → nối lại bằng dấu cách.
    Phieu_NoiDungThayDoi=_NOI_DUNG.replace(" thành ", "\nthành "),
    ThayDoi_CanCu="Quyết định số 865/QĐ-VCB-TCNS ngày 21/04/2025",
)


def _facts(**values) -> list[dict]:
    return [{"name": name, "value": value} for name, value in values.items()]


def _values(fields: list[dict]) -> dict:
    return {item["name"]: item["value"] for item in fields if not item.get("clear")}


def test_self_submit_fills_like_mapping():
    fields, warnings = mapper.enrich(_facts(**_FACTS))
    values = _values(fields)
    assert values["data[fullname]"] == values["data[ownerFullname]"] == "NGUYỄN THỊ HOA"
    assert values["data[phoneNumber]"] == values["data[ownerPhoneNumber]"] == "0984000111"
    assert values["data[birthday]"] == values["data[ownerBirthday]"] == "15/06/1956"
    assert values["data[identityNumber]"] == values["data[ownerIdentityNumber]"] == "027156000123"
    assert values["data[identityDate]"] == values["data[ownerIdentityDate]"] == "24/04/2021"
    assert values["data[identityAgency_text]"] == values["data[ownerIdentityAgency]"] == (
        "Cục Cảnh sát quản lý hành chính về trật tự xã hội")
    # Xã cũ Việt Đoàn (Giấy chứng nhận) tự đổi sang Xã Liên Bão như Phiếu.
    assert values["data[village]"] == values["data[village1]"] == values["data[village2]"] == "Xã Liên Bão"
    assert fold(values["data[province]"]).endswith("bac ninh") and values["data[province2]"] == values["data[province]"]
    assert values["data[address]"] == values["data[ownerAddress]"] == "Xóm 2, Thôn Liên Ấp"
    assert values["data[chonDoiTuong]"] == "Cá nhân"
    assert (values["data[SoThuaDat]"], values["data[SoToBanDo]"]) == ("195", "18")
    assert values["data[diaChiThuaDat]"] == "xã Việt Đoàn, huyện Tiên Du, tỉnh Bắc Ninh"
    assert values["data[noidungyeucaugiaiquyet]"] == _NOI_DUNG
    assert warnings == []


def test_bank_requester_phone_never_goes_to_people():
    facts = {**_FACTS, "NguoiYeuCau_Vai": "Bên nhận bảo đảm", "NguoiYeuCau_DienThoai": "0222 3830 947",
             "ChuHoSo_DienThoai": "02223830947"}
    fields, warnings = mapper.enrich(_facts(**facts))
    values = _values(fields)
    assert "data[phoneNumber]" not in values and "data[ownerPhoneNumber]" not in values
    blanks = {item["name"] for item in fields if item.get("clear") and item.get("markEmpty")}
    assert {"data[phoneNumber]", "data[ownerPhoneNumber]"} <= blanks
    assert any("của ngân hàng" in w for w in warnings)


def test_missing_section_3_uses_default_sentence_with_basis():
    facts = {key: value for key, value in _FACTS.items() if key != "Phieu_NoiDungThayDoi"}
    fields, warnings = mapper.enrich(_facts(**facts))
    item = next(item for item in fields if item["name"] == "data[noidungyeucaugiaiquyet]")
    assert item["value"] == (f"{mapper.NOI_DUNG_MAC_DINH} theo Quyết định số 865/QĐ-VCB-TCNS ngày 21/04/2025")
    assert item["default"] is True and any("mục 3" in w for w in warnings)


def test_birth_year_only_leaves_birthday_blank():
    facts = {key: value for key, value in _FACTS.items() if key != "ChuHoSo_NgaySinh"}
    fields, warnings = mapper.enrich(_facts(**facts))
    assert "data[birthday]" not in _values(fields) and any("Ngày sinh chủ hồ sơ" in w for w in warnings)


def test_schema_fields():
    assert {"Phieu_NoiDungThayDoi", "ThayDoi_CanCu", "NguoiYeuCau_Vai", "NguoiYeuCau_DienThoai",
            "ThuaDat_DiaChiDayDu", "ChuHoSo_HoTen", "NguoiNop_HoTen"} <= ALLOWED
    assert not {"HopDong_So", "BenNhanBaoDam", "GCN_SoPhatHanh", "VoChong_HoTen"} & ALLOWED
    assert COMPACT_COMP_BY_NAME["ThuaDat_DiaChi"] == "x-select-area"
    assert COMPACT_COMP_BY_NAME["ChuHoSo_NgayCap"] == "x-date"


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


def test_detect_does_not_swap_with_other_bpbd_procedures():
    url = "https://dichvucong.khanhhoa.gov.vn/vi/padsvc/apply-online/abc"
    title = get_procedure(_KEY)["label"].removeprefix("Khánh Hòa - ")
    assert _detect(url, title) == _KEY
    for other in ("dang-ky-bien-phap-bao-dam-khanh-hoa", "xoa-dang-ky-bien-phap-bao-dam-khanh-hoa"):
        assert _detect(url, get_procedure(other)["label"].removeprefix("Khánh Hòa - ")) == other
    assert _detect("https://dichvucong.quangtri.gov.vn/vi/padsvc/apply-online/abc", title) == (
        "dang-ky-thay-doi-bien-phap-bao-dam-quang-tri")


def test_registry_and_ke_khai_link_province_only():
    procedure = get_procedure(_KEY)
    assert procedure["supportsSplitDocuments"] is True and procedure_province_slugs(procedure) == ["khanhhoa"]
    assert get_pipeline(_KEY).__module__.startswith(
        "app.pipelines.dang_ky_thay_doi_bien_phap_bao_dam_khanh_hoa.process")
    assert get_attach_pipeline(_KEY).__module__.startswith(
        "app.pipelines.dang_ky_thay_doi_bien_phap_bao_dam_khanh_hoa.attach")
    link = next(link for link in KE_KHAI_LINKS if link["key"] == _KEY)
    assert link["code"] == "1.011442" and link["label"] == procedure["label"]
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
    assert procedure["shortLabel"] == procedure["label"]
    assert procedure["keKhaiUrl"] == link["url"] and handfree.procedure_code(procedure) == "1.011442"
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
