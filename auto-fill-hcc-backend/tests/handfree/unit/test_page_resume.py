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
    # Thủ tục cổng riêng (Bộ VHTTDL, Lai Châu, Bộ Công an, cư trú, liên thông) nhận theo MÃ, không theo tên.
    keys = [page_resume._title_key(p["label"]) for p in PROCEDURES
            if p.get("pageResume") and not p.get("singlePageDossier") and not p.get("maePortal")
            and not any(page_resume.on_host(p, host) for host in page_resume.OWN_PORTAL_HOSTS)
            and not page_resume._lien_thong_codes(p) and not page_resume._cu_tru_page(str(p.get("keKhaiUrl") or ""))]
    assert len(keys) == len(set(keys))
    # Cổng iGate nhận theo tên trong phạm vi từng cổng (cùng tên thủ tục đất đai ở nhiều tỉnh là bình thường).
    for host in page_resume.IGATE_HOSTS:
        procs = [p for p in PROCEDURES if p.get("pageResume") and p.get("maePortal") and page_resume.on_host(p, host)]
        keys = [page_resume._title_key(p["label"]) for p in procs]
        # Trùng tên sau khi bỏ tiền tố chỉ được phép khi mỗi thủ tục khai tên cổng nguyên văn riêng (portalTitles).
        for name in {k for k in keys if keys.count(k) > 1}:
            group = [p for p, k in zip(procs, keys) if k == name]
            exact = [frozenset(page_resume.fold(t) for t in p.get("portalTitles") or []) for p in group]
            assert all(exact) and len(set().union(*exact)) == sum(map(len, exact)), (host, name)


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


# Cổng iGate Bộ Y tế: trang chọn trường hợp nhận theo MaTTHC trên URL, trang kê khai theo tên ở h2 + thanh bước.
CAPS_IGATE = {**CAPS, "supportsPageResumeIgate": True, "supportsMaeDialogChoice": True}
BYT = "dang-ky-hanh-nghe"
BYT_APPLY = "https://dichvucongbyt.moh.gov.vn/vi/padsvc/apply-online/000000000000000000000001?agency=a&process=b"


def _byt_case_url(code: str) -> str:
    return (f"https://dichvucongbyt.moh.gov.vn/vi/nps/apply?MaTTHC={code}&MaCoQuanThucHien=X&MaDVC={code}.01"
            f"&MaTTHCDP={code}&vneid=1")


def _byt_procs() -> list[dict]:
    return [p for p in PROCEDURES if p.get("maePortal")
            and "dichvucongbyt.moh.gov.vn" in ((p.get("detect") or {}).get("urlScope") or [])]


def _matthc(proc: dict) -> str:
    return next(u.split("=", 1)[1] for u in proc["detect"]["urlIncludes"] if u.startswith("MaTTHC="))


def test_igate_byt_nhan_ra_trang_chon_truong_hop_theo_ma_tthc():
    procs = _byt_procs()
    assert len(procs) >= 11 and all(p.get("pageResume") for p in procs)
    conv = _conv(caps=CAPS_IGATE)
    for proc in procs:
        page = page_resume.read({}, _byt_case_url(_matthc(proc)))
        assert page_resume.target(conv, page) == {"key": proc["key"], "step": page_resume.IGATE_CASE}, proc["key"]


# Tiêu đề h2.title đọc trên trang kê khai thật của cổng (trùng nguyên văn nhãn registry).
BYT_TITLES = {
    "Đăng ký hành nghề": "dang-ky-hanh-nghe",
    "Cấp mới giấy phép hoạt động khám bệnh, chữa bệnh": "cap-moi-giay-phep-hoat-dong-kham-benh-chua-benh",
    "Công bố cơ sở đủ điều kiện tiêm chủng": "cong-bo-co-so-du-dieu-kien-tiem-chung",
    "Cấp giấy chứng nhận đủ điều kiện kinh doanh dược thuộc thẩm quyền của Sở Y tế (Cơ sở bán buôn thuốc, nguyên liệu "
    "làm thuốc; Cơ sở bán lẻ thuốc bao gồm nhà thuốc, quầy thuốc, tủ thuốc trạm y tế xã, cơ sở chuyên bán lẻ dược liệu, "
    "thuốc dược liệu, thuốc cổ truyền)": "cap-gcn-du-dieu-kien-kinh-doanh-duoc-so-y-te",
}


def test_igate_byt_nhan_ra_trang_ke_khai_theo_ten_h2_va_buoc():
    conv = _conv(caps=CAPS_IGATE)
    for title, key in BYT_TITLES.items():
        for step, want in ((1, "igate-1"), (2, "igate-2")):
            page = page_resume.read({"procedureTitle": f" {title} ", "wizardStep": step}, BYT_APPLY)
            assert page_resume.target(conv, page) == {"key": key, "step": want}, title
    keys = [page_resume._title_key(p["label"]) for p in _byt_procs()]
    assert len(keys) == len(set(keys))


def test_igate_byt_chua_chac_thi_khong_di_tiep():
    conv = _conv(caps=CAPS_IGATE)
    title = get_procedure(BYT)["label"]
    for step in (0, 3, 4):  # chưa đọc được bước / Hình thức nhận kết quả / Nộp hồ sơ
        assert page_resume.target(conv, page_resume.read({"procedureTitle": title, "wizardStep": step}, BYT_APPLY)) is None
    assert page_resume.target(conv, page_resume.read({"procedureTitle": "Thủ tục lạ", "wizardStep": 1}, BYT_APPLY)) is None
    assert page_resume.target(conv, page_resume.read({}, _byt_case_url("9.999999"))) is None
    # Cổng iGate chưa bật (Bộ Xây dựng) dù URL cùng khuôn.
    moc = BYT_APPLY.replace("dichvucongbyt.moh.gov.vn", "dvc.moc.gov.vn")
    assert page_resume.target(conv, page_resume.read({"procedureTitle": title, "wizardStep": 1}, moc)) is None
    # Extension chưa đọc tên ở h2 / chưa báo trang iGate → giữ luồng cũ.
    assert page_resume.target(_conv(), page_resume.read({}, _byt_case_url(_matthc(get_procedure(BYT))))) is None
    # Tên thủ tục Bộ Y tế lọt vào thanh bước tư pháp không ra thủ tục Bộ Y tế.
    page = {"procedureTitle": title, "wizardStep": 2, "wizardButtonStep": 2}
    assert page_resume.target(conv, page_resume.read(page)) is None


async def test_igate_byt_bat_dau_o_trang_chon_truong_hop_thi_di_tiep_hoi_tren_trang():
    conv = _conv(caps=CAPS_IGATE)
    url = _byt_case_url(_matthc(get_procedure(BYT)))
    r = flow.first_greet(conv, {}, url)
    assert conv["state"] == "confirm_procedure" and conv["procedure_key"] == BYT
    assert "đã mở sẵn" in r.display_md and "Chọn trường hợp giải quyết" in r.display_md
    r = await flow.handle_turn(conv, Intent("action", "goto_login"), {}, client_url=url)
    assert not _navigates(r) and {"type": "verify_portal_state"} in r.actions


async def test_igate_byt_bat_dau_o_trang_ke_khai_buoc_2_thi_di_tiep():
    conv = _conv(caps=CAPS_IGATE)
    page = {"procedureTitle": get_procedure(BYT)["label"], "wizardStep": 2}
    r = flow.first_greet(conv, page, BYT_APPLY)
    assert conv["procedure_key"] == BYT and "Thành phần hồ sơ" in r.display_md
    r = await flow.handle_turn(conv, Intent("action", "goto_login"), page, client_url=BYT_APPLY)
    assert not _navigates(r) and {"type": "verify_portal_state"} in r.actions


async def test_igate_byt_o_danh_sach_thu_tuc_cung_moi_di_tiep():
    conv = _conv(caps=CAPS_IGATE)
    flow.first_greet(conv, {})
    # Trang chọn trường hợp: page_context không có tín hiệu riêng, chỉ URL nhận ra thủ tục.
    r = await flow.handle_turn(conv, Intent("event", page_resume.PROBE_EVENT), {"pageContextCaptured": True},
                               client_url=_byt_case_url(_matthc(get_procedure(BYT))))
    assert conv["state"] == "confirm_procedure" and conv["procedure_key"] == BYT and "đã mở sẵn" in r.display_md


# Cổng iGate Bộ Xây dựng: 13 thủ tục khai urlScope + 8 thủ tục không khai (portalHost); mã TTHC ke_khai_links hoặc
# maThuTuc= trong detect; tên h2 lấy trên cổng thật (một số khác nhãn → portalTitles, có dấu "." ở cuối).
MOC_APPLY = "https://dvc.moc.gov.vn/vi/padsvc/apply-online/000000000000000000000002?agency=a&process=b"
MOC_TITLES = {
    "Cấp mới chứng chỉ hành nghề môi giới bất động sản.": "cap-moi-chung-chi-hanh-nghe-moi-gioi-bat-dong-san",
    "Xóa đăng ký phương tiện": "xoa-dang-ky-phuong-tien-thuy",
    "Cung cấp thông tin quy hoạch đô thị và nông thôn": "cung-cap-thong-tin-quy-hoach",
    "Cấp, cấp lại Giấy phép liên vận giữa Việt Nam và Lào": "cap-giay-phep-lien-van-viet-lao",
    "Cấp, cấp lại Giấy phép liên vận giữa Việt Nam, Lào và Campuchia": "cap-giay-phep-lien-van-viet-lao-campuchia",
    "Thẩm định Báo cáo nghiên cứu khả thi đầu tư xây dựng/Báo cáo nghiên cứu khả thi đầu tư xây dựng điều chỉnh":
        "tham-dinh-bcnckt",
}


def _moc_procs() -> list[dict]:
    return [p for p in PROCEDURES if p.get("pageResume") and p.get("maePortal") and (
        "dvc.moc.gov.vn" in ((p.get("detect") or {}).get("urlScope") or []) or p.get("portalHost") == "dvc.moc.gov.vn")]


def test_igate_moc_moi_thu_tuc_nhan_ra_theo_ma_tren_trang_chon_truong_hop():
    procs = _moc_procs()
    assert len(procs) >= 21
    conv = _conv(caps=CAPS_IGATE)
    for proc in procs:
        codes = page_resume._tthc_codes(proc)
        assert codes, proc["key"]
        for code in codes:
            url = f"https://dvc.moc.gov.vn/vi/nps/apply?MaTTHC={code}&MaCoQuanThucHien=X&vneid=1"
            assert page_resume.target(conv, page_resume.read({}, url)) == {
                "key": proc["key"], "step": page_resume.IGATE_CASE}, proc["key"]


def test_igate_moc_nhan_ra_trang_ke_khai_theo_ten_tren_cong():
    conv = _conv(caps=CAPS_IGATE)
    for title, key in MOC_TITLES.items():
        page = page_resume.read({"procedureTitle": title, "wizardStep": 2}, MOC_APPLY)
        assert page_resume.target(conv, page) == {"key": key, "step": "igate-2"}, title


def test_igate_moc_sua_chua_cai_tao_hai_the_chung_ma_thi_khong_di_tiep():
    conv = _conv(caps=CAPS_IGATE)
    assert not get_procedure("sua-chua-cai-tao-gpxd-cong-trinh").get("pageResume")
    url = "https://dvc.moc.gov.vn/vi/nps/apply?MaTTHC=1.013229&vneid=1"
    assert page_resume.target(conv, page_resume.read({}, url)) is None
    title = ("Cấp giấy phép xây dựng sửa chữa, cải tạo đối với công trình cấp III, cấp IV (công trình Không theo tuyến) "
             "và nhà ở riêng lẻ:")
    assert page_resume.target(conv, page_resume.read({"procedureTitle": title, "wizardStep": 1}, MOC_APPLY)) is None


# Cổng iGate Bộ Nông nghiệp và Môi trường: trang chọn trường hợp có tham số khác đứng trước MaTTHC (CapThucHien=1,2&…).
MAE_APPLY = "https://dichvucongnnmt.mae.gov.vn/vi/padsvc/apply-online/000000000000000000000003?agency=a&process=b"
MAE_TITLES = {
    "Cấp, cấp lại Giấy phép khai thác thủy sản": "cap-giay-phep-khai-thac-thuy-san",
}


def _mae_procs() -> list[dict]:
    host = "dichvucongnnmt.mae.gov.vn"
    return [p for p in PROCEDURES if p.get("pageResume") and p.get("maePortal") and (
        host in ((p.get("detect") or {}).get("urlScope") or []) or p.get("portalHost") == host)]


def test_igate_mae_moi_thu_tuc_nhan_ra_theo_ma_tren_trang_chon_truong_hop():
    procs = _mae_procs()
    assert len(procs) >= 9
    conv = _conv(caps=CAPS_IGATE)
    for proc in procs:
        codes = page_resume._tthc_codes(proc)
        assert codes, proc["key"]
        for code in codes:
            url = (f"https://dichvucongnnmt.mae.gov.vn/vi/nps/apply?CapThucHien=1,2&MaTTHC={code}"
                   "&MaCoQuanThucHien=X&vneid=1")
            assert page_resume.target(conv, page_resume.read({}, url)) == {
                "key": proc["key"], "step": page_resume.IGATE_CASE}, proc["key"]


def test_igate_mae_nhan_ra_trang_ke_khai_theo_ten_tren_cong():
    conv = _conv(caps=CAPS_IGATE)
    for title, key in MAE_TITLES.items():
        for step in (1, 2):
            page = page_resume.read({"procedureTitle": title, "wizardStep": step}, MAE_APPLY)
            assert page_resume.target(conv, page) == {"key": key, "step": f"igate-{step}"}, title


# Cổng iGate Bộ Nội vụ: tên ở h2 trang kê khai đọc trên cổng thật (dấu chấm cuối, chữ thường, ngoặc kép cong).
MOHA_HOST = "dichvucongbnv.moha.gov.vn"
MOHA_APPLY = f"https://{MOHA_HOST}/vi/padsvc/apply-online/000000000000000000000004?agency=a&process=b"
MOHA_TITLES = {
    "Hưởng trợ cấp khi người có công đang hưởng trợ cấp ưu đãi từ trần": "uu-dai-ncc-tu-tran",
    "Giải quyết chế độ trợ cấp thờ cúng liệt sĩ.": "tro-cap-tho-cung-liet-si",
    "Cấp lại Bằng “Tổ quốc ghi công”": "cap-lai-to-quoc-ghi-cong",
    "Bổ sung tình hình thân nhân trong hồ sơ liệt sĩ.": "bo-sung-than-nhan-liet-si",
    "Thăm viếng mộ liệt sĩ.": "tham-vieng-mo-liet-si",
    "Giải quyết chế độ người hoạt động kháng chiến giải phóng dân tộc, bảo vệ tổ quốc và làm nghĩa vụ quốc tế":
        "giai-quyet-che-do-khang-chien",
    "Giải quyết chế độ mai táng phí đối với cựu chiến binh": "giai-quyet-che-do-mai-tang-cuu-chien-binh-2002307",
    "Giải quyết chế độ mai táng phí đối với thanh niên xung phong thời kỳ chống Pháp": "giai-quyet-che-do-mai-tang-thanh-nien-xung-phong-thoi-ky-chong-phap",
    "Đăng ký nội quy lao động của doanh nghiệp": "dang-ky-noi-quy-lao-dong",
    "Di chuyển hồ sơ khi người hưởng trợ cấp ưu đãi thay đổi nơi thường trú": "di-chuyen-ho-so-nguoi-huong-tro-cap",
}


def test_igate_moha_moi_thu_tuc_nhan_ra_theo_ma_tren_trang_chon_co_quan():
    procs = [p for p in PROCEDURES if p.get("pageResume") and p.get("maePortal")
             and MOHA_HOST in ((p.get("detect") or {}).get("urlScope") or [])]
    assert len(procs) >= 15
    conv = _conv(caps=CAPS_IGATE)
    for proc in procs:
        for code in page_resume._tthc_codes(proc):
            url = f"https://{MOHA_HOST}/vi/nps/apply?CapThucHien=1,2&MaTTHC={code}&MaCoQuanThucHien=X&vneid=1"
            assert page_resume.target(conv, page_resume.read({}, url)) == {
                "key": proc["key"], "step": page_resume.IGATE_CASE}, proc["key"]


def test_igate_moha_nhan_ra_trang_ke_khai_theo_ten_tren_cong():
    conv = _conv(caps=CAPS_IGATE)
    for title, key in MOHA_TITLES.items():
        for step in (1, 2):
            page = page_resume.read({"procedureTitle": title, "wizardStep": step}, MOHA_APPLY)
            assert page_resume.target(conv, page) == {"key": key, "step": f"igate-{step}"}, title


# Cổng iGate Bộ Công Thương: thủ tục khai mã ở `code` của entry (sửa đổi khuyến mại) cũng nhận ra ở trang chọn cơ quan.
MOIT_HOST = "dichvucong-tthc.moit.gov.vn"
MOIT_TITLES = {
    "Đăng ký hoạt động khuyến mại đối với chương trình khuyến mại mang tính may rủi thực hiện trên địa bàn 01 tỉnh, "
    "thành phố trực thuộc Trung ương": "dang-ky-khuyen-mai-may-rui-mot-tinh",
    "Cấp Giấy chứng nhận đủ điều kiện an toàn thực phẩm đối với cơ sở sản xuất, kinh doanh thực phẩm":
        "cap-gcn-attp-cong-thuong",
}


def test_igate_moit_nhan_ra_trang_chon_co_quan_va_trang_ke_khai():
    conv = _conv(caps=CAPS_IGATE)
    for code, key in {"2.000004": "dang-ky-khuyen-mai-may-rui-mot-tinh", "2.000591": "cap-gcn-attp-cong-thuong",
                      "2.001474": "thong-bao-sua-doi-bo-sung-noi-dung-chuong-trinh-khuyen-mai"}.items():
        url = f"https://{MOIT_HOST}/vi/nps/apply?CapThucHien=1,2&MaTTHC={code}&MaCoQuanThucHien=X&vneid=1"
        assert page_resume.target(conv, page_resume.read({}, url)) == {"key": key, "step": page_resume.IGATE_CASE}
    apply = f"https://{MOIT_HOST}/vi/padsvc/apply-online/000000000000000000000005?agency=a&process=b"
    for title, key in MOIT_TITLES.items():
        page = page_resume.read({"procedureTitle": title, "wizardStep": 2}, apply)
        assert page_resume.target(conv, page) == {"key": key, "step": "igate-2"}, title


# Cổng iGate tỉnh Khánh Hòa: urlScope ghi tên miền gốc (khanhhoa.gov.vn), trang ở dichvucong.khanhhoa.gov.vn.
KH_HOST = "dichvucong.khanhhoa.gov.vn"
KH_TITLES = {
    "Cấp đổi Giấy chứng nhận quyền sử dụng đất, quyền sở hữu tài sản gắn liền với đất": "cap-doi-gcn-khanh-hoa",
    "Tách thửa hoặc hợp thửa đất.": "tach-thua-hop-thua-dat-khanh-hoa",
    "Đính chính Giấy chứng nhận đã cấp.": "dinh-chinh-gcn-da-cap-khanh-hoa",
    # 14/12/2026: tên trang mới 1.117034 (nhãn registry) và 1.117050; tên cũ vẫn nhận qua portalTitles.
    "Đính chính Giấy chứng nhận quyền sử dụng đất, quyền sở hữu tài sản gắn liền với đất đã cấp khi thực hiện đăng ký "
    "biến động đất đai có sai sót": "dinh-chinh-gcn-da-cap-khanh-hoa",
    "Thu hồi Giấy chứng nhận đã cấp lần đầu không đúng quy định của pháp luật đất đai, đính chính Giấy chứng nhận đã "
    "cấp lần đầu có sai sót do người sử dụng đất phát hiện": "dinh-chinh-gcn-cap-lan-dau-sai-sot-khanh-hoa",
    "Xóa đăng ký biện pháp bảo đảm bằng quyền sử dụng đất, tài sản gắn liền với đất":
        "xoa-dang-ky-bien-phap-bao-dam-khanh-hoa",
}


def test_igate_khanh_hoa_nhan_ra_theo_ten_mien_goc():
    procs = [p for p in PROCEDURES if p.get("pageResume") and page_resume.on_host(p, KH_HOST)]
    assert len(procs) >= 14
    conv = _conv(caps=CAPS_IGATE)
    for proc in procs:
        for code in page_resume._tthc_codes(proc):
            url = f"https://{KH_HOST}/vi/nps/apply?CapThucHien=1,2&MaTTHC={code}&MaCoQuanThucHien=X&vneid=1"
            assert page_resume.target(conv, page_resume.read({}, url)) == {
                "key": proc["key"], "step": page_resume.IGATE_CASE}, proc["key"]
    apply = f"https://{KH_HOST}/vi/padsvc/apply-online/000000000000000000000006?agency=a&process=b"
    for title, key in KH_TITLES.items():
        page = page_resume.read({"procedureTitle": title, "wizardStep": 1}, apply)
        assert page_resume.target(conv, page) == {"key": key, "step": "igate-1"}, title


def test_igate_ten_mien_goc_khong_khop_nham_cong_khac():
    # Cổng bộ "dichvucongbnv.moha.gov.vn" không phải tên miền con của "dichvucong.gov.vn" (urlScope DVCQG).
    proc = {"detect": {"urlScope": ["dichvucong.gov.vn"]}}
    assert not page_resume.on_host(proc, "dichvucongbnv.moha.gov.vn")
    assert page_resume.on_host({"detect": {"urlScope": ["khanhhoa.gov.vn"]}}, KH_HOST)


# Cổng iGate tỉnh Ninh Bình (urlScope ghi host), Lâm Đồng, Tuyên Quang (urlScope tên miền gốc): tên h2 đọc trên cổng thật.
PROVINCE_TITLES = {
    ("dichvucong.ninhbinh.gov.vn", "Cấp đổi Giấy chứng nhận quyền sử dụng đất, quyền sở hữu tài sản gắn liền với đất"):
        "cap-doi-gcn-ninh-binh",
    ("dichvucong.ninhbinh.gov.vn", "Tách thửa hoặc hợp thửa đất."): "tach-thua-hop-thua-dat-ninh-binh",
    ("dichvucong.lamdong.gov.vn", "Giao đất, cho thuê đất đối với trường hợp giao đất, cho thuê đất không đấu giá quyền "
     "sử dụng đất, không đấu thầu lựa chọn nhà đầu tư thực hiện dự án có sử dụng đất; trường hợp giao đất, cho thuê đất "
     "thông qua đấu thầu lựa chọn nhà đầu tư thực hiện dự án có sử dụng đất; giao đất và giao rừng; cho thuê đất và cho "
     "thuê rừng; giao đất, cho thuê đất đồng thời giao khu vực biển để thực hiện hoạt động lấn biển"):
        "giao-thue-dat-giao-rung-gia-han-su-dung-dat",
    ("dichvucong.tuyenquang.gov.vn", "Đăng ký đất đai, tài sản gắn liền với đất, cấp Giấy chứng nhận quyền sử dụng đất, "
     "quyền sở hữu tài sản gắn liền với đất lần đầu đối với hộ gia đình, cá nhân, cộng đồng dân cư, người gốc Việt Nam "
     "định cư ở nước ngoài"): "dang-ky-dat-dai-lan-dau-tuyen-quang",
}


def test_igate_cong_tinh_ninh_binh_lam_dong_tuyen_quang():
    conv = _conv(caps=CAPS_IGATE)
    for host, count in {"dichvucong.ninhbinh.gov.vn": 7, "dichvucong.lamdong.gov.vn": 4,
                        "dichvucong.tuyenquang.gov.vn": 3}.items():
        procs = [p for p in PROCEDURES if p.get("pageResume") and page_resume.on_host(p, host)]
        assert len(procs) >= count, host
        for proc in procs:
            for code in page_resume._tthc_codes(proc):
                url = f"https://{host}/vi/nps/apply?CapThucHien=1,2&MaTTHC={code}&MaCoQuanThucHien=X&vneid=1"
                assert page_resume.target(conv, page_resume.read({}, url)) == {
                    "key": proc["key"], "step": page_resume.IGATE_CASE}, proc["key"]
    for (host, title), key in PROVINCE_TITLES.items():
        page = page_resume.read({"procedureTitle": title, "wizardStep": 2},
                                f"https://{host}/vi/padsvc/apply-online/000000000000000000000007?agency=a")
        assert page_resume.target(conv, page) == {"key": key, "step": "igate-2"}, title


# Cổng iGate Quảng Trị (urlScope tên miền gốc). Sidebar cắt tên ở 400 ký tự, nhiều tên thủ tục đất đai dài hơn; cổng ghi
# "(Quảng Trị)" ở đầu một số tên.
QT_HOST = "dichvucong.quangtri.gov.vn"
QT_BIEN_DONG = "dang-ky-bien-dong-chuyen-nhuong-thua-ke-tang-cho-quang-tri"
QT_GIAO_THUE = "giao-thue-chuyen-muc-dich-dat-quang-tri"


def test_igate_quang_tri_ten_dai_bi_cat_va_ten_tinh_trong_ngoac():
    procs = [p for p in PROCEDURES if p.get("pageResume") and page_resume.on_host(p, QT_HOST)]
    assert len(procs) >= 25
    conv = _conv(caps=CAPS_IGATE)
    apply = f"https://{QT_HOST}/vi/padsvc/apply-online/000000000000000000000009?agency=a"
    cut = page_resume.TITLE_SENT_MAX
    assert len(get_procedure(QT_BIEN_DONG)["label"]) > cut
    for title, key in {
        "Tách thửa hoặc hợp thửa đất": "tach-thua-hop-thua-dat-quang-tri",
        get_procedure(QT_BIEN_DONG)["label"][:cut]: QT_BIEN_DONG,
        ("(Quảng Trị) " + get_procedure(QT_GIAO_THUE)["label"])[:cut]: QT_GIAO_THUE,
    }.items():
        for step, label in ((1, "igate-1"), (2, "igate-2")):
            page = page_resume.read({"procedureTitle": title, "wizardStep": step}, apply)
            assert page_resume.target(conv, page) == {"key": key, "step": label}, title[:60]
    # Tên ngắn hơn mức cắt là tên đủ: không khớp theo phần đầu.
    page = page_resume.read({"procedureTitle": get_procedure(QT_BIEN_DONG)["label"][:120], "wizardStep": 1}, apply)
    assert page_resume.target(conv, page) is None
    # Bước 3 trở đi gần nộp xong: không mời.
    page = page_resume.read({"procedureTitle": "Tách thửa hoặc hợp thửa đất", "wizardStep": 3}, apply)
    assert page_resume.target(conv, page) is None


def test_igate_quang_tri_chu_truong_dau_tu_va_cap_doi_gcn():
    conv = _conv(caps=CAPS_IGATE)
    apply = f"https://{QT_HOST}/vi/padsvc/apply-online/000000000000000000000009?agency=a"
    cap_doi = "Cấp đổi Giấy chứng nhận quyền sử dụng đất, quyền sở hữu tài sản gắn liền với đất"
    for title, key in {
        "Thủ tục chấp thuận chủ trương đầu tư thuộc thẩm quyền của UBND cấp tỉnh":
            "chap-thuan-chu-truong-dau-tu-ubnd-tinh-quang-tri",
        "Thủ tục chấp thuận chủ trương đầu tư của Ban Quản lý quy định tại khoản 7 Điều 33 Nghị định số "
        "31/2021/NĐ-CP": "chap-thuan-chu-truong-dau-tu-bql-quang-tri",
        # Hai thủ tục cấp đổi khác mã, cổng chỉ khác tiền tố "(Quảng Trị)".
        cap_doi: "cap-doi-gcn-quyen-su-dung-dat-quang-tri",
        "(Quảng Trị) " + cap_doi: "cap-doi-gcn-do-dac-lai-quang-tri",
    }.items():
        page = page_resume.read({"procedureTitle": title, "wizardStep": 1}, apply)
        assert page_resume.target(conv, page) == {"key": key, "step": "igate-1"}, title[:60]
    for code, key in (("1.012783", "cap-doi-gcn-quyen-su-dung-dat-quang-tri"),
                      ("1.117058", "cap-doi-gcn-do-dac-lai-quang-tri")):
        url = f"https://{QT_HOST}/vi/nps/apply?CapThucHien=1,2&MaTTHC={code}&MaDVC={code}.01"
        assert page_resume.target(conv, page_resume.read({}, url)) == {"key": key, "step": "igate-truong-hop"}, code


async def test_igate_quang_tri_dong_y_di_tiep_khong_mo_lai_trang():
    conv = _conv(caps=CAPS_IGATE)
    apply = f"https://{QT_HOST}/vi/padsvc/apply-online/000000000000000000000009?agency=a"
    ctx = {"procedureTitle": get_procedure(QT_BIEN_DONG)["label"][:page_resume.TITLE_SENT_MAX], "wizardStep": 1}
    flow.first_greet(conv, ctx, apply)
    assert conv["state"] == "confirm_procedure" and conv["procedure_key"] == QT_BIEN_DONG
    r = await flow.handle_turn(conv, Intent("action", "goto_login"), ctx, client_url=apply)
    assert conv["state"] == "guide_login" and not _navigates(r)
    assert any(a.get("type") == "verify_portal_state" for a in r.actions)


# Cổng Bộ GD&ĐT: thủ tục không maePortal (DVCQG vào thẳng trang kê khai) → chỉ đi tiếp ở trang kê khai.
MOET_HOST = "dvc.moet.gov.vn"


def test_igate_moet_chi_nhan_trang_ke_khai():
    conv = _conv(caps=CAPS_IGATE)
    apply = f"https://{MOET_HOST}/vi/padsvc/apply-online/000000000000000000000008?agency=a&process=b"
    for title, key in {
        "Cấp bản sao văn bằng, chứng chỉ từ sổ gốc": "cap-ban-sao-van-bang-so-goc",
        "Đề nghị miễn, giảm học phí trong cơ sở giáo dục nghề nghiệp, cơ sở giáo dục đại học tư thục và cơ sở giáo dục "
        "nghề nghiệp, cơ sở giáo dục đại học thuộc tổ chức kinh tế, doanh nghiệp nhà nước":
            "mien-giam-hoc-phi-gdnn-dai-hoc-tu-thuc",
    }.items():
        assert page_resume.target(conv, page_resume.read({"procedureTitle": title, "wizardStep": 2}, apply)) == {
            "key": key, "step": "igate-2"}, title
    url = f"https://{MOET_HOST}/vi/nps/apply?CapThucHien=1,2&MaTTHC=3.000465&MaCoQuanThucHien=X&vneid=1"
    assert page_resume.target(conv, page_resume.read({}, url)) is None



# Cổng Bộ Y tế / Bộ Công Thương: thủ tục không maePortal (DVCQG chọn Tỉnh + Xã rồi vào thẳng kê khai) — tên h2 đọc trên cổng
# thật; trang chọn cơ quan không mời.
KE_KHAI_ONLY_TITLES = {
    ("dichvucongbyt.moh.gov.vn", "Thực hiện trợ cấp hưu trí xã hội"): "dieu-chinh-huu-tri-xa-hoi",
    ("dichvucongbyt.moh.gov.vn", "Đổi, cấp lại Giấy xác nhận khuyết tật"): "doi-cap-lai-giay-xac-nhan-khuyet-tat",
    ("dichvucongbyt.moh.gov.vn", "Tiếp nhận đối tượng cần bảo vệ khẩn cấp vào cơ sở trợ giúp xã hội"):
        "tiep-nhan-doi-tuong-can-bao-ve-khan-cap-vao-co-so-tro-giup-xa-hoi",
    ("dichvucong-tthc.moit.gov.vn", "Thông báo phát triển nguồn điện mặt trời mái nhà tự sản xuất, tự tiêu thụ đấu nối "
     "với hệ thống điện quốc gia tại cấp điện áp hạ áp"): "thong-bao-phat-trien-nguon-dien-mat-troi-mai-nha",
    ("dichvucong-tthc.moit.gov.vn", "Cấp lại Giấy chứng nhận đủ điều kiện an toàn thực phẩm đối với cơ sở sản xuất, kinh "
     "doanh thực phẩm"): "cap-lai-giay-chung-nhan-du-dieu-kien-an-toan-thuc-pham",
    ("dichvucongbnv.moha.gov.vn", "Thi tuyển công chức"): "thi-tuyen-cong-chuc",
    ("dichvucongbnv.moha.gov.vn", "THỦ TỤC BÁO CÁO TỔ CHỨC ĐẠI HỘI THÀNH LẬP, ĐẠI HỘI NHIỆM KỲ, ĐẠI HỘI BẤT THƯỜNG CỦA HỘI "
     "(CẤP TỈNH)"): "bao-cao-to-chuc-dai-hoi-hoi-cap-tinh",
    ("dichvucongbnv.moha.gov.vn", "THỦ TỤC CHIA, TÁCH; SÁP NHẬP; HỢP NHẤT HỘI (CẤP TỈNH)."):
        "chia-tach-sap-nhap-hop-nhat-hoi-cap-tinh",
    ("dichvucongbnv.moha.gov.vn", "THỦ TỤC THÔNG BÁO KẾT QUẢ ĐẠI HỘI VÀ PHÊ DUYỆT ĐỔI TÊN HỘI, PHÊ DUYỆT ĐIỀU LỆ HỘI "
     "(CẤP TỈNH)"): "thong-bao-ket-qua-dai-hoi-phe-duyet-dieu-le-hoi-cap-tinh",
}


def test_igate_byt_moit_thu_tuc_vao_thang_ke_khai():
    conv = _conv(caps=CAPS_IGATE)
    for (host, title), key in KE_KHAI_ONLY_TITLES.items():
        apply = f"https://{host}/vi/padsvc/apply-online/000000000000000000000009?agency=a&process=b"
        assert page_resume.target(conv, page_resume.read({"procedureTitle": title, "wizardStep": 1}, apply)) == {
            "key": key, "step": "igate-1"}, title
    url = "https://dichvucongbyt.moh.gov.vn/vi/nps/apply?CapThucHien=1,2&MaTTHC=1.014027&MaCoQuanThucHien=X&vneid=1"
    assert page_resume.target(conv, page_resume.read({}, url)) is None


# Cổng riêng (không iGate): Bộ VHTTDL nộp một trang mang MaTTHC trên URL; Lai Châu từ bước 2 ghi mã TTHC ở tiêu đề h4.
BVH_URL = "https://dichvucong.bvhttdl.gov.vn/nop-ho-so?MaTTHC={code}&MaCoQuanThucHien=X&MaDVC={code}.01&vneid=1"
LC_URL = "https://dichvucong.laichau.gov.vn/dich-vu-cong/tiep-nhan-online/nhap-thong-tin-nguoi-nop-ho-so?sid=1"
LC_KEY = "cap-lai-giay-chung-nhan-do-bi-mat-lai-chau"


def _own_procs(host: str) -> list[dict]:
    return [p for p in PROCEDURES if page_resume.on_host(p, host) and (p.get("detect") or {}).get("urlScope")]


def test_bvhttdl_moi_thu_tuc_nhan_ra_theo_ma_tren_url_khi_form_da_dung():
    conv = _conv(caps=CAPS_IGATE)
    procs = _own_procs(page_resume.BVHTTDL_HOST)
    # 10/12/2026: +1 chap-thuan-thay-doi-noi-dung-giay-phep-xuat-ban-ban-tin (1.009386), +1 dang-cai-to-chuc-giai-thi-dau-
    # vo-dich-tung-mon-the-thao-cap-tinh (1.001782). 11/12/2026: +1 cap-giay-chung-nhan-du-dieu-kien-kinh-doanh-hoat-dong-
    # the-thao (1.002396).
    assert len(procs) == 20 and all(p.get("pageResume") for p in procs)
    for proc in procs:
        (code,) = page_resume._tthc_codes(proc)
        url = BVH_URL.format(code=code)
        assert page_resume.target(conv, page_resume.read({"formKind": "liz"}, url)) == {
            "key": proc["key"], "step": page_resume.SINGLE_PAGE}, proc["key"]
        # Form chưa dựng xong → chưa kết luận.
        assert page_resume.target(conv, page_resume.read({}, url)) is None


def test_lai_chau_moi_thu_tuc_nhan_ra_theo_ma_o_tieu_de_buoc_2_3():
    conv = _conv(caps=CAPS_IGATE)
    procs = _own_procs(page_resume.LAI_CHAU_HOST)
    assert len(procs) == 11 and all(p.get("pageResume") for p in procs)
    for proc in procs:
        (code,) = page_resume._tthc_codes(proc)
        title = f"Một phần {code} - {proc['label']}"
        for step in (2, 3):
            assert page_resume.target(conv, page_resume.read({"procedureTitle": title, "lcStep": step}, LC_URL)) == {
                "key": proc["key"], "step": f"lc-{step}"}, proc["key"]
        # Bước 4 Lệ phí gần nộp xong; trang 1 không có mã TTHC.
        assert page_resume.target(conv, page_resume.read({"procedureTitle": title, "lcStep": 4}, LC_URL)) is None
        assert page_resume.target(conv, page_resume.read({"lcStep": 1}, LC_URL)) is None
    # Nhãn bước nguyên văn tiêu đề tab cổng ("Bước 2 - Thông tin người nộp", "Bước 3 - Thông tin hồ sơ").
    assert (page_resume.STEP_LABELS["lc-2"], page_resume.STEP_LABELS["lc-3"]) == ("Thông tin người nộp", "Thông tin hồ sơ")


def test_cong_rieng_extension_chua_khai_co_igate_thi_khong_moi():
    conv = _conv(caps=CAPS)
    assert page_resume.target(conv, page_resume.read({"formKind": "liz"}, BVH_URL.format(code="1.003868"))) is None
    title = "Một phần 1.115557 - Cấp lại Giấy chứng nhận do bị mất"
    assert page_resume.target(conv, page_resume.read({"procedureTitle": title, "lcStep": 2}, LC_URL)) is None


async def test_lai_chau_bat_dau_o_buoc_2_thi_di_tiep_khong_mo_lai_trang():
    conv = _conv(caps=CAPS_IGATE)
    conv["location"] = {"province": "Tỉnh Lai Châu", "ward": "Phường Tân Phong"}
    page = {"procedureTitle": "Một phần 1.115557 - Cấp lại Giấy chứng nhận do bị mất", "lcStep": 2}
    r = flow.first_greet(conv, page, LC_URL)
    assert conv["state"] == "confirm_procedure" and conv["procedure_key"] == LC_KEY
    assert "đã mở sẵn" in r.display_md and "Thông tin người nộp" in r.display_md
    r = await flow.handle_turn(conv, Intent("action", "goto_login"), page, client_url=LC_URL)
    assert not _navigates(r) and {"type": "verify_portal_state"} in r.actions


# Cổng liên thông: URL #/ke-khai/<mã> giữ nguyên qua 6 bước; bước đọc trên thanh bước (lienThongStep).
LT_URL = "https://lienthong.dichvucong.gov.vn/#/ke-khai/{code}"


def test_lien_thong_nhan_ra_theo_ma_tren_url_va_buoc_1_den_4():
    conv = _conv(caps=CAPS_IGATE)
    for code, key in (("2.000986", "khai-sinh-dang-ky"), ("2.000987", "khai-sinh-dang-ky"),
                      ("1.006714", "khai-tu-lien-thong")):
        assert get_procedure(key).get("pageResume") is True
        for step in (1, 2, 3, 4):
            assert page_resume.target(conv, page_resume.read({"lienThongStep": step}, LT_URL.format(code=code))) == {
                "key": key, "step": f"lt-{step}"}, (code, step)
        # Bước 5 nhận kết quả / 6 hoàn thành gần nộp xong; chưa đọc được bước (extension cũ) → không mời.
        for step in (0, 5, 6):
            assert page_resume.target(conv, page_resume.read({"lienThongStep": step}, LT_URL.format(code=code))) is None
    # Nhãn nguyên văn thanh bước cổng.
    assert [page_resume.STEP_LABELS[f"lt-{i}"] for i in (1, 2, 3, 4)] == [
        "Lựa chọn cơ quan thực hiện", "Kê khai", "Xem lại các tờ khai chi tiết", "Đính kèm thành phần hồ sơ"]
    assert page_resume.target(_conv(caps=CAPS), page_resume.read({"lienThongStep": 2}, LT_URL.format(code="1.006714"))) is None


async def test_lien_thong_bat_dau_o_buoc_ke_khai_thi_di_tiep_khong_mo_lai_trang():
    conv = _conv(caps=CAPS_IGATE)
    url = LT_URL.format(code="1.006714")
    r = flow.first_greet(conv, {"lienThongStep": 2}, url)
    assert conv["state"] == "confirm_procedure" and conv["procedure_key"] == "khai-tu-lien-thong"
    assert "đã mở sẵn" in r.display_md and "Kê khai" in r.display_md
    r = await flow.handle_turn(conv, Intent("action", "goto_login"), {"lienThongStep": 2}, client_url=url)
    assert not _navigates(r) and {"type": "verify_portal_state"} in r.actions


# Cổng DVC Bộ Công an (eForm Nth): trang chọn trường hợp theo mã nội bộ trên URL, trang nhập thông tin theo mã ở h4.
BCA_CASE_URL = "https://dichvucong.bocongan.gov.vn/bo-cong-an/tiep-nhan-online/chon-truong-hop-ho-so?ma-thu-tuc-public={id}"
BCA_FORM_URL = "https://dichvucong.bocongan.gov.vn/bo-cong-an/tiep-nhan-online/nhap-thong-tin-nguoi-nop-ho-so?sid=1"


def test_bca_nhan_ra_trang_chon_truong_hop_va_trang_nhap_thong_tin():
    conv = _conv(caps=CAPS_IGATE)
    procs = [p for p in PROCEDURES if page_resume.on_host(p, page_resume.BCA_HOST)]
    assert len(procs) == 12 and all(p.get("pageResume") for p in procs)
    for proc in procs:
        (code,) = page_resume._tthc_codes(proc)
        title = f"DVCTT Một phần {code} - {proc['label']}"
        assert page_resume.target(conv, page_resume.read({"bcaKeKhaiForm": True, "procedureTitle": title}, BCA_FORM_URL)) == {
            "key": proc["key"], "step": page_resume.SINGLE_PAGE}, proc["key"]
        # Trang xác nhận nộp (form kê khai đã ẩn) → không mời.
        assert page_resume.target(conv, page_resume.read({"procedureTitle": title}, BCA_FORM_URL)) is None
        case = page_resume._BCA_CASE_URL.search(proc["keKhaiUrl"])
        if case:
            assert page_resume.target(conv, page_resume.read({"lcStep": 1}, BCA_CASE_URL.format(id=case.group(1)))) == {
                "key": proc["key"], "step": page_resume.BCA_CASE}, proc["key"]
    assert page_resume.target(conv, page_resume.read({"lcStep": 1}, BCA_CASE_URL.format(id="1"))) is None


# Cổng cư trú / căn cước: hồ sơ một trang, nhiều thủ tục chung trang phân biệt bằng tham số TT.
def test_cu_tru_can_cuoc_nhan_ra_theo_trang_va_tham_so_tt():
    conv = _conv(caps=CAPS_IGATE)
    procs = [p for p in PROCEDURES if str(p.get("keKhaiUrl") or "").startswith(
        "https://dichvucong.dancuquocgia.gov.vn/portal/p/home/")]
    assert len(procs) == 12 and all(p.get("pageResume") for p in procs)
    for proc in procs:
        url = proc["keKhaiUrl"]
        assert page_resume.target(conv, page_resume.read({"bcaAgencyBlock": True}, url)) == {
            "key": proc["key"], "step": page_resume.SINGLE_PAGE}, proc["key"]
        # Trang chưa dựng khối cơ quan → chưa kết luận.
        assert page_resume.target(conv, page_resume.read({}, url)) is None
    base = "https://dichvucong.dancuquocgia.gov.vn/portal/p/home/dang-ky-thuong-tru.html"
    # Trang dùng chung mà không có / sai tham số TT → không đoán thủ tục.
    assert page_resume.target(conv, page_resume.read({"bcaAgencyBlock": True}, base)) is None
    assert page_resume.target(conv, page_resume.read({"bcaAgencyBlock": True}, base + "?TT=KHAC")) is None
    assert page_resume.target(_conv(caps=CAPS), page_resume.read({"bcaAgencyBlock": True}, base + "?TT=THUONGTRU_05")) is None


# Cổng Bắc Ninh: trang nộp 4 tab cùng trang, URL mang maThuTucHanhChinh; tab 4 (nhận kết quả, nút Nộp hồ sơ) không mời.
BN_URL = ("https://dichvucong.bacninh.gov.vn/web/guest/eform?p_p_id=org_bn_hoso_noptructuyen"
          "&_org_bn_hoso_noptructuyen_mvcRenderCommandName=nopHoSonopTrucTuyen"
          "&_org_bn_hoso_noptructuyen_maThuTucHanhChinh={code}&_org_bn_hoso_noptructuyen_maDonViHanhChinh=H05")


def test_bac_ninh_nhan_ra_theo_ma_tren_url_va_tab_1_den_3():
    conv = _conv(caps=CAPS_IGATE)
    procs = [p for p in PROCEDURES if page_resume.on_host(p, page_resume.BAC_NINH_HOST)]
    assert len(procs) == 22 and all(p.get("pageResume") for p in procs)  # 22 = + 1.115148, 1.115474 Bắc Ninh
    for proc in procs:
        (code,) = page_resume._bac_ninh_codes(proc)
        url = BN_URL.format(code=code)
        for tab in (1, 2, 3):
            assert page_resume.target(conv, page_resume.read({"bnTab": tab}, url)) == {
                "key": proc["key"], "step": f"bn-{tab}"}, proc["key"]
        for tab in (0, 4):
            assert page_resume.target(conv, page_resume.read({"bnTab": tab}, url)) is None
    assert [page_resume.STEP_LABELS[f"bn-{i}"] for i in (1, 2, 3)] == [
        "Chọn cơ quan tiếp nhận", "Nhập đơn đăng ký", "Tải thành phần hồ sơ"]
    assert page_resume.target(_conv(caps=CAPS), page_resume.read({"bnTab": 2}, BN_URL.format(code="1.011441"))) is None


# Hộ kinh doanh HkdOnline: URL không mang thủ tục → theo loại hồ sơ extension đọc trên trang, chỉ khi đang trong hồ sơ.
HKD_URL = "https://hokinhdoanh.dkkd.gov.vn/HkdOnline/DW_DOCUMENTEdit.aspx"
HKD_KEYS = {"create": "dang-ky-kinh-doanh", "change": "dang-ky-thay-doi-noi-dung-ho-kinh-doanh",
            "change-exact": "dang-ky-thay-doi-noi-dung-ho-kinh-doanh", "dissolution": "cham-dut-hoat-dong-ho-kinh-doanh",
            "suspension": "tam-ngung-kinh-doanh", "reissue": "cap-lai-cap-doi-gcn-ho-kinh-doanh"}


def test_hkd_nhan_ra_theo_loai_ho_so_khi_dang_trong_ho_so():
    conv = _conv(caps=CAPS_IGATE)
    for hint, key in HKD_KEYS.items():
        assert get_procedure(key).get("pageResume") is True
        for stage in ("main", "main-root"):
            page = page_resume.read({"businessProcedureHint": hint, "businessStage": stage}, HKD_URL)
            assert page_resume.target(conv, page) == {"key": key, "step": page_resume.HKD_STEP}, (hint, stage)
        # Trang chủ / chọn loại đăng ký / màn xác nhận: chưa vào hoặc đã rời hồ sơ → không mời.
        for stage in ("home", "select-registration", "confirm", "search-business", ""):
            page = page_resume.read({"businessProcedureHint": hint, "businessStage": stage}, HKD_URL)
            assert page_resume.target(conv, page) is None, (hint, stage)
    # Màn tìm kiếm hộ kinh doanh dùng chung thay đổi + cấp lại → không đoán.
    page = page_resume.read({"businessProcedureHint": "shared-business-search", "businessStage": "main"}, HKD_URL)
    assert page_resume.target(conv, page) is None
    page = page_resume.read({"businessProcedureHint": "create", "businessStage": "main"}, HKD_URL)
    assert page_resume.target(_conv(caps=CAPS), page) is None
    assert page_resume.STEP_LABELS[page_resume.HKD_STEP] == "Khối dữ liệu"


async def test_hkd_bat_dau_trong_ho_so_thi_di_tiep_khong_mo_lai_trang():
    conv = _conv(caps=CAPS_IGATE)
    page = {"businessProcedureHint": "suspension", "businessStage": "main-root", "businessHost": True}
    r = flow.first_greet(conv, page, HKD_URL)
    assert conv["state"] == "confirm_procedure" and conv["procedure_key"] == "tam-ngung-kinh-doanh"
    assert "đã mở sẵn" in r.display_md and "Khối dữ liệu" in r.display_md
    r = await flow.handle_turn(conv, Intent("action", "goto_login"), page, client_url=HKD_URL)
    assert not _navigates(r) and {"type": "verify_portal_state"} in r.actions
