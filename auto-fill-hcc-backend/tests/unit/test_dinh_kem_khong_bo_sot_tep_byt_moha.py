"""Đính kèm không bỏ sót tệp (thủ tục Bộ Y tế / MOHA): giấy chưa rõ loại và CCCD không có dòng riêng vẫn ra một mục ở
dòng cố định (thường là dòng Đơn / Tờ khai), giữ tên tệp gốc + một cảnh báo liệt kê các tệp đã đính chung."""

import asyncio
import json

from app.pipelines.cap_chung_chi_hanh_nghe_duoc.attach.dinh_kem_khong_tach import planner as cchn_duoc
from app.pipelines.cap_lai_dieu_chinh_gcn_du_dieu_kien_kinh_doanh_duoc_so_y_te.attach import planner as gcn_duoc_attach
from app.pipelines.cap_lai_dieu_chinh_gcn_du_dieu_kien_kinh_doanh_duoc_so_y_te.attach.dinh_kem_tach import planner as gcn_duoc
from app.pipelines.cap_lai_to_quoc_ghi_cong.attach.dinh_kem_khong_tach import planner as tqgc
from app.pipelines.cap_moi_giay_phep_hoat_dong_kham_benh_chua_benh.attach.dinh_kem_khong_tach import planner as kcb
from app.pipelines.cong_bo_du_dk_tiem_chung.attach.dinh_kem_khong_tach import planner as tiem_chung
from app.pipelines.dieu_chinh_giay_phep_hanh_nghe_chuyen_tiep.attach import planner as gphn
from app.pipelines.giai_quyet_che_do_khang_chien.attach.dinh_kem_khong_tach import planner as khang_chien
from app.pipelines.khuyet_tat.attach.dinh_kem_khong_tach import planner as khuyet_tat
from app.pipelines.sua_doi_thong_tin_ho_so_nguoi_co_cong.attach.dinh_kem_khong_tach import planner as sua_doi
from app.pipelines.tro_cap_tho_cung_liet_si.attach import planner as tho_cung
from app.pipelines.uu_dai_ncc_tu_tran.attach import planner as tu_tran
from app.process.schemas import FileItem
from app.services import ocr
from app.services.llm import client as llm_client

_LA = "Noi dung giay to khong khop mau nao trong bang thanh phan ho so cua thu tuc nay"
_CCCD = "CĂN CƯỚC CÔNG DÂN Citizen Identity Card số 001000000001 họ và tên NGUYEN VAN A"


def _files(*names):
    return [{"name": n, "type": "application/pdf", "dataUrl": ""} for n in names]


def _ocr(**texts):
    return [{"name": f"{k}.pdf", "text": v} for k, v in texts.items()]


def _by_file(items):
    return {i["fileName"]: i for i in items}


def test_cchn_duoc_tep_la_va_cccd_vao_dong_don():
    items, warnings, classified = cchn_duoc.build_plan_items(
        _files("la.pdf", "cccd.pdf"), _ocr(la=_LA, cccd=_CCCD), {0: "other", 1: "cccd"})
    by = _by_file(items)
    assert by["la.pdf"]["componentName"] == by["cccd.pdf"]["componentName"] == "Đơn đề nghị cấp Chứng chỉ hành nghề dược"
    assert by["la.pdf"]["documentName"] == "la" and by["la.pdf"]["detectedType"] == "other"
    assert classified[0]["routedTo"] == "don_de_nghi"
    assert len(warnings) == 1 and "la.pdf" in warnings[0]


def _gcn_plan(segments, texts):
    files = [{"name": f"f{i}.pdf"} for i in range(len(texts))]
    meta = {i: {"pageCount": 1, "pageBoundariesAvailable": False} for i in range(len(texts))}
    return gcn_duoc.build_plan_items(files, segments, meta, {i: {} for i in range(len(texts))}, dict(enumerate(texts)))


def _seg(i, t):
    return {"fileIndex": i, "pageFrom": 1, "pageTo": 1, "type": t, "documentName": ""}


def test_gcn_duoc_tep_la_va_cccd_vao_dong_don_cap_lai():
    items, classified, warnings = _gcn_plan([_seg(0, "other"), _seg(1, "cccd")], [_LA, _CCCD])
    assert [(i["fileName"], i["componentIndex"], i["detectedType"], i["documentName"]) for i in items] == [
        ("f0.pdf", 1, "other", "f0"), ("f1.pdf", 1, "cccd", "Căn cước công dân")]
    assert all(i["target"] == "attp-row" and "sourceSegments" not in i for i in items)
    assert [c["routedTo"] for c in classified] == ["don_cap_lai"] * 2
    assert any("f0.pdf, f1.pdf" in w for w in warnings)


def test_gcn_duoc_ho_so_dieu_chinh_thi_vao_dong_don_dieu_chinh():
    items, _, _ = _gcn_plan([_seg(0, "don_dieu_chinh"), _seg(1, "other")], ["Đơn đề nghị điều chỉnh", _LA])
    assert [(i["fileName"], i["componentIndex"]) for i in items] == [("f0.pdf", 3), ("f1.pdf", 3)]


def test_kcb_cccd_vao_dong_giay_to_chung_minh():
    items, warnings, classified = kcb.build_plan_items(_files("la.pdf", "cccd.pdf"), {0: ["other"], 1: ["cccd"]})
    assert [(i["fileName"], i["componentIndex"], i["detectedType"], i["documentName"]) for i in items] == [
        ("la.pdf", 5, "other", "la"), ("cccd.pdf", 5, "cccd", "Căn cước công dân")]
    assert [c.get("routedTo") for c in classified] == ["giay_to_chung_minh"] * 2
    assert len(warnings) == 1 and "la.pdf, cccd.pdf" in warnings[0]


def test_gphn_chuyen_tiep_cccd_vao_dong_don():
    items, warnings, _ = gphn.build_plan_items(_files("la.pdf", "cccd.pdf"), {0: "other", 1: "cccd"})
    assert [(i["fileName"], i["componentIndex"], i["detectedType"], i["documentName"]) for i in items] == [
        ("la.pdf", 1, "other", "la"), ("cccd.pdf", 1, "cccd", "Căn cước công dân")]
    assert len(warnings) == 1 and "la.pdf, cccd.pdf" in warnings[0]


def test_tiem_chung_tep_la_va_cccd_vao_dong_duy_nhat():
    items, warnings, classified = tiem_chung.build_plan_items(
        _files("tb.pdf", "la.pdf", "cccd.pdf"), _ocr(tb="", la=_LA, cccd=_CCCD),
        {0: "thong_bao", 1: "other", 2: "cccd"})
    assert [(i["fileName"], i["componentIndex"], i["detectedType"]) for i in items] == [
        ("tb.pdf", 1, "thong_bao"), ("la.pdf", 1, "other"), ("cccd.pdf", 1, "cccd")]
    assert [c.get("routedTo") for c in classified[1:]] == ["thong_bao"] * 2
    assert any("la.pdf, cccd.pdf" in w for w in warnings)


def test_tiem_chung_ten_theo_tieu_de_llm_va_khu_trung():
    items, _, _ = tiem_chung.build_plan_items(
        _files("tb.pdf", "tb2.pdf", "scan_1.pdf", "scan_2.pdf", "IMG_3.jpg"), [],
        {0: "thong_bao", 1: "thong_bao", 2: "other", 3: "other", 4: "other"},
        {2: "Giấy ủy quyền", 3: "Giấy ủy quyền", 4: "Quyết định (bản sao).pdf"})
    assert [i["documentName"] for i in items] == [
        "Thông báo cơ sở đủ điều kiện tiêm chủng", "Thông báo cơ sở đủ điều kiện tiêm chủng 2",
        "Giấy ủy quyền", "Giấy ủy quyền 2", "Quyết định bản sao"]


async def test_tiem_chung_llm_tra_ten_giay(monkeypatch):
    async def fake_chat(messages, **kwargs):
        return '{"documents":[{"index":1,"docType":"other","tenGiay":"Giấy ủy quyền"},{"index":0,"docType":"thong_bao"}]}'

    monkeypatch.setattr(llm_client, "chat", fake_chat)
    titles: dict[int, str] = {}
    types = await tiem_chung._classify_with_llm([{"index": 0, "text": "x"}, {"index": 1, "text": "y"}], titles)
    assert types == {0: "thong_bao", 1: "other"} and titles == {1: "Giấy ủy quyền"}


def test_khuyet_tat_tep_la_vao_o_don_cccd_vao_dong_1():
    items, warnings, classified = khuyet_tat.build_plan_items(_files("la.pdf", "cccd.pdf"), _ocr(la=_LA, cccd=_CCCD), {})
    assert [(i["fileName"], i["slotKey"], i["slotIndex"], i["detectedType"], i["documentName"]) for i in items] == [
        ("la.pdf", "disability_application_form", 3, "other", "la"),
        ("cccd.pdf", "disability_related_docs", 0, "cccd", "Căn cước công dân")]
    assert all(i["target"] == "fixed-slot" for i in items)
    assert [c["routedTo"] for c in classified] == ["disability_application_form", "disability_related_docs"]
    assert len(warnings) == 1 and "la.pdf" in warnings[0] and "cccd.pdf" not in warnings[0]


def test_tqgc_tep_la_vao_o_don_cccd_vao_giay_to_khac():
    items, warnings, _ = tqgc.build_plan_items(_files("la.pdf", "cccd.pdf"), _ocr(la=_LA, cccd=_CCCD), {0: "other"})
    by = _by_file(items)
    assert by["la.pdf"]["target"] == "fixed-slot" and by["la.pdf"]["slotKey"] == "don_de_nghi_mau16"
    assert by["la.pdf"]["slotIndex"] == 1  # cổng: dòng 1 Bằng cũ, dòng 2 Đơn Mẫu 16
    assert by["cccd.pdf"]["target"] == "new"
    assert by["la.pdf"]["documentName"] == "la" and by["la.pdf"]["detectedType"] == "other"
    assert len(warnings) == 1 and "la.pdf" in warnings[0]


def test_tqgc_don_va_bang_cu_dung_dong_theo_cong():
    """req_495c5769d53a: cổng hiện dòng 1 Bằng cũ, dòng 2 Đơn Mẫu 16; trước đây slotIndex ngược + không có
    slotKeywords nên extension đính Đơn vào dòng Bằng cũ và ngược lại."""
    from app.pipelines._shared import fold

    don = ("Mẫu số 16\nĐƠN ĐỀ NGHỊ\nCấp đổi/cấp lại Bằng “Tổ quốc ghi công”\n1. Thông tin người đề nghị\n"
           "2. Thông tin về liệt sĩ")
    bang = "TỔ QUỐC GHI CÔNG\nLiệt sĩ Trịnh Phú Điền\nSố bằng 221"
    items, _, _ = tqgc.build_plan_items(_files("bang.pdf", "don.pdf"), _ocr(bang=bang, don=don), {})
    by = _by_file(items)
    assert (by["bang.pdf"]["slotKey"], by["bang.pdf"]["slotIndex"]) == ("bang_tqgc_cu", 0)
    assert (by["don.pdf"]["slotKey"], by["don.pdf"]["slotIndex"]) == ("don_de_nghi_mau16", 1)
    # Tên dòng thật của cổng (attachmentContext của req) — mỗi ô chỉ khớp đúng dòng của mình.
    rows = [fold("- Bằng “Tổ quốc ghi công” cũ nếu còn."),
            fold("Đơn đề nghị theo Mẫu số 16 Phụ lục I Nghị định số 131/2021/NĐ-CP.")]
    for item in (by["bang.pdf"], by["don.pdf"]):
        hits = [i for i, row in enumerate(rows) if any(kw in row for kw in item["slotKeywords"])]
        assert hits == [item["slotIndex"]]


# Đơn Mẫu 16 như OCR thật của req_ac33a59ce268 (tên người bịa) và chữ ảo OCR đọc trên tấm bằng trang trí.
_TQGC_DON = ("Mẫu số 16\nĐƠN ĐỀ NGHỊ\nCấp lại Bằng “Tổ quốc ghi công”\nKính gửi: Sở Nội vụ tỉnh Quảng Trị.\n"
             "1. Thông tin người đề nghị\nHọ và tên: NGUYỄN VĂN A\n2. Thông tin về liệt sĩ\nHọ và tên: NGUYỄN VĂN B")
_TQGC_BANG_OCR_AO = "Trưởng phòng\nNội dung:\nSố: 5002 cấp ngày 11 tháng 11 năm 1986\n" + (
    "Chủ tịch\nCục trưởng Cục Cảnh sát Quản lý hành chính về trật tự xã hội\n" * 40)


def test_tqgc_da_co_don_thi_giay_chua_ro_loai_vao_dong_bang_cu():
    """req_ac33a59ce268: OCR tấm Bằng TQGC ra chữ ảo lặp → LLM trả other → trước đây đính vào dòng 2 Đơn Mẫu 16.
    Hồ sơ đã có Đơn mà chưa có Bằng cũ thì giấy chưa rõ loại vào dòng 1 Bằng cũ."""
    items, warnings, classified = tqgc.build_plan_items(
        _files("don.pdf", "bang.pdf"), _ocr(don=_TQGC_DON, bang=_TQGC_BANG_OCR_AO), {1: "other"})
    by = _by_file(items)
    assert (by["don.pdf"]["slotKey"], by["don.pdf"]["slotIndex"]) == ("don_de_nghi_mau16", 1)
    assert (by["bang.pdf"]["slotKey"], by["bang.pdf"]["slotIndex"]) == ("bang_tqgc_cu", 0)
    assert by["bang.pdf"]["slotKeywords"] == ["cu neu con"]
    assert by["bang.pdf"]["documentName"] == "bang" and by["bang.pdf"]["detectedType"] == "other"
    assert classified[1]["routedTo"] == "bang_tqgc_cu"
    assert len(warnings) == 1 and "bang.pdf" in warnings[0] and "cũ nếu còn" in warnings[0]


def test_tqgc_da_co_ca_don_va_bang_cu_thi_giay_chua_ro_loai_van_vao_dong_don():
    bang = "TỔ QUỐC GHI CÔNG\nLiệt sĩ Nguyễn Văn B\nSố bằng 221"
    items, warnings, _ = tqgc.build_plan_items(
        _files("don.pdf", "bang.pdf", "la.pdf"), _ocr(don=_TQGC_DON, bang=bang, la=_LA), {2: "other"})
    by = _by_file(items)
    assert by["bang.pdf"]["slotKey"] == "bang_tqgc_cu"
    assert (by["la.pdf"]["slotKey"], by["la.pdf"]["slotIndex"]) == ("don_de_nghi_mau16", 1)
    assert len(warnings) == 1 and "la.pdf" in warnings[0] and "Mẫu số 16" in warnings[0]


def test_tqgc_bat_tach_bang_ocr_ao_vao_dong_bang_cu(monkeypatch):
    """Chạy đúng đường của req (Auto Fill bật "Tách giấy tờ"): bước chia trang gọi trang bằng là trang trắng, LLM phân
    loại trả other → Bằng vẫn vào dòng 1 Bằng cũ, Đơn vào dòng 2; mỗi tệp đính nguyên tệp."""
    import base64

    import fitz

    from app.pipelines.cap_lai_to_quoc_ghi_cong.attach import planner as tqgc_attach

    def pdf(name, width):
        with fitz.open() as doc:
            doc.new_page(width=width)
            data = base64.b64encode(doc.tobytes()).decode()
        return FileItem(name=name, type="application/pdf", dataUrl=f"data:application/pdf;base64,{data}",
                        role="doc")

    files = [pdf("cấp lại bằng TQGC_0001.pdf", 595), pdf("Bằng TQGC.pdf", 842)]
    assert files[0].dataUrl != files[1].dataUrl
    texts = {files[0].dataUrl: _TQGC_DON, files[1].dataUrl: _TQGC_BANG_OCR_AO}

    async def fake_ocr(items, **_):
        return [{"name": f["name"], "type": f.get("type"), "provider": "tiengnoi",
                 "text": ocr.preset_text(f.get("dataUrl") or "") or texts[f["dataUrl"]]} for f in items]

    async def fake_chat(messages, **_):
        if "theo TỪNG TRANG" in messages[0]["content"]:
            return json.dumps({"tep": [], "documents": [
                {"fileIndex": 0, "pages": [1], "docType": "giay_to",
                 "documentName": "ĐƠN ĐỀ NGHỊ Cấp lại Bằng “Tổ quốc ghi công”"},
                {"fileIndex": 1, "pages": [1], "docType": "blank_page"}]}, ensure_ascii=False)
        return '{"documents":[{"index":1,"docType":"other","title":"Tài liệu không xác định"}]}'

    monkeypatch.setattr(ocr, "ocr_per_file", fake_ocr)
    monkeypatch.setattr(llm_client, "chat", fake_chat)
    result = asyncio.run(tqgc_attach.plan(files, {"splitDocuments": True}, None))
    assert result["extracted"]["attachmentMode"] == "split"
    rows = [(i["fileIndex"], i["slotKey"], i["slotIndex"], "sourceSegments" in i) for i in result["attachments"]]
    assert rows == [(0, "don_de_nghi_mau16", 1, False), (1, "bang_tqgc_cu", 0, False)]


def test_sua_doi_giay_nguon_khac_va_tep_la_vao_o_don():
    items, warnings, classified = sua_doi.build_plan_items(
        _files("la.pdf", "bk.pdf", "cccd.pdf"), _ocr(la=_LA, bk="", cccd=_CCCD), {0: "other", 1: "ban_khai"})
    assert [(i["fileName"], i["slotKey"], i["detectedType"]) for i in items] == [
        ("la.pdf", "don_mau_26", "other"), ("bk.pdf", "don_mau_26", "ban_khai"), ("cccd.pdf", "cccd", "CCCD/CMND")]
    assert [c.get("routedTo") for c in classified] == ["don_mau_26", "don_mau_26", None]
    assert len(warnings) == 1 and "la.pdf, bk.pdf" in warnings[0]


def test_khang_chien_cccd_bhxh_va_tep_la_vao_o_ban_khai():
    items, warnings, _ = khang_chien.build_plan_items(
        _files("la.pdf", "cccd.pdf", "bhxh.pdf"), _ocr(la=_LA, cccd=_CCCD, bhxh=""),
        {0: "other", 1: "cccd", 2: "so_bhxh"})
    assert [(i["fileName"], i["slotKey"], i["detectedType"], i["documentName"]) for i in items] == [
        ("la.pdf", "ban_khai", "other", "la"), ("cccd.pdf", "ban_khai", "cccd", "Căn cước công dân"),
        ("bhxh.pdf", "ban_khai", "so_bhxh", "Sổ bảo hiểm xã hội")]
    assert len(warnings) == 1 and "la.pdf, cccd.pdf, bhxh.pdf" in warnings[0]


_BLANK_2 = "\n".join(f"───── Trang {n + 1}/2 ─────\n(1)" for n in range(2))


def test_tho_cung_tach_tep_toan_trang_trang_dinh_nguyen_vao_o_don():
    items, warnings, classified = tho_cung.build_plan_items(
        [{"name": "trang.pdf"}], [{"name": "trang.pdf", "text": _BLANK_2}], {}, {0: ["other", "other"]})
    assert [(i["slotKey"], i["fileName"]) for i in items] == [("don_de_nghi", "trang.pdf")]
    assert "sourceSegments" not in items[0] and classified[0]["routedTo"] == "don_de_nghi"
    assert "nguyên tệp" in warnings[0]


def test_tho_cung_tep_la_va_cccd_vao_o_don():
    items, _, _ = tho_cung.build_plan_items(_files("la.pdf", "cccd.pdf"), _ocr(la=_LA, cccd=_CCCD), {0: "other"})
    assert [(i["fileName"], i["slotKey"]) for i in items] == [("la.pdf", "don_de_nghi"), ("cccd.pdf", "don_de_nghi")]


def test_tu_tran_tach_tep_toan_trang_trang_dinh_nguyen_vao_o_ban_khai():
    items, warnings, classified = tu_tran.build_plan_items(
        [{"name": "trang.pdf"}], [{"name": "trang.pdf", "text": _BLANK_2}], {}, {0: ["other", "other"]})
    assert [(i["slotKey"], i["fileName"]) for i in items] == [("ban_khai", "trang.pdf")]
    assert "sourceSegments" not in items[0] and classified[0]["routedTo"] == "ban_khai"
    assert "nguyên tệp" in warnings[0]


def test_tu_tran_tep_la_va_cccd_vao_o_ban_khai():
    items, _, _ = tu_tran.build_plan_items(_files("la.pdf", "cccd.pdf"), _ocr(la=_LA, cccd=_CCCD), {0: "other"})
    assert [(i["fileName"], i["slotKey"]) for i in items] == [("la.pdf", "ban_khai"), ("cccd.pdf", "ban_khai")]

# ── GCN đủ ĐKKD dược: hai chế độ đính kèm theo cài đặt "Tách giấy tờ" (gọi qua bộ điều phối) ──

_DUOC_PAGES = [
    "ĐƠN ĐỀ NGHỊ ĐIỀU CHỈNH GIẤY CHỨNG NHẬN ĐỦ ĐIỀU KIỆN KINH DOANH DƯỢC Kính gửi: Sở Y tế. Nội dung xin điều chỉnh",
    "GIẤY CHỨNG NHẬN ĐĂNG KÝ HỘ KINH DOANH Tên hộ kinh doanh: NHÀ THUỐC MINH AN",
    "CHỨNG CHỈ HÀNH NGHỀ DƯỢC Số: 000001/CCHN-D-SYT Họ và tên: NGUYEN VAN A",
    _CCCD,
]
_DUOC_GOP = "\n".join(f"───── Trang {i + 1}/{len(_DUOC_PAGES)} ─────\n{t}" for i, t in enumerate(_DUOC_PAGES))


def _duoc_patch(monkeypatch, texts, segments=None, doc_types=None, split_raises=False):
    """OCR theo tên tệp; LLM trả `segments` cho lượt chia giấy, `doc_types` cho lượt phân loại không tách."""
    calls = []

    async def fake_ocr(files, **_):
        return [{"name": f["name"], "text": texts.get(f["name"], "")} for f in files]

    async def fake_chat(messages, **_):
        system = messages[0]["content"]
        mode = "tach" if "PHÂN ĐOẠN" in system else "khong_tach"
        calls.append(mode)
        if mode == "tach":
            if split_raises:
                raise RuntimeError("llm chia giấy hỏng")
            return json.dumps({"documents": segments or []})
        return json.dumps({"documents": [{"index": i, "docTypes": t} for i, t in (doc_types or {}).items()]})

    monkeypatch.setattr(ocr, "ocr_per_file", fake_ocr)
    monkeypatch.setattr(llm_client, "chat", fake_chat)
    return calls


def _duoc_files(*names):
    return [FileItem(name=n, type="image/jpeg" if n.endswith(".jpg") else "application/pdf", dataUrl="", role="")
            for n in names]


def test_gcn_duoc_bat_tach_pdf_gop_tach_dung_dong_khong_sot_trang(monkeypatch):
    calls = _duoc_patch(monkeypatch, {"hoso.pdf": _DUOC_GOP}, segments=[
        {"fileIndex": 0, "pageFrom": 1, "pageTo": 1, "type": "don_dieu_chinh"},
        {"fileIndex": 0, "pageFrom": 2, "pageTo": 2, "type": "giay_to_phap_ly"},
        {"fileIndex": 0, "pageFrom": 3, "pageTo": 3, "type": "cchn_duoc"},
        # trang 4 (CCCD) LLM bỏ sót → hậu xử lý bù đoạn, rule OCR nhận CCCD → dòng Đơn điều chỉnh.
    ])
    res = asyncio.run(gcn_duoc_attach.plan(_duoc_files("hoso.pdf"), {"splitDocuments": True}))
    got = [(i["componentIndex"], i["detectedType"], i["sourceSegments"][0]["pageIndexes"]) for i in res["attachments"]]
    assert got == [(3, "don_dieu_chinh", [0]), (5, "giay_to_phap_ly", [1]), (4, "cchn_duoc", [2]), (3, "cccd", [3])]
    pages = sorted(p for i in res["attachments"] for s in i["sourceSegments"] for p in s["pageIndexes"])
    assert pages == [0, 1, 2, 3]
    assert all(i["target"] == "attp-row" and i["loaiBan"] == "Bản chính" for i in res["attachments"])
    assert calls == ["tach"]


def test_gcn_duoc_tat_tach_moi_tep_mot_muc_dung_dong_giay_chinh(monkeypatch):
    texts = {"don.pdf": "ĐƠN ĐỀ NGHỊ CẤP LẠI GIẤY CHỨNG NHẬN ĐỦ ĐIỀU KIỆN KINH DOANH DƯỢC",
             "gop.pdf": _DUOC_GOP, "cccd.jpg": _CCCD, "la.pdf": _LA}
    doc_types = {0: ["don_cap_lai"], 1: ["giay_to_phap_ly", "cchn_duoc", "cccd"], 2: ["cccd"]}  # la.pdf LLM bỏ sót
    for options in ({}, None, {"splitDocuments": False}, {"splitDocuments": "true"}):
        calls = _duoc_patch(monkeypatch, texts, doc_types=doc_types)
        res = asyncio.run(gcn_duoc_attach.plan(_duoc_files("don.pdf", "gop.pdf", "cccd.jpg", "la.pdf"), options))
        items = res["attachments"]
        assert sorted(i["fileIndex"] for i in items) == [0, 1, 2, 3]
        assert all("sourceSegments" not in i and i["target"] == "attp-row" and i["loaiBan"] == "Bản chính"
                   and i["needsAddComponent"] is False for i in items)
        by = _by_file(items)
        assert {n: by[n]["componentIndex"] for n in by} == {"don.pdf": 1, "gop.pdf": 4, "cccd.jpg": 1, "la.pdf": 1}
        assert by["don.pdf"]["componentName"] == "Đơn đề nghị cấp lại Giấy chứng nhận đủ điều kiện kinh doanh dược"
        assert by["gop.pdf"]["detectedType"] == "cchn_duoc"
        assert by["gop.pdf"]["documentName"] == "gop" and by["la.pdf"]["documentName"] == "la"
        assert any("gop.pdf" in e and "dòng 5" in e for e in res["errors"])
        assert any("cccd.jpg, la.pdf" in e for e in res["errors"])
        assert calls == ["khong_tach"]


def test_gcn_duoc_tach_loi_quay_ve_dinh_nguyen_tep(monkeypatch):
    calls = _duoc_patch(monkeypatch, {"hoso.pdf": _DUOC_GOP}, split_raises=True,
                        doc_types={0: ["giay_to_phap_ly", "don_dieu_chinh", "cchn_duoc"]})
    res = asyncio.run(gcn_duoc_attach.plan(_duoc_files("hoso.pdf"), {"splitDocuments": True}))
    assert [(i["fileName"], i["componentIndex"], i["detectedType"]) for i in res["attachments"]] == [
        ("hoso.pdf", 3, "don_dieu_chinh")]
    assert "sourceSegments" not in res["attachments"][0]
    assert any("(tách)" in e for e in res["errors"])
    assert calls == ["tach", "khong_tach"]


def test_gphn_dieu_chinh_che_do_tach_moi_giay_mot_tep():
    from app.pipelines.dieu_chinh_giay_phep_hanh_nghe_chuyen_tiep.attach import planner as dc

    files = [{"name": "ho_so_gop.pdf", "type": "application/pdf"}]
    rows = [("don_de_nghi", True, "Đơn đề nghị"), ("don_de_nghi", False, None), ("gphn", True, "Chứng chỉ hành nghề"),
            ("chung_chi_dao_tao", True, "Chứng chỉ đào tạo liên tục"), ("chung_chi_dao_tao", True, None),
            ("other", False, None), ("cccd", True, None)]
    pages = ["a", "b", "c", "d", "e", "", "f"]
    docs = dc._parse_docs([{"trang": n + 1, "docType": t, "giayMoi": new, "tenGiay": name}
                           for n, (t, new, name) in enumerate(rows)], len(pages))
    items, warnings, classified = dc.build_plan_items(files, {}, {0: docs}, pages and {0: pages})

    got = [(i["componentIndex"], i["documentName"], i["sourceSegments"][0]["pageIndexes"]) for i in items]
    assert got == [
        (1, "Đơn đề nghị", [0, 1]),
        (1, "Bản sao Căn cước công dân", [6]),
        (3, "Chứng chỉ hành nghề", [2]),
        (4, "Chứng chỉ đào tạo liên tục", [3]),
        (4, "Bản sao chứng chỉ đào tạo", [4, 5]),
    ], "hai chứng chỉ đào tạo là hai tệp; trang trắng other nối vào giấy liền trước; CCCD về dòng Đơn"
    assert classified[0]["source"] == "llm-pages"
    assert len(warnings) == 1


def test_khuyet_tat_bien_ban_gdyk_moi_vao_dong_giay_to_lien_quan():
    """Dòng 2 "kết luận Hội đồng GĐYK" chỉ dành cho kết luận trước 01/6/2012: prompt phân theo ngày, luật dự phòng
    (không đọc được ngày) xếp về dòng 1."""
    from app.pipelines.khuyet_tat.attach.dinh_kem_khong_tach import planner as kt

    text = "HỘI ĐỒNG GIÁM ĐỊNH Y KHOA BIÊN BẢN GIÁM ĐỊNH Y KHOA khả năng tự phục vụ"
    items, _, _ = kt.build_plan_items([{"name": "gdyk.pdf"}], [{"name": "gdyk.pdf", "text": text}], {})
    assert items[0]["slotIndex"] == 0
    assert "01/6/2012" in kt.prompt.SYSTEM_PROMPT


# --- Công bố cơ sở đủ điều kiện tiêm chủng (2.000655): bước điền thông tin ---
from app.pipelines.cong_bo_du_dk_tiem_chung.process import mapper as tiem_chung_mapper  # noqa: E402

_TC_OCR = [{"name": "tb.pdf", "text": (
    "THÔNG BÁO\nCơ sở đủ điều kiện tiêm chủng\n- Tên cơ sở thông báo: Trạm Y tế xã Mẫu.\n"
    "- Người đứng đầu cơ sở: Trần Thị Mẫu – Giám đốc Trạm Y tế xã.\n- Điện thoại liên hệ: 0900000001"
)}]


def _tc_facts(**extra):
    base = {
        "CoSo_Ten": "Trạm Y tế xã Mẫu",
        "CoSo_DiaChi": {"quocGia": "Việt Nam", "tinh": "Lai Châu", "xa": "Mường Tè", "diaChi": "Bản Một"},
        "CoSo_NguoiDungDau": "Trần Thị Mẫu",
        "CoSo_DienThoai": "0900000001",
        "CoSo_Email": "tram@example.com",
    }
    base.update(extra)
    return [{"name": k, "value": v} for k, v in base.items() if v is not None]


def _tc_by_name(fields):
    return {f["name"]: f for f in fields}


_TC_CTX = {"formContext": {"applicantFullname": "Lê Văn Tài Khoản", "applicantIdentityNumber": "001200000009"}}


def test_tiem_chung_llm_sai_ten_khoa_nguoi_dung_dau_van_ra_ho_ten_chu_ho_so():
    raw = {"CoSo_Ten": "Trạm Y tế xã Mẫu", "CoSo_NguoiDauCoSo": "Trần Thị Mẫu"}
    fixed = tiem_chung_mapper.head_name_ocr_fallback(raw, _TC_OCR)
    assert fixed["CoSo_NguoiDungDau"] == "Trần Thị Mẫu"
    assert "CoSo_NguoiDauCoSo" not in fixed


def test_tiem_chung_llm_bo_sot_nguoi_dung_dau_doc_lai_tu_ocr_bo_chuc_vu():
    fixed = tiem_chung_mapper.head_name_ocr_fallback({"CoSo_Ten": "Trạm Y tế xã Mẫu"}, _TC_OCR)
    assert fixed["CoSo_NguoiDungDau"] == "Trần Thị Mẫu"
    fixed = tiem_chung_mapper.head_name_ocr_fallback([{"name": "CoSo_Ten", "value": "X"}], _TC_OCR)
    assert fixed["CoSo_NguoiDungDau"] == "Trần Thị Mẫu"


def test_tiem_chung_mac_dinh_khong_dung_phan_nguoi_nop_khi_khong_co_cccd_tai_khoan():
    out, _ = tiem_chung_mapper.enrich(_tc_facts(), _TC_CTX)
    got = _tc_by_name(out)
    assert got["data[ownerFullname]"]["value"] == "Trần Thị Mẫu"
    assert got["data[ownerNation]"]["value"] == "Việt Nam"
    assert got["data[isOwnerDossierCheck]"]["value"] is False
    assert not any(name in got for name in ("data[fullname]", "data[identityNumber]", "data[phoneNumber]"))


def test_tiem_chung_lay_nguoi_nop_theo_to_khai_ghi_phan_i_theo_nguoi_dung_dau():
    opts = {**_TC_CTX, "submitterMode": "owner_as_submitter"}
    out, warnings = tiem_chung_mapper.enrich(_tc_facts(), opts)
    got = _tc_by_name(out)
    assert got["data[fullname]"]["value"] == "Trần Thị Mẫu"
    assert got["data[fullname]"]["enableInput"] is True
    # Không có CCCD người đứng đầu → xoá ngày sinh + số CCCD của tài khoản, tô đỏ.
    assert got["data[identityNumber]"]["clear"] is True and got["data[identityNumber]"]["value"] == ""
    assert got["data[birthday]"]["clear"] is True
    assert got["data[province]"]["value"] == "Tỉnh Lai Châu"
    assert got["data[address]"]["value"] == "Bản Một"
    assert got["data[phoneNumber]"]["value"] == "0900000001"
    assert got["data[ownerFullname]"]["value"] == "Trần Thị Mẫu"
    assert any("Lấy người nộp theo tờ khai" in w for w in warnings)


def test_tiem_chung_theo_to_khai_co_cccd_nguoi_dung_dau_ghi_du_nhan_than():
    opts = {**_TC_CTX, "submitterMode": "owner_as_submitter"}
    facts = _tc_facts(DauCoSo_HoTen="TRẦN THỊ MẪU", DauCoSo_SoDinhDanh="001300000002",
                      DauCoSo_NgaySinh="01/02/1980", DauCoSo_GioiTinh="Nữ",
                      NguoiNop_HoTen="Lê Văn Tài Khoản", NguoiNop_SoDinhDanh="001200000009",
                      NguoiNop_NgaySinh="05/05/1990")
    got = _tc_by_name(tiem_chung_mapper.enrich(facts, opts)[0])
    assert got["data[identityNumber]"]["value"] == "001300000002"
    assert got["data[birthday]"]["value"] == "01/02/1980"
    assert got["data[gender]"]["value"] == "Nữ"
    assert got["data[ownerIdentityNumber]"]["value"] == "001300000002"


def test_tiem_chung_theo_to_khai_tai_khoan_chinh_la_nguoi_dung_dau_khong_mo_khoa():
    opts = {"formContext": {"applicantFullname": "Trần Thị Mẫu", "applicantIdentityNumber": "001300000002"},
            "submitterMode": "owner_as_submitter"}
    facts = _tc_facts(DauCoSo_HoTen="Trần Thị Mẫu", DauCoSo_SoDinhDanh="001300000002", DauCoSo_NgaySinh="01/02/1980")
    got = _tc_by_name(tiem_chung_mapper.enrich(facts, opts)[0])
    assert "data[fullname]" not in got and "data[identityNumber]" not in got
    assert got["data[birthday]"]["value"] == "01/02/1980"


async def test_cchn_duoc_tach_giay_vao_dung_dong(monkeypatch):
    """Cấp CCHN dược 1.014092: bật "Tách giấy tờ" → PDF gộp chia
    theo trang, mỗi giấy vào đúng dòng, không sót trang; tắt tách đính
    nguyên tệp; LLM chia giấy lỗi quay về không tách."""
    from app.pipelines.cap_chung_chi_hanh_nghe_duoc.attach import plan
    from app.pipelines.cap_chung_chi_hanh_nghe_duoc.attach.dinh_kem_khong_tach import planner as khong_tach
    from tests.integration.test_an_toan_thuc_pham_attachment_plan import kiem_ba_ca_tach

    theo_giay = await kiem_ba_ca_tach(monkeypatch, plan, khong_tach, {
        "A": "don_de_nghi",
        "B": "van_bang",
        "C": "ly_lich_tu_phap",
    })
    assert {m: i["componentName"] for m, i in theo_giay.items()} == {
        "A": "Đơn đề nghị cấp Chứng chỉ hành nghề dược",
        "B": "Văn bằng chuyên môn",
        "C": "Phiếu lý lịch tư pháp",
    }


async def test_gphd_kcb_tach_giay_vao_dung_dong(monkeypatch):
    """Cấp mới GPHĐ khám chữa bệnh 1.012278: bật "Tách giấy tờ" → PDF gộp chia
    theo trang, mỗi giấy vào đúng dòng, không sót trang; tắt tách đính
    nguyên tệp; LLM chia giấy lỗi quay về không tách."""
    from app.pipelines.cap_moi_giay_phep_hoat_dong_kham_benh_chua_benh.attach import plan
    from app.pipelines.cap_moi_giay_phep_hoat_dong_kham_benh_chua_benh.attach.dinh_kem_khong_tach import planner as khong_tach
    from tests.integration.test_an_toan_thuc_pham_attachment_plan import kiem_ba_ca_tach

    theo_giay = await kiem_ba_ca_tach(monkeypatch, plan, khong_tach, {
        "A": ["don_de_nghi"],
        "B": ["ban_ke_khai"],
        "C": ["danh_sach_hanh_nghe"],
    })
    assert {m: i["componentName"] for m, i in theo_giay.items()} == {
        "A": "Đơn theo Mẫu 02 Phụ lục II ban hành kèm theo Nghị định",
        "B": "Bản kê khai cơ sở vật chất, danh mục thiết bị y tế",
        "C": "Danh sách ghi rõ họ tên, số giấy phép hành nghề của từng người",
    }


async def test_cchn_duoc_giay_la_lay_tieu_de_llm_va_khu_trung(monkeypatch):
    async def fake_chat(messages, **kwargs):
        return ('{"documents":[{"index":0,"docType":"other","tenGiay":"Giấy xác nhận công tác"},'
                '{"index":1,"docType":"other","tenGiay":"Giấy xác nhận công tác"},'
                '{"index":2,"docType":"other","tenGiay":"Quyết định (bản sao).pdf"}]}')

    monkeypatch.setattr(cchn_duoc.client, "chat", fake_chat)
    titles: dict[int, str] = {}
    llm = await cchn_duoc._classify_with_llm([{"index": i, "text": _LA} for i in range(3)], titles)
    items, _, _ = cchn_duoc.build_plan_items(
        _files("scan_1.pdf", "scan_2.pdf", "IMG_3.jpg"),
        [{"name": n, "text": _LA} for n in ("scan_1.pdf", "scan_2.pdf", "IMG_3.jpg")], llm, titles)
    assert [i["documentName"] for i in items] == ["Giấy xác nhận công tác", "Giấy xác nhận công tác 2", "Quyết định bản sao"]


def test_kcb_va_gphn_hai_tep_cung_loai_danh_so_khong_ngoac_ten_tep():
    items, _, _ = kcb.build_plan_items(_files("cccd_1.pdf", "cccd_2.pdf"), {0: ["cccd"], 1: ["cccd"]})
    assert [i["documentName"] for i in items] == ["Căn cước công dân", "Căn cước công dân 2"]
    items, _, _ = gphn.build_plan_items(_files("cccd_1.pdf", "cccd_2.pdf"), {0: "cccd", 1: "cccd"})
    assert [i["documentName"] for i in items] == ["Căn cước công dân", "Căn cước công dân 2"]
