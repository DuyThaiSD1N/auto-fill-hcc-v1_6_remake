"""Map facts nguồn sang Form.io bước 1 cổng iGate Quảng Trị (chấp thuận điều chỉnh chủ trương đầu tư, 1.009646, nộp Ban
quản lý khu kinh tế).

Theo file Mapping_DieuChinhDuAnDauTu_TH1_DieuChinhChung_NhamDacDat_DVC_QuangTri_BQLKKT (cùng bộ ô với 1.009645):
- Phần I  người nộp  -> data[identityNumber/identityDate/identityAgency/fullname/birthday/gender/email/phoneNumber/
                         address/province/district]. Có giấy ủy quyền: bên được ủy quyền; không thì chủ hồ sơ.
- Phần II chủ hồ sơ  -> data[isOwnerDossier] (tự nộp: tích), data[isCheckPostOfficerQBH] (luôn tích), owner*,
                         province1/district1. Chủ hồ sơ = nhà đầu tư đề nghị điều chỉnh (luật vai theo mẫu ở schema).
- Phần III           -> data[noidungyeucaugiaiquyet] = "Đề nghị điều chỉnh Dự án <tên> (mã số dự án <mã>) theo <văn bản
                         chấp thuận>: <nội dung điều chỉnh>. Nhà đầu tư: <tên>." (cột "Dữ liệu mẫu" dòng 27).
Họ tên nhà đầu tư cá nhân nhập dạng thường như tài khoản DVC; tên doanh nghiệp giữ đúng chữ trên giấy. Dân tộc giữ mặc định
của cổng. Cổng đổ sẵn Phần I/II theo TÀI KHOẢN đăng nhập → ô chữ/ngày thiếu nguồn trả TRỐNG (tài khoản chính là người nộp
thì giữ Phần I).
"""

from __future__ import annotations

import re
from typing import Any

from app.pipelines.chap_thuan_chu_truong_dau_tu_ubnd_tinh_quang_tri.process.mapper import (
    _person,
    _project_name,
)
from app.pipelines.dang_ky_dat_dai_lan_dau_khanh_hoa.process.mapper import (
    _by_name,
    _province,
    _text,
    _ward,
    account_is_applicant,
    submitter_is_declarant,
)
from app.pipelines.giao_thue_chuyen_muc_dich_dat_quang_tri.process.mapper import (
    BLANK_PART_ONE,
    BLANK_PART_TWO,
    REQUIRED_BLANK,
    authorized,
)

from .schema import UI_COMP_BY_NAME

NOI_DUNG_THU_TUC = "Đề nghị điều chỉnh"
# Đuôi cơ quan ban hành sau số / ngày văn bản: "… ngày 18/09/2024 của Ủy ban nhân dân tỉnh Quảng Bình (nay là …)".
_CO_QUAN_BAN_HANH = re.compile(r"\s*,?\s+của\s+(ủy|uỷ|ubnd|ban\s|bộ\s|sở\s|thủ\s+tướng|chủ\s+tịch|cơ\s+quan).*$",
                               re.IGNORECASE)
_MA_SO = re.compile(r"(?i)^(mã\s+số\s+dự\s+án|mã\s+dự\s+án)\s*:?\s*")


def _one_line(value: Any) -> str:
    return " ".join((_text(value) or "").split())


def _ma_so(value: Any) -> str | None:
    text = _MA_SO.sub("", _one_line(value)).strip(" .;,:")
    return text or None


def _van_ban(value: Any) -> str | None:
    text = re.sub(r"(?i)^(theo|tại|được quy định tại)\s+", "", _one_line(value))
    text = _CO_QUAN_BAN_HANH.sub("", text)
    text = re.sub(r"(?i)[,;]?\s*mã\s+số\s+dự\s+án.*$", "", text).strip(" .;,:")
    if not text:
        return None
    return text[:1].upper() + text[1:]


def _noi_dung(value: Any) -> str | None:
    text = _one_line(value).strip(" .;,:")
    # Ghép sau dấu hai chấm → viết thường đầu câu ("Tăng tổng vốn …" -> "tăng tổng vốn …"); giữ chữ viết tắt in hoa.
    if len(text) > 1 and text[0].isupper() and text[1].islower():
        text = text[0].lower() + text[1:]
    return text or None


def trich_yeu(values: dict, investor: str | None) -> str:
    """Nội dung giải quyết: "Đề nghị điều chỉnh Dự án … (mã số dự án …) theo …: …. Nhà đầu tư: …."."""
    ten = _project_name(values.get("DuAn_Ten"))
    text = f"{NOI_DUNG_THU_TUC} Dự án {ten}" if ten else f"{NOI_DUNG_THU_TUC} dự án đầu tư"
    ma_so = _ma_so(values.get("DuAn_MaSo"))
    if ma_so:
        text += f" (mã số dự án {ma_so})"
    van_ban = _van_ban(values.get("DuAn_VanBanChapThuan"))
    if van_ban:
        text += f" theo {van_ban}"
    noi_dung = _noi_dung(values.get("DuAn_NoiDungDieuChinh"))
    if noi_dung:
        text += f": {noi_dung}"
    text += "."
    if investor:
        text += f" Nhà đầu tư: {investor}."
    return text


def enrich(fields: list[dict], options: dict | None = None) -> tuple[list[dict], list[str]]:
    values = _by_name(fields)
    out: list[dict] = []
    warnings: list[str] = []
    seen: set[str] = set()

    def add(name: str, value: Any) -> None:
        if name in seen or value in (None, "", {}, []):
            return
        out.append({"name": name, "comp": UI_COMP_BY_NAME[name], "value": value})
        seen.add(name)

    def add_person(owner_block: bool, who: dict[str, Any]) -> None:
        names = {"number": "identityNumber", "issued": "identityDate", "issuer": "identityAgency", "name": "fullname",
                 "birthday": "birthday", "gender": "gender", "email": "email", "phone": "phoneNumber"}
        for key, field in names.items():
            add(f"data[owner{field[:1].upper()}{field[1:]}]" if owner_block else f"data[{field}]", who[key])
        area = who["area"]
        # Chỉ có tỉnh mà thiếu cả phường/xã lẫn chi tiết thì nhiều khả năng là tỉnh đoán -> bỏ cả cụm.
        if area and (_text(area.get("xa")) or _text(area.get("diaChi"))):
            suffix = "1" if owner_block else ""
            add(f"data[province{suffix}]", _province(area))
            add(f"data[district{suffix}]", _ward(area))
            add("data[ownerAddress]" if owner_block else "data[address]", _text(area.get("diaChi")))

    owner = _person(values, "ChuHoSo")
    is_authorized = authorized(values) and not submitter_is_declarant(options, owner["name"])
    applicant = _person(values, "NguoiNop") if is_authorized else owner
    if not owner["name"]:
        warnings.append("Thiếu tên nhà đầu tư (chủ hồ sơ) — không đọc được mục nhà đầu tư đề nghị điều chỉnh trên Văn bản đề "
                        "nghị điều chỉnh dự án đầu tư.")
    if is_authorized and not applicant["phone"]:
        warnings.append("Giấy ủy quyền không ghi số điện thoại của người nộp — ô 'Điện thoại liên hệ' (bắt buộc) để trống "
                        "cho người nộp tự nhập; số trên Văn bản đề nghị là của nhà đầu tư.")

    # --- Phần I: người nộp; Phần II: chủ hồ sơ ---
    add_person(False, applicant)
    add("data[isOwnerDossier]", not is_authorized)
    add("data[isCheckPostOfficerQBH]", True)
    add_person(True, owner)

    # --- Phần III: trích yếu hồ sơ ---
    add("data[noidungyeucaugiaiquyet]", trich_yeu(values, owner["name"]))

    # Ô chữ/ngày thiếu nguồn -> TRỐNG (cổng đổ sẵn theo tài khoản); tài khoản chính là người nộp thì giữ Phần I.
    keep_part_one = account_is_applicant(options, applicant["number"])
    for name in BLANK_PART_ONE + BLANK_PART_TWO:
        if name in seen or (keep_part_one and name in BLANK_PART_ONE):
            continue
        item = {"name": name, "comp": UI_COMP_BY_NAME[name], "value": "", "clear": True}
        if name in REQUIRED_BLANK:
            item["markEmpty"] = True
        out.append(item)
        seen.add(name)
    return out, warnings
