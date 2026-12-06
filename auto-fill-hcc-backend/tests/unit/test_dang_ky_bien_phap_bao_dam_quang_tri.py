import asyncio
import base64
from types import SimpleNamespace

import fitz

from app.pipelines._shared import fold
from app.pipelines._shared import khanh_hoa_tach_giay_to
from app.pipelines.dang_ky_bien_phap_bao_dam_quang_tri import attach
from app.pipelines.dang_ky_bien_phap_bao_dam_quang_tri.attach import planner as dispatcher
from app.pipelines.dang_ky_bien_phap_bao_dam_quang_tri.attach.dinh_kem_khong_tach import planner
from app.pipelines.dang_ky_bien_phap_bao_dam_quang_tri.process import mapper
from app.pipelines.dang_ky_bien_phap_bao_dam_quang_tri.process.schema import ALLOWED
from app.procedures.ke_khai_links import KE_KHAI_LINKS, procedure_province_slugs
from app.procedures.registry import PROCEDURES, get_attach_pipeline, get_pipeline, get_procedure

_KEY = "dang-ky-bien-phap-bao-dam-quang-tri"

_DIEU_27 = "Giấy tờ quy định tại khoản 1 và khoản 2 Điều 27 Nghị định số 99/2022/NĐ-CP;"
_GCN_ROW = "Giấy chứng nhận đối với quyền sử dụng đất (bản gốc);"
# Cột "Tên giấy tờ" của 20 dòng trên cổng Quảng Trị (hai ảnh ánh xạ), rút gọn chữ dài nhưng giữ đoạn đặc trưng.
_ROWS = [
    _DIEU_27,
    "Giấy tờ quy định tại khoản 1 và khoản 2 Điều 27 Nghị định số 99/2022/NĐ-CP và điểm d khoản 1 Điều 28 Nghị định số "
    "99/2022/NĐ-CP;",
    _DIEU_27,
    _DIEU_27,
    "Phiếu yêu cầu đăng ký biện pháp bảo đảm bằng quyền sử dụng đất, tài sản gắn liền với đất theo Mẫu số 01a ban hành "
    "kèm theo Nghị định 99/2022/NĐ-CP",
    "Giấy tờ quy định tại khoản 1 và khoản 2 Điều 27 Nghị định số 99/2022/NĐ-CP.",
    _GCN_ROW,
    "Giấy tờ quy định tại điểm a và điểm d khoản 1 Điều 28 Nghị định số 99/2022/NĐ-CP và tại điểm b khoản 1 Điều 29",
    "Hợp đồng bảo đảm hoặc hợp đồng bảo đảm có công chứng, chứng thực trong trường hợp Luật Đất đai quy định",
    "Giấy chứng nhận đối với quyền sử dụng đất (bản gốc) hoặc văn bản thỏa thuận có công chứng, chứng thực giữa người sử "
    "dụng đất và chủ sở hữu tài sản gắn liền với đất",
    "Văn bản thỏa thuận có công chứng, chứng thực giữa người sử dụng đất và chủ sở hữu tài sản gắn liền với đất",
    "Giấy phép xây dựng (01 bản chính hoặc 01 bản sao có chứng thực) trong trường hợp tài sản bảo đảm là công trình xây "
    "dựng",
    "(i) Trường hợp thực hiện thông qua người đại diện thì văn bản có nội dung về đại diện là tài liệu phải có trong hồ sơ "
    "đăng ký",
    "Giấy phép xây dựng, trừ trường hợp được miễn giấy phép xây dựng theo quy định của Luật Xây dựng",
    "Giấy tờ quy định tại điểm a và điểm b khoản 1 Điều 28 Nghị định số 99/2022/NĐ-CP;",
    "Giấy tờ quy định tại khoản 1 và khoản 2 Điều 27 Nghị định số 99/2022/NĐ-CP và tại điểm c khoản 1 Điều 30",
    "Quyết định phê duyệt dự án hoặc quyết định đầu tư dự án hoặc Giấy phép đầu tư",
    "Hợp đồng hoặc văn bản có nội dung về chuyển giao hợp pháp quyền sở hữu nhà ở",
    "Văn bản thỏa thuận có công chứng, chứng thực giữa người sử dụng đất và chủ đầu tư",
    "(iii) Trường hợp được miễn nghĩa vụ nộp phí, thanh toán giá dịch vụ",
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
def test_sample_bundle_goes_to_rows_1_5_7_9_once_each():
    """Ảnh ánh xạ: file chung 20 trang (Phiếu 01a ×2, hợp đồng thế chấp + lời chứng, biên bản định giá, GCN) → dòng 1, 5, 7,
    9; dòng 9 "Bản sao" như cổng, còn lại "Bản chính"; 16 dòng khác bỏ tick."""
    attachments, warnings, _ = planner.build_plan_items(
        _files(["ho-so.pdf"]), None, {0: ["phieu_yeu_cau", "hop_dong_the_chap", "bien_ban_dinh_gia", "gcn"]})
    assert [(a["componentIndex"], a["loaiBan"]) for a in attachments] == [
        (1, "Bản chính"), (5, "Bản chính"), (7, "Bản chính"), (9, "Bản sao")]
    assert all(a["documentName"] == "ho-so.pdf" and a["untickUnplannedRows"] is True for a in attachments)
    assert len(warnings) == 1 and "dòng 1, 5, 7, 9" in warnings[0]


def test_separate_files_go_to_their_rows():
    attachments, warnings, _ = planner.build_plan_items(
        _files(["pyc.pdf", "hd.pdf", "bb.pdf", "gcn.pdf", "uq.pdf", "cccd.pdf"]), None,
        {0: ["phieu_yeu_cau"], 1: ["hop_dong_the_chap"], 2: ["bien_ban_dinh_gia"], 3: ["gcn"], 4: ["authorization"],
         5: ["identity"]})
    placed = [(a["fileIndex"], a.get("componentIndex") or a["componentName"]) for a in attachments]
    assert placed == [(0, 1), (1, 1), (2, 1), (0, 5), (3, 7), (1, 9), (4, 13), (5, "Căn cước công dân")]
    assert warnings == []


def test_unknown_and_missing_documents_warn():
    attachments, warnings, _ = planner.build_plan_items(_files(["la.pdf"]), None, {0: ["other"]})
    assert [(a["componentIndex"], a["documentName"]) for a in attachments] == [(5, "la")]
    assert any("la.pdf" in w for w in warnings) and sum("Không thấy" in w for w in warnings) == 3


def test_component_names_resolve_to_their_own_row_on_fe():
    for stt, (name, _) in planner._ROWS.items():
        assert _fe_find_row(name, stt) == stt, stt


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


def test_split_bundle_to_rows_without_missing_pages(monkeypatch):
    from app.services import ocr

    text = "\n".join(f"───── Trang {n}/4 ─────\nnội dung trang {n}" for n in range(1, 5))

    async def fake_ocr(files):
        return [{"name": item["name"], "type": item["type"], "text": text} for item in files]

    async def fake_segment(pages_by_file):
        return {0: [(0, "Phiếu yêu cầu"), (1, "Hợp đồng thế chấp"), (3, "Giấy chứng nhận")]}

    async def fake_classify_ocr(files):
        return [{"name": item["name"], "text": "ocr"} for item in files]

    async def fake_classify(documents, titles=None):
        types = {0: ["phieu_yeu_cau"], 1: ["hop_dong_the_chap"], 2: ["gcn"]}
        return {item["index"]: types[item["index"]] for item in documents}

    monkeypatch.setattr(ocr, "ocr_per_file", fake_ocr)
    monkeypatch.setattr(khanh_hoa_tach_giay_to, "_segment", fake_segment)
    monkeypatch.setattr(planner, "_ocr_for_classify", fake_classify_ocr)
    monkeypatch.setattr(planner, "_classify_with_llm", fake_classify)
    files = [SimpleNamespace(name="ho-so.pdf", type="application/pdf", dataUrl=_pdf_data_url(4), role="ho_so")]

    result = asyncio.run(attach.plan(files, {"splitDocuments": True}))

    assert [(a["componentIndex"], a["sourceSegments"][0]["pageIndexes"]) for a in result["attachments"]] == [
        (1, [0]), (1, [1, 2]), (5, [0]), (7, [3]), (9, [1, 2])]


# --------------------------------------------------------------------------------------
# ĐIỀN
# --------------------------------------------------------------------------------------
_HOME = {"tinh": "Quảng Trị", "xa": "Xã Cam Lộ", "chiTietDuoiXa": "Thôn Đông"}
_FACTS = dict(
    ChuHoSo_HoTen="LÊ VĂN AN", ChuHoSo_NgaySinh="10/03/1985", ChuHoSo_SoDinhDanh="045085012345",
    ChuHoSo_NgayCap="07/03/2025", ChuHoSo_NoiCap="Bộ Công an", ChuHoSo_NoiCuTru=_HOME, ChuHoSo_DienThoai="0912345678.",
    VoChong_HoTen="TRẦN THỊ BÌNH", VoChong_SoDinhDanh="045190012346",
    ThuaDat_SoThua="121", ThuaDat_SoTo="77", ThuaDat_DiaChi="Thôn Hạ, xã Cam Thành, huyện Cam Lộ, tỉnh Quảng Trị",
    ThuaDat_DiaChiHienNay="thôn Đông, xã Cam Lộ, tỉnh Quảng Trị",
    GCN_SoPhatHanh="AA 01234567", GCN_SoVaoSo="CN 1234- SĐC: Q01-T01",
    HopDong_So="12AB/HĐTC", HopDong_Ngay="27/11/2026", BenNhanBaoDam="Ngân hàng Mẫu - Phòng giao dịch Cam Lộ",
)


def _facts(**values) -> list[dict]:
    return [{"name": name, "value": value} for name, value in values.items()]


def _values(fields: list[dict]) -> dict:
    return {item["name"]: item["value"] for item in fields if not item.get("clear")}


def test_self_submit_fills_like_mapping():
    fields, warnings = mapper.enrich(_facts(**_FACTS))
    values = _values(fields)
    assert values["data[fullname]"] == values["data[ownerFullname]"] == "LÊ VĂN AN"
    assert values["data[identityNumber]"] == "045085012345" and values["data[identityDate]"] == "07/03/2025"
    assert values["data[birthday]"] == "10/03/1985" and values["data[gender]"] == "Nam"
    assert values["data[phoneNumber]"] == "0912345678"
    assert values["data[isOwnerDossier]"] is True and values["data[isCheckPostOfficerQBH]"] is True
    assert (values["data[test1]"], values["data[test2]"]) == ("045190012346", "TRẦN THỊ BÌNH")
    assert values["data[diaChiThuaDat]"] == (
        "Thôn Hạ, xã Cam Thành, huyện Cam Lộ, tỉnh Quảng Trị (nay là thôn Đông, xã Cam Lộ, tỉnh Quảng Trị)")
    assert (values["data[test4]"], values["data[test5]"]) == ("77", "121")
    assert values["data[noidungyeucaugiaiquyet]"] == (
        "Đăng ký biện pháp bảo đảm bằng quyền sử dụng đất (thế chấp quyền sử dụng đất thửa đất số 121, tờ bản đồ số 77, "
        "địa chỉ: Thôn Hạ, xã Cam Thành, huyện Cam Lộ, tỉnh Quảng Trị (nay là thôn Đông, xã Cam Lộ, tỉnh Quảng Trị); Giấy "
        "chứng nhận số phát hành AA 01234567, số vào sổ cấp GCN: CN 1234- SĐC: Q01-T01) theo Hợp đồng thế chấp quyền sử "
        "dụng đất số 12AB/HĐTC ngày 27/11/2026; Bên bảo đảm: Ông Lê Văn An và Bà Trần Thị Bình; Bên nhận bảo đảm: Ngân "
        "hàng Mẫu - Phòng giao dịch Cam Lộ")
    assert warnings == []


def test_missing_contract_keeps_short_noi_dung():
    values = _values(mapper.enrich(_facts(ThuaDat_SoThua="121", ThuaDat_SoTo="77"))[0])
    assert values["data[noidungyeucaugiaiquyet]"] == (
        "Đăng ký biện pháp bảo đảm bằng quyền sử dụng đất (thế chấp quyền sử dụng đất thửa đất số 121, tờ bản đồ số 77)")


def test_schema_fields():
    assert {"GCN_SoPhatHanh", "GCN_SoVaoSo", "HopDong_So", "HopDong_Ngay", "BenNhanBaoDam",
            "ThuaDat_DiaChiHienNay"} <= ALLOWED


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


def test_detect_does_not_swap_with_xoa_dang_ky():
    url = "https://dichvucong.quangtri.gov.vn/vi/padsvc/apply-online/abc"
    title = get_procedure(_KEY)["label"].removeprefix("Quảng Trị - ")
    assert _detect(url, title) == _KEY
    xoa = get_procedure("xoa-dang-ky-bien-phap-bao-dam-quang-tri")["label"].removeprefix("Quảng Trị - ")
    assert _detect(url, xoa) == "xoa-dang-ky-bien-phap-bao-dam-quang-tri"
    assert _detect("https://dichvucong.quangninh.gov.vn/vi/padsvc/apply-online/abc", title) != _KEY


def test_registry_and_ke_khai_link_province_only():
    procedure = get_procedure(_KEY)
    assert procedure["supportsSplitDocuments"] is True and procedure_province_slugs(procedure) == ["quangtri"]
    assert get_pipeline(_KEY).__module__.startswith("app.pipelines.dang_ky_bien_phap_bao_dam_quang_tri.process")
    assert get_attach_pipeline(_KEY).__module__.startswith("app.pipelines.dang_ky_bien_phap_bao_dam_quang_tri.attach")
    link = next(link for link in KE_KHAI_LINKS if link["key"] == _KEY)
    assert link["code"] == "1.011441" and link["label"] == procedure["label"]
    assert link["provinceOnlyAgency"] is True and "selectSo" not in link


def test_tro_ly_chi_tai_khoan_quang_tri_chon_tinh():
    from app.channels.handfree import procedure_registry as handfree
    from app.channels.handfree.chat.field_review import registry as field_review_registry
    from app.channels.handfree.chat.procedure_picker.prompt import PROCEDURE_HINTS
    from app.channels.handfree.chat.script_mong import PROCEDURE_HMONG

    procedure = handfree.get_procedure(_KEY)
    core = get_procedure(_KEY)
    link = next(link for link in KE_KHAI_LINKS if link["key"] == _KEY)
    assert "Quảng Trị - " + procedure["label"] == core["label"] and procedure["detect"] == core["detect"]
    assert procedure["keKhaiUrl"] == link["url"] and handfree.procedure_code(procedure) == "1.011441"
    assert procedure["agencyProvinceOnly"] is True and procedure["bxdFlow"]["capability"] == "supportsBxdFlowQuangTri"
    assert field_review_registry.get(_KEY)["required"] == ()
    assert handfree.is_allowed_in_province(procedure, "quangtri")
    assert not handfree.is_allowed_in_province(procedure, "bacninh")
    assert handfree.get_pipeline(_KEY) is get_pipeline(_KEY)
    assert PROCEDURE_HMONG[_KEY] and PROCEDURE_HINTS[_KEY]
