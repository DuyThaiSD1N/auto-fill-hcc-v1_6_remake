"""Nhập quốc tịch Việt Nam ở trong nước (2.002039) — chỉ đính kèm, cổng Bộ Tư pháp."""
import asyncio
import json
import re
import unicodedata
from pathlib import Path

from app.pipelines.nhap_quoc_tich_viet_nam_o_trong_nuoc.attach import planner as attach
from app.pipelines.nhap_quoc_tich_viet_nam_o_trong_nuoc.attach.dinh_kem_khong_tach import planner as khong_tach
from app.pipelines.nhap_quoc_tich_viet_nam_o_trong_nuoc.attach.dinh_kem_khong_tach.planner import (
    ROWS,
    build_plan_items,
    live_rows,
)
from app.pipelines.nhap_quoc_tich_viet_nam_o_trong_nuoc.attach.dinh_kem_tach import planner as tach
from app.process.schemas import FileItem
from app.procedures.registry import PROCEDURES, get_attach_pipeline
from app.services import ocr

KEY = "nhap-quoc-tich-viet-nam-o-trong-nuoc"
ROOT = Path(__file__).resolve().parents[2]
LINKS = ROOT / "app" / "procedures" / "data" / "ke_khai_links.json"
MOJ_URL = "https://dichvucongnganhtuphap.moj.gov.vn/nop-ho-so/100001?tinhThanhId=1&maThuTuc=2.002039&MaDVC=2.002039.01"

# Tên dòng theo ảnh chụp bảng "Thành phần hồ sơ" thật (rút gọn phần đuôi).
_PORTAL_ROWS = [
    "- Đơn xin nhập quốc tịch Việt Nam; Bắt buộc",
    "- Bản sao Giấy khai sinh, Hộ chiếu hoặc giấy tờ khác có giá trị thay thế;",
    "- Giấy tờ chứng minh về chỗ ở, thời gian thường trú ở Việt Nam (phải là người đang thường trú tại Việt Nam và đã "
    "được cơ quan Công an có thẩm quyền của Việt Nam cấp Thẻ thường trú.",
    "+ Giấy tờ do cơ quan có thẩm quyền của nước ngoài cấp về việc giữ quốc tịch nước ngoài phù hợp với pháp luật của "
    "nước đó. Trường hợp pháp luật nước ngoài không quy định việc cấp loại giấy này thì người đó phải có bản cam đoan",
    "+ Bản cam kết không sử dụng quốc tịch nước ngoài để gây phương hại đến quyền, lợi ích hợp pháp của cơ quan",
    "- Bản khai lý lịch; Bắt buộc",
    "- Giấy tờ chứng minh trình độ tiếng Việt của người xin nhập quốc tịch Việt Nam là bản sao văn bằng, chứng chỉ "
    "để chứng minh người đó đã học bằng tiếng Việt tại Việt Nam như bản sao bằng tiến sĩ, bằng thạc sĩ",
    "- Giấy tờ chứng minh thông tin lý lịch tư pháp do cơ quan có thẩm quyền nước ngoài cấp phù hợp với pháp luật "
    "của nước đó đối với thời gian người xin nhập quốc tịch Việt Nam cư trú ở nước ngoài.",
    "- Giấy tờ chứng minh khả năng bảo đảm cuộc sống tại Việt Nam của người xin nhập quốc tịch Việt Nam gồm một "
    "trong các giấy tờ sau: giấy tờ chứng minh quyền sở hữu tài sản; giấy xác nhận của Ủy ban nhân dân cấp xã nơi "
    "thường trú về tình trạng nhà ở, công việc, thu nhập",
]


def _fold(value: str) -> str:
    text = unicodedata.normalize("NFD", value).replace("Đ", "D").replace("đ", "d")
    return re.sub(r"[^a-z0-9]+", " ", "".join(c for c in text if unicodedata.category(c) != "Mn").lower()).strip()


def _entry(key: str) -> dict:
    return next(p for p in PROCEDURES if p["key"] == key)


def _files(*names):
    return [FileItem(name=n, type="application/pdf", dataUrl="data:,", role="") for n in names]


def _context(rows):
    return {"attachmentContext": {"components": [{"index": i + 1, "componentName": n} for i, n in enumerate(rows)]}}


# ── Registry / link kê khai ──

def test_registry_va_link_ke_khai():
    entry = _entry(KEY)
    link = next(item for item in json.loads(LINKS.read_text(encoding="utf-8"))["links"] if item["key"] == KEY)
    assert link["code"] == "2.002039" and link["selectSo"] is True and link["needsAgencySelect"] is True
    assert entry["detect"] == {"urlIncludes": ["maThuTuc=2.002039"]}
    assert entry["mode"] == "attach" and entry["skipConsent"] is True
    assert entry["supportsSplitDocuments"] is True
    assert get_attach_pipeline(KEY).__module__ == "app.pipelines.nhap_quoc_tich_viet_nam_o_trong_nuoc.attach.planner"


def test_trang_cong_bo_tu_phap_chi_khop_thu_tuc_nay():
    url = MOJ_URL.lower()
    by_url = [p["key"] for p in PROCEDURES
              if any(u and u.lower() in url for u in (p.get("detect") or {}).get("urlIncludes") or [])]
    assert by_url == [KEY]


# ── Bảng dòng ──

def test_bang_dong_dinh_kem():
    items = build_plan_items(
        ["hc.pdf", "ttt.pdf", "giu.pdf", "ck.pdf", "tv.pdf", "lltp.pdf", "gcn.pdf", "don.pdf", "cccd_vo.pdf"],
        {0: "giay_khai_sinh_ho_chieu", 1: "cho_o_thuong_tru", 2: "giu_quoc_tich_nuoc_ngoai", 3: "cam_ket",
         4: "tieng_viet", 5: "ly_lich_tu_phap", 6: "bao_dam_cuoc_song", 7: "other", 8: "other"},
        {0: "Hộ chiếu", 1: "Thẻ thường trú", 2: "Thư xác nhận giữ quốc tịch", 3: "Bản cam kết",
         4: "Bằng tốt nghiệp", 5: "Phiếu lý lịch tư pháp", 6: "Giấy chứng nhận quyền sử dụng đất",
         7: "Đơn xin nhập quốc tịch Việt Nam", 8: "Căn cước công dân Lan"})
    got = [(i["documentName"], i["target"], i["componentIndex"], i["needsAddComponent"]) for i in items]
    assert got == [
        ("Hộ chiếu", "existing", 2, False),
        ("Thẻ thường trú", "existing", 3, False),
        ("Thư xác nhận giữ quốc tịch", "existing", 4, False),
        ("Bản cam kết", "existing", 5, False),
        ("Bằng tốt nghiệp", "existing", 7, False),
        ("Phiếu lý lịch tư pháp", "existing", 8, False),
        ("Giấy chứng nhận quyền sử dụng đất", "existing", 9, False),
        # Dòng 1 / 6 là nút "Khai tờ khai" → bản giấy và giấy của vợ con thêm thành phần hồ sơ mới.
        ("Đơn xin nhập quốc tịch Việt Nam", "new", None, True),
        ("Căn cước công dân Lan", "new", None, True),
    ]
    assert items[7]["componentName"] == "Đơn xin nhập quốc tịch Việt Nam"
    # Hai hộ chiếu (mới / cũ) cùng dòng 2, tên đánh số để phân biệt.
    items = build_plan_items(["a.pdf", "b.pdf"], {0: "giay_khai_sinh_ho_chieu", 1: "giay_khai_sinh_ho_chieu"},
                             {0: "Hộ chiếu", 1: "Hộ chiếu"})
    assert [(i["documentName"], i["componentIndex"]) for i in items] == [("Hộ chiếu", 2), ("Hộ chiếu 2", 2)]


def test_dong_lay_theo_bang_that_tren_trang():
    rows = live_rows(_context(_PORTAL_ROWS))
    assert {k: v["componentIndex"] for k, v in rows.items()} == {
        "giay_khai_sinh_ho_chieu": 2, "cho_o_thuong_tru": 3, "giu_quoc_tich_nuoc_ngoai": 4, "cam_ket": 5,
        "tieng_viet": 7, "ly_lich_tu_phap": 8, "bao_dam_cuoc_song": 9}
    assert rows["bao_dam_cuoc_song"]["componentName"] == _PORTAL_ROWS[8]
    # Cổng bớt / đổi thứ tự dòng → theo đúng bảng trang; dòng vắng giữ mặc định.
    rows = live_rows(_context([_PORTAL_ROWS[0], _PORTAL_ROWS[8], _PORTAL_ROWS[2]]))
    assert rows["bao_dam_cuoc_song"]["componentIndex"] == 2 and rows["cho_o_thuong_tru"]["componentIndex"] == 3
    assert rows["cam_ket"] == ROWS["cam_ket"]
    # Đoạn tên mặc định nằm trong đúng dòng của cổng (extension khớp theo chữ chứa nhau), không lẫn dòng eForm.
    for key, row in ROWS.items():
        hits = [i for i, text in enumerate(_PORTAL_ROWS) if _fold(row["componentName"]) in _fold(text)]
        assert hits == [row["componentIndex"] - 1], key


# ── Tách / không tách ──

_PAGES = ["HỘ CHIẾU PASSPORT", "THẺ THƯỜNG TRÚ", "HỢP ĐỒNG THUÊ NHÀ", "Điều 2 giá thuê", "GIẤY CHỨNG NHẬN QUYỀN SỬ "
          "DỤNG ĐẤT", "GIẤY CHỨNG NHẬN KẾT HÔN", "BẢN CAM KẾT", "PHIẾU LÝ LỊCH TƯ PHÁP bản dịch", "LỜI CHỨNG CHỨNG THỰC"]
_OCR = "\n".join(f"───── Trang {i + 1}/{len(_PAGES)} ─────\n{t}" for i, t in enumerate(_PAGES))


def _patch(monkeypatch, documents):
    async def fake_ocr(files):
        return [{"text": _OCR} for _ in files]

    async def fake_chat(messages, max_tokens=None, **_):
        return json.dumps({"documents": documents})

    monkeypatch.setattr(ocr, "ocr_per_file", fake_ocr)
    monkeypatch.setattr(tach.client, "chat", fake_chat)


def test_tach_file_dung_dong_va_khong_sot_trang(monkeypatch):
    _patch(monkeypatch, [
        {"fileIndex": 0, "pages": [1], "docType": "giay_khai_sinh_ho_chieu", "documentName": "Hộ chiếu"},
        {"fileIndex": 0, "pages": [2], "docType": "cho_o_thuong_tru", "documentName": "Thẻ thường trú"},
        {"fileIndex": 0, "pages": [3, 4], "docType": "cho_o_thuong_tru", "documentName": "Hợp đồng thuê nhà"},
        {"fileIndex": 0, "pages": [5], "docType": "bao_dam_cuoc_song",
         "documentName": "Giấy chứng nhận quyền sử dụng đất"},
        {"fileIndex": 0, "pages": [6], "docType": "other", "documentName": "Giấy chứng nhận kết hôn"},
        {"fileIndex": 0, "pages": [7], "docType": "cam_ket", "documentName": "Bản cam kết"},
        {"fileIndex": 0, "pages": [8], "docType": "ly_lich_tu_phap", "documentName": "Phiếu lý lịch tư pháp"},
        # trang 9 (lời chứng) LLM bỏ sót → gộp vào giấy liền trước, không mất trang.
    ])
    res = asyncio.run(attach.plan(_files("hoso.pdf"), {"splitDocuments": True, **_context(_PORTAL_ROWS)}))
    got = [(i["documentName"], i["target"], i["componentIndex"], i["sourceSegments"][0]["pageIndexes"])
           for i in res["attachments"]]
    assert got == [
        ("Hộ chiếu", "existing", 2, [0]),
        ("Thẻ thường trú", "existing", 3, [1]),
        ("Hợp đồng thuê nhà", "existing", 3, [2, 3]),
        ("Giấy chứng nhận quyền sử dụng đất", "existing", 9, [4]),
        ("Giấy chứng nhận kết hôn", "new", None, [5]),
        ("Bản cam kết", "existing", 5, [6]),
        ("Phiếu lý lịch tư pháp", "existing", 8, [7, 8]),
    ]
    pages = sorted(p for i in res["attachments"] for s in i["sourceSegments"] for p in s["pageIndexes"])
    assert pages == list(range(len(_PAGES)))
    assert res["attachments"][5]["componentName"] == _PORTAL_ROWS[4]


def test_tat_tach_thi_dinh_nguyen_tep(monkeypatch):
    _patch(monkeypatch, [])

    async def fake_chat(*_a, **_k):
        return '{"documents":[{"index":0,"docType":"cho_o_thuong_tru","documentName":"Hợp đồng thuê nhà"}]}'

    monkeypatch.setattr(khong_tach.client, "chat", fake_chat)
    for options in ({}, {"splitDocuments": "true"}, None):
        res = asyncio.run(attach.plan(_files("hoso.pdf"), options))
        assert len(res["attachments"]) == 1
        item = res["attachments"][0]
        assert "sourceSegments" not in item
        assert (item["target"], item["componentIndex"]) == ("existing", 3)


def test_tach_loi_quay_ve_khong_tach(monkeypatch):
    _patch(monkeypatch, [])

    async def fake_chat(messages, **_):
        if "TỪNG TRANG" in messages[0]["content"]:
            raise RuntimeError("llm hỏng")
        return '{"documents":[{"index":0,"docType":"giay_khai_sinh_ho_chieu","documentName":"Hộ chiếu"}]}'

    monkeypatch.setattr(tach.client, "chat", fake_chat)
    res = asyncio.run(attach.plan(_files("hoso.pdf"), {"splitDocuments": True}))
    assert len(res["attachments"]) == 1
    item = res["attachments"][0]
    assert (item["target"], item["componentIndex"]) == ("existing", 2)
    assert "sourceSegments" not in item
    assert any("(tách)" in e for e in res["errors"])


def test_llm_loi_khong_tach_thi_thanh_phan_moi_theo_ten_tep(monkeypatch):
    _patch(monkeypatch, [])

    async def fake_chat(*_a, **_k):
        raise RuntimeError("llm hỏng")

    monkeypatch.setattr(khong_tach.client, "chat", fake_chat)
    res = asyncio.run(attach.plan(_files("Bản cam kết.pdf"), {}))
    item = res["attachments"][0]
    assert (item["target"], item["needsAddComponent"]) == ("new", True)
    assert any("attachment_agent" in e for e in res["errors"])


# ── Trợ lý người dân ──

def test_tro_ly_khai_cung_key_attach_only_so_tu_phap_toan_quoc():
    from app.channels.handfree import procedure_registry as handfree
    from app.channels.handfree.chat.procedure_picker.prompt import PROCEDURE_HINTS
    from app.channels.handfree.chat.script_mong import PROCEDURE_HMONG

    proc = handfree.get_procedure(KEY)
    core = _entry(KEY)
    link = next(item for item in json.loads(LINKS.read_text(encoding="utf-8"))["links"] if item["key"] == KEY)
    assert proc["label"] == core["label"]
    assert proc["detect"] == core["detect"]
    assert proc["keKhaiUrl"] == link["url"]
    assert proc["mode"] == "attach" and proc["flowProfile"] == "tu-phap"
    assert proc["requiresConsent"] is False and proc["ownerInfo"]["enabled"] is False
    assert proc["guidedSteps"] == handfree.get_procedure("chung-thuc-chu-ky")["guidedSteps"]
    assert proc["supportsSplitDocuments"] is True
    # Nộp tại Sở Tư pháp: DVCQG chỉ chọn Tỉnh rồi gạt "Sở" (link ke_khai selectSo).
    assert proc["needsAgencySelect"] is True
    assert proc["agencyProvinceOnly"] is True and proc["agencySoFirst"] is True
    assert proc["agencyDeptLabel"] == "Sở Tư pháp"
    assert not any(doc["key"].startswith("cccd") for doc in proc["requiredDocs"])
    assert "provinceOnly" not in proc
    assert handfree._HOAN_THIEN_THEO_TINH[KEY] is handfree._TAT_CA
    assert PROCEDURE_HINTS[KEY]
    assert PROCEDURE_HMONG[KEY]
    assert handfree.get_attach_pipeline(KEY) is get_attach_pipeline(KEY)
