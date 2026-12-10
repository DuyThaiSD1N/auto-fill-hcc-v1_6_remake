"""OCR: lượt phân loại đọc riêng các trang đầu trong lúc OCR nền đang đọc cả tệp → bản cả tệp trong cache lấy các trang
đầu theo bản phân loại (mô hình OCR có lúc chép lặp dòng thay vì đọc dòng viết tay), các trang sau giữ nguyên."""

import asyncio

from app.services import ocr

FULL = ("───── Trang 1/3 ─────\nTRANG MỘT bản nền\n\n"
        "───── Trang 2/3 ─────\nNgày sinh: 01/01/1990 Ngày sinh: 01/01/1990\n\n"
        "───── Trang 3/3 ─────\nTRANG BA bản nền")
HEAD = ("───── Trang 1/3 ─────\nTRANG MỘT bản đầu\n\n"
        "───── Trang 2/3 ─────\nNgày đăng ký: 02/02/2020")


def test_ghep_trang_dau_giu_trang_sau():
    merged = ocr._with_head_pages(FULL, HEAD)
    assert "TRANG MỘT bản đầu" in merged and "Ngày đăng ký: 02/02/2020" in merged
    assert "bản nền\n\n───── Trang 2/3" not in merged
    assert merged.endswith("TRANG BA bản nền")
    assert [h.strip() for h, _ in ocr._split_ocr_pages(merged)] == [
        "───── Trang 1/3 ─────", "───── Trang 2/3 ─────", "───── Trang 3/3 ─────"]


def test_trang_dau_khong_khop_dau_trang_thi_giu_nguyen():
    assert ocr._with_head_pages(FULL, "chữ không có đầu trang") == FULL
    other = HEAD.replace("/3 ", "/9 ")
    assert ocr._with_head_pages(FULL, other) == FULL


def test_ben_ghi_sau_ghep_ban_trang_dau(monkeypatch):
    store = {"k": {"text": FULL, "max_tokens": 100}, "k#dau": {"text": HEAD, "max_tokens": 100}}

    async def get_many(keys):
        return {key: store[key] for key in keys if key in store}

    async def put_many(items):
        for key, text, _provider, tokens in items:
            store[key] = {"text": text, "max_tokens": tokens}

    from app.services import ocr_cache
    monkeypatch.setattr(ocr_cache, "get_many", get_many)
    monkeypatch.setattr(ocr_cache, "put_many", put_many)
    asyncio.run(ocr._merge_cached_head("k", 100))
    assert "Ngày đăng ký: 02/02/2020" in store["k"]["text"] and store["k"]["text"].endswith("TRANG BA bản nền")
