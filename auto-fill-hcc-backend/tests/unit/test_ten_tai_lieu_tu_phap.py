"""Tên tài liệu đính kèm của 5 thủ tục hộ tịch trên Cổng DVC quốc gia mới (cả chế độ tách và không tách):
≤ 45 ký tự, không ngoặc / "/" / dấu chấm; CCCD và giấy khai sinh chỉ kèm tên riêng; LLM không đặt tên → tên tệp đọc
được như chữ, tên do máy sinh → "Giấy tờ kèm theo"; tệp Word được đọc chữ để LLM đặt tên."""
import asyncio
import base64
import importlib
import io
import json
import zipfile

import pytest

from app.pipelines._shared.ten_tai_lieu_tu_phap import MAX_LEN, ten_khong_trung, ten_tai_lieu, ten_tu_tep
from app.process.schemas import FileItem
from app.services import ocr

_PKGS = ["trich_luc_dvc_moi", "cai_chinh_dvc_moi", "khai_sinh_dvc_moi", "khai_tu_dvcqg", "xac_nhan_tthn_dvc_moi"]
_DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


def test_ten_dai_cat_o_ranh_gioi_chu_va_bo_ky_tu_cam():
    name = ten_tai_lieu("a.pdf", {"documentName": "Tờ khai đăng ký việc thay đổi cải chính bổ sung thông tin hộ tịch"})
    assert len(name) <= MAX_LEN and name == "Tờ khai đăng ký việc thay đổi cải chính bổ"
    name = ten_tai_lieu("a.pdf", {"documentName": "Quyết định số 12/QĐ-UBND (bản sao).pdf"})
    assert not any(ch in name for ch in "()/.") and name.startswith("Quyết định số 12 QĐ-UBND")


def test_tieu_de_in_hoa_ve_hoa_chu_dau():
    assert ten_tai_lieu("a.pdf", {"documentName": "BẢN SAO GIẤY KHAI SINH"}) == "Bản sao giấy khai sinh"


def test_cccd_va_giay_khai_sinh_chi_kem_ten_rieng():
    assert ten_tai_lieu("a.jpg", {"matThe": "truoc", "chuThe": "NGUYỄN VĂN AN"}) == "Căn cước công dân An mặt trước"
    assert ten_tai_lieu("a.jpg", {"matThe": "sau", "chuThe": "NGUYEN<<VAN<AN"}) == "Căn cước công dân An mặt sau"
    assert ten_tai_lieu("a.jpg", {"matThe": "ca_hai", "chuThe": ""}) == "Căn cước công dân"
    gks = {"documentName": "GIẤY KHAI SINH", "nguoiKhaiSinh": "NGUYỄN THỊ BÌNH"}
    assert ten_tai_lieu("a.pdf", gks) == "Giấy khai sinh Bình"
    assert ten_tai_lieu("a.pdf", {"documentName": "Tờ khai", "nguoiKhaiSinh": ""}) == "Tờ khai"
    long_title = {"documentName": "Trích lục khai sinh bản sao cấp từ cơ sở dữ liệu hộ tịch", "nguoiKhaiSinh": "B"}
    assert len(ten_tai_lieu("a.pdf", long_title)) <= MAX_LEN and ten_tai_lieu("a.pdf", long_title).endswith(" B")


@pytest.mark.parametrize("file_name, expected", [
    ("ghi-chu.pdf", "ghi-chu"),
    ("scan (1).final.pdf", "scan 1 final"),
    ("to_khai_ban_chinh.docx", "to khai ban chinh"),
    ("IMG_0707.jpeg", "Giấy tờ kèm theo"),
    ("z123.pdf", "Giấy tờ kèm theo"),
    ("1795060837586_21907949269160898.jpg", "Giấy tờ kèm theo"),
    ("att.bsDAn-p8lhdBNQ5XfaoII3MGLYkBHVJ6.jpeg", "Giấy tờ kèm theo"),
    ("GiayKhaiSinhBanChinh - 2026-01-02T101010.123.docx", "Giấy tờ kèm theo"),
])
def test_llm_khong_dat_ten_thi_lay_ten_tep_doc_duoc(file_name, expected):
    assert ten_tu_tep(file_name) == expected
    assert ten_tai_lieu(file_name, {"documentName": ""}) == expected


def test_trung_ten_danh_so_van_trong_45_ky_tu():
    seen: dict[str, int] = {}
    base = "Tờ khai thay đổi cải chính hộ tịch bổ sung thêm"[:MAX_LEN]
    names = [ten_khong_trung(base, seen) for _ in range(3)]
    assert names[0] == base and names[1].endswith(" 2") and names[2].endswith(" 3")
    assert all(len(n) <= MAX_LEN for n in names)


@pytest.mark.parametrize("pkg", _PKGS)
@pytest.mark.parametrize("che_do", ["dinh_kem_khong_tach", "dinh_kem_tach"])
def test_prompt_dat_ten_ngan_va_ten_nguoi_khai_sinh(pkg, che_do):
    prompt = importlib.import_module(f"app.pipelines.{pkg}.attach.{che_do}.prompt").SYSTEM_PROMPT
    assert "tối đa 45 ký tự" in prompt and "BỎ số hiệu" in prompt
    assert '"nguoiKhaiSinh"' in prompt and "NGƯỜI ĐƯỢC KHAI SINH" in prompt


def _docx(text: str) -> str:
    body = (f'<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>'
            f'<w:p><w:r><w:t>{text}</w:t></w:r></w:p></w:body></w:document>')
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("word/document.xml", body)
    return f"data:{_DOCX_MIME};base64," + base64.b64encode(buf.getvalue()).decode()


@pytest.mark.parametrize("pkg", _PKGS)
@pytest.mark.parametrize("che_do", ["dinh_kem_khong_tach", "dinh_kem_tach"])
def test_tep_word_duoc_doc_chu_de_llm_dat_ten(monkeypatch, pkg, che_do):
    module = importlib.import_module(f"app.pipelines.{pkg}.attach.{che_do}.planner")
    sent = []

    async def fake_ocr(files):
        return [{"text": ""} for _ in files]

    async def fake_chat(messages, *_a, **_k):
        sent.append(messages[-1]["content"])
        return json.dumps({"documents": [{"index": 0, "fileIndex": 0, "pages": [1], "docType": "other",
                                          "documentName": "GIẤY KHAI SINH", "matThe": "", "chuThe": "",
                                          "nguoiKhaiSinh": "NGUYỄN VĂN A"}]})

    monkeypatch.setattr(ocr, "ocr_per_file", fake_ocr)
    monkeypatch.setattr(module.client, "chat", fake_chat)
    files = [FileItem(name="GiayKhaiSinh - 2026-01-02T101010.docx", type=_DOCX_MIME,
                      dataUrl=_docx("CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM GIẤY KHAI SINH"), role="")]
    res = asyncio.run(module.plan(files, {"splitDocuments": che_do == "dinh_kem_tach"}))
    assert sent and "GIẤY KHAI SINH" in sent[0]
    assert [(a["fileIndex"], a["documentName"], a.get("sourceSegments")) for a in res["attachments"]] == [
        (0, "Giấy khai sinh A", None)]
