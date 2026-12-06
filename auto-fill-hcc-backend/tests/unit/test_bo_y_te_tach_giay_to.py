"""Cài đặt "Tách giấy tờ" cho 12 thủ tục bảo trợ xã hội / y tế (Bộ Y tế) — dùng chung ``plan_tach_theo_trang``.

Hợp đồng: BẬT tách thì một PDF gộp nhiều giấy được chia theo trang, mỗi giấy vào ĐÚNG dòng như khi tải riêng giấy đó ở
chế độ không tách, không sót trang nào; TẮT tách (client cũ / không phải boolean True) thì đính nguyên tệp; LLM chia
giấy lỗi thì quay về chế độ không tách trên tệp gốc. Dữ liệu giả: OCR trả chữ có TIÊU ĐỀ thật của từng giấy, LLM phân
loại trả rỗng nên planner không tách xếp dòng bằng luật theo tiêu đề (nhánh dự phòng sẵn có của từng planner).

Các hàm ``kiem_*`` dùng lại cho nhóm Bộ Xây dựng / Bộ Công Thương (test_xay_dung_cong_thuong_tach_giay_to.py).
"""

import base64
import importlib

import fitz
import pytest

from app.attachments.schemas import AttachmentPlanResp
from app.channels.handfree import procedure_registry as handfree_registry
from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach import planner as split_engine
from app.process.schemas import FileItem
from app.procedures import registry
from app.services import ocr as ocr_service
from app.services.llm import client as llm_client

_PDF = "application/pdf"
# Mỗi giấy 1–2 trang: giấy thứ nhất dài 2 trang để kiểm cả giấy nhiều trang.
_PAGES = [2, 1, 1]

# pipeline → (các key registry, tiêu đề trang đầu của 3 giấy trong tệp gộp, các giấy phải vào HAI dòng khác nhau)
CASES = {
    "ho_tro_mai_tang": (
        ("ho-tro-mai-tang-1116910",),
        ["TỜ KHAI ĐỀ NGHỊ HỖ TRỢ CHI PHÍ MAI TÁNG (Mẫu số 02)", "TRÍCH LỤC KHAI TỬ (Bản sao)",
         "QUYẾT ĐỊNH VỀ VIỆC THÔI HƯỞNG TRỢ CẤP BẢO HIỂM XÃ HỘI"],
        None,
    ),
    "ho_tro_mai_tang_huu_tri_xa_hoi": (
        ("ho-tro-mai-tang-huu-tri-xa-hoi",),
        ["TỜ KHAI ĐỀ NGHỊ HỖ TRỢ CHI PHÍ MAI TÁNG (Mẫu số 04)", "TRÍCH LỤC KHAI TỬ (Bản sao)",
         "QUYẾT ĐỊNH VỀ VIỆC THÔI HƯỞNG TRỢ CẤP HƯU TRÍ XÃ HỘI"],
        None,
    ),
    "tiep_nhan_doi_tuong_can_bao_ve_khan_cap_vao_co_so_tro_giup_xa_hoi": (
        ("tiep-nhan-doi-tuong-can-bao-ve-khan-cap-vao-co-so-tro-giup-xa-hoi",),
        ["TỜ KHAI ĐỀ NGHỊ CHĂM SÓC, NUÔI DƯỠNG TẠI CƠ SỞ TRỢ GIÚP XÃ HỘI (Mẫu số 04)",
         "BIÊN BẢN TIẾP NHẬN ĐỐI TƯỢNG CẦN BẢO VỆ KHẨN CẤP",
         "CĂN CƯỚC CÔNG DÂN Số định danh cá nhân 001090000001"],
        (0, 1),
    ),
    "doi_cap_lai_giay_xac_nhan_khuyet_tat": (
        ("doi-cap-lai-giay-xac-nhan-khuyet-tat",),
        ["ĐƠN ĐỀ NGHỊ XÁC ĐỊNH, XÁC ĐỊNH LẠI MỨC ĐỘ KHUYẾT TẬT VÀ CẤP, ĐỔI, CẤP LẠI GIẤY XÁC NHẬN KHUYẾT TẬT (Mẫu số 01)",
         "GIẤY XÁC NHẬN KHUYẾT TẬT", "CĂN CƯỚC CÔNG DÂN Số định danh cá nhân 001090000001"],
        None,
    ),
    "cong_bo_du_dk_tiem_chung": (
        ("cong-bo-co-so-du-dieu-kien-tiem-chung",),
        ["TỜ TRÌNH về việc công bố cơ sở đủ điều kiện tiêm chủng",
         "THÔNG BÁO CƠ SỞ ĐỦ ĐIỀU KIỆN TIÊM CHỦNG", "DANH SÁCH CƠ SỞ ĐỦ ĐIỀU KIỆN TIÊM CHỦNG"],
        None,
    ),
    "ho_tro_chi_phi_hoa_tang_bac_ninh": (
        ("ho-tro-chi-phi-hoa-tang-bac-ninh",),
        ["ĐƠN ĐỀ NGHỊ HỖ TRỢ KINH PHÍ HỎA TÁNG (Mẫu số 01)", "HỢP ĐỒNG DỊCH VỤ HỎA TÁNG",
         "TRÍCH LỤC KHAI TỬ (Bản sao)"],
        (0, 1),
    ),
    "ho_tro_chi_phi_van_chuyen_nguoi_tu_vong_den_co_so_hoa_tang": (
        ("ho-tro-chi-phi-van-chuyen-nguoi-tu-vong-den-co-so-hoa-tang",),
        ["ĐƠN ĐỀ NGHỊ HỖ TRỢ CHI PHÍ VẬN CHUYỂN NGƯỜI TỬ VONG ĐẾN CƠ SỞ HỎA TÁNG", "HỢP ĐỒNG DỊCH VỤ HỎA TÁNG",
         "BIÊN BẢN GIAO NHẬN HŨ ĐỰNG TRO CỐT"],
        (0, 1),
    ),
    "ho_tro_mai_tang_dan_toc_thieu_so_lai_chau": (
        ("ho-tro-mai-tang-dan-toc-thieu-so-lai-chau",),
        ["TỜ KHAI ĐỀ NGHỊ HỖ TRỢ CHI PHÍ MAI TÁNG (Mẫu số 01)", "BIÊN BẢN XÁC NHẬN VIỆC MAI TÁNG (Mẫu số 02)",
         "TRÍCH LỤC KHAI TỬ (Bản sao)"],
        (0, 1),
    ),
    "ho_tro_nguoi_cao_tuoi_bac_ninh": (
        ("ho-tro-nguoi-cao-tuoi-bac-ninh",),
        ["TỜ KHAI ĐỀ NGHỊ HƯỞNG TRỢ CẤP XÃ HỘI (Mẫu số 01)",
         "KẾT QUẢ KIỂM TRA THÔNG TIN CÔNG DÂN TRONG CƠ SỞ DỮ LIỆU QUỐC GIA VỀ DÂN CƯ",
         "CĂN CƯỚC CÔNG DÂN Số định danh cá nhân 001090000001"],
        (0, 1),
    ),
    "tiep_nhan_doi_tuong_bao_tro_xa_hoi_co_hoan_canh_dac_biet_kho_khan_vao_co_so_tro_giup_xa_hoi": (
        ("tiep-nhan-doi-tuong-bao-tro-xa-hoi-co-hoan-canh-dac-biet-kho-khan-vao-co-so-tro-giup-xa-hoi",),
        ["TỜ KHAI ĐỀ NGHỊ CHĂM SÓC, NUÔI DƯỠNG TẠI CƠ SỞ TRỢ GIÚP XÃ HỘI (Mẫu số 04)",
         "CĂN CƯỚC CÔNG DÂN Số định danh cá nhân 001090000001", "GIẤY KHAI SINH"],
        None,
    ),
    "ho_tro_chi_phi_hoa_tang_quang_ngai": (
        ("ho-tro-chi-phi-hoa-tang-quang-ngai",),
        ["TỜ KHAI ĐỀ NGHỊ HỖ TRỢ CHI PHÍ KHUYẾN KHÍCH SỬ DỤNG HÌNH THỨC HỎA TÁNG (Mẫu số 01)",
         "HỢP ĐỒNG DỊCH VỤ HỎA TÁNG", "TRÍCH LỤC KHAI TỬ (Bản sao)"],
        (0, 1),
    ),
    "tro_cap_xa_hoi_hang_thang": (
        ("tro-cap-xa-hoi-hang-thang",),
        ["TỜ KHAI ĐỀ NGHỊ TRỢ GIÚP XÃ HỘI (Mẫu số 1a)", "GIẤY XÁC NHẬN KHUYẾT TẬT", "GIẤY KHAI SINH"],
        (0, 1),
    ),
}

# Planner chỉ phân loại bằng LLM (không có luật dự phòng theo tiêu đề): thay hàm phân loại bằng bản giả — tên hàm,
# cụm chữ trên giấy → giá trị hàm trả cho giấy đó (đúng kiểu của planner).
LLM_GIA: dict[str, tuple[str, dict[str, object]]] = {
    "ho_tro_chi_phi_hoa_tang_quang_ngai": ("_classify_with_llm", {
        "TỜ KHAI": "to_khai_ca_nhan", "HỢP ĐỒNG": "hop_dong_hoa_tang", "TRÍCH LỤC": "trich_luc_khai_tu"}),
    "ho_tro_chi_phi_van_chuyen_nguoi_tu_vong_den_co_so_hoa_tang": ("_classify_with_llm", {
        "ĐƠN ĐỀ NGHỊ": ["don_de_nghi"], "HỢP ĐỒNG": ["hop_dong_hoa_tang"],
        "BIÊN BẢN GIAO NHẬN": ["bien_ban_giao_nhan_tro_cot"]}),
}


# --------------------------------------------------------------------------------------
# HÀM DÙNG CHUNG
# --------------------------------------------------------------------------------------
def modules(pipeline: str):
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


def _giay(titles: list[str]) -> list[list[str]]:
    """Chữ từng trang của từng giấy: trang đầu mang tiêu đề thật, trang sau là phần tiếp của cùng văn bản."""
    return [[f"CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM\nĐộc lập - Tự do - Hạnh phúc\n{t}\nHọ và tên: Nguyễn Văn A"]
            + ["Phần tiếp theo, người làm đơn ký và ghi rõ họ tên"] * (_PAGES[k] - 1)
            for k, t in enumerate(titles)]


def _mock(monkeypatch, pipeline: str, texts: dict[str, str], segments):
    """OCR giả: chữ nạp sẵn (giấy đã cắt) trước, rồi theo tên tệp. LLM phân loại giả trả rỗng → planner xếp dòng
    bằng luật theo tiêu đề (planner chỉ dùng LLM: hàm phân loại giả theo ``LLM_GIA``). Lượt chia giấy giả trả
    ``segments`` (hoặc ném lỗi)."""
    calls = {"chia_giay": 0}
    if pipeline in LLM_GIA:
        attr, theo_chu = LLM_GIA[pipeline]

        async def fake_classify(documents, *_, **__):
            out = {}
            for doc in documents:
                value = next((v for kw, v in theo_chu.items() if kw in str(doc.get("text") or "")), None)
                if value is not None:
                    out[int(doc["index"])] = value
            return out

        monkeypatch.setattr(modules(pipeline)[1], attr, fake_classify)

    async def fake_ocr(files, **_):
        return [{"name": f["name"], "type": f.get("type"), "provider": "tiengnoi",
                 "text": ocr_service.preset_text(f.get("dataUrl") or "") or texts.get(f["name"], "")} for f in files]

    async def fake_chia_giay(pages_by_file, system_prompt):
        calls["chia_giay"] += 1
        assert "theo TỪNG TRANG" in system_prompt
        if isinstance(segments, Exception):
            raise segments
        return segments

    async def fake_chat(messages, **_):
        return "{}"

    monkeypatch.setattr(ocr_service, "ocr_per_file", fake_ocr)
    monkeypatch.setattr(split_engine, "chia_giay", fake_chia_giay)
    monkeypatch.setattr(llm_client, "chat", fake_chat)
    return calls


def _row(item: dict) -> tuple:
    return (item.get("target"), item.get("componentIndex"), item.get("componentName"), item.get("slotIndex"),
            item.get("slotKey"), item.get("rowIndex"), item.get("rowKey"), item.get("maGiayTo"))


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


def kiem_khai_bao(key: str) -> None:
    assert registry.get_procedure(key)["supportsSplitDocuments"] is True
    handfree = next((p for p in handfree_registry.PROCEDURES if p["key"] == key), None)
    if handfree is not None:  # thủ tục đã lên trợ lý thì trợ lý cũng khai cờ
        assert handfree["supportsSplitDocuments"] is True
    # Registry trỏ vào bộ điều phối (attach/planner.py) hoặc attach/__init__ gọi bộ điều phối.
    assert registry.get_attach_pipeline(key).__module__.rsplit(".", 1)[-1] in ("planner", "attach")


async def kiem_dieu_phoi(monkeypatch, pipeline: str) -> None:
    dispatcher, khong_tach, tach = modules(pipeline)
    calls = []

    def fake(name):
        async def run(files, options, session):
            calls.append(name)
            return {}
        return run

    monkeypatch.setattr(tach, "plan", fake("tach"))
    monkeypatch.setattr(khong_tach, "plan", fake("khong_tach"))
    for options in ({"splitDocuments": True}, {"splitDocuments": True, "supportsSourceSegments": True}, {}, None,
                    {"splitDocuments": False}, {"splitDocuments": "true"},
                    {"splitDocuments": True, "supportsSourceSegments": False}):
        await dispatcher.plan([], options, None)
    assert calls == ["tach", "tach", "khong_tach", "khong_tach", "khong_tach", "khong_tach", "khong_tach"]


async def kiem_bat_tach(monkeypatch, pipeline: str, titles: list[str], khac_dong: tuple[int, int] | None,
                        rieng_options: dict | None = None) -> list:
    """Bật tách: mỗi giấy trong PDF gộp vào đúng dòng như khi tải riêng, không sót / trùng trang. Trả các mục.

    ``rieng_options``: options của lượt mốc "tải riêng từng giấy" (mặc định {} = không tách) — planner đọc
    ``splitDocuments`` để đổi cách xếp dòng (vd phân chia di sản "không gộp") thì mốc phải cùng chế độ."""
    dispatcher, _, _ = modules(pipeline)
    giay = _giay(titles)
    total = sum(len(g) for g in giay)

    # Mốc: chế độ không tách, mỗi giấy một tệp riêng.
    rieng_texts = {f"giay{k}.pdf": _paged(pages) for k, pages in enumerate(giay)}
    _mock(monkeypatch, pipeline, rieng_texts, AssertionError("không gọi chia giấy"))
    rieng = await dispatcher.plan([_pdf(f"giay{k}.pdf", len(p)) for k, p in enumerate(giay)], rieng_options or {}, None)
    expected = _rows_by_source(rieng["attachments"])

    # Chế độ tách: cả bộ quét chung một PDF.
    segments, start = [], 1
    for k, pages in enumerate(giay):
        segments.append({"fileIndex": 0, "pages": list(range(start, start + len(pages))), "docType": "giay_to",
                         "documentName": f"Giấy {k + 1}"})
        start += len(pages)
    calls = _mock(monkeypatch, pipeline, {"bo.pdf": _paged([t for g in giay for t in g])}, segments)
    res = await dispatcher.plan([_pdf("bo.pdf", total)], {"splitDocuments": True}, None)
    items = res["attachments"]

    assert calls["chia_giay"] == 1
    AttachmentPlanResp.model_validate({"attachments": items})
    assert items and all(item["fileIndex"] == 0 and item.get("sourceSegments") for item in items)
    got = _rows_by_source(items)
    start, phai_dinh = 0, []
    for k, giay_k in enumerate(giay):
        chosen = tuple(range(start, start + len(giay_k)))
        assert got.get((0, chosen), set()) == expected.get((k, None), set()), (pipeline, k, titles[k])
        if (k, None) in expected:
            phai_dinh.extend(chosen)
        start += len(giay_k)
    # Không sót trang của giấy nào có dòng; không trang nào nằm ở hai đoạn khác nhau.
    pages = [p for (_, chosen) in got for p in chosen]
    assert sorted(set(pages)) == sorted(phai_dinh) and len(pages) == len(set(pages))
    if khac_dong:
        a, b = khac_dong
        assert expected[(a, None)] != expected[(b, None)], "hai giấy này phải vào hai dòng khác nhau"
    assert res["extracted"]["attachmentMode"] == "split"
    return items


async def kiem_tat_tach(monkeypatch, pipeline: str, titles: list[str], options) -> None:
    dispatcher, _, _ = modules(pipeline)
    giay = _giay(titles)
    calls = _mock(monkeypatch, pipeline, {"bo.pdf": _paged([t for g in giay for t in g])},
                  AssertionError("không gọi chia giấy"))
    res = await dispatcher.plan([_pdf("bo.pdf", sum(len(g) for g in giay))], options, None)
    assert calls["chia_giay"] == 0
    assert res["attachments"] and all(i["fileIndex"] == 0 and not i.get("sourceSegments") for i in res["attachments"])
    assert (res.get("extracted") or {}).get("attachmentMode") != "split"


async def kiem_chia_loi(monkeypatch, pipeline: str, titles: list[str]) -> None:
    dispatcher, _, _ = modules(pipeline)
    giay = _giay(titles)
    texts = {"bo.pdf": _paged([t for g in giay for t in g])}
    files = [_pdf("bo.pdf", sum(len(g) for g in giay))]

    _mock(monkeypatch, pipeline, texts, AssertionError("không gọi chia giấy"))
    khong = await dispatcher.plan(files, {}, None)
    calls = _mock(monkeypatch, pipeline, texts, RuntimeError("LLM sập"))
    res = await dispatcher.plan(files, {"splitDocuments": True}, None)

    assert calls["chia_giay"] == 1
    assert res["errors"][0] == "attachment_agent (tách): LLM sập — đính nguyên tệp."
    assert not any(i.get("sourceSegments") for i in res["attachments"])
    assert _rows_by_source(res["attachments"]) == _rows_by_source(khong["attachments"])


# --------------------------------------------------------------------------------------
# TEST
# --------------------------------------------------------------------------------------
_PIPELINES = sorted(CASES)
_KEYS = [key for p in _PIPELINES for key in CASES[p][0]]


@pytest.mark.parametrize("key", _KEYS)
def test_khai_co_tach_o_ca_loi_va_tro_ly(key):
    kiem_khai_bao(key)


@pytest.mark.parametrize("pipeline", _PIPELINES)
def test_prompt_chia_trang_rieng_tung_thu_tuc(pipeline):
    _, _, tach = modules(pipeline)
    assert "theo TỪNG TRANG" in tach.SYSTEM_PROMPT and "hồ sơ" in tach.SYSTEM_PROMPT


@pytest.mark.asyncio
@pytest.mark.parametrize("pipeline", _PIPELINES)
async def test_dieu_phoi_chi_tach_khi_bat_va_client_cat_duoc_trang(monkeypatch, pipeline):
    await kiem_dieu_phoi(monkeypatch, pipeline)


@pytest.mark.asyncio
@pytest.mark.parametrize("pipeline", _PIPELINES)
async def test_bat_tach_moi_giay_vao_dung_dong_nhu_tai_rieng_khong_sot_trang(monkeypatch, pipeline):
    _, titles, khac_dong = CASES[pipeline]
    await kiem_bat_tach(monkeypatch, pipeline, titles, khac_dong)


@pytest.mark.asyncio
@pytest.mark.parametrize("pipeline", _PIPELINES)
@pytest.mark.parametrize("options", [{}, None, {"splitDocuments": False}])
async def test_tat_tach_dinh_nguyen_tep(monkeypatch, pipeline, options):
    await kiem_tat_tach(monkeypatch, pipeline, CASES[pipeline][1], options)


@pytest.mark.asyncio
@pytest.mark.parametrize("pipeline", _PIPELINES)
async def test_chia_giay_loi_quay_ve_khong_tach(monkeypatch, pipeline):
    await kiem_chia_loi(monkeypatch, pipeline, CASES[pipeline][1])


@pytest.mark.asyncio
async def test_mai_tang_mot_dong_moi_giay_mot_tai_lieu_rieng(monkeypatch):
    """1.116910 chỉ có MỘT dòng Tờ khai: bật tách thì trích lục khai tử / quyết định thôi hưởng vẫn vào dòng đó nhưng
    là tài liệu riêng mang tên loại giấy, không còn cả tệp gộp mang tên tờ khai."""
    pipeline = "ho_tro_mai_tang"
    items = await kiem_bat_tach(monkeypatch, pipeline, CASES[pipeline][1], None)
    assert len(items) == 3 and len({i["slotKey"] for i in items}) == 1
    assert [i["documentName"] for i in items] == [
        "Tờ khai đề nghị hỗ trợ chi phí mai táng", "Giấy chứng tử, trích lục khai tử", "Quyết định thôi hưởng trợ cấp"]


@pytest.mark.asyncio
async def test_doi_cap_lai_khuyet_tat_giay_chua_ro_loai_mang_ten_giay(monkeypatch):
    """1.001653: giấy LLM chưa nhận ra loại, planner không tách gọi theo tên tệp cắt ("bo_trang_3") →
    bật tách thì mang tên giấy của bước chia trang."""
    pipeline = "doi_cap_lai_giay_xac_nhan_khuyet_tat"
    items = await kiem_bat_tach(monkeypatch, pipeline, CASES[pipeline][1], None)
    assert [i["documentName"] for i in items] == ["Giấy 1", "Giấy 2", "Giấy 3"]


def test_doi_cap_lai_khuyet_tat_don_va_gxn_cu_giu_ten():
    from app.pipelines.doi_cap_lai_giay_xac_nhan_khuyet_tat.attach.dinh_kem_tach.planner import dat_ten_giay_da_cat

    def muc(name, page):
        return {"fileName": "bo.pdf", "documentName": name, "sourceSegments": [{"fileIndex": 0, "pageIndexes": [page]}]}

    result = {
        "attachments": [muc("Đơn đề nghị đổi, cấp lại xác nhận khuyết tật", 0),
                        muc("Giấy xác nhận khuyết tật cũ", 1), muc("bo trang 3", 2)],
        "extracted": {"tachGiayTo": [{"fileName": "bo.pdf", "name": n, "pages": [p]} for p, n in
                                     enumerate(("ĐƠN ĐỀ NGHỊ", "GIẤY XÁC NHẬN KHUYẾT TẬT", "GIẤY RA VIỆN"), start=1)]},
    }
    assert [i["documentName"] for i in dat_ten_giay_da_cat(result)["attachments"]] == [
        "Đơn đề nghị đổi, cấp lại xác nhận khuyết tật", "Giấy xác nhận khuyết tật cũ", "Giấy ra viện"]


@pytest.mark.asyncio
async def test_tiep_nhan_khan_cap_to_khai_va_bien_ban_moi_giay_mot_dong(monkeypatch):
    """1.116908: tệp scan chung Tờ khai + Biên bản — không tách thì tệp vào cả hai dòng; bật tách thì Tờ khai chỉ vào
    dòng 1, Biên bản chỉ vào dòng 2, CCCD không có dòng riêng → kèm theo dòng Tờ khai (không bỏ sót)."""
    pipeline = "tiep_nhan_doi_tuong_can_bao_ve_khan_cap_vao_co_so_tro_giup_xa_hoi"
    items = await kiem_bat_tach(monkeypatch, pipeline, CASES[pipeline][1], (0, 1))
    theo_trang = {tuple(i["sourceSegments"][0]["pageIndexes"]): i for i in items}
    assert set(theo_trang) == {(0, 1), (2,), (3,)}
    assert theo_trang[(0, 1)]["componentName"] != theo_trang[(2,)]["componentName"]
    assert theo_trang[(3,)]["componentName"] == theo_trang[(0, 1)]["componentName"]
