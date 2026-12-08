import asyncio
import base64
from types import SimpleNamespace

import fitz

from app.pipelines._shared import fold
from app.pipelines._shared import khanh_hoa_tach_giay_to
from app.pipelines.dang_ky_bien_phap_bao_dam_khanh_hoa import attach
from app.pipelines.dang_ky_bien_phap_bao_dam_khanh_hoa.attach import planner as dispatcher
from app.pipelines.dang_ky_bien_phap_bao_dam_khanh_hoa.attach.dinh_kem_khong_tach import planner
from app.pipelines.dang_ky_bien_phap_bao_dam_khanh_hoa.process import mapper
from app.pipelines.dang_ky_bien_phap_bao_dam_khanh_hoa.process.schema import ALLOWED, COMPACT_COMP_BY_NAME
from app.procedures.ke_khai_links import KE_KHAI_LINKS, procedure_province_slugs
from app.procedures.registry import PROCEDURES, get_attach_pipeline, get_pipeline, get_procedure

_KEY = "dang-ky-bien-phap-bao-dam-khanh-hoa"

# Cột "Tên giấy tờ" của 20 dòng trên cổng Khánh Hòa (hai ảnh ánh xạ), rút gọn chữ dài nhưng giữ đoạn đặc trưng.
_ROWS = [
    "Giấy chứng nhận (bản gốc), trừ trường hợp quy định tại khoản 2 Điều 35 Nghị định số 99/2022/NĐ-CP (khoản 3 Điều 27 "
    "Nghị định số 99/2022/NĐ-CP). Bản gốc Giấy chứng nhận đối với quyền sử dụng đất",
    "Một trong các loại bản vẽ thiết kế theo quy định của pháp luật về xây dựng thể hiện được mặt bằng công trình",
    "Giấy phép xây dựng, trừ trường hợp được miễn giấy phép xây dựng theo quy định của Luật Xây dựng",
    "Giấy chứng nhận (bản gốc). Bản gốc Giấy chứng nhận đối với quyền sử dụng đất, tài sản gắn liền với đất là thành phần "
    "hồ sơ đăng ký quy định tại Điều 28",
    "Giấy chứng nhận (bản gốc) hoặc Quyết định giao đất, cho thuê đất do cơ quan có thẩm quyền cấp cho chủ đầu tư",
    "Giấy phép xây dựng (01 bản chính hoặc 01 bản sao có chứng thực) trong trường hợp tài sản bảo đảm là công trình xây "
    "dựng",
    "Giấy chứng nhận đối với quyền sử dụng đất (bản gốc) hoặc văn bản thỏa thuận có công chứng, chứng thực giữa người sử "
    "dụng đất và chủ sở hữu tài sản gắn liền với đất",
    "Văn bản thỏa thuận có công chứng, chứng thực giữa người sử dụng đất và chủ đầu tư về việc người sử dụng đất đồng ý",
    "Quyết định phê duyệt dự án hoặc quyết định đầu tư dự án hoặc Giấy phép đầu tư",
    "Giấy phép xây dựng (01 bản chính hoặc 01 bản sao có chứng thực) đối với tài sản bảo đảm là nhà ở hình thành trong "
    "tương lai",
    "Hợp đồng hoặc văn bản có nội dung về chuyển giao hợp pháp quyền sở hữu nhà ở, công trình xây dựng",
    "Giấy chứng nhận đối với quyền sử dụng đất (bản gốc) (điểm b khoản 1 Điều 30 Nghị định số 99/2022/NĐ-CP)",
    "Văn bản thỏa thuận có công chứng, chứng thực giữa người sử dụng đất và chủ sở hữu tài sản gắn liền với đất về việc",
    "Phiếu yêu cầu theo Mẫu số 01a tại Phụ lục (01 bản chính) (khoản 1 Điều 27 Nghị định số 99/2022/NĐ-CP).",
    "Hợp đồng bảo đảm hoặc hợp đồng bảo đảm có công chứng, chứng thực trong trường hợp Luật Đất đai, Luật Nhà ở",
    "Giấy phép xây dựng (01 bản chính hoặc 01 bản sao có chứng thực) đối với trường hợp thế chấp nhà ở hình thành trong "
    "tương lai",
    "Trường hợp chi nhánh của pháp nhân, chi nhánh hoặc phòng giao dịch của pháp nhân là tổ chức tín dụng",
    "Trường hợp bên bảo đảm hoặc bên nhận bảo đảm gồm nhiều người thì phải có đầy đủ chữ ký, con dấu (nếu có)",
    "Trường hợp thực hiện thông qua người đại diện thì văn bản có nội dung về đại diện là tài liệu phải có trong hồ sơ",
    "Trường hợp được miễn nghĩa vụ nộp phí, thanh toán giá dịch vụ, nghĩa vụ thanh toán khác",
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
def test_sample_bundle_goes_to_rows_1_14_15_18_once_each():
    """Ảnh ánh xạ: file chung 20 trang (Phiếu 01a ×2, hợp đồng thế chấp + lời chứng, biên bản định giá, GCN), bên bảo
    đảm hai người → dòng 1, 14, 15, 18; loại bản giữ mặc định cổng; cổng không tick sẵn nên không bỏ tick dòng khác."""
    attachments, warnings, _ = planner.build_plan_items(
        _files(["ho-so-the-chap.pdf"]), None,
        {0: ["phieu_yeu_cau", "hop_dong_the_chap", "bien_ban_dinh_gia", "gcn"]}, {0})
    assert [a["componentIndex"] for a in attachments] == [1, 14, 15, 18]
    assert all(a["documentName"] == "ho-so-the-chap.pdf" and a["target"] == "attp-row" for a in attachments)
    assert not any("loaiBan" in a or "untickUnplannedRows" in a for a in attachments)
    assert len(warnings) == 1 and "dòng 1, 14, 15, 18" in warnings[0]


def test_single_guarantor_skips_row_18():
    attachments, _, _ = planner.build_plan_items(
        _files(["ho-so.pdf"]), None, {0: ["phieu_yeu_cau", "hop_dong_the_chap", "gcn"]})
    assert [a["componentIndex"] for a in attachments] == [1, 14, 15]


def test_separate_files_go_to_their_rows():
    attachments, warnings, _ = planner.build_plan_items(
        _files(["pyc.pdf", "hd.pdf", "bb.pdf", "gcn.pdf", "uq.pdf", "cccd.pdf", "qd.pdf"]), None,
        {0: ["phieu_yeu_cau"], 1: ["hop_dong_the_chap"], 2: ["bien_ban_dinh_gia"], 3: ["gcn"], 4: ["authorization"],
         5: ["identity"], 6: ["van_ban_phap_nhan"]}, {0})
    placed = [(a["fileIndex"], a["componentIndex"], a["documentName"]) for a in attachments]
    assert placed == [
        (3, 1, "Giấy chứng nhận quyền sử dụng đất"),
        (0, 14, "Phiếu yêu cầu đăng ký biện pháp bảo đảm"),
        (5, 14, "Căn cước công dân"),
        (1, 15, "Hợp đồng thế chấp quyền sử dụng đất"),
        (2, 15, "Biên bản xác định giá trị tài sản bảo đảm"),
        (6, 17, "Văn bản giao nhiệm vụ của pháp nhân"),
        (0, 18, "Phiếu yêu cầu đăng ký biện pháp bảo đảm"),
        (4, 19, "Văn bản về việc đại diện, ủy quyền"),
    ]
    assert warnings == []


def test_unknown_and_missing_documents_warn():
    attachments, warnings, _ = planner.build_plan_items(_files(["la.pdf"]), None, {0: ["other"]})
    assert [(a["componentIndex"], a["documentName"]) for a in attachments] == [(14, "la")]
    assert any("la.pdf" in w for w in warnings) and sum("Không thấy" in w for w in warnings) == 3


def test_component_names_resolve_to_their_own_row_on_fe():
    for stt, name in planner._ROWS.items():
        assert _fe_find_row(name, stt) == stt, stt


def test_llm_many_parties_flag_only_when_true(monkeypatch):
    async def fake_chat(messages, **kwargs):
        return ('{"documents":[{"index":0,"docTypes":["phieu_yeu_cau"],"nhieuNguoi":true},'
                '{"index":1,"docTypes":["phieu_yeu_cau"],"nhieuNguoi":"false"}]}')

    monkeypatch.setattr(planner.client, "chat", fake_chat)
    types, many = asyncio.run(planner._classify_with_llm([{"index": 0, "text": "a"}, {"index": 1, "text": "b"}]))
    assert types == {0: ["phieu_yeu_cau"], 1: ["phieu_yeu_cau"]} and many == {0}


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


def _split_fixtures(monkeypatch, pages: int, starts: list[tuple[int, str]], types: dict[int, list[str]],
                    many: set[int] | None = None):
    from app.services import ocr

    text = "\n".join(f"───── Trang {n}/{pages} ─────\nnội dung trang {n}" for n in range(1, pages + 1))

    async def fake_ocr(files):
        return [{"name": item["name"], "type": item["type"], "text": text} for item in files]

    async def fake_segment(pages_by_file):
        return {0: starts}

    async def fake_classify_ocr(files):
        return [{"name": item["name"], "text": "ocr"} for item in files]

    async def fake_classify(documents, titles=None):
        return ({item["index"]: types[item["index"]] for item in documents},
                {item["index"] for item in documents} & (many or set()))

    monkeypatch.setattr(ocr, "ocr_per_file", fake_ocr)
    monkeypatch.setattr(khanh_hoa_tach_giay_to, "_segment", fake_segment)
    monkeypatch.setattr(planner, "_ocr_for_classify", fake_classify_ocr)
    monkeypatch.setattr(planner, "_classify_with_llm", fake_classify)
    return [SimpleNamespace(name="ho-so.pdf", type="application/pdf", dataUrl=_pdf_data_url(pages), role="ho_so")]


def test_split_bundle_to_rows_without_missing_pages(monkeypatch):
    """File chung 20 trang cắt: Phiếu ×2 (tr.1–4), hợp đồng + lời chứng (tr.5–14), biên bản (tr.15–16), GCN (tr.17–20)."""
    files = _split_fixtures(
        monkeypatch, 20,
        [(0, "Phiếu yêu cầu"), (2, "Phiếu yêu cầu"), (4, "Hợp đồng thế chấp"), (14, "Biên bản định giá"),
         (16, "Giấy chứng nhận")],
        {0: ["phieu_yeu_cau"], 1: ["phieu_yeu_cau"], 2: ["hop_dong_the_chap"], 3: ["bien_ban_dinh_gia"], 4: ["gcn"]},
        {0, 1})

    result = asyncio.run(attach.plan(files, {"splitDocuments": True}))

    placed = [(a["componentIndex"], a["sourceSegments"][0]["pageIndexes"]) for a in result["attachments"]]
    assert placed == [
        (1, list(range(16, 20))), (14, [0, 1]), (14, [2, 3]), (15, list(range(4, 14))), (15, [14, 15]),
        (18, [0, 1]), (18, [2, 3])]
    covered = sorted({page for a in result["attachments"] for seg in a["sourceSegments"] for page in seg["pageIndexes"]})
    assert covered == list(range(20))


def test_split_failure_falls_back_to_whole_file(monkeypatch):
    files = _split_fixtures(monkeypatch, 4, [], {0: ["phieu_yeu_cau", "gcn"]})

    async def broken_segment(pages_by_file):
        raise RuntimeError("LLM lỗi")

    monkeypatch.setattr(khanh_hoa_tach_giay_to, "_segment", broken_segment)
    result = asyncio.run(attach.plan(files, {"splitDocuments": True}))
    assert [a["componentIndex"] for a in result["attachments"]] == [1, 14]
    assert all(a.get("sourceSegments") in (None, [])
               or a["sourceSegments"][0]["pageIndexes"] == [0, 1, 2, 3] for a in result["attachments"])
    assert any("Tách giấy tờ" in error for error in result["errors"])


# --------------------------------------------------------------------------------------
# ĐIỀN
# --------------------------------------------------------------------------------------
_HOME = {"quocGia": "Việt Nam", "tinh": "Bắc Ninh", "xa": "Xã Tân Yên", "chiTietDuoiXa": "Thôn Đoài"}
_DIA_CHI_THUA = ("Thôn Nam, xã An Hà, huyện Tân Yên, tỉnh Bắc Giang (Nay là thôn Bắc, xã Tân Yên, thành phố Bắc "
                 "Ninh)")
_BANK = ("Ngân hàng Nông nghiệp và Phát triển Nông thôn Việt Nam (Agribank) Chi nhánh Tân Yên Bắc Giang - Phòng giao "
         "dịch Việt Lập")
# Bộ A của file mapping (số liệu bịa): bên bảo đảm đứng đầu (bên bảo đảm đứng đầu) tự nộp.
_FACTS = dict(
    ChuHoSo_LoaiChuThe="Cá nhân", ChuHoSo_HoTen="TRẦN VĂN BÌNH", ChuHoSo_NgaySinh="01/02/1985",
    ChuHoSo_SoDinhDanh="024085001234", ChuHoSo_NgayCap="01/03/2025", ChuHoSo_NoiCap="Bộ Công an",
    ChuHoSo_DiaChi=_HOME, ChuHoSo_DienThoai="0912000111.",
    VoChong_HoTen="LÊ THỊ HOA", VoChong_SoDinhDanh="030190005678",
    ThuaDat_DiaChi={"quocGia": "Việt Nam", "tinh": "Bắc Ninh", "xa": "Xã Tân Yên", "chiTietDuoiXa": "thôn Bắc"},
    ThuaDat_DiaChiDayDu=_DIA_CHI_THUA, ThuaDat_SoThua="121", ThuaDat_SoTo="77",
    GCN_SoPhatHanh="AA 01234567", GCN_SoVaoSo="CN 1234- SĐC: Q01-T01",
    HopDong_So="12AB/HĐTC", HopDong_Ngay="27/11/2026", BenNhanBaoDam=_BANK,
)
_NOI_DUNG = (
    "Đăng ký biện pháp bảo đảm bằng quyền sử dụng đất (thế chấp quyền sử dụng đất thửa đất số 121, tờ bản đồ số 77, địa "
    "chỉ: Thôn Nam, xã An Hà, huyện Tân Yên, tỉnh Bắc Giang (Nay là thôn Bắc, xã Tân Yên, thành phố Bắc Ninh); Giấy "
    "chứng nhận số phát hành AA 01234567, số vào sổ cấp GCN: CN 1234- SĐC: Q01-T01) theo Hợp đồng thế chấp quyền sử dụng "
    "đất số 12AB/HĐTC ngày 27/11/2026; Bên bảo đảm: Ông Trần Văn Bình và Bà Lê Thị Hoa; Bên nhận bảo đảm: "
    + _BANK
)


def _facts(**values) -> list[dict]:
    return [{"name": name, "value": value} for name, value in values.items()]


def _values(fields: list[dict]) -> dict:
    return {item["name"]: item["value"] for item in fields if not item.get("clear")}


def test_self_submit_fills_like_mapping_set_a():
    fields, warnings = mapper.enrich(_facts(**_FACTS))
    values = _values(fields)
    for prefix in ("data[fullname]", "data[ownerFullname]"):
        assert values[prefix] == "TRẦN VĂN BÌNH"
    assert values["data[phoneNumber]"] == values["data[ownerPhoneNumber]"] == "0912000111"
    assert values["data[birthday]"] == values["data[ownerBirthday]"] == "01/02/1985"
    assert values["data[identityNumber]"] == values["data[ownerIdentityNumber]"] == "024085001234"
    assert values["data[identityDate]"] == values["data[ownerIdentityDate]"] == "01/03/2025"
    assert values["data[identityAgency_text]"] == values["data[ownerIdentityAgency]"] == "Bộ Công an"
    assert values["data[village]"] == values["data[village1]"] == values["data[village2]"] == "Xã Tân Yên"
    assert values["data[address]"] == values["data[ownerAddress]"] == "Thôn Đoài"
    assert values["data[chonDoiTuong]"] == "Cá nhân"
    assert (values["data[SoThuaDat]"], values["data[SoToBanDo]"]) == ("121", "77")
    assert values["data[diaChiThuaDat]"] == _DIA_CHI_THUA
    assert values["data[noidungyeucaugiaiquyet]"] == _NOI_DUNG
    assert warnings == []


def test_authorized_submitter_fills_part_one_only():
    """Bộ B: tài khoản người khác nộp thay theo giấy ủy quyền → Phần I là bên được ủy quyền, Phần II vẫn bên bảo đảm."""
    facts = dict(_FACTS, NguoiNop_HoTen="ĐINH VĂN TOÀN", NguoiNop_SoDinhDanh="034203001234",
                 NguoiNop_NgaySinh="01/12/2003", NguoiNop_DienThoai="0912000333")
    values = _values(mapper.enrich(_facts(**facts))[0])
    assert (values["data[fullname]"], values["data[identityNumber]"]) == ("ĐINH VĂN TOÀN", "034203001234")
    assert values["data[phoneNumber]"] == "0912000333"
    assert (values["data[ownerFullname]"], values["data[ownerIdentityNumber]"]) == ("TRẦN VĂN BÌNH", "024085001234")
    assert values["data[noidungyeucaugiaiquyet]"] == _NOI_DUNG


def test_missing_contract_keeps_short_noi_dung():
    values = _values(mapper.enrich(_facts(ThuaDat_SoThua="121", ThuaDat_SoTo="77"))[0])
    assert values["data[noidungyeucaugiaiquyet]"] == (
        "Đăng ký biện pháp bảo đảm bằng quyền sử dụng đất (thế chấp quyền sử dụng đất thửa đất số 121, tờ bản đồ số 77)")


def test_schema_fields():
    assert {"GCN_SoPhatHanh", "GCN_SoVaoSo", "HopDong_So", "HopDong_Ngay", "BenNhanBaoDam", "VoChong_HoTen",
            "ThuaDat_DiaChiDayDu"} <= ALLOWED
    assert COMPACT_COMP_BY_NAME["ThuaDat_DiaChi"] == "x-select-area" and COMPACT_COMP_BY_NAME["HopDong_Ngay"] == "x-date"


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
    title = get_procedure(_KEY)["label"].removeprefix("Khánh Hòa - ")
    assert _detect("https://dichvucong.khanhhoa.gov.vn/vi/padsvc/apply-online/abc", title) == _KEY
    assert _detect("https://dichvucong.quangtri.gov.vn/vi/padsvc/apply-online/abc", title) == (
        "dang-ky-bien-phap-bao-dam-quang-tri")


def test_registry_and_ke_khai_link_province_only():
    procedure = get_procedure(_KEY)
    assert procedure["supportsSplitDocuments"] is True and procedure_province_slugs(procedure) == ["khanhhoa"]
    assert get_pipeline(_KEY).__module__.startswith("app.pipelines.dang_ky_bien_phap_bao_dam_khanh_hoa.process")
    assert get_attach_pipeline(_KEY).__module__.startswith("app.pipelines.dang_ky_bien_phap_bao_dam_khanh_hoa.attach")
    link = next(link for link in KE_KHAI_LINKS if link["key"] == _KEY)
    assert link["code"] == "1.011441" and link["label"] == procedure["label"]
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
    assert procedure["keKhaiUrl"] == link["url"] and handfree.procedure_code(procedure) == "1.011441"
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
    # Trợ lý hiện shortLabel ở danh sách và câu xác nhận: phải là tên thủ tục 1.011441, không phải tên diễn giải.
    from app.channels.handfree import procedure_registry as handfree

    procedure = handfree.get_procedure(_KEY)
    ten = "Đăng ký biện pháp bảo đảm bằng quyền sử dụng đất, tài sản gắn liền với đất"
    assert procedure["shortLabel"] == ten == procedure["label"]
    assert "sổ đỏ" not in procedure["shortLabel"]
