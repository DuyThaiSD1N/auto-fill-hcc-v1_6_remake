"""2.001583 Đăng ký thành lập công ty TNHH một thành viên (cổng dangkyquamang.dkkd.gov.vn, loại hình LLC1).

Điền: mapper đổi bộ facts sang control WebForms của từng khối dữ liệu theo file mapping 12 sheet — trang riêng "Thông tin
về chủ sở hữu" (khối OWN_PCtl), tên công ty tách tiền tố / tên riêng, khối liên hệ DCONTClt, checkbox thuế đuôi _IDld.
Đính kèm: tệp gộp cả bộ (danh mục + Giấy đề nghị + Điều lệ + Danh sách chủ sở hữu hưởng lợi) lên 3 dòng "Giấy đề nghị",
"Điều lệ", "Khác"; tệp lẻ trùng nội dung tệp gộp không đính thêm. Dữ liệu trong test là dữ liệu bịa.
"""

import json

import pytest

from app.pipelines.thanh_lap_cong_ty_tnhh_mot_thanh_vien.attach.dinh_kem_khong_tach import planner
from app.pipelines.thanh_lap_cong_ty_tnhh_mot_thanh_vien.process import mapper, schema
from app.procedures import ke_khai_links, registry
from app.process.schemas import FileItem
from app.services import ocr as ocr_service
from app.services.llm import client as llm_client

KEY = "thanh-lap-cong-ty-tnhh-mot-thanh-vien"

ADDR_HOME = {"quocGia": "Việt Nam", "tinh": "Thành phố Hà Nội", "xa": "Phường Cầu Giấy",
             "chiTietDuoiXa": "Số 9, ngõ 12 phố Thử Nghiệm"}
ADDR_HQ = {"quocGia": "Việt Nam", "tinh": "Thành phố Hà Nội", "xa": "Phường Cầu Giấy",
           "chiTietDuoiXa": "Tầng 3, số 1 phố Mẫu"}
FACTS = {
    "TruSo_DiaChi": ADDR_HQ,
    "TruSo_DienThoai": "024 1111 2222",
    "TruSo_Fax": "Không có",
    "TruSo_Email": "lienhe@congtymau.vn",
    "NganhNghe_DanhSach": [{"ma": "6219", "ten": "Lập trình máy tính khác", "chinh": True},
                           {"ma": "6220", "ten": "Tư vấn máy tính", "chinh": False}],
    "ChuSoHuu_LaToChuc": False,
    "ChuSoHuu_HoTen": "Nguyễn Văn Thử",
    "ChuSoHuu_GioiTinh": "Nam",
    "ChuSoHuu_NgaySinh": "01/02/1990",
    "ChuSoHuu_SoDinhDanh": "001090000001",
    "ChuSoHuu_DiaChi": ADDR_HOME,
    "ChuSoHuu_DienThoai": "0912 000 111",
    "ChuSoHuu_Email": "thu@example.com",
    "DoanhNghiep_TenLoaiHinh": "CÔNG TY TNHH",
    "DoanhNghiep_TenRieng": "CÔNG NGHỆ MẪU",
    "DoanhNghiep_TenNuocNgoai": "MAU TECHNOLOGY COMPANY LIMITED",
    "Von_DieuLe": "1.000.000.000",
    "Von_NguonVon": [{"loai": "tu_nhan", "tyLe": 100, "soTien": 1000000000}],
    "Von_TaiSanGopVon": [{"loai": "dong_vn", "tyLe": 100, "giaTri": 1000000000}],
    "NguoiDaiDien_HoTen": "Nguyễn Văn Thử",
    "NguoiDaiDien_GioiTinh": "Nam",
    "NguoiDaiDien_NgaySinh": "01/02/1990",
    "NguoiDaiDien_SoDinhDanh": "001090000001",
    "NguoiDaiDien_DiaChi": ADDR_HOME,
    "Thue_DiaChiNhanThongBao": ADDR_HQ,
    "Thue_HinhThucHachToan": "Hạch toán độc lập",
    "Thue_NamTaiChinh": {"ngayBatDau": "01", "thangBatDau": "01", "ngayKetThuc": 31, "thangKetThuc": 12},
    "Thue_PhuongPhapGTGT": "Khấu trừ",
    "Thue_DuAnBOT": False,
    "Thue_SoLaoDong": "10 người",
    "BHXH_PhuongThucDong": "Hàng tháng",
    "NguoiNop_VaiTro": "Người có thẩm quyền ký",
    "NguoiNop_HoTen": "Nguyễn Văn Thử",
}


def _fields(facts=None):
    return [{"name": k, "comp": "x-input", "value": v} for k, v in (facts or FACTS).items()]


def _by_name(items):
    return {item["name"]: item for item in items}


# ---------------------------------------------------------------- khai báo
def test_khai_bao_thu_tuc_lien_ket_va_tach_giay_to():
    proc = registry.get_procedure(KEY)
    assert proc["enterprisePortal"] is True and proc["enterpriseEntityValue"] == "LLC1"
    assert proc["enterpriseEntityLabel"] == "Công ty trách nhiệm hữu hạn một thành viên"
    assert proc["supportsSplitDocuments"] is True and proc["hasAttachmentStep"] is True
    assert [p["key"] for p in proc["pages"]] == [p["key"] for p in schema.PAGES]
    assert registry.get_pipeline(KEY) is not None and registry.get_attach_pipeline(KEY) is not None
    link = next(item for item in ke_khai_links._load() if item["key"] == KEY)
    assert link["code"] == "2.001583" and link["enterpriseFlow"]["entityValue"] == "LLC1"


# ---------------------------------------------------------------- điền
def test_trang_chu_so_huu_dien_khoi_own_pctl_khong_dung_o_cong_de_san():
    rows = _by_name(mapper.enrich(_fields(), page="thong-tin-chu-so-huu"))
    p = "ctl00$C$OWN_PCtl$PERSCtl"
    assert rows[f"{p}$FULL_NAMEFld"]["value"] == "NGUYỄN VĂN THỬ"
    assert rows[f"{p}$GENDER_IDFld"] == {"name": f"{p}$GENDER_IDFld", "comp": "dom-radio", "value": "M"}
    assert rows[f"{p}$DATE_OF_BIRTHFld"]["value"] == "01/02/1990"
    assert rows[f"{p}$PERS_DOC_NOFld"]["value"] == "001090000001"
    assert rows[f"{p}$ADDRCCtl$CITY_IDFld"]["value"] == "Hà Nội"
    assert rows[f"{p}$ADDRCCtl$WARD_IDFld"]["value"] == "Cầu Giấy"
    # Chi tiết dưới xã theo khoá chiTietDuoiXa của quy tắc địa chỉ chung.
    assert rows[f"{p}$ADDRCCtl$STREET_NUMBERFld"]["value"] == "Số 9, ngõ 12 phố Thử Nghiệm"
    assert rows[f"{p}$PHONEFld"]["value"] == "0912000111" and rows[f"{p}$EMAILFld"]["value"] == "thu@example.com"
    # Radio "Chủ sở hữu là", ô "Sửa đổi dữ liệu", "Địa chỉ liên lạc" để nguyên giá trị cổng điền sẵn (đổi là postback).
    assert not any(n.endswith(("OwnerSelectRadioTypeFld", "PERSONChange", "SET_AUTO_ADRESSFld")) for n in rows)


def test_chu_so_huu_la_to_chuc_thi_khong_dien_khoi_ca_nhan():
    facts = {**FACTS, "ChuSoHuu_LaToChuc": True}
    assert mapper.enrich(_fields(facts), page="thong-tin-chu-so-huu") == []


@pytest.mark.parametrize("prefix, name, want", [
    ("CÔNG TY TNHH", "CÔNG NGHỆ MẪU", ("CÔNG TY TNHH", "CÔNG NGHỆ MẪU")),
    ("CÔNG TY TNHH MTV", "CÔNG NGHỆ MẪU", ("CÔNG TY TNHH", "MTV CÔNG NGHỆ MẪU")),
    ("", "CÔNG TY TNHH CÔNG NGHỆ MẪU", ("CÔNG TY TNHH", "CÔNG NGHỆ MẪU")),
    ("CÔNG TY TRÁCH NHIỆM HỮU HẠN MỘT THÀNH VIÊN", "MẪU", ("CÔNG TY TRÁCH NHIỆM HỮU HẠN", "MỘT THÀNH VIÊN MẪU")),
])
def test_ten_doanh_nghiep_tien_to_chi_hai_lua_chon_cua_cong(prefix, name, want):
    facts = {**FACTS, "DoanhNghiep_TenLoaiHinh": prefix, "DoanhNghiep_TenRieng": name}
    rows = _by_name(mapper.enrich(_fields(facts), page="ten-doanh-nghiep"))
    assert (rows["ctl00$C$DROP_NAME_TYPE"]["value"], rows["ctl00$C$NAMEFld"]["value"]) == want


def test_dia_chi_tru_so_khoi_lien_he_dcontclt_va_bo_chu_khong_co():
    rows = _by_name(mapper.enrich(_fields(), page="dia-chi"))
    assert rows["ctl00$C$ADDRCtl$STREET_NUMBERFld"]["value"] == "Tầng 3, số 1 phố Mẫu"
    phone = rows["ctl00$C$DCONTClt$HO_PHONEFld"]
    assert phone["value"] == "02411112222" and phone["aliases"] == ["ctl00$C$DCONTCtl$HO_PHONEFld"]
    assert "ctl00$C$DCONTClt$HO_FAXFld" not in rows  # "Không có" không phải số fax


def test_trang_thue_dia_chi_trung_tru_so_va_nam_tai_chinh():
    rows = _by_name(mapper.enrich(_fields(), page="thong-tin-ve-thue"))
    base = "ctl00$C$UC_DW_TAXEditCtl"
    assert rows[f"{base}$REP_RECV_ADDR_TYPEFld"]["value"] == "Giống địa chỉ trụ sở chính"
    assert not any("$ADDRCtl$" in n for n in rows)
    assert [rows[f"{base}${k}"]["value"] for k in ("FIN_YEAR_START_DAYFld", "FIN_YEAR_START_MONTHFld",
                                                 "FIN_YEAR_END_DAYFld", "FIN_YEAR_END_MONTHFld")] == ["1", "1", "31", "12"]
    assert rows[f"{base}$TAX_CAL_METHOD_IDRbBox"]["value"] == "Khấu trừ"
    assert rows[f"{base}$TOTAL_OF_LABORSFld"]["value"] == "10"
    assert "ctl00$C$IS_BOT_BT_ID_YESNO_IDld" not in rows  # mục 10.8 tích "Không"
    facts = {**FACTS, "Thue_DuAnBOT": True, "Thue_CoBaoCaoHopNhat": True}
    rows = _by_name(mapper.enrich(_fields(facts), page="thong-tin-ve-thue"))
    assert rows["ctl00$C$IS_BOT_BT_ID_YESNO_IDld"]["value"] is True
    assert rows[f"{base}$CONSOLIDATED_FINANCIAL_YN_IDld"]["value"] is True


def test_cac_trang_con_lai_va_enrich_all():
    pages = mapper.enrich_all(_fields())
    assert list(pages) == [p["key"] for p in schema.PAGES]
    lines = _by_name(pages["nganh-nghe-kinh-doanh"])["__businessLines"]["value"]
    assert lines["codes"] == ["6219", "6220"] and lines["main"] == "6219"
    von = _by_name(pages["thong-tin-ve-von"])
    assert von["ctl00$C$UC_DW_CAPITALEditCtl$CPT_CHARTER_AMOUNTFld"]["value"] == "1000000000"
    assert von["ctl00$C$UC_DW_CAPITALEditCtl$CtlSourceList$ctl03$RATIO_PERCENTFld"]["value"] == "100"
    assert von["ctl00$C$UC_DW_CAPITALEditCtl$CtlList$ctl02$ASSET_AMOUNTFld"]["value"] == "1000000000"
    rep = _by_name(pages["nguoi-dai-dien-phap-luat"])
    assert rep["ctl00$C$REPCtl$PERSCtl$FULL_NAMEFld"]["value"] == "NGUYỄN VĂN THỬ"
    assert _by_name(pages["thong-tin-bao-hiem-xa-hoi"])["__bhxhMethod"]["value"] == "Hàng tháng"
    nop = _by_name(pages["nguoi-nop-ho-so"])
    assert nop["ctl00$C$PERS_SUBGroup"]["value"] == "IS_REPRESENTATIVE_BUTTON"
    assert nop["__legalRep"]["value"] == {"fullName": "Nguyễn Văn Thử", "docNo": "001090000001"}


# ---------------------------------------------------------------- đính kèm (không tách)
_GOP = ("DANH MỤC HỒ SƠ ĐĂNG KÝ THÀNH LẬP DOANH NGHIỆP\nGiấy đề nghị đăng ký doanh nghiệp theo Mẫu số 2; Điều lệ công ty;"
        " Danh sách chủ sở hữu hưởng lợi của doanh nghiệp theo Mẫu số 10\n"
        "GIẤY ĐỀ NGHỊ ĐĂNG KÝ DOANH NGHIỆP\nCÔNG TY TRÁCH NHIỆM HỮU HẠN MỘT THÀNH VIÊN\n1. Tình trạng thành lập\n"
        "ĐIỀU LỆ\nCÔNG TY TNHH CÔNG NGHỆ MẪU\nChương I\nQUY ĐỊNH CHUNG\nĐiều 1. Tên công ty\n"
        "DANH SÁCH CHỦ SỞ HỮU HƯỞNG LỢI CỦA DOANH NGHIỆP\nKiểm soát doanh nghiệp")
_MAU2 = "GIẤY ĐỀ NGHỊ ĐĂNG KÝ DOANH NGHIỆP\nCÔNG TY TRÁCH NHIỆM HỮU HẠN MỘT THÀNH VIÊN\n1. Tình trạng thành lập"
_DIEU_LE = "ĐIỀU LỆ\nCÔNG TY TNHH CÔNG NGHỆ MẪU\nChương I\nĐiều 1. Tên công ty"
_MAU10 = "Mẫu số 10\nDANH SÁCH CHỦ SỞ HỮU HƯỞNG LỢI CỦA DOANH NGHIỆP\nKiểm soát doanh nghiệp"
_CCCD = "CĂN CƯỚC\nSố định danh cá nhân 001090000001\nHọ, chữ đệm và tên khai sinh"


def _file(name):
    return FileItem(name=name, type="application/pdf", dataUrl="data:application/pdf;base64,AA==", role="attachment")


def _mock(monkeypatch, texts, llm=None):
    async def fake_ocr(files, **_):
        return [{"name": f["name"], "text": texts[f["name"]]} for f in files]

    async def fake_chat(messages, **_):
        if llm is None:
            raise RuntimeError("LLM sập")
        return json.dumps({"documents": llm}, ensure_ascii=False)

    monkeypatch.setattr(ocr_service, "ocr_per_file", fake_ocr)
    monkeypatch.setattr(llm_client, "chat", fake_chat)


def _rows(res):
    return [(a["fileIndex"], a["category"], a["componentName"], a["documentName"]) for a in res["attachments"]]


@pytest.mark.asyncio
async def test_tep_gop_len_ba_dong_tep_le_trung_khong_dinh(monkeypatch):
    names = ["Ho so dang ky doanh nghiep.pdf", "Mau so 2.pdf", "Dieu le.pdf", "Mau so 10.pdf"]
    _mock(monkeypatch, dict(zip(names, [_GOP, _MAU2, _DIEU_LE, _MAU10])), llm=[
        {"index": 0, "types": ["dossier_index", "business_form", "charter", "beneficial_owner_list"],
         "documentName": "Giấy đề nghị đăng ký doanh nghiệp"},
        {"index": 1, "types": ["business_form"], "documentName": "Giấy đề nghị đăng ký doanh nghiệp"},
        {"index": 2, "types": ["charter"], "documentName": "Điều lệ"},
        {"index": 3, "types": ["beneficial_owner_list"], "documentName": "Danh sách chủ sở hữu hưởng lợi"},
    ])
    res = await planner.plan([_file(n) for n in names], {}, None)
    assert _rows(res) == [
        (0, "ENTREGFRM", "Giấy đề nghị đăng ký doanh nghiệp", "Giấy đề nghị đăng ký doanh nghiệp"),
        (0, "CHARTER", "Điều lệ công ty", "Điều lệ công ty"),
        (0, "OTHERS", "Khác", "Danh sách chủ sở hữu hưởng lợi"),
    ]
    assert all(a["rowPlan"] is True for a in res["attachments"])
    assert "Mẫu số 10" in res["attachments"][2]["description"]
    assert res["extracted"]["skipped"] == names[1:]


@pytest.mark.asyncio
async def test_tep_le_moi_giay_mot_dong_cccd_va_trang_danh_muc_rieng(monkeypatch):
    names = ["a.pdf", "b.pdf", "c.pdf", "d.pdf", "e.pdf"]
    _mock(monkeypatch, dict(zip(names, [_MAU2, _DIEU_LE, _MAU10, _CCCD, "DANH MỤC HỒ SƠ"])), llm=[
        {"index": 0, "types": ["business_form"], "documentName": "Giấy đề nghị đăng ký doanh nghiệp"},
        {"index": 1, "types": ["charter"], "documentName": "Điều lệ công ty"},
        {"index": 2, "types": ["beneficial_owner_list"], "documentName": ""},
        {"index": 3, "types": ["personal_legal"], "documentName": "Căn cước"},
        {"index": 4, "types": ["dossier_index"], "documentName": "Danh mục hồ sơ"},
    ])
    res = await planner.plan([_file(n) for n in names], {}, None)
    assert [(i, c) for i, c, _, _ in _rows(res)] == [(0, "ENTREGFRM"), (1, "CHARTER"), (2, "OTHERS"), (3, "DN_CPID")]
    assert res["attachments"][3]["componentName"] == "Bản sao Giấy tờ pháp lý cá nhân"
    assert res["extracted"]["skipped"] == ["e.pdf"]  # trang bìa danh mục không có dòng riêng


@pytest.mark.asyncio
async def test_llm_loi_thi_do_dau_hieu_tren_toan_van(monkeypatch):
    names = ["gop.pdf", "cccd.pdf"]
    _mock(monkeypatch, dict(zip(names, [_GOP, _CCCD])))
    res = await planner.plan([_file(n) for n in names], {}, None)
    assert [(i, c) for i, c, _, _ in _rows(res)] == [(0, "ENTREGFRM"), (0, "CHARTER"), (0, "OTHERS"), (1, "DN_CPID")]
    assert res["errors"] == ["attachment_agent: LLM sập"]


@pytest.mark.asyncio
async def test_llm_sot_giay_trong_tep_gop_thi_dau_hieu_bu(monkeypatch):
    _mock(monkeypatch, {"gop.pdf": _GOP}, llm=[{"index": 0, "types": ["dossier_index", "business_form"],
                                                "documentName": "Giấy đề nghị đăng ký doanh nghiệp"}])
    res = await planner.plan([_file("gop.pdf")], {}, None)
    assert [c for _, c, _, _ in _rows(res)] == ["ENTREGFRM", "CHARTER", "OTHERS"]


def test_dau_hieu_khong_nham_cau_nhac_ten_giay():
    # Trang danh mục / giấy ủy quyền chỉ NHẮC tên các giấy → không phải các giấy đó.
    assert planner._marker_types("DANH MỤC HỒ SƠ\nĐiều lệ công ty; Danh sách chủ sở hữu hưởng lợi; Giấy đề nghị đăng "
                                 "ký doanh nghiệp") == ["dossier_index"]


# ── Trợ lý người dân (14/12): 3 thủ tục thành lập công ty cùng luồng business_* với HkdOnline ────────────────────────

_CONG_TY = (("thanh-lap-cong-ty-tnhh-mot-thanh-vien", "LLC1"),
            ("thanh-lap-cong-ty-tnhh-hai-thanh-vien", "LLC2"),
            ("thanh-lap-cong-ty-co-phan", "SC"))


@pytest.mark.parametrize("key,entity", _CONG_TY)
def test_tro_ly_khai_cung_key_va_loai_hinh(key, entity):
    from app.channels.handfree import procedure_registry as tro_ly

    proc = tro_ly.get_procedure(key)
    assert proc is not None, key
    assert proc["businessWorkflow"] == "create"
    assert proc["enterpriseFlow"]["registrationType"] == "NEW"
    assert proc["enterpriseFlow"]["entityValue"] == entity
    assert proc["requiresCapability"] == "supportsEnterpriseFlow"
    assert proc["supportsSplitDocuments"] is True
    assert proc["keKhaiUrl"].startswith("https://dangkyquamang.dkkd.gov.vn/")
    # Trang điền lấy đúng bộ trang của lõi Auto Fill; mặc định toàn quốc.
    assert proc["pages"] == registry.get_procedure(key)["pages"]
    assert tro_ly.get_pipeline(key) is registry.get_pipeline(key)
    assert all(tro_ly.is_allowed_in_province(proc, slug) for slug in ("khanhhoa", "bacninh", "quangtri"))


@pytest.mark.parametrize("key,entity", _CONG_TY)
def test_tro_ly_mo_ho_so_kem_loai_hinh_va_khong_chay_lai(key, entity):
    from app.channels.handfree import procedure_registry as tro_ly
    from app.channels.handfree.chat import flow, hkd_tro_ly

    proc = tro_ly.get_procedure(key)
    action = flow._business_prepare_action(proc)
    assert action["type"] == "prepare_business_registration" and action["workflow"] == "create"
    assert "stop_at" not in action
    assert action["enterpriseFlow"]["entityValue"] == entity
    # Trang thành viên / người đại diện là danh sách: chạy lại là thêm bản ghi trùng → không điền lại.
    assert flow._business_redo_ok(proc) is False
    # Không vòng hỏi đáp từng khối HkdOnline, kể cả khi extension có cờ hkd.
    conv = {"lang": "vi", "client_capabilities": {hkd_tro_ly.CAPABILITY: True, "supportsEnterpriseFlow": True}}
    assert hkd_tro_ly.active(conv, proc) is False
    # Hộ kinh doanh HkdOnline giữ nguyên: mở hồ sơ không kèm enterpriseFlow, vẫn điền lại được.
    hkd = tro_ly.get_procedure("dang-ky-kinh-doanh")
    assert "enterpriseFlow" not in flow._business_prepare_action(hkd)
    assert flow._business_redo_ok(hkd) is True


def test_tro_ly_ban_cu_chua_co_may_dien_doanh_nghiep_thi_bao_cap_nhat():
    from app.channels.handfree.chat import flow
    from app.channels.handfree.chat.router import _clean_client_capabilities

    conv = {"procedure_key": KEY, "client_capabilities": {}}
    assert flow._missing_capability(conv) is True
    conv["client_capabilities"] = _clean_client_capabilities({"supportsEnterpriseFlow": True})
    assert flow._missing_capability(conv) is False
    assert _clean_client_capabilities({"supportsEnterpriseFlow": "yes"})["supportsEnterpriseFlow"] is False
