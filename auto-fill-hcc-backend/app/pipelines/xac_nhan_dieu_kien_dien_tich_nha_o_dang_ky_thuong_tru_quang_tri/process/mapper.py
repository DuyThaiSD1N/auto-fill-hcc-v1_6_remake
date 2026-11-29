"""Map facts nguồn sang Form.io bước 1 cổng iGate Quảng Trị (xác nhận diện tích nhà ở để đăng ký thường trú, 1.013314).

Cùng template, cùng cách chia vai và xoá ô cổng đổ sẵn theo tài khoản với tính lại tiền sử dụng đất Quảng Trị
(tinh_tien_su_dung_dat_nd_50_2026_quang_tri.process.mapper); chỉ khác câu data[noidungyeucaugiaiquyet] (file mapping):
"Đề nghị xác nhận tình trạng chỗ ở hợp pháp, diện tích nhà ở tối thiểu để đăng ký thường trú, đăng ký tạm trú tại chỗ ở
hợp pháp số <địa chỉ> (thửa đất số …, tờ bản đồ số …; diện tích thửa đất … m², diện tích xây dựng … m², diện tích sàn …
m²) – Người đề nghị: <Họ tên>, số định danh cá nhân <số>".
"""

from __future__ import annotations

import re
from typing import Any

from app.pipelines.dang_ky_dat_dai_lan_dau_khanh_hoa.process.mapper import _parcel_number, _text
from app.pipelines.dang_ky_dat_dai_lan_dau_quang_tri.process.mapper import _area_m2
from app.pipelines.tinh_tien_su_dung_dat_nd_50_2026_quang_tri.process import mapper as _base

NOI_DUNG_THU_TUC = ("Đề nghị xác nhận tình trạng chỗ ở hợp pháp, diện tích nhà ở tối thiểu để đăng ký thường trú, đăng "
                    "ký tạm trú")


def noi_dung(values: dict, owner: dict[str, Any]) -> str:
    text = NOI_DUNG_THU_TUC
    place = _text(values.get("ChoO_DiaChi"))
    if place:
        text += " tại chỗ ở hợp pháp " + (f"số {place}" if re.match(r"\d", place) else place)
    parcel = ", ".join(part for part in (
        f"thửa đất số {_parcel_number(values.get('ThuaDat_SoThua'))}" if _parcel_number(values.get("ThuaDat_SoThua")) else "",
        f"tờ bản đồ số {_parcel_number(values.get('ThuaDat_SoTo'))}" if _parcel_number(values.get("ThuaDat_SoTo")) else "",
    ) if part)
    areas = ", ".join(f"{label} {_area_m2(values.get(key))} m²" for key, label in (
        ("DienTich_ThuaDat", "diện tích thửa đất"), ("DienTich_XayDung", "diện tích xây dựng"),
        ("DienTich_San", "diện tích sàn")) if _area_m2(values.get(key)))
    detail = "; ".join(part for part in (parcel, areas) if part)
    if detail:
        text += f" ({detail})"
    if owner["name"]:
        text += f" – Người đề nghị: {owner['name'].title() if owner['name'].isupper() else owner['name']}"
        if owner["number"]:
            text += f", số định danh cá nhân {owner['number']}"
    return text


def enrich(fields: list[dict], options: dict | None = None) -> tuple[list[dict], list[str]]:
    out, warnings = _base.enrich(fields, options)
    owner = _base.person_as_written(_base._by_name(fields), "ChuHoSo")
    for item in out:
        if item["name"] == "data[noidungyeucaugiaiquyet]":
            item["value"] = noi_dung(_base._by_name(fields), owner)
    warnings = [w.replace("Đơn đề nghị", "Tờ khai") for w in warnings]
    return out, warnings
