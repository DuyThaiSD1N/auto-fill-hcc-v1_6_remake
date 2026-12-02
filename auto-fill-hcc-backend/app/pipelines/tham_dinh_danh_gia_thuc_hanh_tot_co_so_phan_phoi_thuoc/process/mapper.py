"""Map compact source facts → Form.io data[...] fields cho 1.014203 (thẩm định / đánh giá định kỳ / kiểm soát thay đổi
GDP-GPP).

Phần I "Thông tin người nộp hồ sơ" = tài khoản đăng nhập (Họ tên + CC/CCCD + Đối tượng khoá theo tài khoản). So tài khoản
(formContext) với chủ hồ sơ:
  - TỰ NỘP (tài khoản = người đứng đầu / người đại diện, hay gặp ở B, C): Phần I = nhân thân chủ hồ sơ.
  - NỘP THAY (A: chuyên viên được giao là "Người liên hệ"): nhân thân Phần I CHỈ lấy từ CCCD khớp tài khoản; SĐT + email
    lấy theo "Người liên hệ" trên văn bản đề nghị / Danh mục hồ sơ khi người đó trùng tài khoản.
  - Không đọc được tài khoản: không đụng Phần I.
  Giới tính thiếu giấy thì suy từ chữ số thứ 4 của số CCCD (chẵn: Nam, lẻ: Nữ). Fax Phần I / II = fax của cơ sở (bảng
  mapping: người nộp không có fax riêng).
⚑ "Lấy người nộp theo tờ khai" (`options.submitterMode="owner_as_submitter"`): người nộp = chủ hồ sơ như 1.014076.

Phần II "Thông tin chủ hồ sơ": cổng đổ sẵn tên + CCCD TÀI KHOẢN → LUÔN bỏ tích "Người nộp hồ sơ là chủ hồ sơ" (ô Ghi chú
nằm trong Phần II) và ghi đè bằng chủ hồ sơ. Hồ sơ không có CCCD của chủ hồ sơ → địa chỉ lấy theo trụ sở cơ sở (phương án
của bảng mapping) + cảnh báo. data[ghiChu] = tóm tắt cơ sở theo trường hợp A / B / C.
"""

from __future__ import annotations

import re
from typing import Any

from app.pipelines._shared.compact_agent.issuer import default_issuer
from app.pipelines.cap_gcn_du_dieu_kien_kinh_doanh_duoc_so_y_te.process.mapper import (
    OWNER_AS_SUBMITTER,
    _fax,
    _mobile,
    _owner_name,
)
from app.pipelines.cap_lai_dieu_chinh_gcn_du_dieu_kien_kinh_doanh_duoc_so_y_te.process.mapper import (
    _PERSON_KEYS,
    _area,
    _by_name,
    _date,
    _email,
    _gender,
    _has_person,
    _identity,
    _issuer,
    _matches,
    _person,
    _province_label,
    _same_person,
    _text,
)
from app.pipelines.tham_dinh_danh_gia_thuc_hanh_tot_co_so_phan_phoi_thuoc.process.schema import UI_COMP_BY_NAME

# Học hàm / xưng hô đứng trước tên ("BSCKII. Trần Văn Bình", "DSCKI. Phạm Thị Lan", "Ông Nhâm Đắc Đạt").
_PREFIX = re.compile(
    r"^(?:ông|bà|anh|chị|[bd]s\s*ck\s*(?:ii|i|1|2)|[bd]s\s*(?:đh|dh|cđ|cd|th)|ths|ts|pgs|gs|bs|ds|bác\s*sĩ|dược\s*sĩ)"
    r"\.?\s+",
    re.IGNORECASE,
)


def clean_name(value: Any) -> str | None:
    text = _text(value)
    if not text:
        return None
    # Chức danh viết sau gạch ngang / dấu phẩy ("… – Chuyên viên Phòng Tổ chức – Hành chính"); họ tên không có các dấu đó.
    text = re.split(r"\s+[–—-]\s+|,", text)[0].strip()
    previous = None
    while previous != text:
        previous, text = text, _PREFIX.sub("", text).strip()
    return _owner_name(text)


def gender_from_identity(identity: str | None) -> str | None:
    """Chữ số thứ 4 của CCCD 12 số mã giới tính + thế kỷ sinh: chẵn → Nam, lẻ → Nữ."""
    if not identity or len(identity) != 12 or not identity.isdigit():
        return None
    return "Nam" if int(identity[3]) % 2 == 0 else "Nữ"


def truong_hop(values: dict) -> str | None:
    raw = str(_text(values.get("TruongHop")) or "").upper()
    m = re.fullmatch(r"\s*([ABC])\s*", raw) or re.search(r"(?:TRƯỜNG HỢP|TRUONG HOP)\s*([ABC])\b", raw)
    if m:
        return m.group(1)
    if _text(values.get("BaoCaoThayDoi_SoNgay")) or _text(values.get("NoiDungThayDoi")):
        return "C"
    if _text(values.get("CoSo_LanDanhGiaTruoc")) or _text(values.get("CoSo_GiayPhep")):
        return "B"
    return None


def _join(parts: list[tuple[str, str | None]]) -> str:
    return "; ".join(f"{label}{value}" for label, value in parts if value)


def note(values: dict) -> str | None:
    """Ô Ghi chú (tự do): form không có ô cho tên cơ sở, kho, người chịu trách nhiệm chuyên môn… → tóm tắt theo trường
    hợp như bảng mapping (giá trị chép nguyên văn từ giấy)."""
    name = _text(values.get("CoSo_Ten"))
    if not name:
        return None
    case = truong_hop(values)
    gpp = (_text(values.get("CoSo_TieuChuan")) or "").upper() == "GPP"
    standard = "GPP" if gpp else "GDP"
    tax = re.sub(r"\D+", "", _text(values.get("CoSo_MaSoDoanhNghiep")) or "")
    head_office = _text(values.get("CoSo_TruSo"))
    store = _text(values.get("CoSo_DiaDiemKho"))
    leader = _text(values.get("CoSo_NguoiDungDau"))
    pharmacist = _text(values.get("CoSo_NguoiPTCM"))
    request = _text(values.get("VanBanDeNghi_SoNgay"))

    if case == "C":
        report = _text(values.get("BaoCaoThayDoi_SoNgay"))
        scope = "cơ sở bán lẻ thuốc" if gpp else "phân phối thuốc, nguyên liệu làm thuốc"
        text = f"Trường hợp C – Báo cáo thay đổi về Thực hành tốt {scope} của {name}"
        if report:
            text += f" (Báo cáo số {report})"
        rest = _join([("địa chỉ kho: ", store), ("nội dung thay đổi: ", _text(values.get("NoiDungThayDoi")))])
        return f"{text}{'; ' + rest if rest else ''}."
    if case == "A":
        text = ("Trường hợp A – Đề nghị đánh giá đáp ứng GDP và cấp Giấy chứng nhận GDP cho cơ sở có hoạt động phân phối "
                f"thuốc không vì mục đích thương mại: {name}")
        rest = _join([
            ("địa chỉ trụ sở: ", head_office), ("địa điểm phân phối (kho): ", store),
            ("người đứng đầu cơ sở: ", leader), ("người chịu trách nhiệm chuyên môn về dược: ", pharmacist),
            ("công văn đề nghị số ", request),
        ])
        return f"{text}{'; ' + rest if rest else ''}."
    prefix = "Trường hợp B – Đề nghị đánh giá định kỳ việc duy trì đáp ứng" if case == "B" else "Đề nghị đánh giá đáp ứng"
    text = f"{prefix} {standard} và cấp Giấy chứng nhận {standard} cho {name}"
    if tax:
        text += f" – mã số doanh nghiệp {tax}"
    last = _date(values.get("CoSo_LanDanhGiaTruoc"))
    rest = _join([
        ("trụ sở chính: ", head_office), ("địa điểm kinh doanh (kho): ", store),
        ("người đại diện theo pháp luật: ", leader), ("người chịu trách nhiệm chuyên môn về dược: ", pharmacist),
        ("", _text(values.get("CoSo_GiayPhep"))), ("lần đánh giá liền trước ngày ", last),
        ("công văn đề nghị số ", request),
    ])
    return f"{text}{'; ' + rest if rest else ''}."


def enrich(fields: list[dict], options: dict | None = None) -> tuple[list[dict], list[str]]:
    values = _by_name(fields)
    out: list[dict] = []
    warnings: list[str] = []
    seen: set[str] = set()
    theo_to_khai = str((options or {}).get("submitterMode") or "") == OWNER_AS_SUBMITTER

    def add(name: str, value, extra: dict | None = None) -> None:
        if name in seen or value in (None, "", {}, []):
            return
        comp = UI_COMP_BY_NAME.get(name)
        if not comp:
            return
        out.append({"name": name, "comp": comp, "value": value, **(extra or {})})
        seen.add(name)

    def clear(name: str) -> None:
        if name in seen or name not in UI_COMP_BY_NAME:
            return
        out.append({"name": name, "comp": UI_COMP_BY_NAME[name], "value": "", "clear": True, "markEmpty": True})
        seen.add(name)

    def add_area(province_name: str, district_name: str, address_name: str, area: dict | None) -> None:
        if not area:
            return
        add(province_name, _province_label(area.get("tinh")))
        add(district_name, _text(area.get("xa")))
        add(address_name, _text(area.get("diaChi")))

    def issuer(person: dict) -> str | None:
        found = _issuer(person.get("NoiCap"))
        issued = _date(person.get("NgayCap"))
        return found or (default_issuer(issued) if issued else None)

    # --- Mốc tài khoản đăng nhập (extension gửi formContext). ---
    ctx = (options or {}).get("formContext") or {}
    ctx_name = _text(ctx.get("applicantFullname") or ctx.get("fullname"))
    ctx_identity = _identity(ctx.get("applicantIdentityNumber") or ctx.get("identityNumber"))
    has_ctx = bool(ctx_name or ctx_identity)

    owner = _person(values, "ChuHoSo_")
    nop = _person(values, "NguoiNop_")
    nop_other = _has_person(nop)
    if theo_to_khai or not (has_ctx and nop_other and _matches(nop, ctx_name, ctx_identity)):
        nop = {}

    self_submit = None
    if theo_to_khai:
        self_submit = True
    elif has_ctx and _has_person(owner):
        self_submit = _matches(owner, ctx_name, ctx_identity)
    elif has_ctx and nop and not _has_person(owner):
        self_submit = True
    if self_submit and nop:
        owner = {key: owner.get(key) or nop.get(key) for key in _PERSON_KEYS}

    owner_name = clean_name(owner.get("HoTen"))
    owner_identity = _identity(owner.get("SoDinhDanh"))
    owner_birthday = _date(owner.get("NgaySinh"))
    owner_gender = _gender(owner.get("GioiTinh")) or gender_from_identity(owner_identity)
    owner_area = _area(owner.get("ThuongTru"))
    area_from_office = False
    if not owner_area:
        owner_area = _area(values.get("CoSo_TruSo"))
        area_from_office = bool(owner_area)

    # Người liên hệ trên văn bản đề nghị / danh mục hồ sơ: SĐT + email cá nhân của người đó.
    contact_name = clean_name(values.get("NguoiLienHe_HoTen"))
    contact_phone = _mobile(values.get("NguoiLienHe_DienThoai"))
    contact_email = _email(values.get("NguoiLienHe_Email"))
    contact_is_owner = bool(contact_name and owner_name and _same_person(contact_name, owner_name))
    contact_is_account = bool(contact_name and ctx_name and _same_person(contact_name, ctx_name))

    owner_phone = _mobile(values.get("ChuHoSo_DienThoai")) or (contact_phone if contact_is_owner else None)
    owner_email = (contact_email if contact_is_owner else None) or _email(values.get("CoSo_Email"))
    fax = _fax(values.get("CoSo_Fax"))

    # === Phần I — người nộp ===
    if self_submit:
        unlock: dict | None = None
        if theo_to_khai and (owner_name or owner_identity) and not (has_ctx and _matches(owner, ctx_name, ctx_identity)):
            unlock = {"enableInput": True}
            add("data[fullname]", owner_name, unlock)
            add("data[identityNumber]", owner_identity, unlock)
            if has_ctx:
                warnings.append(
                    f"Đang bật \"Lấy người nộp theo tờ khai\": Thông tin người nộp ghi theo chủ hồ sơ "
                    f"({owner_name or owner_identity}), khác tài khoản đăng nhập ({ctx_name or ctx_identity}) — kiểm "
                    "tra lại trước khi nộp."
                )
        if owner_birthday or not unlock:
            add("data[birthday]", owner_birthday)
        else:
            clear("data[birthday]")
        add("data[gender]", owner_gender)
        add("data[identityDate]", _date(owner.get("NgayCap")))
        add("data[idIssuePlace]", issuer(owner))
        add_area("data[province]", "data[district]", "data[address]", owner_area)
        add("data[phoneNumber]", owner_phone)
        add("data[email]", owner_email)
        add("data[fax]", fax)
    elif has_ctx:
        if nop:
            add("data[birthday]", _date(nop.get("NgaySinh")))
            add("data[gender]", _gender(nop.get("GioiTinh")))
            add("data[identityDate]", _date(nop.get("NgayCap")))
            add("data[idIssuePlace]", issuer(nop))
            add_area("data[province]", "data[district]", "data[address]", _area(nop.get("ThuongTru")))
        add("data[gender]", gender_from_identity(ctx_identity))
        if contact_is_account:
            add("data[phoneNumber]", contact_phone)
            add("data[email]", contact_email)
        add("data[fax]", fax)

    # === Phần II — chủ hồ sơ (luôn bỏ tích rồi ghi đè) ===
    add("data[isOwnerDossierCheck]", False)
    add("data[ownerFullname]", owner_name)
    add("data[ownerBirthday]", owner_birthday)
    add("data[ownerGender]", owner_gender)
    add("data[ownerIdentityNumber]", owner_identity)
    add("data[ownerIdentityDate]", _date(owner.get("NgayCap")))
    add("data[ownerIdIssuePlace]", issuer(owner))
    add_area("data[ownerProvince]", "data[ownerDistrict]", "data[ownerAddress]", owner_area)
    add("data[ownerPhoneNumber]", owner_phone)
    add("data[ownerEmail]", owner_email)
    add("data[ownerFax]", fax)
    add("data[ownerNation]", "Việt Nam" if owner_name or owner_identity else None)
    add("data[ghiChu]", note(values))

    # --- Cảnh báo ---
    if theo_to_khai:
        if nop_other and not _matches(_person(values, "NguoiNop_"), owner_name, owner_identity):
            warnings.append("Hồ sơ có CCCD của người khác chủ hồ sơ nhưng đang bật \"Lấy người nộp theo tờ khai\" — "
                            "Thông tin người nộp ghi theo chủ hồ sơ.")
        if not (owner_name or owner_identity):
            warnings.append("Bật \"Lấy người nộp theo tờ khai\" nhưng chưa đọc được chủ hồ sơ — Thông tin người nộp giữ "
                            "nguyên theo tài khoản, vui lòng kiểm tra.")
    elif not has_ctx:
        warnings.append(
            "Không đọc được tài khoản đang đăng nhập trên form — chưa điền mục Thông tin người nộp hồ sơ, vui lòng "
            "kiểm tra ngày sinh, giới tính, địa chỉ, số điện thoại người nộp."
        )
    elif self_submit is False:
        if not nop:
            warnings.append(
                "Người nộp (tài khoản đăng nhập) khác chủ hồ sơ nhưng hồ sơ không có CCCD của người nộp — vui lòng "
                "bổ sung Tỉnh/Phường xã, địa chỉ chi tiết (và ngày cấp, nơi cấp CCCD) của người nộp."
            )
        if not (contact_is_account and contact_phone):
            warnings.append("Nộp thay: số điện thoại người nộp (bắt buộc) không có trong giấy tờ — vui lòng nhập tay.")
    if not owner_name:
        warnings.append(
            "Không đọc được họ tên người đứng đầu / người đại diện theo pháp luật của cơ sở — mục Thông tin chủ hồ sơ "
            "còn trống."
        )
    if owner_name and not owner_identity:
        warnings.append(f"Chưa có số CCCD của chủ hồ sơ ({owner_name}) — vui lòng nhập tay ô CC/CCCD/CMND.")
    if owner_name and not owner_birthday:
        warnings.append(f"Chưa có ngày sinh của chủ hồ sơ ({owner_name}) — vui lòng nhập tay (bắt buộc).")
    if owner_name and area_from_office:
        warnings.append(
            "Hồ sơ không có CCCD của chủ hồ sơ — Tỉnh/Phường xã/Địa chỉ chi tiết của chủ hồ sơ đang lấy theo trụ sở cơ "
            "sở, vui lòng đối chiếu nơi thường trú trên CCCD."
        )
    elif owner_name and not owner_area:
        warnings.append(
            "Không đọc được nơi thường trú của chủ hồ sơ — vui lòng chọn Tỉnh/Phường xã và nhập địa chỉ chi tiết."
        )
    if owner_name and not owner_phone:
        warnings.append("Không tìm thấy số điện thoại DI ĐỘNG của chủ hồ sơ (bắt buộc, cổng không nhận số bàn) — vui lòng "
                        "nhập tay.")

    return out, warnings
