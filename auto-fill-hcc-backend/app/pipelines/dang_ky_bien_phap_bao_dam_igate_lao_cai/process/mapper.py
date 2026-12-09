"""Map dữ kiện nguồn → ô Form.io bước 1 cho thủ tục 1.011441 (Lào Cai, cổng iGate mới — cấp Sở).

Chọn người GIỮ NGUYÊN mapper cổng cũ (dang_ky_bien_phap_bao_dam_lao_cai/process/mapper.py):
  • Chủ hồ sơ = NGƯỜI YÊU CẦU ĐĂNG KÝ ở mục 1 Phiếu 01a (bên bảo đảm hay bên nhận bảo đảm), cá nhân hoặc tổ chức.
  • Người nộp theo mốc tài khoản (cán bộ ngân hàng / quỹ tín dụng theo giấy giới thiệu, hoặc chính người dân); gộp nhân
    thân CHẶT theo số định danh. Theo tờ khai: người được giới thiệu / ủy quyền → khối phẳng NguoiNop_* → chủ hồ sơ.
Ở đây ĐỔI TÊN ô CongDan_* / ChuHoSo_* sang data[...] của form "FORM NGUOI NOP":
  • Họ tên / CCCD / Ngày sinh người nộp: cổng mới KHOÁ theo tài khoản → chỉ ghi (kèm enableInput) khi theo tờ khai mà
    người theo tờ khai KHÁC tài khoản (_igate.o_khoa_tu_cong_cu) + cảnh báo. Dân tộc, tên tổ chức / MST người nộp: cổng
    mới không có ô (ẩn / khoá).
  • Nơi cấp: chỉ 2 option (Bộ Công An / Cục CS QLHC về TTXH) → nơi cấp khác để trống + cảnh báo.
  • Đối tượng CN → "Cá nhân"; DN → "Doanh nghiệp" khi tên là ngân hàng / công ty / quỹ tín dụng…, còn lại "Tổ chức".
  • Lệnh XOÁ ô nhân thân tài khoản của chế độ theo tờ khai (_shared/lao_cai_nguoi_nop) bỏ đi: cổng mới không đổ sẵn.
  • Fax chủ hồ sơ, "Ghi chú" tệp gộp: không ghi (như các thủ tục iGate Lào Cai khác).
Ô (*) thiếu → dom-expect. KHÔNG tích "Người nộp hồ sơ là chủ hồ sơ".
"""

from app.pipelines.chuyen_doi_md_sd_dat_igate_lao_cai.process import mapper as _igate
from app.pipelines.dang_ky_bien_phap_bao_dam_igate_lao_cai.process.schema import UI_COMP_BY_NAME
from app.pipelines.dang_ky_bien_phap_bao_dam_lao_cai.process import mapper as _goc
from app.pipelines.su_dung_dat_ket_hop_da_muc_dich_igate_lao_cai.process.mapper import _dia_chi

_TEN_O = {
    "CongDan_gioiTinhCongDan": "data[gender]",
    "CongDan_ngayCapCmnd": "data[identityDate]",
    "CongDan_noiCapCmnd": "data[idIssuePlace]",
    "CongDan_maTinhThanh": "data[province]",
    "CongDan_maPhuongXa": "data[district]",
    "CongDan_diaChi": "data[address]",
    "CongDan_diDong": "data[phoneNumber]",
    "CongDan_email": "data[email]",
    "ChuHoSo_maDoiTuongNopHS": "data[ChuHS]",
    "ChuHoSo_tenCoQuanToChucCHS": "data[ownerOrganizationFullname]",
    "ChuHoSo_maSoThueChuHoSo": "data[ownerTaxCode]",
    "ChuHoSo_tenChuHoSo": "data[ownerFullname]",
    "ChuHoSo_soCMNDChuHoSo": "data[ownerIdentityNumber]",
    "ChuHoSo_ngaySinhChuHoSo": "data[ownerBirthday]",
    "ChuHoSo_gioiTinhChuHoSo": "data[ownerGender]",
    "ChuHoSo_ngayCapCMNDCHS": "data[ownerIdentityDate]",
    "ChuHoSo_noiCapCMNDCHS": "data[ownerIdentityAgency22]",
    "ChuHoSo_maTinhThanhCHS": "data[ownerProvince]",
    "ChuHoSo_maPhuongXaCHS": "data[ownerDistrict]",
    "ChuHoSo_diaChiChuHoSo": "data[ownerAddress]",
    "ChuHoSo_diDongLienLacCHS": "data[ownerPhoneNumber]",
    "ChuHoSo_emailChuHoSo": "data[ownerEmail]",
}
_NOI_CAP = {"CongDan_noiCapCmnd", "ChuHoSo_noiCapCMNDCHS"}

_EXPECT_NGUOI_NOP = ("data[province]", "data[district]", "data[address]", "data[phoneNumber]")
_EXPECT_CA_NHAN = ("data[ownerFullname]", "data[ownerIdentityNumber]", "data[ownerGender]")
_EXPECT_TO_CHUC = ("data[ownerOrganizationFullname]", "data[ownerTaxCode]")
_EXPECT_DIA_CHI_CHU = ("data[ownerProvince]", "data[ownerDistrict]", "data[ownerAddress]", "data[ownerPhoneNumber]")

# Cảnh báo theo tờ khai của mapper cổng cũ (cổng cũ chặn nộp khi lệch tài khoản) — cổng mới mở khoá rồi ghi đè.
_CANH_BAO_TO_KHAI_CU = "đang điền theo TỜ KHAI"


def _cung_nguoi(goc, person: dict, so, ten) -> bool:
    so_nguoi = goc._digits(person.get("SoDinhDanh"))
    if so_nguoi and goc._digits(so):
        return so_nguoi == goc._digits(so)
    return bool(goc._name_key(ten)) and goc._name_key(person.get("HoTen")) == goc._name_key(ten)


def enrich(fields: list[dict], options: dict | None = None) -> tuple[list[dict], list[str]]:
    return enrich_theo_mapper_cu(_goc, fields, options)


def enrich_theo_mapper_cu(goc, fields: list[dict], options: dict | None = None) -> tuple[list[dict], list[str]]:
    """Chạy mapper cổng eForm cũ ``goc`` (ô CongDan_* / ChuHoSo_*, cùng _digits / _name_key / _DOI_TUONG_DOANH_NGHIEP)
    rồi đổi sang ô data[...] của form "FORM NGUOI NOP". Dùng chung cho các thủ tục biện pháp bảo đảm Lào Cai cổng mới
    (1.011441, 1.011442) — mapper cũ của chúng cùng bộ tên ô."""
    # goc._area chỉ đọc khoá diaChi / chiTiet; schema mô tả chiTietDuoiXa → chép sang diaChi trước khi chạy mapper cũ.
    fields = [{**f, "value": _dia_chi(f.get("value"))} for f in fields]
    old, warnings = goc.enrich(fields, options)
    old_values = {f["name"]: f.get("value") for f in old if not f.get("clear")}
    ctx = (options or {}).get("formContext") or {}
    ctx_id = goc._digits(ctx.get("applicantIdentityNumber") or ctx.get("identityNumber"))
    ctx_name = ctx.get("applicantFullname") or ctx.get("fullname")
    theo_to_khai = str((options or {}).get("submitterMode") or "") == "owner_as_submitter"

    # Theo tờ khai: cổng cũ ghi đè Họ tên/CCCD người nộp; cổng mới khoá theo tài khoản → khác tài khoản (hoặc không có
    # mốc) thì bỏ khoá ba ô Họ tên/CCCD/Ngày sinh rồi ghi đè.
    to_khai_nguoi = {"HoTen": old_values.get("CongDan_tenCongDan"), "SoDinhDanh": old_values.get("CongDan_soCmnd")}
    co_moc = bool(ctx_id or ctx_name)
    mo_khoa = bool(theo_to_khai and to_khai_nguoi["HoTen"]) and not (
        co_moc and _cung_nguoi(goc, to_khai_nguoi, ctx_id, ctx_name)
    )
    if mo_khoa:
        warnings = [w for w in warnings if _CANH_BAO_TO_KHAI_CU not in w]
        warnings.append(_igate.canh_bao_mo_khoa(to_khai_nguoi["HoTen"], ctx_name))

    out: list[dict] = []
    seen: set[str] = set()

    def add(name: str, value, default: bool = False) -> None:
        if name in seen or value in (None, ""):
            return
        field = {"name": name, "comp": UI_COMP_BY_NAME[name], "value": value}
        if default:
            field["default"] = True
        out.append(field)
        seen.add(name)

    to_chuc = old_values.get("ChuHoSo_maDoiTuongNopHS") == goc._DOI_TUONG_DOANH_NGHIEP
    for field in old:
        name = _TEN_O.get(field["name"])
        value = field.get("value")
        if not name or field.get("clear") or value in (None, ""):
            continue
        if field["name"] in _NOI_CAP:
            label = _igate._noi_cap(value)
            if not label:
                warnings.append(
                    f"Nơi cấp CCCD ghi \"{value}\" — ô \"Nơi cấp giấy tờ tùy thân\" của cổng chỉ có Bộ Công An / Cục "
                    "Cảnh sát QLHC về TTXH, cán bộ kiểm tra lại."
                )
                continue
            value = label
        elif name == "data[ChuHS]":
            value = (
                _igate._loai_to_chuc(old_values.get("ChuHoSo_tenCoQuanToChucCHS") or "")
                if to_chuc else _igate._CHU_HS_CA_NHAN
            )
        elif name in ("data[ownerOrganizationFullname]", "data[ownerFullname]"):
            # Ô cổng hướng dẫn "Ví dụ: NGUYỄN VĂN A"; mapper cũ 1.011442 giữ kiểu chữ trên giấy.
            value = str(value).upper()
        add(name, value, default=bool(field.get("default")))

    if mo_khoa:
        _igate.ghi_o_khoa(out, seen, _igate.o_khoa_tu_cong_cu(old))

    expect = list(_EXPECT_NGUOI_NOP)
    if "data[ChuHS]" in seen:
        expect += _EXPECT_TO_CHUC if to_chuc else _EXPECT_CA_NHAN
        expect += _EXPECT_DIA_CHI_CHU
    for name in expect:
        if name not in seen:
            out.append({"name": name, "comp": "dom-expect", "value": ""})
            seen.add(name)
    return out, warnings
