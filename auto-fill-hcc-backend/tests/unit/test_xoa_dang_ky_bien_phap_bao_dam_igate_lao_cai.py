"""[Lào Cai - cổng iGate mới] 1.011443 xóa đăng ký biện pháp bảo đảm — nhận diện 2 cổng + link kê khai, mapper Form.io
data[...] (mapper cổng mới 1.115650, hai chế độ người nộp theo cài đặt "Lấy người nộp theo tờ khai"), đính kèm bảng 13
dòng (giống iGate Khánh Hòa, cổng tích sẵn → bỏ tick dòng thừa), tách / không tách / tách lỗi.

Dữ liệu trong file đều là ví dụ bịa.
"""

import asyncio
import base64
from types import SimpleNamespace

import fitz

from app.pipelines._shared import lao_cai_tach_giay_to
from app.pipelines.xoa_dang_ky_bien_phap_bao_dam_igate_lao_cai import attach
from app.pipelines.xoa_dang_ky_bien_phap_bao_dam_igate_lao_cai.attach import planner as dispatcher
from app.pipelines.xoa_dang_ky_bien_phap_bao_dam_igate_lao_cai.attach.dinh_kem_khong_tach import planner
from app.pipelines.xoa_dang_ky_bien_phap_bao_dam_igate_lao_cai.process import mapper
from app.procedures.ke_khai_links import KE_KHAI_LINKS
from app.procedures.registry import _ATTACH_PIPELINE, _PIPELINE, PROCEDURES, get_procedure
from tests.unit.test_dang_ky_bien_phap_bao_dam_khanh_hoa import _fe_matches
from tests.unit.test_thu_hoi_gcn_igate_lao_cai import _popup_match

_KEY = "xoa-dang-ky-bien-phap-bao-dam-igate-lao-cai"
_CU = "xoa-dang-ky-bien-phap-bao-dam-lao-cai"

# Đầu chữ cột "Tên giấy tờ" 13 dòng của cổng (crawl 09/12/2026, Chi nhánh VPĐKĐĐ khu vực Lào Cai - Cam Đường).
_ROWS_CONG = [
    "Văn bản có nội dung thể hiện việc bên nhận bảo đảm đồng ý xóa đăng ký hoặc xác nhận về việc hợp đồng bảo đảm đã "
    "chấm dứt, đã được thanh lý hoặc xác nhận về việc giải chấp",
    "Giấy chứng nhận (bản gốc) trong trường hợp tài sản bảo đảm có Giấy chứng nhận (khoản 2 Điều 33 Nghị định số "
    "99/2022/NĐ-CP).",
    "Phiếu yêu cầu theo Mẫu số 03a tại Phụ lục (01 bản chính) (khoản 1 Điều 33 Nghị định số 99/2022/NĐ-CP).",
    "Hợp đồng hoặc văn bản khác đã có hiệu lực pháp luật chứng minh việc chuyển giao hợp pháp tài sản bảo đảm trong "
    "trường hợp người yêu cầu xóa đăng ký là người nhận chuyển giao hợp pháp tài sản bảo đảm",
    "Hợp đồng mua bán tài sản đấu giá đã có hiệu lực pháp luật hoặc Văn bản xác nhận kết quả thi hành án",
    "Văn bản của cơ quan có thẩm quyền có nội dung về việc bên nhận bảo đảm là tổ chức kinh tế không phải là tổ chức "
    "tín dụng trở thành doanh nghiệp có vốn đầu tư nước ngoài",
    "Văn bản xác nhận của cơ quan có thẩm quyền về việc giải thể pháp nhân trong trường hợp xóa đăng ký quy định tại "
    "điểm l khoản 1 Điều 20",
    "Trường hợp thực hiện thông qua người đại diện thì văn bản có nội dung về đại diện là tài liệu phải có trong hồ sơ",
    "Trường hợp bên bảo đảm hoặc bên nhận bảo đảm gồm nhiều người thì phải có đầy đủ chữ ký, con dấu (nếu có)",
    "Trường hợp xóa đăng ký liên quan đến nhiều biện pháp bảo đảm đã được đăng ký mà có cùng một bên nhận bảo đảm",
    "Trường hợp được miễn nghĩa vụ nộp phí, thanh toán giá dịch vụ, nghĩa vụ thanh toán khác",
    "Trường hợp chi nhánh của pháp nhân, chi nhánh hoặc phòng giao dịch của pháp nhân là tổ chức tín dụng (sau đây gọi "
    "là chi nhánh của pháp nhân) được pháp nhân giao nhiệm vụ",
    "Trường hợp xóa đăng ký quy định tại điểm m khoản 1 Điều 20 Nghị định số 99/2022/NĐ-CP theo yêu cầu của người yêu "
    "cầu xóa đăng ký thì bản án, quyết định có hiệu lực của Tòa án",
]

_CHU = {
    "HoTen": "Phạm Thị Giả", "SoDinhDanh": "001170000011", "NgaySinh": "02/03/1970", "GioiTinh": "Nữ",
    "NgayCap": "01/02/2021", "NoiCap": "Cục Cảnh sát quản lý hành chính về trật tự xã hội",
    "DienThoai": "0900000011", "NoiCuTru": {"tinh": "Lào Cai", "xa": "Cam Đường", "chiTietDuoiXa": "Tổ 1"},
}
_UY_QUYEN = {
    "hoTen": "Lê Văn Được Ủy", "soDinhDanh": "001090000022", "ngaySinh": "05/06/1990", "gioiTinh": "Nam",
    "ngayCapCccd": "07/08/2022", "noiCapCccd": "Bộ Công an", "dienThoai": "0900000022",
    "thuongTru": {"tinh": "Lào Cai", "xa": "Cam Đường", "chiTietDuoiXa": "Tổ 9"},
}
_FACTS = [
    {"name": "ChuHoSo_HoTen", "value": "Phạm Thị Giả"},
    {"name": "ChuHoSo_LaToChuc", "value": False},
    {"name": "ChuHoSo_SoDinhDanh", "value": "001170000011"},
    {"name": "ChuHoSo_NoiCuTru", "value": {"tinh": "Lào Cai", "xa": "Cam Đường", "chiTietDuoiXa": "Tổ 1"}},
    {"name": "ChuHoSo_DienThoai", "value": "0900000011"},
    {"name": "NguoiNop_HoTen", "value": "Phạm Thị Giả"},
    {"name": "NguoiNop_SoDinhDanh", "value": "001170000011"},
    {"name": "DanhSachCccd", "value": [_CHU]},
    {"name": "Don_TuCachNguoiYeuCau", "value": "Bên bảo đảm"},
]
_TK_CHU = {"formContext": {"applicantFullname": "PHẠM THỊ GIẢ", "applicantIdentityNumber": "001170000011"}}
_TK_KHAC = {"applicantFullname": "NGUYỄN TÀI KHOẢN", "applicantIdentityNumber": "001199000001"}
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
    assert chinh["collectFormContext"] is True
    keys = [p["key"] for p in PROCEDURES]
    for key in (_KEY, _KEY + "-test"):
        assert _PIPELINE[key] is _PIPELINE[_KEY] and _ATTACH_PIPELINE[key] is _ATTACH_PIPELINE[_KEY]
        assert keys.index(key) < keys.index(_CU)


def test_link_ke_khai_cap_so_chi_nhanh_theo_xa():
    link = next(x for x in KE_KHAI_LINKS if x["key"] == _CU)
    assert link["code"] == "1.011443"
    assert link["selectSo"] is True and link["provinceOnlyAgency"] is True
    ban_dang_ky = next(x for x in KE_KHAI_LINKS if x["key"] == "dang-ky-bien-phap-bao-dam-lao-cai")
    assert link["agencyLevelByAccount"] == ban_dang_ky["agencyLevelByAccount"]
    # HCC tỉnh: tích "Sở", thẻ Sở NN&MT Lào Cai nằm ở trang 2 (19 thẻ, 10 thẻ/trang) → bắt buộc dò thẻ, lật "Sau".
    assert link["agencyLevelByAccount"]["so"] == {"submitCardIncludesByWard": {}, "submitCardRequired": True}


def test_nhan_dien_cong_test_chinh_thuc_va_cong_cu():
    body = ("Dịch vụ công trực tuyến Xóa đăng ký biện pháp bảo đảm bằng quyền sử dụng đất, tài sản gắn liền với đất")
    form = ("https://dichvucongtest.laocai.gov.vn/vi/padsvc/apply-online/6accf91231d7ff7e9604fe17"
            "?agency=6aa0baa8011bb86290465320&process=6acdaa031cb38349268a4dd0")
    assert _popup_match(form) == _KEY + "-test"
    assert _popup_match(form, body) == _KEY + "-test"
    assert _popup_match(form.replace("dichvucongtest", "dichvucong"), body) == _KEY
    chon = "https://dichvucong.laocai.gov.vn/vi/nps/apply?MaTTHC=1.011443&MaDVC=1.011443.01"
    assert _popup_match(chon) == _KEY
    # Trang 1.011442 cổng mới không nhầm sang thủ tục này.
    assert _popup_match(form.replace("6accf91231d7ff7e9604fe17", "6accfd73d801550ceb9c44a5")) != _KEY + "-test"
    cu = "https://dichvucong.laocai.gov.vn/dich-vu-cong/tiep-nhan-online/nhap-thong-tin-ho-so?sid=1"
    assert _popup_match(cu, "1.011443.000.00.00.H38 - " + body) == _CU


# --------------------------------------------------------------------------------------
# ĐIỀN — THEO TÀI KHOẢN (mặc định)
# --------------------------------------------------------------------------------------
def test_chinh_chu_nop_theo_tai_khoan():
    fields, _ = mapper.enrich(_FACTS, _TK_CHU)
    values = _values(fields)
    assert all(f["name"].startswith("data[") and not f.get("clear") for f in fields)
    assert not any(k in values for k in _O_KHOA)  # cổng khoá theo tài khoản
    assert values["data[gender]"] == "Nữ"
    assert values["data[identityDate]"] == "01/02/2021"
    assert values["data[idIssuePlace]"] == "Cục Cảnh sát quản lý hành chính về trật tự xã hội"
    assert values["data[province]"].endswith("Lào Cai")
    assert values["data[district]"].endswith("Cam Đường") and values["data[address]"] == "Tổ 1"
    assert values["data[phoneNumber]"] == "0900000011"
    # Chủ hồ sơ = người yêu cầu xóa ở mục 1 Phiếu 03a.
    assert values["data[ChuHS]"] == "Cá nhân"
    assert values["data[ownerFullname]"] == "PHẠM THỊ GIẢ"
    assert values["data[ownerIdentityNumber]"] == "001170000011"
    assert values["data[ownerBirthday]"] == "02/03/1970"
    assert values["data[ownerAddress]"] == "Tổ 1" and values["data[ownerPhoneNumber]"] == "0900000011"
    assert "data[isOwnerDossier]" not in values and "data[tenHoSo]" not in values


def test_tai_khoan_khong_co_trong_ho_so_bo_trong_khoi_nguoi_nop():
    fields, warnings = mapper.enrich(_FACTS, {"formContext": _TK_KHAC})
    values = _values(fields)
    assert not any(k in values for k in ("data[gender]", "data[province]", "data[phoneNumber]") + _O_KHOA)
    assert any(f["name"] == "data[phoneNumber]" and f["comp"] == "dom-expect" for f in fields)
    assert values["data[ownerFullname]"] == "PHẠM THỊ GIẢ"
    assert any("CHÍNH người đang đăng nhập" in w for w in warnings)


def test_ngan_hang_yeu_cau_xoa_la_doanh_nghiep():
    facts = [
        {"name": "ChuHoSo_LaToChuc", "value": True},
        {"name": "ChuHoSo_TenToChuc", "value": "Ngân hàng TMCP Giả Định - Chi nhánh Lào Cai"},
        {"name": "ChuHoSo_MaSoThue", "value": "0100000001-001"},
        {"name": "ChuHoSo_NoiCuTru", "value": {"tinh": "Lào Cai", "xa": "Cam Đường", "chiTietDuoiXa": "Số 2"}},
        {"name": "ChuHoSo_DienThoai", "value": "0214000002"},
    ]
    values = _values(mapper.enrich(facts, _TK_CHU)[0])
    assert values["data[ChuHS]"] == "Doanh nghiệp"
    assert values["data[ownerOrganizationFullname]"] == "NGÂN HÀNG TMCP GIẢ ĐỊNH - CHI NHÁNH LÀO CAI"
    assert values["data[ownerTaxCode]"] == "0100000001-001"
    assert not any(k in values for k in ("data[ownerFullname]", "data[ownerIdentityNumber]", "data[ownerGender]"))


# --------------------------------------------------------------------------------------
# ĐIỀN — "LẤY NGƯỜI NỘP THEO TỜ KHAI"
# --------------------------------------------------------------------------------------
def test_theo_to_khai_nguoi_duoc_uy_quyen_lech_tai_khoan_mo_khoa_ghi_de():
    facts = _FACTS + [{"name": "NguoiDuocUyQuyen", "value": _UY_QUYEN}]
    fields, warnings = mapper.enrich(facts, {"submitterMode": "owner_as_submitter", "formContext": _TK_KHAC})
    by_name = {f["name"]: f for f in fields}
    values = _values(fields)
    assert [f["name"] for f in fields[:3]] == list(_O_KHOA)
    assert all(by_name[n]["enableInput"] is True for n in _O_KHOA)
    assert by_name["data[fullname]"]["value"] == "LÊ VĂN ĐƯỢC ỦY"
    assert by_name["data[identityNumber]"]["value"] == "001090000022"
    assert by_name["data[birthday]"]["value"] == "05/06/1990"
    assert values["data[gender]"] == "Nam" and values["data[address]"] == "Tổ 9"
    assert values["data[phoneNumber]"] == "0900000022"
    # Chủ hồ sơ vẫn là người yêu cầu xóa.
    assert values["data[ownerFullname]"] == "PHẠM THỊ GIẢ"
    assert any("mở khoá" in w for w in warnings)


def test_theo_to_khai_khong_uy_quyen_lay_nguoi_yeu_cau_xoa():
    fields, _ = mapper.enrich(_FACTS, {"submitterMode": "owner_as_submitter", "formContext": _TK_KHAC})
    by_name = {f["name"]: f for f in fields}
    assert by_name["data[fullname]"]["value"] == "PHẠM THỊ GIẢ"
    assert by_name["data[identityNumber]"]["value"] == "001170000011"
    assert by_name["data[birthday]"]["value"] == "02/03/1970"  # bù từ CCCD dù khối NguoiNop_* thiếu ngày sinh


def test_theo_to_khai_trung_tai_khoan_khong_mo_khoa():
    fields, warnings = mapper.enrich(_FACTS, {"submitterMode": "owner_as_submitter", **_TK_CHU})
    values = _values(fields)
    assert not any(k in values for k in _O_KHOA)
    assert values["data[gender]"] == "Nữ" and values["data[phoneNumber]"] == "0900000011"
    assert not any("mở khoá" in w for w in warnings)


def test_nguoi_dai_dien_khong_co_uy_quyen_nhac_bo_sung():
    facts = _FACTS + [{"name": "Don_NguoiDaiDien", "value": "Ông Trần Văn Đại Diện"}]
    _, warnings = mapper.enrich(facts, _TK_CHU)
    assert any("Trần Văn Đại Diện" in w and "dòng 8" in w for w in warnings)
    _, warnings = mapper.enrich(facts + [{"name": "NguoiDuocUyQuyen", "value": _UY_QUYEN}], _TK_CHU)
    assert not any("Trần Văn Đại Diện" in w for w in warnings)


# --------------------------------------------------------------------------------------
# ĐÍNH KÈM — KHÔNG TÁCH
# --------------------------------------------------------------------------------------
def _files(names):
    return [{"name": name, "type": "application/pdf"} for name in names]


def test_ten_dong_khop_dung_dong_cua_bang_lao_cai():
    for stt, name in planner._kh._ROWS.items():
        assert _fe_find_row(name, stt) == stt, stt


def test_tep_rieng_vao_dung_dong_va_bo_tick_dong_thua():
    attachments, warnings, _ = planner.build_plan_items(
        _files(["pyc.pdf", "gcn.pdf", "dong-y.pdf", "uq.pdf", "cccd.pdf", "ban-an.pdf"]), None,
        {0: ["phieu_yeu_cau"], 1: ["gcn"], 2: ["van_ban_dong_y_xoa"], 3: ["authorization"], 4: ["identity"],
         5: ["ban_an"]}, many_parties={0})
    placed = [(a["fileIndex"], a["componentIndex"]) for a in attachments]
    assert placed == [(2, 1), (1, 2), (0, 3), (4, 3), (3, 8), (0, 9), (5, 13)]
    assert all(a["target"] == "attp-row" and a["untickUnplannedRows"] is True for a in attachments)
    assert warnings == []


def test_tep_gop_canh_bao_cai_dat_tach_giay_to():
    attachments, warnings, _ = planner.build_plan_items(_files(["ho-so.pdf"]), None, {0: ["phieu_yeu_cau", "gcn"]})
    assert [a["componentIndex"] for a in attachments] == [2, 3]
    assert all(a["documentName"] == "ho-so.pdf" for a in attachments)
    gop = next(w for w in warnings if "ho-so.pdf" in w)
    assert "Tách giấy tờ" in gop and "Có tách hồ sơ" not in gop


def test_thieu_giay_bat_buoc_canh_bao():
    _, warnings, _ = planner.build_plan_items(_files(["uq.pdf"]), None, {0: ["authorization"]})
    assert any("dòng 3" in w and "03a" in w for w in warnings)
    assert any("dòng 2" in w and "Giấy chứng nhận" in w for w in warnings)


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
        return {item["index"]: types[item["index"]] for item in documents}, set()

    monkeypatch.setattr(ocr, "ocr_per_file", fake_ocr)
    monkeypatch.setattr(lao_cai_tach_giay_to, "_segment", fake_segment)
    monkeypatch.setattr(planner._kh, "_ocr_for_classify", fake_classify_ocr)
    monkeypatch.setattr(planner._kh, "_classify_with_llm", fake_classify)
    return [SimpleNamespace(name="ho-so.pdf", type="application/pdf", dataUrl=_pdf_data_url(pages), role="ho_so")]


def test_bat_tach_moi_giay_vao_dung_dong_khong_sot_trang(monkeypatch):
    """Tệp chung 7 trang: Phiếu 03a (tr.1–2), GCN (tr.3–5), văn bản đồng ý xóa (tr.6), văn bản ủy quyền (tr.7)."""
    files = _split_fixtures(
        monkeypatch, 7,
        [(0, "Phiếu yêu cầu"), (2, "Giấy chứng nhận"), (5, "Văn bản đồng ý xóa"), (6, "Hợp đồng ủy quyền")],
        {0: ["phieu_yeu_cau"], 1: ["gcn"], 2: ["van_ban_dong_y_xoa"], 3: ["authorization"]})
    result = asyncio.run(attach.plan(files, {"splitDocuments": True}))
    placed = [(a["componentIndex"], a["sourceSegments"][0]["pageIndexes"]) for a in result["attachments"]]
    assert placed == [(1, [5]), (2, [2, 3, 4]), (3, [0, 1]), (8, [6])]
    assert all(a["untickUnplannedRows"] is True and a["fileIndex"] == 0 for a in result["attachments"])
    covered = sorted({p for a in result["attachments"] for s in a["sourceSegments"] for p in s["pageIndexes"]})
    assert covered == list(range(7))


def test_tat_tach_dinh_nguyen_tep(monkeypatch):
    files = _split_fixtures(monkeypatch, 4, AssertionError("không được chia"), {0: ["phieu_yeu_cau", "gcn"]})
    for options in ({}, None, {"splitDocuments": False}):
        result = asyncio.run(attach.plan(files, options))
        assert [a["componentIndex"] for a in result["attachments"]] == [2, 3]
        assert all(not a.get("sourceSegments") for a in result["attachments"])


def test_chia_giay_loi_dinh_nguyen_tep(monkeypatch):
    files = _split_fixtures(monkeypatch, 4, RuntimeError("LLM sập"), {0: ["phieu_yeu_cau", "gcn"]})
    result = asyncio.run(attach.plan(files, {"splitDocuments": True}))
    assert [a["componentIndex"] for a in result["attachments"]] == [2, 3]
    assert all(a.get("sourceSegments") in (None, []) or a["sourceSegments"][0]["pageIndexes"] is None
               for a in result["attachments"])
    assert result["errors"][0] == "Tách giấy tờ: LLM sập — đính nguyên tệp."
