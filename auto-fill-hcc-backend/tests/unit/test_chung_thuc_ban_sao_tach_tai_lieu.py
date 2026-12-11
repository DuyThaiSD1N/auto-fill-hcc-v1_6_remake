"""Chứng thực bản sao — hai chế độ đính kèm: gộp (giữ nguyên file) và tách tài liệu (splitDocuments)."""

import base64
import re

from app.pipelines.chung_thuc_ban_sao.attach import planner, preserve_prompt, prompt
from app.pipelines.chung_thuc_ban_sao.attach.planner import _clean_document_name, _unique_document_name
from app.process.schemas import FileItem
from app.procedures.registry import PROCEDURES


def _pages(*texts: str) -> str:
    total = len(texts)
    return "\n".join(f"───── Trang {i}/{total} ─────\n{text}" for i, text in enumerate(texts, 1))


_BUNDLE_PAGES = (
    "BẰNG TỐT NGHIỆP CAO ĐẲNG Cho: Tổng Thị Xuân Thanh Số hiệu: 00250943",
    "CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM BẰNG TỐT NGHIỆP CAO ĐẲNG",
    "CHỨNG CHỈ ỨNG DỤNG CÔNG NGHỆ THÔNG TIN CƠ BẢN Cấp cho: Tổng Thị Xuân Thanh",
    "",
    "BẰNG CỬ NHÂN Cho: Bà Tổng Thị Xuân Thanh Số hiệu: TTN.CN. 005834",
    "CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM BẰNG CỬ NHÂN",
    "BẰNG CỬ NHÂN Cho: Bà Tổng Thị Xuân Thanh Số hiệu: TTN.CN. 005834",
    "CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM BẰNG CỬ NHÂN",
)

# Kết quả LLM tách đúng theo prompt: bìa đi cùng giấy tờ, trang trắng riêng, bản quét lặp khác logicalKey.
_SPLIT_SEGMENTS = [
    {"fileIndex": 0, "pageFrom": 1, "pageTo": 2, "detectedType": "Bằng tốt nghiệp",
     "documentName": "Bằng tốt nghiệp cao đẳng", "subjectName": "Tổng Thị Xuân Thanh",
     "logicalKey": "bang-cd-00250943"},
    {"fileIndex": 0, "pageFrom": 3, "pageTo": 3, "detectedType": "Chứng chỉ",
     "documentName": "Chứng chỉ ứng dụng CNTT cơ bản", "subjectName": "Tổng Thị Xuân Thanh",
     "logicalKey": "chung-chi-cntt"},
    {"fileIndex": 0, "pageFrom": 4, "pageTo": 4, "detectedType": "Trang trắng",
     "documentName": "Trang trắng", "logicalKey": ""},
    {"fileIndex": 0, "pageFrom": 5, "pageTo": 6, "detectedType": "Bằng cử nhân",
     "documentName": "Bằng cử nhân", "subjectName": "Tổng Thị Xuân Thanh",
     "logicalKey": "bang-cn-005834"},
    {"fileIndex": 0, "pageFrom": 7, "pageTo": 8, "detectedType": "Bằng cử nhân",
     "documentName": "Bằng cử nhân", "subjectName": "Tổng Thị Xuân Thanh",
     "logicalKey": "bang-cn-005834-ban-2"},
]

_PRESERVE_SEGMENTS = [
    {"fileIndex": 0, "pageFrom": 1, "pageTo": 8, "detectedType": "Hồ sơ tổng hợp",
     "documentName": "Hồ sơ chứng thực", "subjectName": "", "identityNumber": "", "logicalKey": ""},
]


def _files(name: str = "Thanh.pdf") -> list[FileItem]:
    return [FileItem(name=name, type="application/pdf", dataUrl="data:application/pdf;base64,AA==", role="doc")]


def _patch(monkeypatch, pages: tuple[str, ...], split_segments: list[dict], calls: list[str] | None = None):
    async def fake_ocr(_files):
        return [{"name": "Thanh.pdf", "text": _pages(*pages)}]

    async def fake_split(_documents):
        if calls is not None:
            calls.append("split")
        return split_segments

    async def fake_preserve(_documents):
        if calls is not None:
            calls.append("preserve")
        return _PRESERVE_SEGMENTS

    monkeypatch.setattr(planner.ocr, "ocr_per_file", fake_ocr)
    monkeypatch.setattr(planner, "_classify_documents_with_llm", fake_split)
    monkeypatch.setattr(planner, "_classify_source_files_with_llm", fake_preserve)
    monkeypatch.setattr(planner, "_pdf_page_count", lambda _file: len(pages))


def _pages_of(item: dict, page_count: int) -> list[int]:
    pages: list[int] = []
    for source in item.get("sourceSegments") or [{"fileIndex": item["fileIndex"], "pageIndexes": None}]:
        indexes = source.get("pageIndexes")
        pages.extend(range(page_count) if indexes is None else indexes)
    return pages


def test_registry_bat_co_tach_tai_lieu_cho_chung_thuc_ban_sao():
    entry = next(p for p in PROCEDURES if p["key"] == "chung-thuc-ban-sao")
    assert entry["supportsSplitDocuments"] is True


async def test_khong_gui_option_hoac_tat_tach_thi_giu_nguyen_file(monkeypatch):
    calls: list[str] = []
    _patch(monkeypatch, _BUNDLE_PAGES, _SPLIT_SEGMENTS, calls)

    # Extension cũ không gửi splitDocuments; "tách hồ sơ" (splitMode) không phải tách tài liệu.
    for options in (None, {"splitDocuments": False}, {"splitMode": True}):
        result = await planner.plan(_files(), options=options)
        assert len(result["attachments"]) == 1
        assert result["attachments"][0]["documentName"] == "Hồ sơ chứng thực"
        assert "sourceSegments" not in result["attachments"][0]
        assert result["extracted"]["documentPromptMode"] == "preserve"
    assert calls == ["preserve"] * 3


async def test_tach_tai_lieu_bia_di_cung_giay_to_bo_trang_trang_ban_quet_lap_thanh_2_tai_lieu(monkeypatch):
    _patch(monkeypatch, _BUNDLE_PAGES, _SPLIT_SEGMENTS)

    result = await planner.plan(_files(), options={"splitDocuments": True})
    items = result["attachments"]

    assert [_pages_of(item, 8) for item in items] == [[0, 1], [2], [4, 5], [6, 7]]
    names = [item["documentName"] for item in items]
    assert len(set(names)) == 4, "bản quét lặp là tài liệu riêng, tên được khử trùng"
    assert names[2].startswith("Bằng cử nhân") and names[3].startswith("Bằng cử nhân")

    assert items[0]["target"] == "existing" and items[0]["componentIndex"] == 1
    assert all(item["target"] == "new" and item["needsAddComponent"] for item in items[1:])

    blank = [row for row in result["extracted"]["classified"] if row["pageFrom"] == 4]
    assert blank == [{**blank[0], "target": "skipped", "detectedType": "Trang trắng"}]


async def test_tach_tai_lieu_khong_bo_sot_trang_co_noi_dung(monkeypatch):
    _patch(monkeypatch, _BUNDLE_PAGES, _SPLIT_SEGMENTS)

    result = await planner.plan(_files(), options={"splitDocuments": True})
    covered = sorted(page for item in result["attachments"] for page in _pages_of(item, 8))

    assert covered == [0, 1, 2, 4, 5, 6, 7]


async def test_trang_llm_goi_trang_trang_ma_ocr_co_chu_van_duoc_dinh_vao_giay_lien_truoc(monkeypatch):
    pages = list(_BUNDLE_PAGES)
    pages[3] = "Dấu xác nhận mặt sau"
    _patch(monkeypatch, tuple(pages), _SPLIT_SEGMENTS)

    result = await planner.plan(_files(), options={"splitDocuments": True})
    covered = sorted(page for item in result["attachments"] for page in _pages_of(item, 8))

    assert covered == list(range(8))
    chung_chi = next(i for i in result["attachments"] if 2 in _pages_of(i, 8))
    assert _pages_of(chung_chi, 8) == [2, 3]
    assert all(row.get("target") != "skipped" for row in result["extracted"]["classified"])


async def test_file_toan_trang_trang_van_duoc_dinh_nguyen_file(monkeypatch):
    pages = ("", "")
    segments = [{"fileIndex": 0, "pageFrom": 1, "pageTo": 2, "detectedType": "Trang trắng",
                 "documentName": "Trang trắng"}]
    _patch(monkeypatch, pages, segments)

    result = await planner.plan(_files("anh.pdf"), options={"splitDocuments": True})

    assert len(result["attachments"]) == 1
    assert "sourceSegments" not in result["attachments"][0]
    assert result["attachments"][0]["target"] == "existing"


# req_c5e7b325c6e5: Giấy ra viện (1 mặt) + Giấy chứng nhận phẫu thuật tờ gấp, mặt trong quét TRƯỚC bìa.
_PHAU_THUAT_PAGES = (
    "BV ĐA KHOA TTH QUẢNG BÌNH GIẤY RA VIỆN Họ tên người bệnh: HOÀNG THỊ MAI "
    "Phương pháp điều trị: Phẫu thuật lấy thai lần hai trở lên BSCKI Lê Văn Nam",
    "CÁCH THỨC PHẪU THUẬT KHÁM LẠI Vào bụng đường vết mổ cũ Mất máu khoảng 400ml "
    "Phân loại vết mổ GIÁM ĐỐC TRƯỞNG KHOA BSCKI. Lê Văn Nam",
    "NHỮNG LẦN VÀO VIỆN SAU MS: 04/ BV -01 Giấy chứng nhận phẫu thuật BV ĐA KHOA TTH QUẢNG BÌNH "
    "Chứng nhận Ông/Bà: HOÀNG THỊ MAI Đã phẫu thuật",
)


def _phau_thuat_segments(ra_vien: tuple[int, int], phau_thuat: tuple[int, int]) -> list[dict]:
    return [
        {"fileIndex": 0, "pageFrom": ra_vien[0], "pageTo": ra_vien[1], "detectedType": "Giấy ra viện",
         "documentName": "Giấy ra viện Hoàng Thị Mai", "subjectName": "HOÀNG THỊ MAI",
         "logicalKey": "giay-ra-vien-hoang-thi-mai"},
        {"fileIndex": 0, "pageFrom": phau_thuat[0], "pageTo": phau_thuat[1],
         "detectedType": "Giấy chứng nhận phẫu thuật", "documentName": "GCN phẫu thuật Hoàng Thị Mai",
         "subjectName": "HOÀNG THỊ MAI", "logicalKey": "gcn-phau-thuat-hoang-thi-mai"},
    ]


async def test_mat_trong_gcn_phau_thuat_bi_ghep_vao_giay_ra_vien_thi_chuyen_ve_gcn(monkeypatch):
    # LLM trả Giấy ra viện 1–2, GCN phẫu thuật 3 (đúng như trace) → planner sửa thành 1 và 2–3.
    _patch(monkeypatch, _PHAU_THUAT_PAGES, _phau_thuat_segments((1, 2), (3, 3)))

    result = await planner.plan(_files("scan.pdf"), options={"splitDocuments": True})
    items = result["attachments"]

    assert [_pages_of(item, 3) for item in items] == [[0], [1, 2]]
    assert items[0]["documentName"].startswith("Giấy ra viện")
    assert items[1]["documentName"].startswith("GCN phẫu thuật")


async def test_llm_tach_dung_gcn_phau_thuat_thi_giu_nguyen(monkeypatch):
    _patch(monkeypatch, _PHAU_THUAT_PAGES, _phau_thuat_segments((1, 1), (2, 3)))

    result = await planner.plan(_files("scan.pdf"), options={"splitDocuments": True})

    assert [_pages_of(item, 3) for item in result["attachments"]] == [[0], [1, 2]]


async def test_trang_co_chu_phau_thuat_cua_chinh_giay_ra_vien_khong_bi_chuyen(monkeypatch):
    # Trang 2 là trang tiếp của giấy ra viện (ghi phương pháp phẫu thuật) — không phải mặt trong của mẫu
    # GCN phẫu thuật nên giữ nguyên cách LLM chia.
    pages = (
        _PHAU_THUAT_PAGES[0],
        "Phương pháp điều trị: Phẫu thuật lấy thai. Ghi chú: Tái khám theo hẹn",
        _PHAU_THUAT_PAGES[2],
    )
    _patch(monkeypatch, pages, _phau_thuat_segments((1, 2), (3, 3)))

    result = await planner.plan(_files("scan.pdf"), options={"splitDocuments": True})

    assert [_pages_of(item, 3) for item in result["attachments"]] == [[0, 1], [2]]


def test_prompt_tach_noi_trang_khong_tieu_de_theo_noi_dung_ke_ca_giay_trang_sau():
    text = prompt.SYSTEM_PROMPT
    assert "CÁCH THỨC PHẪU THUẬT" in text and "NHỮNG LẦN VÀO VIỆN SAU" in text
    assert "giấy ở trang SAU" in text


def test_prompt_tach_co_quy_tac_bia_ban_quet_lap_va_trang_trang():
    text = prompt.SYSTEM_PROMPT
    assert "BẰNG CỬ NHÂN" in text and "liền kề" in text
    assert '"-ban-2"' in text
    assert '"Trang trắng"' in text
    assert "Không\n    gọi là trang trắng chỉ vì OCR khó đọc" in text


# ── Đặt tên: tên hiện thành TÊN THÀNH PHẦN + TÊN FILE trên cổng, ô chỉ nhận 50 ký tự ──


def test_ten_co_dau_gach_cheo_khong_mat_phan_dau():
    # "/" trong mốc "Quý I/2026" từng làm Path.stem cắt còn "2026 …" — mất hẳn loại giấy.
    name = _unique_document_name("Bản tự ĐG XL Quý I/2026 Thảo", set(), "x")
    assert name == "Bản tự ĐG XL Quý I-2026 Thảo"
    assert _clean_document_name("QĐ 398/QĐ-BVĐKT giao nhiệm vụ") == "QĐ 398-QĐ-BVĐKT giao nhiệm vụ"


def test_ten_qua_dai_giu_loai_giay_va_moc_khi_cat():
    name = _unique_document_name("Phiếu theo dõi đánh giá viên chức Quý I/2026 Nguyễn Thị Thu Thảo", set(), "x")
    assert len(name) <= 50
    assert name.startswith("Phiếu theo dõi đánh giá viên chức Quý I-2026")


def test_ca_hai_prompt_co_quy_tac_dat_ten_ngan_du_nghia():
    for text in (prompt.SYSTEM_PROMPT, preserve_prompt.SYSTEM_PROMPT):
        assert "<document_name_rules>" in text
        assert "TỐI ĐA 40 ký tự" in text
        assert "TUYỆT ĐỐI không bỏ loại giấy hoặc mốc phân biệt" in text


def test_vi_du_dat_ten_trong_prompt_dung_luat_cua_chinh_no():
    examples = re.findall(r'→ "([^"]+)"', prompt.DOCUMENT_NAME_RULES)
    assert len(examples) >= 5
    for example in examples:
        assert len(example) <= 40, example
        assert "/" not in example, example
        assert not re.search(r"\s\d+$", example), f"không được kết thúc bằng số đứng riêng: {example}"
        assert _clean_document_name(example) == example, example


def test_giay_to_don_le_ten_41_den_50_ky_tu_khong_bi_thay_bang_ho_so_chung_thuc():
    """Trace req_07ac12a8f7f9: phụ lục văn bằng 2 trang ra "Hồ sơ chứng thực" vì tên LLM vượt 40 ký tự."""
    name = "Phụ lục văn bằng cử nhân Nguyễn Minh Hiếu"  # 41 ký tự
    preserved = planner._preserve_source_file_segments(
        [{"fileIndex": 0, "pageFrom": 1, "pageTo": 2, "detectedType": "Phụ lục văn bằng",
          "documentName": name, "logicalKey": "phu-luc-van-bang"}],
        [{"name": "phu luc hieu.pdf"}], {0: {"pageCount": 2}},
        is_identity_segment=lambda _s: False, long_name_fallback="Hồ sơ chứng thực",
    )
    assert preserved[0]["documentName"] == name
    assert len(_unique_document_name(preserved[0]["documentName"], set(), "x")) <= 50


def test_file_hon_hop_ten_dai_van_ve_ten_nhom():
    preserved = planner._preserve_source_file_segments(
        [{"fileIndex": 0, "pageFrom": 1, "pageTo": 1, "detectedType": "Căn cước công dân", "logicalKey": "cccd-a"},
         {"fileIndex": 0, "pageFrom": 2, "pageTo": 2, "detectedType": "Giấy khai sinh",
          "documentName": "Giấy khai sinh và căn cước công dân của Nguyễn Văn A", "logicalKey": "ks-a"}],
        [{"name": "gop.pdf"}], {0: {"pageCount": 2}},
        is_identity_segment=lambda s: s.get("detectedType") == "Căn cước công dân",
        long_name_fallback="Hồ sơ chứng thực",
    )
    assert preserved[0]["documentName"] == "Hồ sơ chứng thực"


def _patch_files(monkeypatch, ocr_rows: list[dict], segments: list[dict]):
    async def fake_ocr(_files):
        return ocr_rows

    async def fake_llm(_documents):
        return segments

    monkeypatch.setattr(planner.ocr, "ocr_per_file", fake_ocr)
    monkeypatch.setattr(planner, "_classify_documents_with_llm", fake_llm)
    monkeypatch.setattr(planner, "_classify_source_files_with_llm", fake_llm)
    monkeypatch.setattr(planner, "_pdf_page_count", lambda _file: 1)


def _named(*names: str) -> list[FileItem]:
    # Nội dung giả theo tên: tệp khác tên là tệp khác (planner bỏ tệp trùng nội dung byte).
    return [FileItem(name=n, type="application/pdf",
                     dataUrl="data:application/pdf;base64," + base64.b64encode(n.encode()).decode(), role="doc")
            for n in names]


async def test_tep_scan_trang_bi_bo_qua_ca_hai_che_do_va_bao_can_bo(monkeypatch):
    """Trace req_9fa8b22768d5: scan_0001.pdf OCR chỉ ra "2" → trước đây vẫn đính thành "scan_0001 pdf trang 1"."""
    _patch_files(
        monkeypatch,
        [{"name": "ks.pdf", "text": "GIẤY KHAI SINH Họ và tên Nguyễn Văn A"}, {"name": "scan_0001.pdf", "text": "2"}],
        [{"fileIndex": 0, "pageFrom": 1, "pageTo": 1, "detectedType": "Giấy khai sinh",
          "documentName": "Giấy khai sinh Nguyễn Văn A"}],
    )
    for options in ({"splitDocuments": True}, {}):
        result = await planner.plan(_named("ks.pdf", "scan_0001.pdf"), options=options)
        assert [i["fileName"] for i in result["attachments"]] == ["ks.pdf"], options
        assert any("scan_0001.pdf" in e and "tệp trắng" in e for e in result["errors"])
        skipped = [c for c in result["extracted"]["classified"] if c["fileName"] == "scan_0001.pdf"]
        assert skipped and all(c["target"] == "skipped" for c in skipped)


async def test_ocr_loi_khong_bi_coi_la_tep_trang(monkeypatch):
    _patch_files(
        monkeypatch,
        [{"name": "ks.pdf", "text": "GIẤY KHAI SINH"}, {"name": "anh.pdf", "text": "", "error": "timeout"}],
        [{"fileIndex": 0, "pageFrom": 1, "pageTo": 1, "detectedType": "Giấy khai sinh", "documentName": "Giấy khai sinh"}],
    )
    result = await planner.plan(_named("ks.pdf", "anh.pdf"), options={"splitDocuments": True})
    assert sorted(i["fileName"] for i in result["attachments"]) == ["anh.pdf", "ks.pdf"]


async def test_moi_tep_deu_trang_thi_van_giu_de_ke_hoach_khong_rong(monkeypatch):
    _patch_files(monkeypatch, [{"name": "a.pdf", "text": "2"}], [])
    result = await planner.plan(_named("a.pdf"), options={"splitDocuments": True})
    assert len(result["attachments"]) == 1


# ── Cấu hình theo tài khoản: phường Lương Tài, Đa Mai, Kinh Bắc (Bắc Ninh) luôn chọn "Chứng thực điện tử" ở cột "Loại chứng thực" ──
def _plan_items():
    return {"attachments": [
        {"fileIndex": 0, "fileName": "a.pdf", "documentName": "Bằng tốt nghiệp", "target": "existing",
         "componentIndex": 1, "needsAddComponent": False},
        {"fileIndex": 1, "fileName": "b.pdf", "documentName": "Học bạ", "target": "new",
         "componentIndex": None, "needsAddComponent": True},
    ]}


def test_luong_tai_da_mai_kinh_bac_gan_chung_thuc_dien_tu_tren_tung_muc():
    from app.pipelines.chung_thuc_ban_sao.attach.stt1_virtual import apply_account_certification_type

    users = (
        {"tinh": "Tỉnh Bắc Ninh", "xa": "Phường Lương Tài"}, {"tinh": "Bắc Ninh", "xa": "Xã Lương Tài"},
        {"tinh": "Tỉnh Bắc Ninh", "xa": "Phường Đa Mai"}, {"tinh": "Tỉnh Bắc Ninh", "xa": "Phường Kinh Bắc"},
    )
    for user in users:
        result = apply_account_certification_type(_plan_items(), user, "chung-thuc-ban-sao")
        # Gắn trên TỪNG mục: tách hồ sơ đa tab thì mỗi tab mang theo cờ của mục mình.
        assert [item["certificationType"] for item in result["attachments"]] == ["Chứng thực điện tử"] * 2


def test_tai_khoan_khac_hoac_thu_tuc_khac_khong_gan_va_go_co_cu():
    from app.pipelines.chung_thuc_ban_sao.attach.stt1_virtual import apply_account_certification_type

    cases = [
        ({"tinh": "Tỉnh Bắc Ninh", "xa": "Phường Tiên Du"}, "chung-thuc-ban-sao"),
        ({"tinh": "Tỉnh Khánh Hòa", "xa": "Phường Đa Mai"}, "chung-thuc-ban-sao"),
        ({"tinh": "Tỉnh Bắc Ninh", "xa": "Phường Lương Tài Mẫu"}, "chung-thuc-ban-sao"),
        ({"tinh": "Tỉnh Khánh Hòa", "xa": "Phường Lương Tài"}, "chung-thuc-ban-sao"),
        ({"tinh": "Tỉnh Bắc Ninh", "xa": "Phường Lương Tài"}, "chung-thuc-chu-ky"),
        (None, "chung-thuc-ban-sao"),
    ]
    for user, procedure in cases:
        plan = _plan_items()
        plan["attachments"][0]["certificationType"] = "Chứng thực giấy"
        result = apply_account_certification_type(plan, user, procedure)
        assert all("certificationType" not in item for item in result["attachments"]), (user, procedure)


def test_response_model_giu_certification_type():
    from app.attachments.schemas import AttachmentPlanResp

    plan = _plan_items()
    plan["attachments"][1]["certificationType"] = "Chứng thực điện tử"
    dumped = AttachmentPlanResp.model_validate(plan).model_dump(mode="json")
    assert dumped["attachments"][1]["certificationType"] == "Chứng thực điện tử"
    assert dumped["attachments"][0]["certificationType"] is None


# Văn bản + phần "kèm theo" có tiêu đề riêng: LLM hay trả hai mục khác loại giấy nhưng cùng logicalKey.
_KEM_THEO_PAGES = (
    "QUYẾT ĐỊNH Về việc giải thể đơn vị (có danh sách kèm theo)",
    "Điều 3. Quyết định có hiệu lực kể từ ngày ký. Nơi nhận",
    "DANH SÁCH ĐƠN VỊ CHUYỂN GIAO (Kèm theo Quyết định số 12/QĐ)",
    "| STT | Tên đơn vị |",
    "CHỨNG CHỈ TIN HỌC Cấp cho: Nguyễn Văn A",
)


def _kem_theo_segments(key_list: str, key_next: str) -> list[dict]:
    return [
        {"fileIndex": 0, "pageFrom": 1, "pageTo": 2, "detectedType": "Quyết định",
         "documentName": "QĐ 12 giải thể đơn vị", "logicalKey": "qd-12"},
        {"fileIndex": 0, "pageFrom": 3, "pageTo": 4, "detectedType": "Danh sách",
         "documentName": "Danh sách đơn vị chuyển giao", "logicalKey": key_list},
        {"fileIndex": 0, "pageFrom": 5, "pageTo": 5, "detectedType": "Chứng chỉ",
         "documentName": "Chứng chỉ tin học", "subjectName": "Nguyễn Văn A", "logicalKey": key_next},
    ]


async def test_phan_kem_theo_cung_logicalkey_lien_trang_thi_chung_mot_tai_lieu(monkeypatch):
    _patch(monkeypatch, _KEM_THEO_PAGES, _kem_theo_segments("qd-12", "chung-chi-tin-hoc"))

    items = (await planner.plan(_files(), options={"splitDocuments": True}))["attachments"]

    assert [_pages_of(item, 5) for item in items] == [[0, 1, 2, 3], [4]]
    assert items[0]["documentName"].startswith("QĐ 12")


async def test_khac_logicalkey_thi_van_tach_rieng(monkeypatch):
    _patch(monkeypatch, _KEM_THEO_PAGES, _kem_theo_segments("danh-sach-12", "chung-chi-tin-hoc"))

    items = (await planner.plan(_files(), options={"splitDocuments": True}))["attachments"]

    assert [_pages_of(item, 5) for item in items] == [[0, 1], [2, 3], [4]]


async def test_cung_logicalkey_nhung_khong_lien_trang_thi_khong_gop_theo_luat_lien_trang(monkeypatch):
    """Luật mới chỉ nối đoạn LIỀN TRANG; giấy khác loại chen giữa thì vẫn theo khoá nhóm cũ (có loại giấy)."""
    segments = [
        {"fileIndex": 0, "pageFrom": 1, "pageTo": 2, "detectedType": "Quyết định",
         "documentName": "QĐ 12 giải thể đơn vị", "logicalKey": "qd-12"},
        {"fileIndex": 0, "pageFrom": 3, "pageTo": 3, "detectedType": "Chứng chỉ",
         "documentName": "Chứng chỉ tin học", "subjectName": "Nguyễn Văn A", "logicalKey": "chung-chi-tin-hoc"},
        {"fileIndex": 0, "pageFrom": 4, "pageTo": 5, "detectedType": "Danh sách",
         "documentName": "Danh sách đơn vị chuyển giao", "logicalKey": "qd-12"},
    ]
    _patch(monkeypatch, _KEM_THEO_PAGES, segments)

    items = (await planner.plan(_files(), options={"splitDocuments": True}))["attachments"]

    assert [_pages_of(item, 5) for item in items] == [[0, 1], [2], [3, 4]]
