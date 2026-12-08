"""[Bộ VHTTDL] Thủ tục cấp giấy phép xuất bản bản tin (mã 1.009374).

Khóa theo file mapping "Mapping_Cap_GP_xuat_ban_ban_tin_Lai_Chau" + ảnh ánh xạ đính kèm:
  - process: tổ chức đề nghị vào khối người được giải quyết + doanh nghiệp; người đại diện = người chịu trách nhiệm xuất
    bản; khối đề nghị theo Tờ khai mục 1–10; "Số lượng" theo Công văn điều chỉnh; khối người nộp chỉ điền từ CCCD của
    chính người nộp; nhãn lặp giữa các khối KHÔNG được gửi section rỗng (engine sẽ điền nhầm ô khối khác);
  - attach: bảng 3 dòng — tờ khai + đơn + công văn → dòng 1, quyết định thành lập + sơ yếu lý lịch → dòng 2, măng-sét →
    dòng 3; trang chi tiết thủ tục khác không đính; tách giấy tờ khoá ở test_vhttdl_tach_giay_to.py.

Dữ liệu trong test là PLACEHOLDER, không phải hồ sơ thật.
"""

import base64

from app.attachments.schemas import AttachmentPlanResp
from app.pipelines.cap_giay_phep_ban_tin.attach.dinh_kem_khong_tach import planner
from app.pipelines.cap_giay_phep_ban_tin.process import mapper
from app.pipelines.cap_giay_phep_ban_tin.process.prompt import EXTRA_RULES
from app.pipelines.cap_giay_phep_ban_tin.process.schema import (
    ALLOWED,
    S_DE,
    S_DE_XB,
    S_DN,
    S_GQ,
    S_NOP,
    UI_FIELDS,
)
from app.procedures.ke_khai_links import KE_KHAI_LINKS
from app.procedures.registry import get_attach_pipeline, get_pipeline, get_procedure

KEY = "cap-giay-phep-ban-tin"
TN_ID = "001080000001"
NOP_ID = "001090000009"


def _facts(**extra) -> list[dict]:
    base = {
        "ToChuc_Ten": "Trường Chính trị tỉnh Mẫu",
        "ToChuc_DiaChi": {"tinh": "tỉnh Lai Châu", "xa": "phường Tân Phong", "chiTietDuoiXa": "Số 1, đường Mẫu"},
        "ToChuc_DienThoai": "0213.3000001",
        "ToChuc_Fax": "0213.3000001",
        "ToChuc_Email": "truongmau@example.com",
        "ToChuc_GiayToThanhLap": "Quyết định số 01-QĐ/TU",
        "ToChuc_NgayCapGiayTo": "08/06/2006",
        "ToChuc_CoQuanCap": "Ban Thường vụ Tỉnh uỷ Mẫu.",
        "Qd_So": "01-QĐ/TU",
        "Qd_Ngay": "08/06/2006",
        "NguoiTN_HoTen": "Trần Văn mẫu",
        "NguoiTN_NgaySinh": "06/09/1979",
        "NguoiTN_QuocTich": "Việt Nam",
        "NguoiTN_ChucVu": "Hiệu trưởng Trường Chính trị tỉnh Mẫu.",
        "NguoiTN_SoCccd": TN_ID,
        "NguoiTN_NgayCap": "24/06/2021",
        "NguoiTN_NoiCap": "Cục Cảnh sát Quản lý hành chính về trật tự xã hội, Bộ Công an.",
        "NguoiTN_DiaChiLienLac": "Số 1, đường Mẫu, tỉnh Lai Châu.",
        "NguoiTN_TrinhDo": "Thạc sĩ.",
        "NguoiTN_NoiO": {"tinh": "tỉnh Lai Châu", "xa": "phường Tân Phong", "chiTietDuoiXa": "Bản Mẫu"},
        "BanTin_Ten": "Bản tin Thông tin mẫu.",
        "BanTin_MucDich": "Cung cấp thông tin, phân tích các vấn đề lý luận.",
        "BanTin_NoiDung": "Nghiên cứu, trao đổi, tổng kết thực tiễn.",
        "BanTin_DoiTuong": "Giảng viên, học viên trong nhà trường…",
        "BanTin_PhamVi": "Trường Chính trị tỉnh Mẫu, Thư viện tỉnh.",
        "BanTin_KyHan": "3 số/năm.",
        "BanTin_KhuonKho": "19cm x 27cm.",
        "BanTin_SoTrang": "Tối đa 60 trang.",
        "BanTin_SoLuong": "40 bản.",
        "BanTin_NgonNgu": "Tiếng Việt.",
        "BanTin_DiaDiem": "Trường Chính trị tỉnh Mẫu.",
        "BanTin_DiaDiemDiaChi": "Số 1, đường Mẫu, phường Tân Phong, tỉnh Lai Châu.",
        "BanTin_DiaDiemDienThoai": "0213.3000001",
        "BanTin_DiaDiemFax": "0213.3000001",
        "CongVan_SoKyHieu": "999-CV/TCT",
        "CongVan_Ngay": "13/04/2026",
        "CongVan_SoLuong": "40 bản",
        "MangSet_SoLuong": "50 bản",
    }
    base.update(extra)
    return [{"name": n, "value": v} for n, v in base.items() if v is not None]


def _ui(fields: list[dict]) -> dict:
    return {(f["section"], f["name"]): f["value"] for f in fields}


CARD_TN = {"Cccd_HoTen": "TRẦN VĂN MẪU", "Cccd_SoDinhDanh": TN_ID, "Cccd_NgaySinh": "06/09/1979",
           "Cccd_NgayCap": "24/06/2021", "Cccd_NoiCap": "CỤC TRƯỞNG CỤC CẢNH SÁT QUẢN LÝ HÀNH CHÍNH VỀ TRẬT TỰ XÃ HỘI",
           "Cccd_NoiCuTru": {"tinh": "Lai Châu", "xa": "Phường Đoàn Kết", "chiTietDuoiXa": "Tổ 5"}}
CARD_NOP = {"Cccd_HoTen": "NGUYỄN THỊ NỘP", "Cccd_SoDinhDanh": NOP_ID, "Cccd_NgaySinh": "01/02/1990",
            "Cccd_NgayCap": "10/10/2024", "Cccd_NoiCap": "BỘ CÔNG AN",
            "Cccd_NoiCuTru": {"tinh": "Lai Châu", "xa": "Phường Tân Phong", "chiTietDuoiXa": "Tổ 9"}}


# ---------------------------------------------------------------- schema / engine


def test_nhan_lap_giua_cac_khoi_khong_gui_section_rong():
    """Engine fill-liz coi section rỗng là chứa trong MỌI section → nhãn lặp sẽ rơi vào ô ĐẦU TIÊN (người nộp /
    doanh nghiệp). Ô section rỗng phải có nhãn duy nhất trên cả trang."""
    labels: dict[str, set[str]] = {}
    for section, label, _comp, _after in UI_FIELDS:
        labels.setdefault(label.lower(), set()).add(section)
    for section, label, _comp, _after in UI_FIELDS:
        if section == S_DE:
            assert labels[label.lower()] == {S_DE}, label
    # Ô lặp của khối đề nghị gửi cụm "xuất bản" + ô mốc đứng trước.
    after = {(s, lb): a for s, lb, _c, a in UI_FIELDS}
    assert after[(S_DE_XB, "Cơ quan cấp")] == ("Cấp ngày",)
    assert after[(S_DE_XB, "Nơi cấp")] == ("Số CMND/Căn cước công dân (hoặc Hộ chiếu) số",)
    assert after[(S_DE_XB, "Địa chỉ")] == ("Địa điểm xuất bản bản tin",)


def test_khong_khai_o_cong_khoa_va_khoi_bien_lai():
    for section, label, _c, _a in UI_FIELDS:
        assert (section, label) not in {(S_NOP, "Tên người nộp / Tên đơn vị"), (S_NOP, "CMND/Hộ chiếu/MST Doanh nghiệp"),
                                         (S_NOP, "Địa chỉ hành chính"), (S_GQ, "Địa chỉ hành chính")}
        assert "biên lai" not in section.lower() and label not in ("Tên khách hàng/ Đơn vị", "MST/ Số CCCD")
    assert {"ToChuc_Ten", "NguoiTN_HoTen", "BanTin_SoLuong", "CongVan_SoLuong", "MangSet_SoLuong"} <= ALLOWED


# ---------------------------------------------------------------- process/mapper


def test_ho_so_mau_dien_to_chuc_nguoi_chiu_trach_nhiem_va_ban_tin():
    fields, warnings = mapper.enrich(_facts())
    ui = _ui(fields)

    # Người được giải quyết + doanh nghiệp = tổ chức đề nghị.
    assert ui[(S_GQ, "Tên người / Tên đơn vị được giải quyết")] == "Trường Chính trị tỉnh Mẫu"
    assert ui[(S_GQ, "Địa chỉ")] == "Số 1, đường Mẫu, Phường Tân Phong, Tỉnh Lai Châu"
    assert ui[(S_GQ, "Email")] == "truongmau@example.com"
    assert (S_GQ, "Số điện thoại") not in ui  # số máy bàn không qua kiểm tra số di động
    assert ui[(S_DN, "Tên tiếng việt")] == "Trường Chính trị tỉnh Mẫu"
    assert ui[(S_DN, "Cơ quan cấp")] == "Ban Thường vụ Tỉnh uỷ Mẫu"
    assert ui[(S_DN, "Đăng ký lần đầu")] == "08/06/2006"
    assert ui[(S_DN, "Điện thoại")] == ui[(S_DN, "Fax")] == "02133000001"
    assert ui[(S_DN, "Địa chỉ trụ sở - Tỉnh/TP")] == "Tỉnh Lai Châu"
    assert ui[(S_DN, "Địa chỉ trụ sở - Xã")] == "Phường Tân Phong"
    assert ui[(S_DN, "Địa chỉ chi tiết trụ sở")] == "Số 1, đường Mẫu"
    assert ui[(S_DN, "Tên người đại diện pháp luật")] == "Trần Văn Mẫu"
    assert ui[(S_DN, "Số CCCD người đại diện pháp luật")] == TN_ID
    assert ui[(S_DN, "Địa chỉ người đại diện pháp luật")] == "Bản Mẫu, Phường Tân Phong, Tỉnh Lai Châu"

    # Khối đề nghị (Tờ khai mục 1–10).
    assert ui[(S_DE, "Quyết định/Giấy phép thành lập/Giấy chứng nhận đăng ký doanh nghiệp/Các giấy tờ khác")] == \
        "Quyết định số 01-QĐ/TU"
    assert ui[(S_DE, "Cấp ngày")] == "08/06/2006"
    assert ui[(S_DE_XB, "Cơ quan cấp")] == "Ban Thường vụ Tỉnh uỷ Mẫu"
    assert ui[(S_DE, "Họ và tên người chịu trách nhiệm xuất bản bản tin")] == "Trần Văn Mẫu"
    assert ui[(S_DE, "Sinh ngày")] == "06/09/1979"
    assert ui[(S_DE, "Quốc tịch")] == "Việt Nam"
    assert ui[(S_DE, "Chức danh")] == "Hiệu trưởng Trường Chính trị tỉnh Mẫu"
    assert ui[(S_DE, "Số CMND/Căn cước công dân (hoặc Hộ chiếu) số")] == TN_ID
    assert ui[(S_DE_XB, "Nơi cấp")] == "Cục Cảnh sát Quản lý hành chính về trật tự xã hội, Bộ Công an"
    assert ui[(S_DE, "Địa chỉ liên lạc")] == "Số 1, đường Mẫu, tỉnh Lai Châu"
    assert ui[(S_DE, "Trình độ chuyên môn, nghiệp vụ")] == "Thạc sĩ"
    assert ui[(S_DE, "Tên gọi của bản tin")] == "Bản tin Thông tin mẫu"
    assert ui[(S_DE, "Mục đích xuất bản")] == "Cung cấp thông tin, phân tích các vấn đề lý luận."
    assert ui[(S_DE, "Đối tượng phục vụ")] == "Giảng viên, học viên trong nhà trường…"
    assert ui[(S_DE, "Số lượng")] == "40 bản"
    assert ui[(S_DE, "Địa điểm xuất bản bản tin")] == "Trường Chính trị tỉnh Mẫu"
    assert ui[(S_DE_XB, "Địa chỉ")] == "Số 1, đường Mẫu, phường Tân Phong, tỉnh Lai Châu"
    assert ui[(S_DE_XB, "Điện thoại")] == ui[(S_DE_XB, "Fax")] == "02133000001"
    after = {(f["section"], f["name"]): f.get("after") for f in fields}
    assert after[(S_DE_XB, "Nơi cấp")] == ["Số CMND/Căn cước công dân (hoặc Hộ chiếu) số"]

    # Không có CCCD người nộp → không điền khối người nộp, cảnh báo nhập tay.
    assert not any(f["section"] == S_NOP for f in fields)
    assert any("không có CCCD của người nộp" in w for w in warnings)
    assert any("999-CV/TCT" in w and "ĐIỀU CHỈNH" in w for w in warnings)
    assert any("Măng-sét ghi in 50 bản" in w for w in warnings)
    assert any("người đại diện pháp luật" in w for w in warnings)


def test_so_luong_theo_cong_van_dieu_chinh():
    ui = _ui(mapper.enrich(_facts(BanTin_SoLuong="50 bản", CongVan_SoLuong="40 bản", MangSet_SoLuong=None))[0])
    assert ui[(S_DE, "Số lượng")] == "40 bản"
    warnings = mapper.enrich(_facts(BanTin_SoLuong="50 bản", CongVan_SoLuong="40 bản"))[1]
    assert any("theo Công văn điều chỉnh (40 bản)" in w for w in warnings)
    ui = _ui(mapper.enrich(_facts(CongVan_SoLuong=None, CongVan_SoKyHieu=None))[0])
    assert ui[(S_DE, "Số lượng")] == "40 bản"


def test_the_cua_nguoi_chiu_trach_nhiem_khong_dien_khoi_nguoi_nop():
    fields, _ = mapper.enrich(_facts(**CARD_TN))
    ui = _ui(fields)
    assert not any(f["section"] == S_NOP for f in fields)
    # Thẻ là nguồn chuẩn cho người đại diện: địa chỉ theo nơi cư trú trên thẻ.
    assert ui[(S_DN, "Địa chỉ người đại diện pháp luật")] == "Tổ 5, Phường Đoàn Kết, Tỉnh Lai Châu"
    assert ui[(S_DE, "Sinh ngày")] == "06/09/1979"

    # Chủ tài khoản chính là người chịu trách nhiệm → thẻ điền cả khối người nộp.
    fields, _ = mapper.enrich(_facts(**CARD_TN), {"formContext": {"identityNumber": TN_ID}})
    assert _ui(fields)[(S_NOP, "Ngày cấp")] == "24/06/2021"


def test_the_cua_nguoi_khac_la_nguoi_nop():
    fields, warnings = mapper.enrich(_facts(**CARD_NOP))
    ui = _ui(fields)
    assert ui[(S_NOP, "Ngày sinh")] == "01/02/1990"
    assert ui[(S_NOP, "Ngày cấp")] == "10/10/2024"
    assert ui[(S_NOP, "Nơi cấp")] == "Bộ Công an"
    assert ui[(S_NOP, "Địa chỉ")] == "Tổ 9"
    # Không lấy thẻ người nộp làm người chịu trách nhiệm.
    assert ui[(S_DE, "Số CMND/Căn cước công dân (hoặc Hộ chiếu) số")] == TN_ID
    assert any("Số điện thoại (chỉ nhận số DI ĐỘNG)" in w for w in warnings)


def test_so_di_dong_moi_vao_khoi_nguoi_duoc_giai_quyet_va_thieu_dien_thoai_dia_diem_thi_canh_bao():
    ui = _ui(mapper.enrich(_facts(ToChuc_DienThoai="0912 345 678"))[0])
    assert ui[(S_GQ, "Số điện thoại")] == "0912345678"
    fields, warnings = mapper.enrich(_facts(BanTin_DiaDiemDienThoai=None, BanTin_DiaDiem="Nơi khác"))
    assert (S_DE_XB, "Điện thoại") not in _ui(fields)
    assert any("BẮT BUỘC" in w for w in warnings)
    # Địa điểm xuất bản là chính tổ chức → điện thoại / địa chỉ lấy của tổ chức.
    ui = _ui(mapper.enrich(_facts(BanTin_DiaDiemDienThoai=None, BanTin_DiaDiemDiaChi=None))[0])
    assert ui[(S_DE_XB, "Điện thoại")] == "02133000001"
    assert ui[(S_DE_XB, "Địa chỉ")] == "Số 1, đường Mẫu, Phường Tân Phong, Tỉnh Lai Châu"


def test_bu_tu_quyet_dinh_thanh_lap_khi_to_khai_thieu():
    ui = _ui(mapper.enrich(_facts(ToChuc_GiayToThanhLap=None, ToChuc_NgayCapGiayTo=None, ToChuc_CoQuanCap=None,
                                  Qd_CoQuanBanHanh="Ban Thường vụ Tỉnh uỷ Mẫu"))[0])
    assert ui[(S_DE, "Quyết định/Giấy phép thành lập/Giấy chứng nhận đăng ký doanh nghiệp/Các giấy tờ khác")] == \
        "Quyết định số 01-QĐ/TU"
    assert ui[(S_DE, "Cấp ngày")] == "08/06/2006"
    assert ui[(S_DE_XB, "Cơ quan cấp")] == "Ban Thường vụ Tỉnh uỷ Mẫu"


def test_prompt_tach_vai_to_chuc_nguoi_chiu_trach_nhiem_noi_in():
    assert "NƠI IN" in EXTRA_RULES and "NGƯỜI KÝ" in EXTRA_RULES and "NGUYÊN VĂN" in EXTRA_RULES


# ---------------------------------------------------------------- attach (đính nguyên tệp)

_TEXTS = {
    "4_To_khai.pdf": "TỈNH ỦY MẪU\nTỜ KHAI\nĐỀ NGHỊ CẤP GIẤY PHÉP XUẤT BẢN BẢN TIN\nKính gửi: Sở Văn hoá",
    "1Donxincap_signed.pdf": "ĐƠN XIN CẤP GIẤY PHÉP\nXUẤT BẢN BẢN TIN\n14. Văn bản kèm theo: Sơ yếu lý lịch, Quyết định",
    "1_Don_scan.pdf": "ĐƠN XIN CẤP GIẤY PHÉP XUẤT BẢN BẢN TIN\nKính gửi",
    "6Congvan_signed.pdf": "TRƯỜNG CHÍNH TRỊ\nSố 999-CV/TCT\nV/v điều chỉnh Giấy phép xuất bản Bản tin",
    "2Quyetdinh.pdf": "TỈNH UỶ MẪU\nSố: 01 - QĐ/TU\nQUYẾT ĐỊNH\nV/v thành lập Trường Chính trị tỉnh Mẫu",
    "3Soyeulylich.pdf": "SƠ YẾU LÝ LỊCH NGƯỜI CHỊU TRÁCH NHIỆM\nXUẤT BẢN BẢN TIN THÔNG TIN MẪU",
    "5Mangsat.pdf": "BẢN TIN\nTHÔNG TIN MẪU\nMỤC LỤC\nCHỊU TRÁCH NHIỆM XUẤT BẢN",
    "chi-tiet-thu-tuc-1.117094.pdf": "CHI TIẾT THỦ TỤC HÀNH CHÍNH\nTên thủ tục (Quảng Trị) Đăng ký đất đai",
}


def _files(names: list[str]) -> list[dict]:
    return [{"name": n, "type": "application/pdf",
             "dataUrl": "data:application/pdf;base64," + base64.b64encode(n.encode()).decode()} for n in names]


def _texts(names: list[str]) -> dict[int, str]:
    return {i: _TEXTS[n] for i, n in enumerate(names) if n in _TEXTS}


def test_bang_3_dong_dung_thu_tu_anh_xa():
    assert sorted(planner.SLOT_TEXTS) == [0, 1, 2]
    assert planner.SLOT_TEXTS[0].startswith("Tờ khai đề nghị cấp giấy phép xuất bản bản tin")
    assert planner.SLOT_TEXTS[1].startswith("Tài liệu chứng minh đáp ứng điều kiện")
    assert planner.SLOT_TEXTS[2].startswith("Mẫu trình bày tên gọi bản tin")


def test_ho_so_mau_dinh_chung_theo_anh_xa_va_bo_trang_thu_tuc_khac():
    names = list(_TEXTS)
    attachments, warnings, classified = planner.build_plan_items(_files(names), _texts(names))
    rows = {}
    for item in attachments:
        rows.setdefault(item["slotIndex"], []).append(item["fileName"])
    assert rows == {
        0: ["4_To_khai.pdf", "1Donxincap_signed.pdf", "1_Don_scan.pdf", "6Congvan_signed.pdf"],
        1: ["2Quyetdinh.pdf", "3Soyeulylich.pdf"],
        2: ["5Mangsat.pdf"],
    }
    assert all(i["target"] == "fixed-slot" and not i["slotKey"].startswith("slot") for i in attachments)
    # Hai bản đơn cùng tên giấy → đánh số.
    assert [i["documentName"] for i in attachments if i["detectedType"] == "don_xin_cap"] == [
        "Đơn xin cấp giấy phép xuất bản bản tin", "Đơn xin cấp giấy phép xuất bản bản tin 2"]
    assert all(len(i["documentName"]) <= 45 for i in attachments)
    assert any("chi-tiet-thu-tuc-1.117094.pdf" in w and "Không đính" in w for w in warnings)
    assert not any("Thiếu" in w for w in warnings)
    assert {c["source"] for c in classified} == {"ocr"}
    AttachmentPlanResp.model_validate({"attachments": attachments})


def test_llm_truoc_giay_la_vao_dong_2_kem_tieu_de():
    names = ["4_To_khai.pdf", "x.pdf", "5Mangsat.pdf"]
    llm = {0: ("to_khai", ["so_yeu_ly_lich"]), 1: ("other", []), 2: ("mang_set", [])}
    attachments, warnings, _ = planner.build_plan_items(_files(names), _texts(names), llm, {1: "Bản dịch tên gọi"})
    by_row = [(i["fileName"], i["slotIndex"], i["documentName"]) for i in attachments]
    assert ("x.pdf", 1, "Bản dịch tên gọi") in by_row
    # Tệp tờ khai gộp cả sơ yếu lý lịch nhưng dòng 2 đã có tệp → không đính thêm.
    assert sum(1 for f, *_ in by_row if f == "4_To_khai.pdf") == 1
    assert any("KHÔNG có dòng \"Giấy tờ khác\"" in w for w in warnings)


def test_tep_gop_phu_dong_con_trong_va_canh_bao_thieu_dong():
    names = ["4_To_khai.pdf"]
    attachments, warnings, _ = planner.build_plan_items(_files(names), _texts(names), {0: ("to_khai", ["quyet_dinh_thanh_lap"])})
    assert [(i["slotIndex"], i["detectedType"]) for i in attachments] == [(0, "to_khai"), (1, "quyet_dinh_thanh_lap")]
    assert any("dòng 3" in w and "măng-sét" in w for w in warnings)
    assert not any("dòng 2" in w and "Thiếu" in w for w in warnings)


def test_ocr_rong_doan_theo_ten_tep_va_tep_trung_noi_dung():
    names = ["4_To_khai_de_nghi_cap_giay_phep_1.pdf", "5MangsatBantin_signed_77.pdf",
             "3Soyeulylich_signed_62.pdf", "chi-tiet-thu-tuc-1.117094-1.pdf"]
    attachments, warnings, classified = planner.build_plan_items(_files(names), {})
    assert [(i["fileName"], i["slotIndex"]) for i in attachments] == [
        ("4_To_khai_de_nghi_cap_giay_phep_1.pdf", 0), ("5MangsatBantin_signed_77.pdf", 2),
        ("3Soyeulylich_signed_62.pdf", 1)]
    assert {c["source"] for c in classified} == {"filename"}

    twice = _files(["4_To_khai.pdf"]) * 2
    attachments, warnings, _ = planner.build_plan_items(twice, {0: _TEXTS["4_To_khai.pdf"]})
    assert len(attachments) == 1 and any("trùng nội dung" in w for w in warnings)


def test_khong_doc_duoc_gi_van_dinh_vao_dong_2():
    attachments, _, classified = planner.build_plan_items(_files(["abc.pdf"]), {})
    assert [(i["slotIndex"], i["documentName"]) for i in attachments] == [(1, "abc")]
    assert classified[0]["source"] == "default"


# ---------------------------------------------------------------- registry + trợ lý


def test_registry_va_ke_khai_links_cung_key():
    procedure = get_procedure(KEY)
    assert procedure["detect"]["urlIncludes"] == ["matthc=1.009374"]
    assert procedure["hasAttachmentStep"] is True and procedure["supportsSplitDocuments"] is True
    assert callable(get_pipeline(KEY)) and callable(get_attach_pipeline(KEY))
    link = next(item for item in KE_KHAI_LINKS if item["key"] == KEY)
    assert link["code"] == "1.009374" and link["selectSo"] is True and link["needsAgencySelect"] is True


def test_tro_ly_cung_key_va_dung_pipeline_loi():
    from app.channels.handfree import procedure_registry as handfree
    from app.channels.handfree.chat.procedure_picker.prompt import PROCEDURE_HINTS
    from app.channels.handfree.chat.script_mong import PROCEDURE_HMONG

    procedure = handfree.get_procedure(KEY)
    assert "provinceOnly" not in procedure  # mặc định toàn quốc
    assert handfree._HOAN_THIEN_THEO_TINH[KEY] is handfree._TAT_CA
    assert procedure["agencyDeptLabel"] == "Sở Văn hóa, Thể thao và Du lịch"
    assert procedure["supportsSplitDocuments"] is True
    assert procedure["keKhaiUrl"] == next(item["url"] for item in KE_KHAI_LINKS if item["key"] == KEY)
    assert procedure["detect"]["urlIncludes"][1] in procedure["keKhaiUrl"]
    assert handfree.get_pipeline(KEY) is get_pipeline(KEY)
    assert handfree.get_attach_pipeline(KEY) is get_attach_pipeline(KEY)
    assert PROCEDURE_HMONG[KEY] and PROCEDURE_HINTS[KEY]
