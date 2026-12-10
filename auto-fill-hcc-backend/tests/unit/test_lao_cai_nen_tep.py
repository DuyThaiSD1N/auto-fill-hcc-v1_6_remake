"""Cổng Lào Cai chặn tệp trên 6 MB: tệp vượt được nén trước khi planner chạy và trả ở replaceFiles."""

import base64
import os

import pymupdf

from app.pipelines._shared.lao_cai_nen_tep import _MAX_FILE_BYTES, nen_tep_qua_6mb
from app.procedures import attach_compress, registry
from app.process.schemas import FileItem


def _big_pdf() -> bytes:
    doc = pymupdf.open()
    for _ in range(3):
        page = doc.new_page()
        noise = pymupdf.Pixmap(pymupdf.csRGB, 1400, 1400, os.urandom(1400 * 1400 * 3), 0)
        page.insert_image(page.rect, pixmap=noise)
    return doc.tobytes()


def _item(name: str, raw: bytes, kind: str = "application/pdf") -> FileItem:
    data_url = f"data:{kind};base64," + base64.b64encode(raw).decode()
    return FileItem(name=name, type=kind, role="other", dataUrl=data_url)


async def test_tep_qua_6mb_duoc_nen_roi_dinh_qua_replace_files():
    raw = _big_pdf()
    assert len(raw) > _MAX_FILE_BYTES
    seen = []

    async def plan(files, options=None, session=None):
        seen.extend(files)
        return {"attachments": [{"fileIndex": i, "fileName": f.name} for i, f in enumerate(files)],
                "extracted": {}, "errors": []}

    small = _item("don.pdf", b"%PDF-1.4 nho")
    result = await nen_tep_qua_6mb(plan)([small, _item("ho so quet.pdf", raw)])

    assert seen[0] is small
    assert seen[1].name == "ho so quet.pdf" and seen[1].dataUrl != _item("x", raw).dataUrl
    replaced = result["replaceFiles"]
    assert list(replaced) == ["1"]
    assert replaced["1"]["bytes"] <= _MAX_FILE_BYTES and replaced["1"]["name"] == "ho so quet.pdf"
    assert replaced["1"]["dataUrl"] == seen[1].dataUrl
    assert result["extracted"]["shrunk"][0]["fileIndex"] == 1
    assert len(result["attachments"]) == 2 and not result["errors"]


async def test_khong_tep_nao_vuot_thi_giu_nguyen_ket_qua():
    async def plan(files, options=None, session=None):
        return {"attachments": [], "extracted": {}, "errors": []}

    result = await nen_tep_qua_6mb(plan)([_item("a.pdf", b"%PDF-1.4 nho")])
    assert "replaceFiles" not in result and "shrunk" not in result["extracted"]


def test_chi_boc_thu_tuc_cong_lao_cai_va_nhan_ban_goc():
    # Nhận theo cờ lớp bọc gắn (``reads_file_size``), không theo tệp mã: ATTP khai ``plan`` trong gói của nó rồi gọi
    # sang lớp bọc (test tên cố định suy gói pipeline từ tệp nguồn của ``plan``).
    wrapped = {key for key, plan in registry._ATTACH_PIPELINE.items() if getattr(plan, "reads_file_size", False)}
    lao_cai = {proc["key"] for proc in registry.PROCEDURES if proc["key"] in registry._ATTACH_PIPELINE
               and any("laocai.gov.vn" in str(s) for s in (proc.get("detect") or {}).get("urlScope") or [])}
    # Ngoài Lào Cai: cổng iGate Bộ Y tế của 1.013855 ATTP dùng lại lớp bọc (giấy khám scan 53 MB).
    assert wrapped == lao_cai | {"cap-giay-chung-nhan-co-so-du-dieu-kien-an-toan-thuc-pham"} and len(lao_cai) >= 78
    assert not any(attach_compress.allows_compressed_upload(registry._ATTACH_PIPELINE[key]) for key in wrapped)
