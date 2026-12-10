import pytest

from app.pipelines.dang_ky_thay_doi_kinh_doanh.attach.planner import _detect_type
from app.pipelines.dang_ky_thay_doi_kinh_doanh.process import mapper
from app.process.schemas import ProcessResp
from app.procedures.registry import get_attach_pipeline, get_pipeline, get_procedure


def _field(name, value):
    return {"name": name, "value": value}


def test_add_text_only_industry_does_not_fake_name_change():
    pages, flow = mapper.build([
        _field("HoKinhDoanh_MaSo", "027200011386"),
        _field("HienTai_Ten", "HỘ KINH DOANH TRƯƠNG HÀN ĐAN"),
        _field("DeNghi_Ten", "TRƯƠNG HÀN ĐAN"),  # mẫu nhắc lại cùng tên, không phải đổi tên
        _field("DeNghi_NganhNgheBoSung", [{"ma": "", "ten": "Tư vấn, tham vấn tâm lý"}]),
    ])

    assert flow["search"]["method"] == "businessNumber"
    assert flow["search"]["value"] == "027200011386"
    assert flow["nameChange"] is False
    assert flow["pageOrder"] == ["nganh-nghe-kinh-doanh", "nguoi-nop-ho-so"]
    assert flow["industryChanges"]["add"] == [
        {"code": "", "name": "Tư vấn, tham vấn tâm lý", "main": False}
    ]
    assert pages["nganh-nghe-kinh-doanh"][0]["name"] == "__businessLineChanges"


def test_remove_industry_keeps_exact_four_digit_code():
    _, flow = mapper.build([
        _field("HoKinhDoanh_MaSo", "001090057964"),
        _field("HienTai_Ten", "HỘ KINH DOANH NGUYỄN PHÚ LUÂN"),
        _field("DeNghi_NganhNgheBaiBo", [{"ma": "47.19", "ten": "Tạp hóa"}]),
    ])

    assert flow["industryChanges"]["remove"] == [
        {"code": "4719", "name": "Tạp hóa", "main": False}
    ]
    assert flow["changeFlags"]["industry"] is True
    assert flow["nameChange"] is False


def test_actual_name_change_sets_wizard_yes_and_name_page():
    pages, flow = mapper.build([
        _field("HienTai_Ten", "HỘ KINH DOANH AN PHÚ"),
        _field("DeNghi_Ten", "HỘ KINH DOANH AN PHÚ MỚI"),
        _field("HienTai_ChuHo", {"hoTen": "Nguyễn Văn A", "soDinhDanh": "012345678901"}),
    ])

    assert flow["nameChange"] is True
    assert flow["pageOrder"] == ["ten-ho-kinh-doanh", "nguoi-nop-ho-so"]
    assert any(field["name"] == "ctl00$C$NAMEFld" and field["value"] == "AN PHÚ MỚI"
               for field in pages["ten-ho-kinh-doanh"])
    assert flow["search"] == {
        "method": "identityNumber",
        "value": "012345678901",
        "expectedName": "HỘ KINH DOANH AN PHÚ",
        "expectedBusinessNumber": "",
    }


def test_identity_candidates_are_deduplicated_for_runtime_account_match():
    _, flow = mapper.build([
        _field("NguoiNop", {"hoTen": "Vũ Đình Thiết", "soDinhDanh": "040203015844", "diaChi": {"tinh": "Nghệ An"}}),
        _field("Cccd_DanhSach", [
            {"hoTen": "Vũ Đình Thiết", "soDinhDanh": "040203015844", "diaChi": {"tinh": "Nghệ An"}},
            {"hoTen": "Nguyễn Văn A", "soDinhDanh": "012345678901", "diaChi": {"tinh": "Đà Nẵng"}},
        ]),
    ])

    assert [(item["hoTen"], item["soDinhDanh"]) for item in flow["identityCandidates"]] == [
        ("Vũ Đình Thiết", "040203015844"),
        ("Nguyễn Văn A", "012345678901"),
    ]


def test_nguoi_ky_don_thieu_so_trung_ten_chu_ho_la_mot_nguoi_tu_nop():
    # Người ký đơn đọc ra không có số định danh, tên viết khác hoa/thường so với thẻ căn cước của chủ hộ.
    owner = {"hoTen": "NGUYỄN VĂN A", "soDinhDanh": "001090012345", "ngaySinh": "01/02/1990", "diaChi": "Thôn 1"}
    pages, flow = mapper.build([
        _field("NguoiNop", {"hoTen": "Nguyễn Văn A", "soDinhDanh": "", "diaChi": "Thôn 1"}),
        _field("HienTai_ChuHo", owner),
        _field("Cccd_DanhSach", [owner]),
    ])

    assert [(item["hoTen"], item["soDinhDanh"]) for item in flow["identityCandidates"]] == [
        ("NGUYỄN VĂN A", "001090012345")]
    role = next(f["value"] for f in pages["nguoi-nop-ho-so"] if f["name"] == "ctl00$C$PERS_SUBGroup")
    assert role == "Người có thẩm quyền ký Giấy đề nghị đăng ký Hộ kinh doanh"

    # Hai thẻ khác số cùng tên: không biết người ký là ai → không gộp.
    _, flow = mapper.build([
        _field("NguoiNop", {"hoTen": "Nguyễn Văn A", "soDinhDanh": ""}),
        _field("Cccd_DanhSach", [owner, {**owner, "soDinhDanh": "001090054321"}]),
    ])
    assert len(flow["identityCandidates"]) == 3


def test_attachment_detection_routes_notice_and_identity():
    assert _detect_type("THÔNG BÁO THAY ĐỔI NỘI DUNG ĐĂNG KÝ HỘ KINH DOANH") == "change_notice"
    assert _detect_type("CĂN CƯỚC CÔNG DÂN Citizen Identity Card") == "personal_legal"
    assert _detect_type("GIẤY CHỨNG NHẬN ĐĂNG KÝ HỘ KINH DOANH") == "registration_certificate"
    assert _detect_type("BẢN SAO BIÊN BẢN HỌP THÀNH VIÊN HỘ GIA ĐÌNH") == "family_minutes"


def test_registry_and_response_contract_expose_change_flow():
    key = "dang-ky-thay-doi-noi-dung-ho-kinh-doanh"
    procedure = get_procedure(key)
    assert procedure["businessWorkflow"] == "change"
    assert get_pipeline(key) is not None
    assert get_attach_pipeline(key) is not None

    response = ProcessResp(
        fields=[], extracted={}, stats={}, pages={"nguoi-nop-ho-so": []},
        businessFlow={"workflow": "change", "pageOrder": ["nguoi-nop-ho-so"]},
    )
    assert response.businessFlow["workflow"] == "change"


# ── Trợ lý: đính kèm bổ sung sau khi điền + đính xong (chỉ đính tệp mới, không tra cứu / điền lại) ──────────────

_CHANGE_KEY = "dang-ky-thay-doi-noi-dung-ho-kinh-doanh"


async def _done_change(monkeypatch, caps=None, key=_CHANGE_KEY):
    from unittest.mock import AsyncMock

    from app.channels.handfree.chat import flow, tracing

    monkeypatch.setattr(tracing, "set_report", AsyncMock())
    conv = {
        "_id": "c-change", "state": "filling", "procedure_key": key, "upload_session_id": "HS-CHANGE",
        "milestones": [], "pipeline_status": "business_ready",
        "client_capabilities": {"supportsBusinessAttachMore": True} if caps is None else caps,
        "business_pages": {"nguoi-nop-ho-so": [{"name": "x", "value": "y"}]},
        "business_flow": {"workflow": "change", "pageOrder": ["nguoi-nop-ho-so"]},
        "attach_plan": [{"fileIndex": 0, "category": "BUSCHANGEFRM"}, {"fileIndex": 1, "category": "CPID"}],
        "attach_plan_fids": ["f1", "f2"],
    }
    first = flow._business_ready_reply(conv)
    assert first.actions[0]["type"] == "start_business_registration"
    reply = await flow._handle_business_report(conv, {"ok": True, "filledPages": 1, "totalPages": 1, "attached": 2})
    return conv, reply


def _reopen_session(monkeypatch):
    from unittest.mock import AsyncMock

    from app.channels.handfree.chat import flow

    monkeypatch.setattr(flow.up_store, "reopen_for_supplement", AsyncMock(return_value={"_id": "HS-CHANGE"}))
    monkeypatch.setattr(flow.upload_service, "sync_for_conversation", AsyncMock())


async def test_tro_ly_thay_doi_hkd_xong_co_nut_dinh_kem_bo_sung(monkeypatch):
    _, reply = await _done_change(monkeypatch)
    assert [c["send"] for c in reply.chips] == ["__action:business_attach_more"]
    assert reply.chips[0]["label"] == "📎 Đính kèm bổ sung"
    # Extension cũ chưa biết lệnh attach_business_documents → không hiện nút.
    _, old = await _done_change(monkeypatch, caps={})
    assert old.chips == []


async def test_tro_ly_dinh_kem_bo_sung_chi_dinh_tep_moi_khong_dien_lai(monkeypatch):
    from unittest.mock import AsyncMock

    from app.channels.handfree.chat import flow, pipeline_runner
    from app.channels.handfree.chat.intents import Intent

    conv, _ = await _done_change(monkeypatch)
    _reopen_session(monkeypatch)
    r = await flow._handle_done(conv, Intent("action", "business_attach_more"))
    assert conv["documents_adjustment_target"] == "business_attach" and conv["state"] == "ask_doc_method"
    assert r.chips[0]["label"] == "✅ Hoàn tất, đính kèm bổ sung"

    # Chốt giấy tờ (trang báo ngữ cảnh khác) → CHỈ lập kế hoạch đính kèm, không chạy pipeline đọc giấy để điền.
    spawned = []
    monkeypatch.setattr(flow.upload_service, "progress_of",
                        AsyncMock(return_value={"received": 3, "total": 3, "files_count": 3}))
    monkeypatch.setattr(pipeline_runner, "spawn", lambda coro: (spawned.append(coro.__qualname__), coro.close()))
    conv["client_capabilities"]["supportsPageBoundDocsComplete"] = True
    r = await flow._docs_complete(conv, {"pageContextCaptured": True})
    assert spawned == ["run_hkd_attach"] and conv["pipeline_status"] == "running"
    assert "đính kèm bổ sung" in r.display_md

    # Phân loại xong: phiên có thêm f3 → lệnh chỉ đính f3, không mang pages / businessFlow.
    conv.update(pipeline_status="hkd_attach_ready",
                attach_plan=[{"fileIndex": 0, "category": "BUSCHANGEFRM"}, {"fileIndex": 1, "category": "CPID"},
                             {"fileIndex": 2, "category": "OTHERS"}],
                attach_plan_fids=["f1", "f2", "f3"])
    r = await flow._handle_filling(conv, Intent("event", "business_ready"))
    assert [a["type"] for a in r.actions] == ["attach_business_documents"]
    assert r.actions[0]["attachments"] == [{"fileIndex": 2, "category": "OTHERS"}]
    assert r.actions[0]["session_id"] == "HS-CHANGE" and "pages" not in r.actions[0]
    assert not (await flow._handle_filling(conv, Intent("event", "business_ready"))).actions, "phát đúng một lần"

    r = await flow._handle_business_report(conv, {"ok": True, "mode": "attach", "attached": 1})
    assert conv["business_attached_fids"] == ["f1", "f2", "f3"]
    assert "bổ sung **1 tệp**" in r.display_md and "**3 tệp**" in r.display_md
    assert conv["state"] == "done" and not conv.get("business_attach_only") and not conv.get("supplementing_documents")
    assert [c["send"] for c in r.chips] == ["__action:business_attach_more"], "đính bổ sung tiếp được"


async def test_tro_ly_dinh_kem_bo_sung_loi_thu_lai_van_chi_dinh(monkeypatch):
    from app.channels.handfree.chat import flow
    from app.channels.handfree.chat.intents import Intent

    conv, _ = await _done_change(monkeypatch)
    _reopen_session(monkeypatch)
    await flow._handle_done(conv, Intent("action", "business_attach_more"))
    conv.update(state="filling", pipeline_status="hkd_attach_ready",
                attach_plan=[{"fileIndex": 0, "category": "CPID"}, {"fileIndex": 1, "category": "OTHERS"}],
                attach_plan_fids=["f2", "f4"])
    flow._business_ready_reply(conv)
    r = await flow._handle_business_report(conv, {"ok": False, "phase": "attach", "errors": ["cổng lỗi"]})
    assert r.chips[0]["send"] == "__event:business_retry" and conv.get("business_attach_only")
    r = await flow._handle_filling(conv, Intent("event", "business_retry"))
    assert [a["type"] for a in r.actions] == ["attach_business_documents"]
    assert r.actions[0]["attachments"] == [{"fileIndex": 1, "category": "OTHERS"}]


async def test_tro_ly_dinh_kem_bo_sung_khong_co_tep_moi_thi_ve_buoc_xong(monkeypatch):
    from app.channels.handfree.chat import flow
    from app.channels.handfree.chat.intents import Intent

    conv, _ = await _done_change(monkeypatch)
    _reopen_session(monkeypatch)
    await flow._handle_done(conv, Intent("action", "business_attach_more"))
    conv.update(state="filling", pipeline_status="hkd_attach_ready",
                attach_plan=[{"fileIndex": 0, "category": "BUSCHANGEFRM"}], attach_plan_fids=["f1"])
    r = await flow._handle_filling(conv, Intent("event", "business_ready"))
    assert not r.actions and conv["state"] == "done" and not conv.get("business_attach_only")
    assert "Không có tệp mới" in r.display_md
    assert [c["send"] for c in r.chips] == ["__action:business_attach_more"]


async def test_tro_ly_dinh_kem_bo_sung_sau_khi_nop_thi_tu_choi(monkeypatch):
    from app.channels.handfree.chat import flow
    from app.channels.handfree.chat.intents import Intent

    conv, _ = await _done_change(monkeypatch)
    conv["submitted_completed"] = True
    r = await flow._handle_done(conv, Intent("action", "business_attach_more"))
    assert not r.actions and "nộp thành công" in r.display_md
    assert not conv.get("business_attach_only")


def test_tro_ly_dinh_kem_bo_sung_chi_bat_cho_thay_doi_noi_dung():
    from app.channels.handfree.chat import router, script_mong
    from app.channels.handfree.procedure_registry import get_procedure as handfree_procedure

    assert handfree_procedure(_CHANGE_KEY)["businessAttachMore"] is True
    for key in _OTHER_HKD_KEYS:
        assert handfree_procedure(key)["businessAttachMore"] is True, key
    # Thành lập mới đã có "Điều chỉnh giấy tờ" (đọc lại, điền lại, đính tệp mới) — không thêm nút này.
    assert not handfree_procedure("dang-ky-kinh-doanh").get("businessAttachMore")
    assert router._clean_client_capabilities({"supportsBusinessAttachMore": True})["supportsBusinessAttachMore"] is True
    assert script_mong.CHIP_HMONG["📎 Đính kèm bổ sung"]
    assert script_mong.CHIP_HMONG["✅ Hoàn tất, đính kèm bổ sung"]


# Người dùng 30/11/2026: thêm "Đính kèm bổ sung" cho cả chấm dứt / tạm ngừng / cấp lại, cấp đổi GCN hộ kinh doanh.
_OTHER_HKD_KEYS = ("cham-dut-hoat-dong-ho-kinh-doanh", "tam-ngung-kinh-doanh", "cap-lai-cap-doi-gcn-ho-kinh-doanh")


@pytest.mark.parametrize("key", _OTHER_HKD_KEYS)
async def test_tro_ly_hkd_khac_cung_dinh_kem_bo_sung_chi_tep_moi(monkeypatch, key):
    from unittest.mock import AsyncMock

    from app.channels.handfree.chat import flow, pipeline_runner
    from app.channels.handfree.chat.intents import Intent

    conv, reply = await _done_change(monkeypatch, key=key)
    assert [c["send"] for c in reply.chips] == ["__action:business_attach_more"]
    _reopen_session(monkeypatch)
    await flow._handle_done(conv, Intent("action", "business_attach_more"))
    assert conv["documents_adjustment_target"] == "business_attach"

    spawned = []
    monkeypatch.setattr(flow.upload_service, "progress_of",
                        AsyncMock(return_value={"received": 3, "total": 3, "files_count": 3}))
    monkeypatch.setattr(pipeline_runner, "spawn", lambda coro: (spawned.append(coro.__qualname__), coro.close()))
    await flow._docs_complete(conv, {})
    assert spawned == ["run_hkd_attach"], "chỉ lập kế hoạch đính kèm, không đọc giấy để điền lại"

    conv.update(pipeline_status="hkd_attach_ready",
                attach_plan=[{"fileIndex": 0, "category": "OTHERS"}, {"fileIndex": 1, "category": "CPID"},
                             {"fileIndex": 2, "category": "CPID"}],
                attach_plan_fids=["f1", "f2", "f3"])
    r = await flow._handle_filling(conv, Intent("event", "business_ready"))
    assert [a["type"] for a in r.actions] == ["attach_business_documents"]
    assert r.actions[0]["attachments"] == [{"fileIndex": 2, "category": "CPID"}]
    r = await flow._handle_business_report(conv, {"ok": True, "mode": "attach", "attached": 1})
    assert "bổ sung **1 tệp**" in r.display_md and conv["state"] == "done"
