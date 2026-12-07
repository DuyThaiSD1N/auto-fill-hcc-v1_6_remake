"""Tên cố định đặt cho tệp đính kèm của các lô đã rà (``CLEAN`` trong ``test_attach_audit_clean``): cổng BYT cắt / từ
chối tên từ 50 ký tự TÍNH CẢ ".pdf" → tên ≤45 ký tự (áp chung các cổng Bộ khác cho an toàn); không ngoặc,
không "/" (hệ điều hành / cổng cắt thành thư mục), không dấu chấm (cổng hiểu nhầm là đuôi tệp)."""

import importlib
import inspect
import pkgutil
import re

import pytest

from app.procedures import registry as reg
from tests.unit.test_attach_audit_clean import CLEAN

MAX_LEN = 45
_BAD = re.compile(r"[()\[\]/.]")
# Mỗi package đặt tên bảng khác nhau (_ROWS, _DOC_NAMES, _LABELS, _NAME_OF, _DOC_TO_KHAI, _DISPLAY…) → quét theo hậu tố /
# tiền tố tên biến, cộng mọi "documentName" lồng trong bảng dòng.
_NAME_VAR = re.compile(r"(NAMES?|LABELS?|NAME_OF)$|^_?DOC_|^_?DISPLAY")


def _packages() -> list[str]:
    # Gói tỉnh đặt chữ dòng cổng (componentName, phải giữ nguyên văn để khớp dòng) vào biến *_NAME/_ROW_NAMES — quét
    # tĩnh theo tên biến báo nhầm; tên hiển thị của lô tỉnh kiểm động bằng ``audit_typed`` trong test_attach_audit_clean.
    keys = [key for group, items in CLEAN.items() if not group.startswith("Tỉnh") for key in items]
    return sorted({inspect.getsourcefile(reg._ATTACH_PIPELINE[key]).split("app/pipelines/")[1].split("/")[0]
                   for key in keys})


def _modules(pkg: str):
    base = importlib.import_module(f"app.pipelines.{pkg}.attach")
    names = [base.__name__] + [m.name for m in pkgutil.walk_packages(base.__path__, base.__name__ + ".")]
    return [importlib.import_module(name) for name in names if not name.endswith(".prompt")]


def _document_names(value, path: str, out: list):
    if isinstance(value, dict):
        for key, item in value.items():
            if key == "documentName" and isinstance(item, str):
                out.append((path, item))
            else:
                _document_names(item, f"{path}[{key}]", out)
    elif isinstance(value, (list, tuple)):
        for index, item in enumerate(value):
            _document_names(item, f"{path}[{index}]", out)


def _fixed_names(mod) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    for var, value in vars(mod).items():
        if var.startswith("__") or inspect.ismodule(value) or callable(value):
            continue
        # *COMPONENT* = chữ dòng trên cổng (componentName) — giữ nguyên văn để khớp dòng, không phải tên tài liệu.
        if _NAME_VAR.search(var.upper()) and "COMPONENT" not in var.upper():
            if isinstance(value, str):
                out.append((var, value))
            elif isinstance(value, dict):
                out += [(f"{var}[{k}]", v) for k, v in value.items() if isinstance(v, str)]
        # Bảng dòng dạng tuple (STT, loại giấy, componentName, tên tài liệu) — chỉ phần tử cuối là tên hiển thị.
        if var.lstrip("_") == "ROWS" and isinstance(value, tuple):
            out += [(f"{var}[{i}][-1]", row[-1]) for i, row in enumerate(value)
                    if isinstance(row, tuple) and isinstance(row[-1], str)]
        _document_names(value, var, out)
    return list(dict.fromkeys(out))


@pytest.mark.parametrize("pkg", _packages())
def test_ten_co_dinh_ngan_va_khong_ky_tu_cam(pkg):
    names = [(mod.__name__.split("pipelines.")[1], where, name)
             for mod in _modules(pkg) for where, name in _fixed_names(mod)]
    bad = [f"{mod} {where}: {len(name)} ký tự — {name}" for mod, where, name in names
           if len(name) > MAX_LEN or _BAD.search(name)]
    assert not bad, "\n".join(bad)


def test_ho_tro_hoa_tang_ten_gop_hop_dong_bien_ban():
    from app.pipelines.ho_tro_chi_phi_van_chuyen_nguoi_tu_vong_den_co_so_hoa_tang.attach.dinh_kem_khong_tach import (
        planner,
    )

    name = planner._document_name(2, [planner._HOP_DONG, planner._BIEN_BAN], "hop_dong.pdf")
    assert len(name) <= MAX_LEN and not _BAD.search(name), name
