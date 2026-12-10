"""Đính kèm nhóm hộ tịch (kết hôn, thay đổi/cải chính, trích lục, xác nhận TTHN, đăng ký lại khai sinh):
LLM quyết loại (dò chữ chỉ đỡ khi LLM không trả loại hợp lệ), trang LLM gọi trắng mà OCR còn chữ không bị bỏ,
thẻ căn cước đặt tên "Căn cước công dân <tên riêng>", giấy chưa có tên lấy tên tệp đọc được."""

import base64
import json

import fitz
import pytest

from app.pipelines.ket_hon.attach.dinh_kem_tach import planner as ket_hon_tach
from app.pipelines.khai_sinh_dang_ky_lai.attach.dinh_kem_tach import planner as khai_sinh_tach
from app.pipelines.thay_doi_ho_tich.attach.dinh_kem_khong_tach import planner as thay_doi_khong_tach
from app.pipelines.thay_doi_ho_tich.attach.dinh_kem_tach import planner as thay_doi_tach
from app.pipelines.trich_luc.attach.dinh_kem_tach import planner as trich_luc_tach
from app.pipelines.xac_nhan_tthn.attach.dinh_kem_tach import planner as xac_nhan_tach
from app.process.schemas import FileItem

_SPLIT_PLANNERS = [ket_hon_tach, thay_doi_tach, trich_luc_tach, xac_nhan_tach, khai_sinh_tach]


def _pdf(name: str, pages: int) -> FileItem:
    document = fitz.open()
    for _ in range(pages):
        document.new_page()
    payload = base64.b64encode(document.tobytes()).decode("ascii")
    document.close()
    return FileItem(name=name, type="application/pdf", dataUrl=f"data:application/pdf;base64,{payload}", role="doc")


def _install(monkeypatch, module, ocr_text: str, segments: list[dict] | Exception):
    async def fake_ocr(files):
        return [{"name": f.get("name"), "text": ocr_text} for f in files]

    async def fake_chat(*_args, **_kwargs):
        if isinstance(segments, Exception):
            raise segments
        return json.dumps({"documents": segments})

    monkeypatch.setattr(module.ocr, "ocr_per_file", fake_ocr)
    monkeypatch.setattr(module.client, "chat", fake_chat)


def _pages(*texts: str) -> str:
    return "\n".join(f"───── Trang {i}/{len(texts)} ─────\n{text}" for i, text in enumerate(texts, 1))


def _covered_pages(attachments: list[dict]) -> list[int]:
    pages: list[int] = []
    for item in attachments:
        for source in item.get("sourceSegments") or [{"pageIndexes": None}]:
            pages += source["pageIndexes"] if source["pageIndexes"] is not None else [-1]
    return sorted(pages)


@pytest.mark.parametrize("module", _SPLIT_PLANNERS, ids=lambda m: m.__name__.split(".")[2])
async def test_trang_llm_goi_trang_ma_ocr_co_chu_khong_bi_bo(monkeypatch, module):
    text = _pages("QUYẾT ĐỊNH VỀ VIỆC CẢI CHÍNH HỘ TỊCH", "Nội dung tiếp theo của quyết định", "")
    _install(monkeypatch, module, text, [
        {"fileIndex": 0, "pageFrom": 1, "pageTo": 1, "type": "other", "documentName": "Quyết định cải chính"},
        {"fileIndex": 0, "pageFrom": 2, "pageTo": 2, "type": "blank_page", "documentName": "Trang trắng"},
        {"fileIndex": 0, "pageFrom": 3, "pageTo": 3, "type": "blank_page", "documentName": "Trang trắng"},
    ])

    result = await module.plan([_pdf("ho-so.pdf", 3)], {"splitDocuments": True}, {})

    # Trang 2 có chữ → nhập vào giấy liền trước; trang 3 không có chữ cái nào → mới được bỏ.
    assert _covered_pages(result["attachments"]) == [0, 1]
    assert result["attachments"][0]["documentName"] == "Quyết định cải chính"


@pytest.mark.parametrize("module", _SPLIT_PLANNERS, ids=lambda m: m.__name__.split(".")[2])
async def test_ca_tep_llm_goi_trang_ma_ocr_co_chu_van_dinh_ten_tep(monkeypatch, module):
    _install(monkeypatch, module, "Nội dung giấy tờ không rõ tiêu đề", [
        {"fileIndex": 0, "pageFrom": 1, "pageTo": 1, "type": "blank_page", "documentName": "Trang trắng"},
    ])

    result = await module.plan([_pdf("giay xac nhan.pdf", 1)], {"splitDocuments": True}, {})

    assert [item["documentName"] for item in result["attachments"]] == ["giay xac nhan"]
    assert result["attachments"][0]["target"] == "new"


async def test_ket_hon_tach_llm_tra_other_thi_du_ocr_co_tieu_de_van_giu_other(monkeypatch):
    _install(monkeypatch, ket_hon_tach, "TỜ KHAI ĐĂNG KÝ KẾT HÔN", [
        {"fileIndex": 0, "pageFrom": 1, "pageTo": 1, "type": "other", "documentName": ""},
    ])

    result = await ket_hon_tach.plan([_pdf("IMG_2034.pdf", 1)], {"splitDocuments": True}, {})

    assert result["extracted"]["classified"][0]["type"] == "other"
    assert result["attachments"][0]["documentName"] == "Giấy tờ kèm theo"


async def test_ket_hon_nhan_tai_lieu_dinh_kem_cua_prompt_doi_sang_ten_tep(monkeypatch):
    from app.pipelines.ket_hon.attach.dinh_kem_khong_tach import planner as ket_hon_khong_tach

    _install(monkeypatch, ket_hon_tach, "Nội dung không rõ tiêu đề", [
        {"fileIndex": 0, "pageFrom": 1, "pageTo": 1, "type": "other", "documentName": "Tài liệu đính kèm"},
    ])
    result = await ket_hon_tach.plan([_pdf("giay xac nhan.pdf", 1)], {"splitDocuments": True}, {})
    assert result["attachments"][0]["documentName"] == "giay xac nhan"

    _install(monkeypatch, ket_hon_khong_tach, "Nội dung không rõ tiêu đề", [
        {"index": 0, "type": "other", "documentName": "Tài liệu đính kèm"},
    ])
    result = await ket_hon_khong_tach.plan([_pdf("IMG_2034.pdf", 1)], {}, {})
    assert result["attachments"][0]["documentName"] == "Giấy tờ kèm theo"


@pytest.mark.parametrize("llm", [RuntimeError("provider down"), [
    {"fileIndex": 0, "pageFrom": 1, "pageTo": 1, "type": "loai_la", "documentName": ""},
]])
async def test_ket_hon_tach_do_chu_chi_do_khi_llm_khong_tra_loai_hop_le(monkeypatch, llm):
    _install(monkeypatch, ket_hon_tach, "TỜ KHAI ĐĂNG KÝ KẾT HÔN", llm)

    result = await ket_hon_tach.plan([_pdf("to-khai.pdf", 1)], {"splitDocuments": True}, {})

    assert result["extracted"]["classified"][0]["type"] == "marriage_declaration"
    assert result["attachments"][0]["documentName"] == "Tờ khai đăng ký kết hôn"


async def test_the_can_cuoc_dat_ten_rieng_khong_ghi_ca_ho_ten(monkeypatch):
    _install(monkeypatch, thay_doi_khong_tach, "CĂN CƯỚC CÔNG DÂN Số 001200000011 Họ và tên NGUYEN VAN AN", [
        {"fileIndex": 0, "type": "identity", "identityType": "cmnd", "documentName": "CCCD NGUYEN VAN AN",
         "subjectName": "NGUYEN VAN AN"},
    ])

    result = await thay_doi_khong_tach.plan([_pdf("the.pdf", 1)], {}, {})

    assert result["attachments"][0]["documentName"] == "Căn cước công dân An"


def test_giam_ho_tep_dai_duoc_phan_du_va_giu_ca_cuoi_van_ban():
    from app.pipelines.dang_ky_giam_ho.attach.dinh_kem_khong_tach.planner import _text_budgets, _truncate_text

    texts = ["a" * 1000] * 12 + ["TIÊU ĐỀ " + "x" * 11000 + " PHẦN QUYẾT ĐỊNH CUỐI"]
    budgets = _text_budgets(texts)
    assert budgets[-1] > 3000
    sent = _truncate_text(texts[-1], budgets[-1])
    assert sent.startswith("TIÊU ĐỀ") and sent.endswith("PHẦN QUYẾT ĐỊNH CUỐI")
    assert sum(len(_truncate_text(t, b)) for t, b in zip(texts, budgets)) <= 24000 + 10


async def test_dang_ky_lai_khai_sinh_trang_tiep_noi_cua_so_ho_khau_va_mat_sau_the_gop_mot_tai_lieu(monkeypatch):
    text = _pages(
        "SỔ HỘ KHẨU", "SỔ HỘ KHẨU\nHọ và tên chủ hộ: NGUYEN VAN A", "QUAN HỆ VỚI CHỦ HỘ: VỢ\nHọ và tên: TRAN THI B",
        "GIẤY CHỨNG MINH NHÂN DÂN\nHọ tên TRAN THI B", "Dân tộc: Kinh\nNGÓN TRỎ TRÁI",
        "GIẤY KHAI SINH\nHọ và tên: NGUYEN VAN C", "GIẤY KHAI SINH\nHọ và tên: NGUYEN VAN D",
    )
    _install(monkeypatch, khai_sinh_tach, text, [
        {"fileIndex": 0, "pageFrom": 1, "pageTo": 1, "type": "personal_supporting_document", "documentName": "Sổ hộ khẩu"},
        {"fileIndex": 0, "pageFrom": 2, "pageTo": 2, "type": "personal_supporting_document", "documentName": "Sổ hộ khẩu",
         "continuesPrevious": True},
        {"fileIndex": 0, "pageFrom": 3, "pageTo": 3, "type": "personal_supporting_document", "documentName": "Sổ hộ khẩu",
         "continuesPrevious": True},
        {"fileIndex": 0, "pageFrom": 4, "pageTo": 4, "type": "identity", "documentName": "Căn cước công dân"},
        {"fileIndex": 0, "pageFrom": 5, "pageTo": 5, "type": "identity", "documentName": "Căn cước công dân",
         "continuesPrevious": True},
        {"fileIndex": 0, "pageFrom": 6, "pageTo": 6, "type": "birth_certificate_copy", "documentName": "Giấy khai sinh"},
        # Giấy độc lập cùng loại: LLM không đặt cờ (hoặc đặt sai kiểu chuỗi) → giữ riêng.
        {"fileIndex": 0, "pageFrom": 7, "pageTo": 7, "type": "birth_certificate_copy", "documentName": "Giấy khai sinh",
         "continuesPrevious": "true"},
    ])

    result = await khai_sinh_tach.plan([_pdf("ho-so.pdf", 7)], {"splitDocuments": True}, {})

    pages_by_doc = sorted(
        [page for source in item["sourceSegments"] for page in source["pageIndexes"]]
        for item in result["attachments"]
    )
    assert pages_by_doc == [[0, 1, 2], [3, 4], [5], [6]]
    assert _covered_pages(result["attachments"]) == list(range(7))


async def test_dang_ky_lai_khai_sinh_trang_tiep_noi_khong_nhap_vao_trang_trang(monkeypatch):
    text = _pages("", "QUAN HỆ VỚI CHỦ HỘ: CON\nHọ và tên: NGUYEN VAN C")
    _install(monkeypatch, khai_sinh_tach, text, [
        {"fileIndex": 0, "pageFrom": 1, "pageTo": 1, "type": "blank_page", "documentName": "Trang trắng"},
        {"fileIndex": 0, "pageFrom": 2, "pageTo": 2, "type": "personal_supporting_document", "documentName": "Sổ hộ khẩu",
         "continuesPrevious": True},
    ])

    result = await khai_sinh_tach.plan([_pdf("ho-so.pdf", 2)], {"splitDocuments": True}, {})

    assert _covered_pages(result["attachments"]) == [1]
