"""Liên thông khai tử (1.006714): mapper sang formcontrolname của cổng liên thông + đính kèm bước 04.

Kỳ vọng lấy theo mapping BA "126_Liên thông khai tử- Quảng ngãi". Dữ liệu dưới đây là hồ sơ GIẢ,
không dùng dữ liệu công dân trong bộ mẫu của BA.
"""

import json

from app.pipelines.khai_tu_lien_thong import attach as lien_thong_attach
from app.pipelines.khai_tu_lien_thong import process as lien_thong_process
from app.pipelines.khai_tu_lien_thong.attach.dinh_kem_khong_tach import planner
from app.pipelines.khai_tu_lien_thong.process import mapper
from app.pipelines.khai_tu_lien_thong.process.schema import UI_COMP_BY_NAME
from app.process.schemas import FileItem
from app.procedures.ke_khai_links import KE_KHAI_LINKS
from app.procedures.registry import get_attach_pipeline, get_pipeline, get_procedure

KEY = "khai-tu-lien-thong"

_DOSSIER = {
    "NguoiYeuCau_HoTen": "Trần Thị Mai",
    "NguoiYeuCau_SoDinhDanh": "001190000001",
    "NguoiYeuCau_NgayCap": "10/05/2021",
    "NguoiYeuCau_NoiCap": "Cục Cảnh sát quản lý hành chính về trật tự xã hội",
    "NguoiYeuCau_NoiCuTru": {"tinh": "Quảng Ngãi", "xa": "Nghĩa Lộ", "diaChi": "Tổ 1"},
    "ToKhai_QuanHeNguoiYeuCau": "Mẹ",
    # Ảnh thẻ CCCD của chính người yêu cầu — BA dòng 3-4 lấy ngày sinh + giới tính từ đây.
    "Cccd_HoTen": "Trần Thị Mai",
    "Cccd_SoDinhDanh": "001190000001",
    "Cccd_NgaySinh": "24/04/1994",
    "Cccd_GioiTinh": "Nữ",
    "Cccd_NgayCap": "10/05/2021",
    "Cccd_NoiCap": "Cục Cảnh sát quản lý hành chính về trật tự xã hội",
    "NguoiMat_HoTen": "Lê Văn An",
    "NguoiMat_NgaySinh": "07/03/2019",
    "NguoiMat_GioiTinh": "Nam",
    "NguoiMat_DanToc": "kinh",
    "NguoiMat_QuocTich": "Việt Nam",
    "NguoiMat_SoDinhDanh": "001219000002",
    "NguoiMat_NgayCapGiayTo": "06/11/2024",
    "NguoiMat_NoiCapGiayTo": "Bộ Công an",
    "NguoiMat_NoiCuTruCuoiCung": {"tinh": "Tỉnh Quảng Ngãi", "xa": "Phường Nghĩa Lộ", "diaChi": "Tổ 1"},
    "NguoiMat_NgayMat": "01/08/2026",
    "NguoiMat_GioMat": "18:15",
    "NguoiMat_NguyenNhanMat": "Bị bệnh",
    "NguoiMat_NoiChet": {"tinh": "Quảng Ngãi", "xa": "Sơn Hạ", "diaChi": "Thôn 2"},
    "Gbt_So": "01",
    "Gbt_CoQuanCap": "UBND xã Sơn Hạ",
    "Gbt_NgayCap": "11/08/2026",
    "CopyRequest_WantsCopy": "Có",
    "CopyRequest_Quantity": "3",
}
_NOTICE_OCR = "ỦY BAN NHÂN DÂN\nXÃ SƠN HẠ\nSố: 01/UBND-GBT\nGIẤY BÁO TỬ\nHọ tên người chết: Lê Văn An"


def _enrich(values: dict, options: dict | None = None, ocr_text: str = "") -> list[dict]:
    return mapper.enrich([{"name": k, "value": v} for k, v in values.items()], options, ocr_text=ocr_text)


def _by_name(rows: list[dict]) -> dict:
    return {row["name"]: row for row in rows}


def test_khai_tu_lien_thong_registered_with_own_pipelines():
    procedure = get_procedure(KEY)
    assert procedure["mode"] == "agent"
    assert procedure["hasAttachmentStep"] is True
    assert "CHƯA hỗ trợ" not in procedure["uploadHint"]
    assert get_pipeline(KEY) is lien_thong_process.run
    assert get_attach_pipeline(KEY) is lien_thong_attach.plan
    # "khai-tu" giờ chạy biểu mẫu SurveyJS của Cổng DVC quốc gia mới (package riêng), không dùng chung liên thông.
    assert get_pipeline("khai-tu") is not lien_thong_process.run


def test_khai_tu_lien_thong_ke_khai_link_matches_detect_url():
    link = next(item for item in KE_KHAI_LINKS if item["key"] == KEY)
    assert link["code"] == "1.006714"
    assert get_procedure(KEY)["detect"]["urlIncludes"][0] in link["url"]


def test_mapper_fills_deceased_block_with_portal_field_names():
    rows = _by_name(_enrich(_DOSSIER, {}, _NOTICE_OCR))
    values = {name: row["value"] for name, row in rows.items()}

    assert (values["NdktHo"], values["NdktChuDem"], values["NdktTen"]) == ("LÊ", "VĂN", "AN")
    assert values["NdktNgaySinh"] == "07/03/2019"
    assert values["NdktGioiTinh"] == "Nam"
    assert values["NdktSoGiayto"] == "001219000002"
    assert values["NdktNgayCapGiayTo"] == "06/11/2024"
    assert values["NdktNoiCapGiayTo"] == "Bộ Công an"
    assert values["NdktMaQuoctich"] == "Việt Nam"
    assert values["NdktMaDantoc"] == "Kinh"
    assert values["NctccDiaChi"] == {"tinh": "Quảng Ngãi", "xa": "Nghĩa Lộ", "diaChi": "Tổ 1"}
    assert rows["NctccLoaiCutru"]["default"] is True
    # BA dòng 31 đòi cả giờ phút → extension chọn định dạng "Ngày/Tháng/Năm giờ:phút".
    assert values["NctccNgayChet"] == "01/08/2026 18:15"
    assert values["NoichetDiachi"] == {"tinh": "Quảng Ngãi", "xa": "Sơn Hạ", "diaChi": "Thôn 2"}
    assert values["NguyenNhanChet"] == "Bị bệnh"
    assert values["GbtLoaiGiayto"] == "Giấy báo tử"
    assert values["GbtSogiayto"] == "01/UBND-GBT"


def test_mapper_dan_toc_dung_chu_option_cong_lien_thong():
    # Cổng liên thông ghi "Bru Vân Kiều" (không gạch); nhãn chuẩn "Bru - Vân Kiều" gõ lọc ra rỗng.
    values = {row["name"]: row["value"] for row in _enrich({**_DOSSIER, "NguoiMat_DanToc": "Bru Vân Kiều"}, {})}
    assert values["NdktMaDantoc"] == "Bru Vân Kiều"
    assert values["GbtNgaycap"] == "11/08/2026"
    assert values["GbtNoicap"] == "UBND xã Sơn Hạ"
    assert values["CapBanSao"] == "1"
    assert values["BanSaoSoluong"] == "3"


def test_mapper_emits_only_fields_ba_says_to_fill():
    """BA: dòng có nguồn giấy tờ (hoặc có giá trị mặc định) thì điền; "Tự nhập" / "Không có trong
    giấy tờ đã cung cấp" thì để cán bộ tự làm."""
    rows = _enrich(_DOSSIER, {}, _NOTICE_OCR)
    names = [row["name"] for row in rows]

    def comp_hop_le(row):
        khai = UI_COMP_BY_NAME[row["name"]]
        return row["comp"] in khai if isinstance(khai, tuple) else row["comp"] == khai

    assert all(comp_hop_le(row) for row in rows)
    # Nhánh "Hưởng theo luật BHXH" BA đã bỏ khỏi phạm vi 2026-09-14.
    # (IsCqtc không thuộc nhánh này: đó là radio "Người hoặc tổ chức nhận mai táng" của khối người nhận.)
    bhxh = ("IsChungTuBhxh", "NdktMasobhxh", "Cqmtp", "LoaiTroCap", "Bhxh", "MtpTien")
    # Riêng khối người nhận mai táng của nhánh này được điền (req_5c48e71524b7).
    assert not [n for n in names if n.startswith(bhxh) and not n.startswith("BhxhNhantrocap")]
    khong_dien = {
        "NycSdt", "NycEmail",                                    # BA: Tự nhập
        "NoichetIsNoiCuTruCuoiCung", "GbtIsKhongCap",            # BA: Tự chọn, mẫu "Không tick"
        "XoaChuhoIsNguoiDuocKhaiTu", "XoaChuhoIsNyc",            # chủ hộ là dữ kiện hộ khẩu
        "NnmtpSdt", "NnmtpQqDiaChi", "MtpTienHinhthuc",
        "DtBtxh", "LdtbxhThoigianMaitang", "BtxhNmtDiaChi",      # cần chứng từ mai táng
        "NccDoiTuong", "NccQdinhSo", "NccQdinhNgay", "NccQdinhDonvi", "NccTyleThuongtat", "NccQqDiaChi",
    }
    assert not (set(names) & khong_dien)
    # Radio bản sao phải đi trước ô số lượng để Angular kịp hiện ô.
    assert names.index("CapBanSao") < names.index("BanSaoSoluong")


def test_requester_block_is_never_overwritten():
    """Cổng đã đổ khối người yêu cầu từ tài khoản đăng nhập (CSDL dân cư): chính xác hơn OCR và có
    thể lệch dấu so với giấy tờ (mẫu BA: tờ khai "Thủy" ↔ giấy báo tử "Thùy"). Chỉ chọn quan hệ."""
    names = [row["name"] for row in _enrich(_DOSSIER, {}, _NOTICE_OCR)]
    assert [n for n in names if n.startswith("Nyc")] == ["NycQuanHe"]


def test_household_head_uses_requester_from_documents_and_infers_relation():
    """BA dòng 47-49. Hai ô đầu lấy người yêu cầu THEO GIẤY TỜ, không sao từ khối người yêu cầu trên trang (tài khoản
    VNeID đăng nhập, thường là cán bộ — req_17b22f29e11d); quan hệ suy ngược từ tờ khai."""
    rows = _by_name(_enrich(_DOSSIER, {"formContext": {"applicantFullname": "Cán Bộ Xã", "applicantIdentityNumber": "001099000099"}}))
    assert rows["XoaChuhoHoten"]["comp"] == "text" and rows["XoaChuhoHoten"]["value"] == "TRẦN THỊ MAI"
    assert rows["XoaChuhoGiayto"]["comp"] == "text" and rows["XoaChuhoGiayto"]["value"] == "001190000001"
    # Tờ khai: mẹ khai cho con → người được khai tử là "Con" của chủ hộ.
    assert rows["XoaChuhoQuanhe"]["value"] == "Con"
    assert all(rows[ten]["default"] is True for ten in ("XoaChuhoHoten", "XoaChuhoGiayto", "XoaChuhoQuanhe"))


def test_household_head_falls_back_to_burial_declaration_and_never_copies_portal_block():
    """Không có người yêu cầu trên giấy tờ: lấy người đứng ra mai táng trên tờ khai mai táng, quan hệ của chính người
    đó; không có gì thì để trống, KHÔNG sao từ ô người yêu cầu của cổng."""
    khong_nguoi_yeu_cau = {k: v for k, v in _DOSSIER.items() if not k.startswith(("NguoiYeuCau_", "Cccd_", "ToKhai_"))}
    rows = _by_name(_enrich(khong_nguoi_yeu_cau, {}, _MTP_OCR))
    assert rows["XoaChuhoHoten"]["value"] == "PHẠM VĂN BÌNH"
    assert rows["XoaChuhoGiayto"]["value"] == "045070000003"
    # "Con đẻ" khai cho người chết là Nam → người được khai tử là "Cha" của chủ hộ.
    assert rows["XoaChuhoQuanhe"]["value"] == "Cha"

    rows = _by_name(_enrich(khong_nguoi_yeu_cau, {"formContext": {"applicantFullname": "Cán Bộ Xã"}}, _NOTICE_OCR))
    assert not {"XoaChuhoHoten", "XoaChuhoGiayto", "XoaChuhoQuanhe"} & set(rows)
    assert not [row for row in rows.values() if row["comp"] == "sao-tu-o"]


_RECIPIENT_FIELDS = {
    "CanhanTen": "BhxhNhantrocapHoten", "CanhanNgaysinh": "BhxhNhantrocapNgaysinh",
    "CanhanGioiTinh": "BhxhNhantrocapGioitinh", "CanhanSoGiayto": "BhxhNhantrocapGiayto",
    "CanhanNgaycapGiayto": "BhxhNhantrocapNgaycapGiayto", "CanhanNoicapGiayto": "BhxhNhantrocapNoicapGiayto",
    "CanhanLoaiCutru": "BhxhNhantrocapLoaicutru", "CanhanDiaChi": "BhxhNhantrocapDiachi",
    "NnmtpQuanheNguoichet": "BhxhNhantrocapQuanhe",
}

# Tờ khai đề nghị hỗ trợ chi phí mai táng (Mẫu 04) + CCCD của người đứng ra mai táng. Dữ liệu GIẢ.
_MTP_OCR = (
    "TỜ KHAI ĐỀ NGHỊ HỖ TRỢ CHI PHÍ MAI TÁNG\n"
    "I. THÔNG TIN NGƯỜI CHẾT ĐƯỢC MAI TÁNG (Nếu có)\n1. Họ và tên (Viết chữ in hoa): LÊ VĂN AN\n"
    "2. Hộ khẩu thường trú: ....\n"
    "II. THÔNG TIN CƠ QUAN, TỔ CHỨC, HỘ GIA ĐÌNH, CÁ NHÂN ĐỨNG RA MAI TÁNG CHO NGƯỜI CHẾT.\n"
    "1. Trường hợp cơ quan, tổ chức đứng ra mai táng\na) Tên cơ quan, tổ chức: ....\n- Địa chỉ: ....\n"
    "b) Họ và tên người đại diện cơ quan: ....\n- Chức vụ: ....\n"
    "2. Trường hợp hộ gia đình, cá nhân đứng ra mai táng\n"
    "a) Họ và tên (Chủ hộ hoặc người đại diện): Phạm Văn Bình\n"
    "Ngày/tháng/năm sinh: 5/3/1970\n"
    "Giấy CMND số: 045070000003 cấp ngày 25/06/2021 Nơi cấp Cục Cảnh sát quản lý hành chính về trật tự xã hội\n"
    "b) Hộ khẩu thường trú: thôn Phương Hải, Xã Hải Ba, Huyện Hải Lăng, Tỉnh Quảng Trị\nNơi ở: ....\n"
    "c) Quan hệ với người chết: Con đẻ\n"
    "Tôi xin cam đoan những lời khai trên là đúng.\n"
    "===== cccd.pdf =====\nCĂN CƯỚC CÔNG DÂN\nCitizen Identity Card\nSố / No.: 045070000003\n"
    "Họ và tên / Full name:\nPHẠM VĂN BÌNH\nNgày sinh / Date of birth: 05/03/1970\n"
    "Giới tính / Sex: Nam Quốc tịch / Nationality: Việt Nam\n"
)


def test_burial_recipient_is_filled_from_burial_declaration_not_ticked():
    """req_5c48e71524b7: tick "Là người yêu cầu" thì cổng chép người đăng nhập VNeID (cán bộ), không phải người đứng
    ra mai táng. Bỏ tick, điền thẳng danh tính theo tờ khai mai táng; giới tính tờ khai không ghi → lấy trên CCCD
    đúng số. Gửi cho cả hai nhánh (LĐTBXH / chuyển BHXH), extension bỏ qua bộ của nhánh không có trên trang."""
    ordered = _enrich(_DOSSIER, {}, _MTP_OCR)
    rows = _by_name(ordered)
    names = [row["name"] for row in ordered]

    assert rows["IsCqtc"]["comp"] == "radio" and rows["IsCqtc"]["value"] == "Cá nhân"
    for tick in ("CanhanIsNyc", "BhxhNhantrocapIsNyc"):
        assert rows[tick]["comp"] == "checkbox" and rows[tick]["value"] is False
    expected = {
        "CanhanTen": "PHẠM VĂN BÌNH", "CanhanNgaysinh": "05/03/1970", "CanhanGioiTinh": "Nam",
        "CanhanSoGiayto": "045070000003", "CanhanNgaycapGiayto": "25/06/2021",
        "CanhanNoicapGiayto": "Cục Cảnh sát quản lý hành chính về trật tự xã hội", "CanhanLoaiCutru": "Thường trú",
        # Xã cũ Hải Ba → Xã Vĩnh Định (bảng đổi tên xã); không lấy người yêu cầu "Trần Thị Mai" của tờ khai khai tử.
        "CanhanDiaChi": {"tinh": "Quảng Trị", "xa": "Vĩnh Định", "diaChi": "thôn Phương Hải"},
        "NnmtpQuanheNguoichet": "Con đẻ",
    }
    for ldtbxh, bhxh in _RECIPIENT_FIELDS.items():
        assert rows[ldtbxh]["value"] == expected[ldtbxh], ldtbxh
        assert rows[bhxh]["value"] == expected[ldtbxh], bhxh
        # Đọc từ tờ khai → không tô vàng.
        assert not rows[ldtbxh].get("default") and not rows[bhxh].get("default")
    assert not rows["IsCqtc"].get("default")
    # Radio trước, bỏ tick trước khi điền ô của chính nhánh đó.
    assert names.index("IsCqtc") < names.index("CanhanIsNyc") < names.index("CanhanTen")
    assert names.index("BhxhNhantrocapIsNyc") < names.index("BhxhNhantrocapHoten")
    assert rows["NnmtpQqMaQuocgia"]["value"] == "Việt Nam"
    assert rows["NccQqMaQuocgia"]["value"] == "Việt Nam"


def test_burial_recipient_without_burial_declaration_falls_back_to_requester_in_yellow():
    """Không có tờ khai mai táng: tạm lấy người yêu cầu trên giấy tờ (tờ khai khai tử + thẻ của chính người đó) và
    tô vàng để cán bộ rà; vẫn không tick."""
    rows = _by_name(_enrich(_DOSSIER, {}, _NOTICE_OCR))
    assert rows["CanhanIsNyc"]["value"] is False and rows["BhxhNhantrocapIsNyc"]["value"] is False
    assert rows["CanhanTen"]["value"] == "TRẦN THỊ MAI" and rows["CanhanTen"]["default"] is True
    assert rows["BhxhNhantrocapNgaysinh"]["value"] == "24/04/1994"
    assert rows["BhxhNhantrocapGioitinh"]["value"] == "Nữ"
    assert rows["BhxhNhantrocapGiayto"]["value"] == "001190000001"
    assert rows["BhxhNhantrocapDiachi"]["value"] == {"tinh": "Quảng Ngãi", "xa": "Nghĩa Lộ", "diaChi": "Tổ 1"}
    assert rows["NnmtpQuanheNguoichet"]["value"] == "Mẹ" and rows["NnmtpQuanheNguoichet"]["default"] is True
    assert rows["IsCqtc"]["value"] == "Cá nhân" and rows["IsCqtc"]["default"] is True


def test_burial_declaration_parsing_helpers():
    nguoi = mapper._to_khai_mai_tang(_MTP_OCR)
    assert nguoi["ho_ten"] == "Phạm Văn Bình" and nguoi["so"] == "045070000003"
    assert nguoi["thuong_tru"] == "thôn Phương Hải, Xã Hải Ba, Huyện Hải Lăng, Tỉnh Quảng Trị"
    # Dòng "Giấy CMND số" của tờ khai không phải thẻ; chỉ nhận số in dưới tiêu đề thẻ.
    assert mapper._the_cccd(_MTP_OCR, "045070000003") == {"gioi_tinh": "Nam", "ngay_sinh": "05/03/1970"}
    assert mapper._the_cccd(_MTP_OCR.split("=====")[0], "045070000003") == {}
    assert mapper._tach_dia_chi("Tổ 1, Phường Nghĩa Lộ, Tỉnh Quảng Ngãi") == {
        "tinh": "Tỉnh Quảng Ngãi", "xa": "Phường Nghĩa Lộ", "diaChi": "Tổ 1"}
    assert mapper._tach_dia_chi("Thôn Phương Hải, Hải Ba, Hải Lăng, Quảng Trị")["xa"] == "Hải Ba"
    assert mapper._tach_dia_chi("Hải Ba, Quảng Trị") == {"tinh": "Quảng Trị", "xa": "Hải Ba"}
    assert mapper._tach_dia_chi("Quảng Trị") is None


def test_burial_by_organization_selects_organization_and_skips_individual_block():
    """Tờ khai mai táng (Mẫu 04) ghi tên cơ quan / tổ chức đứng ra mai táng → chọn "Cơ quan tổ chức"."""
    khong_to_chuc = "1. Trường hợp cơ quan, tổ chức đứng ra mai táng\na) Tên cơ quan, tổ chức: ....\n- Địa chỉ: ...."
    assert _by_name(_enrich(_DOSSIER, {}, khong_to_chuc))["IsCqtc"]["value"] == "Cá nhân"

    co_to_chuc = "1. Trường hợp cơ quan, tổ chức đứng ra mai táng\na) Tên cơ quan, tổ chức: Hội Chữ thập đỏ xã A\n"
    rows = _by_name(_enrich(_DOSSIER, {}, co_to_chuc))
    assert rows["IsCqtc"]["value"] == "Cơ quan tổ chức" and rows["IsCqtc"]["default"] is True
    assert not [n for n in rows if n.startswith(("Canhan", "BhxhNhantrocap", "Nnmtp"))]


_ROLE_CONTEXT = (
    "<phan_vai_da_xac_dinh>\n"
    "<nguoi_yeu_cau>\nHọ tên: HỒ VĂN BÌNH\nSố CCCD/CMND: 045058000001\n</nguoi_yeu_cau>\n"
    "<nguoi_mat>\nHọ tên: TRẦN THỊ CÚC\nSố CCCD/CMND: 045125000002\n</nguoi_mat>\n"
    "<giay_to_khong_thuoc_hai_vai>\nKhông có\n</giay_to_khong_thuoc_hai_vai>\n"
    "</phan_vai_da_xac_dinh>"
)


def test_deceased_card_in_cccd_block_keeps_residence_for_deceased():
    """req_75ad2459f950: agent ghi thẻ người mất vào cả Cccd_* lẫn NguoiMat_*, tờ khai mai táng để trống hộ khẩu.

    Bước sanitize bỏ khối Cccd_* (trùng số người mất) nhưng phải trao lại nơi thường trú trên thẻ cho người mất,
    không thì biểu mẫu trống tỉnh/xã nơi cư trú cuối cùng. Xã cũ Hải Ba (Hải Lăng) → Xã Vĩnh Định (NQ 1281/NQ-UBTVQH15
    nhập vào Hải Bình, Hải Bình vào Vĩnh Định từ 01/7/2025).
    """
    from app.pipelines.khai_tu.process import reason

    fields = [
        {"name": "NguoiYeuCau_HoTen", "value": "HỒ VĂN BÌNH"},
        {"name": "NguoiYeuCau_SoDinhDanh", "value": "045058000001"},
        {"name": "Cccd_HoTen", "value": "TRẦN THỊ CÚC"},
        {"name": "Cccd_SoDinhDanh", "value": "045125000002"},
        {"name": "Cccd_NgayCap", "value": "25/06/2021"},
        {"name": "Cccd_NoiCuTru", "value": {"tinh": "Quảng Trị", "xa": "Hải Ba", "diaChi": "Thôn Phương Hải"}},
        {"name": "NguoiMat_HoTen", "value": "TRẦN THỊ CÚC"},
        {"name": "NguoiMat_SoDinhDanh", "value": "045125000002"},
        {"name": "NguoiMat_NgayCapGiayTo", "value": "26/06/2021"},
        {"name": "NguoiMat_NgayMat", "value": "24/11/2026"},
        {"name": "ToKhai_QuanHeNguoiYeuCau", "value": "Con đẻ"},
    ]
    kept = {row["name"]: row["value"] for row in reason.sanitize_identity_fields(fields, _ROLE_CONTEXT)}

    assert not [name for name in kept if name.startswith("Cccd_")]
    assert kept["NguoiMat_NoiCuTruCuoiCung"]["xa"] == "Hải Ba"
    # Ô người mất đã có thì giữ nguyên, thẻ chỉ bù ô trống.
    assert kept["NguoiMat_NgayCapGiayTo"] == "26/06/2021"

    rows = _by_name(mapper.enrich([{"name": k, "value": v} for k, v in kept.items()], {}))
    assert rows["NctccDiaChi"]["value"] == {"tinh": "Quảng Trị", "xa": "Vĩnh Định", "diaChi": "Thôn Phương Hải"}


def test_requester_card_is_still_dropped_without_handover():
    """Khối Cccd_* lệch mỏ neo người yêu cầu nhưng KHÔNG phải thẻ người mất: bỏ như cũ, không trao cho người mất."""
    from app.pipelines.khai_tu.process import reason

    fields = [
        {"name": "Cccd_SoDinhDanh", "value": "045099000009"},
        {"name": "Cccd_NoiCuTru", "value": {"tinh": "Quảng Trị", "xa": "Đông Hà"}},
        {"name": "NguoiMat_SoDinhDanh", "value": "045125000002"},
    ]
    kept = {row["name"] for row in reason.sanitize_identity_fields(fields, _ROLE_CONTEXT)}
    assert kept == {"NguoiMat_SoDinhDanh"}


def test_inverse_relation_uses_portal_catalog_labels():
    """Nhãn phải nằm trong danh mục của cổng; không chắc thì bỏ trống chứ không đoán."""
    assert mapper._quan_he_nguoc("Mẹ", "Nam") == "Con"
    assert mapper._quan_he_nguoc("Cha đẻ", "Nữ") == "Con"
    assert mapper._quan_he_nguoc("Vợ", "") == "Chồng"
    assert mapper._quan_he_nguoc("Chồng", "") == "Vợ"
    assert mapper._quan_he_nguoc("Con", "Nam") == "Cha"
    assert mapper._quan_he_nguoc("Con", "Nữ") == "Mẹ"
    assert mapper._quan_he_nguoc("Cháu", "Nam") == "Ông"
    assert mapper._quan_he_nguoc("Anh", "") == "Em"
    assert mapper._quan_he_nguoc("Em", "Nữ") == "Chị"
    # Thiếu giới tính người chết ở nhóm cần giới tính, hoặc quan hệ lạ → bỏ trống.
    assert mapper._quan_he_nguoc("Con", "") == ""
    assert mapper._quan_he_nguoc("Bạn", "Nam") == ""
    assert mapper._quan_he_nguoc("", "Nam") == ""


def test_death_notice_number_recovers_full_serial_from_ocr():
    assert mapper._death_notice_number("01", "Số: 01/UBND-GBT") == "01/UBND-GBT"
    assert mapper._death_notice_number("1", "SỐ 01 / UBND-GBT.") == "01/UBND-GBT"
    assert mapper._death_notice_number("01", "Số: 01/TLKT-BS") == "01"
    assert mapper._death_notice_number("5", "Số: 12/UBND-GBT") == "5"
    assert mapper._death_notice_number("07/GBT", "Số: 07/UBND-GBT") == "07/GBT"


def _file(name: str) -> FileItem:
    return FileItem(name=name, type="application/pdf", dataUrl="data:application/pdf;base64,AAA", role="doc")


_DECLARATION_OCR = (
    "CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM\nTỜ KHAI ĐĂNG KÝ KHAI TỬ\n"
    "Số Giấy báo tử/Giấy tờ thay thế Giấy báo tử: ..."
)
_IDENTITY_OCR = "CĂN CƯỚC CÔNG DÂN\nSố / No.: 001190000001\nHọ và tên / Full name: TRẦN THỊ MAI"


def _fake_ocr(texts: list[str]):
    async def fake_ocr_per_file(files):
        assert len(files) == len(texts)
        return [{"name": f["name"], "text": text} for f, text in zip(files, texts)]
    return fake_ocr_per_file


def _fake_chat(documents, calls: list | None = None):
    async def fake_chat(messages, **_kwargs):
        if calls is not None:
            calls.append(messages)
        return json.dumps({"documents": documents})
    return fake_chat


async def test_attach_puts_notice_then_declaration_on_row_1_and_names_card_by_owner(monkeypatch):
    monkeypatch.setattr(planner.ocr, "ocr_per_file", _fake_ocr([_DECLARATION_OCR, _IDENTITY_OCR, _NOTICE_OCR]))
    monkeypatch.setattr(planner.client, "chat", _fake_chat([
        {"index": 0, "docType": "paper_declaration", "documentName": "Tờ khai đăng ký khai tử"},
        {"index": 1, "docType": "identity", "chuThe": "TRẦN THỊ MAI", "matThe": "truoc"},
        {"index": 2, "docType": "death_notice", "documentName": "Giấy báo tử"},
    ]))

    result = await planner.plan([_file("image.pdf"), _file("image.pdf"), _file("image.pdf")], {}, {})

    assert [item["fileIndex"] for item in result["attachments"]] == [2, 0, 1]
    assert {item["slotIndex"] for item in result["attachments"]} == {0}
    assert all(item["repeatUpload"] and item["target"] == "fixed-slot" for item in result["attachments"])
    assert [item["documentName"] for item in result["attachments"]] == [
        "Giấy báo tử", "Tờ khai đăng ký khai tử", "Căn cước công dân Mai mặt trước",
    ]
    assert len(result["errors"]) == 1 and "đính chung dòng" in result["errors"][0]
    assert [row["source"] for row in result["extracted"]["classified"]] == ["llm", "llm", "llm"]


async def test_attach_llm_loi_thi_tieu_de_chuan_la_luoi_du_phong(monkeypatch):
    async def fail_chat(*_args, **_kwargs):
        raise RuntimeError("llm down")

    monkeypatch.setattr(planner.ocr, "ocr_per_file", _fake_ocr([_DECLARATION_OCR, _IDENTITY_OCR, _NOTICE_OCR]))
    monkeypatch.setattr(planner.client, "chat", fail_chat)

    result = await planner.plan([_file("image.pdf"), _file("image.pdf"), _file("image.pdf")], {}, {})

    assert [item["fileIndex"] for item in result["attachments"]] == [2, 0, 1]
    assert [item["documentName"] for item in result["attachments"]] == [
        "Giấy báo tử", "Tờ khai đăng ký khai tử", "Căn cước công dân",
    ]
    classified = result["extracted"]["classified"]
    assert [row["docType"] for row in classified] == ["paper_declaration", "identity", "death_notice"]
    assert {row["source"] for row in classified} == {"rule"}


async def test_attach_llm_quyet_loai_khong_bi_tieu_de_chuan_de(monkeypatch):
    """Tệp có tiêu đề GIẤY BÁO TỬ mà LLM xếp other thì theo LLM; tên lấy tiêu đề LLM đã làm sạch, ≤ 45 ký tự."""
    monkeypatch.setattr(planner.ocr, "ocr_per_file", _fake_ocr([_NOTICE_OCR]))
    monkeypatch.setattr(planner.client, "chat", _fake_chat([
        {"index": 0, "docType": "other",
         "documentName": "Bản sao (công chứng) giấy xác nhận thử nghiệm có nội dung rất dài.pdf"},
    ]))

    result = await planner.plan([_file("scan_0001.pdf")], {}, {})

    assert result["extracted"]["classified"][0] == {"fileName": "scan_0001.pdf", "docType": "other", "source": "llm"}
    name = result["attachments"][0]["documentName"]
    assert len(name) <= 45 and not set("()./") & set(name) and name.startswith("Bản sao công chứng")


async def test_attach_scanned_declaration_with_notice_page_counts_as_notice(monkeypatch):
    combined = _DECLARATION_OCR + "\n--- Trang 2/2 ---\n" + _NOTICE_OCR
    monkeypatch.setattr(planner.ocr, "ocr_per_file", _fake_ocr([combined]))
    monkeypatch.setattr(planner.client, "chat", _fake_chat([{"index": 0, "docType": "death_notice"}]))

    result = await planner.plan([_file("ho_so.pdf")], {}, {})

    assert result["errors"] == []
    assert result["attachments"][0]["slotIndex"] == 0
    assert result["attachments"][0]["documentName"] == "Giấy báo tử"


async def test_attach_uses_row_2_when_llm_finds_proof_and_no_notice(monkeypatch):
    calls = []
    monkeypatch.setattr(planner.ocr, "ocr_per_file", _fake_ocr([_DECLARATION_OCR, "Ảnh bia mộ, mất năm 1990"]))
    monkeypatch.setattr(planner.client, "chat", _fake_chat([
        {"index": 0, "docType": "paper_declaration"}, {"index": 1, "docType": "death_event_proof"},
    ], calls))

    result = await planner.plan([_file("to_khai.pdf"), _file("bia_mo.jpg")], {}, {})

    assert len(calls) == 1
    assert "Ảnh bia mộ" in calls[0][1]["content"] and "TỜ KHAI" in calls[0][1]["content"]
    assert [(item["fileIndex"], item["slotIndex"]) for item in result["attachments"]] == [(1, 1), (0, 1)]
    assert result["errors"] == []


async def test_attach_does_not_trust_a_mere_mention_of_giay_bao_tu(monkeypatch):
    """Ảnh chụp màn hình cổng có chữ "GIẤY BÁO TỬ THY.pdf" trong danh sách tệp, không phải giấy báo tử."""
    screenshot = (
        "DỊCH VỤ CÔNG LIÊN THÔNG ĐĂNG KÝ KHAI TỬ, XÓA ĐĂNG KÝ THƯỜNG TRÚ\n"
        "Trợ lý hồ sơ HCC\nGIẤY BÁO TỬ THY.pdf\nTK THY.pdf\nQuét và nhập dữ liệu"
    )
    monkeypatch.setattr(planner.ocr, "ocr_per_file", _fake_ocr([_NOTICE_OCR, screenshot]))
    monkeypatch.setattr(planner.client, "chat", _fake_chat([
        {"index": 0, "docType": "death_notice"}, {"index": 1, "docType": "other", "documentName": ""},
    ]))

    result = await planner.plan([_file("gbt.pdf"), _file("anh_man_hinh.png")], {}, {})

    assert [item["fileIndex"] for item in result["attachments"]] == [0, 1]
    # LLM không đọc được tiêu đề → tên tệp đã làm sạch (không đuôi, không "_").
    assert result["attachments"][1]["documentName"] == "anh man hinh"
    assert result["extracted"]["skipped"] == []


def test_rule_accepts_notice_title_merged_into_one_line():
    merged = "ỦY BAN NHÂN DÂN XÃ A Số: 01/UBND-GBT GIẤY BÁO TỬ Họ tên người chết: Nguyễn Văn B"
    assert planner._rule_type(merged) == planner._DOC_DEATH_NOTICE


_FUNERAL_OCR = (
    "Mẫu số 04\nCỘNG HOÀ XÃ HỘI CHỦ NGHĨA VIỆT NAM\nTỜ KHAI ĐỀ NGHỊ HỖ TRỢ CHI PHÍ MAI TÁNG\n"
    "I. THÔNG TIN NGƯỜI CHẾT ĐƯỢC MAI TÁNG (Nếu có)\n1. Họ và tên (Viết chữ in hoa): NGUYỄN THỊ DỤNG\n"
    "3. 15 giờ 00 phút, ngày 01 tháng 12 năm 2026 chết\n4. Nguyên nhân chết: Các ung thư khác thuộc hệ tiêu hóa"
)


async def test_attach_to_khai_mai_tang_vao_dong_3(monkeypatch):
    """req_9c3c97c50eb9: chỉ có tờ khai mai táng Mẫu 04 → dòng 3 (khớp dòng theo chữ), không vào dòng 1."""
    monkeypatch.setattr(planner.ocr, "ocr_per_file", _fake_ocr([_FUNERAL_OCR]))
    monkeypatch.setattr(planner.client, "chat", _fake_chat([
        {"index": 0, "docType": "funeral_declaration", "documentName": "Tờ khai đề nghị hỗ trợ chi phí mai táng"},
    ]))

    result = await planner.plan([_file("TỜ KHAI MAI TÁNG PHÍ.pdf")], {}, {})

    [item] = result["attachments"]
    assert item["slotIndex"] == 2 and item["slotKeywords"] == ["chi phi mai tang"]
    assert item["componentName"] == "Tờ khai đề nghị hỗ trợ chi phí mai táng (Mẫu số 04)"
    assert item["documentName"] == "Tờ khai đề nghị hỗ trợ chi phí mai táng"
    assert item["target"] == "fixed-slot" and item["repeatUpload"]
    assert not any("đính chung dòng" in error for error in result["errors"])


async def test_attach_du_bo_gbt_to_khai_khai_tu_dong_1_to_khai_mai_tang_dong_3(monkeypatch):
    monkeypatch.setattr(planner.ocr, "ocr_per_file", _fake_ocr([_FUNERAL_OCR, _DECLARATION_OCR, _NOTICE_OCR]))
    monkeypatch.setattr(planner.client, "chat", _fake_chat([
        {"index": 0, "docType": "funeral_declaration"},
        {"index": 1, "docType": "paper_declaration"},
        {"index": 2, "docType": "death_notice"},
    ]))

    result = await planner.plan([_file("a.pdf"), _file("b.pdf"), _file("c.pdf")], {}, {})

    assert [(item["fileIndex"], item["slotIndex"]) for item in result["attachments"]] == [(2, 0), (1, 0), (0, 2)]
    assert result["errors"] == []


async def test_attach_llm_loi_tieu_de_mau_04_van_vao_dong_3(monkeypatch):
    """Tờ khai mai táng có "nguyên nhân chết" nhưng không phải giấy báo tử; LLM lỗi thì lưới tiêu đề vẫn xếp dòng 3."""
    async def fail_chat(*_args, **_kwargs):
        raise RuntimeError("llm down")

    monkeypatch.setattr(planner.ocr, "ocr_per_file", _fake_ocr([_FUNERAL_OCR + "\nSố Giấy báo tử: 01"]))
    monkeypatch.setattr(planner.client, "chat", fail_chat)

    result = await planner.plan([_file("to_khai.pdf")], {}, {})

    assert result["extracted"]["classified"][0]["docType"] == "funeral_declaration"
    assert result["attachments"][0]["slotIndex"] == 2


def test_prompt_khai_bao_loai_to_khai_mai_tang():
    from app.pipelines.khai_tu_lien_thong.attach.dinh_kem_khong_tach import prompt
    from app.pipelines.khai_tu_lien_thong.attach.dinh_kem_tach import planner as tach

    assert "funeral_declaration" in prompt.SYSTEM_PROMPT
    assert "TỜ KHAI ĐỀ NGHỊ HỖ TRỢ CHI PHÍ MAI TÁNG" in tach.SYSTEM_PROMPT


async def test_attach_reports_missing_notice_and_still_attaches_identity_on_row_1(monkeypatch):
    monkeypatch.setattr(planner.ocr, "ocr_per_file", _fake_ocr([_IDENTITY_OCR]))
    monkeypatch.setattr(planner.client, "chat", _fake_chat([{"index": 0, "docType": "identity"}]))

    result = await planner.plan([_file("cccd.pdf")], {}, {})

    assert [(item["fileIndex"], item["slotIndex"]) for item in result["attachments"]] == [(0, 0)]
    assert result["extracted"]["skipped"] == []
    assert any("Không tìm thấy Giấy báo tử" in error for error in result["errors"])
