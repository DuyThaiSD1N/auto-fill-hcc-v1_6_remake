"""Map facts nguồn sang Form.io bước 1 cổng iGate Quảng Trị (đăng ký tách thửa, hợp thửa đất đồng thời với chuyển quyền sử
dụng đất … cho cá nhân, 1.014365).

Phần I/II, khối vợ/chồng, số tờ/số thửa giống đính chính GCN Quảng Trị nên bọc mapper đó
(dinh_chinh_gcn_cap_lan_dau_sai_sot_quang_tri.process.mapper: data[isOwnerDossier] tích khi tự nộp,
data[isCheckPostOfficerQBH] luôn tích, có ủy quyền thì không mượn số điện thoại chủ hồ sơ, xoá ô cổng đổ sẵn theo tài
khoản). Khác theo file mapping của thủ tục này:
- Họ tên chữ thường có dấu như tài khoản ("NHÂM ĐẮC ĐẠT" trên CCCD / Đơn → "Nhâm Đắc Đạt"; file mapping ghi rõ).
- data[noidungyeucaugiaiquyet] (file mapping: "Tổng hợp từ MS21 mục 2.1 + mục 3 và MS18 mục 2; số hiệu hợp đồng lấy từ
  HĐCN"): "Đăng ký tách thửa đất số …, tờ bản đồ số …, diện tích … m² (GCN số vào sổ …, số phát hành …) tại <địa chỉ thửa>
  thành … thửa, <các thửa sau tách>; đồng thời <chuyển nhượng> quyền sử dụng đất <thửa thứ hai> từ ông <chủ hồ sơ> cho ông
  <bên nhận> theo <hợp đồng số công chứng … ngày …>." Hồ sơ hợp thửa thì mở đầu "Đăng ký hợp thửa đất: " + nguyên văn Đơn
  mục 2.2 / 2.3.
- data[diaChiThuaDat]: địa chỉ thửa GỐC theo địa danh MỚI (Đơn / Bản vẽ / hợp đồng), bỏ phần "(GCN ghi: …)"; chỉ có Giấy
  chứng nhận thì chép nguyên văn địa chỉ trên đó (hàm chung của thu hồi GCN Quảng Trị 1.012791).
"""

from __future__ import annotations

import re
import unicodedata
from typing import Any

from app.pipelines.dang_ky_dat_dai_lan_dau_khanh_hoa.process.mapper import _by_name, _fold, _parcel_number, _text
from app.pipelines.dang_ky_dat_dai_lan_dau_quang_tri.process.mapper import person_as_written
from app.pipelines.dinh_chinh_gcn_cap_lan_dau_sai_sot_quang_tri.process import mapper as dinh_chinh
from app.pipelines.thu_hoi_gcn_da_cap_khong_dung_quy_dinh_quang_tri.process.mapper import parcel_address
from app.pipelines.tinh_tien_su_dung_dat_nd_50_2026_quang_tri.process.mapper import gcn_numbers

from .schema import UI_COMP_BY_NAME

NOI_DUNG_THU_TUC = (
    "Đăng ký tách thửa, hợp thửa đất đồng thời với chuyển quyền sử dụng đất, quyền sở hữu tài sản gắn liền với đất cho cá "
    "nhân"
)
_NOI_DUNG = "data[noidungyeucaugiaiquyet]"
_DIA_CHI_THUA = "data[diaChiThuaDat]"
_NAMES = ("data[fullname]", "data[ownerFullname]", "data[test2]")
_TACH = "Đăng ký tách thửa đất"
_TITLE = {"Nam": "ông", "Nữ": "bà"}
# Hình thức chuyển quyền (chữ trên hợp đồng / Đơn Mẫu 18) -> cụm đặt trong trích yếu.
_HINH_THUC = ("chuyển nhượng", "tặng cho", "thừa kế", "góp vốn", "chuyển đổi")


def _clean(value: Any) -> str | None:
    text = re.sub(r"\.{3,}|…+", " ", _text(value) or "")
    return " ".join(text.split()).strip(" .;,:") or None


def _number_as_written(value: Any) -> str | None:
    """"320,0 m²" -> "320,0" (giữ dấu thập phân như trên Đơn)."""
    match = re.search(r"\d+(?:[.,]\d+)?", _text(value) or "")
    return match.group(0) if match else None


def proper_case(text: str | None) -> str | None:
    """Chữ IN HOA của tên người -> chữ thường có dấu ("ông PHẠM VĂN KHÁNH" -> "ông Phạm Văn Khánh")."""
    if not text:
        return text
    words = unicodedata.normalize("NFC", text).split(" ")
    return " ".join(word.capitalize() if len(word) > 1 and word.isupper() else word for word in words)


def _lead(values: dict) -> str:
    kind = _fold(values.get("Don_HinhThuc"))
    if "hop" in kind and "tach" in kind:
        return "Đăng ký tách thửa đất đồng thời với hợp thửa đất"
    if "hop" in kind:
        return "Đăng ký hợp thửa đất"
    return _TACH


def parcel_text(values: dict) -> str:
    """"số 245, tờ bản đồ số 12, diện tích 320,0 m²"."""
    parts = []
    so_thua, so_to = _parcel_number(values.get("ThuaDat_SoThua")), _parcel_number(values.get("ThuaDat_SoTo"))
    if so_thua:
        parts.append(f"số {so_thua}")
    if so_to:
        parts.append(f"tờ bản đồ số {so_to}")
    area = _number_as_written(values.get("ThuaDat_DienTich"))
    if area:
        parts.append(f"diện tích {area} m²")
    return ", ".join(parts)


def gcn_text(values: dict) -> str | None:
    issue, book = gcn_numbers(values)
    parts = [part for part in (f"số vào sổ {book}" if book else "", f"số phát hành {issue}" if issue else "") if part]
    return "GCN " + ", ".join(parts) if parts else None


def giver(owner: dict[str, Any]) -> str | None:
    name = proper_case(owner.get("name"))
    if not name:
        return None
    return " ".join(part for part in (_TITLE.get(owner.get("gender") or "", ""), name) if part)


def transfer_kind(values: dict) -> str | None:
    raw = _clean(values.get("ChuyenQuyen_HinhThuc"))
    if not raw:
        return None
    folded = _fold(raw)
    return next((kind for kind in _HINH_THUC if _fold(kind) in folded), raw.lower())


def transfer_clause(values: dict, owner: dict[str, Any]) -> str | None:
    """"đồng thời chuyển nhượng quyền sử dụng đất thửa thứ hai từ ông A cho ông B theo Hợp đồng … ngày …"."""
    kind = transfer_kind(values)
    receiver = proper_case(_clean(values.get("BenNhan_HoTen")))
    document = _clean(values.get("ChuyenQuyen_VanBan"))
    if not (kind or receiver or document):
        return None
    which = _clean(values.get("ChuyenQuyen_ThuaChuyen"))
    who = giver(owner)
    clause = f"đồng thời {kind or 'chuyển quyền'} quyền sử dụng đất"
    if which:
        clause += f" {which[:1].lower()}{which[1:]}"
    if who:
        clause += f" từ {who}"
    if receiver:
        clause += f" cho {receiver}"
    if document:
        clause += f" theo {document}"
    return clause


def noi_dung(values: dict, owner: dict[str, Any]) -> str:
    lead = _lead(values)
    merge = _clean(values.get("Don_NoiDungDeNghi"))
    parcel = parcel_text(values)
    gcn, address = gcn_text(values), parcel_address(values)
    count, parts = _clean(values.get("Don_SoThuaSauTach")), _clean(values.get("Don_ThuaSauTach"))
    transfer = transfer_clause(values, owner)
    if lead != _TACH and merge:
        text = f"{lead}: {merge}"
    elif parcel or gcn or address or count or parts:
        text = f"{lead} {parcel}" if parcel else lead
        if gcn:
            text += f" ({gcn})"
        if address:
            text += f" tại {address}"
        if lead == _TACH and (count or parts):
            text += " thành " + (f"{count} thửa" if count else "các thửa") + (f", {parts}" if parts else "")
    else:
        text = NOI_DUNG_THU_TUC
    if transfer:
        text += f"; {transfer}"
    return text + "."


def enrich(fields: list[dict], options: dict | None = None) -> tuple[list[dict], list[str]]:
    out, warnings = dinh_chinh.enrich(fields, options)
    values = _by_name(fields)
    owner = person_as_written(values, "ChuHoSo")
    patched = {_NOI_DUNG: noi_dung(values, owner), _DIA_CHI_THUA: parcel_address(values)}
    out = [item for item in out if item["name"] not in patched]
    for name, value in patched.items():
        if value:
            out.append({"name": name, "comp": UI_COMP_BY_NAME[name], "value": value})
    for item in out:
        if item["name"] in _NAMES and isinstance(item.get("value"), str):
            item["value"] = proper_case(item["value"])
    warnings = [text.replace("người sử dụng đất đứng đầu trên Đơn đăng ký biến động",
                             "người sử dụng đất mục 1 Đơn đề nghị tách thửa đất, hợp thửa đất Mẫu số 21")
                for text in warnings]
    if not _parcel_number(values.get("ThuaDat_SoThua")) or not _parcel_number(values.get("ThuaDat_SoTo")):
        warnings.append("Thiếu số thửa hoặc số tờ bản đồ của thửa đất gốc — kiểm tra Đơn Mẫu 21 mục 2.1 / Giấy chứng nhận rồi "
                        "nhập ô 'Số tờ', 'Số thửa'.")
    if not (_clean(values.get("BenNhan_HoTen")) or _clean(values.get("ChuyenQuyen_VanBan"))):
        warnings.append("Chưa thấy bên nhận và hợp đồng / văn bản chuyển quyền (Đơn Mẫu 18, hợp đồng công chứng) — ô 'Nội "
                        "dung giải quyết' mới ghi phần tách / hợp thửa; bổ sung phần chuyển quyền trước khi nộp.")
    has_phone = any(item["name"] == "data[phoneNumber]" and item.get("value") for item in out)
    if not has_phone and not any("điện thoại" in text for text in warnings):
        warnings.append("Đơn không ghi số điện thoại — ô 'Điện thoại liên hệ' (bắt buộc) để trống, hỏi người dân trước khi "
                        "nộp.")
    return out, warnings
