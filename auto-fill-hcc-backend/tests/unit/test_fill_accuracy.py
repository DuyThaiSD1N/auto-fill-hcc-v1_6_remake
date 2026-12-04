import asyncio
import json

from app.fill_accuracy import judge as judge_module
from app.fill_accuracy.context import ocr_snippet, similarity
from app.fill_accuracy.prompt import classify


def _flags(**kw):
    base = {"cung_thong_tin": False, "them_chi_tiet": False, "giong_ky_tu": False, "sai_loai": False,
            "can_cu": "khong_co_can_cu"}
    return {**base, **kw}


def test_classify_thu_tu_uu_tien():
    assert classify(_flags(cung_thong_tin=True, giong_ky_tu=True)) == "tuong_duong"
    assert classify(_flags(them_chi_tiet=True, can_cu="giay_ghi_nhu_can_bo")) == "thieu"
    assert classify(_flags(sai_loai=True)) == "chon_sai"
    assert classify(_flags(giong_ky_tu=True, can_cu="giay_ghi_nhu_tro_ly")) == "ocr_sai"
    assert classify(_flags(can_cu="giay_ghi_nhu_can_bo")) == "chon_sai"
    assert classify(_flags(can_cu="giay_ghi_nhu_tro_ly")) == "thong_tin_moi"
    assert classify(_flags()) == "thong_tin_moi"


def test_ocr_snippet_tim_doan_gan_nhat():
    text = "PHIEU DE NGHI Kinh gui: Co quan A. Ho va ten: Nguyen Van Mau sinh ngay 01/02/2000 noi cu tru Thon B"
    snippet = ocr_snippet("Nguyen Van Mau", [text])
    assert snippet and "Nguyen Van Mau" in snippet
    assert ocr_snippet("Hoan toan khong lien quan xyz", [text]) is None
    assert ocr_snippet("", [text]) is None


def test_similarity_bo_hoa_thuong_va_dau_cau():
    assert similarity("ABC-123", "abc 123") == 100
    assert similarity("abc", "xyz") == 0


def test_judge_hai_buoc_va_ghi_nhan_dinh_bi_sua(monkeypatch):
    items = [{"id": "0", "thu_tuc": "T", "o": "Ô 1", "tro_ly": "a", "can_bo": "b", "do_giong": 50,
              "giay_gan_tro_ly": None, "giay_gan_can_bo": None},
             {"id": "1", "thu_tuc": "T", "o": "Ô 2", "tro_ly": "c", "can_bo": "d", "do_giong": 0,
              "giay_gan_tro_ly": None, "giay_gan_can_bo": None}]
    replies = [
        {"phan_tich": [_flags(id="0", giong_ky_tu=False), _flags(id="1", can_cu="la")]},
        {"ket_luan": [_flags(id="0", giong_ky_tu=True)]},
    ]
    calls = []

    async def fake_chat(messages, **kw):
        calls.append(messages)
        return json.dumps(replies[len(calls) - 1])

    monkeypatch.setattr(judge_module.client, "chat", fake_chat)
    out = asyncio.run(judge_module.judge(items))
    assert len(calls) == 2
    # Mục 1 trả căn cứ lạ ở bước phân tích → không đưa sang bước kết luận, vắng mặt trong kết quả.
    assert set(out) == {"0"}
    assert out["0"]["loai"] == "ocr_sai"
    assert out["0"]["soat_sua"] == ["giong_ky_tu"]
