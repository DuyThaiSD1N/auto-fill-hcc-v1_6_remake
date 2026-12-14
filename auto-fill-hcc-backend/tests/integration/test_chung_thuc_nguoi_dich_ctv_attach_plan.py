"""Planner đính kèm CTV (kênh Handfree) — xếp dòng tất định; OCR + LLM chỉ để đặt tên tài liệu."""
import json

import pytest

from app.pipelines.chung_thuc_chu_ky_nguoi_dich_ctv.attach import plan, plan_ctv
from app.pipelines.chung_thuc_chu_ky_nguoi_dich_ctv.attach.dinh_kem_khong_tach import planner as khong_tach
from app.pipelines.chung_thuc_chu_ky_nguoi_dich_ctv.attach.dinh_kem_khong_tach.planner import COMPONENT_NAME
from app.process.schemas import FileItem
from app.services import ocr

PROCEDURE = "chung-thuc-chu-ky-nguoi-dich-ctv"


@pytest.fixture(autouse=True)
def _khong_goi_dich_vu(monkeypatch):
    async def fake_ocr(files):
        return [{"name": f["name"], "text": ""} for f in files]

    async def fake_chat(*args, **kwargs):
        raise AssertionError("không có chữ thì không gọi LLM")

    monkeypatch.setattr(ocr, "ocr_per_file", fake_ocr)
    monkeypatch.setattr(khong_tach.client, "chat", fake_chat)


async def test_ten_tai_lieu_theo_llm_khu_trung_va_du_phong_khi_khong_doc_duoc(monkeypatch):
    async def fake_ocr(files):
        return [{"name": f["name"], "text": "" if i == 3 else "BẢN DỊCH ..."} for i, f in enumerate(files)]

    async def fake_chat(messages, max_tokens, enable_thinking):
        return json.dumps({"documents": [
            {"index": 0, "documentName": "Bản dịch Giấy khai sinh"},
            {"index": 1, "documentName": "Bản dịch Giấy khai sinh"},
            {"index": 2, "documentName": ""},
        ]})

    monkeypatch.setattr(ocr, "ocr_per_file", fake_ocr)
    monkeypatch.setattr(khong_tach.client, "chat", fake_chat)
    files = [FileItem(name=n, type="application/pdf", dataUrl=f"data:{i}", role="")
             for i, n in enumerate(["20251106_093512.pdf", "a.pdf", "Ho chieu dich.pdf", "IMG_1234.pdf"])]

    items = (await plan(files, {"splitMode": False}))["attachments"]

    assert [i["documentName"] for i in items] == [
        "Bản dịch Giấy khai sinh", "Bản dịch Giấy khai sinh 2", "Ho chieu dich", "Bản dịch",
    ]


def _files(count: int) -> list[FileItem]:
    return [
        FileItem(name=f"ban-dich-{i + 1}.pdf", type="application/pdf", dataUrl="", role="")
        for i in range(count)
    ]


async def test_gop_ho_so_tep_dau_vao_dong_co_dinh_cac_tep_sau_them_thanh_phan():
    result = await plan(_files(3), {"splitMode": False})
    items = result["attachments"]

    assert len(items) == 3
    # Tệp đầu đi vào dòng cố định STT1 có sẵn trên cổng.
    assert items[0]["target"] == "existing"
    assert items[0]["componentIndex"] == 1
    assert items[0]["componentName"] == COMPONENT_NAME
    assert items[0]["needsAddComponent"] is False
    # Các tệp sau thêm thành phần mới, KHÔNG dùng componentIndex.
    assert [i["target"] for i in items[1:]] == ["new", "new"]
    assert all(i["needsAddComponent"] is True for i in items[1:])
    assert all(i["componentIndex"] is None for i in items[1:])


async def test_gop_ho_so_ten_thanh_phan_khong_bao_gio_trung_nhau():
    """Cổng không cho hai thành phần trùng tên; backend phải đánh số sẵn, không để frontend sửa."""
    items = (await plan(_files(4), {"splitMode": False}))["attachments"]
    names = [i["componentName"] for i in items]

    assert len(set(names)) == len(names)
    assert names[1].endswith(" 2")
    assert names[2].endswith(" 3")
    assert names[3].endswith(" 4")


async def test_tach_ho_so_moi_ban_dich_deu_vao_dong_co_dinh_cua_ho_so_rieng():
    """Tách: frontend cắt plan thành mỗi tệp một hồ sơ nên KHÔNG tệp nào phải thêm thành phần."""
    items = (await plan(_files(3), {"splitMode": True}))["attachments"]

    assert all(i["target"] == "existing" for i in items)
    assert all(i["componentIndex"] == 1 for i in items)
    assert all(i["needsAddComponent"] is False for i in items)
    assert all(i["componentName"] == COMPONENT_NAME for i in items)


async def test_mot_tep_thi_gop_hay_tach_deu_ra_cung_ket_qua():
    gop = (await plan(_files(1), {"splitMode": False}))["attachments"]
    tach = (await plan(_files(1), {"splitMode": True}))["attachments"]

    assert gop == tach
    assert gop[0]["target"] == "existing"


async def test_khong_co_tep_thi_tra_plan_rong_khong_no():
    result = await plan([], {})

    assert result["attachments"] == []
    assert result["errors"] == []


_AUTO_FILL = {"extVersion": "1.32"}


def _tep(name: str) -> FileItem:
    return FileItem(name=name, type="application/pdf", dataUrl="data:application/pdf;base64,QUJD", role="")


async def test_auto_fill_tach_ho_so_ten_theo_ten_tep_khong_goi_ocr_llm(monkeypatch):
    async def cam_ocr(files):
        raise AssertionError("Auto Fill không OCR")

    monkeypatch.setattr(ocr, "ocr_per_file", cam_ocr)
    files = [_tep("Bản dịch (giấy khai sinh).pdf"), _tep("20261211_093012.pdf"), _tep("a" * 60 + ".pdf")]
    result = await plan_ctv(files, {**_AUTO_FILL, "splitMode": True, "splitDocuments": True})

    items = result["attachments"]
    assert [it["documentName"] for it in items] == ["Bản dịch giấy khai sinh", "20261211_093012", "a" * 50]
    assert all(it["componentName"] == COMPONENT_NAME and it["target"] == "existing" for it in items)
    assert [it["fileIndex"] for it in items] == [0, 1, 2]
    assert result["stats"]["ocr_latency_ms"] == 0


async def test_auto_fill_gop_tep_dau_vao_dong_co_dinh_tep_sau_them_dong():
    items = (await plan_ctv([_tep("A.pdf"), _tep("B.pdf")], {**_AUTO_FILL, "splitMode": False}))["attachments"]

    assert (items[0]["target"], items[0]["componentName"]) == ("existing", COMPONENT_NAME)
    assert items[1]["target"] == "new" and items[1]["needsAddComponent"] is True
    assert [it["documentName"] for it in items] == ["A", "B"]


async def test_handfree_va_ban_khong_ctv_van_dat_ten_bang_llm(monkeypatch):
    goi = []

    async def fake_ocr(files):
        goi.append(len(files))
        return [{"name": f["name"], "text": ""} for f in files]

    monkeypatch.setattr(ocr, "ocr_per_file", fake_ocr)
    await plan_ctv([_tep("A.pdf")], {"splitMode": True})  # Handfree: không có extVersion
    await plan([_tep("A.pdf")], {**_AUTO_FILL, "splitMode": True})  # bản không CTV dùng `plan`
    assert goi == [1, 1]
