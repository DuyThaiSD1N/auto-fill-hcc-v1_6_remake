"""Hẹn tự đăng xuất sau nộp luôn kèm chữ hộp đếm ngược 30 giây cuối — kể cả lúc card đánh giá đang mở (câu hỏi đăng
xuất chỉ hiện sau khi đánh giá xong, bỏ qua đánh giá thì trước đây tự đăng xuất không báo)."""
from app.channels.handfree.chat import flow
from app.channels.handfree.chat import script_mong as mong
from app.channels.handfree.chat import script_vi as vi


def _warning(reply):
    acts = [a for a in reply.actions if a.get("type") == "await_logout_choice"]
    assert len(acts) == 1
    return acts[0]["warning"]


def test_card_danh_gia_kem_hop_dem_nguoc():
    w = _warning(flow._rating_card_reply({}))
    assert w["before_ms"] == 30_000
    assert w["text"] == vi.LOGOUT_WARNING["md"] and "{s}" in w["text"]
    assert (w["ok"], w["stay"]) == ("Đã hiểu", "Không đăng xuất, nộp thêm hồ sơ")
    assert "textHmong" not in w


def test_cau_hoi_dang_xuat_cung_kem_hop_dem_nguoc():
    assert _warning(flow._logout_choice_reply())["tts"] == vi.LOGOUT_WARNING["tts"]


def test_tieng_mong_gui_kem_ban_mong():
    token = flow._TURN_LANG.set("hmong")
    try:
        w = _warning(flow._rating_card_reply({}))
    finally:
        flow._TURN_LANG.reset(token)
    assert w["textHmong"] == mong.LOGOUT_WARNING["md"]
    assert w["ttsHmong"] == mong.LOGOUT_WARNING["tts"]
    assert (w["okHmong"], w["stayHmong"]) == (mong.LOGOUT_WARNING["ok"], mong.LOGOUT_WARNING["stay"])
