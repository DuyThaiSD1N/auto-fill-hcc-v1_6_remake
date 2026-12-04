"""Đi tiếp từ hồ sơ công dân đã mở sẵn trên wizard tư pháp (chat/page_resume.py).

Snapshot trang: tên thủ tục đầu thanh bước khớp nhãn registry + thanh bước và nút đi tiếp cùng chỉ một bước 1–3.
Đồng ý thì KHÔNG mở lại trang thủ tục (mở lại = tạo hồ sơ mới), nhờ extension đọc lại trang để đi tiếp đúng bước.
"""
from app.channels.handfree.chat import flow, page_resume, store
from app.channels.handfree.chat import script_vi as vi
from app.channels.handfree.chat.intents import Intent
from app.channels.handfree.procedure_registry import PROCEDURES, get_procedure

CAPS_CU = {"supportsPageResume": True, "supportsProcedureFirst": True}
CAPS = {**CAPS_CU, "supportsTuPhapMoi": True}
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


# Tên đầu thanh bước (`div.step h2`) đọc từ HTML đã lưu của cổng tư pháp cũ — cổng ghi không thống nhất chữ "Thủ tục"
# ở đầu và phần ngoặc ở cuối.
PORTAL_TITLES = {
    "Thủ tục đăng ký kết hôn": "ket-hon",
    "Thủ tục đăng ký nhận cha, mẹ, con": "dang-ky-nhan-cha-me-con",
    "Thủ tục đăng ký lại kết hôn": "dang-ky-lai-ket-hon",
    "Thủ tục đăng ký khai sinh cho người đã có hồ sơ, giấy tờ cá nhân": "khai-sinh-da-co-ho-so",
    "Thủ tục đăng ký giám hộ": "dang-ky-giam-ho",
    "Thủ tục đăng ký chấm dứt giám hộ": "dang-ky-cham-dut-giam-ho",
    "Thủ tục đăng ký lại khai sinh": "khai-sinh-dang-ky-lai",
    "Đăng ký lại khai tử": "khai-tu-dang-ky-lai",
    "Thủ tục đăng ký kết hôn có yếu tố nước ngoài": "ket-hon-nuoc-ngoai",
    "Thủ tục yêu cầu trợ giúp pháp lý": "yeu-cau-tro-giup-phap-ly",
    "Đăng ký việc nuôi con nuôi trong nước": "dang-ky-nuoi-con-nuoi-trong-nuoc",
    "Thủ tục xác nhận thông tin hộ tịch (Cấp Xã)": "xac-nhan-thong-tin-ho-tich",
    "Cấp Chứng chỉ hành nghề luật sư đối với người được miễn đào tạo nghề luật sư, miễn tập sự hành nghề luật sư":
        "cap-chung-chi-hanh-nghe-luat-su-mien-dao-tao-tap-su",
    "Chứng thực chữ ký người dịch mà người dịch là cộng tác viên dịch thuật của Ủy ban nhân dân cấp xã, tổ chức hành "
    "nghề công chứng": "chung-thuc-chu-ky-nguoi-dich-ctv",
}


def test_moi_thu_tuc_tu_phap_cu_nhan_ra_theo_ten_tren_cong():
    conv = _conv()
    for title, key in PORTAL_TITLES.items():
        page = {"procedureTitle": title, "wizardStep": 2, "wizardButtonStep": 2}
        assert page_resume.target(conv, page_resume.read(page)) == {"key": key, "step": 2}, title


def test_bat_cho_moi_thu_tuc_tu_phap_cu_va_ten_khong_trung():
    procs = [p for p in PROCEDURES if p.get("flowProfile") == "tu-phap"]
    assert len(procs) >= 30 and all(p.get("pageResume") for p in procs)
    keys = [page_resume._title_key(p["label"]) for p in PROCEDURES
            if p.get("pageResume") and not p.get("singlePageDossier")]
    assert len(keys) == len(set(keys))


def test_khong_di_tiep_khi_snapshot_khong_chac():
    conv = _conv()
    assert page_resume.target(conv, page_resume.read(_page(CT, 4))) is None  # bước nhận kết quả
    assert page_resume.target(conv, page_resume.read(_page(CT, 3, button=2))) is None  # đang chuyển bước
    assert page_resume.target(conv, page_resume.read({"wizardStep": 2, "wizardButtonStep": 2})) is None  # không có tên
    other = {"procedureTitle": "Thủ tục đăng ký kết hôn lưu động", "wizardStep": 2, "wizardButtonStep": 2}
    assert page_resume.target(conv, page_resume.read(other)) is None  # tên phải khớp trọn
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


async def test_dang_o_danh_sach_thu_tuc_ma_mo_ho_so_tren_cong_thi_moi_di_tiep_mot_lan():
    probe = Intent("event", page_resume.PROBE_EVENT)
    conv = _conv()
    flow.first_greet(conv, {})
    r = await flow.handle_turn(conv, probe, {"wizardStep": 0})
    assert conv["state"] == "greet" and not r.display_md
    r = await flow.handle_turn(conv, probe, _page(CT, 3))
    assert conv["state"] == "confirm_procedure" and conv["procedure_key"] == CT
    assert "đã mở sẵn" in r.display_md and r.chips[0]["send"] == "__action:goto_login"

    conv["state"] = "greet"  # công dân không đi tiếp, quay về danh sách
    r = await flow.handle_turn(conv, probe, _page(CT, 3))
    assert conv["state"] == "greet" and not r.display_md  # cùng hồ sơ + bước: không mời lại
    r = await flow.handle_turn(conv, probe, _page(CT, 2, button=3))
    assert conv["state"] == "greet" and not r.display_md  # trang đang chuyển bước
    r = await flow.handle_turn(conv, probe, _page(CT, 2))
    assert conv["state"] == "confirm_procedure" and "Kê khai thông tin" in r.display_md


async def test_tin_do_trang_ngoai_man_danh_sach_hoac_extension_cu_thi_im_lang():
    probe = Intent("event", page_resume.PROBE_EVENT)
    conv = _conv()
    flow.first_greet(conv, {})
    await flow.handle_turn(conv, Intent("action", "pick_procedure", {"key": KH}), {})
    r = await flow.handle_turn(conv, probe, _page(CT, 3))
    assert conv["procedure_key"] == KH and not r.display_md and not r.cards

    conv = _conv(caps={"supportsProcedureFirst": True})
    flow.first_greet(conv, {})
    r = await flow.handle_turn(conv, probe, _page(CT, 3))
    assert conv["state"] == "greet" and not r.display_md


TTHN = "xac-nhan-tinh-trang-hon-nhan"


def _one_page_url(key: str) -> str:
    formality = get_procedure(key)["keKhaiUrl"].rsplit("/", 1)[1]
    return (f"https://dichvucong.gov.vn/nop-ho-so?formalityCaseId=00000000-0000-0000-0000-000000000000"
            f"&formalityId={formality}&departmentId=00000000-0000-0000-0000-000000000001&isFormalityCaseTest=false")


def test_tu_phap_moi_nhan_ra_trang_nop_mot_trang_theo_formality_id():
    procs = [p for p in PROCEDURES if p.get("flowProfile") == "tu-phap-moi"]
    assert len(procs) >= 7 and all(p.get("pageResume") and p.get("singlePageDossier") for p in procs)
    conv = _conv()
    for proc in procs:
        page = page_resume.read({"formKind": "surveyjs"}, _one_page_url(proc["key"]))
        assert page_resume.target(conv, page) == {"key": proc["key"], "step": page_resume.SINGLE_PAGE}, proc["key"]


def test_tu_phap_moi_chua_chac_thi_khong_di_tiep():
    conv = _conv()
    url = _one_page_url(TTHN)
    assert page_resume.target(conv, page_resume.read({}, url)) is None  # form chưa dựng
    assert page_resume.target(conv, page_resume.read({"formKind": "surveyjs"}, url.replace("formalityId=0", "formalityId=f"))) is None
    tinh = url.replace("https://dichvucong.gov.vn/", "https://dichvucong.bacninh.gov.vn/")
    assert page_resume.target(conv, page_resume.read({"formKind": "surveyjs"}, tinh)) is None
    # Thủ tục một trang không có thanh bước: tên của nó trên thanh bước không ra thủ tục một trang.
    assert page_resume.target(conv, page_resume.read(_page(TTHN, 2))) is None
    # Extension chưa hỗ trợ trang một trang → không mời đi tiếp (luồng sẽ báo chưa hỗ trợ).
    old = _conv(caps=CAPS_CU)
    assert page_resume.target(old, page_resume.read({"formKind": "surveyjs"}, url)) is None


async def test_tu_phap_moi_bat_dau_tren_trang_mo_san_thi_di_tiep_khong_mo_lai():
    conv = _conv()
    r = flow.first_greet(conv, {"formKind": "surveyjs"}, _one_page_url(TTHN))
    assert conv["state"] == "confirm_procedure" and conv["procedure_key"] == TTHN
    assert "đã mở sẵn" in r.display_md and "Kê khai thông tin và thành phần hồ sơ" in r.display_md
    r = await flow.handle_turn(conv, Intent("action", "goto_login"), {"formKind": "surveyjs"},
                               client_url=_one_page_url(TTHN))
    assert not _navigates(r) and {"type": "verify_portal_state"} in r.actions


async def test_tu_phap_moi_o_danh_sach_thu_tuc_cung_moi_di_tiep():
    conv = _conv()
    flow.first_greet(conv, {})
    r = await flow.handle_turn(conv, Intent("event", page_resume.PROBE_EVENT), {"formKind": "surveyjs"},
                               client_url=_one_page_url(TTHN))
    assert conv["state"] == "confirm_procedure" and conv["procedure_key"] == TTHN and "đã mở sẵn" in r.display_md


async def test_chon_thu_tuc_khac_tren_the_mo_san_ve_danh_sach_khong_moi_lai():
    conv = _conv()
    r = flow.first_greet(conv, _page(CT, 1))
    other = r.chips[1]
    assert other["label"] == "Chọn thủ tục khác" and other["send"] == f"__action:{page_resume.DECLINE_ACTION}"
    r = await flow.handle_turn(conv, Intent("action", page_resume.DECLINE_ACTION), _page(CT, 1))
    assert conv["state"] == "greet" and conv["procedure_key"] is None
    assert any(c.get("kind") == "service_list" for c in r.cards) and "đã mở sẵn" not in r.display_md
    r = await flow.handle_turn(conv, Intent("event", page_resume.PROBE_EVENT), _page(CT, 1))
    assert conv["state"] == "greet" and not r.display_md  # màn danh sách không mời lại đúng hồ sơ đó
    # Chọn thủ tục bình thường (không có hồ sơ mở sẵn) giữ nút cũ: sidebar mở phiên mới như trước.
    r = await flow.handle_turn(conv, Intent("action", "pick_procedure", {"key": KH}), {})
    assert r.chips[1]["send"] == "__action:new_procedure"


async def test_noi_khong_hoac_lam_thu_tuc_khac_tren_the_mo_san_thi_danh_sach_khong_moi_lai():
    probe = Intent("event", page_resume.PROBE_EVENT)
    for said in (Intent("deny"), Intent("action", "new_procedure", {"_voice": True})):
        conv = _conv()
        flow.first_greet(conv, _page(KH, 2))
        r = await flow.handle_turn(conv, said, _page(KH, 2))
        assert conv["state"] == "greet" and any(c.get("kind") == "service_list" for c in r.cards), said
        r = await flow.handle_turn(conv, probe, _page(KH, 2))
        assert conv["state"] == "greet" and not r.display_md, said
        # Sang bước khác trên cổng là trang mới → mời lại.
        r = await flow.handle_turn(conv, probe, _page(KH, 3))
        assert conv["state"] == "confirm_procedure" and "đã mở sẵn" in r.display_md, said
