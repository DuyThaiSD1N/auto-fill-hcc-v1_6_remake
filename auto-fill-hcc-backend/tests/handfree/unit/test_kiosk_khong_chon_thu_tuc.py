"""Kiosk tự phục vụ (trợ lý chạy qua proxy của agent, extension khai `kioskRuntime`).

App kiosk có màn chọn thủ tục riêng và chỉ ghi nhận hồ sơ đi qua màn đó, nên trên kiosk trợ lý KHÔNG đưa danh sách / tìm
thủ tục: chỉ chào, gõ hay nói tên/mã thủ tục cũng không chọn được; hồ sơ mở ra từ app thì đi tiếp bằng page_resume.
Client không khai cờ (máy cán bộ, bản trên chợ) giữ nguyên luồng cũ.
"""
from app.channels.handfree.chat import flow, page_resume, store
from app.channels.handfree.chat import script_mong as mong
from app.channels.handfree.chat import script_vi as vi
from app.channels.handfree.chat.intents import Intent
from app.channels.handfree.procedure_registry import get_procedure

MAY = {"supportsPageResume": True, "supportsProcedureFirst": True, "supportsTuPhapMoi": True}
KIOSK = {**MAY, "kioskRuntime": True}
CT = "chung-thuc-ban-sao"
LOC = {"province": "Thành phố Đà Nẵng", "ward": "Phường Hải Châu"}


def _conv(caps) -> dict:
    conv = store.new_conversation()
    conv.update({"client_capabilities": dict(caps), "location": dict(LOC)})
    return conv


def _page(key: str, step: int) -> dict:
    return {"procedureTitle": get_procedure(key)["label"], "wizardStep": step, "wizardButtonStep": step}


def _service_card(r) -> dict:
    return next(c for c in r.cards if c.get("kind") == "service_list")


def test_kiosk_chi_chao_khong_co_danh_sach_tim_kiem():
    conv = _conv(KIOSK)
    r = flow.first_greet(conv, {})
    card = _service_card(r)
    assert card["kiosk"] is True and card["items"] == [] and card["greeting"] is True
    assert "counterTools" not in card and "dvcRating" not in card
    assert card["kioskHint"] == vi.KIOSK_HOME_HINT["md"]
    assert r.display_md == vi.KIOSK_GREET["md"]
    assert not any(a.get("type") == "listen_after_tts" for a in r.actions), "không có thủ tục để nói tên"


def test_may_can_bo_giu_nguyen_danh_sach():
    conv = _conv(MAY)
    r = flow.first_greet(conv, {})
    card = _service_card(r)
    assert card["items"] and "kiosk" not in card


async def test_kiosk_go_ten_ma_thu_tuc_khong_chon_duoc():
    for intent in (
        Intent("pick_procedure", CT),
        Intent("procedure_unclear", payload={"candidates": [CT, "ket-hon"]}),
        Intent("action", "pick_procedure", {"key": CT}),
        Intent("unknown", payload={"free_text": True}),
    ):
        conv = _conv(KIOSK)
        flow.first_greet(conv, {})
        r = await flow.handle_turn(conv, intent, {})
        assert conv["state"] == "greet" and not conv.get("procedure_key"), intent
        assert r.display_md == vi.KIOSK_CHOOSE_ON_APP["md"], intent
        assert not r.cards, "câu nhắc là bong bóng chat thường, không vẽ lại lời chào"


async def test_kiosk_ho_so_mo_tu_app_van_di_tiep_nut_khong_phai_thay_chon_thu_tuc_khac():
    decline = {"label": "Không phải", "send": f"__action:{page_resume.DECLINE_ACTION}"}
    conv = _conv(KIOSK)
    r = flow.first_greet(conv, _page(CT, 2))
    assert conv["state"] == "confirm_procedure" and conv["procedure_key"] == CT
    assert r.chips == [r.chips[0], decline] and r.chips[0]["send"] == "__action:goto_login"

    conv = _conv(KIOSK)
    flow.first_greet(conv, {})
    r = await flow.handle_turn(conv, Intent("event", page_resume.PROBE_EVENT), _page(CT, 3))
    assert conv["state"] == "confirm_procedure" and r.chips[1] == decline


async def test_kiosk_khong_phai_ve_loi_chao_nhac_trang_chu_va_khong_moi_lai():
    for said in (Intent("deny"), Intent("action", page_resume.DECLINE_ACTION)):
        conv = _conv(KIOSK)
        flow.first_greet(conv, _page(CT, 1))
        r = await flow.handle_turn(conv, said, _page(CT, 1))
        assert conv["state"] == "greet" and not conv.get("procedure_key"), said
        assert r.display_md == vi.KIOSK_NOT_THIS["md"], said
        assert all(c.get("kiosk") for c in r.cards if c.get("kind") == "service_list"), said
        r = await flow.handle_turn(conv, Intent("event", page_resume.PROBE_EVENT), _page(CT, 1))
        assert conv["state"] == "greet" and not r.display_md, "cùng hồ sơ trên trang không mời lại"


async def test_kiosk_noi_lam_thu_tuc_khac_giua_chung_thi_nhac_chon_tren_kiosk():
    conv = _conv(KIOSK)
    flow.first_greet(conv, _page(CT, 1))
    r = await flow.handle_turn(conv, Intent("action", "new_procedure", {"_voice": True}), _page(CT, 1))
    assert r.display_md == vi.KIOSK_CHOOSE_ON_APP["md"]
    assert not any(a.get("type") == "new_conversation" for a in r.actions)


def test_tro_chuyen_moi_tren_kiosk_khong_moi_ho_so_vua_bo():
    conv = _conv(KIOSK)
    r = flow.first_greet(conv, {**_page(CT, 2), "skipResume": True})
    assert conv["state"] == "greet" and r.display_md == vi.KIOSK_GREET["md"]
    # Tải lại trang: sidebar dựng mới, nhịp dò trang không mang skipResume → mời đi tiếp như thường.
    r = flow._page_resume_probe(conv, "greet")
    assert conv["state"] == "confirm_procedure" and conv["procedure_key"] == CT


def test_kiosk_co_ban_mong():
    for key in ("KIOSK_GREET", "KIOSK_CHOOSE_ON_APP", "KIOSK_HOME_HINT", "KIOSK_NOT_THIS"):
        twin = getattr(mong, key)
        assert twin["md"] and twin["tts"] and twin["tts"] != getattr(vi, key)["tts"], key
