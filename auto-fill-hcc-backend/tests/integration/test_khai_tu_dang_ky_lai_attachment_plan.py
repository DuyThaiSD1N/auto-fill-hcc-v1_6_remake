import json

from app.pipelines.khai_tu_dang_ky_lai.attach import planner
from app.pipelines.khai_tu_dang_ky_lai.attach.prompt import SYSTEM_PROMPT, build_user_prompt
from app.process.schemas import FileItem
from app.procedures.registry import get_attach_pipeline, get_procedure


def _file(name):
    return FileItem(name=name, type="application/pdf", dataUrl="data:application/pdf;base64,AAA", role="doc")


def _session():
    return {
        "request_id": "req_khai_tu_dang_ky_lai_attach",
        "procedure": "khai-tu-dang-ky-lai",
        "fields": [
            {"name": "HoVaTenC", "value": "TRỊNH THU HÀ"},
            {"name": "HoTen", "value": "TRỊNH THỊ ÉN"},
        ],
    }


async def test_khai_tu_dang_ky_lai_attach_routes_fixed_rows_and_new_components(monkeypatch):
    async def fake_ocr_per_file(files):
        return [
            {
                "name": "to-khai.pdf",
                "text": (
                    "TỜ KHAI ĐĂNG KÝ LẠI KHAI TỬ\n"
                    "Đã chết vào lúc: giờ phút, ngày 27 tháng 4 năm 2008\n"
                    "Giấy chứng tử/Trích lục khai tử số: , quyển số:"
                ),
            },
            {
                "name": "lang-mo.pdf",
                "text": "LĂNG MỘ BÀ TRỊNH THỊ ÉN SINH NĂM 1945 TẠ THẾ 22-03-MẬU TÝ 2008",
            },
            {"name": "cccd.pdf", "text": "CĂN CƯỚC CÔNG DÂN\nSố / No.: 012197004527"},
            {"name": "uy-quyen.pdf", "text": "VĂN BẢN ỦY QUYỀN thực hiện đăng ký lại khai tử"},
        ]

    async def fake_chat(messages, max_tokens, enable_thinking):
        return json.dumps({"documents": []})

    monkeypatch.setattr(planner.ocr, "ocr_per_file", fake_ocr_per_file)
    monkeypatch.setattr(planner.client, "chat", fake_chat)

    res = await planner.plan(
        [_file("to-khai.pdf"), _file("lang-mo.pdf"), _file("cccd.pdf"), _file("uy-quyen.pdf")],
        {},
        _session(),
    )
    items = res["attachments"]

    assert items[0]["target"] == "new"
    assert items[0]["componentName"] == "Tờ khai bản giấy"

    assert items[1]["target"] == "existing"
    assert items[1]["componentIndex"] == 2
    assert "Giấy chứng tử trước đây" in items[1]["componentName"]

    assert items[2]["target"] == "new"
    assert items[2]["componentName"] == "Căn cước công dân"

    assert items[3]["target"] == "existing"
    assert items[3]["componentIndex"] == 3
    assert "Văn bản ủy quyền" in items[3]["componentName"]


async def test_khai_tu_dang_ky_lai_attach_combined_file_follows_llm_type_over_death_keywords(monkeypatch):
    async def fake_ocr_per_file(files):
        return [
            {
                "name": "ho-so-gop.pdf",
                "text": (
                    "CĂN CƯỚC CÔNG DÂN Số / No.: 012197004527\n"
                    "LĂNG MỘ BÀ TRỊNH THỊ ÉN SINH NĂM 1945 TẠ THẾ 2008"
                ),
            }
        ]

    async def fake_chat(messages, max_tokens, enable_thinking):
        return json.dumps({
            "documents": [
                {"index": 0, "docType": "identity", "documentName": "Căn cước công dân"},
            ]
        })

    monkeypatch.setattr(planner.ocr, "ocr_per_file", fake_ocr_per_file)
    monkeypatch.setattr(planner.client, "chat", fake_chat)

    res = await planner.plan([_file("ho-so-gop.pdf")], {}, _session())
    item = res["attachments"][0]

    # LLM-first: LLM đã phân loại file là giấy tùy thân → thành phần mới; dấu hiệu lăng mộ trong
    # OCR chỉ là lưới đỡ khi LLM không trả gì, không được kéo file vào STT2.
    assert res["extracted"]["classified"][0]["source"] == "llm"
    assert item["target"] == "new"
    assert item["componentIndex"] is None
    assert item["needsAddComponent"] is True


_VAN_BAN_XAC_NHAN_CHET = (
    "CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM\n"
    "VĂN BẢN XÁC NHẬN VỀ VIỆC CHẾT\n(Của người làm chứng)\n"
    "1. NGƯỜI LÀM CHỨNG THỨ NHẤT:\n- Họ và tên: Trần Văn Bình Ngày, tháng, năm sinh: 01/01/1970\n"
    "- Số CCCD/Hộ chiếu: 001070000001\n- Quan hệ với người chết: Hàng xóm\n"
    "CHÚNG TÔI XIN XÁC NHẬN:\nÔng/Bà: Lê Thị Mai Sinh ngày: 1920\n"
    "Đã chết vào hồi ... giờ, ngày 5 tháng 3 năm 2001\nNguyên nhân chết: Do tuổi già"
)


async def test_khai_tu_dang_ky_lai_van_ban_xac_nhan_chet_vao_dong_giay_chung_tu(monkeypatch):
    async def fake_ocr_per_file(files):
        return [
            {"name": "xac-nhan-chet.pdf", "text": _VAN_BAN_XAC_NHAN_CHET},
            {"name": "cccd.pdf", "text": "CĂN CƯỚC CÔNG DÂN\nSố / No.: 001196000001\nHọ và tên / Full name:\nNGUYỄN THỊ AN"},
        ]

    async def fake_chat(messages, max_tokens, enable_thinking):
        return json.dumps({"documents": [
            {"index": 0, "docType": "death_proof", "documentName": "Văn bản xác nhận về việc chết", "subjectName": ""},
            {"index": 1, "docType": "identity", "documentName": "Căn cước công dân", "subjectName": "NGUYỄN THỊ AN"},
        ]})

    monkeypatch.setattr(planner.ocr, "ocr_per_file", fake_ocr_per_file)
    monkeypatch.setattr(planner.client, "chat", fake_chat)

    res = await planner.plan([_file("xac-nhan-chet.pdf"), _file("cccd.pdf")], {}, _session())
    first, second = res["attachments"]

    assert first["target"] == "existing"
    assert first["componentIndex"] == 2
    assert "Giấy chứng tử trước đây" in first["componentName"]
    assert first["documentName"] == "Giấy tờ chứng minh sự kiện chết"
    assert res["extracted"]["classified"][0]["docType"] == "death_proof"

    assert second["target"] == "new"
    assert second["componentName"] == "Căn cước công dân An"


async def test_khai_tu_dang_ky_lai_llm_quyet_loai_chu_tren_giay_khong_de(monkeypatch):
    """LLM xếp văn bản là CCCD thì giữ CCCD dù OCR có tiêu đề xác nhận việc chết (luật dò chữ chỉ dự phòng); hai giấy
    cùng vào STT2 thì giấy sau thêm thành phần mới, không mất tệp."""
    async def fake_ocr_per_file(files):
        return [{"name": f["name"], "text": _VAN_BAN_XAC_NHAN_CHET} for f in files]

    async def fake_chat(messages, max_tokens, enable_thinking):
        return json.dumps({"documents": [
            {"index": 0, "docType": "identity", "subjectName": ""},
            {"index": 1, "docType": "death_proof", "documentName": "Giấy chứng tử"},
            {"index": 2, "docType": "death_proof", "documentName": "Thông tin lăng mộ"},
        ]})

    monkeypatch.setattr(planner.ocr, "ocr_per_file", fake_ocr_per_file)
    monkeypatch.setattr(planner.client, "chat", fake_chat)

    res = await planner.plan([_file("a.pdf"), _file("b.pdf"), _file("c.pdf")], {}, _session())
    items = res["attachments"]

    assert [c["source"] for c in res["extracted"]["classified"]] == ["llm", "llm", "llm"]
    assert [(i["fileIndex"], i["target"], i["componentIndex"]) for i in items] == [
        (0, "new", None), (1, "existing", 2), (2, "new", None),
    ]
    assert items[2]["componentName"] == items[2]["documentName"] == "Giấy tờ chứng minh sự kiện chết 2"
    assert items[2]["needsAddComponent"] is True


def test_khai_tu_dang_ky_lai_rule_van_ban_xac_nhan_chet_khong_phai_cccd():
    assert planner._rule_doc_type(_VAN_BAN_XAC_NHAN_CHET) == "death_proof"
    # Tờ khai không có tiêu đề xác nhận việc chết vẫn là tờ khai.
    assert planner._rule_doc_type("TỜ KHAI ĐĂNG KÝ LẠI KHAI TỬ\nĐã chết vào lúc: ngày 1 tháng 1 năm 2001") \
        == "paper_declaration"


def test_khai_tu_dang_ky_lai_registry_has_attachment_pipeline():
    proc = get_procedure("khai-tu-dang-ky-lai")

    assert proc["hasAttachmentStep"] is True
    assert get_attach_pipeline("khai-tu-dang-ky-lai") is not None


def test_khai_tu_dang_ky_lai_attachment_prompt_contract():
    assert "death_proof" in SYSTEM_PROMPT
    assert "LĂNG MỘ" in SYSTEM_PROMPT
    assert "Tờ khai đăng ký lại khai tử bản giấy vẫn là paper_declaration" in SYSTEM_PROMPT
    assert "STT 1" in SYSTEM_PROMPT

    user_prompt = build_user_prompt([{"index": 0, "fileName": "lang-mo.pdf", "text": "LĂNG MỘ"}])
    assert "ocrText" in user_prompt
    assert "LĂNG MỘ" in user_prompt
    assert "fileName" not in user_prompt
    assert "lang-mo.pdf" not in user_prompt
