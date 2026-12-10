"""Kiosk: đang làm dở thủ tục A, công dân bấm Home của app kiosk rồi chọn thủ tục B.

Kiosk chỉ có một tab và app không luôn báo được lúc rời hồ sơ cũ, nên sidebar khôi phục phiên A trên trang hồ sơ B. Trang
báo hồ sơ của thủ tục khác → đóng phiên A, phiên mới tự nhận hồ sơ B. Máy cán bộ (không khai kioskRuntime) giữ nguyên.
"""
from app.channels.handfree.chat import flow, page_resume, store
from app.channels.handfree.chat.intents import Intent
from app.channels.handfree.procedure_registry import get_procedure

MAY = {"supportsPageResume": True, "supportsProcedureFirst": True, "supportsTuPhapMoi": True}
KIOSK = {**MAY, "kioskRuntime": True}
A = "chung-thuc-ban-sao"
B = "chung-thuc-chu-ky"
LOC = {"province": "Tỉnh Quảng Trị", "ward": "Xã Đakrông"}
PAGE_STATUS = Intent("event", "page_status", {"loggedIn": True})


def _page(key: str, step: int) -> dict:
    return {"procedureTitle": get_procedure(key)["label"], "wizardStep": step, "wizardButtonStep": step}


def _dang_do(caps: dict, *, started: bool = True) -> dict:
    conv = store.new_conversation()
    conv.update({"client_capabilities": dict(caps), "location": dict(LOC)})
    flow.first_greet(conv, _page(A, 3))
    assert conv["procedure_key"] == A
    if started:
        conv["state"] = "collecting_docs"
        conv["dossier_started_at"] = "2026-12-10T07:10:00"
    else:
        conv["state"] = "confirm_procedure"
        conv.pop("dossier_started_at", None)
    return conv


async def test_kiosk_trang_ho_so_thu_tuc_khac_mo_phien_moi_khong_gui_ma_thu_tuc():
    conv = _dang_do(KIOSK)
    r = await flow.handle_turn(conv, PAGE_STATUS, _page(B, 1))
    assert r.actions == [{"type": "new_conversation", "reason": "new_procedure"}]
    assert conv["state"] == "greet" and not conv.get("procedure_key")
    assert conv["dossier_started_at"] is None, "sổ hồ sơ A không bị đổi sang thủ tục B"


async def test_kiosk_chua_bat_dau_ho_so_thi_di_tiep_thu_tuc_moi_tai_cho():
    conv = _dang_do(KIOSK, started=False)
    r = await flow.handle_turn(conv, PAGE_STATUS, _page(B, 1))
    assert conv["state"] != "greet" and conv["procedure_key"] == B
    assert conv["dossier_started_at"]
    assert not any(a.get("type") == "new_conversation" for a in r.actions)


async def test_kiosk_van_trang_ho_so_cu_khong_doi():
    conv = _dang_do(KIOSK)
    r = await flow.handle_turn(conv, PAGE_STATUS, _page(A, 3))
    assert conv["procedure_key"] == A
    assert not any(a.get("type") == "new_conversation" for a in r.actions)


async def test_may_can_bo_khong_doi_thu_tuc_theo_trang():
    conv = _dang_do(MAY)
    r = await flow.handle_turn(conv, PAGE_STATUS, _page(B, 1))
    assert conv["procedure_key"] == A
    assert not any(a.get("type") == "new_conversation" for a in r.actions)


def test_hai_thu_tuc_cung_ten_tren_cong_coi_la_mot():
    xa = get_procedure("trinh-bao-mat-ho-chieu-pho-thong-cap-xa")
    tinh = get_procedure("trinh-bao-mat-ho-chieu-pho-thong-cap-tinh")
    assert page_resume.same_title(xa, tinh)
    assert not page_resume.same_title(get_procedure(A), get_procedure(B))
