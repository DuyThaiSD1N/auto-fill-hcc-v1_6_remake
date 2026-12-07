"""Luồng HkdOnline không có vòng hỏi đáp (thay đổi nội dung, chấm dứt, tạm ngừng, cấp lại GCN): điền + đính xong phải
qua "Chuẩn bị" (Trang xác nhận) mới có nút Nộp — trợ lý đưa nút Chuẩn bị → Nộp khi extension có lệnh đó."""

from app.channels.handfree.chat import flow, hkd_tro_ly
from app.channels.handfree.chat.intents import Intent
from app.channels.handfree.procedure_registry import get_procedure

KEY = "dang-ky-thay-doi-noi-dung-ho-kinh-doanh"
CAPS = {hkd_tro_ly.PREPARE_CAPABILITY: True, hkd_tro_ly.SUBMIT_CAPABILITY: True}


def _conv(**caps):
    return {"procedure_key": KEY, "lang": "vi", "state": "done", "attach_done": True,
            "client_capabilities": caps}


def _sends(chips):
    return [c["send"] for c in chips]


def test_xong_luong_thay_doi_co_nut_chuan_bi_khi_extension_co_lenh():
    proc = get_procedure(KEY)
    assert "__action:hkd_prepare" in _sends(flow._business_done_chips(proc, _conv(**CAPS)))
    # Extension cũ không gửi cờ → giữ nguyên nhóm nút cũ.
    assert "__action:hkd_prepare" not in _sends(flow._business_done_chips(proc, _conv()))
    # Tiếng Mông: câu chuẩn bị / nộp chưa có bản Mông → không bật.
    assert "__action:hkd_prepare" not in _sends(flow._business_done_chips(proc, {**_conv(**CAPS), "lang": "hmong"}))


def test_chuan_bi_xong_thi_co_nut_nop_roi_nop():
    proc, conv = get_procedure(KEY), _conv(**CAPS)
    r = hkd_tro_ly.handle_nop(conv, proc, Intent("action", "hkd_prepare"))
    assert r.actions == [{"type": "hkd_prepare"}]
    r = hkd_tro_ly.handle_nop(conv, proc, Intent("event", "hkd_prepared", {"ok": True}))
    assert hkd_tro_ly.SUBMIT_SEND in _sends(r.chips)
    r = hkd_tro_ly.handle_nop(conv, proc, Intent("action", "hkd_submit"))
    assert r.actions == [{"type": "hkd_submit"}]
    r = hkd_tro_ly.handle_nop(conv, proc, Intent("event", "hkd_submit_failed"))
    assert hkd_tro_ly.SUBMIT_SEND in _sends(r.chips)


def test_cong_bao_loi_thi_doc_loi_va_cho_chuan_bi_lai():
    proc, conv = get_procedure(KEY), _conv(**CAPS)
    hkd_tro_ly.handle_nop(conv, proc, Intent("action", "hkd_prepare"))
    r = hkd_tro_ly.handle_nop(conv, proc, Intent("event", "hkd_prepared", {"ok": False, "errors": ["Lỗi A", "Lỗi B"]}))
    assert "Lỗi A" in r.display_md and "Lỗi B" in r.display_md
    assert "__action:hkd_prepare" in _sends(r.chips)
    # Chưa chuẩn bị thì lệnh nộp không chạy.
    assert hkd_tro_ly.handle_nop(conv, proc, Intent("action", "hkd_submit")).actions == []


def test_bao_trung_ket_qua_hoac_chua_xong_thi_bo_qua():
    proc = get_procedure(KEY)
    conv = _conv(**CAPS)
    assert hkd_tro_ly.handle_nop(conv, proc, Intent("event", "hkd_prepared", {"ok": True})).display_md == ""
    assert hkd_tro_ly.handle_nop({**_conv(**CAPS), "attach_done": False}, proc,
                                 Intent("action", "hkd_prepare")) is None
