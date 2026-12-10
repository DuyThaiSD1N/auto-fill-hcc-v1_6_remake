"""Đánh giá hồ sơ trên Cổng DVC quốc gia ("Dịch vụ công của tôi") — tài khoản Bắc Ninh (chat/dvc_rating.py)."""
import json

from app.account_settings import service as account_settings
from app.channels.handfree.chat import dvc_rating, flow, store
from app.channels.handfree.chat.intents import Intent

CAPS = {"supportsDvcRating": True, "supportsRating": True}


def _conv(caps=CAPS, setting=True, lang="vi") -> dict:
    conv = store.new_conversation()
    conv.update({
        "client_capabilities": dict(caps), "lang": lang,
        "auth_user": {"id": "u1", "username": "quay", "province_slug": "bacninh", "dvcRatingAssist": setting},
    })
    return conv


def _items() -> list[dict]:
    return [
        {"tab": "proc", "no": "H01.1-000001-000001", "code": "2.000815.01",
         "title": "2.000815.01 Chứng thực bản sao từ bản chính", "status": "Chờ tiếp nhận", "unit": "UBND phường A",
         "date": "01/12/2026 10:00", "rated": ""},
        {"tab": "proc", "no": "H01.1-000001-000002", "code": "1.004873.01",
         "title": "1.004873.01 Thủ tục cấp Giấy xác nhận tình trạng hôn nhân", "rated": "rat"},
        {"tab": "done", "no": "H01.1-000001-000003", "code": "1.000894.01",
         "title": "1.000894.01 Thủ tục đăng ký kết hôn", "rated": ""},
        {"tab": "draft", "no": "", "title": "Thủ tục đăng ký khai sinh", "rated": ""},
    ]


def _chip_sends(r) -> list[str]:
    return [c.get("send") for c in r.chips]


async def _turn(conv, kind, value, payload=None):
    return await flow.handle_turn(conv, Intent(kind, value, payload or {}))


def test_cai_dat_chi_tai_khoan_bac_ninh_mac_dinh_theo_don_vi():
    bn = {"tinh": "Tỉnh Bắc Ninh", "xa": "Phường Bắc Giang"}
    vy = {"tinh": "Tỉnh Bắc Ninh", "xa": "Phường Việt Yên"}
    other = {"tinh": "Tỉnh Ninh Bình", "xa": ""}
    assert account_settings.resolve(bn)["dvcRatingAssist"] is True
    assert account_settings.resolve(vy)["dvcRatingAssist"] is False
    assert account_settings.resolve(other)["dvcRatingAssist"] is False
    assert account_settings.resolve(bn)["dvcRatingAssistAvailable"] is True
    assert account_settings.resolve(other)["dvcRatingAssistAvailable"] is False
    # Tài khoản đã tự lưu thì theo giá trị đã lưu.
    assert account_settings.resolve({**vy, "account_settings": {"dvcRatingAssist": True}})["dvcRatingAssist"] is True
    assert account_settings.resolve({**bn, "account_settings": {"dvcRatingAssist": False}})["dvcRatingAssist"] is False


def test_nut_thu_ba_chi_khi_du_dieu_kien():
    assert f"__action:{dvc_rating.OPEN}" in _chip_sends(flow._logout_choice_reply(conv=_conv()))
    for conv in (_conv(caps={"supportsRating": True}), _conv(setting=False), _conv(lang="hmong")):
        assert _chip_sends(flow._logout_choice_reply(conv=conv)) == [
            "__action:logout_citizen", "__action:continue_dossiers"]
    # Gọi kiểu cũ (không truyền conv) giữ nguyên 2 nút.
    assert len(flow._logout_choice_reply().chips) == 2


def test_muc_trong_danh_sach_thu_tuc_chi_khi_du_dieu_kien():
    entry = flow._service_list_card(_conv()).get("dvcRating")
    assert entry and entry["send"] == f"__action:{dvc_rating.START}"
    for conv in (_conv(caps={"supportsRating": True}), _conv(setting=False)):
        assert "dvcRating" not in flow._service_list_card(conv)


async def test_bam_nut_mo_trang_va_quet():
    conv = _conv()
    r = await _turn(conv, "action", dvc_rating.OPEN)
    assert {"type": "dvc_rating_scan", "url": dvc_rating.LIST_URL} in r.actions
    assert dvc_rating.active(conv)
    # Trang "Dịch vụ công của tôi" là tín hiệu nộp xong của cổng — trong lúc đánh giá không được đẻ lại khối đăng xuất.
    for event in ("submitted", "page_status"):
        r = await _turn(conv, "event", event)
        assert not (r.display_md or r.chips or r.actions)


async def test_quet_xong_hien_the_ho_so_chua_danh_gia():
    conv = _conv()
    await _turn(conv, "action", dvc_rating.OPEN)
    r = await _turn(conv, "event", "dvc_rating_scanned", {"ok": True, "items": _items(), "drafts": 1})
    card = next(c for c in r.cards if c["kind"] == "dvc_rating")
    assert [i["no"] for i in card["items"]] == ["H01.1-000001-000001", "H01.1-000001-000003"]
    assert card["items"][1]["name"] == "Đăng ký kết hôn"
    assert card["drafts"] == 1
    assert "2 hồ sơ chưa đánh giá" in r.display_md and "3 hồ sơ đã nộp" in r.display_md
    sends = [i["send"] for i in flow._card_voice_items(card)]
    assert '__action:dvc_rating_all:{"level": "rat"}' in sends and "__action:dvc_rating_later" in sends


async def test_danh_gia_het_thi_hoi_lai_dang_xuat(monkeypatch):
    events = []

    async def fake_add_event(dossier_id, event_type, data=None, **_):
        events.append((event_type, data))

    monkeypatch.setattr(dvc_rating.dossiers_repo, "add_event", fake_add_event)
    conv = _conv()
    await _turn(conv, "action", dvc_rating.OPEN)
    await _turn(conv, "event", "dvc_rating_scanned", {"ok": True, "items": _items()})
    r = await _turn(conv, "action", "dvc_rating_all", {"level": "rat"})
    assert r.actions == [{"type": "dvc_rating_apply", "items": ["H01.1-000001-000001", "H01.1-000001-000003"],
                          "level": "rat"}]
    r = await _turn(conv, "event", "dvc_rating_result", {"no": "H01.1-000001-000001", "level": "rat", "ok": True})
    assert not (r.display_md or r.chips)
    r = await _turn(conv, "event", "dvc_rating_result", {"no": "H01.1-000001-000003", "level": "hai", "ok": True})
    assert "Đã đánh giá xong **2/2 hồ sơ**" in r.display_md
    assert _chip_sends(r) == ["__action:logout_citizen", "__action:continue_dossiers"]
    assert r.actions == [{"type": "dvc_rating_end"}]  # cổng chưa xác nhận nộp → chưa chạy đồng hồ tự đăng xuất
    assert conv[dvc_rating.COUNTS_KEY] == {"rat": 1, "hai": 1}
    assert events == [("dvc_rating", {"level": "rat"}), ("dvc_rating", {"level": "hai"})]  # chỉ mức, không mã hồ sơ
    assert "pending" not in conv[dvc_rating.KEY] and not dvc_rating.active(conv)


async def test_cong_da_xac_nhan_nop_thi_chay_lai_dong_ho():
    conv = _conv()
    conv["submitted_completed"] = True
    await _turn(conv, "action", dvc_rating.OPEN)
    r = await _turn(conv, "action", "dvc_rating_later")
    assert {"type": "await_logout_choice", "delay_ms": 120_000} in [{k: v for k, v in a.items() if k != "warning"} for a in r.actions]
    assert "2 phút" in r.display_md


async def test_bam_loi_thi_bao_va_cho_chon_lai():
    conv = _conv()
    await _turn(conv, "action", dvc_rating.OPEN)
    await _turn(conv, "event", "dvc_rating_scanned", {"ok": True, "items": _items()})
    r = await _turn(conv, "event", "dvc_rating_result", {"no": "H01.1-000001-000001", "level": "rat", "ok": False})
    assert "chưa bấm được" in r.display_md
    assert dvc_rating.active(conv)


async def test_tu_man_bat_dau_va_chua_dang_nhap():
    conv = _conv()
    r = await _turn(conv, "action", dvc_rating.START)
    assert r.actions[0]["type"] == "dvc_rating_scan"
    assert conv["state"] == dvc_rating.STATE  # sidebar khôi phục phiên không hiện lưới chọn thủ tục
    r = await _turn(conv, "event", "dvc_rating_scanned", {"ok": False, "reason": "login"})
    assert "đăng nhập" in r.display_md and f"__action:{dvc_rating.OPEN}" in _chip_sends(r)
    r = await _turn(conv, "event", "dvc_rating_scanned", {"ok": False, "reason": "login"})
    assert not r.display_md  # nhắc đăng nhập một lần
    await _turn(conv, "action", dvc_rating.OPEN)  # "Thử lại" giữa lượt dở giữ lối vào cũ
    assert conv[dvc_rating.KEY]["origin"] == "home"
    r = await _turn(conv, "event", "dvc_rating_scanned", {"ok": True, "items": [_items()[1]]})
    assert "đã được đánh giá" in r.display_md
    # Lối vào từ danh sách thủ tục: không hỏi đăng xuất, quay lại danh sách thủ tục.
    assert not r.chips and "đăng xuất" not in r.display_md
    assert [c["kind"] for c in r.cards] == ["service_list"] and conv["state"] == "greet"
    assert {"type": "dvc_rating_end"} in r.actions
    # Lượt sau mở từ nút sau khi nộp → hỏi đăng xuất như luồng nộp.
    await _turn(conv, "action", dvc_rating.OPEN)
    r = await _turn(conv, "action", "dvc_rating_later")
    assert _chip_sends(r) == ["__action:logout_citizen", "__action:continue_dossiers"]


async def test_cau_noi_la_nhac_cach_danh_gia_viec_khac_thi_thoi_danh_gia():
    conv = _conv()
    await _turn(conv, "action", dvc_rating.OPEN)
    await _turn(conv, "event", "dvc_rating_scanned", {"ok": True, "items": _items()})
    r = await _turn(conv, "unknown", "", {"free_text": True})
    assert "rất hài lòng cho tất cả" in r.display_md
    await _turn(conv, "action", "repeat")
    assert not dvc_rating.active(conv)


async def test_extension_cu_hoac_tat_cai_dat_khong_vao_luong():
    for conv in (_conv(caps={"supportsRating": True}), _conv(setting=False)):
        assert await dvc_rating.handle(conv, Intent("action", dvc_rating.OPEN)) is None
        r = await dvc_rating.handle(conv, Intent("event", "dvc_rating_scanned", {"ok": True, "items": _items()}))
        assert not (r.display_md or r.cards)


def test_voice_pick_khop_ma_ho_so():
    card = {"items": [{"no": "H01", "name": "Kết hôn"}]}
    picks = [i for i in dvc_rating.voice_items(card) if i["send"].startswith("__action:dvc_rating_pick:")]
    assert {json.loads(i["send"].split(":", 2)[2])["level"] for i in picks} == {"rat", "hai", "khong"}
