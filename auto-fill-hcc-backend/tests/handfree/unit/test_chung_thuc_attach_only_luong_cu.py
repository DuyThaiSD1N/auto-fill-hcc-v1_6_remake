"""Nhóm chứng thực attach-only tư pháp: toàn trình như chứng thực chữ ký khi extension khai cờ, luồng cũ khi không.

- Chứng thực văn bản phân chia di sản (2.001406)
- Chứng thực việc sửa đổi, bổ sung, hủy bỏ giao dịch (2.000913)
- Chứng thực văn bản từ chối nhận di sản (2.001016)
- Chứng thực di chúc (2.001019)

Chung cho mọi bản extension: không consent, không hỏi gộp/tách nhiều hồ sơ; planner core chạy mặc định trừ khi
máy quầy bật "Tách giấy tờ" và extension cắt được trang (planner tách từ 03/12/2026). Luồng cũ (bản
chưa khai supportsGuidedSteps/supportsOwnerScan): không bước chủ hồ sơ, không dẫn từng bước.

Mỗi thủ tục phải có BỘ PHÂN LOẠI lúc tải lên: thiếu nó thì bộ phân loại chung (chỉ biết giấy
hộ tịch) dồn mọi tệp vào "Giấy tờ khác", các ô chính mãi "Đã nhận 0 tệp".
"""
import pytest

from app.channels.handfree.chat import flow
from app.channels.handfree.chat import guided_steps as guided
from app.channels.handfree.procedure_registry import get_procedure
from app.upload_session import classifier_registry, classify, llm_classifier

# key → (mã TTHC, uuid DVCQG, các ô checklist theo thứ tự)
CASES = {
    "chung-thuc-phan-chia-di-san": (
        "2.001406", "019d2bfd-9daf-70da-8f48-223498332346", ["so_huu", "du_thao", "khac"],
    ),
    "chung-thuc-sua-doi-bo-sung-huy-bo-giao-dich": (
        "2.000913", "019d2bfd-8e59-72ab-ae1a-a2985865d253",
        ["du_thao", "giao_dich_cu", "so_huu", "khac"],
    ),
    "chung-thuc-tu-choi-nhan-di-san": (
        "2.001016", "019d2bfd-95e6-7578-ba2d-d1b4373cd174", ["du_thao", "so_huu", "khac"],
    ),
    "chung-thuc-di-chuc": (
        "2.001019", "019d2bfd-95f0-7610-845f-c097f144bd55", ["du_thao", "so_huu", "khac"],
    ),
}
KEYS = list(CASES)


def _conv(key, **extra):
    return {
        "_id": f"t-{key}", "state": "attaching", "history": [], "milestones": [],
        "procedure_key": key,
        "client_capabilities": {"supportsSourceSegments": True, "supportsGuidedSteps": True},
        **extra,
    }


@pytest.mark.parametrize("key", KEYS)
def test_khung_attach_only_nhu_chung_thuc_chu_ky(key):
    code, uuid, _ = CASES[key]
    proc = get_procedure(key)
    signature = get_procedure("chung-thuc-chu-ky")
    assert proc["mode"] == "attach" and proc["flowProfile"] == "tu-phap"
    assert proc["requiresConsent"] is False
    assert proc["ownerInfo"]["enabled"] is False
    assert proc["wizard"] == signature["wizard"]
    # Toàn trình y như chứng thực chữ ký: dẫn 4 bước + quét sớm ở bước chủ hồ sơ, không ô "căn cước chủ hồ sơ" riêng.
    assert proc["guidedSteps"] == signature["guidedSteps"]
    assert not proc["guidedSteps"].get("ownerStepDocs")
    conv = _conv(key, client_capabilities={"supportsGuidedSteps": True, "supportsOwnerScan": True})
    assert guided.enabled(conv, proc) is True
    assert guided.owner_scan_enabled(conv, proc) is True
    # Bản extension chưa khai cờ → giữ luồng cũ.
    old = _conv(key, client_capabilities={"supportsSourceSegments": True})
    assert guided.enabled(old, proc) is False and guided.owner_scan_enabled(old, proc) is False
    assert proc["keKhaiUrl"].endswith(uuid)
    assert f"maThuTuc={code}" in proc["detect"]["urlIncludes"]


@pytest.mark.parametrize("key", KEYS)
def test_khong_hoi_gop_tach_nhieu_ho_so(key):
    conv = _conv(key, attachment_preferences={"attachMode": "split"})
    question, preset_split = flow._attach_mode_gate(conv, get_procedure(key), files_count=3)
    assert question is None and preset_split is False
    assert not conv.get("attach_mode"), "máy quầy bật tách hồ sơ cũng không được áp vào thủ tục này"
    assert flow._attach_plan_action(conv, [])["mode"] == "merge"


@pytest.mark.parametrize("key", KEYS)
def test_cai_dat_tach_giay_to_toi_planner_khi_extension_cat_duoc_trang(key):
    """Từ 03/12/2026 bốn thủ tục có planner tách (supportsSplitDocuments): cài đặt "Tách giấy tờ" của máy quầy tới
    planner khi extension cắt được trang; extension không khai supportsSourceSegments thì không gửi (planner chạy
    mặc định). Ô "tách hồ sơ" vẫn không áp (test_khong_hoi_gop_tach_nhieu_ho_so)."""
    assert get_procedure(key)["supportsSplitDocuments"] is True
    conv = _conv(key, attachment_preferences={"splitDocuments": True})
    assert flow._attachment_options(conv)["splitDocuments"] is True
    old = _conv(key, attachment_preferences={"splitDocuments": True}, client_capabilities={"supportsGuidedSteps": True})
    assert "splitDocuments" not in flow._attachment_options(old)


@pytest.mark.parametrize("key", KEYS)
def test_checklist_bam_dong_cua_cong_va_o_khac_cuoi(key):
    docs = get_procedure(key)["requiredDocs"]
    assert [d["key"] for d in docs] == CASES[key][2]
    assert docs[-1]["name"] == "Giấy tờ khác (nếu có)"


@pytest.mark.parametrize("key", KEYS)
def test_cau_scan_khong_noi_ban_sao_khong_phan_loai(key):
    conv = _conv(key, client_capabilities={})
    template = flow._scan_pick_template(conv, get_procedure(key))
    md, _ = flow._fmt(template, doc_name=flow._scan_pick_doc_name(conv))
    assert "bản sao" not in md and "không phân loại" not in md


@pytest.mark.parametrize("key", KEYS)
def test_bo_phan_loai_duoc_nap_va_khop_dung_o(key):
    registered = classifier_registry.get_upload_classifier(key)
    assert registered is not None, "thiếu bộ phân loại → mọi tệp dồn vào Giấy tờ khác"
    assert registered.spec.allowed_keys == set(CASES[key][2])


@pytest.mark.parametrize("key, llm_answer, expected", [
    *[(key, f'{{"doc_key":"{slot}"}}', slot) for key in KEYS for slot in CASES[key][2]],
    # LLM không chắc → KHÔNG đoán theo từ khóa, xếp vào Giấy tờ khác (planner vẫn tách lúc đính).
    *[(key, '{"doc_key":"unknown"}', "khac") for key in KEYS],
])
async def test_phan_loai_luc_tai_len(monkeypatch, key, llm_answer, expected):
    async def fake_ocr(files, **_):
        return [{"name": f["name"], "text": "nội dung giấy tờ"} for f in files]

    async def fake_chat(*_args, **_kw):
        return llm_answer

    monkeypatch.setattr(llm_classifier.ocr, "ocr_per_file", fake_ocr)
    monkeypatch.setattr(llm_classifier.client, "chat", fake_chat)
    out = await classify.classify_files(
        [{"name": "tep.pdf", "type": "application/pdf", "dataUrl": "data:,"}],
        get_procedure(key)["requiredDocs"], [], None, procedure_key=key,
    )
    assert out[0]["doc_key"] == expected


# Cấp bản sao từ sổ gốc (2.000908): cùng khung luồng cũ, nhưng giấy tờ chỉ là hộ tịch + CCCD nên
# KHÔNG có bộ phân loại riêng — khóa ô trùng loại của bộ từ khóa chung.
BAN_SAO_SO_GOC = "cap-ban-sao-so-goc"


def test_cap_ban_sao_so_goc_khung_attach_only():
    proc = get_procedure(BAN_SAO_SO_GOC)
    signature = get_procedure("chung-thuc-chu-ky")
    assert proc["mode"] == "attach" and proc["flowProfile"] == "tu-phap"
    assert proc["requiresConsent"] is False and proc["ownerInfo"]["enabled"] is False
    assert proc["wizard"] == signature["wizard"]
    # Toàn trình y như chứng thực chữ ký (cùng cổng React Bộ Tư pháp, có ô CCCD riêng).
    assert proc["guidedSteps"] == signature["guidedSteps"]
    assert proc["keKhaiUrl"].endswith("019d2bfd-8e5d-72f9-8cf2-c71780251483")
    assert "maThuTuc=2.000908" in proc["detect"]["urlIncludes"]
    assert [d["key"] for d in proc["requiredDocs"]] == ["ho_tich", "cccd", "khac"]
    assert classifier_registry.get_upload_classifier(BAN_SAO_SO_GOC) is None
    conv = _conv(BAN_SAO_SO_GOC, attachment_preferences={"attachMode": "split"})
    question, preset_split = flow._attach_mode_gate(conv, proc, files_count=3)
    assert question is None and preset_split is False


@pytest.mark.parametrize("text, expected", [
    ("CĂN CƯỚC CÔNG DÂN Họ và tên NGUYỄN VĂN A Ngày sinh 01/01/1990", "cccd"),
    ("GIẤY KHAI SINH Họ, chữ đệm, tên: TRẦN THỊ B", "ho_tich"),
    ("GIẤY CHỨNG NHẬN KẾT HÔN Họ, chữ đệm, tên chồng", "ho_tich"),
])
async def test_cap_ban_sao_so_goc_phan_loai_chung(monkeypatch, text, expected):
    async def fake_ocr(files, **_):
        return [{"name": f["name"], "text": text} for f in files]

    async def fake_chat(*_args, **_kw):
        raise AssertionError("bộ từ khóa chung đã nhận ra, không được hỏi LLM")

    monkeypatch.setattr(classify.ocr, "ocr_per_file", fake_ocr)
    monkeypatch.setattr(llm_classifier.client, "chat", fake_chat)
    out = await classify.classify_files(
        [{"name": "tep.jpg", "type": "image/jpeg", "dataUrl": "data:,"}],
        get_procedure(BAN_SAO_SO_GOC)["requiredDocs"], [], None, procedure_key=BAN_SAO_SO_GOC,
    )
    assert out[0]["doc_key"] == expected


# Bầu tổ trưởng tổ hòa giải (2.000950): cùng khung luồng cũ, không bộ phân loại riêng — biên bản
# và giấy đề nghị không có trong bộ từ khóa chung nên hỏi LLM theo TÊN Ô checklist.
TO_HOA_GIAI = "bau-to-truong-to-hoa-giai"


def test_bau_to_truong_to_hoa_giai_khung_attach_only():
    proc = get_procedure(TO_HOA_GIAI)
    signature = get_procedure("chung-thuc-chu-ky")
    assert proc["mode"] == "attach" and proc["flowProfile"] == "tu-phap"
    assert proc["requiresConsent"] is False and proc["ownerInfo"]["enabled"] is False
    assert proc["wizard"] == signature["wizard"]
    # Toàn trình y như chứng thực chữ ký.
    assert proc["guidedSteps"] == signature["guidedSteps"]
    assert proc["keKhaiUrl"].endswith("019d2bfd-95cf-74f7-8f8e-81c925ae839a")
    assert "maThuTuc=2.000950" in proc["detect"]["urlIncludes"]
    assert [d["key"] for d in proc["requiredDocs"]] == ["bien_ban", "de_nghi", "khac"]
    assert classifier_registry.get_upload_classifier(TO_HOA_GIAI) is None
    conv = _conv(TO_HOA_GIAI, attachment_preferences={"attachMode": "split"})
    question, preset_split = flow._attach_mode_gate(conv, proc, files_count=3)
    assert question is None and preset_split is False


@pytest.mark.parametrize("llm_answer", ["bien_ban", "de_nghi"])
async def test_bau_to_truong_to_hoa_giai_phan_loai_theo_ten_o(monkeypatch, llm_answer):
    async def fake_ocr(files, **_):
        return [{"name": f["name"], "text": "BIÊN BẢN VỀ KẾT QUẢ BIỂU QUYẾT tổ hòa giải"}
                for f in files]

    async def fake_chat(*_args, **_kw):
        return '{"doc_key":"%s"}' % llm_answer

    monkeypatch.setattr(classify.ocr, "ocr_per_file", fake_ocr)
    monkeypatch.setattr(llm_classifier.client, "chat", fake_chat)
    out = await classify.classify_files(
        [{"name": "tep.jpg", "type": "image/jpeg", "dataUrl": "data:,"}],
        get_procedure(TO_HOA_GIAI)["requiredDocs"], [], None, procedure_key=TO_HOA_GIAI,
    )
    assert out[0]["doc_key"] == llm_answer
