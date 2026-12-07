"""Chứng thực (giữ nguyên tệp): giấy nhiều trang chụp mỗi ảnh một trang được nối theo continuesFrom LLM trả
— trang tiếp nối về trang trước thành một PDF; tệp tự đủ văn bản (continuesFrom null) vẫn là bản riêng."""

import base64

import pytest

from app.pipelines.chung_thuc_ban_sao.attach import planner as ban_sao
from app.pipelines.chung_thuc_chu_ky.attach import planner as chu_ky
from app.process.schemas import FileItem

TEXTS = [
    "SƠ YẾU LÝ LỊCH TỰ THUẬT Họ và tên: NGUYỄN VĂN A",
    "Bí danh ... Nguyên quán ... Trình độ văn hóa ...",
    "Họ và tên mẹ: TRẦN THỊ B ... HỌ VÀ TÊN ANH CHỊ EM RUỘT",
    "Họ và tên vợ hoặc chồng ... QUÁ TRÌNH HOẠT ĐỘNG CỦA BẢN THÂN ... Người khai ký tên",
    "SƠ YẾU LÝ LỊCH TỰ THUẬT Họ và tên: NGUYỄN VĂN A ... Người khai ký tên",
]


def _files(count: int) -> list[FileItem]:
    # Nội dung khác nhau từng tệp để không bị coi là tệp chọn trùng.
    return [FileItem(name=f"anh{i}.jpg", type="image/jpeg", role="doc",
                     dataUrl="data:image/jpeg;base64," + base64.b64encode(f"anh{i}".encode()).decode())
            for i in range(count)]


def _segments() -> list[dict]:
    base = {"pageFrom": 1, "pageTo": 1, "detectedType": "Sơ yếu lý lịch", "documentName": "Sơ yếu lý lịch",
            "subjectName": "Nguyễn Văn A", "logicalKey": ""}
    return [
        {**base, "fileIndex": 0, "continuesFrom": None},
        {**base, "fileIndex": 1, "continuesFrom": 0},
        {**base, "fileIndex": 2, "continuesFrom": 1},
        {**base, "fileIndex": 3, "continuesFrom": 2},
        {**base, "fileIndex": 4, "continuesFrom": None},
    ]


def _patch(monkeypatch, planner):
    async def fake_ocr(files):
        return [{"name": f["name"], "text": TEXTS[i]} for i, f in enumerate(files)]

    async def fake_preserve(_documents):
        return _segments()

    monkeypatch.setattr(planner.ocr, "ocr_per_file", fake_ocr)
    monkeypatch.setattr(planner, "_classify_source_files_with_llm", fake_preserve)
    monkeypatch.setattr(planner, "_pdf_page_count", lambda _file: 1)


def _source_files(item: dict) -> list[int]:
    segments = item.get("sourceSegments")
    return [segment["fileIndex"] for segment in segments] if segments else [item["fileIndex"]]


@pytest.mark.parametrize("planner", [ban_sao, chu_ky], ids=["ban-sao", "chu-ky"])
async def test_trang_tiep_noi_ve_trang_dau_ban_day_du_tach_rieng(monkeypatch, planner):
    _patch(monkeypatch, planner)

    result = await planner.plan(_files(5), {})

    groups = sorted(_source_files(item) for item in result["attachments"])
    assert groups == [[0, 1, 2, 3], [4]]


@pytest.mark.parametrize("planner", [ban_sao, chu_ky], ids=["ban-sao", "chu-ky"])
async def test_continues_from_tro_ra_ngoai_hoac_chinh_no_thi_bo_qua(monkeypatch, planner):
    async def fake_preserve(_documents):
        rows = _segments()[:2]
        rows[0]["continuesFrom"] = 0
        rows[1]["continuesFrom"] = 9
        return rows

    _patch(monkeypatch, planner)
    monkeypatch.setattr(planner, "_classify_source_files_with_llm", fake_preserve)

    result = await planner.plan(_files(2), {})

    assert sorted(_source_files(item) for item in result["attachments"]) == [[0], [1]]
