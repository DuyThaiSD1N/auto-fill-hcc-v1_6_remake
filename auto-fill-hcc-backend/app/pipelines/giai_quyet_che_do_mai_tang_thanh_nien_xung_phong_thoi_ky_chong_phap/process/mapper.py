"""Map người nhận trợ cấp, người nộp và thanh niên xung phong đã chết sang Form.io cổng Bộ Nội vụ (2.002308).

Bước 1 có HAI form Form.io trên cùng trang: form Người nộp / Chủ hồ sơ và eForm mẫu khai. eForm dùng lại key của khối
Người nộp:
- data[fullname] / data[birthday] / data[identityNumber] / data[identityDate] → khối "Thông tin cá nhân/tổ chức nhận trợ
  cấp mai táng" (= chủ hồ sơ), occurrence 1 (cổng kéo sẵn ngày sinh tài khoản vào đây → luôn ghi đè);
- data[province] → ô "Do BHYT Tỉnh/thành phố" của thẻ BHYT thanh niên xung phong, occurrence 1.
Khối Người nộp luôn occurrence 0. Ô riêng eForm: data[HoTenTNXP] … data[NoiCapTNXP], data[NgayChetTNXP], giấy chứng tử
data[gkt*], thẻ BHYT data[bhyt*] (chỉ Mẫu 03 — TH b Mẫu 04 không hưởng BHYT thì bỏ trống), data[LoaiGiayToNTC],
data[identityAgency], data[QuanHe].

Chủ hồ sơ = cá nhân nhận trợ cấp mai táng. Người nộp theo formContext (tài khoản): khớp người nhận → tự nộp (tích "Người
nộp hồ sơ là chủ hồ sơ"); khác → chỉ lấy CCCD khớp tài khoản (NguoiNop_*). ⚑ Cài đặt "Lấy người nộp theo tờ khai"
(`options.submitterMode="owner_as_submitter"`): người nộp = người nhận trợ cấp; khác tài khoản thì Họ tên + CCCD khối
Người nộp phát kèm enableInput, không có ngày sinh thì xoá ngày sinh của tài khoản.

Giới tính: cổng chọn sẵn "Nữ" ở khối Người nộp / Chủ hồ sơ → luôn phát giới tính đọc được (hoặc suy từ số định danh).
"""

from __future__ import annotations

import re
from typing import Any

from app.pipelines._shared import fold as _fold
from app.pipelines._shared.area_remap import province_label, remap_area
from app.pipelines.chia_tach_sap_nhap_hop_nhat_hoi_cap_tinh.process.mapper import _person_matches
from app.pipelines.cong_nhan_che_do_khang_chien_nhiem_chat_doc_hoa_hoc.process.mapper import _issuer_name
from app.pipelines.dang_ky_bien_dong_chia_tach_hop_nhat_sap_nhap_to_chuc_cap_gcn_tung_thua.process.mapper import (
    _by_name,
    _date,
    _gender_from_identity,
    _identity,
    _text,
)
from app.pipelines.giai_quyet_che_do_mai_tang_cuu_chien_binh_2002307.process.mapper import (
    OWNER_AS_SUBMITTER,
    _agency,
    _person,
    _place,
    _relation,
)
from app.pipelines.giai_quyet_che_do_mai_tang_thanh_nien_xung_phong_thoi_ky_chong_phap.process.schema import (
    MAX_HO_SO_ROWS,
    UI_COMP_BY_NAME,
)

__all__ = ["OWNER_AS_SUBMITTER", "enrich"]

MAU_03 = "03"
MAU_04 = "04"
_BAN_KHAI = ("Bản khai của cá nhân hoặc tổ chức đề nghị giải quyết chế độ trợ cấp mai táng đối với thanh niên xung phong "
             "đã chết")
BAN_KHAI = {
    MAU_03: f"{_BAN_KHAI} (Mẫu số 03 Thông tư số 21/2026/TT-BNV)",
    MAU_04: f"{_BAN_KHAI} (Mẫu số 04 Thông tư số 21/2026/TT-BNV)",
    "": _BAN_KHAI,
}
CAN_CUOC = "Thẻ căn cước công dân"
CHUNG_MINH = "Giấy Chứng minh nhân dân"
_SO_RE = re.compile(r"^(?:số|so)\s*[:.]?\s*", re.IGNORECASE)
_SKIP_PAPERS = ("can cuoc", "cccd", "cmnd", "chung minh nhan dan", "tiep nhan ho so", "hen tra ket qua")


def mau_ban_khai(values: dict) -> str:
    """"03" / "04" / "" — LLM đọc số mẫu; vắng thì suy từ thẻ BHYT (chỉ Mẫu 03) / bảng hồ sơ kèm theo."""
    digits = re.sub(r"\D", "", str(_text(values.get("MauBanKhai")) or ""))
    if digits.endswith("3"):
        return MAU_03
    if digits.endswith("4"):
        return MAU_04
    if _text(values.get("TNXP_SoTheBHYT")):
        return MAU_03
    papers = " ".join(_fold(str(item.get("tenGiayTo") if isinstance(item, dict) else item))
                      for item in values.get("HoSoDinhKem") or [] if item)
    if "mau so 04" in papers or "mau 04" in papers or "xac nhan la thanh nien xung phong" in papers \
            or "giay chung nhan la thanh nien xung phong" in papers:
        return MAU_04
    if "mau so 03" in papers or "mau 03" in papers:
        return MAU_03
    return ""


def _id_kind(identity: str | None) -> str | None:
    """Loại giấy tờ tùy thân theo độ dài số: 12 chữ số = căn cước, 9 chữ số = CMND."""
    if not identity:
        return None
    return CAN_CUOC if len(identity) == 12 else CHUNG_MINH if len(identity) == 9 else None


def _death_number(value: Any) -> str | None:
    """Ô "Theo giấy khai tử số": chỉ số hiệu ("215/TLKT"), bỏ "Số:" / tên loại giấy LLM chép kèm."""
    text = _text(value)
    if not text:
        return None
    text = re.sub(r"^(?:trích lục khai tử|giấy chứng tử|giấy báo tử)\s*", "", text, flags=re.IGNORECASE)
    return _SO_RE.sub("", text).strip() or None


def _bhyt_number(value: Any) -> str | None:
    text = re.sub(r"[\s.\-]+", "", str(_text(value) or "")).upper()
    return text or None


def _bhyt_province(value: Any) -> str | None:
    """Tỉnh cấp thẻ BHYT — thẻ cấp trước sáp nhập 2025 ghi tỉnh cũ → đổi sang tỉnh hiện hành."""
    text = _text(value)
    if not text:
        return None
    text = re.sub(r"^.*?bảo hiểm (?:y tế|xã hội)\s*", "", text, flags=re.IGNORECASE).strip() or text
    remapped = remap_area({"quocGia": "Việt Nam", "tinh": text, "xa": "", "diaChi": ""}) or {}
    return province_label(_text(remapped.get("tinh")) or text)


def _papers(value: Any, mau: str) -> list[tuple[str, str]]:
    """(tên giấy, loại bản) — bản khai đúng mẫu luôn đứng đầu, không lặp, không đưa CCCD / giấy tiếp nhận hồ sơ."""
    out: list[tuple[str, str]] = [(BAN_KHAI[mau], "Bản chính")]
    for item in value if isinstance(value, list) else []:
        if isinstance(item, dict):
            name = _text(item.get("tenGiayTo") or item.get("ten") or item.get("name"))
            kind = _text(item.get("loaiBan") or item.get("loai"))
        else:
            name, kind = _text(item), None
        folded = _fold(name)
        if not name or folded.startswith("ban khai") or any(k in folded for k in _SKIP_PAPERS):
            continue
        kind = "Bản sao" if (kind and "sao" in _fold(kind)) or folded.startswith("ban sao") else "Bản chính"
        if all(folded != _fold(n) for n, _ in out):
            out.append((name, kind))
    return out


def _ghi_chu(tnxp: dict, death_day: str | None, recipient: dict, relation: str | None) -> str | None:
    if not tnxp["name"]:
        return None
    detail = ", ".join(p for p in (f"sinh {tnxp['birthday']}" if tnxp["birthday"] else "",
                                   f"chết ngày {death_day}" if death_day else "") if p)
    text = f"Đề nghị giải quyết chế độ trợ cấp mai táng đối với thanh niên xung phong thời kỳ chống Pháp {tnxp['name']}"
    if detail:
        text += f" ({detail})"
    if recipient["name"]:
        text += f"; người nhận trợ cấp: {recipient['name']}" + (f" – {relation.lower()}" if relation else "")
    return text


def enrich(fields: list[dict], options: dict | None = None) -> tuple[list[dict], list[str]]:
    values = _by_name(fields)
    out: list[dict] = []
    warnings: list[str] = []
    seen: set[tuple[str, int | None]] = set()

    def add(name: str, value, *, occurrence: int | None = None, extra: dict | None = None) -> None:
        key = (name, occurrence)
        if key in seen or value in (None, "", {}, []) or name not in UI_COMP_BY_NAME:
            return
        field = {"name": name, "comp": UI_COMP_BY_NAME[name], "value": value, **(extra or {})}
        if occurrence is not None:
            field["occurrence"] = occurrence
        out.append(field)
        seen.add(key)

    def clear(name: str, *, occurrence: int | None = None) -> None:
        # Cổng đổ sẵn giá trị của tài khoản VNeID, không phải của người theo tờ khai → xoá trắng + tô đỏ.
        key = (name, occurrence)
        if key in seen or name not in UI_COMP_BY_NAME:
            return
        field = {"name": name, "comp": UI_COMP_BY_NAME[name], "value": "", "clear": True, "markEmpty": True}
        if occurrence is not None:
            field["occurrence"] = occurrence
        out.append(field)
        seen.add(key)

    def add_area(province: str, commune: str, detail: str, area: dict | None, *, occurrence: int | None = None):
        if not area:
            return
        add(province, province_label(area.get("tinh")), occurrence=occurrence)
        add(commune, _text(area.get("xa")), occurrence=occurrence)
        add(detail, _text(area.get("diaChi")), occurrence=occurrence)

    ctx = (options or {}).get("formContext") or {}
    ctx_name = _text(ctx.get("applicantFullname") or ctx.get("fullname"))
    ctx_identity = _identity(ctx.get("applicantIdentityNumber") or ctx.get("identityNumber"))
    has_ctx = bool(ctx_name or ctx_identity)
    theo_to_khai = str((options or {}).get("submitterMode") or "") == OWNER_AS_SUBMITTER

    mau = mau_ban_khai(values)
    owner = _person(values, "ChuHoSo_")
    owner_home = _place(values.get("ChuHoSo_NoiThuongTru"))
    relation = _relation(values.get("ChuHoSo_QuanHe"))
    submitter = _person(values, "NguoiNop_")
    tnxp = _person(values, "TNXP_")
    tnxp_id_date = _date(values.get("TNXP_NgayCapGiayTo"))
    tnxp_issuer = _issuer_name(values.get("TNXP_NoiCapGiayTo"))
    death_day = _date(values.get("TNXP_NgayChet"))
    organization = _text(values.get("ToChucNhan_Ten"))
    if organization and _fold(organization).startswith("khong"):
        organization = None
    has_owner = bool(owner["name"] or owner["identity"])

    def matches_account(person: dict) -> bool:
        return has_ctx and bool(person["name"] or person["identity"]) and _person_matches(
            person["name"], person["identity"], ctx_name, ctx_identity)

    owner_matches_account = matches_account(owner)
    # Theo tờ khai: người nộp luôn là người nhận trợ cấp (cần đọc được người đó), không xét CCCD khác.
    owner_submits = owner_matches_account or (theo_to_khai and has_owner)
    nop, nop_home = (owner, owner_home) if owner_submits else (
        (submitter, _place(values.get("NguoiNop_NoiCuTru"))) if not theo_to_khai and matches_account(submitter)
        else (None, None))

    # --- Phần I: người nộp (occurrence 0; cổng khoá họ tên / CCCD theo tài khoản) ---
    if has_ctx or theo_to_khai:
        add("data[isOwnerDossierCheck]", owner_submits)
    if owner_submits and not owner_matches_account:
        unlock = {"enableInput": True}
        add("data[fullname]", owner["name"], occurrence=0, extra=unlock)
        add("data[identityNumber]", owner["identity"], occurrence=0, extra=unlock)
        if owner["birthday"]:
            add("data[birthday]", owner["birthday"], occurrence=0, extra=unlock)
        else:
            clear("data[birthday]", occurrence=0)
        if has_ctx:
            warnings.append(f"Đang bật \"Lấy người nộp theo tờ khai\": phần người nộp ghi theo người nhận trợ cấp mai "
                            f"táng ({owner['name'] or owner['identity']}), khác tài khoản đăng nhập "
                            f"({ctx_name or ctx_identity}) — kiểm tra lại trước khi nộp.")
    if nop:
        add("data[gender]", nop["gender"], occurrence=0)
        add("data[identityDate]", nop["id_date"], occurrence=0)
        add("data[idIssuePlace]", nop["issuer"])
        add_area("data[province]", "data[district]", "data[address]", nop_home, occurrence=0)
        add("data[phoneNumber]", nop["phone"])
    if not theo_to_khai:
        # Cổng chọn sẵn "Nữ": không đọc được người nộp vẫn sửa theo chữ số giới tính trong CCCD tài khoản.
        add("data[gender]", _gender_from_identity(ctx_identity), occurrence=0)

    # --- Phần II: chủ hồ sơ = cá nhân nhận trợ cấp mai táng ---
    if has_owner:
        add("data[chonDoiTuong1]", "Cá nhân")
        add("data[ownerFullname]", owner["name"])
        add("data[ownerBirthday]", owner["birthday"])
        add("data[ownerGender]", owner["gender"])
        add("data[ownerIdentityNumber]", owner["identity"])
        add("data[ownerIdentityDate]", owner["id_date"])
        add("data[ownerIdIssuePlace]", owner["issuer"])
        add_area("data[ownerProvince]", "data[ownerDistrict]", "data[ownerAddress]", owner_home)
        add("data[ownerPhoneNumber]", owner["phone"])
        add("data[ownerNation]", "Việt Nam")
    add("data[ghiChu]", _ghi_chu(tnxp, death_day, owner, relation))

    # --- Hồ sơ kèm theo gồm ---
    for index, (name, kind) in enumerate(_papers(values.get("HoSoDinhKem"), mau)[:MAX_HO_SO_ROWS]):
        add(f"data[hoSoDinhKem][{index}][textField1]", name)
        add(f"data[hoSoDinhKem][{index}][textField2]", kind)

    # --- Phần III: thanh niên xung phong đã chết ---
    add("data[HoTenTNXP]", tnxp["name"])
    add("data[NgaySinhTNXP]", tnxp["birthday"])
    add("data[LoaiGiayToTNXP]", _id_kind(tnxp["identity"]))
    add("data[SoGiayToTNXP]", tnxp["identity"])
    add("data[NgayCapTNXP]", tnxp_id_date)
    add("data[NoiCapTNXP]", tnxp_issuer)
    add("data[NgayChetTNXP]", death_day)
    add("data[gktSo]", _death_number(values.get("TNXP_SoGiayChungTu")))
    add("data[gktNgay]", _date(values.get("TNXP_NgayCapGiayChungTu")))
    add("data[gktCoQuanCap]", _agency(values.get("TNXP_NoiCapGiayChungTu")))
    if mau != MAU_04:  # Mẫu 04: thanh niên xung phong không hưởng BHYT theo QĐ 170 → để trống khối thẻ BHYT.
        add("data[bhytSo]", _bhyt_number(values.get("TNXP_SoTheBHYT")))
        add("data[province]", _bhyt_province(values.get("TNXP_TinhCapBHYT")), occurrence=1)
        add("data[bhytNgayCap]", _date(values.get("TNXP_NgayCapBHYT")))

    # --- Phần IV: cá nhân nhận trợ cấp mai táng (= chủ hồ sơ); key trùng khối Người nộp → occurrence 1 ---
    if has_owner:
        add("data[fullname]", owner["name"], occurrence=1)
        if owner["birthday"]:
            add("data[birthday]", owner["birthday"], occurrence=1)
        else:
            clear("data[birthday]", occurrence=1)  # cổng kéo sẵn ngày sinh tài khoản vào ô này
        add("data[LoaiGiayToNTC]", _id_kind(owner["identity"]))
        add("data[identityNumber]", owner["identity"], occurrence=1)
        add("data[identityDate]", owner["id_date"], occurrence=1)
        add("data[identityAgency]", owner["issuer"])
        add("data[QuanHe]", relation)

    # --- Cảnh báo ---
    if organization and not owner["name"]:
        warnings.append(f"Bản khai ghi tổ chức nhận trợ cấp ({organization}) — vui lòng chọn \"Tổ chức/Doanh nghiệp\" và "
                        "nhập tay phần chủ hồ sơ, cá nhân/tổ chức nhận trợ cấp.")
    elif not owner["name"] or not owner["identity"]:
        warnings.append("Chưa đọc được họ tên / số định danh người nhận trợ cấp mai táng trên bản khai — vui lòng nhập "
                        "tay phần chủ hồ sơ và cá nhân nhận trợ cấp.")
    if has_owner and not owner_home:
        warnings.append("Hồ sơ không có CCCD người nhận trợ cấp nên chưa có nơi cư trú — vui lòng chọn Tỉnh/TP, Phường/Xã, "
                        "địa chỉ ở phần chủ hồ sơ.")
    if has_owner and not owner["phone"]:
        warnings.append("Hồ sơ không ghi số điện thoại người nhận trợ cấp — ô SĐT (bắt buộc) vui lòng nhập tay.")
    if has_owner and not owner["issuer"]:
        warnings.append("Chưa có nơi cấp giấy tờ tùy thân của người nhận trợ cấp (CCCD) — ô \"Nơi cấp\" (bắt buộc) ở "
                        "phần cá nhân nhận trợ cấp vui lòng chọn tay.")
    if not tnxp["name"]:
        warnings.append("Chưa đọc được họ tên thanh niên xung phong đã chết (bản khai / trích lục khai tử) — vui lòng "
                        "nhập tay.")
    if not death_day:
        warnings.append("Chưa đọc được ngày chết của thanh niên xung phong (trích lục khai tử) — vui lòng nhập tay.")
    if mau == MAU_03 and not _text(values.get("TNXP_SoTheBHYT")):
        warnings.append("Bản khai Mẫu số 03 nhưng chưa đọc được số thẻ BHYT của thanh niên xung phong — vui lòng nhập tay.")
    if theo_to_khai:
        if not nop:
            warnings.append("Bật \"Lấy người nộp theo tờ khai\" nhưng chưa đọc được người nhận trợ cấp trên bản khai — "
                            "chưa điền phần người nộp, vui lòng nhập tay.")
    elif not has_ctx:
        warnings.append("Không đọc được tài khoản đang đăng nhập trên form — chưa điền phần người nộp, vui lòng kiểm tra.")
    elif not nop:
        warnings.append("Người nộp khác người nhận trợ cấp và hồ sơ không có CCCD của người nộp — vui lòng tự nhập ngày "
                        "cấp, nơi cấp, địa chỉ, số điện thoại của người nộp.")
    return out, warnings
