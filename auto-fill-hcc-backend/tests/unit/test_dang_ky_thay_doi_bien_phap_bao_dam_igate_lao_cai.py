"""[Lào Cai - cổng iGate mới] 1.011442 đăng ký thay đổi biện pháp bảo đảm — nhận diện 2 cổng + link kê khai, mapper
Form.io data[...] (dùng chung lớp đổi ô với 1.011441), đính kèm bảng 12 dòng (cổng tích sẵn → bỏ tick dòng thừa),
tách / không tách / tách lỗi.

Dữ liệu trong file đều là ví dụ bịa.
"""

import asyncio
import base64
from types import SimpleNamespace

import fitz

from app.pipelines._shared import lao_cai_tach_giay_to
from app.pipelines.dang_ky_thay_doi_bien_phap_bao_dam_igate_lao_cai import attach
from app.pipelines.dang_ky_thay_doi_bien_phap_bao_dam_igate_lao_cai.attach import planner as dispatcher
from app.pipelines.dang_ky_thay_doi_bien_phap_bao_dam_igate_lao_cai.attach.dinh_kem_khong_tach import planner
from app.pipelines.dang_ky_thay_doi_bien_phap_bao_dam_igate_lao_cai.process import mapper
from app.pipelines.dang_ky_thay_doi_bien_phap_bao_dam_quang_tri.attach.dinh_kem_khong_tach import planner as qt_planner
from app.procedures.ke_khai_links import KE_KHAI_LINKS
from app.procedures.registry import _ATTACH_PIPELINE, _PIPELINE, PROCEDURES, get_procedure
from tests.unit.test_dang_ky_bien_phap_bao_dam_khanh_hoa import _fe_matches
from tests.unit.test_thu_hoi_gcn_igate_lao_cai import _popup_match

_KEY = "dang-ky-thay-doi-bien-phap-bao-dam-igate-lao-cai"
_CU = "dang-ky-thay-doi-bien-phap-bao-dam-lao-cai"

# Đầu chữ cột "Tên giấy tờ" 12 dòng của cổng (crawl 09/12/2026, Chi nhánh VPĐKĐĐ khu vực Lào Cai - Cam Đường).
_ROWS_CONG = [
    "Trường hợp đăng ký thay đổi quy định tại điểm b khoản 1 Điều 18 Nghị định số 99/2022/NĐ-CP thì ngoài giấy tờ quy "
    "định tại khoản 1 Điều 32 Nghị định số 99/2022/NĐ-CP, hồ sơ đăng ký còn có thêm Giấy chứng nhận đối với quyền sử "
    "dụng đất hoặc Giấy chứng nhận quyền sở hữu đối với nhà ở, công trình xây dựng, tài sản khác gắn liền với đất trong "
    "trường hợp tài sản này đã được cấp Giấy chứng nhận",
    "Văn bản khác chứng minh có căn cứ đăng ký thay đổi đối với trường hợp không thuộc điểm a và điểm b khoản 2 Điều 32",
    "Văn bản sửa đổi, bổ sung hợp đồng bảo đảm trong trường hợp đăng ký thay đổi theo thỏa thuận trong văn bản này",
    "Văn bản chuyển giao quyền đòi nợ, chuyển giao nghĩa vụ trong trường hợp đăng ký thay đổi do chuyển giao quyền đòi nợ",
    "Phiếu yêu cầu theo Mẫu số 02a tại Phụ lục (01 bản chính) (khoản 1 Điều 32 Nghị định số 99/2022/NĐ-CP).",
    "Giấy chứng nhận (bản gốc) trong trường hợp tài sản bảo đảm có Giấy chứng nhận (khoản 3 Điều 32 Nghị định số "
    "99/2022/NĐ-CP). Bản gốc Giấy chứng nhận đối với quyền sử dụng đất, tài sản gắn liền với đất là thành phần hồ sơ",
    "Trường hợp được miễn nghĩa vụ nộp phí, thanh toán giá dịch vụ, nghĩa vụ thanh toán khác (quy định tại điểm đ khoản "
    "1 Điều 9 Nghị định số 99/2022/NĐ-CP) thì người yêu cầu đăng ký có quyền lựa chọn cung cấp một trong giấy tờ",
    "Trường hợp Công ty quản lý tài sản của các tổ chức tín dụng Việt Nam hoặc chủ thể khác trở thành bên nhận bảo đảm "
    "mới mà thuộc diện không phải đăng ký thay đổi bên nhận bảo đảm",
    "Trường hợp thực hiện thông qua người đại diện thì văn bản có nội dung về đại diện là tài liệu phải có trong hồ sơ",
    "Trường hợp chi nhánh của pháp nhân, chi nhánh hoặc phòng giao dịch của pháp nhân là tổ chức tín dụng (sau đây gọi "
    "là chi nhánh của pháp nhân) được pháp nhân giao nhiệm vụ",
    "Trường hợp thay đổi bên nhận bảo đảm quy định tại điểm a khoản 1 và khoản 2 Điều 18 Nghị định số 99/2022/NĐ-CP "
    "liên quan đến nhiều biện pháp bảo đảm đã được đăng ký mà có cùng một bên nhận bảo đảm",
    "Trường hợp bên bảo đảm hoặc bên nhận bảo đảm gồm nhiều người thì phải có đầy đủ chữ ký, con dấu (nếu có)",
]

_CHU = {
    "HoTen": "Phạm Văn Giả", "SoDinhDanh": "001080000011", "NgaySinh": "02/03/1980", "GioiTinh": "Nam",
    "NgayCap": "01/02/2021", "NoiCap": "Cục Cảnh sát quản lý hành chính về trật tự xã hội",
    "DienThoai": "0900000011", "NoiCuTru": {"tinh": "Lào Cai", "xa": "Cam Đường", "chiTietDuoiXa": "Tổ 1"},
}
_CCCD_CAN_BO = {
    "HoTen": "Lê Thị Cán Bộ", "SoDinhDanh": "001190000033", "NgaySinh": "07/08/1990", "GioiTinh": "Nữ",
    "NgayCap": "09/10/2022", "NoiCap": "Bộ Công an", "DienThoai": "0900000033",
    "NoiCuTru": {"tinh": "Lào Cai", "xa": "Cam Đường", "chiTietDuoiXa": "Tổ 5"},
}
_FACTS = [
    {"name": "ChuHoSo_HoTen", "value": "Phạm Văn Giả"},
    {"name": "ChuHoSo_LaToChuc", "value": False},
    {"name": "ChuHoSo_SoDinhDanh", "value": "001080000011"},
    {"name": "ChuHoSo_NoiCuTru", "value": {"tinh": "Lào Cai", "xa": "Cam Đường", "chiTietDuoiXa": "Tổ 1"}},
    {"name": "ChuHoSo_DienThoai", "value": "0900000011"},
    {"name": "NguoiTrongGiayTo", "value": [_CHU]},
    {"name": "NguoiDuocUyQuyen", "value": {
        "hoTen": "Lê Thị Cán Bộ", "soDinhDanh": "001190000033", "donVi": "QUỸ TÍN DỤNG GIẢ ĐỊNH",
    }},
    {"name": "DanhSachCccd", "value": [_CCCD_CAN_BO]},
    {"name": "GhiChu_TepDinhChung", "value": "Tệp ho-so.pdf gồm Phiếu 02a và Giấy chứng nhận"},
]
_TK_CAN_BO = {"formContext": {"applicantFullname": "LÊ THỊ CÁN BỘ", "applicantIdentityNumber": "001190000033"}}
_O_KHOA = ("data[fullname]", "data[identityNumber]", "data[birthday]")


def _values(fields):
    return {f["name"]: f["value"] for f in fields if f["comp"] != "dom-expect"}


def _fe_find_row(name: str, index: int) -> int | None:
    """Như findAttachmentRowByComponent của FE: dòng theo STT trước, không khớp tên mới dò dòng khớp đầu tiên."""
    if 1 <= index <= len(_ROWS_CONG) and _fe_matches(_ROWS_CONG[index - 1], name):
        return index
    return next((stt for stt, row in enumerate(_ROWS_CONG, start=1) if _fe_matches(row, name)), None)


# --------------------------------------------------------------------------------------
# KHAI BÁO + NHẬN DIỆN
# --------------------------------------------------------------------------------------
def test_registry_hai_cong_cung_pipeline_va_dung_truoc_muc_cu():
    chinh, test = get_procedure(_KEY), get_procedure(_KEY + "-test")
    assert test["label"] == chinh["label"] + " - test"
    assert chinh["supportsSplitDocuments"] is True and test["supportsSplitDocuments"] is True
    keys = [p["key"] for p in PROCEDURES]
    for key in (_KEY, _KEY + "-test"):
        assert _PIPELINE[key] is _PIPELINE[_KEY] and _ATTACH_PIPELINE[key] is _ATTACH_PIPELINE[_KEY]
        assert keys.index(key) < keys.index(_CU)


def test_link_ke_khai_cap_so_chi_nhanh_theo_xa():
    link = next(x for x in KE_KHAI_LINKS if x["key"] == _CU)
    assert link["code"] == "1.011442"
    assert link["url"].endswith("/019d2bfd-7e5b-760d-9c8b-955bb35491f2")
    assert link["selectSo"] is True and link["provinceOnlyAgency"] is True
    assert link["agencyLevelByAccount"]["xa"]["submitCardIncludesByWard"]["Phường Cam Đường"] == (
        "khu vực Lào Cai - Cam Đường")
    ban_dang_ky = next(x for x in KE_KHAI_LINKS if x["key"] == "dang-ky-bien-phap-bao-dam-lao-cai")
    assert link["agencyLevelByAccount"] == ban_dang_ky["agencyLevelByAccount"]


def test_nhan_dien_cong_test_chinh_thuc_va_cong_cu():
    body = ("Dịch vụ công trực tuyến Đăng ký thay đổi biện pháp bảo đảm bằng quyền sử dụng đất, tài sản gắn liền với "
            "đất")
    form = ("https://dichvucongtest.laocai.gov.vn/vi/padsvc/apply-online/6accfd73d801550ceb9c44a5"
            "?agency=6aa0baa8011bb86290465320&process=6accfd73d801550ceb9c44a6")
    assert _popup_match(form) == _KEY + "-test"
    assert _popup_match(form, body) == _KEY + "-test"
    assert _popup_match(form.replace("dichvucongtest", "dichvucong"), body) == _KEY
    chon = "https://dichvucong.laocai.gov.vn/vi/nps/apply?MaTTHC=1.011442&MaDVC=1.011442.01"
    assert _popup_match(chon) == _KEY
    # Trang 1.011441 cổng mới không nhầm sang thủ tục này.
    assert _popup_match(form.replace("6accfd73d801550ceb9c44a5", "6accf9421cb38349268a4a4e")) != _KEY + "-test"
    cu = "https://dichvucong.laocai.gov.vn/dich-vu-cong/tiep-nhan-online/nhap-thong-tin-ho-so?sid=1"
    assert _popup_match(cu, "1.011442.000.00.00.H38 - Đăng ký thay đổi nội dung biện pháp bảo đảm bằng quyền sử "
                            "dụng đất") == _CU


# --------------------------------------------------------------------------------------
# ĐIỀN
# --------------------------------------------------------------------------------------
def test_can_bo_duoc_gioi_thieu_nop_theo_tai_khoan():
    fields, _ = mapper.enrich(_FACTS, _TK_CAN_BO)
    values = _values(fields)
    assert all(f["name"].startswith("data[") and not f.get("clear") for f in fields)
    assert not any(k in values for k in _O_KHOA)
    # Khối người nộp theo CCCD của CHÍNH cán bộ đăng nhập.
    assert values["data[gender]"] == "Nữ"
    assert values["data[identityDate]"] == "09/10/2022"
    assert values["data[idIssuePlace]"] == "Bộ Công An"
    assert values["data[province]"].endswith("Lào Cai")
    assert values["data[district]"].endswith("Cam Đường") and values["data[address]"] == "Tổ 5"
    assert values["data[phoneNumber]"] == "0900000033"
    # Chủ hồ sơ = người yêu cầu đăng ký ở mục 1 Phiếu 02a.
    assert values["data[ChuHS]"] == "Cá nhân"
    assert values["data[ownerFullname]"] == "PHẠM VĂN GIẢ"
    assert values["data[ownerIdentityNumber]"] == "001080000011"
    assert values["data[ownerBirthday]"] == "02/03/1980"
    assert values["data[ownerGender]"] == "Nam"
    assert values["data[ownerIdentityAgency22]"] == "Cục Cảnh sát quản lý hành chính về trật tự xã hội"
    assert values["data[ownerAddress]"] == "Tổ 1"
    assert values["data[ownerPhoneNumber]"] == "0900000011"
    # Không tích "Người nộp là chủ hồ sơ"; "Ghi chú" (data[tenHoSo]) không ghi dù cổng cũ có ô ghi chú tệp gộp.
    assert "data[isOwnerDossier]" not in values and "data[tenHoSo]" not in values
    assert not any(k in values for k in ("data[organization]", "data[taxCode]"))


def test_ngan_hang_yeu_cau_dang_ky_la_doanh_nghiep():
    facts = [
        {"name": "ChuHoSo_LaToChuc", "value": True},
        {"name": "ChuHoSo_TenToChuc", "value": "Ngân hàng TMCP Giả Định - Chi nhánh Lào Cai"},
        {"name": "ChuHoSo_MaSoThue", "value": "0100000001-001"},
        {"name": "ChuHoSo_NoiCuTru", "value": {"tinh": "Lào Cai", "xa": "Cam Đường", "chiTietDuoiXa": "Số 2"}},
        {"name": "ChuHoSo_DienThoai", "value": "0214000002"},
        {"name": "DanhSachCccd", "value": [_CCCD_CAN_BO]},
    ]
    fields, _ = mapper.enrich(facts, _TK_CAN_BO)
    values = _values(fields)
    names = [f["name"] for f in fields]
    assert values["data[ChuHS]"] == "Doanh nghiệp"
    assert names.index("data[ChuHS]") < names.index("data[ownerOrganizationFullname]")
    assert values["data[ownerOrganizationFullname]"] == "NGÂN HÀNG TMCP GIẢ ĐỊNH - CHI NHÁNH LÀO CAI"
    assert values["data[ownerTaxCode]"] == "0100000001-001"
    assert values["data[ownerAddress]"] == "Số 2" and values["data[ownerPhoneNumber]"] == "0214000002"
    assert not any(k in values for k in ("data[ownerFullname]", "data[ownerIdentityNumber]", "data[ownerGender]"))
    facts[1] = {"name": "ChuHoSo_TenToChuc", "value": "Quỹ tín dụng nhân dân Giả Định"}
    assert _values(mapper.enrich(facts, _TK_CAN_BO)[0])["data[ChuHS]"] == "Tổ chức"


def test_tai_khoan_khong_co_trong_ho_so_bo_trong_khoi_nguoi_nop():
    fields, warnings = mapper.enrich(_FACTS, {"formContext": {
        "applicantFullname": "NGUYỄN TÀI KHOẢN", "applicantIdentityNumber": "001199000001"}})
    values = _values(fields)
    assert not any(k in values for k in ("data[gender]", "data[province]", "data[phoneNumber]"))
    assert any(f["name"] == "data[phoneNumber]" and f["comp"] == "dom-expect" for f in fields)
    assert values["data[ownerFullname]"] == "PHẠM VĂN GIẢ"
    assert any("CHÍNH người đang đăng nhập" in w for w in warnings)


def test_theo_to_khai_lech_tai_khoan_mo_khoa_ghi_de():
    options = {"submitterMode": "owner_as_submitter",
               "formContext": {"applicantFullname": "NGUYỄN TÀI KHOẢN", "applicantIdentityNumber": "001199000001"}}
    fields, warnings = mapper.enrich(_FACTS, options)
    by_name = {f["name"]: f for f in fields}
    assert [f["name"] for f in fields[:3]] == list(_O_KHOA)
    assert all(by_name[n]["enableInput"] is True for n in _O_KHOA)
    assert by_name["data[fullname]"]["value"] == "LÊ THỊ CÁN BỘ"
    assert by_name["data[identityNumber]"]["value"] == "001190000033"
    assert by_name["data[birthday]"]["value"] == "07/08/1990"
    assert any("mở khoá" in w for w in warnings)
    assert not any("đang điền theo TỜ KHAI" in w for w in warnings)


def test_theo_to_khai_trung_tai_khoan_khong_mo_khoa():
    fields, warnings = mapper.enrich(_FACTS, {**_TK_CAN_BO, "submitterMode": "owner_as_submitter"})
    values = _values(fields)
    assert not any(k in values for k in _O_KHOA)  # cổng đã khoá đúng người
    assert values["data[gender]"] == "Nữ" and values["data[phoneNumber]"] == "0900000033"
    assert values["data[ownerFullname]"] == "PHẠM VĂN GIẢ"
    assert not any("mở khoá" in w for w in warnings)


# --------------------------------------------------------------------------------------
# ĐÍNH KÈM — KHÔNG TÁCH
# --------------------------------------------------------------------------------------
def _files(names):
    return [{"name": name, "type": "application/pdf"} for name in names]


def test_ten_dong_khop_dung_dong_cua_bang_lao_cai():
    assert sorted(planner._ROWS) == list(range(1, 13))
    for stt, name in planner._ROWS.items():
        assert _fe_find_row(name, stt) == stt, stt
    # Mọi loại giấy của phân loại Quảng Trị đều có chỗ nhận: dòng Lào Cai hoặc "Thêm giấy tờ".
    for doc_type in qt_planner._ROUTES:
        place = planner.target(doc_type)
        assert isinstance(place, str) or place in planner._ROWS, doc_type
    assert planner._ROW_BY_TYPE["gcn"] == 6 and planner._ROW_BY_TYPE["phieu_yeu_cau"] == 5
    assert "Quảng Trị" not in planner.SYSTEM_PROMPT and "tỉnh Lào Cai" in planner.SYSTEM_PROMPT


def test_tep_rieng_vao_dung_dong_va_bo_tick_dong_thua():
    attachments, warnings, _ = planner.build_plan_items(
        _files(["pyc.pdf", "gcn.pdf", "qd-doi-ten.pdf", "uq.pdf", "cccd.pdf", "hd-sua-doi.pdf", "giao-nv.pdf"]), None,
        {0: ["phieu_yeu_cau"], 1: ["gcn"], 2: ["can_cu_khac"], 3: ["dai_dien"], 4: ["identity"], 5: ["hd_sua_doi"],
         6: ["giao_nhiem_vu"]})
    placed = [(a["fileIndex"], a["componentIndex"]) for a in attachments]
    assert placed == [(2, 2), (5, 3), (0, 5), (1, 6), (3, 9), (4, 9), (6, 10)]
    assert all(a["target"] == "attp-row" and a["untickUnplannedRows"] is True for a in attachments)
    by_row = {a["componentIndex"]: a for a in attachments}
    assert by_row[5]["loaiBan"] == "Bản chính" and by_row[6]["loaiBan"] == "Bản chính"
    assert by_row[2]["loaiBan"] == "Bản sao"
    assert warnings == []


def test_ngoai_danh_muc_qua_them_giay_to_va_tep_gop():
    attachments, warnings, _ = planner.build_plan_items(
        _files(["ho-so.pdf", "hd-the-chap.pdf", "cccd.pdf", "la.pdf"]), None,
        {0: ["phieu_yeu_cau", "gcn", "can_cu_khac"], 1: ["hop_dong_the_chap"], 2: ["identity"], 3: ["other"]},
        titles={3: "Biên bản xác minh"})
    rows = [(a["fileIndex"], a.get("componentIndex")) for a in attachments if a["target"] == "attp-row"]
    assert rows == [(0, 2), (0, 5), (0, 6)]
    assert all(a["documentName"] == "ho-so.pdf" for a in attachments if a["fileIndex"] == 0)
    them = {a["fileIndex"]: a for a in attachments if a["target"] == "add-document-dialog"}
    assert them[1]["componentName"] == "Hợp đồng thế chấp"
    assert them[2]["componentName"] == "Căn cước công dân"  # không có văn bản đại diện → không vào dòng 9
    assert them[3]["documentName"] == "Biên bản xác minh"
    assert all(a["fallbackComponentName"] == planner._ROWS[5] for a in them.values())
    gop = next(w for w in warnings if "ho-so.pdf" in w)
    assert "dòng 2, dòng 5, dòng 6" in gop and "Tách giấy tờ" in gop and "Có tách hồ sơ" not in gop


def test_thieu_giay_bat_buoc_canh_bao_dung_dong():
    _, warnings, _ = planner.build_plan_items(_files(["uq.pdf"]), None, {0: ["dai_dien"]})
    assert any("dòng 6" in w and "Giấy chứng nhận" in w for w in warnings)
    assert any("dòng 5" in w and "02a" in w for w in warnings)
    assert any("dòng 2" in w and "dòng 3" in w and "dòng 4" in w for w in warnings)


# --------------------------------------------------------------------------------------
# ĐÍNH KÈM — TÁCH / ĐIỀU PHỐI
# --------------------------------------------------------------------------------------
def _pdf_data_url(pages: int) -> str:
    with fitz.open() as doc:
        for _ in range(pages):
            doc.new_page()
        return "data:application/pdf;base64," + base64.b64encode(doc.tobytes()).decode()


def test_dieu_phoi_chi_tach_khi_bat(monkeypatch):
    calls = []

    def fake(name):
        async def run(files, options, session):
            calls.append(name)
            return {}
        return run

    monkeypatch.setattr(dispatcher, "plan_with_split", fake("tach"))
    monkeypatch.setattr(dispatcher, "plan_without_split", fake("khong_tach"))
    for options in ({"splitDocuments": True}, {}, None, {"splitDocuments": False}, {"splitDocuments": "true"}):
        asyncio.run(attach.plan([], options))
    assert calls == ["tach", "khong_tach", "khong_tach", "khong_tach", "khong_tach"]


def _split_fixtures(monkeypatch, pages: int, starts, types: dict[int, list[str]]):
    from app.services import ocr

    text = "\n".join(f"───── Trang {n}/{pages} ─────\nnội dung trang {n}" for n in range(1, pages + 1))

    async def fake_ocr(files, **_):
        return [{"name": item["name"], "type": item["type"], "text": text} for item in files]

    async def fake_segment(pages_by_file):
        if isinstance(starts, Exception):
            raise starts
        return {0: starts}

    async def fake_classify_ocr(files):
        return [{"name": item["name"], "text": "ocr"} for item in files]

    async def fake_classify(documents, titles=None):
        return {item["index"]: types[item["index"]] for item in documents}

    monkeypatch.setattr(ocr, "ocr_per_file", fake_ocr)
    monkeypatch.setattr(lao_cai_tach_giay_to, "_segment", fake_segment)
    monkeypatch.setattr(planner, "_ocr_for_classify", fake_classify_ocr)
    monkeypatch.setattr(planner, "_classify_with_llm", fake_classify)
    return [SimpleNamespace(name="ho-so.pdf", type="application/pdf", dataUrl=_pdf_data_url(pages), role="ho_so")]


def test_bat_tach_moi_giay_vao_dung_dong_khong_sot_trang(monkeypatch):
    """Tệp chung 9 trang: Phiếu 02a (tr.1–2), GCN (tr.3–6), QĐ đổi tên ngân hàng (tr.7–8), giấy giới thiệu (tr.9)."""
    files = _split_fixtures(
        monkeypatch, 9,
        [(0, "Phiếu yêu cầu"), (2, "Giấy chứng nhận"), (6, "Quyết định đổi tên"), (8, "Giấy giới thiệu")],
        {0: ["phieu_yeu_cau"], 1: ["gcn"], 2: ["can_cu_khac"], 3: ["dai_dien"]})
    result = asyncio.run(attach.plan(files, {"splitDocuments": True}))
    placed = [(a["componentIndex"], a["sourceSegments"][0]["pageIndexes"]) for a in result["attachments"]]
    assert placed == [(2, [6, 7]), (5, [0, 1]), (6, [2, 3, 4, 5]), (9, [8])]
    assert all(a["untickUnplannedRows"] is True and a["fileIndex"] == 0 for a in result["attachments"])
    covered = sorted({p for a in result["attachments"] for s in a["sourceSegments"] for p in s["pageIndexes"]})
    assert covered == list(range(9))


def test_tat_tach_dinh_nguyen_tep(monkeypatch):
    files = _split_fixtures(monkeypatch, 4, AssertionError("không được chia"), {0: ["phieu_yeu_cau", "gcn"]})
    for options in ({}, None, {"splitDocuments": False}):
        result = asyncio.run(attach.plan(files, options))
        assert [a["componentIndex"] for a in result["attachments"]] == [5, 6]
        assert all(not a.get("sourceSegments") for a in result["attachments"])


def test_chia_giay_loi_dinh_nguyen_tep(monkeypatch):
    files = _split_fixtures(monkeypatch, 4, RuntimeError("LLM sập"), {0: ["phieu_yeu_cau", "gcn"]})
    result = asyncio.run(attach.plan(files, {"splitDocuments": True}))
    assert [a["componentIndex"] for a in result["attachments"]] == [5, 6]
    assert all(a.get("sourceSegments") in (None, []) or a["sourceSegments"][0]["pageIndexes"] is None
               for a in result["attachments"])
    assert result["errors"][0] == "Tách giấy tờ: LLM sập — đính nguyên tệp."
