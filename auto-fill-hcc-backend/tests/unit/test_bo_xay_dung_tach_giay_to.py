"""Cài đặt "Tách giấy tờ" cho 12 thủ tục cổng DVC Bộ Xây dựng (13 key) — dùng chung ``plan_tach_theo_trang``.

Hợp đồng: BẬT tách thì một PDF gộp nhiều giấy được chia theo trang, mỗi giấy vào ĐÚNG dòng như khi tải riêng giấy đó ở
chế độ không tách, không sót trang nào; TẮT tách (client cũ / không phải boolean True) thì đính nguyên tệp; LLM chia
giấy lỗi thì quay về chế độ không tách trên tệp gốc. Dữ liệu giả: OCR và LLM đều thay bằng hàm giả theo nhãn "LOAI:".
"""

import base64
import importlib
import re

import fitz
import pytest

from app.attachments.schemas import AttachmentPlanResp
from app.channels.handfree import procedure_registry as handfree_registry
from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach import planner as split_engine
from app.process.schemas import FileItem
from app.procedures import registry
from app.services import ocr as ocr_service

_PDF = "application/pdf"

# pipeline → (các key registry, loại giấy của từng đoạn trong tệp gộp, cách LLM giả trả kết quả)
_CASES = {
    "cap_giay_phep_xay_dung": (
        ("cap-giay-phep-xay-dung-moi-nha-o-rieng-le",),
        ["building_permit_application", "identity_document", "land_legal_document", "construction_design_drawings"],
        "gpxd",
    ),
    "dieu_chinh_giay_phep_xay_dung": (
        ("dieu-chinh-giay-phep-xay-dung",), ["don_dieu_chinh", "gpxd_da_cap", "hstk_dieu_chinh", "other"], "flat"),
    "gia_han_giay_phep_xay_dung": (
        ("gia-han-giay-phep-xay-dung",), ["don_gia_han", "cccd", "gpxd_da_cap", "giay_to_dat_dai"], "flat"),
    "sua_chua_cai_tao_gpxd": (
        ("sua-chua-cai-tao-gpxd-nha-o-rieng-le", "sua-chua-cai-tao-gpxd-cong-trinh"),
        ["don_gpxd", "gcn_qsdd", "ban_ve_thiet_ke", "other"], "flat"),
    "cap_phep_long_duong_via_he": (
        ("cap-phep-long-duong-via-he",), ["van_ban_de_nghi", "phuong_an", "other"], "flat"),
    "chap_thuan_dau_noi_tam": (
        ("chap-thuan-dau-noi-tam",), ["don_de_nghi", "cccd", "hd_chu_truong", "ho_so_ban_ve"], "flat"),
    "cap_giay_phep_chat_ha_cay_xanh": (
        ("cap-giay-phep-chat-ha-cay-xanh",), ["don_de_nghi", "cccd", "anh_hien_trang"], "flat"),
    "tham_dinh_bcnckt": (
        ("tham-dinh-bcnckt",), ["to_trinh", "chu_truong", "bao_cao_nckt", "other"], "flat"),
    "cho_thue_thue_mua_nha_o_xa_hoi": (
        ("cho-thue-thue-mua-nha-o-xa-hoi",), ["to_don", "cccd", "dieu_kien", "doi_tuong"], "flat"),
    "cap_lai_phu_hieu_xe_oto": (
        ("cap-cap-lai-phu-hieu-xe-kinh-doanh-van-tai",), ["de_nghi", "ho_so_xe", "cccd"], "flat"),
    "cap_bo_sung_xe_tap_lai_cap_lai_giay_phep_xe_tap_lai": (
        ("cap-bo-sung-xe-tap-lai-cap-lai-giay-phep-xe-tap-lai",), ["danh_sach_de_nghi", "ho_so_xe", "cccd"], "flat"),
    "cap_giay_phep_lien_van_viet_lao": (
        ("cap-giay-phep-lien-van-viet-lao",), ["giay_de_nghi", "dang_ky_xe", "quyet_dinh_cong_tac", "cccd"],
        "lien_van"),
}
_PIPELINES = sorted(_CASES)
_KEYS = [key for p in _PIPELINES for key in _CASES[p][0]]
# Mỗi giấy 1–2 trang: giấy thứ hai dài 2 trang để kiểm cả giấy nhiều trang.
_PAGES = [1, 2, 1, 1]


def _modules(pipeline: str):
    base = f"app.pipelines.{pipeline}.attach"
    return (importlib.import_module(f"{base}.planner"), importlib.import_module(f"{base}.dinh_kem_khong_tach.planner"),
            importlib.import_module(f"{base}.dinh_kem_tach.planner"))


def _pdf(name: str, pages: int) -> FileItem:
    with fitz.open() as doc:
        for _ in range(pages):
            doc.new_page()
        data = base64.b64encode(doc.tobytes()).decode()
    return FileItem(name=name, type=_PDF, dataUrl=f"data:{_PDF};base64,{data}", role="attachment")


def _paged(pages: list[str]) -> str:
    return "\n".join(f"───── Trang {n}/{len(pages)} ─────\n{text}" for n, text in enumerate(pages, start=1))


def _giay(types: list[str]) -> list[list[str]]:
    """Chữ từng trang của từng giấy; trang đầu mỗi giấy mang nhãn loại cho LLM giả."""
    return [[f"LOAI:{t} trang đầu giấy {k + 1}"] + [f"tiếp giấy {k + 1}"] * (_PAGES[k] - 1)
            for k, t in enumerate(types)]


def _mock(monkeypatch, khong_tach, style: str, texts: dict[str, str], segments):
    """OCR giả: chữ nạp sẵn (tệp đã cắt) trước, rồi theo tên tệp. LLM giả: loại = nhãn LOAI đầu tiên trong chữ."""
    calls = {"chia_giay": 0}

    async def fake_ocr(files, **_):
        return [{"name": f["name"], "type": f.get("type"),
                 "text": ocr_service.preset_text(f.get("dataUrl") or "") or texts.get(f["name"], "")} for f in files]

    async def fake_chia_giay(pages_by_file, system_prompt):
        calls["chia_giay"] += 1
        assert "hồ sơ" in system_prompt
        if isinstance(segments, Exception):
            raise segments
        return segments

    def loai(text: str) -> str:
        found = re.search(r"LOAI:(\w+)", text or "")
        return found.group(1) if found else "other"

    async def fake_classify(documents, titles=None):
        types = {int(d["index"]): loai(d["text"]) for d in documents}
        if style == "gpxd":
            return {i: {"type": t, "title": ""} for i, t in types.items()}, "nha_o_rieng_le"
        if style == "lien_van":
            return True, types
        return types

    monkeypatch.setattr(ocr_service, "ocr_per_file", fake_ocr)
    monkeypatch.setattr(split_engine, "chia_giay", fake_chia_giay)
    monkeypatch.setattr(khong_tach, "_classify_with_llm", fake_classify)
    return calls


def _row(item: dict) -> tuple:
    return (item.get("target"), item.get("componentIndex"), item.get("componentName"), item.get("slotIndex"),
            item.get("slotKey"))


def _rows_by_source(items: list[dict]) -> dict[tuple[int, tuple[int, ...] | None], set[tuple]]:
    """(tệp, trang 0-based | None = cả tệp) → các dòng nhận phần đó."""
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


# --------------------------------------------------------------------------------------
# KHAI BÁO
# --------------------------------------------------------------------------------------
@pytest.mark.parametrize("key", _KEYS)
def test_khai_co_tach_o_ca_loi_va_tro_ly(key):
    assert registry.get_procedure(key)["supportsSplitDocuments"] is True
    handfree = next(p for p in handfree_registry.PROCEDURES if p["key"] == key)
    assert handfree["supportsSplitDocuments"] is True
    # Registry trỏ vào bộ điều phối attach/planner.py.
    assert registry.get_attach_pipeline(key).__module__.endswith(".attach.planner")


@pytest.mark.parametrize("pipeline", _PIPELINES)
def test_prompt_chia_trang_rieng_tung_thu_tuc(pipeline):
    _, _, tach = _modules(pipeline)
    assert "theo TỪNG TRANG" in tach.SYSTEM_PROMPT and "hồ sơ" in tach.SYSTEM_PROMPT


def test_prompt_chung_khong_doi_khi_khong_co_ghi_chu():
    from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.prompt import build_system_prompt

    base = build_system_prompt("hồ sơ X", ("ĐƠN",))
    noted = build_system_prompt("hồ sơ X", ("ĐƠN",), ghi_chu="Bộ bản vẽ là MỘT giấy.")
    assert "Bộ bản vẽ" not in base
    assert noted == base.replace("là HAI giấy.\n3.", "là HAI giấy.\n   Bộ bản vẽ là MỘT giấy.\n3.")


# --------------------------------------------------------------------------------------
# ĐIỀU PHỐI
# --------------------------------------------------------------------------------------
@pytest.mark.asyncio
@pytest.mark.parametrize("pipeline", _PIPELINES)
async def test_dieu_phoi_chi_tach_khi_bat_va_client_cat_duoc_trang(monkeypatch, pipeline):
    dispatcher, khong_tach, tach = _modules(pipeline)
    calls = []

    async def fake(name):
        async def run(files, options, session):
            calls.append(name)
            return {}
        return run

    monkeypatch.setattr(tach, "plan", await fake("tach"))
    monkeypatch.setattr(khong_tach, "plan", await fake("khong_tach"))
    for options in ({"splitDocuments": True}, {"splitDocuments": True, "supportsSourceSegments": True}, {}, None,
                    {"splitDocuments": False}, {"splitDocuments": "true"},
                    {"splitDocuments": True, "supportsSourceSegments": False}):
        await dispatcher.plan([], options, None)
    assert calls == ["tach", "tach", "khong_tach", "khong_tach", "khong_tach", "khong_tach", "khong_tach"]


# --------------------------------------------------------------------------------------
# TÁCH
# --------------------------------------------------------------------------------------
@pytest.mark.asyncio
@pytest.mark.parametrize("pipeline", _PIPELINES)
async def test_bat_tach_moi_giay_vao_dung_dong_nhu_tai_rieng_khong_sot_trang(monkeypatch, pipeline):
    _, types, style = _CASES[pipeline]
    dispatcher, khong_tach, _ = _modules(pipeline)
    giay = _giay(types)
    total = sum(len(g) for g in giay)

    # Mốc: chế độ không tách, mỗi giấy một tệp riêng.
    rieng_texts = {f"giay{k}.pdf": _paged(pages) for k, pages in enumerate(giay)}
    _mock(monkeypatch, khong_tach, style, rieng_texts, AssertionError("không gọi chia giấy"))
    rieng = await dispatcher.plan([_pdf(f"giay{k}.pdf", len(p)) for k, p in enumerate(giay)], {}, None)
    expected = _rows_by_source(rieng["attachments"])

    # Chế độ tách: cả bộ quét chung một PDF.
    segments, start = [], 1
    for k, pages in enumerate(giay):
        segments.append({"fileIndex": 0, "pages": list(range(start, start + len(pages))), "docType": "giay_to",
                         "documentName": f"Giấy {k + 1}"})
        start += len(pages)
    calls = _mock(monkeypatch, khong_tach, style, {"bo.pdf": _paged([t for g in giay for t in g])}, segments)
    res = await dispatcher.plan([_pdf("bo.pdf", total)], {"splitDocuments": True}, None)
    items = res["attachments"]

    assert calls["chia_giay"] == 1
    AttachmentPlanResp.model_validate({"attachments": items})
    assert all(item["fileIndex"] == 0 and item.get("sourceSegments") for item in items)
    got = _rows_by_source(items)
    pages = sorted(p for (_, chosen) in got for p in chosen)
    assert pages == list(range(total)), "mỗi trang đúng một lần"
    start = 0
    for k, giay_k in enumerate(giay):
        chosen = tuple(range(start, start + len(giay_k)))
        assert got[(0, chosen)] == expected[(k, None)], (k, types[k])
        start += len(giay_k)
    # Các giấy rơi vào ít nhất hai dòng khác nhau — không phải cả bộ dồn một dòng.
    assert len({row for rows in got.values() for row in rows}) >= 2
    assert res["extracted"]["attachmentMode"] == "split"
    assert not any("chưa được đính" in e for e in res["errors"])


@pytest.mark.asyncio
@pytest.mark.parametrize("pipeline", _PIPELINES)
@pytest.mark.parametrize("options", [{}, None, {"splitDocuments": False}])
async def test_tat_tach_dinh_nguyen_tep(monkeypatch, pipeline, options):
    _, types, style = _CASES[pipeline]
    dispatcher, khong_tach, _ = _modules(pipeline)
    giay = _giay(types)
    calls = _mock(monkeypatch, khong_tach, style, {"bo.pdf": _paged([t for g in giay for t in g])},
                  AssertionError("không gọi chia giấy"))
    res = await dispatcher.plan([_pdf("bo.pdf", sum(len(g) for g in giay))], options, None)
    assert calls["chia_giay"] == 0
    assert res["attachments"] and all(i["fileIndex"] == 0 and not i.get("sourceSegments") for i in res["attachments"])
    assert res.get("extracted", {}).get("attachmentMode") != "split"


@pytest.mark.asyncio
@pytest.mark.parametrize("pipeline", _PIPELINES)
async def test_chia_giay_loi_quay_ve_khong_tach(monkeypatch, pipeline):
    _, types, style = _CASES[pipeline]
    dispatcher, khong_tach, _ = _modules(pipeline)
    giay = _giay(types)
    texts = {"bo.pdf": _paged([t for g in giay for t in g])}
    files = [_pdf("bo.pdf", sum(len(g) for g in giay))]

    _mock(monkeypatch, khong_tach, style, texts, AssertionError("không gọi chia giấy"))
    khong = await dispatcher.plan(files, {}, None)
    calls = _mock(monkeypatch, khong_tach, style, texts, RuntimeError("LLM sập"))
    res = await dispatcher.plan(files, {"splitDocuments": True}, None)

    assert calls["chia_giay"] == 1
    assert res["errors"][0] == "attachment_agent (tách): LLM sập — đính nguyên tệp."
    assert not any(i.get("sourceSegments") for i in res["attachments"])
    assert _rows_by_source(res["attachments"]) == _rows_by_source(khong["attachments"])
