"""Map facts nguồn sang Form.io bước 1 cổng iGate Quảng Trị (chấp thuận chủ trương đầu tư, 1.009645, Sở Tài chính).

Theo file Mapping_ChapThuanChuTruongDauTu_NDTDeXuat_NhamDacDat_DVC_QuangTri_STC:
- Phần I  người nộp  -> data[identityNumber/identityDate/identityAgency/fullname/birthday/gender/email/phoneNumber/
                         address/province/district]. Có giấy ủy quyền: bên được ủy quyền; không thì nhà đầu tư (chủ hồ sơ).
- Phần II chủ hồ sơ  -> data[isOwnerDossier] (tự nộp: tích), data[isCheckPostOfficerQBH] (luôn tích: người nộp là nhà đầu
                         tư / bên được ủy quyền, không phải cán bộ bưu điện), owner*, province1/district1.
- Phần III           -> data[noidungyeucaugiaiquyet] = "Đề nghị chấp thuận chủ trương đầu tư [đồng thời chấp thuận nhà
                         đầu tư] dự án <tên dự án> tại <địa điểm>" (cột "Dữ liệu mẫu" dòng 27; bỏ phần ngoặc "(địa điểm
                         nằm ngoài khu công nghiệp …)").
Họ tên nhà đầu tư cá nhân nhập dạng thường như tài khoản DVC ("NHÂM ĐẮC ĐẠT" -> "Nhâm Đắc Đạt", điểm cần xác nhận 5); tên
doanh nghiệp / cơ quan giữ đúng chữ trên giấy. Dân tộc (ndkethnicId/ethnicId1) giữ mặc định của cổng. Cổng đổ sẵn Phần I/II
theo TÀI KHOẢN đăng nhập → ô chữ/ngày thiếu nguồn trả TRỐNG (tài khoản chính là người nộp thì giữ Phần I).
"""

from __future__ import annotations

import re
from typing import Any

from app.pipelines.dang_ky_dat_dai_lan_dau_khanh_hoa.process.mapper import (
    _ORG_MARKERS,
    _by_name,
    _fold,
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
    person,
)

from .schema import UI_COMP_BY_NAME

NOI_DUNG_THU_TUC = "Đề nghị chấp thuận chủ trương đầu tư"
_DONG_THOI = " đồng thời chấp thuận nhà đầu tư"
_CO_QUAN = ("uy ban", "ubnd", "so ", "ban quan ly", "trung tam")
# Phần ngoặc cuối địa điểm chỉ ghi chú vị trí ("(địa điểm nằm ngoài khu công nghiệp, khu chế xuất …)") → bỏ khỏi trích yếu.
_GHI_CHU_VI_TRI = ("dia diem", "khu cong nghiep", "khu che xuat", "khu kinh te", "khu cong nghe")
_NGOAC_CUOI = re.compile(r"\s*\(([^()]*)\)\s*[.;,]?\s*$")
_CO = ("co", "yes", "true", "x", "dong thoi")


def is_organization(name: Any) -> bool:
    folded = _fold(name)
    return bool(folded) and (any(marker in folded for marker in _ORG_MARKERS)
                             or any(folded.startswith(marker) for marker in _CO_QUAN))


def display_name(value: Any) -> str | None:
    """Họ tên cá nhân in hoa trên CCCD -> dạng thường như tài khoản; tên tổ chức / cơ quan giữ nguyên chữ trên giấy."""
    text = _text(value)
    if not text:
        return None
    text = " ".join(text.split())
    return text.title() if text.isupper() and not is_organization(text) else text


def _project_name(value: Any) -> str | None:
    text = " ".join((_text(value) or "").split()).strip(" .;,")
    text = re.sub(r"(?i)^dự\s+án\s*:?\s*", "", text)
    return text or None


def _project_place(value: Any) -> str | None:
    text = " ".join((_text(value) or "").split()).strip(" .;,")
    text = re.sub(r"(?i)^tại\s+", "", text)
    while True:
        match = _NGOAC_CUOI.search(text)
        if not match or not any(marker in _fold(match.group(1)) for marker in _GHI_CHU_VI_TRI):
            break
        text = text[:match.start()].strip(" .;,")
    # Danh từ chung đứng đầu ("Thửa đất số …", "Lô đất …") viết thường khi nối sau "tại".
    if re.match(r"(?i)^(thửa|lô)\b", text):
        text = text[:1].lower() + text[1:]
    return text or None


def trich_yeu(values: dict) -> str:
    """Nội dung giải quyết: "Đề nghị chấp thuận chủ trương đầu tư [đồng thời chấp thuận nhà đầu tư] dự án … tại …"."""
    text = NOI_DUNG_THU_TUC
    if _fold(values.get("DuAn_DongThoiChapThuanNhaDauTu")) in _CO:
        text += _DONG_THOI
    ten, dia_diem = _project_name(values.get("DuAn_Ten")), _project_place(values.get("DuAn_DiaDiem"))
    if ten:
        text += f" dự án {ten}"
    if dia_diem:
        text += f" tại {dia_diem}"
    return text


def _person(values: dict, role: str) -> dict[str, Any]:
    return {**person(values, role), "name": display_name(values.get(f"{role}_HoTen"))}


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
        warnings.append("Thiếu tên nhà đầu tư (chủ hồ sơ) — không đọc được mục 'Thông tin về nhà đầu tư' của Văn bản đề "
                        "nghị thực hiện dự án đầu tư.")
    if is_authorized and not applicant["phone"]:
        warnings.append("Giấy ủy quyền không ghi số điện thoại của người nộp — ô 'Điện thoại liên hệ' (bắt buộc) để trống "
                        "cho người nộp tự nhập; số trên Văn bản đề nghị là của nhà đầu tư.")

    # --- Phần I: người nộp; Phần II: chủ hồ sơ ---
    add_person(False, applicant)
    add("data[isOwnerDossier]", not is_authorized)
    add("data[isCheckPostOfficerQBH]", True)
    add_person(True, owner)

    # --- Phần III: trích yếu hồ sơ ---
    add("data[noidungyeucaugiaiquyet]", trich_yeu(values))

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
