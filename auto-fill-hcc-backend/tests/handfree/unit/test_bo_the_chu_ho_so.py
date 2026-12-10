"""Chứng thực bản sao: thẻ căn cước của chủ hồ sơ (người đăng nhập, có thể là người đi làm hộ) quét để điền thông tin.

Câu hỏi "có chứng thực thẻ này không" phải nói rõ là thẻ của chủ hồ sơ; đã trả lời Có rồi vẫn đổi ý được ngay ở câu báo
đính xong — bỏ thẻ đó, đính lại, giấy còn lại lên dòng bắt buộc STT 1."""
import pytest

from app.channels.handfree.chat import flow, guided_steps, script_mong as mong, script_vi as vi
from app.channels.handfree.chat.flow import Intent
from app.pipelines.chung_thuc_ban_sao.attach import planner

KEY = "chung-thuc-ban-sao"
CAPS = {"supportsGuidedSteps": True, "supportsOwnerScan": True}
OWNER = "001200000001"
DROP = "__action:drop_owner_identity"


def _conv(**kw):
    base = {
        "_id": "t-bo-the", "state": "attaching", "history": [], "milestones": [],
        "procedure_key": KEY, "upload_session_id": "sid", "consent": {"accepted": True},
        "location": {"province": "Tỉnh Quảng Trị", "ward": "Xã Phong Nha"},
        "client_capabilities": dict(CAPS), "attach_mode": "merge",
        "certify_identity": True, "owner_context": {"identityNumber": OWNER, "source": "portal_principal"},
        "attach_plan": [{"fileName": "a.pdf", "documentName": "CCCD", "target": "existing", "componentIndex": 1}],
    }
    base.update(kw)
    return base


@pytest.fixture(autouse=True)
def _no_mongo(monkeypatch):
    from app.channels.handfree.chat import tracing

    async def _noop(*_a, **_k):
        return None

    monkeypatch.setattr(tracing, "set_report", _noop)


async def _attach_done(conv):
    return await flow.handle_turn(conv, Intent("action", "attach_report", {"attached": 1, "skipped": 0, "errors": []}))


def _sends(r):
    return [chip.get("send") for chip in r.chips or []]


def test_cau_hoi_noi_ro_the_cua_chu_ho_so():
    assert "chủ hồ sơ" in vi.GUIDED_CERTIFY_ASK["md"]
    assert "chủ hồ sơ" in vi.GUIDED_CERTIFY_ASK["tts"]
    assert "tus tswv" in mong.GUIDED_CERTIFY_ASK["md"]


def test_nut_bo_the_co_ban_mong():
    assert guided_steps.drop_owner_identity_chip()["send"] == DROP
    assert mong.CHIP_HMONG[vi.GUIDED_CERTIFY_DROP_CTA]


async def test_da_chung_thuc_the_chu_ho_so_thi_co_nut_bo_the_truoc_nut_chuyen_buoc():
    r = await _attach_done(_conv())
    sends = _sends(r)
    assert DROP in sends
    # Nút chuyển bước nổi bật luôn đứng cuối.
    assert sends.index(DROP) < sends.index("__action:guided_next")


@pytest.mark.parametrize("kw", [
    {"certify_identity": False},
    {"certify_identity": None},
    {"attach_mode": "split"},
    {"owner_context": {}},
])
async def test_khong_du_dieu_kien_thi_khong_co_nut(kw):
    r = await _attach_done(_conv(**kw))
    assert DROP not in _sends(r)


async def test_client_cu_khong_co_nut():
    r = await _attach_done(_conv(client_capabilities={"supportsRating": True}))
    assert DROP not in _sends(r)


async def test_bam_bo_the_thi_doi_tra_loi_va_dinh_lai(monkeypatch):
    called = []

    async def _reattach(conv):
        called.append(conv["certify_identity"])
        return flow.Reply("đính lại")

    monkeypatch.setattr(flow, "_reattach_now", _reattach)
    conv = _conv(state="done", attach_done=True)
    r = await flow.handle_turn(conv, Intent("action", "drop_owner_identity", {}))
    assert called == [False]
    assert conv["certify_identity"] is False
    assert r.display_md == "đính lại"


async def test_da_nop_thi_khong_dinh_lai(monkeypatch):
    called = []

    async def _reattach(conv):
        called.append(1)
        return flow.Reply()

    monkeypatch.setattr(flow, "_reattach_now", _reattach)
    conv = _conv(state="done", attach_done=True, submitted_completed=True)
    await flow.handle_turn(conv, Intent("action", "drop_owner_identity", {}))
    assert not called
    assert conv["certify_identity"] is True


def test_planner_chi_bo_the_chu_ho_so_va_dua_giay_con_lai_len_stt1():
    """Thẻ chủ hồ sơ đã chuyển sang ô giấy cần chứng thực (không còn tên tệp ở ô căn cước) → bỏ theo số định danh."""
    attachments = [
        {"fileName": "a.pdf", "documentName": "CCCD A", "detectedType": "Căn cước công dân",
         "target": "existing", "componentIndex": 1, "componentName": "x"},
        {"fileName": "b.pdf", "documentName": "CCCD B", "detectedType": "Căn cước công dân",
         "target": "new", "componentIndex": None, "componentName": "CCCD B"},
    ]
    kept = planner._drop_identity_documents(
        attachments, [], drop_identity_types=True, owner_groups={f"id:{OWNER}"},
        group_by_name={"CCCD A": f"id:{OWNER}", "CCCD B": "id:001300000002"},
    )
    assert [item["fileName"] for item in kept] == ["b.pdf"]
    assert kept[0]["target"] == "existing" and kept[0]["componentIndex"] == 1
