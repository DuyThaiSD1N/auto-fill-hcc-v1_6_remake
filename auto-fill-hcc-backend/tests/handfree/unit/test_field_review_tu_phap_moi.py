"""Bổ sung ô còn trống trên trang nộp một trang (tư pháp mới, form SurveyJS) — xác nhận tình trạng hôn nhân.

Điền xong là tự đính kèm → báo số ô ngay, mời bổ sung sau khi đính xong; hỏi xong thì bước kế tiếp là chọn hình
thức nhận kết quả (không có Xem trước / Xác nhận như tờ khai eForm)."""
from unittest.mock import AsyncMock

import pytest

from app.channels.handfree.chat import field_review, flow, pipeline_runner, tracing
from app.channels.handfree.chat import script_vi as vi
from app.channels.handfree.chat import store
from app.channels.handfree.chat.intents import Intent

KEY = "xac-nhan-tinh-trang-hon-nhan"
CAPS = {"supportsTuPhapMoi": True, "supportsTpmAutoFlow": True, "supportsPageBoundDocsComplete": True,
        "supportsAttachmentContext": True, "supportsRating": True,
        "supportsFieldReview": True, "supportsFieldReviewSurvey": True}
PAGE = {"formKind": "surveyjs", "wizardStep": 0, "attachmentTarget": False}
NO_ASK = ["citizenField27", "citizenField29", "citizenField78", "citizenField71", "citizenField72"]
REVIEW = {"filled": 20, "optional": 2, "required": 1}


@pytest.fixture
def spawned(monkeypatch):
    calls = []
    monkeypatch.setattr(pipeline_runner, "spawn", lambda coro: calls.append(coro))
    monkeypatch.setattr(pipeline_runner, "run_attach", lambda *a, **k: ("run_attach", a))
    monkeypatch.setattr(pipeline_runner, "run_process", lambda *a, **k: ("run_process", a))
    monkeypatch.setattr(tracing, "set_report", AsyncMock())
    return calls


def _conv(state: str, caps: dict = CAPS, **extra) -> dict:
    conv = store.new_conversation()
    conv.update({
        "procedure_key": KEY, "state": state, "client_capabilities": dict(caps),
        "auth_user": {"id": "u1", "tinh": "Tỉnh A", "xa": "Xã B"},
        "upload_session_id": "s1", "docs_target": "declaration",
    })
    conv.update(extra)
    return conv


async def _turn(conv, kind, value, payload=None, page=PAGE):
    return await flow.handle_turn(conv, Intent(kind, value, payload or {}), page)


def _sends(reply) -> list[str]:
    return [chip["send"] for chip in reply.chips]


def _trails(reply) -> list[str]:
    return [a["md"] for a in reply.actions if a.get("type") == "trail_message"]


def _field(name="citizenField40__1761724625529", label="Số giấy chứng nhận kết hôn", kind="text", **extra):
    return {"key": name, "name": name.split("__")[0], "role": "", "kind": kind, "label": label, "group": "",
            "section": "Thông tin về người được cấp Giấy xác nhận tình trạng hôn nhân", "required": True,
            "options": [], "value": "", **extra}


def _bo_sua_tu_do(config: dict) -> dict:
    """Bỏ hai khoá của sửa tự do (kiểm riêng ở phần "Sửa tự do" cuối file) để so phần còn lại."""
    config = dict(config)
    assert config.pop("freeEdit") is True and config.pop("vocabulary")
    return config


def test_cau_hinh_tthn_khong_hoi_kinh_gui_va_ngay_lap_to_khai():
    assert _bo_sua_tu_do(field_review.registry.get(KEY)) == {"required": (), "noSection": (), "noAsk": tuple(NO_ASK),
                                              "zeroIsEmpty": ("citizenField70",), "textDates": (), "lookup": ()}


def test_lenh_dien_kem_danh_sach_o_khong_hoi_khi_extension_doc_duoc_surveyjs():
    conv = _conv("filling", fields=[{"name": "a", "value": "1"}])
    action = flow._fill_fields_reply(conv).actions[0]
    assert action["fieldReview"] == {"required": [], "noAsk": NO_ASK, "zeroIsEmpty": ["citizenField70"]}


def test_extension_chi_co_co_eform_thi_trang_mot_trang_giu_nguyen():
    caps = {k: v for k, v in CAPS.items() if k != "supportsFieldReviewSurvey"}
    conv = _conv("filling", caps, fields=[{"name": "a", "value": "1"}])
    assert "fieldReview" not in flow._fill_fields_reply(conv).actions[0]
    assert not field_review.active(conv, flow.get_procedure(KEY))


async def test_dien_xong_dang_lap_ke_hoach_thi_bao_so_o_chua_moi_bo_sung(spawned):
    conv = _conv("filling", pipeline_status="running", attachment_plan_started=True)
    reply = await _turn(conv, "action", "fill_report", {"filled": 20, "notFound": [], "review": REVIEW})
    assert any("Đính kèm xong tôi mời công dân bổ sung" in md for md in _trails(reply))
    assert "__action:field_review_start" not in _sends(reply)
    assert "__action:field_review_preview" not in _sends(reply)


async def test_ke_hoach_san_thi_bong_bong_so_o_dung_truoc_lenh_dinh(spawned):
    conv = _conv("filling", pipeline_status="attach_ready", attachment_plan_started=True,
                 attach_plan=[{"fileName": "a.pdf", "slotName": "Bản án"}])
    reply = await _turn(conv, "action", "fill_report", {"filled": 20, "notFound": [], "review": REVIEW})
    types = [a["type"] for a in reply.actions]
    assert types[0] == "trail_message" and "attach_plan" in types
    assert "__action:field_review_start" not in _sends(reply)


async def test_dinh_xong_moi_bo_sung_truoc_nut_di_tiep(spawned):
    conv = _conv("filling", pipeline_status="running", attachment_plan_started=True)
    await _turn(conv, "action", "fill_report", {"filled": 20, "notFound": [], "review": REVIEW})
    conv.update(attach_plan=[{"fileName": "a.pdf"}], attach_action_in_progress=True)
    reply = await _turn(conv, "action", "attach_report", {"attached": 1, "skipped": 0, "errors": []})
    assert _sends(reply) == ["__action:field_review_start", "__action:add_documents", "__action:refill",
                             "__action:tpm_attach", "__action:tpm_result_method", "__action:tpm_submit"]
    assert any("3 ô trống" in md for md in _trails(reply))


async def test_khong_con_o_trong_thi_dinh_xong_nhu_cu(spawned):
    conv = _conv("filling", pipeline_status="running", attachment_plan_started=True)
    await _turn(conv, "action", "fill_report",
                {"filled": 20, "notFound": [], "review": {"filled": 20, "optional": 0, "required": 0}})
    conv.update(attach_plan=[{"fileName": "a.pdf"}], attach_action_in_progress=True)
    reply = await _turn(conv, "action", "attach_report", {"attached": 1, "skipped": 0, "errors": []})
    assert "__action:field_review_start" not in _sends(reply) and not _trails(reply)


async def test_hoi_xong_thi_sang_chon_hinh_thuc_nhan_ket_qua(spawned):
    conv = _conv("filling", pipeline_status="running", attachment_plan_started=True)
    await _turn(conv, "action", "fill_report", {"filled": 20, "notFound": [], "review": REVIEW})
    conv.update(attach_plan=[{"fileName": "a.pdf"}], attach_action_in_progress=True)
    await _turn(conv, "action", "attach_report", {"attached": 1, "skipped": 0, "errors": []})

    reply = await _turn(conv, "action", "field_review_start")
    assert reply.actions[0]["type"] == "field_review_next" and reply.actions[0]["noAsk"] == NO_ASK
    assert reply.actions[0]["zeroIsEmpty"] == ["citizenField70"]

    reply = await _turn(conv, "event", "field_review_focus", {"field": _field(), "stats": REVIEW})
    assert "Người được cấp Giấy xác nhận tình trạng hôn nhân" in reply.display_md
    assert "Số giấy chứng nhận kết hôn" in reply.display_md

    # Trang đổi DOM (ô mới hiện ra) không phải rời bước tờ khai → vẫn đang hỏi.
    await _turn(conv, "event", "page_status", {"formKind": "surveyjs"})
    assert field_review.asking(conv)

    reply = await _turn(conv, "event", "field_review_focus",
                        {"field": None, "stats": {"filled": 23, "optional": 0, "required": 0}})
    assert reply.display_md.startswith(vi.FR_DONE_SINGLE_PAGE["md"].split("{")[0])
    assert "Xem trước" not in reply.display_md + reply.tts_text
    sends = _sends(reply)
    assert "__action:field_review_preview" not in sends
    assert sends[-2:] == ["__action:tpm_result_method", "__action:tpm_submit"]


async def test_dung_giua_chung_cung_khong_co_xem_truoc(spawned):
    conv = _conv("done", field_review={"chips": [], "stats": field_review._stats(REVIEW)})
    await _turn(conv, "action", "field_review_start")
    reply = await _turn(conv, "action", "field_review_stop")
    assert "Chọn hình thức nhận kết quả" in reply.display_md
    assert "__action:field_review_preview" not in _sends(reply)


async def test_cong_chan_nop_vi_thieu_o_thi_moi_bo_sung():
    conv = _conv("done", attach_done=True, result_method="counter")
    reply = await _turn(conv, "action", "guided_submit_report", {"ok": False, "missing": ["Số Điện thoại"]})
    assert _sends(reply) == ["__action:field_review_start", "__action:tpm_submit"]
    # Hỏi xong vẫn có nút đi tiếp dù lượt điền chưa lưu nút nào.
    assert "__action:tpm_result_method" in [c["send"] for c in conv["field_review"]["chips"]]


async def test_cong_chan_nop_ma_extension_cu_thi_chi_nut_nop():
    caps = {k: v for k, v in CAPS.items() if k != "supportsFieldReviewSurvey"}
    conv = _conv("done", caps, attach_done=True, result_method="counter")
    reply = await _turn(conv, "action", "guided_submit_report", {"ok": False, "missing": ["Số Điện thoại"]})
    assert _sends(reply) == ["__action:tpm_submit"]


async def test_cau_xong_roi_khong_bam_xem_truoc_tren_trang_mot_trang(spawned):
    conv = _conv("attaching", field_review={"chips": [], "stats": field_review._stats(REVIEW)})
    proc = flow.get_procedure(KEY)
    assert field_review._next_step(conv, proc, Intent("action", "confirm_review", {})) == ""


def test_router_nhan_co_bo_sung_o_surveyjs():
    """Khoá chống merge nuốt: thiếu dòng whitelist thì vòng bổ sung trên trang một trang tắt im lặng."""
    from app.channels.handfree.chat import router

    caps = router._clean_client_capabilities({"supportsFieldReview": True, "supportsFieldReviewSurvey": True})
    assert caps["supportsFieldReview"] is True and caps["supportsFieldReviewSurvey"] is True


async def test_lua_chon_dai_khong_liet_ke_khong_doc_khong_hien_nut(spawned):
    status = ["Hiện tại chưa đăng ký kết hôn với ai", "Hiện tại đang có vợ/chồng",
              "Đã đăng ký kết hôn hoặc đã có vợ/chồng nhưng đã ly hôn; hiện tại chưa đăng ký kết hôn với ai"]
    conv = _conv("done", field_review={"chips": [], "stats": field_review._stats(REVIEW)})
    await _turn(conv, "action", "field_review_start")
    reply = await _turn(conv, "event", "field_review_focus", {"field": _field(
        "citizenTinhtranghonnhan__1761724625529", "Tình trạng hôn nhân", "select", options=status), "stats": REVIEW})
    assert "Ô: **Tình trạng hôn nhân**" in reply.display_md and "Công dân nói hoặc gõ giúp tôi ạ." in reply.display_md
    assert not any(o in reply.display_md + reply.tts_text for o in status)
    assert _sends(reply) == ["__action:field_review_skip", "__action:field_review_stop"]
    # Câu trả lời vẫn được khớp vào danh sách của ô.
    assert conv["field_review"]["current"]["options"] == status

    # Lựa chọn ngắn vẫn đọc hết trong câu hỏi và có nút chọn.
    reply = await _turn(conv, "action", "field_review_skip")
    reply = await _turn(conv, "event", "field_review_focus", {"field": _field(
        "citizenNDKLoaicutru__1761724625529", "Loại cư trú", "select",
        options=["Thường trú", "Tạm trú", "Nơi ở hiện tại"]), "stats": REVIEW})
    assert "**Thường trú** · **Tạm trú** · **Nơi ở hiện tại**" in reply.display_md
    assert "Thường trú hoặc Tạm trú hoặc Nơi ở hiện tại" in reply.tts_text
    assert [c["label"] for c in reply.chips[:3]] == ["Thường trú", "Tạm trú", "Nơi ở hiện tại"]


async def test_o_quoc_gia_chi_moi_noi_hoac_go_ten_nuoc(spawned):
    conv = _conv("done", field_review={"chips": [], "stats": field_review._stats(REVIEW)})
    await _turn(conv, "action", "field_review_start")
    reply = await _turn(conv, "event", "field_review_focus", {"field": _field(
        "citizenField32__1761724625529", "Quốc gia", "select", options=["Lào", "Việt Nam", "Pháp", "Anh", "Nhật Bản",
                                                                         "Hàn Quốc", "Đức"]), "stats": REVIEW})
    assert reply.display_md.endswith("\n\nCông dân nói hoặc gõ tên nước giúp tôi ạ.")
    assert reply.tts_text.endswith("Công dân nói hoặc gõ tên nước giúp tôi ạ.")
    assert "hay nước khác" not in reply.display_md + reply.tts_text
    assert "Nước khác thì" not in reply.display_md + reply.tts_text


def test_so_hieu_van_ban_giu_dau_gach_cheo_cong_dan_doc():
    from app.channels.handfree.chat.field_review import agent, prompt

    # Quy tắc ở prompt (LLM-first): "gạch", "gạch chéo", "xẹt", "trên" giữa hai phần số → "/".
    assert '"gạch chéo", "xẹt", "trên" → "/"' in prompt.SYSTEM
    # Hậu kiểm không được bóc mất dấu "/" của số hiệu văn bản (chỉ ô số định danh / giấy tờ tùy thân mới giữ chữ số).
    for label in ("Số giấy chứng nhận kết hôn", "Số Bản án/Quyết định ly hôn"):
        field = {"label": label, "kind": "text", "options": []}
        answer = agent._check({"action": "value", "value": "01/2024"}, field, "không một trên hai không hai tư")
        assert (answer.action, answer.value) == ("value", "01/2024"), label


# ── Đăng ký khai tử (form mới) ──

def test_cau_hinh_khai_tu():
    cfg = field_review.registry.get("khai-tu")
    assert cfg["noAsk"] == ("citizenField27", "citizenField29", "citizenField28", "citizenField31", "citizenField32")
    assert cfg["zeroIsEmpty"] == ("citizenSoluongbansaonguoiyeucaudenghi",)
    assert cfg["textDates"] == ("citizenNDK_NgaySinh", "citizenField56")
    assert cfg["lookup"] == ("citizenNDK_HoVaTen", "citizenNDK_SoDinhDanh", "citizenNDK_NgaySinh")
    proc = flow.get_procedure("khai-tu")
    rules = field_review._form_rules(proc)
    assert rules["textDates"] == list(cfg["textDates"]) and rules["lookup"] == list(cfg["lookup"])


def test_o_ngay_dang_chu_bo_goi_y_dinh_dang_va_nhan_thang_nam():
    from app.channels.handfree.chat.field_review import agent, prompt

    field = field_review._field({"key": "citizenField56__1", "name": "citizenField56", "kind": "date",
                                 "partialDate": True, "label": "Ngày, tháng, năm chết (dd/mm/yyyy)",
                                 "section": "Thông tin người được khai tử", "required": True})
    assert field["label"] == "Ngày, tháng, năm chết"
    assert field["partial_date"] and field["year_only"]
    for raw, want in (("05/03/1978", "05/03/1978"), ("3/1978", "03/1978"), ("1978", "1978"), ("13/1978", "")):
        answer = agent._check({"action": "value", "value": raw}, field, "")
        assert (answer.value if answer.action == "value" else "") == want, raw
    # Ô ngày thường (không phải dạng chữ) vẫn không nhận tháng-năm.
    plain = {**field, "partial_date": False, "year_only": False}
    assert agent._check({"action": "value", "value": "03/1978"}, plain, "").action == "unclear"
    assert "03/1978" in prompt.DATE_PARTIAL


# ── Cấp bản sao trích lục hộ tịch (form mới) ──

def test_cau_hinh_trich_luc_khong_hoi_kinh_gui_tai_va_ngay_lap_to_khai():
    config = _bo_sua_tu_do(field_review.registry.get("trich-luc-ks"))
    assert config.pop("hmong") is True and config.pop("hmongLabels"), "vòng hỏi chế độ Mông (test_field_review_hmong.py)"
    assert config.pop("requiredOnly") is True, "chỉ bổ sung ô bắt buộc (test_trich_luc_chi_bo_sung_o_bat_buoc_*)"
    assert config == {
        "required": (), "noSection": (),
        "noAsk": ("citizenField27", "citizenField37", "citizenField50", "citizenField52", "citizenField53"),
        "zeroIsEmpty": (), "textDates": ("citizenNDK_NgaySinh",),
        "lookup": ("citizenNDK_HoVaTen", "citizenNDK_SoDinhDanh", "citizenNDK_NgaySinh")}


def test_lenh_dien_trich_luc_kem_quy_tac_o_cho_extension():
    conv = _conv("filling", procedure_key="trich-luc-ks", fields=[{"name": "a", "value": "1"}])
    rules = flow._fill_fields_reply(conv).actions[0]["fieldReview"]
    assert rules["noAsk"] == ["citizenField27", "citizenField37", "citizenField50", "citizenField52", "citizenField53"]
    assert rules["textDates"] == ["citizenNDK_NgaySinh"]
    assert rules["lookup"] == ["citizenNDK_HoVaTen", "citizenNDK_SoDinhDanh", "citizenNDK_NgaySinh"]
    assert "zeroIsEmpty" not in rules
    assert field_review.active(conv, flow.get_procedure("trich-luc-ks"))


# ── Đăng ký khai sinh / Thay đổi, cải chính hộ tịch (form mới) ──

def test_cau_hinh_khai_sinh_khong_hoi_ngay_sinh_bang_chu_va_cho_tra_cuu_me_cha():
    cfg = field_review.registry.get("khai-sinh-dang-ky-thuong")
    assert cfg["noAsk"] == ("citizenField57", "citizenField29", "citizenField50", "citizenField31", "citizenField32",
                            "citizenNgaythangnamsinhbangchu_NgdcKS")
    assert cfg["textDates"] == () and cfg["zeroIsEmpty"] == ()
    assert cfg["lookup"] == ("citizenNDK_HoVaTen", "citizenNDK_SoDinhDanh", "citizenNDK_NgaySinh",
                             "citizenNDK_HoVaTenCha", "citizenNDK_SoDinhDanhCha", "citizenNDK_NgaySinhCha")


def test_cau_hinh_cai_chinh_ngay_sinh_dang_chu_va_tra_cuu():
    cfg = field_review.registry.get("thay-doi-cai-chinh-ho-tich")
    assert cfg["noAsk"] == ("citizenField27", "citizenField29", "citizenField28", "citizenField31", "citizenField32")
    assert cfg["textDates"] == ("citizenNDK_NgaySinh",) and cfg["zeroIsEmpty"] == ()
    assert cfg["lookup"] == ("citizenNDKHoTen", "citizenNDKSodinhdanh", "citizenNDK_NgaySinh")


@pytest.mark.parametrize("key", ["khai-sinh-dang-ky-thuong", "thay-doi-cai-chinh-ho-tich"])
def test_lenh_dien_khai_sinh_cai_chinh_kem_quy_tac_o(key):
    conv = _conv("filling", procedure_key=key, fields=[{"name": "a", "value": "1"}])
    rules = flow._fill_fields_reply(conv).actions[0]["fieldReview"]
    cfg = field_review.registry.get(key)
    assert rules["noAsk"] == list(cfg["noAsk"]) and rules["lookup"] == list(cfg["lookup"])
    assert field_review.active(conv, flow.get_procedure(key))


# ── Giữa vòng hỏi ô không bắt buộc, công dân nói tên nút kết luận ("lưu và nộp hồ sơ") ──

async def _answer_proceed(monkeypatch, routed: Intent):
    from app.channels.handfree.chat import intents
    from app.channels.handfree.chat.field_review import agent

    monkeypatch.setattr(pipeline_runner, "spawn", lambda coro: None)
    monkeypatch.setattr(tracing, "set_report", AsyncMock())
    stats = {"filled": 20, "optional": 2, "required": 0}
    conv = _conv("done", {**CAPS, field_review.FLOW_V2_CAPABILITY: True}, attach_done=True, result_method="counter",
                 field_review={"chips": [], "stats": field_review._stats(stats)})
    await _turn(conv, "action", "field_review_start")
    await _turn(conv, "event", "field_review_focus", {"field": _field(required=False), "stats": stats})
    assert field_review.asking(conv)
    monkeypatch.setattr(agent, "interpret", AsyncMock(return_value=agent.Answer("proceed")))
    monkeypatch.setattr(intents, "resolve", AsyncMock(return_value=routed))
    return conv, await _turn(conv, "action", "field_review_answer", {"text": "Lưu và nộp hồ sơ"})


async def test_noi_nop_giua_vong_hoi_thi_hoi_xac_nhan_nop_ngay_khong_doc_lai_ket_luan(monkeypatch):
    routed = Intent("action", "tpm_submit", {"_voice_button": "__action:tpm_submit"})
    conv, reply = await _answer_proceed(monkeypatch, routed)
    assert not field_review.asking(conv)
    assert reply.actions[0] == {"type": "field_review_stop"}
    assert "chắc chắn **nộp hồ sơ**" in reply.display_md
    assert _sends(reply) == ['__action:tpm_submit:{"voiceConfirmed":true}']
    assert not any(a.get("type") == "guided_submit" for a in reply.actions), "lời nói không được nộp thẳng"
    assert conv["voice_submit_confirm"]["send"] == "__action:tpm_submit"


async def test_lenh_nop_chuyen_tu_vong_hoi_khong_kem_dau_nut_van_hoi_xac_nhan(monkeypatch):
    conv, reply = await _answer_proceed(monkeypatch, Intent("action", "tpm_submit", {}))
    assert not any(a.get("type") == "guided_submit" for a in reply.actions)
    assert conv["voice_submit_confirm"]["send"] == "__action:tpm_submit"


async def test_di_buoc_sau_ma_bo_phan_loai_ra_nut_cua_vong_hoi_thi_doc_ket_luan_nhu_cu(monkeypatch):
    conv, reply = await _answer_proceed(monkeypatch, Intent("action", "field_review_skip", {}))
    assert not field_review.asking(conv)
    assert "Chọn hình thức nhận kết quả" in reply.display_md
    assert "voice_submit_confirm" not in conv


# ── Trích lục: chỉ bổ sung ô bắt buộc (registry REQUIRED_ONLY) ──

TL = "trich-luc-ks"
TL_REVIEW = {"filled": 11, "optional": 7, "required": 2}


def _tl_conv(state="done", **extra):
    conv = _conv(state, {**CAPS, field_review.FLOW_V2_CAPABILITY: True}, **extra)
    conv["procedure_key"] = TL
    return conv


def test_trich_luc_chi_bo_sung_o_bat_buoc_va_bao_extension():
    from app.channels.handfree.chat.field_review import registry

    assert registry.get(TL)["requiredOnly"] is True
    assert "requiredOnly" not in registry.get(KEY), "thủ tục khác giữ nguyên"
    proc = flow.get_procedure(TL)
    conv = _tl_conv()
    # Ô không bắt buộc vẫn tô cam: không gửi requiredOnly cho extension, chỉ xin tìm ô bắt buộc trước.
    assert "requiredOnly" not in field_review.fill_action_extra(conv, proc)
    action = field_review._next_action(proc, {})
    assert "requiredOnly" not in action and action["requiredFirst"] is True


def test_trich_luc_khong_dem_o_khong_bat_buoc_ke_ca_extension_cu_van_dem():
    assert field_review._stats(TL_REVIEW, TL) == {"filled": 11, "optional": 0, "required": 2, "empty": 2}
    assert field_review._stats(TL_REVIEW, KEY)["optional"] == 7


def test_trich_luc_bao_so_o_sau_khi_dien_khong_nhac_o_khong_bat_buoc():
    from app.channels.handfree.chat.flow import Reply

    conv, reply = _tl_conv("filling"), Reply("x", "x")
    field_review.decorate_single_page_fill(conv, flow.get_procedure(TL), reply, TL_REVIEW, offer=True)
    md = "".join(a["md"] for a in reply.actions if a.get("type") == "trail_message")
    assert "🟥 **2** ô bắt buộc" in md and "không bắt buộc" not in md and "🟧" not in md
    # Chỉ còn ô không bắt buộc trống → không báo số ô, không mời bổ sung.
    conv, reply = _tl_conv("filling"), Reply("x", "x")
    field_review.decorate_single_page_fill(conv, flow.get_procedure(TL), reply, {**TL_REVIEW, "required": 0},
                                           offer=True)
    assert not reply.actions and "__action:field_review_start" not in _sends(reply)


async def test_trich_luc_het_o_bat_buoc_thi_xong_bo_sung_khong_hoi_o_khong_bat_buoc(spawned):
    stats = {"filled": 11, "optional": 7, "required": 1}
    conv = _tl_conv(attach_done=True, result_method="counter",
                    field_review={"chips": [], "stats": field_review._stats(stats, TL)})
    await _turn(conv, "action", "field_review_start")
    reply = await _turn(conv, "event", "field_review_focus",
                        {"field": _field("citizenPhone__1", "Số Điện thoại"), "stats": stats})
    assert field_review.asking(conv) and "Số Điện thoại" in reply.display_md
    # Extension điền xong ô bắt buộc rồi đưa tới ô không bắt buộc → kết thúc luôn.
    reply = await _turn(conv, "event", "field_review_focus", {
        "field": _field("citizenNDK_NoiCap__1", "Cơ quan cấp", required=False),
        "stats": {"filled": 12, "optional": 6, "required": 0}, "applied": {"key": "citizenPhone__1", "ok": True}})
    assert not field_review.asking(conv)
    assert "Cơ quan cấp" not in reply.display_md and "không bắt buộc" not in reply.display_md
    assert "field_review_stop" in [a.get("type") for a in reply.actions]


# ── Sửa tự do ô bất kỳ bằng lời / gõ sau khi điền (FREE_EDIT, thử trên 5 thủ tục tư pháp trang mới) ──

import json as _json

from app.channels.handfree.chat import router as _router
from app.channels.handfree.chat.field_review import agent as _fr_agent
from app.channels.handfree.chat.field_review.v2 import context as _ctx
from app.channels.handfree.chat.field_review.v2 import coordinator as _coordinator
from app.channels.handfree.chat.field_review.v2 import specialist as _specialist
from app.channels.handfree.chat.field_review import v2 as _v2

FREE_EDIT_KEYS = ("khai-sinh-dang-ky-thuong", "trich-luc-ks", "khai-tu", "thay-doi-cai-chinh-ho-tich",
                  "xac-nhan-tinh-trang-hon-nhan")
EDIT_CAPS = {**CAPS, "supportsFlowV2": True, "supportsFieldFreeEdit": True}
EDIT_STATS = {"filled": 30, "optional": 1, "required": 0}
KEEP = [{"label": "Chọn hình thức nhận kết quả", "send": "__action:tpm_result_method"},
        {"label": "Lưu và nộp hồ sơ", "send": "__action:tpm_submit", "cta": True}]
SAY_EDIT = "tôi muốn sửa ô ngày sinh của người chồng là ngày 11 tháng 12 năm 1999"
OWN_BIRTH = _field("citizenNDK_NgaySinh", "Ngày, tháng, năm sinh", "date", value="01/02/1995")
SPOUSE_BIRTH = {**_field("citizenNgaySinhVoChong", "Ngày, tháng, năm sinh", "date", value="11/12/1990"),
                "section": "Thông tin về vợ/chồng"}
SPOUSE_NAME = {**_field("citizenHoTenVoChong", "Họ, chữ đệm, tên", value="NGUYỄN VĂN A"),
               "section": "Thông tin về vợ/chồng"}
CATALOG = [OWN_BIRTH, SPOUSE_NAME, SPOUSE_BIRTH]


class _FakeLLM:
    def __init__(self):
        self.replies = {"field_review_coordinator": [], "field_review_specialist": []}
        self.calls = []

    def plan(self, kind, **data):
        self.replies["field_review_coordinator"].append(_json.dumps({"quyet_dinh": kind, **data}, ensure_ascii=False))

    def value(self, *items):
        self.replies["field_review_specialist"].append(_json.dumps({"o": list(items)}, ensure_ascii=False))

    async def __call__(self, messages, temperature=None, max_tokens=None, enable_thinking=False, *, purpose=None):
        self.calls.append((purpose, messages))
        return self.replies[purpose].pop(0)


@pytest.fixture
def edit_llm(monkeypatch, spawned):
    fake = _FakeLLM()
    monkeypatch.setattr(_coordinator, "llm_chat", fake)
    monkeypatch.setattr(_specialist, "llm_chat", fake)
    monkeypatch.setattr(_fr_agent, "interpret", AsyncMock(side_effect=AssertionError("không được rơi về luồng cũ")))
    return fake


def _edited_conv(**extra) -> dict:
    """Đã điền + đính xong, đang ở khung kết luận (đủ ô bắt buộc, đã báo đủ)."""
    return _conv("done", EDIT_CAPS, field_review={"stats": dict(EDIT_STATS), "chips": [dict(c) for c in KEEP],
                                                  "ready_said": True}, **extra)


def _code(conv, key):
    return _ctx.code_of(_ctx.build(conv["field_review"]), key)


def _next_of(reply):
    return next(a for a in reply.actions if a.get("type") == "field_review_next")


def _lead_mds(reply):
    return [a["md"] for a in reply.actions if a.get("type") == "lead_message"]


async def _open_edit(conv, text=SAY_EDIT):
    """Câu sửa → xin cả tờ khai (không đưa con trỏ đi) → tờ khai về."""
    store.push_history(conv, "user", text)
    start = await _turn(conv, "action", "field_review_edit", {"text": text})
    arrived = await _turn(conv, "event", "field_review_focus",
                          {"field": None, "stats": dict(EDIT_STATS), "catalog": [dict(f) for f in CATALOG]})
    return start, arrived


def test_sua_tu_do_bat_cho_5_thu_tuc_tu_phap_trang_moi():
    for key in FREE_EDIT_KEYS:
        cfg = field_review.registry.get(key)
        assert cfg["freeEdit"] is True and cfg["vocabulary"], key
        assert not cfg.get("v2"), key  # vòng "Bổ sung ô còn thiếu" vẫn là bản 1, chỉ lượt sửa dùng agent bản 2
    assert not field_review.registry.get("dang-ky-giam-ho").get("freeEdit")  # thủ tục chưa khai FREE_EDIT


def test_router_nhan_co_sua_tu_do():
    caps = _router._clean_client_capabilities({"supportsFieldFreeEdit": True})
    assert caps["supportsFieldFreeEdit"] is True
    assert _router._clean_client_capabilities({})["supportsFieldFreeEdit"] is False


def test_chi_cau_sua_o_sau_khi_dien_moi_mo_luot_sua():
    proc = flow.get_procedure(KEY)
    conv = _edited_conv()
    assert field_review.route_edit(conv, proc, SAY_EDIT)
    assert field_review.route_edit(conv, proc, "ngày sinh của mẹ bị sai, đổi thành 5/3/1980")
    assert field_review.route_edit(conv, proc, "sua o ho ten thanh Nguyen Van B")  # gõ không dấu khi mic hỏng
    for text in ("Điều chỉnh giấy tờ", "điền lại", "Điền lại tờ khai", "sửa", "sai rồi", "chụp lại giấy tờ",
                 "tôi muốn đổi hình thức nhận kết quả", "đổi thủ tục khác", "bấm nút sửa", "nộp hồ sơ đi",
                 # bỏ dấu thì trùng động từ sửa: "thấy" = "thay", "đợi" = "doi", "Sài Gòn" = "sai"
                 "tôi thấy ổn rồi", "đợi tôi một chút", "tôi ở Sài Gòn"):
        assert not field_review.route_edit(conv, proc, text), text
    # Extension chưa có cờ / chưa điền / đã nộp / đang chạy pipeline / chế độ Mông → không mở.
    caps = {k: v for k, v in EDIT_CAPS.items() if k != "supportsFieldFreeEdit"}
    assert not field_review.route_edit(_conv("done", caps, field_review={"stats": dict(EDIT_STATS)}), proc, SAY_EDIT)
    assert not field_review.route_edit(_conv("done", EDIT_CAPS), proc, SAY_EDIT)
    assert not field_review.route_edit(_edited_conv(submit_clicked_at="x"), proc, SAY_EDIT)
    assert not field_review.route_edit({**_edited_conv(), "state": "filling"}, proc, SAY_EDIT)
    assert not field_review.route_edit(_edited_conv(lang="hmong"), proc, SAY_EDIT)
    # Thủ tục chưa khai FREE_EDIT.
    assert not field_review.route_edit({**_edited_conv(), "procedure_key": "dang-ky-giam-ho"},
                                       flow.get_procedure("dang-ky-giam-ho"), SAY_EDIT)


async def test_noi_sua_ngay_sinh_nguoi_chong_thi_sua_dung_o_do_va_doc_lai(edit_llm):
    conv = _edited_conv()
    start, _ = None, None
    store.push_history(conv, "user", SAY_EDIT)
    start = await _turn(conv, "action", "field_review_edit", {"text": SAY_EDIT})
    first = _next_of(start)
    assert first["catalog"] is True and first["noAutoFocus"] is True and "focus" not in first and "apply" not in first
    assert not edit_llm.calls  # chưa có tờ khai thì chưa hỏi agent

    edit_llm.plan("chuyen_mon", ten_o_duoc_neu="ngày sinh của người chồng", co_loi_sua=True, co_gia_tri=True,
                  o=[{"ma": "o3", "viec": "sua"}])
    edit_llm.value({"ma": "o3", "ket_qua": "gia_tri", "gia_tri": "11/12/1999"})
    arrived = await _turn(conv, "event", "field_review_focus",
                          {"field": None, "stats": dict(EDIT_STATS), "catalog": [dict(f) for f in CATALOG]})
    assert _code(conv, SPOUSE_BIRTH["key"]) == "o3"
    prompt = edit_llm.calls[0][1][-1]["content"]
    assert "## Vợ/chồng" in prompt and SAY_EDIT in prompt and "TỰ yêu cầu sửa ô" in prompt
    assert '"chồng", "vợ"' in prompt  # từ vựng của thủ tục
    apply = _next_of(arrived)
    assert apply["apply"] == {"key": SPOUSE_BIRTH["key"], "value": "11/12/1999"}
    assert apply["noAutoFocus"] is True and "focus" not in apply

    done = await _turn(conv, "event", "field_review_focus",
                       {"applied": {"key": SPOUSE_BIRTH["key"], "ok": True}, "field": None,
                        "stats": dict(EDIT_STATS)})
    assert _lead_mds(done)[0].startswith("✏️ Đã sửa **Ngày, tháng, năm sinh**")
    assert "11/12/1999" in _lead_mds(done)[0]
    assert "thành ngày 11 tháng 12 năm 1999" in done.tts_text
    assert done.display_md == vi.FR_EDIT_MORE["md"]
    assert {"type": "field_review_stop"} in done.actions
    assert _sends(done) == ["__action:tpm_result_method", "__action:tpm_submit"]  # nút đi tiếp như trước khi sửa
    st = conv["field_review"]
    assert not st["running"] and "edit" not in st
    assert st["log"][0]["key"] == SPOUSE_BIRTH["key"] and st["log"][0]["old"] == "11/12/1990"
    assert not field_review.asking(conv)


async def test_sua_xong_ma_to_khai_vua_du_o_bat_buoc_thi_bao_du_luon(edit_llm):
    conv = _edited_conv()
    conv["field_review"].update(stats={"filled": 29, "optional": 1, "required": 1}, ready_said=False)
    edit_llm.plan("chuyen_mon", o=[{"ma": "o2", "viec": "sua"}], ten_o_duoc_neu="họ tên chồng")
    edit_llm.value({"ma": "o2", "ket_qua": "gia_tri", "gia_tri": "NGUYỄN VĂN B"})
    await _open_edit(conv, "sửa họ tên chồng là Nguyễn Văn B")
    done = await _turn(conv, "event", "field_review_focus",
                       {"applied": {"key": SPOUSE_NAME["key"], "ok": True}, "field": None,
                        "stats": dict(EDIT_STATS)})
    assert done.display_md != vi.FR_EDIT_MORE["md"] and conv["field_review"]["ready_said"] is True


async def test_chua_ro_o_nao_thi_hoi_lai_cau_tra_loi_van_vao_luot_sua(edit_llm):
    proc = flow.get_procedure(KEY)
    conv = _edited_conv()
    edit_llm.plan("hoi_ro", cau_hoi="Công dân muốn sửa ngày sinh của ai ạ?")
    _, asked = await _open_edit(conv, "sửa ngày sinh là 11/12/1999")
    assert asked.display_md == "Công dân muốn sửa ngày sinh của ai ạ?"
    assert _sends(asked) == ["__action:field_review_stop"]
    assert asked.chips[0]["label"] == vi.FR_EDIT_STOP_CHIP
    # "của chồng" không có chữ "sửa" vẫn là câu trả lời cho câu hỏi lại.
    assert field_review.route_edit(conv, proc, "của chồng")
    edit_llm.plan("chuyen_mon", o=[{"ma": "o3", "viec": "sua"}], ten_o_duoc_neu="chồng")
    edit_llm.value({"ma": "o3", "ket_qua": "gia_tri", "gia_tri": "11/12/1999"})
    store.push_history(conv, "user", "của chồng")
    reply = await _turn(conv, "action", "field_review_edit", {"text": "của chồng"})
    assert _next_of(reply)["apply"] == {"key": SPOUSE_BIRTH["key"], "value": "11/12/1999"}


async def test_cau_khac_han_giua_luot_sua_thi_dong_luot_sua(edit_llm):
    proc = flow.get_procedure(KEY)
    conv = _edited_conv()
    edit_llm.plan("hoi_ro", cau_hoi="Công dân muốn sửa ngày sinh của ai ạ?")
    await _open_edit(conv, "sửa ngày sinh")
    conv["field_review"].pop("thread", None)  # giả như câu hỏi lại đã xong
    assert not field_review.route_edit(conv, proc, "hồ sơ này bao lâu thì có kết quả")
    assert not conv["field_review"]["running"] and "edit" not in conv["field_review"]


async def test_thoi_khong_sua_nua(edit_llm):
    conv = _edited_conv()
    edit_llm.plan("hoi_ro", cau_hoi="Công dân muốn sửa ô nào ạ?")
    await _open_edit(conv, "tôi muốn sửa")
    done = await _turn(conv, "action", "field_review_stop")
    assert done.display_md == vi.FR_EDIT_MORE["md"] and {"type": "field_review_stop"} in done.actions
    assert not conv["field_review"]["running"] and "edit" not in conv["field_review"]
    assert _sends(done) == ["__action:tpm_result_method", "__action:tpm_submit"]


async def test_agent_dieu_phoi_loi_thi_nho_noi_lai_khong_chet_luot_sua(monkeypatch, spawned):
    monkeypatch.setattr(_coordinator, "llm_chat", AsyncMock(side_effect=RuntimeError("LLM lỗi")))
    conv = _edited_conv()
    _, reply = await _open_edit(conv)
    assert reply.display_md == vi.FR2_UNCLEAR["md"]
    assert conv["field_review"]["running"] and conv["field_review"]["edit"]


async def test_vong_hoi_o_trong_moi_khong_mang_che_do_sua_tu_do(edit_llm):
    conv = _edited_conv()
    conv["field_review"]["stats"] = {"filled": 29, "optional": 1, "required": 1}
    edit_llm.plan("hoi_ro", cau_hoi="Công dân muốn sửa ô nào ạ?")
    await _open_edit(conv, "tôi muốn sửa")
    start = await _turn(conv, "action", "field_review_start")
    assert "edit" not in conv["field_review"] and "noAutoFocus" not in _next_of(start)


def test_khung_ket_luan_nhac_sua_bang_loi_mot_lan():
    proc = flow.get_procedure(KEY)
    conv = _conv("done", EDIT_CAPS, field_review={"stats": dict(EDIT_STATS)})
    md, tts, _ = field_review.conclusion(conv, proc, list(KEEP))
    assert md.endswith(vi.FR_EDIT_HINT["md"]) and tts.endswith(vi.FR_EDIT_HINT["tts"])
    md, _, _ = field_review.conclusion(conv, proc, list(KEEP))
    assert vi.FR_EDIT_HINT["md"] not in md
    caps = {k: v for k, v in EDIT_CAPS.items() if k != "supportsFieldFreeEdit"}
    md, _, _ = field_review.conclusion(_conv("done", caps, field_review={"stats": dict(EDIT_STATS)}), proc, list(KEEP))
    assert vi.FR_EDIT_HINT["md"] not in md


# ── Đang hỏi ô trống (vòng Bổ sung bản 1) mà công dân nói sửa / nêu tên ô khác: không hiểu thành giá trị ô đang hỏi ──

PHONE = {**_field("citizenSoDienThoaiNguoiNop__1", "Số điện thoại"), "section": "Thông tin người nộp hồ sơ"}
MOTHER_ID = {**_field("citizenSoGiayToMe__1", "Số giấy tờ tùy thân", value="001190000001"),
             "section": "Thông tin người mẹ"}
LOOP_CATALOG = [*CATALOG, PHONE, MOTHER_ID]
SAY_ID = "tôi muốn sửa số giấy tờ tùy thân của người mẹ thành 001190000002"


def test_cau_sua_o_co_chu_giay_to_van_mo_luot_sua():
    """Tên ô "Số / Loại giấy tờ tùy thân" có chữ "giấy tờ" — không được coi là lệnh điều chỉnh giấy tờ đã gửi."""
    proc = flow.get_procedure(KEY)
    conv = _edited_conv()
    for text in ("tôi muốn sửa số giấy tờ tùy thân của người mẹ",
                 "anh cứ nói rồi tôi muốn sửa ở giấy tờ tùy thân của người được đăng ký khai sinh",
                 "đổi loại giấy tờ tùy thân của bố thành căn cước", "sửa ngày cấp giấy tờ tùy thân của mẹ"):
        assert field_review.route_edit(conv, proc, text), text
    for text in ("Điều chỉnh giấy tờ", "tôi muốn sửa giấy tờ đã chụp", "đổi giấy tờ khác"):
        assert not field_review.route_edit(conv, proc, text), text


SAY_FILL = "bổ sung cho tôi ngày tháng năm sinh của mẹ là 11/11/1911"


def test_cau_bo_sung_mot_o_cu_the_la_luot_sua_cau_bo_sung_chung_la_vong_hoi():
    """10/12: "bổ sung … ngày sinh của mẹ là …" không có chữ "sửa" từng rơi xuống bộ phân loại chung → nút Bổ sung các
    thông tin còn thiếu, hỏi từ Số điện thoại. Nêu tên ô / giá trị thì là lượt sửa; lời chung vẫn là vòng hỏi."""
    proc = flow.get_procedure(KEY)
    conv = _edited_conv()
    for text in (SAY_FILL, "điền số điện thoại của người nộp là 0912345678", "thêm email cho tôi",
                 "nhập dân tộc của cha là Kinh", "bổ sung ô quê quán của con", "ghi giúp tôi nghề nghiệp của mẹ là nông",
                 "bo sung ngay sinh cua me la 11/11/1911", "bổ sung các ô còn trống, ngày sinh của mẹ là 11/11/1911"):
        assert field_review.route_edit(conv, proc, text), text
    for text in ("bổ sung", "bổ sung thông tin", "Bổ sung các thông tin còn thiếu", "bổ sung các ô còn trống",
                 "điền tiếp đi", "điền lại", "điền lại tờ khai", "thêm giấy tờ", "bổ sung giấy tờ khác",
                 "tôi muốn bổ sung thêm tệp đính kèm", "điền các ô còn trống như địa chỉ"):
        assert not field_review.route_edit(conv, proc, text), text


async def _loop_asking_phone(conv):
    conv["field_review"]["stats"] = {"filled": 29, "optional": 0, "required": 1}
    start = await _turn(conv, "action", "field_review_start")
    assert _next_of(start)["catalog"] is True  # vòng bản 1 của thủ tục sửa tự do cũng xin tờ khai
    asked = await _turn(conv, "event", "field_review_focus",
                        {"field": dict(PHONE), "stats": {"filled": 29, "optional": 0, "required": 1},
                         "catalog": [dict(f) for f in LOOP_CATALOG]})
    assert "Số điện thoại" in asked.display_md and field_review.asking(conv)
    assert conv["field_review"]["current"]["key"] == PHONE["key"]


async def _say_in_loop_goes_to_edit(conv, edit_llm, text):
    store.push_history(conv, "user", text)
    reply = await _turn(conv, "action", "field_review_answer", {"text": text})
    nxt = _next_of(reply)
    assert nxt["noAutoFocus"] is True and nxt["catalog"] is True and "apply" not in nxt and "focus" not in nxt
    assert conv["field_review"]["edit"] and conv["field_review"]["current"] is None
    edit_llm.plan("chuyen_mon", ten_o_duoc_neu="số giấy tờ tùy thân của người mẹ", co_loi_sua=True, co_gia_tri=True,
                  o=[{"ma": "o5", "viec": "sua"}])
    edit_llm.value({"ma": "o5", "ket_qua": "gia_tri", "gia_tri": "001190000002"})
    arrived = await _turn(conv, "event", "field_review_focus",
                          {"field": None, "stats": {"filled": 29, "optional": 0, "required": 1},
                           "catalog": [dict(f) for f in LOOP_CATALOG]})
    assert _code(conv, MOTHER_ID["key"]) == "o5"
    assert _next_of(arrived)["apply"] == {"key": MOTHER_ID["key"], "value": "001190000002"}


async def test_dang_hoi_so_dien_thoai_ma_noi_sua_so_giay_to_tuy_than_thi_sua_dung_o(edit_llm):
    conv = _edited_conv()
    await _loop_asking_phone(conv)
    await _say_in_loop_goes_to_edit(conv, edit_llm, SAY_ID)


async def test_dang_hoi_so_dien_thoai_ma_noi_ten_o_khac_khong_co_chu_sua(edit_llm):
    conv = _edited_conv()
    await _loop_asking_phone(conv)
    await _say_in_loop_goes_to_edit(conv, edit_llm, "số giấy tờ tùy thân của mẹ là 001190000002")


async def test_tra_loi_dung_o_dang_hoi_van_di_luong_cu(edit_llm, monkeypatch):
    proc = flow.get_procedure(KEY)
    conv = _edited_conv()
    await _loop_asking_phone(conv)
    st = conv["field_review"]
    for text in ("số điện thoại là 0912345678", "0912345678", "sửa lại ô vừa điền",
                 "điền số điện thoại là 0912345678", "bổ sung là 0912345678", "điền 0912345678"):
        assert not field_review._edit_in_loop(conv, proc, st, text), text
    # Đang hỏi Số điện thoại mà nói bổ sung một ô khác → lượt sửa tìm ô theo tên, không hiểu thành số điện thoại.
    for text in (SAY_FILL, "điền giúp ngày sinh của mẹ là 11/11/1911"):
        assert field_review._edit_in_loop(conv, proc, st, text), text
    interpret = AsyncMock(return_value=_fr_agent.Answer("value", "0912345678"))
    monkeypatch.setattr(_fr_agent, "interpret", interpret)
    store.push_history(conv, "user", "số điện thoại là 0912345678")
    reply = await _turn(conv, "action", "field_review_answer", {"text": "số điện thoại là 0912345678"})
    assert interpret.await_count == 1 and "edit" not in conv["field_review"]
    assert _next_of(reply)["apply"]["key"] == PHONE["key"]


# ── Ô cổng khoá (thông tin người nộp theo tài khoản…): nói sửa ô khoá thì báo không sửa được, không sửa ô khác thay ──

SUBMITTER_NAME = {**_field("citizenHoTenNguoiNop", "Họ, chữ đệm, tên", value="NGUYỄN VĂN C"),
                  "section": "Thông tin người nộp", "locked": True}
SUBMITTER_ID = {**_field("citizenSoDinhDanhNguoiNop", "Số định danh cá nhân", value=""),
                "section": "Thông tin người nộp", "locked": True}
OTHER_RELATION = {**_field("citizenQuanHeKhac", "Quan hệ khác", value="Cô"), "section": "Thông tin người nộp"}
LOCKED_CATALOG = [SUBMITTER_NAME, SUBMITTER_ID, OTHER_RELATION, *CATALOG]
SAY_SUBMITTER = "sửa thông tin người nộp là Phạm Văn Tỷ"


async def _open_locked_edit(conv, text=SAY_SUBMITTER):
    store.push_history(conv, "user", text)
    await _turn(conv, "action", "field_review_edit", {"text": text})
    return await _turn(conv, "event", "field_review_focus",
                       {"field": None, "stats": dict(EDIT_STATS), "catalog": [dict(f) for f in LOCKED_CATALOG]})


def test_o_khoa_giu_co_trong_ban_do_to_khai_va_khong_bao_gio_duoc_hoi():
    proc = flow.get_procedure(KEY)
    assert field_review._field(SUBMITTER_NAME)["locked"] is True
    assert "locked" not in field_review._field(OTHER_RELATION)
    st = {"catalog": [field_review._field(f) for f in LOCKED_CATALOG], "required_first": True}
    # Ô khoá còn trống (Số định danh) không phải ô kế tiếp để hỏi.
    assert _v2.planned_focus(proc, st) == ""
    block = _ctx.form_block(_ctx.build(st))
    assert "Họ, chữ đệm, tên · chữ · NGUYỄN VĂN C · KHÓA" in block
    assert "Số định danh cá nhân · chữ · trống · KHÓA" in block and "bắt buộc · KHÓA" not in block


async def test_sua_o_bi_khoa_thi_bao_khong_sua_duoc_khong_sua_o_khac(edit_llm):
    conv = _edited_conv()
    edit_llm.plan("chuyen_mon", ten_o_duoc_neu="thông tin người nộp", co_loi_sua=True, co_gia_tri=True,
                  o=[{"ma": "o1", "viec": "sua"}])
    reply = await _open_locked_edit(conv)
    assert _code(conv, SUBMITTER_NAME["key"]) == "o1"
    assert "KHÓA" in edit_llm.calls[0][1][-1]["content"]
    assert [p for p, _ in edit_llm.calls] == ["field_review_coordinator"]  # không giao chuyên môn
    assert not any(a.get("type") == "field_review_next" for a in reply.actions)  # không điền ô nào
    lead = _lead_mds(reply)[0]
    assert lead.startswith("🔒 Ô **Họ, chữ đệm, tên** · *Người nộp*") and "không sửa được" in lead
    assert reply.tts_text.startswith("Ô Họ chữ đệm tên đã bị cổng khoá nên tôi không sửa được")
    assert reply.display_md == vi.FR_EDIT_MORE["md"] and {"type": "field_review_stop"} in reply.actions
    assert _sends(reply) == ["__action:tpm_result_method", "__action:tpm_submit"]
    st = conv["field_review"]
    assert not st["running"] and "edit" not in st and not st.get("log")


async def test_noi_sua_o_khoa_chua_noi_gia_tri_cung_bao_khong_sua_duoc(edit_llm):
    conv = _edited_conv()
    edit_llm.plan("di_toi", toi="o2", cau_hoi="Công dân nói số định danh đúng giúp tôi ạ.")
    reply = await _open_locked_edit(conv, "sửa số định danh của người nộp")
    assert "Số định danh cá nhân" in _lead_mds(reply)[0] and "không sửa được" in _lead_mds(reply)[0]
    assert not any(a.get("type") == "field_review_next" for a in reply.actions)
    assert not conv["field_review"]["running"]


async def test_cau_sua_ca_o_khoa_lan_o_sua_duoc_thi_van_sua_o_kia(edit_llm):
    conv = _edited_conv()
    edit_llm.plan("chuyen_mon", ten_o_duoc_neu="họ tên người nộp, họ tên chồng", co_loi_sua=True, co_gia_tri=True,
                  o=[{"ma": "o1", "viec": "sua"}, {"ma": "o5", "viec": "sua"}])
    edit_llm.value({"ma": "o5", "ket_qua": "gia_tri", "gia_tri": "NGUYỄN VĂN B"})
    reply = await _open_locked_edit(conv, "sửa họ tên người nộp và họ tên chồng là Nguyễn Văn B")
    assert _code(conv, SPOUSE_NAME["key"]) == "o5"
    assert _next_of(reply)["apply"] == {"key": SPOUSE_NAME["key"], "value": "NGUYỄN VĂN B"}
    assert "không sửa được" in _lead_mds(reply)[0]
    specialist_prompt = next(m for p, m in edit_llm.calls if p == "field_review_specialist")[-1]["content"]
    assert "NGUYỄN VĂN C" not in specialist_prompt  # ô khoá không được giao chuyên môn
