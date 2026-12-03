"""Cài đặt "Tách giấy tờ" cho chứng thực giao dịch liên quan đến tài sản (2.001035) — dùng chung ``plan_tach_theo_trang``.

Hợp đồng: BẬT tách thì một PDF scan chung (giấy chứng nhận, CCCD, giấy ủy quyền, hợp đồng + lời chứng) được chia theo
trang, mỗi giấy vào ĐÚNG dòng như khi tải riêng giấy đó ở chế độ không tách, không sót trang; TẮT tách (client cũ / không
phải boolean True) hoặc đang tick "tách hồ sơ" thì đính nguyên tệp; LLM chia giấy lỗi thì quay về chế độ không tách.
Dữ liệu giả: OCR và LLM đều thay bằng hàm giả theo nhãn "LOAI:".
"""

import base64
import re

import fitz
import pytest

from app.attachments.schemas import AttachmentPlanResp
from app.channels.handfree import procedure_registry as handfree_registry
from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach import planner as split_engine
from app.pipelines.chung_thuc_giao_dich_tai_san.attach import planner as dispatcher
from app.pipelines.chung_thuc_giao_dich_tai_san.attach.dinh_kem_khong_tach import planner as khong_tach
from app.pipelines.chung_thuc_giao_dich_tai_san.attach.dinh_kem_tach import planner as tach
from app.process.schemas import FileItem
from app.procedures import registry
from app.services import ocr as ocr_service

KEY = "chung-thuc-giao-dich-tai-san"
_PDF = "application/pdf"
# Bộ scan chung hay gặp: GCN 2 trang (trang sơ đồ), CCCD, giấy ủy quyền nộp hồ sơ, hợp đồng 2 trang (trang lời chứng).
_TYPES = ["asset_ownership_proof", "identity_document", "authorization", "transaction_draft"]
_PAGES = [2, 1, 1, 2]
_COMPONENTS = [
    {"index": 1, "componentName": "Bản chính hoặc bản sao có chứng thực của giấy chứng nhận quyền sở hữu, quyền sử dụng"},
    {"index": 2, "componentName": "Dự thảo giao dịch"},
]


def _pdf(name: str, pages: int) -> FileItem:
    with fitz.open() as doc:
        for _ in range(pages):
            doc.new_page()
        data = base64.b64encode(doc.tobytes()).decode()
    return FileItem(name=name, type=_PDF, dataUrl=f"data:{_PDF};base64,{data}", role="attachment")


def _paged(pages: list[str]) -> str:
    return "\n".join(f"───── Trang {n}/{len(pages)} ─────\n{text}" for n, text in enumerate(pages, start=1))


def _giay() -> list[list[str]]:
    return [[f"LOAI:{t} trang đầu giấy {k + 1}"] + [f"tiếp giấy {k + 1}"] * (_PAGES[k] - 1)
            for k, t in enumerate(_TYPES)]


def _mock(monkeypatch, texts: dict[str, str], segments):
    calls = {"chia_giay": 0}

    async def fake_ocr(files, **_):
        return [{"name": f["name"], "type": f.get("type"),
                 "text": ocr_service.preset_text(f.get("dataUrl") or "") or texts.get(f["name"], "")} for f in files]

    async def fake_chia_giay(pages_by_file, system_prompt):
        calls["chia_giay"] += 1
        assert system_prompt == tach.SYSTEM_PROMPT
        if isinstance(segments, Exception):
            raise segments
        return segments

    async def fake_classify(documents):
        out = {}
        for d in documents:
            found = re.search(r"LOAI:(\w+)", d["text"] or "")
            doc_type = found.group(1) if found else "other"
            out[int(d["index"])] = {"type": doc_type, "title": "",
                                    "certificationTarget": doc_type == "transaction_draft"}
        return out

    monkeypatch.setattr(ocr_service, "ocr_per_file", fake_ocr)
    monkeypatch.setattr(split_engine, "chia_giay", fake_chia_giay)
    monkeypatch.setattr(khong_tach, "_classify_with_llm", fake_classify)
    return calls


def _row(item: dict) -> tuple:
    return item.get("target"), item.get("componentIndex"), item.get("componentName")


def _rows_by_source(items: list[dict]) -> dict:
    out: dict = {}
    for item in items:
        segments = item.get("sourceSegments")
        if segments:
            parts = [(s["fileIndex"], tuple(s["pageIndexes"]) if s.get("pageIndexes") is not None else None)
                     for s in segments]
        else:
            parts = [(i, None) for i in (item.get("sourceFileIndexes") or [item["fileIndex"]])]
        for part in parts:
            out.setdefault(part, set()).add(_row(item))
    return out


def _options(**extra) -> dict:
    return {"attachmentContext": {"components": _COMPONENTS}, **extra}


# --------------------------------------------------------------------------------------
# KHAI BÁO + ĐIỀU PHỐI
# --------------------------------------------------------------------------------------
def test_khai_co_tach_o_ca_loi_va_tro_ly():
    assert registry.get_procedure(KEY)["supportsSplitDocuments"] is True
    handfree = next(p for p in handfree_registry.PROCEDURES if p["key"] == KEY)
    assert handfree["supportsSplitDocuments"] is True
    assert registry.get_attach_pipeline(KEY).__module__ == dispatcher.__name__


def test_prompt_chia_trang_rieng_thu_tuc():
    assert "theo TỪNG TRANG" in tach.SYSTEM_PROMPT
    assert "chứng thực hợp đồng, giao dịch" in tach.SYSTEM_PROMPT
    assert "LỜI CHỨNG THỰC" in tach.SYSTEM_PROMPT


@pytest.mark.asyncio
async def test_dieu_phoi_chi_tach_khi_bat_va_khong_tick_tach_ho_so(monkeypatch):
    calls = []

    def fake(name):
        async def run(files, options, session):
            calls.append(name)
            return {}
        return run

    monkeypatch.setattr(tach, "plan", fake("tach"))
    monkeypatch.setattr(khong_tach, "plan", fake("khong_tach"))
    for options in ({"splitDocuments": True}, {"splitDocuments": True, "splitMode": False}, {}, None,
                    {"splitDocuments": False}, {"splitDocuments": "true"},
                    {"splitDocuments": True, "supportsSourceSegments": False},
                    {"splitDocuments": True, "splitMode": True}):
        await dispatcher.plan([], options, None)
    assert calls == ["tach", "tach", "khong_tach", "khong_tach", "khong_tach", "khong_tach", "khong_tach",
                     "khong_tach"]


# --------------------------------------------------------------------------------------
# TÁCH
# --------------------------------------------------------------------------------------
@pytest.mark.asyncio
async def test_bat_tach_moi_giay_vao_dung_dong_nhu_tai_rieng_khong_sot_trang(monkeypatch):
    giay = _giay()
    total = sum(len(g) for g in giay)

    # Mốc: chế độ không tách, mỗi giấy một tệp riêng.
    _mock(monkeypatch, {f"giay{k}.pdf": _paged(p) for k, p in enumerate(giay)}, AssertionError("không chia giấy"))
    rieng = await dispatcher.plan([_pdf(f"giay{k}.pdf", len(p)) for k, p in enumerate(giay)], _options(), None)
    expected = _rows_by_source(rieng["attachments"])

    segments, start = [], 1
    for k, pages in enumerate(giay):
        segments.append({"fileIndex": 0, "pages": list(range(start, start + len(pages))), "docType": "giay_to",
                         "documentName": f"Giấy {k + 1}"})
        start += len(pages)
    calls = _mock(monkeypatch, {"bo.pdf": _paged([t for g in giay for t in g])}, segments)
    res = await dispatcher.plan([_pdf("bo.pdf", total)], _options(splitDocuments=True), None)
    items = res["attachments"]

    assert calls["chia_giay"] == 1
    AttachmentPlanResp.model_validate({"attachments": items})
    assert all(item["fileIndex"] == 0 and item.get("sourceSegments") for item in items)
    got = _rows_by_source(items)
    assert sorted(p for (_, chosen) in got for p in chosen) == list(range(total)), "mỗi trang đúng một lần"
    start = 0
    for k, giay_k in enumerate(giay):
        chosen = tuple(range(start, start + len(giay_k)))
        assert got[(0, chosen)] == expected[(k, None)], (k, _TYPES[k])
        start += len(giay_k)
    # GCN (trang 1-2) → dòng giấy chứng nhận, hợp đồng + lời chứng (trang 5-6) → dòng Dự thảo giao dịch,
    # CCCD và giấy ủy quyền → thêm thành phần mới.
    assert got[(0, (0, 1))] == {("existing", 1, _COMPONENTS[0]["componentName"])}
    assert got[(0, (4, 5))] == {("existing", 2, "Dự thảo giao dịch")}
    assert {r[0] for r in got[(0, (2,))] | got[(0, (3,))]} == {"new"}
    assert res["extracted"]["attachmentMode"] == "split"
    assert not any("chưa được đính" in e for e in res["errors"])


@pytest.mark.asyncio
@pytest.mark.parametrize("options", [{}, None, {"splitDocuments": False}, {"splitDocuments": True, "splitMode": True}])
async def test_tat_tach_dinh_nguyen_tep(monkeypatch, options):
    giay = _giay()
    calls = _mock(monkeypatch, {"bo.pdf": _paged([t for g in giay for t in g])}, AssertionError("không chia giấy"))
    res = await dispatcher.plan([_pdf("bo.pdf", sum(len(g) for g in giay))], options, None)
    assert calls["chia_giay"] == 0
    items = res["attachments"]
    assert len(items) == 1 and items[0]["fileIndex"] == 0 and not items[0].get("sourceSegments")
    assert res.get("extracted", {}).get("attachmentMode") != "split"


@pytest.mark.asyncio
async def test_chia_giay_loi_quay_ve_khong_tach(monkeypatch):
    giay = _giay()
    texts = {"bo.pdf": _paged([t for g in giay for t in g])}
    files = [_pdf("bo.pdf", sum(len(g) for g in giay))]

    _mock(monkeypatch, texts, AssertionError("không chia giấy"))
    khong = await dispatcher.plan(files, _options(), None)
    calls = _mock(monkeypatch, texts, RuntimeError("LLM sập"))
    res = await dispatcher.plan(files, _options(splitDocuments=True), None)

    assert calls["chia_giay"] == 1
    assert res["errors"][0] == "attachment_agent (tách): LLM sập — đính nguyên tệp."
    assert not any(i.get("sourceSegments") for i in res["attachments"])
    assert _rows_by_source(res["attachments"]) == _rows_by_source(khong["attachments"])
