"""Kiosk chỉ một khung web, app kiosk xoá đăng nhập ngay khi một hồ sơ nộp xong → chứng thực không tách nhiều hồ sơ
trên nhiều tab được. Cài đặt máy để tách / công dân chọn nhiều hồ sơ → cảnh báo, hỏi "Trên 1 tab" hay "Tạm thời chưa
đính kèm". Máy quầy giữ nguyên."""
import asyncio

from app.channels.handfree.chat import flow, pipeline_runner
from app.channels.handfree.chat import script_vi as vi

KIOSK = {"kioskRuntime": True}
MOT_TAB = '__action:attach_mode:{"value":"merge"}'


def _conv(**kw):
    base = {
        "_id": "t-kiosk-split", "state": "collecting_docs", "history": [],
        "procedure_key": "chung-thuc-ban-sao", "upload_session_id": "",
        "docs_target": "attachment", "attach_mode": None, "client_capabilities": dict(KIOSK),
    }
    base.update(kw)
    return base


def _capture_run_attach(monkeypatch):
    calls = {}

    async def fake_run_attach(conv_id, sid, key, options):
        calls["options"] = options

    async def one_file(_sid):
        return {"received": 1, "total": 1, "files_count": 1}

    monkeypatch.setattr(pipeline_runner, "run_attach", fake_run_attach)
    monkeypatch.setattr(pipeline_runner, "spawn", lambda coro: asyncio.ensure_future(coro))
    monkeypatch.setattr(flow.upload_service, "progress_of", one_file)
    return calls


def _canh_bao(r):
    assert r.display_md.startswith(vi.KIOSK_SPLIT_WARN["md"][:30])
    assert [(c["label"], c["send"]) for c in r.chips] == [
        ("Trên 1 tab", MOT_TAB), ("Tạm thời chưa đính kèm", "__action:kiosk_attach_later")]


async def test_cai_dat_tach_tren_kiosk_thi_canh_bao_khong_chay_dinh_kem(monkeypatch):
    calls = _capture_run_attach(monkeypatch)
    conv = _conv(attachment_preferences={"attachMode": "split"})
    r = await flow._docs_complete(conv, {"attachmentTarget": True})
    assert conv["state"] == "choosing_attach_mode" and not conv["attach_mode"]
    _canh_bao(r)
    await asyncio.sleep(0)
    assert not calls, "chưa chọn thì chưa được lập kế hoạch đính"


async def test_chon_tren_1_tab_thi_dinh_gop(monkeypatch):
    calls = _capture_run_attach(monkeypatch)
    conv = _conv(state="choosing_attach_mode", attachment_preferences={"attachMode": "split"})
    await flow.handle_turn(conv, flow.Intent("action", "attach_mode", {"value": "merge"}))
    assert conv["state"] == "attaching" and conv["attach_mode"] == "merge"
    await asyncio.sleep(0)
    assert calls["options"]["splitMode"] is False
    # Cài đặt máy vẫn để tách nhưng kiosk không áp: lượt sau không bị đổi lại sang tách.
    assert flow._preset_attach_mode(conv) == "" and not flow._attach_plan_settings_changed(
        {**conv, "attach_plan_attach_mode": "merge"})


async def test_tam_chua_dinh_kem_thi_dung_cho_va_con_nut_tren_1_tab(monkeypatch):
    calls = _capture_run_attach(monkeypatch)
    conv = _conv(state="choosing_attach_mode", attachment_preferences={"attachMode": "split"})
    r = await flow.handle_turn(conv, flow.Intent("action", "kiosk_attach_later"))
    assert conv["state"] == "choosing_attach_mode" and not conv["attach_mode"]
    assert r.display_md == vi.KIOSK_ATTACH_LATER["md"]
    assert [c["send"] for c in r.chips] == [MOT_TAB]
    await asyncio.sleep(0)
    assert not calls


async def test_kiosk_chon_nhieu_ho_so_khi_duoc_hoi_cung_canh_bao(monkeypatch):
    calls = _capture_run_attach(monkeypatch)
    conv = _conv(state="choosing_attach_mode")
    r = await flow.handle_turn(conv, flow.Intent("action", "attach_mode", {"value": "split"}))
    assert conv["state"] == "choosing_attach_mode" and not conv["attach_mode"]
    _canh_bao(r)
    await asyncio.sleep(0)
    assert not calls


async def test_may_quay_van_tach_nhu_cu(monkeypatch):
    _capture_run_attach(monkeypatch)
    conv = _conv(attachment_preferences={"attachMode": "split"}, client_capabilities={})
    await flow._docs_complete(conv, {"attachmentTarget": True})
    assert conv["state"] == "attaching" and conv["attach_mode"] == "split"


async def test_kiosk_noi_cau_khac_o_buoc_nay_thi_hoi_lai_canh_bao(monkeypatch):
    calls = _capture_run_attach(monkeypatch)
    conv = _conv(state="choosing_attach_mode", attachment_preferences={"attachMode": "split"})
    r = await flow._handle_choosing_attach_mode(conv, flow.Intent("unknown"))
    _canh_bao(r)
    assert conv["state"] == "choosing_attach_mode" and not conv["attach_mode"]
    await asyncio.sleep(0)
    assert not calls
