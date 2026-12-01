"""Map compact facts → Form.io data[...] cho "Cấp Giấy phép kinh doanh vận tải bằng xe ô tô, bằng xe bốn bánh có gắn
động cơ" (1.000703, cổng DVC Bộ Xây dựng).

Theo file Mapping_GPKD_VanTai_BoXayDung (DOM thật, sheet "GPKD vận tải - Bộ Xây dựng"):
- data[chonDoiTuong] = "Tổ chức" (đơn vị KDVT luôn là tổ chức / hộ kinh doanh) phát TRƯỚC để cổng mở panel doanh nghiệp.
- Phần I người nộp, cùng cách chọn với 1.013061 (cổng Bộ Xây dựng): người đại diện theo pháp luật khớp tài khoản đăng nhập
  (hoặc extension không gửi tài khoản) → Phần I theo người đại diện; nộp thay → chỉ lấy nhân thân từ CCCD KHỚP tài khoản,
  không có thẻ thì chỉ ghi lại họ tên / số theo tài khoản. Số điện thoại Phần I = số của người đó, không có thì số của
  đơn vị (Giấy đề nghị).
- ⚑ Cài đặt "Lấy người nộp theo tờ khai" (options.submitterMode="owner_as_submitter", Auto Fill + trợ lý): bỏ mốc tài
  khoản, người nộp = người đại diện; khác tài khoản thì Họ tên + CCCD + ngày sinh phát kèm enableInput (cổng khoá theo
  VNeID), hồ sơ không có ngày sinh thì xoá ngày sinh của tài khoản.
- "Ghi chú" (data[tenHoSo]) = "Đề nghị cấp mới Giấy phép kinh doanh vận tải <loại hình>".
- Tờ khai: đầu văn bản (số, tại, ngày, kính gửi), đơn vị KDVT mục 1–5, người điều hành 6.1 / 6.2 (tình trạng "Đang điều
  hành", ngày bắt đầu = ngày QĐ giao nhiệm vụ; nơi cấp CCCD không điền — danh mục của cổng là 34 tỉnh), đại diện mục 7,
  loại hình mục 9 (datagrid), lý do cấp "Cấp mới GPKDVT", cam kết, chữ ký.
- Nơi đỗ xe (mục 8) không có trong hồ sơ → không điền, nhắc bổ sung.
"""

from __future__ import annotations

from typing import Any

from app.pipelines._shared.compact_agent.issuer import default_issuer
from app.pipelines.cap_lai_phu_hieu_xe_oto.process.mapper import (
    _area as _phu_hieu_area,
)
from app.pipelines.cap_lai_phu_hieu_xe_oto.process.mapper import (
    _by_name,
    _date,
    _email,
    _fold,
    _identity,
    _issuer,
    _loai_hinh_dn,
    _phone,
    _province_label,
    _so_xay_dung,
    _text,
)
from app.pipelines.chia_tach_sap_nhap_hop_nhat_hoi_cap_tinh.process.mapper import _person_matches
from app.pipelines.dang_ky_bien_dong_chia_tach_hop_nhat_sap_nhap_to_chuc_cap_gcn_tung_thua.process.mapper import (
    _gender,
    _gender_from_identity,
)

from .schema import DIEU_HANH, DV, LOAI_HINH_KD, UI_COMP_BY_NAME

OWNER_AS_SUBMITTER = "owner_as_submitter"

# Danh mục mục 9 của cổng (7 option, file mapping) — chọn theo từ khoá của loại hình ghi trên Giấy đề nghị.
_LOAI_HINH: tuple[tuple[tuple[str, ...], str], ...] = (
    (("hang hoa", "bon banh"), "Kinh doanh vận tải hàng hóa bằng xe bốn bánh có gắn động cơ"),
    (("hanh khach", "bon banh"), "Kinh doanh vận tải hành khách bằng xe bốn bánh có gắn động cơ"),
    (("hang hoa",), "Kinh doanh vận tải hàng hóa bằng xe ô tô"),
    (("xe buyt",), "Kinh doanh vận tải hành khách công cộng bằng xe buýt"),
    (("taxi",), "Kinh doanh vận tải hành khách bằng xe taxi"),
    (("tuyen co dinh",), "Kinh doanh vận tải hành khách bằng xe ô tô theo tuyến cố định"),
    (("hop dong",), "Kinh doanh vận tải hành khách theo hợp đồng"),
)
_TRINH_DO: tuple[tuple[tuple[str, ...], str], ...] = (
    (("tien si",), "Tiến sĩ"),
    (("thac si",), "Thạc sĩ"),
    (("dai hoc", "ky su", "cu nhan"), "Đại học"),
    (("cao dang",), "Cao đẳng"),
    (("trung cap",), "Trung cấp"),
    (("so cap",), "Sơ cấp"),
    (("pho thong", "thpt", "12/12", "trung hoc"), "Phổ thông"),
)
_KHONG = {"khong", "khong co", "-", "khong ap dung"}


def _area(value: Any) -> dict | None:
    """Object địa chỉ của LLM ({tinh, xa, chiTietDuoiXa}) → {quocGia, tinh, xa, diaChi} đã đổi địa danh mới."""
    if isinstance(value, dict) and not value.get("diaChi") and value.get("chiTietDuoiXa"):
        value = {**value, "diaChi": value.get("chiTietDuoiXa")}
    return _phu_hieu_area(value)


def _person_id(value: Any) -> str | None:
    digits = _identity(value)
    return digits if digits and len(digits) in (9, 12) else None


def _issuer_or_default(value: Any, ngay_cap: str | None, identity: str | None) -> str | None:
    issuer = _issuer(value)
    if issuer:
        return issuer
    return default_issuer(ngay_cap) if ngay_cap and identity and len(identity) == 12 else None


def _not_none_text(value: Any) -> str | None:
    text = _text(value)
    return None if not text or _fold(text).strip(" .") in _KHONG else text


def _pick(value: Any, table: tuple[tuple[tuple[str, ...], str], ...], *, any_key: bool = False) -> str | None:
    """Option đầu tiên của bảng khớp chữ: mặc định phải có ĐỦ các từ khoá, ``any_key`` thì một từ là đủ."""
    folded = _fold(value)
    if not folded:
        return None
    match = any if any_key else all
    return next((label for keys, label in table if match(key in folded for key in keys)), None)


def loai_hinh_list(value: Any) -> list[str]:
    """'Kinh doanh vận tải hàng hóa bằng xe ô tô; …' → danh sách option mục 9 (bỏ trùng, giữ thứ tự)."""
    text = _text(value) or ""
    out: list[str] = []
    for part in text.replace("\n", ";").split(";"):
        label = _pick(part, _LOAI_HINH)
        if label and label not in out:
            out.append(label)
    return out


def title_name(value: Any) -> str | None:
    """"HOÀNG VĂN MINH" → "Hoàng Văn Minh" (dòng ký tên dưới "ĐẠI DIỆN ĐƠN VỊ KDVT")."""
    text = _text(value)
    if not text:
        return None
    return " ".join(word[:1].upper() + word[1:].lower() for word in text.split())


def ghi_chu(loai_hinh: list[str], cap_lai: bool) -> str | None:
    if not loai_hinh:
        return None
    tails = [label.removeprefix("Kinh doanh vận tải ") for label in loai_hinh]
    return f"Đề nghị {'cấp lại' if cap_lai else 'cấp mới'} Giấy phép kinh doanh vận tải {', '.join(tails)}"


def enrich(fields: list[dict], options: dict | None = None) -> tuple[list[dict], list[str]]:
    values = _by_name(fields)
    out: list[dict] = []
    warnings: list[str] = []
    seen: set[str] = set()

    def add(name: str, value, extra: dict | None = None) -> None:
        if name in seen or value in (None, "", {}, []):
            return
        comp = UI_COMP_BY_NAME.get(name)
        if not comp:
            return
        out.append({"name": name, "comp": comp, "value": value, **(extra or {})})
        seen.add(name)

    def clear(name: str) -> None:
        # Cổng đổ sẵn giá trị của tài khoản VNeID, không phải của người theo tờ khai → xoá trắng + tô đỏ.
        if name in seen or name not in UI_COMP_BY_NAME:
            return
        out.append({"name": name, "comp": UI_COMP_BY_NAME[name], "value": "", "clear": True, "markEmpty": True})
        seen.add(name)

    def add_area(province_key: str, district_key: str, address_key: str, area: dict | None) -> bool:
        if not area or not (_text(area.get("xa")) or _text(area.get("diaChi"))):
            return False
        add(province_key, _province_label(area.get("tinh")))
        add(district_key, _text(area.get("xa")))
        add(address_key, _text(area.get("diaChi")))
        return True

    # --- Mốc tài khoản đăng nhập (extension gửi formContext) ---
    ctx = (options or {}).get("formContext") or {}
    ctx_name = _text(ctx.get("applicantFullname") or ctx.get("fullname"))
    ctx_identity = _identity(ctx.get("applicantIdentityNumber") or ctx.get("identityNumber"))
    has_ctx = bool(ctx_name or ctx_identity)

    don_vi = _text(values.get("DonVi_Ten"))
    mst = _identity(values.get("DonVi_MaSoThue")) or _text(values.get("DonVi_MaSoThue"))
    dv_area = _area(values.get("DonVi_DiaChi"))
    dv_phone = _phone(values.get("DonVi_DienThoai"))

    # Đơn vị KDVT luôn là tổ chức / hộ kinh doanh → mở panel "Thông tin doanh nghiệp" trước khi điền.
    add("data[chonDoiTuong]", "Tổ chức")

    # --- Phần I: người nộp ---
    name = _text(values.get("DaiDien_HoTen"))
    id_number = _person_id(values.get("DaiDien_SoDinhDanh"))
    has_person = bool(name or id_number)
    matches_account = has_ctx and has_person and _person_matches(name, id_number, ctx_name, ctx_identity)
    theo_to_khai = str((options or {}).get("submitterMode") or "") == OWNER_AS_SUBMITTER
    self_submit = has_person and (not has_ctx or matches_account or theo_to_khai)
    override = self_submit and has_ctx and not matches_account
    unlock = {"enableInput": True} if override else None

    nop_name = _text(values.get("NguoiNop_HoTen"))
    nop_id = _person_id(values.get("NguoiNop_SoDinhDanh"))
    nop_ok = (not self_submit and has_ctx and bool(nop_name or nop_id)
              and _person_matches(nop_name, nop_id, ctx_name, ctx_identity))

    area_filled = False
    if self_submit:
        ngay_cap = _date(values.get("DaiDien_NgayCap"))
        add("data[fullname]", name, unlock)
        add("data[identityNumber]", id_number, unlock)
        add("data[birthday]", _date(values.get("DaiDien_NgaySinh")), unlock)
        if override:
            clear("data[birthday]")  # hồ sơ không có ngày sinh người đại diện → bỏ ngày sinh của tài khoản
        add("data[gender]", _gender(values.get("DaiDien_GioiTinh")))
        add("data[identityDate]", ngay_cap)
        add("data[identityAgency]", _issuer_or_default(values.get("DaiDien_NoiCap"), ngay_cap, id_number))
        add("data[email]", _email(values.get("DaiDien_Email")))
        add("data[phoneNumber]", _phone(values.get("DaiDien_DienThoai")) or dv_phone)
        area_filled = add_area("data[province]", "data[district]", "data[address]",
                               _area(values.get("DaiDien_DiaChi")) or dv_area)
    elif nop_ok:
        ngay_cap = _date(values.get("NguoiNop_NgayCap"))
        add("data[fullname]", nop_name)
        add("data[identityNumber]", nop_id)
        add("data[birthday]", _date(values.get("NguoiNop_NgaySinh")))
        add("data[gender]", _gender(values.get("NguoiNop_GioiTinh")))
        add("data[identityDate]", ngay_cap)
        add("data[identityAgency]", _issuer_or_default(values.get("NguoiNop_NoiCap"), ngay_cap, nop_id))
        add("data[phoneNumber]", _phone(values.get("NguoiNop_DienThoai")) or dv_phone)
        area_filled = add_area("data[province]", "data[district]", "data[address]", _area(values.get("NguoiNop_DiaChi")))
    if not override:
        add("data[fullname]", ctx_name)
        add("data[identityNumber]", ctx_identity)
    if area_filled:
        add("data[nation]", "Việt Nam")
    gender_id = (id_number if self_submit else nop_id if nop_ok else None) or (None if override else ctx_identity)
    add("data[gender]", _gender_from_identity(gender_id))
    if override:
        warnings.append(f"Đang bật \"Lấy người nộp theo tờ khai\": phần người nộp ghi theo người đại diện của đơn vị "
                        f"({name or id_number}), khác tài khoản đăng nhập ({ctx_name or ctx_identity}) — kiểm tra lại "
                        "trước khi nộp.")

    loai_hinh = loai_hinh_list(values.get("DeNghi_LoaiHinh"))
    cap_lai = _fold(values.get("DeNghi_LoaiDeNghi")).replace(" ", "_") == "cap_lai"
    add("data[tenHoSo]", ghi_chu(loai_hinh, cap_lai))

    # --- Phần II: panel thông tin doanh nghiệp ---
    add("data[organization]", don_vi)
    add("data[taxCode]", mst)
    add("data[organizationPhoneNumber]", dv_phone)
    if add_area("data[province1]", "data[district1]", "data[address1]", dv_area):
        add("data[nation1]", "Việt Nam")

    # --- Phần III: đầu tờ khai ---
    add("data[SoVanBan]", _text(values.get("DeNghi_SoVanBan")))
    dia_danh = _text(values.get("DeNghi_DiaDanh"))
    add("data[TinhThanh]", _province_label(dia_danh) if dia_danh else None)
    add("data[DT]", _date(values.get("DeNghi_NgayLap")))
    add("data[T_CoQuan]", _so_xay_dung(values.get("DeNghi_KinhGui")))

    # --- Phần IV: đơn vị kinh doanh vận tải ---
    add(f"{DV}[LoaiHinhDoanhNghiep]", _loai_hinh_dn(values.get("DonVi_LoaiHinh"), don_vi))
    add(f"{DV}[TenCoSoToChuc]", don_vi)
    add(f"{DV}[MaSoDoanhNghiep]", mst)
    add(f"{DV}[TenTiengAnh]", _not_none_text(values.get("DonVi_TenQuocTe")))
    if dv_area:
        add(f"{DV}[DiaChiHoatDong][TinhThanh][TinhThanh]", _province_label(dv_area.get("tinh")))
        add(f"{DV}[DiaChiHoatDong][XaPhuong][XaPhuong]", _text(dv_area.get("xa")))
        add(f"{DV}[DiaChiHoatDong][SoNhaChiTiet]", _text(dv_area.get("diaChi")))
    add(f"{DV}[DanhBaLienLac][SoDienThoai]", dv_phone)
    add(f"{DV}[DanhBaLienLac][ThuDienTu]", _email(values.get("DonVi_Email")))
    add(f"{DV}[DanhBaLienLac][Fax]", _phone(_not_none_text(values.get("DonVi_Fax"))))
    add(f"{DV}[GiayDangKyToChuc][SoGiay]", _identity(values.get("GCNDK_SoGiay")) or mst)
    add(f"{DV}[GiayDangKyToChuc][CoQuanCap][TenCoSoToChuc]", _text(values.get("GCNDK_CoQuanCap")))
    add(f"{DV}[GiayDangKyToChuc][NgayCap]", _date(values.get("GCNDK_NgayCap")))

    # --- Phần V: người điều hành 6.1 / 6.2 ---
    raw_dieu_hanh = values.get("DieuHanh")
    dieu_hanh = [item for item in (raw_dieu_hanh if isinstance(raw_dieu_hanh, list) else [])
                 if isinstance(item, dict) and (_text(item.get("hoTen")) or _person_id(item.get("soDinhDanh")))]
    for prefix, person in zip(DIEU_HANH, dieu_hanh):
        person_id = _person_id(person.get("soDinhDanh"))
        # Người điều hành là chính người đại diện (chủ hộ) → nhân thân còn thiếu lấy theo CCCD của người đại diện.
        same = bool(person_id and person_id == id_number)
        add(f"{prefix}[HoVaTen]", _text(person.get("hoTen")))
        add(f"{prefix}[NgaySinh]", _date(person.get("ngaySinh")) or (_date(values.get("DaiDien_NgaySinh")) if same else None))
        add(f"{prefix}[GioiTinh]", _gender(person.get("gioiTinh")) or _gender_from_identity(person_id))
        add(f"{prefix}[GiayToTuyThan][SoGiay]", person_id)
        add(f"{prefix}[GiayToTuyThan][NgayCap]",
            _date(person.get("ngayCap")) or (_date(values.get("DaiDien_NgayCap")) if same else None))
        add(f"{prefix}[TrinhDoChuyenMon]", _pick(person.get("trinhDo"), _TRINH_DO, any_key=True))
        add(f"{prefix}[ChuyenMonDaoTao]", _text(person.get("chuyenMon")))
        add(f"{prefix}[TrangThaiLamViec]", "Đang điều hành")
        add(f"{prefix}[QuaTrinhCongTac][ThoiGianBatDau]", _date(person.get("ngayBatDau")))
    if len(dieu_hanh) > len(DIEU_HANH):
        warnings.append(f"Hồ sơ có {len(dieu_hanh)} người điều hành — tờ khai chỉ có 2 khối (6.1, 6.2), đã điền 2 người "
                        "đầu.")

    # --- Phần VI: đại diện, loại hình, lý do, cam kết, chữ ký ---
    add(f"{DV}[NguoiDaiDien][HoVaTen]", name)
    for index, label in enumerate(loai_hinh[:7]):
        add(LOAI_HINH_KD.format(i=index), label)
    if not cap_lai and loai_hinh:
        add("data[ThamDinh][LyDoCapGPKDT]", "Cấp mới GPKDVT")
    add("data[xacNhanThongTin]", True)
    add("data[diadientheophap]", title_name(name))

    # --- Cảnh báo ---
    if not has_person:
        warnings.append("Không đọc được người đại diện theo pháp luật của đơn vị (Giấy đề nghị / CCCD) — kiểm tra Phần I "
                        "người nộp và mục 7 tờ khai.")
    if has_ctx and has_person and not self_submit and not nop_ok:
        warnings.append("Người nộp (tài khoản đăng nhập) khác người đại diện của đơn vị và hồ sơ không có CCCD của người "
                        "nộp — vui lòng tự nhập ngày cấp, nơi cấp, số điện thoại, địa chỉ của người nộp.")
    if "data[phoneNumber]" not in seen:
        warnings.append("Hồ sơ không ghi số điện thoại — ô Số điện thoại (bắt buộc) vui lòng nhập tay.")
    if not dieu_hanh:
        warnings.append("Chưa đọc được người trực tiếp điều hành hoạt động vận tải (mục 6.1, bắt buộc) — vui lòng nhập "
                        "theo Giấy đề nghị / QĐ giao nhiệm vụ.")
    if not loai_hinh:
        warnings.append("Chưa đọc được loại hình vận tải đề nghị cấp phép (mục 9, bắt buộc) — vui lòng chọn tay.")
    if cap_lai:
        warnings.append("Giấy đề nghị là CẤP LẠI — chọn 'Lý do cấp GPKDVT' (hết hạn, bị thu hồi, thay đổi nội dung…) cho "
                        "khớp hồ sơ.")
    warnings.append("Mục 8 'Nơi đỗ xe của đơn vị vận tải' (tổng số vị trí, địa điểm, diện tích) không có trong hồ sơ — "
                    "vui lòng bổ sung theo thông tin của đơn vị. Nơi cấp CCCD của người điều hành (danh mục tỉnh) chọn "
                    "tay nếu cần.")
    return out, warnings
