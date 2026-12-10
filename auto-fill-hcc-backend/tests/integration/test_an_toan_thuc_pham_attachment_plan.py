import json
import re

from app.pipelines._shared import fold
from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_khong_tach import planner as attp_attach
from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_khong_tach.prompt import SYSTEM_PROMPT
from app.process.schemas import FileItem

# Tên dòng cột "Tên giấy tờ" trên cổng thật (5 dòng a–e).
_ROW_TEXTS = [
    "a) Đơn đề nghị cấp Giấy chứng nhận (Mẫu số 1 Phụ lục I kèm theo Nghị định số 155/2018/NĐ-CP ngày 13/11/2018);",
    "b) Bản sao Giấy chứng nhận đăng ký kinh doanh hoặc Giấy chứng nhận đăng ký doanh nghiệp có ngành nghề phù hợp "
    "với loại thực phẩm của cơ sở sản xuất (có xác nhận của cơ sở);",
    "c) Bản thuyết minh về cơ sở vật chất, trang thiết bị dụng cụ bảo đảm điều kiện vệ sinh an toàn thực phẩm.",
    "d) Giấy xác nhận đủ sức khỏe của chủ cơ sở và người trực tiếp sản xuất, kinh doanh thực phẩm do cơ sở y tế "
    "tuyến huyện trở lên cấp.",
    "e) Danh sách người sản xuất thực phẩm, kinh doanh dịch vụ ăn uống đã được tập huấn kiến thức an toàn thực "
    "phẩm có xác nhận của chủ cơ sở.",
]
_ROW_TAIL = " 1 Bản chính 1 Bản sao Scan tệp tin Chọn tệp tin"


def _file(name: str) -> FileItem:
    return FileItem(name=name, type="application/pdf", dataUrl="data:application/pdf;base64,AAA", role="doc")


def _fake_ocr(texts):
    async def fake_ocr_per_file(files):
        return [{"name": f["name"], "text": texts.get(f["name"], ""), "provider": "tiengnoi"} for f in files]
    return fake_ocr_per_file


def _fe_fold(value: str) -> str:
    # foldChoiceText của extension: bỏ dấu + chữ thường + gộp khoảng trắng, gạch nối thành dấu cách.
    return re.sub(r"\s*[-–—‐‑]+\s*", " ", fold(value))


def _fe_row_for(item, row_texts):
    """Mô phỏng findFixedSlotInput: dòng ĐẦU (thứ tự DOM) chứa một slotKeyword, không có thì slotIndex."""
    keywords = [_fe_fold(k) for k in item.get("slotKeywords") or []]
    for idx, text in enumerate(row_texts):
        if any(k in _fe_fold(text) for k in keywords):
            return idx
    return item["slotIndex"] if item["slotIndex"] < len(row_texts) else None


async def test_an_toan_thuc_pham_attach_moi_loai_giay_vao_dung_dong(monkeypatch):
    names = ["thuyet-minh.pdf", "don.pdf", "tap-huan.pdf", "dkkd.pdf", "suc-khoe.pdf"]
    texts = {name: "nội dung OCR" for name in names}

    async def fake_chat(messages, max_tokens, enable_thinking):
        return json.dumps({"documents": [
            {"index": 0, "docType": "thuyet_minh", "title": ""},
            {"index": 1, "docType": "don_de_nghi", "title": ""},
            {"index": 2, "docType": "tap_huan", "title": ""},
            {"index": 3, "docType": "gcn_dkkd", "title": ""},
            {"index": 4, "docType": "suc_khoe", "title": ""},
        ]})

    monkeypatch.setattr(attp_attach.ocr, "ocr_per_file", _fake_ocr(texts))
    monkeypatch.setattr(attp_attach.client, "chat", fake_chat)

    res = await attp_attach.plan([_file(n) for n in names], {}, None)
    items = res["attachments"]

    assert [(i["fileName"], i["componentIndex"], i["slotIndex"]) for i in items] == [
        ("thuyet-minh.pdf", 3, 2),
        ("don.pdf", 1, 0),
        ("tap-huan.pdf", 5, 4),
        ("dkkd.pdf", 2, 1),
        ("suc-khoe.pdf", 4, 3),
    ]
    assert {i["target"] for i in items} == {"fixed-slot"}
    assert all(i["repeatUpload"] is True and i["slotKeywords"] for i in items)
    # slotKey cũ "attp_dossier" có sẵn từ khoá trong extension bắt dòng a) → không được dùng lại.
    assert len({i["slotKey"] for i in items}) == 5 and "attp_dossier" not in {i["slotKey"] for i in items}
    assert not res["errors"]

    # FE trên bảng 5 dòng: mỗi tệp vào đúng dòng của nó.
    rows = [text + _ROW_TAIL for text in _ROW_TEXTS]
    assert [_fe_row_for(i, rows) for i in items] == [2, 0, 4, 1, 3]
    # Đính lại sau lần lỗi (cả 5 tệp đang nằm ở dòng a) với tên theo loại giấy): tên tệp không kéo nhầm về dòng a).
    rows_sau_lan_loi = [rows[0] + " " + " ".join(f"{i['documentName']}.pdf" for i in items)] + rows[1:]
    assert [_fe_row_for(i, rows_sau_lan_loi) for i in items] == [2, 0, 4, 1, 3]
    # Cổng gom năm loại vào MỘT dòng "A. Thành phần hồ sơ: a)…e)" → mọi tệp vào dòng đó như trước.
    one_row = ["A. Thành phần hồ sơ: " + " ".join(_ROW_TEXTS) + _ROW_TAIL]
    assert [_fe_row_for(i, one_row) for i in items] == [0] * 5


async def test_an_toan_thuc_pham_attach_giay_khac_vao_dong_don_giu_ten(monkeypatch):
    names = ["scan-1.pdf", "scan-2.pdf", "scan-3.pdf", "scan-4.pdf", "scan-5.pdf", "scan-6.pdf"]
    texts = {name: "nội dung OCR" for name in names[:5]}  # scan-6: OCR rỗng → không gửi LLM

    async def fake_chat(messages, max_tokens, enable_thinking):
        return json.dumps({"documents": [
            {"index": 0, "docType": "don_de_nghi", "title": ""},
            {"index": 1, "docType": "suc_khoe", "title": ""},
            {"index": 2, "docType": "suc_khoe", "title": ""},
            {"index": 3, "docType": "other", "title": "Căn cước công dân"},
            {"index": 4, "docType": "other", "title": ""},
        ]})

    monkeypatch.setattr(attp_attach.ocr, "ocr_per_file", _fake_ocr(texts))
    monkeypatch.setattr(attp_attach.client, "chat", fake_chat)

    res = await attp_attach.plan([_file(n) for n in names], {}, None)
    items = res["attachments"]

    # Không bỏ file nào; CCCD / giấy chưa rõ loại vào dòng a) Đơn.
    assert [item["fileIndex"] for item in items] == [0, 1, 2, 3, 4, 5]
    assert [item["componentIndex"] for item in items] == [1, 4, 4, 1, 1, 1]
    assert [item["documentName"] for item in items] == [
        "Đơn đề nghị cấp Giấy chứng nhận ATTP",
        "Giấy xác nhận đủ sức khỏe",
        "Giấy xác nhận đủ sức khỏe 2",
        "Căn cước công dân",
        "scan-5",  # other không có tiêu đề → giữ tên gốc, không bịa tên chung
        "scan-6",
    ]
    assert all(len(item["documentName"]) <= 50 for item in items)
    assert res["extracted"]["llmDocuments"] == names[:5]
    assert [c.get("routedTo") for c in res["extracted"]["classified"]] == [
        None, None, None, "don_de_nghi", "don_de_nghi", "don_de_nghi"]
    assert len(res["errors"]) == 1 and "scan-4.pdf, scan-5.pdf, scan-6.pdf" in res["errors"][0]


async def test_an_toan_thuc_pham_attach_llm_loi_van_chia_dong_theo_ocr(monkeypatch):
    async def broken_chat(messages, max_tokens, enable_thinking):
        raise RuntimeError("llm down")

    texts = {
        "a.pdf": "x",
        "b.pdf": "y",
        "don.pdf": "ĐƠN ĐỀ NGHỊ CẤP GIẤY CHỨNG NHẬN CƠ SỞ ĐỦ ĐIỀU KIỆN AN TOÀN THỰC PHẨM",
        "tm.pdf": "BẢN THUYẾT MINH Về cơ sở vật chất, trang thiết bị, dụng cụ",
        "sk.pdf": "GIẤY KHÁM SỨC KHỎE ... Kết luận: đủ sức khỏe làm việc",
        "hkd.pdf": "GIẤY CHỨNG NHẬN ĐĂNG KÝ HỘ KINH DOANH Số: 27A8000123",
        "th.pdf": "DANH SÁCH NGƯỜI ĐÃ ĐƯỢC TẬP HUẤN KIẾN THỨC AN TOÀN THỰC PHẨM",
    }
    monkeypatch.setattr(attp_attach.ocr, "ocr_per_file", _fake_ocr(texts))
    monkeypatch.setattr(attp_attach.client, "chat", broken_chat)

    res = await attp_attach.plan([_file(n) for n in texts], {}, None)

    assert [(i["documentName"], i["componentIndex"]) for i in res["attachments"]] == [
        ("a", 1), ("b", 1),
        ("Đơn đề nghị cấp Giấy chứng nhận ATTP", 1),
        ("Bản thuyết minh cơ sở vật chất trang thiết bị", 3),
        ("Giấy xác nhận đủ sức khỏe", 4),
        ("Giấy chứng nhận đăng ký kinh doanh", 2),
        ("Danh sách người đã tập huấn kiến thức ATTP", 5),
    ]
    assert any("attachment_agent" in err for err in res["errors"])


def test_an_toan_thuc_pham_prompt_chi_theo_ocr_va_du_loai():
    assert "Không dùng tên file" in SYSTEM_PROMPT
    for doc_type in ("don_de_nghi", "gcn_dkkd", "thuyet_minh", "suc_khoe", "tap_huan", "other"):
        assert doc_type in SYSTEM_PROMPT
    assert set(attp_attach._LABELS) | {"other"} == attp_attach._ALLOWED_DOC_TYPES
    assert set(attp_attach._ROWS) == set(attp_attach._LABELS)


def test_an_toan_thuc_pham_tu_khoa_dong_khong_nam_trong_ten_tep():
    """Từ khoá dòng khớp trên CẢ dòng (gồm tên tệp đã đính) → không được là chuỗi con của tên tệp planner đặt."""
    labels = [_fe_fold(label) for label in attp_attach._LABELS.values()]
    for row in attp_attach._ROWS.values():
        for keyword in row["slotKeywords"]:
            assert not any(_fe_fold(keyword) in label for label in labels), keyword
            assert _fe_fold(keyword) in _fe_fold(row["slotName"]), keyword


async def test_an_toan_thuc_pham_attach_hai_tep_trung_ten_khong_lay_nham_ocr(monkeypatch):
    async def fake_ocr_per_file(files):
        return [{"name": f["name"], "text": text} for f, text in zip(files, ["", "nội dung"])]

    seen = []

    async def fake_chat(messages, max_tokens, enable_thinking):
        payload = json.loads(messages[1]["content"].split("\n")[1])
        seen.extend(item["index"] for item in payload)
        return json.dumps({"documents": [{"index": 1, "docType": "tap_huan", "title": ""}]})

    monkeypatch.setattr(attp_attach.ocr, "ocr_per_file", fake_ocr_per_file)
    monkeypatch.setattr(attp_attach.client, "chat", fake_chat)

    res = await attp_attach.plan([_file("image.pdf"), _file("image.pdf")], {}, None)

    assert seen == [1], "chỉ tệp có OCR mới gửi LLM, theo vị trí chứ không theo tên"
    assert [(item["documentName"], item["componentIndex"]) for item in res["attachments"]] == [
        ("image", 1), ("Danh sách người đã tập huấn kiến thức ATTP", 5),
    ]


async def test_an_toan_thuc_pham_llm_loi_thi_luat_du_phong_dua_danh_sach_lao_dong_vao_dong_e(monkeypatch):
    """Danh sách lao động (chỉ STT + họ tên, chủ cơ sở ký) không in chữ "tập huấn": LLM không trả kết quả → luật dự
    phòng vẫn đưa vào dòng e). LLM đã trả other thì giữ other (quy tắc nằm trong prompt)."""
    texts = {
        "scan-1.pdf": "Danh sách lao động của Hộ Kinh doanh Nước sạch ABC\n| STT | Họ và tên |\n| 1 | Nguyễn Văn A |\n"
                      "Chủ Cơ sở\n(Ký, ghi rõ họ tên)",
        "scan-2.pdf": "DANH SÁCH NHÂN VIÊN ĐÃ KHÁM SỨC KHỎE, đủ sức khỏe làm việc",
        "scan-3.pdf": "Căn cước công dân",
    }

    async def fake_chat(messages, max_tokens, enable_thinking):
        return json.dumps({"documents": [
            {"index": 2, "docType": "other", "title": "Căn cước công dân"},
        ]})

    monkeypatch.setattr(attp_attach.ocr, "ocr_per_file", _fake_ocr(texts))
    monkeypatch.setattr(attp_attach.client, "chat", fake_chat)

    res = await attp_attach.plan([_file(n) for n in texts], {}, None)
    items = res["attachments"]

    assert [(i["documentName"], i["componentIndex"], i["slotKey"]) for i in items] == [
        ("Danh sách người đã tập huấn kiến thức ATTP", 5, "attp_byt_tap_huan"),
        ("Giấy xác nhận đủ sức khỏe", 4, "attp_byt_suc_khoe"),
        ("Căn cước công dân", 1, "attp_byt_don"),
    ]

    async def fake_chat_other(messages, max_tokens, enable_thinking):
        return json.dumps({"documents": [{"index": 0, "docType": "other", "title": "Danh sách lao động"}]})

    monkeypatch.setattr(attp_attach.client, "chat", fake_chat_other)
    res = await attp_attach.plan([_file("scan-1.pdf")], {}, None)
    assert [(i["documentName"], i["slotKey"]) for i in res["attachments"]] == [("Danh sách lao động", "attp_byt_don")]
    rows = [text + _ROW_TAIL for text in _ROW_TEXTS]
    assert _fe_row_for(items[0], rows) == 4
    assert "danh sách lao động" in SYSTEM_PROMPT.lower()


# ── Chế độ TÁCH giấy tờ (cài đặt "Tách giấy tờ" bật) ──
# Bộ giả lập dùng chung cho các thủ tục cắt trang bằng ``plan_tach_theo_trang`` (ATTP, dược, khám chữa bệnh…):
# một PDF gộp 4 trang = giấy [[A]] (trang 1-2) + giấy [[B]] (trang 3) + giấy [[C]] (trang 4).

TRANG_GOP = [
    "CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM Độc lập Tự do Hạnh phúc [[A]] nội dung trang đầu của giấy thứ nhất",
    "Phần tiếp theo của giấy thứ nhất, cam kết thực hiện đúng quy định, người làm đơn ký và ghi rõ họ tên",
    "CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM Độc lập Tự do Hạnh phúc [[B]] nội dung trang đầu của giấy thứ hai",
    "CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM Độc lập Tự do Hạnh phúc [[C]] nội dung trang đầu của giấy thứ ba",
]
MO_GIAY = [1, 3, 4]
TRANG_CUA_GIAY = {"A": [0, 1], "B": [2], "C": [3]}


def pdf_gop(so_trang: int = len(TRANG_GOP)) -> FileItem:
    import base64

    import fitz

    doc = fitz.open()
    for n in range(so_trang):
        doc.new_page().insert_text((72, 72), f"trang {n + 1}")
    data = doc.tobytes()
    doc.close()
    return FileItem(name="ho-so-gop.pdf", type="application/pdf",
                    dataUrl="data:application/pdf;base64," + base64.b64encode(data).decode("ascii"), role="doc")


def gia_lap_tach(monkeypatch, khong_tach, loai: dict, *, chia_loi: bool = False) -> dict:
    """OCR + LLM chia giấy + phân loại giả. ``loai``: mã giấy (A/B/C) → giá trị ``_classify_with_llm`` của planner
    không tách trả cho giấy đó (đúng kiểu của planner: chuỗi, dict hay list). Trả bộ đếm lượt gọi."""
    from app.services import ocr as ocr_service
    from app.services.llm import client as llm_client

    dem = {"ocr": 0, "chia": 0}

    async def fake_ocr(files, *, classify=False):
        dem["ocr"] += 1
        text = "\n".join(f"───── Trang {n + 1}/{len(TRANG_GOP)} ─────\n{t}" for n, t in enumerate(TRANG_GOP))
        return [{"name": f.get("name"), "type": f.get("type"), "text": text, "provider": "tiengnoi"} for f in files]

    tieu_de = [f"Giấy {n + 1}" if n + 1 in MO_GIAY else "" for n in range(len(TRANG_GOP))]
    bounds = [*MO_GIAY, len(TRANG_GOP) + 1]
    documents = [{"fileIndex": 0, "pages": list(range(a, b)), "docType": "giay_to", "documentName": f"Giấy {a}"}
                 for a, b in zip(bounds, bounds[1:])]

    async def fake_chat(messages, **_kwargs):
        if "chia chúng thành từng giấy tờ" not in messages[0]["content"]:
            raise AssertionError("chỉ lượt chia giấy được gọi LLM thật trong test này")
        dem["chia"] += 1
        if chia_loi:
            raise RuntimeError("LLM hỏng")
        return json.dumps({"tep": [{"fileIndex": 0, "tieuDeTrang": tieu_de}], "documents": documents})

    async def fake_classify(docs, errors=None, *_rest, **_kwargs):
        out = {}
        for doc in docs:
            ma = next((m for m in ("A", "B", "C") if f"[[{m}]]" in str(doc.get("text") or "")), None)
            if ma in loai:
                out[doc["index"]] = loai[ma]
        return out

    monkeypatch.setattr(ocr_service, "_ocr_per_file", fake_ocr)
    monkeypatch.setattr(llm_client, "chat", fake_chat)
    monkeypatch.setattr(khong_tach, "_classify_with_llm", fake_classify)
    return dem


def muc_theo_giay(attachments: list[dict]) -> dict[str, dict]:
    """Mục kế hoạch của từng giấy A/B/C (theo trang lấy từ PDF gộp); kiểm luôn không sót / trùng trang."""
    out: dict[str, dict] = {}
    for item in attachments:
        segments = item.get("sourceSegments") or []
        assert item["fileIndex"] == 0 and item["fileName"] == "ho-so-gop.pdf"
        assert len(segments) == 1 and segments[0]["fileIndex"] == 0, item
        ma = next(m for m, pages in TRANG_CUA_GIAY.items() if pages == segments[0]["pageIndexes"])
        assert ma not in out, item
        out[ma] = item
    assert sorted(p for item in out.values() for p in item["sourceSegments"][0]["pageIndexes"]) == [0, 1, 2, 3]
    return out


async def kiem_ba_ca_tach(monkeypatch, attach_plan, khong_tach, loai: dict) -> dict[str, dict]:
    """Ba ca bắt buộc của chế độ tách: bật tách → mỗi giấy một mục cắt trang (trả về để kiểm dòng); tắt tách → đính
    nguyên tệp, không gọi LLM chia giấy; LLM chia giấy lỗi → quay về không tách, không OCR lần hai."""
    dem = gia_lap_tach(monkeypatch, khong_tach, loai)
    res = await attach_plan([pdf_gop()], {"splitDocuments": True}, None)
    assert dem == {"ocr": 1, "chia": 1}  # planner chạy trên giấy đã cắt bằng chữ OCR nạp sẵn
    assert res["extracted"]["attachmentMode"] == "split"
    theo_giay = muc_theo_giay(res["attachments"])
    assert set(theo_giay) == {"A", "B", "C"}

    dem = gia_lap_tach(monkeypatch, khong_tach, loai)
    tat = await attach_plan([pdf_gop()], {"splitDocuments": False}, None)
    assert dem["chia"] == 0
    assert tat["attachments"] and all(not i.get("sourceSegments") for i in tat["attachments"])
    assert {i["fileIndex"] for i in tat["attachments"]} == {0}

    dem = gia_lap_tach(monkeypatch, khong_tach, loai, chia_loi=True)
    loi = await attach_plan([pdf_gop()], {"splitDocuments": True}, None)
    assert dem["ocr"] == 1
    assert loi["attachments"] and all(not i.get("sourceSegments") for i in loi["attachments"])
    assert any("(tách)" in e for e in loi["errors"])
    return theo_giay


async def test_an_toan_thuc_pham_tach_giay_vao_dung_dong(monkeypatch):
    from app.pipelines.an_toan_thuc_pham.attach import plan

    theo_giay = await kiem_ba_ca_tach(monkeypatch, plan, attp_attach, {
        "A": {"docType": "don_de_nghi", "title": ""},
        "B": {"docType": "gcn_dkkd", "title": ""},
        "C": {"docType": "suc_khoe", "title": ""},
    })
    assert {m: i["slotKey"] for m, i in theo_giay.items()} == {
        "A": "attp_byt_don", "B": "attp_byt_dkkd", "C": "attp_byt_suc_khoe"}


async def test_an_toan_thuc_pham_giay_kham_qua_6mb_duoc_nen_va_van_vao_dong_d(monkeypatch):
    """Giấy khám sức khỏe scan 53 MB, cổng không nhận → bản nén ở replaceFiles, vẫn dòng d)."""
    import base64
    import os

    import fitz

    from app.pipelines.an_toan_thuc_pham.attach import plan
    from app.procedures import attach_compress, registry

    doc = fitz.open()
    for _ in range(3):
        noise = fitz.Pixmap(fitz.csRGB, 1400, 1400, os.urandom(1400 * 1400 * 3), 0)
        doc.new_page().insert_image(fitz.Rect(0, 0, 595, 842), pixmap=noise)
    raw = doc.tobytes()
    assert len(raw) > 6 * 1024 * 1024
    goc = "data:application/pdf;base64," + base64.b64encode(raw).decode()
    files = [_file("don.pdf"), FileItem(name="III. KHAM CAN LAM SANG.pdf", type="application/pdf", dataUrl=goc,
                                        role="doc")]
    seen = []

    async def fake_ocr(files):
        seen.extend(files)
        return [{"name": f["name"], "text": "nội dung OCR", "provider": "tiengnoi"} for f in files]

    async def fake_chat(messages, max_tokens, enable_thinking):
        return json.dumps({"documents": [{"index": 0, "docType": "don_de_nghi", "title": ""},
                                         {"index": 1, "docType": "suc_khoe", "title": ""}]})

    monkeypatch.setattr(attp_attach.ocr, "ocr_per_file", fake_ocr)
    monkeypatch.setattr(attp_attach.client, "chat", fake_chat)

    res = await plan(files, {"splitDocuments": False}, None)

    replaced = res["replaceFiles"]
    assert list(replaced) == ["1"] and replaced["1"]["bytes"] <= 6 * 1024 * 1024
    assert replaced["1"]["name"] == "III. KHAM CAN LAM SANG.pdf"
    assert seen[1]["dataUrl"] != goc  # planner chạy trên bản nén, không bị loại vì quá nặng
    kham = next(i for i in res["attachments"] if i["fileIndex"] == 1)
    assert kham["slotKey"] == "attp_byt_suc_khoe" and kham["componentIndex"] == 4
    assert _fe_row_for(kham, [text + _ROW_TAIL for text in _ROW_TEXTS]) == 3
    # Phải nhận bản gốc ở bước đính (bản nén của extension làm BE không thấy tệp vượt trần cổng).
    assert not attach_compress.allows_compressed_upload(
        registry.get_attach_pipeline("cap-giay-chung-nhan-co-so-du-dieu-kien-an-toan-thuc-pham"))


def test_an_toan_thuc_pham_tach_khong_bo_trang_anh_ocr_rong():
    """Trang LLM gọi là trắng (ảnh chân dung OCR rỗng) không bị bỏ: gộp vào giấy liền trước."""
    from app.pipelines.an_toan_thuc_pham.attach.dinh_kem_tach.planner import giu_moi_trang

    pages = {0: ["Đơn", "", "CCCD"]}
    segments = giu_moi_trang(pages, [{"fileIndex": 0, "pages": [0], "doc": {}},
                                     {"fileIndex": 0, "pages": [2], "doc": {}}])
    assert [s["pages"] for s in segments] == [[0, 1], [2]]


def test_muoi_thu_tuc_bo_y_te_cong_thuong_khai_co_tach_giay_to():
    from app.channels.handfree.procedure_registry import PROCEDURES as TRO_LY
    from app.procedures.registry import get_procedure

    keys = ["cap-giay-chung-nhan-co-so-du-dieu-kien-an-toan-thuc-pham", "cap-chung-chi-hanh-nghe-duoc",
            "cap-gcn-attp-cong-thuong", "cap-gcn-attp-nong-lam-thuy-san",
            "cap-lai-giay-chung-nhan-du-dieu-kien-an-toan-thuc-pham", "cap-moi-giay-phep-hoat-dong-kham-benh-chua-benh",
            "dieu-chinh-giay-phep-hoat-dong-kcb", "cap-lai-giay-phep-hanh-nghe-truoc-2024", "dang-ky-hanh-nghe",
            "cap-gcnkncm-cccm"]
    assert all(get_procedure(k)["supportsSplitDocuments"] is True for k in keys)
    tro_ly = {p["key"]: p for p in TRO_LY}
    assert all(tro_ly[k]["supportsSplitDocuments"] is True for k in keys if k in tro_ly)
    assert len([k for k in keys if k in tro_ly]) == 9  # GCNKNCM chưa lên trợ lý
