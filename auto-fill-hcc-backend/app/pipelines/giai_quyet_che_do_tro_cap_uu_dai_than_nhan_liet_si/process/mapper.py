"""Map fact Bản khai Mẫu 05 + CCCD + Bằng "Tổ quốc ghi công" + giấy tờ thân nhân sang Form.io của thủ tục 1.010801.

Phần I / Phần II cùng tập ô và cùng hai chế độ người nộp với cấp trích lục hồ sơ người có công nên bọc mapper đó
(cap_trich_luc_sao_ho_so_nguoi_co_cong.process.mapper): mốc tài khoản đăng nhập quyết định tự nộp / nộp thay; bật "Lấy
người nộp theo tờ khai" (options.submitterMode="owner_as_submitter") thì Phần I ghi theo người khai kể cả ô khoá
(enableInput), tích "Người nộp hồ sơ là chủ hồ sơ". Khác theo file mapping của thủ tục này:
- Nơi thường trú lấy Mẫu 05 (địa danh hiện hành) TRƯỚC CCCD (thẻ in địa danh trước sắp xếp) như 1.010833.
- eForm Mẫu 05 nằm cùng trang và dùng LẠI tên ô người khai của Phần I → Phần I phát ``occurrence`` 0, eForm ``occurrence``
  1. Người khai eForm = chủ hồ sơ; Quê quán "Số nhà, đường" (bắt buộc) chỉ có tới cấp xã → ghi địa danh cũ của dòng Quê
  quán ("xã A, huyện B, tỉnh C"), không có thì "xã, tỉnh". Quê quán liệt sĩ "Số nhà, đường" ghi "Trước đây: …" khi Mẫu 05
  có địa danh cũ.
- Bảng thân nhân dataGrid chép nguyên văn từng ô Mẫu 05; ô "Ngày tháng năm sinh" là lịch → chỉ phát khi đủ ngày, dòng chỉ
  có năm sinh để trống + cảnh báo.
- data[ghiChu]: "Hồ sơ đề nghị giải quyết chế độ ưu đãi thân nhân liệt sĩ <liệt sĩ> (Bằng TQGC số …, QĐ … ngày …). Người
  khai: <người khai> (<quan hệ>). Kèm: <giấy tờ chứng minh>."
- Bảng "Hồ sơ kèm theo gồm": Bản khai Mẫu 05 (Bản chính), bản sao chứng thực Bằng, từng giấy tờ chứng minh, CCCD.
"""

from __future__ import annotations

import re
from typing import Any

from app.pipelines._shared.area_remap import province_label
from app.pipelines.cap_trich_luc_sao_ho_so_nguoi_co_cong.process import mapper as trich_luc
from app.pipelines.dang_ky_bien_dong_chia_tach_hop_nhat_sap_nhap_to_chuc_cap_gcn_tung_thua.process.mapper import (
    _area,
    _by_name,
    _date,
    _fold,
    _identity,
    _same_name,
    _text,
)

from .schema import MAX_HO_SO_ROWS, MAX_THAN_NHAN, SHARED_NAMES, UI_COMP_BY_NAME

BAN_KHAI_TITLE = "Bản khai tình hình thân nhân liệt sĩ (Mẫu số 05)"
NOI_DUNG = "Hồ sơ đề nghị giải quyết chế độ ưu đãi thân nhân liệt sĩ"
_HO_SO = "data[hoSoDinhKem]"
_AREA_FACTS = ("Don_NoiThuongTru", "Person1_NoiCuTru", "NguoiNop_NoiCuTru", "Don_QueQuan", "LietSi_QueQuan")
_FULL_DATE = re.compile(r"\b\d{1,2}[/.-]\d{1,2}[/.-]\d{4}\b")


def _with_detail_key(item: dict) -> dict:
    """Compact prompt trả chi tiết dưới xã ở "chiTietDuoiXa"; helper _area dùng chung chỉ đọc "diaChi"."""
    value = item.get("value")
    if item.get("name") in _AREA_FACTS and isinstance(value, dict) and value.get("chiTietDuoiXa") \
            and not value.get("diaChi"):
        return {**item, "value": {**value, "diaChi": value["chiTietDuoiXa"]}}
    return item


def _display_name(value: str | None) -> str | None:
    """"TRẦN THỊ A" -> "Trần Thị A" cho câu ghi chú / tên giấy tờ; tên đã viết thường giữ nguyên."""
    return value.title() if value and value.isupper() else value


def _yes(value: Any) -> bool:
    return _fold(_text(value) or "").startswith(("co", "true", "x", "yes"))


def _lower_first(text: str) -> str:
    return text[:1].lower() + text[1:]


def _place_line(area: dict | None) -> str | None:
    if not area:
        return None
    return ", ".join(part for part in (_text(area.get("xa")), province_label(area.get("tinh"))) if part) or None


def _item(item: Any, *keys: str) -> str | None:
    if not isinstance(item, dict):
        return None
    return next((_text(item.get(key)) for key in keys if _text(item.get(key))), None)


def _rows(value: Any) -> list[dict]:
    return [item for item in value if isinstance(item, dict)] if isinstance(value, list) else []


def _kind(value: Any) -> str:
    folded = _fold(value)
    if "chung thuc" in folded:
        return "Bản sao chứng thực"
    if "sao" in folded:
        return "Bản sao"
    return "Bản chính"


def bang_text(values: dict) -> str | None:
    """"Bằng “Tổ quốc ghi công” số 01234, QĐ 1234/QĐ-TTg ngày 15/10/2026" (thiếu phần nào bỏ phần đó)."""
    number, decision = _text(values.get("LietSi_SoBang")), _text(values.get("LietSi_SoQuyetDinh"))
    if not (number or decision):
        return None
    issued = _date(values.get("LietSi_NgayQuyetDinh"))
    parts = [f"Bằng TQGC số {number}" if number else "Bằng TQGC"]
    if decision:
        parts.append(f"QĐ {decision}" + (f" ngày {issued}" if issued else ""))
    return ", ".join(parts)


def evidence_rows(values: dict) -> list[tuple[str, str]]:
    out = []
    for item in _rows(values.get("HoSo_GiayTo")):
        title = _item(item, "ten", "tenGiayTo", "name")
        folded = _fold(title)
        if not title or "mau so 05" in folded or "to quoc ghi cong" in folded and "bang" in folded \
                or "can cuoc" in folded:
            continue
        out.append((title, _kind(_item(item, "loaiBan", "kind"))))
    return out


def ghi_chu(values: dict, owner_name: str | None) -> str | None:
    martyr = _display_name(_text(values.get("LietSi_HoTen")))
    if not martyr:
        return None
    text = f"{NOI_DUNG} {martyr}"
    bang = bang_text(values)
    if bang:
        text += f" ({bang})"
    text += "."
    if owner_name:
        relation = _text(values.get("Don_QuanHe"))
        text += f" Người khai: {_display_name(owner_name)}" + (f" ({_lower_first(relation)})" if relation else "") + "."
    evidence = [title for title, _ in evidence_rows(values)]
    if evidence:
        text += " Kèm: " + "; ".join(evidence) + "."
    return text


def ho_so_rows(values: dict, cccd_same: bool) -> list[tuple[str, str]]:
    rows: list[tuple[str, str]] = []
    if _text(values.get("Don_HoTen")) or _identity(values.get("Don_SoDinhDanh")):
        rows.append((BAN_KHAI_TITLE, "Bản chính"))
    number = _text(values.get("LietSi_SoBang"))
    if number:
        copy = _yes(values.get("Bang_ChungThuc"))
        martyr = _display_name(_text(values.get("LietSi_HoTen")))
        title = f"Bằng “Tổ quốc ghi công” số {number}" + (f" – liệt sĩ {martyr}" if martyr else "")
        rows.append(((f"Bản sao chứng thực {title}" if copy else title), "Bản sao chứng thực" if copy else "Bản sao"))
    rows.extend(evidence_rows(values))
    identity, name = _identity(values.get("Person1_SoDinhDanh")), _display_name(_text(values.get("Person1_HoTen")))
    if cccd_same and (identity or name):
        rows.append(("Căn cước công dân" + (f" số {identity}" if identity else "") + (f" – {name}" if name else ""),
                     "Bản sao"))
    return rows[:MAX_HO_SO_ROWS]


def _cccd_same(values: dict) -> bool:
    don_id, cccd_id = _identity(values.get("Don_SoDinhDanh")), _identity(values.get("Person1_SoDinhDanh"))
    if don_id and cccd_id:
        return don_id == cccd_id
    don_name, cccd_name = _text(values.get("Don_HoTen")), _text(values.get("Person1_HoTen"))
    return not (don_name and cccd_name) or _same_name(don_name, cccd_name)


def enrich(fields: list[dict], options: dict | None = None) -> tuple[list[dict], list[str]]:
    fields = [_with_detail_key(item) for item in fields]
    values = _by_name(fields)
    don_area = _area(values.get("Don_NoiThuongTru"))
    source = fields
    if don_area and _text(don_area.get("xa")):
        # Mẫu 05 ghi nơi thường trú theo địa danh mới → bỏ nơi cư trú trên thẻ để mapper 1.010828 lấy của Mẫu 05.
        source = [item for item in fields if item.get("name") != "Person1_NoiCuTru"]
    out, warnings = trich_luc.enrich(source, options)
    out = [item for item in out if not item["name"].startswith(_HO_SO)]
    for item in out:
        if item["name"] in SHARED_NAMES:
            item["occurrence"] = 0
    owner = {item["name"]: item.get("value") for item in out if item["name"].startswith("data[owner")}
    seen = {(item["name"], item.get("occurrence")) for item in out}

    def add(name: str, value: Any, occurrence: int | None = None) -> None:
        if value in (None, "", {}, []) or (name, occurrence) in seen:
            return
        field = {"name": name, "comp": UI_COMP_BY_NAME[name], "value": value}
        if occurrence is not None:
            field["occurrence"] = occurrence
        out.append(field)
        seen.add((name, occurrence))

    # --- eForm Mẫu 05, 1. người khai = chủ hồ sơ (ô trùng tên Phần I → occurrence 1) ---
    for shared, owner_name in (("fullname", "Fullname"), ("birthday", "Birthday"), ("gender", "Gender"),
                               ("identityNumber", "IdentityNumber"), ("identityDate", "IdentityDate"),
                               ("phoneNumber", "PhoneNumber")):
        add(f"data[{shared}]", owner.get(f"data[owner{owner_name}]"), 1)
    add("data[identityAgency]", owner.get("data[ownerIdIssuePlace]"))
    home = _area(values.get("Don_QueQuan"))
    if home:
        add("data[province]", province_label(home.get("tinh")), 1)
        add("data[village]", _text(home.get("xa")))
    add("data[address]", _text((home or {}).get("diaChi")) or _text(values.get("Don_QueQuanCu")) or _place_line(home), 1)
    add("data[province1]", owner.get("data[ownerProvince]"))
    add("data[village1]", owner.get("data[ownerDistrict]"))
    add("data[address1]", owner.get("data[ownerAddress]"))
    add("data[moiQH]", _text(values.get("Don_QuanHe")))

    # --- 2. Thông tin về liệt sĩ ---
    add("data[fullname1]", _text(values.get("LietSi_HoTen")))
    add("data[ngayHS]", _date(values.get("LietSi_NgayHySinh")))
    martyr_home = _area(values.get("LietSi_QueQuan"))
    if martyr_home:
        add("data[province2]", province_label(martyr_home.get("tinh")))
        add("data[village2]", _text(martyr_home.get("xa")))
    old = _text(values.get("LietSi_QueQuanCu"))
    add("data[address2]", _text((martyr_home or {}).get("diaChi")) or (f"Trước đây: {old}" if old else None))
    add("data[soBang]", _text(values.get("LietSi_SoBang")))
    add("data[quyetDinhSo]", _text(values.get("LietSi_SoQuyetDinh")))
    add("data[ngayCap]", _date(values.get("LietSi_NgayQuyetDinh")))

    # --- 3. Liệt sĩ có những thân nhân sau ---
    relatives = _rows(values.get("ThanNhan"))[:MAX_THAN_NHAN]
    year_only = []
    for index, item in enumerate(relatives):
        base = f"data[dataGrid][{index}]"
        name = _item(item, "hoTen", "hoVaTen")
        born = _item(item, "ngaySinh", "ngayThangNamSinh")
        add(f"{base}[hoVaTen]", name)
        if born and _FULL_DATE.search(born):
            add(f"{base}[ngayNSinh]", _date(born))
        elif born:
            year_only.append(f"dòng {index + 1} ({name or '?'}: {born})")
        add(f"{base}[soCCCD]", _item(item, "soGiayTo", "soCCCD", "soCccd"))
        add(f"{base}[moiQHdt]", _item(item, "moiQuanHe", "quanHe"))
        add(f"{base}[nttt]", _item(item, "noiThuongTru", "diaChi"))
        add(f"{base}[hoanCanh]", _item(item, "hoanCanh"))

    # --- Phần II: Ghi chú + Hồ sơ kèm theo gồm ---
    add("data[ghiChu]", ghi_chu(values, owner.get("data[ownerFullname]")))
    for index, (title, kind) in enumerate(ho_so_rows(values, _cccd_same(values))):
        add(f"{_HO_SO}[{index}][textField1]", title)
        add(f"{_HO_SO}[{index}][textField2]", kind)

    warnings = [text.replace("người làm đơn", "người khai Bản khai Mẫu 05").replace(
        "(Đơn đề nghị/CCCD)", "(Bản khai Mẫu 05/CCCD)").replace("trên Đơn", "trên Bản khai Mẫu 05")
        for text in warnings]
    if not _text(values.get("LietSi_HoTen")):
        warnings.append("Chưa đọc được họ tên liệt sĩ (Bằng 'Tổ quốc ghi công' / Bản khai Mẫu 05) — ô 'Ghi chú' để trống.")
    if not relatives:
        warnings.append("Chưa đọc được bảng 'Liệt sĩ có những thân nhân sau' của Bản khai Mẫu 05 — tự nhập ở mục 3 eForm.")
    if year_only:
        warnings.append("Ô 'Ngày tháng năm sinh' của bảng thân nhân là lịch, giấy chỉ ghi năm sinh ở "
                        + ", ".join(year_only) + " — để trống, cán bộ chọn ngày nếu cổng bắt buộc.")
    return out, warnings
