"""2.000942 Cấp bản sao có chứng thực từ bản chính hợp đồng, giao dịch đã được chứng thực.

Dùng lại planner chứng thực bản sao (OCR + một lượt LLM, tách / không tách theo `splitDocuments`), chỉ khác bảng dòng:
STT1 có sẵn là giấy tùy thân của người yêu cầu, giấy khác thêm thành phần hồ sơ mới.
"""
import json
from pathlib import Path

from app.pipelines.cap_ban_sao_chung_thuc_tu_ban_chinh_hop_dong_giao_dich.attach import planner
from app.pipelines.chung_thuc_ban_sao.attach import planner as ban_sao
from app.process.schemas import FileItem
from app.procedures.registry import PROCEDURES, get_attach_pipeline

KEY = "cap-ban-sao-chung-thuc-tu-ban-chinh-hop-dong-giao-dich"

_CCCD_FRONT = (
    "CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM CĂN CƯỚC CÔNG DÂN Số: 044090001234 Họ và tên: NGUYỄN VĂN AN "
    "Ngày sinh: 01/01/1990 Có giá trị đến: 01/01/2030"
)
_CCCD_BACK = "Đặc điểm nhận dạng: nốt ruồi CỤC TRƯỞNG CỤC CẢNH SÁT IDVNM0900012345044090001234<<1"
_HOP_DONG_1 = "HỢP ĐỒNG CHUYỂN NHƯỢNG QUYỀN SỬ DỤNG ĐẤT Bên A: Nguyễn Văn An Bên B: Trần Thị Bình"
_HOP_DONG_2 = "Điều 5. Cam kết của các bên ... LỜI CHỨNG CỦA NGƯỜI THỰC HIỆN CHỨNG THỰC"


def _pages(*texts: str) -> str:
    total = len(texts)
    return "\n".join(f"───── Trang {i}/{total} ─────\n{text}" for i, text in enumerate(texts, 1))


def _file(name: str) -> FileItem:
    return FileItem(name=name, type="application/pdf", dataUrl=f"data:application/pdf;base64,{name.encode().hex()}",
                    role="doc")


def _patch(monkeypatch, texts_by_name: dict[str, tuple[str, ...]], split=None, preserve=None, calls=None):
    async def fake_ocr(files):
        return [{"name": f["name"], "text": _pages(*texts_by_name[f["name"]])} for f in files]

    async def fake_split(_documents):
        if calls is not None:
            calls.append("split")
        if isinstance(split, Exception):
            raise split
        return split or []

    async def fake_preserve(_documents):
        if calls is not None:
            calls.append("preserve")
        return preserve or []

    monkeypatch.setattr(ban_sao.ocr, "ocr_per_file", fake_ocr)
    monkeypatch.setattr(ban_sao, "_classify_documents_with_llm", fake_split)
    monkeypatch.setattr(ban_sao, "_classify_source_files_with_llm", fake_preserve)
    monkeypatch.setattr(ban_sao, "_pdf_page_count", lambda file: len(texts_by_name[file["name"]]))


def _pages_of(item: dict, page_count: int) -> list[tuple[int, int]]:
    pages: list[tuple[int, int]] = []
    for source in item.get("sourceSegments") or [{"fileIndex": item["fileIndex"], "pageIndexes": None}]:
        indexes = source.get("pageIndexes")
        pages.extend((source["fileIndex"], p) for p in (range(page_count) if indexes is None else indexes))
    return pages


_BUNDLE = (_HOP_DONG_1, _HOP_DONG_2, _CCCD_FRONT, _CCCD_BACK)
_BUNDLE_SPLIT = [
    {"fileIndex": 0, "pageFrom": 1, "pageTo": 2, "detectedType": "Hợp đồng",
     "documentName": "HĐ chuyển nhượng QSDĐ An", "subjectName": "", "logicalKey": "hd-cn-qsdd"},
    {"fileIndex": 0, "pageFrom": 3, "pageTo": 3, "detectedType": "Căn cước công dân",
     "documentName": "CCCD Nguyễn Văn An", "subjectName": "Nguyễn Văn An", "identityNumber": "044090001234",
     "logicalKey": "cccd-044090001234"},
    {"fileIndex": 0, "pageFrom": 4, "pageTo": 4, "detectedType": "Căn cước công dân",
     "documentName": "CCCD Nguyễn Văn An", "subjectName": "Nguyễn Văn An", "identityNumber": "",
     "logicalKey": "cccd-044090001234"},
]


def test_registry_khai_dung_key_link_va_co_tach_giay_to():
    entry = next(p for p in PROCEDURES if p["key"] == KEY)
    assert entry["detect"]["urlIncludes"] == ["maThuTuc=2.000942"]
    assert entry["mode"] == "attach"
    assert entry["supportsSplitDocuments"] is True
    assert get_attach_pipeline(KEY) is planner.plan

    links = json.loads(
        (Path(__file__).resolve().parents[2] / "app/procedures/data/ke_khai_links.json").read_text(encoding="utf-8")
    )
    rows = links["links"] if isinstance(links, dict) else links
    link = next(row for row in rows if row["key"] == KEY)
    assert link["code"] == "2.000942"


async def test_tach_giay_to_cccd_hai_mat_vao_stt1_hop_dong_them_dong_khong_sot_trang(monkeypatch):
    calls: list[str] = []
    _patch(monkeypatch, {"ho-so.pdf": _BUNDLE}, split=_BUNDLE_SPLIT, calls=calls)

    result = await planner.plan([_file("ho-so.pdf")], options={"splitDocuments": True})
    items = result["attachments"]

    assert calls == ["split"]
    assert len(items) == 2
    stt1, hop_dong = items
    assert stt1["target"] == "existing" and stt1["componentIndex"] == 1
    assert stt1["componentName"] == planner.IDENTITY_COMPONENT
    assert stt1["needsAddComponent"] is False
    assert stt1["detectedType"] == "Căn cước công dân"
    assert _pages_of(stt1, 4) == [(0, 2), (0, 3)], "ghép mặt trước + mặt sau CCCD"

    assert hop_dong["target"] == "new" and hop_dong["needsAddComponent"] is True
    assert hop_dong["componentIndex"] is None
    assert hop_dong["componentName"] == hop_dong["documentName"]
    assert _pages_of(hop_dong, 4) == [(0, 0), (0, 1)]

    covered = sorted(page for item in items for page in _pages_of(item, 4))
    assert covered == [(0, 0), (0, 1), (0, 2), (0, 3)]
    assert result["extracted"]["identityRowFilled"] is True
    assert planner.NO_IDENTITY_WARNING not in result["errors"]
    rows = {row["pageFrom"]: row for row in result["extracted"]["classified"]}
    assert rows[3]["target"] == "existing" and rows[3]["componentIndex"] == 1
    assert rows[1]["target"] == "new"


async def test_tat_tach_dinh_nguyen_tep_cccd_vao_stt1(monkeypatch):
    calls: list[str] = []
    preserve = [
        {"fileIndex": 0, "pageFrom": 1, "pageTo": 2, "detectedType": "Hợp đồng",
         "documentName": "HĐ chuyển nhượng QSDĐ An"},
        {"fileIndex": 1, "pageFrom": 1, "pageTo": 1, "detectedType": "Căn cước công dân",
         "documentName": "CCCD Nguyễn Văn An", "subjectName": "Nguyễn Văn An", "identityNumber": "044090001234"},
    ]
    _patch(monkeypatch, {"hop-dong.pdf": (_HOP_DONG_1, _HOP_DONG_2), "cccd.pdf": (_CCCD_FRONT,)},
           preserve=preserve, calls=calls)

    for options in (None, {"splitDocuments": False}):
        calls.clear()
        result = await planner.plan([_file("hop-dong.pdf"), _file("cccd.pdf")], options=options)
        items = result["attachments"]

        assert calls == ["preserve"]
        assert [item["fileName"] for item in items] == ["cccd.pdf", "hop-dong.pdf"]
        assert items[0]["target"] == "existing" and items[0]["componentIndex"] == 1
        assert items[0]["componentName"] == planner.IDENTITY_COMPONENT
        assert items[1]["target"] == "new" and items[1]["needsAddComponent"] is True
        assert all("sourceSegments" not in item for item in items), "đính nguyên tệp"
        assert result["extracted"]["documentPromptMode"] == "preserve"


async def test_tach_loi_llm_quay_ve_dinh_nguyen_tep(monkeypatch):
    _patch(monkeypatch, {"ho-so.pdf": _BUNDLE}, split=RuntimeError("LLM 502"))

    result = await planner.plan([_file("ho-so.pdf")], options={"splitDocuments": True})
    items = result["attachments"]

    assert len(items) == 1
    assert "sourceSegments" not in items[0], "không tách được thì đính nguyên tệp"
    assert items[0]["target"] == "existing" and items[0]["componentIndex"] == 1
    assert any("attachment_agent" in error for error in result["errors"])


async def test_khong_co_giay_tuy_than_giay_dau_vao_stt1_va_bao_can_bo(monkeypatch):
    preserve = [
        {"fileIndex": 0, "pageFrom": 1, "pageTo": 2, "detectedType": "Hợp đồng",
         "documentName": "HĐ chuyển nhượng QSDĐ An"},
    ]
    _patch(monkeypatch, {"hop-dong.pdf": (_HOP_DONG_1, _HOP_DONG_2)}, preserve=preserve)

    result = await planner.plan([_file("hop-dong.pdf")])

    assert len(result["attachments"]) == 1
    assert result["attachments"][0]["target"] == "existing"
    assert result["attachments"][0]["componentName"] == planner.IDENTITY_COMPONENT
    assert planner.NO_IDENTITY_WARNING in result["errors"]
    assert result["extracted"]["identityRowFilled"] is False


async def test_ho_chieu_cung_la_giay_tuy_than_cua_stt1(monkeypatch):
    preserve = [
        {"fileIndex": 0, "pageFrom": 1, "pageTo": 1, "detectedType": "Hợp đồng",
         "documentName": "HĐ mua bán xe Bình"},
        {"fileIndex": 1, "pageFrom": 1, "pageTo": 1, "detectedType": "Hộ chiếu",
         "documentName": "Hộ chiếu Trần Thị Bình"},
    ]
    _patch(monkeypatch, {"hd.pdf": (_HOP_DONG_1,), "hc.pdf": ("PASSPORT HỘ CHIẾU Số C1234567 Trần Thị Bình",)},
           preserve=preserve)

    result = await planner.plan([_file("hd.pdf"), _file("hc.pdf")])

    assert result["attachments"][0]["fileName"] == "hc.pdf"
    assert result["attachments"][0]["componentIndex"] == 1
    assert result["attachments"][1]["target"] == "new"


async def test_co_bo_can_cuoc_cua_handfree_ban_sao_khong_bo_cccd_o_thu_tuc_nay(monkeypatch):
    preserve = [
        {"fileIndex": 0, "pageFrom": 1, "pageTo": 1, "detectedType": "Căn cước công dân",
         "documentName": "CCCD Nguyễn Văn An", "identityNumber": "044090001234"},
    ]
    _patch(monkeypatch, {"cccd.pdf": (_CCCD_FRONT,)}, preserve=preserve)

    result = await planner.plan(
        [_file("cccd.pdf")],
        options={"excludeIdentityDocuments": True, "identityFileNames": ["cccd.pdf"]},
    )

    assert [item["fileName"] for item in result["attachments"]] == ["cccd.pdf"]
    assert result["attachments"][0]["componentIndex"] == 1


def test_ten_hop_dong_nhac_cccd_khong_bi_nhan_la_giay_tuy_than():
    assert not planner._is_identity({"detectedType": "Hợp đồng", "documentName": "HĐ ủy quyền kèm CCCD"})
    assert planner._is_identity({"detectedType": "Tài liệu chứng thực", "documentName": "CCCD Nguyễn Văn An"})
    assert not planner._is_identity({"detectedType": "Tài liệu chứng thực", "documentName": "Văn bản có CCCD"})


def test_tro_ly_khai_cung_key_attach_only_tu_phap_toan_quoc():
    from app.channels.handfree import procedure_registry as handfree
    from app.channels.handfree.chat.procedure_picker.prompt import PROCEDURE_HINTS
    from app.channels.handfree.chat.script_mong import PROCEDURE_HMONG

    proc = handfree.get_procedure(KEY)
    signature = handfree.get_procedure("chung-thuc-chu-ky")
    core = next(p for p in PROCEDURES if p["key"] == KEY)
    assert proc["label"] == core["label"]
    assert "maThuTuc=2.000942" in proc["detect"]["urlIncludes"]
    assert proc["keKhaiUrl"].endswith("019d2bfd-95d6-778f-889b-e3045003fa5e")
    assert proc["mode"] == "attach" and proc["flowProfile"] == "tu-phap"
    assert proc["requiresConsent"] is False and proc["ownerInfo"]["enabled"] is False
    assert proc["guidedSteps"] == signature["guidedSteps"]
    assert proc["supportsSplitDocuments"] is True
    assert [doc["key"] for doc in proc["requiredDocs"]] == ["cccd", "khac"]
    assert "provinceOnly" not in proc
    assert handfree._HOAN_THIEN_THEO_TINH[KEY] is handfree._TAT_CA
    assert PROCEDURE_HINTS[KEY]
    assert PROCEDURE_HMONG[KEY]
