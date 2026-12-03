"""Đi tiếp từ hồ sơ công dân đã mở sẵn trên wizard tư pháp (chat/page_resume.py).

Snapshot trang: tên thủ tục đầu thanh bước khớp nhãn registry + thanh bước và nút đi tiếp cùng chỉ một bước 1–3.
Đồng ý thì KHÔNG mở lại trang thủ tục (mở lại = tạo hồ sơ mới), nhờ extension đọc lại trang để đi tiếp đúng bước.
"""
from app.channels.handfree.chat import flow, page_resume, store
from app.channels.handfree.chat import script_vi as vi
from app.channels.handfree.chat.intents import Intent
from app.channels.handfree.procedure_registry import get_procedure

CAPS = {"supportsPageResume": True, "supportsProcedureFirst": True}
CT = "chung-thuc-ban-sao"
KH = "ket-hon"
LOC = {"province": "Thành phố Đà Nẵng", "ward": "Phường Hải Châu"}


def _page(key: str, step: int, button: int | None = None) -> dict:
    return {"procedureTitle": get_procedure(key)["label"], "wizardStep": step,
            "wizardButtonStep": step if button is None else button}


def _conv(caps=CAPS) -> dict:
    conv = store.new_conversation()
    conv.update({"client_capabilities": dict(caps), "location": dict(LOC)})
    return conv


def _navigates(r) -> bool:
    return any(a.get("type") == "navigate" for a in r.actions)


def test_nhan_ra_thu_tuc_theo_ten_va_buoc_khop_nut():
    conv = _conv()
    for step in (1, 2, 3):
        assert page_resume.target(conv, page_resume.read(_page(CT, step))) == {"key": CT, "step": step}
    assert page_resume.target(conv, page_resume.read(_page(KH, 2))) == {"key": KH, "step": 2}


def test_khong_di_tiep_khi_snapshot_khong_chac():
    conv = _conv()
    assert page_resume.target(conv, page_resume.read(_page(CT, 4))) is None  # bước nhận kết quả
    assert page_resume.target(conv, page_resume.read(_page(CT, 3, button=2))) is None  # đang chuyển bước
    assert page_resume.target(conv, page_resume.read({"wizardStep": 2, "wizardButtonStep": 2})) is None  # không có tên
    other = {"procedureTitle": "Thủ tục đăng ký kết hôn có yếu tố nước ngoài", "wizardStep": 2, "wizardButtonStep": 2}
    assert page_resume.target(conv, page_resume.read(other)) is None  # tên phải khớp trọn, thủ tục chưa bật
    assert page_resume.target(_conv(caps={}), page_resume.read(_page(CT, 3))) is None  # extension cũ


def test_bat_dau_tren_ho_so_mo_san_vao_thang_xac_nhan_khong_the_chon_noi():
    conv = _conv()
    r = flow.first_greet(conv, _page(CT, 3))
    assert conv["state"] == "confirm_procedure" and conv["procedure_key"] == CT
    assert "đã mở sẵn" in r.display_md and "Thành phần hồ sơ" in r.display_md
    assert not any(c.get("kind") == "location_picker" for c in r.cards)
    assert r.chips[0]["send"] == "__action:goto_login"


def test_extension_cu_hoac_buoc_4_thi_chao_nhu_cu():
    for conv, page in ((_conv(caps={"supportsProcedureFirst": True}), _page(CT, 3)), (_conv(), _page(CT, 4))):
        r = flow.first_greet(conv, page)
        assert conv["state"] == "greet"
        assert r.display_md == vi.GREET_PROCEDURE_FIRST["md"]


async def test_dong_y_thi_khong_mo_lai_trang_ma_doc_lai_trang():
    conv = _conv()
    flow.first_greet(conv, _page(KH, 2))
    r = await flow.handle_turn(conv, Intent("action", "goto_login"), _page(KH, 2))
    assert conv["state"] == "guide_login" and conv["agency_done"] is True
    assert not _navigates(r)
    assert {"type": "verify_portal_state"} in r.actions
    assert "Kê khai thông tin" in r.display_md


async def test_cong_dan_tu_doi_buoc_truoc_khi_dong_y_thi_di_tu_buoc_moi():
    conv = _conv()
    flow.first_greet(conv, _page(KH, 2))
    r = await flow.handle_turn(conv, Intent("action", "goto_login"), _page(KH, 3))
    assert not _navigates(r) and "Thành phần hồ sơ" in r.display_md


async def test_trang_khong_con_ho_so_hoac_doi_noi_thi_mo_trang_nhu_cu():
    conv = _conv()
    flow.first_greet(conv, _page(CT, 1))
    r = await flow.handle_turn(conv, Intent("action", "goto_login"), {"wizardStep": 0})
    assert _navigates(r)

    conv = _conv()
    flow.first_greet(conv, _page(CT, 1))
    conv["location"] = {"province": "Thành phố Đà Nẵng", "ward": "Phường Thanh Khê"}
    r = await flow.handle_turn(conv, Intent("action", "goto_login"), _page(CT, 1))
    assert _navigates(r)


async def test_chon_the_thu_tuc_trung_trang_dang_mo_cung_di_tiep():
    conv = _conv()
    flow.first_greet(conv, {})
    r = await flow.handle_turn(conv, Intent("action", "pick_procedure", {"key": CT}), _page(CT, 3))
    assert "đã mở sẵn" in r.display_md
    r = await flow.handle_turn(conv, Intent("action", "pick_procedure", {"key": KH}), _page(CT, 3))
    assert "đã mở sẵn" not in r.display_md  # thủ tục khác trang đang mở → luồng thường


async def test_che_do_mong_van_di_tiep_nhung_khong_noi_cau_chua_dich():
    conv = _conv()
    conv["lang"] = "hmong"
    r = flow.first_greet(conv, _page(CT, 3))
    assert conv["state"] == "confirm_procedure"
    assert "đã mở sẵn" not in r.display_md
    r = await flow.handle_turn(conv, Intent("action", "goto_login"), _page(CT, 3))
    assert not _navigates(r) and {"type": "verify_portal_state"} in r.actions
    assert r.display_md == ""
