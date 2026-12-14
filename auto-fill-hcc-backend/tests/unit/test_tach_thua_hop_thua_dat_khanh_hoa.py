import asyncio
import base64
from types import SimpleNamespace

import fitz

from app.pipelines._shared import fold
from app.pipelines._shared import khanh_hoa_tach_giay_to
from app.pipelines.tach_thua_hop_thua_dat_khanh_hoa import attach
from app.pipelines.tach_thua_hop_thua_dat_khanh_hoa.attach import planner as dispatcher
from app.pipelines.tach_thua_hop_thua_dat_khanh_hoa.attach.dinh_kem_khong_tach import planner
from app.pipelines.tach_thua_hop_thua_dat_khanh_hoa.process import mapper
from app.pipelines.tach_thua_hop_thua_dat_khanh_hoa.process.schema import ALLOWED, COMPACT_COMP_BY_NAME
from app.procedures.ke_khai_links import KE_KHAI_LINKS, procedure_province_slugs
from app.procedures.registry import PROCEDURES, get_attach_pipeline, get_pipeline, get_procedure

_KEY = "tach-thua-hop-thua-dat-khanh-hoa"

# Cột "Tên giấy tờ" của bảng thành phần hồ sơ trên cổng Khánh Hòa (ảnh ánh xạ, quy trình 1.012784-1.2): thứ tự dòng KHÁC
# số (n) in trong tên giấy.
_ROWS = [
    "(5) Bản vẽ tách thửa đất, hợp thửa đất lập theo Mẫu số 22 ban hành kèm theo Nghị định số 151/2025/NĐ-CP.",
    "(1) Đơn đề nghị tách thửa đất, hợp thửa đất theo Mẫu số 21 ban hành kèm theo Nghị định số 151/2025/NĐ-CP.",
    "(4) Các văn bản của cơ quan có thẩm quyền có thể hiện nội dung tách thửa đất, hợp thửa đất (nếu có).",
    "(3) Giấy chứng nhận đã cấp hoặc bản sao Giấy chứng nhận đã cấp kèm bản gốc để đối chiếu hoặc nộp bản sao có công "
    "chứng, chứng thực;",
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
def test_sample_three_files_like_mapping_image():
    """Ảnh ánh xạ (hồ sơ Lê Văn Bình, 3 tệp / 5 trang, không tách): Bản vẽ → dòng 1 (1 Bản sao), Đơn → dòng 2 (1 Bản
    chính), Giấy chứng nhận → dòng 4 (1 Bản sao, cổng không tick sẵn); dòng 3 để trống."""
    names = ["ban_ve.pdf", "don.pdf", "gcn.pdf"]
    types = {0: ["ban_ve"], 1: ["don"], 2: ["gcn"]}
    attachments, warnings, classified = planner.build_plan_items(_files(names), None, types)

    assert [(a["fileIndex"], a["componentIndex"], a["loaiBan"]) for a in attachments] == [
        (0, 1, "Bản sao"), (1, 2, "Bản chính"), (2, 4, "Bản sao"),
    ]
    assert [a["documentName"] for a in attachments] == [
        "Bản vẽ tách thửa đất, hợp thửa đất", "Đơn đề nghị tách thửa đất, hợp thửa đất",
        "Giấy chứng nhận quyền sử dụng đất đã cấp",
    ]
    # Cổng tick sẵn dòng 1–2: FE bỏ tick hết rồi chỉ tick dòng có tệp → dòng 3 không tick, dòng 4 được tick.
    assert all(a["target"] == "attp-row" and a["untickUnplannedRows"] is True and not a["needsAddComponent"]
               for a in attachments)
    assert warnings == []
    assert [item["places"] for item in classified] == [[1], [2], [4]]


def test_every_row_uses_one_copy_type_for_the_fe_group():
    # FE gom mục theo componentName và đặt loại bản theo mục đầu → mọi mục cùng dòng phải cùng loại bản.
    types = {i: [doc_type] for i, doc_type in enumerate(planner._ROUTES)}
    attachments, _, _ = planner.build_plan_items(_files([f"f{i}.pdf" for i in range(len(types))]), None, types)
    by_row: dict[str, set[str]] = {}
    for item in attachments:
        by_row.setdefault(item["componentName"], set()).add(item["loaiBan"])
    assert all(len(kinds) == 1 for kinds in by_row.values())
    assert {item["componentIndex"] for item in attachments} == {1, 2, 3, 4}


def test_authority_document_goes_to_row_3():
    attachments, warnings, _ = planner.build_plan_items(
        _files(["qd.pdf", "don.pdf", "so.pdf", "ban-ve.pdf"]), None,
        {0: ["van_ban_cqctq"], 1: ["don"], 2: ["gcn"], 3: ["ban_ve"]})
    assert [(a["componentIndex"], a["fileIndex"]) for a in attachments] == [(1, 3), (2, 1), (3, 0), (4, 2)]
    assert warnings == []


def test_identity_and_authorization_share_the_don_row():
    # Cổng không có "Thêm giấy tờ": căn cước, ủy quyền đính chung dòng Đơn (cùng loại bản của dòng).
    attachments, warnings, _ = planner.build_plan_items(
        _files(["don.pdf", "cccd.pdf", "uq.pdf", "so.pdf", "bv.pdf"]), None,
        {0: ["don"], 1: ["identity"], 2: ["authorization"], 3: ["gcn"], 4: ["ban_ve"]})
    don_row = [(a["fileIndex"], a["documentName"], a["loaiBan"]) for a in attachments if a["componentIndex"] == 2]
    assert don_row == [(0, "Đơn đề nghị tách thửa đất, hợp thửa đất", "Bản chính"),
                       (1, "Căn cước công dân", "Bản chính"), (2, "Văn bản ủy quyền", "Bản chính")]
    assert warnings == []


def test_bundle_goes_whole_into_each_row_with_original_name():
    attachments, warnings, _ = planner.build_plan_items(
        _files(["ho-so.pdf"]), None, {0: ["don", "gcn", "ban_ve", "identity"]})
    assert [(a["componentIndex"], a["documentName"]) for a in attachments] == [
        (1, "ho-so.pdf"), (2, "ho-so.pdf"), (4, "ho-so.pdf")]
    assert len(warnings) == 1 and "dòng 1, 2, 4" in warnings[0]


def test_bundle_inside_one_row_does_not_warn():
    attachments, warnings, _ = planner.build_plan_items(
        _files(["don-cccd.pdf", "so.pdf", "bv.pdf"]), None, {0: ["don", "identity"], 1: ["gcn"], 2: ["ban_ve"]})
    assert [(a["componentIndex"], a["documentName"]) for a in attachments] == [
        (1, "Bản vẽ tách thửa đất, hợp thửa đất"), (2, "don-cccd.pdf"), (4, "Giấy chứng nhận quyền sử dụng đất đã cấp")]
    assert warnings == []


def test_unknown_and_missing_documents_warn():
    attachments, warnings, _ = planner.build_plan_items(_files(["la.pdf"]), None, {0: ["other"]})
    assert [(a["componentIndex"], a["documentName"], a["loaiBan"]) for a in attachments] == [(2, "la", "Bản chính")]
    assert any("la.pdf" in w for w in warnings)
    assert sum("Không thấy" in w for w in warnings) == 3


def test_component_names_resolve_to_their_own_row_on_fe():
    for stt, (name, _) in planner._ROWS.items():
        assert _fe_find_row(name, stt) == stt, stt
        # Tên giấy chỉ khớp đúng một dòng: FE dò theo tên cũng không nhầm khi STT lệch.
        assert sum(_fe_matches(row, name) for row in _ROWS) == 1, stt


def test_llm_doc_types_are_normalized(monkeypatch):
    async def fake_chat(messages, **kwargs):
        return ('{"documents":[{"index":0,"docTypes":["don","identity"]},{"index":1,"docTypes":"BAN_VE"},'
                '{"index":2,"docTypes":["la"]}]}')

    monkeypatch.setattr(planner.client, "chat", fake_chat)
    types = asyncio.run(planner._classify_with_llm([{"index": i, "text": "x"} for i in range(3)]))
    assert types == {0: ["don", "identity"], 1: ["ban_ve"], 2: ["other"]}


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
    """Một PDF gộp 5 trang như hồ sơ mẫu: Bản vẽ A3 (tr.1), Đơn Mẫu 21 (tr.2–3), Giấy chứng nhận (tr.4–5) → dòng 1, 2, 4
    đúng trang, không sót trang."""
    files = _split_fixtures(monkeypatch, 5, [(0, "Bản vẽ tách thửa"), (1, "Đơn đề nghị"), (3, "Giấy chứng nhận")],
                            {0: ["ban_ve"], 1: ["don"], 2: ["gcn"]})

    result = asyncio.run(attach.plan(files, {"splitDocuments": True}))

    placed = sorted((a["componentIndex"], a["loaiBan"], tuple(a["sourceSegments"][0]["pageIndexes"]))
                    for a in result["attachments"])
    assert placed == [(1, "Bản sao", (0,)), (2, "Bản chính", (1, 2)), (4, "Bản sao", (3, 4))]
    assert sorted(page for *_, pages in placed for page in pages) == list(range(5))


def test_split_failure_falls_back_to_whole_file(monkeypatch):
    files = _split_fixtures(monkeypatch, 4, [], {0: ["don", "gcn", "ban_ve"]})

    async def broken_segment(pages_by_file):
        raise RuntimeError("LLM lỗi")

    monkeypatch.setattr(khanh_hoa_tach_giay_to, "_segment", broken_segment)
    result = asyncio.run(attach.plan(files, {"splitDocuments": True}))
    assert [a["componentIndex"] for a in result["attachments"]] == [1, 2, 4]
    assert all(a.get("sourceSegments") in (None, [])
               or a["sourceSegments"][0]["pageIndexes"] == [0, 1, 2, 3] for a in result["attachments"])
    assert any("Tách giấy tờ" in error for error in result["errors"])


# --------------------------------------------------------------------------------------
# ĐIỀN
# --------------------------------------------------------------------------------------
# Nội dung yêu cầu giải quyết của file mapping: Đơn mục 2.a (diện tích thửa gốc Đơn để trống → theo Giấy chứng nhận) +
# mục 5.
_NOI_DUNG = ("Tách thửa đất số 315, tờ bản đồ số: 42, diện tích: 512,4 m²; loại đất: ODT + CLN; địa chỉ thửa đất: Tổ dân "
             "phố 3, phường Nam Nha Trang, tỉnh Khánh Hòa; Giấy chứng nhận: số vào sổ cấp GCN: CN01234 ngày cấp GCN: "
             "05/03/2025, thành 02 thửa: Thửa thứ nhất: diện tích: 300,0 m²; loại đất: ODT+CLN; Thửa thứ hai: diện tích: "
             "212,4 m²; loại đất: ODT+CLN. Đề nghị cấp Giấy chứng nhận: in mới GCN.")
# Đơn mục 2.a như trên giấy: ô diện tích thửa gốc chỉ có dấu chấm, mỗi thửa sau tách một dòng, dòng hướng dẫn in nghiêng.
_DON_MUC_2 = ("Tách thửa đất số 315, tờ bản đồ số: 42, diện tích: ........ m²; loại đất: ODT + CLN ; địa chỉ thửa đất: "
              "Tổ dân phố 3, phường Nam Nha Trang, tỉnh Khánh Hòa;\nGiấy chứng nhận: số vào sổ cấp GCN: CN01234 ngày cấp GCN: "
              "05/03/2025, thành 02 thửa:\nThửa thứ nhất: diện tích: 300,0 m²; loại đất: ODT+CLN\nThửa thứ hai: diện tích: "
              "212,4 m²; loại đất: ODT+CLN\n(Liệt kê các thửa đất tách thửa)")
# Hồ sơ mẫu của file mapping (Lê Văn Bình): người sử dụng đất tự nộp, hồ sơ không kèm thẻ CCCD.
_FACTS = dict(
    ChuHoSo_LoaiChuThe="Cá nhân", ChuHoSo_HoTen="LÊ VĂN BÌNH", ChuHoSo_NgaySinh="12/05/1975",
    ChuHoSo_SoDinhDanh="056075000123",
    ChuHoSo_DiaChi={"quocGia": "Việt Nam", "tinh": "Khánh Hòa", "xa": "Phường Nha Trang",
                    "chiTietDuoiXa": "12 Lê Lợi"},
    ChuHoSo_DienThoai="0905000111",
    ThuaDat_DiaChi={"quocGia": "Việt Nam", "tinh": "Khánh Hòa", "xa": "Phường Nam Nha Trang",
                    "chiTietDuoiXa": "tổ dân phố 3"},
    ThuaDat_DiaChiDayDu="tổ dân phố 3, phường Nam Nha Trang, tỉnh Khánh Hòa", ThuaDat_SoThua="315", ThuaDat_SoTo="42",
    ThuaDat_DienTich="512,4 m²", ThuaDat_LoaiDat="ODT + CLN", GCN_SoVaoSo="CN01234", GCN_NgayCap="05/03/2025",
    Don_HinhThuc="Tách thửa", Don_NoiDungDeNghi=_DON_MUC_2, Don_SoThuaSauTach="02",
    Don_ThuaSauTach="Thửa thứ nhất: 300,0 m²; Thửa thứ hai: 212,4 m²", Don_DeNghiCapGCN="in mới GCN",
)


def _facts(**values) -> list[dict]:
    return [{"name": name, "value": value} for name, value in values.items()]


def _values(fields: list[dict]) -> dict:
    return {item["name"]: item["value"] for item in fields if not item.get("clear")}


def _noi_dung(fields: list[dict]) -> dict:
    return next(item for item in fields if item["name"] == "data[noidungyeucaugiaiquyet]")


def test_self_submit_fills_like_mapping():
    fields, warnings = mapper.enrich(_facts(**_FACTS))
    values = _values(fields)
    assert values["data[fullname]"] == values["data[ownerFullname]"] == "LÊ VĂN BÌNH"
    assert values["data[phoneNumber]"] == values["data[ownerPhoneNumber]"] == "0905000111"
    assert values["data[birthday]"] == values["data[ownerBirthday]"] == "12/05/1975"
    assert values["data[identityNumber]"] == values["data[ownerIdentityNumber]"] == "056075000123"
    # Nơi ở (phường Nha Trang) khác phường thửa đất (Nam Nha Trang).
    assert values["data[village]"] == values["data[village1]"] == "Phường Nha Trang"
    assert values["data[village2]"] == "Phường Nam Nha Trang"
    assert fold(values["data[province]"]).endswith("khanh hoa") and values["data[province2]"] == values["data[province]"]
    assert values["data[address]"] == values["data[ownerAddress]"] == "12 Lê Lợi"
    assert values["data[chonDoiTuong]"] == "Cá nhân"
    assert (values["data[SoThuaDat]"], values["data[SoToBanDo]"]) == ("315", "42")
    assert values["data[diaChiThuaDat]"] == "tổ dân phố 3, phường Nam Nha Trang, tỉnh Khánh Hòa"
    assert values["data[noidungyeucaugiaiquyet]"] == _NOI_DUNG
    # Không kèm thẻ CCCD: ngày cấp, nơi cấp mà cổng đổ sẵn theo tài khoản trả về trống, không bịa.
    blanks = {item["name"] for item in fields if item.get("clear")}
    assert {"data[identityDate]", "data[identityAgency_text]", "data[ownerIdentityDate]",
            "data[ownerIdentityAgency]"} <= blanks
    assert len(warnings) == 1 and "512,4 m²" in warnings[0] and "để trống diện tích" in warnings[0]


def test_area_written_on_don_is_kept_without_warning():
    don = _DON_MUC_2.replace("diện tích: ........ m²", "diện tích: 512,4 m²", 1)
    fields, warnings = mapper.enrich(_facts(**{**_FACTS, "Don_NoiDungDeNghi": don}))
    assert _noi_dung(fields)["value"] == _NOI_DUNG
    assert warnings == []


def test_blank_area_of_a_new_parcel_is_never_filled_with_the_original_area():
    don = _DON_MUC_2.replace("diện tích: ........ m²", "diện tích: 512,4 m²", 1).replace("300,0 m²", "....... m²")
    fields, warnings = mapper.enrich(_facts(**{**_FACTS, "Don_NoiDungDeNghi": don}))
    text = _noi_dung(fields)["value"]
    assert text.count("512,4") == 1 and "Thửa thứ nhất: diện tích: m²" in text
    assert not any("để trống diện tích" in w for w in warnings)


def test_merge_request_does_not_fill_area_and_keeps_reason():
    facts = {**_FACTS, "Don_HinhThuc": "Hợp thửa", "Don_LyDo": "Gộp hai thửa liền kề để xây nhà",
             "Don_NoiDungDeNghi": "Hợp thửa đất số 315, tờ bản đồ số: 42, diện tích: ..... m²; và thửa đất số 627"}
    fields, warnings = mapper.enrich(_facts(**facts))
    assert _noi_dung(fields)["value"] == ("Hợp thửa đất số 315, tờ bản đồ số: 42, diện tích: m²; và thửa đất số 627. "
                                          "Lý do: Gộp hai thửa liền kề để xây nhà. Đề nghị cấp Giấy chứng nhận: in mới "
                                          "GCN.")
    assert not any("để trống diện tích" in w for w in warnings)


def test_missing_section_2_is_composed_from_parcel_facts():
    facts = {key: value for key, value in _FACTS.items() if key != "Don_NoiDungDeNghi"}
    fields, warnings = mapper.enrich(_facts(**facts))
    item = _noi_dung(fields)
    assert item["value"] == (
        "Tách thửa đất số 315, tờ bản đồ số: 42, diện tích: 512,4 m²; loại đất: ODT + CLN; địa chỉ thửa đất: tổ dân "
        "phố 3, phường Nam Nha Trang, tỉnh Khánh Hòa; Giấy chứng nhận: số vào sổ cấp GCN: CN01234 ngày cấp GCN: 05/03/2025, "
        "thành 02 thửa: Thửa thứ nhất: 300,0 m²; Thửa thứ hai: 212,4 m². Đề nghị cấp Giấy chứng nhận: in mới GCN.")
    assert "default" not in item and warnings == []


def test_nothing_readable_uses_default_sentence_and_warns():
    facts = {key: value for key, value in _FACTS.items()
             if not key.startswith(("Don_", "ThuaDat_", "GCN_"))}
    fields, warnings = mapper.enrich(_facts(**facts))
    item = _noi_dung(fields)
    assert item["value"] == mapper.NOI_DUNG_MAC_DINH and item["default"] is True
    assert any("Đơn đề nghị tách thửa đất, hợp thửa đất mục 2" in w for w in warnings)
    assert any("số thửa hoặc số tờ" in w for w in warnings)


def test_authorized_person_fills_part_one():
    facts = {**_FACTS, "NguoiNop_HoTen": "NGUYỄN VĂN AN", "NguoiNop_SoDinhDanh": "056090001234",
             "NguoiNop_NgaySinh": "01/02/1990", "NguoiNop_DienThoai": "0905111222"}
    values = _values(mapper.enrich(_facts(**facts))[0])
    assert values["data[fullname]"] == "NGUYỄN VĂN AN" and values["data[identityNumber]"] == "056090001234"
    assert values["data[ownerFullname]"] == "LÊ VĂN BÌNH" and values["data[ownerPhoneNumber]"] == "0905000111"


def test_birth_year_only_leaves_birthday_blank():
    facts = {key: value for key, value in _FACTS.items() if key != "ChuHoSo_NgaySinh"}
    fields, warnings = mapper.enrich(_facts(**facts))
    assert "data[birthday]" not in _values(fields) and any("Ngày sinh chủ hồ sơ" in w for w in warnings)


def test_schema_fields():
    assert {"Don_NoiDungDeNghi", "Don_HinhThuc", "ThuaDat_DienTich", "Don_DeNghiCapGCN", "Don_LyDo",
            "ThuaDat_DiaChiDayDu", "ChuHoSo_HoTen", "NguoiNop_HoTen", "GCN_SoVaoSo"} <= ALLOWED
    assert "Don_NoiDungBienDong" not in ALLOWED
    assert COMPACT_COMP_BY_NAME["ThuaDat_DiaChi"] == "x-select-area"
    assert COMPACT_COMP_BY_NAME["ChuHoSo_NgayCap"] == COMPACT_COMP_BY_NAME["GCN_NgayCap"] == "x-date"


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


def test_detect_only_on_khanh_hoa_portal():
    title = "Tách thửa hoặc hợp thửa đất. Chi nhánh Văn phòng Đăng ký đất đai Khánh Sơn"
    assert _detect("https://dichvucong.khanhhoa.gov.vn/vi/padsvc/apply-online/abc", title) == _KEY
    assert _detect("https://dichvucong.quangtri.gov.vn/vi/padsvc/apply-online/abc", title) == (
        "tach-thua-hop-thua-dat-quang-tri")
    assert _detect("https://dichvucong.ninhbinh.gov.vn/vi/padsvc/apply-online/abc", title) == (
        "tach-thua-hop-thua-dat-ninh-binh")
    # Thủ tục đất đai Khánh Hòa khác cùng cổng vẫn nhận đúng của nó.
    url = "https://dichvucong.khanhhoa.gov.vn/vi/padsvc/apply-online/abc"
    for other in ("dang-ky-thay-doi-bien-phap-bao-dam-khanh-hoa", "xoa-dang-ky-bien-phap-bao-dam-khanh-hoa"):
        assert _detect(url, get_procedure(other)["label"].removeprefix("Khánh Hòa - ")) == other


def test_registry_and_ke_khai_link_select_so_and_branch_card():
    procedure = get_procedure(_KEY)
    assert procedure["supportsSplitDocuments"] is True and procedure_province_slugs(procedure) == ["khanhhoa"]
    assert get_pipeline(_KEY).__module__.startswith("app.pipelines.tach_thua_hop_thua_dat_khanh_hoa.process")
    assert get_attach_pipeline(_KEY).__module__.startswith("app.pipelines.tach_thua_hop_thua_dat_khanh_hoa.attach")
    link = next(link for link in KE_KHAI_LINKS if link["key"] == _KEY)
    assert link["code"] == "1.117032" and link["label"] == procedure["label"] == "Khánh Hòa - Tách thửa hoặc hợp thửa đất"
    # 14/12/2026: link DVCQG riêng Khánh Hòa mã 1.117032 (QĐ 4365/QĐ-UBND Phụ lục II mục XIII), trước là trang 1.012784.
    assert link["url"] == "https://dichvucong.gov.vn/thu-tuc-hanh-chinh/01a11565-2c1c-76cb-a403-d150b320ff60"
    assert procedure["detect"]["codeOnPage"] is True
    # Thủ tục tích "Sở" trên DVCQG rồi bấm thẻ Chi nhánh VPĐK đất đai theo xã (cùng bảng xã → chi nhánh Khánh Hòa).
    assert link["provinceOnlyAgency"] is True and link["selectSo"] is True and link["autoConfirm"] is True
    # Từ 07/12/2026 đây là link DUY NHẤT của Khánh Hòa còn bảng xã → chi nhánh (8 thủ tục khác chuyển về thẻ Sở NN&MT).
    from app.locations.catalog import WARDS_BY_SLUG

    by_ward = link["submitCardIncludesByWard"]
    communes = set(WARDS_BY_SLUG["khanhhoa"]["communes"])
    # Popup so tên xã tuyệt đối với danh mục (đã đổi "Hoà" → "Hòa") → khóa phải đúng chữ danh mục.
    assert set(by_ward) <= communes, set(by_ward) - communes
    assert all(card.startswith("Chi nhánh Văn phòng Đăng ký đất đai ") for card in by_ward.values())
    assert by_ward["Phường Nam Nha Trang"] == "Chi nhánh Văn phòng Đăng ký đất đai Nha Trang"
    assert by_ward["Xã Khánh Sơn"] == "Chi nhánh Văn phòng Đăng ký đất đai Khánh Sơn"
    assert by_ward["Xã Nam Cam Ranh"] == "Chi nhánh Văn phòng Đăng ký đất đai Cam Ranh"
    assert by_ward["Xã Suối Dầu"] == "Chi nhánh Văn phòng Đăng ký đất đai Cam Lâm"
    assert by_ward["Xã Tân Định"] == "Chi nhánh Văn phòng Đăng ký đất đai Ninh Hòa"
    assert by_ward["Xã Suối Hiệp"] == "Chi nhánh Văn phòng Đăng ký đất đai Diên Khánh"
    # 7 chi nhánh vùng Ninh Thuận cũ (QĐ 296/QĐ-UBND 12/7/2025) — gán theo huyện cũ của các xã nhập vào.
    assert by_ward["Phường Đông Hải"] == "Chi nhánh Văn phòng Đăng ký đất đai Phan Rang"
    assert by_ward["Phường Ninh Chử"] == "Chi nhánh Văn phòng Đăng ký đất đai Ninh Hải"
    assert by_ward["Xã Công Hải"] == "Chi nhánh Văn phòng Đăng ký đất đai Thuận Bắc"
    assert by_ward["Xã Anh Dũng"] == "Chi nhánh Văn phòng Đăng ký đất đai Ninh Sơn"
    assert by_ward["Xã Cà Ná"] == "Chi nhánh Văn phòng Đăng ký đất đai Thuận Nam"
    assert len(set(by_ward.values())) == 15
    # Chỉ Đặc khu Trường Sa không có chi nhánh → giữ quy ước thẻ đầu.
    assert communes - set(by_ward) == {"Đặc khu Trường Sa"}


def test_tro_ly_chi_tai_khoan_khanh_hoa_gat_so_va_the_chi_nhanh():
    from app.channels.handfree import procedure_registry as handfree
    from app.channels.handfree.chat.field_review import registry as field_review_registry
    from app.channels.handfree.chat.procedure_picker.prompt import PROCEDURE_HINTS
    from app.channels.handfree.chat.script_mong import PROCEDURE_HMONG

    procedure = handfree.get_procedure(_KEY)
    core = get_procedure(_KEY)
    link = next(link for link in KE_KHAI_LINKS if link["key"] == _KEY)
    assert "Khánh Hòa - " + procedure["label"] == core["label"] and procedure["detect"] == core["detect"]
    assert procedure["shortLabel"] == procedure["label"]
    assert procedure["keKhaiUrl"] == link["url"] and handfree.procedure_code(procedure) == "1.117032"
    assert procedure["agencyProvinceOnly"] is True and procedure["agencySoFirst"] is True
    assert procedure["bxdFlow"]["capability"] == "supportsBxdFlowKhanhHoa"
    assert procedure["agencyCardIncludesByWard"] == link["submitCardIncludesByWard"]
    assert procedure["supportsSplitDocuments"] is True
    assert field_review_registry.get(_KEY)["required"] == ()
    assert handfree.is_allowed_in_province(procedure, "khanhhoa")
    assert not handfree.is_allowed_in_province(procedure, "quangtri")
    assert handfree.get_pipeline(_KEY) is get_pipeline(_KEY)
    assert PROCEDURE_HMONG[_KEY] and PROCEDURE_HINTS[_KEY]
