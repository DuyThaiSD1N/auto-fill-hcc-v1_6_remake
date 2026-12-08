"""Chứng thực bản sao: tài khoản tắt đổi tên tệp + không tách giấy + mỗi tệp là một hồ sơ (1 tệp, hoặc đa tab splitMode)
→ không OCR, không LLM, tên tài liệu lấy từ tên tệp gốc làm sạch theo ô "Tên tài liệu" của cổng."""

import base64

import pytest

from app.pipelines.chung_thuc_ban_sao.attach import planner
from app.pipelines.chung_thuc_ban_sao.attach.stt1_virtual import with_rename_files_option
from app.process.schemas import FileItem

KHONG_DOI_TEN = {"renameAttachmentFiles": False}


def _file(name: str, content: bytes = b"%PDF-1.4 a", type_: str = "application/pdf") -> FileItem:
    return FileItem(name=name, type=type_, role="document",
                    dataUrl=f"data:{type_};base64,{base64.b64encode(content).decode()}")


@pytest.fixture
def no_ocr_llm(monkeypatch):
    async def boom(*_args, **_kwargs):
        raise AssertionError("không được gọi OCR/LLM")

    monkeypatch.setattr(planner.ocr, "ocr_per_file", boom)
    monkeypatch.setattr(planner, "_classify_documents_with_llm", boom)
    monkeypatch.setattr(planner, "_classify_source_files_with_llm", boom)


@pytest.fixture
def ocr_calls(monkeypatch):
    called: list[int] = []

    async def fake_ocr(files):
        called.append(len(files))
        return [{"text": ""} for _ in files]

    monkeypatch.setattr(planner.ocr, "ocr_per_file", fake_ocr)
    return called


async def test_mot_tep_khong_ocr_llm_vao_stt1_ten_goc(no_ocr_llm):
    result = await planner.plan([_file("Giấy khai sinh, bản sao.pdf")], KHONG_DOI_TEN)

    assert result["attachments"] == [{
        "fileIndex": 0,
        "fileName": "Giấy khai sinh, bản sao.pdf",
        "documentName": "Giấy khai sinh bản sao",
        "componentName": planner.DEFAULT_COPY_CERTIFICATION_COMPONENT,
        "target": "existing",
        "componentIndex": 1,
        "needsAddComponent": False,
        "detectedType": "",
    }]
    assert result["errors"] == []
    assert result["stats"]["total_latency_ms"] == 0


@pytest.mark.parametrize(("name", "expected"), [
    ("222.pdf", "222"),
    ("scan_01-02.2026.jpg", "scan_01-02 2026"),
    ("(bản chính) CCCD.pdf", "bản chính CCCD"),
    (",.pdf", "Tài liệu chứng thực"),
    ("x" * 70 + ".pdf", "x" * 48),
    ("Bằng tốt nghiệp đại học chính quy ngành công nghệ thông tin.pdf",
     "Bằng tốt nghiệp đại học chính quy ngành công"),
])
async def test_ten_lam_sach_theo_o_ten_tai_lieu(no_ocr_llm, name, expected):
    result = await planner.plan([_file(name)], KHONG_DOI_TEN)
    document_name = result["attachments"][0]["documentName"]
    assert document_name == expected
    assert len(document_name) <= 50


async def test_da_tab_nhieu_tep_khong_ocr_llm_bo_tep_trung_ten_khong_trung(no_ocr_llm):
    files = [_file("CCCD.pdf", b"a"), _file("CCCD.png", b"b", "image/png"), _file("CCCD (1).pdf", b"a")]
    result = await planner.plan(files, {**KHONG_DOI_TEN, "splitMode": True})

    assert [(a["fileIndex"], a["documentName"], a["target"], a["componentIndex"]) for a in result["attachments"]] == [
        (0, "CCCD", "existing", 1),
        (1, "CCCD 2", "new", None),
    ]
    assert result["attachments"][1]["componentName"] == "CCCD 2"
    assert any("tệp trùng" in e for e in result["errors"])
    assert [row["target"] for row in result["extracted"]["classified"]] == ["existing", "new", "skipped"]


async def test_bo_tep_loai_tru_theo_ten(no_ocr_llm):
    files = [_file("uy-quyen.pdf", b"a"), _file("bang.pdf", b"b")]
    result = await planner.plan(files, {**KHONG_DOI_TEN, "splitMode": True, "excludeFileNames": ["uy-quyen.pdf"]})
    assert [(a["fileIndex"], a["target"], a["componentIndex"]) for a in result["attachments"]] == [(1, "existing", 1)]


@pytest.mark.parametrize("options", [
    {},
    {"renameAttachmentFiles": True},
    {"renameAttachmentFiles": True, "splitMode": True},
    {**KHONG_DOI_TEN, "splitDocuments": True},
    {**KHONG_DOI_TEN, "excludeIdentityDocuments": True},
])
async def test_doi_ten_tach_giay_hoac_bo_can_cuoc_van_doc_noi_dung(ocr_calls, options):
    await planner.plan([_file("a.pdf")], options)
    assert ocr_calls == [1]


async def test_nhieu_tep_gop_mot_ho_so_van_doc_noi_dung(ocr_calls):
    await planner.plan([_file("a.pdf", b"a"), _file("b.pdf", b"b")], {**KHONG_DOI_TEN, "splitMode": False})
    await planner.plan([_file("a.pdf", b"a"), _file("b.pdf", b"b")], KHONG_DOI_TEN)
    assert ocr_calls == [2, 2]


@pytest.mark.parametrize(("user", "expected"), [
    ({"account_settings": {"renameAttachmentFiles": False}}, False),
    ({"account_settings": {"renameAttachmentFiles": True}}, True),
    ({"account_settings": {}}, True),
    ({}, True),
    (None, True),
])
def test_cai_dat_doi_ten_lay_theo_tai_khoan_khong_theo_client(user, expected):
    options = with_rename_files_option({"renameAttachmentFiles": not expected, "splitMode": True}, user,
                                       "chung-thuc-ban-sao")
    assert options == {"renameAttachmentFiles": expected, "splitMode": True}


def test_thu_tuc_khac_khong_dat_khoa():
    options = {"splitMode": True}
    assert with_rename_files_option(options, {"account_settings": {"renameAttachmentFiles": False}},
                                    "chung-thuc-chu-ky") == {"splitMode": True}
